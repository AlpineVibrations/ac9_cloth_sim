# NeDO distribution candidate

AC9 builds one extension ZIP for macOS ARM64, Windows x64, and Linux x64. It contains the Blender add-on, bundled assets and guidance. Cloth simulation uses a separate [NeDO Neural Physics 1.6.2 installation](https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2).

The release workflow builds and exercises the ZIP and rehearses a one-entry catalog. The production catalog switches only after the exact tested ZIP is approved for a new release. Previously published catalogs remain readable during the transition.

Local packaged checks passed on Apple Silicon with Blender 5.3.0 using both the NeDO 1.6.2 native backend and the separate NumPy ZIP. The [release verification matrix](docs/nedo_solver.md#release-verification) records the foreground checks and pending coverage for Blender 5.2.0, Windows, and Linux.

Publication approval and readiness are false for this packaging change. The public installation and update check remains pending. See the [publication procedure](ac9_cloth_sim/tools/PUBLISHING.md) and the [NeDO test plan](docs/nedo_solver.md).
