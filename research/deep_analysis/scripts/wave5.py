#!/usr/bin/env python3
"""Reproduce Wave 5's read-only A7III record-cap trace.

The input image is hash-pinned. This script reads the firmware and existing
Wave maps only; it does not modify the image or write generated map files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from capstone import (
    Cs,
    CS_ARCH_ARM,
    CS_MODE_LITTLE_ENDIAN,
    CS_MODE_THUMB,
    CS_OP_MEM,
)

BASE = 0x635C6000
SIZE = 18_449_784
SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
ROOT = Path(__file__).resolve().parents[1]
IMAGE_DEFAULT = (
    Path.home()
    / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image"
    / "dev/nflasha3_unpacked/av-cam.bin"
)

FIELD_OFFSETS = (0x5F3, 0x5F4, 0x5F6, 0x6A2)
STRING_VAS = (
    0x63F8D2C2,  # SET_HSMOVIE_REC_TIME[%d]
    0x63F941DF,  # CheckSetHSmovieRecTime
    0x63EBB595,  # recording_stop_command
    0x63EBBB86,  # recording_stop_comp_v
    0x63EBBB9C,  # recording_stop_comp_a
    0x63ECB13E,
    0x63ECB827,
    0x63ECC865,
    0x63EB4AC6,
    0x63EB4AF7,
)


def hx(value: int) -> str:
    return f"0x{value:08x}"


def read_image(path: Path) -> bytes:
    data = path.expanduser().read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != SIZE or digest != SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(data)} sha256={digest}; "
            f"expected size={SIZE} sha256={SHA256}"
        )
    print(f"[firmware] {path.expanduser()} size={len(data)} sha256={digest}")
    return data


def load_json(path: Path):
    value = json.loads(path.read_text())
    return value


def load_functions() -> tuple[list[dict], dict[int, dict]]:
    functions = load_json(ROOT / "functions.json")
    if not isinstance(functions, list):
        raise SystemExit("functions.json must contain a JSON list")
    return functions, {int(item["va"], 0): item for item in functions}


def make_disassembler() -> Cs:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def decode(data: bytes, md: Cs, start: int, end: int):
    offset = start - BASE
    stop = end - BASE
    if offset < 0 or stop > len(data) or offset > stop:
        raise SystemExit(f"invalid firmware range: {start:#x}..{end:#x}")
    return list(md.disasm(data[offset:stop], start))


def show_range(data: bytes, md: Cs, start: int, end: int) -> None:
    print(f"  [{hx(start)}..{hx(end)})")
    for insn in decode(data, md, start, end):
        offset = insn.address - BASE
        raw = data[offset : offset + insn.size]
        print(
            f"    {hx(insn.address)} {raw.hex(' '):11} "
            f"{insn.mnemonic:9} {insn.op_str}"
        )


def show_meta(by_va: dict[int, dict], va: int) -> None:
    function = by_va.get(va)
    if function is None:
        print(f"  {hx(va)}: UNMAPPED")
        return
    callers = function.get("callers", [])
    callees = function.get("callees", [])
    strings = function.get("string_xrefs", [])
    print(
        f"  {hx(va)} size={function['size']} callers={len(callers)} {callers[:8]} "
        f"callees={len(callees)} {callees[:8]} in_table={function.get('in_table')} "
        f"table_va={function.get('table_va')} strings={strings}"
    )


def field_scan(data: bytes, md: Cs, functions: list[dict]) -> dict[int, list[tuple]]:
    """List direct memory operands at the four state-offset candidates."""
    hits: dict[int, list[tuple]] = {offset: [] for offset in FIELD_OFFSETS}
    for function in functions:
        start = int(function["va"], 0)
        end = start + int(function["size"])
        for insn in decode(data, md, start, end):
            mnemonic = insn.mnemonic.split(".")[0]
            if mnemonic.startswith("str"):
                direction = "W"
            elif mnemonic.startswith("ldr"):
                direction = "R"
            else:
                direction = "?"
            for operand in insn.operands:
                if operand.type != CS_OP_MEM:
                    continue
                offset = operand.mem.disp
                if offset not in hits:
                    continue
                base = md.reg_name(operand.mem.base)
                if base in ("sp", "pc"):
                    continue
                raw = data[insn.address - BASE : insn.address - BASE + insn.size]
                hits[offset].append(
                    (int(function["va"], 0), insn.address, direction,
                     raw.hex(" "), insn.mnemonic, insn.op_str)
                )
    return hits


def normalize_refs(function: dict) -> set[int]:
    refs = set()
    for item in function.get("string_xrefs", []):
        try:
            refs.add(int(item, 0) if isinstance(item, str) else int(item))
        except (TypeError, ValueError):
            continue
    return refs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=IMAGE_DEFAULT)
    args = parser.parse_args()

    data = read_image(args.firmware)
    functions, by_va = load_functions()
    dispatch = load_json(ROOT / "dispatch.json")
    attributed = load_json(ROOT / "command_table_attributed.json")
    md = make_disassembler()

    print("[T1] mapped event-route functions")
    for va in (
        0x636C6B90, 0x636C5BC0, 0x63B34B5C, 0x63B2F08C,
        0x63BB7098, 0x63B591C0, 0x63B61618, 0x63B5EA64,
    ):
        show_meta(by_va, va)
    print("[T1] candidate message fields and event-helper calls")
    show_range(data, md, 0x63B591D0, 0x63B591E6)
    show_range(data, md, 0x636C6CC0, 0x636C6CF0)
    show_range(data, md, 0x636C5BE0, 0x636C5C1A)
    show_range(data, md, 0x63B34B80, 0x63B34B9C)
    show_range(data, md, 0x63B2F0DC, 0x63B2F0F4)
    print("[T1] unanchored helper called with event IDs 0x340/0x341")
    show_range(data, md, 0x63B2DD70, 0x63B2DDF8)
    callback = struct.unpack_from("<I", data, 0x64738ED0 - BASE)[0]
    callback_va = callback & ~1
    dispatch_tables = [
        item for item in dispatch
        if item.get("table_va")
        and int(item["table_va"], 0) == 0x64738ED0
    ]
    slots = attributed.get("slots", []) if isinstance(attributed, dict) else []
    matching_slots = [
        item for item in slots
        if item.get("handler_va")
        and int(item["handler_va"], 0) == callback_va
    ]
    print(
        f"  data {hx(0x64738ED0)} -> {hx(callback)} (Thumb target {hx(callback_va)}); "
        f"dispatch tables at slot={len(dispatch_tables)}, attributed command slots="
        f"{len(matching_slots)}"
    )

    print("[T2] threshold, fallthrough, and unmapped return target")
    show_range(data, md, 0x63B61666, 0x63B61684)
    show_range(data, md, 0x63B616A8, 0x63B616E0)
    show_range(data, md, 0x63B61738, 0x63B61782)
    show_range(data, md, 0x63B617F0, 0x63B617F8)
    show_meta(by_va, 0x63B617F4)
    print("[T2] constructor and alternate +0x5f6 writers")
    show_range(data, md, 0x6361E680, 0x6361E6C4)
    show_range(data, md, 0x639A9E68, 0x639A9EB6)
    show_range(data, md, 0x639B3CD0, 0x639B3D02)
    show_range(data, md, 0x63BA2E44, 0x63BA2E6A)
    show_range(data, md, 0x63D979DE, 0x63D97A16)
    print("[T2] direct readers/writers of candidate state offsets")
    hits = field_scan(data, md, functions)
    for field in FIELD_OFFSETS:
        rows = hits[field]
        print(f"  +{field:#x}: {len(rows)} direct accesses")
        for fn, va, direction, raw, mnemonic, op_str in rows:
            print(
                f"    {hx(va)} {direction} {raw:11} {mnemonic:9} {op_str} "
                f"(function {hx(fn)})"
            )
    print("[T2] flag-copy helper and its direct caller")
    for va in (0x63BB6240, 0x63BD5F40, 0x63BB6554, 0x63DC09D0,
               0x63B615A8, 0x63B63AC4):
        show_meta(by_va, va)
    show_range(data, md, 0x63BB63B0, 0x63BB63D8)
    show_range(data, md, 0x63BD5F90, 0x63BD5FB4)

    print("[T3] HSmovie and stop/duration string xrefs in functions.json")
    show_range(data, md, 0x63B5ED44, 0x63B5ED66)
    for string_va in STRING_VAS:
        owners = [
            hx(int(function["va"], 0))
            for function in functions
            if string_va in normalize_refs(function)
        ]
        print(f"  {hx(string_va)} owners={owners}")


if __name__ == "__main__":
    main()
