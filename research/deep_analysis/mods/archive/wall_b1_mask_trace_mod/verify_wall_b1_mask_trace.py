#!/usr/bin/env python3
"""Unicorn call-contract and ON/OFF lifecycle checks for WallB1MaskTrace."""

from __future__ import annotations

import argparse
from pathlib import Path
import struct

try:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_ALL
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
        UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
        UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
        UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
        UC_ARM_REG_SP,
    )
except ImportError as exc:  # pragma: no cover - environment guard
    raise SystemExit("Unicorn 2.x is required; use the A7 III virtualenv Python") from exc


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
MOD_PATH = WORKSPACE / "WallB1MaskTrace.mod"
TRAMP_PATH = HERE / "build" / "wall_b1_mask_trace_trampoline.bin"
FW_PATH = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x639301C8
HOOK_STOCK = 0xB92EB130
HOOK_TAIL_CC_VA = 0x639301CC
HOOK_TAIL_1D8_VA = 0x639301D8
HOOK_PAGE = HOOK_VA & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_BASE_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_LEN = 0x2000
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
HEADER_MAGIC = 0x544D4257
TUPLE_SIZE = 0x20
RING_OFF = 0xA0
RING_COUNT = 4
STATE_VA = 0x64653A78
SEL1_VA = 0x641F0830
P0_VA = 0x641EF4F4
P1_VA = 0x641EF500
MASK_LO_VA = 0x640DC0F0
MASK_HI_VA = 0x640DC0F4
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_mask_trace.log"
GPRS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def word_bytes(value: int) -> bytes:
    return struct.pack("<I", value & 0xFFFFFFFF)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def encode_bw_word(site: int, destination: int) -> int:
    delta = destination - (site + 4)
    if delta & 1 or not -(1 << 24) <= delta <= (1 << 24) - 2:
        raise SystemExit(f"B.W out of range: {site:#x}->{destination:#x}")
    bits = delta & 0x01FFFFFF
    s = (bits >> 24) & 1
    i1 = (bits >> 23) & 1
    i2 = (bits >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    first = 0xF000 | (s << 10) | ((bits >> 12) & 0x03FF)
    second = 0x9000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x07FF)
    return first | (second << 16)


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit(f"short module: {path}")
    fields = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = fields
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or flags != 0 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Mask Trace":
        raise SystemExit("SMOD identity mismatch")
    if bss or hooks or on != off or not (on & 1) or code_size != len(code) or \
            fnv1a(code) != checksum:
        raise SystemExit("SMOD execution layout or FNV mismatch")
    return code, on, off


