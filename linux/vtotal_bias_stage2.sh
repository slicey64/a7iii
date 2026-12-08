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
#   `--off` IS THE ONLY RELIABLE UNDO. Nothing is flashed, but "RAM only" does not mean "gone at
#   the next power-on": this camera warm-boots by RESUMING A SAVED RAM IMAGE (klog: WARMBOOT, "PM:
#   Low-level resume complete", per-driver "UDIF: resume"), so a write can be carried into that
#   image and restored on every boot. Measured 2026-12-07 (Wave 47): the 045611Z write read back as
#   320 on two later boots with different boot fingerprints, the second after a 10-SECOND BATTERY
#   PULL. Run --off, and only then treat the camera as stock. `putback` does NOT undo it either --
#   putback restores design blocks, and this write is not one.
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
# THE MEASUREMENT, in order. This is the run to do.
#   ./vtotal_bias_stage2.sh --dry-run        packets only, nothing is sent
#   sudo ./vtotal_bias_stage2.sh --write     the write; prints the bias before and after
#        >>> now, WITHOUT re-plugging or powering off: put the camera in movie mode and
#        >>> record a few seconds. The generator only runs when the drive reconfigures.
#   sudo ./vtotal_bias_stage2.sh --after     a full read-only dump
#        ./vtotal_bias_stage2.sh --diff      every range against the stock baseline, with
#                                            rt_t18/rt_t40 reported by row and column
#   sudo ./vtotal_bias_stage2.sh --off       put the zeros back
#
#   Why a full dump and not the ten slots the --write line prints. Wave 41 decoded what those
#   offsets are: rt_t18 and rt_t40 are each a 47 x 52-byte mode table (2444 = 47 x 52 exactly,
#   26 halfword columns a row), and the ten offsets are ONE COLUMN (c2) of ten rows. The live
#   drive at dump time was 455 x 3300, and 3300 is a DIFFERENT column -- c12/c13 -- of a
#   different row (r25, whose own c2 is 3236). The ten slots could not have answered the
#   question whichever way they read.
#
#   A full dump compares ALL 52 ranges, and the noise floor is near zero: two independent stock
#   dumps agree byte for byte in 49 of 52, varying only in sync_stamps, cam_core_state and
#   image_page. Outside those three, any difference at all is signal.
#
#   HOW TO READ A NULL. A change in rt_t18/rt_t40 is sufficient evidence the lever works. No
#   change is NOT evidence it failed, for two reasons:
#     - 0x63b652d0 stores its computed VTOTAL into its fourth argument (+0x72/+0x74/+0x76/+0x78 of
#       a descriptor at least 0x1b2 bytes long), not into these tables, so rt_t18 is downstream by
#       at least one copy that has never been shown to happen; and
#     - the generator may not run at all. It is one arm of a four-way dispatch in 0x63b7081c,
#       behind BYTE +6 of the object at 0x64616546: non-zero there and 0x63b6ed18 runs instead.
#       The dump now carries that byte as the mode_sel range -- read it first (Wave 45).
#
#   Wave 44 took this measurement: the bias was in place through a recording and NOTHING moved --
#   sgc1_param byte-identical (the camera's own H455 x V3300), rt_t18/rt_t40 identical in all
#   1222 halfwords each. Which of the two reasons above explains it is what mode_sel decides.
#
# The shorter check, if you only want to know the bias survived
#   sudo ./vtotal_bias_stage2.sh --check     the same step again: it REFUSES, which proves the
#                                            bias is still in place, and prints the ten offsets
#
# Other steps
#   ./extract_result.py <session>            turn a stalled run's partial_answer.txt into the
#                                            kit's mem_*.bin files, so --diff works on it
#   ./vtotal_bias_stage2.sh --table [sess]   print a session's mode table, 47 rows x 26 columns
#
# THE ROW-25 LEVER (Wave 48/49), which supersedes the bias above
#   The bias is retired. It was written, read back, persistent across boots, and survived a forced
#   drive reconfiguration (4K 24p -> HD 120p -> 4K 24p) without moving the drive by one line --
#   four nulls, the last of which cannot be explained by "nothing recomputed VTOTAL".
#
#   What the hardware does follow is a TABLE CELL: rt_t18/rt_t40 row 25, c12 at +0x52c (and c13 at
#   +0x52e, with c8 at +0x524 holding V-1). In every one of the nine dump sessions on record --
#   two days, four boots -- row 25 c12 has equalled sgc1_param +0x3c, the camera's own V.
#
#     ./vtotal_bias_stage2.sh --vrow-dry        show what it would send, no camera write
#     ./vtotal_bias_stage2.sh --vrow            write 3300 -> 3620 (+320), six halfwords
#     (then force 4K 24p -> HD 120p -> 4K 24p, because the tables are installed once)
#     ./vtotal_bias_stage2.sh --after           dump
#     ./vtotal_bias_stage2.sh --diff            read sgc1_param +0x3c
#     ./vtotal_bias_stage2.sh --vrow-off        the ONLY undo; a restart does not undo it
#
#   It refuses unless all six cells still read exactly 3299/3300/3300, and nothing is written
#   until all six have been read and checked, so a half-written row is not possible.
#
# RT_T14, WHICH SUPERSEDES THE ROW-25 LEVER IN TURN (Wave 50)
#   --vrow moved nothing: the drive stayed 455 x 3300 across a mode cycle with three recordings
#   while the cell read 3620. That dissociates rt_t18/rt_t40 from the hardware experimentally.
#   rt_t14 survived the same test still matching it, and it is the only one of the three tables
#   that carries H as well as V: entry 25 is (455, 3300), equal to sgc1_param +0x38/+0x3c in all
#   11 dump sessions, while 455 occurs NOWHERE in rt_t18.
#
#     ./vtotal_bias_stage2.sh --vrow-off        put rt_t18/rt_t40 back (level 48 insists on it)
#     ./vtotal_bias_stage2.sh --vrow14          V 3300 -> 3620 in rt_t14 entries 19, 22, 25
#     (then 4K 24p -> HD 120p -> 4K 24p, recording in each)
#     ./vtotal_bias_stage2.sh --after
#     ./vtotal_bias_stage2.sh --diff
#     ./vtotal_bias_stage2.sh --vrow14-off      the ONLY undo
#
# THE HEIGHT, WHICH IS WHAT OPEN GATE ACTUALLY NEEDS (Wave 53/54)
#   --vrow14 works: V 3300 -> 3620 moved the drive, 41.708 ms -> 45.753 ms. But Wave 53 showed
#   that lever is ISOLATED -- raising V moved nothing in any of 23 encoder and readout ranges --
#   and the height is a separate field: e24 and e25 share height 2160 with different V. So more
#   frame time does not buy more picture.
#
#     ./vtotal_bias_stage2.sh --vrow14-off      put the siblings back (level 64 insists)
#     ./vtotal_bias_stage2.sh --vheight         e25 height 2160 -> 2560, V -> 3620
#     (then 4K 24p -> HD 120p -> 4K 24p, recording in each)
#     ./vtotal_bias_stage2.sh --after ; --diff
#     ./vtotal_bias_stage2.sh --vheight-off     the ONLY undo
#
#   DO NOT RESTART THE CAMERA BETWEEN THE WRITE AND THE MODE CYCLE. Wave 55 cost a whole run to
#   this: a restart re-runs the installer, which REBUILDS rt_t14/rt_t18/rt_t40 from firmware, so
#   the table write is silently gone. (A .bss write such as the bias halfword does survive -- two
#   different persistence classes.) The mode cycle is what makes the drive pick the table up, so
#   write, then cycle, then dump, all in one power-on. --diff now prints whether the uptime fell
#   between two dumps, which is how to tell.
#
#   DO NOT EXPECT A TALLER RECORDING. 3840x2160 is asserted in six other places this does not
#   write. The readout and the encoder will disagree. The question is whether the drive follows
#   the height at all -- the same question V faced, and the answer decides whether open gate is a
#   short list of fields or something else entirely.
#
# e19 REVERSAL (latest captured result, 2026-12-07)
#   The successful --ve19 wrote e19 V=3620; the salvaged after-dump read drive V=3620 too. e22/e25
#   remained stock. That comparison also includes clearing the bias from 320 to 0, so confirm by
#   undoing e19 while bias remains zero:
#
#     ./vtotal_bias_stage2.sh --ve19-off --firmware-shown 4.04
#     >>> record 4K 24p, HD 120p, then 4K 24p, without restarting
#     ./vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     python3 -I -B linux/extract_result.py <new-after-session>   # only if the result stalled
#     python3 -I -B linux/diff_dump.py \
#       windows/camera_private/M3K2_20261207T190926Z_dump <new-after-session>
#
#   A return to drive V3300 with e19 restored confirms e19's role. If it stays at 3620, first
#   verify that the mode cycle happened; then dump again before considering e22. Do not run --ve22
#   while e19 is still patched. The levels each change one 32-bit V word and have an explicit undo.
#   Level ve19 itself refuses unless the bias, rt_t18/rt_t40 row 25, e22 and e25 are stock.
#   Nothing is flashed; the edits are in camera RAM and the undo levels restore them explicitly.
#   Build and show the pinned hashes with --build before connecting the camera.
#
# WAVE 58 TARGET: isolate e19 w27 first (74/76), then try the tall window (75/77).
#   Levels 72/73 are superseded by ve19tall/ve19tall_off. The w27-only pair changes only
#   0x64200954, 1154 <-> 1362. The tall pair changes e19 w3/w20/w27 together to 3911/1332/1362
#   and restores 3300/1124/1154. It runs about 40.4 Hz (2 x 20.2), not 2 x 23.976, so a
#   downstream rate check may refuse it. Neither pair establishes that the file geometry follows.
#   All four levels require e19 H455/W2000, stock e22/e25 and rt_t18/rt_t40 row 25, and zero
#   VTOTAL-bias bytes. ON levels require exact e19 source values; OFF levels require the exact
#   values written by their paired ON level. Run each pair's dry path first.
#
#   Recommended e19 H/height probe sequence (levels 70–73), all within one power-on and with no restart between a write,
#   its recording cycle, and its dump. Keep the full session directories for explicit diffs:
#
#     ./linux/vtotal_bias_stage2.sh --baseline --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19h-dry --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19h --firmware-shown 4.04
#     >>> record 4K 24p, HD 120p, then 4K 24p; record a short clip in each, without restarting
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     python3 -I -B linux/diff_dump.py <baseline-session> <ve19h-session>
#     ./linux/vtotal_bias_stage2.sh --ve19h-off --firmware-shown 4.04
#     >>> repeat the same 4K 24p -> HD 120p -> 4K 24p recording cycle
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     python3 -I -B linux/diff_dump.py <ve19h-session> <ve19h-off-session>
#
#     ./linux/vtotal_bias_stage2.sh --ve19ht-dry --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19ht --firmware-shown 4.04
#     >>> record 4K 24p, HD 120p, then 4K 24p; record a short clip in each, without restarting
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     python3 -I -B linux/diff_dump.py <ve19h-off-session> <ve19ht-session>
#     ./linux/vtotal_bias_stage2.sh --ve19ht-off --firmware-shown 4.04
#     >>> repeat the same 4K 24p -> HD 120p -> 4K 24p recording cycle
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     python3 -I -B linux/diff_dump.py <ve19ht-session> <ve19ht-off-session>
#
#   H result: compare e19 w2 and sgc1_param +0x38. If the live H changes to 456 after the cycle,
#   e19 H is live on this path; this does not test H=384. If it stays 455 despite e19 w2=456 in
#   the dump and a confirmed cycle, no H propagation was observed. Height result: the question is
#   whether e19 w20=1332 changes any downstream readout geometry. Neither result promises a taller
#   recording; two independent output assertions are baked ROM u16 values, and these levels do not
#   write them. Use explicit session-to-session diff paths, never the default stock comparison.
#
# WAVE 58 SEQUENCE (run only after the code is built and pinned): w27 alone, then its undo, then
#   the full tall-window attempt and its undo. Keep each write, recording cycle and dump in one
#   power-on. Level 75 uses 3911 x 455 timing units, about 40.4 Hz (2 x 20.2), not 2 x 23.976.
#   A downstream rate check may refuse that rate; record the result as evidence.
#
#     ./linux/vtotal_bias_stage2.sh --ve19w27-dry --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19w27 --firmware-shown 4.04
#     >>> record 4K 24p -> HD 120p -> 4K 24p, then dump without restarting
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19w27-off --firmware-shown 4.04
#     >>> repeat the mode/recording cycle, then dump without restarting
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#
#     ./linux/vtotal_bias_stage2.sh --ve19tall-dry --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19tall --firmware-shown 4.04
#     >>> record 4K 24p -> HD 120p -> 4K 24p, then dump without restarting
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --ve19tall-off --firmware-shown 4.04
#     >>> repeat the mode/recording cycle, then dump without restarting
#     ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
#
# STAGE C LOGGING HOOK (levels 86/87; offline build and harness required first)
# Pipeline: Claude does the thinking; Codex does the doing. Firmware analysis, builds, and hashes are Codex work;
# experiment design, evidence judgement, and verification stay with Claude.
#   Pipeline: Claude does the thinking; Codex does the doing. Evidence judgement and verification stay with Claude.
#   Hook vtable A slot 6 at 0x646bb260, used by FUN_63ced432 to select an rt_t14 row.
#   Records the context, selected row, selector, returned pointer and w27. It does not prove the
#   returned row becomes the sgc1_param staging block.
#   IMPORTANT: the helper writes executable bytes through /dev/mem pread/pwrite but has no explicit
#   instruction-cache synchronization. Treat --hook as blocked until Claude reviews that platform path.
#   Do not install while recording. The existing service workflow needs the powered camera in USB
#   Mass Storage/service mode. It pauses the imaging path during the helper session; return to movie
#   mode afterward, allow the copy path to run, then reconnect for off and the read-only SHM dump.
#   Keep the same power-on between install, observation, off and dump. A restart/battery pull also
#   removes the RAM redirect, but erases its records. These lines are operator notes only.
#
#     ./linux/vtotal_bias_stage2.sh --hook-dry --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --hook --firmware-shown 4.04
#     # Leave service mode, return to movie mode, and let the intended path run; no restart.
#     ./linux/vtotal_bias_stage2.sh --hook-off-dry --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --hook-off --firmware-shown 4.04
#     ./linux/vtotal_bias_stage2.sh --liro-shm --firmware-shown 4.04
#   Decode mem_liro_shm_0x64860000.bin using LOGGING_HOOK_DESIGN.md §3.
#   The offline harness does not establish camera cache behavior or frame timing.
#   ./vtotal_bias_stage2.sh --table A B      only the cells that changed between two sessions
#   ./vtotal_bias_stage2.sh --compare        the ten Wave 39 offsets of the last two full dumps
#   sudo ./vtotal_bias_stage2.sh --baseline  a full read-only dump
#
# If a step ends with "service answer stalled", that is the known intermittent read-back flake
# (FINDINGS Wave 39 run 1): run the same step again. Note the write may ALREADY have happened --
# it is done before the result is read back, so check with --check rather than repeating --write.
#
# STEP 0 READ-ONLY COVERAGE (each flag runs wave40, wave45 and salvage verification first)
#   --tail-pre / --tail-pre-dry       first half of 0x6481b300..0x6485ffff
#   --tail-pre-2 / --tail-pre-2-dry   second half of that range
#   --liro-shm / --liro-shm-dry       0x64860000..0x64863fff
#   --liro-code / --liro-code-dry     0x64864000..0x64867fff
#   --tail-post / --tail-post-dry     first half of 0x64868000..0x648c5ffc
#   --tail-post-2 / --tail-post-2-dry second half of that range
#   --context / --context-dry         selector object 0x641fec38..0x641fece7, decoded on screen
#   --sweep / --sweep-dry --start VA --size BYTES --needle WORD
#   Dry forms are transport simulations; omit -dry for a read-only camera session.
# Example general sweep:
#   ./linux/vtotal_bias_stage2.sh --sweep --start 0x64000000 --size 0x00400000 --needle 0x64200000
# Example context read:
#   ./linux/vtotal_bias_stage2.sh --context --firmware-shown 4.04
#
set -u
CALLER_PWD="$PWD"
SELF=$(cd "$(dirname "$0")" && printf '%s/%s\n' "$PWD" "$(basename "$0")")
cd "$(dirname "$0")" || exit 1
HERE="$PWD"
# The invoking user's home, even under sudo -- sudo resets HOME to /root, which
# silently pointed FW and A7_PYTHON at /root/... and failed design verification.
REAL_HOME="$HOME"
if [ -n "${SUDO_USER:-}" ]; then
  _sudo_home="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
  [ -n "$_sudo_home" ] && REAL_HOME="$_sudo_home"
