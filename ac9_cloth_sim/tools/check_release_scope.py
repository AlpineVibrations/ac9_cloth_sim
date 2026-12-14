# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject omitted distribution requirements independently of an ordinary successful ZIP build."""
import argparse
import ast
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tomllib
import zipfile

from verify_release_assets import PACKAGE, digest

EXTENSION_ID = 'ac9_cloth_sim'
PLATFORMS = {'macos-arm64', 'windows-x64', 'linux-x64'}
ARTIFACT = 'extension-zip'
REQUIRED = ('Check package and publication contracts', 'Validate and build the extension',
            'Record the tested extension ZIP', 'Install the ZIP in an isolated offline Blender profile')
REQUIRED_FILES = {'__init__.py', 'blender_manifest.toml', 'LICENSE', 'THIRD_PARTY_NOTICES.txt',
                  'LLM/manifest.toml', 'tests/test_band_on_edge.py', 'workspace.blend', 'avatar.blend',
                  'BUILD_INFO.txt'}
EXCLUDED_DIRS = {'__pycache__', 'wheels', 'node_modules', 'newton', 'newton_patch', 'warp', 'nedo_sim'}
EXCLUDED_ROOT = {'docs', 'website', 'CLAUDE.md', 'CHANGELOG.md'}
EXTERNAL_IMPORTS = {'newton', 'warp', 'scipy', 'nedo_sim'}
BINARY_SUFFIXES = {'.whl', '.so', '.dll', '.dylib', '.pyd', '.exe', '.a', '.lib', '.bin', '.zip'}
BINARY_MAGIC = {b'\x7fELF', b'\xfe\xed\xfa\xce', b'\xce\xfa\xed\xfe',
                b'\xfe\xed\xfa\xcf', b'\xcf\xfa\xed\xfe',
                b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}
DOCS_GROUP="${{ github.event_name == 'pull_request' && format('docs-pr-{0}', github.event.pull_request.number) || 'pages' }}"
PUBLISH_GROUP="${{ github.ref == 'refs/heads/main' && inputs.mode == 'publish' && 'pages' || format('publication-preflight-{0}', github.run_id) }}"

def validate_workflow(text):
    missing=[name for name in REQUIRED if not re.search(r'(?m)^\s*- name: '+re.escape(name)+r'\s*$',text)]
    if not re.search(r'(?m)^\s*name: '+re.escape(ARTIFACT)+r'\s*$',text):missing.append(ARTIFACT)
    if missing:raise ValueError('Required distribution CI omitted: '+', '.join(missing))

def validate_docs_concurrency(text):
    match=re.search(r'(?m)^concurrency:[ \t]*\n((?:[ \t]+[^\n]*(?:\n|$))+)',text)
    lines=[] if match is None else [line.strip() for line in match[1].splitlines()]
    if 'group: '+DOCS_GROUP not in lines or 'cancel-in-progress: false' not in lines:
        raise ValueError('PR docs must use a separate queue while main retains the pages group')

def addon_dir(root):
    """The add-on's folder in a repository top: ac9_cloth_sim/ (the top itself for a commit from before it was moved)."""
    nested=Path(root)/'ac9_cloth_sim'
    return nested if (nested/'blender_manifest.toml').is_file() else Path(root)

def validate_publication_concurrency(text):
    match=re.search(r'(?m)^concurrency:[ \t]*\n((?:[ \t]+[^\n]*(?:\n|$))+)',text)
    lines=[] if match is None else [line.strip() for line in match[1].splitlines()]
    if 'group: '+PUBLISH_GROUP not in lines or 'cancel-in-progress: false' not in lines:
        raise ValueError('Only main publication may share pages; preflight must use a unique run group')

def validate_plan(root):
    scope=json.loads((root/'.github/release_scope.json').read_text(encoding='utf-8'))
    manifest=tomllib.loads((addon_dir(root)/'blender_manifest.toml').read_text(encoding='utf-8'))
    if scope.get('schema')!=1 or scope.get('version')!=manifest['version']:raise ValueError('Release scope version differs from package')
    if scope.get('distribution') != 'single' or scope.get('channel') != 'preview':
        raise ValueError('Expected an explicit single-extension preview scope')
    if scope.get('required_packages') != [PACKAGE]:
        raise ValueError('Expected exactly one extension package')
    validate_manifest(manifest, scope['version'])
    publication=scope.get('publication')
    if not isinstance(publication,dict) or type(publication.get('ready')) is not bool or not isinstance(publication.get('remaining'),list):raise ValueError('Explicit publication state required')
    if publication['ready'] and publication['remaining']:raise ValueError('Ready publication still has unresolved requirements')
    if type(publication.get('asset_publication_approved')) is not bool:raise ValueError('Explicit asset publication approval state required')
    validate_workflow((root/'.github/workflows/release.yml').read_text(encoding='utf-8'))
    publisher=(root/'.github/workflows/publish-distribution.yml').read_text(encoding='utf-8')
    docs=(root/'.github/workflows/docs.yml').read_text(encoding='utf-8')
    if 'tools/publish_distribution.py' not in publisher:
        raise ValueError('Explicit reviewed-artifact publication workflow is missing')
    validate_publication_concurrency(publisher)
    if 'catalog_site.py overlay' not in docs or 'catalog_site.py guard' not in docs:
        raise ValueError('Persistent catalog and stale-generation guard must be connected')
    validate_docs_concurrency(docs)
    if '--clobber' in (root/'.github/workflows/release.yml').read_text(encoding='utf-8'):
        raise ValueError('Legacy release workflow must not overwrite public assets')
    return scope

