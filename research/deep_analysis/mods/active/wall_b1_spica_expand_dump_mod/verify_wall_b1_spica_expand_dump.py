#!/usr/bin/env python3
"""Unicorn checks for WallB1SpicaExpandDump and its RAM-only hook."""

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
WORKSPACE = HERE.parents[2]
MODULE_PATH = WORKSPACE / "WallB1SpicaExpandDump.mod"
TRAMPOLINE_PATH = HERE / "build" / "wall_b1_spica_expand_dump_trampoline.bin"
FW_PATH = Path(os.environ.get(
    "FW",
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin",
))

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x63D76844
HOOK_STOCK = 0x4FF8E92D
HOOK_BYTES = bytes.fromhex("2d e9 f8 4f")
HOOK_PAGE = HOOK_VA & ~0xFFF
HOOK_PA_PAGE = (HOOK_VA - 0x60000000) & ~0xFFF
RESUME_VA = 0x63D76848
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_PAGE = WINDOW_VA & ~0xFFF
WINDOW_PA_PAGE = (WINDOW_VA - 0x60000000) & ~0xFFF
WINDOW_MAP_LEN = 0x2000
HEADER_MAGIC = 0x58534257
SLOT_STOCK_OFF = 0x20
SLOT_2048_OFF = 0xC0
SLOT_WORDS = 40
TRAMP_VA = 0x64696060
TRAMP_OFF = 0x160
TRAMP_CAPACITY = 0x120
TRAILING_SLACK = 0x20
DRAM_BASE = 0x60000000
DRAM_END = 0x64800000
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
STRUCT_BASE = 0x64100000
HANDLE_PTR = STRUCT_BASE + 0x100
PARAM_PTR = STRUCT_BASE + 0x1000
MMIO_CH0 = 0xF3810000
MMIO_CH1 = 0xF3910000
MODE_ADDR = 0x6433A384
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_spica_expand_dump.log"
REGS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
PUSHED_REGS = (
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10,
    UC_ARM_REG_R11, UC_ARM_REG_LR,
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
        0x444F4D53, 2, 0, b"Wall B1 Spica Expand Dump"
    ):
        raise SystemExit("SMOD identity mismatch")
    if code_size != len(code) or fnv1a(code) != checksum or bss != 0 or hooks != 0 or \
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
        self.mmio_reads: list[tuple[int, int]] = []
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.hook_resume_seen = False
        self.stop_at_hook_resume = False
        self.rise_total_calls_on_sleep = False
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._mem_write_hook)
        self.uc.hook_add(UC_HOOK_MEM_READ, self._mem_read_hook)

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
        self.map(STRUCT_BASE, 0x3000)
        self.map(MODE_ADDR & ~0xFFF, PAGE_SIZE)
        self.uc.mem_write(MODE_ADDR, struct.pack("<I", 0))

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
            value = self.uc.mem_read(address + len(out), 1)[0]
            if value == 0:
                return out.decode("ascii", errors="replace")
            out.append(value)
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
                result, fd = (-2) & 0xFFFFFFFF, (-2) & 0xFFFFFFFF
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

    def _mem_read_hook(self, _uc, _access, address, size, _value, _user_data) -> None:
        if address >= 0xF0000000:
            self.mmio_reads.append((address, size))
            self.error = f"forbidden MMIO read at {address:#010x} size={size}"

    def _mem_write_hook(self, _uc, _access, address, size, value, _user_data) -> None:
        if address == HOOK_VA:
            self.hook_writes.append((address, size, value & 0xFFFFFFFF))

    def _code_hook(self, uc: Uc, address: int, size: int, _user_data) -> None:
        canonical = address & ~1
        if self.stop_at_hook_resume and canonical == RESUME_VA:
            self.hook_resume_seen = True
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

    def prepare_param(self, seed: int) -> list[int]:
        values = [((seed * 0x10000) + 0xA5000000 + i * 0x101) & 0xFFFFFFFF
                  for i in range(32)]
        self.uc.mem_write(PARAM_PTR, struct.pack("<32I", *values))
        return values

    def set_mode(self, height: int) -> None:
        self.uc.mem_write(MODE_ADDR, struct.pack("<I", height))

    def set_channel_pointer(self, channel: int) -> int:
        pointer = MMIO_CH0 if channel == 0 else MMIO_CH1
        self.uc.mem_write(HANDLE_PTR + 0x2C, struct.pack("<I", pointer))
        return pointer

    def hook_call(self, *, r0: int = HANDLE_PTR, r1: int = PARAM_PTR,
                  ordinal: int) -> dict[int, int]:
        sp = CALL_STACK + 0x7000
        self.uc.mem_write(sp - 0x100, bytes(0x200))
        inputs = {
            UC_ARM_REG_R0: r0,
            UC_ARM_REG_R1: r1,
            UC_ARM_REG_R2: 0x12100000 | ordinal,
            UC_ARM_REG_R3: 0x13100000 | ordinal,
            UC_ARM_REG_R4: 0x14100000 | ordinal,
            UC_ARM_REG_R5: 0x15100000 | ordinal,
            UC_ARM_REG_R6: 0x16100000 | ordinal,
            UC_ARM_REG_R7: 0x17100000 | ordinal,
            UC_ARM_REG_R8: 0x18100000 | ordinal,
            UC_ARM_REG_R9: 0x19100000 | ordinal,
            UC_ARM_REG_R10: 0x1A100000 | ordinal,
            UC_ARM_REG_R11: 0x1B100000 | ordinal,
            UC_ARM_REG_R12: 0x1C100000 | ordinal,
            UC_ARM_REG_LR: 0x1D100001,
        }
        for reg, value in inputs.items():
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        apsr_mask = 0xF8000000
        apsr_in = 0xB8000000
        cpsr = self.reg(UC_ARM_REG_CPSR)
        self.uc.reg_write(UC_ARM_REG_CPSR, (cpsr & ~apsr_mask) | apsr_in)
        self.stop_at_hook_resume = True
        self.hook_resume_seen = False
        try:
            self.uc.emu_start(HOOK_VA | 1, RETURN_SENTINEL, count=100_000)
        except Exception as exc:
            raise SystemExit(
                f"hook Unicorn fault call={ordinal} r0={r0:#x} r1={r1:#x} "
                f"PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}"
            ) from exc
        self.stop_at_hook_resume = False
        if not self.hook_resume_seen or (self.reg(UC_ARM_REG_PC) & ~1) != RESUME_VA:
            raise SystemExit(f"hook call {ordinal} did not stop at resume {RESUME_VA:#x}")
        for register in REGS:
            if self.reg(register) != inputs[register]:
                raise SystemExit(f"entry register restore mismatch call={ordinal} register={register}")
        expected_sp = sp - 40
        if self.reg(UC_ARM_REG_SP) != expected_sp:
            raise SystemExit(f"stock push SP mismatch call={ordinal}: {self.reg(UC_ARM_REG_SP):#x} != {expected_sp:#x}")
        stored = words(bytes(self.uc.mem_read(expected_sp, 40)), 10)
        expected_push = tuple(inputs[reg] for reg in PUSHED_REGS)
        if stored != expected_push:
            raise SystemExit(f"stock push register image mismatch call={ordinal}: {stored!r} != {expected_push!r}")
        if self.reg(UC_ARM_REG_CPSR) & apsr_mask != apsr_in:
            raise SystemExit(
                f"APSR preservation mismatch call={ordinal}: "
                f"{self.reg(UC_ARM_REG_CPSR)&apsr_mask:#010x} != {apsr_in:#010x}"
            )
        if self.mmio_reads:
            raise SystemExit(f"trampoline performed forbidden MMIO reads: {self.mmio_reads!r}")
        return inputs


