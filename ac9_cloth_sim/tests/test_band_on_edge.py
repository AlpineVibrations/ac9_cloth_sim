# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in a clean Blender profile with no simulation extension enabled.

blender -b --factory-startup --offline-mode --python-exit-code 1 --python tests/test_band_on_edge.py
"""
from importlib.util import find_spec
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import bpy
import numpy as np

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import ac9_cloth_sim
from ac9_cloth_sim import draft_tool, placed_view, placement, selection, store
from ac9_cloth_sim.core import draft, spec


class BandOnEdge(unittest.TestCase):
    def test_place_and_restore_band_with_and_without_body(self):
        self.assertIsNone(find_spec('newton'))
        self.assertIsNone(find_spec('warp'))
        self.assertFalse(any(name.endswith('.nedo_sim') for name in sys.modules))
        with patch('subprocess.Popen', side_effect=AssertionError('Unexpected process launch')):
            if not hasattr(bpy.types.Scene, "ac9_cloth_sim"):
                ac9_cloth_sim.register()
                self.addCleanup(ac9_cloth_sim.unregister)
            for has_body in (False, True):
                with self.subTest(has_body=has_body):
                    self.place_and_restore(has_body)

    def place_and_restore(self, has_body):
        context = bpy.context
        self.assertEqual(bpy.ops.ac9_cloth_sim.new_pattern(name='Band placement'), {'FINISHED'})
        garment = spec.loads(spec.dumps(store.get(context)[0]))
        draft.add_polygon(garment, [[0, 0], [100, 0], [100, 40], [0, 40]], name='Panel')
        draft.add_polygon(garment, [[0, 60], [100, 60], [100, 70], [0, 70]], name='Band')
        for name, center, anchor in [('Panel', [50, 20, 100], [50, 20]),
                                     ('Band', [50, -30, 100], [50, 65])]:
            garment['placement'][name] = dict(
                guide=spec.FLAT, flat=dict(o=center, R=np.eye(3).tolist()), anchor=anchor)
        panel, band = garment['pieces']
        panel_edge, band_edge = panel['edges'][0]['id'], band['edges'][2]['id']
        garment['seams'] = [{'id': 'Join', 'enabled': True,
                             'a': {'piece': 'Panel', 'from': [panel_edge, 0.], 'to': [panel_edge, 1.], 'dir': 1},
                             'b': {'piece': 'Band', 'from': [band_edge, 1.], 'to': [band_edge, 0.], 'dir': -1}}]
        props = context.scene.ac9_cloth_sim
        props.mesh_size = 6
        props.body = None
        if has_body:
            bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0.100))
            props.body = context.object
        draft_tool.commit(context, garment, ['Panel', 'Band'])
        garment = store.get(context)[0]
        placement.rebuild_placement(context, garment, ['Panel', 'Band'])
        selection.project(context, ['Band'], active='Band', view='world')
        before = placed_view.objects(garment)
        panel_start, band_start = self.world_coords(before['Panel']), self.world_coords(before['Band'])

        result = bpy.ops.ac9_cloth_sim.lay_on_edge(moving_pieces='["Band"]', target_pieces='["Panel"]')
        self.assertEqual(result, {'FINISHED'})
        garment = store.get(context)[0]
        after = placed_view.objects(garment)
        self.assertEqual(json.loads(after['Band'][placed_view.LAID_PROP])['partners'], ['Panel'])
        np.testing.assert_array_equal(self.world_coords(after['Panel']), panel_start)
        placed = self.world_coords(after['Band'])
        np.testing.assert_allclose(placed.min(0), [0, -0.010, 0.102], atol=1e-6)
        np.testing.assert_allclose(placed.max(0), [0.100, 0, 0.102], atol=1e-6)
        self.assertEqual(placed_view.restore_before_seam(garment, ['Band']), ['Band'])
        restored = placed_view.objects(garment)['Band']
        self.assertNotIn(placed_view.LAID_PROP, restored)
        np.testing.assert_array_equal(self.world_coords(restored), band_start)

    @staticmethod
    def world_coords(obj):
        return np.array([obj.matrix_world @ vertex.co for vertex in obj.data.vertices])


if __name__ == '__main__':
    result = unittest.main(argv=[__file__], exit=False).result
    if not result.wasSuccessful():
        raise SystemExit(1)
