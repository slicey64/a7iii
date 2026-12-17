# Wave 122 — The ~24 Hz storm trigger one hop above the four `r1=9` callers

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does
the doing. This report records Codex's firmware disassembly, decompilation, and
static sweeps. Experiment design, evidence judgement, and verification stay with
Claude.

## Result

- **[Proven-from-firmware]** The inspected image is
  `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`,
  base `0x635c6000`, size `18,449,784` bytes, SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
  Evidence: `sha256sum`, `stat`, and the `functions.json`/CFG analysis used
  below.
- **[Inferred]** The ~24 Hz source is **not identified**. The four Sequence
  methods contain the row-9 enqueues, but their upstream periodic dispatcher,
  registration, or callback source was not resolved. Static evidence therefore
  cannot distinguish a steady frame tick whose downstream work now reaches
  open under shrink from a source that becomes active under shrink. Evidence:
  `functions.json` direct-caller fields; CFG-span scans of the four methods and
  `FUN_63930bc4`; pointer-loader checks at `0x639330f2`, `0x639332da`, and
  `0x6393337c`.
- **[Inferred]** The supplied post-Wave-121 runtime observations report
  approximately 23–25 opens per second while shrink is armed and few at stock.
  That cadence is task-supplied runtime evidence, not a result of this static
  pass. Evidence: Wave 122 brief's Ground Truth and the referenced two-clip
  probe session.
- **[Proven-from-firmware]** The five `r1=9` calls remain the four known sites:
  `0x63941a0a`, `0x6394260a`, `0x63943b04`, `0x63949a1a`, and `0x63949bec`.
  The wrapper at `0x638e616c` requires selected row byte `+0 == 1` and forwards
  row dword `+4` as the selector. The three row-9 image entries are
  `0x646bcb38={1,0x15}`, `0x646bd0d8={1,0x15}`, and
  `0x646bc7b8={1,0x14}`. Evidence: the four function CFG spans, wrapper CFG,
  aligned image words, and `gotxref.py` slot scan.

## `FUN_63949358`: both paths, but no resolved upstream caller

- **[Proven-from-firmware]** `FUN_63949358` starts at file offset `+0x383358`,
  is tagged `Sequence` in `functions.json`, and has no indexed direct `BL`
  callers. An aligned word at `0x6475d9e4` (file offset `+0x11979e4`) contains
  Thumb pointer `0x63949359`. `gotxref.py slot 0x6475d9e4` reports reads in
  `0x639330f2`, `0x639332da`, and `0x6393337c`; their decoded paths compare the
  loaded pointer with a passed pointer. At `0x639330f4..0x639330f6`, equality
  selects the arm returning ID `0x14` at `0x6393319a`. The other path updates
  per-object state after pointer comparisons. These are classification/state
  references, not calls to `FUN_63949358`. Evidence: `functions.json`, aligned
  word read, `gotxref.py`, and CFG disassembly of `0x63933058`/`0x63933290`.
- **[Inferred]** The method's event-like classification as ID `0x14` does not
  identify the dispatcher that invokes it or establish a cadence. Indirect
  callers remain unresolved. Evidence: the pointer comparisons above and the
  absence of an indexed direct caller; `functions.json` and Ghidra report
  unresolved/computed call limitations.
- **[Proven-from-firmware]** At entry, the method obtains its object through
  `0x63d2c33e` at `0x63949362` and keeps it in `r4`. It exits when byte
  `[r4+0xe70]` is nonzero (`0x6394938a..0x63949390`) or when
  `0x63d32558(param_1) > 3` (`0x63949396..0x6394939e`). Evidence: CFG-span
  disassembly of `0x63949358`.
- **[Proven-from-firmware]** Its two row-9 wrapper calls are gated by prior
  returns: the call at `0x63949a1a` is reached only after the preceding wrapper
  at `0x639499ec` returns nonzero; zero at `0x63949a1e..0x63949a20` exits the
  method. The call at `0x63949bec` also exits on a zero return at
  `0x63949bf0..0x63949bf2`. No local backedge re-enters either row-9 site; the
  local loop at `0x63949fe8 -> 0x63949f78` does not reach them. Evidence:
  CFG-span disassembly and branch targets.
- **[Proven-from-firmware]** The same method reads `[r4+0xd64]` at
  `0x6394a06c` (file offset `+0x38406c`) and passes the value to
  `0x63957a10` at `0x6394a074` (file offset `+0x384074`). It also reads
  halfwords at sequence offsets `+0x14e` and `+0x150` in seven CFG sites,
  including `0x6394a042`. Evidence: `recscan.py fields` for `0xd64..0xd68`
  and `0x14e..0x152`, plus CFG disassembly.
