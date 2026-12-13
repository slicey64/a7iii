cat <<'EOF' > /tmp/k17q_imola_power_lifecycle.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
kmod_p = fw_root / "nflasha15_unpacked/kmod/codec_drv.ko"

md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)

print("=== 1. av-cam.bin: imola_common_sm TRANSITION DISPATCHERS (alloc_mem / remove_ch_all_done / exit) ===")
# 0x63d554e8 = alloc_mem_command, 0x63d5557c = remove_ch_all_done_command, 0x63d55582 = exit_command
for lbl, va in [
    ("alloc_mem_cmd wrapper (0x63d554e8)", 0x63d554e8),
    ("remove_ch_all_done target (0x639e78dc)", 0x639e78dc),
    ("exit_command target (0x639e7a8c)", 0x639e7a8c),
]:
    print(f"\n-- {lbl} --")
    for ins in md_thumb.disasm(fw[va - BASE : va + 0x70 - BASE], va):
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

print("\n=== 2. av-cam.bin: IMOLA STATE TABLE ENTRY FOR wrap_load_fw_2 (0x6471793c) & wrap_vcd_exit2 (0x64717c18) ===")
# Check which functions in 0x639e6900..0x639e7f00 reference 0x64717920..0x64717c2c (state transition table rows)
# Actually dump the state-row table pointers around 0x64717900..0x64717c30 to see where 0x6471793c & 0x64717c18 live
# Find references to 0x6471793c / 0x64717934 / 0x64717c10 / 0x64717c18 in 0x64717000..0x64718800
for target_name, lo, hi in [
    ("around 0x6471793c (load_fw)", 0x64717920, 0x64717948),
    ("around 0x64717c18 (vcd_exit)", 0x64717c00, 0x64717c28),
]:
    print(f"  Pointers into {target_name}:")
    for off in range(0x64717000 - BASE, 0x64718800 - BASE, 4):
        w = struct.unpack_from("<I", fw, off)[0]
        if lo <= w <= hi:
            print(f"    @0x{BASE+off:08x} -> 0x{w:08x}")

print("\n=== 3. av-cam.bin: imola_common_sm BOOT/EXIT PROCESS_EVENT DISPATCHERS ===")
# Scan 0x639e68e0..0x639e7e80 for all `bl` or `ldr.w pc` or `tbb`/`tbh` plus function boundaries
# Specifically dump the entry + jump table of alloc_mem_command's process_event (find via 0x63d554e8 first)
# And check imola_common_sm_ RTTI names in 0x63f63a00..0x63f64400
import re
for m in re.finditer(rb"N7mc_util13state_machine[^\x00]{1,180}", fw[0x63f63a00 - BASE : 0x63f64400 - BASE]):
    s = m.group().decode("ascii", "ignore")
    if "imola_common_sm" in s:
        print(f"  0x{0x63f63a00 + m.start():08x}: {s}")

print("\n=== 4. codec_drv.ko: case[1..13] HANDLERS (0x0a5c..0x0bd0) — ACTIVE_SLEEP vs POWER_OFF ===")
with kmod_p.open("rb") as f:
    elf = ELFFile(f)
    symtab = elf.get_section_by_name(".symtab")
    text_data = elf.get_section_by_name(".text").data()
    rel_text = elf.get_section_by_name(".rel.text")
    rel_map = {}
    for r in rel_text.iter_relocations():
        sym = symtab.get_symbol(r["r_info_sym"])
        rel_map[r["r_offset"]] = sym.name or f"sec{sym['st_shndx']}"
    for ins in md_arm.disasm(text_data[0x0a5c:0x0bd0], 0x0a5c):
        rn = f"  ; rel={rel_map[ins.address]}" if ins.address in rel_map else ""
        print(f"  0x{ins.address:04x}: {ins.mnemonic:<10s} {ins.op_str}{rn}")

print("\n=== 5. UNPACKED /usr/codec/vcd_firmware.bin FILE TYPE & nflasha15/usr/codec CHECK ===")
vcd_p = fw_root / "nflasha15_unpacked/codec/vcd_firmware.bin"
print(f"  exists={vcd_p.exists()} is_symlink={vcd_p.is_symlink()} size={vcd_p.stat().st_size}")
PYEOF
EOF
chmod +x /tmp/k17q_imola_power_lifecycle.sh
/tmp/k17q_imola_power_lifecycle.sh
