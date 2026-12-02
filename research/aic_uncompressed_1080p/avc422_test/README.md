# avc422_test — encoder-only 1080p 50M High 4:2:2 10-bit (RAM-only)

**The standout lead from the Claude+Codex+DeepSeek review.** Patches ONLY the six 1080p 50M
encoder rows and leaves the producer, YC mode table, VFX and SAIC completely **stock**
(comp=1 / AIC compressed). The encoder then decodes the AIC data exactly as it does for the
**verified-clean 4K avc422 clip C0136** — so the expected result is a CLEAN H.264 High 4:2:2
10-bit 1080p picture, with none of the comp=0 "64-px green stripe" corruption.

This is NOT internal uncompressed. Chroma is 4:2:0-origin upsampled into a 4:2:2 container and
tonality is 8-bit source in a 10-bit stream — the realistic ceiling on this body. But it should
be a clean, usable 4:2:2 10-bit 1080p file, which the uncompressed route never produced.

## What it changes (6 blocks, all stock bytes verified against av-cam.bin)

| block | VA | stock | target |
|---|---|---|---|
| avc_start_30p_50m | 0x63e34529 | `642901000507` | `7a2902010406` |
| create_ch_30p_50m | 0x63e38bd4 | `000101030507` | `010201030406` |
| avc_start_25p_50m | 0x63e3458d | `642901000507` | `7a2902010406` |
| create_ch_25p_50m | 0x63e38bfc | `000101030507` | `010201030406` |
| avc_start_24p_50m | 0x63e345f1 | `642901000507` | `7a2902010406` |
| create_ch_24p_50m | 0x63e38c24 | `000101030507` | `010201030406` |

`0x7a` = H.264 profile_idc 122 (High 4:2:2); the rows set 4:2:2 / 10-bit for 24/25/30p 50M.
These are the same six edits hd_comp0 applied, in isolation (hd_comp0 always bundled them with
the comp=0 producer change that causes the stripes).

## Files
- `m3avc422.c` — source (reuses the proven hd_comp0 apply/putback harness; only the block table
  differs; includes a rollback hardening — each block is marked before its write so a partial
  write is rolled back).
- `libJit_avc422_apply.so`  SHA `bd056454999951296a13c0e92eed249c9d6e82996fc98ebe8339961137c28a52`
- `libJit_avc422_putback.so` SHA `ab6b191e327a97b5af9b69b793c1e9298cc9a27940fcde7f59c734674aaa407b`
- `build.sh` (ziglang 0.13.0, reproducible), `run_avc422.py`, `run_avc422.sh`.

## Offline verification done
- All six stock bytes match av-cam.bin (SHA e1b0f84e…) byte-for-byte.
- Reproducible build (byte-identical rebuild).
- Dry-run sends only the pinned helper; SHAs match.
- Producer/YC/VFX/SAIC are untouched (only 6 encoder blocks in the table).

## Run (do NOT stack on hd_comp0/d422/saic_fix/perframe — put those back first)
```
cd ~/Downloads/avc422_test && ./run_avc422.sh apply --firmware-shown 4.04
```
Unplug USB, Movie mode, record a few seconds of **1080p 24p (or 25/30p) 50M**, then:
```
cd ~/Downloads/avc422_test && ./run_avc422.sh putback --firmware-shown 4.04
```
Drop the clip on the Desktop. Clean scene + `clip_artifact_metrics.py` showing **U-V negative**
(not +0.98) and a real luma profile = success. If it still stripes, the AIC/producer path is
implicated even for the compressed route and we go back to the record-time measurement.
