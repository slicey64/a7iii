cat <<'EOF' > /tmp/k17g_vcd_load_and_cmd2b.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
kmod_p = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/kmod/codec_drv.ko")

md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

print("=== 1. codec_drv.ko: RELOC CALLS TO load_firm / bdrv_dmm_alloc / arch_phys_to_noncache ===")
with kmod_p.open("rb") as f:
    elf = ELFFile(f)
    symtab = elf.get_section_by_name(".symtab")
    text_sec = elf.get_section_by_name(".text")
    text_data = text_sec.data()
    rel_text = elf.get_section_by_name(".rel.text")

    rel_map = {}
    target_sites = []
    for r in rel_text.iter_relocations():
        sym = symtab.get_symbol(r["r_info_sym"])
        name = sym.name or f"sec{sym['st_shndx']}"
        rel_map[r["r_offset"]] = name
        if any(k in name for k in ("load_firm", "bdrv_dmm_alloc", "arch_phys_to_noncache", "BNL_FIRM")):
            target_sites.append((r["r_offset"], name))

    print(f"  Relevant .rel.text hits: {[(f'0x{o:x}', n) for o, n in target_sites]}")

    # Dump bdrv_thread_entry_thread_load_firm and context around bdrv_thread_exec_load_firm_thread / bdrv_dmm_alloc callers
    shown_ranges = []
    def dump_arm(title, start, end):
        start = max(0, start & ~3)
        end = min(len(text_data), end)
        print(f"\n-- {title} (0x{start:04x}..0x{end:04x}) --")
        for ins in md_arm.disasm(text_data[start:end], start):
            rn = f"  ; rel={rel_map[ins.address]}" if ins.address in rel_map else ""
            print(f"  0x{ins.address:04x}: {ins.mnemonic:<10s} {ins.op_str}{rn}")

    for s in symtab.iter_symbols():
        if s.name == "bdrv_thread_entry_thread_load_firm":
            off = s["st_value"] & ~1
            dump_arm(s.name, off, off + (s["st_size"] or 0x80))

    for off, name in target_sites:
        if "exec_load_firm" in name or "bdrv_dmm_alloc" in name or "arch_phys_to_noncache" in name:
            if any(lo <= off <= hi for lo, hi in shown_ranges):
                continue
            lo, hi = max(0, off - 0x40), min(len(text_data), off + 0x50)
            shown_ranges.append((lo, hi))
            dump_arm(f"caller context for {name} @ 0x{off:04x}", lo, hi)

    # Also inspect .rodata.str1.1 / .data / .bss symbols for BNL_FIRM_PATH default value
    print("\n-- codec_drv.ko non-.text sections with BNL_FIRM or /usr/codec strings --")
    for sec in elf.iter_sections():
        data = sec.data()
        if not data:
            continue
        for m in re.finditer(rb"[ -~]{4,}", data):
            s = m.group().decode("ascii", "ignore")
            if re.search(r"(vcd|codec|BNL_FIRM|/usr/|/dev/|imola|firm|load)", s, re.I):
                print(f"  {sec.name}+0x{m.start():x}: {s[:110]}")

print("\n=== 2. av-cam.bin: XREFS TO '/usr/codec/vcd_firmware.bin' (0x63f54023) & ImolaVcdBoot (0x63f4fab4) ===")
for lbl, va in [("/usr/codec/vcd_firmware.bin", 0x63f54023), ("ImolaVcdBoot", 0x63f4fab4)]:
    pat = struct.pack("<I", va)
    abs_hits = []
    q = 0
    while True:
        i = fw.find(pat, q)
        if i == -1: break
        abs_hits.append(BASE + i)
        q = i + 4
    print(f"  abs u32 hits for {lbl} (0x{va:08x}): {[f'0x{x:08x}' for x in abs_hits]}")

# Scan 0x639d0000..0x63a00000 for PIC refs to 0x63f54023 or 0x63f4fab4
want_vas = {0x63f54023: "/usr/codec/vcd_firmware.bin", 0x63f4fab4: "ImolaVcdBoot"}
for chunk_start in range(0x639d0000, 0x63a00000, 0x8000):
    insns = list(md_thumb.disasm(fw[chunk_start - BASE : chunk_start + 0x8000 - BASE], chunk_start))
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
                        tgt = (insns[j].address + 4 + val) & 0xFFFFFFFF
                        if tgt in want_vas:
                            print(f"  PIC xref @ 0x{ins.address:08x} -> 0x{tgt:08x} ({want_vas[tgt]})")
                            for k in range(max(0, i - 4), min(len(insns), i + 14)):
                                print(f"    0x{insns[k].address:08x}: {insns[k].mnemonic:<10s} {insns[k].op_str}")
                        break

print("\n=== 3. av-cam.bin: IDENTIFY CmdNum 0x2b WRAPPER AROUND 0x639fc778 & ITS CALLERS ===")
# Disasm 0x639fc720..0x639fc7e0 to find entry
for ins in md_thumb.disasm(fw[0x639fc720 - BASE : 0x639fc7e0 - BASE], 0x639fc720):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

# Find BL callers to any address in 0x639fc720..0x639fc778 across 0x639c6000..0x63a10000
hw = array.array("H")
hw.frombytes(fw[0x639c6000 - BASE : 0x63a10000 - BASE])
for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) != 0xD000:
        continue
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s: imm -= (1 << 25)
    addr = 0x639c6000 + (i << 1)
    tgt = (addr + 4 + imm) & 0xFFFFFFFF
    if 0x639fc720 <= tgt <= 0x639fc778:
        print(f"  BL caller @ 0x{addr:08x} -> 0x{tgt:08x}")

print("\n=== 4. vcd_firmware.bin: WORD-BY-WORD DECODE OF dyn_pool_mng SIZERS 0x114e30..0x114ed0 ===")
for off in range(0x114e30, 0x114ed0, 4):
    w = struct.unpack_from("<I", vcd, off)[0]
    ins_l = list(md_mips.disasm(vcd[off:off+4], off))
    if ins_l:
        ins = ins_l[0]
        print(f"  0x{off:06x}: {w:08x}  {ins.mnemonic:<10s} {ins.op_str}")
    else:
        print(f"  0x{off:06x}: {w:08x}  <undecoded op=0x{(w>>26)&0x3f:02x} fn=0x{w&0x3f:02x}>")

print("\n=== 5. vcd_firmware.bin: SCAN imola_api_parameter_check (0x1153d0..0x119700) FOR ANY OTHER 2160-DERIVED CHECKS ===")
# Scan all slti/sltiu with imm in [0x700..0x910] or [0x80..0x90] (MB rows) in that file
for off in range(0x1153d0, 0x119700, 4):
    w = struct.unpack_from("<I", vcd, off)[0]
    op = (w >> 26) & 0x3F
    imm = w & 0xFFFF
    if op in (0x0a, 0x0b) and (0x700 <= imm <= 0x910 or 0x80 <= imm <= 0x90):
        ins_l = list(md_mips.disasm(vcd[off-8:off+8], off-8))
        txt = " ; ".join(f"{x.mnemonic} {x.op_str}" for x in ins_l)
        print(f"  0x{off:06x} (imm=0x{imm:x}={imm}): {txt}")
PYEOF
EOF
chmod +x /tmp/k17g_vcd_load_and_cmd2b.sh
/tmp/k17g_vcd_load_and_cmd2b.sh
