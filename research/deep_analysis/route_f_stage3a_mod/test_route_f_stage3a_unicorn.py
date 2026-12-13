#!/usr/bin/env python3
"""Offline Unicorn checks for RouteFStage3A.mod and the supplied 4.04 binaries."""

import hashlib
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFStage3A.mod"
SOURCE_PATH = HERE / "route_f_stage3a.c"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
DEFAULT_LIBMPR = pathlib.Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")
ALT_LIBMPR = pathlib.Path("/home/brennan/a7iii/a7iii/nflasha15_ext/lib/libmpr.so")

PHYS_DELTA = 0x60000000
FW_BASE = 0x035C6000
FW_END = 0x04800000
AVCAM_PHYS = 0x035C6000
G3C_PHYS = 0x0433CCAC

VT_SLOTS = (
    (0x046A8650, 0x636B12E5, 0x64695D01),  # vt_sfmc_timing[2]
    (0x046A865C, 0x636B17AD, 0x64695E41),  # vt_sfmc_timing[5]
    (0x046A8680, 0x636B199D, 0x64695E4D),  # vt_sfmc_timing[14]
    (0x04717B58, 0x63D56F21, 0x64695F01),  # st3cch[6]
    (0x04717B64, 0x63D56F3D, 0x64695F15),  # st3cch[7]
    (0x04717978, 0x63D5702D, 0x64695F29),  # st3vsy[6]
    (0x04717984, 0x63D57049, 0x64695F3D),  # st3vsy[7]
)

STANDBY_SLOT1A_PA = 0x0433A378
STANDBY_SLOT1B_PA = 0x0433A380
SLOT2_PA = 0x04695D00
SLOT2_VA = 0x64695D00
PATHA_PA = 0x04695E40
PATHA_VA = 0x64695E40
QUEUE_PA = 0x04695F00
QUEUE_VA = 0x64695F00
SCRATCH_PA = 0x04695E00
SCRATCH_VA = 0x64695E00
SCRATCH2B_VA = 0x64695E20
ST3SCR_PA = 0x04696000
ST3SCR_VA = 0x64696000
ZERO_CHECK_LEN = 0x320
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")
LOG_PATH = "/tmp_bt/mods/route_f_stage3a.log"

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000
STOCK_STOP = 0x636B12E4
WRAP_RET = 0x50501000

NR_READ = 3
NR_WRITE = 4
NR_OPEN = 5
NR_CLOSE = 6
NR_MPROTECT = 125
NR_PREAD64 = 180
NR_PWRITE64 = 181
NR_CACHEFLUSH = 0xF0002
O_RDONLY = 0
O_WRONLY = 1
O_RDWR = 2
O_CREAT = 64
O_APPEND = 1024
O_SYNC = 0x101000

LIBMPR_OFFSET = 0x85D7D4
LIBMPR_BASE = 0xB0000000
LIBMPR_PGOFF = 0x85D000
LIBMPR_PAGE = 0x1000
LIBMPR_STOCK = bytes.fromhex("70630b804ff40763")
LIBMPR_TARGET = bytes.fromhex("58630b804ff41063")
FIRMWARE_SIZE = 18_449_784
LIBMPR_SIZE = 12_516_292
FIRMWARE_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
LIBMPR_SHA256 = "16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d"
LIBMPR_MAP_PATH = "/" + "p" * 300 + "/libmpr.so"
DROPPED_TARGETS = (
    (0x03DE8ED8, 0x00000F00), (0x03DE8EE0, 0x00000F00),
    (0x03DE8F80, 0x00000F00), (0x03DE8F88, 0x00000F00),
    (0x03DE9028, 0x00000F00), (0x03DE9030, 0x00000F00),
    (0x0433A378, 0x00000000), (0x0433A380, 0x00000000),
)
DROPPED_PAS = tuple(pa for pa, _value in DROPPED_TARGETS)

