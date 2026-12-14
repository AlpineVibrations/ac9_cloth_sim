---
title: Glossary
sidebar_position: 8
---

# Glossary

Terms used in the interface and this guide. Japanese equivalents are collected here for readers switching interface languages.

## Patterns and seams

| Term | Meaning |
|---|---|
| Pattern data (型紙のデータ) | The information for one garment (pattern shapes, seams, placement, folds, roles, and fabrics). It is stored in the Blender text `AC9_ClothSim_Spec_<garment name>`. The pattern on screen is a display built from this. |
| **Garment** (衣服) | One piece of pattern data. You can have any number of garments in one scene, and you switch between them with the **Garment** field. |
| **Pieces** (ピース) | One sheet of the pattern. It corresponds to a part in CAD. |
| Outline, corner, edge (外周・角・辺) | The outline of a piece (the finished line), its corners, and the lines between corners. |
| **Internal Line** (内部線) | A line inside a piece. It is used for fold lines, dart legs, pocket positions, and so on. It can also be a closed shape. |
| **Seams** (縫い目) | A specification that sews two sections (side A and side B) together. A and B start from the same end. |
| **Notches** (合印) | Marks (notches) for the positions to be sewn together. |
| Dart (ダーツ) | A triangular cut running from the outline toward the inside. The legs are sewn together. |
| **Slash and Spread** (切り開き) | An operation that cuts a piece open along an internal line and spreads it (flare, gathers). |
| **Pair** (ペア) | Two pieces that are left-right symmetric. When you fix one, the other is fixed in a mirrored shape. |
| **Fold** (折り) | Making the cloth into a folded shape at an internal line. You set mountain or valley fold and the angle. |
| Piece Roles | Experimental labels used by Phase Sim. Not required for normal Simulate. [Details](features/roles.md) |

## Placing and dressing

| Term | Meaning |
|---|---|
| **Body** (ボディ) | The avatar body mesh the garment is dressed on. |
| Guide (ガイド) | Cylinders fitted over the torso, neck, arms, and legs of the body. They are the reference for placing pieces. Made automatically when there is a garment and a body; **Detect** in the **Body** panel makes them again. |
| Flat pattern (平らな型紙) | The pieces laid out on the floor. The shape right after loading or drawing. |
| Placed Shape (配置した形) | The reference shape made by **3D Placement** on a guide or flat target, before free hand moves and vertex edits. |
| Adjusted Shape (調整した形) | The shape after hand moves, vertex edits, folds, and other preparation. Without adjustments, it coincides with the Placed Shape. |
| Dressed garment (結果の「**AC9 Garment**」, AC9 衣服全体) | The garment after dressing (the object `AC9_Garment_<garment name>`). It appears in the result of **AC9 Garment**. |
| Simulation (シミュレーション) | The physics calculation of cloth motion. NeDO runs the calculation inside Blender. |
| Self-contact (自己接触) | Contact between cloth surfaces, including different areas or pieces of the same garment. It is distinct from contact with the body or collision objects. |
| Phase (段) | One section within **Simulate**. It goes through the phases in order, such as a phase that closes the seams and a phase that applies gravity to drape the cloth. |
| Frame (フレーム) | One image of the simulation's shape. You can play them back in the Timeline. They are kept when **Keep Simulate Frames** is on, in a folder next to the saved .blend. |
| Piece state (ピースの状態) | **Active**, **Freeze**, **Off**. They decide whether a piece moves, whether it collides with other cloth, and whether its seams are used. |
| Obstacle (**Collision**, 障害物) | Something the cloth collides with but that doesn't move. Other garments that have finished dressing automatically become obstacles. |

## Fabric

| Term | Meaning |
|---|---|
| **Fabrics** (生地) | The physical properties of the cloth, such as stiffness and weight. You choose one for each piece. |
| **Interlining** (芯地) | Interfacing attached to a piece. It makes that piece stiffer. |
| **Elastic** (ゴム) | The rate at which a piece or internal line is shrunk. |
| **Particle Distance (mm)** (粒子間隔) | The spacing of points when the cloth is divided into fine triangles. The smaller it is, the finer the mesh and the heavier the calculation. |

## Blender terms

| Term | Meaning |
|---|---|
| Object Mode / Edit Mode (オブジェクトモード／編集モード) | The mode that handles things as a whole, and the mode that fixes vertices, edges, and faces. AC9 Cloth Sim is used in Object Mode. |
| Blender active selection (アクティブ) | The last selected item. This is distinct from the Active simulation state of a pattern piece. |
| Sidebar (サイドバー) | The panel at the right edge of the 3D Viewport (**N** key). |
| Properties editor (プロパティエディター) | The separate editor on the right. Its Tool tab contains AC9 run and selected-target panels. |
| Workspace (ワークスペース) | How the screen is arranged. **Work Screen** of AC9 Cloth Sim is one of them. |
| Overlays (オーバーレイ) | Lines and marks drawn over the 3D Viewport. You toggle them with the button at the upper right. |
| Header | The horizontal row at the top of each viewport. AC9's Work Screen uses it for Overlays, active-tool settings and operation hints. |
| Tool Settings / Tool Header | Tool settings specify how the active tool behaves. Blender's Tool Header is a row for them; AC9's Work Screen combines settings and hints into its single header row. |
| Toolbar | The vertical tool icons at the left edge of each viewport, in both the 3D and pattern views. |

## Clothing and 3D vocabulary

| Term | Meaning |
|---|---|
| Body panel | The pattern or fabric covering the torso, including front and back panels. |
| Sleeve cap | The rounded top of a sleeve, sewn into the armhole. |
| Underarm seam | The lower sleeve edges sewn together to make a tube. |
| Armhole | The arm opening in a body panel. |
| Neckline | The opening for the neck. |
| Rib | A stretchy band used at a neckline or cuff. |
| Ease | Distributing a longer fabric edge along a shorter one when sewing. |
| Gathering | Drawing a longer fabric edge into small folds. |
| Placket | The band supporting a front opening or fastening. |
| Grain direction | The fabric-thread direction relative to a pattern, not necessarily screen-up. |
| Gizmo | Arrows, rings and other handles for manipulating an object. |
| Mesh | A shape represented by vertices, edges and faces. |
| UV | Coordinates mapping a surface to a plane. |
| Modifier | A way to change shape or display without directly rebuilding the source mesh. |
| Collection | A grouping of objects in a scene. |
| Rig | A control structure used to pose a body or other object. |
| Shape key | An alternative set of vertex positions stored on the same mesh. |
| Avatar Silhouette | The avatar's outline in the pattern view, switched in Overlays. |
| Collision Silhouettes | Collision-object outlines in the pattern view, switched in Overlays. |

The silhouette position is saved in the scene. Moving or editing patterns, undoing an unrelated change, or changing the frame does not reposition it. To move it, choose **Move Silhouettes** in the pattern view's Overlays and click on the pattern. This position change can be undone.
