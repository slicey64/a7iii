#!/usr/bin/env python3
"""Hash-pin the A7 III FW 4.04 internal canvas dirty/invalidation code windows."""

from __future__ import annotations

import hashlib
from pathlib import Path

LIBOBJ = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
EXPECTED_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"
REF_BASE = 0x062C0000
WINDOWS = {
    0x005F3BAC: "b1f1ff3f2de9f04385b0044604af0d46",
    0x005F3C8C: "f0b500f1480485b00646204600af0bf7",
    0x005F3EA6: "b0b50a4600af00f17c010446eff7affa",
    0x005F6762: "b0b5044600af09b1fff705ff20460ef7",
    0x005E1340: "80b500af1ef71ce510b1002380f82432",
    0x00611C32: "80b500af bde88040 01f03fbb 0000 90b5".replace(" ", ""),
    0x006132BC: "80b5012300af438480bdc06980b500af",
}


def main() -> None:
    data = LIBOBJ.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"FAIL libObj.so SHA-256 {digest}")
    for offset, expected_hex in WINDOWS.items():
        actual = data[offset:offset + 16]
        if actual.hex() != expected_hex:
            raise SystemExit(f"FAIL libObj.so +{offset:#x}: {actual.hex()} != {expected_hex}")
        print(
            f"PASS libObj.so +{offset:#x} codeVA={REF_BASE + offset:#010x} "
            f"thumb={REF_BASE + offset + 1:#010x} window={actual.hex(' ')}"
        )
    print(f"PASS SHA-256 {digest}")


if __name__ == "__main__":
    main()
