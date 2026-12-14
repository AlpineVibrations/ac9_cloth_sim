# AC9 candidate repository

The release workflow builds one AC9 extension ZIP. The `extension-zip` artifact contains `build.json` and a `repository/` directory with the ZIP, Blender index, and candidate page.

Extract the artifact and serve the repository locally.

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory repository
```

Open `http://127.0.0.1:8765/` with a disposable Blender profile. Follow the candidate page to test extension installation. Check pattern editing and placement with AC9 alone. Install and enable the platform ZIP from the [NeDO 1.6.2 release](https://github.com/Ni-zav/nedo-blender/releases/tag/v1.6.2) for solver tests.

See [publication](PUBLISHING.md) for the separate reviewed process and [the release asset gate](RELEASE_ASSET_GATE.md) for local verification.
