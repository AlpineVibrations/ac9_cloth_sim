"""The repository keeps the add-on in its ac9_cloth_sim/ folder and the CLT board in tasks/
(user 2026-11-30: the GitHub front page showed a list of 115 files before the README). A branch made before the move
can still add a file at the top when it is merged; that file would be left out of the add-on and its ZIP, so it fails
here. The add-on's LICENSE is a copy of the top one (the ZIP needs it; GitHub reads the top one).

Blender is not needed. In an installed copy (no repository around it) there is nothing to check."""
import unittest
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
REPO = ADDON.parent
TOP = {'.git', '.gitattributes', '.github', '.gitignore', '.gitleaks.toml', 'CHANGELOG.md', 'CLAUDE.md', 'LICENSE',
       'README.md', 'README.en.md', 'RELEASE_STATUS.md', 'docs', 'website', 'ac9_cloth_sim'}
CLT_BOARD = {'tasks/backlog.md', 'tasks/todo.md', 'tasks/doing.md', 'tasks/done.md'}


@unittest.skipUnless((REPO / '.git').exists() and ADDON.name == 'ac9_cloth_sim', 'not in the add-on repository')
class RepoLayout(unittest.TestCase):
    def test_top_holds_no_add_on_files(self):
        import subprocess
        tracked = subprocess.run(['git', '-C', str(REPO), 'ls-files'], capture_output=True, text=True,
                                 encoding='utf-8', check=True).stdout.split('\n')
        tops = {name.split('/')[0] for name in tracked if name and name not in CLT_BOARD}
        self.assertEqual(sorted(tops - TOP), [], 'move these into ac9_cloth_sim/ (the add-on folder)')

    def test_license_copy_is_the_top_one(self):
        self.assertEqual((ADDON / 'LICENSE').read_bytes(), (REPO / 'LICENSE').read_bytes(),
                         'copy LICENSE into ac9_cloth_sim/ again')


if __name__ == '__main__':
    unittest.main()
