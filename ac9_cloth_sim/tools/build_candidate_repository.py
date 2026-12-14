# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an unpublished candidate repository from Blender's generated index."""
import argparse
import html
import json
from pathlib import Path
import shutil
from urllib.parse import urlencode, urljoin, urlsplit

from check_release_scope import EXTENSION_ID, archive_filename, validate_archive
from verify_release_assets import PACKAGE, digest


def read_repository(source, version):
    source = Path(source).resolve()
    index = json.loads((source / 'index.json').read_text(encoding='utf-8'))
    rows = index.get('data')
    if (index.get('version') != 'v1' or not isinstance(rows, list) or len(rows) != 1
            or not isinstance(rows[0], dict) or rows[0].get('id') != EXTENSION_ID):
        raise ValueError('Expected one AC9 extension record in the Blender v1 catalog')
    row = rows[0]
    if row.get('version') != version:
        raise ValueError('Catalog version differs from the requested extension version')
    filename = archive_filename(version)
    if row.get('archive_url') not in (filename, './' + filename):
        raise ValueError('Input index must refer to the adjacent AC9 extension ZIP')
    archive = source / filename
    if not archive.resolve().is_relative_to(source):
        raise ValueError('Archive escaped the source directory')
    sha, size = digest(archive), archive.stat().st_size
    if size != row['archive_size'] or row['archive_hash'] != 'sha256:' + sha:
        raise ValueError('Archive differs from the validated index')
    manifest = validate_archive(archive, version)
    for key in ('id', 'type', 'version', 'blender_version_min', 'blender_version_max', 'platforms'):
        if manifest.get(key) != row.get(key):
            raise ValueError('Index and archive manifest disagree: ' + key)
    if row.get('python_versions'):
        raise ValueError('AC9 must not depend on a wheel Python version')
    return index, {'filename': filename, 'sha256': sha, 'bytes': size, 'version': version}


def install_link(row, base_url):
    query = {'repository': urljoin(base_url, 'index.json')}
    for key in ('blender_version_min', 'blender_version_max'):
        if row.get(key):
            query[key] = row[key]
    query['platforms'] = ','.join(row['platforms'])
    return urljoin(base_url, row['archive_url']) + '?' + urlencode(query)


def build_candidate(source, output, base_url, version):
    source, output = Path(source).resolve(), Path(output).resolve()
    parsed = urlsplit(base_url)
    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.query
            or parsed.fragment or parsed.username or parsed.password):
        raise ValueError('Use an absolute candidate base URL without query or credentials')
    if parsed.scheme == 'http' and parsed.hostname not in {'127.0.0.1', 'localhost', '::1'}:
        raise ValueError('Plain HTTP is restricted to loopback rehearsal')
    base_url = base_url.rstrip('/') + '/'
    if output.exists() or output == source or source in output.parents:
        raise ValueError('Candidate output must be a new folder outside the source repository')
    index, package = read_repository(source, version)
    row = index['data'][0]
    filename = package['filename']
    row['archive_url'] = './' + filename
    link = install_link(row, base_url)
    label = html.escape(version)
    main_link = html.escape(link, quote=True)
    repo_url = html.escape(urljoin(base_url, 'index.json'), quote=True)
    page = f'''<!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>AC9 Cloth Sim {label} 導入候補</title>
<style>body{{font:18px/1.7 sans-serif;max-width:740px;margin:36px auto;padding:0 24px;color:#20252b}}
.notice{{padding:12px;background:#fff0d1}}a.install{{display:inline-block;background:#265da0;color:white;padding:16px 24px;border-radius:6px}}
code{{overflow-wrap:anywhere}}</style>
<h1>AC9 Cloth Sim {label} 導入候補</h1>
<p class="notice">検証用の候補ページです。正式配布への切り替えはまだ行っていません。</p>
<p><a id="install-main" class="install" draggable="true" href="{main_link}">このリンクをBlenderへドラッグ</a></p>
<ol><li>上のリンクを、隔離した検査用Blender 5.2以降へドラッグします。</li>
<li>配布元が未登録なら追加を確認し、<strong>同じリンクをもう一度ドラッグ</strong>します。</li>
<li>AC9を有効にして、パターン編集を確認します。</li>
<li>シミュレーションを試す場合は、<a href="https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2">NeDO Neural Physics 1.6.2</a>を別にインストールして有効にします。</li></ol>
<p>オンラインアクセスを許可した検査用のBlender環境を使ってください。</p>
<p>配布元のURL <code>{repo_url}</code></p></html>'''
    output.mkdir(parents=True)
    shutil.copyfile(source / filename, output / filename)
    (output / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'index.html').write_text(page, encoding='utf-8')
    result = {'scope': 'unpublished candidate only', 'base_url': base_url, 'version': version,
              'links': {EXTENSION_ID: link}, 'packages': {PACKAGE: package},
              'source_index_sha256': digest(source / 'index.json')}
    (output / 'candidate.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--main-version', required=True)
    args = parser.parse_args()
    print(json.dumps(build_candidate(args.source_repo, args.out, args.base_url, args.main_version), indent=2))


if __name__ == '__main__':
    main()
