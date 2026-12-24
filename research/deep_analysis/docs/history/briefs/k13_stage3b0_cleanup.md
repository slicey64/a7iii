# Codex Brief k13 — Stage 3B-0 K12 cleanup, stack-gate closure, wave 49/50 gates, 3B-0 runbook

Source: the external reviewer's answer to `OPENGATE_HANDOFF_REPLY39.md` §5 (all five asks
answered). This brief is that answer, with five path/environment corrections pinned by
Claude against the live tree — see §0.1. Where this brief and the pasted reply differ,
**this brief is correct**: the reply named paths that do not exist at those locations.

## 0. Operating rules

- Do NOT run `git commit` or `git push`.
- Do NOT touch camera hardware, run `sudo`, or run any USB/transport command.
- Do NOT modify `FINDINGS.md`, any `OPENGATE_HANDOFF*.md` (except **writing the new**
  `OPENGATE_HANDOFF_REPLY40.md`), or unrelated mods (`OpenGateProbe`, `LibmprTrace`,
  `RouteFCanary`, `RouteFStage2*`, `RouteFStage3A`).
- Never summarize verification output. Capture and print **verbatim** command output, exact
  byte sizes, SHA-256 digests and stack-frame measurements. Mark anything you cannot verify
  from local files as `UNRESOLVED`.
- `§6` of the K12 brief said "change nothing else" and K12 violated it. That instruction is
  back in force here: touch only what §2–§5 name.

### 0.1 Corrected paths and interpreter — pinned, do not re-derive

| thing | correct location |
|---|---|
| analysis repo (`$DOCS`) | `/home/brennan/a7iii-deep-analysis/research/deep_analysis` |
| `wave49.py`, `wave50.py` | `$DOCS/scripts/` |
| `RUN1_OPERATOR_RUNBOOK.md` | `$DOCS/` |
| **write** `STAGE3B0_OPERATOR_RUNBOOK.md` | `$DOCS/` (beside the Run-1 runbook) |
| **write** `OPENGATE_HANDOFF_REPLY40.md` | `$DOCS/` (beside `REPLY39`, **not** repo root) |
| `run_a7m3_ram_test.py`, `MLV2.TAR`, `build_custom_pack.py` | **a different repo:** `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main` |

**Interpreter.** Use `$DOCS/open_gate_mod/.venv/bin/python` for every Python gate and
Unicorn suite. It is the only environment with `pyelftools` **and** `capstone`. The
top-level `.venv` and system `python3` have neither: with those, `wave50.py selftest`
reports **3 failures** instead of 1, two of which are a bare
`ModuleNotFoundError: No module named 'elftools'`. Do not chase those two — they are an
interpreter artifact, not a gate finding. The correct baseline for `wave50.py selftest`
before your changes is **31 passed, 1 failed**.

## 1. Read-first inspection (before editing)

1. `git status --short` and `git diff --stat`.
2. `step3a_dump_mod/{step3a_dump.c,build_step3a_dump.py,README.md,test_step3a_dump_unicorn.py}`
   — plus `git diff HEAD --` for each. `HEAD` is the pre-K12 state; it is your restore point.
3. `route_f_stage3b0_mod/{route_f_stage3b0.c,README.md,test_route_f_stage3b0_unicorn.py}`.
4. `scripts/wave49.py`, `scripts/wave50.py`.
5. `RUN1_OPERATOR_RUNBOOK.md` for the exact staging/fetch command forms and log paths.

## 2. Task A — fix all three K12 defects in `step3a_dump_mod/`

**(1) Fix `RAWBLK` scope and remove the duplication (`step3a_dump.c:454-495`).**
`dump_rawblk` currently declares `volatile rawblk_t rawblk[12]`. Diff against `HEAD` and
keep only the pre-K12 committed entries plus the **4** entries K12 was actually asked for:

| tag | PA | len |
|---|---|---|
| `st3b0` | `0x04696000u` | `0x180u` |
| `dmm4a` | `0x03de8ed8u` | `0x020u` |
| `dmm4b` | `0x03de8f80u` | `0x020u` |
| `dmm4c` | `0x03de9028u` | `0x020u` |

