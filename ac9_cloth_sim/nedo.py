# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the enabled NeDO extension to solve an AC9 cloth plan in isolation."""

from dataclasses import dataclass, replace
from importlib import import_module
from pathlib import Path
import sys
import tomllib
from types import ModuleType

import numpy as np

from . import messages as MSG
from .nedo_contacts import ContactLimit, JointContacts
from .core import fabric, recipe
from .core.prepare_plan import MeshArrays
from .solver.arm_mask import arm_tris


EXTENSION_ID = 'nedo_sim'
SUPPORTED_VERSION = '1.6.2'


class NedoUnavailable(RuntimeError):
    """A NeDO installation or compatibility problem with a user-facing message."""


class NedoRunError(RuntimeError):
    """A simulation input or sewing failure suitable for reporting to the user."""


@dataclass(frozen=True)
class NedoInstallation:
    namespace: str
    bridge: ModuleType
    core: ModuleType
    backend_name: str
    is_native: bool
    backend_warning: str


def _find_enabled(preferences):
    import addon_utils

    enabled = []
    installed = repo_disabled = failed_to_load = False
    for repo in preferences.extensions.repos:
        if not repo.directory:
            continue
        namespace = f'bl_ext.{repo.module}.{EXTENSION_ID}'
        manifest = Path(repo.directory) / EXTENSION_ID / 'blender_manifest.toml'
        if not repo.enabled:
            repo_disabled |= manifest.is_file()
            continue
        configured, loaded = addon_utils.check(namespace)
        if loaded:
            enabled.append((namespace, manifest))
        else:
            installed |= manifest.is_file()
            failed_to_load |= configured

    if len(enabled) == 1:
        return enabled[0]
    if enabled:
        raise MSG.error(NedoUnavailable, "More than one NeDO Neural Physics extension is enabled. Keep one enabled in Blender Preferences > Add-ons.")
    if failed_to_load:
        raise MSG.error(NedoUnavailable, "Blender could not load NeDO Neural Physics. Reinstall the NeDO {0} ZIP for your platform and enable it in Preferences > Add-ons.", SUPPORTED_VERSION)
    if installed:
        raise MSG.error(NedoUnavailable, "Enable NeDO Neural Physics in Blender Preferences > Add-ons. Turn off Enabled Only to find it.")
    if repo_disabled:
        raise MSG.error(NedoUnavailable, "Enable the NeDO repository in Blender Preferences > Get Extensions > Repositories, then enable NeDO Neural Physics in Add-ons.")
    raise MSG.error(NedoUnavailable, "Install the NeDO Neural Physics {0} ZIP from Preferences > Get Extensions > Install from Disk, then enable NeDO in Add-ons.", SUPPORTED_VERSION)


def require(preferences, *, use_native=True):
    """Return the checked modules and backend choice for this run. Call on Blender's main thread."""
    namespace, manifest_path = _find_enabled(preferences)
    try:
        with manifest_path.open('rb') as stream:
            manifest = tomllib.load(stream)
        package_file = Path(sys.modules[namespace].__file__).resolve()
        if (package_file != (manifest_path.parent / '__init__.py').resolve()
                or manifest.get('id') != EXTENSION_ID or manifest.get('type') != 'add-on'):
            raise ValueError('NeDO manifest and loaded package do not match')
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise MSG.error(NedoUnavailable, "NeDO's installation is incomplete. Reinstall the NeDO {0} ZIP and enable it in Blender Preferences > Add-ons.", SUPPORTED_VERSION) from exc

    version = manifest.get('version')
    if not isinstance(version, str) or not version:
        raise MSG.error(NedoUnavailable, "NeDO's manifest has no version. Reinstall the NeDO {0} ZIP.", SUPPORTED_VERSION)
    if version != SUPPORTED_VERSION:
        raise MSG.error(NedoUnavailable, "AC9 requires NeDO {0}. Replace the enabled NeDO {1} with the {0} ZIP in Blender Preferences.", SUPPORTED_VERSION, version)

    try:
        bridge = import_module(f'{namespace}.bridge')
        core = import_module(f'{namespace}.core')
        native_bridge = import_module(f'{namespace}.core.native_bridge')
        for module, exports in (
                (bridge, ('blender_to_nedo', 'nedo_to_blender', 'ColliderManager')),
                (core, ('build_cloth_model', 'LearnedOptimizer', 'load_weights', 'NedoSolver', 'SimConfig', 'SimControl')),
                (native_bridge, ('get_active_backend_status',))):
            for name in exports:
                if not callable(getattr(module, name, None)):
                    raise AttributeError(f'{module.__name__}.{name} is unavailable')
    except Exception as exc:
        raise MSG.error(NedoUnavailable, "NeDO's solver API could not be loaded. Reinstall the NeDO {0} ZIP for your platform and restart Blender.", SUPPORTED_VERSION) from exc

    try:
        core.load_weights()  # NeDO verifies its bundled weights' checksum and schema.
    except Exception as exc:
        raise MSG.error(NedoUnavailable, "NeDO's packaged weights are missing or invalid. Reinstall the NeDO {0} ZIP.", SUPPORTED_VERSION) from exc

    try:
        name, is_native, warning = native_bridge.get_active_backend_status(use_native=use_native)
        if (not isinstance(name, str) or not name.strip() or not isinstance(is_native, bool)
                or not isinstance(warning, str) or is_native and not use_native):
            raise ValueError('Invalid NeDO backend status')
    except Exception as exc:
        raise MSG.error(NedoUnavailable, "NeDO's compute backend is unavailable. Reinstall the NeDO {0} ZIP for your platform or use the NumPy ZIP.", SUPPORTED_VERSION) from exc

    return NedoInstallation(namespace, bridge, core, name, is_native, warning)


