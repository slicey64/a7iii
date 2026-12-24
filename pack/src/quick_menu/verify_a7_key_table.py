#!/usr/bin/env python3
"""Verify selected ILCE-7M3 FW 4.04 local-key/event-base table entries."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

VIEW_UNIFIED2 = Path("/home/brennan/a7iii/nflasha15_ext/lib/viewUnified2.so")
EXPECTED_SHA256 = "f561a1e5fa0d10d55727dd4a10ced97c9613b698a40b489ff9317634485e5129"
REF_BASE = 0x1436C000
TABLE_FILE_OFFSET = 0xA1C9E8
TABLE_VMA = 0xA289E8  # second PT_LOAD has VMA - file offset = 0xc000
ROW_SIZE = 12
SENTINEL = 0x7FFFFFFE

# Exact binary rows: (file offset, local code, event base).
EXPECTED_ROWS = (
    (0xA1C9E8, 0x00000066, 0x150102E0),
    (0xA1C9F4, 0x00000066, 0x150103A0),
    (0xA1CA00, 0x000070E7, 0x150103B0),
    (0xA1CA0C, 0x000070EC, 0x150103E0),
    (0xA1CA3C, 0x000001F8, 0x15010100),
    (0xA1CAB4, 0x0A000018, 0x15010100),
    (0xA1CAD8, 0x0A000014, 0x15010140),
)


def main() -> None:
    data = VIEW_UNIFIED2.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"FAIL viewUnified2.so SHA-256 {digest}")
    if TABLE_VMA - TABLE_FILE_OFFSET != 0xC000:
        raise SystemExit("FAIL ELF PT_LOAD translation constant")
    for file_offset, want_local, want_base in EXPECTED_ROWS:
        local, event_base, sentinel = struct.unpack_from("<III", data, file_offset)
        if (local, event_base, sentinel) != (want_local, want_base, SENTINEL):
            raise SystemExit(
                f"FAIL file+{file_offset:#x}: got {local:#x}/{event_base:#x}/{sentinel:#x}"
            )
        vma = TABLE_VMA + (file_offset - TABLE_FILE_OFFSET)
        print(
            f"PASS file+{file_offset:#x} VMA+{vma:#x} runtime={REF_BASE + vma:#x} "
            f"local={local:#x} event_base={event_base:#x} sentinel={sentinel:#x}"
        )
    print(f"PASS SHA-256 {digest}")


if __name__ == "__main__":
    main()
