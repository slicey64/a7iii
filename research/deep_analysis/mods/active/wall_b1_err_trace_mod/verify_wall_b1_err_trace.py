#!/usr/bin/env python3
"""Unicorn verification for Wall B1 Err Trace and its lifecycle."""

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
WORKSPACE = HERE.parents[2]
MODULE_PATH = WORKSPACE / "WallB1ErrTrace.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_err_trace_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW",
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin",
))

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x639383A4
HOOK_STOCK = 0x22014B02
HOOK_TAIL_VA = 0x639383A8
HOOK_PAGE = HOOK_VA & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_LEN = 0x2000
HEADER_MAGIC = 0x54454257
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_TARGET = 0x140
TRAMP_CAPACITY = 0x140
TRAILING_SLACK = 0x20
STATE_VA = 0x64653A78
P0_VA = 0x641EF4F4
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_err_trace.log"
STORE_VA = 0x64688AB8
DIM_BASE = CALL_STACK + 0x9000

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
            name.split(b"\0", 1)[0] != b"Wall B1 Err Trace":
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
        for address in (STATE_VA, P0_VA, STORE_VA, DIM_BASE + 0x14E):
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
                        stack_words: dict[int, int]) -> int:
        sp_entry = CALL_STACK + 0x7000
        stack = bytearray((ordinal * 17 + i * 13) & 0xFF for i in range(0x300))
        for offset, value in stack_words.items():
            struct.pack_into("<I", stack, offset, value & 0xFFFFFFFF)
        self.uc.mem_write(sp_entry, bytes(stack))
        saved_stack = bytes(self.uc.mem_read(sp_entry, len(stack)))
        for register, value in inputs.items():
            self.uc.reg_write(register, value & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_SP, sp_entry)
        self.stop_pc = HOOK_TAIL_VA
        self.return_seen = False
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
                f"trampoline return mismatch call={ordinal}: "
                f"{exit_pc:#010x} != {HOOK_TAIL_VA:#010x}"
            )
        preserved = (
            UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5,
            UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
            UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_LR,
        )
        for register in preserved:
            value = inputs[register] & 0xFFFFFFFF
            if self.reg(register) != value:
                raise SystemExit(
                    f"preserved register {register} changed call={ordinal}: "
                    f"{value:#010x}->{self.reg(register):#010x}"
                )
        if self.reg(UC_ARM_REG_R2) != 1 or self.reg(UC_ARM_REG_R3) != 0x00D5070C:
            raise SystemExit(
                f"stock-tail operands wrong call={ordinal}: "
                f"r2={self.reg(UC_ARM_REG_R2):#010x} r3={self.reg(UC_ARM_REG_R3):#010x}"
            )
        if self.reg(UC_ARM_REG_SP) != sp_entry:
            raise SystemExit(f"trampoline changed caller SP on call={ordinal}")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != saved_stack:
            raise SystemExit(f"trampoline changed caller stack on call={ordinal}")

        self.uc.mem_write(STORE_VA, b"\x00")
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
        self.stop_pc = None
        self.return_seen = False
        self.run_until_stop(HOOK_TAIL_VA)
        if not self.return_seen:
            raise SystemExit("stock tail did not return to the test sentinel")
        if self.uc.mem_read(STORE_VA, 1) != b"\x01":
            raise SystemExit("stock tail did not set byte[0x64688ab8] to 1")
        return sp_entry


def read_header(sim: Simulator) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA, 0x20)), 8)


def read_tuple(sim: Simulator, address: int) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(address, 0x20)), 8)


def reset_capture(sim: Simulator) -> None:
    sim.uc.mem_write(WINDOW_VA, bytes(TRAMP_OFF))
    sim.uc.mem_write(WINDOW_VA, struct.pack("<8I", HEADER_MAGIC, 0, 0, 0, 0, 0, 0, 0))


def seed_globals(sim: Simulator, *, state: int, p0: int, p1: int,
                 dim_hi: int, dim_lo: int) -> None:
    sim.uc.mem_write(STATE_VA, struct.pack("<I", state & 0xFFFFFFFF))
    sim.uc.mem_write(P0_VA, struct.pack("<I", p0 & 0xFFFFFFFF))
    sim.uc.mem_write(P0_VA + 12, struct.pack("<I", p1 & 0xFFFFFFFF))
    sim.uc.mem_write(DIM_BASE + 0x14E, struct.pack("<HH", dim_hi & 0xFFFF, dim_lo & 0xFFFF))


