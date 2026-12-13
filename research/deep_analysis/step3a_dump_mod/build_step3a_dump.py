#!/usr/bin/env python3
"""Build and check the read-only Step3ADump SMOD v2 module."""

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
DEFAULT_BIONZ = pathlib.Path("/home/brennan/bionz-x-research")
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38}


def run(cmd, *, cwd=None, env=None):
    print("+", " ".join(str(part) for part in cmd))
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
bad = {2, 21, 22, 24, 25, 26, 27, 38}
with open(sys.argv[1], 'rb') as stream:
    obj = ELFFile(stream)
    violations = [rel['r_info_type'] for sec in obj.iter_sections()
                  if sec['sh_type'] == 'SHT_REL' for rel in sec.iter_relocations()
                  if rel['r_info_type'] in bad]
    if violations:
        raise SystemExit('FORBIDDEN RELOCS %r' % violations)
with open(sys.argv[2], 'rb') as stream:
    elf = ELFFile(stream)
    nonempty = [(sec.name, sec['sh_size']) for sec in elf.iter_sections()
                if sec.name in ('.bss', '.data') and sec['sh_size']]
    if nonempty:
        raise SystemExit('NONEMPTY .bss/.data %r' % (nonempty,))
"""
    run([py, "-I", "-c", code, str(obj_path), str(elf_path)])
    print("  ELF checks: 0 forbidden relocations; .bss/.data absent or empty")


def read_su(su_path):
    frames = {}
    for line in su_path.read_text().splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) != 3:
            continue
        try:
            size = int(fields[1])
        except ValueError:
            continue
        function = fields[0].rsplit(":", 1)[-1]
        if fields[2] != "static":
            raise SystemExit(f"dynamic stack use is not allowed: {line}")
        frames[function] = size
    return frames


def stack_usage(obj_path):
    su_path = obj_path.with_suffix(".su")
    if su_path.is_file():
        frames = read_su(su_path)
        source = ".su"
    else:
        disassembler = shutil.which("llvm-objdump") or shutil.which("objdump")
        if not disassembler:
            raise SystemExit("cannot verify stack: no .su file or objdump is available")
        disassembly = subprocess.run([disassembler, "-d", str(obj_path)],
                                     capture_output=True, text=True)
        if disassembly.returncode:
            raise SystemExit("cannot disassemble object to verify stack usage")
        frames = {}
        current = None
        saved = local = 0
        for line in disassembly.stdout.splitlines():
            label = re.search(r"<([^>]+)>:", line)
            if label:
                if current is not None:
                    frames[current] = saved + local
                current = label.group(1)
                saved = local = 0
                continue
            if current is None:
                continue
            match = re.search(r"\bpush(?:\.w)?\s+\{([^}]+)\}", line)
            if match:
                saved = 4 * len(match.group(1).split(","))
            match = re.search(r"\bsub(?:\.w)?\s+sp,\s*(?:sp,\s*)?#((?:0x)?[0-9a-fA-F]+|[0-9]+)", line)
            if match:
                local += int(match.group(1), 0)
        if current is not None:
            frames[current] = saved + local
        source = "object prologues"

    # These are the only non-inlined call paths with material stack buffers.
    paths = {
        "timing scan": ("step3a_dump_life", "scan_timing", "emit_timing"),
        "BSS scan": ("step3a_dump_life", "scan_bss", "emit_bss_run"),
        "BSS best": ("step3a_dump_life", "scan_bss", "emit_bss_best"),
        "Stage-A report": ("step3a_dump_life", "scan_stagea", "emit_stagea_diff"),
        "vtable dump": ("step3a_dump_life", "dump_vtable", "emit_vt_line"),
        "RAWBLK line": ("step3a_dump_life", "dump_rawblk", "emit_rawblk_line"),
        "RAWBLK read error": ("step3a_dump_life", "dump_rawblk", "emit_rawblk_error"),
    }
    totals = {}
    for label, functions in paths.items():
        missing = [name for name in functions if name not in frames]
        if missing:
            raise SystemExit(f"stack report missing {missing} in {source}; got {sorted(frames)}")
        totals[label] = sum(frames[name] for name in functions)
    worst_label, worst_total = max(totals.items(), key=lambda item: item[1])
    over_budget = {label: total for label, total in totals.items() if total >= 1024}
    if over_budget:
        raise SystemExit(f"stack paths must be under 1 KiB: {over_budget}")
    measured_functions = sorted({name for functions in paths.values() for name in functions})
    frames_report = {name: frames[name] for name in measured_functions}
    print(f"  Stack function frames via {source} (bytes): {frames_report}")
    print(f"  Stack paths verified via {source} (bytes, each < 1024): {totals}")
    print(f"  Worst stack path: {worst_label} = {worst_total} bytes (< 1024)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", default=os.environ.get("STEP3ADUMP_PY", sys.executable),
                        help="Python interpreter with ziglang and pyelftools")
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    args = parser.parse_args()

    py = os.path.abspath(args.python)
    bionz = args.bionz.resolve()
    mod_ld = bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer = bionz / "tools/research/pack_mod_v2.py"
    for path in (mod_ld, packer):
        if not path.is_file():
            raise SystemExit(f"missing toolchain file: {path}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / ".zig-cache"
    zig_env = os.environ.copy()
    zig_env["ZIG_GLOBAL_CACHE_DIR"] = str(cache_dir)
    cc = [py, "-m", "ziglang", "cc",
          "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding",
          "-fno-builtin", "-nostdlib", "-fno-stack-protector", "-fomit-frame-pointer",
          "-fstack-usage", "-Wall", "-Wextra", "-Werror", "-fpie",
          "-fvisibility=hidden", f"-I{HERE}"]
    obj = OUT_DIR / "step3a_dump.o"
    elf = OUT_DIR / "step3a_dump.elf"
    mod = OUT_DIR / "Step3ADump.mod"

    run(cc + ["-c", str(HERE / "step3a_dump.c"), "-o", str(obj)], env=zig_env)
    run([py, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", str(mod_ld),
         str(obj), "-o", str(elf)], env=zig_env)
    check_elf(obj, elf, py)
    stack_usage(obj)

    packed = run([py, "-m", "tools.research.pack_mod_v2", "--elf", str(elf),
                  "--name", "Step 3A Dump", "--on", "step3a_dump_life",
                  "--off", "step3a_dump_life", "--bss", "0", "--out", str(mod)],
                 cwd=bionz)
    metadata = json.loads(packed)
    print(json.dumps(metadata, indent=2))
    if metadata.get("hooks") != 0:
        raise SystemExit(f"expected 0 hooks, got {metadata}")
    if metadata.get("bss", 0) != 0:
        raise SystemExit(f"expected bss=0, got {metadata}")
    shutil.rmtree(cache_dir, ignore_errors=True)
    print(f"\nBuilt {mod} ({mod.stat().st_size} bytes); hooks=0, bss=0.")


if __name__ == "__main__":
    main()
