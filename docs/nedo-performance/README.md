# NeDO performance checks

Choose **Preview** or **Quality** above **Simulate** in **AC9 Run**. Quality is the default. Preview keeps initial sewing, shortens gravity and finishing stages, and halves the drape substeps with a minimum of two unless the recipe already uses one. It keeps the same cloth mesh, mannequin and contact settings. Live and Local Sim retain their interactive timing.

![Preview and Quality in Blender, including a close-up of the collar](../nedo-progress/preview-quality.png)

## Blender 5.3 on Apple M1 Pro

These are single paired measurements using NeDO 1.6.2 native CPU. The first row times AC9's Simulate operator from an installed development ZIP in a clean profile. The second times solver steps from the [pre-fitted six-piece test](../nedo-progress/ac9-tutorial.md). Compare across each row because the timing boundaries differ.

| Test | Preview | Quality | Poses checked, Preview / Quality | Final maximum seam gap |
| --- | ---: | ---: | ---: | ---: |
| Installed two-panel shirt, 1,982 triangles | 23.61 s | 29.64 s | 125 / 159 | 0.082 / 0.060 mm |
| Six-piece shirt, 2,312 triangles | 11.87 s | 23.11 s | 125 / 181 | 0.094 / 0.095 mm |

All saved poses cleared the full 13,380-vertex mannequin. The six-piece test also passed after baking and reopening both files with display modifiers enabled. The median final vertex difference between modes was 0.53 mm. The 95th percentile was 2.53 mm and the maximum was 19.34 mm at the front neck band. Judge collars and folds in Quality. These are discrete pose checks.

## Contact handling

AC9 compares evaluated positions, triangles and collider identities each frame. It reuses the stationary mesh and NeDO bridge state when those inputs match. Moving colliders get fresh displacement data, including the first stationary frame after motion. With just this change all saved six-piece coordinates matched the earlier runs in both modes.

NeDO's [native bridge](https://github.com/Ni-zav/nedo-blender/blob/v1.6.2/nedo_sim/core/native_bridge.py) caps its buffers at 2,097,152 pairs. The [joint detector](https://github.com/Ni-zav/nedo-blender/blob/v1.6.2/nedo_sim/core/collision.py) discards body/body matches after that search. On the original six-piece start, the edge buffer filled and returned only 6,736 of 11,276 cloth/body edge candidates.

On saturation [AC9](../../ac9_cloth_sim/nedo_contacts.py) retries the snapshot with the installed native detector. It excludes only body primitives wholly beyond the cloth bounds plus the search radius. It keeps every vertex, partitions body faces and edges if needed, then restores original IDs. The body BVH stays full resolution. If even one partition is too dense the run reports an error. The guard belongs to the AC9 solver instance. The NeDO extension files, other NeDO objects and NumPy backend are unchanged.

The guard depends on the native 1.6.2 detector's cloth-first ordering and private buffer limit. Check those assumptions before upgrading NeDO. Recovering missing contact candidates can change the drape in both modes.

## Metal experiment

The [standalone probe](contact_probe.mm) checks cloth vertices against body faces, body vertices against cloth faces, and edges against edges. It compares sorted pairs including duplicates with the corrected native search. Across seven poses from the earlier six-piece capture both implementations matched all 405,812 candidate pairs in 21 queries.

The same blocked bounding-box search on GCD and Metal took a median of 6.01 ms and 3.12 ms per pose respectively. Each pose sums the median of seven timed dispatches per query type after a warm-up. Times include dispatch and completion, excluding box preparation, sorting and verification. The GPU emits pairs in arbitrary order. A full solver integration would need stable ordering, cloth self-collision and moving-body tests, and end-to-end timings including transfers. The plug-in still uses NeDO's CPU solver.

Repeating the probe on the **corrected Quality drape** matched 405,946 candidate pairs. The medians were 5.21 ms on GCD and 2.73 ms on Metal. On the first pose, which has relatively few contacts, GCD finished in 2.02 ms and Metal in 2.22 ms.

### Reproduce

Run the [tutorial benchmark](../nedo-progress/ac9-tutorial.md#repeat-the-test) from the repository root first. Use its shell variables and a fresh profile for sample capture. A new run may produce different pair counts. Only the standalone probe needs the Apple GPU and Metal SDK.

```sh
BLENDER_USER_RESOURCES="$WORK/probe-profile" "$BLENDER" -b --factory-startup --offline-mode \
  --python-exit-code 1 --python docs/nedo-performance/contact_samples.py -- \
  "$NEDO_ZIP" "$WORK/run/reference.npz" "$WORK/samples.bin"
clang++ -std=c++17 -O3 -fobjc-arc -ffp-contract=off -framework Foundation -framework Metal \
  docs/nedo-performance/contact_probe.mm -o "$WORK/contact_probe"
"$WORK/contact_probe" "$WORK/samples.bin"
```

For the operator regression, run [test_nedo_shirt.py](../../ac9_cloth_sim/tests/test_nedo_shirt.py) once normally and once with `--preview` in separate test profiles. [test_nedo_quality.py](../../ac9_cloth_sim/tests/test_nedo_quality.py) checks timing and cache invalidation. [test_nedo_cloth.py](../../ac9_cloth_sim/tests/test_nedo_cloth.py) forces small partitions and compares every retained pair with an untruncated native query.
