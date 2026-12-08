# Stage B — specify the `sgc1_param` copy-call window `0x638e482e` to install-grade

**Chain position: stage 2 of 3 (A → B → C), run by `scripts/codex_chain.sh`.**

**Read `research/deep_analysis/ROW19_CALLER_TRACE.md` first — stage A wrote it
in this same chain, and Claude has not verified it yet.** The project rule is
"verify, do not relay" (§7a) and the chain ran you before that could happen, so
treat stage A's claims as `[Unverified-prior-stage]` and re-derive from
`av-cam.bin` anything you build on. If stage A and the firmware disagree, the
firmware wins; say so in your report.

**You are writing the specification that stage C builds against.** C is the
logging hook (HOOK_PLAN Steps 1+2). It targets whatever stage A's closing
`## Recommended hook point for stage C` section names, and **falls back to this
window** — the likely case. So two of your answers are direct design inputs to
C, and C has to guess them if you leave them vague:

- **Question 3, how often the call fires and with what selected** — this decides
  whether C's scratch record needs one slot or a ring buffer.
- **Question 2, the complete register and stack contract** — this is exactly
  what C's trampoline must preserve. The existing HOOK_POINTS facts cover
  `r0`–`r5` and `[sp]`, but they were never audited for completeness. That audit
  is yours.

Write them so C can build from them without rediscovering anything.

If stage A found a **better** hook point, then C is not targeting this window
and you are instead specifying the independent second candidate, so the operator
has two documented options. Say which case you are in, in your first section.

**The operator runs the camera. You do not.** Nothing here gets installed.
Read-only on the firmware; no commits.

## Why this window, and why it needs this much care

It is the **one trampoline window that survived** the `HOOK_POINTS.md` audit of
our whole path. Nine functions were examined; the writer prologue was
disqualified because a direct caller branches into it; this call site is the
only candidate left standing. And it sits one instruction before the copy that
*demonstrably* carries the number we care about: Wave 57 proves `sgc1_param
+0x30` is a byte-exact image of `rt_t14` row 19 across 21 dumps, and
`sgc1_param +0x3c` is the live drive V the operator has moved with `--ve19`.

So this is the highest-confidence observation point in the project — and the
first place we would inject code. Both facts argue for the same thing: specify
it to the point where the remaining risk is named, not discovered.

## Verified facts — do not re-derive

Checked against `av-cam.bin` (base `0x635c6000`, `PA = VA - 0x60000000`):

- `FUN_638e4814` is the `sgc1_param` bulk writer: it copies `0x144` bytes from
  its first argument to `0x64326dc4`. The destination is formed PC-relative —
  pool word `0x00a425a2` at `0x638e485c`, PC value `0x638e4822` — resolving to
  `0x64326dc4`. It passes dest, source, length `0x144` to `FUN_63ad2a58` at
  `0x638e482e`.
- **The window** `[0x638e482e, 0x638e4832)` displaces exactly `ee f1 14 e9` =
  `blx 0x63ad2a58`; the call returns to `0x638e4832`.
- **Live registers immediately before it:** `r0` = `0x64326dc4`, `r1` = source
  block, `r2` = `0x144`, `r3` = source block also; `r4` = destination pointer,
  `r5` = the wrapper's incoming second argument, `[sp]` = the incoming fifth
  argument.
- **In-window branch audit, already done and clean:** no direct immediate branch
  in the image targets inside the window; an exact little-endian pointer scan
  found no word equal to either halfword target with or without the Thumb bit;
  Ghidra records no incoming reference to the instruction or its second
  halfword. The BLX target `0x63ad2a58` is outside the window.
- **Reach:** `0x64864000` is `0x00f7f7d2` from the window start, `0x00f7f7ce`
  from the branch PC — inside Thumb `B.W`'s ±`0x1000000`.
- **The sample point:** `[r1, #0x9c]` before the copy; after the copy its
  destination is `[r4, #0x9c]` = `0x64326e60`.
