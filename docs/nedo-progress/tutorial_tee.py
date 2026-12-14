# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild and benchmark the six-piece AC9 tutorial tee. See ac9-tutorial.md.

Run in a fresh background Blender with a disposable profile. The measured cut
and the manually fitted starting shape are independent. Only the flat mesh
defines the fabric's rest lengths. All coordinates in the draft are mm.
"""

import argparse
import os
import sys
from pathlib import Path
from time import perf_counter
from math import sin, cos, pi

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim import nedo
from ac9_cloth_sim.core import presets
from ac9_cloth_sim.core.prepare_plan import MeshArrays


def curve(q, *points):
    """Sample an outline cubic by fraction of its arc length."""
    u = np.linspace(0, 1, 151)[:, None]
    a, b, c, d = np.asarray(points)
    pts = a * (1 - u) ** 3 + 3 * b * (1 - u) ** 2 * u + 3 * c * (1 - u) * u**2 + d * u**3
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    return np.array([np.interp(q * s[-1], s, p) for p in pts.T])


def interp(t, pts):
    u, *v = np.array(pts).T
    return np.array([np.interp(t, u, p) for p in v])


def garment():
    """Match boundary samples between panels so every seam has one-to-one stitches."""
    names, offsets, faces, owners, flat, start, pairs, seams = [], [], [], [], [], [], [], []

    def panel(name, rows, cols, vertex, dx, dy=0, flip=False):
        ids = np.arange((rows + 1) * (cols + 1)).reshape(rows + 1, cols + 1) + len(flat)
        offsets.append(len(flat))
        names.append(name)
        for (j, i), idx in np.ndenumerate(ids):
            uv, xyz = vertex(j, i)
            flat.append(uv + [dx, dy])
            start.append(xyz)
            if i and j:
                a, b, c, d = idx - cols - 2, idx - cols - 1, idx, idx - 1
                tri = [(a, b, c), (a, c, d)] if (i + j) % 2 else [(a, b, d), (b, c, d)]
                if flip:
                    tri = [t[::-1] for t in tri]
                faces.extend(tri)
                owners.extend([len(names) - 1] * 2)
        return ids

    def sew(label, a, b):
        assert len(a) == len(b)
        pairs.extend(zip(a, b))
        seams.extend([label] * len(a))

    # Columns per half, columns to neck point, lower rows and armhole rows.
    n, k, h, m = 9, 5, 16, 10

    def bodice(j, i, side):
        # Positive side is the front. The layout is symmetric about x=0.
        # The lower rows wrap around the torso and flare over the hips.
        u = abs(i - n) / n
        sign = 1 if i >= n else -1
        a = u * pi / 2
        z = 795 + j * 395 / h
        width, y, depth = interp(
            min(z, 1190),
            [
                (795, 193, -31, 132),
                (860, 187, -31, 130),
                (960, 167, -46, 119),
                (1080, 151, -57, 114),
                (1150, 147, -54, 118),
                (1190, 147, -46, 135 if side == 1 else 106),
            ],
        )
        x = width * sin(a) ** 0.89
        y = y - side * depth * max(0, cos(a)) ** 0.79
        if j <= h:
            return np.array([sign * 226.5 * u, 395 * j / h]), np.array([sign * x, y, z])
        t = (j - h) / m
        uv = curve(t, (226.5, 395), (151, 409), (157, 474), (175.5, 591))
        if abs(i - n) <= k:
            r = abs(i - n) / k
            cut = (
                curve(r, (0, 552), (51, 566), (86, 595), (93.5, 632))
                if side == 1
                else curve(r, (0, 598), (59, 598), (89, 610), (93.5, 632))
            )
            neck = (
                curve(r, (0, -114, 1335), (48, -122, 1348), (91, -75, 1377), (91, -13, 1401))
                if side == 1
                else curve(r, (0, 64, 1379), (62, 75, 1380), (85, 52, 1400), (91, -13, 1401))
            )
        else:
            r = (abs(i - n) - k) / (n - k)
            cut = np.array([93.5 + 82 * r, 632 - 41 * r])
            neck = np.array([91 + 85 * r, -13, 1401 - 27 * r])
        base = 226.5 * u
        plane = np.array(
            [
                (base + (cut[0] - base) * t) + (uv[0] - 226.5 + 51 * t) * u**2,
                395 + (cut[1] - 395) * t + (uv[1] - 395 - 196 * t) * u**2,
            ]
        )
        plane[0] *= sign
        # Loft the upper chest and armhole around the A-pose.
        arm = interp(
            t,
            [
                (0, 147, -46, 1190),
                (0.1, 145, -85 if side == 1 else -3, 1200),
                (0.25, 145, -108 if side == 1 else 44, 1230),
                (0.5, 148, -105 if side == 1 else 68, 1293),
                (0.75, 159, -87 if side == 1 else 54, 1342),
                (0.9, 170, -58 if side == 1 else 26, 1368),
                (1, 176, -13, 1374),
            ],
        )
        center = interp(
            t,
            [
                (0, 0, -181 if side == 1 else 60, 1190),
                (0.35, 0, -173 if side == 1 else 75, 1258),
                (0.67, 0, -144 if side == 1 else 79, 1314 if side < 0 else 1303),
                (1, 0, -114 if side == 1 else 64, 1335 if side == 1 else 1379),
            ],
        )
        low = np.array([x, y, 1190])
        linear = (1 - u) * np.array([0, -181 if side == 1 else 60, 1190]) + u * np.array([147, -46, 1190])
        high = (1 - u) * np.array([0, -114 if side == 1 else 64, 1335 if side == 1 else 1379]) + u * np.array(
            [176, -13, 1374]
        )
        pos = (1 - u) * center + u * arm + (low - linear) * (1 - t) ** 2 + (neck - high) * t**3
        pos[1] -= side * 35 * sin(pi * t) * sin(pi * u)
        pos[0] *= sign
        return plane, pos

    front = panel("Front", h + m, 2 * n, lambda j, i: bodice(j, i, 1), 0)
    back = panel("Back", h + m, 2 * n, lambda j, i: bodice(j, i, -1), 985, flip=True)
    ribs = []
    for sign, side in [(1, "L"), (-1, "R")]:
        col = n + sign * n
        neck = n + sign * np.arange(k + 1)
        shoulder = n + sign * np.arange(k, n + 1)
        sew("Side " + side, front[: h + 1, col], back[: h + 1, col])
        sew("Shoulder " + side, front[-1, shoulder], back[-1, shoulder])

        def sleeve(j, i):
            t = 1 - abs(i - m) / m
            v = j / 5
            s = 1 if i <= m else -1
            cap = curve(t, (153.5, 56), (80, 68), (98, 162), (0, 162))
            uv = (1 - v) * np.array([139 * (1 - t), 0]) + v * cap
            uv[0] *= -s * sign
            cuff = np.array([227 - 46 * cos(pi * t), -24 - s * 56 * sin(pi * t), 1173 - 24 * cos(pi * t)])
            hole = start[(front if s == 1 else back)[h + m - abs(i - m), col]]
            pos = (1 - v) * cuff * np.array([sign, 1, 1]) + v * hole
            pos[0] += sign * 12 * sin(pi * v) * t
            return uv, pos

        sl = panel("Sleeve " + side, 5, 2 * m, sleeve, -440 if sign < 0 else 493, 409, flip=sign < 0)
        sew("Sleeve " + side, sl[:, 0], sl[:, -1])
        sew("Front cap " + side, sl[-1, : m + 1], front[h:, col])
        sew("Back cap " + side, sl[-1, m:][::-1], back[h:, col])

        def rib(j, i):
            idx = (front if i <= k else back)[-1, n + sign * (k - abs(i - k))]
            pt = start[idx].copy()
            uv = np.array([129 * i / k if i <= k else 129 + 106 * (i - k) / k, 13 * j])
            pt[:2] -= j * (pt[:2] - [0, -15]) * 0.06
            pt[2] += j * 12
            return uv, pt

        band = panel("Neck rib " + side, 1, 2 * k, rib, sign * 130 - 118, 690, flip=sign < 0)
        ribs.append(band)
        sew("Front neck " + side, band[0, : k + 1], front[-1, neck])
        sew("Back neck " + side, band[0, k:][::-1], back[-1, neck])
    sew("Center front", ribs[0][:, 0], ribs[1][:, 0])
    sew("Center back", ribs[0][:, -1], ribs[1][:, -1])
    return MeshArrays(
        names, offsets, np.array(faces), np.array(owners), np.array(flat), np.array(start), np.array(pairs)
    ), seams


def schedule(preview):
    cotton = dict(
        fps=60,
        substeps=4,
        iterations=6,
        body_gap=0.003,
        stitch_ke=1000,
        density=0.1255,
        nedo_bending_nm=6.5e-7,
        tri_ke=280.0,
        tri_ka=280.0,
        tri_ks=26.0,
        fabric_pieces={},
        body_mu=0.6,
    )
    # Keep the bands upright until the initial fit relaxes. Both runs retain
    # the same body and the same opening stage, where motion is largest.
    ease = dict(
        cotton,
        frames=6,
        substeps=8,
        body_gap=0.004,
        vel_damp=0.72,
        gravity_z=0.0,
        frozen_pieces=["Neck rib L", "Neck rib R"],
    )
    drape = dict(cotton, frames=114)
    close = dict(cotton, frames=60, stitch_ke=5000, vel_damp=0.91)
    stages = [("Ease", ease), ("Settle", drape), ("Finish", close)]
    if preview:
        presets.preview_stages(stages)
    return stages


def simulate(installation, avatar, preview, output):
    mesh, seams = garment()
    plan = schedule(preview)
    dg = bpy.context.evaluated_depsgraph_get()
    assert len(avatar.evaluated_get(dg).data.vertices) == 13380
    assert len(mesh.triangles) == 2312 and len(mesh.stitches) == 128 and len(set(seams)) == 16
    np.testing.assert_allclose(mesh.initial[mesh.stitches[:, 0]], mesh.initial[mesh.stitches[:, 1]], atol=1e-8)
    body = BVHTree.FromObject(avatar, dg)
    faces = mesh.triangles.tolist()
    start = perf_counter()
    run = nedo.NedoRun(installation, mesh, plan, body=avatar, depsgraph=dg, stitch_seams=seams, floor=True)
    prep = perf_counter() - start
    frames = [mesh.initial * 0.001]
    times = []
    for label, cfg in plan:
        for _ in range(cfg["frames"]):
            start = perf_counter()
            frames.append(run.step_frame(dg))
            times.append(perf_counter() - start)
        print(f"{label} took {sum(times[-cfg['frames'] :]):.2f} s", flush=True)
    assert run.finished
    frames = np.asarray(frames, dtype=np.float32)
    assert np.isfinite(frames).all()
    # Independent checks run outside the timer, including the original placement.
    hits = [len(body.overlap(BVHTree.FromPolygons(x.tolist(), faces, all_triangles=True))) for x in frames]
    a, b = mesh.stitches.T
    gap = np.linalg.norm(frames[-1, a] - frames[-1, b], axis=1).max() * 1000
    for name, offset in zip(mesh.names, mesh.offsets):
        if name.startswith("Neck rib"):
            # The inner edge of each band must still be above the outer seam.
            assert np.all(frames[-1, offset + 11 : offset + 22, 2] > frames[-1, offset : offset + 11, 2]), name
    print(
        f"{installation.backend_name} | {prep:.2f} s setup | {sum(times):.2f} s solver | "
        f"{len(frames)} samples | {sum(hits)} intersections | {gap:.3f} mm final gap",
        flush=True,
    )
    assert not any(hits), [(i, count) for i, count in enumerate(hits) if count]
    assert gap < 1.0, gap
    np.savez(
        output,
        frames=frames,
        tri=mesh.triangles,
        pairs=mesh.stitches,
        pieces=mesh.face_pieces,
        names=mesh.names,
        flat=mesh.flat,
        offsets=mesh.offsets,
        seams=seams,
        hits=hits,
        times=times,
        stage_ends=np.cumsum([c["frames"] for _, c in plan]),
    )
    return frames[-1], sum(times)


def main():
    if not os.environ.get("BLENDER_USER_RESOURCES") or not bpy.app.background:
        raise RuntimeError("Use a disposable Blender profile in background mode.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nedo_zip", type=Path)
    parser.add_argument("output", type=Path, help="A new output directory")
    parser.add_argument("--mode", choices=["reference", "preview", "both"], default="reference")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.preferences.addon_enable(module="ac9_cloth_sim")
    bpy.ops.ac9_cloth_sim.add_avatar()
    avatar = bpy.context.scene.ac9_cloth_sim.body
    bpy.ops.extensions.package_install_files(
        filepath=str(args.nedo_zip.resolve()), repo="user_default", enable_on_install=True
    )
    installation = nedo.require(bpy.context.preferences)
    if args.mode != "preview":
        reference, t = simulate(installation, avatar, False, folder / "reference.npz")
    if args.mode != "reference":
        preview, p = simulate(installation, avatar, True, folder / "preview.npz")
    if args.mode == "both":
        delta = np.linalg.norm(preview - reference, axis=1) * 1000
        print(
            f"Preview saved {100 * (1 - p / t):.1f}% solver time. Final vertex distances in mm "
            f"(median, p95, max) {np.percentile(delta, [50, 95, 100]).round(3)}"
        )


if __name__ == "__main__":
    main()
