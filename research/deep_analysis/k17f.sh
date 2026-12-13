cat <<'EOF' > /tmp/k17f_codec_loader_and_vcd_checks.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
kmod_p = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/kmod/codec_drv.ko")

md_mips = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)

print("=== 1. codec_drv.ko: load_firmware & bdrv_thread_exec_load_firm_thread ===")
with kmod_p.open("rb") as f:
    elf = ELFFile(f)
    symtab = elf.get_section_by_name(".symtab")
    text_sec = elf.get_section_by_name(".text")
    text_data = text_sec.data()
    rel_text = elf.get_section_by_name(".rel.text")
    rel_map = {}
    if rel_text and symtab:
        for r in rel_text.iter_relocations():
            sym = symtab.get_symbol(r["r_info_sym"])
            rel_map[r["r_offset"]] = sym.name or f"sec{sym['st_shndx']}"
    # Find target functions
    for target in ("load_firmware", "bdrv_thread_exec_load_firm_thread"):
        for s in symtab.iter_symbols():
            if s.name == target:
                addr = s["st_value"]
                sz = s["st_size"] or 0x180
                is_thumb = (addr & 1) != 0
                off = addr & ~1
                md = md_thumb if is_thumb else md_arm
                print(f"\n-- {target} (off=0x{off:x}, size=0x{sz:x}, {'Thumb' if is_thumb else 'ARM'}) --")
                for ins in md.disasm(text_data[off : off + min(sz, 0x260)], off):
                    rnote = f"  ; rel={rel_map[ins.address]}" if ins.address in rel_map else ""
                    print(f"  0x{ins.address:04x}: {ins.mnemonic:<10s} {ins.op_str}{rnote}")

print("\n=== 2. av-cam.bin: XREF TO '/usr/codec/vcd_firmware.bin' (0x63f54023) ===")
target_va = 0x63f54023
# Search PIC literal pools in 0x639d0000..0x63a00000
hits = []
for off in range(0x639d0000 - BASE, 0x63a00000 - BASE, 2):
    # Check Thumb ldr rt, [pc, #imm] followed soon by add rt, pc
    pass
# Simpler: scan disasm of 0x639e0000..0x639fd000 for PIC refs resolving to 0x63f54023
insns = list(md_thumb.disasm(fw[0x639e0000 - BASE : 0x639f4000 - BASE], 0x639e0000))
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
                    if ((insns[j].address + 4 + val) & 0xFFFFFFFF) == target_va:
                        hits.append(ins.address)
                    break
print(f"  PIC xrefs to 0x{target_va:08x}: {[f'0x{x:08x}' for x in hits]}")
for h in hits[:2]:
    print(f"-- Context around 0x{h:08x} --")
    for ins in md_thumb.disasm(fw[h - 0x30 - BASE : h + 0x50 - BASE], h - 0x30):
        mark = "  <<< vcd_firmware.bin" if ins.address == h else ""
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

def disasm_mips(title, start, end, stop_at_ret=False):
    print(f"\n=== {title} (0x{start:06x}..0x{end:06x}) ===")
    insns = list(md_mips.disasm(vcd[start:end], start))
    for i, ins in enumerate(insns):
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
        if stop_at_ret and i > 0 and insns[i - 1].mnemonic == "jr" and insns[i - 1].op_str.strip() == "$ra":
            break

disasm_mips("3. vcd_firmware.bin: cmd[0x1e] SUB-CHECKS 0x116994..0x116ba4", 0x116994, 0x116ba4)
disasm_mips("4. vcd_firmware.bin: cmd[0x2b] 0x118480..0x1184f4 (sltiu 0x861)", 0x118480, 0x1184f4)
disasm_mips("5. vcd_firmware.bin: dyn_pool_mng SIZERS 0x114e30..0x114ed0", 0x114e30, 0x114ed0)

print("\n=== 6. vcd_firmware.bin: EncConfig CHECK (0x118e98..0x119320) DIMENSION/SLTIU SCAN ===")
for ins in md_mips.disasm(vcd[0x118e98:0x119320], 0x118e98):
    if ins.mnemonic in ("sltiu", "slti", "sltu", "lhu", "lh", "addiu") and any(k in ins.op_str for k in ("0x8", "0x7", "0xf", "0x10", "0x60", "0x30", "0x40")):
        if "$sp" not in ins.op_str and "0x30" not in ins.op_str:
            print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF
EOF
chmod +x /tmp/k17f_codec_loader_and_vcd_checks.sh
/tmp/k17f_codec_loader_and_vcd_checks.sh
