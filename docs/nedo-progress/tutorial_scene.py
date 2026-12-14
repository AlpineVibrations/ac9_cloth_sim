# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake an offline Blender review file from tutorial_tee.py and check its playback.

Run in background Blender with -- path/to/reference.npz or -- path/to/preview.npz.
This writes a new .blend next to the capture, with no simulation cache dependency.
"""

import bpy
import numpy as np
import sys
from pathlib import Path
from math import pi
from mathutils import Quaternion
from mathutils.bvhtree import BVHTree

if __name__ != "__main__" or not bpy.app.background or "--" not in sys.argv:
    raise RuntimeError("Use background Blender and a capture from tutorial_tee.py")
capture = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
d = np.load(capture, allow_pickle=False)
frames = d["frames"]
F = d["tri"]
flat = d["flat"]
pairs = d["pairs"]
names = d["names"]
offsets = np.r_[d["offsets"], len(flat)]
out = capture.with_suffix(".blend")
if out.exists():
    raise FileExistsError(out)
assert not any(d["hits"]) and len(frames) == 1 + d["stage_ends"][-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
ctx = bpy.context
scene = ctx.scene
scene.name = "AC9  •  Tutorial T-shirt"
root = scene.collection


def group(name):
    g = bpy.data.collections.new(name)
    root.children.link(g)
    return g


def obj(g, name, data):
    o = bpy.data.objects.new(name, data)
    g.objects.link(o)
    return o


def mat(name, color, rough=0.82):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.roughness = rough
    if m.node_tree is None:
        m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = m.diffuse_color
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Sheen Weight"].default_value = 0.12
    return m


fit = group("01   Fitted shirt")
body = group("02   AC9 mannequin")
orig = group("03   Flat pattern   •   toggle to view")
with bpy.data.libraries.load(
    str(Path(__file__).resolve().parents[2] / "ac9_cloth_sim" / "avatar.blend"), link=False
) as (_, result):
    result.collections = ["AC9 Avatar"]
rigged = result.collections[0]
root.children.link(rigged)
dg = ctx.evaluated_depsgraph_get()
for name in ["AC9 Avatar", "AC9 Avatar Eyes"]:
    src = rigged.objects[name].evaluated_get(dg)
    o = obj(body, name.replace("AC9 Avatar", "Full mannequin"), bpy.data.meshes.new_from_object(src))
    o.matrix_world = src.matrix_world.copy()
    o.hide_select = True
root.children.unlink(rigged)
avatar = body.objects["Full mannequin"]
assert len(avatar.data.vertices) == 13380
main = mat("Cotton   •   Chalk", (0.785, 0.79, 0.79))
trim = mat("Rib knit   •   Mist", (0.44, 0.56, 0.61))
mesh = bpy.data.meshes.new("AC9   •   2,312 simulation triangles")
mesh.from_pydata(frames[0].tolist(), [], F.tolist())
tee = obj(fit, "Tutorial tee   •   NeDO", mesh)
mesh.materials.append(main)
mesh.materials.append(trim)
mesh.polygons.foreach_set("material_index", np.isin(d["pieces"], [3, 5]).astype(np.int32))
mesh.polygons.foreach_set("use_smooth", np.ones(len(F), dtype=bool))
mesh.update()
uv = mesh.uv_layers.new(name="Pattern")
coord = (flat - flat.min(axis=0) + 20) / (np.ptp(flat, axis=0).max() + 40)
uv.data.foreach_set("uv", np.ascontiguousarray(coord[F.ravel()], dtype=np.float32).ravel())
for k, name in enumerate(names):
    a, b = offsets[k : k + 2]
    tee.vertex_groups.new(name=str(name)).add(list(range(a, b)), 1, "REPLACE")
    pat = bpy.data.meshes.new(str(name))
    x, z = flat[a:b].T * 0.001
    pat.from_pydata(
        np.column_stack((x - 0.385, np.zeros(len(x)), z + 0.787)).tolist(),
        [],
        (F[d["pieces"] == k] - a).tolist(),
    )
    pat.materials.append(trim if name.startswith("Neck") else main)
    part = obj(orig, str(name), pat)
    part.location.x = 1.58
    part.show_wire = True
    part.show_all_edges = True
    part["Cut width (mm)"] = float(np.ptp(x) * 1000)
    part["Cut height (mm)"] = float(np.ptp(z) * 1000)
orig.hide_render = True
ctx.view_layer.layer_collection.children[orig.name].hide_viewport = True
vg = tee.vertex_groups.new(name="Stitches")
vg.add(np.unique(pairs).tolist(), 1, "REPLACE")
for name in dict.fromkeys(d["seams"]):
    tee.vertex_groups.new(name=str(name)).add(np.unique(pairs[d["seams"] == name]).tolist(), 1, "REPLACE")
tee["Source"] = "AC9 First Garment tutorial, reconstructed"
tee["Simulation"] = "NeDO 1.6.2, full AC9 mannequin"
tee["Sewn pairs"] = len(pairs)
tee["Body overlap checks"] = len(frames)
tee["Body intersections"] = int(sum(d["hits"]))
tee["Widest opening at rest (mm)"] = float(
    np.linalg.norm(frames[-1, pairs[:, 0]] - frames[-1, pairs[:, 1]], axis=1).max() * 1000
)
scene.frame_start = 1
scene.frame_end = len(frames)
scene.render.fps = 60
for i, frame in enumerate(frames):
    key = tee.shape_key_add(name=f"NeDO {i + 1:03d}", from_mix=False)
    mesh.shape_keys.use_relative = False
    key.interpolation = "KEY_LINEAR"
    key.data.foreach_set("co", np.ascontiguousarray(frame, dtype=np.float32).ravel())
    mesh.shape_keys.eval_time = key.frame
    mesh.shape_keys.keyframe_insert("eval_time", frame=i + 1)
for f, n in zip([1, *(d["stage_ends"] + 1).tolist()], ["Pre-fit", "Release collar", "Finish seams", "Review"]):
    scene.timeline_markers.new(n, frame=f)
weld = tee.modifiers.new("Join sewn edges   •   display only", "WELD")
weld.merge_threshold = 0.0011
weld.vertex_group = vg.name
sub = tee.modifiers.new("Surface finish   •   display only", "SUBSURF")
sub.levels = 2
sub.render_levels = 2
sub.show_only_control_edges = True
edge = tee.modifiers.new("Fabric thickness   •   display only", "SOLIDIFY")
edge.thickness = 0.0007
edge.offset = 1
edge.use_quality_normals = True
for mod in tee.modifiers:
    mod.show_in_editmode = False
ctx.view_layer.objects.active = tee
tee.select_set(True)
scene.frame_set(len(frames))
scene.render.engine = "BLENDER_WORKBENCH"
scene.view_settings.view_transform = "Standard"
scene.world = bpy.data.worlds.new("Studio")
scene.world.color = (0.78, 0.823, 0.855)
scene.render.resolution_x = 880
scene.render.resolution_y = 1120
scene.render.resolution_percentage = 100
scene.display.render_aa = "16"
cam = bpy.data.cameras.new("Front fit")
cam.type = "ORTHO"
cam.ortho_scale = 1.041
camera = obj(fit, "Front fit", cam)
camera.location = (0, -5, 1.163)
camera.rotation_euler = (pi / 2, 0, 0)
scene.camera = camera
camera.hide_set(True)


def studio(shading):
    shading.type = "SOLID"
    shading.light = "STUDIO"
    shading.studio_light = "paint.sl"
    shading.color_type = "MATERIAL"
    shading.show_cavity = False
    shading.show_specular_highlight = False
    shading.cavity_type = "BOTH"
    shading.cavity_ridge_factor = 0.55
    shading.cavity_valley_factor = 1.0
    shading.curvature_ridge_factor = 0.5
    shading.curvature_valley_factor = 0.75
    shading.background_type = "WORLD"
    shading.show_object_outline = True
    shading.object_outline_color = (0.09, 0.13, 0.16)


studio(scene.display.shading)
for area in ctx.screen.areas:
    if area.type == "VIEW_3D":
        space = area.spaces.active
        studio(space.shading)
        space.overlay.show_overlays = True
        for attr in [
            "show_floor",
            "show_ortho_grid",
            "show_axis_x",
            "show_axis_y",
            "show_cursor",
            "show_outline_selected",
            "show_relationship_lines",
        ]:
            setattr(space.overlay, attr, False)
        space.show_region_ui = False
        region = space.region_3d
        region.view_rotation = Quaternion((1, 0, 0), pi / 2)
        region.view_location = (0, -0.035, 1.163)
        region.view_distance = 1.54
        region.view_perspective = "ORTHO"
scene.unit_settings.length_unit = "CENTIMETERS"
note = bpy.data.texts.new("How to inspect the shirt")
note.write(f"""AC9   /   First garment   /   NeDO   /   {capture.stem}

