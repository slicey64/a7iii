#!/usr/bin/env python3
"""Build and preflight the five-word Path 1A Spica 3e00 geometry variant."""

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
WORKSPACE = HERE.parents[2]
OUT_DIR = HERE / "build"
OUT_MOD = OUT_DIR / "WallB1Spica2048Fix3e00.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1Spica2048Fix3e00.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FIRMWARE = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
PHYS_DELTA = 0x60000000
PAGE_PA = 0x03A45000
PAGE_VA = PAGE_PA + PHYS_DELTA
PAGE_SIZE = 0x1000
EXPECTED_TARGETS = (
    (0x494, 0x63A45494, 0x6F04F5B3, 0x6FF8F5B3,
     "cmp.w", "r3, #0x840", "r3, #0x7c0"),
    (0x49C, 0x63A4549C, 0x6F07F5B2, 0x6F00F5B2,
     "cmp.w", "r2, #0x870", "r2, #0x800"),
    (0x4A4, 0x63A454A4, 0x5170F44F, 0x5178F44F,
     "mov.w", "r1, #0x3c00", "r1, #0x3e00"),
    (0x4A8, 0x63A454A8, 0x1029F240, 0x1000F240,
     "movw", "r0, #0x129", "r0, #0x100"),
    (0x478, 0x63A45478, 0xD1226F07, 0xD10B6F07,
     "bne", "#0x63a454c2", "#0x63a45494"),
)
DISASM_START = 0x63A4546C
DISASM_END = 0x63A454EE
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
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"required tool not found: {name}")
    return path


def normalize_op(op_str: str) -> str:
    return re.sub(r"\s+", "", op_str.lower())


def one_instruction(md: Cs, raw: bytes, va: int):
    decoded = list(md.disasm(raw, va, count=1))
    if len(decoded) != 1 or decoded[0].size != len(raw):
        raise SystemExit(f"Capstone could not decode one {len(raw)}-byte instruction at {va:#010x}")
    return decoded[0]


def verify_firmware(path: Path) -> bytes:
    firmware = path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(
            f"firmware identity mismatch: bytes={len(firmware)} sha256={digest}"
        )
    print(f"Firmware identity PASS: {len(firmware)} B sha256={digest}")
    return firmware


def parse_targets(source: str) -> list[tuple[int, int, int, int]]:
    try:
        body = source.split("#define PATCH_TARGETS(X)", 1)[1].split(
            "#define PATCH_ROW", 1
        )[0]
    except IndexError as exc:
        raise SystemExit("source gate: missing PATCH_TARGETS table") from exc
    rows = []
    for args in re.findall(r"\bX\(([^)]*)\)", body):
        fields = [part.strip().rstrip("uU") for part in args.split(",")]
        if len(fields) != 4:
            raise SystemExit(f"source gate: malformed target row {args!r}")
        try:
            rows.append(tuple(int(field, 0) for field in fields))
        except ValueError as exc:
            raise SystemExit(f"source gate: malformed target value {args!r}") from exc
    return rows


