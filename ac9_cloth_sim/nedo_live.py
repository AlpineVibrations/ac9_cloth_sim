# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender preview and editable inputs for the NeDO Live modal operator."""

import copy
import json

import bpy
from bpy_extras.view3d_utils import region_2d_to_location_3d, region_2d_to_origin_3d, region_2d_to_vector_3d
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils.bvhtree import BVHTree
import numpy as np

from . import messages as MSG, piece_hide, store, view_visibility
from .core import recipe, result_names as RN, spec as S


def stitch_candidates(pattern):
    """Return one row per pair and seam that can sew it, including disabled seams."""
    keys = [key for key in ('stitch', 'stitch_off', 'stitch_shared') if key in pattern]
    return np.vstack([pattern[key] for key in keys]), np.concatenate([pattern[key + '_seam'] for key in keys])


class Controls:
    """Allow only edits the assembled model can represent with its current vertex order."""

    def __init__(self, owner, run, names, *, ease):
        self.owner = owner
        self.run = run
        self.names = names
        self.ease = ease
        self.spec = S.loads(owner.body)
        self.locked = self._locked_spec(self.spec)
        self.gravity = None
        self.changed = True
        self.seams_off = frozenset()
        self.seams_at_start = frozenset(str(sm['id']) for sm in self.spec['seams'] if not sm.get('enabled', True))
        self.nonstraight = {str(sm['id']) for sm in self.spec['seams'] if sm.get('path')}
        self.nonstraight.update(str(sm['id']) for sm, _, _ in S.seam_folds(self.spec, enabled_only=False))

    def _locked_spec(self, spec):
        locked = copy.deepcopy(spec)
        for seam in locked['seams']:
            seam.pop('enabled', None)
            seam.pop('source', None)
        for piece in locked['pieces']:
            if piece['name'] in self.names and S.piece_state(piece) != 'off_all':
                S.set_piece_state(piece, 'active')
        folds = []
        for fold in locked.get('folds', []):
            key = f"{fold.get('piece')}|{fold.get('line')}"
            if key in self.run.fold_lines and fold.keys() <= {'piece', 'line', 'deg', 'side'}:
                continue
            folds.append(fold)
        locked['folds'] = folds
        return locked

    def sample(self, context):
        self.owner.require(context, content=False)
        current = store.edit_owner(context)
        if current.body != self.owner.body:
            spec = S.loads(current.body)
            if self._locked_spec(spec) != self.locked:
                raise MSG.error(ValueError, "The pattern changed during simulation. Start the simulation again.")
            self.owner, self.spec, self.changed = current, spec, True
        gravity = context.scene.ac9_cloth_sim.live_gravity
        if self.changed or gravity != self.gravity:
            self.seams_off = frozenset(str(sm['id']) for sm in self.spec['seams'] if not sm.get('enabled', True))
            if self.ease and self.seams_off != self.seams_at_start:
                raise MSG.error(ValueError, "Change seams that use Ease before starting Live.")
            if (self.seams_at_start - self.seams_off) & self.nonstraight:
                raise MSG.error(ValueError, "NeDO cannot enable a seam fold or a shaped seam path during Live.")
            self.run.update_live(seams_off=self.seams_off, folds=recipe.fold_deg(self.spec, self.names),
                                 frozen=recipe.frozen(self.spec, self.names), gravity=gravity)
            self.gravity, self.changed = gravity, False

    def write_result(self, directory, migration):
        """Preserve the final controls and the index's active/disabled seam correspondence."""
        with np.load(directory / RN.PATTERN, allow_pickle=False) as data:
            pattern = dict(data)
        rows, ids = stitch_candidates(pattern)
        off = np.isin(ids, tuple(self.seams_off))
        with np.load(directory / RN.INDEX, allow_pickle=False) as data:
            index = dict(data)
        pairs = index['offs'][rows[:, (0, 2)]] + rows[:, (1, 3)]
        # One primary seam per pair in the result, preferring an enabled owner.
        order = np.argsort(off, kind='stable')
        _, first = np.unique(pairs[order], axis=0, return_index=True)
        primary = order[first]
        on, disabled = primary[~off[primary]], primary[off[primary]]
        shared = np.setdiff1d(np.arange(len(rows)), primary)
        pattern.update(stitch=rows[on], stitch_seam=ids[on], stitch_off=rows[disabled], stitch_off_seam=ids[disabled],
                       stitch_shared=rows[shared], stitch_shared_seam=ids[shared])
        np.savez(directory / RN.PATTERN, **pattern)
        index.update(E_st=pairs[on], E_seam=ids[on], E_st_off=pairs[disabled], E_seam_off=ids[disabled])
        np.savez(directory / RN.INDEX, **index)
        (directory / RN.SPEC).write_text(S.dumps(migration) if migration is not None else self.owner.body, encoding='utf-8')
        _label, cfg = self.run.stages[0]
        gravity = cfg.get('gravity_z', -9.81) if self.gravity else 0.0
        (directory / 's1' / 'config.json').write_text(
            json.dumps(dict(cfg, gravity_z=gravity), ensure_ascii=False), encoding='utf-8')
        return len(on)


def _viewport_at(context, event):
    for area in context.window.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        inside = [r for r in area.regions if r.width > 1 and r.height > 1
                  and r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height]
        if inside and all(r.type == 'WINDOW' for r in inside):
            region = inside[0]
            return area, region, (event.mouse_x - region.x, event.mouse_y - region.y)
    return None


