# SPDX-License-Identifier: GPL-3.0-or-later
"""Run AC9 Phase and Local Sim against the installed NeDO ZIP in a fresh Blender profile.

Use the same Blender arguments as test_nedo_simulate.py, replacing the script path.
Background runs cover preparation and publication. GUI runs exercise Local Sim and Stop.
"""

import os
from pathlib import Path
import sys
import time
import traceback

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_nedo_simulate import fixture, register_test_addons, verify_idle
from ac9_cloth_sim import dress, draft_tool, placed_view, result_reference, selection, store
from ac9_cloth_sim.core import draft, spec


def update(garment):
    store.put(bpy.context, garment)
    bpy.context.view_layer.update()


def current_spec():
    return spec.loads(spec.dumps(store.get(bpy.context)[0]))


def result():
    obj = dress.garment(store.get(bpy.context)[0])
    return obj, result_reference.open_result(dress.job_of(obj))


def phase():
    assert bpy.ops.ac9_cloth_sim.update_3d() == {'FINISHED'}
    return result()


def refuse(message, mode='START'):
    context = bpy.context
    before = store.text(context).as_string()
    objects = tuple((ob, ob.data) for ob in context.scene.objects if ob.type == 'MESH')
    try:
        outcome = bpy.ops.ac9_cloth_sim.dress(mode=mode)
    except RuntimeError as exc:
        assert message in str(exc), str(exc)
    else:
        assert outcome == {'CANCELLED'}, outcome
        assert message in context.scene.ac9_cloth_sim.dress_status
    assert store.text(context).as_string() == before
    assert tuple((ob, ob.data) for ob in context.scene.objects if ob.type == 'MESH') == objects
    verify_idle()


def ensure_placement():
    context = bpy.context
    garment = store.get(context)[0]
    prepared = dress.prepare(context, context.scene.ac9_cloth_sim.mesh_size, shapes_only=True)
    placed_view.build(context, garment, prepared['pat'], prepared['tris'], prepared['X'], prepared['pairs'])
    context.view_layer.update()
    return placed_view.objects(garment)


def cases():
    context = bpy.context
    props = context.scene.ac9_cloth_sim
    dress.keep_frames = lambda _context=None: True
    original = current_spec()
    placed = ensure_placement()
    selection.select_placed(context, original, ['Left'])
    props.local_gravity = True
    untouched = placed_view._world_co(placed['Right'])
    start = placed_view._world_co(placed['Left'])
    assert bpy.ops.ac9_cloth_sim.dress(mode='LOCAL') == {'FINISHED'}
    assert dress.garment(original) is None
    assert placed_view.from_sim(placed['Left'])
    assert placed_view._world_co(placed['Left'])[:, 2].mean() < start[:, 2].mean() - 0.02
    np.testing.assert_array_equal(placed_view._world_co(placed['Right']), untouched)
    assert placed_view.restore_local_inputs(original, {'Left'}) == {'Left'}
    np.testing.assert_allclose(placed_view._world_co(placed['Left']), start, atol=2e-8)

    props.body = None
    frozen = current_spec()
    spec.set_piece_state(frozen['pieces'][0], 'freeze')
    update(frozen)
    obj, first = phase()
    split = first.index['offs'][1]
    end = first.last_shape(required=True)
    np.testing.assert_allclose(end[:split], first.index['Xinit'][:split] * 0.001, atol=2e-8)
    assert np.ptp(end[split:, 2]) > 0.02
    sample = first.info['stage_steps'][0] + 3
    context.scene.frame_set(sample + 1)
    assert dress.phase_point(context, obj)['frame'] == 3
    cache = dress._drape(obj)
    path = cache.filepath
    cache.filepath = path + '.missing'
    assert dress.phase_point(context, obj) is None
    cache.filepath = path
    shown = dress.shown_shape(context, obj)
    obj, resumed = phase()
    assert resumed.info['phase_from']['stage'] == 1 and resumed.info['phase_from']['frame'] == 3
    assert resumed.info['phase_from']['prefix'] == 0
    assert resumed.info['stage_steps'][0] == first.info['stage_steps'][1] - 3
    np.testing.assert_allclose(resumed.index['Xinit'], shown, atol=0.001)
    context.scene.frame_set(4)
    assert dress.phase_point(context, obj)['frame'] == 6
    selection.project(context, ['Right'])
    shown = dress.shown_shape(context, obj)
    assert bpy.ops.ac9_cloth_sim.dress(mode='LOCAL') == {'FINISHED'}
    _, local = result()
    assert local.info['kind'] == 'local' and local.info['frames_cached'] == 0
    np.testing.assert_allclose(local.last_shape(required=True)[:split] * 1000, shown[:split], atol=0.001)

    layer = current_spec()
    layer['pieces'][1]['layer'] = 1
    update(layer)
    refuse('layers')
    attachment = current_spec()
    attachment['pieces'][1].pop('layer')
    attachment['attach'] = [dict(id='Tape test', seam='Middle', tape='Body tape')]
    update(attachment)
    refuse('body tape attachment Tape test')
    folded_seam = current_spec()
    folded_seam.pop('attach')
    folded_seam['folds'] = [dict(seam='Middle', deg=45, turn='Right')]
    update(folded_seam)
    refuse('seam fold angles')

    fasten = original
    middle = fasten['seams'][0]
    middle['enabled'] = False
    fasten['tacks'] = [dict(a='Left', pa=[140, 80], b='Right', pb=[160, 80])]
    fasten['buttons'] = [dict(id='B1', piece='Left', pt=[140, 110], hole=dict(piece='Right', pt=[160, 110])),
                         dict(id='B2', piece='Left', pt=[140, 140], hole=dict(piece='Right', pt=[160, 140]), fastened=False)]
    fasten['zippers'] = [dict(id='Z1', a=dict(piece='Left', edges=[middle['a']['from'][0]]),
                            b=dict(piece='Right', edges=[middle['b']['from'][0]]), closed=0.2, pitch=20)]
    update(fasten)
    assert bpy.ops.ac9_cloth_sim.dress(mode='START') == {'FINISHED'}
    _, fastened = result()
    assert len(fastened.stitches()) == 0
    final = fastened.last_shape(required=True)
    flat = fastened.index['flat']
    first_right = fastened.index['offs'][1]
    for y, closed in [(0, True), (80, True), (110, True), (140, False)]:
        left = np.linalg.norm(flat[:first_right] - [140, y], axis=1).argmin()
        right = first_right + np.linalg.norm(flat[first_right:] - [160, y], axis=1).argmin()
        gap = np.linalg.norm(final[left] - final[right])
        assert (gap < 0.003 if closed else gap > 0.004), (y, gap)
    verify_idle()