fi
FW=${FW:-$REAL_HOME/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin}
A7_PYTHON=${A7_PYTHON:-$REAL_HOME/.venv-a7iii/bin/python3}
SCRIPTS="$HERE/../research/deep_analysis/scripts"
PRIVATE=${PRIVATE:-"$HERE/../windows/camera_private"}   # overridable so --compare can be tested on synthetic sessions

resolve() { case "$1" in /*) printf '%s\n' "$1" ;; *) printf '%s\n' "$CALLER_PWD/$1" ;; esac; }

# $0 is relative to the caller's cwd, and we have already cd'd, so read $SELF.
usage() { awk 'NR>1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "$SELF"; }

verify() {
  echo "== verifying the stage-2 design against the firmware (wave40 selftest) =="
  FW="$FW" python3 -I -B "$SCRIPTS/wave40.py" selftest | tail -3
  FW="$FW" python3 -I -B "$SCRIPTS/wave40.py" selftest \
    | grep -q "SELFTEST PASS" || { echo "design verification FAILED; not running" >&2; exit 1; }
  # The dispatch above the generator, and the mode_sel range the dump library now carries.
  echo "== verifying the mode_sel range and the dispatch (wave45 selftest) =="
  FW="$FW" python3 -I -B "$SCRIPTS/wave45.py" selftest | tail -2
  FW="$FW" python3 -I -B "$SCRIPTS/wave45.py" selftest \
    | grep -q "SELFTEST PASS" || { echo "wave45 gates FAILED; not running" >&2; exit 1; }
  # The reader's salvage path, which decides whether a stalled answer costs you the whole run.
  echo "== verifying the partial-answer salvage (reader + pre-flight) =="
  python3 -B "$HERE/test_partial_answer.py" | tail -2
  python3 -B "$HERE/test_partial_answer.py" \
    | grep -q "SELFTEST PASS" || { echo "salvage gates FAILED; not running" >&2; exit 1; }
}

verify_hook() {
  for wave in 57 58 59; do
    echo "== verifying hook prerequisites (wave$wave selftest) =="
    FW="$FW" python3 -I -B "$SCRIPTS/wave$wave.py" selftest | tail -2
    FW="$FW" python3 -I -B "$SCRIPTS/wave$wave.py" selftest \
      | grep -q "SELFTEST PASS" || { echo "wave$wave gates FAILED; not running" >&2; exit 1; }
  done
  echo "== verifying the selector, vtable target, and copy-call audit =="
  FW="$FW" python3 -I -B "$SCRIPTS/trace_rt_t14_selector.py" selftest | tail -2
  FW="$FW" python3 -I -B "$SCRIPTS/trace_rt_t14_selector.py" selftest \
    | grep -q "SELFTEST PASS" || { echo "selector gates FAILED; not running" >&2; exit 1; }
  echo "== verifying stock and hooked control flow in Unicorn =="
  "$A7_PYTHON" -I -B "$SCRIPTS/hook_harness.py" selftest | tail -2
  "$A7_PYTHON" -I -B "$SCRIPTS/hook_harness.py" selftest \
    | grep -q "SELFTEST PASS" || { echo "hook harness FAILED; not running" >&2; exit 1; }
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
  --table)
    # The mode table of one session, decoded; with two sessions, only the cells that changed.
    python3 -I -B "$HERE/rt_table.py" --selftest | tail -2
    if [ $# -ge 3 ]; then
      exec python3 -I -B "$HERE/rt_table.py" "$(resolve "$2")" "$(resolve "$3")"
    elif [ $# -ge 2 ]; then
      exec python3 -I -B "$HERE/rt_table.py" "$(resolve "$2")" "${3:-rt_t18}"
    fi
    SESS=$(ls -dt "$PRIVATE"/M3K2_*_dump 2>/dev/null | while read -r d; do
             [ -n "$(echo "$d"/mem_rt_t18_0x*.bin 2>/dev/null | grep -v '\*')" ] \
               && { printf '%s\n' "$d"; break; }; done)
    [ -n "$SESS" ] || { echo "no dump session under $PRIVATE holds rt_t18" >&2; exit 1; }
    exec python3 -I -B "$HERE/rt_table.py" "$SESS" rt_t18 ;;
  --diff)
    # Every range of the newest dump against a stock baseline; the default baseline is the one
    # whose noise floor is measured in diff_dump.py's own selftest.
    BASE=${2:-"$PRIVATE/M3K2_20261207T043521Z_dump"}
    [ $# -ge 2 ] && BASE="$(resolve "$2")"
    NEW=${3:-}
    if [ -n "$NEW" ]; then NEW="$(resolve "$3")"; else
      # Auto-select the newest session that has extracted ranges -- and SAY SO if a newer one
      # exists that does not. 2026-12-07: session 153655Z stalled, so it had no mem_*.bin, and
      # --diff silently fell back to the previous session and printed a result that read as
      # fresh. A salvaged partial_answer.txt is usually extractable; offer that instead.
      for d in $(ls -dt "$PRIVATE"/M3K2_*_dump 2>/dev/null); do
        [ "$(cd "$d" && pwd)" = "$(cd "$BASE" && pwd)" ] && continue
        if [ -f "$d/mem_vt_bias_obj_0x643450f8.bin" ]; then NEW="$d"; break; fi
        if [ -f "$d/partial_answer.txt" ] || [ -f "$d/m3og_result.txt" ]; then
          echo "NOTE: $(basename "$d") is newer and holds a result text but no extracted ranges." >&2
          echo "      Extract it first, then this will compare against it:" >&2
          echo "        ./linux/extract_result.py $d" >&2
          echo >&2
        fi
      done
    fi
    [ -n "$NEW" ] || { echo "no dump session other than the baseline holds the bias object." >&2
                       echo "Take a dump after the write and the recording, then run --diff." >&2
                       exit 1; }
    echo "comparing $(basename "$BASE")  ->  $(basename "$NEW")"
    echo
    python3 -I -B "$HERE/diff_dump.py" --selftest | tail -3
    exec python3 -I -B "$HERE/diff_dump.py" "$BASE" "$NEW" ;;
  --build)
    cd "$HERE/../windows/tools/camera_tests/K2_open_gate/helper" || exit 1
    PATH="$REAL_HOME/.venv-a7iii/bin:$PATH" bash build_m3og.sh | grep -E "vtbias|vrow|ve19|ve22|hook"
    exit $? ;;
  --dry-run)  verify; STEP=vtbias;     MODE=--dry-run ;;
  --write)    verify; STEP=vtbias;     MODE=--go ;;
  --check)    verify; STEP=vtbias;     MODE=--go ;;   # same step; it refuses if the bias is set
  --baseline) verify; STEP=dump;       MODE=--go ;;
  --after)    verify; STEP=dump;       MODE=--go ;;
  --off)              STEP=vtbias_off; MODE=--go ;;
  # Wave 48/49: the lever that writes the cell the hardware actually follows.
  --vrow-dry) verify; STEP=vrow;       MODE=--dry-run ;;
  --vrow)     verify; STEP=vrow;       MODE=--go ;;
  --vrow-off)         STEP=vrow_off;   MODE=--go ;;
  # Wave 50: rt_t14, the table that carries both of the drive's numbers.
  --vrow14-dry) verify; STEP=vrow14;     MODE=--dry-run ;;
  --vrow14)     verify; STEP=vrow14;     MODE=--go ;;
  --vrow14-off)         STEP=vrow14_off; MODE=--go ;;
  # Wave 54: the HEIGHT word of the 4K entry -- is it live, as V turned out to be?
  --vheight-dry) verify; STEP=vheight;     MODE=--dry-run ;;
  --vheight)     verify; STEP=vheight;     MODE=--go ;;
  --vheight-off)         STEP=vheight_off; MODE=--go ;;
  # Wave 56: isolate the timing V word in e19 or e22 of rt_t14.
  --ve19-dry) verify; STEP=ve19;     MODE=--dry-run ;;
  --ve19)     verify; STEP=ve19;     MODE=--go ;;
  --ve19-off)         STEP=ve19_off; MODE=--go ;;
  --ve22-dry) verify; STEP=ve22;     MODE=--dry-run ;;
  --ve22)     verify; STEP=ve22;     MODE=--go ;;
  --ve22-off)         STEP=ve22_off; MODE=--go ;;
  # Wave 57: e19 H and height probes (the combined 72/73 levels are superseded by 75/77).
  --ve19h-dry) verify; STEP=ve19h;     MODE=--dry-run ;;
  --ve19h)     verify; STEP=ve19h;     MODE=--go ;;
  --ve19h-off)         STEP=ve19h_off; MODE=--go ;;
  --ve19ht-dry) verify; STEP=ve19ht;     MODE=--dry-run ;;
  --ve19ht)     verify; STEP=ve19ht;     MODE=--go ;;
  --ve19ht-off)         STEP=ve19ht_off; MODE=--go ;;
  # Wave 58: single-variable w27 probe before the all-three-fields tall window attempt.
  --ve19w27-dry) verify; STEP=ve19w27; MODE=--dry-run ;;
  --ve19w27)     verify; STEP=ve19w27; MODE=--go ;;
  --ve19w27-off)         STEP=ve19w27_off; MODE=--go ;;
  --ve19tall-dry) verify; STEP=ve19tall; MODE=--dry-run ;;
  --ve19tall)     verify; STEP=ve19tall; MODE=--go ;;
  --ve19tall-off)         STEP=ve19tall_off; MODE=--go ;;
  # Stage C: log rt_t14 row selections through vtable A slot 6, then restore the stock pointer.
  --hook-dry)     verify; verify_hook; STEP=hook;     MODE=--dry-run ;;
  --hook)         verify; verify_hook; STEP=hook;     MODE=--go ;;
  --hook-off-dry) verify; verify_hook; STEP=hook_off; MODE=--dry-run ;;
  --hook-off)     verify; verify_hook; STEP=hook_off; MODE=--go ;;
  # Step 0: read-only memory coverage; all calls stay behind the wrapper's design/salvage checks.
  --tail-pre-dry)       verify; STEP=tail_pre;     MODE=--dry-run ;;
  --tail-pre)           verify; STEP=tail_pre;     MODE=--go ;;
  --tail-pre-2-dry)     verify; STEP=tail_pre_2;   MODE=--dry-run ;;
  --tail-pre-2)         verify; STEP=tail_pre_2;   MODE=--go ;;
  --liro-shm-dry)       verify; STEP=liro_shm;     MODE=--dry-run ;;
  --liro-shm)           verify; STEP=liro_shm;     MODE=--go ;;
  --liro-code-dry)      verify; STEP=liro_code;    MODE=--dry-run ;;
  --liro-code)          verify; STEP=liro_code;    MODE=--go ;;
  --tail-post-dry)      verify; STEP=tail_post;    MODE=--dry-run ;;
  --tail-post)          verify; STEP=tail_post;    MODE=--go ;;
  --tail-post-2-dry)    verify; STEP=tail_post_2;  MODE=--dry-run ;;
  --tail-post-2)        verify; STEP=tail_post_2;  MODE=--go ;;
  --context-dry)        verify; STEP=context;      MODE=--dry-run ;;
  --context)            verify; STEP=context;      MODE=--go ;;
  --sweep-dry)          verify; STEP=sweep;        MODE=--dry-run ;;
  --sweep)              verify; STEP=sweep;        MODE=--go ;;
  *) echo "unknown option: $1" >&2; echo >&2; usage >&2; exit 2 ;;
esac
shift

echo "== kit step: $STEP $MODE =="
M3_SCRIPT=K2_open_gate/m3og.py exec "$HERE/run.sh" "$STEP" "$MODE" "$@"
