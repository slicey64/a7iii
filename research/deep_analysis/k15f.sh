cat <<'EOF' > /tmp/k15f_vcd_isa_and_pools.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== 1. vcd_firmware.bin HEADER & MIPS32 CHECK ===")
for off in (0x0, 0x40):
    print(f"-- MIPS32 disasm @ 0x{off:04x} --")
    for ins in md_mips.disasm(vcd[off:off+0x30], off):
        print(f"  0x{ins.address:06x}: {ins.bytes.hex():<8s} {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 2. vcd_firmware.bin ALL 0x0870 (2160) HITS (MIPS32 CONTEXT) ===")
pat = struct.pack("<H", 0x0870)
pos = 0
hits_2160 = []
while True:
    i = vcd.find(pat, pos)
    if i == -1:
        break
    hits_2160.append(i)
    pos = i + 1
print(f"total u16_le 0x0870 hits: {len(hits_2160)}")
for idx, off in enumerate(hits_2160):
    aligned = off & ~3
    w = struct.unpack_from("<I", vcd, aligned)[0]
    lo = max(0, aligned - 12)
    hi = min(len(vcd), aligned + 16)
    print(f"\n[hit {idx+1}] file_off=0x{off:06x} (word@0x{aligned:06x}=0x{w:08x}):")
    for ins in md_mips.disasm(vcd[lo:hi], lo):
        mark = "  <<< 0x0870" if ins.address == aligned else ""
        print(f"  0x{ins.address:06x}: {ins.bytes.hex():<8s} {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 3. vcd_firmware.bin RESOLUTION / MACROBLOCK PAIR SCANS ===")
pairs = [
    ("u16 (3840, 2160)", struct.pack("<HH", 3840, 2160)),
    ("u16 (2160, 3840)", struct.pack("<HH", 2160, 3840)),
    ("u32 (3840, 2160)", struct.pack("<II", 3840, 2160)),
    ("u16 (4096, 2160)", struct.pack("<HH", 4096, 2160)),
    ("u16 (1920, 1080)", struct.pack("<HH", 1920, 1080)),
    ("u16 (240, 135) MB", struct.pack("<HH", 240, 135)),
    ("u16 (135, 240) MB", struct.pack("<HH", 135, 240)),
    ("u32 (240, 135) MB", struct.pack("<II", 240, 135)),
    ("u16 (256, 135) MB", struct.pack("<HH", 256, 135)),
    ("u32 32400 (4K MBs)", struct.pack("<I", 32400)),
    ("u32 36864 (L5.1 MBs)", struct.pack("<I", 36864)),
]
for label, p in pairs:
    offs = []
    q = 0
    while True:
        j = vcd.find(p, q)
        if j == -1:
            break
        offs.append(j)
        q = j + 1
    sample = ", ".join(f"0x{x:06x}" for x in offs[:8])
    print(f"  {label:<22s}: count={len(offs):<4d} {sample}")
    if 0 < len(offs) <= 6 and "MB" in label or (label.startswith("u16 (3840") and offs):
        for x in offs[:3]:
            lo = max(0, (x & ~3) - 8)
            chunk = vcd[lo:lo+32]
            words = " ".join(f"{struct.unpack_from('<I', chunk, k)[0]:08x}" for k in range(0, len(chunk), 4))
            print(f"      dump@0x{lo:06x}: {words}")

print("\n=== 4. av-cam.bin DMM POOL TABLE SEARCH (0x36f/0x370/0x371 & 0x299=665) ===")
for val, name in [(0x36f, "0x36f(FB)"), (0x370, "0x370(MB)"), (0x371, "0x371(ES)"), (0x299, "0x299(665)")]:
    p = struct.pack("<I", val)
    offs = []
    q = 0
    while True:
        j = fw.find(p, q)
        if j == -1:
            break
        if (j & 3) == 0:
            offs.append(j)
        q = j + 1
    print(f"  aligned u32 {name}: {len(offs)} hits -> {[f'0x{BASE+o:08x}' for o in offs[:12]]}")
    # Print surrounding 8 words for hits in .rodata/.data (>= 0x63d70000)
    for o in offs:
        va = BASE + o
        if 0x63d70000 <= va <= 0x64780000 and not (0x63de8e78 <= va <= 0x63de9070):
            lo = max(0, o - 8)
            ws = [f"{struct.unpack_from('<I', fw, lo + k)[0]:08x}" for k in range(0, 32, 4)]
            print(f"    @0x{va:08x} (-8..+20): {' '.join(ws)}")

print("\n=== 5. av-cam.bin CALLEES OF sfmc_enc_timing::setup & sfmc_enc_codec_video::open ===")
for label, start_va, ln in [
    ("sfmc_enc_timing::setup", 0x636b12e4, 0x300),
    ("sfmc_enc_codec_video::open", 0x6368b7f4, 0x380),
]:
    print(f"\n-- {label} @ 0x{start_va:08x} --")
    off = start_va - BASE
    for ins in md_thumb.disasm(fw[off:off+ln], start_va):
        if ins.mnemonic in ("bl", "blx"):
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<6s} {ins.op_str}")
        elif ins.mnemonic.startswith("pop") and "pc" in ins.op_str:
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<6s} {ins.op_str}  [RET]")
            break
PYEOF
EOF
chmod +x /tmp/k15f_vcd_isa_and_pools.sh
/tmp/k15f_vcd_isa_and_pools.sh
