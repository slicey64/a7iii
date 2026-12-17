# Wave 120 — minted-handle sink and zero-.text probe

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does
the doing. This report records Codex's static disassembly, decompilation, helper
C, build, and hash pinning. Experiment design, evidence judgement, and
verification stay with Claude.

## Result

- **[Proven-from-firmware]** `FUN_63776a44` writes its minted handle through
  its entry pointer at `0x63776b4c`; it returns a status at `0x63776bc6`. The
  only indexed direct caller is the open case at `0x6393132e`. That call writes
  into manager-row `+0x0c`; the status, not the handle, is stored on the stack
  and passed through tail target `0x63931272`.
- **[Inferred]** The expected-handle identity of `0x64355958/0x6435595c` is
  **unresolved**. The probe records them as raw words. A complete writer census
  and proof that they are the two profiles' expected handles were not obtained.
- **[Proven-from-firmware]** `0x63d2c33e` is a one-indirection getter
  (`ldr r0,[r0]; bx lr`), not a fixed singleton accessor. No fixed
  `Sequence_Movie` address is established, so `seq+0xd64` is omitted from the
  probe.
- **[Inferred]** The validator consumers do not directly enqueue events
  `0x14/0x15` after a nonzero code-2/code-4 result. No data/table/flag fix is
  supported by this consumer path. Selector/status table writers and runtime
  table selection remain unresolved.
- **[Inferred]** The requested capture is useful as a stock-versus-shrink
  comparison of candidate state, but it cannot alone prove stale-handle
  identity or cause. The operator-supplied counter/stall measurements remain
  unverified by this static/build work.

## Static trace

### Minted handle and its sink

- **[Proven-from-firmware]** In `FUN_63776a44`, entry `r0` is saved as the
  output pointer in `r5` at `0x63776a50`. On success the function calls
  `0x6377601c` at `0x63776b46`; the returned minted value is written through the
  saved pointer by `str r0,[r5]` at `0x63776b4c` (file offset `+0x1b0b4c`).
  Evidence: `functions.json` CFG span and Thumb instructions.
- **[Proven-from-firmware]** The function returns status in `r0` via
  `mov r0,r4` at `0x63776bc6` (file offset `+0x1b0bc6`); it does not return the
  minted handle. Evidence: success/error assignments and epilogue in the same
  CFG span.
- **[Proven-from-firmware]** At `0x63931320..0x6393132a`, the manager forms
  the output pointer `r7 + 0x34*r6 + 0x0c`, then calls `FUN_63776a44` at
  `0x6393132e` (file offset `+0x36b32e`). Thus this path stores the handle in
  the manager row's `+0x0c` field.
- **[Proven-from-firmware]** The status is copied `r0→r8` at `0x63931332`,
  saved at `[sp,#0]` at `0x6393134e`, and passed by `b 0x63931272` at
  `0x6393135e` (file offset `+0x36b35e`). The tail target calls logger
  `0x6396abc0`; this path does not store the minted handle at either global
  table entry or at `[seq+0xd64]`.
- **[Proven-from-firmware]** `functions.json` indexes one direct caller of
  `FUN_63776a44`: `FUN_63930bc4`, with call site `0x6393132e`. Its TBH open
  case is selected by event `0x14` or `0x15`. This identifies the event values
  for the indexed direct call route; it does not independently validate the
  supplied live counter deltas.

### Global table and other `+0xd64` stores

- **[Proven-from-firmware]** `gotxref.py slot 0x6475dee8` reports 35 load sites
  resolving to `0x64355958`. `Sequence_MovieSplit` at `0x639475f8` iterates two
  words from that base, advancing the pointer by four bytes. The aligned image
  words at `0x64355958` and `0x6435595c` are zero in the firmware image.
- **[Inferred]** The table is not established as the expected-handle pair:
  the image values are BSS zeros, GOT xrefs identify readers rather than
  writers, and the bounded pass did not rule out stores through helpers that
  receive the pointer. `picmap.py resolves 0x64355958` and `picxref.py base
  0x64355958` report no direct PIC base accesses; these are not negatives for
  the GOT channel. `recscan.py rows` also cannot follow this GOT-rooted base.
- **[Proven-from-firmware]** The `+0xd64` store at `0x637bf842` (file offset
  `+0x1f9842`, function `0x637bf6c8`) writes `r9 = r4 + 0x1a4` to the
  `0x646f2410 + 0xd64` destination (`0x646f3174`). `r4` comes from the word
  reached through GOT cell `0x64759ef8` (`0x646f5468`), whose first word is
  `0x6421417c`. This stores a pointer-like value, not the counter integer; no
  link to the `Sequence_Movie` base was established.
