# SPDX-License-Identifier: GPL-3.0-or-later
"""When each fold setting takes effect: on the adjusted (placed) shape, when a simulation starts, while Live runs.

The editor uses this table to show which fold fields can change during a NeDO run.

live:
  'folded' -- while Live runs, only on a meshed internal crease in the run
  'no'     -- read when a run starts; grayed while Live runs
placed:
  True / False -- whether the adjusted shape follows the field; 'turns' -- only when Turns names a side (A / B)
"""

FIELDS = (
    # internal lines (Tool tab > AC9 Internal Line)
    {'key': 'line_angle', 'kind': 'line', 'name': "Fold Angle", 'prop': 'ac9_iline_fold_angle',
     'placed': 'turns', 'start': True, 'live': 'folded'},
    {'key': 'line_direction', 'kind': 'line', 'name': "Direction", 'prop': 'ac9_iline_fold_dir',
     'placed': 'turns', 'start': True, 'live': 'folded'},
    {'key': 'line_taper', 'kind': 'line', 'name': "Taper", 'prop': 'ac9_iline_end_taper',
     'placed': False, 'start': True, 'live': 'no'},
    {'key': 'line_turns', 'kind': 'line', 'name': "Turns", 'prop': 'ac9_iline_fold_side',
     'placed': True, 'start': False, 'live': 'no'},
    {'key': 'line_layers', 'kind': 'line', 'name': "Layers", 'prop': 'ac9_iline_fold_layers',
     'placed': False, 'start': True, 'live': 'no'},
    # seams (AC9 Seam)
    {'key': 'seam_angle', 'kind': 'seam', 'name': "Seam Fold", 'prop': 'ac9_seam_fold_angle',
     'placed': True, 'start': True, 'live': 'no'},
    {'key': 'seam_direction', 'kind': 'seam', 'name': "Direction", 'prop': 'ac9_seam_fold_dir',
     'placed': True, 'start': True, 'live': 'no'},
    {'key': 'seam_turns', 'kind': 'seam', 'name': "Turns", 'prop': 'ac9_seam_fold_turn',
     'placed': True, 'start': True, 'live': 'no'},
)

BY_KEY = {f['key']: f for f in FIELDS}
BY_PROP = {f['prop']: f for f in FIELDS}


def live_field(prop):
    """Whether the field `prop` (a Scene property name) can change a running Live at all."""
    return BY_PROP[prop]['live'] != 'no'


def live_now(prop, running, folded_at_start):
    """While drawing: does this field act now? (False when no run is going: nothing is 'live' then.)"""
    return bool(running) and live_field(prop) and bool(folded_at_start)


def enabled(prop, running, folded_at_start):
    """While drawing: the field is editable unless a Live runs that cannot take it."""
    return not running or live_now(prop, running, folded_at_start)

