cat <<'EOF' > /tmp/k17i_vcd_reload_and_pool_exact.sh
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
vcd_t = fw_root / "nflasha15_unpacked/codec/vcd_firmware_testing.bin"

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

def disasm_thumb_annotated(title, start_va, length):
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

print("=== 1. vcd_firmware.bin vs vcd_firmware_testing.bin ===")
print(f"  vcd_firmware.bin         : {len(vcd):,} B")
print(f"  vcd_firmware_testing.bin : {vcd_t.stat().st_size:,} B")

# 2. Rest of 0x639e5328 (load_firm IPC sender) + 0x63d55256 (buffer addr getter)
disasm_thumb_annotated("2. av-cam.bin: vcd_firmware LOADER (0x639e5348..0x639e5440)", 0x639e5348, 0xf8)
disasm_thumb_annotated("3. av-cam.bin: 0x63d55256 (FW BUFFER ADDR GETTER)", 0x63d55256, 0x30)

# 4. Identify what each of the 5 /usr/codec/vcd_firmware.bin xrefs is doing (nearby PIC strings)
print("\n=== 4. ALL 5 XREFS TO '/usr/codec/vcd_firmware.bin' (SURROUNDING LOG STRINGS) ===")
for va in (0x639e5358, 0x639e549a, 0x639e8a56, 0x639e92f0, 0x639eb512):
    lo = max(BASE, va - 0x80)
    insns = list(md_thumb.disasm(fw[lo - BASE : va + 0x100 - BASE], lo))
    strs = []
    for i, ins in enumerate(insns):
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            reg = ins.op_str.split(",")[0].strip()
            pc_al = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
            pva = pc_al + (int(mo.group(1), 0) if mo else 0)
            if BASE <= pva <= BASE + len(fw) - 4:
                val = struct.unpack_from("<I", fw, pva - BASE)[0]
                for j in range(i + 1, min(len(insns), i + 5)):
                    if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                        s = read_cstr((insns[j].address + 4 + val) & 0xFFFFFFFF)
                        if s and "imola_common_state.cpp" not in s:
                            strs.append(s)
                        break
    print(f"  0x{va:08x}: {list(dict.fromkeys(strs))[:8]}")

# 5. Strings in imola_common_state.cpp around POWER_OFF / ACTIVE_SLEEP / boot / shutdown
print("\n=== 5. av-cam.bin: IMOLA POWER / BOOT / SLEEP STATE STRINGS (0x63f53e50..0x63f54800) ===")
for m in re.finditer(rb"[ -~]{5,}", fw[0x63f53e50 - BASE : 0x63f54800 - BASE]):
    s = m.group().decode("ascii", "ignore")
    if re.search(r"(boot|load|power|sleep|unconfig|config|firm|init|close|down|reset|dmm|vcd)", s, re.I):
        print(f"  0x{0x63f53e50 + m.start():08x}: {s[:110]}")

# 6. vcd_firmware.bin: 0x1145b4 & 0x114734 (dyn_pool_mng plane/bank helpers)
for lbl, start, end in [("6a. vcd 0x1145b4..0x114680", 0x1145b4, 0x114680), ("6b. vcd 0x114734..0x1147f0", 0x114734, 0x1147f0)]:
    print(f"\n=== {lbl} ===")
    for off in range(start, end, 4):
        ins_l = list(md_mips.disasm(vcd[off:off+4], off))
        if ins_l:
            print(f"  0x{off:06x}: {ins_l[0].mnemonic:<10s} {ins_l[0].op_str}")
        else:
            w = struct.unpack_from("<I", vcd, off)[0]
            print(f"  0x{off:06x}: <raw 0x{w:08x}>")
PYEOF
EOF
chmod +x /tmp/k17i_vcd_reload_and_pool_exact.sh
/tmp/k17i_vcd_reload_and_pool_exact.sh
