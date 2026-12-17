# Task: Wave 125a — Read-only static audit of `0x638e616c`, the five `r1=9` callers, and writers to `0x641f0830` / `0x64653a24` / `0x641f097c`/`0x641f0988` (A7 III FW 4.04)

## Status: READ-ONLY static pass ONLY. Do NOT build any `.mod`, do NOT touch `MLV2.TAR`, do NOT touch the camera, and do NOT modify `decode_yuv_probe.py` (already fixed and verified).

## Ground Truth (post-Wave 124 two-clip camera session)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Read 32-bit literals only at 4-byte-aligned addresses.
- **`0x63776eb0` and stale `[seq+0xd64]` are CLOSED:** Wave 124 Clip 1 (`total_calls=0x30a`, `cnt_code0=0x30a`, `state=0x00020202`, `p0=0x02`, `p1=0x80000002`) proved `0x63776eb0` ticks at ~24 Hz (P0 + P1 per frame) even in stock flowing Movie mode. Clip 2 (`WallB1Shrink2048MinusH1`) logged `1,060 / 1,060` (`0x424`) `code=0` returns with `r6=1`, **`cnt_code2=0`, `cnt_code4=0`, `err_latched=0`, `c0_latched=0`**. Rolling ring calls `0x420..0x423` caught the exact loop: `0x63776eb0` advances `state` `[0,0] -> [1,0] -> [1,1]`, then a 1:1 per-frame `FUN_63776a44` reopen storm (`522` reopens across `530` call pairs, `p0/p1` climbing together `0x02 -> 0x20c`) wipes `state` back to `[0,0]` via `0x6377650c` before `state` can ever advance `1 -> 2`.
- **Clip 2 probe deltas (`midrec` at `call=0x20`, and OFF while shrink still ON):**
  - At `midrec`: `selector0=0`, `selector1=-1` (`0xffffffff`), `desc_cnt=[2,0]`, `0x64653a24=0`, `manager_p0_handle=gate_60d8_profile0=0x35`, `manager_p1_handle=gate_60d8_profile1=0x80000035`.
  - At Probe OFF: `apl_sel_bases` (`0x641f0830`) still `-1`, `apl_gate_6098` transiently all-zero, `manager_row_14` `byte05=1 word0c=0x151`, `manager_row_15` `byte05=0 word0c=0`, and in `apl_bank_ext` (`0x641f0960`): `byte_step=0x1e000` (2048 loaded) while `0x641f097c` (`+0x1c`) and `0x641f0988` (`+0x28`) both flipped `0 -> 1`.
- **Proven hook window for Wave 125b (if needed):** `0x64695f00..0x6469617f` (`0x280` B, trampoline at `0x64696060..0x6469617f`).

## Execution Rules (read-only static pass)
1. **No builds, no `.mod`, no `MLV2.TAR`, no Unicorn, no camera, no commits.**
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3, then consolidate.
4. **Sub-agent output budget:** <= 35 lines each (exact VAs, file offsets, raw bytes, verified conditions, explicit gaps).

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — `0x638e616c` / `0x638e6214` / `FUN_63930bc4` reachability & `B.W` hookability
1. Disassemble `0x638e616c` and `0x638e6214` in full CFG spans: verify how `0x638e616c` reaches `0x638e61be` / `0x638e626a` -> `FUN_63930bc4` for selectors `0x14`/`0x15`. Check whether ANY other wrapper, different row index, GOT/pointer dispatch, or `FUN_63930bc4` self-call (`0x6393161c`/`0x6393168c`) can invoke `FUN_63930bc4` with `0x14`/`0x15` without passing through `0x638e616c`.
2. Audit `0x638e616c`'s entry/prologue for a clean **4-byte-aligned** whole-instruction `B.W` hook site (where `(LR, r0, r1, r2)` are live): report exact site VA, raw 4 bytes (LE u32), decoded instructions, alignment (`% 4 == 0`), verification that no branch/pointer targets `site + 2` (or `0x638e616c` mid-instruction), and `B.W` displacement from `site + 4` to `0x64696060` (verify inside Thumb-2 `±16 MiB`).

### Sub-Agent 2 — Five `r1=9` callers: guards, `(r0, r1, r2)` args, and `0x14`/`0x15` pairing
1. Disassemble the local branch guards, preceding calls, and `(r0, r1, r2)` arguments immediately upstream of all five `r1=9` sites: `0x63941a0a` (in `0x63941720`), `0x6394260a` (in `0x63942428`), `0x63943b04` (in `0x63943864`), and `0x63949a1a` + `0x63949bec` (in `0x63949358`).
2. Explain what flag/status/state check triggers each site, whether `0x63949358` (or a caller above the four functions) pairs `0x14` (P0) and `0x15` (P1) together, and whether any guard reads `0x641f0830` (`selector1`), `0x64653a24`, `0x64653a78` (`state`), `0x641f097c`/`0x641f0988`, or geometry (`2160`/`2048`/`540`/`512`).

### Sub-Agent 3 — All writers to `0x641f0830`, `0x64653a24`, and `0x641f097c` / `0x641f0988`
1. Using `gotxref.py`, `picmap.py`, `picxref.py`, and `recscan.py`, find EVERY writer to:
   - `0x641f0830` (`selector1`, and compare against `0x641f082c` `selector0`, base `0x641f0828`),
   - `0x64653a24` (`invalidation_byte`, base `0x64653a20`),
   - `0x641f097c` and `0x641f0988` (`apl_bank_ext +0x1c/+0x28`, base `0x641f0960` / `0x641f0974`), and identify the semantic role of those two `0 -> 1` words.
2. Determine whether `selector1 = -1` (`0x641f0830`) is merely cleared by teardown/reopen (`FUN_63776a44`/`0x63776c18`/`0x6377839c`) and only populated later at `state 1 -> 2` (symptom), OR whether an unpatched lookup/validator actively writes `-1` to `0x641f0830` or `1` to `0x641f097c`/`0x641f0988` under 2048 shrink (cause).

---

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE125A_REPORT.md` and append a **Wave 125a** section to `research/deep_analysis/WALL_B_TRACE.md`.
2. Run the full `HANDOFF.md §6` gate suite with `FW=...` set, plus `wave56.py`, `scripts/trace_rt_t14_selector.py`, `scripts/decode_yuv_probe.py --selftest`, and static tool selftests (`picmap`, `picxref`, `gotxref`, `recscan`); report every result.
3. State explicitly:
   - Is `0x638e616c` (or nearby aligned site) hook-safe for a `B.W` caller trace, and can any `0x14`/`0x15` reopen bypass it?
   - What triggers/pairs the five `r1=9` calls?
   - Is `selector1 = -1` / `0x641f097c`/`0x641f0988 = 1` cause or symptom, and did 125a reveal a direct data/table fix (no hook needed) OR confirm proceeding to Wave 125b (`0x638e616c` caller-trace `.mod` in `0x64695f00..0x6469617f`)?
4. State plainly that nothing was built, armed, or touched on the camera, and no commit was made. Concise summary (<= 25 lines).
