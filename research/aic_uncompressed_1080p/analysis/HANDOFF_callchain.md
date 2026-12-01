# HANDOFF — a7iii av-cam.bin, uncompressed-1080p AIC trace

## Goal
Find why hd_comp0/saic_fix produce 64px green-stripe garbage on this camera, and the exact
byte(s) a corrected RAM patch would change. Ceiling is 8-bit-in-10-bit container (no 10-bit
producer exists per 2nd analyst); goal here is a CLEAN uncompressed 4:2:2 picture.

## Established (decompiled, high confidence)
- comp=0 buffer size = w*h*2; producer pitch = linear(w). Pool id only selects pool.
  => pool/stride is NOT the cause. (yc_buf_size 0x63d42b14, producer_setup 0x63938454)
- Garbage = AIC still tiling the encoder input ("64-byte AIC blocks", per kit guide).
- Encoder-feeding AIC HW units = 0x52-0x57 / 0x78-0x7d, programmed via aic_cfg_write_unit
  (0x63d54140). Mode byte: 4=AIC-compressed, 6=uncompressed.
- hd_comp0's SyncAICSetter patch (FUN_63930bc4, ports 0/4/9/d/a/b) is a DIFFERENT path and
  does NOT switch these units -> why broken+fixed SAIC both garbage, err:0x04 irrelevant.

## Active lead
- "Spica" group programs 3 units by comp:
  FUN_63d7670a(grp, comp): units [grp+4],[grp+8] -> mode(comp); then spica_comp_setup
  FUN_63d766b0(grp, comp): unit [grp+0xc] -> mode(comp)   (comp==0 -> 6, else 4)
- OPEN Q1: what comp reaches FUN_63d7670a — is it the YC entry comp (+0x14, patched to 0 by
  hd_comp0) or a separate comp source hd_comp0 doesn't touch?
- OPEN Q2: are units [grp+4/+8/+0xc] the encoder-feeding set (0x52-0x57/0x78-0x7d)?
- If comp reaches here as 0 and these ARE the encoder units, they'd be mode 6 already and the
  garbage is elsewhere. If comp does NOT reach here (stays 1), these units stay mode 4 -> the
  fix is to force comp=0 on THIS path (or patch the mode directly).

## Next (architect)
- xref up: callers of FUN_63d7670a; trace param_2(comp) origin; resolve grp+4/8/c unit ids.

## Codex (worker) tasks
- Annotate spica cluster, recover `grp` struct (spica_group_t), emit symbols.

## RESOLVED CHAIN (2026-12-01, Claude+Codex)
yc_entry.comp (+0x14, hd_comp0 patches this) -> buffer size (w*h*2) + producer pitch(linear). OK.
BUT the encoder-feeding AIC units get their comp from a SEPARATE path:
  FUN_63a42eb0(mode_desc) -> FUN_63a43588: reads mode_desc+4 (mode), mode_desc+8 (COMP)
    -> FUN_63a44fc4(grp, mode=*(desc+4), comp=*(desc+8))
      -> spica_program_pair(grp, comp)  [FUN_63d7670a]  units grp+4, grp+8
         spica_comp_setup(grp, comp)    [FUN_63d766b0]  unit grp+0xc
         mode = (comp==0)?6:4   (6=uncompressed, 4=AIC-tiled)
hd_comp0 never patches mode_desc+8, so if it stays nonzero the AIC units feeding the
encoder remain mode 4 (tiled) -> 64px "AIC block" stripes. This is the leading root cause.

## CANDIDATE FIX (force encoder AIC units to uncompressed mode 6) — UNVERIFIED
Make both Spica functions take the comp==0 (mode 6) branch by NOPing the comp test:
  FUN_63d7670a @ 0x63d7672a : 0d b9 (cbnz r5) -> 00 bf (nop)
  FUN_63d766b0 @ 0x63d766c6 : 3d b9 (cbnz r5) -> 00 bf (nop)
CAVEATS (important):
  - Unconfirmed that grp+4/+8/+0xc are the encoder-feeding units 0x52-0x57/0x78-0x7d.
  - These functions likely run for ALL movie modes; an unconditional force to mode 6 could
    corrupt NORMAL (compressed) recording. A safe fix must be mode-gated -> better target is
    wherever mode_desc+8 is written, patched only for the 1080p 50M modes.
  - Needs a patched-session AIC port-register dump to confirm which units are mode 4 at record.

## NEXT (architect): find where mode_desc+8 (comp) is written; resolve grp unit ids vs 0x52-0x57.
