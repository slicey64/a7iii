# e19 H and height helper levels

These are built helper levels for the operator's next camera run. There is no camera result yet.
Nothing here was flashed, and this work did not contact a camera.

## Design review

**[Inferred]** I found neither experiment misdesigned. Level 70 changes only e19 H by one count and reads the
live H word at `sgc1_param +0x38`; it is the smallest direct liveness check. Level 72 tests height
only after that probe has been undone, and raises V with height so the added lines have frame
time. The pair cannot demonstrate a taller encoded frame; that is outside what these writes can
test.

**[Inferred]** `3911` is the selected V target. It scales 3300 by the height ratio 1332/1124,
giving a matched line-time budget and 20.230 fps at H=455. It is below the stock V maximum of
4500. The level tests height liveness; it does not try to preserve 23.976 fps. **[Proven-from-firmware]**
Stock row 16 (mode ID 68) already has the same 2000 width and 1332 height, so this is a
height-only change and does not need a width write.

## What each level changes

| Level / step | Exact change | Undo |
|---|---|---|
| 70 `ve19h` | e19 w2/H at `0x642008f0`: 455 → 456. One 32-bit word. | 71 `ve19h_off` restores 455. |
| 71 `ve19h_off` | e19 w2/H at `0x642008f0`: 456 → 455. One 32-bit word. | — |
| 72 `ve19ht` | e19 w3/V at `0x642008f4`: 3300 → 3911, and w20/height at `0x64200938`: 1124 → 1332. Two 32-bit words. | 73 `ve19ht_off` restores both. |
| 73 `ve19ht_off` | e19 w20/height: 1332 → 1124, and w3/V: 3911 → 3300. Two 32-bit words. | — |

No level writes e19 width (w12 at `0x64200918`), e22, e25, `rt_t18`, `rt_t40`, the VTOTAL-bias
object, or any encoder/readout geometry assertion. For levels 72/73 the helper writes V before
raising height, and lowers height before V on undo, so each intermediate table state has enough V
for its height.

## Interlocks and failure handling

Every level checks all of these before it writes:

- e19 must be the exact state for that direction. ON requires `(H455, V3300, 2000x1124)`; OFF
  requires the pair's written state. Other e19 values are refused. If the requested target is
  already present, the helper reports `NOTHING TO DO` without writing.
- e22 must be stock `(H455, V3300, 1920x1080)`.
- e25 must be stock `(H455, V3300, 3840x2160)`, including height 2160.
- `rt_t18` and `rt_t40` row 25 must each hold stock c8/c12/c13 values `3299/3300/3300`.
- All eight VTOTAL-bias bytes must be zero.
- Level 72 (and its undo) explicitly refuses if e19 H is 456, explaining that `ve19h_off` must run
  first.

Each changed 32-bit word is read back. If a write or its verification fails, the helper attempts
to restore the original word or words and reports whether each restore was verified. A refusal
or failed write does not count as an experiment result.

## Pinned builds

Built from `m3og.c` using the documented Zig 0.13.0 / ARM toolchain. The sandbox's default Zig
cache was read-only, so the successful build redirected Zig caches to `/tmp` while keeping the
documented Python and build script:

```sh
cd windows/tools/camera_tests/K2_open_gate/helper
ZIG_GLOBAL_CACHE_DIR=/tmp/a7iii-zig-global ZIG_LOCAL_CACHE_DIR=/tmp/a7iii-zig-local \
  ZIG_PYTHON=/home/brennan/.venv-a7iii/bin/python3 bash build_m3og.sh
```

| Level | Library | SHA-256 |
|---|---|---|
| 70 | `libJit_m3og_ve19h.so` | `a6e4bb0769acabe8cdd162029cf1b57dd52647f4a2cac9839b0bf0343482017d` |
| 71 | `libJit_m3og_ve19h_off.so` | `378db6db0526749568e2de1a398fce927df2b819871fa18c56d53a0af7f279c8` |
| 72 | `libJit_m3og_ve19ht.so` | `b111be8903b9e8120176fd26c211caeffab2919ed41b9cedf375db87c7c9cb3a` |
| 73 | `libJit_m3og_ve19ht_off.so` | `6e9f687fffe51f357be47303f85da43a195aff1565ab8b7cbdae37863e62e3fd` |

## Operator run order

Run these in one power-on. Do not restart between a patch, its recording cycle, and its dump.
Record short clips in each mode in the stated order. Save each dump session directory so the
comparisons use explicit before/after sessions rather than a stock default.

1. Take the stock baseline and verify the printed interlocks:

   ```sh
   ./linux/vtotal_bias_stage2.sh --baseline --firmware-shown 4.04
   ./linux/vtotal_bias_stage2.sh --ve19h-dry --firmware-shown 4.04
   ```

