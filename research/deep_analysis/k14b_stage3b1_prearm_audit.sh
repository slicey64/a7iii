#!/usr/bin/env bash
set -uo pipefail

PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"
REPO="/home/brennan/a7iii-deep-analysis"
DA="/home/brennan/a7iii-deep-analysis/research/deep_analysis"
MOD_DIR="/home/brennan/a7iii-deep-analysis/research/deep_analysis/route_f_stage3b1_mod"
PACK_DIR="/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main"
AVCAM="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
LIBMPR="/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so"

FAIL=0

if [[ ! -x "$PY" ]]; then
  echo "FATAL: pinned interpreter missing: $PY" >&2
  exit 2
fi

echo "=== 1. PINNED BINARIES, ARTIFACTS & UNMODIFIED-PRIOR-MODULE CHECK ==="
"$PY" -I - <<'PYEOF'
import hashlib, sys, tarfile
from pathlib import Path

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

checks = [
    ("av-cam.bin", Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"),
     18449784, "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"),
    ("libmpr.so", Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so"),
     12516292, "16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d"),
    ("RouteFStage3B1.mod (build)", Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/route_f_stage3b1_mod/build/RouteFStage3B1.mod"),
     14112, "8eb5e85191fef5592430046fda2c6900f36756e117f64167aaf0af34f0e4f4c2"),
    ("RouteFStage3B1.mod (staged)", Path("/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/RouteFStage3B1.mod"),
     14112, "8eb5e85191fef5592430046fda2c6900f36756e117f64167aaf0af34f0e4f4c2"),
    ("Step3ADump.mod (staged, must be unchanged)", Path("/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/Step3ADump.mod"),
     7140, "0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf"),
    ("RouteFStage3B0.mod (staged, must be unchanged)", Path("/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/RouteFStage3B0.mod"),
     14180, "748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494"),
]

bad = 0
for label, p, exp_sz, exp_h in checks:
    if not p.is_file():
        print(f"[FAIL] {label}: MISSING ({p})")
        bad += 1
        continue
    sz = p.stat().st_size
    h = sha256(p)
    ok = (sz == exp_sz and h == exp_h)
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {label}: size={sz} (exp {exp_sz}) sha256={h}")
    if not ok:
        print(f"       expected sha256={exp_h}")
        bad += 1

pack_dir = Path("/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main")
tar_p = pack_dir / "MLV2.TAR"
jit_p = pack_dir / "libJit.so"
for name, p in [("MLV2.TAR", tar_p), ("libJit.so", jit_p)]:
    if not p.is_file():
        print(f"[FAIL] {name}: MISSING ({p})")
        bad += 1
    else:
        print(f"[INFO] {name}: size={p.stat().st_size} sha256={sha256(p)}")

if tar_p.is_file():
    want_members = {
        "RouteFStage3B1.mod": (14112, "8eb5e85191fef5592430046fda2c6900f36756e117f64167aaf0af34f0e4f4c2"),
        "Step3ADump.mod": (7140, "0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf"),
        "RouteFStage3B0.mod": (14180, "748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494"),
    }
    seen = {}
    with tarfile.open(tar_p, "r") as tf:
        for m in tf.getmembers():
            base = Path(m.name).name
            if base in want_members and m.isfile():
                data = tf.extractfile(m).read()
                seen[base] = (len(data), hashlib.sha256(data).hexdigest())
    for k, (exp_sz, exp_h) in want_members.items():
        if k not in seen:
            print(f"[FAIL] MLV2.TAR member {k}: MISSING")
            bad += 1
        else:
            sz, h = seen[k]
            ok = (sz == exp_sz and h == exp_h)
            print(f"[{'PASS' if ok else 'FAIL'}] MLV2.TAR member {k}: size={sz} sha256={h}")
            if not ok:
                bad += 1

sys.exit(1 if bad else 0)
PYEOF
if [[ $? -ne 0 ]]; then FAIL=1; fi

echo ""
echo "=== 2. PA-CONVERTED DEFECT CHECK ON route_f_stage3b1.c ==="
"$PY" -I - <<'PYEOF'
import re, sys
from pathlib import Path

