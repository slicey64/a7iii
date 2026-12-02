# Review of DEEPSEEK_REVIEW_2 — Claude + Codex, firmware-grounded (2026-12-01)

**Reviewers:** Claude (this session) and Codex (independent pass, §B).
**Method:** every load-bearing claim re-checked against the actual firmware bytes with
capstone (ARM Thumb-2, base 0x635C6000), the metrics reproduced on the user's own clips,
the clean control viewed as pixels, and a full-image BL caller scan. The kit author's clip
was not used. Firmware stays local; this doc is safe to commit (no firmware bytes beyond the
short instruction/patch excerpts already in the public analysis).

## A. Claude's independent verdict

**Bottom line:** DeepSeek's disassembly is accurate at every site I checked, its clean-control
finding is real, and its mechanism (a compression stage still running mode 4 after comp=0) is
coherent. The single most valuable, lowest-risk action is the **encoder-only 1080p route
(§9.2)** — it is backed by a verified clean 4:2:2 10-bit control (C0136) and touches nothing on
the producer side. The "full uncompressed" patches (transfer cfg / Spica) are plausible but
carry real risk and internal tension; treat them as later, one-lever-at-a-time experiments.

### A.1 What I verified against the firmware (CONFIRMED)

| # | Claim | Site | Result |
|---|---|---|---|
| 1 | case1 mode-4 constant | `0x63941834` | `04 27` `movs r7,#4` — **exact**; followed by `r8=7`(fmt), `sb=0x80`(stride): a `{4,7,0x80}` cfg |
| 2 | case2 mode-4 constant | `0x63941bc6` | `4f f0 04 09` `mov.w r9,#4` — **exact** |
| 3 | VFX-B mode-4 constant | `0x63943ec2` | `4f f0 04 08` `mov.w r8,#4` — **exact**; stored `str.w r8,[sp,#0x540]` at `0x63943ed2` |
| 4 | `FUN_63d72dbe` is an unrolled 7-word copy; cfg[0]=mode; §4.1 patch safe | `0x63d72dbe` | **CONFIRMED**: ldr/str pairs for [r1+0..0x18], then `movs r3,#0; str r3,[r2+0x1c]; bx lr`. No loop. r3 scratch, r1/r2 preserved. `0b 68 -> 06 23` forces only word0 to 6. |
| 5 | Spica comp store | `0x63931570` | `cd f8 64 34` `str.w r3,[sp,#0x464]` — **exact**; preceded by `movs r5,#0` and `subs r3,#2`. Patch to `…54` (store r5=0) is byte-valid. *Semantics flagged below.* |
| 6 | 6 encoder rows (encoder-only kit) | `0x63e34529/8d/f1`, `0x63e38bd4/fc/c24` | stock bytes `642901000507` / `000101030507` — **all 6 exact**; kit is buildable as-is |
| 7 | hd_comp0 patched a *different* VFX fn | `FUN_63958ef4` | **CONFIRMED** via BL scan: 8 callers, none are `FUN_63941720`/`63943864` |
| 8 | C0136 is a clean 4:2:2 10-bit control | clip | **CONFIRMED**: reproduced metrics (Ylag64 0.859, 64seg 0.975, **U-V −0.611**, Yuniq 667) and viewed the frame — a real hand/controller scene |
| 9 | garbage vs clean discriminator | metrics | **CONFIRMED**: C0166/C0167 give U-V **+0.98**, 64seg 0.995+, TVx **1.000** (coded data). Clean C0136 TVx 1.345, U-V negative. Script math is sound. |

### A.2 My adversarial caveats (things to weigh, not just agree)

1. **§4.1 (`FUN_63d72dbe` mode-6) is genuinely broad.** My BL scan found **18 callers of the
   transfer API `FUN_63a418e8`** across subsystems — not only the movie producer
   (`0x63941910`, `0x63941c78`, `0x63943f72`) and record-family (`0x6393b6c0/d0`,
   `0x6393c0ea/f6`, `0x6394339c`), but also `0x6372bd02`, `0x6373d1c2/3ae/4d2`, `0x63aa7d2c`,
   `0x63b28e1e`, `0x63cc16f8`, `0x63cc1bc4` (stills/playback/other). Forcing word0=6 in the
   shared copy hits all of them. Prefer the surgical **T1/T2/T3** constants, or better, don't
   run it at all until the cheap route is tried.
2. **The two per-frame producers are invoked indirectly.** `FUN_63941720` and `FUN_63943864`
   have **zero direct BL callers** — they're dispatched as per-frame callbacks (function
   pointers). So "these run during 1080p 50M recording" is *inferred*, not proven. A
   record-time confirmation (the ctx/`0x64753b7c` dump DeepSeek proposes, or a trace) is
   needed before trusting the transfer-cfg theory as the cause.