def header(sim: Simulator) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA, 32)), 8)


def slot(sim: Simulator, offset: int) -> tuple[int, ...]:
    return words(bytes(sim.uc.mem_read(WINDOW_VA + offset, SLOT_WORDS * 4)), SLOT_WORDS)


def log_text(sim: Simulator) -> str:
    return bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")


def check_firmware_and_module(firmware_path: Path, module_path: Path,
                              trampoline_path: Path):
    firmware = firmware_path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(f"firmware identity mismatch: {len(firmware)} B {digest}")
    hook_off = HOOK_VA - FW_BASE
    if firmware[hook_off:hook_off + 4] != HOOK_BYTES or \
            struct.unpack("<I", firmware[hook_off:hook_off + 4])[0] != HOOK_STOCK:
        raise SystemExit("hook stock bytes mismatch")
    if any(firmware[WINDOW_VA - FW_BASE:WINDOW_VA - FW_BASE + WINDOW_SIZE]):
        raise SystemExit("firmware scratch window is not zero")
    if HOOK_VA & 3:
        raise SystemExit("hook site is not word aligned")
    stock_md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    stock_insns = list(stock_md.disasm(HOOK_BYTES, HOOK_VA))
    if len(stock_insns) != 1 or stock_insns[0].mnemonic.lower() != "push.w" or \
            stock_insns[0].op_str.lower().replace(" ", "") != \
            "{r3,r4,r5,r6,r7,r8,sb,sl,fp,lr}":
        raise SystemExit(f"stock hook disassembly mismatch: {stock_insns!r}")
    code, on, off = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if not trampoline or len(trampoline) > 0x100 or len(trampoline) & 3:
        raise SystemExit(f"trampoline size invalid: {len(trampoline):#x}")
    if WINDOW_SIZE - TRAMP_OFF - len(trampoline) < TRAILING_SLACK:
        raise SystemExit("trampoline leaves less than 0x20 bytes of zero slack")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    site_branch = encode_bw(HOOK_VA, TRAMP_VA)
    decoded_site = list(md.disasm(struct.pack("<I", site_branch), HOOK_VA))
    if len(decoded_site) != 1 or decoded_site[0].mnemonic.lower() != "b.w" or \
            decoded_site[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit("site B.W does not target trampoline")
    insns = list(md.disasm(trampoline, TRAMP_VA))
    if sum(insn.size for insn in insns) != len(trampoline):
        raise SystemExit("Capstone did not cover complete trampoline")
    if insns[-1].mnemonic.lower() != "b.w" or insns[-1].operands[0].imm & ~1 != RESUME_VA:
        raise SystemExit("trampoline resume branch mismatch")
    if insns[0].mnemonic.lower() != "push.w" or \
            insns[0].op_str.lower().replace(" ", "") != \
            "{r0,r1,r2,r3,r4,r5,r6,r7,r8,sb,sl,fp,ip,lr}":
        raise SystemExit(f"trampoline does not begin with full register save: {insns[0]}")
    expected_suffix = [
        ("pop", "{r0}"),
        ("msr", "apsr_nzcvq,r0"),
        ("pop.w", "{r0,r1,r2,r3,r4,r5,r6,r7,r8,sb,sl,fp,ip,lr}"),
        ("push.w", "{r3,r4,r5,r6,r7,r8,sb,sl,fp,lr}"),
    ]
    actual_suffix = [(i.mnemonic.lower(), i.op_str.lower().replace(" ", ""))
                     for i in insns[-5:-1]]
    if actual_suffix != expected_suffix:
        raise SystemExit(f"trampoline stock prologue replay mismatch: {actual_suffix!r}")
    if any(i.mnemonic.lower().split(".", 1)[0] in {"bl", "blx", "svc"} for i in insns):
        raise SystemExit("trampoline contains a call or syscall")
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    for insn in insns:
        for operand in insn.operands:
            if operand.type != 3:
                continue
            base = aliases.get(insn.reg_name(operand.mem.base).lower(), insn.reg_name(operand.mem.base).lower())
            if base not in {"r0", "r1", "r2", "r6", "r7", "r12", "sp"}:
                raise SystemExit(f"MMIO pointer dereference at {insn.address:#x}")
    print(
        f"Capstone PASS: site B.W {HOOK_VA:#010x}->{TRAMP_VA:#010x}; "
        f"resume {RESUME_VA:#010x}; trampoline={len(trampoline)} B "
        f"slack={WINDOW_SIZE-TRAMP_OFF-len(trampoline):#x} B"
    )
    return firmware, code, trampoline, on, off


def expected_slot(inputs: dict[int, int], pointer: int, mode: int,
                  copy_words: list[int]) -> tuple[int, ...]:
    return tuple(inputs[r] for r in REGS[:4]) + (
        pointer, mode, inputs[UC_ARM_REG_R4], inputs[UC_ARM_REG_R5], *copy_words
    )


def check_capture_matrix(firmware: bytes, code: bytes, trampoline: bytes,
                         on_entry: int) -> None:
    sim = Simulator(firmware, code)
    sim.lifecycle(on_entry, True)
    pointer = sim.set_channel_pointer(0)
    expected_stock: tuple[int, ...] | None = None
    expected_2048: tuple[int, ...] | None = None
    for ordinal, mode in enumerate((0x870, 0x870, 0x800, 0x800)):
        sim.set_mode(mode)
        copy_words = sim.prepare_param(ordinal + 1)
        inputs = sim.hook_call(ordinal=ordinal)
        expected = expected_slot(inputs, pointer, mode, copy_words)
        if mode == 0x870 and expected_stock is None:
            expected_stock = expected
        if mode == 0x800 and expected_2048 is None:
            expected_2048 = expected
    wanted_header = (HEADER_MAGIC, 4, 4, 0, 2, 2, 1, 1)
    if header(sim) != wanted_header:
        raise SystemExit(f"Ch0 counter/latch header mismatch: {header(sim)!r} != {wanted_header!r}")
    if slot(sim, SLOT_STOCK_OFF) != expected_stock:
        raise SystemExit("Slot A words do not match first Ch0 0x870 input")
    if slot(sim, SLOT_2048_OFF) != expected_2048:
        raise SystemExit("Slot B words do not match first Ch0 0x800 input")
    print("Unicorn Ch0 capture PASS: both 40-word slots exact; later calls did not overwrite")
    print(f"Unicorn header PASS: {header(sim)!r}")

    channel1 = Simulator(firmware, code)
    channel1.lifecycle(on_entry, True)
    pointer1 = channel1.set_channel_pointer(1)
    channel1.set_mode(0x870)
    words1 = channel1.prepare_param(10)
    inputs1 = channel1.hook_call(ordinal=0)
    wanted = (HEADER_MAGIC, 1, 0, 1, 1, 0, 0, 0)
    if header(channel1) != wanted or any(slot(channel1, SLOT_STOCK_OFF)) or \
            any(slot(channel1, SLOT_2048_OFF)):
        raise SystemExit("Ch1 must count channels/heights without latching either slot")
    if len(words1) != 32 or inputs1[UC_ARM_REG_R0] != HANDLE_PTR or pointer1 != MMIO_CH1:
        raise SystemExit("Ch1 fixture setup mismatch")
    print("Unicorn Ch1 PASS: cnt_ch1 and height counters update; no slot latch")

    wrong = Simulator(firmware, code)
    wrong.lifecycle(on_entry, True)
    wrong.set_channel_pointer(0)
    wrong.set_mode(0x438)
    wrong.prepare_param(20)
    wrong.hook_call(ordinal=0)
    wanted = (HEADER_MAGIC, 1, 1, 0, 0, 0, 0, 0)
    if header(wrong) != wanted or any(slot(wrong, SLOT_STOCK_OFF)) or \
            any(slot(wrong, SLOT_2048_OFF)):
        raise SystemExit("nonmatching mode selector must not latch either slot")
    print("Unicorn wrong-mode PASS: non-0x870/0x800 selector does not latch")

    invalid = Simulator(firmware, code)
    invalid.lifecycle(on_entry, True)
    invalid.set_channel_pointer(0)
    invalid.set_mode(0x870)
    invalid.prepare_param(30)
    bad = (
        (0, PARAM_PTR),
        (HANDLE_PTR + 1, PARAM_PTR),
        (DRAM_END, PARAM_PTR),
        (HANDLE_PTR, 0),
        (HANDLE_PTR, PARAM_PTR + 1),
        (HANDLE_PTR, DRAM_END),
    )
    for ordinal, (r0, r1) in enumerate(bad):
        invalid.hook_call(r0=r0, r1=r1, ordinal=ordinal)
    wanted = (HEADER_MAGIC, len(bad), 0, 0, 0, 0, 0, 0)
    if header(invalid) != wanted or any(slot(invalid, SLOT_STOCK_OFF)) or \
            any(slot(invalid, SLOT_2048_OFF)):
        raise SystemExit(f"invalid-pointer guard/latch mismatch: {header(invalid)!r}")
    print("Unicorn pointer guards PASS: null, unaligned, and out-of-range r0/r1 do not fault or latch")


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
    if header(sim) != (HEADER_MAGIC, 0, 0, 0, 0, 0, 0, 0):
        raise SystemExit(f"ON header mismatch: {header(sim)!r}")
    if bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline))) != trampoline:
        raise SystemExit("ON trampoline readback mismatch")
    slack = bytes(sim.uc.mem_read(TRAMP_VA + len(trampoline), WINDOW_SIZE - TRAMP_OFF - len(trampoline)))
    if any(slack):
        raise SystemExit("ON trampoline slack is nonzero")
    on_log = log_text(sim)
    for token in ("precheck=PASS stock_hook zero_0x280", "armed=PASS ram_reads_only",
                  "trampoline_readback=PASS", "unused_slack=PASS"):
        if token not in on_log:
            raise SystemExit(f"ON log lacks {token!r}:\n{on_log}")
    print(f"Unicorn ON PASS: branch={live_branch:#010x}; one 32-bit store + DMB; exact 0x280 map/readback")

    check_capture_matrix(firmware, code, trampoline, on_entry)
    sim.set_channel_pointer(0)
    for ordinal, height in enumerate((0x870, 0x800)):
        sim.set_mode(height)
        sim.prepare_param(40 + ordinal)
        sim.hook_call(ordinal=ordinal)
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
        "off_before=", "off_hook_live_raw=", "off_hook_after=0x4ff8e92d",
        "drain_polls=0x00000002", "drain_first=0x00000002", "drain_final=0x00000002",
        "slot_stock index=", "slot_2048 index=", "trampoline_readback=PASS",
        "unused_slack=PASS", "header_magic=PASS", "drain_ok=PASS",
        "status=PASS stock_restored",
    ):
        if token not in clean_log:
            raise SystemExit(f"clean OFF log lacks {token!r}:\n{clean_log}")
    if clean_log.count("slot_stock index=") != 5 or clean_log.count("slot_2048 index=") != 5:
        raise SystemExit("OFF log must dump all 40 words of both slots in five lines each")
    print("Unicorn clean OFF PASS: live readback, 3 equal reads, complete slot dump, guarded zero")

    timeout = Simulator(firmware, code)
    timeout.lifecycle(on_entry, True)
    timeout.set_channel_pointer(0)
    timeout.set_mode(0x870)
    timeout.prepare_param(50)
    timeout.hook_call(ordinal=0)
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
    print("WallB1SpicaExpandDump Unicorn selftest PASS")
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
