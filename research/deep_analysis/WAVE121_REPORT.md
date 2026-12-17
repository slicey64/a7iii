# Wave 121 — Manager mint base, logger sink, and final zero-hook probe

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does
the doing. This report records Codex's firmware disassembly, helper C, build,
and hash pinning. Experiment design, evidence judgement, and verification stay
with Claude.

## Results

- **[Proven-from-firmware]** Static inspection and the probe builder used
  `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`,
  base `0x635c6000`, size `18,449,784` bytes, SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
- **[Proven-from-firmware]** `FUN_63930bc4`'s `r7` is loaded from GOT slot
  `0x6475b67c`, whose image word is `0x64347154`. This is the fixed manager-row
  base used by the mint path.
- **[Proven-from-firmware]** `FUN_6392ff70` reads its `0x34`-stride rows from
  the same GOT slot and base after its call to `0x63d40ba8`. `0x63d40ba8`
  itself does not read rows; it combines two mask words returned by
  `0x6392febc` and returns a boolean. This corrects the premise that the
  helper body itself contains row addressing.
- **[Proven-from-firmware]** `0x6396abc0` formats a message and submits
  dynamically allocated records through the logging queue helpers. It does
  not write a fixed-address RAM ring. Its global at `0x6435967c` is a bounded
  byte-count/quota variable, not a pointer to a ring; no static buffer base,
  length, or entry stride is available for an OFF dump.
- **[Proven-from-firmware]** Across the 34 indexed wrapper call relationships,
  five call sites pass row index 9 to wrapper `0x638e616c`; none pass 9 to
  `0x638e6214`. The wrapper requires row status byte `+0 == 1` and forwards
  row dword `+4` as the event selector. The three table row-9 images are
  `(status=1, selector=0x15)`, `(1,0x15)`, and `(1,0x14)`.
- **[Inferred]** The five row-9 sites are in functions tagged `Sequence`.
  Their static spans show no direct frame/VSYNC source, so the cadence and any
  possible per-frame caller above them remain unresolved. No inspected site
  directly reads the shrink's height, `sub_h`, strip width, or descriptor
  total.
- **[Proven-from-firmware]** The manager handler clears row bytes `+4` and
  `+5` at `0x63930876`/`0x63930878` for indices through `0x2a`; the manager
  completion path sets row `+5` to 1 at `0x639318f8`.
- **[Inferred]** The bounded GOT-loader/manager trace identified no nonzero
  writer to row `+4`. `recscan.py rows` cannot follow the GOT indirection to
  this base, so that zero-access result is not a whole-image negative; any
  other writer remains unresolved.
- **[Inferred]** All eight requested Wave 121 mid-REC words fit. The build
  keeps indices 0–20 unchanged, appends indices 21–28, and leaves `0x4c`
  bytes of trampoline space after the existing 160-byte trampoline. No
  prioritized word was dropped. OFF-only dumps include manager rows `0x14`,
  `0x15`, and `0x1a`; there is no logger ring dump because no fixed ring was
  found.

## Mint-side base and probe addresses

- **[Proven-from-firmware]** In `FUN_63930bc4`, `0x63930bd2` loads a PC-relative
  literal and `0x63930be0` adds PC, forming GOT base `0x647538b4`. At
  `0x63930c70..0x63930c74`, literal `0x7dc8` selects slot `0x6475b67c`; that
  slot contains `0x64347154`, loaded into `r7`. Evidence: the function's
  `functions.json` CFG spans, Thumb operands, aligned image word at the GOT
  slot, and `gotxref.py resolves 0x64347154` (one slot, 21 loaders).
- **[Proven-from-firmware]** `FUN_6392ff70` forms the same PIC base at
  `0x6392ff76`, loads displacement `0x7dc8` at `0x6392ff82..0x6392ff86`, and
  reads the fixed row base from the same slot. Its `mla` at `0x6392ff88`
  multiplies the input row index by `0x34`.
