#!/usr/bin/env python3
"""Unicorn checks for the installed Wall B1 trace lifecycle and trampoline."""

from __future__ import annotations

import argparse
from pathlib import Path
import struct
import sys

try:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB
    from unicorn import UC_HOOK_CODE, UC_PROT_ALL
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
MOD_PATH = WORKSPACE / "WallB1GateTrace.mod"
TRAMP_PATH = HERE / "build" / "wall_b1_gate_trace_trampoline.bin"
FW_PATH = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
HOOK_VA = 0x63777824
HOOK_CONTINUE = 0x63777828
HOOK_STOCK = 0xB0044628
HOOK_PAGE = HOOK_VA & ~0xFFF
HOOK_PAGE_PA = HOOK_PAGE - 0x60000000
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_BASE_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_PA = WINDOW_BASE_PAGE - 0x60000000
WINDOW_MAP_LEN = 0x2000
TRAMP_VA = 0x64696060
HEADER_MAGIC = 0x47544257
STATE_VA = 0x64653A78
P0_VA = 0x641EF4F4
P1_VA = 0x641EF500

MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
HOOK_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000

REGS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR,
)


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def parse_module(path: Path) -> tuple[bytes, int, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit(f"short module: {path}")
    magic, version, flags, name, code_size, _fnv, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Gate Trace":
        raise SystemExit("SMOD identity mismatch")
    if flags or bss or hooks or on != off or code_size != len(raw) - 68:
        raise SystemExit("SMOD execution layout mismatch")
    return raw[68:], on, off, code_size


class Simulator:
    def __init__(self, firmware: bytes, module_code: bytes):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.mapped: set[int] = set()
        self.paths: dict[int, str] = {}
        self.next_fd = 10
        self.dev_mem_fds: set[int] = set()
        self.logs: dict[str, bytearray] = {}
        self.mmap_calls: list[tuple[int, int, int]] = []
        self.dev_mem_opens = 0
        self.nanosleeps: list[tuple[int, int]] = []
        self.return_seen = False
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None

        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(HOOK_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)
        self.map(HOOK_PAGE, PAGE_SIZE)
        fw_page_off = HOOK_PAGE - FW_BASE
        self.uc.mem_write(HOOK_PAGE, firmware[fw_page_off:fw_page_off + PAGE_SIZE])
        self.map(STATE_VA & ~0xFFF, PAGE_SIZE)
        self.map(P0_VA & ~0xFFF, PAGE_SIZE)
        self.uc.mem_write(STATE_VA, struct.pack("<I", 0))
        self.uc.mem_write(P0_VA, struct.pack("<I", 0xC0FFEE00))
        self.uc.mem_write(P1_VA, struct.pack("<I", 0x10203040))
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)

    def map(self, address: int, length: int) -> None:
        start = address & ~(PAGE_SIZE - 1)
        end = align(address + length)
        for page in range(start, end, PAGE_SIZE):
            if page in self.mapped:
                continue
            self.uc.mem_map(page, PAGE_SIZE, UC_PROT_ALL)
            self.mapped.add(page)

    def _cstring(self, address: int) -> str:
        out = bytearray()
        while len(out) < 256:
            byte = self.uc.mem_read(address + len(out), 1)[0]
            if byte == 0:
                return out.decode("ascii", errors="replace")
            out.append(byte)
        return out.decode("ascii", errors="replace")

    def _reg(self, reg: int) -> int:
        return self.uc.reg_read(reg) & 0xFFFFFFFF

    def _syscall(self, address: int) -> None:
        number = self._reg(UC_ARM_REG_R7)
        r0, r1, r2 = (self._reg(UC_ARM_REG_R0), self._reg(UC_ARM_REG_R1),
                      self._reg(UC_ARM_REG_R2))
        result = 0
        if number == 5:  # open
            path = self._cstring(r0)
            if path == "/dev/mem":
                self.dev_mem_opens += 1
                fd = self.next_fd
                self.next_fd += 1
                self.dev_mem_fds.add(fd)
                self.paths[fd] = path
                result = fd
            elif path == "/tmp_bt/wall_b1_gate_trace.log":
                fd = self.next_fd
                self.next_fd += 1
                self.paths[fd] = path
                self.logs.setdefault(path, bytearray())
                result = fd
            else:
                self.error = f"unexpected open path {path!r}"
                result = (-2) & 0xFFFFFFFF
        elif number == 4:  # write
            fd = r0
            path = self.paths.get(fd)
            payload = bytes(self.uc.mem_read(r1, r2))
            if path != "/tmp_bt/wall_b1_gate_trace.log":
                self.error = f"write on unexpected fd {fd} path={path!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[path].extend(payload)
                result = r2
        elif number == 6:  # close
            self.paths.pop(r0, None)
        elif number == 192:  # mmap2
            length = r1
            fd = self._reg(UC_ARM_REG_R4)
            page_offset = self._reg(UC_ARM_REG_R5)
            if fd not in self.dev_mem_fds:
                self.error = f"mmap2 on non-/dev/mem fd {fd}"
                result = (-9) & 0xFFFFFFFF
            else:
                pa = page_offset << 12
                va = pa + 0x60000000
                self.map(va, length)
                self.mmap_calls.append((pa, length, fd))
                result = va
        elif number == 91:  # munmap; mappings remain backed by the same RAM bytes
            result = 0
        elif number == 162:  # nanosleep
            sec, nsec = struct.unpack("<II", self.uc.mem_read(r0, 8))
            self.nanosleeps.append((sec, nsec))
            result = 0
        else:
            self.error = f"unexpected syscall {number} at {address:#x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _code_hook(self, uc: Uc, address: int, size: int, _user_data) -> None:
        if address == RETURN_SENTINEL:
            self.return_seen = True
            uc.emu_stop()
            return
        if size == 2:
            halfword = struct.unpack("<H", uc.mem_read(address, 2))[0]
            if (halfword & 0xFF00) == 0xDF00:
                self.resume_cpsr = self._reg(UC_ARM_REG_CPSR)
                self._syscall(address)
                self.resume_pc = address + 2
                uc.emu_stop()

    def run_to_return(self, entry: int, *, max_instructions: int = 2_000_000) -> None:
        self.return_seen = False
        start = entry | 1
        try:
            while not self.return_seen:
                self.resume_pc = None
                self.resume_cpsr = None
                self.uc.emu_start(start, RETURN_SENTINEL, count=max_instructions)
                if self._reg(UC_ARM_REG_PC) in (RETURN_SENTINEL, RETURN_SENTINEL + 1):
                    self.return_seen = True
                if self.return_seen:
                    break
                if self.resume_pc is None or self.resume_cpsr is None:
                    raise RuntimeError("execution stopped without a modeled syscall/return")
                self.uc.reg_write(UC_ARM_REG_CPSR, self.resume_cpsr)
                self.uc.reg_write(UC_ARM_REG_PC, self.resume_pc)
                start = self.resume_pc | 1
        except Exception as exc:  # surface useful CPU context
            pc = self._reg(UC_ARM_REG_PC)
            cpsr = self._reg(UC_ARM_REG_CPSR)
            raise SystemExit(
                f"Unicorn stopped at PC={pc:#010x} CPSR={cpsr:#010x}: {exc}"
            ) from exc
        if not self.return_seen:
            raise SystemExit(f"execution did not return from {entry:#010x}")
        if self.error:
            raise SystemExit(self.error)


