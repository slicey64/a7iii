#!/usr/bin/env python3
"""Unicorn verification for Wall B1 Wrapper Trace and its lifecycle."""

from __future__ import annotations

import argparse
import hashlib
import os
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
MODULE_PATH = WORKSPACE / "WallB1WrapperTrace.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_wrapper_trace_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW",
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin",
))

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x638E62C0
HOOK_STOCK = 0x43F8E92D
HOOK_TAIL_VA = 0x638E62C4
HOOK_PAGE = HOOK_VA & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_LEN = 0x2000
HEADER_MAGIC = 0x54574257
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_TARGET = 0x140
TRAMP_CAPACITY = 0x150
TRAILING_SLACK = 0x10
ROW_BASE = 0x64347569
STATE_VA = 0x64653A78
P0_VA = 0x641EF4F4
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_wrapper_trace.log"

REGISTERS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
PUSHED_REGISTERS = (
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_LR,
)


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def words(data: bytes, count: int) -> tuple[int, ...]:
    return struct.unpack(f"<{count}I", data[:count * 4])


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit(f"SMOD is too short: {path}")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or flags != 0 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Wrapper Trace":
        raise SystemExit("SMOD identity gate failed")
    if code_size != len(code) or fnv1a(code) != checksum or bss or hooks or \
            on != off or not (on & 1) or (on & ~1) >= code_size:
        raise SystemExit("SMOD code, checksum, BSS, lifecycle, or hook gate failed")
    print(f"SMOD fixture PASS: {len(raw)} B, code={code_size} B, FNV={checksum:#010x}")
    return code, on, off