class Preview:
    """Draw disposable geometry without replacing a mesh or modifying its coordinates."""

    def __init__(self, context, mesh, run, frame, sources):
        self.window = context.window
        self.layer = context.view_layer
        self.scene = context.scene
        self.mesh = mesh
        self.run = run
        self.frame = frame
        self.grab = self._batch = self._key = self._handle = None
        self.hidden = []
        try:
            for ob in sources:
                if ob.visible_get(view_layer=self.layer):
                    ob.hide_set(True, view_layer=self.layer)
                    self.hidden.append(ob)
            self._handle = bpy.types.SpaceView3D.draw_handler_add(self._draw, (), 'WINDOW', 'POST_VIEW')
        except Exception:
            self.close()
            raise

    def redraw(self):
        for area in self.window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()

    def restore_visibility(self):
        for ob in self.hidden:
            try:
                if self.layer.objects.get(ob.name) == ob:
                    ob.hide_set(False, view_layer=self.layer)
            except (ReferenceError, RuntimeError):
                pass
        self.hidden.clear()

    def close(self):
        if self._handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
        self.restore_visibility()
        self._batch = self._key = self.grab = None
        try:
            self.redraw()
        except ReferenceError:
            pass

    def _visible_faces(self, context):
        hidden = piece_hide.names(context.scene, store.get(context)[0])
        if context.space_data.local_view:
            if not any(view_visibility.object_allowed(context, ob, include_state_hidden=True) for ob in self.hidden):
                return np.zeros(len(self.mesh.triangles), bool)
        return ~np.isin(self.mesh.face_pieces, [i for i, name in enumerate(self.mesh.names) if name in hidden])

    def _draw(self):
        context = bpy.context
        if context.scene != self.scene or context.view_layer != self.layer:
            return
        visible = self._visible_faces(context)
        if not visible.any():
            return
        shader = gpu.shader.from_builtin('SMOOTH_COLOR')
        key = (self.frame, visible)
        if self._key is None or self._key[0] is not self.frame or not np.array_equal(self._key[1], visible):
            triangles = self.frame[self.mesh.triangles[visible]]
            a, b, c = triangles.transpose(1, 0, 2)
            normals = np.cross(b - a, c - a)
            normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
            light = 0.45 + 0.55 * np.abs(normals @ np.array([0.36, -0.48, 0.8]))
            color = np.column_stack((light[:, None] * [0.54, 0.72, 0.82], np.ones(len(light))))
            self._batch = batch_for_shader(shader, 'TRIS', {'pos': triangles.reshape(-1, 3),
                                                           'color': np.repeat(color, 3, axis=0)})
            self._key = key
        depth, mask = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
        try:
            gpu.state.depth_test_set('LESS_EQUAL')
            gpu.state.depth_mask_set(True)
            self._batch.draw(shader)
        finally:
            gpu.state.depth_mask_set(mask)
            gpu.state.depth_test_set(depth)

    def begin_grab(self, context, event):
        view = _viewport_at(context, event)
        if view is None:
            return False
        area, region, xy = view
        rv3d = area.spaces.active.region_3d
        with context.temp_override(area=area, region=region):
            faces = np.flatnonzero(self._visible_faces(context))
        if len(faces):
            triangles = self.mesh.triangles
            tree = BVHTree.FromPolygons(self.frame.tolist(), triangles[faces].tolist(), all_triangles=True)
            origin = region_2d_to_origin_3d(region, rv3d, xy)
            direction = region_2d_to_vector_3d(region, rv3d, xy)
            point, _, face, _ = tree.ray_cast(origin, direction)
            if point is not None:
                piece = self.mesh.face_pieces[faces[face]]
                if self.mesh.names[piece] not in recipe.frozen(store.get(context)[0], self.mesh.names):
                    vertices = np.unique(triangles[self.mesh.face_pieces == piece])
                    # On a coarse mesh always include the hit triangle.
                    near = vertices[np.linalg.norm(self.frame[vertices] - point[:], axis=1) < 0.025]
                    vertices = np.union1d(near, triangles[faces[face]])
                    start = self.frame[vertices]
                    self.grab = (area, region, point, vertices, start)
                    self.run.set_grab(vertices, start)
        return True

    def handle_event(self, context, event):
        if self.grab is not None:
            if event.type == 'WINDOW_DEACTIVATE' or (event.type == 'LEFTMOUSE' and event.value == 'RELEASE'):
                self.grab = None
                self.run.set_grab((), None)
                return event.type == 'LEFTMOUSE'
            if event.type == 'MOUSEMOVE':
                try:
                    area, region, point, vertices, start = self.grab
                    if area.type != 'VIEW_3D' or region not in area.regions[:]:
                        raise ReferenceError
                    xy = (event.mouse_x - region.x, event.mouse_y - region.y)
                    target = region_2d_to_location_3d(region, area.spaces.active.region_3d, xy, point)
                    self.run.set_grab(vertices, start + np.asarray(target - point))
                except ReferenceError:
                    self.grab = None
                    self.run.set_grab((), None)
                return True
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS' and event.ctrl and not event.shift:
            return self.begin_grab(context, event)
        return False
