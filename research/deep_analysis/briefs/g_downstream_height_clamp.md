# Stage G — the downstream height clamp: who asserts output height, and can it move?

**Analysis only. Read-only on the firmware. No camera, no service mode, no USB,
no sudo, no `--go`. Do not commit.** You may extend your own scripts
(`trace_rt_t14_selector.py`, `hook_harness.py`, `vdispatch.py`, `gotxref.py`) and
add gates. Add no `waveNN.py` and no `FINDINGS.md` section.

## Why this task exists

Wave 63 (`FINDINGS.md`, run today on the camera) is the pivot. Writing `rt_t14`
e19 height (w20 1124 -> 1332) and V (3300 -> 3911) **propagated all the way to
`sgc1_param`** (+0x3c = 3911, +0x80 = 1332, verified in the after-dump) — yet the
**recorded field of view did not change at all**: a tripod-locked stock/patched
clip pair cross-correlated to 0-row shift, 0.996, identical horizontal-edge rows.

So the sensor-timing side accepts the taller geometry, but something
**downstream clamps the output height**. `HEIGHT_LEVELS.md` and the `ve19ht`
level both name the suspects:

> **[Proven-from-firmware]** `avc_row4` height at `0x63e341ea` and
> `create_ch_23976` height at `0x63e38a92` are independent baked ROM constants,
> both u16 2160. The source geometry words in `rt_t14` are u32. These helper
> writes cannot change those assertions.

Wave 63 turned that "cannot" from inference into a hardware fact. **The open-gate
path now runs through these downstream assertions, not through `rt_t14`.** This
task finds out whether they can be defeated, and if so, how.

**A success is a clear verdict on patchability**, positive or negative: either a
RAM-resident value a future helper could rewrite (like the VTOTAL bias in
Wave 38), or a firm statement that output height is asserted only from ROM and
would need a code patch — with the exact site named. A clean negative is a full
success and redirects the whole effort.

## Verified facts — do not re-derive

All re-checked against `av-cam.bin` (base `0x635c6000`, `PA = VA - 0x60000000`,
SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).

- `avc_row4`: dump base `0x63e341e4`, the height u16 **2160** sits at `+0x6`
  (`0x63e341ea`), preceded by width **3840** at `+0x4`. Part of
  `config_start_param_avc` (`0x63e34054`).
- `create_ch_23976`: dump base `0x63e38a78`, height u16 **2160** at `+0x1a`
  (`0x63e38a92`), width 3840 at `+0x18`. Part of `create_ch`
  (`0x63e389d8`, 168 rows x `0x28`).
- Both heights are **independent baked ROM u16 constants**, confirmed 2160.
- **Neither table is reached by a direct pointer.** A full word-aligned scan of
  the image finds **zero** references to `0x63e341e4`, `0x63e341ea`,
  `0x63e38a78`, `0x63e38a92`, `0x63e389d8` or `0x63e34054`. `FINDINGS.md`
  records the same: `resolves` returns 0 pointer words and `slot` returns 0 GOT
  loads for both tables. So they are reached by **computed addressing**
  (table-base register + index x stride), which is what `vdispatch.py`'s
  anchored CFG scan is for — not raw word scans.
- Prior structural analysis of these tables is in `CONSUMER_TRACE.md`,
  `HEIGHT_LEVELS.md` and `W27_TRACE.md`. `create_ch` is matched by
  `action_open_command` (`0x639f45c4 -> 0x639f1e78`) against `open_param`
  (FINDINGS ~line 2998). Read these before starting; do not re-derive them.
- The proven staging chain (context, for reference): producer `FUN_63ced432`
  builds the block; writer `FUN_638e4814` publishes `0x144` bytes to `sgc1_param`
  `0x64326dc4`. That path carries the e19 geometry that Wave 63 showed is **not**
  what clamps output.

## Questions, in priority order

1. **Who reads each baked height to assert output geometry?** For `0x63e341ea`
   and `0x63e38a92`, find the code that loads the u16 2160 (as part of its row)
   and uses it as a height. State the R15 control first — what a positive looks
   like, e.g. "function F computes `base + idx*stride`, loads `+0x6` / `+0x1a`
   as a u16, and passes it as a frame/encoder height." Use the anchored CFG and
   GOT-xref channels and say which found each hit. Work from the table bases
   (`config_start_param_avc`, `create_ch`) and their known consumers, since the
   rows themselves have no direct refs.
2. **Is either height RAM-shadowed?** The decisive question. Does boot or mode
   setup **copy** these ROM rows into a RAM structure that a `/dev/mem` helper
   could later rewrite — the way VTOTAL has a RAM-resident additive override
   (Wave 38)? Trace each consumer back: does it read the u16 straight from the
   ROM table every time, or from a RAM copy? If RAM-shadowed, give the RAM VA and
   whether any dumped range already covers it. This determines whether open-gate
   height is reachable live at all.
3. **How many output-height assertions are there?** `HEIGHT_LEVELS.md` says
   "including baked ROM u16 heights" — "including" implies the set may be larger
   than these two. Enumerate every site that asserts a 2160 (or 1080) output
   height on the 4K24 path: these two rows, any encoder-config height, any
   create-channel height, any ROM u16 the output pipeline reads. A taller
   recording needs *all* of them moved; a map of the full set is the real
   deliverable.
4. **If pure ROM, what is the minimal lever?** For any assertion with no RAM
   shadow, name the single instruction that reads it and whether a RAM-resident
   intercept (a patched pointer, a redirected table base) could reach it without
   editing ROM — or conclude it needs a code patch, and give the patch site.

## The honest stop

Static reachability is not execution, and "a RAM shadow exists" is not "writing
it yields a taller file." Do not promise open-gate. The most this task can
establish is **where output height is asserted and whether each site is
reachable from RAM**. Bound every negative: name the index you searched
(anchored CFG spans, `vdispatch` object-offset model with its `0x10000` cap, GOT
xrefs) and the control flow it cannot see — computed branches, data-driven
dispatch, runtime-registered callbacks. If you cannot resolve a consumer, say so
plainly; an unresolved link is a result, not a gap to paper over.

## Output

`research/deep_analysis/HEIGHT_CLAMP_TRACE.md`, every claim tagged
`[Proven-from-firmware]` or `[Inferred]` with its evidence, plus any earned gates
in your scripts. End with a section titled exactly
`## Verdict on the output-height clamp` giving one line of:

- `RAM-PATCHABLE` — at least one height assertion reads a RAM shadow; with the VA
- `ROM-ONLY` — output height is asserted only from ROM; with the code site a
  patch would need
- `MIXED` — some assertions RAM-shadowed, some ROM; with the map
- `UNRESOLVED` — the consumers could not be statically resolved; with what was searched

Run the FULL section-6 gate suite including `wave56`-`wave63`,
`trace_rt_t14_selector.py`, `hook_harness.py`, `wave40.py`, `wave45.py` and
`m3og.py --selftest`, and report every result. Do not commit.
