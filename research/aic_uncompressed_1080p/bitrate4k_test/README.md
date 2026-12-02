# bitrate4k_test — 4K XAVC S 100M -> 200 Mbps (RAM-only)

Raises the A7III 4K (3840x2160) 24/25/30p XAVC S bitrate from Sony's stock 100M to **200 Mbps**
by editing the `config_start_param_avc` bitrate words. Sony's record path copies these into the
encoder start + open-complete messages with **no range check** (same mechanism the A6400
`bitrate_boost` mod uses). Encoder, resolution, chroma, everything else: stock. Pairs cleanly
with the clean 4K 4:2:2 10-bit encoder rows (C0136 / tenbit_avc422) if you stack later, but test
this alone first.

## What it changes
`config_start_param_avc` 4K 100M rows (two identical sets, framerates 29.97/25/23.976p). Per row,
three value words (scales 0/7/5 unchanged):

| field | VA offset | stock (100M) | -> 200M |
|---|---|---|---|
| target_v | row+0x38 | `0x00172068` (97.0) | `0x002E40D1` (194.0 Mbps) |
| peak_v   | row+0x40 | `0x00002FAE` (100.0) | `0x00005F5D` (200.0 Mbps) |
| cpb_v    | row+0x48 | `0x00031974` (104.0) | `0x000632E9` (208.0 Mbit) |

Row bases patched: 0x63e34054 / 0x63e340b8 / 0x63e341e4 and 0x63e34ec8 / 0x63e34f90 / 0x63e35058.
All 18 stock words verified against av-cam.bin. Peak 200 < H.264 High L5.1 NAL limit (360 Mbps),
CPB 208 < 300 Mbit, target 194 < 300 Mbps VCL — all in spec.

## Other tiers (rebuild with these target words if you want)
- **150 Mbps:** target_v `0x0022B09C`, peak_v `0x00004785`, cpb_v `0x0004A62E`
- **240 Mbps:** target_v `0x003780FB`, peak_v `0x0000726F`, cpb_v `0x0007704B`
(150/200/240 are the A6400 bitrate_boost tiers; all L5.1-safe.)

## SD card
200 Mbps = 25 MB/s sustained. Use a UHS-II V60 (or V90) card; a slow card will stop recording.
240 Mbps wants V90.

## Run
```
cd ~/Downloads/bitrate4k_test && ./run_bitrate4k.sh apply --firmware-shown 4.04
```
Record 4K (3840x2160) 24/25/30p (Sony's 100M mode), then:
```
cd ~/Downloads/bitrate4k_test && ./run_bitrate4k.sh putback --firmware-shown 4.04
```
Check the clip's bitrate with `ffprobe` (expect ~200 Mbps) and that it records without stopping.

## Caveat
Untested on this body. The A6400 does this safely; the A7III table/field layout is identical
(verified) and the record path is believed to copy these words unchecked, but only the camera
confirms the encoder accepts the higher rate. RAM-only; battery pull / putback restores stock.

## RESULT: SUCCESS (C0171, 2026-12-01)
Applied (all 18 words STOCK->TARGET, Outcome: DONE), recorded 4K 24p (Sony 100M mode).
`ffprobe`: 3840x2160, 23.976p, **192.7 Mbps** video (197 Mbps file) = ~the 194M target, ~2x stock.
Recorded 8s with no stalling; picture clean. (This was the stock 4:2:0 8-bit 100M mode boosted to
200M; stack with the tenbit_avc422 encoder rows for 4:2:2 10-bit at 200M.) **Working kit.**