class Simulator:
    def __init__(self, firmware: bytes, module_code: bytes):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.mapped: set[int] = set()
        self.next_fd = 10
        self.paths: dict[int, str] = {}
        self.dev_mem_fds: set[int] = set()
        self.logs: dict[str, bytearray] = {}
        self.mmap_calls: list[tuple[int, int, int]] = []
        self.nanosleeps: list[tuple[int, int]] = []
        self.rise_total_calls_on_sleep = False
        self.hook_writes: list[tuple[int, int, int]] = []
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.stop_pc: int | None = None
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
        self.map(WINDOW_PAGE, WINDOW_MAP_LEN)
        window_off = WINDOW_PAGE - FW_BASE
        self.uc.mem_write(WINDOW_PAGE, firmware[window_off:window_off + WINDOW_MAP_LEN])
        for address in (ROW_BASE, STATE_VA, P0_VA):
            self.map(address & ~0xFFF, PAGE_SIZE)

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
        out = bytearray()
        while len(out) < 256:
            byte = self.uc.mem_read(address + len(out), 1)[0]
            if byte == 0:
                return out.decode("ascii", errors="replace")
            out.append(byte)
        return out.decode("ascii", errors="replace")

    def syscall(self, address: int) -> None:
        number = self.reg(UC_ARM_REG_R7)
        r0, r1, r2 = (self.reg(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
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
            payload = bytes(self.uc.mem_read(r1, r2))
            if self.paths.get(fd) != LOG_PATH:
                self.error = f"write on unexpected fd {fd} path={self.paths.get(fd)!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[LOG_PATH].extend(payload)
                result = r2
        elif number == 6:  # close
            self.paths.pop(r0, None)
            self.dev_mem_fds.discard(r0)
        elif number == 192:  # mmap2
            fd = self.reg(UC_ARM_REG_R4)
            page_offset = self.reg(UC_ARM_REG_R5)
            if fd not in self.dev_mem_fds:
                self.error = f"mmap2 on non-/dev/mem fd {fd}"
                result = (-9) & 0xFFFFFFFF
            else:
                length = r1
                physical = page_offset << 12
                virtual = physical + 0x60000000
                self.map(virtual, length)
                self.mmap_calls.append((physical, length, fd))
                result = virtual
        elif number == 91:  # munmap
            result = 0
        elif number == 162:  # nanosleep
            sec, nsec = struct.unpack("<II", self.uc.mem_read(r0, 8))
            self.nanosleeps.append((sec, nsec))
            if self.rise_total_calls_on_sleep:
                total = struct.unpack("<I", self.uc.mem_read(WINDOW_VA + 4, 4))[0]
                self.uc.mem_write(WINDOW_VA + 4, struct.pack("<I", total + 1))
        else:
            self.error = f"unexpected syscall {number} at {address:#010x}"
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

    def run_until_stop(self, entry: int, max_instructions: int = 2_000_000) -> None:
        start = entry | 1
        try:
            for _ in range(8192):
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
            raise SystemExit(f"Unicorn stopped at PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}") from exc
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
            raise SystemExit("module lifecycle did not return to its sentinel")

    def trampoline_call(self, inputs: dict[int, int], ordinal: int,
                        stack_words: dict[int, int]) -> tuple[int, int, bytes]:
        sp_entry = CALL_STACK + 0x7000
        stack = bytearray((ordinal * 17 + i * 13) & 0xFF for i in range(0x100))
        for offset, value in stack_words.items():
            struct.pack_into("<I", stack, offset, value & 0xFFFFFFFF)
        self.uc.mem_write(sp_entry, bytes(stack))
        saved_stack = bytes(self.uc.mem_read(sp_entry, len(stack)))
        registers = dict(inputs)
        for register, value in registers.items():
            self.uc.reg_write(register, value & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_SP, sp_entry)
        self.stop_pc = HOOK_TAIL_VA
        try:
            self.uc.emu_start(TRAMP_VA | 1, RETURN_SENTINEL, count=20_000)
        except Exception as exc:
            raise SystemExit(
                f"trampoline Unicorn fault call={ordinal}: "
                f"PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}"
            ) from exc
        exit_pc = self.reg(UC_ARM_REG_PC) & ~1
        if exit_pc != HOOK_TAIL_VA:
            raise SystemExit(
                f"trampoline return mismatch call={ordinal}: {exit_pc:#010x} != {HOOK_TAIL_VA:#010x}"
            )
        for register, value in registers.items():
            if self.reg(register) != (value & 0xFFFFFFFF):
                raise SystemExit(
                    f"register {register} changed call={ordinal}: "
                    f"{value:#010x}->{self.reg(register):#010x}"
                )
        expected_sp = sp_entry - 0x20
        if self.reg(UC_ARM_REG_SP) != expected_sp:
            raise SystemExit(
                f"SP exit {self.reg(UC_ARM_REG_SP):#010x} != sp_entry-0x20 {expected_sp:#010x}"
            )
        pushed = words(bytes(self.uc.mem_read(expected_sp, 0x20)), 8)
        expected_push = tuple(registers[register] & 0xFFFFFFFF for register in PUSHED_REGISTERS)
        if pushed != expected_push:
            raise SystemExit(f"replayed stock push mismatch: {pushed!r} != {expected_push!r}")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != saved_stack:
            raise SystemExit("caller stack bytes changed")
        return sp_entry, exit_pc, saved_stack


def read_header(sim: Simulator) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA, 0x20)), 8)


def read_tuple(sim: Simulator, address: int) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(address, 0x20)), 8)


def reset_capture(sim: Simulator, total: int = 0, active: int = 0,
                  burst: int = 0) -> None:
    sim.uc.mem_write(WINDOW_VA, bytes(TRAMP_OFF))
    sim.uc.mem_write(
        WINDOW_VA,
        struct.pack("<8I", HEADER_MAGIC, total, 0, 0, 0, 0, active, burst),
    )


def seed_globals(sim: Simulator, *, row0: int = 0x11, row2: int = 0x22,
                 state: int = 0xA1B20101, p0: int = 0xCAFE0003,
                 p1: int = 0xBEEF00A5) -> None:
    sim.uc.mem_write(ROW_BASE, bytes((row0 & 0xFF,)))
    sim.uc.mem_write(ROW_BASE + 0x34, bytes((row2 & 0xFF,)))
    sim.uc.mem_write(STATE_VA, struct.pack("<I", state & 0xFFFFFFFF))
    sim.uc.mem_write(P0_VA, struct.pack("<I", p0 & 0xFFFFFFFF))
    sim.uc.mem_write(P0_VA + 12, struct.pack("<I", p1 & 0xFFFFFFFF))


