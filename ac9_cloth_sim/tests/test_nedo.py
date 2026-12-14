# SPDX-License-Identifier: GPL-3.0-or-later
"""N1 against the NeDO 1.6.2 release ZIP.

From the repository root, run with a disposable Blender profile:

    BLENDER_USER_RESOURCES="$(mktemp -d)" blender -b --factory-startup --offline-mode \
        --python-exit-code 1 --python ac9_cloth_sim/tests/test_nedo.py -- /path/to/nedo_sim-1.6.2.zip

Pass `--default-repo` after the ZIP path to use Blender's User Default repository.
"""

import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import bpy

import ac9_cloth_sim
from ac9_cloth_sim import distribution, draft_tool, nedo, store
from ac9_cloth_sim.core import draft, spec


class NedoPreflight(unittest.TestCase):
    zip_path = None
    default_repo = False

    def test_installed_package_and_simulation_entry(self):
        if self.zip_path is None:
            self.skipTest('Run with a NeDO 1.6.2 release ZIP and a disposable Blender profile')

        context = bpy.context
        prefs = context.preferences
        ac9_cloth_sim.register()
        self.addCleanup(ac9_cloth_sim.unregister)
        self.assertFalse(any(name.endswith('.nedo_sim') for name in sys.modules))

        self.assertEqual(bpy.ops.ac9_cloth_sim.new_pattern(name='NeDO preflight'), {'FINISHED'})
        garment = spec.loads(spec.dumps(store.get(context)[0]))
        panel = draft.add_polygon(garment, [[0, 0], [100, 0], [100, 100], [0, 100]], name='Panel')
        garment['placement'][panel] = dict(guide=spec.FLAT, flat=dict(o=[0, 0, 100],
                                           R=[[1, 0, 0], [0, 1, 0], [0, 0, 1]]), anchor=[50, 50])
        draft_tool.commit(context, garment, [panel])
        before = spec.dumps(store.get(context)[0])
        with patch.object(distribution, 'launch_error') as launch:
            with self.assertRaisesRegex(RuntimeError, 'Install the NeDO Neural Physics 1.6.2 ZIP'):
                bpy.ops.ac9_cloth_sim.dress(mode='START')
            launch.assert_not_called()
        self.assertEqual(spec.dumps(store.get(context)[0]), before)

        repos = prefs.extensions.repos
        if self.default_repo:
            repo = next(repo for repo in repos if repo.module == 'user_default')
        else:
            self.assertEqual(bpy.ops.preferences.extension_repo_add(type='LOCAL', name='NeDO Test'), {'FINISHED'})
            repo = next(repo for repo in repos if repo.name == 'NeDO Test')
            self.assertNotEqual(repo.module, 'user_default')
        self.assertEqual(bpy.ops.extensions.package_install_files(
            filepath=str(self.zip_path), repo=repo.module, enable_on_install=False), {'FINISHED'})
        namespace = f'bl_ext.{repo.module}.nedo_sim'

        with self.assertRaisesRegex(nedo.NedoUnavailable, 'Enable NeDO Neural Physics.*Add-ons'):
            nedo.require(prefs)
        self.assertNotIn(namespace, sys.modules)
        repo.enabled = False
        with self.assertRaisesRegex(nedo.NedoUnavailable, 'Enable the NeDO repository'):
            nedo.require(prefs)
        repo.enabled = True

        self.assertEqual(bpy.ops.preferences.addon_enable(module=namespace), {'FINISHED'})
        self.addCleanup(bpy.ops.preferences.addon_disable, module=namespace)
        installation = nedo.require(prefs)
        self.assertEqual(installation.namespace, namespace)
        self.assertEqual(installation.bridge.__name__, f'{namespace}.bridge')
        self.assertEqual(installation.core.__name__, f'{namespace}.core')
        if 'macos-arm64' in self.zip_path.name:
            self.assertTrue(installation.is_native, installation.backend_warning)
        numpy = nedo.require(prefs, use_native=False)
        self.assertFalse(numpy.is_native)
        self.assertIn('NumPy', numpy.backend_name)
        print(f'{namespace}: {installation.backend_name}, forced {numpy.backend_name}', flush=True)

        with patch.object(distribution, 'launch_error', return_value='Solver launch test probe') as launch:
            with self.assertRaisesRegex(RuntimeError, 'Solver launch test probe'):
                bpy.ops.ac9_cloth_sim.dress(mode='START')
            launch.assert_called_once_with()

        manifest = Path(repo.directory) / 'nedo_sim' / 'blender_manifest.toml'
        original = manifest.read_bytes()
        try:
            manifest.write_bytes(original.replace(b'version = "1.6.2"', b'version = "1.7.0"'))
            with self.assertRaisesRegex(nedo.NedoUnavailable, 'AC9 requires NeDO 1.6.2.*enabled NeDO 1.7.0'):
                nedo.require(prefs)
        finally:
            manifest.write_bytes(original)

        with patch.object(installation.bridge, 'ColliderManager', None):
            with self.assertRaisesRegex(nedo.NedoUnavailable, 'solver API could not be loaded'):
                nedo.require(prefs)
        with patch.object(installation.core, 'NedoSolver', None):
            with self.assertRaisesRegex(nedo.NedoUnavailable, 'solver API could not be loaded'):
                nedo.require(prefs)
        weights = installation.core.default_weights_path()
        original = weights.read_bytes()
        try:
            weights.write_bytes(b'invalid bundled weights')
            with self.assertRaisesRegex(nedo.NedoUnavailable, 'packaged weights are missing or invalid'):
                nedo.require(prefs)
        finally:
            weights.write_bytes(original)

        with patch(f'{namespace}.core.native_bridge.get_active_backend_status', return_value=('', False, '')):
            with self.assertRaisesRegex(nedo.NedoUnavailable, 'compute backend is unavailable'):
                nedo.require(prefs)

        self.assertEqual(bpy.ops.preferences.addon_disable(module=namespace), {'FINISHED'})
        with self.assertRaisesRegex(nedo.NedoUnavailable, 'Enable NeDO Neural Physics.*Add-ons'):
            nedo.require(prefs)


if __name__ == '__main__':
    if not os.environ.get('BLENDER_USER_RESOURCES'):
        raise RuntimeError('Set BLENDER_USER_RESOURCES to a disposable profile')
    arguments = sys.argv[sys.argv.index('--') + 1:]
    NedoPreflight.zip_path = Path(arguments[0]).resolve(strict=True)
    NedoPreflight.default_repo = '--default-repo' in arguments[1:]
    result = unittest.main(argv=[__file__], verbosity=2, exit=False).result
    if not result.wasSuccessful():
        raise RuntimeError('NeDO preflight tests failed')
