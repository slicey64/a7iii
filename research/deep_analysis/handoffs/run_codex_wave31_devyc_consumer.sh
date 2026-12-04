#!/bin/bash
# Run Codex on Wave 31 (DevYcSetter table consumer + exhaustive Y=226 falsification)
# Usage:
#   bash research/deep_analysis/handoffs/run_codex_wave31_devyc_consumer.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
HANDOFF="$REPO/research/deep_analysis/handoffs/codex-kickoff-wave31-devyc-consumer-and-226-falsification.txt"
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
    echo "WARN: git clone failed (offline?); Codex will proceed without upstream clone" >&2
fi

echo "=== Launching codex exec for Wave 31 (DevYcSetter consumer + 226 falsification) ==="
codex exec -C "$REPO" --approve-for-me --add-dir /tmp -o /tmp/wave31_devyc_consumer_last.md - < "$HANDOFF"
echo "=== Finished Wave 31; summary saved to /tmp/wave31_devyc_consumer_last.md ==="
