# Stage D — who calls `FUN_63ced432`, and what does it pass as `param_4`?

**Analysis only. Read-only on the firmware. The operator is away from the
camera, so there is no camera step in this task and must not be one.** Add no
`waveNN.py` and no `FINDINGS.md` section. You may extend
`scripts/trace_rt_t14_selector.py` and `scripts/hook_harness.py` — both are
yours — and the harness work in question 4 is wanted.

## Why this task exists, and what would make it a success

Wave 60 (committed, `scripts/wave60.py`, 34 gates) established that
`FUN_63ced432` (`imx410_copy_param_block`) builds **one block from seven context
tables at one shared index**, and that `sgc1_param`'s layout matches that block
at **five independent offsets, three of them uniquely selecting row 19 across 22
camera sessions**. The block ends at `+0x142`; `FUN_638e4814` publishes `0x144`
bytes to `sgc1_param`. After building it, the function reads `[r5+0x3c]` and
`[r5+0x38]` back — exactly `sgc1_param`'s live V and H, the fields Wave 56 moved
on the camera.

So it is almost certainly the staging-block producer that `STAGING_TRACE.md`
left unidentified. **Almost** is the problem. The claim is `[Inferred,
strongly]`, and one fact is missing to make it `[Proven]`:

> **no resolved caller of `FUN_63ced432` exists at all**, so nothing ties its
> `param_4` to `FUN_6394f350`'s source block `param_1[2] + 0x160`.

Searching the dumps cannot settle it — the row-19 image appears in exactly two
places across every dumped range (`rt_t14[19]` and `sgc1_param+0x30`, never a
third), which says the producer's output buffer is **transient**. So there is
nothing to catch in RAM, and this is now a pure static-analysis question. Yours.

**A success here is one of two outcomes, and the negative is as valuable:**
either a resolved call chain whose 4th argument is demonstrably
`param_1[2] + 0x160`, or a clear statement that no static caller is resolvable
and why — which would make the stage-C camera run the only remaining route.

## Verified facts — do not re-derive

All re-checked against `av-cam.bin` (base `0x635c6000`, `PA = VA - 0x60000000`,
SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).

- **`FUN_63ced432`**, 406 bytes, Thumb entry `0x63ced433`. Signature as used:
  `(r0=this, r1=param_2, r2=param_3_ptr, r3=param_4_out)`. Prologue
  `push {r4-r8,sb,sl,lr}`, then `r4=r0`, `sb=[r2]`, `r7=r1`, `r8=r2`,
  **`r5=r3`** — so the output block pointer lives in `r5` for the whole body.
- It is named by **two** vtable words, both at **slot `+0x24`**:
  `0x646bb15c` (table `0x646bb138`) and `0x646bb2ac` (table `0x646bb288`). Both
  hold `0x63ced433`. `functions.json` lists both as its `table_vas`. Class hints
  `N6Camera6Imager14ImagerCtrlBaseE` and
  `N6Camera6Imager6IMX41019C_ImagerCtrl_IMX410E`.
- **Ghidra resolves zero direct callers.** The anchored direct-call index also
  found zero immediate `bl`/`blx` to it.
- Its early exits: `sb == 0x11` returns 2; selector `0xff` returns 2; the guard
  `r7 >= [row+0x1c]` returns 2. Success returns 0.
- The output layout (offset, length, context field): `(+0x00,0x30,+0x10)`,
  `(+0x30,0x78,+0x14 = rt_t14)`, `(+0xa8,0x34,+0x18 = rt_t18)`,
  `(+0xdc,0x12,+0x1c)`, `(+0xf0,0x08,+0x20)`, `(+0xfc,0x34,+0x24)`,
  `(+0x130,0x12,+0x28)`; then `strb [r5+0xf8]` from `[r4+0x253]`, a virtual call
  `[[r4]+0xec]` with `(r4, r8, r5, r6)`, and `FUN_63cec28c(r4+0x1e, [r5+0x3c], [r5+0x38])`.
- **The consumer side**, already proven: `FUN_6394fc24 → FUN_6394f350 → FUN_638e4814`,
  the writer called at `0x6394f44c` with source `param_1[2] + 0x160`, copying
  `0x144` bytes to `sgc1_param` `0x64326dc4`. `FUN_6394f350` first enters a
  listener dispatch at `0x6394f3ba`; `FUN_63936584` dispatches slot `+0x0c` on a
  callback object at `0x639365d6`, **target unresolved**. `FUN_6394fc24` has no
  resolved direct caller.
- Context object `0x641fec38`, vtable A `0x646bb248`, bound 47 at `+0x04`, ID
  list `0x63e20978` at `+0x08`, `ID_LIST[19] = 7`.
- Stage C's logger redirects `0x646bb260` (vtable A slot `+0x18`) to a
  396-byte interposer at `0x648672e0`, ring at `0x64860000`. Built, hashes
  pinned, `hook_harness.py` 15 gates. Not installed.

