# 01 — Open gate

## Status
The kit's **data-patch** approach is blocked, and we know exactly why. But the block is a **software-computed
value**, not a hardware register — so there's a live code-patch lead (Path A below) that has a real chance.
Earlier I (wrongly) called this a hardware wall; it isn't proven to be one.

## The mechanism (why it freezes)
- The taller frame *does* arrive whole — a frozen clip is a complete frame, no noise at the bottom.
- The freeze is **timing**: the receiver expects a fixed number of lines per frame (VTOTAL). With the taller
  capture, the front end emits ~3826 lines but the receiver's VTOTAL is **3734**, so frame 1 never "completes"
  → the per-stage SGC "start" never arms frame 2 → `SetZpdPreOutParams` misfires.
- camlog signature: `misfire?:Resource61`, `imgSGC/ZpdPreSGC: Last frame is not started`,
  `DrvSgc0Start … H455,V3300`.

## What the kit proved [verified]
- `rt_t18` (`0x641fece8`) / `rt_t40` (`0x641ff674`) hold VTOTAL **3734** and it is **invariant** across stock,
  test14, and a size-row raise to 3468. The receiver never follows any capture-side patch.
- `3734`, `3376`, `358` appear as no code immediate; every ROM copy of picture-height 3376 is inside a block
  the kit already patches. There was no un-patched descriptor left for the receiver to read → dead end for
  capture-side patching.

## Path A — the VTOTAL generator (the live lead) [verified + decomp]
Re-framing: the reason capture patches don't move VTOTAL is that **VTOTAL is regenerated in software at
Movie-mode init**, from its own source — not copied from the capture tables.

Chain of evidence:
1. `rt_t18`/`rt_t40` are **zero at rest** in the image → built in RAM at mode-init. [verified]
2. `rt_t18` is an array of **52-byte (0x34) V-timing entries**, 10 of them; each holds VTOTAL `3734` (`0x0e96`)
   plus siblings `3478` (`0x0d96`) and `4758` (`0x1296`). [verified, from your dump]
3. That entry's byte signature **does not exist anywhere in the image** → it's computed/assembled at runtime,
   not a verbatim ROM copy. [verified]
4. **The generator is `FUN_63b74f28`.** [decomp] It selects **mode base constants** and writes ~20 timing
   fields into an entry at `r8`. In 24p/NTSC the chosen base is `0x1296` = **4758**, hard-literal at
   `0x63b7536c`, `0x63b7539c`, `0x63b75414` (the `0x14xx` family is the other TV system).
5. The arithmetic closes against the dump:
   - **VTOTAL 3734 = 4758 − 1024** (`0x1296 − 0x400`)
   - 3478 = 4758 − 1280
   So VTOTAL is a fixed delta off a **patchable ROM constant**. [verified arithmetic + decomp]

### Still open (the last mile — do this in Ghidra)
Decompile **`FUN_63b74f28`** at C level and pin:
- which exact field write (or the computed `sb` = input − 0x2000) is the VTOTAL the receiver gates on;
- whether the base enters as the literal `0x1296` (patch here) or as an argument from an upstream mode table
  (patch there).

### Two camera tests once the field is confirmed
1. **Blunt:** patch the base `0x1296` at `0x63b7536c` (+ siblings) to a larger value; the whole entry scales,
   VTOTAL grows, receiver should expect the taller frame.
2. **Surgical:** patch only the VTOTAL-feeding derivation once identified.
This is **ROM code** (`0x63b7xxxx`) → it persists through mode-init (unlike the RAM table), so the kit can
patch it and it sticks.

## Path B — attack the freeze from the receiver side (parallel option)
Instead of growing VTOTAL, make the receiver tolerate the longer frame: patch the SGC frame-start predicate
(`0x637a8928` / `0x637a8948`, the "is previous frame started" check) or the `SetZpdPreOutParams` resource-busy
check (`0x637a1e26`) so frame N+1 isn't armed early / the misfire doesn't trigger. Unexplored code patch,
complementary to what the author is doing with sensor-row trimming (kit test16/17).

## What already works (fallback result)
A 4-byte sensor-window patch (reglist `0x646f0320 +0x10aa/+0x10c2/+0x10da/+0x10f2`) repositions the 4K frame
~9% vertically — clean, normal color, reversible. Not open gate, but a real, shippable tweak.

---

## UPDATE 2026-11-28 — Path A hit a hard wall (code is not RAM-patchable here)

Built `test18`: a kit step that biases the receiver V-total baseline by +320 (patches the four
`add rX,rX,#0x1000` → `#0x1140` at `0x63b65f48/0x63b65f60/0x63b66126/0x63b6613e`). On-camera result,
read from the dumps:

- **Apply worked:** `block vtotal_bias va 0x63b65f48 … DONE: 4 bytes written, each read back` → state
  `TEST18`. The patch mechanism is sound.
- **But the code patch does not persist.** With the no-forced-restart flag held (confirmed: the dump still
  shows `GUARD 0x40`), the dump taken after recording shows the `vtotal_bias` block back to **STOCK** and
  `rt_t18` byte-identical to stock (VTOTAL still 3734). The recorded video was identical to stock.
- **Decisive comparison:** in the *same* apply, the **data** byte (guard flag `0x40`) persisted while the
  **code** bytes reverted. So executable code in `0x63b6xxxx` is restored by the camera (cached/protected
  execution copy; the service DMA path writes a shadow that is refreshed), independent of the restart flag.

**Conclusion:** VTOTAL is genuinely software-computed (`0x1000` baseline + geometry deltas, assembled in
`FUN_63b652d0`, deltas from `FUN_63b74f28`/`FUN_63b74e18`) — *not* a hardware-fixed value. But its only
levers are (a) that code (which this kit cannot persistently patch) and (b) runtime descriptors that are
themselves computed at mode-init (also not persistent). There is no persistent **data** seed for VTOTAL to
patch. Since the K2 kit can only make RAM **data** patches stick, **open gate is not achievable with this
toolkit.**

The one theoretical remaining path is a *permanent firmware patch* (reflash) of the `0x63b65f48` immediates
— a different, much riskier class of mod (brick risk, needs a flash write/verify path the kit doesn't have),
not a RAM patch. Out of scope here.
