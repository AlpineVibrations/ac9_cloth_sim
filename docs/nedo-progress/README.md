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
