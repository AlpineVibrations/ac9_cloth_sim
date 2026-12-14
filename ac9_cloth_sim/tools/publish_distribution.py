# SPDX-License-Identifier: GPL-3.0-or-later
"""Promote one reviewed CI build without rebuilding or overwriting release assets.

Only the explicit --execute path performs external mutations. License/asset
authorization is recorded separately in release_scope.json by the maintainer.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request

from build_candidate_repository import read_repository
from check_release_scope import ARTIFACT, addon_dir, archive_filename, validate_packages, validate_plan
from verify_release_assets import PACKAGE, digest, verify_release_assets, valid_asset_url, valid_sha256

from installation_redirect import write_redirect

CATALOG = 'distribution-catalog'
PREFIX = 'website/static/extensions/preview'
BASE_URL = 'https://openfashion-labs.github.io/ac9_cloth_sim/extensions/preview/'


def command(*args, cwd=None):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding='utf-8')
    if result.returncode:
        detail = result.stderr.strip()
        # Keep diagnostics, but never echo credentials from the process environment.
        for name, value in os.environ.items():
            if len(value) >= 4 and any(word in name.upper() for word in ('TOKEN', 'PASSWORD', 'SECRET')):
                detail = detail.replace(value, '[REDACTED]')
        raise RuntimeError('Command failed: ' + ' '.join(map(str, args[:2]))
                           + f' (exit {result.returncode})\n' + detail)
    return result.stdout.strip()


def main_release_notes(root, version):
    """Use exactly one dated CHANGELOG section, before any remote mutation."""
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Expected a numeric main release version')
    text = (Path(root) / 'CHANGELOG.md').read_text(encoding='utf-8')
    headings = list(re.finditer(r'^## \[([^\]\n]+)\]([^\n]*)$', text, re.M))
    selected = [i for i, heading in enumerate(headings) if heading[1] == version]
    if len(selected) != 1:
        raise ValueError('Exactly one CHANGELOG section is required for ' + version)
    i = selected[0]; heading = headings[i]
    if not re.fullmatch(r'\s*-\s*\d{4}-\d{2}-\d{2}\s*', heading[2]):
        raise ValueError('Release CHANGELOG section must have a publication date')
    body = text[heading.end():headings[i + 1].start() if i + 1 < len(headings) else len(text)].strip()
    if (not body or not re.search(r'(?i)\balpha\b|α', body)
            or not re.search(r'(?m)^[-*] \S', body)):
        raise ValueError('Release notes must include changes and an explicit alpha notice')
    if re.search(r'(?i)not published yet|in preparation|公開準備中', body):
        raise ValueError('Release CHANGELOG section still describes an unpublished candidate')
    return body + '\n'


def command_with_notes(*args, body):
    # A file preserves newlines and avoids the Windows command-line length limit.
    with tempfile.TemporaryDirectory() as temporary:
        notes = Path(temporary) / 'release-notes.md'
        notes.write_text(body, encoding='utf-8')
        return command(*args, '--notes-file', str(notes))


def require_asset_authorization(scope):
    publication = scope.get('publication', {})
    if publication.get('asset_publication_approved') is not True:
        raise ValueError('Asset publication has not been approved')
    if set(publication.get('remaining', [])) - {'production_install_update_check'}:
        raise ValueError('Connection or distribution terms remain unresolved')


def validate_run(run, sha, repo):
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Expected an exact source SHA')
    if (run.get('head_sha') != sha or run.get('event') != 'pull_request'
            or run.get('status') != 'completed' or run.get('conclusion') != 'success'
            or run.get('path') != '.github/workflows/release.yml'
            or run.get('head_repository', {}).get('full_name') != repo):
        raise ValueError('Expected successful release CI from the same repository and source')


def repository_write_access(user, permission):
    """Bind repository permission to the immutable review author ID, not association."""
    identity = permission.get('user') if isinstance(permission, dict) else None
    if (not isinstance(identity, dict) or type(identity.get('id')) is not int
            or type(user.get('id')) is not int or identity['id'] != user['id']):
        raise ValueError('Repository permission identity must match the review author')
    return permission.get('permission') in {'write', 'admin'}


def require_merged_approval(pulls, reviews, sha, repo, permission_lookup=None):
    candidates = [p for p in pulls if p.get('merged_at') and p['head']['sha'] == sha
                  and p['head']['repo']['full_name'] == repo and p['base']['ref'] == 'main']
    latest = {}
    for review in reviews:
        if review.get('state') not in {'APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'}:
            continue
        user = review.get('user') or {}
        if type(user.get('id')) is not int:
            raise ValueError('Review author must be identifiable')
        latest[user['id']] = review
    if len(candidates) != 1 or any(r['state'] == 'CHANGES_REQUESTED' for r in latest.values()):
        raise ValueError('A merged PR and approval of this exact source are required')
    if permission_lookup is None:
        raise ValueError('Repository permission verification is required for publication approval')
    for review in latest.values():
        if review['state'] == 'APPROVED' and review.get('commit_id') == sha:
            user = review['user']
            if repository_write_access(user, permission_lookup(user)):
                return candidates[0]
    raise ValueError('An exact-source approval by a verified repository writer is required')


def asset_action(existing, expected):
    if existing is None:
        return 'upload'
    if existing.get('size') != expected['bytes']:
        raise ValueError('Existing asset size differs; never overwrite')
    remote_digest = existing.get('digest')
    if remote_digest and remote_digest != 'sha256:' + expected['sha256']:
        raise ValueError('Existing asset hash differs; never overwrite')
    return 'verify-and-reuse'


def planned_asset_urls(build, version, repo, retained):
    if type(retained) is not list:
        raise ValueError('Retained ledger must be a list')
    old = {}
    for record in retained:
        if (not isinstance(record, dict) or not valid_asset_url(record.get('url'))
                or not valid_sha256(record.get('sha256'))):
            raise ValueError('Invalid retained publication record')
        if record['url'] in old and old[record['url']] != record['sha256']:
            raise ValueError('Conflicting retained records')
        old[record['url']] = record['sha256']
    urls = {}
    for role, entry in build['packages'].items():
        tag = 'v' + version
        url = f'https://github.com/{repo}/releases/download/{tag}/{Path(entry["path"]).name}'
        if not valid_asset_url(url) or url in old and old[url] != entry['sha256']:
            raise ValueError('Planned URL conflicts with retained bytes')
        urls[role] = url
    return urls


def reject_downgrade(old_index, new_index):
    old = {r['id']: r['version'] for r in old_index['data']}
    for row in new_index['data']:
        version = row['version']
        if not re.fullmatch(r'\d+\.\d+\.\d+', version):
            raise ValueError('Expected a numeric Blender extension version')
        if row['id'] in old and tuple(map(int, version.split('.'))) < tuple(map(int, old[row['id']].split('.'))):
            raise ValueError('Refusing catalog downgrade')


def relocate_build(build, directory, version):
    if set(build.get('packages', {})) != {PACKAGE}:
        raise ValueError('Expected one AC9 extension package')
    repository = Path(directory) / 'repository'
    archive = repository / archive_filename(version)
    entry = build['packages'][PACKAGE]
    entry['path'] = str(archive.resolve())
    validate_packages(build, version)
    _, indexed = read_repository(repository, version)
    if any(indexed[key] != entry[key] for key in ('sha256', 'bytes')):
        raise ValueError('Reviewed build record differs from the repository index')
    return build


def catalog_publication(previous, sha, run_id, head, parent, references):
    result = {'source_sha': sha, 'run_id': run_id, 'main_head': head,
              'catalog_parent': parent, 'references': references}
    if isinstance(previous, dict) and all(previous.get(key) == result[key] for key in (
            'source_sha', 'run_id', 'main_head')):
        old_refs = previous.get('references')
        old_packages = old_refs.get('packages') if isinstance(old_refs, dict) else None
        packages = references.get('packages')
        same_assets = (isinstance(old_packages, dict) and isinstance(packages, dict)
                       and old_refs.get('channel') == references.get('channel')
                       and set(old_packages) == set(packages)
                       and all(isinstance(old_packages[role], dict)
                               and all(old_packages[role].get(key) == entry.get(key)
                                       for key in ('url', 'sha256', 'bytes'))
                               for role, entry in packages.items()))
        if same_assets:
            # reuse_existing describes this attempt, not different publication bytes.
            result['catalog_parent'] = previous.get('catalog_parent')
            result['references'] = old_refs
    return result


class Publisher:
    def __init__(self, root, repo):
        self.root, self.repo = Path(root).resolve(), repo
        if repo != 'openfashion-labs/ac9_cloth_sim':
            raise ValueError('Unexpected publication repository')

    def api(self, endpoint):
        return json.loads(command('gh', 'api', f'repos/{self.repo}/{endpoint}'))

    def api_list(self, endpoint):
        pages = json.loads(command('gh', 'api', '--paginate', '--slurp', f'repos/{self.repo}/{endpoint}'))
        return [item for page in pages for item in page]

    def reviewer_permission(self, user):
        login = user.get('login')
        if (type(user.get('id')) is not int or not isinstance(login, str)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}(?:\[bot\])?', login)):
            raise ValueError('Review author must have an identifiable GitHub login and ID')
        return self.api('collaborators/' + login + '/permission')

    def current_head(self):
        return command('git', 'ls-remote', 'origin', 'refs/heads/main', cwd=self.root).split()[0]

    def release(self, tag):
        # Listing first distinguishes an absent release from an API/auth failure.
        pages = json.loads(command('gh', 'api', '--paginate', '--slurp', f'repos/{self.repo}/releases?per_page=100'))
        matches = [r for page in pages for r in page if r['tag_name'] == tag]
        if len(matches) > 1:
            raise ValueError('Duplicate release tag')
        return matches[0] if matches else None

    def wait_release(self, tag, *, published=False):
        # Only retry successful reads whose new object/state is not visible yet.
        # API errors, malformed responses and duplicates propagate immediately.
        for delay in (0, 1, 2, 4, 8, 16, 30):
            if delay:
                time.sleep(delay)
            release = self.release(tag)
            if release is not None and (not published or (
                    release.get('draft') is False and release.get('published_at'))):
                return release
        raise ValueError('Release state is not visible yet: ' + tag
                         + '; retry preflight and the same inputs in a fresh work directory')

    def inspect_assets(self, build, version):
        """Read-only inspection; absence is not a guarantee that no private draft exists."""
        main_release_notes(self.root, version)
        releases, planned = {}, {}
        for role, entry in build['packages'].items():
            tag = 'v' + version
            if tag not in releases:
                releases[tag] = self.release(tag)
            release = releases[tag]
            name = Path(entry['path']).name
            matches = [a for a in release['assets'] if a['name'] == name] if release is not None else []
            if len(matches) > 1:
                raise ValueError('Duplicate asset name')
            action = asset_action(matches[0] if matches else None, entry)
            if action == 'verify-and-reuse':
                with tempfile.TemporaryDirectory() as temporary:
                    command('gh', 'release', 'download', tag, '--repo', self.repo,
                            '--pattern', name, '--dir', temporary)
                    downloaded = Path(temporary) / name
                    if downloaded.stat().st_size != entry['bytes'] or digest(downloaded) != entry['sha256']:
                        raise ValueError('Existing asset bytes differ; never overwrite')
            planned[role] = {'tag': tag, 'name': name, 'action': action,
                             'release_visible': release is not None}
        return planned

    def ensure_asset(self, tag, entry, source_sha):
        body = main_release_notes(self.root, tag.removeprefix('v'))
        release = self.release(tag)
        if release is None:
            command_with_notes('gh', 'release', 'create', tag, '--repo', self.repo, '--target', source_sha,
                               '--verify-tag', '--draft', '--prerelease=false', '--latest=false',
                               '--title', 'AC9 Cloth Sim ' + tag[1:], body=body)
            release = self.wait_release(tag)
        name = Path(entry['path']).name
        matches = [a for a in release['assets'] if a['name'] == name]
        if len(matches) > 1:
            raise ValueError('Duplicate asset name')
        action = asset_action(matches[0] if matches else None, entry)
        if action == 'upload':
            command('gh', 'release', 'upload', tag, entry['path'], '--repo', self.repo)
        # Authenticated download also works for new draft assets; compare before publication.
        with tempfile.TemporaryDirectory() as temporary:
            command('gh', 'release', 'download', tag, '--repo', self.repo, '--pattern', name, '--dir', temporary)
            if digest(Path(temporary) / name) != entry['sha256']:
                raise ValueError('Uploaded/reused asset differs from tested bytes')
        return {'tag': tag, 'name': name, 'url': f'https://github.com/{self.repo}/releases/download/{tag}/{name}'}

    def publish_assets(self, build, version, head, work, ledger):
        # Fail before creating/uploading anything if the public notes are unfinished.
        body = main_release_notes(self.root, version)
        tag = 'v' + version
        record = self.ensure_asset(tag, build['packages'][PACKAGE], head)
        release = self.wait_release(tag)
        if release['draft'] or release.get('prerelease') is not False:
            command_with_notes('gh', 'release', 'edit', tag, '--repo', self.repo,
                               '--draft=false', '--prerelease=false', '--latest=true',
                               '--title', 'AC9 Cloth Sim ' + version, body=body)
        self.verify_latest(version)
        release = self.wait_release(tag, published=True)
        downloaded = work / ('public-' + record['name'])
        with urllib.request.urlopen(record['url'], timeout=60) as response, downloaded.open('wb') as stream:
            shutil.copyfileobj(response, stream)
        asset = {'label': PACKAGE, 'url': record['url'], 'download_path': str(downloaded),
                 'release_published': bool(release.get('published_at')), 'release_draft': release['draft']}
        return verify_release_assets(build, [asset], ledger)

    def verify_latest(self, version):
        """HTTP success alone is insufficient: Latest must be this normal release."""
        latest = self.api('releases/latest')
        if (latest.get('tag_name') != 'v' + version or latest.get('draft') is not False
                or latest.get('prerelease') is not False or not latest.get('published_at')):
            raise ValueError('Latest release does not identify the published application v' + version)
        expected_body = main_release_notes(self.root, version).strip()
        body = latest.get('body')
        if (latest.get('name') != 'AC9 Cloth Sim ' + version or not isinstance(body, str)
                or body.replace('\r\n', '\n').strip() != expected_body):
            raise ValueError('Latest release title/body differ from the reviewed CHANGELOG section')
        return latest

    def execute(self, run_id, sha, work, *, preflight=False):
        if not re.fullmatch(r'[1-9][0-9]*', run_id):
            raise ValueError('Expected a numeric run ID')
        scope = validate_plan(self.root)
        require_asset_authorization(scope)
        run = self.api(f'actions/runs/{run_id}')
        validate_run(run, sha, self.repo)
        command('git', 'fetch', 'origin', sha, cwd=self.root)
        head = command('git', 'rev-parse', 'HEAD', cwd=self.root)
        if self.current_head() != head or command('git', 'diff', '--name-only', sha, head, cwd=self.root):
            raise ValueError('Reviewed CI tree must exactly match current main')
        pulls = self.api_list(f'commits/{sha}/pulls?per_page=100')
        matching = [p for p in pulls if p.get('merged_at') and p['head']['sha'] == sha]
        if len(matching) != 1:
            raise ValueError('Expected one merged PR for the tested head')
        reviews = self.api_list(f'pulls/{matching[0]["number"]}/reviews?per_page=100')
        require_merged_approval(pulls, reviews, sha, self.repo, self.reviewer_permission)
        artifact = work / 'tested'
        command('gh', 'run', 'download', run_id, '--repo', self.repo, '--name', ARTIFACT, '--dir', str(artifact))
        version = tomllib.loads((addon_dir(self.root) / 'blender_manifest.toml').read_text(encoding='utf-8'))['version']
        build = relocate_build(json.loads((artifact / 'build.json').read_text(encoding='utf-8')), artifact, version)
        if version != scope['version']:
            raise ValueError('Scope and artifact versions differ')
        # The maintainer prepares the protected tag. Publication never creates one.
        tag = 'v' + version
        if not command('git', 'ls-remote', 'origin', 'refs/tags/' + tag, cwd=self.root):
            raise ValueError('Required remote tag is missing: ' + tag)
        command('git', 'fetch', 'origin', 'tag', tag, cwd=self.root)
        if command('git', 'rev-parse', tag + '^{commit}', cwd=self.root) != head:
            raise ValueError('AC9 release tag must identify the reviewed main commit')
        remote = command('git', 'ls-remote', 'origin', 'refs/heads/' + CATALOG, cwd=self.root)
        parent = remote.split()[0] if remote else None
        catalog = work / 'catalog'
        if parent:
            command('git', 'fetch', 'origin', parent, cwd=self.root)
        command('git', 'worktree', 'add', '--detach', str(catalog), parent or head, cwd=self.root)
        destination = catalog / PREFIX
        ledger = json.loads((destination / 'publication-ledger.json').read_text(encoding='utf-8')) if parent else []
        # No mutation has occurred before every source/authorization/package/retained-ledger check.
        planned_asset_urls(build, version, self.repo, ledger)
        if parent:
            reject_downgrade(json.loads((destination / 'index.json').read_text(encoding='utf-8')),
                             json.loads((artifact / 'repository/index.json').read_text(encoding='utf-8')))
        assets = self.inspect_assets(build, version)
        if self.current_head() != head:
            raise ValueError('main advanced before publication')
        if preflight:
            report = {'passed': True, 'source_sha': sha, 'main_head': head, 'run_id': run_id,
                      'catalog_parent': parent, 'remote_mutations': 0,
                      'assets': assets,
                      'packages': {role: {'sha256': entry['sha256'], 'bytes': entry['bytes']}
                                   for role, entry in build['packages'].items()}}
            (work / 'preflight.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
            print(json.dumps(report))
            return report
        references = self.publish_assets(build, version, head, work, ledger)
        refs_path, old_path = work / 'references.json', work / 'retained.json'
        refs_path.write_text(json.dumps(references), encoding='utf-8')
        old_path.write_text(json.dumps(ledger), encoding='utf-8')
        generated = work / 'generated'
        command(sys.executable, str(addon_dir(self.root) / 'tools/build_public_repository.py'), '--source-repo', str(artifact / 'repository'),
                '--references', str(refs_path), '--existing', str(old_path), '--out', str(generated),
                '--base-url', BASE_URL, '--main-version', version)
        destination.mkdir(parents=True, exist_ok=True)
        for filename in ('index.json', 'publication-ledger.json'):
            shutil.copyfile(generated / filename, destination / filename)
        write_redirect(destination)
        publication_path = destination / 'publication.json'
        previous = json.loads(publication_path.read_text(encoding='utf-8')) if publication_path.exists() else None
        publication = catalog_publication(previous, sha, run_id, head, parent, references)
        publication_path.write_text(json.dumps(publication, indent=2) + '\n', encoding='utf-8')
        command('git', 'add', PREFIX, cwd=catalog)
        changed = command('git', 'status', '--porcelain', cwd=catalog)
        if changed:
            command('git', '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com',
                    'commit', '-m', f'Publish preview catalog for {version} from run {run_id}', cwd=catalog)
            if self.current_head() != head:
                raise ValueError('main advanced; catalog was not pushed')
            command('git', 'push', 'origin', 'HEAD:refs/heads/' + CATALOG, cwd=catalog)
        command('gh', 'workflow', 'run', 'docs.yml', '--repo', self.repo, '--ref', 'main')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id'); parser.add_argument('--source-sha')
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--execute', action='store_true')
    modes.add_argument('--preflight', action='store_true')
    modes.add_argument('--check-access', action='store_true')
    parser.add_argument('--reviewer-login'); parser.add_argument('--reviewer-id', type=int)
    parser.add_argument('--work', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    publisher = Publisher(root, os.environ.get('GITHUB_REPOSITORY', ''))
    if args.check_access:
        if not args.reviewer_login or args.reviewer_id is None:
            parser.error('Access checks require reviewer login and immutable ID')
        user = {'login': args.reviewer_login, 'id': args.reviewer_id}
        permission = publisher.reviewer_permission(user)
        print(json.dumps({'user_id': user['id'], 'permission': permission.get('permission'),
                          'writer': repository_write_access(user, permission)}))
        return
    if not args.run_id or not args.source_sha or args.work is None:
        parser.error('Preflight/publication require run ID, source SHA and a fresh work directory')
    args.work.mkdir(parents=True, exist_ok=False)
    try:
        publisher.execute(args.run_id, args.source_sha, args.work, preflight=args.preflight)
    except Exception as error:
        (args.work / 'failure.json').write_text(json.dumps({
            'passed': False, 'mode': 'preflight' if args.preflight else 'publish',
            'run_id': args.run_id, 'source_sha': args.source_sha,
            'error': str(error)}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        raise


if __name__ == '__main__':
    main()
