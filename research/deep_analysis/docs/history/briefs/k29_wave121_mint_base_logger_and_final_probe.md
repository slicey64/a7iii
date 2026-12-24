# Task: Wave 121 — Resolve the Mint-Side Base (`r7`) and the Logger Sink, Then the Final Zero-Hook Probe Rebuild (A7 III FW 4.04)

## Ground Truth (post-Wave 120)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **The handle is minted into the manager row, validated from elsewhere.** Open: at `0x63931320..0x6393132a` the manager forms output pointer `r7 + 0x34*r6 + 0x0c` and calls `FUN_63776a44` at `0x6393132e`; the minted handle is stored through that pointer into **manager row `+0x0c`**. The return path copies status `r0→r8` at `0x63931332`, `[sp,#0]` at `0x6393134e`, then `b 0x63931272` at `0x6393135e` which calls logger `0x6396abc0`. **The minted handle is NOT stored at `0x64355958`/`0x6435595c` or `[seq+0xd64]`.** `r6` is the event-derived row index: `0x14`→profile 0, `0x15`→profile 1.
- **The validator reads from a different place.** `0x63776eb0` compares a stored handle (`r7`-saved from entry `r0`) against the live counter via getter `0x637760d8`. Its three callers source `r0` from `[seq+0xd64]` (`0x63957d50`, `0x63957fcc`) or the global table `0x64355958` (`Sequence_MovieSplit` `0x639475f8` via GOT slot `0x6475dee8`). **Mint and check are different storage; nothing found links them.**
- **`FUN_63776a44`'s only indexed direct caller is `0x6393132e`**, so events `0x14`/`0x15` are the route that drove the counter (`0x02 → 0xdd` in the stalled clip).
- **The only identified `seq+0xd64` writer stores zero.** Whole-image T3 `STR.W Rt,[Rn,#0xd64]` census = 3 sites: `0x639351c2` (ImageParam_Sync, `r3=0`), `0x637bf842` and `0x63b8dda4` (both unrelated structs via other GOT bases, proven Wave 120). A two-step base adjust (`add`+`str`) or `memcpy` would evade the `STR.W` form; that is the leading explanation for how `seq+0xd64` actually gets its live handle.
- **`0x63d2c33e` is `ldr r0,[r0]; bx lr`** — single-indirection getter, no fixed `.bss` singleton, so `seq+0xd64` is NOT statically addressable.
- **Consumer→reopen link is dead.** After `0x63957bee`/`0x63957f72`/`0x6395823a`, each consumer `cbz`-tests `r0`, sends nonzero to logger `0x6396abc0`, then continues. **They do not enqueue `0x14`/`0x15`.** The storm driver is upstream of all three.
- **Enqueue tables (verified in image):** wrappers `0x638e61be`/`0x638e626a` read base from `0x638e5fe8`, compute `base + 0x20*r1`, require row byte `+0 == 1`, pass row dword `+4` as selector. Bases resolve via GOT `0x64754178`/`0x64758d14`/`0x6475ccf0` to `0x646bca18`/`0x646bcfb8`/`0x646bc698`. **Row 9 of each is pre-populated `.data`:** `0x646bcb38` = (status 1, sel 0x15), `0x646bd0d8` = (1, 0x15), `0x646bc7b8` = (1, 0x14).
- **`FUN_6392ff70(0x1a)`** calls `0x63d40ba8`; nonzero → reads a `0x34`-stride row, returns 0 if row byte `+5 == 0` else byte `+4 XOR 1`. Self-calls `0x6393161c`/`0x6393168c` proceed when the result is 0.
- **`0x63957be2` is `movs r1,#0` — SETTLED, do not re-check.** It clears `r1`; profile comes from `r0 >> 31` via `0x63cc8c9a`. There is no separate profile argument.
- **Counter addresses:** P0 `0x641ef4f4`, P1 `0x641ef500`. Seeds: P0 `0x00000000`, P1 `0x80000000`; bit 31 is the profile tag. **Read 32-bit literals only at 4-byte-aligned addresses.**
- **Probe as built (Wave 120):** `RouteFYuvProbe.mod` SHA-256 `0b0d10baa045255f85663c476f918e8658570e492c70ab5d4cbc6e88243a4119`; `MIDREC_SOURCE_ADDRESSES[0..17]` unchanged, 18=`0x641ef500`, 19=`0x64355958`, 20=`0x6435595c`; 21 words (`0x54`) at scratch `0xa0`; trampoline `0xf4`, VA `0x646963f4`, capacity `0x10c` vs 160-byte trampoline, **`0x6c` bytes spare (~27 words)**.
- **Goal:** two short static lookups, then one final probe rebuild that reads the **mint side** directly. Do not spend the cold boot on uninterpretable words.
- **DO NOT touch the camera, service mode, USB or sudo. Do not arm anything. Do not design, place or arm a `.text` hook.** Step 4 is a probe build only.

