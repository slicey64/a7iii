cat <<'EOF' > /tmp/k17_createch_crash_triage.sh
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

print("=== 1. av-cam.bin: REST OF ImolaCreateCh (0x639dc3b0..RET) ===")
for ins in md_thumb.disasm(fw[0x639dc3b0 - BASE : 0x639dc5c0 - BASE], 0x639dc3b0):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
    if ins.mnemonic.startswith("pop") and "pc" in ins.op_str:
        break

print("\n=== 2. vcd_firmware.bin: XREFS TO dyn_pool_mng / mappable_size / verify_range / CmdNum ===")
anchors = [
    ("bytes <= mappable_size()", 0x191da0),
    ("mappable_size != 0 && ...", 0x191dd0),
    ("verify_range(def)", 0x19176c),
    ("verify_range(*pool_defs)", 0x1918b8),
    ("SubAreaSize[i] != 0", 0x195e5c),
    ("cmd.header.CmdNum < CmdNumMax", 0x18eb44),
    ("cmd->header.CmdNum == IMOLA_INIT", 0x18dbf4),
    ("DYN_REMOVE_CHANNEL_OK", 0x18d914),
]
xref_map = {}
for lbl, off in anchors:
    xs = find_mips_str_xrefs(off)
    xref_map[lbl] = xs
    print(f"  {lbl:<32s} (0x{off:06x}): {[f'0x{x:06x}' for x in xs[:8]]}")

print("\n=== 3. vcd_firmware.bin: DISASM AROUND bytes <= mappable_size() & verify_range ===")
for lbl in ("bytes <= mappable_size()", "mappable_size != 0 && ...", "verify_range(def)", "verify_range(*pool_defs)"):
    for x in xref_map.get(lbl, [])[:1]:
        lo = max(0, x - 0x48)
        hi = min(len(vcd), x + 0x20)
        print(f"\n-- {lbl} @ 0x{x:06x} --")
        for ins in md_mips.disasm(vcd[lo:hi], lo):
            mark = "  <<<" if ins.address == x else ""
            print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 4. vcd_firmware.bin: CmdNum DISPATCH & CREATE_CH HANDLER ===")
# Look around cmd.header.CmdNum < CmdNumMax
for x in xref_map.get("cmd.header.CmdNum < CmdNumMax", [])[:1]:
    lo = max(0, x - 0x60)
    hi = min(len(vcd), x + 0x80)
    print(f"-- CmdNum dispatch near 0x{x:06x} --")
    for ins in md_mips.disasm(vcd[lo:hi], lo):
        mark = "  <<<" if ins.address == x else ""
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

# Also search vcd_firmware.bin strings for anything with Create/Open/Pool/FrameBuf/MultiBuf/Ch
print("\n=== 5. vcd_firmware.bin: STRINGS MATCHING create_ch / dyn_pool / frame_buf / multi_buf / pool_def ===")
all_s = [(m.start(), m.group().decode("ascii", "ignore")) for m in re.finditer(rb"[ -~]{5,}", vcd)]
seen = set()
for off, s in all_s:
    if re.search(r"(dyn_pool|pool_def|mappable|FrameBuf|MultiBuf|EsBuf|CreateCh|create_ch|ch_create|add_channel|AddChannel|DYN_ADD|VEncCreate|enc_create)", s, re.I):
        if s not in seen:
            seen.add(s)
            print(f"  0x{off:06x}: {s[:130]}")
PYEOF
EOF
chmod +x /tmp/k17_createch_crash_triage.sh
/tmp/k17_createch_crash_triage.sh
