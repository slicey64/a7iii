cat <<'EOF' > /tmp/k17n_sm_triggers_and_tmpbt.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = (fw_root / "nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()

md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

print("=== 1. av-cam.bin: ALL CALLERS OF 0x63d56fbc (load_fw) & 0x63d56f84 (vcd_exit) + 0x63d56fc0 / 0x63d56f88 ===")
code_len = (0x63d90000 - BASE) & ~1
hw = array.array("H")
hw.frombytes(fw[:code_len])

watch = {
    0x63d56fbc: "wrap_load_fw",
    0x63d56fc0: "wrap_load_fw_2",
    0x63d56f84: "wrap_vcd_exit",
    0x63d56f88: "wrap_vcd_exit_2",
    0x63d55570: "ev_5570",
    0x63d55576: "ev_5576",
    0x63d5557c: "ev_remove_ch_all_done",
    0x63d55582: "ev_5582",
    0x63d55588: "ev_5588",
    0x63d5558e: "ev_558e",
}
hits = {k: [] for k in watch}
for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0x9000) != 0x9000:
        continue
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s: imm -= (1 << 25)
    addr = BASE + (i << 1)
    t = (addr + 4 + imm) & 0xFFFFFFFF
    if t in hits:
        hits[t].append(addr)

for t, name in watch.items():
    print(f"  {name:<22s} (0x{t:08x}): {[f'0x{x:08x}' for x in hits[t][:10]]}")

# Also search for u32 function pointers to 0x63d56fbd / 0x63d56fc1 / 0x63d56f85 / 0x63d56f89
print("\n-- Function-pointer table refs to wrap_load_fw / wrap_vcd_exit --")
for lbl, va in [
    ("wrap_load_fw   (0x63d56fbd)", 0x63d56fbd),
    ("wrap_load_fw_2 (0x63d56fc1)", 0x63d56fc1),
    ("wrap_vcd_exit  (0x63d56f85)", 0x63d56f85),
    ("wrap_vcd_exit2 (0x63d56f89)", 0x63d56f89),
]:
    pat = struct.pack("<I", va)
    ptrs = []
    q = 0
    while True:
        j = fw.find(pat, q)
        if j == -1: break
        ptrs.append(BASE + j)
        q = j + 4
    print(f"  {lbl}: {[f'0x{x:08x}' for x in ptrs[:8]]}")

print("\n=== 2. av-cam.bin: imola_common_sm EVENT DISPATCHERS (0x63d572ec..0x63d574c0) ===")
for lbl, start, length in [
    ("ev_5570 -> 0x63d572ec", 0x63d572ec, 0x64),
    ("ev_5576 -> 0x63d57350", 0x63d57350, 0x4e),
    ("ev_remove_ch_all_done -> 0x63d5739e", 0x63d5739e, 0x4e),
    ("ev_5582 -> 0x63d573ec", 0x63d573ec, 0x52),
    ("ev_5588 -> 0x63d5743e", 0x63d5743e, 0x62),
    ("ev_558e -> 0x63d574a0", 0x63d574a0, 0x50),
]:
    print(f"\n-- {lbl} --")
    for ins in md_thumb.disasm(fw[start - BASE : start + length - BASE], start):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 3. av-cam.bin: CALLER CONTEXT FOR ev_5570 / ev_5582 / ev_5588 / ev_558e ===")
def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 120))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii").replace("\n", "\\n") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

for t in (0x63d55570, 0x63d55582, 0x63d55588, 0x63d5558e):
    for ca in hits[t][:2]:
        lo = max(BASE, ca - 0x50)
        insns = list(md_thumb.disasm(fw[lo - BASE : ca + 0x30 - BASE], lo))
        strs = []
        for idx, ins in enumerate(insns):
            if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
                reg = ins.op_str.split(",")[0].strip()
                pc_al = (ins.address + 4) & ~3
                mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
                pva = pc_al + (int(mo.group(1), 0) if mo else 0)
                if BASE <= pva <= BASE + len(fw) - 4:
                    val = struct.unpack_from("<I", fw, pva - BASE)[0]
                    for j in range(idx + 1, min(len(insns), idx + 5)):
                        if insns[j].mnemonic.startswith("add") and insns[j].op_str.replace(" ", "") == f"{reg},pc":
                            s = read_cstr((insns[j].address + 4 + val) & 0xFFFFFFFF)
                            if s: strs.append(s)
                            break
        print(f"  {watch[t]} caller @ 0x{ca:08x}: nearby_strings={list(dict.fromkeys(strs))[:5]}")

print("\n=== 4. vcd_firmware.bin: CONTEXT AROUND 0x9000 (36864) AT 0x096810 & 0x13c730 ===")
for addr in (0x096810, 0x13c730):
    print(f"-- 0x{addr:06x} --")
    for ins in md_mips.disasm(vcd[addr - 0x18 : addr + 0x20], addr - 0x18):
        mark = "  <<<" if ins.address == addr else ""
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 5. SEARCH FOR tmp_bt MOUNT DEFINITION IN initrd / nflasha3 / nflasha15 ===")
for p in fw_root.rglob("*"):
    if not p.is_file() or p.stat().st_size > 2 * 1024 * 1024:
        continue
    try:
        raw = p.read_bytes()
    except OSError:
        continue
    if b"tmp_bt" in raw and p.name != "startBTCore.sh":
        rel = p.relative_to(fw_root)
        matches = [m.group().decode("ascii", "ignore") for m in re.finditer(rb"[ -~]{0,40}tmp_bt[ -~]{0,60}", raw)]
        print(f"  {rel}: {matches[:6]}")
PYEOF
EOF
chmod +x /tmp/k17n_sm_triggers_and_tmpbt.sh
/tmp/k17n_sm_triggers_and_tmpbt.sh
