#!/bin/bash
# Run Codex on Wave 32 (bound the 53 register-indexed DEV accesses, finish the MMIO
# base-plus-offset search, and rebuild litmap over CFG spans)
# Usage:
#   bash research/deep_analysis/handoffs/run_codex_wave32_mmio_base_and_index_bounds.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
HANDOFF="$REPO/research/deep_analysis/handoffs/codex-kickoff-wave32-mmio-base-and-index-bounds.txt"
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
"$PY" -I "$SCRIPTS/picxref.py" selftest
"$PY" -I "$SCRIPTS/litmap.py" selftest
"$PY" -I "$SCRIPTS/gotxref.py" selftest

echo "=== Launching codex exec for Wave 32 (index bounds + MMIO base + CFG litmap) ==="
codex exec -C "$REPO" --approve-for-me --add-dir /tmp -o /tmp/wave32_mmio_base_and_index_bounds_last.md - < "$HANDOFF"
echo "=== Finished Wave 32; summary saved to /tmp/wave32_mmio_base_and_index_bounds_last.md ==="
