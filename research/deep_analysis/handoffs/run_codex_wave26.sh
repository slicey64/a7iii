#!/bin/bash
# Run Codex sequentially over the remaining Wave 26 targets (hd_bitrate, movie_nr, rcraw)
# with pre-computed bionzx_presearch output injected so Codex wastes zero setup/grep turns.
#
# Usage:
#   bash research/deep_analysis/handoffs/run_codex_wave26.sh           # runs 26b, 26c, 26d
#   bash research/deep_analysis/handoffs/run_codex_wave26.sh 26b       # runs only 26b (hd_bitrate)
#   bash research/deep_analysis/handoffs/run_codex_wave26.sh 26c 26d   # runs 26c and 26d
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
HANDOFFS="$REPO/research/deep_analysis/handoffs"
SCRIPTS="$REPO/research/deep_analysis/scripts"
PY="/home/brennan/.venv-a7iii/bin/python3"
export FW="${FW:-/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin}"

cd "$REPO"

"$PY" -I "$SCRIPTS/bionzx_presearch.py" selftest

TARGETS=("$@")
if [ "${#TARGETS[@]}" -eq 0 ]; then
  TARGETS=(26b 26c 26d)
fi

run_one() {
  local id="$1"
  local pre_target kickoff
  case "$id" in
    26b) pre_target="hd_bitrate"; kickoff="$HANDOFFS/codex-kickoff-wave26b-hd-bitrate.txt" ;;
    26c) pre_target="movie_nr";   kickoff="$HANDOFFS/codex-kickoff-wave26c-movie-nr.txt" ;;
    26d) pre_target="rcraw";      kickoff="$HANDOFFS/codex-kickoff-wave26d-rcraw.txt" ;;
    *) echo "Unknown target '$id' (expected 26b, 26c, or 26d)" >&2; exit 2 ;;
  esac

  echo "=== Pre-searching $pre_target ==="
  local pre_file="/tmp/wave26_${id}_presearch.txt"
  "$PY" -I "$SCRIPTS/bionzx_presearch.py" --target "$pre_target" > "$pre_file"

  echo "=== Launching codex exec for Wave $id ($pre_target) ==="
  {
    cat "$kickoff"
    echo ""
    echo "## Pre-computed bionzx_presearch.py output (already verified; skip running it manually)"
    cat "$pre_file"
  } | codex exec -C "$REPO" -s workspace-write --add-dir /tmp --approve-for-me -o "/tmp/wave26_${id}_last.md" -

  echo "=== Finished Wave $id; summary saved to /tmp/wave26_${id}_last.md ==="
}

for t in "${TARGETS[@]}"; do
  run_one "$t"
done
