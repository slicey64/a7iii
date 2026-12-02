#!/usr/bin/env python3
"""Reproduce the Wave 2.5 static C2 call-chain checks (read-only)."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from collections import deque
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
Vtable = 0x646A8648
ROOT = Path(__file__).resolve().parents[1]
IMAGE_DEFAULT = (
    Path.home()
    / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image"
    / "dev/nflasha3_unpacked/av-cam.bin"
)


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


def load_functions() -> tuple[list[dict], dict[int, dict]]:
    functions = json.loads((ROOT / "functions.json").read_text())
    if not isinstance(functions, list):
        raise SystemExit("functions.json must contain a list")
    return functions, {int(f["va"], 0): f for f in functions}


def make_md() -> Cs:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def disasm(data: bytes, md: Cs, va: int, size: int):
    off = va - BASE
    if off < 0 or off + size > len(data):
        raise SystemExit(f"address outside pinned image: {va:#x}+{size:#x}")
    return list(md.disasm(data[off : off + size], va))


def show(data: bytes, insn) -> None:
    off = insn.address - BASE
    raw = data[off : off + insn.size]
    print(f"  {insn.address:08x}: {raw.hex():8} {insn.mnemonic:9} {insn.op_str}")


def direct_closure(roots: list[int], by_va: dict[int, dict]) -> set[int]:
    seen = set(roots)
    todo = deque(roots)
    while todo:
        va = todo.popleft()
        for target in by_va.get(va, {}).get("callees", []):
            callee = int(target, 0)
            if callee in by_va and callee not in seen:
                seen.add(callee)
                todo.append(callee)
    return seen


def direct_store_hits(
    data: bytes, md: Cs, functions: list[dict], addresses: set[int]
) -> list[tuple[int, int, str, str]]:
    hits = []
    for va in sorted(addresses):
        function = next((f for f in functions if int(f["va"], 0) == va), None)
        if function is None:
            continue
        for insn in disasm(data, md, va, int(function["size"])):
            if not insn.mnemonic.startswith("str"):
                continue
            for op in insn.operands:
                if (
                    op.type == CS_OP_MEM
                    and md.reg_name(op.mem.base) != "sp"
                    and op.mem.disp in (0x36, 0x3A, 0xAA, 0xB2)
                ):
                    hits.append(
                        (insn.address, op.mem.disp, insn.mnemonic, insn.op_str)
                    )
    return hits


def stack_store_overlaps(data: bytes, md: Cs, function: dict, offset: int) -> list:
    """Find explicit scalar STR* writes covering one byte in an SP frame."""
    va = int(function["va"], 0)
    hits = []
    widths = {"strb": 1, "strh": 2, "str": 4, "strd": 8}
    for insn in disasm(data, md, va, int(function["size"])):
        mnemonic = insn.mnemonic.split(".")[0]
        if not mnemonic.startswith("str"):
            continue
        width = widths.get(mnemonic)
        if width is None:
            continue
        for op in insn.operands:
            if op.type != CS_OP_MEM or md.reg_name(op.mem.base) != "sp":
                continue
            start = op.mem.disp
            if start <= offset < start + width:
                hits.append(insn)
    return hits


def find_insn(data: bytes, md: Cs, va: int, size: int, predicate):
    return next((i for i in disasm(data, md, va, size) if predicate(i)), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=IMAGE_DEFAULT)
    args = parser.parse_args()

    data = read_image(args.firmware)
    functions, by_va = load_functions()
    md = make_md()

    setup = by_va[0x636B12E4]
    mode_log = by_va[0x636B199C]
    vtable_methods = [
        f
        for f in functions
        if f.get("in_table") and f.get("table_va") == hex(Vtable)
    ]

    print(
        f"[T1] setup={setup['va']} callers={setup.get('callers')} "
        f"vtable={setup.get('table_va')} mapped-vtable-methods={len(vtable_methods)} "
        f"with-no-direct-callers={sum(not f.get('callers') for f in vtable_methods)}"
    )
    print("[T1] first three vtable words:")
    for index in range(3):
        word = struct.unpack_from("<I", data, Vtable - BASE + index * 4)[0]
        print(f"  {Vtable + index * 4:#010x}: {word:#010x}")
    print("[T1] setup callsite; r0 is the incoming this pointer held in r5:")
    for va in (0x636B12EA, 0x636B175A, 0x636B175C, 0x636B175E, 0x636B1760):
        item = find_insn(data, md, va, 4, lambda _: True)
        if item is None:
            raise SystemExit(f"missing instruction at {va:#x}")
        show(data, item)

    print("[T1] runtime buffer load and primary codec route:")
    for va in (
        0x63C641E2,
        0x63C641E4,
        0x63C641E8,
        0x63C641EC,
        0x63C641FA,
        0x63C641FC,
        0x63C47266,
        0x63C4726A,
        0x6368B800,
        0x6368B80A,
        0x6368B908,
        0x6368B90A,
        0x6368B914,
        0x6368B91A,
    ):
        item = find_insn(data, md, va, 4, lambda _: True)
        if item is None:
            raise SystemExit(f"missing instruction at {va:#x}")
        show(data, item)

    print("[copy] helper conditions and 0xd0-byte source/destination setup:")
    for va in (
        0x63C48E60,
        0x63C48E62,
        0x63C48FAA,
        0x63C48FB2,
        0x63C48FB4,
        0x63C48FB8,
        0x63C48FBA,
        0x63C48FBC,
        0x63C48FBE,
        0x63C48FC2,
    ):
        item = find_insn(data, md, va, 4, lambda _: True)
        if item is None:
            raise SystemExit(f"missing instruction at {va:#x}")
        show(data, item)

    print("[codec] depth read:")
    depth = find_insn(
        data,
        md,
        0x63689918,
        4,
        lambda i: i.mnemonic.startswith("ldrb") and "#0x36" in i.op_str,
    )
    if depth is None:
        raise SystemExit("codec depth load did not match the pinned bytes")
    show(data, depth)

    print("[secondary] direct codec input records:")
    for va in (
        0x636B1906,
        0x636B1908,
        0x636B1C4A,
        0x636B1C50,
        0x636AF83A,
        0x636AF85C,
        0x63C47084,
        0x63C47088,
        0x6368BDB2,
        0x6368BDFE,
        0x6368BE20,
    ):
        item = find_insn(data, md, va, 4, lambda _: True)
        if item is None:
            raise SystemExit(f"missing instruction at {va:#x}")
        show(data, item)

    primary_local = stack_store_overlaps(data, md, by_va[0x63C641DA], 0x42)
    mode_local = stack_store_overlaps(data, md, mode_log, 0x5A)
    print(
        "[stack] scalar STR* stores covering primary sp+0x42="
        f"{len(primary_local)}, mode-log sp+0x5a={len(mode_local)}"
    )
    for item in primary_local + mode_local:
        show(data, item)

    roots = [int(f["va"], 0) for f in vtable_methods]
    closure = direct_closure(roots, by_va)
    stores = direct_store_hits(data, md, functions, closure)
    print(
        f"[writer scan] exact-start direct-call closure of {len(roots)} mapped "
        f"sfmc_enc_timing vtable methods: {len(closure)} functions; "
        f"direct STR* stores at +0x36/+0x3a/+0xaa/+0xb2: {len(stores)}"
    )
    for address, disp, mnemonic, operands in stores:
        print(f"  {address:08x}: +{disp:#x} {mnemonic} {operands}")

    print(
        "[verdict] the tracked runtime pointer P is loaded from [this+0x10], "
        "but the mapped direct-call/vtable data does not identify its allocator, "
        "initializer, or alias to 0x64356e58. No complete writer enumeration "
        "is claimed from offset-only stores."
    )


if __name__ == "__main__":
    main()
