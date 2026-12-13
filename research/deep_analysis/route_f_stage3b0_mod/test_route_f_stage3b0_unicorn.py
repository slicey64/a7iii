#!/usr/bin/env python3
"""Offline Unicorn gates for RouteFStage3B0.mod and the pinned 4.04 binaries."""

import hashlib
import pathlib
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import (
    Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_INTR,
    UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE,
)
from unicorn.arm_const import (
    UC_ARM_REG_APSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFStage3B0.mod"
SOURCE_PATH = HERE / "route_f_stage3b0.c"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
DEFAULT_LIBMPR = pathlib.Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")

PHYS_DELTA = 0x60000000
FW_BASE = 0x035C6000
FW_END = 0x04800000
FW_LEN = FW_END - FW_BASE
DRAM_BASE = 0x60000000
DRAM_END = 0x64800000
DRAM_LEN = DRAM_END - DRAM_BASE
FW_VA = FW_BASE + PHYS_DELTA
ZERO_PA = 0x04695D00
ZERO_VA = ZERO_PA + PHYS_DELTA
ZERO_LEN = 0x480
VT2_PA = 0x04695D00
VT2_VA = VT2_PA + PHYS_DELTA
VTWRAP_PA = 0x04695E40
VTWRAP_VA = VTWRAP_PA + PHYS_DELTA
TRAMP_PA = 0x04695F00
TRAMP_VA = TRAMP_PA + PHYS_DELTA
VT2_LEN = 0x74
VTWRAP_LEN = 0x9C
TRAMP_LEN = 0x100

SLOT_NAMES = ("cch6", "cch7", "vsy6", "vsy7")
SLOT_PA = (0x04696000, 0x04696050, 0x046960A0, 0x046960F0)
SLOT_VA = tuple(pa + PHYS_DELTA for pa in SLOT_PA)
SLOT_MAGIC = tuple(0x13373B00 | i for i in range(4))
TRAMP_OFF = (0x00, 0x28, 0x50, 0x78)
TRAMP_ENTRY = tuple(TRAMP_VA + offset | 1 for offset in TRAMP_OFF)
HELPER_VA = TRAMP_VA + 0xA0

POINTERS = (
    (0x046A8650, 0x636B12E5, 0x64695D01, "vt_sfmc_timing[2]"),
    (0x046A865C, 0x636B17AD, 0x64695E41, "vt_sfmc_timing[5]"),
    (0x046A8680, 0x636B199D, 0x64695E4D, "vt_sfmc_timing[14]"),
    (0x04717B58, 0x63D56F21, 0x64695F01, "st3cch[6]"),
    (0x04717B64, 0x63D56F3D, 0x64695F29, "st3cch[7]"),
    (0x04717978, 0x63D5702D, 0x64695F51, "st3vsy[6]"),
    (0x04717984, 0x63D57049, 0x64695F79, "st3vsy[7]"),
)
RODATA_PA = (
    0x03E34058, 0x03E340BC, 0x03E34120, 0x03E34184, 0x03E341E8,
    0x03E3424C, 0x03E389F0, 0x03E38A18, 0x03E38A40, 0x03E38A68,
    0x03E38A90, 0x03E38AB8,
)
DMM_PA_RANGES = ((0x03DE8ED8, 0x20), (0x03DE8F80, 0x20), (0x03DE9028, 0x20))
SLOT1_PA_RANGES = ((0x0433A378, 4), (0x0433A380, 4))
OTHER_FORBIDDEN_PA = (0x03E08B3C, 0x03E08B4C)

FIRMWARE_SIZE = 18_449_784
FIRMWARE_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
LIBMPR_SIZE = 12_516_292
LIBMPR_SHA256 = "16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d"
LIBMPR_PROTECTED_OFFSET = 0x85D7D4
LIBMPR_STOCK = bytes.fromhex("70630b804ff40763")
LIBMPR_MAP = 0xB0000000
LIBMPR_PAGE = (LIBMPR_MAP + LIBMPR_PROTECTED_OFFSET) & ~0xFFF
LIBMPR_VA = LIBMPR_MAP + LIBMPR_PROTECTED_OFFSET

MOD_BASE = 0x0C850000
MOD_MAP_SIZE = 0x10000
STACK_BASE = 0x50400000
STACK_SIZE = 0x20000
STACK1 = STACK_BASE + 0xF000
STACK2 = STACK_BASE + 0x1F000
RET = 0x50500000
RET_MAP_SIZE = 0x1000
MOCK_RETURN = 0xCAFEBEEF
MOCK_STOCK = bytes.fromhex("4bf6ef60ccf6fe207047")
APSR_FLAGS = 0xA8000000
APSR_MASK = 0xF8000000
GPRS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12,
)

O_RDONLY = 0
O_WRONLY = 1
O_RDWR = 2
O_CREAT = 64
O_APPEND = 1024
O_SYNC = 0x101000
NR_READ = 3
NR_WRITE = 4
NR_OPEN = 5
NR_CLOSE = 6
NR_FSYNC = 118
NR_PREAD64 = 180
NR_PWRITE64 = 181
NR_CACHEFLUSH = 0xF0002
LOG_PATH = "/tmp_bt/mods/route_f_stage3b0.log"
MOUNT_LOG_PATH = "/mnt/runtime-selected/route_f_stage3b0.log"
PASS_GROUPS = 0


def pass_group(message):
    global PASS_GROUPS
    PASS_GROUPS += 1
    print(f"[PASS] {PASS_GROUPS}. {message}")


def read_word(data, pa):
    return struct.unpack_from("<I", data, pa - FW_BASE)[0]


def write_word(data, pa, value):
    struct.pack_into("<I", data, pa - FW_BASE, value)


def firmware_window(firmware):
    assert len(firmware) <= FW_LEN
    result = bytearray(FW_LEN)
    result[:len(firmware)] = firmware
    return result


def parse_array(name):
    source = SOURCE_PATH.read_text()
    match = re.search(
        rf"static const u32 {re.escape(name)}\[\d+\]\s*=\s*\{{(.*?)\}};",
        source, re.S,
    )
    assert match, f"missing C array {name}"
    values = [int(value, 16) for value in re.findall(r"0x([0-9a-fA-F]+)u", match.group(1))]
    return struct.pack(f"<{len(values)}I", *values), values


def load_mod():
    raw = MOD_PATH.read_bytes()
    magic, version, _flags, name, code_size, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2, "bad SMOD v2 header"
    assert name.split(b"\0", 1)[0] == b"Route F Stage 3B-0", f"wrong module name {name!r}"
    assert bss == 0 and hooks == 0, f"expected bss=0/hooks=0, got {bss}/{hooks}"
    assert on_off == off_off, "ON and OFF must share the lifecycle entry"
    assert len(raw) >= 68 + code_size, "truncated SMOD image"
    return raw[68:68 + code_size], on_off


