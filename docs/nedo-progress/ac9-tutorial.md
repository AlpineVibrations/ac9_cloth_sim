# AC9 tutorial T-shirt

[Open the Blender 5.3 file](ac9-tutorial-shirt.blend) · [Compare with the AC9 screenshot](ac9-tutorial-compare.png) · [Return to the gallery](README.md)

![Front, three-quarter and back views of the off-white tee with a pale blue rib band on the bundled AC9 mannequin.](ac9-tutorial-views.png)

## Inspect the fit

The file opens on **frame 181**. Scrub back to frame 1 for the initial wrap. At frame 7 the neck bands release. Frame 121 begins the final seam tightening. Playback uses Blender shape keys and needs no add-on, external job folder or NVIDIA hardware.

In the Outliner, show **03 Flat pattern** and press **Home** with the pointer over the viewport. The six flat pieces sit to the right of the mannequin. Each has its cut dimensions in Custom Properties. The fitted shirt has vertex groups for each piece and seam. Disable its three display modifiers to inspect the original 2,312 triangles. The modifiers join the sewn edges, smooth the surface and add a 0.7 mm rim.

## What was reconstructed

The [AC9 walkthrough](../en/first-garment.md) supplies approximate dimensions and [a screenshot of the dressed shirt](../en/img/fg_dressed_3d.png). The original project includes the [mannequin](../../ac9_cloth_sim/avatar.blend). I reconstructed the curves and placement from the illustrated steps. The left side of the comparison is a crop of the guide. The right side is a Blender render of the new simulation. No original Newton simulation ran on this Mac.

| Cut | Size in mm | Detail |
| --- | --- | --- |
| Front and back | 453 × 632 each | Neck width 187, front depth 80, back depth 34 |
| Shoulders | 82 across, 41 down | Tips 51 inward from each side, underarms 237 below the top |
| Two sleeves | 307 × 162 each | Rounded caps, 278 mm cuffs |
| Two neck bands | 235 × 13 each | Each spans one side from center front to center back |

The sloped shoulders flow into the sleeves without the raised points seen on the [earlier sleeveless top](shirt-2k.md#shoulder-fit). The reconstructed waist hangs straighter and has fewer diagonal folds. The blue tint distinguishes the neck bands from the white body.

The [benchmark](tutorial_tee.py) sends six triangulated pieces, 128 stitch pairs on 16 seams and their flat rest coordinates to AC9's `NedoRun`. The pieces start wrapped around the A-pose with corresponding edges together. This isolates drape and collision behavior. It bypasses the interactive pattern editor, automatic placement and sewing from separated panels. The [two-panel operator test](../../ac9_cloth_sim/tests/test_nedo_shirt.py) covers that separate Simulate workflow. Editing the flat display objects in the review file does not regenerate the simulation.

## Original performance checkpoint on Apple Silicon

The [current build](../nedo-performance/README.md) adds Preview to AC9 Run and handles native contact-buffer overflow. Repeating the benchmark now uses the same Preview scheduling function as the add-on. The figures below document the earlier bakes.

Blender 5.3.0 ran NeDO 1.6.2 with the native C99, Accelerate BLAS and GCD backend. Both modes used all 13,380 mannequin vertices, including the arms, plus the floor and cloth self-collision. Each used 60 fps and six iterations per substep. The table shows one paired run in a single background Blender process, reference first. The timer sums solver frame calls only. It excludes setup, verification, file I/O and rendering.

| Stage or check | Reference | Preview |
| --- | ---: | ---: |
| Hold neck bands, no gravity, 8 substeps | 6 frames | 6 frames |
| Drape under gravity | 114 frames × 4 substeps | 86 frames × 2 substeps |
| Finish seams, 4 substeps | 60 frames | 32 frames |
| Solver time | 32.71 s | 20.27 s |
| Saved positions including placement | 181 | 125 |
| Positions with body intersections | 0 | 0 |
| Widest final stitch gap | 0.095 mm | 0.094 mm |

Preview used **38% less solver time** in that run. It changes both simulated duration and substep count. The median final vertex displacement from the reference was 0.46 mm, the 95th percentile was 2.20 mm and the largest difference was 13.29 mm at the back neck band. Use the reference for judging the collar. These schedules are selected by the benchmark.

The N10 rerun on macOS 15.7.7 ARM64 took **42.55 s** for reference and **36.76 s** for preview, a 13.6% reduction with other Blender jobs running. Its measured gaps and displacements matched the original figures. Reference and preview again had zero full-body intersections across 181 and 125 poses respectively. Both bakes reopened and passed the same overlap check with all display modifiers enabled. The retained reference file also reproduced all 181 positions within 0.00012 mm per coordinate.

The first trial briefly clipped a sleeve and the back hem. The retained runs hold the bands for the first six frames and use a 4 mm body gap during that stage, then 3 mm. Independent Blender triangle overlap tests checked each saved pose against the full mannequin, including the displayed mesh after reopening each bake. These checks cover sampled poses only.

Profiling the opening six frames attributed about 62% of that stage to NeDO's native contact search. A separate trial limited the search to nearby faces. It moved one back-hip vertex by 8.5 mm at rest. Both retained modes keep all collider faces.

## Repeat the test

From the repository root, point `NEDO_ZIP` at the NeDO 1.6.2 package for the host. Use a disposable Blender profile. The following macOS example writes both sets of raw frames to a new temporary directory and [bakes a standalone file](tutorial_scene.py) from the reference.

```sh
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
NEDO_ZIP=/path/to/nedo_sim-1.6.2-macos-arm64.zip
WORK="$(mktemp -d)"
export BLENDER_USER_RESOURCES="$WORK/profile"
"$BLENDER" -b --factory-startup --offline-mode --python-exit-code 1 \
  --python docs/nedo-progress/tutorial_tee.py -- "$NEDO_ZIP" "$WORK/run" --mode both
"$BLENDER" -b --factory-startup --offline-mode --python-exit-code 1 \
  --python docs/nedo-progress/tutorial_scene.py -- "$WORK/run/reference.npz"
```

The output is `$WORK/run/reference.blend`. For a faster iteration use `--mode preview` and pass `preview.npz` to the second command. Each capture includes the positions, timings, seam pairs, flat coordinates and per-sample overlap counts. The exporter reopens the file and checks playback against those positions.
