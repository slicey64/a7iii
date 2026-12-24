#!/usr/bin/env python3
"""Unicorn lifecycle and call-contract checks for WallB1TeardownTrace.mod."""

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
MOD_PATH = WORKSPACE / "WallB1TeardownTrace.mod"
TRAMP_PATH = HERE / "build" / "wall_b1_teardown_trace_trampoline.bin"
FW_PATH = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x6393018C
HOOK_CONTINUE = 0x63930190
HOOK_STOCK = 0x41F0E92D
HOOK_PAGE = HOOK_VA & ~0xFFF
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_BASE_PAGE = WINDOW_VA & ~0xFFF
WINDOW_MAP_LEN = 0x2000
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
HEADER_MAGIC = 0x54444257
HEADER_SIZE = 0x20
TUPLE_SIZE = 0x20
LATCH_COUNT = 4
RING_OFF = 0xA0
RING_COUNT = 4
STATE_VA = 0x64653A78
SEL1_VA = 0x641F0830
P0_VA = 0x641EF4F4
P1_VA = 0x641EF500
MODULE_BASE = 0x20000000
MODULE_STACK = 0x0FE00000
CALL_STACK = 0x0FF00000
RETURN_SENTINEL = 0x2FFF0000
PAGE_SIZE = 0x1000
LOG_PATH = "/tmp_bt/wall_b1_teardown_trace.log"
GPRS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_LR,
)
PUSHED = (
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_LR,
)


def align(value: int, boundary: int = PAGE_SIZE) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def word_bytes(value: int) -> bytes:
    return struct.pack("<I", value & 0xFFFFFFFF)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def parse_module(path: Path) -> tuple[bytes, int, int]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit(f"short module: {path}")
    fields = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = fields
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or flags != 0 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Teardown Trace":
        raise SystemExit("SMOD identity mismatch")
    if bss or hooks or on != off or not (on & 1) or code_size != len(code) or \
            fnv1a(code) != checksum:
        raise SystemExit("SMOD execution layout or FNV mismatch")
    return code, on, off


