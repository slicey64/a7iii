# Task: Wave 122 — The ~24 Hz Storm Trigger One Hop Above the Four `r1=9` Callers (A7 III FW 4.04)

## Ground Truth (post-Wave 121 + the two-clip probe session)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). **Read 32-bit literals only at 4-byte-aligned addresses.**
- **The storm is real and runs at ~frame rate (~24 Hz), in Movie STANDBY as well as REC.** Live P0 counter `0x641ef4f4`: stock flowing `0x02`; shrink stalled `0x84` at mid-REC (`call=0x20`, only ~0.7 s into REC), climbing to `0x169` by OFF. Across sessions the counter scales with time-since-shrink-armed, steady ~23–25 opens/sec, not accelerating. Something tied to the 23.976 fps cadence re-invokes `FUN_63930bc4` with events `0x14`/`0x15` once per frame when the shrink is armed, and ~never at stock.
- **`FUN_63776a44` (open) has one indexed direct caller:** `FUN_63930bc4` at `0x6393132e`, selected by events `0x14`/`0x15`. Open increments the counter AND zeroes state `0x64653a78[profile]`.
- **Five `r1=9` wrapper callers drive event enqueue, in four functions:** `0x63941a0a` (in `0x63941720`), `0x6394260a` (in `0x63942428`), `0x63943b04` (in `0x63943864`), `0x63949a1a` and `0x63949bec` (both in `0x63949358`). The wrapper `0x638e616c` computes `base + 0x20*9`, requires row byte `+0 == 1`, loads dword `+4` as the manager selector. Row 9 of the three tables: `0x646bcb38={1,0x15}`, `0x646bd0d8={1,0x15}`, `0x646bc7b8={1,0x14}`.
- **`0x63949358` is special:** it contains BOTH the `r1=9` reopen wrappers (`0x63949a1a`/`0x63949bec`) AND the `[r4+0xd64] -> 0x63957a10` validation call (`0x6394a074`). So it sits directly above both the storm enqueue and the handle-validation path. This is the first function to trace.
- **The consumer→validator path does NOT re-enqueue.** After validation calls `0x63957bee`/`0x63957f72`/`0x6395823a`, each consumer `cbz`-tests `r0`, logs nonzero to logger `0x6396abc0`, and continues. A code-4 return does not itself trigger a reopen. So the ~24 Hz trigger is UPSTREAM of these callers.
- **Validator:** `0x63776eb0` saves entry `r0` in `r7`, requires `0x63776098(0,profile)==1`, then `cmp r0,r7` against getter `0x637760d8`; mismatch → code 4 at `0x6377780a`. Profile = `r0 >> 31`. Counters P0 `0x641ef4f4`, P1 `0x641ef500`.
- **Handle storage, settled Wave 120/121:** the MINT side is manager row `+0x0c` = `0x64347570` (P0) / `0x643475a4` (P1), base `0x64347154` from GOT slot `0x6475b67c`. The global table `0x64355958`/`0x6435595c` is a CONSTANT (`0x1f`/`0` in both stock and shrink) — NOT a handle store, eliminated. The CHECK side the validator reads is `[seq+0xd64]`, which has no static address (`0x63d2c33e` is `ldr r0,[r0]; bx lr`, a dynamic getter).
- **Goal:** find what re-invokes the `0x14`/`0x15` enqueue at ~24 Hz when the shrink is armed and never at stock, and — via `0x63949358` — find where `[seq+0xd64]` gets populated. Name the shrink-sensitive condition if one is statically visible.
- **DO NOT touch the camera, service mode, USB or sudo. Do not build, stage, arm, or design a hook. This wave is read-only disassembly only.**

