#!/usr/bin/env python3
"""Build and pack Pro422Bitrate.mod (SMOD v2 toggle, 0 hooks, 0 relocs) for Sony A7 III (ILCE-7M3 FW 4.04)."""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
CUSTOM_ROOT = HERE.parents[1]
OUT_DIR = HERE / "build"
OUT_MOD = CUSTOM_ROOT / "components" / "Pro422Bitrate.mod"

RE_PYTHON = "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/research/tools/re_venv/bin/python"
BIONZ_ROOT = pathlib.Path(
    "/Users/lovewaveph/.gemini/antigravity/brain/9ae097a2-c108-466b-8b59-cff87720e01c/scratch/bionz-x-research"
)
MOD_LD = BIONZ_ROOT / "tools/native_camera/mlv2/mod_v2.ld"

BAD_RELOCS = {2, 24, 25, 26, 27, 21, 22, 38}  # ABS32, GOTOFF32, GOTPC, GOT32, PLT32, GLOB_DAT, JUMP_SLOT, TARGET1


def run(cmd, cwd=None):
    print("+", " ".join(str(c) for c in cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        sys.exit(r.returncode)
    return r.stdout


def check_relocs(obj_path: pathlib.Path):
    with obj_path.open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_type"] == "SHT_REL":
                for rel in sec.iter_relocations():
                    rtype = rel["r_info_type"]
                    if rtype in BAD_RELOCS:
                        raise SystemExit(f"FAIL: forbidden relocation type {rtype} in {obj_path.name}")
    print(f"  Relocs OK: {obj_path.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-install", action="store_true")
    args = ap.parse_args()

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    cc_flags = [
        RE_PYTHON, "-m", "ziglang", "cc",
        "-target", "thumb-linux-gnueabi",
        "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16",
        "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
        "-fno-stack-protector", "-fomit-frame-pointer",
        "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
        f"-I{HERE}",
    ]

    obj_c = OUT_DIR / "pro_422_bitrate.o"
    elf_out = OUT_DIR / "pro_422_bitrate.elf"
    mod_out = OUT_DIR / "Pro422Bitrate.mod"

    run(cc_flags + ["-c", str(HERE / "pro_422_bitrate.c"), "-o", str(obj_c)])
    check_relocs(obj_c)

    run([
        RE_PYTHON, "-m", "ziglang", "ld.lld",
        "--build-id=none",
        "-T", str(MOD_LD),
        str(obj_c),
        "-o", str(elf_out),
    ])

    pack_out = run([
        RE_PYTHON, "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf_out),
        "--name", "Pro 422 Bitrate",
        "--on", "p422_life",
        "--off", "p422_life",
        "--bss", "0",
        "--out", str(mod_out),
    ], cwd=BIONZ_ROOT)

    meta = json.loads(pack_out)
    print(json.dumps(meta, indent=2))
    assert meta.get("hooks", 0) == 0, f"Expected 0 hooks, got {meta}"

    if not args.no_install:
        shutil.copy2(mod_out, OUT_MOD)
        print(f"\nInstalled {OUT_MOD} ({OUT_MOD.stat().st_size} B)")


if __name__ == "__main__":
    main()
