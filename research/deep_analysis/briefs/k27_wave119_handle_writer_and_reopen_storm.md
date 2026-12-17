# Task: Wave 119 — The `[seq+0xd64]` Handle Writer, and What Drives the ~30–48 Hz `FUN_63776a44` Reopen Storm (A7 III FW 4.04)

## Ground Truth (post-Wave 118)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **`0x63776eb0` validates a stored handle against a live counter.** Entry `r0` is saved in `r7` at `0x63776eb8`; the function requires `0x63776098(0,profile) == 1`, then calls getter `0x637760d8(0,profile)` and compares against `r7` (`cmp r0,r7` at `0x63776ed8`). Mismatch returns **code 4** at `0x6377780a`, before the state increment at `0x637777f8/fa`.
- **`r0` provenance is NOT counter-derived** — Wave 118, proven:
  - `0x63957a10` → BL `0x63957bee`: `mov r0,r6` at `0x63957be6`; `r6` is the caller's **incoming `r1`**, copied at `0x63957a18`.
  - `0x63957d50` → BL `0x63957f72`: `ldr.w r0,[r4,#0xd64]` at `0x63957f68`; `r4` = incoming object pointer, saved `0x63957d56`.
  - `0x63957fcc` → BL `0x6395823a`: `ldr.w r0,[r4,#0xd64]` at `0x63958230`; `r4` saved `0x63957fd2`.
  - From `mov r7,r0` to `cmp r0,r7`: 13 instructions, three internal BLs (`0x63cc8c9a`, `0x63776098`, `0x637760d8`), **none reaching `0x6377601c`**. There is no race window inside the path.
- **`recscan.py fields 0xd64 0xd68 --range 0x63950000 0x63960000` found 23 reads and ZERO writes.** That range only covers the `Sequence_Movie` **consumer** methods. The writer is upstream and unidentified.
- **The open path increments the counter AND zeroes state.** `0x6377601c` is reached from `FUN_63776a44` at `0x63776b46` on the **success** path (`cbnz r0,0x63776adc` at `0x63776aca`, i.e. `FUN_637785d0(profile)` nonzero). The same success path calls byte-zero helper `0x6377650c` at `0x63776b3e`, storing zero to `0x64653a78 + profile` at `0x63776510`. **Every successful open wipes the state byte.**
- **The teardown→open route exists in one manager.** `FUN_63930bc4` calls handler `FUN_6393018c` at `0x63930c66`/`0x63930dd4`/`0x63930e7c`; the resolved same-event path at `0x63930c66` is taken when `FUN_6392fd6c` (called `0x63930c5a`) returns nonzero (`cbz r0` skips it). The handler reaches teardown `0x63776c18` at `0x63930566` on events `0x14`/`0x15`. A nonzero handler return lets the parent continue to open `FUN_63776a44` at `0x6393132e`, with `r0 = r7 + 52*r6 + 12`, `r1 = 1` (event `0x14`) or `2` (event `0x15`), `r2 = 0`.
- **Counter table, verified at 4-byte alignment** (Wave 117 read this misaligned and was wrong): `0x63e05140 = 0x7fffffff` (P0 threshold), `0x63e05144 = 0xffffffff` (P1 threshold), `0x63e05148 = 0x00000000` (P0 seed), `0x63e0514c = 0x80000000` (P1 seed). Counters run `0x00000001..0x7fffffff` (P0) and `0x80000001..0xffffffff` (P1); **bit 31 is a profile tag carried by the seed**, consistent with `0x63cc8c9a` recovering `profile = r0 >> 31`. **Read 32-bit literals only at 4-byte-aligned addresses for the whole of this wave.**
- **The reopen storm is empirically real** (operator-supplied `[live]`), one cold boot, Movie / Full Frame / XAVC S 4K 24p 100M:
  - Clip 1, stock, **flowing**: `0x641ef4f4 = 0x00000002` — two successful opens since boot.
  - Clip 2, same boot, 28-target shrink armed, **stalled**: `0x641ef4f4 = 0x000000dd` — **+219 successful opens**.
  - An earlier run: `0x38` mid-REC → `0x159` at OFF — **+289** across one ~6 s clip.
  - That is roughly **30–48 successful opens per second whenever the shrink is armed, versus ~zero at stock.**
- **Teardown's 200-poll timeout never fires.** The byte `0x64653a25 + profile` (load `0x63776e34`, inc `0x63776e36`, store `0x63776e38`) reads `0x00` for **both profiles in both clips**. Interpretation: teardown is **not hung** — if it runs, all seven dwords polled by `0x63775f4c` are already zero and it exits early. This rules out an MMIO hang as the loop's trigger; it does **not** rule out the loop.
- **State does sometimes advance.** `C0268` after STOP with Shrink still ON read `state = [1,1]`, `sel = [0,0x13]`, `desc_cnt = [2,2]`, cursors `[1,1]`; `C0268` mid-REC read `state = [0,0]`, `sel = [0,-1]`, `desc_cnt = [2,0]`. So `0x63776eb0` returns code 0 at least sometimes, and the live picture fits **reopen wiping state faster than validation can advance it**, rather than validation failing on every call.
- **Goal:** Identify (a) who writes `[seq+0xd64]` and whether it is refreshed when the counter advances, and (b) **what upstream condition fires `FUN_63776a44` dozens of times per second under the 2048 shrink and never at stock 2160.** (b) is the primary mystery.
- **DO NOT MODIFY any `.mod`, `MLV2.TAR`, `libJit.so`, or firmware file. Do not design, place, or arm a hook.**