This is a reconstruction from the AC9 guide and its screenshots.
The 2D curves and initial wrap were recreated for this test.
Frame 1 shows the pre-fitted placement on the bundled A-pose body.
The neck bands are held for six frames, then the entire tee falls freely.
Scrub frames 1–{len(frames)} to inspect the actual solver samples.

Toggle collection 03 and press Home to see the six flat pieces on the right.
The shirt retains the simulation mesh and a UV layout of the flat pattern.
The three display modifiers join the seam edges, soften the facets and
give the fabric a thin rim. Switch them off to see the solver triangles.
Vertex groups identify each piece and seam.

The file has its own playback data. No extension or job folder is needed.
For a new solver run, see docs/nedo-progress/tutorial_tee.py in the fork.
""")
ctx.view_layer.update()
# Background tests need no thumbnail in the user's desktop cache.
ctx.preferences.filepaths.file_preview_type = "NONE"
bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
# Reopen from disk and validate the displayed garment as well as the raw solver samples.
bpy.ops.wm.open_mainfile(filepath=str(out), load_ui=False)
scene = ctx.scene
tee = next(o for o in scene.objects if o.name.startswith("Tutorial tee"))
assert not bpy.data.libraries
avatar = bpy.data.objects["Full mannequin"]
body = BVHTree.FromObject(avatar, ctx.evaluated_depsgraph_get())
print("Saved frame", scene.frame_current, "rows", len(frames))
hits = []
for i, frame in enumerate(frames):
    scene.frame_set(i + 1)
    dg = ctx.evaluated_depsgraph_get()
    hits.append(len(body.overlap(BVHTree.FromObject(tee, dg))))
print("Display hits", sum(hits), hits[-1], np.nonzero(hits)[0][:10])
assert not any(hits), "The display modifiers introduced a body intersection."
for mod in tee.modifiers:
    mod.show_viewport = False
for i, frame in enumerate(frames):
    scene.frame_set(i + 1)
    dg = ctx.evaluated_depsgraph_get()
    actual = np.empty_like(frame, dtype=np.float32)
    tee.evaluated_get(dg).data.vertices.foreach_get("co", actual.ravel())
    np.testing.assert_allclose(actual, frame, atol=1e-6)
print("Verified playback", len(frames))
