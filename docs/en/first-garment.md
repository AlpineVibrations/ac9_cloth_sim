---
title: Your first garment 🎦
sidebar_position: 4
---

# Your first garment 🎦

Practice drawing a T-shirt pattern, placing it around the bundled avatar, and sewing it together. The goal is a garment with a front, back, sleeves, and neck ribs, like the example below.

This chapter uses the English interface. If you are new to Blender, read [Blender basics](blender-basics.md) first.

<iframe class="manual-video" width="640" height="360" src="https://www.youtube.com/embed/voQgMve21_4?cc_load_policy=1&amp;cc_lang_pref=en&amp;hl=en&amp;playsinline=1" title="AC9 Cloth Sim: your first garment video" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe>

[Watch on YouTube](https://youtu.be/voQgMve21_4)

If the video plays in Japanese, choose **Settings → Audio track → English** in the player.

![The T-shirt example used in this chapter](img/fg_dressed_3d.png)

## What you need

- Blender 5.2.0 or later with AC9 Cloth Sim and NeDO Neural Physics 1.6.2 enabled ([installation and requirements](install.md)).
- A folder for your project ([before you start](before-start.md#save-first)).

Use the bundled avatar for this exercise. For an existing avatar or pattern, see [Other starting points](#other-starts).

## 1. Save and open the work screen

1. Open a new file and use **Ctrl+Shift+S** to save a separate project file in your working folder.
2. Move the pointer over the 3D Viewport, press **N**, and open the vertical **AC9 Cloth Sim** tab.
3. Expand **Setup** and press **Work Screen**. The image below shows the button to press.

![Before switching: the Work Screen button in Setup](img/fg_setup.png)

After switching, you have 3D on the left, the pattern in the middle, and the Properties editor on the right. This chapter uses that workspace.

![After switching: 3D on the left, pattern in the middle, Properties editor on the right](img/d_screen_guide.svg)

## 2. Add and measure the avatar

1. In the sidebar's **Body** panel, press **Add Avatar**.
2. Expand **Measure** inside Body and press **Measure Body**.

The avatar appears in the left 3D view. Measuring it displays bust, waist, hip, and other dimensions. The solid avatar does not appear in the middle pattern view.

![After measuring: the dimensions and their positions on the body](img/fg_measured.png)

The drawing steps below use the approximate size of the illustrated example. For your own avatar, adjust the pattern to its measurements and the ease you want.

## 3. Make the front from a rectangle

The front and back cover the torso. Make one of each, two sleeves, and two neck ribs: six pieces in total.

First set **Setup > Units** to **cm**. The illustrated pieces have approximately these overall dimensions:

| Piece | Width | Height |
|---|---|---|
| Front / back | 45.3 cm | 63.2 cm |
| One sleeve | 30.7 cm | 16.2 cm |
| One neck rib | 23.5 cm | 1.3 cm |

These are the dimensions of the rectangle enclosing each whole piece, not lengths along its curves.

1. Press **New Garment** in **Setup**.
2. Choose **Rectangle** under **Piece** in the **Pattern** panel, and drag in the middle pattern view to draw a rectangle.
3. Switch to **Whole Pieces** at the top of the Pattern panel, right-click the rectangle, and open **Numeric Input...**. Set width to **45.3 cm**, height to **63.2 cm**, and apply.

![Checkpoint: the rectangle used to make the front](img/fg_rect.png)

Next, shape the openings for the neck and arms.

For symmetric editing, open **AC9 Piece > Symmetric About Center Line** and enable **Symmetric Edit** before editing the outline. With symmetric editing on, perform matched edits such as shoulder-tip moves on one side only, then check the mirrored result; do not repeat the same move on both sides. See [pairs and symmetry](features/pairs.md).

4. Choose **Edit Pieces** at the top of the Pattern panel. Press **K** over an edge to add a point; drag points to change the outline. To position a point precisely, right-click it, open Numeric Input, and enter X/Y displacement from the current position or distances to surrounding geometry.
5. Add the two ends and middle of the neckline to the top edge. The ends are about **18.7 cm** apart.
6. Lower the middle point about **8 cm**, measured down from the ends.
7. Add an underarm point to each original vertical side about **23.7 cm** below the top. Do this before moving the shoulder tips.
8. Move each original top corner to make a shoulder tip: about **5.1 cm** inward from the original side and **4.1 cm** below the top.
9. Press **C** over the neckline edges and the edges between shoulder tips and underarms to make curves. Drag their handles to round them as shown below.
10. Select the piece, press **F2**, and name it **Front**.

![Checkpoint: the front with a neckline in the middle and armholes at the sides](img/fg_front.png)

First check the changed outline in the middle pattern view. The piece has not yet been placed around the body.



## 4. Duplicate the front to make the back

1. Select the front with **Whole Pieces** and press **Shift+D**. Click beside the original to place the copy following your pointer.
2. Switch to **Edit Pieces** and raise the middle of its neckline, making it shallower than the front. The example is about **3.4 cm** deep.
3. Press **F2** and name the piece **Back**.

![Checkpoint: front and back, with a shallower neckline on the back](img/fg_front_back.png)

## 5. Make the sleeves and neck ribs

1. Choose **Draw** under **Piece** in the Pattern panel. Click five corners in order: left cuff end, right cuff end, right underarm, top of the sleeve cap, then left underarm. Click the first point again to close the outline.
2. Use **Edit Pieces** and **C** to curve the two edges joining the top of the cap to the underarm corners. Round them as shown below. Aim for an overall width of about **30.7 cm** and height of **16.2 cm**.
3. Select the sleeve with **Whole Pieces** and press **Mirror Copy** under **Pattern > Selected Pieces**. Click to place the copy. You now have two paired sleeves; editing one changes the other as a mirror image.
4. Draw a thin rectangle **23.5 cm** wide and **1.3 cm** high for a neck rib. Mirror-copy it to make a second rib.

A neck rib is the narrow band around the neck. Each rib covers one side of the neckline, from center front to center back.

Use F2 to give the sleeves and ribs distinct left/right names, such as Sleeve_L, Sleeve_R, Rib_L and Rib_R. Photographed names may differ; match body part and placement.

![Checkpoint: two body pieces, two sleeves, and two narrow ribs; six pieces in total](img/fg_six.png)

## 6. Add seams

A seam specifies which section is sewn to which other section. Start with one shoulder seam.

1. Choose **Add Seam** in the Pattern panel.
2. In the **Tool Header** at the top of the view, choose **Two Points**.
3. On one front shoulder, click its **neckline end, then its armhole end**.
4. On the matching back shoulder, also click the **neckline end, then the armhole end**. This is what selecting both sides from the matching end means.
5. Check the displayed lengths and difference, then press **Enter**. If the section goes the wrong way around the outline, press **F** to reverse it. **Backspace** takes back one point; **Esc** cancels before confirmation.

Add the remaining seams, matching the corresponding ends.

| Place to sew | Pieces to join |
|---|---|
| Other shoulder and both side seams | Front to back |
| Sleeve underside | The two short sides of each sleeve, making a tube |
| Sleeve attachment | Divide each sleeve cap into front and back sections; join them to the corresponding front and back armholes |
| Neckline | Divide each rib's long edge into front and back sections; join them to one side of the front and back necklines |
| Rib ends | Join the ribs' short ends at center front and center back |

The underside seam of a paired sleeve is mirrored to its partner. Create the seams joining sleeves and ribs to the front and back separately on both the left and right. **Two Points** lets you select positions partway along an edge, so you do not need to add a point just to divide a rib's long edge between seams.

![Checkpoint: the six pattern pieces with seams](img/fg_seamed.png)

Open **Lists > Seams** in the sidebar to check the seams and lengths. The six-piece photographed example contains **16 seams**, including mirrored ones. Check every shoulder, side, sleeve underside, sleeve attachment, neckline and rib end for missing or duplicate seams. There is no universal acceptable length difference: unless ease or gathering is intentional, check the partner edge and selected interval first. See [Seams](features/seams.md) for more detail.

## 7. Check the placement guides

When both the garment and body are set, cylindrical placement guides are created around the torso, neck, arms, and legs.

Check that the **Body** panel shows a guide count. If no guides are found, press **Detect**. To adjust their positions, see [editing guides](features/placement.md).

## 8. Place the pieces around the body

1. Choose **3D Placement** in the **Placement** panel.
2. Click the piece you want to place in the middle pattern view.
3. In the left 3D view, point at the desired guide.
4. **Press and drag from the guide**, then release at the desired position. Drag to place; do not end with just a click.

| Piece | Placement |
|---|---|
| Front | Front of the torso guide |
| Back | Back of the torso guide |
| Sleeves | Arm guides, with the sleeve cap toward the shoulder |
| Neck ribs | One on each side of the neck guide; orient the front part of each long edge toward the front panel and the back part toward the back panel |

Rotate the 3D view to see behind the body before placing the back. Placing one member of a pair also places its partner at the mirrored position.

![Checkpoint: the pattern placed around the torso, arms, and neck](img/fg_placed.png)

Check front/back and left/right. Use the same tool to place pieces again if needed. For numeric height and angle adjustments, see [Placing around the body](features/placement.md).

Press **Diagnose** in the **Diagnose** panel to check for penetration, intersections, stretch, and other issues. Read the targets, counts, and unchecked items in Diagnosis Results; inspect the marked locations, and diagnose again after repositioning. The absence of red does not establish correct sewing or a finished garment. See the [diagnosis examples](features/placement.md).

## 9. Simulate the garment

1. In the Properties editor on the right, press **Simulate** in **AC9 Run**.
2. Wait for preparation. While preparation is displayed, do not press the button again.
3. Once the cloth moves, the seams pull together and the garment settles around the body.
4. **Simulate** finishes automatically. Use **Stop** or **Esc** to cancel before the stages finish.

![Checkpoint: the stopped garment and its result](img/fg_dressed.png)

The red saved-shape notice belongs to the photographed state. It does not add a button everyone must press. If it also appears on your screen and you need to move the shape, see [which shape to retain](features/placement.md#saved-shape-warning).

If a sleeve or collar falls before sewing, recheck the placement and seam direction. Use **Live** to inspect cloth with gravity on or off.

**Alt+Space** also starts and stops simulation in the work screen. **Space** remains Blender's operation. See [shortcut settings](preferences.md#hotkeys) to change the key.

## 10. Check the result

Rotate the 3D view and inspect the front, back, and sides.

- Are both sleeves attached to the arms, and does the neckline surround the neck?
- Are the shoulders, side seams, and sleeve attachments free of twists?
- Is cloth going inside the body or through other cloth?

Use **Diagnose** to investigate areas of concern. Yellow intersection candidates are separate from confirmed intersections; some items may be unchecked. Read the targets and details rather than judging by color alone. Diagnose again after changing seams or placement.

## 11. Edit and continue

From the second run onward, **Simulate continues from the current garment shape**. Choose the operation that matches your task.

| What you want to do | Operation |
|---|---|
| Change pattern corners or edges | Edit with **Edit Pieces**, check with **Update 3D**, then Simulate. You can also let the next Simulate carry the edits over |
| Pull moving cloth | Ctrl-drag in **Live**. **Stop** keeps the latest completed shape. |
| Sew again from the adjusted placement | Deselect everything, press **Back to Adjusted Shape** in Placement, confirm, then Simulate |

Back to Adjusted Shape removes the simulated result. If you recorded frames and are displaying them, also check [how the current frame is used](features/run.md).

To deselect, click empty pattern space with Whole Pieces and check that the selection outline disappears. The adjusted shape is the starting shape after hand placement and shape edits, before simulation.

## 12. Save

Press **Ctrl+S**. The pattern, settings, and garment shape are saved in the .blend.

If frames were retained, they are in the adjacent **AC9_ClothSim_jobs** folder. To move them elsewhere, keep the .blend and this folder together. See [retaining frames](features/run.md#recording-progress) and [backups](saving.md#backup).

## Next steps

- [Draw and edit patterns](features/pattern.md): change shapes, draw internal lines, and work symmetrically.
- [Fabric and garment settings](features/fabric.md): change fabric and material.
- [Piece states and layering](features/pieces.md): simulate inner garments before outer garments.
- [Send to AC9 Cloth Retopo](features/retopo.md): use the simulated garment for retopology.

## Other starting points {#other-starts}

- **Your own avatar:** save the .blend containing it and choose its body mesh in the Body panel. Use an upright body facing **−Y**.
- **An existing pattern:** see the BOM, DXF, SVG, and mesh import options in [Setup](features/setup.md). Check or add [seams](features/seams.md) according to the import method.

If you get stuck, see [Troubleshooting](troubleshooting.md).

If measurement lines or tapes obscure the garment, temporarily hide **Body & Garment Measurements** or **Measuring Tapes** in the 3D view's **Overlays**. The measurement data is retained. **Diagnosis Display** selects the diagnostic marks or surface colors shown when checking the result.
