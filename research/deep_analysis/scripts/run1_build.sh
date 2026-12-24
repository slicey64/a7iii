#!/usr/bin/env bash
# run1_build.sh -- build the two Run-1 mods via codex, wait for both, then print
# the exact camera commands for the operator.
#
#   stage K4  docs/history/briefs/k4_step3a_dump_targets.md   -> mods/archive/step3a_dump_mod/   (3 RAWBLK ranges)
#   stage K5  docs/history/briefs/k5_libmpr_trace_run1.md     -> mods/archive/libmpr_trace_mod/  (2 entry hooks)
#
# The stages are independent (different mod trees), so order does not matter and
# a K4 failure does not invalidate K5. Unlike codex_chain.sh there is no hard
# stop between them: each is reported on its own and the operator section is
# printed only for the stages that actually succeeded.
#
# Completion detection is the .done sentinel codex_task.sh writes, and ONLY that.
# Do NOT add process polling. `codex exec` runs inside the long-lived
# `codex app-server` daemon, so no per-run process exists: `pgrep -x codex`
# matches that permanent daemon and `pgrep -f "codex exec"` matches the very
# shell doing the grep. Both have already reported a finished run as running.
#
# Usage:
#   ./research/deep_analysis/scripts/run1_build.sh              # both stages
#   ./research/deep_analysis/scripts/run1_build.sh --only K5    # one stage
#   ./research/deep_analysis/scripts/run1_build.sh --dry-run    # print the plan
#   ./research/deep_analysis/scripts/run1_build.sh --timeout 7200 --poll 60
#   ./research/deep_analysis/scripts/run1_build.sh --commands   # skip building,
#                                                               # just reprint §OPERATOR
#
# Takes a while. Run it detached and come back:
#   setsid nohup ./research/deep_analysis/scripts/run1_build.sh \
#     > research/deep_analysis/runs/codex/run1-build.out 2>&1 &
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEFS="$DOCS/docs/history/briefs"
LOGDIR="$DOCS/runs/codex"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"

# stage | brief | the source file the stage must have modified
STAGES=(
    "K4|$BRIEFS/k4_step3a_dump_targets.md|$DOCS/mods/archive/step3a_dump_mod/step3a_dump.c"
    "K5|$BRIEFS/k5_libmpr_trace_run1.md|$DOCS/mods/archive/libmpr_trace_mod/libmpr_trace.c"
)

DRY=0 ONLY="" TIMEOUT=10800 POLL=30 ONLY_COMMANDS=0
while (( $# )); do
    case "$1" in
        --dry-run)  DRY=1; shift ;;
        --only)     ONLY="${2:-}"; shift 2 ;;
        --timeout)  TIMEOUT="${2:-}"; shift 2 ;;
        --poll)     POLL="${2:-}"; shift 2 ;;
        --commands) ONLY_COMMANDS=1; shift ;;
        -h|--help)  sed -n '2,30p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *)          echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

mkdir -p "$LOGDIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-run1-build.log"
say() { printf '%s  %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$RUNLOG"; }

# ---------------------------------------------------------------- operator text
# Printed after a successful build, or on its own with --commands. Kept in one
# function so the two paths cannot drift.
print_operator() {
    local built_k4="$1" built_k5="$2"
    cat <<'OPS'

================================================================================
 OPERATOR -- run these yourself. Nothing above touched the camera.
================================================================================

Full procedure and the read-out guide: research/deep_analysis/docs/RUN1_OPERATOR_RUNBOOK.md
Read §6 of it BEFORE judging the logs. Two readings are counter-intuitive:
  * s3a_stagea patched=12/18 stock=6   is SUCCESS, not a partial write.
  * the 0x35ea08/0x35e5ec entry hooks log r2=00000005 r3=00000000 even when the
    patches worked -- they sit before the patch sites. FileFormat=6 is confirmed
    by  s3a_timing ... ff=00000006 f1f8=50 f200=50  in step3a_dump.log.

--- 1. pre-flight, no camera needed -------------------------------------------
cd "$(git rev-parse --show-toplevel)/pack"
python3 run_a7m3_ram_test.py --check

--- 2. arm Run 1 (camera connected, service mode) -----------------------------
sudo python3 run_a7m3_ram_test.py --run

--- 3. record -----------------------------------------------------------------
ONE 3-second Full-Frame 4K24p XAVC-S clip.
No zoom, no mode changes, no S&Q/HFR (those run Sequence_ShsMovie, a different
path). Nothing else.

--- 4. DISARM IN THIS ORDER (do not skip 4a) ----------------------------------
4a. Toggle LibmprTrace.mod OFF.
    Expect  lt_unarmed restored=4  and  lt_done  in the log. The log is written
    and the prologues restored by the OFF lifecycle entry, NOT by the clip
    ending. Fetching without this gives an empty or truncated trace log.

4b. Disarm the FileFormat=6 builder patches BEFORE changing shooting mode.
    They force ff=6 -> st=5 unconditionally, and st=5 rows 43..65 are HD/FHD
    entries carrying 10-bit 4:2:2 Profile 122.

4c. Enable the updated Step3ADump, then fetch:
    cd /home/brennan/a7iii-deep-analysis/research/deep_analysis
    sudo python3 scripts/fetch_mod_log.py

--- 5. hand back -------------------------------------------------------------
  runs/camera_logs/<stamp>/step3a_dump.log
  runs/camera_logs/<stamp>/libmpr_trace.log
  ffprobe -hide_banner -show_streams <the clip>
OPS
    printf '\n'
    if [[ "$built_k4" == "yes" ]]; then
        echo " Step3ADump   : rebuilt this run -- expect 35 rawblk lines (16 desc + 1 latch + 18 pintab)"
    else
        echo " Step3ADump   : NOT rebuilt this run. The three RAWBLK ranges may be absent;"
        echo "                without them the descriptor and clamp questions go unanswered."
    fi
    if [[ "$built_k5" == "yes" ]]; then
        echo " LibmprTrace  : rebuilt this run -- hooks 0x85d574, 0x35a48c, 0x35ea08, 0x35e5ec"
    else
        echo " LibmprTrace  : NOT rebuilt this run. The existing build hooks 0x3567bc/0x5373d8,"
        echo "                not the two builder entries, so it will NOT capture the caller lr."
    fi
    printf '\n'
}

if (( ONLY_COMMANDS )); then print_operator yes yes; exit 0; fi

# ---------------------------------------------------------------- preflight
fail=0
[[ -x "$TASK" ]] || { echo "missing or not executable: $TASK" >&2; fail=1; }
command -v codex >/dev/null || { echo "codex not on PATH" >&2; fail=1; }
for e in "${STAGES[@]}"; do
    IFS='|' read -r n b _ <<< "$e"
    [[ -f "$b" ]] || { echo "stage $n: brief not found: $b" >&2; fail=1; }
done
if [[ -n "$ONLY" ]]; then
    case "$ONLY" in K4|K5) ;; *) echo "not a stage: $ONLY (use K4 or K5)" >&2; fail=1 ;; esac