def check_pinned_binaries(fw_path, lib_path):
    firmware = fw_path.read_bytes()
    libmpr = lib_path.read_bytes()
    assert len(firmware) == FIRMWARE_SIZE
    assert hashlib.sha256(firmware).hexdigest() == FIRMWARE_SHA256
    assert len(libmpr) == LIBMPR_SIZE
    assert hashlib.sha256(libmpr).hexdigest() == LIBMPR_SHA256
    window = firmware_window(firmware)

    for pa, stock, target, name in POINTERS:
        actual = read_word(window, pa)
        assert actual == stock, f"{name} stock at {pa:08x}: {actual:08x}"
        assert target != stock
    for pa in RODATA_PA:
        assert read_word(window, pa) == 0x08700F00, f"st=4 word mismatch at {pa:08x}"
    zero_start = ZERO_PA - FW_BASE
    assert window[zero_start:zero_start + ZERO_LEN] == bytes(ZERO_LEN)
    assert libmpr[LIBMPR_PROTECTED_OFFSET:LIBMPR_PROTECTED_OFFSET + 8] == LIBMPR_STOCK
    pass_group(
        f"Pinned binaries: av-cam.bin {len(firmware)} B {FIRMWARE_SHA256}; "
        f"libmpr.so {len(libmpr)} B {LIBMPR_SHA256}; seven stock pointers, "
        "0x480 zero bytes, 12 st=4 words, and protected library bytes"
    )
    return firmware, libmpr, window


def disassemble(data, address):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    result = list(md.disasm(data, address))
    assert sum(item.size for item in result) == len(data), \
        f"undecoded instruction bytes at {address:08x}"
    for item in result:
        assert not item.mnemonic.lower().startswith("v"), \
            f"FP/SIMD instruction at {item.address:08x}: {item.mnemonic}"
    return result


def check_disassembly():
    vt2_bytes, _ = parse_array("STAGE3B0_VT2")
    vtwrap_bytes, _ = parse_array("STAGE3B0_VTWRAP")
    tramp_bytes, _ = parse_array("STAGE3B0_TRAMPS")
    assert len(vt2_bytes) == VT2_LEN
    assert len(vtwrap_bytes) == VTWRAP_LEN
    assert len(tramp_bytes) == TRAMP_LEN

    for index, offset in enumerate(TRAMP_OFF):
        code = tramp_bytes[offset:offset + 0x20]
        instructions = disassemble(code, TRAMP_VA + offset)
        assert any(ins.mnemonic == "bl" and ins.operands for ins in instructions)
        words = struct.unpack_from("<2I", tramp_bytes, offset + 0x20)
        assert words[0] == SLOT_VA[index]
        assert words[1] == POINTERS[index + 3][1]
    helper = disassemble(tramp_bytes[0xA0:0x100], HELPER_VA)
    assert helper[-1].mnemonic == "bx" and helper[-1].op_str == "lr"
    for ins in helper:
        mnemonic = ins.mnemonic.lower()
        if mnemonic.startswith(("str", "stm")):
            assert "[r4" in ins.op_str or ins.op_str.startswith("r4!"), \
                f"helper store escapes its r4 slot: {ins.mnemonic} {ins.op_str}"

    disassemble(vt2_bytes[:0x64], VT2_VA)
    disassemble(vtwrap_bytes[:0x18], VTWRAP_VA)
    disassemble(vtwrap_bytes[0x18:0x40], VTWRAP_VA + 0x18)
    disassemble(vtwrap_bytes[0x4C:0x74], VTWRAP_VA + 0x4C)
    common = disassemble(vtwrap_bytes[0x80:0x9C], VTWRAP_VA + 0x80)
    assert common[-1].mnemonic == "bx"
    pass_group("All four trampolines, the pure helper, and three read-only wrappers decode without FP/SIMD")
    return vt2_bytes, vtwrap_bytes, tramp_bytes


def make_camera(fw_window, vt2_bytes, vtwrap_bytes, tramp_bytes):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(DRAM_BASE, DRAM_LEN)
    uc.mem_write(FW_VA, bytes(fw_window))
    uc.mem_write(VT2_VA, vt2_bytes)
    uc.mem_write(VTWRAP_VA, vtwrap_bytes)
    uc.mem_write(TRAMP_VA, tramp_bytes)
    uc.mem_map(STACK_BASE, STACK_SIZE)
    uc.mem_map(RET, RET_MAP_SIZE)
    uc.mem_write(RET, b"\x70\x47")
    for _pa, stock, _target, _name in POINTERS:
        uc.mem_write(stock & ~1, MOCK_STOCK)
    uc.mem_map(LIBMPR_PAGE, 0x1000)
    uc.mem_write(LIBMPR_VA, LIBMPR_STOCK)
    return uc


def protected_ranges(p_ptr=None, elem_ptr=None, geometry_obj=None):
    ranges = []
    if p_ptr is not None:
        ranges.extend(((p_ptr + 0x94, 4), (p_ptr + 0x9C, 4)))
    if elem_ptr is not None:
        ranges.append((elem_ptr + 0x10, 4))
    if geometry_obj is not None:
        ranges.append((geometry_obj + 0x38, 4))
    ranges.extend((pa + PHYS_DELTA, size) for pa, size in DMM_PA_RANGES)
    ranges.extend((pa + PHYS_DELTA, size) for pa, size in SLOT1_PA_RANGES)
    ranges.extend((pa + PHYS_DELTA, 4) for pa in RODATA_PA)
    ranges.extend((pa + PHYS_DELTA, 4) for pa in OTHER_FORBIDDEN_PA)
    ranges.append((LIBMPR_VA, 8))
    return ranges


def overlaps_any(addresses, ranges):
    for start, length in ranges:
        if any(start <= address < start + length for address in addresses):
            return True, (start, length)
    return False, None


def install_memory_hooks(uc):
    writes = []
    reads = []

    def on_write(_uc, _access, address, size, _value, _data):
        if DRAM_BASE <= address and address + size <= DRAM_END:
            writes.append((address, size))
        elif LIBMPR_VA <= address and address + size <= LIBMPR_VA + 8:
            writes.append((address, size))

    def on_read(_uc, _access, address, size, _value, _data):
        if DRAM_BASE <= address and address + size <= DRAM_END:
            reads.append((address, size))

    uc.hook_add(UC_HOOK_MEM_WRITE, on_write)
    uc.hook_add(UC_HOOK_MEM_READ, on_read)
    return writes, reads


def set_initial_registers(uc, *, r0, r1=0x11111111, sp=STACK1, flags=APSR_FLAGS):
    values = [r0, r1, 0x22222222, 0x33333333, 0x44444444,
              0x55555555, 0x66666666, 0x77777777, 0x88888888,
              0x99999999, 0xAAAAAAAA, 0xBBBBBBBB, 0xCCCCCCCC]
    for reg, value in zip(GPRS, values):
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, RET | 1)
    uc.reg_write(UC_ARM_REG_APSR, flags)
    return {reg: value for reg, value in zip(GPRS, values)} | {
        UC_ARM_REG_SP: sp,
        UC_ARM_REG_LR: RET | 1,
        UC_ARM_REG_APSR: flags,
    }


