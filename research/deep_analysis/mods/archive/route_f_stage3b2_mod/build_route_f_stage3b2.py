#!/usr/bin/env python3
"""Build and preflight the stateless RouteFStage3B2 SMOD v2 module."""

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

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG, ARM_REG_PC, ARM_REG_SP


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
OUT_DIR = HERE / "build"
OUT_MOD = OUT_DIR / "RouteFStage3B2.mod"
WORKSPACE_MOD = WORKSPACE / "RouteFStage3B2.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"

HOOK_SLOT_VA = 0x64719700
HOOK_PAGE_PA = 0x04719000
HOOK_PAGE_OFF = 0x700
HOOK_STOCK = 0x63D5EA6D
TRAMP_VA = 0x64696280
SCRATCH_VA = 0x64696200
SCRATCH_PAGE_PA = 0x04696000
SCRATCH_PAGE_OFF = 0x200
SCRATCH_SIZE = 0x100
TRAMP_CAPACITY = 0x80
TELEMETRY_MAGIC = 0x13373B20
PATCH_BEFORE = 0x08700F00
PATCH_AFTER = 0x09000F00
DONE_MAGIC = 0x1337D002
EXPECTED_LITERALS = {
    SCRATCH_VA, PATCH_BEFORE, PATCH_AFTER, HOOK_STOCK, DONE_MAGIC,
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
    output = result.stdout
    found = sorted(kind for kind in BAD_RELOCS if kind in output)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocations PASS: {path.name}")


def stack_gate(build_dir: Path) -> None:
    reports = list(build_dir.rglob("*.su"))
    if not reports:
        raise SystemExit("stack gate: compiler emitted no .su report")
    report = max(reports, key=lambda path: path.stat().st_mtime_ns)
    frames: list[tuple[str, int]] = []
    for line in report.read_text().splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) != 3:
            continue
        name = fields[0].rsplit(":", 1)[-1]
        try:
            size = int(fields[1])
        except ValueError:
            continue
        if fields[2] != "static":
            raise SystemExit(f"stack gate: dynamic frame: {line}")
        frames.append((name, size))
    if not frames:
        raise SystemExit("stack gate: .su report had no static frames")
    # Summing every C frame is a conservative upper bound for any call path.
    total = sum(size for _name, size in frames)
    maximum = max(size for _name, size in frames)
    if maximum > 1024 or total > 1024:
        raise SystemExit(f"stack gate: max frame={maximum} B, all-frame sum={total} B")
    print(f"Stack gate PASS: max frame={maximum} B; conservative all-frame sum={total} B")


def composition_gate() -> None:
    if HOOK_PAGE_PA + HOOK_PAGE_OFF != 0x04719700:
        raise SystemExit("composition gate: hook PA/page offset mismatch")
    if SCRATCH_PAGE_PA + SCRATCH_PAGE_OFF != 0x04696200:
        raise SystemExit("composition gate: scratch PA/page offset mismatch")
    if SCRATCH_VA != 0x64696200 or TRAMP_VA != SCRATCH_VA + 0x80:
        raise SystemExit("composition gate: scratch/trampoline VA mismatch")
    new_range = (SCRATCH_VA, SCRATCH_VA + SCRATCH_SIZE)
    other_ranges = {
        "RouteFStage3B1b": (0x64695F00, 0x64696080),
        "VcdPatch2304": (0x64696100, 0x64696180),
    }
    for name, (start, end) in other_ranges.items():
        if new_range[0] < end and start < new_range[1]:
            raise SystemExit(f"composition gate: scratch overlaps {name}")
    print(
        "Composition gate PASS: hook PA=0x04719700; scratch "
        "0x64696200..0x646962ff disjoint from B1b and VcdPatch2304"
    )


def read_symbols(nm: str, elf: Path) -> dict[str, int]:
    symbols: dict[str, int] = {}
    result = subprocess.run([nm, "-n", str(elf)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0]):
            symbols[fields[-1]] = int(fields[0], 16)
    return symbols