- **[Proven-from-firmware]** The store at `0x63b8dda4` (file offset
  `+0x5c7da4`, function `0x63b8c86c`) writes `r2` to four consecutive
  destinations `[0x64184340 + i*4 + 0xd64]`, `i=0..3`. The base comes from GOT
  slot `0x6475db10`; the stored value is loaded from `[sb,#0x38c]` after the
  helper return from `0x63b63bdc`. This trace does not identify the base as the
  object returned through `0x63d2c33e`.
- **[Inferred]** Neither non-`ImageParam_Sync` site is counted as a confirmed
  `Sequence_Movie` handle writer. Their object identities remain unresolved;
  the evidence does not justify calling either one a `Sequence_Movie` refresh.
- **[Proven-from-firmware]** At `0x63d2c33e` (file offset `+0x76633e`) the
  instructions are `ldr r0,[r0]; bx lr`. The returned object address depends
  on the caller's input; no fixed `.bss` singleton address is encoded there.
  This is why the probe does not guess a static address for `seq+0xd64`.

### Enqueue and validator consumers

- **[Proven-from-firmware]** The wrappers calling `FUN_63930bc4` at
  `0x638e61be` and `0x638e626a` obtain a table base from `0x638e5fe8`, compute
  `base + 0x20*r1`, require row byte `+0 == 1`, then pass row dword `+4` as the
  selector. The getter's keys resolve to bases `0x646bca18`, `0x646bcfb8`, and
  default `0x646bc698` through GOT slots `0x64754178`, `0x64758d14`, and
  `0x6475ccf0`.
- **[Proven-from-firmware]** Firmware data at row 9 of those tables contains
  `(status=1, selector=0x15)` at `0x646bca18 + 9*0x20`, `(1,0x15)` at
  `0x646bcfb8 + 9*0x20`, and `(1,0x14)` at `0x646bc698 + 9*0x20`. These are
  image values; their runtime selection and any later writers are unresolved.
- **[Inferred]** The writer and guards that populate or change the
  `0x20`-stride selector/status rows were not established. The bounded
  `recscan.py rows` query could not follow the getter-return base, so it does
  not prove that no writer exists.
- **[Proven-from-firmware]** `FUN_6392ff70(0x1a)` calls `0x63d40ba8`. If that
  returns nonzero, it reads a `0x34`-stride row; row byte `+5 == 0` returns
  zero, otherwise it returns byte `+4 XOR 1`. Therefore each self-call at
  `0x6393161c` and `0x6393168c` proceeds when this helper result is zero.
- **[Proven-from-firmware]** After validation calls `0x63957bee`,
  `0x63957f72`, and `0x6395823a`, each consumer tests `r0` with `cbz`; a
  nonzero result is sent to logger `0x6396abc0`, then setup continues or
  returns. These three bodies do not enqueue selectors `0x14/0x15`.
- **[Inferred]** A consumer-return-to-reopen link is not established here.
  Because this path did not show the shrink-sensitive reopen cause, the static
  result does not support a data/table/flag fix without further evidence.

## Probe update and build

- **[Inferred]** `MIDREC_SOURCE_ADDRESSES[0..17]` are unchanged. The appended
  indices are 18=`0x641ef500`, 19=`0x64355958`, and 20=`0x6435595c`; the
  snapshot is 21 words (`0x54` bytes) at scratch offset `0xa0`.
- **[Inferred]** The trampoline moves to offset `0xf4`, runtime VA
  `0x646963f4`, with ON pointer value `0x646963f5`. Capacity is `0x10c`
  bytes; the 160-byte trampoline fits with `0x6c` bytes to spare. The absolute
  stock-call branch was re-encoded for its new site and the builder verified
  target `0x63d5f030`.
- **[Inferred]** OFF now directly dumps the P1 counter and the 8-byte table
  range `0x64355958..0x6435595f`. The trampoline snapshots all 21 words; the
  existing echo-back check iterates the full address list, and the arm-time
  zero check still spans the whole `0x200`-byte window. No existing dump was
  shortened.
- **[Inferred]** `decode_yuv_probe.py --selftest` passes with the new mid-REC
  fields and OFF compact blocks. The module is SMODv2, 8,136 bytes, with no
  registered SMOD hooks and `bss/f34=0`; it still uses the existing data-slot
  redirect when an operator later arms it. No `.text` bytes were modified and
  the module was not armed.
- **[Inferred]** The builder exited 0 and all module gates passed. `ld.lld`
  printed `cannot find entry symbol _start; not setting start address`; the
  subsequent SMOD header gate confirmed valid on/off entry offsets and
  `hooks=0` in SMOD metadata.