def install_stock_checker(uc, initial, expected_stock):
    stock_seen = []
    helper_sp = []
    stock_addresses = {stock & ~1 for stock in expected_stock}

    def on_code(machine, address, _size, _data):
        if address == HELPER_VA:
            helper_sp.append(machine.reg_read(UC_ARM_REG_SP))
        if address in stock_addresses:
            actual = {reg: machine.reg_read(reg) for reg in GPRS}
            actual[UC_ARM_REG_SP] = machine.reg_read(UC_ARM_REG_SP)
            actual[UC_ARM_REG_LR] = machine.reg_read(UC_ARM_REG_LR)
            actual[UC_ARM_REG_APSR] = machine.reg_read(UC_ARM_REG_APSR)
            for reg, value in initial.items():
                if reg == UC_ARM_REG_APSR:
                    assert actual[reg] & APSR_MASK == value & APSR_MASK
                else:
                    assert actual[reg] == value, \
                        f"register {reg} changed before stock at {address:08x}"
            assert actual[UC_ARM_REG_SP] % 8 == 0
            stock_seen.append(address)

    uc.hook_add(UC_HOOK_CODE, on_code)
    return stock_seen, helper_sp


def prepare_queue(uc, slot_id, *, count=1, ridx=0, elem0=0x64130000,
                  elem1=0x64130100, s_sm=0x64121000, m_obj=0x64122000,
                  status=0, counter=0, latch=0, scratch_pattern=None,
                  arg1=0x64151000, geometry_obj=0x64152000):
    q_obj = m_obj + 0xB8C0
    uc.mem_write(s_sm, struct.pack("<I", m_obj))
    q_bytes = struct.pack("<5I", count, 0xAABBCCDD, ridx, elem0, elem1)
    uc.mem_write(q_obj, q_bytes)

    def elem_bytes(seed, byte_status):
        raw = bytearray(((seed + i * 7) & 0xFF) for i in range(0x28))
        raw[4] = byte_status
        struct.pack_into("<I", raw, 0x10, 0x08700F00 + seed)
        return bytes(raw)

    elem0_bytes = elem_bytes(0x10, status)
    elem1_bytes = elem_bytes(0x50, 0)
    if elem0:
        uc.mem_write(elem0, elem0_bytes)
    if elem1:
        uc.mem_write(elem1, elem1_bytes)
    uc.mem_write(arg1, struct.pack("<II", 0xA1A2A3A4, geometry_obj))
    uc.mem_write(geometry_obj, bytes((0x80 + i) & 0xFF for i in range(0x80)))

    base = SLOT_VA[slot_id]
    raw = bytearray((scratch_pattern if scratch_pattern is not None else bytes(0x50)))
    struct.pack_into("<I", raw, 0x00, SLOT_MAGIC[slot_id])
    struct.pack_into("<I", raw, 0x04, counter)
    struct.pack_into("<I", raw, 0x10, latch)
    uc.mem_write(base, bytes(raw))
    return {
        "s_sm": s_sm, "m": m_obj, "q": q_obj,
        "q_bytes": q_bytes, "elem0": elem0, "elem1": elem1,
        "elem0_bytes": elem0_bytes, "elem1_bytes": elem1_bytes,
        "scratch": base, "status": status, "arg1": arg1,
        "geometry_obj": geometry_obj,
    }


def expected_capture(slot_id, fixture, count_value=1):
    out = bytearray(0x50)
    struct.pack_into("<I", out, 0x00, SLOT_MAGIC[slot_id])
    struct.pack_into("<I", out, 0x04, count_value)
    struct.pack_into("<I", out, 0x08, fixture["s_sm"])
    struct.pack_into("<I", out, 0x0C, fixture["m"])
    struct.pack_into("<I", out, 0x10, 1)
    out[0x14:0x28] = fixture["q_bytes"]
    source_elem = fixture["elem1_bytes"] if struct.unpack_from("<I", fixture["q_bytes"], 8)[0] else fixture["elem0_bytes"]
    out[0x28:0x50] = source_elem
    return bytes(out)


def run_queue_slot(fw_window, code_bytes, slot_id, *, count=1, ridx=0,
                   elem0=0x64130000, elem1=0x64130100, s_sm=0x64121000,
                   m_obj=0x64122000, m_null=False, r0_null=False, status=0,
                   counter=0, latch=0, scratch_pattern=None, flags=APSR_FLAGS):
    uc = make_camera(fw_window, VT2_BYTES, VTWRAP_BYTES, code_bytes)
    fixture = prepare_queue(
        uc, slot_id, count=count, ridx=ridx, elem0=elem0, elem1=elem1,
        s_sm=s_sm, m_obj=m_obj, status=status, counter=counter, latch=latch,
        scratch_pattern=scratch_pattern,
    )
    if m_null:
        uc.mem_write(s_sm, struct.pack("<I", 0))
    initial_snapshot = bytes(uc.mem_read(SLOT_VA[slot_id] + 8, 0x48))
    r0_value = 0 if r0_null else s_sm
    writes, reads = install_memory_hooks(uc)
    initial_regs = set_initial_registers(
        uc, r0=r0_value, r1=fixture["arg1"], flags=flags
    )
    stock_seen, helper_sp = install_stock_checker(
        uc, initial_regs, [POINTERS[slot_id + 3][1]]
    )
    uc.emu_start(TRAMP_ENTRY[slot_id], RET, count=10000)
    assert uc.reg_read(UC_ARM_REG_PC) == RET, f"slot {SLOT_NAMES[slot_id]} did not return"
    assert uc.reg_read(UC_ARM_REG_R0) == MOCK_RETURN
    assert stock_seen == [POINTERS[slot_id + 3][1] & ~1]
    assert helper_sp and all(value % 8 == 0 for value in helper_sp)
    return {
        "uc": uc, "fixture": fixture, "writes": writes, "reads": reads,
        "stock_seen": stock_seen, "helper_sp": helper_sp,
        "initial_snapshot": initial_snapshot,
    }


def byte_set(events):
    return {address + offset for address, size in events for offset in range(size)}


def assert_only_slot_writes(slot_id, events, *, p_ptr, elem_ptr,
                            geometry_obj, extra_ranges=()):
    addresses = byte_set(events)
    own_start = SLOT_VA[slot_id]
    own = set(range(own_start, own_start + 0x50))
    extra = {address for start, length in extra_ranges
             for address in range(start, start + length)}
    bad = addresses - own - extra
    assert not bad, f"{SLOT_NAMES[slot_id]} wrote outside its scratch: {sorted(bad)[:8]}"
    protected_hit, protected = overlaps_any(
        addresses, protected_ranges(
            p_ptr=p_ptr, elem_ptr=elem_ptr, geometry_obj=geometry_obj
        )
    )
    assert not protected_hit, f"wrote protected range {protected}"
    assert not any(LIBMPR_VA <= address < LIBMPR_VA + 8 for address in addresses)
    return addresses


