#!/usr/bin/env python3
"""Offline Unicorn checks for RouteFStage2A.mod and the supplied 4.04 binaries."""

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
    UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_PC, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFStage2A.mod"
SOURCE_PATH = HERE / "route_f_stage2a.c"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
DEFAULT_LIBMPR = pathlib.Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")
ALT_LIBMPR = pathlib.Path("/home/brennan/a7iii/a7iii/nflasha15_ext/lib/libmpr.so")
STAGE2_SOURCE_PATH = HERE.parent / "route_f_stage2_mod" / "route_f_stage2.c"

PHYS_DELTA = 0x60000000
FW_BASE = 0x035C6000
FW_END = 0x04800000
AVCAM_PHYS = 0x035C6000
G3C_PHYS = 0x0433CCAC
VT_SLOT_PA = 0x046A8650
STANDBY_SLOT1A_PA = 0x0433A378
STANDBY_SLOT1B_PA = 0x0433A380
ORIG_SLOT = 0x636B12E5
STAGE2_ENTRY = 0x64695D01
STUB_PA = 0x04695D00
STUB_VA = 0x64695D00
SCRATCH_PA = 0x04695E00
SCRATCH_VA = 0x64695E00
ZERO_CHECK_LEN = 0x140
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")
LOG_PATH = "/tmp_bt/mods/route_f_stage2a.log"

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000
STOCK_STOP = 0x636B12E4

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
STUB_WORDS = (
    0x4A10B41C, 0x60134B10, 0xF1036853, 0x60530301, 0x60D16090,
    0xE010F8C2, 0x7D0BB189, 0x684B6153, 0xB1636193, 0xF5B48F1C,
    0xD1066F70, 0xF5B48F5C, 0xD1026F07, 0x644CF44F, 0x6B9C871C,
    0xBC1C61D4, 0xF008F8DF, 0x64695E00, 0x1337C0DE, 0x636B12E5,
)
STUB_BYTES = struct.pack("<20I", *STUB_WORDS)
FORBIDDEN_PA = {
    G3C_PHYS,
    0x635D6106, 0x63957D66, 0x63957FE2,
    0x035D6106, 0x03957D66, 0x03957FE2,
}
ALLOWED_WRITE_RANGES = [
    (pa, 4) for pa, _stock, _target in RODATA_PA
] + [(VT_SLOT_PA, 4), (STUB_PA, len(STUB_BYTES))]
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
    assert name.split(b"\0", 1)[0] == b"Route F Stage 2A", f"wrong module name {name!r}"
    assert bss == 0 and hooks == 0, f"expected bss=0/hooks=0; got {bss}/{hooks}"
    assert on_off == off_off, "ON and OFF must share route_f_stage2a_life"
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


def parse_c_stub_words(source_path):
    source = source_path.read_text()
    match = re.search(r"static const u32 STAGE2_STUB\[20\]\s*=\s*\{(.*?)\n\};",
                      source, re.S)
    assert match, "C source has no fixed STAGE2_STUB[20] array"
    words = tuple(int(value, 16) for value in re.findall(r"0x([0-9a-fA-F]+)u", match.group(1)))
    return words


def check_stub_identity():
    stage2a_words = parse_c_stub_words(SOURCE_PATH)
    stage2_words = parse_c_stub_words(STAGE2_SOURCE_PATH)
    assert stage2a_words == stage2_words, "Stage 2A stub differs from the k8 Stage 2 source"
    assert stage2a_words == STUB_WORDS, "Stage 2A stub differs from the inherited k8 pin"