Remove `st3scr` (`0x04696000u`, `0x020u`) — it lies **wholly inside** `st3b0` and produces
two duplicated log lines. Remove every other K12 addition not present in `HEAD`.

**Re-key the comments to measured table indices.** The current comments at
`step3a_dump.c:482,484` label `0x64717b0c` "event[5]" and `0x6471792c` "event[9]", which is
inverted against the measured table indices. Use:

- `table[8] @ 0x64717aac` (tag `st3tbl`)
- `table[9] @ 0x64717b0c` (tag `st3cch`)
- `table[4] @ 0x6471792c` (tag `st3vsy`)

and mark the semantic names (`st3tbl`/`st3cch`/`st3vsy`, `event[5]`/`event[9]`, `READY`,
`ACTIVE`) explicitly `[Inferred]`. Only the `0x60` spans are firmware-proven.

**(2) Close the uncovered stack-growth path — the blocking defect.**
`dump_rawblk` disassembles to `sub sp, #0x10c` because `rawblk` is a stack-initialized
`volatile` array. Diagnose it first and report what you find, then refactor the storage so
it does not bloat the frame (e.g. `static const` in `.rodata` with the volatile access kept
at the read site). **Verify freestanding SMOD PIC/relocation compatibility under Unicorn** —
a `.rodata` table must still resolve correctly in the loaded module, not just link.

Then update the `paths` dict at `build_step3a_dump.py:106-112`, which today covers only the
timing / BSS / Stage-A / vtable paths, so the hard `>= 1024` gate at `:120` **explicitly
measures and enforces the full `dump_rawblk` call path**. Rebuild and report exact
per-function frame sizes and the worst-path total. Every path must be strictly `< 1024 B`.
The previous worst path was 988 B — a 36 B margin — so report the new margin plainly.

**(3) Restore `step3a_dump_mod/README.md`, then update additively.**
K12 rewrote it wholesale. Restore from `HEAD` so none of this is lost: SFMC_SINGLETON
candidates, the 512-B vptr scans, the 18 Stage-A `.rodata` words, `vt_imager_prod`, the
`bss_cold_tail` zero runs, the 988-B stack note, the builder's `--python` invocation. Then
make an **additive-only** edit documenting the 4 new `RAWBLK` entries, the new `dump_rawblk`
stack-gate coverage, and correct tags: tag only the `0x60` spans `[Proven-from-firmware]`;
tag the names `[Inferred]`.

**(4) Update `test_step3a_dump_unicorn.py`** for the revised `RAWBLK` line count (it was
changed to expect 89 lines to accommodate the unrequested ranges; it must now expect the
correct count for the corrected table) and re-run it.

## 3. Task B — audit `route_f_stage3b0_mod/` ON/OFF ordering and SD persistence

**This is an audit. Modify `route_f_stage3b0.c` ONLY if an item below fails. If it already
satisfies an item, leave the code untouched and cite exact line numbers as proof.** Claude's
read suggests most of this is already in place (`ZERO_LEN 0x480` at `:42`, `NSLOTS 7` at
`:49`, `O_SYNC` at `:27`/`:520`, `sys_fsync` at `:236`, `/proc/mounts` sink resolution at
`:523-599` with a `/tmp_bt/mods/route_f_stage3b0.log` fallback) — confirm or refute each.

1. **Pre-arm live-DRAM zero gate.** On ON, all `0x480` bytes of
   `0x64695d00..0x6469617f` are verified `0x00` **before** any stub or `.data` pointer is
   written, logging `rfs3b0_precheck_zero=PASS (0x480 B)` — or, on refusal, the first dirty
   VA and its value — to the `O_SYNC` sink with `fsync()`.
2. **ON arming log.** An `armed` confirmation is written with `O_SYNC` + `fsync()` **before
   ON returns**, so an instant Record-press reset still leaves proof arming completed.
3. **OFF flush-before-clear ordering.** On OFF, in exactly this order: (a) restore all 7
   `.data` pointers; (b) log `w0..w15`, all four disjoint `0x50`-byte slot blocks
   (`0x64696000..0x6469613f`) and the `P+0x7c` McAvcYcData latch block to the `O_SYNC` sink
   and call `fsync()`; (c) **only after `fsync()` returns**, clear the cold `.bss` blobs.
