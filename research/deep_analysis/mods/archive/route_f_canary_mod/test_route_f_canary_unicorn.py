#!/usr/bin/env python3
"""Offline Unicorn checks for RouteFCanary.mod against the real av-cam image."""

import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

from unicorn import (Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB,
                     UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_CODE)
from unicorn.arm_const import (
    UC_ARM_REG_CPSR,
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_R5,
    UC_ARM_REG_R5,
    UC_ARM_REG_R7,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFCanary.mod"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

PHYS_DELTA = 0x60000000
FW_BASE = 0x035C6000
FW_END = 0x04800000
AVCAM_PHYS = 0x035C6000
G3C_PHYS = 0x0433CCAC
VT_SLOT_PA = 0x046A8650
ORIG_SLOT = 0x636B12E5
CANARY_ENTRY = 0x64695D01
STUB_PA = 0x04695D00
STUB_VA = 0x64695D00
SCRATCH_PA = 0x04695E00
SCRATCH_VA = 0x64695E00
ZERO_CHECK_LEN = 0x140
STUB_WORDS = (
    0x4A0AB40C, 0x60134B0A, 0xF1036853, 0x60530301, 0x60D16090,
    0xE010F8C2, 0x7D0BB119, 0x684B6153, 0xBC0C6193, 0xF000F8DF,
    0x636B12E5, 0x64695E00, 0x1337CAFE,
)
STUB_BYTES = struct.pack("<13I", *STUB_WORDS)
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")
LOG_PATH = "/tmp_bt/mods/route_f_canary.log"

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000
STOCK_STOP = 0x636B12E4

NR_WRITE = 4
NR_OPEN = 5
NR_CLOSE = 6
NR_PREAD64 = 180
NR_PWRITE64 = 181
O_RDWR = 2
O_WRONLY = 1
O_CREAT = 64
O_APPEND = 1024
O_SYNC = 0x101000
FORBIDDEN_WRITE_ADDRESSES = {0x0433CCAC, 0x635D6106, 0x63957D66, 0x63957FE2}


def load_mod(path):
    raw = path.read_bytes()
    magic, version, _flags, name, code_size, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2, "bad SMOD v2 header"
    assert name.split(b"\0", 1)[0] == b"Route F Canary", f"wrong mod name: {name!r}"
    assert bss == 0 and hooks == 0, f"expected bss=0 and hooks=0, got {bss}, {hooks}"
    assert on_off == off_off, "ON and OFF must share the canonical lifecycle entry"
    assert len(raw) >= 68 + code_size, "truncated SMOD code"
    return raw[68:68 + code_size], on_off


def read_word(data, pa):
    return struct.unpack_from("<I", data, pa - FW_BASE)[0]


def check_firmware(path):
    firmware = path.read_bytes()
    assert len(firmware) <= FW_END - FW_BASE, "av-cam.bin exceeds expected physical window"
    window = bytearray(FW_END - FW_BASE)
    window[:len(firmware)] = firmware
    assert window[AVCAM_PHYS - FW_BASE:AVCAM_PHYS - FW_BASE + 16] == LIRO
    assert read_word(window, VT_SLOT_PA) == ORIG_SLOT, \
        f"stock slot mismatch: {read_word(window, VT_SLOT_PA):08x}"
    zero_region = window[STUB_PA - FW_BASE:STUB_PA - FW_BASE + ZERO_CHECK_LEN]
    assert len(zero_region) == ZERO_CHECK_LEN and not any(zero_region), \
        "real av-cam image does not contain the expected zeroed canary window"
    assert read_word(window, G3C_PHYS) == 0, "G+0x3c guard is not zero in av-cam.bin"
    print("[PASS] Real av-cam.bin: LIRO matches, slot=636b12e5, G+0x3c=0, 0x140-byte canary window is zero")
    return firmware, window


def minimal_arm_elf(code):
    """Wrap the 52 raw stub bytes as one ARM ELF32 .text section for objdump."""
    ident = b"\x7fELF" + bytes((1, 1, 1, 0, 0)) + bytes(7)
    shstr = b"\0.text\0.shstrtab\0"
    ehdr = struct.pack(
        "<16sHHIIIIIHHHHHH", ident, 1, 40, 1, 0, 0, 0x160,
        0x05000000, 52, 0, 0, 40, 3, 2,
    )
    text_shdr = struct.pack(
        "<IIIIIIIIII", 1, 1, 0x6, STUB_VA, 0x100, len(code), 0, 0, 4, 0,
    )
    str_shdr = struct.pack(
        "<IIIIIIIIII", 7, 3, 0, 0, 0x140, len(shstr), 0, 0, 1, 0,
    )
    image = bytearray(0x160 + 3 * 40)
    image[:len(ehdr)] = ehdr
    image[0x100:0x100 + len(code)] = code
    image[0x140:0x140 + len(shstr)] = shstr
    image[0x160 + 40:0x160 + 80] = text_shdr
    image[0x160 + 80:0x160 + 120] = str_shdr
    return bytes(image)


def check_stub_bytes_and_disassembly():
    assert STUB_BYTES == struct.pack("<13I", *STUB_WORDS)
    objdump = shutil.which("llvm-objdump")
    if not objdump:
        print("[PASS] Stub bytes match all 13 fixed words (llvm-objdump unavailable)")
        return
    with tempfile.TemporaryDirectory(prefix="route-f-canary-") as temp_dir:
        path = pathlib.Path(temp_dir) / "canary_stub.elf"
        path.write_bytes(minimal_arm_elf(STUB_BYTES))
        result = subprocess.run(
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(path)],
            capture_output=True, text=True,
        )
    if result.returncode:
        raise AssertionError(f"llvm-objdump failed: {result.stderr}")
    text = result.stdout.lower()
    for expected in ("push", "ldr", "str", "add.w", "cbz", "ldrb", "pop", "ldr.w"):
        assert expected in text, f"stub disassembly lacks {expected!r}:\n{result.stdout}"
    print("[PASS] llvm-objdump decodes the 52-byte Thumb stub; all required instruction families appear")


