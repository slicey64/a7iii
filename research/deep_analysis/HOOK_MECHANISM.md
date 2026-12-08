# Code injection into the camera core is already solved on this firmware

Source: the operator's own `A7III-FW404-RecipeLab-FilmSims3D-RAM-Pack`, a
working RAM-only pack for ILCE-7M3 FW 4.04 that ships 56 3D-LUT film looks
visible in live view, recorded video and JPEGs. Every address below was checked
against our `av-cam.bin`. The pack is the operator's; this file records only
what we verified and what it implies for open gate.

## The mechanism, verified

```
/* av-cam.bin RTOS VMA -> Linux /dev/mem PA: PA = VMA - 0x60000000 */
```

That constant is independently the `VA_TO_PA` of bionz-x-research's tooling, so
two sources agree. The pack then:

1. maps camera-core RAM from Linux userspace through `/dev/mem`;
2. writes its own ARM code into free RAM past the image end — it calls
   `0x64860000` SHM and **`0x64864000` injected code**, inside a region it
   documents as the free LIRO tail (runtime tail `0x6481b300`, limit
   `0x648c5ffc`). Our image ends at `0x6475e578`, so all of that is
   runtime-only RAM, which is consistent with "free";
3. redirects camera-core execution by **overwriting vtable function pointers**
   at `0x64725618` and `0x64725638`.

We verified both vtables in our own image: 16 entries, every one an in-image
Thumb function pointer (`0x63b0d455`, `0x63d99b3d`, `0x63d99b07`, `0x63d99ae9`,
`0x63d99bbb`, `0x63d99a97`, `0x63d99a1f`, `0x63d999fd`, then `0x63d9a40f`,
`0x63d9a3a3`, `0x63d9a34f`, `0x63d9a2fb`, `0x63d9a293` x3, `0x63b0d9dd`).
The pack declares 7 capture hooks and 11 live hooks on that pipeline.

Separately, for the Linux-side UI it uses a classic displaced-instruction
trampoline on `libObj.so` `EventManager::push` (ref base `0x062c0000`, push at
`+0x00863f88`), documenting the 12 displaced bytes, the live registers, and the
one in-window branch target. Two hooks chain there, one at `push+0`, one at
`push+0x14`. That is careful work and a good model to copy.

## Why this matters more than it looks

Our open-gate effort has been **data writes only**, and three of the walls we
have spent the week on are artifacts of that choice:

- `rt_t14` is BSS and the installer rebuilds it from source tables every boot,
  so table writes never persist.
- Writes do not latch until a mode change, which is why every test needs the
  4K 24p -> HD 120p -> 4K 24p cycle.
- Twice now, static analysis has declined to name a consumer — the staging
  block's filler, and now `w27`. We cannot write what we cannot find.

A hook dissolves all three. Code that runs on every call has nothing to persist
and nothing to latch, and — the real prize — **a hook can log its arguments**.
A logging hook on whatever consumes the timing row would say what the readout
path actually reads, live, at frame rate. That answers the `w27` question
empirically, which is exactly what static analysis has twice failed to do.

## The negative result: our timing functions are not vtable-dispatched

We searched the whole image for Thumb pointers (`addr | 1`) to every
timing-path function we have identified:

| function | role | Thumb-pointer refs |
|---|---|---|
| `0x637b2dc0` | `rt_t14` installer | **0** |
| `0x63ced824` | `rt_t14` row builder | **0** |
| `0x638e4814` | `sgc1_param` staging bulk-copy | **0** |
| `0x635ca230` | `rt_t18` builder (bionz-x) | **0** |
| `0x63b652d0` | receiver V-total | **0** |
| `0x63b74f28` | the claimed VTOTAL generator | **0** |
| `0x63ced8da` | `hmax / 72` helper | **0** |

So the colour pipeline's vtable-swap **does not transfer to these**. They are
direct-called, and redirecting them would need a displaced-instruction
trampoline on camera-core code rather than a pointer write.

The capability is there in principle: the region `0x64700000`-image-end holds
**5,536 in-image Thumb function pointers in 107 runs** of six or more, so the
camera core is heavily vtable-dispatched and the two colour vtables are two
among thousands. Our seven functions simply are not among the entries. Whether
something upstream on the sensor-drive path *is* dispatched that way is open,
and is the question worth asking next.

## Risk, stated plainly

Everything we have done to the camera so far has been a data write to a table
that the next boot rebuilds. Injecting code into the camera core is a different
class of change: a bad trampoline on a frame-rate code path faults inside the
camera core rather than returning a wrong number. The pack does exactly this
and works, so the risk is clearly manageable — but it is manageable because its
author verified displaced bytes, in-window branch targets and live registers
before running anything, and because it is RAM-only and a battery pull reverts
it.

The operator has one camera. **Nothing in this direction gets built or run
without the operator deciding to.** The next step is analysis only.

---

## Addendum (Claude): verifying codex's hook-point report

Codex's `HOOK_POINTS.md` landed. Its three load-bearing new claims were checked
against `av-cam.bin` here, not relayed. All three hold.

### `FUN_637b4920` is a `0x78`-stride row accessor, and it is vtable-dispatched

Decoded independently:

```
0x637b4920  ldr  r3,[r0,#4]     bound
0x637b4922  cmp  r1,r3          index vs bound
0x637b4924  bcs  0x637b4932     out of range -> fallback
0x637b4926  cbnz r2,0x637b4938  third arg set -> fallback
0x637b4928  ldr  r3,[r0,#0x14]  TABLE BASE, from the object
0x637b492a  movs r0,#0x78       STRIDE, inline
0x637b492c  mla  r0,r0,r1,r3    base + 0x78 * index
0x637b4930  bx   lr
```