def mirrored_panels():
    context = bpy.context
    assert bpy.ops.ac9_cloth_sim.new_pattern(name='Synthetic mirrored panels') == {'FINISHED'}
    garment = current_spec()
    draft.add_polygon(garment, [[0, 0], [120, 0], [120, 100], [0, 100]], name='Swatch')
    garment['placement']['Swatch'] = dict(guide=spec.FLAT, flat=dict(o=[100, 0, 100], R=np.eye(3).tolist()),
                                          anchor=[60, 50])
    twin = draft.mirror_copy(garment, 'Swatch')
    garment['symmetry'] = 'place'
    draft_tool.commit(context, garment, ['Swatch', twin])
    obj, mirror = phase()
    assert mirror.names == ['Swatch', twin]
    xyz = mirror.index['Xinit']
    split = mirror.index['offs'][1]
    np.testing.assert_allclose(xyz[:split] * [-1, 1, 1], xyz[split:], atol=0.001)
    assert len(obj.data.vertices) == len(xyz)
    garment['symmetry'] = 'twins'
    update(garment)
    refuse('cannot maintain mirror symmetry')


def modal():
    context = bpy.context
    props = context.scene.ac9_cloth_sim
    props.local_gravity = True
    objects = ensure_placement()
    selection.select_placed(context, current_spec(), ['Left'])
    right = placed_view._world_co(objects['Right'])
    assert bpy.ops.ac9_cloth_sim.dress('INVOKE_DEFAULT', mode='LOCAL') == {'RUNNING_MODAL'}
    deadline = time.monotonic() + 60
    stopping = False

    def check():
        nonlocal stopping
        try:
            run = dress.AC9_OT_SimDress._active_instance
            assert time.monotonic() < deadline, 'Local Sim did not stop'
            if not stopping:
                assert run is not None and not placed_view.from_sim(objects['Left'])
                if run._frames_done >= 3:
                    assert bpy.ops.ac9_cloth_sim.update_3d() == {'CANCELLED'}
                    stopping = True
            elif run is None:
                assert placed_view.from_sim(objects['Left'])
                np.testing.assert_array_equal(placed_view._world_co(objects['Right']), right)
                verify_idle()
                print('AC9 NeDO Local Sim modal passed', flush=True)
                bpy.ops.wm.quit_blender()
                return None
            return 0.02
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(check, first_interval=0.05)


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:]
    launches = register_test_addons(args[0], native='--numpy' not in args)
    fixture()
    if bpy.app.background:
        cases()
        mirrored_panels()
        assert not launches
        print('AC9 NeDO garment controls passed', flush=True)
    else:
        modal()
