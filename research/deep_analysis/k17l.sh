cat <<'EOF' > /tmp/k17l_vcd_boot_trigger_and_tmpfs.sh
#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"

"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw_root = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev")
fw = (fw_root / "nflasha3_unpacked/av-cam.bin").read_bytes()
vcd = (fw_root / "nflasha15_unpacked/codec/vcd_firmware.bin").read_bytes()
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

print("=== 1. vcd_firmware.bin HEADER (0x00..0x40) & TAIL (last 0x40 B) ===")
for lbl, base_off in [("head", 0), ("tail", len(vcd) - 0x40)]:
    print(f"  -- {lbl} @ 0x{base_off:06x} --")
    for off in range(base_off, base_off + 0x40, 16):
        ws = " ".join(f"{struct.unpack_from('<I', vcd, off + k)[0]:08x}" for k in range(0, 16, 4))
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in vcd[off:off+16])
        print(f"    0x{off:06x}: {ws}  {asc}")

disasm_ann("2. av-cam.bin: ImolaVcdBoot CALLER #1 (0x639f40b0..0x639f4170)", 0x639f40b0, 0xc0)
disasm_ann("3. av-cam.bin: ImolaVcdBoot CALLER #2 (0x639f4340..0x639f4420)", 0x639f4340, 0xe0)
disasm_ann("4. av-cam.bin: post_load_fw_helper (0x639e5270..0x639e5328)", 0x639e5270, 0xb8)
disasm_ann("5. av-cam.bin: ImolaVcdBoot_fn TAIL (0x639db960..0x639dba70)", 0x639db960, 0x110)

print("\n=== 6. av-cam.bin: imola_common_sm TRANSITION TABLE REFS TO 0x63d567eb (load_fw) & 0x63d567e5 (exit) ===")
for lbl, fn_va in [("send_load_firmware thunk", 0x63d567eb), ("imola_vcd_exit thunk", 0x63d567e5)]:
    pat = struct.pack("<I", fn_va)
    hits = []
    q = 0x63d70000 - BASE
    while True:
        j = fw.find(pat, q)
        if j == -1: break
        hits.append(BASE + j)
        q = j + 4
    print(f"  {lbl} (0x{fn_va:08x}): {[f'0x{x:08x}' for x in hits]}")
    for h in hits[:3]:
        print(f"    context @ 0x{h-0x10:08x}: " + " ".join(f"{struct.unpack_from('<I', fw, h - 0x10 - BASE + k)[0]:08x}" for k in range(0, 0x30, 4)))

print("\n=== 7. UNPACKED FIRMWARE: tmpfs / /tmp_bt / /usr/codec MOUNT CONFIG ===")
for p in fw_root.rglob("*"):
    if not p.is_file() or p.stat().st_size > 256 * 1024:
        continue
    try:
        raw = p.read_bytes()
    except OSError:
        continue
    if b"tmp_bt" in raw or b"/usr/codec" in raw or b"codec_drv" in raw:
        rel = p.relative_to(fw_root)
        txt = raw.decode("utf-8", "ignore")
        lines = [ln.strip() for ln in txt.splitlines() if any(k in ln for k in ("tmp_bt", "tmpfs", "/usr/codec", "codec_drv", "nflasha15"))]
        if lines:
            print(f"  {rel}:")
            for ln in lines[:12]:
                print(f"    {ln[:120]}")
PYEOF
EOF
chmod +x /tmp/k17l_vcd_boot_trigger_and_tmpfs.sh
/tmp/k17l_vcd_boot_trigger_and_tmpfs.sh