def verify_source_and_stock(source_path: Path, firmware: bytes) -> None:
    source = source_path.read_text(encoding="utf-8")
    targets = parse_targets(source)
    expected = [item[:4] for item in EXPECTED_TARGETS]
    if targets != expected:
        raise SystemExit(f"source gate: exact target list mismatch: {targets!r}")
    if '"/dev/mem"' not in source or \
            '"/tmp_bt/wall_b1_spica_2048_fix_3e00.log"' not in source:
        raise SystemExit("source gate: /dev/mem and fixed log path required")
    if "O_RDWR | O_SYNC" not in source or "PAGE_PA >> 12" not in source or \
            "NR_mmap2" not in source or "PAGE_SIZE 0x1000u" not in source:
        raise SystemExit("source gate: expected one 0x1000-byte /dev/mem page mapping")
    if "*word = value;" not in source or '"dmb sy"' not in source:
        raise SystemExit("source gate: aligned u32 store and dmb sy required")
    required = (
        "for (u32 i = 0; i < BRANCH_TARGET_INDEX; i++)\n            write_word(page, &PATCHES[i], PATCHES[i].patched);",
        "write_word(page, &PATCHES[BRANCH_TARGET_INDEX],\n                   PATCHES[BRANCH_TARGET_INDEX].patched);",
        "write_word(page, &PATCHES[BRANCH_TARGET_INDEX],\n                   PATCHES[BRANCH_TARGET_INDEX].stock);",
        "if (wait_50ms() < 0)",
        '"wall_b1_spica_2048_fix_3e00 precheck=FAIL refusing_all_writes"',
        '"wall_b1_spica_2048_fix_3e00 precheck=PASS all_stock"',
        '"wall_b1_spica_2048_fix_3e00 precheck=PASS stock_or_patched"',
        '"wall_b1_spica_2048_fix_3e00 armed=PASS"',
        '"wall_b1_spica_2048_fix_3e00 status=PASS stock_restored"',
        '"wall_b1_spica_2048_fix_3e00 status=PASS already_stock"',
        '"wall_b1_spica_2048_fix_3e00 precheck_hook_raw"',
        '"off_before"',
    )
    missing = [fragment for fragment in required if fragment not in source]
    if missing:
        raise SystemExit(f"source gate: lifecycle order/logging missing {missing!r}")
    for forbidden in ("0x64695f00", "0x6469617f", "0x64696000"):
        if forbidden in source.lower():
            raise SystemExit(f"source gate: scratch-window reference forbidden: {forbidden}")

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    for index, (page_off, va, stock, patched, mnemonic,
                stock_op, patched_op) in enumerate(EXPECTED_TARGETS):
        pa = va - PHYS_DELTA
        if pa != PAGE_PA + page_off or pa & 3 or not PAGE_PA <= pa < PAGE_PA + PAGE_SIZE:
            raise SystemExit(f"target[{index}] is not a 4-byte-aligned word in the exact page")
        file_off = va - FW_BASE
        raw = firmware[file_off:file_off + 4]
        if raw != stock.to_bytes(4, "little"):
            raise SystemExit(
                f"firmware stock mismatch at {va:#010x}: {raw.hex()} != "
                f"{stock.to_bytes(4, 'little').hex()}"
            )
        if index < 4:
            before = one_instruction(md, raw, va)
            after = one_instruction(md, patched.to_bytes(4, "little"), va)
            if before.mnemonic.lower() != mnemonic or normalize_op(before.op_str) != normalize_op(stock_op):
                raise SystemExit(f"stock instruction mismatch at {va:#010x}: {before.mnemonic} {before.op_str}")
            if after.mnemonic.lower() != mnemonic or normalize_op(after.op_str) != normalize_op(patched_op):
                raise SystemExit(f"patch instruction mismatch at {va:#010x}: {after.mnemonic} {after.op_str}")
        else:
            # The aligned u32 contains cmp.w's high halfword and the following BNE.
            branch_va = va + 2
            stock_branch = one_instruction(md, raw[2:], branch_va)
            patch_branch = one_instruction(md, patched.to_bytes(4, "little")[2:], branch_va)
            if stock_branch.mnemonic.lower() != "bne" or normalize_op(stock_branch.op_str) != normalize_op(stock_op):
                raise SystemExit(f"stock redirect mismatch at {branch_va:#010x}: {stock_branch.op_str}")
            if patch_branch.mnemonic.lower() != "bne" or normalize_op(patch_branch.op_str) != normalize_op(patched_op):
                raise SystemExit(f"patch redirect mismatch at {branch_va:#010x}: {patch_branch.op_str}")
        print(
            f"Stock target[{index}] PASS: VA={va:#010x} PA={pa:#010x} "
            f"file=+{file_off:#x} {raw.hex()} -> {patched.to_bytes(4, 'little').hex()}"
        )
    print("Source contract PASS: one page, five aligned u32 targets, required ON/OFF ordering")


