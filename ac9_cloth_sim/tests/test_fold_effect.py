# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the fold field table agrees with the interface."""
import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = '_ac9_fold_effect_test'
definition = importlib.util.spec_from_file_location(
    PACKAGE, ROOT / '__init__.py', submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(definition)
sys.modules[PACKAGE] = package
definition.loader.exec_module(package)
FE = __import__(PACKAGE + '.core.fold_effect', fromlist=['fold_effect'])

SOURCE = {n: (ROOT / n).read_text(encoding='utf-8') for n in ('draft_tool.py', 'ui.py')}


class FoldEffect(unittest.TestCase):
    def test_every_field_is_a_registered_property(self):
        for f in FE.FIELDS:
            self.assertTrue(any(f"bpy.types.Scene.{f['prop']} =" in src for src in SOURCE.values()), f['prop'])

    def test_rules(self):
        for f in FE.FIELDS:
            self.assertIn(f['live'], ('folded', 'no'), f['key'])
            self.assertIn(f['kind'], ('line', 'seam'), f['key'])
        # nothing acts while no run goes; a field that cannot take a run's change is grayed while it runs
        for f in FE.FIELDS:
            self.assertTrue(FE.enabled(f['prop'], False, False))
            self.assertFalse(FE.live_now(f['prop'], False, True))
            self.assertEqual(FE.enabled(f['prop'], True, True), f['live'] != 'no')
            self.assertFalse(FE.enabled(f['prop'], True, False))

    def test_no_takes_effect_lines(self):
        # the live marks and the gray say it; lines that came at the press moved the panel (user 2026-12-01)
        self.assertNotIn('Takes effect now', SOURCE['ui.py'])
        self.assertNotIn('draw_live_note', SOURCE['ui.py'])

    def test_the_fields_are_gated_by_the_table(self):
        # the internal line's live fields and grayed fields ask the table, not their own condition
        for f in FE.FIELDS:
            if f['kind'] == 'line':
                self.assertIn(f'FE.enabled("{f["prop"]}"', SOURCE['draft_tool.py'], f['prop'])
        self.assertFalse(FE.live_field("ac9_seam_fold_angle"))
        self.assertFalse(FE.live_field("ac9_iline_end_taper"))


if __name__ == '__main__':
    unittest.main()
