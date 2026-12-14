# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise real Scene/RNA bindings and UI control availability in Blender."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
import bpy
from ac9_cloth_sim import display_settings as UI, silhouette, toolbar as TB
from ac9_cloth_sim.core import overlay_policy as P


class Layout:
    def __init__(self, log, parent=None):
        self.log,self.parent=log,parent
        self.enabled=self.active=True
    def available(self):
        return self.enabled and self.active and (self.parent is None or self.parent.available())
    def sub(self, *a, **k): return Layout(self.log,self)
    row=column=split=sub
    def separator(self, *a, **k): pass
    def label(self, text='', **k): self.log.append(('label',text,self.available()))
    def prop(self, owner, key, **kwargs):
        self.log.append(('prop',key,self.available(),owner.as_pointer(),kwargs.get('text')))
    def operator(self, key, **kwargs): self.log.append(('operator',key,self.available()))


class OverlayDisplay(unittest.TestCase):
    def setUp(self):
        self.p=bpy.context.scene.ac9_cloth_sim
        self.m=bpy.context.scene.ac9_cloth_sim_measure
        self.saved={k:getattr(self.p,k) for k in ('show_overlays','show_overlays_pattern','show_piece_colors','show_overlay','show_thickness')}
        self.saved_m=(self.m.show_body,self.m.show)
    def tearDown(self):
        for k,v in self.saved.items():setattr(self.p,k,v)
        self.m.show_body,self.m.show=self.saved_m
    def draw(self, pattern=True, view=None):
        log=[]
        with patch.object(silhouette,'pattern_view',return_value=pattern),patch.object(TB,'_work_view',return_value=view):
            UI.draw(Layout(log),bpy.context)
        return log
    def props(self, log):
        return [r[1] for r in log if r[0]=='prop']
    def test_both_entrances_have_identical_controls(self):
        a=self.draw(True);b=self.draw(False)
        self.assertEqual(self.props(a),self.props(b))
        self.assertEqual(len(self.props(a)),17)   # two eyes + 15 rows; the thickness is the 3D header's (view_show)
        self.assertTrue(any(r[:2]==('label',P.PATTERN_ACTION) for r in b))
    def test_each_view_has_its_eye_and_its_rows(self):
        every=set(self.props(self.draw()))
        for view,other in (('PATTERN','WORLD'),('WORLD','PATTERN')):
            got=self.props(self.draw(view=view))
            self.assertIn(P.master_key(view),got)
            self.assertNotIn(P.master_key(other),got)
            rows={e['key'] for e in P.visible_in(view) if e['kind']=='PROP'}
            self.assertEqual(set(got)-{P.master_key(view)},rows&every)
        self.assertLess(len(self.props(self.draw(view='PATTERN'))),len(every))
    def test_master_off_disables_decoration_settings_but_not_thickness(self):
        self.p.show_overlays=False;self.p.show_overlays_pattern=False;self.p.show_thickness=True
        states={r[1]:r[2] for r in self.draw() if r[0]=='prop'}
        self.assertTrue(states['show_overlays'])
        self.assertNotIn('show_thickness',states)          # not Overlays: the 3D header's Show in 3D (view_show)
        eyes={'show_overlays','show_overlays_pattern'}
        self.assertFalse(any(v for k,v in states.items() if k not in eyes))
    def test_one_eye_off_disables_only_its_rows(self):
        self.p.show_overlays=False;self.p.show_overlays_pattern=True
        for view,want in (('WORLD',False),('PATTERN',True)):
            states={r[1]:r[2] for r in self.draw(view=view) if r[0]=='prop'}
            rows=[k for k in states if k not in ('show_overlays','show_overlays_pattern')]
            self.assertTrue(rows)
            self.assertTrue(all(states[k] is want for k in rows),view)
        # outside the Work Screen: a row for both stays on while one eye is on; a 3D-only row is off
        states={r[1]:r[2] for r in self.draw() if r[0]=='prop'}
        for e in P.visible_in(None):
            if e['kind']!='PROP' or e['key'] not in states:continue
            if e['domain']=='WORLD':self.assertFalse(states[e['key']],e['key'])
            if e['domain'] in ('PATTERN','BOTH'):self.assertTrue(states[e['key']],e['key'])
    def test_dependent_controls_follow_their_own_parent(self):
        self.p.show_overlays=self.p.show_overlays_pattern=True;self.p.show_piece_colors=False;self.p.show_overlay=False;self.p.show_thickness=False
        states={r[1]:r[2] for r in self.draw() if r[0]=='prop'}
        for k in ('show_fabric_colors',):
            self.assertFalse(states[k],k)
        self.assertTrue(states['show_pattern_seams_always'])
        self.assertTrue(states['show_notches'])
    def test_old_file_pattern_eye_follows_its_one_eye(self):
        from ac9_cloth_sim import properties as PR
        self.p.property_unset('show_overlays_pattern');self.p.show_overlays=False
        PR._migrate_overlay_visibility(None)
        self.assertFalse(self.p.show_overlays_pattern)
        self.p.show_overlays=True                 # set now: a later load keeps it
        PR._migrate_overlay_visibility(None)
        self.assertFalse(self.p.show_overlays_pattern)
    def test_measurement_entrances_share_real_rna(self):
        log=[];UI.draw_measure_visibility(Layout(log),bpy.context)
        side={r[1]:(r[3],r[4]) for r in log if r[0]=='prop'}
        menu={r[1]:(r[3],r[4]) for r in self.draw() if r[0]=='prop' and r[1] in ('show_body','show')}
        self.assertEqual(side,menu)
        for b in (False,True):
            for t in (False,True):
                self.m.show_body=b;self.m.show=t
                self.assertEqual((self.m.show_body,self.m.show),(b,t))
    def test_every_property_has_its_canonical_name(self):
        for e in P.ENTRIES:
            if e['kind']!='PROP':continue          # VIEW: no property, read from the view (view_show)
            owner=self.m if e['owner']=='measure' else self.p
            self.assertEqual(owner.bl_rna.properties[e['key']].name,e['label'])
    def test_collision_silhouette_uses_the_actual_sidebar_collision_term(self):
        from ac9_cloth_sim.i18n_ja import JA
        name=self.p.bl_rna.properties['list_tab'].enum_items['OBSTACLES'].name
        self.assertEqual(JA[P.label('show_silhouette_collisions')],JA[name]+'の'+JA['Silhouette'])


if __name__=='__main__':unittest.main()
