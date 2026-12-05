#!/bin/bash
# Run Codex on Wave 31b (fix Track A vtable/ctor misattribution and Track B CFG/CMP.W/gamma-curve scan gaps)
# Usage:
#   bash research/deep_analysis/handoffs/run_codex_wave31b_audit_fixes.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
HANDOFF="$REPO/research/deep_analysis/handoffs/codex-kickoff-wave31b-audit-fixes.txt"
SCRIPTS="$REPO/research/deep_analysis/scripts"
PY="/home/brennan/.venv-a7iii/bin/python3"

for cand in \
  "${FW:-}" \
  "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin" \
  "/home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"; do
  if [ -n "$cand" ] && [ -f "$cand" ]; then
    export FW="$cand"
    break
  fi
done

if [ -z "${FW:-}" ] || [ ! -f "$FW" ]; then
  echo "ERROR: av-cam.bin not found; set FW=/path/to/av-cam.bin" >&2
  exit 2
fi

cd "$REPO"

"$PY" -I "$SCRIPTS/bionzx_presearch.py" selftest

echo "=== Launching codex exec for Wave 31b (audit fixes) ==="
codex exec -C "$REPO" --approve-for-me --add-dir /tmp -o /tmp/wave31b_audit_fixes_last.md - < "$HANDOFF"
echo "=== Finished Wave 31b; summary saved to /tmp/wave31b_audit_fixes_last.md ==="