4. **The `P+0x7c` block length is an open question — measure it, do not assume.** The
   reviewer's answer calls it `0x3c` B (`0x64696140..0x6469617b`); `REPLY39` recorded the
   latch as `0x64696140..0x6469617f`, i.e. `0x40` B, which is what makes the `st3b0` `0x180`
   span and the `0x480` window end on `0x6469617f`. Report which the code actually uses and
   whether the final 4 bytes are dumped. If the code and the `0x480` window disagree at the
   last word, say so — `REPLY39 §2` recorded a dirty-byte refusal test at exactly the last
   byte of the window.
5. **SD mount path.** Record the exact persistent log path(s) used, and confirm they match a
   writable SD mount verified anywhere in this repo. If no hardware observation exists, mark
   `UNRESOLVED — verify /proc/mounts on camera`. Do not claim hardware verification.
6. **Re-run** `test_route_f_stage3b0_unicorn.py` and the geometry-constant scan (zero
   occurrences of `0x09000d80`, `0x08700cc0`, `0x08700d80`, `0x85d7d4`, `libmpr`).

### 3.1 What 3B-0 must prove (reviewer's answer to §1.1) — no redesign needed

All 72 table words being odd Thumb pointers (`{ptr,ptr,ptr}` cells, no embedded state ID)
does **not** require redesigning the module. 3B-0 does not depend on self-labelling tables.
It needs only three operational facts:

1. Whether read-only hooks on the four `alloc_mem_done` slots — `0x64717b58`, `0x64717b64`
   (`st3cch` +0x4c/+0x58) and `0x64717978`, `0x64717984` (`st3vsy` +0x4c/+0x58) — with
   disjoint scratch and full `{r0-r4, r12, lr}` + APSR preservation, survive Record press.
   This isolates Cause 4.
2. Which exact table slot address(es) increment on FF 4K24p Record start.
3. The live DRAM contents of `Q = M + 0xb8c0`, the active `elem` (`+0x08` Adr, `+0x0c` Size,
   `+0x10` W/H), and `P + 0x7c` (McAvcYcData).

### 3.2 Tagging (reviewer's answer to §1.2) — two separate tags

The cross-boundary `0x1c`-spaced thunk run is a valid reason not to promote compiler/linker
layout to hardware proof. Use:

- **Slot routing** (`0x64717b58/64`, `0x64717978/84` → `alloc_mem_done`): `[Proven-binary]`
  for the hop-for-hop `b.w` chain, with the live table bytes `[Proven-hardware]`.
- **Live Record-path firing**: stays `[Inferred]` until 3B-0 observes a non-zero slot counter
  on hardware.
- **`READY`/`ACTIVE` semantic labels**: stay `[Inferred]`.

## 4. Task C — fix `scripts/wave49.py` and `scripts/wave50.py`

Both failures are one bug: a **silently truncating dump transport**. 57 of 104 sessions are
non-`completed`; stalls drop whole tail ranges while every file that *did* transfer is
byte-for-byte its full expected size. The reviewer's ruling: **guard and refuse loudly now,
fix the transport later** (it needs its own camera window and must not block the read-only
3B-0 check). Intact prefixes stay usable **only** while every gate verifies completeness,
accounts for skipped sessions, and asserts a manifest stall for each one.

**`wave49.py`** (crashes at `:90`, `TypeError` on `None` from
`cells(table(s,"rt_t40"), …)`):

- Do **not** use a silent `continue`. A naive `if not (t18 and t40): continue` converts the
  crash into a FAIL, because `:95` asserts `len(stock) + len(written) == len(sess)`.
- Add a third `skipped` list and enforce
  `len(stock) + len(written) + len(skipped) == len(sess)`.
- **Name every skipped session explicitly** in the output, and assert each one's
  `manifest.json` records a non-`completed` status (e.g. `"status":"stopped"`, or a non-empty
  stall `"error"`). Fail **loudly** if a `completed` session is missing `rt_t18` or `rt_t40`.
