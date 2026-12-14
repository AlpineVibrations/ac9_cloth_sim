""""Experimental" has one Japanese name: 試験中. A second word for the same thing (研究用, once used for a "Research"
fold inside the Experimental settings) made the screen show both side by side."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JA_WORD = '試験中'
OTHER_WORDS = ('研究用', '実験的', '実験中')


def _tables():
    tree = ast.parse((ROOT / 'i18n_ja.py').read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            for k, v in zip(node.value.keys, node.value.values):
                if k is None:
                    continue
                key, val = ast.literal_eval(k), ast.literal_eval(v)
                if isinstance(key, tuple):
                    key = key[-1]
                yield key, val


class ExperimentalHasOneName(unittest.TestCase):
    def test_dictionary(self):
        wrong = []
        for en, ja in _tables():
            if not isinstance(ja, str):
                continue
            if re.search(r'\bExperimental\b|\ba test\s+feature\b', en) and JA_WORD not in ja:
                wrong.append((en, ja))
            if any(w in ja for w in OTHER_WORDS):
                wrong.append((en, ja))
            if re.search(r'\bResearch\b', en):
                wrong.append((en, 'say "Experimental", not "Research"'))
        self.assertEqual(wrong, [], f'"Experimental" is {JA_WORD} everywhere')

    def test_source_and_docs(self):
        hits = []
        files = [ROOT.parent / 'README.ja.md', *(ROOT.parent / 'docs' / 'ja').rglob('*.md'), *(ROOT / 'LLM').rglob('*.md')]
        for p in files:
            text = p.read_text(encoding='utf-8')
            hits += [f'{p.relative_to(ROOT)}: {w}' for w in OTHER_WORDS if w in text]
        for p in ROOT.rglob('*.py'):
            if 'tests' in p.parts or '__pycache__' in p.parts:
                continue
            for m in re.finditer(r'["\'][^"\'\n]*\bResearch\b[^"\'\n]*["\']', p.read_text(encoding='utf-8')):
                hits.append(f'{p.relative_to(ROOT)}: {m.group(0)[:80]}')
        self.assertEqual(hits, [], f'"Experimental" is {JA_WORD} / "Experimental" everywhere')


if __name__ == '__main__':
    unittest.main()