class Simulator:
    def __init__(self, firmware: bytes, module_code: bytes):
        if len(firmware) != FW_SIZE:
            raise SystemExit(f"firmware length mismatch: {len(firmware)}")
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
        self.mapped: set[int] = set()
        self.next_fd = 10
        self.paths: dict[int, str] = {}
        self.dev_mem_fds: set[int] = set()
        self.logs: dict[str, bytearray] = {}
        self.mmap_calls: list[tuple[int, int, int]] = []
        self.nanosleeps: list[tuple[int, int]] = []
        self.error: str | None = None
        self.resume_pc: int | None = None
        self.resume_cpsr: int | None = None
        self.return_seen = False
        self.continue_state: dict[str, object] | None = None
        self.uc.hook_add(UC_HOOK_CODE, self._code_hook)

        self.map(MODULE_BASE, align(len(module_code)))
        self.uc.mem_write(MODULE_BASE, module_code)
        self.map(MODULE_STACK, 0x10000)
        self.map(CALL_STACK, 0x10000)
        self.map(RETURN_SENTINEL, PAGE_SIZE)

        self.map(HOOK_PAGE, PAGE_SIZE)
        hook_offset = HOOK_PAGE - FW_BASE
        self.uc.mem_write(HOOK_PAGE, firmware[hook_offset:hook_offset + PAGE_SIZE])
        self.map(WINDOW_BASE_PAGE, WINDOW_MAP_LEN)
        window_offset = WINDOW_BASE_PAGE - FW_BASE
        self.uc.mem_write(
            WINDOW_BASE_PAGE, firmware[window_offset:window_offset + WINDOW_MAP_LEN]
        )
        for address in (STATE_VA, SEL1_VA, P0_VA, P1_VA):
            self.map(address & ~0xFFF, PAGE_SIZE)
        self.uc.mem_write(STATE_VA, word_bytes(0))
        self.uc.mem_write(SEL1_VA, word_bytes(0))
        self.uc.mem_write(P0_VA, word_bytes(0))
        self.uc.mem_write(P1_VA, word_bytes(0))

    def map(self, address: int, length: int) -> None:
        start = address & ~(PAGE_SIZE - 1)
        end = align(address + length)
        for page in range(start, end, PAGE_SIZE):
            if page in self.mapped:
                continue
            self.uc.mem_map(page, PAGE_SIZE, UC_PROT_ALL)
            self.mapped.add(page)

    def reg(self, register: int) -> int:
        return self.uc.reg_read(register) & 0xFFFFFFFF

    def cstring(self, address: int) -> str:
        result = bytearray()
        while len(result) < 256:
            byte = self.uc.mem_read(address + len(result), 1)[0]
            if byte == 0:
                return result.decode("ascii", errors="replace")
            result.append(byte)
        return result.decode("ascii", errors="replace")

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
                result = fd
            elif path == LOG_PATH:
                self.logs.setdefault(path, bytearray())
                result = fd
            else:
                self.error = f"unexpected open path {path!r}"
                result = (-2) & 0xFFFFFFFF
        elif number == 4:  # write
            fd = r0
            path = self.paths.get(fd)
            payload = bytes(self.uc.mem_read(r1, r2))
            if path != LOG_PATH:
                self.error = f"write on unexpected fd {fd} path={path!r}"
                result = (-9) & 0xFFFFFFFF
            else:
                self.logs[path].extend(payload)
                result = r2
        elif number == 6:  # close
            self.paths.pop(r0, None)
            self.dev_mem_fds.discard(r0)
        elif number == 192:  # mmap2
            length = r1
            fd = self.reg(UC_ARM_REG_R4)
            page_offset = self.reg(UC_ARM_REG_R5)
            if fd not in self.dev_mem_fds:
                self.error = f"mmap2 on non-/dev/mem fd {fd}"
                result = (-9) & 0xFFFFFFFF
            else:
                pa = page_offset << 12
                va = pa + 0x60000000
                self.map(va, length)
                self.mmap_calls.append((pa, length, fd))
                result = va
        elif number == 91:  # munmap
            result = 0
        elif number == 162:  # nanosleep
            sec, nsec = struct.unpack("<II", self.uc.mem_read(r0, 8))
            self.nanosleeps.append((sec, nsec))
            result = 0
        else:
            self.error = f"unexpected syscall {number} at {address:#x}"
            result = (-38) & 0xFFFFFFFF
        self.uc.reg_write(UC_ARM_REG_R0, result)

    def _code_hook(self, uc: Uc, address: int, _size: int, _user_data) -> None:
        canonical = address & ~1
        if canonical == RETURN_SENTINEL:
            self.return_seen = True
            uc.emu_stop()
            return
        if canonical == HOOK_CONTINUE:
            self.continue_state = {
                "registers": {reg: self.reg(reg) for reg in GPRS},
                "sp": self.reg(UC_ARM_REG_SP),
                "pc": canonical,
            }
            uc.emu_stop()
            return
        if _size == 2:
            halfword = struct.unpack("<H", uc.mem_read(address, 2))[0]
            if (halfword & 0xFF00) == 0xDF00:
                self.resume_cpsr = self.reg(UC_ARM_REG_CPSR)
                self.syscall(address)
                self.resume_pc = address + 2
                uc.emu_stop()

    def run_until_stop(self, entry: int, *, max_instructions: int = 2_000_000) -> None:
        start = entry | 1
        try:
            for _ in range(128):
                self.resume_pc = None
                self.resume_cpsr = None
                self.uc.emu_start(start, RETURN_SENTINEL, count=max_instructions)
                pc = self.reg(UC_ARM_REG_PC) & ~1
                if pc == RETURN_SENTINEL:
                    self.return_seen = True
                if self.continue_state is not None or self.return_seen:
                    break
                if self.resume_pc is None or self.resume_cpsr is None:
                    raise RuntimeError("stopped without a modeled syscall or target")
                self.uc.reg_write(UC_ARM_REG_CPSR, self.resume_cpsr)
                self.uc.reg_write(UC_ARM_REG_PC, self.resume_pc)
                start = self.resume_pc | 1
            else:
                raise RuntimeError("too many syscall restarts")
        except Exception as exc:
            raise SystemExit(
                f"Unicorn stopped at PC={self.reg(UC_ARM_REG_PC):#010x}: {exc}"
            ) from exc
        if self.error:
            raise SystemExit(self.error)

    def lifecycle(self, entry_offset: int, on: bool) -> None:
        self.uc.reg_write(UC_ARM_REG_SP, MODULE_STACK + 0x8000)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_SENTINEL | 1)
        self.uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
        self.return_seen = False
        self.continue_state = None
        self.run_until_stop(MODULE_BASE + (entry_offset & ~1))
        if not self.return_seen:
            raise SystemExit("module lifecycle did not return to sentinel")


