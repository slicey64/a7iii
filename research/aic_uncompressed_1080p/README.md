# A7III (ILCE-7M3 fw 4.04) — clean internal uncompressed 1080p 4:2:2 investigation

Goal: get a CLEAN internal 1080p uncompressed 4:2:2 recording out of the hd_comp0 RAM patch.
hd_comp0 applies cleanly but the picture is full-frame green vertical stripes with a razor-sharp
64-pixel horizontal period (column autocorrelation ~0.96). All camera work is RAM-only via
/dev/mem (libJit service mode); battery pull restores stock. Firmware stays on the machine.

## What's here
- `analysis/` — the static reverse-engineering writeups and the decompiled functions they cite.
  - `REVIEW_of_deepseek_2026-12-01.md` — architect+Codex review of the DeepSeek pass: the
    per-frame AIC writer theory, the ownership-arbitration mechanism, the corrected minimal patch.
  - `DEEPSEEK_FINDINGS.md` — the DeepSeek agent's raw output.
  - `HANDOFF_deepseek.md`, `HANDOFF_callchain.md` — task handoffs / call-chain notes.
  - `WORKFLOW_ghidra_codex.md` — the Ghidra+Codex RE workflow.
  - `symbols.csv`, `types.h`, `exports/*.c` — named addresses, recovered structs, decompiled C.
- `perframe_test/` — kit: saic_fix + forcing the two per-frame AIC writers (FUN_63957D50 /
  FUN_63957FCC) from mode 4 to mode 6. Offline-verified, reproducible (ziglang 0.13.0).
- `port_dump_test/` — READ-ONLY record-time AIC port-register snapshot (rebuilt from the second
  analyst's m3port_dump.c, MODE_ARM=2).

## The investigation and where it stands (2026-12-01)
Tested on-camera, all identical 64px garbage:
1. hd_comp0 alone (24p/30p) — garbage.
2. saic_fix (err:0x04 fixed) — garbage; proves err:0x04 is unrelated to the picture.
3. perframe (per-frame AIC writers forced to mode 6) — applied perfectly (Outcome: DONE,
   all 26 blocks STOCK->TARGET), picture unchanged (C0166/C0167, lag-64 autocorr +0.96).
4. (2nd analyst) encoder forced to InputFormat 2 with a stock producer — identical garbage.

Direct look at the frame: NO scene content anywhere, not even smeared. If this were a real
image mis-tiled into 64-wide AIC blocks, gross luminance would survive inside each strip; it
doesn't. So the artifact looks like a buffer-LAYOUT mismatch feeding the encoder, not a tiling
flag we can flip.

Record-time snapshot (port_dump_test, run right after a perframe recording, no power cycle):
- `McAvcYcData` survived and confirms every config flag is correct for clean uncompressed:
  pin0 comp=0 (InputFormat 6, uncompressed 8-bit 4:2:2), depth=0 (8-bit), canvas 1920x1080,
  pool 0x2d9. All patchable flags are already right, and it's still garbage.
- The AIC encoder units 0x52-0x57/0x78-0x7d had torn down to idle (u12=0, stride=128) before the
  snap: re-plugging USB stops imaging and resets those records, so their RECORD-TIME mode was not
  captured. The post-record no-power-cycle method does not survive the USB switch.

## Open tension (what an adversarial review should attack)
The producer stride is roundup(1920,64)=1920 — no 64-padding — yet the output has a strong 64px
period. Something still organizes data in 64-wide units even with every "uncompressed" flag set.
Either (a) a writer we haven't found re-stamps the AIC units to mode 4 (tiled) at record time, or
(b) mode 6 itself tiles in 64 and there is no truly-linear mode for these units. We cannot tell
without seeing the units DURING recording, which this transport can't do post-hoc.

Independent second-analyst conclusion: no producer on this body writes a layout the uncompressed/
10-bit codec modes accept; the clean reference clip is from the kit author's body (runtime/hardware
state differs). Candidate next step (uncertain): a daemon that snapshots during recording and
persists to the SD card so it survives the restart; otherwise the uncompressed route may be a wall
on this body and the realistic win is hd_comp0's 4:2:2 chroma + 10-bit encode precision from 8-bit
input where it happens to work.
