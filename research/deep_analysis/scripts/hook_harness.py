#!/usr/bin/env python3
"""Offline Unicorn test for the rt_t14 vtable selector interposer.

Pipeline: Claude does the thinking; Codex does the doing. Evidence judgement
and verification stay with Claude.

The harness maps the real 4.04 image, the named live context/rt_t14 fixtures,
and executes the firmware's vtable-dispatch instructions and original accessor.
The source inputs that are not captured at that call site (caller stack and
nonessential register sentinels) are deterministic emulator fixtures.

Run with the project venv:
  /home/brennan/.venv-a7iii/bin/python3 -B \
      research/deep_analysis/scripts/hook_harness.py selftest
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
from dataclasses import dataclass
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_LITTLE_ENDIAN, UC_MODE_THUMB, Uc, UcError
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_R12, UC_ARM_REG_SP,
)


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "windows/tools/camera_tests/K2_open_gate/helper"
BASE = 0x635C6000
FW_SIZE = 0x1198578
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
DEFAULT_FW = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin")

VTABLE_SLOT = 0x646BB260
STOCK_ENTRY = 0x637B4921
ACCESSOR = 0x637B4920
STAGING_CALL_SETUP = 0x63CED4C4
STAGING_CALL_RESUME = 0x63CED4D2
GAIN_CALL_SETUP = 0x637B52E0
GAIN_CALL_RESUME = 0x637B52EE
STAGING_CALL_LR = STAGING_CALL_RESUME | 1
GAIN_CALL_LR = GAIN_CALL_RESUME | 1
CONTEXT = 0x641FEC38
CONTEXT_SIZE = 0xB0
OUTER = 0x64B00000       # emulator-only controller address; +0x270 points to the named context fixture
RT_T14 = 0x64200000
ROW_SIZE = 0x78
ROW_COUNT = 47
ROW19 = 19
GAIN_ROW = 41
MODE_ID_E19 = 7
MODE_ID_GET_BOUND = 0x63CED106
MODE_ID_GET_LIST = 0x63CED10A
MODE_ID_LOOKUP = 0x63CECFE6
W27_OFFSET = 0x6C
SGC_PARAM = 0x64326DC4

SHM = 0x64860000
SHM_SIZE = 0x4000
CODE_BASE = 0x64864000
HOOK_CODE = 0x648672E0
CODE_SIZE = 0x4000
HOOK_ENTRY = HOOK_CODE | 1
HOOK_BLOB = HELPER / "hook_trampoline.bin"
HOOK_BLOB_SHA256 = "db4664d4be7a7a4073b327c7bc8797033ce037bdd84a309db59bc8df172ec70c"
MAGIC = 0x31434753
VERSION = 2
HEADER_SIZE = 16
RECORD_SIZE = 28
RING_SLOTS = 64
SCRATCH_SIZE = HEADER_SIZE + RECORD_SIZE * RING_SLOTS
LOSS_UNKNOWN = 0xFFFFFFFF

STACK = 0x64A00000
STACK_SIZE = 0x8000
MODE_LOOKUP_RETURN = STACK + STACK_SIZE - 0x100
SP_AT_CALL = STACK + 0x4000
CALLER_LR = 0x63CED5BD
R12_SENTINEL = 0xC12C12C1
INITIAL_CPSR = 0x60000030

CONTEXT_DUMP = ROOT / "windows/camera_private/M3K2_20261208T025348Z_context/mem_selector_context_0x641fec38.bin"
CONTEXT_DUMP_SHA256 = "8b6208fbde642d408acaa395a9080d31bf43151bcd3f9fe6dc6856ffadaead5b"
RT_DUMP = ROOT / "windows/camera_private/M3K2_20261207T165959Z_dump/mem_rt_t14_0x64200000.bin"
RT_DUMP_SHA256 = "e6751606ccd9fe24e0aa98b54ebcda9d72807ee00b59f81961ee4a6823cd415a"
SGC_DUMP = ROOT / "windows/camera_private/M3K2_20261207T165959Z_dump/mem_sgc1_param_0x64326dc4.bin"
SGC_DUMP_SHA256 = "38c58101cc8ff410c9df1d403958ffcc6bbccb1b02224009623b2960ddb4646d"
SHM_DUMP = ROOT / "windows/camera_private/M3K2_20261208T031804Z_liro_shm/mem_liro_shm_0x64860000.bin"
SHM_DUMP_SHA256 = "1be68b1695e6cd7bbead78edaf29e68d3fa95dacad72d071f710f17727ca7c79"
CODE_DUMP = ROOT / "windows/camera_private/M3K2_20261208T031830Z_liro_code/mem_liro_code_0x64864000.bin"
CODE_DUMP_SHA256 = "d732bc12418b4d8406f4885bdd32ae728c78d167bd66c06a2cdc2145acf00134"
PRE_CODE_DUMP = ROOT / "windows/camera_private/M3K2_20261208T025702Z_liro_code/mem_liro_code_0x64864000.bin"
PRE_CODE_DUMP_SHA256 = "9aeec4fb5ba7b21f206aa87a4d649d9b45bb3faa40f2dfcc8bb353283cf8d78a"
PRE_SHM_DUMP = ROOT / "windows/camera_private/M3K2_20261208T025618Z_liro_shm/mem_liro_shm_0x64860000.bin"
PRE_SHM_DUMP_SHA256 = "71811a6ab663b9b1887f07bef1f67fd2d7c455216763436bc61926f32f8090a5"

REGS = (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9,
    UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12,
)


class HarnessFailure(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_pinned(path: Path, expected_sha: str, label: str) -> bytes:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise HarnessFailure(f"{label}: cannot read {path}: {exc}") from exc
    actual = sha256(data)
    if actual != expected_sha:
        raise HarnessFailure(f"{label}: SHA-256 mismatch: expected {expected_sha}, got {actual}")
    return data


def align_up(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def near_aa_fraction(data: bytes) -> float:
    return sum((byte ^ 0xAA).bit_count() <= 2 for byte in data) / len(data) if data else 0.0


def load_inputs(fw_path: Path) -> tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes]:
    firmware = read_pinned(fw_path, FW_SHA256, "firmware")
    if len(firmware) != FW_SIZE:
        raise HarnessFailure(f"firmware: expected {FW_SIZE:#x} bytes, got {len(firmware):#x}")
    context = read_pinned(CONTEXT_DUMP, CONTEXT_DUMP_SHA256, "named selector context")
    table = read_pinned(RT_DUMP, RT_DUMP_SHA256, "named rt_t14 table")
    sgc = read_pinned(SGC_DUMP, SGC_DUMP_SHA256, "named sgc1_param")
    shm = read_pinned(SHM_DUMP, SHM_DUMP_SHA256, "named LIRO SHM")
    code = read_pinned(CODE_DUMP, CODE_DUMP_SHA256, "named LIRO code")
    blob = read_pinned(HOOK_BLOB, HOOK_BLOB_SHA256, "built selector interposer")
    if len(context) != CONTEXT_SIZE or len(table) != ROW_SIZE * ROW_COUNT or len(sgc) != 0x144:
        raise HarnessFailure("named context, rt_t14, or sgc1_param fixture has an unexpected length")
    if len(shm) != SHM_SIZE or len(code) != CODE_SIZE or len(blob) > CODE_SIZE:
        raise HarnessFailure("LIRO dumps or selector interposer have an unexpected length")
    return firmware, context, table, sgc, shm, code, blob


def seed_stack() -> bytes:
    raw = bytearray(((i * 29 + 7) & 0xFF) for i in range(STACK_SIZE))
    raw[SP_AT_CALL - STACK:SP_AT_CALL - STACK + 16] = bytes.fromhex(
        "13 57 9b df 24 68 ac e0 11 22 33 44 55 66 77 88"
    )
    return bytes(raw)


@dataclass
class RunResult:
    state: dict[str, int]
    context: bytes
    table: bytes
    sgc: bytes
    shm: bytes
    stack: bytes
    writes: list[tuple[int, int, int]]
    hook_seen: bool
    stopped_at_resume: bool


def reset_call_state(uc: Uc) -> None:
    uc.reg_write(UC_ARM_REG_CPSR, INITIAL_CPSR)
    values = {
        UC_ARM_REG_R0: 0x01020304,
        UC_ARM_REG_R1: 0x11111111,
        UC_ARM_REG_R2: 0x22222222,
        UC_ARM_REG_R3: 0x33333333,
        UC_ARM_REG_R4: OUTER,
        UC_ARM_REG_R5: 0x55555555,
        UC_ARM_REG_R6: ROW19,
        UC_ARM_REG_R7: 0,
        UC_ARM_REG_R8: 0x88888888,
        UC_ARM_REG_R9: 0x99999999,
        UC_ARM_REG_R10: 0xAAAAAAAA,
        UC_ARM_REG_R11: 0xBBBBBBBB,
        UC_ARM_REG_R12: R12_SENTINEL,
        UC_ARM_REG_SP: SP_AT_CALL,
        UC_ARM_REG_LR: CALLER_LR,
    }
    for reg, value in values.items():
        uc.reg_write(reg, value)


def setup_machine(
    firmware: bytes, context: bytes, table: bytes, sgc: bytes,
    shm_fixture: bytes, code_fixture: bytes, blob: bytes, hooked: bool,
) -> tuple[Uc, list[tuple[int, int, int]], dict[str, bytes], dict[str, int | bool]]:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_LITTLE_ENDIAN)
    uc.mem_map(BASE, align_up(len(firmware), 0x1000))
    uc.mem_write(BASE, firmware)
    uc.mem_write(CONTEXT, context)
    uc.mem_write(RT_T14, table)
    uc.mem_write(SGC_PARAM, sgc)
    uc.mem_map(OUTER, 0x1000)
    uc.mem_write(OUTER + 0x270, struct.pack("<I", CONTEXT))
    uc.mem_map(SHM, SHM_SIZE)
    uc.mem_write(SHM, shm_fixture)
    uc.mem_map(CODE_BASE, CODE_SIZE)
    uc.mem_write(CODE_BASE, code_fixture)
    uc.mem_map(STACK, STACK_SIZE)
    stack_fixture = seed_stack()
    uc.mem_write(STACK, stack_fixture)

    # Match the install's verified header and empty 64-record ring in both paths.
    initialized_shm = bytearray(shm_fixture)
    struct.pack_into("<4I", initialized_shm, 0, MAGIC, VERSION, 0, 0)
    initialized_shm[HEADER_SIZE:SCRATCH_SIZE] = bytes(SCRATCH_SIZE - HEADER_SIZE)
    uc.mem_write(SHM, bytes(initialized_shm))

    if hooked:
        uc.mem_write(HOOK_CODE, blob)
        uc.mem_write(VTABLE_SLOT, struct.pack("<I", HOOK_ENTRY))

    reset_call_state(uc)
    writes: list[tuple[int, int, int]] = []

    def on_write(machine: Uc, _access: int, address: int, size: int, _value: int, _data: object) -> None:
        pc = machine.reg_read(UC_ARM_REG_PC) & ~1
        writes.append((address, size, pc))

    uc.hook_add(UC_HOOK_MEM_WRITE, on_write)
    status: dict[str, int | bool] = {"hook_seen": False, "stopped": False}

    def on_code(machine: Uc, address: int, _size: int, _data: object) -> None:
        pc = address & ~1
        if HOOK_CODE <= pc < HOOK_CODE + len(blob):
            status["hook_seen"] = True
        if pc == status["resume_pc"]:
            status["stopped"] = True
            machine.emu_stop()

    uc.hook_add(UC_HOOK_CODE, on_code)
    status["resume_pc"] = STAGING_CALL_RESUME
    return uc, writes, {"stack": stack_fixture, "shm": bytes(initialized_shm), "sgc": sgc}, status


def execute_once(
    uc: Uc, status: dict[str, object], label: str,
    start_pc: int = STAGING_CALL_SETUP, resume_pc: int = STAGING_CALL_RESUME,
    overrides: dict[int, int] | None = None,
) -> None:
    status["hook_seen"] = False
    status["stopped"] = False
    reset_call_state(uc)
    if overrides:
        for reg, value in overrides.items():
            uc.reg_write(reg, value)
    status["resume_pc"] = resume_pc
    try:
        uc.emu_start(start_pc | 1, 0, timeout=5_000_000, count=500_000)
    except UcError as exc:
        raise HarnessFailure(
            f"{label}: stopped before caller resume {resume_pc:#010x}: {exc}; "
            f"PC={uc.reg_read(UC_ARM_REG_PC):#010x}"
        ) from exc
    pc = uc.reg_read(UC_ARM_REG_PC) & ~1
    if not status["stopped"] or pc != resume_pc:
        raise HarnessFailure(
            f"{label}: expected caller resume {resume_pc:#010x}, stopped at {pc:#010x}; "
            f"interposer entered={status['hook_seen']}"
        )


def invoke_firmware_leaf(
    uc: Uc, status: dict[str, object], label: str, entry: int,
    overrides: dict[int, int],
) -> int:
    """Run one real Thumb leaf to a mapped emulator return sentinel."""
    call_state = dict(overrides)
    call_state[UC_ARM_REG_LR] = MODE_LOOKUP_RETURN | 1
    execute_once(
        uc, status, label,
        start_pc=entry,
        resume_pc=MODE_LOOKUP_RETURN,
        overrides=call_state,
    )
    return uc.reg_read(UC_ARM_REG_R0)


def run_path(
    firmware: bytes, context: bytes, table: bytes, sgc: bytes,
    shm_fixture: bytes, code_fixture: bytes, blob: bytes, hooked: bool,
    caller: str = "staging",
) -> RunResult:
    uc, writes, _fixtures, status = setup_machine(
        firmware, context, table, sgc, shm_fixture, code_fixture, blob, hooked
    )
    if caller == "staging":
        start_pc, resume_pc, overrides = STAGING_CALL_SETUP, STAGING_CALL_RESUME, None
    elif caller == "gain":
        start_pc, resume_pc = GAIN_CALL_SETUP, GAIN_CALL_RESUME
        overrides = {UC_ARM_REG_R4: OUTER, UC_ARM_REG_R7: GAIN_ROW}
    else:
        raise HarnessFailure(f"unknown caller case: {caller}")
    execute_once(
        uc, status, f"{caller} {'hooked' if hooked else 'stock'} dispatch",
        start_pc=start_pc, resume_pc=resume_pc, overrides=overrides,
    )
    state = {f"r{i}": uc.reg_read(reg) for i, reg in enumerate(REGS)}
    state.update({
        "sp": uc.reg_read(UC_ARM_REG_SP),
        "lr": uc.reg_read(UC_ARM_REG_LR),
        "cpsr": uc.reg_read(UC_ARM_REG_CPSR),
        "pc": uc.reg_read(UC_ARM_REG_PC) & ~1,
    })
    return RunResult(
        state=state,
        context=bytes(uc.mem_read(CONTEXT, CONTEXT_SIZE)),
        table=bytes(uc.mem_read(RT_T14, len(table))),
        sgc=bytes(uc.mem_read(SGC_PARAM, 0x144)),
        shm=bytes(uc.mem_read(SHM, SCRATCH_SIZE)),
        stack=bytes(uc.mem_read(STACK, STACK_SIZE)),
        writes=writes,
        hook_seen=status["hook_seen"],
        stopped_at_resume=status["stopped"],
    )


def footprint_ok(run: RunResult, hooked: bool) -> tuple[bool, str]:
    stack_end = STACK + STACK_SIZE
    for address, size, pc in run.writes:
        stack_write = STACK <= address and address + size <= stack_end
        scratch_write = hooked and SHM <= address and address + size <= SHM + SCRATCH_SIZE
        if not stack_write and not scratch_write:
            return False, f"unexpected {size}-byte write at {address:#010x} from PC {pc:#010x}"
        if hooked and HOOK_CODE <= pc < HOOK_CODE + 0x200:
            if not stack_write and not scratch_write:
                return False, f"interposer wrote outside stack/SHM at {address:#010x}"
    return True, "runtime writes are temporary stack saves or SHM records"


def firmware_contract(firmware: bytes) -> tuple[bool, str]:
    slot = struct.unpack_from("<I", firmware, VTABLE_SLOT - BASE)[0]
    setup = firmware[STAGING_CALL_SETUP - BASE:STAGING_CALL_RESUME - BASE]
    gain_setup = firmware[GAIN_CALL_SETUP - BASE:GAIN_CALL_RESUME - BASE]
    accessor = firmware[ACCESSOR - BASE:ACCESSOR + 0x20 - BASE]
    accessor_halfwords = struct.unpack_from("<10H", accessor)
    expected_setup = bytes.fromhex("3a 46 d4 f8 70 02 31 46 03 68 9b 69 98 47")
    expected_gain_setup = bytes.fromhex("d4 f8 70 02 39 46 00 22 03 68 9b 69 98 47")
    expected_accessor = (0x6843, 0x4299, 0xD205, 0xB93A, 0x6943, 0x2078, 0xFB00, 0x3001, 0x4770, 0x4803)
    ok = (
        slot == STOCK_ENTRY and setup == expected_setup and gain_setup == expected_gain_setup
        and accessor_halfwords[:9] == expected_accessor[:9]
    )
    if not ok:
        return False, (
            f"slot={slot:#010x}, staging={setup.hex(' ')}, gain={gain_setup.hex(' ')}, "
            f"accessor={tuple(hex(v) for v in accessor_halfwords[:9])}"
        )
    return True, "vtable word, staging/gain indirect-call bytes, accessor prologue, and return sites match"


def selftest(fw_path: Path) -> int:
    gates: list[tuple[str, bool, str]] = []
    try:
        firmware, context, table, sgc, shm_fixture, code_fixture, blob = load_inputs(fw_path)
        accessor_ok, accessor_detail = firmware_contract(firmware)
        gates.append(("firmware hash, vtable word, real dispatch bytes, and accessor entry", accessor_ok, accessor_detail))

        context_ok = (
            struct.unpack_from("<I", context, 0)[0] == 0x646BB248
            and struct.unpack_from("<I", context, 4)[0] == ROW_COUNT
            and struct.unpack_from("<I", context, 8)[0] == 0x63E20978
            and struct.unpack_from("<I", context, 0x14)[0] == RT_T14
        )
        row = table[ROW19 * ROW_SIZE:(ROW19 + 1) * ROW_SIZE]
        sample = struct.unpack_from("<I", row, W27_OFFSET)[0]
        sgc_row_matches = sgc[0x30:0x30 + ROW_SIZE] == row
        gates.append((
            "named context, rt_t14, and sgc1_param fixtures establish the row-19 case",
            context_ok and len(table) == ROW_COUNT * ROW_SIZE and
            struct.unpack_from("<I", row, 0)[0] == MODE_ID_E19 and sample == 1154 and sgc_row_matches,
            f"context bound={struct.unpack_from('<I', context, 4)[0]}, row19 mode={struct.unpack_from('<I', row, 0)[0]}, "
            f"w27={sample}, sgc1_param+0x30 matches row19={sgc_row_matches}",
        ))

        getter_bytes = firmware[MODE_ID_GET_BOUND - BASE:MODE_ID_GET_LIST + 4 - BASE]
        lookup_bytes = firmware[MODE_ID_LOOKUP - BASE:MODE_ID_LOOKUP + 0x1C - BASE]
        mode_code_ok = (
            getter_bytes == bytes.fromhex("40 68 70 47 80 68 70 47")
            and lookup_bytes == bytes.fromhex(
                "10 b5 00 20 06 e0 52 f8 04 4b a1 42 01 d1 c0 b2 "
                "10 bd 01 30 98 42 f6 d3 ff 20 10 bd"
            )
        )
        gates.append((
            "mode-ID getters and bounded linear-search body match the pinned firmware bytes",
            mode_code_ok,
            f"getters={getter_bytes.hex(' ')}, lookup={lookup_bytes.hex(' ')}, "
            f"sha256={FW_SHA256}",
        ))

        getter_gate_added = lookup_gate_added = False
        try:
            lookup_uc, _lookup_writes, _lookup_fixtures, lookup_status = setup_machine(
                firmware, context, table, sgc, shm_fixture, code_fixture, blob, False
            )
            ids_pointer = invoke_firmware_leaf(
                lookup_uc, lookup_status, "mode-ID-list getter", MODE_ID_GET_LIST,
                {UC_ARM_REG_R0: CONTEXT},
            )
            context_bound = invoke_firmware_leaf(
                lookup_uc, lookup_status, "mode-ID-bound getter", MODE_ID_GET_BOUND,
                {UC_ARM_REG_R0: CONTEXT},
            )
            expected_ids = struct.unpack_from("<I", context, 8)[0]
            expected_bound = struct.unpack_from("<I", context, 4)[0]
            getters_ok = ids_pointer == expected_ids and context_bound == expected_bound == ROW_COUNT
            gates.append((
                "real firmware getters read ID-list pointer and bound from the named live context",
                getters_ok,
                f"list={ids_pointer:#010x} (context +0x08={expected_ids:#010x}), "
                f"bound={context_bound} (context +0x04={expected_bound})",
            ))
            getter_gate_added = True

            selected_row = invoke_firmware_leaf(
                lookup_uc, lookup_status, "mode ID 7 row lookup", MODE_ID_LOOKUP,
                {
                    UC_ARM_REG_R0: 0,
                    UC_ARM_REG_R1: MODE_ID_E19,
                    UC_ARM_REG_R2: ids_pointer,
                    UC_ARM_REG_R3: context_bound,
                },
            )
            gates.append((
                "real firmware mode-ID scan maps live-context mode ID 7 to row 19",
                selected_row == ROW19,
                f"FUN_63cecfe6 returned {selected_row} using r1={MODE_ID_E19}, "
                f"r2={ids_pointer:#010x}, r3={context_bound}; no rt_t14 fixture supplied",
            ))
            lookup_gate_added = True
        except (HarnessFailure, UcError, struct.error) as exc:
            if not getter_gate_added:
                gates.append((
                    "real firmware getters read ID-list pointer and bound from the named live context",
                    False,
                    str(exc),
                ))
            if not lookup_gate_added:
                gates.append((
                    "real firmware mode-ID scan maps live-context mode ID 7 to row 19",
                    False,
                    f"lookup could not complete: {exc}",
                ))

        previous_code = read_pinned(PRE_CODE_DUMP, PRE_CODE_DUMP_SHA256, "earlier LIRO code")
        previous_shm = read_pinned(PRE_SHM_DUMP, PRE_SHM_DUMP_SHA256, "earlier LIRO SHM")
        code_start = HOOK_CODE - CODE_BASE
        code_free = all(near_aa_fraction(d[code_start:code_start + len(blob)]) >= 0.99
                        for d in (previous_code, code_fixture))
        shm_free = all(near_aa_fraction(d[:SCRATCH_SIZE]) >= 0.97
                       for d in (previous_shm, shm_fixture))
        code_window_min = [min(near_aa_fraction(d[o:o + 0x100]) for o in range(0, CODE_SIZE, 0x100))
                           for d in (previous_code, code_fixture)]
        shm_window_min = [min(near_aa_fraction(d[o:o + 0x100]) for o in range(0, SHM_SIZE, 0x100))
                          for d in (previous_shm, shm_fixture)]
        gates.append((
            "chosen LIRO code span is at least 99% near-AA poison in both named code dumps",
            code_free,
            f"offset={code_start:#x}, length={len(blob)}, earlier/current near-AA="
            f"{near_aa_fraction(previous_code[code_start:code_start + len(blob)]):.3f}/"
            f"{near_aa_fraction(code_fixture[code_start:code_start + len(blob)]):.3f}",
        ))
        gates.append((
            "1808-byte SHM record span is near-AA poison in both named SHM dumps",
            shm_free,
            f"earlier/current near-AA={near_aa_fraction(previous_shm[:SCRATCH_SIZE]):.3f}/"
            f"{near_aa_fraction(shm_fixture[:SCRATCH_SIZE]):.3f}",
        ))
        gates.append((
            "every 256-byte code-window block meets the installer's 89% poison floor",
            min(code_window_min) >= 0.89,
            f"earlier/current minimum={code_window_min[0]:.4f}/{code_window_min[1]:.4f}",
        ))
        gates.append((
            "every 256-byte SHM-window block meets the installer's 89% poison floor",
            min(shm_window_min) >= 0.89,
            f"earlier/current minimum={shm_window_min[0]:.4f}/{shm_window_min[1]:.4f}",
        ))

        blob_ok = (
            len(blob) <= 512
            and struct.pack("<I", STOCK_ENTRY) in blob
            and any(i.mnemonic == "blx" and i.op_str == "ip"
                    for i in Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN).disasm(blob, HOOK_CODE))
            and struct.unpack_from("<I", struct.pack("<I", HOOK_ENTRY))[0] == HOOK_CODE | 1
        )
        gates.append((
            "interposer uses the absolute original Thumb pointer and fits its LIRO slot",
            blob_ok,
            f"code={HOOK_CODE:#010x}, entry={HOOK_ENTRY:#010x}, original={STOCK_ENTRY:#010x}, "
            f"blob={len(blob)} bytes, sha256={sha256(blob)}",
        ))

        control = run_path(firmware, context, table, sgc, shm_fixture, code_fixture, blob, False)
        expected_row = RT_T14 + ROW19 * ROW_SIZE
        gates.append((
            "stock vtable call executes the real accessor and returns to the real caller",
            control.stopped_at_resume and not control.hook_seen and control.state["r0"] == expected_row,
            f"return={control.state['r0']:#010x}, resume={control.state['pc']:#010x}, LR={control.state['lr']:#010x}",
        ))

        hooked = run_path(firmware, context, table, sgc, shm_fixture, code_fixture, blob, True)
        equal_state = hooked.state == control.state
        gates.append((
            "hooked call restores r0-r12, SP, LR, flags, and caller resume state",
            hooked.hook_seen and equal_state,
            "state matches stock control" if equal_state else f"control={control.state!r}; hooked={hooked.state!r}",
        ))
        header = struct.unpack_from("<4I", hooked.shm, 0)
        record = struct.unpack_from("<7I", hooked.shm, HEADER_SIZE)
        record_ok = header == (MAGIC, VERSION, 1, 0) and record == (
            1, CONTEXT, ROW19, 0, expected_row, sample, STAGING_CALL_LR
        )
        gates.append((
            "SHM header and first record capture staging LR, context, row, selector, result, and w27",
            record_ok,
            f"header={header}, record={tuple(hex(v) for v in record)}",
        ))
        data_ok = (
            hooked.state["r0"] == control.state["r0"]
            and hooked.context == control.context == context
            and hooked.table == control.table == table
            and hooked.sgc == control.sgc == sgc
        )
        gates.append((
            "real accessor result and input context/table are unchanged",
            data_ok,
            f"returned row={hooked.state['r0']:#010x}, row19 w27={sample}, inputs preserved={data_ok}",
        ))

        gain_control = run_path(firmware, context, table, sgc, shm_fixture, code_fixture, blob, False, "gain")
        gain_hooked = run_path(firmware, context, table, sgc, shm_fixture, code_fixture, blob, True, "gain")
        gain_row = RT_T14 + GAIN_ROW * ROW_SIZE
        gain_sample = struct.unpack_from("<I", table, GAIN_ROW * ROW_SIZE + W27_OFFSET)[0]
        gain_record = struct.unpack_from("<7I", gain_hooked.shm, HEADER_SIZE)
        gain_ok = (
            gain_control.stopped_at_resume and gain_hooked.hook_seen
            and gain_hooked.state == gain_control.state
            and gain_control.state["r0"] == gain_row
            and gain_record == (1, CONTEXT, GAIN_ROW, 0, gain_row, gain_sample, GAIN_CALL_LR)
        )
        gates.append((
            "real gain-helper call returns through its distinct LR and records row 41",
            gain_ok,
            f"return={gain_control.state['r0']:#010x}, resume={gain_control.state['pc']:#010x}, "
            f"LR={gain_record[6]:#010x} (site {gain_record[6] & ~1:#010x}), "
            f"state-match={gain_hooked.state == gain_control.state}",
        ))

        frame_start = SP_AT_CALL - STACK
        frame_end = frame_start + 16
        stack_ok = (
            hooked.state["sp"] == control.state["sp"] == SP_AT_CALL
            and hooked.stack[frame_start:frame_end] == control.stack[frame_start:frame_end]
            == seed_stack()[frame_start:frame_end]
        )
        gates.append((
            "SP and the caller's saved stack frame are preserved",
            stack_ok,
            "stack pointer and live caller frame match stock" if stack_ok else "stack state differs",
        ))
        control_fp, control_detail = footprint_ok(control, False)
        hook_fp, hook_detail = footprint_ok(hooked, True)
        gates.append((
            "no write outside SHM except temporary stack saves",
            control_fp and hook_fp and hooked.shm != control.shm,
            f"stock: {control_detail}; hooked: {hook_detail}",
        ))

        wrap_uc, wrap_writes, _wrap_fixtures, wrap_status = setup_machine(
            firmware, context, table, sgc, shm_fixture, code_fixture, blob, True
        )
        for sequence in range(1, 67):
            execute_once(wrap_uc, wrap_status, f"ring firing {sequence}")
        ring = bytes(wrap_uc.mem_read(SHM, SCRATCH_SIZE))
        wrap_header = struct.unpack_from("<4I", ring, 0)
        slots = [struct.unpack_from("<7I", ring, HEADER_SIZE + i * RECORD_SIZE) for i in range(RING_SLOTS)]
        expected_sequences = [65, 66] + list(range(3, 65))
        slots_ok = all(slot == (seq, CONTEXT, ROW19, 0, expected_row, sample, STAGING_CALL_LR)
                       for slot, seq in zip(slots, expected_sequences))
        wrap_result = RunResult(
            state={}, context=context, table=table,
            sgc=bytes(wrap_uc.mem_read(SGC_PARAM, 0x144)), shm=ring,
            stack=bytes(wrap_uc.mem_read(STACK, STACK_SIZE)), writes=wrap_writes,
            hook_seen=True, stopped_at_resume=True,
        )
        wrap_fp, wrap_detail = footprint_ok(wrap_result, True)
        ring_ok = wrap_header == (MAGIC, VERSION, 66, 2) and slots_ok and wrap_fp
        gates.append((
            "64-slot ring wraps and counts two overwrites after 66 calls",
            ring_ok,
            f"header={wrap_header}, ring order valid={slots_ok}; {wrap_detail}",
        ))
    except (HarnessFailure, OSError, UcError, struct.error) as exc:
        gates.append(("harness completed without setup or execution error", False, str(exc)))

    failures = 0
    for name, passed, detail in gates:
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}: {detail}")
        failures += not passed
    print(f"SELFTEST {'PASS' if failures == 0 else 'FAIL'}  {len(gates) - failures} passed, {failures} failed")
    return 0 if failures == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("selftest",))
    parser.add_argument("--fw", type=Path, default=Path(os.environ.get("FW", DEFAULT_FW)))
    args = parser.parse_args()
    return selftest(args.fw)


if __name__ == "__main__":
    raise SystemExit(main())
