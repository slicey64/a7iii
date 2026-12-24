#!/usr/bin/env python3
"""Verify A7 III FW 4.04 GRM bitmap API symbols and exact 16-byte windows."""

from __future__ import annotations

import hashlib
from pathlib import Path

from elftools.elf.elffile import ELFFile

LIBOBJ = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
EXPECTED_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"
SYMBOLS = {
    "GRM_bitmapWriteLockBits": (0x0064F9F9, 0x10, "80b500af1af006f9bde88040fff774be"),
    "GRM_bitmapWriteUnlockBits": (0x0064FA09, 0x10, "80b500af1af016f9bde88040fff76cbe"),
    "GRM_bitmapGetRowPixelCount": (0x0064FB23, 0x10, "80b500af1af085fabde88040fff7dfbd"),
}


def main() -> None:
    data = LIBOBJ.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"FAIL libObj.so SHA-256 {digest}")

    with LIBOBJ.open("rb") as stream:
        elf = ELFFile(stream)
        dynsym = elf.get_section_by_name(".dynsym")
        if dynsym is None:
            raise SystemExit("FAIL .dynsym missing")
        exported = {symbol.name: symbol for symbol in dynsym.iter_symbols()}
        for name, (thumb_value, size, expected_hex) in SYMBOLS.items():
            symbol = exported.get(name)
            code_offset = thumb_value & ~1
            if symbol is None:
                raise SystemExit(f"FAIL {name}: dynamic symbol missing")
            if int(symbol["st_value"]) != thumb_value or int(symbol["st_size"]) != size:
                raise SystemExit(
                    f"FAIL {name}: dynsym value/size "
                    f"{int(symbol['st_value']):#x}/{int(symbol['st_size']):#x}"
                )
            actual = data[code_offset:code_offset + 16]
            if actual.hex() != expected_hex:
                raise SystemExit(f"FAIL {name} bytes: {actual.hex()} != {expected_hex}")
            print(
                f"PASS {name} code=+{code_offset:#x} thumb=+{thumb_value:#x} "
                f"size={size:#x} bytes={actual.hex(' ')}"
            )
    print(f"PASS SHA-256 {digest}")


if __name__ == "__main__":
    main()
