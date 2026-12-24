#!/usr/bin/env python3
"""Build and statically preflight the 28-target WallB1Shrink2048MinusH1.mod."""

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


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
OUT_DIR = HERE / "build"
OUT_MOD = OUT_DIR / "WallB1Shrink2048MinusH1.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1Shrink2048MinusH1.mod"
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
PAGE_PA = (0x03E08000, 0x0433A000, 0x03E05000, 0x03E4C000, 0x03E09000)
EXPECTED_TARGETS = [
    (0, 0xB3E, 2, 0x870, 0x800),
    (0, 0xB4E, 2, 0x870, 0x800),
    (1, 0x384, 2, 0x870, 0x800),
    (2, 0x2CC, 4, 0x21C, 0x200),
    (2, 0x2D4, 4, 0x21C, 0x200),
    (2, 0x6F4, 4, 0x21C, 0x200),
    (2, 0x6FC, 4, 0x21C, 0x200),
    (3, 0x180, 2, 0x870, 0x800),
    (3, 0x218, 2, 0x870, 0x800),
    (3, 0x228, 2, 0x21C, 0x200),
    (3, 0x2C0, 2, 0x21C, 0x200),
    (2, 0x154, 4, 0x1FE00, 0x1E000),
    (2, 0x1EC, 4, 0x1FE00, 0x1E000),
    (0, 0xC8C, 4, 0x10E00, 0x10000),
    (0, 0xC98, 4, 0x18E00, 0x18000),
    (0, 0xC9C, 4, 0x10E00, 0x10000),
    (4, 0x068, 4, 0x10E00, 0x10000),
    (4, 0x074, 4, 0x18E00, 0x18000),
    (4, 0x078, 4, 0x10E00, 0x10000),
    (4, 0x12C, 4, 0x870, 0x800),
    (4, 0xDF0, 4, 0x870, 0x800),
    (4, 0x134, 4, 0x21C, 0x200),
    (4, 0x13C, 4, 0x87, 0x80),
    (4, 0xDF8, 4, 0x21C, 0x200),
    (4, 0xE00, 4, 0x87, 0x80),
    (4, 0xE44, 4, 0x4380, 0x4000),
    (3, 0x2D0, 2, 0x4164, 0x3E00),
    (3, 0x368, 2, 0x4380, 0x4000),
]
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


def verify_firmware(path: Path) -> bytes:
    firmware = path.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    if len(firmware) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(
            f"firmware identity mismatch: bytes={len(firmware)} sha256={digest}"
        )
    print(f"Firmware identity PASS: {len(firmware)} B sha256={digest}")
    return firmware


def parse_targets(source: str) -> list[tuple[int, int, int, int, int]]:
    try:
        body = source.split("#define PATCH_TARGETS(X)", 1)[1].split(
            "#define TARGET_ROW", 1
        )[0]
    except IndexError as exc:
        raise SystemExit("source gate: missing PATCH_TARGETS definition") from exc
    targets = []
    for args in re.findall(r"\bX\(([^)]*)\)", body):
        fields = [part.strip() for part in args.split(",")]
        if len(fields) != 5:
            raise SystemExit(f"source gate: malformed target row {args!r}")
        try:
            targets.append(tuple(int(field, 0) for field in fields))
        except ValueError as exc:
            raise SystemExit(f"source gate: malformed target value {args!r}") from exc
    return targets


def verify_source_and_stock(source_path: Path, firmware: bytes) -> None:
    source = source_path.read_text(encoding="utf-8")
    targets = parse_targets(source)
    if targets != EXPECTED_TARGETS:
        raise SystemExit(f"source gate: target list mismatch: {targets!r}")
    for forbidden in ("0x64696300", "0x64696400"):
        if forbidden in source.lower():
            raise SystemExit(f"source gate: unverified template/hook address {forbidden}")
    if '"/dev/mem"' not in source or "/tmp_bt/wall_b1_shrink2048_minus_h1.log" not in source:
        raise SystemExit("source gate: expected /dev/mem and fixed log path")
    if "apl_templates=patched targets=28" not in source:
        raise SystemExit("source gate: expected 28-target APL template log marker")
    if "#define PAGE_COUNT 5u" not in source or \
            "map_page(fd, PAGE_PA[i])" not in source or \
            "0x0433a000u" not in source or "0x03e09000u" not in source:
        raise SystemExit("source gate: must map five exact pages including YC .bss and ID 0x13 row")

    for index, (page, offset, width, stock, patched) in enumerate(targets):
        pa = PAGE_PA[page] + offset
        va = pa + PHYS_DELTA
        file_offset = va - FW_BASE
        raw_stock = stock.to_bytes(width, "little")
        if page != 1 and firmware[file_offset:file_offset + width] != raw_stock:
            actual = firmware[file_offset:file_offset + width].hex()
            raise SystemExit(
                f"firmware stock-byte mismatch at {va:#010x}: {actual} != "
                f"{raw_stock.hex()}"
            )
        if width not in (2, 4) or offset + width > 0x1000 or offset % width:
            raise SystemExit(f"target[{index}] is not an aligned in-page {width}-byte word")
        persistence = "runtime .bss" if page == 1 else f"file=+{file_offset:#x}"
        print(
            f"Stock target[{index}] PASS: VA={va:#010x} PA={pa:#010x} "
            f"{persistence} {stock:#x}->{patched:#x} ({width} B)"
        )
    print("Source contract PASS: exactly 28 targets (27 .rodata + 1 .bss); H1 omitted; no hooks/scratch")


