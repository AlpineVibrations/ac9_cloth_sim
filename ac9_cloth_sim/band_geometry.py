# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry for Band on Edge placement inside Blender."""
import numpy as np
from mathutils.kdtree import KDTree


GAP_MM = 2.0
RATIO_MIN, RATIO_MAX = 0.95, 1.35
JUMP_MM = 10.0


def lay_band(positions, flat, piece_ids, stitches, band_id, surface, *, has_body):
    """Extend the band away from its partners along the surface, in millimeters."""
    band = piece_ids == band_id
    external = stitches[band[stitches[:, 0]] ^ band[stitches[:, 1]]]
    band_first = band[external[:, 0]]
    band_vertices = np.where(band_first, external[:, 0], external[:, 1])
    partner_vertices = np.where(band_first, external[:, 1], external[:, 0])
    if len(np.unique(band_vertices)) < 2:
        return None, {}

    # Fit an axis along the band in the pattern's own plane.
    edge = flat[band_vertices]
    axis = np.linalg.svd(edge - edge.mean(0), full_matrices=False)[2][0]
    across = np.array([-axis[1], axis[0]])
    stitch_u = edge @ axis
    order = np.argsort(stitch_u)
    stitch_u = stitch_u[order]
    partner_edge = positions[partner_vertices[order]]
    band_u = flat[band] @ axis
    width = np.abs(flat[band] @ across - np.median(edge @ across))
    if stitch_u[-1] <= stitch_u[0]:
        return None, {}

    # Interpolate through gaps between placed partners. Exclude those gaps from the length ratio.
    spacing = np.linalg.norm(np.diff(partner_edge, axis=0), axis=1)
    jumps = spacing > max(JUMP_MM, 5.0 * float(np.median(spacing)))
    ratio = spacing[~jumps].sum() / (stitch_u[-1] - stitch_u[0])
    partners = np.unique(piece_ids[partner_vertices])
    report = {'partners': partners.tolist(), 'ratio': round(float(ratio), 3),
              'ratio_off': not RATIO_MIN <= ratio <= RATIO_MAX,
              'bridged_mm': np.round(spacing[jumps], 1).tolist()}

    def sample(u):
        return np.column_stack([np.interp(u, stitch_u, column) for column in partner_edge.T])

    seam = sample(band_u)
    tangent = sample(band_u + 2.0) - sample(band_u - 2.0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1), 1e-9)[:, None]
    normals = [surface.find_nearest(point)[1] for point in seam]
    if any(normal is None for normal in normals):
        return None, {}
    normals = np.asarray(normals)
    outward = np.cross(normals, tangent)
    outward /= np.maximum(np.linalg.norm(outward, axis=1), 1e-9)[:, None]

    # Prefer the side away from the partners' nearby interior vertices.
    sewn = np.zeros(len(positions), bool)
    sewn[partner_vertices] = True
    interior = positions[np.isin(piece_ids, partners) & ~sewn]
    toward_partner = seam - partner_edge.mean(0)
    if len(interior):
        tree = KDTree(len(interior))
        for i, vertex in enumerate(interior):
            tree.insert(vertex, i)
        tree.balance()
        for i, point in enumerate(seam):
            nearby = [index for _, index, _ in tree.find_range(point, 12.0)]
            if nearby:
                toward_partner[i] = (interior[nearby] - point).mean(0)
    outward[np.einsum('ij,ij->i', outward, toward_partner) > 0] *= -1

    # Smooth around the band over its width so the far edge does not cross itself at sharp corners.
    grid = np.arange(band_u.min(), band_u.max() + 1.0, 1.0)
    circumference = len(grid)
    order = np.argsort(band_u)
    directions = np.column_stack([np.interp(grid, band_u[order], column[order]) for column in outward.T])
    distance = grid - grid[0]
    distance = np.minimum(distance, circumference - distance)
    kernel = np.exp(-0.5 * (distance / max(float(width.max()), 1.0)) ** 2)
    smoothed = np.fft.irfft(np.fft.rfft(kernel)[:, None] * np.fft.rfft(directions, axis=0), n=len(grid), axis=0)
    outward = np.column_stack([np.interp(band_u, grid, column) for column in smoothed.T])
    outward -= np.einsum('ij,ij->i', outward, normals)[:, None] * normals
    outward /= np.maximum(np.linalg.norm(outward, axis=1), 1e-9)[:, None]
    laid = seam + width[:, None] * outward + GAP_MM * normals

    if has_body:
        for i, point in enumerate(laid):
            nearest, normal, _, _ = surface.find_nearest(point)
            if nearest is not None:
                clearance = np.dot(point - np.asarray(nearest), normal)
                if clearance < GAP_MM:
                    laid[i] += (GAP_MM - clearance) * np.asarray(normal)
    return laid, report
