#!/usr/bin/env python3
"""Offline Unicorn checks for RouteFStage2B.mod and the supplied 4.04 binaries."""

import hashlib
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_INTR, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFStage2B.mod"
SOURCE_PATH = HERE / "route_f_stage2b.c"
STAGE2_SOURCE_PATH = HERE.parent / "route_f_stage2_mod" / "route_f_stage2.c"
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
    (0x046A8650, 0x636B12E5, 0x64695D01),
    (0x046A865C, 0x636B17AD, 0x64695E41),
    (0x046A8680, 0x636B199D, 0x64695E4D),
)
VT2_PA, ORIG_VT2, ENTRY_VT2 = VT_SLOTS[0]
VT5_PA, ORIG_VT5, ENTRY_VT5 = VT_SLOTS[1]
VT14_PA, ORIG_VT14, ENTRY_VT14 = VT_SLOTS[2]

STANDBY_SLOT1A_PA = 0x0433A378
STANDBY_SLOT1B_PA = 0x0433A380
STUB_PA = 0x04695D00
STUB_VA = 0x64695D00
WRAPPER_PA = 0x04695E40
WRAPPER_VA = 0x64695E40
SCRATCH_PA = 0x04695E00
SCRATCH_VA = 0x64695E00
SCRATCH2B_VA = 0x64695E20
ZERO_CHECK_LEN = 0x200
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")
LOG_PATH = "/tmp_bt/mods/route_f_stage2b.log"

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
LIBMPR_STOCK = bytes.fromhex("70630b80")
LIBMPR_TARGET = bytes.fromhex("4c630b80")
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
    (0x63E34058, 0x08700F00, 0x08700CC0),
    (0x63E340BC, 0x08700F00, 0x08700CC0),
    (0x63E34120, 0x08700F00, 0x08700CC0),
    (0x63E34184, 0x08700F00, 0x08700CC0),
    (0x63E341E8, 0x08700F00, 0x08700CC0),
    (0x63E3424C, 0x08700F00, 0x08700CC0),
    (0x63E389F0, 0x08700F00, 0x08700CC0),
    (0x63E38A18, 0x08700F00, 0x08700CC0),
    (0x63E38A40, 0x08700F00, 0x08700CC0),
    (0x63E38A68, 0x08700F00, 0x08700CC0),
    (0x63E38A90, 0x08700F00, 0x08700CC0),
    (0x63E38AB8, 0x08700F00, 0x08700CC0),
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
    + [(STUB_PA, 80), (WRAPPER_PA, 180)]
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
    assert magic == 0x444F4D53 and version == 2, "bad SMOD v2 header"
    assert name.split(b"\0", 1)[0] == b"Route F Stage 2B", f"wrong module name {name!r}"
    assert bss == 0 and hooks == 0, f"expected bss=0/hooks=0; got {bss}/{hooks}"
    assert on_off == off_off, "ON and OFF must share route_f_stage2b_life"
    assert len(raw) >= 68 + code_size, "truncated SMOD code"
    return raw[68:68 + code_size], on_off


def read_word(image, pa):
    return struct.unpack_from("<I", image, pa - FW_BASE)[0]


def write_word(image, pa, value):
    struct.pack_into("<I", image, pa - FW_BASE, value)


def make_firmware_window(firmware):
    assert len(firmware) <= FW_END - FW_BASE, "av-cam.bin exceeds expected PA window"
    window = bytearray(FW_END - FW_BASE)
    window[:len(firmware)] = firmware
    return window


def parse_c_words(source_path, array_name):
    source = source_path.read_text()
    match = re.search(rf"static const u32 {re.escape(array_name)}\[[^\]]+\]\s*=\s*\{{(.*?)\n\}};",
                      source, re.S)
    assert match, f"C source {source_path} has no {array_name} array"
    return tuple(int(v, 16) for v in re.findall(r"0x([0-9a-fA-F]+)u", match.group(1)))


