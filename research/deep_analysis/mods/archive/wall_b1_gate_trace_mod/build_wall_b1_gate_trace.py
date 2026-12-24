#!/usr/bin/env python3
"""Build and statically preflight the bounded Wall B1 return-tail trace."""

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
OUT_MOD = OUT_DIR / "WallB1GateTrace.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1GateTrace.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FIRMWARE = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x63777824
HOOK_STOCK = 0xB0044628
HOOK_CONTINUE = 0x63777828
WINDOW_VA = 0x64695F00
WINDOW_END = 0x6469617F
WINDOW_SIZE = 0x280
HEADER_SIZE = 0x20
TUPLES_OFF = 0x20
TUPLE_SIZE = 0x20
TUPLE_COUNT = 10
TRAMP_OFF = 0x160
TRAMP_CAPACITY = 0x120
TRAMP_VA = 0x64696060
GUARD_START = 0x64696180
GUARD_END = 0x6469619F
ZERO_FILL_START = 0x64045400
ZERO_FILL_END = 0x64696C00

WALL_A_RANGES = {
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
    print(f"Firmware identity PASS: {len(firmware)} B sha256={digest}")
    hook_off = HOOK_VA - FW_BASE
    hook = struct.unpack_from("<I", firmware, hook_off)[0]
    if hook != HOOK_STOCK:
        raise SystemExit(f"hook stock gate: {hook:#010x} != {HOOK_STOCK:#010x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    hook_insns = list(md.disasm(firmware[hook_off:hook_off + 4], HOOK_VA))
    if [(i.mnemonic.lower(), i.op_str.lower().replace(" ", "")) for i in hook_insns] != [
            ("mov", "r0,r5"), ("add", "sp,#0x10")]:
        raise SystemExit(f"hook instruction gate: unexpected stock sequence {hook_insns}")
    tail = list(md.disasm(firmware[hook_off + 4:hook_off + 8], HOOK_CONTINUE))
    if len(tail) != 1 or tail[0].mnemonic.lower().split(".", 1)[0] != "pop" or \
            "r4" not in tail[0].op_str.lower() or "pc" not in tail[0].op_str.lower():
        raise SystemExit(f"hook continuation gate: expected pop {{r4-r8,pc}}, got {tail}")
    start, end = WINDOW_VA - FW_BASE, WINDOW_VA - FW_BASE + WINDOW_SIZE
    dirty = next((i for i, byte in enumerate(firmware[start:end]) if byte), None)
    if dirty is not None:
        raise SystemExit(f"window static precheck: byte {dirty:#x} is nonzero")
    if WINDOW_END - WINDOW_VA + 1 != WINDOW_SIZE or \
            TRAMP_VA != WINDOW_VA + TRAMP_OFF or \
            TRAMP_OFF + TRAMP_CAPACITY != WINDOW_SIZE:
        raise SystemExit("window geometry gate: boundary/layout mismatch")
    if not (ZERO_FILL_START <= WINDOW_VA and WINDOW_VA + WINDOW_SIZE <= ZERO_FILL_END):
        raise SystemExit("window geometry gate: outside firmware zero-fill area")
    if GUARD_START != WINDOW_END + 1 or GUARD_END != GUARD_START + 0x1F:
        raise SystemExit("guard-gap gate: expected untouched 32-byte gap immediately after window")
    for name, (start_va, end_va) in WALL_A_RANGES.items():
        if WINDOW_VA < end_va and start_va < WINDOW_END + 1:
            if name not in ("RouteFStage3B1b", "VcdPatch2304"):
                raise SystemExit(f"overlap gate: unexpected physical overlap with {name}")
    if WINDOW_VA < ROUTE_F_YUV_RANGE[1] and ROUTE_F_YUV_RANGE[0] < WINDOW_END + 1:
        raise SystemExit("overlap gate: WallB1GateTrace must be disjoint from RouteFYuvProbe")
    site_branch = encode_bw_word(HOOK_VA, TRAMP_VA)
    if decode_bw(site_branch, HOOK_VA) != TRAMP_VA:
        raise SystemExit("hook B.W target decode mismatch")
    print(
        f"Hook/window PASS: {HOOK_VA:#010x} stock={HOOK_STOCK:#010x}; "
        f"all {WINDOW_SIZE} window bytes zero; B.W->{TRAMP_VA:#010x}"
    )
    print(
        "Overlap PASS: MUTUALLY EXCLUSIVE with RouteFStage3B1b, VcdPatch2304, "
        "RouteFStage3B2; DISJOINT from RouteFYuvProbe"
    )
    return firmware


def verify_source_contract() -> None:
    source = (HERE / "wall_b1_gate_trace.c").read_text()
    asm = (HERE / "wall_b1_gate_trace_trampoline.S").read_text()
    required_c = (
        '#define LOG_PATH "/tmp_bt/wall_b1_gate_trace.log"',
        "#define WINDOW_VA 0x64695f00u", "#define WINDOW_END 0x6469617fu",
        "#define WINDOW_SIZE 0x280u", "#define TRAMP_OFF 0x160u",
        "#define TRAMP_CAPACITY 0x120u", "#define HOOK_VA 0x63777824u",
        "#define HOOK_STOCK 0xb0044628u", "#define HOOK_CONTINUE 0x63777828u",
        "#define STATE_VA 0x64653a78u", "#define P0_VA 0x641ef4f4u",
        "#define P1_VA 0x641ef500u", "#define HEADER_SIZE 0x20u",
        "#define TUPLE_SIZE 0x20u", "#define TUPLE_COUNT 10u",
        "*hook = site_branch;", '"dmb sy"', "sleep_50ms();",
        '"wall_b1_gate_trace total_calls_drain1"',
        '"wall_b1_gate_trace total_calls_drain2"',
        '"wall_b1_gate_trace trampoline_readback=PASS"',
        '"wall_b1_gate_trace unused_slack=PASS"',
        '"wall_b1_gate_trace status=PASS stock_restored"',
    )
    if any(fragment not in source for fragment in required_c):
        missing = [fragment for fragment in required_c if fragment not in source]
        raise SystemExit(f"source contract gate: missing C requirements {missing}")
    if "push.w  {r0-r3, r12, lr}" not in asm or \
            "pop.w   {r0-r3, r12, lr}" not in asm or \
            "ldrex" not in asm or "strex" not in asm or \
            "mov     r0, r5" not in asm or "add     sp, #0x10" not in asm:
        raise SystemExit("trampoline source gate: register save/atomic/replay sequence missing")
    if "0x646961a0" in source or "0xde" in source.lower():
        raise SystemExit("trampoline source gate: no self-check or adjacent test-fill reference allowed")
    if source.count('sys_open("/dev/mem"') != 1:
        raise SystemExit("source contract gate: one /dev/mem open per lifecycle action required")
    print("Source contract PASS: exact layout, no trampoline self-check, single aligned hook word")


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
    sections = {}
    for line in result.stdout.splitlines():
        match = re.match(
            r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+"
            r"[0-9a-fA-F]+\s+([0-9a-fA-F]+)", line
        )
        if match:
            sections[match.group(1)] = int(match.group(2), 16)
    dirty = {name: sections.get(name, 0) for name in (".bss", ".data")
             if sections.get(name, 0)}
    if dirty:
        raise SystemExit(f"writable sections gate: unexpected data {dirty}")
    print("Writable sections PASS: .bss/.data empty")


def stack_gate(obj: Path) -> None:
    reports = list(OUT_DIR.rglob("*.su"))
    if not reports:
        raise SystemExit("stack gate: compiler emitted no .su report")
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
    if not frames:
        raise SystemExit("stack gate: no .su frames")
    life = [size for name, size in frames if "wall_b1_gate_trace_life" in name]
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


def extract_image(objcopy: str, nm: str, elf: Path) -> tuple[bytes, int, int]:
    raw_path = OUT_DIR / "wall_b1_gate_trace.text.bin"
    result = subprocess.run(
        [objcopy, "--dump-section", f".text={raw_path}", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    text = raw_path.read_bytes()
    syms = symbols(nm, elf)
    names = ("wall_b1_gate_tramp_start", "wall_b1_gate_tramp_tail",
             "wall_b1_gate_tramp_end")
    if any(name not in syms for name in names):
        raise SystemExit("trampoline gate: missing exported bounds")
    start, tail, end = (syms[name] for name in names)
    if not (0 <= start < tail and tail + 4 <= end <= len(text)):
        raise SystemExit(f"trampoline gate: invalid section bounds {start:#x}/{tail:#x}/{end:#x}")
    image = bytearray(text[start:end])
    if not image or len(image) > TRAMP_CAPACITY or len(image) & 3 or (tail - start) & 3:
        raise SystemExit(f"trampoline gate: size/alignment invalid ({len(image)} B)")
    site_branch = encode_bw_word(HOOK_VA, TRAMP_VA)
    tail_branch = encode_bw_word(TRAMP_VA + tail - start, HOOK_CONTINUE)
    image[tail - start:tail - start + 4] = struct.pack("<I", tail_branch)
    (OUT_DIR / "wall_b1_gate_trace_trampoline.bin").write_bytes(image)
    print(
        f"Trampoline image PASS: {len(image)} B <= {TRAMP_CAPACITY}; "
        f"tail offset={tail - start:#x}; hook B.W={site_branch:#010x}; "
        f"tail B.W={tail_branch:#010x}"
    )
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    dis = list(md.disasm(bytes(image), TRAMP_VA))
    tail_insn = next((item for item in dis
                      if item.address == TRAMP_VA + tail - start), None)
    if tail_insn is None or tail_insn.mnemonic.lower() != "b.w" or \
            (tail_insn.operands[0].imm & ~1) != HOOK_CONTINUE:
        rendered = "missing" if tail_insn is None else f"{tail_insn.mnemonic} {tail_insn.op_str}"
        raise SystemExit(f"trampoline gate: wrong tail branch at declared offset: {rendered}")
    if sum(i.mnemonic.lower() == "ldrex" for i in dis) < 3 or \
            sum(i.mnemonic.lower() == "strex" for i in dis) < 3:
        raise SystemExit("trampoline gate: expected atomic call/histogram/latch operations")
    if not any(i.mnemonic.lower() == "uxth" for i in dis):
        raise SystemExit("trampoline gate: missing state low-halfword stalled check")
    print(f"Trampoline disassembly PASS: {len(dis)} Thumb instructions; tail={tail_insn.op_str}")
    return bytes(image), site_branch, tail - start


def branch_bounds_gate(objdump: str, elf: Path) -> None:
    result = subprocess.run(
        [objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    code_size = max(symbols("llvm-nm", elf).values())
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


def module_gate(mod_path: Path, elf: Path) -> None:
    raw = mod_path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD gate: module too short")
    fields = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = fields
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Gate Trace":
        raise SystemExit("SMOD gate: magic/version/display-name mismatch")
    if code_size != len(code) or code_size & 3 or bss != 0 or \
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
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_gate_trace_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    c_obj = OUT_DIR / "wall_b1_gate_trace.o"
    s_obj = OUT_DIR / "wall_b1_gate_trace_trampoline.o"
    elf = OUT_DIR / "wall_b1_gate_trace.elf"
    cc = [str(zig), "cc", *CC_FLAGS]
    run(cc + ["-c", str(HERE / "wall_b1_gate_trace.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "wall_b1_gate_trace_trampoline.S"), "-o", str(s_obj)], env=env)
    check_relocations(readelf, c_obj)
    check_relocations(readelf, s_obj)
    run([str(zig), "ld.lld", "--build-id=none", "-T", str(linker),
         str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    check_relocations(readelf, elf)
    empty_data_gate(readelf, elf)
    stack_gate(c_obj)
    trampoline, site_branch, _ = extract_image(objcopy, nm, elf)
    if decode_bw(site_branch, HOOK_VA) != TRAMP_VA:
        raise SystemExit("hook branch gate: encoded branch does not reach trampoline")
    branch_bounds_gate(objdump, elf)
    packed = run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Wall B1 Gate Trace",
        "--on", "wall_b1_gate_trace_life", "--off", "wall_b1_gate_trace_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    module_gate(OUT_MOD, elf)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    digest = hashlib.sha256(OUT_MOD.read_bytes()).hexdigest()
    print(f"Built {OUT_MOD}: {OUT_MOD.stat().st_size} B sha256={digest}")
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    if packed.strip():
        print(f"Packer: {packed.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
