# `config_start_param_avc` bitrate table — A7 III FW 4.04

This maps the 66 AVC mode records in the pinned `av-cam.bin` image. The table spans
VA `0x63e34054..0x63e35a1b`, has stride `0x64`, and is decoded by
`research/bitrate_table/map_bitrate_table.py`. The source image SHA-256 is
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.

Run the decoder and generate the full raw/decoded record list with:

```sh
python3 research/bitrate_table/map_bitrate_table.py \
  --json-out research/bitrate_table/config_start_param_avc_fw404.json
```

`full_map.py` prints all fields; `decode_record.py INDEX...` prints selected records.
All scripts reject a firmware image whose SHA-256 does not match the pin. The JSON
artifact stores each record address, resolution, mode, GOP bytes, profile/level,
target and peak raw values, `cpb1`, raw `+0x44/+0x48`, and decoded values.

## Field map

| Offset | Observed field | Decode / limit |
|---|---|---|
| `+0x00` | record type | observed value `4` |
| `+0x04` | packed resolution | `(height << 16) | width` |
| `+0x14` | mode word | raw mode id |
| `+0x1c` | GOP M | 16-bit little-endian; observed 2 or 3 |
| `+0x1e` | GOP N | 16-bit little-endian |
| `+0x20` | candidate GOP word | equals `2*N` for records 0–36; fails that relation for 37–65, whose meaning is unresolved |
| `+0x23` | class byte | observed values `4` and `8` |
| `+0x24` | header byte | raw value retained; semantic meaning not assigned |
| `+0x25` | H.264 `profile_idc` | `0x64` = High; `0x7a` = High 4:2:2 |
| `+0x26` | H.264 `level_idc` | examples: `0x33`=5.1, `0x2a`=4.2, `0x29`=4.1, `0x28`=4.0 |
| `+0x38` | target bitrate raw word | `target_Mbps = raw / 15625` |
| `+0x3c` | `cpb1` exponent byte | observed values 4, 5, 6, 7 |
| `+0x40` | peak raw word | `peak_Mbps = raw * 2^(cpb1+6) / 1,000,000` |
| `+0x44` | raw word | observed values 4 or 5; semantic meaning remains unconfirmed |
| `+0x48` | raw word | unit and semantic meaning remain unconfirmed; no conversion is applied |

The `+0x20` word is not a frame-rate code. In record 0, bytes at `+0x1c..+0x23`
are `03 00 0f 00 1e 00 00 08`, which decode as M=3, N=15, candidate 2N=30,
class=8. The same `2*N` relation holds in 37 records. The later 29 records contain
other values at `+0x20`; those bytes are preserved as raw evidence, not assigned a
meaning.

The old fixed multiplier `raw(+0x40) * 8192` was only correct when `cpb1=7`. Using
the exponent stored at `+0x3c` changes the displayed peak for 56 of 66 records.
The pinned decoder reports 61 records with a decoded peak/target ratio from 1.0×
through 2.0×, versus 10 under the old multiplier. The raw fields and unrounded
calculations are preserved in the JSON artifact.

## Corrected grouped mode map

Values below are rounded to one decimal Mbps. Rows group records by resolution,
profile, level, target, and decoded peak; the JSON artifact is the exact per-record
reference.

