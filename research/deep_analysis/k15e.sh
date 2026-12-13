cat <<'EOF' > /tmp/k15e_startparam_and_pools.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    off = va - BASE
    end = fw.find(b"\x00", off, min(len(fw), off + 160))
    if end == -1 or end - off < 3:
        return None
    raw = fw[off:end]
    if all(32 <= b < 127 or b in (9, 10, 13) for b in raw):
        return raw.decode("ascii").replace("\n", "\\n")
    return None

def scan_pic_strings(start_va, length):
    insns = list(md.disasm(fw[start_va - BASE : start_va - BASE + length], start_va))
    out = []
    for i, ins in enumerate(insns):
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            reg = ins.op_str.split(",")[0].strip()
            pc_al = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
            pva = pc_al + (int(mo.group(1), 0) if mo else 0)
            if not (BASE <= pva <= BASE + len(fw) - 4):
                continue
            val = struct.unpack_from("<I", fw, pva - BASE)[0]
            # Check for subsequent `add reg, pc`
            found = None
            for j in range(i + 1, min(len(insns), i + 5)):
                if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                    tgt = (insns[j].address + 4 + val) & 0xFFFFFFFF
                    s = read_cstr(tgt)
                    if s:
                        found = (ins.address, tgt, s)
                    break
            if not found:
                s = read_cstr(val)
                if s:
                    found = (ins.address, val, s)
            if found:
                out.append(found)
    return insns, out

print("=== 1. create_imola_enc_start_param (0x639f12bc..0x639f1e78) GEOMETRY ACCESSES & ERROR STRINGS ===")
insns, pstrs = scan_pic_strings(0x639f12bc, 0x639f1e78 - 0x639f12bc)
geom_re = re.compile(r"#0x(?:6ec|6ee|798|79a|79c|79e|7a0|7a2|7a4|7a6|7a8|7aa|7e0)\b", re.I)
print("-- Geometry/config field loads (0x6ec/6ee/798..7aa/7e0): --")
shown = set()
for idx, ins in enumerate(insns):
    if geom_re.search(ins.op_str):
        for j in range(max(0, idx - 1), min(len(insns), idx + 4)):
            if j not in shown:
                shown.add(j)
                mark = "  <<<" if j == idx else ""
                print(f"  0x{insns[j].address:08x}: {insns[j].mnemonic:<10s} {insns[j].op_str}{mark}")

print("\n-- Resolved PIC strings in create_imola_enc_start_param (0x639f12bc..0x639f1e78): --")
seen_s = set()
for pc, tgt, s in pstrs:
    if (pc, s) not in seen_s:
        seen_s.add((pc, s))
        print(f"  0x{pc:08x} -> 0x{tgt:08x}: {s}")

print("\n-- Tail of create_imola_enc_start_param (0x639f1c80..0x639f1e78): --")
for ins in md.disasm(fw[0x639f1c80 - BASE : 0x639f1e78 - BASE], 0x639f1c80):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 2. RESOLVED PIC STRINGS IN alloc_mem_done (0x639e6158..0x639e6710) & EncStart CALLER ===")
for title, va, ln in [
    ("alloc_mem_done", 0x639e6158, 0x5b8),
    ("EncStart caller", 0x639f5d00, 0x160),
    ("action_open_command", 0x639f45c4, 0x360),
]:
    _, strs = scan_pic_strings(va, ln)
    print(f"\n-- {title} @ 0x{va:08x} --")
    for pc, tgt, s in strs:
        print(f"  0x{pc:08x} -> 0x{tgt:08x}: {s}")

print("\n=== 3. IMOLA POOL ALLOCATORS 0x639e4890 (0x36f/0x370/0x371) & 0x639e4f64 ===")
for title, va, ln in [("0x639e4890", 0x639e4890, 0x120), ("0x639e4f64", 0x639e4f64, 0xb0)]:
    ins_l, strs = scan_pic_strings(va, ln)
    print(f"\n-- {title} disasm --")
    for ins in ins_l:
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
    if strs:
        print(f"  strings: {strs}")

print("\n=== 4. vcd_firmware.bin CONTEXT AROUND need_size <= allocated_size (0x189260) & h_sb/v_sb (0x172dd0) ===")
all_strs = [(m.start(), m.group().decode("ascii", "ignore")) for m in re.finditer(rb"[ -~]{4,}", vcd)]
for anc in ["need_size <= allocated_size", "h_sb > 2", "CreateCh", "EncStart", "enc_start_param"]:
    idxs = [i for i, (_, s) in enumerate(all_strs) if anc in s]
    print(f"\n-- VCD anchor '{anc}' (hits={len(idxs)}) --")
    for idx in idxs[:2]:
        for j in range(max(0, idx - 8), min(len(all_strs), idx + 12)):
            off, s = all_strs[j]
            mark = "  <<<" if j == idx else ""
            print(f"  0x{off:06x}: {s[:130]}{mark}")
PYEOF
EOF
chmod +x /tmp/k15e_startparam_and_pools.sh
/tmp/k15e_startparam_and_pools.sh
