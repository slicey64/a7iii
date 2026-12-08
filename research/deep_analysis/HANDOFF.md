# Handoff — Sony A7 III "open gate", updated 2026-12-08 03:10Z

Base HEAD: `ab81904` (Wave 55). Branch `deep-analysis`; the changes listed in §8 are uncommitted.

**Read §7a before picking up any task.** It sets which agent does what, and it
is binding: firmware disassembly goes to codex, analysis stays with Claude.

---

## 0. Step 0 of the hooking route is complete — both read-only questions answered

The operator ran the six read-only coverage levels plus `--context` in one
power-on (terminal in `latest-term-output.txt`; sessions `M3K2_20261208T0253..`
through `..0259..`). Two findings came back, both gated and in `FINDINGS.md`:

- **Wave 58 — the accessor's object is located and confirmed.** The 176-byte
  `--context` read of `0x641fec38` resolved the runtime object the `rt_t14` row
  accessor reads from. Four pre-registered predictions held from the raw bytes:
  `+0x04 = 47` (bound), `+0x14 = 0x64200000` (`rt_t14`), `+0x18 = 0x641fece8`
  (`rt_t18`), `+0x40 = 0x641ff674` (`rt_t40`); and `+0x00 = 0x646bb248` is
  vtable A, whose slot 6 (`0x646bb260`) is the accessor `0x637b4921`. **So the
  hook point is a single 4-byte vtable word, not a code trampoline.** The object
  also indexes the whole table family, including the two `rt_t14` source tables
  (`+0x38 = 0x63e20f58`, `+0x34 = 0x63e21840`). Verified against `av-cam.bin`
  (BSS in the image, installer-filled). `scripts/wave58.py`, 18 gates.
  *Still open:* that a call reaches this slot on the sensor-drive path. The
  structure is proven; a live call through it is not.

- **Wave 59 — the LIRO tail reads as free.** All of `[0x6481b300, 0x648c5ffd)`
  (699,645 bytes, incl. the pack's SHM `0x64860000` and code `0x64864000`
  windows) is a decayed `0xAA` poison fill: ~57% exactly `0xAA`, ~98% within two
  bit-flips, 3 stray in-image-pointer-like words in 174,911 (all `0xaa`-garbage,
  none adjacent). No code, no pointers, no structure; the pack is not resident.
  `scripts/wave59.py`, 42 gates. **Stability now resolved:** the operator
  restarted the camera and re-dumped SHM/code (`031804Z`/`031830Z`); the windows
  stay free poison across the restart (~5% byte flicker, all 0xAA-family, longest
  changed run 3 bytes, no new pointer). So it is free but **not byte-stable** and
  **not zero** — a write here must be read back, which the helper already does.

**Current next actions, in order:**
1. ~~Stability re-dump~~ **DONE** (`031804Z`/`031830Z`, across a restart; Wave 59):
   the window stays free poison, not byte-stable — write-then-read-back-verify.
   **Step 0 is now fully closed.**
2. ~~Tie the vtable slot to the sensor path (codex, static)~~ **DONE — and it is
   the wrong consumer.** Codex traced it, Claude verified every fact against
   `av-cam.bin` (`VTABLE_SLOT_TRACE.md`, +gates 47–50 in
   `trace_rt_t14_selector.py`). The slot-6 dispatch through `0x646bb260` is
   **real** (`FUN_637b5268`, three `blx [vptr+0x18]` on the `0x641fec38` object,
   verified), but the only code statically shown to take it is the IMX410
   **gain/geometry helper**, which reads rows **41/44/29** by mode-ID, never
   e19's **row 19**. The mode setter (`0x637b418c`) and mode-apply (`0x637b3a2c`)
   dispatch other slots (`+0xf4`/`+0x1c`/`+0x14`), not slot 6. Two caveats stand:
   the negative is bounded (anchored call graph), and the slot word is **image
   data, not BSS** — a boot rebuild restores it, so runtime writability and
   persistence are unestablished. **So redirecting `0x646bb260` hooks gain reads,
   not the timing row.** It is not the drive hook.