RODATA = [
    (0x63E34058, 0x08700F00, 0x09000D80),
    (0x63E340BC, 0x08700F00, 0x09000D80),
    (0x63E34120, 0x08700F00, 0x09000D80),
    (0x63E34184, 0x08700F00, 0x09000D80),
    (0x63E341E8, 0x08700F00, 0x09000D80),
    (0x63E3424C, 0x08700F00, 0x09000D80),
    (0x63E389F0, 0x08700F00, 0x09000D80),
    (0x63E38A18, 0x08700F00, 0x09000D80),
    (0x63E38A40, 0x08700F00, 0x09000D80),
    (0x63E38A68, 0x08700F00, 0x09000D80),
    (0x63E38A90, 0x08700F00, 0x09000D80),
    (0x63E38AB8, 0x08700F00, 0x09000D80),
]
RODATA_PA = [(va - PHYS_DELTA, stock, target) for va, stock, target in RODATA]

FORBIDDEN_PA = {
    G3C_PHYS,
    0x635D6106, 0x63957D66, 0x63957FE2,
    0x035D6106, 0x03957D66, 0x03957FE2,
}
ALLOWED_WRITE_RANGES = (
    [(pa, 4) for pa, _stock, _target in RODATA_PA]
    + [(pa, 4) for pa, _stock, _target in VT_SLOTS]
    + [(SLOT2_PA, 88), (PATHA_PA, 180), (QUEUE_PA, 200)]
)
PASS_GROUPS = 0


def pass_group(message):
    global PASS_GROUPS
    PASS_GROUPS += 1
    print(f"[PASS {PASS_GROUPS}] {message}")


def load_mod(path):
    raw = path.read_bytes()
    magic, version, _flags, name, code_size, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2
    assert name.split(b"\0", 1)[0] == b"Route F Stage 3A"
    assert bss == 0 and hooks == 0 and on_off == off_off
    assert len(raw) >= 68 + code_size
    return raw[68:68 + code_size], on_off


def read_word(image, pa):
    return struct.unpack_from("<I", image, pa - FW_BASE)[0]


def write_word(image, pa, value):
    struct.pack_into("<I", image, pa - FW_BASE, value)


def make_firmware_window(firmware):
    assert len(firmware) <= FW_END - FW_BASE
    window = bytearray(FW_END - FW_BASE)
    window[:len(firmware)] = firmware
    return window


def parse_c_words(source_path, array_name):
    source = source_path.read_text()
    match = re.search(rf"static const u32 {re.escape(array_name)}\[[^\]]+\]\s*=\s*\{{(.*?)\n\}};",
                      source, re.S)
    assert match, f"missing {array_name}"
    return tuple(int(v, 16) for v in re.findall(r"0x([0-9a-fA-F]+)u", match.group(1)))


SLOT2_WORDS = parse_c_words(SOURCE_PATH, "STAGE3A_SLOT2_STUB")
SLOT2_BYTES = struct.pack(f"<{len(SLOT2_WORDS)}I", *SLOT2_WORDS)
PATHA_WORDS = parse_c_words(SOURCE_PATH, "STAGE3A_PATHA_WRAPPER")
PATHA_BYTES = struct.pack(f"<{len(PATHA_WORDS)}I", *PATHA_WORDS)
QUEUE_WORDS = parse_c_words(SOURCE_PATH, "STAGE3A_QUEUE_STUB")
QUEUE_BYTES = struct.pack(f"<{len(QUEUE_WORDS)}I", *QUEUE_WORDS)


def check_stock_firmware(fw_path, lib_path):
    firmware = fw_path.read_bytes()
    libmpr = lib_path.read_bytes()
    assert len(firmware) == FIRMWARE_SIZE
    assert len(libmpr) == LIBMPR_SIZE
    assert hashlib.sha256(firmware).hexdigest() == FIRMWARE_SHA256
    assert hashlib.sha256(libmpr).hexdigest() == LIBMPR_SHA256
    window = make_firmware_window(firmware)
    assert window[AVCAM_PHYS - FW_BASE:AVCAM_PHYS - FW_BASE + 16] == LIRO
    for va, stock, _target in RODATA:
        assert read_word(window, va - PHYS_DELTA) == stock
    for pa, stock in DROPPED_TARGETS:
        assert read_word(window, pa) == stock
    for pa, stock, _target in VT_SLOTS:
        assert read_word(window, pa) == stock
    assert window[G3C_PHYS - FW_BASE] == 0
    zero = window[SLOT2_PA - FW_BASE:SLOT2_PA - FW_BASE + ZERO_CHECK_LEN]
    assert len(zero) == ZERO_CHECK_LEN and not any(zero)
    assert libmpr[LIBMPR_OFFSET:LIBMPR_OFFSET + 8] == LIBMPR_STOCK
    pass_group("Pinned av-cam.bin/libmpr sizes, hashes, 12 .rodata words, 7 .data pointers, 8 libmpr bytes, and 0x320 zero window match")
    return firmware, libmpr, window


