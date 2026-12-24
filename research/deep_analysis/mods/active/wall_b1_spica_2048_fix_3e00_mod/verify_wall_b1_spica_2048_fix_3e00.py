#!/usr/bin/env python3
"""Capstone and Unicorn verification for WallB1Spica2048Fix3e00.mod."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_SP

from build_wall_b1_spica_2048_fix_3e00 import (
    DISASM_END,
    DISASM_START,
    EXPECTED_TARGETS,
    FW_BASE,
    FW_SHA256,
    FW_SIZE,
    PAGE_PA,
    PAGE_SIZE,
    PAGE_VA,
    PHYS_DELTA,
    DEFAULT_FIRMWARE,
    normalize_op,
    verify_firmware,
    verify_source_and_stock,
)


DEFAULT_MODULE = Path(__file__).resolve().parents[3] / "WallB1Spica2048Fix3e00.mod"
ENTRY = 0x63A4546C
EMU_END = 0x63A45506
INBOUND_RANGE = (0x63A45470, 0x63A454EE)
BRANCH_MNEMONICS = {
    "b", "beq", "bne", "bhi", "bls", "bgt", "bge", "blt", "ble",
    "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "bal", "cbz", "cbnz", "bl", "blx",
}
MASK14 = 0x3FFF
FIELD14_MASK = MASK14 | (MASK14 << 16)


def instruction_map(code: bytes, base: int) -> dict[int, object]:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    return {ins.address: ins for ins in md.disasm(code, base)}


def print_disassembly(label: str, code: bytes) -> dict[int, object]:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(code, DISASM_START))
    print(f"\n{label} Capstone disassembly {DISASM_START:#010x}..{DISASM_END:#010x}")
    for ins in insns:
        print(f"  {ins.address:08x}: {ins.bytes.hex():<8} {ins.mnemonic:<8} {ins.op_str}")
    return {ins.address: ins for ins in insns}


def patched_firmware(firmware: bytes) -> bytes:
    image = bytearray(firmware)
    for _, va, stock, patched, *_ in EXPECTED_TARGETS:
        offset = va - FW_BASE
        current = int.from_bytes(image[offset:offset + 4], "little")
        if current != stock:
            raise SystemExit(f"stock word changed at {va:#010x}: {current:#010x}")
        image[offset:offset + 4] = patched.to_bytes(4, "little")
    return bytes(image)


def check_target_words(firmware: bytes, patched: bytes) -> None:
    seen = set()
    for index, (page_off, va, stock, value, *_desc) in enumerate(EXPECTED_TARGETS):
        pa = va - PHYS_DELTA
        file_off = va - FW_BASE
        if pa != PAGE_PA + page_off or not (PAGE_PA <= pa < PAGE_PA + PAGE_SIZE):
            raise SystemExit(f"target[{index}] maps outside the exact single page")
        if pa & 3 or file_off % 4:
            raise SystemExit(f"target[{index}] is not 4-byte aligned")
        if (pa, 4) in seen:
            raise SystemExit(f"target[{index}] overlaps another target")
        seen.add((pa, 4))
        before = firmware[file_off:file_off + 4]
        after = patched[file_off:file_off + 4]
        if before != stock.to_bytes(4, "little") or after != value.to_bytes(4, "little"):
            raise SystemExit(f"target[{index}] byte mismatch at VA={va:#010x}")
        print(
            f"Target[{index}] PASS VA={va:#010x} PA={pa:#010x} "
            f"stock={before.hex()} patched={after.hex()} aligned=4"
        )
    if len(seen) != 5:
        raise SystemExit("five distinct target words were not verified")
    if {pa for pa, _ in seen} != {PAGE_PA + off for off, *_ in EXPECTED_TARGETS}:
        raise SystemExit("target page set mismatch")
    print(f"Single-page gate PASS: PA={PAGE_PA:#010x} VA={PAGE_VA:#010x} size={PAGE_SIZE:#x}")


def verify_instruction_set(before: dict[int, object], after: dict[int, object]) -> None:
    for page_off, va, _stock, _patched, mnemonic, stock_op, patched_op in EXPECTED_TARGETS[:4]:
        del page_off
        pre = before.get(va)
        post = after.get(va)
        if pre is None or post is None:
            raise SystemExit(f"Capstone omitted instruction at {va:#010x}")
        if pre.mnemonic.lower() != mnemonic or normalize_op(pre.op_str) != normalize_op(stock_op):
            raise SystemExit(f"stock disassembly mismatch at {va:#010x}: {pre.mnemonic} {pre.op_str}")
        if post.mnemonic.lower() != mnemonic or normalize_op(post.op_str) != normalize_op(patched_op):
            raise SystemExit(f"patched disassembly mismatch at {va:#010x}: {post.mnemonic} {post.op_str}")
        print(f"Instruction gate PASS {va:#010x}: {pre.mnemonic} {pre.op_str} -> {post.mnemonic} {post.op_str}")
    branch_va = EXPECTED_TARGETS[4][1] + 2
    pre = before.get(branch_va)
    post = after.get(branch_va)
    if pre is None or post is None or pre.mnemonic.lower() != "bne" or post.mnemonic.lower() != "bne":
        raise SystemExit("Capstone did not decode target 5 as the expected BNE")
    if normalize_op(pre.op_str) != "#0x63a454c2" or normalize_op(post.op_str) != "#0x63a45494":
        raise SystemExit(f"redirect mismatch: stock={pre.op_str if pre else None}, patched={post.op_str if post else None}")
    print(f"Redirect gate PASS {branch_va:#010x}: {pre.op_str} -> {post.op_str}")
    merge = after.get(0x63A454C0)
    if merge is None or merge.mnemonic.lower() != "b" or normalize_op(merge.op_str) != "#0x63a454e6":
        raise SystemExit("special-case branch no longer merges at 0x63a454e6")
    print("Merge gate PASS: both special cases branch to 0x63a454e6")


def scan_external_branches(firmware: bytes) -> None:
    """Linear-sweep the pinned image as Thumb and check direct inbound branches."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    lo, hi = INBOUND_RANGE
    found = []
    decoded_count = 0
    for ins in md.disasm(firmware, FW_BASE):
        decoded_count += 1
        if lo <= ins.address < hi or ins.mnemonic.lower() not in BRANCH_MNEMONICS:
            continue
        operand = ins.op_str.split(",", 1)[0].strip().lstrip("#")
        try:
            target = int(operand, 0) & ~1
        except ValueError:
            continue
        if lo <= target < hi:
            found.append((ins.address, ins.bytes.hex(), ins.mnemonic, target))
    if found:
        raise SystemExit(f"external branch candidates target {lo:#010x}..{hi:#010x}: {found[:20]}")
    print(
        f"Inbound-branch gate PASS: Thumb linear sweep decoded {decoded_count} instructions; "
        f"external direct targets into {lo:#010x}..{hi:#010x}=0"
    )


