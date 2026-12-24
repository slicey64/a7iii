# Stage A — who reads `rt_t14[19]` for the drive? Static trace, analysis only

**Chain position: stage 1 of 3 (A → B → C), run by `scripts/codex_chain.sh`.**
Both later stages are written against *your* answer: stage B specifies a hook
point to install-grade and stage C builds the logging hook. So the single most
useful thing you can produce is a named, concrete address to hook — or a clean,
bounded "no such direct caller exists", which sends B and C to the fallback
point, the copy-call window `0x638e482e`. Either answer moves the route; a
vague one stalls it.

**Deliverable:** `research/deep_analysis/ROW19_CALLER_TRACE.md`, plus new gates
in `scripts/trace_rt_t14_selector.py` if the trace earns them. Add no
`waveNN.py` and no `FINDINGS.md` section — there is no camera result here.
Read-only on the firmware. The operator runs the camera; you do not.

## Why this task exists

`VTABLE_SLOT_TRACE.md` (committed, Claude-verified against `av-cam.bin`) closed
the vtable-slot question with a negative: the slot-6 dispatch word `0x646bb260`
is a real virtual-call site for the `rt_t14` row accessor, but the only code
statically shown to take it is the IMX410 gain/geometry helper, which reads rows
**41/44/29** by mode-ID and **never row 19**. e19 (row 19) is the camera-proven
live 4K24 timing row (Wave 56).

So we have a proven hook point on the wrong consumer, and no identified reader
of row 19 at all. That is the gap. Everything in the hooking route now waits on
it.

## Verified facts — do not re-derive

All of these are checked against `av-cam.bin` (image base `0x635c6000`, anchored
by the imager_code sha; `PA = VA - 0x60000000`). Re-deriving them is wasted
budget; if you believe one is wrong, say so loudly, with evidence.

- **The accessor** `FUN_637b4920` (Thumb entry `0x637b4921`):
  `ldr r3,[r0,#4]; cmp r1,r3; bcs fb; cbnz r2,fb; ldr r3,[r0,#0x14]; movs r0,#0x78; mla r0,r0,r1,r3; bx lr`.
  Called as `accessor(obj, index, 0)` it returns `&rt_t14[index]`. Both fallback
  paths resolve to `0x63e22e88` (30 zero words, a safe empty row).
- **The context object** `0x641fec38` is boot-installed BSS. Live fields (Wave
  58, camera-read): `+0x00 = 0x646bb248` (vtable A), `+0x04 = 47` (bound),
  `+0x10 = 0x64201608`, `+0x14 = 0x64200000` (**rt_t14**, stride `0x78`),
  `+0x18 = 0x641fece8` (rt_t18), `+0x1c = 0x6460bb60`, `+0x20 = 0x63e1fef8`,
  `+0x34 = 0x63e21840` (geometry source, stride `0x4c`),
  `+0x38 = 0x63e20f58` (timing source, stride `0x18`), `+0x40 = 0x641ff674`.
- **Installation:** `0x637b2698` loads the root `0x641fe888` from GOT slot
  `0x647596ac` and calls installer `FUN_637b2dc0`, which forms the child at
  `parent+0x3b0` (= `0x641fec38`), stores it into `parent+0x270`, and calls
  `FUN_637b4a2c`. Base ctor `FUN_637b5868` writes `+0x14`; derived ctor
  `FUN_637b4a2c` writes `+0x00 = 0x646bb248`.
- **Vtable A** `0x646bb248`, slot 6 (`+0x18`) = word `0x646bb260` =
  `0x637b4921`. Vtable B is at `0x646bb398`, slot 6 word `0x646bb3b0`, a
  different class that shares the accessor. Object `0x641fec38` installs
  **vtable A**, so B's word is not this object's dispatch slot.
- **The gain helper** `FUN_637b5268` dispatches slot 6 three times
  (`0x637b52ec`/`52fc`/`530c`), `ldr.w r0,[r4,#0x270]; ldr r3,[r0]; ldr r3,[r3,#0x18]; blx r3`,
  `r1` = index, `r2` = 0. Its direct callers are `FUN_637b549c`
  (`imx410_calc_gain_pair`) and `FUN_637b5578` (`imx410_calc_gain_cached`). Its
  selector `FUN_63ced98c` searches the bounded ID list at `0x63e20978` (47×u32)
  and returns a row or `0xff`. In that list ID 7 → row 19 **only**, ID 172 →
  row 41, ID 175 → row 44, ID 15 → row 29; ID 7's initial result is *replaced*,
  so the helper's three reads are rows 41, 44-or-41, and 29.
- **The mode routines use the same object but other slots.**
  `imx410_set_mode` `0x637b418c`: one virtual call at `+0xf4`, then a direct
  call to `0x637b40f8`. `imx410_apply_mode_settings` `0x637b3a2c`: slot `+0x1c`
  three times and `+0x14` once; **no** `+0x18` dispatch.
