cat <<'EOF' > /tmp/k15c_vcd_and_tables.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"
AVCAM="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
VCD="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== 1. vcd_firmware.bin ENCODER / GEOMETRY / ASSERT STRINGS ===")
strs = [s.decode("ascii", "ignore") for s in re.findall(rb"[ -~]{6,}", vcd)]
keep_re = re.compile(
    r"(height|width|hsize|vsize|2160|3840|2304|4096|1080|1920|mb_|_mb|macro|"
    r"pic_size|picsize|frame_size|framesize|crop|valid|canvas|stride|"
    r"create_?ch|enc_?start|venc|avc|h264|level|profile|max_?h|max_?w|max_?pic|"
    r"resolution|res_|size_?x|size_?y|in_?h|in_?w|out_?h|out_?w)",
    re.I,
)
noise_re = re.compile(r"(%\s*\(0x40U\)|BasicQueue|elem_size|getParamSize|getSendSize|mqb\[|SplMgrName)", re.I)
hits = [s for s in strs if keep_re.search(s) and not noise_re.search(s)]
seen = []
for s in hits:
    if s not in seen:
        seen.append(s)
print(f"unique_matched_strings={len(seen)} (printing up to 140):")
for s in seen[:140]:
    print(f"  {s[:140]}")

print("\n=== 2. config_start_param_avc (st=4 rows 0..5 @ 0x63e34054, stride 0x64) ===")
for row in range(6):
    va = 0x63e34054 + row * 0x64
    off = va - BASE
    words = struct.unpack_from("<25I", fw, off)
    print(f"row {row} @ 0x{va:08x}:")
    for i in range(0, 25, 5):
        chunk = " ".join(f"+{((i+j)*4):02x}={words[i+j]:08x}" for j in range(min(5, 25 - i)))
        print(f"  {chunk}")

print("\n=== 3. create_ch (st=4 rows 0..5 @ 0x63e389d8, stride 0x28) ===")
for row in range(6):
    va = 0x63e389d8 + row * 0x28
    off = va - BASE
    words = struct.unpack_from("<10I", fw, off)
    w0 = " ".join(f"+{j*4:02x}={words[j]:08x}" for j in range(5))
    w1 = " ".join(f"+{(j+5)*4:02x}={words[j+5]:08x}" for j in range(5))
    print(f"row {row} @ 0x{va:08x}: {w0}")
    print(f"                     {w1}")

def disasm_range(title, start_va, length):
    print(f"\n=== {title} (0x{start_va:08x}..0x{start_va+length:08x}) ===")
    off = start_va - BASE
    for ins in md.disasm(fw[off:off+length], start_va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

disasm_range("4. action_open_command create_ch tail (0x639f47b0..0x639f4878)", 0x639f47b0, 0xc8)
disasm_range("5. alloc_mem_done -> ImolaCreateCh (0x639e62a0..0x639e63e0)", 0x639e62a0, 0x140)
disasm_range("6. create_imola_enc_start_param -> ImolaEncStart (0x639f5d50..0x639f5e10)", 0x639f5d50, 0xc0)
PYEOF
EOF
chmod +x /tmp/k15c_vcd_and_tables.sh
/tmp/k15c_vcd_and_tables.sh