def minimal_arm_elf(va, code):
    ident = b"\x7fELF" + bytes((1, 1, 1, 0, 0)) + bytes(7)
    shstr = b"\0.text\0.shstrtab\0"
    ehdr = struct.pack(
        "<16sHHIIIIIHHHHHH", ident, 1, 40, 1, va | 1, 0, 0x200,
        0x05000000, len(code), 0, 0, 40, 3, 2,
    )
    text_shdr = struct.pack("<IIIIIIIIII", 1, 1, 0x6, va, 0x100, len(code), 0, 0, 4, 0)
    str_shdr = struct.pack("<IIIIIIIIII", 7, 3, 0, 0, 0x1C0, len(shstr), 0, 0, 1, 0)
    image = bytearray(0x200 + 3 * 40)
    image[:len(ehdr)] = ehdr
    image[0x100:0x100 + len(code)] = code
    image[0x1C0:0x1C0 + len(shstr)] = shstr
    image[0x200 + 40:0x200 + 80] = text_shdr
    image[0x200 + 80:0x200 + 120] = str_shdr
    return bytes(image)


def check_disassembly():
    objdump = shutil.which("llvm-objdump")
    assert objdump
    with tempfile.TemporaryDirectory(prefix="route-f-stage3a-") as td:
        for va, code, reqs in (
            (SLOT2_VA, SLOT2_BYTES, ("push", "ldrh", "cmp.w", "mov.w", "strh", "pop", "ldr.w")),
            (PATHA_VA, PATHA_BYTES, ("push.w", "ldrb.w", "str.w", "blx", "pop.w")),
            (QUEUE_VA, QUEUE_BYTES, ("push", "bl", "pop.w", "ldr.w", "movw", "bx")),
        ):
            elf = pathlib.Path(td) / f"s_{va:x}.elf"
            elf.write_bytes(minimal_arm_elf(va, code))
            res = subprocess.run([objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(elf)],
                                 capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            low = res.stdout.lower()
            for insn in reqs:
                assert insn in low, f"{va:#x} missing {insn!r}"
    pass_group("Slot-2 stub, Path-A wrapper, and Stage-3 queue trampolines/helper disassemble cleanly")


def check_slot2_and_patha_emulation():
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    machine.mem_map(0x64695000, 0x2000)
    machine.mem_write(SLOT2_VA, SLOT2_BYTES)
    machine.mem_write(PATHA_VA, PATHA_BYTES)
    machine.mem_map(0x636B1000, 0x1000)
    machine.mem_map(0x20000000, 0x20000)
    machine.mem_map(WRAP_RET, 0x1000)
    machine.mem_write(SCRATCH_VA, bytes(64))

    # Slot-2 emulation
    param, rec = 0x20010000, 0x20011000
    prm = bytearray(0x40); struct.pack_into("<I", prm, 4, rec); prm[0x14] = 5
    machine.mem_write(param, bytes(prm))
    rec_buf = bytearray(0x50); struct.pack_into("<I", rec_buf, 0x38, 0x08700F00)
    machine.mem_write(rec, bytes(rec_buf))
    machine.reg_write(UC_ARM_REG_R0, 0x71769CE8)
    machine.reg_write(UC_ARM_REG_R1, param)
    machine.reg_write(UC_ARM_REG_SP, 0x2001F000)
    machine.reg_write(UC_ARM_REG_LR, 0x63C5D18F)
    machine.emu_start(SLOT2_VA | 1, STOCK_STOP, count=400)
    assert struct.unpack_from("<I", machine.mem_read(rec, 0x50), 0x38)[0] == 0x09000D80
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32)) == (
        0x133757A3, 1, 0x71769CE8, param, 0x63C5D18F, 5, rec, 0x09000D80
    )

    # Path-A wrapper emulation
    machine.mem_write(0x636B17AC, b"\x70\x47")
    machine.mem_write(0x636B199C, b"\x70\x47")
    this_ptr, p_ptr = 0x20013000, 0x20014000
    machine.mem_write(this_ptr + 0x10, struct.pack("<I", p_ptr))
    pbuf = bytearray(0x100); pbuf[0x78] = 1; pbuf[0xB8] = 1
    struct.pack_into("<I", pbuf, 0x94, 0x08700F00)
    struct.pack_into("<I", pbuf, 0x9C, 0x08700F00)
    machine.mem_write(p_ptr, bytes(pbuf))
    seen = []

    def hook_code(uc, addr, _sz, _ud):
        if addr in (0x636B17AC, 0x636B199C):
            seen.append((
                addr,
                struct.unpack("<I", uc.mem_read(p_ptr + 0x94, 4))[0],
                struct.unpack("<I", uc.mem_read(p_ptr + 0x9C, 4))[0],
            ))
            uc.reg_write(UC_ARM_REG_R0, 0xCAFE0001)

    machine.hook_add(UC_HOOK_CODE, hook_code)
    machine.reg_write(UC_ARM_REG_R0, this_ptr)
    machine.reg_write(UC_ARM_REG_SP, 0x2001F000)
    machine.reg_write(UC_ARM_REG_LR, WRAP_RET | 1)
    machine.emu_start(PATHA_VA + 0x0C + 1, WRAP_RET, count=1000)
    assert machine.reg_read(UC_ARM_REG_R0) == 0xCAFE0001
    assert seen[-1] == (0x636B199C, 0x08700F00, 0x09000D80)
    assert struct.unpack("<I", machine.mem_read(p_ptr + 0x9C, 4))[0] == 0x08700F00
    assert struct.unpack("<8I", machine.mem_read(SCRATCH2B_VA, 32)) == (
        0, 1, p_ptr, 0x08700F00, 0x08700F00, 0x09000D80, 0x00000101, 0x08700F00
    )
    pass_group("Slot-2 stub and Path-A wrapper rewrite 0x09000d80 (3456x2304) and restore P+0x9c")


