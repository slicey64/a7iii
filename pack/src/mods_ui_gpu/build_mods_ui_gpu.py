#!/usr/bin/env python3
"""Build and stage the A7 III FW 4.04 double-buffered fillRect ModsUI module."""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import struct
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
COMPONENT = PACK / "components/ModsUIGpu.mod"
HOOK = 0x06B43C7C
HOOK_OFF = 0x00883C7C
HOOK_BYTES = bytes.fromhex("b0b584b00d4604af1446096a")
BAD_RELOCS = re.compile(r"R_ARM_(ABS32|GOTOFF32|GOTPC|GOT32|TARGET1|PLT32|JUMP_SLOT|GLOB_DAT)")
ANCHORS = {
    "GraphicsEngine::sys_getInstance": (0x005E1078, "03 4b 04 4a 7b 44 80 b5 00 af 9b 58 18 68 80 bd"),
    "GraphicsEngine::postRender": (0x005E1426, "90 f8 31 32 b0 b5 05 46 00 af 9b b1 d0 f8 2c 32"),
    "ux_get_canvas": (0x0060DFB0, "02 48 80 b5 78 44 00 68 00 af 80 bd dc 53 ce 00"),
    "ux_begin_scene": (0x006120E8, "90 b5 83 b0 04 46 00 af fb f7 5e ff 5c b1 22 78"),
    "ux_end_scene": (0x0061211E, "80 b5 00 af fb f7 45 ff 03 68 5b 69 98 47 80 bd"),
    "GraphicsContext3DOGL::fillRect": (0x00812344, "2d e9 f0 41 82 b0 0d 46 02 af 04 46 90 f8 04 14"),
}