def check_stock_firmware(fw_path, lib_path):
    firmware = fw_path.read_bytes()
    libmpr = lib_path.read_bytes()
    assert len(firmware) == FIRMWARE_SIZE, f"unexpected av-cam.bin size: {len(firmware)}"
    assert len(libmpr) == LIBMPR_SIZE, f"unexpected libmpr.so size: {len(libmpr)}"
    assert hashlib.sha256(firmware).hexdigest() == FIRMWARE_SHA256, \
        "av-cam.bin SHA-256 does not match the pinned 4.04 image"
    assert hashlib.sha256(libmpr).hexdigest() == LIBMPR_SHA256, \
        "libmpr.so SHA-256 does not match the pinned extracted binary"
    window = make_firmware_window(firmware)
    assert window[AVCAM_PHYS - FW_BASE:AVCAM_PHYS - FW_BASE + 16] == LIRO, \
        "LIRO header differs from the expected 4.04 header"
    for va, stock, _target in RODATA:
        actual = read_word(window, va - PHYS_DELTA)
        assert actual == stock, f"stock .rodata mismatch VA {va:08x}: {actual:08x}"
    for pa, stock in DROPPED_TARGETS:
        actual = read_word(window, pa)
        assert actual == stock, f"stock standby word mismatch PA {pa:08x}: {actual:08x}"
    assert read_word(window, VT_SLOT_PA) == ORIG_SLOT, \
        f"stock vt_sfmc_timing[2] mismatch: {read_word(window, VT_SLOT_PA):08x}"
    assert window[G3C_PHYS - FW_BASE] == 0, "stock G+0x3c byte is not zero"
    zero = window[STUB_PA - FW_BASE:STUB_PA - FW_BASE + ZERO_CHECK_LEN]
    assert len(zero) == ZERO_CHECK_LEN and not any(zero), "Stage-2 zero window is not all zero"
    assert libmpr[LIBMPR_OFFSET:LIBMPR_OFFSET + 4] == LIBMPR_STOCK, \
        f"stock libmpr word mismatch: {libmpr[LIBMPR_OFFSET:LIBMPR_OFFSET + 4].hex()}"
    pass_group("Pinned av-cam.bin/libmpr sizes and hashes; retained and standby stock words, VT, and zero window match")
    return firmware, libmpr, window


def minimal_arm_elf(code):
    """Wrap the 80 raw stub bytes as an ELF32 .text section for llvm-objdump."""
    ident = b"\x7fELF" + bytes((1, 1, 1, 0, 0)) + bytes(7)
    shstr = b"\0.text\0.shstrtab\0"
    ehdr = struct.pack(
        "<16sHHIIIIIHHHHHH", ident, 1, 40, 1, STUB_VA | 1, 0, 0x180,
        0x05000000, len(code), 0, 0, 40, 3, 2,
    )
    text_shdr = struct.pack(
        "<IIIIIIIIII", 1, 1, 0x6, STUB_VA, 0x100, len(code), 0, 0, 4, 0,
    )
    str_shdr = struct.pack(
        "<IIIIIIIIII", 7, 3, 0, 0, 0x160, len(shstr), 0, 0, 1, 0,
    )
    image = bytearray(0x180 + 3 * 40)
    image[:len(ehdr)] = ehdr
    image[0x100:0x100 + len(code)] = code
    image[0x160:0x160 + len(shstr)] = shstr
    image[0x180 + 40:0x180 + 80] = text_shdr
    image[0x180 + 80:0x180 + 120] = str_shdr
    return bytes(image)


def check_stub_disassembly():
    check_stub_identity()
    objdump = shutil.which("llvm-objdump")
    assert objdump, "llvm-objdump is required for the Stage-2 stub check"
    with tempfile.TemporaryDirectory(prefix="route-f-stage2-") as temp_dir:
        elf = pathlib.Path(temp_dir) / "stage2_stub.elf"
        elf.write_bytes(minimal_arm_elf(STUB_BYTES))
        result = subprocess.run(
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(elf)],
            capture_output=True, text=True,
        )
    assert result.returncode == 0, f"llvm-objdump failed: {result.stderr}"
    text = result.stdout.lower()
    for instruction in ("push", "ldrh", "cmp.w", "mov.w", "strh", "pop", "ldr.w"):
        assert instruction in text, f"stub disassembly lacks {instruction!r}:\n{result.stdout}"
    pass_group("Stage 2A STAGE2_STUB matches the parsed k8 source; llvm-objdump decodes required Thumb-2 instructions")
    return result.stdout


def setup_stub_machine():
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    machine.mem_map(0x64695000, 0x2000)
    machine.mem_write(STUB_VA, STUB_BYTES)
    machine.mem_map(0x636B1000, 0x1000)
    machine.mem_map(0x20000000, 0x20000)
    machine.mem_write(SCRATCH_VA, bytes(32))
    return machine


