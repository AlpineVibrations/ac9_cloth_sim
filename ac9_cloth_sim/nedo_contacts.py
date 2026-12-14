# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep NeDO 1.6.2's combined native search from truncating cloth contacts.

JointBodyDAT discards body/body hits *after* the native pair buffer fills.
On overflow, query disjoint sets of body primitives at the current snapshot.
The cloth, vertex numbers and original collider topology stay intact.
"""
from dataclasses import replace

import numpy as np


class ContactLimit(RuntimeError):
    """Even a single partition cannot fit into the installed native backend."""


def _nearby(primitives, count, outside):
    # All corners must lie beyond the same plane to reject a primitive.
    rejected = outside[primitives[count:]].all(axis=1).any(axis=1)
    return np.flatnonzero(~rejected) + count


def _columns(keys, old, new, rows):
    # NeDO's filters contain separate cloth/cloth and body/body blocks.
    # The latter have no effect on the joint solver's retained candidates.
    keys = keys[:np.searchsorted(keys, rows * old)]
    return (keys // old) * new + keys % old


class JointContacts:
    """Per-solver native delegate. Never modify the shared extension or its buffers."""

    def __init__(self, native, vertices, faces, edges):
        self.native = native
        self.nv, self.nf, self.ne = vertices, faces, edges
        self.limit = native._hard_cap_pairs
        self.partition = False

    def __getattr__(self, name):
        return getattr(self.native, name)

    def detect_self_contacts(self, positions, faces, edges, vt_filter, ee_filter, query_radius):
        detect = self.native.detect_self_contacts
        if not self.partition or len(positions) <= self.nv:
            raw = detect(positions, faces, edges, vt_filter, ee_filter, query_radius)
            if max(len(raw.vertex_ids), len(raw.edge_a)) < self.limit:
                return raw
            if len(positions) <= self.nv:
                raise ContactLimit
            self.partition = True

        # Bound the complete cloth *at this detection*, not at the beginning
        # of the frame. NeDO can refresh several times within one substep.
        cloth = positions[:self.nv]
        lo = np.nextafter(cloth.min(axis=0) - query_radius, -np.inf)
        hi = np.nextafter(cloth.max(axis=0) + query_radius, np.inf)
        outside = np.column_stack((positions < lo, positions > hi))
        pending = [(_nearby(faces, self.nf, outside), _nearby(edges, self.ne, outside))]
        parts = []
        while pending:
            body_f, body_e = pending.pop()
            fids = np.concatenate((np.arange(self.nf), body_f))
            eids = np.concatenate((np.arange(self.ne), body_e))
            pairs = detect(positions, faces[fids], edges[eids],
                           _columns(vt_filter, len(faces), len(fids), self.nv),
                           _columns(ee_filter, len(edges), len(eids), self.ne), query_radius)
            if max(len(pairs.vertex_ids), len(pairs.edge_a)) >= self.limit:
                if max(len(body_f), len(body_e)) <= 1:
                    raise ContactLimit
                hf, he = len(body_f) // 2, len(body_e) // 2
                pending.extend([(body_f[hf:], body_e[he:]), (body_f[:hf], body_e[:he])])
                continue
            # Every partition has every vertex and the cloth prefix. Emit
            # cloth faces and cloth/cloth edges only once. Edge IDs satisfy a < b.
            v, f, a, b = pairs.vertex_ids, pairs.face_ids, pairs.edge_a, pairs.edge_b
            vt = (v < self.nv) & (f >= self.nf)
            ee = (a < self.ne) & (b >= self.ne)
            if not parts:
                vt |= f < self.nf
                ee |= b < self.ne
            parts.append((v[vt], fids[f[vt]], eids[a[ee]], eids[b[ee]]))
        v, f, a, b = (np.concatenate(column).astype(np.int32, copy=False) for column in zip(*parts))
        return replace(pairs, vertex_ids=v, face_ids=f, edge_a=a, edge_b=b)
