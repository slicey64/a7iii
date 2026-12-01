# perframe — saic_fix + force the per-frame AIC writers to uncompressed (mode 6)

RAM-only, 26 blocks. Built + offline-verified on macOS 2026-12-01. **Never run on the camera yet.**

| file | sha256 |
|---|---|
| `libJit_perframe_apply.so` (6568 B)   | `340972dab31ab1bfe1c6fdc82ca83bea0b39920d2d6d52b6225cefef7b0d10a0` |
| `libJit_perframe_putback.so` (6572 B) | `caa6e798b2598640474dba02bff89cfdd77fea638c8b17369d842ff247f6f7fa` |

## Why (the whole chain)

hd_comp0 makes the buffer + producer uncompressed and sets the encoder AIC units to mode 6
**once** (at SyncResMgr::Get). But two **per-frame** AIC config writers re-stamp **mode 4**
(AIC-tiled) onto the encoder units (0x52-0x57 / 0x78-0x7d) on **every buffer**:

- `FUN_63957D50` (ports 0,1,0xb,3,4,0x11,0xa,0x10)
- `FUN_63957FCC` (ports 7,1,0xb,3,4,0x11,0xa,0x10,6)

Their write lands whenever the movie producer owns the AIC port (a runtime ownership table
at ~0x641EF4F4) — which it does during recording. So mode 4 wins, the encoder reads linear
uncompressed data as 64-wide AIC tiles, and you get the 64-pixel green stripes
(C0163/C0164/C0165). This also explains the body/timing dependence and why the kit says
"apply right before recording".

## What this patch changes

Only the **mode constant 4 -> 6** in those two writers, exploiting the stock r3 reuse so
fmt=7, stride, every cfg zero-store, and the register passed to FUN_63cc94f4 stay
byte-identical to stock:

| site | stock | patched | effect |
|---|---|---|---|
| `0x63957D66` | `04 23` (movs r3,#4) | `06 23` (movs r3,#6) | A mode 6 |
| `0x63957D70` | `03 33` (adds r3,#3) | `07 23` (movs r3,#7) | keeps fmt=7 & r3=7 at the bl |
| `0x63957FE2` | `04 23` (movs r3,#4) | `06 23` (movs r3,#6) | B mode 6 |
| `0x63957FEC` | `04 3b` (subs r3,#4) | `06 3b` (subs r3,#6) | keeps zero-stores & r3=0 at the bl |

Unconditional mode 6 — fine under the apply -> record -> putback model (only live during the
uncompressed session). The 22 saic_fix blocks (incl. the err:0x04 fix and the 10-bit avc422
row) are unchanged.

## Run (camera, 1080p 24p/25p/30p 50M)

```
./run_perframe.sh apply --dry-run      # offline, sends nothing
./run_perframe.sh apply                # sudo; camera in service mode (USB = Mass Storage)
# unplug USB, switch to Movie, record a few seconds 1080p 50M, then:
./run_perframe.sh putback
```
Drop the clip on the Desktop for analysis. Do **not** stack on hd_comp0/saic_fix/d422 (put
those back or pull the battery first — apply refuses if any block isn't at its stock bytes).

## How to read the result

- **Clean picture** -> the per-frame writers were the stomp; theory confirmed.
- **Still 64px stripes** -> either the Free path (`FUN_6393018c`, mode 7) is overriding, or
  the per-frame writes aren't the last owner. Next step is a record-time / immediately-post-stop
  AIC port-register dump of units 0x52-0x57/0x78-0x7d (reviewer's m3port_dump) to see the last
  writer per unit. (See `~/a7iii/re/REVIEW_of_deepseek_2026-12-01.md`.)

## Offline verification

```
python -I -B verify_perframe.py <av-cam.bin> <kit>/K2_open_gate/helper
```
ALL PASS 2026-12-01: 26 blocks, all ROM stock bytes match firmware; the 4 per-frame edits are
exactly mode 4->6 (fmt/stride/zero-stores/bl-register preserved); apply changes exactly 61
bytes; row 12 still profile 122 / chroma 2 / BitDepth 1; 2nd apply no-op; putback restores
every byte; refuses to stack; per-write rollback; binaries import nothing, no FP/SIMD. Build
is reproducible (zig 0.13.0, byte-identical rebuild).

## Build

```
pip install 'ziglang==0.13.0'
M3OG_ZIG_PY=/path/to/that/python ./build.sh
```
