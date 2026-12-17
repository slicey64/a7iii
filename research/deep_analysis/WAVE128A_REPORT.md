# Wave 128a — Static audit of `FUN_6393018c` early exits, `FUN_638e62c0`, helper stack frames, and `FUN_63d44104` parents

**Scope:** Read-only static audit on `av-cam.bin` (`18,449,784 B`, base `0x635c6000`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). No `.mod` build, `MLV2.TAR` edit, Unicorn run, camera/service-mode/USB/`sudo`, or flash write occurred.

## Findings

1. **`FUN_6393018c` (`0x6393018c..0x639301c8`) has no other early exits before `0x639301c8`:**
   - Only `r4 > 0x2a` (`0x639301a6..0x639301a8: cmp r4, #0x2a; bhi 0x639301d8`) and `row[+5] == 0` (`0x639301b6..0x639301ba: ldrb r3, [r3, #5]; cmp r3, #0; beq.w 0x6393087e`) exit before calling `0x63d25a84 -> 0x63d40c14` and reaching `0x639301c8`.
   - Because Clip 1 (`Stock`, `20261216_164651`) held `row_14/15[+5] == 1` both mid-REC and at Probe OFF while logging `total_calls = 1` and `cnt_14/15 = 0/0`, Stock 4K24p REC did not invoke `FUN_638e62c0 -> FUN_6393018c` for `0x14`/`0x15`.

2. **`FUN_638e5fe8` table correction (`r0 = 1` is `0x646bc698`, not `0x646bd1d8`):**
   - Disassembly of `0x638e5fe8..0x638e6030`: `0x638e5fe8: movw r2, #0x1002`; `0x638e5ffa: subs r2, #1` sets `r2 = 0x1001` (not `1`).
   - Thus **`r0 = 0` and `r0 = 1` both take `0x638e5ffe: bne 0x638e6012`** and load GOT slot `*0x6475ccf0 = 0x646bc698` (where row `9` is `01/0x14`, status `1`). GOT slot `*0x6475b68c = 0x646bd1d8` (row `9 = 02/0x14`) is actually `r0 = 0x1001`.
   - Therefore `FUN_63d44104` (`FUN_63d44026(2)` followed by `FUN_63d44026(1)`) has **status `1` on row `9` in both passes**, emitting `0x15` in pass 1 (`table 2`) and `0x14` in pass 2 (`table 1 -> 0x646bc698`).

3. **`FUN_638e62c0` hook window & exhaustive 39-caller `r0`/`r1` census:**
   - Prologue `0x638e62c0`: `mod4 = 0`, single 4-byte Thumb-2 instruction `2d e9 f8 43` (LE `0x43f8e92d`, `push.w {r3, r4, r5, r6, r7, r8, sb, lr}`).
   - Full binary scan confirms **zero interior branch targets** in `0x638e62c1..0x638e62c3` and zero data/vtable pointers to `0x638e62c0`/`0x638e62c1`. `B.W` displacement from `0x638e62c4` to `0x64696020` is `+0x00dafd5c` (~13.69 MiB, within `±16 MiB`).
   - Across all `39` direct `BL`/`B.W` branches (`36` `BL` + `3` `B.W` at `0x63d430da`, `0x63d440e6`, `0x63d44162`):
     - `0x638e634e`: internal `r1 = 0..0x1b` loop entered only if `entry_r1 == 0x1d`; no direct caller passes `r1 = 0x1d`.
     - `0x6393fcxx` (6 calls): `r1 ∈ {0xc, 0xd, 0x1a}`; `0x639420ac`: `r1 = 3`; `0x6395884c` (18 calls): `r1 ∈ {0, 1, 2, 3, 5, 6, 0xd, 0xe, 0x10, 0x11, 0x12, 0x14, 0x15, 0x17}`; `0x63d42a06/12`: `r1 ∈ {0, 0xf}`; `0x63d430da`: `r1 = 0xe`; `0x63d44122` (3 calls): `r1 ∈ {8, 0xb, 0x19}`.
     - **`FUN_63d44026`** (7 calls at `0x63d44090, a0, b0, c0, ca, d6, e6`): `r1 ∈ {4, 7, 9, 0xa, 0x16, 0x18, 0x1b}` — **the sole caller passing `r1 = 9` (`0x63d440c0`)**.

