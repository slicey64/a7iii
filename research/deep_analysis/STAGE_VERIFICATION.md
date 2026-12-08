# Claude's verification of the A → B → C chain

Per HANDOFF §7a: **verify, do not relay.** Nothing a stage reports is a finding
until it is checked here against `av-cam.bin` or the dumps. This file records
what was checked, what held, what did not, and what was added.

Firmware used throughout: `av-cam.bin`, SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`
(matches the hash stage A reported), image base `0x635c6000`, `PA = VA - 0x60000000`.

---

## Stage A — `ROW19_CALLER_TRACE.md` — VERIFIED, and extended

**Verdict: every load-bearing claim checked holds. The headline result is real
and it overturns the previous negative.** `VTABLE_SLOT_TRACE.md` had concluded
that slot 6's only static consumer was the gain/geometry helper, reading rows
41/44/29 and never row 19. Stage A found a second consumer that the earlier
anchored scan missed: **`FUN_63ced432` (`imx410_copy_param_block`)**, which
dispatches the same slot at `0x63ced4d0` after mapping a requested mode ID, and
**can select row 19** because `ID_LIST[19] = 7`.

Checked directly from the image (all re-derived here, not relayed):

| Claim | Result |
|---|---|
| Image SHA-256 as stated | holds |
| `0x646bb15c = 0x63ced433` (outer vtable names the method) | holds |
| `0x646bb25c = 0x637b48f9`, slot `+0x14` | holds |
| `0x646bb260 = 0x637b4921`, slot `+0x18`, the accessor | holds |
| `0x646bb264 = 0x637b4949`, slot `+0x1c` | holds |
| `0x646bb22c = 0x637b280d`, outer slot `+0xf4` | holds |
| `0x646bb3b0 = 0x637b4921`, vtable B slot 6 | holds |
| ID list `0x63e20978`: ID 7 at row 19 **only**; 172→41, 175→44, 15→29 | holds |
| `0x63ced4c6`–`0x63ced4d0`: `ldr.w r0,[r4,#0x270]; ldr r3,[r0]; ldr r3,[r3,#0x18]; blx r3`, `r1=r6`, `r2=r7` | holds, byte-exact |
| `0x63ced4da`: `0x78` bytes copied to `r5+0x30` via `0x63ad2a58` | holds |
| `FUN_637b48f8` reads field `+0x10`, stride `0x30` | holds |
| `FUN_637b4948` reads field `+0x18`, stride `0x34` | holds |
| `FUN_637b4920` reads field `+0x14`, stride `0x78` | holds |
| Context `+0x08` is the ID-list pointer `0x63e20978` | holds (Wave 58 dump) |

One reporting discrepancy, benign: stage A recorded
`trace_rt_t14_selector.py` at **54/54**; it now runs **59/59**, because stage B
added five more gates to the same file while running. A's count was correct when
A wrote it. No gate assertion was altered — checked by diff.

### What stage A left open, and what verification closed

Stage A correctly hedged its key link: `FUN_63ced432` writes a row at output
`+0x30`, and Wave 57 proves `sgc1_param +0x30` is a byte-exact `rt_t14` row 19,
but **no resolved call edge** ties the method's `param_4` to `FUN_6394f350`'s
`param_1[2]+0x160`. Ghidra reports no direct caller at all.

Disassembling all 406 bytes of the function here — which stage A did not report
— shows it builds **one block from seven context tables at one shared index**:

```
out +0x000  0x30  <- vt +0x14  ctx +0x10  0x64201608  stride 0x30
out +0x030  0x78  <- vt +0x18  ctx +0x14  0x64200000  rt_t14
out +0x0a8  0x34  <- vt +0x1c  ctx +0x18  0x641fece8  rt_t18
out +0x0dc  0x12  <- vt +0x20  ctx +0x1c  0x6460bb60
out +0x0f0  0x08  <- vt +0x24  ctx +0x20  0x63e1fef8
out +0x0fc  0x34  <- vt +0x28  ctx +0x24  0x63e4e79c
out +0x130  0x12  <- vt +0x2c  ctx +0x28  0x63e22724
```

So the block ends at **`+0x142`**, and `FUN_638e4814` publishes **`0x144`**
bytes to `sgc1_param` — the same block, word-aligned. After building it the
function reads `[r5+0x3c]` and `[r5+0x38]` back at `0x63ced5ae`/`0x63ced5b0`:
exactly `sgc1_param`'s live **V and H**, the two fields Wave 56 moved on the
camera.

Testing that layout against the 22 sessions already under
`windows/camera_private/`:

- `sgc1_param +0x30 == rt_t14[19]` — 22/22, row 19 the **only** match of 47 (Wave 57)
- `sgc1_param +0xa8 == rt_t18[19]` — 22/22, row 19 the **only** match of 47 (**new**)
- `sgc1_param +0xf0 == (0x63e1fef8)[19]` — 22/22, read from the **image**; rows
  18/19/20 are byte-identical there, so consistent with 19 but not decisive

The remaining four are **untestable, and recorded as such rather than counted**:
`ctx +0x10` and `ctx +0x1c` are zero in the image (BSS, boot-filled); `ctx +0x24`
and `ctx +0x28` hold values constant across all 22 sessions that appear nowhere
in the image, so their live source is runtime-built too. None contradicts.

**Recorded as Wave 60** (`scripts/wave60.py`, 27 gates, PASS). Status is
`[Inferred, strongly]`, not proven: structural identity across 22 dumps plus a
matching static layout is not an observed call edge, and no caller of
`FUN_63ced432` is resolved. Stage C's logging hook is still what settles it.

### A constraint for stage C that no stage has stated

Slot `+0x18` (word `0x646bb260`) now has **two** consumers: the gain helper
`FUN_637b5268` (three calls, rows 41/44/29) and `FUN_63ced432` (one call,
row-19-capable). A logger on that word sees both, interleaved. **`r2` cannot
separate them** — the accessor returns its fallback row for nonzero `r2`, so
both callers must pass `r2=0` to get a real row. The distinguishing value is the
**return address**: `0x63ced4d2` for the staging producer versus
`0x637b52ee`/`0x637b52fe`/`0x637b530e` for the gain helper. A hook that does not
record `lr` cannot tell which consumer it just served.

### Gate suite, re-run here rather than taken from the report

`wave40 47` · `wave45 25` · `wave47 16` · `wave48 34` · `wave49 34` ·
`wave50 32` · `wave51 22` · `wave52 29` · `wave53 15` · `wave54 35` ·
`wave55 21` · `wave56 35` · `wave57 17` · `wave58 18` · `wave59 42` ·
`wave60 27` · `trace_rt_t14_selector 59` · `rt_table 37` · `diff_dump` ·
`extract_result 6` — all PASS, 0 failed.

---

## Cross-check against the upstream kit — requested 2026-12-08

The findings above were checked against
[ArcaneLantern/a7iii-open-gate-test](https://github.com/ArcaneLantern/a7iii-open-gate-test)
(Kit 2 v17), cloned read-only into an isolated directory and treated as data —
its `CLAUDE.md`/`AGENTS.md` are instructions to *its* contributors and were not
followed.

**The headline is a negative about the method, and it is the most important
thing here: that repo cannot serve as an independent check of these findings.**

- `helper/m3og_design.h` in that kit and in this tree are **the same lineage**.
  Our `DUMP` block is a strict superset of its 20 ranges, and the shared part —
  `rt_t10`/`t14`/`t18`/`t1c`/`t40`/`t44`, `sgc1_param` `0x144`,
  `size_rows_27_28`, `timing_ntsc/pal_27_28` — is **byte-identical**. The kit
  carries the Arcane Lantern copyright (GPL-3.0-only) and our helper tree is the
  derivative, so if anything those addresses came *to* us. Which side first
  derived them is not established, and that is precisely why the agreement
  cannot be cited either way.
- So the striking fact that the kit names the runtime tables by what turn out to
  be the **context object's field offsets** (`t10`/`t1c`/`t44` ↔
  `+0x10`/`+0x1c`/`+0x44`, with Wave 58 having read those very pointers out of
  the live object at `0x641fec38`) is recorded as a **consistency** check. It is
  not gated and not claimed as outside corroboration. Presenting it as
  independent would have been circular.
- The kit knows **nothing** of this result's subject matter: `0x63ced432`, the
  context object `0x641fec38`, `0x638e4814`, `0x638e482e`, `0x6394f350`, the
  vtables and `0x63e1fef8` appear nowhere in it. It can neither confirm nor
  refute the producer claim.
- Its `A0`–`A38` arrays are the **patched target values** its tests write, not
  stock values, so they are not comparable with our stock dumps either.

### What the cross-check did produce: two new tests, and they sharpen the claim

Both trees dump a range called `staging` (`0x64745700`, `0x740`). If
`FUN_63ced432`'s `param_4` were that buffer, the row image would be in it.

- **It is not** — no `rt_t14[19]` image in `mem_staging` in any of 22 sessions.
- Widening the search to **every** dumped range: the `0x78`-byte row-19 image
  occurs in **exactly two** places, `rt_t14+0x8e8` (= row 19) and
  `sgc1_param+0x30`, in all 22 sessions. **Never a third copy.**

That is consistent with a **transient** producer buffer plus one published copy,
and it is the concrete reason the producer claim stays `[Inferred]` rather than
proven: there is no resident buffer in which to catch it. Only stage C's runtime
log can close it.

**The negative is bounded, and the bound is gated:** the 51 dumped ranges are
51,865 bytes over a `0x63b65f48`–`0x64745e40` span, i.e. **0.42%** of the
address space they touch. A copy outside those ranges is not excluded.

`scripts/wave60.py` now carries these as gates — **31 gates, PASS**.

---

## Stage B — `SGC1_TRAMPOLINE_TRACE.md` — VERIFIED, and it corrected us

**Verdict: every firmware claim checked holds, and stage B found a real defect in
a claim this project had already recorded as proven.**

`HOOK_POINTS.md` states that at the copy-call window "`[sp]` retains the incoming
fifth argument." Stage B contradicts it: the wrapper's prologue is
`push {r3,r4,r5,lr}`, so `[sp]`, `[sp+4]`, `[sp+8]`, `[sp+0xc]` hold saved
**r3/r4/r5/lr**, and `[sp]` is saved `r3` — not a fifth argument. Disassembled
here: `0x638e4814 = 38 b5` = `push {r3,r4,r5,lr}`. **Stage B is right and
`HOOK_POINTS.md` is wrong.** A logger built on the old reading would have
mis-saved the frame.

Re-derived from the image:

| Claim | Result |
|---|---|
| Window `[0x638e482e,0x638e4832)` = `ee f1 14 e9` = `blx 0x63ad2a58` | holds |
| Resume at `0x638e4832` (= window + 4) | holds |
| `0x63ad2a58` is **ARM** state, so reissue the call absolutely rather than relocating PC-relative bytes | holds — decodes as ARM `push {r0,lr}; subs r2,r2,#4; blt ...`, a memcpy |
| At the call: `r0 = r4 = 0x64326dc4`, `r1 = r3 = source`, `r2 = 0x144` | holds — `mov r3,r0`; `mov r0,r4`; `mov r1,r3`; `mov.w r2,#0x144` |
| `r5` = the wrapper's incoming `r1` | holds — `0x638e4816: mov r5,r1` |
| `r6`–`r11` live and untouched by the prologue | holds — the push covers only `r3/r4/r5/lr` |
| Sample `[r1,#0x9c]`, destination `0x64326e60` | holds — `0x64326dc4 + 0x9c` |
| w27 at `+0x6c` in the row, landing at `sgc1_param +0x9c` | holds — `27*4 = 0x6c`, `0x30 + 0x6c = 0x9c`, matching Wave 57 |

**Its judgement was also sound where it mattered most.** It named stage A's
vtable word as the primary target and kept its own window as the *alternate*,
and it set an explicit refusal: "Refuse this window as the sole instrument if
the required conclusion is 'the drive read `rt_t14[19]`'; this point proves only
copy input." That is exactly the right boundary — it declined to oversell the
one thing it was asked to specify.

Its firing-pattern answer is honest but weaker than hoped: the dispatcher has a
back edge over four `FUN_6394f350` call sites and repeats while `[r6,#0x3e] != 0`,
and the copy fires at most once per invocation — but **no static maximum or
per-frame rate is established**, so the ring size it recommends is an inferred
design choice, not a derived one.

---

## Stage C — `LOGGING_HOOK_DESIGN.md` — VERIFIED as built; nothing is a camera result

**Verdict: structurally sound, correctly scoped, and it independently found the
defect I had flagged as the open risk.**

From its own run notes: *"During final review, firmware call-site disassembly
showed the vtable slot also serves the gain helper; the logger and harness were
extended to record and check raw LR before the final 15/15 pass."* So it reached
the two-consumer problem by a different route than Wave 60 did and fixed it
before reporting. The ring record grew from six words to seven, which is why the
SHM region changed size mid-run (`0x10 + 64*24 = 1552` → `0x10 + 64*28 = 1808`).

| Claim | Result |
|---|---|
| Interposer at `0x648672e0`, 396 bytes; pointer `0x648672e1` | holds — `hook_trampoline.bin` is exactly 396 bytes; `0x648672e0 \| 1` = `0x648672e1` |
| SHM ring at `0x64860000`, 1808 bytes | holds — `0x10 + 64*28 = 1808`; magic `0x31434753` = `SGC1` |
| Both regions inside the Wave 59 verified-free LIRO tail | holds — `[0x6481b300, 0x648c5ffd)` contains both, and they do not overlap |
| Four slot-6 call sites, raw Thumb LR `0x63ced4d3` vs `0x637b52ef/52ff/530f` | holds — same sites Wave 60 found, quoted as raw LR rather than return address |
| `r2 = 0` at all four, so the selector cannot discriminate | holds |
| Row 19's w27 is 1154 | holds — identical in all 22 sessions |
| Hook hashes pinned and matching the built `.so` files | holds — `80a37cb6…` and `5a4e05c7…` match byte-for-byte |
| Undo level shipped | holds — `hook`/`hook_off` both present, with simulator branches |
| Install order: code first, verify, redirect last | holds as written in the design |

**The design choice I did not expect, and it is the better one.** It took a
**data-pointer redirect** rather than a trampoline: replacing one vtable word
means **no displaced instruction bytes and no PC-relative branch-range
requirement at all**, which removes the whole class of risk stage B was auditing
on the copy-call window. It discarded the copy-call candidate once it confirmed
stage A had named the vtable word.

**Limits, which it states and which stand:**

- Every claim is tagged `[Emulated]` or `[Inferred]`. **No camera result is
  claimed, and none exists.** An emulated pass is not a hardware pass.
- The harness starts the staging case *at the call setup* with `r6=19`, `r7=0`,
  so it **does not execute the preceding mode-ID lookup**; the gain case starts
  at `0x637b52e0` with `r7=41`, skipping that helper's own mapping.
- The outer-controller address and caller stack are **emulator fixtures**; only
  the context, table and `sgc1_param` bytes come from named dumps.
- Its own stated boundary, which agrees with Wave 60 from the opposite
  direction: a run "would **not** prove that `FUN_63ced432` runs for the drive's
  4K24 path or that its returned row becomes the later `sgc1_param` staging
  block; those links remain unresolved."

### Gate suite, re-run here after the path scrub

`wave40 47` · `wave45 25` · `wave47 16` · `wave48 34` · `wave49 34` ·
`wave50 32` · `wave51 22` · `wave52 29` · `wave53 15` · `wave54 35` ·
`wave55 21` · `wave56 35` · `wave57 17` · `wave58 18` · `wave59 42` ·
`wave60 31` · `trace_rt_t14_selector 59` · `hook_harness 15` ·
`m3og --selftest 0 failed` — all PASS.

Stage A reported the selector suite at 54; it is 59 because B added five gates to
the same file afterwards. Both counts were right when written.

---

## Stage D — `PRODUCER_CALLER_TRACE.md` — VERIFIED; verdict NARROWED, and that is decision-relevant

**Verdict: `NARROWED`, and I confirmed the mechanism byte-for-byte rather than
taking it on report. The practical upshot is that this link cannot be closed
statically, so no further static work on it is worth commissioning.**

Stage D found the caller that `Ghidra` could not: `FUN_63ced0d0`, reached via
slot `+0x24` on the controller. But it is a **10-byte forwarding thunk**, and
reading it settles the question:

```
0x63ced0d0  03 68   ldr r3,[r0]         ; vptr
0x63ced0d2  10 b5   push {r4, lr}       ; sp -= 8
0x63ced0d4  5c 6a   ldr r4,[r3,#0x24]   ; -> FUN_63ced432
0x63ced0d6  02 9b   ldr r3,[sp,#8]      ; r3 = the CALLER's 5th argument
0x63ced0d8  a0 47   blx r4
0x63ced0da  10 bd   pop {r4, pc}
```

After the 8-byte push, `[sp,#8]` is the caller's first *stack* argument slot —
i.e. argument 5. So the thunk discards its own incoming `r3` and substitutes the
stacked 5th argument as `FUN_63ced432`'s `param_4`, the output block. **The
staging-buffer pointer therefore originates one frame further out, in a caller
that is itself only reachable through vtable slot `+0x28`.**

| Claim | Result |
|---|---|
| Slot `+0x24` dispatch at `0x63ced0d0`–`0x63ced0d8` | holds, byte-exact |
| Both controller tables: `+0x24 = 0x63ced433`, `+0x28 = 0x63ced0d1` | holds for `0x646bb138` **and** `0x646bb288` |
| GOT `0x64758a90 = 0x646bb130`, GOT `0x64755634 = 0x646bb280`, constructors add 8 | holds — vptrs `0x646bb138` / `0x646bb288` |
| `FUN_63ced0d0` sits at `+0x28` in both tables, so its `r0` is the controller | holds |
| `param_4` is an unresolved incoming stack argument | **holds — it is argument 5, loaded from `[sp,#8]`** |

**Why this closes the question of further static work.** D's slot `+0x28` census
found 243 dispatch sites image-wide, and only three in the controller class
(`0x637b3012`, `0x637b3026`, `0x63ced550`) — all with receiver offset `+0x270`,
which is the *nested context*, not the controller `this`. I spot-checked
`0x63ced550`: it is inside `FUN_63ced432` itself (`ldr r3,[r3,#0x28]` at
`0x63ced54e`, receiver `[r4,#0x270]`), exactly as D reports. So there is **no
statically resolvable slot-`+0x28` dispatch on the controller**, and the chain
dead-ends one frame short of the staging buffer.

Combined with Wave 60's dump-side negative — the row image exists in exactly two
places across 51 ranges in 22 sessions, so the producer's buffer is transient —
**both routes to this link are now exhausted.** The stage-C camera log is the
only remaining way to close it. That is worth knowing: it means the answer is not
"analyse harder", it is "run the camera".

**Stage D also closed the harness gap**, which was the real defect left in stage
C. `hook_harness.py` previously seeded `r6=19` rather than executing the mode-ID
lookup. It now runs the real `FUN_63cecfe6` bytes against the live context and
asserts the mapping from firmware code: *"real firmware mode-ID scan maps
live-context mode ID 7 to row 19: FUN_63cecfe6 returned 19 using r1=7,
r2=0x63e20978, r3=47; no rt_t14 fixture supplied."* Verified by running it here.

Gates after D: `trace_rt_t14_selector` 59 → **62**, `hook_harness` 15 → **18**,
`wave60` **34**. All PASS.

---

## Standing conclusion

The hook route now has a **named 4-byte target** (`0x646bb260`), a **built and
emulated logger with its undo**, and a **verified-free window** to put it in.
What it does not have is any camera observation. Three links remain open and only
a run closes them: that `FUN_63ced432` executes on the 4K24 drive path, that its
output becomes the `sgc1_param` staging block, and that the slot is writable and
persistent at runtime (the word is image data, so a boot rebuild restores it).

No camera action is authorised by any of this.