def archive_filename(version):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Expected a numeric extension version')
    return f'{EXTENSION_ID}-{version}.zip'


def validate_manifest(manifest, version):
    if (manifest.get('id') != EXTENSION_ID or manifest.get('type') != 'add-on'
            or manifest.get('version') != version):
        raise ValueError('Unexpected AC9 extension ID, type or version')
    platforms = manifest.get('platforms', [])
    if (len(platforms) != len(PLATFORMS) or set(platforms) != PLATFORMS
            or manifest.get('blender_version_min') != '5.2.0' or 'wheels' in manifest):
        raise ValueError('Expected all three platforms, Blender 5.2 minimum and no wheels')


def validate_archive(path, version):
    path = Path(path)
    if path.name != archive_filename(version):
        raise ValueError('Unexpected AC9 extension filename')
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(name.casefold() for name in names)):
            raise ValueError('Duplicate extension archive member')
        if missing := REQUIRED_FILES.difference(names):
            raise ValueError('Extension ZIP lacks: ' + ', '.join(sorted(missing)))
        for item in archive.infolist():
            name = item.filename
            parts = PurePosixPath(name).parts
            if (name.startswith('/') or '\\' in name or ':' in name
                    or any(part.startswith('.') or part.lower() in EXCLUDED_DIRS for part in name.split('/'))
                    or parts[0] in EXCLUDED_ROOT or stat.S_ISLNK(item.external_attr >> 16)
                    or parts[-1].lower() == 'runtime_contract.json'
                    or BINARY_SUFFIXES.intersection(PurePosixPath(name.lower()).suffixes)):
                raise ValueError('Unexpected extension archive member: ' + name)
            if not item.is_dir():
                with archive.open(item) as stream:
                    header = stream.read(4)
                if header in BINARY_MAGIC or header.startswith(b'MZ'):
                    raise ValueError('Executable binary in extension archive: ' + name)
            if name.endswith('.py') and parts[0] not in {'tests', 'tools'}:
                for node in ast.walk(ast.parse(archive.read(item), filename=name)):
                    if isinstance(node, ast.ImportFrom) and node.level == 0:
                        imported = [node.module]
                    elif isinstance(node, ast.Import):
                        imported = [alias.name for alias in node.names]
                    else:
                        continue
                    if EXTERNAL_IMPORTS.intersection(module.split('.')[0] for module in imported):
                        raise ValueError(f'Unbundled solver dependency in {name}:{node.lineno}')
        if archive.testzip() is not None:
            raise ValueError('Corrupt extension archive')
        manifest = tomllib.loads(archive.read('blender_manifest.toml').decode('utf-8'))
    validate_manifest(manifest, version)
    return manifest


def validate_packages(build, version):
    packages = build.get('packages', {})
    if set(packages) != {PACKAGE} or build.get('version') != version:
        raise ValueError('Expected a test record for exactly one AC9 extension at the release version')
    entry = packages[PACKAGE]
    path = Path(entry['path'])
    if path.stat().st_size != entry['bytes'] or digest(path) != entry['sha256']:
        raise ValueError('Extension ZIP differs from build record')
    validate_archive(path, version)
    return {PACKAGE: {'bytes': entry['bytes'], 'sha256': entry['sha256']}}


def require_publish_ready(scope):
    if scope['publication']['ready'] is not True or scope['publication']['remaining']:
        raise ValueError('Publication incomplete: '+', '.join(scope['publication']['remaining']))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]);p.add_argument('--phase',choices=('plan','packages','publish'),required=True);p.add_argument('--build',type=Path);a=p.parse_args()
    scope=validate_plan(a.root);result={'phase':a.phase,'version':scope['version'],'publication_ready':scope['publication']['ready'],'remaining':scope['publication']['remaining']}
    if a.phase=='packages':
        if a.build is None:p.error('--build is required for package verification')
        result['packages']=validate_packages(json.loads(a.build.read_text(encoding='utf-8')),scope['version'])
    if a.phase=='publish':require_publish_ready(scope)
    print(json.dumps(result))

if __name__=='__main__':main()