4. **Verified helper stack frames & `0x27` (`row 0x18`) mask clarification:**
   - **`0x27` is gated on `(r1_mask & 8) != 0`, NOT incoming `r3 != 0`:** In `FUN_63d44026`, `0x63d4402e` saves incoming `r3` into `r6` for the `FUN_638e612c` checks (`0x63d44038..7c`), and then **`0x63d440a4: ands r6, r5, #8`** overwrites `r6` with `r1_mask & 8` before `0x63d440da: cbz r6, 0x63d440ea` emits `row 0x18` (`0x27`) at `0x63d440e6`. Thus any caller passing `r1_mask` with bit 3 set (all `-1` callers including `0x63949042`, `0x63d4284e`, `0x639437a6`, `0x63935dd6/de4`, `0x639401b8`) emits `0x27` even when `r3 == 0`.
   - Zero `sub sp` instructions exist in `FUN_63d44026` (`0x63d44026..0x63d440ea`), `FUN_63d44104` (`0x63d44104..0x63d44120`), or `FUN_638e62c0` (`0x638e62c0..0x638e6362`).
   - `FUN_63d44026` saves `{r4, r5, r6, r7, r8, lr}` (`0x18 B`): at `0x638e62c0` entry via `FUN_63d44026`'s `BL` sites (`0x63d44095..0x63d440db`, excluding tail `B.W 0x63d440e6`), **`[sp_entry + 0x14]`** holds `FUN_63d44026`'s saved `lr`.
   - `FUN_63d44104` saves `{r4, r5, r6, lr}` (`0x10 B`):
     - During `0x63d4410e` (`table 2`), `[sp_entry + 0x14] == 0x63d44113` and **`[sp_entry + 0x24]` (`0x18 + 0x0c`)** holds `FUN_63d44104`'s caller LR.
     - During `0x63d4411e` tail-call (`table 1 -> 0x646bc698`), `FUN_63d44104` has already popped its frame, so **`[sp_entry + 0x14]`** holds `FUN_63d44104`'s caller LR directly.
   - Internal recursion site `0x638e634e` (`lr == 0x638e6353`): `FUN_638e62c0` saved `{r3-r8, sb, lr}` (`0x20 B`), so **`[sp_entry + 0x1c]`** holds `FUN_638e62c0`'s saved `lr`. Zero data/GOT/vtable pointers reference `FUN_63d44026` or `FUN_63d44104`.

5. **Audit of `FUN_63d44104`'s seven direct call sites across six parent functions:**
   - `FUN_63941294` (`0x639412cc`: `r0=1, r1=1, r2=0, r3=0`): `bit 0` only; emits neither `0x14`, `0x15`, nor `0x27`.
   - `FUN_6394015c` (`0x639401b8`: `r0=1, r1=-1, r2=0, r3=0`): `table 2` gets `-1` (`0x15` + `0x27`), `table 1` gets `1` (`bit 0` only; cannot emit `0x14`).
   - `FUN_63935c38` (`0x6394f188`): calls `0x63935dd6` (`r0=1, r1=-1, r2=0, r3=0`) then `0x63935de4` (`r0=2, r1=-1, r2=0, r3=0`), gated by `FUN_639383b4()` (`ldrb` + clear flag), `[r4+8][+0x90]`, and `FUN_638e607c(1, 4)`.
   - `FUN_63942b08` (`GOT 0x647541dc`, `0x639437a6`: `r0=0xe, r1=-1, r2=0, r3=0` from `0x63942c1e`): gated by `FUN_638e44f0`, `0x63d42be8`, and `FUN_638e612c(1, 7/9/0xa) == 0`.
   - `FUN_63948fe8` (`GOT 0x64757190`, `0x63949042`: `r0=-1, r1=-1, r2=0, r3=0`) and `FUN_63d427fc` (`GOT 0x6475aec8`, `0x63d4284e`: `r0=-1, r1=-1, r2=0, r3=0`): both check `FUN_638e612c(1, 4/5/0xd) == 0` and `FUN_63d440ee(0,0,0) != 0` (`FUN_6395884c`).
   - None check geometry directly; Wave 128b hooking `0x638e62c0` is cleared to run next.
