cat <<'EOF' > /tmp/k15d_vcd_asserts_and_checks.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== 1. vcd_firmware.bin STRINGS AROUND IMOLA AVC ENCODER FILES ===")
# Extract all (offset, string) pairs of printable ASCII >= 4 chars
all_strs = [(m.start(), m.group().decode("ascii", "ignore")) for m in re.finditer(rb"[ -~]{4,}", vcd)]
anchors = [
    "venc_param_avc.cxx",
    "venc_ctrl_avc.cxx",
    "venc_cmd_avc.cxx",
    "venc_param.cxx",
    "venc_ctrl.cxx",
    "cmd_adaptor_venc.cxx",
    "enc_avc_command.c",
    "enc_avc_mbl.c",
    "header_creator_avc.cxx",
]
noise_re = re.compile(r"(%\s*\(0x40U\)|BasicQueue|elem_size|getParamSize|getSendSize|mqb\[|SplMgrName)", re.I)

for anc in anchors:
    idxs = [i for i, (_, s) in enumerate(all_strs) if anc in s]
    print(f"\n--- Anchor: {anc} (occurrences={len(idxs)}) ---")
    for idx in idxs[:2]:
        lo = max(0, idx - 12)
        hi = min(len(all_strs), idx + 20)
        for j in range(lo, hi):
            off, s = all_strs[j]
            if noise_re.search(s):
                continue
            mark = "  <<<" if j == idx else ""
            print(f"  0x{off:06x}: {s[:130]}{mark}")

print("\n=== 2. vcd_firmware.bin ALL C++-EXPRESSION-LIKE ASSERTS (<=, >=, ==, !=, <, >) IN ENCODE REGION ===")
# Scan strings containing comparison operators near VEnc/AVC/Mbp strings
expr_re = re.compile(r"(<=|>=|==|!=|\|\||&&)")
keep_ctx = re.compile(r"(pic|frm|frame|size|mb|row|col|line|stride|crop|width|height|h_|v_|_h\b|_v\b|x_|y_|_x\b|_y\b|max|min|ch|level|profile|enc|avc|2160|3840|135|240|120|68)", re.I)
seen = set()
expr_hits = []
for off, s in all_strs:
    if expr_re.search(s) and keep_ctx.search(s) and not noise_re.search(s):
        if s not in seen:
            seen.add(s)
            expr_hits.append((off, s))
print(f"matched_assert_exprs={len(expr_hits)} (printing up to 100):")
for off, s in expr_hits[:100]:
    print(f"  0x{off:06x}: {s[:130]}")

def disasm_range(title, start_va, length):
    print(f"\n=== {title} (0x{start_va:08x}..0x{start_va+length:08x}) ===")
    off = start_va - BASE
    for ins in md.disasm(fw[off:off+length], start_va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

disasm_range("3. alloc_mem_done FIRST HALF", 0x639e6158, 0x150)
disasm_range("4. create_imola_enc_start_param FULL BODY", 0x639f12bc, 0x2a0)
PYEOF
EOF
chmod +x /tmp/k15d_vcd_asserts_and_checks.sh
/tmp/k15d_vcd_asserts_and_checks.sh
