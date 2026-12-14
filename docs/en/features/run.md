---
title: Set Up and Run Simulation
sidebar_position: 13
---

# Set Up and Run Simulation

Run from **AC9 Run** in the Properties editor. [Install and enable NeDO 1.6.2](../install.md#runtime-install) first. Turn on **Keep Simulate Frames** before starting if you need timeline playback.

1. Place the pieces and enable their seams.
2. Choose **Preview** for a quick fit check or **Quality** for the full drape. The choice is saved in the scene and defaults to Quality.
3. Press **Simulate**. NeDO sews the pieces and runs the drape stages. AC9 shows progress and displays the new garment when the run finishes.
4. Save the .blend. A later run can start from the visible garment, including the frame currently shown on the timeline.

Preview shortens the drape and settling stages and takes fewer substeps during the drape. It keeps the same cloth mesh, collision surfaces and initial zero-gravity sewing. Stages with timed seams or changing rest shapes retain their timing. Live and Local Sim run as before. To compare from the same placement, reopen the saved starting file before running Quality. Check folds, necklines and cuffs in Quality.

## Choose mesh resolution {#particle-distance}

Particle Distance (mm) is the spacing between points used to triangulate cloth. It ranges from 2 to 30 mm and defaults to 6 mm. Smaller values can show finer wrinkles but take longer; runtime also depends on the garment and computer.

| Scope | Location |
|---|---|
| Garment default | With nothing selected, AC9 Garment > Simulation in the Properties editor |
| Selected pieces | AC9 Piece > Simulation; the left arrow restores the garment value |

Use individual values for small parts if needed. With multiple selection, check the displayed target and differing-value indicators before editing. Decide particle distance before starting. For stiffness use [Fabric and Interlining](fabric.md); for appearance use [Color and Thickness](appearance.md).


## Simulate

- Starts from the adjusted placement or the displayed garment. Use **Floor (Z = 0)** under **Settings** to include a floor and **Body** to choose the avatar. Unplaced pieces are excluded. Flat pieces can run without a body.
- Finishes when its stages are complete. **Stop** or **Esc** cancels the run and leaves the previous shape. If a seam stays open, check its partners and placement before retrying.

## Live and Local Sim

- **Live** shows the cloth as it moves. Ctrl-drag a patch in the 3D viewport, then release it to settle. Change **Gravity**, seam on/off state, **Freeze**, or the angle of a supported internal crease while running. **Stop** or **Esc** keeps the latest complete shape.
- **Local Sim** acts on the selected pieces. Set its **Gravity** before starting. **Stop** or **Esc** keeps the last valid shape of those pieces. Local Sim keeps the shape only.
- Continuous mirror symmetry, custom layer order, seam folds, variable or tapered folds, and body tape attachments have limited or unavailable simulation support. AC9 reports the unsupported controls before stepping. Mirrored placement and a constant angle on a meshed internal fold are supported.

## Back to Adjusted Shape (Placement panel)

- Returns to the adjusted shape (the amount you moved by hand is kept). It does not run a simulation. To dress again, press **Simulate** after **Back to Adjusted Shape**.
- If you select pieces and then press it, at that moment only those pieces in the dressed garment (both sides of a left/right pair) return to the adjusted shape. The panel shows "Next: 2 piece(s) from placed". The next **Simulate** sews those pieces in from their current shape and continues the others from the result. You may also move the returned pieces with the gizmo before pressing **Simulate**.
- If you press it with nothing selected, it discards the result for the whole garment and returns to the adjusted shape (a confirmation appears). The next **Simulate** dresses from the start.
- How to undo: Ctrl+Z undoes it (the job folder remains).

## Fix This Frame

- **While frames are playing, press this before fixing in Sculpt or Edit Mode.** It makes the frame shown on screen the garment's actual shape, stops playback, and goes straight into Sculpt Mode (the small button on the right goes to Edit Mode). After you fix it, press **Simulate** and it continues from the shape you fixed.
- When to use it: when a collar flipped over in the simulation, cloth sank into the body, or cloth got tangled, and fixing it yourself is faster. Choose the frame you want to fix on the timeline.
- Pressing it stops the playback of the frames (Ctrl+Z returns to playback).
- It appears only while frames are playing (after a completed run with **Keep Simulate Frames** on). When there are no frames, the garment's shape is the mesh itself, so you can select the garment and sculpt without pressing it.
- If you forget to press it and sculpt while frames are playing, a red warning appears in the viewport ("Playing frames: hand edits are not visible / Press "Fix This Frame" first (Ctrl+Z returns to playback) / If you do not need the frames, press "Delete Frames""). While frames are playing, edits do not show in the shape.
- Even the shape you fixed gradually moves, in the continued simulation, toward the shape that the seams, the body, and the fabric forces settle into. If you want to keep the fixed shape, stop the continued run early.

## Keeping frames {#recording-progress}

- **Keep Simulate Frames**, at the top of **AC9 Run > Settings** or in the add-on preferences. It is a setting of this PC, not of the file. Off by default.
  - Off: after a normal finish or a stop by you, only the shape where it stopped is kept (no frames).
  - On: Simulate and Phase Sim keep frames after completing, and Live keeps its frames when you stop. Longer runs use more disk space.
- **Delete Frames**, inside **Settings** right below the switch: deletes the frames now there and their files. The garment stays in the shape you see now. It cannot be undone. It is grayed out when there are no frames, and asks for confirmation when pressed.
- **Delete Old Runs**, in **Settings > Logs and Saved Data**: **Saved Runs: n MB** is the size of the old simulation result folders beside the .blend. Pressing the button cleans them up. The latest run of each garment stays, and the garment's shape and frames do not change. **Keep Old Runs** in the add-on preferences keeps them from being cleaned up.
- Save the shape in the .blend with Ctrl+S. To move frames to another PC, also keep the matching `AC9_ClothSim_jobs` folder beside the .blend. Saving the .blend under another name alone does not back up the frames; back up the result folder separately before trying deletion.

## Result and status display

When you stop the simulation, **Result** in **AC9 Garment** on the Properties editor shows what the result is (if you stopped it, `(stopped)`), the date and time, the frame count, and the time taken.

![the dressed garment and the Result of AC9 Garment](../img/fg_dressed.png)

- `Shape: Ctrl+S to keep it` is a sign that the result shape has not yet been saved in the .blend (after saving it becomes `Shape: saved in the blend`). For a file that has never been saved, `Shape: file never saved`.
- `Frames: on the timeline` is a sign that the frames can be played back. After **Fix This Frame**, it is `Frames: off (shape kept)`; after the frames were deleted (after a run that did not keep frames, or after **Delete Frames**), it is `Frames: dropped (shape kept)`.
- The last line is the job folder name; open it with **Open**. If it cannot be found (for example, you passed along only the .blend), `Result: folder gone` and `Shape stays in garment` appear. The shape remains in the garment and you can continue from it.
- Opening **Logs and Saved Data** in **Settings** below the status display shows the whole status of the last run and **Log** (the whole previous log). If something looks wrong, please include the contents of **Log**.

## Experimental Features

When you turn on **Experimental Features** in the add-on preferences (Edit -> Preferences -> Add-ons -> AC9 Cloth Sim), features that are still being tried appear. It is off by default, and this manual is written for the screen with it off.

- **Phase Sim**: sews step by step and stops by itself once all the set steps are done. To keep frames after successful completion, turn **Keep Simulate Frames** on. When off, only the last shape remains.
- How the seams pull together, and a piece's **Layer**.

[Piece Roles (Experimental)](roles.md) explains roles and Phase Sim. Roles are not required for normal Simulate.
