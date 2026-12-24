#!/usr/bin/env python3
"""Unicorn checks for the Wall B1 funnel trace module and trampoline."""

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
MOD_PATH = WORKSPACE / "WallB1FunnelTrace.mod"
TRAMP_PATH = HERE / "build" / "wall_b1_funnel_trace_trampoline.bin"
FW_PATH = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
HOOK_VA = 0x63930BC4
HOOK_CONTINUE = 0x63930BC8
HOOK_STOCK = 0x4FF0E92D
HOOK_PAGE = HOOK_VA & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_BASE_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_PA = WINDOW_BASE_PAGE - 0x60000000
WINDOW_MAP_LEN = 0x2000
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
HEADER_MAGIC = 0x46544257
HEADER_SIZE = 0x20
LATCH_COUNT = 4
RING_OFF = 0xA0
RING_COUNT = 4
STATE_VA = 0x64653A78
SEL1_VA = 0x641F0830
P0_VA = 0x641EF4F4
P1_VA = 0x641EF500
CALLER_A = 0x638E616C
CALLER_A_BL = 0x638E61BE
CALLER_A_LR = 0x638E61C3
CALLER_B = 0x638E6214
CALLER_B_BL = 0x638E626A
CALLER_B_LR = 0x638E626F
SELF_LR = 0x63931621

MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
GPRS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
REGS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR,
)


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit(f"short module: {path}")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or flags != 0 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Funnel Trace":
        raise SystemExit("SMOD identity mismatch")
    if bss or hooks or on != off or not (on & 1) or code_size != len(code) or \
            fnv1a(code) != checksum:
        raise SystemExit("SMOD execution layout or FNV mismatch")
    return code, on, off


def word_bytes(value: int) -> bytes:
    return struct.pack("<I", value & 0xFFFFFFFF)