def check_relocations(readelf: str, path: Path) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    found = sorted(kind for kind in BAD_RELOCS if kind in result.stdout)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocation gate PASS: {path.name} (no relocations)")


def check_empty_sections(readelf: str, elf: Path) -> None:
    result = subprocess.run([readelf, "-S", "--wide", str(elf)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    sections: dict[str, int] = {}
    for line in result.stdout.splitlines():
        match = re.match(
            r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+[0-9a-fA-F]+\s+"
            r"[0-9a-fA-F]+\s+([0-9a-fA-F]+)", line
        )
        if match:
            sections[match.group(1)] = int(match.group(2), 16)
    nonempty = {name: size for name, size in sections.items()
                if name in (".bss", ".data") and size}
    if nonempty:
        raise SystemExit(f"BSS/data gate: unexpected writable sections {nonempty}")
    print(f"BSS/data gate PASS: .bss={sections.get('.bss', 0)} .data={sections.get('.data', 0)}")


def stack_gate(obj: Path, objdump: str) -> None:
    su = obj.with_suffix(".su")
    frames = []
    method = ".su report"
    if su.is_file():
        for line in su.read_text().splitlines():
            parts = line.rsplit("\t", 2)
            if len(parts) != 3:
                continue
            try:
                size = int(parts[1])
            except ValueError:
                continue
            if parts[2] != "static":
                raise SystemExit(f"stack gate: dynamic frame {line}")
            frames.append((parts[0].rsplit(":", 1)[-1], size))
    else:
        result = subprocess.run(
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(obj)],
            capture_output=True, text=True,
        )
        if result.returncode:
            raise SystemExit(result.stderr or result.stdout)
        current = None
        saved = local = 0
        for line in result.stdout.splitlines():
            label = re.search(r"<([^>]+)>:", line)
            if label:
                if current is not None:
                    frames.append((current, saved + local))
                current = label.group(1)
                saved = local = 0
                continue
            if current is None:
                continue
            asm = line.split(":", 1)[-1].strip().lower()
            push = re.search(r"\bpush(?:\.w)?\s+\{([^}]+)\}", asm)
            if push:
                saved = 4 * len(push.group(1).split(","))
            sub = re.search(r"\bsub(?:\.w)?\s+sp,\s*(?:sp,\s*)?#?(0x[0-9a-f]+|[0-9]+)", asm)
            if sub:
                local += int(sub.group(1), 0)
        if current is not None:
            frames.append((current, saved + local))
        method = "objdump prologues"
    life = [size for name, size in frames if "wall_b1_spica_2048_fix_3e00_life" in name]
    if not life or not frames:
        raise SystemExit(f"stack gate: missing lifecycle frame in {frames}")
    largest = max(size for _, size in frames)
    if largest >= 1024:
        raise SystemExit(f"stack gate: frame {largest} B is >= 1024 B")
    print(f"Stack gate PASS via {method}: lifecycle={max(life)} B; maximum frame={largest} B")


def branch_gate(objdump: str, elf: Path, code_size: int) -> None:
    result = subprocess.run(
        [objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    branches = []
    names = {
        "b", "beq", "bne", "bhi", "bls", "bgt", "bge", "blt", "ble",
        "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "bal", "cbz", "cbnz", "bl", "blx",
    }
    for line in result.stdout.splitlines():
        match = re.match(r"\s*([0-9a-f]+):\s+([a-z][a-z0-9.]*)\s+(.*)$", line, re.I)
        if not match:
            continue
        mnemonic = match.group(2).lower().split(".", 1)[0]
        if mnemonic not in names:
            continue
        direct = re.match(r"(?:#)?(?:0x)?([0-9a-f]+)(?:\s|$)", match.group(3).strip(), re.I)
        if not direct:
            continue
        site = int(match.group(1), 16)
        target = int(direct.group(1), 16) & ~1
        branches.append((site, mnemonic, target))
    bad = [(site, name, target) for site, name, target in branches if target >= code_size]
    if bad:
        raise SystemExit(f"branch/call gate: out-of-bounds direct transfers: {bad}")
    print(f"Branch/call gate PASS: {len(branches)} direct transfers; out-of-bounds=0")


def header_gate(mod: Path, elf: Path, objdump: str) -> None:
    raw = mod.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header gate: short module")
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Spica 2048 3e00":
        raise SystemExit("SMOD header gate: magic/version/name mismatch")
    if flags != 0 or code_size != len(code) or code_size & 3 or bss != 0 or \
            on != off or not (on & 1) or (on & ~1) >= code_size or hooks != 0:
        raise SystemExit(
            f"SMOD header gate: flags/code/BSS/lifecycle/hooks mismatch: "
            f"flags={flags:#x} code={code_size} bss={bss} on={on:#x} off={off:#x} hooks={hooks}"
        )
    if struct.unpack_from("<I", raw, 0x34)[0] != 0:
        raise SystemExit("SMOD header gate: reserved f34 is not zero")
    fnv = 0x811C9DC5
    for byte in code:
        fnv = ((fnv ^ byte) * 0x01000193) & 0xFFFFFFFF
    if fnv != code_hash:
        raise SystemExit("SMOD header gate: code FNV-1a mismatch")
    branch_gate(objdump, elf, code_size)
    print(
        f"SMOD gate PASS: {len(raw)} B code={code_size} B bss/f34=0 "
        f"on=off={on:#010x} hooks={hooks} flags={flags:#x} relocations=0"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bionz", type=Path, default=DEFAULT_BIONZ)
    parser.add_argument("--zig", type=Path, default=DEFAULT_ZIG)
    parser.add_argument("--firmware", type=Path, default=DEFAULT_FIRMWARE)
    parser.add_argument("--readelf", default="llvm-readelf")
    parser.add_argument("--objdump", default="llvm-objdump")
    args = parser.parse_args()

    firmware = verify_firmware(args.firmware)
    source = HERE / "wall_b1_spica_2048_fix_3e00.c"
    verify_source_and_stock(source, firmware)
    zig = args.zig.expanduser()
    if not zig.is_file():
        raise SystemExit(f"Zig CLI not found: {zig}")
    linker = args.bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer = args.bionz / "tools/research/pack_mod_v2.py"
    if not linker.is_file() or not packer.is_file():
        raise SystemExit(f"missing SMOD linker or packer under {args.bionz}")

    readelf = executable(args.readelf)
    objdump = executable(args.objdump)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_spica_2048_fix_3e00_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    obj = OUT_DIR / "wall_b1_spica_2048_fix_3e00.o"
    elf = OUT_DIR / "wall_b1_spica_2048_fix_3e00.elf"
    zig_cmd = [str(zig), "cc", *CC_FLAGS]
    run(zig_cmd + ["-c", str(source), "-o", str(obj)], env=env)
    check_relocations(readelf, obj)
    run([str(zig), "ld.lld", "--build-id=none", "-T", str(linker),
         str(obj), "-o", str(elf)], env=env)
    check_relocations(readelf, elf)
    check_empty_sections(readelf, elf)
    stack_gate(obj, objdump)

    packed = run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Wall B1 Spica 2048 3e00",
        "--on", "wall_b1_spica_2048_fix_3e00_life", "--off", "wall_b1_spica_2048_fix_3e00_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    header_gate(OUT_MOD, elf, objdump)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    digest = hashlib.sha256(OUT_MOD.read_bytes()).hexdigest()
    print(f"Built {OUT_MOD} ({OUT_MOD.stat().st_size} B) sha256={digest}")
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    if packed.strip():
        print(f"Packer: {packed.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
