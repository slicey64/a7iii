/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python - <<'PYEOF'
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

def dump(lbl, va, ln=0x60):
    print(f"=== {lbl} (0x{va:08x}) ===")
    for ins in md.disasm(fw[va - BASE : va - BASE + ln], va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
        if ins.mnemonic == "bx" and ins.op_str == "lr" or (ins.mnemonic.startswith("pop") and "pc" in ins.op_str):
            break

dump("0x63d5c088 (called with r0=enc_param, r1=start_event)", 0x63d5c088, 0x60)
dump("0x63d5c57c (initialize_enc_es_buff)", 0x63d5c57c, 0x60)
dump("0x63d5c536", 0x63d5c536, 0x48)
PYEOF
