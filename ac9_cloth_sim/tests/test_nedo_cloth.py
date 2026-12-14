# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the NeDO 1.6.2 native ZIP for this platform in a disposable profile.

BLENDER_USER_RESOURCES="$(mktemp -d)" blender -b --factory-startup --offline-mode \
  --python-exit-code 1 --python ac9_cloth_sim/tests/test_nedo_cloth.py -- <NeDO ZIP>
"""

from copy import deepcopy
from dataclasses import replace
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import bpy
import numpy as np

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim import nedo, placed_view
from ac9_cloth_sim.core import fabric, presets, recipe, spec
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

    def stages(self, plan, *, garment=None, rings=(), frames=None):
        if garment is None:
            garment = dict(pieces=[{'name': name} for name in plan.names], seams=[])
            fabric.add_default(garment, 'poplin')
        settings = presets.resolve('', environ={})
        settings.update(fabric.garment_values(fabric.default_fabric(garment)))
        kind, stages = presets.build_nedo_stages(garment, plan.names, rings, 20.0, settings)
        self.assertEqual(kind, 'generic')
        if frames:
            stages = [(label, dict(cfg, frames=count, fps=30, substeps=SUBSTEPS, iterations=6,
                                   stitch_ramp_frames=min(6, cfg.get('stitch_ramp_frames', 0))))
                      for (label, cfg), count in zip(stages, frames, strict=True)]
        return stages

    def single_panel(self, size=5):
        flat, faces = panel_grid(size)
        return assemble(dict(names=['Swatch'], V0=flat, stitch=np.empty((0, 4), dtype=int)),
                        [faces], [np.column_stack((flat, np.full(len(flat), 100.0)))])

    def test_crease_and_directional_elastic_change_the_solved_shape(self):
        panel = self.single_panel()
        line = np.flatnonzero(panel.flat[:, 0] == 40)
        label, cfg = self.stages(panel, frames=(40, 1, 1))[0]
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                folded = nedo.NedoRun(installation, panel,
                                      [(label, dict(cfg, fold_deg={'Swatch|crease': 45}, fold_ke_scale=10))],
                                      fold_lines={'Swatch|crease': line})
                elastic = nedo.NedoRun(installation, panel, [(label, dict(cfg, frames=90, vel_damp=0.7, elastic=[
                    dict(piece='Swatch', ratio=0.9, dir=[1, 0], ke_scale=0.6, start=1, frames=30)]))])
                for run in (folded, elastic):
                    while not run.finished:
                        run.step_frame()
                xyz = folded.positions_world_m()
                self.assertGreater(float(xyz[line, 2].mean() - xyz[panel.flat[:, 0] == 0, 2].mean()), 0.003)
                # Measure material edges in 3D. A freely suspended swatch can rotate.
                grid = elastic.positions_world_m().reshape(5, 5, 3)
                across = np.linalg.norm(np.diff(grid, axis=0), axis=2).mean()
                along = np.linalg.norm(np.diff(grid, axis=1), axis=2).mean()
                self.assertAlmostEqual(float(along), 0.018, delta=0.0005)
                self.assertAlmostEqual(float(across), 0.020, delta=0.0005)
                np.testing.assert_array_equal(panel.initial[:, 2], 100)

    def test_ease_varies_by_distance_and_by_notch_segment(self):
        panel = self.single_panel()
        label, cfg = self.stages(panel, frames=(1, 1, 1))[0]
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, panel, [(label, dict(cfg, ease=[
                    dict(piece='Swatch', seam_flat=[[0, 0], [40, 0], [80, 0]], s0=[0.8, 1.0], w=30)]))])
                model = run._cloth.solver.model
                run.step_frame()
                changed = np.any(abs(run._cloth.state.dm_inv_runtime - model.dm_inverse) > 0.001, axis=(1, 2))
                centers = panel.flat[panel.triangles].mean(1)
                np.testing.assert_array_equal(changed, (centers[:, 0] < 40) & (centers[:, 1] < 30))

    def test_recipe_sews_at_zero_gravity_before_draping_and_honors_no_support(self):
        plan = assemble(*two_panels(size=5))
        stages = self.stages(plan, frames=(12, 18, 6))
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, plan, stages, floor=True)
                floating = nedo.NedoRun(installation, plan, stages)
                self.assertFalse(run.no_support)
                self.assertTrue(floating.no_support)
                for _ in range(12):
                    self.assertEqual(run._cloth.solver.config.gravity, 0)
                    sewn = run.step_frame()
                    np.testing.assert_array_equal(floating.step_frame(), sewn)
                # Sewing can bend the panels. They should still be suspended well above the floor.
                self.assertGreater(sewn[:, 2].min(), 0.07)
                self.assertLess(stitch_gaps(sewn, plan.stitches).max(), 0.001)
                self.assertTrue(floating.finished)
                self.assertEqual(run.stage_label, stages[1][0])
                self.assertEqual(run._cloth.solver.config.gravity, 9.81)
                while not run.finished:
                    frame = run.step_frame()
                    self.assertGreaterEqual(frame[:, 2].min(), -FLOOR_TOLERANCE_M)
                self.assertLess(frame[:, 2].mean(), 0.010)
                np.testing.assert_array_equal(floating.positions_world_m(), sewn)

    def test_stages_activate_pieces_and_enable_delayed_seams(self):
        pattern, faces, start = two_panels(size=4)
        plan = assemble(pattern, faces, start)
        stages = self.stages(plan, rings=['Left'], frames=(4, 8, 8))
        stages[1][1]['stitch_delay'] = [{'seam': 'S1', 'start': 3, 'frames': 2}]
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, plan, stages, floor=True,
                                   stitch_seams=pattern['stitch_seam'])
                self.assertEqual(len(run._cloth.state.positions), plan.offsets[1])
                expected = (plan.initial * 0.001).astype(np.float32)
                for _ in range(4):
                    sewn = run.step_frame()
                    np.testing.assert_array_equal(sewn[16:], expected[16:])
                self.assertEqual(len(run._cloth.state.positions), len(expected))
                for _ in range(3):
                    run.step_frame()
                    self.assertEqual(len(run._cloth.solver.model.stitch_indices), 0)
                frame = run.step_frame()
                self.assertEqual(len(run._cloth.solver.model.stitch_indices), len(plan.stitches))
                np.testing.assert_array_equal(frame[:16], sewn[:16])

    def test_pinned_swatch_and_fabric_scales(self):
        plan = self.single_panel()
        stages = self.stages(plan, frames=(2, 12, 2))
        expected = (plan.initial * 0.001).astype(np.float32)
        pins = list(range(5))
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, plan, stages, floor=True, pin_vertices=pins)
                for _ in range(10):
                    frame = run.step_frame()
                    np.testing.assert_array_equal(frame[pins], expected[pins])
                self.assertLess(frame[-5:, 2].mean(), 0.075)
                self.assertAlmostEqual(run._cloth.solver.config.density, 0.14)

        plan = assemble(*two_panels(size=4, sewn=False))
        garment = dict(pieces=[{'name': name} for name in plan.names], seams=[])
        fabric.add_default(garment, 'poplin')
        jersey = fabric.add_from_preset(garment, 'jersey')
        garment['pieces'][1].update(fabric_id=jersey, bond={'weight_gsm': 40.0, 'bending_uNm': 15.0})
        stages = self.stages(plan, garment=garment, frames=(3, 3, 3))
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, plan, stages)
                model = run._cloth.solver.model
                np.testing.assert_allclose(model.vertex_density_scale[:16], 1.0)
                np.testing.assert_allclose(model.vertex_density_scale[16:], 0.1655 / 0.14)
                np.testing.assert_allclose(model.face_tri_ke_scale[18:], np.sqrt((280 / 3000) * (26 / 29)))
                np.testing.assert_allclose(model.face_tri_ka_scale[18:], 280 / 3000)
                np.testing.assert_allclose(model.hinge_edge_ke_scale[model.bending_indices[:, 0] >= 16],
                                           15.65 / 6)
                self.assertTrue(np.isfinite(run.step_frame()).all())

    def test_self_contact_holds_a_swatch_above_a_pinned_layer(self):
        pattern, faces, start = two_panels(size=5, sewn=False)
        start[1] = start[0].copy()
        start[1][:, 2] += 14
        plan = assemble(pattern, faces, start)
        falling = assemble(dict(pattern, names=['Right'], V0=pattern['V1']), [faces[1]], [start[1]])
        stages = self.stages(plan, frames=(2, 14, 3))
        falling_stages = self.stages(falling, frames=(2, 14, 3))
        floor = self.floor(-0.8)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                args = dict(obstacles=[floor], depsgraph=depsgraph)
                collision = nedo.NedoRun(installation, plan, stages, pin_vertices=range(25), **args)
                control = nedo.NedoRun(installation, falling, falling_stages, **args)
                for _ in range(8):
                    supported = collision.step_frame(depsgraph)
                    crossing = control.step_frame(depsgraph)
                self.assertGreater(supported[25:, 2].min(), 0.099)
                self.assertLess(crossing[:, 2].mean(), 0.081)

    def test_body_crossing_between_vertices_identifies_only_the_pierced_panel(self):
        plan = assemble(*two_panels(size=4))
        # A small vertical face pierces a cloth triangle without hitting any vertex.
        body = self.make_mesh('Body', [(0.002, 0.006, 0.09), (0.009, 0.006, 0.09),
                                       (0.006, 0.006, 0.11)], [(0, 1, 2)])
        stages = self.stages(plan, frames=(12, 6, 3))
        for installation in self.installations:
            body.location.x = 0
            run = nedo.NedoRun(installation, plan, stages, body=body,
                               depsgraph=bpy.context.evaluated_depsgraph_get())
            self.assertEqual(run.start_crossings, ('Left',))
            np.testing.assert_allclose(run.positions_world_m(), plan.initial * 0.001)
            body.location.x = 1
            clear = nedo.NedoRun(installation, plan, stages, body=body,
                                 depsgraph=bpy.context.evaluated_depsgraph_get())
            self.assertFalse(clear.start_crossings)
            ramp = stages[0][1]['stitch_ramp_frames']
            self.assertGreater(ramp, 1)
            for i in range(ramp):
                clear.step_frame(bpy.context.evaluated_depsgraph_get())
                expected = clear._base_stiffness * ((i + 1) / ramp) ** 3
                self.assertAlmostEqual(clear._cloth.solver.config.stitch_stiffness, expected)

    def test_moving_obstacle_contacts_use_evaluated_positions_and_displacement(self):
        plan = self.single_panel()
        obstacle = self.floor(0.091)
        stages = self.stages(plan, frames=(10, 3, 3))
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                obstacle.location.z = 0.091
                depsgraph = bpy.context.evaluated_depsgraph_get()
                run = nedo.NedoRun(installation, plan, stages, obstacles=[obstacle], depsgraph=depsgraph)
                run._cloth.begin_frame(run._surfaces(depsgraph, ()), None)
                self.assertIsNotNone(run._cloth._static_mesh)
                for i in range(6):
                    obstacle.location.z = 0.094 + i * 0.003
                    frame = run.step_frame(bpy.context.evaluated_depsgraph_get())
                    self.assertIsNone(run._cloth._static_mesh)
                    self.assertGreaterEqual(frame[:, 2].min(), obstacle.location.z - FLOOR_TOLERANCE_M)
                previous, current, _ = run.colliders.combined_mesh_substep(0, 1 / SUBSTEPS)
                np.testing.assert_allclose(current[:, 1] - previous[:, 1], 0.003 / SUBSTEPS, atol=1e-7, rtol=0)
                self.assertGreater(frame[:, 2].mean(), 0.110)

    def test_avatar_supports_cloth_and_masks_only_the_body(self):
        asset = Path(__file__).resolve().parents[1] / 'avatar.blend'
        with bpy.data.libraries.load(str(asset)) as (source, loaded):
            self.assertIn('AC9 Avatar', source.objects)
            loaded.objects = ['AC9 Avatar']
        avatar, = loaded.objects
        self.addCleanup(bpy.data.objects.remove, avatar, do_unlink=True)
        bpy.context.scene.collection.objects.link(avatar)
        # Keep the bundled avatar's shape with fewer triangles for the NumPy test.
        avatar.modifiers.new('Collider test resolution', 'DECIMATE').ratio = 0.08
        floor = self.floor(-0.05)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = avatar.evaluated_get(depsgraph)
        world = mesh_coords(evaluated)
        top = world[world[:, 2].argmax()]
        plan = self.single_panel(size=3)
        start = plan.initial.copy()
        start[:, :2] += top[:2] * 1000 - 20
        start[:, 2] = top[2] * 1000 + 35
        plan = replace(plan, initial=start)
        stages = self.stages(plan, frames=(3, 9, 3))
        # Use an arm guide on the right side below the head. The second stage restores the full body.
        stages[0][1]['drop_arms'] = [[250, 0, 900, 0, 0, 1, 190, 150, 1400]]
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, plan, stages, body=avatar, obstacles=[floor],
                                   depsgraph=depsgraph)
                _, _, full = run.colliders.combined_mesh_substep(0, 1)
                sewn = run.step_frame(depsgraph)
                _, _, masked = run.colliders.combined_mesh_substep(0, 1)
                self.assertLess(len(masked), len(full))
                np.testing.assert_array_equal(masked[-2:] - masked[-2:].min(), full[-2:] - full[-2:].min())
                for _ in range(11):
                    frame = run.step_frame(depsgraph)
                _, _, restored = run.colliders.combined_mesh_substep(0, 1)
                np.testing.assert_array_equal(restored, full)
                self.assertLess(frame[:, 2].mean(), sewn[:, 2].mean() - 0.02)
                self.assertGreater(frame[:, 2].mean(), top[2] - 0.015)

    def test_flat_placement_keeps_both_arm_guides_in_the_collider(self):
        guides = {name: {'o': [x, 0, 1300], 'R': np.eye(3).tolist(), 'r': 80}
                  for name, x in [('arm_L', 240), ('arm_R', -240)]}
        placement = {name: {'guide': spec.FLAT} for name in ('Front', 'Back')}
        garment = {'guides': guides, 'placement': placement}
        self.assertEqual(recipe.drop_arms(garment), [])
        placement['Back']['guide'] = 'torso'
        self.assertEqual(len(recipe.drop_arms(garment)), 2)

    def test_stalled_seam_and_invalid_start_are_reported(self):
        plan = assemble(*two_panels(size=4))
        stages = self.stages(plan, frames=(3, 3, 3))
        for installation in self.installations:
            with self.subTest(backend=installation.backend_name):
                run = nedo.NedoRun(installation, plan, stages, floor=True, pin_vertices=range(len(plan.flat)))
                for _ in range(2):
                    run.step_frame()
                with self.assertRaisesRegex(nedo.NedoRunError, r'Left and Right.*20\.0 mm open'):
                    run.step_frame()
                self.assertEqual(run.stage_index, 0)
                self.assertFalse(run.finished)
                with self.assertRaises(nedo.NedoRunError):
                    run.step_frame()
                broken = plan.initial.copy()
                broken[0] = broken[1]
                with self.assertRaisesRegex(nedo.NedoRunError, 'collapsed cloth triangle'):
                    nedo.NedoRun(installation, replace(plan, initial=broken), stages)

    def test_partitioned_joint_search_matches_untruncated_native_ids(self):
        """Force several small partitions and compare against a complete native query."""
        installed = self.installations[0]
        if not installed.is_native:
            self.skipTest('Native contact buffer only')
        cloth = self.cloth(installed, self.single_panel())
        model = cloth.solver.model
        guard = cloth.solver._native
        nv, nf, ne = guard.nv, guard.nf, guard.ne
        count = 5
        faces = np.vstack([model.faces + k * nv for k in range(count)]).astype(np.int32)
        edges = np.vstack([model.edges + k * nv for k in range(count)]).astype(np.int32)
        vt = (model.vt_filter // nf) * len(faces) + model.vt_filter % nf
        ee = (model.ee_filter // ne) * len(edges) + model.ee_filter % ne

        def retained(pairs):
            v, f, a, b = pairs.vertex_ids, pairs.face_ids, pairs.edge_a, pairs.edge_b
            return (sorted((i, j) for i, j in zip(v, f) if i < nv or j < nf),
                    sorted((i, j) for i, j in zip(a, b) if i < ne or j < ne))

        for heights in [(0., .002, .003, .004, .005), (0., .8, .003, .9, .005)]:
            x = np.vstack([model.rest + np.array([0, dy, 0], dtype=np.float32) for dy in heights])
            args = x.astype(np.float32), faces, edges, vt, ee, .012
            complete = guard.native.detect_self_contacts(*args)
            if not guard.partition:
                guard.limit = max(len(complete.vertex_ids), len(complete.edge_a)) // 2
            with patch.object(guard.native, 'detect_self_contacts',
                              wraps=guard.native.detect_self_contacts) as detect:
                actual = guard.detect_self_contacts(*args)
                if heights[1] < .01:
                    self.assertGreater(detect.call_count, 2)
            self.assertEqual(retained(actual), retained(complete))
        guard.limit = 1
        with self.assertRaises(nedo.ContactLimit):
            guard.detect_self_contacts(*args)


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