fi
(( fail )) && exit 2

say "repo  : $REPO at HEAD $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)"
say "log   : $RUNLOG"
say "limit : ${TIMEOUT}s per stage, polling every ${POLL}s"
if command -v lsusb >/dev/null && lsusb 2>/dev/null | grep -qi sony; then
    say "note  : a Sony USB device is present. Neither stage touches the camera; the briefs forbid it."
fi

PLAN=()
for e in "${STAGES[@]}"; do
    IFS='|' read -r n _ _ <<< "$e"
    [[ -z "$ONLY" || "$n" == "$ONLY" ]] && PLAN+=("$e")
done
if (( DRY )); then
    for e in "${PLAN[@]}"; do IFS='|' read -r n b d <<< "$e"
        say "would run $n: $(basename "$b") -> $(basename "$d")"; done
    exit 0
fi

# ---------------------------------------------------------------- one stage
run_stage() {
    local name="$1" brief="$2" deliv="$3"
    local before="absent"
    [[ -f "$deliv" ]] && before="$(stat -c %Y "$deliv")"

    say "$name: launching $(basename "$brief")"
    local launch log
    launch="$("$TASK" "$brief" 2>&1)" || {
        say "$name: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; return 1; }
    printf '%s\n' "$launch" >> "$RUNLOG"
    log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
    [[ -n "$log" ]] || { say "$name: could not parse the log path from codex_task.sh"; return 1; }
    say "$name: log $(basename "$log")"

    local waited=0
    while [[ ! -f "$log.done" ]]; do
        if (( waited >= TIMEOUT )); then
            say "$name: TIMEOUT after ${waited}s with no .done sentinel"
            say "$name: $(wc -l < "$log" 2>/dev/null || echo 0) log lines, last write $(( $(date +%s) - $(stat -c %Y "$log" 2>/dev/null || date +%s) ))s ago"
            say "$name: check scripts/codex_status.sh '$log' before assuming it died"
            return 1
        fi
        sleep "$POLL"; waited=$(( waited + POLL ))
        (( waited % 900 == 0 )) && say "$name: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) log lines"
    done

    local sentinel rc
    sentinel="$(cat "$log.done")"; say "$name: sentinel says $sentinel"
    rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
    [[ "$rc" == "0" ]] || { say "$name: codex exited $rc -- FAILED"; return 1; }

    [[ -f "$deliv" ]] || { say "$name: FAILED -- $(basename "$deliv") missing"; return 1; }
    if [[ "$before" != "absent" && "$(stat -c %Y "$deliv")" == "$before" ]]; then
        say "$name: FAILED -- $(basename "$deliv") was not modified"; return 1; fi
    say "$name: modified $(basename "$deliv")"

    local mod
    mod="$(ls -t "$(dirname "$deliv")"/build/*.mod 2>/dev/null | head -1)"
    if [[ -n "$mod" ]]; then
        say "$name: built $(basename "$mod")  $(stat -c %s "$mod") B  sha256 $(sha256sum "$mod" | cut -c1-16)…"
    else
        say "$name: WARNING -- no .mod in $(dirname "$deliv")/build/; the source changed but nothing was built"
    fi
    grep -qi 'PASS' "$log" || say "$name: WARNING -- no PASS lines; check the selftest ran"
    if grep -qi 'FAIL' "$log"; then
        say "$name: WARNING -- log contains FAIL. Read it before trusting the build:"
        grep -in 'FAIL' "$log" | head -5 | tee -a "$RUNLOG"
    fi
    return 0
}

K4_OK=no K5_OK=no
for e in "${PLAN[@]}"; do
    IFS='|' read -r n b d <<< "$e"
    if run_stage "$n" "$b" "$d"; then
        [[ "$n" == "K4" ]] && K4_OK=yes
        [[ "$n" == "K5" ]] && K5_OK=yes
        say "$n: OK"
    else
        say "$n: FAILED -- see the log above"
    fi
done

say "done  : K4=$K4_OK K5=$K5_OK"
if [[ -n "$(git -C "$REPO" status --porcelain)" ]]; then
    say "working tree touched (expected; Claude reviews and commits):"
    git -C "$REPO" status --porcelain | sed 's/^/          /' | tee -a "$RUNLOG"
fi
print_operator "$K4_OK" "$K5_OK" | tee -a "$RUNLOG"
[[ "$K4_OK" == "yes" && "$K5_OK" == "yes" ]] && exit 0
exit 1