- `0x637b40f8` calls `0x63cecf00`, which iterates register records through
  `0x637b40b0`. None of those three bodies contains a slot-6 dispatch or a call
  to `FUN_637b5268`.
- `rt_t14` lives at `0x64200000`, 47 × `0x78`, rebuilt each boot by
  `FUN_637b2dc0`. `sgc1_param +0x30` is a byte-exact image of `rt_t14` row 19
  across 21 dumps (Wave 57, camera-proven). The live drive V is
  `sgc1_param +0x3c`.
- The **SGc block writer** `0x638e4814` copies `0x144` bytes from
  `param_1[2] + 0x160` to `sgc1_param` `0x64326dc4`; its only resolved direct
  caller is `FUN_6394f350` at call site `0x6394f44c`; route
  `FUN_6394fc24 → FUN_6394f350 → FUN_638e4814`. The anchored scans do **not**
  connect that writer to `FUN_637b5268`.

## Dead ends already gated — do not repeat

- A Thumb-pointer (`addr|1`) scan for `0x637b2dc0`, `0x63ced824`, `0x638e4814`,
  `0x635ca230`, `0x63b652d0`, `0x63b74f28`, `0x63ced8da` returned **zero**:
  none is vtable-dispatched. Same scan found no pointer word for
  `FUN_6394fc24`, `FUN_6394f350`, `FUN_63936584`, `FUN_6394d76c`.
- "Is the gain helper on the mode path" is answered: not in the anchored call
  graph. Do not re-walk `0x637b5268 → 0x637b549c/0x637b5578` hoping for a
  different answer. Extending *past* those two callers is new work and is in
  scope (question 3).
- Per Wave 24's standing warning, a naive word-equals-address scan misses
  GOT-indirect loads. The GOT slot for `0x64200000` is `0x64758200`. Use
  `gotxref.py` and `vdispatch.py` (both PASS), not a raw scan, and say which
  channel each finding came through.

## Questions, in priority order

1. **Who calls the accessor `FUN_637b4920` with index 19 — or with an index
   that can be 19 — other than through the gain helper's selector?** State the
   R15 control first: *what a positive looks like* (e.g. "function F does
   `blx`/`bl` to `0x637b4920` with `r0 = &0x641fec38` and `r1` derived from a
   mode ID that maps to 7"). Then report whether it exists. Cover all three
   channels: direct `bl`/`blx` immediates, slot-6 dispatch sites other than
   `FUN_637b5268`, and vtable-B (`0x646bb3b0`) dispatch sites with their
   receivers.
2. **Resolve the slots the mode path actually does dispatch:** `+0x14` and
   `+0x1c` on `0x637b3a2c`, and `+0xf4` on `0x637b418c`. For each: the vtable-A
   word's address and value, the function it names, and whether that function
   reads `rt_t14` (directly, via the accessor, or via `+0x34`/`+0x38` source
   tables) and at which index. **This is the most likely place the answer
   lives** — the mode path demonstrably touches this object, just not through
   slot 6. If one of these resolves to a row reader that can select row 19, say
   so plainly and name the single 4-byte word that would redirect it.
3. **Backward from the evidence instead of forward from the object.** Wave 57
   proves `sgc1_param +0x30` is a byte-exact copy of row 19, and the copy
   source is `param_1[2] + 0x160` in `FUN_6394f350`. Who fills that staging
   block with row 19's bytes? `STAGING_TRACE.md` leaves this open and calls a
   listener callback a lead, not a producer. A resolved producer here *is* the
   row-19 reader, whether or not it uses the accessor.
4. **If row 19 is never read by the accessor at all**, say so and explain what
   the drive reads instead: the built table directly, a pre-staged copy, or a
   path that never consults `rt_t14` after boot. That is a publishable negative
   and it redirects the whole route — it is as valuable as a positive.

## What this task cannot show, and the honest stop

Static reachability is not a runtime observation. Do not write "confirmed drive
hook point" from a static path; write "statically reaches / does not reach", and
say what the stage-C logging hook would still need to settle. Bound every
negative explicitly: say which index (anchored direct calls, `vdispatch` scan,
GOT xrefs) you searched and what class of control flow it cannot see — computed
branches, runtime-registered callbacks, data-driven dispatch. If partway in you
conclude the question is mis-framed, stop and say so rather than producing a
long trace to fill the space.

## Output

`research/deep_analysis/ROW19_CALLER_TRACE.md`. Every claim tagged
`[Proven-from-firmware]` or `[Inferred]`, each naming the evidence it rests on.
End the report with a section titled exactly `## Recommended hook point for
stage C` giving, in this order: the target address, what it is (vtable word /
call site / instruction window), the displaced or redirected bytes, and one
sentence on what a logger placed there would observe. If your answer is that no
better point than `0x638e482e` was found, write that section anyway and say so —
stage C reads this section and needs it present either way.

Run the FULL section-6 gate suite before reporting, including `wave56.py`
through `wave59.py` and `scripts/trace_rt_t14_selector.py`, and report every
result.
