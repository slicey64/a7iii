cat <<'EOF' > /tmp/k17j_vcd_lifecycle_and_scan.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = (fw_root / "nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
kmod_p = fw_root / "nflasha15_unpacked/kmod/codec_drv.ko"

md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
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

print("=== 1. vcd_firmware.bin: EXACT BYTES AT 0x118ac0..0x118af4 & EXHAUSTIVE LOWERED RANGE-CHECK SCAN ===")
for off in range(0x118ac0, 0x118af4, 4):
    w = struct.unpack_from("<I", vcd, off)[0]
    ins = next(md_mips.disasm(vcd[off:off+4], off))
    mark = "  <<< WALL A" if off == 0x118ae8 else ""
    print(f"  0x{off:06x}: {w:08x}  {ins.mnemonic:<8s} {ins.op_str}{mark}")

# Exhaustive scan: addiu rt, rs, -K followed within 1..3 insns by sltiu rd, rt, M
# Check max_val = K + M - 1 in [2140..2200] or {135, 136, 32400, 32640}
print("\n-- Exhaustive (x - K) < M scan across vcd_firmware.bin 0x000000..0x16f000 --")
range_hits = []
for p in range(0, 0x16f000 - 16, 4):
    w0 = struct.unpack_from("<I", vcd, p)[0]
    if ((w0 >> 26) & 0x3F) != 0x09:  # addiu
        continue
    imm0 = w0 & 0xFFFF
    if imm0 < 0xFC00:  # require -1024 <= imm0 < 0
        continue
    K = 0x10000 - imm0
    rt0 = (w0 >> 16) & 0x1F
    for step in (4, 8, 12):
        w1 = struct.unpack_from("<I", vcd, p + step)[0]
        if ((w1 >> 26) & 0x3F) == 0x0b and ((w1 >> 21) & 0x1F) == rt0:  # sltiu
            M = w1 & 0xFFFF
            mx = K + M - 1
            if (2140 <= mx <= 2200) or mx in (135, 136, 32400, 32640):
                range_hits.append((p, p + step, K, M, mx))
            break
print(f"  Total lowered range-check hits: {len(range_hits)}")
for p, p_sltiu, K, M, mx in range_hits:
    ctx = " ; ".join(f"{x.mnemonic} {x.op_str}" for x in md_mips.disasm(vcd[p-4:p_sltiu+8], p-4))
    print(f"  @0x{p_sltiu:06x} [{K} <= x <= {mx}] (K=0x{K:x}, M=0x{M:x}): {ctx}")

print("\n=== 2. av-cam.bin: CALLERS OF 0x639e5328 (send load firmware) & 0x639e5270 ===")
hw = array.array("H")
hw.frombytes(fw[0x639d0000 - BASE : 0x63a00000 - BASE])
bl_hits = {0x639e5328: [], 0x639e5270: []}
for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) != 0xD000:
        continue
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s: imm -= (1 << 25)
    addr = 0x639d0000 + (i << 1)
    tgt = (addr + 4 + imm) & 0xFFFFFFFF
    if tgt in bl_hits:
        bl_hits[tgt].append(addr)

# Also check function pointer / vtable / jump-table refs to 0x639e5329 (Thumb)
ptr_hits = []
pat = struct.pack("<I", 0x639e5329)
q = 0
while True:
    j = fw.find(pat, q)
    if j == -1: break
    ptr_hits.append(BASE + j)
    q = j + 4

print(f"  BL callers of 0x639e5328: {[f'0x{x:08x}' for x in bl_hits[0x639e5328]]}")
print(f"  u32 ptrs to   0x639e5329: {[f'0x{x:08x}' for x in ptr_hits]}")
print(f"  BL callers of 0x639e5270: {[f'0x{x:08x}' for x in bl_hits[0x639e5270]]}")

