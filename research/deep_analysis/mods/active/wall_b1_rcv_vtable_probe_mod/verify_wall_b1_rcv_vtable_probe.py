#!/usr/bin/env python3
"""Unicorn selftest for WallB1RcvVTableProbe.mod and its scratch trampoline."""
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
MODULE_PATH = ROOT / "WallB1RcvVTableProbe.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_rcv_vtable_probe_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW", "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"))
FW_BASE, FW_SIZE = 0x635C6000, 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK, HOOK_STOCK, RESUME = 0x63A34E08, 0x46074798, 0x63A34E0C
WINDOW, WINDOW_SIZE = 0x64695F00, 0x280
HEADER_MAGIC = 0x50565257
HEADER_SIZE, SLOT_OFF, SLOT_COUNT, SLOT_WORDS = 0x20, 0x20, 1, 10
SLOT_SIZE = SLOT_WORDS * 4
TRAMP_OFF, TRAILING_SLACK = SLOT_OFF + SLOT_COUNT * SLOT_SIZE, 0x20
TRAMP = WINDOW + TRAMP_OFF
TRAMP_CAP = WINDOW_SIZE - TRAMP_OFF - TRAILING_SLACK
MODULE_BASE, MODULE_STACK, CALL_STACK = 0x20000000, 0x0FE00000, 0x0FF00000
RETURN_SENTINEL, PAGE_SIZE = 0x2FFF0000, 0x1000
LOG_PATH = "/tmp_bt/wall_b1_rcv_vtable_probe.log"
OBJECT_BASE, OBJECT_SIZE = 0x61000000, 0x10000
R6_OBJ, R6_VT, R2_OBJ, R1_OBJ, R1_VT = (
    OBJECT_BASE + 0x1000, OBJECT_BASE + 0x2000, OBJECT_BASE + 0x3000,
    OBJECT_BASE + 0x4000, OBJECT_BASE + 0x5000)