def emulate_stub():
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x64695000, 0x2000)
    uc.mem_write(STUB_VA, STUB_BYTES)
    uc.mem_map(0x636B1000, 0x1000)
    uc.mem_map(0x20000000, 0x20000)
    uc.mem_write(0x20010000, bytes(0x40))
    prm = bytearray(0x40)
    struct.pack_into("<I", prm, 0x04, 0x12345678)
    prm[0x14] = 5
    uc.mem_write(0x20010000, bytes(prm))
    uc.mem_write(SCRATCH_VA, struct.pack("<8I", 0, 0, 0, 0, 0, 0, 0, 0x77777777))

    def invalid_memory(machine, access, address, size, value, _user_data):
        invalid_events.append((access, address, size, value,
                               machine.reg_read(UC_ARM_REG_PC),
                               machine.reg_read(UC_ARM_REG_SP),
                               machine.reg_read(UC_ARM_REG_R1),
                               machine.reg_read(UC_ARM_REG_R2)))
        return False

    invalid_events = []
    uc.hook_add(UC_HOOK_MEM_INVALID, invalid_memory)
    instruction_trace = []
    uc.hook_add(UC_HOOK_CODE, lambda machine, address, size, _data:
                instruction_trace.append((address, machine.reg_read(UC_ARM_REG_R1),
                                          machine.reg_read(UC_ARM_REG_R2),
                                          machine.reg_read(UC_ARM_REG_SP))))

    initial = {
        UC_ARM_REG_R0: 0x64112233,
        UC_ARM_REG_R1: 0x20010000,
        UC_ARM_REG_R2: 0xAAAAAAAA,
        UC_ARM_REG_R3: 0xBBBBBBBB,
        UC_ARM_REG_SP: 0x2001F000,
        UC_ARM_REG_LR: 0x636B1001,
    }
    uc.reg_write(UC_ARM_REG_CPSR, 0xA0000030)
    for register, value in initial.items():
        uc.reg_write(register, value)
    first_cpsr = uc.reg_read(UC_ARM_REG_CPSR)
    first_expected = dict(initial)
    try:
        uc.emu_start(CANARY_ENTRY, STOCK_STOP, count=100)
    except UcError as error:
        raise AssertionError(f"stub emulation failed: {error}; invalid={invalid_events}; "
                             f"trace={instruction_trace}") from error
    for register, value in first_expected.items():
        assert uc.reg_read(register) == value, \
            f"first stub call changed register {register}: {uc.reg_read(register):08x} != {value:08x}"
    assert uc.reg_read(UC_ARM_REG_PC) == STOCK_STOP, \
        f"first stub call did not chain to stock setup: {uc.reg_read(UC_ARM_REG_PC):08x}"
    assert uc.reg_read(UC_ARM_REG_CPSR) == first_cpsr, \
        f"first call changed CPSR/APSR: {uc.reg_read(UC_ARM_REG_CPSR):08x} != {first_cpsr:08x}"
    first_scratch = struct.unpack("<8I", uc.mem_read(SCRATCH_VA, 32))
    assert first_scratch == (
        0x1337CAFE, 1, 0x64112233, 0x20010000, 0x636B1001,
        5, 0x12345678, 0x77777777,
    ), f"first-call scratch mismatch: {first_scratch!r}"

    second = {
        UC_ARM_REG_R0: 0x64001122,
        UC_ARM_REG_R1: 0,
        UC_ARM_REG_R2: 0x1234ABCD,
        UC_ARM_REG_R3: 0xF00DBAAD,
        UC_ARM_REG_SP: 0x2001F000,
        UC_ARM_REG_LR: 0x636B2001,
    }
    for register, value in second.items():
        uc.reg_write(register, value)
    uc.reg_write(UC_ARM_REG_CPSR, first_cpsr)
    second_cpsr = uc.reg_read(UC_ARM_REG_CPSR)
    uc.emu_start(CANARY_ENTRY, STOCK_STOP, count=100)
    for register, value in second.items():
        assert uc.reg_read(register) == value, \
            f"null-PRM call changed register {register}: {uc.reg_read(register):08x} != {value:08x}"
    assert uc.reg_read(UC_ARM_REG_PC) == STOCK_STOP, \
        f"null-PRM call did not chain to stock setup: {uc.reg_read(UC_ARM_REG_PC):08x}"
    assert uc.reg_read(UC_ARM_REG_CPSR) == second_cpsr, \
        f"null-PRM call changed CPSR/APSR: {uc.reg_read(UC_ARM_REG_CPSR):08x} != {second_cpsr:08x}"
    second_scratch = struct.unpack("<8I", uc.mem_read(SCRATCH_VA, 32))
    assert second_scratch == (
        0x1337CAFE, 2, 0x64001122, 0, 0x636B2001,
        5, 0x12345678, 0x77777777,
    ), f"null-PRM scratch mismatch: {second_scratch!r}"
    print("[PASS] Thumb emulation: non-null and null PRM calls preserve r0-r3, SP, LR, CPSR/APSR; scratch is correct")


