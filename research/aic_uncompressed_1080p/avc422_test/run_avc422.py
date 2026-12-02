#!/usr/bin/env python3
"""RAM-only launcher: ENCODER-ONLY 1080p 50M avc422 (High 4:2:2 10-bit).

Patches ONLY the six 1080p 50M encoder rows (avc_start + create_ch for 24/25/30p). The producer,
YC mode table, VFX and SAIC are left STOCK (comp=1 / AIC compressed), so the encoder decodes the
AIC data exactly as it does for the known-clean 4K avc422 clip C0136. Expected result: a CLEAN
H.264 High 4:2:2 10-bit 1080p picture (4:2:0-origin chroma upsampled to 4:2:2, 8-bit source
tonality). This is NOT uncompressed and does NOT touch the comp=0 stripe path.

    python run_avc422.py apply   [--dry-run | --go --firmware-shown 4.04]
    python run_avc422.py putback --go --firmware-shown 4.04

Do not stack on hd_comp0/d422/saic_fix/perframe — put those back first. Apply, record, putback.
"""
import hashlib, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent

def _real_home():
    u = os.environ.get("SUDO_USER")
    if u:
        try:
            import pwd; return Path(pwd.getpwnam(u).pw_dir)
        except Exception: pass
    return Path.home()

CANDIDATES = [
    Path(os.environ["M3OG_K2"]) if os.environ.get("M3OG_K2") else None,
    _real_home() / "a7iii testing/windows/tools/camera_tests/K2_open_gate",
]
K2_DIR = next((c for c in CANDIDATES if c and (c / "m3og.py").is_file()), None)
if K2_DIR is None:
    raise SystemExit("Could not find a K2_open_gate folder with m3og.py; set M3OG_K2")

APPLY_PATH = HERE / "libJit_avc422_apply.so"
APPLY_SHA = "bd056454999951296a13c0e92eed249c9d6e82996fc98ebe8339961137c28a52"
PUTBACK_PATH = HERE / "libJit_avc422_putback.so"
PUTBACK_SHA = "ab6b191e327a97b5af9b69b793c1e9298cc9a27940fcde7f59c734674aaa407b"
for p, exp in [(APPLY_PATH, APPLY_SHA), (PUTBACK_PATH, PUTBACK_SHA)]:
    act = hashlib.sha256(p.read_bytes()).hexdigest()
    if act != exp:
        raise SystemExit(f"Refusing to run: {p.name} SHA-256 mismatch ({act} != {exp})")

sys.path.insert(0, str(K2_DIR))
import m3og  # noqa: E402
m3og.HELPER = HERE
m3og.TEST = "AVC422"
m3og.STEPS = {
    "test2":   (APPLY_PATH.name,   APPLY_SHA,   True, "encoder-only 1080p 50M avc422 High 4:2:2 10-bit (producer left stock/comp=1)"),
    "putback": (PUTBACK_PATH.name, PUTBACK_SHA, True, "restore stock 4.04 encoder rows in RAM"),
}
m3og.PINNED = {APPLY_SHA, PUTBACK_SHA}
if __name__ == "__main__":
    sys.argv = [sys.argv[0]] + ["test2" if a == "apply" else a for a in sys.argv[1:]]
    m3og.main()
