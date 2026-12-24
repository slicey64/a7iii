### A7iii Multi connector pinout and measured voltages

These are confirmed by physical readings from my camera. The multi connector is *usually* used for stuff like shutter cables, but it houses specific pins
that allow for pre-boot reading and modification with the eMMC and BootROM. 

From David Buchanan's A7IV writeup on the BootROM exploit, he used the same connector with pin 7 as his UART_RX pin. Without blindly following his path,
I took a look around on the web to find specific pinouts from the community. From a Peter Wedege's FPV drone blogspot, I found a specific A6000 pinout (in German, but I translated it) which matched my A7iii identically. The original page is [here](https://peterwedege.blogspot.com/2016/01/analyzing-sonys-new-multiport-protocol.html)

| Pin Number | Actual Sony-given names and functions |
| :--- | :--- |
| 1 | Power on/off (XPWR_ON) |
| 2 | Ground |
| 3 | Composite video out (VIDEO) |
| 4 | Shutter switch (LINEOUT_L or XSHUT_SW) |
| 5 | Focus (LINEOUT_R or XAE_LOCK_SW) |
| 6 | Select/Device ID (AD_JACK_IN) |
| 7 | UART_RX or BOOT_IN |
| 8 | UART_TX or LANC_SIG |
| 9 | XRESET_REQ |
| 10 | D_3.1V or LANC_DC |

The other side's 5 pins all match regular micro-USB pins with a VBUS, D-/D+, GND and USB_ID.

The measured voltages from each pins (including microUSB's side):

| Pin Number | Actual measured voltage |
| :--- | :--- |
| 1 | 3.12V when on, 2.98V when off |
| 2 | Ground |
| 3 | 0V when on or off |
| 4 | 3.15V when on, 0V when off |
| 5 | 3.13V when on, 2.98V when off |
| 6 | 1.81V when on, 0V when off |
| 7 | 3.16V when on, 0V when off |
| 8 | 3.17V when on, 0V when off |
| 9 | 3.17V when on, 0V when off |
| 10 | 3.17V when on, 0V when off |
| A1 | 0.14V when on |
| A2 | 0V |
| A3 | 0V |
| A4 | 3.14V |
| A5 | 0V |

I have yet to actually test utilization of this port, but I figured I'd document everything here so anyone in the future wouldn't have to manually measure all of this. Documentation exists for A7IV+ and BIONZ-XR cams, but I couldn't find anything helpful toward this generation of cameras. Enjoy :)

### Verified hardware tests (2026-12-23)

Test rig: 44-pin dual-USB-C ESP32-S3, open-drain GPIO outputs (internal pull-up/pull-down disabled) through series **1N5819** Schottky diodes (**silver band / cathode toward ESP32-S3**), Multi **Pin 2** tied directly to ESP32-S3 `GND`. No payloads or eMMC writes were sent.

**Pull-down / pin-role checks (`INPUT_PULLDOWN` ~45 kΩ, non-bridge GPIO):**
- **Pin 7 (`UART_RX` / `BOOT_IN` candidate):** `3.16 V` (float) → **`1.77 V`** (loaded) — consistent with a ~40–47 kΩ pull-up input.
- **Pin 9 (`XRESET_REQ`):** `3.17 V` (float) → **`3.09 V`** camera side / **`2.75 V`** ESP32 side (`Vf ≈ 0.34 V`, stiff pull-up ~1.3 kΩ); confirmed to reset the camera.

*(Note: avoid ESP32-S3 `RX`/`GPIO44` when using a dual-USB-C board — the onboard USB-UART bridge TX idles at `3.3 V` and overrides `INPUT_PULLDOWN`.)*

**No-payload carrier-only controls (Multi Pin 7 + Pin 9 `XRESET_REQ`):**

| Test | Pin 7 signal | Pin 9 (`XRESET_REQ`) | Observed A7 III result |
|---|---|---|---|
| `r` | Hi-Z (none) | 10 ms open-drain LOW pulse | Reboots normally |
| `s` | Static open-drain LOW (2 s) | 10 ms open-drain LOW pulse | Reboots normally |
| `k` | Continuous ~4 kHz open-drain square wave (125 µs half-period) | None | Meter averages `~1.5 V` DC |
| `c` | ~4 kHz open-drain square wave (100 ms pre-roll + 5 s) | 10 ms open-drain LOW pulse | Screen stays black; red LED blinks **`1` flash → pause → `4` flashes** (battery pull restores normal boot) |

**What this proves (and what remains unverified):**
- **Proven on A7 III:** The camera specifically distinguishes a **~4 kHz square wave on Pin 7** around a **Pin 9** reset from both a bare reset (`r`) and a static LOW hold (`s`), halting pre-boot with a `1 + 4` LED blink pattern.
- **Inferred by reference:** `1 long + 4 short` matches error code **`0x2004`** (*incomplete record / sync failure / byte timeout*) documented in `ref_repos/zv-e10-toolkit/fastboot/pico/PROTOCOL.md`.
- **Not yet verified / incompatible:** A7 III FW 4.04 reports `ARM-CXD900X0` / Cortex-A5 (`0xc05`) in runtime dumps (`Linux 3.0.27_nl-rt106+`), whereas ZV-E10's prebuilt `stage1.bin` / `stage2-flash.bin` target CXD90045 (Cortex-A9). Do **not** run ZV-E10 prebuilt payloads or flash commands on A7 III.

