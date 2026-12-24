#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/.venv-a7iii/bin/python"
REPO="/home/brennan/a7iii-deep-analysis"
DA="/home/brennan/a7iii-deep-analysis/research/deep_analysis"
SRC="/home/brennan/a7iii-deep-analysis/research/deep_analysis/mods/archive/route_f_stage3b1_mod/route_f_stage3b1.c"
AVCAM="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
LIBMPR="/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so"
BXR="/home/brennan/bionz-x-research"
FW_ROOT="/home/brennan/a7iii"
FAIL=0

if [[ ! -x "$PY" ]]; then
  echo "FATAL: pinned interpreter missing: $PY" >&2
  exit 2
fi

echo "=== 1. FIXED PA/FORBIDDEN SCAN (uUlL-AWARE) & PINNED BINARY CHECK ==="
"$PY" -I - <<'PYEOF'
import hashlib, re, sys
from pathlib import Path

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

bad = 0
for label, p, exp_sz, exp_h in [
    ("av-cam.bin", Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"),
     18449784, "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"),
    ("libmpr.so", Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so"),
     12516292, "16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d"),
]:
    sz, h = p.stat().st_size, sha256(p)
    ok = (sz == exp_sz and h == exp_h)
    print(f"[{'PASS' if ok else 'FAIL'}] {label}: {sz} B sha256={h}")
    if not ok:
        bad += 1

src_p = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/mods/archive/route_f_stage3b1_mod/route_f_stage3b1.c")
raw = src_p.read_text(encoding="utf-8", errors="replace")
no_comments = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
no_comments = re.sub(r"//[^\n]*", "", no_comments)
hex_vals = {int(m, 16) for m in re.findall(r"\b0[xX]([0-9a-fA-F]+)[uUlL]*\b", no_comments)}

required = [
    0x03e34058, 0x03e340bc, 0x03e34120, 0x03e34184, 0x03e341e8, 0x03e3424c,
    0x03e389f0, 0x03e38a18, 0x03e38a40, 0x03e38a68, 0x03e38a90, 0x03e38ab8,
    0x046a8650, 0x046a865c, 0x046a8680, 0x04717b58,
    0x0085d7d4, 0x800b6370, 0x800b6358,
    0x08700f00, 0x08700d80, 0x09000d80,
]
forbidden = {
    0x03de8ed8: "DMM4A PA", 0x03de8f80: "DMM4B PA", 0x03de9028: "DMM4C PA",
    0x63de8ed8: "DMM4A VA", 0x63de8f80: "DMM4B VA", 0x63de9028: "DMM4C VA",
    0x0433a378: "Slot1 PA", 0x0433a380: "Slot1+8 PA",
    0x6433a378: "Slot1 VA", 0x6433a380: "Slot1+8 VA",
    0x04717b64: "st3cch7 PA", 0x04717978: "st3vsy6 PA", 0x04717984: "st3vsy7 PA",
    0x64717b64: "st3cch7 VA", 0x64717978: "st3vsy6 VA", 0x64717984: "st3vsy7 VA",
    0x03e08b3c: "mode_tbl0 PA", 0x03e08b4c: "mode_tbl1 PA",
    0x0094d584: "dead_94d584", 0x6310f44f: "libmpr_H2304",
}

missing = [f"0x{v:08x}" for v in required if v not in hex_vals]
found_bad = [(f"0x{v:08x}", d) for v, d in forbidden.items() if v in hex_vals]
print(f"[{'FAIL' if missing else 'PASS'}] required_pa_constants: missing={missing}")
print(f"[{'FAIL' if found_bad else 'PASS'}] forbidden_targets: found={found_bad}")
if missing or found_bad:
    bad += 1
sys.exit(1 if bad else 0)
PYEOF
if [[ $? -ne 0 ]]; then FAIL=1; fi

echo ""
echo "=== 2. VERBATIM CAPSTONE DISASSEMBLY OF ALL 3 STAGE3B1 THUMB-2 BLOBS ==="
"$PY" -I - <<'PYEOF'
import re, struct, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

raw = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/mods/archive/route_f_stage3b1_mod/route_f_stage3b1.c").read_text(encoding="utf-8", errors="replace")
arr_re = re.compile(
    r"static\s+const\s+(?:unsigned\s+)?(u8|uint8_t|u16|uint16_t|u32|uint32_t)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;",
    re.S,
)
elem_fmt = {"u8": ("<B", 1), "uint8_t": ("<B", 1), "u16": ("<H", 2), "uint16_t": ("<H", 2), "u32": ("<I", 4), "uint32_t": ("<I", 4)}
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