class Simulator:
    def __init__(self, firmware: bytes, module_code: bytes):
        if len(firmware) != FW_SIZE:
            raise SystemExit(f"firmware length mismatch: {len(firmware)}")
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.mapped: set[int] = set()
        self.next_fd = 10
        self.paths: dict[int, str] = {}
        self.dev_mem_fds: set[int] = set()
        self.logs: dict[str, bytearray] = {}
        self.mmap_calls: list[tuple[int, int, int]] = []
        self.nanosleeps: list[tuple[int, int]] = []
        self.rise_total_calls_on_sleep = False
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.stop_pc: int | None = None
        self.hook_writes: list[tuple[int, int, int]] = []
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._mem_write_hook)

        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(CALL_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)

        self.map(HOOK_PAGE, PAGE_SIZE)
        hook_off = HOOK_PAGE - FW_BASE
        self.uc.mem_write(HOOK_PAGE, firmware[hook_off:hook_off + PAGE_SIZE])
        self.map(WINDOW_BASE_PAGE, WINDOW_MAP_LEN)
        window_off = WINDOW_BASE_PAGE - FW_BASE
        self.uc.mem_write(
            WINDOW_BASE_PAGE, firmware[window_off:window_off + WINDOW_MAP_LEN]
        )
        for address in (STATE_VA, SEL1_VA, P0_VA, P1_VA, MASK_LO_VA, MASK_HI_VA):
            self.map(address & ~0xFFF, PAGE_SIZE)
        self.uc.mem_write(MASK_LO_VA, word_bytes(0x11223344))
        self.uc.mem_write(MASK_HI_VA, word_bytes(0x55667788))
        self.uc.mem_write(STATE_VA, word_bytes(0xA1B2C3D4))
        self.uc.mem_write(SEL1_VA, word_bytes(0xE5F60718))
        self.uc.mem_write(P0_VA, word_bytes(0x01910191))
        self.uc.mem_write(P1_VA, word_bytes(0x02820282))

    def map(self, address: int, length: int) -> None:
        start = address & ~(PAGE_SIZE - 1)
        end = align(address + length)
        for page in range(start, end, PAGE_SIZE):
            if page not in self.mapped:
                self.uc.mem_map(page, PAGE_SIZE, UC_PROT_ALL)
                self.mapped.add(page)

    def reg(self, register: int) -> int:
        return self.uc.reg_read(register) & 0xFFFFFFFF

    def cstring(self, address: int) -> str:
        result = bytearray()
        while len(result) < 256:
            byte = self.uc.mem_read(address + len(result), 1)[0]
            if byte == 0:
                return result.decode("ascii", errors="replace")
            result.append(byte)
        return result.decode("ascii", errors="replace")

    def syscall(self, address: int) -> None:
        number = self.reg(UC_ARM_REG_R7)
        r0 = self.reg(UC_ARM_REG_R0)
        r1 = self.reg(UC_ARM_REG_R1)
        r2 = self.reg(UC_ARM_REG_R2)
        result = 0
        if number == 5:  # open
            path = self.cstring(r0)
            fd = self.next_fd
            self.next_fd += 1
            self.paths[fd] = path
            if path == "/dev/mem":
                self.dev_mem_fds.add(fd)
                result = fd
            elif path == LOG_PATH:
                self.logs.setdefault(path, bytearray())
                result = fd
            else:
                self.error = f"unexpected open path {path!r}"
                result = (-2) & 0xFFFFFFFF
        elif number == 4:  # write
            fd = r0
            path = self.paths.get(fd)
            payload = bytes(self.uc.mem_read(r1, r2))
            if path != LOG_PATH:
                self.error = f"write on unexpected fd {fd} path={path!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[path].extend(payload)
                result = r2
        elif number == 6:  # close
            self.paths.pop(r0, None)
            self.dev_mem_fds.discard(r0)
        elif number == 192:  # mmap2
            length = r1
            fd = self.reg(UC_ARM_REG_R4)
            page_offset = self.reg(UC_ARM_REG_R5)
            if fd not in self.dev_mem_fds:
                self.error = f"mmap2 on non-/dev/mem fd {fd}"
                result = (-9) & 0xFFFFFFFF
            else:
                pa = page_offset << 12
                va = pa + 0x60000000
                self.map(va, length)
                self.mmap_calls.append((pa, length, fd))
                result = va
        elif number == 91:  # munmap
            result = 0
        elif number == 162:  # nanosleep
            sec, nsec = struct.unpack("<II", self.uc.mem_read(r0, 8))
            self.nanosleeps.append((sec, nsec))
            if self.rise_total_calls_on_sleep:
                total = struct.unpack("<I", self.uc.mem_read(WINDOW_VA + 4, 4))[0]
                self.uc.mem_write(WINDOW_VA + 4, word_bytes(total + 1))
        else:
            self.error = f"unexpected syscall {number} at {address:#x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _mem_write_hook(self, _uc, _access, address, size, value, _user_data) -> None:
        if address == HOOK_VA:
            self.hook_writes.append((address, size, value & 0xFFFFFFFF))

    def _code_hook(self, uc: Uc, address: int, size: int, _user_data) -> None:
        canonical = address & ~1
        if canonical == RETURN_SENTINEL:
            self.return_seen = True
            uc.emu_stop()
            return
        if self.stop_pc is not None and canonical == self.stop_pc:
            uc.emu_stop()
            return
        if size == 2:
            halfword = struct.unpack("<H", uc.mem_read(address, 2))[0]
            if (halfword & 0xFF00) == 0xDF00:
                self.resume_cpsr = self.reg(UC_ARM_REG_CPSR)
                self.syscall(address)
                self.resume_pc = address + 2
                uc.emu_stop()

    def run_until_stop(self, entry: int, *, max_instructions: int = 2_000_000) -> None:
        start = entry | 1
        try:
            for _ in range(128):
                self.resume_pc = None
                self.resume_cpsr = None
                self.uc.emu_start(start, RETURN_SENTINEL, count=max_instructions)
                pc = self.reg(UC_ARM_REG_PC) & ~1
                if pc == RETURN_SENTINEL:
                    self.return_seen = True
                if self.stop_pc is not None and pc == self.stop_pc:
                    break
                if self.return_seen:
                    break
                if self.resume_pc is None or self.resume_cpsr is None:
                    raise RuntimeError("stopped without a modeled syscall or target")
                self.uc.reg_write(UC_ARM_REG_CPSR, self.resume_cpsr)
                self.uc.reg_write(UC_ARM_REG_PC, self.resume_pc)
                start = self.resume_pc | 1
            else:
                raise RuntimeError("too many syscall restarts")
        except Exception as exc:
            raise SystemExit(
                f"Unicorn stopped at PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}"
            ) from exc
        if self.error:
            raise SystemExit(self.error)

    def lifecycle(self, entry_offset: int, on: bool) -> None:
        self.uc.reg_write(UC_ARM_REG_SP, MODULE_STACK + 0x8000)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
        self.uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
        self.return_seen = False
        self.stop_pc = None
        self.run_until_stop(MODULE_BASE + (entry_offset & ~1))
        if not self.return_seen:
            raise SystemExit("module lifecycle did not return to sentinel")

    def trampoline_call(self, trampoline: bytes, selector: int,
                        entry_r0: int, entry_r6: int, ordinal: int,
                        incoming_r10: int | None = None) -> tuple[int, int]:
        self.uc.mem_write(TRAMP_VA, trampoline)
        sp_entry = CALL_STACK + 0x7000
        stack = bytearray((ordinal * 17 + i * 13) & 0xFF for i in range(0x458))
        saved_lr = (0x6393018D + ordinal * 4) & 0xFFFFFFFF
        struct.pack_into("<I", stack, 0x454, saved_lr)
        self.uc.mem_write(sp_entry, bytes(stack))
        original_stack = bytes(self.uc.mem_read(sp_entry, len(stack)))
        inputs = {
            UC_ARM_REG_R0: entry_r0,
            UC_ARM_REG_R1: 0x11000000 | ordinal,
            UC_ARM_REG_R2: 0x22000000 | ordinal,
            UC_ARM_REG_R3: 0x33000000 | ordinal,
            UC_ARM_REG_R4: selector,
            UC_ARM_REG_R5: 0x55000000 | ordinal,
            UC_ARM_REG_R6: entry_r6,
            UC_ARM_REG_R7: 0x77000000 | ordinal,
            UC_ARM_REG_R8: 0x88000000 | ordinal,
            UC_ARM_REG_R9: 0x99000000 | ordinal,
            UC_ARM_REG_R10: (0xAA000000 | ordinal) if incoming_r10 is None else incoming_r10,
            UC_ARM_REG_R11: 0xBB000000 | ordinal,
            UC_ARM_REG_R12: 0xCC000000 | ordinal,
            UC_ARM_REG_LR: (0x12340001 + ordinal * 2) & 0xFFFFFFFF,
        }
        for register, value in inputs.items():
            self.uc.reg_write(register, value)
        self.uc.reg_write(UC_ARM_REG_SP, sp_entry)
        self.stop_pc = None
        self.return_seen = False
        self.stop_pc = (HOOK_TAIL_1D8_VA if entry_r0 == 0 or entry_r6 != 0
                        else HOOK_TAIL_CC_VA)
        try:
            self.uc.emu_start(TRAMP_VA | 1, RETURN_SENTINEL, count=20_000)
        except Exception as exc:
            raise SystemExit(
                f"trampoline Unicorn fault selector={selector:#x}: "
                f"PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}"
            ) from exc
        exit_pc = self.reg(UC_ARM_REG_PC) & ~1
        if exit_pc != self.stop_pc:
            raise SystemExit(
                f"branch exit mismatch selector={selector:#x} r0={entry_r0} r6={entry_r6}: "
                f"PC={exit_pc:#010x}, expected={self.stop_pc:#010x}"
            )
        for register, value in inputs.items():
            actual = self.reg(register)
            if actual != value:
                raise SystemExit(
                    f"register {register} changed for selector={selector:#x}: "
                    f"{value:#x}->{actual:#x}"
                )
        if self.reg(UC_ARM_REG_SP) != sp_entry:
            raise SystemExit(f"SP changed: {self.reg(UC_ARM_REG_SP):#x}!={sp_entry:#x}")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != original_stack:
            raise SystemExit("active caller stack bytes changed")
        return exit_pc, saved_lr


