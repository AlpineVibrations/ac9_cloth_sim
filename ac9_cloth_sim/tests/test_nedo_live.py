# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in a disposable Blender GUI profile with --enable-event-simulate.

Use the same command as test_nedo_simulate.py with this file, on native and with --numpy.
"""

import os
from pathlib import Path
import sys
import tempfile
import time
import traceback

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_nedo_simulate import fixture, isolation_state, register_test_addons, verify_idle
from ac9_cloth_sim import dress, draft_tool, result_reference, store
from ac9_cloth_sim.core import draft, spec


def wait_for(predicate):
    while not predicate():
        yield


def cases(directory):
    cls = dress.AC9_OT_SimDress
    old_scene = directory / 'source.blend'
    garment = lambda: dress.garment(store.get(bpy.context)[0])
    standalone = fixture()
    untouched = isolation_state(standalone)
    pattern = spec.loads(spec.dumps(store.get(bpy.context)[0]))
    line = draft.add_internal(pattern, 'Left', [[70, 0], [70, 70], [70, 140]])
    pattern['seams'][0]['enabled'] = False
    pattern['seams'].append(dict(pattern['seams'][0], id='Shared'))
    draft_tool.commit(bpy.context, pattern, ['Left'])
    props = bpy.context.scene.ac9_cloth_sim
    props.live_gravity = False
    bpy.ops.wm.save_as_mainfile(filepath=str(old_scene))

    def start():
        assert bpy.ops.ac9_cloth_sim.dress('INVOKE_DEFAULT', mode='LIVE', button='LIVE') == {'RUNNING_MODAL'}
        active = cls._active_instance
        assert active._preview._handle is not None and active._timer is not None
        return active, Path(active.info['dir'])

    def stop():
        assert bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') == {'CANCELLED'}
        yield from wait_for(lambda: cls._active_instance is None)
        verify_idle()

    def wait_frames(active, count):
        yield from wait_for(lambda: cls._active_instance is not active or active._frames_done >= count)
        assert cls._active_instance is active, bpy.context.scene.ac9_cloth_sim.dress_status

    run, abandoned = start()
    yield from stop()
    verify_idle(abandoned)
    assert garment() is None

    run, result_path = start()
    assert f'Left|{line}' in cls.live_line_folds(), cls.live_line_folds()
    yield from wait_frames(run, 3)
    assert run._run._cloth.solver.config.gravity == 0.0
    assert len(run._run._active_stitches) == 0
    assert run._preview._batch is not None

    window = bpy.context.window
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    orbit = area.spaces.active.region_3d
    orbit.view_perspective = 'ORTHO'
    orbit.view_rotation = Quaternion((1, 0, 0, 0))
    orbit.view_location = (0, 0, 0.1)
    orbit.view_distance = 0.65
    area.spaces.active.show_region_ui = False
    area.tag_redraw()
    yield
    face = run._mesh.triangles[run._mesh.face_pieces == 0]
    centers = run._frame[face].mean(axis=1)
    point = centers[np.argmin(np.linalg.norm(centers - [-0.115, 0, 0.1], axis=1))]
    projected = location_3d_to_region_2d(region, orbit, Vector(point))
    assert projected is not None
    x, y = int(projected.x + region.x), int(projected.y + region.y)
    window.event_simulate(type='LEFTMOUSE', value='PRESS', ctrl=True, x=x, y=y)
    yield from wait_frames(run, run._frames_done + 4)
    assert run._preview.grab is not None, (x, y, point)
    vertices = run._preview.grab[3]
    original = run._frame[vertices].copy()
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', ctrl=True, x=x + 45, y=y)
    yield from wait_frames(run, run._frames_done + 8)
    drift_mm = (run._frame[vertices, 0] - original[:, 0]).mean() * 1000
    assert drift_mm > 3.0, drift_mm
    window.event_simulate(type='LEFTMOUSE', value='RELEASE', ctrl=True, x=x + 45, y=y)
    yield from wait_frames(run, run._frames_done + 2)
    assert run._run._grab is None and run._preview.grab is None

    def toggle(seam):
        props.seam_index = next(i for i, row in enumerate(props.seams) if row.seam_id == seam)
        assert bpy.ops.ac9_cloth_sim.seam_edit(action='TOGGLE') == {'FINISHED'}

    # Two initially disabled seams share the same vertices, but either can sew them.
    old = run._run._cloth
    toggle('Shared')
    yield from wait_frames(run, run._frames_done + 24)
    pairs = run._run._active_stitches
    assert len(pairs) >= 4 and run._run._cloth is not old
    gap_mm = np.linalg.norm(run._frame[pairs[:, 0]] - run._frame[pairs[:, 1]], axis=1).max() * 1000
    assert gap_mm < 3.0, gap_mm
    toggle('Middle')
    yield from wait_frames(run, run._frames_done + 1)
    toggle('Shared')
    yield from wait_frames(run, run._frames_done + 1)
    np.testing.assert_array_equal(run._run._active_stitches, pairs)
    toggle('Middle')
    yield from wait_frames(run, run._frames_done + 1)
    assert not len(run._run._active_stitches)
    toggle('Shared')
    yield from wait_frames(run, run._frames_done + 1)

    draft_tool.select_internal(bpy.context, 'Left', line)
    old = run._run._cloth
    bpy.context.scene.ac9_iline_fold_angle = 45
    yield from wait_frames(run, run._frames_done + 2)
    assert run._run._cloth is not old
    np.testing.assert_allclose(np.max(np.abs(run._run._cloth.solver.model.rest_bending_angle)), np.pi / 4)
    props.live_gravity = True
    yield from wait_frames(run, run._frames_done + 4)
    assert run._run._cloth.solver.config.gravity == 9.81
    frozen = spec.loads(spec.dumps(store.get(bpy.context)[0]))
    spec.set_piece_state(frozen['pieces'][0], 'freeze')
    right_start = run._mesh.offsets[1]
    held = run._frame[:right_start].copy()
    store.put(bpy.context, frozen)
    yield from wait_frames(run, run._frames_done + 3)
    np.testing.assert_allclose(run._frame[:right_start], held, atol=1e-7)

    # A stop requested mid-step keeps the exact last completed displayed frame.
    last = run._frame.copy()
    step = run._run.step_frame

    def stop_in_step(depsgraph):
        frame = step(depsgraph)
        cls.request_stop(bpy.context)
        return frame

    run._run.step_frame = stop_in_step
    yield from wait_for(lambda: cls._active_instance is None)
    ob = garment()
    assert ob is not None and dress.job_of(ob) == str(result_path)
    assert run._timer is None and run._preview is None and run._run is None
    result = result_reference.open_result(result_path)
    assert result.info['kind'] == 'live' and len(result.stitches()) == len(pairs)
    assert set(result.seams()) == {'Shared'} and not len(result.index['E_st_off'])
    assert spec.loads(result.dressed_spec_text())['folds']
    np.testing.assert_allclose(result.last_shape(), last, atol=1e-7)
    assert isolation_state(standalone)[:-3] == untouched[:-3]
    print(f'Live grab moved {drift_mm:.2f} mm, enabled seam closed to {gap_mm:.3f} mm', flush=True)

    # Choose an earlier cached sample. Restart uses the shown frame, including with a transformed object.
    bpy.context.scene.frame_set(bpy.context.scene.frame_start + 2)
    ob.location.x += 0.02
    bpy.context.view_layer.update()
    shown = dress.garment_co(bpy.context, ob) + np.asarray(ob.location)
    run, _ = start()
    np.testing.assert_allclose(run._frame, shown, atol=1e-6)
    yield from wait_frames(run, 2)
    window.event_simulate(type='ESC', value='PRESS')
    yield from wait_for(lambda: cls._active_instance is None)
    verify_idle()
    assert dress.job_of(ob) != str(result_path)

    old_job, old_mesh = dress.job_of(ob), ob.data
    old_positions = dress.garment_co(bpy.context, ob)
    run, abandoned = start()
    yield from wait_frames(run, 2)
    preview = run._preview
    step = run._run.step_frame

    def tear_down_in_step(depsgraph):
        frame = step(depsgraph)
        dress._stop_on_load()
        return frame

    run._run.step_frame = tear_down_in_step
    yield from wait_for(lambda: cls._active_instance is None)
    verify_idle(abandoned)
    assert preview._handle is None and not preview.hidden and preview.grab is None
    assert not ob.hide_get() and ob.data == old_mesh and dress.job_of(ob) == old_job
    np.testing.assert_array_equal(dress.garment_co(bpy.context, ob), old_positions)

    run, abandoned = start()
    yield from wait_frames(run, 2)
    bpy.ops.wm.open_mainfile(filepath=str(old_scene))
    yield
    verify_idle(abandoned)
    assert garment() is None

    run, abandoned = start()
    yield from wait_frames(run, 2)
    bpy.ops.wm.save_as_mainfile(filepath=str(directory / 'during_live.blend'))
    verify_idle(abandoned)
    assert garment() is None

    run, abandoned = start()
    yield from wait_frames(run, 2)
    preview = run._preview
    import ac9_cloth_sim
    ac9_cloth_sim.unregister()
    verify_idle(abandoned)
    assert preview._handle is None and not preview.hidden


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    assert not bpy.app.background
    launches = register_test_addons(args[0], native='--numpy' not in args)
    dress.keep_frames = lambda _context=None: True
    work = tempfile.TemporaryDirectory(prefix='ac9-live-')
    actions = cases(Path(work.name))
    deadline = time.monotonic() + 150

    def advance():
        try:
            assert time.monotonic() < deadline, 'Live scenario timed out'
            next(actions)
            return 0.025
        except StopIteration:
            assert not launches, launches
            work.cleanup()
            print('AC9 NeDO Live passed', flush=True)
            bpy.ops.wm.quit_blender()
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(advance, first_interval=0.1, persistent=True)


if __name__ == '__main__':
    main()
