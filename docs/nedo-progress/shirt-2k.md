# Full mannequin collision check

[Watch the side-by-side replay](shirt-2k.mp4) · [Open the baked animation in Blender](shirt-2k.blend) · [Return to the gallery](README.md)

![At the same mesh density the earlier top has two visible holes where the mannequin crosses the chest. The updated top covers the chest and hangs lower at the hem.](shirt-2k.png)

Both runs start from flat pattern pieces. The teal front and rust back have 1,099 vertices, 1,982 triangles and 34 stitch pairs in total. Both use the N4 sleeveless pattern, Cotton Jersey, 17 mm target spacing and matching cameras. The full mannequin is visible in both renders.

| Measured against the full mannequin | Earlier setup | Updated setup |
| --- | ---: | ---: |
| Intersecting triangle pairs at placement | 8 | 0 |
| Saved positions with any intersection | 159 of 159 | 0 of 159 |
| Intersecting triangle pairs at the end | 41 | 0 |
| Largest final stitch gap | 0.096 mm | 0.056 mm |

The test compares cloth triangles with the evaluated body using Blender's BVH at placement and after each of 158 frames. Several triangle pairs can belong to one visible patch. These measurements do not cover motion between samples or cloth self-intersections. The shoulder tips still flare slightly.

## What changed

1. **Placement.** The new fixture moves the front anchor from −70 to −82 mm on world Y and the back from 20 to 28 mm. AC9 now warns when the initial cloth triangles cross the body and names the affected pieces. It leaves hand placement intact. [tinyNeDO's collision notes](https://github.com/wrong-nebula/tinyNeDO#readme) explain why starting with separate surfaces matters.
2. **Body.** The earlier test used a 10% Decimate modifier for collision. The new test uses all 13,380 vertices and 13,378 polygons of the bundled mannequin. Flat-panel garments include both arms by default. Wrapped garments retain the existing guide masks. AC9 reuses the combined mesh within a frame when every collider is stationary and still interpolates moving colliders.
3. **Sewing.** During zero-gravity sewing with a body, the stiffness multiplier now follows the cube of the elapsed ramp fraction. It reaches full strength at the same frame. NeDO still handles body and self-contact. See the [upstream joint contact implementation](https://github.com/zhojyu/nedo/blob/main/nedo/collision/joint.py) and the [Blender extension's collision controls](https://github.com/Ni-zav/nedo-blender/blob/main/docs/USER_GUIDE.md).

These changes were tested together. The earlier capture also used a temporary faster search for candidate contacts, with sampled results checked against the extension. The updated run uses the stock NeDO 1.6.2 native CPU backend. No extension files were modified.

## Reproduce the result

Run [the shirt test](../../ac9_cloth_sim/tests/test_nedo_shirt.py) using the instructions at the top of the file. It uses AC9 Simulate, four substeps, six iterations, 50 sewing frames with a 20-frame ramp, 72 drape frames and 36 closing frames at 60 fps. The full-body run took 133 seconds on this Apple Silicon Mac in Blender 5.3.0. A second run with arm masking explicitly disabled produced identical frame arrays.

The portable Blender file opens at frame 159. Scrub to frame 1 for placement, 51 for the sewn shirt and 123 for the end of the drape. It stores the results as shape keys and needs no external cache. The MP4 plays the samples at 24 fps and then rotates the camera around the final drape.

## Shoulder fit

[Compare the close-ups](shoulder-settled.png) · [Watch the original cut relax](shoulder-settling.mp4) · [See the experimental cut](shoulder-cut.png)

The original seam is closed, but its outer ends lift off the body. The table measures the nearest body surface from the midpoint of the outermost stitch pair on each shoulder. These distances differ from the gap between the two sewn edges.

| Test | Frame | Left tip | Right tip |
| --- | ---: | ---: | ---: |
| Original cut | 158 | 16.53 mm | 17.42 mm |
| Original cut | 248 | 10.68 mm | 11.05 mm |
| Original cut | 422 | 3.14 mm | 5.76 mm |
| Sloped test cut | 158 | 3.26 mm | 2.50 mm |

Extending just the closing stage from 36 to 300 frames reproduced the first 159 positions exactly. All 423 samples cleared the full body. The tips moved up and down as they settled. The separate test cut moved the outer corner of each front and back shoulder 11 mm inward and 23 mm down. This shortened each seam from 82 to about 75 mm and tilted it about 18°. The original shirt is unchanged.

## Comparing with the original AC9 solver

The [official AC9 tutorial](https://openfashion-labs.github.io/ac9_cloth_sim/first-garment/) shows a different six-piece T-shirt with sleeves and neck bands. See its [finished viewport](../en/img/fg_dressed_3d.png) and [flat pattern](../en/img/fg_six.png). The original add-on bundles a workspace and a mannequin. The tutorial explains how to draw its shirt.

Use [the unsimulated two-panel shirt](shirt-2k-input.blend) for a matched test. The input explicitly keeps both arms in the collision mesh. AC9 0.6.1 from the original checkout (`e77ffff`) opened the file in Blender 5.3 on this Mac and prepared the same flat coordinates, starting positions, 1,982 triangles, panel assignments, 34 stitch pairs and body geometry as the NeDO test. The 50/72/36 frame schedule also matches. This verifies the inputs only. The original Newton simulation still requires [a compatible Windows and NVIDIA setup](https://openfashion-labs.github.io/ac9_cloth_sim/install/).

## Repeat the installed check

The [N10 gallery](README.md#2026-12-14--n10-installed-full-mannequin-drape) uses AC9 and NeDO installed in a disposable profile. From the repository root, point `NEDO_ZIP` at the NeDO 1.6.2 ZIP for the host.

```sh
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
NEDO_ZIP=/path/to/nedo_sim-1.6.2-macos-arm64.zip
WORK="$(mktemp -d)"
mkdir "$WORK/dist"
export BLENDER_USER_RESOURCES="$WORK/profile"
"$BLENDER" --command extension validate ac9_cloth_sim
"$BLENDER" --command extension build --source-dir ac9_cloth_sim --output-dir "$WORK/dist"
"$BLENDER" --command extension install-file -r user_default -e "$WORK/dist/ac9_cloth_sim-0.6.1.zip"
"$BLENDER" --command extension install-file -r user_default -e "$NEDO_ZIP"
"$BLENDER" -b --offline-mode --python-exit-code 1 \
  --python ac9_cloth_sim/tests/test_nedo_shirt.py -- --installed "$WORK/shirt"
```

`$WORK/shirt` holds the placed and settled Blender scenes and the three stages of raw solver positions. The gallery compares the first gravity frame (51) with the final frame (158), and the side view also shows placement (0). The front, +X side and back cameras use a 0.74 m orthographic scale centered at `(0, −0.05, 1.25)` m. The shoulder view uses 0.30 m centered at `(0.128, −0.029, 1.358)` m. Each view keeps the same camera across the sampled poses. The clip samples every third frame and holds briefly at both ends.
