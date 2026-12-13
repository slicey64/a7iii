cat <<'EOF' > /tmp/k17c_vcd_createch_and_dynpool.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
VCD_BASE = 0x80000000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

def vcd_cstr(off):
    if not (0 <= off < len(vcd)):
        return None
    e = vcd.find(b"\x00", off, min(len(vcd), off + 140))
    if e == -1 or e - off < 3:
        return None
    b = vcd[off:e]
    return b.decode("ascii") if all(32 <= c < 127 for c in b) else None

def disasm_mips(title, start, end):
    print(f"\n=== {title} (0x{start:06x}..0x{end:06x}) ===")
    lui_val = {}
    for ins in md_mips.disasm(vcd[start:end], start):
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

print("=== 1. av-cam.bin: ALL CALLERS OF 0x63d605cc (IMOLA CmdNum MAP) ===")
hw = array.array("H")
hw.frombytes(fw[0x400000:0x460000])  # VA 0x639c6000..0x63a26000
callers = []
for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) != 0xD000:
        continue
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s:
        imm -= (1 << 25)
    addr = 0x639c6000 + (i << 1)
    if ((addr + 4 + imm) & 0xFFFFFFFF) == 0x63d605cc:
        callers.append(addr)

for ca in callers:
    ctx = list(md_thumb.disasm(fw[ca - 16 - BASE : ca - BASE], ca - 16))
    r1_val = "?"
    for ins in reversed(ctx):
        if ins.mnemonic.startswith("mov") and ins.op_str.startswith("r1,"):
            r1_val = ins.op_str.split(",")[1].strip()
            break
    print(f"  caller 0x{ca:08x}: CmdNum r1={r1_val}")

# 2. vcd_firmware.bin: cmd[0x0f] (CREATE_CH param check)
disasm_mips("2. vcd_firmware.bin: cmd[0x0f] CREATE_CH PARAM CHECK", 0x115ccc, 0x115d64)

# 3. vcd_firmware.bin: 0x0df718 (DYN_ADD_CHANNEL / CREATE_CH handler)
disasm_mips("3. vcd_firmware.bin: 0x0df718..0x0df8a0 (POST-REMOVE_CH HANDLER)", 0x0df718, 0x0df8a0)

# 4. vcd_firmware.bin: dyn_pool_mng.cxx function map & sizing routines
print("\n=== 4. vcd_firmware.bin: dyn_pool_mng.cxx FUNCTION MAP (0x10b500..0x10d000) ===")
dpm_fns = []
for p in range(0x10b500, 0x10d000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x09 and ((w >> 21) & 0x1F) == 29 and ((w >> 16) & 0x1F) == 29 and (w & 0x8000):
        dpm_fns.append(p)
print(f"  Functions ({len(dpm_fns)}): {[f'0x{x:06x}' for x in dpm_fns]}")

# Find all JALs from 0x10b500..0x10d000 and any lhu/mult/sltu/sltiu in dyn_pool_mng
print("\n-- Key sizing/compare ops in dyn_pool_mng (0x10b700..0x10ca00) --")
for ins in md_mips.disasm(vcd[0x10b700:0x10ca00], 0x10b700):
    if ins.mnemonic in ("lhu", "lh", "mult", "multu", "mul", "divu", "sltu", "slt", "sltiu", "slti", "sll") and "$sp" not in ins.op_str:
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<8s} {ins.op_str}")

# 5. Check cmd[0x1e] (0x116378) first 0x100 B to see what ENC_START checks on BasebandConf / geometry
disasm_mips("5. vcd_firmware.bin: cmd[0x1e] (0x116378..0x1164a0)", 0x116378, 0x1164a0)
PYEOF
EOF
chmod +x /tmp/k17c_vcd_createch_and_dynpool.sh
/tmp/k17c_vcd_createch_and_dynpool.sh