- **[Inferred]** The `+0x14e/+0x150` loads show geometry data is read on this
  path; the inspected call sites do not directly compare those values with
  2048/2160 or 512/540. Their helper-side effects and any shrink-sensitive
  condition inside those helpers remain unresolved. Evidence: the field loads
  above and the inspected branch conditions; no whole-call-chain negative is
  claimed.

## Other three row-9 methods and the manager self-call gate

- **[Proven-from-firmware]** The other three methods have no indexed direct
  `BL` callers. Aligned image words hold their Thumb pointers at
  `0x647560e4 -> 0x63941721` (file `+0x11900e4`),
  `0x6475be3c -> 0x63942429` (file `+0x1195e3c`), and
  `0x6475d6e0 -> 0x63943865` (file `+0x11976e0`). `gotxref.py` finds loads of
  these candidates in `0x63933058`/`0x63933290`; those paths classify or update
  state rather than dispatching the methods. Evidence: `functions.json`,
  aligned words, `gotxref.py`, and CFG disassembly.
- **[Proven-from-firmware]** At `0x63941a0a`, a preceding row call at
  `0x639419dc` must return nonzero; otherwise the branch at `0x639419e2` skips
  the row-9 call. The `0x6394260a` and `0x63943b04` sites pass row index 9 and
  reach the wrapper's status-byte gate. CFG backedges in
  `0x63942428`/`0x63943864` do not return to their earlier row-9 sites. Evidence:
  CFG spans and instruction/branch targets.
- **[Inferred]** These sites can enqueue again only when their containing
  Sequence methods are invoked again; no local loop rearms them. The static
  caller/registration trace does not locate what invokes those methods per
  frame. Evidence: the four function CFGs and the unresolved caller/dispatch
  references above.
- **[Proven-from-firmware]** The `FUN_6392ff70(0x1a)==0` condition gates the two
  internal manager self-calls at `0x6393161c` and `0x6393168c`, not the four
  Sequence row-9 call sites. `FUN_6392ff70` first checks mask predicate
  `0x63d40ba8`; when that passes it reads manager row `0x1a`, returns zero if
  byte `+5` is zero, otherwise returns byte `+4 XOR 1`. Evidence: CFG spans for
  `0x6392ff70` and `0x63930bc4`.
- **[Proven-from-firmware]** In the indexed manager code, row bytes `+4/+5` are
  cleared at `0x63930876/0x63930878` when the row index is at most `0x2a`, and
  completion writes `1` to row byte `+5` at `0x639318f8`. No nonzero writer to
  row `+4` was identified in that manager trace; its GOT-loaded base means the
  bounded `recscan.py rows` zero result is not a whole-image negative.
  Evidence: manager CFG disassembly and `gotxref.py` resolution of base
  `0x64347154` through slot `0x6475b67c`.

## `[seq+0xd64]` population

- **[Proven-from-firmware]** The whole-image `recscan.py fields 0xd64 0xd68`
  sweep reports 32 accesses in the selected displacement range and three
  `+0xd64` store sites: `0x639351c2` (file `+0x36f1c2`),
  `0x637bf842` (file `+0x1f9842`), and `0x63b8dda4` (file `+0x5c7da4`).
  `0x639351c2` stores zero produced by `movs r3,#0` at `0x639351c0` and the
  adjacent instruction clears `+0xd68`; `functions.json` tags the containing
  function `ImageParam`. The `0x637bf842` base resolves to `0x646f2410`; the
  base at `0x63b8dda4` remains unresolved in this sweep. Evidence: full-image
  CFG-based `recscan.py` output and local instruction disassembly.
- **[Inferred]** No nonzero store to `[seq+0xd64]` was identified. The
  `ImageParam` zeroing has no proven object-identity or control-flow link to the
  Sequence object returned through `0x63d2c33e`; the other two store bases are
  not proven to be that object either. Evidence: the three store traces and the
  `0x6394a06c` getter-rooted read; no pointer identity connecting those stores
  to that getter was found.
- **[Inferred]** A CFG-wide effective-offset check followed tracked argument,
  PIC, and getter bases through `add` adjustments and `STR`-family stores. It
  found no additional resolved-base write whose accumulated offset is
  `0xd64`. This check does not resolve unknown or memory-derived bases, so the
  unresolved `0x63b8dda4` store remains an explicit gap. Evidence: the
  `recscan.py`-based effective-offset sweep and its tracked-base limits.
