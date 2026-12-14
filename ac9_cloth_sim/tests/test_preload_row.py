# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the run panel progress after the solver preload row was retired.

Run: blender -b --factory-startup --python tests/test_preload_row.py -- <repo root> <out.json>
"""
import json
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

ARGS = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, ARGS[0])

import bpy
import ac9_cloth_sim
from ac9_cloth_sim import dress, ui


class Layout:
    def __init__(self):
        self.rows = []

    def progress(self, *, factor, **_):
        self.rows.append(factor)

    def panel(self, *_, **_kwargs):
        return self, None

    def __getattr__(self, _):
        return lambda *args, **kwargs: self


ac9_cloth_sim.register()
report = {'ok': False, 'rows': {}}
try:
    for state, mode, progress in (('idle', None, None), ('start', 'START', 0.0), ('drape', 'START', 0.4)):
        layout = Layout()
        with patch.object(dress.AC9_OT_SimDress, 'running', return_value=mode), \
             patch.object(dress.AC9_OT_SimDress, 'progress', return_value=progress), \
             patch.object(dress, 'solver_preload_status', side_effect=AssertionError('legacy preload queried')):
            ui.draw_run(layout, bpy.context, status=False)
        report['rows'][state] = layout.rows
        assert layout.rows == ([] if progress is None else [progress]), (state, layout.rows)
    report['ok'] = True
except Exception:
    report['error'] = traceback.format_exc()
finally:
    ac9_cloth_sim.unregister()
    Path(ARGS[1]).write_text(json.dumps(report, indent=2), encoding='utf-8')
assert report['ok'], report
