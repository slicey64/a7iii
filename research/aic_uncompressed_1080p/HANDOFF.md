# HANDOFF — A7III (ILCE-7M3 fw 4.04) clean uncompressed 1080p 4:2:2 — FULL REVIEW

**For:** a reviewing agent (DeepSeek) with access to this machine, the firmware, and Ghidra.
**From:** the Claude session that ran the on-camera tests and the record-time snapshot.
**Date:** 2026-12-01.
**Your job:** independently verify or BREAK the conclusions below, then say where to go next.
Treat this file as context, not gospel. Write your findings to
`research/aic_uncompressed_1080p/DEEPSEEK_REVIEW_2.md` (create it): raw facts, addresses,
decompiled C, and your reasoning.

---

## 0. Goal and current verdict

Goal: a CLEAN internal 1080p uncompressed 4:2:2 recording from the hd_comp0 RAM patch. It applies
cleanly but the picture is full-frame green vertical stripes with a razor-sharp **64-pixel**
horizontal period (column autocorrelation ~0.96). True >8-bit tonal depth is believed impossible
on this body (no 10-bit producer); the realistic target is clean 8-bit content in a 10-bit 4:2:2
container with real 4:2:2 chroma and no AIC artifacts.

**Current verdict (what we now believe, for you to attack):** every *patchable configuration flag*
is already set correctly for uncompressed 8-bit 4:2:2, and the picture is still garbage. So the
obstacle is most likely a **buffer-LAYOUT mismatch** between what the mode-6 producer writes and
what the encoder/AIC pipeline consumes — NOT a mode/format flag we have failed to flip. This
matches the second analyst's independent conclusion. We are not certain, which is why we want a
fresh adversarial pass.

## 1. What is PROVEN on-camera (verify if you doubt it)

All clips below are the user's body; all are 1920x1080 yuv422p10le 50M; all identical 64px garbage
(lag-64 column autocorrelation ~0.96, harmonics at 128/256, between-column variance ~50x
between-row variance):
- **hd_comp0 alone** (24p and 30p) -> garbage.
- **saic_fix** (corrects the SyncAICSetter err:0x04 bug, subs#6->subs#5) -> garbage. Proves
  err:0x04 and SAIC state are unrelated to the picture.
- **perframe** (saic_fix + forcing the two per-frame AIC writers FUN_63957D50 / FUN_63957FCC from
  mode 4 to mode 6): applied PERFECTLY (helper result Outcome: DONE, all 26 blocks STOCK->TARGET,
  including pf_a_mode/pf_a_fmt/pf_b_mode/pf_b_subs) -> picture UNCHANGED (clips C0166, C0167).
  So those per-frame writers are NOT the last writer / do not own the encoder ports during record
  on this body, OR mode is not the lever.
- **(second analyst)** encoder forced to InputFormat 2 (compress 3 + depth 1) with a STOCK
  producer -> identical green-stripe garbage. Two totally different patches, one artifact.
- Direct look at a frame: NO scene content anywhere, not even smeared. A real image mis-tiled into
  64-wide AIC blocks would keep gross luminance inside each strip; it does not. Points to wrong
  data layout, not a mis-tiled real image.

## 2. The decisive record-time snapshot (NEW — the key new evidence)

We built a READ-ONLY dumper (`port_dump_test/`, rebuilt from the 2nd analyst's m3port_dump.c
MODE_ARM=2) and ran it IMMEDIATELY after a perframe recording, WITHOUT a power cycle, to catch the
last recorded frame's port state (m3og note: "the imaging pipeline stops when USB starts, so a
dump holds the last frame before USB"). Result (session PORT_DUMP_20261201T225821Z_snap):
- **`McAvcYcData` (0x64356e58 + 0x3c*pin) survived and confirms the config is correct for clean
  uncompressed:** pin0 comp(+0x2f)=0 -> InputFormat 6 (uncompressed 8-bit 4:2:2); depth(+0x36)=0
  (8-bit); canvas +0x1c = 80 07 38 04 = 1920x1080; pool +0x04 = 0x2d9. So the encoder IS correctly
  told "uncompressed 8-bit 4:2:2 1920x1080" and it is still garbage.
- **The AIC encoder units 0x52-0x57 / 0x78-0x7d had already torn down to idle** (u12=0,
  stride=128 burst, mode 7 on most / 4 on a few) — identical to a cold-standby dump. Re-plugging
  USB stops imaging and resets these per-unit records (tables 0x64365580 / 0x64365f40 / 0x643672c0
  / 0x64366900; writer 0x63d54140 copies +4 mode, +5 fmt, +0xa u12, +0xc stride) BEFORE the snap,
  so their RECORD-TIME mode was NOT captured. The post-record-no-power-cycle method does not
  survive the USB switch.

## 3. The central paradox to resolve

The comp=0 producer stride is `roundup(1920,64) = 1920` pixels — i.e. NO 64-padding — yet the
output has a strong, sharp 64px period. Something still organizes the data in 64-wide units even
with every "uncompressed" flag set. Two hypotheses, and static code alone has not settled which:
- (a) a writer we have NOT found re-stamps the AIC encoder units to **mode 4 (tiled)** at record
  time (the per-frame writers we patched are not it, or do not own the port); or
- (b) **mode 6 itself tiles in 64** (i.e. "uncompressed" still means 64-wide tiles for these
  units) and there is no truly-linear mode, so no flag patch can ever make it linear.

## 4. YOUR TASKS (highest value first; give addresses + decompiled C + reasoning)

1. **Resolve the 64px-with-no-padding paradox (§3).** Find every writer of the AIC encoder units
   0x52-0x57/0x78-0x7d (dispatcher FUN_637760ec; per-unit writer FUN_63d54140). Which one runs
   LAST and OWNS the port during an active movie recording? Is there a record-time re-stamp to
   mode 4 we missed (rc_aic, SyncAICSetter FUN_63930bc4, the Get path FUN_63930bc4, the Free path
   FUN_6393018c)? Trace the ownership table at ~0x641EF4F4 (getter FUN_637760d8, setter
   FUN_637760ac) and say who owns bank0/port0 during record.
2. **Settle whether mode 6 tiles.** Find the buffer-size / addressing code that each mode value
   (4, 6, 7) drives for these units. Does mode 6 produce a linear read or a 64-wide-tiled read?
   The analyst found the comp=0 producer pitch = roundup(w,64) and buffer w*h*2 (sizer
   FUN_63d42b14, producer FUN_63938454 which tests comp==1 exactly). Is the AIC unit's consumer
   side linear or tiled for mode 6? This decides whether ANY RAM patch can work.
3. **Trace the real buffer layout end to end.** The frame goes producer -> AIC unit(s) -> encoder.
   For comp=0: what exact layout does the producer write (planar vs packed, Y/U/V plane offsets,
   pitch in bytes), and what exact layout does the encoder/codec expect for InputFormat 6? If they
   differ (e.g. semi-planar vs planar, or a tiled "uncompressed" AIC format), THAT is the bug and
   the fix target. (2nd analyst: codec firmware codec/vcd_firmware.bin frame-fetch at 0x800c8480;
   plane pitches come from the host; bit depth does not enter size math.)
4. **Reconsider the whole approach adversarially.** Is "flip flags to uncompressed" the wrong
   strategy entirely? Is clean uncompressed reachable by ANY RAM patch on this body, or is the
   realistic ceiling hd_comp0's "4:2:2 chroma + 10-bit encode precision from 8-bit input" (only
   clean on bodies where runtime state happens to line up)?
