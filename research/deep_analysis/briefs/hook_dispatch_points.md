# Task: find a hookable dispatch point on the sensor timing path — analysis only

**Build nothing. Run nothing on the camera. Propose, do not implement.** The
output of this task is a document. The operator decides whether anything is
built afterward, because this direction injects code into the camera core
rather than writing a table, and that is a different class of risk.

## Why this task exists

`research/deep_analysis/HOOK_MECHANISM.md` records a verified fact: code
injection into the ILCE-7M3 4.04 camera core is already a working, shipping
capability. The operator's own film-sim pack maps camera-core RAM from Linux
through `/dev/mem` at `PA = VMA - 0x60000000`, writes ARM code into free LIRO
tail RAM around `0x64864000`, and redirects execution by overwriting vtable
pointers at `0x64725618` / `0x64725638`. We verified both vtables: 16 in-image
Thumb function pointers. It also uses a displaced-instruction trampoline on
`libObj.so` `EventManager::push`, documenting displaced bytes, live registers
and in-window branch targets.

This matters because your last two tasks both ended in "static evidence cannot
decide" — the staging-block filler, and now `rt_t14` w27's consumer. A hook can
**log its arguments at runtime**, which would settle those empirically.

## Verified facts — do not re-derive

- `rt_t14` `0x64200000`, 47 x `0x78`, BSS, rebuilt each boot by `0x637b2dc0`.
- e19 is the live timing row (Wave 56, camera-proven). Fields: w2 hmax `+0x08`,
  w3 vmax `+0x0c`, w12 width `+0x30`, w20 height `+0x50`, w26 `+0x68`,
  w27 readout lines `+0x6c`. Sources: timing `0x63e20f58 + n*0x18`, geometry
  `0x63e21840 + n*0x4c`.
- `sgc1_param` `0x64326dc4`, `+0x38` live H, `+0x3c` live V.
- Image spans `0x635c6000`..`0x6475e578`. GOT slot for `rt_t14` is
  `0x64758200`; hot PIC anchor `0x647538b4`.
- **Already searched, all zero results:** Thumb-pointer (`addr|1`) references
  anywhere in the image to `0x637b2dc0`, `0x63ced824`, `0x638e4814`,
  `0x635ca230`, `0x63b652d0`, `0x63b74f28`, `0x63ced8da`. None of our known
  timing functions is vtable-dispatched. Do not redo this search.
- The region `0x64700000`..image-end holds 5,536 in-image Thumb pointers in 107
  runs of >= 6. The core is heavily vtable-dispatched; our seven functions are
  just not among the entries.

## Questions, in priority order

1. **Is anything on the sensor-drive path vtable-dispatched?** Walk outward from
   the `rt_t14` consumers and from `sgc1_param`'s writers toward their callers,
   and check whether any caller is reached through a pointer in that
   `0x647xxxxx` table region. A single vtable entry upstream of the drive would
   be the cheapest and safest hook in the whole project.
2. **What is the best displaced-instruction trampoline site** on the function
   that reads e19's row, if no vtable exists? For each candidate report, in the
   style the film-sim trampoline documents itself: the exact displaced bytes,
   their disassembly, which registers are live, and — critically — **whether any
   branch anywhere in the image targets an address inside the displaced
   window**. A site with an in-window branch target is disqualified; say so.
3. **Where would a logging hook have to sit** to observe what the readout path
   reads from the e19 row, and which register or memory operand would carry
   w27's value at that point? This is the question whose answer retires the w27
   unknown, so treat it as the deliverable even if 1 and 2 come back empty.
4. Is there free camera-core RAM we can confirm independently of the pack's
   claim, and does the `0x6481b300`..`0x648c5ffc` LIRO tail look free in a
   stock dump under `windows/camera_private/`? Dumps there cover `rt_t14`,
   `sgc1_param` and friends; say plainly if the region is not dumped.

## Dead ends already gated — do not re-walk

- `rt_t18` `0x641fece8` / `rt_t40` `0x641ff674`: camera-confirmed non-causal.
- The four receiver V-total `add.w rX,rX,#0x1000` sites `0x63b65f48`,
  `0x63b65f5e`, `0x63b66126`, `0x63b6613c`: written as bias 320, no drive
  effect. Receiver side, not sensor side.
- `0x1296`/3734 as a VTOTAL: it is a line period in 1/256 us, not a line count.
- `avc_row4` `0x63e341ea`, `create_ch_23976` `0x63e38a92`: independent baked
  u16 3840x2160 that no `rt_t14` write reaches.

## Output

`research/deep_analysis/HOOK_POINTS.md`. Label every claim
[Proven-from-firmware] or [Inferred]. A clean "no vtable exists on this path"
is a valuable answer — say it plainly rather than straining for a candidate.
For every trampoline candidate, state what would make it unsafe, and do not
recommend one you have not checked for in-window branch targets. Run the §6
gate suite and report it, but add no gates and no wave file: there is no camera
result here.
