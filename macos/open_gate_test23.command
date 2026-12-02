#!/bin/bash
# A7 III (firmware 4.04) kit 2, step test23: TEST 23 (10-bit control): the author's avc10 encoder bytes for 4K 24p 100M (seven bytes). It also sets no-restart and the front-end log itself.
# Changes the camera's RAM until a restart, a battery pull or open_gate_putback.command. Record XAVC S 4K 24p 100M, then pull the battery.
# Camera: USB Connection = Mass Storage, dial on a stills mode (P/A/S/M), connected. See K2_TEST.md.
cd "$(dirname "$0")" || exit 1
read -r -p "Firmware version shown in the camera's menu (Setup, Version), e.g. 4.04: " FWV
echo "The results go to windows/camera_private (newest M3K2 folder ending in _test23). Zip that folder and send it back."
M3_SCRIPT=K2_open_gate/m3og.py exec /bin/bash "$PWD/run.sh" test23 --go --firmware-shown "$FWV" "$@"