5. **Explain the body-dependence.** The byte-identical hd_comp0 binary is CLEAN on the kit
   author's A7III and GARBAGE here. What runtime/hardware/setting state could flip that? Is it the
   ownership arbitration (who owns the AIC port at record), a menu setting, a hardware revision, or
   apply/record timing? If it is a setting we could replicate, that is the cheapest possible win.
6. **Assess the record-time measurement.** Our post-record snapshot lost the AIC state to teardown.
   Evaluate a daemon variant (m3port_dump MODE_ARM=1 forks a child that snapshots at +20/+30/+40s
   DURING recording) that PERSISTS its output to the SD card instead of /tmp_network (which a
   restart wipes). Find the camera-side SD card mount path and whether a forked euid-0 child can
   write+flush there. Is this safe and worth building?

## 5. Files to read

On GitHub / in this repo (`research/aic_uncompressed_1080p/`):
- `README.md` — the short version of all of the above.
- `analysis/REVIEW_of_deepseek_2026-12-01.md` — the per-frame-writer theory, the ownership
  arbitration mechanism, the corrected minimal patch, Codex confirmation.
- `analysis/DEEPSEEK_FINDINGS.md` — the first DeepSeek pass (broke the Spica hypothesis).
- `analysis/HANDOFF_deepseek.md`, `analysis/HANDOFF_callchain.md` — earlier handoffs / call-chain.
- `analysis/symbols.csv`, `analysis/types.h` — named addresses and recovered structs.
- `perframe_test/`, `port_dump_test/` — the two kits (sources, launchers, READMEs).

LOCAL ONLY (deliberately NOT on GitHub — Sony firmware / firmware-derived; keep on this machine):
- Firmware: `~/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`
  (ARM32 Thumb-2, base 0x635C6000, little-endian).
- Ghidra 12.2: `~/Downloads/ghidra_12.2_PUBLIC` (headless = support/analyzeHeadless; use Java
  GhidraScripts, not Jython).
- Decompiled functions already pulled: `~/a7iii/re/exports/*.c` (same set archived to this repo's
  analysis/exports locally, but NOT committed).
- Live camera dumps: `~/a7iii testing/windows/camera_private/` (stock/patched/putback RAM dumps,
  the PORT_DUMP snapshot, camlogs). Device-private; not committed.
- Second analyst's reply + evidence: `~/Downloads/REPLY_to_FIRMWARE_TRACE_2026-11-30.md` and
  `REPLY_evidence_2026-12-01.zip` (static disasm, decoded port dumps, their tools incl.
  m3port_dump/decode_ports, their InputFormat-2 garbage clip).

## 6. Output format (write to `DEEPSEEK_REVIEW_2.md`)
- A one-line VERDICT on the §0 "buffer-layout mismatch" conclusion: confirmed / broken / partial,
  with evidence.
- Answers to tasks 1-6 with addresses and annotated decompiled C.
- A concrete FIX PROPOSAL if one exists: exact VA, stock bytes, patched bytes, and why it is safe
  for other movie modes. If you conclude NO safe RAM patch can produce clean uncompressed on this
  body, say so plainly and explain exactly why (which pipeline stage can't be flipped from RAM).
- New struct fields -> `types.h` additions; new `address,name` -> `symbols.csv` additions.

Keep the firmware and firmware-derived decompilation on this machine; do not push them to GitHub.
Work from the exports where you can; only run Ghidra headless for a new batch of functions.
