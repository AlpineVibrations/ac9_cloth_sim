# SPDX-License-Identifier: GPL-3.0-or-later
"""Band on Edge extends a narrow band from its partners' placed sewn edge."""
import json

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from . import band_geometry
from . import messages as MSG
from . import placed_view as PLV
from . import prepare_build as PB
from . import store
from . import units as U
from .i18n import tx

LAID_PROP = PLV.LAID_PROP


def _object(spec, piece):
    ob = PLV.objects(spec).get(piece)
    return ob if ob is not None and ob.get(PLV.PROP) == piece else None


def band_why(spec, piece):
    """Why `piece` is not a band to lay (None when it is): Simulate's lay's shape conditions (core/lay.py 2 and the
    length against the width of 3) without its width limit, the user picking the piece. A panel laid on one edge
    collapsed (the user's 455 x 311 mm rectangle sewn to three pieces, 10/22: 1243 triangles of no area, the solver
    stopped on them)."""
    from .core import lay as CL
    from .core import roles as RO
    try:
        f = RO.facts(spec).get(piece)
    except Exception:
        f = None
    if f is None or not f['sewn']:
        return tx("{0} is not sewn to another piece", piece)
    long_x = f['w'] >= f['h']
    short, long_ = min(f['w'], f['h']), max(f['w'], f['h'])
    if long_ < 4.0 * short:
        return tx("{0} is not a narrow band ({1} x {2}): Band on Edge lays bands (a rib); "
                  "Part to Seam carries a part", piece, U.fmt(bpy.context, long_), U.fmt(bpy.context, short))
    sides = [P for y_ in f['sewn'] for P in f['sides'].get(y_, [])]
    c = 1 if long_x else 0
    if sides and (max(float(np.max(np.asarray(P)[:, c])) for P in sides)
                  - min(float(np.min(np.asarray(P)[:, c])) for P in sides)) > CL.EDGE_FRAC * short:
        return tx("{0} is sewn on more than one long side: Band on Edge lays a band sewn along one edge", piece)
    return None


def _squashed(V, T, Y, lo=0.1):
    """Triangles whose area laid is under lo times their area on the pattern: the solver drops them and stops (the
    user's rectangle 10/22). Stretched ones are left: the T-shirt rib's 22 over the 4 bridged shoulder gaps (375 mm
    edges) close as the shoulders are sewn; its least laid ratio is 0.305 (10/22)."""
    T = np.asarray(T)
    a3 = 0.5 * np.linalg.norm(np.cross(Y[T[:, 1]] - Y[T[:, 0]], Y[T[:, 2]] - Y[T[:, 0]]), axis=1)
    d1, d2 = V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
    a2 = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])
    return int((a3 < lo * a2).sum())


