#!/bin/bash
# A7 III (firmware 4.04) kit 2, step test21: TEST 21 (10-bit, 4:2:0): test 19 plus the 4K encoder profile row set to High 10, 4:2:0, 10-bit (eight bytes). It also sets no-restart and the front-end log itself. ffprobe the clip: real 10-bit, 8-in-10, or a codec reject?
# Changes the camera's RAM until a restart, a battery pull or open_gate_putback.command. Record a few seconds of 4K 24p, then run open_gate_putback.command (or pull the battery).
# Camera: USB Connection = Mass Storage, dial on a stills mode (P/A/S/M), connected. See K2_TEST.md.
cd "$(dirname "$0")" || exit 1
read -r -p "Firmware version shown in the camera's menu (Setup, Version), e.g. 4.04: " FWV
echo "The results go to windows/camera_private (newest M3K2 folder ending in _test21). Zip that folder and send it back."
M3_SCRIPT=K2_open_gate/m3og.py exec /bin/bash "$PWD/run.sh" test21 --go --firmware-shown "$FWV" "$@"
