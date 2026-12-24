# The hooking route: staged plan

The operator chose the hooking route over table writes on 2026-12-08. This is
the plan, ordered so that every step is cheaper to undo than the one after it,
and so the first camera action is read-only.

See `HOOK_MECHANISM.md` for the verified mechanism and the negative result that
none of our seven known timing functions is vtable-dispatched.

## What we already have

More than expected. `m3og.c` already carries the whole camera-core write
primitive:

- `/dev/mem` opened `O_RDWR`, with `pread64` / `pwrite64` rather than `mmap` —
  no library imports at all, which is why the helper has none.
- `mem_rd` / `mem_wr` at `m3og.c:434` / `:436`.
- `PHYS_DELTA 0x60000000` and `AVCAM_PHYS 0x035c6000`, so
  `PA = VA - 0x60000000` is already how every write is addressed.

That constant now has **three independent sources**: our helper, the operator's
film-sim pack (`ZVP_COLOR_PA_OFFSET`), and bionz-x-research's `VA_TO_PA`.

The helper also already does read-back verification and stock-value refusal on
every write, which is most of the install discipline a hook needs.

## What is missing

1. A **verified free RAM window** in the camera core. The pack uses
   `0x64860000` (SHM) and `0x64864000` (code), inside a region it documents as
   the free LIRO tail, runtime tail `0x6481b300`, limit `0x648c5ffc`. Our image
   ends at `0x6475e578`, so that is runtime-only RAM.
   **Our dumps do not cover any of it** — the highest VA we dump is
   `0x64745700`. We are taking "free" on the pack's word, which is not our
   standard for anything we write to.
2. A **redirect point** on the sensor timing path. Codex is working this now.
3. The **injected code** itself.
4. An **offline test** that runs the injected code before the camera does.

## The staged plan

### Step 0 — read-only, on the camera. Does the window actually look free?

Add the LIRO tail to the dump ranges and read it: `0x6481b300`-`0x648c5ffc`,
and the pack's `0x64860000`-`0x64868000` in particular. Then check that the
proposed code and SHM windows are zero, or at least unchanging across a mode
cycle and a restart.

This is a `/dev/mem` **read**. It cannot affect the camera, it needs no new
helper level beyond a range addition, and it gates everything after it. If the
window is not free on this body, the whole plan changes shape, and better to
learn that from a dump than from a fault.

### Step 1 — offline, no camera. A Unicorn harness with the real bytes.

The pack ships Unicorn tests that run the injected code for real but **mock**
the surrounding av-cam functions, and run genuine `libObj.so` bytes for the
Linux-side hook. We can do better on the camera-core side than the pack did,
because we have the image: map `av-cam.bin` itself and execute the **real**
bytes of the hooked function, rather than a mock of it.

That turns "we think the trampoline resumes correctly" into something executed.
It still cannot model the camera's hardware or its timing, and it must not be
reported as if it could.

### Step 2 — a logging hook that changes nothing

The first hook must be **read-only in effect**: it observes the timing-row read,
writes what it saw into our own SHM window, and returns control unchanged. No
camera behaviour changes, and the failure mode of a bug is a wrong number in a
scratch buffer.

This is the step that pays for the whole route: it answers what the readout path
actually reads from e19's row, and therefore whether `w27` is consumed —
the question static analysis has now declined to answer twice, once on the
staging-block filler and once on `w27` itself.

### Step 3 — only then, a hook that changes a value

Not designed yet, and deliberately so. Step 2's log decides what Step 3 should
write. Designing it now would be guessing with a camera attached.

## Invariants for anything that touches the camera core

Ported from the pack's installer, which gets this right, plus our §5 habits:

- **Write code first, read it back, verify it matches, and patch the redirect
  last.** If any stage fails, the redirect stays stock and the camera is
  untouched. The pack returns `-12` without having patched a vtable; we do the
  same.
- **Refuse on any unexpected state.** Foreign data in the window, or a redirect
  point that is not the stock value, means write nothing. Never "repair".
- **Always ship the undo.** Every hook level needs its off level, as every
  table level has one.
- For a trampoline: never place one without checking that **no branch anywhere
  in the image targets an address inside the displaced window**, and record the
  displaced bytes, their disassembly and the live registers, the way the
  film-sim trampoline documents itself.
- RAM-only, as everything in this project has been. A battery pull reverts it.

## Honest statement of the added risk

Every camera change so far has been a data write that the next boot rebuilds.
Injecting code is a different class: a bad trampoline on a frame-rate path
faults inside the camera core instead of returning a wrong number. The pack does
precisely this and works, which shows the risk is manageable — but it is
manageable because its author verified displaced bytes, in-window branch
targets and live registers before running anything.

The operator has one camera. Steps 0 and 1 cost nothing and remove most of the
guesswork; neither is skipped to get to Step 2 faster.
