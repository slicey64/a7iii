#!/usr/bin/env python3
"""Build and preflight the Wall B1 wrapper telemetry module."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
OUT_DIR = HERE / "build"
OUT_MOD = OUT_DIR / "WallB1WrapperTrace.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1WrapperTrace.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FIRMWARE = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x638E62C0
HOOK_STOCK = 0x43F8E92D
HOOK_TAIL_VA = 0x638E62C4
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_END = WINDOW_VA + WINDOW_SIZE - 1
HEADER_SIZE = 0x20
TUPLES_OFF = 0x20
TUPLE_SIZE = 0x20
ACTIVE_LATCH_COUNT = 4
BURST_LATCH_COUNT = 4
BURST_OFF = 0xA0
TRAMP_OFF = 0x120
TRAMP_VA = 0x64696020
TRAMP_TARGET = 0x140
TRAMP_CAPACITY = 0x150
TRAILING_SLACK = 0x10
HEADER_MAGIC = 0x54574257
GUARD_START = 0x64696180
GUARD_END = 0x6469619F
ZERO_FILL_START = 0x64045400
ZERO_FILL_END = 0x64696C00
ROUTE_F_YUV_RANGE = (0x64696300, 0x64696500)

MUTUALLY_EXCLUSIVE = {
    "WallB1GateTrace", "WallB1FunnelTrace", "WallB1TeardownTrace",
    "WallB1MaskTrace", "RouteFStage3B1b", "VcdPatch2304", "RouteFStage3B2",
}
KNOWN_SHARED_WINDOWS = {
    "WallB1GateTrace": (0x64695F00, 0x64696180),
    "WallB1FunnelTrace": (0x64695F00, 0x64696180),
    "WallB1TeardownTrace": (0x64695F00, 0x64696180),
    "WallB1MaskTrace": (0x64695F00, 0x64696180),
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


def encode_bw_word(site: int, destination: int) -> int:
    delta = destination - (site + 4)
    if delta & 1 or not -(1 << 24) <= delta <= (1 << 24) - 2:
        raise SystemExit(f"B.W range/alignment failure: {site:#010x}->{destination:#010x}")
    bits = delta & 0x01FFFFFF
    s = (bits >> 24) & 1
    i1 = (bits >> 23) & 1
    i2 = (bits >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    first = 0xF000 | (s << 10) | ((bits >> 12) & 0x03FF)
    second = 0x9000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x07FF)
    return first | (second << 16)


def decode_bw(word: int, site: int) -> int:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    decoded = list(md.disasm(struct.pack("<I", word), site))
    if len(decoded) != 1 or decoded[0].mnemonic.lower() != "b.w":
        raise SystemExit(f"B.W gate: {word:#010x} at {site:#010x} did not decode as B.W")
    return decoded[0].operands[0].imm & ~1


def verify_firmware(path: Path) -> bytes:
    firmware = path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(f"firmware identity mismatch: bytes={len(firmware)} sha256={digest}")
    hook_off = HOOK_VA - FW_BASE
    hook_bytes = firmware[hook_off:hook_off + 4]
    hook = struct.unpack_from("<I", firmware, hook_off)[0]
    if hook != HOOK_STOCK or hook_bytes != bytes.fromhex("2d e9 f8 43"):
        raise SystemExit(f"hook stock gate: {hook:#010x} bytes={hook_bytes.hex()}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(hook_bytes, HOOK_VA))
    if len(insns) != 1 or insns[0].mnemonic.lower() != "push.w":
        raise SystemExit(f"hook decode gate: unexpected {[(x.mnemonic, x.op_str) for x in insns]}")
    rendered_regs = {x.strip().lower() for x in insns[0].op_str.strip("{} ").split(",")}
    if rendered_regs != {"r3", "r4", "r5", "r6", "r7", "r8", "sb", "lr"}:
        raise SystemExit(f"hook register gate: {insns[0].op_str}")
    start, end = WINDOW_VA - FW_BASE, WINDOW_VA - FW_BASE + WINDOW_SIZE
    dirty = next((i for i, byte in enumerate(firmware[start:end]) if byte), None)
    if dirty is not None:
        raise SystemExit(f"window zero gate: byte {dirty:#x} is nonzero")
    if HOOK_VA & 3 or TRAMP_VA != WINDOW_VA + TRAMP_OFF:
        raise SystemExit("hook/window alignment gate failed")
    if TUPLES_OFF + ACTIVE_LATCH_COUNT * TUPLE_SIZE != BURST_OFF or \
            BURST_OFF + BURST_LATCH_COUNT * TUPLE_SIZE != TRAMP_OFF:
        raise SystemExit("tuple geometry gate failed")
    if TRAMP_OFF + TRAMP_CAPACITY + TRAILING_SLACK != WINDOW_SIZE:
        raise SystemExit("trampoline capacity/slack gate failed")
    if not (ZERO_FILL_START <= WINDOW_VA and WINDOW_VA + WINDOW_SIZE <= ZERO_FILL_END):
        raise SystemExit("window lies outside verified firmware zero-fill interval")
    if GUARD_START != WINDOW_END + 1 or GUARD_END != GUARD_START + 0x1F:
        raise SystemExit("guard gap geometry gate failed")
    if not (WINDOW_END < ROUTE_F_YUV_RANGE[0] or ROUTE_F_YUV_RANGE[1] <= WINDOW_VA):
        raise SystemExit("wrapper window overlaps RouteFYuvProbe")
    if not (WINDOW_END < GUARD_START or GUARD_END < WINDOW_VA):
        raise SystemExit("wrapper window overlaps guard gap")
    if set(KNOWN_SHARED_WINDOWS) != MUTUALLY_EXCLUSIVE:
        raise SystemExit("mutually-exclusive module inventory mismatch")
    for name, (left, right) in KNOWN_SHARED_WINDOWS.items():
        if left >= right:
            raise SystemExit(f"invalid known window for {name}")
        if WINDOW_VA < right and left < WINDOW_VA + WINDOW_SIZE:
            print(f"Overlap contract: mutually exclusive with {name} [{left:#x}, {right:#x})")
    print(
        f"Firmware gate PASS: bytes={len(firmware)} sha256={digest}; "
        f"hook=0x{HOOK_VA:08x} raw={hook:#010x} {insns[0].mnemonic} {insns[0].op_str}; "
        f"zero window={WINDOW_VA:#010x}..{WINDOW_END:#010x} ({WINDOW_SIZE:#x} B)"
    )
    print(
        f"Window gate PASS: header={HEADER_SIZE:#x}; active tuples={TUPLES_OFF:#x}..{BURST_OFF-1:#x}; "
        f"burst tuples={BURST_OFF:#x}..{TRAMP_OFF-1:#x}; trampoline={TRAMP_VA:#010x}; "
        f"target={TRAMP_TARGET:#x}, max={TRAMP_CAPACITY:#x}, trailing slack>={TRAILING_SLACK:#x}"
    )
    print("Disjoint gate PASS: RouteFYuvProbe [0x64696300,0x64696500) and guard [0x64696180,0x646961a0)")
    return firmware


def verify_source_contract() -> None:
    source = (HERE / "wall_b1_wrapper_trace.c").read_text()
    asm = (HERE / "wall_b1_wrapper_trace_trampoline.S").read_text()
    required_c = (
        '#define LOG_PATH "/tmp_bt/wall_b1_wrapper_trace.log"',
        "#define HOOK_VA 0x638e62c0u", "#define HOOK_STOCK 0x43f8e92du",
        "#define HOOK_TAIL_C4_VA 0x638e62c4u", "#define WINDOW_VA 0x64695f00u",
        "#define WINDOW_END 0x6469617fu", "#define WINDOW_SIZE 0x280u",
        "#define TRAMP_VA 0x64696020u", "#define BURST_OFF 0xa0u",
        "#define TRAMP_OFF 0x120u", "#define TRAMP_CAPACITY 0x150u",
        "#define TRAILING_SLACK 0x10u",
        "#define HEADER_MAGIC 0x54574257u", "#define ACTIVE_LATCH_COUNT 4u",
        "#define BURST_LATCH_COUNT 4u", '"dmb sy"', "sleep_50ms();",
        "while (drain_polls < 30u && stable_reads < 3u)",
        "if (stable_reads >= 3u) drain_ok = 1;",
        '"wall_b1_wrapper_trace precheck=PASS stock_hook zero_0x280"',
        '"wall_b1_wrapper_trace armed=PASS telemetry_only"',
        '"wall_b1_wrapper_trace off_hook_raw"', '"wall_b1_wrapper_trace off_hook_after"',
        '"wall_b1_wrapper_trace trampoline_readback=PASS"',
        '"wall_b1_wrapper_trace unused_slack=PASS"',
        '"wall_b1_wrapper_trace active_r1_9"', '"wall_b1_wrapper_trace burst_calls"',
        '"wall_b1_wrapper_trace cnt_r1_9_active_t01"',
        '"wall_b1_wrapper_trace cnt_r1_9_active_t2"',
        '"wall_b1_wrapper_trace cnt_r1_1d"', '"wall_b1_wrapper_trace reserved"',
        '"wall_b1_wrapper_trace drain_polls"', '"wall_b1_wrapper_trace drain_first"',
        '"wall_b1_wrapper_trace drain_final"', '"wall_b1_wrapper_trace drain_ok=PASS"',
        '"wall_b1_wrapper_trace drain_ok=FAIL"',
        '"wall_b1_wrapper_trace zero_window=SKIPPED_DRAIN_FAIL"',
        '"wall_b1_wrapper_trace status=PASS stock_restored"',
        'if (!drain_ok) {', 'if (trampoline_ok && slack_ok && header_ok && zero_ok)',
        '*hook = site_branch;', 'wall_b1_wrapper_tramp_literals',
    )
    missing = [fragment for fragment in required_c if fragment not in source]
    if missing:
        raise SystemExit(f"source contract gate: missing C requirements {missing}")
    if source.count('sys_open("/dev/mem"') != 1:
        raise SystemExit("source contract gate: one /dev/mem open helper required")
    if source.count("*hook = site_branch;") != 1:
        raise SystemExit("ON hook write gate: expected exactly one aligned hook word store")
    if "zero_window(window_words);" not in source.split("if (!drain_ok)", 1)[1]:
        raise SystemExit("OFF safety gate: wipe must follow the drain guard")
    if re.search(r"\b(?:bl|blx|svc)\b", asm, re.I):
        raise SystemExit("trampoline contract gate: external calls and syscalls are forbidden")
    for fragment in (
        "push.w  {r0-r12, lr}", "pop.w   {r0-r12, lr}",
        "movs    r3, #4", "mov     r8, r3", "mov     r10, r3",
        "cmp     r8, #4", "blo     .Ltuple", "cmp     r10, #4",
        "bhs     .Lrestore", "lsls    r3, r3, #16",
        "stmia.w r12, {r0-r7}",
        "wall_b1_wrapper_tramp_tail_c4:",
        "wall_b1_wrapper_tramp_literals:",
        "push.w  {r3, r4, r5, r6, r7, r8, sb, lr}",
    ):
        if fragment not in asm:
            raise SystemExit(f"trampoline source contract gate: missing {fragment!r}")
    if "tst     r8, r10" in asm or "INC_WORD 8" in asm or "INC_WORD 12" in asm or \
            "INC_WORD 20" in asm or "INC_WORD 16" not in asm:
        raise SystemExit("trampoline source contract gate: stale tuple predicate/counters remain")
    if asm.count("stmia.w r12, {r0-r7}") != 2:
        raise SystemExit("trampoline source contract gate: expected two direct tuple stores")
    if "callback" in source.lower() or "capture" in source.lower():
        raise SystemExit("source contract gate: RTOS path must not reference module callback code")
    print("Source contract PASS: exact one-word hook, safe OFF drain guard, self-contained trampoline")


def no_relocations(readelf: str, path: Path) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    if re.search(r"(?m)^\s*[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+R_ARM_", result.stdout):
        raise SystemExit(f"trampoline relocation gate: relocations found in {path.name}\n{result.stdout}")
    print(f"Trampoline relocation gate PASS: {path.name} has no relocations")


def check_relocations(readelf: str, path: Path) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    found = sorted(kind for kind in BAD_RELOCS if kind in result.stdout)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocation gate PASS: {path.name}")


def empty_data_gate(readelf: str, elf: Path) -> None:
    result = subprocess.run([readelf, "-S", "--wide", str(elf)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    for line in result.stdout.splitlines():
        match = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)", line)
        if match and match.group(1) in {".data", ".bss", ".got", ".got.plt"}:
            size = int(match.group(2), 16)
            if size:
                raise SystemExit(f"data gate: unexpected {match.group(1)} size {size:#x}")
    print("Data gate PASS: no initialized data/BSS/GOT payload")


def stack_gate() -> None:
    reports = list(OUT_DIR.glob("*.su"))
    if not reports:
        print("Stack usage report SKIP: this Zig clang emitted no .su file")
        return
    report = max(reports, key=lambda item: item.stat().st_mtime_ns)
    frames = []
    for line in report.read_text().splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) != 3:
            continue
        try:
            size = int(fields[1])
        except ValueError:
            continue
        if fields[2] != "static":
            raise SystemExit(f"stack gate: dynamic frame {line}")
        frames.append((fields[0].rsplit(":", 1)[-1], size))
    life = [size for name, size in frames if "wall_b1_wrapper_trace_life" in name]
    if not life or max(size for _, size in frames) > 1024:
        raise SystemExit(f"stack gate: excessive or missing lifecycle frames {frames}")
    print(f"Stack gate PASS: lifecycle={max(life)} B, max-frame={max(x[1] for x in frames)} B")


def symbols(nm: str, elf: Path) -> dict[str, int]:
    result = subprocess.run([nm, "-n", str(elf)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    found = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0]):
            found[fields[-1]] = int(fields[0], 16)
    return found


def extract_image(objcopy: str, objdump: str, nm: str, elf: Path) -> tuple[bytes, int]:
    raw_path = OUT_DIR / "wall_b1_wrapper_trace.text.bin"
    result = subprocess.run([objcopy, "--dump-section", f".text={raw_path}", str(elf)],
                            capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    text = raw_path.read_bytes()
    syms = symbols(nm, elf)
    names = ("wall_b1_wrapper_tramp_start", "wall_b1_wrapper_tramp_tail_c4",
             "wall_b1_wrapper_tramp_literals", "wall_b1_wrapper_tramp_end")
    if any(name not in syms for name in names):
        raise SystemExit("trampoline gate: missing exported bounds")
    start, tail, literals, end = (syms[name] for name in names)
    if not (0 <= start < tail and tail + 4 == literals and
            literals + 24 == end <= len(text)):
        raise SystemExit(f"trampoline gate: invalid section bounds {start:#x}/{tail:#x}/{literals:#x}/{end:#x}")
    image = bytearray(text[start:end])
    if not image or len(image) > TRAMP_CAPACITY or len(image) & 3 or \
            (tail - start) & 3 or (literals - start) & 3 or \
            WINDOW_SIZE - (TRAMP_OFF + len(image)) < TRAILING_SLACK:
        raise SystemExit(f"trampoline gate: size/alignment invalid ({len(image)} B; max {TRAMP_CAPACITY})")
    pool = struct.unpack_from("<6I", image, literals - start)
    wanted_pool = (0x64695F00, 0x64347569, 0x63D44026,
                   0x638E6352, 0x64653A78, 0x641EF4F4)
    if len(set(pool)) != 6 or set(pool) != set(wanted_pool):
        raise SystemExit(f"literal pool gate: expected six shared RTOS constants, got {pool!r}")
    site_branch = encode_bw_word(HOOK_VA, TRAMP_VA)
    tail_branch = encode_bw_word(TRAMP_VA + tail - start, HOOK_TAIL_VA)
    image[tail - start:tail - start + 4] = struct.pack("<I", tail_branch)
    (OUT_DIR / "wall_b1_wrapper_trace_trampoline.bin").write_bytes(image)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    code_size = literals - start
    dis = list(md.disasm(bytes(image[:code_size]), TRAMP_VA))
    if sum(item.size for item in dis) != code_size:
        raise SystemExit("trampoline disassembly gate: code region has undecoded bytes")

    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}

    def normalized_register(name: str) -> str:
        name = name.strip().lower()
        return aliases.get(name, name)

    def register_set(insn) -> set[str]:
        return {
            normalized_register(reg)
            for reg in insn.op_str.strip("{} ").split(",")
        }

    def normalized_operands(insn) -> list[str]:
        return [normalized_register(reg) for reg in insn.op_str.split(",")]

    tail_insn = next((item for item in dis if item.address == TRAMP_VA + tail - start), None)
    if tail_insn is None or tail_insn.mnemonic.lower() != "b.w" or \
            (tail_insn.operands[0].imm & ~1) != HOOK_TAIL_VA:
        raise SystemExit(f"trampoline gate: wrong tail branch {tail_insn}")
    full_register_set = {*(f"r{index}" for index in range(13)), "lr"}
    if not any(i.mnemonic.lower() == "push.w" and
               register_set(i) == full_register_set for i in dis):
        raise SystemExit("trampoline gate: full r0-r12/lr save missing")
    if not any(i.mnemonic.lower() == "pop.w" and
               register_set(i) == full_register_set for i in dis):
        raise SystemExit("trampoline gate: full r0-r12/lr restore missing")
    tail_index = next((idx for idx, i in enumerate(dis)
                       if i.address == TRAMP_VA + tail - start), None)
    push_index = tail_index - 1 if tail_index is not None else None
    # Permit only alignment NOPs between the recreated push and the B.W tail.
    if push_index is not None and dis[push_index].mnemonic.lower() == "nop":
        push_index -= 1
    stock_push_registers = {"r3", "r4", "r5", "r6", "r7", "r8", "r9", "lr"}
    if push_index is None or push_index < 0 or \
            dis[push_index].mnemonic.lower() != "push.w" or \
            register_set(dis[push_index]) != stock_push_registers:
        raise SystemExit("trampoline gate: recreated stock push missing before tail")
    if any(i.mnemonic.lower() in {"bl", "blx", "svc"} for i in dis):
        raise SystemExit("trampoline gate: external call or syscall found")
    init_r3 = next((i.address for i in dis if i.mnemonic.lower() == "movs" and
                    i.op_str.lower().replace(" ", "") == "r3,#4"), None)
    init_r8 = next((i.address for i in dis if i.mnemonic.lower() == "mov" and
                    normalized_operands(i) == ["r8", "r3"]), None)
    init_r10 = next((i.address for i in dis if i.mnemonic.lower() == "mov" and
                     normalized_operands(i) == ["r10", "r3"]), None)
    first_branch = next((i.address for i in dis if i.mnemonic.lower().split(".", 1)[0]
                         in {"b", "beq", "bne", "bhi", "blo", "bhs", "cbz", "cbnz"}), None)
    if init_r3 is None or init_r8 is None or init_r10 is None or first_branch is None or \
            not (init_r3 < init_r8 < first_branch and init_r3 < init_r10 < first_branch):
        raise SystemExit("trampoline gate: active/burst slots must start rejected before branching")
    branch_names = {"b", "beq", "bne", "bhi", "blo", "bhs", "bls", "bgt", "bge",
                    "blt", "ble", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "cbz", "cbnz"}
    branches = []
    for insn in dis:
        mnemonic = insn.mnemonic.lower().split(".", 1)[0]
        if mnemonic not in branch_names:
            continue
        target = insn.operands[-1].imm & ~1
        if insn.address == tail_insn.address:
            if target != HOOK_TAIL_VA:
                raise SystemExit("trampoline tail branch target mismatch")
        elif not (TRAMP_VA <= target < TRAMP_VA + tail - start):
            raise SystemExit(f"trampoline internal branch escapes image: {insn.address:#x}->{target:#x}")
        branches.append((insn.address, target))

    literal_refs = set()
    for insn in dis:
        if insn.mnemonic.lower().split(".", 1)[0] != "ldr":
            continue
        match = re.search(r"\[pc,\s*#?(0x[0-9a-f]+|[0-9]+)\]", insn.op_str, re.I)
        if not match:
            continue
        displacement = int(match.group(1), 0)
        target = ((insn.address + 4) & ~3) + displacement
        if not (TRAMP_VA + literals - start <= target < TRAMP_VA + end - start):
            raise SystemExit(f"trampoline literal escapes RTOS image: {insn.address:#x}->{target:#x}")
        literal_refs.add(target)
    referenced_values = {
        struct.unpack_from("<I", image, address - TRAMP_VA)[0]
        for address in literal_refs
    }
    if referenced_values != set(wanted_pool):
        raise SystemExit(f"trampoline literal reference gate: referenced={referenced_values!r}")
    if sum(i.mnemonic.lower() == "ldrex" for i in dis) < 3 or \
            sum(i.mnemonic.lower() == "strex" for i in dis) < 3:
        raise SystemExit("trampoline atomic gate: total and both latches require exclusive updates")

    objdis = subprocess.run([objdump, "-d", "--triple=thumbv7-linux-gnueabi",
                             "--no-show-raw-insn", str(elf)], capture_output=True, text=True)
    if objdis.returncode:
        raise SystemExit(objdis.stderr or objdis.stdout)
    code_size = max(syms.values())
    branch_names = {"b", "beq", "bne", "bhi", "blo", "bhs", "bls", "bgt", "bge",
                    "blt", "ble", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "cbz", "cbnz", "bl", "blx"}
    branches = []
    for line in objdis.stdout.splitlines():
        match = re.match(r"\s*([0-9a-f]+):\s+([a-z][a-z0-9.]*)\s+(.*)$", line, re.I)
        if not match or match.group(2).lower().split(".", 1)[0] not in branch_names:
            continue
        direct = re.match(r"(?:#)?(?:0x)?([0-9a-f]+)(?:\s|$)", match.group(3).strip(), re.I)
        if direct:
            branches.append((int(match.group(1), 16), int(direct.group(1), 16) & ~1))
    bad = [(site, target) for site, target in branches if target >= code_size]
    if bad:
        raise SystemExit(f"branch bounds gate: out-of-code targets {bad}")
    print(f"Branch bounds PASS: {len(branches)} trampoline branches remain internal except the C4 tail")
    print(
        f"Trampoline image PASS: {len(image)} B (target <= {TRAMP_TARGET}, hard max {TRAMP_CAPACITY}); "
        f"zero slack={WINDOW_SIZE - (TRAMP_OFF + len(image)):#x} B; "
        f"hook B.W={site_branch:#010x}; tail B.W={tail_branch:#010x}"
    )
    print(f"Trampoline disassembly PASS: {len(dis)} Thumb instructions; six literals; no calls; tail={tail_insn.op_str}")
    return bytes(image), site_branch


def module_gate(mod_path: Path) -> None:
    raw = mod_path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD gate: module too short")
    fields = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = fields
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Wrapper Trace":
        raise SystemExit("SMOD gate: magic/version/display-name mismatch")
    if code_size != len(code) or code_size & 3 or flags != 0 or bss != 0 or \
            on != off or not (on & 1) or (on & ~1) >= code_size or hooks != 0:
        raise SystemExit("SMOD gate: code/BSS/lifecycle/hooks mismatch")
    if struct.unpack_from("<I", raw, 0x34)[0] != 0:
        raise SystemExit("SMOD gate: f34 is not zero")
    fnv = 0x811C9DC5
    for byte in code:
        fnv = ((fnv ^ byte) * 0x01000193) & 0xFFFFFFFF
    if fnv != code_hash:
        raise SystemExit("SMOD gate: FNV-1a checksum mismatch")
    print(f"SMOD gate PASS: {len(raw)} B code={code_size} B bss/f34=0 on=off={on:#010x} hooks={hooks} flags={flags:#x}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bionz", type=Path, default=DEFAULT_BIONZ)
    ap.add_argument("--zig", type=Path, default=DEFAULT_ZIG)
    ap.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    ap.add_argument("--readelf", default="llvm-readelf")
    ap.add_argument("--objdump", default="llvm-objdump")
    ap.add_argument("--objcopy", default="llvm-objcopy")
    ap.add_argument("--nm", default="llvm-nm")
    args = ap.parse_args()

    verify_firmware(args.firmware)
    verify_source_contract()
    zig = args.zig.expanduser()
    if not zig.is_file():
        raise SystemExit(f"Zig CLI not found: {zig}")
    linker = args.bionz / "tools/native_camera/mlv2/mod_v2.ld"
    if not linker.is_file() or not (args.bionz / "tools/research/pack_mod_v2.py").is_file():
        raise SystemExit(f"missing SMOD linker or packer under {args.bionz}")
    readelf = executable(args.readelf)
    objdump = executable(args.objdump)
    objcopy = executable(args.objcopy)
    nm = executable(args.nm)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_wrapper_trace_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    cc = [str(zig), "cc", *CC_FLAGS]
    c_obj = OUT_DIR / "wall_b1_wrapper_trace.o"
    s_obj = OUT_DIR / "wall_b1_wrapper_trace_trampoline.o"
    elf = OUT_DIR / "wall_b1_wrapper_trace.elf"
    run(cc + ["-c", str(HERE / "wall_b1_wrapper_trace.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "wall_b1_wrapper_trace_trampoline.S"), "-o", str(s_obj)], env=env)
    check_relocations(readelf, c_obj)
    check_relocations(readelf, s_obj)
    no_relocations(readelf, s_obj)
    run([str(zig), "ld.lld", "--build-id=none", "-T", str(linker),
         str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    check_relocations(readelf, elf)
    empty_data_gate(readelf, elf)
    stack_gate()
    _, site_branch = extract_image(objcopy, objdump, nm, elf)
    if decode_bw(site_branch, HOOK_VA) != TRAMP_VA:
        raise SystemExit("hook branch gate: encoded branch does not reach trampoline")
    run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Wall B1 Wrapper Trace",
        "--on", "wall_b1_wrapper_trace_life", "--off", "wall_b1_wrapper_trace_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    module_gate(OUT_MOD)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    digest = hashlib.sha256(OUT_MOD.read_bytes()).hexdigest()
    print(f"Built {OUT_MOD}: {OUT_MOD.stat().st_size} B sha256={digest}")
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
