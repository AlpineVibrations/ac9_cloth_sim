# SPDX-License-Identifier: GPL-3.0-or-later
"""Publication failure cases; no external mutations or network access."""
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import publish_distribution as publication
import catalog_site as site
from build_public_repository import release_url
from check_release_scope import ARTIFACT, PLATFORMS
from verify_release_assets import PACKAGE
from test_package_release import write_archive
from build_distribution import record_build

REPO = 'openfashion-labs/ac9_cloth_sim'
SHA = 'a' * 40


def writer_permission(user):
    return {'user': {'id': user['id']}, 'permission': 'write'}


def require_approval(pulls, reviews, sha, repo, permission_lookup=writer_permission):
    return publication.require_merged_approval(pulls, reviews, sha, repo, permission_lookup)


class Publication(unittest.TestCase):
    def setUp(self):
        # These regressions isolate asset/approval safety; real CHANGELOG validation
        # is exercised in test_publication_completion.py.
        notes = patch.object(publication, 'main_release_notes', return_value='Alpha release.\n- Changes.\n')
        notes.start(); self.addCleanup(notes.stop)

    def test_unapproved_assets_never_call_github(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(publication, 'validate_plan', return_value={'publication': {}}), patch.object(publication, 'command') as command:
            with self.assertRaisesRegex(ValueError, 'not been approved'):
                publication.Publisher(temporary, REPO).execute('123', SHA, Path(temporary))
            command.assert_not_called()

    def test_only_post_publication_install_check_may_remain(self):
        for remaining in (['distribution_terms_review'], ['public_repository_connection']):
            with self.subTest(remaining=remaining), self.assertRaises(ValueError):
                publication.require_asset_authorization({'publication': {'asset_publication_approved': True, 'remaining': remaining}})
        publication.require_asset_authorization({'publication': {'asset_publication_approved': True, 'remaining': ['production_install_update_check']}})

    def test_run_must_be_successful_internal_release_ci(self):
        run = {'head_sha': SHA, 'event': 'pull_request', 'status': 'completed', 'conclusion': 'success',
               'path': '.github/workflows/release.yml', 'head_repository': {'full_name': REPO}}
        publication.validate_run(run, SHA, REPO)
        for key, value in [('conclusion', 'failure'), ('head_sha', 'b' * 40), ('event', 'push'),
                           ('path', '.github/workflows/docs.yml'), ('head_repository', {'full_name': 'other/fork'})]:
            bad = {**run, key: value}
            with self.subTest(key=key), self.assertRaises(ValueError):publication.validate_run(bad, SHA, REPO)

    def test_approval_of_an_old_head_does_not_pass(self):
        pulls = [{'merged_at': '2026-11-25', 'head': {'sha': SHA, 'repo': {'full_name': REPO}}, 'base': {'ref': 'main'}}]
        with self.assertRaises(ValueError):
            require_approval(pulls, [{'state': 'APPROVED', 'commit_id': 'b' * 40, 'user': {'id': 1}, 'author_association': 'MEMBER'}], SHA, REPO)
        require_approval(pulls, [{'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 1}, 'author_association': 'MEMBER'}], SHA, REPO)
        pulls[0]['merged_at'] = None
        with self.assertRaises(ValueError):require_approval(pulls, [{'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 1}, 'author_association': 'MEMBER'}], SHA, REPO)

    def test_existing_asset_is_reused_but_never_overwritten(self):
        expected = {'bytes': 7, 'sha256': SHA + 'b' * 24}
        self.assertEqual(publication.asset_action(None, expected), 'upload')
        self.assertEqual(publication.asset_action({'size': 7, 'digest': 'sha256:' + expected['sha256']}, expected), 'verify-and-reuse')
        for existing in ({'size': 8}, {'size': 7, 'digest': 'sha256:' + 'c' * 64}):
            with self.assertRaises(ValueError):publication.asset_action(existing, expected)

    def test_old_approval_does_not_override_later_changes_or_dismissal(self):
        pulls = [{'merged_at': '2026-11-25', 'head': {'sha': SHA, 'repo': {'full_name': REPO}}, 'base': {'ref': 'main'}}]
        approval = {'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 1}, 'author_association': 'MEMBER'}
        for state in ('CHANGES_REQUESTED', 'DISMISSED'):
            later = {**approval, 'state': state}
            with self.subTest(state=state), self.assertRaises(ValueError):
                require_approval(pulls, [approval, later], SHA, REPO)
        require_approval(pulls, [{**approval, 'state': 'CHANGES_REQUESTED'}, approval], SHA, REPO)
        with self.assertRaises(ValueError):require_approval(pulls, [{**approval, 'user': None}], SHA, REPO)

    def test_repository_permission_is_required_regardless_of_association(self):
        pulls = [{'merged_at': 'now', 'head': {'sha': SHA, 'repo': {'full_name': REPO}}, 'base': {'ref': 'main'}}]
        review = {'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 1}}
        for association in ('OWNER', 'MEMBER', 'COLLABORATOR', 'CONTRIBUTOR', 'NONE', None):
            candidate = {**review, 'author_association': association}
            with self.subTest(association=association):
                self.assertEqual(require_approval(pulls, [candidate], SHA, REPO), pulls[0])
                with self.assertRaises(ValueError):
                    require_approval(pulls, [candidate], SHA, REPO,
                                     lambda user: {'user': {'id': user['id']}, 'permission': 'read'})
        with self.assertRaises(ValueError):
            publication.require_merged_approval(pulls, [review], SHA, REPO)

    def test_latest_other_sha_does_not_revive_older_approval(self):
        pulls = [{'merged_at': 'now', 'head': {'sha': SHA, 'repo': {'full_name': REPO}}, 'base': {'ref': 'main'}}]
        review = {'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 1}, 'author_association': 'MEMBER'}
        with self.assertRaises(ValueError):
            require_approval(pulls, [review, {**review, 'commit_id': 'b' * 40, 'author_association': 'NONE'}], SHA, REPO)

    def test_partial_upload_failure_never_publishes_a_release(self):
        publisher = publication.Publisher('.', REPO)
        publisher.ensure_asset = lambda *args: (_ for _ in ()).throw(RuntimeError('simulated upload failure'))
        with patch.object(publication, 'command') as command, self.assertRaises(RuntimeError):
            publisher.publish_assets({'version': '0.4.1', 'packages': {PACKAGE: {}}}, '0.4.1', SHA, Path('.'), [])
        command.assert_not_called()

    def test_retained_url_rejects_different_bytes_before_upload(self):
        build = {'version': '0.4.1', 'packages': {PACKAGE: {'path': 'ac9_cloth_sim-0.4.1.zip', 'sha256': 'b' * 64}}}
        urls = publication.planned_asset_urls(build, '0.4.1', REPO, [])
        with self.assertRaises(ValueError):
            publication.planned_asset_urls(build, '0.4.1', REPO, [{'url': urls[PACKAGE], 'sha256': 'c' * 64}])
        for invalid in (None, {}, [{'url': urls[PACKAGE], 'sha256': 'invalid'}]):
            with self.assertRaises(ValueError):publication.planned_asset_urls(build, '0.4.1', REPO, invalid)

    def test_catalog_versions_cannot_go_backwards(self):
        old = {'data': [{'id': 'main', 'version': '0.4.2'}]}
        with self.assertRaises(ValueError):publication.reject_downgrade(old, {'data': [{'id': 'main', 'version': '0.4.1'}]})
        publication.reject_downgrade(old, {'data': [{'id': 'main', 'version': '0.4.3'}]})

    def test_either_head_advance_rejects_an_old_pages_artifact(self):
        site.assert_heads('a', 'b', 'a', 'b')
        for current in [('new', 'b'), ('a', 'new'), ('a', '')]:
            with self.subTest(current=current), self.assertRaises(ValueError):site.assert_heads('a', 'b', *current)

    def test_public_index_checks_actual_anonymous_bytes(self):
        version = '0.4.1'
        url = release_url(version)
        record = {'url': url, 'bytes': 8, 'sha256': 'a' * 64}
        row = {'id': 'ac9_cloth_sim', 'version': version, 'archive_url': url, 'archive_size': 8,
               'archive_hash': 'sha256:' + 'a' * 64, 'platforms': sorted(PLATFORMS),
               'blender_version_min': '5.2.0'}
        index = {'version': 'v1', 'data': [row]}
        published = {'references': {'packages': {PACKAGE: record}}}
        site.verify_index(index, [record], published, lambda url: (8, 'a' * 64))
        with self.assertRaisesRegex(ValueError, 'bytes differ'):
            site.verify_index(index, [record], published, lambda url: (8, 'b' * 64))
        row['archive_size'] = 9
        with self.assertRaisesRegex(ValueError, 'differs from publication references'):
            site.verify_index(index, [record], published, lambda url: (8, 'a' * 64))

    def test_previously_published_split_catalog_stays_verifiable(self):
        refs, rows, ledger = {}, [], []
        for role in ('full', 'main', 'runtime'):
            url = f'https://github.com/{REPO}/releases/download/v0.4.1/{role}.zip'
            record = {'url': url, 'bytes': 8, 'sha256': 'a' * 64}
            refs[role] = record; ledger.append(record)
            if role != 'full':rows.append({'id': 'ac9_cloth_sim' + ('_runtime' if role == 'runtime' else ''),
                'archive_url': url, 'archive_size': 8, 'archive_hash': 'sha256:' + 'a' * 64})
        index = {'version': 'v1', 'data': rows}; published = {'references': {'packages': refs}}
        site.verify_index(index, ledger, published, lambda url: (8, 'a' * 64))
        with self.assertRaisesRegex(ValueError, 'bytes differ'):
            site.verify_index(index, ledger, published, lambda url: (8, 'b' * 64))
        tampered = copy.deepcopy(index);tampered['data'][0]['archive_size'] = 9
        with self.assertRaises(ValueError):site.verify_index(tampered, ledger, published, lambda url: (8, 'a' * 64))

    def test_all_uploaded_bytes_are_checked_before_publishing_and_then_checked_anonymously(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = b'tested extension'
            path = root / 'ac9_cloth_sim-0.4.1.zip'
            path.write_bytes(data)
            entry = {'path': str(path), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
            publisher = publication.Publisher(root, REPO);checked = [];published = set()
            def ensure(tag, entry, head):
                checked.append(entry['path']);name = Path(entry['path']).name
                return {'tag': tag, 'name': name, 'url': f'https://github.com/{REPO}/releases/download/{tag}/{name}'}
            publisher.ensure_asset = ensure
            publisher.release = lambda tag: {'draft': tag not in published, 'prerelease': False, 'published_at': '2026-11-25' if tag in published else None}
            publisher.api = Mock(return_value={'tag_name': 'v0.4.1', 'draft': False, 'prerelease': False, 'published_at': '2026-11-25',
                                               'name': 'AC9 Cloth Sim 0.4.1', 'body': 'Alpha release.\n- Changes.\n'})
            def cmd(*args, **kwargs):
                self.assertEqual(len(checked), 1)
                self.assertEqual(args[:3], ('gh', 'release', 'edit'))
                published.add(args[3]);return ''
            def download(url, **kwargs):
                self.assertTrue(url.endswith('/' + path.name))
                return io.BytesIO(data)
            build = {'version': '0.4.1', 'packages': {PACKAGE: entry}}
            with patch.object(publication, 'command', side_effect=cmd), patch.object(publication.urllib.request, 'urlopen', side_effect=download):
                result = publisher.publish_assets(build, '0.4.1', SHA, root, [])
            self.assertEqual(set(result['packages']), {PACKAGE})
            self.assertEqual(len(published), 1)
            with patch.object(publication, 'command', side_effect=cmd), patch.object(publication.urllib.request, 'urlopen', return_value=io.BytesIO(b'corrupted')):
                with self.assertRaises(ValueError):publisher.publish_assets(build, '0.4.1', SHA, root, [])

    def test_overlay_preserves_the_whole_site_and_other_channels(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temporary:
            root = Path(temporary).resolve();origin = root / 'origin.git';work = root / 'work'
            def git(*args, cwd=None):
                result = subprocess.run(['git', *args], cwd=cwd, capture_output=True, encoding='utf-8')
                if result.returncode:raise RuntimeError(result.stderr)
                return result.stdout.strip()
            git('init', '--bare', str(origin));git('clone', str(origin), str(work))
            git('checkout', '-b', 'main', cwd=work)
            (work / 'website/static').mkdir(parents=True)
            (work / 'website/static/manual.txt').write_text('existing manual')
            git('add', '.', cwd=work)
            def commit(message):git('-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', message, cwd=work)
            commit('initial');git('push', '-u', 'origin', 'main', cwd=work)
            git('checkout', '-b', publication.CATALOG, cwd=work)
            directory = work / publication.PREFIX;directory.mkdir(parents=True)
            for name in ('index.json', 'index.html', 'publication-ledger.json', 'publication.json'):(directory / name).write_text('{}\n')
            other = work / 'website/static/extensions/other';other.mkdir();(other / 'index.json').write_text('{"retained":true}\n')
            git('add', '.', cwd=work);commit('catalog');git('push', 'origin', publication.CATALOG, cwd=work)
            git('checkout', 'main', cwd=work)
            result = site.overlay(work)
            self.assertEqual((work / 'website/static/manual.txt').read_text(), 'existing manual')
            self.assertEqual((other / 'index.json').read_text(), '{"retained":true}\n')
            self.assertTrue((directory / 'index.html').exists())
            self.assertIn('/ja/installation/', (directory / 'index.html').read_text(encoding='utf-8'))
            self.assertIn('/installation/', (directory / 'index.html').read_text(encoding='utf-8'))
            site.assert_heads(result['source_head'], result['catalog_sha'], site.remote_head(work, 'main'), site.remote_head(work, publication.CATALOG))


class PublicationRobustness(unittest.TestCase):
    def setUp(self):
        notes = patch.object(publication, 'main_release_notes', return_value='Alpha release.\n- Changes.\n')
        notes.start(); self.addCleanup(notes.stop)

    def preflight_fixture(self, root):
        (root / 'blender_manifest.toml').write_text('version = "0.5.0"\nname = "日本語テスト"\n', encoding='utf-8')
        publisher = publication.Publisher(root, REPO)
        publisher.inspect_assets = Mock(return_value={'checked': True})
        head = 'b' * 40
        publisher.current_head = Mock(return_value=head)
        pulls = [{'number': 14, 'merged_at': 'now', 'head': {'sha': SHA, 'repo': {'full_name': REPO}}, 'base': {'ref': 'main'}}]
        reviews = [{'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 7, 'login': 'reviewer'},
                    'author_association': 'CONTRIBUTOR'}]
        publisher.api_list = Mock(side_effect=[pulls, reviews])
        run = {'head_sha': SHA, 'event': 'pull_request', 'status': 'completed', 'conclusion': 'success',
               'path': '.github/workflows/release.yml', 'head_repository': {'full_name': REPO}}
        publisher.api = Mock(side_effect=lambda endpoint: run if endpoint.startswith('actions/runs/')
                             else {'user': {'id': 7}, 'permission': 'admin'})
        build = {'version': '0.5.0', 'packages': {PACKAGE: {
            'path': str(root / 'ac9_cloth_sim-0.5.0.zip'), 'sha256': 'c' * 64, 'bytes': 8}}}
        calls = []
        def command(*args, **kwargs):
            calls.append(args)
            if args[:3] == ('git', 'rev-parse', 'HEAD'):return head
            if args[:2] == ('git', 'fetch'):return ''
            if args[:3] == ('git', 'diff', '--name-only'):return ''
            if args[:3] == ('git', 'ls-remote', 'origin'):
                return head if args[3].startswith('refs/tags/') else ''
            if args[:2] == ('git', 'rev-parse'):return head
            if args[:3] == ('gh', 'run', 'download'):
                self.assertEqual(args[args.index('--name') + 1], ARTIFACT)
                directory = Path(args[-1]);directory.mkdir(parents=True)
                (directory / 'build.json').write_text('{"note":"配布確認"}', encoding='utf-8')
                return ''
            if args[:3] == ('git', 'worktree', 'add'):
                Path(args[-2]).mkdir(parents=True);return ''
            raise AssertionError('Unexpected command during preflight: ' + repr(args))
        return publisher, build, calls, command

    def test_relocation_uses_the_reviewed_zip_and_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            repository = root / 'repository'
            repository.mkdir()
            archive = repository / 'ac9_cloth_sim-0.5.0.zip'
            write_archive(archive, '0.5.0')
            build = record_build(archive, '0.5.0')
            entry = build['packages'][PACKAGE]
            entry['path'] = '/other-runner/ac9_cloth_sim-0.5.0.zip'
            row = {'id': 'ac9_cloth_sim', 'version': '0.5.0', 'type': 'add-on', 'archive_url': './' + archive.name,
                   'archive_hash': 'sha256:' + entry['sha256'], 'archive_size': entry['bytes'],
                   'platforms': sorted(PLATFORMS), 'blender_version_min': '5.2.0'}
            index = repository / 'index.json'
            index.write_text(json.dumps({'version': 'v1', 'data': [row]}), encoding='utf-8')
            self.assertEqual(publication.relocate_build(build, root, '0.5.0')['packages'][PACKAGE]['path'],
                             str(archive))
            row['archive_url'] = 'https://example.invalid/ac9.zip'
            index.write_text(json.dumps({'version': 'v1', 'data': [row]}), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'adjacent AC9'):
                publication.relocate_build(build, root, '0.5.0')

    def test_complete_preflight_issues_zero_remote_mutations(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary);publisher, build, calls, command = self.preflight_fixture(root)
            publisher.publish_assets = Mock(side_effect=AssertionError('no publish during preflight'))
            with patch.object(publication, 'validate_plan', return_value={'version': '0.5.0', 'publication': {
                    'asset_publication_approved': True, 'remaining': ['production_install_update_check']}}), \
                    patch.object(publication, 'command', side_effect=command), \
                    patch.object(publication, 'relocate_build', return_value=build):
                report = publisher.execute('123', SHA, root / 'preflight', preflight=True)
            publisher.publish_assets.assert_not_called()
            publisher.inspect_assets.assert_called_once_with(build, '0.5.0')
            self.assertEqual(report['remote_mutations'], 0)
            self.assertEqual(json.loads((root / 'preflight/preflight.json').read_text(encoding='utf-8')), report)
            self.assertFalse(any(c[:2] == ('git', 'push') or c[:2] == ('gh', 'release')
                                 or c[:3] == ('gh', 'workflow', 'run') for c in calls))
            publisher.api.assert_any_call('collaborators/reviewer/permission')

    def test_execution_rechecks_main_after_successful_preflight(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary);publisher, build, calls, command = self.preflight_fixture(root)
            scope = {'version': '0.5.0', 'publication': {'asset_publication_approved': True, 'remaining': []}}
            with patch.object(publication, 'validate_plan', return_value=scope), \
                    patch.object(publication, 'command', side_effect=command), \
                    patch.object(publication, 'relocate_build', return_value=build):
                publisher.execute('123', SHA, root / 'preflight', preflight=True)
                publisher.current_head.return_value = 'd' * 40
                publisher.publish_assets = Mock()
                with self.assertRaisesRegex(ValueError, 'Reviewed CI tree'):
                    publisher.execute('123', SHA, root / 'execute')
            publisher.publish_assets.assert_not_called()

    def test_restarting_same_publication_preserves_catalog_parent(self):
        references = {'packages': {PACKAGE: {'sha256': 'c' * 64}}}
        original = publication.catalog_publication(None, SHA, '123', 'main', 'first-parent', references)
        replay = publication.catalog_publication(original, SHA, '123', 'main', 'current-catalog', references)
        self.assertEqual(original, replay)
        reused = copy.deepcopy(references)
        reused['packages'][PACKAGE]['reuse_existing'] = True
        replay = publication.catalog_publication(original, SHA, '123', 'main', 'current-catalog', reused)
        self.assertEqual(original, replay)
        for key, value in [('source_sha', 'new-source'), ('run_id', 'new-run'), ('main_head', 'new-main'),
                           ('references', {'packages': {}})]:
            changed = {**original, key: value}
            result = publication.catalog_publication(changed, SHA, '123', 'main', 'current-catalog', references)
            self.assertEqual(result['catalog_parent'], 'current-catalog')

    def test_cli_requires_explicit_single_mode_and_does_not_call_api(self):
        for args in ([], ['--execute', '--preflight'], ['--execute']):
            with patch.object(sys, 'argv', ['publish_distribution.py', *args]), \
                    patch.dict(publication.os.environ, {'GITHUB_REPOSITORY': REPO}), \
                    patch.object(publication, 'command') as command, patch('sys.stderr', new_callable=io.StringIO), \
                    self.assertRaises(SystemExit):
                publication.main()
            command.assert_not_called()

    def test_permission_identity_and_role_are_fail_closed(self):
        user = {'id': 7}
        for permission in ({}, None, {'user': None}, {'user': {'id': True}, 'permission': 'admin'},
                           {'user': {'id': 8}, 'permission': 'admin'}):
            with self.subTest(permission=permission), self.assertRaises(ValueError):
                publication.repository_write_access(user, permission)
        for role in ('read', 'none', 'triage', 'maintain', None, 'OWNER'):
            self.assertFalse(publication.repository_write_access(user, {'user': user, 'permission': role}))
        for role in ('admin', 'write'):
            self.assertTrue(publication.repository_write_access(user, {'user': user, 'permission': role}))
        self.assertTrue(publication.repository_write_access(user, {'user': user, 'permission': 'write', 'role_name': 'maintain'}))

    def test_read_only_inspection_checks_existing_bytes_without_uploading(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            publisher = publication.Publisher(root, REPO)
            data = b'tested'; sha = hashlib.sha256(data).hexdigest()
            publisher.release = Mock(return_value={'assets': [{'name': 'ac9_cloth_sim-0.5.0.zip', 'size': len(data), 'digest': 'sha256:' + sha}]})
            build = {'version': '0.5.0', 'packages': {PACKAGE: {'path': 'ac9_cloth_sim-0.5.0.zip', 'sha256': sha, 'bytes': len(data)}}}
            def command(*args, **kwargs):
                self.assertEqual(args[:3], ('gh', 'release', 'download'))
                Path(args[-1], 'ac9_cloth_sim-0.5.0.zip').write_bytes(data)
                return ''
            with patch.object(publication, 'command', side_effect=command) as calls:
                result = publisher.inspect_assets(build, '0.5.0')
            self.assertEqual(result[PACKAGE]['action'], 'verify-and-reuse')
            self.assertEqual(calls.call_count, 1)
            with patch.object(publication, 'command', side_effect=lambda *a, **kw: Path(a[-1], 'ac9_cloth_sim-0.5.0.zip').write_bytes(b'changed')):
                with self.assertRaisesRegex(ValueError, 'Existing asset bytes differ'):
                    publisher.inspect_assets(build, '0.5.0')

    def test_unseen_release_is_not_created_by_inspection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            publisher = publication.Publisher(root, REPO);publisher.release = Mock(return_value=None)
            build = {'version': '0.5.0', 'packages': {PACKAGE: {'path': 'ac9_cloth_sim-0.5.0.zip', 'sha256': 'a' * 64, 'bytes': 8}}}
            with patch.object(publication, 'command') as command:
                result = publisher.inspect_assets(build, '0.5.0')
            self.assertFalse(result[PACKAGE]['release_visible'])
            command.assert_not_called()

    def test_permission_api_errors_do_not_fall_back_to_member_association(self):
        pulls = [{'merged_at': 'now', 'head': {'sha': SHA, 'repo': {'full_name': REPO}}, 'base': {'ref': 'main'}}]
        review = {'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 7}, 'author_association': 'OWNER'}
        with self.assertRaisesRegex(RuntimeError, 'API denied'):
            require_approval(pulls, [review], SHA, REPO, Mock(side_effect=RuntimeError('API denied')))

    def test_permission_endpoint_uses_valid_login_and_checks_id_in_guard(self):
        publisher = publication.Publisher('.', REPO)
        publisher.api = Mock(return_value={'user': {'id': 7}, 'permission': 'admin'})
        user = {'id': 7, 'login': 'reviewer'}
        self.assertTrue(publication.repository_write_access(user, publisher.reviewer_permission(user)))
        publisher.api.assert_called_once_with('collaborators/reviewer/permission')
        for login in ('../reviewer', 'reviewer?role=admin', 'reviewer/name', '', None):
            with self.subTest(login=login), self.assertRaises(ValueError):
                publisher.reviewer_permission({'id': 7, 'login': login})

    def test_fork_and_non_main_approvals_are_rejected(self):
        review = {'state': 'APPROVED', 'commit_id': SHA, 'user': {'id': 7}}
        for fork, base in [('external/fork', 'main'), (REPO, 'feature')]:
            pulls = [{'merged_at': 'now', 'head': {'sha': SHA, 'repo': {'full_name': fork}}, 'base': {'ref': base}}]
            lookup = Mock(side_effect=AssertionError('must reject before lookup'))
            with self.assertRaises(ValueError):require_approval(pulls, [review], SHA, REPO, lookup)
            lookup.assert_not_called()

    def test_draft_creation_waits_for_visibility_and_creates_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            publisher = publication.Publisher(temporary, REPO)
            release = {'draft': True, 'assets': []}
            publisher.release = Mock(side_effect=[None, None, None, release])
            data = b'tested'
            entry = {'path': str(Path(temporary) / 'ac9_cloth_sim-0.5.0.zip'),
                     'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
            calls = []
            def command(*args, **kwargs):
                calls.append(args)
                if args[:3] == ('gh', 'release', 'download'):
                    Path(args[-1], 'ac9_cloth_sim-0.5.0.zip').write_bytes(data)
                return ''
            with patch.object(publication, 'command', side_effect=command), patch.object(publication.time, 'sleep'):
                publisher.ensure_asset('v0.5.0', entry, SHA)
            self.assertEqual(sum(c[:3] == ('gh', 'release', 'create') for c in calls), 1)
            self.assertEqual(sum(c[:3] == ('gh', 'release', 'upload') for c in calls), 1)

    def test_invisible_draft_stops_before_upload_with_bounded_reads(self):
        publisher = publication.Publisher('.', REPO)
        publisher.release = Mock(return_value=None)
        with patch.object(publication, 'command') as command, patch.object(publication.time, 'sleep') as sleep:
            with self.assertRaisesRegex(ValueError, 'Release state is not visible'):
                publisher.ensure_asset('v0.5.0', {'path': 'ac9_cloth_sim-0.5.0.zip'}, SHA)
        self.assertEqual(publisher.release.call_count, 8)
        self.assertEqual(sleep.call_count, 6)
        self.assertEqual(command.call_count, 1)
        self.assertEqual(command.call_args.args[:3], ('gh', 'release', 'create'))

    def test_wait_does_not_retry_api_failures_or_duplicates(self):
        publisher = publication.Publisher('.', REPO)
        for error in (RuntimeError('API failed'), ValueError('Duplicate release tag')):
            publisher.release = Mock(side_effect=error)
            with patch.object(publication.time, 'sleep') as sleep, self.assertRaises(type(error)):
                publisher.wait_release('v0.5.0')
            self.assertEqual(publisher.release.call_count, 1)
            sleep.assert_not_called()

    def test_wait_for_published_state_is_bounded(self):
        publisher = publication.Publisher('.', REPO)
        live = {'draft': False, 'published_at': 'now'}
        publisher.release = Mock(side_effect=[None, {'draft': True}, live])
        with patch.object(publication.time, 'sleep'):
            self.assertEqual(publisher.wait_release('v0.5.0', published=True), live)


if __name__ == '__main__':unittest.main()
