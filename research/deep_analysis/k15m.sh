cat <<'EOF' > /tmp/k15m_venc_avc_and_ipc.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
VCD_BASE = 0x80000000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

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

# 1. venc_param_avc.cxx: 0x0822dc..0x082610
disasm_mips("1. vcd_firmware.bin: venc_param_avc 0x0822dc..0x082610", 0x0822dc, 0x082610)

# 2. cmd_adaptor_venc.cxx: AVC handler 0x0eedc4..0x0ef210 (filter out pure stack/save noise? no, print 0x0eee80..0x0ef1e0)
disasm_mips("2. vcd_firmware.bin: cmd_adaptor_venc AVC (0x0eee80..0x0ef200)", 0x0eee80, 0x0ef200)

# 3. Check all functions in cmd_adaptor_venc (0x0ed7f4..0x0ee664) that load BasebandConf (+0x04/+0x08/+0x0c/+0x10) or CreateCh (+0x02/+0x04)
print("\n=== 3. vcd_firmware.bin: CreateCh / BasebandConf CHECKS IN 0x0ed7f4..0x0ee664 ===")
for ins in md_mips.disasm(vcd[0x0ed7f4:0x0ee664], 0x0ed7f4):
    if ins.mnemonic in ("sltu", "slt", "sltiu", "slti", "lhu", "lh", "mult", "multu", "mul") and "$sp" not in ins.op_str:
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")

# 4. av-cam.bin: rest of ImolaCreateCh (0x639dc21c..0x639dc3b0)
print("\n=== 4. av-cam.bin: ImolaCreateCh TAIL (0x639dc21c..0x639dc3b0) ===")
for ins in md_thumb.disasm(fw[0x639dc21c - BASE : 0x639dc3b0 - BASE], 0x639dc21c):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

# 5. av-cam.bin: find writers of [obj + 0x798..0x7a2] (add/memcpy/str into 0x780..0x7b0)
print("\n=== 5. av-cam.bin: REFERENCES TO +0x780..+0x7a4 IN 0x639f0000..0x639fa000 ===")
for ins in md_thumb.disasm(fw[0x639f0000 - BASE : 0x639fa000 - BASE], 0x639f0000):
    if re.search(r"#0x7(?:80|84|88|8c|90|94|98|9c|a0|a4)\b", ins.op_str) and ins.address >= 0x639f1e78:
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k15m_venc_avc_and_ipc.sh
/tmp/k15m_venc_avc_and_ipc.sh
