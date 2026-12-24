#!/usr/bin/env bash
# run_codex_k12.sh -- launch K12 (RouteFStage3B0.mod, read-only observation) via codex_task.sh.
#
# Build brief: deliverables are mods/archive/route_f_stage3b0_mod/ plus the built .mod; the tail checks
# that the source contains no geometry-write constant and that the Unicorn selftest passes.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k12_route_f_stage3b0.md"
MOD="$DOCS/mods/archive/route_f_stage3b0_mod/build/RouteFStage3B0.mod"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k12-route-f-stage3b0.log"

ASYNC=0 TIMEOUT=14400 POLL=30
while (( $# )); do
    case "$1" in
        --async)   ASYNC=1; shift ;;
        --timeout) TIMEOUT="${2:-}"; shift 2 ;;
        --poll)    POLL="${2:-}"; shift 2 ;;
        *)         echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

mkdir -p "$LOGDIR"
say() { printf '%s  %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$RUNLOG"; }

[[ -x "$TASK" ]] || { echo "missing or not executable: $TASK" >&2; exit 2; }
[[ -f "$BRIEF" ]] || { echo "missing brief: $BRIEF" >&2; exit 2; }
command -v codex >/dev/null || { echo "codex not on PATH" >&2; exit 2; }

# Pin the binaries the brief depends on before spending a run on them.
check() {
    local path="$1" want="$2" got
    [[ -f "$path" ]] || { say "K12: missing $path"; return 1; }
    got="$(sha256sum "$path" | awk '{print $1}')"
    [[ "$got" == "$want" ]] || { say "K12: digest mismatch for $path"; say "  want $want"; say "  got  $got"; return 1; }
    say "K12: pinned $(basename "$path") ok"
}
check /home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin \
      e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7 || exit 1
check /home/brennan/a7iii/nflasha15_ext/lib/libmpr.so \
      16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d || exit 1

say "K12: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K12: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K12: could not parse log path from codex_task.sh"; exit 1; }
say "K12: log $log"

if (( ASYNC )); then
    say "K12: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K12: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K12: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K12: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K12: FAILED (rc=$rc)"; exit 1; }

[[ -f "$MOD" ]] || { say "K12: missing built $MOD"; exit 1; }
say "K12: built $(basename "$MOD") ($(stat -c %s "$MOD") B, sha256 $(sha256sum "$MOD" | awk '{print $1}'))"

# The whole point of 3B-0 is that it writes no geometry. Fail loudly if the source says otherwise.
SRC="$DOCS/mods/archive/route_f_stage3b0_mod/route_f_stage3b0.c"
if [[ -f "$SRC" ]]; then
    bad=0
    for pat in 0x09000d80 0x08700cc0 0x08700d80 0x85d7d4 libmpr; do
        if grep -qi -- "$pat" "$SRC"; then say "K12: WARNING source mentions '$pat' - review for a geometry write"; bad=1; fi
    done
    (( bad )) || say "K12: source mentions no geometry-write constant or libmpr - good"
else
    say "K12: WARNING missing $SRC"
fi
TEST="$DOCS/mods/archive/route_f_stage3b0_mod/test_route_f_stage3b0_unicorn.py"
if [[ -f "$TEST" ]]; then
    say "K12: running Unicorn selftest"
    if "/home/brennan/.venv-a7iii/bin/python" -I "$TEST" 2>&1 | tee -a "$RUNLOG" | tail -12; then
        say "K12: selftest PASSED"
    else
        say "K12: selftest FAILED"; exit 1
    fi
else
    say "K12: WARNING missing $TEST"; exit 1
fi