- **[Inferred]** A sweep of `recscan.COPY_FNS` found 10,217 call sites to its
  recognized `memcpy`/`memset` routines in 112,059 indexed functions; 48 calls
  had tracked destination/size ranges overlapping relative offset `+0xd64`. None of those
  destination expressions is rooted at `ret(0x63d2c33e)`, and
  `FUN_63949358` contains no such copy call. Several candidates use generic
  incoming arguments or unresolved bases, so this is not proof that no helper
  can copy into the Sequence object. Evidence: the CFG-wide `recscan.py`
  copy/fill sweep, `COPY_FNS` target list, and the `FUN_63949358` callee list.
- **[Inferred]** The field's nonzero producer and runtime value remain unknown;
  this pass did not establish a static population site for `[seq+0xd64]`.
  Evidence: the bounded field/store and copy results above.

## Shrink sensitivity and disposition

- **[Inferred]** No explicit compare against the edited height values
  `2160/2048` or `sub_h` values `540/512`, and no identified strip/descriptor
  total test, was found at the row-9 enqueue sites or manager self-call gate.
  Geometry loads do occur in Sequence methods; calls into opaque helpers leave
  the full shrink-sensitive dataflow unresolved. Evidence: CFG scans of the
  four methods and manager gates, plus `recscan.py fields 0x14e 0x152`.
- **[Inferred]** No data/table/flag fix is supported by this static result: the
  row-9 status/selector images are already populated, their runtime writer and
  selection are unresolved, and no shrink-sensitive condition was located.
  Evidence: the aligned row-9 words, wrapper gate, and bounded writer traces.
- **[Inferred]** Because the periodic trigger remains unresolved, the separate
  next-wave fallback remains the aligned return-code `.text` hook candidate at
  `0x63777824`; this report does not design or place that hook. Evidence: the
  unresolved upstream call graph and the task's stated fallback.

## Gate results

**[Inferred]** All commands below ran with `FW` set to the pinned `av-cam.bin`;
no gate was changed. Evidence: captured gate log and command invocation.

| Gate | Result |
|---|---|
| `wave40.py selftest` | [Inferred] PASS — 47/47 |
| `wave45.py selftest` | [Inferred] PASS — 26/26 |
| `wave47.py selftest` | [Inferred] PASS — 16/16 |
| `wave48.py selftest` | [Inferred] PASS — 34/34 |
| `wave49.py selftest` | [Inferred] PASS — 37/37 |
| `wave50.py selftest` | [Inferred] PASS — 33/33 |
| `wave51.py selftest` | [Inferred] PASS — 22/22 |
| `wave52.py selftest` | [Inferred] PASS — 29/29 |
| `wave53.py selftest` | [Inferred] PASS — 15/15 |
| `wave54.py selftest` | [Inferred] PASS — 35/35 |
| `wave55.py selftest` | [Inferred] PASS — 21/21 |
| `linux/rt_table.py --selftest` | [Inferred] PASS |
| `linux/diff_dump.py --selftest` | [Inferred] PASS |
| `linux/extract_result.py --selftest` | [Inferred] PASS |
| `m3og.py --selftest` | [Inferred] PASS — 0 failed |
| `wave56.py selftest` | [Inferred] PASS — 35/35 |
| `scripts/trace_rt_t14_selector.py selftest` | [Inferred] PASS — 66/66 |
| `picmap.py selftest` | [Inferred] PASS |
| `picxref.py selftest` | [Inferred] PASS |
| `gotxref.py selftest` | [Inferred] PASS |
| `recscan.py selftest` | [Inferred] PASS |

- **[Inferred]** This was a static read-only pass: no camera, service mode, USB,
  `sudo`, build, `.mod`, staging, hook, firmware write, or commit was performed.
  Evidence: command history and worktree review.

## Limits

- **[Inferred]** This pass cannot establish which indirect dispatcher invokes
  the Sequence methods, whether its input is a per-frame event, whether shrink
  changes that source's activation, the runtime contents of manager rows, or
  the runtime value/identity of `[seq+0xd64]`. Evidence: unresolved callers,
  unknown-base writer/copy cases, and the static-only scope.
- **[Inferred]** The consumer-to-validator path previously traced at
  `0x63957bee`, `0x63957f72`, and `0x6395823a` logs nonzero results and
  continues; it does not explain a re-enqueue. Evidence: Wave 120/121
  instruction traces and the consumer CFGs.
