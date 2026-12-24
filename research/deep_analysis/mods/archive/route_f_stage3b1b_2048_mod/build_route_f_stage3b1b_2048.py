#!/usr/bin/env python3
"""Build RouteFStage3B1b2048.mod with pinned image, ELF, stack, and RTOS gates."""

from __future__ import annotations

import argparse
import hashlib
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
WORKSPACE_MOD = DOCS / "RouteFStage3B1b2048.mod"
DEFAULT_PYTHON = DOCS / "open_gate_mod" / ".venv" / "bin" / "python"
DEFAULT_BIONZ = pathlib.Path("/home/brennan/bionz-x-research")
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)
DEFAULT_BUNDLE = pathlib.Path(
    "/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main"
)
FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
POINTER_VA = 0x64717B58
POINTER_PA = 0x04717B58
POINTER_STOCK = 0x63D56F21
POINTER_TARGET = 0x64695F01
TRAMP_VA = 0x64695F00
TRAMP_ACTIVE = 0xAC
TAIL_TARGET = 0x63D56F21
REWRITE_STOCK = 0x08700F00
REWRITE_TARGET = 0x08000F00
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38}
PRIOR_MODS = {
    "Step3ADump.mod": (7_140, "0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf"),
    "RouteFStage3B0.mod": (14_180, "748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494"),
    "RouteFStage3B1.mod": (14_112, "8eb5e85191fef5592430046fda2c6900f36756e117f64167aaf0af34f0e4f4c2"),
}
SOURCE_FORBIDDEN = (
    "0x03e34058", "0x03e389f0", "0x03de8ed8", "0x046a8650",
    "0x04717b64", "0x04717984", "0x0085d7d4", "0x0094d584",
    "0x09000d80", "0x08700d80", "libmpr",
)
CC_FLAGS = [
    "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
    "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-fno-vectorize",
    "-fno-slp-vectorize", "-ffreestanding", "-fno-builtin", "-nostdlib",
    "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
    "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
]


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


def check_firmware(path: pathlib.Path) -> bytes:
    if not path.is_file():
        raise SystemExit(f"missing pinned input: {path}")
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if len(raw) != FW_SIZE or actual != FW_SHA256:
        raise SystemExit(f"pinned input mismatch: {path} size={len(raw)} sha256={actual}")
    print(f"Pinned {path.name}: {len(raw)} B sha256={actual}")
    off = POINTER_VA - FW_BASE
    value = struct.unpack_from("<I", raw, off)[0]
    if value != POINTER_STOCK:
        raise SystemExit(f"pointer pre-image FAIL VA=0x{POINTER_VA:08x} PA=0x{POINTER_PA:08x}: 0x{value:08x}")
    print(f"Pre-image PASS: VA=0x{POINTER_VA:08x} PA=0x{POINTER_PA:08x} file_offset=0x{off:x} stock=0x{value:08x}")
    return raw


def check_prior_mods(bundle: pathlib.Path) -> None:
    component_dir = bundle / "components"
    for name, (expected_size, expected_sha) in PRIOR_MODS.items():
        path = component_dir / name
        if not path.is_file():
            raise SystemExit(f"missing prior staged module: {path}")
        size, sha = digest(path)
        if size != expected_size or sha != expected_sha:
            raise SystemExit(f"prior staged module changed: {name} size={size} sha256={sha}")
        print(f"Prior staged module unchanged: {name} {size} B sha256={sha}")


def check_source_gate(path: pathlib.Path) -> None:
    source = path.read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.S)
    found = [item for item in SOURCE_FORBIDDEN if item.lower() in code.lower()]
    if found:
        raise SystemExit(f"source gate: forbidden non-comment tokens: {found}")
    required = (
        'static const char name[] = "route_f_stage3b1b_2048.log";',
        'static const char fallback[] = "/tmp_bt/mods/route_f_stage3b1b_2048.log";',
        '"rfs3b1b_rewrite=matched observed=0x"',
        '"rfs3b1b_rewrite=skipped observed=0x"',
        "read_word(fd, CCH6_PA + 0x50u, &observed)",
    )
    if any(fragment not in source for fragment in required):
        raise SystemExit("source gate: unique log or match/no-match observed-value telemetry missing")
    print("Source gate: 0 forbidden targets or libmpr references in non-comment code")


