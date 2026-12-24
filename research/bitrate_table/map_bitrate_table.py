#!/usr/bin/env python3
"""Decode the pinned ILCE-7M3 FW 4.04 AVC mode table from av-cam.bin."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

DEFAULT_FIRMWARE = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
EXPECTED_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
IMAGE_BASE = 0x635C6000
TABLE_VA = 0x63E34054
STRIDE = 0x64
COUNT = 66
OFF = {
    "resolution": 0x04,
    "mode": 0x14,
    "gop_m": 0x1C,
    "gop_n": 0x1E,
    "gop_2n_candidate": 0x20,
    "class": 0x23,
    "header_flag": 0x24,
    "profile_idc": 0x25,
    "level_idc": 0x26,
    "target": 0x38,
    "cpb1": 0x3C,
    "peak": 0x40,
    "field_44_raw": 0x44,
    "field_48_raw": 0x48,
}


def read_u8(data: bytes, va: int) -> int:
    return data[va - IMAGE_BASE]


def read_u16(data: bytes, va: int) -> int:
    return struct.unpack_from("<H", data, va - IMAGE_BASE)[0]


def read_u32(data: bytes, va: int) -> int:
    return struct.unpack_from("<I", data, va - IMAGE_BASE)[0]


def decode_record(data: bytes, index: int) -> dict[str, object]:
    if not 0 <= index < COUNT:
        raise ValueError(f"record index must be 0..{COUNT - 1}")
    base = TABLE_VA + index * STRIDE
    resolution = read_u32(data, base + OFF["resolution"])
    width, height = resolution & 0xFFFF, resolution >> 16
    gop_m = read_u16(data, base + OFF["gop_m"])
    gop_n = read_u16(data, base + OFF["gop_n"])
    gop_candidate = read_u16(data, base + OFF["gop_2n_candidate"])
    class_byte = read_u8(data, base + OFF["class"])
    target_raw = read_u32(data, base + OFF["target"])
    cpb1 = read_u8(data, base + OFF["cpb1"])
    peak_raw = read_u32(data, base + OFF["peak"])
    target_mbps = target_raw / 15625.0
    peak_mbps = peak_raw * (2 ** (cpb1 + 6)) / 1_000_000.0
    gop_is_2n = gop_candidate == 2 * gop_n
    return {
        "index": index,
        "va": f"0x{base:08x}",
        "record_file_offset": f"0x{base - IMAGE_BASE:08x}",
        "resolution_raw": f"0x{resolution:08x}",
        "width": width,
        "height": height,
        "mode_raw": f"0x{read_u32(data, base + OFF['mode']):08x}",
        "gop_m": gop_m,
        "gop_n": gop_n,
        "gop_2n_raw": f"0x{gop_candidate:04x}",
        "gop_2n_relation_holds": gop_is_2n,
        "gop_2n": gop_candidate if gop_is_2n else None,
        "class_raw": f"0x{class_byte:02x}",
        "header_flag_raw": f"0x{read_u8(data, base + OFF['header_flag']):02x}",
        "profile_idc": f"0x{read_u8(data, base + OFF['profile_idc']):02x}",
        "level_idc": f"0x{read_u8(data, base + OFF['level_idc']):02x}",
        "target_raw": f"0x{target_raw:08x}",
        "target_mbps": round(target_mbps, 6),
        "cpb1_exponent": cpb1,
        "peak_raw": f"0x{peak_raw:08x}",
        "peak_mbps": round(peak_mbps, 6),
        "field_44_raw": f"0x{read_u32(data, base + OFF['field_44_raw']):08x}",
        "field_48_raw": f"0x{read_u32(data, base + OFF['field_48_raw']):08x}",
    }


def load_rows(firmware: Path = DEFAULT_FIRMWARE) -> tuple[list[dict[str, object]], str]:
    data = firmware.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError(f"unexpected av-cam.bin SHA-256: {digest}")
    if TABLE_VA - IMAGE_BASE + COUNT * STRIDE > len(data):
        raise ValueError("table bounds exceed the pinned image")
    rows = [decode_record(data, index) for index in range(COUNT)]
    assert all(row["class_raw"] in ("0x04", "0x08") for row in rows)
    assert all(rows[i]["gop_2n_relation_holds"] for i in range(37))
    assert all(not rows[i]["gop_2n_relation_holds"] for i in range(37, COUNT))
    assert {row["cpb1_exponent"] for row in rows} <= {4, 5, 6, 7}
    return rows, digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    parser.add_argument("--json-out", type=Path, help="write the complete decoded record list as JSON")
    args = parser.parse_args()
    rows, digest = load_rows(args.firmware)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "target_model": "A7III-4.04",
            "binary": "av-cam.bin",
            "binary_sha256": digest,
            "table_va": f"0x{TABLE_VA:08x}",
            "table_file_offset": f"0x{TABLE_VA - IMAGE_BASE:08x}",
            "stride": f"0x{STRIDE:x}",
            "count": COUNT,
            "formulas": {
                "target_mbps": "raw(+0x38) / 15625",
                "peak_mbps": "raw(+0x40) * 2^(raw(+0x3c)+6) / 1000000",
                "gop_2n": "u16(+0x20) equals 2*u16(+0x1e) for indices 0..36; relation fails for 37..65",
                "field_48": "raw u32(+0x48); semantic meaning and unit unconfirmed",
            },
            "records": rows,
        }
        args.json_out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"av-cam.bin sha256={digest}")
    print(f"table VA=0x{TABLE_VA:08x} records={COUNT} stride=0x{STRIDE:x}")
    print("idx  base         WxH        profile/level class GOP(M,N,2N?) target/raw peak/raw/CPB1")
    for row in rows:
        gop2 = str(row["gop_2n"]) if row["gop_2n"] is not None else "?"
        print(
            f"{row['index']:02d}  {row['va']} {row['width']}x{row['height']:<4} "
            f"{row['profile_idc']}/{row['level_idc']} {row['class_raw']} "
            f"({row['gop_m']},{row['gop_n']},{gop2}) "
            f"{row['target_mbps']:8.3f}/{row['target_raw']} "
            f"{row['peak_mbps']:8.3f}/{row['peak_raw']}/cpb1={row['cpb1_exponent']}"
        )
    stale = sum(
        round(float(row["peak_mbps"]), 1)
        != round(int(str(row["peak_raw"]), 16) * 8192 / 1_000_000, 1)
        for row in rows
    )
    print(f"records where old raw*8192 peak differs after rounding: {stale}/{COUNT}")
    print("GOP relation: indices 0..36 pass 2N, indices 37..65 fail it; +0x48 retained raw-only")


if __name__ == "__main__":
    main()
