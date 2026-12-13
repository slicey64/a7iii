cat <<'EOF' > /tmp/k18b_enc_start_struct_and_hook.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 140))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii").replace("\n", "\\n") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

def disasm_ann(title, start_va, length):
    print(f"\n=== {title} (0x{start_va:08x}..0x{start_va+length:08x}) ===")
    insns = list(md.disasm(fw[start_va - BASE : start_va - BASE + length], start_va))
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

# 1. ImolaEncStart entry + InputCrop/InputHSize/InputVSize/InputBufferWidth offsets
disasm_ann("1a. ImolaEncStart ENTRY (0x639e09b0..0x639e0a60)", 0x639e09b0, 0xb0)
disasm_ann("1b. ImolaEncStart LOGGING OF InputCrop/HSize/VSize/BufferWidth (0x639e0da0..0x639e0ef0)", 0x639e0da0, 0x150)

# 2. create_imola_enc_start_param entry (0x639f12bc..0x639f1420)
disasm_ann("2. create_imola_enc_start_param ENTRY (0x639f12bc..0x639f1420)", 0x639f12bc, 0x164)

# 3. Find BL/B.W callers of ImolaEncStart (0x639e09b0) & action_start_command entry + .data table pointers
print("\n=== 3. CALLERS & .DATA TABLE HOOK SLOTS FOR ImolaEncStart / action_start_command ===")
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

# Find start of action_start_command by walking back from 0x639f59da to push prologue
act_start_fn = None
for ins in md.disasm(fw[0x639f59a0 - BASE : 0x639f5a10 - BASE], 0x639f59a0):
    if ins.mnemonic.startswith("push") and "lr" in ins.op_str:
        act_start_fn = ins.address
print(f"  action_start_command prologue candidate: 0x{act_start_fn:08x}" if act_start_fn else "  action_start_command prologue not found")

c1 = find_branch_callers([0x639e09b0, 0x639f12bc] + ([act_start_fn] if act_start_fn else []))
for t, cl in c1.items():
    print(f"  callers of 0x{t:08x}: {[(f'0x{a:08x}', k) for a, k in cl[:10]]}")

# Follow 2 levels of B.W thunks from action_start_command into .data function-pointer tables
if act_start_fn:
    thunks = [act_start_fn]
    for _ in range(3):
        nxt = []
        for a, _ in find_branch_callers(thunks).get(thunks[-1], []):
            pass
        all_c = find_branch_callers(thunks)
        for t, cl in all_c.items():
            for a, k in cl:
                # Check if a-2 is `ldr r0, [r0]` (0x6800) thunk or direct b.w wrapper
                cand = a - 2 if struct.unpack_from("<H", fw, a - 2 - BASE)[0] == 0x6800 else a
                if cand not in thunks:
                    nxt.append(cand)
        if not nxt:
            break
        thunks.extend(nxt)
    print(f"  action_start_command thunk chain: {[f'0x{x:08x}' for x in thunks]}")
    for th in thunks:
        pat = struct.pack("<I", th | 1)
        hits = []
        q = 0x64600000 - BASE
        while True:
            j = fw.find(pat, q)
            if j == -1: break
            hits.append(BASE + j)
            q = j + 4
        if hits:
            print(f"  .data ptrs to 0x{th|1:08x}: {[f'0x{x:08x}' for x in hits]}")

# 4. Also check ImolaEncStart internal call / vtable inside 0x639e0a60..0x639e0c60 or where ImolaEncAPicture lives
print("\n=== 4. encode_picture_loop -> enc_a_picture (0x639f7640..0x639f7710) ===")
disasm_ann("encode_picture_loop around enc_a_picture", 0x639f7640, 0xd0)
PYEOF
EOF
chmod +x /tmp/k18b_enc_start_struct_and_hook.sh
/tmp/k18b_enc_start_struct_and_hook.sh