def extract_trampoline(objcopy: str, nm: str, elf: Path, out_dir: Path):
    raw_path = out_dir / "route_f_stage3b2.text.bin"
    result = subprocess.run(
        [objcopy, "--dump-section", f".text={raw_path}", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    text = raw_path.read_bytes()
    symbols = read_symbols(nm, elf)
    required = (
        "route_f_stage3b2_tramp_start",
        "route_f_stage3b2_tramp_code_end",
        "route_f_stage3b2_tramp_end",
    )
    missing = [name for name in required if name not in symbols]
    if missing:
        raise SystemExit(f"trampoline gate: missing symbols {missing}")
    start, code_end, end = (symbols[name] for name in required)
    if not (0 <= start < code_end <= end <= len(text)):
        raise SystemExit(
            f"trampoline gate: invalid .text range start={start:#x} "
            f"code_end={code_end:#x} end={end:#x} text={len(text):#x}"
        )
    image = text[start:end]
    code = text[start:code_end]
    if not image or len(image) > TRAMP_CAPACITY or (len(image) & 3):
        raise SystemExit(f"trampoline gate: image size {len(image)} exceeds/alignment fails 0x80 B")
    if (start & 3) or ((code_end - start) & 1):
        raise SystemExit("trampoline gate: source alignment is invalid")
    return image, code, code_end - start


def disassemble_trampoline(image: bytes, code: bytes, code_size: int) -> None:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    insns = list(md.disasm(code, TRAMP_VA))
    if not insns or insns[-1].address + insns[-1].size != TRAMP_VA + code_size:
        raise SystemExit("trampoline gate: code did not disassemble through code_end")

    literal_values: set[int] = set()
    literal_loads = 0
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
            if offset < code_size or offset + 4 > len(image) or (offset & 3):
                raise SystemExit(
                    f"literal gate: {insn.mnemonic} at {insn.address:#x} targets "
                    f"invalid pool address {address:#x}"
                )
            value = struct.unpack_from("<I", image, offset)[0]
            if value not in EXPECTED_LITERALS:
                raise SystemExit(
                    f"literal gate: unexpected pool word {value:#010x} at {address:#010x}"
                )
            literal_values.add(value)
            literal_loads += 1
    if literal_values != EXPECTED_LITERALS or literal_loads != len(EXPECTED_LITERALS):
        raise SystemExit(
            f"literal gate: values={sorted(hex(x) for x in literal_values)} loads={literal_loads}"
        )
    bad_branches = [
        (site, target) for site, target in direct_branches
        if not (TRAMP_VA <= target < TRAMP_VA + code_size)
    ]
    if bad_branches:
        raise SystemExit(f"trampoline branch gate: out-of-bounds targets {bad_branches}")

    pushes = [i for i in insns if i.mnemonic.lower().startswith("push")]
    pops = [i for i in insns if i.mnemonic.lower().startswith("pop")]
    if len(pushes) != 1 or len(pops) != 1:
        raise SystemExit("trampoline stack gate: expected one push and one pop")
    if pushes[0].op_str.replace(" ", "") != "{r0,r1,r2,r3,r4,r5,r6,lr}":
        raise SystemExit(f"trampoline stack gate: unexpected push {pushes[0].op_str}")
    if pops[0].op_str.replace(" ", "") != "{r4,r5,r6,pc}":
        raise SystemExit(f"trampoline stack gate: unexpected pop {pops[0].op_str}")

    stack_delta = 0
    for insn in insns:
        mnemonic = insn.mnemonic.lower().split(".", 1)[0]
        if mnemonic == "push":
            registers = insn.op_str.strip("{} ").split(",")
            stack_delta -= 4 * len(registers)
        elif mnemonic == "pop":
            registers = insn.op_str.strip("{} ").split(",")
            stack_delta += 4 * len(registers)
        elif mnemonic in ("add", "sub") and len(insn.operands) >= 2:
            first, second = insn.operands[:2]
            if first.type == ARM_OP_REG and first.reg == ARM_REG_SP and second.type == ARM_OP_IMM:
                stack_delta += second.imm if mnemonic == "add" else -second.imm
    if stack_delta != 0:
        raise SystemExit(f"trampoline stack gate: unbalanced SP delta {stack_delta}")

    if not any(i.mnemonic.lower().startswith("ldm") and "sp" in i.op_str.lower()
               and "r0" in i.op_str.lower() and "r3" in i.op_str.lower() for i in insns):
        raise SystemExit("trampoline gate: missing original r0-r3 reload from SP")
    if not any(i.mnemonic.lower() == "blx" and i.op_str.lower() == "r5" for i in insns):
        raise SystemExit("trampoline gate: missing stock call through r5")

    print(f"RTOS trampoline PASS: VA={TRAMP_VA:#010x}, image={len(image)} B, code={code_size} B")
    print("  literal loads: " + ", ".join(f"{x:#010x}" for x in sorted(literal_values)))
    print(f"  push/pop stack delta: {stack_delta} B")
    print(f"Trampoline branch gate PASS: {len(direct_branches)} direct branches; out-of-bounds=0")
    for insn in insns:
        print(f"  {insn.address:08x}: {insn.mnemonic:<8} {insn.op_str}")


def header_and_entry_gate(mod_path: Path, elf: Path, objdump: str) -> None:
    raw = mod_path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header gate: file shorter than header")
    header = struct.unpack_from("<III32s6I", raw, 0)
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = header
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or name.split(b"\0", 1)[0] != b"Route F Stage 3B-2":
        raise SystemExit("SMOD header gate: magic/version/name mismatch")
    if (code_size != len(code) or (code_size & 3) or bss != 0 or on != off or
            (on & 1) == 0 or on >= code_size or hooks != 0):
        raise SystemExit(
            f"SMOD header gate: code={code_size}/{len(code)} bss={bss} "
            f"on/off={on:#x}/{off:#x} hooks={hooks}"
        )
    if struct.unpack_from("<I", raw, 0x34)[0] != 0:
        raise SystemExit("SMOD header gate: f34 is not zero")

    result = subprocess.run([
        objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(elf),
    ], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    disassembly = result.stdout
    targets: list[int] = []
    branch_targets: list[tuple[int, int]] = []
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
    out_of_bounds = [target for target in targets if target >= code_size]
    if out_of_bounds:
        raise SystemExit(f"BL/BLX gate: out-of-bounds targets {out_of_bounds}")
    bad_branches = [pair for pair in branch_targets if pair[1] >= code_size]
    if bad_branches:
        raise SystemExit(f"branch gate: out-of-bounds targets {bad_branches}")

    marker = "<route_f_stage3b2_life>:"
    if marker not in disassembly:
        raise SystemExit("entry gate: lifecycle symbol missing from disassembly")
    entry = disassembly.split(marker, 1)[1].split("\n\n", 1)[0]
    first = [line for line in entry.splitlines() if re.match(r"\s*[0-9a-f]+:", line)][:12]
    has_zero_compare = any(re.search(r"\bcmp\s+r0,\s*#0x?0\b|\bcbz\s+r0\b", x.lower())
                           for x in first)
    has_branch = any(re.search(r"\b(?:beq|cbz)\b", x.lower()) for x in first)
    has_deref = any(re.search(r"\[r0(?:\s*,|\s*\])", x.lower()) for x in first)
    if not has_zero_compare or not has_branch or has_deref:
        raise SystemExit("entry gate: expected r0 test/branch without [r0] dereference")

    fnv = 0x811C9DC5
    for byte in code:
        fnv = ((fnv ^ byte) * 0x01000193) & 0xFFFFFFFF
    if fnv != code_hash:
        raise SystemExit("SMOD header gate: code checksum mismatch")
    print(
        f"SMOD header PASS: name=Route F Stage 3B-2 code={code_size} B "
        f"bss/f34=0 on=off={on:#010x} hooks={hooks}"
    )
    print(
        f"Branch gate PASS: {len(branch_targets)} direct branches/calls; "
        "out-of-bounds=0"
    )
    print("Entry gate PASS: " + " | ".join(re.sub(r"\s+", " ", x.strip()) for x in first[:6]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bionz", type=Path, default=DEFAULT_BIONZ)
    parser.add_argument("--zig", type=Path, default=DEFAULT_ZIG)
    parser.add_argument("--readelf", default="llvm-readelf")
    parser.add_argument("--objdump", default="llvm-objdump")
    parser.add_argument("--objcopy", default="llvm-objcopy")
    parser.add_argument("--nm", default="llvm-nm")
    args = parser.parse_args()

    zig = str(args.zig.expanduser())
    if not Path(zig).is_file():
        raise SystemExit(f"Zig CLI not found: {zig}")
    linker_script = args.bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer = args.bionz / "tools/research/pack_mod_v2.py"
    if not linker_script.is_file() or not packer.is_file():
        raise SystemExit(f"missing SMOD v2 linker or packer under {args.bionz}")

    readelf = executable(args.readelf)
    objdump = executable(args.objdump)
    objcopy = executable(args.objcopy)
    nm = executable(args.nm)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/routef_stage3b2_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")

    c_obj = OUT_DIR / "route_f_stage3b2.o"
    s_obj = OUT_DIR / "route_f_stage3b2_trampoline.o"
    elf = OUT_DIR / "route_f_stage3b2.elf"
    cc = [zig, "cc", *CC_FLAGS]
    run(cc + ["-c", str(HERE / "route_f_stage3b2.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "route_f_stage3b2_trampoline.S"), "-o", str(s_obj)], env=env)
    check_relocations(readelf, c_obj)
    check_relocations(readelf, s_obj)
    run([zig, "ld.lld", "--build-id=none", "-T", str(linker_script),
         str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    check_relocations(readelf, elf)
    stack_gate(OUT_DIR)
    composition_gate()

    image, trampoline_code, code_size = extract_trampoline(objcopy, nm, elf, OUT_DIR)
    if code_size > TRAMP_CAPACITY:
        raise SystemExit(f"trampoline code {code_size} B exceeds 0x80 B capacity")
    disassemble_trampoline(image, trampoline_code, code_size)

    packed = run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Route F Stage 3B-2",
        "--on", "route_f_stage3b2_life", "--off", "route_f_stage3b2_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    header_and_entry_gate(OUT_MOD, elf, objdump)
    WORKSPACE_MOD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    raw = OUT_MOD.read_bytes()
    print(f"Built {OUT_MOD}: {len(raw)} B sha256={hashlib.sha256(raw).hexdigest()}")
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    if packed.strip():
        print(f"Packer: {packed.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
