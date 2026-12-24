# Stage H — which height does the 4K24 encoder actually read: RAM or the ROM immediate?

**Analysis only. Read-only on the firmware. No camera, no service mode, no USB,
no sudo, no `--go`. Do not commit.** Extend your own scripts and add gates. Add
no `waveNN.py` and no `FINDINGS.md` section.

## The one question that picks the whole open-gate strategy

Wave 63 proved on hardware that `rt_t14` height is live to `sgc1_param` but does
NOT change the recording. Wave 64 found why: the 4K geometry is assigned by code
at `FUN` entry `0x639f44ec`, and at `0x639f456a` the height is a **hardcoded
immediate** `mov.w r3, #0x870` (2160) stored to `[r4, #2]`.

But Wave 64 also found that `0x639f44ec` is **not** a single immediate — it is a
three-way geometry dispatch, and it writes the result into a RAM struct. And two
RAM BSS fields (`0x6433a37a`, `0x6433a384`, both in `yc_mode_table`) hold 2160
live and did not track the `rt_t14` patch. So the strategic fork is open:

- **If the 4K24 encoder height comes from a RAM value a helper can reach**, open
  gate is another `/dev/mem` write, like every lever so far.
- **If it comes from the `0x870` immediate (or a register copy of it)**, open gate
  needs a ROM code patch — a different and harder class of change.

**This task resolves that fork. A firm answer either way is a complete success**;
a clean "ROM code patch, here is the exact site" is as valuable as a RAM address.

## Verified facts — do not re-derive

Re-checked against `av-cam.bin` (base `0x635c6000`, `PA = VA - 0x60000000`,
SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).

- **`FUN_0x639f44ec`** (prologue `push {r4-r8,sb,lr}` = `0xb5f0`) contains the
  geometry dispatch. The relevant block, disassembled and confirmed:
  ```
  0x639f4540  ldr   r3,[r6,#0x1c]      ; flag A
  0x639f4542  cbnz  r3, 0x639f4548
  0x639f4544  ldrh  r3,[r2,#2]         ; PATH 1: height from [r2+2], used as-is
  0x639f4546  b     0x639f456e
  0x639f4548  ldrh  r3,[r2,#2]         ; PATH 1b: [r2+2] doubled (lsls #1; uxth)
  0x639f454a  lsls  r3,r3,#1
  0x639f454c  uxth  r3,r3
  0x639f454e  b     0x639f456e
  0x639f4550  ldr   r3,[r6,#0x20]      ; mode selector
  0x639f4552  subs  r3,#6
  0x639f4554  cmp   r3,#3
  0x639f4556  bhi   0x639f4564         ; mode-6 NOT in {6,7,8,9} -> 4K path
  0x639f4558  mov.w r3,#0x780          ; PATH 2: 1920
  0x639f455c  strh  r3,[r4]
  0x639f455e  mov.w r3,#0x438          ; 1080
  0x639f4562  b     0x639f456e
  0x639f4564  mov.w r3,#0xf00          ; PATH 3: 3840
  0x639f4568  strh  r3,[r4]
  0x639f456a  mov.w r3,#0x870          ; PATH 3: 2160 immediate
  0x639f456e  strh  r3,[r4,#2]         ; height -> [r4+2] for all paths
  ```
  So height reaches `[r4+2]` from one of three sources: `[r2+2]` (data),
  `[r2+2]*2` (data), `0x438`=1080 (immediate), or `0x870`=2160 (immediate),
  selected by `[r6+0x1c]` (flag A) and `[r6+0x20]` (mode).
- **`0x6433a37a` and `0x6433a384`** have **zero** word-aligned references; they
  are reached by computed addressing into `yc_mode_table` (`0x6433a2ec`, whose
  base is loaded via GOT slot `0x64755058`). Both read 2160 in the stock and
  ve19ht dumps.
- The `avc_row4` / `create_ch` ROM heights are validators, not the emitted
  height (Wave 64: `create_ch row+0x1a` read three times, only compared to
  `open_param`).

## Questions, in priority order

1. **Which path does 4K24 take through `0x639f44ec`?** Resolve `[r6+0x1c]`
   (flag A) and `[r6+0x20]` (mode) for the 4K 24p record case. What object is
   `r6`, where are `+0x1c` and `+0x20` set, and what values do they hold for
   4K24? If flag A is nonzero for 4K24, the height is **data from `[r2+2]`**, not
   the immediate — trace `r2` and say what `[r2+2]` is and whether it is RAM. If
   flag A is zero and mode routes to PATH 3, the height is the `0x870` immediate.
   State the R15 control first: what distinguishes the paths.
2. **Where does `[r4]` flow, and is it the emitted encoder height?** Trace the
   struct `r4` forward from `0x639f456e`. Does the encoder/channel setup read its
   height from this struct, or re-derive it elsewhere? The emitted height is
   whatever the encoder reads last before output; find that read.
3. **Are `0x6433a37a`/`0x6433a384` the operative height, or a parallel copy?**
   Who reads these two `yc_mode_table` fields, and is that read on the 4K24
   output path? If one of them is what the encoder reads, it is a RAM-patchable
   clamp — give the consumer and confirm nothing rewrites it between a helper
   patch and the read. If they are only a validator or a different mode's copy,
   say so.
4. **Decide the fork.** Combining 1-3: is the 4K24 emitted height sourced from
   RAM (give the VA) or from the `0x870` immediate / a register (give the patch
   instruction)? If `[r2+2]` (PATH 1) is the source, trace it to its origin —
   that is potentially the same geometry that `rt_t14`/`sgc1_param` feeds, which
   would reopen the RAM route Wave 63 seemed to close.

## The honest stop

Static reachability is not execution. Do not promise open-gate. The deliverable
is **where the 4K24 emitted height is read from and whether that source is
RAM-writable**. If you cannot resolve `[r6+0x1c]`/`[r6+0x20]` for the 4K24 case
statically, say which path you could not rule out and what a camera dump of `r6`
would settle — a bounded "two paths remain, here is the one dump that decides"
is a valid result. Bound every negative by the index searched (anchored CFG
spans, object-offset model with `0x10000` cap, GOT xrefs) and what it cannot see
(computed dispatch, runtime callbacks).

## Output

`research/deep_analysis/HEIGHT_SOURCE_TRACE.md`, every claim tagged
`[Proven-from-firmware]`, `[Proven-from-camera]` (for the dump cross-checks) or
`[Inferred]` with its evidence, plus earned gates. End with a section titled
exactly `## Verdict on the 4K24 height source` giving one line of:

- `RAM — <VA>` — the emitted height is read from a RAM address a helper can write
- `ROM-IMMEDIATE — <instr VA>` — it is the `0x870` immediate or a register copy; code patch
- `DATA-PATH — <origin>` — it is `[r2+2]`, traced to a RAM origin (possibly the rt_t14 feed)
- `UNRESOLVED` — the 4K24 path could not be fixed statically; with the one dump that would

Run the FULL section-6 gate suite including `wave56`-`wave64` if present,
`trace_rt_t14_selector.py`, `hook_harness.py`, `wave40.py`, `wave45.py` and
`m3og.py --selftest`, and report every result. Do not commit.