src_p = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/route_f_stage3b1_mod/route_f_stage3b1.c")
if not src_p.is_file():
    print(f"[FAIL] Missing {src_p}")
    sys.exit(1)

raw = src_p.read_text(encoding="utf-8", errors="replace")
# Strip C comments so documentation notes do not trigger false positives/negatives
no_comments = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
no_comments = re.sub(r"//[^\n]*", "", no_comments)
hex_vals = {int(m, 16) for m in re.findall(r"\b0[xX][0-9a-fA-F]+\b", no_comments)}

required_pas = [
    0x03e34058, 0x03e340bc, 0x03e34120, 0x03e34184, 0x03e341e8, 0x03e3424c,
    0x03e389f0, 0x03e38a18, 0x03e38a40, 0x03e38a68, 0x03e38a90, 0x03e38ab8,
    0x046a8650, 0x046a865c, 0x046a8680, 0x04717b58,
    0x0085d7d4, 0x800b6370, 0x800b6358,
    0x08700f00, 0x08700d80, 0x09000d80,
]

forbidden_vals = {
    0x03de8ed8: "DMM idx-4 A PA",
    0x03de8f80: "DMM idx-4 B PA",
    0x03de9028: "DMM idx-4 C PA",
    0x63de8ed8: "DMM idx-4 A VA",
    0x63de8f80: "DMM idx-4 B VA",
    0x63de9028: "DMM idx-4 C VA",
    0x0433a378: "Slot 1 +0x00 PA",
    0x0433a380: "Slot 1 +0x08 PA",
    0x6433a378: "Slot 1 +0x00 VA",
    0x6433a380: "Slot 1 +0x08 VA",
    0x04717b64: "dead st3cch[7] PA",
    0x04717978: "dead st3vsy[6] PA",
    0x04717984: "dead st3vsy[7] PA",
    0x64717b64: "dead st3cch[7] VA",
    0x64717978: "dead st3vsy[6] VA",
    0x64717984: "dead st3vsy[7] VA",
    0x03e08b3c: "mode table 0x63e08b3c PA",
    0x03e08b4c: "mode table 0x63e08b4c PA",
    0x0094d584: "dead libmpr table 0x94d584",
    0x6310f44f: "libmpr H=2304 word (must stay 2160 in 3B-1)",
}

bad = 0
missing = [f"0x{v:08x}" for v in required_pas if v not in hex_vals]
if missing:
    print(f"[FAIL] Missing required PA/constant(s) in code: {missing}")
    bad += 1
else:
    print(f"[PASS] All {len(required_pas)} required PA/constant values present in code")

found_bad = [(f"0x{v:08x}", desc) for v, desc in forbidden_vals.items() if v in hex_vals]
if found_bad:
    print(f"[FAIL] Forbidden target constant(s) present in code: {found_bad}")
    bad += 1
else:
    print(f"[PASS] Zero forbidden Stage-3B-1 targets ({len(forbidden_vals)} checked) present in code")

# Check whether 0x85d7d8 / 0x6307f44f appear (allowed only for read-only verification)
for v, name in [(0x85d7d8, "libmpr +0x85d7d8"), (0x6307f44f, "stock H=2160 word")]:
    if v in hex_vals:
        lines = [f"  L{i+1}: {ln.strip()}" for i, ln in enumerate(raw.splitlines()) if re.search(rf"0[xX]0*{v:x}\b", ln, re.I)]
        print(f"[INFO] {name} referenced at:")
        for l in lines:
            print(l)

sys.exit(1 if bad else 0)
PYEOF
if [[ $? -ne 0 ]]; then FAIL=1; fi

echo ""
echo "=== 3. RTOS THUMB-2 BLOB EXTRACTION, CAPSTONE DISASSEMBLY & STACK-DEPTH AUDIT ==="
"$PY" -I - <<'PYEOF'
import re, struct, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

src_p = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/route_f_stage3b1_mod/route_f_stage3b1.c")
raw = src_p.read_text(encoding="utf-8", errors="replace")

# Find all static const integer arrays in route_f_stage3b1.c
arr_re = re.compile(
    r"static\s+const\s+(?:unsigned\s+)?(u8|uint8_t|u16|uint16_t|u32|uint32_t)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;",
    re.S,
)

