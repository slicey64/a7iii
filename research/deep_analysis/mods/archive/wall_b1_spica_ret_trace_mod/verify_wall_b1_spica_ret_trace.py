#!/usr/bin/env python3
"""Unicorn verification for Wall B1 Spica return tracing and lifecycle."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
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

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
MODULE_PATH = WORKSPACE / "WallB1SpicaRetTrace.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_spica_ret_trace_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW",
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin",
))

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x63A45850
HOOK_STOCK = 0x4C0EB57F
HOOK_TAIL_VA = 0x63A45854
HOOK_PAGE = HOOK_VA & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_LEN = 0x2000
HEADER_MAGIC = 0x54534257
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_CAPACITY = 0x140
TRAILING_SLACK = 0x20
SPICA_MGR_VA = 0x64391090
STATE_VA = 0x64653A78
P0_VA = 0x641EF4F4
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_spica_ret_trace.log"

REGISTERS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
PUSH_REGISTERS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_LR,
)
TAGS = (0x0207FF00, 0x0203FF00, 0x0204FF00, 0x1234ABCD)
ERRORS = (3, 4, 5, 6)


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def words(data: bytes, count: int) -> tuple[int, ...]:
    return struct.unpack(f"<{count}I", data[:count * 4])


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def make_bw_word(site: int, destination: int) -> int:
    delta = destination - (site + 4)
    if delta & 1 or not -(1 << 24) <= delta <= (1 << 24) - 2:
        raise SystemExit(f"B.W range/alignment failure: {site:#010x}->{destination:#010x}")
    bits = delta & 0x01FFFFFF
    s = (bits >> 24) & 1
    i1 = (bits >> 23) & 1
    i2 = (bits >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    first = 0xF000 | (s << 10) | ((bits >> 12) & 0x03FF)
    second = 0x9000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x07FF)
    return first | (second << 16)


def decode_bw(word: int, site: int) -> int:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(struct.pack("<I", word), site))
    if len(insns) != 1 or insns[0].mnemonic.lower() != "b.w":
        raise SystemExit(f"expected one B.W at {site:#010x}, got {insns!r}")
    return insns[0].operands[0].imm & ~1


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit(f"SMOD is too short: {path}")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or flags != 0 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Spica Ret Trace":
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
        self.trace_enabled = False
        self.trace: list[int] = []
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
        for address in (STATE_VA, P0_VA, SPICA_MGR_VA):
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
        if self.trace_enabled and HOOK_TAIL_VA <= canonical <= 0x63A4588A:
            self.trace.append(canonical)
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

    def trampoline_call(self, inputs: dict[int, int], ordinal: int) -> int:
        sp_entry = CALL_STACK + 0x7000
        stack = bytes((ordinal * 17 + i * 13) & 0xFF for i in range(0x100))
        self.uc.mem_write(sp_entry, stack)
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

        sp_exit = sp_entry - 0x20
        if self.reg(UC_ARM_REG_SP) != sp_exit:
            raise SystemExit(
                f"stock push SP mismatch call={ordinal}: "
                f"{self.reg(UC_ARM_REG_SP):#010x} != {sp_exit:#010x}"
            )
        expected_push = tuple(inputs[reg] & 0xFFFFFFFF for reg in PUSH_REGISTERS)
        pushed = words(bytes(self.uc.mem_read(sp_exit, 0x20)), 8)
        if pushed != expected_push:
            raise SystemExit(f"replayed stock push mismatch call={ordinal}: {pushed!r} != {expected_push!r}")
        if self.reg(UC_ARM_REG_R4) != 0x00C45672:
            raise SystemExit(
                f"r4 before stock add mismatch call={ordinal}: {self.reg(UC_ARM_REG_R4):#010x}"
            )
        for register in REGISTERS:
            if register == UC_ARM_REG_R4:
                continue
            if self.reg(register) != (inputs[register] & 0xFFFFFFFF):
                raise SystemExit(f"entry register {register} not restored call={ordinal}")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != stack:
            raise SystemExit(f"trampoline changed caller stack call={ordinal}")

        self.stop_pc = None
        self.trace_enabled = True
        self.trace.clear()
        try:
            self.run_until_stop(HOOK_TAIL_VA)
        finally:
            self.trace_enabled = False
        if not self.return_seen:
            raise SystemExit("stock 0x63a45854..0x63a4588a tail did not return")
        if self.reg(UC_ARM_REG_SP) != sp_entry:
            raise SystemExit(f"stock tail did not restore caller SP call={ordinal}")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != stack:
            raise SystemExit(f"stock tail changed caller stack call={ordinal}")
        for register in REGISTERS:
            if self.reg(register) != (inputs[register] & 0xFFFFFFFF):
                raise SystemExit(f"stock tail final register {register} differs call={ordinal}")
        return sp_entry

    def stock_call(self, inputs: dict[int, int], ordinal: int) -> int:
        """Execute the unpatched firmware prologue, then the same stock tail."""
        sp_entry = CALL_STACK + 0x7000
        stack = bytes((ordinal * 17 + i * 13) & 0xFF for i in range(0x100))
        self.uc.mem_write(sp_entry, stack)
        for register, value in inputs.items():
            self.uc.reg_write(register, value & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_SP, sp_entry)
        self.stop_pc = HOOK_TAIL_VA
        self.return_seen = False
        self.uc.emu_start(HOOK_VA | 1, RETURN_SENTINEL, count=200)
        if (self.reg(UC_ARM_REG_PC) & ~1) != HOOK_TAIL_VA:
            raise SystemExit("stock hook prologue did not stop at 0x63a45854")
        self._assert_stock_push(sp_entry, stack, inputs, ordinal)
        self.stop_pc = None
        self.trace_enabled = True
        self.trace.clear()
        self.run_until_stop(HOOK_TAIL_VA)
        self.trace_enabled = False
        if not self.return_seen or self.reg(UC_ARM_REG_SP) != sp_entry:
            raise SystemExit("unpatched stock tail failed to return cleanly")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != stack:
            raise SystemExit("unpatched stock path changed caller stack")
        return sp_entry

    def _assert_stock_push(self, sp_entry: int, stack: bytes,
                           inputs: dict[int, int], ordinal: int) -> None:
        if self.reg(UC_ARM_REG_SP) != sp_entry - 0x20:
            raise SystemExit(f"stock path SP mismatch call={ordinal}")
        if words(bytes(self.uc.mem_read(sp_entry - 0x20, 0x20)), 8) != \
                tuple(inputs[reg] & 0xFFFFFFFF for reg in PUSH_REGISTERS):
            raise SystemExit(f"stock path pushed words mismatch call={ordinal}")
        if self.reg(UC_ARM_REG_R4) != 0x00C45672:
            raise SystemExit(f"stock path r4 literal mismatch call={ordinal}")
        if bytes(self.uc.mem_read(sp_entry, len(stack))) != stack:
            raise SystemExit(f"stock path changed caller stack before tail call={ordinal}")


def read_header(sim: Simulator) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA, 0x20)), 8)


def read_tuple(sim: Simulator, address: int) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(address, 0x20)), 8)


def reset_capture(sim: Simulator) -> None:
    sim.uc.mem_write(WINDOW_VA, bytes(0x120))
    sim.uc.mem_write(WINDOW_VA, struct.pack("<8I", HEADER_MAGIC, 0, 0, 0, 0, 0, 0, 0))


def seed_globals(sim: Simulator, *, index: int) -> tuple[int, int, int, int]:
    byte94 = (0x21 + index) & 0xFF
    bytea8 = (0x43 + index) & 0xFF
    bytea9 = (0x65 + index) & 0xFF
    slot0 = (0xABCDEF00 | ((0x80 + index) & 0xFF)) & 0xFFFFFFFF
    sim.uc.mem_write(SPICA_MGR_VA + 0x94, bytes((byte94,)))
    sim.uc.mem_write(SPICA_MGR_VA + 0xA8, bytes((bytea8,)))
    sim.uc.mem_write(SPICA_MGR_VA + 0xA9, bytes((bytea9,)))
    sim.uc.mem_write(SPICA_MGR_VA + 8, struct.pack("<I", slot0))
    state = 0xA1B20000 | (0x100 + index)
    p0 = 0xCAFE0000 | (0x1234 + index)
    p1 = 0xBEEF0000 | (0x5678 + index)
    sim.uc.mem_write(STATE_VA, struct.pack("<I", state))
    sim.uc.mem_write(P0_VA, struct.pack("<I", p0))
    sim.uc.mem_write(P0_VA + 12, struct.pack("<I", p1))
    flags = (byte94 << 24) | (bytea9 << 16) | (bytea8 << 8) | (slot0 & 0xFF)
    packed = ((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF)
    return flags, state, packed, slot0


def seed_stock_tail_guards(sim: Simulator, firmware: bytes) -> None:
    """Make the unchanged stock tail take its no-call path through the original pop."""
    sim.map(0x6468A000, PAGE_SIZE)
    sim.uc.mem_write(0x6468AECA, b"\0")
    literal_va = 0x63A45898
    literal = struct.unpack_from("<I", firmware, literal_va - FW_BASE)[0]
    flag_va = (0x63A45874 + literal) & 0xFFFFFFFF
    sim.map(flag_va, 4)
    sim.uc.mem_write(flag_va, struct.pack("<I", 0))


def make_inputs(ordinal: int, tag: int, error: int, handle: int) -> dict[int, int]:
    return {
        UC_ARM_REG_R0: 0x10000000 | ordinal,
        UC_ARM_REG_R1: tag,
        UC_ARM_REG_R2: error,
        UC_ARM_REG_R3: handle,
        UC_ARM_REG_R4: 0x44000000 | ordinal,
        UC_ARM_REG_R5: 0x55000000 | ordinal,
        UC_ARM_REG_R6: 0x66000000 | ordinal,
        UC_ARM_REG_R7: 0x77000000 | ordinal,
        UC_ARM_REG_R8: 0x88000000 | ordinal,
        UC_ARM_REG_R9: 0x99000000 | ordinal,
        UC_ARM_REG_R10: 0xAA000000 | ordinal,
        UC_ARM_REG_R11: 0xBB000000 | ordinal,
        UC_ARM_REG_R12: 0xCC000000 | ordinal,
        UC_ARM_REG_LR: RETURN_SENTINEL | 1,
    }


def expected_tuple(call_idx: int, inputs: dict[int, int],
                   flags: int, state: int, packed: int) -> tuple[int, ...]:
    return (
        call_idx,
        inputs[UC_ARM_REG_LR] & 0xFFFFFFFF,
        inputs[UC_ARM_REG_R1] & 0xFFFFFFFF,
        inputs[UC_ARM_REG_R2] & 0xFFFFFFFF,
        inputs[UC_ARM_REG_R3] & 0xFFFFFFFF,
        flags,
        state,
        packed,
    )


def assert_tuple(sim: Simulator, address: int, expected: tuple[int, ...], label: str) -> None:
    actual = read_tuple(sim, address)
    if actual != expected:
        raise SystemExit(f"{label} tuple mismatch: {actual!r} != {expected!r}")


def check_trampoline_image(trampoline: bytes) -> None:
    if not 0 < len(trampoline) <= TRAMP_CAPACITY or len(trampoline) & 3:
        raise SystemExit(f"trampoline size/alignment invalid: {len(trampoline)}")
    if WINDOW_SIZE - TRAMP_OFF - len(trampoline) < TRAILING_SLACK:
        raise SystemExit("trampoline leaves less than 0x20 bytes of zero slack")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(trampoline, TRAMP_VA))
    tail = next((i for i in insns if i.mnemonic.lower() == "b.w" and
                 (i.operands[0].imm & ~1) == HOOK_TAIL_VA), None)
    if tail is None:
        raise SystemExit("trampoline return B.W to 0x63a45854 is missing")
    code = [i for i in insns if i.address <= tail.address]
    if any(i.mnemonic.lower().split(".", 1)[0] in {"bl", "blx", "svc"} for i in code):
        raise SystemExit("trampoline contains a call or syscall")
    if any(re.search(r"\[(?:r3|ip)(?:,|\])", i.op_str.lower()) for i in code):
        raise SystemExit("trampoline dereferences r3, which is an integer handle")
    if sum(i.mnemonic.lower().split(".", 1)[0] in {"stm", "stmia"} for i in code) != 2:
        raise SystemExit("trampoline must have exactly two 8-word tuple stores")
    full_regs = {*(f"r{i}" for i in range(13)), "lr"}
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    full_push = False
    for insn in code:
        if insn.mnemonic.lower() != "push.w":
            continue
        listed = {aliases.get(token.strip().lower(), token.strip().lower())
                  for token in insn.op_str.strip("{} ").split(",")}
        full_push |= listed == full_regs
    if not full_push:
        raise SystemExit("trampoline does not preserve the complete entry register set")
    if decode_bw(make_bw_word(HOOK_VA, TRAMP_VA), HOOK_VA) != TRAMP_VA:
        raise SystemExit("site B.W encoding is invalid")
    print(
        f"Trampoline safety PASS: {len(trampoline)} B <= 0x140; "
        f"slack={WINDOW_SIZE - TRAMP_OFF - len(trampoline):#x} B; "
        f"no calls, no r3 dereference, return B.W={tail.address:#010x}->0x{HOOK_TAIL_VA:08x}"
    )


def check_window_hook(sim: Simulator, trampoline: bytes) -> None:
    branch = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if decode_bw(branch, HOOK_VA) != TRAMP_VA:
        raise SystemExit(f"ON hook branch target mismatch: {branch:#010x}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback differs from built image")
    slack = WINDOW_SIZE - TRAMP_OFF - len(trampoline)
    if slack < TRAILING_SLACK or any(sim.uc.mem_read(TRAMP_VA + len(trampoline), slack)):
        raise SystemExit(f"ON unused slack check failed: {slack} B")


def check_fast_path(sim: Simulator) -> int:
    sentinel = bytes((0xA5 + i) & 0xFF for i in range(0x100))
    sim.uc.mem_write(WINDOW_VA + 0x20, sentinel)
    inputs = make_inputs(1, 0x0BADF00D, 0, 0)
    seed_stock_tail_guards(sim, FIRMWARE_BYTES)
    sim.trampoline_call(inputs, 1)
    expected = (HEADER_MAGIC, 1, 0, 0, 0, 0, 0, 0)
    if read_header(sim) != expected:
        raise SystemExit(f"r2=0 fast-path header mismatch: {read_header(sim)!r} != {expected!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100)) != sentinel:
        raise SystemExit("r2=0 fast path changed tuple bytes")
    print("Unicorn r2=0 fast path PASS: one total_calls increment; tuple banks untouched")
    return 1


def check_call_matrix(sim: Simulator) -> tuple[int, list[tuple[int, ...]], dict[int, tuple[int, ...]]]:
    total = 1
    nonzero = 0
    counters = [0, 0, 0, 0]
    latches: list[tuple[int, ...]] = []
    ring: dict[int, tuple[int, ...]] = {}
    handles = (1, 0x10000002, 3, 0)
    for tag_index, tag in enumerate(TAGS):
        for error in ERRORS:
            ordinal = 100 + tag_index * 4 + (error - 3)
            inputs = make_inputs(ordinal, tag, error, handles[(tag_index + error - 3) % 4])
            flags, state, packed, _slot = seed_globals(sim, index=nonzero)
            seed_stock_tail_guards(sim, FIRMWARE_BYTES)
            call_idx = total
            sim.trampoline_call(inputs, ordinal)
            record = expected_tuple(call_idx, inputs, flags, state, packed)
            total += 1
            nonzero += 1
            counter_index = tag_index
            counters[counter_index] += 1
            wanted_header = (
                HEADER_MAGIC, total, counters[0], counters[1], counters[2],
                counters[3], min(nonzero, 4), nonzero,
            )
            if read_header(sim) != wanted_header:
                raise SystemExit(
                    f"header mismatch tag={tag:#010x} err={error}: "
                    f"{read_header(sim)!r} != {wanted_header!r}"
                )
            if nonzero <= 4:
                latches.append(record)
                assert_tuple(sim, WINDOW_VA + 0x20 + (nonzero - 1) * 0x20,
                             record, f"first-4 latch {nonzero - 1}")
            ring_slot = (nonzero - 1) & 3
            ring[ring_slot] = record
            assert_tuple(sim, WINDOW_VA + 0xA0 + ring_slot * 0x20,
                         record, f"rolling ring call {nonzero}")

    for slot, record in enumerate(latches):
        assert_tuple(sim, WINDOW_VA + 0x20 + slot * 0x20,
                     record, f"latched final slot {slot}")
    for slot, record in ring.items():
        assert_tuple(sim, WINDOW_VA + 0xA0 + slot * 0x20,
                     record, f"ring final slot {slot}")
    expected_header = (HEADER_MAGIC, 17, 4, 4, 4, 4, 4, 16)
    if read_header(sim) != expected_header:
        raise SystemExit(f"final matrix header mismatch: {read_header(sim)!r}")
    if ring[0][0] != 13 or ring[1][0] != 14 or ring[2][0] != 15 or ring[3][0] != 16:
        raise SystemExit(f"ring wrap call indices wrong: {ring!r}")
    print("Unicorn nonzero matrix PASS: r2={3,4,5,6} x four tags; raw r3 handles include zero")
    print("Unicorn tuple fields PASS: exact LR/r1/r2/r3, Spica flags, state, and packed p0/p1")
    print("Unicorn latch/ring PASS: first four immutable; rolling ring wrapped through all four slots")
    return total, latches, ring


def check_stock_replay_equivalence(firmware: bytes, code: bytes,
                                   on_entry: int, trampoline: bytes) -> None:
    stock = Simulator(firmware, code)
    instrumented = Simulator(firmware, code)
    instrumented.lifecycle(on_entry, True)
    check_window_hook(instrumented, trampoline)
    inputs = make_inputs(0x555, 0x0207FF00, 3, 0)
    seed_stock_tail_guards(stock, firmware)
    seed_stock_tail_guards(instrumented, firmware)
    stock_trace: list[int] | None = None
    stock.stock_call(inputs, 0x555)
    stock_trace = list(stock.trace)
    instrumented.trampoline_call(inputs, 0x555)
    instrumented_trace = list(instrumented.trace)
    if stock_trace != instrumented_trace:
        raise SystemExit(f"stock tail instruction trace differs: {stock_trace!r} != {instrumented_trace!r}")
    if stock_trace != [0x63A45854, 0x63A45856, 0x63A45858,
                       0x63A4586E, 0x63A45870, 0x63A45872,
                       0x63A45874, 0x63A45876, 0x63A4588A]:
        raise SystemExit(f"stock-tail fixture took an unexpected path: {stock_trace!r}")
    for register in REGISTERS + (UC_ARM_REG_SP,):
        if stock.reg(register) != instrumented.reg(register):
            raise SystemExit(f"stock replay final register differs: {register}")
    sp = CALL_STACK + 0x7000
    if bytes(stock.uc.mem_read(sp, 0x100)) != bytes(instrumented.uc.mem_read(sp, 0x100)):
        raise SystemExit("stock replay final caller stack differs")
    print("Unicorn stock replay PASS: 0x63a45854..0x63a4588a instruction trace and final state match stock")


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def check_lifecycle(firmware: bytes, code: bytes, on_entry: int,
                    off_entry: int, trampoline: bytes) -> int:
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
    print(f"Unicorn ON lifecycle PASS: one aligned hook store=0x{branch:08x}, trampoline={len(trampoline)} B")

    sim.hook_writes.clear()
    total = check_fast_path(sim)
    total, _, _ = check_call_matrix(sim)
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
        "off_hook_after=0x4c0eb57f", "drain_polls=0x00000002",
        "trampoline_readback=PASS", "unused_slack=PASS", "header index=",
        "first4_latch index=", "rolling_ring index=", "cnt_err_set_tane=",
        "cnt_err_expand=", "cnt_err_exec=", "cnt_err_other=", "latched=",
        "ring_seq=", "header_magic=PASS", "drain_ok=PASS",
        "status=PASS stock_restored",
    )
    for token in required_clean:
        if token not in clean_log:
            raise SystemExit(f"clean OFF log missing {token!r}:\n{clean_log}")
    print("Unicorn clean OFF PASS: stock readback/restore, 3 equal reads, full diagnostics, guarded zero")

    rising = Simulator(firmware, code)
    rising.lifecycle(on_entry, True)
    reset_capture(rising)
    inputs = make_inputs(0x777, 0x0204FF00, 3, 0)
    seed_globals(rising, index=99)
    seed_stock_tail_guards(rising, firmware)
    rising.trampoline_call(inputs, 0x777)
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
        raise SystemExit("timeout OFF erased or altered live trampoline")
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
    print(f"WallB1SpicaRetTrace Unicorn selftest PASS ({total + 1} instrumented hook invocations)")
    return total + 1


def selftest(firmware_path: Path, module_path: Path,
             trampoline_path: Path) -> int:
    global FIRMWARE_BYTES
    firmware = firmware_path.read_bytes()
    if len(firmware) != FW_SIZE or hashlib.sha256(firmware).hexdigest() != FW_SHA256:
        raise SystemExit("firmware fixture identity mismatch")
    hook_off = HOOK_VA - FW_BASE
    hook = firmware[hook_off:hook_off + 4]
    if hook != bytes.fromhex("7f b5 0e 4c"):
        raise SystemExit(f"firmware fixture does not contain stock hook bytes: {hook.hex()}")
    literal_addr = HOOK_VA + 0x3C
    literal = struct.unpack_from("<I", firmware, literal_addr - FW_BASE)[0]
    if literal != 0x00C45672:
        raise SystemExit(f"stock hook literal mismatch: {literal:#010x}")
    stock_tail = firmware[HOOK_TAIL_VA - FW_BASE:0x63A4588C - FW_BASE]
    if len(stock_tail) != 0x38:
        raise SystemExit("stock tail fixture does not cover 0x63a45854..0x63a4588a")
    FIRMWARE_BYTES = firmware
    print(f"Firmware fixture PASS: {len(firmware)} B sha256={FW_SHA256}; hook={hook.hex()} literal={literal:#010x}")

    code, on_entry, off_entry = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    check_trampoline_image(trampoline)
    print(
        f"Trampoline fixture PASS: {len(trampoline)} B; hard max={TRAMP_CAPACITY} B; "
        f"verified zero slack={WINDOW_SIZE - TRAMP_OFF - len(trampoline)} B"
    )
    check_stock_replay_equivalence(firmware, code, on_entry, trampoline)
    calls = check_lifecycle(firmware, code, on_entry, off_entry, trampoline)
    print(f"Unicorn matrix PASS: {calls} instrumented hook invocations across matrix and timeout case")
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
    FIRMWARE_BYTES = b""
    raise SystemExit(main())