def check_st3_queue_emulation():
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    machine.mem_map(0x64695000, 0x2000)
    machine.mem_write(QUEUE_VA, QUEUE_BYTES)
    machine.mem_map(0x63D56000, 0x2000)
    machine.mem_map(0x64374000, 0x10000)
    machine.mem_map(0x20000000, 0x20000)
    machine.mem_write(ST3SCR_VA, bytes(32))

    # Layout: S_sm -> M (0x64374c70), Q = M + 0xb8c0 (0x64380530), elems in 0x20010000 / 0x20010100
    s_sm = 0x643827CC
    m_obj = 0x64374C70
    q_obj = m_obj + 0xB8C0
    machine.mem_write(s_sm, struct.pack("<I", m_obj))
    elem0, elem1 = 0x20010000, 0x20010100

    targets = (
        (QUEUE_VA | 1, 0x63D56F20),
        (QUEUE_VA + 0x14 + 1, 0x63D56F3C),
        (QUEUE_VA + 0x28 + 1, 0x63D5702C),
        (QUEUE_VA + 0x3C + 1, 0x63D57048),
    )

    def run_tramp(entry, stop_addr, r0_val, r1=0x1111, r2=0x2222, r3=0x3333):
        machine.reg_write(UC_ARM_REG_R0, r0_val)
        machine.reg_write(UC_ARM_REG_R1, r1)
        machine.reg_write(UC_ARM_REG_R2, r2)
        machine.reg_write(UC_ARM_REG_R3, r3)
        machine.reg_write(UC_ARM_REG_R4, 0x44444444)
        machine.reg_write(UC_ARM_REG_SP, 0x2001F000)
        machine.reg_write(UC_ARM_REG_LR, 0x639E769F)
        machine.emu_start(entry, stop_addr, count=400)
        assert machine.reg_read(UC_ARM_REG_PC) == stop_addr
        assert machine.reg_read(UC_ARM_REG_R0) == r0_val
        assert machine.reg_read(UC_ARM_REG_R1) == r1
        assert machine.reg_read(UC_ARM_REG_R2) == r2
        assert machine.reg_read(UC_ARM_REG_R3) == r3
        assert machine.reg_read(UC_ARM_REG_R4) == 0x44444444
        assert machine.reg_read(UC_ARM_REG_LR) == 0x639E769F
        assert machine.reg_read(UC_ARM_REG_SP) == 0x2001F000

    # Positive 1: count=1, ridx=0, mode=0, wh=0x08700f00 -> 0x09000d80
    machine.mem_write(q_obj, struct.pack("<5I", 1, 1, 0, elem0, 0))
    machine.mem_write(elem0, b"\x00" * 0x20)
    machine.mem_write(elem0 + 0x10, struct.pack("<I", 0x08700F00))
    run_tramp(targets[0][0], targets[0][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem0 + 0x10, 4))[0] == 0x09000D80

    # Positive 2: count=1, ridx=1, mode=0, wh=0x08700d80 -> 0x09000d80
    machine.mem_write(q_obj, struct.pack("<5I", 1, 0, 1, 0, elem1))
    machine.mem_write(elem1, b"\x00" * 0x20)
    machine.mem_write(elem1 + 0x10, struct.pack("<I", 0x08700D80))
    run_tramp(targets[1][0], targets[1][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem1 + 0x10, 4))[0] == 0x09000D80

    # Positive 3 & 4: vsy6 & vsy7
    machine.mem_write(q_obj, struct.pack("<5I", 2, 0, 0, elem0, elem1))
    machine.mem_write(elem0 + 0x10, struct.pack("<I", 0x08700F00))
    run_tramp(targets[2][0], targets[2][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem0 + 0x10, 4))[0] == 0x09000D80
    machine.mem_write(q_obj, struct.pack("<5I", 1, 0, 1, 0, elem1))
    machine.mem_write(elem1 + 0x10, struct.pack("<I", 0x08700F00))
    run_tramp(targets[3][0], targets[3][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem1 + 0x10, 4))[0] == 0x09000D80

    # Negative 1: count=0 -> untouched
    machine.mem_write(q_obj, struct.pack("<5I", 0, 0, 0, elem0, 0))
    machine.mem_write(elem0 + 0x10, struct.pack("<I", 0x08700F00))
    run_tramp(targets[2][0], targets[2][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem0 + 0x10, 4))[0] == 0x08700F00

    # Negative 2: mode=1 (decode) -> untouched
    machine.mem_write(q_obj, struct.pack("<5I", 1, 1, 0, elem0, 0))
    machine.mem_write(elem0 + 4, b"\x01")
    machine.mem_write(elem0 + 0x10, struct.pack("<I", 0x08700F00))
    run_tramp(targets[0][0], targets[0][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem0 + 0x10, 4))[0] == 0x08700F00

    # Negative 3: HD 1920x1080 -> untouched
    machine.mem_write(elem0 + 4, b"\x00")
    machine.mem_write(elem0 + 0x10, struct.pack("<I", 0x04380780))
    run_tramp(targets[3][0], targets[3][1], s_sm)
    assert struct.unpack("<I", machine.mem_read(elem0 + 0x10, 4))[0] == 0x04380780

    # Saturating counter check: run vsy7 260 more times with count=0 -> byte saturates at 0xff!
    machine.mem_write(q_obj, struct.pack("<5I", 0, 0, 0, elem0, 0))
    for _ in range(260):
        run_tramp(targets[3][0], targets[3][1], s_sm)

    scr = struct.unpack("<8I", machine.mem_read(ST3SCR_VA, 32))
    assert scr[0] == 0x133757A3
    assert scr[1] == 267
    assert scr[2] == 0xFF020102  # cch6=2, cch7=1, vsy6=2, vsy7=0xff (saturated)
    assert scr[3] == m_obj
    assert scr[7] == 4  # rewrite_count == 4
    pass_group("All 4 st3 trampolines rewrite 3840x2160/3456x2160 -> 3456x2304, preserve r0..r4/lr/sp, guard count/mode/HD, and saturate byte hits")


