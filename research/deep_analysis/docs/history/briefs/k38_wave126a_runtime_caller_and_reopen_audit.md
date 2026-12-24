# Task: Wave 126a — Read-only static audit of runtime callers `0x63d441af`/`0x63947f1b`, `FUN_63930bc4` (`0x14`/`0x15`) gate, and `state=1->0` / `sel1=-1` teardown path (A7 III FW 4.04)

## Status: READ-ONLY static pass ONLY. Do NOT build any `.mod`, do NOT touch `MLV2.TAR`, do NOT touch the camera, and do NOT modify any probe/decoder files.

## Ground Truth (Wave 125b two-clip `WallB1FunnelTrace` + `RouteFYuvProbe` capture)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Read 32-bit literals only at 4-byte-aligned addresses.
- **Clip 1 (Stock baseline, `camera_logs/20261216_000537`):**
  - `wall_b1_funnel_trace.log`: `header 46544257 00002904 000001de 000001de 00000000 00002548 00000004 000003bc` (`total_calls=0x2904`, `cnt_sel14=478`, `cnt_sel15=478`, `cnt_sel1a=0`, `cnt_other=0x2548`).
  - ALL 4 latched & rolling tuples (`call_idx=0x12..0x2901`):
    - `0x14`: `lr=0x638e61c3`, **`caller_lr=0x63d441af`**, `wrap_r8_r7=0x00010009` (`r0=1, r1=9`), `state=0x00020202`, `sel1=0x00000013`, `p0_p1=0x00020002`.
    - `0x15`: `lr=0x638e61c3`, **`caller_lr=0x63947f1b`**, `wrap_r8_r7=0x00020009` (`r0=2, r1=9`), `state=0x00020202`, `sel1=0x00000013`, `p0_p1=0x00020002`.
  - **Key finding #1:** Both `0x63d441af` (`0x14`) and `0x63947f1b` (`0x15`) already fire ~478 times in **stock** flowing Movie mode while `p0_p1` stays flat at `0x00020002`. They are normal periodic traffic, NOT shrink-only error callers!
- **Clip 2 (WallB1Shrink2048MinusH1 ON, `camera_logs/20261216_000643`):**
  - `wall_b1_funnel_trace.log`: `header 46544257 000027fc 000001cc 000001cc 00000001 00002463 00000004 00000398` (`total_calls=0x27fc`, `cnt_sel14=460`, `cnt_sel15=460`, **`cnt_sel1a=1`**).
  - Exact 4 latches (`first_14_15[0..3]`):
    - `[0] call_idx=0x90 sel=0x14 lr=638e61c3 caller_lr=63d441af wrap=00010009 state=00020000 sel1=ffffffff p0_p1=00020002`
    - `[1] call_idx=0x91 sel=0x15 lr=638e61c3 caller_lr=63947f1b wrap=00020009 state=00020000 sel1=ffffffff p0_p1=00030002`
    - `[2] call_idx=0xa5 sel=0x14 lr=638e61c3 caller_lr=63d441af wrap=00010009 state=00020101 sel1=00000013 p0_p1=00030003`
    - `[3] call_idx=0xa6 sel=0x15 lr=638e61c3 caller_lr=63947f1b wrap=00020009 state=00020101 sel1=00000013 p0_p1=00030003`
  - Exact 4 rolling ring samples (`rolling_ring[0..3]`):
    - `0x27e3 (0x14): state=00020000 sel1=ffffffff p0_p1=01c501c5`
    - `0x27e4 (0x15): state=00020000 sel1=ffffffff p0_p1=01c601c5`
    - `0x27f9 (0x14): state=00020000 sel1=ffffffff p0_p1=01c601c6`
    - `0x27fa (0x15): state=00020000 sel1=ffffffff p0_p1=01c701c6`
  - **Key findings #2–#4:**
    - At `call_idx=0x90`, **BEFORE the very first `FUN_63776a44` reopen ran** (`p0_p1` was still `0x00020002`), `state` was ALREADY `0x00020000` (`[0,0]`) and `sel1` was ALREADY `-1` (`0xffffffff`).
    - At `call_idx=0xa5` (`p0=3, p1=3`), `0x63776eb0` had succeeded once (`state=0x00020101`, `sel1=0x13`), and **`0x63930bc4(0x14)` did NOT reopen P0** (`0xa6` still saw `p0=3`)!
    - Yet in steady state (`0x27e3..0x27fa`), `state` repeatedly reverted from `[1,1]` back to `[0,0]` (`sel1=-1`) before each `0x63930bc4(0x14/0x15)` call, causing `453` reopens out of `460` pairs (`p0=0x1c7`).

