#!/usr/bin/env python3
"""Build LibmprTrace.mod as a freestanding SMOD v2 toggle module."""
import argparse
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

# Match both "sub sp, #imm" and "sub.w sp, sp, #imm" in Thumb disassembly.
STACK_SUB_RE = re.compile(
    r"\bsub(?:\.w)?\s+sp,\s*(?:sp,\s*)?#((?:0x)?[0-9a-fA-F]+|[0-9]+)"
)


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
    run([python, "-I", "-c", code, str(obj_path), str(elf_path)])
    print("  Relocations OK: no forbidden object relocations")
    print("  Sections OK: ELF .bss/.data are empty or absent")


def stack_usage(obj_path):
    su_path = obj_path.with_suffix(".su")
    frames = {}
    if su_path.is_file():
        for line in su_path.read_text().splitlines():
            fields = line.rsplit("\t", 2)
            if len(fields) != 3:
                continue
            try:
                size = int(fields[1])
            except ValueError:
                continue
            function = fields[0]
            frames[function] = max(frames.get(function, 0), size)
    else:
        objdump = shutil.which("llvm-objdump")
        if not objdump:
            raise SystemExit("cannot check stack: no .su file or llvm-objdump")
        disassembly = subprocess.run(
            [objdump, "-d", "--triple=thumbv7-linux-gnueabi", str(obj_path)],
            capture_output=True, text=True, check=True,
        ).stdout
        current = None
        saved = 0
        for line in disassembly.splitlines():
            match = re.search(r"<([^>]+)>:", line)
            if match:
                current = match.group(1)
                saved = 0
            if current is None:
                continue
            push = re.search(r"\bpush(?:\.w)?\s+\{([^}]+)\}", line)
            if push:
                saved = 4 * len(push.group(1).split(","))
            sub = STACK_SUB_RE.search(line)
            if sub:
                raw = sub.group(1)
                local = int(raw, 16) if raw.lower().startswith("0x") else int(raw, 10)
                frames[current] = max(frames.get(current, 0), saved + local)
                current = None

    life = next((size for name, size in frames.items() if "libmpr_trace_life" in name), None)
    dispatch = next((size for name, size in frames.items()
                     if "trace_dispatch" in name and "trace_dispatch_address" not in name), None)
    address_helper = next((size for name, size in frames.items()
                           if "trace_dispatch_address" in name), 0)
    if life is None or dispatch is None:
        raise SystemExit(f"stack report missing lifecycle/dispatch frames: {frames}")

    # Other helpers are forced inline. The address helper is the one small
    # out-of-line frame needed for a Thumb-range-safe function pointer.
    extras = {name: size for name, size in frames.items()
              if "libmpr_trace_life" not in name and "trace_dispatch" not in name}
    if extras:
        raise SystemExit(f"unexpected out-of-line helper frames: {extras}")
    print(f"  Stack frame: libmpr_trace_life = {life} bytes (must be < 1024)")
    if address_helper:
        print(f"  Stack frame: trace_dispatch_address = {address_helper} bytes")
    print(f"  Stack frame: trace_dispatch = {dispatch} bytes (must be <= 256)")
    if life + address_helper >= 1024:
        raise SystemExit(
            f"lifecycle plus trace_dispatch_address stack is not under 1 KiB: "
            f"{life + address_helper} bytes"
        )
    if dispatch > 256:
        raise SystemExit(f"runtime trace_dispatch stack frame exceeds 256 bytes: {dispatch}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=os.environ.get(
        "LIBMPTRACE_PY", str(DEFAULT_PYTHON if DEFAULT_PYTHON.exists() else sys.executable)),
        help="Python with ziglang, pyelftools, and unicorn installed")
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    args = parser.parse_args()

    python = os.path.abspath(args.python)
    bionz = args.bionz.resolve()
    linker_script = bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer = bionz / "tools/research/pack_mod_v2.py"
    for path in (linker_script, packer):
        if not path.is_file():
            raise SystemExit(f"missing SMOD v2 tool: {path}")
    if not (HERE / "libmpr_trace.c").is_file():
        raise SystemExit("missing libmpr_trace.c")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / ".zig-cache"
    zig_env = os.environ.copy()
    zig_env["ZIG_GLOBAL_CACHE_DIR"] = str(cache_dir)
    cc = [python, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi",
          "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16",
          "-Os", "-fno-vectorize", "-fno-slp-vectorize",
          "-ffreestanding", "-fno-builtin", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
          "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
          f"-I{HERE}"]
    obj = OUT_DIR / "libmpr_trace.o"
    elf = OUT_DIR / "libmpr_trace.elf"
    mod = OUT_DIR / "LibmprTrace.mod"

    run(cc + ["-c", str(HERE / "libmpr_trace.c"), "-o", str(obj)], env=zig_env)
    run([python, "-m", "ziglang", "ld.lld", "--build-id=none", "-T",
         str(linker_script), str(obj), "-o", str(elf)], env=zig_env)
    check_elf(obj, elf, python)
    stack_usage(obj)

    packed = run([python, "-B", "-m", "tools.research.pack_mod_v2", "--elf", str(elf),
                  "--name", "Libmpr Trace", "--on", "libmpr_trace_life",
                  "--off", "libmpr_trace_life", "--bss", "0", "--out", str(mod)],
                 cwd=bionz)
    metadata = json.loads(packed)
    print(json.dumps(metadata, indent=2))
    if metadata.get("hooks") != 0:
        raise SystemExit(f"expected hooks == 0, got {metadata.get('hooks')}")
    header = struct.unpack_from("<III32sIIIIII", mod.read_bytes(), 0)
    if header[6] != 0 or header[9] != 0:
        raise SystemExit(f"expected packed BSS=0/hooks=0, got {header[6]}/{header[9]}")
    shutil.rmtree(cache_dir, ignore_errors=True)
    print(f"\nBuilt {mod} ({mod.stat().st_size} B)")


if __name__ == "__main__":
    main()