def call_stub(machine, r0, r1, r2, r3, r4, sp, lr):
    regs = {
        UC_ARM_REG_R0: r0, UC_ARM_REG_R1: r1, UC_ARM_REG_R2: r2,
        UC_ARM_REG_R3: r3, UC_ARM_REG_R4: r4, UC_ARM_REG_SP: sp,
        UC_ARM_REG_LR: lr,
    }
    for reg, value in regs.items():
        machine.reg_write(reg, value)
    machine.emu_start(STUB_VA | 1, STOCK_STOP, count=400)
    for reg, value in regs.items():
        actual = machine.reg_read(reg)
        assert actual == value, f"stub changed register {reg}: {actual:08x} != {value:08x}"
    assert machine.reg_read(UC_ARM_REG_PC) == STOCK_STOP, \
        f"stub chained to {machine.reg_read(UC_ARM_REG_PC):08x}, expected {STOCK_STOP:08x}"


def check_stub_emulation():
    machine = setup_stub_machine()
    param = 0x20010000
    rec = 0x20011000
    prm = bytearray(0x40)
    struct.pack_into("<I", prm, 0x04, rec)
    prm[0x14] = 0x07
    machine.mem_write(param, bytes(prm))
    rec_data = bytearray(0x50)
    struct.pack_into("<I", rec_data, 0x38, 0x08700F00)
    machine.mem_write(rec, bytes(rec_data))

    call_stub(machine, 0x64112233, param, 0xAAAAAAAA, 0xBBBBBBBB,
              0xCCCCCCCC, 0x2001F000, 0x636B1001)
    assert struct.unpack_from("<I", machine.mem_read(rec, 0x50), 0x38)[0] == 0x08700CC0
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32)) == (
        0x1337C0DE, 1, 0x64112233, param, 0x636B1001, 7, rec, 0x08700CC0,
    )

    struct.pack_into("<I", prm, 0x04, rec)
    machine.mem_write(param, bytes(prm))
    struct.pack_into("<I", rec_data, 0x38, 0x04380780)
    machine.mem_write(rec, bytes(rec_data))
    call_stub(machine, 0x64001122, param, 0x1234ABCD, 0xF00DBAAD,
              0x10203040, 0x2001F000, 0x636B2001)
    assert struct.unpack_from("<I", machine.mem_read(rec, 0x50), 0x38)[0] == 0x04380780
    assert struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32)) == (
        0x1337C0DE, 2, 0x64001122, param, 0x636B2001, 7, rec, 0x04380780,
    )

    call_stub(machine, 0x6400A001, 0, 0x12345678, 0x87654321,
              0x0BADF00D, 0x2001F000, 0x636B3001)
    assert struct.unpack_from("<I", machine.mem_read(SCRATCH_VA, 32), 4)[0] == 3

    null_param = 0x20012000
    machine.mem_write(null_param, bytes(0x40))
    machine.mem_write(null_param + 0x14, b"\x09")
    call_stub(machine, 0x6400B002, null_param, 0x11223344, 0x55667788,
              0xAABBCCDD, 0x2001F000, 0x636B4001)
    scratch = struct.unpack("<8I", machine.mem_read(SCRATCH_VA, 32))
    assert scratch[1] == 4 and scratch[5] == 9 and scratch[6] == 0
    assert scratch[7] == 0x04380780
    pass_group("Thumb emulation covers 4K width-only patch, HD no-op, null pointers, register preservation, and chaining")


def live_image(stock_window):
    image = bytearray(stock_window)
    write_word(image, STANDBY_SLOT1A_PA, 0x08700F00)
    write_word(image, STANDBY_SLOT1B_PA, 0x0F000001)
    image[G3C_PHYS - FW_BASE:G3C_PHYS - FW_BASE + 4] = b"\x00\x11\x22\x33"
    return image


def assert_no_dropped_access(result, label):
    accesses = [event for event in result["events"] if event[0] in ("pread", "pwrite")]
    for event in accesses:
        _kind, pa, count = event
        for dropped in DROPPED_PAS:
            assert pa + count <= dropped or dropped + 4 <= pa, \
                f"{label} touched dropped PA {dropped:08x} via {event}"


