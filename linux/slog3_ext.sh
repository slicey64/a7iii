#!/bin/bash
# A7 III (firmware 4.04) K3 slog3_ext RAM-only patcher & checker (Linux).
# Usage:
#   ./linux/slog3_ext.sh check --firmware-shown 4.04
#   ./linux/slog3_ext.sh apply --firmware-shown 4.04
#   ./linux/slog3_ext.sh putback --firmware-shown 4.04
cd "$(dirname "$0")" || exit 1
if [ "$#" -eq 0 ]; then
  echo "Usage: $0 {check|apply|putback} [--firmware-shown 4.04] [--dry-run] [--yes]" >&2
  exit 2
fi
STEP="$1"
shift
case " $STEP $* " in
  *" --selftest "*|*" --dry-run "*|*" --list "*)
    M3_SCRIPT=K3_slog3_ext/slog3_ext.py exec /bin/bash "$PWD/run.sh" "$STEP" "$@" ;;
  *)
    M3_SCRIPT=K3_slog3_ext/slog3_ext.py exec /bin/bash "$PWD/run.sh" "$STEP" --go "$@" ;;
esac
