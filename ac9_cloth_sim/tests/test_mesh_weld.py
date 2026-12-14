# SPDX-License-Identifier: GPL-3.0-or-later
"""blender -b --factory-startup --python tests/test_mesh_weld.py -- <package parent> <result.json>

A body with its vertices split along seams (as exported for a game engine) reads the same as the whole one: its
levels, arm guides, tape girths and open edges. Before solver/mesh_weld.py the bundled avatar split this way had its
neck found 130 mm too high and its left arm guide's origin 118 mm into the torso, and none of its 12 girths."""
import io
import json
import sys
import unittest
from pathlib import Path

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import bpy
import numpy as np
import ac9_cloth_sim
from ac9_cloth_sim.core import body_axes as BA, measure as MS
from ac9_cloth_sim.solver import mesh_weld as MW


def avatar():
    """The bundled avatar's body: world mm vertices and triangles."""
    path = str(Path(ac9_cloth_sim.__file__).parent / 'avatar.blend')
    with bpy.data.libraries.load(path) as (src, dst):
        dst.objects = list(src.objects)
    ob = max((o for o in dst.objects if o.type == 'MESH'), key=lambda o: len(o.data.vertices))
    me = ob.data
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    co = (np.c_[co, np.ones(len(co))] @ np.array(ob.matrix_world).T)[:, :3]
    tri = np.empty(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get('vertices', tri)
    return co * 1000.0, tri.reshape(-1, 3)


def split(co, tri):
    """Each vertex copied once per region its triangles fall in: the regions are cut by x = 0, y = 0 and every
    150 mm of height, so the seams cross the torso, the neck and both arms."""
    c = co[tri].mean(1)
    reg = (c[:, 0] > 0).astype(np.int64) + 2 * (c[:, 1] > 0) + 4 * np.floor(c[:, 2] / 150.0).astype(np.int64)
    key = np.c_[tri.reshape(-1), np.repeat(reg, 3)]
    u, inv = np.unique(key, axis=0, return_inverse=True)
    return co[u[:, 0]], inv.reshape(-1, 3)


def islands(n, tri):
    parent = np.arange(n)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in tri:
        for x, y in ((a, b), (b, c)):
            rx, ry = find(x), find(y)
            if rx != ry:
                parent[rx] = ry
    return len({find(i) for i in np.unique(tri)})


def open_edges(tri):
    E = np.sort(np.r_[tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]], 1)
    return int((np.unique(E, axis=0, return_counts=True)[1] == 1).sum())


