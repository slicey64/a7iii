# Open gate — the A6400 bionz-x-research mod vs. the A7III (2026-12-01)

Checked the "A6400 got 3:2 open gate working" claim from ivica00/bionz-x-research against our
A7III findings. Summary: it is **not** a shortcut for the A7III, and the A6400 result is itself
**not hardware-confirmed**.

## 1. The A6400 open-gate is emulation-only

`mods/open_gate/README.md` "Safety & Verification Boundary": verified **statically in Unicorn**
and **end-to-end in full-system `sony-a6400` QEMU** across its three sensor-gate tiers.
"Physical on-camera MP4 clip recording ... **awaits supervised user-authorized hardware testing**."
So "working" = works in simulation. It is in the **same state as our A7III open-gate**: applies
and restores cleanly, **no confirmed taller clip recorded on real hardware**.

## 2. Its approach does not port (different sensor, multi-binary)

The A6400 (APS-C **IMX284**) mod works by routing the movie path to **native 3:2 sensor drive
modes** (IMX284 Mode 10/15/16/17, drive keys 0x44/0x13/0x1F/0x89), rewriting the IMX284 reglist
(reg 0x0001 col-11 `0x41->0x40` full-gate bit, Y_START/Y_SIZE), editing 66x2 FE stripe offsets,
and unlocking **`ExlHelper output_aspect = 0` (3:2)** — then syncing DMM/VPI/ZIMA and
**`libmpr.so` `MprLibCore::EncOpen`** for the 3:2 canvas. Its smartest tier ("5.1K True 4K")
stays *under* the capture-height ceiling ("Lost CAMOUT_V", FE <= 3445) by using an existing
native 3:2 mode, instead of stretching the 16:9 timing.

The A7III is a **different, full-frame sensor** — none of the drive keys, reglist addresses, FE
layout, or mode geometry transfer. Unlike the hd_comp0/IMOLA case (where the encoder code was
byte-identical across bodies), the sensor front end is entirely body-specific and would have to
be re-derived from scratch.

## 3. The one transferable lever (ExlHelper) is present but deep

The A7III firmware **does** have ExlHelper (av-cam rodata strings: `ExlHelper: Invalid
imager_mode_aspect[%d]`, `ExlHelper::CalcRmaxRatio ... ImagerDriveMode[%d]`, `Invalid
imager_if_type`), and **`libmpr.so` is present** (`nflasha15_unpacked/lib/libmpr.so`). So the
aspect mechanism the A6400 used exists here too — and our prior A7III open-gate work never touched
it (it only fought the VTOTAL timing).

But it is not reachable by the methods available here:
- The ExlHelper strings are in rodata and referenced **indirectly** (runtime string-table base) —
  no direct literal / `movw`+`movt` xref in av-cam.bin, so the aspect code can't be pinned
  statically by address search.
- The aspect path spans **av-cam.bin + libmpr.so**, like the A6400 mod. Pursuing it needs full
  **Ghidra** analysis of both binaries (headless Ghidra does not run in this workspace) plus
  Unicorn/QEMU — the same infrastructure the A6400 effort used.

## 4. And our one reachable A7III lever already hit a wall

Our VTOTAL path (docs/01-open-gate.md): the timing is software-computed and its only levers are
ROM **code** at `0x63b6xxxx`, which the camera **restores after recording** (protected/cached
execution copy) — the RAM/data toolkit cannot make a code patch persist. ExlHelper aspect may well
be code too, i.e. the same class of wall.

## Verdict

A6400-style 3:2 open gate on the A7III is a **large, multi-binary, sensor-specific RE project**
(av-cam + libmpr, full Ghidra, re-derived sensor geometry), its precedent is **unproven on real
hardware**, and it collides with the protected-code-reversion wall we already documented. It is
**not** a quick port like the uncompressed/bitrate kits. Open gate stays **out of scope for the
RAM-patch toolkit**; a real attempt would mean committing to the full Ghidra + both-binaries
effort with no guarantee of an on-camera result. Documented here so the "A6400 did it" claim is
in context and nobody re-chases it as a quick win.