elem_fmt = {"u8": ("<B", 1), "uint8_t": ("<B", 1), "u16": ("<H", 2), "uint16_t": ("<H", 2), "u32": ("<I", 4), "uint32_t": ("<I", 4)}

md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md.detail = True

def guess_base_va(name: str) -> int:
    n = name.lower()
    if "vt2" in n or "slot2" in n or "timing2" in n or "setup" in n:
        return 0x64695d00
    if "vt5" in n or "vt14" in n or "patha" in n or "valid" in n or "wrap" in n:
        return 0x64695e40
    if "st3" in n or "cch" in n or "tramp" in n or "queue" in n or "helper" in n:
        return 0x64695f00
    return 0x64695000

blobs_found = 0
bad = 0

for m in arr_re.finditer(raw):
    ty, name, body = m.group(1), m.group(2), m.group(3)
    if not re.search(r"(blob|stub|tramp|vt2|vt5|vt14|cch|wrap|code|helper|stage3b1)", name, re.I):
        continue
    body_nc = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    body_nc = re.sub(r"//[^\n]*", "", body_nc)
    toks = [t.strip().rstrip("uUlL") for t in body_nc.split(",") if t.strip()]
    vals = []
    parse_ok = True
    for t in toks:
        try:
            vals.append(int(t, 0))
        except ValueError:
            parse_ok = False
            break
    if not parse_ok or not vals:
        print(f"[WARN] Skipping non-literal array {name}")
        continue

    fmt, sz = elem_fmt[ty]
    data = b"".join(struct.pack(fmt, v) for v in vals)
    base_va = guess_base_va(name)
    blobs_found += 1

    print(f"\n--- BLOB: {name} (type={ty}, elems={len(vals)}, bytes={len(data)}, assumed_va=0x{base_va:08x}) ---")
    # Raw u32 dump
    for off in range(0, len(data), 16):
        chunk = data[off:off+16]
        words = [f"{struct.unpack_from('<I', chunk, i)[0]:08x}" for i in range(0, len(chunk) - (len(chunk) % 4), 4)]
        rem = chunk[len(chunk) - (len(chunk) % 4):].hex()
        print(f"  raw 0x{base_va+off:08x}: {' '.join(words)}{(' ' + rem) if rem else ''}")

    # First pass: locate earliest pc-relative literal pool target inside blob
    lit_targets = set()
    all_insns = list(md.disasm(data, base_va))
    for ins in all_insns:
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            pc_aligned = (ins.address + 4) & ~3
            mo = re.search(r"#(-?0x[0-9a-fA-F]+|-?\d+)", ins.op_str)
            disp = int(mo.group(1), 0) if mo else 0
            tgt = pc_aligned + disp
            if base_va <= tgt < base_va + len(data):
                lit_targets.add(tgt)

    lit_start = min(lit_targets) if lit_targets else (base_va + len(data))
    print(f"  detected_literal_pool_start=0x{lit_start:08x} (code_bytes={lit_start - base_va}, lit_bytes={base_va + len(data) - lit_start})")

    code_bytes = data[:lit_start - base_va]
    fp_insns = []
    stack_events = []
    max_push_bytes = 0
    cur_depth = 0

    print("  [DISASM CODE]")
    for ins in md.disasm(code_bytes, base_va):
        bhex = ins.bytes.hex()
        print(f"    0x{ins.address:08x}: {bhex:<10s} {ins.mnemonic:<10s} {ins.op_str}")
        # Check FP/SIMD
        gnames = [md.group_name(g).lower() for g in ins.groups]
        if ins.mnemonic.startswith("v") or any(k in gn for gn in gnames for k in ("vfp", "neon", "fp")):
            fp_insns.append((ins.address, ins.mnemonic, ins.op_str))
        # Track stack-modifying / call / APSR instructions
        mn = ins.mnemonic.split(".")[0]
        if mn in ("push", "pop", "stmdb", "ldmia", "vpush", "vpop"):
            regs = re.findall(r"\b(?:r1[0-5]|r[0-9]|sb|sl|fp|ip|sp|lr|pc)\b", ins.op_str)
            delta = 4 * len(regs)
            if mn in ("push", "stmdb", "vpush"):
                cur_depth += delta
                if cur_depth > max_push_bytes:
                    max_push_bytes = cur_depth
                stack_events.append(f"0x{ins.address:08x} {ins.mnemonic} {ins.op_str} (+{delta} B, linear_depth={cur_depth} B)")
            else:
                cur_depth -= delta
                stack_events.append(f"0x{ins.address:08x} {ins.mnemonic} {ins.op_str} (-{delta} B, linear_depth={cur_depth} B)")
        elif mn in ("sub", "subs", "add", "adds") and ins.op_str.startswith("sp"):
            mo = re.search(r"#(0x[0-9a-fA-F]+|\d+)", ins.op_str)
            amt = int(mo.group(1), 0) if mo else -1
            sign = "+" if mn.startswith("sub") else "-"
            if amt >= 0:
                cur_depth = cur_depth + amt if sign == "+" else cur_depth - amt
                if cur_depth > max_push_bytes:
                    max_push_bytes = cur_depth
            stack_events.append(f"0x{ins.address:08x} {ins.mnemonic} {ins.op_str} ({sign}{amt} B, linear_depth={cur_depth} B)")
        elif mn in ("bl", "blx", "mrs", "msr"):
            stack_events.append(f"0x{ins.address:08x} {ins.mnemonic} {ins.op_str} (linear_depth={cur_depth} B, sp_mod8={cur_depth % 8})")

    if lit_start < base_va + len(data):
        print("  [LITERAL POOL]")
        for off in range(lit_start - base_va, len(data), 4):
            if off + 4 <= len(data):
                w = struct.unpack_from("<I", data, off)[0]
                print(f"    0x{base_va+off:08x}: .word 0x{w:08x}")

    print("  [STACK / CALL / APSR EVENTS]")
    for ev in stack_events:
        print(f"    {ev}")
    print(f"  [SUMMARY] max_linear_stack_bytes={max_push_bytes}, fp_simd_count={len(fp_insns)}")
    if fp_insns:
        print(f"  [FAIL] FP/SIMD instructions found: {fp_insns}")
        bad += 1

