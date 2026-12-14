# SPDX-License-Identifier: GPL-3.0-or-later
"""The release gate accepts one clean AC9 ZIP and binds it to tested bytes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_distribution import record_build
from check_release_scope import PLATFORMS, REQUIRED_FILES, archive_filename, validate_packages
from verify_release_assets import PACKAGE, digest


def write_archive(path, version, *, extra=None, manifest_suffix=''):
    platforms = json.dumps(sorted(PLATFORMS))
    manifest = (f'id = "ac9_cloth_sim"\nversion = "{version}"\ntype = "add-on"\n'
                f'blender_version_min = "5.2.0"\nplatforms = {platforms}\n' + manifest_suffix)
    contents = {filename: b'fixture' for filename in REQUIRED_FILES}
    contents['blender_manifest.toml'] = manifest.encode()
    contents.update(extra or {})
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in contents.items():
            if data is not None:
                archive.writestr(name, data)


class PackageRelease(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.version = '0.6.1'
        self.archive = Path(temporary.name) / archive_filename(self.version)

    def test_single_zip_and_test_ledger(self):
        write_archive(self.archive, self.version)
        build = record_build(self.archive, self.version)
        entry = build['packages'][PACKAGE]
        self.assertEqual(entry['sha256'], digest(self.archive))
        self.assertEqual(validate_packages(build, self.version)[PACKAGE],
                         {key: entry[key] for key in ('bytes', 'sha256')})
        write_archive(self.archive, self.version, extra={'changed.py': b'changed'})
        with self.assertRaisesRegex(ValueError, 'differs from build record'):
            validate_packages(build, self.version)

    def test_rejects_bundled_solvers_and_binaries(self):
        for name, content in (
            ('wheels/old.whl', b'artifact'),
            ('runtime_contract.json', b'{}'),
            ('solver/newton_patch/legacy.py', b'# patch'),
            ('nedo_sim/core.py', b'# external solver'),
            ('lib/libsolver.so.1', b'native library'),
            ('assets/hidden.dat', b'\x7fELF'),
        ):
            with self.subTest(name=name):
                write_archive(self.archive, self.version, extra={name: content})
                with self.assertRaisesRegex(ValueError, 'archive'):
                    record_build(self.archive, self.version)

    def test_rejects_a_source_import_that_requires_external_solver_packages(self):
        write_archive(self.archive, self.version, extra={'core/solver.py': b'import warp as wp'})
        with self.assertRaisesRegex(ValueError, 'Unbundled solver dependency'):
            record_build(self.archive, self.version)

    def test_rejects_wheel_manifest_and_missing_root_entry(self):
        write_archive(self.archive, self.version, manifest_suffix='wheels = []\n')
        with self.assertRaisesRegex(ValueError, 'no wheels'):
            record_build(self.archive, self.version)
        write_archive(self.archive, self.version, extra={'__init__.py': None})
        with self.assertRaisesRegex(ValueError, 'lacks: __init__'):
            record_build(self.archive, self.version)

    def test_extra_or_wrong_zip_cannot_be_promoted(self):
        write_archive(self.archive, self.version)
        build = record_build(self.archive, self.version)
        build['packages']['runtime'] = {}
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            validate_packages(build, self.version)
        wrong = self.archive.with_name('ac9_cloth_sim-full.zip')
        self.archive.rename(wrong)
        with self.assertRaisesRegex(ValueError, 'filename'):
            record_build(wrong, self.version)


if __name__ == '__main__':
    unittest.main()
