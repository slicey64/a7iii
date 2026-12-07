#!/bin/bash
# Stage 2 of the Wave 38/39 VTOTAL-bias experiment: the WRITE, and how to read its result.
#
# Stage 1 settled the premise. On a running camera (session M3K2_20261207T041816Z_dump) all four
# bias halfwords at 0x643450f8 +0xb0/+0xb2/+0xb4/+0xb6 read ZERO, while 52 of that object's 256
# bytes were live. So the pair is a dormant hook in an active structure, and nothing in the
# firmware is maintaining it.
#
# What the write does
#   Sets the halfword at 0x643451a8 to 320 -- two bytes of .bss, read back, rolled back if the
#   read-back disagrees. 0x63b74e18 then stores h[+0xb0] + h[+0xb4] into VTOTAL's first addend,
#   which it skips entirely while both are zero.
#
# What it cannot tell you in advance
#   That filler REPLACES the addend; it does not add to it. The addend's normal value lives in a
#   stack slot (sp+0x114) that no dump can see. So:
#       VTOTAL_after - VTOTAL_before  =  320 - (that unknown normal value)
#   The delta IS the measurement. If VTOTAL lands far from 3734 the sensor drive may simply not
#   run: expect a frozen or absent preview in that case.
#
# Reversing it
#   RAM only. Nothing is flashed. `--off` writes the zeros back; a restart or a battery pull also
#   clears it. The kit's `putback` step does NOT undo it -- putback restores design blocks, and
#   this write is not one.
#
# The interlock
#   The library refuses to write unless all eight bytes at 0x643451a8 are still zero, so if a
#   future boot ever fills them it declines rather than destroying live state.
#
# TWO THINGS THE FIRST REAL RUNS TAUGHT (2026-12-07), both of which shape the order below
#   1. A re-plug or power cycle CLEARS the write. Proven: the bias was still 320 from one session
#      to the next 40 s later, then read back as zero after the camera was re-plugged. So the
#      write and the measurement must happen in the SAME power cycle.
#   2. The tables are only rebuilt when the camera reconfigures the drive. test18 was judged from
#      a dump taken AFTER RECORDING, not straight after the patch. So a write followed immediately
#      by a read shows nothing even if the lever works: something must make the generator re-run
#      with the bias in place. Record a short clip between the write and the check.
#
# Both levels now print the live VTOTAL from rt_t18/rt_t40 either side of the write, so the
# measurement rides in this step's own ~32 KB result. No 352 KB dump is needed, which also dodges
# the intermittent read-back stall -- though note that stall hits small results too, so it is not
# a size effect; just run the step again.
#
# Steps, in order.
#   ./vtotal_bias_stage2.sh --dry-run        packets only, nothing is sent
#   sudo ./vtotal_bias_stage2.sh --write     the write; prints VTOTAL before and after
#        >>> now, WITHOUT re-plugging: put the camera in movie mode and record a few seconds <<<
#   sudo ./vtotal_bias_stage2.sh --check     runs the same step again: it REFUSES, which proves
#                                            the bias survived, and prints the current VTOTAL
#   sudo ./vtotal_bias_stage2.sh --off       put the zeros back
#
#   The answer is the VTOTAL in --check against the VTOTAL in --write's "before" line.
#   Stock is 3734 (0x0e96) in all ten slots.
#
# THE STRONGER MEASUREMENT (use this once a clip has been recorded with the bias set)
#   The ten slots the --check line prints are only ten halfwords. The live drive at dump time was
#   455 x 3300, while those slots hold 3734 -- so they are a mode table entry that the recorded
#   mode need not touch. A full dump compares ALL 52 ranges, and the noise floor is near zero:
#   two independent stock dumps agree byte for byte in 49 of 52, varying only in sync_stamps,
#   cam_core_state and image_page. Outside those three, any difference at all is signal.
#
#   sudo ./vtotal_bias_stage2.sh --write     set the bias
#        >>> record a clip, without switching the camera off <<<
#   sudo ./vtotal_bias_stage2.sh --after     a full read-only dump
#        ./vtotal_bias_stage2.sh --diff      every range, against the stock baseline
#
#   ./vtotal_bias_stage2.sh --compare        the ten VTOTAL slots of the last two full dumps
#   sudo ./vtotal_bias_stage2.sh --baseline  a full read-only dump
#
# If a step ends with "service answer stalled", that is the known intermittent read-back flake
# (FINDINGS Wave 39 run 1): run the same step again. Note the write may ALREADY have happened --
# it is done before the result is read back, so check with --check rather than repeating --write.
#
set -u
CALLER_PWD="$PWD"
cd "$(dirname "$0")" || exit 1
HERE="$PWD"
FW=${FW:-/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin}
SCRIPTS="$HERE/../research/deep_analysis/scripts"
PRIVATE=${PRIVATE:-"$HERE/../windows/camera_private"}   # overridable so --compare can be tested on synthetic sessions