## Execution Rules (read-only static pass, target <= 15 minutes)
1. **No builds, no staging, no hash pinning, no camera/USB/sudo, no Ghidra headless launches, no whole-partition scans.**
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, and `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3 below. Wait for all 3 before consolidating.
4. **Sub-agent output budget:** <= 35 lines each (exact VAs, file offsets, verified operands/conditions, explicit gaps).
5. If a claim cannot be established statically, **say so explicitly**. A stated gap is useful; a guess is not.
6. **Do not re-derive anything in Ground Truth.** Correct it only with contrary instruction-level evidence, and say so loudly if you find any.

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — The `[seq+0xd64]` Writer and the `FUN_63776a44` Return Sink
- **Anchors:** reads at `0x63957f68` and `0x63958230` (`ldr.w r0,[r4,#0xd64]`); open call `FUN_63776a44` at `0x6393132e` in `FUN_63930bc4`; counter call `0x63776b46`.
- **Questions:**
  1. Widen `recscan.py fields 0xd64 0xd68` across **`0x63920000..0x63975000`**, and across the whole image if it is cheap. List every **write** to `+0xd64`: VA, enclosing function, stored value's producer.
  2. Where is `FUN_63776a44`'s **return value** (`r0`, the stored counter value) written after the call at `0x6393132e`? Trace the store and give its destination offset. Do the same for every other `FUN_63776a44` call site. **Does any of them store into `+0xd64`?** That store is the link between the handle producer and the validator.
  3. Is `+0xd64` written **once** (init/open) or **refreshed** whenever the counter advances? If the writer is reached on a path that the reopen storm does *not* take, say so — that is the stale-handle proof.

### Sub-Agent 2 — Object Identity, and `0x63957a10`'s Incoming `r1`
- **Anchors:** `0x63957a10` (reads `seq+0x24`, `seq+0x14e/+0x150` = W2/H2, `seq+0x152/+0x154`; stores APL width outputs at `seq+0x156/+0x15a`; calls `apl_mov_set_dma_addr` at `0x63957bd2`); `Sequence_MovieSplit` `0x639475f8` (reads `seq+0x14e/+0x150`, `seq+0x168/+0x16a` = W1/H1, `seq+0xe58`); `ImageParam_Sync` `0x639345d8`; `0x6396c0f8`.
- **Questions:**
  1. Confirm or refute that `r4` at `0x63957d50`/`0x63957fcc` is the same `Sequence_Movie` object (`seq`) used by `0x63957a10` and `0x639475f8`, i.e. that `+0xd64` lies inside the same `>= 0xe5c`-byte structure. Give the evidence (shared base register provenance, overlapping field offsets, or an allocation site with a size).
  2. Trace `0x63957a10`'s **incoming `r1`** one hop up through its callers. Is it loaded from `[seq+0xd64]` — which would unify all three `0x63776eb0` call sites on one field — or is it a separately produced handle? If separate, say where it comes from and whether it distinguishes Profile 0 from Profile 1, or Standby from REC.
  3. If `+0xd64` is inside `seq`, report what else in `0x63920000..0x63975000` reads or writes that offset, and whether any of those sites is on a geometry/mode-change path.

### Sub-Agent 3 — What Fires the Storm: `FUN_6392fd6c` and All Callers of `FUN_63930bc4` / `FUN_63776a44`
- **Anchors:** `FUN_6392fd6c` (called `0x63930c5a`, gates the handler path via `cbz r0`); `FUN_63930bc4` TBH dispatch at `0x63930ec8` mapping events `0x14`/`0x15`; open BL `0x6393132e`; teardown BL `0x63930566`.
- **Questions:**
  1. Disassemble `FUN_6392fd6c`. What does it read or test, what makes it return nonzero, and is its result derived from geometry, a descriptor/strip count, a hardware status, or a mode/profile flag? **This is the gate that lets the manager fall through to reopen — identify what it is actually measuring.**
  2. Enumerate **every** caller of `FUN_63930bc4`, direct and (via `picxref`/`gotxref`) indirect, with the guard reaching each call. What delivers events `0x14`/`0x15`, and is any of those paths plausibly frame- or VSYNC-driven at 24–48 Hz? Name the dispatcher or event source if it resolves.
  3. Identify any condition on these paths that is **sensitive to the shrink's edits** — height 2160→2048, `sub_h` 540→512, `byte_step`, or a strip/descriptor total — such that it would be false at stock and true under 2048. A clean negative is valuable: if nothing on the storm path reads geometry, say so plainly, because that redirects the search to the consumer side.

---

## Main Agent Consolidation
1. Write the consolidated report to `research/deep_analysis/WAVE119_REPORT.md`, and append a **Wave 119** section to `WALL_B_TRACE.md` summarising Tracks 1–3.
2. State plainly whether the `[seq+0xd64]` handle is refreshed on reopen, and whether the storm's trigger is now identified, partially identified, or unknown.
3. Give a concrete next-step recommendation:
   - If Track 3 names a geometry-sensitive condition driving the storm, list the exact targets and say whether a data/table/flag fix exists that needs no hook.
   - If the failure mode is still ambiguous, say so explicitly — the fallback is an aligned `.text` return-code hook at `0x63777824` logging `r5`, `r7`, `[0x641ef4f4]`, `[0x641ef500]`, a call counter, and an OFF-time site readback. **Do not design it this wave.**
4. Report a concise summary to the user (<= 25 lines).
