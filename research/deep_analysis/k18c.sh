cat <<'EOF' > /tmp/k18c_enc_start_hook_and_vcd.sh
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

code_len = (0x63d90000 - BASE) & ~1
hw = array.array("H")
hw.frombytes(fw[:code_len])

def find_branch_callers(targets):
    out = {t: [] for t in targets}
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
        if t in out:
            out[t].append((addr, "BL" if (h2 & 0x4000) else "B.W"))
    return out

print("=== 1. av-cam.bin: LOCATE action_start_command PROLOGUE & .DATA HOOK SLOT ===")
# Walk back from 0x639f59da to find push {... lr}
prologues = []
for ins in md_t.disasm(fw[0x639f5940 - BASE : 0x639f5a00 - BASE], 0x639f5940):
    if ins.mnemonic.startswith("push") and "lr" in ins.op_str:
        prologues.append(ins.address)
    if ins.address <= 0x639f59c8:
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
print(f"  prologues found: {[f'0x{x:08x}' for x in prologues]}")

# Trace callers + thunks + .data function pointers for action_start_command (and also ImolaEncStart's OPA copy/IPC helpers)
seeds = list(prologues)
seen = set(seeds)
frontier = list(seeds)
for depth in range(4):
    if not frontier:
        break
    res = find_branch_callers(frontier)
    nxt = []
    for t, cl in res.items():
        if cl:
            print(f"  depth {depth}: callers of 0x{t:08x} -> {[(f'0x{a:08x}', k) for a, k in cl[:8]]}")
        for a, k in cl:
            # Check for `ldr r0, [r0]; b.w` thunk (2 bytes earlier) or direct `b.w` wrapper
            cands = [a]
            if a - 2 >= BASE and struct.unpack_from("<H", fw, a - 2 - BASE)[0] == 0x6800:
                cands.append(a - 2)
            for c in cands:
                if c not in seen:
                    seen.add(c)
                    nxt.append(c)
    frontier = nxt

print("\n-- .data pointers to any address in action_start_command thunk chain --")
for va in sorted(seen):
    pat = struct.pack("<I", va | 1)
    q = 0x64600000 - BASE
    hits = []
    while True:
        j = fw.find(pat, q)
        if j == -1: break
        hits.append(BASE + j)
        q = j + 4
    if hits:
        print(f"  VA 0x{va|1:08x} referenced at .data {[f'0x{h:08x}' for h in hits]}")

print("\n=== 2. av-cam.bin: ALL ACCESSES TO [r5, #0x798..0x7a8] IN create_imola_enc_start_param (0x639f12bc..0x639f2400) ===")
for ins in md_t.disasm(fw[0x639f12bc - BASE : 0x639f2400 - BASE], 0x639f12bc):
    if any(k in ins.op_str for k in ("0x798", "0x79c", "0x79e", "0x7a0", "0x7a2", "0x7a4", "0x7a6", "#0x870", "#0xf00")):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n-- Also check what writes to [rX, #0x7a0] / [rX, #0x7a2] in enc/imola_enc_*.cpp (0x639f0000..0x639f9000) --")
for ins in md_t.disasm(fw[0x639f0000 - BASE : 0x639f9000 - BASE], 0x639f0000):
    if ins.mnemonic.startswith("str") and any(k in ins.op_str for k in ("0x798", "0x7a0", "0x7a2")):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 3. av-cam.bin: encode_picture_loop -> ImolaEncAPicture (0x639f7530..0x639f7644) ===")
for ins in md_t.disasm(fw[0x639f7530 - BASE : 0x639f7648 - BASE], 0x639f7530):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 4. vcd_firmware.bin: ENC_START VALIDATOR & ANY HEIGHT/SIZE CHECKS AROUND 0x118bc0..0x11a200 ===")
# Scan 0x118bc0..0x11b000 for 0x30xx error returns or sltiu with imm >= 0x400 or lhu/lw reading +0x10/+0x14/+0x18
insns_m = list(md_m.disasm(vcd[0x118bc0:0x11a800], 0x118bc0))
print("-- sltiu / error-code (0x30xx..0x3xxx) hits in 0x118bc0..0x11a800 --")
for i, ins in enumerate(insns_m):
    if ins.mnemonic == "sltiu":
        m = re.search(r"0x([0-9a-fA-F]+)$", ins.op_str)
        if m and int(m.group(1), 16) >= 0x100:
            ctx = " ; ".join(f"{insns_m[j].mnemonic} {insns_m[j].op_str}" for j in range(max(0, i-3), min(len(insns_m), i+3)))
            print(f"  @0x{ins.address:06x}: {ctx}")

print("\n-- Also dump 0x118bc0..0x118db0 (immediately after CREATE_CH validator) --")
for ins in md_m.disasm(vcd[0x118bc0:0x118db0], 0x118bc0):
    print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k18c_enc_start_hook_and_vcd.sh
/tmp/k18c_enc_start_hook_and_vcd.sh
