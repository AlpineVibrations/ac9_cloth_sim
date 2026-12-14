# SPDX-License-Identifier: GPL-3.0-or-later
"""NeDO schedule and collision reuse regressions. Run in background Blender."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim import nedo
from ac9_cloth_sim.core import draft, presets, spec


class QualityTests(unittest.TestCase):
    def stages(self, mode=None, **options):
        garment = spec.new_spec('Quality')
        draft.add_polygon(garment, [[0, 0], [100, 0], [100, 100], [0, 100]], name='A')
        panel = SimpleNamespace() if mode is None else SimpleNamespace(nedo_quality=mode)
        settings = presets.resolve('', panel, environ={})
        return presets.build_stages(garment, ['A'], [], None, None, 17, settings, **options)[1]

    def test_default_and_live(self):
        full = self.stages()
        self.assertEqual(full, self.stages('QUALITY'))
        quick = self.stages('PREVIEW')
        self.assertEqual(quick[0], full[0])
        self.assertLess(quick[1][1]['substeps'], full[1][1]['substeps'])
        self.assertLess(quick[-1][1]['frames'], full[-1][1]['frames'])
        self.assertEqual(quick[-1][1]['substeps'], full[-1][1]['substeps'])
        self.assertEqual(self.stages('PREVIEW', live=True), self.stages('QUALITY', live=True))
        self.assertLess(self.stages('PREVIEW', continue_=True)[-1][1]['frames'],
                        self.stages('QUALITY', continue_=True)[-1][1]['frames'])

    def test_tutorial_and_timed_controls(self):
        plan = [('Ease', dict(frames=6, substeps=8, gravity_z=0.0)),
                ('Settle', dict(frames=114, substeps=4)), ('Finish', dict(frames=60, substeps=4))]
        for key in ('stitch_delay', 'ease', 'elastic', 'lay', 'fold_ramp'):
            timed = deepcopy(plan)
            timed[1][1][key] = [{'start': 108}]
            before = deepcopy(timed[1])
            presets.preview_stages(timed)
            self.assertEqual(timed[1], before)
        presets.preview_stages(plan)
        self.assertEqual([(s['frames'], s['substeps']) for _, s in plan], [(6, 8), (86, 2), (32, 4)])
        close = dict(frames=30, stitch_ramp_frames=24, substeps=1)
        presets.preview_stages([('Finish', close)])
        self.assertEqual((close['frames'], close['substeps']), (24, 1))


class StaticColliderTests(unittest.TestCase):
    def test_cache_checks_geometry_and_resets_velocity(self):
        # Minimal stand-in for NeDO's Blender bridge. Each read supplies a fresh snapshot.
        bridge = Mock()
        cloth = nedo.NedoCloth.__new__(nedo.NedoCloth)
        cloth.colliders, cloth._static_mesh, cloth._collider_objects = bridge, None, ()
        vertices = np.eye(3)
        faces = np.array([[0, 1, 2]], dtype=np.int32)

        def sample(previous, name='body'):
            surface = nedo._ColliderSurface(name, vertices.copy(), faces.copy())
            bridge.combined_mesh_substep.return_value = previous, vertices.copy(), faces.copy()
            cloth.begin_frame([surface], None)
            return bridge.begin_frame.call_count

        self.assertEqual(sample(vertices), 1)
        self.assertEqual(sample(vertices), 1)
        old = vertices.copy()
        vertices[0, 2] += .01
        self.assertEqual(sample(old), 2)
        self.assertIsNone(cloth._static_mesh)
        self.assertEqual(sample(vertices), 3)
        self.assertEqual(sample(vertices), 3)
        faces[0] = [2, 0, 1]
        self.assertEqual(sample(vertices), 4)
        self.assertEqual(sample(vertices, 'obstacle'), 5)
        cloth.begin_frame([], None)
        self.assertIsNone(cloth._static_mesh)
        self.assertEqual(bridge.begin_frame.call_count, 6)


if __name__ == '__main__':
    if not unittest.main(argv=[__file__], exit=False, verbosity=2).result.wasSuccessful():
        raise RuntimeError('NeDO quality tests failed')
