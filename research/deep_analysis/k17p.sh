cat <<'EOF' > /tmp/k17p_pool_sizes_and_boot_timing.sh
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
                note = f"  ; pool@0x{pva:08x}=0x{val:08x}"
                for j in range(i + 1, min(len(insns), i + 5)):
                    if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                        tgt = (insns[j].address + 4 + val) & 0xFFFFFFFF
                        s = read_cstr(tgt)
                        note += f" -> 0x{tgt:08x}" + (f" '{s}'" if s else "")
                        break
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{note}")

print("=== 1. vcd_firmware.bin: REST OF 0x13c790..0x13c820 (WHERE $t5=0x007e9000 GOES) ===")
for ins in md_mips.disasm(vcd[0x13c790:0x13c820], 0x13c790):
    print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")

disasm_thumb_ann("2. av-cam.bin: 0x36f/0x371/0x370 POOL ALLOC CALLS (0x639e6180..0x639e62a0)", 0x639e6180, 0x120)
disasm_thumb_ann("3. av-cam.bin: 0x639e4890 (DMM ALLOC HELPER) & 0x63d60dd2 (PATH COPY)", 0x639e4890, 0x90)
disasm_thumb_ann("3b. av-cam.bin: 0x63d60dd2 (PATH COPY HELPER)", 0x63d60dd2, 0x30)

print("\n=== 4. av-cam.bin: imola_common::create_ch (0x639db6d4..0x639db8b0) — DOES IT BOOT FROM POWER_OFF? ===")
disasm_thumb_ann("imola_common::create_ch", 0x639db6d4, 0x1a0)

print("\n=== 5. av-cam.bin: CHECK IF 0x63f54023 ('/usr/codec/vcd_firmware.bin') HAS ANY OTHER REAL REF ===")
s_off = 0x63f54023 - BASE
print(f"  bytes @ 0x63f54023 (32 B): {fw[s_off:s_off+32]!r}")
for va in (0x639e5358, 0x639e549a, 0x639e8a56, 0x639e92f0, 0x639eb512):
    print(f"  -- around 0x{va:08x} --")
    for ins in md_thumb.disasm(fw[va - 10 - BASE : va + 10 - BASE], va - 10):
        mark = "  <<<" if ins.address == va else ""
        print(f"    0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")
PYEOF
EOF
chmod +x /tmp/k17p_pool_sizes_and_boot_timing.sh
/tmp/k17p_pool_sizes_and_boot_timing.sh
