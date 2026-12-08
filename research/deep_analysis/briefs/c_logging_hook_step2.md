# Stage C — HOOK_PLAN Steps 1+2: a logging hook that changes nothing, proven offline first

**Chain position: stage 3 of 3 (A → B → C), run by `scripts/codex_chain.sh`.**

**Read both of these first — stages A and B wrote them earlier in this same
chain:**

- `research/deep_analysis/ROW19_CALLER_TRACE.md` (stage A). Its final section,
  `## Recommended hook point for stage C`, names your target.
- `research/deep_analysis/SGC1_TRAMPOLINE_TRACE.md` (stage B). Its final
  section, `## Specification for stage C`, is the install-grade spec for the
  copy-call window `[0x638e482e, 0x638e4832)` — **your target if stage A found
  nothing better, which is the likely case.** It gives the register and stack
  contract, the firing pattern and therefore the scratch-record shape, and any
  condition under which you should refuse to build. **Build to it.** You are not
  expected to rediscover what it already settles.

Three warnings about both:

- **Claude has not verified either report.** The project rule is "verify, do not
  relay" (§7a), and the chain ran you before that could happen. Treat their
  claims as `[Unverified-prior-stage]` and **re-derive from `av-cam.bin` every
  fact your hook's correctness depends on** — the target address, the displaced
  bytes, the live registers, the resumption address. If a report and the
  firmware disagree, the firmware wins: say so in your report, loudly, and
  design against the firmware.
- **If stage B's spec says do not hook this window, stop and say so.** It was
  given that option deliberately. Do not build around its refusal.
- **If stage B is missing or its spec section is absent** — it may have failed,
  or stage A may have sent you to a different point entirely — fall back to the
  proven facts below and **flag every assumption you had to make** in the
  report, so the gap is visible rather than silent.

**The operator runs the camera. You do not, ever.** Nothing you produce gets
installed in this task. The deliverable is built, gated, offline-verified code
plus a written design — the operator decides if and when it runs.

## Why this task exists

HOOK_PLAN Step 2 is the step that pays for the whole hooking route. Static
analysis has now declined to answer the key question three times: once on the
staging-block filler, once on `w27`, and once (stage A, maybe) on who reads row
19. A logging hook is the only thing that settles a bounded static negative: it
observes what the path actually reads at frame time, writes what it saw into our
own SHM scratch window, and returns control unchanged.

Step 0 is closed and both of its answers are in hand:

- The **LIRO tail** `[0x6481b300, 0x648c5ffd)` is camera-verified free: a
  decayed `0xAA` poison fill, ~57% exactly `0xAA`, ~98% within two bit-flips, no
  code, no structure, 3 pointer-like words in 174,911 (all `0xaa`-garbage). The
  pack's SHM window `0x64860000` and code window `0x64864000` are inside it.
- It stays free across a **restart** — but it is **not byte-stable** (~5% byte
  flicker, all `0xAA`-family, longest changed run 3 bytes) and **not zero**.
  **Therefore every write into it must be read back and verified.** The existing
  helper already does read-back on every write; keep that discipline.

## Verified facts — do not re-derive (but do re-check what you build on)

- `PHYS_DELTA 0x60000000`, `AVCAM_PHYS 0x035c6000`, so `PA = VA - 0x60000000`.
  Three independent sources agree: our helper, the operator's film-sim pack
  (`ZVP_COLOR_PA_OFFSET`), and bionz-x-research's `VA_TO_PA`.
- `m3og.c` already carries the whole camera-core write primitive: `/dev/mem`
  opened `O_RDWR` with `pread64`/`pwrite64` (not `mmap`, hence no library
  imports at all), `mem_rd`/`mem_wr` at `m3og.c:434`/`:436`, read-back
  verification and stock-value refusal on every write.
