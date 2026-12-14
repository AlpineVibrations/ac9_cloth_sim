# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise NeDO's save handler with accepted result references and real archives."""
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


class Garment(dict):
    modifiers = ()


class NeDOResultArchive(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.garment = Garment()
        self.props = SimpleNamespace(dress_status='')
        self.handlers = SimpleNamespace(persistent=lambda fn: fn, load_pre=[], undo_pre=[], redo_pre=[],
                                        save_pre=[], save_post=[])
        context = SimpleNamespace(scene=SimpleNamespace(ac9_cloth_sim=self.props),
                                  preferences=SimpleNamespace(addons={}))
        self.bpy = SimpleNamespace(app=SimpleNamespace(handlers=self.handlers), context=context,
                                   data=SimpleNamespace(filepath=''))

        # Keep Blender-facing imports local to this fixture. The save handler,
        # result reader, and workspace copier all run against real files.
        name = '_ac9_nedo_archive_test'
        package = ModuleType(name)
        package.__path__ = [str(Path(__file__).resolve().parents[1])]
        blend_record = ModuleType(name + '.blend_record')
        blend_record.garments = lambda: [self.garment]
        dress = ModuleType(name + '.dress')
        dress.job_of = self.job_of
        self.enterContext(patch.dict(sys.modules, {'bpy': self.bpy, name: package,
                                                  blend_record.__name__: blend_record, dress.__name__: dress}))
        self.archive = importlib.import_module(name + '.job_archive')
        self.results = importlib.import_module(name + '.result_reference')
        self.workspace = self.archive.W
        self.names = self.workspace.RN
        self.archive.register()

    def job_of(self, garment):
        result = self.results.resolve(garment)
        return result.path if result else None

    def make_job(self, name):
        job = self.root / 'working' / name
        job.mkdir(parents=True)
        info = dict(solver={'name': 'NeDO'}, names=['Panel'], dir=str(job), pattern=str(job / self.names.PATTERN))
        (job / self.names.JOB).write_text(json.dumps(info), encoding='utf8')
        for filename in (self.names.INDEX, self.names.PATTERN, self.names.FINAL, self.names.PC2):
            (job / filename).write_bytes(f'{name}/{filename}'.encode())
        self.archive.remember(self.bpy.context, job)
        return job

    def accept(self, job):
        self.archive.accept_result(self.garment, str(job), None)

    def save(self, folder):
        for handler in self.handlers.save_pre:
            handler(str(folder / 'scene.blend'))
        return folder / 'AC9_ClothSim_jobs'

    def test_first_save_copies_only_the_current_accepted_result(self):
        previous = self.make_job('previous')
        self.accept(previous)
        current = self.make_job('current')
        self.accept(current)
        unaccepted = self.make_job('unaccepted')
        self.assertEqual(self.job_of(self.garment), str(current))
        self.assertIsNone(self.workspace.archived_path(current))

        destination = self.save(self.root / 'project')

        self.assertEqual(self.workspace.archived_path(current), str(destination / current.name))
        self.assertEqual(self.job_of(self.garment), str(current))
        self.assertFalse((destination / previous.name).exists())
        self.assertFalse((destination / unaccepted.name).exists())

    def test_saved_archive_survives_removal_of_the_working_result(self):
        job = self.make_job('accepted')
        self.accept(job)
        files = {file.name: file.read_bytes() for file in job.iterdir() if file.name != self.names.JOB}
        destination = self.save(self.root / 'project') / job.name
        self.assertEqual(self.workspace.archived_path(job), str(destination))
        shutil.rmtree(job)

        archived = self.results.open_result(destination)
        self.assertTrue(archived.exists())
        self.assertEqual(archived.info['solver']['name'], 'NeDO')
        self.assertEqual(archived.info['dir'], str(destination))
        self.assertEqual(archived.info['pattern'], str(destination / self.names.PATTERN))
        for filename, expected in files.items():
            with self.subTest(filename=filename):
                self.assertEqual((destination / filename).read_bytes(), expected)

    def test_failed_save_keeps_the_accepted_result_and_can_retry(self):
        job = self.make_job('accepted')
        self.accept(job)
        project = self.root / 'project'
        project.mkdir()
        blocked_destination = project / 'AC9_ClothSim_jobs'
        blocked_destination.touch()

        self.save(project)

        self.assertIn('The result is kept locally', self.props.dress_status)
        self.assertEqual(self.job_of(self.garment), str(job))
        self.assertIsNone(self.workspace.archived_path(job))
        blocked_destination.unlink()
        destination = self.save(project) / job.name
        self.assertEqual(self.workspace.archived_path(job), str(destination))


if __name__ == '__main__':
    unittest.main()
