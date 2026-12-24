#!/usr/bin/env python3
"""Offline Unicorn selftest for Step3ADump.mod against the real 4.04 av-cam image."""

import pathlib
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_INTR
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_R5,
    UC_ARM_REG_R7,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "Step3ADump.mod"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

PHYS_DELTA = 0x60000000
FW_BASE = 0x035C6000
FW_END = 0x04800000
SCAN_BASE = 0x11000000
SCAN_END = 0x12000000
SCAN_SIZE = SCAN_END - SCAN_BASE
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")
LOG_PATH = "/tmp_bt/mods/step3a_dump.log"

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000

FORBIDDEN_SYSCALLS = {181, 125, 26, 0xF0002}

BLOCKS = [
    (0x63E38FB8, 0x08700F00, 0x08700CC0),
    (0x63E38FE0, 0x08700F00, 0x08700CC0),
    (0x63E39008, 0x08700F00, 0x08700CC0),
    (0x63E39030, 0x08700F00, 0x08700CC0),
    (0x63E39058, 0x08700F00, 0x08700CC0),
    (0x63E39080, 0x08700F00, 0x08700CC0),
    (0x63E34EE8, 0x08004650, 0x0800001E),
    (0x63E34F4C, 0x08004650, 0x0800001E),
    (0x63E34FB0, 0x08003840, 0x08000018),
    (0x63E35014, 0x08003840, 0x08000018),
    (0x63E35078, 0x08003840, 0x08000018),
    (0x63E350DC, 0x08003840, 0x08000018),
    (0x63E34F28, 0x00000008, 0x00000000),
    (0x63E34F8C, 0x00000008, 0x00000000),
    (0x63E34FF0, 0x00000008, 0x00000000),
    (0x63E35054, 0x00000008, 0x00000000),
    (0x63E350B8, 0x00000008, 0x00000000),
    (0x63E3511C, 0x00000008, 0x00000000),
]

RAWBLK = [
    ("desc", 0x0433A2EC, 0x100),
    ("latch", 0x04688B20, 0x010),
    ("pintab", 0x04356E58, 0x120),
    ("st3b0", 0x04696000, 0x180),
    ("dmm4a", 0x03DE8ED8, 0x020),
    ("dmm4b", 0x03DE8F80, 0x020),
    ("dmm4c", 0x03DE9028, 0x020),
]


def load_mod(path):
    raw = path.read_bytes()
    magic, version, _flags, name, code_size, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2, "bad SMOD v2 header"
    assert name.split(b"\0", 1)[0] == b"Step 3A Dump", f"wrong mod name: {name!r}"
    assert bss == 0 and hooks == 0, f"expected bss=0 and hooks=0, got {bss}, {hooks}"
    assert on_off == off_off, "ON and OFF must share the same lifecycle entry"
    assert len(raw) >= 68 + code_size, "truncated SMOD code"
    return raw[68:68 + code_size], on_off


