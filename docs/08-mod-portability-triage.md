# bionz-x-research mods — A7III portability triage (2026-12-01)

Read every mod in ivica00/bionz-x-research and classified it for the A7III. The rule that
decides "quick port" vs "hard": our RAM toolkit patches **av-cam.bin** (data tables + some code),
and BIONZ X **encoder/format/curve tables in av-cam are shared across bodies** (that is why
hd_comp0 and bitrate_boost ported). Mods that patch **other binaries** (libObj.so, libmpr.so,
viewUnified2.so, libbackup.so, libSysDef.so) or depend on the **IMX284 sensor silicon** do NOT
port to the A7III's different, full-frame sensor.

## Already done
- **hd_comp0** -> 1080p uncompressed 4:2:2 (hd_comp0_imola_apl0, C0169). ✓
- **bitrate_boost (4K)** -> 4K 100M->200M (bitrate4k_test, C0171). ✓
- **open_gate** -> assessed: emulation-only + sensor-specific, out of scope (docs/07). ✗

## TOP candidates — likely quick ports (av-cam data table, video)
1. **slog3_ext** — Sony's stock S-Log3 tone curve clips highlights (code 803 above half input);
   the mod writes the real S-Log3 highlight roll-off. It is an **av-cam tone-curve table** (EC
   record, A6400 VA 0x63E3C9D8). The A7III has S-Log3, so the table should exist here too. Port =
   find the A7III S-Log3 curve table + apply the same highlight extension. Real quality gain for
   S-Log3 shooters. Caveat: only helps if the sensor/ISP feeds EC input above the clip point —
   confirm on A7III footage.
2. **bitrate HD 50M->100M** — trivially extends our existing bitrate4k_test: the same
   `config_start_param_avc` table (already located at 0x63e34xxx) has the 1080p 50M rows
   (A6400 bitrate_boost boosts them 50->100M). Lowest-effort of all; we already own the table.
3. **movie_nr** — switches off / tunes the two movie YC noise-reduction blocks (CAMNRMOV /
   CAMNRSTL) for more detail / less smearing. av-cam code + a RAM working copy (filled from a
   Backup property). Port = find the A7III NR calc functions + the working-copy offsets. Medium
   effort; genuine video lever.

## MAYBE — more work or a different mechanism
- **arri_isp / film_sims** — color (gamma/matrix/LUT). arri_isp writes ISP color tables; film_sims
  is a host/app LUT system (no .c). Complex and subjective; possible but not a clean av-cam port.
- **dcv_soft** — halves movie sharpening (deconvolution) kernels, but by **bind-mounting replaced
  /usr/sabin files**, not a pure av-cam RAM patch. Our toolkit doesn't do file bind-mounts — would
  need a different delivery.

## WILDCARD — worth a Ghidra look, high risk
- **rcraw_enable_test / rcraw_w2_probe** — a ">8-bit RCRAW path": an enable word in av-cam LIRO RAM
  (A6400 PA 0x043D1810) plus AIF0/1 W2 DMA channels and an RCRAW compressor at MMIO 0xF30xxxxx.
  Intriguing against our "no real 10-bit" finding, BUT RCRAW is a RAW DMA/compressor path (likely
  external/card RAW, not the H.264 video pipeline), it is explicitly experimental ("first
  functional test"/"probe"), and the DMA/MMIO + enable gating is sensor/ISP-specific. If anything
  could expose >8-bit it would be this, but it is the riskiest and least likely to "just port".

## WON'T PORT (sensor silicon or other binaries; or not video)
- **photon_bin_6mp** — IMX284 analog readout regs + libObj.so ARW hooks (different sensor, stills).
- **rear_lcd_60fps** — viewUnified2.so + libbackup.so + BK4 settings (LCD, body-specific).
- **silent_shutter_unlock / silent_flash_unlock** — libObj.so/libSysDef.so ExcMgr hooks (stills).
- **perf_fix** — av-cam UI widget code (UX, not video; body-specific widget addresses).
- **focus_bracket_a7c / focus_bracket_a6100** — libObj.so stills hooks (A7C is close to A7III, but
  it is a stills feature in a different binary).
- **usb_streaming_test** — UVC webcam path (separate multi-binary UVC project).
- **codec10** — a host/QEMU benchmark tool, not a camera mod.
- **a6000 / ilce_6100 / ilce_6400a / ilce_6400_8257** — other camera bodies.
- **menu_touch_full / mods_tab_look / wifisync / bionz_look_lab** — UI / app features, not av-cam video.

## Suggested order for Ghidra work
1. **HD bitrate 50M->100M** (we already have the table — fastest).
2. **slog3_ext** (one av-cam curve table; clear quality win for S-Log3).
3. **movie_nr** (find the A7III NR calc + working-copy offsets).
Then, if you want to gamble: **rcraw** (deep, risky, but the only thing that even gestures at >8-bit).
