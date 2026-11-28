# 04 — Status & next steps

_As of 2026-11-27._

## Where things stand
- **Open gate:** WALL CONFIRMED (2026-11-28, via test18). VTOTAL is software-computed (not hardware-fixed),
  but the only lever is executable code at `0x63b65f48`, and the K2 kit cannot persistently patch code —
  only data patches stick (proven: guard flag persisted, code bytes reverted in the same apply). No
  persistent data seed for VTOTAL exists. Open gate is not achievable with the RAM-patch kit. See
  01-open-gate.md UPDATE. Only a permanent firmware reflash could target it (brick risk, out of scope).
- **10-bit:** likely a processor-generation wall. Config path is parameterized and carries 10-bit values, but
  no 4K 10-bit row exists and the body emits no 10-bit anywhere. One cheap test would make it definitive.

## Next steps — open gate (Path A)
1. **[Ghidra, in progress]** Decompile `FUN_63b74f28` at C level. Identify:
   - the exact field that becomes the receiver VTOTAL (the one gating frame completion);
   - whether the base `0x1296` is a literal here or an argument from an upstream mode table.
2. Build a kit step that patches either the base literal `0x1296 → larger` (blunt) or the VTOTAL field's
   derivation (surgical). ROM code, so it persists.
3. Camera test: apply, record full-frame 24p, check whether the taller frame keeps moving (no freeze).
   - Also re-dump `rt_t18`/`rt_t40` and confirm VTOTAL changed from 3734.

## Next steps — open gate (Path B, parallel)
- Try patching the SGC frame-start predicate (`0x637a8928`/`0x637a8948`) or `SetZpdPreOutParams` resource
  check (`0x637a1e26`) so the receiver tolerates the longer frame instead of misfiring.

## Next steps — 10-bit (if revisited)
- Read-only: run the `encscan` step after a 4K record; confirm it locates the live `avsc_open_param` and read
  the current `targetVideoFormat`/`pictureQuality` bytes.
- Definitive test: build a *correct* profile-row patch (the Antigravity one is mislabeled — see 02), patch a
  selected row to `122/2/1`, record, `ffprobe` for real 10-bit vs 8-in-10 padding / codec reject.

## Open questions / don't-forget
- Which of `FUN_63b74f28`'s ~20 field writes is the frame-completion VTOTAL?
- Does the receiver re-read VTOTAL per frame, or latch it into hardware at init? (Decides whether a live RAM
  patch could ever work, vs. needing the ROM generator patch.)
- Test-name collisions: author's kit test16/17 ≠ my earlier test16. Keep notes straight.
