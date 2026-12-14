# SPDX-License-Identifier: GPL-3.0-or-later
"""Detect the actual 0.5.0 user-entry omissions, not just HTTP success."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import check_installation_entry as entry


def page(language='en'):
    return '<html><a href="'+entry.ENTRY[language]+'">Install</a></html>'


def catalog(version='0.6.0',language='en'):
    index={'data':[]};links=[]
    for package,ver,tag in (('ac9_cloth_sim',version,'v'+version),('ac9_cloth_sim_runtime','1.0.0','runtime-1.0.0')):
        archive='https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/'+tag+'/'+package+'-'+ver+'.zip'
        index['data'].append({'id':package,'version':ver,'archive_url':archive,'blender_version_min':'5.2.0','python_versions':['3']})
        if package=='ac9_cloth_sim':
            links.append('<a draggable="true" href="'+archive+'?'+urlencode({'repository':entry.INDEX,'platforms':'windows-x64','blender_version_min':'5.2.0','python_versions':'3'})+'">'+({'ja':('本体をBlenderへドラッグ','物理エンジンを Blender へドラッグ'),'en':('Drag the main add-on into Blender','Drag the physics engine into Blender')}[language][0 if package=='ac9_cloth_sim' else 1])+'</a>')
    links.append('<a href="'+entry.BASE+('ja/' if language=='ja' else '')+'install#runtime-install">Newton and Warp</a>')
    links.append('<a href="https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v'+version+'/ac9_cloth_sim-'+version+'-full.zip">ZIP</a>')
    return '<h1>AC9 Cloth Sim '+version+'</h1>'+''.join(links),index


def single_catalog(version='0.6.0', language='en'):
    archive = entry.release_url(version)
    platforms = sorted(entry.PLATFORMS)
    index = {'version': 'v1', 'data': [{
        'id': entry.EXTENSION_ID, 'version': version, 'archive_url': archive,
        'blender_version_min': '5.2.0', 'platforms': platforms}]}
    query = urlencode({'repository': entry.INDEX, 'blender_version_min': '5.2.0',
                       'platforms': ','.join(platforms)})
    label = {'ja': '本体をBlenderへドラッグ', 'en': 'Drag the main add-on into Blender'}[language]
    html = (f'<h1>AC9 Cloth Sim {version}</h1><a draggable="true" href="{archive}?{query}">{label}</a>'
            f'<a href="{archive}">ZIP</a><a href="{entry.NEDO_RELEASE}">NeDO 1.6.2</a>')
    return html, index


def legacy():
    return ''.join('<a href="'+url+'">Install</a>' for url in entry.ENTRY.values())


class Entry(unittest.TestCase):
    def test_language_and_old_route_must_not_fall_back_to_english(self):
        with self.assertRaises(ValueError):entry.check_page(page('en'),'ja', 'ja')
        with self.assertRaises(ValueError):entry.check_legacy(page('ja'))
        entry.check_legacy(legacy())
        entry.check_page('<a href="/ac9_cloth_sim/ja/installation">導入</a>', 'ja', 'ja')


    def sources(self,root):
        for name, language in entry.SOURCES.items():
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('[Install]('+entry.ENTRY[language]+')\n',encoding='utf-8')

    def test_all_six_source_entries_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sources(root)
            self.assertEqual(entry.check_sources(root)['source_pages'],6)
            for name in entry.SOURCES:
                self.sources(root);(root/name).write_text('No entry',encoding='utf-8')
                with self.subTest(name=name),self.assertRaises(ValueError):entry.check_sources(root)

    def test_preparation_text_rejected_in_each_language(self):
        for stale in ('公開準備中','正式公開前','まだ利用できません','まだ配布していません',
                      'not available yet','not published yet','in preparation',
                      'candidate is not published','The public release remains 0.4.0'):
            with self.subTest(stale=stale),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.sources(root)
                with (root/'docs/en/index.md').open('a',encoding='utf-8') as stream:stream.write(stale)
                with self.assertRaises(ValueError):entry.check_sources(root)
                with self.assertRaises(ValueError):entry.check_page(page()+stale,'public page')

    def test_hidden_markdown_link_cannot_substitute_for_entry(self):
        link='[Install]('+entry.ENTRY['ja']+')'
        for hidden in ('<!--'+link+'-->','```text\n'+link+'\n```','<details>'+link+'</details>'):
            with self.subTest(hidden=hidden),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.sources(root);(root/'README.ja.md').write_text(hidden,encoding='utf-8')
                with self.assertRaises(ValueError):entry.check_sources(root)

    def test_script_link_is_not_a_rendered_entry(self):
        with self.assertRaises(ValueError):entry.check_page('<script>'+page()+'</script>','page')
        entry.check_page(page()+'<script>not published yet</script>','page')

    def test_real_drag_links_and_full_alternative(self):
        html,index=catalog()
        self.assertEqual(entry.check_drag_page(html,index),{'drag_links':1,'version':'0.6.0'})

    def test_one_cross_platform_drag_link_and_separate_nedo_release(self):
        for language in ('en', 'ja'):
            html, index = single_catalog(language=language)
            self.assertEqual(entry.check_drag_page(html, index, language), {'drag_links': 1, 'version': '0.6.0'})
            for broken in (html.replace('macos-arm64', 'windows-arm64'),
                           html.replace(entry.NEDO_RELEASE, 'https://example.invalid/'),
                           html.replace('?repository=', '?wrong='), html + html):
                with self.subTest(language=language, broken=broken), self.assertRaises(ValueError):
                    entry.check_drag_page(broken, index, language)

    def test_runtime_remains_required_in_catalog_without_a_drag_button(self):
        import copy
        html,index=catalog()
        missing=copy.deepcopy(index);missing['data'].pop()
        wrong=copy.deepcopy(index);wrong['data'][1]['archive_url']='https://example.invalid/runtime.zip'
        duplicate=copy.deepcopy(index);duplicate['data'][1]=duplicate['data'][0]
        for broken in (missing,wrong,duplicate):
            with self.assertRaises(ValueError):entry.check_drag_page(html,broken)

    def test_visible_heading_cannot_remain_at_previous_version(self):
        html,index=catalog()
        with self.assertRaisesRegex(ValueError,'displayed version'):
            entry.check_drag_page(html.replace('<h1>AC9 Cloth Sim 0.6.0</h1>','<h1>AC9 Cloth Sim 0.5.0</h1>'),index)

    def test_wrong_repository_platform_duplicate_and_missing_full_fail(self):
        html,index=catalog()
        for broken in (html.replace('repository=','wrong='),html.replace('windows-x64','linux-x64'),
                       html+html,html[:html.rfind('<a href=')],html.replace('draggable="true"',''),html.replace('blender_version_min=5.2.0','blender_version_min=5.1.0'),html.replace('python_versions=3','python_versions=4')):
            with self.subTest(broken=broken),self.assertRaises(ValueError):entry.check_drag_page(broken,index)

    def test_english_installation_body_cannot_substitute_for_japanese(self):
        html,index=catalog(language='en')
        with self.assertRaisesRegex(ValueError,'wrong language'):entry.check_drag_page(html,index,'ja')
        html,index=catalog(language='ja');entry.check_drag_page(html,index,'ja')

    def test_built_site_requires_every_user_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for route, language in entry.ROUTES.items():
                path=root/route/'index.html';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(page(language),encoding='utf-8')
            folder=root/'extensions/preview';folder.mkdir(parents=True)
            html,index=catalog();(folder/'index.html').write_text(legacy(),encoding='utf-8');(folder/'index.json').write_text(json.dumps(index),encoding='utf-8')
            for language,url in entry.ENTRY.items():
                html,_=catalog(language=language)
                target=root/url.removeprefix(entry.BASE)/'index.html';target.parent.mkdir(parents=True,exist_ok=True);target.write_text(html,encoding='utf-8')
            self.assertEqual(entry.check_build(root)['rendered_pages'],4)
            with self.assertRaisesRegex(ValueError,'manifest'):entry.check_build(root,expected_version='0.7.0')
            (root/'ja/install/index.html').write_text(page()+'公開準備中',encoding='utf-8')
            with self.assertRaises(ValueError):entry.check_build(root)

    def test_http_200_does_not_mask_stale_page_or_previous_catalog_version(self):
        class Response:
            status=200
            def __init__(self,text):self.text=text
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return self.text.encode('utf-8')
        html,index=catalog()
        def get(request,**kwargs):
            url=request.full_url
            return Response(json.dumps(index) if url==entry.INDEX else catalog(language=next(lang for lang,target in entry.ENTRY.items() if target==url))[0] if url in entry.ENTRY.values() else legacy() if url==entry.LEGACY else page(entry.ROUTES[url.removeprefix(entry.BASE)]))
        with patch.object(entry.urllib.request,'urlopen',side_effect=get):
            self.assertEqual(entry.check_public('0.6.0')['version'],'0.6.0')
            with self.assertRaisesRegex(ValueError,'different application version'):entry.check_public('0.7.0')
        with patch.object(entry.urllib.request,'urlopen',return_value=Response(page()+'公開準備中')):
            with self.assertRaises(ValueError):entry.check_public('0.6.0')


import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path

GENERATOR=Path(__file__).resolve().parents[2]/'website/plugins/installation-pages.cjs'
NODE=os.environ.get('AC9_NODE') or shutil.which('node')


class InstallationGeneration(unittest.TestCase):
    def run_generator(self, index):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for lang in ('ja','en'):(root/'docs'/lang).mkdir(parents=True)
            catalog=root/'website/static/extensions/preview';catalog.mkdir(parents=True)
            if index is not None:(catalog/'index.json').write_text(json.dumps(index),encoding='utf-8')
            command="require(process.argv[1]).generateInstallationPages(process.argv[2])"
            run=subprocess.run([NODE,'-e',command,str(GENERATOR),str(root)],capture_output=True,text=True)
            return run,[(root/'docs'/lang/'installation.md').read_text(encoding='utf-8') for lang in ('ja','en')] if run.returncode==0 else []

    def index(self,version='0.6.0'):
        return {'version':'v1','data':[{'id':name,'version':ver,'platforms':['windows-x64'],
                'archive_url':f'https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/{tag}/{name}-{ver}.zip'}
                for name,ver,tag in [('ac9_cloth_sim',version,'v'+version),('ac9_cloth_sim_runtime','1.0.0','runtime-1.0.0')]]}

    def test_index_versions_are_baked_into_both_markdown_pages(self):
        for version in ('0.6.0','0.7.1'):
            run,pages=self.run_generator(self.index(version));self.assertEqual(run.returncode,0,run.stderr)
            for language,page in zip(('ja','en'),pages):
                self.assertIn('# AC9 Cloth Sim '+version,page)
                self.assertIn('sidebar_position: 2.2',page)
                self.assertIn('sidebar_label: '+('インストール用リンク' if language=='ja' else 'Installation links'),page)
                self.assertNotIn('\n1. ',page)
                self.assertIn('install.md#extensions-install',page)
                self.assertIn('install.md#runtime-install',page)
                self.assertEqual(page.count('draggable="true"'),1)
                self.assertIn('platforms=windows-x64',page)
                self.assertIn('repository=https%3A%2F%2Fopenfashion-labs.github.io%2Fac9_cloth_sim%2Fextensions%2Fpreview%2Findex.json',page)
                self.assertIn(f'ac9_cloth_sim-{version}-full.zip',page)
                self.assertNotIn('<script',page)
                self.assertNotIn('Drag the physics engine into Blender',page)
                self.assertNotIn('物理エンジンを Blender へドラッグ',page)
                self.assertIn('Newton',page)
                self.assertIn('Warp',page)

    def test_single_zip_pages_use_all_three_platforms_and_link_to_nedo(self):
        for version in ('0.6.0', '0.7.1'):
            _, index = single_catalog(version)
            run, pages = self.run_generator(index)
            self.assertEqual(run.returncode, 0, run.stderr)
            for page in pages:
                self.assertIn('# AC9 Cloth Sim ' + version, page)
                self.assertEqual(page.count('draggable="true"'), 1)
                self.assertIn('platforms=linux-x64%2Cmacos-arm64%2Cwindows-x64', page)
                self.assertIn(entry.release_url(version), page)
                self.assertIn(entry.NEDO_RELEASE, page)
                self.assertNotIn('Newton', page)

    def test_missing_invalid_or_untrusted_catalog_refuses_build(self):
        values=[None,{},self.index()]
        values[-1]['data'][0]['archive_url']='https://evil.invalid/main.zip'
        wrong=self.index();wrong['data'][0]['platforms']=['linux-x64'];values.append(wrong)
        for value in values:
            run,pages=self.run_generator(value);self.assertNotEqual(run.returncode,0);self.assertEqual(pages,[])



if __name__=='__main__':unittest.main()