class Simulator:
    def __init__(self, firmware: bytes, module_code: bytes, trampoline: bytes):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.mapped: set[int] = set()
        self.paths: dict[int, str] = {}
        self.next_fd = 10
        self.dev_mem_fds: set[int] = set()
        self.logs: dict[str, bytearray] = {}
        self.mmap_calls: list[tuple[int, int, int]] = []
        self.dev_mem_opens = 0
        self.nanosleeps: list[tuple[int, int]] = []
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.stop_at_hook = False
        self.hook_entry: dict[int, int] | None = None
        self.hook_sp = 0
        self.continue_entry: dict[int, int] | None = None
        self.continue_sp = 0
        self.continue_branch_target = 0
        self.wrapper_stack_snapshot: bytes | None = None
        self.wrapper_stack_address = 0
        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(CALL_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)
        self.map(HOOK_PAGE, PAGE_SIZE)
        hook_offset = HOOK_PAGE - FW_BASE
        self.uc.mem_write(HOOK_PAGE, firmware[hook_offset:hook_offset + PAGE_SIZE])
        self.map(CALLER_A & ~0xFFF, PAGE_SIZE)
        self.map(WINDOW_BASE_PAGE, WINDOW_MAP_LEN)
        window_offset = WINDOW_BASE_PAGE - FW_BASE
        self.uc.mem_write(WINDOW_BASE_PAGE,
                          firmware[window_offset:window_offset + WINDOW_MAP_LEN])
        for va in (STATE_VA, SEL1_VA, P0_VA, P1_VA):
            self.map(va & ~0xFFF, PAGE_SIZE)
        self.uc.mem_write(STATE_VA, word_bytes(0))
        self.uc.mem_write(SEL1_VA, word_bytes(0))
        self.uc.mem_write(P0_VA, word_bytes(0))
        self.uc.mem_write(P1_VA, word_bytes(0))
        self.trampoline = trampoline
        self.wrapper_stubs(firmware)
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)

    def map(self, address: int, length: int) -> None:
        start = address & ~(PAGE_SIZE - 1)
        end = align(address + length)
        for page in range(start, end, PAGE_SIZE):
            if page in self.mapped:
                continue
            self.uc.mem_map(page, PAGE_SIZE, UC_PROT_ALL)
            self.mapped.add(page)

    def wrapper_stubs(self, firmware: bytes) -> None:
        # Keep the real prologue, r7/r8 moves, and BL instruction bytes at the
        # verified addresses; fill unrelated wrapper work with NOPs.
        for start, call, mov_r7_off, mov_r8_off in (
            (CALLER_A, CALLER_A_BL, 0x06, 0x0C),
            (CALLER_B, CALLER_B_BL, 0x08, 0x10),
        ):
            length = call + 4 - start
            code = bytearray(b"\x00\xbf" * (length // 2))
            off = start - FW_BASE
            prefix = firmware[off:off + 8]
            if prefix[:6] != bytes.fromhex("2d e9 f0 4f 8b b0"):
                raise SystemExit(f"wrapper prologue mismatch at {start:#x}: {prefix.hex()}")
            code[:6] = prefix[:6]
            code[mov_r7_off:mov_r7_off + 2] = bytes.fromhex("0f 46")
            code[mov_r8_off:mov_r8_off + 2] = bytes.fromhex("80 46")
            selector_load = call - start - 2
            code[selector_load:selector_load + 2] = bytes.fromhex("14 20")
            call_off = call - FW_BASE
            code[call - start:call - start + 4] = firmware[call_off:call_off + 4]
            self.uc.mem_write(start, bytes(code))

    def _reg(self, reg: int) -> int:
        return self.uc.reg_read(reg) & 0xFFFFFFFF

    def _cstring(self, address: int) -> str:
        out = bytearray()
        while len(out) < 256:
            byte = self.uc.mem_read(address + len(out), 1)[0]
            if byte == 0:
                return out.decode("ascii", errors="replace")
            out.append(byte)
        return out.decode("ascii", errors="replace")

    def _syscall(self, address: int) -> None:
        number = self._reg(UC_ARM_REG_R7)
        r0 = self._reg(UC_ARM_REG_R0)
        r1 = self._reg(UC_ARM_REG_R1)
        r2 = self._reg(UC_ARM_REG_R2)
        result = 0
        if number == 5:
            path = self._cstring(r0)
            if path == "/dev/mem":
                self.dev_mem_opens += 1
                fd = self.next_fd
                self.next_fd += 1
                self.dev_mem_fds.add(fd)
                self.paths[fd] = path
                result = fd
            elif path == "/tmp_bt/wall_b1_funnel_trace.log":
                fd = self.next_fd
                self.next_fd += 1
                self.paths[fd] = path
                self.logs.setdefault(path, bytearray())
                result = fd
            else:
                self.error = f"unexpected open path {path!r}"
                result = (-2) & 0xFFFFFFFF
        elif number == 4:
            fd = r0
            path = self.paths.get(fd)
            payload = bytes(self.uc.mem_read(r1, r2))
            if path != "/tmp_bt/wall_b1_funnel_trace.log":
                self.error = f"write on unexpected fd {fd} path={path!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[path].extend(payload)
                result = r2
        elif number == 6:
            self.paths.pop(r0, None)
        elif number == 192:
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
        elif number == 91:
            result = 0
        elif number == 162:
            sec, nsec = struct.unpack("<II", self.uc.mem_read(r0, 8))
            self.nanosleeps.append((sec, nsec))
            result = 0
        else:
            self.error = f"unexpected syscall {number} at {address:#x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _code_hook(self, uc: Uc, address: int, size: int, _user_data) -> None:
        canonical = address & ~1
        if canonical == RETURN_SENTINEL:
            self.return_seen = True
            uc.emu_stop()
            return
        if canonical == HOOK_VA and self.stop_at_hook:
            self.hook_entry = {reg: self._reg(reg) for reg in GPRS}
            self.hook_sp = self._reg(UC_ARM_REG_SP)
            self.wrapper_stack_address = self.hook_sp
            self.wrapper_stack_snapshot = bytes(uc.mem_read(self.hook_sp, 0x80))
        if canonical == HOOK_CONTINUE:
            self.continue_entry = {reg: self._reg(reg) for reg in GPRS}
            self.continue_sp = self._reg(UC_ARM_REG_SP)
            self.continue_branch_target = canonical
            uc.emu_stop()
            return
        if size == 2:
            halfword = struct.unpack("<H", uc.mem_read(address, 2))[0]
            if (halfword & 0xFF00) == 0xDF00:
                self.resume_cpsr = self._reg(UC_ARM_REG_CPSR)
                self._syscall(address)
                self.resume_pc = address + 2
                uc.emu_stop()

    def run_until(self, entry: int, stop_at_hook: bool, *,
                  max_instructions: int = 2_000_000) -> None:
        self.return_seen = False
        self.stop_at_hook = stop_at_hook
        self.hook_entry = None
        self.continue_entry = None
        self.resume_pc = None
        self.resume_cpsr = None
        start = entry | 1
        try:
            for _ in range(128):
                self.resume_pc = None
                self.resume_cpsr = None
                self.uc.emu_start(start, RETURN_SENTINEL, count=max_instructions)
                pc = self._reg(UC_ARM_REG_PC) & ~1
                if pc == RETURN_SENTINEL:
                    self.return_seen = True
                if self.continue_entry is not None or self.return_seen:
                    break
                if self.resume_pc is None or self.resume_cpsr is None:
                    raise RuntimeError("execution stopped without a modeled syscall/target")
                self.uc.reg_write(UC_ARM_REG_CPSR, self.resume_cpsr)
                self.uc.reg_write(UC_ARM_REG_PC, self.resume_pc)
                start = self.resume_pc | 1
            else:
                raise RuntimeError("too many syscall restarts")
        except Exception as exc:
            pc = self._reg(UC_ARM_REG_PC)
            cpsr = self._reg(UC_ARM_REG_CPSR)
            raise SystemExit(
                f"Unicorn stopped at PC={pc:#010x} CPSR={cpsr:#010x}: {exc}"
            ) from exc
        if self.error:
            raise SystemExit(self.error)


def lifecycle(sim: Simulator, entry_offset: int, on: bool) -> None:
    sim.uc.reg_write(UC_ARM_REG_SP, MODULE_STACK + 0x8000)
    sim.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
    sim.uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
    sim.continue_entry = None
    sim.run_until(MODULE_BASE + (entry_offset & ~1), False)
    if not sim.return_seen:
        raise SystemExit("module lifecycle did not return to sentinel")


def make_inputs(ordinal: int, table_idx: int, row_idx: int) -> dict[int, int]:
    values = {
        UC_ARM_REG_R0: table_idx,
        UC_ARM_REG_R1: row_idx,
        UC_ARM_REG_R2: 0x22220000 + ordinal,
        UC_ARM_REG_R3: 0x33330000 + ordinal,
        UC_ARM_REG_R4: 0x44440000 + ordinal,
        UC_ARM_REG_R5: 0x55550000 + ordinal,
        UC_ARM_REG_R6: 0x66660000 + ordinal,
        UC_ARM_REG_R7: 0x77770000 + ordinal,
        UC_ARM_REG_R8: 0x88880000 + ordinal,
        UC_ARM_REG_R9: 0x99990000 + ordinal,
        UC_ARM_REG_R10: 0xAAAA0000 + ordinal,
        UC_ARM_REG_R11: 0xBBBB0000 + ordinal,
        UC_ARM_REG_R12: 0xCCCC0000 + ordinal,
        UC_ARM_REG_LR: 0xD0000000 + ordinal,
    }
    return {reg: value & 0xFFFFFFFF for reg, value in values.items()}


def pattern_bytes(seed: int, length: int) -> bytes:
    return bytes(((seed + i * 13) & 0xFF) for i in range(length))


def prepare_call(sim: Simulator, inputs: dict[int, int], caller_lr: int,
                 direct: bool) -> int:
    top = CALL_STACK + 0x7000
    sim.uc.mem_write(top - 0x100, pattern_bytes(caller_lr, 0x200))
    for reg, value in inputs.items():
        sim.uc.reg_write(reg, value)
    if direct:
        sp_entry = top
        sim.uc.reg_write(UC_ARM_REG_SP, sp_entry)
        sim.uc.reg_write(UC_ARM_REG_LR, caller_lr | 1)
    else:
        sim.uc.reg_write(UC_ARM_REG_SP, top)
        sim.uc.reg_write(UC_ARM_REG_LR, caller_lr | 1)
        sp_entry = top - 0x50
    sim.uc.mem_write(sp_entry, pattern_bytes((caller_lr >> 4) & 0xFF, 0x80))
    if not direct:
        # The wrapper's push.w saves the incoming outer LR at sp_entry + 0x4c.
        sim.uc.mem_write(sp_entry + 0x4C, word_bytes(caller_lr | 1))
    return sp_entry


def call_wrapper(sim: Simulator, start: int, selector: int, ordinal: int,
                 caller_lr: int) -> dict[str, object]:
    table_idx = 0x12340000 | (0x5000 + ordinal)
    row_idx = 0x56780000 | (0x6000 + ordinal)
    inputs = make_inputs(ordinal, table_idx, row_idx)
    sp_entry = prepare_call(sim, inputs, caller_lr, direct=False)
    # The synthetic wrapper keeps the real prologue and call instruction. Its
    # one call-site load is replaced by MOVS r0,#selector for deterministic input.
    call_addr = CALLER_A_BL if start == CALLER_A else CALLER_B_BL
    sim.uc.mem_write(call_addr - 2, bytes((selector & 0xFF, 0x20)))
    remove_cache = getattr(sim.uc, "ctl_remove_cache", None)
    if remove_cache is not None:
        remove_cache(start, call_addr + 4)
    sim.uc.reg_write(UC_ARM_REG_SP, CALL_STACK + 0x7000)
    sim.uc.reg_write(UC_ARM_REG_LR, caller_lr | 1)
    sim.uc.reg_write(UC_ARM_REG_R0, table_idx)
    sim.uc.reg_write(UC_ARM_REG_R1, row_idx)
    for reg in (UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
                UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12):
        sim.uc.reg_write(reg, inputs[reg])
    # Seed the complete caller-owned stack region before push/sub execute.
    sim.uc.mem_write(CALL_STACK + 0x6F00, pattern_bytes(ordinal * 7, 0x300))
    sim.hook_entry = None
    sim.continue_entry = None
    sim.wrapper_stack_snapshot = None
    sim.stop_at_hook = True
    sim.run_until(start, True)
    if sim.hook_entry is None or sim.continue_entry is None:
        raise SystemExit(f"wrapper call at {start:#x} did not reach continuation")
    result = inspect_call(sim, selector, ordinal, sp_entry=sp_entry,
                          expected_lr=CALLER_A_LR if start == CALLER_A else CALLER_B_LR,
                          expected_outer_lr=caller_lr | 1,
                          expected_r8=table_idx, expected_r7=row_idx)
    result["callsite"] = call_addr
    return result


def call_self(sim: Simulator, selector: int, ordinal: int) -> dict[str, object]:
    inputs = make_inputs(ordinal, 0x11110000 + ordinal, 0x22220000 + ordinal)
    sp_entry = prepare_call(sim, inputs, SELF_LR, direct=True)
    sim.uc.reg_write(UC_ARM_REG_R0, selector)
    sim.uc.reg_write(UC_ARM_REG_LR, SELF_LR | 1)
    sim.hook_entry = None
    sim.continue_entry = None
    sim.wrapper_stack_snapshot = None
    sim.stop_at_hook = True
    sim.run_until(HOOK_VA, True)
    if sim.hook_entry is None or sim.continue_entry is None:
        raise SystemExit("self-call did not reach continuation")
    result = inspect_call(sim, selector, ordinal, sp_entry=sp_entry,
                          expected_lr=SELF_LR | 1, expected_outer_lr=None,
                          expected_r8=None, expected_r7=None)
    result["callsite"] = 0x6393161C
    return result


def inspect_call(sim: Simulator, selector: int, ordinal: int,
                 sp_entry: int | None, expected_lr: int,
                 expected_outer_lr: int | None,
                 expected_r8: int | None,
                 expected_r7: int | None) -> dict[str, object]:
    before = sim.hook_entry
    after = sim.continue_entry
    assert before is not None and after is not None
    entry_sp = sim.hook_sp if sp_entry is None else sp_entry
    if sim.hook_sp != entry_sp:
        raise SystemExit(f"entry SP mismatch: {sim.hook_sp:#x} != {entry_sp:#x}")
    for reg in GPRS:
        if before[reg] != after[reg]:
            raise SystemExit(f"register {reg} changed across trampoline: {before[reg]:#x} -> {after[reg]:#x}")
    if before[UC_ARM_REG_LR] != expected_lr:
        raise SystemExit(f"LR at hook {before[UC_ARM_REG_LR]:#x} != {expected_lr:#x}")
    if sim.continue_sp != entry_sp - 0x24:
        raise SystemExit(f"SP at continuation {sim.continue_sp:#x} != {entry_sp - 0x24:#x}")
    if sim.continue_branch_target != HOOK_CONTINUE:
        raise SystemExit(f"branch destination {sim.continue_branch_target:#x} != {HOOK_CONTINUE:#x}")
    pushed = struct.unpack("<9I", sim.uc.mem_read(sim.continue_sp, 0x24))
    expected_push = tuple(before[reg] for reg in (
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_LR,
    ))
    if pushed != expected_push:
        raise SystemExit(f"replayed push mismatch: {pushed!r} != {expected_push!r}")
    if selector != 0x14 and selector != 0x15:
        raise SystemExit("internal harness error: telemetry call inspector only handles selectors 0x14/0x15")

    # The caller checks semantic tuple placement separately; here inspect the
    # newest matching entry found in latch/ring by this global call ordinal.
    all_tuples = [tuple_words(sim, WINDOW_VA + 0x20 + slot * 0x20)
                  for slot in range(LATCH_COUNT)]
    all_tuples += [tuple_words(sim, WINDOW_VA + RING_OFF + slot * 0x20)
                   for slot in range(RING_COUNT)]
    record = next((row for row in all_tuples if row[0] == ordinal and row[1] == selector), None)
    if record is None:
        header = struct.unpack("<8I", sim.uc.mem_read(WINDOW_VA, 0x20))
        raise SystemExit(
            f"no telemetry tuple for call_idx={ordinal} sel={selector:#x}; "
            f"header={header!r}; tuples={all_tuples!r}"
        )
    if record[2] != expected_lr:
        raise SystemExit(f"lr_funnel tuple mismatch {record[2]:#x} != {expected_lr:#x}")
    if expected_outer_lr is None:
        if record[3] != 0 or record[4] != 0:
            raise SystemExit("self-call context guard did not zero caller_lr/wrapper_r8_r7")
    else:
        if record[3] != expected_outer_lr:
            raise SystemExit(f"caller_lr tuple mismatch {record[3]:#x} != {expected_outer_lr:#x}")
        expected_pack = ((expected_r8 & 0xFFFF) << 16) | (expected_r7 & 0xFFFF)
        if record[4] != expected_pack:
            raise SystemExit(f"wrapper_r8_r7 tuple mismatch {record[4]:#x} != {expected_pack:#x}")
    if sim.wrapper_stack_snapshot is not None and \
            bytes(sim.uc.mem_read(sim.wrapper_stack_address, 0x80)) != sim.wrapper_stack_snapshot:
        raise SystemExit("caller stack bytes changed during trampoline")
    return {
        "call_idx": record[0], "selector": record[1], "lr": record[2],
        "caller_lr": record[3], "wrapper_r8_r7": record[4],
        "entry_sp": entry_sp, "exit_sp": sim.continue_sp,
    }


def direct_fast(sim: Simulator, selector: int, ordinal: int) -> None:
    inputs = make_inputs(ordinal, 0x33330000 + ordinal, 0x44440000 + ordinal)
    sp_entry = prepare_call(sim, inputs, SELF_LR, direct=True)
    sim.uc.reg_write(UC_ARM_REG_R0, selector)
    sim.uc.reg_write(UC_ARM_REG_LR, SELF_LR | 1)
    before = bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100))
    sim.hook_entry = None
    sim.continue_entry = None
    sim.stop_at_hook = True
    sim.run_until(HOOK_VA, True)
    if sim.hook_entry is None or sim.continue_entry is None:
        raise SystemExit(f"fast path {selector:#x} did not reach continuation")
    for reg in GPRS:
        if sim.hook_entry[reg] != sim.continue_entry[reg]:
            raise SystemExit(f"fast path changed register {reg}")
    if sim.continue_sp != sp_entry - 0x24:
        raise SystemExit("fast path SP replay mismatch")
    if sim.continue_branch_target != HOOK_CONTINUE:
        raise SystemExit("fast path branch target mismatch")
    pushed = struct.unpack("<9I", sim.uc.mem_read(sim.continue_sp, 0x24))
    expected = tuple(sim.hook_entry[reg] for reg in (
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_LR,
    ))
    if pushed != expected:
        raise SystemExit("fast path did not replay exact displaced push")
    if bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100)) != before:
        raise SystemExit("fast path touched latch/ring tuples")
    print(f"Unicorn fast path PASS: r0={selector:#x}, no tuple writes")


