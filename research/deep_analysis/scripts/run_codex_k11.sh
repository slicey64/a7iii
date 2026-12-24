#!/usr/bin/env bash
# run_codex_k11.sh -- launch K11 (pre-3B-0 offline disassembly batch) via codex_task.sh.
#
# Analysis-only brief: the deliverable is docs/history/briefs/k11_offline_batch_report.md, not a .mod.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k11_offline_batch.md"
REPORT="$DOCS/docs/history/briefs/k11_offline_batch_report.md"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k11-offline-batch.log"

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
    [[ -f "$path" ]] || { say "K11: missing $path"; return 1; }
    got="$(sha256sum "$path" | awk '{print $1}')"
    [[ "$got" == "$want" ]] || { say "K11: digest mismatch for $path"; say "  want $want"; say "  got  $got"; return 1; }
    say "K11: pinned $(basename "$path") ok"
}
check /home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin \
      e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7 || exit 1
check /home/brennan/a7iii/nflasha15_ext/lib/libmpr.so \
      16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d || exit 1

say "K11: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K11: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K11: could not parse log path from codex_task.sh"; exit 1; }
say "K11: log $log"

if (( ASYNC )); then
    say "K11: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K11: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K11: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K11: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K11: FAILED (rc=$rc)"; exit 1; }

[[ -f "$REPORT" ]] || { say "K11: missing report $REPORT"; exit 1; }
say "K11: report $(basename "$REPORT") ($(stat -c %s "$REPORT") B, $(wc -l < "$REPORT") lines)"
for item in "Item 1" "Item 2" "Item 3" "Item 4" "Item 5"; do
    if grep -q "$item" "$REPORT"; then say "K11:   $item present"; else say "K11:   $item MISSING"; fi
done
