cat <<'EOF' > /tmp/k15i_vcd_branches_and_open_gaps.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== 1. vcd_firmware.bin: REST OF 0x0c53ac (0x0c5460..0x0c5530) & CALLERS OF 0x0c53ac ===")
for ins in md_mips.disasm(vcd[0x0c5460:0x0c5530], 0x0c5460):
    print(f"  0x{ins.address:06x}: {ins.bytes.hex():<8s} {ins.mnemonic:<10s} {ins.op_str}")

# Find MIPS JAL to 0x0c53ac (opcode 0x03, target = 0x0c53ac >> 2 = 0x0314eb)
jal_word = (0x03 << 26) | (0x0c53ac >> 2)
callers = [off for off in range(0, len(vcd) - 3, 4) if struct.unpack_from("<I", vcd, off)[0] == jal_word]
print(f"\nJAL callers of 0x0c53ac: {[f'0x{x:06x}' for x in callers]}")
for ca in callers[:3]:
    print(f"-- Caller context @ 0x{ca:06x} --")
    for ins in md_mips.disasm(vcd[max(0, ca - 0x20):ca + 0x24], max(0, ca - 0x20)):
        mark = "  <<<" if ins.address == ca else ""
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 2. vcd_firmware.bin: XREF TO need_size <= allocated_size (0x189260) ===")
# MIPS lui + addiu loading 0x80189260 (or 0x00189260): signed lo16 of 0x9260 is -0x6da0 -> hi16 = 0x8019 or 0x0019
hits_need = []
for off in range(0, len(vcd) - 3, 4):
    w = struct.unpack_from("<I", vcd, off)[0]
    if (w & 0xFFFF) == 0x9260 and ((w >> 26) & 0x3F) in (0x09, 0x0d):
        hits_need.append(off)
print(f"addiu/ori 0x9260 hits: {[f'0x{x:06x}' for x in hits_need[:8]]}")
for h in hits_need[:3]:
    lo = max(0, h - 0x38)
    print(f"-- Context around 0x{h:06x} --")
    for ins in md_mips.disasm(vcd[lo:h + 0x18], lo):
        mark = "  <<<" if ins.address == h else ""
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

def disasm_thumb(title, start_va, length):
    print(f"\n=== {title} (0x{start_va:08x}..0x{start_va+length:08x}) ===")
    for ins in md_thumb.disasm(fw[start_va - BASE : start_va - BASE + length], start_va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

disasm_thumb("3. action_open_command create_ch MAIN MATCH LOOP", 0x639f4630, 0x180)
disasm_thumb("4. alloc_mem_done ENTRY JUMP TARGET", 0x639e66f0, 0x50)
disasm_thumb("5. sfmc_enc_codec_video::open FINAL CALL (0x6368b72c)", 0x6368b72c, 0xc8)
disasm_thumb("6. alloc_unit_new THUNK / TARGET (0x63d60bb4)", 0x63d60bb4, 0x30)
PYEOF
EOF
chmod +x /tmp/k15i_vcd_branches_and_open_gaps.sh
/tmp/k15i_vcd_branches_and_open_gaps.sh

