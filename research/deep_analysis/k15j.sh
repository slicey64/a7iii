cat <<'EOF' > /tmp/k15j_vcd_avc_and_pool_sizes.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import struct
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
    e = vcd.find(b"\x00", off, min(len(vcd), off + 160))
    return vcd[off:e].decode("ascii", "ignore") if e != -1 else None

print("=== 1. vcd_firmware.bin: need_size <= allocated_size CALLERS & FILE ===")
print(f"  0x188eb8 (a1 string): {vcd_cstr(0x188eb8)}")
print(f"  0x189260 (a0 string): {vcd_cstr(0x189260)}")

for assert_off in (0x148f38, 0x14987c):
    # Find MIPS relative branches within +-0x1000 bytes targeting assert_off (or assert_off - 4)
    br_hits = []
    lo = max(0, assert_off - 0x1000)
    hi = min(len(vcd) - 4, assert_off + 0x400)
    for off in range(lo, hi, 4):
        w = struct.unpack_from("<I", vcd, off)[0]
        op = (w >> 26) & 0x3F
        if op in (1, 4, 5, 6, 7, 20, 21, 22, 23):
            imm = w & 0xFFFF
            if imm & 0x8000:
                imm -= 0x10000
            tgt = off + 4 + (imm << 2)
            if tgt in (assert_off, assert_off - 4):
                br_hits.append((off, tgt))
    print(f"\n-- Branches targeting 0x{assert_off:06x}: {[(f'0x{a:06x}', f'0x{t:06x}') for a, t in br_hits]} --")
    for boff, _ in br_hits[:3]:
        s = max(0, boff - 0x38)
        for ins in md_mips.disasm(vcd[s:boff + 0x14], s):
            mark = "  <<< BRANCH TO ASSERT" if ins.address == boff else ""
            print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 2. vcd_firmware.bin: LOCATE venc_param_avc.cxx & AVC DIMENSION CHECKS ===")
# Search for MIPS lui+addiu referencing venc_param_avc.cxx (0x8017f234), venc_ctrl_avc.cxx (0x8017ec38), venc_cmd_avc.cxx (0x80189b90)
for label, off in [
    ("venc_param_avc.cxx", 0x17f234),
    ("venc_ctrl_avc.cxx",  0x17ec38),
    ("venc_cmd_avc.cxx",   0x189b90),
    ("header_creator_avc", 0x17e6a8),
]:
    va = VCD_BASE + off
    lo16 = va & 0xFFFF
    hi16 = ((va >> 16) + (1 if lo16 >= 0x8000 else 0)) & 0xFFFF
    xrefs = []
    for p in range(0, 0x16f000, 4):
        w = struct.unpack_from("<I", vcd, p)[0]
        if ((w >> 26) & 0x3F) == 0x09 and (w & 0xFFFF) == lo16:
            # verify nearby lui hi16 within -32..+4 bytes
            for q in range(max(0, p - 32), p + 4, 4):
                wq = struct.unpack_from("<I", vcd, q)[0]
                if ((wq >> 26) & 0x3F) == 0x0f and (wq & 0xFFFF) == hi16:
                    xrefs.append(p)
                    break
    print(f"  {label:<20s} (0x{va:08x}): {len(xrefs)} xrefs -> {[f'0x{x:06x}' for x in xrefs[:8]]}")

print("\n=== 3. vcd_firmware.bin: ALL ALIGNED MIPS32 DIMENSION BOUNDS (sltiu with 0x901 / 0x871 / 0x1001 / 0x781 / 0x439) ===")
bound_imms = {
    0x0060: "96 (min W/H)",
    0x0439: "1081 (<=1080)",
    0x0441: "1089 (<=1088)",
    0x0781: "1921 (<=1920)",
    0x0901: "2305 (<=2304)",
    0x0900: "2304",
    0x1001: "4097 (<=4096)",
    0x1081: "4225 (<=4224)",
}
for imm, lbl in bound_imms.items():
    hl = []
    for p in range(0, 0x16f000, 4):
        w = struct.unpack_from("<I", vcd, p)[0]
        if ((w >> 26) & 0x3F) in (0x0a, 0x0b) and (w & 0xFFFF) == imm:
            hl.append(p)
    if hl:
        print(f"  slti/u 0x{imm:04x} [{lbl:<16s}]: {len(hl):2d} hits -> {[f'0x{x:06x}' for x in hl[:10]]}")

# Print context around any sltiu 0x0901 or 0x0060 in encode code (0x040000..0x16f000)
for p in range(0x040000, 0x16f000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x0b and (w & 0xFFFF) == 0x0901:
        print(f"\n-- sltiu 0x0901 context @ 0x{p:06x} --")
        for ins in md_mips.disasm(vcd[p - 0x20 : p + 0x24], p - 0x20):
            mark = "  <<<" if ins.address == p else ""
            print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 4. av-cam.bin: REST OF 0x63d60bb4 (alloc_unit_new) & u16 0x036f/0x0370/0x0371 POOL SEARCH ===")
for ins in md_thumb.disasm(fw[0x63d60bd0 - BASE : 0x63d60c30 - BASE], 0x63d60bd0):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

# Find where u16 0x036f, 0x0370, 0x0371 appear within 0x100 bytes of each other in .rodata/.data
p6f = struct.pack("<H", 0x036f)
p70 = struct.pack("<H", 0x0370)
p71 = struct.pack("<H", 0x0371)
start_off = 0x63d70000 - BASE
pos = start_off
clusters = []
while True:
    i = fw.find(p6f, pos)
    if i == -1:
        break
    win = fw[i : i + 0x120]
    if p70 in win and p71 in win:
        clusters.append(i)
    pos = i + 2
print(f"\nFound {len(clusters)} cluster(s) with 0x036f+0x0370+0x0371 within 0x120 B:")
for c in clusters[:5]:
    va = BASE + (c & ~3)
    print(f"-- Cluster near 0x{va:08x} --")
    for off in range((c & ~3) - 8, (c & ~3) + 0x70, 16):
        ws = " ".join(f"{struct.unpack_from('<I', fw, off + k)[0]:08x}" for k in range(0, 16, 4))
        print(f"  0x{BASE+off:08x}: {ws}")
PYEOF
EOF
chmod +x /tmp/k15j_vcd_avc_and_pool_sizes.sh
/tmp/k15j_vcd_avc_and_pool_sizes.sh
