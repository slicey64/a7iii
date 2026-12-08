#!/bin/bash
# Stage 1 of the Wave 38 VTOTAL-bias experiment: a READ-ONLY dump, then decode it.
#
# What it does, and does not do
#   It runs the kit's `dump` step, which writes nothing to the camera, and reads
#   back two numbers that decide whether the Wave 38 lever is real:
#     vt_bias_obj +0xb0/+0xb2/+0xb4/+0xb6   the candidate VTOTAL bias halfwords
#     rt_t18 / rt_t40                        the receiver's live VTOTAL (3734 stock)
#   It does NOT write to the camera. Stage 2 (the write) is deliberately not here:
#   the filler at 0x63b74e18 REPLACES VTOTAL's first addend rather than adding to
#   it, and that addend's normal value is a stack slot no dump can see, so the
#   effect of a write is not predictable from the firmware image alone. Measure
#   first. See research/deep_analysis/FINDINGS.md Wave 38/39 and docs/01-open-gate.md.
#
# Usage
#   bash linux/vtotal_bias_test.sh --dry-run                 # sends nothing; shows the packets
#   sudo bash linux/vtotal_bias_test.sh --go                 # real camera, read-only
#   bash linux/vtotal_bias_test.sh --decode <result.txt>     # decode a result file you already have
#
# Before --go: camera in the service/Jiritsu state the kit expects, firmware 4.04,
# as for any other K2 step. The kit asks for --firmware-shown 4.04 itself.
set -u
CALLER_PWD="$PWD"                      # keep it: relative paths the user typed are theirs, not ours
cd "$(dirname "$0")" || exit 1
HERE="$PWD"

