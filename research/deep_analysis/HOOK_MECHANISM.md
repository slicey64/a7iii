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
