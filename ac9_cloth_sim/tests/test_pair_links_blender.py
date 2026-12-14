"""Real Blender operators on healthy generated rectangles; placement/identity, not cloth quality.

The standard saved garment is checked separately. Rectangles isolate both creation routes and both active sides.
"""
import sys, json, importlib.util, traceback
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector
from unittest.mock import patch

args=sys.argv[sys.argv.index('--')+1:]
root=Path(args[0]); output=Path(args[1])
ms=importlib.util.spec_from_file_location('ac9_cloth_sim',root/'__init__.py',submodule_search_locations=[str(root)])
A=importlib.util.module_from_spec(ms);sys.modules['ac9_cloth_sim']=A;ms.loader.exec_module(A);A.register()
from ac9_cloth_sim import store as ST,dress as DR,placed_view as PV,placement as PL,pattern_view as FP,selection as SEL
from ac9_cloth_sim import companion_state as CS
from ac9_cloth_sim.core import spec as S,draft as D
ctx=bpy.context
DR.mesh_cache_dir=lambda c:str(output.parent/'pair_mesh_cache')
result={'checks':[],'errors':[],'fixture':'Generated healthy rectangles, finite positive-area triangles; isolates pair state, no physical-quality conclusion.'}

def points():
    sp,ol=ST.get(ctx);shown,_=PV.shown(ctx,sp,ol,include_off=True)
    return {n:row[2]*1000 for n,row in shown.items()}

def delta(a,b):
    return float(np.sqrt(((a[:,None]-b[None,:])**2).sum(2)).min(1).max())

def fixture(mirror,plane='x'):
    for ob in list(bpy.data.objects):bpy.data.objects.remove(ob,do_unlink=True)
    sp=S.new_spec('Operator pair links')
    D.add_polygon(sp,[[0,0],[100,0],[100,120],[0,120]],name='A')
    if mirror:b=D.mirror_copy(sp,'A',plane=plane)
    else:
        b=D.add_polygon(sp,[[250,0],[350,0],[350,120],[250,120]],name='B')
        sp['pairs']=[['A',b]]
        D.set_pair_layout(sp,'A',b,plane)
    assert not S.check(sp) and not D.problems(sp,['A',b])
    sp['placement']={'A':{'guide':S.FLAT,'flat':{'o':[200,0,200],'R':np.eye(3).tolist()},'anchor':[50,60]}}
    sp['placement'],_=S.mirror_twins(sp)
    ST.new_text(ctx,sp['name']);ST.write(ctx,sp,keep=True)
    ctx.scene.ac9_cloth_sim.pattern_tools=True
    ctx.scene.ac9_cloth_sim.mesh_size=20
    FP.rebuild(ctx,*ST.get(ctx),switch_document=True)
    ready=DR.prepare(ctx,20,shapes_only=True,placed_only=True)
    PV.build(ctx,ST.get(ctx)[0],ready['pat'],ready['tris'],ready['X'],ready['pairs'])
    assert set(points())=={'A',b}
    for X,T in zip(ready['X'],ready['tris']):
        X=np.asarray(X);T=np.asarray(T)
        assert np.isfinite(X).all() and (np.linalg.norm(np.cross(X[T[:,1]]-X[T[:,0]],X[T[:,2]]-X[T[:,0]]),axis=1)>1e-12).all()
    return b

def check(mirror,side,plane):
    b=fixture(mirror,plane);source='A' if side==0 else b;other=b if side==0 else 'A'
    SEL.apply(ctx,[source],'SET',active=source,interaction=True)
    before=points()
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source=source)=={'FINISHED'}
    after=points();err=max(delta(before[n],after[n]) for n in before);assert err<.001,err
    obs=PV.objects(ST.get(ctx)[0]);assert obs[source] is not obs[other]
    # Selected source stays unmoved; only its partner has a new hand pose.
    obs[other].location+=Vector((.05,.02,.03));ctx.view_layer.update();PL.sync(ctx)
    source_before=points()[source].copy();gap_before=delta(points()[other],before[other])
    assert gap_before>10,gap_before
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source=source)=={'FINISHED'}
    after=points();source_err=delta(source_before,after[source]);assert source_err<.001,source_err
    # Both patterns are mirrors here; all shown points must be exact reflected counterparts.
    reflected=after[source].copy();reflected[:,S.axis_of(plane)]*=-1
    # Independent meshes need not have identical interior triangulation. Compare
    # their exact boundary extents here (both fixtures are planar rectangles).
    mirror_err=float(np.abs(np.array([reflected.min(0),reflected.max(0)])-
                             np.array([after[other].min(0),after[other].max(0)])).max())
    assert mirror_err<.01,mirror_err
    # Shape OFF leaves placement ON and every world point unchanged.
    before=points()
    if not mirror:
        assert bpy.ops.ac9_cloth_sim.pattern_pair_link(source=source,other=other)=={'FINISHED'}
    before=points()
    assert bpy.ops.ac9_cloth_sim.pattern_pair_link(source=source,other=other)=={'FINISHED'}
    sp=ST.get(ctx)[0];assert not S.twins(sp) and S.placement_pairs(sp)
    snapshot_before=S.dumps(sp)
    links=CS._extended(ctx,sp,None,{p['name'] for p in sp['pieces']})['placement']['pair_links']
    assert len(links)==1 and not links[0]['pattern_linked'] and links[0]['placement_linked']
    assert S.dumps(ST.get(ctx)[0])==snapshot_before
    shape_err=max(delta(before[n],points()[n]) for n in before);assert shape_err<.001,shape_err
    before=points()
    assert bpy.ops.ac9_cloth_sim.unpair(source=source,other=other)=={'FINISHED'}
    sp=ST.get(ctx)[0];assert not S.pair_relations(sp)
    assert CS._extended(ctx,sp,None,{p['name'] for p in sp['pieces']})['placement']['pair_links']==[]
    full_err=max(delta(before[n],points()[n]) for n in before);assert full_err<.001,full_err
    return dict(mirror_copy=mirror,source=source,plane=plane,unlink_shift_mm=err,partner_offset_before_mm=gap_before,
                source_shift_on_relink_mm=source_err,mirror_error_after_mm=mirror_err,
                shape_unlink_shift_mm=shape_err,full_unpair_shift_mm=full_err)