def verify_module(path: Path) -> None:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header is truncated")
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2:
        raise SystemExit(f"SMOD magic/version mismatch: {magic:#x}/{version}")
    if name.split(b"\0", 1)[0] != b"Wall B1 Spica 2048 3e00":
        raise SystemExit(f"SMOD name mismatch: {name!r}")
    if flags != 0 or code_size != len(code) or code_size & 3 or bss != 0 or \
            on != off or not (on & 1) or (on & ~1) >= code_size or hooks != 0:
        raise SystemExit(
            f"SMOD flags/size/BSS/lifecycle/hooks mismatch: {flags:#x}/{code_size}/"
            f"{bss}/{on:#x}/{off:#x}/{hooks}"
        )
    if struct.unpack_from("<I", raw, 0x34)[0] != 0:
        raise SystemExit("SMOD reserved header word is nonzero")
    fnv = 0x811C9DC5
    for byte in code:
        fnv = ((fnv ^ byte) * 0x01000193) & 0xFFFFFFFF
    if fnv != code_hash:
        raise SystemExit(f"SMOD code FNV mismatch: {fnv:#x} != {code_hash:#x}")
    if code_size != len(code):
        raise SystemExit("unexpected relocation/trailer overlap after SMOD code")
    print(
        f"SMOD gate PASS: bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()} "
        f"code={code_size} flags={flags:#x} bss={bss} hooks={hooks} relocations=0"
    )