- **[Proven-from-firmware]** In `FUN_63930bc4`, `r7` is loaded from that
  slot at `0x63930c74` and is not written again before the open pointer is
  formed at `0x63931320..0x6393132a`. Direct operand arithmetic gives
  `0x34*0x14=0x410`, `0x34*0x15=0x444`, and `0x34*0x1a=0x548`; this confirms
  the table's addresses below.
- **[Proven-from-firmware]** `0x63d40ba8` is only a mask predicate:
  it calls `0x6392febc`, ANDs the two returned words with its saved inputs,
  ORs them, and returns 0/1. The row load occurs in its caller
  `FUN_6392ff70`, not in `0x63d40ba8`.

| Row [Proven-from-firmware] | Full row span | `+0x04` word | minted handle at `+0x0c` |
|---|---|---:|---:|
| `0x14` / P0 | `[0x64347564, 0x64347598)` | `0x64347568` | `0x64347570` |
| `0x15` / P1 | `[0x64347598, 0x643475cc)` | `0x6434759c` | `0x643475a4` |
| `0x1a` | `[0x6434769c, 0x643476d0)` | `0x643476a0` | — |

- **[Proven-from-firmware]** The spans follow `base + 0x34*index`; the row
  starts and all mid-REC word addresses are 4-byte aligned. Evidence: the
  `mla` instructions in `FUN_63930bc4` and `FUN_6392ff70`, and the literal
  offsets above.
- **[Inferred]** The runtime contents of these rows are not known yet. Their
  new reads let the two-clip capture compare minted-handle words and row
  selector/status words at the mid-REC sample.

## Logger sink

- **[Proven-from-firmware]** `0x6396abc0` formats into a stack buffer capped
  at `0x80` characters, then calls `0x6396aafc` with channel/type 1. If the
  count guard passes, it also submits the same text with type 3. In
  `0x6396aafc`, the allocator requests a variable-size message (`text length
  + 0x20`), fills a header, copies formatted text at record `+0x18`, and
  submits it through the queue helpers. The header includes type, text length,
  callback, and an 8-byte metadata value returned through service ID
  `0x00910042`; the metadata meaning is unresolved. Evidence: logger and
  allocator CFGs plus the service-wrapper call path. This does not establish
  whether that opaque metadata is a timestamp or caller tag.
- **[Proven-from-firmware]** `0x6435967c` is formed by the literal-plus-PC
  path in `0x6396abc0`. `picxref.py base 0x6435967c` finds a reset write in
  `0x6396aba0` and the logger's read/update at `0x6396ac02`, `0x6396ac16`, and
  `0x6396ac1c`. The logger checks against `0x9ff0 - text_length`, then adds
  `0x10 + text_length`; this is a byte quota/count in the inspected code, not
  a record pointer.
- **[Inferred]** There is no single OFF-time address range that can recover
  the dynamic queue's allocated entries. Therefore the logger contributes no
  OFF-only probe dump in this build. The queue records contain text and an
  opaque 8-byte service metadata value, so their semantics cannot be fully
  decoded from the available static trace. This does not establish that the
  broader logging service has no other backing storage; the fixed ring
  requested here was not identified.

## Row-9 callers and row `0x1a` gate

- **[Proven-from-firmware]** `functions.json` indexes 25 callers of wrapper
  function `0x638e616c` and 9 of `0x638e6214` (34 call relationships). A CFG
  pass tracking the immediate `r1` value finds five `r1=9` sites, all to
  `0x638e616c`:

