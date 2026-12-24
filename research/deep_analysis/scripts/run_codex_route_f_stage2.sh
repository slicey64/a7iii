#!/usr/bin/env bash
# run_codex_route_f_stage2.sh -- launch K8 (RouteFStage2.mod) via codex_task.sh.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k8_route_f_stage2.md"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k8-route-f-stage2.log"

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

say "K8: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K8: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K8: could not parse log path from codex_task.sh"; exit 1; }
say "K8: log $log"

if (( ASYNC )); then
    say "K8: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K8: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K8: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K8: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K8: FAILED (rc=$rc)"; exit 1; }

mod="$DOCS/mods/archive/route_f_stage2_mod/build/RouteFStage2.mod"
[[ -f "$mod" ]] || { say "K8: missing built $mod"; exit 1; }
say "K8: built $(basename "$mod") ($(stat -c %s "$mod") B, sha256 $(sha256sum "$mod" | awk '{print $1}'))"