class NedoCloth:
    """An isolated solver, state, and collider manager. Call on Blender's main thread."""

    def __init__(self, installation: NedoInstallation, mesh: MeshArrays, config, *,
                 pinned=None, material_scales=None, filter_rings=2, colliders=None, folds=()):
        """Read a prepared AC9 mesh in world millimeters and preserve its indexing."""
        self._bridge = installation.bridge
        self._core = installation.core
        self._collider_objects = ()
        self._static_mesh = None
        self._vertex_count = len(mesh.flat)

        flat_xyz = np.column_stack((mesh.flat, np.zeros(self._vertex_count)))
        rest = self._bridge.blender_to_nedo(flat_xyz * 0.001)
        initial = self._bridge.blender_to_nedo(mesh.initial * 0.001)
        if initial.shape != rest.shape or not np.isfinite(rest).all() or not np.isfinite(initial).all():
            raise MSG.error(NedoRunError, "The NeDO start contains invalid coordinates.")

        # The preparation plan carries active pairs only. Each pair targets the
        # same vertex at both ends of NeDO's stitch segment.
        stitches = np.column_stack((mesh.stitches, mesh.stitches[:, 1])).astype(np.int32)
        ratios = np.zeros(len(stitches), dtype=np.float32)
        model = self._core.build_cloth_model(
            rest, mesh.triangles.astype(np.int32), pinned=pinned, stitches=(stitches, ratios),
            filter_rings=filter_rings, use_morton=False, **(material_scales or {}),
        )
        if folds:
            self._set_folds(model, mesh.flat, folds)
        network = self._core.LearnedOptimizer(*self._core.load_weights())
        self.solver = self._core.NedoSolver(model, network, replace(config, use_native=installation.is_native))
        # Only the pinned native 1.6.2 backend has a fixed contact buffer.
        # Keep the guard local to this cloth. Other NeDO scenes are independent.
        native = getattr(self.solver, '_native', None)
        if installation.is_native and getattr(native, '_hard_cap_pairs', None):
            self.solver._native = JointContacts(native, self._vertex_count, len(model.faces), len(model.edges))
        self.state = self.solver.create_state(initial_positions=initial)
        self._pin_targets = initial[self.solver.pin_indices].astype(np.float32)
        self.colliders = colliders if colliders is not None else self._bridge.ColliderManager()

    @staticmethod
    def _set_folds(model, flat, folds):
        """NeDO's hinge sign depends on which opposite vertex lies to the left of its indexed edge."""
        opposite, _, start, end = model.bending_indices.T
        edge, side = flat[end] - flat[start], flat[opposite] - flat[start]
        winding = np.sign(edge[:, 0] * side[:, 1] - edge[:, 1] * side[:, 0])
        angles = np.zeros(len(start), dtype=np.float32)
        scales = (np.ones(len(start), dtype=np.float32) if model.hinge_edge_ke_scale is None
                  else model.hinge_edge_ke_scale.copy())
        for key, vertices, degrees, stiffness in folds:
            selected = vertices[start] & vertices[end]
            if not selected.any():
                raise MSG.error(NedoRunError, "NeDO found no cloth hinges for fold {0}.", key)
            angles[selected] = np.deg2rad(degrees) * winding[selected]
            scales[selected] *= stiffness
        model.rest_bending_angle = angles
        model.hinge_edge_ke_scale = scales

    def begin_frame(self, collider_objects, depsgraph):
        """Sample the supplied evaluated Blender objects in world meters."""
        surfaces = tuple(collider_objects)
        # Only the run's owned world-space snapshots are safe to compare. A
        # Blender object can deform in place, even with an unchanged transform.
        # Never reuse a moving frame: its displacement must return to zero.
        if (self._static_mesh is not None and len(surfaces) == len(self._collider_objects)
                and all(isinstance(new, _ColliderSurface) and new.matches(old)
                        for new, old in zip(surfaces, self._collider_objects))):
            return
        self._collider_objects = surfaces
        self.colliders.begin_frame(self._collider_objects, depsgraph)
        # The bridge combines and reindexes every collider on each request.
        # Keep all faces and their ordering for stationary frames and substeps.
        self._static_mesh = None
        if self._collider_objects:
            mesh = self.colliders.combined_mesh_substep(0.0, 1.0)
            if mesh is not None and np.array_equal(mesh[0], mesh[1]):
                self._static_mesh = mesh

    def step_substep(self, index, count, *, attachment_ids=None, attachment_targets=None):
        """Advance one zero-based substep using the current frame's colliders."""
        if not 0 <= index < count:
            raise ValueError('Invalid NeDO substep index')
        alpha = (index + 1) / count
        mesh = self._static_mesh or self.colliders.combined_mesh_substep(index / count, alpha)
        previous, current, faces = mesh or (None, None, None)
        points, displacement, normals = self.colliders.query(
            self.state.positions, self._collider_objects,
            cull_radius=max(self.solver.config.body_contact_radius * 6.0, 0.05),
            substep_alpha=alpha, inv_substeps=1 / count,
        )
        control = self._core.SimControl(
            pin_targets=self._pin_targets if self.solver.has_pins else None,
            attachment_ids=attachment_ids, attachment_targets=attachment_targets,
            body_points=points, body_disp=displacement, body_normals=normals,
            body_mesh_prev_verts=previous, body_mesh_verts=current, body_mesh_faces=faces,
        )
        try:
            self.solver.step(self.state, control)
        except ContactLimit as exc:
            raise MSG.error(NedoRunError, "NeDO contact limit reached. Increase Particle Distance and try again.") from exc
        if not np.isfinite(self.state.positions).all():
            raise MSG.error(NedoRunError, "NeDO produced an invalid simulation frame.")

    def positions_world_m(self):
        """Return a detached world-space frame in meters and original AC9 vertex order."""
        positions = self.state.positions
        if positions.shape != (self._vertex_count, 3) or not np.isfinite(positions).all():
            raise MSG.error(NedoRunError, "NeDO produced an invalid simulation frame.")
        return self._bridge.nedo_to_blender(positions)