STUB_WORDS = parse_c_words(SOURCE_PATH, "STAGE2_STUB")
STUB_BYTES = struct.pack(f"<{len(STUB_WORDS)}I", *STUB_WORDS)
WRAPPER_WORDS = parse_c_words(SOURCE_PATH, "STAGE2B_WRAPPER")
WRAPPER_BYTES = struct.pack(f"<{len(WRAPPER_WORDS)}I", *WRAPPER_WORDS)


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
    zero = window[STUB_PA - FW_BASE:STUB_PA - FW_BASE + ZERO_CHECK_LEN]
    assert len(zero) == ZERO_CHECK_LEN and not any(zero), "Stage-2B 0x200 zero window is not all zero"
    assert libmpr[LIBMPR_OFFSET:LIBMPR_OFFSET + 4] == LIBMPR_STOCK
    pass_group("Pinned av-cam.bin/libmpr sizes, hashes, 12 .rodata words, 3 VT slots, and 0x200 zero window match")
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
    assert STUB_WORDS == parse_c_words(STAGE2_SOURCE_PATH, "STAGE2_STUB"), \
        "Stage 2B slot-2 stub differs from k8 Stage 2 source"
    assert len(WRAPPER_WORDS) == 45 and len(WRAPPER_BYTES) == 180
    objdump = shutil.which("llvm-objdump")
    assert objdump, "llvm-objdump is required"
    with tempfile.TemporaryDirectory(prefix="route-f-stage2b-") as td:
        for va, code, reqs in (
            (STUB_VA, STUB_BYTES, ("push", "ldrh", "cmp.w", "mov.w", "strh", "pop", "ldr.w")),
            (WRAPPER_VA, WRAPPER_BYTES, ("push.w", "ldrb.w", "strh.w", "blx", "pop.w")),
        ):
            elf = pathlib.Path(td) / f"s_{va:x}.elf"
            elf.write_bytes(minimal_arm_elf(va, code))
            res = subprocess.run([objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(elf)],
                                 capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            low = res.stdout.lower()
            for insn in reqs:
                assert insn in low, f"{va:#x} missing {insn!r}:\n{res.stdout}"
    pass_group("Slot-2 stub matches k8 byte-for-byte; Slot-5/14 Path-A wrapper disassembles cleanly")


def check_slot2_stub_emulation():
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    machine.mem_map(0x64695000, 0x2000)
    machine.mem_write(STUB_VA, STUB_BYTES)
    machine.mem_map(0x636B1000, 0x1000)
    machine.mem_map(0x20000000, 0x20000)
    machine.mem_write(SCRATCH_VA, bytes(64))

    def call_stub(r0, r1, r2, r3, r4, sp, lr):
        regs = {UC_ARM_REG_R0: r0, UC_ARM_REG_R1: r1, UC_ARM_REG_R2: r2,
                UC_ARM_REG_R3: r3, UC_ARM_REG_R4: r4, UC_ARM_REG_SP: sp, UC_ARM_REG_LR: lr}
        for k, v in regs.items():
            machine.reg_write(k, v)
        machine.emu_start(STUB_VA | 1, STOCK_STOP, count=400)
        for k, v in regs.items():
            assert machine.reg_read(k) == v
        assert machine.reg_read(UC_ARM_REG_PC) == STOCK_STOP

    param = 0x20010000
    rec = 0x20011000
    prm = bytearray(0x40)
    struct.pack_into("<I", prm, 0x04, rec)
    prm[0x14] = 0x05
    machine.mem_write(param, bytes(prm))
    rec_data = bytearray(0x50)
    struct.pack_into("<I", rec_data, 0x38, 0x08700F00)
    machine.mem_write(rec, bytes(rec_data))

    call_stub(0x71769CE8, param, 0xAAAAAAAA, 0xBBBBBBBB, 0xCCCCCCCC, 0x2001F000, 0x63C5D18F)
    assert struct.unpack_from("<I", machine.mem_read(rec, 0x50), 0x38)[0] == 0x08700CC0
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32)) == (
        0x1337C0DE, 1, 0x71769CE8, param, 0x63C5D18F, 5, rec, 0x08700CC0
    )

    struct.pack_into("<I", rec_data, 0x38, 0x04380780)
    machine.mem_write(rec, bytes(rec_data))
    call_stub(0x71769CE8, param, 0x11111111, 0x22222222, 0x33333333, 0x2001F000, 0x63C5D18F)
    assert struct.unpack_from("<I", machine.mem_read(rec, 0x50), 0x38)[0] == 0x04380780
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32))[1] == 2
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32))[7] == 0x04380780

    call_stub(0x71769CE8, 0, 1, 2, 3, 0x2001F000, 0x63C5D18F)
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32))[1] == 3
    pass_group("Slot-2 Thumb emulation handles 4K rewrite, HD no-op, null r1, and chaining")


