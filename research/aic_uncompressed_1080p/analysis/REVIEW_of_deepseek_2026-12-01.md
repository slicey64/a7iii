# Architect+Codex review of DEEPSEEK_FINDINGS.md (2026-12-01)

Verified against av-cam.bin with capstone (venv) + the exported decompiles. Two reviewers:
the architect (Claude) and the Codex worker. Independent agreement where noted.

## What holds up (accept)
- **Spica hypothesis is correctly broken.** The Spica units are 0x35/0x33/0x34 (init at
  FUN_63a447c4), NOT the encoder-feeding units 0x52-0x57/0x78-0x7d. The architect's earlier
  "Spica = root cause" lead is withdrawn.
- **Stock bytes for both per-frame functions MATCH the firmware** at 0x63957D5C / 0x63957FD8
  (re-extracted). r4 IS the context base (both prologues `mov r4,r0`; stock reads
  `[r0,#0xd64]` before touching r0, so `[r4,#…]` is equivalent and safe).
- **The core insight is almost certainly right:** two per-frame AIC cfg writers
  FUN_63957D50 / FUN_63957FCC hard-stamp AIC **mode 4** every buffer to the encoder-feeding
  units; hd_comp0 never patches them, so they stomp the Get-path mode 6 → 64px "AIC block"
  stripes. This is a much stronger lead than Spica.

## What is WRONG with DeepSeek's proposed patch bytes (reject as written)
Two independent defects — DO NOT flash/apply the §3.3 strings:
1. **Dropped zero-stores feed garbage to the unit.** The §3.3 patches omit the stock zero
   writes to cfg `+0xC` (word3) and `+0x14` (word5). Tracing the consumer: dispatcher
   FUN_637760ec packs `(char)cfg[3]` and `(char)cfg[5]` into `local_28`, and FUN_63d54140
   writes those to the per-unit record at `+7`/`+8`. So these fields DO reach the HW record —
   DeepSeek's "diagnostic shadow only" claim is wrong. Leaving them uninitialized is garbage
   into the AIC config AND not a no-op for comp=1 (stock = 0). (architect)
2. **Patch A changes r3 at the bl.** Stock leaves r3=7 going into `bl FUN_63cc94f4`; the §3.3
   Patch A leaves r3=mode(4/6). r3 is param_4, consumed by FUN_63cc94f4→FUN_637760ec
   (`(char)param_4`→record+0xe, `param_4>>16`→local_24). So it changes the record and is not
   a no-op. (Codex)