def assert_no_dropped_writes(result, label):
    write_pas = [pa for pa, _count, _payload in result["writes"]]
    assert not any(pa in DROPPED_PAS for pa in write_pas), \
        f"{label} pwrite64 PA set contains a dropped target: {write_pas!r}"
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
                assert r1 == (O_RDWR | O_SYNC), f"/dev/mem opened with flags {r1:#x}"
                if fail_dev_open:
                    uc.reg_write(UC_ARM_REG_R0, (-13) & 0xFFFFFFFF)
                else:
                    fd_table[10] = path
                    uc.reg_write(UC_ARM_REG_R0, 10)
            elif path == LOG_PATH:
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND)
                assert r2 == 0o644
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
            assert r3 == 0 and r5 == 0, f"pread64 ABI r3={r3:#x}, r5={r5:#x}"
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
            assert r3 == 0 and r5 == 0, f"pwrite64 ABI r3={r3:#x}, r5={r5:#x}"
            pa, requested = r4, r2
            payload = bytes(uc.mem_read(r1, requested))
            events.append(("pwrite", pa, requested))
            writes.append((pa, requested, payload))
            for forbidden in FORBIDDEN_PA:
                assert not intersects(pa, requested, forbidden, 1), \
                    f"forbidden physical address write {forbidden:08x}"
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
            assert payload.endswith("\n") and payload.count("\n") == 1, \
                f"log write did not contain one line: {payload!r}"
            logs.append(payload[:-1])
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_MPROTECT:
            mprotect_calls.append((r0, r1, r2))
            assert r0 == (lib_va & ~0xFFF) and r1 == 0x1000
            assert r2 in (3, 5, 7), f"unexpected mprotect prot {r2:#x}"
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
            raise AssertionError(
                f"unexpected syscall {nr:#x} r0={r0:#x} r1={r1:#x} r2={r2:#x} "
                f"r3={r3:#x} r4={r4:#x} r5={r5:#x}"
            )

    machine.hook_add(UC_HOOK_INTR, hook_intr)
    machine.hook_add(UC_HOOK_MEM_WRITE, hook_mem_write)
    machine.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    machine.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    machine.reg_write(UC_ARM_REG_R0, on_arg)
    machine.emu_start(MOD_BASE + (entry | 1), RET_SENTINEL, count=10_000_000)
    result = machine.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    assert not fd_table, f"file descriptors left open: {fd_table}"
    maps_bytes_read = sum(event[1] for event in events if event[0] == "read_maps")
    return {
        "result": result, "events": events, "writes": writes, "logs": logs,
        "opens": opens, "firmware": firmware_window,
        "libmpr": bytes(machine.mem_read(lib_va, 4)) if libmpr_present else None,
        "lib_writes": lib_writes, "mprotect": mprotect_calls,
        "cacheflush": cacheflush_calls, "g3c_reads": g3c_reads,
        "maps_bytes_read": maps_bytes_read,
    }


def assert_no_writes(result):
    assert not result["writes"] and not result["lib_writes"], \
        f"refusal wrote physical or libmpr bytes: {result['writes']} / {result['lib_writes']}"


def assert_log(result, text):
    assert text in result["logs"], f"missing log line {text!r}:\n" + "\n".join(result["logs"])


def check_on(code, entry, stock_window):
    image = live_image(stock_window)
    initial = bytearray(image)
    initial_lib = LIBMPR_STOCK
    result = run_life(code, entry, 1, image, libmpr_bytes=initial_lib)
    assert result["result"] == 0, f"ON returned {result['result']}"
    assert_log(result, "rfs2a_on")
    assert all(not line.startswith("rfs2_") for line in result["logs"])
    assert result["libmpr"] == LIBMPR_TARGET
    for pa, _stock, target in RODATA_PA:
        assert read_word(result["firmware"], pa) == target
    for pa, _stock in DROPPED_TARGETS:
        assert read_word(result["firmware"], pa) == read_word(initial, pa)
    assert read_word(result["firmware"], VT_SLOT_PA) == STAGE2_ENTRY
    assert result["firmware"][STUB_PA - FW_BASE:STUB_PA - FW_BASE + 80] == STUB_BYTES
    assert result["firmware"][G3C_PHYS - FW_BASE:G3C_PHYS - FW_BASE + 4] == b"\x00\x11\x22\x33"
    assert result["g3c_reads"] and all(count == 1 for _pa, count in result["g3c_reads"]), \
        f"G+0x3c was not read only as one byte: {result['g3c_reads']}"
    assert len(result["writes"]) > len(RODATA_PA), "partial-I/O loops were not exercised"
    assert result["mprotect"] == [
        (LIBMPR_BASE + LIBMPR_PGOFF, 0x1000, 7),
        (LIBMPR_BASE + LIBMPR_PGOFF, 0x1000, 5),
    ]
    assert result["cacheflush"] == [(LIBMPR_BASE + LIBMPR_OFFSET,
                                      LIBMPR_BASE + LIBMPR_OFFSET + 4, 0)]
    assert result["opens"][0] == (LOG_PATH, O_WRONLY | O_CREAT | O_APPEND, 0o644)
    assert result["opens"][1] == ("/dev/mem", O_RDWR | O_SYNC, 0)
    assert len(LIBMPR_MAP_PATH) > 256 and result["maps_bytes_read"] > 256, \
        "long /proc/self/maps line was not streamed through multiple reads"
    first_stub_write = next(i for i, event in enumerate(result["events"])
                             if event[0] == "pwrite" and event[1] == STUB_PA)
    first_vt_write = next(i for i, event in enumerate(result["events"])
                          if event[0] == "pwrite" and event[1] == VT_SLOT_PA)
    assert first_stub_write < first_vt_write, "VT slot was written before the stub"
    assert any(event[0] == "pread" and event[1] == STUB_PA and i < first_vt_write
               for i, event in enumerate(result["events"])), "stub readback did not precede VT write"
    assert max(i for i, event in enumerate(result["events"])
               if event[0] == "pwrite" and event[1] < VT_SLOT_PA) < first_vt_write
    assert_no_dropped_writes(result, "ON")
    # The transaction starts from the live standby descriptor and stock DMM words.
    assert read_word(initial, STANDBY_SLOT1A_PA) == 0x08700F00
    assert read_word(initial, STANDBY_SLOT1B_PA) == 0x0F000001
    return result, initial