def check_read_only_and_disjointness(fw_window, vt2_bytes, vtwrap_bytes, tramp_bytes):
    global VT2_BYTES, VTWRAP_BYTES
    VT2_BYTES, VTWRAP_BYTES = vt2_bytes, vtwrap_bytes
    slot_writes = []
    slot_reads = []
    capture_fixtures = []

    for slot_id in range(4):
        result = run_queue_slot(fw_window, tramp_bytes, slot_id)
        fixture = result["fixture"]
        active_elem = fixture["elem1"] if struct.unpack_from(
            "<I", fixture["q_bytes"], 8
        )[0] else fixture["elem0"]
        addresses = assert_only_slot_writes(
            slot_id, result["writes"], p_ptr=0x64150000,
            elem_ptr=active_elem, geometry_obj=fixture["geometry_obj"],
        )
        slot_writes.append(addresses)
        slot_reads.append(byte_set(result["reads"]))
        expected = expected_capture(slot_id, result["fixture"])
        actual = bytes(result["uc"].mem_read(SLOT_VA[slot_id], 0x50))
        assert actual == expected, (
            f"{SLOT_NAMES[slot_id]} snapshot differs:\n"
            f"expected {expected.hex()}\nactual   {actual.hex()}"
        )
        capture_fixtures.append(result["fixture"])

    for i in range(4):
        for j in range(i + 1, 4):
            assert not slot_writes[i] & slot_writes[j]
            assert not slot_reads[i] & slot_writes[j], \
                f"{SLOT_NAMES[i]} reads addresses writable by {SLOT_NAMES[j]}"
            assert not slot_reads[j] & slot_writes[i], \
                f"{SLOT_NAMES[j]} reads addresses writable by {SLOT_NAMES[i]}"

    # Read-only timing wrappers: each keeps its own capture words, and slot 2
    # has the explicitly allocated one-time P+0x7c copy.
    p_ptr = 0x64150000
    p_data = bytearray(0xC0)
    for i in range(len(p_data)):
        p_data[i] = (i * 13 + 7) & 0xFF
    struct.pack_into("<I", p_data, 0x94, 0x12345678)
    struct.pack_into("<I", p_data, 0x9C, 0x87654321)
    arg1 = 0x64151000
    geometry_obj = 0x64152000
    protected = protected_ranges(p_ptr=p_ptr, geometry_obj=geometry_obj)
    wrapper_writes = []

    wrapper_specs = (
        ("vt2", VT2_VA | 1, 0x636B12E5, 0x64695E00, 0x13373B02, True),
        ("vt5", VTWRAP_VA | 1, 0x636B17AD, 0x64695E10, 0x13373B05, False),
        ("vt14", VTWRAP_VA + 0x0C | 1, 0x636B199D, 0x64695E20, 0x13373B0E, False),
    )
    for label, entry, stock, scratch, magic, copy_state in wrapper_specs:
        uc = make_camera(fw_window, vt2_bytes, vtwrap_bytes, tramp_bytes)
        uc.mem_write(p_ptr, bytes(p_data))
        uc.mem_write(arg1, struct.pack("<II", 0xA1A2A3A4, geometry_obj))
        geometry_before = bytes(uc.mem_read(geometry_obj + 0x38, 4))
        writes, _reads = install_memory_hooks(uc)
        initial = set_initial_registers(uc, r0=p_ptr, r1=arg1, sp=STACK1)
        stock_seen, _helper_sp = install_stock_checker(uc, initial, [stock])
        uc.emu_start(entry, RET, count=10000)
        assert uc.reg_read(UC_ARM_REG_PC) == RET
        assert uc.reg_read(UC_ARM_REG_R0) == MOCK_RETURN
        assert stock_seen == [stock & ~1]
        addresses = byte_set(writes)
        allowed = set(range(scratch, scratch + 0x10))
        extras = ()
        if copy_state:
            copy_base = 0x64696140
            allowed |= set(range(copy_base, copy_base + 0x40))
            extras = ((copy_base, 0x40),)
            assert bytes(uc.mem_read(copy_base, 0x3C)) == bytes(p_data[0x7C:0xB8])
            assert struct.unpack("<I", uc.mem_read(copy_base + 0x3C, 4))[0] == 1
        assert addresses <= allowed, f"{label} wrote outside its allocated observation bytes"
        assert not overlaps_any(addresses, protected)[0], f"{label} wrote a protected address"
        assert uc.mem_read(geometry_obj + 0x38, 4) == geometry_before
        assert not any(LIBMPR_VA <= address < LIBMPR_VA + 8 for address in addresses)
        assert struct.unpack("<4I", uc.mem_read(scratch, 16)) == (
            magic, 0x12345678, 0x87654321, 1
        )
        assert uc.mem_read(p_ptr + 0x94, 4) == struct.pack("<I", 0x12345678)
        assert uc.mem_read(p_ptr + 0x9C, 4) == struct.pack("<I", 0x87654321)
        if copy_state:
            first_copy = bytes(uc.mem_read(copy_base, 0x40))
            changed_source = bytes((0xE0 + i) & 0xFF for i in range(0x3C))
            uc.mem_write(p_ptr + 0x7C, changed_source)
            writes.clear()  # Exclude the host-side fixture update above.
            second_initial = set_initial_registers(
                uc, r0=p_ptr, r1=arg1, sp=STACK1
            )
            second_seen, _second_helper_sp = install_stock_checker(
                uc, second_initial, [stock]
            )
            uc.emu_start(entry, RET, count=10000)
            second_addresses = byte_set(writes)
            assert second_seen == [stock & ~1]
            assert bytes(uc.mem_read(copy_base, 0x40)) == first_copy
            assert not any(copy_base <= address < copy_base + 0x40
                           for address in second_addresses), \
                "vt[2] rewrote its one-time P+0x7c latch"
            assert second_addresses <= set(range(scratch, scratch + 0x10))
            addresses |= second_addresses
        wrapper_writes.append(addresses)
        _ = extras

    for i in range(len(wrapper_writes)):
        for j in range(i + 1, len(wrapper_writes)):
            assert not wrapper_writes[i] & wrapper_writes[j], \
                "timing wrappers share writable observation bytes"

    pass_group(
        "All queue trampolines and timing wrappers write only allocated scratch; "
        "P geometry, [r1+4]+0x38, elem, DMM, Slot 1, .rodata, core words, "
        "and library bytes stay read-only"
    )
    pass_group(
        "The four queue write sets are pairwise disjoint and no slot reads another slot's writable range"
    )
    pass_group(
        "Each trampoline preserves r0-r4, r12, lr, SP, APSR and stock-call inputs; "
        "the original thunk result returns unchanged with 8-byte alignment"
    )
    return tramp_bytes