3. **DONE 2026-12-08 — the A → B → C chain ran and all three stages are
   verified.** Results in `STAGE_VERIFICATION.md`; read that before acting on
   any of the three reports. Headlines:
   - **A found a second slot-6 consumer**, overturning `VTABLE_SLOT_TRACE.md`'s
     negative: `FUN_63ced432` (`imx410_copy_param_block`) dispatches the slot at
     `0x63ced4d0` after a mode-ID lookup and **can select row 19** (`ID_LIST[19]
     = 7`). Verified byte-exact here.
   - **Wave 60 (ours, while verifying A):** that function builds ONE block from
     SEVEN context tables at ONE index, ending at `+0x142` against
     `sgc1_param`'s `0x144` publish, and reads back `[r5+0x3c]`/`[r5+0x38]` —
     the live V and H. Three offsets testable, all agree at row 19, two
     uniquely. So it is **very likely the staging producer** `STAGING_TRACE.md`
     left unidentified — `[Inferred, strongly]`, not proven.
     `scripts/wave60.py`, 31 gates.
   - **B corrected us.** `HOOK_POINTS.md`'s "`[sp]` retains the incoming fifth
     argument" is **wrong**: the prologue is `push {r3,r4,r5,lr}`, so `[sp]` is
     saved `r3`. Fix that line before anyone builds on it.
   - **C built the logger** (level 86 `hook`/`hook_off`): a **data-pointer
     redirect** of `0x646bb260` to a 396-byte interposer at `0x648672e0` with a
     1808-byte SHM ring at `0x64860000` — no displaced bytes, no branch-range
     requirement. Hashes pinned and matching; undo shipped; Unicorn harness
     15 gates. Everything `[Emulated]`/`[Inferred]`: **no camera result.**
   - **The hook must record `lr`.** Slot `+0x18` has two consumers and `r2 = 0`
     at all four call sites, so the selector cannot tell them apart. C found
     this itself and records raw Thumb LR (`0x63ced4d3` producer vs
     `0x637b52ef`/`52ff`/`530f` gain helper).

   **Still open, and only a camera run closes them:** that `FUN_63ced432`
   executes on the 4K24 drive path; that its output becomes the `sgc1_param`
   staging block; and that `0x646bb260` is writable and persistent at runtime
   (it is image data, so a boot rebuild restores it).

4. **The chain itself, for reuse — it ran in the order A → B → C**, as one
   chained codex handoff. The hook route needs a redirect
   point on the path that actually reads e19's row for the drive, and the three
   candidates are now three briefs:
   - **A** — `briefs/a_row19_direct_callers.md` → `ROW19_CALLER_TRACE.md`.
     Who direct-calls the accessor `FUN_637b4920` with index 19, outside the
     gain helper's selector; **and resolve the slots the mode path does
     dispatch** (`+0x14`/`+0x1c` on `0x637b3a2c`, `+0xf4` on `0x637b418c`) —
     the mode path touches this object, just not through slot 6, so that is the
     likeliest place the answer sits. Also: who fills the staging block
     (`param_1[2] + 0x160`) with row 19's bytes.
   - **B** — `briefs/b_sgc1_copy_call_trampoline.md` → `SGC1_TRAMPOLINE_TRACE.md`.
     Specifies the copy-call window `[0x638e482e, 0x638e4832)` to install-grade
     and ends with a `## Specification for stage C` section: the register and
     stack contract, the firing pattern and therefore the scratch-record shape,
     and any condition under which C should refuse to build. It is allowed to
     conclude *do not hook here*.
   - **C** — `briefs/c_logging_hook_step2.md` → `LOGGING_HOOK_DESIGN.md`.
     HOOK_PLAN **Steps 1 + 2**: the Unicorn harness over real `av-cam.bin`
     bytes (Step 1 is still unbuilt and gates Step 2), then the read-only
     logging hook, its undo, and its new helper levels. Targets whatever A
     names, builds to B's spec, and falls back to `0x638e482e`.

   Run with `scripts/codex_chain.sh` (see §7a). Each stage reads the previous
   stages' reports, so the chain hard-stops on failure.

   **Why B before C** (the order was A → C → B for a few hours on 2026-12-08;
   recorded so nobody swaps it back): C already contains its own build review —
   HOOK_PLAN Step 1's harness runs the stock window as a control and asserts the
   hooked path matches — so B-as-audit-of-C duplicated the harness, while
   B-as-spec-before-C duplicates nothing. Two of B's answers are design inputs
   to C (the firing pattern decides one scratch slot vs a ring; the register
   contract is what the trampoline must preserve). And B may conclude the window
   should not be the first injection point at all: before C that saves C's whole
   stage, after C we have built something we then should not install. B-first can
   save C; C-first saves nothing. **This holds only while `0x638e482e` is C's
   likely target** — if A finds a better point, B is specifying a window C is not
   using, B becomes an independent second candidate, and the B/C order stops
   mattering. So decide at A.

   **The verification caveat:** an unattended chain runs B and C before Claude
   has verified A — which §7a's "verify, do not relay" otherwise forbids. The
   briefs compensate by telling each stage to treat the previous reports as
   `[Unverified-prior-stage]` and re-derive anything load-bearing from
   `av-cam.bin`. That is a mitigation, not a substitute: `--pause` stops after
   each stage for a real verification pass, and is the right mode after A, since
   the decision above is made there. Nothing from any stage is a finding until
   verified here, and no stage authorises camera action.
