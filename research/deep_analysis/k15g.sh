cat <<'EOF' > /tmp/k15g_limits_and_open_callees.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== 1. vcd_firmware.bin ALIGNED MIPS32 IMMEDIATE SCAN (<=2160, <=2176, <=3840, MB CAPS) ===")
# MIPS I-type opcodes: 0x09 addiu, 0x0a slti, 0x0b sltiu, 0x0d ori
watch_imms = {
    0x0871: "2161 (h<=2160)",
    0x0880: "2176 (aligned 4K H)",
    0x0881: "2177 (h<=2176)",
    0x0f01: "3841 (w<=3840)",
    0x1001: "4097 (w<=4096)",
    0x7e90: "32400 (4K MBs)",
    0x7e91: "32401 (<=32400 MBs)",
    0x7f80: "32640 (240x136 MBs)",
    0x7f81: "32641 (<=32640 MBs)",
}
mips_ops = {0x09: "addiu", 0x0a: "slti", 0x0b: "sltiu", 0x0d: "ori"}
hits_by_imm = {k: [] for k in watch_imms}

for off in range(0, len(vcd) - 3, 4):
    w = struct.unpack_from("<I", vcd, off)[0]
    imm = w & 0xFFFF
    if imm in watch_imms:
        op = (w >> 26) & 0x3F
        if op in mips_ops:
            hits_by_imm[imm].append((off, w))

for imm, label in watch_imms.items():
    hl = hits_by_imm[imm]
    print(f"  0x{imm:04x} [{label:<20s}]: {len(hl)} aligned I-type hits")
    for off, w in hl[:6]:
        lo = max(0, off - 8)
        hi = min(len(vcd), off + 12)
        ins_txt = " ; ".join(f"{ins.mnemonic} {ins.op_str}" for ins in md_mips.disasm(vcd[lo:hi], lo))
        print(f"    @0x{off:06x}: {ins_txt}")

print("\n=== 2. vcd_firmware.bin SLTIU 136 (0x88, <=135 MB rows) & 135 (0x87) NEAR ENCODE CODE ===")
# Filter sltiu/slti specifically for 0x87/0x88/0x89/0xf0/0xf1 to keep noise low
for imm, lbl in [(0x87, "135 MB rows"), (0x88, "136 (<=135 MB rows)"), (0x89, "137 (<=136 MB rows)"), (0xf1, "241 (<=240 MB cols)")]:
    hl = []
    for off in range(0, len(vcd) - 3, 4):
        w = struct.unpack_from("<I", vcd, off)[0]
        if (w & 0xFFFF) == imm and ((w >> 26) & 0x3F) in (0x0a, 0x0b):
            hl.append(off)
    print(f"  slti/sltiu 0x{imm:02x} [{lbl:<20s}]: {len(hl)} hits -> {[f'0x{x:06x}' for x in hl[:10]]}")

print("\n=== 3. av-cam.bin DMM POOL TABLE AROUND 0x64742eec (0x36f) & 0x64742fdc (0x370) ===")
def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 80))
    if e == -1 or e - o < 2:
        return None
    b = fw[o:e]
    return b.decode("ascii") if all(32 <= c < 127 for c in b) else None

for va in range(0x64742ec0, 0x64743040, 16):
    o = va - BASE
    w0, w1, w2, w3 = struct.unpack_from("<4I", fw, o)
    s3 = read_cstr(w3)
    s1 = read_cstr(w1)
    note = f"  str='{s3}'" if s3 else (f"  str1='{s1}'" if s1 else "")
    print(f"  0x{va:08x}: {w0:08x} {w1:08x} {w2:08x} {w3:08x}{note}")

print("\n-- Also dump 0x63f99540..0x63f99700 strings --")
for m in re.finditer(rb"[ -~]{4,}", fw[0x63f99540 - BASE : 0x63f99700 - BASE]):
    print(f"  0x{0x63f99540 + m.start():08x}: {m.group().decode('ascii')}")

print("\n=== 4. av-cam.bin CALLEES OF sfmc_enc_timing::setup & sfmc_enc_codec_video::open ===")
callees = [
    ("setup->0x636affd4", 0x636affd4, 0x240),
    ("setup->0x63c48d9c", 0x63c48d9c, 0x100),
    ("setup->0x636938e4", 0x636938e4, 0x180),
    ("setup->0x6369386c", 0x6369386c, 0x80),
    ("setup->0x63c4b914", 0x63c4b914, 0x200),
    ("open->0x63689624",  0x63689624, 0x60),
    ("open->0x636892f0",  0x636892f0, 0x130),
    ("open->0x63689680",  0x63689680, 0x94),
    ("open->0x63689714",  0x63689714, 0x1c0),
    ("open->0x63689420",  0x63689420, 0x134),
    ("open->0x636862e0",  0x636862e0, 0x200),
    ("open->0x63689554",  0x63689554, 0xd0),
    ("open->0x63689a2c",  0x63689a2c, 0x280),
    ("open->0x636898d0",  0x636898d0, 0x160),
    ("open->0x63689fa8",  0x63689fa8, 0x240),
    ("open->0x6368b72c",  0x6368b72c, 0xc8),
]
imm_re = re.compile(r"#0x(?:870|871|880|f00|f01|438|780|2d0|500)\b", re.I)

for label, va, ln in callees:
    insns = list(md_thumb.disasm(fw[va - BASE : va - BASE + ln], va))
    imm_hits = []
    str_hits = []
    for i, ins in enumerate(insns):
        if imm_re.search(ins.op_str):
            imm_hits.append(f"0x{ins.address:08x}: {ins.mnemonic} {ins.op_str}")
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            reg = ins.op_str.split(",")[0].strip()
            pc_al = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
            pva = pc_al + (int(mo.group(1), 0) if mo else 0)
            if BASE <= pva <= BASE + len(fw) - 4:
                val = struct.unpack_from("<I", fw, pva - BASE)[0]
                if val in (0x870, 0x871, 0xf00, 0x08700f00, 0x63e08b3c, 0x63e08b4c):
                    imm_hits.append(f"0x{ins.address:08x}: POOL=0x{val:08x}")
                for j in range(i + 1, min(len(insns), i + 4)):
                    if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                        tgt = (insns[j].address + 4 + val) & 0xFFFFFFFF
                        s = read_cstr(tgt)
                        if s:
                            str_hits.append(s)
                        break
    if imm_hits or str_hits:
        print(f"  {label:<20s}: imm={imm_hits[:4]}  strs={list(dict.fromkeys(str_hits))[:4]}")
    else:
        print(f"  {label:<20s}: (no imm/str hits)")
PYEOF
EOF
chmod +x /tmp/k15g_limits_and_open_callees.sh
/tmp/k15g_limits_and_open_callees.sh