def run_case(code: bytes, width: int, height: int, expect: tuple[int, int, int], label: str):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    code_page = PAGE_VA & ~0xFFF
    uc.mem_map(code_page, PAGE_SIZE)
    uc.mem_write(code_page, code[code_page - FW_BASE:code_page - FW_BASE + PAGE_SIZE])
    fake_base = 0x20000000
    uc.mem_map(fake_base, 0x4000)
    r4 = fake_base
    r5 = fake_base + 0x1000
    mmio = fake_base + 0x2000
    word14_sentinel = 0xD5A3BEEF
    word18_sentinel = 0x96F2A55A
    uc.mem_write(r4 + 0x58, struct.pack("<I", width))
    uc.mem_write(r4 + 0x5C, struct.pack("<I", height))
    uc.mem_write(r5 + 0x30, struct.pack("<I", mmio))
    uc.mem_write(mmio + 0x14, struct.pack("<I", word14_sentinel))
    uc.mem_write(mmio + 0x18, struct.pack("<I", word18_sentinel))
    uc.reg_write(UC_ARM_REG_R4, r4)
    uc.reg_write(UC_ARM_REG_R5, r5)
    uc.reg_write(UC_ARM_REG_SP, fake_base + 0x3F00)
    uc.reg_write(UC_ARM_REG_LR, fake_base + 0x3E01)
    uc.emu_start(ENTRY | 1, EMU_END, count=256)

    got14 = struct.unpack("<I", uc.mem_read(mmio + 0x14, 4))[0]
    got18 = struct.unpack("<I", uc.mem_read(mmio + 0x18, 4))[0]
    width_field, height_field, third_width_field = expect
    expected14 = (word14_sentinel & ~FIELD14_MASK) | width_field | (height_field << 16)
    expected18 = (word18_sentinel & ~(MASK14 << 16)) | (third_width_field << 16)
    if got14 != expected14 or got18 != expected18:
        raise SystemExit(
            f"Unicorn {label} mismatch: MMIO+14={got14:#010x} expected={expected14:#010x}; "
            f"MMIO+18={got18:#010x} expected={expected18:#010x}"
        )
    if (got14 & MASK14, (got14 >> 16) & MASK14, (got18 >> 16) & MASK14) != expect:
        raise SystemExit(f"Unicorn {label}: decoded fields differ from {expect!r}")
    preserved14 = ~(FIELD14_MASK) & 0xFFFFFFFF
    preserved18 = ~(MASK14 << 16) & 0xFFFFFFFF
    if (got14 & preserved14) != (word14_sentinel & preserved14) or \
            (got18 & preserved18) != (word18_sentinel & preserved18):
        raise SystemExit(f"Unicorn {label}: sentinel bits outside BFI fields changed")
    print(
        f"Unicorn PASS {label} input=({width:#x},{height:#x}) "
        f"fields=({width_field:#x},{height_field:#x},{third_width_field:#x}) "
        f"MMIO+14={got14:#010x} MMIO+18={got18:#010x} sentinels=preserved"
    )
    return got14, got18


def verify_exact_off_restore(firmware: bytes, patched: bytes) -> None:
    restored = bytearray(patched)
    for index, (_page_off, va, stock, patched_word, *_desc) in enumerate(EXPECTED_TARGETS):
        file_off = va - FW_BASE
        current = int.from_bytes(restored[file_off:file_off + 4], "little")
        if current != patched_word:
            raise SystemExit(
                f"OFF restore model target[{index}] is not armed: "
                f"{current:#010x} != {patched_word:#010x}"
            )
        restored[file_off:file_off + 4] = stock.to_bytes(4, "little")
    if bytes(restored) != firmware:
        raise SystemExit("OFF restore model did not restore the exact stock image")
    print("ON/OFF gate PASS: source lifecycle contract and exact five-word stock restore")


def selftest(firmware_path: Path, module_path: Path) -> None:
    firmware = verify_firmware(firmware_path)
    patched = patched_firmware(firmware)
    verify_source_and_stock(
        Path(__file__).resolve().parent / "wall_b1_spica_2048_fix_3e00.c",
        firmware,
    )
    check_target_words(firmware, patched)
    verify_exact_off_restore(firmware, patched)
    start_off = DISASM_START - FW_BASE
    end_off = DISASM_END - FW_BASE
    before = print_disassembly("STOCK", firmware[start_off:end_off])
    after = print_disassembly("PATCHED", patched[start_off:end_off])
    verify_instruction_set(before, after)
    scan_external_branches(firmware)
    verify_module(module_path)

    stock_2160 = run_case(firmware, 0x7C0, 0x870, (0x3C00, 0x117, 0x3C00), "stock_1984x2160")
    patched_2160 = run_case(patched, 0x7C0, 0x870, (0x3C00, 0x117, 0x3C00), "patched_1984x2160")
    if stock_2160 != patched_2160:
        raise SystemExit("stock-size path changed under the patch")
    run_case(patched, 0x7C0, 0x800, (0x3E00, 0x100, 0x3E00), "wall_b1_3e00_1984x2048")
    run_case(patched, 0x3C0, 0x438, (0xF00, 0x10E, 0xF00), "generic_960x1080")
    run_case(patched, 0x840, 0x870, (0x2100, 0x21C, 0x2100), "generic_2112x2160")
    print("verify_wall_b1_spica_2048_fix_3e00.py --selftest: PASS")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    parser.add_argument("--module", type=Path, default=DEFAULT_MODULE)
    args = parser.parse_args(argv)
    if not args.selftest:
        parser.error("pass --selftest")
    selftest(args.firmware, args.module)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
