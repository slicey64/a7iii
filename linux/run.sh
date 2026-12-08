#!/bin/bash
# Linux counterpart to macos/run.sh: runs the kit scripts with the Linux venv Python.
#   run.sh <script arguments>                                   kit 1 (K1_readonly/m3_check.py)
#   M3_SCRIPT=K2_open_gate/m3og.py run.sh <script arguments>    kit 2
# Taking the camera over from usb-storage and switching to 054c:0336 runs under sudo for --go,
# and restores ownership of windows/camera_private to the invoking user afterward.
cd "$(dirname "$0")" || exit 1
# The invoking user's home, even under sudo -- sudo resets HOME to /root, which
# silently pointed the venv and firmware paths at /root/... .
REAL_HOME="$HOME"
if [ -n "${SUDO_USER:-}" ]; then
  _sudo_home="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
  [ -n "$_sudo_home" ] && REAL_HOME="$_sudo_home"
fi
if [ -x "${LINUX_PY:-}" ]; then
  PY="$LINUX_PY"
elif [ -x "$REAL_HOME/.venv-a7iii/bin/python" ]; then
  PY="$REAL_HOME/.venv-a7iii/bin/python"
elif [ -x "$PWD/.venv/bin/python" ]; then
  PY="$PWD/.venv/bin/python"
else
  echo "Linux Python environment with pyusb not found (checked $REAL_HOME/.venv-a7iii and linux/.venv)." >&2
  exit 1
fi
case "${M3_SCRIPT:-K1_readonly/m3_check.py}" in
  K1_readonly/m3_check.py|K2_open_gate/m3og.py|K3_slog3_ext/slog3_ext.py) SCRIPT="$PWD/../windows/tools/camera_tests/${M3_SCRIPT:-K1_readonly/m3_check.py}" ;;
  *) echo "Unknown kit script: $M3_SCRIPT" >&2; exit 1 ;;
esac
PRIVATE="$PWD/../windows/camera_private"
case " $* " in
  *" --go "*) ;;
  *) exec "$PY" -I -B "$SCRIPT" "$@" ;;
esac
if [ "$(id -u)" -eq 0 ]; then
  exec "$PY" -I -B "$SCRIPT" "$@"
fi
sudo /bin/bash -c 'trap : INT; private=$1; shift; "$@"; status=$?
  [ -d "$private" ] && [ -n "${SUDO_UID:-}" ] && chown -R "$SUDO_UID:$SUDO_GID" "$private"; exit $status' run "$PRIVATE" "$PY" -I -B "$SCRIPT" "$@"
