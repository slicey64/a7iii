#!/usr/bin/env python3
"""Build VcdPatch2304.mod (stateless SMOD v2 lifecycle) for Sony A7 III FW 4.04."""

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys


HERE = pathlib.Path(__file__).resolve().parent
WORKSPACE = HERE.parents[2]
OUT_DIR = HERE / "build"
OUT_MOD = WORKSPACE / "VcdPatch2304.mod"
DEFAULT_BIONZ = pathlib.Path.home() / "bionz-x-research"
DEFAULT_ZIG = pathlib.Path.home() / ".local/bin/python-zig"
BAD_RELOCS = (
    "R_ARM_ABS32",
    "R_ARM_GOTOFF32",
    "R_ARM_GOTPC",
    "R_ARM_GOT32",
    "R_ARM_PLT32",
    "R_ARM_GLOB_DAT",
    "R_ARM_JUMP_SLOT",
    "R_ARM_TARGET1",
)


def run(cmd, *, cwd=None, env=None):
    print("+", " ".join(str(part) for part in cmd))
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


def check_relocations(readelf, path):
    result = subprocess.run([readelf, "--relocs", str(path)], capture_output=True, text=True)
    if result.returncode:
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    output = result.stdout
    bad = [kind for kind in BAD_RELOCS if kind in output]
    if bad:
        raise SystemExit(f"FAIL: forbidden ARM relocation(s) in {path.name}: {bad}")
    print(f"Relocations OK: {path.name}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    parser.add_argument("--zig", type=pathlib.Path, default=DEFAULT_ZIG)
    parser.add_argument("--readelf", default="llvm-readelf")
    args = parser.parse_args()

    bionz = args.bionz.expanduser().resolve()
    mod_ld = bionz / "tools/native_camera/mlv2/mod_v2.ld"
    packer_module = bionz / "tools/research/pack_mod_v2.py"
    if not mod_ld.is_file() or not packer_module.is_file():
        raise SystemExit(f"Missing SMOD v2 linker or packer under {bionz}")
    zig = str(args.zig.expanduser())
    if not pathlib.Path(zig).is_file():
        raise SystemExit(f"Zig CLI not found: {zig} (pass --zig)")
    readelf = shutil.which(args.readelf)
    if not readelf:
        raise SystemExit(f"readelf command not found: {args.readelf}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    obj = OUT_DIR / "vcd_patch_2304_2.o"
    elf = OUT_DIR / "vcd_patch_2304_2.elf"
    mod = OUT_DIR / "VcdPatch2304.mod"

    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/vcdpatch2304-zig-global"
    env["ZIG_LOCAL_CACHE_DIR"] = "/tmp/vcdpatch2304-zig-local"

    cc = [
        zig,
        "cc",
        "-target", "thumb-linux-gnueabi",
        "-mthumb",
        "-mcpu=cortex_a5",
        "-mfloat-abi=softfp",
        "-mfpu=vfpv4-d16",
        "-Os",
        "-ffreestanding",
        "-fno-builtin",
        "-nostdlib",
        "-fno-stack-protector",
        "-fomit-frame-pointer",
        "-fpie",
        "-fvisibility=hidden",
        "-Wall",
        "-Wextra",
        "-Werror",
    ]
    run(cc + ["-c", str(HERE / "vcd_patch_2304_2.c"), "-o", str(obj)], env=env)
    check_relocations(readelf, obj)

    run([
        zig,
        "ld.lld",
        "--build-id=none",
        "-T", str(mod_ld),
        str(obj),
        "-o", str(elf),
    ], env=env)
    check_relocations(readelf, elf)

    packed = run([
        sys.executable,
        "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf),
        "--name", "VCD Patch 2304",
        "--on", "vcd_patch_2304_life",
        "--off", "vcd_patch_2304_life",
        "--bss", "0",
        "--out", str(mod),
    ], cwd=bionz)
    metadata = json.loads(packed)
    if metadata.get("hooks") != 0:
        raise SystemExit(f"Expected a lifecycle-only mod with zero hooks: {metadata}")

    shutil.copy2(mod, OUT_MOD)
    print(json.dumps(metadata, indent=2))
    print(f"Built {OUT_MOD} ({OUT_MOD.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
