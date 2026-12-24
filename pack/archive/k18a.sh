cat <<'EOF' > /tmp/k18a_enc_start_height.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
VCD_BASE = 0x80000000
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

words = array.array("I")
words.frombytes(fw[: len(fw) & ~3])

def find_pic_xrefs(target_va, lo_code=0x639d0000, hi_code=0x63d70000):
    hits = []
    for idx in range((lo_code - BASE) >> 2, (hi_code - BASE) >> 2):
        w = words[idx]
        pool_va = BASE + (idx << 2)
        add_va = (target_va - w - 4) & 0xFFFFFFFF
        if pool_va - 0x1010 <= add_va <= pool_va + 0x40 and (add_va & 1) == 0:
            off = add_va - BASE
            if 0 <= off <= len(fw) - 2 and (struct.unpack_from("<H", fw, off)[0] & 0xFF78) == 0x4478:
                hits.append(add_va)
    return hits

def disasm_thumb_ann(title, start_va, length):
    print(f"\n=== {title} (0x{start_va:08x}..0x{start_va+length:08x}) ===")
    insns = list(md_thumb.disasm(fw[start_va - BASE : start_va - BASE + length], start_va))
    for i, ins in enumerate(insns):
        note = ""
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            reg = ins.op_str.split(",")[0].strip()
            pc_al = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
            pva = pc_al + (int(mo.group(1), 0) if mo else 0)
            if BASE <= pva <= BASE + len(fw) - 4:
                val = struct.unpack_from("<I", fw, pva - BASE)[0]
                note = f"  ; pool=0x{val:08x}"
                for j in range(i + 1, min(len(insns), i + 5)):
                    if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                        tgt = (insns[j].address + 4 + val) & 0xFFFFFFFF
                        s = read_cstr(tgt)
                        note += f" -> 0x{tgt:08x}" + (f" '{s}'" if s else "")
                        break
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{note}")

print("=== 1. av-cam.bin: IMOLA ENC_START & ENC_A_PIC STRINGS ===")
for m in re.finditer(rb"[ -~]{6,}", fw[0x63f58d00 - BASE : 0x63f5a400 - BASE]):
    s = m.group().decode("ascii", "ignore")
    if re.search(r"(start|param|pic|size|height|width|crop|hsize|vsize|enc_a|sps|stride)", s, re.I):
        va = 0x63f58d00 + m.start()
        print(f"  0x{va:08x}: {s[:115]}")

print("\n=== 2. av-cam.bin: LOCATE action_start_command() & create_imola_enc_start_param() ===")
# Known string @ 0x63f591de: [IMLENCSTAT]action_start_command() create_imola_enc_start_param() param err
xrefs = find_pic_xrefs(0x63f591de)
print(f"  xrefs to 0x63f591de: {[f'0x{x:08x}' for x in xrefs]}")
for xr in xrefs[:1]:
    disasm_thumb_ann("action_start_command around create_imola_enc_start_param", xr - 0x70, 0x110)

# Also look for ImolaEncStart / ImolaEncAPicture strings in 0x63f4f800..0x63f56000
print("\n=== 3. av-cam.bin: ImolaEnc* API HANDLER STRINGS & XREFS ===")
for m in re.finditer(rb"\[(?:ENCHANDLER|IMLENC)[^\x00]{1,100}", fw[0x63f4f800 - BASE : 0x63f5a800 - BASE]):
    s = m.group().decode("ascii", "ignore").replace("\n", "\\n")
    if re.search(r"(Start|CreateCh|APic|Size|Width|Height|Crop|Enc)", s, re.I):
        va = 0x63f4f800 + m.start()
        xs = find_pic_xrefs(va)
        if xs:
            print(f"  0x{va:08x} xrefs={[f'0x{x:08x}' for x in xs[:3]]}: {s[:100]}")

print("\n=== 4. vcd_firmware.bin: REST OF CREATE_CH (0x118af0..0x118bc0) & ENC_START VALIDATOR SEARCH ===")
for ins in md_mips.disasm(vcd[0x118af0:0x118bc0], 0x118af0):
    print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")

# Find all readers of offset 0x138 (where 0x13c804 stored 0x007e9000 = 3840*2160) in vcd_firmware.bin
print("\n=== 5. vcd_firmware.bin: READERS OF 0x138($reg) (0x007e9000 FIELD) ===")
rd_hits = []
for p in range(0x070000, 0x16f000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x23 and (w & 0xFFFF) == 0x0138:
        rd_hits.append(p)
print(f"  lw *, 0x138(*) hits in 0x070000..0x16f000: {len(rd_hits)} -> {[f'0x{x:06x}' for x in rd_hits[:12]]}")
for p in rd_hits[:4]:
    ctx = " ; ".join(f"{x.mnemonic} {x.op_str}" for x in md_mips.disasm(vcd[p-4:p+12], p-4))
    print(f"    @0x{p:06x}: {ctx}")
PYEOF
EOF
chmod +x /tmp/k18a_enc_start_height.sh
/tmp/k18a_enc_start_height.sh
