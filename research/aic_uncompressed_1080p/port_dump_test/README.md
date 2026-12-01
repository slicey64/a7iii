# port_dump_test — read-only AIC port-register snapshot (record-time capture)

**Goal:** finally *measure* what mode the encoder-feeding AIC units (0x52–0x57 / 0x78–0x7d)
are in right after a patched recording — instead of guessing. Four blind mode patches
(hd_comp0, saic_fix, per-frame mode-6) have all produced the same 64px green-stripe garbage.
This reads the per-unit port records the hardware dispatcher (0x63d54140) leaves in DRAM.

**It is READ-ONLY.** The helper opens /dev/mem O_RDONLY and only reads. It writes nothing to
camera memory. Source = second analyst's `m3port_dump.c` (MODE_ARM=2), rebuilt here with
ziglang 0.13.0. Helper SHA-256 is pinned in run_port_dump.py.

- `libJit_port_dump_snap.so` — the read-only snapshot helper (8c22cae7a147b24e00bfd3f8083d3de8b2d624fd05ef0584b980fc1722675658)
- `run_port_dump.sh` / `run_port_dump.py` — launcher (step: `snap`)
- `decode_ports.py` — offline decoder
- `m3port_dump.c` — source

## The key idea (why this can work where the analyst's attempt couldn't)

m3og's own note: *"the imaging pipeline stops when USB starts, so a dump holds the … last frame
before USB."* So if you snapshot **right after recording, WITHOUT a power cycle / battery pull**,
the DRAM per-unit records should still hold the **last recorded frame's** AIC cfg. The analyst's
arm/collect method failed only because reconnecting forced a restart that wiped /tmp_network — a
single in-session `snap` avoids that.

## Procedure (do this in one sitting, no battery pull until the end)

1. Apply the candidate patch you want to measure (we've been testing perframe):
   ```
   cd ~/Downloads/perframe_test && ./run_perframe.sh apply --firmware-shown 4.04
   ```
2. Unplug USB. Movie mode. Record ~6 s of 1080p 24p 50M. **Stop recording.**
   **Do NOT power the camera off and do NOT pull the battery.**
3. Re-plug USB, wait for the USB Mode screen, then take the snapshot (patch still applied):
   ```
   cd ~/Downloads/port_dump_test && ./run_port_dump.sh snap --firmware-shown 4.04
   ```
   (read-only; no YES prompt; it still needs your sudo password for /dev/mem)
4. Put the patch back:
   ```
   cd ~/Downloads/perframe_test && ./run_perframe.sh putback --firmware-shown 4.04
   ```
5. The snapshot is in
   `~/a7iii testing/windows/camera_private/PORT_DUMP_<time>_snap/m3og_result.txt`.
   Send me that file (or run `python3 -I decode_ports.py <that file>`).

## How to read it (what each outcome means)

Look at units **0x52–0x57 / 0x78–0x7d** with **u12 ≈ 1080** and **stride ≈ 1920** (a real frame,
not the idle u12=0 / stride=128 we see in standby):

- **mode = 6** on those units → mode is NOT the bug. Our patches already made them uncompressed;
  the garbage is a buffer-layout / bit-depth / plane problem. Redirects the whole hunt.
- **mode = 4** on those units → something re-stamped AIC tiling at record time that we never
  patched. That writer is the target; we go find it.
- **mode = 7, u12 = 0** (idle) → re-plugging tore the pipeline down before we could read it;
  the records don't survive the USB switch, and we escalate to the card-writing daemon variant.