# Inspect imola_common_state boot/power/pool creation around 0x639e5000..0x639e5328 and 0x639e5440..0x639e5900
print("\n=== 3. av-cam.bin: IMOLA FW POOL ALLOC (create_vcd_sw_mem_pool @ 0x63f53e78) & STATE TRANSITIONS ===")
words = array.array("I")
words.frombytes(fw[: len(fw) & ~3])
def find_pic_xrefs(target_va):
    found = []
    for idx, w in enumerate(words):
        pool_va = BASE + (idx << 2)
        add_va = (target_va - w - 4) & 0xFFFFFFFF
        if pool_va - 0x1010 <= add_va <= pool_va + 0x100 and (add_va & 1) == 0:
            off = add_va - BASE
            if 0 <= off <= len(fw) - 2 and (struct.unpack_from("<H", fw, off)[0] & 0xFF78) == 0x4478:
                found.append(add_va)
    return found

for lbl, va in [
    ("create_vcd_sw_mem_pool fail", 0x63f53e78),
    ("imola vcd exit error", 0x63f5434f),
    ("action_reset_command", 0x63f5454f),
]:
    xs = find_pic_xrefs(va)
    print(f"  {lbl:<28s} (0x{va:08x}): {[f'0x{x:08x}' for x in xs]}")
    for a in xs[:1]:
        lo = max(BASE, a - 0x40)
        hi = min(BASE + len(fw), a + 0x40)
        for ins in md_thumb.disasm(fw[lo - BASE : hi - BASE], lo):
            mark = "  <<<" if ins.address == a else ""
            print(f"    0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 4. av-cam.bin: CALLERS OF 0x639e5328 CONTEXT ===")
for ca in bl_hits[0x639e5328][:4]:
    print(f"-- Caller @ 0x{ca:08x} --")
    for ins in md_thumb.disasm(fw[ca - 0x24 - BASE : ca + 0x20 - BASE], ca - 0x24):
        mark = "  <<<" if ins.address == ca else ""
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 5. codec_drv.ko: bdrv_driver_main MESSAGE HANDLER (MSG IDs & POWER_OFF / ACTIVE_SLEEP) ===")
with kmod_p.open("rb") as f:
    elf = ELFFile(f)
    symtab = elf.get_section_by_name(".symtab")
    text_data = elf.get_section_by_name(".text").data()
    rel_text = elf.get_section_by_name(".rel.text")
    str_sec = elf.get_section_by_name(".rodata.str1.1")
    str_data = str_sec.data() if str_sec else b""

    rel_map = {}
    for r in rel_text.iter_relocations():
        sym = symtab.get_symbol(r["r_info_sym"])
        rel_map[r["r_offset"]] = sym.name or f"sec{sym['st_shndx']}"

    # Print all symbols in .text with offsets & sizes
    t_syms = sorted(
        [(s["st_value"] & ~1, s["st_size"], s.name) for s in symtab.iter_symbols() if s["st_shndx"] == elf.get_section_index(".text") and s.name and not s.name.startswith("$")],
        key=lambda x: x[0]
    )
    print(f"  .text functions: {[(f'0x{a:x}', f'0x{sz:x}', n) for a, sz, n in t_syms]}")
    # Print msg_id compares (0x0068xxxx) inside bdrv_driver_main
    for a, sz, n in t_syms:
        if n == "bdrv_driver_main":
            print(f"\n-- bdrv_driver_main (0x{a:x}, size=0x{sz:x}) key branches & rels --")
            for ins in md_arm.disasm(text_data[a : a + sz], a):
                rn = rel_map.get(ins.address, "")
                if ins.mnemonic in ("bl", "cmp", "sub", "subs") or rn:
                    if rn or ("#0x68" in ins.op_str or "0x680" in ins.op_str or "r3, #" in ins.op_str):
                        print(f"  0x{ins.address:04x}: {ins.mnemonic:<8s} {ins.op_str}" + (f"  ; rel={rn}" if rn else ""))
PYEOF
EOF
chmod +x /tmp/k17j_vcd_lifecycle_and_scan.sh
/tmp/k17j_vcd_lifecycle_and_scan.sh