3. **Spica §9.3 semantics are unproven.** `0x63931570` stores `r3` to **five** consecutive
   slots (`+0x464/468/46c/470/474`); the claim that `+0x464` alone is "comp" and the rest are
   unrelated "desc[3..6]" is not established from the disasm — it may be arbitrary which slot
   you zero. What feeds `subs r3,#2` (and thus the stored value) should be traced before
   trusting this one-byte patch. Lower confidence than the transfer-cfg sites. *(Codex asked
   to adjudicate — see §B.)*
4. **Internal tension: §2 vs §9.3.** §2 says the per-frame transfer cfg is the stomp; §9.3 says
   Spica upstream is, and that a transfer-only fix "cannot fix a Spica-compressed frame." Both
   can't be the sole cause. This is why a combined patch would be uninterpretable — isolate.
5. **C0161 (8-bit control) not locally reproducible.** The 8-bit d422 clip that supposedly
   rules out the bit-depth-doubling theory is not on local disk (GoogleDrive/cloud). I could
   not re-measure it. The conclusion is still supported independently by TVx≈1.0 (the structure
   is coded data, not a mis-read 8-bit buffer), but the specific C0161 row is DeepSeek's, not re-verified here.
6. **Encoder-only is not "uncompressed."** It yields 4:2:0-origin chroma upsampled into a 4:2:2
   10-bit container, 8-bit source tonality — the realistic ceiling, exactly like C0136. Clean
   and reproducible, but not the true-uncompressed goal. Set expectations accordingly.

### A.3 Recommended test order (my take; matches DeepSeek §9.8 with a safety tweak)

1. **Encoder-only 1080p avc422** — build from the 6 verified encoder rows only; producer/YC/
   VFX/SAIC all stock. Highest probability of a clean result (C0136 is the proof), lowest risk.
   Likely the deliverable.
2. If uncompressed is still wanted: **surgical transfer cfg** T1/T2/T3 (`0x63941834`/`0x63941bc6`/
   `0x63943ec2` mode 4->6) on top of perframe — NOT the broad §4.1 `FUN_63d72dbe` patch. Dump
   the ctx/`0x64753b7c` state in the same session to confirm the producers even ran.
3. Only if (2) is still coded: add the Spica `0x63931570` byte **alone**, after tracing its
   descriptor semantics. One lever per recording so the result is interpretable.
4. Re-run `clip_artifact_metrics.py` on every clip; clean = U-V negative + scene-like luma.

## B. Codex independent pass (verdicts are Codex's own output)

Codex re-disassembled the same sites independently. Summary of its verdicts:

1. **Mode-4 constants — CONFIRMED.** Same bytes as above. Codex additionally located the
   stores: r7 → `[sp,#0x140]`/`[sp,#0x15c]` (`0x639418b4`/`0x639418de`); r9 → the same two
   slots (`0x63941c28`/`0x63941c4e`); r8 → `[sp,#0x540]`/`[sp,#0x524]`
   (`0x63943ed2`/`0x63943f0a`). Corroborates that mode 4 is written into the stack cfg
   records. Codex notes the bytes don't prove *which* downstream field/unit consumes it.

2. **`FUN_63d72dbe` patch — UNCERTAIN (more cautious than my read).** Codex agrees the function
   is unrolled, r3 scratch, r1/r2 preserved, and the patch changes only destination word0. But
   it refused to call the patch safe **because it could not enumerate the callers**: if any
   caller copies a non-AIC struct, word0 is silently forced to 6. → *Resolved by my caller
   scan (§C): 6 direct callers, all inside `FUN_63a418e8`, which has 18 callers across
   subsystems — so the caution is justified and the patch is confirmed broad/unsafe.*

3. **Spica `+0x464` — CONFIRMED as a real comp-field edit (overrules my "arbitrary" caveat).**
   Codex traced the descriptor base to `sp+0x45c`, so `+0x464` = descriptor word 2, and the
   callee reads `desc+8` as comp (`desc+4` as mode). The five `str.w r3` are *different* fields
   that happen to share value 1; zeroing only `0x63931570` sets comp=0 cleanly. So my suspicion
   that it was one of five identical words was **wrong** — the edit is targeted and legitimate.
   **However**, Codex confirms this path configures units `0x33/0x34/0x35`, which are **not**
   the encoder-feeding set — so the comp edit is correct but **may not affect the stripes**.

