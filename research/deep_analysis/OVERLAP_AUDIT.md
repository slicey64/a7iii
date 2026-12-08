# Overlap audit: are we repeating anyone's work?

Checked 2026-12-08, at the operator's request. Short answer: **almost none of
our work is duplicated**, but there is one place where we are *not* doing
something cheap that someone else has already built — see §5.

## 1. The correction that matters most: `slicey64` is us

bionz-x-research's `E0825` doc sources its camera-side evidence to "the external
fork `slicey64/a7iii` ... on the owner's own camera". Our own `origin` is
`https://github.com/slicey64/a7iii-deep-analysis.git`, and our local history
contains the exact `Wave 23` / `Wave 24` commits that appear in `slicey64/a7iii`.

**So that "external fork" is this operator.** Their camera-log bullet —
`VTOTAL` invariant at 3734 across stock / `test14` / `size_rows` 3468, the
`misfire?:Resource61` and `Last frame is not started` lines, the 4-byte window
patch shifting the frame ~9% — is **our own data, cited back to us**. It is not
independent corroboration, and earlier notes in this project that treated it as
external were wrong to.

The split to keep straight:

| bionz-x material | independent of us? |
|---|---|
| static firmware analysis (timing record, 72 MHz clock, descriptor, `rt_t18` semantics, receiver V-total sites) | **yes** — their own disassembly, and we verified all of it against `av-cam.bin` ourselves |
| camera observations in `E0825` | **no** — the operator's own logs |

Their static work stands. It is also the part we actually used.

## 2. bionz-x never found `rt_t14`

Searching their entire `docs/avcam-map-a7m3/` data set — `avcam_progress.json`,
`denominators.json`, both `leaf-dag-functions-*.jsonl`, `replayed-functions.jsonl`,
the shards and the 108 KB sensor-windows doc:

| address | hits |
|---|---|
| `0x64200000` (`rt_t14`) | **0** |
| `0x637b4920` (row accessor) | 0 |
| `0x646bb260` (vtable word) | 0 |
| `0x6481b300` / `0x64864000` (LIRO tail) | 0 |
| `0x64725618` (colour vtable) | 0 |
| `0x638e482e` (copy-call) | 0 |
| `0x63e21120` (e19 timing record) | 4 |

The only overlap is the timing source record, which we already reconciled. The
table our whole project rests on is absent from their work.

Their shard `S2B_sensor_readout.json` is titled "IMX284 sensor, readout timing
and P2S" — IMX284 is the A6400's sensor, not this body's IMX410, so the shard
skeleton carries A6400 domain titles. Its status is **`UNMAPPED`**, and its open
questions still include *"What are the 19 mode descriptors (size, bit depth,
frame timing), and where are they stored?"* We answered that: 47 modes in
`rt_t14`, built from `0x63e20f58 + n*0x18` and `0x63e21840 + n*0x4c`.

Their repo states its own position plainly: *"the denominators are measured, the
numerators are not."* Overall maturity 64.4%, "infrastructure complete, evidence
pending". It is breadth-first mapping; ours is depth-first on sensor timing.

## 3. Nothing in their function databases to mine

Of nine functions on our path (`0x637b2dc0`, `0x638e4814`, `0x63ced824`,
`0x6394f350`, `0x6394fc24`, `0x63936584`, `0x635ca230`, `0x63b652d0`,
`0x63b74f28`), exactly **one** appears, once. The records are inventory rows —
`{va, size, domain, kind, state, detail}` — with no decompilation, no call
graph, nothing that shortcuts the consumer hunt.

## 4. Sister repos

`ivica00` has no other relevant repository (the rest are a PS5 tool, a personal
site and a Stable Diffusion fork). The genuine sister projects are the ones the
operator's film-sim pack credits:

- `ArcaneLantern/a7iii-open-gate-test` — our upstream; see §5
- `voxivoid/recipe-lab-sony-pmca` (GPL-3.0) — Recipe Lab
- `nolan2628/ZVE10-Plugin` (GPL-3.0) — the colour-pipeline hook the pack ports
- `ma1co/Sony-PMCA-RE` (MIT) — the USB library

## 5. The real finding: upstream has six ready open-gate tests and wants a tester

`ArcaneLantern/a7iii-open-gate-test` is at **Kit 2 v17** (last commit
2026-12-07, "Tests 22 through 27"). `K2_TEST.md` describes a 2x3 matrix:

| | squeezed into 3840x2160 | recorded 3456x2304 | recorded 3840x2560 |
|---|---|---|---|
| 1.185x crop (full 16:9 height, sides cut to 3:2) | test 22 | test 23 | test 26 |
| full frame (whole sensor height) | test 24 | test 25 | test 27 |

`3456x2304` and `3840x2560` are both exactly 3:2. Upstream's own estimate:
"about 50% that test 22 shows a moving picture, 30% for test 24, and lower for
the new recorded sizes", and it asks testers to report back, counting a frozen
picture, black screen, recording error or restart as a result.

**This is a direct route to the goal, already built, and the operator is exactly
the tester it needs.** Our own levels are diagnostic by design — level 74 asks
whether one field is live — and are several steps from a moving picture. Running
upstream's six tests is cheap, uses the kit lineage our helper derives from, and
either achieves open gate or produces decisive negative data we do not have.

Our `HANDOFF.md` §4 already recorded tests 22/24 as "a separate, direct
open-gate route". We recorded it and then did not run it. That is the one place
this audit found where effort is being spent on the slower path while a faster
one sits ready.

## 6. What this audit does not claim

It did not review upstream's test *code*, so it cannot say whether tests 22-27
set the readout line count (`w27` / `rt_t14` word 27) that Wave 57 showed
propagates to `sgc1_param +0x9c`. If they do not, a null from them would have
the same ambiguity Wave 55 had. Worth checking before or after running them,
but not a reason to delay: their results are informative either way.
