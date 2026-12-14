# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the NeDO 1.6.2 native ZIP for this platform in a disposable profile.

BLENDER_USER_RESOURCES="$(mktemp -d)" blender -b --factory-startup --offline-mode \
  --python-exit-code 1 --python ac9_cloth_sim/tests/test_nedo_cloth.py -- <NeDO ZIP>
"""

from copy import deepcopy
import os
from pathlib import Path
import sys
import unittest

import bpy
import numpy as np

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim import nedo, placed_view
from ac9_cloth_sim.core.prepare_plan import assemble


SUBSTEPS = 6
FLOOR_TOLERANCE_M = 0.00001


def panel_grid(size):
    flat = np.array([(20.0 * x, 20.0 * y) for y in range(size) for x in range(size)])
    faces = []
    for row in range(size - 1):
        for col in range(size - 1):
            corner = row * size + col
            faces.extend(((corner, corner + 1, corner + size + 1),
                          (corner, corner + size + 1, corner + size)))
    return flat, np.array(faces, dtype=np.int32)


def two_panels(*, size=8, sewn=True):
    """Return the pattern, per-piece triangles, and world-mm start for the N2 fixture."""
    flat, faces = panel_grid(size)
    right = flat + (20.0 * size, 0)
    pairs = np.array([(0, row * size + size - 1, 1, row * size) for row in range(size)], dtype=np.int32)
    empty = np.empty((0, 4), dtype=np.int32)
    pattern = dict(names=['Left', 'Right'], V0=flat, V1=right,
                   stitch=pairs if sewn else empty, stitch_off=empty if sewn else pairs,
                   stitch_seam=np.full(size, 'S1') if sewn else np.empty(0, dtype=str),
                   stitch_off_seam=np.empty(0, dtype=str) if sewn else np.full(size, 'S1'))
    start = [np.column_stack((xy, np.full(len(xy), 100.0))) for xy in (flat, right)]
    return pattern, [faces, faces.copy()], start


def stitch_gaps(frame, pairs):
    return np.linalg.norm(frame[pairs[:, 0]] - frame[pairs[:, 1]], axis=1)


def mesh_coords(obj):
    coords = np.empty(3 * len(obj.data.vertices), dtype=np.float32)
    obj.data.vertices.foreach_get('co', coords)
    return coords.reshape(-1, 3)


@unittest.skipUnless(__name__ == '__main__', 'Run with a native NeDO ZIP and a disposable Blender profile')
class NedoClothTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.installations = [nedo.require(bpy.context.preferences, use_native=choice) for choice in (True, False)]

    def cloth(self, installation, plan, **overrides):
        settings = dict(tri_ke=12.0, tri_ka=24.0, cloth_friction=0.65,
                        dt=1 / (30 * SUBSTEPS), iterations=6, stitch_stiffness=100.0,
                        enable_self_collision=True, enable_joint_body_dat=True)
        config = installation.core.SimConfig(**(settings | overrides))
        run = nedo.NedoCloth(installation, plan, config)
        self.assertEqual(run.solver.backend_name, installation.backend_name)
        self.assertEqual(run.solver.config.use_native, installation.is_native)
        self.assertTrue(config.use_native)
        return run

    def make_mesh(self, name, vertices, triangles):
        mesh = bpy.data.meshes.new(name)
        self.addCleanup(bpy.data.meshes.remove, mesh)
        mesh.from_pydata(vertices, [], triangles)
        obj = bpy.data.objects.new(name, mesh)
        self.addCleanup(bpy.data.objects.remove, obj, do_unlink=True)
        bpy.context.scene.collection.objects.link(obj)
        return obj

    def floor(self, z=0.0):
        obj = self.make_mesh('Floor', [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)],
                             [(0, 1, 2), (2, 3, 0)])
        obj.location.z = z
        return obj

    def simulate(self, run, floor):
        depsgraph = bpy.context.evaluated_depsgraph_get()
        initial = run.positions_world_m()
        min_z = float(initial[:, 2].min())
        for _ in range(20):
            run.begin_frame([floor], depsgraph)
            for index in range(SUBSTEPS):
                run.step_substep(index, SUBSTEPS)
                frame = run.positions_world_m()
                min_z = min(min_z, float(frame[:, 2].min()))
        return frame, min_z

    def test_two_panel_sewing_and_settling(self):
        inputs = two_panels()
        before = deepcopy(inputs)
        plan = assemble(*inputs)
        plan_before = deepcopy(vars(plan))
        source = self.make_mesh('Panels', (plan.initial * 0.001).tolist(), plan.triangles.tolist())
        source_before = mesh_coords(source)
        floor = self.floor()
        ignored_collider = self.floor(0.097)
        ignored_collider.nedo_obj.role = 'COLLIDER'
        frame_number = bpy.context.scene.frame_current

        self.assertEqual([item.is_native for item in self.installations], [True, False])
        self.assertEqual(plan.names, ['Left', 'Right'])
        self.assertEqual(plan.offsets, [0, 64])
        self.assertEqual(plan.initial.shape, (128, 3))
        self.assertEqual(plan.triangles.shape, (196, 3))
        np.testing.assert_array_equal(plan.face_pieces, np.repeat([0, 1], 98))
        rows = np.arange(8) * 8
        np.testing.assert_array_equal(plan.stitches, np.column_stack((rows + 7, rows + 64)))

        runs = [self.cloth(installation, plan) for installation in self.installations]
        for name in ('solver', 'state', 'colliders'):
            self.assertIsNot(getattr(runs[0], name), getattr(runs[1], name))
        for run in runs:
            with self.subTest(backend=run.solver.backend_name):
                model = run.solver.model
                expected_rest = np.column_stack((plan.flat[:, 0], np.zeros(128), -plan.flat[:, 1])) * 0.001
                np.testing.assert_array_equal(model.rest, expected_rest.astype(np.float32))
                np.testing.assert_array_equal(model.faces, plan.triangles)
                np.testing.assert_array_equal(model.stitch_indices, np.column_stack((rows + 7, rows + 64, rows + 64)))
                np.testing.assert_array_equal(model.stitch_ratios, np.zeros(8))
                np.testing.assert_array_equal(run.positions_world_m(), (plan.initial * 0.001).astype(np.float32))
                np.testing.assert_allclose(stitch_gaps(run.positions_world_m(), plan.stitches), 0.02, rtol=0, atol=2e-8)

                frame, min_z = self.simulate(run, floor)
                gap = float(stitch_gaps(frame, plan.stitches).max())
                mean_z = float(frame[:, 2].mean())
                print(f'{run.solver.backend_name}  maximum gap {gap * 1000:.4f} mm  '
                      f'mean height {mean_z * 1000:.3f} mm  minimum clearance {min_z * 1000:.3f} mm',
                      flush=True)
                self.assertLess(gap, 0.001)
                self.assertLess(mean_z, 0.010)
                self.assertGreaterEqual(min_z, -FLOOR_TOLERANCE_M)
                _, collider_vertices, collider_faces = run.colliders.combined_mesh_substep(0, 1)
                self.assertEqual(len(collider_faces), 2)
                np.testing.assert_array_equal(collider_vertices[:, 1], np.zeros(4))
                np.testing.assert_array_equal(mesh_coords(source), source_before)
                self.assertTrue(all(not edge.is_loose for edge in source.data.edges))
                self.assertEqual(bpy.context.scene.frame_current, frame_number)

        for key, value in before[0].items():
            np.testing.assert_array_equal(inputs[0][key], value)
        for current, original in zip(inputs[1] + inputs[2], before[1] + before[2]):
            np.testing.assert_array_equal(current, original)
        for key, value in plan_before.items():
            np.testing.assert_array_equal(getattr(plan, key), value)
        self.assertEqual(ignored_collider.nedo_obj.role, 'COLLIDER')

    def test_disabled_seam_does_not_pull_panels_together(self):
        pattern, triangles, start = two_panels(sewn=False)
        plan = assemble(pattern, triangles, start)
        disabled = assemble(dict(pattern, stitch=pattern['stitch_off']), triangles, start).stitches
        floor = self.floor()
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = self.cloth(installation, plan)
                self.assertEqual(run.solver.model.stitch_indices.shape, (0, 3))
                frame, min_z = self.simulate(run, floor)
                self.assertGreater(float(stitch_gaps(frame, disabled).min()), 0.010)
                self.assertGreaterEqual(min_z, -FLOOR_TOLERANCE_M)

    def test_transformed_single_panel_and_floor(self):
        flat, faces = panel_grid(8)
        # Bend the placed panel slightly while its source pattern remains flat.
        local = np.column_stack((flat * 0.001, 0.004 * (flat[:, 0] / 140.0) ** 2))
        source = self.make_mesh('Unsewn panel', local.tolist(), faces.tolist())
        attr = source.data.attributes.new(placed_view.FLAT_ATTR, 'FLOAT2', 'POINT')
        attr.data.foreach_set('vector', flat.astype(np.float32).ravel())
        source.location = (0.25, -0.12, 0.125)
        source.rotation_euler.z = np.pi / 2
        source.scale = (1.2, 0.8, 1.0)
        floor = self.floor(0.025)
        floor.scale = (1.5, 2, 1)
        bpy.context.view_layer.update()

        pattern_xy, cloth_faces, world_mm = placed_view.hand_shape(source)
        pattern = dict(names=['Unsewn panel'], V0=pattern_xy, stitch=np.empty((0, 4), dtype=np.int32))
        plan = assemble(pattern, [cloth_faces], [world_mm])
        expected_world_m = np.column_stack((0.25 - 0.8 * local[:, 1], -0.12 + 1.2 * local[:, 0],
                                            0.125 + local[:, 2]))
        source_before = mesh_coords(source)
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = self.cloth(installation, plan)
                self.assertEqual(run.solver.model.stitch_indices.shape, (0, 3))
                np.testing.assert_allclose(run.positions_world_m(), expected_world_m, rtol=0, atol=5e-8)
                np.testing.assert_array_equal(run.solver.model.rest[:, 1], np.zeros(len(flat)))
                frame, min_z = self.simulate(run, floor)
                self.assertGreaterEqual(min_z, 0.025 - FLOOR_TOLERANCE_M)
                self.assertLess(float(frame[:, 2].mean()), 0.035)
                np.testing.assert_array_equal(mesh_coords(source), source_before)

    def test_large_mesh_preserves_vertex_and_triangle_order_after_step(self):
        plan = assemble(*two_panels(size=33, sewn=False))
        self.assertGreater(len(plan.initial), 2048)
        expected = plan.initial * 0.001
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = self.cloth(installation, plan, enable_self_collision=False, iterations=1, gravity=0.0)
                np.testing.assert_array_equal(run.solver.model.faces, plan.triangles)
                np.testing.assert_array_equal(run.positions_world_m(), expected.astype(np.float32))
                run.step_substep(0, 1)
                frame = run.positions_world_m()
                # Allow the learned step to relax the cloth, with a bound well
                # below the 20 mm spacing between distinct input vertices.
                np.testing.assert_allclose(frame, expected, rtol=0, atol=0.001)
                frame[0] = np.nan
                self.assertTrue(np.isfinite(run.positions_world_m()).all())


if __name__ == '__main__':
    if not os.environ.get('BLENDER_USER_RESOURCES'):
        raise RuntimeError('Set BLENDER_USER_RESOURCES to a disposable profile')
    arguments = sys.argv[sys.argv.index('--') + 1:]
    zip_path = Path(arguments[0]).resolve(strict=True)
    result = bpy.ops.extensions.package_install_files(
        filepath=str(zip_path), repo='user_default', enable_on_install=True,
    )
    if result != {'FINISHED'}:
        raise RuntimeError('Could not install NeDO in the test profile')
    print(f'Blender {bpy.app.version_string}  NeDO {nedo.SUPPORTED_VERSION}', flush=True)
    result = unittest.main(argv=[__file__, *arguments[1:]], verbosity=2, exit=False).result
    if not result.wasSuccessful():
        raise RuntimeError('NeDO cloth tests failed')
