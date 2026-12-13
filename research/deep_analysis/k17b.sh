cat <<'EOF' > /tmp/k17b_dynpool_and_createch.sh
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

def find_mips_str_xrefs(str_off, end_code=0x16f000):
    va = VCD_BASE + str_off
    lo16 = va & 0xFFFF
    hi16 = ((va >> 16) + (1 if lo16 >= 0x8000 else 0)) & 0xFFFF
    hits = []
    for p in range(0, end_code, 4):
        w = struct.unpack_from("<I", vcd, p)[0]
        if ((w >> 26) & 0x3F) == 0x09 and (w & 0xFFFF) == lo16:
            for q in range(max(0, p - 32), p + 4, 4):
                wq = struct.unpack_from("<I", vcd, q)[0]
                if ((wq >> 26) & 0x3F) == 0x0f and (wq & 0xFFFF) == hi16:
                    hits.append(p)
                    break
    return hits

print("=== 1. av-cam.bin: 0x639fb9cc (ImolaCreateCh IPC WRAPPER) ===")
for ins in md_thumb.disasm(fw[0x639fb9cc - BASE : 0x639fbb40 - BASE], 0x639fb9cc):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
    if ins.mnemonic.startswith("pop") and "pc" in ins.op_str:
        break

print("\n=== 2. vcd_firmware.bin: CmdNum DISPATCH TABLE @ 0x8019d490 (0x4b entries) ===")
tbl_off = 0x19d490
for i in range(0x4b):
    w = struct.unpack_from("<I", vcd, tbl_off + i * 4)[0]
    if w != 0:
        print(f"  cmd[0x{i:02x}] = 0x{w:08x}")

print("\n=== 3. vcd_firmware.bin: STRINGS AROUND dyn_pool_mng.cxx (0x195300..0x196100) ===")
for m in re.finditer(rb"[ -~]{4,}", vcd[0x195300:0x196100]):
    s = m.group().decode("ascii", "ignore")
    if "MsgQue" not in s and "SpinLock" not in s and "0x40U" not in s:
        print(f"  0x{0x195300 + m.start():06x}: {s[:130]}")

print("\n=== 4. vcd_firmware.bin: XREFS TO dyn_pool_mng.cxx (0x195440) ===")
dpm_xrefs = find_mips_str_xrefs(0x195440)
print(f"  dyn_pool_mng.cxx xrefs ({len(dpm_xrefs)}): {[f'0x{x:06x}' for x in dpm_xrefs[:16]]}")

print("\n=== 5. vcd_firmware.bin: DYN_ADD/REMOVE CHANNEL AROUND 0x0df6c8 ===")
for ins in md_mips.disasm(vcd[0x0df500:0x0df740], 0x0df500):
    print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 6. vcd_firmware.bin: dyn_pool_mng SIZING AROUND 0x11a9fc (SubAreaSize[i] != 0) ===")
for ins in md_mips.disasm(vcd[0x11a880:0x11aa60], 0x11a880):
    print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k17b_dynpool_and_createch.sh
/tmp/k17b_dynpool_and_createch.sh