4. **Encoder rows — BROKEN as a *demonstrated* clean 4:2:2 result.** Stock/target bytes match.
   `0x7a` is consistent with H.264 profile_idc 122 (High 4:2:2), but Codex could not map the
   other byte positions to chroma-format/bit-depth, could not confirm the compared 4K rows are
   the known-clean config, and found nothing proving the 1080p encoder accepts 4:2:2 when 4K
   does. Crucially: these edits leave the producer/AIC stock, so they **cannot test the stripe
   cause** — they are a *different approach*, not a stripe fix.

Codex's recommendations: (a) first on-camera test should be the **mode-gated per-frame mode-4
writers** (claim-1 sites, mode→6 only when comp==0), not the broad `0x63d72dbe` patch and not
the encoder rows; (b) open points: enumerate `FUN_63d72dbe` callers, the Spica unit-set
mismatch, and the unverified encoder-row chroma/depth semantics.

## C. Reconciliation & final recommendation

**Where Claude and Codex agree:** the three mode-4 constants are real and get stored into the
per-frame cfg records; the broad §4.1 `FUN_63d72dbe` patch is **not safe** as written; the
right *stripe-cause* experiment is a **comp-gated surgical** mode-6 edit at the per-frame
writers, one lever at a time, ideally with a record-time dump to confirm those writers run.

**Where Codex corrected me:** the Spica `+0x464` edit is a legitimate comp-field change
(`desc+8`), not an arbitrary one of five words — but it targets units `0x33/0x34/0x35`, not the
encoder-feeding units, so its effect on the stripes is unproven. Lower priority than the
transfer-cfg lever.

**Where I close Codex's main open point:** a full-image BL scan shows `FUN_63d72dbe` has **6
direct callers, all inside `FUN_63a418e8`** (`0x63a418fa/906/9ba/9c8/9d4/9e0`), and
`FUN_63a418e8` has **18 callers** spanning movie (`0x63941910`, `0x63941c78`, `0x63943f72`),
record-family (`0x6393b6c0/d0`, `0x6393c0ea/f6`, `0x6394339c`) and **non-movie** subsystems
(`0x6372bd02`, `0x6373d1c2/3ae/4d2`, `0x63aa7d2c`, `0x63b28e1e`, `0x63cc16f8/1bc4/1c32`,
`0x63d886a4`). So §4.1 would rewrite word0 of every struct those paths copy — confirmed unsafe.

**The two goals are different, and the right test depends on which one the user wants:**

- **Goal A — a clean, usable 4:2:2 10-bit 1080p *file* (pragmatic win).** Use the **encoder-only
  1080p route**. It does *not* fix the uncompressed stripes (Codex is right about that); it
  *avoids* them by keeping the producer stock (comp=1/AIC, known-clean) and only changing the
  encoder rows — exactly the approach that produced the verified-clean 4K C0136. Cheapest, lowest
  risk. Open risk: static analysis can't confirm the 1080p encoder accepts 4:2:2 (the 4K path
  does); the camera test settles it. Chroma is 4:2:0-origin upsampled to a 4:2:2 container,
  8-bit tonality. **And a clean 4:2:2 10-bit deliverable already exists today**: record 4K
  avc422 (C0136 path) and downscale to 1080p in post.

- **Goal B — true clean *uncompressed* 4:2:2 (fix the stripes).** First experiment: the
  **comp-gated surgical mode edit** at the per-frame writers T1/T2/T3
  (`0x63941834`/`0x63941bc6`/`0x63943ec2`, mode 4→6 when comp==0), on top of perframe — **not**
  the broad `0x63d72dbe` patch, **not** Spica first. Same session, add the `ctx+0x140`/`+0x7cc`
  and VFX-global `0x64753b7c` read-only dump DeepSeek proposed to confirm the writers actually
  run at record time (they're indirect/callback-dispatched, so this is still inferred). Only if
  that is still coded, add the Spica comp byte alone, then audit the remaining
  `FUN_63a4af18` transfer callers.

**Recommended order:** (1) encoder-only 1080p avc422 — most likely to hand you a clean file;
(2) if true uncompressed is still wanted, the comp-gated per-frame mode edit + record-time ctx
dump; (3) Spica / remaining transfer callers last. Re-run `clip_artifact_metrics.py` on every
new clip (clean = U-V negative, scene-like luma, TVx > 1).

**Still unproven by anyone (be honest):** that the per-frame transfer writers run during 1080p
50M record; that the 1080p encoder accepts 4:2:2; and that *any* RAM patch yields clean
true-uncompressed on this body. The encoder-only route and the 4K-downscale fallback are the
only paths with direct empirical support (C0136).