def lifecycle(sim: Simulator, entry_offset: int, on: bool) -> None:
    sim.uc.reg_write(UC_ARM_REG_SP, MODULE_STACK + 0x8000)
    sim.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
    sim.uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
    sim.run_to_return(MODULE_BASE + (entry_offset & ~1))


def stack_for_call(sim: Simulator, input_regs: dict[int, int], stack_values: tuple[int, ...]) -> int:
    sp = HOOK_STACK + 0x1000
    stack_blob = struct.pack(
        "<10I", 0xA0, 0xA1, 0xA2, 0xA3,
        stack_values[0], stack_values[1], stack_values[2],
        stack_values[3], stack_values[4], RETURN_SENTINEL | 1,
    )
    sim.uc.mem_write(sp, stack_blob)
    for reg in REGS:
        if reg == UC_ARM_REG_SP:
            continue
        sim.uc.reg_write(reg, input_regs.get(reg, 0x12000000 + reg))
    sim.uc.reg_write(UC_ARM_REG_SP, sp)
    sim.uc.reg_write(UC_ARM_REG_LR, 0xDDDDDDDD)
    return sp


def run_stock_epilogue(firmware: bytes, r5: int, ordinal: int) -> dict[int, int]:
    sim = Simulator(firmware, b"\0" * PAGE_SIZE)
    sp = HOOK_STACK + 0x1000
    stack_values = tuple(0x44000000 + ordinal * 0x100 + i for i in range(5))
    sim.uc.mem_write(sp, struct.pack("<10I", 0, 0, 0, 0, *stack_values,
                                     RETURN_SENTINEL | 1))
    inputs = {
        UC_ARM_REG_R0: 0x10101010, UC_ARM_REG_R1: 0x11111111,
        UC_ARM_REG_R2: 0x22222222, UC_ARM_REG_R3: 0x33333333,
        UC_ARM_REG_R4: 0x44444444, UC_ARM_REG_R5: r5,
        UC_ARM_REG_R6: 0x66000000 + ordinal,
        UC_ARM_REG_R7: 0x77000000 + ordinal,
        UC_ARM_REG_R8: 0x88000000 + ordinal,
        UC_ARM_REG_R9: 0x99000000 + ordinal,
        UC_ARM_REG_R10: 0xAA000000 + ordinal,
        UC_ARM_REG_R11: 0xBB000000 + ordinal,
        UC_ARM_REG_R12: 0xCCCCCCCC,
        UC_ARM_REG_SP: sp,
        UC_ARM_REG_LR: 0xDDDDDDDD,
    }
    for reg, value in inputs.items():
        sim.uc.reg_write(reg, value)
    sim.run_to_return(HOOK_VA)
    return {reg: sim.uc.reg_read(reg) & 0xFFFFFFFF for reg in REGS}


