#!/usr/bin/env python3
"""Build and validate RouteFStage2B.mod as an SMOD v2 lifecycle module."""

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

HERE = pathlib.Path(__file__).resolve().parent
OUT_DIR = HERE / "build"
DEFAULT_PYTHON = HERE.parent / "open_gate_mod" / ".venv" / "bin" / "python"
DEFAULT_BIONZ = pathlib.Path("/home/brennan/bionz-x-research")
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38}
CC_FLAGS = [
    "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
    "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-fno-vectorize",
    "-fno-slp-vectorize", "-ffreestanding", "-fno-builtin", "-nostdlib",
    "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
    "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
]


def run(cmd, *, cwd=None, env=None):
    print("+", " ".join(str(part) for part in cmd))
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    return result.stdout


def check_elf(obj_path, elf_path, python):
    code = r"""
import sys
from elftools.elf.elffile import ELFFile
bad={2,21,22,24,25,26,27,38}
for path in sys.argv[1:]:
    with open(path, 'rb') as stream:
        elf=ELFFile(stream)
        violations=[rel['r_info_type'] for sec in elf.iter_sections()
                    if sec['sh_type']=='SHT_REL' for rel in sec.iter_relocations()
                    if rel['r_info_type'] in bad]
        nonempty=[(sec.name, sec['sh_size']) for sec in elf.iter_sections()
                  if sec.name in ('.bss','.data') and sec['sh_size']]
        if violations:
            raise SystemExit('%s: FORBIDDEN RELOCS %r' % (path, violations))
        if nonempty:
            raise SystemExit('%s: NONEMPTY .bss/.data %r' % (path, nonempty))
"""
    run([python, "-I", "-c", code, str(obj_path), str(elf_path)])
    print("  ELF checks: 0 forbidden relocations; .bss/.data absent or empty on .o and .elf")


def check_stack(obj_path):
    su_path = obj_path.with_suffix(".su")
    frames = []
    source = ".su"
    if su_path.is_file():
        for line in su_path.read_text().splitlines():
            fields = line.rsplit("\t", 2)
            if len(fields) != 3:
                continue
            try:
                size = int(fields[1])
            except ValueError:
                continue
            if fields[2] != "static":
                raise SystemExit(f"dynamic stack use is not allowed: {line}")
            frames.append((fields[0].rsplit(":", 1)[-1], size))
    else:
        objdump = shutil.which("llvm-objdump") or shutil.which("objdump")
        if not objdump:
            raise SystemExit("cannot verify stack: no .su file or objdump is available")
        result = subprocess.run(
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(obj_path)],
            capture_output=True, text=True,
        )
        if result.returncode:
            raise SystemExit("cannot disassemble object to verify stack usage")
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
            push = re.search(r"\bpush(?:\.w)?\s+\{([^}]+)\}", line)
            if push:
                saved = 4 * len(push.group(1).split(","))
            sub = re.search(
                r"\bsub(?:\.w)?\s+sp,\s*(?:sp,\s*)?#((?:0x)?[0-9a-fA-F]+|[0-9]+)",
                line,
            )
            if sub:
                local += int(sub.group(1), 0)
        if current is not None:
            frames.append((current, saved + local))
        source = "objdump prologues"
    life = [size for name, size in frames if "route_f_stage2b_life" in name]
    if not life:
        raise SystemExit(f"stack report lacks route_f_stage2b_life: {frames}")
    worst = max(size for _name, size in frames)
    if worst >= 1024:
        raise SystemExit(f"stack usage must be < 1024 bytes, got {worst}: {frames}")
    print(f"  Stack verified via {source}: largest frame = {worst} bytes (< 1024)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=os.environ.get(
        "ROUTE_F_STAGE2_PY", str(DEFAULT_PYTHON)),
        help="Python interpreter with ziglang and pyelftools")
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    parser.add_argument("--keep-intermediates", action="store_true",
                        help="keep the intermediate .o/.elf/.su files")
    args = parser.parse_args()

    python = os.path.abspath(args.python)
    bionz = args.bionz.resolve()
    linker_script = bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer = bionz / "tools/research/pack_mod_v2.py"
    for path in (linker_script, packer):
        if not path.is_file():
            raise SystemExit(f"missing SMOD v2 tool: {path}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / ".zig-cache"
    zig_env = os.environ.copy()
    zig_env["ZIG_GLOBAL_CACHE_DIR"] = str(cache_dir)
    cc = [python, "-m", "ziglang", "cc", *CC_FLAGS]
    obj = OUT_DIR / "route_f_stage2b.o"
    elf = OUT_DIR / "route_f_stage2b.elf"
    mod = OUT_DIR / "RouteFStage2B.mod"

    run(cc + ["-c", str(HERE / "route_f_stage2b.c"), "-o", str(obj)], env=zig_env)
    run([python, "-m", "ziglang", "ld.lld", "--build-id=none", "-T",
         str(linker_script), str(obj), "-o", str(elf)], env=zig_env)
    check_elf(obj, elf, python)
    check_stack(obj)

    packed = run([python, "-B", "-m", "tools.research.pack_mod_v2", "--elf", str(elf),
                  "--name", "Route F Stage 2B", "--on", "route_f_stage2b_life",
                  "--off", "route_f_stage2b_life", "--bss", "0", "--out", str(mod)],
                 cwd=bionz)
    metadata = json.loads(packed)
    print(json.dumps(metadata, indent=2))
    if metadata.get("hooks") != 0 or metadata.get("bss", 0) != 0:
        raise SystemExit(f"expected hooks=0 and bss=0, got {metadata}")
    header = struct.unpack_from("<III32sIIIIII", mod.read_bytes(), 0)
    if header[6] != 0 or header[9] != 0:
        raise SystemExit(f"expected packed BSS=0/hooks=0, got {header[6]}/{header[9]}")
    if header[3].split(b"\0", 1)[0] != b"Route F Stage 2B":
        raise SystemExit(f"wrong packed name: {header[3]!r}")
    if header[7] != header[8]:
        raise SystemExit("ON/OFF must share route_f_stage2b_life")

    digest = hashlib.sha256(mod.read_bytes()).hexdigest()
    print(f"\nBuilt {mod} ({mod.stat().st_size} bytes); hooks=0, bss=0; sha256={digest}")
    if not args.keep_intermediates:
        for path in (obj, elf, obj.with_suffix(".su")):
            path.unlink(missing_ok=True)
        shutil.rmtree(cache_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
