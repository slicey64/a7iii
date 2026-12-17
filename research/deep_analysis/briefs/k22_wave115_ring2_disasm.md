# Wave 115 — Disassemble `0x63778d8c` and find the writers of `0x641f09a0..0x641f0a47`

Short read-only pass, target under 10 minutes. **No builds, no camera scripts, no
Ghidra headless, no whole-partition scans, no module or `MLV2.TAR` changes.**
Use `functions.json` CFG spans, `picmap.py`, `picxref.py`, `gotxref.py`,
`recscan.py` and a bounded Capstone pass.

Authorised by the external reviewer to settle one question before any `.text`
write. Two facts re-verified locally first, so do not re-derive them:

- **Stock port templates `0x63e08c7c` and `0x63e09058` both hold `0x00000200` at
  word 9 (`+0x24`)** in the pinned image — at stock 2160, where `sub_h = 540 =
  0x21c`. So `0x200` in this table family is a constant, **not** `sub_h`.
  Confirmed in live dumps too: the stock C0267 port rows and the patched C0266
  port rows both read `00000200 00000040 00000000 00028000` at `0x641ef754 +
  0x100`. The 29-target shrink does not touch that word.
- **The halfword at `0x641f099e` reads zero while the camera is flowing.** Stock
  C0267's `apl_bank_ext` dump (`0x641f0960`, `0x40` bytes) ends
  `0000077f 0000077f` at `0x641f0998`/`0x641f099c`. Track 1 called `0x641f099e`
  the ring-2 cursor; a cursor that is zero during normal 24 fps operation is
  evidence the base or offset in that description is wrong.

Wave 113's Track 1 recorded: *"`0x63778d8c` performs the analogous status check
on the second descriptor ring (`0x641f09a0 + 0x54*profile + 0x14*slot + 4`)
through `0x6396b2c8`; callback failure returns 0."* That description is what this
wave tests.

## Track 1 — disassemble `0x63778d8c` completely

1. **Exact addressing.** What base register, displacement and **load width**
   (`ldrb` / `ldrh` / `ldr`) does it use to read the thing Track 1 calls the
   status? Give the resolved addresses for profile 0 and profile 1, not a
   formula. If the base is not `0x641f09a0`, say what it actually is.
2. **Return values.** What does it return when the status reads **zero**, and
   what when non-zero? This is the decisive question: the state increment at
   `0x637777f8/fa` requires `r6 != 0`, so a zero-status path returning 0 would
   block setup, while returning 1 would not. Track 1 documented only the
   non-zero path. Give the exact instruction sequence for both exits.
3. **Cursor.** Which address does it actually use as the ring cursor, and at what
   width? Reconcile with `0x641f099e` reading zero during flowing stock.
4. **`0x6396b2c8`.** Confirm its command and token (Track A reported `Free`,
   command `0x0004`, token `0x55`) and whether any argument it receives is a
   geometry word rather than a handle/address/tick.

## Track 2 — every writer to `0x641f09a0..0x641f0a47`

1. Find each store into that range. For the word at `0x641f09a4` specifically:
   is it written from `sub_h` (the `0x63e052a0`/`0x63e056c8` family, or
   `0x63e4c228`/`0x63e4c2c0`), or copied from port-template word 9
   (`0x63e08c7c + 0x24` / `0x63e09058 + 0x24`), or from somewhere else?
2. Report the structure's real identity and element layout. The live dump reads,
   per profile block of `0x54` bytes: a header word `0x00000001`, then four
   `0x14`-byte groups of `{0x00000200, 0x00001e00, 0x00001e00, 0x00001e00,
   0x00001e00}`, with profile 1 at `+0x54`. Say what that structure is.
3. State whether anything in that range is derived from the recorded height at
   all.

## Report back

- A direct yes/no on whether `0x63778d8c` reads a `sub_h`-derived byte, and what
  it returns on zero status.
- The real ring-2 base/cursor addresses, so they can be added to
  `RouteFYuvProbe`'s read-only dump set in the next build.
- The identity of `0x641f09a0..0x641f0a47` and the provenance of its `0x200`.
- Explicit gaps. Do not report an address or a gate as confirmed unless you
  decoded it in this run; a bounded negative is a fine answer.