resolve() { case "$1" in /*) printf '%s\n' "$1" ;; *) printf '%s\n' "$CALLER_PWD/$1" ;; esac; }

usage() { awk 'NR>1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

verify() {
  echo "== verifying the stage-2 design against the firmware (wave40 selftest) =="
  FW="$FW" python3 -I -B "$SCRIPTS/wave40.py" selftest | tail -3
  FW="$FW" python3 -I -B "$SCRIPTS/wave40.py" selftest \
    | grep -q "SELFTEST PASS" || { echo "design verification FAILED; not running" >&2; exit 1; }
}

# The delta between the two most recent dump sessions that carry the bias object.
compare() {
  python3 -I -B - "$PRIVATE" <<'PYEOF'
import struct, sys
from pathlib import Path

priv = Path(sys.argv[1])
sess = sorted(d for d in priv.glob("M3K2_*_dump")
              if (d / "mem_vt_bias_obj_0x643450f8.bin").exists()
              and next(iter(d.glob("mem_rt_t18_0x*.bin")), None))
if len(sess) < 2:
    sys.exit(f"need two dump sessions holding the bias object; found {len(sess)}")
before, after = sess[-2], sess[-1]


def read(d):
    obj = (d / "mem_vt_bias_obj_0x643450f8.bin").read_bytes()
    bias = struct.unpack_from("<H", obj, 0xB0)[0]
    out = {}
    for nm in ("rt_t18", "rt_t40"):
        f = next(iter(d.glob(f"mem_{nm}_0x*.bin")), None)
        b = f.read_bytes()
        # the ten slots Wave 39 pinned as the receiver's VTOTAL
        out[nm] = [struct.unpack_from("<H", b, o)[0]
                   for o in (0x1A4, 0x1D8, 0x20C, 0x240, 0x274, 0x2A8, 0x2DC, 0x310, 0x378, 0x5B4)]
    return bias, out


b0, t0 = read(before)
b1, t1 = read(after)
print(f"before : {before.name}\nafter  : {after.name}\n")
print(f"bias halfword at 0x643451a8 : {b0} -> {b1}")
if b0 == b1:
    print("  the bias halfword did not change between these two dumps.")
    print("  Either the write step has not run yet, or it refused. Check its result text.")
for nm in ("rt_t18", "rt_t40"):
    print(f"\n{nm} at the ten VTOTAL slots:")
    print(f"  before {t0[nm]}")
    print(f"  after  {t1[nm]}")
    d = [y - x for x, y in zip(t0[nm], t1[nm])]
    print(f"  delta  {d}")
    if set(d) == {0}:
        print("  NO CHANGE: these slots did not move.")
    else:
        uniq = sorted(set(v for v in d if v))
        print(f"  CHANGED by {uniq}.")
        if b1 and len(uniq) == 1:
            print(f"  => the addend's normal value was {b1 - uniq[0]} "
                  f"(written {b1}, VTOTAL moved {uniq[0]:+d})")
PYEOF
}

case "${1-}" in
  ""|-h|--help) usage; exit 0 ;;
  --compare) compare; exit $? ;;
  --diff)
    # Every range of the newest dump against a stock baseline; the default baseline is the one
    # whose noise floor is measured in diff_dump.py's own selftest.
    BASE=${2:-"$PRIVATE/M3K2_20261207T043521Z_dump"}
    [ $# -ge 2 ] && BASE="$(resolve "$2")"
    NEW=${3:-}
    if [ -n "$NEW" ]; then NEW="$(resolve "$3")"; else
      NEW=$(ls -dt "$PRIVATE"/M3K2_*_dump 2>/dev/null | while read -r d; do
              [ "$(cd "$d" && pwd)" = "$(cd "$BASE" && pwd)" ] && continue
              [ -f "$d/mem_vt_bias_obj_0x643450f8.bin" ] && { printf '%s\n' "$d"; break; }; done)
    fi
    [ -n "$NEW" ] || { echo "no dump session other than the baseline holds the bias object." >&2
                       echo "Take a dump after the write and the recording, then run --diff." >&2
                       exit 1; }
    python3 -I -B "$HERE/diff_dump.py" --selftest | tail -3
    exec python3 -I -B "$HERE/diff_dump.py" "$BASE" "$NEW" ;;
  --build)
    cd "$HERE/../windows/tools/camera_tests/K2_open_gate/helper" || exit 1
    PATH="/home/brennan/.venv-a7iii/bin:$PATH" bash build_m3og.sh | grep -E "vtbias"
    exit $? ;;
  --dry-run)  verify; STEP=vtbias;     MODE=--dry-run ;;
  --write)    verify; STEP=vtbias;     MODE=--go ;;
  --check)    verify; STEP=vtbias;     MODE=--go ;;   # same step; it refuses if the bias is set
  --baseline) verify; STEP=dump;       MODE=--go ;;
  --after)    verify; STEP=dump;       MODE=--go ;;
  --off)              STEP=vtbias_off; MODE=--go ;;
  *) echo "unknown option: $1" >&2; echo >&2; usage >&2; exit 2 ;;
esac
shift

echo "== kit step: $STEP $MODE =="
M3_SCRIPT=K2_open_gate/m3og.py exec "$HERE/run.sh" "$STEP" "$MODE" "$@"