def registers_for(r0: int, r1: int, r2: int, lr: int, ordinal: int) -> dict[int, int]:
    return {
        UC_ARM_REG_R0: r0,
        UC_ARM_REG_R1: r1,
        UC_ARM_REG_R2: r2,
        UC_ARM_REG_R3: 0x33000000 | ordinal,
        UC_ARM_REG_R4: 0x44000000 | ordinal,
        UC_ARM_REG_R5: 0x55000000 | ordinal,
        UC_ARM_REG_R6: 0x66000000 | ordinal,
        UC_ARM_REG_R7: 0x77000000 | ordinal,
        UC_ARM_REG_R8: 0x88000000 | ordinal,
        UC_ARM_REG_R9: 0x99000000 | ordinal,
        UC_ARM_REG_R10: 0xAA000000 | ordinal,
        UC_ARM_REG_R11: 0xBB000000 | ordinal,
        UC_ARM_REG_R12: 0xCC000000 | ordinal,
        UC_ARM_REG_LR: lr,
    }


def packed_inputs(r0: int, r1: int, r2: int) -> int:
    return ((r0 & 0x1FFF) << 16) | ((r1 & 0xFF) << 8) | (r2 & 0xFF)


def expected_record(r0: int, r1: int, r2: int, lr: int,
                    stack_words: dict[int, int], state: int,
                    p0: int, p1: int, call_idx: int,
                    row0: int, row2: int) -> tuple[int, ...]:
    lr_even = lr & ~1
    sp14 = 0
    sp24 = 0
    if 0x63D44026 <= lr_even <= 0x63D440EA:
        sp14 = stack_words.get(0x14, 0)
        if (sp14 & ~1) == 0x63D44112:
            sp24 = stack_words.get(0x24, 0)
    elif lr_even == 0x638E6352:
        sp14 = stack_words.get(0x1C, 0)
    return (
        call_idx,
        packed_inputs(r0, r1, r2),
        lr,
        sp14,
        sp24,
        ((row0 & 0xFF) << 8) | (row2 & 0xFF),
        state & 0xFFFFFFFF,
        ((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF),
    )


def run_capture(sim: Simulator, r0: int, r1: int, r2: int, lr: int,
                ordinal: int, *, stack_words: dict[int, int] | None = None,
                row0: int = 0x11, row2: int = 0x22,
                state: int = 0xA1B20101, p0: int = 0xCAFE0003,
                p1: int = 0xBEEF00A5) -> tuple[int, ...]:
    stack_words = stack_words or {}
    seed_globals(sim, row0=row0, row2=row2, state=state, p0=p0, p1=p1)
    sim.trampoline_call(registers_for(r0, r1, r2, lr, ordinal), ordinal, stack_words)
    return expected_record(r0, r1, r2, lr, stack_words, state, p0, p1,
                           read_header(sim)[1] - 1, row0, row2)


def check_record(sim: Simulator, slot_address: int, expected: tuple[int, ...], label: str) -> None:
    got = read_tuple(sim, slot_address)
    if got != expected:
        raise SystemExit(f"{label} tuple mismatch: {got!r} != {expected!r}")


def check_window_hook(sim: Simulator, trampoline: bytes) -> None:
    branch = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    decoded = list(md.disasm(struct.pack("<I", branch), HOOK_VA))
    if len(decoded) != 1 or decoded[0].mnemonic.lower() != "b.w" or \
            (decoded[0].operands[0].imm & ~1) != TRAMP_VA:
        raise SystemExit(f"ON hook branch did not reach trampoline: {decoded}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback differs from the pinned image")
    slack = WINDOW_SIZE - TRAMP_OFF - len(trampoline)
    if slack < TRAILING_SLACK or any(sim.uc.mem_read(TRAMP_VA + len(trampoline), slack)):
        raise SystemExit(f"ON slack gate failed: bytes={slack}")


def check_active_count_matrix(sim: Simulator, trampoline: bytes) -> int:
    # The first call is active index zero. These three cases directly guard
    # the old TST r8,r10 regression at equal nonzero latch indices.
    for index in (1, 2, 3):
        reset_capture(sim, active=index, burst=index)
        expected = run_capture(sim, 0, 9, 0xA5, 0x12345679, 100 + index)
        header = read_header(sim)
        if header[6:8] != (index + 1, index + 1):
            raise SystemExit(f"equal latch indices {index} did not both advance: {header[6:8]!r}")
        if header[2:5] != (1, 0, 0) or header[5] != 0:
            raise SystemExit(f"equal latch counters/header mismatch: {header!r}")
        check_record(sim, WINDOW_VA + 0x20 + index * 0x20, expected,
                     f"equal active slot {index}")
        check_record(sim, WINDOW_VA + 0xA0 + index * 0x20, expected,
                     f"equal burst slot {index}")
    print("Unicorn equal-index regression PASS: (1,1), (2,2), (3,3) advance both latches and write both tuples")

    rows = (0, 1, 2, 0x1001, 0x1005)
    selectors = (7, 9, 0x18, 0x1D)
    args2 = (0, 0xA5)
    calls = 0
    for r0 in rows:
        for r1 in selectors:
            for r2 in args2:
                ordinal = 200 + calls
                reset_capture(sim)
                expected = run_capture(sim, r0, r1, r2, 0x12345679, ordinal)
                active = r1 == 9 and (
                    (r0 in (0, 1) and 0x11 != 0) or (r0 == 2 and 0x22 != 0)
                )
                t01 = int(r1 == 9 and r0 in (0, 1))
                t2 = int(r1 == 9 and r0 == 2)
                count_1d = int(r1 == 0x1D)
                header = read_header(sim)
                if header != (
                    HEADER_MAGIC, 1, t01, t2, count_1d, 0,
                    int(active), 1,
                ):
                    raise SystemExit(
                        f"packed matrix header r0={r0:#x} r1={r1:#x} r2={r2:#x}: {header!r}"
                    )
                if active:
                    check_record(sim, WINDOW_VA + 0x20, expected,
                                 f"packed active r0={r0:#x} r1={r1:#x} r2={r2:#x}")
                elif any(sim.uc.mem_read(WINDOW_VA + 0x20, 0x80)):
                    raise SystemExit(f"inactive active slots changed for r0={r0:#x},r1={r1:#x}")
                check_record(sim, WINDOW_VA + 0xA0, expected,
                             f"packed burst r0={r0:#x} r1={r1:#x} r2={r2:#x}")
                calls += 1
    print(f"Unicorn packed_r0_r1_r2 PASS: {calls} combinations, r0 masking/shift and r1/r2 byte fields exact")
    return calls


def check_inactive_and_burst_rejections(sim: Simulator) -> int:
    scenarios = (
        ("row5-zero", 0, 9, 0, 0, 0x0100, 2),
        ("r0-1001", 0x1001, 9, 0, 0x11, 0x0100, 3),
        ("state-not-0101", 0, 7, 0, 0, 0x0100, 3),
        ("p0-under-3", 0, 7, 0, 0, 0x0101, 2),
    )
    for ordinal, (label, r0, r1, r2, row0, state, p0) in enumerate(scenarios, 400):
        reset_capture(sim)
        run_capture(sim, r0, r1, r2, 0x12345679, ordinal,
                    row0=row0, row2=0x22, state=state,
                    p0=0xCAFE0000 | p0, p1=0xBEEF00A5)
        header = read_header(sim)
        if header[6:8] != (0, 0):
            raise SystemExit(f"{label} unexpectedly advanced a latch: {header[6:8]!r}")
        if any(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100)):
            raise SystemExit(f"{label} rejection wrote tuple slots")
        if label == "row5-zero" and header[2] != 0:
            raise SystemExit("inactive row[+5] incremented cnt_r1_9_active_t01")
        if label == "r0-1001" and header[2:4] != (0, 0):
            raise SystemExit("r0=0x1001 incremented an active r1=9 counter")
    print("Unicorn rejection PASS: inactive row[+5], r0=0x1001, non-0x0101 state, and p0<3 leave both slot sets empty")
    return len(scenarios)