def check_idempotent_and_off(code, entry, stock_window, on_result, initial):
    second = run_life(code, entry, 1, bytearray(on_result["firmware"]),
                      libmpr_bytes=LIBMPR_TARGET)
    assert second["result"] == 0 and not second["writes"] and not second["lib_writes"]
    assert_log(second, "rfs2a_already_on")

    off_image = bytearray(on_result["firmware"])
    scratch_values = (0x1337C0DE, 2, 0x64112233, 0x20010000,
                      0x636B1001, 7, 0x20011000, 0x08700CC0)
    struct.pack_into("<8I", off_image, SCRATCH_PA - FW_BASE, *scratch_values)
    off = run_life(code, entry, 0, off_image, libmpr_bytes=LIBMPR_TARGET)
    assert off["result"] == 0, f"OFF returned {off['result']}"
    assert_log(off, "rfs2a_vt_off")
    assert_log(off, "rfs2a_scratch " + " ".join(
        f"w{i}={word:08x}" for i, word in enumerate(scratch_values)))
    assert_log(off, "rfs2a_off")
    assert read_word(off["firmware"], VT_SLOT_PA) == ORIG_SLOT
    for pa, _stock in DROPPED_TARGETS:
        assert read_word(off["firmware"], pa) == read_word(initial, pa)
    for pa, stock, _target in RODATA_PA:
        assert read_word(off["firmware"], pa) == stock
    assert off["libmpr"] == LIBMPR_STOCK
    assert off["firmware"][STUB_PA - FW_BASE:STUB_PA - FW_BASE + 80] == bytes(80)
    assert struct.unpack_from("<8I", off["firmware"], SCRATCH_PA - FW_BASE) == scratch_values
    # OFF restores every changed target while retaining the scratch record.
    expected = bytearray(initial)
    struct.pack_into("<8I", expected, SCRATCH_PA - FW_BASE, *scratch_values)
    assert off["firmware"] == expected, "OFF did not restore the original physical image byte-for-byte"
    vt_write = next(i for i, event in enumerate(off["events"])
                    if event[0] == "pwrite" and event[1] == VT_SLOT_PA)
    scratch_read = next(i for i, event in enumerate(off["events"])
                        if event[0] == "pread" and event[1] == SCRATCH_PA and event[2] >= 4)
    stub_clear = next(i for i, event in enumerate(off["events"])
                      if event[0] == "pwrite" and event[1] == STUB_PA)
    first_row_write = next(i for i, event in enumerate(off["events"])
                           if event[0] == "pwrite" and event[1] == RODATA_PA[0][0])
    assert vt_write < scratch_read < stub_clear < first_row_write, \
        "OFF must restore VT, log scratch, clear the stub, then restore retained rows"
    assert_no_dropped_writes(off, "OFF")
    assert off["writes"]
    pass_group("ON patches 12 retained words, stub, VT, and libmpr with partial syscalls and ARM EABI offsets")
    pass_group("Second ON is idempotent; OFF restores byte-identical state and preserves the scratch record")
    return off


