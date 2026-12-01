#!/usr/bin/env python3
"""RAM-only, READ-ONLY launcher for the AIC port-register snapshot (m3port_dump MODE_ARM=2).

    python run_port_dump.py snap --dry-run
    python run_port_dump.py snap --go --firmware-shown 4.04

Opens /dev/mem O_RDONLY and dumps the port shadow tables, McAvcYcData, and the four per-unit
port-record tables (0x64365580 / 0x64365f40 / 0x643672c0 / 0x64366900) where 0x63d54140 copies
every AIC cfg it programs (+4 mode, +5 fmt, +0xa u12, +0xc stride). The encoder-feeding AIC units
are 0x52-0x57 / 0x78-0x7d. Nothing is ever written to /dev/mem. Source: second analyst's
port_reg_dump tool, rebuilt here with ziglang 0.13.0 (SHA pinned below).

Intended use: run it IMMEDIATELY after a recording, WITHOUT a power cycle, so the DRAM records
still hold the last recorded frame's cfg (m3og note: the imaging pipeline stops when USB starts,
so the dump holds the last frame's state).
Set M3OG_K2 to the K2_open_gate folder whose m3og.py carries the transport.
"""
import hashlib, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def _real_home():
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
]
K2_DIR = next((c for c in CANDIDATES if c and (c / "m3og.py").is_file()), None)
if K2_DIR is None:
    raise SystemExit("Could not find a K2_open_gate folder with m3og.py; set M3OG_K2")

SNAP_PATH = HERE / "libJit_port_dump_snap.so"
SNAP_SHA = "8c22cae7a147b24e00bfd3f8083d3de8b2d624fd05ef0584b980fc1722675658"
actual = hashlib.sha256(SNAP_PATH.read_bytes()).hexdigest()
if actual != SNAP_SHA:
    raise SystemExit(f"Refusing to run: {SNAP_PATH.name} SHA-256 mismatch ({actual} != {SNAP_SHA})")

sys.path.insert(0, str(K2_DIR))
import m3og  # noqa: E402

m3og.HELPER = HERE
m3og.TEST = "PORT_DUMP"
m3og.STEPS = {
    "snap": (
        SNAP_PATH.name,
        SNAP_SHA,
        False,   # read-only: no YES prompt, no write-guard confirmation
        "READ-ONLY AIC port-register snapshot (port shadow, McAvcYcData, per-unit records 0x52-0x57/0x78-0x7d)",
    ),
}
m3og.PINNED = {SNAP_SHA}

if __name__ == "__main__":
    m3og.main()
