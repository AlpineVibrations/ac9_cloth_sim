# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject an unavailable installation entry even when ZIPs and HTTP 200 pass."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import urllib.request
from urllib.parse import parse_qs, urlsplit, urljoin

from build_public_repository import release_url
from check_release_scope import EXTENSION_ID, PLATFORMS

NEDO_RELEASE = 'https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2'
BASE = 'https://openfashion-labs.github.io/ac9_cloth_sim/'
ENTRY = {'ja': BASE + 'ja/installation/', 'en': BASE + 'installation/'}
LEGACY = BASE + 'extensions/preview/'
INDEX = LEGACY + 'index.json'
SOURCES = {'README.md': 'ja', 'README.en.md': 'en', 'docs/ja/index.md': 'ja',
           'docs/en/index.md': 'en', 'docs/ja/install.md': 'ja', 'docs/en/install.md': 'en'}
ROUTES = {'': 'en', 'ja/': 'ja', 'install/': 'en', 'ja/install/': 'ja'}
STALE = re.compile(r'公開準備中|正式公開前|まだ利用できません|まだ配布していません|'
                   r'in preparation|not available yet|not published yet|candidate is not published|'
                   r'public release remains\s+\d+\.\d+\.\d+', re.I)


class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.parts = []; self.skip = 0
        self.headings = []; self.heading = None; self.link = None

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'template'):
            self.skip += 1
        if not self.skip and tag == 'a':
            self.link = dict(attrs); self.link['text'] = []
            self.links.append(self.link)
        if not self.skip and tag == 'h1':
            self.heading = []

    def handle_endtag(self, tag):
        if tag == 'a' and self.link is not None:
            self.link['text'] = ' '.join(' '.join(self.link['text']).split())
            self.link = None
        if not self.skip and tag == 'h1' and self.heading is not None:
            self.headings.append(' '.join(' '.join(self.heading).split()))
            self.heading = None
        if tag in ('script', 'style', 'template') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
            if self.link is not None:self.link['text'].append(data)
            if self.heading is not None:
                self.heading.append(data)


def check_sources(root):
    result = []
    for name, language in SOURCES.items():
        text = (Path(root) / name).read_text(encoding='utf-8')
        text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
        text = re.sub(r'^```.*?^```[^\n]*', '', text, flags=re.S | re.M)
        visible = re.sub(r'<details\b.*?</details>', '', text, flags=re.S | re.I)
        targets = re.findall(r'\[[^\]\n]+\]\(([^)]+)\)', visible)
        link = ENTRY[language] in targets or (name.startswith('docs/') and 'installation.md' in targets)
        if not link or STALE.search(text):
            raise ValueError('Installation entry is missing or still unpublished: ' + name)
        result.append(name)
    return {'source_pages': len(result), 'entry_pages': result}


def check_page(text, label, language='en'):
    page = Page(); page.feed(text)
    visible = ' '.join(' '.join(page.parts).split())
    if STALE.search(visible) or not any(urljoin(BASE, link.get('href', '')).rstrip('/') == ENTRY[language].rstrip('/') for link in page.links):
        raise ValueError('Rendered installation entry is missing or unpublished: ' + label)
    return page


def check_legacy_drag_page(text, index, language):
    page = Page(); page.feed(text)
    data = index.get('data', [])
    if len(data) != 2 or {row.get('id') for row in data} != {'ac9_cloth_sim', 'ac9_cloth_sim_runtime'}:
        raise ValueError('Installation catalog must include the main add-on and Runtime exactly once')
    rows = {row['id']: row for row in index['data']}
    for row in rows.values():
        archive = urlsplit(row.get('archive_url', ''))
        if (not re.fullmatch(r'\d+\.\d+\.\d+', row.get('version', ''))
                or not row.get('archive_url', '').startswith('https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/')
                or archive.query or archive.fragment or not archive.path.endswith('.zip')):
            raise ValueError('Invalid package version or distribution URL in installation catalog')
    if sum(link.get('draggable') == 'true' for link in page.links) != 1:
        raise ValueError('Only the main add-on has a drag link on this page')
    for package_id in ('ac9_cloth_sim',):
        row = rows[package_id]
        archive = row['archive_url']
        if not archive.startswith('https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/'):
            raise ValueError('Unexpected archive origin in installation index')
        candidates = []
        for link in page.links:
            url = urlsplit(link.get('href', ''))
            query = parse_qs(url.query)
            archive_base = url._replace(query='', fragment='').geturl()
            if (link.get('draggable') == 'true' and archive_base == archive
                    and query.get('repository') == [INDEX]
                    and query.get('platforms') == ['windows-x64']):
                candidates.append(link)
        if len(candidates) != 1:
            raise ValueError('Missing or ambiguous public drag link: ' + package_id)
        link = candidates[0]
        query = parse_qs(urlsplit(link['href']).query)
        for key in ('blender_version_min', 'blender_version_max', 'python_versions'):
            value = row.get(key)
            expected = [','.join(value) if isinstance(value, list) else value] if value else None
            if query.get(key) != expected:
                raise ValueError('Drag link constraints differ from catalog: ' + key)
        if language is not None:
            labels = {'ja': '本体をBlenderへドラッグ', 'en': 'Drag the main add-on into Blender'}
            expected_label = labels[language]
            if link['text'] != expected_label:
                raise ValueError('Installation drag label is in the wrong language: ' + str(language))
    version = rows['ac9_cloth_sim']['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Unexpected public main version')
    if page.headings != ['AC9 Cloth Sim ' + version]:
        raise ValueError('Installation page displayed version differs from the catalog')
    full = f'https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v{version}/ac9_cloth_sim-{version}-full.zip'
    if not any(link.get('href') == full for link in page.links):
        raise ValueError('Missing all-in-one alternative on public installation page')
    visible = ' '.join(page.parts)
    if not all(name in visible for name in ('Newton', 'Warp')):
        raise ValueError('Physics engine instructions must identify Newton and Warp')
    if language is not None:
        install = BASE + ('ja/' if language == 'ja' else '') + 'install'
        if not any(urljoin(BASE, link.get('href', '')) in (install+'#runtime-install', install+'/#runtime-install') for link in page.links):
            raise ValueError('Missing physics engine instructions in add-on preferences')
    return {'drag_links': 1, 'version': version}


