---
title: Troubleshooting
sidebar_position: 7
---

# Troubleshooting

## NeDO setup and simulation {#simulation}

- **NeDO is missing, disabled, or installed in a disabled repository.** Follow [Install NeDO](install.md#runtime-install). Enable the repository and one copy of **NeDO Neural Physics** in Blender Preferences.
- **The version, weights, or solver API do not load.** Replace the installed extension with the 1.6.2 ZIP for your platform, then restart Blender. If the native backend still cannot load, install the 1.6.2 NumPy ZIP and enable it instead.
- **NeDO reports that the accelerator wheel is unavailable.** The standalone NumPy ZIP can display this message while the simulation continues on NumPy. Check whether frame progress continues. If you intended to use the native backend, confirm that you installed the ZIP for your OS and CPU architecture.
- **A seam stays open or the body shows through.** Check which pieces are enabled, seam direction, placement, and the chosen body. Inspect the garment from more than one angle. Reduce Particle Distance locally if the mesh is too coarse near a seam.

## Look here first (common stumbling points)

| Problem | What to check first |
|---|---|
| I can't find the run buttons (such as **Simulate**) | They are in the **Tool** tab of the Properties editor at the lower right, not in the sidebar. Check that Properties isn't on another tab such as Render. |
| Keyboard shortcuts don't work | Is a Japanese or other input method (IME) on? Is the cursor over the area you want to operate in? |
| The AC9 tools vanished from the tool column | Did you enter Edit Mode (return to Object Mode with **Tab**)? Is **Pattern Tools** in **Setup** turned off? |
| Pattern pieces don't move with **G** / **R** / **S** | The pieces are locked. Move them with the **Whole Pieces** tool. |
| A button is gray and can't be pressed | Put the cursor on the button and the reason it can't be pressed appears. |
| The pattern view in the middle doesn't rotate | The pattern view only looks from directly above and doesn't rotate. Rotate in the 3D Viewport on the left. |
| I can't rotate the view (no middle button) | Turn on "Emulate 3 Button Mouse" under "Edit" > "Preferences" > "Input", and you can rotate with **Alt** + left drag. |
| Pieces are invisible or faint | Gray translucent means a piece that is **Off**. A red outline and a warning mean a piece whose object alone was deleted with Blender's **X** (you can restore it from the **Pieces** tab of the list). If you hid it with **H**, use **Alt+H**. In the Work Screen, check AC9 Overlays at the left end of the header of each view. |
| I can’t grab the cloth | Start **Live** and Ctrl-drag an active piece in the 3D viewport. |
| The Result field shows `folder gone` | You moved or renamed the .blend after saving. The final shape remains, but the frames can't be played back. |
| After installing a new version, "cannot import name …" appears, or the screen differs from the description | Close Blender once and start it again. |

## Operations that can't be undone, and cautions

- **Back to Adjusted Shape** (with nothing selected): Removes the result of the whole garment. A confirmation appears. You can undo with Ctrl+Z.
- **Simulate** finishes at the end of its stages. Press **Stop** or **Esc** to cancel and keep the previous garment.
- **Delete Frames**: The frames you deleted can't be restored.
- **Simulate** (from the second time), **To AC9 Cloth Retopo**, and **Measure Garment**: While frames are being played back, all of them use the frame shown on screen. Check the Timeline position before pressing.
- **Fix This Frame**: Playback of the frames stops. To go back, use Ctrl+Z.
- Use **Diagnose** for the current shape and diagnose again after editing. A pre-run Watch switch is not required.
- Save a test .blend under another name before using it, and don't overwrite it.
- In current-shape diagnosis, red marks confirmed issues such as crossings; yellow marks crossing candidates whose seams could not be verified. Read the target, counts and unchecked items too. Color alone does not determine quality. Past run records are separate.


Below is the same view before and after deliberately stretching the front panel for diagnosis. Match the red squares and maximum-stretch diamond to the pattern in the [diagnosis display examples](features/diagnosis.md).

![Same view before and after stretching the front panel for diagnosis](img/d_diagnosis_before_after.png)

## When it doesn't work

| Symptom | What to check first | Next step |
|---|---|---|
| **Simulate** is gray | Is a body selected in the **Body** panel? Does it show the number of guides? | Select the body; if there are no guides, press **Detect**. |
| "○ unplaced pieces are excluded from the calculation" appears | There are pieces not yet placed in 3D. | It can calculate with only the placed pieces. To include the unplaced pieces in the calculation, place them with **3D Placement**. |
| **Detect** shows "upright, facing -Y?" | The orientation and pose of the avatar | Use a body that stands upright and faces -Y. |
| The **From Mesh** button can't be pressed | Is a body selected in **Body**? Is the garment mesh in the **Mesh** field (or, with it empty, active)? | Select the body, and put the garment mesh in the **Mesh** field with the eyedropper. |
| **Fix This Frame** doesn't appear | Are frames being played back? | When there are no frames, you can select the garment and sculpt directly without pressing it. If there is no result, dress it with **Simulate**. |
| BOM seams are attached to the piece itself or to pieces of another garment | Several pieces share the BOM's numbers (a project gathering several garments, or parts brought in from other files). The garment group lines in **Setup** (orange means an uncertain split). | Export the garment as FBX with the BOM, put it in the BOM's folder as the only FBX and import again, or read it with **Add FBX** in the BOM box. Without an FBX, delete or switch off the wrong seams in **Edit Seams** and sew with **Add Seam**. |
| BOM seams join the diagonal partner (left and right crossed) instead of the one opposite | Before export, was the piece flipped front-to-back in the 3D garment software? | Flip it back and export the BOM again. If you can't, delete the crossed seams in **Edit Seams** and sew them again with **Add Seam**. |
| **Part to Seam** and **Settle** are gray | Are pieces selected? Are they placed? Are they part of a dressed garment? | Place them and then press. For pieces of a dressed garment, press **Back to Adjusted Shape** first and then press. |
| Cloth is caught inside another surface | Pause and review placement or use **Fix This Frame** before sculpting. | Check the affected seam and rerun from the corrected shape. |
| No red marks | Check the target, counts, unchecked items and problem display after **Diagnose**. | Diagnose again if needed. No red alone is not a pass; see [Diagnosis](features/diagnosis.md). |
| After fixing the pattern, an error such as "changed outside the drafting tools" appears | If you change the pattern data directly as JSON, it can't be carried to the garment. | Fix it with the pattern tools, or do **Back to Adjusted Shape** and dress again. |
| After swapping a seam, the cloth was pulled in | A swapped spot is treated as newly sewn. | This is normal. Run **Simulate** next. |
| The collar flips over, or the joints twist | The placement, and the fields of **AC9 Piece** (such as **Ends**) | Check the placement and those fields. To fix it yourself, press **Fix This Frame** (if frames are playing) and then sculpt. |
| The garment collapses from the start (falls to the waist) | Stop with **Esc** and check which phase it is | Check the direction of the seams (**Reverse Direction**) and the placement. |
| The result differs from run to run | Results can vary. | For obvious collapse or twists, check seams and placement first. |
| The shape of the result isn't saved | The `Shape:` line of **Result** in **AC9 Garment** | Save the .blend (Ctrl+S). |
| Pulling the inside of a piece with **Edit Pieces** doesn't move the piece | Moving a whole piece is a different tool. | Switch to **Whole Pieces**. |
| I fixed the pattern but the dressed garment or adjusted shape didn't change. **Update 3D** is red | **3D Follows Edits** in **AC9 Run** is off. | Press **Update 3D**, or press **3D Follows Edits** again. |
| I can't make a shape into a hole (**Convert to Hole** refuses) | Is the shape closed? Does it touch the outline? Does it overlap another hole? Does it have a fold or elastic? | Move the shape away from the outline, and remove any fold or elastic. |
| The wording on screen differs from this guide | Check the guide version and whether the add-on was updated without restarting. | Confirm the version and restart after an update; if it persists, note the screen and error. |

## Reporting a problem

If a problem occurs, note what you did, what you expected, what actually happened, and any error shown on screen.

For missing frame playback, check the [Keep Simulate Frames setting and range](features/run.md#recording-progress). Running Simulate alone does not determine whether frames were kept.

## Additional checks

| Symptom | Next check |
|---|---|
| A short click does not place a piece | Press and drag from a guide, then release at the placement location |
| Initial preparation seems long | Watch the status under AC9 Run in the Properties editor; do not repeatedly press Start while preparation is progressing |
| Seams stay open or the garment falls through the body | Stop and check seam partners/enabled states, placement and the Body assignment. Check the placement and use **Live** to adjust gravity while inspecting the cloth |


For help, use [the AI guide](before-start.md#ask-ai) or report a problem through [GitHub Issues](https://github.com/openfashion-labs/ac9_cloth_sim/issues). Include add-on/Blender versions, OS, CPU architecture, NeDO version and backend, reproduction steps and the displayed error. Open the log in the Properties editor under AC9 Run > Settings > Log and Saved Runs; check private paths and project contents before sending.
