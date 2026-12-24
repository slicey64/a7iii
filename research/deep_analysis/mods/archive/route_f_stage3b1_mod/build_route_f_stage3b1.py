#!/usr/bin/env python3
"""Build RouteFStage3B1.mod and gate pinned images, relocations, and call-path stack.

Pipeline (binding): Claude does the thinking, Codex does the doing. Disassembly,
decompilation, helper C, builds, and hash pinning are Codex's work. Experiment
design, evidence judgement, and verification stay with Claude. The operator runs
the camera.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM
from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
DOCS = HERE.parent
OUT_DIR = HERE / "build"
DEFAULT_PYTHON = DOCS / "open_gate_mod" / ".venv" / "bin" / "python"
DEFAULT_BIONZ = pathlib.Path("/home/brennan/bionz-x-research")
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
DEFAULT_LIBMPR = pathlib.Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")
FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
LIB_SIZE = 12_516_292
LIB_SHA256 = "16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d"
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38}
CC_FLAGS = [
    "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
    "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-fno-vectorize",
    "-fno-slp-vectorize", "-ffreestanding", "-fno-builtin", "-nostdlib",
    "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
    "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
]
RODATA_VA = (
    0x63E34058, 0x63E340BC, 0x63E34120, 0x63E34184, 0x63E341E8, 0x63E3424C,
    0x63E389F0, 0x63E38A18, 0x63E38A40, 0x63E38A68, 0x63E38A90, 0x63E38AB8,
)
POINTERS = (
    (0x646A8650, 0x636B12E5), (0x646A865C, 0x636B17AD),
    (0x646A8680, 0x636B199D), (0x64717B58, 0x63D56F21),
)


def run(cmd: list[str], *, cwd: pathlib.Path | None = None,
        env: dict[str, str] | None = None) -> str:
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    return result.stdout


def digest(path: pathlib.Path) -> tuple[int, str]:
    raw = path.read_bytes()
    return len(raw), hashlib.sha256(raw).hexdigest()


def check_pin(path: pathlib.Path, size: int, sha: str) -> bytes:
    if not path.is_file():
        raise SystemExit(f"missing pinned input: {path}")
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if len(raw) != size or actual != sha:
        raise SystemExit(f"pinned input mismatch: {path} size={len(raw)} sha256={actual}")
    print(f"Pinned {path.name}: {len(raw)} B sha256={actual}")
    return raw


def check_preimages(firmware: bytes, libmpr: bytes) -> None:
    for va in RODATA_VA:
        off = va - FW_BASE
        got = struct.unpack_from("<I", firmware, off)[0]
        if got != 0x08700F00:
            raise SystemExit(f"rodata pre-image FAIL VA=0x{va:08x}: 0x{got:08x}")
    for va, stock in POINTERS:
        off = va - FW_BASE
        got = struct.unpack_from("<I", firmware, off)[0]
        if got != stock:
            raise SystemExit(f"pointer pre-image FAIL VA=0x{va:08x}: 0x{got:08x}")
    word = struct.unpack_from("<I", libmpr, 0x85D7D4)[0]
    next_word = struct.unpack_from("<I", libmpr, 0x85D7D8)[0]
    if word != 0x800B6370 or next_word != 0x6307F44F:
        raise SystemExit(
            f"libmpr pre-image FAIL +0x85d7d4=0x{word:08x} +0x85d7d8=0x{next_word:08x}"
        )
    print("Pre-images: rodata=12/12 stock; .data pointers=4/4 stock; libmpr +0x85d7d4=0x800b6370; +0x85d7d8=0x6307f44f")


def check_elf(obj_path: pathlib.Path, elf_path: pathlib.Path) -> None:
    for path in (obj_path, elf_path):
        with path.open("rb") as stream:
            elf = ELFFile(stream)
            violations = [
                rel["r_info_type"] for sec in elf.iter_sections()
                if sec["sh_type"] == "SHT_REL" for rel in sec.iter_relocations()
                if rel["r_info_type"] in BAD_RELOCS
            ]
            nonempty = [
                (sec.name, sec["sh_size"]) for sec in elf.iter_sections()
                if sec.name in (".bss", ".data") and sec["sh_size"]
            ]
            if violations:
                raise SystemExit(f"{path}: FORBIDDEN RELOCS {violations}")
            if nonempty:
                raise SystemExit(f"{path}: NONEMPTY .bss/.data {nonempty}")
    print("ELF checks: 0 forbidden relocations (types 2,21,22,24,25,26,27,38); .bss/.data empty on .o and .elf")


def read_stack_frames(obj_path: pathlib.Path, cache_dir: pathlib.Path) -> dict[str, int]:
    matches = list(cache_dir.glob(f"tmp/*{obj_path.stem}.su"))
    if not matches:
        raise SystemExit("stack gate: zig did not emit a .su report")
    path = max(matches, key=lambda p: p.stat().st_mtime_ns)
    frames: dict[str, int] = {}
    for line in path.read_text().splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) != 3:
            continue
        name = fields[0].rsplit(":", 1)[-1]
        try:
            size = int(fields[1])
        except ValueError:
            continue
        if fields[2] != "static":
            raise SystemExit(f"stack gate: dynamic frame forbidden: {line}")
        frames[name] = size
    if not frames:
        raise SystemExit("stack gate: empty .su report")
    return frames


def call_paths(elf_path: pathlib.Path, frames: dict[str, int]) -> list[tuple[list[str], int]]:
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        text_sec = elf.get_section_by_name(".text")
        symtab = elf.get_section_by_name(".symtab")
        if text_sec is None or symtab is None:
            raise SystemExit("stack gate: missing .text or .symtab")
        functions = []
        for sym in symtab.iter_symbols():
            if sym["st_info"]["type"] != "STT_FUNC" or not sym["st_size"]:
                continue
            addr = int(sym["st_value"]) & ~1
            size = int(sym["st_size"])
            functions.append((addr, addr + size, sym.name))
        functions.sort()
        by_addr = {start: name for start, _end, name in functions}
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        md.detail = True
        graph: dict[str, set[str]] = {name: set() for _a, _e, name in functions}
        text_addr = int(text_sec["sh_addr"])
        text = text_sec.data()
        for start, end, name in functions:
            off = start - text_addr
            if off < 0 or off + end - start > len(text):
                continue
            for insn in md.disasm(text[off:off + end - start], start):
                if insn.mnemonic not in ("bl", "blx") or not insn.operands:
                    continue
                op = insn.operands[0]
                if op.type != ARM_OP_IMM:
                    continue
                target = op.imm & ~1
                called = by_addr.get(target)
                if called and called in frames:
                    graph[name].add(called)

    root = "route_f_stage3b1_life"
    if root not in frames:
        raise SystemExit("stack gate: lifecycle entry is missing from .su")
    result: list[tuple[list[str], int]] = []

    def walk(node: str, path: list[str], total: int) -> None:
        children = sorted(graph.get(node, ()))
        children = [child for child in children if child not in path]
        if not children:
            result.append((path, total))
            return
        for child in children:
            walk(child, path + [child], total + frames[child])

    walk(root, [root], frames[root])
    return result


def stack_gate(obj_path: pathlib.Path, elf_path: pathlib.Path, cache_dir: pathlib.Path) -> None:
    objdump = shutil.which("llvm-objdump") or shutil.which("objdump")
    if not objdump:
        raise SystemExit("stack gate: llvm-objdump/objdump is required")
    output = run([objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(elf_path)])
    if "route_f_stage3b1_life" not in output:
        raise SystemExit("stack gate: objdump does not contain the lifecycle entry")
    frames = read_stack_frames(obj_path, cache_dir)
    paths = call_paths(elf_path, frames)
    if not paths:
        raise SystemExit("stack gate: no lifecycle call paths found")
    max_frame = max(frames.values())
    max_total = max(total for _path, total in paths)
    if max_frame >= 1024:
        raise SystemExit(f"stack gate: individual frame >= 1024 B ({max_frame})")
    too_large = [(path, total) for path, total in paths if total >= 4096]
    if too_large:
        raise SystemExit(f"stack gate: call path >= 4096 B: {too_large}")
    print(f"Objdump stack-frame gate: {len(paths)} named call paths; max frame={max_frame} B (<1024); max path={max_total} B (<4096)")
    for path, total in paths:
        print(f"  {total:4d} B  " + " -> ".join(path))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", type=pathlib.Path, default=DEFAULT_PYTHON)
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    parser.add_argument("--firmware", type=pathlib.Path, default=DEFAULT_FIRMWARE)
    parser.add_argument("--libmpr", type=pathlib.Path, default=DEFAULT_LIBMPR)
    parser.add_argument("--keep-intermediates", action="store_true")
    args = parser.parse_args()
    if pathlib.Path(sys.executable).resolve() != args.python.resolve():
        raise SystemExit(f"run this builder with the pinned interpreter: {args.python}")

    firmware = check_pin(args.firmware, FW_SIZE, FW_SHA256)
    libmpr = check_pin(args.libmpr, LIB_SIZE, LIB_SHA256)
    check_preimages(firmware, libmpr)
    linker_script = args.bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer_cwd = args.bionz
    packer_script = packer_cwd / "tools/research/pack_mod_v2.py"
    for path in (linker_script, packer_script):
        if not path.is_file():
            raise SystemExit(f"missing SMOD v2 build input: {path}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / ".zig-cache"
    zig_env = os.environ.copy()
    zig_env["ZIG_GLOBAL_CACHE_DIR"] = str(cache_dir)
    obj = OUT_DIR / "route_f_stage3b1.o"
    elf = OUT_DIR / "route_f_stage3b1.elf"
    mod = OUT_DIR / "RouteFStage3B1.mod"
    cc = [str(args.python), "-I", "-m", "ziglang", "cc", *CC_FLAGS]
    run(cc + ["-c", str(HERE / "route_f_stage3b1.c"), "-o", str(obj)], env=zig_env)
    run([str(args.python), "-I", "-m", "ziglang", "ld.lld", "--build-id=none",
         "-T", str(linker_script), str(obj), "-o", str(elf)], env=zig_env)
    check_elf(obj, elf)
    stack_gate(obj, elf, cache_dir)

    packed = run([str(args.python), "-B", "-m", "tools.research.pack_mod_v2", "--elf", str(elf),
                  "--name", "Route F Stage 3B-1", "--on", "route_f_stage3b1_life",
                  "--off", "route_f_stage3b1_life", "--bss", "0", "--out", str(mod)],
                 cwd=packer_cwd)
    metadata = json.loads(packed)
    raw = mod.read_bytes()
    header = struct.unpack_from("<III32sIIIIII", raw, 0)
    if header[6] != 0 or header[9] != 0 or header[7] != header[8]:
        raise SystemExit(f"SMOD header gate failed: bss={header[6]} hooks={header[9]} on/off={header[7:9]}")
    if header[3].split(b"\0", 1)[0] != b"Route F Stage 3B-1":
        raise SystemExit(f"SMOD name gate failed: {header[3]!r}")
    size, sha = digest(mod)
    print(f"Built {mod}: {size} B sha256={sha}; hooks=0; bss=0")
    if not args.keep_intermediates:
        for path in (obj, elf):
            path.unlink(missing_ok=True)
        shutil.rmtree(cache_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
