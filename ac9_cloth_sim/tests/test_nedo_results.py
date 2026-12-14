# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in a disposable Blender GUI profile with event simulation enabled.

    BLENDER_USER_RESOURCES="$(mktemp -d)" blender --factory-startup --offline-mode --enable-event-simulate \
        --python-exit-code 1 --python ac9_cloth_sim/tests/test_nedo_results.py -- /path/to/NeDO.zip [--numpy]
"""

from pathlib import Path
import json
import os
import shutil
import sys
import tempfile
import time
import traceback

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_nedo_simulate import fixture, register_test_addons, verify_drape, verify_idle
from ac9_cloth_sim import dress, export_retopo, garment_view, placed_view, store
from ac9_cloth_sim.core import job_workspace, result_names as RN
from ac9_cloth_sim import result_reference as RR


RUN = dress.AC9_OT_SimDress


def garment():
    return dress.garment(store.get(bpy.context)[0])


def positions(mesh):
    xyz = np.empty((len(mesh.vertices), 3), np.float32)
    mesh.vertices.foreach_get('co', xyz.ravel())
    return xyz


def world_shape(obj):
    matrix = np.asarray(obj.matrix_world)
    return dress.garment_co(bpy.context, obj) @ matrix[:3, :3].T + matrix[:3, 3]


def job(obj):
    return Path(dress.job_of(obj))


def start(button=None):
    result = (bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') if button is None
              else bpy.ops.ac9_cloth_sim.dress('EXEC_DEFAULT', mode=button))
    assert result in ({'FINISHED'}, {'RUNNING_MODAL'}), result
    assert RUN._active_instance is not None, bpy.context.scene.ac9_cloth_sim.dress_status
    return Path(RUN._active_instance.info['dir'])


def wait_until_idle():
    while RUN._active_instance is not None:
        yield
    verify_idle()


def assert_start(path, expected):
    result = RR.open_result(path)
    np.testing.assert_allclose(result.index['Xinit'] * .001, expected, atol=2e-7)
    assert result.info['solver']['name'] == 'NeDO'
    assert result.info['mode'] == 'CONTINUE'


def assert_export(expected, index, stitches):
    assert bpy.ops.ac9_cloth_sim.export_retopo('EXEC_DEFAULT', True) == {'FINISHED'}
    obj = bpy.data.objects[export_retopo.GUIDE_PREFIX + garment().name[len(dress.GARMENT_PREFIX):]]
    assert export_retopo.FLAT_SK in obj.data.shape_keys.key_blocks
    free = np.setdiff1d(np.arange(len(expected)), np.unique(stitches))
    flat = obj.data.shape_keys.key_blocks[export_retopo.FLAT_SK].data
    np.testing.assert_allclose([point.co[:2] for point in flat], (index['flat'] - index['flat'].min(0)) * .001,
                               atol=2e-8)
    np.testing.assert_allclose(positions(obj.data)[free], expected[free], atol=2e-7)


def cases(root, keep_frames):
    fixture()
    context = bpy.context
    assert bpy.ops.ac9_cloth_sim.show_placed(placed_only=True) == {'FINISHED'}
    piece = placed_view.objects(store.get(context)[0])['Left']
    piece.location.x += .003
    context.view_layer.update()
    adjusted_matrix = piece.matrix_world.copy()
    bpy.ops.ed.undo_push(message='Adjusted fixture')

    # Cancellation before a frame leaves the placed objects and their undo history intact.
    cancelled = start()
    assert RUN._active_instance._frames_done == 0
    assert bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') == {'CANCELLED'}
    yield from wait_until_idle()
    assert not cancelled.exists() and garment() is None
    assert placed_view.objects(store.get(context)[0])['Left'].matrix_world == adjusted_matrix

    original = start()
    yield from wait_until_idle()
    obj = verify_drape()
    result = RR.open_result(original)
    samples = result.info['frames_cached']
    assert samples == 1 + sum(result.info['stage_steps'])
    assert dress.result_info(obj)['playing']
    assert context.scene.frame_current == context.scene.frame_end == samples
    assert obj.get('ac9_garment_spec') == store.text(context)
    final = positions(obj.data)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert garment() is None and placed_view.objects(store.get(context)[0])['Left'].matrix_world == adjusted_matrix
    assert bpy.ops.ed.redo() == {'FINISHED'}
    obj = garment()
    assert job(obj) == original
    np.testing.assert_allclose(positions(obj.data), final, atol=2e-8)

    # Sample a settled seam before the end of drape and check real Blender playback.
    frame = 1 + result.info['stage_steps'][0] + 5
    context.scene.frame_set(frame)
    visible = world_shape(obj)
    np.testing.assert_allclose(visible, dress._pc2_frame(original / RN.PC2, frame - 1), atol=2e-8)
    assert np.linalg.norm(final - visible) > .01
    assert_export(visible, result.index, result.stitches())

    # A first save copies the actual result into the project. Remove the working copy before re-opening.
    saved = root / 'results.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(saved)) == {'FINISHED'}
    archive = root / 'AC9_ClothSim_jobs' / original.name
    assert Path(job_workspace.archived_path(original)) == archive
    original.rename(root / 'former-working-result')
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    yield
    obj = garment()
    assert job(obj) == archive and context.scene.frame_current == frame
    assert dress.result_info(obj)['playing']
    np.testing.assert_allclose(world_shape(obj), visible, atol=2e-8)

    # Cancel a continuation with valid solver frames. Keep the old job, playback and base mesh.
    cancelled = start('CONTINUE')
    while RUN._active_instance is not None and RUN._active_instance._frames_done < 3:
        yield
    assert RUN._active_instance is not None
    assert bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') == {'CANCELLED'}
    yield from wait_until_idle()
    assert not cancelled.exists() and job(obj) == archive
    np.testing.assert_allclose(world_shape(obj), visible, atol=2e-8)
    np.testing.assert_allclose(positions(obj.data), final, atol=2e-8)

    # Freeze the playing frame, make a small edit, and continue through the normal Simulate button.
    assert bpy.ops.ac9_cloth_sim.edit_frame('EXEC_DEFAULT', True, mode='EDIT') == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert dress.frozen(obj)
    np.testing.assert_allclose(positions(obj.data), visible, atol=2e-8)
    obj.data.vertices[0].co.z += .001
    obj.location.x += .002
    obj.data.uv_layers.new(name='Secondary UV')
    material = bpy.data.materials.new('Synthetic cloth material')
    obj.data.materials.append(material)
    context.view_layer.update()
    world = world_shape(obj)
    keep_frames[0] = False
    continuation = start()
    yield from wait_until_idle()
    obj = garment()
    assert job(obj) == continuation
    assert_start(continuation, world)
    assert not (continuation / RN.PC2).exists() and context.scene.frame_current == frame
    assert obj.select_get() and obj == context.view_layer.objects.active
    assert obj.get('ac9_garment_spec') == store.text(context)
    assert obj.data.attributes.get('ac9_piece') is not None
    assert 'Secondary UV' in obj.data.uv_layers and material in list(obj.data.materials)
    np.testing.assert_allclose(world_shape(obj), RR.open_result(continuation).last_shape(), atol=2e-7)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert job(garment()) == archive
    np.testing.assert_allclose(world_shape(garment()), world, atol=2e-7)
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert job(garment()) == continuation

    for selected in context.selected_objects:
        selected.select_set(False)
    assert bpy.ops.ac9_cloth_sim.reset('EXEC_DEFAULT', True) == {'FINISHED'}
    assert garment() is None
    assert placed_view.objects(store.get(context)[0])['Left'].matrix_world == adjusted_matrix
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert job(garment()) == continuation
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert garment() is None

    # An old result can have a stale layout with the same counts and its own PC2 and Newton files.
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    yield
    obj = garment()
    stale = root / 'legacy'
    shutil.copytree(archive, stale)
    legacy_info = dict(result.info)
    legacy_info.pop('solver')
    (stale / RN.JOB).write_text(json.dumps(legacy_info), encoding='utf-8')
    (stale / 's1' / 'live_checkpoint.npz').write_bytes(b'Legacy solver state')
    obj['ac9_job'] = str(stale)
    obj.modifiers.get('AC9_Drape').filepath = str(stale / RN.PC2)
    legacy_file = root / 'legacy.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(legacy_file))
    bpy.ops.wm.open_mainfile(filepath=str(legacy_file))
    yield
    obj = garment()
    np.testing.assert_allclose(world_shape(obj), visible, atol=2e-8)
    legacy_run = start()
    assert RUN._active_instance.info['mesh']['from_job'] == str(stale)
    np.testing.assert_allclose(RR.open_result(legacy_run).index['Xinit'] * .001, visible, atol=2e-7)
    assert bpy.ops.ac9_cloth_sim.update_3d('INVOKE_DEFAULT') == {'CANCELLED'}
    yield from wait_until_idle()
    assert not legacy_run.exists() and job(obj) == stale

    arrays = dict(result.index)
    arrays['flat'] = arrays['flat'] + 80
    np.savez(stale / RN.INDEX, **arrays)
    bpy.ops.wm.open_mainfile(filepath=str(legacy_file))
    yield
    obj = garment()
    assert dress.frozen(obj) and garment_view.indexed_result(obj, stale) is None
    np.testing.assert_allclose(world_shape(obj), final, atol=2e-8)
    assert_export(final, result.index, result.stitches())
    continuation = start()
    yield from wait_until_idle()
    assert_start(continuation, final)

    # Reopen without playback, then with only the .blend. Both retain the editable final shape.
    (archive / RN.PC2).unlink()
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    yield
    obj = garment()
    assert dress.frozen(obj) and job(obj) == archive
    np.testing.assert_allclose(world_shape(obj), final, atol=2e-8)
    archive.rename(root / 'former-project-result')
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    yield
    obj = garment()
    assert dress.frozen(obj) and dress.job_of(obj) is None and dress.has_result(obj)
    np.testing.assert_allclose(world_shape(obj), final, atol=2e-8)
    continuation = start()
    yield from wait_until_idle()
    assert_start(continuation, final)


def main():
    assert not bpy.app.background, 'Undo and modal cancellation require the Blender GUI'
    args = sys.argv[sys.argv.index('--') + 1:]
    launches = register_test_addons(args[0], native='--numpy' not in args)

    def reject_checkpoint_read(event, args):
        if event == 'open':
            path, _, flags = args
            if (isinstance(path, str) and Path(path).name == 'live_checkpoint.npz'
                    and (flags & os.O_ACCMODE) == os.O_RDONLY):
                raise AssertionError('The saved solver checkpoint was read')

    sys.addaudithook(reject_checkpoint_read)
    keep_frames = [True]
    dress.keep_frames = lambda _context=None: keep_frames[0]
    work = tempfile.TemporaryDirectory(prefix='ac9-n5-')
    actions = cases(Path(work.name).resolve(), keep_frames)
    deadline = time.monotonic() + 300

    def advance():
        try:
            assert time.monotonic() < deadline, 'NeDO results test timed out'
            next(actions)
            return .02
        except StopIteration:
            assert not launches and 'newton' not in sys.modules and 'warp' not in sys.modules
            work.cleanup()
            print('AC9 NeDO editable results passed', flush=True)
            bpy.ops.wm.quit_blender()
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
        return None

    bpy.app.timers.register(advance, first_interval=.1, persistent=True)


if __name__ == '__main__':
    main()
