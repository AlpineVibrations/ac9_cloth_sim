# Replace AC9's cloth solver with NeDO

**Plan for `nedo-solver` · 2026-12-13.** AC9 keeps pattern editing, placement, garment ownership and results. The enabled [NeDO Neural Physics extension](https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2) (`nedo_sim`) supplies all cloth simulation inside Blender. Ship one AC9 extension for macOS ARM64, Windows x64 and Linux x64. Remove the Newton/Warp runtime, its installer, and solver selection. NeDO's native CPU and NumPy execution paths both run the same solver.

Start with Blender 5.3 on Apple Silicon. Retain AC9's Blender 5.2 minimum if the installed-package checks pass there. Keep NeDO separately installed so it owns its native wheels, weights and updates. Validate the API against 1.6.2 before accepting another version.

## What worked on this Mac

In an isolated, offline Blender 5.3.0 profile, the [1.6.2 macOS ARM64 ZIP](https://github.com/Ni-zav/nedo-blender/releases/download/v1.6.2/nedo_sim-1.6.2-macos-arm64.zip) matched the release checksums. The enabled extension loaded its Accelerate backend. AC9 at `e77ffff` passed six `test_prepare_contracts.PreparePlans` tests and five `test_result_contract` tests with NeDO enabled.

Two temporary probes used `core.prepare_plan.assemble` to build two panels with 128 vertices, 196 triangles and eight stitches across a 20 mm gap. Both ran 20 frames above a flat collider. The numbers below are millimeters.

| NeDO entry point | Backend | Largest final stitch gap | Lowest sampled vertex above floor |
| --- | --- | ---: | ---: |
| Blender `SimulationSession`, loose edges | Native | 0.0215 | 3.658 |
| Blender `SimulationSession`, loose edges | NumPy | 0.0310 | 3.653 |
| Extension `NedoSolver` and `ColliderManager`, explicit stitches | Native | 0.0215 | 3.142 |
| Extension `NedoSolver` and `ColliderManager`, explicit stitches | NumPy | 0.0331 | 3.219 |

The session probe sampled each frame and also exercised asynchronous stepping, cancellation and reset. The explicit model probe sampled each substep and left the source mesh unchanged. It kept the flat rest shape and the placed starting coordinates separate. These probes bypassed AC9's simulation operator. Full garments, interactive tools, packaging and other platforms still need validation.

**Reproduce the fixture in N2.** Each panel is an 8 × 8 grid with 20 mm spacing, split along each cell's lower-left to upper-right diagonal. Start the panels at X = 0 and 160 mm, both at Z = 100 mm. Stitch facing vertices by row. Use a floor at Z = 0, 30 fps, six substeps, six iterations, stitch stiffness 100, self-collision and joint body DAT enabled. Set the extension's Blender cotton values explicitly (`tri_ke=12`, `tri_ka=24`, `cloth_friction=0.65`). The Python core defaults differ. With those defaults the NumPy run still closed the seam but averaged 11.17 mm above the floor at frame 20, missing the 10 mm settling check. Compare physical tolerances across backends.

The [NeDO progress gallery](nedo-progress/README.md) shows the N2 fixture before sewing, at floor contact and after settling. At frame 20, the native stitch gap is 0.0215 mm and the teal panel still folds 39.84 mm back past its stitched edge.

## Integration boundary

Use the [installed extension's Python modules](https://github.com/Ni-zav/nedo-blender/tree/v1.6.2/nedo_sim) through one AC9 adapter. The stock [session](https://github.com/Ni-zav/nedo-blender/blob/v1.6.2/nedo_sim/bridge/session.py) discovers every NeDO object in the scene and writes preview data back to meshes. AC9 needs to control which garment changes, preserve flat dimensions after a hand edit and own undo and cache writes. Give each AC9 run its own NeDO model, state and collider manager. Keep the user's NeDO session, timeline, roles and modifiers untouched.

Install the platform or NumPy ZIP from the [NeDO 1.6.2 release](https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2) using **Preferences → Get Extensions → Install from Disk**. In **Preferences → Add-ons**, turn off **Enabled Only** if needed and enable **NeDO Neural Physics**. AC9 looks for the enabled extension in any Blender extension repository when starting a simulation. Drafting is available before NeDO is installed. [Blender's extension installation guide](https://docs.blender.org/manual/en/5.2/editors/preferences/extensions.html)

| AC9 data | Transfer to NeDO |
| --- | --- |
| `core/prepare_plan.py` → `MeshArrays` | Preserve piece names, offsets, triangle winding, face ownership and vertex order. Embed flat pattern XY in 3D at Z = 0 for `core.build_cloth_model`. Supply placed or visible coordinates to `NedoSolver.create_state(initial_positions=…)`. Test a stretched or curved start. |
| Coordinates | Convert AC9 millimeters to meters once. Use `bridge.blender_to_nedo` for world Z-up → Y-up and `nedo_to_blender` for the inverse. Evaluated Blender collider coordinates are already in meters under AC9's convention. Respect object transforms on read and write. |
| Stitch pairs | Use one indexed cloth model across panels. Encode each active pair `(i, j)` as `(i, j, j)` with ratio zero, matching the [Blender mesh bridge](https://github.com/Ni-zav/nedo-blender/blob/v1.6.2/nedo_sim/bridge/blender_mesh.py). Keep seam IDs and disabled pairs in AC9. Refresh contact exclusions when the active set changes. No loose edges on the displayed garment. |
| Fabric and controls | Convert g/m² to kg/m². Calibrate stretch, area and bending against fabric samples. AC9's warp, weft and shear coefficients have different meanings from NeDO's stretch and area fields. Use per-element scales, hard pins and attachment targets where applicable. |
| Body and obstacles | Give `bridge.ColliderManager` only AC9's evaluated colliders. Feed contact planes, displacement and previous/current body triangles to `core.SimControl`. Preserve masks, floor, other garments and no-support behavior. |
| Frames and results | Validate finite coordinates, counts and original ordering before publishing. Use AC9's mesh, `result_reference`, `garment_view.fits`, `core/result_names.py` and optional PC2 path. Rebuild from the visible shape when a cache is stale. Ignore old solver checkpoints. |

## N3 stage controls

`presets.build_nedo_stages` takes the effective spec and settings from `prepare_plan.resolve`. Give the stages and the assembled mesh to `nedo.NedoRun`, with the selected body, Collision objects, other garment obstacles, and floor setting. The run samples evaluated geometry on Blender's main thread. Its frame output retains the full AC9 vertex order, including pieces waiting for a later stage. Hard pins use the stage's starting coordinates and arm masks affect only the selected body. With no collision surfaces, the run keeps the zero-gravity stages and exposes `no_support` for reporting.

The material transfer uses NeDO's cotton preset as the reference for AC9 Cotton Poplin. Density is in kg/m². Warp and weft contribute to area stiffness, and their geometric mean combines with shear for the isotropic stretch term. Bending uses elastic rigidity scaled relative to Poplin. Per-piece fabric and interlining affect vertex mass, face stiffness and hinge bending. Stitch delays control when pairs enter the model. NeDO uses one stiffness ramp per stage and zero-length stitch targets. An active seam or fastener still wider than 3 mm before gravity or at the end of a Phase Sim raises an error with the piece names, stage and gap.

## N4 Simulate in Blender

The **Simulate** button and its shortcut start the staged NeDO run. Blender advances one solver frame per modal timer tick. **Stop** and Esc cancel between frames. The placed pieces or previous garment stay on screen while the run advances. AC9 publishes the final mesh only after all stages succeed. Cancellation, a solver error, a deleted input or a file change releases the active run and discards its unpublished output.

AC9 samples the chosen body and Collision objects on Blender's main thread. It reads other AC9 garments at their displayed shape and keeps their caches intact.

Run [the N4 Blender test](../ac9_cloth_sim/tests/test_nedo_simulate.py) in a disposable profile. It invokes the operator behind the actual Simulate and Stop buttons with two 140 mm panels on a synthetic shoulder collider. Blender 5.3.0 on macOS ARM64 with NeDO 1.6.2 closed the 20 mm gap to 0.007 mm on the native backend and 0.009 mm on NumPy. The cloth dropped by an average of about 64 mm and cleared the floor by more than 1.9 mm on both backends. The modal test checks that cancellation, solver failure, deletion, file load and unregister leave no active run or unpublished result. A process-launch audit and a second NeDO cloth object check solver and scene isolation.

## N5 Edit and reopen results

Simulate and Continue start from the garment on screen, including a playing frame or a frame baked with **Fix This Frame**. NeDO initializes fresh state from those coordinates and the flat pattern. If the result index is missing or disagrees with the editable mesh, AC9 reads the piece layout from the mesh. **Back to Adjusted Shape** restores placement, and **To AC9 Cloth Retopo** exports the displayed shape with its flat layout and closed stitches.

With **Keep Simulate Frames**, AC9 attaches the job's PC2 to the garment, sets the timeline to its sample range, and stores the final shape in the editable base mesh. With the option off, Simulate keeps the current timeline. Saving copies the result beside the `.blend` when it lives elsewhere. Moving the `.blend` with its `AC9_ClothSim_jobs` folder keeps playback available. Opening the `.blend` alone keeps the last editable shape. Undo and redo restore the scene and its result references. Playback requires the referenced cache files.

[The N5 Blender test](../ac9_cloth_sim/tests/test_nedo_results.py) exercises the result workflow in a disposable GUI profile, including a saved garment with a Newton checkpoint, stale and missing results, and cancellation with and without valid frames.

## N6 Phase Sim, Local Sim and garment controls

Phase Sim continues from the displayed frame of a matching NeDO run at that frame's place in the plan. Velocity and contact history start fresh. A resumed run starts a new cache at the displayed frame. The first frame starts from placement, and a completed plan or a result with no matching cache goes on from the shown shape with the Continue stages.

Local Sim advances only the selected pieces and constraints between them. Set Gravity before starting. Stop or Esc keeps the latest valid frame. The result goes into the adjusted pieces when starting from placement, or into the garment when its mesh layout still matches. In the latter case the other pieces keep the coordinates shown when the run started. Local Sim keeps the last shape only.

| Control | NeDO mapping and remaining work |
| --- | --- |
| Freeze and stage holds | Hard pins keep their stage-start coordinates. Freeze persists across stages. Freeze Garment While Sewing holds the carried pieces while newly added pieces sew, then releases the stage hold. The optimizer restarts its learned update history each frame with pins to prevent unstable steps while keeping physical velocities and contacts. |
| Mirror pairs | AC9 supplies mirrored placement, including the flat pattern and face winding. Local Sim may solve a selected side independently. Continuous mirror symmetry is refused before stepping. A parity implementation needs symmetry-aware contacts and seams, including cross-panel stitches and frozen vertices. |
| Layer order | A nonzero Layer or a custom layer-order rule is refused. Equal-layer contact uses NeDO self-collision. Parity requires a directional contact rule that handles shared seam neighborhoods. |
| Folds | A constant angle on a meshed internal line sets signed NeDO rest hinges and crease stiffness while retaining the flat membrane. Seam folds, variable profiles, tapers, fold-specific stage drives and one-layer bindings are refused. Seam folds need a hinge across paired seam edges. The other variants need separately tested hinge schedules or surface bindings. |
| Elastic and ease | Elastic shortens triangle rest along the piece or line direction and applies the AC9 stiffness and onset schedule. Ease varies along notch segments and tapers to the flat rest shape by distance from the seam. Both feed NeDO's face rest matrices and leave the editable pattern flat. |
| Tacks, buttons and zippers | Tacks, fastened buttons and closed zipper teeth share NeDO's point stitch constraints. NeDO deduplicates matching vertex pairs. AC9 decides which stage holds each fastener and which teeth are closed. |
| Body tape attachments | Enabled attachments on the simulated pieces are refused even in files from before the tool was hidden. The existing control slides along a tape with a capped pull per unit length. Parity needs a moving nearest-point target and a capped, length-weighted force. |

[The N6 Blender operator test](../ac9_cloth_sim/tests/test_nedo_garment_controls.py) covers Phase and Local Sim plus supported fasteners and preflight refusals. On macOS ARM64 with Blender 5.3.0 and NeDO 1.6.2, native and NumPy both pulled the tack, fastened button and closed zipper tooth below a 3 mm gap. [The NeDO cloth tests](../ac9_cloth_sim/tests/test_nedo_cloth.py) measured the elastic swatch's 20 mm edges at 18 mm along the elastic and 20 mm across it on both backends.

## N7 Live interaction

Select **Live** alongside **Simulate** to start from the displayed garment or the adjusted pieces. Ctrl-drag a patch in the 3D viewport and release the mouse to let it settle. Toggle **Gravity**, switch seams **On** or **Off**, change **Freeze**, or change the signed angle of a meshed internal crease while Live runs. These edits take effect between frames. Seam, fold and pin changes rebuild NeDO's constraints and contact neighborhoods from the last shape. Compatible velocities carry over. A shared stitch stays active as long as one seam still owns it.

**Stop** or Esc makes the latest complete frame the editable garment. **Keep Simulate Frames** also keeps the completed frames for playback. Restart uses the frame on screen and initializes fresh solver history. The shaded preview leaves the source mesh untouched. Saving, opening another file, changing scenes, or disabling the add-on discards the preview and restores the source display.

Seam paths, seam folds and advanced folds retain the N6 limitations. With experimental Ease enabled, change seam states before starting Live so the rest shape can be recalculated. Run [the N7 GUI test](../ac9_cloth_sim/tests/test_nedo_live.py) with simulated mouse input on native and NumPy. It checks grab and release, shared seam toggles, folds, gravity, cached-frame restart, stopping during a step, saving, file load and teardown.

## N8 Remove the external solver

AC9 registers and places pieces without a simulation extension. **Band on Edge** uses Blender's surface queries and NumPy to extend a band from its partners' sewn edge. It also works on flat pieces without a body. **Back to Adjusted Shape** restores the original placement. Simulate, Phase, Local Sim and Live use the enabled NeDO extension in Blender. Old result folders can still supply the displayed shape and cached frames.

In a clean Blender profile, run [the Band on Edge test](../ac9_cloth_sim/tests/test_band_on_edge.py) and [the NeDO preflight test](../ac9_cloth_sim/tests/test_nedo.py). The first checks placement, restoration and process isolation with only AC9 registered. The second checks registration and simulation with NeDO installed separately. Use the modal Simulate, results and Live tests to verify teardown and old-result recovery. N9 covers the ZIP and publication workflows.

## N9 Package AC9 and NeDO separately

Blender builds one versioned `ac9_cloth_sim-<version>.zip` from the `ac9_cloth_sim/` source directory for all three platforms. The archive has a root-level Blender manifest and contains no Python wheels or solver binaries. Install that ZIP in Blender first, then install and enable NeDO 1.6.2 from its separate release for simulation.

The release workflow checks the manifest and ZIP, installs AC9 into a temporary offline Blender profile and generates a catalog with one AC9 entry. The publication workflow requires an exact reviewed artifact and retains the published catalog and asset history until the next approved release. [Release procedure](../ac9_cloth_sim/tools/PUBLISHING.md)

## CLT work order

Paths are relative to `ac9_cloth_sim/` unless otherwise indicated. Each task includes its own tests. Use a temporary Blender profile and load AC9 from source through N8. N4 is the first end-to-end milestone. From that point, disable every legacy launch path, including automatic preloading. Give a clear message for controls still being ported. Use installed AC9 ZIPs for N9 and N10.

The repository layout check allows the four CLT Markdown files in `tasks/`. Refresh the bundled guidance hashes when changing covered files.

| Task | Requires | Work and acceptance |
| --- | --- | --- |
| N1 · Find NeDO | — | Discover the enabled `nedo_sim` by its actual extension namespace. Read its manifest and check required exports, packaged weights and backend status. Test different repository names, disabled, missing and incompatible installations. Keep drafting usable and explain how to enable NeDO before starting a solve. |
| N2 · Build cloth | N1 | Implement the array transfer above with `core.load_weights`, `LearnedOptimizer` and the extension's solver. Automate the two-panel fixture on native and forced NumPy. Require finite data, unchanged source mesh, final maximum gap < 1 mm, mean height < 10 mm and no floor crossing beyond 0.01 mm. Test a single unsewn panel, disabled seams, nonidentity transforms and a mesh above 2,048 vertices to catch reordering. |
| N3 · Sew and drape | N2 | Translate `core/recipe.py`, `core/fabric.py` and `core/presets.py` into stages, materials, pins and collisions. Verify zero-gravity sewing before gravity, a pinned swatch, cloth on an avatar, moving obstacles, self-contact and the no-support case. Report stalled seams and invalid starts. |
| N4 · Run Simulate | N3 | Switch `dress.AC9_OT_SimDress` to the NeDO run. Replace process launch and file polling with cancellable steps. Keep Blender and BVH calls on the main thread. Only pass owned numeric data to background work. Handle stop, error, object deletion, file load and unregister. Prove a real AC9 Simulate press sews and drapes a synthetic garment on this Mac without spawning a solver or touching another NeDO object. |
| N5 · Keep results editable | N4 | Preserve UVs, materials, selection, piece IDs, garment ownership, Keep Frames, archive and export. Test save/reopen, Continue, Reset, editing a frame, missing cache, cancel before/after a valid frame and undo/redo. Maintain `undo_guard` and the shape-source and result contracts. Cover opening an existing garment without resuming Newton. |
| N6 · Restore garment controls | N5 | Exercise Phase and Local Sim, held/frozen pieces, mirror pairs, layers, folds, easing, elastic, tacks, buttons, zippers and attachments. Map each feature to a NeDO constraint or AC9 stage and test it. Flag any unresolved behavior before a run and track it for resolution before declaring parity. Never silently drop a constraint. |
| N7 · Restore Live interaction | N6 | Handle grab, release, changes to seams, folds and gravity, stop and restart from the displayed shape. Rebuild topology-dependent state when needed. Test repeated starts, cancellation mid-step and switching files. No stale frame, timer, worker or mesh write after teardown. |
| N8 · Remove the old runtime | N7 | Remove Newton, Warp, CUDA checks, `nvidia-smi`, patched kernels, resident and prepared workers, preloading, runtime repair, obsolete preferences and solver-specific tests. Audit `_addon.py`, `distribution.py`, `build_ahead.py`, `live_resume.py` and `place_lay.py`. Replace the Warp lay helper. Keep shared geometry such as `arm_mask`, `mesh_weld` and `rigid_fit`. Exercise placement, registration and simulation without any legacy package. |
| N9 · Build one AC9 ZIP | N8 | Update `blender_manifest.toml`, `tools/`, repository `.github/release_scope.json`, release and publication workflows, package tests, catalog and notices. Retire the full/main/runtime split and Windows wheel downloads. Validate one AC9 ZIP with no solver binaries and a separately installed NeDO. Keep publication approval checks intact. |
| N10 · Verify and document | N9 | Run the matrix below. Update English and Japanese installation, troubleshooting, UI labels, README files, developer guidance, release notes and bundled LLM guidance and hashes. Describe supported versions and measured limitations. Record results by OS, Blender build, NeDO version and backend. |

## Release checks

1. **macOS ARM64, Blender 5.3** — Use a clean profile and the actual ZIPs. Check AC9 alone, then enable NeDO and repeat N2–N7. Inspect an avatar garment in the viewport, including seam closure, intersections, material response and responsiveness at ordinary particle distances. Capture frame times and peak memory for the same garment on each backend.
2. **Windows x64 and Linux x64** — Repeat the installation and automated garment checks with each platform's NeDO build, without NVIDIA prerequisites. Include a NumPy-only run. Run the same checks on Blender 5.2 before keeping the current minimum. Report untested configurations explicitly.
3. **Repository checks** — Keep preparation, placement, result, shape-source, saved-name, undo, i18n and release tests passing. Replace GPU-specific assertions with checks that the installed package has no legacy dependencies or worker startup. Keep the add-on ZIP rooted at `ac9_cloth_sim/`.

## Release verification

The local checks on 2026-12-14 used the AC9 0.6.1 ZIP from N9 (source revision `40b7278`), locally rebuilt AC9 0.6.1 ZIPs, and the published NeDO 1.6.2 platform and NumPy ZIPs. Every install used a separate offline Blender profile. The shoulder smoke called the operator behind **Simulate** on two 140 mm panels and a synthetic collider. The operator tests audited process launches and checked that the independent NeDO cloth stayed unchanged.

| OS and Blender build | AC9 alone | NeDO 1.6.2 native | NeDO 1.6.2 NumPy |
| --- | --- | --- | --- |
| macOS 15.7.7 ARM64, Blender 5.3.0 `02f0899d78e3` | Install, Band on Edge and restore passed | Background and foreground Simulate, editable results, Phase and Local Sim controls, and Live passed using C99 with Accelerate BLAS and GCD. | The same checks passed using the standalone NumPy ZIP and NumPy (BLAS). |
| macOS ARM64, Blender 5.2.0 minimum | Pending | Pending | Pending |
| Windows x64, Blender 5.2 and 5.3 | Pending | Pending | Pending |
| Linux x64, Blender 5.2 and 5.3 | Pending | Pending | Pending |

| Shoulder smoke metric | Native | NumPy |
| --- | ---: | ---: |
| Widest gap at placement | 20.000 mm | 20.000 mm |
| Widest gap after sewing | 0.004 mm | 0.003 mm |
| Widest gap after draping | 0.007 mm | 0.009 mm |
| Mean cloth drop | 63.87 mm | 64.59 mm |
| Lowest point above the floor | 1.94 mm | 1.94 mm |

The smoke uses `test_band_on_edge.py` and the background case of `test_nedo_simulate.py`. Run each through the installed `bl_ext.user_default.ac9_cloth_sim` package in a clean profile. For the NumPy check, install `nedo_sim-1.6.2-numpy.zip` in that profile and verify the backend recorded in the job result. The platform ZIP can automatically fall back to NumPy, so a successful simulation alone does not identify the backend.

For the foreground checks, preinstall and enable both extensions in each offline profile. Wait for the 3D region to be ready, then invoke the installed operator from that window and region. After an initial timeout, the single native foreground probe received a modal timer event about 57 ms after starting the timer and completed all 100 frames. The wider foreground scenarios exercised Stop and Esc, file changes, save and reopen, frame editing and playback, and Live drag, release, and seam edits.

The cloth suite passed, including directional elastic and creases, staged sewing without gravity, and body support and collision masks with the bundled avatar collider. Blender's extension validation, local ZIP build and CRC check, release scope, result contract, Japanese UI audit, and the Docusaurus build and bilingual installation-entry checks passed.

### Avatar viewport and performance

The foreground comparison used the synthetic [N4 sleeveless top](nedo-progress/README.md#2026-12-13--n4-avatar-drape-through-ac9-simulate) at 17 mm particle distance (1,982 triangles). It used a 0.10 Decimate collision proxy and the full-resolution bundled mannequin for the viewport inspection and final intersection count.

The native from-placement run finished 50 sewing, 72 draping, and 36 settling steps with four substeps and six iterations per frame. The maximum seam gap fell from 393.43 mm to 0.096 mm. Median and 95th-percentile step times were 140.49 ms and 797.37 ms, with 1,144 MiB peak memory. The NumPy run advanced from placement, taking 14.67 s for the first step and 12.46 s for step 20, then was stopped for the matched Live comparison. A shortened 24 mm setup was also rejected before gravity with a 53.7 mm seam gap. The full NumPy from-placement run for this avatar fixture remains unverified.

For the matched test, each backend opened a copy of the same settled garment and completed 12 Live steps before **Stop** kept the new shape. Timings measure NeDO frame steps and exclude viewport drawing. Peak memory is the macOS process footprint from `/usr/bin/time -l`.

| Settled-start test | Native | NumPy |
| --- | ---: | ---: |
| Median step time | 128.68 ms | 1,027.13 ms |
| Longest step | 142.31 ms | 1,602.96 ms |
| Peak memory | 1,031 MiB | 1,030 MiB |
| Widest final seam gap | 0.507 mm | 0.498 mm |
| Final garment triangles intersecting the full body | 17 | 17 |

Front and side viewport inspection showed similar drape on both backends. The shoulder and side seams stayed joined, with a raised shoulder tip, a flared hem, and two visible spots where the bust clipped through the cloth. The elastic and crease fixtures passed on both backends. These measurements apply to this top and collision proxy.

### Result archive regression check

Run `python3 -m unittest discover -s ac9_cloth_sim/tests -p 'test_archive_release.py'` to check NeDO result persistence without Blender. The suite verifies that saving copies the current accepted result, that the saved files survive removal of the working copy, and that an archive failure keeps the accepted result available for a retry. The Blender results test above also checks relinking and playback after reopening a project.