5. The e19 reversal in §0b below is still a valid parallel diagnostic if
   the operator prefers to keep probing the timing row; it is independent of the
   hook route.

The Step-0 baseline dump `M3K2_20261208T025306Z_dump` is **not clean stock**:
`rt_t14` e22 V reads 3620 (residual `--ve22`); everything else, incl. the live
drive, is stock. Clear it with `--ve22-off` before using that dump as a baseline.

---

## 0b. Latest timing-row test (parallel track): e19 moved the live drive; confirm by undo

The previous e25-only control remains the key negative result: `182648Z_dump` was stock,
`--vheight` completed at `182716Z`, and the operator confirmed the 4K → 120p → 4K clip cycle before
`182816Z_dump`. After salvage, e25 still read V=3620/height=2560, e19/e22 were stock, but
`sgc1_param` remained H455×V3300. No downstream range reflected 2560. e25's patch was no longer
present in the later `190556Z_dump` (e25 was back to stock there); the later dump has no klog with
timestamps, so it does not show when or why the table returned to stock.

The latest e19 sequence supplied by the operator:

| Session | Action | Result |
|---|---|---|
| `190556Z_dump` | `--baseline` | e19/e22/e25 stock; drive H455×V3300; VTOTAL-bias halfword 320. The result stalled at 349368/352440 bytes and was salvaged. |
| `190703Z_ve19` | first `--ve19` | refused before writing because the eight bias bytes were not all zero. |
| `190733Z_vtbias_off` | `--off` | completed; wrote 2 bytes and read back. |
| `190754Z_ve19` | retry | stopped before camera access because no Sony USB device was present; no write. |
| `190819Z_ve19` | `--ve19` | completed; wrote one 32-bit word (4 bytes) and read it back. |
| `190926Z_dump` | `--after` | stalled at 353419/353931 bytes. Salvage recovered the ranges except `reglist` (only 5282/5496 bytes arrived). |

`python3 -I -B linux/diff_dump.py` was run on `190556Z_dump` → `190926Z_dump`. It found:

- `rt_t14` changed only at `+0x8f4/+0x8f5`, e19's V word: 3300 → 3620. Decoding the rows gives
  e19 `(H455,V3620,2000x1124)`, e22 `(H455,V3300,1920x1080)`, and e25 `(H455,V3300,3840x2160)`.
- `sgc1_param +0x3c`, the live drive V, changed 3300 → 3620; H stayed 455. The dump's `rt_t18`
  and `rt_t40` tables did not change.
- The bias halfword also changed 320 → 0 between these sessions. Therefore this before/after pair
  is not perfectly single-variable: the bias reset happened after the baseline and before the e19
  write. Wave 48 had already tested bias=320 across a confirmed 4K24 → HD120 → 4K24 reconfiguration:
  the encoder showed 1920x1080 @ 120fps, while the live drive stayed H455×V3300 and the timing
  tables stayed stock. That makes e19 the strong explanation here; still, use the reversal below
  to close the confound directly.
- The comparator calls `reglist` “only in the first session” because the after transfer was short;
  this is missing data, not evidence that the camera removed or changed that range. The sessions
  have no `klog.txt`, and the transcripts do not report the encoder mode or last frame, so neither
  a restart nor an explicit 4K/120p recording cycle can be confirmed from these two artifacts.