@PB.prepared_consumer
def lay(context, spec, piece, got=None, targets=None, *, preparation=None):
    """Band on Edge on one piece. Returns (ok, message)."""
    from . import place_seam as PS
    from . import placement as PL
    ob = _object(spec, piece)
    if ob is None:
        return PB.refuse(preparation, tx("{0} has no adjusted shape: Place it first", piece))
    if PLV.has_edits(ob):
        return PB.refuse(preparation, tx("{0}'s adjusted shape was edited vertex by vertex: Back to Placed Shape first", piece))
    if any(f.get('piece') == piece and abs(float(f.get('deg') or 0)) >= 90.0 for f in spec.get('folds', [])):
        return PB.refuse(preparation, tx("{0} has a fold of 90 degrees or more: Band on Edge lays one layer", piece))
    from .core import place_targets as TS
    why = band_why(TS.filter_spec(spec, piece, targets) if targets is not None else spec, piece)
    if why:
        return PB.refuse(preparation, why)
    if got is None:
        got, why = PS.shapes(context, spec, preparation=preparation)
        if got is None:
            return PB.refuse(preparation, why)
    pat, tris, X = TS.filter_stitches(got, piece, targets)
    names = [str(n) for n in pat['names']]
    if piece not in names:
        return PB.refuse(preparation, tx("{0} is not placed", piece))
    off = np.cumsum([0] + [len(x) for x in X])
    st = np.asarray(pat['stitch'])
    k = names.index(piece)
    co, tri = PL.body_arrays(context, context.scene.ac9_cloth_sim.body)
    positions = np.vstack(X)
    flat = np.vstack([pat[f"V{i}"] for i in range(len(names))])
    vertex_pieces = np.repeat(np.arange(len(names)), np.diff(off))
    stitches = np.c_[off[st[:, 0]] + st[:, 1], off[st[:, 2]] + st[:, 3]]
    if len(tri):
        surface = BVHTree.FromPolygons(co, tri, all_triangles=True)
    else:
        partners = np.unique(np.r_[st[(st[:, 0] == k) & (st[:, 2] != k), 2],
                                   st[(st[:, 2] == k) & (st[:, 0] != k), 0]])
        if not len(partners):
            return PB.refuse(preparation, tx("{0} is not sewn to another piece", piece))
        partner_faces = np.vstack([tris[j] + off[j] for j in partners])
        surface = BVHTree.FromPolygons(positions, partner_faces, all_triangles=True)
    Xr, row = band_geometry.lay_band(positions, flat, vertex_pieces, stitches, k, surface, has_body=bool(len(tri)))
    if Xr is None:
        return PB.refuse(preparation, tx("{0}: Band on Edge needs a usable surface and two distinct stitch points", piece))
    Vk = np.asarray(pat[f"V{k}"], float)
    bad = _squashed(Vk, tris[k], Xr)
    if bad:
        return PB.refuse(preparation, tx("{0} not laid: {1} triangles would be squashed flat", piece, bad))
    # the shape before it, as Part to Seam keeps it: Back to Adjusted Shape puts this back (user 2026-11-01: the two the same,
    # back to the shape on the guide before the press)
    PLV.save_before_seam(ob, spec)
    why = PS.write_shape(ob, Vk, tris[k], Xr)
    if why:
        return PB.refuse(preparation, why)
    ob[LAID_PROP] = json.dumps({'partners': [names[j] for j in row.get('partners', []) if j < len(names)],
                                'bridged_mm': row.get('bridged_mm', [])})
    PLV.invalidate_shown()
    pn = ", ".join(names[j] for j in row.get('partners', []) if j < len(names))
    msg = tx("{0} laid on its edge to {1}", piece, pn)
    if row.get('bridged_mm'):
        msg += tx(" (over {0} gaps where they are not sewn yet)", len(row['bridged_mm']))
    # Keep the laid shape and locate any remaining intersections.
    from . import place_settle as PT
    from . import dress as D
    others = [(X[j], tris[j]) for j in range(len(names)) if j != k]
    sewn = np.zeros(len(Xr), bool)       # triangles on the seam sit on their partners
    sewn[st[(st[:, 0] == k) & (st[:, 2] != k), 1].astype(int)] = True
    sewn[st[(st[:, 2] == k) & (st[:, 0] != k), 3].astype(int)] = True
    num = PT.measure(Xr, Vk, tris[k], sewn, D.body_bvh(co, tri), others)
    left = PT.mark(ob, Vk, tris[k], num)
    if num['inside'] or num['cross']:
        msg += tx("; inside the body {0}, through other cloth {1}", num['inside'], num['cross'])
        if left:
            msg += tx(" ({0} affected vertices; use Diagnose to locate them)", left)
    if row.get('ratio_off'):
        msg += tx("; its sewn edge is {0:.2f} times its length", row['ratio'])
    return True, msg


