# Task: Wave 120 — Follow the Minted Handle to Its Sink, Then Build the Zero-Hook Probe (A7 III FW 4.04)

## Ground Truth (post-Wave 119)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **`0x63776eb0` validates a stored handle against a live counter.** Entry `r0` → `r7` at `0x63776eb8`; entry `r1` → `r6` at `0x63776eb4`; requires `0x63776098(0,profile) == 1`; calls getter `0x637760d8` and compares against `r7` (`cmp r0,r7` at `0x63776ed8`); mismatch returns **code 4** at `0x6377780a`, before the state increment at `0x637777f8/fa`.
- **There is no separate profile argument.** Profile is derived from **`r0 >> 31`** via `0x63cc8c9a`. **Settled this wave, do not re-derive:** `0x63957be2` is `2100` = `movs r1,#0` — it clears `r1`, *not* a profile argument. (Wave 118 and an earlier handoff both described it wrongly.)
- **Counter table, verified at 4-byte alignment:** `0x63e05140 = 0x7fffffff` (P0 threshold), `0x63e05144 = 0xffffffff` (P1 threshold), `0x63e05148 = 0x00000000` (P0 seed), `0x63e0514c = 0x80000000` (P1 seed). Counters run `0x00000001..0x7fffffff` (P0, bit 31 clear) and `0x80000001..0xffffffff` (P1, bit 31 set). **Read 32-bit literals only at 4-byte-aligned addresses.**
- **Counter addresses:** `0x637760d8` reads `0x641ef4f4 + 12*profile` → **P0 `0x641ef4f4`, P1 `0x641ef500`**. `0x63776098` reads `0x641ef50c + 12*profile + 4*index`; index 0 reads `1` in both flowing and stalled clips, so that gate passes under the stall.
- **Whole-image `+0xd64` store census (complete, T3 `STR.W Rt,[Rn,#imm12]` form):** exactly three sites — `0x637bf842 str.w r9,[r3,#0xd64]`, `0x639351c2 str.w r3,[r4,#0xd64]` (ImageParam_Sync `0x639345d8`; `r3 = 0` from `movs` at `0x639351c0`), `0x63b8dda4 str.w r2,[r3,#0xd64]`. Plus 26 `LDR.W` reads. A two-step base adjust (`add rX,#0xd00` then `str [rX,#0x64]`) or a `memcpy` would evade this form; `STRD` is excluded by range (`imm8<<2` maxes at 1020).
- **`0x637bf842` is NOT in APL0.** APL0 spans `0x63773d0c..0x63779600`; `0x637bf842` is ~281 KB past its end, beyond the sensor FE mode selector `0x637872c4` and the `rt_t14` timing installer `0x637b2dc0`. Treat it as a possibly-unrelated struct until object identity is proven.
- **`FUN_63776a44`'s return does not go to `+0xd64`.** At the open call `0x6393132e` in `FUN_63930bc4` (args `r0 = r7 + 52*r6 + 12`, `r1 = 1` for event `0x14` / `2` for `0x15`, `r2 = 0`), the return is `r0 → r8` at `0x63931332`, stored `[sp,#0]` at `0x6393134e`, then passed on by the **tail branch at `0x6393135e`**.
- **Handle sources are not uniform.** `0x63957d50` (BL `0x63957f72`) and `0x63957fcc` (BL `0x6395823a`) read `[r4,#0xd64]`. `0x63957a10` (BL `0x63957bee`) takes incoming `r1`→`r6`→`r0`; its callers are `0x63949358` at `0x6394a074` passing `[r4,#0xd64]`, and **`Sequence_MovieSplit` `0x639475f8` at `0x639484f8` passing `[r7]`, where `r7` is a global table at `0x64355958` via GOT slot `0x6475dee8`, two entries, advanced 4 bytes per iteration**.
- **Object:** setup callers pass the result of BL `0x63d2c33e` as `r0`; `Sequence_MovieSplit` uses the same getter-return base and reaches `+0xe78`, so `+0xd64` is inside that layout. The same object carries geometry: `0x63957a10` reads `seq+0x24`, W2/H2 at `seq+0x14e/+0x150`, `seq+0x152/+0x154`, and stores APL width outputs at `seq+0x156/+0x15a`.
- **`FUN_63776a44` wipes state on every successful open:** it calls byte-zero helper `0x6377650c` at `0x63776b3e` (stores zero to `0x64653a78 + profile` at `0x63776510`) on the success path (`cbnz r0,0x63776adc` at `0x63776aca`), the same path reaching the counter increment at `0x63776b46`.
- **The storm gate reads no geometry.** `FUN_6392fd6c` tests a `0x34`-byte row's byte `+5`, byte `+4`, and dword `+0x10`; it continues only for selectors 3 or 6, returning zero at `0x6392fdc2` for all others including `0x14`/`0x15`. So `cbz r0` at `0x63930c5e` skips the handler for our events; the live route is the **later list loop** (handler at `0x63930e7c`, gated on row byte `+5 == 0` at `0x63930de4` and list count dword `+0x20` nonzero at `0x63930dec`), then the TBH at `0x63930ec8` → case `0x6393131c` → open.
- **Live evidence `[operator-supplied]`,** one cold boot, Movie / Full Frame / XAVC S 4K 24p 100M: Clip 1 stock **flowing** `0x641ef4f4 = 0x00000002`; Clip 2 same boot, 28-target shrink, **stalled** `0x641ef4f4 = 0x000000dd` (**+219 successful opens**); an earlier run `0x38` mid-REC → `0x159` at OFF (**+289**). Roughly **30–48 successful opens per second under the shrink, versus ~zero at stock.** `C0268` after STOP with shrink ON read `state = [1,1]`, so validation does succeed sometimes.
- **Goal:** Trace the minted handle to its storage sink, prove or disprove that `0x64355958`/`0x6435595c` are the two profiles' expected handles, then **build a read-only probe update that tests handle staleness on hardware with no `.text` patching whatsoever.**
- **DO NOT touch the camera, service mode, USB or sudo. Do not arm anything. Do not design, place or arm a `.text` hook.**

