cat <<'EOF' > /tmp/k17h_vcd_boot_and_pool_math.sh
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

print("=== 1. nflasha15_unpacked kmod/ & codec/ FILES + REFS TO vcd_firmware / codec_drv ===")
n15 = fw_root / "nflasha15_unpacked"
for sub in ("kmod", "codec"):
    d = n15 / sub
    if d.exists():
        print(f"  {sub}/: {sorted(p.name for p in d.iterdir())}")

for pat_b, lbl in [(b"vcd_firmware", "vcd_firmware"), (b"codec_drv", "codec_drv")]:
    hits = []
    for p in n15.rglob("*"):
        if p.is_file() and p.stat().st_size < 16 * 1024 * 1024:
            try:
                data = p.read_bytes()
            except OSError:
                continue
            if pat_b in data:
                hits.append(str(p.relative_to(n15)))
    print(f"  nflasha15 files containing '{lbl}': {hits}")

print("\n=== 2. av-cam.bin: FULL-BINARY PIC XREF SCAN FOR vcd_firmware.bin & ImolaVcdBoot ===")
words = array.array("I")
words.frombytes(fw[: len(fw) & ~3])

def find_pic_xrefs(target_va):
    found = []
    for idx, w in enumerate(words):
        pool_va = BASE + (idx << 2)
        add_va = (target_va - w - 4) & 0xFFFFFFFF
        if pool_va - 0x1010 <= add_va <= pool_va + 0x100 and (add_va & 1) == 0:
            off = add_va - BASE
            if 0 <= off <= len(fw) - 2:
                hw = struct.unpack_from("<H", fw, off)[0]
                if (hw & 0xFF78) == 0x4478:  # Thumb `add rX, pc`
                    found.append((add_va, pool_va))
    return found

def read_cstr(va):
    if not (BASE <= va < BASE + len(fw)):
        return None
    o = va - BASE
    e = fw.find(b"\x00", o, min(len(fw), o + 140))
    if e == -1 or e - o < 3:
        return None
    b = fw[o:e]
    return b.decode("ascii") if all(32 <= c < 127 or c in (9, 10, 13) for c in b) else None

for lbl, va in [("/usr/codec/vcd_firmware.bin", 0x63f54023), ("ImolaVcdBoot", 0x63f4fab4)]:
    xs = find_pic_xrefs(va)
    print(f"  PIC xrefs for {lbl} (0x{va:08x}): {[(f'add@0x{a:08x}', f'pool@0x{p:08x}') for a, p in xs]}")
    for add_va, _ in xs[:2]:
        lo = max(BASE, add_va - 0x48)
        hi = min(BASE + len(fw), add_va + 0x80)
        print(f"-- Disasm around 0x{add_va:08x} ({lbl}) --")
        for ins in md_thumb.disasm(fw[lo - BASE : hi - BASE], lo):
            mark = "  <<<" if ins.address == add_va else ""
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

print("\n=== 3. av-cam.bin: CALLER OF cmd[0x2b] @ 0x639dca5c (0x639dc9c0..0x639dca90) ===")
insns = list(md_thumb.disasm(fw[0x639dc9c0 - BASE : 0x639dca90 - BASE], 0x639dc9c0))
for i, ins in enumerate(insns):
    note = ""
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
                    if s: note = f"  ; '{s}'"
                    break
    mark = "  <<< cmd[0x2b]" if ins.address == 0x639dca5c else ""
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{note}{mark}")

print("\n=== 4. vcd_firmware.bin: REST OF dyn_pool_mng CALC 0x114460..0x1145b0 & 0x1148b4..0x114950 ===")
for lbl, start, end in [("0x114460..0x1145b0", 0x114460, 0x1145b0), ("0x1148b4..0x114950", 0x1148b4, 0x114950)]:
    print(f"\n-- {lbl} --")
    for off in range(start, end, 4):
        w = struct.unpack_from("<I", vcd, off)[0]
        ins_l = list(md_mips.disasm(vcd[off:off+4], off))
        if ins_l:
            ins = ins_l[0]
            print(f"  0x{off:06x}: {ins.mnemonic:<10s} {ins.op_str}")
        else:
            print(f"  0x{off:06x}: <raw 0x{w:08x} op=0x{(w>>26)&0x3f:02x} fn=0x{w&0x3f:02x}>")
PYEOF
EOF
chmod +x /tmp/k17h_vcd_boot_and_pool_math.sh
/tmp/k17h_vcd_boot_and_pool_math.sh

