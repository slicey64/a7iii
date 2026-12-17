cat <<'EOF' > /tmp/k20b_yuv_probe_base.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"
FW="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
MOD="/home/brennan/a7iii-deep-analysis/research/deep_analysis/RouteFYuvProbe.mod"

"$PY" -I - "$FW" "$MOD" <<'PYEOF'
import struct, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path(sys.argv[1]).read_bytes()
mod = Path(sys.argv[2]).read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

def disasm_t(title, va, length):
    print(f"\n=== {title} (0x{va:08x}..0x{va+length:08x}) ===")
    for ins in md.disasm(fw[va - BASE : va - BASE + length], va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

disasm_t("1. Thunk destination 0x63d5e20a (from 0x63d5f031 -> 0x63d5f02c)", 0x63d5e20a, 0x90)
disasm_t("2. picture_info getter 0x63d5c0a0 (called @0x639f7396 in encode_picture_loop)", 0x63d5c0a0, 0x40)

print(f"\n=== 3. RouteFYuvProbe.mod ({len(mod)} bytes) around 0x0f80..0x1078 ===")
for off in range(0x0f80, min(len(mod), 0x1078), 0x40):
    print(f"  -- mod+0x{off:04x} (as VA 0x{0x64696380+off:08x}) --")
    for ins in md.disasm(mod[off : off + 0x40], 0x64696380 + off):
        print(f"    0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
EOF
EOF
chmod +x /tmp/k20b_yuv_probe_base.sh
/tmp/k20b_yuv_probe_base.sh