def check_drag_page(text, index, language=None):
    rows = index.get('data', [])
    if not isinstance(rows, list) or len(rows) != 1:
        return check_legacy_drag_page(text, index, language)
    row, = rows
    version = row.get('version', '')
    archive = release_url(version)
    platforms = row.get('platforms', [])
    if (index.get('version') != 'v1' or row.get('id') != EXTENSION_ID or row.get('archive_url') != archive
            or len(platforms) != len(PLATFORMS) or set(platforms) != PLATFORMS
            or row.get('blender_version_min') != '5.2.0' or row.get('python_versions')):
        raise ValueError('Invalid single-ZIP installation catalog')

    page = Page()
    page.feed(text)
    drags = [link for link in page.links if link.get('draggable') == 'true']
    if len(drags) != 1:
        raise ValueError('Expected one public AC9 drag link')
    link, = drags
    url = urlsplit(link['href'])
    expected = {'repository': [INDEX], 'platforms': [','.join(platforms)], 'blender_version_min': ['5.2.0']}
    if row.get('blender_version_max'):
        expected['blender_version_max'] = [row['blender_version_max']]
    if url._replace(query='', fragment='').geturl() != archive or url.fragment or parse_qs(url.query) != expected:
        raise ValueError('Public AC9 drag link differs from the catalog')
    labels = {'ja': '本体をBlenderへドラッグ', 'en': 'Drag the main add-on into Blender'}
    if language is not None and link['text'] != labels[language]:
        raise ValueError('Installation drag label is in the wrong language: ' + language)
    if page.headings != ['AC9 Cloth Sim ' + version]:
        raise ValueError('Installation page displayed version differs from the catalog')
    targets = {link.get('href') for link in page.links}
    if not {archive, NEDO_RELEASE}.issubset(targets):
        raise ValueError('Installation page must link to the AC9 ZIP and the separate NeDO release')
    return {'drag_links': 1, 'version': version}


def check_legacy(text):
    page = Page(); page.feed(text)
    targets = {urljoin(LEGACY, link.get('href', '')) for link in page.links}
    if not set(ENTRY.values()).issubset(targets):
        raise ValueError('Legacy installation URL must guide to both language pages')
    if any(link.get('draggable') == 'true' for link in page.links):
        raise ValueError('Legacy page must not retain a second installation catalog UI')
    return {'legacy_routes': 1}


def check_build(directory, expected_version=None):
    directory = Path(directory)
    def read(route):
        files = [directory / route / 'index.html']
        if route:
            files.append(directory / (route.rstrip('/') + '.html'))
        path = next((p for p in files if p.is_file()), None)
        if path is None:
            raise ValueError('Missing built user entry: ' + route)
        return path.read_text(encoding='utf-8')
    for route, language in ROUTES.items():
        check_page(read(route), route or '/', language)
    index = json.loads((directory / 'extensions/preview/index.json').read_text(encoding='utf-8'))
    for language, url in ENTRY.items():
        drag = check_drag_page(read(url.removeprefix(BASE)), index, language)
    if expected_version is not None and drag['version'] != expected_version:
        raise ValueError('Built installation page/catalog version differs from the application manifest')
    return {'rendered_pages': len(ROUTES), 'installation_languages': 2,
            **drag, **check_legacy(read('extensions/preview/'))}


def check_public(expected_version):
    def get(url):
        request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache'})
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status != 200:
                raise ValueError('Public entry did not return HTTP 200')
            return response.read().decode('utf-8')
    for route, language in ROUTES.items():
        check_page(get(BASE + route), BASE + route, language)
    index = json.loads(get(INDEX))
    for language, url in ENTRY.items():
        drag = check_drag_page(get(url), index, language)
    if drag['version'] != expected_version:
        raise ValueError('Public installation page still points to a different application version')
    return {'public_pages': len(ROUTES), 'installation_languages': 2,
            **drag, **check_legacy(get(LEGACY)),
            'physical_browser_to_blender_drag': 'not certified by HTML/index checks'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--site-build', type=Path)
    parser.add_argument('--public', action='store_true')
    parser.add_argument('--expected-version')
    args = parser.parse_args()
    report = check_sources(args.root)
    if args.site_build:
        report.update(check_build(args.site_build, args.expected_version))
    if args.public:
        if not args.expected_version:
            parser.error('--public requires --expected-version')
        report.update(check_public(args.expected_version))
    print(json.dumps({'passed': True, **report}))


if __name__ == '__main__':
    main()
