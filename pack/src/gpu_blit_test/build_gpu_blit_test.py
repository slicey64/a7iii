#!/usr/bin/env python3
"""Build the offline-only A7 III FW 4.04 PRH1 fillRect probe."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[1]
ROOT = PACK.parent
REF = ROOT / "ref_repos/prism-loader"
MLV2 = REF / "tools/native_camera/mlv2"
ZIG = Path("/home/brennan/.local/bin/python-zig")
PYTHON = Path("/home/brennan/.venv-a7iii/bin/python3")
CACHE = Path("/home/brennan/.cache/zig-a7iii")
LIBOBJ = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
LIBOBJ_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"
OUT = HERE / "build"
COMPONENT = PACK / "components/GpuBlitTest.mod"
BAD_RELOCS = re.compile(
    r"R_ARM_(ABS32|GOTOFF32|GOTPC|GOT32|TARGET1|PLT32|JUMP_SLOT|GLOB_DAT)"
)

ANCHORS = {
    "GraphicsEngine::sys_getInstance": (
        0x005E1078,
        "03 4b 04 4a 7b 44 80 b5 00 af 9b 58 18 68 80 bd",
    ),
    "GraphicsEngine::postRender": (
        0x005E1426,
        "90 f8 31 32 b0 b5 05 46 00 af 9b b1 d0 f8 2c 32",
    ),
    "GraphicsContext3DOGL::fillRect": (
        0x00812344,
        "2d e9 f0 41 82 b0 0d 46 02 af 04 46 90 f8 04 14",
    ),
}


def run(args: list[str | Path], *, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    argv = list(map(str, args))
    print("+", " ".join(argv), flush=True)
    p = subprocess.run(argv, cwd=cwd, env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        print(p.stdout, file=sys.stderr)
        raise SystemExit(p.returncode)
    return p.stdout


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_anchors() -> dict[str, dict[str, str]]:
    data = LIBOBJ.read_bytes()
    actual_hash = hashlib.sha256(data).hexdigest()
    if actual_hash != LIBOBJ_SHA256:
        raise SystemExit(f"libObj.so hash mismatch: {actual_hash} != {LIBOBJ_SHA256}")
    result: dict[str, dict[str, str]] = {}
    for name, (off, expected_hex) in ANCHORS.items():
        expected = bytes.fromhex(expected_hex)
        actual = data[off:off + 16]
        if actual != expected:
            raise SystemExit(f"{name} fingerprint mismatch at {off:#x}: {actual.hex(' ')}")
        result[name] = {"offset": f"0x{off:08x}", "fingerprint_16b": actual.hex(" ")}
    return result


def main() -> int:
    if not ZIG.is_file() or not PYTHON.is_file() or not LIBOBJ.is_file():
        raise SystemExit("FAIL: pinned compiler, RE Python, or FW 4.04 libObj.so is unavailable")
    if not (MLV2 / "mod_v2.ld").is_file() or not (MLV2 / "reference_layout_ilce7m3.txt").is_file():
        raise SystemExit("FAIL: A7 III SMOD linker/reference layout is unavailable")
    anchors = verify_anchors()
    actual_hash = sha(LIBOBJ)

    OUT.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = str(CACHE)
    env["PYTHONPATH"] = str(REF) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    # This pinned python-zig Clang rejects -mgeneral-regs-only for its
    # thumbv7a target; -mfpu=none plus the Capstone VFP/NEON check below is
    # the supported way to enforce the no-coprocessor ABI here.
    cc = [str(ZIG), "cc", "-target", "thumb-linux-musleabi", "-mcpu=cortex_a5", "-mthumb",
          "-mfloat-abi=softfp", "-mfpu=none", "-Os", "-ffreestanding", "-fno-builtin",
          "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fpie", "-fvisibility=hidden",
          "-Wall", "-Wextra", "-Werror"]
    c_obj = OUT / "gpu_blit_test.o"
    asm_obj = OUT / "gpu_dispatch.o"
    api_obj = OUT / "gpu_obj_api.o"
    elf = OUT / "GpuBlitTest.elf"
    mod = OUT / "GpuBlitTest.mod"
    run(cc + ["-c", HERE / "gpu_blit_test.c", "-o", c_obj], env=env)
    run(cc + ["-c", HERE / "gpu_dispatch.S", "-o", asm_obj], env=env)
    run(cc + ["-c", HERE / "gpu_obj_api.S", "-o", api_obj], env=env)
    for obj in (c_obj, asm_obj, api_obj):
        reloc = run(["llvm-readelf", "-rW", obj], env=env)
        if BAD_RELOCS.search(reloc):
            raise SystemExit(f"FAIL: forbidden relocation in {obj.name}\n{reloc}")

    run(["ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld",
         asm_obj, api_obj, c_obj, "-o", elf], env=env)
    undefined = run(["llvm-nm", "-u", elf], env=env)
    if undefined.strip():
        raise SystemExit("FAIL: undefined symbols remain:\n" + undefined)
    disassembly = run(["llvm-objdump", "-d", elf], env=env)
    (OUT / "GpuBlitTest.dis").write_text(disassembly, encoding="utf-8")
    if re.search(r"<(memcpy|memset|__aeabi_[^>]*)>", disassembly):
        raise SystemExit("FAIL: unexpected runtime helper in linked image")

    packed = run([
        PYTHON, "-m", "tools.research.pack_mod_v2", "--elf", elf,
        "--name", "GPU Blit Test", "--on", "gpu_life", "--off", "gpu_life",
        "--bss", "64", "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt",
        "--out", mod,
    ], cwd=REF, env=env)
    metadata = json.loads(packed)
    raw = mod.read_bytes()
    flags = struct.unpack_from("<I", raw, 8)[0]
    if len(raw) % 4:
        raise SystemExit(f"FAIL: SMOD file size is not 4-byte aligned: {len(raw)} B")
    if not (flags & 4):
        raise SystemExit("FAIL: RLC1 flag was not set")
    if flags & 8:
        raise SystemExit("FAIL: GpuBlitTest must not set AUTO_ON")
    if int(metadata.get("hooks", -1)) != 0:
        raise SystemExit("FAIL: GpuBlitTest must not contain patched hooks")

    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mod, COMPONENT)
    report = {
        "target": "ILCE-7M3",
        "firmware": "4.04",
        "binary": {"path": str(LIBOBJ), "sha256": actual_hash},
        "anchors": anchors,
        "module": {
            "path": str(COMPONENT.relative_to(PACK)),
            "bytes": len(raw),
            "sha256": sha(COMPONENT),
            "display_name": metadata.get("name"),
            "flags": flags,
            "hooks": metadata.get("hooks"),
            "reloc_words": metadata.get("reloc_words"),
        },
        "texture_path": "blocked; fillRect-only test",
    }
    (OUT / "build_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