- **[Inferred]** Standalone `RouteFYuvProbe.mod` SHA-256 is
  `0b0d10baa045255f85663c476f918e8658570e492c70ab5d4cbc6e88243a4119`.
  Evidence: builder output and SHA-256 of the copied standalone module.
- **[Inferred]** The existing private offline bundle was updated with the
  rebuilt `RouteFYuvProbe.mod` and rebuilt successfully. Its `MLV2.TAR` is
  409,600 bytes, SHA-256
  `b5574a4e6d479ff453fd23b8ee6138f15fcfd53652606a48b3a5a93694d7e5c8`, and
  `libJit.so` SHA-256 is
  `40780bfcb3d3acbffbbc9359bffb653a9186cf4a5888cb7b0fca0d6b7af187d6`.
  `build_custom_pack.py` completed its `verify_bundle()` checks. An independent
  disposable-copy member comparison found only `RouteFYuvProbe.mod` changed.

## Full gate suite

- **[Inferred]** The complete HANDOFF §6 suite, plus `wave56.py` and
  `scripts/trace_rt_t14_selector.py`, passed with `FW` set to the supplied
  image. No gate was changed. Results:
- **[Inferred]** My first `linux/*` and M3OG invocations used the deep-analysis
  subdirectory as their working directory and exited 2 because those paths
  are rooted at the repository root. I reran them from the repository root;
  all four commands then passed. These were path errors, not failing gates.

| Gate | Result |
|---|---:|
| **[Inferred]** `wave40.py selftest` | PASS — 47/47 |
| **[Inferred]** `wave45.py selftest` | PASS — 26/26 |
| **[Inferred]** `wave47.py selftest` | PASS — 16/16 |
| **[Inferred]** `wave48.py selftest` | PASS — 34/34 |
| **[Inferred]** `wave49.py selftest` | PASS — 37/37 |
| **[Inferred]** `wave50.py selftest` | PASS — 33/33 |
| **[Inferred]** `wave51.py selftest` | PASS — 22/22 |
| **[Inferred]** `wave52.py selftest` | PASS — 29/29 |
| **[Inferred]** `wave53.py selftest` | PASS — 15/15 |
| **[Inferred]** `wave54.py selftest` | PASS — 35/35 |
| **[Inferred]** `wave55.py selftest` | PASS — 21/21 |
| **[Inferred]** `wave56.py selftest` | PASS — 35/35 |
| **[Inferred]** `linux/rt_table.py --selftest` | PASS — 37/37 |
| **[Inferred]** `linux/diff_dump.py --selftest` | PASS |
| **[Inferred]** `linux/extract_result.py --selftest` | PASS — 6/6 |
| **[Inferred]** `m3og.py --selftest` | PASS — 0 failed |
| **[Inferred]** `scripts/trace_rt_t14_selector.py selftest` | PASS — 66/66 |
| **[Inferred]** `scripts/decode_yuv_probe.py --selftest` | PASS |
| **[Inferred]** `build_route_f_yuv_probe.py` | PASS — source, pinned firmware, CFG, relocation, stack, trampoline ABI/branch, and SMOD gates |

## Operator sequence for the rebuilt probe

- **[Inferred]** This is a camera-run handoff only; no camera operation was
  performed here.
  1. Cold boot and select Movie / Full Frame / XAVC S 4K 24p 100M. Keep prior
     modules OFF. Turn **Route F YUV Trace** ON, record the matching stock
     flowing clip, then turn the probe OFF and save its log.
  2. On the same boot, enable the existing **Wall B1 Shrink 2048 Minus H1**
     module (the 28-target variant). Turn the probe ON, record a matching
     stalled clip, turn the probe OFF first, save its log, then turn the shrink
     module OFF and verify its restore log.
  3. Compare both logs' `midrec_active_bss` indices 18–20 and
     `route_p1_counter` / `route_global_table` OFF blocks. Require
     `midrec_captured=0x00000020` for the mid-REC sample; otherwise record it
     as unavailable rather than treating zeros as evidence.

## Limits

- **[Inferred]** This work cannot show the live runtime contents of the two
  table entries, whether they are expected profile handles, whether a handle
  became stale, which runtime table selector was active, or why the shrink
  produced repeated opens. Those require the operator's two-clip capture and
  subsequent evidence review.
- **[Inferred]** The private offline bundle now contains the rebuilt module and
  archive. No camera, service mode, USB, sudo, firmware write, `.text` patch,
  arm, or commit was used.
