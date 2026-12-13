cat <<'EOF' > /tmp/k15l_vcd_venc_check.sh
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

print("=== 1. av-cam.bin: ImolaCreateCh (0x639dc0fc) PAYLOAD PACKING ===")
for ins in md_thumb.disasm(fw[0x639dc0fc - BASE : 0x639dc220 - BASE], 0x639dc0fc):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 2. av-cam.bin: ImolaEncStart (0x639e09b0) PAYLOAD PACKING ===")
for ins in md_thumb.disasm(fw[0x639e09b0 - BASE : 0x639e0ad0 - BASE], 0x639e09b0):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 3. vcd_firmware.bin: ALL COMPARISONS & ERROR RETURNS IN cmd_adaptor_venc (0x0ed700..0x0ef300) ===")
# Dump string refs and function starts in cmd_adaptor_venc
fns = []
for p in range(0x0ed400, 0x0ef400, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    # addiu $sp, $sp, -imm -> opcode 0x09, rs=29, rt=29, imm<0
    if ((w >> 26) & 0x3F) == 0x09 and ((w >> 21) & 0x1F) == 29 and ((w >> 16) & 0x1F) == 29 and (w & 0x8000):
        fns.append(p)
print(f"  Functions in 0x0ed400..0x0ef400: {[f'0x{x:06x}' for x in fns]}")

# Check all string xrefs in 0x0ed400..0x0ef400
for p in range(0x0ed400, 0x0ef400, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x09:
        lo = w & 0xFFFF
        rs = (w >> 21) & 0x1F
        for q in range(p - 4, max(0x0ed400, p - 32), -4):
            wq = struct.unpack_from("<I", vcd, q)[0]
            if ((wq >> 26) & 0x3F) == 0x0f and ((wq >> 16) & 0x1F) == rs:
                hi = wq & 0xFFFF
                lo_s = lo - 0x10000 if lo >= 0x8000 else lo
                va = ((hi << 16) + lo_s) & 0xFFFFFFFF
                if 0x8016f000 <= va < 0x801a0000:
                    s = vcd_cstr(va - VCD_BASE)
                    if s and "MsgQue" not in s and "SpinLock" not in s and "MsgNotify" not in s:
                        print(f"    str@0x{p:06x} -> 0x{va:08x}: {s[:110]}")
                break

print("\n=== 4. vcd_firmware.bin: venc_param_avc.cxx FUNCTIONS (0x082000..0x083100) ===")
vp_fns = []
for p in range(0x081800, 0x083200, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x09 and ((w >> 21) & 0x1F) == 29 and ((w >> 16) & 0x1F) == 29 and (w & 0x8000):
        vp_fns.append(p)
print(f"  Functions in 0x081800..0x083200: {[f'0x{x:06x}' for x in vp_fns]}")

# Check all non-trivial sltu/slt/bne/beq against register pairs or multipliers near 0x082000..0x083200 (like W*H or Canvas vs CreateCh)
for p in range(0x082200, 0x082600, 4):
    ins_list = list(md_mips.disasm(vcd[p:p+4], p))
    if ins_list:
        ins = ins_list[0]
        if ins.mnemonic in ("lhu", "lh", "lw", "sltu", "slt", "sltiu", "slti", "multu", "mult", "mul", "jal") and ("$sp" not in ins.op_str):
            print(f"  0x{ins.address:06x}: {ins.mnemonic:<8s} {ins.op_str}")

print("\n=== 5. vcd_firmware.bin: SEARCH FOR ERROR / FAIL / PARAM CHECK STRINGS IN VENC ===")
all_s = [(m.start(), m.group().decode("ascii", "ignore")) for m in re.finditer(rb"[ -~]{6,}", vcd)]
for off, s in all_s:
    if re.search(r"(err|fail|invalid|illegal|over|under|limit|range|mismatch|not support|width|height|canvas|valid|crop)", s, re.I):
        if not re.search(r"(INVALID_DRM|INVALID_MBUS|AUGI_ADDR_INVALID|ISTAT_D_INVLD|isValid|VDEC_VALID|UserData|ErrorCode|vdec|dec_)", s):
            print(f"  0x{off:06x}: {s[:120]}")

print("\n=== 6. av-cam.bin: 0x639fcd90 (alloc_unit_new callee) FIRST 0x80 B ===")
for ins in md_thumb.disasm(fw[0x639fcd90 - BASE : 0x639fce10 - BASE], 0x639fcd90):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k15l_vcd_venc_check.sh
/tmp/k15l_vcd_venc_check.sh