def check_path_a_wrapper_emulation():
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    machine.mem_map(0x64695000, 0x2000)
    machine.mem_write(WRAPPER_VA, WRAPPER_BYTES)
    machine.mem_map(0x636B1000, 0x1000)
    machine.mem_map(0x20000000, 0x20000)
    machine.mem_map(WRAP_RET, 0x1000)
    machine.mem_write(SCRATCH_VA, bytes(64))

    # Place `bx lr` (`0x4770`) at both stock targets 0x636b17ac and 0x636b199c,
    # and intercept execution via UC_HOOK_CODE to observe live RAM inside orig!
    from unicorn import UC_HOOK_CODE
    machine.mem_write(0x636B17AC, b"\x70\x47")
    machine.mem_write(0x636B199C, b"\x70\x47")

    this_ptr = 0x20010000
    p_ptr = 0x20012000
    observed = []

    def hook_code(uc, address, _size, _ud):
        if address in (0x636B17AC, 0x636B199C):
            r0 = uc.reg_read(UC_ARM_REG_R0)
            r1 = uc.reg_read(UC_ARM_REG_R1)
            r2 = uc.reg_read(UC_ARM_REG_R2)
            r3 = uc.reg_read(UC_ARM_REG_R3)
            sp = uc.reg_read(UC_ARM_REG_SP)
            assert sp % 8 == 0, f"SP misaligned across blx: {sp:#x}"
            canvas = struct.unpack("<I", uc.mem_read(p_ptr + 0x94, 4))[0]
            valid = struct.unpack("<I", uc.mem_read(p_ptr + 0x9C, 4))[0]
            observed.append((address, r0, r1, r2, r3, canvas, valid))
            # Return distinct sentinel in r0 to verify return value preservation.
            uc.reg_write(UC_ARM_REG_R0, 0xABCD0000 | (address & 0xFFFF))

    machine.hook_add(UC_HOOK_CODE, hook_code)

    def set_p(b78, bB8, canvas, valid):
        buf = bytearray(0x100)
        buf[0x78] = b78
        buf[0xB8] = bB8
        struct.pack_into("<I", buf, 0x94, canvas)
        struct.pack_into("<I", buf, 0x9C, valid)
        machine.mem_write(p_ptr, bytes(buf))

    def invoke(entry, r0, r1=0x11, r2=0x22, r3=0x33):
        preserved = {UC_ARM_REG_R4: 0x44444444, UC_ARM_REG_R5: 0x55555555,
                     UC_ARM_REG_R6: 0x66666666, UC_ARM_REG_R7: 0x77777777,
                     UC_ARM_REG_R8: 0x88888888, UC_ARM_REG_SP: 0x2001F000}
        for reg, val in preserved.items():
            machine.reg_write(reg, val)
        machine.reg_write(UC_ARM_REG_R0, r0)
        machine.reg_write(UC_ARM_REG_R1, r1)
        machine.reg_write(UC_ARM_REG_R2, r2)
        machine.reg_write(UC_ARM_REG_R3, r3)
        machine.reg_write(UC_ARM_REG_LR, WRAP_RET | 1)
        machine.emu_start(entry, WRAP_RET, count=1000)
        for reg, val in preserved.items():
            assert machine.reg_read(reg) == val, f"clobbered reg {reg}"
        return machine.reg_read(UC_ARM_REG_R0)

    # Case 1: Slot 5 runs with b78 == 0 (waiting) -> no rewrite.
    machine.mem_write(this_ptr + 0x10, struct.pack("<I", p_ptr))
    set_p(0, 0, 0x08700F00, 0x08700F00)
    ret = invoke(WRAPPER_VA | 1, this_ptr, 0x101, 0x202, 0x303)
    assert ret == 0xABCD17AC
    assert observed[-1] == (0x636B17AC, this_ptr, 0x101, 0x202, 0x303, 0x08700F00, 0x08700F00)
    assert struct.unpack("<I", machine.mem_read(p_ptr + 0x9C, 4))[0] == 0x08700F00

    # Case 2: Slot 14 runs with b78 == 1, bB8 == 1 -> rewrites ValidSizeX=3264 ONLY during call,
    # leaves CanvasSizeX=3840 untouched, then restores ValidSizeX=3840 immediately on return.
    set_p(1, 1, 0x08700F00, 0x08700F00)
    ret = invoke(WRAPPER_VA + 0x0C + 1, this_ptr, 0x404, 0x505, 0x606)
    assert ret == 0xABCD199C
    assert observed[-1] == (0x636B199C, this_ptr, 0x404, 0x505, 0x606, 0x08700F00, 0x08700CC0)
    assert struct.unpack("<I", machine.mem_read(p_ptr + 0x9C, 4))[0] == 0x08700F00
    assert struct.unpack("<I", machine.mem_read(p_ptr + 0x94, 4))[0] == 0x08700F00

    # Case 3: Subsequent Slot-14 stop call with b78 == 0 or P == 0 increments hit counter
    # without clobbering the latched rewrite snapshot!
    machine.mem_write(this_ptr + 0x10, struct.pack("<I", 0))
    ret = invoke(WRAPPER_VA + 0x0C + 1, this_ptr, 1, 2, 3)
    assert ret == 0xABCD199C
    assert observed[-1][0] == 0x636B199C

    # Case 4: HD mode (1920x1080) is untouched even if b78 == 1.
    machine.mem_write(this_ptr + 0x10, struct.pack("<I", p_ptr))
    set_p(1, 1, 0x04380780, 0x04380780)
    invoke(WRAPPER_VA | 1, this_ptr, 7, 8, 9)
    assert observed[-1][-2:] == (0x04380780, 0x04380780)

    s2b = struct.unpack("<8I", machine.mem_read(SCRATCH2B_VA, 32))
    assert s2b == (
        2, 2, p_ptr, 0x08700F00, 0x08700F00, 0x08700CC0, 0x00000101, 0x08700F00,
    ), f"unexpected Stage-2B scratch: {[hex(x) for x in s2b]}"
    pass_group("Path-A wrappers scope P+0x9c=3264 strictly to slot 5/14 call, keep P+0x94=3840, restore immediately, and latch scratch")