def live_image(stock_window):
    image = bytearray(stock_window)
    write_word(image, STANDBY_SLOT1A_PA, 0x08700F00)
    write_word(image, STANDBY_SLOT1B_PA, 0x0F000001)
    image[G3C_PHYS - FW_BASE:G3C_PHYS - FW_BASE + 4] = b"\x00\x11\x22\x33"
    return image


def assert_no_dropped_writes(result, label):
    for event in result["events"]:
        if event[0] not in ("pread", "pwrite"):
            continue
        _k, pa, count = event
        for dropped in DROPPED_PAS:
            assert pa + count <= dropped or dropped + 4 <= pa, f"{label} touched {dropped:08x}"


def maps_bytes(*, mapped=True, wrong_offset=False):
    lines = ["00008000-01000000 r-xp 00000000 00:0c 10 /usr/bin/controller"]
    if mapped:
        pgoff = 0x900000 if wrong_offset else LIBMPR_PGOFF
        start = LIBMPR_BASE + LIBMPR_PGOFF
        end = start + LIBMPR_PAGE
        lines.append(f"{start:08x}-{end:08x} r-xp {pgoff:08x} 00:0c 42 {LIBMPR_MAP_PATH}")
    return ("\n".join(lines) + "\n").encode("ascii")


def run_life(code, entry, on_arg, firmware_window, *, libmpr_present=True,
             libmpr_bytes=LIBMPR_STOCK, fail_pwrite_once_pa=None,
             corrupt_readback_once_pa=None, fail_cacheflush_once=False,
             wrong_mpr_offset=False, io_limit=3):
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    machine.mem_map(MOD_BASE, 0x10000)
    machine.mem_write(MOD_BASE, code)
    machine.mem_map(STACK_TOP - 0x10000, 0x10000)
    machine.mem_map(RET_SENTINEL, 0x1000)
    machine.mem_map(FW_BASE, FW_END - FW_BASE)
    machine.mem_write(FW_BASE, bytes(firmware_window))

    lib_start = LIBMPR_BASE + LIBMPR_PGOFF
    lib_va = LIBMPR_BASE + LIBMPR_OFFSET
    if libmpr_present:
        machine.mem_map(lib_start, LIBMPR_PAGE)
        machine.mem_write(lib_va, libmpr_bytes)
    maps = maps_bytes(mapped=libmpr_present, wrong_offset=wrong_mpr_offset)
    maps_pos = [0]
    fd_table = {}
    events, writes, logs, lib_writes, g3c_reads = [], [], [], [], []
    fail_pw_used = [False]
    corrupt_used = [False]
    fail_cf_used = [False]

    def c_str(addr):
        out = bytearray()
        while True:
            b = machine.mem_read(addr, 1)[0]
            if b == 0:
                return out.decode("ascii", "replace")
            out.append(b)
            addr += 1

    def intersects(pa, count, a, s):
        return pa < a + s and a < pa + count

    def hook_mem_write(_uc, _acc, addr, size, val, _ud):
        if libmpr_present and intersects(addr, size, lib_va, 8):
            lib_writes.append((addr, size, val))

    def hook_intr(uc, intno, _ud):
        assert intno == 2
        nr = uc.reg_read(UC_ARM_REG_R7)
        r0, r1, r2 = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2)
        r3, r4, r5 = uc.reg_read(UC_ARM_REG_R3), uc.reg_read(UC_ARM_REG_R4), uc.reg_read(UC_ARM_REG_R5)
        if nr == NR_OPEN:
            path = c_str(r0)
            if path == "/dev/mem":
                assert r1 == (O_RDWR | O_SYNC)
                fd_table[10] = path; uc.reg_write(UC_ARM_REG_R0, 10)
            elif path == LOG_PATH:
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND) and r2 == 0o644
                fd_table[11] = path; uc.reg_write(UC_ARM_REG_R0, 11)
            elif path == "/proc/self/maps":
                assert r1 == O_RDONLY
                maps_pos[0] = 0; fd_table[12] = path; uc.reg_write(UC_ARM_REG_R0, 12)
            else:
                raise AssertionError(path)
        elif nr == NR_READ:
            chunk = maps[maps_pos[0]:maps_pos[0] + r2]
            uc.mem_write(r1, chunk); maps_pos[0] += len(chunk)
            uc.reg_write(UC_ARM_REG_R0, len(chunk))
        elif nr == NR_PREAD64:
            assert r3 == 0 and r5 == 0
            pa, req = r4, r2
            events.append(("pread", pa, req))
            if pa <= G3C_PHYS < pa + req:
                g3c_reads.append((pa, req))
            count = min(req, io_limit)
            off = pa - FW_BASE
            payload = bytearray(firmware_window[off:off + count])
            if (corrupt_readback_once_pa is not None and not corrupt_used[0] and
                    intersects(pa, count, corrupt_readback_once_pa, 4) and
                    any(intersects(wpa, wc, corrupt_readback_once_pa, 4) for wpa, wc, _ in writes)):
                payload[0] ^= 0xFF; corrupt_used[0] = True
            uc.mem_write(r1, bytes(payload)); uc.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_PWRITE64:
            assert r3 == 0 and r5 == 0
            pa, req = r4, r2
            payload = bytes(uc.mem_read(r1, req))
            events.append(("pwrite", pa, req)); writes.append((pa, req, payload))
            for fb in FORBIDDEN_PA:
                assert not intersects(pa, req, fb, 1)
            assert any(pa >= s and pa + req <= s + l for s, l in ALLOWED_WRITE_RANGES), f"bad write {pa:08x}+{req:x}"
            if (fail_pwrite_once_pa is not None and not fail_pw_used[0] and
                    pa > fail_pwrite_once_pa and intersects(pa, req, fail_pwrite_once_pa, 4)):
                fail_pw_used[0] = True; uc.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF); return
            count = min(req, io_limit); off = pa - FW_BASE
            firmware_window[off:off + count] = payload[:count]
            uc.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_WRITE:
            payload = bytes(uc.mem_read(r1, r2)).decode("ascii")
            assert payload.endswith("\n") and payload.count("\n") == 1
            logs.append(payload[:-1]); uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_MPROTECT:
            assert r0 == (lib_va & ~0xFFF) and r1 == 0x1000 and r2 in (3, 5, 7)
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CACHEFLUSH:
            assert r0 == lib_va and r1 == lib_va + 8 and r2 == 0
            if fail_cacheflush_once and not fail_cf_used[0]:
                fail_cf_used[0] = True; uc.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CLOSE:
            fd_table.pop(r0, None); uc.reg_write(UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(nr)

    machine.hook_add(UC_HOOK_INTR, hook_intr)
    machine.hook_add(UC_HOOK_MEM_WRITE, hook_mem_write)
    machine.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    machine.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    machine.reg_write(UC_ARM_REG_R0, on_arg)
    machine.emu_start(MOD_BASE + (entry | 1), RET_SENTINEL, count=10_000_000)
    res = machine.reg_read(UC_ARM_REG_R0)
    if res >= 0x80000000:
        res -= 0x100000000
    assert not fd_table
    return {
        "result": res, "events": events, "writes": writes, "logs": logs,
        "firmware": firmware_window,
        "libmpr": bytes(machine.mem_read(lib_va, 8)) if libmpr_present else None,
        "lib_writes": lib_writes, "g3c_reads": g3c_reads,
    }


def assert_log(res, text):
    assert text in res["logs"], f"missing {text!r}\n" + "\n".join(res["logs"])


def check_lifecycle(code, entry, stock_window):
    image = live_image(stock_window)
    initial = bytearray(image)
    on = run_life(code, entry, 1, image, libmpr_bytes=LIBMPR_STOCK)
    assert on["result"] == 0, on["logs"]
    assert_log(on, "rfs3a_on")
    assert on["libmpr"] == LIBMPR_TARGET
    for pa, _s, target in RODATA_PA:
        assert read_word(on["firmware"], pa) == target
    for pa, _s, target in VT_SLOTS:
        assert read_word(on["firmware"], pa) == target
    assert_no_dropped_writes(on, "ON")
    last_code_wr = max(i for i, e in enumerate(on["events"])
                       if e[0] == "pwrite" and SLOT2_PA <= e[1] < QUEUE_PA + len(QUEUE_BYTES))
    first_vt_wr = min(i for i, e in enumerate(on["events"])
                      if e[0] == "pwrite" and e[1] in {pa for pa, _, _ in VT_SLOTS})
    assert last_code_wr < first_vt_wr
    pass_group("ON writes 12 .rodata words, 3 cold-.bss blobs, 7 .data pointers, and 8 libmpr bytes in safe order")

    second = run_life(code, entry, 1, bytearray(on["firmware"]), libmpr_bytes=LIBMPR_TARGET)
    assert second["result"] == 0 and not second["writes"] and not second["lib_writes"]
    assert_log(second, "rfs3a_already_on")

    off_img = bytearray(on["firmware"])
    s_vals = tuple(0x1000 + i for i in range(16))
    q_vals = tuple(0x2000 + i for i in range(8))
    struct.pack_into("<16I", off_img, SCRATCH_PA - FW_BASE, *s_vals)
    struct.pack_into("<8I", off_img, ST3SCR_PA - FW_BASE, *q_vals)
    off = run_life(code, entry, 0, off_img, libmpr_bytes=LIBMPR_TARGET)
    assert off["result"] == 0
    assert_log(off, "rfs3a_vt_off")
    assert_log(off, "rfs3a_scratch " + " ".join(f"w{i}={s_vals[i]:08x}" for i in range(8)))
    assert_log(off, "rfs3a_scratch2b " + " ".join(f"w{8+i}={s_vals[8+i]:08x}" for i in range(8)))
    assert_log(off, "rfs3a_st3scr " + " ".join(f"w{16+i}={q_vals[i]:08x}" for i in range(8)))
    assert_log(off, "rfs3a_off")
    expected = bytearray(initial)
    struct.pack_into("<16I", expected, SCRATCH_PA - FW_BASE, *s_vals)
    struct.pack_into("<8I", expected, ST3SCR_PA - FW_BASE, *q_vals)
    assert off["firmware"] == expected
    assert off["libmpr"] == LIBMPR_STOCK
    assert_no_dropped_writes(off, "OFF")
    pass_group("Idempotent ON; OFF restores 7 pointers, logs w0..w23 intact, clears 3 blobs, and restores .rodata + libmpr")

    # Refusals & rollbacks
    bad_lib = run_life(code, entry, 1, live_image(stock_window), libmpr_bytes=b"\xDE\xAD\xBE\xEF" * 2)
    assert bad_lib["result"] < 0 and not bad_lib["writes"]
    dirty_q = live_image(stock_window); dirty_q[ST3SCR_PA - FW_BASE + 4] = 1
    assert run_life(code, entry, 1, dirty_q)["result"] < 0
    for kw in ({"fail_pwrite_once_pa": VT_SLOTS[-1][0]},
               {"corrupt_readback_once_pa": QUEUE_PA},
               {"fail_cacheflush_once": True}):
        src = live_image(stock_window)
        orig = bytearray(src)
        res = run_life(code, entry, 1, src, **kw)
        assert res["result"] < 0 and res["firmware"] == orig and res["libmpr"] == LIBMPR_STOCK
        assert_log(res, "rfs3a_rollback")

    absent = run_life(code, entry, 1, live_image(stock_window), libmpr_present=False)
    assert absent["result"] == 1
    absent_off = run_life(code, entry, 0, bytearray(absent["firmware"]), libmpr_present=False)
    assert absent_off["result"] == 1
    pass_group("Refusals, full /dev/mem + libmpr rollback, and unmapped libmpr +1 sentinel all pass")


def main():
    fw_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    lib_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LIBMPR
    if not lib_path.is_file() and ALT_LIBMPR.is_file():
        lib_path = ALT_LIBMPR
    _fw, _lib, stock_window = check_stock_firmware(fw_path, lib_path)
    code, entry = load_mod(MOD_PATH)
    check_disassembly()
    check_slot2_and_patha_emulation()
    check_st3_queue_emulation()
    check_lifecycle(code, entry, stock_window)
    print(f"All {PASS_GROUPS}/{PASS_GROUPS} RouteFStage3A Unicorn check groups passed.")


if __name__ == "__main__":
    main()
