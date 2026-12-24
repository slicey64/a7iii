#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/.venv-a7iii/bin/python"
REPO="/home/brennan/a7iii-deep-analysis"
DA="/home/brennan/a7iii-deep-analysis/research/deep_analysis"

if [[ ! -x "$PY" ]]; then
  echo "FATAL: pinned interpreter missing: $PY" >&2
  exit 2
fi

echo "=== 1. BL CALLERS OF FUN_639f1e78 / 0x639f12bc / 0x639dc0fc / 0x639e09b0 & DISASM ==="
"$PY" -I - <<'PYEOF'
import array, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

# Scan .text (0x000000..0x00830000) for Thumb-2 BL targets
want = {
    0x639f1e78: "FUN_639f1e78 (avc_param_matcher)",
    0x639f12bc: "create_imola_enc_start_param",
    0x639dc0fc: "ImolaCreateCh",
    0x639e09b0: "ImolaEncStart",
    0x639f44ec: "FUN_639f44ec (Branch3_WH)",
}
callers = {k: [] for k in want}

hw = array.array("H")
hw.frombytes(fw[:0x830000])
n = len(hw) - 1
for i in range(n):
    h1 = hw[i]
    if (h1 & 0xF800) != 0xF000:
        continue
    h2 = hw[i + 1]
    if (h2 & 0xD000) != 0xD000:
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
    if tgt in callers:
        callers[tgt].append(addr)

for tgt, name in want.items():
    cs = ", ".join(f"0x{a:08x}" for a in callers[tgt])
    print(f"CALLERS of 0x{tgt:08x} ({name}): [{len(callers[tgt])}] {cs}")

# Disassemble +/- 0x30 around every caller of FUN_639f1e78
for ca in callers[0x639f1e78][:6]:
    start = max(BASE, ca - 0x28)
    end = min(BASE + len(fw), ca + 0x20)
    print(f"\n--- Caller context around 0x{ca:08x} (calls FUN_639f1e78) ---")
    for ins in md.disasm(fw[start - BASE:end - BASE], start):
        mark = "  <<< BL FUN_639f1e78" if ins.address == ca else ""
        print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")

# Disassemble FUN_639f1e78 prologue + matching loop (first 0x100 B)
print("\n--- FUN_639f1e78 (first 0x100 B) ---")
for ins in md.disasm(fw[0x639f1e78 - BASE:0x639f1e78 - BASE + 0x100], 0x639f1e78):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")
PYEOF

echo ""
echo "=== 2. av-cam.bin 0x870 (2160) / 0xf00 (3840) / MODE-TABLE SCAN ==="
"$PY" -I - <<'PYEOF'
import re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

targets = [
    ("sfmc_enc_timing::setup", 0x636b12e4, 0x4c0),
    ("sfmc_enc_codec_video::open", 0x6368b7f4, 0x580),
    ("action_open_command", 0x639f45c4, 0x3b0),
    ("FUN_639f44ec (Branch 3)", 0x639f44ec, 0x100),
    ("FUN_639f1e78 (avc matcher)", 0x639f1e78, 0x260),
    ("create_imola_enc_start_param", 0x639f12bc, 0x360),
    ("ImolaCreateCh (0x639dc0fc)", 0x639dc0fc, 0x420),
    ("ImolaEncStart (0x639e09b0)", 0x639e09b0, 0x380),
]