## Execution Rules
1. **Steps 1–3 are read-only static** (target <= 8 minutes): no builds during them. **Step 4 is a probe build only** — no `.text` patching, no arming, no camera.
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, and `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3 before consolidating, then do the build.
4. **Sub-agent output budget:** <= 35 lines each (exact VAs, file offsets, verified operands/conditions, explicit gaps).
5. **Follow dataflow, do not blind-scan.** Do not scan 18 MB for generic `add`+`str` patterns, and do not walk all 34 wrapper callers.
6. If a claim cannot be established statically, **say so explicitly**. Correct Ground Truth only with instruction-level evidence, and say so loudly.

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — Object Identity of the Two Non-`ImageParam_Sync` Writers, and `0x63d2c33e`
- **Anchors:** `0x637bf842` (`str.w r9,[r3,#0xd64]`), `0x63b8dda4` (`str.w r2,[r3,#0xd64]`), getter `0x63d2c33e`.
- **Questions:**
  1. At each of `0x637bf842` and `0x63b8dda4`, where does `r3` come from? Does it derive from `0x63d2c33e`, or hold the `Sequence_Movie` object by any other route? If not, say plainly that the site writes an unrelated structure's `+0xd64` and drop it.
  2. What is stored — what produces `r9` at `0x637bf842` and `r2` at `0x63b8dda4`? Is either a counter value or a handle?
  3. **Does `0x63d2c33e` return a fixed `.bss` singleton address, or a single-indirection global pointer?** If it resolves statically, give the address — that makes `seq+0xd64` directly readable by the probe. This is the highest-value question in this track.

### Sub-Agent 2 — Follow the Minted Handle Forward to Its Sink
- **Anchors:** `FUN_63776a44` body from `0x63776b46` to its end; open call `0x6393132e`; `r0→r8` `0x63931332`; `[sp,#0]` store `0x6393134e`; **tail branch target at `0x6393135e`**; global table `0x64355958` / GOT slot `0x6475dee8`.
- **Questions:**
  1. Disassemble `0x63776b46..end` of `FUN_63776a44`: is the handle **returned in `r0`**, or **written through a pointer argument (`*r0`)**, or both? Give the exact instructions.
  2. Resolve the **tail-branch target at `0x6393135e`** and follow the handle into it. Where does it ultimately land — `0x64355958`, `[seq+0xd64]`, both, or neither? Report the storing instruction and addressing mode, including any two-step base adjust or `memcpy`.
  3. **Find every writer to `0x64355958` and `0x6435595c`**, working backward from GOT slot `0x6475dee8`. Give VA, enclosing function, and the stored value's producer. Also list all callers of `FUN_63776a44` — **confirm whether `0x6393132e` is its only caller**, which decides whether events `0x14`/`0x15` are necessarily what spun the counter to `0xdd`/`0x159`.

### Sub-Agent 3 — The Enqueue Side and the Consumer→Reopen Link
- **Anchors:** wrappers `0x638e61be` and `0x638e626a` (each requires a `0x20`-stride row status byte of 1 and passes row`+4` as the selector); self-calls `0x6393161c`/`0x6393168c` guarded by `FUN_6392ff70(0x1a) == 0`; return sites immediately after `0x63957bee`, `0x63957f72`, `0x6395823a`.
- **Questions:**
  1. **What writes selector `0x14` or `0x15`, and status byte `1`, into the `0x20`-stride table** consumed by `0x638e61be`/`0x638e626a`? Give the writers and their guards. Do not enumerate all 34 upstream callers — follow the table.
  2. What does `FUN_6392ff70(0x1a)` check before the self-calls at `0x6393161c`/`0x6393168c`?
  3. **How do `0x63957a10`, `0x63957d50` and `0x63957fcc` handle a nonzero return (code 2 or 4) from `0x63776eb0`?** If a failure return there enqueues a reopen event (`0x14`/`0x15`), that is the direct link between a shrink-sensitive consumer and the open storm — state it explicitly, with the instructions. A clean negative is equally valuable.

---

## Step 4 — Build the Zero-Hook Probe Update (after consolidation; build only, do not arm)

Extend `RouteFYuvProbe` to read, **both mid-REC and in the OFF dump**:

- `0x641ef500` — P1 counter (currently unread; only P0's `0x641ef4f4` is sampled)
- `0x64355958` and `0x6435595c` — the two global-table entries
- `seq+0xd64` — **only if Sub-Agent 1 resolves `0x63d2c33e` to a fixed address**; otherwise omit and say so

Constraints:
- **Preserve existing `MIDREC_SOURCE_ADDRESSES` indices `0..17` exactly**; append new words at 18+ and raise `MIDREC_SNAPSHOT_WORDS`/`MIDREC_SNAPSHOT_LEN`.
- The window is `0x200` bytes at `SCRATCH_OFF 0x300` with `TRAMP_OFFSET 0xe8` and a `0xa0`-byte trampoline, leaving `0x78` bytes of headroom. **If the larger snapshot would push the trampoline past `TRAMP_CAPACITY`, stop and report — do not shrink any existing dump.**
- Keep the echo-back integrity check covering the whole set; keep the arm-time all-zero window check.
- Update `scripts/decode_yuv_probe.py` in step, selftest included.
- **No `.text` edits. Nothing armed. No camera.** Report the new `.mod` SHA-256 and the `MLV2.TAR` digest.

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE120_REPORT.md`; append a **Wave 120** section to `WALL_B_TRACE.md`.
2. State plainly: is `0x64355958`/`0x6435595c` the expected-handle storage, yes/no/unresolved — and is `seq+0xd64` probe-readable?
3. If Sub-Agent 3 found the consumer→reopen link, name the condition and say whether a data/table/flag fix exists that needs no hook at all.
4. Report a concise summary to the user (<= 25 lines), including the two-clip operator sequence for the rebuilt probe.