SLOT_BASE, SLOT_STRIDE = OBJECT_BASE + 0x6000, 0x200
SLOT_PTRS = tuple(SLOT_BASE + i * SLOT_STRIDE for i in range(6))
CALLEE = OBJECT_BASE + 0x8000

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
            (0x444F4D53, 2, 0, b"Wall B1 RCV VTable Probe"):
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
        self.callee_entries: list[dict[int, int]] = []
        self.active_callee: int | None = None
        self.callee_return_cpsr: int | None = None
        self.callee_return_pc: int | None = None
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
        self.uc.mem_write(CALLEE, trampoline_callee(0x55))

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
        if self.watch_trampoline and canonical == self.active_callee:
            self.callee_entries.append({reg: self.reg(reg) for reg in REGS} |
                                       {UC_ARM_REG_SP: self.reg(UC_ARM_REG_SP)})
        if self.watch_trampoline and self.callee_return_pc == canonical:
            self.callee_return_cpsr = self.reg(UC_ARM_REG_CPSR)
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

    def trampoline_call(self, port: int, ret: int, ordinal: int, *,
                        r6: int = R6_OBJ, r1: int = R1_OBJ,
                        r2: int = R2_OBJ, r6_vtbl: int = R6_VT,
                        r1_vtbl: int = R1_VT,
                        slot_ptrs: tuple[int, ...] = SLOT_PTRS,
                        slot_states: tuple[int, ...] =
                        (0xA000, 0xA001, 0xA002, 0xA003, 0xA004, 0xA005)) -> None:
        setup_objects(self, port, r6, r1, r2, r6_vtbl, r1_vtbl,
                      slot_ptrs, slot_states)
        callee_va = CALLEE + ordinal * 0x100
        callee = trampoline_callee(ret)
        self.uc.mem_write(callee_va, callee)
        sp = CALL_STACK + 0x7000
        stack = bytes((ordinal * 23 + i * 7) & 0xFF for i in range(0x200))
        self.uc.mem_write(sp, stack)
        pre = {
            UC_ARM_REG_R0: (0xA0 + ordinal) & 0xFFFFFFFF,
            UC_ARM_REG_R1: r1,
            UC_ARM_REG_R2: r2,
            UC_ARM_REG_R3: callee_va | 1,
            UC_ARM_REG_R4: 0xA4444444,
            UC_ARM_REG_R5: 0xA5555555,
            UC_ARM_REG_R6: r6,
            UC_ARM_REG_R7: 0xA7777777,
            UC_ARM_REG_R8: 0xA8888888,
            UC_ARM_REG_R9: 0xA9999999,
            UC_ARM_REG_R10: 0xAAAA1010,
            UC_ARM_REG_R11: 0xBBBB1111,
            UC_ARM_REG_R12: 0xCCCC1212,
            UC_ARM_REG_LR: 0x63330001,
        }
        cpsr = self.reg(UC_ARM_REG_CPSR)
        self.uc.reg_write(UC_ARM_REG_CPSR,
                          (cpsr & ~0xF0000000) | 0xA0000000)
        for reg, value in pre.items():
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.callee_entries.clear()
        self.active_callee = callee_va
        self.callee_return_cpsr = None
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        ins = list(md.disasm(self.trampoline, TRAMP))
        call = next(i for i in ins if i.mnemonic.lower() == "blx" and
                    i.op_str.lower() == "r3")
        self.callee_return_pc = call.address + call.size
        self.watch_trampoline = True
        self.stop_pc = RESUME
        self.return_seen = False
        try:
            self.uc.emu_start(TRAMP | 1, RETURN_SENTINEL, count=100_000)
        except Exception as exc:
            raise SystemExit(f"trampoline Unicorn fault call={ordinal} at "
                             f"{self.reg(UC_ARM_REG_PC):#x}, memory={self.invalid_memory!r}: {exc}") from exc
        finally:
            self.watch_trampoline = False
        if (self.reg(UC_ARM_REG_PC) & ~1) != RESUME:
            raise SystemExit(f"call {ordinal} did not land at resume VA")
        if len(self.callee_entries) != 1:
            raise SystemExit(f"call {ordinal} stock BLX executed {len(self.callee_entries)} times")
        entry = self.callee_entries[0]
        for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                    UC_ARM_REG_R12, UC_ARM_REG_SP):
            if entry[reg] != (sp if reg == UC_ARM_REG_SP else pre[reg]):
                raise SystemExit(f"call {ordinal}: stock BLX input {reg} changed "
                                 f"{pre.get(reg, sp):#x}->{entry[reg]:#x}")
        if entry[UC_ARM_REG_LR] != (self.callee_return_pc | 1):
            raise SystemExit("stock BLX did not set a Thumb return address")
        expected_after = {
            UC_ARM_REG_R0: ret, UC_ARM_REG_R1: 0x31, UC_ARM_REG_R2: 0x42,
            UC_ARM_REG_R3: 0x53, UC_ARM_REG_R4: pre[UC_ARM_REG_R4],
            UC_ARM_REG_R5: pre[UC_ARM_REG_R5], UC_ARM_REG_R6: r6,
            UC_ARM_REG_R7: ret, UC_ARM_REG_R8: pre[UC_ARM_REG_R8],
            UC_ARM_REG_R9: pre[UC_ARM_REG_R9], UC_ARM_REG_R10: pre[UC_ARM_REG_R10],
            UC_ARM_REG_R11: pre[UC_ARM_REG_R11], UC_ARM_REG_R12: 0x31,
            UC_ARM_REG_LR: HOOK + 3,
        }
        for reg, expected in expected_after.items():
            if self.reg(reg) != expected:
                got = {r: self.reg(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                                UC_ARM_REG_R2, UC_ARM_REG_R3,
                                                UC_ARM_REG_R4, UC_ARM_REG_R5,
                                                UC_ARM_REG_R6, UC_ARM_REG_R7,
                                                UC_ARM_REG_R8, UC_ARM_REG_R9,
                                                UC_ARM_REG_R10, UC_ARM_REG_R11,
                                                UC_ARM_REG_R12, UC_ARM_REG_LR)}
                raise SystemExit(f"call {ordinal}: output register {reg} "
                                 f"{self.reg(reg):#x} != {expected:#x}; got={got!r}; "
                                 f"callee={self.callee_entries!r}")
        if self.reg(UC_ARM_REG_SP) != sp:
            raise SystemExit(f"call {ordinal}: SP changed")
        if bytes(self.uc.mem_read(sp, len(stack))) != stack:
            raise SystemExit(f"call {ordinal}: caller stack changed")
        if self.callee_return_cpsr is None:
            raise SystemExit(f"call {ordinal}: callee return flags were not observed")
        flags_mask = 0xF80F0000
        if (self.reg(UC_ARM_REG_CPSR) & flags_mask) != \
                (self.callee_return_cpsr & flags_mask):
            raise SystemExit(f"call {ordinal}: APSR changed across post instrumentation")


def trampoline_callee(ret: int) -> bytes:
    if not 0 <= ret <= 0xFF:
        raise ValueError("dummy return must fit MOVS immediate")
    # MOVS r0,#ret; MOVS r1,#0x31; MOVS r2,#0x42; MOVS r3,#0x53;
    # MOV ip,r1; BX lr. The code hook verifies the original BLX inputs.
    return struct.pack("<6H", 0x2000 | ret, 0x2131, 0x2242,
                       0x2353, 0x468C, 0x4770)