def run_life(code, entry, on_arg, firmware_window, *, fail_pwrite_pas=(),
             fail_pread_pas=(), corrupt_after_pwrite_pas=()):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(MOD_BASE, 0x10000)
    uc.mem_write(MOD_BASE, code)
    uc.mem_map(STACK_TOP - 0x10000, 0x10000)
    uc.mem_map(RET_SENTINEL, 0x1000)

    events = []
    writes = []
    logs = []
    opens = []
    fd_table = {}
    forbidden_writes = []
    fail_pwrite_pas = set(fail_pwrite_pas)
    fail_pread_pas = set(fail_pread_pas)
    corrupt_after_pwrite_pas = set(corrupt_after_pwrite_pas)
    write_corrupted = set()

    def read_cstr(address):
        data = bytearray()
        while True:
            value = uc.mem_read(address, 1)[0]
            if value == 0:
                return data.decode("ascii")
            data.append(value)
            address += 1

    def read_phys(pa, count):
        if pa < FW_BASE or pa + count > FW_END:
            raise AssertionError(f"pread outside modeled firmware window: {pa:08x}+{count:x}")
        offset = pa - FW_BASE
        return bytes(firmware_window[offset:offset + count])

    def hook_intr(machine, intno, _user_data):
        if intno != 2:
            raise AssertionError(f"unexpected interrupt {intno}")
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
                assert r1 == (O_RDWR | O_SYNC), f"/dev/mem flags were {r1:#x}"
                fd_table[10] = path
                machine.reg_write(UC_ARM_REG_R0, 10)
            elif path == LOG_PATH:
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND)
                assert r2 == 0o644
                fd_table[11] = path
                machine.reg_write(UC_ARM_REG_R0, 11)
            else:
                raise AssertionError(f"unexpected open path: {path}")
        elif nr == NR_PREAD64:
            assert r0 == 10 and fd_table.get(r0) == "/dev/mem"
            assert r3 == 0 and r5 == 0, f"ARM EABI pread64 mismatch r3={r3:#x} r5={r5:#x}"
            count, pa = r2, r4
            events.append(("pread", pa, count))
            if any(pa <= bad < pa + count for bad in fail_pread_pas):
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            payload = bytearray(read_phys(pa, count))
            if any(pa <= bad < pa + count for bad in corrupt_after_pwrite_pas) and \
                    any(pa <= written < pa + count for written in write_corrupted):
                payload[0] ^= 0x01
            machine.mem_write(r1, bytes(payload))
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_PWRITE64:
            assert r0 == 10 and fd_table.get(r0) == "/dev/mem"
            assert r3 == 0 and r5 == 0, f"ARM EABI pwrite64 mismatch r3={r3:#x} r5={r5:#x}"
            count, pa = r2, r4
            payload = bytes(machine.mem_read(r1, count))
            events.append(("pwrite", pa, count))
            writes.append((pa, count, payload))
            if pa in FORBIDDEN_WRITE_ADDRESSES:
                forbidden_writes.append(pa)
            if any(pa <= bad < pa + count for bad in fail_pwrite_pas):
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            if pa < FW_BASE or pa + count > FW_END:
                raise AssertionError(f"pwrite outside modeled firmware window: {pa:08x}+{count:x}")
            offset = pa - FW_BASE
            firmware_window[offset:offset + count] = payload
            write_corrupted.add(pa)
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_WRITE:
            assert r0 == 11 and fd_table.get(r0) == LOG_PATH
            payload = bytes(machine.mem_read(r1, r2)).decode("ascii")
            assert payload.endswith("\n") and payload.count("\n") == 1, \
                f"each write must contain exactly one log line: {payload!r}"
            logs.append(payload[:-1])
            machine.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_CLOSE:
            fd_table.pop(r0, None)
            machine.reg_write(UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall {nr}, r0={r0:#x}, r1={r1:#x}, r2={r2:#x}, r3={r3:#x}, r4={r4:#x}")

    uc.hook_add(UC_HOOK_INTR, hook_intr)
    uc.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    uc.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    uc.reg_write(UC_ARM_REG_R0, on_arg)
    uc.reg_write(UC_ARM_REG_R1, 0)
    uc.emu_start(MOD_BASE + entry, RET_SENTINEL)
    result = uc.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    assert not fd_table, f"file descriptors left open: {fd_table}"
    assert all(path in (LOG_PATH, "/dev/mem") for path, _flags, _mode in opens)
    assert forbidden_writes == [], f"forbidden addresses were written: {forbidden_writes}"
    return {
        "result": result,
        "events": events,
        "writes": writes,
        "logs": logs,
        "opens": opens,
        "firmware": firmware_window,
    }


def assert_line(result, expected):
    assert expected in result["logs"], f"missing line {expected!r}:\n" + "\n".join(result["logs"])


def assert_write_policy(result):
    for pa, count, _payload in result["writes"]:
        assert pa in (STUB_PA, VT_SLOT_PA), f"write used unexpected PA {pa:08x}"
        assert (pa == STUB_PA and count == 52) or (pa == VT_SLOT_PA and count == 4), \
            f"unexpected write size at {pa:08x}: {count}"
        assert pa not in FORBIDDEN_WRITE_ADDRESSES


def main():
    firmware_path = pathlib.Path(os.environ.get("FW", sys.argv[1] if len(sys.argv) > 1
                                                   else DEFAULT_FIRMWARE))
    _firmware, firmware_window = check_firmware(firmware_path)
    code, entry = load_mod(MOD_PATH)
    check_stub_bytes_and_disassembly()
    emulate_stub()

    # ON writes and verifies the code before publishing its pointer.
    armed = run_life(code, entry, 1, bytearray(firmware_window))
    assert armed["result"] == 0, armed["result"]
    assert_write_policy(armed)
    assert [(pa, count) for pa, count, _payload in armed["writes"]] == [(STUB_PA, 52), (VT_SLOT_PA, 4)], \
        f"ON write order/length mismatch: {armed['writes']}; logs={armed['logs']}"
    assert armed["writes"][0][2] == STUB_BYTES
    assert read_word(armed["firmware"], VT_SLOT_PA) == CANARY_ENTRY
    assert armed["firmware"][STUB_PA - FW_BASE:STUB_PA - FW_BASE + 52] == STUB_BYTES
    stub_write_index = armed["events"].index(("pwrite", STUB_PA, 52))
    stub_verify_index = armed["events"].index(("pread", STUB_PA, 52), stub_write_index + 1)
    slot_write_index = armed["events"].index(("pwrite", VT_SLOT_PA, 4))
    assert stub_write_index < stub_verify_index < slot_write_index, \
        f"stub was not verified before VT slot write: {armed['events']}"
    assert_line(armed, "rfc_armed 646a8650->64695d01")
    assert armed["opens"][0] == (LOG_PATH, O_WRONLY | O_CREAT | O_APPEND, 0o644)
    assert armed["opens"][1] == ("/dev/mem", O_RDWR | O_SYNC, 0)
    print("[PASS] ON uses O_RDWR|O_SYNC, verifies stub first, then publishes the canary slot")

    # An armed state with matching code is idempotent and performs no physical writes.
    second_on = run_life(code, entry, 1, bytearray(armed["firmware"]))
    assert second_on["result"] == 0 and not second_on["writes"]
    assert_line(second_on, "rfc_already_armed")
    print("[PASS] Second ON is idempotent and issues zero /dev/mem writes")

    # OFF restores the stock slot and records, but does not clear, all scratch words.
    off_image = bytearray(armed["firmware"])
    scratch_values = (0x1337CAFE, 2, 0x64112233, 0x20010000, 0x636B1001,
                      5, 0x12345678, 0xA5A5A5A5)
    struct.pack_into("<8I", off_image, SCRATCH_PA - FW_BASE, *scratch_values)
    off = run_life(code, entry, 0, off_image)
    assert off["result"] == 0
    assert_write_policy(off)
    assert [(pa, count) for pa, count, _payload in off["writes"]] == [(VT_SLOT_PA, 4)]
    assert read_word(off["firmware"], VT_SLOT_PA) == ORIG_SLOT
    assert struct.unpack_from("<8I", off["firmware"], SCRATCH_PA - FW_BASE) == scratch_values
    assert_line(off, "rfc_restored")
    assert_line(off, "rfc_scratch " + " ".join(
        f"w{i}={value:08x}" for i, value in enumerate(scratch_values)))
    print("[PASS] OFF restores stock slot, logs all eight scratch words, and leaves scratch intact")

    # A stock OFF call is also read-only with respect to physical memory.
    stock_off = run_life(code, entry, 0, bytearray(firmware_window))
    assert stock_off["result"] == 0 and not stock_off["writes"]
    assert_line(stock_off, "rfc_already_stock")
    assert any(line.startswith("rfc_scratch ") for line in stock_off["logs"])
    print("[PASS] OFF on an already-stock slot does not write the slot")

    # Refusal cases must not reach either allowed write range.
    dirty = bytearray(firmware_window)
    dirty[STUB_PA - FW_BASE + 7] = 0x01
    dirty_result = run_life(code, entry, 1, dirty)
    assert dirty_result["result"] < 0 and not dirty_result["writes"]
    assert_line(dirty_result, "rfc_bss_nonzero")

    unexpected = bytearray(firmware_window)
    struct.pack_into("<I", unexpected, VT_SLOT_PA - FW_BASE, 0xDEADBEEF)
    unexpected_result = run_life(code, entry, 1, unexpected)
    assert unexpected_result["result"] < 0 and not unexpected_result["writes"]
    assert_line(unexpected_result, "rfc_slot_unexpected deadbeef")

    bad_liro = bytearray(firmware_window)
    bad_liro[AVCAM_PHYS - FW_BASE] ^= 0x01
    bad_liro_result = run_life(code, entry, 1, bad_liro)
    assert bad_liro_result["result"] == -2 and not bad_liro_result["writes"]
    assert_line(bad_liro_result, "rfc_liro_bad")

    adj_g3c = bytearray(firmware_window)
    adj_g3c[G3C_PHYS - FW_BASE + 1:G3C_PHYS - FW_BASE + 4] = b"\x11\x22\x33"
    assert run_life(code, entry, 1, adj_g3c)["result"] == 0
    bad_g3c = bytearray(firmware_window)
    bad_g3c[G3C_PHYS - FW_BASE] = 1
    bad_g3c_result = run_life(code, entry, 1, bad_g3c)
    assert bad_g3c_result["result"] < 0 and not bad_g3c_result["writes"]
    assert_line(bad_g3c_result, "rfc_g3c_nonzero 00000001")
    assert all(not result["writes"] for result in
               (dirty_result, unexpected_result, bad_liro_result, bad_g3c_result))
    print("[PASS] Dirty BSS, unexpected slot, bad LIRO, and nonzero G+0x3c all refuse without writes")

    # A stub readback failure clears the just-written stub and never publishes the slot.
    readback_failure = run_life(
        code, entry, 1, bytearray(firmware_window),
        corrupt_after_pwrite_pas={STUB_PA},
    )
    assert readback_failure["result"] < 0
    assert [pa for pa, _count, _payload in readback_failure["writes"]] == [STUB_PA, STUB_PA]
    assert readback_failure["writes"][1][2] == bytes(52)
    assert read_word(readback_failure["firmware"], VT_SLOT_PA) == ORIG_SLOT
    assert readback_failure["firmware"][STUB_PA - FW_BASE:STUB_PA - FW_BASE + 52] == bytes(52)
    assert_line(readback_failure, "rfc_stub_readback_err")
    print("[PASS] Stub readback mismatch clears stub before any VT slot write")

    # Read failures at guard/header addresses are safe and all physical writes are constrained.
    g3c_read_failure = run_life(code, entry, 1, bytearray(firmware_window),
                               fail_pread_pas={G3C_PHYS})
    assert g3c_read_failure["result"] < 0 and not g3c_read_failure["writes"]
    assert_line(g3c_read_failure, "rfc_g3c_read_err")
    for result in (armed, second_on, off, stock_off, dirty_result, unexpected_result,
                   bad_liro_result, bad_g3c_result, readback_failure, g3c_read_failure):
        assert_write_policy(result)
    print("[PASS] No writes target G+0x3c or the three forbidden firmware addresses")
    print("All RouteFCanary Unicorn checks passed.")


if __name__ == "__main__":
    main()
