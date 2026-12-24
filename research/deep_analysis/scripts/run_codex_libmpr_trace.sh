#!/usr/bin/env bash
# Launch Codex on docs/history/briefs/k3_libmpr_trace_mod.md (LibmprTrace.mod).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
BRIEF="$REPO/research/deep_analysis/docs/history/briefs/k3_libmpr_trace_mod.md"
LOGDIR="$REPO/research/deep_analysis/runs/codex"
mkdir -p "$LOGDIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$LOGDIR/$STAMP-k3_libmpr_trace_mod.log"
KEEP="$LOG.brief"
LAST="$LOGDIR/$STAMP-k3_libmpr_trace_mod.last.md"
HEAD_SHA="$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)"

cat > "$KEEP" <<PRE
PIPELINE (binding, HANDOFF.md section 7a)
Claude/Antigravity does the planning and verification; codex does the freestanding C,
build, and Unicorn selftest.

STANDING CONSTRAINTS:
- DO NOT touch the camera, service mode, USB, or sudo.
- Do not commit.
- Do not modify FINDINGS.md, mods/archive/open_gate_mod/, mods/archive/libmpr_enum_mod/, or mods/archive/step3a_dump_mod/.
- Read-only on firmware and ~/bionz-x-research.

Repo: $REPO at HEAD $HEAD_SHA.

======================= TASK =======================
PRE
cat "$BRIEF" >> "$KEEP"

echo "brief : $BRIEF"
echo "log   : $LOG"
echo "last  : $LAST"

cd "$REPO"
codex exec \
  -C "$REPO" \
  --approve-for-me \
  --add-dir "$HOME/bionz-x-research" \
  --add-dir "$HOME/a7iii" \
  -o "$LAST" \
  - < "$KEEP" > "$LOG" 2>&1
RC=$?
printf "exit %s at %s\n" "$RC" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$LOG.done"
echo "exit  : $RC"
exit "$RC"
