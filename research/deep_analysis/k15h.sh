cat <<'EOF' > /tmp/k15h_vcd_gate_and_codec_open.sh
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

def read_cstr(buf, off):
    if not (0 <= off < len(buf)):
        return None
    end = buf.find(b"\x00", off, min(len(buf), off + 140))
    if end == -1 or end - off < 3:
        return None
    raw = buf[off:end]
    if all(32 <= b < 127 or b in (9, 10, 13) for b in raw):
        return raw.decode("ascii").replace("\n", "\\n")
    return None

def disasm_thumb_fn(title, start_va, max_len):
    print(f"\n=== {title} @ 0x{start_va:08x} ===")
    insns = list(md_thumb.disasm(fw[start_va - BASE : start_va - BASE + max_len], start_va))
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
                for j in range(i + 1, min(len(insns), i + 4)):
                    if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                        tgt = (insns[j].address + 4 + val) & 0xFFFFFFFF
                        s = read_cstr(fw, tgt - BASE)
                        note += f" -> pic=0x{tgt:08x}" + (f" '{s}'" if s else "")
                        break
                else:
                    s = read_cstr(fw, val - BASE)
                    if s:
                        note += f" '{s}'"
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{note}")
        if ins.mnemonic.startswith("pop") and "pc" in ins.op_str:
            break
        if ins.mnemonic == "bx" and ins.op_str.strip() == "lr":
            break

print("=== 1. vcd_firmware.bin MIPS32 AROUND 0x0c53fc (<=4096 x <=2304) ===")
for ins in md_mips.disasm(vcd[0x0c53a0:0x0c5460], 0x0c53a0):
    mark = "  <<<" if ins.address in (0x0c53fc, 0x0c5400) else ""
    print(f"  0x{ins.address:06x}: {ins.bytes.hex():<8s} {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 2. vcd_firmware.bin MIPS32 AROUND 0x115410 (sltiu 0xf1 = <=240) & 0x00ea1c (sltiu 0x1001) ===")
for label, start, length in [("0x115410", 0x1153e0, 0x70), ("0x00ea1c", 0x00e9f0, 0x60)]:
    print(f"-- {label} --")
    for ins in md_mips.disasm(vcd[start:start+length], start):
        print(f"  0x{ins.address:06x}: {ins.bytes.hex():<8s} {ins.mnemonic:<10s} {ins.op_str}")

disasm_thumb_fn("3. open->0x636862e0 (POOL=0x08700f00)", 0x636862e0, 0x90)
disasm_thumb_fn("4. open->0x636898d0 (target_size_x/y)", 0x636898d0, 0x15c)
disasm_thumb_fn("5. open->0x63689a2c (picture quality / qos)", 0x63689a2c, 0x260)
disasm_thumb_fn("6. sfmc_enc_codec_video::open (0x6368b8b0..ret)", 0x6368b8b0, 0x140)
PYEOF
EOF
chmod +x /tmp/k15h_vcd_gate_and_codec_open.sh
/tmp/k15h_vcd_gate_and_codec_open.sh