def check_relocations(readelf: str, path: Path) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)],
                            capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    found = sorted(kind for kind in BAD_RELOCS if kind in result.stdout)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocation gate PASS: {path.name}")


def check_empty_sections(readelf: str, elf: Path) -> None:
    result = subprocess.run([readelf, "-S", "--wide", str(elf)],
                            capture_output=True, text=True)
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
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi",
             "--no-show-raw-insn", str(obj)],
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
            sub = re.search(
                r"\bsub(?:\.w)?\s+sp,\s*(?:sp,\s*)?#?(0x[0-9a-f]+|[0-9]+)", asm
            )
            if sub:
                local += int(sub.group(1), 0)
        if current is not None:
            frames.append((current, saved + local))
        method = "objdump prologues"
    life = [size for name, size in frames if "wall_b1_shrink2048_minus_h1_life" in name]
    if not life or not frames or max(life) == 0:
        raise SystemExit(f"stack gate: missing lifecycle frame in {frames}")
    largest = max(size for _, size in frames)
    if largest >= 1024:
        raise SystemExit(f"stack gate: frame {largest} B is >= 1024 B")
    print(
        f"Stack gate PASS via {method}: lifecycle={max(life)} B; "
        f"maximum frame={largest} B"
    )


def branch_gate(objdump: str, elf: Path, code_size: int) -> None:
    result = subprocess.run(
        [objdump, "-d", "--triple=thumbv7-linux-gnueabi", "--no-show-raw-insn", str(elf)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    branches = []
    branch_names = {
        "b", "beq", "bne", "bhi", "bls", "bgt", "bge", "blt", "ble",
        "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "bal", "cbz", "cbnz",
        "bl", "blx",
    }
    for line in result.stdout.splitlines():
        match = re.match(r"\s*([0-9a-f]+):\s+([a-z][a-z0-9.]*)\s+(.*)$", line, re.I)
        if not match:
            continue
        mnemonic = match.group(2).lower().split(".", 1)[0]
        if mnemonic not in branch_names:
            continue
        operand = match.group(3).strip()
        direct = re.match(r"(?:#)?(?:0x)?([0-9a-f]+)(?:\s|$)", operand, re.I)
        if not direct:
            continue  # register-indirect branch has no statically encoded target
        site = int(match.group(1), 16)
        target = int(direct.group(1), 16) & ~1
        branches.append((site, mnemonic, target))
    bad = [(site, name, target) for site, name, target in branches
           if target >= code_size]
    if bad:
        raise SystemExit(f"branch gate: out-of-bounds direct branch/call targets: {bad}")
    calls = [(site, target) for site, name, target in branches if name in ("bl", "blx")]
    bad_calls = [(site, target) for site, target in calls if target >= code_size]
    if bad_calls:
        raise SystemExit(f"call gate: out-of-bounds direct calls: {bad_calls}")
    print(f"Branch/call gate PASS: {len(branches)} direct transfers; out-of-bounds=0")


def header_gate(mod: Path, elf: Path, objdump: str) -> None:
    raw = mod.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header gate: short module")
    magic, version, flags, name, code_size, code_hash, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw, 0)
    code = raw[68:]
    if magic != 0x444F4D53 or version != 2 or \
            name.split(b"\0", 1)[0] != b"Wall B1 Shrink 2048 Minus H1":
        raise SystemExit("SMOD header gate: magic/version/name mismatch")
    if code_size != len(code) or code_size & 3 or bss != 0 or \
            on != off or not (on & 1) or (on & ~1) >= code_size or hooks != 0:
        raise SystemExit(
            f"SMOD header gate: code/BSS/lifecycle/hooks mismatch: "
            f"code={code_size} bss={bss} on={on:#x} off={off:#x} hooks={hooks}"
        )
    if struct.unpack_from("<I", raw, 0x34)[0] != 0:
        raise SystemExit("SMOD header gate: f34 is not zero")
    fnv = 0x811C9DC5
    for byte in code:
        fnv = ((fnv ^ byte) * 0x01000193) & 0xFFFFFFFF
    if fnv != code_hash:
        raise SystemExit("SMOD header gate: code FNV-1a mismatch")
    branch_gate(objdump, elf, code_size)
    print(
        f"SMOD gate PASS: code={code_size} B bss/f34=0 on=off={on:#010x} "
        f"hooks={hooks} flags={flags:#x}"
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
    source = HERE / "wall_b1_shrink2048_minus_h1.c"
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
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_shrink2048_minus_h1_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    obj = OUT_DIR / "wall_b1_shrink2048_minus_h1.o"
    elf = OUT_DIR / "wall_b1_shrink2048_minus_h1.elf"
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
        "--elf", str(elf), "--name", "Wall B1 Shrink 2048 Minus H1",
        "--on", "wall_b1_shrink2048_minus_h1_life", "--off", "wall_b1_shrink2048_minus_h1_life",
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