- Reference case: `M3K2_20261208T225544Z_dump/manifest.json` reads `"status":"stopped"`,
  `"error":"StopTest: service answer stalled at 350973 of 361725 bytes"`, and is missing 15
  ranges (`mem_rt_t40`, `mem_vtotal_bias`, `mem_rt_t1c`, `mem_image_page`, +11). Nothing is
  lost by skipping it: its `rt_t18` row 25 reads `(3299, 3300, 3300)`, exactly stock.

**`wave50.py`** (fails at `:111`; classifier at `:109-110` matches the **literal string**
`"table(455, 3620) hw(455, 3620)"`, hardcoding V=3620):

- Replace literal-string matching with a **structural** gate. For every session holding both
  `rt_t14` and `sgc1_param`, assert `rt_t14 e19 (H,V) == sgc1_param (+0x38, +0x3c)`.
- Derive the two regimes structurally from `e25 == e19` vs `e25 != e19` — **not** from V
  literals.
- The `225544Z` row is `table(455,3300) hw(455,3911)`. `3911` is not an anomaly but a
  **documented level**: `windows/tools/camera_tests/K2_open_gate/helper/m3og.c:74` and `:1725`
  record "levels 75/77 VE19 TALL ON/OFF … 3300/1124/1154 <-> 3911/1332/1362". There
  `e19 = (455,3911)` and `hw = (455,3911)` — structurally kind 2, with a third V the
  classifier had never seen.
- **State the finding at its true strength, and no higher.** The invariant holds 29/29 with
  zero exceptions across three distinct V values (3300, 3620, 3911), which is strong enough
  to be the gate's premise and rules out a 3620 coincidence. Word it as an **observed
  invariant over all 29 sessions that captured both ranges** — *not* an unqualified hardware
  law across untested modes.
- Track and print `skipped` sessions missing either range, asserting each one's manifest
  shows a non-`completed` stall; fail loudly if a `completed` session is missing either.

Run both gates with the §0.1 interpreter and capture verbatim stdout/stderr and exit codes.

## 5. Task D — stage the bundle, write `STAGE3B0_OPERATOR_RUNBOOK.md`

