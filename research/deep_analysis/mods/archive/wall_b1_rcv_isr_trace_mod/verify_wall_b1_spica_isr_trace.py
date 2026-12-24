#!/usr/bin/env python3
"""Unicorn verification for WallB1SpicaIsrTrace.mod and its ISR epilogue hook."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_ALL
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
    UC_ARM_REG_SP,
)

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
MODULE_PATH = WORKSPACE / "WallB1SpicaIsrTrace.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_spica_isr_trace_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW",
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin",
))

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x63A45340
HOOK_STOCK = 0xBD384628
HOOK_BYTES = bytes.fromhex("28 46 38 bd")
HOOK_PAGE = HOOK_VA & ~0xFFF
HOOK_PA_PAGE = (HOOK_VA - 0x60000000) & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_PAGE = WINDOW_VA & ~0xFFF
WINDOW_PA_PAGE = (WINDOW_VA - 0x60000000) & ~0xFFF
WINDOW_MAP_LEN = 0x2000
HEADER_MAGIC = 0x54495357
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_CAPACITY = 0x140
TRAILING_SLACK = 0x20
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
STRUCT_BASE = 0x64100000
STRUCT_R4 = STRUCT_BASE + 0x20
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_spica_isr_trace.log"
REGISTERS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
COUNTER_NAMES = ("cnt_ch0_ok", "cnt_ch0_err", "cnt_ch1_ok", "cnt_ch1_err")


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def words(data: bytes, count: int) -> tuple[int, ...]:
    return struct.unpack(f"<{count}I", data[:count * 4])


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def encode_bw(site: int, destination: int) -> int:
    delta = destination - (site + 4)
    if delta & 1 or not -(1 << 24) <= delta <= (1 << 24) - 2:
        raise SystemExit("B.W target out of range or unaligned")
    bits = delta & 0x01FFFFFF
    s, i1, i2 = (bits >> 24) & 1, (bits >> 23) & 1, (bits >> 22) & 1
    j1, j2 = (~(i1 ^ s)) & 1, (~(i2 ^ s)) & 1
    return (0xF000 | (s << 10) | ((bits >> 12) & 0x3FF)) | (
        (0x9000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x7FF)) << 16
    )


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header is shorter than 68 bytes")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw)
    code = raw[68:]
    if (magic, version, flags, name.split(b"\0", 1)[0]) != (
        0x444F4D53, 2, 0, b"Wall B1 Spica ISR Trace"
    ):
        raise SystemExit("SMOD identity mismatch")
    if code_size != len(code) or fnv1a(code) != checksum or bss or hooks or \
            on != off or not on & 1 or (on & ~1) >= code_size:
        raise SystemExit("SMOD checksum/BSS/lifecycle/hooks gate failed")
    print(
        f"SMOD fixture PASS: {len(raw)} B code={code_size} B FNV={checksum:#010x} "
        f"BSS=0 hooks=0 on=off={on:#x}"
    )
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
        self.hook_writes: list[tuple[int, int, int]] = []
        self.all_writes: list[tuple[int, int, int]] = []
        self.rise_total_calls_on_sleep = False
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._mem_write_hook)

        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(CALL_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)
        self.map(HOOK_PAGE, PAGE_SIZE)
        self.uc.mem_write(HOOK_PAGE, firmware[HOOK_PAGE - FW_BASE:HOOK_PAGE - FW_BASE + PAGE_SIZE])
        self.map(WINDOW_PAGE, WINDOW_MAP_LEN)
        self.uc.mem_write(
            WINDOW_PAGE,
            firmware[WINDOW_PAGE - FW_BASE:WINDOW_PAGE - FW_BASE + WINDOW_MAP_LEN],
        )
        self.map(STRUCT_BASE, PAGE_SIZE)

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
        for _ in range(512):
            b = self.uc.mem_read(address + len(out), 1)[0]
            if b == 0:
                return out.decode("ascii", errors="replace")
            out.append(b)
        raise RuntimeError("unterminated syscall path")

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
            elif path == LOG_PATH:
                self.logs.setdefault(path, bytearray())
            else:
                self.error = f"unexpected open path {path!r}"
                result = (-2) & 0xFFFFFFFF
                fd = result
            if result == 0:
                result = fd
        elif number == 4:  # write
            fd = r0
            if self.paths.get(fd) != LOG_PATH:
                self.error = f"write to unexpected fd/path {fd}/{self.paths.get(fd)!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[LOG_PATH].extend(self.uc.mem_read(r1, r2))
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
                address = WINDOW_VA + 4
                current = struct.unpack("<I", self.uc.mem_read(address, 4))[0]
                self.uc.mem_write(address, struct.pack("<I", current + 1))
        else:
            self.error = f"unexpected syscall {number} at {address:#010x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _mem_write_hook(self, _uc, _access, address, size, value, _user_data) -> None:
        item = (address, size, value & 0xFFFFFFFF)
        self.all_writes.append(item)
        if address == HOOK_VA:
            self.hook_writes.append(item)

    def _code_hook(self, uc: Uc, address: int, size: int, _user_data) -> None:
        canonical = address & ~1
        if canonical == RETURN_SENTINEL:
            self.return_seen = True
            uc.emu_stop()
            return
        if size == 2 and struct.unpack("<H", uc.mem_read(canonical, 2))[0] & 0xFF00 == 0xDF00:
            self.resume_cpsr = self.reg(UC_ARM_REG_CPSR)
            self.syscall(canonical)
            self.resume_pc = canonical + 2
            uc.emu_stop()

    def run_until_return(self, entry: int, *, count: int = 2_000_000) -> None:
        start = entry | 1
        self.return_seen = False
        try:
            for _ in range(2048):
                self.resume_pc = None
                self.resume_cpsr = None
                self.uc.emu_start(start, RETURN_SENTINEL, count=count)
                if self.return_seen or (self.reg(UC_ARM_REG_PC) & ~1) == RETURN_SENTINEL:
                    self.return_seen = True
                    break
                if self.resume_pc is None or self.resume_cpsr is None:
                    raise RuntimeError(f"stopped without syscall/return at {self.reg(UC_ARM_REG_PC):#x}")
                self.uc.reg_write(UC_ARM_REG_CPSR, self.resume_cpsr)
                start = self.resume_pc | 1
            else:
                raise RuntimeError("too many syscall restarts")
        except Exception as exc:
            raise SystemExit(f"Unicorn fault at PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}") from exc
        if self.error:
            raise SystemExit(self.error)

    def lifecycle(self, entry_offset: int, on: bool) -> None:
        self.uc.reg_write(UC_ARM_REG_SP, MODULE_STACK + 0x8000)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
        self.uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
        self.run_until_return(MODULE_BASE + (entry_offset & ~1))
        if not self.return_seen:
            raise SystemExit("module lifecycle failed to return")

    def prepare_struct(self, channel: int) -> tuple[int, int]:
        mmio = 0xF3810000 if channel == 0 else 0xF3910000
        data = bytearray(0x60)
        struct.pack_into("<I", data, 0x2C, mmio)
        data[0x48] = channel
        data[0x47] = 0xA0 + channel
        data[0x46] = 0x50 + channel
        struct.pack_into("<H", data, 0x24, 0x1230 + channel)
        struct.pack_into("<H", data, 0x4C, 0xCA00 + channel)
        struct.pack_into("<H", data, 0x50, 0xBE00 + channel)
        self.uc.mem_write(STRUCT_R4, bytes(data))
        return mmio, STRUCT_R4

    def hook_call(self, channel: int | None, status: int, ordinal: int) -> tuple[int, ...]:
        if channel is None:
            r4 = 0
            mmio = 0
        else:
            mmio, r4 = self.prepare_struct(channel)

        sp = CALL_STACK + 0x7000
        initial_stack = bytes((ordinal * 29 + i * 7) & 0xFF for i in range(0x100))
        saved = (0x30000000 | ordinal, 0x41000000 | ordinal,
                 0x52000000 | ordinal, RETURN_SENTINEL | 1)
        mutable = bytearray(initial_stack)
        struct.pack_into("<4I", mutable, 0, *saved)
        self.uc.mem_write(sp, bytes(mutable))
        inputs = {
            UC_ARM_REG_R0: 0x10000000 | ordinal,
            UC_ARM_REG_R1: 0x11000000 | ordinal,
            UC_ARM_REG_R2: 0x12000000 | ordinal,
            UC_ARM_REG_R3: 0x13000000 | ordinal,
            UC_ARM_REG_R4: r4,
            UC_ARM_REG_R5: status & 0xFFFFFFFF,
            UC_ARM_REG_R6: 0x16000000 | ordinal,
            UC_ARM_REG_R7: 0x17000000 | ordinal,
            UC_ARM_REG_R8: 0x18000000 | ordinal,
            UC_ARM_REG_R9: 0x19000000 | ordinal,
            UC_ARM_REG_R10: 0x1A000000 | ordinal,
            UC_ARM_REG_R11: 0x1B000000 | ordinal,
            UC_ARM_REG_R12: 0x1C000000 | ordinal,
            UC_ARM_REG_LR: 0x1D000001,
        }
        for reg, value in inputs.items():
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        apsr_mask = 0xF8000000  # N, Z, C, V, Q
        expected_apsr = 0xB8000000
        entry_cpsr = self.reg(UC_ARM_REG_CPSR)
        self.uc.reg_write(UC_ARM_REG_CPSR,
                          (entry_cpsr & ~apsr_mask) | expected_apsr)
        self.return_seen = False
        try:
            self.uc.emu_start(HOOK_VA | 1, RETURN_SENTINEL, count=100_000)
        except Exception as exc:
            pc = self.reg(UC_ARM_REG_PC)
            raise SystemExit(
                f"hook Unicorn fault call={ordinal} channel={channel} status={status:#x} "
                f"PC={pc:#010x}: {exc}"
            ) from exc
        if not self.return_seen and (self.reg(UC_ARM_REG_PC) & ~1) != RETURN_SENTINEL:
            raise SystemExit(f"hook call {ordinal} did not reach return sentinel")
        expected_r0 = status & 0xFFFFFFFF
        if self.reg(UC_ARM_REG_R0) != expected_r0:
            raise SystemExit(f"r0 result mismatch call {ordinal}: {self.reg(UC_ARM_REG_R0):#x} != {expected_r0:#x}")
        for register in (UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5):
            index = {UC_ARM_REG_R3: 0, UC_ARM_REG_R4: 1, UC_ARM_REG_R5: 2}[register]
            if self.reg(register) != saved[index]:
                raise SystemExit(f"pop restore mismatch call={ordinal} register={register}")
        for register in (UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R6,
                         UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                         UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
                         UC_ARM_REG_LR):
            if self.reg(register) != inputs[register]:
                raise SystemExit(f"scratch register restore mismatch call={ordinal} register={register}")
        if self.reg(UC_ARM_REG_SP) != sp + 16:
            raise SystemExit(f"stack pointer mismatch call={ordinal}: {self.reg(UC_ARM_REG_SP):#x}")
        if self.reg(UC_ARM_REG_CPSR) & apsr_mask != expected_apsr:
            raise SystemExit(
                f"APSR flags changed call={ordinal}: "
                f"{self.reg(UC_ARM_REG_CPSR) & apsr_mask:#010x} != {expected_apsr:#010x}"
            )
        if bytes(self.uc.mem_read(sp, len(mutable))) != bytes(mutable):
            raise SystemExit(f"caller stack changed call={ordinal}")
        if 0xF3810000 >> 12 in self.mapped or 0xF3910000 >> 12 in self.mapped:
            raise SystemExit("simulator unexpectedly mapped a Spica MMIO page")
        return make_expected_tuple(channel, status & 0xFFFFFFFF, ordinal, mmio)


def make_expected_tuple(channel: int | None, status: int, call_idx: int,
                        mmio: int) -> tuple[int, ...]:
    if channel is None:
        return (call_idx, 0, status, 0, 0, 0, 0, 0)
    flags = (0xA0 + channel) << 24 | (0x50 + channel) << 16 | (0x1230 + channel)
    packed_mmio_channel = (mmio & 0xFFFF0000) | channel
    subidx = (0xCA00 + channel) << 16 | (0xBE00 + channel)
    return (call_idx, packed_mmio_channel, status, flags, 1, 0, 0, subidx)


def read_header(sim: Simulator) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA, 0x20)), 8)


def read_tuple(sim: Simulator, slot: int, *, ring: bool = False) -> tuple[int, ...]:
    base = WINDOW_VA + (0xA0 if ring else 0x20) + slot * 0x20
    return words(bytes(sim.uc.mem_read(base, 0x20)), 8)


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def check_firmware_and_module(firmware_path: Path, module_path: Path,
                              trampoline_path: Path) -> tuple[bytes, bytes, bytes, int, int]:
    firmware = firmware_path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(f"firmware identity mismatch: {len(firmware)} B {digest}")
    stock = firmware[HOOK_VA - FW_BASE:HOOK_VA - FW_BASE + 4]
    if stock != HOOK_BYTES or struct.unpack("<I", stock)[0] != HOOK_STOCK:
        raise SystemExit(f"firmware hook mismatch: {stock.hex()}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    before = list(md.disasm(stock, HOOK_VA))
    if [(i.mnemonic.lower(), i.op_str.lower().replace(" ", "")) for i in before] != [
        ("mov", "r0,r5"), ("pop", "{r3,r4,r5,pc}")
    ]:
        raise SystemExit(f"stock hook disassembly failed: {[(i.mnemonic, i.op_str) for i in before]}")
    print(f"Firmware SHA/hook PASS: {len(firmware)} B sha256={digest}")
    print("Capstone before patch: 0x63a45340 mov r0, r5; 0x63a45342 pop {r3, r4, r5, pc}")

    code, on, off = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if len(trampoline) != TRAMP_CAPACITY or len(trampoline) & 3:
        raise SystemExit(f"trampoline length is {len(trampoline)}, expected 0x140")
    after = list(md.disasm(struct.pack("<I", encode_bw(HOOK_VA, TRAMP_VA)), HOOK_VA))
    if len(after) != 1 or after[0].mnemonic.lower() != "b.w" or \
            after[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit("Capstone post-patch branch target mismatch")
    dis = list(md.disasm(trampoline, TRAMP_VA))
    if sum(i.size for i in dis) != len(trampoline) or \
            [(i.mnemonic.lower(), i.op_str.lower().replace(" ", "")) for i in dis[-2:]] != [
                ("mov", "r0,r5"), ("pop", "{r3,r4,r5,pc}")
            ]:
        raise SystemExit("trampoline disassembly/stock terminal epilogue mismatch")
    if any(i.mnemonic.lower().split(".", 1)[0] in {"bl", "blx", "svc"} for i in dis):
        raise SystemExit("trampoline contains a call/syscall")
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    allowed_bases = {"r4", "r9", "r10", "r11", "r12", "sp"}
    allowed_offsets = {0x2C, 0x48, 0x47, 0x46, 0x24, 0x4C, 0x50}
    for insn in dis:
        for op in insn.operands:
            if op.type == 3:
                base = aliases.get(insn.reg_name(op.mem.base).lower(), insn.reg_name(op.mem.base).lower())
                if base not in allowed_bases or base == "r4" and op.mem.disp not in allowed_offsets:
                    raise SystemExit(f"forbidden trampoline memory access at {insn.address:#x}: {insn.op_str}")
    print(
        f"Capstone after patch: B.W 0x63a45340 -> {TRAMP_VA:#010x}; "
        f"trampoline={len(trampoline)} B ends mov r0,r5; pop {{r3,r4,r5,pc}}"
    )
    return firmware, code, trampoline, on, off


def check_hook_matrix(sim: Simulator) -> list[tuple[int, ...]]:
    cases: list[tuple[int | None, int]] = [
        (0, 0x00000001), (0, 0xFFFFFFFF),
        (1, 0x00000001), (1, 0xFFFFFFFF), (None, 0xFFFFFFFF),
    ]
    cases += [(ch, status) for _ in range(2) for ch, status in (
        (0, 1), (0, 0xFFFFFFFF), (1, 1), (1, 0xFFFFFFFF)
    )]
    expected: list[tuple[int, ...]] = []
    for ordinal, (channel, status) in enumerate(cases):
        record = sim.hook_call(channel, status, 0x100 + ordinal)
        # The call ordinal stored by the trampoline is the pre-increment total_calls.
        record = (ordinal, *record[1:])
        expected.append(record)
        if read_header(sim)[1] != ordinal + 1:
            raise SystemExit(f"total_calls mismatch after hook call {ordinal}: {read_header(sim)!r}")
        if read_tuple(sim, ordinal) != record and ordinal < 4:
            raise SystemExit(f"latch tuple mismatch call={ordinal}: {read_tuple(sim, ordinal)!r} != {record!r}")

    header = read_header(sim)
    wanted = (HEADER_MAGIC, 13, 3, 3, 3, 3, 4, 13)
    if header != wanted:
        raise SystemExit(f"header counters/latch/ring mismatch: {header!r} != {wanted!r}")
    for slot in range(4):
        if read_tuple(sim, slot) != expected[slot]:
            raise SystemExit(f"write-once latch slot {slot} changed: {read_tuple(sim, slot)!r}")
    last_four = expected[-4:]
    by_slot = {idx & 3: row for idx, row in enumerate(expected[-4:], start=9)}
    for slot, record in by_slot.items():
        if read_tuple(sim, slot, ring=True) != record:
            raise SystemExit(f"rolling ring wrap slot {slot} mismatch: {read_tuple(sim, slot, ring=True)!r}")
    if expected[4] != (4, 0, 0xFFFFFFFF, 0, 0, 0, 0, 0):
        raise SystemExit(f"r4 null-guard record mismatch: {expected[4]!r}")
    print("Unicorn matrix PASS: ch=0/1 x r5=1/-1; r4=0 guard; exact r0, popped regs, SP, and APSR flags")
    print(f"Unicorn counters PASS: header={header!r}; first-four latch saturated at 4")
    print(f"Unicorn ring PASS: wrapped last four records {last_four!r}")
    return expected


def check_lifecycle(firmware: bytes, code: bytes, trampoline: bytes,
                    on_entry: int, off_entry: int) -> None:
    sim = Simulator(firmware, code)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("ON fixture hook is not stock")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("ON fixture scratch is not zero")
    sim.lifecycle(on_entry, True)
    expected_branch = encode_bw(HOOK_VA, TRAMP_VA)
    live_branch = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if live_branch != expected_branch or sim.hook_writes != [(HOOK_VA, 4, expected_branch)]:
        raise SystemExit(f"ON must use one aligned hook word store: {sim.hook_writes!r}")
    if sim.mmap_calls != [(HOOK_PA_PAGE, PAGE_SIZE, 10), (WINDOW_PA_PAGE, WINDOW_MAP_LEN, 10)]:
        raise SystemExit(f"unexpected /dev/mem mappings: {sim.mmap_calls!r}")
    if read_header(sim) != (HEADER_MAGIC, 0, 0, 0, 0, 0, 0, 0):
        raise SystemExit(f"ON header mismatch: {read_header(sim)!r}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback mismatch")
    if any(sim.uc.mem_read(TRAMP_VA + len(trampoline), WINDOW_SIZE - TRAMP_OFF - len(trampoline))):
        raise SystemExit("ON trampoline slack is nonzero")
    on_log = log_text(sim)
    for token in ("precheck=PASS stock_hook zero_0x280", "armed=PASS telemetry_only", "trampoline_bytes="):
        if token not in on_log:
            raise SystemExit(f"ON log lacks {token!r}:\n{on_log}")
    print(f"Unicorn ON PASS: branch={live_branch:#010x}; one 32-bit store + DMB; exact 0x280 map/readback")

    check_hook_matrix(sim)
    sim.hook_writes.clear()
    sim.lifecycle(off_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK or \
            sim.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"clean OFF stock hook restore mismatch: {sim.hook_writes!r}")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"clean OFF poll schedule mismatch: {sim.nanosleeps!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not zero all 0x280 bytes")
    clean_log = log_text(sim)
    for token in (
        "off_before=", "off_hook_live_raw=", "off_hook_after=0xbd384628",
        "drain_polls=0x00000002", "drain_first=0x0000000d", "drain_final=0x0000000d",
        "trampoline_readback=PASS", "unused_slack=PASS", "first4_latch index=",
        "rolling_ring index=", "header_magic=PASS", "drain_ok=PASS",
        "status=PASS stock_restored",
    ):
        if token not in clean_log:
            raise SystemExit(f"clean OFF log lacks {token!r}:\n{clean_log}")
    print("Unicorn clean OFF PASS: live readback, two 50 ms equal polls, full reads, guarded zero")

    timeout = Simulator(firmware, code)
    timeout.lifecycle(on_entry, True)
    timeout.hook_call(1, 0xFFFFFFFF, 0x222)
    timeout.hook_writes.clear()
    timeout.rise_total_calls_on_sleep = True
    timeout.lifecycle(off_entry, False)
    if struct.unpack("<I", timeout.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK or \
            timeout.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit("timeout OFF did not restore stock hook with one word store")
    if len(timeout.nanosleeps) != 30 or any(x != (0, 50_000_000) for x in timeout.nanosleeps):
        raise SystemExit(f"timeout OFF did not stop at 30 x 50 ms: {timeout.nanosleeps!r}")
    retained = bytes(timeout.uc.mem_read(WINDOW_VA, WINDOW_SIZE))
    if retained == bytes(WINDOW_SIZE) or \
            bytes(timeout.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("timeout OFF erased diagnostics/trampoline")
    timeout_log = log_text(timeout)
    for token in (
        "drain_polls=0x0000001e", "drain_first=0x00000001",
        "drain_final=0x0000001f", "drain_ok=FAIL",
        "zero_window=SKIPPED_DRAIN_FAIL",
        "status=FAIL stock_restored diagnostics_failed",
    ):
        if token not in timeout_log:
            raise SystemExit(f"timeout OFF log lacks {token!r}:\n{timeout_log}")
    print("Unicorn timeout OFF PASS: 30 x 50 ms / 1500 ms, stock restored, scratch retained")

    already = Simulator(firmware, code)
    already.lifecycle(off_entry, False)
    already_log = log_text(already)
    if "status=PASS already_stock" not in already_log or \
            bytes(already.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("already-stock OFF reload path failed")
    print("Unicorn already-stock OFF PASS: reload path reports status=PASS already_stock")


def selftest(firmware_path: Path, module_path: Path, trampoline_path: Path) -> int:
    firmware, code, trampoline, on, off = check_firmware_and_module(
        firmware_path, module_path, trampoline_path
    )
    check_lifecycle(firmware, code, trampoline, on, off)
    print("WallB1SpicaIsrTrace Unicorn selftest PASS")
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
