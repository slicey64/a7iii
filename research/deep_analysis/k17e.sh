cat <<'EOF' > /tmp/k17e_wall_a_vcd_audit.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

BASE = 0x635c6000
VCD_BASE = 0x80000000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
kmod_p = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/kmod/codec_drv.ko")
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)

print("=== 1. vcd_firmware.bin: ALL SHIFTED 2160 / 2176 / 4096 / 3840 RANGE CHECKS (sltiu) ===")
# Check (x - min) < (max - min + 1) for max in {2160, 2176, 3840, 4096} and min in {16, 32, 64, 96, 128}
watch = {
    0x0811: "2160 - 96 + 1",
    0x0821: "2176 - 96 + 1",
    0x0831: "2160 - 64 + 1",
    0x0851: "2160 - 32 + 1",
    0x0861: "2160 - 16 + 1",
    0x07f1: "2160 - 128 + 1",
    0x0ea1: "3840 - 96 + 1",
    0x0fa1: "4096 - 96 + 1",
    0x0fc1: "4096 - 64 + 1",
    0x08a1: "2304 - 96 + 1",
}
for imm, lbl in watch.items():
    hits = []
    for p in range(0, 0x16f000, 4):
        w = struct.unpack_from("<I", vcd, p)[0]
        if ((w >> 26) & 0x3F) in (0x0a, 0x0b) and (w & 0xFFFF) == imm:
            hits.append(p)
    if hits:
        print(f"  slti/u 0x{imm:04x} [{lbl:<16s}]: {len(hits)} hit(s) -> {[f'0x{x:06x}' for x in hits[:12]]}")
        for h in hits[:6]:
            lo = max(0, h - 12)
            ins_txt = " ; ".join(f"{ins.mnemonic} {ins.op_str}" for ins in md.disasm(vcd[lo:h+12], lo))
            print(f"    @0x{h:06x}: {ins_txt}")

def disasm_mips(title, start, end, stop_at_ret=False):
    print(f"\n=== {title} (0x{start:06x}..0x{end:06x}) ===")
    insns = list(md.disasm(vcd[start:end], start))
    for i, ins in enumerate(insns):
        print(f"  0x{ins.address:06x}: {ins.mnemonic:<10s} {ins.op_str}")
        if stop_at_ret and i > 0 and insns[i - 1].mnemonic == "jr" and insns[i - 1].op_str.strip() == "$ra":
            break

disasm_mips("2. ENC_START BasebandConf CHECK (0x118c98)", 0x118c98, 0x118e98, stop_at_ret=False)
disasm_mips("3. CREATE_CH ENCODE SUB-CHECK (0x119320)", 0x119320, 0x1193b0, stop_at_ret=True)
disasm_mips("4. dyn_pool_mng POOL SIZERS (0x114e30..0x114f10)", 0x114e30, 0x114f10, stop_at_ret=False)
disasm_mips("5. dyn_pool_mng CALC ENTRY (0x1142e0..0x114460)", 0x1142e0, 0x114460, stop_at_ret=False)

print("\n=== 6. codec_drv.ko SYMBOLS & STRINGS + av-cam.bin vcd_firmware REFS ===")
with kmod_p.open("rb") as f:
    elf = ELFFile(f)
    symtab = elf.get_section_by_name(".symtab")
    if symtab:
        syms = [s.name for s in symtab.iter_symbols() if s.name and not s.name.startswith("$")]
        print(f"  codec_drv.ko symbols ({len(syms)}): {', '.join(syms[:45])}")
kraw = kmod_p.read_bytes()
kstrs = [m.group().decode("ascii", "ignore") for m in re.finditer(rb"[ -~]{5,}", kraw)]
kfilt = [s for s in dict.fromkeys(kstrs) if re.search(r"(vcd|imola|codec|fw|firm|boot|mem|map|addr|load|spu|0x|dev)", s, re.I)]
print(f"  codec_drv.ko relevant strings ({len(kfilt)}):")
for s in kfilt[:35]:
    print(f"    {s[:120]}")

print("\n  av-cam.bin strings matching vcd_firmware / codec_drv / imola_fw / IMOLA_INIT:")
for m in re.finditer(rb"[ -~]{4,}", fw):
    s = m.group().decode("ascii", "ignore")
    if re.search(r"(vcd_firm|codec_drv|imola.*firm|imola.*boot|imola.*load|IMOLA_INIT|3402)", s, re.I):
        print(f"    0x{BASE + m.start():08x}: {s[:120]}")
PYEOF
EOF
chmod +x /tmp/k17e_wall_a_vcd_audit.sh
/tmp/k17e_wall_a_vcd_audit.sh
