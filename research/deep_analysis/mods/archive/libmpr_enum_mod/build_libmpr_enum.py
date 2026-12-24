#!/usr/bin/env python3
"""Build and pack LibmprEnum.mod (SMOD v2, 0 hooks, 0 forbidden relocs)."""
import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT_DIR = HERE / "build"
DEFAULT_BIONZ = pathlib.Path(os.path.expanduser("~/bionz-x-research"))
BAD_RELOCS = {2, 24, 25, 26, 27, 21, 22, 38}


def run(cmd, cwd=None, env=None):
    print("+", " ".join(str(c) for c in cmd))
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    return result.stdout


def check_elf(obj_path, elf_path, py):
    code = r"""
import sys
from elftools.elf.elffile import ELFFile
bad={2,24,25,26,27,21,22,38}
with open(sys.argv[1], 'rb') as stream:
    obj=ELFFile(stream)
    violations=[rel['r_info_type'] for sec in obj.iter_sections()
                if sec['sh_type']=='SHT_REL' for rel in sec.iter_relocations()
                if rel['r_info_type'] in bad]
    if violations:
        raise SystemExit('FORBIDDEN RELOCS %r' % violations)
with open(sys.argv[2], 'rb') as stream:
    elf=ELFFile(stream)
    nonempty=[(sec.name, sec['sh_size']) for sec in elf.iter_sections()
              if sec.name in ('.bss', '.data') and sec['sh_size']]
    if nonempty:
        raise SystemExit('NONEMPTY .bss/.data %r' % (nonempty,))
"""
    run([py, "-I", "-c", code, str(obj_path), str(elf_path)])
    print(f"  Relocations OK: {obj_path.name} has 0 forbidden relocations")
    print(f"  Sections OK: {elf_path.name} has empty or absent .bss/.data")


def stack_usage(obj_path):
    su = obj_path.with_suffix(".su")
    rows = []
    if su.exists():
        for line in su.read_text().splitlines():
            fields = line.rsplit("\t", 2)
            if len(fields) == 3:
                try:
                    rows.append((int(fields[1]), fields[0], fields[2]))
                except ValueError:
                    pass
    if not rows:
        objdump = shutil.which("llvm-objdump")
        if not objdump:
            print("  Stack usage: no .su output and llvm-objdump is unavailable")
            return None
        result = subprocess.run(
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(obj_path)],
            capture_output=True, text=True, check=True)
        in_entry = False
        saved = 0
        local = 0
        for line in result.stdout.splitlines():
            if "<libmpr_enum_life>:" in line:
                in_entry = True
                continue
            if in_entry and re.search(r"\bpush(?:\.w)?\s+\{([^}]+)\}", line):
                match = re.search(r"\bpush(?:\.w)?\s+\{([^}]+)\}", line)
                saved = 4 * len(match.group(1).split(","))
            if in_entry:
                match = re.search(r"\bsub(?:\.w)?\s+sp,\s*sp,\s*#(0x[0-9a-fA-F]+|[0-9]+)", line)
                if match:
                    local = int(match.group(1), 0)
                    break
        if not local:
            print("  Stack usage: could not find fixed entry prologue in object disassembly")
            return None
        peak = saved + local
        print(f"  Stack frame: libmpr_enum_life: {peak} bytes "
              f"({local} local + {saved} saved registers, object prologue)")
        return peak
    rows.sort(reverse=True)
    for size, function, kind in rows:
        print(f"  Stack frame: {function}: {size} bytes ({kind})")
    return rows[0][0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=os.environ.get("LIBMPRENUM_PY", sys.executable),
                        help="interpreter with ziglang and pyelftools")
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    args = parser.parse_args()

    py = os.path.abspath(args.python)
    bionz = args.bionz.resolve()
    mod_ld = bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer = bionz / "tools/research/pack_mod_v2.py"
    for path in (mod_ld, packer):
        if not path.is_file():
            raise SystemExit(f"missing toolchain file: {path} (pass --bionz)")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / ".zig-cache"
    zig_env = os.environ.copy()
    zig_env["ZIG_GLOBAL_CACHE_DIR"] = str(cache_dir)
    cc = [py, "-m", "ziglang", "cc",
          "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding",
          "-fno-builtin", "-nostdlib", "-fno-stack-protector", "-fomit-frame-pointer",
          "-fstack-usage", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
          f"-I{HERE}"]
    obj = OUT_DIR / "libmpr_enum.o"
    elf = OUT_DIR / "libmpr_enum.elf"
    mod = OUT_DIR / "LibmprEnum.mod"

    run(cc + ["-c", str(HERE / "libmpr_enum.c"), "-o", str(obj)], env=zig_env)
    run([py, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", str(mod_ld),
         str(obj), "-o", str(elf)], env=zig_env)
    check_elf(obj, elf, py)
    max_frame = stack_usage(obj)
    if max_frame is not None and max_frame >= 1024:
        raise SystemExit(f"stack frame is not under 1 KiB: {max_frame} bytes")

    output = run([py, "-m", "tools.research.pack_mod_v2", "--elf", str(elf),
                  "--name", "Libmpr Enum", "--on", "libmpr_enum_life",
                  "--off", "libmpr_enum_life", "--bss", "0", "--out", str(mod)],
                 cwd=bionz)
    metadata = json.loads(output)
    print(json.dumps(metadata, indent=2))
    if metadata.get("hooks") != 0:
        raise SystemExit(f"expected hooks == 0, got {metadata}")
    if metadata.get("bss", 0) != 0:
        raise SystemExit(f"expected bss == 0, got {metadata}")
    shutil.rmtree(cache_dir, ignore_errors=True)
    print(f"\nBuilt {mod} ({mod.stat().st_size} B)")
    print("Pack metadata confirms 0 hooks; the object check confirms 0 forbidden relocations.")


if __name__ == "__main__":
    main()
