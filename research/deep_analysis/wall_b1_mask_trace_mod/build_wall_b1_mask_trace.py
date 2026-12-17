#!/usr/bin/env python3
"""Build and statically preflight the Wall B1 mask telemetry module."""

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
OUT_MOD = OUT_DIR / "WallB1MaskTrace.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1MaskTrace.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FIRMWARE = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x639301C8
HOOK_STOCK = 0xB92EB130
HOOK_TAIL_CC_VA = 0x639301CC
HOOK_TAIL_1D8_VA = 0x639301D8
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_END = WINDOW_VA + WINDOW_SIZE - 1
HEADER_SIZE = 0x20
TUPLES_OFF = 0x20
TUPLE_SIZE = 0x20
LATCH_COUNT = 4
RING_COUNT = 4
RING_OFF = 0xA0
TRAMP_OFF = 0x120
TRAMP_VA = 0x64696020
TRAMP_CAPACITY = 0x140
HEADER_MAGIC = 0x544D4257
GUARD_START = 0x64696180
GUARD_END = 0x6469619F
ZERO_FILL_START = 0x64045400
ZERO_FILL_END = 0x64696C00

MUTUALLY_EXCLUSIVE = {
    "WallB1GateTrace",
    "WallB1FunnelTrace",
    "WallB1TeardownTrace",
    "RouteFStage3B1b",
    "VcdPatch2304",
    "RouteFStage3B2",
}
KNOWN_SHARED_WINDOWS = {
    "WallB1GateTrace": (0x64695F00, 0x64696180),
    "WallB1FunnelTrace": (0x64695F00, 0x64696180),
    "WallB1TeardownTrace": (0x64695F00, 0x64696180),
    "RouteFStage3B1b": (0x64695F00, 0x64696080),
    "VcdPatch2304": (0x64696100, 0x64696180),
    "RouteFStage3B2": (0x64696200, 0x64696300),
}
ROUTE_F_YUV_RANGE = (0x64696300, 0x64696500)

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
        raise SystemExit(
            f"B.W range/alignment failure: {site:#010x} -> {destination:#010x}"
        )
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
        raise SystemExit(
            f"firmware identity mismatch: bytes={len(firmware)} sha256={digest}"
        )
    hook_off = HOOK_VA - FW_BASE
    hook = struct.unpack_from("<I", firmware, hook_off)[0]
    if hook != HOOK_STOCK or firmware[hook_off:hook_off + 4] != bytes.fromhex("30 b1 2e b9"):
        raise SystemExit(f"hook stock gate: {hook:#010x} != {HOOK_STOCK:#010x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    hook_insns = list(md.disasm(firmware[hook_off:hook_off + 4], HOOK_VA))
    rendered = [(i.mnemonic.lower(), i.op_str.lower().replace(" ", ""))
                for i in hook_insns]
    if len(hook_insns) != 2 or \
            hook_insns[0].mnemonic.lower() != "cbz" or \
            hook_insns[0].op_str.lower().replace(" ", "").split(",", 1)[0] != "r0" or \
            hook_insns[1].mnemonic.lower() != "cbnz" or \
            hook_insns[1].op_str.lower().replace(" ", "").split(",", 1)[0] != "r6":
        raise SystemExit(f"hook instruction gate: unexpected stock sequence {rendered}")
    if any((insn.operands[-1].imm & ~1) != HOOK_TAIL_1D8_VA
           for insn in hook_insns):
        raise SystemExit(f"hook destination gate: stock branches do not both reach 1d8: {rendered}")
    start, end = WINDOW_VA - FW_BASE, WINDOW_VA - FW_BASE + WINDOW_SIZE
    dirty = next((i for i, byte in enumerate(firmware[start:end]) if byte), None)
    if dirty is not None:
        raise SystemExit(f"window static precheck: byte {dirty:#x} is nonzero")
    if WINDOW_VA & 3 or WINDOW_END - WINDOW_VA + 1 != WINDOW_SIZE or \
            TRAMP_VA != WINDOW_VA + TRAMP_OFF or \
            TRAMP_VA & 0xFFF != 0x20 or \
            TUPLES_OFF + LATCH_COUNT * TUPLE_SIZE != RING_OFF or \
            RING_OFF + RING_COUNT * TUPLE_SIZE != TRAMP_OFF or \
            TRAMP_OFF + TRAMP_CAPACITY != 0x260 or \
            TRAMP_OFF + TRAMP_CAPACITY > WINDOW_SIZE - 0x20:
        raise SystemExit("window geometry gate: boundary/layout mismatch")
    if not (ZERO_FILL_START <= WINDOW_VA and WINDOW_VA + WINDOW_SIZE <= ZERO_FILL_END):
        raise SystemExit("window geometry gate: outside firmware zero-fill area")
    if GUARD_START != WINDOW_END + 1 or GUARD_END != GUARD_START + 0x1F:
        raise SystemExit("guard-gap gate: expected untouched adjacent 32-byte gap")
    if WINDOW_VA < GUARD_END + 1 and GUARD_START < WINDOW_VA + WINDOW_SIZE:
        raise SystemExit("guard-gap gate: scratch window overlaps guard gap")
    if set(KNOWN_SHARED_WINDOWS) != MUTUALLY_EXCLUSIVE:
        raise SystemExit("overlap contract gate: mutually-exclusive module list changed")
    for name, (left, right) in KNOWN_SHARED_WINDOWS.items():
        if left >= right:
            raise SystemExit(f"overlap contract gate: invalid known range for {name}")
    if WINDOW_VA < ROUTE_F_YUV_RANGE[1] and ROUTE_F_YUV_RANGE[0] < WINDOW_VA + WINDOW_SIZE:
        raise SystemExit("overlap gate: must be disjoint from RouteFYuvProbe")
    site_branch = encode_bw_word(HOOK_VA, TRAMP_VA)
    if decode_bw(site_branch, HOOK_VA) != TRAMP_VA:
        raise SystemExit("hook B.W target decode mismatch")
    print(f"Firmware identity PASS: {len(firmware)} B sha256={digest}")
    print(
        f"Hook/window PASS: {HOOK_VA:#010x} stock={HOOK_STOCK:#010x}; "
        f"all {WINDOW_SIZE:#x} bytes zero; B.W->{TRAMP_VA:#010x} "
        f"word={site_branch:#010x}"
    )
    print(
        "Overlap PASS: MUTUALLY EXCLUSIVE with WallB1GateTrace, "
        "WallB1FunnelTrace, WallB1TeardownTrace, RouteFStage3B1b, "
        "VcdPatch2304, RouteFStage3B2; "
        "DISJOINT from RouteFYuvProbe (0x64696300..0x646964ff) and guard gap"
    )
    return firmware


def verify_source_contract() -> None:
    source = (HERE / "wall_b1_mask_trace.c").read_text()
    asm = (HERE / "wall_b1_mask_trace_trampoline.S").read_text()
    required_c = (
        '#define LOG_PATH "/tmp_bt/wall_b1_mask_trace.log"',
        "#define HOOK_VA 0x639301c8u", "#define HOOK_STOCK 0xb92eb130u",
        "#define HOOK_TAIL_CC_VA 0x639301ccu",
        "#define HOOK_TAIL_1D8_VA 0x639301d8u", "#define WINDOW_VA 0x64695f00u",
        "#define WINDOW_END 0x6469617fu", "#define WINDOW_SIZE 0x280u",
        "#define TRAMP_VA 0x64696020u", "#define RING_OFF 0xa0u",
        "#define TRAMP_OFF 0x120u", "#define TRAMP_CAPACITY 0x140u",
        "#define HEADER_MAGIC 0x544d4257u", "#define LATCH_COUNT 4u",
        "#define RING_COUNT 4u", "#define TUPLE_COUNT 8u",
        "#define GUARD_OFF 0x280u", "#define GUARD_SIZE 0x20u",
        '"dmb sy"', "sleep_50ms();",
        '"wall_b1_mask_trace precheck=PASS stock_hook zero_0x280"',
        '"wall_b1_mask_trace armed=PASS telemetry_only"',
        '"wall_b1_mask_trace off_hook_raw"',
        '"wall_b1_mask_trace off_hook_after"',
        '"wall_b1_mask_trace trampoline_readback=PASS"',
        '"wall_b1_mask_trace unused_slack=PASS"',
        '"wall_b1_mask_trace enter_14_15"',
        '"wall_b1_mask_trace rolling_ring"',
        '"wall_b1_mask_trace drain_polls"',
        '"wall_b1_mask_trace drain_first"',
        '"wall_b1_mask_trace drain_final"',
        '"wall_b1_mask_trace drain_ok=PASS"',
        '"wall_b1_mask_trace drain_ok=FAIL"',
        '"wall_b1_mask_trace zero_window=SKIPPED_DRAIN_FAIL"',
        '"wall_b1_mask_trace status=PASS stock_restored"',
    )
    if any(fragment not in source for fragment in required_c):
        missing = [fragment for fragment in required_c if fragment not in source]
        raise SystemExit(f"source contract gate: missing C requirements {missing}")
    if source.count('sys_open("/dev/mem"') != 1:
        raise SystemExit("source contract gate: one /dev/mem open helper required")
    if "svc" in asm.lower() or "syscall" in asm.lower():
        raise SystemExit("trampoline contract gate: syscalls are forbidden")
    for fragment in (
        "push.w  {r0-r12, lr}", "pop.w   {r0-r12, lr}",
        "subs    r2, r4, #0x14", "cmp     r2, #1", "bhi     .Lrestore",
        "add.w   r0, r9, #0xa0", "ldrex", "strex", "clrex",
        "wall_b1_mask_tramp_tail_cc:", "wall_b1_mask_tramp_tail_1d8:",
        "cbz     r0, .Ltake_1d8", "cbnz    r6, .Ltake_1d8",
    ):
        if fragment not in asm:
            raise SystemExit(f"trampoline source contract gate: missing {fragment!r}")
    print("Source contract PASS: SMOD lifecycle, exact layout, full register save, no syscall")


def check_relocations(readelf: str, path: Path) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)],
                            capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    found = sorted(kind for kind in BAD_RELOCS if kind in result.stdout)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocation gate PASS: {path.name}")


