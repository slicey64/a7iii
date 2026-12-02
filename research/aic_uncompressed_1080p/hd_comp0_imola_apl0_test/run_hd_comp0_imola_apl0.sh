#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
home="${HOME:-}"; [[ -n "${SUDO_USER:-}" ]] && home="$(eval echo "~$SUDO_USER")"
python=""
for c in "${M3OG_PY:-}" "$home/a7iii testing/macos/.venv/bin/python" "$(command -v python3 || true)"; do
  [[ -n "$c" && -x "$c" ]] || continue
  if "$c" -c 'import usb, Cryptodome' >/dev/null 2>&1; then python="$c"; break; fi
  [[ -z "$python" ]] && python="$c"
done
[[ -n "$python" ]] || { echo "No python found. Run the kit's macos/setup.command, or set M3OG_PY." >&2; exit 1; }
if [[ -z "${M3OG_K2:-}" && -f "$home/a7iii testing/windows/tools/camera_tests/K2_open_gate/m3og.py" ]]; then
  M3OG_K2="$home/a7iii testing/windows/tools/camera_tests/K2_open_gate"
fi
export M3OG_K2
[[ "${1:-}" == "" ]] && { echo "Usage: $0 {apply|putback} [--dry-run]" >&2; exit 1; }
for arg in "$@"; do case "$arg" in
  --dry-run|--selftest|--list) exec "$python" "$here/run_hd_comp0_imola_apl0.py" "$@";;
esac; done
exec sudo env M3OG_K2="${M3OG_K2:-}" "$python" "$here/run_hd_comp0_imola_apl0.py" --go "$@"