def check_refusals(code, entry, stock_window):
    cases = []

    bad_liro = live_image(stock_window)
    bad_liro[AVCAM_PHYS - FW_BASE] ^= 1
    cases.append(("bad LIRO", bad_liro, {}, "rfs2a_liro_bad"))

    bad_guard = live_image(stock_window)
    bad_guard[G3C_PHYS - FW_BASE] = 1
    cases.append(("nonzero G+0x3c", bad_guard, {}, "rfs2a_g3c_nonzero 00000001"))

    bad_rodata = live_image(stock_window)
    write_word(bad_rodata, RODATA_PA[4][0], 0xDEADBEEF)
    cases.append(("unexpected .rodata", bad_rodata, {}, "rfs2a_rodata_unexpected 63e341e8"))

    dirty_stub = live_image(stock_window)
    dirty_stub[STUB_PA - FW_BASE + 0x135] = 0xA5
    cases.append(("dirty 0x140-byte stub window", dirty_stub, {}, "rfs2a_stub_window_dirty 04695e35"))

    bad_vt = live_image(stock_window)
    write_word(bad_vt, VT_SLOT_PA, 0xDEADBEEF)
    cases.append(("unexpected VT slot", bad_vt, {}, "rfs2a_vt_unexpected deadbeef"))

    bad_lib = live_image(stock_window)
    result = run_life(code, entry, 1, bad_lib, libmpr_bytes=bytes.fromhex("deadbeef"))
    assert result["result"] < 0
    assert any(line.startswith("rfs2a_libmpr_unexpected ") for line in result["logs"]), result["logs"]
    assert_no_writes(result)
    assert not any(event[0] == "pwrite" for event in result["events"])
    pass_group("Unexpected libmpr word refuses before any /dev/mem or libmpr write")

    for label, image, kwargs, expected_log in cases:
        result = run_life(code, entry, 1, image, **kwargs)
        assert result["result"] < 0, f"{label} returned {result['result']}"
        assert_log(result, expected_log)
        assert_no_writes(result)
    pass_group("Refusals cover bad LIRO/guard, unexpected retained table/VT values, and dirty stub window")

    g3c_read_fail = run_life(code, entry, 1, live_image(stock_window),
                             fail_pread_once_pa=G3C_PHYS)
    assert g3c_read_fail["result"] < 0
    assert_log(g3c_read_fail, "rfs2a_g3c_read_err")
    assert_no_writes(g3c_read_fail)
    pass_group("G+0x3c read failure refuses without writes")


def check_rollback_and_unmapped(code, entry, stock_window):
    source = live_image(stock_window)
    original = bytearray(source)
    fail_pa = RODATA_PA[2][0]
    pwrite_failure = run_life(code, entry, 1, source,
                              fail_pwrite_once_pa=fail_pa)
    assert pwrite_failure["result"] < 0
    assert any(line.startswith("rfs2a_rodata_write_err ") for line in pwrite_failure["logs"])
    assert_log(pwrite_failure, "rfs2a_rollback")
    assert pwrite_failure["firmware"] == original, "pwrite failure did not roll back physical writes"
    assert pwrite_failure["libmpr"] == LIBMPR_STOCK
    pass_group("Partial pwrite failure rolls back all earlier /dev/mem writes")

    source = live_image(stock_window)
    original = bytearray(source)
    readback_failure = run_life(code, entry, 1, source,
                                corrupt_readback_once_pa=RODATA_PA[1][0])
    assert readback_failure["result"] < 0
    assert any(line.startswith("rfs2a_rodata_write_err ") for line in readback_failure["logs"])
    assert readback_failure["firmware"] == original, "readback mismatch did not roll back physical writes"
    pass_group("Corrupt readback triggers byte-exact /dev/mem rollback")

    source = live_image(stock_window)
    original = bytearray(source)
    lib_fail = run_life(code, entry, 1, source, fail_cacheflush_once=True)
    assert lib_fail["result"] < 0
    assert any(line.startswith("rfs2a_libmpr_patch_err ") for line in lib_fail["logs"])
    assert lib_fail["firmware"] == original, "libmpr failure did not roll back /dev/mem writes"
    assert lib_fail["libmpr"] == LIBMPR_STOCK, "libmpr failure did not restore its word"
    assert len(lib_fail["lib_writes"]) >= 2, "libmpr failure rollback path was not exercised"
    pass_group("libmpr cacheflush failure restores its word and rolls back /dev/mem writes")

    absent = run_life(code, entry, 1, live_image(stock_window), libmpr_present=False)
    assert absent["result"] == 1
    assert_log(absent, "rfs2a_on")
    assert_log(absent, "libmpr_not_in_self")
    assert read_word(absent["firmware"], VT_SLOT_PA) == STAGE2_ENTRY
    assert not absent["lib_writes"]
    absent_off = run_life(code, entry, 0, bytearray(absent["firmware"]), libmpr_present=False)
    assert absent_off["result"] == 1
    assert_log(absent_off, "rfs2a_off")
    assert read_word(absent_off["firmware"], VT_SLOT_PA) == ORIG_SLOT
    pass_group("Unmapped libmpr uses return-1 sentinel while ON/OFF restore RTOS state")


