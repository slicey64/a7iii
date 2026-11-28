#!/bin/bash
# A7 III (firmware 4.04) kit 2, step test18: TEST 18 (VTOTAL-bias CONFIRMATION): adds +320 lines to the receiver
# V-total baseline by patching the code at 0x63b65f48/0x63b66126 (the `add #0x1000` that builds the stage V-total).
# It does NOT apply any open-gate capture patch. It DOES set the no-forced-restart switch (so the RAM patch survives the switch to movie) and the front-end log. Purpose: record a normal clip, then DUMP and
# check whether rt_t18 VTOTAL moved from its stock value by 320 (3734 -> 4054 in full-height modes). Reverts on battery pull.
# Camera: USB Connection = Mass Storage, dial on a stills mode (P/A/S/M), connected. See K2_TEST.md.
cd "$(dirname "$0")" || exit 1
read -r -p "Firmware version shown in the camera's menu (Setup, Version), e.g. 4.04: " FWV
echo "The results go to windows/camera_private (newest M3K2 folder ending in _test18). Zip that folder and send it back."
M3_SCRIPT=K2_open_gate/m3og.py exec /bin/bash "$PWD/run.sh" test18 --go --firmware-shown "$FWV" "$@"
