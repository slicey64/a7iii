#!/bin/bash
# Run Codex on Wave 29 (slog3_ext downstream Y=226 ceiling vs ivica00/bionz-x-research)
# Usage:
#   bash research/deep_analysis/handoffs/run_codex_wave29_slog3_yclip.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
HANDOFF="$REPO/research/deep_analysis/handoffs/codex-kickoff-wave29-slog3-yclip.txt"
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

UPSTREAM="/tmp/bionz-x-research"
if [ ! -d "$UPSTREAM/.git" ]; then
  echo "=== Shallow-cloning ivica00/bionz-x-research into $UPSTREAM ==="
  git clone --depth 1 https://github.com/ivica00/bionz-x-research.git "$UPSTREAM" || \
    echo "WARN: git clone failed (offline?); Codex will proceed from local files" >&2
fi

echo "=== Launching codex exec for Wave 29 (slog3_ext Y=226 ceiling) ==="
codex exec -C "$REPO" --approve-for-me --add-dir /tmp -o /tmp/wave29_slog3_yclip_last.md - < "$HANDOFF"
echo "=== Finished Wave 29; summary saved to /tmp/wave29_slog3_yclip_last.md ==="