class SplitBody(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.co, cls.tri = avatar()
        cls.sco, cls.stri = split(cls.co, cls.tri)

    def test_the_split_is_real(self):
        self.assertGreater(len(self.sco), len(self.co) + 1000)
        self.assertGreater(islands(len(self.sco), self.stri), 20)
        self.assertGreater(open_edges(self.stri), open_edges(self.tri) + 500)

    def test_weld_gives_the_whole_body_back(self):
        W, merged = MW.welded_tri(self.sco, self.stri)
        self.assertEqual(merged, len(self.sco) - len(self.co))
        self.assertEqual(open_edges(W), open_edges(self.tri))
        np.testing.assert_array_equal(self.sco[W], self.co[self.tri])     # same places, same triangle order

    def test_levels_and_arm_guides(self):
        a, b = BA.measure(BA.Body(self.co, self.tri)), BA.measure(BA.Body(self.sco, self.stri))
        for k in ('z_crotch', 'z_armpit', 'z_neck', 'torso_len'):
            self.assertAlmostEqual(a[k], b[k], places=6, msg=k)
        for arm in ('arm_L', 'arm_R'):
            np.testing.assert_allclose(a[arm]['o'], b[arm]['o'], atol=1e-6)
            self.assertAlmostEqual(a[arm]['angle_from_vertical_deg'], b[arm]['angle_from_vertical_deg'], places=6)

    def test_tape_girths(self):
        body0 = BA.Body(self.co, self.tri)
        gd, m = BA.guides(body0)
        planes = MS._planes(body0, gd, m)
        a = MS.measure_body(body0, gd, m, planes=planes)
        b = MS.measure_body(BA.Body(self.sco, self.stri), gd, m, planes=planes)
        girths = [k for k, v in a.items() if v['kind'] == 'girth']
        self.assertGreaterEqual(len(girths), 10)
        for k in girths:
            self.assertIn(k, b)
            self.assertAlmostEqual(a[k]['value'], b[k]['value'], places=6, msg=k)


def box(open_top=False, split=False):
    """A 400 mm box as outward triangles; open_top leaves its top out (a hole, as a cropped body); split gives each
    side its own four corners (every edge of the box a seam by vertex number)."""
    P = np.array([(0, 0, 0), (400, 0, 0), (400, 400, 0), (0, 400, 0),
                  (0, 0, 400), (400, 0, 400), (400, 400, 400), (0, 400, 400)], float)
    Q = [(0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)] + ([] if open_top else [(4, 5, 6, 7)])
    if not split:
        return P, np.array([t for a, b, c, d in Q for t in ((a, b, c), (a, c, d))])
    co, tri = [], []
    for q in Q:
        k = len(co)
        co.extend(P[list(q)])
        tri += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return np.array(co), np.array(tri)


class OpenFaces(unittest.TestCase):
    """The faces the run's start check and Diagnose leave out of the inside-the-body test (by place)."""

    def test_closed_box_has_none(self):
        self.assertFalse(MW.open_faces(*box()).any())

    def test_hole_rim(self):
        f = MW.open_faces(*box(open_top=True))
        self.assertEqual(int(f.sum()), 8)                  # both triangles of the four sides touch the rim
        self.assertFalse(f[:2].any())                      # the bottom does not

    def test_split_box_reads_as_whole(self):
        co, tri = box(split=True)
        E = np.sort(np.r_[tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]], 1)
        by_number = (np.unique(E, axis=0, return_counts=True)[1] == 1).sum()
        self.assertEqual(int(by_number), 24)               # by vertex number every box edge is open
        self.assertFalse(MW.open_faces(co, tri).any())
        self.assertEqual(MW.open_faces(*box(open_top=True, split=True)).tolist(),
                         MW.open_faces(*box(open_top=True)).tolist())

    def test_meters(self):
        co, tri = box(open_top=True, split=True)
        self.assertEqual(MW.open_faces(co * 0.001, tri, 1e-5).tolist(), MW.open_faces(*box(open_top=True)).tolist())

    def test_placement_diagnosis_uses_welded_open_faces(self):
        source = Path(ac9_cloth_sim.__file__).with_name('place_check.py')
        self.assertIn('open_faces(', source.read_text(encoding='utf-8'))


class WeldIndex(unittest.TestCase):
    def test_pair_across_a_cell_wall(self):
        x = 0.01 * 1234                     # a cell wall of the first grid, at the 0.01 mm tolerance
        co = np.array([[x - 1e-7, 5.0, 5.0], [x + 1e-7, 5.0, 5.0]])
        self.assertEqual(MW.weld_index(co).tolist(), [0, 0])

    def test_apart_points_stay(self):
        co = np.array([[0.0, 0.0, 0.0], [0.05, 0.0, 0.0], [0.0, 0.0, 0.03]])
        self.assertEqual(MW.weld_index(co).tolist(), [0, 1, 2])

    def test_lowest_index_and_chains(self):
        co = np.array([[1.0, 1.0, 1.0], [7.0, 0.0, 0.0], [1.0, 1.0, 1.0], [7.0, 0.0, 0.0], [1.0, 1.0, 1.0]])
        self.assertEqual(MW.weld_index(co).tolist(), [0, 1, 0, 1, 0])

    def test_nothing_to_weld(self):
        self.assertEqual(MW.weld_index(np.zeros((0, 3))).tolist(), [])
        tri, merged = MW.welded_tri(np.zeros((0, 3)), np.zeros((0, 3), np.int64))
        self.assertEqual((len(tri), merged), (0, 0))


if __name__ == '__main__':
    ac9_cloth_sim.register()
    log = io.StringIO()
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (SplitBody, OpenFaces, WeldIndex)])
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    Path(args[1]).write_text(json.dumps(dict(passed=result.wasSuccessful(), tests=result.testsRun,
                          log=log.getvalue()), indent=2), encoding='utf8')
    if not result.wasSuccessful(): raise RuntimeError(log.getvalue())