def read_word(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def expected_vtable_lines(tag, pa, size, firmware_window):
    out = []
    for offset in range(0, size, 16):
        words = struct.unpack_from("<4I", firmware_window, pa - FW_BASE + offset)
        va = pa + PHYS_DELTA + offset
        out.append(f"{tag} va={va:08x} " + " ".join(f"{value:08x}" for value in words))
    return out


def expected_rawblk_lines(firmware_window):
    out = []
    for tag, pa, size in RAWBLK:
        for offset in range(0, size, 16):
            words = struct.unpack_from("<4I", firmware_window, pa - FW_BASE + offset)
            va = pa + PHYS_DELTA + offset
            out.append(f"rawblk {tag:<6} {va:08x} " + " ".join(f"{value:08x}" for value in words))
    return out


def zero_runs(data):
    runs = []
    start = None
    for index, value in enumerate(data):
        if value == 0:
            if start is None:
                start = index
        elif start is not None:
            runs.append((start, index - start))
            start = None
    if start is not None:
        runs.append((start, len(data) - start))
    return runs


def expected_bss_lines(firmware_window):
    start = 0x04695000
    raw = firmware_window[start - FW_BASE:start - FW_BASE + 0x1B00]
    runs = zero_runs(raw)
    emitted = [
        f"s3a_bss_zero pa={start + offset:08x} va={start + offset + PHYS_DELTA:08x} "
        f"len={length:08x}"
        for offset, length in runs if length >= 0x100
    ][:16]
    best_offset, best_length = max(runs, key=lambda run: run[1], default=(0, 0))
    best = (f"s3a_bss_zero_best pa={start + best_offset:08x} "
            f"va={start + best_offset + PHYS_DELTA:08x} len={best_length:08x}")
    return emitted, best, runs


def check_static_firmware(firmware, firmware_window):
    assert len(firmware) <= FW_END - FW_BASE, "av-cam.bin exceeds its expected PA window"
    assert firmware_window[:len(firmware)] == firmware, "firmware window copy differs"
    assert firmware_window[0x035C6000 - FW_BASE:
                           0x035C6000 - FW_BASE + len(LIRO)] == LIRO, "real LIRO header mismatch"

    for va, stock, _patched in BLOCKS:
        pa = va - PHYS_DELTA
        actual = read_word(firmware_window, pa - FW_BASE)
        assert actual == stock, f"Stage-A stock mismatch at VA {va:08x}: {actual:08x}"

    vt1 = expected_vtable_lines("s3a_vt1", 0x046A8640, 0x50, firmware_window)
    vt2 = expected_vtable_lines("s3a_vt2", 0x046BB138, 0x180, firmware_window)
    bss_lines, bss_best, runs = expected_bss_lines(firmware_window)
    assert any(length >= 0x100 for _offset, length in runs), "expected a substantial BSS zero run"
    print(f"[PASS] Real av-cam.bin: LIRO, all 18 Stage-A stock words, "
          f"{len(vt1)} vt1 lines, {len(vt2)} vt2 lines, {len(runs)} BSS zero runs")
    return vt1, vt2, bss_lines, bss_best


def set_scan_value(scan_mem, base, offset, data):
    start = base - SCAN_BASE + offset
    scan_mem[start:start + len(data)] = data


def configured_scan_memory():
    data = bytearray(SCAN_SIZE)
    good = 0x11001000
    set_scan_value(data, good, 0x000, struct.pack("<I", 0x646A8648))
    set_scan_value(data, good, 0x1F4, struct.pack("<I", 6))
    set_scan_value(data, good, 0x1F8, bytes((0x50, 0x11, 0x22, 0x33)))
    set_scan_value(data, good, 0x200, b"\x50")
    set_scan_value(data, good, 0x2EC, b"\x34")
    set_scan_value(data, good, 0x2F0, struct.pack("<H", 3840))
    set_scan_value(data, good, 0x2F2, struct.pack("<H", 2160))
    set_scan_value(data, good, 0x2FA, b"\x06")
    set_scan_value(data, good, 0x300, b"\x48")
    set_scan_value(data, good, 0x306, struct.pack("<H", 24))
    set_scan_value(data, good, 0x39C, struct.pack("<I", 0x12345678))
    set_scan_value(data, good, 0x3A0, struct.pack("<I", 0x89ABCDEF))
    set_scan_value(data, good, 0x3A4, b"\x01")

    poison = 0x11004000
    set_scan_value(data, poison, 0x000, struct.pack("<I", 0x646A8648))
    set_scan_value(data, poison, 0x1F8, b"\xaa")
    set_scan_value(data, poison, 0x200, b"\xaa")
    return data, good, poison


def run_life(code, entry_offset, on_arg, firmware_window, scan_memory, *, fail_pas=None):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(MOD_BASE, 0x10000)
    uc.mem_write(MOD_BASE, code)
    uc.mem_map(STACK_TOP - 0x10000, 0x10000)
    uc.mem_map(RET_SENTINEL, 0x1000)

    logs = []
    opens = []
    writes = []
    write_fds = []
    pread_sizes = {}
    scan_chunk_reads = 0
    forbidden = []
    devmem_flags = []
    fd_table = {}

    def read_cstr(address):
        result = bytearray()
        while True:
            value = uc.mem_read(address, 1)[0]
            if value == 0:
                return result.decode("ascii")
            result.append(value)
            address += 1

    def phys_read(pa, count):
        if fail_pas and any(pa <= bad < pa + count for bad in fail_pas):
            return None
        if SCAN_BASE <= pa and pa + count <= SCAN_END:
            offset = pa - SCAN_BASE
            return bytes(scan_memory[offset:offset + count])
        if FW_BASE <= pa and pa + count <= FW_END:
            offset = pa - FW_BASE
            return bytes(firmware_window[offset:offset + count])
        raise AssertionError(f"pread outside modeled physical ranges: {pa:08x}+{count:x}")

    def hook_intr(machine, intno, _user_data):
        nonlocal scan_chunk_reads
        assert intno == 2, f"unexpected ARM interrupt {intno}"
        nr = machine.reg_read(UC_ARM_REG_R7)
        r0 = machine.reg_read(UC_ARM_REG_R0)
        r1 = machine.reg_read(UC_ARM_REG_R1)
        r2 = machine.reg_read(UC_ARM_REG_R2)
        r3 = machine.reg_read(UC_ARM_REG_R3)
        r4 = machine.reg_read(UC_ARM_REG_R4)
        r5 = machine.reg_read(UC_ARM_REG_R5)

        if nr in FORBIDDEN_SYSCALLS:
            forbidden.append(nr)
            machine.reg_write(UC_ARM_REG_R0, (-1) & 0xFFFFFFFF)
        elif nr == 5:  # open
            path = read_cstr(r0)
            opens.append((path, r1, r2))
            if path == "/dev/mem":
                devmem_flags.append(r1)
                assert r1 == 0 and r2 == 0, f"/dev/mem must open O_RDONLY only: {r1}, {r2}"
                fd_table[10] = "devmem"
                machine.reg_write(UC_ARM_REG_R0, 10)
            elif path == LOG_PATH:
                assert r1 == (1 | 64 | 1024) and r2 == 0o644, \
                    f"wrong log open flags/mode: {r1}, {r2:o}"
                fd_table[11] = "log"
                machine.reg_write(UC_ARM_REG_R0, 11)
            else:
                raise AssertionError(f"unexpected open path: {path}")
        elif nr == 6:  # close
            assert r0 in fd_table, f"close on unexpected fd {r0}"
            del fd_table[r0]
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 4:  # write, only to the line log
            assert fd_table.get(r0) == "log", f"write to non-log fd {r0}"
            payload = bytes(machine.mem_read(r1, r2))
            assert payload.endswith(b"\n") and payload.count(b"\n") == 1, \
                f"write was not one complete log line: {payload!r}"
            line = payload[:-1].decode("ascii")
            writes.append(line)
            write_fds.append(r0)
            logs.append(line)
            machine.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 180:  # pread64
            assert fd_table.get(r0) == "devmem", f"pread64 on unexpected fd {r0}"
            assert r3 == 0 and r5 == 0, f"unexpected pread64 offset ABI: r3={r3}, r5={r5}"
            pread_sizes[r2] = pread_sizes.get(r2, 0) + 1
            if r2 == 512 and SCAN_BASE <= r4 < SCAN_END:
                scan_chunk_reads += 1
            payload = phys_read(r4, r2)
            if payload is None:
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            assert len(payload) == r2
            machine.mem_write(r1, payload)
            machine.reg_write(UC_ARM_REG_R0, r2)
        else:
            raise AssertionError(f"unexpected syscall {nr}")

    uc.hook_add(UC_HOOK_INTR, hook_intr)
    uc.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    uc.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    uc.reg_write(UC_ARM_REG_R0, 0)
    uc.reg_write(UC_ARM_REG_R1, on_arg)
    uc.emu_start(MOD_BASE + entry_offset, RET_SENTINEL)

    result = uc.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    assert forbidden == [], f"forbidden syscalls executed: {forbidden}"
    assert devmem_flags == [0], f"expected exactly one O_RDONLY /dev/mem open: {devmem_flags}"
    assert all(path in (LOG_PATH, "/dev/mem") for path, _flags, _mode in opens)
    assert write_fds == [11] * len(writes), f"writes escaped the log fd: {write_fds}"
    assert len(writes) == len(logs), "every log line must be emitted by its own write"
    assert not fd_table, f"file descriptors left open: {fd_table}"
    return {
        "result": result,
        "log": "\n".join(logs) + ("\n" if logs else ""),
        "lines": logs,
        "writes": writes,
        "opens": opens,
        "pread_sizes": pread_sizes,
        "scan_chunk_reads": scan_chunk_reads,
        "forbidden": forbidden,
    }


def assert_line(result, expected):
    assert expected in result["lines"], f"missing line {expected!r}\n{result['log']}"


def patch_stagea(firmware_window, indices, *, use_patched=True):
    out = bytearray(firmware_window)
    for index, (va, stock, patched) in enumerate(BLOCKS):
        value = patched if use_patched and index not in indices else stock
        struct.pack_into("<I", out, va - PHYS_DELTA - FW_BASE, value)
    return out


def main():
    firmware_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    firmware = firmware_path.read_bytes()
    assert len(firmware) <= FW_END - FW_BASE
    # av-cam.bin ends below 0x04800000; the unmapped tail is zero-filled in this offline fixture.
    firmware_window = bytearray(FW_END - FW_BASE)
    firmware_window[:len(firmware)] = firmware
    vt1_lines, vt2_lines, bss_lines, bss_best = check_static_firmware(firmware, firmware_window)
    code, entry = load_mod(MOD_PATH)
    scan_memory, good_base, poison_base = configured_scan_memory()

    # Case 1: a configured record passes Wave-28; a poison value pair fails it.
    stock_before = bytes(firmware_window)
    case1 = run_life(code, entry, 1, firmware_window, scan_memory)
    assert case1["result"] == 0, case1["result"]
    assert_line(case1, "s3a_begin on=1")
    assert_line(case1, "s3a_timing src=scan phys=11001000 ff=00000006 f1f8=50 f200=50 "
                        "w=3840 h=2160 fps=24 codec=06 src34=34 src48=48 "
                        "w39c=12345678 w3a0=89abcdef sig=PASS")
    assert_line(case1, "s3a_timing src=scan phys=11004000 ff=00000000 f1f8=aa f200=aa "
                        "w=0 h=0 fps=0 codec=00 src34=00 src48=00 "
                        "w39c=00000000 w3a0=00000000 sig=FAIL")
    assert_line(case1, "s3a_timing_done hits=2 sig_pass=1 rerrs=0")
    assert_line(case1, "s3a_stagea patched=0/18 stock=18 other=0 rerr=0")
    assert [line for line in case1["lines"] if line.startswith("s3a_vt1 ")] == vt1_lines
    assert [line for line in case1["lines"] if line.startswith("s3a_vt2 ")] == vt2_lines
    rawblk_lines = expected_rawblk_lines(firmware_window)
    assert len(rawblk_lines) == 65
    observed_rawblk = [line for line in case1["lines"] if line.startswith("rawblk ")]
    assert observed_rawblk == rawblk_lines, f"rawblk lines differ: {len(observed_rawblk)} vs {len(rawblk_lines)}"
    st3b0_lines = [line for line in observed_rawblk if line.startswith("rawblk st3b0 ")]
    assert len(st3b0_lines) == 24
    assert st3b0_lines[0].split()[2] == "64696000"
    assert st3b0_lines[-1].split()[2] == "64696170"
    for tag, start_va, end_va in (
        ("dmm4a", "63de8ed8", "63de8ee8"),
        ("dmm4b", "63de8f80", "63de8f90"),
        ("dmm4c", "63de9028", "63de9038"),
    ):
        tag_lines = [line for line in observed_rawblk if line.startswith(f"rawblk {tag} ")]
        assert len(tag_lines) == 2
        assert tag_lines[0].split()[2] == start_va
        assert tag_lines[-1].split()[2] == end_va
    assert not any(line.startswith("rawblk st3scr ") for line in observed_rawblk)
    assert not any(line.startswith("rawblk canary ") for line in observed_rawblk)
    assert not any(line.startswith(("rawblk st3tbl ", "rawblk st3cch ", "rawblk st3vsy "))
                   for line in observed_rawblk)
    observed_runs = [line for line in case1["lines"] if line.startswith("s3a_bss_zero pa=")]
    assert observed_runs == bss_lines, f"BSS zero runs differ: {observed_runs} != {bss_lines}"
    assert_line(case1, bss_best)
    assert_line(case1, "s3a_done")
    assert bytes(firmware_window) == stock_before, "read-only lifecycle changed firmware fixture"
    assert case1["scan_chunk_reads"] == (SCAN_END - SCAN_BASE) // 512
    print("[PASS] 1. Timing hit and poison signature: PASS vs FAIL; real vtable/BSS readback matches")

    # ON and OFF run the same read-only snapshot; only the begin marker changes.
    case1_off = run_life(code, entry, 0, firmware_window, scan_memory)
    assert case1_off["result"] == 0
    assert_line(case1_off, "s3a_begin on=0")
    normalized_on = [line for line in case1["lines"] if not line.startswith("s3a_begin ")]
    normalized_off = [line for line in case1_off["lines"] if not line.startswith("s3a_begin ")]
    assert normalized_on == normalized_off, "ON and OFF emitted different snapshots"
    print("[PASS] ON and OFF emit the same read-only snapshot")

    # Case 2: all patched, then two stock reverts. The mod detects both states without writing.
    all_patched = patch_stagea(firmware_window, set())
    case2_all = run_life(code, entry, 1, all_patched, bytearray(SCAN_SIZE))
    assert case2_all["result"] == 0
    assert_line(case2_all, "s3a_stagea patched=18/18 stock=0 other=0 rerr=0")
    assert not any(line.startswith("s3a_blk_diff ") for line in case2_all["lines"])
    print("[PASS] 2a. Stage-A all 18 patched is recognized")

    two_reverted = patch_stagea(firmware_window, {2, 15})
    case2_partial = run_life(code, entry, 0, two_reverted, bytearray(SCAN_SIZE))
    assert case2_partial["result"] == 0
    assert_line(case2_partial, "s3a_blk_diff idx=2 va=63e39008 val=08700f00 state=stock")
    assert_line(case2_partial, "s3a_blk_diff idx=15 va=63e35054 val=00000008 state=stock")
    assert_line(case2_partial, "s3a_stagea patched=16/18 stock=2 other=0 rerr=0")
    print("[PASS] 2b. Two Stage-A stock reverts are reported, with 16/18 patched")

    run1_stagea = patch_stagea(firmware_window, {0, 1, 2, 3, 4, 5})
    case2_run1 = run_life(code, entry, 1, run1_stagea, bytearray(SCAN_SIZE))
    assert case2_run1["result"] == 0
    assert_line(case2_run1, "s3a_stagea patched=12/18 stock=6 other=0 rerr=0")
    assert sum(1 for line in case2_run1["lines"] if line.startswith("s3a_blk_diff ")) == 6
    print("[PASS] 2c. Run-1 Stage-A (12/18 patched, 6 create_ch stock) is recognized")

    case2_err = run_life(code, entry, 1, firmware_window, bytearray(SCAN_SIZE),
                         fail_pas={0x04688B20})
    assert case2_err["result"] == 0
    assert_line(case2_err, "rawblk latch 64688b20 ERR")
    err_rawblk = [line for line in case2_err["lines"] if line.startswith("rawblk ")]
    assert len(err_rawblk) == 65
    successful_rawblk = [line for line in err_rawblk if " ERR" not in line]
    assert len(successful_rawblk) == 64
    assert successful_rawblk == [
        line for line in rawblk_lines if not line.startswith("rawblk latch ")
    ]
    assert_line(case2_err, "s3a_done")
    print("[PASS] 2d. rawblk read failure emits ERR and continues dump (65 total, 64 successful)")

    # Case 3: LIRO mismatch must refuse before any later checks.
    bad_header = bytearray(firmware_window)
    bad_header[0x035C6000 - FW_BASE] ^= 0x01
    case3 = run_life(code, entry, 1, bad_header, bytearray(SCAN_SIZE))
    assert case3["result"] == -2, f"bad LIRO returned {case3['result']}"
    assert_line(case3, "s3a_begin on=1")
    assert_line(case3, "s3a_liro_bad")
    assert not any(line.startswith("s3a_timing") for line in case3["lines"])
    print("[PASS] 3. Bad LIRO returns -2 and refuses the dump")

    print("[PASS] 4. Read-only invariant held on every run: /dev/mem O_RDONLY; "
          "no pwrite64, mprotect, ptrace, or cacheflush")
    print("All Step3ADump Unicorn checks passed.")


if __name__ == "__main__":
    main()
