#!/usr/bin/env python3
"""Unicorn selftest for WallB1Port6StatusProbe.mod and its scratch trampoline."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_PROT_ALL
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
    UC_ARM_REG_SP,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODULE_PATH = ROOT / "WallB1Port6StatusProbe.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_port6_status_probe_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW", "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"))
FW_BASE, FW_SIZE = 0x635C6000, 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK, HOOK_STOCK = 0x63A374D8, 0x815DF000
RESUME_CONTINUE, RESUME_PREFLIGHT0 = 0x63A374DC, 0x63A37796
WINDOW, WINDOW_SIZE = 0x64695F00, 0x280
HEADER_MAGIC = 0x36535057
HEADER_SIZE, SLOT_OFF, SLOT_COUNT, SLOT_WORDS = 0x24, 0x24, 1, 12
SLOT_SIZE = SLOT_WORDS * 4
SLOT_PAD = 4
TRAMP_OFF, TRAILING_SLACK = SLOT_OFF + SLOT_COUNT * SLOT_SIZE + SLOT_PAD, 0x20
TRAMP = WINDOW + TRAMP_OFF
TRAMP_CAP = WINDOW_SIZE - TRAMP_OFF - TRAILING_SLACK
MODULE_BASE, MODULE_STACK, CALL_STACK = 0x20000000, 0x0FE00000, 0x0FF00000
RETURN_SENTINEL, PAGE_SIZE = 0x2FFF0000, 0x1000
LOG_PATH = "/tmp_bt/wall_b1_port6_status_probe.log"
OBJECT_BASE, OBJECT_SIZE = 0x61000000, 0x10000
PORT6_PTR, NON_PORT6_PTR = 0x64161D88, 0x64161640
R6_OBJ = PORT6_PTR
SLOT_BASE, SLOT_STRIDE = OBJECT_BASE + 0x6000, 0x200

REGS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
PAGE_MAP_LEN = 0x2000


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def parse_module(path: Path) -> tuple[bytes, int]:
    raw = path.read_bytes()
    if len(raw) < 68 or len(raw) & 3:
        raise SystemExit("SMOD size/alignment gate failed")
    magic, version, flags, name, size, digest, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw)
    code = raw[68:]
    if (magic, version, flags, name.split(b"\0", 1)[0]) != \
            (0x444F4D53, 2, 0, b"Wall B1 Port6 Status Probe"):
        raise SystemExit("SMOD identity gate failed")
    if size != len(code) or fnv1a(code) != digest or bss or hooks or \
            on != off or not (on & 1) or (on & ~1) >= size:
        raise SystemExit("SMOD code/FNV/lifecycle gate failed")
    print(f"SMOD fixture PASS: {len(raw)} B, code={size} B, FNV={digest:#010x}")
    return code, on


class Simulator:
    def __init__(self, firmware: bytes, module_code: bytes, trampoline: bytes):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.trampoline = trampoline
        self.mapped: set[int] = set()
        self.next_fd = 10
        self.paths: dict[int, str] = {}
        self.devmem_fds: set[int] = set()
        self.logs: dict[str, bytearray] = {}
        self.hook_writes: list[tuple[int, int, int]] = []
        self.nanosleeps: list[tuple[int, int]] = []
        self.rise_inflight_on_sleep = False
        self.error: str | None = None
        self.invalid_memory: tuple[int, int, int] | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.stop_pc: int | None = None
        self.watch_trampoline = False
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._mem_write_hook)
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self._invalid_hook)

        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(CALL_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)
        hook_page = HOOK & ~(PAGE_SIZE - 1)
        fw_off = hook_page - FW_BASE
        self.map(hook_page, PAGE_SIZE)
        self.uc.mem_write(hook_page, firmware[fw_off:fw_off + PAGE_SIZE])
        window_page = WINDOW & ~(PAGE_SIZE - 1)
        self.map(window_page, PAGE_MAP_LEN)
        fw_off = window_page - FW_BASE
        self.uc.mem_write(window_page, firmware[fw_off:fw_off + PAGE_MAP_LEN])
        self.map(OBJECT_BASE, OBJECT_SIZE)
        self.map(PORT6_PTR, 0x200)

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
            value = self.uc.mem_read(address + len(out), 1)[0]
            if value == 0:
                return out.decode("ascii", errors="replace")
            out.append(value)
        return out.decode("ascii", errors="replace")

    def syscall(self, address: int) -> None:
        nr = self.reg(UC_ARM_REG_R7)
        r0, r1, r2 = (self.reg(reg) for reg in
                      (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        result = 0
        if nr == 5:
            path = self.cstring(r0)
            fd = self.next_fd
            self.next_fd += 1
            self.paths[fd] = path
            if path == "/dev/mem":
                self.devmem_fds.add(fd)
                result = fd
            elif path == LOG_PATH:
                self.logs.setdefault(path, bytearray())
                result = fd
            else:
                self.error = f"unexpected open path {path!r}"
                result = (-2) & 0xFFFFFFFF
        elif nr == 4:
            if self.paths.get(r0) != LOG_PATH:
                self.error = f"write on unexpected fd {r0} path={self.paths.get(r0)!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[LOG_PATH].extend(self.uc.mem_read(r1, r2))
                result = r2
        elif nr == 6:
            self.paths.pop(r0, None)
            self.devmem_fds.discard(r0)
        elif nr == 192:
            fd, page_off = self.reg(UC_ARM_REG_R4), self.reg(UC_ARM_REG_R5)
            if fd not in self.devmem_fds:
                self.error = f"mmap2 on non-/dev/mem fd {fd}"
                result = (-9) & 0xFFFFFFFF
            else:
                length = r1
                va = (page_off << 12) + 0x60000000
                self.map(va, length)
                result = va
        elif nr == 91:
            result = 0
        elif nr == 162:
            sec, nsec = struct.unpack("<II", self.uc.mem_read(r0, 8))
            self.nanosleeps.append((sec, nsec))
            if self.rise_inflight_on_sleep:
                current = struct.unpack("<I", self.uc.mem_read(WINDOW + 4, 4))[0]
                self.uc.mem_write(WINDOW + 4, struct.pack("<I", current + 1))
        else:
            self.error = f"unexpected syscall {nr} at {address:#x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _mem_write_hook(self, _uc, _access, address: int, size: int,
                        value: int, _user_data) -> None:
        if address == HOOK:
            self.hook_writes.append((address, size, value & 0xFFFFFFFF))

    def _invalid_hook(self, _uc, access: int, address: int, size: int,
                      _value: int, _user_data) -> bool:
        self.invalid_memory = (access, address, size)
        return False

    def _code_hook(self, uc: Uc, address: int, _size: int, _user_data) -> None:
        canonical = address & ~1
        if canonical == RETURN_SENTINEL:
            self.return_seen = True
            uc.emu_stop()
            return
        if self.stop_pc is not None and canonical == self.stop_pc:
            uc.emu_stop()
            return
        half = struct.unpack("<H", uc.mem_read(address, 2))[0]
        if (half & 0xFF00) == 0xDF00:
            self.resume_pc = address + 2
            self.resume_cpsr = self.reg(UC_ARM_REG_CPSR)
            self.syscall(address)
            uc.emu_stop()

    def run_until_return(self, entry: int, limit: int = 2_000_000) -> None:
        start = entry | 1
        try:
            for _ in range(4096):
                self.resume_pc = self.resume_cpsr = None
                self.uc.emu_start(start, RETURN_SENTINEL, count=limit)
                pc = self.reg(UC_ARM_REG_PC) & ~1
                if pc == RETURN_SENTINEL:
                    self.return_seen = True
                if self.stop_pc is not None and pc == self.stop_pc:
                    break
                if self.return_seen:
                    break
                if self.resume_pc is None or self.resume_cpsr is None:
                    raise RuntimeError("stopped without syscall or target")
                self.uc.reg_write(UC_ARM_REG_CPSR, self.resume_cpsr)
                self.uc.reg_write(UC_ARM_REG_PC, self.resume_pc)
                start = self.resume_pc | 1
            else:
                raise RuntimeError("too many syscall restarts")
        except Exception as exc:
            raise SystemExit(f"Unicorn lifecycle fault at {self.reg(UC_ARM_REG_PC):#x}: {exc}") from exc
        if self.error:
            raise SystemExit(self.error)
        if not self.return_seen:
            raise SystemExit("module lifecycle failed to return")

    def lifecycle(self, entry_offset: int, on: bool) -> None:
        self.uc.reg_write(UC_ARM_REG_SP, MODULE_STACK + 0x8000)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
        self.uc.reg_write(UC_ARM_REG_R0, int(on))
        self.return_seen = False
        self.stop_pc = None
        self.run_until_return(MODULE_BASE + (entry_offset & ~1))

    def branch_call(self, preflight_ret: int, ordinal: int, *, port_ptr: int = PORT6_PTR,
                    slot_ptr: int = SLOT_BASE, mode_20: int = 0,
                    field_13c: int = 0x134A, state_174: int = 0x174B,
                    flag_11c: int = 0x11, flag_11d: int = 0x22,
                    port_word_8c: int = 0x10,
                    port_outputs: tuple[int, int] = (0x120A, 0x124B),
                    indices: tuple[int, int] = (0x1234ABCD, 0x5678EF01)) -> None:
        setup_objects(self, port_ptr, slot_ptr, mode_20, field_13c,
                      state_174, flag_11c, flag_11d, port_word_8c,
                      port_outputs, indices)
        sp = CALL_STACK + 0x7000
        stack = bytearray((ordinal * 19 + i * 11) & 0xFF for i in range(0x200))
        self.uc.mem_write(sp, bytes(stack))
        pre = {
            UC_ARM_REG_R0: preflight_ret & 0xFFFFFFFF,
            UC_ARM_REG_R1: 0xA1111111 + ordinal,
            UC_ARM_REG_R2: 0xA2222222 + ordinal,
            UC_ARM_REG_R3: 0xA3333333 + ordinal,
            UC_ARM_REG_R4: port_ptr & 0xFFFFFFFF,
            UC_ARM_REG_R5: slot_ptr & 0xFFFFFFFF,
            UC_ARM_REG_R6: 0xA6666666 + ordinal,
            UC_ARM_REG_R7: 0,
            UC_ARM_REG_R8: 0xA8888888 + ordinal,
            UC_ARM_REG_R9: 0xA9999999 + ordinal,
            UC_ARM_REG_R10: 0xAAAA1010 + ordinal,
            UC_ARM_REG_R11: 0xBBBB1111 + ordinal,
            UC_ARM_REG_R12: 0xCCCC1212 + ordinal,
            UC_ARM_REG_LR: 0x63330001,
        }
        cpsr_before = self.reg(UC_ARM_REG_CPSR)
        cpsr_before = (cpsr_before & ~0xF0000000) | 0xA0000000
        self.uc.reg_write(UC_ARM_REG_CPSR, cpsr_before)
        for reg, value in pre.items():
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.stop_pc = RESUME_PREFLIGHT0 if preflight_ret == 0 else RESUME_CONTINUE
        self.invalid_memory = None
        try:
            self.uc.emu_start(HOOK | 1, RETURN_SENTINEL, count=100_000)
        except Exception as exc:
            raise SystemExit(f"trampoline fault call={ordinal} at "
                             f"{self.reg(UC_ARM_REG_PC):#x}, memory={self.invalid_memory!r}: {exc}") from exc
        actual_pc = self.reg(UC_ARM_REG_PC) & ~1
        if actual_pc != self.stop_pc:
            raise SystemExit(f"preflight={preflight_ret} landed at {actual_pc:#x}, expected {self.stop_pc:#x}")
        for reg, expected in pre.items():
            if self.reg(reg) != expected:
                raise SystemExit(f"preflight={preflight_ret} call={ordinal}: register {reg} "
                                 f"changed {self.reg(reg):#x}!={expected:#x}")
        if self.reg(UC_ARM_REG_SP) != sp:
            raise SystemExit(f"preflight={preflight_ret} call={ordinal}: SP changed")
        if bytes(self.uc.mem_read(sp, len(stack))) != bytes(stack):
            raise SystemExit(f"preflight={preflight_ret} call={ordinal}: caller stack changed")
        cmp_nzcv = 0x60000000 if preflight_ret == 0 else 0x20000000
        flags_mask = 0xF80F0000
        expected_cpsr = (cpsr_before & ~0xF0000000) | cmp_nzcv
        if (self.reg(UC_ARM_REG_CPSR) & flags_mask) != (expected_cpsr & flags_mask):
            raise SystemExit(f"preflight={preflight_ret} call={ordinal}: APSR mismatch "
                             f"{self.reg(UC_ARM_REG_CPSR):#x}!={expected_cpsr:#x}")
        if self.invalid_memory is not None:
            raise SystemExit(f"preflight={preflight_ret} call={ordinal}: invalid dereference "
                             f"{self.invalid_memory!r}")


def setup_objects(sim: Simulator, port_ptr: int, slot_ptr: int, mode_20: int,
                  field_13c: int, state_174: int, flag_11c: int, flag_11d: int,
                  port_word_8c: int, port_outputs: tuple[int, int],
                  indices: tuple[int, int]) -> None:
    if ((port_ptr & 3) == 0 and 0x60000000 <= port_ptr <= 0x67FFFED8 and
            port_ptr in {PORT6_PTR, NON_PORT6_PTR}):
        sim.uc.mem_write(port_ptr + 0x20, struct.pack("<I", mode_20 & 0xFFFFFFFF))
        sim.uc.mem_write(port_ptr + 0x8C, struct.pack("<I", port_word_8c & 0xFFFFFFFF))
        packed_flags = (flag_11c & 0xFF) | ((flag_11d & 0xFF) << 8)
        sim.uc.mem_write(port_ptr + 0x11C, struct.pack("<I", packed_flags))
        sim.uc.mem_write(port_ptr + 0x120,
                         struct.pack("<II", *(v & 0xFFFFFFFF for v in port_outputs)))
        sim.uc.mem_write(port_ptr + 0x78, struct.pack("<I", indices[0] & 0xFFFFFFFF))
        sim.uc.mem_write(port_ptr + 0x80, struct.pack("<I", indices[1] & 0xFFFFFFFF))
    if ((slot_ptr & 3) == 0 and 0x60000000 <= slot_ptr <= 0x67FFFE88 and
            OBJECT_BASE <= slot_ptr < OBJECT_BASE + OBJECT_SIZE):
        sim.uc.mem_write(slot_ptr + 0x13C, struct.pack("<I", field_13c & 0xFFFFFFFF))
        sim.uc.mem_write(slot_ptr + 0x174, struct.pack("<I", state_174 & 0xFFFFFFFF))


def read_words(sim: Simulator, address: int, count: int) -> tuple[int, ...]:
    return struct.unpack(f"<{count}I", sim.uc.mem_read(address, count * 4))


def verify_on(sim: Simulator, on_entry: int, trampoline: bytes) -> int:
    sim.lifecycle(on_entry, True)
    raw = struct.unpack("<I", sim.uc.mem_read(HOOK, 4))[0]
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    decoded = list(md.disasm(struct.pack("<I", raw), HOOK))
    if len(decoded) != 1 or decoded[0].mnemonic.lower() != "b.w" or \
            (decoded[0].operands[0].imm & ~1) != TRAMP:
        raise SystemExit(f"ON hook target mismatch: {decoded!r}")
    if sim.hook_writes != [(HOOK, 4, raw)]:
        raise SystemExit(f"ON must issue one aligned hook store: {sim.hook_writes!r}")
    if bytes(sim.uc.mem_read(TRAMP, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback differs from module image")
    slack = WINDOW_SIZE - TRAMP_OFF - len(trampoline)
    if slack < TRAILING_SLACK or any(sim.uc.mem_read(TRAMP + len(trampoline), slack)):
        raise SystemExit("ON scratch slack is dirty or too short")
    if struct.unpack("<I", sim.uc.mem_read(WINDOW, 4))[0] != HEADER_MAGIC:
        raise SystemExit("ON scratch magic missing")
    log = bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")
    if "precheck=PASS hook_stock scratch_zero" not in log or \
            "armed=PASS self_contained_trampoline" not in log:
        raise SystemExit(f"ON log missing PASS records:\n{log}")
    print(f"Unicorn ON PASS: one aligned hook store, trampoline={len(trampoline)} B, "
          f"zero slack={slack:#x} B")
    return raw


def verify_call_matrix(firmware: bytes, code: bytes, on_entry: int,
                       trampoline: bytes) -> int:
    non_port = Simulator(firmware, code, trampoline)
    verify_on(non_port, on_entry, trampoline)
    non_port.branch_call(0, 1, port_ptr=NON_PORT6_PTR, slot_ptr=0)
    if read_words(non_port, WINDOW, 9) != (HEADER_MAGIC, 0, 1, 0, 0, 0, 0, 0, 0) or \
            any(read_words(non_port, WINDOW + SLOT_OFF, SLOT_WORDS)):
        raise SystemExit("non-Port-6 early exit changed a Port-6 counter or latch")
    print("Unicorn port filter PASS: non-Port-6 hit increments total_entries only; latch empty")

    passing = Simulator(firmware, code, trampoline)
    verify_on(passing, on_entry, trampoline)
    passing.branch_call(1, 2, mode_20=1, field_13c=0x134A)
    if read_words(passing, WINDOW, 9) != (HEADER_MAGIC, 0, 1, 1, 0, 0, 0, 1, 0) or \
            any(read_words(passing, WINDOW + SLOT_OFF, SLOT_WORDS)):
        raise SystemExit("Port-6 pass-through counters/latch mismatch")
    print("Unicorn Port-6 pass PASS: total_entries/p6_entries/p6_pass incremented; latch empty")

    early = Simulator(firmware, code, trampoline)
    verify_on(early, on_entry, trampoline)
    early.branch_call(1, 3, mode_20=1, field_13c=0x134A, state_174=5)
    if any(read_words(early, WINDOW + SLOT_OFF, SLOT_WORDS)):
        raise SystemExit("Port-6 pass-through unexpectedly consumed the latch")
    early.branch_call(0, 4, mode_20=1, field_13c=0, state_174=4)
    preflight_row = (1, 0, PORT6_PTR, SLOT_BASE, 1, 0, 4,
                     0x2211, 0x10, 0x120A, 0x124B, 0xABCDEF01)
    if read_words(early, WINDOW + SLOT_OFF, SLOT_WORDS) != preflight_row:
        raise SystemExit("Port-6 preflight-zero payload mismatch")
    first = preflight_row
    early.branch_call(1, 5, slot_ptr=0, mode_20=1)
    early.branch_call(1, 6, mode_20=1, field_13c=0, state_174=9)
    if read_words(early, WINDOW + SLOT_OFF, SLOT_WORDS) != first:
        raise SystemExit("later early exits overwrote first latch")
    expected_counts = (HEADER_MAGIC, 0, 4, 4, 1, 1, 1, 1, 2)
    if read_words(early, WINDOW, 9) != expected_counts:
        raise SystemExit(f"Port-6 counter/retention mismatch: {read_words(early, WINDOW, 9)!r}")
    print("Unicorn Port-6 matrix PASS: pass + all 3 early exits counted; first latch retained")

    null_slot = Simulator(firmware, code, trampoline)
    verify_on(null_slot, on_entry, trampoline)
    null_slot.branch_call(1, 7, slot_ptr=0, mode_20=1)
    null_row = (2, 1, PORT6_PTR, 0, 1, 0xFFFFFFFF, 0xFFFFFFFF,
                0x2211, 0x10, 0x120A, 0x124B, 0xABCDEF01)
    if read_words(null_slot, WINDOW + SLOT_OFF, SLOT_WORDS) != null_row or \
            read_words(null_slot, WINDOW, 9) != (HEADER_MAGIC, 0, 1, 1, 0, 1, 0, 0, 2):
        raise SystemExit("NULL-slot early-exit capture mismatch")
    print("Unicorn NULL-slot PASS: reason=2; slot fields sentinelized")

    zero_13c = Simulator(firmware, code, trampoline)
    verify_on(zero_13c, on_entry, trampoline)
    zero_13c.branch_call(1, 8, mode_20=1, field_13c=0, state_174=6)
    zero_row = (3, 1, PORT6_PTR, SLOT_BASE, 1, 0, 6,
                0x2211, 0x10, 0x120A, 0x124B, 0xABCDEF01)
    if read_words(zero_13c, WINDOW + SLOT_OFF, SLOT_WORDS) != zero_row or \
            read_words(zero_13c, WINDOW, 9) != (HEADER_MAGIC, 0, 1, 1, 0, 0, 1, 0, 2):
        raise SystemExit("zero-[slot+0x13c] early-exit capture mismatch")
    print("Unicorn zero-13c PASS: reason=3; slot state and port gate fields captured")

    for ordinal, slot_ptr in ((9, 0x68000000), (10, SLOT_BASE + 1)):
        invalid = Simulator(firmware, code, trampoline)
        verify_on(invalid, on_entry, trampoline)
        invalid.branch_call(0, ordinal, slot_ptr=slot_ptr, mode_20=1)
        row = read_words(invalid, WINDOW + SLOT_OFF, SLOT_WORDS)
        expected = (1, 0, PORT6_PTR, slot_ptr, 1, 0xFFFFFFFF, 0xFFFFFFFF,
                    0x2211, 0x10, 0x120A, 0x124B, 0xABCDEF01)
        if row != expected or invalid.invalid_memory is not None:
            raise SystemExit(f"invalid slot pointer case fault/mismatch: {row!r} != {expected!r}; "
                             f"{invalid.invalid_memory!r}")
    print("Unicorn pointer guard PASS: out-of-range and unaligned slot snapshots use sentinels")
    return 10


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def verify_lifecycle(firmware: bytes, code: bytes, on_entry: int,
                     trampoline: bytes) -> None:
    sim = Simulator(firmware, code, trampoline)
    branch = verify_on(sim, on_entry, trampoline)
    sim.branch_call(0, 1, mode_20=1, field_13c=0, state_174=4)
    sim.hook_writes.clear()
    sim.lifecycle(on_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK, 4))[0] != HOOK_STOCK:
        raise SystemExit("clean OFF did not restore stock hook")
    if sim.hook_writes != [(HOOK, 4, HOOK_STOCK)]:
        raise SystemExit(f"clean OFF hook stores mismatch: {sim.hook_writes!r}")
    if bytes(sim.uc.mem_read(WINDOW, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not clear scratch after drain")
    if sim.nanosleeps != [(0, 50_000_000)] * 2:
        raise SystemExit(f"clean OFF stability poll mismatch: {sim.nanosleeps!r}")
    log = log_text(sim)
    for required in ("drain_ok=PASS", "status=PASS stock_restored",
                     "wall_b1_port6_status_probe reason=0x00000001",
                     "wall_b1_port6_status_probe slot_field_13c=0x00000000",
                     "wall_b1_port6_status_probe slot_state_174=0x00000004",
                     "wall_b1_port6_status_probe flag_11c=0x00000011",
                     "wall_b1_port6_status_probe flag_11d=0x00000022",
                     "wall_b1_port6_status_probe port_word_8c=0x00000010",
                     "wall_b1_port6_status_probe port_flag_124=0x0000124b"):
        if required not in log:
            raise SystemExit(f"clean OFF log missing {required!r}:\n{log}")
    print("Unicorn clean OFF PASS: 3 stable reads, stock restored, counters/latch logged, scratch zeroed")

    timeout = Simulator(firmware, code, trampoline)
    branch = verify_on(timeout, on_entry, trampoline)
    timeout.rise_inflight_on_sleep = True
    timeout.lifecycle(on_entry, False)
    if struct.unpack("<I", timeout.uc.mem_read(HOOK, 4))[0] != HOOK_STOCK:
        raise SystemExit("timeout OFF did not restore stock hook")
    if timeout.hook_writes != [(HOOK, 4, branch), (HOOK, 4, HOOK_STOCK)]:
        raise SystemExit(f"timeout OFF hook writes mismatch: {timeout.hook_writes!r}")
    if len(timeout.nanosleeps) != 30 or any(x != (0, 50_000_000)
                                             for x in timeout.nanosleeps):
        raise SystemExit(f"timeout OFF did not stop at 30 x 50 ms: {len(timeout.nanosleeps)}")
    if struct.unpack("<I", timeout.uc.mem_read(WINDOW, 4))[0] != HEADER_MAGIC:
        raise SystemExit("timeout OFF erased scratch despite failed drain")
    log = log_text(timeout)
    for required in ("drain_ok=FAIL", "zero_window=SKIPPED_DRAIN_FAIL",
                     "status=FAIL stock_restored scratch_kept"):
        if required not in log:
            raise SystemExit(f"timeout OFF log missing {required!r}:\n{log}")
    print("Unicorn timeout OFF PASS: 30 polls / 1500 ms, stock restored, scratch retained")


def selftest(firmware_path: Path, module_path: Path,
             trampoline_path: Path) -> int:
    firmware = firmware_path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(f"firmware pin mismatch: {len(firmware)} B sha256={digest}")
    off = HOOK - FW_BASE
    if firmware[off:off + 4] != bytes.fromhex("00 f0 5d 81") or HOOK & 3:
        raise SystemExit("stock hook fixture/alignment mismatch")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    stock = list(md.disasm(firmware[off - 2:off + 4], HOOK - 2))
    if len(stock) != 2 or stock[0].mnemonic.lower() != "cmp" or \
            stock[0].op_str.lower().replace(" ", "") != "r0,#0" or \
            stock[1].mnemonic.lower() != "beq.w" or \
            (stock[1].operands[0].imm & ~1) != RESUME_PREFLIGHT0:
        raise SystemExit(f"stock CMP/BEQ fixture mismatch: {stock!r}")
    woff = WINDOW - FW_BASE
    if any(firmware[woff:woff + WINDOW_SIZE]):
        raise SystemExit("scratch fixture is not zero-filled")
    code, on_entry = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if not trampoline or len(trampoline) & 3 or len(trampoline) > TRAMP_CAP or \
            WINDOW_SIZE - TRAMP_OFF - len(trampoline) < TRAILING_SLACK:
        raise SystemExit(f"trampoline bounds invalid: {len(trampoline)} B")
    print(f"Firmware fixture PASS: sha256={digest}; hook={HOOK:#010x}; "
          f"scratch={WINDOW:#010x}..{WINDOW + WINDOW_SIZE - 1:#010x}")
    print("Stock branch PASS: cmp r0,#0; beq.w 0x63a37796; r4=port, r5=slot")
    print(f"Trampoline fixture PASS: {len(trampoline)} B; slots={SLOT_COUNT}x{SLOT_WORDS} words; "
          f"slack={WINDOW_SIZE - TRAMP_OFF - len(trampoline):#x} B")
    calls = verify_call_matrix(firmware, code, on_entry, trampoline)
    verify_lifecycle(firmware, code, on_entry, trampoline)
    print(f"WallB1Port6StatusProbe Unicorn selftest PASS ({calls} trampoline invocations)")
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