def check_guard_latch(fw_window, tramp_bytes):
    global VT2_BYTES, VTWRAP_BYTES
    cases = (
        ("count-zero", {"count": 0}),
        ("count-too-large", {"count": 3}),
        ("ridx-too-large", {"count": 2, "ridx": 2}),
        ("elem-null", {"count": 1, "elem0": 0}),
        ("element-status", {"status": 1}),
        ("r0-null", {"r0_null": True}),
        ("M-null", {"m_null": True}),
    )
    for label, kwargs in cases:
        result = run_queue_slot(fw_window, tramp_bytes, 1, counter=7, **kwargs)
        base = SLOT_VA[1]
        before = result["initial_snapshot"]
        after = bytes(result["uc"].mem_read(base + 8, 0x48))
        assert after == before, f"{label} changed the private snapshot"
        assert struct.unpack("<I", result["uc"].mem_read(base + 4, 4))[0] == 8
        assert byte_set(result["writes"]) == set(range(base + 4, base + 8)), \
            f"{label} wrote capture data"

    # The first good event captures. A later tick increments only the private
    # counter and leaves the first channel-creation snapshot byte-exact.
    result = run_queue_slot(fw_window, tramp_bytes, 0)
    uc = result["uc"]
    base = SLOT_VA[0]
    first = bytes(uc.mem_read(base, 0x50))
    fixture = result["fixture"]
    fixture["q_bytes"] = struct.pack("<5I", 2, 0x11223344, 1, fixture["elem0"], fixture["elem1"])
    uc.mem_write(fixture["q"], fixture["q_bytes"])
    replacement = bytearray(fixture["elem1_bytes"])
    replacement[0] ^= 0x55
    fixture["elem1_bytes"] = bytes(replacement)
    uc.mem_write(fixture["elem1"], bytes(replacement))
    later_writes = []

    def capture_writes(_uc, _access, address, size, _value, _data):
        if DRAM_BASE <= address and address + size <= DRAM_END:
            later_writes.append((address, size))

    uc.hook_add(UC_HOOK_MEM_WRITE, capture_writes)
    initial = set_initial_registers(
        uc, r0=fixture["s_sm"], r1=fixture["arg1"]
    )
    stock_seen, _helper_sp = install_stock_checker(uc, initial, [POINTERS[3][1]])
    uc.emu_start(TRAMP_ENTRY[0], RET, count=10000)
    second = bytes(uc.mem_read(base, 0x50))
    assert struct.unpack_from("<I", second, 4)[0] == 2
    assert second[8:] == first[8:], "later hit overwrote a latched capture"
    assert byte_set(later_writes) == set(range(base + 4, base + 8))
    assert stock_seen == [POINTERS[3][1] & ~1]

    # A saturated private counter remains at UINT32_MAX.
    saturated = run_queue_slot(
        fw_window, tramp_bytes, 3, counter=0xFFFFFFFF, latch=1, count=0
    )
    assert struct.unpack("<I", saturated["uc"].mem_read(SLOT_VA[3] + 4, 4))[0] == 0xFFFFFFFF
    assert byte_set(saturated["writes"]) == set(range(SLOT_VA[3] + 4, SLOT_VA[3] + 8))
    pass_group("All guards skip capture; first snapshot latches once, later hits touch only the private counter, and it saturates")


def intersects(pa, count, start, length):
    return pa < start + length and start < pa + count


