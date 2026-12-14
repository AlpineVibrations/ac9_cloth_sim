# SPDX-License-Identifier: GPL-3.0-or-later
"""Public catalog creation from artificial package fixtures; no publication."""
import json
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build_public_repository as public
import test_candidate_repository as fixture
from verify_release_assets import PACKAGE


class PublicRepository(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.CandidateRepository()
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.source = self.fixture.source;self.output = self.fixture.root / 'public'
        row, = self.fixture.rows
        self.refs = {'channel': 'preview', 'packages': {PACKAGE: {
            'url': public.release_url('0.4.1'),
            'sha256': row['archive_hash'].removeprefix('sha256:'), 'bytes': row['archive_size']}}}

    def build(self, existing=None):
        return public.build_public(self.source, self.refs, [] if existing is None else existing, self.output, public.EXPECTED_BASE, '0.4.1')

    def test_only_small_metadata_is_written_with_absolute_install_urls(self):
        result = self.build()
        self.assertEqual({p.name for p in self.output.iterdir()}, {'index.json', 'index.html', 'publication-ledger.json'})
        index = json.loads((self.output / 'index.json').read_text())
        self.assertEqual(len(index['data']), 1)
        for row in index['data']:self.assertTrue(row['archive_url'].startswith('https://github.com/'))
        query = parse_qs(urlsplit(result['links'][PACKAGE]).query)
        self.assertEqual(query['repository'], [public.EXPECTED_BASE + 'index.json'])
        page = (self.output / 'index.html').read_text(encoding='utf-8')
        self.assertIn('../../ja/installation/', page)
        self.assertIn('../../installation/', page)
        self.assertNotIn('draggable=', page)
        self.assertNotIn('127.0.0.1', page)
        self.assertNotIn('候補', page)

    def test_old_records_are_retained_and_current_zip_is_deduplicated(self):
        old = {'url': 'https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v0.3.0/old.zip', 'sha256': 'c' * 64}
        current = self.refs['packages'][PACKAGE]
        self.build([old, current])
        ledger = json.loads((self.output / 'publication-ledger.json').read_text())
        self.assertIn(old, ledger);self.assertEqual(sum(r['url'] == current['url'] for r in ledger), 1)

    def test_existing_url_with_different_content_is_rejected(self):
        with self.assertRaises(ValueError):self.build([{**self.refs['packages'][PACKAGE], 'sha256': 'f' * 64}])
        self.assertFalse(self.output.exists())

    def test_references_must_match_actual_package_bytes(self):
        self.refs['packages'][PACKAGE]['sha256'] = '0' * 64
        with self.assertRaises(ValueError):self.build()
        self.assertFalse(self.output.exists())

    def test_refuses_an_asset_under_the_wrong_release_tag(self):
        record = self.refs['packages'][PACKAGE]
        record['url'] = record['url'].replace('/v0.4.1/', '/v0.4.0/')
        with self.assertRaisesRegex(ValueError, 'Invalid publication reference'):
            self.build()

    def test_unknown_ledger_or_missing_role_is_not_a_first_release(self):
        with self.assertRaises(ValueError):self.build({})
        del self.refs['packages'][PACKAGE]
        with self.assertRaises(ValueError):self.build()


if __name__ == '__main__':unittest.main()