**Current next action:** the last recovered dump shows e19 patched and the bias at zero. While the
camera is still in that RAM state, run `--ve19-off`, record short clips in 4K 24p → HD 120p → 4K
24p, then take `--after`. Compare the new dump directly with `190926Z_dump`. If the live V returns
to 3300 with e19 restored, that confirms e19 as the active timing entry while the bias stays zero.
If it does not, verify the mode cycle and dump first; only then restore e19 and consider the e22
probe. Do not run `--ve22` while e19 is still patched. If the camera has restarted, the guarded
undo should report the entry's current state; use a new stock dump as the comparison point.

```sh
./linux/vtotal_bias_stage2.sh --ve19-off --firmware-shown 4.04
# On camera: record 4K 24p, then HD 120p, then 4K 24p; keep the same power-on.
./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
python3 -I -B linux/extract_result.py windows/camera_private/<new-after-session>  # if partial
python3 -I -B linux/diff_dump.py \
  windows/camera_private/M3K2_20261207T190926Z_dump \
  windows/camera_private/<new-after-session>
```

The exact commands and salvage path are in §4. This probe only identifies the timing row; it does
not establish a taller recording. e25's height test remains negative for downstream geometry.

## 0a. Upstream kit update found 2026-12-07

Checked again on 2026-12-07: the public [A7 III test kit](https://github.com/ArcaneLantern/a7iii-open-gate-test)
is at Kit 2 v17. This is a separate, direct open-gate route from the local timing-entry probe:

- Tests 22/24 keep 3840x2160 output and squeeze a 3:2 picture into it.
- Tests 23/25 target an exact 3456x2304 recording and update the recorder's `libmpr.so` sites as
  well as the encoder tables.
- Tests 26/27 target 3840x2560 and additionally change the kernel memory manager's frame table.
  They require a fresh start in stills mode before movie mode.
- Test 20 in that kit is withdrawn: its camera-core values were found wrong after a register-level
  core emulation. Do not confuse that upstream test number with this local helper's unrelated
  10-bit test20.

The v17 kit reports 564 emulator checks and says **none of v17 has been run on a camera**; the
probabilities in its tester guide are estimates, not results. The instructions also require 24p/
25p full-frame, APS-C off, distortion compensation off, a stock reference clip, and a battery
pull between parts. The 3840x2560 tests have extra boot-order requirements. Read its current
[K2_TEST.md](https://github.com/ArcaneLantern/a7iii-open-gate-test/blob/main/K2_TEST.md) before
using that kit. The repo says test 20 is withdrawn because its camera-core values were wrong, and
v17's register-level corrections include camera-core modeling. The v17 changes target a complete
image/recording path; the local e19/e22 levels only diagnose which drive-timing row controls V, so
the two efforts are complementary. The upstream page documents Windows and macOS launchers; the
current local workflow is Linux.

The [BIONZ X research repo](https://github.com/ivica00/bionz-x-research) provides useful emulator
and register-level methods. As of this check, its README labels Open Gate 3:2 emulator-only; the
ILCE-6400 RAM trial restored cleanly but recorded no 3:2 clip, and the guarded kit run stayed 16:9
because its MP4 hooks were not on the recording path. It lists ILCE-7M3 among offline reference
profiles awaiting testers, not as an A7 III camera result. The ArcaneLantern v17 kit separately
uses an A7 III register-level model for its camera-core corrections. Treat BIONZ X A6400 work as
methodology only, not evidence that either upstream open-gate approach works on this A7 III.

Local next-step choice: the e19 probe has now moved the live drive V and is awaiting a clean undo
confirmation. If the priority is trying an actual 3:2 file, use a clean v17 kit folder and follow
its instructions; do not combine its tests with the local helper stages. Clear the persistent
local VTOTAL bias with `--off` before switching workflows.

---

## 1. The goal

Make the A7 III record a taller frame than its stock 3840x2160 — "open gate". All work is in the
camera's **RAM only**, via a service-mode helper library. **Nothing is ever flashed.**

## 2. Where the chain stands

The sensor drive's frame timing comes from **one table**. Wave 51 moved it by changing three
same-timing entries. The e25-only control did not move it; the e19-only write now tracks a live V
change, but that before/after comparison also includes clearing the bias:

```
rt_t14 e19/e22/e25 w3 (V)  ->  sgc1_param +0x3c  ->  the sensor drive  PROVEN (Wave 51)
e25 alone                   ->  sgc1_param +0x3c                        NO EFFECT (Wave 55)
e19 alone                   ->  e19 V 3300->3620; drive V 3300->3620   STRONG, reverse to confirm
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
| e19 | 455 | 3300 | 2000x1124 | 23.98 | likely active 4K24 timing row; e19-only run moved live V |
| e22 | 455 | 3300 | 1920x1080 | 23.98 | same |
| e24 | 455 | 2640 | 3840x2160 | 29.97 | 4K 30p — 1.222 line-times/line, the tightest known |
| **e25** | 455 | 3300 | 3840x2160 | 23.98 | 4K geometry row; e25-only V write did not move the drive |
| e28 | 525 | 2860 | 6000x3376 | 23.98 | full sensor at 24p already exists — see §4 |

## 3. What is proven (each with a gated selftest)

- **Wave 51** (`wave51.py`, 22 gates): writing `rt_t14` V in e19, e22, and e25 together moved the
  hardware. V 3300 → 3620, frame 41.708 → 45.753 ms, pixel clock unchanged at 36.000 MHz,
  `lost sync seen: no`. It did not identify which entry was live.
- **One-entry results:** e25 V/height alone did not move `sgc1_param` (Wave 55). The latest e19
  write changed its V word from 3300 to 3620 while the after dump's live drive also read V3620;
  e22 and e25 stayed stock. Since the baseline also had bias 320 and the later dump had bias 0,
  confirm attribution with e19's guarded undo and another mode cycle.
- **Wave 48** (`wave48.py`, 29 gates): bias=320 remained in place through a verified 4K24 → HD120
  → 4K24 reconfiguration. The encoder showed 1920x1080 @ 120fps, yet the live drive and timing
  tables stayed at V3300/stock. This is why the concurrent bias reset in the e19 comparison is a
  known confound to close, but not an equally likely cause.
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

1. **Confirm e19 as the active timing entry for 4K 24p.** The e19-only write and the live V both
   read 3620, with e22/e25 unchanged; bias also changed 320→0 in the comparison. The next test is
   the guarded `--ve19-off`, then an explicit 4K 24p → HD 120p → 4K 24p recording cycle and dump.
   New local levels `ve19`/`ve19_off` and `ve22`/`ve22_off` each check that bias, sibling entries,
   e25, and the `rt_t18`/`rt_t40` row are stock before changing one word. Do not test e22 until e19
   has been put back.
2. **Which height field feeds the active 4K readout?** Raising e25's height to 2560 produced no
   downstream geometry change in this cycle. It was stock again in the `190556Z_dump`; resolve e19's
   height consumer after confirming the timing-row reversal. Keep the encoder/readout mismatch
   warning: `3840x2160` is asserted in at least six other places this helper does not write
   (`enc_state_yc` x3, `yc_mode_table`, `avc_row4`, `create_ch_23976`).
3. **How far can V go?** This bounds what a height change costs in frame time. Nobody
   has found the edge. Widen `--vheight`/`--vrow14` to take a target.
4. **e28 is a 6000x3376 readout at 23.98 fps that already exists** (H525 x V2860 = 1,501,500
   clocks, identical to e25's 455 x 3300). Pointing the 4K 24p path at e28's geometry may be a
   better route than growing e25. Unexplored. `w0` is a mode id (77 for e25, 31 for e28) —
   what selects an entry is not yet known and is worth tracing.
5. `rt_t18`'s real role: it feeds `sgc1_param +0xa8`/`+0xfc` row copies that are **stale**.
6. **Direct 3:2 recording:** upstream v17 tests 23/25 change encoder and recorder output sizes;
   tests 26/27 also change the memory manager's allocation table. These are emulator-checked but
   camera-unverified. See §0a and its tester instructions; its test numbers differ from this local
   helper's.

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
- **A partial dump can still answer most questions.** `190926Z_dump` stalled only 512 bytes short;
  salvage recovered all relevant table and drive ranges, while `reglist` was incomplete and must
  be ignored in the diff. No klog or explicit encoder/last-frame summary was captured in these two
  sessions, so their restart status and mode-cycle completion remain unverified.
- **Do not use `pkill -f`** — it has killed this shell's own ancestor (exit 144). Use
  `until ! pgrep -f ...; do sleep 5; done`. Foreground `sleep N; cmd` is blocked by the harness.
- **Gate discipline.** Four separate gates have failed by asserting *"in EVERY session"* about a
  quantity a later experiment deliberately changed. **State which sessions a claim is about**, and
  make the exception its own gate — it is usually the more interesting finding. Never "fix" a
  failing gate by weakening it to match; find out what is true and assert that.

## 6. Tools

```sh
export FW=$HOME/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin
```

- Python needing `pmca`/`Crypto`/`elftools`: **`$HOME/.venv-a7iii/bin/python3`**
  (plain `python3 -I` lacks them). Needed by `wave49`, `wave50`, `wave54`, `m3og.py --selftest`.
- Run every gate before committing:
  ```sh
  for w in 40 45 47 48 51 52 53 55; do python3 -I -B research/deep_analysis/scripts/wave$w.py selftest; done
  for w in 49 50 54; do $HOME/.venv-a7iii/bin/python3 -B research/deep_analysis/scripts/wave$w.py selftest; done
  for t in rt_table diff_dump extract_result; do python3 -I -B linux/$t.py --selftest; done
  $HOME/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py --selftest
  ```
- **Salvage a stalled run**: `python3 -I -B linux/extract_result.py <session_dir>` turns
  `partial_answer.txt` into the kit's `mem_*.bin` files, dropping ranges the hole touched. A
  stalled run is usually still fully usable — one such run produced the best dump of the day.
- Building helper libraries (zig 0.13.0, `arm-linux-gnueabi`, cortex-a5, no FP/SIMD, one
  65,520-byte packet):
  `cd windows/tools/camera_tests/K2_open_gate/helper && ZIG_PYTHON=$HOME/.venv-a7iii/bin/python3 bash build_m3og.sh`
  Then **re-pin the new hashes** in `m3og.py`'s `STEPS` and add a simulator branch for each new
  level, or `--selftest` fails.

**LEVEL map** (`m3og.c`): 1 dump, 11 test1, 21-30 test2-11, 31 putback, 41 norestart, 42 nocheck,
43 dfelog, 44 vtbias, 45 vtbias_off, 46 vrow, 47 vrow_off, 48 vrow14, 49 vrow14_off,
**51-63 test12-test24** (so 50/51 were NOT free), **64 vheight, 65 vheight_off**,
**66/67 e19 V on/off, 68/69 e22 V on/off**.

## 7. Working rhythm

**One commit per wave**, containing: a long explanatory commit message, a new `### Wave NN`
section in `research/deep_analysis/FINDINGS.md`, and a gated `research/deep_analysis/scripts/
waveNN.py` with a `selftest` subcommand. Gates assert things that are **true and provable from the
firmware or the dumps** — negative and disconfirming results are recorded as carefully as positive
ones (Waves 50 and 55 are both largely negative and both valuable). Record what was *wrong* as
well as what was right; several waves' most useful content is a corrected mistake.

## 6b. Reading a zero: R14, R15, and the static-analysis tools

**Carried into the live handoff on 2026-12-08.** These rules and this tool list
were recorded in `HANDOFF_ANTIGRAVITY.md` and this file never pointed at them,
so a full day's work was done without them. That is a documentation failure, not
a research one, and this section exists so it does not repeat.

**R14 (wave 23). A control must be able to fail.** It must be falsifiable *for
the reason you care about*. State what result would falsify it; if noise
satisfies it, it is decoration.

**R15 (wave 24). A control must be able to succeed.** Before you read a zero,
write down concretely what a passing control would look like. If you cannot
produce that artefact, you do not have a control and the zero means nothing.

**Wave 24's standing warning.** The GOT channel is large — 33,358 slot loads,
29,540 through the anchor `0x647538b4`. Four waves of "no code references X"
negatives were taken while roughly thirty thousand pointer loads were invisible,
and every such pre-wave-24 negative is flagged for re-examination before reuse.
A naive scan for words equal to a function address is sound for *stored*
pointers and says nothing about GOT-indirect call sites.

Tools for this, all in `research/deep_analysis/scripts/`:

| tool | state | what it is for |
|---|---|---|
| `gotxref.py` | 6 gates, PASS | GOT-indirect slot loads; finds **loaders, not dispatchers** |
| `vdispatch.py` | 8 gates, PASS | anchored virtual-dispatch shapes. Its gates 1/2/4 are shape gates, **not R15 positives** |
| `enumtab.py` | 9 gates, PASS | `tbb`/`tbh` decoder; distinguishes "no name" from "names X" |
| `ptrslice.py` | 5 gates, PASS | backward slicer; reports `depth_exceeded` distinctly |
| `recscan.py` | 15 gates, PASS | records with no resolvable base |
| `litmap.py` | 16 gates, PASS | — |
| `picmap.py` | prints PASS, **enumerates no gates** | weak; do not lean on it |
| `ptrtrack.py` | **FAIL 1 of 4** | **do not cite its output** |

Before asking "is X reachable/dispatched", pick the tool that matches the
channel, and state the positive control first.

## 7a. Division of labour — binding, set by the operator 2026-12-07

**Claude does the thinking, codex does the doing.** This is the operator's
instruction, not a suggestion, and it applies to the rest of this project.

**Route by how much reasoning the task actually needs, and offload everything
else.** The operator sharpened the rule on 2026-12-07: Claude should not grind on
work codex can do. When it is unclear which side a task falls on, give it to
codex and verify the result.

| Work | Agent |
|---|---|
| Firmware disassembly or decompilation, anything needing REA/Ghidra | **codex** |
| Helper C, builds, hash re-pinning, simulator branches | **codex** |
| Wide mechanical sweeps, high-volume or repetitive passes | **codex** |
| Deciding what the next experiment is, and what the evidence supports | Claude |
| Reading dumps, findings and transcripts; census and arithmetic over already-extracted data | Claude |
| Writing the brief that codex runs; verifying what codex returns | Claude |
| Running the camera kit | the operator |

Why it is split this way: codex has the `rea` MCP server (Ghidra 12.2, 1200s
tool timeout) and runs at max reasoning effort. Claude has no decompiler, so a
question that a decompiler answers in one call costs Claude a long detour
through byte patterns. The `trace_rt_t14_selector.py` work is the worked
example: Claude narrowed the target and gated the dead ends statically, codex
decompiled the installer, then Claude verified the result against the firmware
and extended it.

**Automate the handoff; do not hand-roll it.** Write a task brief saying only
what is new, then:

```sh
./research/deep_analysis/scripts/codex_task.sh brief.md        # background
./research/deep_analysis/scripts/codex_task.sh brief.md --fg   # foreground
```

For a multi-stage handoff, chain them instead of launching by hand:

```sh
./research/deep_analysis/scripts/codex_chain.sh              # A -> B -> C
./research/deep_analysis/scripts/codex_chain.sh --pause      # stop after each stage
./research/deep_analysis/scripts/codex_chain.sh --from B     # resume at a stage
./research/deep_analysis/scripts/codex_chain.sh --dry-run    # print the plan
```

It calls `codex_task.sh` per stage, waits on the `.done` sentinel (never on a
process — see below), and refuses to start a stage if the previous one failed,
exited non-zero, or did not rewrite its named deliverable. It also warns when a
report carries no evidence tags, when the log has no `PASS` lines or any `FAIL`,
and if `HEAD` moved (a stage committing, which it was told not to do). Run it
detached; the whole chain takes hours.

`codex_task.sh` prepends the standing constraints — no camera, no commits, no wave
file, full §6 suite including `wave56.py` and `trace_rt_t14_selector.py`,
evidence labelling, gate discipline — so a brief only has to carry the task,
the verified facts codex should not rediscover, and the dead ends already gated
so it does not re-walk them. Logs land in `research/deep_analysis/codex-runs/`
(gitignored) and it prints the codex session id.

Raw form, if the script is unavailable: `codex exec --approve-for-me - <
brief.txt` from the repo root. `--approve-for-me` is required because every
`rea` tool is `approval_mode = "approve"` in `~/.codex/config.toml`, so a
non-interactive run stalls on the first tool call; it already implies
workspace-write and **cannot** be combined with `-s/--sandbox`.

Two standing rules:

- **Verify, do not relay.** Whatever codex reports, check it against the
  firmware or the dumps before it becomes a finding. Its selector trace was
  sound but left the build-input address unresolved, which a stride search then
  found; it has also twice reported the gate suite inaccurately, once giving a
  wrong gate count and once omitting the two newest suites entirely. The
  standing preamble now demands those, but check anyway.
- **Carry this section into every future handoff.** Any agent writing the next
  handoff copies §7a forward.

## 8. Work completed in this continuation

### Local e19/e22 diagnostic steps

Prepared guarded helper levels 66–69:

| Level | CLI step | Action | SHA-256 pinned in `m3og.py` |
|---|---|---|---|
| 66 | `ve19` | Set only `rt_t14` e19 V to 3620 | `75333a606df3071c8c3500ad2e99cd575ec07b8d9d8b1d2da1d1b73d91c13f7b` |
| 67 | `ve19_off` | Restore only e19 V to 3300 | `56e32aad60c9e9e097d628982e3fc2118572176e3afb72c31417c0bd7f433b76` |
| 68 | `ve22` | Set only `rt_t14` e22 V to 3620 | `f9560b21aba09ab8c580c8f6c835579d3e58186a96c114f9b21610cefe4eaf26` |
| 69 | `ve22_off` | Restore only e22 V to 3300 | `462ec0d3da15badb12cc200cc5056eab26064ceb612273e06c86103326b2ca05` |

The C helper checks the selected row's geometry, sibling V, e25 geometry/V, stock `rt_t18` and
`rt_t40` row 25, and all eight bias bytes before writing. It writes one 32-bit V word, reads it
back, and attempts to restore the original word if verification fails. `m3og.py` now has pinned
hashes and dry-run simulation for each step; `build_m3og.sh` includes all four libraries; and
`linux/vtotal_bias_stage2.sh` exposes `--ve19[-dry/-off]` and `--ve22[-dry/-off]` with the current
reversal sequence in its operator notes. Only the new levels use helper version `m3og_v15`.

The helper build completed. Existing helper libraries were rebuilt from the changed shared source
as well, so several tracked `.so` files have changed and the new hashes are pinned; these generated
library changes are part of the working tree. No firmware image was edited and no commit was made.

The operator's supplied run output shows the wrapper's Wave 40 checks (47 passed), Wave 45 checks
(25 passed), and partial-answer gates (13/13 passed). The successful `190819Z_ve19` camera run
then wrote and read back the one e19 word. This continuation's dump evaluation was read-only; the
assistant did not run the camera or the repository test suites. A final `git diff --check` passed.

This is still probe preparation/evidence, not a formal Wave 56 finding: there is no committed
`wave56.py` or new section in `FINDINGS.md` yet. Add those only after the e19 reversal gives a
clean, mode-cycled comparison and the result can be asserted from named sessions.

## 9. Work completed in this continuation (2026-12-08, Step 0 analysis)

The previous agent built the Step-0 read-only levels (codex; §8 and
`STEP0_COVERAGE.md`) and started `scripts/wave58.py`; the operator then ran the
camera (`latest-term-output.txt`). This continuation analysed the results that
came back — all read-only, no camera time, no firmware edit, no commit:

- **Wave 59 added** (`scripts/wave59.py`, 38 gates, PASS): the LIRO-tail
  freeness census over the six new `mem_liro_*.bin` ranges, plus the stock/pack
  and stability-gap gates. New `### Wave 59` section in `FINDINGS.md`.
- **Wave 58 recorded** in `FINDINGS.md` (the script was present and passing,
  18 gates, but had no findings section). Its four predictions and the vtable
  tie were re-verified here against the raw `mem_selector_context_*.bin` bytes
  and against `av-cam.bin` (image base `0x635c6000` anchored by the imager_code
  sha; vtable A slot 6 = `0x646bb260` = `0x637b4921`), not relayed.
- **`HANDOFF.md` §0 rewritten** to record Step 0 complete and the ordered next
  actions (stability re-dump; codex static tie of vtable-A slot 6 to the sensor
  path; e19 reversal still valid in parallel).
- Noted the Step-0 baseline dump carries a residual `--ve22` patch (e22 V=3620);
  it is not clean stock.

Untracked after this work: `scripts/wave59.py`. Previously untracked and still
so: `scripts/wave58.py`, the Step-0 helper `.so` files, `latest-term-output.txt`.
Modified by the previous agent and still uncommitted: `linux/vtotal_bias_stage2.sh`,
`research/deep_analysis/STEP0_COVERAGE.md`, and the three
`windows/tools/camera_tests/K2_open_gate/helper/` files + `m3og.py`.

Per §7a this continuation did only analysis/verification over already-extracted
data and tool-writing over the dumps; no disassembly, no builds, no camera.
