# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the Simulate button's operator with an installed NeDO ZIP and a fresh profile.

Run from the repository root:
    BLENDER_USER_RESOURCES="$(mktemp -d)" blender --factory-startup --offline-mode --enable-event-simulate \
        --python-exit-code 1 --python ac9_cloth_sim/tests/test_nedo_simulate.py -- /path/to/NeDO.zip [--numpy]

Run without -b to exercise the modal timer, Escape and teardown. Use --default-recipe to keep all recipe steps.
The test exits Blender when done.
"""

from pathlib import Path
import json
import os
import sys
import tempfile
import threading
import time
import traceback

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ac9_cloth_sim
from ac9_cloth_sim import dress, draft_tool, nedo, result_reference, store
from ac9_cloth_sim.core import draft, result_names, spec


def fixture():
    context = bpy.context
    assert bpy.ops.ac9_cloth_sim.new_pattern(name='Synthetic shoulder drape') == {'FINISHED'}
    garment = spec.loads(spec.dumps(store.get(context)[0]))
    outlines = {
        'Left': [[0, 0], [140, 0], [140, 140], [0, 140]],
        'Right': [[160, 0], [300, 0], [300, 140], [160, 140]],
    }
    for name, points in outlines.items():
        draft.add_polygon(garment, points, name=name)
        x = -80 if name == 'Left' else 80
        anchor_x = 70 if name == 'Left' else 230
        garment['placement'][name] = dict(guide=spec.FLAT, flat=dict(o=[x, 0, 100], R=np.eye(3).tolist()),
                                          anchor=[anchor_x, 70])
    left, right = garment['pieces']
    garment['seams'] = [dict(id='Middle', enabled=True,
        a={'piece': 'Left', 'from': [left['edges'][1]['id'], 0.], 'to': [left['edges'][1]['id'], 1.], 'dir': 1},
        b={'piece': 'Right', 'from': [right['edges'][3]['id'], 1.], 'to': [right['edges'][3]['id'], 0.], 'dir': -1})]
    garment['symmetry'] = 'off'
    draft_tool.commit(context, garment, list(outlines))
    props = context.scene.ac9_cloth_sim
    props.mesh_size = 20
    props.floor = True
    if '--default-recipe' not in sys.argv:
        props.preset = json.dumps({'cfg_override': {'substeps': 6, 'iterations': 6,
            's1': {'frames': 35, 'stitch_ramp_frames': 8}, 's2': {'frames': 45}, 's3': {'frames': 20}}})

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=(0, 0, 0.025))
    body = context.object
    body.name = 'Synthetic shoulder support'
    body.scale = (0.060, 0.110, 0.045)
    props.body = body

    bpy.ops.mesh.primitive_plane_add(location=(1, 1, 1))
    standalone = context.object
    standalone.name = 'Independent NeDO cloth'
    standalone.nedo_obj.role = 'CLOTH'
    standalone.modifiers.new('Independent solidify', 'SOLIDIFY').thickness = 0.007
    context.scene.frame_start, context.scene.frame_end = 4, 76
    context.scene.frame_set(12)
    return standalone


def isolation_state(obj):
    scene = bpy.context.scene
    return (tuple(tuple(v.co) for v in obj.data.vertices), obj.nedo_obj.role, tuple(obj.modifiers.keys()),
            tuple(m.show_viewport for m in obj.modifiers), tuple(tuple(row) for row in obj.matrix_world),
            scene.frame_start, scene.frame_end, scene.frame_current)


def verify_drape():
    garment = dress.garment(store.get(bpy.context)[0])
    assert garment is not None, bpy.context.scene.ac9_cloth_sim.dress_status
    result = result_reference.open_result(dress.job_of(garment))
    final = result.last_shape(required=True)
    first = result.index['Xinit'] * 0.001
    pairs = result.stitches()
    assert result.info['solver']['name'] == 'NeDO', result.info
    assert len(pairs) >= 4 and np.isfinite(final).all()
    gap = lambda verts: np.linalg.norm(verts[pairs[:, 0]] - verts[pairs[:, 1]], axis=1).max()
    with (Path(result.path) / 's1' / result_names.FRAMES).open('rb') as stream:
        sewn = np.load(stream)[-1]
    metrics = dict(initial_gap_mm=gap(first) * 1000, sewing_gap_mm=gap(sewn) * 1000,
                   final_gap_mm=gap(final) * 1000, lowest_mm=final[:, 2].min() * 1000,
                   drop_mm=(first[:, 2].mean() - final[:, 2].mean()) * 1000,
                   rise_mm=np.ptp(final[:, 2]) * 1000)
    print(result.info['solver'], result.info['stage_steps'], metrics, flush=True)
    assert metrics['initial_gap_mm'] > 15 and metrics['sewing_gap_mm'] < 1 and metrics['final_gap_mm'] < 1, metrics
    assert metrics['drop_mm'] > 20 and metrics['rise_mm'] > 20 and metrics['lowest_mm'] >= -0.01, metrics
    np.testing.assert_allclose(dress.garment_co(bpy.context, garment), final, atol=2e-8)
    return garment


def verify_idle(directory=None):
    cls = dress.AC9_OT_SimDress
    assert cls.running() is None and cls._active_instance is None
    for timer in (dress._watch_run_window, dress._preload_tick, dress._wake_now):
        assert not bpy.app.timers.is_registered(timer), timer
    if directory is not None:
        assert not directory.exists(), directory


def gui_cases(source_file, standalone, before):
    cls = dress.AC9_OT_SimDress

    def press():
        assert bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') == {'FINISHED'}
        assert cls._active_instance is not None, bpy.context.scene.ac9_cloth_sim.dress_status
        return Path(cls._active_instance.info['dir'])

    def wait_for_step():
        while cls._active_instance is not None and cls._active_instance._frames_done < 3:
            yield
        assert cls._active_instance is not None, store.get(bpy.context)[0]

    def wait_until_idle():
        while cls._active_instance is not None:
            yield

    # Starting the same operator again is the panel's Stop button.
    directory = press()
    assert bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') == {'CANCELLED'}
    yield from wait_until_idle()
    verify_idle(directory)
    assert dress.garment(store.get(bpy.context)[0]) is None
    assert isolation_state(standalone) == before

    press()
    yield from wait_until_idle()
    garment = verify_drape()
    job = dress.job_of(garment)
    old_shape = dress.garment_co(bpy.context, garment)
    assert isolation_state(standalone)[:-3] == before[:-3]
    playback = isolation_state(standalone)

    directory = press()
    yield from wait_for_step()
    bpy.context.window.event_simulate(type='ESC', value='PRESS')
    yield from wait_until_idle()
    verify_idle(directory)
    assert dress.job_of(garment) == job
    np.testing.assert_array_equal(dress.garment_co(bpy.context, garment), old_shape)
    assert isolation_state(standalone) == playback

    directory = press()
    yield from wait_for_step()

    def failed_step(_depsgraph):
        raise nedo.NedoRunError('Injected NeDO step failure')

    cls._active_instance._run.step_frame = failed_step
    yield from wait_until_idle()
    verify_idle(directory)
    assert 'Injected NeDO step failure' in bpy.context.scene.ac9_cloth_sim.dress_status
    np.testing.assert_array_equal(dress.garment_co(bpy.context, garment), old_shape)

    directory = press()
    yield from wait_for_step()
    bpy.data.objects.remove(garment, do_unlink=True)
    yield from wait_until_idle()
    verify_idle(directory)
    assert dress.garment(store.get(bpy.context)[0]) is None
    assert isolation_state(standalone) == playback

    directory = press()
    yield from wait_for_step()
    bpy.ops.wm.open_mainfile(filepath=str(source_file))
    yield
    verify_idle(directory)
    assert dress.garment(store.get(bpy.context)[0]) is None

    directory = press()
    yield from wait_for_step()
    ac9_cloth_sim.unregister()
    verify_idle(directory)


def register_test_addons(zip_path, *, native):
    assert bpy.ops.extensions.package_install_files(filepath=str(Path(zip_path).resolve()), repo='user_default',
                                                    enable_on_install=True) == {'FINISHED'}
    require = nedo.require
    nedo.require = lambda preferences: require(preferences, use_native=native)
    step_frame = nedo.NedoRun.step_frame

    def checked_step(run, depsgraph=None):
        assert threading.current_thread() is threading.main_thread()
        return step_frame(run, depsgraph)

    nedo.NedoRun.step_frame = checked_step
    launches = []

    def forbid_processes(event, _args):
        if event in ('subprocess.Popen', 'os.posix_spawn', 'os.fork', 'os.exec', 'os.system'):
            launches.append(event)
            raise AssertionError(f'Unexpected process launch: {event}')

    sys.addaudithook(forbid_processes)
    ac9_cloth_sim.register()
    return launches


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    launches = register_test_addons(args[0], native='--numpy' not in args)
    dress.keep_frames = lambda _context=None: True
    standalone = fixture()
    before = isolation_state(standalone)
    work = tempfile.TemporaryDirectory(prefix='ac9-n4-')
    source_file = Path(work.name) / 'shoulder.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(source_file))
    if bpy.app.background:
        assert bpy.ops.ac9_cloth_sim.update_3d() == {'FINISHED'}
        verify_drape()
        verify_idle()
        assert isolation_state(standalone)[:-3] == before[:-3] and not launches
        work.cleanup()
        print('AC9 NeDO Simulate background passed', flush=True)
        return

    actions = gui_cases(source_file, standalone, before)
    deadline = time.monotonic() + 120

    def advance():
        try:
            assert time.monotonic() < deadline, 'Modal simulation did not finish'
            next(actions)
            return 0.02
        except StopIteration:
            assert not launches, launches
            assert 'newton' not in sys.modules and 'warp' not in sys.modules
            work.cleanup()
            print('AC9 NeDO Simulate modal passed', flush=True)
            bpy.ops.wm.quit_blender()
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(advance, first_interval=0.1, persistent=True)


if __name__ == '__main__':
    main()
