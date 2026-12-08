#!/bin/bash
# A7 III (firmware 4.04) kit 2, step dump: read-only debug dump (Linux mirror of macos/open_gate_dump.command).
cd "$(dirname "$0")" || exit 1
if [ "$#" -gt 0 ]; then
  M3_SCRIPT=K2_open_gate/m3og.py exec /bin/bash "$PWD/run.sh" dump --go "$@"
fi
read -r -p "Firmware version shown in the camera's menu (Setup, Version), e.g. 4.04: " FWV
M3_SCRIPT=K2_open_gate/m3og.py exec /bin/bash "$PWD/run.sh" dump --go --firmware-shown "$FWV"
