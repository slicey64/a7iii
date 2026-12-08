# Stage F — fix the dump-level ranges properly, then chase the refresh loop

**Two jobs. Job 1 is a correction of stage E's work and must be exactly right.
Job 2 is a new question that today's camera session opened and is the more
interesting of the two.**

**No camera. No commits.** The operator is away from the kit. Do not touch the
camera, service mode, USB or sudo, and do not run any
`linux/vtotal_bias_stage2.sh --go` step.

---

# Job 1 — the two read-only ranges, LEVEL 1 only

## What stage E got wrong

Stage E added `rt_t24` and `rt_t28` to `DUMP` but bumped `N_DUMP` on **both**
sides of the `#if LEVEL == 1`:

```
-#define N_DUMP 26      ->  28     (LEVEL 1, the dump level)   correct
-#define N_DUMP 25      ->  27     (every write level)         WRONG
```

The header's own comment, four lines above, says why that is wrong:

> *"mode_sel is read only by the dump level, so only LEVEL 1 carries it. Keeping
> it out of the write levels leaves their bytes identical to the committed
> builds, which matters because one of them (test18) is not reproducible from
> this repo at this zig version and must not be replaced by a rebuild."*

No write level was rebuilt, so nothing is damaged — but the source now disagrees
with the binaries it is supposed to describe. **Both new ranges are read only by
the dump level and must live only in LEVEL 1.**

E's work is parked in `stash@{0}`. **Do not pop it.** Redo this from the
committed state; the stash is reference only (`git stash show -p stash@{0}`).

## What to do

- `#define N_DUMP` becomes **28** for `LEVEL == 1` and stays **25** otherwise.
- Put both entries inside a `#if LEVEL == 1` block **in the array initializer**,
  exactly as `mode_sel` is done at `m3og_design.h:879`. Copy that pattern.
- **Keep E's extents — they are right and my brief was wrong.** `rt_t24` =
  `0x63e4e79c`, `0x98c` bytes; `rt_t28` = `0x63e22724`, `0x34e` bytes.
  47 × `0x34` = `0x98C` and 47 × `0x12` = `0x34E`. Stage E's brief asked for
  `0x9ac` and `0x342`; those were my arithmetic errors, now corrected.
  Re-check both extents against the image for overlap with a neighbouring table
  and say what you checked.
- Rebuild **only the dump level**. Confirm no write-level `.so` changes: list
  `git status --short` on the helper directory and show that only
  `libJit_m3og_dump.so`, `m3og_design.h` and the re-pinned files appear.
- Re-pin the new hash in **both** places: `m3og.py`'s `STEPS`, and
  `DUMP_SHA_W45` in `research/deep_analysis/scripts/wave40.py:53`.

## The pin is a safety gate, so earn it

`wave40`'s `DUMP_SHA_W45` exists to stop an unverified binary reaching the
camera. Changing it to whatever the compiler emitted would defeat it.
**Before you re-pin, demonstrate that the new build differs from the committed
one only by the two added ranges:** report both SHA-256s, and show the range
table inside the rebuilt `.so` listing 28 entries with the two new ones present
and every pre-existing entry unchanged in name, address and length. State the
old and new hashes side by side in the deliverable so a reader can check the
substitution was deliberate. If you cannot show that, leave the pin alone and
report why — a correct refusal is a better result than a green gate.

`m3og.py --selftest`, `wave40.py selftest` and `wave45.py selftest` must all be
green at the end, with the dump level reproducible from this repo.

---

# Job 2 — does the ~9 Hz refresh loop drive the `sgc1_param` copy?

## Why this is now the most interesting open question

Today's camera session (Wave 61, `FINDINGS.md`) produced a result nobody
designed for. `rt_t14` e19 V was written 3300 → 3620 at 21:14:55Z, and
`sgc1_param +0x3c` read **3620** at 21:15:57Z — **62 seconds later, with no clip
recorded and no restart.** The card holds zero files written after 21:14:00Z, so
the mode cycle the §0b plan called for did not happen. Something re-published
the staging block on its own.

The leading suspect is already documented in this repo: `m3og.py:66` records
that **"the refresh loop runs about nine times a second"**. In 62 seconds it ran
roughly 550 times. `m3og.py:145` records that the `norestart` bit is `0x40` of
the refresh loop's switch byte, and the `ve19` step reported
`Refresh-loop switch: flag byte 0x40  refresh loop on, NO FORCED RESTART`.