## Execution Rules (read-only static pass, target <= 10 minutes)
1. **No builds, no `.mod`, no staging, no camera. Pure disassembly report.**
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3, then consolidate.
4. **Sub-agent output budget:** <= 35 lines each (exact VAs, file offsets, verified conditions, explicit gaps).
5. Follow dataflow. If a claim cannot be established statically, say so. A clean negative (e.g. "no geometry read on this path") is valuable.

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — `0x63949358`: the function above BOTH the storm and the handle path
- **Anchors:** `0x63949358`; its `r1=9` wrapper calls `0x63949a1a`/`0x63949bec`; its validation call `0x6394a074` (`[r4,#0xd64] -> 0x63957a10`); the `[r4,#0xd64]` read at `0x6394a06c`.
- **Questions:**
  1. What is `0x63949358` — what calls it, and what triggers it (REC start, per-frame, mode change, an event dispatch)? Give its callers one hop up and their guards.
  2. **Where does `[r4+0xd64]` get its value within or above `0x63949358`?** Is there a store to `+0xd64` on any path reaching here — including a two-step base adjust (`add`+`str`) or `memcpy` that the whole-image `STR.W` census would have missed? This is the `[seq+0xd64]` population question.
  3. Does `0x63949358` loop or re-arm the `r1=9` wrappers, or is it one-shot per invocation? If it re-arms per frame, that is the storm; say what gates the re-arm and whether it reads geometry.

### Sub-Agent 2 — The Other Three `r1=9` Functions and What Re-Fires Them
- **Anchors:** `0x63941720` (call `0x63941a0a`), `0x63942428` (call `0x6394260a`), `0x63943864` (call `0x63943b04`); writers of the `0x20`-stride row-9 status byte `+0` and selector `+4` in tables `0x646bca18`/`0x646bcfb8`/`0x646bc698`.
- **Questions:**
  1. For each of the three functions, what calls it and what triggers it? Is any reached from a per-frame / VSYNC / sequence-tick path? Report the nearest resolved periodic source.
  2. What writes the row-9 status byte and selector that the wrapper gates on (`+0 == 1`, load `+4`)? If something sets `status=1` once per frame, that is the enqueue; if the rows are static `.data`, the re-fire is purely the callers being re-entered.
  3. Is any condition on these three paths sensitive to the shrink's edits (height 2160→2048, `sub_h` 540→512, strip/descriptor total)? Clean negative is valuable.

### Sub-Agent 3 — The Periodic Driver: What Ticks at 23.976 Hz
- **Anchors:** callers of `FUN_63930bc4` — wrappers `0x638e616c`/`0x638e6214`, self-calls `0x6393161c`/`0x6393168c`; any sequence/frame/VSYNC dispatcher above the four `r1=9` functions; `FUN_6392ff70(0x1a)` → `0x63d40ba8`.
- **Questions:**
  1. Trace upward from the four `r1=9` functions to find a common periodic source — an interrupt handler, a VSYNC callback, a sequence-tick, or a message pump that fires per frame. Name it and the evidence (registration site, timer, IRQ vector, or event id).
  2. What makes that source active under the shrink and quiet at stock? If the trigger fires unconditionally per frame in both, then the stall is not "the storm turning on" but "each tick now reaching open because a downstream completion never arrives" — distinguish these two readings from the static code if possible.
  3. Does the self-call guard `FUN_6392ff70(0x1a) == 0` (row `0x1a` byte `+5 == 0`, else `+4 XOR 1`) gate the re-fire? What writes row `0x1a`'s bytes `+4`/`+5`?

---

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE122_REPORT.md`; append a **Wave 122** section to `WALL_B_TRACE.md`.
2. State plainly: is the ~24 Hz trigger identified (yes/no + the source)? Is the trigger "storm turns on under shrink" or "steady per-frame tick that now fails to complete downstream"? Where is `[seq+0xd64]` populated, if found?
3. If a shrink-sensitive condition is named, say whether a data/table/flag fix exists that needs no hook.
4. If the trigger is NOT statically resolvable, say so — the fallback is an aligned `0x63777824` return-code `.text` hook, which is the next (separate) wave. Do not design it here.
5. Report a concise summary to the user (<= 25 lines).