def local_edit_and_refusal():
    b=fixture(False)
    SEL.apply(ctx,['A'],'SET',active='A',interaction=True)
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source='A')=={'FINISHED'}
    ob=PV.objects(ST.get(ctx)[0])[b]
    ob.data.vertices[0].co+=Vector((.003,.002,.004));ob.data.update()
    ob.location+=Vector((.05,.02,.03));ctx.view_layer.update();PL.sync(ctx)
    before=PV._world_co(ob).copy();uid=ob.session_uid
    attributes=[(a.name,a.data_type,a.domain,len(a.data)) for a in ob.data.attributes]
    assert PV.has_edits(ob)
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source='A')=={'FINISHED'}
    ob=PV.objects(ST.get(ctx)[0])[b];after=PV._world_co(ob)
    lengths_before=np.linalg.norm(before-before[0],axis=1)
    lengths_after=np.linalg.norm(after-after[0],axis=1)
    local_err=float(np.abs(lengths_before-lengths_after).max()*1000)
    assert local_err<.001 and ob.session_uid==uid,local_err
    assert attributes==[(a.name,a.data_type,a.domain,len(a.data)) for a in ob.data.attributes]
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source='A')=={'FINISHED'}
    sp=S.loads(S.dumps(ST.get(ctx)[0]));sp['placement'][b]['flat']['o'][2]+=100
    ST.put(ctx,sp);PL.sync(ctx)
    before_spec=S.dumps(ST.get(ctx)[0]);before=points()
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source='A')=={'CANCELLED'}
    assert S.dumps(ST.get(ctx)[0])==before_spec
    refuse_err=max(delta(before[n],points()[n]) for n in before);assert refuse_err<.001,refuse_err
    return {'local_shape_distance_error_mm':local_err,'refusal_shift_mm':refuse_err,'retained_same_object':ob.session_uid==uid}

def preparation_failure_and_new_pair():
    b=fixture(False)
    SEL.apply(ctx,['A'],'SET',active='A',interaction=True)
    assert bpy.ops.ac9_cloth_sim.unlink_pair(source='A')=={'FINISHED'}
    sp=S.loads(S.dumps(ST.get(ctx)[0]));sp['placement'][b]['flat']['o'][2]+=100
    ST.put(ctx,sp);PL.sync(ctx)
    before_spec=S.dumps(ST.get(ctx)[0]);before=points()
    with patch.object(DR,'prepare',side_effect=ValueError('injected pair preparation failure')):
        assert bpy.ops.ac9_cloth_sim.unlink_pair(source='A')=={'CANCELLED'}
    assert S.dumps(ST.get(ctx)[0])==before_spec
    err=max(delta(before[n],points()[n]) for n in before);assert err<.001,err
    assert bpy.ops.ac9_cloth_sim.unpair(source='A',other=b)=={'FINISHED'}
    SEL.apply(ctx,['A',b],'SET',active='A',interaction=True)
    assert bpy.ops.ac9_cloth_sim.pair()=={'FINISHED'}
    sp=ST.get(ctx)[0];assert S.pair_relations(sp)==[('A',b)]
    assert not S.twins(sp) and S.placement_pairs(sp)
    return {'preparation_refusal_shift_mm':err,'new_pair_shape_linked':False,'new_pair_placement_linked':True}

def selected_operands():
    b=fixture(True)
    SEL.apply(ctx,[b],'SET',active=b,interaction=True)
    assert bpy.ops.ac9_cloth_sim.pattern_pair_link()=={'FINISHED'}
    assert not S.twins(ST.get(ctx)[0])
    # The same arguments used by F3 are inferred from the selection in either direction.
    assert bpy.ops.ac9_cloth_sim.restore_pair()=={'FINISHED'}
    assert S.twins(ST.get(ctx)[0])
    return {'selected_side':b,'pattern_toggle_without_hidden_arguments':True,'restore_without_hidden_arguments':True}

