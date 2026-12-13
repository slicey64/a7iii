#!/usr/bin/env bash
# run_codex_open_gate_run1.sh -- launch K6 (Run-1 OpenGateProbe 12+4 update) via codex_task.sh,
# wait on the .done sentinel, verify outputs, and print repack + Run-1 operator instructions.
#
# Usage:
#   ./research/deep_analysis/scripts/run_codex_open_gate_run1.sh            # launch & wait
#   ./research/deep_analysis/scripts/run_codex_open_gate_run1.sh --async    # launch detached & exit
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/briefs/k6_open_gate_run1.md"
DELIV="$DOCS/open_gate_mod/open_gate_probe.c"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/codex-runs"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k6-open-gate-run1.log"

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

before="absent"
[[ -f "$DELIV" ]] && before="$(stat -c %Y "$DELIV")"

say "K6: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K6: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K6: could not parse log path from codex_task.sh"; exit 1; }
say "K6: log $log"

if (( ASYNC )); then
    say "K6: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K6: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K6: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K6: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K6: FAILED (rc=$rc)"; exit 1; }
if [[ "$before" != "absent" && "$(stat -c %Y "$DELIV")" == "$before" ]]; then
    say "K6: FAILED -- $(basename "$DELIV") was not modified"
    exit 1
fi

mod="$DOCS/open_gate_mod/build/OpenGateProbe.mod"
if [[ -f "$mod" ]]; then
    say "K6: built OpenGateProbe.mod ($(stat -c %s "$mod") B, sha256 $(sha256sum "$mod" | awk '{print $1}'))"
else
    say "K6: WARNING -- OpenGateProbe.mod missing"
    exit 1
fi

cat <<'NEXT'

================================================================================
 NEXT STEPS AFTER REVIEWING K6 DIFF
================================================================================
1. Copy the updated OpenGateProbe.mod into the pack and rebuild MLV2.TAR:
   cp /home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/build/OpenGateProbe.mod \
      /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/OpenGateProbe.mod
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   python3 build_custom_pack.py
   .venv/bin/python run_a7m3_ram_test.py --check

2. Follow research/deep_analysis/RUN1_OPERATOR_RUNBOOK.md §2-5 on the camera.
NEXT