def live_image(stock_window):
    image = bytearray(stock_window)
    write_word(image, STANDBY_SLOT1A_PA, 0x08700F00)
    write_word(image, STANDBY_SLOT1B_PA, 0x0F000001)
    image[G3C_PHYS - FW_BASE:G3C_PHYS - FW_BASE + 4] = b"\x00\x11\x22\x33"
    return image


def assert_no_dropped_access(result, label):
    for event in result["events"]:
        if event[0] not in ("pread", "pwrite"):
            continue
        _kind, pa, count = event
        for dropped in DROPPED_PAS:
            assert pa + count <= dropped or dropped + 4 <= pa, \
                f"{label} touched dropped PA {dropped:08x} via {event}"


def assert_no_dropped_writes(result, label):
    write_pas = [pa for pa, _count, _payload in result["writes"]]
    assert not any(pa in DROPPED_PAS for pa in write_pas), \
        f"{label} pwrite64 PA set contains dropped target: {write_pas!r}"
    assert_no_dropped_access(result, label)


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
             fail_pread_once_pa=None, corrupt_readback_once_pa=None,
             fail_mprotect_once=False, fail_cacheflush_once=False,
             fail_dev_open=False, wrong_mpr_offset=False, io_limit=3):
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
    opens = []
    events = []
    writes = []
    logs = []
    lib_writes = []
    mprotect_calls = []
    cacheflush_calls = []
    fail_pwrite_used = [False]
    fail_pread_used = [False]
    corrupt_used = [False]
    fail_mprotect_used = [False]
    fail_cacheflush_used = [False]
    g3c_reads = []

    def c_string(address):
        out = bytearray()
        while True:
            value = machine.mem_read(address, 1)[0]
            if value == 0:
                return out.decode("ascii", "replace")
            out.append(value)
            address += 1

    def intersects(pa, count, address, size):
        return pa < address + size and address < pa + count

    def phys_range(pa, count):
        if pa < FW_BASE or pa + count > FW_END:
            raise AssertionError(f"physical access outside modeled window: {pa:08x}+{count:x}")
        return pa - FW_BASE

    def hook_mem_write(_uc, _access, address, size, value, _user_data):
        if libmpr_present and intersects(address, size, lib_va, 4):
            lib_writes.append((address, size, value))

    def hook_intr(uc, intno, _user_data):
        assert intno == 2, f"unexpected interrupt {intno}"
        nr = uc.reg_read(UC_ARM_REG_R7)
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        r3 = uc.reg_read(UC_ARM_REG_R3)
        r4 = uc.reg_read(UC_ARM_REG_R4)
        r5 = uc.reg_read(UC_ARM_REG_R5)
        if nr == NR_OPEN:
            path = c_string(r0)
            opens.append((path, r1, r2))
            if path == "/dev/mem":
                assert r1 == (O_RDWR | O_SYNC)
                if fail_dev_open:
                    uc.reg_write(UC_ARM_REG_R0, (-13) & 0xFFFFFFFF)
                else:
                    fd_table[10] = path
                    uc.reg_write(UC_ARM_REG_R0, 10)
            elif path == LOG_PATH:
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND) and r2 == 0o644
                fd_table[11] = path
                uc.reg_write(UC_ARM_REG_R0, 11)
            elif path == "/proc/self/maps":
                assert r1 == O_RDONLY
                maps_pos[0] = 0
                fd_table[12] = path
                uc.reg_write(UC_ARM_REG_R0, 12)
            else:
                raise AssertionError(f"unexpected open path {path!r}")
        elif nr == NR_READ:
            assert r0 == 12 and fd_table.get(r0) == "/proc/self/maps"
            chunk = maps[maps_pos[0]:maps_pos[0] + r2]
            uc.mem_write(r1, chunk)
            maps_pos[0] += len(chunk)
            events.append(("read_maps", len(chunk)))
            uc.reg_write(UC_ARM_REG_R0, len(chunk))
        elif nr == NR_PREAD64:
            assert r0 == 10 and fd_table.get(r0) == "/dev/mem"
            assert r3 == 0 and r5 == 0
            pa, requested = r4, r2
            events.append(("pread", pa, requested))
            if pa <= G3C_PHYS < pa + requested:
                g3c_reads.append((pa, requested))
            if (fail_pread_once_pa is not None and
                    intersects(pa, requested, fail_pread_once_pa, 1) and not fail_pread_used[0]):
                fail_pread_used[0] = True
                uc.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            count = min(requested, io_limit)
            offset = phys_range(pa, count)
            payload = bytearray(firmware_window[offset:offset + count])
            if (corrupt_readback_once_pa is not None and not corrupt_used[0] and
                    intersects(pa, count, corrupt_readback_once_pa, 4) and
                    any(intersects(wpa, wcount, corrupt_readback_once_pa, 4)
                        for wpa, wcount, _ in writes)):
                payload[0] ^= 0xFF
                corrupt_used[0] = True
            uc.mem_write(r1, bytes(payload))
            uc.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_PWRITE64:
            assert r0 == 10 and fd_table.get(r0) == "/dev/mem"
            assert r3 == 0 and r5 == 0
            pa, requested = r4, r2
            payload = bytes(uc.mem_read(r1, requested))
            events.append(("pwrite", pa, requested))
            writes.append((pa, requested, payload))
            for forbidden in FORBIDDEN_PA:
                assert not intersects(pa, requested, forbidden, 1)
            assert any(pa >= start and pa + requested <= start + size
                       for start, size in ALLOWED_WRITE_RANGES), \
                f"unexpected /dev/mem write {pa:08x}+{requested:x}"
            if (fail_pwrite_once_pa is not None and not fail_pwrite_used[0] and
                    pa > fail_pwrite_once_pa and
                    intersects(pa, requested, fail_pwrite_once_pa, 4)):
                fail_pwrite_used[0] = True
                uc.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            count = min(requested, io_limit)
            offset = phys_range(pa, count)
            firmware_window[offset:offset + count] = payload[:count]
            uc.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_WRITE:
            assert r0 == 11 and fd_table.get(r0) == LOG_PATH
            payload = bytes(uc.mem_read(r1, r2)).decode("ascii")
            assert payload.endswith("\n") and payload.count("\n") == 1
            logs.append(payload[:-1])
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_MPROTECT:
            mprotect_calls.append((r0, r1, r2))
            assert r0 == (lib_va & ~0xFFF) and r1 == 0x1000 and r2 in (3, 5, 7)
            if r2 == 7 and fail_mprotect_once and not fail_mprotect_used[0]:
                fail_mprotect_used[0] = True
                uc.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CACHEFLUSH:
            cacheflush_calls.append((r0, r1, r2))
            assert r0 == lib_va and r1 == lib_va + 4 and r2 == 0
            if fail_cacheflush_once and not fail_cacheflush_used[0]:
                fail_cacheflush_used[0] = True
                uc.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CLOSE:
            fd_table.pop(r0, None)
            uc.reg_write(UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall {nr:#x}")

    machine.hook_add(UC_HOOK_INTR, hook_intr)
    machine.hook_add(UC_HOOK_MEM_WRITE, hook_mem_write)
    machine.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    machine.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    machine.reg_write(UC_ARM_REG_R0, on_arg)
    machine.emu_start(MOD_BASE + (entry | 1), RET_SENTINEL, count=10_000_000)
    result = machine.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    assert not fd_table
    return {
        "result": result, "events": events, "writes": writes, "logs": logs,
        "opens": opens, "firmware": firmware_window,
        "libmpr": bytes(machine.mem_read(lib_va, 4)) if libmpr_present else None,
        "lib_writes": lib_writes, "mprotect": mprotect_calls,
        "cacheflush": cacheflush_calls, "g3c_reads": g3c_reads,
        "maps_bytes_read": sum(e[1] for e in events if e[0] == "read_maps"),
    }


def assert_no_writes(result):
    assert not result["writes"] and not result["lib_writes"]


def assert_log(result, text):
    assert text in result["logs"], f"missing log line {text!r}:\n" + "\n".join(result["logs"])


def check_on_and_off(code, entry, stock_window):
    image = live_image(stock_window)
    initial = bytearray(image)
    on = run_life(code, entry, 1, image, libmpr_bytes=LIBMPR_STOCK)
    assert on["result"] == 0, f"ON returned {on['result']}"
    assert_log(on, "rfs2b_on")
    assert on["libmpr"] == LIBMPR_TARGET
    for pa, _stock, target in RODATA_PA:
        assert read_word(on["firmware"], pa) == target
    for pa, _stock in DROPPED_TARGETS:
        assert read_word(on["firmware"], pa) == read_word(initial, pa)
    for pa, _stock, target in VT_SLOTS:
        assert read_word(on["firmware"], pa) == target
    assert on["firmware"][STUB_PA - FW_BASE:STUB_PA - FW_BASE + len(STUB_BYTES)] == STUB_BYTES
    assert on["firmware"][WRAPPER_PA - FW_BASE:WRAPPER_PA - FW_BASE + len(WRAPPER_BYTES)] == WRAPPER_BYTES
    assert on["g3c_reads"] and all(c == 1 for _p, c in on["g3c_reads"])
    assert_no_dropped_writes(on, "ON")
    last_stub_write = max(i for i, e in enumerate(on["events"])
                          if e[0] == "pwrite" and (STUB_PA <= e[1] < STUB_PA + 80 or WRAPPER_PA <= e[1] < WRAPPER_PA + 180))
    first_vt_write = min(i for i, e in enumerate(on["events"])
                         if e[0] == "pwrite" and e[1] in (VT2_PA, VT5_PA, VT14_PA))
    assert last_stub_write < first_vt_write, "VT slots written before both stubs verified"
    pass_group("ON patches 12 .rodata words, both stubs, all 3 VT slots, and libmpr without touching dropped standby words")

    second = run_life(code, entry, 1, bytearray(on["firmware"]), libmpr_bytes=LIBMPR_TARGET)
    assert second["result"] == 0 and not second["writes"] and not second["lib_writes"]
    assert_log(second, "rfs2b_already_on")

    off_image = bytearray(on["firmware"])
    scratch_vals = (
        0x1337C0DE, 1, 0x71769CE8, 0x60A5DE78, 0x63C5D18F, 5, 0x71769820, 0x08700CC0,
        1, 2, 0x71769A00, 0x08700F00, 0x08700F00, 0x08700CC0, 0x00000101, 0x08700F00,
    )
    struct.pack_into("<16I", off_image, SCRATCH_PA - FW_BASE, *scratch_vals)
    off = run_life(code, entry, 0, off_image, libmpr_bytes=LIBMPR_TARGET)
    assert off["result"] == 0
    assert_log(off, "rfs2b_vt_off")
    assert_log(off, "rfs2b_scratch " + " ".join(f"w{i}={scratch_vals[i]:08x}" for i in range(8)))
    assert_log(off, "rfs2b_scratch2b " + " ".join(f"w{8+i}={scratch_vals[8+i]:08x}" for i in range(8)))
    assert_log(off, "rfs2b_off")
    expected = bytearray(initial)
    struct.pack_into("<16I", expected, SCRATCH_PA - FW_BASE, *scratch_vals)
    assert off["firmware"] == expected, "OFF did not restore byte-identically while preserving 0x40-byte scratch"
    assert off["libmpr"] == LIBMPR_STOCK
    assert_no_dropped_writes(off, "OFF")
    pass_group("Second ON is idempotent; OFF restores all 3 VT slots, clears both stubs, logs all 16 scratch words intact, and restores byte-identically")


def check_refusals_and_rollback(code, entry, stock_window):
    cases = []
    bad_liro = live_image(stock_window); bad_liro[AVCAM_PHYS - FW_BASE] ^= 1
    cases.append(("bad LIRO", bad_liro, {}, "rfs2b_liro_bad"))

    bad_guard = live_image(stock_window); bad_guard[G3C_PHYS - FW_BASE] = 1
    cases.append(("nonzero G+0x3c", bad_guard, {}, "rfs2b_g3c_nonzero 00000001"))

    bad_rodata = live_image(stock_window); write_word(bad_rodata, RODATA_PA[3][0], 0xDEADBEEF)
    cases.append(("unexpected .rodata", bad_rodata, {}, "rfs2b_rodata_unexpected 63e34184"))

    dirty_wrap = live_image(stock_window); dirty_wrap[WRAPPER_PA - FW_BASE + 0x10] = 0x5A
    cases.append(("dirty 0x200 stub/wrapper window", dirty_wrap, {}, "rfs2b_stub_window_dirty 04695e50"))

    bad_vt5 = live_image(stock_window); write_word(bad_vt5, VT5_PA, 0xDEADBEEF)
    cases.append(("unexpected VT slot 5", bad_vt5, {}, "rfs2b_vt_unexpected deadbeef"))

    mixed_vt = live_image(stock_window); write_word(mixed_vt, VT14_PA, ENTRY_VT14)
    cases.append(("mixed VT slots", mixed_vt, {}, "rfs2b_vt_mixed"))

    for _lbl, img, kw, exp_log in cases:
        res = run_life(code, entry, 1, img, **kw)
        assert res["result"] < 0
        assert_log(res, exp_log)
        assert_no_writes(res)

    bad_lib = run_life(code, entry, 1, live_image(stock_window), libmpr_bytes=bytes.fromhex("deadbeef"))
    assert bad_lib["result"] < 0 and any(l.startswith("rfs2b_libmpr_unexpected ") for l in bad_lib["logs"])
    assert_no_writes(bad_lib)

    wrong_map = run_life(code, entry, 1, live_image(stock_window), wrong_mpr_offset=True)
    assert wrong_map["result"] < 0 and any(l.startswith("rfs2b_maps_bad ") for l in wrong_map["logs"])
    assert_no_writes(wrong_map)
    pass_group("All refusal cases (LIRO, G+0x3c, .rodata, 0x200 window, VT slots, mixed VT, libmpr, maps) refuse with zero writes")

    for label, kw in (
        ("pwrite failure on VT14", {"fail_pwrite_once_pa": VT14_PA}),
        ("corrupt readback on wrapper", {"corrupt_readback_once_pa": WRAPPER_PA}),
        ("libmpr cacheflush failure", {"fail_cacheflush_once": True}),
    ):
        src = live_image(stock_window)
        orig = bytearray(src)
        res = run_life(code, entry, 1, src, **kw)
        assert res["result"] < 0, f"{label} succeeded unexpectedly"
        assert_log(res, "rfs2b_rollback")
        assert res["firmware"] == orig, f"{label} did not roll back /dev/mem writes"
        assert res["libmpr"] == LIBMPR_STOCK
    pass_group("Rollback restores all .rodata, stubs, VT slots, and libmpr on pwrite, readback, and cacheflush failures")

    absent = run_life(code, entry, 1, live_image(stock_window), libmpr_present=False)
    assert absent["result"] == 1
    assert_log(absent, "rfs2b_on")
    assert_log(absent, "libmpr_not_in_self")
    absent_off = run_life(code, entry, 0, bytearray(absent["firmware"]), libmpr_present=False)
    assert absent_off["result"] == 1
    assert_log(absent_off, "rfs2b_off")
    for pa, stock, _t in VT_SLOTS:
        assert read_word(absent_off["firmware"], pa) == stock
    pass_group("Unmapped libmpr returns +1 sentinel cleanly on ON and OFF")


def check_standby_sensitivity(code, entry, stock_window):
    stock = bytearray(stock_window)
    slot1_live = live_image(stock_window)
    slot1_zero_dmm = bytearray(stock_window)
    for pa, _s in DROPPED_TARGETS[:6]:
        write_word(slot1_zero_dmm, pa, 0x00000CC0)

    for label, init in (("stock", stock), ("live Slot 1", slot1_live), ("zero Slot 1 + target DMM", slot1_zero_dmm)):
        before = bytearray(init)
        on = run_life(code, entry, 1, init, libmpr_bytes=LIBMPR_STOCK)
        assert on["result"] == 0, f"{label} ON failed"
        assert_no_dropped_writes(on, label)
        off = run_life(code, entry, 0, bytearray(on["firmware"]), libmpr_bytes=LIBMPR_TARGET)
        assert off["result"] == 0 and off["firmware"] == before and off["libmpr"] == LIBMPR_STOCK
    pass_group("Standby-state insensitivity holds across stock, live Slot 1, and zero Slot 1 / target DMM states")


def main():
    fw_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    lib_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LIBMPR
    if not lib_path.is_file() and ALT_LIBMPR.is_file():
        lib_path = ALT_LIBMPR
    _fw, _lib, stock_window = check_stock_firmware(fw_path, lib_path)
    code, entry = load_mod(MOD_PATH)
    check_disassembly()
    check_slot2_stub_emulation()
    check_path_a_wrapper_emulation()
    check_on_and_off(code, entry, stock_window)
    check_refusals_and_rollback(code, entry, stock_window)
    check_standby_sensitivity(code, entry, stock_window)
    print(f"All {PASS_GROUPS}/{PASS_GROUPS} RouteFStage2B Unicorn check groups passed.")


if __name__ == "__main__":
    main()