def guess_base_va(name: str) -> int:
    n = name.lower()
    if "vt2" in n: return 0x64695d00
    if "patha" in n or "vt5" in n or "vt14" in n: return 0x64695e40
    if "tramp" in n or "st3" in n or "cch" in n: return 0x64695f00
    return 0x64695000

count = 0
for m in arr_re.finditer(raw):
    ty, name, body = m.group(1), m.group(2), m.group(3)
    if not re.search(r"(blob|stub|tramp|vt2|vt5|vt14|patha|cch|stage3b1)", name, re.I):
        continue
    body_nc = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", body, flags=re.S))
    toks = [t.strip().rstrip("uUlL") for t in body_nc.split(",") if t.strip()]
    try:
        vals = [int(t, 0) for t in toks]
    except ValueError:
        continue
    fmt, _ = elem_fmt[ty]
    data = b"".join(struct.pack(fmt, v) for v in vals)
    base_va = guess_base_va(name)
    count += 1
    print(f"\n--- {name} ({len(data)} B @ 0x{base_va:08x}) ---")
    lit_targets = set()
    for ins in md.disasm(data, base_va):
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            pc_al = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
            tgt = pc_al + (int(mo.group(1), 0) if mo else 0)
            if base_va <= tgt < base_va + len(data):
                lit_targets.add(tgt)
    lit_start = min(lit_targets) if lit_targets else (base_va + len(data))
    for ins in md.disasm(data[:lit_start - base_va], base_va):
        print(f"  0x{ins.address:08x}: {ins.bytes.hex():<10s} {ins.mnemonic:<10s} {ins.op_str}")
    for off in range(lit_start - base_va, len(data), 4):
        if off + 4 <= len(data):
            w = struct.unpack_from("<I", data, off)[0]
            print(f"  0x{base_va+off:08x}: .word      0x{w:08x}")
sys.exit(0 if count >= 3 else 1)
PYEOF
if [[ $? -ne 0 ]]; then FAIL=1; fi

echo ""
echo "=== 3. MOUNT FILTER IN route_f_stage3b1.c & SD-MOUNT CLUES IN REPOS ==="
"$PY" -I - <<'PYEOF'
import re
from pathlib import Path

src = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/mods/archive/route_f_stage3b1_mod/route_f_stage3b1.c").read_text(encoding="utf-8", errors="replace").splitlines()
print("--- route_f_stage3b1.c mount/sink lines ---")
for i, ln in enumerate(src, 1):
    if re.search(r"(proc/mounts|mmcblk|/dev/sd|nflash|sink|NON-DURABLE|removable|mount_rw|resolve_log_sink)", ln):
        print(f"  L{i}: {ln}")

print("\n--- SD/mount mentions in bionz-x-research (capped to 40 hits) ---")
bxr = Path("/home/brennan/bionz-x-research")
hits = 0
if bxr.is_dir():
    for p in sorted(bxr.rglob("*")):
        if not p.is_file() or p.suffix not in (".c", ".h", ".py", ".md", ".txt", ".sh"):
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for i, ln in enumerate(txt.splitlines(), 1):
            if re.search(r"(/proc/mounts|/dev/mmc|/mnt/|/av/|DCIM|PRIVATE|AVF_INFO|/tmp_bt|ms0|sd0|sdcard)", ln):
                print(f"  {p.relative_to(bxr)}:{i}: {ln.strip()[:140]}")
                hits += 1
                if hits >= 40:
                    break
        if hits >= 40:
            break
else:
    print(f"  [INFO] {bxr} not found")
PYEOF

echo ""
echo "=== 4. OFFLINE CHECK FOR vcd_firmware.bin / CODEC FIRMWARE IN /home/brennan/a7iii ==="
"$PY" -I - <<'PYEOF'
import hashlib, re
from pathlib import Path

root = Path("/home/brennan/a7iii")
if not root.is_dir():
    print(f"[INFO] {root} missing")