**Staging note.** `run_a7m3_ram_test.py`, `MLV2.TAR` and `build_custom_pack.py` live in
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main` (see §0.1), outside
this repo. Re-pack/stage the updated `Step3ADump.mod` and `RouteFStage3B0.mod` with that
repo's own pack script, then run the **read-only** pre-flight:
`python3 run_a7m3_ram_test.py --check` (`--check` is the default and touches nothing). If
staging cannot be completed offline without `sudo` or a camera, mark it `UNRESOLVED` and say
exactly what is missing — do **not** run `--run`.

Write `$DOCS/STAGE3B0_OPERATOR_RUNBOOK.md`, modeled on `RUN1_OPERATOR_RUNBOOK.md`, covering:

**Artifacts.** Exact byte sizes and SHA-256 digests for `RouteFStage3B0.mod`,
`Step3ADump.mod`, `MLV2.TAR`.

**Pre-flight.** Exact commands: `--check`, both Unicorn suites, the stack gate — with the
§0.1 interpreter spelled out.

**Mandatory operator prep (the live-DRAM `0x480` zero gate).** Require a **cold boot / battery
pull** if any Route-F mod ran earlier in the session, plus an SD card `fsck`/check after Stage
3A's mid-record reset. The module's own ON-handler check across all `0x480` bytes of
`0x64695d00..0x6469617f` is the **authoritative live gate** — it logs
`rfs3b0_precheck_zero=PASS (0x480 B)` (or the exact failing address/word on refusal) to the
`O_SYNC` + `fsync()` SD log before writing any stub or `.data` pointer. This is `0x160` B
more than Stage 3A ever checked.

**Camera sequence, Full-Frame 4K24p XAVC-S:**
1. Stage `MLV2.TAR`: `sudo python3 run_a7m3_ram_test.py --run` (omit `--yes` so the prompt shows).
2. Toggle **ONLY** `Route F Stage 3B-0` **ON** — `OpenGateProbe`, `LibmprTrace` and every
   other Route-F mod stay **OFF**.
3. Exit Menu; confirm Standby Live View is clean.
4. Record **one 3-second** FF 4K24p XAVC-S clip. Nothing else — no zoom, no mode change, no
   S&Q/HFR (those run `Sequence_ShsMovie`, a different path).
5. While 3B-0 is **still ON**, toggle `Step 3A Dump` ON to capture live DRAM.
6. Toggle `Route F Stage 3B-0` **OFF** — restores the 7 `.data` pointers, flushes the
   `O_SYNC` log, `fsync()`s, then clears `.bss`.
7. Fetch from both `/tmp_bt/mods/` (`sudo python3 scripts/fetch_mod_log.py`) and the SD path,
   plus `ffprobe -hide_banner -show_streams <clip>`.

**Reset-survival limit — state it explicitly.** Stage 3A reset the body on Record press and
wiped RAM and every log. If the RTOS core triggers an instant reset on Record press before
toggle OFF runs, the four volatile DRAM snapshots will likely **still be lost**. What survives
on the `O_SYNC` SD log is `precheck_zero=PASS` and `armed=7/7` — and that alone is sufficient
to confirm Cause 4 and trigger the 2-slot bisect.

**Outcome decision tree:**
- **Clean stock `3840x2160` clip + logs** → Cause 4 eliminated. Inspect the 4 disjoint slot
  counters (`0x64696000..0x6469613f`), live `Q`/`elem` (`+0x08` Adr, `+0x0c` Size, `+0x10`
  W/H), `P+0x7c`, and DMM idx-4 → proceed to Stage 3B-1 (`ImolaCreateCh`-only `H=2304`,
  `ValidSize=3456x2160`).
- **Pre-arm refusal (`rfs3b0_dirty`)** → do **not** force. Battery pull / cold boot, retry.
- **Instant reset on Record press** → volatile snapshots lost; read the surviving `O_SYNC` SD
  log for `precheck_zero=PASS` + `armed=7/7` → confirms Cause 4 → bisect to
  `table[9]@0x64717b0c` slots 6/7 (`st3cch`) **only**, 2 slots, dropping
  `table[4]@0x6471792c`.

## 6. Required deliverable — write and print `OPENGATE_HANDOFF_REPLY40.md`

Save it at `$DOCS/OPENGATE_HANDOFF_REPLY40.md` (beside `REPLY39`) **and print its complete
contents verbatim** in your final message, so it can be pasted straight to the external
model. That model has **no file access**: every address, digest, count and quoted line must be
inline in the document. Sections:

1. **Artifacts & digests** — table of exact byte sizes and SHA-256 for `RouteFStage3B0.mod`,
   `Step3ADump.mod`, `MLV2.TAR`, plus `git diff --stat`.
2. **Task A** — the exact corrected `RAWBLK` table (tag, PA, VA, len, resulting line count)
   and explicit confirmation `st3scr` is gone; verbatim `build_step3a_dump.py` stack-budget
   output showing every measured path **including `dump_rawblk`** under 1024 B, with
   `dump_rawblk`'s disassembled `sub sp` instruction before and after; verbatim
   `test_step3a_dump_unicorn.py` summary; confirmation the README kept all pre-existing
   sections.
3. **Task B** — exact line numbers proving (a) the `0x480` zero precheck precedes arming,
   (b) `O_SYNC` + `fsync()` on ON, (c) the OFF order restore-7 → log+`fsync()` → clear
   `.bss`, (d) the exact SD log path(s) and whether hardware-verified or `UNRESOLVED`; the
   measured `P+0x7c` block length per §3.4; verbatim Unicorn result and geometry-constant grep.
4. **Task C** — verbatim stdout/stderr and exit codes for both gates, showing skipped
   truncated sessions named and manifest-verified, and the 29/29 `e19 == sgc1_param`
   assertion. Name the interpreter you used.
5. **Task D** — verbatim `--check` output (or the `UNRESOLVED` reason) and confirmation the
   runbook is written.
6. **Open `UNRESOLVED` items / risks** — bulleted, everything not locally verifiable before
   the camera run.
