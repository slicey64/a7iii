# Arrivederci RAM test and log collection

`arrivederci_test.py` can either run the supplied A7 III FW 4.04 RAM pack and
collect its Arrivederci log, or collect a log from a pack that is already
running. It verifies the pack's pinned files and stages them through the
repository's guarded CT1 USB transport. The Arrivederci ON/OFF menu toggles
remain manual.

## Full run

Confirm the camera menu shows firmware 4.04, then run:

```sh
python3 -I -B arrivederci_test.py --run-pack --pack /path/to/a7m3-fw404-ram-test-pack-v3.zip --firmware-shown 4.04
```

The script checks the pinned hashes and confirms the camera's known 4.04
`DeviceInfo.xml` before uploading the RAM bundle. After staging, it prompts you
to unplug USB, toggle Arrivederci ON and OFF from the camera's Mods tab,
reconnect in Mass Storage mode, and continue.
The script then waits for the camera to reappear before sending any collector
commands, reads the module log, and saves it with a session manifest under
`windows/camera_private/`. Disconnecting during the pause leaves the script
waiting. Cancelling while it is waiting sends no collector commands to the
camera.

## Collect after an earlier run

If the pack is already staged and Arrivederci has been toggled, run:

```sh
python3 -I -B arrivederci_test.py --collect --firmware-shown 4.04
```

`--collect` waits until one Sony camera is visible, confirms the known ILCE-7M3
4.04 `DeviceInfo.xml`, mounts the temporary service work area, reads exactly
`/tmp_bt/mods/arrivederci.log`, then unmounts the work area. While waiting for
USB reconnection it sends no camera commands. Its packet guard permits no file
write, delete, format, settings, or memory command. A missing log or failed
read is recorded in the session report.

`--dry-run` prints the collector's allowed request sequence without accessing
USB. `--list` discovers connected Sony USB devices without sending camera
commands. The USB/Python dependencies are the same ones needed by the supplied
RAM pack runner.

On Linux, run `--run-pack` and `--collect` with `sudo`; detaching the USB
mass-storage driver requires root in the current host setup. Keep installing
packages into the virtual environment as your regular user. For example:

```sh
sudo /home/brennan/a7iii-deep-analysis/.venv/bin/python -I -B /home/brennan/a7iii-deep-analysis/windows/tools/camera_tests/K4_arrivederci_log/arrivederci_test.py --run-pack --pack /home/brennan/Downloads/a7m3-fw404-ram-test-pack-v3.zip --firmware-shown 4.04
```
