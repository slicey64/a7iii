#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"

# A python that has pyusb + pycryptodomex (+ libusb-package on macOS). Set M3OG_PY to override.
# The kit's own macOS venv (macos/setup.command) already has all three.
home="${HOME:-}"
[[ -n "${SUDO_USER:-}" ]] && home="$(eval echo "~$SUDO_USER")"
python=""
for cand in "${M3OG_PY:-}" \
            "$root/research/tools/.venv/bin/python" \
            "$home/a7iii testing/macos/.venv/bin/python" \
            "$(command -v python3 || true)"; do
  [[ -n "$cand" && -x "$cand" ]] || continue
  if "$cand" -c 'import usb, Cryptodome' >/dev/null 2>&1; then python="$cand"; break; fi
  [[ -z "$python" ]] && python="$cand"        # remember the first that exists, as a fallback
done
if [[ -z "$python" ]]; then
  echo "No python found. Run the kit's macos/setup.command, or set M3OG_PY." >&2
  exit 1
fi
if ! "$python" -c 'import usb, Cryptodome' >/dev/null 2>&1; then
  echo "warning: $python is missing pyusb and/or pycryptodomex - a live run will fail." >&2
  echo "         Run the kit's macos/setup.command and try again, or set M3OG_PY." >&2
fi

# Let the kit folder survive sudo's environment reset.
if [[ -z "${M3OG_K2:-}" && -f "$home/a7iii testing/windows/tools/camera_tests/K2_open_gate/m3og.py" ]]; then
  M3OG_K2="$home/a7iii testing/windows/tools/camera_tests/K2_open_gate"
fi
export M3OG_K2

if [[ "${1:-}" == "" ]]; then
  echo "Usage: $0 {apply|putback} [--dry-run]" >&2
  exit 1
fi

has_mode=0
for arg in "$@"; do
  case "$arg" in
    --dry-run|--selftest|--list)
      exec "$python" "$here/run_perframe.py" "$@"
      ;;
    --go)
      has_mode=1
      ;;
  esac
done

if [[ "$has_mode" -eq 0 ]]; then
  exec sudo env M3OG_K2="${M3OG_K2:-}" "$python" "$here/run_perframe.py" --go "$@"
fi
exec sudo env M3OG_K2="${M3OG_K2:-}" "$python" "$here/run_perframe.py" "$@"