def call_trampoline(sim: Simulator, r5: int, ordinal: int) -> dict[int, int]:
    saved = tuple(0x44000000 + ordinal * 0x100 + i for i in range(5))
    inputs = {
        UC_ARM_REG_R0: 0x10101010, UC_ARM_REG_R1: 0x11111111,
        UC_ARM_REG_R2: 0x22222222, UC_ARM_REG_R3: 0x33333333,
        UC_ARM_REG_R4: 0x44444444, UC_ARM_REG_R5: r5,
        UC_ARM_REG_R6: 0x66000000 + ordinal,
        UC_ARM_REG_R7: 0x77000000 + ordinal,
        UC_ARM_REG_R8: 0x88000000 + ordinal,
        UC_ARM_REG_R9: 0x99000000 + ordinal,
        UC_ARM_REG_R10: 0xAA000000 + ordinal,
        UC_ARM_REG_R11: 0xBB000000 + ordinal,
        UC_ARM_REG_R12: 0xCCCCCCCC,
        UC_ARM_REG_LR: 0xDDDDDDDD,
    }
    sp = stack_for_call(sim, inputs, saved)
    sim.uc.mem_write(STATE_VA, struct.pack("<I", 0xABCD0000 if r5 == 0 else 0x12340000 + ordinal))
    sim.run_to_return(HOOK_VA)
    result = {reg: sim.uc.reg_read(reg) & 0xFFFFFFFF for reg in REGS}
    result[UC_ARM_REG_PC] = sim.uc.reg_read(UC_ARM_REG_PC) & 0xFFFFFFFF
    result[UC_ARM_REG_SP] = sim.uc.reg_read(UC_ARM_REG_SP) & 0xFFFFFFFF
    if result[UC_ARM_REG_PC] not in (RETURN_SENTINEL, RETURN_SENTINEL + 1):
        raise SystemExit(f"hooked control did not return to sentinel: {result[UC_ARM_REG_PC]:#x}")
    expected_sp = sp + 0x28
    if result[UC_ARM_REG_SP] != expected_sp:
        raise SystemExit(f"SP mismatch: {result[UC_ARM_REG_SP]:#x} != {expected_sp:#x}")
    if result[UC_ARM_REG_R0] != r5:
        raise SystemExit(f"r0 return mismatch for r5={r5}: {result[UC_ARM_REG_R0]:#x}")
    for reg, value in zip((UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
                           UC_ARM_REG_R7, UC_ARM_REG_R8), saved):
        if result[reg] != value:
            raise SystemExit(f"callee-saved register mismatch {reg}: {result[reg]:#x} != {value:#x}")
    for reg in (UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                UC_ARM_REG_R12, UC_ARM_REG_LR):
        if result[reg] != inputs[reg]:
            raise SystemExit(f"preserved register mismatch {reg}: {result[reg]:#x} != {inputs[reg]:#x}")
    return result


