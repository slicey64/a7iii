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

## 3. ExlHelper is present; the aspect route is still unjoined

The A7III firmware **does** have ExlHelper (av-cam rodata strings: `ExlHelper: Invalid
imager_mode_aspect[%d]`, `ExlHelper::CalcRmaxRatio ... ImagerDriveMode[%d]`, `Invalid
imager_if_type`), and **`libmpr.so` is present** (`nflasha15_unpacked/lib/libmpr.so`). Recent saved REA
results qualify the earlier “no direct xrefs” wording: exact xrefs for some aspect-related strings occur
at `0x637808d0`, `0x63780930`, and `0x63780a4e`; an exact xref query for `0x63ef3d33` is empty. The
Channel 5 pass still did not resolve the string-table base/reader or the aspect consumer, so these results
do not yet reveal a callable aspect override.

There is also a possible front door in A7III's `SET_MOVIE_FORMAT` (`0x63be4c70`): it stores an aspect
request alongside size and frame-rate, and `CheckSetMovieFormat` (`0x63be6120`) checks those fields. The
aspect byte is packed with size, frame-rate, and sizeh into event `0x2044` through helper `0x6396a2dc`.
The command and its field layout are confirmed. The `0x2044` event, however, is **not** a route to
geometry: Wave 33 identified its handler registry's owner as `0x63bdf3ac`, a property-change
notification pump, and `0x6396a2dc` as a 223-caller publish primitive that returns early unless a
subscriber bit is set. `SET_MOVIE_FORMAT` posts `0x2044` only to *announce* a format change. The
live lead from this command is instead its deferred-completion queue `0x645ff614` and that queue's
drainer `0x63be5770`. A native 3:2 mode could still avoid the receiver timing issue, but no usable
A7III 3:2 mode or path from this command is established. See FINDINGS §Wave 33.

## 4. The tested VTOTAL lever hit a wall

Our tested VTOTAL path (docs/01-open-gate.md) is software-computed, but its K2 code patch was restored
after recording. That closes this specific RAM-code route; it does not establish whether the format-aspect
path uses executable code, runtime state, or a data-driven mode table. Its persistence and effect must be
traced before applying the test18 result to it.

## Verdict

A6400-style 3:2 open gate on the A7III is a **sensor-specific, multi-binary investigation**, and the A6400
result remains unconfirmed on physical hardware. The K2 VTOTAL code-patch route is blocked. REA confirms
that `SET_MOVIE_FORMAT` posts event `0x2044` through `0x6396a2dc`, but it did not identify the consumer.
The old candidate at `0x636fcfbc` is an `INT SYS HS` mode-state routine under a Thumb diagnostic decode;
its `0x2044` call uses a state setter, and a separate initializer at `0x636fd238` resets the same state key.
This makes that subsystem worth following, but it does not establish that it consumes the movie-format event
or changes sensor readout. REA's default ARM import lacks a listing at the candidate under `TMode=0`, and
the Thumb-only profile is not a valid whole-image mixed-mode database. The consumer-to-ExlHelper-to-MPR
chain remains untraced. See [01-open-gate.md](01-open-gate.md) and the
[REA handoff](../research/handoffs/open_gate_rea_inventory_2026-12-06.md) for the evidence bundles and
mixed-mode follow-up.