def check_burst_saturation(sim: Simulator) -> None:
    reset_capture(sim)
    expected_records = []
    for index in range(5):
        expected = run_capture(
            sim, 0, 7, index, 0x12345679, 500 + index,
            row0=0, row2=0, state=0xA1B20101,
            p0=0xCAFE0003, p1=0xBEEF0000 | (0xA0 + index),
        )
        header = read_header(sim)
        if header[7] != min(index + 1, 4):
            raise SystemExit(f"burst latch count after call {index}: {header[7]}")
        if index < 4:
            expected_records.append(expected)
            check_record(sim, WINDOW_VA + 0xA0 + index * 0x20,
                         expected, f"burst capture {index}")
        elif tuple(read_tuple(sim, WINDOW_VA + 0xA0 + slot * 0x20) for slot in range(4)) != \
                tuple(expected_records):
            raise SystemExit("fifth burst call changed one of the four saturated slots")
    header = read_header(sim)
    if header[1] != 5 or header[7] != 4 or header[6] != 0:
        raise SystemExit(f"burst saturation final header mismatch: {header!r}")
    print("Unicorn burst saturation PASS: four captured calls; fifth increments total_calls only")


def check_helper_frames(sim: Simulator) -> int:
    cases = (
        ("helper-lower-bound", 0x63D44027,
         {0x14: 0x63D44113, 0x24: 0xA1B2C3D4}),
        ("helper-upper-bound", 0x63D440EB,
         {0x14: 0x63D44113, 0x24: 0x55667788}),
        ("table1-tail", 0x63D44123,
         {0x14: 0x63949001, 0x24: 0xDEADBEEF}),
        ("recursive-6353", 0x638E6353,
         {0x1C: 0x638E62F1}),
        ("non-helper", 0x12345679,
         {0x14: 0x11112222, 0x24: 0x33334444, 0x1C: 0x55556666}),
    )
    for ordinal, (label, lr, stack_words) in enumerate(cases, 600):
        reset_capture(sim)
        expected = run_capture(sim, 0, 9, 0xA5, lr, ordinal,
                               stack_words=stack_words)
        header = read_header(sim)
        if header[6:8] != (1, 1):
            raise SystemExit(f"{label} did not capture active and burst slots")
        check_record(sim, WINDOW_VA + 0x20, expected, f"{label} active")
        check_record(sim, WINDOW_VA + 0xA0, expected, f"{label} burst")
        if label == "table1-tail" and expected[4] != 0:
            raise SystemExit("table-1 tail unexpectedly captured sp24")
        if label == "recursive-6353" and expected[3] != stack_words[0x1C]:
            raise SystemExit("0x638e6353 did not use [sp+0x1c]")
        if label == "non-helper" and expected[3:5] != (0, 0):
            raise SystemExit("non-helper LR unexpectedly captured helper stack words")
    print("Unicorn helper frames PASS: range endpoints, matching sp14/sp24, table-1 tail, 0x638e6353, and non-helper LR")
    return len(cases)


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def check_lifecycle(firmware: bytes, code: bytes, on_entry: int,
                    off_entry: int, trampoline: bytes) -> None:
    sim = Simulator(firmware, code)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("lifecycle fixture hook is not stock")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("lifecycle fixture window is not zero")
    sim.lifecycle(on_entry, True)
    branch = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if sim.hook_writes != [(HOOK_VA, 4, branch)]:
        raise SystemExit(f"ON did not use one aligned hook store: {sim.hook_writes!r}")
    check_window_hook(sim, trampoline)
    if read_header(sim)[0] != HEADER_MAGIC:
        raise SystemExit("ON did not initialize the WBWT header")
    if len(sim.mmap_calls) != 2:
        raise SystemExit(f"ON did not map exactly hook and scratch pages: {sim.mmap_calls!r}")
    on_log = log_text(sim)
    if "armed=PASS telemetry_only" not in on_log:
        raise SystemExit(f"ON log missing success marker:\n{on_log}")
    print(f"Unicorn ON lifecycle PASS: hook=0x{branch:08x}, trampoline={len(trampoline)} B")

    # The direct-call matrix and path cases all use this installed trampoline.
    check_active_count_matrix(sim, trampoline)
    rejection_count = check_inactive_and_burst_rejections(sim)
    check_burst_saturation(sim)
    helper_count = check_helper_frames(sim)
    print(f"Unicorn call matrix PASS: packed=40, rejections={rejection_count}, helper_frames={helper_count}")

    sim.hook_writes.clear()
    sim.lifecycle(off_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("clean OFF did not restore the stock hook")
    if sim.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"clean OFF hook stores mismatch: {sim.hook_writes!r}")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"clean OFF did not require two stable reads: {sim.nanosleeps!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not zero the complete scratch window")
    clean_log = log_text(sim)
    required_clean = (
        "off_hook_after=0x43f8e92d", "trampoline_readback=PASS",
        "unused_slack=PASS", "header index=", "active_r1_9 index=",
        "burst_calls index=", "header_magic=PASS", "drain_ok=PASS",
        "cnt_r1_9_active_t01=", "cnt_r1_9_active_t2=",
        "cnt_r1_1d=", "reserved=",
        "status=PASS stock_restored",
    )
    for token in required_clean:
        if token not in clean_log:
            raise SystemExit(f"clean OFF log missing {token!r}")
    print("Unicorn clean OFF PASS: stock restored, two 50 ms polls, readback/slack/log checks, and zeroed window")

    rising = Simulator(firmware, code)
    rising.lifecycle(on_entry, True)
    rising.hook_writes.clear()
    rising.rise_total_calls_on_sleep = True
    rising.lifecycle(off_entry, False)
    if struct.unpack("<I", rising.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("timeout OFF did not restore the stock hook")
    if rising.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"timeout OFF hook stores mismatch: {rising.hook_writes!r}")
    if len(rising.nanosleeps) != 30 or any(x != (0, 50_000_000) for x in rising.nanosleeps):
        raise SystemExit("timeout OFF did not stop at 30 x 50 ms")
    if struct.unpack("<I", rising.uc.mem_read(WINDOW_VA + 4, 4))[0] != 30:
        raise SystemExit("timeout drain did not model 30 increasing total_calls reads")
    if bytes(rising.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline or \
            read_header(rising)[0] != HEADER_MAGIC:
        raise SystemExit("timeout OFF erased diagnostic scratch while calls were rising")
    timeout_log = log_text(rising)
    required_timeout = (
        "drain_polls=0x0000001e", "drain_ok=FAIL",
        "zero_window=SKIPPED_DRAIN_FAIL",
        "status=FAIL stock_restored diagnostics_failed",
    )
    for token in required_timeout:
        if token not in timeout_log:
            raise SystemExit(f"timeout OFF log missing {token!r}")
    print("Unicorn timeout OFF PASS: 30 polls / 1500 ms, stock restored, scratch preserved")


def selftest(firmware_path: Path, module_path: Path,
             trampoline_path: Path) -> int:
    firmware = firmware_path.read_bytes()
    if len(firmware) != FW_SIZE or hashlib.sha256(firmware).hexdigest() != FW_SHA256:
        raise SystemExit("firmware fixture identity mismatch")
    hook_off = HOOK_VA - FW_BASE
    if firmware[hook_off:hook_off + 4] != bytes.fromhex("2d e9 f8 43"):
        raise SystemExit("firmware fixture does not contain the stock hook push")
    win_off = WINDOW_VA - FW_BASE
    if firmware[win_off:win_off + WINDOW_SIZE] != bytes(WINDOW_SIZE):
        raise SystemExit("firmware fixture scratch window is not all zero")
    print(f"Firmware fixture PASS: {len(firmware)} B sha256={FW_SHA256}")

    code, on_entry, off_entry = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    slack = WINDOW_SIZE - TRAMP_OFF - len(trampoline)
    if not 0 < len(trampoline) <= TRAMP_CAPACITY or len(trampoline) & 3 or \
            slack < TRAILING_SLACK:
        raise SystemExit(f"trampoline size/slack invalid: {len(trampoline)} B, slack={slack} B")
    print(
        f"Trampoline fixture PASS: {len(trampoline)} B; target={TRAMP_TARGET} B; "
        f"hard max={TRAMP_CAPACITY} B; verified zero slack={slack} B"
    )
    check_lifecycle(firmware, code, on_entry, off_entry, trampoline)
    print("WallB1WrapperTrace Unicorn selftest PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--firmware", type=Path, default=FW_PATH)
    parser.add_argument("--module", type=Path, default=MODULE_PATH)
    parser.add_argument("--trampoline", type=Path, default=TRAMPOLINE_PATH)
    args = parser.parse_args()
    if not args.selftest:
        parser.error("--selftest is required")
    return selftest(args.firmware, args.module, args.trampoline)


if __name__ == "__main__":
    raise SystemExit(main())
