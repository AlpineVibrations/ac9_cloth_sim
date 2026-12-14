# Release asset verification

`build_distribution.py` records the filename, size, and SHA-256 of the validated AC9 extension. `check_release_scope.py --phase packages` compares the test record with the ZIP and verifies its contents.

During authorized publication, the publisher checks the protected release tag, reviewed CI artifact, catalog index, and retained asset history. After the normal GitHub release is visible, it downloads the ZIP anonymously and checks the release state and bytes before updating the public catalog.

`verify_release_assets.py --build build.json --assets downloaded.json --existing publication-ledger.json` runs that last comparison offline. The assets input is an array with one record labeled `extension`, including `url`, `download_path`, `release_published`, and `release_draft`. Supply the retained publication ledger, or an explicit empty array for a first publication. A retained asset URL must keep its recorded hash.
