#!/usr/bin/env python3
"""Check the offline MLV2 TAR member set against the active components tree."""

from __future__ import annotations

from pathlib import Path
import hashlib
import os
import tarfile

REPO = Path(os.environ.get("A7III_PACK_DIR", Path(__file__).resolve().parents[5] / "pack"))
COMPONENTS = REPO / "components"
TAR_PATH = REPO / "MLV2.TAR"
ARCHIVED_FIX3E_SHA256 = "6ab44bcb6a09f7d8a20c7ab18438250e3dad5e4373ac233a22c9fa3fdae90ada"


def main() -> int:
    active_mods = sorted(p.name for p in COMPONENTS.glob("*.mod"))
    if len(active_mods) > 16:
        raise SystemExit(f"active .mod count exceeds core.bin cap: {len(active_mods)}")
    if len(active_mods) != 16:
        raise SystemExit(f"expected 16 active modules for this pack: got {len(active_mods)}")
    required = {
        "WallB1SpicaParamDump.mod", "WallB1Spica2048Fix.mod",
        "WallB1Shrink2048MinusH1.mod", "RouteFYuvProbe.mod",
    }
    if not required <= set(active_mods):
        raise SystemExit(f"required active modules missing: {sorted(required-set(active_mods))}")
    archived = REPO / "components_archive" / "WallB1Spica2048Fix3e00.mod"
    archived_sha = hashlib.sha256(archived.read_bytes()).hexdigest()
    if archived_sha != ARCHIVED_FIX3E_SHA256:
        raise SystemExit(f"archived Fix3e00 hash changed: {archived_sha}")
    expected = {"guard", "mlv2.req", "core.bin", *active_mods}
    with tarfile.open(TAR_PATH, "r:") as tf:
        members = [m for m in tf.getmembers() if m.isfile()]
        names = {m.name for m in members}
        if names != expected or len(members) != 19:
            raise SystemExit(
                f"TAR member set/count mismatch: {len(members)} members, "
                f"missing={sorted(expected-names)}, extra={sorted(names-expected)}"
            )
        mismatches = []
        for member in members:
            packed = tf.extractfile(member)
            if packed is None:
                mismatches.append((member.name, "unreadable"))
                continue
            source = COMPONENTS / member.name
            if not source.is_file() or packed.read() != source.read_bytes():
                mismatches.append((member.name, "bytes differ or source missing"))
    if mismatches:
        raise SystemExit(f"TAR-vs-components mismatches: {mismatches!r}")
    print(f"TAR check PASS: {len(active_mods)} active .mod files, 19 members, 0 byte mismatches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
