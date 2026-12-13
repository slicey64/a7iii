cat <<'EOF' > /tmp/k15k_vcd_vtables_and_createch.sh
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

print("=== 1. vcd_firmware.bin: IDENTIFY 0x0ba440 (<=1920x1088) & 0x0c53ac (<=4096x2304) VIA VTABLES ===")
# Find function starts and pointer references in .rodata/.data
for label, probe in [("0x0c53ac (<=4096x2304)", 0x0c53ac), ("0x0ba420..0x0ba440 (<=1920x1088)", 0x0ba440)]:
    # Walk backwards up to 0x60 bytes to find function entry (addiu $sp or after jr $ra)
    entries = []
    if probe == 0x0c53ac:
        entries = [0x0c53ac]
    else:
        for off in range(probe, max(0, probe - 0x80), -4):
            w = struct.unpack_from("<I", vcd, off)[0]
            if w == 0x03e00008:  # jr $ra
                entries.append(off + 8)
                break
        if not entries:
            entries = [0x0ba400]
    for ent in entries:
        va = VCD_BASE + ent
        pat = struct.pack("<I", va)
        hits = []
        p = 0
        while True:
            i = vcd.find(pat, p)
            if i == -1:
                break
            if (i & 3) == 0:
                hits.append(i)
            p = i + 4
        print(f"  {label}: fn=0x{ent:06x} (0x{va:08x}) vtable_ptr_hits={[f'0x{h:06x}' for h in hits]}")
        for h in hits[:2]:
            # Print nearby vtable entries (-0x10..+0x28)
            lo = max(0, h - 0x10)
            ws = [f"{struct.unpack_from('<I', vcd, lo + k)[0]:08x}" for k in range(0, 0x38, 4)]
            print(f"    vtable@0x{lo:06x}: {' '.join(ws[:7])}")
            print(f"                  {' '.join(ws[7:])}")
            # Check if any pointer in vtable points near a known .cxx file
            for k in range(0, 0x38, 4):
                w = struct.unpack_from("<I", vcd, lo + k)[0]
                if 0x80000000 <= w < 0x8016f000:
                    fo = w - VCD_BASE
                    # Find nearest string xref? Instead note address range
            # Also print 0x0ba400..0x0ba480 if 0x0ba440
    if probe == 0x0ba440:
        print("  -- Disasm 0x0ba410..0x0ba480 --")
        for ins in md_mips.disasm(vcd[0x0ba410:0x0ba480], 0x0ba410):
            print(f"    0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 2. vcd_firmware.bin: ALL DIMENSION CHECKS INSIDE venc_param_avc (0x080000..0x085000) & cmd_adaptor_venc ===")
# Locate cmd_adaptor_venc.cxx (0x8019015c) xrefs
va_cav = VCD_BASE + 0x19015c
lo16, hi16 = va_cav & 0xFFFF, ((va_cav >> 16) + (1 if (va_cav & 0xFFFF) >= 0x8000 else 0)) & 0xFFFF
cav_xrefs = []
for p in range(0, 0x16f000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x09 and (w & 0xFFFF) == lo16:
        for q in range(max(0, p - 32), p + 4, 4):
            wq = struct.unpack_from("<I", vcd, q)[0]
            if ((wq >> 26) & 0x3F) == 0x0f and (wq & 0xFFFF) == hi16:
                cav_xrefs.append(p)
                break
print(f"  cmd_adaptor_venc.cxx (0x{va_cav:08x}) xrefs: {[f'0x{x:06x}' for x in cav_xrefs[:10]]}")

# Scan 0x07d000..0x086000 (venc_ctrl_avc + venc_param_avc) and 0x09a000..0x09e000 (venc_cmd_avc) for interesting sltiu/slti/ori constants (>= 0x40)
for label, start, end in [
    ("venc_ctrl/param_avc (0x07d000..0x085000)", 0x07d000, 0x085000),
    ("venc_cmd_avc (0x09a000..0x09d000)",        0x09a000, 0x09d000),
    ("cmd_adaptor_venc region",                  (cav_xrefs[0] - 0x2000) & ~3 if cav_xrefs else 0x100000,
                                                 (cav_xrefs[0] + 0x2000) & ~3 if cav_xrefs else 0x100004),
]:
    hits = []
    for p in range(max(0, start), min(len(vcd) - 4, end), 4):
        w = struct.unpack_from("<I", vcd, p)[0]
        op = (w >> 26) & 0x3F
        imm = w & 0xFFFF
        if op in (0x0a, 0x0b) and 0x40 <= imm <= 0x2000:
            hits.append((p, imm))
    print(f"  {label}: {len(hits)} slti/u in [0x40..0x2000]: {[(f'0x{a:06x}', f'0x{v:x}({v})') for a, v in hits[:20]]}")

print("\n=== 3. vcd_firmware.bin: WHAT FILES LIVE AROUND 0x0b8000..0x0cc000 (WHERE 0x0ba440 & 0x0c53ac ARE)? ===")
# Find all lui+addiu string refs in 0x0b8000..0x0cc000 that resolve to .cxx/.h/.c paths
file_hits = []
for p in range(0x0b8000, 0x0cc000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x09:
        lo = w & 0xFFFF
        rs = (w >> 21) & 0x1F
        # find prior lui to same reg within 8 insns
        for q in range(p - 4, max(0x0b8000, p - 32), -4):
            wq = struct.unpack_from("<I", vcd, q)[0]
            if ((wq >> 26) & 0x3F) == 0x0f and ((wq >> 16) & 0x1F) == rs:
                hi = wq & 0xFFFF
                lo_s = lo - 0x10000 if lo >= 0x8000 else lo
                va = ((hi << 16) + lo_s) & 0xFFFFFFFF
                if 0x8016f000 <= va < 0x801a0000:
                    s = vcd_cstr(va - VCD_BASE)
                    if s and (".cxx" in s or ".h" in s or ".c" in s):
                        file_hits.append((p, s))
                break
seen = []
for p, s in file_hits:
    key = (p & ~0xfff, s)
    if key not in seen:
        seen.append(key)
        print(f"  0x{p:06x}: {s}")

print("\n=== 4. av-cam.bin: WRITERS OF +0x79c/+0x7a0 (CanvasSize vs ValidSize) & alloc_mem_done POST-CreateCh ===")
# Find Thumb-2 strh/str to +0x798/+0x79c/+0x79e/+0x7a0/+0x7a2 in 0x639f0000..0x639fa000
for ins in md_thumb.disasm(fw[0x639f0000 - BASE : 0x639fa000 - BASE], 0x639f0000):
    if ins.mnemonic.startswith("str") and re.search(r"#0x7(?:98|9a|9c|9e|a0|a2)\b", ins.op_str):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n-- alloc_mem_done post-ImolaCreateCh (0x639e63d0..0x639e6470) --")
for ins in md_thumb.disasm(fw[0x639e63d0 - BASE : 0x639e6470 - BASE], 0x639e63d0):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k15k_vcd_vtables_and_createch.sh
/tmp/k15k_vcd_vtables_and_createch.sh