## Execution Rules (read-only static pass)
1. **No builds, no `.mod`, no `MLV2.TAR`, no Unicorn, no camera, no commits.**
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3, then consolidate.
4. **Sub-agent output budget:** <= 40 lines each (exact VAs, file offsets, raw bytes, verified conditions, explicit gaps).

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — Actual runtime callers `0x63d441af` (`0x14`) & `0x63947f1b` (`0x15`) + `cnt_sel1a=1`
1. Disassemble the functions containing call sites `0x63d441ab..0x63d441af` (LR `0x63d441af` calling `0x638e616c` with `r0=1, r1=9`) and `0x63947f17..0x63947f1b` (LR `0x63947f1b` calling `0x638e616c` with `r0=2, r1=9`). Explain why these two sites were not listed among Wave 121/125a's five `r1=9` callers (e.g. trampoline, shared helper, or different literal/register setup), what arguments `r2`/`r3`/stack they pass, and what triggers them every frame in BOTH stock and shrink.
2. Check what triggers the `r0=0x1a` self-calls (`0x6393161c`/`0x6393168c`, or any other `0x1a` caller) and why Clip 2 logged `cnt_sel1a=1` while Clip 1 logged `cnt_sel1a=0`.

### Sub-Agent 2 — Inside `FUN_63930bc4` for `r0 ∈ {0x14, 0x15}` (Skip vs Teardown+Open)
1. Disassemble `FUN_63930bc4` for events `0x14` and `0x15`, including `FUN_6392fd6c` (`0x63930c5a`), `FUN_6393018c` (`0x63930c66`), `FUN_63930566`, manager-row checks (`0x64347564`/`0x64347598`, `+0x04/+0x05/+0x0c`), and the gate reaching `0x6393132e` (`FUN_63776a44`).
2. Explain **both** runtime behaviors observed in Clip 1 & Clip 2:
   - Why `FUN_63930bc4(0x14/0x15)` skips/does NOT open when `state=0x00020202, sel1=0x13` (Clip 1 Stock) AND when `state=0x00020101, sel1=0x13` (Clip 2 `0xa5/0xa6`), OR what exact field makes it take the open path vs skip.
   - Trace what `FUN_63930bc4(0x14/0x15)` writes to `manager_row`, `FUN_63776c18`, `FUN_63776a44`, and whether `FUN_63930bc4` ever clears `0x64653a78` or `0x641f0830` when entering with `state == [1, 1]` vs `[0, 0]`.

### Sub-Agent 3 — What resets `state` `[1, 1] -> [0, 0]` (`0x6377650c` / `0x64653a78`) & `selector1 -> -1` (`FUN_63776c18` / `0x641f0830`) OUTSIDE `FUN_63776a44`?
1. Because Clip 2 `0x90` saw `state=0x00020000, sel1=-1` **while `p0_p1` was still `0x00020002`**, and `0xa5/0xa6` saw `state=0x00020101, sel1=0x13` before the steady-state `[0,0]` / `-1` loop (`0x27e3..0x27fa`), trace **every** caller/path of:
   - `FUN_63776c18` (and every writer to `0x641f0830 = -1` / `0x64653a78 = 0` / `0x6377650c`),
   - Downstream of `0x63776eb0` once `state` becomes `[1, 1]` (what function executes next in APL0 at `state == 1` to attempt `[1, 1] -> [2, 2]` or port activation `port0/1 +0x28`?).
2. Identify **every** guard/check on the `state == 1 -> 2` (or `state == 0 -> 1 -> 2` / frame tick) path that can fail under `WallB1Shrink2048MinusH1` (`3840x2048` / `512` / `0x1e000`) and call teardown / reset `state -> 0` / `selector1 -> -1` / `0x64653a24 -> 0` / `0x641f097c`/`0x641f0988 -> 1`.

---

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE126A_REPORT.md` and append a **Wave 126a** section to `research/deep_analysis/WALL_B_TRACE.md`.
2. Run the full `HANDOFF.md §6` gate suite with `FW=...` set, plus `wave56.py`, `trace_rt_t14_selector.py`, `decode_yuv_probe.py --selftest`, and static tool selftests (`picmap`, `picxref`, `gotxref`, `recscan`); report every result.
3. State clearly:
   - What functions `0x63d441af` and `0x63947f1b` are and why they run in both stock & shrink.
   - Exact condition gating reopen vs skip inside `FUN_63930bc4(0x14/0x15)`.
   - Exact mechanism/call path that resets `state` `[1, 1] -> [0, 0]` and `sel1 -> -1` (both before `0x90` and after `0xa5/0xa6` / `0x63776eb0`), and whether Wave 126b needs a targeted hook/probe at that failure point or reveals a direct fix.
4. State plainly that nothing was built, armed, or touched on the camera, and no commit was made. Concise summary (<= 30 lines).