@dataclass
class _ArrayRows:
    values: np.ndarray

    def __len__(self):
        return len(self.values)

    def foreach_get(self, _field, result):
        result[:] = self.values.ravel()


class _ColliderSurface:
    """An owned world-space surface with the mesh reads ColliderManager uses."""

    matrix_world = np.eye(4)

    def __init__(self, name, vertices, faces):
        self.name = name
        self.vertices = _ArrayRows(vertices)
        self.loop_triangles = _ArrayRows(faces)

    def matches(self, other):
        return (isinstance(other, _ColliderSurface) and self.name == other.name
                and np.array_equal(self.vertices.values, other.vertices.values)
                and np.array_equal(self.loop_triangles.values, other.loop_triangles.values))

    def to_mesh(self):
        return self

    def calc_loop_triangles(self):
        pass

    def to_mesh_clear(self):
        pass

    @classmethod
    def read(cls, name, obj, depsgraph, arms):
        evaluated = obj.evaluated_get(depsgraph) if depsgraph is not None else obj
        # Read the evaluated mesh directly. Non-mesh objects still need
        # conversion. Never retain Blender's data beyond this frame.
        borrow = depsgraph is not None and getattr(evaluated, 'type', None) == 'MESH'
        mesh = evaluated.data if borrow else evaluated.to_mesh()
        if mesh is None:
            return None
        try:
            if not borrow:
                mesh.calc_loop_triangles()
            if not len(mesh.loop_triangles):
                return None
            vertices = np.empty((len(mesh.vertices), 3), dtype=np.float32)
            faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
            mesh.vertices.foreach_get('co', vertices.ravel())
            mesh.loop_triangles.foreach_get('vertices', faces.ravel())
            matrix = np.asarray(evaluated.matrix_world)
            vertices = (vertices @ matrix[:3, :3].T) + matrix[:3, 3]
        finally:
            if not borrow:
                evaluated.to_mesh_clear()
        if arms:
            faces = faces[~arm_tris(vertices[faces].mean(axis=1) * 1000, arms)]
        return cls(name, vertices, faces) if len(faces) else None