if blobs_found < 3:
    print(f"[WARN] Expected >= 3 RTOS code blobs, parsed {blobs_found} (Luna must inspect route_f_stage3b1.c fallback)")
    bad += 1

sys.exit(1 if bad else 0)
PYEOF
if [[ $? -ne 0 ]]; then FAIL=1; fi

echo ""
echo "=== 4. RE-RUN RouteFStage3B1 UNICORN SUITE (READ-ONLY) ==="
"$PY" -I "$MOD_DIR/test_route_f_stage3b1_unicorn.py"
if [[ $? -ne 0 ]]; then FAIL=1; fi

echo ""
echo "=== 5. VERBATIM OPENGATE_HANDOFF_REPLY42.md ==="
REPLY42=""
for cand in "$REPO/OPENGATE_HANDOFF_REPLY42.md" "$DA/OPENGATE_HANDOFF_REPLY42.md"; do
  if [[ -f "$cand" ]]; then REPLY42="$cand"; break; fi
done
if [[ -z "$REPLY42" ]]; then
  echo "[FAIL] OPENGATE_HANDOFF_REPLY42.md not found in $REPO or $DA"
  FAIL=1
else
  echo "[INFO] path=$REPLY42 bytes=$(wc -c < "$REPLY42") lines=$(wc -l < "$REPLY42")"
  cat "$REPLY42"
fi

echo ""
echo "=== 6. VERBATIM STAGE3B1_OPERATOR_RUNBOOK.md ==="
RB=""
for cand in "$DA/STAGE3B1_OPERATOR_RUNBOOK.md" "$REPO/STAGE3B1_OPERATOR_RUNBOOK.md"; do
  if [[ -f "$cand" ]]; then RB="$cand"; break; fi
done
if [[ -z "$RB" ]]; then
  echo "[FAIL] STAGE3B1_OPERATOR_RUNBOOK.md not found in $DA or $REPO"
  FAIL=1
else
  echo "[INFO] path=$RB bytes=$(wc -c < "$RB") lines=$(wc -l < "$RB")"
  cat "$RB"
fi

echo ""
echo "=== 7. AUDIT EXIT CODE: $FAIL ==="
exit "$FAIL"
