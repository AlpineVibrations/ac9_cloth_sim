# NeDO cloth progress

The [migration plan](../nedo_solver.md) tracks the implementation. This gallery keeps the Blender captures in order so you can compare the results as the solver changes.

| Checkpoint | What to look for |
| --- | --- |
| N2 | The two panel edges meet without an unwanted fold. |
| N4 | AC9 sews and drapes a garment on the avatar. |
| N7 | Live grab, release and seam edits move the cloth as expected. |
| N10 | The installed add-ons reproduce the garment and its details. |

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

## 2026-12-14 · N7 Live grab and side seam

AC9 0.6.1 (`6b33665`) ran in Blender 5.3.0 (build `02f0899d78e3`) on macOS 15.7.7 ARM64 with NeDO 1.6.2 and the native C99, Accelerate BLAS and GCD backend. The run reused the N4 synthetic top, settings and bundled CC0 mannequin. AC9 Simulate reproduced the N4 settled coordinates, and Live started from that displayed shape with gravity on.

[Watch the 8.9-second Live interaction (MP4)](n7-live.mp4). Scripted Blender input turned off the +X side seam, Ctrl-grabbed the teal front hem, dragged it up and away, then released it. Once the hem settled, the script turned the seam back on. Blender Workbench rendered the completed Live preview meshes, with teal for the front and rust for the back. The clip samples those meshes and holds briefly on the grab and release.

![Six steps, each with a front view and +X seam close-up. The teal hem lifts and separates from the rust panel during the drag, falls after release, and meets the back panel again after the seam is turned on.](n7-live-contact.png)

The grab moved the patch by 161 mm. At the end of the drag, the widest of the seven stitch pairs along the disabled side seam was 45.8 mm apart. The hem crumpled briefly after release. After the seam was enabled and the cloth settled, the widest gap along that seam was 0.27 mm at Live frame 196. Stop kept that frame as the editable garment.

![Matching front and +X side renders of the N4 settled drape and the N7 garment after re-sewing. The right side of the teal hem flares less in N7, while small areas of the mannequin remain visible at the bust.](n7-n4-comparison.png)

The comparison pairs the original N4 frame 158 with N7 frame 196 using the same front and +X side cameras. The teal hem flares less on the +X side after the Live run, and the side seam closes again. Two small spots of the mannequin still show through at the bust. Raised shoulder tips and some faceting also remain visible.
