# A7 III MODS pack (private)

RAM-only Mod Loader v2 (`MLV2`) pack for the **Sony A7 III (ILCE-7M3), firmware 4.04 only**. It adds a **MODS** tab (MENU → tab 7). Nothing is flashed: pull the battery for ~10–15 s and the camera is stock again.

Current pack: `MLV2.TAR` `ba116dfa…` + `libJit.so` `898ea523…` (the launcher checks both hashes against `manifest.json`).

## Mods in the pack

| Mod | What it does | Status |
|---|---|---|
| **Recipe Lab** | 77 colour recipes via Creative Style / WB / DRO. ON → left/right = recipe, up/down = brand group, ENTER locks | Camera-verified |
| **Film Sims 3D** | 56 hardware 3D-LUT looks, baked into video and JPEG | Camera-verified |
| **Pro 422 Bitrate** | All 6 NTSC modes → H.264 High 4:2:2 10-bit (4K 24/30p 150M, HD 24/30/60p 194M, HD 120p 200M). Full spec: [`docs/PRO_422_BITRATE.md`](docs/PRO_422_BITRATE.md) | Camera-verified |
| **Arri Curves** | S-Log3 ARRI-style curve (bionz-x-research) | Included as-is |
| **Menu Touch Full** | Touch in MENU | Works in Sony tabs, not inside MODS |
| **Mods Tab Look** | Draws the MODS tab icon (always on) | Works |

Turn Recipe Lab OFF before turning Film Sims 3D ON, and the other way round (same camera hook). Pro 422 clips need a 4:2:2 10-bit player (VLC, Resolve); the camera's own playback can't show them.

## Install on a new computer (macOS)

```bash
git clone git@github.com:abetllacer/a7iii-mods-private.git
cd a7iii-mods-private
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run_a7m3_ram_test.py --check
```

`--check` is read-only: it verifies the pack hashes and that the camera is visible on USB.

## Run on the camera

1. Camera: **Bluetooth Function = Off** (power-cycle once if it was on). **USB Connection = Mass Storage** (MTP is refused). Connect USB.
2. Unmount the camera's disks (only volumes named *Sony DSC Media*): `diskutil list`, then `diskutil unmountDisk /dev/diskN`.
3. `sudo .venv/bin/python run_a7m3_ram_test.py --run`
4. Unplug USB, MENU → tab 7 **MODS**.
5. Optional, before power-off: plug back in (Mass Storage), unmount, `sudo .venv/bin/python run_a7m3_ram_test.py --fetch-logs` (read-only; copies the mod logs to `camera_logs/`).
6. Back to stock: pull the battery ~10–15 s.

Windows: the same launcher works with Python + a libusb (WinUSB) driver for the camera's Mass Storage device, run as Administrator.

## Adding or changing a mod

- Mod sources: `src/<mod>/` (`build_<mod>.py`, Unicorn tests `test_*_unicorn.py`). The built `.mod` goes into `components/`.
- `python3 build_custom_pack.py` rebuilds `MLV2.TAR`, `libJit.so`, `manifest.json` and the launcher pins.
- Some build scripts still point at reference repos on the original Mac (ZVE10-Plugin, bionz-x-research, firmware). Installing and running needs none of them; only rebuilding those mods does.
- Record each change: what changed, the new pack hashes and the camera result in `HANDOFF.md`, then commit.

## Layout

| Path | What |
|---|---|
| `MLV2.TAR`, `libJit.so`, `manifest.json` | The built pack the launcher sends |
| `run_a7m3_ram_test.py` | Launcher (`--check` / `--run` / `--fetch-logs`) |
| `components/` | Built `.mod` files + loader core (`core.bin`, `guard`, templates) |
| `src/` | Sources for Recipe Lab, Film Sims 3D, Pro 422 Bitrate, Menu Touch Full, guard |
| `pmca/` | sony-pmca-re USB transport (MIT) |
| `share/` | The shareable community pack (README + licences) |
| `HANDOFFS.md` | **Start here:** current state, open issues, roadmap, rules |
| `HANDOFF.md`, `HANDOFF_MENU_TOUCH.md` | Full build/test history of every mod |

Credits: Mod Loader v2 and Arri Curves / Menu Touch by ivica00 (bionz-x-research, MIT); sony-pmca-re by ma1co (MIT); Recipe Lab port of voxivoid/recipe-lab-sony-pmca; Film Sims 3D looks from the ZVE10 plugin. Licences in `share/…/LICENSES/`.