- **The fallback target, window `[0x638e482e, 0x638e4832)`** (stage B's spec
  supersedes this list where the two differ — it audited these facts, this
  summary did not): displaces exactly
  the 4-byte instruction `ee f1 14 e9` = `blx 0x63ad2a58`; the call returns to
  `0x638e4832`. Immediately before it: `r0` = `sgc1_param` (`0x64326dc4`),
  `r1` = source block, `r2` = `0x144`, `r3` = source block also. `r4` holds the
  destination pointer, `r5` preserves the wrapper's incoming second argument,
  `[sp]` retains the incoming fifth argument.
- No direct immediate branch anywhere in the image targets inside that window;
  an exact little-endian pointer scan found no word equal to either halfword
  target with or without the Thumb bit; Ghidra records no incoming reference to
  the call instruction or its second halfword. The BLX target `0x63ad2a58` is
  outside the window.
- **Range:** `0x64864000` is `0x00f7f7d2` bytes from the window start
  (`0x00f7f7ce` from the branch PC) — within Thumb `B.W`'s ±`0x1000000` reach.
  Note the contrast: `0x64864000` is `0x10af6e0` from the **accessor**
  `0x637b4920`, i.e. **out** of `B.W` range from there. If stage A sent you to a
  point near the accessor, re-check reach before anything else and report it as
  a blocker if it fails.
- **The value worth logging at the fallback point:** the source field can be
  sampled with a load from `[r1, #0x9c]` before the copy; after the `0x144`-byte
  copy its destination is `[r4, #0x9c]` = `0x64326e60`. Wave 57 establishes the
  live block contains e19's `w27` value in all observed dumps; static code does
  **not** prove e19 is selected on every execution of this call — which is
  exactly why we are logging it.
- The entry window `[0x638e4814, 0x638e4818)` (`38 b5 0d 46` =
  `push {r3,r4,r5,lr}; mov r5,r1`) is **disqualified**: the direct caller at
  `0x6394f44c` branches into it. Do not revive it.
- Toolchain, confirmed present: **zig 0.13.0** as
  `/home/brennan/.venv-a7iii/bin/python3 -m ziglang`
  (`cc -target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4`, the exact
  flags in `helper/build_m3og.sh`); **unicorn 2.1.4** and **capstone** in
  `/home/brennan/.venv-a7iii/bin/python3`; **`llvm-mc`** on PATH for
  hand-assembly. There is **no keystone** and no standalone `arm-*-as` — do not
  write a harness that imports keystone.

## The work, in order. Step 1 before Step 2; do not skip it to save time.

### Step 1 — the offline harness, with the real bytes

HOOK_PLAN Step 1 is still unbuilt and it gates Step 2. Build it:
`research/deep_analysis/scripts/hook_harness.py`, run with the venv python,
using unicorn + capstone.

The pack's own Unicorn tests mock the surrounding av-cam functions. **We can do
better, because we have the image: map `av-cam.bin` itself and execute the real
bytes** of the hooked function and of the trampoline's return path, rather than
a mock. Concretely, it must:

1. Map the image at `0x635c6000` and the RAM windows the code touches, with the
   LIRO code window at `0x64864000` and the SHM window at `0x64860000`.
2. Seed the live register state the hook will actually see — the registers named
   above for the fallback point, or stage A's equivalents — and the real
   `sgc1_param` / staging-block contents from a named dump session, not
   invented bytes.
3. Execute the stock instruction window and record the end state. **That is the
   control**: the hook is correct only if the post-hook state matches it, except
   for the scratch buffer.
4. Execute the hooked path: redirect → logger → original operation → resume at
   the correct address, and assert the end state equals the control, that the
   logged value is the expected one, and that nothing outside the SHM window was
   written.
5. Gate each of those as a named check with a `selftest` subcommand, in the
   project's style. Make the failures legible: a bad trampoline must fail here
   with a readable message, which is the entire point of building it.

Say explicitly, in the report, what the harness **cannot** model: the camera's
hardware, its timing, cache and memory ordering, concurrent access to
`sgc1_param`, and anything the real BLX target does to peripherals. An emulated
pass is not a camera result and must never be written up as one.

