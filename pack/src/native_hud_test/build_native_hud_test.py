#!/usr/bin/env python3
"""Build and statically validate NativeHudTest for ILCE-7M3 FW 4.04."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
PACK_ROOT = HERE.parents[1]
OUT_DIR = HERE / "build"
OUT_MOD = PACK_ROOT / "components" / "NativeHudTest.mod"
BIONZ_ROOT = Path("/home/brennan/bionz-x-research")
PYTHON = Path("/home/brennan/.venv-a7iii/bin/python3")
LIBOBJ = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
LIBOBJ_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"
MOD_LD = BIONZ_ROOT / "tools/native_camera/mlv2/mod_v2.ld"
REF_LAYOUT = BIONZ_ROOT / "tools/native_camera/mlv2/reference_layout_ilce7m3.txt"
OBJDUMP = Path("/usr/bin/llvm-objdump")

PROLOGUES = {
    0x005F3BAC: bytes.fromhex("b1f1ff3f2de9f04385b00446"),
    0x005F3C8C: bytes.fromhex("f0b500f1480485b006462046"),
    0x005F3EA6: bytes.fromhex("b0b50a4600af00f17c010446"),
    0x005F6762: bytes.fromhex("b0b5044600af09b1fff705ff"),
    0x00611C32: bytes.fromhex("80b500af bde88040 01f03fbb".replace(" ", "")),
    0x006132BC: bytes.fromhex("80b5012300af438480bdc069"),
    0x0081CF64: bytes.fromhex("b0b500af0446fff7efff30b1"),
    0x0081D13A: bytes.fromhex("b0b500af0446fff788ff30b1"),
    0x00611C40: bytes.fromhex("90b583b0044602af50b940f2"),
}
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38}


def run(cmd: list[str], *, cwd: Path | None = None) -> str:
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


def check_firmware_guards() -> None:
    raw = LIBOBJ.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != LIBOBJ_SHA256:
        raise SystemExit(f"FAIL: libObj.so SHA-256 changed: {digest}")
    with LIBOBJ.open("rb") as stream:
        elf = ELFFile(stream)
        text = elf.get_section_by_name(".text")
        if text is None:
            raise SystemExit("FAIL: libObj.so has no .text section")
        text_bytes = text.data()
        text_vma = int(text["sh_addr"])
    for va, expected in PROLOGUES.items():
        off = va - text_vma
        actual = text_bytes[off:off + len(expected)]
        if actual != expected:
            raise SystemExit(f"FAIL: libObj.so prologue at {va:#010x}: {actual.hex()} != {expected.hex()}")
    print(f"  FW guard bytes PASS: libObj.so sha256={digest}; {len(PROLOGUES)} private prologues")


def check_object(path: Path) -> None:
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        found = []
        for section in elf.iter_sections():
            if (section.name == ".data" or section.name.startswith(".data.")) and section["sh_size"]:
                raise SystemExit(f"FAIL: non-empty writable data section {section.name} in {path.name}")
            if section["sh_type"] != "SHT_REL":
                continue
            for reloc in section.iter_relocations():
                kind = int(reloc["r_info_type"])
                found.append(kind)
                if kind in BAD_RELOCS:
                    raise SystemExit(f"FAIL: forbidden relocation type {kind} in {path.name}")
    print(f"  Object checks PASS: {path.name} ({len(found)} pre-link relocations; no forbidden kinds; .data empty)")


def check_elf(path: Path) -> dict[str, int]:
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        symtab = elf.get_section_by_name(".symtab")
        if symtab is None:
            raise SystemExit("FAIL: linked ELF has no .symtab")
        symbols = {sym.name: int(sym["st_value"]) for sym in symtab.iter_symbols() if sym.name}
        unresolved = [sym.name for sym in symtab.iter_symbols()
                      if sym.name and sym["st_shndx"] == "SHN_UNDEF"]
        if unresolved:
            raise SystemExit("FAIL: unresolved symbols: " + ", ".join(unresolved))
        if "nht_life" not in symbols or not symbols["nht_life"] & 1:
            raise SystemExit("FAIL: nht_life is missing or not a Thumb entry")
        if "__smod_bss" not in symbols:
            raise SystemExit("FAIL: __smod_bss missing from linked ELF")
        for section in elf.iter_sections():
            if (section.name == ".data" or section.name.startswith(".data.")) and section["sh_size"]:
                raise SystemExit(f"FAIL: linked ELF has non-empty writable {section.name}")
            if section["sh_type"] == "SHT_NOBITS" and section.name == ".bss" and section["sh_size"]:
                raise SystemExit("FAIL: ELF .bss is not empty; use the declared SMOD BSS")
        return symbols


def main() -> None:
    if not all(p.is_file() for p in (PYTHON, LIBOBJ, MOD_LD, REF_LAYOUT, OBJDUMP)):
        raise SystemExit("FAIL: expected ARM Python, libObj.so, LLVM tools, or SMOD layout is missing")
    source = (HERE / "native_hud_test.c").read_text(encoding="utf-8")
    if "#define NHT_STOP_STAGE 1" not in source or "stage1_ok=1" not in source:
        raise SystemExit("FAIL: this NativeHudTest build must stop after Stage 1")
    if "#if NHT_STOP_STAGE == 2" not in source or "stage2_ok=1" not in source:
        raise SystemExit("FAIL: NativeHudTest Stage 2 gate is missing")
    if "#if NHT_STOP_STAGE == 3" not in source:
        raise SystemExit("FAIL: NativeHudTest Stage 3 gate is missing")
    print("  Source contract PASS: NHT_STOP_STAGE=1; Stage 1/2/3 gates present")
    check_firmware_guards()
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    cc = [
        str(PYTHON), "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi",
        "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16",
        "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib", "-fno-stack-protector",
        "-fomit-frame-pointer", "-Wall", "-Wextra", "-Werror", "-fpie",
        "-fvisibility=hidden", f"-I{HERE}",
    ]
    obj = OUT_DIR / "native_hud_test.o"
    elf_out = OUT_DIR / "native_hud_test.elf"
    mod_out = OUT_DIR / "NativeHudTest.mod"
    run(cc + ["-c", str(HERE / "native_hud_test.c"), "-o", str(obj)])
    check_object(obj)
    run([
        str(PYTHON), "-m", "ziglang", "ld.lld", "--build-id=none", "--no-undefined",
        "-T", str(MOD_LD), str(obj), "-o", str(elf_out),
    ])
    symbols = check_elf(elf_out)
    disassembly = run([str(OBJDUMP), "-d", str(elf_out)])
    (OUT_DIR / "native_hud_test.dis").write_text(disassembly, encoding="utf-8")
    for forbidden in ("<memcpy>", "<memset>", "<__aeabi_", "<__atomic_", "pthread_create", "clone"):
        if forbidden in disassembly:
            raise SystemExit(f"FAIL: forbidden runtime helper/thread symbol in linked image: {forbidden}")
    print(f"  Linked ELF PASS: nht_life={symbols['nht_life']:#x}, __smod_bss={symbols['__smod_bss']:#x}")

    packed = run([
        str(PYTHON), "-m", "tools.research.pack_mod_v2", "--elf", str(elf_out),
        "--name", "Native HUD Test", "--on", "nht_life", "--off", "nht_life",
        "--bss", "64", "--out", str(mod_out),
    ], cwd=BIONZ_ROOT)
    metadata = json.loads(packed)
    (OUT_DIR / "pack.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    if mod_out.stat().st_size % 4:
        raise SystemExit(f"FAIL: .mod size is not 4-byte aligned: {mod_out.stat().st_size}")
    if metadata.get("hooks") != 0:
        raise SystemExit(f"FAIL: NativeHudTest must have flags=0 and no hooks: {metadata}")

    OUT_MOD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mod_out, OUT_MOD)
    print(json.dumps(metadata, indent=2))
    print(f"\nInstalled {OUT_MOD} ({OUT_MOD.stat().st_size} B, 4-byte aligned; no hooks; BSS=64 B)")


if __name__ == "__main__":
    main()
