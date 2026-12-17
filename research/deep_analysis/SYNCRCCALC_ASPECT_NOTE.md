# `SyncRCCalc` aspect selector `0x635d642e` — verified lever, bookmarked for after Wall B1

Recorded 2026-12-15. Kept in its own file because `WALL_B_TRACE.md` was being
appended to by a running wave. **Not useful for the Wall B1 stall today; it is
on the horizontal path.** Bookmarked because it becomes relevant the moment
Wall B1 or Wall C flows.

## The site

```text
0x635d642a  cmp r3,#6
0x635d642c  bhi -> 0x635d643a              (index > 6 escapes)
0x635d642e  e8df f003  = TBB [pc, r3]      (byte table, 7 cases)

byte table at 0x635d6432, target = 0x635d6432 + 2*value:
  tbb[0] = 0x14 -> 0x635d645a      tbb[1] = 0x1b -> 0x635d6468
  tbb[2] = 0x0e -> 0x635d644e      tbb[3] = 0x24    tbb[4] = 0x2d
  tbb[5] = 0x33                    tbb[6] = 0x3c

case 0 (stock)   @ 0x635d645a:  movs r3,#1  movs r1,#0x10 (16)  str r3,[sp,#0x4c]  strh.w r1,[sp,#0x9c]
case 2 (3:2)     @ 0x635d644e:  movs r3,#2  movs r7,#3          str r3,[sp,#0x4c]  strh.w r7,[sp,#0x9c]
```

`tbb[0]` and `tbb[1]` share a halfword (`[0x14,0x1b]` = `0x1b14` LE), so the
one-byte edit is expressed as U16 `0x1B14 -> 0x1B0E`: it changes **only
`tbb[0]`**, `0x14 -> 0x0e`, redirecting **case 0 into case 2's handler** and
leaving `tbb[1]` intact. PA `0x035D6432`, VA `0x635D6432`, file offset
`0x10432`. Stock value verified against the pinned image
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.

## What it is

An **aspect selector**. `16` and `3` are ratio numerators: case 0 = 16:9,
case 2 = 3:2. Predicted width ratio at constant height:

```text
(16/9) / (3/2) = 32/27 = 1.185185...
```

Measured on camera by SIFT + RANSAC affine over 2 OFF/ON clip pairs
(XAVC S 4K 23.98p): **X scale 1.185, Y scale 1.000**, both pairs. Captured width
= `3840 * 27/32` = **3240**; `3240 / 2160 = 1.5` = 3:2. Constants and
measurement agree to four digits.

**So it crops ~16% of the horizontal field at unchanged line count** — the same
logical width as Sony's stock idx-6 `3240x2160` row. It is *not* open gate. The
third-party pack that shipped it claimed "desqueeze vertically by 1.185x", which
is backwards; `Y = 1.000` rules that out.

## Status

Verified in Unicorn against the real 4.04 image (only PA `0x035D6432` changes,
OFF restores byte for byte, fails closed on a non-stock value or `ORIL` header
mismatch) and on camera: every ON logs `r=w seen=00001b14 ok=1`, every OFF logs
`r=w seen=00001b0e ok=1`.

Note: the pack's shipped `OpenGate.mod` was broken — `flags=4` (RELOC) with an
empty `RLC1` trailer (`nlib=0, nrel=0`), which `reloc_apply()` in `core.c`
rejects on `nlib == 0`, producing repeated `scan_bad 444f4d53` (`'SMOD'` LE).
Fixed locally by clearing the RELOC flag and removing the empty trailer.

## Why it does nothing for Wall B1

It never touches line count, APL0 geometry, DMM unit `0x02d9`, the YC rows, or
the handle/open storm. Asking this selector for 3:2 does not yield more lines —
it takes away width, because height is bound downstream in exactly the layer
where the commit stall lives. **This confirms the horizontal and vertical walls
are independent.**

## Bookmarked uses — revisit once Wall B1 flows

1. **Wall B1 (`3456x2304` on mode `0x1f` `6000x3376`).** If stock `SyncRCCalc`
   case 0 (16:9) feeds a 16:9 sensor crop into a 3:2 `3456x2304` output buffer,
   the result would carry a `1.185x` anamorphic squeeze. Redirecting `tbb[0]` to
   case 2 (3:2) may cleanly restore square pixels.
2. **Wall C (`6000x4000` 3:2 readout).** If a full-height 3:2 readout is ever
   unlocked, stock case 0 (16:9) would likely crop it vertically back to 16:9
   unless this selector is switched to case 2.

## Also worth keeping

- **Second independent confirmation that single-byte `.text` patching works on
  FW 4.04**, by a different mechanism than Wave 116b's `mov` immediates — a TBB
  table entry — verified in Unicorn *and* on camera with a correct fail-closed
  lifecycle in both directions.
- **The TBB-retarget technique itself**: redirecting one switch case into
  another's handler is a one-byte, fail-closed, fully reversible lever needing no
  trampoline and no scratch window. It works only where a suitable stock case
  already exists to redirect into.

## Queued, low cost — after Wave 120

A Python scan of `TBB`/`TBH [pc, Rm]` sites in `0x635c6000..0x63a60000` whose
case handlers load height-like immediates (`0x870` = 2160, `0x21c` = 540, and
2304 / 576) — cheap insurance that no undiscovered height-validation switch sits
outside APL0 and feeds the `FUN_63776a44` storm. Deliberately deferred: Wave
120's handle-sink and object-layout results should sharpen which constants are
worth scanning for. **Not a substitute for Wave 120.**

Deferred separately: the mode word at `[sp,#0x4c]` (`1` for case 0, `2` for case
2) is most likely the aspect enum paired with the ratio numerator at
`[sp,#0x9c]`, not a line-count selector.
