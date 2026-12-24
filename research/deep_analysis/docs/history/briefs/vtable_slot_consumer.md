# Task: does the sensor-drive path dispatch through vtable-A slot 6 to read rt_t14? — analysis only

**Build nothing new on the camera; the operator runs it. You may extend the
static trace tooling (`trace_rt_t14_selector.py`) — that is yours — but add no
`waveNN.py` and no `FINDINGS.md` section: there is no new camera result here.**
The deliverable is a written answer plus, if useful, new gates in the selector
trace. Read-only on the firmware.

## Why this task exists

Wave 58 (committed) located and confirmed, from a camera read, the runtime
object the `rt_t14` row accessor reads from. The structure is now proven; what
is **not** proven is that a call on the sensor-drive configuration path actually
dispatches through it. That is the one thing between us and a confirmed 4-byte
hook point, and it is a static-analysis question — yours.

If a drive-setup caller reaches the accessor through a vtable slot, then a
single pointer write (redirecting that slot) hooks every `rt_t14` row read with
no trampoline and no displaced bytes — the cheapest, lowest-risk redirect in the
project. If the drive path only ever direct-calls the accessor (or reads the
table without the accessor at all), the vtable slot is decorative for our
purpose and we need a different point; saying so clearly is just as valuable.

## Verified facts — do not re-derive

All checked against `av-cam.bin` this session (image base `0x635c6000`, anchored
by the imager_code sha; `PA = VA - 0x60000000`).

- **The object** at `0x641fec38` is BSS (all-zero in the image, installer-filled
  at boot). Live field values, from session `M3K2_20261208T025348Z_context`:
  - `+0x00 = 0x646bb248`  → **vtable A**
  - `+0x04 = 0x2f` (47)   → the row bound
  - `+0x10 = 0x64201608`  table_0x10, stride `0x30`
  - `+0x14 = 0x64200000`  **rt_t14**, stride `0x78`
  - `+0x18 = 0x641fece8`  rt_t18 base, stride `0x34`
  - `+0x1c = 0x6460bb60`  stride `0x12`
  - `+0x20 = 0x63e1fef8`  stride `0x08`
  - `+0x34 = 0x63e21840`  geometry source, stride `0x4c`
  - `+0x38 = 0x63e20f58`  timing source, stride `0x18`
  - `+0x40 = 0x641ff674`  rt_t40
- **The accessor** `FUN_637b4920` (Thumb), already decoded:
  `ldr r3,[r0,#4]; cmp r1,r3; bcs fb; cbnz r2,fb; ldr r3,[r0,#0x14]; movs r0,#0x78; mla r0,r0,r1,r3; bx lr`.
  Called as `accessor(obj, index, 0)` it returns `&rt_t14[index]`. Both fallback
  paths resolve to `0x63e22e88` (30 zero words, a safe empty row).
- **The vtables.** Vtable A at `0x646bb248` holds 12 in-image Thumb pointers;
  **slot 6 (`+0x18`) is the word `0x646bb260 = 0x637b4921`**, i.e. the accessor.
  A second vtable word at **`0x646bb3b0`** also holds `0x637b4921`
  (`0x646bb3b0 - 0x646bb248 = 0x168`), so a second class shares the accessor.
- `rt_t14` `0x64200000`, 47 × `0x78`, rebuilt each boot by `0x637b2dc0`. e19 is
  the live 4K24 timing row (Wave 56, camera-proven). `sgc1_param +0x30` is a
  byte-exact image of `rt_t14` row 19 across 21 dumps (Wave 57). Do not re-prove
  any of this.
- The **LIRO tail** `0x6481b300..0x648c5ffc` is verified free (Wave 59,
  camera-read, stable across a restart). The injected-code window `0x64864000`
  is `0x00f7f7d2` from the copy-call site but `0x10af6e0` from the accessor —
  **outside** Thumb `B.W` range from the accessor. (Relevant only if you fall
  back to a trampoline recommendation.)

## Dead ends already gated — do not repeat

- A Thumb-pointer (`addr|1`) scan for `0x637b2dc0`, `0x63ced824`, `0x638e4814`,
  `0x635ca230`, `0x63b652d0`, `0x63b74f28`, `0x63ced8da` returned **zero**: none
  of those seven is vtable-dispatched. **This does not apply to the accessor
  `0x637b4920`, which IS** — its slots are the two above. Start from the
  accessor, not from that list.
- "Does `0x64200000` appear in a dump" is answered (Wave 58): the object is
  `0x641fec38`, now dumped. Do not re-search dumps for it.
- Per Wave 24's standing warning, a naive word-equals-address scan misses
  GOT-indirect loads. The GOT slot for `0x64200000` is `0x64758200`; the object
  `0x641fec38` is likely loaded GOT-indirect too. Use `gotxref.py` /
  `vdispatch.py` (both PASS), not a raw scan, and say which channel each finding
  came through.

## Questions, in priority order

1. **Does a sensor-drive-configuration caller reach the accessor through a
   vtable slot?** Find call sites of the shape `ldr rT,[rThis,#0x18]; blx rT`
   (or `+0x18` via any register) where `rThis` is, or can be, the object at
   `0x641fec38` — and walk their callers toward sensor-drive / mode-configuration
   code (the `0x637b2dc0` installer region, the `rt_t14` consumers, the
   `sgc1_param` writers at/around `0x638e4814`). State the control first (R15):
   *what a positive looks like* — e.g. "function F, on the drive path, does
   `blx [r0+0x18]` with `r0 = &0x641fec38`, index in `r1`." Then report whether
   it exists.
2. **Which of the two accessor slots** (`0x646bb260` in vtable A vs the one at
   `0x646bb3b0`) does the drive path use, if either? We can only redirect the
   slot that is actually dispatched; name the single word to write, or say both,
   or neither.
3. **If neither slot is on the drive path, what is?** Give the concrete call
   chain from drive/mode setup to a read of `rt_t14[19]` — direct calls to the
   accessor, or a path that reads the table without it. This is the deliverable
   even if 1 and 2 are empty: it tells us whether the vtable hook is live or
   decorative, and where the real redirect point is.
4. **Who installs the object** at `0x641fec38` — which function writes its
   `+0x00` vtable pointer and `+0x14` base, and is it the `0x637b2dc0` installer
   or a sibling? This bears on persistence (Wave 55: a boot rebuild would
   restore a hooked slot to stock) and on whether the slot is writable RAM or
   shares a page with code.

## What this task cannot show, and the honest stop

Static reachability of a vtable slot is not proof the slot is taken at frame
time on this body — only a runtime observation is. Do not claim a "confirmed
hook point for the drive" from a static path alone; claim "statically reaches /
does not reach", and flag what a logging hook (HOOK_PLAN Step 2) would still be
needed to settle. If you conclude the experiment is mis-framed — e.g. the drive
reads the built table directly and the accessor serves only configuration UI —
say so before writing a long trace.

## Output

A short report under `research/deep_analysis/` (e.g. `VTABLE_SLOT_TRACE.md`),
every claim tagged `[Proven-from-firmware]` or `[Inferred]` with its evidence,
and — if it earns them — new gates in `scripts/trace_rt_t14_selector.py` for
whatever the trace establishes. Run the full section-6 gate suite (incl.
`wave56`/`wave57`/`wave58`/`wave59` and `trace_rt_t14_selector.py`) before
reporting, and report each result.
