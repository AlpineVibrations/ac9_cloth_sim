# SPDX-License-Identifier: GPL-3.0-or-later
"""Record the one validated Blender ZIP for later promotion of those exact bytes."""
import argparse
import json
from pathlib import Path

from check_release_scope import PACKAGE, validate_archive
from verify_release_assets import digest


def record_build(archive, version):
    validate_archive(archive, version)
    return {
        'version': version,
        'packages': {PACKAGE: {'path': str(archive.resolve()), 'bytes': archive.stat().st_size,
                              'sha256': digest(archive)}},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    record = record_build(args.archive, args.version)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')


if __name__ == '__main__':
    main()