def tuple_words(sim: Simulator, address: int) -> tuple[int, ...]:
    return struct.unpack("<8I", sim.uc.mem_read(address, TUPLE_SIZE))


def make_registers(ordinal: int, selector: int, r6: int,
                   r1: int, r2: int, lr: int) -> dict[int, int]:
    values = {
        UC_ARM_REG_R0: selector,
        UC_ARM_REG_R1: r1,
        UC_ARM_REG_R2: r2,
        UC_ARM_REG_R3: 0x33000000 | ordinal,
        UC_ARM_REG_R4: 0x44000000 | ordinal,
        UC_ARM_REG_R5: 0x55000000 | ordinal,
        UC_ARM_REG_R6: r6,
        UC_ARM_REG_R7: 0x77000000 | ordinal,
        UC_ARM_REG_R8: 0x88000000 | ordinal,
        UC_ARM_REG_R9: 0x99000000 | ordinal,
        UC_ARM_REG_R10: 0xAA000000 | ordinal,
        UC_ARM_REG_R11: 0xBB000000 | ordinal,
        UC_ARM_REG_R12: 0xCC000000 | ordinal,
        UC_ARM_REG_LR: lr | 1,
    }
    return {reg: value & 0xFFFFFFFF for reg, value in values.items()}


def call_hook(sim: Simulator, selector: int, lr: int, r6: int,
              r1: int, r2: int, ordinal: int) -> dict[str, int]:
    inputs = make_registers(ordinal, selector, r6, r1, r2, lr)
    sp_entry = CALL_STACK + 0x7000
    sim.uc.mem_write(sp_entry, bytes((ordinal * 11 + i * 7) & 0xFF for i in range(0x80)))
    caller_words = bytes(sim.uc.mem_read(sp_entry, 0x80))
    for register, value in inputs.items():
        sim.uc.reg_write(register, value)
    sim.uc.reg_write(UC_ARM_REG_SP, sp_entry)
    sim.continue_state = None
    sim.return_seen = False
    remove_cache = getattr(sim.uc, "ctl_remove_cache", None)
    if remove_cache is not None:
        remove_cache(HOOK_VA, HOOK_CONTINUE + 4)
    sim.run_until_stop(HOOK_VA)
    state = sim.continue_state
    if state is None:
        raise SystemExit(f"selector {selector:#x} failed to reach {HOOK_CONTINUE:#x}")
    observed = state["registers"]
    for register, value in inputs.items():
        if observed[register] != value:
            raise SystemExit(
                f"register {register} changed: {value:#x} -> {observed[register]:#x}"
            )
    if state["sp"] != sp_entry - 0x18:
        raise SystemExit(f"SP exit {state['sp']:#x} != sp_entry-0x18 ({sp_entry - 0x18:#x})")
    if state["pc"] != HOOK_CONTINUE:
        raise SystemExit(f"return target {state['pc']:#x} != {HOOK_CONTINUE:#x}")
    pushed = struct.unpack("<6I", sim.uc.mem_read(state["sp"], 0x18))
    expected_push = tuple(inputs[register] for register in PUSHED)
    if pushed != expected_push:
        raise SystemExit(f"replayed push mismatch: {pushed!r} != {expected_push!r}")
    if bytes(sim.uc.mem_read(sp_entry, 0x80)) != caller_words:
        raise SystemExit("caller stack argument words changed")
    return {
        "call_idx": ordinal,
        "selector": selector,
        "lr": inputs[UC_ARM_REG_LR],
        "r6": inputs[UC_ARM_REG_R6],
        "r1": inputs[UC_ARM_REG_R1],
        "r2": inputs[UC_ARM_REG_R2],
    }


