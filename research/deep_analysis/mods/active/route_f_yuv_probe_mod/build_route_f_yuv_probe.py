#!/usr/bin/env python3
"""Build and statically preflight the observation-only Route F YUV probe."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from capstone.arm import (
    ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG, ARM_REG_PC, ARM_REG_R0, ARM_REG_SP,
)


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
OUT_DIR = HERE / "build"
OUT_MOD = OUT_DIR / "RouteFYuvProbe.mod"
WORKSPACE_MOD = WORKSPACE / "RouteFYuvProbe.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FIRMWARE = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
TABLE_VA = 0x64718BD4
TABLE_INDEX = 136
HOOK_VA = TABLE_VA + TABLE_INDEX * 4
HOOK_STOCK = 0x63D5F031
STOCK_CALL_TARGET = 0x63D5F030
TRAMP_VA = 0x64696414
SCRATCH_VA = 0x64696300
SCRATCH_PA = 0x04696000
SCRATCH_PAGE_OFF = 0x300
WINDOW_SIZE = 0x200
TELEMETRY_SIZE = 0x40
TRAMP_OFFSET = 0x114
TRAMP_CAPACITY = WINDOW_SIZE - TRAMP_OFFSET
PACKET_SNAPSHOT_OFFSET = 0x40
PACKET_DUMP_LEN = 0x60
PACKET_SOURCE_WORD = 13
MIDREC_SNAPSHOT_OFFSET = 0xA0
MIDREC_SNAPSHOT_LEN = 0x74
MIDREC_SNAPSHOT_WORDS = 29
MIDREC_CAPTURED_WORD = 14
MIDREC_CALL_WORD = 14
MIDREC_TARGET_CALL = 0x20
BASE_MIDREC_SOURCE_ADDRESSES = (
    0x64653A20, 0x64653A78, 0x64653B18, 0x641F082C,
    0x641F0830, 0x641F0844, 0x641F0850, 0x641F0884,
    0x641EF77C, 0x641EF784, 0x641EF7B4, 0x641EF7BC,
    0x64653A24, 0x641EF4F4, 0x641EF50C, 0x641F099C,
    0x641F0738, 0x641F07E4,
)
WAVE120_MIDREC_SOURCE_ADDRESSES = (
    0x641EF500, 0x64355958, 0x6435595C,
)
WAVE121_MIDREC_SOURCE_ADDRESSES = (
    0x64347570, 0x643475A4,
    0x64347568, 0x6434759C, 0x643476A0,
    0x646BCB38, 0x646BD0D8, 0x646BC7B8,
)
MIDREC_SOURCE_ADDRESSES = (BASE_MIDREC_SOURCE_ADDRESSES +
                            WAVE120_MIDREC_SOURCE_ADDRESSES +
                            WAVE121_MIDREC_SOURCE_ADDRESSES)
ROUTE_P1_COUNTER_VA = 0x641EF500
ROUTE_GLOBAL_TABLE_VA = 0x64355958
ROUTE_GLOBAL_TABLE_LEN = 0x08
YC_TABLE_VA = 0x6433A354
YC_TABLE_STRIDE = 0x24
YC_TABLE_ROWS = 7
YC_TABLE_DUMP_LEN = YC_TABLE_STRIDE * YC_TABLE_ROWS
APL_SEL_BASES_VA = 0x641F0828
APL_SEL_BASES_LEN = 0x20
APL_BANK_EXT_VA = 0x641F0960
APL_BANK_EXT_LEN = 0x40
APL_RT_FLAGS_VA = 0x64653A20
APL_RT_FLAGS_LEN = 0xE0
APL_PORT_ROWS_VA = 0x641EF754
APL_PORT_ROWS_LEN = 0x1C0
APL_DESC_RING_VA = 0x641F0844
APL_DESC_RING_LEN = 0x80
APL_DESC_COUNT_VA = 0x64653B18
APL_DESC_COUNT_LEN = 0x08
APL_GATE_60D8_VA = 0x641EF4F4
APL_GATE_60D8_LEN = 0x30
APL_GATE_6098_VA = 0x641EF50C
APL_GATE_6098_LEN = 0x30
APL_DESC_RING2_VA = 0x641F0998
APL_DESC_RING2_LEN = 0xC0
CACHED_MODE_ROW0_VA = 0x641F06CC
CACHED_MODE_ROW1_VA = 0x641F0778
CACHED_MODE_ROW_LEN = 0xAC
MANAGER_ROW14_VA = 0x64347564
MANAGER_ROW15_VA = 0x64347598
MANAGER_ROW1A_VA = 0x6434769C
MANAGER_ROW_LEN = 0x34
FW_ZERO_FILL_RANGE = (0x64045400, 0x64696C00)
TELEMETRY_MAGIC = 0x59555650
EXPECTED_LITERALS = {SCRATCH_VA}
ENCODER_STATE_ADJUST = 0x10
PICTURE_INFO_FIELD_FROM_STATE = 0x778
PICTURE_INFO_FIELD_FROM_OBJECT = (
    ENCODER_STATE_ADJUST + PICTURE_INFO_FIELD_FROM_STATE
)
PICTURE_INFO_STRIDE = 0x0B3C
PICTURE_INFO_SCAN_COUNT = 8
PICTURE_INFO_HEAD_LEN = 0x40
PICTURE_INFO_FLAG_OFF = 0x438
PICTURE_INFO_SLOT_OFF = 0x533
PICTURE_INFO_SCAN_END_OFF = 0x654
DMM_VA_RANGE = (0x71000000, 0x72000000)
DMM_PHYS_RANGE = (0x11000000, 0x12000000)
OVERLAY_RANGES = {
    "RouteFStage3B1b": (0x64695F00, 0x64696080),
    "VcdPatch2304": (0x64696100, 0x64696180),
    "RouteFStage3B2": (0x64696200, 0x64696300),
}
BAD_RELOCS = {
    "R_ARM_ABS32", "R_ARM_GOTOFF32", "R_ARM_GOTPC", "R_ARM_GOT32",
    "R_ARM_PLT32", "R_ARM_GLOB_DAT", "R_ARM_JUMP_SLOT", "R_ARM_TARGET1",
}
CC_FLAGS = [
    "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
    "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-fno-vectorize",
    "-fno-slp-vectorize", "-ffreestanding", "-fno-builtin", "-nostdlib",
    "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
    "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
]


def run(cmd: list[str], *, cwd: Path | None = None,
        env: dict[str, str] | None = None) -> str:
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.returncode:
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
        raise SystemExit(result.returncode)
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return result.stdout


def executable(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"required tool not found: {name}")
    return found


def check_relocations(readelf: str, path: Path) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)],
                            capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    found = sorted(kind for kind in BAD_RELOCS if kind in result.stdout)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocations PASS: {path.name}")


def cfg_instructions(firmware: bytes, function_va: int) -> dict[int, tuple[str, str]]:
    """Disassemble only CFG spans anchored at a functions.json entry."""
    sys.path.insert(0, str(HERE.parent))
    from structural_map import CODE_END, trace_cfg_lite

    functions_path = HERE.parent / "functions.json"
    functions = json.loads(functions_path.read_text())
    by_va = {int(item["va"], 16): item for item in functions}
    function = by_va.get(function_va)
    if not function or not function.get("size"):
        raise SystemExit(f"CFG gate: missing functions.json span at {function_va:#x}")
    function_end = min(CODE_END, function_va + min(function["size"], 0x10000))
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False
    _, _, _, _, _, spans = trace_cfg_lite(
        md_lite, firmware, memoryview(firmware), function_va, function_end,
        set(by_va),
    )
    if not spans:
        raise SystemExit(f"CFG gate: no decoded spans for {function_va:#x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    instructions: dict[int, tuple[str, str]] = {}
    for start, end in spans:
        for insn in md.disasm(firmware[start - FW_BASE:end - FW_BASE], start):
            instructions[insn.address] = (insn.mnemonic.lower(), insn.op_str.lower())
    return instructions


def verify_source_contract() -> None:
    source = (HERE / "route_f_yuv_probe.c").read_text()
    expected = {
        "RECORD_STRIDE": PICTURE_INFO_STRIDE,
        "RECORDS_TO_SCAN": PICTURE_INFO_SCAN_COUNT,
        "RECORD_HEAD_LEN": PICTURE_INFO_HEAD_LEN,
        "RECORD_FLAG_OFF": PICTURE_INFO_FLAG_OFF,
        "RECORD_SLOT_OFF": PICTURE_INFO_SLOT_OFF,
        "RECORD_SCAN_END_OFF": PICTURE_INFO_SCAN_END_OFF,
        "PACKET_SNAPSHOT_OFFSET": PACKET_SNAPSHOT_OFFSET,
        "PACKET_DUMP_LEN": PACKET_DUMP_LEN,
        "PACKET_SOURCE_WORD": PACKET_SOURCE_WORD,
        "MIDREC_SNAPSHOT_OFFSET": MIDREC_SNAPSHOT_OFFSET,
        "MIDREC_SNAPSHOT_LEN": MIDREC_SNAPSHOT_LEN,
        "MIDREC_SNAPSHOT_WORDS": MIDREC_SNAPSHOT_WORDS,
        "MIDREC_CAPTURED_WORD": MIDREC_CAPTURED_WORD,
        "MIDREC_CALL_WORD": MIDREC_CALL_WORD,
        "MIDREC_TARGET_CALL": MIDREC_TARGET_CALL,
        "TRAMP_VA": TRAMP_VA,
        "TRAMP_OFFSET": TRAMP_OFFSET,
        "WINDOW_SIZE": WINDOW_SIZE,
        "CACHED_MODE_ROW0_VA": CACHED_MODE_ROW0_VA,
        "CACHED_MODE_ROW1_VA": CACHED_MODE_ROW1_VA,
        "CACHED_MODE_ROW_LEN": CACHED_MODE_ROW_LEN,
        "MANAGER_ROW14_VA": MANAGER_ROW14_VA,
        "MANAGER_ROW15_VA": MANAGER_ROW15_VA,
        "MANAGER_ROW1A_VA": MANAGER_ROW1A_VA,
        "MANAGER_ROW_LEN": MANAGER_ROW_LEN,
        "YC_TABLE_VA": YC_TABLE_VA,
        "YC_TABLE_STRIDE": YC_TABLE_STRIDE,
        "YC_TABLE_ROWS": YC_TABLE_ROWS,
        "APL_SEL_BASES_VA": APL_SEL_BASES_VA,
        "APL_SEL_BASES_LEN": APL_SEL_BASES_LEN,
        "APL_BANK_EXT_VA": APL_BANK_EXT_VA,
        "APL_BANK_EXT_LEN": APL_BANK_EXT_LEN,
        "APL_RT_FLAGS_VA": APL_RT_FLAGS_VA,
        "APL_RT_FLAGS_LEN": APL_RT_FLAGS_LEN,
        "APL_PORT_ROWS_VA": APL_PORT_ROWS_VA,
        "APL_PORT_ROWS_LEN": APL_PORT_ROWS_LEN,
        "APL_DESC_RING_VA": APL_DESC_RING_VA,
        "APL_DESC_RING_LEN": APL_DESC_RING_LEN,
        "APL_DESC_COUNT_VA": APL_DESC_COUNT_VA,
        "APL_DESC_COUNT_LEN": APL_DESC_COUNT_LEN,
        "APL_GATE_60D8_VA": APL_GATE_60D8_VA,
        "APL_GATE_60D8_LEN": APL_GATE_60D8_LEN,
        "ROUTE_P1_COUNTER_VA": ROUTE_P1_COUNTER_VA,
        "ROUTE_GLOBAL_TABLE_VA": ROUTE_GLOBAL_TABLE_VA,
        "ROUTE_GLOBAL_TABLE_LEN": ROUTE_GLOBAL_TABLE_LEN,
        "APL_GATE_6098_VA": APL_GATE_6098_VA,
        "APL_GATE_6098_LEN": APL_GATE_6098_LEN,
        "APL_DESC_RING2_VA": APL_DESC_RING2_VA,
        "APL_DESC_RING2_LEN": APL_DESC_RING2_LEN,
    }
    for name, value in expected.items():
        match = re.search(rf"^#define {name} (0x[0-9a-fA-F]+|[0-9]+)u$",
                          source, re.M)
        if not match or int(match.group(1), 0) != value:
            raise SystemExit(
                f"probe source gate: {name} must equal {value:#x}"
            )
    if PICTURE_INFO_HEAD_LEN != 0x40 or PICTURE_INFO_SCAN_END_OFF != 0x654:
        raise SystemExit("probe source gate: picrec head/scan bounds mismatch")
    if max(PICTURE_INFO_FLAG_OFF, PICTURE_INFO_SLOT_OFF) >= PICTURE_INFO_SCAN_END_OFF:
        raise SystemExit("probe source gate: scan span omits row activity fields")
    if PICTURE_INFO_SCAN_END_OFF > PICTURE_INFO_STRIDE:
        raise SystemExit("probe source gate: activity scan extends into the next row")
    if YC_TABLE_DUMP_LEN != 0xFC or YC_TABLE_VA + YC_TABLE_DUMP_LEN != 0x6433A450:
        raise SystemExit("probe source gate: 7 full 0x24-byte YC rows mismatch")
    if PACKET_SNAPSHOT_OFFSET < TELEMETRY_SIZE or \
            PACKET_SNAPSHOT_OFFSET + PACKET_DUMP_LEN > MIDREC_SNAPSHOT_OFFSET or \
            MIDREC_SNAPSHOT_LEN != MIDREC_SNAPSHOT_WORDS * 4 or \
            MIDREC_SNAPSHOT_OFFSET + MIDREC_SNAPSHOT_LEN != TRAMP_OFFSET:
        raise SystemExit("probe source gate: telemetry/packet/midrec/trampoline layout overlaps")
    if MIDREC_SOURCE_ADDRESSES[:18] != BASE_MIDREC_SOURCE_ADDRESSES or \
            MIDREC_SOURCE_ADDRESSES[18:21] != WAVE120_MIDREC_SOURCE_ADDRESSES or \
            MIDREC_SOURCE_ADDRESSES[21:] != WAVE121_MIDREC_SOURCE_ADDRESSES:
        raise SystemExit("midrec gate: preserve indices 0..20 and append the Wave 121 words")
    if TRAMP_CAPACITY != 0xEC or TRAMP_OFFSET != 0x114 or \
            WINDOW_SIZE != 0x200 or MIDREC_SNAPSHOT_WORDS != 29 or \
            MIDREC_SNAPSHOT_LEN != 0x74 or TRAMP_CAPACITY < 0xA0:
        raise SystemExit("scratch gate: Wave 121 snapshot/trampoline capacity mismatch")
    if TRAMP_VA != SCRATCH_VA + TRAMP_OFFSET:
        raise SystemExit("scratch gate: trampoline VA and offset disagree")
    if "for (u32 i = 0; i < WINDOW_SIZE / 4u; i++)" not in source or \
            "for (u32 i = 0; i < WINDOW_SIZE; i++)" not in source:
        raise SystemExit("scratch gate: zero and zero-check must cover WINDOW_SIZE")
    if "geometry_writes=0" not in source:
        raise SystemExit("probe source gate: missing geometry_writes=0 marker")
    if "dump_packet_off_live(&maps, packet_va)" not in source or \
            "log_value(\"packet_captured\"" not in source:
        raise SystemExit("probe source gate: missing explicit packet fallback/reporting")
    if "for (u32 start = 0; start < count; start += 10u)" not in source:
        raise SystemExit("probe source gate: word logger must emit every word in 10-word lines")
    if "DEVMEM_PAGE_CACHE_MAX 64u" not in source or \
            "map_physical_page(devmem_maps *maps, u32 pa)" not in source or \
            "page_cache[i].pa == page_pa" not in source or \
            "page_cache_count" not in source:
        raise SystemExit("probe source gate: one-fd physical-page cache/reuse missing")
    if source.count('sys_open("/dev/mem"') != 1:
        raise SystemExit("probe source gate: exactly one /dev/mem open path is required")
    off_source = source.split("NOINLINE void route_f_yuv_probe_off", 1)[-1].split(
        "void route_f_yuv_probe_life", 1)[0]
    if "route_f_yuv_probe_off status=INCOMPLETE hook_stock scratch_kept" in off_source:
        raise SystemExit("probe source gate: incomplete packet must not skip OFF dumps")
    if "zero_window(window_words)" not in off_source or \
            "dump_yc_table(&maps)" not in off_source or \
            "dump_apl_runtime_tables(&maps)" not in off_source:
        raise SystemExit("probe source gate: restored stock hook must clear telemetry scratch")
    if "picrec_hi" in source or "RECORD_DUMP_START_OFF" in source:
        raise SystemExit("probe source gate: forbidden high picture-info dump remains")
    if "dump_runtime_bss" not in source or "read_words_va(maps" not in source:
        raise SystemExit("probe source gate: runtime dumps must use the cached page reader")
    if "dump_runtime_bss(maps, \"cached_mode_row_profile0\", CACHED_MODE_ROW0_VA" not in source or \
            "dump_runtime_bss(maps, \"cached_mode_row_profile1\", CACHED_MODE_ROW1_VA" not in source:
        raise SystemExit("probe source gate: both full cached mode rows must be dumped OFF")
    expected_sources = re.search(
        r"MIDREC_SOURCE_ADDRESSES\[MIDREC_SNAPSHOT_WORDS\]\s*=\s*\{([^}]*)\}",
        source, re.S,
    )
    if not expected_sources:
        raise SystemExit("probe source gate: midrec source address list missing")
    observed_sources = tuple(
        int(value, 0) for value in re.findall(r"0x[0-9a-fA-F]+", expected_sources.group(1))
    )
    if observed_sources != MIDREC_SOURCE_ADDRESSES:
        raise SystemExit("probe source gate: midrec source address order/value mismatch")
    for address, length in ((APL_SEL_BASES_VA, APL_SEL_BASES_LEN),
                            (APL_BANK_EXT_VA, APL_BANK_EXT_LEN),
                            (APL_RT_FLAGS_VA, APL_RT_FLAGS_LEN),
                            (APL_PORT_ROWS_VA, APL_PORT_ROWS_LEN),
                            (APL_DESC_RING_VA, APL_DESC_RING_LEN),
                            (APL_DESC_COUNT_VA, APL_DESC_COUNT_LEN),
                            (APL_GATE_60D8_VA, APL_GATE_60D8_LEN),
                            (ROUTE_P1_COUNTER_VA, 4),
                            (ROUTE_GLOBAL_TABLE_VA, ROUTE_GLOBAL_TABLE_LEN),
                            (APL_GATE_6098_VA, APL_GATE_6098_LEN),
                            (APL_DESC_RING2_VA, APL_DESC_RING2_LEN),
                            (CACHED_MODE_ROW0_VA, CACHED_MODE_ROW_LEN),
                            (CACHED_MODE_ROW1_VA, CACHED_MODE_ROW_LEN),
                            (MANAGER_ROW14_VA, MANAGER_ROW_LEN),
                            (MANAGER_ROW15_VA, MANAGER_ROW_LEN),
                            (MANAGER_ROW1A_VA, MANAGER_ROW_LEN)):
        end = address + length
        if end <= address or address < 0x64000000 or end > 0x64800000 or \
                (address & 3) or (length & 3):
            raise SystemExit("probe source gate: APL BSS read span is out of bounds")
    required_dumps = (
        'dump_runtime_bss(maps, "apl_sel_bases", APL_SEL_BASES_VA',
        'dump_runtime_bss(maps, "apl_bank_ext", APL_BANK_EXT_VA',
        'dump_runtime_bss(maps, "apl_rt_flags", APL_RT_FLAGS_VA',
        'dump_runtime_bss(maps, "apl_desc_ring", APL_DESC_RING_VA',
        'dump_runtime_bss(maps, "apl_desc_cnt", APL_DESC_COUNT_VA',
        'dump_runtime_bss(maps, "apl_gate_60d8", APL_GATE_60D8_VA',
        'dump_runtime_bss(maps, "route_p1_counter", ROUTE_P1_COUNTER_VA',
        'dump_runtime_bss(maps, "route_global_table", ROUTE_GLOBAL_TABLE_VA',
        'dump_runtime_bss(maps, "apl_gate_6098", APL_GATE_6098_VA',
        'dump_runtime_bss(maps, "apl_desc_ring2", APL_DESC_RING2_VA',
        'dump_runtime_bss(maps, "manager_row_14", MANAGER_ROW14_VA',
        'dump_runtime_bss(maps, "manager_row_15", MANAGER_ROW15_VA',
        'dump_runtime_bss(maps, "manager_row_1a", MANAGER_ROW1A_VA',
        'dump_runtime_bss(maps, "cached_mode_row_profile0", CACHED_MODE_ROW0_VA',
        'dump_runtime_bss(maps, "cached_mode_row_profile1", CACHED_MODE_ROW1_VA',
        'dump_runtime_bss(maps, "apl_dma_ports", APL_PORT_ROWS_VA',
    )
    if any(call not in source for call in required_dumps):
        raise SystemExit("probe source gate: missing selector/bank/runtime-flags BSS dump")
    if 'append_text(work_line, map_at, "_map=PASS")' not in source or \
            'append_text(work_line, at, "_map=FAIL")' not in source:
        raise SystemExit("probe source gate: every cached dump must report map PASS/FAIL")
    compact_header = (
        "apl_bss_layout=sel=641f0828/20 bank=641f0960/40 "
        "flags=64653a20/e0 desc=641f0844/80 desc_cnt=64653b18/08 "
        "gate60d8=641ef4f4/30 gate6098=641ef50c/30 desc2=641f0998/c0\n"
        "apl_desc_ring2_cursor=641f099e dump_base=641f0998 halfword_aligned=yes\n"
    )
    compact_log_bytes = len(compact_header)
    for label, length in (("apl_sel_bases", APL_SEL_BASES_LEN),
                          ("apl_bank_ext", APL_BANK_EXT_LEN),
                          ("apl_rt_flags", APL_RT_FLAGS_LEN),
                          ("apl_desc_ring", APL_DESC_RING_LEN),
                          ("apl_desc_cnt", APL_DESC_COUNT_LEN),
                          ("apl_gate_60d8", APL_GATE_60D8_LEN),
                          ("apl_gate_6098", APL_GATE_6098_LEN),
                          ("apl_desc_ring2", APL_DESC_RING2_LEN)):
        for offset in range(0, length, 0x40):
            count = min(16, (length - offset) // 4)
            compact_log_bytes += len(
                f"{label} off={offset:08x}" + ("0" * (count * 8)) + "\n"
            )
    for label in ("cached_mode_row_profile0", "cached_mode_row_profile1"):
        for offset in range(0, CACHED_MODE_ROW_LEN, 0x40):
            count = min(16, (CACHED_MODE_ROW_LEN - offset) // 4)
            compact_log_bytes += len(
                f"{label} off={offset:08x}" + ("0" * (count * 8)) + "\n"
            )
    for label in ("manager_row_14", "manager_row_15", "manager_row_1a"):
        compact_log_bytes += len(f"{label} off=00000000" + ("0" * 13 * 8) + "\n")
    for label, count in (("route_p1_counter", 1), ("route_global_table", 2)):
        compact_log_bytes += len(
            f"{label} off=00000000" + ("0" * (count * 8)) + "\n"
        )
    compact_log_bytes += len("midrec_captured=0x00000001\nmidrec_call=0x00000020\n")
    compact_log_bytes += len(
        "midrec_active_bss index=00000000 off=00000000 " + ("00000000 " * 9) +
        "00000000\n"
    )
    compact_log_bytes += len(
        "midrec_active_bss index=00000000 off=00000028 " + ("00000000 " * 9) +
        "00000000\n"
    )
    compact_log_bytes += len(
        "midrec_active_bss index=00000000 off=00000050 00000000\n"
    )
    if compact_log_bytes >= 0x2800:
        raise SystemExit(
            f"probe source gate: added APL/midrec log is {compact_log_bytes} B (must be <10 KiB)"
        )
    start, end = SCRATCH_VA, SCRATCH_VA + WINDOW_SIZE
    if start < FW_ZERO_FILL_RANGE[0] or end > FW_ZERO_FILL_RANGE[1]:
        raise SystemExit("scratch gate: window is outside the firmware zero-fill range")
    if TRAMP_VA < start or TRAMP_VA + TRAMP_CAPACITY > end:
        raise SystemExit("scratch gate: trampoline is outside its owned window")
    overlaps = [
        name for name, (other_start, other_end) in OVERLAY_RANGES.items()
        if start < other_end and other_start < end
    ]
    if overlaps:
        raise SystemExit(f"scratch gate: overlaps existing windows {overlaps}")
    print(
        "Probe source gate PASS: scans 8 rows, dumps active flag438=1 "
        f"McAvcYcData heads only; added APL/midrec/cached-row log={compact_log_bytes} B (<10 KiB)"
    )
    print(
        f"Scratch gate PASS: {start:#010x}..{end - 1:#010x} is disjoint "
        f"from {', '.join(OVERLAY_RANGES)} and inside firmware zero-fill "
        f"{FW_ZERO_FILL_RANGE[0]:#010x}..{FW_ZERO_FILL_RANGE[1] - 1:#010x}"
    )


def verify_firmware(path: Path) -> bytes:
    firmware = path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(firmware)} sha256={digest}"
        )
    if HOOK_VA != 0x64718DF4:
        raise SystemExit(f"table slot arithmetic failed: {HOOK_VA:#x}")
    pointer = struct.unpack_from("<I", firmware, HOOK_VA - FW_BASE)[0]
    if pointer != HOOK_STOCK:
        raise SystemExit(f"stock table pointer mismatch: {pointer:#010x}")

    checks_by_function = {
        0x63D5F030: {0x63D5F030: ("b.w", "#0x63d5f02c")},
        0x63D5F02C: {0x63D5F02C: ("b.w", "#0x63d5e20a")},
        0x63D5E20A: {
            0x63D5E20A: ("ldr", "r0, [r0]"),
            0x63D5E20C: ("b.w", "#0x639f7dd0"),
        },
        0x639F7DD0: {
            0x639F7DDA: ("bl", "#0x63d5c098"),
            0x639F7DE4: ("bl", "#0x639f7144"),
        },
        0x639F7144: {
            0x639F7148: ("add.w", "r5, r0, #0x10"),
            0x639F7392: ("movw", "sl, #0xb3c"),
            0x639F7396: ("bl", "#0x63d5c0a0"),
            0x639F739A: ("ldr", "r3, [r0, #0xc]"),
            0x639F739E: ("mla", "sl, sl, r7, r3"),
            0x639F73B2: ("ldr.w", "r1, [sl, #0x178]"),
            0x639F73B6: ("ldr.w", "r0, [sl, #0x174]"),
            0x639F73BE: ("bl", "#0x63d61140"),
            0x639F7634: ("add.w", "r3, r4, #0xe800"),
            0x639F7638: ("add.w", "r3, r3, #0x170"),
            0x639F763C: ("add", "r1, sp, #0x34"),
            0x639F763E: ("ldr", "r0, [r3]"),
            0x639F7640: ("bl", "#0x639e3080"),
        },
        0x639E08C8: {
            0x639E0994: ("add.w", "r0, r5, #0xc8"),
            0x639E0998: ("mov", "r1, r6"),
            0x639E099A: ("mov.w", "r2, #0x20c"),
            0x639E099E: ("blx", "#0x63ad313c"),
        },
        0x639E3080: {
            0x639E4142: ("add.w", "r0, r5, #0x4b00"),
            0x639E4146: ("mov", "r1, r4"),
            0x639E4148: ("mov.w", "r2, #0x20c"),
            0x639E414C: ("adds", "r0, #0xc8"),
            0x639E414E: ("blx", "#0x63ad2a58"),
        },
        0x639F86C0: {
            0x639F871A: ("movs", "r3, #0xff"),
            0x639F8720: ("strb.w", "r3, [r4, #0x804]"),
            0x639F8724: ("movs", "r3, #0"),
            0x639F8726: ("strh.w", "r3, [r4, #0x806]"),
        },
        0x63D5C6D8: {
            0x63D5C6DE: ("ldrb.w", "r3, [r0, #0x804]"),
            0x63D5C6EC: ("strb", "r3, [r1]"),
            0x63D5C6EE: ("ldrh.w", "r3, [r0, #0x806]"),
            0x63D5C6F4: ("strh", "r3, [r1, #2]"),
        },
        0x63D5C0A0: {
            0x63D5C0A0: ("add.w", "r0, r0, #0x760"),
            0x63D5C0A4: ("adds", "r0, #0xc"),
        },
        0x63D5C0F6: {
            0x63D5C0FE: ("ldr", "r1, [r2, #0x18]"),
            0x63D5C100: ("ldr.w", "r3, [r0, #0x778]"),
            0x63D5C106: ("movw", "r8, #0xb3c"),
            0x63D5C188: ("bl", "#0x63d60d82"),
            0x63D5C19E: ("bl", "#0x63d60ed8"),
            0x63D5C1AA: ("bl", "#0x63d60866"),
        },
        0x63D5C0D8: {
            0x63D5C0D8: ("ldrb", "r3, [r2, #0x14]"),
            0x63D5C0E0: ("ldr.w", "r3, [r0, #0x6f8]"),
        },
        0x63D61140: {
            0x63D61140: ("adds", "r0, r1, r0"),
            0x63D61142: ("bic", "r0, r0, #0xff000000"),
        },
        0x63D60D82: {0x63D60DA4: ("add.w", "r1, r1, #0x650")},
        0x63D60ED8: {
            0x63D60ED8: ("adds", "r0, #4"),
            0x63D60EDA: ("b.w", "#0x639ff174"),
        },
        0x63D6330A: {0x63D6330A: ("add.w", "r1, r1, #0x720")},
        0x63D60866: {
            0x63D60866: ("adds", "r0, #4"),
            0x63D60868: ("b.w", "#0x63d6330a"),
        },
    }
    for function_va, checks in checks_by_function.items():
        instructions = cfg_instructions(firmware, function_va)
        for address, expected in checks.items():
            observed = instructions.get(address)
            if observed != expected:
                shown = "<not in CFG spans>" if observed is None else " ".join(observed)
                raise SystemExit(
                    f"firmware CFG trace mismatch at {address:#x}: {shown}; "
                    f"expected {' '.join(expected)}"
                )
    strings = (
        b"enc/imola_enc_state.cpp\0",
        b"encode_picture_loop()",
        b"enc_a_picture()",
    )
    for text in strings:
        if text not in firmware:
            raise SystemExit(f"firmware trace string absent: {text!r}")
    if PICTURE_INFO_FIELD_FROM_OBJECT != 0x788:
        raise SystemExit("picture_info root/state offset arithmetic mismatch")
    verify_source_contract()
    camera_base = 0x71772ED8
    camera_phys = camera_base - 0x60000000
    if camera_base & 3 or not (DMM_VA_RANGE[0] <= camera_base < DMM_VA_RANGE[1]) or \
            not (DMM_PHYS_RANGE[0] <= camera_phys < DMM_PHYS_RANGE[1]):
        raise SystemExit("camera telemetry pointer is outside the DMM mapping")
    print(
        f"Firmware trace PASS: {len(firmware)} B sha256={digest}; "
        f"table[{TABLE_INDEX}] VA={HOOK_VA:#010x} pointer={pointer:#010x}"
    )
    print(
        "  picture_info base: object+0x10+0x778 == object+0x788; "
        "encode loop selects base + 0xb3c*index"
    )
    print(
        f"  logged DMM pointer {camera_base:#010x} maps to PA {camera_phys:#010x}"
    )
    return firmware


def stack_gate(build_dir: Path) -> None:
    reports = list(build_dir.rglob("*.su"))
    if not reports:
        raise SystemExit("stack gate: compiler emitted no .su report")
    report = max(reports, key=lambda item: item.stat().st_mtime_ns)
    frames: list[tuple[str, int]] = []
    for line in report.read_text().splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) != 3:
            continue
        try:
            size = int(fields[1])
        except ValueError:
            continue
        if fields[2] != "static":
            raise SystemExit(f"stack gate: dynamic frame: {line}")
        frames.append((fields[0].rsplit(":", 1)[-1], size))
    if not frames:
        raise SystemExit("stack gate: no static frames")
    maximum = max(size for _, size in frames)
    total = sum(size for _, size in frames)
    if maximum > 1024 or total > 1024:
        raise SystemExit(f"stack gate: max frame={maximum}, all-frame sum={total}")
    print(f"Stack gate PASS: max frame={maximum} B; all-frame sum={total} B")


def extract_trampoline(objcopy: str, nm: str, elf: Path, out_dir: Path):
    raw_path = out_dir / "route_f_yuv_probe.text.bin"
    result = subprocess.run(
        [objcopy, "--dump-section", f".text={raw_path}", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    text = raw_path.read_bytes()
    result = subprocess.run([nm, "-n", str(elf)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    symbols = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0]):
            symbols[fields[-1]] = int(fields[0], 16)
    names = (
        "route_f_yuv_probe_tramp_start",
        "route_f_yuv_probe_tramp_code_end",
        "route_f_yuv_probe_tramp_end",
    )
    if any(name not in symbols for name in names):
        raise SystemExit("trampoline gate: missing trampoline symbols")
    start, code_end, end = (symbols[name] for name in names)
    if not (0 <= start < code_end <= end <= len(text)):
        raise SystemExit("trampoline gate: invalid section bounds")
    image, code = text[start:end], text[start:code_end]
    if not image or len(image) > TRAMP_CAPACITY or len(image) & 3:
        raise SystemExit(f"trampoline gate: invalid image size {len(image)}")
    return image, code, code_end - start


def trampoline_gate(image: bytes, code: bytes, code_size: int) -> None:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(code, TRAMP_VA))
    if not insns or insns[-1].address + insns[-1].size != TRAMP_VA + code_size:
        raise SystemExit("trampoline gate: code did not disassemble to code_end")
    literals: set[int] = set()
    direct_branches: list[tuple[int, int]] = []
    for insn in insns:
        mnemonic = insn.mnemonic.lower().split(".", 1)[0]
        if mnemonic in {"b", "beq", "bne", "bhi", "bls", "bgt", "bge",
                        "blt", "ble", "bcs", "bcc", "bmi", "bpl", "bvs",
                        "bvc", "bal", "cbz", "cbnz"} and insn.operands and \
                insn.operands[-1].type == ARM_OP_IMM:
            direct_branches.append((insn.address, insn.operands[-1].imm))
        for operand in insn.operands:
            if operand.type != ARM_OP_MEM or operand.mem.base != ARM_REG_PC:
                continue
            address = ((insn.address + 4) & ~3) + operand.mem.disp
            offset = address - TRAMP_VA
            if offset < code_size or offset + 4 > len(image) or offset & 3:
                raise SystemExit(f"trampoline literal target invalid: {address:#x}")
            literals.add(struct.unpack_from("<I", image, offset)[0])
    if literals != EXPECTED_LITERALS:
        raise SystemExit(f"trampoline literals mismatch: {sorted(hex(x) for x in literals)}")
    bad_branches = [
        (site, target) for site, target in direct_branches
        if not (TRAMP_VA <= target < TRAMP_VA + code_size)
    ]
    if bad_branches:
        raise SystemExit(f"trampoline branch gate: out-of-bounds targets {bad_branches}")
    pushes = [item for item in insns if item.mnemonic.lower() == "push"]
    pops = [item for item in insns if item.mnemonic.lower() == "pop"]
    if len(pushes) != 1 or len(pops) != 1 or \
            pushes[0].op_str.replace(" ", "") != "{r0,r1,r2,r3,r4,r5,r6,lr}" or \
            pops[0].op_str.replace(" ", "") != "{r4,r5,r6,pc}":
        raise SystemExit("trampoline stack gate: unexpected push/pop")
    stock_calls = [
        item for item in insns
        if item.mnemonic.lower().split(".", 1)[0] == "bl" and item.operands and
        item.operands[-1].type == ARM_OP_IMM
    ]
    if len(stock_calls) != 1 or \
            stock_calls[0].operands[-1].imm != STOCK_CALL_TARGET or \
            stock_calls[0].address != TRAMP_VA + 0x30:
        raise SystemExit("trampoline gate: expected exactly one direct stock callback call")
    def matching(mnemonic: str, op_str: str) -> list:
        return [item for item in insns
                if item.mnemonic.lower() == mnemonic and
                item.op_str.lower() == op_str]

    def is_reg(operand, register: int) -> bool:
        expected = f"r{register}" if register <= 15 else md.reg_name(register).lower()
        return operand.type == ARM_OP_REG and \
            md.reg_name(operand.reg).lower() == expected

    def is_mem(operand, base: int, displacement: int) -> bool:
        return operand.type == ARM_OP_MEM and \
            md.reg_name(operand.mem.base).lower() == f"r{base}" and \
            operand.mem.disp == displacement

    stock_index = next(i for i, item in enumerate(insns)
                       if item in stock_calls)
    post_call_r0_writes = []
    for item in insns[stock_index + 1:]:
        _, writes = item.regs_access()
        if ARM_REG_R0 in writes or any(
                md.reg_name(register).lower() == "r0" for register in writes):
            post_call_r0_writes.append(item)
    if post_call_r0_writes:
        sites = ", ".join(f"{item.address:#x}" for item in post_call_r0_writes)
        raise SystemExit(
            "trampoline ABI gate: post-stock instructions write r0 at " + sites
        )
    lock_loads = matching("ldrex", "r6, [r4, #4]")
    lock_stores = matching("strex", "r6, r5, [r4, #4]")
    count_loads = matching("ldrex", "r5, [r4, #8]")
    count_adds = matching("adds", "r5, #1")
    count_stores = matching("strex", "r3, r5, [r4, #8]")
    count_retries = []
    for item in insns:
        mnemonic = item.mnemonic.lower().split(".", 1)[0]
        if mnemonic == "bne" and len(item.operands) == 1 and \
                item.operands[0].type == ARM_OP_IMM:
            count_retries.append(item)
        elif mnemonic == "cbnz" and len(item.operands) == 2 and \
                is_reg(item.operands[0], 3) and \
                item.operands[1].type == ARM_OP_IMM:
            count_retries.append(item)
    if len(lock_loads) != 1 or len(lock_stores) != 1 or \
            len(count_loads) != 1 or len(count_adds) != 1 or \
            len(count_stores) != 1:
        raise SystemExit("trampoline gate: missing lock and slot call counter")
    counter_retry = next((item for item in count_retries
                          if item.operands[0].imm == count_loads[0].address), None)
    if counter_retry is None or \
            not (insns.index(count_loads[0]) < insns.index(count_adds[0]) <
                 insns.index(count_stores[0]) < insns.index(counter_retry) < stock_index):
        raise SystemExit("trampoline gate: total-call counter must use an atomic pre-call increment")
    lock_busy_branches = [item for item in insns
                          if item.mnemonic.lower().split(".", 1)[0] == "cbnz" and
                          len(item.operands) == 2 and is_reg(item.operands[0], 6) and
                          item.operands[1].type == ARM_OP_IMM and
                          item.operands[1].imm == count_loads[0].address]
    if len(lock_busy_branches) != 2 or \
            not (insns.index(lock_loads[0]) < insns.index(lock_busy_branches[0]) <
                 insns.index(lock_stores[0]) < insns.index(lock_busy_branches[1])):
        raise SystemExit("trampoline gate: lock must atomically claim once and skip busy/contended callers")
    first_call_store = matching("str", "r5, [r4, #0xc]")
    if len(first_call_store) != 1 or insns.index(first_call_store[0]) <= stock_index:
        raise SystemExit("trampoline gate: missing post-callback latch ordinal")

    midrec_cmp = matching("cmp", "r5, #0x20")
    midrec_done_load = matching("ldr", "r6, [r4, #0x38]")
    midrec_done_store = matching("str", "r5, [r4, #0x38]")
    midrec_base = matching("add.w", "r2, r4, #0xa0")
    midrec_count = matching("movs", "r1, #0x1d")
    midrec_load_ptr = matching("ldr", "r3, [r2]")
    midrec_load_value = matching("ldr", "r3, [r3]")
    midrec_store_value = matching("str", "r3, [r2]")
    midrec_step = matching("adds", "r2, #4")
    midrec_decrement = matching("subs", "r1, #1")
    midrec_loop_branch = [
        item for item in insns
        if item.mnemonic.lower().split(".", 1)[0] == "bne" and
        item.operands and item.operands[-1].type == ARM_OP_IMM and
        midrec_load_ptr and item.operands[-1].imm == midrec_load_ptr[0].address
    ]
    midrec_dmbs = [item for item in insns
                   if item.mnemonic.lower() == "dmb" and item.op_str.lower() == "sy"]
    if any(len(items) != 1 for items in (
            midrec_cmp, midrec_done_load, midrec_done_store,
            midrec_base, midrec_count, midrec_load_ptr, midrec_load_value,
            midrec_store_value, midrec_step, midrec_decrement,
            midrec_loop_branch)) or len(midrec_dmbs) != 2:
        raise SystemExit("midrec gate: expected one guarded 29-word in-place snapshot loop")
    midrec_i = insns.index(midrec_cmp[0])
    midrec_done_load_i = insns.index(midrec_done_load[0])
    midrec_done_store_i = insns.index(midrec_done_store[0])
    midrec_loop_i = insns.index(midrec_load_ptr[0])
    midrec_dmb_i = insns.index(midrec_dmbs[0])
    midrec_done_branch = next((i for i, item in enumerate(insns)
                               if i > midrec_done_load_i and
                               item.mnemonic.lower().split(".", 1)[0] == "cbnz" and
                               len(item.operands) == 2 and is_reg(item.operands[0], 6)), None)
    midrec_post_done_branch = next((i for i, item in enumerate(insns)
                                    if i > midrec_done_store_i and
                                    item.mnemonic.lower().split(".", 1)[0] == "cbnz" and
                                    len(item.operands) == 2 and is_reg(item.operands[0], 6)), None)
    midrec_done_store_i = insns.index(midrec_done_store[0])
    if not (midrec_i > stock_index and
            insns.index(midrec_done_load[0]) > midrec_i and
            insns.index(midrec_base[0]) < midrec_loop_i and
            midrec_loop_i < midrec_dmb_i <
            midrec_done_store_i and
            midrec_done_branch is not None and midrec_post_done_branch is not None and
            midrec_done_load_i < midrec_done_branch < midrec_loop_i <
            midrec_dmb_i < midrec_done_store_i <
            midrec_post_done_branch):
        raise SystemExit("midrec gate: snapshot must follow stock call and publish done after DMB")
    if midrec_done_store[0].address - midrec_dmbs[0].address > 8 or \
            insns.index(midrec_count[0]) >= midrec_loop_i or \
            insns.index(midrec_decrement[0]) >= insns.index(midrec_loop_branch[0]):
        raise SystemExit("midrec gate: invalid one-shot flag/order or 29-word loop")
    midrec_r6_writes = []
    for item in insns[midrec_done_load_i + 1:midrec_post_done_branch]:
        _, writes = item.regs_access()
        if 6 in writes:
            midrec_r6_writes.append(item.address)
    if midrec_r6_writes:
        raise SystemExit(
            f"midrec gate: callback r6 status changes during copy {midrec_r6_writes}"
        )
    loop_start = midrec_load_ptr[0].address
    if midrec_loop_branch[0].operands[-1].imm != loop_start or \
            not (insns.index(midrec_load_ptr[0]) < insns.index(midrec_load_value[0]) <
                 insns.index(midrec_store_value[0]) < insns.index(midrec_step[0]) <
                 insns.index(midrec_decrement[0]) < insns.index(midrec_loop_branch[0])):
        raise SystemExit("midrec gate: each of 29 source pointers must be replaced in place")

    latch_stores = []
    for index, item in enumerate(insns):
        mnemonic = item.mnemonic.lower().split(".", 1)[0]
        if mnemonic == "str" and len(item.operands) >= 2 and \
                is_mem(item.operands[1], 4, 4):
            source = item.operands[0]
        elif mnemonic == "strex" and len(item.operands) >= 3 and \
                is_mem(item.operands[2], 4, 4):
            source = item.operands[1]
        else:
            continue
        if source.type != ARM_OP_REG or index == 0:
            raise SystemExit("trampoline latch gate: latch store source is not a tracked register")
        previous = insns[index - 1]
        if previous.mnemonic.lower().split(".", 1)[0] != "movs" or \
                len(previous.operands) < 2 or \
                not is_reg(previous.operands[0], source.reg) or \
                previous.operands[1].type != ARM_OP_IMM or \
                previous.operands[1].imm not in (0, 1):
            raise SystemExit(
                f"trampoline latch gate: store at {item.address:#x} does not "
                "write a locally established 0/1 value"
            )
        latch_stores.append((item, previous.operands[1].imm))
    if len(latch_stores) != 2 or {value for _, value in latch_stores} != {0, 1} or \
            not any(item.mnemonic.lower().split(".", 1)[0] == "strex"
                    for item, _ in latch_stores) or \
            not any(item.mnemonic.lower().split(".", 1)[0] == "str"
                    for item, _ in latch_stores):
        raise SystemExit(
            "trampoline latch gate: every [scratch,#4] store must be boolean "
            "(atomic 1 claim and 0 retry release)"
        )

    def find_one(mnemonic: str, op_str: str):
        found = matching(mnemonic, op_str)
        if len(found) != 1:
            raise SystemExit(
                f"trampoline packet gate: expected one {mnemonic} {op_str}"
            )
        return found[0]

    source_owner_offset = find_one("movw", "r6, #0xe970")
    owner_load = find_one("ldr", "r5, [r5, r6]")
    source_packet_offset = find_one("movw", "r6, #0x4bc8")
    source_adds = []
    for item in insns:
        if item.mnemonic.lower().split(".", 1)[0] not in {"add", "adds"}:
            continue
        registers = [item.reg_name(op.reg) for op in item.operands
                     if op.type == ARM_OP_REG]
        if registers in (["r5", "r5", "r6"], ["r5", "r6"]):
            source_adds.append(item)
    if len(source_adds) != 1:
        raise SystemExit("trampoline packet gate: missing owner + 0x4bc8 add")
    source_add = source_adds[0]
    source_store = find_one("str", "r5, [r4, #0x34]")
    owner_offset_i = insns.index(source_owner_offset)
    owner_load_i = insns.index(owner_load)
    source_offset_i = insns.index(source_packet_offset)
    source_add_i = insns.index(source_add)
    source_store_i = insns.index(source_store)
    if not (owner_offset_i < owner_load_i < source_offset_i < source_add_i ==
            source_store_i - 1):
        raise SystemExit(
            "trampoline packet gate: words[13] must receive owner+0x4bc8 "
            "as soon as owner is available"
        )

    check_load0 = matching("ldm", "r5!, {r1, r2, r3}")
    check_load45 = matching("ldm", "r5!, {r2, r3, r6}")
    if len(check_load0) != 1 or len(check_load45) != 1:
        raise SystemExit(
            "trampoline packet gate: expected bounded loads of dword 0 and dwords 3–5"
        )
    packet_check_i = insns.index(check_load0[0])
    if insns.index(check_load45[0]) != packet_check_i + 1 or \
            packet_check_i <= stock_index:
        raise SystemExit(
            "trampoline packet gate: populated words +0/+0xc/+0x10/+0x14 "
            "must be loaded after the stock callback"
        )
    orrs = [item for item in insns
            if item.mnemonic.lower().split(".", 1)[0] == "orrs" and
            item.op_str.lower() in {"r1, r2", "r1, r3", "r1, r6"}]
    if len(orrs) != 3 or [item.op_str.lower() for item in orrs] != [
            "r1, r2", "r1, r3", "r1, r6"] or \
            [insns.index(item) for item in orrs] != [
                packet_check_i + 2, packet_check_i + 3, packet_check_i + 4]:
        raise SystemExit(
            "trampoline packet gate: the four payload words must be ORed together"
        )
    cbz_retries = [item for item in insns
                   if item.mnemonic.lower().split(".", 1)[0] == "cbz" and
                   len(item.operands) == 2 and is_reg(item.operands[0], 1) and
                   insns.index(item) > packet_check_i]
    if len(cbz_retries) != 1 or \
            insns.index(cbz_retries[0]) != packet_check_i + 5:
        raise SystemExit(
            "trampoline packet gate: all-zero packet words must retry"
        )
    release_zero = [item for item in insns
                    if item.mnemonic.lower().split(".", 1)[0] == "movs" and
                    item.op_str.lower() == "r6, #0"]
    lock_releases = matching("str", "r6, [r4, #4]")
    if len(release_zero) != 1 or len(lock_releases) != 1 or \
            insns.index(release_zero[0]) + 1 != insns.index(lock_releases[0]) or \
            cbz_retries[0].operands[1].imm != release_zero[0].address:
        raise SystemExit(
            "trampoline latch gate: all-zero packet retry must release word[1] to 0"
        )
    owner_null_branches = [item for item in insns
                           if item.mnemonic.lower().split(".", 1)[0] == "cbz" and
                           len(item.operands) == 2 and is_reg(item.operands[0], 5) and
                           item.operands[1].type == ARM_OP_IMM and
                           item.operands[1].imm == release_zero[0].address and
                           insns.index(item) == owner_load_i + 1]
    if len(owner_null_branches) != 1:
        raise SystemExit(
            "trampoline packet gate: null owner must release the latch before source publication"
        )
    if not (source_store_i < packet_check_i):
        raise SystemExit("trampoline packet gate: source VA must precede population check")

    copy_pairs = matching("ldm", "r5!, {r1, r2}")
    store_pairs = matching("stm", "r6!, {r1, r2}")
    copy_pairs = [item for item in copy_pairs
                  if insns.index(item) > insns.index(cbz_retries[0])]
    copy_counts = matching("movs", "r3, #0xc")
    copy_retries = [
        item for item in insns
        if item.mnemonic.lower() == "bne" and len(item.operands) == 1 and
        item.operands[0].type == ARM_OP_IMM and
        item.operands[0].imm == (copy_pairs[0].address if copy_pairs else -1)
    ]
    if len(copy_pairs) != 1 or len(store_pairs) != 1 or len(copy_counts) != 1 or \
            len(copy_retries) != 1:
        raise SystemExit("trampoline packet-path gate: expected 24-word snapshot")
    if not (insns.index(cbz_retries[0]) < insns.index(copy_pairs[0]) <
            insns.index(store_pairs[0])) or \
            insns.index(copy_counts[0]) > insns.index(copy_pairs[0]):
        raise SystemExit("trampoline gate: populated check must precede the 12-pair copy")
    dmbs = [i for i, item in enumerate(insns)
            if item.mnemonic.lower() == "dmb" and item.op_str.lower() == "sy"]
    done_stores = matching("str", "r5, [r4, #0x30]")
    if len(dmbs) != 2 or len(done_stores) != 1 or \
            not (dmbs[0] < midrec_done_store_i < insns.index(store_pairs[0]) and
                 insns.index(store_pairs[0]) < dmbs[1] <
                 insns.index(done_stores[0])):
        raise SystemExit(
            "trampoline gate: midrec and packet DONE flags must follow their DMBs"
        )
    stack = 0
    for insn in insns:
        mnemonic = insn.mnemonic.lower().split(".", 1)[0]
        if mnemonic == "push":
            stack -= 4 * len(insn.op_str.strip("{} ").split(","))
        elif mnemonic == "pop":
            stack += 4 * len(insn.op_str.strip("{} ").split(","))
        elif mnemonic in ("add", "sub") and len(insn.operands) >= 2:
            if insn.operands[0].type == ARM_OP_IMM and insn.operands[1].type == ARM_OP_IMM:
                continue
            first, second = insn.operands[:2]
            if first.type == ARM_OP_REG and first.reg == ARM_REG_SP and second.type == ARM_OP_IMM:
                stack += second.imm if mnemonic == "add" else -second.imm
    if stack != 0:
        raise SystemExit(f"trampoline stack gate: unbalanced SP delta {stack}")
    by_address = {item.address: index for index, item in enumerate(insns)}
    conditional_branches = {
        "beq", "bne", "bhi", "bls", "bgt", "bge", "blt", "ble",
        "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "cbz", "cbnz",
    }
    pending = [(0, 0)]
    visited: set[tuple[int, int]] = set()
    return_deltas: set[int] = set()
    while pending:
        index, depth = pending.pop()
        if (index, depth) in visited:
            continue
        visited.add((index, depth))
        if len(visited) > 4096:
            raise SystemExit("trampoline stack gate: control-flow state limit exceeded")
        insn = insns[index]
        mnemonic = insn.mnemonic.lower().split(".", 1)[0]
        if mnemonic == "push":
            depth -= 4 * len(insn.op_str.strip("{} ").split(","))
        elif mnemonic == "pop":
            depth += 4 * len(insn.op_str.strip("{} ").split(","))
        elif mnemonic in ("add", "sub") and len(insn.operands) >= 2:
            first, second = insn.operands[:2]
            if first.type == ARM_OP_REG and first.reg == ARM_REG_SP and \
                    second.type == ARM_OP_IMM:
                depth += second.imm if mnemonic == "add" else -second.imm

        if mnemonic == "pop" and "pc" in insn.op_str.lower():
            return_deltas.add(depth)
            continue
        if mnemonic == "bx":
            return_deltas.add(depth)
            continue
        next_index = index + 1
        if mnemonic == "b":
            pending.append((by_address[insn.operands[-1].imm], depth))
        elif mnemonic in conditional_branches:
            pending.append((by_address[insn.operands[-1].imm], depth))
            if next_index < len(insns):
                pending.append((next_index, depth))
        elif next_index < len(insns):
            pending.append((next_index, depth))
        else:
            raise SystemExit("trampoline stack gate: control path falls off code")
    if not return_deltas or return_deltas != {0}:
        raise SystemExit(
            f"trampoline stack gate: return-path SP deltas are {sorted(return_deltas)}"
        )
    print(
        f"RTOS trampoline PASS: {len(image)} B, stack delta={stack}, "
        "all return-path SP deltas=0; boolean retry latch, midrec snapshot, and APicture capture"
    )
    print("Trampoline ABI gate PASS: no post-stock instruction writes r0")
    print(
        "Trampoline latch/source gate PASS: all [scratch,#4] stores are 0/1; "
        "words[13] receives owner+0x4bc8 before packet check"
    )
    print(
        f"Trampoline branch gate PASS: {len(direct_branches)} internal branches, "
        f"one direct stock call={STOCK_CALL_TARGET:#010x}; out-of-bounds=0"
    )
    for insn in insns:
        print(f"  {insn.address:08x}: {insn.mnemonic:<8} {insn.op_str}")


def header_gate(mod_path: Path, elf: Path, objdump: str) -> None:
    raw = mod_path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header gate: short file")
    fields = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = fields
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Route F YUV Trace":
        raise SystemExit("SMOD header gate: ABI/name mismatch")
    if code_size != len(code) or code_size & 3 or bss != 0 or on != off or \
            on & 1 == 0 or on >= code_size or hooks != 0:
        raise SystemExit("SMOD header gate: code/BSS/lifecycle mismatch")
    if struct.unpack_from("<I", raw, 0x34)[0] != 0:
        raise SystemExit("SMOD header gate: f34 is not zero")
    fnv = 0x811C9DC5
    for byte in code:
        fnv = ((fnv ^ byte) * 0x01000193) & 0xFFFFFFFF
    if fnv != code_hash:
        raise SystemExit("SMOD header gate: checksum mismatch")

    result = subprocess.run(
        [objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    disassembly = result.stdout
    targets = []
    branch_targets = []
    branch_mnemonics = {
        "b", "beq", "bne", "bhi", "bls", "bgt", "bge", "blt", "ble",
        "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "bal", "cbz", "cbnz",
        "bl", "blx",
    }
    for line in disassembly.splitlines():
        match = re.match(r"\s*([0-9a-f]+):\s+([a-z]+)\s+0x([0-9a-f]+)", line, re.I)
        if match and match.group(2).lower() in branch_mnemonics:
            site = int(match.group(1), 16)
            target = int(match.group(3), 16) & ~1
            branch_targets.append((site, target))
            if match.group(2).lower() in ("bl", "blx"):
                targets.append(target)
    bad = [target for target in targets if target >= code_size]
    bad_branches = [pair for pair in branch_targets if pair[1] >= code_size]
    if bad:
        raise SystemExit(f"BL/BLX gate: out-of-bounds targets {bad}")
    if bad_branches:
        raise SystemExit(f"branch gate: out-of-bounds targets {bad_branches}")
    marker = "<route_f_yuv_probe_life>:"
    if marker not in disassembly:
        raise SystemExit("entry gate: lifecycle symbol missing")
    entry = disassembly.split(marker, 1)[1].split("\n\n", 1)[0]
    first = [line for line in entry.splitlines() if re.match(r"\s*[0-9a-f]+:", line)][:12]
    if not any(re.search(r"\bcmp\s+r0,\s*#0x?0\b|\bcbz\s+r0\b", line.lower())
               for line in first) or \
            not any(re.search(r"\b(?:beq|cbz)\b", line.lower()) for line in first) or \
            any(re.search(r"\[r0(?:\s*,|\s*\])", line.lower()) for line in first):
        raise SystemExit("entry gate: missing r0 branch or has early [r0] dereference")
    print(
        f"SMOD header PASS: name=Route F YUV Trace code={code_size} B "
        f"bss/f34=0 on=off={on:#010x} hooks={hooks}"
    )
    print(
        f"Branch gate PASS: {len(branch_targets)} direct branches/calls; "
        "out-of-bounds=0"
    )
    print("Entry gate PASS: lifecycle branches on r0 before dereferencing")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bionz", type=Path, default=DEFAULT_BIONZ)
    parser.add_argument("--zig", type=Path, default=DEFAULT_ZIG)
    parser.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    parser.add_argument("--readelf", default="llvm-readelf")
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--objcopy", default="llvm-objcopy")
    parser.add_argument("--nm", default="llvm-nm")
    args = parser.parse_args()

    verify_firmware(args.firmware)
    zig = str(args.zig.expanduser())
    if not Path(zig).is_file():
        raise SystemExit(f"Zig CLI not found: {zig}")
    linker_script = args.bionz / "tools/native_camera/mlv2/mod_v2.ld"
    if not linker_script.is_file() or not (args.bionz / "tools/research/pack_mod_v2.py").is_file():
        raise SystemExit(f"missing SMOD v2 linker or packer under {args.bionz}")
    readelf = executable(args.readelf)
    objdump = executable(args.objdump)
    objcopy = executable(args.objcopy)
    nm = executable(args.nm)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/routef_yuv_probe_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    c_obj = OUT_DIR / "route_f_yuv_probe.o"
    s_obj = OUT_DIR / "route_f_yuv_probe_trampoline.o"
    elf = OUT_DIR / "route_f_yuv_probe.elf"
    cc = [zig, "cc", *CC_FLAGS]
    run(cc + ["-c", str(HERE / "route_f_yuv_probe.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "route_f_yuv_probe_trampoline.S"), "-o", str(s_obj)], env=env)
    check_relocations(readelf, c_obj)
    check_relocations(readelf, s_obj)
    run([zig, "ld.lld", "--build-id=none", "-T", str(linker_script),
         str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    check_relocations(readelf, elf)
    stack_gate(OUT_DIR)
    image, code, code_size = extract_trampoline(objcopy, nm, elf, OUT_DIR)
    trampoline_gate(image, code, code_size)
    packed = run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Route F YUV Trace",
        "--on", "route_f_yuv_probe_life", "--off", "route_f_yuv_probe_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    header_gate(OUT_MOD, elf, objdump)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    raw = OUT_MOD.read_bytes()
    print(f"Built {OUT_MOD}: {len(raw)} B sha256={hashlib.sha256(raw).hexdigest()}")
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    if packed.strip():
        print(f"Packer: {packed.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