## Dead ends already gated — do not repeat

- Thumb-pointer (`addr|1`) scans for `FUN_637b2dc0`, `0x63ced824`, `0x638e4814`,
  `0x635ca230`, `0x63b652d0`, `0x63b74f28`, `0x63ced8da`, `FUN_6394fc24`,
  `FUN_6394f350`, `FUN_63936584`, `FUN_6394d76c`: **all zero**.
- Slot `+0x18` consumers are fully enumerated: the gain helper `FUN_637b5268`
  (three calls, rows 41/44/29) and `FUN_63ced432` (one, row-19-capable). Settled;
  do not re-enumerate.
- Mode-path slots are resolved: `+0x14`→`FUN_637b48f8` (field `+0x10`, stride
  `0x30`), `+0x1c`→`FUN_637b4948` (field `+0x18`, stride `0x34`),
  outer `+0xf4`→`FUN_637b280c`. None reads `rt_t14`.
- Searching dumps for a third copy of the row-19 image: done, **none exists**,
  over 51 ranges in 22 sessions. Do not re-run it; the buffer is transient.

## Questions, in priority order

1. **Who dispatches slot `+0x24` on either `0x646bb138` or `0x646bb288`?**
   State the R15 control first — what a positive looks like, e.g. "function F
   does `ldr r3,[rThis]; ldr r3,[r3,#0x24]; blx r3` with `rThis` an object whose
   vptr is one of those two tables". Then report whether it exists. Use
   `vdispatch.py`'s anchored CFG scan (it is what found `FUN_63ced432` itself
   via slot `+0x18`) and `gotxref.py`, not raw word scans, and say which channel
   each hit came through. **Enumerate every `+0x24` dispatch site in the image
   and then filter by receiver**, the same method that worked for slot `+0x18`.
2. **For each caller found, what is the 4th argument (`r3` at entry)?** This is
   the whole question. Trace it back: is it `param_1[2] + 0x160`, a field of the
   same object the mode-event route uses, or a stack buffer? If it resolves to
   `param_1[2] + 0x160`, say so explicitly and show the arithmetic — that single
   fact promotes Wave 60 from `[Inferred, strongly]` to `[Proven]`.
3. **Which object installs those two vtables, and is it the mode-event route's
   object?** `FUN_6394f350` takes `param_1` and uses `param_1[2]`. If the
   constructor that writes vptr `0x646bb138` or `0x646bb288` builds an object
   that reaches `FUN_6394f350`'s `param_1`, that is the missing edge. Also worth
   resolving: the **unresolved listener callback** at `0x639365d6` (slot `+0x0c`),
   which `STAGING_TRACE.md` has called a lead for several waves — if its target
   is a method on an object whose vptr is one of these two tables, the chain
   closes there.
4. **Harden the harness, which is a real gap in stage C.** `hook_harness.py`
   seeds the staging case at the call setup with `r6=19`, `r7=0`, so it **never
   executes the mode-ID lookup**. Extend it to run the real
   `FUN_63ced10a` / `FUN_63ced106` / `FUN_63cecfe6` bytes with the live context
   from `M3K2_20261208T025348Z_context` and assert that **mode ID 7 maps to row
   19 through actual firmware code**, rather than a fixture. Gate it. This is
   independent of questions 1–3, so do it even if those come back empty.

## What this task cannot show, and the honest stop

Static reachability is not execution. Even a resolved caller chain will not show
that this path runs for 4K24 on this body — only the stage-C log can. Do not
write "proven that the drive reads row 19"; the most you can prove here is that
the producer's output *is* the block `sgc1_param` receives. Bound every negative:
name the index you searched (anchored CFG spans, `vdispatch` object-offset model
with its `0x10000` cap, GOT xrefs) and the control flow it cannot see —
computed branches, runtime-registered callbacks, data-driven dispatch. If you
conclude no static caller is resolvable, say that plainly and early rather than
producing a long trace; that negative is a result and it tells us the camera run
is the only route left.

## Output

`research/deep_analysis/PRODUCER_CALLER_TRACE.md`, every claim tagged
`[Proven-from-firmware]` or `[Inferred]` with the evidence it rests on, plus any
earned gates in `trace_rt_t14_selector.py` and the question-4 harness gates.
End with a section titled exactly `## Verdict on the Wave 60 producer claim`
saying which of these holds, in one line, and why:

- `CLOSED` — `param_4` is demonstrably `param_1[2] + 0x160`
- `NARROWED` — a caller exists but its 4th argument is not resolvable statically
- `OPEN` — no static caller is resolvable; the camera run is the only route

Run the FULL section-6 gate suite including `wave56`–`wave60`,
`trace_rt_t14_selector.py`, `hook_harness.py` and `m3og.py --selftest`, and
report every result. Do not commit.
