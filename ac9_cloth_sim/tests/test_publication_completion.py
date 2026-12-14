# SPDX-License-Identifier: GPL-3.0-or-later
"""Release completion and version-reset regressions; no remote writes."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import publish_distribution as p
import check_version_approval_reset as reset

REPO = 'openfashion-labs/ac9_cloth_sim'
BODY = 'Alpha release.\n\n### Changed\n\n- New installation flow.\n'


class Completion(unittest.TestCase):
    def notes(self, root, text=None):
        (root / 'CHANGELOG.md').write_text(text or '## [Unreleased]\n\n## [0.6.0] - 2026-11-30\n\n' + BODY
                                         + '\n## [0.5.0] - 2026-11-30\n\nOld changes.\n', encoding='utf-8')

    def test_extracts_only_exact_changelog_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.notes(Path(tmp))
            self.assertEqual(p.main_release_notes(tmp, '0.6.0'), BODY)

    def test_rejects_missing_duplicate_undated_empty_and_non_alpha_notes(self):
        for text in ('## [0.5.0] - 2026-11-30\n' + BODY,
                     ('## [0.6.0] - 2026-11-30\n' + BODY) * 2,
                     '## [0.6.0] - Unreleased\n' + BODY,
                     '## [0.6.0] - 2026-11-30\nAlpha release.\n',
                     '## [0.6.0] - 2026-11-30\n- changes\n',
                     '## [0.6.0] - 2026-11-30\nAlpha in preparation\n- changes\n'):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                self.notes(Path(tmp), text)
                with self.assertRaises(ValueError): p.main_release_notes(tmp, '0.6.0')

    def test_main_draft_has_changelog_body_normal_title_and_no_latest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.notes(root)
            publisher=p.Publisher(root, REPO); publisher.release=Mock(return_value=None)
            publisher.wait_release=Mock(side_effect=RuntimeError('after create'))
            bodies=[]
            def capture(*args):bodies.append(Path(args[-1]).read_text(encoding='utf-8'))
            with patch.object(p, 'command', side_effect=capture) as command, self.assertRaisesRegex(RuntimeError, 'after create'):
                publisher.ensure_asset('v0.6.0', {}, 'a'*40)
            args=command.call_args.args
            self.assertIn('--prerelease=false',args); self.assertIn('--latest=false',args)
            self.assertIn('--notes-file',args);self.assertEqual(bodies,[BODY])
            self.assertEqual(args[args.index('--title')+1],'AC9 Cloth Sim 0.6.0')

    def test_unfinished_notes_stop_before_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            publisher=p.Publisher(tmp,REPO); publisher.ensure_asset=Mock()
            with patch.object(p, 'command') as command, self.assertRaises(FileNotFoundError):
                publisher.publish_assets({},'0.6.0','a'*40,Path(tmp),[])
            publisher.ensure_asset.assert_not_called(); command.assert_not_called()

    def publish(self, root, *, latest='v0.6.0', draft=True):
        self.notes(root)
        publisher=p.Publisher(root,REPO)
        publisher.ensure_asset=Mock(side_effect=lambda tag,entry,sha: {
            'tag':tag,'name':entry['path'],'url':'https://example.invalid/'+entry['path']})
        publisher.wait_release=Mock(return_value={'draft':draft,'prerelease':False,'published_at':'now'})
        publisher.api=Mock(return_value={'tag_name':latest,'draft':False,'prerelease':False,'published_at':'now',
                                         'name':'AC9 Cloth Sim 0.6.0','body':BODY})
        build={'version':'0.6.0','packages':{p.PACKAGE:{'path':'ac9_cloth_sim-0.6.0.zip'}}}
        return publisher,build

    def test_single_zip_published_as_normal_latest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);publisher,build=self.publish(root)
            bodies=[]
            def capture(*args):
                if '--notes-file' in args:bodies.append(Path(args[-1]).read_text(encoding='utf-8'))
            with patch.object(p,'command',side_effect=capture) as command, patch.object(p.urllib.request,'urlopen',side_effect=lambda *a,**k: io.BytesIO(b'zip')), \
                    patch.object(p,'verify_release_assets',return_value={'verified':True}):
                publisher.publish_assets(build,'0.6.0','a'*40,root,[])
            edit, = (call.args for call in command.call_args_list)
            self.assertEqual(edit[3],'v0.6.0')
            self.assertIn('--latest=true',edit); self.assertIn('--prerelease=false',edit)
            self.assertIn('--notes-file',edit);self.assertEqual(bodies,[BODY])
            publisher.api.assert_called_once_with('releases/latest')

    def test_wrong_latest_fails_before_public_download_and_catalog(self):
        for wrong in ('v0.4.0','runtime-1.0.0'):
            with self.subTest(wrong=wrong),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);publisher,build=self.publish(root,latest=wrong)
                with patch.object(p,'command'),patch.object(p.urllib.request,'urlopen') as get, \
                        self.assertRaisesRegex(ValueError,'Latest release'):
                    publisher.publish_assets(build,'0.6.0','a'*40,root,[])
                get.assert_not_called()

    def test_latest_also_requires_published_and_not_prerelease(self):
        publisher=p.Publisher('.',REPO)
        good={'tag_name':'v0.6.0','draft':False,'prerelease':False,'published_at':'now'}
        for field,value in (('draft',True),('prerelease',True),('published_at',None),('draft',None)):
            publisher.api=Mock(return_value={**good,field:value})
            with self.subTest(field=field),self.assertRaises(ValueError):publisher.verify_latest('0.6.0')

    def test_replay_does_not_edit_already_published_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);publisher,build=self.publish(root,draft=False)
            with patch.object(p,'command') as command,patch.object(p.urllib.request,'urlopen',side_effect=lambda *a,**k: io.BytesIO(b'zip')),patch.object(p,'verify_release_assets'):
                publisher.publish_assets(build,'0.6.0','a'*40,root,[])
            command.assert_not_called()

    def test_replay_rejects_wrong_title_or_body_before_catalog_or_download(self):
        for key,value in (('name','Wrong title'),('body',''),('body','Alpha.\n- Wrong changes.')):
            with self.subTest(key=key,value=value),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);publisher,build=self.publish(root,draft=False)
                publisher.api.return_value[key]=value
                with patch.object(p,'command') as command,patch.object(p.urllib.request,'urlopen') as get, \
                        self.assertRaisesRegex(ValueError,'title/body'):
                    publisher.publish_assets(build,'0.6.0','a'*40,root,[])
                command.assert_not_called();get.assert_not_called()

    def test_command_includes_exit_code_and_stderr_but_redacts_tokens(self):
        result=subprocess.CompletedProcess([],403,stdout='',stderr='HTTP 403: denied secret-token-123')
        with patch.object(p.subprocess,'run',return_value=result),patch.dict(os.environ,{'GH_TOKEN':'secret-token-123'}):
            with self.assertRaises(RuntimeError) as error:p.command('gh','api','private-argument')
        self.assertIn('exit 403',str(error.exception));self.assertIn('HTTP 403',str(error.exception))
        self.assertNotIn('secret-token-123',str(error.exception));self.assertNotIn('private-argument',str(error.exception))

    def test_failed_preflight_keeps_json_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)/'work'
            with patch.object(sys,'argv',['publish','--preflight','--run-id','1','--source-sha','a'*40,'--work',str(work)]), \
                    patch.dict(os.environ,{'GITHUB_REPOSITORY':REPO}), \
                    patch.object(p.Publisher,'execute',side_effect=RuntimeError('HTTP 403: denied')), \
                    self.assertRaises(RuntimeError):p.main()
            report=json.loads((work/'failure.json').read_text(encoding='utf-8'))
            self.assertFalse(report['passed']);self.assertEqual(report['error'],'HTTP 403: denied')


class VersionReset(unittest.TestCase):
    def scope(self, approved=False, ready=False, version='0.6.0'):
        return {'version':version,'publication':{'asset_publication_approved':approved,'ready':ready}}

    def test_new_version_requires_both_flags_false(self):
        self.assertTrue(reset.validate_transition('0.5.0','0.6.0',self.scope()))
        for approved,ready in ((True,False),(False,True),(True,True),(None,False),(0,False)):
            with self.subTest(approved=approved,ready=ready),self.assertRaises(ValueError):
                reset.validate_transition('0.5.0','0.6.0',self.scope(approved,ready))

    def test_scope_version_must_match(self):
        with self.assertRaises(ValueError):reset.validate_transition('0.5.0','0.6.0',self.scope(version='0.5.0'))

    def test_later_same_version_approval_is_allowed(self):
        self.assertFalse(reset.validate_transition('0.6.0','0.6.0',self.scope(True,True)))

    @patch.dict(os.environ, {'GIT_CONFIG_COUNT': '0'})
    def test_history_catches_bad_bump_even_if_later_commit_resets(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            root=Path(tmp)
            def git(*args):
                result=subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,encoding='utf-8')
                if result.returncode:raise RuntimeError(result.stderr)
                return result.stdout.strip()
            git('init');git('config','user.email','test@example.invalid');git('config','user.name','Test')
            (root/'ac9_cloth_sim').mkdir();(root/'.github').mkdir()
            def commit(version,approved):
                (root/'ac9_cloth_sim/blender_manifest.toml').write_text('version="'+version+'"',encoding='utf-8')
                (root/'.github/release_scope.json').write_text(json.dumps(self.scope(approved,False,version)),encoding='utf-8')
                git('add','ac9_cloth_sim/blender_manifest.toml','.github/release_scope.json');git('commit','-m','test')
                return git('rev-parse','HEAD')
            base=commit('0.5.0',True);bad=commit('0.6.0',True);head=commit('0.6.0',False)
            with self.assertRaisesRegex(ValueError,'Version-changing commit'):reset.check_history(root,base,head)
            self.assertEqual(reset.check_history(root,bad,head)['version_resets'],[])

    @patch.dict(os.environ, {'GIT_CONFIG_COUNT': '0'})
    def test_current_base_may_advance_without_being_head_ancestor(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            root=Path(tmp)
            def git(*args):
                result=subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,encoding='utf-8')
                if result.returncode:raise RuntimeError(result.stderr)
                return result.stdout.strip()
            git('init');git('config','user.email','test@example.invalid');git('config','user.name','Test')
            (root/'ac9_cloth_sim').mkdir();(root/'.github').mkdir()
            (root/'ac9_cloth_sim/blender_manifest.toml').write_text('version="0.5.0"',encoding='utf-8')
            (root/'.github/release_scope.json').write_text(json.dumps(self.scope(True,False,'0.5.0')),encoding='utf-8')
            git('add','.');git('commit','-m','initial');ancestor=git('rev-parse','HEAD')
            git('checkout','-b','base');(root/'base.txt').write_text('advanced',encoding='utf-8')
            git('add','base.txt');git('commit','-m','advance base');base=git('rev-parse','HEAD')
            git('checkout','-b','feature',ancestor);(root/'feature.txt').write_text('feature',encoding='utf-8')
            git('add','feature.txt');git('commit','-m','feature')
            self.assertEqual(reset.check_history(root,base)['version_resets'],[])
            (root/'ac9_cloth_sim/blender_manifest.toml').write_text('version="0.6.0"',encoding='utf-8')
            (root/'.github/release_scope.json').write_text(json.dumps(self.scope(True,False)),encoding='utf-8')
            git('add','.');git('commit','-m','bad bump')
            with self.assertRaisesRegex(ValueError,'Version-changing'):reset.check_history(root,base)
            git('checkout','-b','base-version',base)
            (root/'ac9_cloth_sim/blender_manifest.toml').write_text('version="0.6.0"',encoding='utf-8')
            (root/'.github/release_scope.json').write_text(json.dumps(self.scope(False,False)),encoding='utf-8')
            git('add','.');git('commit','-m','correct base bump')
            (root/'.github/release_scope.json').write_text(json.dumps(self.scope(True,False)),encoding='utf-8')
            git('add','.');git('commit','-m','later approval');advanced=git('rev-parse','HEAD')
            git('checkout','-b','lagging-feature',ancestor)
            (root/'other-feature.txt').write_text('other',encoding='utf-8')
            git('add','.');git('commit','-m','other feature');git('merge','--no-edit','base-version')
            self.assertEqual(reset.check_history(root,advanced)['version_resets'],[])


if __name__=='__main__':unittest.main()
