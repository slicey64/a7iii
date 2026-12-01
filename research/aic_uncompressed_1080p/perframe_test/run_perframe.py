#!/usr/bin/env python3
"""RAM-only launcher for perframe: saic_fix + force the two per-frame AIC cfg writers to mode 6.

    python run_perframe.py apply [--dry-run | --go --firmware-shown 4.04]
    python run_perframe.py putback --go --firmware-shown 4.04

26 blocks = saic_fix's 22 + 4 bytes that change ONLY the AIC mode constant (4->6) in the two
per-frame writers FUN_63957D50 / FUN_63957FCC, so they stop re-stamping AIC mode 4 on the
encoder units every buffer. Everything else (fmt, stride, zero-stores, the register passed to
FUN_63cc94f4) is byte-identical to stock. Apply right before recording; put back / battery
pull after. Do not stack on hd_comp0/saic_fix/d422 - put those back first.
Set M3OG_K2 to the K2_open_gate folder whose m3og.py carries the transport.
"""

import hashlib
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def _real_home():
    """Path.home() is root's home under sudo, so fall back to the invoking user's."""
    user = os.environ.get("SUDO_USER")
    if user:
        try:
            import pwd
            return Path(pwd.getpwnam(user).pw_dir)
        except Exception:
            pass
    return Path.home()


CANDIDATES = [
    Path(os.environ["M3OG_K2"]) if os.environ.get("M3OG_K2") else None,
    _real_home() / "a7iii testing/windows/tools/camera_tests/K2_open_gate",
    Path(r"D:\a7iii testing\windows\tools\camera_tests\K2_open_gate"),
    ROOT / "experiments/a7iii-sensor-timing-tested/windows/tools/camera_tests/K2_open_gate",
]
K2_DIR = next((c for c in CANDIDATES if c and (c / "m3og.py").is_file()), None)
if K2_DIR is None:
    raise SystemExit("Could not find a K2_open_gate folder with m3og.py; set M3OG_K2")

APPLY_PATH = HERE / "libJit_perframe_apply.so"
APPLY_SHA = "340972dab31ab1bfe1c6fdc82ca83bea0b39920d2d6d52b6225cefef7b0d10a0"

PUTBACK_PATH = HERE / "libJit_perframe_putback.so"
PUTBACK_SHA = "caa6e798b2598640474dba02bff89cfdd77fea638c8b17369d842ff247f6f7fa"

for p, expected in [(APPLY_PATH, APPLY_SHA), (PUTBACK_PATH, PUTBACK_SHA)]:
    actual = hashlib.sha256(p.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"Refusing to run: {p.name} SHA-256 mismatch ({actual} != {expected})")

sys.path.insert(0, str(K2_DIR))
import m3og  # noqa: E402

m3og.HELPER = HERE
m3og.TEST = "PERFRAME"
m3og.STEPS = {
    "test2": (
        APPLY_PATH.name,
        APPLY_SHA,
        True,
        "saic_fix + per-frame AIC writers forced to mode 6 (encoder units stay uncompressed every buffer)",
    ),
    "putback": (
        PUTBACK_PATH.name,
        PUTBACK_SHA,
        True,
        "restore stock 4.04 bytes for every block this test writes",
    ),
}
m3og.PINNED = {APPLY_SHA, PUTBACK_SHA}

if __name__ == "__main__":
    sys.argv = [sys.argv[0]] + ["test2" if a == "apply" else a for a in sys.argv[1:]]
    m3og.main()
