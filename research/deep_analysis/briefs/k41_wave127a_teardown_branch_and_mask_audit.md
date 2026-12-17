# Task: Wave 127a — Read-only static audit of `0x638e62c0` (`0x638e62f3`), `FUN_6393018c` prerequisite mask (`0x63d25a84`/`0x63d40c14`) & `0x63930412` (`0x14`/`0x15`) body, and `[1,1] -> [0,1]` / `sel1=-1` transition (A7 III FW 4.04)

## Status: READ-ONLY static pass ONLY. Do NOT build any `.mod`, do NOT touch `MLV2.TAR`, do NOT touch the camera, and do NOT modify any existing files except `WAVE127A_REPORT.md` and `WALL_B_TRACE.md`.

## Ground Truth (Wave 126b two-clip `WallB1TeardownTrace` + `RouteFYuvProbe` capture)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **Clip 1 (Stock baseline, `camera_logs/20261216_151036/wall_b1_teardown_trace.log`):**
  - `header 54444257 000090ad 00000441 00000441 0000882b 001a0004 63d42875 00000882` (`cnt_sel14 = 1089 == cnt_sel15 = 1089`, `cnt_other = 34859`). *(Note: Clip 1 also logged `drain1=0x908b, drain2=0x90ad` (`+34` in 50 ms) after `off_hook_after=0x41f0e92d`, and Clip 1 Probe OFF saw `manager_row_14/15 +5 = 0, sel1 = -1, gate_6098 = 0, global_table = 0x11` after STOP.)*
  - Every `0x14`/`0x15` tuple (`first_14_15` + `rolling_ring`) came from **`lr = 0x638e62f3`** (inside wrapper **`0x638e62c0`** calling `FUN_6393018c` at `0x638e62ee` with `r1=0, r2=0`), `caller_ctx` (`r6=9`, `last_other_sel = 0x13` before `0x15` at `+0`, `0x12` before `0x14` at `+7`).
