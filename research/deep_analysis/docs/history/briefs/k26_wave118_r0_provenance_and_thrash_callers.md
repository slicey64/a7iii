# Task: Wave 118 — `r0` Provenance at the Three `0x63776eb0` Call Sites, Open/Teardown Caller Thrash, and the 200-Poll Wait (A7 III FW 4.04)

## Ground Truth (post-Wave 117)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **`0x637760d8` is resolved.** In `0x63776eb0`, entry `r0` is saved in `r7`; the function requires `0x63776098(0, profile) == 1`, then calls `0x637760d8(0, profile)` and compares the result against saved `r7` (`cmp r0,r7` at `0x63776ed8`). Mismatch returns **code 4** at `0x6377780a`. The condition is **equality to the saved input**, not a profile-specific constant.
- **`0x63776098` passes under the stall.** It reads `0x641ef50c + 12*profile + 4*index`, must return `1`, else code 2 at `0x63777806`. Live: `0x641ef50c = 0x00000001` in **both** the flowing and the stalled clip.
- **`0x6377601c` is a bounded counter**, not a handle minter: slot = `table_base + 12*profile + 4*index`; it loads, compares unsigned against a threshold, stores `value+1` or `seed+1`, returns the stored value. **No `ORR`.** Profile selects the *address*.
- **CORRECTION Wave 117 got wrong — carry this forward.** The threshold/seed table was read **misaligned** at `0x63e0513e,+2,+6,+0xa`. `a5 f3` is the tail of the literal at `0x63e0513c` (`0xf3950e00`), not a table start. The real table is 4-byte aligned at `0x63e05140`, verified against the image:
  ```
  0x63e05140  ff ff ff 7f  = 0x7fffffff   P0 rollover threshold
  0x63e05144  ff ff ff ff  = 0xffffffff   P1 rollover threshold
  0x63e05148  00 00 00 00  = 0x00000000   P0 rollover seed
  0x63e0514c  00 00 00 80  = 0x80000000   P1 rollover seed
  ```
  So counters run `0x00000001..0x7fffffff` (P0) and `0x80000001..0xffffffff` (P1). **Bit 31 is a profile tag carried by the seed and preserved by the bounded increment**, consistent with `0x63cc8c9a` recovering `profile = r0 >> 31`. **Read 32-bit literals only at 4-byte-aligned addresses for the whole of this wave.**
- **The increment is on the SUCCESS path.** `0x6377601c` is reached from `FUN_63776a44` at `0x63776b46`, guarded by `FUN_63cc8cb0(..., type 0)` returning 0, profile in `{0,1}`, and `FUN_637785d0(profile)` nonzero. Failures return *before* the increment. Teardown `0x63776c18` does **not** call `0x6377601c`.
- **Live counter values, one cold boot, Movie / Full Frame / XAVC S 4K 24p 100M:**
  - Clip 1, probe only, stock, **flowing** (`state=[2,2]`, `sel=[0,0x13]`, both ports `+0x28` non-zero): `0x641ef4f4 = 0x00000002` — two successful opens since boot.
  - Clip 2, same boot, 28-target shrink + 3 `.text` immediates, **stalled** (`state=[0,0]`, `desc_cnt=[2,0]`, `sel[1]=-1`, both ports `+0x28 = 0`): `0x641ef4f4 = 0x000000dd` — **+219 successful opens**.
  - An earlier run climbed `0x38` mid-REC to `0x159` at OFF — **+289**.
- **Goal:** Discriminate the two live hypotheses **before** any `.text` trace hook is designed or built, and find what is invoking the open path dozens of times per second during a stalled clip when stock 4K24p does it twice per boot.
  - **(A) Generation race.** `0x63776eb0`'s caller passes a handle in `r0`; another caller keeps bumping the same counter; by `cmp r0,r7` the saved value is stale, so it returns code 4 and never reaches the state increment at `0x637777f8/fa`.
  - **(B) Upstream teardown/reopen thrash.** A higher-level caller detects a downstream failure, calls teardown `0x63776c18`, re-opens via `FUN_63776a44`, and loops — minting a new handle and zeroing `state` every cycle.
- **DO NOT MODIFY any `.mod`, `MLV2.TAR`, `libJit.so`, or firmware file. Do not design, place, or arm a hook.**