| Resolution | Profile ID | Level ID | Target Mbps | Peak Mbps | Records |
|---|---:|---:|---:|---:|---:|
| 3840×2160 | 100 | 5.1 | 97.0 | 100.0 | 6 |
| 3840×2160 | 100 | 5.1 | 57.0 | 60.0 | 6 |
| 1920×1080 | 100 | 5.1 | 97.0 | 100.0 | 2 |
| 1920×1080 | 100 | 5.1 | 57.0 | 60.0 | 2 |
| 1920×1080 | 100 | 4.2 | 50.0 | 60.0 | 4 |
| 1920×1080 | 100 | 4.1 | 50.0 | 60.0 | 3 |
| 1920×1080 | 122 | 4.2 | 47.0 | 50.0 | 4 |
| 1920×1080 | 122 | 4.1 | 47.0 | 50.0 | 3 |
| 1920×1080 | 100 | 4.1 | 39.5 | 40.0 | 1 |
| 1920×1080 | 122 | 4.2 | 33.0 | 35.0 | 2 |
| 1920×1080 | 122 | 4.1 | 33.0 | 35.0 | 3 |
| 1920×1080 | 100 | 4.1 | 24.5 | 26.0 | 5 |
| 1920×1080 | 100 | 4.2 | 24.5 | 26.0 | 2 |
| 1920×1080 | 100 | 4.1 | 20.5 | 26.0 | 1 |
| 1920×1080 | 100 | 4.0 | 15.5 | 16.0 | 4 |
| 1920×1080 | 100 | 4.0 | 12.0 | 12.8 | 1 |
| 1920×1080 | 122 | 4.1 | 3.0 | 25.0 | 3 |
| 1920×540 | 122 | 4.1 | 47.0 | 50.0 | 2 |
| 1920×540 | 122 | 4.1 | 33.0 | 35.0 | 2 |
| 1920×540 | 122 | 4.1 | 3.0 | 25.0 | 2 |
| 1280×720 | 100 | 5.1 | 97.0 | 100.0 | 2 |
| 1280×720 | 100 | 5.1 | 57.0 | 60.0 | 2 |
| 1280×720 | 100 | 4.2 | 50.0 | 60.0 | 2 |
| 1280×720 | 122 | 4.1 | 47.0 | 50.0 | 2 |

Example: record VA `0x63e34054` has target raw `0x00172068` (96.999936 Mbps),
peak raw `0x00002fae`, `cpb1=7` (99.991552 Mbps), and raw `+0x48 = 0x00031974`.
Record VA `0x63e3411c` has target raw `0x000d9700` (57 Mbps), peak raw
`0x00003937`, `cpb1=6` (59.994112 Mbps). These are the corrected values; the
former 120 Mbps peak for the second row came from the stale fixed multiplier.

## Pro 422 cross-check and limits

The local `pack/src/pro_422_bitrate/pro_422_bitrate.c` writes fixed byte blocks
that are covered by its FW 4.04 Unicorn test. This table correction does not prove
those blocks wrong: the patch changes multiple fields, including `cpb1`, and the
existing test checks exact stock and target bytes. Do not alter it based only on
the stock decoder correction.

There is a **real configuration discrepancy** with the private repository's
experimental `Pro422Advanced.mod`. The local pack's Pro 422 Bitrate source targets
150M for 4K 24p/30p (`46c32300`) while Pro422Advanced's default table selects 200M
(`08af2f00`); the HD 24p/30p/60p 194M and HD120 200M byte choices match. The
advanced source says its defaults reproduce production Pro 422 behavior, but that
claim does not match the local pack source. Its 200M option has separate camera
measurements recorded in the private repo. This is a build/default disagreement,
not evidence of an arithmetic bug in either raw value. Keep the local camera-tested
patch unchanged; never stage both modules because they write overlapping rows.
The private artifact checked here is
`ref_repos/a7iii-mods-private/components/experimental/Pro422Advanced.mod`, SHA-256
`39aac775fcbbf110e140d17d847c618701a6f788ecfaac84419d8cec0fcab05b`.

## Conclusions and open limit

- The table contains native High 4:2:2 (`profile_idc=122`) rows. The profile byte
  is independent of the bitrate scaling fields.
- This table alone does not establish a safe new HD bitrate or a hardware limit.
  The 50 Mbps rows decode to 60 Mbps peak at stock `cpb1=6`; changing target alone
  would exceed that decoded peak. Any future HD boost needs an independently
  justified target/peak/CPB combination and separate validation.
- The raw word at `+0x48` remains unscaled and semantically unresolved.
