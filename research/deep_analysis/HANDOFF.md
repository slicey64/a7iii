# Handoff — Sony A7 III "open gate", as of 2026-12-07 18:10Z

HEAD when written: `4cfb77d` (Wave 55). Branch `deep-analysis`. All gates green.

---

## 0. READ THIS FIRST: the camera is armed and waiting

At `180524Z` the `--vheight` run **wrote successfully** and the write is **live in the camera's
RAM right now**. The helper read both words back:

```
e25 before: H=0x1c7 V=0x0ce4 W=0xf00 Ht=0x870      (455, 3300, 3840, 2160)
e25 after : H=0x1c7 V=0x0e24 W=0xf00 Ht=0xa00      (455, 3620, 3840, 2560)
drive after: H0x1c7 V0x0ce4                        (not yet latched -- expected)
DONE: 0x00000008 bytes written in 0x00000002 runs, each read back
```

The run **reported "stopped"** only because the USB transfer of the *answer* stalled at 28353 of
32449 bytes. **This is not a failure.** The answer's last line, `== done, bytes before this line:
0x00007eb2`, is present in `partial_answer.txt`, so the helper ran to completion; the hole is
mid-file. See §6 on `extract_result.py`.

**So the next action needs no write.** If the camera has NOT been powered off since `180524Z`:

1. Have the operator cycle **4K 24p → HD 120p → 4K 24p**, recording a clip in each.
2. `./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04`
3. `./linux/vtotal_bias_stage2.sh --diff`

If the camera HAS been powered off, the table was rebuilt (see §5) and `--vheight` must be re-run
first, then the cycle, **in the same power-on**.

---

## 1. The goal

Make the A7 III record a taller frame than its stock 3840x2160 — "open gate". All work is in the
camera's **RAM only**, via a service-mode helper library. **Nothing is ever flashed.**

## 2. Where the chain stands

The sensor drive's frame geometry comes from **one table**, and we can move it:

```
rt_t14 entry 25 w3 (V)  ->  sgc1_param +0x3c  ->  the sensor drive      PROVEN (Wave 51)
```

`rt_t14` @ `0x64200000`, 47 entries x `0x78`. Entry layout (Wave 52, `wave52.py`):

| word | offset | meaning |
|---|---|---|
| w0 | +0x00 | mode id |
| w2 | +0x08 | H (HMAX) |
| w3 | +0x0c | **V (VTOTAL)** |
| w12 | +0x30 | width |
| w20 | +0x50 | **height** |

Pixel clock is exactly **36.000 MHz**; frame time = H x V / clock.

Entries that matter:

| entry | H | V | geometry | fps | note |
|---|---|---|---|---|---|
| e19 | 455 | 3300 | 2000x1124 | 23.98 | shares e25's timing, NOT its geometry |
| e22 | 455 | 3300 | 1920x1080 | 23.98 | same |
| e24 | 455 | 2640 | 3840x2160 | 29.97 | 4K 30p — 1.222 line-times/line, the tightest known |
| **e25** | 455 | 3300 | 3840x2160 | 23.98 | **4K 24p, the one we write** |
| e28 | 525 | 2860 | 6000x3376 | 23.98 | full sensor at 24p already exists — see §4 |

## 3. What is proven (each with a gated selftest)

- **Wave 51** (`wave51.py`, 22 gates): writing `rt_t14` V moved the hardware. V 3300 → 3620,
  frame 41.708 → 45.753 ms, pixel clock unchanged at 36.000 MHz, `lost sync seen: no`.
- **Wave 53** (`wave53.py`, 15 gates): **that lever is isolated.** All 23 encoder/readout ranges
  byte-identical. The chain is exactly three links. **So more frame time buys no more picture.**
- **Wave 53**: the height is **independent** of V — e24 and e25 share height 2160 with different
  V. The height must be written separately.
- **Wave 50** (`wave50.py`, 31 gates): `rt_t18`/`rt_t40` row 25 are **not causal**, shown both
  ways: writing them does nothing; the hardware moves without them.
- **Wave 50/55**: **the drive copies the table at a mode change, not continuously.** This is why
  every write needs the 4K → 120p → 4K cycle before it shows up.
- **Wave 55** (`wave55.py`, 21 gates): **two persistence classes.** A `.bss` write survives a
  restart; a **table** write does not, because the installer rebuilds `rt_t18`/`rt_t40`/`rt_t14`
  at boot.

## 4. What is open

1. **Is `rt_t14` e25 w20 (height) live?** THE CURRENT EXPERIMENT. Awaiting only a mode cycle.
   - **Do not expect a taller recording.** `3840x2160` is asserted in at least six other places
     this does not write (`enc_state_yc` x3, `yc_mode_table`, `avc_row4`, `create_ch_23976`).
     Expect readout and encoder to disagree. **The question is liveness only.**
   - Read: does anything reflect **2560**? Check `dfe_img0`/`dfe_img1`, `size_rt_ntsc`,
     `sgc1_param`'s untouched fields. Wave 53 proved a V change alone moves **nothing** in 23
     ranges, so **any** downstream movement is attributable to the height.
2. **Is e25 actually the live entry?** Wave 51 wrote e19, e22 **and** e25 (all share 455x3300),
   so its attribution was never airtight. This run writes **e25 alone** — so the same cycle
   settles it. **If the drive reaches 3620, e25 is confirmed. If it stays 3300 after a genuine
   cycle, the live entry is e19 or e22 and Wave 51 needs correcting.**
3. **How far can V go?** Cheap and safe; bounds what a height change costs in frame time. Nobody
   has found the edge. Widen `--vheight`/`--vrow14` to take a target.
4. **e28 is a 6000x3376 readout at 23.98 fps that already exists** (H525 x V2860 = 1,501,500
   clocks, identical to e25's 455 x 3300). Pointing the 4K 24p path at e28's geometry may be a
   better route than growing e25. Unexplored. `w0` is a mode id (77 for e25, 31 for e28) —
   what selects an entry is not yet known and is worth tracing.
5. `rt_t18`'s real role: it feeds `sgc1_param +0xa8`/`+0xfc` row copies that are **stale**.

## 5. Pitfalls that have each cost a run

- **A restart rebuilds the tables.** The installer (`0x637b2dc0`, `movs r1,#0x2f` = 47 entries)
  re-runs at boot. A table write before a restart is **silently gone**. `--diff` now prints
  whether the uptime fell between two dumps; use it. `.bss` writes (the bias halfword) survive.