def check_mapping_offset_guard(code, entry, stock_window):
    result = run_life(code, entry, 1, live_image(stock_window), wrong_mpr_offset=True)
    assert result["result"] < 0
    assert any(line.startswith("rfs2a_maps_bad ") for line in result["logs"])
    assert_no_writes(result)
    pass_group("RX mapping offset/range guard refuses an unresolved libmpr site before writes")


def check_standby_sensitivity(code, entry, stock_window):
    cases = []
    stock = bytearray(stock_window)
    cases.append(("stock standby words", stock))

    slot1_live = bytearray(stock_window)
    write_word(slot1_live, STANDBY_SLOT1A_PA, 0x08700F00)
    write_word(slot1_live, STANDBY_SLOT1B_PA, 0x0F000001)
    cases.append(("live Slot 1 descriptor", slot1_live))

    slot1_zero_dmm_target = bytearray(stock_window)
    write_word(slot1_zero_dmm_target, STANDBY_SLOT1A_PA, 0)
    write_word(slot1_zero_dmm_target, STANDBY_SLOT1B_PA, 0)
    for pa, _stock in DROPPED_TARGETS[:6]:
        write_word(slot1_zero_dmm_target, pa, 0x00000CC0)
    cases.append(("zero Slot 1 with target DMM words", slot1_zero_dmm_target))

    for label, initial in cases:
        before = bytearray(initial)
        on = run_life(code, entry, 1, initial, libmpr_bytes=LIBMPR_STOCK)
        assert on["result"] == 0, f"ON refused in {label}: {on['result']}"
        assert_log(on, "rfs2a_on")
        assert_no_dropped_writes(on, f"{label} ON")
        for pa, _value in DROPPED_TARGETS:
            assert read_word(on["firmware"], pa) == read_word(before, pa), \
                f"ON changed dropped standby target {pa:08x} in {label}"

        off = run_life(code, entry, 0, bytearray(on["firmware"]),
                       libmpr_bytes=LIBMPR_TARGET)
        assert off["result"] == 0, f"OFF failed in {label}: {off['result']}"
        assert_log(off, "rfs2a_off")
        assert_no_dropped_writes(off, f"{label} OFF")
        assert off["firmware"] == before, f"OFF did not restore cleanly in {label}"
        assert off["libmpr"] == LIBMPR_STOCK
    pass_group("Stage 2A ON/OFF succeeds for stock, live Slot 1, and zero Slot 1/target DMM standby states without accessing dropped words")


def main():
    fw_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    lib_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_LIBMPR
    if not lib_path.is_file() and ALT_LIBMPR.is_file():
        lib_path = ALT_LIBMPR
    firmware, _libmpr, stock_window = check_stock_firmware(fw_path, lib_path)
    code, entry = load_mod(MOD_PATH)
    check_stub_disassembly()
    check_stub_emulation()
    on_result, initial = check_on(code, entry, stock_window)
    check_idempotent_and_off(code, entry, stock_window, on_result, initial)
    check_refusals(code, entry, stock_window)
    check_rollback_and_unmapped(code, entry, stock_window)
    check_mapping_offset_guard(code, entry, stock_window)
    check_standby_sensitivity(code, entry, stock_window)
    print(f"All {PASS_GROUPS}/{PASS_GROUPS} RouteFStage2A Unicorn check groups passed.")


if __name__ == "__main__":
    main()
