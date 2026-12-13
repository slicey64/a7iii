cat <<'EOF' > /tmp/k17o_vcd_7e9000_and_sm.sh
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

def vcd_cstr(off):
    if not (0 <= off < len(vcd)):
        return None
    e = vcd.find(b"\x00", off, min(len(vcd), off + 140))
    if e == -1 or e - off < 3:
        return None
    b = vcd[off:e]
    return b.decode("ascii") if all(32 <= c < 127 for c in b) else None

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 140))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii").replace("\n", "\\n") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

print("=== 1. vcd_firmware.bin: IDENTIFY 0x13c720 (0x007e9000 = 3840*2160) & NEARBY FILES ===")
# Find nearby string refs in 0x13b000..0x13e000
files_near = []
for p in range(0x13b000, 0x13e000, 4):
    w = struct.unpack_from("<I", vcd, p)[0]
    if ((w >> 26) & 0x3F) == 0x09:
        lo, rs = w & 0xFFFF, (w >> 21) & 0x1F
        for q in range(p - 4, max(0x13b000, p - 32), -4):
            wq = struct.unpack_from("<I", vcd, q)[0]
            if ((wq >> 26) & 0x3F) == 0x0f and ((wq >> 16) & 0x1F) == rs:
                hi = wq & 0xFFFF
                lo_s = lo - 0x10000 if lo >= 0x8000 else lo
                va = ((hi << 16) + lo_s) & 0xFFFFFFFF
                if 0x8016f000 <= va < 0x801a0000:
                    s = vcd_cstr(va - VCD_BASE)
                    if s and (".cxx" in s or ".h" in s or ".c" in s):
                        files_near.append((p, s))
                break
seen = set()
for p, s in files_near:
    if s not in seen:
        seen.add(s)
        print(f"  file near 0x{p:06x}: {s}")

print("\n-- Disasm 0x13c6f0..0x13c790 --")
for ins in md_mips.disasm(vcd[0x13c6f0:0x13c790], 0x13c6f0):
    print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 2. vcd_firmware.bin: FULL-CODE SCAN FOR lui+ori/addiu LOADING 3840*2160 (0x7e9000) / 3840*2176 (0x7f8000) / 2160 (0x870) ===")
targets32 = {
    0x007e9000: "3840*2160",
    0x007f8000: "3840*2176",
    0x00bdd800: "3840*2160*1.5",
    0x00870000: "2160<<16",
}
hits32 = []
for p in range(0, 0x16f000 - 20, 4):
    w0 = struct.unpack_from("<I", vcd, p)[0]
    if ((w0 >> 26) & 0x3F) != 0x0f:
        continue
    hi = w0 & 0xFFFF
    rt = (w0 >> 16) & 0x1F
    if hi not in (0x007e, 0x007f, 0x0080, 0x00bd, 0x00be, 0x0087):
        continue
    if hi == 0x0087:
        hits32.append((p, 0x00870000, "2160<<16 (lui)"))
        continue
    for step in (4, 8, 12, 16):
        w1 = struct.unpack_from("<I", vcd, p + step)[0]
        op1 = (w1 >> 26) & 0x3F
        if op1 in (0x09, 0x0d) and ((w1 >> 21) & 0x1F) == rt:
            lo = w1 & 0xFFFF
            val = ((hi << 16) | lo) if op1 == 0x0d else (((hi << 16) + (lo - 0x10000 if lo >= 0x8000 else lo)) & 0xFFFFFFFF)
            if val in targets32:
                hits32.append((p, val, targets32[val]))
            break
print(f"  32-bit constant hits ({len(hits32)}): {[(f'0x{a:06x}', f'0x{v:08x}', l) for a, v, l in hits32[:15]]}")

print("\n=== 3. av-cam.bin: imola_common_sm BOOT & EXIT STATE MACHINE CALLERS ===")
# Inspect 0x64717920..0x64717960 (around wrap_load_fw_2 @ 0x6471793c) and 0x64717c00..0x64717c38 (around wrap_vcd_exit2 @ 0x64717c18)
for lbl, lo, hi in [("around wrap_load_fw_2 (0x6471793c)", 0x64717920, 0x64717960),
                    ("around wrap_vcd_exit2 (0x64717c18)", 0x64717c00, 0x64717c38)]:
    print(f"-- {lbl} --")
    for va in range(lo, hi, 4):
        w = struct.unpack_from("<I", fw, va - BASE)[0]
        mark = "  <<<" if va in (0x6471793c, 0x64717c18) else ""
        print(f"  0x{va:08x}: 0x{w:08x}{mark}")

# Find who calls imola_common.cpp boot / create_ch / remove_ch (0x639db700..0x639dbe80)
print("\n=== 4. av-cam.bin: imola_common.cpp FUNCTIONS & THEIR CALLERS (0x639db6c0..0x639dbf00) ===")
# Find all Thumb push prologues in 0x639db6c0..0x639dbf00 and nearby log strings
insns = list(md_thumb.disasm(fw[0x639db6c0 - BASE : 0x639dbf00 - BASE], 0x639db6c0))
funcs = []
cur_fn = None
cur_strs = []
for i, ins in enumerate(insns):
    if ins.mnemonic.startswith("push") and "lr" in ins.op_str:
        if cur_fn is not None:
            funcs.append((cur_fn, list(dict.fromkeys(cur_strs))))
        cur_fn = ins.address
        cur_strs = []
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
                    if s and "imola_common.cpp" not in s:
                        cur_strs.append(s)
                    break
if cur_fn is not None:
    funcs.append((cur_fn, list(dict.fromkeys(cur_strs))))

# Find BL callers in av-cam.bin for each discovered imola_common.cpp function
fn_set = {f for f, _ in funcs}
code_len = (0x63d90000 - BASE) & ~1
hw = array.array("H")
hw.frombytes(fw[:code_len])
fn_callers = {f: [] for f in fn_set}
for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) != 0xD000:
        continue
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s: imm -= (1 << 25)
    addr = BASE + (i << 1)
    t = (addr + 4 + imm) & 0xFFFFFFFF
    if t in fn_callers:
        fn_callers[t].append(addr)

for f, strs in funcs:
    print(f"  fn 0x{f:08x} callers={[f'0x{x:08x}' for x in fn_callers[f][:6]]}")
    if strs:
        print(f"    strings: {strs[:5]}")

print("\n=== 5. av-cam.bin: IMOLA 0x36f/0x370/0x371 POOL SIZES IN alloc_mem_done (0x639e60a0..0x639e6280) ===")
for ins in md_thumb.disasm(fw[0x639e60a0 - BASE : 0x639e6280 - BASE], 0x639e60a0):
    if ins.mnemonic in ("movw", "movt", "bl", "ldr", "str") and not any(k in ins.op_str for k in ("0x63d60c70", "0x639fd0e4")):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k17o_vcd_7e9000_and_sm.sh
/tmp/k17o_vcd_7e9000_and_sm.sh
