---
title: Simulation and Saving
sidebar_position: 4
---

# Simulation and Saving

![From pressing Simulate to the garment's shape coming back](img/run_flow.svg)

## As the button is pressed

1. **The starting shape.** The first run starts from the adjusted shapes seen on screen. After dressing, later runs go
   on from the garment as it is (while frames are played back, from the frame shown).
2. **Pattern edits are carried.** With **3D Follows Edits** off, editing the pattern does not change the placed
   shapes or the dressed garment at once. When the button is pressed, the edits are carried to them in one go,
   without physics (the shapes are only fitted).
3. **Getting ready.** The pieces are meshed (small triangles) and handed to the simulation together with the seams,
   the fabrics' stiffness and the body's shape.

## Simulation inside Blender

AC9 builds a cloth model from flat pattern dimensions and the current coordinates, then steps NeDO inside Blender. Each run owns its solver state. Simulate finishes at the end of the stages and replaces the garment only on success. Live previews the latest complete frame and commits it on Stop or Esc.

The displayed garment mesh is the source of truth for the next run. AC9 can continue from that mesh if the job folder is missing or stale.

## What is kept where

| What | Where | Gone when |
|---|---|---|
| Pattern data (shapes, seams, placement, fabrics, settings) | in the .blend (text `AC9_ClothSim_Spec_<garment>`) | — |
| Adjusted Shapes | in the .blend (`AC9_Placed_<piece>`) | placed again; **Back to Placed Shape**, **Back to Flat** |
| The garment's last shape | in the .blend (the mesh of `AC9_Garment_<garment>`) | the next run (replaced); **Back to Adjusted Shape** |
| Frames of the run | folder `AC9_ClothSim_jobs` next to the saved .blend | **Delete Frames**; dressing another garment |
| The simulation log | text `AC9_ClothSim_Log` | — |

- Run before saving the .blend and the frames go to a temporary folder and cannot be played back later. Save first.
- Hand only the .blend to another PC and the last shape, kept in the .blend, is still seen and can be gone on from.
  Only the frames cannot be played.

## Layered garments

A dressed garment is in the simulation of another garment as an obstacle that does not move; that is why garments
are dressed from the inside out. Dressing another garment drops the previous garment's frames and keeps only its last
shape.