def tuple_words(sim: Simulator, address: int) -> tuple[int, ...]:
    return struct.unpack("<8I", sim.uc.mem_read(address, 0x20))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--firmware", type=Path, default=FW_PATH)
    parser.add_argument("--module", type=Path, default=MOD_PATH)
    parser.add_argument("--trampoline", type=Path, default=TRAMP_PATH)
    args = parser.parse_args(argv)
    if not args.selftest:
        parser.error("--selftest is required")

    firmware = args.firmware.read_bytes()
    code, on_entry, off_entry = parse_module(args.module)
    trampoline = args.trampoline.read_bytes()
    if not 0 < len(trampoline) <= 0x140 or len(trampoline) & 3:
        raise SystemExit(f"trampoline length invalid: {len(trampoline)}")
    sim = Simulator(firmware, code, trampoline)
    cpu_model = getattr(sim.uc, "ctl_set_cpu_model", None)
    if cpu_model is not None:
        try:
            from unicorn import UC_CPU_ARM_CORTEX_A5
            cpu_model(UC_CPU_ARM_CORTEX_A5)
        except Exception:
            pass

    # Exercise the actual module's ON precheck, scratch install, and hook store.
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("test fixture hook is not stock")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("test fixture window is not zero")
    lifecycle(sim, on_entry, True)
    site_word = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    installed = bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline)))
    if installed != trampoline:
        mismatch = next((i for i, (a, b) in enumerate(zip(installed, trampoline)) if a != b), None)
        raise SystemExit(
            f"ON trampoline byte image differs from builder at {mismatch}: "
            f"installed={installed[mismatch:mismatch + 8].hex() if mismatch is not None else ''} "
            f"expected={trampoline[mismatch:mismatch + 8].hex() if mismatch is not None else ''}; "
            f"log={bytes(sim.logs.get('/tmp_bt/wall_b1_funnel_trace.log', b'')).decode('ascii', errors='replace')}"
        )
    if site_word == HOOK_STOCK:
        raise SystemExit("ON did not install the B.W hook")
    if struct.unpack("<I", sim.uc.mem_read(WINDOW_VA, 4))[0] != HEADER_MAGIC:
        raise SystemExit("ON did not write WBTF header magic")
    print(f"Unicorn lifecycle ON PASS: hook={site_word:#010x}, trampoline={len(trampoline)} B")

    # Call matrix: both wrapper funnels with all four r0 classes, then the
    # recursive self-call for both telemetry selectors.
    call_specs = [
        ("wrapper_a", CALLER_A, 0x14, CALLER_A_LR, 0xABCD1001),
        ("wrapper_a", CALLER_A, 0x15, CALLER_A_LR, 0xABCD1001),
        ("fast_a", CALLER_A, 0x1A, CALLER_A_LR, 0xABCD1001),
        ("fast_a", CALLER_A, 0x05, CALLER_A_LR, 0xABCD1001),
        ("wrapper_b", CALLER_B, 0x14, CALLER_B_LR, 0xABCD2001),
        ("wrapper_b", CALLER_B, 0x15, CALLER_B_LR, 0xABCD2001),
        ("fast_b", CALLER_B, 0x1A, CALLER_B_LR, 0xABCD2001),
        ("fast_b", CALLER_B, 0x05, CALLER_B_LR, 0xABCD2001),
    ]
    expected_by_call: dict[int, dict[str, int]] = {}
    call_idx = 0
    slow_count = 0
    fast_count = {0x1A: 0, 0x05: 0}
    for label, start, selector, lr, caller_lr in call_specs:
        # Distinct changing samples make the tuple's source words observable.
        state = 0xA0000000 | call_idx
        sel1 = 0xB0000000 | call_idx
        p0 = 0xC0000000 | (0x100 + call_idx)
        p1 = 0xD0000000 | (0x200 + call_idx)
        for va, val in ((STATE_VA, state), (SEL1_VA, sel1), (P0_VA, p0), (P1_VA, p1)):
            sim.uc.mem_write(va, word_bytes(val))
        if selector in (0x14, 0x15):
            result = call_wrapper(sim, start, selector, call_idx, caller_lr)
            expected_by_call[call_idx] = {
                "selector": selector,
                "caller_lr": caller_lr | 1,
                "wrapper_r8_r7": ((0x5000 + call_idx) << 16) | (0x6000 + call_idx),
                "state": state,
                "sel1": sel1,
                "packed": (((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF)),
            }
            slow_count += 1
            print(
                f"Unicorn case PASS: {label} r0={selector:#x} lr={lr:#x} "
                f"call_idx={call_idx} caller={caller_lr | 1:#x}"
            )
        else:
            direct_fast(sim, selector, call_idx)
            fast_count[selector] += 1
        call_idx += 1

    for selector in (0x14, 0x15):
        for repeat in range(2):
            ordinal = call_idx
            state = 0xA0000000 | ordinal
            sel1 = 0xB0000000 | ordinal
            p0 = 0xC0000000 | (0x100 + ordinal)
            p1 = 0xD0000000 | (0x200 + ordinal)
            for va, val in ((STATE_VA, state), (SEL1_VA, sel1), (P0_VA, p0), (P1_VA, p1)):
                sim.uc.mem_write(va, word_bytes(val))
            start = CALLER_A if repeat == 0 else CALLER_B
            caller_lr = 0xABCD3001 if repeat == 0 else 0xABCD4001
            result = call_wrapper(sim, start, selector, ordinal, caller_lr)
            expected_by_call[ordinal] = {
                "selector": selector,
                "caller_lr": caller_lr | 1,
                "wrapper_r8_r7": ((0x5000 + ordinal) << 16) | (0x6000 + ordinal),
                "state": state,
                "sel1": sel1,
                "packed": (((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF)),
            }
            slow_count += 1
            print(
                f"Unicorn repeated PASS: wrapper_{'a' if repeat == 0 else 'b'} "
                f"r0={selector:#x} call_idx={ordinal}"
            )
            call_idx += 1

    # Self-call: its LR is not one of the two wrapper LR values, so both
    # wrapper-context fields must remain zero.
    for selector in (0x14, 0x15):
        ordinal = call_idx
        state = 0xA0000000 | ordinal
        sel1 = 0xB0000000 | ordinal
        p0 = 0xC0000000 | (0x100 + ordinal)
        p1 = 0xD0000000 | (0x200 + ordinal)
        for va, val in ((STATE_VA, state), (SEL1_VA, sel1), (P0_VA, p0), (P1_VA, p1)):
            sim.uc.mem_write(va, word_bytes(val))
        call_self(sim, selector, ordinal)
        expected_by_call[ordinal] = {
            "selector": selector, "caller_lr": 0, "wrapper_r8_r7": 0,
            "state": state, "sel1": sel1,
            "packed": (((p0 & 0xFFFF) << 16) | (p1 & 0xFFFF)),
        }
        slow_count += 1
        print(f"Unicorn self-call PASS: r0={selector:#x} lr={SELF_LR:#x} call_idx={ordinal}")
        call_idx += 1

    if slow_count < 10:
        raise SystemExit(f"back-to-back slow calls below 10: {slow_count}")
    header = struct.unpack("<8I", sim.uc.mem_read(WINDOW_VA, HEADER_SIZE))
    expected_total = call_idx
    expected_14 = sum(row["selector"] == 0x14 for row in expected_by_call.values())
    expected_15 = sum(row["selector"] == 0x15 for row in expected_by_call.values())
    if header != (HEADER_MAGIC, expected_total, expected_14, expected_15,
                  fast_count[0x1A], fast_count[0x05], LATCH_COUNT, slow_count):
        raise SystemExit(f"counter/header mismatch: {header!r}")
    if header[6] != LATCH_COUNT:
        raise SystemExit(f"write-once latch did not saturate at {LATCH_COUNT}: {header[6]}")
    if header[7] != slow_count:
        raise SystemExit(f"ring sequence mismatch: {header[7]} != {slow_count}")

    latch = [tuple_words(sim, WINDOW_VA + 0x20 + i * 0x20)
             for i in range(LATCH_COUNT)]
    ring = [tuple_words(sim, WINDOW_VA + RING_OFF + i * 0x20)
            for i in range(RING_COUNT)]
    expected_latch_calls = list(expected_by_call)[:LATCH_COUNT]
    # `expected_by_call` is insertion ordered by actual slow-call order.
    for slot, ordinal in enumerate(expected_latch_calls):
        row = latch[slot]
        expected = expected_by_call[ordinal]
        if row[0] != ordinal or row[1] != expected["selector"]:
            raise SystemExit(f"latch tuple {slot} call/selector mismatch: {row}")
        if row[3] != expected["caller_lr"] or row[4] != expected["wrapper_r8_r7"]:
            raise SystemExit(f"latch tuple {slot} wrapper context mismatch: {row}")
        if row[5:] != (expected["state"], expected["sel1"], expected["packed"]):
            raise SystemExit(f"latch tuple {slot} sample fields mismatch: {row}")

    slow_ordinals = list(expected_by_call)
    expected_ring_ordinals = slow_ordinals[-4:]
    for chronological, ordinal in enumerate(expected_ring_ordinals,
                                             start=slow_count - RING_COUNT):
        expected = expected_by_call[ordinal]
        row = ring[chronological & 3]
        if row[0] != ordinal or row[1] != expected["selector"] or \
                row[3] != expected["caller_lr"] or row[4] != expected["wrapper_r8_r7"] or \
                row[5:] != (expected["state"], expected["sel1"], expected["packed"]):
            raise SystemExit(f"ring chronology/tuple mismatch at call_idx={ordinal}: {row}")
    latch_call_ids = [row[0] for row in latch]
    if latch_call_ids != sorted(latch_call_ids):
        raise SystemExit(f"write-once latch call_idx is not monotonic: {latch_call_ids}")
    print(
        f"Unicorn counters PASS: total={header[1]} sel14={header[2]} sel15={header[3]} "
        f"sel1a={header[4]} other={header[5]} latch={header[6]} ring_seq={header[7]}"
    )
    print(f"Unicorn latch/ring PASS: latch={LATCH_COUNT} call_idx={latch_call_ids}, ring chronological={expected_ring_ordinals}")

    # OFF restores the one-word hook, drains, checks full trampoline/slack,
    # dumps the telemetry, and clears all 0x280 bytes.
    lifecycle(sim, off_entry, False)
    off_log = bytes(sim.logs.get("/tmp_bt/wall_b1_funnel_trace.log", b"")).decode("ascii")
    required = (
        "wall_b1_funnel_trace precheck=PASS stock_hook zero_0x280",
        "wall_b1_funnel_trace armed=PASS telemetry_only",
        "wall_b1_funnel_trace off_hook_raw=0x",
        "wall_b1_funnel_trace off_hook_after=0x4ff0e92d",
        "wall_b1_funnel_trace trampoline_readback=PASS",
        "wall_b1_funnel_trace unused_slack=PASS",
        "wall_b1_funnel_trace header_magic=PASS",
        "wall_b1_funnel_trace drain_ok=PASS",
        "wall_b1_funnel_trace status=PASS stock_restored",
    )
    missing = [item for item in required if item not in off_log]
    if missing:
        raise SystemExit(f"OFF log missing expected lifecycle lines: {missing}\n{off_log}")
    if "wall_b1_funnel_trace first_14_15 index=00000000" not in off_log or \
            "wall_b1_funnel_trace rolling_ring index=00000000" not in off_log:
        raise SystemExit("OFF log omitted first_14_15 or rolling_ring tuples")
    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("OFF did not restore stock hook")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("OFF did not zero all window bytes")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"OFF drain sleep mismatch: {sim.nanosleeps!r}")
    if sim.dev_mem_opens != 2:
        raise SystemExit(f"expected one /dev/mem open per ON/OFF call, got {sim.dev_mem_opens}")
    print("Unicorn lifecycle OFF PASS: restore, 2x50ms drain, readback, slack, dump, zero")
    print(f"Unicorn selftest PASS: {call_idx} calls; {slow_count} telemetry calls; 2 fast classes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