class AC9_OT_SimLayOnEdge(bpy.types.Operator):
    """Choose target pieces, then lay the selected narrow bands on their sewn edges, extending the bands' width. Shift-click adds targets, A chooses all, Enter applies, Esc cancels. Other seams stay enabled for simulation"""
    bl_idname = "ac9_cloth_sim.lay_on_edge"
    bl_label = "Band on Edge"
    bl_translation_context = 'ac9_cloth_sim'
    bl_options = {'REGISTER', 'UNDO'}

    target_pieces: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    moving_pieces: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import place_targets
        return place_targets.invoke(self, context, event)

    def modal(self, context, event):
        from . import place_targets
        return place_targets.modal(self, context, event)

    def cancel(self, context):
        from . import place_targets
        place_targets.finish(self, context)

    @classmethod
    def poll(cls, context):
        spec = store.get(context)[0]
        if spec is None or not spec.get('placement'):
            return False
        from . import dress as D
        from . import placement as PL
        if D.AC9_OT_SimDress.running():
            cls.poll_message_set(tx("Not while a simulation runs"))
            return False
        # why it is grey, on the button's tooltip (user 2026-10-22: could not tell why it could not be pressed)
        sel = PL.selected_pieces(context)
        if not sel:
            cls.poll_message_set(tx("Select a piece first (on the pattern)"))
            return False
        from . import place_seam as PS
        # the selected piece's own state only, not its partners' (user 2026-10-24)
        worn = PS.on_garment(spec, sel)
        if worn and len(worn) == len(sel):
            cls.poll_message_set(tx("{0} is part of the dressed garment: Back to Adjusted Shape it first (Placement)",
                                    ", ".join(worn[:3])))
            return False
        # not placed: placed by the pieces it is sewn to when they are (user 2026-10-22)
        if not any(n in spec['placement'] or PS.sewn_to_placed(spec, n) for n in sel):
            cls.poll_message_set(tx("The selected piece is not placed: Place it first"))
            return False
        return True

    @PB.prepared_consumer
    def execute(self, context, *, preparation=None):
        from . import placement as PL
        from . import place_seam as PS
        spec, _ = store.get(context)
        from . import place_targets
        try:
            requested, targets = place_targets.arguments(self, context)
            place_targets.validate(context, requested, targets)
        except ValueError as exc:
            self.report({'WARNING'}, MSG.exception_message(exc))
            return {'CANCELLED'}
        names = [n for n in PL.lead_only(spec, requested)
                 if n in spec['placement'] or PS.sewn_to_placed(spec, n)]
        worn = PS.on_garment(spec, names)
        if worn:
            self.report({'WARNING'}, MSG.message("{0} is part of the dressed garment: Back to Adjusted Shape it first (Placement)",
                                        MSG.join(', ', worn)))
            names = [n for n in names if n not in worn]
        lines0 = []
        for n in [n for n in names if n not in spec['placement']]:
            with preparation.attempt() as child:
                sp, why = PS.place_by_partners(context, spec, n, targets=targets, preparation=preparation)
                if sp is not None:child.accept()
            if sp is None:
                names.remove(n)
                self.report({'WARNING'}, why)
                continue
            spec = sp
            lines0.append(tx("{0} placed by the pieces it is sewn to", n))
        for m in lines0:
            self.report({'INFO'}, m)
        spec = PS.objects_for(context, spec, names, preparation=preparation)
        lead = {o[PLV.TWIN_PROP]: o[PLV.PROP] for o in PLV.objects(spec).values() if o.get(PLV.TWIN_PROP)}
        names = list(dict.fromkeys(n if _object(spec, n) is not None else lead.get(n, n) for n in names))
        ok_any = False
        for n in names:
            with preparation.attempt() as child:
                ok, msg = lay(context, spec, n, got=PS.fresh_shapes(context) if len(names) == 1 and lines0 else None,
                              targets=targets, preparation=preparation)
                if ok:
                    PS.mark_on_next_run(store.get(context)[0], [n], preparation=preparation)
                    child.accept()
            spec = store.get(context)[0]
            ok_any |= ok
            self.report({'INFO'} if ok else {'WARNING'}, msg)
        return {'FINISHED'} if ok_any else {'CANCELLED'}


CLASSES = (AC9_OT_SimLayOnEdge,)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
