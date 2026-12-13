cat <<'EOF' > /tmp/k18d_enc_start_precheck.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = (fw_root / "nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_t = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_m = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 140))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii").replace("\n", "\\n") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

def disasm_t(title, va, length):
    print(f"\n=== {title} (0x{va:08x}..0x{va+length:08x}) ===")
    insns = list(md_t.disasm(fw[va - BASE : va - BASE + length], va))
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

print("=== 1. THUNK CHAIN 0x64719700 -> 0x63d5ea6c -> 0x63d5ea68 -> 0x63d5e1c8 -> 0x639f599c ===")
print(f"  stock word @ VA 0x64719700 (PA 0x04719700): 0x{struct.unpack_from('<I', fw, 0x64719700 - BASE)[0]:08x}")
for lbl, va, ln in [("0x63d5ea64..0x63d5ea74", 0x63d5ea64, 0x10), ("0x63d5e1c4..0x63d5e1d4", 0x63d5e1c4, 0x10)]:
    print(f"-- {lbl} --")
    for ins in md_t.disasm(fw[va - BASE : va - BASE + ln], va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n-- Scan action_start_command (0x639f599c..0x639f5d96) for any writes to r4/r6 or calls before create_imola_enc_start_param --")
for ins in md_t.disasm(fw[0x639f599c - BASE : 0x639f5d96 - BASE], 0x639f599c):
    if ins.mnemonic in ("bl", "blx") and not any(k in ins.op_str for k in ("0x63d60c70", "0x639fd0e4")):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
    elif any(k in ins.op_str for k in ("0x798", "0x7a0", "0x7a2", "0x7b0", "0x7b2")):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}  <<< dim ref")

disasm_t("2. create_imola_enc_start_param around picture_height (0x639f2090..0x639f2150)", 0x639f2090, 0xc0)

disasm_t("3. ImolaEncAPicture ENTRY (0x639e3080..0x639e3180) — PER-FRAME PARAMS", 0x639e3080, 0x100)

print("\n=== 4. vcd_firmware.bin: TAIL OF ENC_START VALIDATOR (0x118db0..0x118fa0) ===")
for ins in md_m.disasm(vcd[0x118db0:0x118fa0], 0x118db0):
    if ins.mnemonic in ("sltiu", "sltu", "slti", "beq", "bne", "beqz", "bnez", "jr", "jal", "addiu") or "0x30" in ins.op_str:
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k18d_enc_start_precheck.sh
/tmp/k18d_enc_start_precheck.sh