### Step 2 — the logging hook itself

Read-only in effect. It observes, records, and returns control unchanged. The
failure mode of a bug must be a wrong number in a scratch buffer, not a changed
camera behaviour.

- **Source** under `windows/tools/camera_tests/K2_open_gate/helper/`, alongside
  `m3og.c`'s existing primitives, in the same no-imports style.
- **Layout:** injected code in the LIRO code window; a documented scratch record
  in the SHM window — magic, version, a monotonic write counter, and the sampled
  fields. Define the record in the report so a later dump level can decode it
  without reading the C.
- **Install order, from HOOK_PLAN's invariants, non-negotiable:** write the code
  first, read it back, verify it matches, and **patch the redirect last**. If
  any stage fails, the redirect stays stock and the camera is untouched. Return
  a negative errno without having patched anything, the way the pack returns
  `-12`.
- **Refuse on any unexpected state.** Foreign data in the window, or a redirect
  point that is not its stock value, means write nothing. Never "repair".
- **Ship the undo in the same task.** An off level that restores the stock
  redirect word/instruction bytes and verifies the restore. Every table level
  has one; this needs one more, not less.
- **For a trampoline specifically:** record the displaced bytes, their
  disassembly and the live registers in the report, the way the film-sim
  trampoline documents itself; re-check that no branch in the image targets
  inside the displaced window; and **reissue the original BLX to its original
  ARM target rather than copying the BLX bytes to a new address** — the encoding
  is PC-relative and copying it is a bug.
- RAM-only, as everything in this project has been. A battery pull reverts it.
- Add the new level(s) to `m3og.c`'s LEVEL map. **Levels 1–49 and 51–69 are
  taken** (50/51 were not free — check the map in HANDOFF.md §6 before choosing;
  `70+` is the obvious place). Build with `build_m3og.sh`, **re-pin the new
  SHA-256s in `m3og.py`'s `STEPS`, and add a `--selftest` simulator branch for
  each new level** — `m3og.py --selftest` fails otherwise, and that failure is
  how we have caught this twice.
- Expose the new levels in `linux/vtotal_bias_stage2.sh` with operator notes, in
  the pattern the `--ve19`/`--ve22` levels already follow, including the dry-run
  and off forms.

## Push back before building if the experiment is misdesigned

This is the first code-injection step in a project where every previous camera
change was a data write the next boot rebuilt. A bad trampoline on a frame-rate
path faults inside the camera core instead of returning a wrong number, and
**the operator has one camera.** If the target stage A handed you is not safely
hookable — out of `B.W` range, displaced bytes that are a branch target, live
registers you cannot establish, a window you cannot prove free — **say so and
stop.** Report the blocker instead of building something whose failure mode is
an expensive brick. That is the wanted outcome in that case, not a disappointing
one.

## Output

`research/deep_analysis/LOGGING_HOOK_DESIGN.md`, every claim tagged
`[Proven-from-firmware]`, `[Inferred]`, `[Emulated]` (passed in the harness, not
on hardware) or `[Unverified-prior-stage]` (taken from stage A's unverified
report). It must contain, as named sections:

1. The target, and the redirect mechanism — vtable word or trampoline.
2. The displaced bytes, their disassembly, and the live register state.
3. The scratch record format.
4. The install and undo sequences, step by step, with the refusal conditions.
5. The harness results: control vs hooked, each gate named.
6. What this cannot show, and what the operator would learn from one run.
7. Exactly what the operator would type, and in what camera state — as notes,
   not as an instruction to run anything now.

Plus the code: `scripts/hook_harness.py`, the helper source, the rebuilt
libraries with re-pinned hashes, the `m3og.py` simulator branches, and the
`vtotal_bias_stage2.sh` levels. Run the FULL section-6 gate suite including
`wave56.py`–`wave59.py`, `trace_rt_t14_selector.py`, `m3og.py --selftest` and
your new harness, and report every result. Do not commit.
