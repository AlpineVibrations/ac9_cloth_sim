# NeDO cloth progress

The [migration plan](../nedo_solver.md) tracks the implementation. This gallery keeps the Blender captures in order so you can compare the results as the solver changes.

| Checkpoint | What to look for |
| --- | --- |
| N2 | The two panel edges meet without an unwanted fold. |
| N4 | AC9 sews and drapes a garment on the avatar. |
| [N4 mesh comparison](density.md) | Compare the same fitted shirt at 28, 14, 10 and 6 mm spacing. |
| [Full mannequin](shirt-2k.md) | Check the 1,982-triangle shirt for clipping from flat panels through the final drape. |
| [Shoulder fit](shirt-2k.md#shoulder-fit) | Compare more settling time with a separate change to the cut. |
| [AC9 tutorial T-shirt](ac9-tutorial.md) | Inspect the six-piece shirt, its sloped shoulders and the full-body preview benchmark. |
| [Preview and Quality](../nedo-performance/README.md) | Compare the updated drape, neck band, solver time and collision checks. |
| N7 | Live grab, release and seam edits move the cloth as expected. |
| [N10 installed visual regression](#2026-12-14--n10-installed-full-mannequin-drape) | Use the full-mannequin shirt as the default check for Simulate, clipping and seam closure. |

## 2026-12-14 · Preview and Quality

![Preview and Quality, including the different front edges of the collar](preview-quality.png)

Choose **Preview** or **Quality** above **Simulate** in **AC9 Run**. The hem and shoulders are similar, while the front of the collar sits closer to the body in Preview. The times in the image cover solver steps only. [See the installed two-panel test, contact-buffer fix and separate Metal experiment](../nedo-performance/README.md).

## 2026-12-13 · Two-panel baseline

![Teal and orange cloth panels before sewing, on first floor contact, and settling with a fold at the seam.](baseline.png)

**The stitches close, but the teal panel folds back under the seam.** The largest stitch gap falls from 20 mm to 0.021 mm by frame 20. At that frame, one row of the teal panel extends 39.84 mm past its stitched edge along X. Compare the next run from the same view and from the side to check whether the fold persists.

This test passes AC9's assembled mesh directly to the NeDO extension. The AC9 Simulate operator is still a later checkpoint. The colors and gold stitch markers identify the panels and their connections.

Blender 5.3.0 on Apple Silicon · NeDO 1.6.2 native CPU · 128 vertices · 196 triangles · 8 stitches · 30 fps

## 2026-12-13 · N2 sewing and seam fold

Blender 5.3.0 (build `02f0899d78e3`) on macOS 15.7.7 ARM64, using NeDO 1.6.2 with the native C99, Accelerate BLAS and GCD backend. The [N2 fixture](../../ac9_cloth_sim/tests/test_nedo_cloth.py) uses two synthetic 8 × 8 panels with 20 mm grid spacing, eight stitches and a flat floor. It steps the AC9 NeDO adapter at 30 fps with six substeps per frame.

The Blender renders use the baseline's orthographic viewing angle and fixed framing across all three captures. Gold marks the stitched vertices. Each side profile traces the first pattern row (initial Y = 0) in X/Z at the same scale. The bracket measures how far the teal row extends along +X beyond its own stitched vertex.

| Frame | Maximum stitch gap (mm) | Lowest vertex above floor (mm) | Maximum teal backtrack (mm) |
| --- | ---: | ---: | ---: |
| 00 · Before sewing | 20.0000 | 100.000 | 0.00 |
| 04 · Sewing at floor contact | 0.0715 | 3.712 | 34.62 |
| 20 · Settled | 0.0215 | 3.871 | 39.84 |

![Frame 00. Flat teal and orange panels hover above the floor, with eight gold stitch guides spanning the gap.](n2-frame-00.png)

![Frame 04. The joined edge lifts into a ridge and the teal panel doubles back beneath it.](n2-frame-04.png)

![Frame 20. The panels lie near the floor with teal visible past the gold seam. The side profile marks a 39.84 mm fold.](n2-frame-20.png)

The rerun reproduces the baseline geometry to within 0.001 mm across the sampled frames. By frame 20 the stitch gap is below the 1 mm fixture limit, and the lowest vertex over all substeps stays 3.142 mm above the floor. The teal panel still doubles back under the orange panel. Its backtrack peaks at 40.85 mm on frame 06 and remains 39.84 mm at frame 20. Forced NumPy (BLAS) also passes the fixture and retains the fold, with a final 0.0331 mm maximum stitch gap, 3.219 mm minimum clearance over all substeps and 39.90 mm final backtrack.

## 2026-12-13 · N4 avatar drape through AC9 Simulate

AC9 0.6.1 (`32044aa`) ran the same `ac9_cloth_sim.update_3d` operator as the Simulate button in Blender 5.3.0 (build `02f0899d78e3`) on macOS 15.7.7 ARM64. NeDO 1.6.2 used the native C99, Accelerate BLAS and GCD backend. The script added the [bundled CC0 mannequin](../../ac9_cloth_sim/avatar_LICENSE.txt) in its default pose and set it as the Body. Teal is the front panel and rust is the back panel.

### Placed · frame 0

![Front and right-side views of the flat teal and rust panels placed around the mannequin with open shoulder and side seams.](n4-placed.png)

### Sewing · frame 4

![Matching front and right-side views as the shoulder and side seams draw the panels together.](n4-sewing.png)

### Settled · frame 158

![Matching views of the sewn top at the end of the final settling stage.](n4-settled.png)

![Close-up of the settled shoulder on the +X side where the teal front and rust back meet.](n4-seam.png)

[Watch the front and side playback (MP4)](n4-playback.mp4). The 7.4-second preview holds the placed and final shapes briefly. It plays the first 12 sewing steps at one-sixth speed and the rest at half speed.

The 22 stitch pairs draw the panels together over the shoulders and around the torso. The largest gap drops from 393.43 mm at placement to 72.95 mm at frame 4, 0.370 mm at the end of sewing, and 0.063 mm at frame 158. Average cloth height drops 24.9 mm from placement. Small spots of the mannequin show through the front panel at the bust in the sewing and settled views. The settled top still shows facets and raised shoulder tips. The close-up shows the two panels meeting along the stitched shoulder edge.

### Setup for comparison

- **Garment.** Synthetic sleeveless top with a front and back joined at both shoulders and both sides. Cotton Jersey (125.5 g/m²), 28 mm target particle distance, 431 vertices and 720 triangles. The floor is enabled. The Body uses a Blender Collapse Decimate modifier at ratio 0.10 for collision, giving 2,509 faces before AC9's arm filtering. The renders show the full-resolution mannequin. The sewing, gravity drape and final closing stages run for 50, 72 and 36 frames with four substeps and six iterations per frame. The stitch stiffness ramps up over the first 20 sewing frames.
- **Pattern.** In millimeters, the front outline runs from the right hem toward the center neck through `(216, 0), (188, 155), (133, 217), (132, 301), (169, 405), (87, 405), (74, 378), (55, 355), (30, 340), (0, 334)`. Mirror the first nine points across X = 0 and append them in reverse order. For the back, replace the final four points on this half with `(74, 393), (55, 383), (30, 379), (0, 378)` before mirroring, then offset the whole back pattern by 490 mm along layout X. Stitch the hem-to-underarm edges and the 82 mm shoulder edges to their opposites on the other panel.
- **Placement.** Set the front layout anchor `(0, 405)` at world `(0, -70, 1430)` mm, and the back anchor `(490, 405)` at `(0, 20, 1430)` mm. Front pattern X points along world +X and back pattern X along −X. Pattern +Y points up, tilted 22° toward +Y for the front and −Y for the back.
- **Cameras.** Both Blender orthographic cameras aim at `(0, −0.05, 1.29)` m with 0.82 m scale. The front camera sits at offset `(0, −3, 0)` m and the +X side camera at `(3, −0.55, 0.14)` m. The seam camera aims at `(0.128, −0.029, 1.358)` m from offset `(0.65, −0.71, 1.25)` m at 0.27 m scale. All use world Z as up. The Workbench renders use the solver's world-space vertices and triangle order. The close-up uses the same final mesh as the settled still.

## 2026-12-14 · N4 shirt at four mesh densities

![Four front views of the fitted shirt. Smaller triangles reveal more hem folds and bunching around the two spots where the mannequin shows through.](density-front.png)

At 14 mm the shoulders sit flatter and the hem develops deeper folds. At 6 mm the front bunches upward. All four runs started from the fitted N4 shirt and continued for 68 frames.

[Watch the synchronized turntable](density-turntable.mp4) · [Compare wireframes and test settings](density.md) · [Inspect all four meshes in Blender](density-inspect.blend)

## 2026-12-14 · Full mannequin and 1,982-triangle shirt

![Two views of the same shirt. The mannequin pokes through the chest in the earlier run on the left. The new run on the right covers both spots.](shirt-2k.png)

The earlier shirt crossed the mannequin before sewing started. The new run starts clear, pulls the seams together more gently and uses the full body, including the arms. All 159 saved positions were clear of the mannequin. The shoulder tips still lift slightly.

[Watch sewing and the turntable](shirt-2k.mp4) · [Scrub the result in Blender](shirt-2k.blend) · [Read the measurements and setup](shirt-2k.md)

### Shoulder fit

![The original raised seam tip, the same cut after more time under gravity, and a shorter sloped shoulder seam on a separate test pattern.](shoulder-settled.png)

The first two columns use the same pattern. By frame 422 the outer shoulder stitches sat 3–6 mm from the body, down from 16–17 mm. The third column changes the pattern. [Watch the original cut relax](shoulder-settling.mp4) · [See the flat pattern change](shoulder-cut.png) · [Get the matching input for original AC9](shirt-2k-input.blend)

## 2026-12-14 · AC9 tutorial T-shirt

[Open the Blender file](ac9-tutorial-shirt.blend) · [See three angles](ac9-tutorial-views.png) · [Check the pattern and benchmark](ac9-tutorial.md)

![AC9's original tutorial screenshot on the left and the NeDO reconstruction on the right. The shoulder tips follow the mannequin and the two hems sit at nearly the same height.](ac9-tutorial-compare.png)

The revised cut drops each shoulder tip 41 mm and joins it to a short sleeve. The earlier shoulder points have softened. The reconstructed shirt has fewer wrinkles around the waist and a pale blue neck band to make its edge easy to follow. Both the 181-sample reference and 125-sample preview cleared the full mannequin at every saved position.

## 2026-12-14 · N7 Live grab and side seam

AC9 0.6.1 (`6b33665`) ran in Blender 5.3.0 (build `02f0899d78e3`) on macOS 15.7.7 ARM64 with NeDO 1.6.2 and the native C99, Accelerate BLAS and GCD backend. The run reused the N4 synthetic top, settings and bundled CC0 mannequin. AC9 Simulate reproduced the N4 settled coordinates, and Live started from that displayed shape with gravity on.

[Watch the 8.9-second Live interaction (MP4)](n7-live.mp4). Scripted Blender input turned off the +X side seam, Ctrl-grabbed the teal front hem, dragged it up and away, then released it. Once the hem settled, the script turned the seam back on. Blender Workbench rendered the completed Live preview meshes, with teal for the front and rust for the back. The clip samples those meshes and holds briefly on the grab and release.

![Six steps, each with a front view and +X seam close-up. The teal hem lifts and separates from the rust panel during the drag, falls after release, and meets the back panel again after the seam is turned on.](n7-live-contact.png)

The grab moved the patch by 161 mm. At the end of the drag, the widest of the seven stitch pairs along the disabled side seam was 45.8 mm apart. The hem crumpled briefly after release. After the seam was enabled and the cloth settled, the widest gap along that seam was 0.27 mm at Live frame 196. Stop kept that frame as the editable garment.

![Matching front and +X side renders of the N4 settled drape and the N7 garment after re-sewing. The right side of the teal hem flares less in N7, while small areas of the mannequin remain visible at the bust.](n7-n4-comparison.png)

The comparison pairs the original N4 frame 158 with N7 frame 196 using the same front and +X side cameras. The teal hem flares less on the +X side after the Live run, and the side seam closes again. Two small spots of the mannequin still show through at the bust. Raised shoulder tips and some faceting also remain visible.

## 2026-12-14 · N10 installed full-mannequin drape

The default visual regression now starts with the [17 mm two-panel shirt fixture](../../ac9_cloth_sim/tests/test_nedo_shirt.py) and runs **Simulate** from the installed AC9 0.6.1 and NeDO 1.6.2 ZIPs. The checked AC9 ZIP has SHA-256 `9fb30a4d346ce7e7ece64298c447d9f2afdf7cbe0bce6a5e512c955ab7632e54`. The captures use Blender 5.3.0 (`02f0899d78e3`) on macOS 15.7.7 ARM64 with NeDO's native C99, Accelerate BLAS and GCD backend.

The 1,982 cloth triangles and 34 stitch pairs start on two flat panels around all 13,380 mannequin vertices, including both arms. The mannequin has no Decimate modifier. AC9 checks for crossings before sewing and eases the zero-gravity stitch ramp in gradually. It reuses the combined body mesh within each stationary frame. The front and back get their color in Blender Workbench, using the saved solver triangles directly.

![Front views of the first gravity frame and the final drape. The teal shirt drops at the hem and softens below the bust.](n10-shirt-front.png)

![Side views at flat placement, the first gravity frame and the final drape. The panels close around the torso and settle along its side.](n10-shirt-side.png)

![Back views of the first gravity frame and the final drape. The rust back falls from the shoulders and narrows at the hem.](n10-shirt-back.png)

![Matched shoulder close-ups at the first gravity frame and the final drape. The joined teal and rust panels lift slightly at the shoulder tip.](n10-shirt-seam.png)

[Watch the 6.9-second drape (MP4)](n10-shirt-drape.mp4) · [Repeat the installed check](shirt-2k.md#repeat-the-installed-check) · [See the historical N4 drape](n4-settled.png)

Blender's triangle overlap check found **0 intersections across all 159 saved positions**, matching the updated [shirt-2k comparison](shirt-2k.md). The widest stitch gap was 0.234 mm at the end of sewing, opened briefly to 5.236 mm on the first gravity frame, and closed to **0.056 mm** by frame 158. The final views show continuous fabric over the chest and closed seams. The shoulder tips still lift slightly, and some faceting remains. The overlap counts cover the saved poses and the cloth-to-body contact only.

The native result also passed in Blender 5.2.2 LTS (`d13f752e3b9c`) on the same Mac with 0 intersections and a 0.056 mm final gap. NumPy passed the cloth fixtures. The supplemental full-shirt NumPy run was stopped before it saved a result. Windows and Linux were outside this visual checkpoint. The [six-piece tutorial reconstruction](ac9-tutorial.md) tests NeDO from a pre-fitted wrap and keeps its own reference and preview schedules.