## Execution Rules (read-only static pass, target <= 12 minutes)
1. **No builds, no staging, no hash pinning, no camera/USB/sudo, no Ghidra headless launches, no whole-partition scans.**
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, and `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3 below. Wait for all 3 before consolidating.
4. **Sub-agent output budget:** <= 35 lines each (exact VAs, file offsets, verified operands/conditions, explicit gaps).
5. If a claim cannot be established statically, **say so explicitly**. A stated gap is useful; a guess is not. A negative in Track 1 is the single most valuable result in this wave.

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — `r0` Provenance at the Three `0x63776eb0` Call Sites (decides hypothesis A)
- **Anchors:** `0x63957a10` at `0x63957bee`, `0x63957d50` at `0x63957f72`, `0x63957fcc` at `0x6395823a` — the only three static callers of `0x63776eb0`. Compare point `cmp r0,r7` at `0x63776ed8`; mismatch exit `0x6377780a` (code 4).
- **Questions:**
  1. For each of the three call sites, where does the `r0` passed to `0x63776eb0` come from — a fresh call to `0x637760d8`, a value returned earlier by `FUN_63776a44`, a stack slot, a `.bss` word, a constant, or something else? Give the exact producing instruction and VA.
  2. If `r0` is counter-derived, how many instructions and how many intervening calls separate the producing read from `cmp r0,r7`? That span is the race window; name any call inside it that can reach `0x6377601c`.
  3. If `r0` is **not** counter-derived, state what it actually is and what an equality failure would then mean. Do not soften a negative.

### Sub-Agent 2 — Who Calls Open (`FUN_63776a44`) and Teardown (`0x63776c18`) (decides hypothesis B)
- **Anchors:** `FUN_63776a44` (increment call at `0x63776b46`), `0x63776c18` (resolved direct caller `0x63930566` in `FUN_6393018c`, event branch `0x14`/`0x15`), `0x6377650c` (byte-zero helper for `0x64653a78[profile]`, traced in Wave 109), state increment `0x637777f8/fa`.
- **Questions:**
  1. Enumerate **every** caller of `FUN_63776a44` and of `0x63776c18`, direct and (where resolvable via `picxref`/`gotxref`) indirect. For each: address, enclosing function, and the guard reaching the call.
  2. Does any single enclosing function reach **both** open and teardown? That function is the thrash loop of hypothesis B — name it, and name the error, timeout, or status condition that triggers the reopen.
  3. Confirm or refute that `0x63776a44` calls `0x6377650c` and thereby zeroes `0x64653a78[profile]`. If it does, give the call site and guard, and state whether `state` is zeroed on **every** open or only a subset. If every open zeroes `state`, say explicitly whether a reopen loop would hold `state=[0,0]` even when `0x63776eb0` returns 0.

### Sub-Agent 3 — The 200-Poll Wait, Counter Init, and Register Contents at `0x63777824`
- **Anchors:** `0x63775f4c(profile)` (polled up to 200 times inside `0x63776c18..0x63776e28`), `0x63775fb4` (suspected initializer for `0x641ef4f4` / `0x641ef500`), `0x63777824` (`28 46 04 b0` = `mov r0,r5; add sp,#0x10`), `0x63778d8c`.
- **Questions:**
  1. Disassemble `0x63775f4c(profile)`: what `.bss` word or MMIO register does it read, what makes it return success, and what writes the value it waits on? Does the 200-poll timeout path set a flag another function tests?
  2. Report `0x63775fb4`'s initial values written to `0x641ef4f4` versus `0x641ef500`. Expectation from the seeds above is `0x00000000` for P0 and `0x80000000` for P1 — confirm or refute, and give the writing instructions.
  3. At the instruction `0x63777824`, state exactly what `r5`, `r6`, `r7` and `r8` hold, with the producing instruction for each. Wave 117 claims `r5` is the return code and `r6` a residual from `0x63778d8c`; verify both. This is a register-content question only — **do not design a trampoline.**

---

## Main Agent Consolidation
1. Write the consolidated report to `research/deep_analysis/WAVE118_REPORT.md`, and append a **Wave 118** section to `WALL_B_TRACE.md` summarising Tracks 1–3.
2. State plainly which hypothesis the evidence supports — **(A)**, **(B)**, **both**, or **neither** — and what specifically decided it.
3. Give a concrete next-step recommendation:
   - If Track 2 names an upstream thrash caller with a statically visible trigger, list it and the exact condition; say whether a data/table/flag fix exists that needs no hook.
   - If a call-time observation is still required, say which single site carries the most discriminating information, and whether a writable `.data`/vtable slot exists as an alternative to an RTOS `.text` hook.
4. Report a concise summary to the user (<= 25 lines).