## Execution Rules
1. **Tracks 1–3 are read-only static** (target <= 8 min, no builds). **Step 4 is a probe build only** — no `.text` patching, no arming, no camera.
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3, then do the build.
4. **Sub-agent output budget:** <= 35 lines each.
5. Follow dataflow, not blind scans. If a claim cannot be established statically, say so. Correct Ground Truth only with instruction-level evidence, loudly.

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — Resolve the Manager-Row Base `r7` (the mint side)
- **Anchors:** `FUN_63930bc4`; output-pointer formation `0x63931320..0x6393132a` (`r7 + 0x34*r6 + 0x0c`); `FUN_6392ff70(0x1a)` → `0x63d40ba8` (reads a `0x34`-stride row from row index alone, implying a fixed base).
- **Questions:**
  1. Where does `r7` in `FUN_63930bc4` come from? Trace it to a fixed `.bss`/`.data` base if one exists; give the base VA and the producing instruction. If it is caller-supplied and not fixed, say so plainly.
  2. Disassemble `0x63d40ba8`: what base does it use for its `0x34`-stride rows? If it is the **same** base as `FUN_63930bc4`'s `r7`, report the shared VA. This is the likely fixed address.
  3. With the base resolved, give the absolute VAs of: `base + 0x34*0x14 + 0x0c` (P0 handle), `base + 0x34*0x15 + 0x0c` (P1 handle), `base + 0x34*0x14 + 0x04`, `base + 0x34*0x15 + 0x04`, `base + 0x34*0x1a + 0x04`, and the full `0x34`-byte spans of rows `0x14`, `0x15`, `0x1a`. These are the probe additions in Step 4.

### Sub-Agent 2 — The Logger `0x6396abc0`: Does It Write a RAM Ring Buffer?
- **Anchors:** `0x6396abc0`, fed by `0x6393135e` (open status) and by all three validation consumers on nonzero return.
- **Questions:**
  1. Disassemble `0x6396abc0`. Does it write to a fixed `.bss`/`.data` ring buffer or log structure, or only to a volatile/UART sink? Give the buffer base VA, entry stride, and cursor/index variable if present.
  2. If it logs to RAM, what does each entry contain — an error/event code, a timestamp, a caller tag? Enough that an OFF-time dump would be decodable.
  3. Report the exact VAs an OFF-time probe dump would need: buffer base, length, and cursor. If the sink is not RAM, say so and this becomes nothing for Step 4.

### Sub-Agent 3 — What Enqueues `0x14`/`0x15` at 30–48 Hz (storm driver, upstream)
- **Anchors:** 34 indexed callers of wrappers `0x638e61be`/`0x638e626a`; self-calls `0x6393161c`/`0x6393168c`; writers of row `0x1a` bytes `+4`/`+5`; the `0x646bc...` `0x20`-stride tables.
- **Questions:**
  1. **Filter the 34 wrapper callers for those passing `r1 = 9`** (the row index holding `0x14`/`0x15`). Do not walk all 34 — report only the ones that select row 9, with their guards. Is any plausibly frame/VSYNC-driven?
  2. What selectors do the self-calls at `0x6393161c`/`0x6393168c` pass, and what writes row `0x1a`'s bytes `+4`/`+5` that gate `FUN_6392ff70(0x1a) == 0`?
  3. Is any condition on these paths sensitive to the shrink's edits (height 2160→2048, `sub_h`, strip/descriptor total)? A clean negative is valuable — if nothing here reads geometry, say so, because it means the storm trigger is further upstream still.

---

## Step 4 — Final Zero-Hook Probe Rebuild (after consolidation; build only, do not arm)

Keep `MIDREC_SOURCE_ADDRESSES[0..20]` **untouched** (the three Wave 120 additions stay). Using the `0x6c` spare bytes, add **mid-REC** words, in this priority order, as many as fit:
1. P0 handle `base + 0x34*0x14 + 0x0c` and P1 handle `base + 0x34*0x15 + 0x0c` — **only if Sub-Agent 1 resolved the base**; these are the prize (the mint side).
2. `base + 0x34*0x14 + 0x04`, `base + 0x34*0x15 + 0x04`, `base + 0x34*0x1a + 0x04` — row status/selector words.
3. `0x646bcb38`, `0x646bd0d8`, `0x646bc7b8` — the three row-9 entries, to confirm empirically whether status byte stays static 1.

Add **OFF-only** dumps (no mid-REC scratch cost):
- Full `0x34`-byte manager rows `0x14`, `0x15`, `0x1a` (if base resolved).
- The logger ring buffer base/length/cursor (if Sub-Agent 2 found one in RAM).

Constraints:
- **Preserve indices `0..20` exactly**; append at 21+; raise `MIDREC_SNAPSHOT_WORDS`/`LEN`.
- **If the additions would push the trampoline past `TRAMP_CAPACITY`, stop and report** — do not shrink any existing dump. Prioritize the list above; drop from the bottom if space is tight.
- Keep the echo-back integrity check over the whole set and the arm-time all-zero window check.
- Update `scripts/decode_yuv_probe.py` in step, selftest included.
- **No `.text` edits. Nothing armed. No camera.** Report the new `.mod` SHA-256 and `MLV2.TAR` digest.

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE121_REPORT.md`; append a **Wave 121** section to `WALL_B_TRACE.md`.
2. State: did `r7` resolve to a fixed base (yes/no + VA)? Does `0x6396abc0` log to RAM (yes/no + base)? Which probe words made it into the build and which were dropped for space?
3. Give the two-clip operator sequence for the rebuilt probe (Clip 1 stock baseline, Clip 2 28-target shrink, one cold boot, settled Movie mode).
4. Report a concise summary to the user (<= 25 lines).
