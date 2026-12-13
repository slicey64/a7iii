cat <<'EOF' > /tmp/k17d_vcd_checks_and_sizing.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

VCD_BASE = 0x80000000
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

def vcd_cstr(off):
    if not (0 <= off < len(vcd)):
        return None
    e = vcd.find(b"\x00", off, min(len(vcd), off + 140))
    if e == -1 or e - off < 3:
        return None
    b = vcd[off:e]
    return b.decode("ascii") if all(32 <= c < 127 for c in b) else None

def disasm_fn(title, start, max_end, stop_at_ret=False):
    print(f"\n=== {title} (0x{start:06x}..0x{max_end:06x}) ===")
    lui_val = {}
    insns = list(md.disasm(vcd[start:max_end], start))
    for i, ins in enumerate(insns):
        note = ""
        if ins.mnemonic == "lui":
            parts = [p.strip() for p in ins.op_str.split(",")]
            if len(parts) == 2:
                try:
                    lui_val[parts[0]] = int(parts[1], 0) << 16
                except ValueError:
                    pass
        elif ins.mnemonic in ("addiu", "ori"):
            parts = [p.strip() for p in ins.op_str.split(",")]
            if len(parts) == 3 and parts[1] in lui_val:
                try:
                    imm = int(parts[2], 0)
                    va = (lui_val[parts[1]] + imm) & 0xFFFFFFFF if ins.mnemonic == "addiu" else (lui_val[parts[1]] | (imm & 0xFFFF))
                    if 0x8016f000 <= va < 0x801a0000:
                        s = vcd_cstr(va - VCD_BASE)
                        if s:
                            note = f"  ; '{s[:90]}'"
                except ValueError:
                    pass
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{note}")
        if stop_at_ret and i > 0 and insns[i - 1].mnemonic == "jr" and insns[i - 1].op_str.strip() == "$ra":
            break

disasm_fn("1. CREATE_CH GEOMETRY/CHANNEL CHECK (0x118aac)", 0x118aac, 0x118bdc, stop_at_ret=False)
disasm_fn("2. CREATE_CH DMM BUFFER CHECK (0x118bdc)", 0x118bdc, 0x118e40, stop_at_ret=True)
disasm_fn("3. dyn_pool_mng SIZING (0x10b730..0x10ba30)", 0x10b730, 0x10ba30, stop_at_ret=False)

print("\n=== 4. cmd[0x1e] (0x1164b8..0x116ba4) CALLS & KEY CHECKS ===")
for ins in md.disasm(vcd[0x1164b8:0x116ba4], 0x1164b8):
    if ins.mnemonic in ("jal", "jalr", "sltiu", "slti", "sltu", "lhu", "lh"):
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k17d_vcd_checks_and_sizing.sh
/tmp/k17d_vcd_checks_and_sizing.sh
