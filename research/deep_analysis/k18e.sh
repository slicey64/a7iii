cat <<'EOF' > /tmp/k18e_enc_start_write_and_avc_check.sh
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

# 1. action_start_command: what happens to r5 (event*) and r6 (enc_param*) before create_imola_enc_start_param?
disasm_t("1. action_start_command BODY (0x639f59d0..0x639f5b10)", 0x639f59d0, 0x140)

# 2. Check helper 0x639f1264 (called at 0x639f5ade) and action_initialize_command (0x639f5740..0x639f5800)
disasm_t("2a. Helper 0x639f1264 (called before skip_slice_data)", 0x639f1264, 0x58)
disasm_t("2b. action_initialize_command (0x639f5740..0x639f5800)", 0x639f5740, 0xc0)

# 3. Check where enc_param+0x798..0x7a4 gets written inside 0x63d5c000..0x63d5d500 (methods on enc_param)
print("\n=== 3. enc_param WRITERS TO 0x790..0x7c0 IN 0x63d5b000..0x63d5e000 ===")
for ins in md_t.disasm(fw[0x63d5b000 - BASE : 0x63d5e000 - BASE], 0x63d5b000):
    if any(k in ins.op_str for k in ("0x790", "0x794", "0x798", "0x79c", "0x7a0", "0x7a2", "0x7a4", "#0x700")):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

# 4. vcd_firmware.bin: codec-specific ENC_START validators (0x118f94..0x1193e8)
print("\n=== 4. vcd_firmware.bin: CODEC ENC_START VALIDATORS (0x118f94..0x1193e8) — ANY SIZE/MB/LEVEL CHECKS ===")
insns_m = list(md_m.disasm(vcd[0x118f94:0x1193e8], 0x118f94))
for i, ins in enumerate(insns_m):
    if ins.mnemonic in ("sltiu", "sltu", "slti"):
        m = re.search(r"0x([0-9a-fA-F]+)$", ins.op_str)
        val = int(m.group(1), 16) if m else 0
        if val >= 0x40 or ins.mnemonic == "sltu":
            ctx = " ; ".join(f"{insns_m[j].mnemonic} {insns_m[j].op_str}" for j in range(max(0, i-2), min(len(insns_m), i+3)))
            print(f"  @0x{ins.address:06x}: {ctx}")
PYEOF
EOF
chmod +x /tmp/k18e_enc_start_write_and_avc_check.sh
/tmp/k18e_enc_start_write_and_avc_check.sh
