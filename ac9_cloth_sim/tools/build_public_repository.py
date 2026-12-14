# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a public preview catalog from independently verified asset references.

This writes only a new local directory. It performs no upload, deployment or
network verification; the publisher must provide actual downloaded-asset checks.
"""
import argparse
import json
from pathlib import Path

from build_candidate_repository import install_link, read_repository
from check_release_scope import archive_filename
from installation_redirect import render_redirect
from verify_release_assets import PACKAGE, valid_asset_url, valid_sha256

EXPECTED_BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/extensions/preview/'


def release_url(version):
    return ('https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/'
            f'v{version}/{archive_filename(version)}')


def build_public(source, references, existing, output, base_url, version):
    output, source = Path(output), Path(source)
    if base_url != EXPECTED_BASE or references.get('channel') != 'preview':
        raise ValueError('Unexpected preview channel or repository URL')
    if output.exists() or type(existing) is not list:
        raise ValueError('New output directory and explicit retained ledger are required')
    packages = references.get('packages', {})
    if set(packages) != {PACKAGE}:
        raise ValueError('One AC9 extension publication reference is required')
    retained = {}
    records = []
    for record in existing:
        if (not isinstance(record, dict) or not valid_asset_url(record.get('url'))
                or not valid_sha256(record.get('sha256'))):
            raise ValueError('Invalid retained publication record')
        if record['url'] in retained and retained[record['url']] != record['sha256']:
            raise ValueError('Conflicting retained publication records')
        retained[record['url']] = record['sha256']; records.append(record)
    record = packages[PACKAGE]
    url, sha, size = record.get('url'), record.get('sha256'), record.get('bytes')
    if (url != release_url(version) or not valid_sha256(sha) or type(size) is not int or size <= 0):
        raise ValueError('Invalid publication reference')
    if url in retained and retained[url] != sha:
        raise ValueError('Refusing retained URL content changes')
    if url not in retained:
        records.append({'url': url, 'sha256': sha, 'bytes': size})
    index, local = read_repository(source, version)
    if sha != local['sha256'] or size != local['bytes']:
        raise ValueError('References differ from checked repository bytes')
    row = index['data'][0]
    row['archive_url'] = url
    links = {PACKAGE: install_link(row, base_url)}
    page = render_redirect()
    output.mkdir(parents=True)
    (output / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (output / 'index.html').write_text(page + '\n', encoding='utf-8')
    (output / 'publication-ledger.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    return {'channel': 'preview', 'links': links, 'retained_records': len(records)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True); parser.add_argument('--references', type=Path, required=True)
    parser.add_argument('--existing', type=Path, required=True); parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--base-url', required=True); parser.add_argument('--main-version', required=True)
    args = parser.parse_args()
    print(json.dumps(build_public(args.source_repo, json.loads(args.references.read_text()),
                                 json.loads(args.existing.read_text()), args.out, args.base_url, args.main_version)))


if __name__ == '__main__':main()
