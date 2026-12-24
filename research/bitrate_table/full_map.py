#!/usr/bin/env python3
"""Print all pinned FW 4.04 bitrate rows with raw words and decoded values."""

import argparse
from pathlib import Path

from map_bitrate_table import DEFAULT_FIRMWARE, load_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    args = parser.parse_args()
    rows, digest = load_rows(args.firmware)
    print(f"binary SHA-256: {digest}")
    print("idx VA         res_raw   profile level mode     GOP M/N/2N class target_raw target_Mbps cpb1 peak_raw peak_Mbps +0x48")
    for row in rows:
        print(
            f"{row['index']:02d} {row['va']} {row['resolution_raw']} "
            f"{row['profile_idc']} {row['level_idc']} {row['mode_raw']} "
            f"{row['gop_m']:>2}/{row['gop_n']:>2}/{str(row['gop_2n']):>3} {row['class_raw']} "
            f"{row['target_raw']} {row['target_mbps']:9.3f} {row['cpb1_exponent']} "
            f"{row['peak_raw']} {row['peak_mbps']:9.3f} {row['field_48_raw']}"
        )


if __name__ == "__main__":
    main()