def read_words(sim: Simulator, address: int, count: int) -> tuple[int, ...]:
    return struct.unpack(f"<{count}I", sim.uc.mem_read(address, count * 4))


def tuple_words(sim: Simulator, slot: int) -> tuple[int, ...]:
    return read_words(sim, WINDOW_VA + 0x20 + slot * TUPLE_SIZE, 8)


def check_tuple(record: tuple[int, ...], expected: tuple[int, ...], label: str) -> None:
    if record != expected:
        raise SystemExit(f"{label} tuple mismatch: {record!r} != {expected!r}")


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def selftest(firmware_path: Path, module_path: Path, trampoline_path: Path) -> int:
    firmware = firmware_path.read_bytes()
    if len(firmware) != FW_SIZE:
        raise SystemExit(f"firmware size mismatch: {len(firmware)}")
    import hashlib
    digest = hashlib.sha256(firmware).hexdigest()
    if digest != FW_SHA256:
        raise SystemExit(f"firmware hash mismatch: {digest}")
    if firmware[HOOK_VA - FW_BASE:HOOK_VA - FW_BASE + 4] != bytes.fromhex("30 b1 2e b9"):
        raise SystemExit("firmware hook fixture mismatch")
    if firmware[WINDOW_VA - FW_BASE:WINDOW_VA - FW_BASE + WINDOW_SIZE] != bytes(WINDOW_SIZE):
        raise SystemExit("firmware scratch window fixture is not zero")

    code, on_entry, off_entry = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if not 0 < len(trampoline) <= 0x140 or len(trampoline) & 3 or \
            WINDOW_SIZE - TRAMP_OFF - len(trampoline) < 0x20:
        raise SystemExit(f"trampoline size/slack invalid: {len(trampoline)}")

    # ON path and the eight selector / (r0,r6) combinations.
    sim = Simulator(firmware, code)
    cpu_model = getattr(sim.uc, "ctl_set_cpu_model", None)
    if cpu_model is not None:
        try:
            from unicorn import UC_CPU_ARM_CORTEX_A5
            cpu_model(UC_CPU_ARM_CORTEX_A5)
        except Exception:
            pass
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("fixture hook is not stock")
    sim.hook_writes.clear()
    sim.lifecycle(on_entry, True)
    hook_word = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if hook_word != encode_bw_word(HOOK_VA, TRAMP_VA):
        raise SystemExit(f"ON branch mismatch: {hook_word:#010x}")
    if sim.hook_writes != [(HOOK_VA, 4, hook_word)]:
        raise SystemExit(f"ON hook store contract mismatch: {sim.hook_writes!r}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback mismatch")
    if read_words(sim, WINDOW_VA, 1)[0] != HEADER_MAGIC:
        raise SystemExit("ON did not initialize WBMT header")
    if any(sim.uc.mem_read(TRAMP_VA + len(trampoline),
                          WINDOW_SIZE - TRAMP_OFF - len(trampoline))):
        raise SystemExit("ON wrote nonzero trailing slack")
    if len(sim.mmap_calls) != 2:
        raise SystemExit(f"ON /dev/mem maps mismatch: {sim.mmap_calls!r}")
    print(f"Unicorn ON lifecycle PASS: one 32-bit hook store, trampoline={len(trampoline)} B")

    call_idx = 0
    expected_counts = [0, 0, 0, 0]  # 14 skip/enter, 15 skip/enter
    enter_records: list[tuple[int, ...]] = []
    ring_records: list[tuple[int, ...]] = []
    ordinal = 0

    def forced_skip(selector: int, incoming_r10: int, expected_latch: int) -> None:
        nonlocal call_idx, ordinal
        label = f"skip selector={selector:#x} incoming_r10={incoming_r10}"
        before_header = read_words(sim, WINDOW_VA, 8)
        before_slots = bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100))
        before_enter_slots = before_slots[:0x80]
        if before_header[6] != expected_latch:
            raise SystemExit(
                f"{label}: latch before call is {before_header[6]}, expected {expected_latch}"
            )
        if expected_latch == 0:
            if enter_records or before_enter_slots != bytes(0x80):
                raise SystemExit(f"{label}: enter slots were not all-zero before the first enter")
        else:
            expected_latched = b"".join(
                struct.pack("<8I", *record) for record in enter_records[:4]
            )
            if before_enter_slots != expected_latched:
                raise SystemExit(f"{label}: first-four enter tuples changed before skip")

        state = 0xA1B20000 | ordinal
        sel1 = 0xC3D40000 | ordinal
        p0 = 0x01000000 | (0x1200 + ordinal)
        p1 = 0x02000000 | (0x3400 + ordinal)
        sim.uc.mem_write(STATE_VA, word_bytes(state))
        sim.uc.mem_write(SEL1_VA, word_bytes(sel1))
        sim.uc.mem_write(P0_VA, word_bytes(p0))
        sim.uc.mem_write(P1_VA, word_bytes(p1))

        exit_pc, saved_lr = sim.trampoline_call(
            trampoline, selector, 1, 0, ordinal, incoming_r10=incoming_r10
        )
        if exit_pc != HOOK_TAIL_CC_VA:
            raise SystemExit(
                f"{label}: skip exited at {exit_pc:#010x}, expected {HOOK_TAIL_CC_VA:#010x}"
            )
        if sim.reg(UC_ARM_REG_R10) != incoming_r10:
            raise SystemExit(f"{label}: incoming r10 was not preserved on exit")

        after_header = read_words(sim, WINDOW_VA, 8)
        expected_counts[0 if selector == 0x14 else 2] += 1
        if after_header[1] != call_idx + 1:
            raise SystemExit(f"{label}: total_calls mismatch: {after_header[1]} != {call_idx + 1}")
        if after_header[2:6] != tuple(expected_counts):
            raise SystemExit(f"{label}: selector counters mismatch: {after_header[2:6]!r}")
        if after_header[6] != expected_latch:
            raise SystemExit(f"{label}: skip changed enter_latched to {after_header[6]}")

        expected_tuple = (
            call_idx, (selector << 16) | 0x100, 0x11223344, 0x55667788,
            saved_lr, state, sel1, ((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF),
        )
        ring_records.append(expected_tuple)
        if after_header[7] != len(ring_records):
            raise SystemExit(f"{label}: ring sequence mismatch: {after_header[7]}")
        check_tuple(
            tuple_words(sim, 4 + ((len(ring_records) - 1) & 3)),
            expected_tuple, f"{label} rolling tuple",
        )

        after_slots = bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100))
        if after_slots[:0x80] != before_enter_slots:
            raise SystemExit(f"{label}: skip modified enter_14_15 slots")
        if expected_latch == 0 and after_slots[:0x80] != bytes(0x80):
            raise SystemExit(f"{label}: enter slots were not all-zero after pre-latch skip")
        call_idx += 1
        ordinal += 1

    # Exercise every low incoming r10 value on both selector skip paths before
    # any enter call; all four write-once slots must remain zero.
    for selector in (0x14, 0x15):
        for incoming_r10 in range(4):
            forced_skip(selector, incoming_r10, expected_latch=0)

    selectors = (0x14, 0x15, 0x13, 0x16, 0x17, 0x18, 0x19)
    for selector in selectors:
        for entry_r0, entry_r6 in ((0, 0), (0, 1), (1, 0), (1, 1)):
            before_header = read_words(sim, WINDOW_VA, 8)
            before_slots = bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100))
            state = 0xA1B20000 | ordinal
            sel1 = (0xC3D40000 | ordinal)
            p0 = 0x01000000 | (0x1200 + ordinal)
            p1 = 0x02000000 | (0x3400 + ordinal)
            sim.uc.mem_write(STATE_VA, word_bytes(state))
            sim.uc.mem_write(SEL1_VA, word_bytes(sel1))
            sim.uc.mem_write(P0_VA, word_bytes(p0))
            sim.uc.mem_write(P1_VA, word_bytes(p1))

            exit_pc, saved_lr = sim.trampoline_call(
                trampoline, selector, entry_r0, entry_r6, ordinal
            )
            expected_pc = (HOOK_TAIL_1D8_VA if entry_r0 == 0 or entry_r6 != 0
                           else HOOK_TAIL_CC_VA)
            if exit_pc != expected_pc:
                raise SystemExit("branch target condition mismatch")

            after_header = read_words(sim, WINDOW_VA, 8)
            if after_header[1] != call_idx + 1:
                raise SystemExit(f"total_calls mismatch: {after_header[1]} != {call_idx + 1}")
            is_traced_selector = selector in (0x14, 0x15)
            enters = entry_r0 == 0 or entry_r6 != 0
            if not is_traced_selector:
                if after_header[2:8] != before_header[2:8]:
                    raise SystemExit(f"fast selector {selector:#x} changed selector header")
                after_slots = bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100))
                if after_slots != before_slots:
                    raise SystemExit(f"fast selector {selector:#x} touched tuple slots")
                expected_slot_bytes = after_slots
            else:
                counter = (0 if selector == 0x14 and not enters else
                           1 if selector == 0x14 else
                           2 if not enters else 3)
                expected_counts[counter] += 1
                if after_header[2:6] != tuple(expected_counts):
                    raise SystemExit(
                        f"selector counters mismatch: {after_header[2:6]!r} != "
                        f"{tuple(expected_counts)!r}"
                    )
                meta = ((selector & 0xFF) << 16) | ((entry_r0 & 0xFF) << 8) | (entry_r6 & 0xFF)
                expected_tuple = (
                    call_idx, meta, 0x11223344, 0x55667788, saved_lr,
                    state, sel1, ((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF),
                )
                ring_records.append(expected_tuple)
                ring_seq = len(ring_records)
                if after_header[7] != ring_seq:
                    raise SystemExit(f"ring sequence mismatch: {after_header[7]} != {ring_seq}")
                check_tuple(tuple_words(sim, 4 + ((ring_seq - 1) & 3)),
                            expected_tuple, "rolling")
                if enters:
                    if not enter_records and before_slots[:0x80] != bytes(0x80):
                        raise SystemExit("first enter did not begin with four zero enter slots")
                    enter_records.append(expected_tuple)
                    if len(enter_records) <= 4:
                        if after_header[6] != len(enter_records):
                            raise SystemExit("enter latch count failed to advance")
                        check_tuple(tuple_words(sim, len(enter_records) - 1),
                                    expected_tuple, "first-enter")
                    elif after_header[6] != 4:
                        raise SystemExit("enter latch did not saturate at four")
                elif after_header[6] != min(len(enter_records), 4):
                    raise SystemExit("skip incorrectly changed enter latch")
            call_idx += 1
            ordinal += 1

    # Revisit each low incoming r10 value after the first four enter tuples have
    # been written; skips must preserve those tuples as well as r10 itself.
    if len(enter_records) < 4:
        raise SystemExit("post-latch r10 test needs all four enter tuples")
    for selector in (0x14, 0x15):
        for incoming_r10 in range(4):
            forced_skip(selector, incoming_r10, expected_latch=4)

    header = read_words(sim, WINDOW_VA, 8)
    if header != (HEADER_MAGIC, call_idx, *expected_counts, 4, len(ring_records)):
        raise SystemExit(f"final header mismatch: {header!r}")
    if len(enter_records) < 4:
        raise SystemExit("latch test did not exercise four enter writes")
    for slot, expected in enumerate(enter_records[:4]):
        check_tuple(tuple_words(sim, slot), expected, f"latched slot {slot}")
    for seq, expected in enumerate(ring_records[-4:], start=len(ring_records) - 4):
        check_tuple(tuple_words(sim, 4 + (seq & 3)), expected, f"ring slot {seq & 3}")
    print(
        f"Unicorn selector/latch/ring PASS: calls={call_idx}, counters={tuple(expected_counts)}, "
        f"enter_latched=4, ring_seq={len(ring_records)}"
    )
    print(
        "Unicorn preservation/branch PASS: all r0-r12/lr, SP, active stack, saved LR, "
        "mask words, and exact 0x639301cc/0x639301d8 exits"
    )
    print("Unicorn strict fast path PASS: 0x13 and 0x16-0x19 left counters/latch/ring/tuples unchanged")

    # Clean OFF: stable count reaches three equal observations after 100 ms.
    sim.hook_writes.clear()
    sim.lifecycle(off_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("clean OFF did not restore stock hook")
    if sim.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"clean OFF hook store contract mismatch: {sim.hook_writes!r}")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"clean OFF polls mismatch: {sim.nanosleeps!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not zero the complete 0x280-byte window")
    clean_log = log_text(sim)
    for token in (
        "off_hook_after=0xb92eb130", "drain_polls=0x00000002",
        f"drain_first=0x{call_idx:08x}", f"drain_final=0x{call_idx:08x}",
        "trampoline_readback=PASS", "unused_slack=PASS", "header index=",
        "enter_14_15 index=", "rolling_ring index=", "header_magic=PASS",
        "drain_ok=PASS", "status=PASS stock_restored",
    ):
        if token not in clean_log:
            raise SystemExit(f"clean OFF log missing {token!r}\n{clean_log}")
    print("Unicorn clean OFF PASS: 100 ms silence, diagnostics, stock restore, guarded zero")

    # Rising-count OFF: 30 sleeps span 1500 ms; the fail-safe must preserve RAM.
    rising = Simulator(firmware, code)
    cpu_model = getattr(rising.uc, "ctl_set_cpu_model", None)
    if cpu_model is not None:
        try:
            from unicorn import UC_CPU_ARM_CORTEX_A5
            cpu_model(UC_CPU_ARM_CORTEX_A5)
        except Exception:
            pass
    rising.lifecycle(on_entry, True)
    rising.hook_writes.clear()
    rising.rise_total_calls_on_sleep = True
    rising.lifecycle(off_entry, False)
    if struct.unpack("<I", rising.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("timeout OFF did not restore stock hook")
    if rising.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"timeout OFF hook store contract mismatch: {rising.hook_writes!r}")
    if len(rising.nanosleeps) != 30 or any(x != (0, 50_000_000) for x in rising.nanosleeps):
        raise SystemExit(f"timeout OFF did not stop at 30 x 50 ms: {rising.nanosleeps!r}")
    if struct.unpack("<I", rising.uc.mem_read(WINDOW_VA + 4, 4))[0] != 30:
        raise SystemExit("simulated total_calls did not rise through the 1500 ms ceiling")
    if bytes(rising.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("timeout OFF wiped or altered the live trampoline")
    if struct.unpack("<I", rising.uc.mem_read(WINDOW_VA, 4))[0] != HEADER_MAGIC:
        raise SystemExit("timeout OFF did not leave the diagnostic header in RAM")
    timeout_log = log_text(rising)
    for token in (
        "off_hook_after=0xb92eb130", "drain_polls=0x0000001e",
        "drain_first=0x00000000", "drain_final=0x0000001e",
        "drain_ok=FAIL", "zero_window=SKIPPED_DRAIN_FAIL",
        "status=FAIL stock_restored diagnostics_failed",
    ):
        if token not in timeout_log:
            raise SystemExit(f"timeout OFF log missing {token!r}\n{timeout_log}")
    print("Unicorn timeout OFF PASS: 30 polls / 1500 ms, stock restored, trampoline retained")
    print("WallB1MaskTrace Unicorn selftest PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--firmware", type=Path, default=FW_PATH)
    parser.add_argument("--module", type=Path, default=MOD_PATH)
    parser.add_argument("--trampoline", type=Path, default=TRAMP_PATH)
    args = parser.parse_args()
    if not args.selftest:
        parser.error("--selftest is required")
    return selftest(args.firmware, args.module, args.trampoline)


if __name__ == "__main__":
    raise SystemExit(main())
