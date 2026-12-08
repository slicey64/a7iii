#!/usr/bin/env bash
# Report whether the latest (or a named) codex run has finished.
#
# Process polling CANNOT work here, and two different attempts at it both
# reported a finished run as still going:
#   pgrep -x codex          matches `codex app-server`, a permanent daemon
#   pgrep -f "codex exec"   matches the shell running the grep itself
# `codex exec` executes inside the daemon, so no per-run process exists.
#
# Reliable signals, in order:
#   1. the .done sentinel codex_task.sh writes when the run returns
#   2. the "tokens used" line codex prints as its last output
#   3. the log's mtime going quiet
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LOG="${1:-$(ls -t "$REPO"/research/deep_analysis/codex-runs/*.log 2>/dev/null | head -1)}"
[[ -n "${LOG:-}" && -f "$LOG" ]] || { echo "no codex log found"; exit 1; }

AGE=$(( $(date +%s) - $(stat -c %Y "$LOG") ))
printf 'log   : %s\n' "$(basename "$LOG")"
printf 'lines : %s, last write %ss ago\n' "$(wc -l < "$LOG")" "$AGE"

if [[ -f "$LOG.done" ]]; then
    printf 'state : FINISHED (%s)\n' "$(cat "$LOG.done")"
elif grep -q "tokens used" "$LOG" 2>/dev/null; then
    printf 'state : FINISHED (no sentinel; "tokens used" present)\n'
elif (( AGE > 600 )); then
    printf 'state : PROBABLY DEAD (quiet %ss, no completion marker)\n' "$AGE"
else
    printf 'state : RUNNING (log still advancing)\n'
fi
grep -oE "session id: [0-9a-f-]+" "$LOG" | head -1 || true
