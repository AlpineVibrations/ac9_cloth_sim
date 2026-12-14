---
title: Import and Update Patterns
sidebar_position: 3
---

# Import and Update Patterns

Choose how to bring in a pattern. You can also draw one by following [Your first garment](../first-garment.md).

What you do in this panel: bring a pattern into Blender, split garments apart and choose the pieces to use, and open the work screen.

AC9 can import, draft, edit, and place patterns on its own. Install and enable [NeDO](../install.md#runtime-install) before running a cloth simulation.

## Units

- **Units** (**mm**, **cm**, **m**, **in**): the unit every length is shown in: the labels on the pattern, the measurement tables, and the fields such as a dart's width or a line's distance. You can type a length in any of these fields with its unit (for example `5cm`), and a number typed while dragging is read in this unit. Only **Particle Distance (mm)** stays in mm.
- This only changes how lengths are shown. The pattern's sizes do not change.
- The unit you press is remembered. **New Garment** and the imports switch a scene whose units were never changed (Blender's default meters) to that unit (mm at first). A scene whose units you set is left as it is.

## Import a BOM from CLO {#clo-bom}

Use a matching BOM and FBX exported from the same CLO garment. **The specific CLO export steps are still being verified.** The AC9 steps below start after the files have been prepared.

### Prepare the matching files

Keep BOM.xml and the garment FBX together. AC9 automatically reads exactly one FBX beside the BOM. With no FBX or more than one, use Add FBX after import. Do not substitute an FBX from a different garment.

Import BOM and Update Seams are different operations: the latter preserves the simulated shape. Check retained and removed information before choosing.

### Import BOM

- Purpose: Load a pattern from a `BOM.xml` written by 3D garment software.
- Prerequisite: You have a `BOM.xml` file.
- Steps: Press **Import BOM** and choose a `BOM.xml`. The 3D garment, placement, and saved adjusted shapes of the current BOM are discarded. The body, other garments, and calculation results on disk are not deleted. If it fails, the original state is kept.
- Expected result: The pattern is laid out flat on the floor. The seams contained in the BOM are also loaded and appear in the **Seams** list. The screen shows "○ pieces, ○ seams".
- When one BOM contains several garments, the pieces are split into groups per garment at import, and the partners of seams are decided within each group (a piece is never sewn to a piece of another garment). Groups whose classification is uncertain are shown in orange.
- Hole shapes in the BOM (such as the diamond of a dart) are cut out of the piece (there is no cloth there).
- False seams that sew a piece to itself using a shared line are not imported. Seams that close the two ends of a band into a ring are kept.
- **Read the FBX with it.** Put the garment's FBX exported with the BOM in **the BOM's folder, the only FBX there**, and **Import BOM** reads it by itself. With no FBX or with two or more there, none is read. An FBX kept somewhere else can be given afterwards with **Add FBX** in the BOM box.
- Any UV export setting works: the UV left as the pattern layout, packed into a square, or each piece at its own origin. Each piece is found on the UV by its size and outline. If the FBX is of another garment, "The FBX's UV does not hold this pattern" is shown and the BOM is read alone.
- With an FBX, the seams' partners and the garment groups are decided by where the pieces are sewn together in 3D. Seams whose sides differ a lot in length (a gather) come in on as they are.
- When no FBX was read, the BOM box says why in one line (no FBX, two or more, the pattern does not match). Then a seam whose sides differ in length by 1.43 times or more may be a false pair, so it **comes in switched off and marked**. If it is meant (gathered or eased), select the seam and switch it on.
- If a piece was flipped front-to-back in the 3D garment software, its 2D pattern is also mirrored left-to-right in the exported `BOM.xml`, and its seams can come in crossed (right end to left end instead of right to right). Flip the piece back before you export. If you can't, delete the crossed seams in **Edit Seams** after import and sew them again with **Add Seam**.

![the Setup panel (Work Screen and Import BOM numbered)](../img/d_setup_panel.png)

### Update Seams

Use this when you want to re-read the seams while keeping the dressed shape (after changing seams in the 3D garment software). Press **Update Seams** in the BOM box. It updates the seams and automatic classification from the BOM that was loaded. For a garment with no FBX read yet, the only FBX in the BOM's folder decides the seams.

- Kept: the dressed shape, placement, piece On/Off and Freeze, fabrics, roles, folds, and manually made seams, garment classification, and names.
- It updates only when the shapes and references of all pieces match. A parallel shift of the BOM's 2D layout is tolerated, and the current pattern arrangement is kept.
- If the IDs of pieces, shapes, edges, or internal lines changed, or if a seam that you set by hand or that has references would disappear, nothing is changed and the reason is shown.
- To settle the updated seams, run Simulate next.
- With a fresh import, other versions of settings that shared the old 3D are also retired under the name "previous". Even if you choose an old version, the old placement and results do not come back.

### Add FBX

- Purpose: keep BOM seams from landing on another piece or on a piece of another garment.
- What happens: a `BOM.xml` names a seam's partner by a shape number and a line number. In a project that gathers several garments, or uses parts brought in from other files, several pieces can carry the same numbers, and the BOM alone cannot tell which one is meant.
- Prerequisite: export the garment as FBX from the 3D garment software in the same state as the BOM (dressed as it is; any UV setting). Put it in the BOM's folder and **Import BOM** uses it by itself.
- Steps: for a garment already imported, press **Add FBX** in the BOM box and choose the FBX (**Replace FBX** once one has been read). Use it also when the folder holds several FBX files or the FBX is in another folder. The dressed shape and placement are kept.
- Expected result: pieces sewn together in 3D become the seams' partners, and pieces sewn to each other become one garment group. The BOM box shows "FBX: ○ / ○ seams".
- Seams of pieces that are not in the FBX (other garments, when the FBX holds only one) are decided from the BOM's numbers as before.
- A seam whose two sides lie a little apart on the FBX (a pocket sitting off the body, up to 10 mm) comes in **switched off**, marked with the gap. If it is sewn, switch it on.
- A seam of pieces in the FBX that is not found in 3D comes in marked. Check it.
- If you choose the FBX of another garment, nothing changes and "The FBX does not hold this pattern" is shown.

### Garment groups (when one BOM contains several garments)

When there are two or more groups, they are listed one group per line under the **Garment** field. Each line shows the group's name and `(number on / number of pieces)`, and you can rename it with the pencil on the right. An orange line is a group that was split from the placement, so it is not certain. Pieces that are alone are gathered into one line, "Pieces alone (○)".

Steps to turn on only the one garment you want to use:

1. Press the line of the group you want to use (the pieces of that group are selected; Shift adds).
2. With the pieces selected, press **Active** under **State** in **AC9 Piece** on the Properties editor.
3. In the **State** row, press **Invert Selection** to invert the selection, then press **Off**.

To re-read the seams, use "Update Seams". Only when you need to correct the classification by hand, you can select pieces and use "Garment from Selection" in F3. It is not in the regular panel.

When seams land on another garment or another piece, first read the FBX exported with the BOM with **Add FBX**. When several pieces share the BOM's numbers, fixing the groups by hand ("Garment from Selection") does not decide the seams' partners.

## Use other formats



### Import DXF and Export DXF

- **Import DXF**: Loads a pattern in DXF-AAMA format as a new garment. The outline, corners (turn points), internal lines, notches, and piece names come in.
  - Seams are not included in DXF, so a loaded garment has no seams. Sew them together with **Edit Seams** and **Add Seam**.
  - Not loaded (the counts appear in the report after loading): grainlines, inner cutouts (such as dart holes), and other sizes (for a graded DXF, only the base size).
  - For now this only loads as a new garment. There is no way to swap in the pieces of the current garment while keeping its seams.
- **Export DXF**: Writes the pattern in DXF-AAMA. The outline, corners, internal lines, notches, and piece names are included. Seams are not written to DXF; they stay on the AC9 side. If you read back a DXF written by AC9, the piece names, edge numbers, and notch numbers come back unchanged.

### Import SVG

- **Import SVG**: Loads a pattern drawn in a drawing app, or an SVG written by a pattern generator, as a new garment. The outline, corners, internal lines, notches, and piece names come in.
  - Pieces are separated by the drawn lines, not by layers. A closed line that is not inside any other line is one piece, and the lines and marks inside it belong to that piece. The piece name is the name of the layer or group that contains only that one piece; if there is none, it is the text inside the piece.
  - If there is a cutting line that surrounds the finished line at the width of a seam allowance (roughly 2 to 40 mm), the finished line becomes the outline and the cutting line is not loaded. For a piece that has only one closed line, that line is read as the finished line.
  - Notches are short lines of 15 mm or less that touch the outline or the cutting line, small circles on the outline, and symbols with "notch" in their name.
  - Not loaded (the counts appear in the report after loading): lines with arrowheads (such as grainlines), small marks such as buttons and holes, construction lines, and lines that do not belong to any piece.
  - Units: if the width and height have mm, cm, in, or pt, they are used as they are. For px or no units, the file is treated as 1 unit = 1 pt if it came from a drawing app that draws in points, and as 1/96 inch otherwise. If that is wrong, choose again with "Units" on the screen where you pick the file. The report shows "1 unit = ○ mm".
  - Seams are not included in SVG, so sew them together with **Edit Seams** and **Add Seam**.

### From Mesh

- Purpose: When you modeled a garment directly in Blender (a garment without a BOM), turn it into a sewable pattern and seams so you can simulate it.
- Prerequisites:
  - Make the garment mesh from a single sheet of faces with no thickness, and leave the cuffs and hem open. For modifiers, the visible shape is used as it is.
  - Put **UV seams** where you want to split the pattern (sides, shoulders, and so on) and unwrap. One UV island becomes one pattern piece, and an edge where two islands touch becomes a seam.
  - Choose the body in **Body** of the **Placement** panel beforehand (the button cannot be pressed if no body is chosen).
  - Put the garment mesh in the **Mesh** field (an object separate from the body): click it in a 3D view with the eyedropper at the right of the field, or pick it by name. With the field empty, the active object is used.
- Steps: Put the garment mesh in the **Mesh** field and press **From Mesh**.
- Expected result: Flat patterns are laid out on the floor and a dressed garment `AC9_Garment_<name>` is created, starting dressed on the body in the shape you modeled. The original mesh is hidden. The screen shows "○ pieces, ○ seams" and the number of points that are inside the body. The places that are inside are painted red.
- Then press **Simulate** and the cloth drapes and settles.
- Limitations: This is the "as built" state; the cloth has not settled. If the UVs have not been unwrapped, it stops with an error saying there are no UVs.

## Add Avatar

Find it in the **Body** panel right under **Setup**. See [adding and measuring an avatar](measure.md#add-avatar).

## New Garment

Starts a new garment with no pieces at all. Then draw with **Draw Piece**.

## The Garment field and the pieces to use

- **Garment**: The field for choosing the garment (pattern data) you are working with. When you switch it, the panel display changes to that garment's pattern, seam list, placement, and so on. For layered garments, you switch one garment at a time here.
- `<garment name>: 13 / 20 pieces on` is the number of pieces that are used (on) and the total number.
- Only pieces that are on are sewn in the simulation. Pieces that are off are shown gray and translucent.
- If the pattern data (text JSON) is broken, the panel shows "The spec text is not valid JSON" and where the problem is. When it is fixed, press **Reload Spec** under it.
- To turn every piece back on, select all pieces in 2D and press **Active** under State on the Properties editor. The button turns red while the states are mixed.

## Display

See [Work Screen](screen.md) for controls, [Color and Thickness](appearance.md) for appearance, and [Diagnosis](diagnosis.md) for diagnostic marks and surface colors.

Use each view's **Overlays** to switch lines and marks. **Diagnosis Display** selects how diagnostic results appear. **Show Fabric Thickness** is under Show in the 3D header and controls the garment's visible surface thickness. These display settings do not change the cloth calculation.