def _cloth_material(cfg, names, vertex_pieces, face_pieces):
    base = dict(rho=cfg['density'], bending_nm=cfg['nedo_bending_nm'],
                warp=cfg['tri_ke'], weft=cfg['tri_ka'], shear=cfg.get('tri_ks', fabric.OLD_SHEAR_N_M))
    material = fabric.nedo_material(**base)
    fields = dict(zip(('density', 'tri_ke', 'tri_ka', 'edge_ke'), material))
    pieces = cfg['fabric_pieces']
    if not pieces:
        return fields, {}
    keys = {'rho': 'rho', 'D': 'bending_nm', 'ku': 'warp', 'kv': 'weft', 'ks': 'shear'}
    values = []
    for name in names:
        overrides = {keys[key]: value for key, value in pieces.get(name, {}).items() if key in keys}
        values.append(fabric.nedo_material(**(base | overrides)))
    # A garment can have zero bending while a bonded piece remains stiff.
    if material[3] == 0:
        fields['edge_ke'] = 0.001
    density, stretch, area, bend = (np.asarray(values) / tuple(fields.values())).astype(np.float32).T
    return fields, dict(vertex_density_scale=density[vertex_pieces], vertex_bending_scale=bend[vertex_pieces],
                        face_tri_ke_scale=stretch[face_pieces], face_tri_ka_scale=area[face_pieces])