def run_life(code, entry, on_arg, image, libmpr, *, mounts=None,
             fail_pwrite_pa=None, io_limit=0x1000):
    if mounts is None:
        mounts = (
            b"tmpfs /tmp tmpfs rw,nosuid 0 0\n"
            b"/dev/mtdblock7 /setting jffs2 rw,noatime 0 0\n"
            b"/dev/mmcblk0p1 /mnt/runtime-selected vfat rw,noatime 0 0\n"
            b"/dev/root / squashfs ro,relatime 0 0\n"
        )
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(MOD_BASE, MOD_MAP_SIZE)
    uc.mem_write(MOD_BASE, code)
    uc.mem_map(STACK_BASE, STACK_SIZE)
    uc.mem_map(RET, RET_MAP_SIZE)
    uc.mem_write(RET, b"\x70\x47")
    uc.mem_map(FW_BASE, FW_LEN)
    uc.mem_write(FW_BASE, bytes(image))
    uc.mem_map(LIBMPR_PAGE, 0x1000)
    uc.mem_write(LIBMPR_VA, libmpr[LIBMPR_PROTECTED_OFFSET:LIBMPR_PROTECTED_OFFSET + 8])

    fd_table = {}
    fd_paths = {}
    next_fd = [10]
    mount_pos = [0]
    logs_by_fd = {}
    open_events = []
    io_events = []
    write_events = []
    syscall_events = []
    memory_writes = []
    fail_used = [False]

    def read_cstr(address):
        result = bytearray()
        while True:
            value = uc.mem_read(address, 1)[0]
            if value == 0:
                return result.decode("ascii")
            result.append(value)
            address += 1

    def open_fd(path):
        fd = next_fd[0]
        next_fd[0] += 1
        fd_table[fd] = path
        fd_paths[fd] = path
        if path.endswith("route_f_stage3b0.log"):
            logs_by_fd[fd] = []
        return fd

    def on_mem_write(_machine, _access, address, size, _value, _data):
        if DRAM_BASE <= address and address + size <= DRAM_END:
            memory_writes.append((address, size))

    def on_intr(machine, intno, _data):
        assert intno == 2, f"unexpected interrupt {intno}"
        nr = machine.reg_read(UC_ARM_REG_R7)
        r0 = machine.reg_read(UC_ARM_REG_R0)
        r1 = machine.reg_read(UC_ARM_REG_R1)
        r2 = machine.reg_read(UC_ARM_REG_R2)
        r3 = machine.reg_read(UC_ARM_REG_R3)
        r4 = machine.reg_read(UC_ARM_REG_R4)
        r5 = machine.reg_read(UC_ARM_REG_R5)
        if nr == NR_OPEN:
            path = read_cstr(r0)
            open_events.append((path, r1, r2))
            if path == "/proc/mounts":
                assert r1 == O_RDONLY and r2 == 0
                mount_pos[0] = 0
                machine.reg_write(UC_ARM_REG_R0, open_fd(path))
            elif path == "/dev/mem":
                assert r1 == (O_RDWR | O_SYNC) and r2 == 0
                machine.reg_write(UC_ARM_REG_R0, open_fd(path))
            elif path.endswith("route_f_stage3b0.log"):
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND | O_SYNC)
                assert r2 == 0o644
                machine.reg_write(UC_ARM_REG_R0, open_fd(path))
            else:
                raise AssertionError(f"unexpected open path {path}")
        elif nr == NR_READ:
            assert fd_table.get(r0) == "/proc/mounts"
            chunk = mounts[mount_pos[0]:mount_pos[0] + r2]
            machine.mem_write(r1, chunk)
            mount_pos[0] += len(chunk)
            machine.reg_write(UC_ARM_REG_R0, len(chunk))
        elif nr == NR_CLOSE:
            assert r0 in fd_table, f"close of unknown fd {r0}"
            del fd_table[r0]
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_WRITE:
            assert fd_table.get(r0, "").endswith("route_f_stage3b0.log")
            payload = bytes(machine.mem_read(r1, r2)).decode("ascii")
            assert payload.endswith("\n") and payload.count("\n") == 1
            logs_by_fd[r0].append(payload[:-1])
            syscall_events.append(("write", r0, payload[:-1]))
            machine.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_FSYNC:
            assert fd_table.get(r0, "").endswith("route_f_stage3b0.log")
            syscall_events.append(("fsync", r0))
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_PREAD64:
            assert fd_table.get(r0) == "/dev/mem"
            assert r3 == 0 and r5 == 0
            pa, requested = r4, r2
            io_events.append(("pread", pa, requested))
            count = min(requested, io_limit)
            assert FW_BASE <= pa and pa + count <= FW_END
            offset = pa - FW_BASE
            machine.mem_write(r1, bytes(image[offset:offset + count]))
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_PWRITE64:
            assert fd_table.get(r0) == "/dev/mem"
            assert r3 == 0 and r5 == 0
            pa, requested = r4, r2
            payload = bytes(machine.mem_read(r1, requested))
            io_events.append(("pwrite", pa, requested))
            syscall_events.append(("pwrite", pa, requested))
            write_events.append((pa, requested, payload))
            allowed = any(
                pa >= p and pa + requested <= p + 4
                for p, _stock, _target, _name in POINTERS
            ) or (pa >= ZERO_PA and pa + requested <= ZERO_PA + ZERO_LEN)
            assert allowed, f"unexpected /dev/mem write {pa:08x}+{requested:x}"
            for ro_pa in RODATA_PA:
                assert not intersects(pa, requested, ro_pa, 4), f"wrote .rodata at {ro_pa:08x}"
            for forbidden_pa, length in (
                *DMM_PA_RANGES, *SLOT1_PA_RANGES,
                *((pa0, 4) for pa0 in OTHER_FORBIDDEN_PA),
            ):
                assert not intersects(pa, requested, forbidden_pa, length), \
                    f"wrote forbidden physical address {forbidden_pa:08x}"
            if fail_pwrite_pa is not None and not fail_used[0] and \
                    intersects(pa, requested, fail_pwrite_pa, 4):
                fail_used[0] = True
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            count = min(requested, io_limit)
            offset = pa - FW_BASE
            image[offset:offset + count] = payload[:count]
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_CACHEFLUSH:
            assert r2 == 0 and r1 > r0
            expected_ranges = (
                (VT2_VA, VT2_VA + VT2_LEN),
                (VTWRAP_VA, VTWRAP_VA + VTWRAP_LEN),
                (TRAMP_VA, TRAMP_VA + TRAMP_LEN),
                (ZERO_VA, ZERO_VA + ZERO_LEN),
            )
            assert any(r0 == start and r1 == end for start, end in expected_ranges), \
                f"unexpected cacheflush range {r0:08x}..{r1:08x}"
            machine.reg_write(UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall {nr}")

    uc.hook_add(UC_HOOK_INTR, on_intr)
    uc.hook_add(UC_HOOK_MEM_WRITE, on_mem_write)
    uc.reg_write(UC_ARM_REG_SP, STACK1)
    uc.reg_write(UC_ARM_REG_LR, RET | 1)
    uc.reg_write(UC_ARM_REG_APSR, APSR_FLAGS)
    uc.reg_write(UC_ARM_REG_R0, on_arg)
    uc.emu_start(MOD_BASE + (entry | 1), RET, count=25_000_000)
    assert not fd_table, f"open descriptors remain: {fd_table}"
    result = uc.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    for i, event in enumerate(syscall_events):
        if event[0] == "write":
            assert i + 1 < len(syscall_events) and \
                syscall_events[i + 1] == ("fsync", event[1]), \
                "a log line was not followed immediately by fsync"
    for fd, lines in logs_by_fd.items():
        path = fd_paths[fd]
        assert path.endswith("route_f_stage3b0.log")
    return {
        "result": result, "image": image, "logs": logs_by_fd,
        "fd_paths": fd_paths, "opens": open_events, "io": io_events,
        "writes": write_events, "memory_writes": memory_writes,
        "syscalls": syscall_events, "libmpr": bytes(uc.mem_read(LIBMPR_VA, 8)),
    }


def log_lines_for(res, suffix):
    matches = [lines for fd, lines in res["logs"].items()
               if res["fd_paths"][fd].endswith(suffix)]
    assert matches
    return matches[0]


def check_lifecycle(code, entry, stock_window, libmpr):
    original = bytearray(stock_window)
    on = run_life(code, entry, 1, bytearray(original), libmpr)
    assert on["result"] == 0, on["logs"]
    assert on["libmpr"] == LIBMPR_STOCK
    assert not on["memory_writes"], "lifecycle used direct DRAM stores outside /dev/mem syscalls"
    paths = [path for path, _flags, _mode in on["opens"]]
    assert "/dev/mem" in paths and "/proc/mounts" in paths
    assert LOG_PATH in paths and MOUNT_LOG_PATH in paths
    assert not any("libmpr" in path for path in paths)
    sink_lines = log_lines_for(on, MOUNT_LOG_PATH)
    mirror_lines = log_lines_for(on, LOG_PATH)
    assert sink_lines == mirror_lines
    assert sink_lines[0].startswith("sink mount=/mnt/runtime-selected ")
    assert "source=/dev/mmcblk0p1 fs=vfat opts=rw,noatime" in sink_lines[0]
    assert not any(path.startswith("/setting/") for path, _flags, _mode in on["opens"]), \
        "internal-flash jffs2 mount was attempted before the FAT card"
    assert "why=" in sink_lines[0] and "O_SYNC" in sink_lines[0]
    readbacks = [i for i, line in enumerate(sink_lines) if line.startswith("pointer readback ")]
    assert len(readbacks) == 7 and readbacks == list(range(readbacks[0], readbacks[0] + 7))
    window_line = sink_lines.index("rfs3b0_precheck_zero=PASS (0x480 B)")
    blob_lines = [i for i, line in enumerate(sink_lines)
                  if line.startswith("blob ") and "write_verify=PASS" in line]
    publish_lines = [i for i, line in enumerate(sink_lines)
                     if line.startswith("pointer published ")]
    assert readbacks[-1] < window_line < min(blob_lines) < min(publish_lines)
    assert len(blob_lines) == 3 and len(publish_lines) == 7
    armed_line = sink_lines.index("rfs3b0_armed=7/7")
    assert max(publish_lines) < armed_line
    for pa, _stock, target, _name in POINTERS:
        assert read_word(on["image"], pa) == target
    for pa, _stock, _target, _name in POINTERS:
        assert read_word(on["image"], pa) != 0

    arrays = (
        (VT2_PA, parse_array("STAGE3B0_VT2")[0]),
        (VTWRAP_PA, parse_array("STAGE3B0_VTWRAP")[0]),
        (TRAMP_PA, parse_array("STAGE3B0_TRAMPS")[0]),
    )
    expected_on_writes = [
        (pa, len(blob), blob) for pa, blob in arrays
    ] + [
        (pa, 4, struct.pack("<I", SLOT_MAGIC[index]))
        for index, pa in enumerate(SLOT_PA)
    ] + [
        (pa, 4, struct.pack("<I", target))
        for pa, _stock, target, _name in POINTERS
    ]
    assert on["writes"] == expected_on_writes, \
        "ON wrote outside the three blobs, four private magic words, and seven pointers"
    for pa, blob in arrays:
        off = pa - FW_BASE
        assert bytes(on["image"][off:off + len(blob)]) == blob
    for index, pa in enumerate(SLOT_PA):
        assert read_word(on["image"], pa) == SLOT_MAGIC[index]

    # ON is idempotent while all seven redirects and code blobs are intact.
    second = run_life(code, entry, 1, bytearray(on["image"]), libmpr)
    assert second["result"] == 0 and not second["writes"]
    assert any("active-on" in line for line in log_lines_for(second, LOG_PATH))

    # Runtime mount fallback is logged in the first line and still uses the mirror.
    fallback_mounts = (
        b"tmpfs /tmp tmpfs rw,nosuid 0 0\n"
        b"/dev/mtdblock7 /setting jffs2 rw,noatime 0 0\n"
        b"/dev/root / squashfs ro 0 0\n"
    )
    fallback = run_life(code, entry, 0, bytearray(original), libmpr, mounts=fallback_mounts)
    assert fallback["result"] == 0
    fallback_lines = log_lines_for(fallback, LOG_PATH)
    assert fallback_lines[0] == (
        "rfs3b0_sink=NON-DURABLE path=/tmp_bt/mods/route_f_stage3b0.log "
        "why=no vfat/exfat/msdos rw mount in /proc/mounts; "
        "this sink will not survive a reset"
    )
    assert [path for path, _flags, _mode in fallback["opens"]].count(LOG_PATH) == 1

    # OFF restores pointer words before logging slots and the full P+0x7c block,
    # then explicitly fsyncs before clearing cold blobs.
    off_image = bytearray(on["image"])
    slot_fixtures = []
    for index, pa in enumerate(SLOT_PA):
        block = bytes(((index * 53 + j * 3) & 0xFF) for j in range(0x50))
        off_image[pa - FW_BASE:pa - FW_BASE + 0x50] = block
        slot_fixtures.append(block)
    latch_pa = 0x04696140
    latch_fixture = bytes((0xE0 + j) & 0xFF for j in range(0x40))
    off_image[latch_pa - FW_BASE:latch_pa - FW_BASE + len(latch_fixture)] = latch_fixture
    off = run_life(code, entry, 0, off_image, libmpr)
    assert off["result"] == 0
    assert off["libmpr"] == LIBMPR_STOCK
    for pa, stock, _target, _name in POINTERS:
        assert read_word(off["image"], pa) == stock
    for index, pa in enumerate(SLOT_PA):
        start = pa - FW_BASE
        assert off["image"][start:start + 0x50] == slot_fixtures[index]
    for pa, blob in arrays:
        start = pa - FW_BASE
        assert off["image"][start:start + len(blob)] == bytes(len(blob))
    off_lines = log_lines_for(off, LOG_PATH)
    slot_log_lines = [i for i, line in enumerate(off_lines) if line.startswith("off slot=")]
    assert len(slot_log_lines) == 20
    expected_slot_lines = []
    for index, base_pa in enumerate(SLOT_PA):
        for offset in range(0, 0x50, 0x10):
            block = slot_fixtures[index][offset:offset + 0x10]
            encoded = "".join(f"{byte:08x}" for byte in block)
            expected_slot_lines.append(
                f"off slot={SLOT_NAMES[index]} va={base_pa + PHYS_DELTA + offset:08x} "
                f"bytes={encoded}"
            )
    assert [off_lines[i] for i in slot_log_lines] == expected_slot_lines
    latch_log_lines = [i for i, line in enumerate(off_lines) if line.startswith("off latch va=")]
    assert len(latch_log_lines) == 4
    expected_latch_lines = []
    for offset in range(0, 0x40, 0x10):
        block = latch_fixture[offset:offset + 0x10]
        encoded = "".join(f"{byte:08x}" for byte in block)
        expected_latch_lines.append(
            f"off latch va={latch_pa + PHYS_DELTA + offset:08x} bytes={encoded}"
        )
    assert [off_lines[i] for i in latch_log_lines] == expected_latch_lines
    assert off_lines[latch_log_lines[-1]].startswith("off latch va=64696170 ")
    flush_line = off_lines.index("off snapshots fsync=PASS slots=4 latch=0x40")
    assert max(slot_log_lines + latch_log_lines) < flush_line
    blob_clear_lines = [i for i, line in enumerate(off_lines) if " clear=PASS" in line]
    assert len(blob_clear_lines) == 3 and flush_line < min(blob_clear_lines)
    restore_write = max(i for i, event in enumerate(off["syscalls"])
                        if len(event) > 2 and event[0] == "write"
                        and event[2].startswith("pointer restored-stock "))
    first_snapshot_write = min(i for i, event in enumerate(off["syscalls"])
                               if len(event) > 2 and event[0] == "write"
                               and event[2].startswith("off slot="))
    flush_write = next(i for i, event in enumerate(off["syscalls"])
                       if len(event) > 2 and event[0] == "write"
                       and event[2] == "off snapshots fsync=PASS slots=4 latch=0x40")
    last_latch_write = max(i for i, event in enumerate(off["syscalls"])
                           if len(event) > 2 and event[0] == "write"
                           and event[2].startswith("off latch va="))
    first_blob_clear = next(i for i, event in enumerate(off["syscalls"])
                            if event[0] == "pwrite" and event[1] == VT2_PA)
    assert restore_write < first_snapshot_write
    assert off["syscalls"][flush_write + 1] == ("fsync", off["syscalls"][flush_write][1])
    assert off["syscalls"][last_latch_write + 1][0] == "fsync"
    explicit_flush = off["syscalls"][last_latch_write + 2:flush_write]
    assert len(explicit_flush) == 2 and all(event[0] == "fsync" for event in explicit_flush)
    assert flush_write + 1 < first_blob_clear
    assert off["writes"][:7] == [
        (pa, 4, struct.pack("<I", stock))
        for pa, stock, _target, _name in POINTERS
    ]
    assert off["writes"][7:] == [
        (pa, len(blob), bytes(len(blob))) for pa, blob in arrays
    ], "OFF wrote anything beyond pointer restoration and the three code blobs"

    # Bad stock and dirty-window refusals leave the pointer table stock.
    bad_pointer = bytearray(original)
    write_word(bad_pointer, POINTERS[3][0], 0xDEADBEEF)
    bad = run_life(code, entry, 1, bad_pointer, libmpr)
    assert bad["result"] < 0
    assert all(read_word(bad["image"], pa) == stock for pa, stock, _target, _name in POINTERS)
    assert not any(pa >= ZERO_PA and pa < ZERO_PA + ZERO_LEN for pa, _n, _b in bad["writes"])

    dirty = bytearray(original)
    dirty[ZERO_PA - FW_BASE + ZERO_LEN - 1] = 0xA5
    dirty_result = run_life(code, entry, 1, dirty, libmpr)
    assert dirty_result["result"] < 0 and not dirty_result["writes"]
    assert all(read_word(dirty_result["image"], pa) == stock
               for pa, stock, _target, _name in POINTERS)
    dirty_lines = log_lines_for(dirty_result, LOG_PATH)
    assert "rfs3b0_precheck_zero=DIRTY va=6469617f value=000000a5" in dirty_lines

    # A failed pointer publish restores all seven pointers before clearing the
    # verified-zero window. This exercises the rollback path after code writes.
    failed_publish = run_life(
        code, entry, 1, bytearray(original), libmpr,
        fail_pwrite_pa=POINTERS[-1][0],
    )
    assert failed_publish["result"] < 0
    assert all(read_word(failed_publish["image"], pa) == stock
               for pa, stock, _target, _name in POINTERS)
    assert failed_publish["image"][ZERO_PA - FW_BASE:
                                   ZERO_PA - FW_BASE + ZERO_LEN] == bytes(ZERO_LEN)
    pass_group(
        "ON/OFF ordering and O_SYNC+fsync pass; jffs2 before vfat selects vfat; "
        "no FAT rw mount emits NON-DURABLE reset warning; idempotence, refusal, and rollback pass"
    )


def check_preemption(fw_window, vt2_bytes, vtwrap_bytes, tramp_bytes):
    uc = make_camera(fw_window, vt2_bytes, vtwrap_bytes, tramp_bytes)
    first = prepare_queue(uc, 0, count=1, ridx=0)
    second = prepare_queue(
        uc, 3, count=2, ridx=1, elem0=0x64130000, elem1=0x64130100,
        s_sm=0x64122000, m_obj=0x64123000,
    )
    writes = {"first": [], "second": []}
    reads = {"first": [], "second": []}
    phase = ["first"]
    paused = [False]
    expected = {}
    stock_seen = []
    first_regs = set_initial_registers(uc, r0=first["s_sm"], sp=STACK1)
    expected["first"] = first_regs

    def on_write(_machine, _access, address, size, _value, _data):
        if DRAM_BASE <= address and address + size <= DRAM_END:
            writes[phase[0]].append((address, size))

    def on_read(_machine, _access, address, size, _value, _data):
        if DRAM_BASE <= address and address + size <= DRAM_END:
            reads[phase[0]].append((address, size))

    def on_code(machine, address, _size, _data):
        if phase[0] == "first" and not paused[0] and address == TRAMP_VA + 0xDC:
            paused[0] = True
            machine.emu_stop()
        if address in (POINTERS[3][1] & ~1, POINTERS[6][1] & ~1):
            expected_regs = expected[phase[0]]
            for reg, value in expected_regs.items():
                actual = machine.reg_read(reg)
                if reg == UC_ARM_REG_APSR:
                    assert actual & APSR_MASK == value & APSR_MASK
                else:
                    assert actual == value
            assert machine.reg_read(UC_ARM_REG_SP) % 8 == 0
            stock_seen.append((phase[0], address))

    uc.hook_add(UC_HOOK_MEM_WRITE, on_write)
    uc.hook_add(UC_HOOK_MEM_READ, on_read)
    uc.hook_add(UC_HOOK_CODE, on_code)
    uc.emu_start(TRAMP_ENTRY[0], RET, count=10000)
    assert paused[0] and uc.reg_read(UC_ARM_REG_PC) == TRAMP_VA + 0xDC
    saved = {reg: uc.reg_read(reg) for reg in GPRS}
    saved[UC_ARM_REG_SP] = uc.reg_read(UC_ARM_REG_SP)
    saved[UC_ARM_REG_LR] = uc.reg_read(UC_ARM_REG_LR)
    saved[UC_ARM_REG_APSR] = uc.reg_read(UC_ARM_REG_APSR)
    saved[UC_ARM_REG_PC] = uc.reg_read(UC_ARM_REG_PC)

    phase[0] = "second"
    # Run the interrupting slot on the interrupted stack, below the first
    # trampoline's live frame, as a nested preemption would.
    second_regs = set_initial_registers(
        uc, r0=second["s_sm"], sp=saved[UC_ARM_REG_SP], flags=0x58000000
    )
    expected["second"] = second_regs
    uc.emu_start(TRAMP_ENTRY[3], RET, count=10000)
    assert uc.reg_read(UC_ARM_REG_R0) == MOCK_RETURN

    phase[0] = "first"
    for reg, value in saved.items():
        uc.reg_write(reg, value)
    uc.emu_start(saved[UC_ARM_REG_PC] | 1, RET, count=10000)
    assert uc.reg_read(UC_ARM_REG_R0) == MOCK_RETURN
    assert stock_seen == [
        ("second", POINTERS[6][1] & ~1),
        ("first", POINTERS[3][1] & ~1),
    ]

    expected_first = expected_capture(0, first)
    expected_second = expected_capture(3, second, 1)
    assert bytes(uc.mem_read(SLOT_VA[0], 0x50)) == expected_first
    assert bytes(uc.mem_read(SLOT_VA[3], 0x50)) == expected_second
    first_writes = byte_set(writes["first"])
    second_writes = byte_set(writes["second"])
    assert first_writes <= set(range(SLOT_VA[0], SLOT_VA[0] + 0x50))
    assert second_writes <= set(range(SLOT_VA[3], SLOT_VA[3] + 0x50))
    assert not first_writes & second_writes
    assert not byte_set(reads["first"]) & second_writes
    assert not byte_set(reads["second"]) & first_writes
    assert struct.unpack("<I", uc.mem_read(SLOT_VA[0] + 4, 4))[0] == 1
    assert struct.unpack("<I", uc.mem_read(SLOT_VA[3] + 4, 4))[0] == 1
    pass_group("A second slot runs at the first helper's mid-capture pause; both private snapshots and counters stay consistent")


def main():
    fw_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    lib_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LIBMPR
    firmware, libmpr, stock_window = check_pinned_binaries(fw_path, lib_path)
    code, entry = load_mod()
    vt2_bytes, vtwrap_bytes, tramp_bytes = check_disassembly()
    check_read_only_and_disjointness(
        stock_window, vt2_bytes, vtwrap_bytes, tramp_bytes
    )
    check_guard_latch(stock_window, tramp_bytes)
    check_lifecycle(code, entry, stock_window, libmpr)
    check_preemption(stock_window, vt2_bytes, vtwrap_bytes, tramp_bytes)
    print(f"All {PASS_GROUPS}/{PASS_GROUPS} RouteFStage3B0 Unicorn groups passed.")


if __name__ == "__main__":
    main()