def registers_for(lr: int, ordinal: int, r0: int, r1: int, r2: int) -> dict[int, int]:
    lr_even = lr & ~1
    if lr_even == 0x6393964C:
        r5 = 7
    elif lr_even in (0x63958AE0, 0x63958CA2):
        r5 = r2
    else:
        r5 = 0x55000000 | ordinal
    return {
        UC_ARM_REG_R0: r0,
        UC_ARM_REG_R1: r1,
        UC_ARM_REG_R2: r2,
        UC_ARM_REG_R3: 0x33000000 | ordinal,
        UC_ARM_REG_R4: 0x44000000 | ordinal,
        UC_ARM_REG_R5: r5,
        UC_ARM_REG_R6: DIM_BASE,
        UC_ARM_REG_R7: 0x77000000 | ordinal,
        UC_ARM_REG_R8: 0x88000000 | ordinal,
        UC_ARM_REG_R9: 0x99000000 | ordinal,
        UC_ARM_REG_R10: 0xAA000000 | ordinal,
        UC_ARM_REG_R11: 0xBB000000 | ordinal,
        UC_ARM_REG_R12: 0xCC000000 | ordinal,
        UC_ARM_REG_LR: lr,
    }


def expected_record(lr: int, registers: dict[int, int], call_idx: int,
                    stack_words: dict[int, int], dim_hi: int, dim_lo: int,
                    state: int, p0: int, p1: int) -> tuple[int, ...]:
    lr_even = lr & ~1
    reg_or_dims = 0
    ctx_w0 = 0
    if lr_even == 0x6393964C:
        reg_or_dims = stack_words[0x18]
    elif lr_even == 0x63958AE0:
        reg_or_dims = ((dim_hi & 0xFFFF) << 16) | (dim_lo & 0xFFFF)
        ctx_w0 = stack_words[0x1C4]
    elif lr_even == 0x63958CA2:
        reg_or_dims = ((dim_hi & 0xFFFF) << 16) | (dim_lo & 0xFFFF)
        ctx_w0 = ((stack_words[0x34] & 0xFFFF) << 16) | (stack_words[0x38] & 0xFFFF)
    return (
        call_idx,
        lr & 0xFFFFFFFF,
        registers[UC_ARM_REG_R4] & 0xFFFFFFFF,
        registers[UC_ARM_REG_R5] & 0xFFFFFFFF,
        reg_or_dims & 0xFFFFFFFF,
        ctx_w0 & 0xFFFFFFFF,
        state & 0xFFFFFFFF,
        ((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF),
    )


def run_capture(sim: Simulator, *, lr: int, ordinal: int,
                stack_words: dict[int, int], dim_hi: int, dim_lo: int,
                state: int, p0: int, p1: int,
                r0: int, r1: int, r2: int) -> tuple[int, ...]:
    seed_globals(sim, state=state, p0=p0, p1=p1, dim_hi=dim_hi, dim_lo=dim_lo)
    registers = registers_for(lr, ordinal, r0, r1, r2)
    call_idx = read_header(sim)[1]
    sim.trampoline_call(registers, ordinal, stack_words)
    return expected_record(lr, registers, call_idx, stack_words, dim_hi, dim_lo,
                           state, p0, p1)


def check_tuple(sim: Simulator, address: int, expected: tuple[int, ...], label: str) -> None:
    actual = read_tuple(sim, address)
    if actual != expected:
        raise SystemExit(f"{label} tuple mismatch: {actual!r} != {expected!r}")


def check_window_hook(sim: Simulator, trampoline: bytes) -> None:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    branch = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    decoded = list(md.disasm(struct.pack("<I", branch), HOOK_VA))
    if len(decoded) != 1 or decoded[0].mnemonic.lower() != "b.w" or \
            (decoded[0].operands[0].imm & ~1) != TRAMP_VA:
        raise SystemExit(f"ON hook branch did not reach trampoline: {decoded}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback differs from the built image")
    slack = WINDOW_SIZE - TRAMP_OFF - len(trampoline)
    if slack < TRAILING_SLACK or any(sim.uc.mem_read(TRAMP_VA + len(trampoline), slack)):
        raise SystemExit(f"ON unused slack check failed: {slack} B")


def check_call_matrix(sim: Simulator) -> int:
    cases = (
        (0x6393964D, {0x18: 0xA5C30010}, (0x1234, 0x5678)),
        (0x63958AE1, {0x1C4: 0xB6D40020}, (0x2345, 0x6789)),
        (0x63958CA3, {0x34: 0x12340030, 0x38: 0x56780040}, (0x3456, 0x789A)),
        (0x12345679, {}, (0x4567, 0x89AB)),
        (0x6393964D, {0x18: 0xA5C30050}, (0x5678, 0x9ABC)),
        (0x63958AE1, {0x1C4: 0xB6D40060}, (0x6789, 0xABCD)),
        (0x63958CA3, {0x34: 0x12340070, 0x38: 0x56780080}, (0x789A, 0xBCDE)),
        (0x12345679, {}, (0x89AB, 0xCDEF)),
        (0x63958AE1, {0x1C4: 0xB6D40090}, (0x9ABC, 0xDEF0)),
        (0x6393964D, {0x18: 0xA5C300A0}, (0xABCD, 0xEF01)),
    )
    reset_capture(sim)
    expected_latches: list[tuple[int, ...]] = []
    latest_ring: dict[int, tuple[int, ...]] = {}
    counts = [0, 0, 0, 0]
    for idx, (lr, stack_words, dims) in enumerate(cases):
        dim_hi, dim_lo = dims
        r0, r1, r2 = 0x100 + idx, 0x200 + idx, 0x70 + idx
        state = 0xA1B20000 | idx
        p0 = 0xCAFE0000 | (0x100 + idx)
        p1 = 0xBEEF0000 | (0x200 + idx)
        expected = run_capture(
            sim, lr=lr, ordinal=1000 + idx, stack_words=stack_words,
            dim_hi=dim_hi, dim_lo=dim_lo, state=state, p0=p0, p1=p1,
            r0=r0, r1=r1, r2=r2,
        )
        kind = {0x6393964C: 0, 0x63958AE0: 1, 0x63958CA2: 2}.get(lr & ~1, 3)
        counts[kind] += 1
        header = read_header(sim)
        wanted = (HEADER_MAGIC, idx + 1, *counts, min(idx + 1, 4), idx + 1)
        if header != wanted:
            raise SystemExit(f"header mismatch after caller {idx}: {header!r} != {wanted!r}")
        if idx < 4:
            expected_latches.append(expected)
            check_tuple(sim, WINDOW_VA + 0x20 + idx * 0x20, expected,
                        f"first-4 latch {idx}")
        ring_slot = idx & 3
        latest_ring[ring_slot] = expected
        check_tuple(sim, WINDOW_VA + 0xA0 + ring_slot * 0x20, expected,
                    f"rolling ring call {idx}")

    for slot, expected in enumerate(expected_latches):
        check_tuple(sim, WINDOW_VA + 0x20 + slot * 0x20, expected,
                    f"latched final slot {slot}")
    for slot, expected in latest_ring.items():
        check_tuple(sim, WINDOW_VA + 0xA0 + slot * 0x20, expected,
                    f"ring final slot {slot}")
    if read_header(sim) != (HEADER_MAGIC, 10, 3, 3, 2, 2, 4, 10):
        raise SystemExit(f"final header mismatch: {read_header(sim)!r}")
    print("Unicorn caller matrix PASS: all 4 LR classes, exact stack/dimension words, r5, 4 latches, and 4-slot ring wrap")
    print("Unicorn stock-tail replay PASS: byte[0x64688ab8] set for every call")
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
        raise SystemExit(f"ON did not use one aligned word hook store: {sim.hook_writes!r}")
    check_window_hook(sim, trampoline)
    if read_header(sim) != (HEADER_MAGIC, 0, 0, 0, 0, 0, 0, 0):
        raise SystemExit(f"ON header mismatch: {read_header(sim)!r}")
    if len(sim.mmap_calls) != 2:
        raise SystemExit(f"ON mapped unexpected pages: {sim.mmap_calls!r}")
    on_log = log_text(sim)
    for token in ("precheck=PASS stock_hook zero_0x280", "armed=PASS telemetry_only",
                  "trampoline_bytes="):
        if token not in on_log:
            raise SystemExit(f"ON log missing {token!r}:\n{on_log}")
    print(f"Unicorn ON lifecycle PASS: hook=0x{branch:08x}, trampoline={len(trampoline)} B")

    calls = check_call_matrix(sim)
    sim.hook_writes.clear()
    sim.lifecycle(off_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("clean OFF did not restore the stock hook")
    if sim.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"clean OFF hook stores mismatch: {sim.hook_writes!r}")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"clean OFF did not use two 50 ms stable-read polls: {sim.nanosleeps!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not zero the entire 0x280-byte window")
    clean_log = log_text(sim)
    required_clean = (
        "off_hook_after=0x22014b02", "drain_polls=0x00000002",
        "trampoline_readback=PASS", "unused_slack=PASS", "header index=",
        "first4_latch index=", "rolling_ring index=", "cnt_rcv=",
        "cnt_spica_exp=", "cnt_spica_exec=", "cnt_other=", "latched=",
        "ring_seq=", "header_magic=PASS", "drain_ok=PASS",
        "status=PASS stock_restored",
    )
    for token in required_clean:
        if token not in clean_log:
            raise SystemExit(f"clean OFF log missing {token!r}:\n{clean_log}")
    print("Unicorn clean OFF PASS: restore, 100 ms quiescence, readback/slack/logs, guarded zero")

    rising = Simulator(firmware, code)
    rising.lifecycle(on_entry, True)
    reset_capture(rising)
    stack_words = {0x18: 0xABCDEF01}
    run_capture(rising, lr=0x6393964D, ordinal=2000, stack_words=stack_words,
                dim_hi=0x1111, dim_lo=0x2222, state=0xA1B20101,
                p0=0xCAFE0003, p1=0xBEEF00A5, r0=1, r1=2, r2=3)
    rising.hook_writes.clear()
    rising.rise_total_calls_on_sleep = True
    rising.lifecycle(off_entry, False)
    if struct.unpack("<I", rising.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("timeout OFF did not restore the stock hook")
    if rising.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"timeout OFF hook stores mismatch: {rising.hook_writes!r}")
    if len(rising.nanosleeps) != 30 or any(x != (0, 50_000_000) for x in rising.nanosleeps):
        raise SystemExit("timeout OFF did not stop at 30 x 50 ms")
    if read_header(rising)[0] != HEADER_MAGIC or read_header(rising)[1] != 31:
        raise SystemExit(f"timeout drain count mismatch: {read_header(rising)!r}")
    if bytes(rising.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("timeout OFF erased or altered the live trampoline")
    if bytes(rising.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) == bytes(WINDOW_SIZE):
        raise SystemExit("timeout OFF wiped diagnostics despite failed drain")
    timeout_log = log_text(rising)
    for token in (
        "drain_polls=0x0000001e", "drain_ok=FAIL",
        "zero_window=SKIPPED_DRAIN_FAIL",
        "status=FAIL stock_restored diagnostics_failed",
    ):
        if token not in timeout_log:
            raise SystemExit(f"timeout OFF log missing {token!r}:\n{timeout_log}")
    print("Unicorn timeout OFF PASS: 30 polls / 1500 ms, stock restored, scratch retained")
    print(f"WallB1ErrTrace Unicorn selftest PASS ({calls} caller invocations)")


def selftest(firmware_path: Path, module_path: Path,
             trampoline_path: Path) -> int:
    firmware = firmware_path.read_bytes()
    if len(firmware) != FW_SIZE or hashlib.sha256(firmware).hexdigest() != FW_SHA256:
        raise SystemExit("firmware fixture identity mismatch")
    hook_off = HOOK_VA - FW_BASE
    if firmware[hook_off:hook_off + 4] != bytes.fromhex("02 4b 01 22"):
        raise SystemExit("firmware fixture does not contain the stock hook instructions")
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