2. Run the H-only probe, cycle, dump, and compare:

   ```sh
   ./linux/vtotal_bias_stage2.sh --ve19h --firmware-shown 4.04
   # Record 4K 24p -> HD 120p -> 4K 24p, a short clip in each, without restarting.
   ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
   python3 -I -B linux/diff_dump.py <baseline-session> <ve19h-session>
   ```

3. Undo H, cycle again, dump, and verify the reversal before starting level 72:

   ```sh
   ./linux/vtotal_bias_stage2.sh --ve19h-off --firmware-shown 4.04
   # Repeat 4K 24p -> HD 120p -> 4K 24p, a short clip in each, without restarting.
   ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
   python3 -I -B linux/diff_dump.py <ve19h-session> <ve19h-off-session>
   ```

4. Run the height/V pair, cycle, dump, and compare against the post-undo state:

   ```sh
   ./linux/vtotal_bias_stage2.sh --ve19ht-dry --firmware-shown 4.04
   ./linux/vtotal_bias_stage2.sh --ve19ht --firmware-shown 4.04
   # Record 4K 24p -> HD 120p -> 4K 24p, a short clip in each, without restarting.
   ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
   python3 -I -B linux/diff_dump.py <ve19h-off-session> <ve19ht-session>
   ```

5. Undo both words, repeat the mode cycle, dump, and verify restoration:

   ```sh
   ./linux/vtotal_bias_stage2.sh --ve19ht-off --firmware-shown 4.04
   # Repeat 4K 24p -> HD 120p -> 4K 24p, a short clip in each, without restarting.
   ./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
   python3 -I -B linux/diff_dump.py <ve19ht-session> <ve19ht-off-session>
   ```

If a dump stalls, salvage that session with `python3 -I -B linux/extract_result.py <session-dir>`
before diffing. Confirm the session actually contains the expected patched/restored e19 values.
The `enc_state_yc` range has a known volatile buffer pointer at `+0x58`; follow `diff_dump.py`'s
volatile-range reporting and compare matching sessions, not a stock baseline by default.

## Reading the result

- **H pair:** after the required mode cycle, compare e19 w2 with `sgc1_param +0x38`. If the table
  reads 456 and the live H also reads 456, then returns to 455 after level 71 and its cycle, e19 H
  is live on this path. **[Inferred]** This only establishes liveness at a one-count change. It
  does not test the open-gate H target 384.
- **H null:** if e19 w2 reads 456 but the live H remains 455 after a confirmed cycle, the dump
  shows no H propagation in that run. Verify the cycle and dump before interpreting a null.
  **[Inferred]** Even a clean null does not establish whether another mode or staging path uses H.
- **Height pair:** verify e19 remains `(H455, V3911, 2000x1332)` after the cycle, then inspect the
  before/after dump for downstream readout geometry changes. A corresponding live geometry change
  is evidence that e19 height is live. **[Inferred]** A table change alone proves only that the
  helper write landed. No downstream change in a confirmed cycle means this run did not observe
  e19 height propagation; it does not prove that a taller recording is achievable or impossible.
- **Undo:** level 71 must return H to 455; level 73 must return V/height to 3300/1124. The dump
  after the undo cycle should agree with its pre-probe state for those e19 fields.

## Evidence and limits

- **[Proven-from-firmware]** `rt_t14` is 47 entries of stride `0x78`; the supplied e19 fields are
  w2/H at `0x642008f0`, w3/V at `0x642008f4`, w12/width at `0x64200918`, and w20/height at
  `0x64200938`. The selector and consumer traces locate the firmware source tables and their
  builders.
- **[Proven-from-firmware]** The staging block's offsets `+0x38/+0x3c` are copied intact to
  `sgc1_param +0x38/+0x3c`. The trace does not prove that staging H is loaded from e19 w2, nor that
  staging height is loaded from e19 w20. These levels measure those open links on the camera.
- **[Proven-from-firmware]** `avc_row4` height at `0x63e341ea` and `create_ch_23976` height at
  `0x63e38a92` are independent baked ROM constants, both u16 2160. The source geometry words in
  `rt_t14` are u32. These helper writes cannot change those assertions.
- **[Inferred]** No result from these levels can promise a taller recording. They do not change the
  other output-geometry assertions, verify the encoded file dimensions, or test H=384. A positive
  height-liveness result would identify another live field to investigate, not finish the recording
  path.

Wave 53 and Wave 56 are the prior camera evidence for the isolated V lever and e19 timing-row
selection; the earlier selector, consumer, and staging traces are in
[`SELECTOR_TRACE.md`](SELECTOR_TRACE.md), [`CONSUMER_TRACE.md`](CONSUMER_TRACE.md), and
[`STAGING_TRACE.md`](STAGING_TRACE.md). The summary of the one-row result is in
[`FINDINGS.md`](FINDINGS.md), Wave 56.