def _nearest_segments(points, line):
    starts = line[:-1]
    edges = np.diff(line, axis=0)
    lengths = np.linalg.norm(edges, axis=1)
    if not len(edges) or not np.isfinite(line).all() or (lengths <= 0).any():
        raise MSG.error(NedoRunError, "NeDO needs a valid line for elastic or ease.")
    tangents = edges / lengths[:, None]
    # Work in bounded blocks for long meshed seams.
    nearest = np.empty(len(points), dtype=int)
    distance = np.empty(len(points))
    block = max(1, 100000 // len(edges))
    for start in range(0, len(points), block):
        rows = slice(start, start + block)
        delta = points[rows, None, :] - starts
        along = np.clip((delta * tangents).sum(2), 0, lengths)
        gap = np.linalg.norm(delta - along[..., None] * tangents, axis=2)
        nearest[rows] = gap.argmin(1)
        distance[rows] = gap[np.arange(len(gap)), nearest[rows]]
    return nearest, distance, tangents[nearest]


class _RestShape:
    """Per-face material rest changes in flat XY, independent of the garment's visible mesh."""

    def __init__(self, mesh, cfg, scales):
        self._elastic = []
        self._progress = None
        triangles = mesh.flat[mesh.triangles]
        centers = triangles.mean(axis=1)
        self._edges = (triangles[:, 1:] - triangles[:, :1]).transpose(0, 2, 1) * 0.001
        self._changed = np.zeros(len(triangles), dtype=bool)
        owners = np.asarray(mesh.names)[mesh.face_pieces]
        for ease in cfg.get('ease') or ():
            rows = np.flatnonzero(owners == ease['piece'])
            line = np.asarray(ease['seam_flat'], dtype=float)
            nearest, distance, tangents = _nearest_segments(centers[rows], line)
            ratios = np.broadcast_to(np.asarray(ease['s0']), (len(line) - 1,))
            weight = (1 - distance / float(ease['w'])).clip(0, 1)
            near = weight > 0
            contraction = ((ratios[nearest] - 1) * weight)[near]
            rows, tangents = rows[near], tangents[near]
            self._edges[rows] = self._shorten(self._edges[rows], tangents, contraction)
            self._changed[rows] = True
        for elastic in cfg.get('elastic') or ():
            rows = np.flatnonzero(owners == elastic['piece'])
            if 'line' in elastic:
                _, distance, directions = _nearest_segments(centers[rows], np.asarray(elastic['line'], dtype=float))
                near = distance < float(elastic['w'])
                rows, directions = rows[near], directions[near]
            elif len(rows):
                points = mesh.flat[np.unique(mesh.triangles[rows])]
                directions = np.linalg.svd(points - points.mean(0), full_matrices=False)[2][0]
            if not len(rows):
                raise MSG.error(NedoRunError, "NeDO found no cloth triangles for elastic on {0}.", elastic['piece'])
            direction = np.asarray(elastic.get('dir', directions))
            norm = np.linalg.norm(direction, axis=-1, keepdims=True)
            ratio = float(elastic['ratio'])
            strength = float(elastic['ke_scale'])
            if not (np.isfinite(norm).all() and (norm > 0).all() and 0 < ratio <= 1 and 0 < strength < np.inf):
                raise MSG.error(NedoRunError, "Invalid NeDO elastic on {0}.", elastic['piece'])
            self._elastic.append((rows, np.broadcast_to(direction / norm, (len(rows), 2)), ratio,
                                  int(elastic['start']), int(elastic['frames'])))
            self._changed[rows] = True
            for key in ('face_tri_ke_scale', 'face_tri_ka_scale'):
                scales.setdefault(key, np.ones(len(triangles), dtype=np.float32))[rows] *= strength

    @staticmethod
    def _shorten(edges, directions, contraction):
        along = (directions[:, :, None] * edges).sum(axis=1, keepdims=True)
        return edges + np.asarray(contraction).reshape(-1, 1, 1) * directions[:, :, None] * along

    def apply(self, state, frame):
        progress = tuple(min(1.0, max(0.0, (frame - start + 1) / duration)) if duration else float(frame >= start)
                         for _, _, _, start, duration in self._elastic)
        if progress == self._progress or not self._changed.any():
            return False
        self._progress = progress
        edges = self._edges.copy()
        for (rows, directions, ratio, _, _), fraction in zip(self._elastic, progress):
            edges[rows] = self._shorten(edges[rows], directions, (ratio - 1.0) * fraction)
        along, across = edges[self._changed].transpose(2, 0, 1)
        length = np.linalg.norm(along, axis=1)
        projection = (along * across).sum(1) / length
        height = np.abs(along[:, 0] * across[:, 1] - along[:, 1] * across[:, 0]) / length
        inverse = np.zeros((len(length), 2, 2), dtype=np.float32)
        inverse[:, 0, 0] = 1 / length
        inverse[:, 0, 1] = -projection / (length * height)
        inverse[:, 1, 1] = 1 / height
        state.dm_inv_runtime[self._changed] = inverse
        return True


class NedoRun:
    """Step an AC9 sewing plan on Blender's main thread and read full world-meter frames."""

    def __init__(self, installation, mesh, stages, *, body=None, obstacles=(), obstacle_meshes=(), floor=False,
                 depsgraph=None, pin_vertices=(), stitch_seams=None, fold_lines=None, local=False, seams_off=None):
        self._installation = installation
        self._mesh = mesh
        self._initial_mm = np.array(mesh.initial, dtype=np.float64, copy=True)
        self._world_m = (self._initial_mm * 0.001).astype(np.float32)
        self._validate_start()
        self._names = np.asarray(mesh.names)
        self._owners = np.searchsorted(mesh.offsets, np.arange(len(mesh.flat)), side='right') - 1
        self._stitch_pieces = self._names[self._owners[mesh.stitches]]
        self._stitch_seams = None if stitch_seams is None else np.asarray(stitch_seams, dtype=str)
        if self._stitch_seams is not None and self._stitch_seams.shape != (len(mesh.stitches),):
            raise MSG.error(NedoRunError, "Invalid NeDO seam IDs.")
        self._pin_vertices = np.zeros(len(mesh.flat), dtype=bool)
        pins = np.asarray(tuple(pin_vertices), dtype=int)
        if np.any((pins < 0) | (pins >= len(mesh.flat))):
            raise MSG.error(NedoRunError, "Invalid NeDO pin vertex.")
        self._pin_vertices[pins] = True
        self._fold_lines = fold_lines or {}
        self._live = seams_off is not None
        self._seams_off = frozenset(seams_off or ())
        self._grab = None
        self._temporary = []

        self._body = body
        self._obstacles = tuple(ob for ob in obstacles if ob != body)
        self._obstacle_meshes = tuple(_ColliderSurface(name, co * 0.001, tri)
                                      for name, co, tri in obstacle_meshes if len(tri))
        self._floor = (_ColliderSurface('floor', np.array([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)]),
                                        np.array([(0, 1, 2), (2, 3, 0)])) if floor else None)
        surfaces = self._surfaces(depsgraph, ())
        self.no_support = not surfaces
        self._stages = [(label, cfg) for label, cfg in stages
                        if set(cfg.get('active_pieces', mesh.names)).intersection(mesh.names)]
        if not self._stages:
            raise MSG.error(NedoRunError, "There are no active pieces in the NeDO sewing plan.")
        if self.no_support:
            self._stages = recipe.without_support(self._stages)
        for label, cfg in self._stages:
            until_stopped = (local or self._live) and int(cfg['frames']) == 0 and len(self._stages) == 1
            if int(cfg['frames']) < 1 and not until_stopped:
                raise MSG.error(NedoRunError, "NeDO needs a finite frame count for {0}.", label)
            if self._stitch_seams is None and any('seam' in row for row in cfg.get('stitch_delay', ())):
                raise MSG.error(NedoRunError, "NeDO needs seam IDs for this sewing plan.")
            unsupported = [field for field in ('lay', 'fold_ramp', 'fold_turn', 'fold_profile', 'fold_free',
                           'experimental_fold_terminal', 'iron', 'carry_to_seam', 'shrink',
                           'layers', 'layer_order', 'ghost_pieces',
                           'mirror_map', 'attach', 'seam_paths', 'bind_verts', 'one_layer', 'stack_under',
                           'strengthen_pieces', 'watch', 'weld')
                           if cfg.get(field)]
            if cfg.get('seam_bend', {}).get('rest_deg_seams'):
                unsupported.append('seam fold angles')
            if unsupported:
                raise MSG.error(NedoRunError, "NeDO cannot run {0} with these controls yet: {1}.",
                                label, ', '.join(unsupported))
            temporary = np.empty((0, 2), dtype=np.int32)
            if cfg.get('temp_stitches'):
                temporary = np.load(cfg['temp_stitches'], allow_pickle=False)
                if (temporary.ndim != 2 or temporary.shape[1] != 2 or temporary.dtype.kind not in 'iu'
                        or np.any(temporary < 0) or np.any(temporary >= len(mesh.flat))):
                    raise MSG.error(NedoRunError, "Invalid NeDO tack or fastener vertices.")
            self._temporary.append(temporary)
        self.colliders = installation.bridge.ColliderManager()
        self.colliders.begin_frame(surfaces)
        self.stage_index = 0
        self.stage_frame = 0
        self._failure = None
        self._enter_stage()
        self.start_crossings = (self._body_crossings(surfaces)
                                if body is not None and not self._live and not local else ())

    def _body_crossings(self, surfaces):
        """Find initial cloth triangles crossing the active body, even between cloth vertices."""
        from mathutils.bvhtree import BVHTree

        body = next((surface for surface in surfaces if surface.name == 'body'), None)
        if body is None:
            return ()
        vertices, faces = body.vertices.values, body.loop_triangles.values
        arms = self._stages[0][1].get('drop_arms')
        if arms:
            faces = faces[~arm_tris(vertices[faces].mean(axis=1) * 1000, arms)]
        if not len(faces):
            return ()
        cloth_faces = self._mesh.triangles[self._faces]
        pieces = self._mesh.face_pieces[self._faces]
        cloth = BVHTree.FromPolygons(self._world_m.tolist(), cloth_faces.tolist(), all_triangles=True)
        avatar = BVHTree.FromPolygons(vertices.tolist(), faces.tolist(), all_triangles=True)
        hit = {pieces[i] for i, _ in cloth.overlap(avatar)}
        return tuple(self._mesh.names[i] for i in sorted(hit))

    @property
    def fold_lines(self):
        return self._fold_lines.keys()

    def update_live(self, *, seams_off, folds, frozen, gravity):
        """Apply interactive settings to the next frame of the one-stage Live run."""
        cfg = self._stages[0][1]
        seams_off = frozenset(seams_off)
        frozen = sorted(frozen)
        if (seams_off != self._seams_off or folds != (cfg.get('fold_deg') or {})
                or frozen != sorted(cfg.get('frozen_pieces') or ())):
            self._seams_off = seams_off
            cfg.update(fold_deg=folds, frozen_pieces=frozen)
            self._build_cloth(cfg, keep_velocity=True)
        config = self._cloth.solver.config
        magnitude = abs(float(cfg.get('gravity_z', -9.81))) if gravity else 0.0
        if config.gravity != magnitude:
            config.gravity = magnitude
            self._cloth.state.history = None

    def set_grab(self, vertices, targets_world_m):
        """Queue a soft positional attachment. An empty selection releases it."""
        self._grab = (np.asarray(vertices, dtype=np.int32),
                      self._installation.bridge.blender_to_nedo(targets_world_m)) if len(vertices) else None

    def _validate_start(self):
        mesh = self._mesh
        faces = mesh.triangles
        if (not len(faces) or mesh.flat.shape != (len(self._world_m), 2)
                or self._initial_mm.shape != (len(mesh.flat), 3)
                or not np.isfinite(mesh.flat).all() or not np.isfinite(self._world_m).all()):
            raise MSG.error(NedoRunError, "The NeDO start contains invalid coordinates or no triangles.")
        for verts in (mesh.flat, self._initial_mm):
            a, b, c = verts[faces].transpose(1, 0, 2)
            edge, diagonal = b - a, c - a
            if verts.shape[1] == 2:
                area = np.abs(edge[:, 0] * diagonal[:, 1] - edge[:, 1] * diagonal[:, 0])
            else:
                area = np.linalg.norm(np.cross(edge, diagonal), axis=1)
            if np.any(area <= 1e-8):
                raise MSG.error(NedoRunError, "The NeDO start contains a collapsed cloth triangle.")

    def _surfaces(self, depsgraph, arms):
        surfaces = list(self._obstacle_meshes)
        if self._floor is not None:
            surfaces.append(self._floor)
        if self._body is not None:
            surfaces.append(_ColliderSurface.read('body', self._body, depsgraph, arms))
        surfaces.extend(_ColliderSurface.read(f'obstacle-{i}', obj, depsgraph, ())
                        for i, obj in enumerate(self._obstacles))
        return tuple(surface for surface in surfaces if surface is not None)

    @property
    def finished(self):
        return self.stage_index == len(self._stages)

    @property
    def stage_label(self):
        return None if self.finished else self._stages[self.stage_index][0]

    @property
    def stage_lengths(self):
        return tuple(int(cfg['frames']) for _label, cfg in self._stages)

    @property
    def stages(self):
        return tuple(self._stages)

    def _enter_stage(self):
        cfg = self._stages[self.stage_index][1]
        mesh = self._mesh
        active = np.isin(self._names, cfg.get('active_pieces', mesh.names))
        self._active = active
        self._vertices = np.flatnonzero(active[self._owners])
        self._faces = active[mesh.face_pieces]
        carried = cfg.get('init_from_pieces')
        if carried is not None:
            from_start = ~np.isin(self._names[self._owners], carried)
            self._world_m[from_start] = self._initial_mm[from_start] * 0.001
        self._local = np.full(len(mesh.flat), -1, dtype=np.int32)
        self._local[self._vertices] = np.arange(len(self._vertices), dtype=np.int32)
        self._enabled = (self._local[mesh.stitches] >= 0).all(axis=1)
        self._starts = np.zeros(len(mesh.stitches), dtype=int)
        for delay in cfg.get('stitch_delay', ()):
            if 'seam' in delay:
                rows = self._stitch_seams == str(delay['seam'])
            else:
                a, b = delay['pieces']
                left, right = self._stitch_pieces.T
                rows = ((left == a) & (right == b)) | ((left == b) & (right == a))
            self._starts[rows] = int(delay['start'])
        self._build_cloth(cfg, keep_velocity=False)

    def _build_cloth(self, cfg, *, keep_velocity):
        mesh = self._mesh
        v, f = self._vertices, self._faces
        self._sewing = self._enabled & (self._starts <= self.stage_frame)
        if self._live:
            self._sewing &= ~np.isin(self._stitch_seams, tuple(self._seams_off))
        temporary = self._temporary[self.stage_index]
        temporary = temporary[(self._local[temporary] >= 0).all(axis=1)]
        pairs = np.vstack((mesh.stitches[self._sewing], temporary))
        # A tack and a closed tooth can snap to the same pair at coarse particle distances.
        _, unique = np.unique(np.sort(pairs, axis=1), axis=0, return_index=True)
        self._active_stitches = pairs[np.sort(unique)]
        piece_ids = np.cumsum(self._active) - 1
        starts = np.r_[True, np.diff(self._owners[v]) != 0]
        subset = replace(mesh, names=self._names[self._active].tolist(), offsets=np.flatnonzero(starts).tolist(),
                         face_pieces=piece_ids[mesh.face_pieces[f]],
                         flat=mesh.flat[v], initial=self._world_m[v].astype(np.float64) * 1000.0,
                         triangles=self._local[mesh.triangles[f]], stitches=self._local[self._active_stitches])
        held = np.isin(self._names[self._owners[v]], cfg.get('frozen_pieces') or ())
        fields, scales = _cloth_material(cfg, mesh.names, self._owners[v], mesh.face_pieces[f])
        self._rest = _RestShape(subset, cfg, scales) if cfg.get('elastic') or cfg.get('ease') else None
        config = self._installation.core.SimConfig(**recipe.nedo_controls(cfg), **fields)
        folds = [(key, np.isin(v, self._fold_lines.get(key, ())), degrees, float(cfg.get('fold_ke_scale', 1.0)))
                 for key, degrees in (cfg.get('fold_deg') or {}).items() if key.split('|')[0] in subset.names]
        self._base_stiffness = config.stitch_stiffness
        old = self._cloth if keep_velocity else None
        self._cloth = NedoCloth(self._installation, subset, config, pinned=held | self._pin_vertices[v],
                               material_scales=scales, filter_rings=int(cfg.get('filter_rings', 2)),
                               colliders=self.colliders, folds=folds)
        if old is not None:
            pinned = old.solver.model.pinned | self._cloth.solver.model.pinned
            for field in ('velocity', 'previous_velocity'):
                velocity = getattr(old.state, field)
                if velocity is not None:
                    velocity = velocity.copy()
                    velocity[pinned] = 0.0
                setattr(self._cloth.state, field, velocity)

    def _check_seams(self):
        pairs = self._active_stitches
        if len(pairs):
            gaps_mm = np.linalg.norm(self._world_m[pairs[:, 0]] - self._world_m[pairs[:, 1]], axis=1) * 1000
            widest = int(gaps_mm.argmax())
            if gaps_mm[widest] > 3.0:
                a, b = self._names[self._owners[pairs[widest]]]
                raise MSG.error(NedoRunError, "NeDO could not close the seam between {0} and {1} in {2} ({3} mm open).",
                                a, b, self.stage_label, f'{gaps_mm[widest]:.1f}')

    def step_frame(self, depsgraph=None):
        """Advance one solver frame, returning owned full-garment positions in world meters."""
        if self._failure is not None:
            raise self._failure
        if self.finished:
            return self.positions_world_m()
        cfg = self._stages[self.stage_index][1]
        if self.stage_frame and np.any(self._enabled & (self._starts == self.stage_frame)):
            self._build_cloth(cfg, keep_velocity=True)
        self._cloth.begin_frame(self._surfaces(depsgraph, cfg.get('drop_arms')), None)
        count = int(cfg['substeps'])
        ramp = int(cfg.get('nedo_stitch_ramp', cfg.get('stitch_ramp_frames', 0)))
        stiffness = self._base_stiffness
        if ramp:
            fraction = min(1.0, (self.stage_frame + int(cfg.get('nedo_stage_offset', 0)) + 1) / ramp)
            # A linear ramp can pull widely separated panels almost the entire
            # distance around the avatar in one frame. Ease into zero-g sewing
            # while reaching the same stiffness on the same scheduled frame.
            if self._body is not None and cfg.get('gravity_z') == 0:
                fraction **= 3
            stiffness *= fraction
        self._cloth.solver.config.stitch_stiffness = stiffness
        try:
            state = self._cloth.state
            rest_changed = self._rest is not None and self._rest.apply(state, self.stage_frame + 1)
            ids = targets = None
            if self._grab is not None:
                vertices, targets = self._grab
                ids = self._local[vertices]
                free = ~self._cloth.solver.model.pinned[ids]
                ids, targets = ids[free], targets[free]
                # A pointer can move across the whole viewport between frames.
                # Limit the target displacement per frame to keep the drag stable.
                start = state.positions[ids]
                delta = targets - start
                distance = np.linalg.norm(delta, axis=1, keepdims=True)
                targets = start + delta * (0.02 / np.maximum(0.02, distance))
            # The learned update scale can run away on a pinned seam. Keep physical
            # velocities and contacts, and restart the optimizer's history each frame.
            if self._cloth.solver.has_pins or rest_changed or self._grab is not None:
                state.history = None
            for i in range(count):
                self._cloth.step_substep(i, count, attachment_ids=ids, attachment_targets=targets)
            self._world_m[self._vertices] = self._cloth.positions_world_m()
            frame = self.positions_world_m()
            self.stage_frame += 1
            if self.stage_frame == int(cfg['frames']):
                next_index = self.stage_index + 1
                if next_index == len(self._stages) or (cfg.get('gravity_z', -9.81) == 0
                        and self._stages[next_index][1].get('gravity_z', -9.81) != 0):
                    self._check_seams()
                self.stage_index = next_index
                self.stage_frame = 0
                if not self.finished:
                    self._enter_stage()
            return frame
        except NedoRunError as exc:
            self._failure = exc
            raise

    def positions_world_m(self):
        """Read the most recent full garment frame in its original order."""
        return self._world_m.copy()