def word(uc: Uc, address: int) -> int:
    return struct.unpack("<I", uc.mem_read(address, 4))[0]


def tuple_words(uc: Uc, slot: int) -> tuple[int, ...]:
    address = WINDOW_VA + 0x20 + slot * 0x20
    return struct.unpack("<8I", uc.mem_read(address, 0x20))


def test(firmware_path: Path = FW_PATH,
         module_path: Path = MOD_PATH,
         trampoline_path: Path = TRAMP_PATH) -> int:
    firmware = firmware_path.read_bytes()
    module_code, on_entry, off_entry, _ = parse_module(module_path)
    trampoline = trampoline_path.read_bytes()
    if len(trampoline) > 0x120 or len(trampoline) != 260:
        raise SystemExit(f"trampoline image length unexpected: {len(trampoline)}")

    sim = Simulator(firmware, module_code)
    simulator_user = getattr(sim.uc, "ctl_set_cpu_model", None)
    if simulator_user is not None:
        try:
            from unicorn import UC_CPU_ARM_CORTEX_A5
            sim.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A5)
        except (ImportError, AttributeError, Exception):
            pass

    # The lifecycle's ON call executes the actual C precheck, scratch install, and B.W store.
    lifecycle(sim, on_entry, True)
    site_raw = word(sim.uc, HOOK_VA)
    if site_raw == HOOK_STOCK:
        raise SystemExit("ON did not install the hook branch")
    installed = bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline)))
    if installed != trampoline:
        raise SystemExit("ON trampoline byte image differs from builder output")
    if word(sim.uc, WINDOW_VA) != HEADER_MAGIC:
        raise SystemExit("ON did not initialize the telemetry header")
    print("Unicorn ON lifecycle PASS: stock/window prechecks, full copy, hook B.W store")

    cases = (0, 2, 4, 99)
    for ordinal, r5 in enumerate(cases):
        baseline = run_stock_epilogue(firmware, r5, ordinal)
        actual = call_trampoline(sim, r5, ordinal)
        for reg in (UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R5,
                    UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
                    UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR):
            if actual[reg] != baseline[reg]:
                raise SystemExit(
                    f"stock effect mismatch r5={r5} reg={reg}: "
                    f"{actual[reg]:#x} != {baseline[reg]:#x}"
                )
    header = struct.unpack("<8I", sim.uc.mem_read(WINDOW_VA, 0x20))
    if header != (HEADER_MAGIC, 4, 1, 1, 1, 1, 3, 1):
        raise SystemExit(f"four-code bucket/latch mismatch: {header!r}")
    if [tuple_words(sim.uc, i)[0] for i in range(3)] != [1, 2, 3]:
        raise SystemExit("nonzero write-once latch order mismatch")
    if tuple_words(sim.uc, 3)[0] != 0 or tuple_words(sim.uc, 3)[5] != 0xABCD0000:
        raise SystemExit("stalled code-0 write-once latch mismatch")
    if [tuple_words(sim.uc, 6 + i)[0] for i in range(4)] != [0, 1, 2, 3]:
        raise SystemExit("four-slot ring did not capture first four call indices")
    for index, r5 in enumerate(cases):
        row = tuple_words(sim.uc, 6 + index)
        if row[1] != r5 or row[2] != 0x66000000 + index or \
                row[3] != 0x77000000 + index or row[4] != 0x88000000 + index or \
                row[5] != (0xABCD0000 if r5 == 0 else 0x12340000 + index) or \
                row[6] != 0xC0FFEE00 or row[7] != 0x10203040:
            raise SystemExit(f"tuple fields mismatch at call {index}: {row!r}")
    print("Unicorn four-case PASS: r5={0,2,4,99}, buckets/latches/ring, stock epilogue regs/SP/return")

    sequence = (0, 2, 4, 99) * 2
    for ordinal, r5 in enumerate(sequence, start=4):
        call_trampoline(sim, r5, ordinal)
    header = struct.unpack("<8I", sim.uc.mem_read(WINDOW_VA, 0x20))
    if header != (HEADER_MAGIC, 12, 3, 3, 3, 3, 3, 3):
        raise SystemExit(f"back-to-back atomic counter/latch mismatch: {header!r}")
    if [tuple_words(sim.uc, i)[0] for i in range(3)] != [1, 2, 3]:
        raise SystemExit("nonzero latch did not saturate after its first three claims")
    if [tuple_words(sim.uc, 3 + i)[0] for i in range(3)] != [0, 4, 8]:
        raise SystemExit("code-0 latch did not retain its first three stalled calls")
    if [tuple_words(sim.uc, 6 + i)[0] for i in range(4)] != [8, 9, 10, 11]:
        raise SystemExit("ring wrap/index monotonicity mismatch after 12 calls")
    if sim.dev_mem_opens != 1 or len(sim.mmap_calls) != 2:
        raise SystemExit(
            f"ON must use one /dev/mem fd and two distinct mappings; "
            f"opens={sim.dev_mem_opens}, maps={sim.mmap_calls}"
        )
    print("Unicorn back-to-back PASS: 12 LDREX/STREX calls, monotonic indices, latch saturation, ring wrap")

    # The actual OFF lifecycle restores the site, drains twice, compares all trampoline bytes,
    # checks slack, dumps telemetry, then clears the owned 0x280-byte window.
    lifecycle(sim, off_entry, False)
    stock_bytes = struct.pack("<I", HOOK_STOCK)
    if bytes(sim.uc.mem_read(HOOK_VA, 4)) != stock_bytes:
        raise SystemExit("OFF did not restore the exact 4 stock bytes")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("OFF did not clear the full 0x280-byte window")
    log = bytes(sim.logs.get("/tmp_bt/wall_b1_gate_trace.log", b"")).decode(
        "ascii", errors="replace")
    required_log = (
        "wall_b1_gate_trace total_calls_drain1=0x0000000c",
        "wall_b1_gate_trace total_calls_drain2=0x0000000c",
        "wall_b1_gate_trace trampoline_readback=PASS",
        "wall_b1_gate_trace unused_slack=PASS",
        "wall_b1_gate_trace status=PASS stock_restored",
    )
    missing = [line for line in required_log if line not in log]
    if missing:
        raise SystemExit(f"OFF lifecycle logs missing required results: {missing}")
    if sim.dev_mem_opens != 2 or len(sim.nanosleeps) != 2 or \
            sim.nanosleeps != [(0, 50000000), (0, 50000000)]:
        raise SystemExit("OFF did not reuse one descriptor and perform two 50ms drains")
    print("Unicorn OFF lifecycle PASS: stock byte-exact restore, two 50ms drains, full readback, slack, zero")
    print(f"Unicorn gates PASS: {len(cases)} r5 cases + {12} consecutive calls + ON/OFF lifecycle")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--firmware", type=Path, default=FW_PATH)
    ap.add_argument("--module", type=Path, default=MOD_PATH)
    ap.add_argument("--trampoline", type=Path, default=TRAMP_PATH)
    args = ap.parse_args(argv)
    return test(args.firmware, args.module, args.trampoline)


if __name__ == "__main__":
    raise SystemExit(main())
