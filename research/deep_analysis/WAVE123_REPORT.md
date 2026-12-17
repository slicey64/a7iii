# Wave 123 — pre-build static gates; build stopped

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This report records Codex's read-only firmware disassembly, the required static safety checks, and gate-suite execution. Experiment design, evidence judgement, and verification stay with Claude.

## Outcome

- **[Inferred]** Two of the three pre-build safety gates failed as written, so execution stopped before Step 4. Evidence: Track 1 and Track 3 audit results below and the brief's explicit stop rule.
- **[Inferred]** No Wave 123 module was built; neither `RouteFYuvProbe` nor `decode_yuv_probe.py` was edited; no Wave 123 bundle was generated; and no Unicorn run or build-specific gate was performed. Evidence: command record for this pass, which ended after the read-only selftests.
- **[Inferred]** No Wave 123 module hashes or `MLV2.TAR` digest are available. The requested bundle byte comparison and four-case Unicorn results therefore remain unproduced. Evidence: no Step 4 build or bundle operation ran.

## Pre-build safety gates

### Track 1 — `r7`/`r8` preservation: FAIL as written

- **[Proven-from-firmware]** The conditional `bl` at `0x63777820` targets `0x6396abc0`. The callee does not write `r7/r8`; its `blx` at `0x6396abd2` enters ARM helper `0x63ad313c`, which uses `r0-r3/ip` and saves/restores `r7` on syscall error paths. Nested helper `0x63ad9278` saves/restores `r4-r8`; `0x6396aafc` saves/restores `r4-r7` and leaves `r8` untouched. Evidence: `functions.json` spans and Thumb/ARM disassembly at the listed sites.
- **[Proven-from-firmware]** The bit-clear common path takes the `cbz` at `0x63777818` directly to `0x63777824` and skips that `bl`. Evidence: CFG span and branch target.
- **[Proven-from-firmware]** Track 1's literal all-path condition fails: the code-0 path rewrites `r7` at `0x63776ef4`, `0x63776f02`, `0x6377774a/0x6377774c`, and `r8` at `0x63777068/0x63777070`, `0x637771ca`, `0x63777302`, and `0x6377773c/0x6377773e`. The early code-2/code-4 branches at `0x63776ecc` and `0x63776eda` bypass those writes. Evidence: CFG disassembly of `0x63776eb0`.
- **[Inferred]** Track 1 is a blocker under the stated gate wording even though the early code-2/4 path preserves the handle through the conditional callee. Evidence: comparison of the disassembly result with Track 1's “no other instruction on any path” requirement.

### Track 2 — `r5` reaching the hook: PASS

- **[Proven-from-firmware]** The CFG paths reaching `0x63777824` set `r5` to 2 at `0x63777806`, 4 at `0x6377780a`, or 0 at `0x637777fe`; no other value reaches the hook. Evidence: `functions.json` CFG span for `0x63776eb0` and branch-flow analysis.
- **[Proven-from-firmware]** The bit-clear `cbz` at `0x63777818` targets `0x63777824`; the bit-set path falls through after the `bl`. A halfword-aligned code scan found no branch target at `0x63777826`. Evidence: CFG span and aligned branch-target scan.

### Track 3 — proposed scratch window: FAIL

- **[Proven-from-firmware]** The window `0x64696500..0x646968ff` is referenced: `gotxref.py` resolves GOT slot `0x64753be8` to `0x646965a0`, with loaders at `0x63a8b170` and `0x63a8b4e6`. A full scan found 62 distinct addresses in the proposed window with loader sites (241 rows); `0x646965c0` alone has 87 loader rows. Evidence: `gotxref.py` scan and resolved-slot output against the pinned FW 4.04 image.
- **[Proven-from-firmware]** `picmap`/`picxref` found no reference to sampled address `0x6469672c`; GOT references elsewhere in the proposed window remain. The `0x400` bytes are zero, the range is inside the stated zero-fill interval, it does not overlap the four listed windows, and the `B.W` displacement `0xf1eed8` is within range. Evidence: static tool queries, image-byte check, and interval arithmetic.
- **[Inferred]** Track 3 fails its required unreferenced-window condition, so the proposed accumulator and trampoline addresses are not cleared for use. Evidence: the GOT-loader results above and the brief's cold-window requirement.

## Read-only gate suite

**[Inferred]** Every command listed here completed successfully in selftest mode; Wave counts are from the selftest output. Evidence: captured command results from this pass.

| Gate [Inferred] | Result [Inferred] |
|---|---:|
| `wave40.py selftest` | PASS — 47/47 |
| `wave45.py selftest` | PASS — 26/26 |
| `wave47.py selftest` | PASS — 16/16 |
| `wave48.py selftest` | PASS — 34/34 |
| `wave49.py selftest` | PASS — 37/37 |
| `wave50.py selftest` | PASS — 33/33 |
| `wave51.py selftest` | PASS — 22/22 |
| `wave52.py selftest` | PASS — 29/29 |
| `wave53.py selftest` | PASS — 15/15 |
| `wave54.py selftest` | PASS — 35/35 |
| `wave55.py selftest` | PASS — 21/21 |
| `wave56.py selftest` | PASS — 35/35 |
| `linux/rt_table.py --selftest` | PASS — 37/37 |
| `linux/diff_dump.py --selftest` | PASS |
| `linux/extract_result.py --selftest` | PASS — 6/6 |
| `m3og.py --selftest` | PASS — 0 failed |
| `scripts/trace_rt_t14_selector.py selftest` | PASS — 66/66 |
| `scripts/decode_yuv_probe.py --selftest` | PASS |
| `scripts/picmap.py selftest` | PASS |
| `scripts/picxref.py selftest` | PASS |
| `scripts/gotxref.py selftest` | PASS |
| `scripts/recscan.py selftest` | PASS |

- **[Inferred]** The `build_route_f_yuv_probe.py` build gates, new-module gates, packaging, and Unicorn verification were intentionally not run after the pre-build safety failure. Evidence: the explicit stop rule and this pass's command record.

## Limits and pending work

- **[Inferred]** This static pass cannot establish which live exit path `0x63776eb0` takes, whether `[seq+0xd64]` is stale at runtime, or how the proposed hook would behave in a camera session. Evidence: no module was built or armed and no camera data was collected.
- **[Inferred]** The requested two-clip sequence remains pending: Clip 1 stock plus hook baseline; Clip 2 shrink plus hook; planned ON order hook (while `0x641ef4f4 == 2`), shrink, probe; planned OFF order probe, shrink, hook. It is not an execution instruction until the failed safety gates are resolved and the required modules are built.
- **[Inferred]** Nothing was armed; no camera, service mode, USB, or `sudo` was used; no firmware bytes were written; no live `.text` was changed; and no commit was made. Evidence: this pass's tool activity and workspace changes, limited to this report and the Wave 123 trace entry.
