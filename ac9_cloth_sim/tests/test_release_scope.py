# SPDX-License-Identifier: GPL-3.0-or-later
"""A release must fail when required distribution work or artifacts are omitted."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import check_release_scope as M


class ReleaseScope(unittest.TestCase):
    def test_prepared_steps_are_accepted(self):
        M.validate_workflow('\n'.join('- name: '+n for n in M.REQUIRED)+'\n  name: extension-zip\n')
    def test_workflow_must_check_and_record_zip(self):
        with self.assertRaisesRegex(ValueError,'Required distribution CI omitted'):M.validate_workflow('- name: Build ZIP\n  name: extension-zip\n')
    def test_commented_steps_do_not_count(self):
        with self.assertRaises(ValueError):M.validate_workflow('\n'.join('# - name: '+n for n in M.REQUIRED)+'\n# name: extension-zip')
    def test_each_prepared_requirement_is_required(self):
        for omitted in (*M.REQUIRED,'extension-zip'):
            lines=['- name: '+n for n in M.REQUIRED if n!=omitted]
            if omitted!='extension-zip':lines.append('  name: extension-zip')
            with self.subTest(omitted=omitted),self.assertRaises(ValueError):M.validate_workflow('\n'.join(lines))
    def test_old_full_package_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'exactly one'):M.validate_packages({'packages':{'full':{}}},'0.4.1')
    def test_pending_publication_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'Publication incomplete'):M.require_publish_ready({'publication':{'ready':False,'remaining':['connection']}})
    def test_flag_alone_does_not_override_remaining_work(self):
        with self.assertRaises(ValueError):M.require_publish_ready({'publication':{'ready':True,'remaining':['connection']}})
    def test_explicit_completed_publication_is_accepted(self):
        M.require_publish_ready({'publication':{'ready':True,'remaining':[]}})
    def test_pr_docs_are_isolated_and_main_publication_stays_serialized(self):
        M.validate_docs_concurrency('concurrency:\n  group: '+M.DOCS_GROUP+'\n  cancel-in-progress: false\n')
    def test_global_pages_and_other_group_policies_are_rejected(self):
        for group in ('pages','docs','${{ github.ref }}'):
            with self.subTest(group=group),self.assertRaises(ValueError):
                M.validate_docs_concurrency('concurrency:\n  group: '+group+'\n  cancel-in-progress: false\n')
    def test_publication_queue_must_not_cancel_running_jobs(self):
        with self.assertRaises(ValueError):
            M.validate_docs_concurrency('concurrency:\n  group: '+M.DOCS_GROUP+'\n  cancel-in-progress: true\n')

    def test_preflight_has_its_own_run_group_and_only_main_publish_shares_pages(self):
        M.validate_publication_concurrency('concurrency:\n  group: '+M.PUBLISH_GROUP+'\n  cancel-in-progress: false\n')

    def test_preflight_cannot_replace_a_pending_pages_job(self):
        for group in ('pages', '${{ github.ref }}', M.PUBLISH_GROUP.replace("inputs.mode == 'publish'", "inputs.mode != 'publish'"),
                      M.PUBLISH_GROUP.replace('github.run_id', 'github.workflow')):
            with self.subTest(group=group), self.assertRaises(ValueError):
                M.validate_publication_concurrency('concurrency:\n  group: '+group+'\n  cancel-in-progress: false\n')

    def test_publication_cannot_cancel_running_pages_jobs(self):
        with self.assertRaises(ValueError):
            M.validate_publication_concurrency('concurrency:\n  group: '+M.PUBLISH_GROUP+'\n  cancel-in-progress: true\n')

if __name__=='__main__':unittest.main()
