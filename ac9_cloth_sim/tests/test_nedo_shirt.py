# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end avatar drape with the actual Simulate operator in a disposable profile.

BLENDER_USER_RESOURCES="$(mktemp -d)" blender -b --factory-startup --offline-mode \
    --python-exit-code 1 --python ac9_cloth_sim/tests/test_nedo_shirt.py -- /path/to/NeDO.zip

Pass a new output directory after the ZIP to retain the Blender scene and simulation frames.
Append --preview to check the preview schedule with the same geometry and tolerances.
With both extensions already enabled in the disposable profile, pass --installed
in place of the NeDO ZIP to test the packaged AC9 operator and adapter.
"""

import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time

import bpy
from mathutils import Matrix
from mathutils.bvhtree import BVHTree
import numpy as np

if '--installed' in sys.argv:
    from bl_ext.user_default.ac9_cloth_sim import draft_tool, dress, result_reference, store
    from bl_ext.user_default.ac9_cloth_sim.core import draft, recipe, result_names, spec
else:
    if __name__ == '__main__':
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from ac9_cloth_sim import draft_tool, dress, result_reference, store
    from ac9_cloth_sim.core import draft, recipe, result_names, spec


def create_shirt(context):
    """The N4 two-panel top, set clear of the full mannequin before the first substep."""
    assert bpy.ops.ac9_cloth_sim.new_pattern(name='Two-panel cotton top') == {'FINISHED'}
    garment = spec.loads(spec.dumps(store.get(context)[0]))
    side = [(216, 0), (188, 155), (133, 217), (132, 301), (169, 405), (87, 405)]
    front = side + [(74, 378), (55, 355), (30, 340), (0, 334)]
    back = side + [(74, 393), (55, 383), (30, 379), (0, 378)]
    angle = math.radians(22)
    sin, cos = math.sin(angle), math.cos(angle)
    for name, half, dx, y, sign in [('Front', front, 0, -82, 1), ('Back', back, 490, 28, -1)]:
        outline = half + [(-x, y_) for x, y_ in reversed(half[:-1])]
        draft.add_polygon(garment, [[dx + x, py] for x, py in outline], name=name)
        garment['placement'][name] = dict(
            guide=spec.FLAT, anchor=[dx, 405],
            flat=dict(o=[0, y, 1430], R=[[sign, 0, 0], [0, sign * sin, cos], [0, -sign * cos, sin]]))
    a, b = garment['pieces']

    def seam(name, i, j):
        first, second = a['edges'][i]['id'], b['edges'][j]['id']
        return dict(id=name, enabled=True,
                    a={'piece': 'Front', 'from': [first, 0.], 'to': [first, 1.], 'dir': 1},
                    b={'piece': 'Back', 'from': [second, 1.], 'to': [second, 0.], 'dir': -1})

    garment['symmetry'] = 'off'
    garment['seams'] = [seam('Right shoulder', 4, 13), seam('Left shoulder', 13, 4),
                        seam('Right side', 0, 17), seam('Left side', 17, 0)]
    draft_tool.commit(context, garment, ['Front', 'Back'])
    assert not recipe.drop_arms(garment)
    props = context.scene.ac9_cloth_sim
    props.mesh_size = 17
    props.floor = True
    props.preset = json.dumps({'cfg_override': {
        'substeps': 4, 'iterations': 6,
        's1': {'frames': 50, 'stitch_ramp_frames': 20}, 's2': {'frames': 72}, 's3': {'frames': 36}}})


def check_result(context, avatar):
    display = dress.garment(store.get(context)[0])
    result = result_reference.open_result(dress.job_of(display))
    assert result.info['solver']['name'] == 'NeDO'
    mode = context.scene.ac9_cloth_sim.nedo_quality
    assert result.info['settings']['nedo_quality'] == mode
    expected = [50, 54, 20] if mode == 'PREVIEW' else [50, 72, 36]
    assert list(result.info['stage_steps']) == expected
    faces = result.index['F'].tolist()
    assert len(faces) == 1982, len(faces)
    pairs = result.stitches()
    assert len(pairs) == 34, len(pairs)
    # FromObject uses local coordinates; the bundled avatar is placed at identity.
    assert avatar.matrix_world == Matrix.Identity(4)
    body = BVHTree.FromObject(avatar, context.evaluated_depsgraph_get())
    previous = result.index['Xinit'] * 0.001
    count = 0
    for stage in (1, 2, 3):
        frames = np.load(Path(result.path) / f's{stage}' / result_names.FRAMES)
        np.testing.assert_allclose(frames[0], previous, atol=1e-7)
        assert np.isfinite(frames).all()
        for frame in frames[0 if stage == 1 else 1:]:
            cloth = BVHTree.FromPolygons(frame.tolist(), faces, all_triangles=True)
            hits = body.overlap(cloth)
            assert not hits, f'Frame {count} has {len(hits)} intersecting body/cloth triangle pairs'
            count += 1
        previous = frames[-1]
        gap = np.linalg.norm(previous[pairs[:, 0]] - previous[pairs[:, 1]], axis=1).max() * 1000
        print(f'Stage {stage}, largest seam gap {gap:.3f} mm', flush=True)
        assert gap < 1.0
    assert count == 1 + sum(expected)
    np.testing.assert_allclose(dress.garment_co(context, display), previous, atol=1e-7)
    assert 1.10 < previous[:, 2].mean() < 1.28
    print(f"{result.info['solver']}: {len(faces)} triangles, {len(pairs)} stitches, "
          f"{count} samples clear of the full avatar", flush=True)


def run(folder):
    context = bpy.context
    for obj in list(context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    assert bpy.ops.ac9_cloth_sim.add_avatar() == {'FINISHED'}
    avatar = context.scene.ac9_cloth_sim.body
    evaluated = avatar.evaluated_get(context.evaluated_depsgraph_get())
    assert not any(modifier.type == 'DECIMATE' for modifier in avatar.modifiers)
    assert len(evaluated.data.vertices) == len(avatar.data.vertices) == 13380
    assert len(evaluated.data.polygons) == 13378
    create_shirt(context)
    assert context.scene.ac9_cloth_sim.nedo_quality == 'QUALITY'
    if '--preview' in sys.argv:
        context.scene.ac9_cloth_sim.nedo_quality = 'PREVIEW'
    dress.addon_prefs(context).keep_frames = True
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / 'placed.blend'))
    start = time.monotonic()
    assert bpy.ops.ac9_cloth_sim.update_3d() == {'FINISHED'}, context.scene.ac9_cloth_sim.dress_status
    print(f'AC9 Simulate took {time.monotonic() - start:.1f} seconds', flush=True)
    check_result(context, avatar)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / 'settled.blend'))


if __name__ == '__main__':
    if not os.environ.get('BLENDER_USER_RESOURCES') or not bpy.app.background:
        raise RuntimeError('Run in background Blender with a disposable profile')
    args = [arg for arg in sys.argv[sys.argv.index('--') + 1:] if arg != '--preview']
    if args[0] == '--installed':
        assert 'bl_ext.user_default.ac9_cloth_sim' in bpy.context.preferences.addons
        print(f'Installed operator source: {dress.__file__}', flush=True)
    else:
        assert bpy.ops.extensions.package_install_files(filepath=str(Path(args[0]).resolve()), repo='user_default',
                                                        enable_on_install=True) == {'FINISHED'}
        assert bpy.ops.preferences.addon_enable(module='ac9_cloth_sim') == {'FINISHED'}
    if len(args) > 1:
        output = Path(args[1]).resolve()
        output.mkdir()
        run(output)
    else:
        with tempfile.TemporaryDirectory(prefix='ac9-shirt-') as temp:
            run(Path(temp))