def observer_budget():
    sp=S.new_spec('Bounded pair observer')
    names=[]
    for i in range(24):
        name='Piece_'+str(i).zfill(2)+'_'+'x'*90
        names.append(D.add_polygon(sp,[[i*120,0],[i*120+100,0],[i*120+100,100],[i*120,100]],name=name))
    sp['pairs']=[[names[i],names[i+1]] for i in range(0,24,2)]
    assert not S.check(sp) and not D.problems(sp,names)
    ST.new_text(ctx,sp['name']);ST.write(ctx,sp,keep=True)
    before=ST.text(ctx).as_string();objects=tuple(o.session_uid for o in bpy.data.objects)
    snap=CS.snapshot(ctx);size=len(json.dumps(snap,ensure_ascii=False,allow_nan=False))
    assert size<=7600,size
    assert snap['placement']['pair_link_count']==12
    assert 'placement.pair_links' in snap['truncated_fields']
    assert 0<len(snap['placement']['pair_links'])<12
    assert ST.text(ctx).as_string()==before and tuple(o.session_uid for o in bpy.data.objects)==objects
    return {'response_characters':size,'pair_count':12,'returned':len(snap['placement']['pair_links']),'read_only':True}

def reassigned_pair():
    cases=[]
    for source,target in [('A','C'),('C','A')]:
        sp=S.new_spec('Reassigned pair')
        for name,x in [('A',0),('C',500)]:
            D.add_polygon(sp,[[x,0],[x+100,0],[x+100,120],[x,120]],name=name)
        b=D.mirror_copy(sp,'A');d=D.mirror_copy(sp,'C')
        assert not S.check(sp) and not D.problems(sp,['A',b,'C',d])
        ST.new_text(ctx,sp['name']);ST.write(ctx,sp,keep=True)
        FP.rebuild(ctx,*ST.get(ctx),switch_document=True)
        def select(names):SEL.apply(ctx,names,'SET',active=names[0],interaction=True)
        select(['A'])
        assert bpy.ops.ac9_cloth_sim.pattern_pair_link(source='A',other=b)=={'FINISHED'}
        select([source,target]);before=ST.text(ctx).as_string()
        assert bpy.ops.ac9_cloth_sim.pair()=={'CANCELLED'}
        assert ST.text(ctx).as_string()==before
        for name,other in [('A',b),('C',d)]:
            select([name])
            assert bpy.ops.ac9_cloth_sim.unpair(source=name,other=other)=={'FINISHED'}
        select([source,target])
        assert bpy.ops.ac9_cloth_sim.pair()=={'FINISHED'}
        # Saved existing pairs from the affected version have no detached flag.
        sp=S.loads(S.dumps(ST.get(ctx)[0]));ST.put(ctx,sp)
        assert not any(D.piece(sp,n).get('pair_detached') for n in (source,target))
        old={n:S.dumps(D.piece(sp,n)) for n in (b,d)}
        bom={p['name']:p.get('bom') for p in sp['pieces']}
        assert bpy.ops.ac9_cloth_sim.pattern_pair_link(source=source,other=target)=={'FINISHED'}
        sp=ST.get(ctx)[0]
        assert {frozenset(p) for p in S.twins(sp)}=={frozenset((source,target))}
        assert len(S.pair_relations(sp,any_state=True))==1
        assert {p['name']:p.get('bom') for p in sp['pieces']}==bom
        for n in (b,d):assert S.dumps(D.piece(sp,n))==old[n]
        before=S.dumps(D.piece(sp,target)['edges'])
        D.move_edge(sp,source,'E1',[0,10])
        assert S.dumps(D.piece(sp,target)['edges'])!=before
        for n in (b,d):assert S.dumps(D.piece(sp,n))==old[n]
        assert not S.check(sp) and not D.problems(sp,[p['name'] for p in sp['pieces']])
        cases.append({'source':source,'target':target,'shape_linked':True,'old_partners_changed':0})
    return {'directions':cases}


for mirror in (True,False):
    for side in (0,1):
        for plane in ('x','y'):
            try:result['checks'].append(check(mirror,side,plane))
            except Exception:result['errors'].append({'mirror':mirror,'side':side,'plane':plane,'trace':traceback.format_exc()})
for name,fn in [('local_edit',local_edit_and_refusal),('preparation_refusal',preparation_failure_and_new_pair),('selected_operands',selected_operands),('observer_budget',observer_budget),('reassigned_pair',reassigned_pair)]:
    try:result['checks'].append(dict(case=name,**fn()))
    except Exception:result['errors'].append({'case':name,'trace':traceback.format_exc()})
output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
if result['errors']:raise RuntimeError(result['errors'])
