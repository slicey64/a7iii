#!/usr/bin/env python3
"""Build and package the standalone QuickMenu SMOD v2 module for ILCE-7M3 FW 4.04."""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys

from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
CUSTOM_ROOT = HERE.parents[1]
OUT_DIR = HERE / "build"
OUT_MOD = CUSTOM_ROOT / "components" / "QuickMenu.mod"
BIONZ_ROOT = pathlib.Path("/home/brennan/bionz-x-research")
PYTHON = pathlib.Path("/home/brennan/.venv-a7iii/bin/python3")
MOD_LD = BIONZ_ROOT / "tools/native_camera/mlv2/mod_v2.ld"
REF_LAYOUT = BIONZ_ROOT / "tools/native_camera/mlv2/reference_layout_ilce7m3.txt"
OBJDUMP = pathlib.Path("/usr/bin/llvm-objdump")

HOOKS = [
    "0x06b23f88:2de9f04184b0044602af0846:qm_event_push",
    "0x068a6dd8:2de9f04788b04ff014080122:qm_touch_release",
    "0x068a6ee4:2de9f04788b04ff014090122:qm_touch_press",
]
BAD_RELOCS = {2, 24, 25, 26, 27, 21, 22, 38}


def run(cmd: list[str], *, cwd: pathlib.Path | None = None) -> str:
    print("+", " ".join(str(x) for x in cmd))
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/home/brennan/.cache/zig-a7iii"
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    if result.returncode:
        if result.stdout:
            print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
        raise SystemExit(result.returncode)
    return result.stdout


def check_object(obj_path: pathlib.Path) -> None:
    with obj_path.open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_type"] != "SHT_REL":
                continue
            for reloc in section.iter_relocations():
                kind = reloc["r_info_type"]
                if kind in BAD_RELOCS:
                    raise SystemExit(f"FAIL: forbidden relocation type {kind} in {obj_path.name}")
    print(f"  Relocs OK: {obj_path.name}")


def check_linked_elf(elf_path: pathlib.Path) -> None:
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if section["sh_type"] == "SHT_NOBITS" and section.name not in (".bss",):
                if section["sh_size"]:
                    raise SystemExit(f"FAIL: unexpected NOBITS section {section.name}")
        symtab = elf.get_section_by_name(".symtab")
        if symtab is None:
            raise SystemExit("FAIL: linked ELF has no symbol table")
        unresolved = [sym.name for sym in symtab.iter_symbols()
                      if sym.name and sym["st_shndx"] == "SHN_UNDEF"]
        if unresolved:
            raise SystemExit("FAIL: unresolved symbols: " + ", ".join(unresolved))
        for required in ("qm_life", "qm_event_push", "qm_touch_press", "qm_touch_release",
                         "qm_original_event_push", "qm_original_touch_press",
                         "qm_original_touch_release", "qm_worker", "qm_spawn_thread"):
            if symtab.get_symbol_by_name(required) is None:
                raise SystemExit(f"FAIL: missing linked symbol {required}")
    print("  Linked ELF symbols/sections OK")


def main() -> None:
    if not PYTHON.is_file() or not MOD_LD.is_file() or not REF_LAYOUT.is_file():
        raise SystemExit("FAIL: expected ARM Python/SMOD linker/reference-layout files are unavailable")
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    cc = [
        str(PYTHON), "-m", "ziglang", "cc",
        "-target", "thumb-linux-gnueabi",
        "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16",
        "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
        "-fno-stack-protector", "-fomit-frame-pointer",
        "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
        f"-I{HERE}",
    ]
    obj_menu = OUT_DIR / "quick_menu.o"
    obj_draw = OUT_DIR / "qm_draw.o"
    obj_asm = OUT_DIR / "quick_menu_trampoline.o"
    elf_out = OUT_DIR / "quick_menu.elf"
    mod_out = OUT_DIR / "QuickMenu.mod"

    run(cc + ["-c", str(HERE / "quick_menu.c"), "-o", str(obj_menu)])
    run(cc + ["-c", str(HERE / "qm_draw.c"), "-o", str(obj_draw)])
    run(cc + ["-c", str(HERE / "quick_menu_trampoline.S"), "-o", str(obj_asm)])
    for obj in (obj_menu, obj_draw, obj_asm):
        check_object(obj)

    run([
        str(PYTHON), "-m", "ziglang", "ld.lld", "--build-id=none", "--no-undefined",
        "-T", str(MOD_LD), str(obj_menu), str(obj_draw), str(obj_asm), "-o", str(elf_out),
    ])
    check_linked_elf(elf_out)

    disassembly = run([str(OBJDUMP), "-d", str(elf_out)])
    (OUT_DIR / "quick_menu.dis").write_text(disassembly)
    for forbidden in ("<memcpy>", "<memset>", "<__aeabi_", "<__atomic_"):
        if forbidden in disassembly:
            raise SystemExit(f"FAIL: unexpected runtime helper in linked image: {forbidden}")

    pack_cmd = [
        str(PYTHON), "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf_out), "--name", "Quick Menu",
        "--on", "qm_life", "--off", "qm_life", "--bss", "2048",
    ]
    for hook in HOOKS:
        pack_cmd += ["--hook", hook]
    pack_cmd += ["--reloc-layout", str(REF_LAYOUT), "--out", str(mod_out)]
    packed = run(pack_cmd, cwd=BIONZ_ROOT)
    metadata = json.loads(packed)
    (OUT_DIR / "pack.json").write_text(json.dumps(metadata, indent=2) + "\n")

    if mod_out.stat().st_size % 4:
        raise SystemExit(f"FAIL: module length is not 4-byte aligned: {mod_out.stat().st_size}")
    if not metadata.get("hooks"):
        raise SystemExit("FAIL: package contains no hook records")

    OUT_MOD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mod_out, OUT_MOD)
    print(json.dumps(metadata, indent=2))
    print(f"\nInstalled {OUT_MOD} ({OUT_MOD.stat().st_size} B, 4-byte aligned)")


if __name__ == "__main__":
    main()
