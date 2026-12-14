"""Healthy synthetic material surfaces; synchronization, fold and pending-state contracts."""
import copy
import unittest
from unittest.mock import patch
import numpy as np
import bpy
from ac9_cloth_sim import store as ST, pattern_view as PAT, placed_view as PV, dress as DR, draft_tool as DT, place_fold as PF, shape_sync as SS
from ac9_cloth_sim.core import spec as S, draft as D, extend as E, pattern_build as PB


class ShapeSync(unittest.TestCase):
    def setUp(self):
        self.reset()

    def reset(self, mode='plain', two=False):
        for ob in list(bpy.data.objects):bpy.data.objects.remove(ob,do_unlink=True)
        for text in list(bpy.data.texts):bpy.data.texts.remove(text)
        ST.invalidate();DT.drop_pending(bpy.context)
        p=bpy.context.scene.ac9_cloth_sim;p.follow_edits=False;p.mesh_size=10.;p.body=None
        self.sp=S.new_spec('SyncContract');self.ids={}
        for n,x in [('P',0)]+([('Q',150)] if two else []):
            D.add_polygon(self.sp,[[x,0],[x+100,0],[x+100,80],[x,80]],name=n)
            self.ids[n]=D.add_internal(self.sp,n,[[x+100,70],[x,70]],mirror=False)
            self.sp['placement'][n]=dict(guide='flat',anchor=[0,0],flat=dict(o=[0,0,100],R=np.eye(3).tolist()))
        ST.new_text(bpy.context,self.sp['name']);ST.write(bpy.context,self.sp,keep=True)
        PAT.rebuild(bpy.context,*ST.get(bpy.context))
        pat,_=PB.build(self.sp,10);tris,bad=DR.triangulate(pat);self.assertFalse(bad)
        X=[np.c_[pat[f'V{i}'],np.full(len(pat[f'V{i}']),100.)] for i in range(len(pat['names']))]
        for i,t in enumerate(tris):self.assertTrue((np.linalg.norm(np.cross(X[i][t[:,1]]-X[i][t[:,0]],X[i][t[:,2]]-X[i][t[:,0]]),axis=1)>1e-8).all())
        PV.build(bpy.context,self.sp,pat,tris,X,[])
        ob=PV.objects(self.sp)['P']
        if mode=='translated':ob.location.x+=.02;ob.location.y+=.01
        if mode=='vertex_edited':
            for vertex,v in zip(ob.data.vertices,pat['V0']):vertex.co.z+=(.01*v[0]+.02*v[1])*.001
        bpy.context.view_layer.update()
        self.mode=mode

    def change(self, kind='extension', both=False):
        old=ST.get(bpy.context)[0];out=copy.deepcopy(old);names=['P','Q'] if both else ['P']
        if kind=='extension':
            out,_,made=E.plan(out,{n:['E3'] for n in names},[0,10],twins=False)
            self.line=made['P'][0]
        else:
            for n in names:D.move_edge(out,n,'E3',[0,10],twins=False)
            self.line=self.ids['P']
        DT.commit(bpy.context,out,names,old_spec=old)
        self.sp=ST.get(bpy.context)[0]
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def material_shape(self):
        v,t,x=PV.hand_shape(PV.objects(ST.get(bpy.context)[0])['P'])
        self.assertTrue(np.isfinite(x).all())
        expected=np.c_[v,np.full(len(v),100.)]
        if self.mode=='translated':expected += [20,10,0]
        if self.mode=='vertex_edited':expected[:,2]+=.01*v[:,0]+.02*v[:,1]
        np.testing.assert_allclose(x,expected,atol=.0002)
        self.assertAlmostEqual(float(v[:,1].max()),90.,places=4)

    def test_update_and_direct_start_both_edit_types_and_source_shapes(self):
        for kind in ['edge','extension']:
            for mode in ['plain','translated','vertex_edited']:
                for trigger in ['update','start']:
                    with self.subTest(kind=kind,mode=mode,trigger=trigger):
                        self.reset(mode);self.change(kind)
                        if trigger=='update':DT.sync_3d(bpy.context)
                        else:DR.screen_ready(bpy.context,None)
                        self.material_shape();self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def test_unproven_legacy_edit_keeps_shape_and_explicit_reset_reopens_start(self):
        # Product decision 2026-12-01: do not guess an old triangulation after
        # editing its pattern/density. Keep the hand shape until explicit discard.
        for kind in ('edge','density'):
            for trigger in ('update','start'):
                with self.subTest(kind=kind,trigger=trigger):
                    self.reset('vertex_edited')
                    ob=PV.objects(self.sp)['P']
                    for key in ('ac9_material_topology','ac9_material_topology_schema'):ob.data.pop(key,None)
                    before=PV.hand_shape(ob)[2].copy()
                    if kind=='edge':self.change('edge')
                    else:bpy.context.scene.ac9_cloth_sim.mesh_size=7.
                    if trigger=='update':
                        with self.assertRaises(SS.SyncError):SS.refresh(bpy.context,ST.get(bpy.context)[0],['P'])
                    else:
                        with self.assertRaises(SS.SyncError):DR.screen_ready(bpy.context,None)
                    np.testing.assert_array_equal(PV.hand_shape(PV.objects(ST.get(bpy.context)[0])['P'])[2],before)
                    ob=PV.objects(ST.get(bpy.context)[0])['P']
                    for obj in bpy.context.selected_objects:obj.select_set(False)
                    ob.select_set(True);bpy.context.view_layer.objects.active=ob
                    self.assertEqual(bpy.ops.ac9_cloth_sim.reset_placed(),{'FINISHED'})
                    DR.screen_ready(bpy.context,None)
                    SS.require_source(PV.objects(ST.get(bpy.context)[0])['P'])

    def test_explicit_reset_changes_only_selected_piece_with_other_archives(self):
        from ac9_cloth_sim import selection as SEL
        for conflict_q in (False,True):
            with self.subTest(other_conflicts=conflict_q):
                self.reset('vertex_edited',two=True)
                obs=PV.objects(self.sp)
                for name in ('P','Q'):PV.keep(obs[name],self.sp)
                for name in (('P','Q') if conflict_q else ('P',)):
                    extra=obs[name].data.copy();extra.use_fake_user=True;extra.vertices[0].co.z+=.007
                q=obs['Q'];q_uid=q.session_uid;q_mesh=q.data.session_uid
                q_world=PV.hand_shape(q)[2].copy()
                before=[(me.session_uid,me[PV.KEEP_PROP]) for n,me in PV._archive_sources(self.sp,PV.KEEP_PROP) if n=='Q']
                SEL.project(bpy.context,['P'],active='P',view='world')
                self.assertEqual(bpy.ops.ac9_cloth_sim.reset_placed(),{'FINISHED'})
                after=[(me.session_uid,me[PV.KEEP_PROP]) for n,me in PV._archive_sources(self.sp,PV.KEEP_PROP) if n=='Q']
                self.assertEqual(before,after)
                self.assertEqual(q.session_uid,q_uid);self.assertEqual(q.data.session_uid,q_mesh)
                np.testing.assert_array_equal(PV.hand_shape(q)[2],q_world)
                self.assertFalse([n for n,_ in PV._archive_sources(self.sp,PV.KEEP_PROP) if n=='P'])

    def test_result_owner_without_individual_placed_object_can_start(self):
        from ac9_cloth_sim import control_basis as CB
        ob=PV.objects(self.sp)['P'];v,t,x=PV.hand_shape(ob)
        g=DR.garment_object(bpy.context,DR.garment_name(self.sp),v,t,np.zeros(len(t),int),x,['P'],editing_basis={'P':CB.RESULT})
        PV.remove(['P'],self.sp)
        self.assertTrue(DR.has_result(g));self.assertFalse(PV.objects(self.sp))
        self.assertEqual(DR.screen_ready(bpy.context,g),'')
        self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def test_off_all_is_not_a_failed_update(self):
        self.reset(two=True);old=ST.get(bpy.context)[0];new=copy.deepcopy(old)
        S.set_piece_state(D.piece(new,'Q'),'off_all');D.move_edge(new,'P','E3',[0,10],twins=False)
        DT.commit(bpy.context,new,['P','Q'],old_spec=old)
        DT.sync_3d(bpy.context);self.material_shape()
        self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def test_legacy_body_baseline_then_change(self):
        from ac9_cloth_sim import placement as PL
        ob=PV.objects(self.sp)['P'];ob.pop(PV.BODY_PROP,None);before=PV.hand_shape(ob)[2].copy()
        with patch.object(PL,'body_fingerprint',return_value='body_one'):
            first=SS.refresh(bpy.context,self.sp,['P'])
        self.assertEqual(first.updated,());self.assertEqual(ob.get(PV.BODY_PROP),'body_one')
        np.testing.assert_array_equal(PV.hand_shape(ob)[2],before)
        with patch.object(PL,'body_fingerprint',return_value='body_two'):
            second=SS.refresh(bpy.context,self.sp,['P'])
        self.assertEqual(second.updated,('P',));self.assertEqual(ob.get(PV.BODY_PROP),'body_two')

    def test_accepted_angle_failure_stays_pending_and_start_rejects_even_without_flag(self):
        lid=self.ids['P'];self.assertTrue(PF.set_turn_side(bpy.context,'P',lid,60,'A')[0])
        ob=PV.objects(ST.get(bpy.context)[0])['P'];ob.data.vertices[2].co.z+=.001
        before=PV.hand_shape(ob)[2].copy()
        with patch.object(DT,'selected_internal',return_value=('P',lid)):
            DT._fold_set(None,75.)
        self.assertEqual(ST.get(bpy.context)[0]['folds'][0]['deg'],75.)
        self.assertEqual(PF.folded(ob)[0]['deg'],60.)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        # The gate derives mismatch from saved settings/history, not only a volatile flag/reason cache.
        bpy.context.scene.ac9_cloth_sim.sync_pending=False;PF._why.clear()
        with self.assertRaises(SS.SyncError):DR.screen_ready(bpy.context,None)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        np.testing.assert_array_equal(PV.hand_shape(ob)[2],before)

    def test_other_success_keeps_an_unapplied_fold_pending(self):
        self.reset(two=True);lid=self.ids['Q']
        self.assertTrue(PF.set_turn_side(bpy.context,'Q',lid,60,'A')[0])
        q=PV.objects(ST.get(bpy.context)[0])['Q'];q.data.vertices[2].co.z+=.001
        with patch.object(DT,'selected_internal',return_value=('Q',lid)):
            DT._fold_set(None,75.)
        self.assertTrue(PF.set_turn_side(bpy.context,'P',self.ids['P'],30,'B')[0])
        self.assertEqual(PF.folded(q)[0]['deg'],60.)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def test_partial_line_keeps_simulation_angle_and_does_not_block_start(self):
        old=ST.get(bpy.context)[0];new=copy.deepcopy(old)
        lid=D.add_internal(new,'P',[[20,40],[80,40]],mirror=False)
        DT.commit(bpy.context,new,['P'],old_spec=old);DT.sync_3d(bpy.context)
        PF.write_angle(bpy.context,'P',lid,45,'A')
        DR.screen_ready(bpy.context,None)
        self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)
        self.assertEqual(ST.get(bpy.context)[0]['folds'][0]['deg'],45.)
        self.assertFalse(PF.folded(PV.objects(ST.get(bpy.context)[0])['P']))

    def test_a_placed_fold_moved_inside_unfolds_but_keeps_the_simulation_angle(self):
        lid=self.ids['P'];self.assertTrue(PF.set_turn_side(bpy.context,'P',lid,45,'A')[0])
        old=ST.get(bpy.context)[0];new=copy.deepcopy(old)
        from ac9_cloth_sim.core import iline as IL
        IL.move_nodes(new,'P',lid,{0:[-30,-15],1:[30,-35]})
        DT.commit(bpy.context,new,['P'],old_spec=old);DT.sync_3d(bpy.context)
        ob=PV.objects(ST.get(bpy.context)[0])['P']
        self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)
        self.assertFalse(PF.folded(ob));self.assertLess(float(np.ptp(PV.hand_shape(ob)[2][:,2])),.001)
        self.assertEqual(ST.get(bpy.context)[0]['folds'][0]['deg'],45.)
        DR.screen_ready(bpy.context,None)

    def test_fold_uses_latest_material_and_is_not_added_twice(self):
        for kind in ['edge','extension']:
            for mode in ['plain','translated','vertex_edited']:
                with self.subTest(kind=kind,mode=mode):
                    self.reset(mode);self.change(kind)
                    answer=PF.set_turn_side(bpy.context,'P',self.line,90,'B');self.assertTrue(answer[0],answer)
                    ob=PV.objects(ST.get(bpy.context)[0])['P'];v,t,x=PV.hand_shape(ob)
                    self.assertAlmostEqual(float(v[:,1].max()),90.,places=4)
                    baseline=PF.folded(ob);self.assertEqual(len(baseline),1)
                    self.assertGreater(float(np.ptp(x[:,2])),5.)
                    before=x.copy();answer=PF.refold_pair(bpy.context,'P',self.line,90)
                    self.assertTrue(answer[0],answer)
                    np.testing.assert_allclose(PV.hand_shape(ob)[2],before,atol=.0002)
                    DR.screen_ready(bpy.context,None)
                    np.testing.assert_allclose(PV.hand_shape(ob)[2],before,atol=.0002)
                    self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def test_partial_fold_does_not_consume_or_change_another_pending_piece(self):
        self.reset(two=True);q=PV.hand_shape(PV.objects(self.sp)['Q'])[2].copy();self.change(both=True)
        r=PF.set_turn_side(bpy.context,'P',self.line,90,'B');self.assertTrue(r[0],r)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        np.testing.assert_array_equal(PV.hand_shape(PV.objects(ST.get(bpy.context)[0])['Q'])[2],q)
        DT.sync_3d(bpy.context);self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)

    def test_invalid_material_keeps_2d_edits_pending_and_start_refuses(self):
        self.change();ob=PV.objects(self.sp)['P'];old_uid=ob.data.session_uid
        ob.data.vertices.add(1)
        DT.sync_3d(bpy.context)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        self.assertEqual(ob.data.session_uid,old_uid)
        self.assertEqual(float(D.corners(D.piece(ST.get(bpy.context)[0],'P'))[:,1].max()),90.)
        with self.assertRaises(SS.SyncError):DR.screen_ready(bpy.context,None)

    def test_same_material_points_with_different_faces_need_an_update(self):
        ob=PV.objects(self.sp)['P'];v,t,x=PV.hand_shape(ob)
        reverse=t[:,[0,2,1]]
        self.assertTrue(PV.layout_matches(ob,v));self.assertFalse(SS.mesh_matches(ob,v,reverse))
        candidate=dict(pat={'names':['P'],'V0':v},tris=[reverse],X=[x])
        SS.refresh(bpy.context,self.sp,['P'],prepared=candidate)
        self.assertTrue(SS.mesh_matches(ob,v,reverse));np.testing.assert_allclose(PV.hand_shape(ob)[2],x,atol=.0001)

    def test_refused_fold_restores_mesh_but_not_previously_committed_2d(self):
        self.change();ob=PV.objects(self.sp)['P'];before=PV.hand_shape(ob)[2].copy()
        with patch.object(PF,'_shape',side_effect=ValueError('injected fold failure')):
            answer=PF.set_turn_side(bpy.context,'P',self.line,90,'B')
        self.assertFalse(answer[0]);self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        np.testing.assert_array_equal(PV.hand_shape(ob)[2],before)
        self.assertEqual(float(D.corners(D.piece(ST.get(bpy.context)[0],'P'))[:,1].max()),90.)
        self.assertFalse(any(f.get('line')==self.line for f in ST.get(bpy.context)[0].get('folds',[])))

    def test_simulation_only_angle_does_not_claim_geometry_was_consumed(self):
        self.change();PF.write_angle(bpy.context,'P',self.line,90,'NONE')
        before=PV.hand_shape(PV.objects(self.sp)['P'])[2].copy()
        PF.refold_pair(bpy.context,'P',self.line,90)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        np.testing.assert_array_equal(PV.hand_shape(PV.objects(self.sp)['P'])[2],before)

    def test_reopened_split_transfers_all_result_children_or_keeps_the_previous_mesh(self):
        import tempfile
        from pathlib import Path
        from ac9_cloth_sim import result_reference as RR, control_basis as CB, display_state as DS
        from ac9_cloth_sim.core import transfer
        self.reset('vertex_edited')
        ctx = bpy.context
        v, triangles, xyz = PV.hand_shape(PV.objects(self.sp)['P'])
        pieces = np.zeros(len(triangles), int)
        pat, _ = PB.build(self.sp, 10)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            job = str(Path(directory) / 'start')
            RR.write_result(job, 'carried', ['P'], [0], triangles, pieces, v, xyz, S.dumps(self.sp), pattern=pat)
            g = DR.garment_object(ctx, DR.garment_name(self.sp), v, triangles, pieces, xyz, ['P'],
                                  editing_basis={'P':CB.RESULT})
            g['ac9_job'] = job
            PV.remove(['P'], self.sp)
            self.assertEqual(bpy.ops.ac9_cloth_sim.cut_line('EXEC_DEFAULT', True, piece='P', line=self.ids['P']), {'FINISHED'})
            name = str(Path(directory) / 'split.blend')
            bpy.ops.wm.save_as_mainfile(filepath=name)
            bpy.ops.wm.open_mainfile(filepath=name)
            ctx = bpy.context
            sp = ST.get(ctx)[0]
            child, = set(S.piece_index(sp)) - {'P'}
            self.assertEqual(DS.snapshot(sp)[child].get('covered_by'), 'P')
            original = DR.garment(sp).data
            carry = transfer.carry
            def incomplete(*args, **kwargs):
                positions, report = carry(*args, **kwargs)
                positions.pop(child)
                return positions, report
            with patch.object(transfer, 'carry', side_effect=incomplete):
                DT.sync_3d(ctx)
            self.assertTrue(ctx.scene.ac9_cloth_sim.sync_pending)
            self.assertEqual(DR.garment(sp).data, original)
            DT.sync_3d(ctx)
            self.assertFalse(ctx.scene.ac9_cloth_sim.sync_pending)
            g = DR.garment(sp)
            self.assertEqual(DS.result_names(g), {'P',child})
            self.assertEqual(CB.basis(g), {'P':CB.RESULT,child:CB.RESULT})
            self.assertFalse(DT.pending_sources(ctx))

    def test_split_with_a_known_material_source_keeps_both_halves_at_the_current_shape(self):
        from ac9_cloth_sim import display_state as DS
        from ac9_cloth_sim.core import cut
        self.reset('vertex_edited')
        old=ST.get(bpy.context)[0];out=copy.deepcopy(old)
        made=cut.cut(out,'P',self.ids['P'],twins=False)
        child=made['P']['new'];names=['P',child]
        DT.commit(bpy.context,out,names,old_spec=old,
                  rigid={n:(np.eye(2),np.zeros(2)) for n in names},sources={child:'P'})
        DT.drop_pending(flag=False)   # volatile motion hints are also dropped on file load / undo / redo
        self.assertEqual(DT.pending_sources(bpy.context), {child:'P'})
        before = DS.snapshot(ST.get(bpy.context)[0])[child]
        self.assertEqual(before.get('covered_by'), 'P')
        self.assertFalse(before['can_materialize'])
        DT.sync_3d(bpy.context)
        self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending,bpy.context.scene.ac9_cloth_sim.dress_status)
        self.assertFalse(DT.pending_sources(bpy.context))
        for n in names:
            ob=PV.objects(ST.get(bpy.context)[0])[n];v,t,x=PV.hand_shape(ob)
            np.testing.assert_allclose(x[:,2],100+.01*v[:,0]+.02*v[:,1],atol=.0002)

    def test_failed_candidate_batch_preserves_every_mesh_identity(self):
        self.reset('translated',two=True);self.change(both=True)
        before={n:(ob.data.session_uid,PV.hand_shape(ob)[2].copy()) for n,ob in PV.objects(self.sp).items()}
        real=PV.remesh_candidate
        def candidate(ob,*a,**k):
            if ob.get(PV.PROP)=='Q':raise ValueError('injected second candidate failure')
            return real(ob,*a,**k)
        # Make Q a hand-moved source too, so both use the candidate path.
        PV.objects(self.sp)['Q'].location.z+=.01;bpy.context.view_layer.update()
        before={n:(ob.data.session_uid,PV.hand_shape(ob)[2].copy()) for n,ob in PV.objects(self.sp).items()}
        with patch.object(PV,'remesh_candidate',side_effect=candidate):DT.sync_3d(bpy.context)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        for n,ob in PV.objects(self.sp).items():
            self.assertEqual(ob.data.session_uid,before[n][0]);np.testing.assert_array_equal(PV.hand_shape(ob)[2],before[n][1])


if __name__=='__main__':unittest.main()

