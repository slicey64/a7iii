cat <<'EOF' > /tmp/k17k_vcd_boot_lifecycle.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import array, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
kmod_p = fw_root / "nflasha15_unpacked/kmod/codec_drv.ko"

md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 140))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii").replace("\n", "\\n") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

print("=== 1. av-cam.bin: FULL-BINARY BL / B.W CALLERS OF vcd_firmware LOADER (0x639e5328) & EXIT (0x639e5824) ===")
# Scan all Thumb-2 BL (bit12=1, bit14=1) and B.W (bit12=1, bit14=0) in code section (0x635c6000..0x63d90000)
code_len = (0x63d90000 - BASE) & ~1
hw = array.array("H")
hw.frombytes(fw[:code_len])

targets = {
    0x639e5328: "send_load_firmware",
    0x639e5824: "imola_vcd_exit",
    0x639e5458: "free_vcd_sw_mem_pool",
    0x639e5270: "post_load_fw_helper",
    0x639db8cc: "ImolaVcdBoot_fn",
}
hits = {k: [] for k in targets}

for i in range(len(hw) - 1):
    h1, h2 = hw[i], hw[i + 1]
    if (h1 & 0xF800) != 0xF000 or (h2 & 0x9000) != 0x9000:
        continue
    s = (h1 >> 10) & 1
    j1 = (h2 >> 13) & 1
    j2 = (h2 >> 11) & 1
    i1 = (~(j1 ^ s)) & 1
    i2 = (~(j2 ^ s)) & 1
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s:
        imm -= (1 << 25)
    addr = BASE + (i << 1)
    tgt = (addr + 4 + imm) & 0xFFFFFFFF
    if tgt in hits:
        kind = "BL" if (h2 & 0x4000) else "B.W"
        hits[tgt].append((addr, kind))

for tgt, name in targets.items():
    hl = hits[tgt]
    print(f"  {name:<22s} (0x{tgt:08x}): {len(hl)} caller(s) -> {[(f'0x{a:08x}', k) for a, k in hl[:12]]}")

print("\n=== 2. av-cam.bin: DISASM CALLERS OF send_load_firmware & imola_vcd_exit (UP TO 2 LEVELS) ===")
for tgt, name in [(0x639e5328, "send_load_firmware"), (0x639e5824, "imola_vcd_exit"), (0x639db8cc, "ImolaVcdBoot_fn")]:
    for ca, kind in hits[tgt][:4]:
        # Walk back up to 0x40 bytes to print surrounding thunk/state-machine wrapper
        lo = max(BASE, ca - 0x20)
        hi = min(BASE + len(fw), ca + 0x20)
        print(f"\n-- {name} caller @ 0x{ca:08x} ({kind}) --")
        for ins in md_thumb.disasm(fw[lo - BASE : hi - BASE], lo):
            mark = "  <<<" if ins.address == ca else ""
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")
        # Also search for u32 function pointers in .rodata/.data pointing near [ca-0x30..ca] (state machine table)
        for pva in range(ca - 0x28, ca + 2, 2):
            pat = struct.pack("<I", pva | 1)
            q = 0x63d70000 - BASE
            while True:
                j = fw.find(pat, q)
                if j == -1: break
                print(f"    -> table ptr @ 0x{BASE+j:08x} points to 0x{pva|1:08x}")
                q = j + 4

print("\n=== 3. av-cam.bin: create_vcd_sw_mem_pool (0x639e5458..0x639e5740) — WHICH DMM POOL HOLDS vcd_firmware.bin? ===")
# Look for movw r0, #0x3xx / ldr r0, ... and calls to 0x639e4890 (DMM Alloc) in 0x639e5458..0x639e5824
insns = list(md_thumb.disasm(fw[0x639e5458 - BASE : 0x639e5824 - BASE], 0x639e5458))
for i, ins in enumerate(insns):
    if ins.mnemonic in ("movw", "bl") or ("0x36" in ins.op_str or "0x37" in ins.op_str or "0x38" in ins.op_str):
        note = ""
        if ins.mnemonic == "bl" and "0x639e4890" in ins.op_str:
            note = "  <<< DMM Alloc (0x639e4890)"
        elif ins.mnemonic == "bl" and "0x63d60c70" in ins.op_str:
            continue
        elif ins.mnemonic == "bl" and "0x639fd0e4" in ins.op_str:
            continue
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{note}")

print("\n=== 4. av-cam.bin: WHO SENDS boot_command / power_off / exit TO imola_common_sm? ===")
# Search for strings mentioning ImolaCommon / boot_command / power_off / UnConfig / Movie / EncClose in imola_enc_state
for m in re.finditer(rb"[ -~]{5,}", fw[0x63f57e00 - BASE : 0x63f59800 - BASE]):
    s = m.group().decode("ascii", "ignore")
    if re.search(r"(boot|power|open|close|init|exit|reset|destroy|create|vcd|common)", s, re.I):
        print(f"  0x{0x63f57e00 + m.start():08x}: {s[:115]}")

print("\n=== 5. codec_drv.ko: bdrv_driver_main MSG_ID DISPATCH (0x094c..0x0a90) & 0x0000 CALLERS ===")
with kmod_p.open("rb") as f:
    elf = ELFFile(f)
    symtab = elf.get_section_by_name(".symtab")
    text_data = elf.get_section_by_name(".text").data()
    rel_text = elf.get_section_by_name(".rel.text")
    rel_map = {}
    for r in rel_text.iter_relocations():
        sym = symtab.get_symbol(r["r_info_sym"])
        rel_map[r["r_offset"]] = sym.name or f"sec{sym['st_shndx']}"

    print("-- bdrv_driver_main 0x0948..0x0a60 --")
    for ins in md_arm.disasm(text_data[0x0948:0x0a60], 0x0948):
        rn = f"  ; rel={rel_map[ins.address]}" if ins.address in rel_map else ""
        print(f"  0x{ins.address:04x}: {ins.mnemonic:<10s} {ins.op_str}{rn}")

    # Decode jump table words at 0x09ac..0x09e4
    print("\n-- Jump table at 0x09ac..0x09e4 (14 entries for sub-id 0..0xd) --")
    for idx in range(14):
        off = 0x09ac + idx * 4
        w = struct.unpack_from("<I", text_data, off)[0]
        print(f"  case[{idx:2d}] (0x{off:04x}): 0x{w:08x}")

    # Find ARM BL instructions in .text targeting 0x0000
    print("\n-- Callers of 0x0000 (the arch_phys_to_noncache + bdrv_loader_file_load handler) --")
    for off in range(0, len(text_data), 4):
        w = struct.unpack_from("<I", text_data, off)[0]
        if (w & 0x0F000000) == 0x0B000000 and off not in rel_map:
            imm = w & 0x00FFFFFF
            if imm & 0x800000:
                imm -= 0x1000000
            tgt = off + 8 + (imm << 2)
            if tgt == 0:
                print(f"  BL @ 0x{off:04x} -> 0x0000")
PYEOF
EOF
chmod +x /tmp/k17k_vcd_boot_lifecycle.sh
/tmp/k17k_vcd_boot_lifecycle.sh