| Call site [Proven-from-firmware] | Caller | Local guard visible at the call path |
|---:|---:|---|
| `0x63941a0a` | `0x63941720` | **[Proven-from-firmware]** Previous wrapper call returns nonzero; `cmp r0,#0` / `beq 0x63941d66` skips this call on zero. |
| `0x6394260a` | `0x63942428` | **[Proven-from-firmware]** The path sets `r0=1`, `r1=9`, `r2=0`; the wrapper's selected-row status check is the local dispatch guard. |
| `0x63943b04` | `0x63943864` | **[Proven-from-firmware]** The path sets `r0=1`, `r1=9`, `r2=0`; the wrapper's selected-row status check is the local dispatch guard. |
| `0x63949a1a` | `0x63949358` | **[Proven-from-firmware]** Previous wrapper call returns nonzero; `cmp r0,#0` / `beq 0x6394a258` skips this call on zero. |
| `0x63949bec` | `0x63949358` | **[Proven-from-firmware]** Previous wrapper call returns nonzero; `cmp r0,#0` / `beq 0x6394a258` skips this call on zero. |

- **[Proven-from-firmware]** The `0x638e616c` guard computes `base + 0x20*r1`,
  reads byte `+0`, and calls the manager only if it equals 1. It then loads
  dword `+4` as the manager event selector. Row 9's aligned image words are:
  `0x646bcb38 = {1,0x15}`, `0x646bd0d8 = {1,0x15}`, and
  `0x646bc7b8 = {1,0x14}`. Evidence: wrapper CFG, GOT slots
  `0x64754178`/`0x64758d14`/`0x6475ccf0`, and aligned firmware words.
- **[Proven-from-firmware]** The self-calls at `0x6393161c` and
  `0x6393168c` pass selector `0x1a` in `r0` to `FUN_63930bc4`. Each first calls
  `FUN_6392ff70(0x1a)` and proceeds only when the result is zero. The gate
  returns zero if its external mask predicate is false; otherwise it reads
  manager row `0x1a`, returning zero when row byte `+5` is zero, or
  `(byte +4) XOR 1` when it is nonzero.
- **[Proven-from-firmware]** `FUN_6393018c` clears manager row bytes `+4` and
  `+5` to zero at `0x63930876`/`0x63930878` after its row-index bound
  `r4 <= 0x2a`. The common manager completion block writes `1` to row byte
  `+5` at `0x639318f8`.
- **[Inferred]** The bounded direct-loader trace found no nonzero writer to
  row byte `+4`. `recscan.py rows` cannot follow the GOT indirection to this
  base, so its zero-access result is not a whole-image negative.
- **[Inferred]** These five sites are in functions tagged `Sequence`, but the
  inspected call paths do not prove a VSYNC/frame callback or a 30–48 Hz
  cadence. No direct read of the shrink's 2160/2048 height, `sub_h`, strip
  width, or descriptor total appears in the selected call sequences or the
  row-`0x1a` gate. Opaque helper calls and upstream sequence scheduling remain
  open; the storm trigger is not localized here.

## Final probe build

- **[Inferred]** `MIDREC_SOURCE_ADDRESSES[0..20]` are byte-for-byte preserved.
  Appended words are:

| Index [Inferred] | Source VA | Meaning [Inferred] |
|---:|---:|---|
| 21 | `0x64347570` | manager row `0x14` handle |
| 22 | `0x643475a4` | manager row `0x15` handle |
| 23 | `0x64347568` | manager row `0x14` word `+4` |
| 24 | `0x6434759c` | manager row `0x15` word `+4` |
| 25 | `0x643476a0` | manager row `0x1a` word `+4` |
| 26 | `0x646bcb38` | first enqueue table row 9 |
| 27 | `0x646bd0d8` | second enqueue table row 9 |
| 28 | `0x646bc7b8` | third enqueue table row 9 |

- **[Inferred]** The sample is 29 words (`0x74` bytes) at scratch `+0xa0`;
  trampoline offset is `0x114`, runtime VA `0x64696414`, and capacity is
  `0xec` bytes. The existing trampoline is 160 bytes, leaving `0x4c` bytes.
  The stock-call branch was re-encoded for its moved site and still targets
  `0x63d5f030`.