- **Clip 2 (`WallB1Shrink2048MinusH1` ON, `camera_logs/20261216_151140/wall_b1_teardown_trace.log`):**
  - `off_hook_after=0x41f0e92d`, `drain1=0x545e == drain2=0x545e`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored`.
  - **`header 54444257 0000545e 0000032b 000004ba 00004c79 000c0004 63930e81 000007e5`**
    - **`cnt_sel14 = 0x032b` (811), `cnt_sel15 = 0x04ba` (1,210): `cnt_sel15 - cnt_sel14 = 399`!**
    - **`rolling_ring` `p0_p1` is `0x01910191` (`401`): `401 - 2 (initial stock) = 399` reopens!!** Exact 1:1 match between the `399` extra `0x15` calls and the `399` reopens!
    - Header `last_other_sel = 0x000c`, **`last_other_lr = 0x63930e81`** (`FUN_63930bc4` list teardown loop at `0x63930e7c`).
  - Exact `rolling_ring` chronological trace (`0x5447 -> 0x544e -> 0x5456 -> 0x545a`):
    - `0x5447`: `sel=0x14 lr=638e62f3 r1_r2=0 caller_ctx=00090027 state=00020001 sel1=ffffffff p0_p1=01900190`
    - `0x544e`: `sel=0x15 lr=638e62f3 r1_r2=0 caller_ctx=00090013 state=00020101 sel1=00000013 p0_p1=01910191`
    - `0x5456`: `sel=0x15 lr=638e62f3 r1_r2=0 caller_ctx=00090013 state=00020001 sel1=ffffffff p0_p1=01910191`  *(Notice: NO `p0/p1` increment, yet `state[1]` went `1 -> 0` while `state[0]` stayed `1`, AND `sel1` went `0x13 -> -1` between `0x544e` and `0x5456`!)*
    - `0x545a`: `sel=0x14 lr=638e62f3 r1_r2=0 caller_ctx=00090027 state=00020001 sel1=ffffffff p0_p1=01910191`

## Execution Rules (read-only static pass)
1. **No builds, no `.mod`, no `MLV2.TAR`, no Unicorn, no camera, no commits.**
2. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3, then consolidate.
3. **Sub-agent output budget:** <= 45 lines each (exact VAs, file offsets, raw bytes, verified conditions, explicit gaps).

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — Wrapper `0x638e62c0`, table `0x638e5fe8`, callers (`0x6393f850`..`0x63d44122`), and `399` extra `0x15` calls / `0x27` predecessor
1. Disassemble `0x638e5fe8` and dump all rows (`0..0x1c`) of the tables used for `r0 = 0, 1, 2, ...` inside `0x638e62c0` so we know how `r1=9` (`caller_ctx` high 16 bits = `9`!) and predecessors `0x12` / `0x13` / `0x27` map to `0x14` and `0x15`.
2. Disassemble `0x638e62c0`'s external callers (`0x6393f850`, `0x63941d98`, `0x6395884c`, `0x63d429f4`, `0x63d430a0`, `0x63d44026`, `0x63d44122`) and `0x638e62c0`'s `r1=0x1d` loop (`0x638e6346..0x638e6358`). Determine:
   - Which caller generates the normal Stock `0x13 -> 0x15 ... (+7) ... 0x12 -> 0x14` sequence?
   - What triggers `0x27` before `0x14` AND the **`399` extra `0x15` calls** (`0x544e` followed by `0x5456` without an intervening `0x14`)? Notice in `0x63d44122` / `0x63d44026`, is there a wrapper pair analogous to `0x63d44168` (`0x63947f16`) that calls `0x638e62c0` for `0x15` and retries on `0` or skips `0x14`?

### Sub-Agent 2 — `FUN_6393018c` prerequisite mask (`0x63d25a84` + `0x63d40c14`) & full `tbh[0x14/0x15]` body (`0x63930412..0x63930588`)
1. Disassemble `0x63d25a84` -> `0x63add73c` and extract the exact 64-bit dependency mask table for selectors `0x14`, `0x15`, `0x12`, `0x13`, `0x27`, `0x0c`. Also disassemble `0x6392febc` (`0x63d40c1a`) to verify how the active bitmask is built from manager rows (`0..42`, `+5 != 0`). State exactly which selector bit(s) are checked so `FUN_6393018c(0x14/0x15, r1=0)` skips at `0x639301d0` in Stock vs enters `0x63930412` when a dependency drops.
2. Disassemble `0x63930412..0x63930588` in FULL (`tbh[0x14]`/`tbh[0x15]` branch), plus `0x63930376` and `0x6393083e..0x63930888`. Trace every call (`FUN_63cc94f4` subcodes, `0x63930566 -> FUN_63776c18`, cleanup `0x63930876..7c`) and every condition that can either abort early (jumping to `0x63930376` or `0x6393084e` before clearing `row[+5]`) OR proceed to clear `row[+5]=0` and call `FUN_63776c18`.

### Sub-Agent 3 — Diagnosing `0x544e -> 0x5456` (`[1,1] -> [0,1]` & `sel1 0x13 -> -1`) + manager `+0x20` teardown lists + `FUN_6396c0f8` callers
1. Compare the two candidate explanations for `0x544e` (`sel=0x15, state=00020101, sel1=0x13`) -> `0x5456` (`sel=0x15, state=00020001, sel1=-1`, same `p0_p1=0x01910191`):
   - **Path 1 (`0x544e` itself):** If `FUN_6393018c(0x15)` at `0x544e` entered `0x63930412 -> 0x63930566 -> FUN_63776c18(profile 1)`, it directly writes `state[1]=0`, `0x64653a24=0`, `selector1=-1`, and `row_15[+5]=0` (exact match to Clip 2's `[1,1] -> [0,1]` and `0x13 -> -1`!). Verify what return value `0x638e62f3` gets when `0x6393018c(0x15)` executes teardown vs skips (`1` vs `0`) and whether `0x638e62f3`'s caller immediately retries `0x15` (`0x5456`) OR `0x15`'s reopen happens between cycles!
   - **Path 2 (`FUN_6396c0f8` -> `FUN_6377839c` profile-0 invalidation at `0x637783fe..0x6377841c`):** Check `gotxref`/`vdispatch`/`picmap` for callers/vtables dispatching `FUN_6396c0f8` (`0x6396c0f8`), and disassemble `FUN_6396c230` (`0x6396c106`) to see what `[sp+0x4c]` (`lookup_id` for `FUN_6377839c`) and `[sp+0xd3]` (`FUN_63cc9404` gate) come from.
2. Inspect the static manager-row `+0x20` list tables (if initialized in `.rodata`/code) for outer selectors `0x0c` (seen at Clip 2 header `last_other_lr=0x63930e81`), `0x14`, `0x15`, `0x16`, `0x17`, `0x19`, `0x27`. Note how Clip 1 Stock OFF hit `drain_ok=FAIL` (`+34` calls across 50 ms after `0x6393018c` was restored — e.g. Cortex-A5 I-cache latency on `.text` restore without cache flush) vs Clip 2 clean drain.

---

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE127A_REPORT.md` and append a **Wave 127a** section to `research/deep_analysis/WALL_B_TRACE.md`.
2. Run the full `HANDOFF.md §6` gate suite with `FW=...` set, plus `wave56.py`, `trace_rt_t14_selector.py`, `decode_yuv_probe.py --selftest`, and static tool selftests (`picmap`, `picxref`, `gotxref`, `recscan`); report every result.
3. State clearly:
   - What dependency bitmask gates `FUN_6393018c(0x14/0x15)` at `0x639301c0..0x639301d0` (`r1=0`), and what the full `0x63930412..0x63930588` teardown path does.
   - What exact caller chain produces the normal `0x13->0x15` / `0x12->0x14` Stock traffic vs Clip 2's **`399` extra `0x15` calls (`== p0_reopens`)** and `0x27->0x14` predecessor.
   - Whether `0x544e -> 0x5456` (`[1,1] -> [0,1]` + `sel1 0x13 -> -1`) proves teardown ran *at* `0x544e` (`FUN_63776c18(1)`) or invalidation *between* them (`FUN_6396c0f8`), and recommend the exact next hook/probe (or fix!) for Wave 127b.
4. State plainly that nothing was built, armed, or touched on the camera, and no commit was made. Concise summary (<= 30 lines).
