#!/bin/bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

home="${HOME:-}"
[[ -n "${SUDO_USER:-}" ]] && home="$(eval echo "~$SUDO_USER")"
python=""
for cand in "${M3OG_PY:-}" \
            "$home/a7iii testing/macos/.venv/bin/python" \
            "$(command -v python3 || true)"; do
  [[ -n "$cand" && -x "$cand" ]] || continue
  if "$cand" -c 'import usb, Cryptodome' >/dev/null 2>&1; then python="$cand"; break; fi
  [[ -z "$python" ]] && python="$cand"
done
if [[ -z "$python" ]]; then
  echo "No python found. Run the kit's macos/setup.command, or set M3OG_PY." >&2; exit 1
fi
if ! "$python" -c 'import usb, Cryptodome' >/dev/null 2>&1; then
  echo "warning: $python is missing pyusb and/or pycryptodomex - a live run will fail." >&2
fi

if [[ -z "${M3OG_K2:-}" && -f "$home/a7iii testing/windows/tools/camera_tests/K2_open_gate/m3og.py" ]]; then
  M3OG_K2="$home/a7iii testing/windows/tools/camera_tests/K2_open_gate"
fi
export M3OG_K2

step="${1:-snap}"; shift || true

# dry-run / list need no root
for arg in "$@"; do
  case "$arg" in
    --dry-run|--list|--selftest)
      exec "$python" "$here/run_port_dump.py" "$step" "$@" ;;
  esac
done

# live read-only snapshot: needs /dev/mem (sudo) and --go
exec sudo env M3OG_K2="${M3OG_K2:-}" "$python" "$here/run_port_dump.py" "$step" --go "$@"