**And this may reopen what stage D closed.** D established that
`FUN_63ced432`'s only caller is the thunk `FUN_63ced0d0`, reachable solely
through vtable slot `+0x28`, with no statically resolvable dispatch on the
controller — so D concluded the static route was exhausted. But D only hunted
the `+0x28` dispatch. **A periodic refresh loop is a different entry point
entirely, and nobody has looked for it.** If the loop drives the copy, its call
chain is a caller D never searched, and the Wave 60 producer link may close
statically after all.

## Verified facts — do not re-derive

- Already-dumped ranges: `refresh_state` `0x64354780` (`0x180`),
  `refresh_latch` `0x64688a80` (`0x60`). Both are in every full dump, including
  today's `M3K2_20261208T211557Z_dump`, which is salvaged and complete except
  `dfe_mux0`.
- The proven consumer chain: `FUN_6394fc24 → FUN_6394f350 → FUN_638e4814`, the
  writer called at `0x6394f44c`, source `param_1[2] + 0x160`, `0x144` bytes to
  `sgc1_param` `0x64326dc4`. `FUN_6394f350` enters a listener dispatch at
  `0x6394f3ba`; `FUN_63936584` dispatches slot `+0x0c` on a callback object at
  `0x639365d6`, **target unresolved**. `FUN_6394fc24` has no resolved caller.
- The producer: `FUN_63ced432`, called via slot `+0x24` by the thunk
  `FUN_63ced0d0` (itself slot `+0x28` of tables `0x646bb138` / `0x646bb288`),
  which passes its caller's **5th argument** as the output block.
- `sgc1_param +0x30` is a byte-exact image of `rt_t14` row 19 (Wave 57).

## Questions, in priority order

1. **Find the refresh loop in `av-cam.bin`.** Which code reads the switch byte
   whose `0x40` bit is the `norestart` flag, and what is that byte's address?
   Work from `m3og_design.h`'s `refresh_state` / `refresh_latch` entries and
   whatever `m3og.py` already documents about the loop, then locate the loop
   body. Give its address and how you identified it.
2. **Does that loop reach the `sgc1_param` writer?** Trace forwards from the
   loop body towards `FUN_6394fc24`, `FUN_6394f350`, `FUN_638e4814` or
   `FUN_63ced0d0`. A resolved path is the answer to Wave 61's open trigger
   question. State the R15 control first: what a positive looks like.
3. **If it reaches `FUN_63ced0d0`, what is the 5th argument?** That is the
   output block, and if it resolves to `param_1[2] + 0x160` the Wave 60 producer
   claim closes — the thing stages A, B and D all failed to reach.
4. **Is the loop's period consistent with ~9 Hz?** If you find a timer interval,
   a frame counter or a sleep, report it and compare. `m3og.py:66` says the
   sequence's two frame counters are one apart. This is corroboration, not proof.

## The honest stop

Static reachability is not execution, and a 62-second correlation is not a
proven trigger. The alternatives remain open: a mode change without recording,
or the imaging path resuming when the helper released the camera. **Do not write
that the refresh loop is the trigger.** The most you can establish here is that
a periodic path exists which *could* republish the block, and where it is. If
you cannot find the loop, say so plainly and early — bound the negative by
naming the index you searched and the control flow it cannot see.

---

## Output

`research/deep_analysis/REFRESH_LOOP_TRACE.md`, every claim tagged
`[Proven-from-firmware]`, `[Proven-from-camera]` or `[Inferred]` with its
evidence, containing:

1. **Job 1:** the corrected header, the extent checks, old and new hashes side
   by side, the 28-entry range table from the rebuilt `.so`, and proof no write
   level changed.
2. **Job 2:** findings per question, ending with a section titled exactly
   `## Verdict on the refresh-loop trigger` giving one of:
   - `PATH FOUND` — the loop reaches the writer; with the chain
   - `LOOP FOUND, PATH OPEN` — the loop is located but does not statically reach it
   - `NOT FOUND` — with what you searched

Run the FULL section-6 gate suite including `wave56`–`wave61` if present,
`trace_rt_t14_selector.py`, `hook_harness.py`, `wave40.py`, `wave45.py` and
`m3og.py --selftest`, and report every result. Do not commit.
