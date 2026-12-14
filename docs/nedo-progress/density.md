# How mesh density changes the N4 shirt

![Four Blender renders of the same shirt from the front. The 14 mm shirt has softer shoulders. The 10 mm shirt clips more visibly, and the 6 mm shirt bunches up at the chest.](density-front.png)

[Watch the 8-second turntable](density-turntable.mp4) · [Open the four meshes in Blender](density-inspect.blend) · [Return to the gallery](README.md)

**14 mm gives the cleanest drape in this test.** The shoulder tips lie flatter than at 28 mm, and the two long folds below the chest reach the hem. The mannequin still shows through the front on all four shirts. The openings are especially visible at 10 mm. At 6 mm, the cloth gathers around the same spots and the hem pulls to one side.

## What changed

Particle distance controls how closely AC9 places vertices. Each shirt has its own simulated mesh. The wireframes below show the triangles across the same area of the front panel.

![Matching wireframe close-ups of the four simulated meshes, with progressively smaller triangles from left to right.](density-triangles.png)

| Target spacing | Vertices | Triangles | Stitch pairs | Largest final stitch gap |
| ---: | ---: | ---: | ---: | ---: |
| 28 mm | 431 | 720 | 22 | 0.085 mm |
| 14 mm | 1,608 | 2,952 | 40 | 0.058 mm |
| 10 mm | 3,103 | 5,844 | 54 | 0.114 mm |
| 6 mm | 8,480 | 16,378 | 86 | 0.337 mm |

The stitch gaps measure seam closure. They do not measure how far the mannequin pokes through the fabric. The Blender file contains the four final shapes in separate collections. Select a shirt and press Tab to inspect its triangles. The turntable rotates the camera around these static results.

## How to read this test

Each run started from the [fitted N4 shirt at frame 158](n4-settled.png). AC9 Continue used the chosen spacing and ran another 48 drape frames and 20 closing frames, with four substeps and six iterations per frame. The 28 mm control also received those extra frames. The pattern, Cotton Jersey fabric, camera and body stayed fixed. Collisions used the N4 mannequin reduced to 10% of its faces. The renders show the full mannequin. The 6 mm setting is the [AC9 default](../en/features/run.md).

**Sewing from flat panels remains unresolved.** Separate attempts with the original 50-frame sewing stage stopped with a 21.7 mm gap at 14 mm and a 137.9 mm gap at 6 mm. These images show how a fitted shirt responds to refinement. They do not establish that the denser shirts can be sewn from scratch with the N4 settings.

Captured on 2026-12-14 with Blender 5.3.0 on Apple Silicon, AC9 `cc7e308` and NeDO 1.6.2 using the native CPU backend. The temporary preview sessions used a faster collision candidate search. Sampled candidate pairs and their order matched NeDO's original NumPy search. The unmodified 14 mm flat-panel test stopped with the same gap. No installed add-on files or simulation defaults changed.
