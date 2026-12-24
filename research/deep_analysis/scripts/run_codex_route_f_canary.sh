#!/usr/bin/env bash
# run_codex_route_f_canary.sh -- launch K7 (RouteFCanary.mod + Step3ADump canary RAWBLK)
# via codex_task.sh.
#
# Usage:
#   ./research/deep_analysis/scripts/run_codex_route_f_canary.sh --async
#   ./research/deep_analysis/scripts/run_codex_route_f_canary.sh
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k7_route_f_canary.md"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k7-route-f-canary.log"

ASYNC=0 TIMEOUT=10800 POLL=30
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

say "K7: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K7: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K7: could not parse log path from codex_task.sh"; exit 1; }
say "K7: log $log"

if (( ASYNC )); then
    say "K7: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K7: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K7: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K7: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K7: FAILED (rc=$rc)"; exit 1; }

for mod in "$DOCS/mods/archive/route_f_canary_mod/build/RouteFCanary.mod" "$DOCS/mods/archive/step3a_dump_mod/build/Step3ADump.mod"; do
    [[ -f "$mod" ]] || { say "K7: missing built $mod"; exit 1; }
    say "K7: built $(basename "$mod") ($(stat -c %s "$mod") B, sha256 $(sha256sum "$mod" | awk '{print $1}'))"
done
