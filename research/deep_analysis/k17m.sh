cat <<'EOF' > /tmp/k17m_sm_lifecycle_and_tmpfs.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = (fw_root / "nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 140))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii").replace("\n", "\\n") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

print("=== 1. av-cam.bin: FULL-BINARY REFS TO send_load_firmware & imola_vcd_exit THUNKS ===")
for lbl, va in [
    ("0x63d567eb (load_fw thumb)", 0x63d567eb),
    ("0x63d567ea (load_fw even)",  0x63d567ea),
    ("0x63d567e5 (exit thumb)",    0x63d567e5),
    ("0x63d567e4 (exit even)",     0x63d567e4),
    ("0x639e5329 (load_fw raw)",   0x639e5329),
    ("0x639e5825 (exit raw)",      0x639e5825),
]:
    pat = struct.pack("<I", va)
    hits = []
    q = 0
    while True:
        j = fw.find(pat, q)
        if j == -1: break
        hits.append(BASE + j)
        q = j + 4
    if hits:
        print(f"  abs {lbl}: {[f'0x{x:08x}' for x in hits[:8]]}")

# Also scan BL/B.W to 0x63d567ea and 0x63d567e4 and 0x63d5557c (remove_ch_all_done_command)
code_len = (0x63d90000 - BASE) & ~1
hw = array.array("H")
hw.frombytes(fw[:code_len])
tgts = {
    0x63d567ea: "thunk_load_fw",
    0x63d567e4: "thunk_vcd_exit",
    0x63d5557c: "remove_ch_all_done_cmd",
    0x63d5555a: "send_common_sm_ev",
}
thits = {k: [] for k in tgts}
for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0x9000) != 0x9000:
        continue
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s: imm -= (1 << 25)
    addr = BASE + (i << 1)
    t = (addr + 4 + imm) & 0xFFFFFFFF
    if t in thits:
        thits[t].append(addr)

for t, name in tgts.items():
    print(f"  BL/BW {name:<24s} (0x{t:08x}): {[f'0x{x:08x}' for x in thits[t][:12]]}")

# Inspect remove_ch_all_done_command (0x63d5557c) and its callee
print("\n=== 2. av-cam.bin: remove_ch_all_done_command (0x63d5557c) & imola_common_sm TABLE ===")
for ins in md_thumb.disasm(fw[0x63d55570 - BASE : 0x63d555c8 - BASE], 0x63d55570):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

# Find PIC xrefs to 0x63d567ea / 0x63d567e4 or state-table construction around 0x63d56700..0x63d57000
print("\n-- Scan for PIC refs to 0x63d567eb / 0x63d567e5 (imola_common_sm transition table init) --")
words = array.array("I")
words.frombytes(fw[: len(fw) & ~3])
for lbl, target_va in [("thunk_load_fw", 0x63d567eb), ("thunk_vcd_exit", 0x63d567e5)]:
    found = []
    for idx, w in enumerate(words):
        pool_va = BASE + (idx << 2)
        add_va = (target_va - w - 4) & 0xFFFFFFFF
        if pool_va - 0x1010 <= add_va <= pool_va + 0x100 and (add_va & 1) == 0:
            off = add_va - BASE
            if 0 <= off <= len(fw) - 2 and (struct.unpack_from("<H", fw, off)[0] & 0xFF78) == 0x4478:
                found.append(add_va)
    print(f"  PIC xrefs to {lbl}: {[f'0x{x:08x}' for x in found[:8]]}")

# Dump callers/context of thunk_load_fw and thunk_vcd_exit if any BL/BW found
for t in (0x63d567ea, 0x63d567e4):
    for ca in thits[t][:2]:
        print(f"\n-- Caller of 0x{t:08x} @ 0x{ca:08x} --")
        for ins in md_thumb.disasm(fw[ca - 0x24 - BASE : ca + 0x24 - BASE], ca - 0x24):
            mark = "  <<<" if ins.address == ca else ""
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 3. av-cam.bin: imola_common_sm_ RTTI / STATE MACHINE HANDLERS (0x63d56700..0x63d56900) ===")
for ins in md_thumb.disasm(fw[0x63d567b0 - BASE : 0x63d56880 - BASE], 0x63d567b0):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 4. vcd_firmware.bin: SCAN VENC REGION (0x070000..0x105000) FOR ANY 2160 (0x870/0x871) OR 135-MB (0x87/0x88) CHECKS ===")
hits_venc = []
for p in range(0x070000, 0x105000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    op = (w >> 26) & 0x3F
    imm = w & 0xFFFF
    if op in (0x0a, 0x0b, 0x0d, 0x09) and imm in (0x870, 0x871, 0x880, 0x881, 0x7e90, 0x7f80):
        # 0x7e90 = 32400 MBs, 0x7f80 = 32640 MBs
        hits_venc.append((p, op, imm))
print(f"  2160 / 32400-MB immediate hits in VENC (0x070000..0x105000): {len(hits_venc)}")
for p, op, imm in hits_venc[:16]:
    ctx = " ; ".join(f"{x.mnemonic} {x.op_str}" for x in md_mips.disasm(vcd[p-4:p+8], p-4))
    print(f"    @0x{p:06x} (imm=0x{imm:x}={imm}): {ctx}")

# Also scan ALL of vcd_firmware.bin for 0x7e90 (32400) or 0x9000 (36864, Level 5.1 MB limit)
for val, lbl in [(32400, "32400 (3840x2160 MBs)"), (36864, "36864 (H.264 L5.1 MBs)"), (2160, "2160"), (2176, "2176")]:
    m = []
    for p in range(0, 0x16f000, 4):
        w = struct.unpack_from("<I", vcd, p)[0]
        op = (w >> 26) & 0x3F
        imm = w & 0xFFFF
        if op in (0x0a, 0x0b, 0x0d) and imm in (val, val + 1):
            m.append((p, imm))
    print(f"  Full-code {lbl}: {[(f'0x{a:06x}', f'0x{v:x}') for a, v in m[:10]]}")

print("\n=== 5. UNPACKED FIRMWARE: ALL tmpfs / mount / rcS / fstab ENTRIES ===")
for sub in ("nflasha3_unpacked", "nflasha15_unpacked"):
    root = fw_root / sub
    if not root.exists():
        continue
    for p in root.rglob("*"):
        if not p.is_file() or p.stat().st_size > 128 * 1024:
            continue
        if p.suffix in (".ko", ".so", ".bin", ".png", ".jpg", ".ttf", ".dat"):
            continue
        try:
            txt = p.read_bytes().decode("utf-8", "ignore")
        except OSError:
            continue
        if any(k in txt for k in ("tmpfs", "mount ", "fstab", "tmp_bt")):
            rel = p.relative_to(fw_root)
            lines = [ln.strip() for ln in txt.splitlines() if any(k in ln for k in ("tmpfs", "mount ", "tmp_bt", "codec"))]
            if lines:
                print(f"  {rel}:")
                for ln in lines[:10]:
                    print(f"    {ln[:125]}")
PYEOF
EOF
chmod +x /tmp/k17m_sm_lifecycle_and_tmpfs.sh
/tmp/k17m_sm_lifecycle_and_tmpfs.sh