def seed_globals(sim: Simulator, ordinal: int) -> dict[str, int]:
    values = {
        "state": 0xA0000000 | ordinal,
        "sel1": 0xB0000000 | ordinal,
        "p0": 0xC0000000 | (0x100 + ordinal),
        "p1": 0xD0000000 | (0x200 + ordinal),
    }
    sim.uc.mem_write(STATE_VA, word_bytes(values["state"]))
    sim.uc.mem_write(SEL1_VA, word_bytes(values["sel1"]))
    sim.uc.mem_write(P0_VA, word_bytes(values["p0"]))
    sim.uc.mem_write(P1_VA, word_bytes(values["p1"]))
    return values


def check_tuple(record: tuple[int, ...], expected: dict[str, int]) -> None:
    want = (
        expected["call_idx"], expected["selector"], expected["lr"],
        ((expected["r1"] & 0xFFFF) << 16) | (expected["r2"] & 0xFFFF),
        ((expected["r6"] & 0xFFFF) << 16) | (expected["last_other"] & 0xFFFF),
        expected["state"], expected["sel1"],
        ((expected["p0"] & 0xFFFF) << 16) | (expected["p1"] & 0xFFFF),
    )
    if record != want:
        raise SystemExit(f"tuple mismatch for call {expected['call_idx']}: {record!r} != {want!r}")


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
    if len(firmware) != FW_SIZE:
        raise SystemExit(f"firmware size mismatch: {len(firmware)}")
    if firmware[HOOK_VA - FW_BASE:HOOK_VA - FW_BASE + 4] != bytes.fromhex("2d e9 f0 41"):
        raise SystemExit("firmware fixture does not contain the stock hook")
    code, on_entry, off_entry = parse_module(args.module)
    trampoline = args.trampoline.read_bytes()
    if not 0 < len(trampoline) <= 0x140 or len(trampoline) & 3 or \
            WINDOW_SIZE - (TRAMP_OFF + len(trampoline)) < 0x20:
        raise SystemExit(f"trampoline size/slack invalid: {len(trampoline)}")

    sim = Simulator(firmware, code)
    cpu_model = getattr(sim.uc, "ctl_set_cpu_model", None)
    if cpu_model is not None:
        try:
            from unicorn import UC_CPU_ARM_CORTEX_A5
            cpu_model(UC_CPU_ARM_CORTEX_A5)
        except Exception:
            pass

    if struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0] != HOOK_STOCK:
        raise SystemExit("fixture hook is not stock")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("fixture scratch window is not zero")
    sim.lifecycle(on_entry, True)
    hook_word = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if hook_word == HOOK_STOCK:
        raise SystemExit("ON did not install hook branch")
    installed = bytes(sim.uc.mem_read(TRAMP_VA, len(trampoline)))
    if installed != trampoline:
        mismatch = next((i for i, (a, b) in enumerate(zip(installed, trampoline)) if a != b), None)
        raise SystemExit(f"ON trampoline readback mismatch at {mismatch}")
    if struct.unpack("<I", sim.uc.mem_read(WINDOW_VA, 4))[0] != HEADER_MAGIC:
        raise SystemExit("ON did not initialize WBDT header")
    if any(sim.uc.mem_read(TRAMP_VA + len(trampoline),
                          WINDOW_SIZE - TRAMP_OFF - len(trampoline))):
        raise SystemExit("ON wrote nonzero trailing trampoline slack")
    print(f"Unicorn lifecycle ON PASS: hook={hook_word:#010x}, trampoline={len(trampoline)} B")

    calls: list[dict[str, int]] = []
    telemetry: list[dict[str, int]] = []
    call_ordinal = 0
    last_other = 0
    last_other_lr = 0
    selector_specs = [
        # Direct callers with distinct r6 values and an external arbitrary r1/r2 caller.
        (0x14, 0x638E61C3, 0xA101, 0x1234ABCD, 0x5678EF01),
        (0x15, 0x638E626F, 0xB202, 0xFACECAFE, 0x76543210),
        # Cascaded non-14/15 call followed by both verified recursive 0x14 LRs.
        (0x03, 0x6393096B, 0xC303, 0x11112222, 0x33334444),
        (0x14, 0x639305D9, 0xD404, 0x01020304, 0x05060708),
        (0x14, 0x63930E81, 0xE505, 0xA1B2C3D4, 0xE5F60718),
        (0x06, 0x63930A11, 0xF606, 0x87654321, 0x12345678),
        # Other selectors on both sides of the 0x14/0x15 boundary must filter.
        (0x16, 0x639305D9, 0x1607, 0x16161616, 0x26262626),
        (0x14, 0x63930E81, 0x1408, 0x14141414, 0x24242424),
        (0x17, 0x639305FB, 0x1709, 0x17171717, 0x27272727),
        (0x15, 0x63930E81, 0x150A, 0x15151515, 0x25252525),
        (0x18, 0x6393061D, 0x180B, 0x18181818, 0x28282828),
        (0x14, 0x639305D9, 0x140C, 0x14141415, 0x24242425),
        (0x19, 0x6393061D, 0x190D, 0x19191919, 0x29292929),
        (0x15, 0x63930E81, 0x150E, 0x15151516, 0x25252526),
    ]
    selector_specs.extend(
        (0x14 if i % 2 == 0 else 0x15,
         0x63A00001 + i * 2, 0x1000 + i,
         0x13570000 + i, 0x24680000 + i)
        for i in range(12)
    )

    for selector, lr, r6, r1, r2 in selector_specs:
        before_tuples = bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100))
        globals_now = seed_globals(sim, call_ordinal)
        result = call_hook(sim, selector, lr, r6, r1, r2, call_ordinal)
        calls.append(result)
        expected: dict[str, int] | None = None
        if selector in (0x14, 0x15):
            expected = dict(result)
            expected.update(globals_now)
            expected["last_other"] = last_other
            telemetry.append(expected)
            print(
                f"Unicorn selector PASS: r0={selector:#x} lr={lr:#010x} "
                f"r6={r6:#x} call_idx={call_ordinal}"
            )
        else:
            if bytes(sim.uc.mem_read(WINDOW_VA + 0x20, 0x100)) != before_tuples:
                raise SystemExit(f"fast path r0={selector:#x} touched tuple slots")
            last_other = selector
            last_other_lr = lr | 1
            print(f"Unicorn fast path PASS: r0={selector:#x}, tuples unchanged")
        call_ordinal += 1

        header = struct.unpack("<8I", sim.uc.mem_read(WINDOW_VA, HEADER_SIZE))
        if header[1] != call_ordinal:
            raise SystemExit(f"total_calls mismatch after call {call_ordinal - 1}: {header[1]}")
        observed_14 = sum(call["selector"] == 0x14 for call in calls)
        observed_15 = sum(call["selector"] == 0x15 for call in calls)
        observed_other = len(calls) - observed_14 - observed_15
        if header[2:5] != (observed_14, observed_15, observed_other):
            raise SystemExit(
                f"selector counters mismatch after r0={selector:#x}: "
                f"{header[2:5]!r} != {(observed_14, observed_15, observed_other)!r}"
            )
        if (header[5] & 0xFFFF) != min(len(telemetry), LATCH_COUNT):
            raise SystemExit(
                f"first_14_15 latch count mismatch after r0={selector:#x}: "
                f"{header[5] & 0xFFFF} != {min(len(telemetry), LATCH_COUNT)}"
            )
        if header[5] >> 16 != last_other:
            raise SystemExit(f"last_other_sel mismatch after r0={selector:#x}: {header[5]:#x}")
        if header[6] != last_other_lr:
            raise SystemExit(f"last_other_lr mismatch after r0={selector:#x}: {header[6]:#x}")
        if header[7] != len(telemetry):
            raise SystemExit(
                f"rolling_ring sequence mismatch after r0={selector:#x}: "
                f"{header[7]} != {len(telemetry)}"
            )
        if expected is not None:
            ring_slot = (header[7] - 1) & (RING_COUNT - 1)
            check_tuple(
                tuple_words(sim, WINDOW_VA + RING_OFF + ring_slot * TUPLE_SIZE),
                expected,
            )
            if len(telemetry) <= LATCH_COUNT:
                check_tuple(
                    tuple_words(
                        sim,
                        WINDOW_VA + 0x20 + (len(telemetry) - 1) * TUPLE_SIZE,
                    ),
                    expected,
                )

    header = struct.unpack("<8I", sim.uc.mem_read(WINDOW_VA, HEADER_SIZE))
    expected_14 = sum(call["selector"] == 0x14 for call in calls)
    expected_15 = sum(call["selector"] == 0x15 for call in calls)
    expected_other = len(calls) - expected_14 - expected_15
    if header[:5] != (HEADER_MAGIC, len(calls), expected_14, expected_15, expected_other):
        raise SystemExit(f"header counters mismatch: {header[:5]!r}")
    if (header[5] & 0xFFFF) != LATCH_COUNT:
        raise SystemExit(f"latch saturation mismatch: {header[5] & 0xFFFF}")
    if header[7] != len(telemetry):
        raise SystemExit(f"ring sequence mismatch: {header[7]} != {len(telemetry)}")

    first_four = telemetry[:LATCH_COUNT]
    for slot, expected in enumerate(first_four):
        check_tuple(tuple_words(sim, WINDOW_VA + 0x20 + slot * TUPLE_SIZE), expected)
    last_four = telemetry[-RING_COUNT:]
    for sequence, expected in enumerate(telemetry):
        expected["ring_slot"] = sequence & 3
    ring_by_slot = {record["ring_slot"]: record for record in last_four}
    if set(ring_by_slot) != set(range(RING_COUNT)):
        raise SystemExit("recent telemetry calls do not cover all ring slots")
    for slot, expected in ring_by_slot.items():
        check_tuple(tuple_words(sim, WINDOW_VA + RING_OFF + slot * TUPLE_SIZE), expected)
    print(
        f"Unicorn counters/latches/ring PASS: calls={len(calls)} sel14={expected_14} "
        f"sel15={expected_15} other={expected_other} latches=4 ring_seq={header[7]}"
    )
    print("Unicorn caller_ctx PASS: outer r6 and cascaded last_other selector/LR captured")
    print(
        "Unicorn selector boundary PASS: 0x16->0x14, 0x17->0x15, "
        "0x18->0x14, and 0x19->0x15 each preserve tuple storage on the fast call; "
        "the following tuple captures the predecessor in caller_ctx low 16 bits"
    )

    sim.lifecycle(off_entry, False)
    restored = struct.unpack("<I", sim.uc.mem_read(HOOK_VA, 4))[0]
    if restored != HOOK_STOCK:
        raise SystemExit(f"OFF hook restore mismatch: {restored:#010x}")
    if sim.nanosleeps != [(0, 50_000_000), (0, 50_000_000)]:
        raise SystemExit(f"OFF drains mismatch: {sim.nanosleeps!r}")
    if bytes(sim.uc.mem_read(WINDOW_VA, WINDOW_SIZE)) != bytes(WINDOW_SIZE):
        raise SystemExit("OFF did not zero the complete scratch window")
    log = bytes(sim.logs.get(LOG_PATH, b"")).decode("ascii", errors="replace")
    required_log = (
        "precheck_hook_raw=", "precheck=PASS stock_hook zero_0x280",
        "armed_hook_raw=", "trampoline_bytes=", "armed=PASS telemetry_only",
        "off_hook_raw=", "off_hook_after=0x41f0e92d",
        "total_calls_drain1=", "total_calls_drain2=",
        "trampoline_readback=PASS", "unused_slack=PASS",
        "header index=", "first_14_15 index=", "rolling_ring index=",
        "header_magic=PASS", "drain_ok=PASS", "status=PASS stock_restored",
    )
    missing = [token for token in required_log if token not in log]
    if missing:
        raise SystemExit(f"OFF log missing required tokens {missing!r}\n{log}")
    drain1 = next(line for line in log.splitlines() if "total_calls_drain1=" in line)
    drain2 = next(line for line in log.splitlines() if "total_calls_drain2=" in line)
    if drain1.split("=", 1)[1] != drain2.split("=", 1)[1]:
        raise SystemExit(f"OFF drain totals differ: {drain1!r} / {drain2!r}")
    print("Unicorn lifecycle OFF PASS: stock restored, two 50 ms drains, readback/slack/log/zero")
    print("WallB1TeardownTrace Unicorn selftest PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