- **Caller route:** `FUN_6394fc24 → FUN_6394f350 → FUN_638e4814`, with the call
  at `0x6394f44c` and source block `param_1[2] + 0x160` in the relevant branch.
  `FUN_6394f350` enters a listener dispatch at `0x6394f3ba` first.
  `FUN_6394fc24` has no resolved direct caller, so its registration path is
  open.
- **LIRO tail** `[0x6481b300, 0x648c5ffd)` is camera-verified free poison,
  stable-as-free across a restart but **not byte-stable and not zero** — every
  write needs read-back.
- The entry window `[0x638e4814, 0x638e4818)` is **disqualified**; do not revive
  it.

## Questions, in priority order

1. **Is the displaced instruction safe to displace on every execution?** The
   static branch audit is clean, but it cannot see computed or
   runtime-constructed control flow. Say what classes of control flow could
   still land inside those four bytes, whether any evidence suggests they do,
   and what the camera-side consequence of a mid-window entry would be.
2. **Is the register and stack contract complete?** Enumerate everything live
   across the call site — not just what the trampoline reads. Confirm `r4`,
   `r5` and the stack argument survive, state the required alignment, say what
   the original BLX target `0x63ad2a58` does to registers (it is **ARM**, not
   Thumb — the trampoline must reissue the call, not relocate the encoding), and
   name anything a logger must preserve that a naive save/restore would miss.
3. **How often does this call fire, and with what selected?** Wave 57 shows the
   live block carries e19's row in every observed dump, but nothing shows e19 is
   selected on *every* execution. Characterise it statically: what reaches
   `FUN_6394f350`'s relevant branch, what the listener dispatch at `0x6394f3ba`
   can do first, and whether a mode change fires this once, repeatedly, or per
   frame. This decides whether the scratch record needs one slot or a ring.
4. **What does a logger here actually prove, and what can it not?** Be precise:
   observing the value entering `sgc1_param` is not the same as observing the
   drive reading `rt_t14[19]`. If this hook cannot distinguish "the drive read
   row 19" from "something copied a block that happens to match row 19", say so
   — that limitation decides whether this point can close the question stage A
   left open, or only narrow it.
5. **The persistence question, honestly.** Wave 55 established a boot rebuild
   restores patched data. For an instruction-window trampoline: is this window
   image-backed code that a rebuild would restore, and what survives a restart
   versus a battery pull? The operator needs to know what state the camera is in
   after a power cycle without being told to find out empirically.

## What this task cannot show

Everything here is static plus, at best, emulated. It cannot show that the hook
runs correctly on the hardware, that the window is writable at runtime, or that
the timing is survivable on a frame path. Tag claims accordingly and do not let
a clean audit read as a green light — the report's job is to let the operator
decide with the risks named, not to recommend running it.

If your audit concludes this window should **not** be the first injection point
on this body, say that. A documented refusal is a successful outcome for this
stage.

## Output

`research/deep_analysis/SGC1_TRAMPOLINE_TRACE.md`, every claim tagged
`[Proven-from-firmware]`, `[Inferred]`, `[Emulated]` or
`[Unverified-prior-stage]`, each naming its evidence.

End the report with a section titled exactly `## Specification for stage C`,
giving, in this order: the target window and resumption address; the displaced
bytes with their disassembly; the full register and stack contract the
trampoline must preserve; the sample point and what it holds; the call's firing
pattern and therefore the scratch-record shape C should use (single slot or
ring, with a size); and any condition under which C should refuse to build at
all. Stage C reads this section — write it even if your answer is "do not hook
here", and say that plainly if so.

If the spec establishes anything gateable from the firmware — displaced bytes,
the branch-audit negative, the reach arithmetic — add gates for it to
`scripts/trace_rt_t14_selector.py`. Do **not** write `scripts/hook_harness.py`;
that is stage C's, and it does not exist yet when you run.

Run the FULL section-6 gate suite including `wave56.py`–`wave59.py`,
`trace_rt_t14_selector.py` and `m3og.py --selftest`, and report every result.
Do not commit.
