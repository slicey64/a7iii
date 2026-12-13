cat <<'EOF' > /tmp/k17r_vcd_patch_precheck.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
dmm_ko = (fw_root / "nflasha15_unpacked/kmod/dmm.ko").read_bytes()
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== 1. av-cam.bin: IMOLA STATE MACHINE TABLE OWNERSHIP OF 0x6471793c & 0x64717c18 ===")
# Scan 0x64717800..0x64717c40 for RTTI / vtable headers (non-code pointers or 0) to see exact vtable boundaries
for va in (0x6471793c, 0x64717c18):
    w = struct.unpack_from("<I", fw, va - BASE)[0]
    print(f"  VA 0x{va:08x} (PA 0x{va - 0x60000000:08x}): stock=0x{w:08x}")

# Find all references (PIC or abs) to table bases in 0x64717880..0x64717c30
words = array.array("I")
words.frombytes(fw[: len(fw) & ~3])
def find_pic_range(lo_va, hi_va):
    hits = []
    for idx, w in enumerate(words):
        pool_va = BASE + (idx << 2)
        # Only search code region 0x639e0000..0x63d60000
        if not (0x639e0000 <= pool_va <= 0x63d60000):
            continue
        # Target = add_va + 4 + w => add_va in [lo_va - w - 4 .. hi_va - w - 4]
        a_lo = (lo_va - w - 4) & 0xFFFFFFFF
        a_hi = (hi_va - w - 4) & 0xFFFFFFFF
        if a_lo <= a_hi and a_hi >= pool_va - 0x1010 and a_lo <= pool_va + 0x100:
            for add_va in range(max(a_lo, pool_va - 0x1010) & ~1, min(a_hi, pool_va + 0x100) + 1, 2):
                off = add_va - BASE
                if 0 <= off <= len(fw) - 2 and (struct.unpack_from("<H", fw, off)[0] & 0xFF78) == 0x4478:
                    tgt = (add_va + 4 + w) & 0xFFFFFFFF
                    if lo_va <= tgt <= hi_va:
                        hits.append((add_va, tgt))
    return hits

tbl_refs = find_pic_range(0x647178d0, 0x64717c30)
print(f"  PIC refs into 0x647178d0..0x64717c30 ({len(tbl_refs)}):")
for a, t in tbl_refs[:20]:
    print(f"    add@0x{a:08x} -> 0x{t:08x}")

print("\n=== 2. av-cam.bin: DISASM 0x639e68f4 & IMOLA alloc_mem_command (0x63d5710e -> ?) ===")
for ins in md_thumb.disasm(fw[0x63d5710e - BASE : 0x63d57178 - BASE], 0x63d5710e):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 3. av-cam.bin: COLD-.BSS ZERO CHECK FOR 0x64696200..0x646962ff ===")
z_off = 0x64696200 - BASE
z_win = fw[z_off : z_off + 0x100]
nz = [(0x64696200 + i, b) for i, b in enumerate(z_win) if b != 0]
print(f"  0x64696200..0x646962ff non-zero bytes: {len(nz)}" + (f" first={nz[:4]}" if nz else " (ALL ZERO)"))

# Also check if 0x64696100..0x6469617f (inside Step3ADump's existing st3b0 dump range 0x64696000..0x6469617f!) is all zero
z2_off = 0x64696100 - BASE
z2_win = fw[z2_off : z2_off + 0x80]
nz2 = [(0x64696100 + i, b) for i, b in enumerate(z2_win) if b != 0]
print(f"  0x64696100..0x6469617f non-zero bytes: {len(nz2)} (inside Step3ADump st3b0 range!)")

print("\n=== 4. DMM POOL SIZE TABLE SEARCH FOR 0x36f (FrameBuf) / 0x370 (MultiBuf) / 0x371 (ESBuf) ===")
# Search av-cam.bin for structs containing 0x0000036f followed within 0x40 B by 0x00000370 and 0x00000371
p6f = struct.pack("<I", 0x36f)
p70 = struct.pack("<I", 0x370)
p71 = struct.pack("<I", 0x371)
pos = 0x63d70000 - BASE
found_dmm = []
while True:
    i = fw.find(p6f, pos)
    if i == -1: break
    win = fw[i : i + 0x100]
    if p70 in win and p71 in win:
        found_dmm.append(i)
    pos = i + 4
print(f"  u32 0x36f+0x370+0x371 clusters in av-cam.bin: {[f'0x{BASE+x:08x}' for x in found_dmm[:8]]}")
for c in found_dmm[:3]:
    print(f"  -- Cluster @ 0x{BASE+c:08x} --")
    for off in range(c - 8, c + 0x90, 16):
        ws = " ".join(f"{struct.unpack_from('<I', fw, off + k)[0]:08x}" for k in range(0, 16, 4))
        print(f"    0x{BASE+off:08x}: {ws}")

# Also search dmm.ko for 0x36f or pool config strings
dmm_strs = [m.group().decode("ascii", "ignore") for m in re.finditer(rb"[ -~]{5,}", dmm_ko)]
dmm_filt = [s for s in dict.fromkeys(dmm_strs) if re.search(r"(pool|unit|size|mem|36f|table|alloc|cfg|conf)", s, re.I)]
print(f"\n  dmm.ko relevant strings ({len(dmm_filt)}): {dmm_filt[:15]}")

print("\n=== 5. /usr/codec MOUNT TYPE IN initrd / rcS ===")
for p in fw_root.rglob("*"):
    if not p.is_file() or p.stat().st_size > 512 * 1024:
        continue
    try:
        raw = p.read_bytes()
    except OSError:
        continue
    if b"nflasha15" in raw:
        rel = p.relative_to(fw_root)
        matches = [m.group().decode("ascii", "ignore") for m in re.finditer(rb"[ -~]{0,50}nflasha15[ -~]{0,70}", raw)]
        if matches:
            print(f"  {rel}: {matches[:5]}")
PYEOF
EOF
chmod +x /tmp/k17r_vcd_patch_precheck.sh
/tmp/k17r_vcd_patch_precheck.sh
