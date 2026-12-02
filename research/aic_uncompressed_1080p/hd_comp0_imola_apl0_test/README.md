# hd_comp0_imola_apl0_test — imola kit + A6400-style APL0 bypass

This is `hd_comp0_imola` (hd_comp0 + chroma=1 + InputBufferWidth x2) PLUS one more block: the
**APL0 compression bypass**, the last un-ported A6400 site (`0x03906f0c`). It is the incremental
test on top of the imola kit, which produced PARTIAL success (clip C0168: scene began bleeding
through, U-V 0.98->0.57, bitrate 50->61M) but still had a residual 64-px green overlay.

| block | VA | stock -> target | note |
|---|---|---|---|
| apl0_bypass | `0x63934e00` | `013b042b18d8674b` -> `002b19d0012315e0` | force APL index=1, skip the APL compression switch |

Disassembled: stock `subs r3,#1; cmp r3,#4; bhi 0x63934e38; ldr r3,[pc,#0x19c]` ->
patched `cmp r3,#0; beq 0x63934e38; movs r3,#1; b 0x63934e34`. Both branch targets verified
(0x63934e38 = the APL field-zero block; 0x63934e34 = `str.w r3,[r4,#0xe58]`).

**CONFIDENCE: lower than the other patches.** The two IMOLA patches were byte-identical ports;
this one is *derived by analogy* to the A6400 — the A7III APL path is a more complex two-level
switch, so the exact semantic of forcing the APL field to 1 is inferred, not proven. RAM-only;
a battery pull or putback restores stock. If it hangs or errors on record, pull the battery.

## Files / SHAs
- `libJit_hd_comp0_imola_apl0_apply.so`  `40461340535a195cc81c60111cc6e63809b04e05f136bfbd9a896ce9ac76c77d`
- `libJit_hd_comp0_imola_apl0_putback.so` `9e283c4a6014c273335898a8585f300749ac53b0219a86d458b0599f3728ed24`

## Run (don't stack; put any applied kit back first)
```
cd ~/Downloads/hd_comp0_imola_apl0_test && ./run_hd_comp0_imola_apl0.sh apply --firmware-shown 4.04
```
Record 1080p 24p 50M, then:
```
cd ~/Downloads/hd_comp0_imola_apl0_test && ./run_hd_comp0_imola_apl0.sh putback --firmware-shown 4.04
```
Success = real scene, U-V negative, 64-px gone. If still partial, the APL semantics differ on
A7III and we RE the APL path properly rather than porting by analogy.


## RESULT: SUCCESS — confirmed clean (C0169, 2026-12-01)
Applied all 25 blocks (Outcome: DONE), recorded 1080p 24p 50M. **Clean uncompressed 4:2:2 10-bit
picture** — real scene, readable detail, no 64-px overlay, no green cast.

| metric | garbage C0167 | partial C0168 | **C0169 (this kit)** | clean control C0136 |
|---|---|---|---|---|
| U-V corr | +0.98 | +0.566 | **-0.330** | -0.611 |
| Ylag64 | 0.957 | 0.952 | **0.743** | 0.859 |
| 64seg | 0.998 | 0.995 | **0.837** | 0.975 |
| Y uniq | 1024 | 1024 | **673** | 667 |
| TVx | 1.00 | 1.00 | **1.071** | 1.345 |

U-V negative = real scene chroma. Pixel-level zoom clean. Per-frame mean luma stable (12-15, ±1),
so any on-screen "flashing" is the string lights (LED flicker/twinkle vs the 24p shutter), not the
codec. This completes the A6400->A7III port: hd_comp0 + chroma=1 + InputBufferWidth x2 + APL0 bypass.
**This is the working kit.**