`0x78` is `rt_t14`'s stride, written as an immediate in the code. Both fallback
paths resolve, by their `ldr [pc]` + `add pc` pairs, to the **same** address
`0x63e22e88`, and that record is **30 zero words** — a safe empty-row return of
the same shape. Codex's two vtable entries are real: `0x646bb260` and
`0x646bb3b0` both contain `0x637b4921`.

One point codex did not make, which strengthens its lead: the accessor sits
`0x1b60` (7,008 bytes) from the `rt_t14` installer at `0x637b2dc0` — the same
code region as the function that builds the table.

So the answer to "is anything on this path vtable-dispatched" is **yes, this
accessor is** — more positive than codex's own summary. Codex is still right
that it is not *proven* to serve the sensor path, because a `0x78`-stride table
need not be `rt_t14` and `rt_t14` may have several consumers.

### The test that would settle it, and why it came back empty

If the accessor serves `rt_t14`, some runtime object holds `0x64200000` at
`+0x14` and a bound at `+0x4`. I searched **every** `mem_*.bin` in all dump
folders for the word `0x64200000`:

```
total occurrences of 0x64200000 in all dumps: 0
```

Inconclusive for want of coverage, not for want of truth — the object simply is
not in a range we dump. In the image the only occurrence of `0x64200000` is the
GOT slot `0x64758200`, so the object's `+0x14` is filled at runtime from there.

This is the **second** independent reason to widen the dump ranges, after the
LIRO tail. Step 0 of `HOOK_PLAN.md` should now also hunt the accessor's object:
a dump that contains a word equal to `0x64200000` with 47 nearby would tie the
accessor to `rt_t14` and turn the two vtable slots into a confirmed hook point —
and a vtable slot is a far smaller surface than a trampoline.

### The constraint codex found that matters most

The LIRO tail at `0x64864000` is `0x10af6e0` from the accessor, **beyond Thumb
`B.W`'s ±`0x1000000` range** (verified). A plain wide branch cannot reach
injected code from there, so any trampoline would need an indirect jump
(`ldr pc,[pc,#imm]` plus a literal) rather than a direct branch. That is routine
but it costs more displaced bytes, which makes the vtable route more attractive
still.

### What Wave 57 does to this

Wave 57 landed while codex was running and takes pressure off its hardest
question. We now know the whole e19 row, `w27` included, is copied verbatim to
`sgc1_param +0x30`, so "does `w27` reach the drive block" no longer needs a
logging hook. Codex's §3 is right that logging the bulk copy would observe a
prepared source block rather than prove it came from `w27` — but Wave 57 proves
the provenance by byte-identity across 21 dumps and 47 candidate rows instead.

What a hook is still wanted for is the harder pair: surviving the installer's
boot rebuild, and not needing a mode cycle to latch.

### Addendum 2: codex's final revision, verified

Codex finished after 51 minutes and revised §2. It now assesses three windows
and disqualifies two. Every byte and arithmetic claim was checked here, and all
of them hold:

| window | bytes | verdict |
|---|---|---|
| accessor entry `[0x637b4920,0x637b4924)` | `43 68 99 42` | **disqualified** |
| writer prologue `[0x638e4814,0x638e4818)` | `38 b5 0d 46` | **disqualified** |
| writer copy-call `[0x638e482e,0x638e4832)` | `ee f1 14 e9` | the only survivor |

- The accessor entry falls to the in-window-target rule by its **own** vtable
  pointers: `0x646bb260` and `0x646bb3b0` hold `0x637b4921`, which is inside the
  window. That is not a contradiction of Addendum 1 — it is the other side of
  it. A vtable-dispatched function is hooked by redirecting the *pointer*, never
  by patching the entry bytes, and the very references that make the slot a
  clean hook are what disqualify the bytes.
- The writer prologue falls to a direct caller. I decoded the `BL` at
  `0x6394f44c` (`95 f7 e2 f9`) independently: it targets `0x638e4814` exactly,
  the first byte of the window.
- The copy-call survives. I decoded `ee f1 14 e9` independently as
  `blx 0x63ad2a58`, matching codex. At that point `r0` is `sgc1_param`
  (`0x64326dc4`), `r1` the source block, `r2` `0x144`.

Two arithmetic checks, both confirmed: the LIRO code address is `0x00f7f7d2`
from the copy-call window — **inside** Thumb `B.W`'s ±`0x1000000` — and
`0x10af6e0` from the accessor, outside it. So the one surviving window is also
the one a direct wide branch can actually reach.

Codex's sharpest point is one it would have been easy to miss: a trampoline here
**must reissue the `BLX` to its original target rather than copy the four bytes
to a new address**, because `BLX` with an immediate is PC-relative and would
branch somewhere else from the injected code. That is the classic displaced-
instruction bug and it caught it unprompted.

**Where this leaves us.** The copy-call site observes the block on its way into
`sgc1_param`. Wave 57 already proved that block's `+0x30` *is* e19's row, by
byte-identity across 21 dumps, so a logging hook there would confirm the
transfer we have already established rather than reveal the consumer. Codex says
as much itself. It is therefore a sound hook point for a different question than
the one that motivated it, and not worth the risk yet.

Both open blockers are now the same shape: **we lack dump coverage**, of the
LIRO tail and of the accessor's object. Neither needs a hook, and both are
answered by a read-only dump. Step 0 of `HOOK_PLAN.md` is the whole critical
path.
