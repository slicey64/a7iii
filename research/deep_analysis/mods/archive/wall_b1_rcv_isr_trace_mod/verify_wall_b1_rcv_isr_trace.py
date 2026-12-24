#!/usr/bin/env python3
"""Unicorn verification for WallB1RcvIsrTrace.mod and its RCV ISR hook."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_ALL
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
    UC_ARM_REG_SP,
)

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
MODULE_PATH = WORKSPACE / "WallB1RcvIsrTrace.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_rcv_isr_trace_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW",
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin",
))

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x63A374D8
HOOK_STOCK = 0x815DF000
HOOK_BYTES = bytes.fromhex("00 f0 5d 81")
FALLTHROUGH_VA = 0x63A374DC
TAKEN_VA = 0x63A37796
HOOK_PAGE = HOOK_VA & ~0xFFF
HOOK_PA_PAGE = (HOOK_VA - 0x60000000) & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_END = WINDOW_VA + WINDOW_SIZE
WINDOW_PAGE = WINDOW_VA & ~0xFFF
WINDOW_PA_PAGE = (WINDOW_VA - 0x60000000) & ~0xFFF
WINDOW_MAP_LEN = 0x2000
HEADER_MAGIC = 0x54524257
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_CAPACITY = 0x140
TRAILING_SLACK = 0x20
ROUTE_YUV = (0x64696300, 0x64696500)
P0_ADDR = 0x641EF4F4
P1_ADDR = 0x641EF500
STATE_ADDR = 0x64653A78
DRAM_BASE = 0x63000000
DRAM_END = 0x68000000
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_rcv_isr_trace.log"
REGISTERS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
REGISTER_NAMES = tuple(f"r{i}" for i in range(13)) + ("lr",)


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


def pointer_valid(pointer: int, extent: int) -> bool:
    return pointer != 0 and not (pointer & 3) and DRAM_BASE <= pointer and \
        pointer + extent <= DRAM_END


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header is shorter than 68 bytes")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw)
    code = raw[68:]
    if (magic, version, flags, name.split(b"\0", 1)[0]) != (
        0x444F4D53, 2, 0, b"Wall B1 RCV ISR Trace"
    ):
        raise SystemExit("SMOD identity mismatch")
    if code_size != len(code) or fnv1a(code) != checksum or bss or hooks or \
            on != off or not on & 1 or (on & ~1) >= code_size:
        raise SystemExit("SMOD checksum/BSS/lifecycle/hooks gate failed")
    print(
        f"SMOD fixture PASS: {len(raw)} B code={code_size} B FNV={checksum:#010x} "
        f"BSS=0 hooks=0 on=off={on:#x} flags={flags:#x}"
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
        self.reads: list[tuple[int, int]] = []
        self.rise_total_calls_on_sleep = False
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.trace_target: int | None = None
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)
        self.uc.hook_add(UC_HOOK_MEM_READ, self._mem_read_hook)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._mem_write_hook)

        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(CALL_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)
        self.map(HOOK_PAGE, PAGE_SIZE)
        self.uc.mem_write(
            HOOK_PAGE,
            firmware[HOOK_PAGE - FW_BASE:HOOK_PAGE - FW_BASE + PAGE_SIZE],
        )
        self.map(WINDOW_PAGE, WINDOW_MAP_LEN)
        self.uc.mem_write(
            WINDOW_PAGE,
            firmware[WINDOW_PAGE - FW_BASE:WINDOW_PAGE - FW_BASE + WINDOW_MAP_LEN],
        )
        self.map(P0_ADDR & ~0xFFF, PAGE_SIZE)
        self.map(STATE_ADDR & ~0xFFF, PAGE_SIZE)
        self.uc.mem_write(P0_ADDR & ~0xFFF, bytes(PAGE_SIZE))
        self.uc.mem_write(STATE_ADDR & ~0xFFF, bytes(PAGE_SIZE))
        self.uc.mem_write(STATE_ADDR, struct.pack("<I", 0x3456789A))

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
            byte = self.uc.mem_read(address + len(out), 1)[0]
            if byte == 0:
                return out.decode("ascii", errors="replace")
            out.append(byte)
        raise RuntimeError("unterminated syscall path")

    def syscall(self, address: int) -> None:
        number = self.reg(UC_ARM_REG_R7)
        r0, r1, r2 = (self.reg(UC_ARM_REG_R0), self.reg(UC_ARM_REG_R1),
                      self.reg(UC_ARM_REG_R2))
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
            if self.paths.get(r0) != LOG_PATH:
                self.error = f"write to unexpected fd/path {r0}/{self.paths.get(r0)!r}"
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
                addr = WINDOW_VA + 4
                current = struct.unpack("<I", self.uc.mem_read(addr, 4))[0]
                self.uc.mem_write(addr, struct.pack("<I", current + 1))
        else:
            self.error = f"unexpected syscall {number} at {address:#010x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _mem_read_hook(self, _uc, _access, address, size, _value, _user_data) -> None:
        self.reads.append((address, size))

    def _mem_write_hook(self, _uc, _access, address, size, value, _user_data) -> None:
        item = (address, size, value & 0xFFFFFFFF)
        self.all_writes.append(item)
        if address == HOOK_VA:
            self.hook_writes.append(item)

    def _code_hook(self, uc: Uc, address: int, size: int, _user_data) -> None:
        canonical = address & ~1
        if canonical in (FALLTHROUGH_VA, TAKEN_VA):
            self.trace_target = canonical
            uc.emu_stop()
            return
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

    def prepare_object(self, pointer: int, *, unit_width: int = 0x1234,
                       byte_88: int = 0x78, byte_8c: int = 0x56,
                       word_20: int = 1, flags_11c: int = 0x00000201) -> None:
        data = bytearray(0x120)
        struct.pack_into("<I", data, 0x2C, 0xF3817014)  # poison pointer; never dereferenced
        struct.pack_into("<H", data, 0x80, unit_width)
        data[0x88] = byte_88
        data[0x8C] = byte_8c
        struct.pack_into("<I", data, 0x20, word_20)
        struct.pack_into("<I", data, 0x11C, flags_11c)
        self.map(pointer, len(data))
        self.uc.mem_write(pointer, bytes(data))

    def prepare_descriptor(self, pointer: int, *, value_174: int = 0x0ABC,
                           value_13c: int = 0x4567) -> None:
        data = bytearray(0x178)
        struct.pack_into("<H", data, 0x174, value_174)
        struct.pack_into("<H", data, 0x13C, value_13c)
        self.map(pointer, len(data))
        self.uc.mem_write(pointer, bytes(data))

    def set_p0_p1(self, p0: int, p1: int) -> None:
        self.uc.mem_write(P0_ADDR, struct.pack("<H", p0 & 0xFFFF))
        self.uc.mem_write(P1_ADDR, struct.pack("<H", p1 & 0xFFFF))

    def hook_call(self, *, r0: int, r4: int, r5: int, p0: int, p1: int,
                  ordinal: int, r4_fields: dict | None = None,
                  r5_fields: dict | None = None) -> tuple[int, tuple[int, ...]]:
        if r4_fields is not None:
            self.prepare_object(r4, **r4_fields)
        if r5_fields is not None:
            self.prepare_descriptor(r5, **r5_fields)
        self.set_p0_p1(p0, p1)
        call_idx = read_header(self)[1]
        ring_slot = read_header(self)[7] & 3

        sp = CALL_STACK + 0x7000
        stack = bytes((ordinal * 17 + i * 13) & 0xFF for i in range(0x100))
        self.uc.mem_write(sp, stack)
        inputs = {
            UC_ARM_REG_R0: r0 & 0xFFFFFFFF,
            UC_ARM_REG_R1: 0x11000000 | ordinal,
            UC_ARM_REG_R2: 0x22000000 | ordinal,
            UC_ARM_REG_R3: 0x33000000 | ordinal,
            UC_ARM_REG_R4: r4 & 0xFFFFFFFF,
            UC_ARM_REG_R5: r5 & 0xFFFFFFFF,
            UC_ARM_REG_R6: 0x66000000 | ordinal,
            UC_ARM_REG_R7: 0x77000000 | ordinal,
            UC_ARM_REG_R8: 0x88000000 | ordinal,
            UC_ARM_REG_R9: 0x99000000 | ordinal,
            UC_ARM_REG_R10: 0xAA000000 | ordinal,
            UC_ARM_REG_R11: 0xBB000000 | ordinal,
            UC_ARM_REG_R12: 0xCC000000 | ordinal,
            UC_ARM_REG_LR: 0xDD000001 | ordinal,
        }
        for register, value in inputs.items():
            self.uc.reg_write(register, value)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        apsr_mask = 0xF8000000
        input_apsr = 0xA8000000  # distinct NZCV, Q set
        cpsr = self.reg(UC_ARM_REG_CPSR)
        self.uc.reg_write(UC_ARM_REG_CPSR, (cpsr & ~apsr_mask) | input_apsr)
        stack_before = bytes(self.uc.mem_read(sp, len(stack)))
        read_start = len(self.reads)
        write_start = len(self.all_writes)
        self.trace_target = None
        try:
            self.uc.emu_start(HOOK_VA | 1, RETURN_SENTINEL, count=200_000)
        except Exception as exc:
            pc = self.reg(UC_ARM_REG_PC)
            raise SystemExit(
                f"hook Unicorn fault call={ordinal} r0={r0:#x} r4={r4:#x} r5={r5:#x} "
                f"PC={pc:#010x}: {exc}"
            ) from exc
        if self.trace_target is None:
            raise SystemExit(f"hook call {ordinal} did not reach either stock branch target")
        expected_target = TAKEN_VA if (r0 & 0xFFFFFFFF) == 0 else FALLTHROUGH_VA
        if self.trace_target != expected_target:
            raise SystemExit(
                f"stock branch mismatch call={ordinal}: {self.trace_target:#x} != {expected_target:#x}"
            )
        for index, register in enumerate(REGISTERS):
            actual = self.reg(register)
            expected = inputs[register]
            if actual != expected:
                raise SystemExit(
                    f"entry register restore mismatch call={ordinal} {REGISTER_NAMES[index]} "
                    f"{actual:#010x} != {expected:#010x}"
                )
        if self.reg(UC_ARM_REG_SP) != sp:
            raise SystemExit(f"SP changed call={ordinal}: {self.reg(UC_ARM_REG_SP):#x} != {sp:#x}")
        if bytes(self.uc.mem_read(sp, len(stack))) != stack_before:
            raise SystemExit(f"caller stack changed call={ordinal}")
        r0u = r0 & 0xFFFFFFFF
        final_flags = ((r0u >> 31) << 31) | ((1 if r0u == 0 else 0) << 30) | (1 << 29) | 0x08000000
        if self.reg(UC_ARM_REG_CPSR) & apsr_mask != final_flags:
            raise SystemExit(
                f"CMP/APSR replay mismatch call={ordinal}: "
                f"{self.reg(UC_ARM_REG_CPSR) & apsr_mask:#010x} != {final_flags:#010x}"
            )

        new_reads = self.reads[read_start:]
        if any(0xF3810000 <= address < 0xF3820000 or
               0xF3910000 <= address < 0xF3920000 for address, _ in new_reads):
            raise SystemExit("trampoline performed a forbidden Spica MMIO read")
        allowed_r4_reads = {
            (r4 + 0x80, 2), (r4 + 0x8C, 1), (r4 + 0x88, 1),
            (r4 + 0x20, 4), (r4 + 0x11C, 4),
        }
        allowed_r5_reads = {(r5 + 0x174, 2), (r5 + 0x13C, 2)}
        r4_reads = {(a, n) for a, n in new_reads if r4 <= a < r4 + 0x120}
        r5_reads = {(a, n) for a, n in new_reads if r5 <= a < r5 + 0x178}
        expected_r4_reads = allowed_r4_reads if r4_fields is not None else set()
        expected_r5_reads = allowed_r5_reads if r5_fields is not None else set()
        if r4_reads != expected_r4_reads or r5_reads != expected_r5_reads:
            raise SystemExit(
                f"guarded field read set mismatch call={ordinal}: "
                f"r4={r4_reads!r}/{expected_r4_reads!r} r5={r5_reads!r}/{expected_r5_reads!r}"
            )

        writes = self.all_writes[write_start:]
        for address, size, _value in writes:
            within_scratch = WINDOW_VA <= address and address + size <= WINDOW_END
            within_stack = sp - 0x100 <= address and address + size <= sp
            if not (within_scratch or within_stack):
                raise SystemExit(f"trampoline wrote outside scratch/stack: {address:#x}+{size:#x}")
        expected = expected_tuple(call_idx, r0u, r4, r5, p0, p1,
                                  r4_fields, r5_fields)
        record = read_tuple(self, ring_slot, ring=True)
        if record != expected:
            raise SystemExit(f"rolling tuple mismatch call={ordinal}: {record!r} != {expected!r}")
        return self.trace_target, record


def expected_tuple(call_idx: int, r0: int, r4: int, r5: int,
                   p0: int, p1: int, r4_fields: dict | None,
                   r5_fields: dict | None) -> tuple[int, ...]:
    if r4_fields is None:
        unit_meta = word20 = flags = 0
    else:
        unit_meta = ((r4_fields.get("byte_88", 0x78) & 0xFF) << 24) | \
            ((r4_fields.get("byte_8c", 0x56) & 0xFF) << 16) | \
            (r4_fields.get("unit_width", 0x1234) & 0xFFFF)
        word20 = r4_fields.get("word_20", 1) & 0xFFFFFFFF
        flags = r4_fields.get("flags_11c", 0x00000201) & 0xFFFFFFFF
    if r5_fields is None:
        desc_info = 0
    else:
        desc_info = ((r5_fields.get("value_174", 0x0ABC) & 0xFFFF) << 16) | \
            (r5_fields.get("value_13c", 0x4567) & 0xFFFF)
    plus20_marker = (0x80000000 if r0 != 0 else 0) | (word20 & 0x7FFFFFFF)
    return (call_idx, unit_meta, plus20_marker, flags, r5 & 0xFFFFFFFF,
            desc_info, 0x3456789A, ((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF))


def read_header(sim: Simulator) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA, 0x20)), 8)


def read_tuple(sim: Simulator, slot: int, *, ring: bool = False) -> tuple[int, ...]:
    offset = (0xA0 if ring else 0x20) + slot * 0x20
    return words(bytes(sim.uc.mem_read(WINDOW_VA + offset, 0x20)), 8)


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
    if len(before) != 1 or before[0].mnemonic.lower() != "beq.w" or \
            before[0].operands[0].imm & ~1 != TAKEN_VA:
        raise SystemExit(f"stock hook disassembly failed: {[(i.mnemonic, i.op_str) for i in before]}")
    window = firmware[WINDOW_VA - FW_BASE:WINDOW_END - FW_BASE]
    if len(window) != WINDOW_SIZE or any(window):
        raise SystemExit("firmware scratch window is not a zero-filled 0x280-byte region")
    if not (WINDOW_END <= ROUTE_YUV[0] or ROUTE_YUV[1] <= WINDOW_VA):
        raise SystemExit("scratch overlaps RouteFYuvProbe")
    print(f"Firmware SHA/hook PASS: {len(firmware)} B sha256={digest}")
    print("Capstone before patch: 0x63a374d8 beq.w #0x63a37796")

    code, on, off = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if len(trampoline) != TRAMP_CAPACITY or len(trampoline) & 3:
        raise SystemExit(f"trampoline length is {len(trampoline):#x}, expected 0x140")
    if code.count(trampoline) != 1:
        raise SystemExit("patched trampoline is not present exactly once in module text")
    after = list(md.disasm(struct.pack("<I", encode_bw(HOOK_VA, TRAMP_VA)), HOOK_VA))
    if len(after) != 1 or after[0].mnemonic.lower() != "b.w" or \
            after[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit("Capstone post-patch hook B.W target mismatch")

    dis = list(md.disasm(trampoline, TRAMP_VA))
    if sum(i.size for i in dis) != len(trampoline):
        raise SystemExit("trampoline disassembly did not cover all bytes")
    replay = None
    for index in range(len(dis) - 3):
        if dis[index].mnemonic.lower() == "cmp" and \
                dis[index].op_str.lower().replace(" ", "") == "r0,#0" and \
                dis[index + 1].mnemonic.lower() == "beq" and \
                dis[index + 2].mnemonic.lower() == "b.w" and \
                dis[index + 3].mnemonic.lower() == "b.w":
            replay = dis[index:index + 4]
            break
    if replay is None or replay[1].operands[0].imm & ~1 != replay[3].address or \
            replay[2].operands[0].imm & ~1 != FALLTHROUGH_VA or \
            replay[3].operands[0].imm & ~1 != TAKEN_VA:
        raise SystemExit(f"PC-relative CMP/BEQ/B.W replay mismatch: {replay!r}")
    for insn in dis:
        root = insn.mnemonic.lower().split(".", 1)[0]
        if root in {"bl", "blx"} and (root != "bl" or not
                TRAMP_VA <= (insn.operands[0].imm & ~1) < TRAMP_VA + len(trampoline)):
            raise SystemExit(f"non-local trampoline call at {insn.address:#x}: {insn.op_str}")
        if root == "svc":
            raise SystemExit("trampoline contains a syscall")
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    allowed = {"r0", "r4", "r9", "r10", "r11", "r12", "sp"}
    allowed_r4 = {0x20, 0x80, 0x88, 0x8C, 0x11C, 0x13C, 0x174}
    for insn in dis:
        for operand in insn.operands:
            if operand.type != 3:
                continue
            name = insn.reg_name(operand.mem.base).lower()
            base = aliases.get(name, name)
            if base not in allowed:
                raise SystemExit(f"unexpected trampoline memory base {base}: {insn.op_str}")
            if base == "r4" and operand.mem.disp not in allowed_r4:
                raise SystemExit(f"unexpected guarded r4 offset {operand.mem.disp:#x}")
            if base == "r0" and operand.mem.disp not in {0, 12}:
                raise SystemExit(f"unexpected fixed global offset {operand.mem.disp:#x}")
    print(
        f"Capstone after patch: B.W 0x63a374d8 -> {TRAMP_VA:#010x}; "
        f"CMP/BEQ/B.W replay -> {TAKEN_VA:#010x}/{FALLTHROUGH_VA:#010x}; "
        f"trampoline={len(trampoline)} B; trailing slack={WINDOW_SIZE-TRAMP_OFF-len(trampoline):#x} B"
    )
    return firmware, code, trampoline, on, off


def check_hook_matrix(sim: Simulator) -> None:
    normal_r4 = 0x65002000
    normal_r5 = 0x65001000
    # p0=2 must keep the latch empty while the rolling ring advances and wraps.
    p2_cases = [
        (0, normal_r4, normal_r5, {"word_20": 1, "flags_11c": 0x00000201}, { }),
        (1, normal_r4, 0, {"word_20": 1, "flags_11c": 0x00000201}, None),
        (0xFFFFFFFF, 0, 0x65001001, None, None),
        (0, 0x65002001, 0x67FFFF00, None, None),
        (1, normal_r4, normal_r5, {"word_20": 2, "flags_11c": 0x00000001}, { }),
        (1, 0x67FFF000, 0x67FFE000,
         {"word_20": 1, "flags_11c": 0x00010000}, { }),
    ]
    p2_records: list[tuple[int, ...]] = []
    for ordinal, (r0, r4, r5, r4_fields, r5_fields) in enumerate(p2_cases):
        target, record = sim.hook_call(
            r0=r0, r4=r4, r5=r5, p0=2, p1=0xA200 + ordinal,
            ordinal=0x100 + ordinal, r4_fields=r4_fields,
            r5_fields=r5_fields,
        )
        if target != (TAKEN_VA if r0 == 0 else FALLTHROUGH_VA):
            raise SystemExit(f"p0=2 branch result mismatch at call {ordinal}")
        p2_records.append(record)
    header = read_header(sim)
    expected_header = (HEADER_MAGIC, 6, 2, 4, 1, 2, 0, 6)
    if header != expected_header:
        raise SystemExit(f"p0=2 header mismatch: {header!r} != {expected_header!r}")
    if any(any(read_tuple(sim, slot)) for slot in range(4)):
        raise SystemExit("p0=2 unexpectedly consumed a first-four latch slot")
    for call_idx in range(2, 6):
        slot = call_idx & 3
        if read_tuple(sim, slot, ring=True) != p2_records[call_idx]:
            raise SystemExit(f"p0=2 ring wrap slot {slot} mismatch")

    # At p0>=3 the first four records latch once; later calls cannot overwrite them.
    p3_cases = [
        (0, normal_r4, normal_r5, {"word_20": 1, "flags_11c": 0x00000201}, { }),
        (1, normal_r4, 0, {"word_20": 1, "flags_11c": 0x00000201}, None),
        (0xFFFFFFFF, 0, 0x65001001, None, None),
        (1, normal_r4, normal_r5, {"word_20": 1, "flags_11c": 0x00000201}, { }),
        (0, normal_r4, normal_r5, {"word_20": 1, "flags_11c": 0x00000201}, { }),
        (1, normal_r4, normal_r5, {"word_20": 1, "flags_11c": 0x00000201}, { }),
    ]
    p3_records: list[tuple[int, ...]] = []
    for ordinal, (r0, r4, r5, r4_fields, r5_fields) in enumerate(p3_cases):
        target, record = sim.hook_call(
            r0=r0, r4=r4, r5=r5, p0=3, p1=0xB300 + ordinal,
            ordinal=0x200 + ordinal, r4_fields=r4_fields,
            r5_fields=r5_fields,
        )
        if target != (TAKEN_VA if r0 == 0 else FALLTHROUGH_VA):
            raise SystemExit(f"p0=3 branch result mismatch at call {ordinal}")
        p3_records.append(record)
    final_header = read_header(sim)
    wanted = (HEADER_MAGIC, 12, 4, 8, 2, 2, 4, 12)
    if final_header != wanted:
        raise SystemExit(f"p0=3/cumulative counters mismatch: {final_header!r} != {wanted!r}")
    for slot in range(4):
        if read_tuple(sim, slot) != p3_records[slot]:
            raise SystemExit(f"first-four latch slot {slot} mismatch: {read_tuple(sim, slot)!r}")
    for call_idx in range(8, 12):
        slot = call_idx & 3
        expected = (p2_records + p3_records)[call_idx]
        if read_tuple(sim, slot, ring=True) != expected:
            raise SystemExit(f"rolling ring final wrap slot {slot} mismatch")
    if p2_records[2][2] != 0x80000000 or p2_records[3][2] != 0:
        raise SystemExit("invalid r4 guard did not preserve only the entry-r0 marker")
    if p2_records[2][5] != 0 or p2_records[3][5] != 0:
        raise SystemExit("invalid r5 guard did not zero descriptor info")
    print("Unicorn hook matrix PASS: r0=0/nonzero, raw r5=0, r4 null/unaligned, r5 unaligned/upper-bound")
    print("Unicorn pointer guard PASS: valid r4/r5 above 0x64800000 and near 0x68000000; no MMIO reads")
    print("Unicorn latch/ring PASS: p0=2 leaves latch untouched; p0=3 latches first four and ring wraps")
    print(f"Unicorn register/APSR replay PASS: all calls preserved r0-r12/lr/sp; final header={final_header!r}")


def check_lifecycle(firmware: bytes, code: bytes, trampoline: bytes,
                    on_entry: int, off_entry: int) -> None:
    sim = Simulator(firmware, code)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK or \
            bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("ON fixture is not stock/zero")
    sim.lifecycle(on_entry, True)
    expected_branch = encode_bw(HOOK_VA, TRAMP_VA)
    live = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if live != expected_branch or sim.hook_writes != [(HOOK_VA, 4, expected_branch)]:
        raise SystemExit(f"ON did not use one aligned 32-bit hook store: {sim.hook_writes!r}")
    if sim.mmap_calls != [(HOOK_PA_PAGE, PAGE_SIZE, 10), (WINDOW_PA_PAGE, WINDOW_MAP_LEN, 10)]:
        raise SystemExit(f"unexpected /dev/mem page mappings: {sim.mmap_calls!r}")
    if read_header(sim) != (HEADER_MAGIC, 0, 0, 0, 0, 0, 0, 0):
        raise SystemExit(f"ON header mismatch: {read_header(sim)!r}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON copied trampoline differs from patched module text")
    if any(sim.uc.mem_read(TRAMP_VA + len(trampoline), WINDOW_SIZE - TRAMP_OFF - len(trampoline))):
        raise SystemExit("ON trailing slack is not zero")
    on_log = log_text(sim)
    for token in ("precheck=PASS stock_hook zero_0x280", "armed=PASS telemetry_only",
                  "trampoline_bytes=0x00000140"):
        if token not in on_log:
            raise SystemExit(f"ON log lacks {token!r}:\n{on_log}")
    print(f"Unicorn ON PASS: branch={live:#010x}; exact mapping, patched trampoline, and 0x20 slack")

    check_hook_matrix(sim)
    sim.hook_writes.clear()
    sim.lifecycle(off_entry, False)
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK or \
            sim.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit(f"clean OFF restore mismatch: {sim.hook_writes!r}")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"clean OFF poll schedule mismatch: {sim.nanosleeps!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("clean OFF did not zero all 0x280 bytes")
    clean_log = log_text(sim)
    for token in (
        "off_before=", "off_hook_live_raw=", "off_hook_after=0x815df000",
        "drain_polls=0x00000002", "drain_first=0x0000000c", "drain_final=0x0000000c",
        "trampoline_readback=PASS", "unused_slack=PASS", "first4_latch index=",
        "rolling_ring index=", "header_magic=PASS", "drain_ok=PASS",
        "status=PASS stock_restored",
    ):
        if token not in clean_log:
            raise SystemExit(f"clean OFF log lacks {token!r}:\n{clean_log}")
    print("Unicorn clean OFF PASS: live readback, 3 equal reads over two 50 ms polls, full dump, guarded zero")

    timeout = Simulator(firmware, code)
    timeout.lifecycle(on_entry, True)
    timeout.hook_call(
        r0=1, r4=0x65002000, r5=0x65001000, p0=3, p1=0x1234,
        ordinal=0x333, r4_fields={}, r5_fields={},
    )
    timeout.hook_writes.clear()
    timeout.rise_total_calls_on_sleep = True
    timeout.lifecycle(off_entry, False)
    if struct.unpack("<I", timeout.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK or \
            timeout.hook_writes != [(HOOK_VA, 4, HOOK_STOCK)]:
        raise SystemExit("timeout OFF did not restore stock hook with one aligned word store")
    if len(timeout.nanosleeps) != 30 or any(x != (0, 50_000_000) for x in timeout.nanosleeps):
        raise SystemExit(f"timeout OFF did not stop at 30 x 50 ms: {timeout.nanosleeps!r}")
    retained = bytes(timeout.uc.mem_read(WINDOW_VA, WINDOW_SIZE))
    if retained == bytes(WINDOW_SIZE) or bytes(timeout.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("timeout OFF erased retained diagnostics/trampoline")
    timeout_log = log_text(timeout)
    for token in (
        "drain_polls=0x0000001e", "drain_first=0x00000001",
        "drain_final=0x0000001f", "drain_ok=FAIL",
        "zero_window=SKIPPED_DRAIN_FAIL",
        "status=FAIL stock_restored diagnostics_failed",
    ):
        if token not in timeout_log:
            raise SystemExit(f"timeout OFF log lacks {token!r}:\n{timeout_log}")
    print("Unicorn timeout OFF PASS: 30 x 50 ms / 1500 ms; diagnostics retained on drain failure")

    already = Simulator(firmware, code)
    already.lifecycle(off_entry, False)
    already_log = log_text(already)
    if "status=PASS already_stock" not in already_log or \
            bytes(already.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("already-stock OFF reload path failed")
    print("Unicorn already-stock OFF PASS: reload reports status=PASS already_stock")

    dirty = Simulator(firmware, code)
    dirty.uc.mem_write(WINDOW_VA + 0x250, b"\x7f")
    dirty.lifecycle(on_entry, True)
    if dirty.hook_writes or struct.unpack("<I", dirty.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("ON wrote the hook despite a dirty scratch precheck")
    if "precheck=FAIL window_not_zero" not in log_text(dirty):
        raise SystemExit("dirty-window ON precheck failure was not logged")
    print("Unicorn ON precheck PASS: dirty 0x280-byte window aborts before hook write")


def selftest(firmware_path: Path, module_path: Path, trampoline_path: Path) -> int:
    firmware, code, trampoline, on, off = check_firmware_and_module(
        firmware_path, module_path, trampoline_path
    )
    check_lifecycle(firmware, code, trampoline, on, off)
    print("WallB1RcvIsrTrace Unicorn selftest PASS")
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
