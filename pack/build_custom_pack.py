#!/usr/bin/env python3
"""
Deterministic builder for the custom Sony A7 III (ILCE-7M3 FW 4.04) USB-to-RAM Mods Pack.

What it does:
  1. Validates the explicitly included SMOD v2 test modules (magic, version, fnv1a_32, RLC1 trailer).
  2. Packs components/{guard, mlv2.req, core.bin} and the test allowlist into USTAR MLV2.TAR.
  3. Patches the single 64-char ASCII SHA-256 digest inside components/template_libJit.so -> libJit.so
     and verifies that ONLY those 64 bytes differ (zero code/offset changes).
  4. Updates manifest.json and PINNED_FILES in run_a7m3_ram_test.py.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import struct
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMP = ROOT / "components"
ORIG_TAR_SHA256 = "82b2264d9adc1a7ab8067df938d89836654e7b97ac408c509ff1d4f2d9aa48fe"

CORE_ORDER = [
    ("guard", 0o755),
    ("mlv2.req", 0o644),
    ("core.bin", 0o644),
]

# Only these diagnostic/testing modules are staged. Other component .mod files
# remain on disk and are deliberately excluded from MLV2.TAR.
INCLUDED_MODS = [
    "RouteFStage3B1b.mod",
    "RouteFStage3B2.mod",
    "RouteFYuvProbe.mod",
    "WallB1ErrTrace.mod",
    "WallB1RcvVTableProbe.mod",
    "WallB1Port6StatusProbe.mod",
    "WallB1Shrink2048MinusH1.mod",
    "QuickMenu.mod",
    "ModsUIGpu.mod",
]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fnv1a_32(data: bytes) -> int:
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def verify_smod_v2(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise ValueError(f"{path.name}: too small ({len(raw)} B)")
    if len(raw) % 4:
        raise ValueError(f"{path.name}: file length is not 4-byte aligned ({len(raw)} B)")
    magic, ver, flags, name_b, code_sz, fnv, bss_sz, on_off, off_off, hook_cnt = struct.unpack_from(
        "<III32sIIIIII", raw, 0
    )
    if magic != 0x444F4D53 or ver != 2:
        raise ValueError(f"{path.name}: bad SMODv2 header (magic={magic:#x}, ver={ver})")
    if hook_cnt > 8:
        raise ValueError(f"{path.name}: hook_count {hook_cnt} > 8")
    code_start = 68 + hook_cnt * 40
    code_end = code_start + code_sz
    if code_end > len(raw):
        raise ValueError(f"{path.name}: truncated code ({code_end} > {len(raw)})")
    if code_sz == 0 or code_sz % 4:
        raise ValueError(f"{path.name}: code size must be non-zero and 4-byte aligned")
    calc_fnv = fnv1a_32(raw[code_start:code_end])
    if calc_fnv != fnv:
        raise ValueError(f"{path.name}: fnv1a_32 mismatch (hdr={fnv:#x}, calc={calc_fnv:#x})")

    # Validate RLC1 trailer if SMOD_V2_FLAG_RELOC (bit 2) is set
    if flags & 4:
        if raw[code_end : code_end + 4] != b"RLC1":
            raise ValueError(f"{path.name}: missing RLC1 magic at {code_end:#x}")
        if code_end + 8 > len(raw):
            raise ValueError(f"{path.name}: truncated RLC1 header")
        _rmagic, nlib, nrel = struct.unpack_from("<IHH", raw, code_end)
        rlc_body_len = 8 + nlib * 32 + nrel * 4
        rlc_end = code_end + rlc_body_len + 4
        if rlc_end > len(raw):
            raise ValueError(f"{path.name}: truncated RLC1 body ({rlc_end} > {len(raw)})")
        for i in range(nlib):
            ref_lo, ref_hi, lib_name = struct.unpack_from("<II24s", raw, code_end + 8 + i * 32)
            if ref_lo >= ref_hi or not lib_name.split(b"\x00", 1)[0]:
                raise ValueError(f"{path.name}: invalid RLC1 library range {i}")
        rel_off = code_end + 8 + nlib * 32
        for i in range(nrel):
            rel = struct.unpack_from("<I", raw, rel_off + i * 4)[0]
            if (rel >> 24) >= nlib or (rel & 0x00FFFFFF) >= code_sz:
                raise ValueError(f"{path.name}: invalid RLC1 relocation {i} ({rel:#x})")
        rlc_fnv = struct.unpack_from("<I", raw, code_end + rlc_body_len)[0]
        calc_rlc_fnv = fnv1a_32(raw[code_end : code_end + rlc_body_len])
        if calc_rlc_fnv != rlc_fnv:
            raise ValueError(f"{path.name}: RLC1 fnv mismatch (hdr={rlc_fnv:#x}, calc={calc_rlc_fnv:#x})")

    display_name = name_b.split(b"\x00", 1)[0].decode("ascii")
    return {
        "file": path.name,
        "display_name": display_name,
        "bytes": len(raw),
        "flags": flags,
        "hooks": hook_cnt,
        "fnv1a_32": f"0x{fnv:08x}",
        "sha256": sha256_hex(raw),
    }


def pack_ustar(entries: list[tuple[str, bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for name, data, mode in entries:
            if "/" in name or name.startswith("."):
                raise ValueError(f"Disallowed tar member name: {name!r}")
            ti = tarfile.TarInfo(name=name)
            ti.size = len(data)
            ti.mode = mode
            ti.uid = 0
            ti.gid = 0
            ti.mtime = 0
            ti.uname = "root"
            ti.gname = "root"
            ti.type = tarfile.REGTYPE
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def main() -> int:
    # 1. Gather core files and the explicit test-module allowlist.
    entries: list[tuple[str, bytes, int]] = []
    for name, mode in CORE_ORDER:
        p = COMP / name
        if not p.is_file():
            raise FileNotFoundError(f"Missing core file: {p}")
        entries.append((name, p.read_bytes(), mode))

    ordered_mods = [COMP / name for name in INCLUDED_MODS]
    missing_mods = [p.name for p in ordered_mods if not p.is_file()]
    if missing_mods:
        raise FileNotFoundError(f"Missing included test module(s): {missing_mods}")

    mod_infos: list[dict[str, object]] = []
    for mp in ordered_mods:
        info = verify_smod_v2(mp)
        mod_infos.append(info)
        entries.append((mp.name, mp.read_bytes(), 0o644))

    # 2. Pack MLV2.TAR (strict USTAR)
    tar_bytes = pack_ustar(entries)
    tar_sha = sha256_hex(tar_bytes)
    (ROOT / "MLV2.TAR").write_bytes(tar_bytes)

    # 3. Patch 64-char ASCII SHA-256 inside template_libJit.so -> libJit.so
    tpl_lj = (COMP / "template_libJit.so").read_bytes()
    old_b = ORIG_TAR_SHA256.encode("ascii")
    new_b = tar_sha.encode("ascii")
    assert len(old_b) == 64 and len(new_b) == 64
    cnt = tpl_lj.count(old_b)
    if cnt != 1:
        raise RuntimeError(f"Expected exactly 1 occurrence of original digest in template_libJit.so, found {cnt}")
    new_lj = tpl_lj.replace(old_b, new_b, 1)
    assert len(new_lj) == len(tpl_lj)
    digest_off = tpl_lj.find(old_b)
    diffs = [i for i in range(len(tpl_lj)) if tpl_lj[i] != new_lj[i]]
    assert all(digest_off <= i < digest_off + 64 for i in diffs), "libJit.so changed outside the 64-byte digest field"
    assert tpl_lj[:digest_off] == new_lj[:digest_off]
    assert tpl_lj[digest_off + 64:] == new_lj[digest_off + 64:]
    (ROOT / "libJit.so").write_bytes(new_lj)
    lj_sha = sha256_hex(new_lj)

    # Also keep components/mlv2_ram_launch.sh in sync with the new digest
    sh_path = COMP / "mlv2_ram_launch.sh"
    if sh_path.is_file():
        sh_txt = sh_path.read_text(encoding="ascii")
        sh_txt_new = re.sub(r"(?m)^set -- [0-9a-f]{64}$", f"set -- {tar_sha}", sh_txt, count=1)
        sh_path.write_text(sh_txt_new, encoding="ascii")

    # 4. Write manifest.json
    manifest_files: dict[str, dict[str, object]] = {
        "MLV2.TAR": {"bytes": len(tar_bytes), "sha256": tar_sha},
        "libJit.so": {"bytes": len(new_lj), "sha256": lj_sha},
    }
    for info in mod_infos:
        manifest_files[str(info["file"])] = {
            "display_name": info["display_name"],
            "bytes": info["bytes"],
            "sha256": info["sha256"],
        }
    manifest = {
        "target": "ILCE-7M3",
        "firmware": "4.04",
        "version": "v3-usb-ram-custom",
        "files": manifest_files,
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # 5. Update PINNED_FILES inside run_a7m3_ram_test.py
    runner_path = ROOT / "run_a7m3_ram_test.py"
    runner_txt = runner_path.read_text(encoding="utf-8")
    pinned_block = (
        "PINNED_FILES = {\n"
        '    "MLV2.TAR": (\n'
        f"        {len(tar_bytes)},\n"
        f'        "{tar_sha}",\n'
        "    ),\n"
        '    "libJit.so": (\n'
        f"        {len(new_lj)},\n"
        f'        "{lj_sha}",\n'
        "    ),\n"
        "}"
    )
    runner_new, nsub = re.subn(r"PINNED_FILES = \{.*?\n\}", pinned_block, runner_txt, count=1, flags=re.S)
    if nsub != 1:
        raise RuntimeError("Failed to update PINNED_FILES in run_a7m3_ram_test.py")
    runner_path.write_text(runner_new, encoding="utf-8")

    print("=== Custom A7 III (4.04) Mods Pack Built & Verified ===")
    print(f"  MLV2.TAR : {len(tar_bytes)} B  sha256={tar_sha}")
    print(f"  libJit.so: {len(new_lj)} B  sha256={lj_sha} (diff={len(diffs)} bytes, digest-only)")
    print("  Mods included (displayed alphabetically in Tab 7 'Mods'):")
    for info in sorted(mod_infos, key=lambda x: str(x["display_name"])):
        print(f"    - {info['display_name']!r:18s} ({info['file']}, {info['bytes']} B, fnv={info['fnv1a_32']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