for label, va, sz in targets:
    off = va - BASE
    insns = list(md.disasm(fw[off:off+sz], va))
    hits = []
    for idx, ins in enumerate(insns):
        ops = ins.op_str.lower()
        if re.search(r"#0x(?:870|0870|f00|0f00|438|0438|780|0780)\b", ops):
            hits.append((idx, "IMM"))
        elif ins.mnemonic.startswith("ldr") and "[pc" in ops:
            pc_al = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ops)
            pool_va = pc_al + (int(mo.group(1), 0) if mo else 0)
            poff = pool_va - BASE
            if 0 <= poff <= len(fw) - 4:
                val = struct.unpack_from("<I", fw, poff)[0]
                if val in (0x870, 0xf00, 0x08700f00, 0x0f000870, 0x63e08b3c, 0x63e08b4c, 0x63e34054, 0x63e389d8):
                    hits.append((idx, f"POOL=0x{val:08x}"))
                if idx + 1 < len(insns) and insns[idx+1].mnemonic.startswith("add") and "pc" in insns[idx+1].op_str.lower():
                    tgt = (insns[idx+1].address + 4 + val) & 0xFFFFFFFF
                    if tgt in (0x63e08b3c, 0x63e08b4c, 0x63e34054, 0x63e389d8):
                        hits.append((idx, f"PIC=0x{tgt:08x}"))
    print(f"\n--- {label} @ 0x{va:08x} (hits={len(hits)}) ---")
    shown = set()
    for idx, tag in hits[:10]:
        for j in range(max(0, idx - 1), min(len(insns), idx + 3)):
            if j in shown:
                continue
            shown.add(j)
            ins = insns[j]
            mark = f"  <<< {tag}" if j == idx else ""
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")
PYEOF

echo ""
echo "=== 3. VCD FIRMWARE SEARCH (NO SYMLINK FOLLOW, DEPTH<=6) ==="
"$PY" -I - <<'PYEOF'
import hashlib, os, re
from pathlib import Path

root = Path("/home/brennan/a7iii")
cands = []
if root.is_dir():
    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        depth = len(Path(dirpath).parts) - base_depth
        if depth >= 6:
            dirnames[:] = []
        for fn in filenames:
            if re.search(r"(vcd|imola|codec)", fn, re.I):
                cands.append(Path(dirpath) / fn)
print(f"Found {len(cands)} file(s) matching vcd/imola/codec:")
for p in sorted(cands)[:20]:
    print(f"  {p.stat().st_size:>10d} B  {p}")
for vp in [p for p in sorted(cands) if "vcd" in p.name.lower()][:2]:
    data = vp.read_bytes()
    print(f"\n--- VCD: {vp} ({len(data)} B, sha256={hashlib.sha256(data).hexdigest()[:16]}...) ---")
    print(f"  head32: {data[:32].hex()}")
    strs = [s.decode("ascii", "ignore") for s in re.findall(rb"[ -~]{6,}", data)]
    hits = [s for s in strs if re.search(r"(2160|3840|2304|4096|height|width|max|err|fail|assert|imola|vcd|avc|size|level)", s, re.I)]
    print(f"  ascii_strings={len(strs)}, filtered={len(hits)} (up to 25):")
    for s in hits[:25]:
        print(f"    {s[:110]}")
    for val, lbl in [(0x0870, "2160"), (0x0f00, "3840"), (0x0900, "2304")]:
        print(f"  {lbl} (0x{val:04x}): u16_le={data.count(val.to_bytes(2,'little'))}, u32_le={data.count(val.to_bytes(4,'little'))}")
PYEOF

echo ""
echo "=== 4. VERBATIM runs/camera_logs/20261211_222700/ & REPLY42 vt2 NOTE ==="
for cand in "$DA/runs/camera_logs/20261211_222700" "$REPO/research/deep_analysis/runs/camera_logs/20261211_222700"; do
  if [[ -d "$cand" ]]; then
    echo "[INFO] dir=$cand"
    ls -la "$cand"
    for f in "$cand"/*; do
      if [[ -f "$f" ]]; then
        echo "--- FILE: $f ($(wc -c < "$f") B) ---"
        cat "$f"
      fi
    done
  fi
done

for cand in "$REPO/OPENGATE_HANDOFF_REPLY42.md" "$DA/docs/history/handoffs/OPENGATE_HANDOFF_REPLY42.md"; do
  if [[ -f "$cand" ]]; then
    echo ""
    echo "--- REPLY42 path=$cand ($(wc -c < "$cand") B) ---"
    sed -n '1,120p' "$cand"
    break
  fi
done
echo ""
echo "=== DONE (exit 0) ==="
