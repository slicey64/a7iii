# Wave 121 probe — how to read the two clips (corrected after Gemini reply-55 arbitration)

Recorded 2026-12-15. The probe `RouteFYuvProbe.mod`
`e9bf4e75e6748054dd6339b35362a2ab855d22a9b813b9d89f9ca7a13aa178aa` is GO as
built. Two corrections to how its output is interpreted, both load-bearing.

## 1. Trampoline address — verified, not a bug

Reply 55 §2 prose said armed hook `0x646963f5`. **The built module actually arms
`0x64696415`** (`TRAMP_VA 0x64696414`, `TRAMP_HOOK = TRAMP_VA | 1`). Verified in
source: scratch page `0x64696000` + `SCRATCH_OFF 0x300` + `TRAMP_OFFSET 0x114` =
`0x64696414`; the hook write at line 683 uses `TRAMP_HOOK`; no `0x646963f4`
constant survives anywhere; decoder asserts 29 words. The `0x646963f4` was stale
copy-paste from reply 54's 21-word layout. **No rebuild needed.**

Minor: base `0x64347154` is in the `.bss` zero-fill range
(`0x64045400..0x64696c00`), not initialized `.data`. No effect on live
`/dev/mem` reads.

## 2. The mint slot does NOT test consumer staleness — do not misread it

`idx 21/22` = `0x64347570` / `0x643475a4` = manager row `+0x0c`. **This is the
OUTPUT pointer `0x6393132e` passes to `FUN_63776a44`**, which increments the
counter AND stores the fresh handle straight back into that same slot on every
open. So `idx 21/22 == idx 13/18 == ~0xdd` is the EXPECTED baseline whenever
`0x6393132e` drove the counter. **It confirms mint-side attribution; it does NOT
falsify staleness at the validator.** My reply-55 §5 table was wrong to treat
"handle tracks counter" as falsification — it conflated the mint slot with the
check slot.

**What actually tests consumer-side staleness in this probe:** compare
`idx 19/20` (`0x64355958` / `0x6435595c`, the `Sequence_MovieSplit` global table)
against `idx 13/18` (`0x641ef4f4` / `0x641ef500`) — and only if Clip 1 shows the
global table holding live handles at stock.

**Residual blind spot:** `[seq+0xd64]` (used by `0x63957d50`, `0x63957fcc`, and
`0x63949358 -> 0x63957a10`) is NOT addressable statically and is NOT in the
probe. Even if `idx 21/22` and `idx 19/20` both track `~0xdd` in Clip 2,
`[seq+0xd64]` staleness is unobserved. A negative on the global table narrows
staleness to `[seq+0xd64]`; it does not clear it.

## Corrected Clip-2 decision matrix (evaluate against Clip 1 stock)

| Clip 2 mid-REC observation | What it establishes |
|---|---|
| `idx 21/22` **equals** `idx 13/18` (`~0xdd`) | Confirms `0x6393132e` (`0x14`/`0x15`) spun the counters. Does NOT falsify consumer staleness. |
| `idx 21/22` **lags** `idx 13/18` | Something other than `0x6393132e` (indirect/unindexed caller of `FUN_63776a44` or `0x6377601c`) is bumping the counter, or row `+0x0c` is clobbered afterward. |
| `idx 19/20` hold handles in Clip 1 and **lag** `idx 13/18` in Clip 2 | **Stale handle confirmed** on the global-table path. No `.text` hook needed. |
| `idx 19/20` hold handles in Clip 1 and **track** `idx 13/18` in Clip 2 | Global-table path is fresh. Staleness narrowed to `[seq+0xd64]` alone (or `0x63776eb0` fails a different gate / succeeds before each reopen). |
| `idx 26/27/28` (`0x646bcb38`/`0d8`/`7b8`) stay `{1,0x15/0x14}` | Those three `.data` rows are static lookup tables, not re-arm latches (expected). |

## Clip 1 must verify first

Before trusting any Clip 2 reading: confirm Clip 1 (stock, `state=[2,2]`) shows
`idx 21/22` = `0x00000002` / `0x80000002` (matching `idx 13/18`), i.e. row
`+0x0c` actually retains the handle at steady state rather than being cleared to
0 or reused as scratch. If it is cleared, the slot is not a handle store and the
mint-side reads are uninterpretable.

## After the clips (not blocking)

One-hop-up static trace from `0x63949358` — the function that calls BOTH the
`r1=9` reopen wrapper (`0x63949a1a`/`0x63949bec`) AND the `[r4+0xd64]` validation
(`0x6394a074`). It sits above both the storm and the `seq+0xd64` population, so
it is the narrowest pass that could expose both. Then the `0x63777824`
return-code hook only if static code still leaves the gate or trigger open.
