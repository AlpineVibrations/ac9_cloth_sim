# AC9 Cloth Sim

[日本語](README.ja.md)

A Blender add-on for making garments while moving between 2D patterns and 3D clothes.
Draw patterns, sew them together, dress an avatar, and check the silhouette and drape with a physics simulation.
You can also start from existing patterns (BOM.xml, DXF) or a mesh with UV seams.

**[User guide (English)](https://openfashion-labs.github.io/ac9_cloth_sim/) · [説明書（日本語）](https://openfashion-labs.github.io/ac9_cloth_sim/ja/)**

## Requirements and development status

The NeDO build targets Blender 5.2.0 and later on Apple Silicon, Windows x64, and Linux x64. Install NeDO Neural Physics 1.6.2 separately for cloth simulation.
See the [release test matrix](docs/nedo_solver.md#release-verification) for measured results.

This is alpha software. Features and controls may change. Saved .blend files may not open in a later version.

## Installation

**[Installation steps (user guide)](https://openfashion-labs.github.io/ac9_cloth_sim/installation/)** — for the NeDO workflow, install the AC9 ZIP and the separate NeDO ZIP from Blender Preferences.

## Help

See the user guide for usage and troubleshooting. Report bugs through [Issues](https://github.com/openfashion-labs/ac9_cloth_sim/issues).

## License

The add-on itself is free, including commercial use, under [GPL-3.0-or-later](LICENSE). Copyright (C) 2026 OpenFashion.
Third-party components retain their respective terms; see [THIRD_PARTY_NOTICES.txt](ac9_cloth_sim/THIRD_PARTY_NOTICES.txt).
The bundled avatar is [CC0 1.0](ac9_cloth_sim/avatar_LICENSE.txt).
