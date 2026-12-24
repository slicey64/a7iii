#!/usr/bin/env python3
"""Build and execute the freestanding A7 config-store test under ARM Unicorn."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_ALL, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_SP

HERE = Path(__file__).resolve().parent
ZIG = Path("/home/brennan/.local/bin/python-zig")
CACHE = Path("/home/brennan/.cache/zig-a7iii")
BUILD = HERE / "build"
ELF = BUILD / "a7_cfg_store_test.elf"
OBJ = BUILD / "a7_cfg_store_test.o"
STOP = 0x007FF000


def run(args: list[str], env: dict[str, str]) -> None:
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True, env=env)


def build() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = str(CACHE)
    run([
        str(ZIG), "cc", "-target", "thumb-linux-musleabi", "-mcpu=cortex_a5",
        "-mthumb", "-mfloat-abi=softfp", "-mfpu=none", "-Oz", "-ffreestanding",
        "-fno-builtin", "-fno-stack-protector", "-fomit-frame-pointer", "-fpie",
        "-fvisibility=hidden", "-nostdlib", "-Wall", "-Wextra",
        "-Werror", "-c", str(HERE / "test_a7_cfg_store.c"), "-o", str(OBJ),
    ], env)
    linker_script = BUILD / "test.ld"
    linker_script.write_text(
        "ENTRY(main)\n"
        "SECTIONS {\n"
        "  . = 0x10000;\n"
        "  .text : { *(.text .text.*) }\n"
        "  .rodata : { *(.rodata .rodata.*) }\n"
        "  . = ALIGN(4);\n"
        "  .data : { *(.data .data.*) }\n"
        "  .bss (NOLOAD) : { *(.bss .bss.*) *(COMMON) }\n"
        "  /DISCARD/ : { *(.comment) *(.note*) *(.ARM.exidx*) *(.ARM.extab*) }\n"
        "}\n",
        encoding="utf-8",
    )
    run([str(ZIG), "ld.lld", "--build-id=none", "-T", str(linker_script), str(OBJ), "-o", str(ELF)], env)


def execute() -> int:
    with ELF.open("rb") as stream:
        elf = ELFFile(stream)
        loads = [seg for seg in elf.iter_segments() if seg["p_type"] == "PT_LOAD"]
        if not loads:
            raise RuntimeError("test ELF has no load segments")
        base = min(int(seg["p_vaddr"]) & ~0xFFF for seg in loads)
        end = max((int(seg["p_vaddr"]) + int(seg["p_memsz"]) + 0xFFF) & ~0xFFF for seg in loads)
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(base, end - base, UC_PROT_ALL)
        for seg in loads:
            addr = int(seg["p_vaddr"])
            data = seg.data()
            if data:
                uc.mem_write(addr, data)
        symtab = elf.get_section_by_name(".symtab")
        if symtab is None:
            raise RuntimeError("test ELF has no symbol table")
        main_addr = next(int(sym["st_value"]) for sym in symtab.iter_symbols() if sym.name == "main")
    uc.mem_map(STOP & ~0xFFF, 0x1000, UC_PROT_ALL)
    uc.mem_write(STOP, b"\x70\x47")  # Thumb bx lr sentinel
    stack_base = 0x007E0000
    uc.mem_map(stack_base, 0x10000, UC_PROT_ALL)
    uc.reg_write(UC_ARM_REG_SP, stack_base + 0xF000)
    uc.reg_write(UC_ARM_REG_LR, STOP | 1)
    stopped = {"returned": False}

    def on_code(machine: Uc, address: int, size: int, _user: object) -> None:
        if address == STOP:
            stopped["returned"] = True
            machine.emu_stop()

    uc.hook_add(UC_HOOK_CODE, on_code)
    uc.emu_start(main_addr | 1, STOP + 4, count=500_000)
    if not stopped["returned"]:
        raise RuntimeError("test ELF did not return before the instruction budget")
    return uc.reg_read(UC_ARM_REG_R0)


def main() -> None:
    build()
    result = execute()
    if result != 0:
        raise SystemExit(f"A7 config-store Unicorn test failed at assertion {result}")
    print("PASS: missing-SD fallback, defaults, atomic rename, torn-write preservation, checksum, version mismatch")
    print(f"ELF: {ELF}")


if __name__ == "__main__":
    main()