def run(args: list[str | Path], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    argv = list(map(str, args))
    print("+", " ".join(argv), flush=True)
    p = subprocess.run(argv, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    if p.returncode:
        print(p.stdout, file=sys.stderr)
        raise SystemExit(p.returncode)
    return p.stdout


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    expected = {
        "viewUnified2.so": "f561a1e5fa0d10d55727dd4a10ced97c9613b698a40b489ff9317634485e5129",
        "libObj.so": "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23",
        "libtestcmd.so": "2f90a95259cc5320efe064fb2bd4e0bdd6ddfd185a023d57f7a37373c9db47d2",
        "im.elf": "de26c4b208d9d4524a0d0e76474b626ddd5902a868c2b271d19ec1c7caffdbe5",
    }
    paths = {"viewUnified2.so": LIBDIR / "viewUnified2.so", "libObj.so": LIBDIR / "libObj.so",
             "libtestcmd.so": LIBDIR / "libtestcmd.so",
             "im.elf": Path("/home/brennan/a7iii/nflasha15_ext/bin/im.elf")}
    input_sha = {name: sha(path) for name, path in paths.items()}
    for name, digest in input_sha.items():
        if digest != expected[name]:
            raise SystemExit(f"pinned input mismatch: {name}: {digest} != {expected[name]}")
    libobj = paths["libObj.so"].read_bytes()
    fingerprints: dict[str, dict[str, str]] = {}
    for name, (off, expected_hex) in ANCHORS.items():
        actual = libobj[off:off + 16]
        if actual != bytes.fromhex(expected_hex):
            raise SystemExit(f"{name} fingerprint mismatch at +{off:#x}: {actual.hex(' ')}")
        fingerprints[name] = {"offset": f"0x{off:08x}", "fingerprint_16b": actual.hex(" ")}
    if libobj[HOOK_OFF:HOOK_OFF + len(HOOK_BYTES)] != HOOK_BYTES or libobj.count(HOOK_BYTES) != 1:
        raise SystemExit("SendAttachEvent prologue is not the unique A7 III FW 4.04 match")
    hook_fp = libobj[HOOK_OFF:HOOK_OFF + 16].hex(" ")

    sys.path.insert(0, str(REF))
    from tools.native_camera.mlv2.ilce7m3_layout import from_dir
    layout_result = from_dir(LIBDIR)

    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = str(CACHE)
    env["PYTHONPATH"] = str(REF) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    OUT.mkdir(parents=True, exist_ok=True)
    run([PYTHON, HERE / "gen_rle_font.py", OUT / "modsui_rle_font.h"], env=env)
    # python-zig rejects -mgeneral-regs-only for ARM/Thumb. -mfpu=none is paired
    # with a bounded Capstone scan in the verifier for zero VFP/NEON instructions.
    cc = [ZIG, "cc", "-target", "thumb-linux-musleabi", "-mcpu=cortex_a5", "-mthumb",
          "-mfloat-abi=softfp", "-mfpu=none", "-Os", "-ffreestanding", "-fno-builtin",
          "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fpie", "-fvisibility=hidden",
          "-Wall", "-Wextra", "-Werror", "-I", OUT]
    objects = [("mods_ui_gpu.c", OUT / "mods_ui_gpu.o"),
               ("mods_ui_gpu_trampoline.S", OUT / "mods_ui_gpu_trampoline.o"),
               ("gpu_obj_api.S", OUT / "gpu_obj_api.o"),
               ("prh_dispatcher.S", OUT / "prh_dispatcher.o")]
    for source, obj in objects:
        run([*cc, "-c", HERE / source, "-o", obj], env=env)
        reloc = run(["llvm-readelf", "-rW", obj], env=env)
        if BAD_RELOCS.search(reloc):
            raise SystemExit(f"forbidden ARM relocation in {obj.name}:\n{reloc}")

    elf = OUT / "ModsUIGpu.elf"
    run(["ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld",
         OUT / "mods_ui_gpu_trampoline.o", OUT / "gpu_obj_api.o", OUT / "prh_dispatcher.o", OUT / "mods_ui_gpu.o", "-o", elf], env=env)
    undefined = run(["llvm-nm", "-u", elf], env=env)
    if undefined.strip():
        raise SystemExit("unexpected undefined symbols:\n" + undefined)
    dis = run(["llvm-objdump", "-d", elf], env=env)
    (OUT / "ModsUIGpu.dis").write_text(dis, encoding="utf-8")
    if re.search(r"<(memcpy|memset|__aeabi_[^>]*)>", dis):
        raise SystemExit("unexpected runtime helper in ModsUIGpu.elf")
    if "/dev/stream" in (HERE / "mods_ui_gpu.c").read_text(encoding="utf-8"):
        raise SystemExit("GPU UI source must not reference /dev/stream")

    mod = OUT / "ModsUIGpu.mod"
    packed = run([PYTHON, "-m", "tools.research.pack_mod_v2", "--elf", elf,
                  "--name", "Mods UI GPU", "--on", "mui_life", "--off", "mui_life",
                  "--bss", "2048", "--hook", f"{HOOK:#x}:{HOOK_BYTES.hex()}:mui_send_hook",
                  "--no-reloc", "0x06000001", "--no-reloc", "0x06000081",
                  "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt",
                  "--data-symbol", "mf24_rle_meta", "--data-symbol", "mf24_rle_off",
                  "--data-symbol", "mf24_rle_count", "--data-symbol", "mf24_rle_spans",
                  "--data-symbol", "mf19_rle_meta", "--data-symbol", "mf19_rle_off",
                  "--data-symbol", "mf19_rle_count", "--data-symbol", "mf19_rle_spans",
                  "--out", mod], cwd=REF, env=env)
    metadata = json.loads(packed)
    raw = mod.read_bytes()
    flags = struct.unpack_from("<I", raw, 8)[0]
    if len(raw) % 4:
        raise SystemExit(f"SMOD size is not four-byte aligned ({len(raw)} B)")
    if not flags & 4 or flags & 8:
        raise SystemExit(f"ModsUIGpu must set RLC1 and leave AUTO_ON clear (flags={flags:#x})")
    if int(metadata.get("hooks", -1)) != 1:
        raise SystemExit(f"expected exactly one SendAttachEvent hook: {metadata.get('hooks')}")

    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mod, COMPONENT)
    report = {
        "target": "ILCE-7M3 FW 4.04",
        "binary": {"path": str(paths["libObj.so"]), "sha256": input_sha["libObj.so"]},
        "fingerprints": fingerprints,
        "input_sha256": input_sha,
        "send_attach_hook": {"offset": "0x00883c7c", "runtime_va": "0x06b43c7c",
                             "resume_thumb": "0x06b43c89", "fingerprint_16b": hook_fp,
                             "unique_12b_match_count": libobj.count(HOOK_BYTES)},
        "layout_verification": {"status": "PASS", "checks": sorted(layout_result.keys())},
        "module": {"path": str(COMPONENT.relative_to(PACK)), "bytes": len(raw),
                   "sha256": sha(COMPONENT), "flags": flags, "hooks": 1,
                   "display_name": metadata.get("name"), "reloc_words": metadata.get("reloc_words")},
    }
    (OUT / "build_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