def setup_objects(sim: Simulator, port: int, r6: int, r1: int, r2: int,
                  r6_vtbl: int, r1_vtbl: int,
                  slot_ptrs: tuple[int, ...] = SLOT_PTRS,
                  slot_states: tuple[int, ...] =
                  (0xA000, 0xA001, 0xA002, 0xA003, 0xA004, 0xA005)) -> None:
    if r6 == R6_OBJ:
        sim.uc.mem_write(R6_OBJ, struct.pack("<I", r6_vtbl))
        sim.uc.mem_write(R6_OBJ + 0x88, struct.pack("<I", port & 0xFFFFFFFF))
        sim.uc.mem_write(R6_OBJ + 0x78, struct.pack("<I", 2))
        sim.uc.mem_write(R6_OBJ + 0x80, struct.pack("<I", 4))
        sim.uc.mem_write(R6_OBJ + 0x60, struct.pack("<6I", *slot_ptrs))
    for pointer, state in zip(slot_ptrs, slot_states):
        if (OBJECT_BASE <= pointer <= OBJECT_BASE + OBJECT_SIZE - 0x178 and
                pointer & 3 == 0):
            sim.uc.mem_write(pointer + 0x174, struct.pack("<I", state & 0xFFFFFFFF))
    if r6_vtbl == R6_VT:
        sim.uc.mem_write(R6_VT + 14 * 4, struct.pack("<I", 0x61112222))
    if r2 == R2_OBJ:
        sim.uc.mem_write(R2_OBJ + 4, struct.pack("<I", 0x61223344))
    if r1 == R1_OBJ:
        sim.uc.mem_write(R1_OBJ, struct.pack("<I", r1_vtbl))
    if r1_vtbl == R1_VT:
        sim.uc.mem_write(R1_VT, struct.pack("<I", 0x61334455))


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
    sim = Simulator(firmware, code, trampoline)
    verify_on(sim, on_entry, trampoline)
    ordinal = 0
    # Healthy and invalid-input calls must not claim the ret==0 latch.
    cases = [
        (4, 0x61, R6_OBJ, R1_OBJ, R2_OBJ, R6_VT, R1_VT),
        (0, 0x62, 0, R1_OBJ, R2_OBJ, R6_VT, R1_VT),
        (0, 0x63, R6_OBJ + 1, R1_OBJ, R2_OBJ, R6_VT, R1_VT),
        (0, 0x64, R6_OBJ, 0x68000000, 0x61003001, R6_VT, 0x61005001),
    ]
    for port, ret, r6, r1, r2, r6_vt, r1_vt in cases:
        ordinal += 1
        sim.trampoline_call(port, ret, ordinal, r6=r6, r1=r1, r2=r2,
                            r6_vtbl=r6_vt, r1_vtbl=r1_vt)
    ordinal += 1
    sim.trampoline_call(6, 0x65, ordinal)
    ordinal += 1
    sim.trampoline_call(9, 0x66, ordinal)
    if read_words(sim, WINDOW, 8)[6] != 0 or \
            read_words(sim, WINDOW + SLOT_OFF, SLOT_WORDS) != (0,) * SLOT_WORDS:
        raise SystemExit("healthy ret!=0 call consumed or wrote the latch slot")
    print("Unicorn healthy-no-latch PASS: port 6/9 calls counted, latch still empty")

    ret0_ptrs = (SLOT_PTRS[0], 0, SLOT_PTRS[2] + 1,
                 0x68001000, SLOT_PTRS[4], SLOT_PTRS[5])
    ret0_states = (0xB000, 0xB001, 0xB002, 0xB003, 0xB004, 0xB005)
    ordinal += 1
    sim.trampoline_call(6, 0, ordinal, slot_ptrs=ret0_ptrs,
                        slot_states=ret0_states)
    row = read_words(sim, WINDOW + SLOT_OFF, SLOT_WORDS)
    expected_row = (6, R6_OBJ, 2, 4, 0xB000, 0xFFFFFFFF,
                    0xFFFFFFFF, 0xFFFFFFFF, 0xB004, 0xB005)
    if row != expected_row:
        raise SystemExit(f"ret==0 slot snapshot mismatch: {row!r} != {expected_row!r}")
    if sim.invalid_memory is not None:
        raise SystemExit(f"ret==0 snapshot faulted on invalid slot pointer: {sim.invalid_memory!r}")
    print("Unicorn ret0 snapshot PASS: port/r6/indices and s0..s5 exact; "
          "NULL, unaligned and out-of-range slots become 0xffffffff")

    ordinal += 1
    sim.trampoline_call(9, 0, ordinal)
    if read_words(sim, WINDOW + SLOT_OFF, SLOT_WORDS) != expected_row:
        raise SystemExit("later ret==0 call overwrote the first ret==0 latch")
    counts = read_words(sim, WINDOW, 8)
    if counts != (HEADER_MAGIC, 0, 8, 2, 2, 2, 2, 0):
        raise SystemExit(f"atomic counters mismatch: {counts!r}")
    print("Unicorn counters PASS: total=8 p6=2 p9=2 ret0=2; first ret0 retained")

    # Any ret==0 qualifies; a nonmatching port is captured too.
    ret0 = Simulator(firmware, code, trampoline)
    verify_on(ret0, on_entry, trampoline)
    ret0.trampoline_call(4, 0, 1)
    row = read_words(ret0, WINDOW + SLOT_OFF, SLOT_WORDS)
    if row[0:4] != (4, R6_OBJ, 2, 4) or row[4:] != (0xA000, 0xA001,
            0xA002, 0xA003, 0xA004, 0xA005):
        raise SystemExit(f"nonmatching ret==0 did not capture the pool: {row!r}")
    invalid = Simulator(firmware, code, trampoline)
    verify_on(invalid, on_entry, trampoline)
    invalid.trampoline_call(6, 0, 1, r6=0)
    invalid_row = read_words(invalid, WINDOW + SLOT_OFF, SLOT_WORDS)
    expected_invalid = (0xFFFFFFFF, 0, 0xFFFFFFFF, 0xFFFFFFFF,
                        0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF,
                        0xFFFFFFFF, 0xFFFFFFFF)
    if invalid_row != expected_invalid or invalid.invalid_memory is not None:
        raise SystemExit(f"invalid r6 ret==0 snapshot mismatch/fault: {invalid_row!r} "
                         f"{invalid.invalid_memory!r}")
    print("Unicorn invalid-input PASS: ret==0 with NULL r6 latches sentinels without fault")
    return ordinal


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def verify_lifecycle(firmware: bytes, code: bytes, on_entry: int,
                     trampoline: bytes) -> None:
    sim = Simulator(firmware, code, trampoline)
    branch = verify_on(sim, on_entry, trampoline)
    sim.trampoline_call(6, 0, 1)
    sim.lifecycle(on_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK, 4))[0] != HOOK_STOCK:
        raise SystemExit("clean OFF did not restore stock hook")
    if sim.hook_writes != [(HOOK, 4, branch), (HOOK, 4, HOOK_STOCK)]:
        raise SystemExit(f"OFF hook writes mismatch: {sim.hook_writes!r}")
    if bytes(sim.uc.mem_read(WINDOW, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not clear scratch after drain")
    if sim.nanosleeps != [(0, 50_000_000)] * 2:
        raise SystemExit(f"clean OFF stability poll mismatch: {sim.nanosleeps!r}")
    log = log_text(sim)
    for required in ("drain_ok=PASS", "status=PASS stock_restored",
                     "wall_b1_rcv_vtable_probe port=0x00000006",
                     "wall_b1_rcv_vtable_probe acq_idx=0x00000002",
                     "wall_b1_rcv_vtable_probe proc_idx=0x00000004",
                     "wall_b1_rcv_vtable_probe s5=0x0000a005"):
        if required not in log:
            raise SystemExit(f"clean OFF log missing {required!r}:\n{log}")
    print("Unicorn clean OFF PASS: 3 stable reads, stock restored, scratch zeroed")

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
    if firmware[off:off + 4] != bytes.fromhex("98 47 07 46"):
        raise SystemExit("stock hook fixture mismatch")
    woff = WINDOW - FW_BASE
    if any(firmware[woff:woff + WINDOW_SIZE]):
        raise SystemExit("scratch fixture is not zero-filled")
    code, on_entry = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if not trampoline or len(trampoline) & 3 or len(trampoline) > TRAMP_CAP or \
            WINDOW_SIZE - TRAMP_OFF - len(trampoline) < TRAILING_SLACK:
        raise SystemExit(f"trampoline bounds invalid: {len(trampoline)} B")
    print(f"Firmware fixture PASS: sha256={digest}; scratch={WINDOW:#010x}.."
          f"{WINDOW + WINDOW_SIZE - 1:#010x}")
    print(f"Trampoline fixture PASS: {len(trampoline)} B; slot_count={SLOT_COUNT}; "
          f"slot_words={SLOT_WORDS}; ret0-only latch; "
          f"slack={WINDOW_SIZE - TRAMP_OFF - len(trampoline):#x} B")
    calls = verify_call_matrix(firmware, code, on_entry, trampoline)
    verify_lifecycle(firmware, code, on_entry, trampoline)
    print(f"WallB1RcvVTableProbe Unicorn selftest PASS ({calls} trampoline invocations)")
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
