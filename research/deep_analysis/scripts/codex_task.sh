#!/usr/bin/env bash
# codex_task.sh -- hand a scoped task to codex, per HANDOFF.md section 7a.
#
# Claude does the thinking, codex does the doing. This script is the "doing"
# half of that pipeline: it prepends the standing constraints to a task brief,
# launches codex non-interactively, and logs the run.
#
#   ./research/deep_analysis/scripts/codex_task.sh brief.md [--fg]
#
# Default is background; --fg runs in the foreground. The log path and the codex
# session id are printed either way.
#
# Why the flags are what they are, so nobody re-derives it:
#   --approve-for-me  every `rea` tool is approval_mode="approve" in
#                     ~/.codex/config.toml, so a non-interactive run stalls on
#                     the first tool call without it. It already implies
#                     workspace-write and CANNOT be combined with -s/--sandbox.
#   stdin brief       keeps the prompt out of the process list and off argv.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
BRIEF="${1:-}"
MODE="${2:-}"

if [[ -z "$BRIEF" || ! -f "$BRIEF" ]]; then
    echo "usage: $0 <brief-file> [--fg]" >&2
    exit 2
fi

command -v codex >/dev/null || { echo "codex not on PATH" >&2; exit 2; }

LOGDIR="$REPO/research/deep_analysis/codex-runs"
mkdir -p "$LOGDIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$LOGDIR/$STAMP-$(basename "${BRIEF%.*}").log"
COMPOSED="$(mktemp -t codex-brief-XXXXXX.txt)"
trap 'rm -f "$COMPOSED"' EXIT

HEAD_SHA="$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)"

# The standing preamble. Every brief gets these, so a task file only has to say
# what is new. Keep this in step with HANDOFF.md section 7a.
cat > "$COMPOSED" <<PRE
PIPELINE (binding, HANDOFF.md section 7a)
Claude does the thinking, codex does the doing. Disassembly, decompilation,
helper C, builds and hash pinning are yours. Experiment design, evidence
judgement and verification stay with Claude. Carry this rule into anything you
write, including any handoff.

STANDING CONSTRAINTS -- these apply unless the task below overrides them
- DO NOT touch the camera, service mode, USB or sudo, and do not run any
  linux/vtotal_bias_stage2.sh --go step. A camera may be plugged in; leave it
  alone. The operator runs the camera. Your job ends at built, pinned, gated
  code and a written report.
- Do not commit. Claude reviews and commits.
- Do not create a waveNN.py and do not add a FINDINGS.md section unless the task
  says to: a wave needs a camera-confirmed result (section 7).
- Read-only on the firmware. Nothing is flashed.
- Run the FULL gate suite from HANDOFF.md section 6 before reporting, and
  include wave56.py and scripts/trace_rt_t14_selector.py -- earlier runs omitted
  the newest gates. Report each result. If you turn anything red, say which and
  why; never adjust a gate to match (section 5 gate discipline applies to you).
- Mark every claim [Proven-from-firmware] or [Inferred]. Negative results are as
  valuable as positive ones. A claim names the evidence it rests on.
- State plainly what your work cannot show, and push back before building if you
  think the experiment is misdesigned.

Repo: $REPO at HEAD $HEAD_SHA.

======================= TASK =======================
PRE
cat "$BRIEF" >> "$COMPOSED"

echo "brief : $BRIEF ($(wc -l < "$COMPOSED") lines composed)"
echo "log   : $LOG"

# The brief is copied to a stable path: the mktemp file dies with this shell,
# and a backgrounded codex would read a deleted file.
KEEP="$LOG.brief"
cp "$COMPOSED" "$KEEP"

if [[ "$MODE" == "--fg" ]]; then
    cd "$REPO"
    codex exec --approve-for-me - < "$KEEP" > "$LOG" 2>&1
    echo "exit  : $?"
else
    # setsid plus closing every inherited fd, so a caller that pipes this script
    # into another command still gets EOF and returns at once. Without the
    # </dev/null and the fd redirections the child holds the pipe open and the
    # launch appears to hang for as long as codex runs.
    # The .done sentinel is the ONLY reliable completion signal. Do not poll for
    # a process: `codex exec` runs inside the long-lived `codex app-server`
    # daemon, so there is no per-run process to find. `pgrep -x codex` matches
    # that permanent daemon and `pgrep -f "codex exec"` matches the very shell
    # doing the grepping. Both were read as "still running" against a run that
    # had already finished. Use codex_status.sh.
    ( cd "$REPO" && setsid sh -c \
        'codex exec --approve-for-me - < "$1" > "$2" 2>&1; \
         printf "exit %s at %s\n" "$?" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$2.done"' \
        _ "$KEEP" "$LOG" & ) </dev/null >/dev/null 2>&1
    sleep 2
    echo "codex : $(grep -m1 'session id' "$LOG" 2>/dev/null || echo 'starting')"
    echo "started detached; check with scripts/codex_status.sh"
fi
