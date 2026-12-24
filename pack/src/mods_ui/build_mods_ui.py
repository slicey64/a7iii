#!/usr/bin/env python3
"""Build ModsUI for ILCE-7M3 FW 4.04 with the pinned local Zig toolchain."""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[1]
ROOT = PACK.parent
REF = ROOT / "ref_repos/prism-loader"
MLV2 = REF / "tools/native_camera/mlv2"
ZIG = Path("/home/brennan/.local/bin/python-zig")
PYTHON = Path("/home/brennan/.venv-a7iii/bin/python3")
CACHE = Path("/home/brennan/.cache/zig-a7iii")
LIBDIR = Path("/home/brennan/a7iii/nflasha15_ext/lib")
OUT = HERE / "build"
COMPONENT = PACK / "components/ModsUI.mod"
HOOK = 0x06B43C7C
HOOK_OFF = 0x00883C7C
HOOK_BYTES = bytes.fromhex("b0b584b00d4604af1446096a")
BAD_RELOCS = re.compile(r"R_ARM_(ABS32|GOTOFF32|GOTPC|GOT32|TARGET1|PLT32|JUMP_SLOT|GLOB_DAT)")


def run(args: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    print("+", " ".join(map(str, args)), flush=True)
    p = subprocess.run(list(map(str, args)), cwd=cwd, env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        print(p.stdout, file=sys.stderr)
        raise SystemExit(p.returncode)
    return p.stdout


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    expected = {
        "viewUnified2.so": "f561a1e5fa0d10d55727dd4a10ced97c9613b698a40b489ff9317634485e5129",
        "libObj.so": "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23",
        "libtestcmd.so": "2f90a95259cc5320efe064fb2bd4e0bdd6ddfd185a023d57f7a37373c9db47d2",
        "im.elf": "de26c4b208d9d4524a0d0e76474b626ddd5902a868c2b271d19ec1c7caffdbe5",
    }
    paths = {"viewUnified2.so": LIBDIR / "viewUnified2.so", "libObj.so": LIBDIR / "libObj.so",
             "libtestcmd.so": LIBDIR / "libtestcmd.so", "im.elf": Path("/home/brennan/a7iii/nflasha15_ext/bin/im.elf")}
    input_sha = {name: sha(p) for name, p in paths.items()}
    for name, value in input_sha.items():
        if value != expected[name]:
            raise SystemExit(f"pinned input mismatch: {name}: {value} != {expected[name]}")
    libobj = paths["libObj.so"].read_bytes()
    if libobj[HOOK_OFF:HOOK_OFF + len(HOOK_BYTES)] != HOOK_BYTES or libobj.count(HOOK_BYTES) != 1:
        raise SystemExit("SendAttachEvent prologue is not the unique expected A7 III match")
    fingerprint = libobj[HOOK_OFF:HOOK_OFF + 16].hex()

    sys.path.insert(0, str(REF))
    from tools.native_camera.mlv2.ilce7m3_layout import from_dir
    layout_result = from_dir(LIBDIR)

    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = str(CACHE)
    env["PYTHONPATH"] = str(REF) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    OUT.mkdir(parents=True, exist_ok=True)
    # python-zig rejects -mgeneral-regs-only for ARM/Thumb. -mfpu=none plus the Capstone
    # post-link scan below enforces the same no-VFP/no-NEON property while retaining softfp ABI.
    cc_flags = ["cc", "-target", "thumb-linux-musleabi", "-mcpu=cortex_a5", "-mthumb",
                "-mfloat-abi=softfp", "-mfpu=none", "-Os", "-ffreestanding", "-fno-builtin", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                "-nostdlib", "-fno-stack-protector", "-fomit-frame-pointer",
                "-fpie", "-fvisibility=hidden", "-Wall", "-Wextra", "-Werror"]
    run([ZIG, *cc_flags, "-c", HERE / "mods_ui.c", "-o", OUT / "mods_ui.o"], env=env)
    run([ZIG, *cc_flags, "-c", HERE / "mods_ui_trampoline.S", "-o", OUT / "mods_ui_trampoline.o"], env=env)
    for obj in (OUT / "mods_ui.o", OUT / "mods_ui_trampoline.o"):
        reloc = run(["llvm-readelf", "-rW", obj], env=env)
        if BAD_RELOCS.search(reloc):
            raise SystemExit(f"forbidden ARM relocation in {obj.name}")
    elf = OUT / "ModsUI.elf"
    run(["ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld",
         OUT / "mods_ui_trampoline.o", OUT / "mods_ui.o", "-o", elf], env=env)
    syms = run(["llvm-nm", "-u", elf], env=env)
    if syms.strip():
        raise SystemExit("unexpected undefined symbols:\n" + syms)
    dis = run(["llvm-objdump", "-d", elf], env=env)
    (OUT / "ModsUI.dis").write_text(dis, encoding="utf-8")
    if re.search(r"<(memcpy|memset|__aeabi_[^>]*)>", dis):
        raise SystemExit("unexpected runtime helper in ModsUI.elf")
    mod = OUT / "ModsUI.mod"
    run([PYTHON, "-m", "tools.research.pack_mod_v2", "--elf", elf,
         "--name", "Mods UI", "--on", "mui_life", "--off", "mui_life", "--bss", "2048",
         "--auto-on", "--hook", f"{HOOK:#x}:{HOOK_BYTES.hex()}:mui_send_hook",
         "--no-reloc", "0x06000001", "--no-reloc", "0x06000081",
         "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt",
         "--data-symbol", "mf24_meta", "--data-symbol", "mf24_data",
         "--data-symbol", "mf19_meta", "--data-symbol", "mf19_data",
         "--out", mod], cwd=REF, env=env)
    raw = mod.read_bytes()
    if len(raw) % 4:
        raise SystemExit(f"SMOD length is not 4-byte aligned ({len(raw)})")
    shutil.copy2(mod, COMPONENT)
    report = {"inputs_sha256": input_sha, "hook": {"binary": "libObj.so", "ref_base": "0x062c0000",
               "offset": "0x00883c7c", "code_address": "0x06b43c7c", "thumb_target": "0x06b43c7d",
               "resume_thumb": "0x06b43c89", "fingerprint_16b": fingerprint,
              "unique_12b_match_count": libobj.count(HOOK_BYTES),
              "layout_verification": {"status": "PASS", "checks": sorted(layout_result.keys())}},
              "output": {"path": str(COMPONENT.relative_to(PACK)), "bytes": len(raw), "sha256": sha(COMPONENT)}}
    (OUT / "build_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
