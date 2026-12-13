#!/usr/bin/env python3
"""Offline Unicorn gates for RouteFStage3B1.mod and pinned 4.04 images.

Pipeline (binding): Claude does the thinking, Codex does the doing. Disassembly,
decompilation, helper C, builds, and hash pinning are Codex's work. Experiment
design, evidence judgement, and verification stay with Claude. The operator runs
the camera.
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import (
    Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_INTR,
    UC_HOOK_MEM_WRITE,
)
from unicorn.arm_const import (
    UC_ARM_REG_APSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFStage3B1.mod"
SOURCE_PATH = HERE / "route_f_stage3b1.c"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
DEFAULT_LIBMPR = pathlib.Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")

PHYS_DELTA = 0x60000000
DRAM_BASE = 0x60000000
DRAM_SIZE = 0x04800000
FW_BASE = 0x635C6000
FW_PA = FW_BASE - PHYS_DELTA
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
LIB_SIZE = 12_516_292
LIB_SHA256 = "16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d"
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")

RODATA_VA = (
    0x63E34058, 0x63E340BC, 0x63E34120, 0x63E34184, 0x63E341E8, 0x63E3424C,
    0x63E389F0, 0x63E38A18, 0x63E38A40, 0x63E38A68, 0x63E38A90, 0x63E38AB8,
)
RODATA_PA = tuple(va - PHYS_DELTA for va in RODATA_VA)
POINTERS = (
    (0x046A8650, 0x636B12E5, 0x64695D01),
    (0x046A865C, 0x636B17AD, 0x64695E41),
    (0x046A8680, 0x636B199D, 0x64695E4D),
    (0x04717B58, 0x63D56F21, 0x64695F01),
)
ZERO_PA = 0x04695D00
ZERO_VA = ZERO_PA + PHYS_DELTA
ZERO_LEN = 0x380
VT2_PA, VT2_VA, VT2_LEN, VT2_ACTIVE = 0x04695D00, 0x64695D00, 0x100, 88
SCRATCH_PA, SCRATCH_VA, SCRATCH_LEN = 0x04695E00, 0x64695E00, 0x40
PATHA_PA, PATHA_VA, PATHA_LEN, PATHA_ACTIVE = 0x04695E40, 0x64695E40, 0xC0, 180
TRAMP_PA, TRAMP_VA, TRAMP_LEN, TRAMP_ACTIVE = 0x04695F00, 0x64695F00, 0x100, 196
CCH6_PA, CCH6_VA, CCH6_LEN = 0x04696000, 0x64696000, 0x60
LIBMPR_OFFSET = 0x85D7D4
LIBMPR_NEXT_OFFSET = 0x85D7D8
LIBMPR_BASE = 0xB0000000
LIBMPR_MAP_END = 0xB1000000
LIBMPR_VA = LIBMPR_BASE + LIBMPR_OFFSET
LIBMPR_PAGE = LIBMPR_VA & ~0xFFF
LIBMPR_STOCK_WORD = 0x800B6370
LIBMPR_TARGET_WORD = 0x800B6358
LIBMPR_NEXT_WORD = 0x6307F44F
LIBMPR_STOCK_BYTES = bytes.fromhex("70630b804ff40763")
LIBMPR_TARGET_BYTES = bytes.fromhex("58630b804ff40763")

MOD_BASE = 0x0C850000
MOD_MAP_SIZE = 0x10000
STACK_BASE = 0x50000000
STACK_SIZE = 0x20000
STACK_TOP = STACK_BASE + STACK_SIZE - 0x100
LIFE_RET = 0x50500000
LIFE_RET_SIZE = 0x1000
WRAP_RET = 0x50501000
STOCK_THUNK = 0x636B12E4
STOCK_CCH6 = 0x63D56F20

NR_READ, NR_WRITE, NR_OPEN, NR_CLOSE = 3, 4, 5, 6
NR_FSYNC, NR_MPROTECT, NR_PREAD64, NR_PWRITE64 = 118, 125, 180, 181
NR_CACHEFLUSH = 0xF0002
O_RDONLY, O_WRONLY, O_RDWR, O_CREAT, O_APPEND, O_SYNC = 0, 1, 2, 64, 1024, 0x101000
LOG_PATH = "/tmp_bt/mods/route_f_stage3b1.log"
PASS_GROUPS = 0


def pass_group(message: str) -> None:
    global PASS_GROUPS
    PASS_GROUPS += 1
    print(f"[PASS] {PASS_GROUPS}. {message}")


def parse_array(name: str) -> tuple[int, ...]:
    source = SOURCE_PATH.read_text()
    match = re.search(
        rf"static const u32 {re.escape(name)}\[[^\]]+\]\s*=\s*\{{(.*?)\n\}};",
        source, re.S,
    )
    assert match, f"missing C array {name}"
    tokens = list(re.finditer(r"0x([0-9a-fA-F]+)u|(?<![\w])0(?![\w])", match.group(1)))
    values = []
    for token in tokens:
        values.append(int(token.group(1), 16) if token.group(1) else 0)
    return tuple(values)


VT2_WORDS = parse_array("STAGE3B1_VT2")
PATHA_WORDS = parse_array("STAGE3B1_PATHA")
TRAMP_WORDS = parse_array("STAGE3B1_TRAMP")
VT2_BYTES = struct.pack(f"<{len(VT2_WORDS)}I", *VT2_WORDS)
PATHA_BYTES = struct.pack(f"<{len(PATHA_WORDS)}I", *PATHA_WORDS)
TRAMP_BYTES = struct.pack(f"<{len(TRAMP_WORDS)}I", *TRAMP_WORDS)


def read_word(data: bytes | bytearray, pa: int) -> int:
    return struct.unpack_from("<I", data, pa - FW_PA)[0]


def write_word(data: bytearray, pa: int, value: int) -> None:
    struct.pack_into("<I", data, pa - FW_PA, value)


def c_disasm(code: bytes, address: int):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    return list(md.disasm(code, address))


def check_pinned_images(fw_path: pathlib.Path, lib_path: pathlib.Path):
    firmware = fw_path.read_bytes()
    libmpr = lib_path.read_bytes()
    assert len(firmware) == FW_SIZE
    assert hashlib.sha256(firmware).hexdigest() == FW_SHA256
    assert len(libmpr) == LIB_SIZE
    assert hashlib.sha256(libmpr).hexdigest() == LIB_SHA256
    assert firmware[:16] == LIRO
    for va in RODATA_VA:
        assert struct.unpack_from("<I", firmware, va - FW_BASE)[0] == 0x08700F00
    for pa, stock, _target in POINTERS:
        assert read_word(firmware, pa) == stock
    assert struct.unpack_from("<I", libmpr, LIBMPR_OFFSET)[0] == LIBMPR_STOCK_WORD
    assert struct.unpack_from("<I", libmpr, LIBMPR_NEXT_OFFSET)[0] == LIBMPR_NEXT_WORD
    clean = firmware[ZERO_VA - FW_BASE:ZERO_VA - FW_BASE + ZERO_LEN]
    assert len(clean) == ZERO_LEN and not any(clean)
    print(f"Pinned av-cam.bin: {len(firmware)} B sha256={FW_SHA256}")
    print(f"Pinned libmpr.so: {len(libmpr)} B sha256={LIB_SHA256}")
    print("Pre-images PASS: LIRO; rodata=12/12; .data pointers=4/4; cold window=0x380 zero")
    print("libmpr pre-images PASS: +0x85d7d4=0x800b6370; +0x85d7d8=0x6307f44f")

    before = libmpr[0x85D7D2:0x85D7DC]
    after = bytearray(before)
    after[2:6] = struct.pack("<I", LIBMPR_TARGET_WORD)
    before_dis = c_disasm(before, 0x85D7D2)
    after_dis = c_disasm(bytes(after), 0x85D7D2)
    expected = ["mov.w\tr3, #0xf00", "strh\tr3, [r1]", "mov.w\tr3, #0x870"]
    assert [f"{i.mnemonic}\t{i.op_str}" for i in before_dis] == expected
    assert [f"{i.mnemonic}\t{i.op_str}" for i in after_dis] == [
        "mov.w\tr3, #0xd80", "strh\tr3, [r1]", "mov.w\tr3, #0x870"
    ]
    print("libmpr disassembly [stock -> patched]:")
    for stock_i, target_i in zip(before_dis, after_dis):
        print(f"  0x{stock_i.address:08x}  {stock_i.mnemonic:<8} {stock_i.op_str:<18} -> {target_i.mnemonic} {target_i.op_str}")
    return firmware, libmpr


def check_blob_disassembly() -> None:
    specifications = (
        ("vt2", VT2_BYTES[:VT2_ACTIVE], VT2_VA),
        ("vt5/vt14", PATHA_BYTES[:PATHA_ACTIVE], PATHA_VA),
        ("st3cch[6]", TRAMP_BYTES[:TRAMP_ACTIVE], TRAMP_VA),
    )
    all_lines: dict[str, list[str]] = {}
    for label, code, va in specifications:
        insns = c_disasm(code, va)
        assert insns and insns[-1].address + insns[-1].size == va + len(code), (label, insns[-1])
        fp = [i for i in insns if i.mnemonic.lower().startswith(("v", "f"))]
        assert not fp, f"{label} contains FP/SIMD: {fp}"
        all_lines[label] = [f"0x{i.address:08x}: {i.mnemonic:<8} {i.op_str}" for i in insns]

    # Keep the recorded disassembly focused on the instructions that establish
    # the hook contract; the Unicorn execution below covers every branch path.
    print("Thumb-2 disassembly (contract instructions):")
    for label, indexes in (
        ("vt2", {16, 17, 19, 20, 22, 23, 24, 25}),
        ("vt5/vt14", {13, 27, 29, 34, 35, 37, 38, 45, 48, 54}),
        ("st3cch[6]", {0, 1, 2, 15, 17, 18, 20, 22, 23, 24, 26, 29, 30, 31, 51, 53, 55, 56, 57, 58, 59, 60, 62, 64, 65, 66, 67, 68, 69, 70, 71}),
    ):
        print(f"  [{label}]")
        for index, line in enumerate(all_lines[label]):
            if index in indexes:
                print(f"    {line}")
    pass_group("All three Thumb-2 blobs disassemble and contain zero FP/SIMD instructions")


def load_mod(path: pathlib.Path) -> tuple[bytes, int]:
    raw = path.read_bytes()
    magic, version, _flags, name, code_size, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2
    assert name.split(b"\0", 1)[0] == b"Route F Stage 3B-1"
    assert bss == 0 and hooks == 0 and on_off == off_off
    assert len(raw) >= 68 + code_size
    return raw[68:68 + code_size], on_off


def make_code_camera() -> Uc:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x64695000, 0x2000)
    uc.mem_map(0x636B1000, 0x2000)
    uc.mem_map(0x63D56000, 0x2000)
    uc.mem_map(0x20000000, 0x40000)
    uc.mem_map(WRAP_RET, 0x1000)
    uc.mem_write(VT2_VA, VT2_BYTES)
    uc.mem_write(PATHA_VA, PATHA_BYTES)
    uc.mem_write(TRAMP_VA, TRAMP_BYTES)
    uc.mem_write(STOCK_THUNK, b"\x70\x47")
    uc.mem_write(0x636B17AC, b"\x70\x47")
    uc.mem_write(0x636B199C, b"\x70\x47")
    uc.mem_write(STOCK_CCH6, b"\x70\x47")
    return uc


def run_vt2(wh: int) -> tuple[int, bytes]:
    uc = make_code_camera()
    param, geom = 0x20010000, 0x20011000
    p = bytearray(0x40)
    struct.pack_into("<I", p, 4, geom)
    p[0x14] = 5
    record = bytearray(0x50)
    struct.pack_into("<I", record, 0x38, wh)
    uc.mem_write(param, bytes(p)); uc.mem_write(geom, bytes(record))
    uc.reg_write(UC_ARM_REG_R0, 0x71769CE8)
    uc.reg_write(UC_ARM_REG_R1, param)
    uc.reg_write(UC_ARM_REG_SP, 0x2003F000)
    uc.reg_write(UC_ARM_REG_LR, LIFE_RET | 1)
    uc.emu_start(VT2_VA | 1, LIFE_RET, count=1000)
    got = struct.unpack("<I", uc.mem_read(geom + 0x38, 4))[0]
    scratch = bytes(uc.mem_read(SCRATCH_VA, 0x20))
    return got, scratch


def check_vt2_rewrite() -> None:
    got, scratch = run_vt2(0x08700F00)
    assert got == 0x09000D80
    assert struct.unpack_from("<I", scratch)[0] == 0x13373B10
    hd, _ = run_vt2(0x04380780)
    assert hd == 0x04380780
    pass_group("vt2 rewrites [r1+4]+0x38 0x08700f00 -> 0x09000d80 and leaves 1920x1080 unchanged")


def run_patha(entry_delta: int):
    uc = make_code_camera()
    this_ptr, p_ptr = 0x20013000, 0x20014000
    uc.mem_write(this_ptr + 0x10, struct.pack("<I", p_ptr))
    pbuf = bytearray(0x100)
    pbuf[0x78] = 1
    pbuf[0xB8] = 1
    struct.pack_into("<I", pbuf, 0x94, 0x08700F00)
    struct.pack_into("<I", pbuf, 0x9C, 0x08700F00)
    uc.mem_write(p_ptr, bytes(pbuf))
    seen = []
    trace = []

    def hook(uc2, address, _size, _user_data):
        if PATHA_VA <= address < PATHA_VA + PATHA_ACTIVE or address in (0x636B17AC, 0x636B199C):
            trace.append((address, uc2.reg_read(UC_ARM_REG_R5), uc2.reg_read(UC_ARM_REG_LR)))
        if address in (0x636B17AC, 0x636B199C):
            seen.append((address,
                         struct.unpack("<I", uc2.mem_read(p_ptr + 0x94, 4))[0],
                         struct.unpack("<I", uc2.mem_read(p_ptr + 0x9C, 4))[0]))
            uc2.reg_write(UC_ARM_REG_R0, 0xCAFE0001)

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_R0, this_ptr)
    uc.reg_write(UC_ARM_REG_SP, 0x2003F000)
    uc.reg_write(UC_ARM_REG_LR, WRAP_RET | 1)
    uc.emu_start(PATHA_VA + entry_delta + 1, WRAP_RET, count=3000)
    scratch = struct.unpack("<8I", uc.mem_read(SCRATCH_VA + 0x20, 0x20))
    return uc, p_ptr, seen, scratch, trace


def check_patha_scope() -> None:
    for delta, orig, hit_index in ((0, 0x636B17AC, 0), (0x0C, 0x636B199C, 1)):
        uc, p_ptr, seen, scratch, trace = run_patha(delta)
        assert uc.reg_read(UC_ARM_REG_R0) == 0xCAFE0001
        assert seen == [(orig, 0x08700F00, 0x08700D80)], (delta, seen, trace)
        assert struct.unpack("<I", uc.mem_read(p_ptr + 0x94, 4))[0] == 0x08700F00
        assert struct.unpack("<I", uc.mem_read(p_ptr + 0x9C, 4))[0] == 0x08700F00
        assert scratch[hit_index] == 1 and scratch[1 - hit_index] == 0
        assert scratch[2:6] == (p_ptr, 0x08700F00, 0x08700F00, 0x08700D80)
        assert scratch[7] == 0x08700F00
    # A failed encode gate leaves ValidSize untouched for either wrapper.
    uc = make_code_camera()
    this_ptr, p_ptr = 0x20013000, 0x20014000
    uc.mem_write(this_ptr + 0x10, struct.pack("<I", p_ptr))
    pbuf = bytearray(0x100); pbuf[0x78] = 0
    struct.pack_into("<I", pbuf, 0x94, 0x08700F00)
    struct.pack_into("<I", pbuf, 0x9C, 0x08700F00)
    uc.mem_write(p_ptr, bytes(pbuf))
    uc.reg_write(UC_ARM_REG_R0, this_ptr); uc.reg_write(UC_ARM_REG_SP, 0x2003F000)
    uc.reg_write(UC_ARM_REG_LR, WRAP_RET | 1)
    uc.emu_start(PATHA_VA + 1, WRAP_RET, count=3000)
    assert struct.unpack("<I", uc.mem_read(p_ptr + 0x9C, 4))[0] == 0x08700F00
    pass_group("vt5/vt14 scope ValidSize at P+0x9c to 0x08700d80 during the call, preserve CanvasSize P+0x94, and restore on return")


def run_queue_case(*, count: int, ridx: int, mode: int, wh: int,
                   r0_override: int | None = None, m_override: int | None = None):
    uc = make_code_camera()
    s_sm, m_obj = 0x20011000, 0x20012000
    q_obj = m_obj + 0xB8C0
    elem0, elem1 = 0x20013000, 0x20013100
    elem = elem0 if ridx == 0 else elem1
    uc.mem_write(s_sm, struct.pack("<I", m_obj if m_override is None else m_override))
    q = struct.pack("<5I", count, 0x11111111, ridx, elem0, elem1)
    uc.mem_write(q_obj, q)
    e = bytearray((i * 13 + 7) & 0xFF for i in range(0x28))
    e[4] = mode
    struct.pack_into("<I", e, 8, 0)
    struct.pack_into("<I", e, 0x0C, 0)
    struct.pack_into("<I", e, 0x10, wh)
    uc.mem_write(elem, bytes(e))
    uc.mem_write(CCH6_VA, struct.pack("<I", 0x13373B16) + bytes(CCH6_LEN - 4))
    original_elem = bytes(e)
    original_r0 = s_sm if r0_override is None else r0_override
    original_regs = {
        UC_ARM_REG_R0: original_r0,
        UC_ARM_REG_R1: 0x11112222,
        UC_ARM_REG_R2: 0x22223333,
        UC_ARM_REG_R3: 0x33334444,
        UC_ARM_REG_R4: 0x44445555,
        UC_ARM_REG_R12: 0x12121212,
        UC_ARM_REG_LR: 0x51515151,
    }
    for reg, value in original_regs.items():
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, 0x2003F000)
    uc.reg_write(UC_ARM_REG_APSR, 0xA8000000)
    captured = {}

    def at_original(uc2, address, _size, _user_data):
        if address == STOCK_CCH6:
            captured["pc"] = address
            captured["regs"] = {reg: uc2.reg_read(reg) for reg in original_regs}
            captured["sp"] = uc2.reg_read(UC_ARM_REG_SP)
            captured["apsr"] = uc2.reg_read(UC_ARM_REG_APSR) & 0xF8000000
            uc2.emu_stop()

    uc.hook_add(UC_HOOK_CODE, at_original)
    uc.emu_start(TRAMP_VA | 1, 0, count=4000)
    assert captured.get("pc") == STOCK_CCH6
    for reg, value in original_regs.items():
        assert captured["regs"][reg] == value, (reg, hex(captured["regs"][reg]), hex(value))
    assert captured["sp"] == 0x2003F000
    assert captured["apsr"] == 0xA8000000
    after = struct.unpack("<I", uc.mem_read(elem + 0x10, 4))[0]
    scratch = bytes(uc.mem_read(CCH6_VA, CCH6_LEN))
    return after, scratch, original_elem, bytes(uc.mem_read(q_obj, 0x14)), uc


def check_queue_trampoline() -> None:
    for wh in (0x08700F00, 0x08700D80):
        after, scratch, pre_elem, q_before, uc = run_queue_case(
            count=1, ridx=0, mode=0, wh=wh
        )
        assert after == 0x09000D80
        assert scratch[0:4] == struct.pack("<I", 0x13373B16)
        assert struct.unpack_from("<I", scratch, 4)[0] == 1
        assert struct.unpack_from("<I", scratch, 8)[0] == 0x20011000
        assert struct.unpack_from("<I", scratch, 0x0C)[0] == 0x20012000
        assert struct.unpack_from("<I", scratch, 0x10)[0] == 1
        assert scratch[0x14:0x28] == q_before
        assert scratch[0x28:0x50] == pre_elem
        assert struct.unpack_from("<I", scratch, 0x50)[0] == wh
        assert struct.unpack_from("<I", scratch, 0x54)[0] == 0x09000D80
        assert struct.unpack_from("<I", scratch, 0x58)[0] == 1
        assert struct.unpack_from("<I", scratch, 0x5C)[0] == 0x1337D001
        assert struct.unpack("<II", uc.mem_read(0x20013008, 8)) == (0, 0)

    # count=2 and ridx=1 exercises the second active element path.
    after, scratch, _e, _q, _uc = run_queue_case(count=2, ridx=1, mode=0, wh=0x08700F00)
    assert after == 0x09000D80 and struct.unpack_from("<I", scratch, 0x58)[0] == 1

    cases = (
        (0, 0, 0, 0x08700F00, 0x08700F00, "empty queue"),
        (1, 0, 1, 0x08700F00, 0x08700F00, "non-encode element"),
        (1, 0, 0, 0x04380780, 0x04380780, "non-4K geometry"),
        (3, 0, 0, 0x08700F00, 0x08700F00, "count above two"),
        (1, 2, 0, 0x08700F00, 0x08700F00, "queue index above one"),
    )
    for count, ridx, mode, wh, expected, _label in cases:
        after, scratch, _e, _q, _uc = run_queue_case(count=count, ridx=ridx, mode=mode, wh=wh)
        assert after == expected
        assert struct.unpack_from("<I", scratch, 0x58)[0] == 0
    after, scratch, _e, _q, _uc = run_queue_case(
        count=1, ridx=0, mode=0, wh=0x08700F00, r0_override=0
    )
    assert after == 0x08700F00
    assert struct.unpack_from("<I", scratch, 0x58)[0] == 0
    after, scratch, _e, _q, _uc = run_queue_case(
        count=1, ridx=0, mode=0, wh=0x08700F00, m_override=0
    )
    assert after == 0x08700F00 and struct.unpack_from("<I", scratch, 0x58)[0] == 0
    pass_group("st3cch[6] rewrites only the two guarded 4K words, logs pre/post wh once, preserves r0-r4/r12/lr/sp/APSR, and tail-branches to 0x63d56f20")
    pass_group("st3cch[6] skips non-encode, non-4K, empty-queue, count>2, ridx>1, null-r0, and null-M cases; Adr/Size stay zero")


def mount_bytes(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode("ascii")


def make_life_uc(code: bytes, firmware_window: bytes, lib_bytes: bytes,
                 mounts: bytes, *, fail_pwrite_once_pa: int | None = None,
                 fail_lib_cacheflush_once: bool = False):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(MOD_BASE, MOD_MAP_SIZE)
    uc.mem_write(MOD_BASE, code)
    uc.mem_map(STACK_BASE, STACK_SIZE)
    uc.mem_map(LIFE_RET, LIFE_RET_SIZE)
    uc.mem_map(DRAM_BASE, DRAM_SIZE)
    uc.mem_write(FW_BASE, firmware_window)
    uc.mem_map(LIBMPR_PAGE, 0x2000)
    uc.mem_write(LIBMPR_VA, lib_bytes)
    maps_data = (
        f"{LIBMPR_BASE:08x}-{LIBMPR_MAP_END:08x} r-xp 00000000 00:0c 42 /lib/libmpr.so\n"
    ).encode("ascii")
    streams: dict[int, dict] = {}
    next_fd = [10]
    events: list[tuple] = []
    logs: list[str] = []
    opens: list[tuple[str, int, int]] = []
    lib_writes: list[tuple[int, int, int]] = []
    fail_pwrite_used = [False]
    fail_lib_cf_used = [False]

    def read_cstr(addr: int) -> str:
        value = bytearray()
        while True:
            b = uc.mem_read(addr, 1)[0]
            if not b:
                return value.decode("ascii", "replace")
            value.append(b)
            addr += 1

    def hook_mem_write(_uc, _access, address, size, value, _data):
        if address < LIBMPR_VA + 8 and LIBMPR_VA < address + size:
            lib_writes.append((address, size, value))
            events.append(("libwrite", address, size, value))

    def intr(machine: Uc, intno: int, _data):
        assert intno == 2
        nr = machine.reg_read(UC_ARM_REG_R7)
        r0 = machine.reg_read(UC_ARM_REG_R0)
        r1 = machine.reg_read(UC_ARM_REG_R1)
        r2 = machine.reg_read(UC_ARM_REG_R2)
        r3 = machine.reg_read(UC_ARM_REG_R3)
        r4 = machine.reg_read(UC_ARM_REG_R4)
        r5 = machine.reg_read(UC_ARM_REG_R5)
        if nr == NR_OPEN:
            path = read_cstr(r0)
            opens.append((path, r1, r2))
            if path == "/dev/mem":
                assert r1 == (O_RDWR | O_SYNC)
                kind, data = "devmem", b""
            elif path == "/proc/mounts":
                assert r1 == O_RDONLY
                kind, data = "read", mounts
            elif path == "/proc/self/maps":
                assert r1 == O_RDONLY
                kind, data = "read", maps_data
            elif path == LOG_PATH:
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND | O_SYNC) and r2 == 0o644
                kind, data = "log", bytearray()
            elif path.endswith("/route_f_stage3b1.log"):
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND | O_SYNC) and r2 == 0o644
                kind, data = "log", bytearray()
            else:
                raise AssertionError(f"unexpected open path {path!r}")
            fd = next_fd[0]; next_fd[0] += 1
            streams[fd] = {"kind": kind, "data": data, "offset": 0, "path": path}
            machine.reg_write(UC_ARM_REG_R0, fd)
        elif nr == NR_READ:
            item = streams[r0]
            data = item["data"]
            assert isinstance(data, bytes)
            start = item["offset"]
            # Small reads force /proc parsers to handle split lines.
            amount = min(r2, 11, max(0, len(data) - start))
            machine.mem_write(r1, data[start:start + amount])
            item["offset"] += amount
            events.append(("read", item["path"], amount))
            machine.reg_write(UC_ARM_REG_R0, amount)
        elif nr == NR_PREAD64:
            assert r3 == 0 and r5 == 0
            item = streams[r0]
            assert item["kind"] == "devmem"
            pa, count = r4, r2
            va = pa + PHYS_DELTA
            payload = bytes(machine.mem_read(va, count))
            machine.mem_write(r1, payload)
            events.append(("pread", pa, count))
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_PWRITE64:
            assert r3 == 0 and r5 == 0
            item = streams[r0]
            assert item["kind"] == "devmem"
            pa, count = r4, r2
            payload = bytes(machine.mem_read(r1, count))
            events.append(("pwrite", pa, count, payload))
            if (fail_pwrite_once_pa is not None and not fail_pwrite_used[0] and
                    pa == fail_pwrite_once_pa):
                fail_pwrite_used[0] = True
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            machine.mem_write(pa + PHYS_DELTA, payload)
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_WRITE:
            item = streams[r0]
            assert item["kind"] == "log"
            payload = bytes(machine.mem_read(r1, r2))
            item["data"].extend(payload)
            if payload.endswith(b"\n"):
                decoded = payload.decode("ascii").rstrip("\n")
                logs.append(decoded)
                events.append(("log", item["path"], decoded))
            machine.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_FSYNC:
            item = streams[r0]
            assert item["kind"] == "log"
            events.append(("fsync", item["path"]))
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_MPROTECT:
            assert r0 == LIBMPR_PAGE and r1 == 0x1000 and r2 in (3, 5, 7)
            events.append(("mprotect", r0, r1, r2))
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CACHEFLUSH:
            assert r2 == 0
            events.append(("cacheflush", r0, r1))
            if (fail_lib_cacheflush_once and not fail_lib_cf_used[0] and
                    r0 == LIBMPR_VA):
                fail_lib_cf_used[0] = True
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
            else:
                machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CLOSE:
            item = streams.pop(r0)
            events.append(("close", item["path"]))
            machine.reg_write(UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall nr={nr:#x} r0={r0:#x}")

    uc.hook_add(UC_HOOK_INTR, intr)
    uc.hook_add(UC_HOOK_MEM_WRITE, hook_mem_write)
    return uc, events, logs, opens, lib_writes


def execute_life(code: bytes, firmware_window: bytes, lib_bytes: bytes, on: bool,
                 mounts: bytes, **kwargs):
    uc, events, logs, opens, lib_writes = make_life_uc(
        code, firmware_window, lib_bytes, mounts, **kwargs
    )
    uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
    uc.reg_write(UC_ARM_REG_LR, LIFE_RET | 1)
    uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
    entry = struct.unpack_from("<I", MOD_PATH.read_bytes(), 56)[0]
    uc.emu_start(MOD_BASE + (entry | 1), LIFE_RET, count=10_000_000)
    result = uc.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    output = bytes(uc.mem_read(FW_BASE, FW_SIZE))
    lib_bytes_out = bytes(uc.mem_read(LIBMPR_VA, 8))
    return {
        "result": result, "firmware": output, "lib": lib_bytes_out,
        "events": events, "logs": logs, "opens": opens,
        "lib_writes": lib_writes, "uc": uc,
    }


def check_log_has(logs: list[str], prefix: str) -> str:
    for line in logs:
        if line.startswith(prefix):
            return line
    raise AssertionError(f"missing log prefix {prefix!r}: {logs}")


def stock_live_image(firmware: bytes) -> bytes:
    image = bytearray(firmware)
    image[ZERO_VA - FW_BASE:ZERO_VA - FW_BASE + ZERO_LEN] = bytes(ZERO_LEN)
    return bytes(image)


def check_mount_filter(code: bytes, firmware: bytes) -> None:
    stock = stock_live_image(firmware)
    mounts = mount_bytes(
        "/dev/nflasha10 /tmp vfat rw,sync,dirsync 0 0",
        "tmpfs /run tmpfs rw,nosuid,nodev 0 0",
        "/dev/mtd0 /setting vfat rw,sync 0 0",
    )
    rejected = execute_life(code, stock, LIBMPR_STOCK_BYTES, True, mounts)
    assert rejected["result"] == 0
    assert check_log_has(rejected["logs"], "rfs3b1_sink=") == \
        "rfs3b1_sink=NON-DURABLE reason=no_removable_sd_mount"
    assert "proc_mounts_rw /dev/nflasha10 /tmp vfat" in rejected["logs"]
    assert "proc_mounts_rw /dev/mtd0 /setting vfat" in rejected["logs"]
    assert not any(line.startswith("proc_mounts_rw tmpfs ") for line in rejected["logs"])
    assert not any(path == "/tmp/route_f_stage3b1.log" for path, _flags, _mode in rejected["opens"])
    assert not any(path.endswith("route_f_stage3b0.log") for path, _flags, _mode in rejected["opens"])

    for source, mount, fs in (
        ("/dev/mmcblk0p1", "/av", "vfat"),
        ("/dev/mmcblk0p1", "/mnt/sd", "exfat"),
        ("/dev/sda1", "/mnt/sd", "msdos"),
    ):
        accepted = execute_life(
            code, stock, LIBMPR_STOCK_BYTES, True,
            mount_bytes(f"{source} {mount} {fs} rw,sync 0 0"),
        )
        assert accepted["result"] == 0
        sink = check_log_has(accepted["logs"], "rfs3b1_sink ")
        assert f"mount={mount} source={source} fs={fs}" in sink
        assert f"{mount}/route_f_stage3b1.log" in [path for path, _flags, _mode in accepted["opens"]]
        assert not any("NON-DURABLE" in line for line in accepted["logs"])
    pass_group("mount filter rejects /dev/nflasha10 at /tmp (vfat,rw), accepts mmcblk at /av and /mnt/sd, accepts sd at /mnt/sd, and emits non-virtual rw diagnostics")


def check_lifecycle(code: bytes, firmware: bytes) -> None:
    stock = stock_live_image(firmware)
    mounts = mount_bytes("/dev/mmcblk0p1 /av vfat rw,sync 0 0")
    on = execute_life(code, stock, LIBMPR_STOCK_BYTES, True, mounts)
    assert on["result"] == 0, on["logs"]
    assert "rfs3b1_precheck=PASS" in on["logs"]
    assert "rfs3b1_armed=4/4 rodata=12/12 libmpr=1/1" in on["logs"]
    for pa in RODATA_PA:
        assert read_word(on["firmware"], pa) == 0x09000D80
    for pa, _stock, target in POINTERS:
        assert read_word(on["firmware"], pa) == target
    assert on["firmware"][VT2_PA - FW_PA:VT2_PA - FW_PA + VT2_LEN] == VT2_BYTES
    assert on["firmware"][PATHA_PA - FW_PA:PATHA_PA - FW_PA + PATHA_LEN] == PATHA_BYTES[:PATHA_LEN]
    assert on["firmware"][TRAMP_PA - FW_PA:TRAMP_PA - FW_PA + TRAMP_LEN] == TRAMP_BYTES
    assert read_word(on["firmware"], SCRATCH_PA) == 0x13373B10
    assert read_word(on["firmware"], CCH6_PA) == 0x13373B16
    assert on["lib"] == LIBMPR_TARGET_BYTES
    assert not any(address == LIBMPR_VA + 4 for address, _size, _value in on["lib_writes"])

    allowed_ranges = [(pa, pa + 4) for pa in RODATA_PA]
    allowed_ranges += [(pa, pa + 4) for pa, _stock, _target in POINTERS]
    allowed_ranges.append((ZERO_PA, ZERO_PA + ZERO_LEN))
    for event in on["events"]:
        if event[0] == "pwrite":
            pa, size = event[1], event[2]
            assert any(start <= pa and pa + size <= end for start, end in allowed_ranges), event
    assert not any(event[0] == "pwrite" and event[1] in (0x03E08B3C, 0x03E08B4C)
                   for event in on["events"])

    # Installation ordering: precheck, rodata, code, scratch magics, pointers,
    # mprotect/cacheflush/RX libmpr write, then the durable armed line.
    events = on["events"]
    armed_index = next(i for i, event in enumerate(events)
                       if event[:1] == ("log",) and event[2] == "rfs3b1_armed=4/4 rodata=12/12 libmpr=1/1")
    lib_write_index = next(i for i, event in enumerate(events) if event[0] == "libwrite")
    last_pointer_write = max(i for i, event in enumerate(events)
                             if event[0] == "pwrite" and event[1] in {p[0] for p in POINTERS})
    first_rodata_write = min(i for i, event in enumerate(events)
                             if event[0] == "pwrite" and event[1] in RODATA_PA)
    first_code_write = min(i for i, event in enumerate(events)
                           if event[0] == "pwrite" and VT2_PA <= event[1] < CCH6_PA)
    assert first_rodata_write < first_code_write < last_pointer_write < lib_write_index < armed_index
    lib_ops = [event for event in events if event[0] in ("mprotect", "libwrite", "cacheflush")]
    assert lib_ops[-4:] == [
        ("mprotect", LIBMPR_PAGE, 0x1000, 7),
        ("libwrite", LIBMPR_VA, 4, 0x800B6358),
        ("cacheflush", LIBMPR_VA, LIBMPR_VA + 4),
        ("mprotect", LIBMPR_PAGE, 0x1000, 5),
    ], lib_ops[-4:]
    for index, event in enumerate(events):
        if event[0] == "log":
            assert events[index + 1] == ("fsync", event[1]), (event, events[index + 1])
    pass_group("ON prechecks and arms 12/12 rodata, three blobs, two magics, four pointers, and the one libmpr word in order")

    already = execute_life(code, on["firmware"], on["lib"], True, mounts)
    assert already["result"] == 0
    assert "rfs3b1_already_armed=4/4 rodata=12/12 libmpr=1/1" in already["logs"]
    assert not any(event[0] == "pwrite" for event in already["events"])
    assert not already["lib_writes"]
    pass_group("ON is idempotent when all four pointers, 12 rodata words, code blobs, magics, and libmpr target are intact")

    off = execute_life(code, on["firmware"], on["lib"], False, mounts)
    assert off["result"] == 0, off["logs"]
    assert "rfs3b1_off_snapshot_fsync=PASS" in off["logs"]
    assert "rfs3b1_off=PASS scratch_preserved=1 rodata=12/12" in off["logs"]
    for pa, stock_value, _target in POINTERS:
        assert read_word(off["firmware"], pa) == stock_value
    for pa in RODATA_PA:
        assert read_word(off["firmware"], pa) == 0x08700F00
    for pa, length in ((VT2_PA, VT2_LEN), (PATHA_PA, PATHA_LEN), (TRAMP_PA, TRAMP_LEN)):
        assert off["firmware"][pa - FW_PA:pa - FW_PA + length] == bytes(length)
    assert off["firmware"][SCRATCH_PA - FW_PA:SCRATCH_PA - FW_PA + SCRATCH_LEN] == \
        on["firmware"][SCRATCH_PA - FW_PA:SCRATCH_PA - FW_PA + SCRATCH_LEN]
    assert off["firmware"][CCH6_PA - FW_PA:CCH6_PA - FW_PA + CCH6_LEN] == \
        on["firmware"][CCH6_PA - FW_PA:CCH6_PA - FW_PA + CCH6_LEN]
    assert off["lib"] == LIBMPR_STOCK_BYTES
    for event in off["events"]:
        if event[0] == "pwrite":
            pa, size = event[1], event[2]
            assert any(start <= pa and pa + size <= end for start, end in allowed_ranges), event
    rawblk = list(dict.fromkeys(line for line in off["logs"] if line.startswith("rawblk ")))
    assert len(rawblk) == 10, rawblk
    assert len(rawblk[0].split()) == 7
    assert rawblk[0].startswith("rawblk vt_scratch 64695e00 ")
    assert rawblk[4].startswith("rawblk st3cch6 64696000 ")

    # OFF event order: restore pointers and libmpr; log snapshots and fsync;
    # then clear only code blobs and restore the 12 .rodata words.
    ev = off["events"]
    first_pointer_restore = min(i for i, e in enumerate(ev)
                                if e[0] == "pwrite" and e[1] in {p[0] for p in POINTERS})
    last_pointer_restore = max(i for i, e in enumerate(ev)
                               if e[0] == "pwrite" and e[1] in {p[0] for p in POINTERS})
    lib_restore = next(i for i, e in enumerate(ev) if e[0] == "libwrite")
    first_raw = next(i for i, e in enumerate(ev)
                     if e[0] == "log" and e[2].startswith("rawblk "))
    snapshot_fsync = max(i for i, e in enumerate(ev)
                         if e[0] == "fsync" and i < next(j for j, e2 in enumerate(ev)
                             if e2[0] == "log" and e2[2] == "rfs3b1_off_snapshot_fsync=PASS"))
    first_code_clear = min(i for i, e in enumerate(ev)
                           if e[0] == "pwrite" and e[1] in (VT2_PA, PATHA_PA, TRAMP_PA))
    first_row_restore = min(i for i, e in enumerate(ev)
                            if e[0] == "pwrite" and e[1] in RODATA_PA)
    assert first_pointer_restore <= last_pointer_restore < lib_restore < first_raw
    assert snapshot_fsync < first_code_clear < first_row_restore
    off_again = execute_life(code, off["firmware"], off["lib"], False, mounts)
    assert off_again["result"] == 0, off_again["logs"]
    assert off_again["firmware"] == off["firmware"]
    assert off_again["lib"] == LIBMPR_STOCK_BYTES
    assert "rfs3b1_off=PASS scratch_preserved=1 rodata=12/12" in off_again["logs"]
    for event in off_again["events"]:
        if event[0] == "pwrite":
            pa, size = event[1], event[2]
            assert any(start <= pa and pa + size <= end for start, end in allowed_ranges), event
    pass_group("OFF restores pointers and libmpr first, logs 10 rawblk lines and fsyncs, clears blobs, preserves scratch, restores rodata, and is idempotent")

    # A dirty final byte is a hard refusal before any RAM mutation.
    dirty = bytearray(stock)
    dirty[ZERO_VA - FW_BASE + ZERO_LEN - 1] = 0xA5
    refused = execute_life(code, bytes(dirty), LIBMPR_STOCK_BYTES, True, mounts)
    assert refused["result"] < 0
    assert any("rfs3b1_precheck_zero=DIRTY va=6469607f value=000000a5" == line for line in refused["logs"])
    assert not any(event[0] == "pwrite" for event in refused["events"])
    assert refused["firmware"] == bytes(dirty)
    pass_group("ON refuses dirty last byte 0x6469607f without any /dev/mem write")

    # Inject a pointer-publish error and a libmpr cacheflush error; both paths
    # must restore the complete initial image and the stock library word.
    for options in (
        {"fail_pwrite_once_pa": POINTERS[3][0]},
        {"fail_lib_cacheflush_once": True},
    ):
        failed = execute_life(code, stock, LIBMPR_STOCK_BYTES, True, mounts, **options)
        assert failed["result"] < 0
        assert "rfs3b1_rollback=PASS" in failed["logs"]
        assert failed["firmware"] == stock
        assert failed["lib"] == LIBMPR_STOCK_BYTES
        for event in failed["events"]:
            if event[0] == "pwrite":
                pa, size = event[1], event[2]
                assert any(start <= pa and pa + size <= end for start, end in allowed_ranges), event
    pass_group("Pointer-publication and libmpr-cacheflush errors both run full verified rollback")


def main() -> int:
    fw_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    lib_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LIBMPR
    firmware, _lib = check_pinned_images(fw_path, lib_path)
    code, _entry = load_mod(MOD_PATH)
    check_blob_disassembly()
    check_vt2_rewrite()
    check_patha_scope()
    check_queue_trampoline()
    check_mount_filter(code, firmware)
    check_lifecycle(code, firmware)
    print(f"All {PASS_GROUPS}/{PASS_GROUPS} RouteFStage3B1 Unicorn check groups passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
