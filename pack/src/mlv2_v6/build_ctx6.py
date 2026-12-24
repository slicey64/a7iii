#!/usr/bin/env python3
"""Build the local A7 III FW 4.04 CTX_VERSION 6 loader artifacts.

The C/assembly sources in this directory are the locally maintained build inputs. The packaging
step uses prism-loader's format writer (read-only under ref_repos/) so its ML2Q/RLC encoding stays
byte-compatible with the offline Unicorn harnesses.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[1]
ROOT = PACK.parent
LIB = Path("/home/brennan/a7iii/nflasha15_ext/lib")
REF = ROOT / "ref_repos/prism-loader/tools/native_camera/mlv2"
ZIG = Path("/home/brennan/.local/bin/python-zig")
PYTHON = Path("/home/brennan/.venv-a7iii/bin/python3")
CACHE = Path("/home/brennan/.cache/zig-a7iii")
OUT = HERE / "build"
COMP = PACK / "components"
ARCHIVE = PACK / "components_archive"


def run(args: list[str], *, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True, env=env)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cc(target: str, *args: str) -> list[str]:
    flags = ["cc", "-target", target, "-Wno-unused-command-line-argument"]
    flags.extend("-mcpu=cortex_a5" if x == "-mcpu=cortex-a5" else x for x in args)
    return [str(ZIG), *flags]


def verify_inputs() -> dict[str, str]:
    if not ZIG.is_file() or not PYTHON.is_file():
        raise SystemExit("required python-zig or a7iii venv Python is missing")
    expected = {
        "viewUnified2.so": "f561a1e5fa0d10d55727dd4a10ced97c9613b698a40b489ff9317634485e5129",
        "libObj.so": "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23",
        "libtestcmd.so": "2f90a95259cc5320efe064fb2bd4e0bdd6ddfd185a023d57f7a37373c9db47d2",
        "im.elf": "de26c4b208d9d4524a0d0e76474b626ddd5902a868c2b271d19ec1c7caffdbe5",
    }
    input_paths = {name: (LIB.parent / "bin/im.elf") if name == "im.elf" else (LIB / name)
                   for name in expected}
    got = {name: sha(input_paths[name]) for name in expected}
    if got != expected:
        raise SystemExit(f"FW 4.04 identity mismatch: {json.dumps(got, indent=2)}")
    # The reference verifier checks hook bytes, fingerprints, veneers, rectangles, cave and ABI.
    import sys

    sys.path.insert(0, str(REF))
    import ilce7m3_layout  # noqa: E402

    ilce7m3_layout.from_dir(LIB)
    return got


def main() -> None:
    hashes = verify_inputs()
    OUT.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = str(CACHE)

    # Preserve the previous installed artifacts once, before staging v6.
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    for name in ("core.bin", "guard"):
        old, backup = COMP / name, ARCHIVE / f"{name}.v2_bak"
        if old.is_file() and not backup.exists():
            shutil.copy2(old, backup)

    common = ["-mthumb", "-mcpu=cortex-a5", "-mfloat-abi=softfp", "-Os", "-ffreestanding",
              "-fno-builtin", "-nostdlib", "-nostartfiles", "-fno-stack-protector",
              "-fomit-frame-pointer", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter"]

    # C compiled with arm-linux-musleabi plus -mthumb was emitted as ARM by this Zig version.
    # The explicit Thumb triple is needed to guarantee Thumb-2 code; -mthumb remains explicit.
    core_o, core_elf = OUT / "core.o", OUT / "core.elf"
    run(cc("thumb-linux-musleabi", *common, "-DMLV2_TARGET_ILCE7M3=1", "-fpie",
           "-fvisibility=hidden", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
           "-ffunction-sections", "-fdata-sections", "-c", HERE / "core.c", "-o", core_o), env=env)
    relocs = subprocess.check_output(["llvm-readelf", "-rW", str(core_o)], text=True, env=env)
    (OUT / "core.relocs").write_text(relocs, encoding="utf-8")
    forbidden = ("R_ARM_ABS32", "R_ARM_GOTOFF32", "R_ARM_GOTPC", "R_ARM_GOT32",
                 "R_ARM_TARGET1", "R_ARM_PLT32", "R_ARM_JUMP_SLOT", "R_ARM_GLOB_DAT")
    if any(token in relocs for token in forbidden):
        raise SystemExit("forbidden core relocation found; see build/core.relocs")
    (OUT / "libgcc-empty.a").write_bytes(b"!<arch>\n")
    run([str(ZIG), "ld.lld", "--build-id=none", "-T", HERE / "core.ld", core_o, "-o", core_elf,
         OUT / "libgcc-empty.a"], env=env)

    def build_shim(label: str, shim_addr: int, view_base: int) -> Path:
        out = OUT / label
        out.mkdir(exist_ok=True)
        script = (HERE / "shim.ld").read_text(encoding="ascii").replace(
            ". = 0x05662800;", f". = 0x{shim_addr:08x};").replace(
            "ASSERT(. <= 0x05663000,", f"ASSERT(. <= 0x{shim_addr + 0x800:08x},")
        lds = out / "shim.ld"
        lds.write_text(script, encoding="ascii")
        defines = ["-DMLV2_TARGET_ILCE7M3=1", f"-DMLV2_VIEW_BASE=0x{view_base:08x}u",
                   f"-DMLV2_SHIM_ADDR=0x{shim_addr:08x}u"]
        shim_flags = [*common, "-Wno-error", *defines, "-fno-pic", "-fvisibility=hidden",
                      "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                      "-ffunction-sections", "-fdata-sections"]
        objects = []
        for source in ("shim.c", "mlv2_trampoline.S", "slot.S"):
            obj = out / (source.replace(".", "_") + ".o")
            run(cc("thumb-linux-musleabi", *shim_flags, "-c", HERE / source, "-o", obj), env=env)
            objects.append(obj)
        run([str(ZIG), "ld.lld", "--build-id=none", "--gc-sections", "-u", "ml_hook_set_root",
             "-u", "ml_hook_refresh", "-u", "ml_hook_open_item", "-T", lds,
             *objects, "-o", out / "shim.elf"], env=env)
        return out / "shim.elf"

    build_shim("shim_ref", 0x05662800, 0x155E6000)
    build_shim("shim_reloc", 0x05663800, 0x155F6000)
    # package.py extracts Thumb text, builds the checksummed ML2Q request and RLC1 list.
    shutil.copy2(OUT / "shim_ref/shim.elf", OUT / "shim.elf")
    shutil.copy2(OUT / "shim_reloc/shim.elf", OUT / "shim-reloc.elf")
    run([str(PYTHON), REF / "package.py", str(OUT), "--target", "ilce_7m3"], env=env)

    # Static guard is ARM-state userspace code; it is not a Thumb hook payload.
    guard = OUT / "guard"
    run(cc("arm-linux-musleabi", "-mcpu=cortex-a5", "-mfloat-abi=softfp", "-O2", "-static",
           "-fno-pie", "-no-pie", "-DMLV2_TARGET_ILCE7M3=1", "-Wall", "-Wextra",
           "-Wno-unused-parameter", PACK / "src/guard/mlv2_guard.c", "-o", guard), env=env)
    guard_unstripped_bytes = guard.stat().st_size
    symbols = subprocess.check_output(["llvm-nm", "-n", str(guard)], text=True, env=env)
    read_tp = next((line.split()[0] for line in symbols.splitlines() if line.endswith(" __aeabi_read_tp")), None)
    if read_tp is None:
        raise SystemExit("cannot locate __aeabi_read_tp in the static guard")

    # Resolve the one link-time symbol check above, then remove debug and symbol tables
    # before staging. The static guard does not need ELF debug data at runtime.
    run(["llvm-strip", "-s", str(guard)], env=env)
    program_headers = subprocess.check_output(["llvm-readelf", "-lW", str(guard)], text=True, env=env)
    if " INTERP " in program_headers or "Requesting program interpreter" in program_headers:
        raise SystemExit("guard unexpectedly has a dynamic interpreter")
    sections = subprocess.check_output(["llvm-readelf", "-SW", str(guard)], text=True, env=env)
    if any(token in sections for token in (".debug_", ".symtab", ".strtab")):
        raise SystemExit("guard still contains debug or full symbol-table sections after strip")

    shutil.copy2(OUT / "core.bin", COMP / "core.bin")
    shutil.copy2(OUT / "mlv2.req", COMP / "mlv2.req")
    shutil.copy2(guard, COMP / "guard")
    shutil.copy2(guard, OUT / "mlv2_guard_arm")

    report = {"inputs_sha256": hashes, "guard_aeabi_read_tp": "0x" + read_tp,
              "guard_stripped": True, "guard_unstripped_bytes": guard_unstripped_bytes,
              "outputs": {n: {"bytes": (COMP / n).stat().st_size, "sha256": sha(COMP / n)}
                          for n in ("core.bin", "mlv2.req", "guard")}}
    (OUT / "build_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
