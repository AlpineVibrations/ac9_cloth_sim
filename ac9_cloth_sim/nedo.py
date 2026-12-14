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
from .core.prepare_plan import MeshArrays


EXTENSION_ID = 'nedo_sim'
SUPPORTED_VERSION = '1.6.2'


class NedoUnavailable(RuntimeError):
    """A NeDO installation or compatibility problem with a user-facing message."""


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

    def __init__(self, installation: NedoInstallation, mesh: MeshArrays, config):
        """Read a prepared AC9 mesh in world millimeters and preserve its indexing."""
        self._bridge = installation.bridge
        self._core = installation.core
        self._collider_objects = ()
        self._vertex_count = len(mesh.flat)

        flat_xyz = np.column_stack((mesh.flat, np.zeros(self._vertex_count)))
        rest = self._bridge.blender_to_nedo(flat_xyz * 0.001)
        initial = self._bridge.blender_to_nedo(mesh.initial * 0.001)
        if (initial.shape != rest.shape or not np.isfinite(rest).all()
                or not np.isfinite(initial).all()):
            raise ValueError('Invalid NeDO rest or starting coordinates')

        # The preparation plan carries active pairs only. Each pair targets the
        # same vertex at both ends of NeDO's stitch segment.
        stitches = np.column_stack((mesh.stitches, mesh.stitches[:, 1])).astype(np.int32)
        ratios = np.zeros(len(stitches), dtype=np.float32)
        model = self._core.build_cloth_model(
            rest, mesh.triangles.astype(np.int32), stitches=(stitches, ratios), use_morton=False,
        )
        network = self._core.LearnedOptimizer(*self._core.load_weights())
        self.solver = self._core.NedoSolver(model, network, replace(config, use_native=installation.is_native))
        self.state = self.solver.create_state(initial_positions=initial)
        self.colliders = self._bridge.ColliderManager()

    def begin_frame(self, collider_objects, depsgraph):
        """Sample the supplied evaluated Blender objects in world meters."""
        self._collider_objects = tuple(collider_objects)
        self.colliders.begin_frame(self._collider_objects, depsgraph)

    def step_substep(self, index, count):
        """Advance one zero-based substep using the current frame's colliders."""
        if not 0 <= index < count:
            raise ValueError('Invalid NeDO substep index')
        alpha = (index + 1) / count
        previous, current, faces = self.colliders.combined_mesh_substep(index / count, alpha) or (None, None, None)
        points, displacement, normals = self.colliders.query(
            self.state.positions, self._collider_objects,
            cull_radius=max(self.solver.config.body_contact_radius * 6.0, 0.05),
            substep_alpha=alpha, inv_substeps=1 / count,
        )
        self.solver.step(self.state, self._core.SimControl(
            body_points=points, body_disp=displacement, body_normals=normals,
            body_mesh_prev_verts=previous, body_mesh_verts=current, body_mesh_faces=faces,
        ))

    def positions_world_m(self):
        """Return a detached world-space frame in meters and original AC9 vertex order."""
        positions = self.state.positions
        if positions.shape != (self._vertex_count, 3) or not np.isfinite(positions).all():
            raise ValueError('Invalid NeDO simulation frame')
        return self._bridge.nedo_to_blender(positions)