- **[Inferred]** The arm-time check still verifies the whole `0x200`-byte
  window is zero before setup, and readback checks every source address and
  every trampoline word. No existing dump was shortened. OFF dumps now include
  manager rows at `0x64347564`, `0x64347598`, and `0x6434769c`, each `0x34`
  bytes. The logger queue is not dumped because its entries have no fixed
  backing range.
- **[Inferred]** Standalone and build-output `RouteFYuvProbe.mod` are each
  8,284 bytes with SHA-256
  `e9bf4e75e6748054dd6339b35362a2ab855d22a9b813b9d89f9ca7a13aa178aa`.
  The private bundle at
  `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`
  has `MLV2.TAR` size 409,600 bytes and SHA-256
  `890950ef92f999b6f193eccf93435059d05838698d6221dd3888e39e6e37b25c`;
  `libJit.so` is 17,116 bytes with SHA-256
  `cdf54ff0c332e9711b89d6871db0c1e36e54a4e5abdd84f73b78d16b41daafb0`.
  The archive member matches the standalone module byte-for-byte. Evidence:
  builder output, SHA-256, tar member comparison, and refreshed bundle
  manifest/pins.
- **[Inferred]** The builder emitted the existing `ld.lld` warning that no
  `_start` entry symbol was set. The SMOD header, entry, relocation, branch,
  stack, and trampoline gates all passed; module metadata reports `hooks=0`.

## Operator sequence after review

- **[Inferred]** One cold boot only. Settle in Movie / Full Frame / XAVC S
  4K 24p 100M with the shrink OFF.
  1. Turn Route F YUV Trace ON; record a short stock flowing clip; turn the
     probe OFF and save its log.
  2. On the same boot, enable the existing 28-target
     **Wall B1 Shrink 2048 Minus H1** module; turn Route F YUV Trace ON; record
     a matching shrink clip; turn the probe OFF first and save its log; then
     turn the shrink module OFF and verify its restore log.
  3. Compare mid-REC indices 18–28, the three manager-row OFF blocks, and the
     existing P1/global-table blocks. Require both `midrec_captured=0x20` and
     `midrec_call=0x20`; otherwise mark the mid-REC data unavailable.

## Limits and gate results

- **[Inferred]** This build cannot show whether the manager path runs during a
  particular clip, whether the five row-9 call sites repeat at the supplied
  rate, which sequence input changes under the shrink, whether a captured
  handle is stale, or whether the queue cursor predicts logger records.
  Those questions remain for Claude's evidence review after the operator's
  paired capture. No camera/runtime result is claimed here.
- **[Inferred]** The complete HANDOFF §6 suite, required Wave 56 and selector
  trace gates, decoder selftest, probe build gates, and static-tool selftests
  passed. No gate was weakened. The probe builder's contract assertions were
  expanded for the 29-word snapshot and appended address list; its whole-window
  zero, full readback, branch, and trampoline checks remain enabled. One first
  batch invocation exited before running the wave suite because the subprocess
  did not inherit `FW`; rerunning with `FW` exported passed all wave gates.
  This was an invocation error, not a gate failure.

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
| `picmap.py selftest` | PASS |
| `picxref.py selftest` | PASS |
| `gotxref.py selftest` | PASS |
| `recscan.py selftest` | PASS |
| `build_route_f_yuv_probe.py` | PASS — all source, firmware, relocation, stack, branch, SMOD, and trampoline gates |

- **[Inferred]** `git diff --check` passed. No camera, service mode, USB,
  `sudo`, firmware write, `.text` patch, arm, or commit was performed.
- **[Inferred]** Execution-order deviation: the three requested read-only
  sub-agent audits were started during report consolidation, after an initial
  probe build rather than immediately. Their findings were reconciled against
  the instruction stream; the probe's row addresses agree with the directly
  decoded `r7` base and `0x34` multiplication. I then reran the final build,
  bundle pinning, and complete gate suite with those findings consolidated.
  No camera/runtime result is claimed.
