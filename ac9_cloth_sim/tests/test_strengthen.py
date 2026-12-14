# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ac9_cloth_sim.core import spec as S


class Strengthen(unittest.TestCase):
    def test_persistent_controls_and_live_scope(self):
        spec = S.new_spec('test')
        spec['pieces'] = [{'name': 'A', 'strengthen': True, 'strengthen_factor': 7},
                          {'name': 'B', 'strengthen': False, 'strengthen_factor': 9}]
        saved = S.loads(S.dumps(spec))
        self.assertEqual(S.strengthen_pieces(saved, ['A', 'B']), {'A': 7})
        self.assertEqual(S.strengthen_pieces(saved, ['B']), {})
        self.assertEqual(saved['pieces'][1]['strengthen_factor'], 9)
        self.assertEqual(S.piece_strengthen_factor({}), 5)
        saved['pieces'][0]['strengthen_factor'] = 1
        self.assertEqual(S.strengthen_pieces(saved, ['A']), {'A': 1})

if __name__ == '__main__':
    unittest.main()
