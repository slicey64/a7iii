#!/usr/bin/env python3
"""Print selected full 0x64-byte AVC records from pinned A7 III FW 4.04."""

import argparse
import json
from pathlib import Path

from map_bitrate_table import COUNT, DEFAULT_FIRMWARE, load_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indices", metavar="INDEX", type=int, nargs="*", default=[0, 2, 10, 15, 17, 30, 52])
    parser.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    args = parser.parse_args()
    rows, digest = load_rows(args.firmware)
    if any(index < 0 or index >= COUNT for index in args.indices):
        parser.error(f"record indices must be in 0..{COUNT - 1}")
    print(f"binary SHA-256: {digest}")
    for index in args.indices:
        print(json.dumps(rows[index], indent=2))


if __name__ == "__main__":
    main()