else:
    cands = [p for p in sorted(root.rglob("*")) if p.is_file() and re.search(r"(vcd|imola|codec|avc|enc)", p.name, re.I)]
    print(f"Found {len(cands)} candidate file(s) matching vcd/imola/codec/avc/enc:")
    for p in cands[:25]:
        sz = p.stat().st_size
        print(f"  {sz:>10d} B  {p}")
    vcds = [p for p in cands if "vcd" in p.name.lower()]
    for vp in vcds[:3]:
        data = vp.read_bytes()
        h = hashlib.sha256(data).hexdigest()
        print(f"\n--- VCD inspect: {vp} ({len(data)} B, sha256={h[:16]}...) ---")
        print(f"  first 32B: {data[:32].hex()}")
        strs = [s.decode("ascii", "ignore") for s in re.findall(rb"[ -~]{6,}", data)]
        interesting = [s for s in strs if re.search(r"(2160|3840|2304|4096|height|width|max|err|fail|assert|imola|vcd|avc|size|level|mb)", s, re.I)]
        print(f"  total_ascii_strings={len(strs)}, filtered_matches={len(interesting)} (showing up to 35):")
        for s in interesting[:35]:
            print(f"    {s[:120]}")
        for val, label in [(0x0870, "2160"), (0x0f00, "3840"), (0x0900, "2304")]:
            le16 = val.to_bytes(2, "little")
            le32 = val.to_bytes(4, "little")
            print(f"  pattern {label} (0x{val:04x}): u16_le_hits={data.count(le16)}, u32_le_hits={data.count(le32)}")
PYEOF

echo ""
echo "=== 5. av-cam.bin ARM-SIDE 2160 (0x870) / 3840 (0xf00) / MODE-TABLE SCAN ON ENCOPEN->START PATH ==="
"$PY" -I - <<'PYEOF'
import json, re, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin").read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

# Try to load functions.json if present anywhere under deep_analysis
fn_sizes = {}
for cand in Path("/home/brennan/a7iii-deep-analysis").rglob("functions.json"):
    try:
        j = json.loads(cand.read_text(encoding="utf-8", errors="ignore"))
        if isinstance(j, dict):
            for k, v in j.items():
                try:
                    addr = int(k, 16) if isinstance(k, str) else int(k)
                    sz = v.get("size") if isinstance(v, dict) else None
                    if sz:
                        fn_sizes[addr] = int(sz)
                except Exception:
                    pass
        elif isinstance(j, list):
            for item in j:
                if isinstance(item, dict) and "addr" in item and "size" in item:
                    addr = int(item["addr"], 16) if isinstance(item["addr"], str) else int(item["addr"])
                    fn_sizes[addr] = int(item["size"])
        if fn_sizes:
            print(f"[INFO] Loaded {len(fn_sizes)} function sizes from {cand}")
            break
    except Exception:
        pass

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

for label, va, fallback_sz in targets:
    sz = fn_sizes.get(va, fallback_sz)
    off = va - BASE
    insns = list(md.disasm(fw[off:off+sz], va))
    hits = []
    for idx, ins in enumerate(insns):
        ops = ins.op_str.lower()
        # Check immediates 0x870 (2160), 0xf00 (3840), 0x438 (1080), 0x780 (1920), 0x8700f00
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
                # Also check PC-relative ADD resolution for 0x63e08b3c/4c
                if idx + 1 < len(insns) and insns[idx+1].mnemonic.startswith("add") and "pc" in insns[idx+1].op_str.lower():
                    tgt = (insns[idx+1].address + 4 + val) & 0xffffffff
                    if tgt in (0x63e08b3c, 0x63e08b4c, 0x63e34054, 0x63e389d8):
                        hits.append((idx, f"PIC=0x{tgt:08x}"))
    print(f"\n--- {label} @ 0x{va:08x} (size=0x{sz:x}, {'fn_json' if va in fn_sizes else 'fallback'}, hits={len(hits)}) ---")
    shown = set()
    for idx, tag in hits[:12]:
        for j in range(max(0, idx - 1), min(len(insns), idx + 3)):
            if j in shown:
                continue
            shown.add(j)
            ins = insns[j]
            mark = f"  <<< {tag}" if j == idx else ""
            print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}{mark}")
PYEOF

echo ""
echo "=== 6. VERBATIM runs/camera_logs/20261211_222700/ CONTENTS ==="
for cand in "$DA/runs/camera_logs/20261211_222700" "$REPO/research/deep_analysis/runs/camera_logs/20261211_222700"; do
  if [[ -d "$cand" ]]; then
    echo "[INFO] dir=$cand"
    ls -la "$cand"
    for f in "$cand"/*; do
      if [[ -f "$f" ]]; then
        echo "--- FILE: $f ($(wc -c < "$f") B) ---"
        head -n 80 "$f"
      fi
    done
  fi
done

echo ""
echo "=== 7. TRIAGE EXIT CODE: $FAIL ==="
exit "$FAIL"