## Corrected minimal patch (verified by disassembly)
The stock code REUSES r3: mode(4) → `adds #3` → fmt(7). Exploit that instead of dropping
stores. Only the **mode byte** changes vs stock; fmt, stride, all zero-stores, and r3-at-bl
are byte-identical. UNCONDITIONAL mode 6 — acceptable under hd_comp0's apply→record→putback
model (it's only live during the uncompressed session; put back / battery pull after).

### Patch A — FUN_63957D50
- `0x63957D66`: `04 23` → `06 23`   (movs r3,#6  — mode 6)
- `0x63957D70`: `03 33` → `07 23`   (adds r3,#3 → movs r3,#7 — keeps fmt=7 AND r3=7 at bl)

Full 34B window after patch (VA 0x63957D5C):
`00 21 80 22 98 46 ad f8 60 21 06 23 d0 f8 64 0d 56 aa 56 93 07 23 59 91 5a 91 5b 91 ad f8 62 11 57 93`

### Patch B — FUN_63957FCC
- `0x63957FE2`: `04 23` → `06 23`   (movs r3,#6 — mode 6)
- `0x63957FEC`: `04 3b` → `06 3b`   (subs r3,#4 → subs r3,#6 — keeps the zero-stores at 0 and r3=0 at bl)

Full 34B window after patch (VA 0x63957FD8):
`07 21 80 22 1e 46 ad f8 d8 21 06 23 d0 f8 64 0d 74 aa 74 93 06 3b 75 91 77 93 78 93 79 93 ad f8 da 31`

Each is 2 instructions / effectively 1–3 changed bytes; re-disassembled: ONLY cfg[0] (mode)
differs from stock. No dropped stores, param_4 preserved.

## Still a HYPOTHESIS until camera-tested
- No record-time port snapshot proves these two writers actually fire (and are the LAST
  writer) during recording on THIS body. DeepSeek inferred it from the 2nd analyst's body's
  live dump (exact match to the decompiled writers) — plausible, not proven here.
- The FUN_6393018c "Free" path can write mode 7 on release; if it runs mid-record it would
  override. Unproven from static alone.
- If these patches (on top of hd_comp0) still show stripes, the decisive next step is a
  record-time or immediately-post-stop AIC port-register dump to see the last writer per unit.

## Test plan
1. Build a kit variant = hd_comp0 + these two 2-instruction edits (call it `aic_perframe`).
2. Verify offline: only cfg mode byte differs from stock in both functions; all other
   consumed fields identical.
3. Apply on top of hd_comp0, record 1080p 24p 50M, dump, putback. Compare the clip to the
   64px-stripe baseline.

---

# FOLLOW-UP STATIC ANALYSIS (architect, 2026-12-01) — the ownership arbitration

This explains the body/timing dependence (clean C0002 vs garbage here, "apply right before
recording") — the single biggest open mystery.

## The mechanism
AIC units 0x52-0x57 / 0x78-0x7d feed the encoder. Their mode (4 = AIC-tiled, 6 = uncompressed)
is written by MULTIPLE subsystems, arbitrated by a small runtime OWNER TABLE:

- Owner table: 6 entries (2 banks x 3 ports) at ~`0x641EF4F4`, indexed `(bank*3+port)*4`.
  - getter `FUN_637760d8(port,bank)` = TABLE[bank*3+port]
  - setter `FUN_637760ac(port,bank,handle)` = claim ownership
  - clear-all `FUN_637760c0` = zero all 6
  - readiness array `FUN_63776098(port,bank)` (sibling table, checked first)
- The per-frame write path `FUN_63cc94f4(handle, port, &cfg, r3)`:
  1. bank = handle>>31 (`FUN_63cc8c9a`)
  2. if readiness `FUN_63776098(0,bank) != 1` -> return 2 (no write)
  3. if `FUN_637760d8(0,bank) != handle` -> return 4 (NO WRITE)
  4. else program the unit via dispatcher `FUN_637760ec` (mode from cfg)
- The dispatcher does NOT claim ownership. Ownership is set/cleared by the SyncResMgr
  Get (`FUN_63930bc4`) / Free (`FUN_6393018c`) paths.

## Consequence (the key insight)
The per-frame mode-4 stamp from `FUN_63957D50`/`FUN_63957FCC` lands ONLY while the movie
producer's handle owns the AIC port. During active recording the producer owns it, so every
buffer re-stamps mode 4 and overwrites hd_comp0's one-shot mode-6 (set at Get) -> the encoder
reads linear uncompressed data as 64-byte AIC tiles -> 64px green stripes. Whether/when the
producer owns the port is RUNTIME state, which is why the identical binary is clean on the
author's body and garbage here, and why the kit says "apply right before recording."

## Fix implication
- Our corrected per-frame patch (force mode 6 when the write lands) is the right lever
  PRECISELY in the ownership state the user is in (persistent stripes => producer owns the
  port => per-frame writes land => they are the stomp). So the patch should bite.
- A one-shot mode-6 (hd_comp0 alone) can never be enough while a per-frame writer owns and
  re-stamps. A complete fix makes EVERY writer of these units emit mode 6 under comp=0:
  Get path (hd_comp0 does), the two per-frame writers (our patch), and possibly the Free
  path (`FUN_6393018c`, mode 7) if it can run mid-record (under review).
- This also means: no RAM patch can be proven sufficient without a record-time AIC port dump,
  because sufficiency depends on which writers actually fire+own during recording.

---

# CODEX CONFIRMATION (per-frame ports + Free path) 2026-12-01

- **Per-frame writers hit the ENCODER units — CONFIRMED.** FUN_63957D50 passes ports
  0,1,0xb,3,4,0x11,0xa,0x10 and FUN_63957FCC passes 7,1,0xb,3,4,0x11,0xa,0x10,6 to
  FUN_63cc94f4; the low ports map cleanly to units 0x52,0x53,0x54,0x78,0x79,0x7a (encoder
  units), none are Spica's 0x33/0x34/0x35. (Some high-selector unit ids are fuzzy because
  those dispatcher cases reassign/skip, but the mode-4 stamp on encoder units is certain.)
- **Mode 4 is unconditional in stock — CONFIRMED.** No comp/mode gate in either function;
  our force-to-6 patch is the correct minimal change.
- **Free path (FUN_6393018c, case 0x14/0x15): writes mode 7 to a SUBSET of encoder units
  (0x52,0x79,0x53,0x78,0x54), timing UNCLEAR.** It's a resource-release path; it should only
  run when the movie pipeline releases the ports (i.e. at stop), not mid-record — but static
  code can't prove it won't fire mid-record. RESIDUAL RISK: if it does, it re-stamps mode 7.
- **Channel-create writers (FUN_63cc8d74/dcc) already use mode 6** (cfg from FUN_63cc8d40/56)
  — not a problem.

## Artifact tie-out (closes the loop)
AIC (mode 4) tiles width to 64 (`roundup(w,64)`, the `#0x40` in the sizer). Detiling linear
uncompressed data as 64-wide AIC tiles produces a period-64 column pattern — which is exactly
the measured 64px column-autocorrelation (~0.94) in C0163/C0164/C0165. The mechanism predicts
the observed artifact quantitatively.

## FINAL PATCH SET to try on camera (offline-verified where noted)
1. hd_comp0 (Get path -> mode 6 at acquire; YC comp=0; encoder avc422). [existing]
2. saic_fix (removes err:0x04; optional — not picture-related). [existing]
3. **per-frame mode-6 (NEW, corrected & disassembly-verified):**
   - A FUN_63957D50: 0x63957D66 04 23->06 23 ; 0x63957D70 03 33->07 23
   - B FUN_63957FCC: 0x63957FE2 04 23->06 23 ; 0x63957FEC 04 3b->06 3b
4. (hold) Free-path mode-7 neutralize (FUN_6393018c case 0x14/0x15) — only if #3 still stripes.

## The one thing static cannot settle
Which writer fires last / owns the port during the actual recording. A record-time (or
immediately-post-stop) AIC port-register dump of units 0x52-0x57/0x78-0x7d is the decisive
experiment. Everything above is a coherent, verified static model; the camera confirms it.