# Resolve a user-supplied path against the directory they ran us from.
resolve() {
  case "$1" in
    /*) printf '%s\n' "$1" ;;
    *)  printf '%s\n' "$CALLER_PWD/$1" ;;
  esac
}
KIT="$HERE/../windows/tools/camera_tests/K2_open_gate/m3og.py"

decode() {
  # Pull the two interesting ranges out of a dump result file.
  python3 - "$1" <<'PY'
import re, sys, pathlib
t = pathlib.Path(sys.argv[1]).read_text(errors="replace")

def grab(name):
    """The dump prints:  == mem <name> va 0xVA phys 0xP len 0xL
                         0xVA <hex bytes, no separators>
                         ...
                         == end"""
    m = re.search(rf"^== mem {re.escape(name)} va (0x[0-9a-f]+) phys \S+ len (0x[0-9a-f]+)\s*$",
                  t, re.M)
    if not m:
        return None, None, None
    base, length = int(m.group(1), 16), int(m.group(2), 16)
    buf = bytearray(length)
    seen = bytearray(length)
    rest = t[m.end():]
    if rest.startswith("\n"):
        rest = rest[1:]
    for line in rest.splitlines():
        if line.startswith("== "):
            break
        if not line.strip():
            continue
        d = re.match(r"^0x([0-9a-f]{8}) ([0-9a-fA-F]+)\s*$", line)
        if not d:
            continue
        off = int(d.group(1), 16) - base
        raw = bytes.fromhex(d.group(2))
        if 0 <= off <= length - len(raw):
            buf[off:off + len(raw)] = raw
            seen[off:off + len(raw)] = b"\x01" * len(raw)
    return m.group(0), bytes(buf), bytes(seen)

head, b, seen = grab("vt_bias_obj")
if b is None:
    print("vt_bias_obj not found in this result file.")
    print("The dump library in use predates the Wave 39 change: rebuild it with")
    print("  bash linux/vtotal_bias_test.sh --build")
    print("and run the dump again.")
    sys.exit(2)
print(head)
need = (0xb0, 0xb2, 0xb4, 0xb6)
if not all(seen[o] and seen[o + 1] for o in need):
    print("  the bias halfwords were not all recovered from this file"); sys.exit(2)
vals = {o: b[o] | (b[o + 1] << 8) for o in need}
for o, v in vals.items():
    print(f"  +0x{o:02x} = {v:5}  (0x{v:04x})")
nz = [f"+0x{o:02x}" for o, v in vals.items() if v]
print()
if not nz:
    print("  ALL FOUR ARE ZERO, live as in ROM.")
    print("  -> the pair is dormant: 0x63b74e18 skips its store, and nothing in the")
    print("     firmware maintains these fields. Stage 2 is worth building, and a RAM")
    print("     write to +0xb0 should not be fought by anything.")
else:
    print(f"  NON-ZERO: {', '.join(nz)}")
    print("  -> something DOES fill this object, so Wave 38's 'written by nothing on")
    print("     any channel' bound is incomplete. Find the writer before stage 2, and")
    print("     stage 2 must preserve the live value.")
print()
for nm in ("rt_t18", "rt_t40"):
    h2, bb, sn = grab(nm)
    if bb is None:
        print(f"{nm}: not present in this result file"); continue
    hits = [i for i in range(0, len(bb) - 1, 2)
            if sn[i] and sn[i + 1] and (bb[i] | (bb[i + 1] << 8)) == 3734]
    print(f"{nm}: {len(bb)} bytes; halfwords equal to 3734 (stock VTOTAL): {len(hits)}"
          + (f" at {[hex(i) for i in hits[:8]]}" if hits else ""))
print()
print("Record both numbers in FINDINGS Wave 39 before running any write step.")
PY
}

case "${1:-}" in
  --decode)
    [ $# -ge 2 ] || { echo "usage: $0 --decode <session-dir, or m3og_result.txt>" >&2; exit 2; }
    TARGET="$(resolve "$2")"
    # The kit also extracts every DUMP range to its own .bin in the session folder,
    # which is far more robust than re-parsing the text. Prefer it when present.
    DIR="$TARGET"; [ -f "$TARGET" ] && DIR="$(dirname "$TARGET")"
    BIN="$DIR/mem_vt_bias_obj_0x643450f8.bin"
    if [ -f "$BIN" ]; then
      python3 -I -B "$HERE/decode_vt_bias.py" "$DIR"; exit $?
    fi
    if [ ! -f "$TARGET" ]; then
      echo "not found: $TARGET" >&2
      echo "pass either the session folder (windows/camera_private/M3K2_*_dump) or its m3og_result.txt" >&2
      exit 2
    fi
    decode "$TARGET"; exit $? ;;
  --build)
    H="$HERE/../windows/tools/camera_tests/K2_open_gate/helper"
    PY="${ZIG_PYTHON:-$HOME/.venv-a7iii/bin/python}"
    "$PY" -c "import ziglang" 2>/dev/null || { echo "ziglang not installed for $PY (pip install ziglang==0.13.0)" >&2; exit 1; }
    cd "$H" || exit 1
    "$PY" -m ziglang cc -target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4 \
      -marm -mno-unaligned-access -std=gnu11 -Os -Wall -Wextra -Werror -fPIC -shared \
      -nostdlib -ffreestanding -fno-builtin -fno-stack-protector \
      -fno-asynchronous-unwind-tables -fno-unwind-tables -fvisibility=hidden \
      -fomit-frame-pointer -fno-ident -Wl,-soname,libJit.so -Wl,--no-undefined \
      -Wl,-z,now -Wl,--build-id=none -Wl,-z,max-page-size=4096 -g0 -s \
      -DLEVEL=1 m3og.c -o libJit_m3og_dump.so || exit 1
    echo "built libJit_m3og_dump.so  $(sha256sum libJit_m3og_dump.so | cut -d' ' -f1)  $(wc -c < libJit_m3og_dump.so) bytes"
    echo "if that hash differs from the one in m3og.py's STEPS['dump'], update it there."
    exit 0 ;;
  --dry-run|--go) ;;
  *)
    awk 'NR>1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
esac

# verify the design and the built library before touching the camera
if [ -x /usr/bin/python3 ]; then
# The invoking user's home, even under sudo -- sudo resets HOME to /root, which
# silently pointed FW and A7_PYTHON at /root/... and failed design verification.
REAL_HOME="$HOME"
if [ -n "${SUDO_USER:-}" ]; then
  _sudo_home="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
  [ -n "$_sudo_home" ] && REAL_HOME="$_sudo_home"
fi
  FW="${FW:-$REAL_HOME/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin}"
  if [ -f "$FW" ]; then
    echo "== verifying the test design against the firmware (wave39 selftest) =="
    FW="$FW" python3 -I -B "$HERE/../research/deep_analysis/scripts/wave39.py" selftest | tail -3
    FW="$FW" python3 -I -B "$HERE/../research/deep_analysis/scripts/wave39.py" selftest \
      | grep -q "SELFTEST PASS" || { echo "design verification FAILED; not running" >&2; exit 1; }
  else
    echo "note: \$FW not found, skipping design verification" >&2
  fi
fi

echo "== running the kit's read-only dump =="
M3_SCRIPT=K2_open_gate/m3og.py exec "$HERE/run.sh" dump "$@"
