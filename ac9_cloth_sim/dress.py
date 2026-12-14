# SPDX-License-Identifier: GPL-3.0-or-later
from .i18n import tip
"""Prepare AC9 pattern pieces, sew and drape them with NeDO, and publish the finished garment.

Job folder: <blend folder>/AC9_ClothSim_jobs/<time>/ (or the system temp folder for an unsaved file).
"""
from . import messages as MSG
import copy
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from contextlib import contextmanager, nullcontext
from .i18n import CTX, rpt, tx, wrap

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from mathutils.geometry import delaunay_2d_cdt

from . import button_view as BV
from . import zipper_view as ZV
from . import pattern_view as PV
from . import placement as PL
from . import placed_view as PLV
from . import store
from . import prepare_build as PB
from . import job_archive as JA
from . import blend_record as BR
from . import live_key as _LK
from . import undo_guard as UG
from .core import attach as AT
from .core import body_axes as BA
from .core import buttons as BT
from .core import zippers as ZP
from .core import elastic as EL
from .core import fabric as FA
from .core import pattern_build
from .core import phase_from as PHF
from .core import presets
from .core import prepare_plan as PP
from .core import shape_source as SH
from .core import recipe
from .core import roles
from .core import result_names as RN
from .core import seam_path as SPATH
from .core import simlog
from .core import spec as S
from .solver import arm_mask
from .solver.lifecycle_trace import mark as _trace, directory as _trace_dir
from .solver import preload_status as _preload_status
from .solver import preload_config as _preload_config
from .core import prepared_candidate as _prepared_candidate
from .core import live_session as _live_session
from .core import session_acquire as _session_acquire
from .solver.stop_control import retire, reap_retired, process_running
from .solver.stop_control import retired_running as _legacy_retired_running
from . import selection as SEL

GARMENT_PREFIX = "AC9_Garment_"
COLLIDER_PROP = "ac9_collider"      # on an object: it is a static obstacle for the next Dress (an inner layer)
# on the garment: the pieces Reset with a selection put back (JSON list). The next Simulate / Live starts them from
# their adjusted shapes and sews them on, the rest goes on from the result (user 2026-10-14: one piece changed is no
# reason to dress the whole garment again)
RESET_PROP = "ac9_reset_pieces"
# prepare takes the start plan's pieces (a placed object moved by hand, the mirrored half of such a pair) from the
# screen before its other steps, so they work on the shape seen (core/start_plan.py). False: after them only (the
# safety net), as before
START_FROM_SCREEN_FIRST = True
# on the garment: the timeline frame the next Phase Sim goes on from, kept when its shape was taken at that frame (a
# Reset of some pieces, Fix This Frame, a piece moved on it): the frame on screen may change since. Without it, the frame
# on screen (core/phase_from.py; user 2026-11-04: go on from the frame, as the same run would have)
FROM_FRAME_PROP = "ac9_from_frame"


def reset_pieces(g):
    """The pieces a Reset put back on the garment g ([] if none)."""
    if g is None or not g.get(RESET_PROP):
        return []
    try:
        return [str(n) for n in json.loads(g[RESET_PROP])]
    except (TypeError, ValueError):
        return []


def garment_name(spec):
    return GARMENT_PREFIX + spec['name']


def garment(spec, context=None, **kwargs):
    """The document's existing mesh; garment_name is only its creation label."""
    from . import garment_owner
    return garment_owner.garment(spec, context, **kwargs)


def job_alive(d):
    """The job folder is there with its result (job.json, scene.idx.npz). A folder in the system temp folder (a Dress
    run before the .blend was saved) is emptied by Windows' cleanup (Storage Sense) but left, with the drape.pc2 the
    file kept open: it is lost as a folder that is gone is, and the garment goes on from its own shape
    (job_or_from_mesh). It crashed Live with job.json not found (user 2026-11-01)."""
    from . import result_reference as RR
    return RR.inspect(d).has_reference_files


def job_of(g):
    """Read the stored/cache-derived result folder without repairing saved properties.

    A legacy index-only cache remains readable; job_alive describes the stricter two-file capability.
    Operations that need to persist a recovered reference call repair_job_reference explicitly.
    """
    from . import result_reference as RR
    ref = RR.resolve(g)
    return ref.path if ref is not None else None


def repair_job_reference(g):
    from . import result_reference as RR
    return RR.repair(g)


def collider_objects(context, exclude=None):
    # the other garments with a result are obstacles on their own (other_garments): not twice
    return [ob for ob in context.scene.objects if ob.type == 'MESH' and ob.get(COLLIDER_PROP) and ob != exclude
            and not ob.name.startswith(GARMENT_PREFIX)]


FLOOR_HALF_MM = 5000.0       # the floor box's half size in x and y (mm): wider than any garment or bag
FLOOR_DEPTH_MM = 20.0        # its depth under Z = 0 (mm): a 20 mm box let no cloth through where a plane could


def floor_arrays():
    """The floor (scene.ac9_cloth_sim.floor) as an obstacle: a box from Z = -FLOOR_DEPTH_MM to 0, its faces facing
    out, (vertices mm, triangles). Added to the obstacles as a Collision object is (collider arrays)."""
    a, d = FLOOR_HALF_MM, FLOOR_DEPTH_MM
    co = np.array([[x, y, z] for z in (-d, 0.0) for y in (-a, a) for x in (-a, a)], np.float64)
    # 0..3 the bottom (z -d), 4..7 the top (z 0); in each: (-a,-a) (a,-a) (-a,a) (a,a)
    tri = np.array([[4, 5, 7], [4, 7, 6],          # top, up
                    [0, 3, 1], [0, 2, 3],          # bottom, down
                    [0, 1, 5], [0, 5, 4],          # y = -a
                    [2, 6, 7], [2, 7, 3],          # y = +a
                    [0, 4, 6], [0, 6, 2],          # x = -a
                    [1, 3, 7], [1, 7, 5]], np.int64)   # x = +a
    return co, tri


NO_SUPPORT = ("  No body, Collision object or floor: sewn without gravity and stopped there "
              "(turn on Floor (Z = 0) or add a Collision object to drape)")


def _no_support_stages(stg):
    """The stages run with nothing to land on: those without gravity; with none, the last one without it."""
    kept = [s_ for s_ in stg if float(s_[1].get('gravity_z', -9.81)) == 0.0]
    if not kept:
        kept = [stg[-1]]
        kept[0][1]['gravity_z'] = 0.0
    return kept


def collider_arrays(context, exclude=None):
    """(the Collision objects, [(vertices mm, triangles)] of them and of the floor when it is on)."""
    cols = collider_objects(context, exclude=exclude)
    arr = [PL.body_arrays(context, ob) for ob in cols]
    if context.scene.ac9_cloth_sim.floor:
        arr.append(floor_arrays())
    return cols, arr


def job_last_frame(job):
    """The result's last shape (meters, full garment), or None: final.npy once the frames were dropped (another
    garment simulated since, drop_frames), else the last frame written (a job stopped on an anomaly has no frames
    for its later stages)."""
    from . import result_reference as RR
    return RR.last_frame(job)


def _job_info(job):
    from . import result_reference as RR
    try:
        return RR.open_result(job).info
    except ValueError:
        return None


def _stage_steps(job, info):
    """Each stage's solver steps in the job's frames (job.json 'stage_steps', written since 2026-11-04; else the
    stages' frames files), or None."""
    if info.get('stage_steps') is not None:
        return [int(x) for x in info['stage_steps']]
    out = []
    for k in range(len(info.get('stages', []))):
        p = os.path.join(job, f"s{k + 1}", 'frames.npy')
        if not os.path.exists(p):
            break
        try:
            out.append(len(np.load(p, mmap_mode='r')) - 1)
        except (OSError, ValueError):
            return None
    return out or None


def _plan_place(job, sample, depth=0):
    """Where drape cache sample `sample` of a Phase Sim job is in its plan: (plan stage, frame in it, the plan's stage
    labels), 'end' past its last stage, or None when the job is not a Phase Sim's (a Continue, Live or Local Sim, a
    pattern edit carried over, a garment taken from the .blend) or cannot be read. A job that went on from a frame of
    another starts with that one's samples (job.json phase_from 'prefix'): those are looked up there."""
    info = _job_info(job) if job and depth < 20 else None
    if info is None or info.get('kind') in ('continue', 'live', 'local') or info.get('from'):
        return None
    pf = info.get('phase_from') or {}
    pre = int(pf.get('prefix', 0))
    if sample < pre:
        return _plan_place(pf.get('job'), sample, depth + 1)
    steps = _stage_steps(job, info)
    n = info.get('frames_cached')
    if not steps or not n:
        return None
    step = sample - pre if int(n) - pre == sum(steps) + 1 else PHF.sample_step(sample - pre, int(n) - pre, sum(steps))
    k, j = PHF.locate(steps, step)
    if k >= len(info.get('stages', [])):
        return 'end'
    k, j = PHF.plan_place(info, k, j)
    return k, j, list(info.get('plan_stages') or info['stages'])


def _drape(g):
    return next((m for m in g.modifiers if m.type == 'MESH_CACHE' and m.filepath), None) if g is not None else None


def phase_point(context, g):
    """Where the next Phase Sim on garment g goes on from (user 2026-11-04: from the frame, as the same run would
    have; core/phase_from.py). The frame: the one kept on the garment (FROM_FRAME_PROP: its shape was taken there),
    else the one on screen while its frames play. Returns None (go on as Continue: no Phase Sim's frames to go on
    from, or past their end), 'start' (its first frame with nothing changed by hand on the garment: the run again
    from the placement) or {'stage', 'frame' (in the plan), 'plan' (its stage labels), 'timeline_frame', 'sample'
    (the drape sample of that frame), 'job'}."""
    job = job_of(g)
    if not job:
        return None
    tf = g.get(FROM_FRAME_PROP)
    m = _drape(g)
    if tf is None:
        if frozen(g) or m is None:
            return None
        tf = context.scene.frame_current
    sample = max(int(tf) - int(m.frame_start if m is not None else 1), 0)
    if g.get(FROM_FRAME_PROP) is None and m.cache_format == 'PC2':
        co = _pc2_frame(bpy.path.abspath(m.filepath, library=g.library), sample,
                        generation=str(g.get('ac9_job_generation', '')) or None)
        if co is None or len(co) != len(g.data.vertices):
            return None
    pp = _plan_place(job, sample)
    if pp is None or pp == 'end':
        return None
    k, j, plan = pp
    if k == 0 and j == 0 and not frozen(g):
        return 'start'
    return {'stage': k, 'frame': j, 'plan': plan, 'timeline_frame': int(tf), 'sample': sample, 'job': job}


_SPECS_CACHE = {}       # Text name -> ((pointer, hash of its text), parsed spec or None): garment_specs


def garment_records():
    """(owner Text, spec) for every document, without collapsing equal garment labels. Each Text is
    parsed again only when its text changed (every prepare calls this, through other_garments). The specs are shared
    with the next call: read them, do not change them."""
    out = []
    seen = set()
    for t in bpy.data.texts:
        if not t.name.startswith(store.TEXT_NAME) and not t.users:
            continue
        seen.add(t.name)
        s = t.as_string()
        k = (t.as_pointer(), hash(s))
        hit = _SPECS_CACHE.get(t.name)
        if hit is not None and hit[0] == k:
            sp = hit[1]
        else:
            try:
                sp = S.loads(s)
                if not isinstance(sp.get('name'), str) or not isinstance(sp.get('pieces'), list):
                    raise ValueError('Not a garment document')
                from . import look_reference as LR
                LR.bind_owner(t, sp, reader='garment_specs')
            except Exception:
                sp = None
            _SPECS_CACHE[t.name] = (k, sp)
        if sp is not None:
            out.append((t, sp))
    for n in [n for n in _SPECS_CACHE if n not in seen]:
        del _SPECS_CACHE[n]
    return out


def garment_specs():
    """Compatibility map keyed by actual object names, including same-name documents."""
    out = {}
    for t, sp in garment_records():
        g = garment(sp, owner=t)
        if g is not None:
            out[g.name] = sp
        else:
            out.setdefault(garment_name(sp), sp)
    return out


def _frames_of(g, job):
    """(the garment's Mesh Cache modifiers, its job's frame files): what drop_frames drops (both empty: nothing)."""
    caches = [m for m in g.modifiers if m.type == 'MESH_CACHE']
    files = [os.path.join(job, RN.PC2)] if os.path.isfile(os.path.join(job, RN.PC2)) else []
    for n in sorted(os.listdir(job)):
        if n.startswith('s') and n[1:].isdigit():
            files += [os.path.join(job, n, f) for f in ('frames.npy', 'live.npy') if os.path.exists(os.path.join(job, n, f))]
    return caches, files


# files of other garments' frames dropped as a run started (other_garments): deleted once the run wrote a frame.
# A run that wrote none is undone (Ctrl+Z state), and the garments must find their frames again (2026-11-01)
@dataclass(frozen=True)
class PendingCacheDelete:
    path: str
    job: str
    owner_uid: int


_DROP_LATER = []


def _canonical_path(path, library=None):
    return os.path.normcase(os.path.realpath(bpy.path.abspath(str(path), library=library)))


def _job_readers(job, exclude_uid=None, include_owner_cache=False):
    """Loaded result owners, including objects in other scenes and cache-only legacy readers."""
    target = _canonical_path(job)
    readers = []
    for ob in bpy.data.objects:
        if ob.type != 'MESH':
            continue
        excluded = ob.session_uid == exclude_uid
        stored = ob.get('ac9_job')
        direct = not excluded and bool(stored) and _canonical_path(stored, ob.library) == target
        cached = (not excluded or include_owner_cache) and any(
            m.type == 'MESH_CACHE' and m.filepath
            and _canonical_path(os.path.dirname(bpy.path.abspath(m.filepath, library=ob.library))) == target
            for m in ob.modifiers)
        if direct or cached:
            readers.append(ob)
    return readers


def _queued_cache(path):
    return any(item.path == path for item in _DROP_LATER)


def drop_later_done(keep):
    """The run ended: delete the frames other_garments dropped (keep False) or forget them (keep True: undone)."""
    files, _DROP_LATER[:] = list(_DROP_LATER), []
    if keep:
        return
    for item in files:
        # A copy can acquire the result after deletion was queued.
        if _job_readers(item.job, exclude_uid=item.owner_uid, include_owner_cache=True):
            continue
        try:
            os.remove(item.path)
        except OSError:
            pass


@dataclass(frozen=True)
class FrameDropPlan:
    object: object
    object_uid: int
    mesh_uid: int
    job: str
    caches: tuple
    files: tuple
    shared: bool
    positions: np.ndarray
    original: np.ndarray
    scene: object
    world_matrix: np.ndarray

    def require_current(self):
        g = self.object
        current = tuple(PB.modifier_values(m) for m in g.modifiers if m.type == 'MESH_CACHE')
        raw = np.empty(len(g.data.vertices) * 3, np.float32)
        g.data.vertices.foreach_get('co', raw)
        if (g.session_uid != self.object_uid or g.data.session_uid != self.mesh_uid or job_of(g) != self.job
                or self.scene.objects.get(g.name) != g or current != self.caches
                or bool(_job_readers(self.job, exclude_uid=g.session_uid)) != self.shared
                or not np.array_equal(np.array(g.matrix_world), self.world_matrix)
                or not np.array_equal(raw.reshape(-1, 3), self.original)):
            raise ValueError('An obstacle changed during preparation; its result was kept')


def plan_frame_drop(context, g):
    """Resolve the existing last-frame/hand-edit precedence without retiring any cache or writing a file."""
    job = job_of(g)
    if not job:
        return None
    caches, files = _frames_of(g, job)
    shared = bool(_job_readers(job, exclude_uid=g.session_uid))
    files = [] if shared else [f for f in files if not _queued_cache(f)]
    if not caches and not files:
        return None
    playing = any(m.show_viewport for m in caches)
    X = job_last_frame(job) if playing else None
    if X is not None and len(X) != len(g.data.vertices):
        X = None
    if X is None:
        X = shown_shape(context, g) * 0.001 if not playing else None
    if X is None:
        return None
    if g.mode == 'EDIT':
        g.update_from_editmode()
    X = _valid_positions(X, len(g.data.vertices))
    raw = np.empty(len(g.data.vertices) * 3, np.float32)
    g.data.vertices.foreach_get('co', raw)
    return FrameDropPlan(g, int(g.session_uid), int(g.data.session_uid), job,
                         tuple(PB.modifier_values(m) for m in caches), tuple(files), shared,
                         X.copy(), raw.reshape(-1, 3), context.scene, np.array(g.matrix_world))


def apply_frame_drop(plan, later=False):
    """Commit a preflighted retirement; the prepare boundary owns rollback when committing several owners."""
    g, job, files, shared, X = plan.object, plan.job, plan.files, plan.shared, plan.positions
    if g.data.users > 1:
        g.data = g.data.copy()
    for m in [m for m in g.modifiers if m.type == 'MESH_CACHE']:
        g.modifiers.remove(m)
    g.data.vertices.foreach_set('co', np.asarray(X, np.float32).ravel())
    g.data.update()
    g.pop('ac9_edit_frame', None)
    stage = 0
    for f in files:
        b = os.path.basename(os.path.dirname(f))
        if os.path.basename(f) == 'frames.npy' and b[1:].isdigit():
            stage = max(stage, int(b[1:]))
    if not shared:
        np.save(os.path.join(job, 'final.npy'), np.asarray(X, np.float32))
        json.dump({'stage': stage, 'dropped': time.strftime('%Y-%m-%d %H:%M:%S')},
                  open(os.path.join(job, 'final.json'), 'w', encoding='utf-8'))
    n = 0
    for f in files:
        if later:
            _DROP_LATER.append(PendingCacheDelete(f, job, g.session_uid))
            n += 1
            continue
        try:
            os.remove(f)
            n += 1
        except OSError:
            pass
    _RESULT_CACHE.pop(os.path.join(job, 'job.json'), None)
    return n


def drop_frames(context, g, later=False):
    """Keep the existing last shape and retire its frames at an explicit operation boundary."""
    plan = plan_frame_drop(context, g)
    return apply_frame_drop(plan, later=later) if plan is not None else 0


def other_garments(context, spec, *, _build=None, read_only=False):
    """The other garments with a result, as obstacles (P1 #9 step A, user 2026-10-13: automatic): the
    shape each shows (its frames dropped first, drop_frames), without the triangles of its pieces that are Off
    (Pattern / All). Returns ([(name, co mm, tri)], report lines)."""
    current = garment(spec, context)
    specs = garment_specs()
    depsgraph = context.evaluated_depsgraph_get() if read_only else None
    out, rep = [], []
    for ob in context.scene.objects:
        if ob.type != 'MESH' or not ob.name.startswith(GARMENT_PREFIX) or ob == current or not job_of(ob):
            continue
        sp = specs.get(ob.name)
        names = json.loads(ob.get('ac9_piece_names', '[]'))
        off = {p['name'] for p in (sp or {}).get('pieces', []) if S.piece_state(p) == 'off_all'}
        if names and off >= set(names):
            rep.append(f"  {ob.name[len(GARMENT_PREFIX):]}: all its pieces are off, not an obstacle")
            continue
        planned = plan_frame_drop(context, ob) if _build is not None and not read_only else None
        if planned is not None:
            _build.stage_obstacle(planned)
        nd = len(planned.files) if planned is not None else (
            drop_frames(context, ob, later=True) if _build is None and not read_only else 0)
        if nd:
            rep.append(f"  {ob.name[len(GARMENT_PREFIX):]}: its frames dropped, the last shape kept ({nd} files)")
        source = ob.evaluated_get(depsgraph) if read_only else ob
        co, tri = _obstacle_arrays(source, names, off, planned.positions if planned is not None else None)
        # its pattern changed after its result: it is still an obstacle in the old shape (not stopped, said)
        stale = False
        try:
            from . import result_reference as RR
            js = json.loads(RR.open_result(job_of(ob)).dressed_spec_text() or 'null')
            edges = lambda s_: {p['name']: [e['pts'] for e in p['edges']] for p in s_['pieces']
                                if p.get('enabled', True)}
            stale = sp is not None and edges(js) != edges(sp)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        rep.append(f"  obstacle {ob.name[len(GARMENT_PREFIX):]}: {len(tri)} triangles"
                   + (f" ({len(off & set(names))} piece(s) off left out)" if off & set(names) else "")
                   + (" -- its pattern changed after its result (old shape)" if stale else ""))
        out.append((ob.name, co, tri))
    return out, rep


def _obstacle_arrays(ob, names, off, positions=None):
    """Read the planned frozen shape, including its own n-gon triangulation, without changing the original mesh."""
    me = ob.data.copy() if positions is not None else ob.data
    try:
        if positions is not None:
            me.vertices.foreach_set('co', np.asarray(positions, np.float32).ravel())
            me.update()
        me.calc_loop_triangles()
        nv = len(me.vertices)
        co = np.empty(nv * 3, np.float64)
        me.vertices.foreach_get('co', co)
        M = np.array(ob.matrix_world)
        co = (np.c_[co.reshape(-1, 3), np.ones(nv)] @ M.T)[:, :3] * 1000.0
        tri = np.empty(len(me.loop_triangles) * 3, np.int64)
        me.loop_triangles.foreach_get('vertices', tri)
        tri = tri.reshape(-1, 3)
        pa = me.attributes.get('ac9_piece')
        if off and pa is not None and names:
            fpc = np.empty(len(me.polygons), np.int64)
            pa.data.foreach_get('value', fpc)
            poly = np.empty(len(me.loop_triangles), np.int64)
            me.loop_triangles.foreach_get('polygon_index', poly)
            offi = [i for i, n in enumerate(names) if n in off]
            tri = tri[~np.isin(fpc[poly], offi)]
        return co, tri
    finally:
        if positions is not None:
            bpy.data.meshes.remove(me)
MARGIN = 8.0          # mm: every vertex starts at least this far outside the body
RING_FRACTION = 0.9   # a piece that goes this far round its guide is a closed band
RING_GAP = 6.0        # mm left open where a band's ends meet (the seam closes it)
SIDE_GAP = 3.0        # mm: a piece on a leg guide stays on its own side of x = 0
SOLVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'solver', 'newton_vbd.py')
RUN_STAGES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'solver', 'run_stages.py')


def addon_prefs(context):
    a = context.preferences.addons.get(__package__)
    return a.preferences if a else None


def experimental(context=None):
    """The Experimental Features preference (off by default, user 2026-11-12): what only it shows."""
    p = addon_prefs(context or bpy.context)
    return bool(getattr(p, 'experimental', False))


# A Windows process that dies in native code ends with an NTSTATUS (0xC0000005 access violation, 0xC0000374 heap
# corruption, 0xC0000409 stack buffer overrun...); a Python stop ends with 0-3.
def _abnormal_exit(code):
    return isinstance(code, int) and not (0 <= code <= 3)


def _stage_failure_text(k, sd, proc, job_dir):
    """The failure line for a stage that left no run_log.json, told apart by how it ended (Fable review
    REVIEW_fable_crash_audit_2026-11-22 R3): the process died in native code (it may pass when pressed again: the
    11/21 heap corruption did), or a Python error with its message. None: nothing more than 'see stdout.txt'."""
    code, message = None, None
    try:
        code = proc.poll() if proc is not None else None
    except OSError:
        pass
    sf = os.path.join(sd, 'session_failure.json')
    if os.path.exists(sf):                          # a kept-solver job: the worker's own exit code and message
        try:
            row = json.load(open(sf, encoding='utf-8'))
            if row.get('process_code') is not None:
                code = row['process_code']
            message = (row.get('receipt') or {}).get('message')
        except (OSError, ValueError, AttributeError):
            pass
    out = os.path.join(sd, 'stdout.txt')
    if _abnormal_exit(code):
        return MSG.message("The solver process ended abnormally (code 0x{0:08X}) in stage {1}. Press again: it may "
                  "run the second time. If it keeps happening, please send the folder {2} to the developers "
                  "(details: {3})", code & 0xFFFFFFFF, k + 1, job_dir, out)
    if message:
        return MSG.message("stage {0} failed: {1} (details: {2})", k + 1, message, out)
    return None


# the name of the one switch for a sooner start, read by the preference and by every message that names it
FAST_START_NAME = "Fast Simulation Start"

# The frames a run leaves on the timeline, one switch and its buttons, named from one table (user 2026-11-29,
# REVIEW_fable_sim_frames_settings_2026-11-29): off keeps the shape when it stops, on every frame. It replaces Keep
# Cache and Keep All Simulate Frames, whose default kept the sewing frames with no switch on. "Frame" as the
# timeline says it; the run folders beside the .blend are Saved Runs, another thing
KEEP_FRAMES_NAME = "Keep Simulate Frames"
DELETE_FRAMES_NAME = "Delete Frames"
FIX_FRAME_NAME = "Fix This Frame"
SAVED_RUNS_TEXT = "Saved Runs: {0:.0f} MB"
SAVED_RUNS_MEASURING = "Saved Runs: measuring"
DELETE_OLD_RUNS_NAME = "Delete Old Runs"
DELETE_OLD_RUNS_TEXT = "Delete Old Runs ({0:.0f} MB)"


def keep_frames(context=None):
    """Keep Simulate Frames (Preferences, off by default)."""
    p = addon_prefs(context or bpy.context)
    return bool(getattr(p, 'keep_frames', False))


def _migrate_keep_frames():
    """Keep Simulate Frames on for one who had turned Keep All Simulate Frames on (with Keep Cache): everyone else
    starts off, the switch's default -- the old default (Keep Cache on) taken over would have turned it on for all."""
    try:
        p = addon_prefs(bpy.context)
        if p is None or not p.keep_all_frames:
            return
        if not p.is_property_set('keep_frames') and p.keep_cache:
            p.keep_frames = True
        p.keep_all_frames = False       # read once: one who turns the switch off later is not turned on again
    except Exception:
        pass


def fast_start(context=None):
    """Preferences > Fast Simulation Start (on by default): the waiting solver, the Live model kept between runs
    and the Live built ahead, all on or all off. False when the preferences cannot be read."""
    try:
        return bool(getattr(addon_prefs(context or bpy.context), 'fast_start', True))
    except Exception:
        return False


def resident_live(context=None):
    """The waiting solver keeps the last Live run's model and starts the next Live run of the same garment
    structure on it (solver/resident_runner.py; DECISIONS cloth-sim-hstar-resident-2026-11-16). Part of Fast
    Simulation Start."""
    return fast_start(context)


SOLVER_MODULES = ('warp', 'newton')


def newton_python(context):
    """The Python that runs the solver: the preference, else AC9_CLOTH_SIM_PYTHON, else the development
    checkout's environment next to the add-on folder, else Blender's own Python when the release's bundled wheels
    are installed (the release ZIP: warp and newton in the extensions' site-packages)."""
    from . import distribution as runtime
    if runtime.worker_blocked():return None
    prefs = addon_prefs(context)
    for p in ((prefs.newton_python if prefs else ''), os.environ.get('AC9_CLOTH_SIM_PYTHON', '')):
        if not p:continue
        path=os.path.normpath(bpy.path.abspath(p))
        session=globals().get('_LIVE_SESSION')
        # The owned interpreter is already executing this exact configured
        # path. Re-stat'ing its remote executable can stall the UI for seconds.
        # Compatibility and full source/dependency validation still run before
        # any request; changing the preference or ending the process falls
        # through to the ordinary selection checks.
        if (session is not None and not session.poisoned
                and os.path.normcase(path)==os.path.normcase(session.python)
                and session.process.poll() is None):
            return path
        if os.path.exists(path):return path
    # Resolving a development junction can touch the remote checkout. Only
    # inspect that fallback when neither explicit interpreter is available.
    p=os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'sim_spike', 'newton_env', 'Scripts', 'python.exe')
    if os.path.exists(bpy.path.abspath(p)):
        return os.path.normpath(bpy.path.abspath(p))
    if solver_path() is not None and os.path.exists(sys.executable):
        return sys.executable
    return None


def solver_path():
    """The folders holding the bundled solver modules in Blender (for the solver process's PYTHONPATH: Blender's
    Python started on its own does not see the extensions' site-packages), or None when one is missing."""
    import importlib.util
    dirs = []
    for m in SOLVER_MODULES:
        s = importlib.util.find_spec(m)
        if s is None or not s.origin:
            return None
        d = os.path.dirname(os.path.dirname(s.origin))
        if d not in dirs:
            dirs.append(d)
    return dirs


def solver_process_env(python, solver_env):
    """The solver process's environment: the job's solver_env over Blender's, the bundled wheels for Blender's own
    Python (also what the waiting process is started with, _standby_wake)."""
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    env.setdefault('AC9_LIFECYCLE_DIR', _trace_dir())
    # the settings set's solver environment (core/presets.py solver_env): the experiment's softer compression
    # (0.3, set for the jacket and shirt) goes with the sleeved recipe only; the pants' clean runs used the
    # solver's default
    env.pop('NEWTON_VBD_COMPRESSION_SCALE', None)       # only as the job's settings say (headless: from_env)
    env.update(solver_env)
    runtime_temp = JA.worker_temp(bpy.context)
    env.update(TEMP=runtime_temp, TMP=runtime_temp, TMPDIR=runtime_temp)
    if os.path.normcase(python) == os.path.normcase(sys.executable):
        # Blender's own Python (the release): the bundled wheels' folders first
        env['PYTHONPATH'] = os.pathsep.join(solver_path() + [x for x in [env.get('PYTHONPATH')] if x])
    env['AC9_DRESS'] = '1'          # the stage-start check warns and goes on here (solver/start_check.py)
    # the kept Live model (Fast Simulation Start): read by the waiting solver only (solver/live_session_worker.py); a change of the
    # preference changes this environment, so the waiting solver is started again with it
    if resident_live():
        env['AC9_RESIDENT'] = '1'
    else:
        env.pop('AC9_RESIDENT', None)
    from . import distribution as runtime
    return runtime.runtime_environment(python,env)


# ---------------------------------------------------------------- preparation

from .core import triangulation_cache as _triangulation_cache
_TRIANGULATION_CACHE = _triangulation_cache.Cache()


def triangulate(pat):
    key = _triangulation_cache.input_key(pat)
    saved = _TRIANGULATION_CACHE.get(key)
    if saved is not None:
        return saved
    faces, bad = _triangulate_fresh(pat)
    _TRIANGULATION_CACHE.put(key, faces, bad)
    return faces, bad


# one piece's triangles by the piece's own inputs (layout, outline count, constrained edges, holes): after a pattern
# edit only the pieces that changed are triangulated again (all six of a T-shirt took about 0.06 s of each press and
# each build ahead, 2026-11-21). The same inputs give the same triangles: a memo, never an input
_PIECE_TRIS = {}
PIECE_TRIS_ENTRIES = 256


def _piece_tri_key(V, nb, C, rings):
    digest = hashlib.sha256(str(int(nb)).encode('ascii'))
    for a in (V, C, *rings):
        a = np.ascontiguousarray(a)
        digest.update(json.dumps([a.dtype.str, a.shape]).encode('ascii')); digest.update(a.tobytes())
    return digest.hexdigest()


def _triangulate_piece(V, nb, C, rings):
    """(triangles, good): the piece's CDT; good False when the CDT added or merged vertices or left one unused."""
    verts = [Vector((float(x), float(y))) for x, y in V]
    vo, eo, fo, ov, oe, of = delaunay_2d_cdt(verts, [tuple(map(int, e)) for e in C], [list(range(nb))], 1, 1e-6,
                                             True)
    ok = len(vo) == len(V) and all(len(o) == 1 for o in ov)
    remap = np.full(len(vo), -1, np.int64)
    for j, o in enumerate(ov):
        if len(o) == 1:
            remap[j] = o[0]
    T = np.array([[remap[a] for a in f] for f in fo if len(f) == 3], np.int64)
    T = pattern_build.drop_hole_tris(V, T, rings)   # no cloth in a hole (spec.holes)
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    ar = 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    T[ar < 0] = T[ar < 0][:, [0, 2, 1]]
    used = np.zeros(len(V), bool)
    used[T.ravel()] = True
    return T, not (not ok or (T < 0).any() or not used.all())


def _triangulate_fresh(pat):
    """Constrained Delaunay per piece (keeps the input vertex order; fails if the CDT adds or merges vertices)."""
    tris, bad = [], []
    for i in range(len(pat['names'])):
        V, nb, C = pat[f"V{i}"], int(pat['nb'][i]), pat[f"C{i}"]
        rings = pattern_build.hole_rings(pat, i)
        key = _piece_tri_key(V, nb, C, rings)
        hit = _PIECE_TRIS.get(key)
        if hit is None:
            hit = _triangulate_piece(V, nb, C, rings)
            if len(_PIECE_TRIS) >= PIECE_TRIS_ENTRIES:
                _PIECE_TRIS.pop(next(iter(_PIECE_TRIS)))
            _PIECE_TRIS[key] = (hit[0].copy(), hit[1])
        T, good = hit[0].copy(), hit[1]
        if not good:
            bad.append(str(pat['names'][i]))
        tris.append(T)
    # a mirror-meshed twin takes its pair's triangles, turned over (its layout is the pair's mirror image)
    ts = pat.get('twin_src')
    if ts is not None:
        for i, j in enumerate(np.asarray(ts)):
            if j >= 0:
                tris[i] = tris[int(j)][:, [0, 2, 1]].copy()
                nm = str(pat['names'][i])
                if nm in bad and str(pat['names'][int(j)]) not in bad:
                    bad.remove(nm)
    return tris, bad


PRE_AREA = 0.15      # a part placed sewn to its partner is at most this share of the partner's area
MAX_TURN = 0.95       # a piece that is not a band never goes more than this far round (it would overlap itself)


def _min_radius(P):
    """The radius at which the piece's width is MAX_TURN of a full turn (a 296 mm collar on a 43 mm neck guide
    went round 1.1 times and its triangles collapsed onto each other, 2026-09-28)."""
    return float(np.ptp(np.asarray(P, float)[:, 0])) / (2 * np.pi * MAX_TURN)


def _lay_round(g, P, anchor, theta, h, r, r_arc, tilt=0.0):
    """Lay layout points P round guide g: layout +x goes counter-clockwise by x / r_arc radians, +y along the axis,
    at radius r; tilted tilt degrees about the line round the guide through the anchor (body_axes.tilted).
    One wrap for every piece: an open piece keeps its lengths (r_arc == r); a closed one goes once round a ring
    of its own length (r_arc) laid at r (r / r_arc is its stretch)."""
    Q = np.asarray(P, float) - np.asarray(anchor, float)
    th = np.radians(theta) + Q[:, 0] / r_arc
    Rm = np.asarray(g['R'], float)
    rad, up = BA.tilted(Q, r, tilt)
    rad = np.broadcast_to(rad, th.shape)
    return (np.asarray(g['o'], float)[None] + rad[:, None] * (np.cos(th)[:, None] * Rm[0] + np.sin(th)[:, None] * Rm[1])
            + (h + up)[:, None] * Rm[2])


def _wrap(g, P, anchor, theta, h, r, tilt=0.0, wrap=None, rows=None):
    """Isometric wrap round guide g at radius r (never past MAX_TURN round); not isometric when tilted. wrap =
    (top, bottom) shares other than (1, same): bent less, round a wider cylinder or a cone (body_axes.wrap_open, the
    one the Place preview draws), rows its (lowest, highest) layout y relative to the anchor."""
    r = max(r, _min_radius(P))
    if wrap is not None and not (wrap[0] == 1.0 and (wrap[1] is None or wrap[1] == 1.0)):
        return BA.wrap_open(g, np.asarray(P, float) - np.asarray(anchor, float), theta, h, r, wrap[0], wrap[1],
                            rows, tilt)
    return _lay_round(g, P, anchor, theta, h, r, r, tilt)


def _ring_wrap(g, P, anchor, theta, h, width, tilt=0.0, radius=None):
    """A band laid round once, stretched to close (its rest shape stays the flat pattern), at `radius` (default
    its own length's); returns (points, its own length's radius)."""
    r = (width + RING_GAP) / (2 * np.pi)
    return _lay_round(g, P, anchor, theta, h, r if radius is None else radius, r, tilt), r


def _own_side(X, guide_name, cx=0.0):
    """A piece on a leg guide stays on its leg's side of the center plane. The two leg cylinders overlap at the
    hips (centers +-66 mm, radius ~115 mm once clear of the body), so the front panels crossed at the center
    front and were pulled into the body (784 vertices inside, pants, 2026-09-28); the earlier experiment kept
    leg pieces to their side for the same reason."""
    if not guide_name.startswith('leg'):
        return X
    sgn = 1.0 if guide_name.endswith('L') else -1.0
    X = X.copy()
    X[:, 0] = cx + sgn * np.maximum(sgn * (X[:, 0] - cx), SIDE_GAP)
    return X


def arm_skip(pl, arm_faces):
    """The body faces a placed piece does not keep clear of: the arms' (arm_faces), for every piece not on an arm
    guide; none for a piece round an arm. One rule for the start shapes, the hand-placed check and the start check.
    The solver leaves the arms out while the body and collar are sewn (core/recipe: the whole run without sleeves,
    the first stages with them), so the placement keeps clear of the body it meets there. It used to keep clear of
    the arms when no piece was round an arm -- the case the solver drops them -- and a coat's back side panel placed
    between the torso and the hanging arm was pushed out past the forearm, r 193.5 -> 418.8 mm (247.6 with the arms
    left out); placing a sleeve later moved it back unasked."""
    if arm_faces is None or str((pl or {}).get('guide', '')).startswith('arm'):
        return None
    return arm_faces


def _clearance(bvh, X_mm, skip=None):
    """Signed distance (mm) of each point to the body: < 0 inside (by the nearest face's normal). skip: faces
    (bool per BVH face) that do not count -- a point whose nearest face is one of them is clear. With the BVH kept
    (_body_kept) the same points are answered from memory: every press of a placed-shape tool makes the start shapes
    again, the pieces it did not move searching the same radii (310 of 670 ms on the pants, prepare_cache t4).
    No BVH (no body, Collision object or floor): every point clear."""
    if bvh is None:
        return np.full(len(X_mm), 1e9)
    memo = _BODY_KEEP['clear'] if bvh is _BODY_KEEP['bvh'] else None
    if memo is not None:
        X_mm = np.ascontiguousarray(X_mm, float)
        k = (None if skip is None else _BODY_KEEP['skip_key'](skip), X_mm.shape,
             hashlib.sha1(X_mm.tobytes()).digest())     # the points' digest: the bytes themselves held 1.6 MB of keys (pants)
        if k in memo:
            return memo[k].copy()
    out = _clearance_now(bvh, X_mm, skip)
    if memo is not None:
        if len(memo) > 200:                 # one prepare asks 70 (pants) / 30 (jacket); the old answers go with a move
            memo.clear()
        memo[k] = out.copy()
    return out


def _clearance_now(bvh, X_mm, skip):
    out = np.empty(len(X_mm))
    for k, p in enumerate(X_mm * 0.001):
        loc, nrm, fi, d = bvh.find_nearest(Vector(p))
        if loc is None or (skip is not None and skip[fi]):
            out[k] = 1e9
            continue
        s = (Vector(p) - loc).dot(nrm)
        out[k] = d * 1000.0 * (1 if s >= 0 else -1)
    return out


LAYER = 8.0           # mm between pieces that lie on top of each other round one guide


def _girth(body, guide_name, z):
    """Convex (tape-measure) girth of the body section the guide wraps, at height z (mm); None if none (or no body)."""
    from mathutils.geometry import convex_hull_2d
    if body is None:
        return None
    if guide_name in ('torso', 'neck'):
        P = body.torso(z)
    else:
        # bands round a leg or an arm (hems, cuffs) are not detected yet: at the top of a leg guide the section
        # is a small sliver at the crotch (35 mm girth measured) and a panel was taken for a band
        return None
    if P is None or len(P) < 3:
        return None
    H = P[convex_hull_2d([tuple(q) for q in P])]
    return float(np.linalg.norm(np.roll(H, -1, 0) - H, axis=1).sum())


def radius_profile(body, guide_name, g, step=10.0, z_armpit=None):
    """Body radius about a vertical guide's axis per height: (z world mm, r mm), the largest distance from the
    axis of the body section this guide wraps (legs: that leg; above the crotch its side of the hips; torso and
    neck: the center loops, arms left out)."""
    o = np.asarray(g['o'], float)
    arm_x = 0.12 * (body.z1 - body.z0)
    zs = np.arange(o[2] + g['h0'] - 40.0, o[2] + g['h1'] + 40.0, step)
    rs = np.zeros(len(zs))
    sgn = 1 if guide_name.endswith('L') else -1
    for k, z in enumerate(zs):
        if z <= body.z0 or z >= body.z1:
            continue
        L = [P for P in body.loops(z) if abs(P[:, 0].mean()) < arm_x]
        if not L:
            continue
        P = np.vstack(L)
        if guide_name.startswith('leg'):
            P = P[sgn * P[:, 0] > 0]
            if not len(P):
                continue
        rs[k] = np.linalg.norm(P - o[:2], axis=1).max()
    # between sections and where none was found: the neighbors' largest
    good = rs > 0
    if good.any():
        rs = np.interp(zs, zs[good], rs[good])
    rs = np.maximum.reduce([rs, np.r_[rs[1:], rs[-1:]], np.r_[rs[:1], rs[:-1]]])
    if guide_name == 'torso' and z_armpit is not None:
        # above the armpit the section takes in the shoulders and the tops of the arms: the rows went out wide
        # there, the front and back met far apart over the shoulders and were pulled through them when sewn
        # (115 vertices inside a shirt at the shoulders, 2026-09-28)
        r_ap = float(np.interp(z_armpit, zs, rs))
        rs = np.where(zs > z_armpit, np.minimum(rs, r_ap), rs)
    return zs, rs


def _span(V, anchor, theta, h, r, tilt=0.0):
    """(theta lo, theta hi, h lo, h hi) the wrapped piece covers."""
    Q = V - np.asarray(anchor, float)
    up = BA.tilted(Q, r, tilt)[1]
    return (theta + np.degrees(Q[:, 0].min() / r), theta + np.degrees(Q[:, 0].max() / r),
            h + up.min(), h + up.max())


LAYER_BIN_DEG = 3.0       # _layers_met compares points this far apart round the guide ...
LAYER_BIN_MM = 15.0       # ... and along it
LAYER_MIN_HITS = 3        # points of a piece on one surface with the other before it is said to start through it


def _layers_met(g, Xa, Xb):
    """How piece points Xa lie on points Xb laid before them round guide g (mm): 'through' (on one surface, within
    LAYER of each other at the same angle and height), 'inside' (under them, LAYER or more nearer the axis), or None
    (apart). For pieces not on the guide's cylinder (Wrap, user 2026-11-30), whose angles and one radius say nothing."""
    o, Rm = np.asarray(g['o'], float), np.asarray(g['R'], float)

    def polar(X):
        rel = (np.asarray(X, float) - o) @ Rm.T
        return (np.floor(np.degrees(np.arctan2(rel[:, 1], rel[:, 0])) / LAYER_BIN_DEG).astype(int),
                np.floor(rel[:, 2] / LAYER_BIN_MM).astype(int), np.hypot(rel[:, 0], rel[:, 1]))
    ab, zb, rb = polar(Xb)
    near = {}
    for a_, z_, r_ in zip(ab, zb, rb):
        lo, hi = near.get((a_, z_), (r_, r_))
        near[(a_, z_)] = (min(lo, r_), max(hi, r_))
    aa, za, ra = polar(Xa)
    hits, deeper = 0, []
    for a_, z_, r_ in zip(aa, za, ra):
        m = near.get((a_, z_))
        if m is None:
            continue
        if m[0] - LAYER < r_ < m[1] + LAYER:
            hits += 1
        else:
            deeper.append(m[0] - r_)
    if hits >= LAYER_MIN_HITS:
        return 'through'
    if deeper and float(np.median(deeper)) >= LAYER:
        return 'inside'
    return None


def _overlap(a, b):
    """Two spans overlap in angle (mod 360) and in height."""
    if a[3] <= b[2] or b[3] <= a[2]:
        return False
    ca, wa = 0.5 * (a[0] + a[1]), 0.5 * (a[1] - a[0])
    cb, wb = 0.5 * (b[0] + b[1]), 0.5 * (b[1] - b[0])
    d = abs((ca - cb + 180.0) % 360.0 - 180.0)
    return d < wa + wb


IN_BODY = "  in body "       # a report line's start: a placed piece that starts in the body (said and red, never pushed out)
RING_USED = {}                  # band piece -> (its ring as a share of its own length's, Auto): AC9 Piece's Ring Size
                                # shows it (the last shapes made, initial_shape)
CLOSURE_LAST = {}               # band -> (its closure's end on top or None, said by what, the seam id) (last shapes made)
ENDS_LAST = {}                  # piece -> its Ends as laid ('open' | 'closed' | 'left' | 'right'; a file before Ends read
                                # as it was laid then): AC9 Piece's Ends shows it when none is set (the last shapes made)
LAP_LAST = {}                   # lapped piece -> its ends' overlap as laid (mm): AC9 Piece's Overlap shows it on Auto
IN_BODY_LAST = {}               # band -> its vertices in the body at a Ring Size set by hand (the last shapes made)


def _posed(X, pose):
    """X (mm, world, as made) moved by a placed object's pose (placed_view.pose_matrix about the middle of X)."""
    from mathutils import Euler
    org = 0.5 * (X.min(0) + X.max(0))
    R = np.array(Euler(np.radians(pose['rot']).tolist(), 'XYZ').to_matrix())
    return org + np.asarray(pose['loc'], float) + (X - org) @ R.T
BAND_LIFT = 0.0      # mm a band that meets the body may move up its guide (5 mm steps) before it is made wider: none
                     # since 2026-10-25 (a waistband went 25 mm up from where it was placed; the user's rule: nothing
                     # moves a piece by itself, DECISIONS cloth-sim-no-auto-placement-2026-10-25). It is widened, red


def _layers(names, pl, seams):
    """{piece: layer} round each guide, inside out: 0 = sewn to a piece on another guide (a collar stand to the
    bodice, a waistband to the legs), +1 per seam further along pieces on the same guide; unreached pieces last."""
    nb = {n: set() for n in names}
    for sm in seams:
        a, b = sm['a']['piece'], sm['b']['piece']
        if a != b:
            nb[a].add(b)
            nb[b].add(a)
    guide = {n: pl[n]['guide'] for n in names}
    lay = {n: 0 for n in names if any(guide[m] != guide[n] for m in nb[n])}
    front = list(lay)
    while front:
        nxt = []
        for n in front:
            for m in nb[n]:
                if m not in lay and guide[m] == guide[n]:
                    lay[m] = lay[n] + 1
                    nxt.append(m)
        front = nxt
    return {n: lay.get(n, 99) for n in names}


RING_SIDE = 0.3       # a seam joins two pieces side by side when it runs up at least this share of the piece's height
RING_GIRTH = 0.8      # ... and the pieces so joined go round at least this share of the body's girth


def _auto_ring(names, pl, pat, body, guide='torso', closures=()):
    """Pieces round the guide sewn side by side into a ring (each piece's left side sewn to one piece and its right
    side to another, round and back -- a front and a back sewn at both sides is a ring of two -- or open where a
    garment opens, as a jacket's fronts), the walk from the widest piece that has a side seam; [] if none. The
    caller takes it when the pieces go round most of the body. A seam joins two pieces 'side by side' when its
    stitches on a piece run up RING_SIDE of its height (a shoulder or yoke seam runs across and does not count);
    the side is the half of the piece its stitches are on (layouts of mirrored twins are turned over, so a walk
    takes the side it did not come in by). The pieces of a front closure (spec['closures']) overlap where they
    button and are not side by side: they are left out (a shirt's two plackets, laid side by side in the ring,
    crossed each other 968-995 times, 2026-10-08); they go on top of the fronts as any other piece. The jacket bodice the screen's Dress laid without it rode up over the shoulders and came off once
    the pieces were wrapped on one cylinder (2026-10-08); laid as a ring, p50 4.9 mm to the reference."""
    st = pat['stitch']
    shut = [set(c) for c in closures]
    shut_any = set().union(*shut) if shut else set()
    cand = [i for i, n in enumerate(names) if pl[n]['guide'] == guide and n not in shut_any]
    side = {i: {} for i in cand}                 # piece -> {'L' / 'R': partner}
    # the layout points as placed: a turn on the pattern after placing does not change which side is which
    Vs = {i: S.spun(pl[names[i]], pat[f"V{i}"]) for i in cand}
    for i in cand:
        V = Vs[i]
        Vb = V[:int(pat['nb'][i])]
        h_ = float(np.ptp(Vb[:, 1]))
        xm = 0.5 * (Vb[:, 0].min() + Vb[:, 0].max())
        for j in cand:
            if j == i or {names[i], names[j]} in shut:
                continue
            k = np.r_[st[(st[:, 0] == i) & (st[:, 2] == j), 1], st[(st[:, 2] == i) & (st[:, 0] == j), 3]]
            if not len(k):
                continue
            P = V[k]
            for sd, m in (('L', P[:, 0] < xm), ('R', P[:, 0] >= xm)):
                if m.sum() >= 2 and np.ptp(P[m, 1]) >= RING_SIDE * h_ and np.ptp(P[m, 0]) < np.ptp(P[m, 1]):
                    side[i].setdefault(sd, j)

    def walk(start, out):
        """The pieces met going out of start's side `out`, side by side, until an end or back at start."""
        seq, cur = [], start
        while True:
            nxt = side[cur].get(out)
            if nxt is None or nxt == start or nxt in seq:
                return seq, nxt == start
            came = next((sd for sd, j_ in side[nxt].items() if j_ == cur), None)
            if came is None:
                return seq, False
            seq.append(nxt)
            out, cur = ('R' if came == 'L' else 'L'), nxt
    for start in sorted((i for i in cand if side[i]), key=lambda i: -float(np.ptp(Vs[i][:int(pat['nb'][i]), 0]))):
        right, closed = walk(start, 'R')
        left = [] if closed else walk(start, 'L')[0]
        ring = left[::-1] + [start] + right
        if len(ring) < 2:
            continue
        wid = sum(float(np.ptp(Vs[i][:int(pat['nb'][i]), 0])) for i in ring)
        z = float(np.mean([pl[names[i]]['h'] for i in ring]))
        return [names[i] for i in ring], wid, z
    return [], 0.0, 0.0


def initial_shape(spec, pat, body_bvh, body, arm_faces=None, cs=None):
    """Per piece (mm, world): wrapped round its guide at its placement, pushed out until MARGIN clear.

    Measured on the pants (2026-09-28, against the experiment that dressed them cleanly): laying every piece at
    the guide's radius left 1505 crossing triangle pairs at the start (experiment 141) and the garment ended with
    ~800 vertices inside the body. Two rules from that experiment fix the start:
      - bands: a piece as long as the body's girth where it sits goes round once, stretched to close, and is
        sewn first (the waistband is 420 mm on a 143 mm guide: the guide's radius is the hips with the thighs)
      - layers: round one guide, inner pieces first; a piece that overlaps an earlier one (a pocket on a panel)
        starts LAYER mm outside it
    Since 2026-10-25 (DECISIONS cloth-sim-no-auto-placement-2026-10-25) none of the guesses below moves a piece from
    where it was placed: no stacking LAYER mm outside (an overlap is said, red), no lifting a band, no ring found by
    itself (only rings named). What stays: out of the body as a whole, a band as a ring, the leg's side, the twins.
    The shirt's neck (2026-09-29, Fable review; the experiment's placement dressed it cleanly) added three:
      - only a piece that is sewn round is a band -- shut by its own seam, or sewn along most of its length to
        other pieces (a collar stand on the neckline, a collar on the stand): the tie's neck loop (286 mm, sewn
        only to the tie) was stretched into a 118 mm ring; the experiment laid it as an open arc
      - inner first by the seams (or the placement's own 'layer'), not by area: by area the collar went innermost and the collar stand and the tie
        loop outside it (collar 99 < stand 110 < loop 118 mm), the reverse of the garment; they tangled shrinking
        through each other. Layer 0 = sewn to a piece on another guide (the stand to the bodice), then one more
        per seam away on the same guide (the collar on the stand); ties by the natural radius on the neck
      - a band that meets the body moves up its guide (5 mm steps, up to BAND_LIFT) before it is made wider:
        widened, the collar stand's lower edge over the shoulders took it to 111 mm (natural 36, the
        experiment 63) and the collar frilled; lifted, stand 36 mm up 30, collar 52 up 20 (the experiment lifted
        its collar 20 mm), and the shirt dressed with 2 vertices inside, 732 / 797 seams closed, 3.66 mm from the reference
        (p50). A clearance of 3 mm instead of 8 without lifting did not help (90 inside).
    A jacket (2026-09-29): its fronts and side panels reach round under the armpit, between the chest and the
    A-pose upper arm (the reference drapes them there); wrapped round the torso they meet the arm and were pushed out as a
    whole to 284 mm on a 143 mm guide. The solver sews the body and collar with the arms out (all of a run without
    sleeves), so for every piece not round an arm the arms do not count (arm_skip: a nearest face on an arm is clear). Taking the arm faces out of the
    body instead read the open shoulder tops from below as inside (side panels stuck at -133 mm).
    Swapping one group at a time for the experiment's start: the neck alone took 105 inside -> 12, the body
    (fronts, backs, trims) -> 45, the sleeves -> 116 (no change).
    With the experiment's start the add-on's own stages and solver dressed the shirt with 0 vertices inside the
    body and 739 / 797 seams closed (vs 85 and 667 with the old placement): the placement was the whole difference.
    """
    # no guides yet (a body picked, Detect Guides not run): every piece is laid flat (Place on a face), none reads them
    # (a tester's trousers 2026-11-22: KeyError 'guides' when placing)
    guides, pl = spec.get('guides') or {}, spec['placement']
    names = [str(n) for n in pat['names']]
    X, rings, rep = [None] * len(names), [], []
    short = {}           # band -> how far it starts widened past its length to clear the body (placement.show_start)
    over = {}            # piece -> the pieces placed before it on its guide that it starts through (placement.show_start)
    short_in = IN_BODY_LAST                       # band -> its vertices in the body at a Ring Size set by hand (show_start)
    short_in.clear()
    CLOSURE_LAST.clear()
    ENDS_LAST.clear()
    LAP_LAST.clear()
    from . import closure as CL
    cx_ = PLV.center_x(spec)                      # the body's center plane (the leg pieces keep to their side of it)

    def area(i):
        V = pat[f"V{i}"][:int(pat['nb'][i])]
        return abs(0.5 * float((V[:, 0] * np.roll(V[:, 1], -1) - np.roll(V[:, 0], -1) * V[:, 1]).sum()))
    idx = {n: i for i, n in enumerate(names)}
    seams = [sm for sm in spec.get('seams', []) if sm.get('enabled', True)
             and sm['a']['piece'] in idx and sm['b']['piece'] in idx]
    st = pat['stitch']
    layer = _layers(names, pl, seams)
    for n in names:
        if pl[n].get('layer') is not None:
            layer[n] = int(pl[n]['layer'])

    placed = {}                                   # guide -> [(span, r)]
    laid_X, wrapped_X = {}, {}                    # piece -> its start points; those with their Wrap changed
    arm_shift = {}                              # arm guide -> its pieces go round the whole arm's line (bool)

    spun_V = {}

    def laid(i):
        """Piece i's layout points as placed (its Tilt is laid by _wrap / _ring_wrap: it bends the piece out of the
        cylinder; a turn given on the pattern after placing is turned back, core/spec.spun)."""
        if i not in spun_V:
            spun_V[i] = S.spun(pl[names[i]], pat[f"V{i}"])
        return spun_V[i]

    def order(i):
        n = names[i]
        w = float(np.ptp(laid(i)[:int(pat['nb'][i]), 0]))
        # a piece the user moved outside (Move Outside) after the pieces it goes over
        return (int(pl[n].get('outside', 0)), layer[n], w if pl[n]['guide'] == 'neck' else -area(i))
    cs = cs or presets.DEFAULTS                 # the settings set (core/presets.py)
    # spec['ring_pieces'] (or the settings set's ring_pieces, for tests; was env AC9_SIM_RING) = pieces on one guide that are sewn side by
    # side into a closed ring (a jacket's fronts, side panels and backs): laid side by side round a common cylinder, in
    # their current angular order, gaps shared out, at the radius the ring needs (or the guide's + MARGIN), never
    # stacked on each other (REVIEW_fable_G4_r8 §3: a side panel judged 'over' the fronts and backs went outside them
    # and folded in half, 145 -> 55 mm; laid as a ring the jacket bodice ended within 15 mm of the reference in 3 of 3 runs,
    # foundation_2026-09-30/RESULT_G3 note 14). Only when named: found automatically (_auto_ring) it moved the pieces
    # away from where Place left them -- a pair of trouser fronts placed before their backs went to the sides whatever
    # angle they were released at (user 2026-10-25, DECISIONS cloth-sim-no-auto-placement-2026-10-25)
    ring = [n for n in (spec.get('ring_pieces') or cs['ring_pieces']) if n in pl and not S.is_flat(pl[n])]
    ring_r = None
    if ring:
        gname = pl[ring[0]]['guide']
        wid = {n: float(np.ptp(laid(idx[n])[:int(pat['nb'][idx[n]]), 0])) for n in ring}
        ring_r = max(guides[gname]['r'] + MARGIN, (sum(wid.values()) + RING_GAP * len(ring)) / (2 * np.pi))
        spare = 2 * np.pi * ring_r - sum(wid.values())
        gap = spare / len(ring)
        seq = sorted(ring, key=lambda n: pl[n]['theta'] % 360.0)
        t = np.radians(pl[seq[0]]['theta']) - 0.5 * wid[seq[0]] / ring_r
        new_t = {}
        for n in seq:
            new_t[n] = t + 0.5 * wid[n] / ring_r
            t += (wid[n] + gap) / ring_r
        # turn the whole ring so the pieces stay, on average, where they were placed (circular mean of the shifts)
        d_ = [np.radians(pl[n]['theta']) - new_t[n] for n in seq]
        rot = float(np.arctan2(np.mean(np.sin(d_)), np.mean(np.cos(d_))))
        for n in seq:
            pl[n] = dict(pl[n], theta=float(np.degrees(new_t[n] + rot)))
        rep.append(f"  ring {', '.join(seq)}: r {ring_r:.1f} mm, gaps {gap:.1f} mm")
    # the pieces round one arm or leg wider than it goes round: all of them start round it side by side once, at a
    # larger radius (core/body_axes.wrap_radii, what the Placement overlay draws; user 2026-10-15)
    wr = BA.wrap_radii(guides, {n: (pl[n]['guide'], *map(float, np.ptp(laid(idx[n])[:int(pat['nb'][idx[n]])], axis=0)))
                                for n in names}, roles.with_role(spec, roles.ARM_PANEL_ROLES))
    bands = roles.with_role(spec, roles.BAND_ROLES)
    for i in sorted(range(len(names)), key=order):
        name = names[i]
        p = pl[name]
        if S.is_flat(p):
            # laid flat (user 2026-11-10): where it was put, rigid, never pushed out (what is in the body or an
            # obstacle is said, a person moves it); no band, ring or layer
            X[i] = BA.lay_flat(p['flat'], laid(i), p['anchor'])
            k_in = int((_clearance(body_bvh, X[i]) < 0).sum())
            rep.append(f"  {name:<18} flat   laid flat" + (f", WARNING {k_in} vertices inside the body or an obstacle"
                                                            if k_in else ""))
            continue
        g = guides[p['guide']]
        V = laid(i)
        Vb = V[:int(pat['nb'][i])]
        width = float(np.ptp(Vb[:, 0]))
        skip = arm_skip(p, arm_faces)
        z_world = float(np.asarray(g['o'], float)[2] + p['h'])
        girth = _girth(body, p['guide'], z_world)
        tl = float(p.get('tilt', 0.0))
        ends = p.get('ends')
        if ends in CL.ENDS:
            # Ends set on the piece (user 2026-11-22): open, closed (its ends meet), or closed with its left / right end
            # (along the pattern's width, the way it goes round) on top, over by the overlap -- from the seam or the
            # button joining its two ends, else the number given, else 0
            cpl = CL.lap_plan(spec, pat, i, name, V, p) if ends in ('left', 'right') else None
            if cpl is not None:
                top = CL.top_of(cpl, ends)
                CLOSURE_LAST[name] = (top, 'piece', (cpl.get('seam') or {}).get('id'))
                LAP_LAST[name] = round(float(cpl['overlap']), 2)
                width = cpl['span'] - RING_GAP
                cpl['d'] = CL.offsets(V, cpl, top, float(pat['h']) if 'h' in pat else 6.0)
            band = ends != 'open'
        else:
            # a file before Ends: read as it was laid then (a band role on the torso or neck, a Ring Size, a self seam
            # with an end on top from its Over, the garment's Front Over or a buttonhole)
            cpl = CL.plan(spec, pat, i, name)
            if cpl is not None:
                top, by = CL.top_end(spec, pat, names, i, cpl,
                                     _ring_wrap(g, V, p['anchor'], p['theta'], p['h'], width, tl)[0], cx_)
                CLOSURE_LAST[name] = (top, by, cpl['seam']['id'])
                if top is None:
                    cpl = None
                else:
                    width = cpl['span'] - RING_GAP
                    cpl['d'] = CL.offsets(V, cpl, top, float(pat['h']) if 'h' in pat else 6.0)
            band = (girth is not None and name in bands) or cpl is not None or bool(p.get('ring'))
        if not band:
            RING_USED.pop(name, None)
            ENDS_LAST[name] = 'open'
        elif cpl is None:
            ENDS_LAST[name] = 'closed'
        else:
            ENDS_LAST[name] = 'left' if CLOSURE_LAST[name][0] == min('ab', key=lambda k: cpl['x'][k]) else 'right'
        r = (width + RING_GAP) / (2 * np.pi) if band else max(g['r'], wr.get(name, g['r']))
        # Wrap / Wrap, Bottom (user 2026-11-30): an open piece bent less than round its guide's cylinder, the
        # bottom maybe less than the top (a cone). None: as before
        wrp = None if band or BA.is_wrapped_plain(p) else BA.wrap_of(p)
        rows = BA.rows_of(Vb - np.asarray(p['anchor'], float)) if wrp else None
        sp = (_span(Vb, p['anchor'], p['theta'], p['h'], r, tl) if not band
              else (-1e3, 1e3, *_span(Vb, p['anchor'], 0, p['h'], r, tl)[2:]))
        # a piece that overlaps one placed before it starts where it was placed, through it, and is said (red on
        # its placed object, below): it is no longer stacked LAYER mm outside (a jacket's side panel stacked over its fronts
        # and backs folded in half, 145 -> 55 mm, REVIEW_fable_G4_r8; a guess the user did not make, user
        # 2026-10-25, DECISIONS cloth-sim-no-auto-placement-2026-10-25). Move by Hand moves it off
        if name in ring:
            r = ring_r
        # Move Outside (user 2026-10-25): LAYER mm outside the pieces it overlaps on its guide, once per press; only
        # when asked (the user picks which piece goes on top: a pocket, the skirt's back at the sides)
        k_out = int(p.get('outside', 0))
        if k_out and not band:
            below = [r2 for (s2, r2, n2) in placed.get(p['guide'], []) if _overlap(sp, s2)]
            if below:
                r = max(r, max(below) + LAYER * k_out)
        # every piece that is not a band goes on one cylinder round its guide, pushed out as a whole until clear:
        # bent, never stretched (user rule 2026-10-08). Pieces round a vertical guide were wrapped with the radius
        # following the body per height (rows isometric, 2026-09-28, so the pieces round a leg met at the side
        # seams); rows at different radii shear apart at a piece's ends, and its vertical edges started stretched
        # up to 8.0 x (shirt back; jacket fronts 7.1, pants 3.3, skirt 1.4). On one cylinder they start at 1.00.
        # The largest body radius over the piece's height as the cylinder took a jacket's fronts out to the hips
        # (r 170 instead of 143 mm, 25-50 mm off the shoulders) and it fell off in the sleeved stages
        need = MARGIN
        lifted = 0.0
        if band and BAND_LIFT > 0:          # 0: a band stays at the height placed (user 2026-10-25)
            ez_ = np.asarray(g['R'], float)[2]
            for dh in np.arange(0.0, BAND_LIFT + 0.1, 5.0):
                Xs, r0 = _ring_wrap(g, V, p['anchor'], p['theta'], p['h'] + dh, width, tl)
                o_ = np.asarray(g['o'], float)
                rel = Xs - o_
                ax = (rel @ ez_)[:, None] * ez_
                Xs = o_ + ax + (rel - ax) * (r / r0)
                if _clearance(body_bvh, Xs, skip).min() >= need:
                    lifted = float(dh)
                    break
            p = dict(p, h=p['h'] + lifted)
        # a piece round an arm goes round the upper arm's axis (the guide) or, if the guide has it, the whole arm's
        # line (shoulder to hand): the one that clears the body at the smaller radius, chosen once per arm on its
        # largest piece and kept for the others. Round the upper arm's axis a long sleeve's forearm end lay 74 mm off
        # it, so the sleeve was made thicker (r 90.8 on a 58.3 mm guide) and its under-arm panel's inner side went
        # into the bodice (171 crossing pairs at the start, Fable r2 2026-10-09). Still one cylinder each
        gw, th_w, h_w = g, p['theta'], p['h']
        if p['guide'].startswith('arm') and g.get('full'):
            gf = dict(g, o=g['full']['o'], R=g['full']['R'])
            Rg, Rf = np.asarray(g['R'], float), np.asarray(gf['R'], float)
            Pw = (np.asarray(g['o'], float) + g['r'] * (np.cos(np.radians(p['theta'])) * Rg[0]
                                                         + np.sin(np.radians(p['theta'])) * Rg[1]) + p['h'] * Rg[2])
            rel_f = (Pw - np.asarray(gf['o'], float)) @ Rf.T
            th_f, h_f = float(np.degrees(np.arctan2(rel_f[1], rel_f[0]))), float(rel_f[2])
            if p['guide'] not in arm_shift:
                need_r = []
                for gx, thx, hx in ((g, p['theta'], p['h']), (gf, th_f, h_f)):
                    rx = r
                    for _ in range(60):
                        Xs = _own_side(_wrap(gx, V, p['anchor'], thx, hx, rx, tl, wrp, rows), p['guide'], cx_)
                        cx = _clearance(body_bvh, Xs, skip).min()
                        if cx >= MARGIN:
                            break
                        rx += max(3.0, MARGIN - cx)
                    need_r.append(rx)
                arm_shift[p['guide']] = need_r[1] < need_r[0]
                rep.append(f"  {p['guide']}: radius to clear the body round the upper arm's axis {need_r[0]:.1f} mm, "
                           f"round the whole arm's line {need_r[1]:.1f} mm -> {'whole arm' if arm_shift[p['guide']] else 'upper arm'}")
            if arm_shift[p['guide']]:
                gw, th_w, h_w = gf, th_f, h_f

        # Ring Size (user 2026-11-02, DECISIONS cloth-sim-ring-size-2026-11-02): a band's ring as a share of its own
        # length's, set by hand -- laid at it, not pushed out, what is in the body red. Auto (none set): pushed out
        # until clear where it is seen, after the hand move (its pose): judged before it, a collar placed high and
        # moved down 35 mm was widened x1.66 where x1.2 cleared the body
        # Nothing is pushed out of the body any more (user 2026-11-22, DECISIONS cloth-sim-place-no-push-out-2026-11-22):
        # Auto is x1.00, a band's own length round once; what is in the body is said and red, a person moves it
        ring_k = float(p['ring']) if band and p.get('ring') else None
        pose = p.get('pose')
        if band:
            r = (width + RING_GAP) / (2 * np.pi) * (ring_k or 1.0)

        def at(r_):
            Xs = _at(r_)
            return Xs, _clearance(body_bvh, Xs if pose is None else _posed(Xs, pose), skip)

        def _band_at(r_, Vm):
            if tl:
                # tilted: about the ring at r_ (scaling the tilted band out to r_ scaled the tilt with it, a collar
                # tilted 90 reached 311 mm from the neck's axis instead of 231, 2026-11-01)
                return _ring_wrap(gw, Vm, p['anchor'], th_w, h_w, width, tl, radius=r_)[0]
            Xs, r0 = _ring_wrap(gw, Vm, p['anchor'], th_w, h_w, width, tl)
            o, ez = np.asarray(gw['o'], float), np.asarray(gw['R'], float)[2]
            rel = Xs - o
            ax = (rel @ ez)[:, None] * ez
            return o + ax + (rel - ax) * (r_ / r0)

        def _at(r_):
            if band and cpl is not None:
                wrap = lambda Vm: _band_at(r_, Vm)
                Xs = CL.lay(wrap, V, cpl['d'], np.asarray(gw['o'], float), np.asarray(gw['R'], float)[2])
            elif band:
                Xs = _band_at(r_, V)
            else:
                Xs = _own_side(_wrap(gw, V, p['anchor'], th_w, h_w, r_, tl, wrp, rows), p['guide'], cx_)
            return Xs
        # laid where it was placed, never pushed out (user 2026-11-22). Before, a piece that met the body went out as
        # a whole to the smallest radius 8 mm clear of it (the shirt of 2026-09-29 dressed better so); one spot in
        # the body (a coat's back side panel under the armpit, 32 mm deep) took the whole piece 54 mm off its guide
        Xi, cl = at(r)
        if cl.min() < 0:
            # said, and red on its placed object (placement.show_start)
            short_in[name] = np.nonzero(cl < 0)[0].tolist()
            rep.append(f"{IN_BODY}{name}: {len(short_in[name])} vertices start in the body")
        if band:
            rings.append(name)
            RING_USED[name] = (round(ring_k or 1.0, 3), ring_k is None)
        sp = _span(Vb, p['anchor'], p['theta'], p['h'], r, tl) if not band else (-1e3, 1e3, *sp[2:])
        # on one surface with a piece placed before it (within LAYER of its radius): they start through each other.
        # At radii further apart one lies inside the other and nothing crosses (a waistband in the trousers' tops)
        # a piece with its Wrap changed (or one placed before it) is not on the guide's cylinder: judged on the
        # points laid (_layers_met), not on the angles and one radius
        same = [(s2, r2, n2) for (s2, r2, n2) in placed.get(p['guide'], [])
                if not (wrp or n2 in wrapped_X)]
        under = [n2 for (s2, r2, n2) in same if _overlap(sp, s2) and abs(r - r2) < LAYER]
        # well inside a piece placed before it (pushed out less): hidden under it from the start. A pants' side
        # pocket at r 77.5 under its fronts pushed out to 108.8 by the hips crossed them 73 times when sewn on
        # (2026-10-25). Said, not moved: a lining is meant to be inside. Bands round the whole guide are left out
        inside = [n2 for (s2, r2, n2) in same
                  if not band and n2 not in rings and _overlap(sp, s2) and r2 - r >= LAYER]
        for (s2, r2, n2) in placed.get(p['guide'], []):
            if (wrp or n2 in wrapped_X) and not (band and n2 in rings):
                X2 = wrapped_X.get(n2, (None,))[0] if n2 in wrapped_X else laid_X.get(n2)
                if X2 is None:
                    continue
                k = _layers_met(g, Xi, X2)
                if k == 'through':
                    under.append(n2)
                elif k == 'inside' and not band and n2 not in rings:
                    inside.append(n2)
        if under or inside:
            over[name] = {'through': under, 'inside': inside}
        placed.setdefault(p['guide'], []).append((sp, r, name))
        laid_X[name] = Xi
        if wrp:
            wrapped_X[name] = (Xi,)
            Rt_, Rb_, _s, clamped = BA.wrap_radii_at(r, wrp[0], wrp[1], rows)
            rep.append(f"  {name:<18} wrap {wrp[0] * 100:.0f} %, bottom "
                       f"{(wrp[0] if wrp[1] is None else wrp[1]) * 100:.0f} %"
                       + (" (bottom ignored while tilted)" if tl and wrp[1] is not None else "")
                       + (f" (bottom held at {r / Rb_ * 100:.0f} %: a cone opens no wider)"
                          if clamped and Rb_ > Rt_ else "")
                       + (f" (top held at {r / Rt_ * 100:.0f} %: a cone opens no wider)"
                          if clamped and Rt_ > Rb_ else ""))
        rep.append(f"  {name:<18} {p['guide']:<6} {'band' if band else 'wrap':<4} r {r:6.1f} mm, clearance min "
                   f"{cl.min():6.1f} mm, over {len(under)}, layer {layer[name]}" + (f", lifted {lifted:.0f} mm" if lifted else "")
                   + (f", girth {girth:.0f} width {width:.0f}" if band and girth is not None else "")
                   + (", round the whole arm's line" if gw is not g else ""))
        X[i] = Xi
    return X, rings, rep, short, over


def face_out(X, T, roll, axis_xy, fall=()):
    """The pattern's face beside a fold line (the winding normal of the triangles touching it, not on the side that
    turns) looks away from axis_xy. A fold's sign is seen from the pattern's face, as the solver reads it (user
    2026-10-25, DECISIONS cloth-sim-fold-face-mountain-valley-2026-10-25): a mountain (+) turns in towards the axis
    only while the face looks out -- a piece turned over in 3D folds the other way round the body, with its cloth."""
    T = np.asarray(T, np.int64).reshape(-1, 3)
    X = np.asarray(X, float)
    on = np.zeros(len(X), bool)
    on[np.asarray(roll, np.int64)] = True
    off = np.zeros(len(X), bool)
    off[np.asarray(fall, np.int64)] = True
    sel = T[on[T].any(1) & ~off[T].any(1)]
    if not len(sel):
        return True
    P = X[sel]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]).sum(0)
    c = P.reshape(-1, 3).mean(0)
    ax = np.asarray(axis_xy, float)
    return float(n[0] * (c[0] - ax[0]) + n[1] * (c[1] - ax[1])) >= 0.0


def prefold(X, flat, roll, seam, axis_xy, gap=4.0, fall=None, inward=False, angle_deg=180.0):
    """Turn a wrapped piece over along a fold line before simulating (FINDINGS 4j-5, the approved jacket's collar):
    on the cylinder round axis_xy, developed flat, the side of the roll line away from `seam` is mirrored across the
    line and carried out round a bend of radius gap/2. Left to the solver the collar turned over the wrong way
    (inwards and up) or, folded alone in zero gravity, drifted 50 mm. X (n, 3) mm world, flat (n, 2) layout,
    roll / seam: vertex indices of the fold line and of the seam that stays; fall: the vertices that turn over, when
    the fold is along a seam (the whole collar turns over its seam to the stand); inward: the turned side goes in
    towards the axis (a back vent folded under) instead of out. Returns the new X."""
    X = np.asarray(X, float).copy()
    ax = np.asarray(axis_xy, float)
    r2 = flat[roll]
    pc = np.linalg.svd(r2 - r2.mean(0), full_matrices=False)[2][0]
    order = np.argsort((r2 - r2.mean(0)) @ pc)
    roll, r2 = roll[order], r2[order]
    tang = np.gradient(r2, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    nrm = np.c_[-tang[:, 1], tang[:, 0]]

    def side(u):
        k = np.argmin(np.linalg.norm(r2 - flat[u], axis=1))
        return float((flat[u] - r2[k]) @ nrm[k])
    rs = set(roll.tolist())
    if fall is None:
        seam_side = np.sign(np.mean([side(u) for u in seam]))
        fall = np.array([u for u in range(len(X)) if u not in rs and np.sign(side(u)) != seam_side])
    else:
        fall = np.array([u for u in fall if u not in rs])
    th = lambda P: np.arctan2(P[:, 1] - ax[1], P[:, 0] - ax[0])
    Pr = X[roll]
    t0 = np.arctan2(np.sin(th(Pr)).mean(), np.cos(th(Pr)).mean())
    Rref = np.hypot(Pr[:, 0] - ax[0], Pr[:, 1] - ax[1]).mean()
    dev = lambda P: np.c_[Rref * ((th(P) - t0 + np.pi) % (2 * np.pi) - np.pi), P[:, 2]]
    Ld = dev(Pr)
    sa, sb = Ld[:-1], Ld[1:]
    P = X[fall]
    Q = dev(P)
    rad = np.hypot(P[:, 0] - ax[0], P[:, 1] - ax[1])
    rho = gap / 2.0
    Qn, nd = np.empty_like(Q), np.empty(len(Q))
    for k, q in enumerate(Q):
        ab = sb - sa
        tt = ((q - sa) * ab).sum(1) / (ab * ab).sum(1)
        tt[1:] = np.maximum(tt[1:], 0)
        tt[:-1] = np.minimum(tt[:-1], 1)
        foot = sa + tt[:, None] * ab
        j = np.argmin(np.linalg.norm(q - foot, axis=1))
        tau = ab[j] / np.linalg.norm(ab[j])
        nu = np.array([-tau[1], tau[0]])
        n = (q - foot[j]) @ nu
        if n < 0:
            nu, n = -nu, -n
        # angle_deg: how far it turns over (180 = folded flat back; 90 = standing out at a right angle, user
        # 2026-10-03: folded flat, the collar's free end started next to its own seam and was caught under the bodice)
        th_ = np.radians(angle_deg)
        phi = min(n / rho, th_)
        rest_ = max(n - th_ * rho, 0.0)
        Qn[k] = foot[j] + nu * (rho * np.sin(phi) + rest_ * np.cos(th_))
        nd[k] = rho * (1 - np.cos(phi)) + rest_ * np.sin(th_)
    tn = t0 + Qn[:, 0] / Rref
    rn = rad - nd if inward else rad + nd
    X[fall, 0] = ax[0] + rn * np.cos(tn)
    X[fall, 1] = ax[1] + rn * np.sin(tn)
    X[fall, 2] = Qn[:, 1]
    return X, len(fall)


def fold_flap(pat, i, fid, T=None):
    """(roll, fall) local vertex indices of piece i's internal line fid: fall = the side that turns over, the one with
    fewer vertices sewn to other pieces, then the smaller. With the piece's triangles T: the part of the piece cut off
    by the line (the line and its ends carried on to the outline are the wall, a flood over the triangles) -- a back
    vent's hem row lies 7 mm below the line's end and is sewn to the hem of the rest (the fold's foot is stitched);
    without T, or if the flood leaks past half the piece: the vertices along the line's own length (+-3 mm) only (the
    rest of that side above a vent's 38 mm line is the center-back strip, 68 of its 92 vertices, 22 sewn)."""
    st_ = pat['stitch']
    fl_ = pat[f"V{i}"]
    roll = np.nonzero(pat[f"Lf{i}"] == fid)[0]
    if len(roll) < 3:
        return roll, np.zeros(0, np.int64)
    sewn = np.unique(np.r_[st_[(st_[:, 0] == i) & (st_[:, 2] != i), 1], st_[(st_[:, 2] == i) & (st_[:, 0] != i), 3]])
    r2 = fl_[roll]
    pc2 = np.linalg.svd(r2 - r2.mean(0), full_matrices=False)[2][0]
    sd = (fl_ - r2.mean(0)) @ np.array([-pc2[1], pc2[0]])
    tt_, tr_ = (fl_ - r2.mean(0)) @ pc2, (r2 - r2.mean(0)) @ pc2
    ext_ = (tt_ > tr_.min() - 3.0) & (tt_ < tr_.max() + 3.0)
    sides = [np.nonzero((sd > 1e-6) & ext_)[0], np.nonzero((sd < -1e-6) & ext_)[0]]
    if T is not None and len(T):
        h_ = float(pat['h']) if 'h' in pat else 6.0
        # the wall: the line's vertices, vertices on its extension, and every edge that crosses the extension (a
        # vent's line stops 7 mm short of the hem; the flood went round its end through the triangles in between)
        lo_, hi_ = tr_.min() - 1.5 * h_, tr_.max() + 1.5 * h_
        wall = set(roll.tolist()) | set(np.nonzero((np.abs(sd) < 0.05) & (tt_ > lo_) & (tt_ < hi_))[0].tolist())
        nbr = [set() for _ in range(len(fl_))]
        for a, b, c in np.asarray(T).tolist():
            for x_, y_ in ((a, b), (b, c), (c, a)):
                if x_ not in wall and y_ not in wall and sd[x_] * sd[y_] < 0:
                    tc_ = tt_[x_] + (tt_[y_] - tt_[x_]) * sd[x_] / (sd[x_] - sd[y_])
                    if lo_ < tc_ < hi_:
                        continue
                nbr[x_].add(y_); nbr[y_].add(x_)
        flood = []
        for sgn in (1.0, -1.0):
            seed = [u for r in roll for u in nbr[r] if u not in wall and sd[u] * sgn > 0 and ext_[u]]
            seen, todo = set(seed), list(seed)
            while todo:
                u = todo.pop()
                for w in nbr[u]:
                    if w not in wall and w not in seen:
                        seen.add(w); todo.append(w)
            flood.append(np.array(sorted(seen), np.int64))
        if min(len(f) for f in flood) and min(len(f) for f in flood) < 0.5 * len(fl_):
            sides = flood
    a_side, b_side = sides
    ka, kb = np.isin(a_side, sewn).sum(), np.isin(b_side, sewn).sum()
    fall = a_side if (ka, len(a_side)) < (kb, len(b_side)) else b_side
    return roll, np.setdiff1d(fall, roll)


def _fold_fid(pat, piece, line):
    for fid, m in enumerate(pat['fold_meta']):
        if str(m).split('|')[:2] == [piece, line]:
            return fid
    return None


# the side taken out lies at least this far off the side kept (its fabric's thickness if more): at 0.5 mm the two
# layers crossed 117 times on a shirt's placket after 150 frames, at 1 mm 30 (experiments/fold_one_layer_2026-10-24)
ONE_LAYER_GAP_MM = 1.0


def one_layer_for_stage(cfg):
    """cfg one_layer kept only for the pieces this stage solves: none under weld (the solver stops on the two together),
    none for a piece not active, frozen or a ghost (its side taken out would be meshed alone). Says why in
    cfg 'one_layer_skipped'."""
    rows = cfg.get('one_layer')
    if not rows:
        return
    out = set(cfg.get('frozen_pieces') or []) | set(cfg.get('ghost_pieces') or [])
    act = cfg.get('active_pieces')
    keep, why = [], []
    for r in rows:
        if cfg.get('weld'):
            why.append(f"{r['piece']} {r['line']}: weld")
        elif (act and r['piece'] not in act) or r['piece'] in out:
            why.append(f"{r['piece']} {r['line']}: not solved in this stage")
        else:
            keep.append(r)
    if keep:
        cfg['one_layer'] = keep
    else:
        cfg.pop('one_layer', None)
    if why:
        cfg['one_layer_skipped'] = why


def one_layer_rows(spec, names, pat, tris, offs, notes):
    """cfg one_layer for the folds set to one layer (spec fold "layers": "A" / "B" = the side kept; user 2026-10-24,
    DECISIONS cloth-sim-fold-one-layer-2026-10-24): [{"piece", "line", "keep", "verts": the side taken out, "roll":
    the line, full-garment ids, "deg": the signed fold angle, "gap_mm"}]. The solver folds the side taken out off the
    flat pattern by the angle, binds it to the side kept and only simulates that one (solver/newton_vbd.py). Never
    refused (user 2026-10-24: a patch laid on without a fold comes later): what looks wrong is said in notes."""
    from . import place_fold as PF
    rows, taken = [], set()
    for f in spec.get('folds', []):
        keep = f.get('layers')
        if keep not in ('A', 'B') or not f.get('line') or f.get('piece') not in names:
            continue
        pn, ln = f['piece'], str(f['line'])
        i, fid = names.index(pn), _fold_fid(pat, pn, ln)
        il = next((l for l in S.piece_index(spec).get(pn, {}).get('internals', []) if str(l.get('id')) == ln), None)
        from .core import fold_hand as FH
        ab = PF.split_ab(pat, i, fid, tris[i], np.asarray((il or {}).get('pts', ()), float), FH.hand(il)) \
            if fid is not None else None
        if ab is None:
            notes.append(tx("one layer: {0} {1} does not divide the piece, both layers simulated", pn, ln))
            continue
        roll, sides, a, _ = ab
        ia = 0 if a is None else a
        kept, drop = (sides[ia], sides[1 - ia]) if keep == 'A' else (sides[1 - ia], sides[ia])
        if taken & set(drop.tolist()) or taken & set(kept.tolist()):
            notes.append(tx("one layer: {0} {1} overlaps another line set to one layer, both layers simulated",
                            pn, ln))
            continue
        taken |= set(drop.tolist())
        V = np.asarray(pat[f"V{i}"], float)
        r2 = V[roll]
        c = r2.mean(0)
        u = np.linalg.svd(r2 - c, full_matrices=False)[2][0]
        w = np.array([-u[1], u[0]])
        s = (V - c) @ w
        if np.median(s[drop]) < 0:
            s = -s
        deg = float(f.get('deg', 0.0))
        th = FA.thickness(FA.piece_fabric(spec, pn))
        gap = max(float(th or 0.0), ONE_LAYER_GAP_MM)
        wd, wk = float(s[drop].max()), float(-s[kept].min()) if len(kept) else 0.0
        if wd > wk + 1.0:
            notes.append(tx("one layer: {0} {1}: the side taken out is {2:.1f} mm wider than the side kept",
                            pn, ln, wd - wk))
        st = np.asarray(pat['stitch'])
        own = ((st[:, 0] == i) & np.isin(st[:, 1], drop) & (st[:, 2] != i)) | \
              ((st[:, 2] == i) & np.isin(st[:, 3], drop) & (st[:, 0] != i))
        if own.any():
            notes.append(tx("one layer: {0} {1}: {2} stitch(es) of the side taken out move to the side kept",
                            pn, ln, int(own.sum())))
        # sewn shut to the side kept (a placket's edges): at an angle short of 180 they show open by this much
        same = (st[:, 0] == i) & (st[:, 2] == i)
        pr = [(a_, b_) for a_, b_ in st[same][:, [1, 3]] if (a_ in drop) != (b_ in drop)]
        if pr and abs(deg) < 179.0:
            th_ = np.radians(abs(deg))
            op = 0.0
            for a_, b_ in pr:
                dv, kv = (a_, b_) if a_ in drop else (b_, a_)
                t_ = (V[dv] - c) @ u
                P = np.array([t_, s[dv] * np.cos(th_), s[dv] * np.sin(th_)])
                Q = np.array([(V[kv] - c) @ u, s[kv], 0.0])
                op = max(op, float(np.linalg.norm(P - Q)))
            notes.append(tx("one layer: {0} {1}: the seams closing the fold show {2:.0f} mm open at {3:g} degrees",
                            pn, ln, op, abs(deg)))
        inner = [g.get('line') for g in spec.get('folds', []) if g.get('piece') == pn and g.get('line')
                 and str(g['line']) != ln and _fold_fid(pat, pn, str(g['line'])) is not None
                 and np.isin(np.nonzero(np.asarray(pat[f"Lf{i}"]) == _fold_fid(pat, pn, str(g['line'])))[0],
                             drop).any()]
        if inner:
            notes.append(tx("one layer: {0} {1}: the side taken out holds the fold of {2}, which follows it",
                            pn, ln, ', '.join(map(str, inner))))
        rows.append({'piece': pn, 'line': ln, 'keep': keep, 'verts': (offs[i] + drop).tolist(),
                     'roll': (offs[i] + roll).tolist(), 'deg': deg, 'gap_mm': gap})
    return rows


def attach_rows(spec, names, pat, offs, E_st, body_ob, co, tri, rep):
    """[(entry, (verts, line length mm, tape points world mm lifted off the body, closed))] of spec['attach'] (core/
    attach.py); what is skipped and why goes to rep."""
    ents = AT.entries(spec)
    if not ents or body_ob is None:
        return []
    geo = {}
    try:
        geo = json.loads(body_ob.get('ac9_measure_geo', '{}'))
    except (ValueError, TypeError):
        pass
    M = np.array(body_ob.matrix_world)
    bvh = body_bvh(co, tri)
    out = []
    for a in ents:
        tp = AT.tape_points(geo, a['tape'])
        if tp is None:
            rep.append(f"  attach {a.get('id', '?')}: no tape '{a['tape']}' on the body (Measure Body / Tape) -- skipped")
            continue
        lv = AT.line_vertices(spec, a, names, pat, offs, E_st, pat['stitch_seam'] if 'stitch_seam' in pat else None)
        if lv is None:
            rep.append(f"  attach {a.get('id', '?')}: its line is not in this garment -- skipped")
            continue
        P = (np.c_[tp[0] * 0.001, np.ones(len(tp[0]))] @ M.T)[:, :3]             # world m
        P = AT.resample(P * 1000.0, tp[1]) * 0.001
        for i, p in enumerate(P):
            loc, nrm, _i, dist = bvh.find_nearest(Vector(p.tolist()))
            if loc is not None and dist < AT.LIFT_MM * 0.001:
                P[i] = np.array(loc) + np.array(nrm) * (AT.LIFT_MM * 0.001)
        out.append((a, (lv[0], lv[1], P * 1000.0, tp[1])))
        rep.append(f"  attach {a.get('id', '?')}: {len(lv[0])} vertices to '{a['tape']}' ({a.get('until', 'end')})")
    return out


def body_bvh(co_mm, tri):
    return BVHTree.FromPolygons((co_mm * 0.001).tolist(), tri.tolist(), all_triangles=True)


def _same_arrays(a, b):
    return b is not None and len(a) == len(b) and all(x.shape == y.shape and np.array_equal(x, y) for x, y in zip(a, b))


def _skip_key(skip):
    """A skip mask by content, the last one remembered (one array per prepare, the same on every press)."""
    last = _BODY_KEEP['skip']
    if last is None or last[0].shape != skip.shape or not np.array_equal(last[0], skip):
        _BODY_KEEP['skip'] = (np.array(skip, copy=True), len(_BODY_KEEP['skips']))
        _BODY_KEEP['skips'].append(None)
    return _BODY_KEEP['skip'][1]


# What prepare makes of the body while the body (with the obstacles) stays the same (prepare_cache t4): the Body (its
# section loops), the BVH and the clearances asked of it. Compared by content each time, copies kept.
_BODY_KEEP = {'body_in': None, 'body': None, 'bvh_in': None, 'bvh': None, 'clear': {}, 'skip': None, 'skips': [],
              'skip_key': _skip_key}


def _body_kept(co, tri):
    """BA.Body(co, tri), the same one while co and tri are the same."""
    if not _same_arrays((co, tri), _BODY_KEEP['body_in']):
        _BODY_KEEP['body_in'] = (np.array(co, copy=True), np.array(tri, copy=True))
        _BODY_KEEP['body'] = BA.Body(co, tri)
    return _BODY_KEEP['body']


def _bvh_kept(co, tri):
    """body_bvh(co, tri), the same one (and its clearances) while co and tri are the same."""
    if not _same_arrays((co, tri), _BODY_KEEP['bvh_in']):
        _BODY_KEEP['bvh_in'] = (np.array(co, copy=True), np.array(tri, copy=True))
        _BODY_KEEP['bvh'] = body_bvh(co, tri)
        _BODY_KEEP['clear'] = {}
        _BODY_KEEP['skip'], _BODY_KEEP['skips'] = None, []
    return _BODY_KEEP['bvh']


def _xinit_from(ref, pat, X):
    """DIAGNOSIS ONLY: take the initial shape from another run's pattern + mesh + placement (same pieces): each vertex
    is placed by barycentric interpolation in the reference triangle that contains it in the flat layout (the two
    layouts differ by a shift per piece)."""
    R = np.load(ref['pattern'], allow_pickle=True)
    M = np.load(ref['mesh'], allow_pickle=True)
    L = np.load(ref['place'], allow_pickle=True)
    rn = [str(x) for x in R['names']]
    out = []
    for i, n in enumerate(pat['names']):
        j = rn.index(str(n))
        V, Vr, T = pat[f"V{i}"], R[f"V{j}"], M[f"T{j}"]
        Bo, Br = V[:int(pat['nb'][i])], Vr[:int(R['nb'][j])]
        Q = V - 0.5 * (Bo.min(0) + Bo.max(0)) + 0.5 * (Br.min(0) + Br.max(0))
        A, B, C = Vr[T[:, 0]], Vr[T[:, 1]], Vr[T[:, 2]]
        Xr = L[f"Xinit{j}"]
        res = np.zeros((len(Q), 3))
        for k, q in enumerate(Q):
            v0, v1, v2 = B - A, C - A, q - A
            d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1)
            d20 = (v2 * v0).sum(1); d21 = (v2 * v1).sum(1)
            den = d00 * d11 - d01 * d01
            v = (d11 * d20 - d01 * d21) / den
            w = (d00 * d21 - d01 * d20) / den
            u = 1 - v - w
            bad = np.minimum(np.minimum(u, v), w)
            t = int(np.argmax(bad))                        # inside, or the least outside
            uu, vv, ww = np.clip([u[t], v[t], w[t]], 0, 1)
            ssum = uu + vv + ww
            res[k] = (uu * Xr[T[t, 0]] + vv * Xr[T[t, 1]] + ww * Xr[T[t, 2]]) / ssum
        out.append(res)
    return out


def _bary_map(Q, Vr, T, Xr, k=16, extend=False):
    """Positions for flat points Q from a reference piece (flat Vr, triangles T, positions Xr): barycentric in the
    containing (or nearest) reference triangle. The candidates are the k triangles with the nearest centers (a
    KD tree), so a fine mesh carried from a coarse one is fast: 2 mm from 6 mm on a pair of pants took 9.7 s when
    every point was tried against every triangle (2026-10-08). extend: a point outside the reference is laid on the
    nearest triangle's plane carried on (its weights not clamped), as the carry over a pattern edit does
    (core/transfer.bind; DECISIONS cloth-sim-pattern-edit-carry-2026-10-03). Clamped, the cloth added outside a
    placed object moved by hand was pressed onto its edge: zero-area triangles, which the solver drops and then
    stops on (stage 1 failed). Points inside are the same either way."""
    Q = np.asarray(Q, np.float64)
    A, B, C = Vr[T[:, 0]], Vr[T[:, 1]], Vr[T[:, 2]]
    cen = (A + B + C) / 3.0
    k = min(k, len(T))
    tree = KDTree(len(T))
    for t, c in enumerate(cen):
        tree.insert((float(c[0]), float(c[1]), 0.0), t)
    tree.balance()
    cand = np.array([[i for _co, i, _d in tree.find_n((float(q[0]), float(q[1]), 0.0), k)] for q in Q], np.int64)
    a, v0, v1 = A[cand], B[cand] - A[cand], C[cand] - A[cand]
    v2 = Q[:, None, :] - a
    d00 = (v0 * v0).sum(-1); d01 = (v0 * v1).sum(-1); d11 = (v1 * v1).sum(-1)
    d20 = (v2 * v0).sum(-1); d21 = (v2 * v1).sum(-1)
    den = d00 * d11 - d01 * d01
    with np.errstate(divide='ignore', invalid='ignore'):
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
    u = 1 - v - w
    worst = np.nan_to_num(np.minimum(np.minimum(u, v), w), nan=-np.inf)
    j = np.argmax(worst, 1)                        # inside, or the least outside
    r = np.arange(len(Q))
    W = np.clip(np.stack([u[r, j], v[r, j], w[r, j]], 1), 0, 1)
    W /= W.sum(1, keepdims=True)
    if extend:
        out_ = worst[r, j] < -1e-9
        W[out_] = np.stack([u[r, j], v[r, j], w[r, j]], 1)[out_]
    t = cand[r, j]
    return W[:, 0:1] * Xr[T[t, 0]] + W[:, 1:2] * Xr[T[t, 1]] + W[:, 2:3] * Xr[T[t, 2]]


LOG_TEXT = 'AC9_ClothSim_Log'


def log(context, job_dir, kind, text, **data):
    """One entry of the simulation log (core/simlog.py): the job's log.jsonl, the Text block AC9_ClothSim_Log and
    the Dress panel's last lines."""
    line = simlog.write(job_dir, kind, str(text), **data)
    from . import build_ahead
    if build_ahead._QUIET['on']:                # an input made ahead of a press writes nothing into the scene
        return line
    try:
        tb = bpy.data.texts.get(LOG_TEXT) or bpy.data.texts.new(LOG_TEXT)
        tb.cursor_set(len(tb.lines) - 1, character=len(tb.lines[-1].body))
        tb.write(line + chr(10))
        props = context.scene.ac9_cloth_sim
        tail = [x for x in props.log_tail.split(chr(10)) if x] + [line]
        props.log_tail = chr(10).join(tail[-3:])
    except Exception:
        pass
    return line


def _mesh_h(flat, F):
    """The mesh size of a meshed pattern (mm): the median edge length in the flat layout."""
    e = np.concatenate([np.linalg.norm(flat[F[:, a]] - flat[F[:, b]], axis=1) for a, b in ((0, 1), (1, 2), (2, 0))])
    return float(np.median(e)) if len(e) else 0.0


CONTINUE_INHERIT = presets.CONTINUE_INHERIT          # (core/presets.py build_stages applies it)


def _ease_entry(e, w):
    """The solver's ease for one seam side (TEST ONLY, settings ease_w_mm): its rest shape shrunk along the seam to
    1 / ratio where the side is 2-43 % longer than its partner. Per segment of the seam (with notches the ease differs
    notch to notch, pattern_build 'ratio_seg'); 1 where the side is not the longer by 2 %. None: nothing to ease."""
    rs = e.get('ratio_seg') or [e['ratio']] * max(1, len(e['seam_flat']) - 1)
    s0 = [1.0 / r if 1.02 < r <= 1.43 else 1.0 for r in rs]
    if all(v == 1.0 for v in s0):
        return None
    if len(set(s0)) == 1:
        return {'piece': e['piece'], 'seam_flat': e['seam_flat'], 's0': s0[0], 'w': w}
    return {'piece': e['piece'], 'seam_flat': e['seam_flat'], 's0': s0, 'w': w}


def _last_stage_config(job, g=None):
    """The solver config of the last stage that wrote frames; a job without one (a pattern edit carried over,
    draft_tool.carry_to_3d) is followed to the job it came from ({} if none). Every edit carried with 3D Follows
    Edits adds one link, so the chain is walked to its end (as draft_tool._simulated_root walks it): cut at 10, the
    eleventh edit in a row lost what Continue and Live take over from the last run (CONTINUE_INHERIT).
    g: the garment -- when no folder of the chain is there any more (deleted as an old run, the .blend opened alone),
    the config its last run left on it (blend_record: the .blend holds the whole result, user 2026-11-22)."""
    cfg = _folder_stage_config(job)
    if not cfg and g is not None:
        from . import blend_record as BR
        cfg = BR.last_config(g)
    return cfg


def _folder_stage_config(job):
    from . import result_reference as RR
    seen = set()
    while job and os.path.isdir(job) and os.path.normcase(os.path.abspath(job)) not in seen:
        seen.add(os.path.normcase(os.path.abspath(job)))
        try:
            fin = json.load(open(os.path.join(job, 'final.json'), encoding='utf-8')).get('stage', 0)
        except (OSError, ValueError):
            fin = 0
        for k in range(20, 0, -1):
            p = os.path.join(job, f"s{k}", 'config.json')
            if (os.path.exists(os.path.join(job, f"s{k}", 'frames.npy')) or k == fin) and os.path.exists(p):
                try:
                    return json.load(open(p, encoding='utf-8'))
                except (OSError, ValueError):
                    break                                # unreadable: the job it came from, as before
        try:
            info_ = RR.open_result(job).info
        except ValueError:
            return {}
        job = info_.get('from')
        if (not job or not os.path.isdir(job)) and info_.get('root'):
            job = info_.get('root')            # the carries between deleted as old runs: on to the run itself
    return {}


def _from_last_result(job, pat, X, shown=None, redo=(), redo_shown=False, *, target_spec=None):
    """Continue: every piece that was in the last result starts where it ended there (mapped through the flat
    layout, so pieces re-meshed because a seam was switched on or off still map); a piece added since starts from
    its placement. shown (mm, the garment's vertices): the shape on screen instead of the job's last frame -- the
    frame the timeline is on, or the user's hand edits (user 2026-10-03: stop at an anomaly, fix it by hand, go
    on). redo: pieces put back by Reset, which start from their placement as a piece added since -- or, redo_shown
    (the garment frozen: a Reset wrote their adjusted shapes into it, and they may have been moved on it since), from
    the shape on screen, still sewn on as pieces added since (not carried). Returns (X, names carried over)."""
    from . import result_reference as RR
    res = RR.open_result(job)                   # unreadable: a one-line refusal (ResultUnreadable), not a traceback
    prev_names, pidx = res.names, res.index
    from .core import material_frame as MF
    saved_spec = S.loads(res.dressed_spec_text()) if res.dressed_spec_text() is not None else None
    previous = {p['name']: p for p in saved_spec['pieces']} if saved_spec else {}
    current = {p['name']: p for p in target_spec['pieces']} if target_spec else {}
    if shown is not None:
        last = np.asarray(shown, np.float64)
        if last.shape != (len(pidx['flat']), 3) or not np.isfinite(last).all():
            raise MSG.error(MF.MaterialReferenceError, 'The shown garment could not be read as a result')
    else:
        last = res.last_shape(required=True) * 1000.0
    offs = list(pidx['offs']) + [len(pidx['flat'])]
    F, fp = pidx['F'], pidx['fp']
    carried = []
    out = list(X)
    for i, n in enumerate(pat['names']):
        n = str(n)
        if n not in prev_names or (n in redo and not redo_shown):
            continue
        j = prev_names.index(n)
        Vr = pidx['flat'][offs[j]:offs[j + 1]]
        Xr = last[offs[j]:offs[j + 1]]
        T = F[fp == j] - offs[j]
        V = pat[f"V{i}"]
        mapping = MF.correspondence(previous[n], current[n]) if n in previous and n in current else None
        query = MF.map_points(V, mapping)
        out[i] = carry_shape(query, Vr, T, Xr)
        if mapping is not None:
            if MF.legacy_translation(previous[n], MF.map_piece(current[n], mapping)) is not None:
                expected = Xr
                check = MF.landmarks(Vr, expected, query, out[i])
                if check['count'] and check['max_mm'] > 0.01:
                    raise MSG.error(MF.MaterialReferenceError, '{0}: material points changed by {1} mm during resume', n, round(check['max_mm'], 4))
        if n not in redo:
            carried.append(n)
    return out, carried


def job_dir(context, *, owned=False, working=False):
    base = (str(JA.working_root(context)) if working else
            os.path.dirname(bpy.data.filepath) if bpy.data.filepath else tempfile.gettempdir())
    label = time.strftime('%Y%m%d_%H%M%S') + '_' + str(time.time_ns())
    directory = PB.OwnedJobDirectory.create(os.path.join(base, 'AC9_ClothSim_jobs'), label)
    if working:
        JA.remember(context, directory)
    if owned:
        return directory
    directory.release()
    return str(directory)


def _lead_name(spec, piece):
    """The piece whose placed object shows `piece` (itself, or a pair's leading side for the half its Mirror
    modifier shows)."""
    ob = PLV.objects(spec).get(piece)
    lead = ob.get(PLV.PROP) if ob is not None else None
    return str(lead) if lead else piece


def _laid(spec, piece):
    """Was the piece's placed object laid on its edge by Lay on Edge (place_lay)? Then Simulate's lay may lay it
    again on the sewn edge (it is not 'hand' for core/lay.candidates; user 2026-10-22, Fable r4 §3 request 1).
    Moved by hand after it was laid (G, R, an edit), it is the user's shape: not laid again (design review 10/22)."""
    ob = PLV.objects(spec).get(piece)
    return (ob is not None and ob.get(PLV.PROP) == piece and bool(ob.get(PLV.LAID_PROP))
            and not PLV.moved_since_made(ob) and not PLV.has_edits(ob))


def screen_ready(context, g, only=None):
    """Required material meshes are current before the shown start is read; unrelated pending edits remain."""
    from . import shape_sync
    spec = store.get(context)[0]
    participants = {p['name'] for p in spec['pieces'] if p.get('enabled',True)}
    if only is not None:participants &= set(only)
    shape_sync.refresh(context, spec, sorted(participants))
    return ''


def _start_warnings(Xi, V, T_, bvh=None, skip_faces=None):
    """What is wrong with a start shape taken from a placed object as it is: vertices inside the body, edges
    stretched over 1.05 of the pattern (user 2026-10-10: said and red, not pushed clear)."""
    warn = []
    if bvh is not None:
        k_in = int((_clearance(bvh, Xi, skip_faces) < 0).sum())
        if k_in:
            warn.append(f"{k_in} vertices inside the body")
    if T_ is not None and len(T_):
        V = np.asarray(V, float)
        E_ = np.unique(np.sort(np.r_[T_[:, [0, 1]], T_[:, [1, 2]], T_[:, [2, 0]]], 1), axis=0)
        st_ = (np.linalg.norm(Xi[E_[:, 0]] - Xi[E_[:, 1]], axis=1)
               / np.maximum(np.linalg.norm(V[E_[:, 0]] - V[E_[:, 1]], axis=1), 1e-9))
        if st_.max() > 1.05:
            warn.append(f"edges stretched up to {st_.max():.2f} x")
    return warn


def _bary_map_extend(Q, Vr, T, Xr):
    """_bary_map with the outside carried on (a placed object's shape put on an edited pattern)."""
    return _bary_map(Q, Vr, T, Xr, extend=True)


def carry_shape(V, Vs, Ts, Xs, *, extend=True):
    """A shape (layout Vs, triangles Ts, positions Xs) put on the mesh with layout V: vertex by vertex where the two
    layouts are the same, mapped through them where not (core.shape_source.carry, the one rule for it)."""
    mapper = _bary_map_extend if extend else _bary_map
    return SH.carry(V, Vs, Ts, Xs, mapper)[0]


def _hand_placed(spec, pat, X, bvh=None, tris=None, skip=None, only=None):
    """Pieces whose placed object (placed_view) the user moved, rotated or edited start from it (user decision
    2026-10-10: the guide is only a start). Nothing pushes them clear: vertices inside the body and edges stretched
    over 1.05 are reported as WARNING and the object turns red (user 2026-10-10: warn and go on). Returns (X,
    indices taken from an object, report lines). skip(i): body faces not counted for piece i (the arms, for a piece
    not on an arm guide, as the start shape does). only: these pieces alone (the ones a Reset put back)."""
    from . import diagnose as DG
    obs = PLV.objects(spec)
    names = [str(n) for n in pat['names']]
    took, rep = set(), []
    done = {}
    for i, n in enumerate(names):
        if only is not None and n not in only:
            continue
        ob = obs.get(n)
        if ob is None or ob.get(PLV.PROP) != n:
            continue                      # no object, or the mirrored half of a pair's object (follows its source)
        if ob.name not in done:
            done[ob.name] = PLV.shape_snapshot(ob, only_moved=True)
        source = done[ob.name]
        if source is None:
            continue
        Vp, Tp, Wp = source.flat, source.triangles, source.world_mm
        V = np.asarray(pat[f"V{i}"], float)
        if source.made_vertex_count is not None and len(Vp) != int(source.made_vertex_count):
            # vertices added or deleted in Edit Mode have no layout point: the piece is placed from its numbers
            rep.append(f"  {n}: WARNING its placed object has {len(Vp)} vertices, made with {int(source.made_vertex_count)} "
                       f"(added or deleted by hand): placed from the guide instead -- Back to Placed Shape, then move it")
            DG.mark(ob, 'hand', None, "vertices added or deleted by hand")
            continue
        X[i], same = SH.carry(V, Vp, Tp, Wp, _bary_map_extend)
        if not same:
            rep.append(f"  {n}: the pattern changed since it was placed -- its placed object is mapped through the layout")
        took.add(i)
        warn = _start_warnings(X[i], V, tris[i] if tris is not None else None, bvh, skip(i) if skip else None)
        if warn:
            DG.mark(ob, 'hand', None, ', '.join(warn))
        else:
            DG.clear(ob, 'hand')
        rep.append(f"  {n}: from its placed object (moved by hand)" + (f" -- WARNING {', '.join(warn)}" if warn else ""))
    return X, took, rep


def _mirror_hand(X, took, pairs, spec, names):
    """A linked pair (pairs = [(src, tgt)] piece indices, names: the pieces' names by index) with one side taken from
    its placed object (moved by hand, took): the other side made its mirror image in the pair's plane (S.pair_plane:
    about x = the center, front / back about y), as a Dress from the start does. A Reset of a pair put the side its
    object's Mirror modifier shows back to the guide's place: the two sleeves at different heights (user
    2026-10-14)."""
    for s_, t_ in pairs:
        if (s_ in took) != (t_ in took):
            a, b = (s_, t_) if s_ in took else (t_, s_)
            pl_ = S.pair_plane(spec, str(names[a]))
            X[b] = S.mirror_points(X[a], pl_, S.mirror_center(spec, pl_, str(names[a])))
    return X


@PB.prepared_consumer
def sync_placed(context, h, *, preparation=None):
    """Before a Dress from the start: the placed objects' moves written to the spec (placed_view.sync_pose), and a
    piece moved by hand (a pose in the spec) whose placed object is gone made again with it, so Dress starts from
    the same shape either way. Report lines."""
    spec, _ = store.get(context)
    sp = PLV.sync_pose(context, spec)
    if sp is not None:
        store.put(context, sp)
        PB.replan_source(preparation)
        spec = sp
    pl = spec.get('placement', {})
    obs = PLV.objects(spec)
    miss = [pc['name'] for pc in spec['pieces'] if pc.get('enabled', True) and pl.get(pc['name'], {}).get('pose')
            and pc['name'] not in obs]
    if not miss:
        return []
    res = prepare(context, h, shapes_only=True, preparation=preparation)
    PLV.build(context, spec, res['pat'], res['tris'], res['X'], res['pairs'])
    return [f"  placed objects made again with their hand moves (pose): {', '.join(miss)}"]


# The last meshes made (sim_latency 2026-10-20): core.pattern_build.build is a function of (spec, h) alone, so a
# Continue / Live on a pattern not changed since gets the same mesh back instead of making it again (0.5 s for a shirt,
# 0.8 s for a T-shirt at 6 mm). Keyed by the spec's text; a copy goes out, so nothing downstream changes the kept one.
_BUILD_CACHE = []


def _build_key(spec, h):
    """What pattern_build.build reads of the spec, and h: the pieces (outlines, internals, notches, enabled, mirrored,
    family, mesh_mm), the seams, the name, symmetry (S.twins), twin_swap, fold_rows and -- only with fold_rows -- the
    lines with a set angle. Not the placement, the poses or the fold angles: writing those (every placed-shape tool
    does, Part to Seam 2-3 times a press) remade the whole garment's mesh, 300 ms of a 600 ms press on a shirt
    (experiments/prepare_cache_2026-10-24). Of the pieces only the enabled ones: build meshes only those (and S.twins
    pairs only those), and a garment from a BOM holds every piece of the file -- 133 on a pants, 13 on, 40 ms of
    hashing per edit (2026-10-27). A new spec[...] read in build must be added here."""
    import hashlib
    from .core import fold_hand as FH
    sub = {k: spec.get(k) for k in ('seams', 'name', 'symmetry', 'twin_swap', 'fold_rows')}
    # a line's hand (which side a fold calls A) does not change the mesh
    sub['pieces'] = [FH.shape_only(p) for p in spec.get('pieces') or [] if p.get('enabled', True)]
    from .core import internal_sync as IS
    sub['shareable_pairs'] = [(a, b, IS.compatible(spec, a, b)) for a, b in S.twins(spec)]
    if spec.get('fold_rows'):
        sub['folded_lines'] = sorted([f['piece'], f['line']] for f in spec.get('folds', [])
                                     if f.get('line') and f.get('deg'))
    txt = json.dumps(sub, ensure_ascii=False, separators=(',', ':'), default=str)
    return hashlib.sha1(txt.encode('utf-8')).hexdigest(), float(h)


def _build_cached(spec, h):
    """The one way in to pattern_build.build for Simulate, placing and the pattern edits' carry (draft_tool), so a
    mesh made by one is read by the next. Under this, build keeps each piece's interior by its inputs (memory, and
    AC9_ClothSim_jobs/mesh_cache next to the .blend): an edit remakes the pieces it changed."""
    import copy
    pattern_build.CACHE_DIR = mesh_cache_dir(bpy.context)
    key = _build_key(spec, h)
    for k, v in _BUILD_CACHE:
        if k == key:
            return copy.deepcopy(v)
    v = _prewarmed(key)
    if v is None:
        v = pattern_build.build(spec, h)
    _BUILT_H['h'] = float(h)
    _BUILD_CACHE[:] = ([(key, copy.deepcopy(v))] + _BUILD_CACHE)[:2]
    return v


def mesh_cache_dir(context):
    """Where the pieces' meshes are kept between presses and sessions. Under the working folder of the Preferences
    when one is set; else the add-on's own user folder, not Blender's temporary folder: that one is emptied when
    Blender closes, and the first press after opening a file remade every piece again."""
    entry = context.preferences.addons.get(__package__)
    if entry is not None and getattr(entry.preferences, 'simulation_work_dir', ''):
        return os.path.join(str(JA.working_root(context)), "AC9_ClothSim_jobs", "mesh_cache")
    try:
        return bpy.utils.extension_path_user(__package__, path="mesh_cache", create=True)
    except Exception:                               # not installed as an extension (a test run): the old place
        return os.path.join(str(JA.working_root(context)), "AC9_ClothSim_jobs", "mesh_cache")


# A pattern edit's mesh made on a background thread while the user is still drafting (prewarm_build), so the next
# Simulate / Live / Update 3D finds it made. The mesher is numpy only (core/pattern_build) and gives the same arrays
# on any thread. key: _build_key of the spec it is making; result: the build's return once done.
# pending: when a newer edit's mesh began waiting for an older thread to stop (prewarm_build returned False), or
# None. Counted as running, else build_ahead would make that mesh on the main thread in the moment between the two
# threads; for a few seconds only, so a timer lost on a file load cannot leave it set
_PREWARM = {'thread': None, 'key': None, 'result': None, 'stop': None, 'pending': None}
_PENDING_S = 6.0
_BUILT_H = {'h': None}                              # the particle distance of the last mesh made


def _prewarm_running():
    t = _PREWARM['thread']
    import time
    p = _PREWARM['pending']
    return (p is not None and time.monotonic() - p < _PENDING_S) or (t is not None and t.is_alive())


def prewarm_give_up():
    """The timer stopped trying (draft_tool._prewarm_tick): the press builds the mesh itself."""
    _PREWARM['pending'] = None


def prewarm_build(spec, h):
    """Start making the mesh of `spec` at particle distance `h` on a background thread. Returns True when it is made
    already or started, False when not started yet (the caller tries again shortly). A thread still making an older
    edit's mesh is told to stop and the new one waits for it to end (it looks at the stop inside a piece too, so this
    is short): before, the new edit waited for the old mesh to be finished (up to about 0.6 s on a T-shirt), and
    starting the new one beside a stopping one let threads pile up on a fine mesh (six back-to-back edits at 4 mm:
    six threads, the last mesh ready 0.9 s later and the screen's timers up to 80 ms late)."""
    import copy
    import threading
    key = _build_key(spec, h)
    if any(k == key for k, _ in _BUILD_CACHE):
        _PREWARM['pending'] = None
        return True
    if _PREWARM['key'] == key and not (_PREWARM['stop'] is not None and _PREWARM['stop'].is_set()):
        _PREWARM['pending'] = None
        return True
    if _PREWARM['stop'] is not None:
        _PREWARM['stop'].set()
    t = _PREWARM['thread']
    if t is not None and t.is_alive():
        if _PREWARM['pending'] is None:
            import time
            _PREWARM['pending'] = time.monotonic()
        return False
    pattern_build.CACHE_DIR = mesh_cache_dir(bpy.context)
    sp = copy.deepcopy(spec)
    stop = threading.Event()

    def run():
        try:
            v = pattern_build.build(sp, h, stop=stop)
        except Exception:                           # stopped, or the press will build it and say what is wrong
            v = None
        if _PREWARM['stop'] is stop:                # this thread's own entry (an edit undone back to the same key
            #                                         started another thread for it: never written by the older one)
            _PREWARM['result'] = v

    t = threading.Thread(target=run, name="AC9 mesh prewarm", daemon=True)
    _PREWARM.update(thread=t, key=key, result=None, stop=stop, pending=None)
    t.start()
    return True


def _prewarmed(key):
    """The background build of `key` (waited for when still running), or None."""
    _PREWARM['pending'] = None                     # the press makes the mesh now, if not made
    t = _PREWARM['thread']
    if _PREWARM['key'] != key or t is None:
        return None
    t.join()
    v = _PREWARM['result']
    _PREWARM.update(thread=None, key=None, result=None, stop=None)     # handed over once: the caller may write into it
    return v


# The last start shapes prepare(shapes_only=True) made (experiments/prepare_cache_2026-10-24): every placed-shape tool
# (Part to Seam, Band on Edge, Fold, Back to Placed Shape, Move by Hand ...) asks for them again on each press, 300 ms on a
# shirt with the mesh kept. [(scalar key, arrays, result)]; a copy goes out, so a caller writing into X changes nothing
# kept.
_SHAPES_CACHE = []


def _shapes_spec_key(spec):
    """The job's spec (the settings set laid over, the twins mirrored, the pieces not placed left out) as the start
    shapes read it: all but the folds, and of the folds those of 90 degrees or more (collar_prefold, prefold_torso),
    all of them with fold_rows (the mesh). A fold angle under 90 written by the Tool tab's Fold Angle does not change
    the start shapes: its placed object is folded from its own shape (place_fold)."""
    import hashlib
    keep_all = bool(spec.get('fold_rows'))

    def big(f):
        try:
            return abs(float(f.get('deg') or 0.0)) >= 90.0
        except (TypeError, ValueError):
            return True
    rest = {k: v for k, v in spec.items() if k != 'folds'}
    fk = [f for f in spec.get('folds', []) if keep_all or big(f)]
    from .core import internal_sync as IS
    shared = [(a, b, IS.compatible(spec, a, b)) for a, b in S.twins(spec)]
    txt = json.dumps([rest, fk, shared], ensure_ascii=False, separators=(',', ':'), default=str)
    return hashlib.sha1(txt.encode('utf-8')).hexdigest()


def _shapes_get(pkey):
    import copy
    k, arrs = pkey
    for k2, arrs2, v in _SHAPES_CACHE:
        if k2 == k and len(arrs2) == len(arrs) and all(a.shape == b.shape and np.array_equal(a, b)
                                                       for a, b in zip(arrs, arrs2)):
            return copy.deepcopy(v)
    return None


def _shapes_put(pkey, out):
    import copy
    k, arrs = pkey
    _SHAPES_CACHE[:] = ([(k, [np.array(a, copy=True) for a in arrs], copy.deepcopy(out))] + _SHAPES_CACHE)[:2]


def _others_have_frames(context, spec):
    """Another garment with frames other_garments would drop (drop_frames)."""
    me = garment(spec, context)
    for ob in context.scene.objects:
        if ob.type == 'MESH' and ob.name.startswith(GARMENT_PREFIX) and ob != me:
            job = job_of(ob)
            if job:
                caches, files = _frames_of(ob, job)
                if caches or (not _job_readers(job, exclude_uid=ob.session_uid)
                              and any(not _queued_cache(f) for f in files)):
                    return True
    return False


class Preparation:
    """One explicit owner for a user operation, including every child shape plan and its final consumer."""
    def __init__(self, context):
        self.context = context
        self.build = PB.PreparationBuild(context, lambda ctx: job_dir(ctx, owned=True))
        self.result = self.failure = None
        self.canceled = False
        self.retire_objects = {}
        self.attempts = []
        self.success_actions = {}
        self.initial_owner = store.edit_owner(context)
        self.owned_bodies = {self.initial_owner.body}

    def prepare(self, h=6.0, **options):
        if self.failure is not None or self.canceled:
            raise ValueError('This preparation failed; start the operation again') from self.failure
        try:
            result = _prepare(self.context, h, _build=self.build, _owner=self, **options)
            self.result = result
            return result
        except Exception as exc:
            self.failure = exc
            raise

    def after_commit(self, key, action):
        """Publish derived pending-state changes only after the whole consumer succeeds."""
        self.success_actions[key] = action

    def cancel(self):
        """A handled child refusal still prevents the operation from committing its pending preparation."""
        self.canceled = True

    def refuse(self, reason):
        """A batch may restore one expected refusal; an unscoped refusal cancels the standalone operation."""
        if self.attempts:
            self.attempts[-1].refused = True
        else:
            self.cancel()
        return False, reason

    @contextmanager
    def attempt(self):
        """An explicit piece/fold savepoint. Only an accepted child contributes its shapes and pending plans."""
        backup = PLV.PreparedResetBackup(self.context, store.get(self.context)[0])
        backup.preparation_owner = self
        build = self.build
        state = (copy.deepcopy(build.source), build.owner, copy.deepcopy(build.migration), dict(build.obstacles), list(build.directories),
                 self.result, dict(self.retire_objects), set(self.owned_bodies), dict(self.success_actions))
        class Attempt:
            accepted = refused = False
            def accept(child):
                if child.refused:
                    raise ValueError('A refused child needs recovery before it can be accepted')
                child.accepted = True
        child = Attempt()
        self.attempts.append(child)
        try:
            yield child
            if child.refused or not child.accepted:
                if not backup.can_restore():
                    raise store.EditChanged('The source changed during a refused child operation')
                backup.rollback()
                previous_dirs = state[4]
                for directory in build.directories:
                    if directory not in previous_dirs:build._remove(directory)
                (build.source, build.owner, build.migration, build.obstacles, build.directories,
                 self.result, self.retire_objects, self.owned_bodies, self.success_actions) = state
                # Fatal prepare exceptions/cancel are intentionally not cleared by a piece savepoint.
        finally:
            self.attempts.pop()
            backup.close()

    def replan_source(self):
        """An intentional source write discards the old compatibility view; it never merely changes its owner."""
        self.initial_owner.require(self.context, content=False)
        self.owned_bodies.add(store.text(self.context).as_string())
        if self.failure is not None or self.canceled or self.build.source is None:
            return
        if self.build.directories:
            raise ValueError('A failed or built job cannot be rebound; start a new preparation')
        if self.build.owner is not None:
            self.build.owner.require(self.context, content=False)
            for plan in self.build.obstacles.values():plan.require_current()
        spec = store.get(self.context)[0]
        if self.build.source is not None and spec.get('name') != self.build.source.get('name'):
            raise ValueError('A different garment needs a new preparation')
        inputs = PP.resolve(spec, self.context.scene.ac9_cloth_sim,
                            environ=None if bpy.app.background else {})
        self.build.source, self.build.owner = spec, store.edit_owner(self.context)
        self.build.migration = inputs.migrated

    def can_restore(self, backup):
        if not self.initial_owner.matches(self.context, content=False):return False
        bodies = self.owned_bodies | {backup.text_value}
        if self.build.committed_owner is not None:bodies.add(self.build.committed_owner.body)
        return backup.text.as_string() in bodies

    def retire_after_commit(self, ob):
        """A transient Local Sim result remains restorable until every placed-shape consumer has succeeded."""
        self.retire_objects[int(ob.session_uid)] = (ob, ob.data)

    def finish(self):
        if self.failure is not None:
            raise self.failure
        for uid, (ob, mesh) in self.retire_objects.items():
            if ob.session_uid != uid or ob.data != mesh or self.context.scene.objects.get(ob.name) != ob:
                raise ValueError('The result owner changed during preparation')
        result = self.build.finish(self.result) if self.result is not None else None
        for ob, mesh in self.retire_objects.values():
            try:
                bpy.data.objects.remove(ob, do_unlink=True)
                if mesh.users == 0:bpy.data.meshes.remove(mesh)
            except Exception as exc:
                # Persistence already succeeded; report cleanup separately from the operation's saved result.
                MSG.set_status(self.context.scene.ac9_cloth_sim, MSG.message('Prepared; result cleanup failed: {0}', exc))
        if self.retire_objects:
            try:
                from . import display_state
                display_state.apply(self.context, store.get(self.context)[0])
            except Exception as exc:
                MSG.set_status(self.context.scene.ac9_cloth_sim, MSG.message('Prepared; display refresh failed: {0}', exc))
        for action in self.success_actions.values():
            action()
        return result

    def abort(self):
        self.build.abort()


@contextmanager
def preparation(context, *, consumer_backup=None, owner=None, discard_archive_conflicts=False):
    """Keep the current garment backup alive through all consumers and the final other-garment/spec commit."""
    if owner is not None:
        if consumer_backup is not None and not callable(consumer_backup):
            consumer_backup.preparation_owner = owner
        yield owner
        return
    owner = Preparation(context)
    backup = None
    if consumer_backup is None:
        options = {'allow_archive_conflicts': True} if discard_archive_conflicts else {}
        backup = PLV.PreparedResetBackup(context, store.get(context)[0], **options)
    guarded_backup = backup if backup is not None else consumer_backup
    if not callable(guarded_backup):guarded_backup.preparation_owner = owner
    rollback = backup.rollback if backup is not None else (consumer_backup if callable(consumer_backup) else consumer_backup.rollback)
    try:
        yield owner
        if owner.canceled:
            owner.abort()
            rollback()
        else:
            owner.finish()
    except Exception as exc:
        owner.abort()
        if backup is not None:rollback()
        if owner.build.cleanup_errors:
            raise MSG.error(RuntimeError, '{0}; temporary resource cleanup failed: {1}', MSG.exception_message(exc), '; '.join(owner.build.cleanup_errors)) from exc
        raise
    finally:
        if backup is not None:
            try:backup.close()
            except Exception as cleanup:
                # Cleanup after a committed operation must not turn success into an apparent rollback.
                note = MSG.message('Temporary backup cleanup failed: {0}', str(cleanup))
                try:MSG.set_status(context.scene.ac9_cloth_sim, note)
                except Exception:pass


def prepare(context, h=6.0, xinit_from=None, continue_job=None, continue_shown=None, live=False, shapes_only=False,
            redo=(), redo_shown=False, placed_only=False, local=None, new_placed=None, phase_at=None, screen=None, *,
            preparation=None):
    """Compatibility immediate consumer, or one child plan of the explicit operation owner supplied by a caller.
    screen: (shapes, sources) on screen at the press (start_check.read_screen): the pieces drawn by their moved placed
    objects start from them (core/start_plan.py)."""
    options = dict(xinit_from=xinit_from, continue_job=continue_job, continue_shown=continue_shown, live=live,
                   shapes_only=shapes_only, redo=redo, redo_shown=redo_shown, placed_only=placed_only,
                   local=local, new_placed=new_placed, phase_at=phase_at, screen=screen)
    if preparation is not None:
        return preparation.prepare(h, **options)
    owner = Preparation(context)
    try:
        result = owner.prepare(h, **options)
        owner.finish()
        return result
    except Exception as exc:
        owner.abort()
        if owner.build.cleanup_errors:
            raise MSG.error(RuntimeError, '{0}; temporary resource cleanup failed: {1}', MSG.exception_message(exc), '; '.join(owner.build.cleanup_errors)) from exc
        raise


def _mirror_settings(spec, pat):
    """The garment's mirror settings, read in one place for the start shapes and for the run that follows:
    spec['symmetry'] ('place' / 'twins' / 'off'), each piece's mirror source (twin_src, -1 = none), the pairs
    still linked (not set apart by Unlink) and the piece names."""
    sym = spec.get('symmetry', 'place')
    ts = np.asarray(pat.get('twin_src', -np.ones(len(pat['names']), np.int32)))
    linked = {frozenset(p) for p in S.linked_twins(spec)}
    nm_ = [str(n) for n in pat['names']]
    return sym, ts, linked, nm_


def _finish_start_shapes(spec, pat, tris, X, rings, cs, took, front, front_placed, rep2, cx):
    """Shared shape recipe, after meshing/body inputs and before any solver/result writes."""
    # spec['collar_prefold']: a piece on the neck guide with a fold of 90 degrees or more (a collar's roll line) is
    # turned over it before simulating, away from its seam to the other neck piece (the stand), by the fold's own set
    # angle. On by default (user decision 2026-10-07, DECISIONS cloth-sim-collar-place-at-set-angle-2026-10-07): placed
    # at the set angle the fold line has nothing left to push; a jacket collar placed at 90 against its 137.5 turned
    # its stand seam over (16-18 of 31 stitches) and lifted a front 46 mm, at 137.5 0 of 31 in 3 of 3 runs.
    # spec['collar_prefold_deg'] still overrides the angle (tests). False turns it off.
    if spec.get('collar_prefold', True):
        names_ = [str(n) for n in pat['names']]
        pl_ = spec.get('placement', {})
        # only a fold with no Turns written (from a BOM, or set before Turns existed): one with Turns A / B is folded
        # on the adjusted shape at any angle (place_fold), one with No Side not at all (user 2026-11-02, DECISIONS
        # cloth-sim-no-auto-judgment-default-rules-2026-11-02: 90 degrees no longer decides whether a set angle
        # folds; it is left here only for these old folds, placed as they were before)
        deg = {(f['piece'], f['line']): float(f.get('deg') or 0.0) for f in spec.get('folds', [])
               if f.get('line') and f.get('side') is None}
        st_ = pat['stitch']
        for i, n in enumerate(names_):
            if pl_.get(n, {}).get('guide') != 'neck' or i in took:
                continue
            fids = [k for k, m in enumerate(pat['fold_meta']) if m.split('|')[0] == n
                    and abs(deg.get((n, m.split('|')[1]), 0.0)) >= 90.0]
            others = [j for j, m in enumerate(names_) if j != i and pl_.get(m, {}).get('guide') == 'neck']
            if not fids or not others:
                continue
            Lf_ = pat[f"Lf{i}"]
            roll = np.nonzero(np.isin(Lf_, fids))[0]
            seam = np.unique(np.r_[st_[np.isin(st_[:, 2], others) & (st_[:, 0] == i), 1],
                                   st_[np.isin(st_[:, 0], others) & (st_[:, 2] == i), 3]])
            if len(roll) < 3 or not len(seam):
                continue
            sd_ = max((deg.get((n, pat['fold_meta'][k].split('|')[1]), 0.0) for k in fids), key=abs)
            set_deg = abs(sd_)
            ang_ = float(spec.get('collar_prefold_deg', set_deg))
            # a collar's roll line is a valley seen from its face (-137.5 on the reference jacket): out, as before
            # the sign was read; a mountain, or the face turned to the neck, turns it in
            ax_n = np.asarray(spec['guides']['neck']['o'], float)[:2]
            # no angle on the line (collar_prefold_deg alone): no sign to read, out as always
            fo_ = face_out(X[i], tris[i], roll, ax_n)
            X[i], nf = prefold(X[i], pat[f"V{i}"], roll, seam, ax_n, angle_deg=ang_,
                               inward=sd_ != 0 and (sd_ > 0) == fo_)
            if not fo_:
                rep2 = rep2 + [f"  {n}: its face looks at the neck by its roll line: folded round the neck as if on "
                               f"it, the shape may come out bent"]
            rep2 = rep2 + [f"  prefolded {n}: {nf} of {len(X[i])} vertices over its roll line ({len(roll)} vertices, "
                           f"{ang_:.1f} deg)"]
        # a fold of 90 degrees or more set on a seam between two neck pieces (a shirt collar on its stand): the
        # turning piece goes over that seam as a whole, the seam itself is the roll line. Only when asked
        # (collar_prefold: true): a shirt's collar folded so came out 98 vertices inside the body and through the back
        # yoke (37 triangle pairs) -- the clearance from the body and the layering are checked before the fold only
        # (shirt collar chat, 2026-10-07); default once that is fixed
        done_ = set()                        # once per pair of pieces (a collar on its stand is sewn in several seams)
        for sm, dg, turn in (S.seam_folds(spec) if spec.get('collar_prefold') else []):
            other = sm['b']['piece'] if turn == sm['a']['piece'] else sm['a']['piece']
            if sm['a']['piece'] == sm['b']['piece'] or abs(dg) < 90.0 or turn not in names_ or other not in names_ or (turn, other) in done_:
                continue
            done_.add((turn, other))
            if pl_.get(turn, {}).get('guide') != 'neck' or pl_.get(other, {}).get('guide') != 'neck':
                continue
            i, j = names_.index(turn), names_.index(other)
            if i in took:
                continue
            roll = np.unique(np.r_[st_[(st_[:, 0] == i) & (st_[:, 2] == j), 1],
                                   st_[(st_[:, 2] == i) & (st_[:, 0] == j), 3]])
            if len(roll) < 3:
                continue
            # at the seam's set angle, as the collars on a fold line (was 180 = flat back on the stand)
            ang_ = float(spec.get('collar_prefold_deg', abs(dg)))
            X[i], nf = prefold(X[i], pat[f"V{i}"], roll, roll, np.asarray(spec['guides']['neck']['o'], float)[:2],
                               fall=np.arange(len(X[i])), angle_deg=ang_)
            rep2 = rep2 + [f"  prefolded {turn}: {nf} of {len(X[i])} vertices over its seam to {other} "
                           f"({len(roll)} vertices, {ang_:.1f} deg)"]
    # TEST (user 2026-10-07, "A3"): spec['collar_preassemble'] -- the collar placed already sewn to its stand: the
    # collar is moved so that each of its stitched vertices sits on its stand partner, the move spread over the rest
    # of the collar by inverse distance in the flat layout (placed 34 mm apart at the median, 66 mm at most, the
    # stand-collar seam turned over while that gap closed, Fable r10)
    if spec.get('collar_preassemble'):
        names_ = [str(n) for n in pat['names']]
        pl_ = spec.get('placement', {})
        st_ = pat['stitch']
        nk_ = [i for i, n in enumerate(names_) if pl_.get(n, {}).get('guide') == 'neck']
        if len(nk_) >= 2:
            out_ = {i: int((((st_[:, 0] == i) & ~np.isin(st_[:, 2], nk_)) | ((st_[:, 2] == i) & ~np.isin(st_[:, 0], nk_))).sum())
                    for i in nk_}
            stand_ = max(nk_, key=lambda i: out_[i])
            for i in nk_:
                if i == stand_ or i in took:
                    continue
                pr_ = [(int(r[1]), int(r[3])) for r in st_ if r[0] == i and r[2] == stand_] + \
                      [(int(r[3]), int(r[1])) for r in st_ if r[2] == i and r[0] == stand_]
                if len(pr_) < 3:
                    continue
                vi_ = np.array([a for a, _ in pr_]); vj_ = np.array([b for _, b in pr_])
                Dv = np.asarray(X[stand_], float)[vj_] - np.asarray(X[i], float)[vi_]
                Fl = np.asarray(pat[f"V{i}"], float)
                dd = np.linalg.norm(Fl[:, None, :] - Fl[vi_][None, :, :], axis=2) + 1e-6
                w_ = 1.0 / dd ** 2
                X[i] = np.asarray(X[i], float) + (w_ @ Dv) / w_.sum(1, keepdims=True)
                rep2 = rep2 + [f"  preassembled {names_[i]} on {names_[stand_]}: {len(pr_)} stitches, moved "
                               f"p50 {np.median(np.linalg.norm(Dv, axis=1)):.1f} mm"]
    # small parts placed already sewn to the pieces they belong to (Fable r2, 2026-10-09; the collar's preassemble
    # made general): a piece with 70 % or more of its stitches to other pieces going to pieces on its own guide, at
    # most PRE_AREA of their area together, and sewn along an edge (at most half its outline stitched) -- a cuff on
    # its two-piece sleeve (11 %; 30 + 12 of its 46 stitches go to the sleeve's two pieces). It is moved as a whole,
    # its stitched vertices as near their partners as a rotation and a shift take them. Placed by the guide, the cuffs
    # went 8 mm outside the sleeve as a layer over it (over 1, r 106.5); sewn from there the stitches crossed the
    # sleeve (cuff x sleeve 83 pairs). A part lying on a partner's face (a sleeve placket: 31 of its 47 outline
    # vertices stitched) is left as placed: carried by inverse distance it cut through the curved sleeve (43 pairs).
    # Neck pieces keep the collar's own switch; closures and bands are left as placed.
    # Opt-in for now (spec['preassemble'] = True): on by default it would also place a trouser pocket on its panel.
    if spec.get('preassemble'):
        names_ = [str(n) for n in pat['names']]
        pl_ = spec.get('placement', {})
        st_ = pat['stitch']
        shut_ = set().union(*[set(c) for c in roles.declared_closures(spec, names_)])

        def area_(i):
            Vb_ = pat[f"V{i}"][:int(pat['nb'][i])]
            return abs(0.5 * float((Vb_[:, 0] * np.roll(Vb_[:, 1], -1) - np.roll(Vb_[:, 0], -1) * Vb_[:, 1]).sum()))
        todo = []
        for i, n in enumerate(names_):
            gi = pl_.get(n, {}).get('guide')
            if gi in (None, 'neck') or n in shut_ or n in rings or i in took:
                continue
            m_ = (((st_[:, 0] == i) & (st_[:, 2] != i)) | ((st_[:, 2] == i) & (st_[:, 0] != i)))
            if m_.sum() < 3:
                continue
            other = np.where(st_[m_, 0] == i, st_[m_, 2], st_[m_, 0])
            same = np.array([pl_.get(names_[o], {}).get('guide') == gi for o in other])
            mine = np.where(st_[m_, 0] == i, st_[m_, 1], st_[m_, 3])
            if same.mean() < 0.7 or len(np.unique(mine)) > 0.5 * int(pat['nb'][i]):
                continue
            # the partners are the larger pieces (a cuff onto the sleeve, not onto the placket sewn to its end: carried
            # to the placket's place as well, the cuff stretched 16 x and went 42 vertices into the wrist)
            partners = sorted(j for j in set(other[same].tolist()) if area_(j) > area_(i))
            if not partners:
                continue
            if area_(i) > PRE_AREA * sum(area_(j) for j in partners):
                continue
            todo.append((area_(i), i, partners))
        for _, i, partners in sorted(todo, reverse=True):
            pr_ = [(int(r[1]), int(r[2]), int(r[3])) for r in st_ if r[0] == i and r[2] in partners] +                   [(int(r[3]), int(r[0]), int(r[1])) for r in st_ if r[2] == i and r[0] in partners]
            vi_ = np.array([a for a, _, _ in pr_])
            Q_ = np.array([np.asarray(X[j], float)[b] for _, j, b in pr_])
            P_ = np.asarray(X[i], float)[vi_]
            Dv = Q_ - P_
            # moved as a whole (best rotation + shift of its stitched vertices onto their partners, Kabsch), so it keeps
            # the shape it was wrapped to: carried by inverse distance, a cuff stretched 15 x (its far edge stayed)
            # the turn a straight seam leaves open kept as placed (solver/rigid_fit.py; plain Kabsch gave it any turn)
            from .solver.rigid_fit import rigid_fit, plane_normal
            Rk, tk = rigid_fit(P_, Q_, 1.0, normal=plane_normal(X[i]))
            X[i] = np.asarray(X[i], float) @ Rk.T + tk
            rep2 = rep2 + [f"  preassembled {names_[i]} on {', '.join(names_[j] for j in partners)}: {len(pr_)} "
                           f"stitches, moved p50 {np.median(np.linalg.norm(Dv, axis=1)):.1f} mm"]
    # TEST (user decision 2026-09-30, DECISIONS cloth-sim-auto-prefold-2026-09-30; default once measured): an internal
    # line folded 90 degrees or more on a torso piece (a back vent, a lapel) is folded before simulating, as the
    # collar is: left to the solver the vent turned from flat towards 134 degrees in the 2 mm between the garment and
    # the body and stuck half way (foundation_2026-09-30 RESULT_G3 note 22, Fable r12). The side that turns: the one
    # (within the line's length) with fewer vertices sewn to other pieces, then the smaller; + angle (mountain seen from the pattern's face) turns it in while the face looks out (face_out).
    # settings prefold_torso (was env AC9_SIM_PREFOLD) = 'all' (all such lines) or a list of "piece|line"
    pf_set = cs['prefold_torso']
    if (pf_set or spec.get('prefold_folds')) and spec.get('guides', {}).get('torso'):
        want_ = None if pf_set in (None, 'all') else set(pf_set)
        names_ = [str(n) for n in pat['names']]
        pl_ = spec.get('placement', {})
        deg = {(f['piece'], f['line']): float(f.get('deg') or 0.0) for f in spec.get('folds', [])
               if f.get('line') and f.get('side') != 'NONE'}
        st_ = pat['stitch']
        ax_t = np.asarray(spec['guides']['torso']['o'], float)[:2]
        gap_pf = float(spec.get('prefold_gap_mm', 3.0))
        for i, n in enumerate(names_):
            if pl_.get(n, {}).get('guide') != 'torso' or i in took:
                continue
            Lf_ = pat[f"Lf{i}"]
            for fid, m in enumerate(pat['fold_meta']):
                pc_, ln_ = str(m).split('|')[:2]
                dg_ = deg.get((pc_, ln_), 0.0)
                if pc_ != n or abs(dg_) < 90.0 or (want_ is not None and f"{pc_}|{ln_}" not in want_):
                    continue
                roll, fall = fold_flap(pat, i, fid, tris[i])
                if len(roll) < 3 or not len(fall):
                    continue
                fl_ = pat[f"V{i}"]
                ka = int(np.isin(fall, np.r_[st_[(st_[:, 0] == i) & (st_[:, 2] != i), 1],
                                             st_[(st_[:, 2] == i) & (st_[:, 0] != i), 3]]).sum())
                stay = np.setdiff1d(np.arange(len(fl_)), np.r_[fall, roll])
                fo_ = face_out(X[i], tris[i], roll, ax_t, fall)
                in_ = (dg_ > 0) == fo_
                if not fo_:
                    rep2 = rep2 + [f"  {n}|{ln_}: its face looks at the body by the line: folded round the body as if "
                                   f"on it, the shape may come out bent"]
                X[i], nf = prefold(X[i], fl_, roll, stay[:1], ax_t, gap=gap_pf, fall=fall, inward=in_)
                rep2 = rep2 + [f"  prefolded {n}|{ln_} ({dg_:+.1f} deg, {'in' if in_ else 'out'}): {nf} of "
                               f"{len(X[i])} vertices, sewn to others on that side {ka}"]
    # mirror-meshed twins: the half on -x starts as the exact mirror image of the +x half. spec['symmetry'] per garment:
    # 'place' (default) = the mirrored start only, 'twins' = also kept a mirror image every frame by the solver,
    # 'off' = no twins at all (S.twins). Default 'place' since 2026-09-30 (user decision, DECISIONS
    # cloth-sim-mirror-default-off-2026-09-30): with the converged solver the every-frame copy lifted a jacket's
    # backs 50-100 mm even from the reference drape (foundation_2026-09-30/RESULT_G3 notes 10-14); 'twins' was the default
    # from 2026-09-29
    # A piece moved by hand (its placed object) leads its pair; the mirror is about the body's center plane x = cx
    # (the torso guide's axis; was x = 0, the same for an avatar standing on the origin). A pair set apart by
    # Unlink is not mirrored (S.linked_twins)
    mpairs, shown_pairs = [], set()
    sym, ts, linked, nm_ = _mirror_settings(spec, pat)
    if sym != 'off':
        for i, j in enumerate(ts):
            if j < 0:
                continue
            j = int(j)
            if frozenset((nm_[i], nm_[j])) not in linked:
                continue
            pl_ = S.pair_plane(spec, nm_[i])
            if (i in took) != (j in took):
                src, tgt = (i, j) if i in took else (j, i)
            elif pl_ == 'y':                  # front / back: from the piece mirrored from (the twin's source)
                src, tgt = j, i
            else:
                src, tgt = (i, j) if X[i][:, 0].mean() > X[j][:, 0].mean() else (j, i)
            if src in front and tgt in front:         # both as on screen already (the half its Mirror modifier shows)
                if tgt in front_placed and src not in front_placed:   # the side with its placed object leads,
                    src, tgt = tgt, src                               # as when only it was taken
                mpairs.append((src, tgt))
                shown_pairs.add((src, tgt))
                continue
            # about the pair's own plane: the body's center, or a flat pair's garment center (user 2026-11-17,
            # left / right too: a bag's sides mirror about the bag)
            X[tgt] = S.mirror_points(X[src], pl_, S.mirror_center(spec, pl_, nm_[src]))
            mpairs.append((src, tgt))
    return X, rep2, mpairs, shown_pairs


def _start_shapes_result(pat, tris, X, pairs, rep, short, overlaps):
    return {'pat': pat, 'tris': tris, 'X': X, 'pairs': list(pairs), 'rep': rep, 'short_bands': short,
            'overlaps': overlaps, 'in_body': dict(IN_BODY_LAST), 'closures': dict(CLOSURE_LAST),
            'ring_used': {str(n): RING_USED[str(n)] for n in pat['names'] if str(n) in RING_USED},
            'ends_used': dict(ENDS_LAST), 'lap_used': dict(LAP_LAST)}


def _prepare(context, h=6.0, xinit_from=None, continue_job=None, continue_shown=None, live=False, shapes_only=False,
             redo=(), redo_shown=False, placed_only=False, local=None, new_placed=None, phase_at=None, screen=None, *,
             _build, _owner=None, for_build=False, _preview_spec=None, _preview_cache=None, nedo_installation=None):
    """Everything up to the solver input. Returns a job dict (paths, stages) or raises ValueError.
    phase_at: with continue_job, a phase_point dict -- the Phase Sim's own stages from that stage and frame (the shape
    continue_shown, the frame's), not the Continue stages.
    continue_job: a finished job folder of this garment -- start from its last frame (same pattern needed).
    shapes_only: stop at the start shape, before any hand-moved placed object is read and before a job folder is
    made; returns {'pat', 'tris', 'X', 'pairs' [(src, tgt)], 'rep'} (placed_view.build shows it).
    redo: with continue_job, the pieces a Reset put back -- from their adjusted shapes (a hand move kept), sewn on.
    placed_only: retained for placed-shape callers; all preparation now leaves unplaced pieces and their seams out
    of the run (user 2026-10-30), without changing the stored pieces' enabled states.
    local: with live, Local Sim's pieces (the others left out as Off).
    new_placed: with continue_job, what flush_placed(new_placed=...) filled -- pieces of redo the last result does
    not have, started from their moved adjusted shapes.
    for_build: the input of a model built ahead (build_ahead.py), never a result: no resume gate (it is read only
    by a result's next Live; capturing it took about 0.04 s of the interface each time)."""
    if _preview_spec is not None and not shapes_only:
        raise ValueError('Preview preparation only produces shapes')
    if not shapes_only:
        # A refused 2D edit must not bypass Update 3D by going straight to Simulate/Live/Continue.
        # Explicit shape recovery is a shapes_only preparation and establishes a new known generation.
        source = store.get(context)[0]
        active = {p['name'] for p in source['pieces'] if p.get('enabled', True)
                  and p['name'] in source.get('placement', {})}
        PLV.require_layout_generations(source, active if local is None else active & set(local))
    if _preview_spec is not None and _preview_cache and 'inputs' in _preview_cache:
        # A Place drag owns immutable pattern/body inputs. Only its placement changes between samples.
        saved = _preview_cache['inputs']
        inputs = PP.resolve(_preview_spec, context.scene.ac9_cloth_sim,
                            environ=None if bpy.app.background else {})
        spec = dict(inputs.spec, body=saved['spec'].get('body', {}))
        rep_tw = inputs.twin_notes
        pat, tris, cs = saved['pat'], saved['tris'], inputs.settings
        X, rings, rep, short, overlaps = initial_shape(spec, pat, saved['bvh'], saved['body'],
                                                       arm_faces=saved['arm_faces'], cs=cs)
        X, rep, pairs, _shown = _finish_start_shapes(spec, pat, tris, X, rings, cs, set(), {}, set(),
                                                    rep_tw + saved['rep_o'] + rep, saved['cx'])
        return _start_shapes_result(pat, tris, X, pairs, rep, short, overlaps)
    if _preview_spec is None:
        PLV.leave_edit(context)        # Preview is read-only, including the editor mode.
    # NeDO reads the displayed start. Pose synchronization would write into the pattern before a frame is accepted.
    rep_pose = [] if shapes_only or continue_job or nedo_installation else sync_placed(context, h, preparation=_owner)
    spec = _preview_spec if _preview_spec is not None else store.get(context)[0]
    _build.bind_source(spec, store.edit_owner(context))
    props = context.scene.ac9_cloth_sim
    inputs = PP.resolve(spec, props, environ=None if bpy.app.background else {}, local=local)
    spec, cs, fab_mig, rep_tw, cx = (inputs.spec, inputs.settings, inputs.fabric_notes,
                                      inputs.twin_notes, inputs.center_x)
    if inputs.migrated is not None:
        _build.stage_migration(inputs.migrated, store.edit_owner(context))
    t0 = time.time()
    _resume_gate = _resume_note = None
    nedo_live = live and nedo_installation is not None and local is None
    _fast_live = live and not nedo_installation and local is None and bool(cs.get('fast_live'))
    _native_three = live and not nedo_installation and local is None and bool(cs.get('native_three'))
    if not shapes_only and not nedo_installation and not (for_build and not _fast_live):
        from . import live_resume
        _resume_gate = live_resume.capture(context, h, spec=_build.source_spec())
        if live and not (_fast_live or _native_three) and continue_job and local is None and not (redo or new_placed or xinit_from):
            _resume_dir = _build.job_dir()
            if os.path.abspath(_resume_dir) == os.path.abspath(continue_job):
                _resume_dir = _build.sibling(_resume_dir, 'resume')
            _resumed, _resume_note = live_resume.prepare(context, h, continue_job, continue_shown,
                                                       _resume_dir, _resume_gate, job_last_frame)
            if _resumed is not None:
                return _resumed
    # the start shapes alone (the placed objects' tools, many presses on one spec): kept with every input they are
    # made from (_SHAPES_CACHE) -- the job spec (_shapes_spec_key), h, the flags, the settings set, the body's, the obstacles' and the
    # other garments' arrays as evaluated now. Not while another garment still has frames to drop (other_garments
    # drops them: then not read ahead of the meshing, as before)
    # A new read of the scene's state before the shapes_only return must be added to pkey too (as a new spec[...] read
    # in pattern_build to _build_key).
    pkey = pre = None
    if (shapes_only and _preview_cache is None and not (redo or new_placed or continue_job or xinit_from)
            and not _others_have_frames(context, spec)):
        co, tri = PL.body_arrays(context, props.body)
        cols, col_arr = collider_arrays(context, exclude=garment(spec))
        obst_g, rep_o = other_garments(context, spec, _build=_build, read_only=bool(nedo_installation))
        pkey = ((_shapes_spec_key(spec), float(h), bool(placed_only), None if local is None else tuple(sorted(local)),
                 json.dumps(cs, sort_keys=True, default=str), props.body.name if props.body else '',
                 tuple(ob.name for ob in cols) + (('(floor)',) if props.floor else ()),
                 tuple(n_ for n_, _c, _t in obst_g), tuple(rep_o)),
                [co, tri] + [a_ for ct_ in col_arr for a_ in ct_] + [a_ for _n, c2, t2 in obst_g for a_ in (c2, t2)])
        hit = _shapes_get(pkey)
        if hit is not None:
            RING_USED.update(hit.get('ring_used', {}))   # the ring those shapes have (AC9 Piece's Stretch shows it)
            # and the Ends / overlap / closure they were laid with (AC9 Piece shows them on Auto)
            for last, key in ((ENDS_LAST, 'ends_used'), (LAP_LAST, 'lap_used'), (CLOSURE_LAST, 'closures')):
                if key in hit:
                    last.clear()
                    last.update(hit[key])
            return hit
        pre = (co, tri, col_arr, obst_g, rep_o)
    pat, rep = _build_cached(spec, h)
    tris, bad = triangulate(pat)
    if bad:
        raise MSG.error(ValueError, "Could not mesh: {0}", ", ".join(bad))
    if pre is None:
        co, tri = PL.body_arrays(context, props.body)
        # obstacles (a garment already on, the floor): part of the solver's static body and of the start-clearance test
        cols, col_arr = collider_arrays(context, exclude=garment(spec))
    else:
        co, tri, col_arr, obst_g, rep_o = pre
    # no body (pieces laid flat, user 2026-11-10): nothing measured on it, no arms to leave out
    body_only = _body_kept(co, tri) if len(tri) else None   # one Body while the body stays (its loops remembered)
    co_body, tri_body = co, tri                     # the avatar alone (attach lifts its tapes off it)
    for c2, t2 in col_arr:
        tri = np.vstack([tri, t2 + len(co)])
        co = np.vstack([co, c2])
    if pre is None:
        obst_g, rep_o = other_garments(context, spec, _build=_build, read_only=bool(nedo_installation))
    for _n, c2, t2 in obst_g:
        tri = np.vstack([tri, t2 + len(co)])
        co = np.vstack([co, c2])
    bvh = _bvh_kept(co, tri) if len(tri) else None  # one BVH while the body and obstacles stay (clearances remembered)
    if not cs['arm_legacy'] and spec.get('guides', {}).get('torso') and body_only is not None:
        # the arms (left out of the body while the torso is sewn, and not counted when the torso pieces are placed)
        # are the faces beyond the torso's half width along x at their height (arm_mask.arm_tris), for the placement
        # and the solver's stage-1 body alike. Before (settings arm_legacy, was env AC9_SIM_ARM_LEGACY=1): |x| > 1.4 x the half width at the
        # armpit, which left the inner faces of an A-pose upper arm in the body and pushed a jacket's fronts 31 mm out
        # (REVIEW_fable_G4_r7 plan A; shirt and trousers unchanged or better, foundation_2026-09-30/RESULT_G3 note 14)
        gt = spec['guides']['torso']
        # the torso's half width along x per height: the center loops' largest |x - axis x| (arms left out as in
        # radius_profile). The largest radius would be the bust, deeper than the sides, and keep the inner arm faces
        o_ = np.asarray(gt['o'], float)
        arm_x_ = 0.12 * (body_only.z1 - body_only.z0)
        zs_ = np.arange(o_[2] + gt['h0'] - 40.0, o_[2] + gt['h1'] + 40.0, 10.0)
        hw_ = np.zeros(len(zs_))
        for k_, z_ in enumerate(zs_):
            if body_only.z0 < z_ < body_only.z1:
                L_ = [P_ for P_ in body_only.loops(z_) if abs(P_[:, 0].mean()) < arm_x_]
                if L_:
                    hw_[k_] = np.abs(np.vstack(L_)[:, 0] - o_[0]).max()
        if (hw_ > 0).any():
            hw_ = np.interp(zs_, zs_[hw_ > 0], hw_[hw_ > 0])
        spec['body'] = dict(spec.get('body', {}), torso_profile={
            'o': [float(gt['o'][0]), float(gt['o'][1])], 'zs': [float(z) for z in zs_], 'rs': [float(r) for r in hw_],
            'pad': float(cs['arm_profile_pad_mm'])})
    arm_faces = np.zeros(len(tri), bool)
    if body_only is not None:
        arm_faces[:len(body_only.T)] = arm_mask.arm_tris(co[body_only.T].mean(1), recipe.drop_arms(spec))
    if _preview_spec is not None and _preview_cache is not None:
        _preview_cache['inputs'] = dict(spec=spec, pat=pat, tris=tris, cs=cs, bvh=bvh, body=body_only,
                                         arm_faces=arm_faces, rep_o=rep_o, cx=cx)
    X, rings, rep2, short_bands, overlaps = initial_shape(spec, pat, bvh, body_only, arm_faces=arm_faces, cs=cs)
    rep2 = rep_pose + rep_tw + rep_o + rep2
    # pieces whose placed object the user moved start from it (placed_view): before the folds and the small parts
    # placed sewn on, so a cuff follows a sleeve moved by hand; a piece so taken is not folded or moved again. Not on
    # Continue / Live: they start from the last result
    took = set()
    if not shapes_only and not continue_job:
        pl_h = spec.get('placement', {})
        nm_h = [str(n) for n in pat['names']]
        X, took, rep_h = _hand_placed(spec, pat, X, bvh, tris, skip=lambda i: arm_skip(pl_h.get(nm_h[i]), arm_faces))
        rep2 = rep2 + rep_h
    # the start plan, first (core/start_plan.py): a piece drawn on screen by its placed object moved by hand, or the
    # mirrored half of such a pair, starts from that shape, read when the run was pressed. Taken here, before the
    # steps below, it is one of `took`: not folded, not moved onto a seam, not mirrored again, and kept over what a
    # run going on from a result makes of it (put back at the end of the continue steps). The safety net at the end
    # then measures what those steps still did to it (0 when they keep it). START_FROM_SCREEN_FIRST False: only the
    # safety net, as before
    front, front_placed = {}, set()
    if START_FROM_SCREEN_FIRST and screen is not None and not xinit_from and not shapes_only:
        from .core import start_plan as SP
        shapes_f, sources_f = screen
        nm_f = [str(n) for n in pat['names']]
        plan_f = SP.plan(shapes_f, nm_f, sources_f)
        X, _moved_f, taken_f = SP.take(plan_f, shapes_f, sources_f, [pat[f"V{i}"] for i in range(len(nm_f))], X,
                                       _bary_map_extend)
        pl_f = spec.get('placement', {})
        for n_ in taken_f:
            i_ = nm_f.index(n_)
            front[i_] = np.asarray(X[i_], float).copy()
            if plan_f[n_]['source'] == 'placed_object':
                front_placed.add(i_)
            if i_ in took:                            # said already by _hand_placed, from the same shape
                continue
            took.add(i_)
            skip_ = arm_skip(pl_f.get(n_), arm_faces)
            warn_ = _start_warnings(front[i_], pat[f"V{i_}"], tris[i_], bvh, skip_)
            if warn_:
                rep2 = rep2 + [f"  {n_}: WARNING it starts as shown with {', '.join(warn_)}"]
                try:                                  # red on its object (a mirrored half: its leading object), as
                    from . import diagnose as DG      # _hand_placed marks a piece it takes
                    ob_ = PLV.objects(spec).get(n_)
                    if ob_ is not None:
                        DG.mark(ob_, 'hand', None, ', '.join(warn_))
                except Exception:                     # noqa: BLE001
                    pass
    X, rep2, mpairs, shown_pairs = _finish_start_shapes(
        spec, pat, tris, X, rings, cs, took, front, front_placed, rep2, cx)
    # the same mirror settings the rest of the run reads (the solver's every-frame pairs, pattern.npz's twin_src)
    sym, ts, linked, nm_ = _mirror_settings(spec, pat)
    if shapes_only:
        out = _start_shapes_result(pat, tris, X, mpairs, rep2, short_bands, overlaps)
        if pkey is not None:
            _shapes_put(pkey, out)
        return out
    pairs0 = list(mpairs)
    if sym != 'off':
        if mpairs and sym == 'place':
            made_ = [p for p in mpairs if p not in shown_pairs]   # both as on screen: said by the start plan below
            if made_:
                rep2 = rep2 + [f"  mirrored start (not kept every frame): " + ", ".join(
                    f"{pat['names'][t]} <- {pat['names'][s_]}" for s_, t in made_)]
            mpairs = []
        # the solver's every-frame mirror is x -> -x only: a front / back pair is mirrored at the start, not kept
        # and about the body's center only: a pair mirrored about a garment's center is mirrored at the start
        mpairs = [p for p in mpairs if S.pair_plane(spec, nm_[p[0]]) != 'y'
                  and abs(S.mirror_center(spec, 'x', nm_[p[0]]) - cx) < 1e-6]
        if mpairs:
            rep2 = rep2 + [f"  mirrored every frame: " + ", ".join(f"{pat['names'][t]} <- {pat['names'][s_]}"
                                                                for s_, t in mpairs)]
    if xinit_from:
        # DIAGNOSIS: 'pieces' limits the swap to some pieces (the rest keep this placement), to find which group
        # of pieces makes the difference
        sel = xinit_from.get('pieces')
        Xr = _xinit_from(xinit_from, pat, X)
        nm = [str(n) for n in pat['names']]
        X = [Xr[i] if (sel is None or nm[i] in sel) else X[i] for i in range(len(nm))]
        ref_rings = xinit_from.get('rings', rings)
        rings = ref_rings if sel is None else [n for n in rings if n not in sel] + [n for n in ref_rings if n in sel]
        rep2 = rep2 + [f"  (initial shape taken from a reference for {'all pieces' if sel is None else ', '.join(sel)})"]
    carried = []
    from . import control_basis as CB
    from .core import material_frame as MF
    from_h = None
    if continue_job:
        X, carried = _from_last_result(continue_job, pat, X, continue_shown, redo=set(redo),
                                       redo_shown=redo_shown and continue_shown is not None, target_spec=spec)
        nm_n = [str(n) for n in pat['names']]
        new_placed = new_placed or {}
        new_h = [n for n in redo if n in new_placed and n in nm_n and n not in carried]
        for n in new_h:                   # not in the last result: from the shape flush_placed kept (Part to Seam)
            i = nm_n.index(n)
            Vp, Tp, Xp = new_placed[n]
            V = np.asarray(pat[f"V{i}"], float)
            X[i] = carry_shape(V, Vp, Tp, Xp)
        if new_h:
            rep2 = rep2 + [f"  not in the last result, from their adjusted shapes: {', '.join(sorted(new_h))}"]
        if redo and redo_shown and continue_shown is not None:
            rep2 = rep2 + [f"  put back by Reset, from the garment's shape: {', '.join(sorted(redo))}"]
        elif redo:
            pl_h = spec.get('placement', {})
            nm_h = [str(n) for n in pat['names']]
            X, took_r, rep_h = _hand_placed(spec, pat, X, bvh, tris, skip=lambda i: arm_skip(pl_h.get(nm_h[i]), arm_faces),
                                          only=set(redo))
            X = _mirror_hand(X, took_r, [p for p in pairs0 if nm_h[p[0]] in redo and nm_h[p[1]] in redo], spec,
                             nm_h)
            rep2 = rep2 + [f"  put back by Reset, from their adjusted shapes: {', '.join(sorted(redo))}"] + rep_h
        try:
            pz_ = np.load(os.path.join(continue_job, 'scene.idx.npz'))
            from_h = _mesh_h(pz_['flat'], pz_['F'])
        except (OSError, KeyError):
            from_h = None
        new = [str(n) for n in pat['names'] if str(n) not in carried]
        rep2 = rep2 + [f"  (continued from {os.path.basename(continue_job)}; new pieces: {', '.join(new) or 'none'})"]
        # the pieces the start plan took first keep the shape on screen over what the steps above read for them (the
        # result's frame, a Reset written into the garment and read back through its older mesh: 5 mm off on a
        # mirrored half)
        for i_, Y_ in front.items():
            X[i_] = Y_.copy()
    # the start plan (core/start_plan.py): a piece drawn on screen by its placed object (or the mirrored half of a
    # pair's object) starts from that shape, whatever the steps above made of it -- the shape seen is the start
    # A safety net for now: the steps above still make the starts and this replaces what they made for the pieces
    # it holds, saying how far off they were (each WARNING is a fault left in a step)
    start_plan = None
    if screen is not None and not xinit_from:
        from .core import start_plan as SP
        shapes_s, sources_s = screen
        nm_s = [str(n) for n in pat['names']]
        start_plan = SP.plan(shapes_s, nm_s, sources_s, going_on=bool(continue_job))
        X, sp_moved, sp_taken = SP.take(start_plan, shapes_s, sources_s, [pat[f"V{i}"] for i in range(len(nm_s))],
                                        X, _bary_map_extend)
        # what the log says about the starts comes from the plan: the steps' lines lose the pieces it took
        rep2 = SP.drop_from_steps(rep2, sp_taken) + SP.report(start_plan, sp_taken) + SP.lines(start_plan, sp_moved)
        if sp_taken:
            pl_s = spec.get('placement', {})
            for n_ in sp_taken:
                i_ = nm_s.index(n_)
                if i_ in took:                        # said already by _hand_placed, from the same shape
                    continue
                skip_ = arm_skip(pl_s.get(n_), arm_faces)
                warn_ = _start_warnings(np.asarray(X[i_], float), pat[f"V{i_}"], tris[i_], bvh, skip_)
                if warn_:
                    rep2 = rep2 + [f"  {n_}: WARNING it starts as shown with {', '.join(warn_)}"]
                    try:                              # red on its object (a mirrored half: its leading object), as
                        from . import diagnose as DG  # _hand_placed marks a piece it takes
                        ob_ = PLV.objects(spec).get(n_)
                        if ob_ is not None:
                            DG.mark(ob_, 'hand', None, ', '.join(warn_))
                    except Exception:                 # noqa: BLE001
                        pass
    arrays = PP.assemble(pat, tris, X)
    names, offs, F_all, fp, flat, Xinit, E_st = (arrays.names, arrays.offsets, arrays.triangles,
                                              arrays.face_pieces, arrays.flat, arrays.initial, arrays.stitches)
    if nedo_installation:
        scope = set(names) if local is None else set(names).intersection(local)
        if local is None and sym == 'twins' and any(pair.issubset(scope) for pair in linked):
            raise MSG.error(ValueError, "NeDO cannot maintain mirror symmetry during simulation. Use mirrored placement.")
        seams_by_id = {str(seam['id']): seam for seam in spec.get('seams', ()) if seam.get('enabled', True)}
        for attachment in spec.get('attach', ()):
            sides = (attachment.get('side') or {},)
            if attachment.get('seam') is not None:
                seam = seams_by_id.get(str(attachment['seam']), {})
                sides = (seam.get('a', {}), seam.get('b', {}))
            if attachment.get('enabled', True) and scope.intersection(side.get('piece') for side in sides):
                raise MSG.error(ValueError, "NeDO does not support body tape attachment {0}.",
                                attachment.get('id') or attachment.get('tape', ''))
    from .core import start_check as CS_
    squashed = CS_.squashed_starts(Xinit, F_all, fp, flat, names)
    if squashed:
        # the solver drops a triangle of zero area and then stops (stage 1 failed): refused before the press instead
        # (DECISIONS cloth-sim-no-dead-ends-2026-11-01), the piece named and red on its placed object
        try:
            from . import diagnose as DG
            obs_ = PLV.objects(spec)
            for n_, k_ in squashed.items():
                ob_ = obs_.get(n_)
                if ob_ is not None:
                    DG.mark(ob_, 'hand', None, f"{k_} triangles squashed flat")
        except Exception:                             # noqa: BLE001 -- the refusal below is what matters
            pass
        from_result_ = [n_ for n_ in squashed if n_ in carried]
        if from_result_ and len(from_result_) == len(squashed):
            # carried from the last result onto a new mesh (another Particle Distance, an edited pattern): placing it
            # again is not the way out there: the piece does not start from its adjusted shape
            raise MSG.error(ValueError, "the start of {0}, carried from the last result onto the new mesh, has triangles "
                                "squashed flat, which the solver cannot take: set Particle Distance back, or Reset "
                                "the piece and run again", ", ".join(f"{n_} ({squashed[n_]})" for n_ in from_result_))
        raise MSG.error(ValueError, "the start of {0} has triangles squashed flat, which the solver cannot take: put it back "
                            "with Back to Placed Shape (a simulated piece: Back to Adjusted Shape first) and place it again", ", ".join(f"{n_} ({k_})" for n_, k_ in squashed.items()))
    st = pat['stitch']
    working = bool(live and local is None and cs.get('native_three'))
    d = _build.job_dir(allocator=(lambda ctx: job_dir(ctx, owned=True, working=True)) if working else None)
    if continue_job and os.path.abspath(d) == os.path.abspath(continue_job):
        d = _build.sibling(d, 'next')
    mirror_map = None
    if mpairs:
        tg, sr = [], []
        for s_, t in mpairs:
            n_ = len(pat[f"V{t}"])
            tg.append(offs[t] + np.arange(n_))
            sr.append(offs[s_] + np.arange(n_))
        tg, sr = np.concatenate(tg), np.concatenate(sr)
        mirror_map = os.path.join(d, 'mirror_map.npz')
        np.savez(mirror_map, tgt=tg.astype(np.int64), src=np.repeat(sr[:, None], 3, 1).astype(np.int64),
                 w=np.tile(np.array([1.0, 0.0, 0.0], np.float32), (len(tg), 1)))
    if any(ts_ >= 0 for ts_ in ts):
        # a pair set apart by Unlink is meshed mirrored but is not a pair for the solver (its shared push-out)
        ts2 = np.array(ts, copy=True)
        for i, j in enumerate(ts):
            if j >= 0 and frozenset((nm_[i], nm_[int(j)])) not in linked:
                ts2[i] = -1
        pat = dict(pat, twin_src=ts2)
    np.savez(os.path.join(d, 'pattern.npz'), **pat)
    extra = {'E_seam': pat['stitch_seam']} if 'stitch_seam' in pat else {}      # the spec seam id of each stitch
    if 'stitch_off' in pat and len(pat['stitch_off']):
        # the switched-off seams' stitches: springs a Simulate run holds at no stiffness, to sew one on while it runs
        so_ = pat['stitch_off']
        extra['E_st_off'] = np.stack([np.array(offs)[so_[:, 0]] + so_[:, 1], np.array(offs)[so_[:, 2]] + so_[:, 3]], 1)
        extra['E_seam_off'] = pat['stitch_off_seam']
    np.savez(os.path.join(d, 'scene.idx.npz'), offs=np.array(offs), E_st=E_st, fp=fp, Xclo=Xinit, Xinit=Xinit,
             flat=flat, F=F_all, **extra)
    # nothing to land on (no body, Collision object, floor or other garment; user 2026-11-10): the solver still gets
    # one 1 mm triangle 100 m under the origin to hold as its static body (its arrays are read in many places), and
    # the stages with gravity are left out below (no_support)
    no_support = len(tri) == 0
    if no_support:
        co = np.array([[0.0, 0.0, -1e5], [1.0, 0.0, -1e5], [0.0, 1.0, -1e5]])
        tri = np.array([[0, 1, 2]], np.int64)
    np.savez(os.path.join(d, 'avatar.npz'), body_co=(co * 0.001).astype(np.float64), body_tri=tri)
    crop = [float(co[:, 2].min() - 10), float(co[:, 2].max() + 10), 10000.0]

    # spec['tacks'] (TEST, 2026-10-09): points held together that are not seams -- a waistband's two ends buttoned at
    # the front, which a BOM does not carry (buttons are only in the source's project file). [{"a": piece, "pa": [x, y] layout mm,
    # "b": piece, "pb": [x, y]}], each the nearest mesh vertex of its piece; held by the solver's temp_stitches in
    # every stage. Without it the waistband's front stayed open in every run while its seams all closed (user 10/09)
    tacks_path = None
    if spec.get('tacks'):
        tk_ = []
        for t_ in spec['tacks']:
            if t_['a'] not in names or t_['b'] not in names:
                continue
            ia_, ib_ = names.index(t_['a']), names.index(t_['b'])
            Va_, Vb_ = np.asarray(pat[f"V{ia_}"], float), np.asarray(pat[f"V{ib_}"], float)
            va_ = int(np.argmin(np.linalg.norm(Va_ - np.asarray(t_['pa'], float), axis=1)))
            vb_ = int(np.argmin(np.linalg.norm(Vb_ - np.asarray(t_['pb'], float), axis=1)))
            if (ia_, va_) != (ib_, vb_):
                tk_.append((offs[ia_] + va_, offs[ib_] + vb_))
        if tk_:
            tacks_path = os.path.join(d, 'tacks.npy')
            np.save(tacks_path, np.unique(np.asarray(tk_, np.int64), axis=0))
            rep2 = rep2 + [f"  tacks: {len(tk_)} points held together (spec tacks)"]

    # spec['buttons'] (2026-10-15, core/buttons.py): each fastened button held to its hole as a tack is (the nearest
    # mesh vertex of each), by the stages' temp_stitches; one on a front closure only in the stages that sew it
    # spec['zippers'] (2026-10-15, core/zippers.py): the closed part's teeth held the same way, every pitch mm
    btn_ = []
    zip_ = ZP.entries(spec, names)
    for t_ in BT.entries(spec, names) + zip_:
        ia_, ib_ = names.index(t_['a']), names.index(t_['b'])
        Va_, Vb_ = np.asarray(pat[f"V{ia_}"], float), np.asarray(pat[f"V{ib_}"], float)
        va_ = int(np.argmin(np.linalg.norm(Va_ - np.asarray(t_['pa'], float), axis=1)))
        vb_ = int(np.argmin(np.linalg.norm(Vb_ - np.asarray(t_['pb'], float), axis=1)))
        if (ia_, va_) != (ib_, vb_):
            btn_.append({'ij': (offs[ia_] + va_, offs[ib_] + vb_), 'a': t_['a'], 'b': t_['b'], 'id': t_['id']})
    if btn_:
        nz_ = sum(1 for r_ in btn_ if ':' in str(r_['id']))
        rep2 = rep2 + [f"  buttons: {len(btn_) - nz_} fastened (spec buttons)"] * (len(btn_) > nz_) +             [f"  zippers: {nz_} teeth held of {len(zip_)} closed (spec zippers)"] * (nz_ > 0)

    # spec seam 'path' (TEST, 2026-10-14, core/seam_path.py): seams pulled round the body in the sewing stages
    sp_path = os.path.join(d, 'seam_paths.npz')
    sp_ids = SPATH.write_rows(sp_path, spec, names, E_st, pat['stitch_seam'] if 'stitch_seam' in pat else None,
                              np.load(tacks_path) if tacks_path else None, offs)
    if sp_ids:
        rep2 = rep2 + [f"  pulled round the body: {len(sp_ids)} seam(s) ({', '.join(sp_ids)})"]

    # spec['attach'] (2026-10-18, core/attach.py): garment lines pulled to tapes on the body
    att_path, att_on = None, []
    att_rows = [] if nedo_installation else attach_rows(spec, names, pat, offs, E_st, props.body, co_body, tri_body, rep2)
    if att_rows:
        att_path = os.path.join(d, 'attach.npz')
        AT.write(att_path, [r_[1] for r_ in att_rows])
        att_on = [r_[0] for r_ in att_rows]

    # spec['elastic'] (S3, 2026-10-13): stretches of cloth whose rest length is shorter than the pattern (a waistband,
    # a cuff, shirring), core/elastic.py; every stage the piece is in, shortening over a few frames where it comes in
    el_notes = []
    elastic_spec = spec
    if nedo_installation and local is not None:
        owners = scope | {n for pair in S.twins(spec) if scope.intersection(pair) for n in pair}
        elastic_spec = dict(spec, elastic=[e for e in spec.get('elastic', ()) if e.get('piece') in owners])
    el_entries = EL.solver_entries(elastic_spec, sorted(scope) if nedo_installation else names, el_notes)
    if nedo_installation and el_notes:
        raise MSG.error(ValueError, "NeDO could not resolve an elastic: {0}.", el_notes[0])
    rep2 = rep2 + [f"  {n_}" for n_ in el_notes]
    if el_entries:
        rep2 = rep2 + [f"  elastic: {len(el_entries)} (spec elastic: " + ', '.join(
            f"{e_['piece']}{' line' if 'line' in e_ else ''} x{e_['ratio']:g}" for e_ in el_entries) + ")"]

    # each piece's own fabric / interlining (core/fabric.py, user 2026-10-14): cfg fabric_pieces, only with the
    # measured fabric through mi (the per-hinge bending is the mi formula); none set = the solver input as before
    fab_notes = fab_mig + [f"fabric: the default {cs['default_fabric']} ({cs['weight_gsm']:g} g/m2, "
                           f"{cs['bending_uNm']:g} uN m, stretch {cs['membrane'][0]:g}/{cs['membrane'][1]:g}, "
                           f"shear {cs['membrane'][2]:g} N/m, bending hysteresis {cs['kappa_y']:g} /m)"]
    fab_map = FA.solver_pieces(spec, names, cs['weight_gsm'], cs['bending_uNm'], fab_notes)
    if fab_map and not (cs['physical'] and cs.get('mesh_independent')):
        fab_notes = [f"fabric: {len(fab_map)} piece(s) have their own fabric, not used: it needs Physical "
                     f"(the measured fabric)"]
        fab_map = {}
    rep2 = rep2 + [f"  {n_}" for n_ in fab_notes]

    # folds set to one layer (spec fold "layers", user 2026-10-24): the side taken out is bound to the side kept
    ol_notes = []
    ol_rows = one_layer_rows(spec, names, pat, tris, offs, ol_notes)
    if ol_rows:
        rep2 = rep2 + [f"  one layer: " + ', '.join(f"{r_['piece']} {r_['line']} (keeps {r_['keep']}, "
                                                    f"{len(r_['verts'])} vertices bound)" for r_ in ol_rows)]
    rep2 = rep2 + [f"  {n_}" for n_ in ol_notes]

    el_fresh = [False]                  # the plan of a Phase Sim from a frame is being made (its elastic as a first run's)

    def extras(k, cfg):
        """Per-stage additions that need this job's folder and meshed pattern (presets.build_stages calls it)."""
        held_ = [r_['ij'] for r_ in btn_ if BT.held_in_stage(cfg, r_['a'], r_['b'])]
        if held_:
            rows_ = [np.load(tacks_path)] if tacks_path else []
            rows_.append(np.asarray(held_, np.int64))
            p_ = os.path.join(d, f"temp_stitches_s{k + 1}.npy")
            np.save(p_, np.unique(np.concatenate(rows_), axis=0))
            cfg['temp_stitches'] = p_
        elif tacks_path:
            cfg['temp_stitches'] = tacks_path
        if sp_ids:
            cfg['seam_paths'] = {'file': sp_path}
            SPATH.drop_holds(cfg, spec, sp_ids)
        if att_path:
            gs_ = [g_ for g_, a_ in enumerate(att_on) if AT.stage_on(a_, cfg)]
            if gs_:
                cfg['attach'] = {'file': att_path, 'groups': gs_, 'pull_N_m': AT.PULL_N_M, 'stiff_N_m2': AT.STIFF_N_M2,
                                 'mass_frac': AT.MASS_FRAC}
        if k > 0:
            cfg['init_from'] = os.path.join(d, f"s{k}", 'frames.npy')
        if not nedo_installation:
            cfg['grab_file'] = os.path.join(d, 'grab.json')
        if cfg.get('live') and not nedo_live:
            # the values changed while it runs (the modal writes them, recipe.live_params); one left from an
            # earlier Live in this folder would be read as a change at its first frame
            cfg['params_file'] = os.path.join(d, 'params.json')
            if os.path.exists(cfg['params_file']):
                os.remove(cfg['params_file'])
            if not (props.local_gravity if local is not None else props.live_gravity) or no_support:
                cfg['gravity_z'] = 0.0
            # the frames a Live run keeps besides its first and last: every one with Keep Simulate Frames on, none
            # off (user 2026-11-29: the sewing frames were kept with no switch on)
            keep_ = keep_frames(context)
            cfg['live_keep'] = {'sew': keep_, 'all': keep_}
        if cfg.get('sew_first'):
            # Freeze Garment While Sewing (user 2026-11-24, DECISIONS cloth-sim-hold-garment-while-sewing-2026-11-24):
            # off, both sides of a stitch pull and the garment rises toward the re-placed piece
            cfg['sew_first'] = dict(cfg['sew_first'], hold=bool(props.hold_while_sewing))
        # TEST (user decision 2026-09-30 night, DECISIONS cloth-sim-fold-bake-2026-09-30): a fold that never opens
        # again (a back vent pressed and stitched down) is taken out of the simulation: its turned side follows the
        # piece as a second layer (bound to the nearest triangle of the rest of the piece when the stage starts), so
        # no hinge fights to fold it -- its 134 degree hinge lifted the backs' hem ~10 mm (RESULT_G3 note 23).
        # settings fold_bake (was env AC9_SIM_FOLD_BAKE) = list of "piece|line"
        # TEST: settings fold_free (was env AC9_SIM_FOLD_FREE) = list of "piece|line": a pressed fold left free along its line after it is
        # folded at placement (cfg fold_free, Fable r15)
        if cs['fold_free']:
            cfg['fold_free'] = list(cs['fold_free'])
        if cs['fold_bake']:
            bv_ = []
            for pl_ in cs['fold_bake']:
                pn_, ln_ = pl_.split('|')
                if pn_ not in names:
                    continue
                i_ = names.index(pn_)
                fid_ = _fold_fid(pat, pn_, ln_)
                if fid_ is None:
                    continue
                _, fall_ = fold_flap(pat, i_, fid_, tris[i_])
                if len(fall_):
                    bv_.append({'piece': pn_, 'line': ln_, 'verts': (offs[i_] + fall_).tolist()})
            if bv_:
                cfg['bind_verts'] = bv_
        if ol_rows:
            cfg['one_layer'] = ol_rows
        # TEST: settings stack_under (was env AC9_SIM_STACK_UNDER) = list of "piece|line>piece|line": the part the first line cuts off is
        # placed under the part the second line cuts off (the back's vent flap) before the first stage, point for
        # point: same position along the line, same distance off it (the reference drape has the two strips stacked so:
        # along r 0.98-0.99, 5 mm apart, the experiment's vent map), 3.5 mm towards the body (cfg stack_under)
        if cs['stack_under'] and k == 0:
            st_ = []
            for rule_ in cs['stack_under']:
                lo_s, up_s = [x_.strip() for x_ in rule_.split('>')]
                (pe_, le_), (ph_, lh_) = lo_s.split('|'), up_s.split('|')
                if pe_ not in names or ph_ not in names:
                    continue
                ie_, ih_ = names.index(pe_), names.index(ph_)
                re_, fe_ = fold_flap(pat, ie_, _fold_fid(pat, pe_, le_), tris[ie_])
                rh_, fh_ = fold_flap(pat, ih_, _fold_fid(pat, ph_, lh_), tris[ih_])
                Ve_, Vh_ = pat[f"V{ie_}"], pat[f"V{ih_}"]

                def frame_(V_, roll_):
                    c_ = V_[roll_].mean(0); u_ = np.linalg.svd(V_[roll_] - c_, full_matrices=False)[2][0]
                    return c_, u_, np.array([-u_[1], u_[0]])
                ce_, ue_, we_ = frame_(Ve_, re_); ch_, uh_, wh_ = frame_(Vh_, rh_)
                # the two lines run the same way when their ends sewn together (the vent's top) are at the same end
                sw_ = [(int(a_), int(b_)) for pa_, a_, pb_, b_ in pat['stitch'] if pa_ == ie_ and pb_ == ih_] + \
                      [(int(b_), int(a_)) for pa_, a_, pb_, b_ in pat['stitch'] if pa_ == ih_ and pb_ == ie_]
                if sw_:
                    ae_ = np.mean([(Ve_[a_] - ce_) @ ue_ for a_, _ in sw_]); ah_ = np.mean([(Vh_[b_] - ch_) @ uh_ for _, b_ in sw_])
                    if ae_ * ah_ < 0:
                        uh_ = -uh_
                sh_ = np.sign(np.mean((Vh_[fh_] - ch_) @ wh_))
                vv_ = np.unique(np.concatenate([fe_, re_]))
                Pe_ = Ve_[vv_] - ce_
                Q_ = ch_ + np.outer(Pe_ @ ue_, uh_) + np.outer(sh_ * np.abs(Pe_ @ we_), wh_)
                fs_ = set(np.concatenate([fh_, rh_]).tolist())
                Th_ = np.array([t_ for t_ in tris[ih_] if set(t_.tolist()) <= fs_])
                A_, B_, C_ = Vh_[Th_[:, 0]], Vh_[Th_[:, 1]], Vh_[Th_[:, 2]]
                tri_, w_ = [], []
                for q_ in Q_:
                    v0, v1, v2 = B_ - A_, C_ - A_, q_ - A_
                    den = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
                    w1 = (v2[:, 0] * v1[:, 1] - v2[:, 1] * v1[:, 0]) / den
                    w2 = (v0[:, 0] * v2[:, 1] - v0[:, 1] * v2[:, 0]) / den
                    W_ = np.stack([1 - w1 - w2, w1, w2], 1)
                    kk_ = int(np.argmax(W_.min(1)))                  # containing triangle, else the nearest one
                    wk_ = np.clip(W_[kk_], 0, None); wk_ /= wk_.sum()
                    tri_.append((offs[ih_] + Th_[kk_]).tolist()); w_.append(wk_.tolist())
                st_.append({'name': rule_.strip(), 'verts': (offs[ie_] + vv_).tolist(), 'tri': tri_, 'w': w_,
                            'depth_mm': float(cs['stack_depth_mm'])})
            if st_:
                cfg['stack_under'] = st_
        # TEST: settings layer (was env AC9_SIM_LAYER) = list of "LOWER<UPPER", each a piece or "piece|line" (the part that line cuts
        # off, fold_flap): the lower part is kept under the upper one (cfg layer_order, the user's layer order)
        if cs['layer']:
            def part_(x_):
                pn_, _, ln_ = x_.strip().partition('|')
                if pn_ not in names:
                    return None
                i_ = names.index(pn_)
                if not ln_:
                    return offs[i_] + np.arange(len(pat[f"V{i_}"]))
                fid_ = _fold_fid(pat, pn_, ln_)
                return None if fid_ is None else offs[i_] + fold_flap(pat, i_, fid_, tris[i_])[1]
            lo_ = []
            for rule_ in cs['layer']:
                a_, b_ = rule_.split('<')
                pa_, pb_ = part_(a_), part_(b_)
                if pa_ is not None and pb_ is not None and len(pa_) and len(pb_):
                    lo_.append({'name': rule_.strip(), 'lower': np.asarray(pa_).tolist(), 'upper': np.asarray(pb_).tolist(),
                                'free_contact': bool(cs['layer_free']),
                                'mode': cs['layer_mode'],
                                **cs['layer_opts']})
            # the first stage only (the order is settled while the pieces are drawn together; then it is taken
            # off, user 2026-10-01); settings layer_all keeps it on every stage
            if lo_ and (k == 0 or cs['layer_all']):
                cfg['layer_order'] = lo_
        if mirror_map:
            cfg['mirror_map'], cfg['mirror_x0'] = mirror_map, cx
        if fab_map and (cfg.get('mi') or {}).get('D'):
            cfg['fabric_pieces'] = fab_map
        if el_entries:
            # a Phase Sim from a frame runs its own stages: their elastic comes in as in the first run
            el_ = EL.for_stage(el_entries, cfg, EL.carried_pieces(cfg, k, names, () if el_fresh[0] else carried))
            if el_:
                cfg['elastic'] = el_
        # TEST ONLY: settings ease_w_mm (was env AC9_SIM_EASE_W) = w (mm) eases every seam whose sides differ by 2-43 % (the longer side's rest
        # shape shrunk along the seam to 1 / ratio at the seam, back to 1 at w mm; REVIEW_fable_G4_design, f = 0)
        if cs['ease_w_mm'] and 'ease_json' in pat:
            ew = float(cs['ease_w_mm'])
            cfg['ease'] = [_ease_entry(e_, ew) for e_ in json.loads(str(pat['ease_json']))
                           if e_['piece'] in cfg.get('active_pieces', names)
                           and (not nedo_local or e_['other'] in scope)]
            cfg['ease'] = [e_ for e_ in cfg['ease'] if e_]

    # every stage's solver config, from the recipe and the settings set, in one place (core/presets.py)
    pf_info = pf_rep = None
    nedo_local = nedo_installation is not None and local is not None
    if phase_at and continue_job and not live and local is None:
        # Phase Sim from a frame of a Phase Sim (core/phase_from.py, user 2026-11-04): its plan made again as a first
        # run would make it, cut at that stage and frame. A piece put back by Reset starts where the person left it
        # (not laid on its edge again). The plan changed since (other roles, pieces on or off): the Continue stages
        el_fresh[0] = True
        kind, stg = presets.build_stages(spec, names, rings, os.path.join(d, 'pattern.npz'), crop, h, cs,
                                         extras=extras, hand=sorted(set(redo) & set(names)))
        el_fresh[0] = False
        # with nothing to land on the saved plan had its stages with gravity left out: made and cut the same way
        if no_support:
            stg = _no_support_stages(stg)
        plan = [s_[0] for s_ in stg]
        k_, j_ = int(phase_at['stage']), int(phase_at['frame'])
        if plan == list(phase_at['plan']) and 0 <= k_ < len(stg) and 0 <= j_ < int(stg[k_][1]['frames']):
            ramp = stg[k_][1].get('stitch_ramp_frames', 0)
            stg, dropped_ = PHF.cut(stg, k_, j_, lambda i_: os.path.join(d, f"s{i_ + 1}", 'frames.npy'))
            pf_info = {'stage': k_, 'frame': j_, 'job': phase_at['job'], 'timeline_frame': phase_at['timeline_frame'],
                       'prefix': 0 if nedo_installation else int(phase_at['sample'])}
            if nedo_installation:
                stg[0][1].update(nedo_stage_offset=j_, nedo_stitch_ramp=ramp)
            pf_rep = (f"  Phase Sim from frame {phase_at['timeline_frame']}: stage {k_ + 1} of {len(plan)}"
                      + (f" from its frame {j_}" if j_ else "") + f", then {len(plan) - k_ - 1} more"
                      + (f"; started without its first-frame steps ({', '.join(dropped_)})" if dropped_ else ""))
        else:
            pf_rep = "  the Phase Sim's steps changed since that run: went on as Continue"
    if nedo_local:
        kind, stg = presets.build_stages(spec, sorted(scope), [], os.path.join(d, 'pattern.npz'), crop, h, cs,
                                         extras=extras, live=True)
    elif pf_info is None:
        prev_cfg = (_last_stage_config(continue_job, garment(spec)) if continue_job and not nedo_installation
                    else None)
        kind, stg = presets.build_stages(spec, names, rings, os.path.join(d, 'pattern.npz'), crop, h, cs, extras=extras,
                                         prev_cfg=prev_cfg, continue_=bool(continue_job),
                                         new=[n for n in names if n not in carried], live=live,
                                         hand=[names[i] for i in sorted(took) if not _laid(spec, _lead_name(spec, names[i]))])
        if (nedo_installation and kind == 'continue' and carried and set(names).difference(carried)
                and props.hold_while_sewing and stg[0][1].get('gravity_z') == 0.0):
            cfg = stg[0][1]
            cfg['frozen_pieces'] = sorted(set(cfg.get('frozen_pieces') or ()) | set(carried))
    if pf_rep:
        rep2 = rep2 + [pf_rep]
    if local is not None:
        # Local Sim (user 2026-10-23, DECISIONS cloth-sim-phase-live-local-sim-2026-10-23): Live's one stage with only
        # the selected pieces moving; the others are left out as Off (not simulated, nothing touches them), so
        # only the seams among the selected pull. Their folds come in over 30 frames from the angle they have
        # (fold_ramp), the bend hysteresis after them
        loc = [n_ for n_ in names if n_ in local]
        kind = 'local'
        for _label, cfg in stg:
            cfg['active_pieces'] = loc
            cfg['frozen_pieces'] = [n_ for n_ in cfg.get('frozen_pieces') or [] if n_ in loc]
            if cfg.get('ghost_pieces'):
                cfg['ghost_pieces'] = [n_ for n_ in cfg['ghost_pieces'] if n_ in loc]
            cfg.pop('mirror_map', None)
            cfg.pop('mirror_x0', None)
            # the velocities x 0.97 every frame (user OK 2026-10-24, Local Sim only): without gravity a piece pushed
            # off the body by its contact flew on for good (two chest pieces: 52 mm in 456 frames and still going;
            # with it 3.7 mm, stopped). An exception to "no damping in the main run" (2026-10-18)
            cfg['vel_damp'] = 0.97
            if nedo_local:
                for key in ('live', 'sew_first', 'untangle_free', 'deep_push'):
                    cfg.pop(key, None)
                if int(cfg['frames']) == 0 and bpy.app.background:
                    cfg['frames'] = 90
            elif any(k_.split('|')[0] in loc for k_ in cfg.get('fold_deg') or {}):
                cfg['fold_ramp'] = {'pieces': loc, 'frames': 30}
        stg = [("local (until stopped): " + ', '.join(loc), cfg) for _label, cfg in stg]   # i18n-skip: run log
    if no_support:
        # nothing to land on (user 2026-11-10): the stages without gravity only -- sewn and stopped there, said in
        # one line; with none of them, the last stage without gravity. The floor (Floor (Z = 0)) or a Collision
        # object gives the cloth something to fall onto
        stg = _no_support_stages(stg)
        rep2 = rep2 + [NO_SUPPORT]
    for _label, cfg in stg:
        one_layer_for_stage(cfg)
        if nedo_local:
            cfg['one_layer'] = [row for row in cfg.get('one_layer') or () if row['piece'] in scope]
        strengthened = S.strengthen_pieces(spec, [n for n in names if not nedo_local or n in scope])
        if strengthened:
            cfg['strengthen_pieces'] = strengthened
    # the pieces' layers (spec piece "layer"; user 2026-10-25, DECISIONS on layers 2026-10-25): every
    # stage, until a person sets them back to 0 (cfg layers, the solver's cloth-cloth contact with a side)
    layers_ = {p_['name']: S.piece_layer(p_) for p_ in spec.get('pieces', [])
               if p_.get('name') in names and (not nedo_local or p_['name'] in scope) and S.piece_layer(p_)}
    layer_reach = {}
    if layers_:
        for _label, cfg in stg:
            cfg['layers'] = dict(layers_)
    if layers_ and not nedo_installation:
        # how many of each piece's vertices its Layer reaches: the solver leaves out the vertices next to a seam
        # joining two layers (solver/layer_reach.py, the same function), and a narrow piece sewn along its edge to
        # another layer can lose all of them -- its Layer then does nothing. Said before the run and red in Problems
        # (a shirt's upper placket: Layer 1 set, 0 of 242 vertices reached, nothing said, 2026-11-19)
        # Counted per stage on its active pieces, the last stage a piece is in giving its count; a stage where the
        # solver may leave vertices out otherwise (LR.exact: pairs, one-layer folds, bound vertices, weld) is not
        # counted, so nothing is said that the solver does not do
        from .solver import layer_reach as LR
        v_piece_ = np.searchsorted(np.asarray(offs), np.arange(len(flat)), side='right') - 1
        lay_ = np.array([int(layers_.get(n_, 0)) for n_ in names], np.int64)[v_piece_]
        E_ = np.asarray(E_st, np.int64).reshape(-1, 2)
        for _label, cfg in stg:
            if not LR.exact(cfg):
                continue
            act_ = set(cfg.get('active_pieces') or names)
            on_ = np.isin(v_piece_, [i_ for i_, n_ in enumerate(names) if n_ in act_])
            ex_ = LR.left_out(F_all[on_[F_all].all(1)], E_[on_[E_].all(1)] if len(E_) else E_, lay_,
                              int(cfg.get('layers_seam_rings', LR.SEAM_RINGS)))
            layer_reach.update({n_: r_ for n_, r_ in LR.per_piece(ex_, v_piece_, names, layers_).items()
                                if n_ in act_})
    # the mesh: what this job runs on and, after a Continue on another Mesh Size, where the shape came from and how
    # it arrived (measured before the solver runs, as a placement is: Fable r3 §1-2)
    h_now = _mesh_h(flat, F_all)
    mesh = {'h_mm': round(float(h), 3), 'h_measured_mm': round(h_now, 3), 'mesher': pattern_build.MESHER_VERSION}
    if 'h_by_piece' in pat and float(np.ptp(pat['h_by_piece'])) > 1e-9:
        mesh['by_piece_mm'] = {n_: float(v_) for n_, v_ in zip(names, pat['h_by_piece']) if abs(v_ - h) > 1e-9}
    changed = from_h is not None and abs(from_h - h_now) > 0.05 * max(from_h, h_now)
    if continue_job:
        mesh.update(from_job=continue_job, from_h_mm=None if from_h is None else round(from_h, 3), changed=bool(changed))
        # a garment dressed with another mesher: its shape is carried onto this mesh as for another mesh size, not
        # stopped or asked (user 2026-10-23), and said in one line
        try:
            prev_m = json.load(open(os.path.join(continue_job, 'job.json'), encoding='utf-8')).get('mesh', {}).get('mesher', 1)
        except (OSError, ValueError):
            prev_m = None
        if prev_m is not None and prev_m != pattern_build.MESHER_VERSION:
            mesh['from_mesher'] = prev_m
            rep2 = rep2 + [f"  mesh remade (mesher {prev_m} -> {pattern_build.MESHER_VERSION}), the last shape carried onto it"]
    if changed:
        e_ = np.concatenate([F_all[:, [0, 1]], F_all[:, [1, 2]], F_all[:, [2, 0]]])
        r_ = (np.linalg.norm(Xinit[e_[:, 0]] - Xinit[e_[:, 1]], axis=1)
              / np.maximum(np.linalg.norm(flat[e_[:, 0]] - flat[e_[:, 1]], axis=1), 1e-9))
        g_ = np.linalg.norm(Xinit[E_st[:, 0]] - Xinit[E_st[:, 1]], axis=1) if len(E_st) else np.zeros(1)
        mesh['carried'] = {'stretch_p99': round(float(np.percentile(r_, 99)), 4), 'stretch_max': round(float(r_.max()), 4),
                           'seam_gap_p99_mm': round(float(np.percentile(g_, 99)), 3), 'seam_gap_max_mm': round(float(g_.max()), 3)}
        # the shape arrived with its seams closed: let the first stage stop once still, as the closing stage does
        if kind == 'continue' and stg and not stg[0][1].get('settle'):
            stg[0][1]['settle'] = {'mm': 0.1, 'frames': 10}
    # the end tapers the solver would stop on, left out with one line (recipe.fit_terminal, 2026-11-01): last, once
    # each stage's pieces, folds, layers and bindings are what it runs with
    taper_out = {}
    if not nedo_installation:
        for _label, cfg in stg:
            taper_out.update(recipe.fit_terminal(cfg, local=local is not None))
    if taper_out:
        rep2 = rep2 + ["  end taper left out on " + ", ".join(f"{k_.replace('|', ' ')} ({w_})"  # i18n-skip: run log
                                                            for k_, w_ in sorted(taper_out.items()))]
    if _fast_live:
        from .core import fast_live as FL
        FL.preflight(spec, cs)
        stg = [(label, FL.configure(cfg)) for label, cfg in stg]
        for _label, cfg in stg:
            FL.validate_config(cfg)
        _resume_gate['solver_contract'] = stg[0][1]['fast_live_contract']
        # Only the fully normalized effective configuration may match a saved state.
        if continue_job and not (redo or new_placed or xinit_from):
            _resume_dir = _build.sibling(d, 'resume')
            _resumed, _resume_note = live_resume.prepare(context, h, continue_job, continue_shown,
                _resume_dir, _resume_gate, job_last_frame)
            if _resumed is not None:
                return _resumed
        rep2 = rep2 + ['AC9 Fast Live: 2 substeps with a correction in each; static body']
    if _native_three and not len(E_st):
        # seams are drawn but not one stitch point could be placed on them: Native 3 plans only stitched surfaces
        # (solver/native_three_automatic.py, no spring, no plan), and a cloth with no stitch is not an error (a flat
        # cloth laid on a table), so it runs the usual Live, the reason said in the report (user 2026-11-22)
        _native_three = False
        cs['native_three'] = False                    # the run reads this later (resident session, frontend)
        cs['native_three_off'] = 'no stitch point on the seams'
        rep2 = rep2 + ['Simulate runs the usual calculation: no stitch point on the seams']
    if _native_three:
        from .core import native_three as N3
        from .solver.native_three_cache import MAX_POINTS as _n3_max
        N3.preflight(spec, cs)
        if len(flat) > _n3_max:
            # its three-batch plan is made only up to this many points (solver/native_three_automatic.py); past it
            # every Live failed at stage 1 with a Python error. Stop before anything runs (user 2026-11-22: stop,
            # not the slower usual Live)
            raise MSG.error(ValueError, "Too many points for Simulate: {0} (up to {1}). Make Particle Distance coarser", len(flat), _n3_max)
        stg = [(label, N3.configure(cfg)) for label, cfg in stg]
        if live and resident_live(context):
            # the kept Live model (Fast Simulation Start): every candidate seam hinge is a row from the start and the start shape only
            # switches rows on, so a kept model fits the next start shape (solver/newton_vbd.py hstar_rows; T-shirt
            # frame 120 against the usual rows: p99 2.5 mm, max 5.3 mm)
            stg = [(label, dict(cfg, hstar_rows=True)) for label, cfg in stg]
        _resume_note = 'Simulate restarts from the shown shape; velocity and contact history are reset'
        rep2 = rep2 + [_resume_note]
    if nedo_installation:
        from dataclasses import replace
        from . import nedo
        presets.configure_nedo_materials(stg, spec, names, h, cs)
        fold_keys = {key for _label, cfg in stg for key in cfg.get('fold_deg') or ()}
        fold_lines = {}
        if fold_keys or nedo_live:
            line_ids = np.concatenate([pat[f'Lf{i}'] for i in range(len(names))])
            hinge_lines = set()
            if nedo_live:
                edges = F_all[:, ((0, 1), (1, 2), (2, 0))].reshape(-1, 2)
                edges, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
                a, b = line_ids[edges[counts == 2]].T
                hinge_lines = set(a[a == b])
            for i, row in enumerate(pat['fold_meta']):
                key = '|'.join(row.split('|')[:2])
                if key in fold_keys or i in hinge_lines:
                    fold_lines[key] = np.flatnonzero(line_ids == i)
        run_mesh, stitch_seams, seams_off = arrays, pat['stitch_seam'], None
        if nedo_live:
            from .nedo_live import stitch_candidates

            for _label, cfg in stg:
                # These are Newton's interactive drives. NeDO owns its own controls.
                for key in ('live', 'sew_first', 'untangle_free', 'deep_push'):
                    cfg.pop(key, None)
                cfg['frames'] = 0
            rows, stitch_seams = stitch_candidates(pat)
            pairs = np.asarray(offs)[rows[:, (0, 2)]] + rows[:, (1, 3)]
            run_mesh = replace(arrays, stitches=pairs)
            seams_off = [str(sm['id']) for sm in spec['seams'] if not sm.get('enabled', True)]
        run = nedo.NedoRun(nedo_installation, run_mesh, stg, body=props.body, obstacles=cols,
                           obstacle_meshes=obst_g, floor=props.floor,
                           depsgraph=context.evaluated_depsgraph_get(), stitch_seams=stitch_seams,
                           fold_lines=fold_lines, local=nedo_local, seams_off=seams_off)
        stg = run.stages
    for k, (label, cfg) in enumerate(stg):
        sd = os.path.join(d, f"s{k + 1}")
        os.makedirs(sd, exist_ok=True)
        json.dump(cfg, open(os.path.join(sd, 'config.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    from .core import build_id as BID
    # which build wrote this run: a tester's folder is read against the right code (a run sent as one version came
    # from a release older, and was looked for in the wrong one)
    info = {'dir': d, 'kind': kind, 'addon': BID.info(), 'mirror_pairs': [[names[a], names[b]] for a, b in mpairs], 'colliders': [ob.name for ob in cols] + (['(floor)'] if props.floor else []) + [n_ for n_, _c, _t in obst_g], 'stages': [s[0] for s in stg], 'names': names, 'rings': rings, **({'no_support': True} if no_support else {}), **({'start_plan': start_plan} if start_plan else {}),
            'verts': int(len(flat)), 'tris': int(len(F_all)), 'stitches': int(len(E_st)),
            'prep_s': round(time.time() - t0, 2), 'report': rep + rep2,
            'settings': cs, 'solver_env': presets.solver_env(cs, kind), 'mesh': mesh, 'taper_left_out': taper_out}
    if fab_map or fab_notes:
        info['fabric'] = {'pieces': fab_map, 'notes': fab_notes}
    if layer_reach:
        info['layer_reach'] = layer_reach
    if pf_info is not None:
        # where in its Phase Sim's plan this job starts (a later Phase Sim from one of its frames finds its place)
        info['phase_from'], info['plan_stages'] = pf_info, plan
    if _resume_note:
        info['state_resume'] = {'status': 'rebuilt', 'reason': _resume_note}
    json.dump(info, open(os.path.join(d, 'job.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if _resume_gate is not None:
        live_resume.write_gate(d, _resume_gate)
    if not for_build:     # a build's folder is temporary and never a result (about 0.02 s of each build ahead)
        open(os.path.join(d, 'ac9_spec.json'), 'w', encoding='utf-8').write(S.dumps(_build.source_spec()))  # what a
        #   later pattern edit is carried from (draft_tool.carry_to_3d, _carry_pending)
    what = S.run_name({'continue': 'CONTINUE', 'live': 'LIVE'}.get(kind, 'START'))
    log(context, d, 'start', f"{what}: {len(names)} pieces, mesh {h_now:.1f} mm, {len(flat)} vertices, "
                             f"{len(stg)} stage(s), {BID.line()}", job=d, mesh=mesh, addon=info['addon'])
    if fab_notes:
        log(context, d, 'fabric', "; ".join(n_[len('fabric: '):] if n_.startswith('fabric: ') else n_
                                           for n_ in fab_notes), pieces=fab_map)
    for n_, r_, t_ in layer_short(layer_reach):
        log(context, d, 'layers', layer_short_line(n_, r_, t_), piece=n_, reached=r_, vertices=t_)
    if cs.get('plan'):
        log(context, d, 'roles', roles.plan_line(cs['plan']), ask=cs['plan'].get('ask'))
    if cs.get('laid'):
        log(context, d, 'lay', f"{', '.join(cs['laid'])}: sewn after the body, laid on its sewn edge "
                               f"(where it lands: the stage's run log)", pieces=cs['laid'])
    if kind in ('live', 'local'):
        edge_ = [pc['name'] for pc in store.get(context)[0]['pieces'] if pc['name'] in names
                 and roles.start_of(pc) == 'edge' and not _laid(spec, pc['name'])]
        if edge_:
            log(context, d, 'lay', f"{', '.join(edge_)}: On Edge starts from its adjusted shape in Simulate "
                                   f"(Band on Edge lays it first)", pieces=edge_)
    if cs.get('lay_skipped'):
        log(context, d, 'lay', "; ".join(f"{n}: {w}" for n, w in cs['lay_skipped'].items()),
            pieces=list(cs['lay_skipped']), level='warn')
    # a hint, not a stop (user 2026-10-08): a piece meshed so finely that one substep's iterations cannot carry a
    # pull across it (iterations x h < L / 8, L the piece's flat diagonal; r2/r3: the jacket body, about 500 mm
    # across, dressed at 2 mm crumpled (L / (20 h) = 12), at 4 mm did not (6)).
    # Only for a Dress from the pattern; a Continue starts from a shape and moves little
    if kind != 'continue' and kind != 'live' and stg:
        it_ = int(stg[0][1].get('iterations', 10))
        hp_ = pat['h_by_piece'] if 'h_by_piece' in pat else np.full(len(names), float(h))
        tight = []
        for i_, n_ in enumerate(names):
            V_ = pat[f"V{i_}"]
            L_ = float(np.linalg.norm(V_.max(0) - V_.min(0)))
            if float(hp_[i_]) * it_ * 8 < L_:
                tight.append(f"{n_} ({L_:.0f} mm at {float(hp_[i_]):g} mm)")
        if tight:
            log(context, d, 'hint', "dressing straight at this mesh may be outside the tested range for "
                                    + ", ".join(tight[:4]) + (" ..." if len(tight) > 4 else "")
                                    + ": if the cloth crumples, dress coarser and Simulate at this mesh",
                pieces=tight, iterations=it_)
    if mesh.get('by_piece_mm'):
        log(context, d, 'mesh', "own mesh: " + ", ".join(f"{n_} {v_:g} mm" for n_, v_ in mesh['by_piece_mm'].items())
            + f" (the rest {float(h):g} mm)", by_piece_mm=mesh['by_piece_mm'])
    if changed:
        c_ = mesh['carried']
        log(context, d, 'mesh', f"mesh {from_h:.1f} -> {h_now:.1f} mm: the shape carried over (stretch max "
                                f"{c_['stretch_max']:.3f}, seam gap max {c_['seam_gap_max_mm']:.1f} mm); the first "
                                f"stage stops once still", **mesh)
    if nedo_installation:
        info['solver'] = {'name': 'NeDO', 'version': nedo.SUPPORTED_VERSION,
                          'backend': nedo_installation.backend_name}
        return info, arrays, run
    return info, (flat, F_all, fp, Xinit, E_st)


# ---------------------------------------------------------------- the garment object

# what the add-on puts on the garment object: taken off when its mesh is replaced (a new run's mesh is not the one
# they were made for); a person's own modifiers, parent, collection and transform's parent stay (Fable review
# 2026-10-20 §1)
ADDON_PROPS = ('ac9_job', 'ac9_job_missing', RESET_PROP, FROM_FRAME_PROP, 'ac9_edit_frame', 'ac9_measure', 'ac9_measure_geo',
               'ac9_job_recovery', 'ac9_job_generation', 'ac9_problems')
PAUSED_PROP = 'ac9_paused_modifiers'


def _addon_modifier(m):
    return m.type == 'MESH_CACHE' or m.name in (HIDE_MOD, THICK_MOD)


def _clean_garment(ob, *, keep_transform=False):
    for m in [m for m in ob.modifiers if _addon_modifier(m)]:
        ob.modifiers.remove(m)
    for g in (HIDE_GROUP, THICK_VG, THICK_SHELL, THICK_RIM, ANOMALY_GROUP):
        vg = ob.vertex_groups.get(g)
        if vg is not None:
            ob.vertex_groups.remove(vg)
    for k in ADDON_PROPS:
        ob.pop(k, None)
    # the solver's positions are world positions and the drape cache writes them as the mesh's: the garment's world
    # transform is the identity (a contract, Fable review 2026-10-20 §1; a parent at rest, e.g. an armature, is fine)
    if not keep_transform and ob.matrix_world != Matrix.Identity(4):
        ob.matrix_world = Matrix.Identity(4)


def layer_short(reach):
    """[(piece, reached, vertices)]: the pieces whose Layer reaches none or few of their vertices (info 'layer_reach')."""
    from .solver import layer_reach as LR
    return LR.short(reach or {})


def layer_short_line(piece, reached, total):
    """The run log's and the status line's words for a piece whose Layer reaches none or few of its vertices."""
    if reached == 0:
        return tx("Layer has no effect on {0}: all {1} of its vertices are next to a seam joining it to another layer "
                  "(there the usual contact holds)", piece, total)
    return tx("Layer reaches {1} of {2} vertices of {0}: the rest are next to a seam joining it to another layer "
              "(there the usual contact holds)", piece, reached, total)


def mark_layer_short(ob, reach, F, fp, names):
    """Problems 'layer': the pieces whose Layer reaches none or few of their vertices, red on the garment."""
    from . import diagnose as DG
    short_ = layer_short(reach)
    if not short_:
        DG.clear(ob, 'layer')
        return
    idx = [names.index(n_) for n_, _r, _t in short_ if n_ in names]
    vs = np.unique(np.asarray(F)[np.isin(np.asarray(fp), idx)]).tolist()
    DG.mark(ob, 'layer', vs, "Layer has no effect: " + ", ".join(n_ for n_, _r, _t in short_),
            detail=", ".join(f"{n_} {r_}/{t_}" for n_, r_, t_ in short_))


def garment_object(context, name, flat, F, fp, X_mm, names, *, editing_basis=None, preserve_mesh_settings=False):
    """The dressed garment with a new mesh. The object is kept when it is there (user 2026-10-20: a person's
    modifiers, parent, user collections and materials stay; legacy scene-root results use the AC9 results collection.
    The add-on's modifiers and properties go, _clean_garment). Its
    slots: the pieces' looks (look_apply), or -- a garment without looks -- the old mesh's materials, all faces on the
    first (user 2026-10-21, b-3)."""
    from . import look_apply as LA
    from . import control_basis as CB
    spec = store.get(context)[0]
    existing = garment(spec, context)
    managed = spec is not None and (name == garment_name(spec) or existing is not None and name == existing.name)
    previous = existing if managed else bpy.data.objects.get(name)
    previous_basis = CB.basis(previous, context)
    keep_layout = False
    if preserve_mesh_settings and previous is not None and previous.type == 'MESH':
        from . import garment_view as GV, mesh_correspondence as MC
        layout = MC.material_index(previous)
        keep_layout = (previous.data.shape_keys is None and layout is not None
                       and GV.layouts_match(layout, flat, F, fp, names))
    if keep_layout:
        me = previous.data.copy()
        me.vertices.foreach_set('co', np.asarray(X_mm * 0.001, np.float32).ravel())
        me.update()
    else:
        me = bpy.data.meshes.new(name)
        me.from_pydata((X_mm * 0.001).tolist(), [], F.tolist())
        me.update()
        me.shade_smooth()
        uv = me.uv_layers.new(name='UVMap')
        lv = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get('vertex_index', lv)
        uv.data.foreach_set('uv', (flat[lv] / 1000.0).astype(np.float32).ravel())
        a = me.attributes.new('ac9_piece', 'INT', 'FACE')
        a.data.foreach_set('value', fp.astype(np.int32))
    ob = previous
    mats = []
    if ob is not None and ob.type == 'MESH':
        old = ob.data
        mats = list(old.materials)
        ob.data = me
        if old.users == 0:
            bpy.data.meshes.remove(old)
        _clean_garment(ob, keep_transform=preserve_mesh_settings)
    else:
        if ob is not None:                             # another kind of object took the name
            bpy.data.objects.remove(ob)
        ob = bpy.data.objects.new(name, me)
        context.scene.collection.objects.link(ob)
    ob['ac9_piece_names'] = json.dumps(names, ensure_ascii=False)
    if managed:
        text = store.text(context)
        if text is not None:
            ob['ac9_garment_spec'] = text
            me['ac9_material_owner'] = text
        from .core import material_frame as MF
        me['ac9_material_frames'] = json.dumps({p['name']: p.get(MF.KEY) for p in spec['pieces']
                                               if p['name'] in names}, sort_keys=True)
        CB.publish(context, ob, previous_basis if editing_basis is None else editing_basis)
        from . import view_setup
        view_setup.ensure_result(context, ob, spec)
        view_setup.refresh(context)
    if not (spec is not None and LA.apply_garment(ob, spec)) and not keep_layout:
        for m in mats:
            me.materials.append(m)
    if managed:
        from . import display_state
        display_state.apply(context, spec)
    return ob


def pause_modifiers(ob):
    """A person's modifiers off in the viewport while a run writes the garment (user 2026-10-21: switched off, not
    removed; back on at the end, resume_modifiers). Returns how many."""
    names = [m.name for m in ob.modifiers if not _addon_modifier(m) and m.show_viewport]
    for n in names:
        ob.modifiers[n].show_viewport = False
    if names:
        ob[PAUSED_PROP] = json.dumps(names + json.loads(ob.get(PAUSED_PROP, '[]')), ensure_ascii=False)
    return len(names)


def resume_modifiers(ob):
    """The modifiers pause_modifiers switched off, on again. Returns how many."""
    try:
        names = json.loads(ob.get(PAUSED_PROP, '[]')) if ob is not None else []
    except (ReferenceError, ValueError):
        return 0
    n = 0
    for nm in dict.fromkeys(names):
        m = ob.modifiers.get(nm)
        if m is not None and not m.show_viewport:
            m.show_viewport = True
            n += 1
    ob.pop(PAUSED_PROP, None)
    return n


THICK_MOD = THICK_VG = "AC9_Thickness"
THICK_SHELL, THICK_RIM = "AC9_ThicknessShell", "AC9_ThicknessRim"     # written by the Solidify (show_thickness)


THICK_OFFSET = {'INSIDE': -1.0, 'CENTER': 0.0, 'OUTSIDE': 1.0}


def refresh_thickness(context, ob, spec=None):
    """The garment's drawn thickness as the scene says (Overlays > Thickness and its side, user 2026-10-21)."""
    if ob is None or ob.type != 'MESH':
        return None
    props = context.scene.ac9_cloth_sim
    if not props.show_thickness:                 # not under the overlays' switch: it is the mesh, not drawn over it
        hide_thickness(ob)
        return None
    spec = spec if spec is not None else store.get(context)[0]
    return show_thickness(ob, spec, offset=THICK_OFFSET.get(props.thickness_side, -1.0))


def show_thickness(ob, spec, garment_mm=None, offset=-1.0):
    """The cloth drawn with its thickness (2026-10-17, APPROVED "T シャツの衿リブの生地": the rib 1.5 mm, the body 0.5 mm
    by a Solidify, experiments/rib_thick_2026-10-17/add_thickness.py): one Solidify after the drape cache, each piece
    its fabric's thickness_mm (core/fabric.py) through a vertex group; garment_mm for the pieces without one (None =
    none). offset: -1 inside (the default, user 2026-10-21: outside opened grooves at the seams, each side following
    its own normals), 0 centered, 1 outside. The display only: the solver never sees it. Returns {piece: mm}, or None (no thickness: the modifier
    removed)."""
    from .core import fabric as FA
    names = json.loads(ob.get('ac9_piece_names', '[]'))
    t = {n: FA.thickness(FA.resolved(spec, n)) for n in names}
    t = {n: (v if v is not None else float(garment_mm or 0.0)) for n, v in t.items()}
    off = {pc['name'] for pc in spec.get('pieces', []) if pc.get('thickness', True) is False}
    t = {n: (0.0 if n in off else v) for n, v in t.items()}     # a piece set to no thickness (user 2026-10-23)
    tmax = max(t.values(), default=0.0)
    me = ob.data
    pa = me.attributes.get('ac9_piece')
    if tmax <= 0.0 or pa is None:
        hide_thickness(ob)
        return None
    fpc = np.empty(len(me.polygons), np.int64)
    pa.data.foreach_get('value', fpc)
    tf = np.array([t[n] for n in names])[fpc] / tmax            # each face's share of the thickest
    w = np.zeros(len(me.vertices))
    ls = np.empty(len(me.polygons), np.int64)
    me.polygons.foreach_get('loop_total', ls)
    lv = np.empty(len(me.loops), np.int64)
    me.loops.foreach_get('vertex_index', lv)
    np.maximum.at(w, lv, np.repeat(tf, ls))                     # a piece's vertices are its own (seams are stitches)
    vg = ob.vertex_groups.get(THICK_VG) or ob.vertex_groups.new(name=THICK_VG)
    for val in np.unique(w):
        vg.add(np.nonzero(w == val)[0].tolist(), float(val), 'REPLACE')
    m = ob.modifiers.get(THICK_MOD) or ob.modifiers.new(THICK_MOD, 'SOLIDIFY')
    m.thickness = tmax / 1000.0
    m.offset = float(offset)
    m.vertex_group = THICK_VG
    m.thickness_vertex_group = 0.0          # weight 0 = no thickness (a piece without one)
    m.use_even_offset = False         # True multiplies the offset at a sharp crease: a 180-deg fold shot one vertex out 127 mm (0.6 mm set)
    _mark_thickness(ob, m)
    _thickness_last(ob)
    return t


def _mark_thickness(ob, m):
    """The copy and the rim the Solidify adds, marked: they carry the cloth's UV again, and the buttons / zippers
    placed by UV (button_view, zipper_view) leave them out -- on the doubled UV every button fell to the origin
    (user 2026-10-23: they showed only while a run went, the thickness off)."""
    for nm in (THICK_SHELL, THICK_RIM):
        if ob.vertex_groups.get(nm) is None:
            ob.vertex_groups.new(name=nm)
    m.shell_vertex_group = THICK_SHELL
    m.rim_vertex_group = THICK_RIM


def hide_thickness(ob):
    m = ob.modifiers.get(THICK_MOD)
    if m is not None:
        ob.modifiers.remove(m)
    for nm in (THICK_VG, THICK_SHELL, THICK_RIM):
        vg = ob.vertex_groups.get(nm)
        if vg is not None:
            ob.vertex_groups.remove(vg)


def _thickness_last(ob):
    """The add-on's modifiers first, in the order drape cache, Mask, Solidify; a person's after them (the cache
    replaces the positions whole, so an armature before it would do nothing; a Solidify before the cache would not
    find its vertices). Fable review 2026-10-20 §1-B."""
    order = ([m.name for m in ob.modifiers if m.type == 'MESH_CACHE']
             + [m.name for m in ob.modifiers if m.name == HIDE_MOD]
             + [m.name for m in ob.modifiers if m.name == THICK_MOD])
    for k, nm in enumerate(order):
        i = ob.modifiers.find(nm)
        if i != k:
            ob.modifiers.move(i, k)


# The next run's solver process, started when a run ends (sim_latency 2026-10-20): Python, numpy, warp and the patched
# newton imported and the GPU context made while the user looks at the result, about 1.5 s off the next Simulate /
# Continue / Live (solver/run_stages.py --standby). It waits on stdin; it is used only for a run whose interpreter,
# solver environment, compile-time switches (the membrane keys of the first stage's config) and solver files are those
# it was started with, else it is ended and the run starts cold as before. Blender gone = its stdin closed = it ends.
# Env AC9_STANDBY=0 = never (every run starts cold).
_STANDBY = {'proc': None, 'key': None, 'log': None}
_PRELOAD = {'state': 'waiting', 'completed': 0, 'total': 4, 'phase': 'imports'}
_PRELOAD_SESSION = {'path': None, 'proc': None, 'target': None, 'check_at': 0.0, 'pending': None}
_STANDBY_CFG = _preload_config.COMPILE_FIELDS + ('native_three',)
if '_PREPARED' in globals():
    _prepared_end()
_PREPARED = _prepared_candidate.Slot()
_PREPARED_RETIRED = globals().get('_PREPARED_RETIRED', [])
_PREPARED_TARGET = {'key': None, 'attempted': None, 'idle': 0.0}
if '_LIVE_SESSION' in globals():_session_end()
_LIVE_SESSION = None
_LIVE_SESSION_RETIRED = globals().get('_LIVE_SESSION_RETIRED', [])
_SESSION_FOREGROUND = False
_SESSION_WARM_FAILURE = None
_SESSION_PRELOAD_OBSERVED = None
_SESSION_ACQUIRE = None
_SESSION_ACQUIRE_RETIRED = globals().get('_SESSION_ACQUIRE_RETIRED', [])


def _session_invalidate():
    global _SESSION_ACQUIRE
    pending, _SESSION_ACQUIRE = _SESSION_ACQUIRE, None
    if pending is not None:
        pending.cancel()
        _SESSION_ACQUIRE_RETIRED.append(pending)


def _session_pending_collect():
    _SESSION_ACQUIRE_RETIRED[:] = [p for p in _SESSION_ACQUIRE_RETIRED if not p.retired()]
    return bool(_SESSION_ACQUIRE_RETIRED)


def retired_running():
    return _session_pending_collect() or _legacy_retired_running()


def _session_snapshot(context):
    """Blender data only. No existence checks, job reads, GPU query or launch."""
    from . import distribution as runtime
    if runtime.worker_blocked():return None
    props=context.scene.ac9_cloth_sim
    spec=store.get(context)[0]
    if spec is None:return None
    prefs=addon_prefs(context)
    g=garment(spec)
    jobs=[]
    if g is not None:
        path=g.get('ac9_job')
        if path:jobs.append((bpy.path.abspath(str(path),library=g.library),'property'))
        for mod in g.modifiers:
            if mod.type=='MESH_CACHE' and mod.filepath:
                jobs.append((os.path.dirname(bpy.path.abspath(mod.filepath,library=g.library)),'cache'))
    environment=dict(os.environ)
    environment.setdefault('AC9_LIFECYCLE_DIR',_trace_dir())
    return dict(scene=context.scene.session_uid,source=__file__, jobs=jobs,
        pythons=[bpy.path.abspath(p) if p else '' for p in
                 ((prefs.newton_python if prefs else ''),os.environ.get('AC9_CLOTH_SIM_PYTHON',''))],
        executable=sys.executable,bundled=None,modules=list(SOLVER_MODULES),
        environment=environment, runtime=runtime.runtime_environment_snapshot(),
        physical=props.physical_fabric,native=getattr(props,'native_three',False),
        resident=resident_live(),work_dir=bpy.path.abspath(prefs.simulation_work_dir) if prefs and prefs.simulation_work_dir else '',
        temp=bpy.app.tempdir or tempfile.gettempdir())


def _session_acquired():
    """Adopt exactly once; rejected/cancelled workers own their own disposal."""
    global _SESSION_ACQUIRE,_LIVE_SESSION
    pending=_SESSION_ACQUIRE
    if pending is None or not pending.done.is_set():return None
    result=pending.take()
    _SESSION_ACQUIRE=None
    if pending.error is not None:raise pending.error
    if result is not None:
        session=result.get('session')
        if result.get('owned'):
            _LIVE_SESSION=session
        if result['state']=='incompatible':_session_end()
    return result


def _session_request(key,factory):
    global _SESSION_ACQUIRE
    if _session_pending_collect():return False
    if _SESSION_ACQUIRE is None:
        _SESSION_ACQUIRE=_session_acquire.Acquisition(key,factory)
        _SESSION_ACQUIRE.session=_LIVE_SESSION
        _SESSION_ACQUIRE.start()
    return True


def _session_reserve(value):
    global _SESSION_FOREGROUND
    _SESSION_FOREGROUND=bool(value)
    if not value:_session_invalidate()


def _keep_ready_changed(prefs,context):
    if prefs.fast_start:
        standby_wake(context)
    elif _LIVE_SESSION is not None and _LIVE_SESSION.lease is not None and _LIVE_SESSION.lease.poll() is None:
        _LIVE_SESSION.finish_without_reuse()
        standby_end(preserve_native_session=True)
    else:standby_end()


def _session_enabled(context=None):
    return (os.environ.get('AC9_NATIVE_SESSION','1')=='1' and standby_enabled(context)
            and getattr((context or bpy.context).scene.ac9_cloth_sim,'native_three',False))


def _session_collect():
    for session in list(_LIVE_SESSION_RETIRED):
        try:
            if session.cleanup():_LIVE_SESSION_RETIRED.remove(session)
        except (OSError,ValueError):pass
    return .25 if _LIVE_SESSION_RETIRED else None


# An idle session closes in about 0.2 s once its stdin is closed; one still importing does not read it and was waited
# for 5 s before the kill, which held the next run back (2026-11-15: 5.0 s on a Phase Sim press). It holds no job then.
SESSION_CLOSE_S = 1.0


def _session_end():
    global _LIVE_SESSION,_SESSION_PRELOAD_OBSERVED
    _SESSION_PRELOAD_OBSERVED=None
    _session_invalidate()
    session,_LIVE_SESSION=_LIVE_SESSION,None
    if session is None:return
    session.close();_LIVE_SESSION_RETIRED.append(session)
    pending=retire(session.process,[]);pending.grace=SESSION_CLOSE_S;pending.deadline=time.monotonic()+SESSION_CLOSE_S
    if not bpy.app.timers.is_registered(reap_retired):
        bpy.app.timers.register(reap_retired,first_interval=.25,persistent=True)
    if not bpy.app.timers.is_registered(_session_collect):
        bpy.app.timers.register(_session_collect,first_interval=.25,persistent=True)


def _session_get(python,env,cfg):
    from . import distribution as runtime
    if runtime.worker_blocked():
        _session_invalidate();return None
    snapshot=runtime.runtime_environment_snapshot()
    key=('foreground',python,tuple(sorted(env.items())),str(cfg),repr(snapshot))
    pending=_SESSION_ACQUIRE
    # A foreground press waits for the same warm spawn, then validates it
    # against the actual click-time configuration before acquiring its lease.
    if pending is not None:
        try:result=_session_acquired()
        except _session_acquire.GuardDenied as exc:
            _PRELOAD.update(state='failed',completed=0,error=str(exc));return None
        except (OSError,ValueError,RuntimeError) as exc:
            _session_end();raise OSError('Native session acquisition failed') from exc
        if result is None:return None
        if result['state']=='failed':
            _session_end();raise OSError('Native session startup failed')
        if pending.key==key:return result.get('session')
    if _LIVE_SESSION is None and (_STANDBY['proc'] is not None or _PREPARED.candidate is not None):standby_end()
    reap_retired()
    if retired_running():return None
    existing=_LIVE_SESSION
    def acquire():
        effective=runtime.apply_runtime_environment(python,dict(env),snapshot)
        return _session_acquire.acquire((python,effective,cfg),existing,_gpu_free_mb,0)
    _session_request(key,acquire)
    return None


def _session_prepare(context):
    global _SESSION_WARM_FAILURE,_SESSION_PRELOAD_OBSERVED
    if _SESSION_FOREGROUND:return
    if time.time()-_STANDBY.get('used',0.)>=STANDBY_IDLE_S:
        _prepared_end('native_session_idle_timeout')
        _session_end();_PRELOAD.update(state='idle',completed=0);return
    snapshot=_session_snapshot(context)
    if snapshot is None:
        _session_invalidate();_SESSION_PRELOAD_OBSERVED=None
        _PRELOAD.update(state='waiting',completed=0);return
    target=json.dumps(snapshot,sort_keys=True)
    if _SESSION_WARM_FAILURE==target:
        _PRELOAD.update(state='failed',completed=0);return
    pending=_SESSION_ACQUIRE
    if pending is not None and (pending.key!=target or pending.session is not _LIVE_SESSION):
        _session_invalidate();_SESSION_PRELOAD_OBSERVED=None
        _PRELOAD.update(state='loading',completed=0);return
    observed=_SESSION_PRELOAD_OBSERVED
    same=(observed is not None and observed[0] is _LIVE_SESSION and observed[1]==target)
    try:result=_session_acquired()
    except (OSError,ValueError,RuntimeError):
        _SESSION_PRELOAD_OBSERVED=None
        _SESSION_WARM_FAILURE=target;_PRELOAD.update(state='failed',completed=0);return
    if result is not None:
        state='loading' if result['state']=='incompatible' else result['state']
        # A repeated ready receipt is not new preparation. Another producer
        # (the prepared candidate) may own the visible progress in the meantime.
        preserve=(same and observed[2]=='ready' and state=='ready' and _PREPARED.candidate is not None)
        if not preserve:
            _PRELOAD.update(state=state,completed=4 if state=='ready' else 0)
        _SESSION_PRELOAD_OBSERVED=((_LIVE_SESSION,target,state)
            if state in ('ready','gpu_wait','waiting') else None)
        if state=='failed':
            _SESSION_WARM_FAILURE=target;_session_end();return
        if result.get('allow_prepared') and _LIVE_SESSION.lease is None:
            _prepared_automatic(context)
        # A formerly active candidate may just have become ineligible. Its
        # cancelled progress no longer owns the display; retain actual failures.
        if preserve and _PREPARED.candidate is None and _PRELOAD['state']=='loading':
            _PRELOAD.update(state='ready',completed=4)
        return
    if _LIVE_SESSION is None and (_STANDBY['proc'] is not None or _PREPARED.candidate is not None):standby_end()
    if not same:_PRELOAD.update(state='loading',completed=0)
    reap_retired()
    if retired_running():return
    existing=_LIVE_SESSION
    def acquire():
        return _session_acquire.acquire(_session_acquire.warm_args(snapshot),existing,
                                        _gpu_free_mb,STANDBY_MIN_FREE_MB)
    _session_request(target,acquire)


def _prepared_collect():
    for candidate in list(_PREPARED_RETIRED):
        try:
            if candidate.cleanup():_PREPARED_RETIRED.remove(candidate)
        except (OSError, ValueError):
            # Preserve the owner for retry/diagnosis, never broaden the delete.
            continue
    return 0.25 if _PREPARED_RETIRED else None


def _prepared_end(reason='caller', **details):
    candidate = _PREPARED.candidate
    if candidate is not None:
        _trace('prepared_cancel', reason=reason, caller=sys._getframe(1).f_code.co_name,
               child_pid=candidate.process.pid, generation=candidate.generation,
               automatic=getattr(candidate, 'automatic', False),
               age_s=round(time.monotonic()-candidate.created, 6), **details)
    old = _PREPARED.clear()
    _retire_prepared(old)


def _retire_prepared(old):
    if old is not None:
        old.cancel()
    if old is not None and old.process.poll() is None:
        pending = retire(old.process, [str(old.root / 'private')])
        pending.grace = 5.0
        pending.deadline = time.monotonic() + 5.0
        if not bpy.app.timers.is_registered(reap_retired):
            bpy.app.timers.register(reap_retired, first_interval=0.25, persistent=True)


def _prepared_offer(python, env, idx, avatar, config_path, *, positions=None, automatic=False, keep_session=False):
    """Private evaluation entry; automatic scene snapshotting is a separate step."""
    _session_invalidate()
    from . import distribution as runtime
    if runtime.worker_blocked():return False
    env=runtime.runtime_environment(python,env)
    standby_end(preserve_native_session=keep_session)
    reap_retired()
    if retired_running() or AC9_OT_SimDress.running():return False
    try:
        _PREPARED.candidate = _prepared_candidate.Candidate(python, env, idx, avatar, config_path, _PREPARED.generation, positions=positions)
        _PREPARED.candidate.automatic=automatic
        _PREPARED_RETIRED.append(_PREPARED.candidate)
        if not bpy.app.timers.is_registered(_prepared_collect):
            bpy.app.timers.register(_prepared_collect, first_interval=0.25, persistent=True)
        return True
    except (OSError, ValueError, RuntimeError):
        return False


def _prepared_automatic(context):
    """Private read-only forecast from a completed Native3 Live job and frozen mesh.

    This never calls Preparation, flushes edits, migrates a spec or commits a job.
    A fresh click-time Preparation must still prove the complete input identity.
    """
    if os.environ.get('AC9_PREPARED_LIVE', '0') != '1':
        if getattr(_PREPARED.candidate,'automatic',False):
            _prepared_end('automatic_disabled');_PREPARED_TARGET.update(key=None,attempted=None,idle=0.0)
        return False
    props=context.scene.ac9_cloth_sim
    if not standby_enabled(context) or not getattr(props,'native_three',False):
        _prepared_end('mode_disabled');_PREPARED_TARGET.update(key=None,attempted=None,idle=0.0)
        return False
    spec=store.get(context)[0]
    g=garment(spec) if spec else None
    job=job_of(g)
    if g is None or g.mode!='OBJECT' or not frozen(g) or not job or reset_pieces(g):
        _prepared_end('garment_ineligible', garment_present=g is not None,
                      object_mode=getattr(g,'mode',None), frozen=frozen(g),
                      job_present=bool(job), reset_pieces=reset_pieces(g))
        _PREPARED_TARGET.update(key=None,attempted=None,idle=0.0)
        return False
    step='completed_job'
    try:
        with open(os.path.join(job,'job.json'),encoding='utf8') as stream:
            info=json.load(stream)
        cfg_path=os.path.join(job,'s1','config.json')
        with open(cfg_path,encoding='utf8') as stream:
            cfg=json.load(stream)
        with open(os.path.join(job,'s1','run_log.json'),encoding='utf8') as stream:
            completed=json.load(stream)
        if completed.get('error') or not completed.get('frame_s') or job_last_frame(job) is None:
            _prepared_end('incomplete_result', result_error=bool(completed.get('error')),
                          frame_timings=bool(completed.get('frame_s')));return False
        if len(info['stages'])!=1 or not cfg.get('native_three') or not cfg.get('live'):
            _prepared_end('stage_ineligible');return False
        python=newton_python(context)
        if python is None:return False
        env=solver_process_env(python,info.get('solver_env',{}))
        step='shown_shape'
        positions=shown_shape(context,g)
        # Forecast changes only the frozen starting shape. Any other discrepancy
        # is rejected using the entire fresh job at the start boundary.
        step='input_key'
        shape_bytes=np.ascontiguousarray(positions).tobytes()
        spec_bytes=store.text(context).as_string().encode('utf8')
        standby_key=_standby_key(python,env,cfg_path)
        digest=hashlib.sha256(shape_bytes)
        digest.update(str(job).encode('utf8'))
        digest.update(spec_bytes)
        digest.update(repr(standby_key).encode('utf8'))
        key=digest.hexdigest()
        if key!=_PREPARED_TARGET['key']:
            components=dict(shape=hashlib.sha256(shape_bytes).hexdigest(),job=str(job),
                            spec=hashlib.sha256(spec_bytes).hexdigest(),
                            environment=hashlib.sha256(repr(sorted(env.items())).encode('utf8')).hexdigest(),
                            standby=hashlib.sha256(repr(standby_key).encode('utf8')).hexdigest())
            if standby_key is not None:
                components.update(python=standby_key[0],
                                  variant=hashlib.sha256(repr(standby_key[2]).encode('utf8')).hexdigest(),
                                  source_mtime=standby_key[3])
            previous=_PREPARED_TARGET.get('components',{})
            changed=[name for name,value in components.items() if previous.get(name)!=value]
            standby_end('automatic_key_changed', changed=changed, components=components,
                        preserve_native_session=_session_enabled(context))
            _PREPARED_TARGET.update(key=key,components=components,attempted=None,idle=time.monotonic())
        if time.monotonic()-_PREPARED_TARGET['idle']>=STANDBY_IDLE_S:
            _prepared_end('idle_timeout');return True
        candidate=_PREPARED.candidate
        if candidate is not None:
            step='candidate_status'
            row=candidate.status() or {}
            exit_code=candidate.process.poll()
            if exit_code is not None or row.get('phase')=='failed':
                _prepared_end('candidate_failed', exit_code=exit_code, phase=row.get('phase'),
                              worker_reason=row.get('reason'), process_error=getattr(candidate.process,'error',None))
                _PRELOAD.update(state='failed',completed=0)
            else:
                ready=row.get('phase')=='prepared'
                _PRELOAD.update(state='ready' if ready else 'loading',completed=4 if ready else row.get('completed',0),phase='kernels' if ready else row.get('preload_phase','imports'))
            return True
        if _PREPARED_TARGET['attempted']==key:return False
        reap_retired()
        if retired_running():return True
        free=_gpu_free_mb()
        if free is not None and free<STANDBY_MIN_FREE_MB:
            _PRELOAD.update(state='gpu_wait',completed=0);return True
        _PREPARED_TARGET['attempted']=key
        step='offer'
        if not _prepared_offer(python,env,os.path.join(job,'scene.idx.npz'),os.path.join(job,'avatar.npz'),cfg_path,
                               positions=positions,automatic=True,keep_session=_session_enabled(context)):return False
        _trace('prepared_automatic_offered', child_pid=_PREPARED.candidate.process.pid, key=key,
               components=_PREPARED_TARGET.get('components'))
        _PRELOAD.update(state='loading',completed=0,phase='imports')
        return True
    except (OSError,ValueError,KeyError,TypeError) as exc:
        _prepared_end('automatic_exception', step=step, exception=type(exc).__name__, message=str(exc))
        return False


def _standby_key(python, env, cfg1):
    try:
        c = json.load(open(cfg1, encoding='utf-8'))
        sd = os.path.dirname(RUN_STAGES)
        src = [os.path.join(sd, f) for f in os.listdir(sd) if f.endswith('.py')]
        src += [os.path.join(sd, 'newton_patch', f) for f in os.listdir(os.path.join(sd, 'newton_patch'))
                if f.endswith('.py')]
        mt = max(os.path.getmtime(f) for f in src)
    except (OSError, ValueError):
        return None
    return (os.path.normcase(python), tuple(sorted(env.items())), _preload_config.variant_key(c), mt)


def _standby_drop_log():
    if _STANDBY['log'] is not None:
        _STANDBY['log'].close()
        _STANDBY['log'] = None


def standby_end(reason='standby_caller', *, preserve_native_session=False, **details):
    """End the waiting solver process, if any (a file opened, the add-on disabled, a run it does not fit)."""
    _prepared_end(reason, standby_caller=sys._getframe(1).f_code.co_name, **details)
    if not preserve_native_session:_session_end()
    p, _STANDBY['proc'], _STANDBY['key'] = _STANDBY['proc'], None, None
    if p is not None and p.poll() is None:
        try:
            p.stdin.close()             # end of input: it ends by itself
        except OSError:
            pass
        # A compile may not read stdin yet. Reuse the nonblocking process owner.
        stop = retire(p, [])
        stop.deadline = time.monotonic() + 5.0
        if not bpy.app.timers.is_registered(reap_retired):
            bpy.app.timers.register(reap_retired, first_interval=0.25, persistent=True)
    _standby_drop_log()
    _PRELOAD_SESSION.update(path=None, proc=None, pending=None)
    _PRELOAD.update(state='idle', completed=0)


def standby_enabled(context=None):
    """NeDO has no standby, resident or prepared worker."""
    return False


def _standby_start(python, env, cfg1):
    from . import distribution as runtime
    if runtime.worker_blocked():return
    _trace('standby_start_begin')
    standby_end()
    if not python or not standby_enabled():
        return
    env=runtime.runtime_environment(python,env)
    from .solver.runtime_guard import before_launch
    try:before_launch(env)
    except RuntimeError:return
    try:
        with open(cfg1, encoding='utf8') as stream:
            cfg1 = _preload_config.materialize(_preload_config.snapshot(json.load(stream)))
    except (OSError, ValueError):
        _PRELOAD.update(state='failed', completed=0, error='Could not snapshot preload configuration')
        return
    if retired_running():
        # Do not compile two variants concurrently while the old child is retiring.
        _PRELOAD_SESSION['pending'] = (python, env, cfg1)
        _PRELOAD.update(state='loading', completed=0, phase='imports')
        return
    free = _gpu_free_mb()
    if free is not None and free < STANDBY_MIN_FREE_MB:     # the GPU nearly full: the next run starts cold
        _PRELOAD.update(state='gpu_wait', completed=0)
        return
    key = _standby_key(python, env, cfg1)
    if key is None:
        return
    try:
        status_path = os.path.join(tempfile.gettempdir(), f'ac9_preload_{uuid.uuid4().hex}.json')
        child_env = dict(env, AC9_PRELOAD_STATUS=status_path)
        _PRELOAD_SESSION.update(path=status_path, proc=None)
        _PRELOAD.update(state='loading', completed=0, phase='imports', error='')
        lf = open(os.path.join(tempfile.gettempdir(), f'ac9_cloth_sim_standby_{os.getpid()}.txt'), 'w',
                  encoding='utf-8')
        _STANDBY['proc'] = _prepared_candidate.OwnedProcess([python, RUN_STAGES, '--standby', cfg1], stdin=subprocess.PIPE,
                                            stdout=lf, stderr=subprocess.STDOUT, env=child_env, text=True,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        _trace('standby_spawned', child_pid=_STANDBY['proc'].pid)
        _STANDBY['key'], _STANDBY['log'] = key, lf
        _PRELOAD_SESSION['proc'] = _STANDBY['proc']
        _STANDBY['used'] = time.time()
        if not bpy.app.timers.is_registered(_standby_idle):
            bpy.app.timers.register(_standby_idle, first_interval=60.0, persistent=True)
    except OSError as exc:
        _STANDBY['proc'] = None
        _standby_drop_log()
        _PRELOAD.update(state='failed', completed=0, error=str(exc))


# Woken ahead of a run as well (user 2026-10-27, DECISIONS cloth-sim-work-screen-layout-2026-10-27; Fable
# REVIEW_fable_standby_and_sync_switch_ux_2026-10-27 A): a file with a pattern and a body opened, a pattern edit, a
# Place -- else the first run after opening Blender or a file always started cold (5-8 s). Not when Blender starts (a
# file without a pattern holds no GPU memory for it). It ends after STANDBY_IDLE_S without a run or a wake, and is
# not started while the GPU has less than STANDBY_MIN_FREE_MB free (both values a guess, the review's).
STANDBY_IDLE_S = 900.0
STANDBY_MIN_FREE_MB = 1024
_GPU_FREE = {'t': -1e9, 'mb': None}


def _gpu_free_mb():
    """Free memory (MB) of the first GPU by nvidia-smi (about 50 ms), kept 60 s; None when it cannot be read."""
    if time.time() - _GPU_FREE['t'] < 60.0:
        return _GPU_FREE['mb']
    mb = None
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=3,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        mb = float(r.stdout.split()[0]) if r.returncode == 0 and r.stdout.split() else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    _GPU_FREE.update(t=time.time(), mb=mb)
    return mb


def _standby_idle():
    p = _STANDBY['proc']
    if p is None or p.poll() is not None:
        return None                                  # nothing waiting: the timer stops (started again with it)
    if time.time() - _STANDBY.get('used', 0.0) >= STANDBY_IDLE_S:
        standby_end()
        return None
    return 60.0


def _wake_args(context):
    """(python, env, first stage config) to start the waiting process with before any run, or None: a pattern
    and a solver Python. The config and the environment of the garment's last simulated result (the next
    run's membrane is the same unless the fabric changed); with no result, the membrane a Dress gives (core/recipe.py
    physical), written to the temporary folder. A guess that does not fit only means the run starts cold."""
    props = context.scene.ac9_cloth_sim
    spec = store.get(context)[0]
    if spec is None:
        return None
    python = newton_python(context)
    if python is None:
        return None
    g = garment(spec)
    job = job_of(g)
    if job:
        from .draft_tool import _simulated_root
        job = _simulated_root(job)
    cfg1 = os.path.join(job, 's1', 'config.json') if job else None
    previous = {}
    if cfg1 and os.path.exists(cfg1):
        try:
            senv = json.load(open(os.path.join(job, 'job.json'), encoding='utf-8')).get('solver_env', {})
        except (OSError, ValueError):
            senv = {}
        with open(cfg1, encoding='utf-8') as stream:
            previous = json.load(stream)
        # A saved run may describe the old fabric mode. Never advertise that variant
        # as ready after the user switches the current mode.
    else:
        senv = {}
        cfg1 = None
    try:
        variant = _preload_config.choose(previous, props.physical_fabric, getattr(props, 'native_three', False))
        cfg1 = _preload_config.materialize(variant)
    except (OSError, ValueError):
        return None
    return python, solver_process_env(python, senv), cfg1


def standby_wake(context=None):
    """Start the waiting process soon if there is none (a file opened, a pattern edit, a Place): on a timer, so the
    edit returns first (the GPU check and the start take about 0.1 s)."""
    global _SESSION_WARM_FAILURE
    _SESSION_WARM_FAILURE=None
    if not standby_enabled(context):
        return
    _ensure_preload_timer()
    _STANDBY['used'] = time.time()
    p = _STANDBY['proc']
    if AC9_OT_SimDress.running() or bpy.app.timers.is_registered(_wake_now):
        return
    bpy.app.timers.register(_wake_now, first_interval=0.5)


def _ensure_preload_timer():
    if not bpy.app.timers.is_registered(_preload_tick):
        bpy.app.timers.register(_preload_tick, first_interval=0.25, persistent=True)


# The status of the last run that ended well, whole and short. The Run panel shows the short one while the status
# is still that run's (any other message replaces dress_status and no longer matches). Not kept in the file: after
# a reload the whole status shows, as before.
_status_brief = {'full': None, 'brief': None}


def status_brief(status, props=None):
    """The short form of status when it is the last finished run's and differs from it, else None (the scene's copy
    after the file is opened again)."""
    if props is not None and status == props.dress_status:
        return MSG.status(props, brief=True)
    return None


def run_preparing():
    """NeDO prepares the cloth before its modal starts."""
    return None


def run_kernels_built():
    return 0


def solver_preload_status():
    """Cached only: panel draw performs no disk/GPU/process/config work."""
    return _PRELOAD


_PRELOAD_DRAWN = {'key': None}


def _redraw_preload_if_changed():
    """Redraw the views that show the preload row (ui.draw_solver_preload) only when what it shows changed. Tagging
    every 3D view and Properties editor on each 0.25 s tick redrew them about 8 times a second even in a file with no
    garment and nothing shown (measured 2026-12-01 in a GUI Blender over 15 idle s: 0 redraws without the add-on,
    119 with it), which costs a whole viewport draw each time in a heavy scene."""
    key = (tuple(sorted((k, str(v)) for k, v in _PRELOAD.items())), id(_LIVE_SESSION), _PREPARED.candidate is not None)
    if key == _PRELOAD_DRAWN['key']:
        return
    _PRELOAD_DRAWN['key'] = key
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type in ('VIEW_3D', 'PROPERTIES'):
                area.tag_redraw()


def _preload_tick():
    try:
        if _session_enabled():
            if time.monotonic()>=_PRELOAD_SESSION['check_at']:
                _PRELOAD_SESSION['check_at']=time.monotonic()+2.
                if not AC9_OT_SimDress.running():_session_prepare(bpy.context)
            _redraw_preload_if_changed()
            return .25
        _session_invalidate()
        if _LIVE_SESSION is not None:
            if _LIVE_SESSION.lease is not None and _LIVE_SESSION.lease.poll() is None:
                _LIVE_SESSION.finish_without_reuse()
            else:_session_end()
        pending = _PRELOAD_SESSION['pending']
        if pending and standby_enabled() and not AC9_OT_SimDress.running():
            reap_retired()
            if not retired_running():
                _PRELOAD_SESSION['pending'] = None
                _standby_start(*pending)
        p = _PRELOAD_SESSION['proc']
        path = _PRELOAD_SESSION['path']
        if p is not None:
            row = _preload_status.read(path) if path else None
            if row is not None:
                _PRELOAD.update(row)
            if p.poll() is not None and not AC9_OT_SimDress.running():
                _PRELOAD.update(state='failed', completed=0)
        # Check compatibility away from draw(), at most once every two seconds.
        if time.monotonic() >= _PRELOAD_SESSION['check_at']:
            _PRELOAD_SESSION['check_at'] = time.monotonic() + 2.0
            if not standby_enabled():
                if getattr(_PREPARED.candidate,'automatic',False):
                    _prepared_end();_PREPARED_TARGET.update(key=None,attempted=None,idle=0.0)
                if _STANDBY['proc'] is not None:
                    standby_end()
                _PRELOAD.update(state='disabled', completed=0)
            elif not AC9_OT_SimDress.running():
                if _prepared_automatic(bpy.context):
                    return 0.25
                args = _wake_args(bpy.context)
                target = _standby_key(*args) if args else None
                old_target = _PRELOAD_SESSION['target']
                _PRELOAD_SESSION['target'] = target
                if target is None:
                    if _STANDBY['proc'] is not None:
                        standby_end()
                    _PRELOAD.update(state='waiting', completed=0)
                elif target != old_target or _PRELOAD['state'] == 'disabled':
                    _PRELOAD_SESSION['path'] = None
                    _PRELOAD.update(state='loading', completed=0, phase='imports')
                    standby_wake()
        _redraw_preload_if_changed()
    except Exception as exc:
        _PRELOAD.update(state='failed', completed=0, error=str(exc))
    return 0.25


def _wake_now():
    try:
        if _session_enabled():
            if not AC9_OT_SimDress.running():_session_prepare(bpy.context)
            return None
        if not AC9_OT_SimDress.running() and _prepared_automatic(bpy.context):
            return None
        if _PREPARED.candidate is not None:
            return None
        p = _STANDBY['proc']
        if AC9_OT_SimDress.running():
            return None
        args = _wake_args(bpy.context)
        if args is not None:
            key = _standby_key(*args)
            _PRELOAD_SESSION['target'] = key
            if p is not None and p.poll() is None and _STANDBY['key'] == key:
                return None
            _standby_start(*args)
    except Exception as exc:
        _PRELOAD.update(state='failed', completed=0, error=str(exc))
    return None


@bpy.app.handlers.persistent
def _wake_on_load(*_args):
    standby_wake()


def _standby_take(python, env, cfg1):
    """The waiting process if it is alive and fits this run, else None (and it is ended)."""
    from . import distribution as runtime
    if runtime.worker_blocked():return None
    from .solver.runtime_guard import before_launch
    try:before_launch(env)
    except RuntimeError:return None
    if not standby_enabled():
        standby_end()
        return None
    p = _STANDBY['proc']
    _trace('standby_take_begin', child_pid=p.pid if p else None)
    status_path = _PRELOAD_SESSION.get('path')
    status = _preload_status.read(status_path) if status_path else None
    if (p is None or p.poll() is not None or (status and status.get('state') == 'failed')
            or _STANDBY['key'] != _standby_key(python, env, cfg1)):
        standby_end()
        return None
    _STANDBY['proc'], _STANDBY['key'] = None, None
    _standby_drop_log()
    _trace('standby_taken', child_pid=p.pid)
    return p


def stop_solver(proc, stage_dirs, timeout=60):
    """Stop the running solver as Esc does: a stop file in every stage not yet ended (one pressed as a stage hands
    over would otherwise reach a stage that never looks at it), then wait; killed if it does not end."""
    _trace('stop_requested', child_pid=proc.pid)
    for sd in stage_dirs:
        try:
            open(os.path.join(sd, 'stop'), 'w').close()
            _trace('stop_file_created', stage=sd, child_pid=proc.pid)
        except OSError:
            pass
    try:
        proc.wait(timeout=timeout)
        _trace('child_exited', child_pid=proc.pid, code=proc.returncode)
    except subprocess.TimeoutExpired:
        _trace('stop_timeout', child_pid=proc.pid, timeout=timeout)
        proc.kill()
        _trace('kill_sent', child_pid=proc.pid)
        proc.wait()
        _trace('child_exited', child_pid=proc.pid, code=proc.returncode)


@bpy.app.handlers.persistent
def _drop_missing_cache(*_):
    """After an undo: a garment's Mesh Cache whose file is gone (Delete Frames, Keep Simulate Frames off, the frames of another
    garment dropped) comes back with the step before it; it is taken off, the mesh under it is the shape it showed
    last (design review 10/22)."""
    for ob in bpy.data.objects:
        if ob.type != 'MESH' or not ob.name.startswith(GARMENT_PREFIX):
            continue
        for m in [m for m in ob.modifiers if m.type == 'MESH_CACHE']:
            if m.filepath and not os.path.exists(bpy.path.abspath(m.filepath)):
                ob.modifiers.remove(m)
        # back to a result whose folder was deleted since as an old run: the garment goes on from its own shape at
        # the next run, as a .blend opened without its folder does (job_or_from_mesh)
        if (ob.is_editable and ob.get('ac9_job') and ob.get('ac9_piece_names') and not ob.get(JOB_MISSING_PROP)
                and job_of(ob) is None):
            ob[JOB_MISSING_PROP] = str(ob.get('ac9_job'))


def _rel(path):
    """A path next to the saved .blend as '//...' (Blender's relative form): the .blend and its job folder copied
    together to another PC still find each other (user 2026-10-23). Absolute when the file is not saved or the path
    is on another drive."""
    if not bpy.data.filepath:
        return path
    try:
        return bpy.path.relpath(path)
    except ValueError:
        return path


def job_from_mesh(context, g, was=None, *, directory=None):
    """A job made from the dressed garment in the .blend (its vertices are the result's last shape, _finish), for a
    .blend whose job folder is not there -- copied alone to another PC (user 2026-10-23: the last shape is the
    .blend's, the frames are the folder's). Continue / Live / Simulate go on from it as from a carried edit
    (draft_tool.carry_to_3d): the frames before it and the last stage's solver config are not in it. Returns the
    folder, or None when the garment is not one Dress made (no piece attribute / names)."""
    from . import mesh_correspondence as MC
    from . import control_basis as CB
    index = MC.material_index(g)
    if index is None:
        return None
    me = g.data
    names, F, fp, offs, flat = (index[k] for k in ('names', 'F', 'fp', 'offs', 'flat'))
    n_v = len(me.vertices)
    X = np.empty(n_v * 3, np.float32)
    me.vertices.foreach_get('co', X)
    X = X.reshape(-1, 3).astype(np.float64) * 1000.0
    d = directory
    # next to the .blend; where that cannot be written (a shared or read-only folder), the system temp folder
    if d is None:
        for base in ([os.path.dirname(bpy.data.filepath)] if bpy.data.filepath else []) + [tempfile.gettempdir()]:
            try:
                # Never overwrite a folder another .blend or Undo step still reads.
                parent = os.path.join(base, "AC9_ClothSim_jobs")
                os.makedirs(parent, exist_ok=True)
                d = tempfile.mkdtemp(prefix=time.strftime("%Y%m%d_%H%M%S") + "_blend_", dir=parent)
                break
            except OSError:
                continue
    if d is None:
        return None
    spec = store.get(context)[0]
    # the stitches are not in the mesh: taken from the pattern meshed now when it is the garment's mesh (same pieces,
    # same vertices), else left out -- a reader that needs them says so (result_reference.stitches), not "no seams"
    extra = _stitches_from_pattern(context, spec, names, offs, flat)
    from . import result_reference as RR
    from .core import transfer as TR
    pat = RR.pattern_from_index({'offs': offs, 'flat': flat, 'F': F}, names)
    # the pattern it was dressed with is not here: the current one, with each piece edited since laid back on the
    # garment's mesh, so the carry at the next press (or Update 3D) takes the edits to the garment as it does on the
    # PC they were made on, instead of the garment starting silently from its old mesh (user 2026-11-15, DECISIONS
    # cloth-sim-unsynced-blend-from-mesh-2026-11-15)
    laid = failed = []
    from . import blend_record as BR
    kept = BR.dressed_spec_text(g)
    if kept is not None:
        # the pattern the garment was dressed with, kept in the .blend (user 2026-11-22): the edits made since are
        # carried from it at the next press as on the PC they were made on, none guessed from the mesh
        try:
            dressed = S.loads(kept)
            if spec is not None:                   # the pieces whose cloth was edited since (said at the carry)
                from .core import fold_hand as FH
                was_ = {q['name']: FH.shape_only(q) for q in dressed['pieces']}
                laid = [pc['name'] for pc in map(FH.shape_only, spec['pieces']) if pc['name'] in names
                        and pc['name'] in was_ and any(pc.get(k) != was_[pc['name']].get(k)
                                                       for k in ('edges', 'internals'))]
        except Exception as e_:                                # noqa: BLE001 -- then made from the mesh, as before
            print("AC9 Cloth Sim: the pattern kept in the .blend could not be read:", e_)
            kept = None
    if kept is not None:
        pass
    elif spec is not None:
        try:
            dressed, laid, failed = TR.dressed_spec_from_mesh(spec, pat, {'offs': offs, 'flat': flat, 'F': F, 'fp': fp})
        except Exception as e_:                                # noqa: BLE001 -- the folder is made with the current one
            print("AC9 Cloth Sim: the pattern the garment was dressed with was not made from its mesh:", e_)
            dressed = spec
        if laid or failed:
            print("AC9 Cloth Sim: pattern edited after the garment was dressed:", laid, "not carried:", failed)
    RR.write_result(d, 'from the .blend', names, offs, F, fp, flat, X,
                    S.dumps(dressed) if kept is not None or spec is not None else None,
                    pattern=pat, stitches=extra.get('E_st'), seams=extra.get('E_seam'),
                    info={'from': was, 'edited_since': laid, 'edited_not_carried': failed})
    if directory is None:
        g['ac9_job'] = d
        g.pop(JOB_MISSING_PROP, None)
        BR.note(g, d)
    return d


def _stitches_from_pattern(context, spec, names, offs, flat, tol_mm=0.05):
    """{'E_st', 'E_seam'} for a result folder made from the garment's mesh (job_from_mesh). The stitches are not in
    the mesh: the pattern is meshed now (the garment's pieces switched on, at the scene's particle distance) and each
    stitch's two points found on the garment's flat layout by position (the UV keeps it to about 1e-4 mm), so a mesh
    made by another mesher version, a vertex more or less, still gives them. {} -- the folder then knows no stitches
    (result_reference.stitches), which a reader says -- when a seam would lose any of its stitches: the pattern
    edited since, another particle distance, or it cannot be meshed. Seams between pieces both switched off are not
    asked for (not in the garment)."""
    if spec is None:
        return {}
    try:
        sp = S.loads(S.dumps(spec))
        for pc in sp['pieces']:
            if pc['name'] in names:
                pc['enabled'] = True
        pat, _ = _build_cached(sp, context.scene.ac9_cloth_sim.mesh_size)
        pn = [str(n) for n in pat['names']]
        ends = list(offs) + [len(flat)]
        st = np.asarray(pat['stitch']).reshape(-1, 4)
        seam = np.asarray(pat['stitch_seam']) if 'stitch_seam' in pat else None
        keep = np.array([pn[int(a)] in names and pn[int(b)] in names for a, b in st[:, [0, 2]]], bool)
        st = st[keep]
        seam = seam[keep] if seam is not None else None
        E = np.empty((len(st), 2), np.int64)
        for col in (0, 1):
            pcs, vs = st[:, 2 * col], st[:, 2 * col + 1]
            for p_ in np.unique(pcs):
                rows = np.nonzero(pcs == p_)[0]
                k = names.index(pn[int(p_)])
                mine = flat[ends[k]:ends[k + 1]]
                P = np.asarray(pat[f"V{int(p_)}"], float)[vs[rows].astype(np.int64)]
                for c in range(0, len(rows), 256):
                    d = np.linalg.norm(P[c:c + 256, None, :] - mine[None], axis=2)
                    j = d.argmin(1)
                    if float(d[np.arange(len(j)), j].max()) > tol_mm:
                        return {}                     # a stitch point not on the garment: not this mesh's pattern
                    E[rows[c:c + 256], col] = ends[k] + j
        out = {'E_st': E}
        if seam is not None:
            out['E_seam'] = seam
        return out
    except Exception as e_:                                   # noqa: BLE001 -- the folder is made without them
        print("AC9 Cloth Sim: the stitches of the garment were not found:", e_)
        return {}


JOB_MISSING_PROP = 'ac9_job_missing'          # set on load: the garment's job folder was not found (_relink_jobs)


def has_result(g):
    """The garment is dressed: its job folder is there, or it was lost with the .blend opened alone (JOB_MISSING_PROP,
    the result is the garment's own mesh). What the drawing and the tools ask instead of job_of when they only need
    to know the stage: job_of alone took a .blend from another PC for the placement stage and drew the placed
    pieces wrapped on their cylinders over the dressed garment (user 2026-10-28)."""
    from . import control_basis as CB
    if CB.record(g) is not None:
        return CB.has_result(g)
    # Legacy result availability is not provenance. Control readers use CB and do not infer a basis from this.
    return g is not None and (job_of(g) is not None or bool(g.get(JOB_MISSING_PROP))
                              or bool(g.get('ac9_job') and g.get('ac9_piece_names')))


def job_or_from_mesh(context, g):
    """job_of, or -- for a garment marked on load as having lost its folder -- a job made from its mesh now (the run
    that needs it: Simulate / Continue / Live; design review 10/23: not on load, which would write a folder each time
    the file is opened)."""
    from . import display_state as DS
    spec, outlines = store.get(context)
    display = DS.snapshot(spec, g) if spec is not None and g is not None else {}
    visible_storage = any(v['source'] == 'result' and v['solid'] for v in display.values())
    if display and all(v['source'] == 'none' for v in display.values()):
        # In particular, unplaced pieces must not manufacture a continuation from hidden raw vertices.
        return job_of(g)
    repair_job_reference(g)
    # a folder that is there but does not describe the garment's mesh (a .blend saved while a run held the garment):
    # the mesh shown is the truth, the run goes on from it as from a lost folder (garment_view)
    from . import garment_view as GV
    note = GV.ensure_fits(context, g)
    if note:
        GV.NOTES.append(note)
    j = job_of(g)
    # also a folder deleted while the file is open (by hand, outside Blender): the .blend holds the result (user
    # 2026-11-22), so the garment goes on from its own shape, not from the placement
    was = (g.get(JOB_MISSING_PROP) or g.get('ac9_job')) if g is not None else None
    if j is None and not was and visible_storage:
        # A first Live saved before adoption can have no job reference at all. Its visible
        # storage still belongs to the saved mesh, independently of the editing basis.
        from . import mesh_correspondence as MC
        if MC.material_index(g) is None:
            raise MSG.error(ValueError, "The shown garment could not be read as a result")
        restored = job_from_mesh(context, g)
        if restored is None:
            raise MSG.error(ValueError, "The shown garment could not be read as a result")
        return restored
    if j is None and was and g.get('ac9_piece_names'):
        j = job_from_mesh(context, g, str(was))
    return j


@bpy.app.handlers.persistent
def _relink_jobs(*_):
    """After a .blend opens: a garment whose job folder is not at its path finds it next to the .blend (the .blend
    and its AC9_ClothSim_jobs copied together), or -- the .blend alone -- is marked (JOB_MISSING_PROP), and its
    first Simulate / Live makes a job from its own shape (job_or_from_mesh), going on from the dressed garment
    instead of dressing again from the placement (user 2026-10-23, another PC). Nothing is written here. Its Mesh
    Cache is pointed at the found folder or taken off."""
    JA.resume(bpy.context)
    # A saved Local result may already be selected when the file opens: G/R must work before the next click.
    spec = store.get(bpy.context)[0]
    if spec is not None:
        PLV.detach_legacy_results(bpy.context, spec)
    for g in [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(GARMENT_PREFIX)]:
        if not g.is_editable:
            continue
        was = str(g.get('ac9_job') or '')
        had_reference = bool(was or job_of(g))
        absolute = JA._absolute_reference(g, was) if was else ''
        if was and job_alive(absolute):
            # a Mesh Cache left on a working copy that is gone (a Live result saved before its cache followed the
            # result): the result's own copy of the frames
            if JA._cache_reference_valid(g, absolute):
                JA.follow_cache(g, absolute, only_missing=True)
            continue
        cand = (os.path.join(os.path.dirname(bpy.data.filepath), 'AC9_ClothSim_jobs', os.path.basename(was))
                if was and bpy.data.filepath else '')
        from . import result_reference as RR
        found = cand if cand and os.path.exists(os.path.join(cand, RR.INDEX)) else None
        if found:
            if not JA._cache_reference_valid(g, found):
                # Do not attach a foreign cache or strip an already owned one.
                continue
        for m in [m for m in g.modifiers if m.type == 'MESH_CACHE']:
            if m.filepath and os.path.exists(bpy.path.abspath(m.filepath, library=g.library)):
                continue
            pc2 = os.path.join(found, RN.PC2) if found else ''
            if pc2 and os.path.exists(pc2):
                m.filepath = _rel(pc2)
            else:
                g.modifiers.remove(m)
        try:
            if found:
                g['ac9_job'] = found
                g.pop(JOB_MISSING_PROP, None)
            else:
                # Keep the original relocation/cache-removal precedence. Repair only the fallback that survived it.
                repair_job_reference(g)
                if had_reference and job_of(g) is None and g.get('ac9_piece_names'):
                    g[JOB_MISSING_PROP] = was or '-'
        except Exception as e_:                               # noqa: BLE001 -- a file must open whatever this does
            print("AC9 Cloth Sim: the garment's job folder:", e_)
    from . import garment_view as GV
    for g in bpy.data.objects:
        if not (g.is_editable and g.type == 'MESH' and g.name.startswith(GARMENT_PREFIX)
                and g.get('ac9_piece_names')):
            continue
        cache = g.modifiers.get('AC9_Drape')
        if cache is None or cache.type != 'MESH_CACHE':
            continue
        path = bpy.path.abspath(cache.filepath, library=g.library)
        if (os.path.basename(path) == RN.PC2 and
                (GV.indexed_result(g, os.path.dirname(path)) is None
                 or not _valid_pc2(path, len(g.data.vertices)))):
            g.modifiers.remove(cache)
    # a file saved before the thickness marked its copy (2026-10-23): marked now, the buttons' groups made anew
    try:
        for g in [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(GARMENT_PREFIX)]:
            m = g.modifiers.get(THICK_MOD)
            if m is not None and m.type == 'SOLIDIFY' and m.shell_vertex_group != THICK_SHELL:
                _mark_thickness(g, m)
        BV.refresh_groups()
    except Exception as e_:                                   # noqa: BLE001
        print("AC9 Cloth Sim: the buttons on the thickness:", e_)


def _stop_or_retire(proc, stage_dirs):
    """Transfer a worker to the RNA-free reaper before releasing its UI owner."""
    if proc is None or not process_running(proc):
        return
    if getattr(proc,'is_session_job',False):
        # Load/reload/abandon owns the whole session, unlike an ordinary Stop.
        # Never block file loading or retire only a process-like job facade.
        proc.session.close()
        stop=retire(proc.session.process,[])
        stop.grace=5.;stop.deadline=time.monotonic()+5.
        if not bpy.app.timers.is_registered(reap_retired):
            bpy.app.timers.register(reap_retired,first_interval=.25,persistent=True)
        return
    try:
        stop_solver(proc, stage_dirs, timeout=10)
    except Exception as exc:
        _trace('owner_stop_failed', child_pid=proc.pid, error=str(exc))
    finally:
        if process_running(proc):
            retire(proc, stage_dirs)
            if not bpy.app.timers.is_registered(reap_retired):
                bpy.app.timers.register(reap_retired, first_interval=0.25, persistent=True)


@bpy.app.handlers.persistent
def _stop_on_load(*_):
    active = AC9_OT_SimDress._active_instance
    if active is not None:
        active._cleanup()


@bpy.app.handlers.persistent
def _stop_live_on_save(*_):
    active = AC9_OT_SimDress._active_instance
    if active is not None and active.mode == 'LIVE':
        props = active._preview.scene.ac9_cloth_sim
        active._cleanup()
        MSG.set_status(props, MSG.message("Simulation cancelled."))


def _watch_run_window():
    active = AC9_OT_SimDress._active_instance
    if active is None:
        return None
    try:
        present = active._window in active._wm.windows[:]
        if present and active._preview is not None:
            present = (active._window.scene == active._preview.scene
                       and active._window.view_layer == active._preview.layer)
    except ReferenceError:
        present = False
    if not present:
        active._cleanup(from_watcher=True)
        return None
    return 0.25


_RESULT_CACHE = {}


def result_info(g):
    """What the garment's result is, for the Dress panel (P1 #6, user 2026-10-13: "when is the Dress saved?").
    Read from the job's job.json, cached by its time stamp: the panel draws on every mouse move."""
    if g is None:
        return None
    d = job_of(g) or g.get('ac9_job')
    if not d:
        return None
    d = str(d)
    from . import result_reference as RR
    jp = os.path.join(d, RR.JOB)
    try:
        mt = os.path.getmtime(jp)
    except OSError:
        return {'dir': d, 'missing': True}
    hit = _RESULT_CACHE.get(jp)
    if hit is None or hit[0] != mt:
        try:
            j = json.load(open(jp, encoding='utf-8'))
        except (OSError, ValueError):
            return {'dir': d, 'missing': True}
        hit = (mt, {'dir': d, 'when': time.strftime('%m/%d %H:%M', time.localtime(mt)),
                    'mode': j.get('mode') or ('CONTINUE' if j.get('kind') == 'continue' else
                                              'LIVE' if j.get('kind') == 'live' else
                                              'LOCAL' if j.get('kind') == 'local' else 'START'),
                    'button': j.get('button'), 'frames': j.get('frames_cached'), 'wall_s': j.get('wall_s'), 'error': j.get('error'),
                    'nedo_live': j.get('mode') == 'LIVE' and j.get('solver', {}).get('name') == 'NeDO',
                    'temp': os.path.abspath(d).lower().startswith(os.path.abspath(tempfile.gettempdir()).lower()),
                    'dropped': os.path.exists(os.path.join(d, 'final.json'))})
        _RESULT_CACHE[jp] = hit
    r = dict(hit[1])
    r['playing'] = any(m.type == 'MESH_CACHE' and m.show_viewport and os.path.exists(bpy.path.abspath(m.filepath))
                       for m in g.modifiers)
    return r


def _mesh_back(context, ob, job):
    """The garment's mesh made again from <job> (its pattern mesh, at its last frame), when a run that replaced it
    wrote no frame. Its link alone went back before (2026-11-01: a Local Sim with a piece added left the 16-piece
    mesh under the 15-piece job, and the next Live stopped on "the pattern changed")."""
    from . import result_reference as RR
    try:
        res = RR.open_result(job)
        z, names = res.index, res.names
        X = res.last_shape()
        X = z['Xinit'] if X is None else X * 1000.0
    except ValueError as e_:
        print("AC9 Cloth Sim: the previous mesh not made again:", e_)
        return ob
    if len(ob.data.vertices) == len(X) and json.loads(ob.get('ac9_piece_names', '[]')) == names:
        return ob
    return garment_object(context, ob.name, z['flat'], z['F'], z['fp'], X, names)


def set_positions(ob, X_m):
    positions = _valid_positions(X_m, len(ob.data.vertices))
    ob.data.vertices.foreach_set('co', positions.ravel())
    ob.data.update()
    from . import piece_move as PM
    if not PM._busy[0] and PM.handles():
        PM.rebase_handles()


def _valid_positions(values, count):
    values = np.asarray(values)
    if (values.shape != (count, 3) or not (np.issubdtype(values.dtype, np.integer)
                                         or np.issubdtype(values.dtype, np.floating))):
        raise ValueError("Invalid simulation frame shape or type")
    with np.errstate(over='ignore', invalid='ignore'):
        result = np.ascontiguousarray(values, np.float32)
    if not np.isfinite(result).all():
        raise ValueError("Non-finite simulation coordinates")
    return result


def write_pc2(path, frames_m):
    frames_m = np.asarray(frames_m)
    if frames_m.ndim != 3 or frames_m.shape[2] != 3 or not len(frames_m):
        raise ValueError("Invalid simulation cache shape")
    for frame in frames_m:
        _valid_positions(frame, frames_m.shape[1])
    n_s, n_p = frames_m.shape[0], frames_m.shape[1]
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=os.path.dirname(os.path.abspath(path)),
                                         prefix='ac9_pc2_', suffix='.tmp', delete=False) as f:
            temporary = f.name
            f.write(struct.pack('<12siiffi', b'POINTCACHE2\0', 1, n_p, 1.0, 1.0, n_s))
            f.write(np.ascontiguousarray(frames_m, '<f4').tobytes())
        os.replace(temporary, path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.remove(temporary)


def attach_cache(context, ob, pc2, n_frames):
    for m in list(ob.modifiers):
        if m.type == 'MESH_CACHE':
            ob.modifiers.remove(m)
    m = ob.modifiers.new("AC9_Drape", 'MESH_CACHE')
    m.cache_format = 'PC2'
    m.filepath = _rel(pc2)
    m.frame_start = 1.0
    _thickness_last(ob)
    sc = context.scene
    sc.frame_start, sc.frame_end = 1, n_frames
    sc.frame_set(n_frames)


_PC2 = {'key': None, 'co': None}


def _pc2_counts(stream):
    signature, version, points, start, step, samples = struct.unpack('<12siiffi', stream.read(32))
    if (signature != b'POINTCACHE2\0' or version != 1 or points <= 0 or samples <= 0
            or not np.isfinite(start) or not np.isfinite(step) or step <= 0
            or os.fstat(stream.fileno()).st_size != 32 + points * samples * 12):
        raise ValueError('Invalid PC2 cache')
    return points, samples


def _valid_pc2(path, points):
    try:
        with open(path, 'rb') as stream:
            return _pc2_counts(stream)[0] == points
    except (OSError, struct.error, ValueError):
        return False


def _pc2_frame(path, i, *, generation=None):
    """Sample i (clamped) of a PC2 file as float32 (n, 3), or None."""
    from .core.read_cache import file_version
    try:
        version = file_version(path)
        stamp = (version, generation)
        if _PC2.get('stamp') == stamp:
            frame = min(max(int(i), 0), _PC2['samples'] - 1)
            if _PC2['key'] == (stamp, frame):
                return _PC2['co']
        with open(path, 'rb') as f:
            n_p, n_s = _pc2_counts(f)
            i = min(max(int(i), 0), n_s - 1)
            key = (stamp, i)
            f.seek(32 + i * n_p * 12)
            co = np.frombuffer(f.read(n_p * 12), '<f4').reshape(n_p, 3)
            if not np.isfinite(co).all():
                raise ValueError('Non-finite PC2 cache frame')
        if file_version(path) != version:
            raise OSError('Simulation cache changed while being read')
    except (OSError, struct.error, ValueError):
        _PC2.clear()
        _PC2.update(key=None, co=None)
        return None
    _PC2.update(key=key, stamp=stamp, samples=n_s, co=co)
    return co


def _pc2_frames(path, n, n_p):
    """The first n samples of a PC2 file (m, float32 (n, n_p, 3)), or None when it is missing, shorter, or of
    another vertex count."""
    try:
        with open(path, 'rb') as f:
            n_p_, n_s = _pc2_counts(f)
            if n_p_ != n_p or n_s < n:
                return None
            return np.frombuffer(f.read(n * n_p * 12), '<f4').reshape(n, n_p, 3).copy()
    except (OSError, struct.error, ValueError):
        return None


def garment_co(context, ob):
    """The garment's vertices as the add-on made them (local m, float32 (n, 3)): the drape cache at the frame shown,
    else the mesh. Indexed as the solver's vertices whatever else is on the object: a person's modifiers (kept on the
    garment, user 2026-10-21) and the thickness's Solidify change the count or the places of the evaluated mesh, so
    with one of them on, the cache's sample is read from its file (Fable review 2026-10-20 §1-B). The 4 readers
    (shown_shape, piece_look, overlay, piece_move) read this one."""
    me = ob.data
    # A display Mask also hides Off pieces during playback; it does not freeze
    # the cache. Read indexed positions before any topology-changing modifier.
    mc = next((m for m in ob.modifiers if m.type == 'MESH_CACHE' and m.show_viewport), None)
    if mc is not None:
        other_modifiers = any(m.show_viewport for m in ob.modifiers if m.type != 'MESH_CACHE')
        if mc.cache_format != 'PC2' and not other_modifiers:
            me = ob.evaluated_get(context.evaluated_depsgraph_get()).data
        elif mc.cache_format == 'PC2':
            co = _pc2_frame(bpy.path.abspath(mc.filepath, library=ob.library),
                            context.scene.frame_current - mc.frame_start,
                            generation=str(ob.get('ac9_job_generation', '')) or None)
            if co is not None and len(co) == len(me.vertices):
                if other_modifiers:
                    return co
                me = ob.evaluated_get(context.evaluated_depsgraph_get()).data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    return co.reshape(-1, 3)


def shown_shape(context, ob):
    """The garment as it is on screen, in mm: the drape cache at the current frame, or -- with the cache switched
    off (Fix This Frame) -- the mesh with the user's edits. A person's modifiers are not in it (garment_co)."""
    if ob.mode == 'EDIT':
        ob.update_from_editmode()
    return garment_co(context, ob).astype(np.float64) * 1000.0


ANOMALY_ATTR = 'AC9_Anomaly'
# the vertex group must not share the color attribute's name: a vertex group is an attribute too, and the viewport's
# Attribute color then showed the group's weights (black / white) instead of the red (2026-10-05, user test). Since
# 2026-11-02 the red is drawn by the Overlays' Problems (diagnose.py); the attribute is no longer written
ANOMALY_GROUP = 'AC9_Anomaly_area'
ANOMALY_RADIUS = 0.015                            # m round the stitches that pulled hardest


def mark_anomaly(ob, job, X_m, *, record=None):
    """Keep the first runtime candidate's nearby vertices as history and a vertex group.
    This does not imply a stop or current-shape diagnosis visualization."""
    from . import diagnose as DG
    DG.clear(ob, 'anomaly')
    if ob.data.color_attributes.get(ANOMALY_ATTR) is not None:      # an older result's
        ob.data.color_attributes.remove(ob.data.color_attributes[ANOMALY_ATTR])
    if record is None:
        from .core import watch_record as WR
        record = WR.summarize([os.path.join(job,f's{k}') for k in range(1,21)
                               if os.path.isdir(os.path.join(job,f's{k}'))])
    al = dict(record['first']) if record.get('first') else None
    if al is None:
        return None
    al['count_in_job'] = record['count']
    # only a record that names its stitches has a place to paint (a fold line opened, 'unfolded', names a line):
    # 'painted' says which, so the status never claims red that is not there (user 2026-10-13)
    al['painted'] = False
    stitches = al.get('top_stitches_full_verts') or []
    ids = sorted({v for st in (stitches[:10] if isinstance(stitches,list) else [])
                  if isinstance(st,(list,tuple)) for v in st[:2]
                  if isinstance(v,int) and not isinstance(v,bool) and 0 <= v < len(X_m)})
    if not ids:
        return al
    al['painted'] = True
    d = np.min(np.linalg.norm(X_m[:, None, :] - X_m[ids][None, :, :], axis=2), axis=1)
    hot = np.nonzero(d < ANOMALY_RADIUS)[0]
    DG.mark(ob, 'anomaly', hot, str(al.get('kind') or al.get('reason') or ''))
    if ob.vertex_groups.get(ANOMALY_ATTR) is not None:
        ob.vertex_groups.remove(ob.vertex_groups[ANOMALY_ATTR])
    vg = ob.vertex_groups.get(ANOMALY_GROUP) or ob.vertex_groups.new(name=ANOMALY_GROUP)
    vg.add(hot.tolist(), 1.0, 'REPLACE')
    ob.data.update()
    return al


UNSETTLED_FRAMES = 50       # the last stage's last frames (DECISIONS cloth-sim-unsettled-stage-flag-2026-10-07)
UNSETTLED_MM = 2.0


def mark_unsettled(ob, last_stage):
    """Mark the vertices that moved UNSETTLED_MM or more over the last UNSETTLED_FRAMES frames of the last stage
    (its frames, m): cloth still moving when the run ended is not a result (DECISIONS 2026-10-07; the red it asked
    for was never drawn until the Overlays' Problems, 2026-11-02). Returns how many, 0 for a stage shorter than that."""
    from . import diagnose as DG
    DG.clear(ob, 'unsettled')
    fr = np.asarray(last_stage)
    if fr.ndim != 3 or len(fr) <= UNSETTLED_FRAMES or fr.shape[1] != len(ob.data.vertices):
        return 0
    mv = np.linalg.norm(fr[-1] - fr[-1 - UNSETTLED_FRAMES], axis=1) * 1000.0
    hot = np.nonzero(mv >= UNSETTLED_MM)[0]
    if len(hot):
        DG.mark(ob, 'unsettled', hot, f"{len(hot)} vertices moved {UNSETTLED_MM:g} mm or more in the last "
                                      f"{UNSETTLED_FRAMES} frames (up to {mv.max():.1f} mm)")
    return int(len(hot))


# ---------------------------------------------------------------- operator



def drop_held(names, held, fp, tris, near, face):
    """Live's Ctrl+drag and the pieces that do not move (frozen, ghosts): the solver would only move their vertices,
    as one block left where it was put on release, the cloth around it not following (user 2026-10-28). A press on
    such a piece returns its name (nothing grabbed, said); else their vertices are taken out of near (in place).
    fp: piece per face, tris: (faces, 3), near: bool per vertex, face: the face under the mouse."""
    bad = [i for i, n in enumerate(names) if n in held]
    if not bad:
        return None
    if fp[face] in bad:
        return names[fp[face]]
    near[tris[np.isin(fp, bad)].ravel()] = False
    return None


class NoFrame(ValueError):
    """A run ended before its first frame; .undone: the scene goes back to before the press (undo_to_before)."""
    def __init__(self, msg, undone=False):
        super().__init__(msg)
        self.undone = undone


def push_before_run(context):
    """An undo step of the scene as it is before a run (2026-11-01, Fable review): Ctrl+Z after the run, and the
    undo after a run that wrote no frame (undo_to_before), come back to exactly this. Edit Mode / Sculpt are left
    first (their undo steps hold the mesh only). Returns True when pushed (never in the background: no undo)."""
    if bpy.app.background:
        return False
    try:
        if context.mode != 'OBJECT' and context.object is not None:
            bpy.ops.object.mode_set(mode='OBJECT')
        UG.push("Before AC9 Cloth Sim")
        return True
    except RuntimeError as e_:
        print("AC9 Cloth Sim: no undo step before the run:", e_)
        return False


def refusal(exc):
    """What a button says when it is refused: a ValueError's own line, or -- anything else (a file or a key missing
    from a result folder) -- its kind and text, the traceback printed to the console for a report. Called inside the
    except of a button's boundary, which then goes back to before the press as for a refusal."""
    if isinstance(exc, ValueError) or isinstance(getattr(exc, 'product_message', None), MSG.Message):
        return MSG.exception_message(exc)
    import traceback
    traceback.print_exc()
    return f"{type(exc).__name__}: {exc}"


def stopped_status(point, *, shape_kept):
    """Display a solver stop from data, never by editing a rendered reason."""
    stage, frame = point
    location = MSG.message('stage {0} frame {1}', stage, frame)
    return MSG.message('stopped at {0} (shape kept)' if shape_kept else 'stopped at {0}', location)


def undo_to_before(msg):
    """After a run that wrote no frame: back to the step push_before_run made -- the garment, the placed objects,
    the Reset marks, Fix This Frame, thickness and measurements as before the press -- then the status line says why.
    Run from a timer once the operator has ended (an undo under a running operator would free its data)."""
    scene_uid = bpy.context.scene.session_uid
    window_pointer = bpy.context.window.as_pointer() if bpy.context.window else None
    UG.undone_later()        # the operator ends with what the press wrote still in memory: no step of the guard's
    def run():
        wm = bpy.context.window_manager
        win = next((w for w in wm.windows if w.as_pointer() == window_pointer), None) if wm else None
        if win is None or win.scene.session_uid != scene_uid:
            return None
        try:
            with bpy.context.temp_override(window=win, screen=win.screen):
                UG.push("AC9 Cloth Sim: no frame")
                bpy.ops.ed.undo()
        except RuntimeError as e_:
            print("AC9 Cloth Sim: not undone:", e_)
        try:
            scene = next((s for s in bpy.data.scenes if s.session_uid == scene_uid), None)
            if scene is None or win.scene != scene:
                return None
            if isinstance(msg, dict):
                MSG.restore_status(scene.ac9_cloth_sim, msg)
            else:
                MSG.set_status(scene.ac9_cloth_sim, msg)
        except (AttributeError, ReferenceError):
            pass
        return None
    bpy.app.timers.register(run, first_interval=0.05)


class AC9_OT_SimDress(bpy.types.Operator):
    """Sew and drape the placed pattern pieces with NeDO. Press Esc to stop."""
    bl_idname = "ac9_cloth_sim.dress"
    bl_label = "Phase Sim"
    bl_options = {'REGISTER'}

    xinit_from: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mode: bpy.props.EnumProperty(translation_context=CTX, items=[
        ('START', S.run_name('START'), "Sew and simulate from the placement"),
        ('CONTINUE', S.run_name('CONTINUE'), "Go on from the last result (frozen pieces stay)"),
        ('LIVE', S.run_name('LIVE'), "Simulate interactively"),
        ('LOCAL', S.run_name('LOCAL'), "Simulate only the selected pieces"),
    ], options={'HIDDEN', 'SKIP_SAVE'})
    button: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    _active_instance = None
    _running_job = None  # Overlay compatibility. Publication happens after the last step.
    _timer = None
    _owner = None
    _run = None
    _preview = None
    _live_controls = None

    @classmethod
    def description(cls, context, props):
        if props.mode == 'LIVE':
            return tip("Ctrl-drag the cloth while it simulates. Stop or Esc keeps the last shape.")
        if props.mode == 'LOCAL':
            return tip("Simulate only the selected pieces. Stop or Esc keeps their last shape.")
        if props.mode == 'CONTINUE':
            return tip("Go on from the last result (frozen pieces stay)")
        return tip("Sew and simulate from the placement")

    @classmethod
    def poll(cls, context):
        if cls.running():
            return True
        spec = store.get(context)[0]
        return spec is not None and (bool(spec.get('guides')) and context.scene.ac9_cloth_sim.body is not None
                                     or any(S.is_flat(p) for p in spec.get('placement', {}).values()))

    @classmethod
    def running(cls):
        run = cls._active_instance
        return run.mode if run is not None else None

    @classmethod
    def running_button(cls):
        run = cls._active_instance
        return (run.button or 'SIMULATE') if run is not None else None

    @classmethod
    def progress(cls):
        run = cls._active_instance
        return run._frames_done / run._frame_count if run is not None and run._frame_count else None

    @classmethod
    def live_seam_folds(cls):
        return frozenset()

    @classmethod
    def live_line_folds(cls):
        active = cls._active_instance
        return active._run.fold_lines if active is not None and active.mode == 'LIVE' else ()

    @classmethod
    def held_pieces(cls):
        return ()

    @classmethod
    def request_stop(cls, context):
        run = cls._active_instance
        if run is not None:
            run._stop_requested = True
            if context.scene.session_uid == run._owner.initial_owner.scene:
                MSG.set_status(context.scene.ac9_cloth_sim, MSG.message("stopping..."))

    def invoke(self, context, event):
        if (not type(self).running() and self.mode == 'START' and self.button == 'REDRESS'
                and has_result(garment(store.get(context)[0]))):
            return context.window_manager.invoke_confirm(
                self, event, title="Restart from the placement?",
                message="The garment is sewn and dressed again from the start; the current result is replaced "
                        "(its job folder stays)", confirm_text="Restart")
        return self.execute(context)

    def execute(self, context):
        cls = type(self)
        if cls.running():
            cls.request_stop(context)
            return {'CANCELLED'}
        from . import nedo
        props = context.scene.ac9_cloth_sim
        try:
            live = self.mode == 'LIVE'
            if live and bpy.app.background:
                raise MSG.error(ValueError, "Live needs a Blender window.")
            if context.mode != 'OBJECT':
                raise MSG.error(ValueError, "Switch to Object Mode to simulate.")
            installation = nedo.require(context.preferences)
            from . import garment_view
            spec = store.get(context)[0]
            target = garment(spec, context)
            self._local = None
            self._placed_start = {}
            if self.mode == 'LOCAL':
                on = {pc['name'] for pc in spec['pieces'] if pc.get('enabled', True)}
                self._local = sorted(on.intersection(PL.selected_pieces(context)))
                if not self._local:
                    raise MSG.error(ValueError, "Local Sim did not start: select the pieces to simulate first")
            continuing = self.mode == 'CONTINUE' or ((live or self._local is not None) and has_result(target))
            shown = None
            if continuing:
                if not has_result(target):
                    raise MSG.error(ValueError, "The shown garment could not be read as a result")
                if self._local is not None and reset_pieces(target):
                    raise MSG.error(ValueError, "Use Phase Sim to sew the adjusted pieces back before running Local Sim.")
                shown = shown_shape(context, target)
                matrix = np.asarray(target.matrix_world)
                shown = shown @ matrix[:3, :3].T + matrix[:3, 3] * 1000
            self._target = target
            self._target_start = garment_co(context, target) if target is not None else None
            self._target_matrix = target.matrix_world.copy() if target is not None else None
            self._target_mesh = target.data if target is not None else None
            self._pieces = tuple(dict.fromkeys(PLV.objects(spec).values()))
            self._owner = Preparation(context)
            source = garment_view.result_for_shown_mesh(context, target) if continuing else nullcontext((None, False))
            with source as (result, rebuilt):
                point = (phase_point(context, target) if self.mode == 'CONTINUE' and result and not rebuilt
                         and result.info.get('solver', {}).get('name') == 'NeDO' else None)
                if point == 'start':
                    self.mode = 'START'
                    result, shown = None, None
                self.info, self._mesh, self._run = self._owner.prepare(
                    props.mesh_size, xinit_from=json.loads(self.xinit_from) if self.xinit_from else None,
                    continue_job=result.path if result else None, continue_shown=shown,
                    redo=reset_pieces(target) if result else (), redo_shown=bool(result), local=self._local, live=live,
                    phase_at=point if isinstance(point, dict) else None,
                    nedo_installation=installation)
                if self._local is not None:
                    self._local = [name for name in self._mesh.names if name in self._local]
                    if result:
                        mesh = self._mesh
                        layout = dict(result.index, names=result.names)
                        if not garment_view.layouts_match(layout, mesh.flat, mesh.triangles, mesh.face_pieces, mesh.names):
                            raise MSG.error(ValueError, "Local Sim needs the displayed garment's mesh layout. "
                                            "Use Phase Sim after changing the pattern or Particle Distance.")
                    else:
                        objects = PLV.objects(spec)
                        for name in self._local:
                            ob = objects.get(name)
                            if ob is None:
                                raise MSG.error(ValueError, "Show the adjusted shape of {0} before running Local Sim.", name)
                            self._placed_start[ob] = (ob.data, PLV._world_co(ob))
                if rebuilt:
                    self.info['mesh'].pop('from_job', None)
                    self.report({'INFO'}, MSG.message("The next run starts from the garment as shown"))
            self._frames_done, self._frame_count = 0, sum(self._run.stage_lengths)
            self._keep_frames = self._local is None and keep_frames(context)
            self._stage_frames = []
            self._frame = _valid_positions(self._mesh.initial * 0.001, len(self._mesh.flat))
            self._stop_requested = False
            self._start_time = time.monotonic()
            self._wm = context.window_manager
            self._window = context.window
            cls._active_instance = self
            if live:
                from .nedo_live import Controls, Preview
                self._live_controls = Controls(self._owner.initial_owner, self._run, self._mesh.names,
                                               ease=bool(self.info['settings']['ease_w_mm']))
                sources = (*self._pieces, target) if target is not None else self._pieces
                self._preview = Preview(context, self._mesh, self._run, self._frame, sources)
            if self._run.no_support:
                self.report({'WARNING'}, MSG.message(NO_SUPPORT.strip()))
            if installation.backend_warning:
                self.report({'WARNING'}, MSG.message(installation.backend_warning))
            if bpy.app.background:
                while not self._run.finished:
                    self._step(context)
                return self._publish(context)
            self._timer = self._wm.event_timer_add(0.01, window=self._window)
            self._timer_elapsed = self._timer.time_duration
            bpy.app.timers.register(_watch_run_window, first_interval=0.25)
            self._wm.modal_handler_add(self)
            self._status(context)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            return self._fail(context, exc)

    def _check_source(self, context):
        self._owner.initial_owner.require(context, content=self._live_controls is None)
        objects = context.scene.objects
        target = self._target
        try:
            preview = self._preview
            changed = (context.mode != 'OBJECT' or any(objects.get(ob.name) != ob for ob in self._pieces)
                       or (preview is not None and context.view_layer != preview.layer)
                       or (target is not None and (objects.get(target.name) != target
                           or target.data != self._target_mesh or target.matrix_world != self._target_matrix)))
        except ReferenceError:
            changed = True
        if changed:
            raise MSG.error(ValueError, "The garment changed during simulation. Start the simulation again.")

    def _step(self, context):
        self._check_source(context)
        run = self._run
        if self._live_controls is not None:
            self._live_controls.sample(context)
        first = run.positions_world_m() if self._keep_frames and run.stage_frame == 0 else None
        frame = run.step_frame(context.evaluated_depsgraph_get())
        # A stop or teardown during an in-flight frame must not publish it.
        if type(self)._active_instance is not self or self._stop_requested:
            return
        self._check_source(context)
        self._frame = _valid_positions(frame, len(self._mesh.flat))
        self._frames_done += 1
        if self._keep_frames:
            if first is not None:
                self._stage_frames.append([first])
            self._stage_frames[-1].append(self._frame)
        if self._preview is not None:
            self._preview.frame = self._frame
            self._preview.redraw()

    def _status(self, context):
        if self._live_controls is not None:
            status = MSG.message("Live frame {0}. Ctrl-drag to grab.", self._frames_done)
        else:
            status = (MSG.message("Local Sim: frame {0}. Stop or Esc keeps the last shape.", self._frames_done)
                      if self._local is not None else MSG.message("NeDO: stage {0}/{1}, frame {2}/{3}",
                          self._run.stage_index + 1, len(self.info['stages']), self._frames_done, self._frame_count))
        MSG.set_status(context.scene.ac9_cloth_sim, status)
        if context.area is not None:
            context.area.tag_redraw()

    def modal(self, context, event):
        if type(self)._active_instance is not self:
            return {'CANCELLED'}
        return self._modal(context, event)

    def _modal(self, context, event):
        if UG.is_undo_event(context, event):
            self.report({'INFO'}, MSG.message("Stop the simulation (Esc) before undo"))
            return {'RUNNING_MODAL'}
        if (event.type == 'ESC' and event.value == 'PRESS') or _LK.is_stop_key(event) or self._stop_requested:
            same_scene = context.scene.session_uid == self._owner.initial_owner.scene
            if same_scene and (self._local is not None or self._live_controls is not None) and self._frames_done:
                try:
                    return self._publish(context)
                except Exception as exc:
                    return self._fail(context, exc)
            self.cancel(context)
            if same_scene:
                MSG.set_status(context.scene.ac9_cloth_sim, MSG.message("Simulation cancelled."))
            return {'CANCELLED'}
        try:
            if event.type != 'TIMER' or self._timer.time_duration == self._timer_elapsed:
                if self._preview is not None and self._preview.handle_event(context, event):
                    return {'RUNNING_MODAL'}
                return {'PASS_THROUGH'}
            self._timer_elapsed = self._timer.time_duration
            self._step(context)
            if type(self)._active_instance is not self:
                return {'CANCELLED'}
            if self._stop_requested:
                return {'RUNNING_MODAL'}
            if self._run.finished:
                return self._publish(context)
            self._status(context)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            if type(self)._active_instance is not self:
                return {'CANCELLED'}
            return self._fail(context, exc)

    def _publish(self, context):
        self._check_source(context)
        target = self._target
        spec = store.get(context)[0]
        if (garment(spec, context) != target or (target is not None and
                not np.array_equal(garment_co(context, target), self._target_start))):
            raise MSG.error(ValueError, "The garment changed during simulation. Start the simulation again.")
        mesh = self._mesh
        directory = Path(self.info['dir'])
        frame = _valid_positions(self._frame, len(mesh.flat))
        if self._placed_start:
            for ob, (data, world) in self._placed_start.items():
                if ob.data != data or not np.array_equal(PLV._world_co(ob), world):
                    raise MSG.error(ValueError, "The garment changed during simulation. Start the simulation again.")
            push_before_run(context)
            self._to_placed(context, frame)
            return self._finish_result(context)
        inverse = np.asarray(self._target_matrix.inverted()) if target is not None else np.eye(4)
        local_m = frame @ inverse[:3, :3].T + inverse[:3, 3]
        if self._live_controls is not None:
            controls = self._live_controls
            controls.sample(context)
            build = self._owner.build
            if controls.owner != build.owner:
                if build.migration is not None:
                    migrated = copy.deepcopy(controls.spec)
                    props = context.scene.ac9_cloth_sim
                    FA.migrate(migrated, props.fabric_weight, props.fabric_bending, [])
                    build.migration = migrated
                build.owner = controls.owner
            self.info['stitches'] = controls.write_result(directory, build.migration)
            self._preview.close()
            self._preview = None
        np.save(directory / RN.FINAL, frame)
        cache_path = directory / RN.PC2
        frame_count = 0
        if self._keep_frames:
            for i, frames in enumerate(self._stage_frames, 1):
                np.save(directory / f"s{i}" / RN.FRAMES, np.asarray(frames, dtype=np.float32))
            all_frames = np.concatenate([self._stage_frames[0], *(f[1:] for f in self._stage_frames[1:])])
            write_pc2(cache_path, all_frames @ inverse[:3, :3].T + inverse[:3, 3])
            frame_count = len(all_frames)
        elapsed = time.monotonic() - self._start_time
        steps = [self._frames_done] if self.mode in {'LIVE', 'LOCAL'} else list(self._run.stage_lengths)
        self.info.update(mode=self.mode, button=self.button or (self.mode if self.mode in {'LIVE', 'LOCAL'} else 'SIMULATE'),
                         stage_steps=steps,
                         wall_s=round(elapsed, 1), frames_cached=frame_count)
        with (directory / RN.JOB).open('w', encoding='utf-8') as stream:
            json.dump(dict(self.info, dir=str(directory)), stream, ensure_ascii=False, indent=1)

        push_before_run(context)
        self._owner.finish()
        self._owner = None
        spec = store.get(context)[0]
        ob = garment_object(context, garment_name(spec), mesh.flat, mesh.triangles,
                            mesh.face_pieces, local_m * 1000, mesh.names, preserve_mesh_settings=True)
        JA.accept_result(ob, str(directory), None)
        BR.remember_run(ob, str(directory))
        PLV.drop(spec)
        refresh_thickness(context, ob, spec)
        from . import control_basis, display_state, measure_tool, piece_move
        control_basis.adopt(context, ob)
        display_state.apply(context, spec)
        if frame_count:
            attach_cache(context, ob, str(cache_path), frame_count)
        piece_move.adopted(context, ob)
        measure_tool._auto_garment(context.scene)
        log(context, str(directory), 'done', f"NeDO: {self._frames_done} frames in {elapsed:.1f} s")
        return self._finish_result(context)

    def _finish_result(self, context):
        elapsed = time.monotonic() - self._start_time
        self._cleanup()
        status = MSG.message("Done: {0:.0f} s, the last shape kept", elapsed)
        MSG.set_status(context.scene.ac9_cloth_sim, status, brief=status)
        self.report({'INFO'}, status)
        if not bpy.app.background:
            try:
                UG.push("AC9 Cloth Sim result")
            except RuntimeError:
                pass
        return {'FINISHED'}

    def _fail(self, context, exc):
        same_scene = self._owner is None or context.scene.session_uid == self._owner.initial_owner.scene
        self._cleanup()
        status = MSG.message("Simulation stopped: {0}", refusal(exc))
        if same_scene:
            MSG.set_status(context.scene.ac9_cloth_sim, status)
        self.report({'ERROR'}, status)
        return {'CANCELLED'}

    def cancel(self, context):
        self._cleanup()

    def _cleanup(self, *, from_watcher=False):
        cls = type(self)
        if cls._active_instance is self:
            cls._active_instance = None
            if not from_watcher and bpy.app.timers.is_registered(_watch_run_window):
                bpy.app.timers.unregister(_watch_run_window)
        timer, self._timer = self._timer, None
        if timer is not None:
            try:
                self._wm.event_timer_remove(timer)
            except (ReferenceError, RuntimeError):
                pass
        if self._preview is not None:
            self._preview.close()
            self._preview = None
        self._live_controls = None
        owner, self._owner = self._owner, None
        if owner is not None:
            owner.abort()
        self._run = None
        self._mesh = self._frame = self._stage_frames = None
        self._target = self._target_mesh = self._target_start = None
        self._pieces = ()
        self._placed_start = {}

    @PB.prepared_consumer
    def _to_placed(self, context, X, *, preparation=None):
        """Write Local Sim into the selected adjusted pieces with rollback on any failed write."""
        spec = store.get(context)[0]
        mesh = self._mesh
        offs = mesh.offsets + [len(X)]
        PLV.detach_result_pairs(context, spec, self._local)
        obs = PLV.objects(spec)
        for n in self._local:
            ob = obs[n]
            i = mesh.names.index(n)
            sl = slice(offs[i], offs[i + 1])
            Xi = np.asarray(X[sl], np.float64)
            source_flat = mesh.flat[sl]
            if not PLV.layout_matches(ob, source_flat):
                dst = np.empty((len(ob.data.vertices), 2), np.float32)
                ob.data.attributes[PLV.FLAT_ATTR].data.foreach_get('vector', dst.ravel())
                Xi = carry_shape(dst, source_flat, mesh.triangles[mesh.face_pieces == i] - offs[i], Xi, extend=False)
            PLV.write_local_result(ob, Xi)
        PLV.invalidate_shown()

class AC9_OT_SimEditFrame(bpy.types.Operator):
    """Make the frame on screen the garment's shape and go into Sculpt Mode (or Edit Mode) to fix it by hand; Simulate then goes on from it. Ctrl+Z puts the frames back"""
    # "Fix This Frame", was "Fix by Hand" (user 2026-11-29: it says what it fixes, the frame playing) and "Edit Frame"
    # before that (user 2026-11-02: the button goes into the mode itself, so there is no "before or after Sculpt?");
    # the bl_idname is kept for keymaps
    bl_idname = "ac9_cloth_sim.edit_frame"
    bl_label = FIX_FRAME_NAME
    bl_options = {'REGISTER', 'UNDO'}

    mode: bpy.props.EnumProperty(
        name="Mode", items=(('SCULPT', "Sculpt", "Fix it with the Sculpt brushes"),
                            ('EDIT', "Edit Mode", "Fix it vertex by vertex")), default='SCULPT')

    @classmethod
    def poll(cls, context):
        spec = store.get(context)[0]
        g = garment(spec) if spec is not None else None
        # after a Simulate run the garment keeps no frames and its mesh is already its shape: pressable then too (user
        # 2026-10-24: a tangle fixed with the Sculpt brushes, then Simulate goes on from it); the button is shown
        # only while frames play (ui.draw_fix_by_hand)
        return g is not None and (any(m.type == 'MESH_CACHE' and m.show_viewport for m in g.modifiers)
                                  or (frozen(g) and has_result(g)))

    def execute(self, context):
        g = garment(store.get(context)[0])
        if frozen(g):
            msg = MSG.message("the garment's mesh is its shape: fix it, then Simulate")
        else:
            X = shown_shape(context, g)
            for m in g.modifiers:
                if m.type == 'MESH_CACHE':
                    m.show_viewport = m.show_render = False
            set_positions(g, X / 1000.0)
            g[FROM_FRAME_PROP] = int(context.scene.frame_current)   # the next Phase Sim goes on from this frame
            # one way again (user 2026-10-14: Back to Frames dropped, Ctrl+Z is the way back)
            msg = MSG.message("frame {0} is now the garment's shape: fix it, then Simulate (Ctrl+Z puts the frames back)", context.scene.frame_current)
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if g.hide_get():
            g.hide_set(False)
        SEL.deselect_all(context)
        g.select_set(True)
        context.view_layer.objects.active = g
        bpy.ops.object.mode_set(mode=self.mode)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


NOT_SIMULATED_PAIR = ("not simulated yet (or hidden / Off): a placed pair already follows as a mirror image, moving one "
                      "moves the other. This copies a simulated side's shape to its pair")


class AC9_OT_SimMirrorResult(bpy.types.Operator):
    """Give the selected pieces' dressed shape to the other side of their left / right pairs, mirrored (a side grabbed into shape in Simulate, given to the other side). Select the pieces sewn to it too, so their seams stay together. Where the two sides close over each other (an Over on their seam, or buttons between them), the top one lies outside. Nothing is simulated: Simulate goes on from it. Ctrl+Z puts it back"""
    # user 2026-11-04 (DECISIONS cloth-sim-mirror-result-to-pair-2026-11-04): pairs only, a piece cut as one across
    # the center is fixed by hand; no settling run after it
    bl_idname = "ac9_cloth_sim.mirror_result"
    bl_label = "Mirror 3D to Pair"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        # pressable only for a pair whose two sides are on the simulated garment, the reason said otherwise (user
        # 2026-11-11, REVIEW_fable_flat_turn_snap_mirror_ui §3: pressed on placed pieces it refused in a line that
        # did not say their pair already follows as a mirror image). garment_pieces is kept per job (no file read
        # per redraw)
        from .core import mirror_result as MR
        spec = store.get(context)[0]
        g = garment(spec) if spec is not None else None
        sel = SEL.pieces(context)
        if g is None or not has_result(g) or not sel:
            cls.poll_message_set(tx("Select a simulated piece of a left / right pair"))
            return False
        todo, _ = MR.plan(spec, sel, SEL.lead(context))
        if not todo:
            cls.poll_message_set(tx("Select a piece of a left / right pair (both of a pair: click the side to copy last)"))
            return False
        # on the garment as execute takes them: not hidden (Reset: shown as placed), not Off
        hidden = set(hidden_pieces(g, spec) or ())
        off = {pc['name'] for pc in spec['pieces'] if S.piece_state(pc) == 'off_all'}
        have = set(garment_pieces(g)) - hidden - off
        if not any(s_ in have and t_ in have for s_, t_ in todo):
            cls.poll_message_set(NOT_SIMULATED_PAIR)
            return False
        return True

    def execute(self, context):
        from .core import mirror_result as MR
        spec = store.get(context)[0]
        g = garment(spec)
        rng = _piece_ranges(g)
        job = job_of(g)
        if rng is None or job is None:
            self.report({'WARNING'}, MSG.message("The garment's mesh is not its result's: Simulate again first"))
            return {'CANCELLED'}
        todo, notes = MR.plan(spec, SEL.pieces(context), SEL.lead(context))
        hidden = set(hidden_pieces(g, spec) or ())
        states = {pc['name']: S.piece_state(pc) for pc in spec['pieces']}
        ok = []
        for s_, t_ in todo:
            bad = [n for n in (s_, t_) if n not in rng or n in hidden or states.get(n) == 'off_all']
            if bad:
                notes.append(f"{s_} -> {t_}: " + MSG.join(', ', bad) + ": " + NOT_SIMULATED_PAIR)
            else:
                ok.append((s_, t_))
        if not ok:
            self.report({'WARNING'}, MSG.join('; ', (MSG.message(n) for n in notes)) or MSG.message("Select a piece of a left / right pair"))
            return {'CANCELLED'}
        from . import result_reference as RR
        try:
            pidx = RR.open_result(job).index
            flat, F = np.asarray(pidx['flat'], float), np.asarray(pidx['F'])
        except ValueError:
            self.report({'WARNING'}, MSG.message("The result's job folder is not readable: Simulate again first"))
            return {'CANCELLED'}
        freeze(context, g)                               # the frame on screen becomes the garment's mesh
        X = shown_shape(context, g).astype(float)
        cx = PLV.center_x(spec)
        tg = spec.get('guides', {}).get('torso')
        axis = (float(tg['o'][0]), float(tg['o'][1])) if tg else (cx, 0.0)
        over = spec.get('closure_over')
        done = []
        for s_, t_ in ok:
            pl_ = S.pair_plane(spec, s_)
            Xt, how = MR.mirror_piece(X, flat, F, rng[s_], rng[t_], S.mirror_center(spec, pl_, s_), pl_,
                                         S.pair_layout(spec, s_))
            lapped = ""
            # a closure the person marked (an Over on their seam, buttons between them) lies over as Place lays a
            # band's (closure.py order, 2 mm); nothing is guessed from the pattern (user 2026-11-02). A front / back
            # pair has no left / right closure: not laid over
            side_of = {s_: MR.side(X[rng[s_][0]:rng[s_][1]], cx), t_: MR.side(Xt, cx)}.get
            marked, top_pc, _by = MR.closure_top(spec, s_, t_, side_of) if pl_ != 'y' else (False, None, None)
            if marked:
                Xt, n_ = MR.lap(Xt, X[rng[s_][0]:rng[s_][1]], axis, top_pc == t_)
                lapped = MSG.message(", {0} on top", top_pc) if n_ else ""
            elif MR.sewn_together(spec, s_, t_) and over in ('left', 'right'):
                notes.append(f"{s_} / {t_}: not laid over each other (an Over on their seam or buttons between them "
                             f"mark a closure)")
            X[rng[t_][0]:rng[t_][1]] = Xt
            done.append(f"{s_} -> {t_}" + ("" if how == 'same' else MSG.message(" (through the pattern)")) + lapped)
        set_positions(g, X / 1000.0)
        # the seams the copy opened (to a piece not copied with it, or a center seam off the body's center): said,
        # not closed here -- the next Live closes them (user 2026-11-04: no settling run after it)
        opened = MR.opened_seams(X, pidx, rng, [t for _s, t in ok])
        msg = MSG.message("Mirrored {0}: Simulate goes on from it", MSG.join('; ', done))
        if opened:
            msg += MSG.message("; seams now apart: {0} (Simulate closes them; copy the pieces sewn to it with it to keep them)", MSG.join(', ', (
                f"{a}-{b} {gap:.0f} mm" for a, b, gap in opened[:4])))
        if notes:
            msg += MSG.message("; not done: {0}", MSG.join('; ', notes))
        self.report({'WARNING'} if notes or opened else {'INFO'}, msg)
        return {'FINISHED'}


def frames_hide_edits(context):
    """The active object is a dressed garment in Sculpt / Edit Mode while its frames play: what is done by hand does
    not show (the Mesh Cache puts the frame's shape over it). Read by the viewport banner and the Run panel
    (REVIEW_fable_edit_frame_ux_2026-11-02 B: told, not frozen by itself)."""
    ob = context.object
    return (ob is not None and ob.type == 'MESH' and ob.mode in ('SCULPT', 'EDIT')
            and any(m.type == 'MESH_CACHE' and m.name == 'AC9_Drape' and m.show_viewport for m in ob.modifiers))


def frozen(g):
    """The garment's frames are switched off (Fix This Frame, a Reset or a piece moved on it): its mesh is its shape."""
    return g is not None and not any(m.type == 'MESH_CACHE' and m.show_viewport for m in g.modifiers)


def freeze(context, g):
    """Make the result's last shape (or, already frozen, the shape as it is) the garment's own mesh, the frames
    switched off: what is written on the mesh then shows at once, on any frame (user 2026-10-14 b-B: a Reset or a
    piece moved shows the moment it is pressed; the frames are not played again -- Ctrl+Z brings them back)."""
    if frozen(g):
        return
    # the frame kept by a Reset, else the one on screen (user 2026-11-04: until then the last frame, whatever was on
    # screen); kept, so the next Phase Sim goes on from it (phase_point)
    tf = int(g.get(FROM_FRAME_PROP, context.scene.frame_current))
    m_ = _drape(g)
    X = _pc2_frame(bpy.path.abspath(m_.filepath), tf - m_.frame_start) if m_ is not None else None
    X = X * 1000.0 if X is not None and len(X) == len(g.data.vertices) else shown_shape(context, g)
    g[FROM_FRAME_PROP] = tf
    for m in g.modifiers:
        if m.type == 'MESH_CACHE':
            m.show_viewport = m.show_render = False
    set_positions(g, X / 1000.0)


class MeshMismatch(ValueError):
    """The garment's mesh is not its result's: Reset cannot help (it writes into that mesh), Ctrl+Z or Back to Adjusted Shape
    with nothing selected can (draft_tool.pending_refused says only those)."""


@PB.prepared_consumer
def write_placed(context, g, spec, names, h, *, preparation=None):
    """Write the adjusted shapes (hand moves kept) of pieces `names` into the garment's mesh, in place of their part of
    the result (user 2026-10-14 b-A: after a Dress the garment is the one mesh to work on). Returns the names written;
    raises ValueError when the garment's mesh is not its result's (a pattern change not carried yet)."""
    job = job_or_from_mesh(context, g)          # the job folder lost: made from the garment now, as a run does
    if job is None:
        # (Phase Sim would fail the same way: say why, design review 10/28)
        raise ValueError("The garment's result could not be made again from its mesh: no job folder could be "
                         "written next to the .blend or in the temp folder")
    from . import result_reference as RR
    res = RR.open_result(job)                   # unreadable: ResultUnreadable, a ValueError the callers refuse with
    pidx, prev = res.index, res.names
    if len(pidx['flat']) != len(g.data.vertices):
        raise MeshMismatch("The garment's mesh does not match its result (the pattern changed since). Ctrl+Z takes "
                         "the change back; Back to Adjusted Shape with nothing selected puts the whole garment back")
    res = prepare(context, h, shapes_only=True, preparation=preparation)
    pat, tris = res['pat'], res['tris']
    # the placed objects went at the Dress (PLV.drop): made for a moment from the pose, read, and removed again
    made = not PLV.objects(spec)
    if made:
        PLV.build(context, spec, pat, tris, res['X'], res['pairs'])
    try:
        X, took, _ = _hand_placed(spec, pat, list(res['X']), only=set(names))
        X = _mirror_hand(X, took, res['pairs'], spec, pat['names'])
    finally:
        if made:
            PLV.drop(spec)
    offs = list(pidx['offs']) + [len(pidx['flat'])]
    co = np.empty(len(g.data.vertices) * 3, np.float64)
    g.data.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3) * 1000.0
    pn = [str(n) for n in pat['names']]
    done = []
    for n in names:
        if n not in prev or n not in pn:
            continue
        j, i = prev.index(n), pn.index(n)
        Vr = pidx['flat'][offs[j]:offs[j + 1]]
        V = np.asarray(pat[f"V{i}"], np.float64)
        Xi = np.asarray(X[i], np.float64)
        co[offs[j]:offs[j + 1]] = carry_shape(Vr, V, tris[i], Xi, extend=False)
        done.append(n)
    set_positions(g, co / 1000.0)
    return done


def off_shapes(context, g, spec):
    """{piece: (flat mm, triangles, world mm)}: the pieces switched Off that the garment's result has, as on
    screen (not those Reset: their adjusted shape is theirs). Read before a run, which leaves them out of its result;
    kept as their adjusted shape (PLV.keep_shape), so switched On again they come back where they were simulated (user
    2026-11-03: the collar Off, the body run again, the collar On came back at its placement)."""
    rng = _piece_ranges(g) if g is not None and spec else None
    if not rng:
        return {}
    st = {pc['name']: S.piece_state(pc) for pc in spec['pieces']}
    names = [n for n in rng if st.get(n) == 'off_all' and n not in reset_pieces(g)]
    if not names:
        return {}
    from . import result_reference as RR
    try:
        flat = RR.open_result(job_of(g)).index['flat']
    except ValueError:
        return {}
    co = shown_shape(context, g)
    me = g.data
    me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get('vertices', T)
    T = T.reshape(-1, 3)
    out = {}
    for n in names:
        a, b = rng[n]
        t = T[(T >= a).all(1) & (T < b).all(1)] - a
        if len(t) and len(co) == len(flat):
            out[n] = (np.asarray(flat[a:b], np.float64), t, co[a:b])
    return out


# a Reset of some pieces on a dressed garment: those pieces shown as placed objects again (Place, G / R, the pose
# fields, Mirror Placement work on them as before a Dress) and their part of the garment hidden by this modifier (the
# "reposition the selected pattern", user 2026-10-20). The next Simulate writes the objects' shapes into the garment
# (flush_placed), takes them away and sews those pieces on from there.
HIDE_MOD = "AC9_ResetHidden"
HIDE_GROUP = "AC9_reset_hidden"


def _piece_ranges(g):
    """{piece: (first vertex, end)} of the garment's mesh, from its job (None when the job does not fit the mesh)."""
    job = job_of(g)
    if not job:
        return None
    from . import garment_view as GV
    if GV.fits(g, job) is False:                   # the folder is another result than the mesh shown
        return None
    from . import result_reference as RR
    try:
        res = RR.open_result(job)
        if len(res.index['flat']) != len(g.data.vertices):
            return None
        return res.piece_ranges()
    except ValueError:
        return None


# Which pieces are drawn as placed objects and which on the garment: decided here only (Fable review 2026-10-24
# REVIEW_fable_overlay_placket_shoulder §A). The garment's RESET_PROP is the state; the Mask modifier, the placed
# objects' visibility and ac9_piece_names follow from it and are not read as state.

def garment_pieces(g):
    """The pieces the garment's result has (its job's names; [] with no result), read once per job. When the job does
    not describe the garment's mesh (garment_view.fits), the mesh's names: the mesh is what is shown."""
    job = job_of(g)
    if job is not None:
        from . import garment_view as GV
        if GV.fits(g, job) is False:
            job = None
    if job is None:
        if not has_result(g):
            return frozenset()
        # the job folder lost (.blend opened alone): the names the garment keeps, read once per garment and names
        job = ('blend', g.name, str(g.get('ac9_piece_names', '[]')))
        hit = _gp.get(job)
        if hit is None:
            while len(_gp) >= 8:
                _gp.pop(next(iter(_gp)))
            hit = _gp[job] = frozenset(str(n) for n in json.loads(job[2]))
        return hit
    hit = _gp.get(job)
    if hit is None:
        from . import result_reference as RR
        try:
            nm = RR.open_result(job).names
        except ValueError:
            nm = [str(n) for n in json.loads(g.get('ac9_piece_names', '[]'))]
        while len(_gp) >= 8:                       # per job: two dressed garments drawn in turn do not read again
            _gp.pop(next(iter(_gp)))
        hit = _gp[job] = frozenset(nm)
    return hit


_gp = {}                                           # job folder -> the pieces of its result


def shown_as_placed(g, spec):
    """None with no result on the garment (the placement stage: every piece is its adjusted shape). Else the pieces
    drawn as their placed objects instead of on the garment: those put back (RESET_PROP: Back to Adjusted Shape, Part to
    Seam, Band on Edge, Settle) and those the result does not have, each when it has a placed object."""
    from . import display_state as DS
    return DS.placed_names(spec, g)


def hidden_pieces(g, spec):
    """The pieces whose part of the garment is hidden (placed objects shown for them instead)."""
    sp = shown_as_placed(g, spec)
    if not sp:
        return []
    have = garment_pieces(g)
    return sorted(n for n in sp if n in have)


def set_shown_as_placed(g, spec, names):
    """Pieces `names` put back to their adjusted shapes on the dressed garment g (RESET_PROP), and the garment's
    hiding made to match: every tool that changes the set calls this, the drawing reads shown_as_placed."""
    names = sorted(set(names))
    from . import control_basis as CB
    values = CB.basis(g)
    for n in names:
        if n in values:
            values[n] = CB.PLACED
    CB.publish(bpy.context, g, values)
    CB.clear_pose(g, names)
    if names:
        g[RESET_PROP] = json.dumps(names, ensure_ascii=False)
    elif RESET_PROP in g:
        del g[RESET_PROP]
    sync_hidden(g, spec)


def sync_hidden(g, spec):
    """The garment's Mask made to match shown_as_placed (after placed objects were made again or removed)."""
    from . import display_state as DS
    DS.apply(bpy.context, spec)


def hide_pieces(g, names):
    """Hide the garment's vertices of pieces `names` (a Mask modifier on a vertex group, first in the stack); none:
    the modifier and the group go."""
    # The mesh owns display membership, even when the external job is absent.
    ids = None
    if names:
        pa = g.data.attributes.get('ac9_piece')
        pn = json.loads(g.get('ac9_piece_names', '[]'))
        if pa is not None and pa.domain == 'FACE' and len(pa.data) == len(g.data.polygons):
            fp = np.empty(len(pa.data), np.int32)
            pa.data.foreach_get('value', fp)
            chosen = {i for i, n in enumerate(pn) if n in names}
            offv, onv = set(), set()
            for face in g.data.polygons:
                (offv if int(fp[face.index]) in chosen else onv).update(face.vertices)
            ids = sorted(offv - onv)
    vg = g.vertex_groups.get(HIDE_GROUP)
    m = g.modifiers.get(HIDE_MOD)
    if not names or ids is None or not ids:
        if m is not None:
            g.modifiers.remove(m)
        if vg is not None:
            g.vertex_groups.remove(vg)
        return
    if vg is not None:
        g.vertex_groups.remove(vg)
    vg = g.vertex_groups.new(name=HIDE_GROUP)
    vg.add(ids, 1.0, 'REPLACE')
    if m is None:
        m = g.modifiers.new(HIDE_MOD, 'MASK')
    m.vertex_group = HIDE_GROUP
    m.invert_vertex_group = True
    _thickness_last(g)


@PB.prepared_consumer
def reset_to_placed(context, g, spec, names, h, *, preparation=None):
    """Pieces `names` of the dressed garment g back to their adjusted shapes: shown as placed objects (only these and
    the pieces Reset before) and hidden on the garment. While its frames play they go on playing for the other pieces
    (user 2026-11-04), the frame on screen kept for the next Phase Sim to go on from (FROM_FRAME_PROP, the latest
    Reset's); flush_placed writes the shapes into the garment then. Returns the names written."""
    if not frozen(g):
        g[FROM_FRAME_PROP] = int(context.scene.frame_current)
    done = write_placed(context, g, spec, names, h, preparation=preparation)
    allr = sorted(set(reset_pieces(g)) | set(done))
    res = prepare(context, h, shapes_only=True, preparation=preparation)
    PLV.build(context, spec, res['pat'], res['tris'], res['X'], res['pairs'], only=set(allr))
    set_shown_as_placed(g, spec, allr)
    return done


@PB.prepared_consumer
def flush_placed(context, g, h, new_placed=None, *, preparation=None):
    """Before a Simulate / Continue / Live on garment g: the placed objects of pieces Reset on it (moved, placed or
    not) written into its mesh -- their pose synced into the spec first -- then the objects and the hiding go. The
    run then starts those pieces from that shape, as after a Reset. Returns the pieces written ([] if none).
    new_placed: a dict filled with {piece: (flat V, triangles, X world mm)} of the moved pieces the garment's
    result does not have, for prepare(new_placed=...) of the same run (passed, not kept: design review 10/24)."""
    if g is None:
        return []
    spec = store.get(context)[0]
    obs = PLV.objects(spec)
    # a piece the result does not have, shown as its placed object (placed after the garment was simulated): sewn on
    # from that shape as a piece Reset is (user 2026-10-25 b-2: the shape seen is the start; one made before
    # placement.give_shape marked them was started from its placement, its fold lost)
    if job_of(g) is not None:
        have = garment_pieces(g)
        # simulated pieces only: one switched Off keeps its placed object but is not sewn on (design review 10/25)
        st = {pc['name']: S.piece_state(pc) for pc in spec['pieces']}
        extra = [n for n in obs if n not in have and n not in reset_pieces(g) and st.get(n) in ('active', 'freeze')]
        if extra:
            set_shown_as_placed(g, spec, set(reset_pieces(g)) | set(extra))
    names = [n for n in reset_pieces(g) if n in obs]
    if not names:
        hide_pieces(g, [])
        return []
    sp = PLV.sync_pose(context, spec)
    if sp is not None:
        store.put(context, sp)
        PB.replan_source(preparation)
        spec = sp
    freeze(context, g)
    done = write_placed(context, g, spec, names, h, preparation=preparation)
    # a piece not in the garment's result (Off at the Dress, On now) moved to its seams by Part to Seam / Band on
    # Edge: its shape kept for prepare, which starts it there (user 2026-10-24, DECISIONS
    # cloth-sim-seam-tools-any-state-settle-2026-10-24); write_placed has no place for it in the garment's mesh
    new = [n for n in names if n not in done] if new_placed is not None else []
    if new:
        res = prepare(context, h, shapes_only=True, preparation=preparation)
        # the mirrored half of a pair has no object of its own: its leading side is read (written into the garment
        # already, so not in new) and mirrored by _mirror_hand. Without it a Reset pair's mirrored half started from
        # the placement rule's mirror, not from the side shown on screen
        mates = {b if a == n else a for n in new for a, b in S.placement_pairs(spec) if n in (a, b)}
        X, took, _ = _hand_placed(spec, res['pat'], list(res['X']), only=set(new) | mates)
        X = _mirror_hand(X, took, res['pairs'], spec, res['pat']['names'])
        pn = [str(n) for n in res['pat']['names']]
        for n in new:
            if n in pn:
                i = pn.index(n)
                if i in took or any(i in pr and (pr[0] in took or pr[1] in took) for pr in res['pairs']):
                    new_placed[n] = (np.asarray(res['pat'][f"V{i}"], float).copy(), np.asarray(res['tris'][i]).copy(),
                                      np.asarray(X[i], float).copy())
    PLV.drop(spec)
    hide_pieces(g, [])
    return done


@PB.prepared_consumer
def reset_result(context, *, names=None, to_guide=False, report=None, preparation=None):
    """Back to Adjusted Shape as a child operation; the outer owner commits every preparation once."""
    report = report or (lambda kinds, message: None)
    spec = store.get(context)[0]
    if names is None:
        from . import placement as PL
        on = {pc['name'] for pc in spec['pieces'] if pc.get('enabled', True)} & set(spec.get('placement', {}))
        names = sorted(PL.with_pairs(spec, PL.selected_pieces(context)) & on)
    restored = []
    result = _reset_shapes(context, names, to_guide, report, restored, preparation)
    if result == {'FINISHED'}:
        PLV.forget_before_seam(spec, restored)
        from . import piece_move as PM
        PM.clear(context)
    else:
        preparation.cancel()
    return result


REFIT_GAP_MM = 5.0


def _refit_notes(context, report, back, preparation=None):
    """After Back to Adjusted Shape over a simulation: a piece moved to its seams (Part to Seam) whose partners came back to
    their own adjusted shapes is not followed (as Part to Seam does not follow a partner moved after); said in one line
    when its sewn points are now REFIT_GAP_MM or more off (a collar fitted to a simulated bodice, the bodice back to
    where it was placed). Only the partners it was fitted to as the dressed garment showed them count, and of those
    the ones this press took off the result (`back`): a gap to a partner fitted as placed is the piece's own hand
    move after it, there before the simulation too. Returns the pieces named."""
    from . import place_seam as PS
    from . import units as U
    spec = store.get(context)[0]
    back = set(back)
    # the partners it was fitted to on the dressed garment (a file from before this was kept: all its partners)
    fitted = {}
    for o in PLV.objects(spec).values():
        if o.get(PS.SEAM_PROP) and o.get(PLV.PROP):
            try:
                d = json.loads(o[PS.SEAM_PROP])
            except (TypeError, ValueError):
                continue                    # not a Part to Seam record (a mark set some other way)
            if not isinstance(d, dict):
                continue
            fitted[o[PLV.PROP]] = d['dressed'] if 'dressed' in d else d.get('partners', [])
    fitted = {n: [p for p in ps if p in back] for n, ps in fitted.items()}
    fitted = {n: ps for n, ps in fitted.items() if ps}
    if not fitted:
        return []
    got, _why = PS.shapes(context, spec, preparation=preparation)
    if got is None:
        return []
    pat, _t, X = got
    pn = [str(n) for n in pat['names']]
    st = np.asarray(pat['stitch']).reshape(-1, 4)
    named = []
    for n, partners in sorted(fitted.items()):
        if n not in pn:
            continue
        i = pn.index(n)
        g = []
        for p0, v0, p1, v1 in st.astype(int).tolist():
            if p0 == i and p1 != i and pn[p1] in partners:
                g.append(float(np.linalg.norm(X[i][v0] - X[p1][v1])))
            elif p1 == i and p0 != i and pn[p0] in partners:
                g.append(float(np.linalg.norm(X[i][v1] - X[p0][v0])))
        if g and float(np.median(g)) >= REFIT_GAP_MM:
            named.append(n)
            report({'WARNING'}, MSG.message("{0}: its partners ({1}) are back where they were placed, its seams {2} apart; "
                                   "Part to Seam again if needed", n, MSG.join(', ', partners),
                                   U.fmt(bpy.context, float(np.median(g)))))
    return named


def _reset_shapes(context, names, to_guide, report, restored_out, preparation):
    props = context.scene.ac9_cloth_sim
    spec, _ = store.get(context)
    if not to_guide:
        from . import placement as PL_
        spec = PL_.sync(context, preparation=preparation)
    PLV.leave_edit(context)
    # Names were resolved before the Move Piece handle or any shape is replaced.
    # Restore both live and archived adjusted shapes before write_placed reads them.
    # This also works on a piece added after the garment was simulated.
    # After a simulation the adjusted shapes come back as they were when it started: Part to Seam's fit and the hand
    # moves after it in (user 2026-11-19, DECISIONS cloth-sim-back-to-placed-pre-sim-2026-11-19; the Dress kept them,
    # placed_view.keep). Before one, Back to Adjusted Shape still takes Part to Seam's fit off (10/29). Putting the shape from
    # before Part to Seam back here lost both: a placket fitted and moved 20 mm came back 107.6 mm off.
    simulated = has_result(garment(spec))
    try:
        reset_names = names or ({pc['name'] for pc in spec['pieces'] if pc.get('enabled', True)}
                               & set(spec.get('placement', {})))
        if not names and not to_guide and not simulated:
            # the whole garment is never refused (2026-11-01, Fable review b-1): a piece whose shape from before
            # Part to Seam cannot come back stays as it is now, said in one line
            kept = []
            for n_ in sorted(reset_names):
                try:
                    PLV.check_before_seam(spec, [n_])
                except ValueError:
                    kept.append(n_)
            if kept:
                reset_names = set(reset_names) - set(kept)
                report({'WARNING'}, MSG.message("{0}: kept as it is (its pattern changed after Part to Seam)",
                                            MSG.join(', ', kept)))
        # computed shapes (a Local Sim's, one kept while Off) are not the user's: made from the numbers again
        # (user 2026-11-04: Back to Adjusted Shape left three pieces in an earlier result's shape)
        from . import placement as PL_
        reset_names = PL_.with_pairs(spec, set(reset_names))
        local_inputs = set() if to_guide else PLV.restore_local_inputs(spec, reset_names)
        PLV.drop_sim_shapes(spec, reset_names - local_inputs)
        restored = ([] if to_guide or simulated else
                    PLV.restore_before_seam(spec, reset_names - local_inputs, consume=False))
        restored_out[:] = restored
    except ValueError as exc:
        report({'ERROR'}, MSG.exception_message(exc))
        return {'CANCELLED'}
    if restored:
        sp = PLV.sync_pose(context, spec)
        if sp is not None:
            store.put(context, sp)
            PB.replan_source(preparation)
            spec = sp
    g = garment(spec)
    if g is not None and context.object == g and context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')          # Fix This Frame's Sculpt / Edit Mode on the result
    from . import control_basis as CB
    if names and g is not None and (not has_result(g) or any(CB.basis(g).get(n) == CB.UNKNOWN for n in names)):
        # An explicit return resolves only its selected pieces, even in an unclassified legacy merged shape.
        from . import placement as PL_
        res = prepare(context, props.mesh_size, shapes_only=True, placed_only=True, preparation=preparation)
        PLV.build(context, spec, res['pat'], res['tris'], res['X'], res['pairs'], only=set(names))
        set_shown_as_placed(g, spec, set(reset_pieces(g)) | set(names))
        return {'FINISHED'}
    if names and has_result(g):
        # these pieces only, on the garment itself (user 2026-10-14 b-A / b-B): the result's last shape frozen as
        # the garment's mesh and these pieces' part of it put back to their adjusted shapes, at once; the next
        # Simulate goes on from it and sews them on.
        # 2026-10-20: shown as placed objects again (Place / G / R move them), their part of the garment hidden
        from . import placement as PL
        spec, given = PL.give_shape(context, spec, names, preparation=preparation)
        names = [n for n in names if n not in given]
        try:
            done = reset_to_placed(context, g, spec, names, props.mesh_size, preparation=preparation) if names else []
        except ValueError as exc:
            report({'ERROR'}, MSG.exception_message(exc))
            return {'CANCELLED'}
        done = list(done) + given
        n = len(reset_pieces(g))
        MSG.set_status(props, MSG.message("{0}{1} back to the adjusted shape (Place or G / R moves them); the next Simulate run sews {2} piece(s) on, the rest goes on", ', '.join(done[:4]), ' ...' if len(done) > 4 else '', n))
        report({'INFO'}, MSG.current_message(props))
        if simulated:
            _refit_notes(context, report, done, preparation)
        return {'FINISHED'}
    # the pieces on the result now (not Reset): the ones this press takes off it
    worn = set(garment_pieces(g)) - set(reset_pieces(g)) if simulated else set()
    # Materialize first: a failed build must leave the result and its cache intact.
    if spec.get('placement') and props.body is not None:
        from . import placement as PL
        if PL.show_placed(context, placed_only=True, report=report, preparation=preparation) != {'FINISHED'}:
            return {'CANCELLED'}
    # the whole garment: the result off (the job folder stays), the adjusted shapes shown
    if g is not None:
        preparation.retire_after_commit(g)
    MSG.set_status(props, MSG.message("Back to adjusted shape: the next Simulate run dresses from the adjusted shapes"))
    report({'INFO'}, MSG.current_message(props))
    if simulated:
        _refit_notes(context, report, worn, preparation)
    return {'FINISHED'}


class AC9_OT_SimReset(bpy.types.Operator):
    """After a simulation: return to the adjusted shapes as they were when it started (Part to Seam, Band on Edge and hand moves kept). With no simulation: return to the prepared shapes before Part to Seam and Band on Edge, keeping hand moves, mesh edits and folds. Selected pieces only; nothing selected returns the whole garment. Back to Placed Shape also discards hand moves"""
    bl_idname = "ac9_cloth_sim.reset"
    bl_label = "Back to Adjusted Shape"
    bl_options = {'REGISTER', 'UNDO'}
    to_guide: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        spec = store.get(context)[0]
        if spec is None or AC9_OT_SimDress.running():
            return False
        return garment(spec) is not None or bool(PLV.objects(spec))

    def _names(self, context, spec):
        """The selected pieces that are on and placed, with their pairs ([] = the whole garment)."""
        from . import placement as PL_
        on = {pc['name'] for pc in spec['pieces'] if pc.get('enabled', True)} & set(spec.get('placement', {}))
        return sorted(PL_.with_pairs(spec, PL_.selected_pieces(context)) & on)

    def invoke(self, context, event):
        # the whole garment over a result asks first (dressing it again takes a while); a few pieces do not
        spec = store.get(context)[0]
        if not self._names(context, spec) and has_result(garment(spec)):
            return context.window_manager.invoke_confirm(
                self, event, title="The whole garment back to its adjusted shape?",
                message="The result is taken off and the next simulation dresses from the adjusted shapes (its job "
                        "folder stays; Ctrl+Z brings it back). Select pieces first to put back only those",
                confirm_text="Back to Adjusted Shape")
        return self.execute(context)

    def execute(self, context):
        try:
            return reset_result(context, to_guide=self.to_guide, report=self.report)
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, MSG.exception_message(exc))
            return {'CANCELLED'}


class AC9_OT_SimCollider(bpy.types.Operator):
    """Use the selected objects (a garment already simulated, an accessory) as static collision objects for the next simulation, or stop using them"""
    bl_idname = "ac9_cloth_sim.collider"
    bl_label = "Collision"
    bl_options = {'REGISTER', 'UNDO'}

    use: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return any(ob.type == 'MESH' for ob in context.selected_objects)

    def execute(self, context):
        n = 0
        for ob in context.selected_objects:
            if ob.type != 'MESH':
                continue
            if self.use:
                ob[COLLIDER_PROP] = True
            elif COLLIDER_PROP in ob:
                del ob[COLLIDER_PROP]
            n += 1
        from . import silhouette
        silhouette.initialize_position(context)
        self.report({'INFO'}, MSG.message("{0} object(s) {1} collision objects for Simulate", n, 'now' if self.use else 'no longer'))
        return {'FINISHED'}


def _latency_changed(self, context):
    from . import latency_trace
    latency_trace.sync(self, context)


def _experimental_changed(self, context):
    _latency_changed(self, context)
    from . import toolbar                       # the experimental tools (the garment buttons) in or out of the toolbar
    toolbar.sync(context)


class AC9ClothSimPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    simulation_work_dir: bpy.props.StringProperty(
        name=JA.WORK_LABEL, description=JA.WORK_HELP, subtype='DIR_PATH', default='')

    newton_python: bpy.props.StringProperty(
        name="Newton Python", subtype='FILE_PATH',
        description="python.exe of an environment with newton and warp-lang (development setup; empty: the "
                    "release's bundled ones in Blender's own Python)",
        default="")

    # the frames on the timeline after a run (the job's drape.pc2 and the stages' frames), or only the shape when it
    # stopped (drop_frames: Simulate still goes on from it); one switch, off by default (user 2026-11-29). The old
    # keep_cache / keep_all_frames values are read once (_migrate_keep_frames) from the two hidden ones below.
    # The solver holds at most newton_vbd._LastFrames.cap frames and says where it stopped keeping
    keep_frames: bpy.props.BoolProperty(
        name=KEEP_FRAMES_NAME,
        description="On: every frame from the start of a Simulate run until you stop it stays on the timeline to play "
                    "back (the longer it runs, the more disk it takes). Off: only the shape when it stops is kept. A "
                    "run that fails keeps its frames either way, to show where it went wrong. For this computer, not "
                    "per file",
        default=False)

    # the two switches Keep Simulate Frames replaced (user 2026-11-29), registered only so their saved values load
    # (AddonPreferences has no ID properties to read an unregistered value from); never drawn
    keep_cache: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    keep_all_frames: bpy.props.BoolProperty(default=False, options={'HIDDEN'})

    # the older runs' folders of each garment deleted once a newer one is there (blend_record.auto_clean, user
    # 2026-11-22): on keeps every run, for those who compare runs while trying the solver
    keep_old_runs: bpy.props.BoolProperty(
        name="Keep Old Runs",
        description="Keep the folder of every run beside the .blend. Off: only the latest run of each garment is "
                    "kept, the older runs' folders are deleted. The .blend holds the result either way; a deleted "
                    "folder only takes its frames with it",
        default=False)

    # one switch for the three ways a run starts sooner (user 2026-11-22, DECISIONS cloth-sim-fast-start-2026-11-22):
    # the waiting solver (_standby_start, standby_wake; about 200 MB of GPU memory, 3 to 5 s sooner), the Live
    # model kept between runs (resident_live; about 0.5 GB per garment, a press after a piece move 3.4 -> 1.5 s on a
    # T-shirt) and the next Live built ahead after a pattern edit (build_ahead.py). Each needed the one before it,
    # so of the 8 ways to set the three, 4 meant something; the one escape left is off for a GPU short of memory
    fast_start: bpy.props.BoolProperty(
        name=FAST_START_NAME,
        description="Start the simulation sooner: the solver is started ahead and waits, keeps the garment of the "
                    "last Simulate run, and after a pattern edit builds the next Simulate run in the background. Uses more "
                    "GPU memory, and Blender may pause briefly after an edit. Off: every run starts the solver anew "
                    "(for a GPU short of memory)",
        default=True, update=_keep_ready_changed)

    # the how-to lines in the panels ("Pick pieces, press on a guide, ..."), on for a first user; off once known
    # (user 2026-11-04: the panels are easier to read without them)
    show_hints: bpy.props.BoolProperty(
        name="Show Hints",
        description="Show the how-to lines in the panels (what to press next)",
        default=True)
    # a refused press or key in the 3D view or the pattern view says why by the cursor as well as in the status bar
    # (notice.py; user 2026-11-30: on by default, can be turned off)
    cursor_notes: bpy.props.BoolProperty(
        name="Show Refusals by the Cursor",
        description="When an action in the 3D view or the pattern view cannot be done, show why next to the cursor "
                    "as well as in the status bar",
        default=True)

    # the features still being tried (user 2026-11-12, 0.2.0): Phase Sim, Seam Pull, the pieces'
    # Layer field, the pieces' roles (user 2026-11-22) and the garment buttons (user 2026-11-29) are drawn only with
    # this on; off, a first user sees Simulate
    # at the center. Local Sim has no button any more (user 2026-11-22)
    experimental: bpy.props.BoolProperty(
        name="Experimental Features",
        description="Show the features still being tried: Phase Sim, how a seam is pulled, the pieces' Layer, the "
                    "pieces' roles and the garment buttons",
        default=False, update=_experimental_changed)

    # the unit a new garment's scene starts in, kept from the last press of Setup's Units row (user 2026-11-28: a
    # new file was mm every time and had to be set to cm again); a scene whose units someone set is left
    default_unit: bpy.props.EnumProperty(
        name="Units",
        description="The unit a new garment starts in, when the scene still has the default units. Pressing a unit "
                    "in Setup sets it",
        items=[('MM', "mm", ""), ('CM', "cm", ""), ('M', "m", ""), ('IN', "in", "")], default='MM')

    latency_recording: bpy.props.BoolProperty(
        name="Record UI Timing",
        description="Record local operation durations, stalls, 3D clicks and solver steps for troubleshooting; "
                    "no automatic upload. Logs older than 7 days are deleted",
        default=False, update=_latency_changed)

    def draw(self, context):
        self.layout.row().prop(self, "default_unit", expand=True)
        self.layout.prop(self, "keep_frames")
        self.layout.prop(self, "keep_old_runs")
        self.layout.prop(self, "show_hints")
        self.layout.prop(self, "cursor_notes")
        self.layout.prop(self, "experimental")
        from . import latency_trace
        latency_trace.draw_settings(self.layout, self)
        # the hotkeys, on / off and the key itself changed in place (live_key.py; user 2026-11-23)
        _LK.draw_prefs(self.layout, context)


class AC9_OT_OpenLatencyLogs(bpy.types.Operator):
    """Open the local responsiveness log folder"""
    bl_idname = 'ac9_cloth_sim.open_latency_logs'
    bl_label = 'Open Timing Logs'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return experimental(context)

    def execute(self, context):
        from . import latency_trace
        path = latency_trace.root()
        path.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.path_open(filepath=str(path))
        return {'FINISHED'}


class AC9_OT_SimDeleteCache(bpy.types.Operator):
    """Delete the frames of the last Simulate run and their files: the garment keeps the shape it shows, and Simulate
    still goes on from it. The frames cannot be brought back (Ctrl+Z gives the shape back, not the frames)"""
    # "Delete Frames", was "Delete Cache" (user 2026-11-29); the bl_idname is kept
    bl_idname = "ac9_cloth_sim.delete_cache"
    bl_label = DELETE_FRAMES_NAME
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        spec = store.get(context)[0]
        if spec is None or AC9_OT_SimDress.running():
            return False
        g = garment(spec)
        if g is None or not any(m.type == 'MESH_CACHE' for m in g.modifiers):
            cls.poll_message_set(tx("No frames: Simulate with {0} on", tx(KEEP_FRAMES_NAME)))
            return False
        return True

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event, title=tx(DELETE_FRAMES_NAME),
                                                     message=tx("Delete the Simulate frames. The garment keeps the shape shown"),
                                                     confirm_text="Delete")

    def execute(self, context):
        spec, _ = store.get(context)
        g = garment(spec)
        had = any(m.type == 'MESH_CACHE' for m in g.modifiers)
        n = drop_frames(context, g)
        # a cache whose files are gone already (a copy of the file, its job folder shared): the modifier goes, 0 files
        if not n and any(m.type == 'MESH_CACHE' for m in g.modifiers) or not had:
            self.report({'WARNING'}, MSG.message("Nothing deleted"))
            return {'CANCELLED'}
        MSG.set_status(context.scene.ac9_cloth_sim, MSG.message("frames deleted ({0} files), the shape shown kept", n))
        self.report({'INFO'}, MSG.current_message(context.scene.ac9_cloth_sim))
        return {'FINISHED'}


class AC9_OT_SimCleanUp(bpy.types.Operator):
    """Delete the folders of the older Simulate runs of this file's garments (beside the .blend and in the temporary
    folders). The latest run of each garment is kept, and the garments' shapes and frames do not change. Deleted at
    once, not to the Recycle Bin"""
    # "Delete Old Runs", was "Clean Up" (user 2026-11-29); the bl_idname is kept
    bl_idname = "ac9_cloth_sim.clean_up_runs"
    bl_label = DELETE_OLD_RUNS_NAME

    @classmethod
    def poll(cls, context):
        if AC9_OT_SimDress.running():
            cls.poll_message_set(tx("A simulation is running"))
            return False
        return True

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event, title=tx(DELETE_OLD_RUNS_NAME),
                                                     message="The older runs' folders are deleted",
                                                     confirm_text="Delete")

    def execute(self, context):
        n, freed = BR.clean_up()
        if not n:
            self.report({'INFO'}, MSG.message("No old runs to delete"))
            return {'CANCELLED'}
        MSG.set_status(context.scene.ac9_cloth_sim, MSG.message("{0} old run(s) deleted, {1:.0f} MB freed", n, freed / 1e6))
        self.report({'INFO'}, MSG.current_message(context.scene.ac9_cloth_sim))
        return {'FINISHED'}


class AC9_OT_SimLog(bpy.types.Operator):
    """Show the simulation log of the last Simulate run: the mesh of each stage, a shape carried from
    another mesh, the stages and the result (also in the Text AC9_ClothSim_Log and the job's log.jsonl)"""
    bl_idname = "ac9_cloth_sim.log"
    bl_label = "AC9 Simulation Log"

    def _job(self, context):
        from . import result_reference as RR
        candidates = [(ob, ref.path) for ob in bpy.data.objects
                      if (ref := RR.resolve(ob, display=True)) is not None and ref.is_directory]
        active = next((path for ob, path in candidates if ob == context.active_object), None)
        return active if active is not None else max((path for ob, path in candidates), default=None)

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=520)

    def draw(self, context):
        import textwrap
        job = self._job(context)
        rows = simlog.lines(job, 30) if job else []
        if not rows:
            tb = bpy.data.texts.get(LOG_TEXT)
            rows = [ln.body for ln in tb.lines if ln.body][-30:] if tb else []
        col = self.layout.column(align=True)
        if job:
            col.label(text=os.path.basename(job), icon='FILE_FOLDER')
        if not rows:
            col.label(text_ctxt=CTX, text="No log yet (Simulate writes it)")
        for r in rows:
            for i, ln in enumerate(wrap(r, 80) or ['']):
                col.label(text=ln if i == 0 else '    ' + ln)

    def execute(self, context):
        return {'FINISHED'}


CLASSES = (AC9ClothSimPreferences, AC9_OT_SimDress, AC9_OT_SimEditFrame, AC9_OT_SimMirrorResult, AC9_OT_SimReset, AC9_OT_SimCollider,
           AC9_OT_SimLog, AC9_OT_SimDeleteCache, AC9_OT_SimCleanUp, AC9_OT_OpenLatencyLogs)


def register():
    JA.register()
    BR.register()
    for c in CLASSES:
        bpy.utils.register_class(c)
    for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if _stop_on_load not in handlers:
            handlers.append(_stop_on_load)
    if _stop_live_on_save not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(_stop_live_on_save)
    for h in [h for h in bpy.app.handlers.undo_post if getattr(h, '__name__', '') == '_drop_missing_cache']:
        bpy.app.handlers.undo_post.remove(h)
    bpy.app.handlers.undo_post.append(_drop_missing_cache)
    for h in [h for h in bpy.app.handlers.load_post if getattr(h, '__name__', '') == '_relink_jobs']:
        bpy.app.handlers.load_post.remove(h)
    bpy.app.handlers.load_post.append(_relink_jobs)
    for h in [h for h in bpy.app.handlers.load_post if getattr(h, '__name__', '') == '_wake_on_load']:
        bpy.app.handlers.load_post.remove(h)
    _migrate_keep_frames()


def unregister():
    _stop_on_load()
    JA.unregister()
    BR.unregister()
    if _stop_live_on_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(_stop_live_on_save)
    for h in [h for h in bpy.app.handlers.load_post if getattr(h, '__name__', '') == '_wake_on_load']:
        bpy.app.handlers.load_post.remove(h)
    for t in (_wake_now, _standby_idle, _watch_run_window, _preload_tick):
        if bpy.app.timers.is_registered(t):
            bpy.app.timers.unregister(t)
    for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
        if _stop_on_load in handlers:
            handlers.remove(_stop_on_load)
    for h in [h for h in bpy.app.handlers.load_post if getattr(h, '__name__', '') == '_relink_jobs']:
        bpy.app.handlers.load_post.remove(h)
    for h in [h for h in bpy.app.handlers.undo_post if getattr(h, '__name__', '') == '_drop_missing_cache']:
        bpy.app.handlers.undo_post.remove(h)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