- **A write does nothing until a mode change.** Write, cycle, dump — all in **one power-on**.
- **`--diff` defaults to comparing against stock,** which is the wrong baseline for most
  questions. Pass two sessions explicitly:
  `python3 -I -B linux/diff_dump.py <before_dir> <after_dir>`
- **`enc_state_yc` is not stock-comparable.** It is all-zero in the three dumps taken before the
  camera ever configured an encoder (stock is one of them) and differs by ~38 bytes in the ten
  taken after, *regardless of any write*. Its `+0x58` word is a **buffer pointer**. `diff_dump.py`
  now reports it separately with the reason.
- **Confirm a mode change actually happened** before concluding anything from a null. Two runs
  were wasted on this. `--diff` prints the encoder configuration from each transcript.
- **Do not use `pkill -f`** — it has killed this shell's own ancestor (exit 144). Use
  `until ! pgrep -f ...; do sleep 5; done`. Foreground `sleep N; cmd` is blocked by the harness.
- **Gate discipline.** Four separate gates have failed by asserting *"in EVERY session"* about a
  quantity a later experiment deliberately changed. **State which sessions a claim is about**, and
  make the exception its own gate — it is usually the more interesting finding. Never "fix" a
  failing gate by weakening it to match; find out what is true and assert that.

## 6. Tools

```sh
export FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin
```

- Python needing `pmca`/`Crypto`/`elftools`: **`/home/brennan/.venv-a7iii/bin/python3`**
  (plain `python3 -I` lacks them). Needed by `wave49`, `wave50`, `wave54`, `m3og.py --selftest`.
- Run every gate before committing:
  ```sh
  for w in 40 45 47 48 51 52 53 55; do python3 -I -B research/deep_analysis/scripts/wave$w.py selftest; done
  for w in 49 50 54; do /home/brennan/.venv-a7iii/bin/python3 -B research/deep_analysis/scripts/wave$w.py selftest; done
  for t in rt_table diff_dump extract_result; do python3 -I -B linux/$t.py --selftest; done
  /home/brennan/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py --selftest
  ```
- **Salvage a stalled run**: `python3 -I -B linux/extract_result.py <session_dir>` turns
  `partial_answer.txt` into the kit's `mem_*.bin` files, dropping ranges the hole touched. A
  stalled run is usually still fully usable — one such run produced the best dump of the day.
- Building helper libraries (zig 0.13.0, `arm-linux-gnueabi`, cortex-a5, no FP/SIMD, one
  65,520-byte packet):
  `cd windows/tools/camera_tests/K2_open_gate/helper && ZIG_PYTHON=/home/brennan/.venv-a7iii/bin/python3 bash build_m3og.sh`
  Then **re-pin the new hashes** in `m3og.py`'s `STEPS` and add a simulator branch for each new
  level, or `--selftest` fails.

**LEVEL map** (`m3og.c`): 1 dump, 11 test1, 21-30 test2-11, 31 putback, 41 norestart, 42 nocheck,
43 dfelog, 44 vtbias, 45 vtbias_off, 46 vrow, 47 vrow_off, 48 vrow14, 49 vrow14_off,
**51-63 test12-test24** (so 50/51 were NOT free), **64 vheight, 65 vheight_off**.

## 7. Working rhythm

**One commit per wave**, containing: a long explanatory commit message, a new `### Wave NN`
section in `research/deep_analysis/FINDINGS.md`, and a gated `research/deep_analysis/scripts/
waveNN.py` with a `selftest` subcommand. Gates assert things that are **true and provable from the
firmware or the dumps** — negative and disconfirming results are recorded as carefully as positive
ones (Waves 50 and 55 are both largely negative and both valuable). Record what was *wrong* as
well as what was right; several waves' most useful content is a corrected mistake.