def empty_data_gate(readelf: str, elf: Path) -> None:
    result = subprocess.run([readelf, "-S", "--wide", str(elf)],
                            capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    for line in result.stdout.splitlines():
        match = re.match(
            r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)",
            line,
        )
        if match and match.group(1) in {".data", ".bss", ".got", ".got.plt"}:
            size = int(match.group(2), 16)
            if size:
                raise SystemExit(f"data gate: unexpected {match.group(1)} size {size:#x}")
    print("Data gate PASS: no initialized data/BSS/GOT payload")


def stack_gate(elf: Path) -> None:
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
    life = [size for name, size in frames if "wall_b1_mask_trace_life" in name]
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


def extract_image(objcopy: str, nm: str, elf: Path) -> tuple[bytes, int]:
    raw_path = OUT_DIR / "wall_b1_mask_trace.text.bin"
    result = subprocess.run(
        [objcopy, "--dump-section", f".text={raw_path}", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    text = raw_path.read_bytes()
    syms = symbols(nm, elf)
    names = ("wall_b1_mask_tramp_start", "wall_b1_mask_tramp_tail_cc",
             "wall_b1_mask_tramp_end", "wall_b1_mask_tramp_tail_1d8")
    if any(name not in syms for name in names):
        raise SystemExit("trampoline gate: missing exported bounds")
    start, tail, end, tail_1d8 = (syms[name] for name in names)
    if not (0 <= start < tail and tail + 4 <= end <= len(text)):
        raise SystemExit(f"trampoline gate: invalid section bounds {start:#x}/{tail:#x}/{end:#x}")
    image = bytearray(text[start:end])
    if not image or len(image) > TRAMP_CAPACITY or len(image) & 3 or \
            (tail - start) & 1 or WINDOW_SIZE - (TRAMP_OFF + len(image)) < 0x20:
        raise SystemExit(
            f"trampoline gate: size/alignment invalid ({len(image)} B; max {TRAMP_CAPACITY})"
        )
    if not (tail + 4 <= tail_1d8 and tail_1d8 + 4 <= end):
        raise SystemExit("trampoline gate: invalid second tail branch bounds")
    if (tail - start) & 3 or (tail_1d8 - start) & 3:
        raise SystemExit("trampoline gate: tail B.W words must be 4-byte aligned")
    site_branch = encode_bw_word(HOOK_VA, TRAMP_VA)
    tail_cc_branch = encode_bw_word(TRAMP_VA + tail - start, HOOK_TAIL_CC_VA)
    tail_1d8_branch = encode_bw_word(TRAMP_VA + tail_1d8 - start, HOOK_TAIL_1D8_VA)
    image[tail - start:tail - start + 4] = struct.pack("<I", tail_cc_branch)
    image[tail_1d8 - start:tail_1d8 - start + 4] = struct.pack("<I", tail_1d8_branch)
    (OUT_DIR / "wall_b1_mask_trace_trampoline.bin").write_bytes(image)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    dis = list(md.disasm(bytes(image), TRAMP_VA))
    tail_cc_insn = next((item for item in dis
                         if item.address == TRAMP_VA + tail - start), None)
    tail_1d8_insn = next((item for item in dis
                          if item.address == TRAMP_VA + tail_1d8 - start), None)
    for label, insn, destination in (
        ("cc", tail_cc_insn, HOOK_TAIL_CC_VA),
        ("1d8", tail_1d8_insn, HOOK_TAIL_1D8_VA),
    ):
        if insn is None or insn.mnemonic.lower() != "b.w" or \
                (insn.operands[0].imm & ~1) != destination:
            rendered = "missing" if insn is None else f"{insn.mnemonic} {insn.op_str}"
            raise SystemExit(f"trampoline gate: wrong {label} tail branch: {rendered}")
    if sum(i.mnemonic.lower() == "ldrex" for i in dis) < 4 or \
            sum(i.mnemonic.lower() == "strex" for i in dis) < 4:
        raise SystemExit("trampoline gate: expected atomic call/counter/latch/ring updates")
    if not any(i.mnemonic.lower() == "clrex" for i in dis):
        raise SystemExit("trampoline gate: full-latch CLREX missing")
    full_reg_tokens = ("r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7",
                       "r8", "sb", "sl", "fp", "ip", "lr")
    save = [i for i in dis if i.mnemonic.lower() == "push.w" and
            all(register in i.op_str.lower().replace("{", "").replace("}", "").replace(" ", "").split(",")
                for register in full_reg_tokens)]
    restore = [i for i in dis if i.mnemonic.lower() == "pop.w" and
               all(register in i.op_str.lower().replace("{", "").replace("}", "").replace(" ", "").split(",")
                   for register in full_reg_tokens)]
    if not save or not restore:
        raise SystemExit("trampoline gate: full r0-r12/lr preservation missing")
    if any(i.mnemonic.lower() == "svc" for i in dis):
        raise SystemExit("trampoline gate: syscall found in trampoline")
    print(
        f"Trampoline image PASS: {len(image)} B <= {TRAMP_CAPACITY}; "
        f"zero slack={WINDOW_SIZE - (TRAMP_OFF + len(image)):#x} B; "
        f"tail offsets={tail - start:#x}/{tail_1d8 - start:#x}; "
        f"hook B.W={site_branch:#010x}; tail B.W={tail_cc_branch:#010x}/"
        f"{tail_1d8_branch:#010x}"
    )
    print(
        f"Trampoline disassembly PASS: {len(dis)} Thumb instructions; "
        f"tails={tail_cc_insn.op_str}/{tail_1d8_insn.op_str}"
    )
    return bytes(image), site_branch


def branch_bounds_gate(objdump: str, nm: str, elf: Path) -> None:
    result = subprocess.run(
        [objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    code_size = max(symbols(nm, elf).values())
    branch_names = {"b", "beq", "bne", "bhi", "bls", "bgt", "bge", "blt",
                    "ble", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "cbz",
                    "cbnz", "bl", "blx"}
    branches = []
    for line in result.stdout.splitlines():
        match = re.match(r"\s*([0-9a-f]+):\s+([a-z][a-z0-9.]*)\s+(.*)$", line, re.I)
        if not match or match.group(2).lower().split(".", 1)[0] not in branch_names:
            continue
        direct = re.match(r"(?:#)?(?:0x)?([0-9a-f]+)(?:\s|$)", match.group(3).strip(), re.I)
        if direct:
            branches.append((int(match.group(1), 16), int(direct.group(1), 16) & ~1))
    bad = [(site, target) for site, target in branches if target >= code_size]
    if bad:
        raise SystemExit(f"branch bounds gate: out-of-code targets {bad}")
    print(f"Branch bounds PASS: {len(branches)} direct branches/calls; no out-of-code target")


def module_gate(mod_path: Path) -> None:
    raw = mod_path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD gate: module too short")
    fields = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = fields
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Mask Trace":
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
    print(
        f"SMOD gate PASS: {len(raw)} B code={code_size} B bss/f34=0 "
        f"on=off={on:#010x} hooks={hooks} flags={flags:#x}"
    )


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
    packer = args.bionz / "tools/research/pack_mod_v2.py"
    if not linker.is_file() or not packer.is_file():
        raise SystemExit(f"missing SMOD linker or packer under {args.bionz}")
    readelf = executable(args.readelf)
    objdump = executable(args.objdump)
    objcopy = executable(args.objcopy)
    nm = executable(args.nm)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_mask_trace_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    cc = [str(zig), "cc", *CC_FLAGS]
    c_obj = OUT_DIR / "wall_b1_mask_trace.o"
    s_obj = OUT_DIR / "wall_b1_mask_trace_trampoline.o"
    elf = OUT_DIR / "wall_b1_mask_trace.elf"
    run(cc + ["-c", str(HERE / "wall_b1_mask_trace.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "wall_b1_mask_trace_trampoline.S"), "-o", str(s_obj)], env=env)
    check_relocations(readelf, c_obj)
    check_relocations(readelf, s_obj)
    run([str(zig), "ld.lld", "--build-id=none", "-T", str(linker),
         str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    check_relocations(readelf, elf)
    empty_data_gate(readelf, elf)
    stack_gate(elf)
    trampoline, site_branch = extract_image(objcopy, nm, elf)
    if decode_bw(site_branch, HOOK_VA) != TRAMP_VA:
        raise SystemExit("hook branch gate: encoded branch does not reach trampoline")
    branch_bounds_gate(objdump, nm, elf)
    run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Wall B1 Mask Trace",
        "--on", "wall_b1_mask_trace_life", "--off", "wall_b1_mask_trace_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    module_gate(OUT_MOD)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    digest = hashlib.sha256(OUT_MOD.read_bytes()).hexdigest()
    print(f"Built {OUT_MOD}: {OUT_MOD.stat().st_size} B sha256={digest}")
    print(f"Trampoline image: {len(trampoline)} B")
    print(
        "Telemetry layout: 4 first_14_15 latches at 0x20..0x9f; "
        "4 rolling tuples at 0xa0..0x11f; trampoline at 0x120"
    )
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
