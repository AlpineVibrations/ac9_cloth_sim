# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture NeDO 1.6.2 cloth/body candidate sets for a standalone Metal experiment."""
from pathlib import Path
from time import perf_counter
import os
import struct
import sys

import bpy
import numpy as np

docs = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(docs.parent), str(docs / 'nedo-progress')]
import tutorial_tee
from ac9_cloth_sim import nedo


def boxes(points):
    """Contiguous float4 min and max for a collection of points, edges or triangles."""
    out = np.zeros((len(points), 2, 4), dtype=np.float32)
    out[:, 0, :3] = points.min(axis=1)
    out[:, 1, :3] = points.max(axis=1)
    return out


def write_case(stream, cloth, body, left, right, radius):
    pairs = np.column_stack((left, right)).astype(np.uint32)
    assert len(pairs) and left.max() < len(cloth) and right.max() < len(body)
    stream.write(struct.pack('<IIIf', len(cloth), len(body), len(pairs), radius))
    for array in (boxes(cloth), boxes(body), pairs):
        stream.write(array.tobytes())
    return len(pairs)


def main():
    if not bpy.app.background or not os.environ.get('BLENDER_USER_RESOURCES'):
        raise RuntimeError('Use background Blender with a disposable profile')
    archive, capture, output = map(Path, sys.argv[sys.argv.index('--') + 1:])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module='ac9_cloth_sim')
    bpy.ops.ac9_cloth_sim.add_avatar()
    bpy.ops.extensions.package_install_files(filepath=str(archive.resolve()), repo='user_default',
                                             enable_on_install=True)
    ctx = bpy.context
    installed = nedo.require(ctx.preferences)
    if not installed.is_native:
        raise RuntimeError('Use the native NeDO 1.6.2 extension for this comparison')
    mesh, seams = tutorial_tee.garment()
    samples = np.load(capture, allow_pickle=False)
    np.testing.assert_array_equal(samples['tri'], mesh.triangles)
    dg = ctx.evaluated_depsgraph_get()
    run = nedo.NedoRun(installed, mesh, tutorial_tee.schedule(False), body=ctx.scene.ac9_cloth_sim.body,
                       floor=True, depsgraph=dg, stitch_seams=seams)
    run.step_frame(dg)
    # Read the native detector's own primitive numbering and filters. This
    # probe never replaces a function in the extension or changes a live run.
    joint = run._cloth.state.joint_body_dat
    native = run._cloth.solver._native
    body = run.colliders.combined_mesh_substep(0, 1)[1]
    nv, nf, ne = joint.nv, joint.nf, joint.ne
    radius = joint.query_radius
    print(f'Body {len(body)} vertices, {len(joint.faces_comb) - nf} faces including floor, radius {radius} m')
    with output.open('xb') as stream:
        for i in (0, 1, 6, 30, 60, 120, 180):
            vertices = installed.bridge.blender_to_nedo(samples['frames'][i])
            x = np.concatenate([vertices, body])
            start = perf_counter()
            contacts = joint.detect(x, native=native).contacts
            elapsed = perf_counter() - start
            # Discard cloth/cloth candidates here only. The CPU still owns those.
            v, f = contacts.vertex_ids, contacts.face_ids
            a, b = contacts.edge_a, contacts.edge_b
            vf, fv, ee = f >= nf, v >= nv, b >= ne
            faces, edges = x[joint.faces_comb], x[joint.edges_comb]
            counts = [
                write_case(stream, vertices[:, None], faces[nf:], v[vf], f[vf] - nf, radius),
                write_case(stream, faces[:nf], body[:, None], f[fv], v[fv] - nv, radius),
                write_case(stream, edges[:ne], edges[ne:], a[ee], b[ee] - ne, radius),
            ]
            print(f'Frame {i+1} cross pairs {counts}, combined CPU detector {elapsed*1000:.2f} ms')


if __name__ == '__main__':
    main()