def parse_tramp(source_path: pathlib.Path) -> tuple[int, ...]:
    source = source_path.read_text(encoding="utf-8")
    match = re.search(
        r"static const u32 STAGE3B1B_TRAMP\[64\]\s*=\s*\{(.*?)\n\};",
        source, re.S,
    )
    if not match:
        raise SystemExit("Capstone RTOS blob gate: missing STAGE3B1B_TRAMP source image")
    tokens = re.finditer(r"0x([0-9a-fA-F]+)u|(?<![\w])0(?![\w])", match.group(1))
    words = tuple(int(token.group(1), 16) if token.group(1) else 0 for token in tokens)
    if len(words) != 64:
        raise SystemExit(f"Capstone RTOS blob gate: expected 64 words, got {len(words)}")
    return words


def capstone_rtos_gate(source_path: pathlib.Path) -> None:
    words = parse_tramp(source_path)
    blob = struct.pack("<64I", *words)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    instructions = list(md.disasm(blob[:TRAMP_ACTIVE], TRAMP_VA))
    if not instructions or instructions[-1].address + instructions[-1].size != TRAMP_VA + TRAMP_ACTIVE:
        raise SystemExit("Capstone RTOS blob gate: incomplete instruction decode")
    fp = [i for i in instructions if i.mnemonic.lower().startswith(("v", "f"))]
    if fp:
        raise SystemExit(f"Capstone RTOS blob gate: FP/SIMD instructions found: {fp}")

    expected_prefix = (
        ("push.w", "{r0, r1, r2, r3, r4, ip, lr}"),
        ("mrs", "r3, apsr"),
        ("push", "{r3}"),
    )
    actual_prefix = tuple((i.mnemonic, i.op_str) for i in instructions[:3])
    if actual_prefix != expected_prefix:
        raise SystemExit(f"Capstone RTOS blob gate: save prefix mismatch: {actual_prefix}")
    stack_ops = [(i.mnemonic, i.op_str) for i in instructions if i.mnemonic.lower().startswith(("push", "pop"))]
    expected_stack = [
        ("push.w", "{r0, r1, r2, r3, r4, ip, lr}"),
        ("push", "{r3}"),
        ("pop", "{r3}"),
        ("pop.w", "{r0, r1, r2, r3, r4, ip, lr}"),
    ]
    if stack_ops != expected_stack:
        raise SystemExit(f"Capstone RTOS blob gate: stack operations mismatch: {stack_ops}")
    stack_bytes = (7 + 1) * 4
    if stack_bytes != 32:
        raise SystemExit(f"Capstone RTOS blob gate: expected 32 B stack, got {stack_bytes}")
    tail = instructions[-1]
    if tail.address != TRAMP_VA + 0xA8 or tail.mnemonic != "ldr.w" or tail.op_str != "pc, [pc, #0]":
        raise SystemExit(f"Capstone RTOS blob gate: tail branch load mismatch: {tail.mnemonic} {tail.op_str}")
    tail_target = struct.unpack_from("<I", blob, 0xAC)[0]
    if tail_target != TAIL_TARGET:
        raise SystemExit(f"Capstone RTOS blob gate: tail target 0x{tail_target:08x}")
    if words[45] != REWRITE_STOCK or words[46] != REWRITE_STOCK or words[47] != REWRITE_TARGET:
        raise SystemExit("Capstone RTOS blob gate: 3840x2160 -> 3840x2048 constants mismatch")
    if words[44] != 0x64696000 or words[48] != 0x1337D001:
        raise SystemExit("Capstone RTOS blob gate: scratch pointer or sentinel mismatch")
    by_address = {item.address: item for item in instructions}
    observed_load = by_address.get(TRAMP_VA + 0x7C)
    observed_store = by_address.get(TRAMP_VA + 0x7E)
    stock_compare = by_address.get(TRAMP_VA + 0x82)
    match_branch = by_address.get(TRAMP_VA + 0x84)
    skip_branch = by_address.get(TRAMP_VA + 0x86)
    if not (observed_load and observed_load.mnemonic == "ldr" and
            observed_load.op_str == "r2, [r3, #0x10]" and
            observed_store and observed_store.mnemonic == "str" and
            observed_store.op_str == "r2, [r4, #0x50]" and
            stock_compare and stock_compare.mnemonic == "cmp" and
            stock_compare.op_str == "r2, r0" and
            match_branch and match_branch.mnemonic == "beq" and
            match_branch.operands[-1].imm == TRAMP_VA + 0x8A and
            skip_branch and skip_branch.mnemonic == "bne" and
            skip_branch.operands[-1].imm == TRAMP_VA + 0x9E and
            observed_load.address < observed_store.address < stock_compare.address <
            match_branch.address < skip_branch.address):
        raise SystemExit(
            "Capstone RTOS telemetry gate: observed pre-value must be stored "
            "before match and no-match branches"
        )
    if REWRITE_TARGET != 0x08000F00 or REWRITE_STOCK != 0x08700F00:
        raise SystemExit("Capstone RTOS blob gate: 2048 target / stock constants mismatch")
    print(
        "Capstone RTOS blob gate: 0 FP/SIMD instructions; stack=32 B "
        "(push {r0..r4, ip, lr} + push {r3}); tail=0x63d56f21; "
        "observed pre-value stored before match; rewrite=0x08700f00->0x08000f00"
    )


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

    root = "route_f_stage3b1b_life"
    if root not in frames:
        raise SystemExit("stack gate: lifecycle entry is missing from .su")
    result: list[tuple[list[str], int]] = []

    def walk(node: str, path: list[str], total: int) -> None:
        children = [child for child in sorted(graph.get(node, ())) if child not in path]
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
    if "route_f_stage3b1b_life" not in output:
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
    print(f"Objdump C call-path stack gate: {len(paths)} named paths; max frame={max_frame} B (<1024); max path={max_total} B (<4096)")
    for path, total in paths:
        print(f"  {total:4d} B  " + " -> ".join(path))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", type=pathlib.Path, default=DEFAULT_PYTHON)
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    parser.add_argument("--firmware", type=pathlib.Path, default=DEFAULT_FIRMWARE)
    parser.add_argument("--bundle", type=pathlib.Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--keep-intermediates", action="store_true")
    args = parser.parse_args()
    if pathlib.Path(sys.executable).resolve() != args.python.resolve():
        raise SystemExit(f"run this builder with the pinned interpreter: {args.python}")

    check_firmware(args.firmware)
    check_prior_mods(args.bundle)
    source_path = HERE / "route_f_stage3b1b_2048.c"
    check_source_gate(source_path)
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
    obj = OUT_DIR / "route_f_stage3b1b_2048.o"
    elf = OUT_DIR / "route_f_stage3b1b_2048.elf"
    mod = OUT_DIR / "RouteFStage3B1b2048.mod"
    cc = [str(args.python), "-I", "-m", "ziglang", "cc", *CC_FLAGS]
    run(cc + ["-c", str(source_path), "-o", str(obj)], env=zig_env)
    run([str(args.python), "-I", "-m", "ziglang", "ld.lld", "--build-id=none",
         "-T", str(linker_script), str(obj), "-o", str(elf)], env=zig_env)
    check_elf(obj, elf)
    stack_gate(obj, elf, cache_dir)
    capstone_rtos_gate(source_path)

    packed = run([str(args.python), "-B", "-m", "tools.research.pack_mod_v2", "--elf", str(elf),
                  "--name", "Route F Stage 3B-1b 2048", "--on", "route_f_stage3b1b_life",
                  "--off", "route_f_stage3b1b_life", "--bss", "0", "--out", str(mod)],
                 cwd=packer_cwd)
    metadata = packed.strip()
    raw = mod.read_bytes()
    header = struct.unpack_from("<III32sIIIIII", raw, 0)
    if header[6] != 0 or header[9] != 0 or header[7] != header[8]:
        raise SystemExit(f"SMOD header gate failed: bss={header[6]} hooks={header[9]} on/off={header[7:9]}")
    if header[3].split(b"\0", 1)[0] != b"Route F Stage 3B-1b 2048":
        raise SystemExit(f"SMOD name gate failed: {header[3]!r}")
    size, sha = digest(mod)
    shutil.copy2(mod, WORKSPACE_MOD)
    print(f"SMOD header gate: name=Route F Stage 3B-1b 2048; hooks=0; bss=0; on=off={header[7]}")
    print(f"Built {mod}: {size} B sha256={sha}")
    print(f"Copied standalone module to {WORKSPACE_MOD}")
    if metadata:
        print(f"Packer metadata: {metadata}")
    if not args.keep_intermediates:
        for path in (obj, elf):
            path.unlink(missing_ok=True)
        shutil.rmtree(cache_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
