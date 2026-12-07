# `rt_t14` row selector trace

**Evidence labels:** Every finding below is marked **Proven-from-firmware** or **Inferred**. REA evidence IDs refer to the read-only Ghidra session on `av-cam.bin` (SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).

## Result

- **[Proven-from-firmware]** The boot installer at `0x637b2dc0` builds 47 `0x78`-byte rows into the zero-filled BSS area at `0x64200000`. It combines a mode-ID list and parallel source records; it does not copy one ready-made 47-row `rt_t14` image table. Installer decompilation: `ev_064837a53c442db08a4708ff7ad4357824465a66c39811a7bd581ba5e74f2190`; base-constructor decompilation: `ev_ecb4719fbdae3036e93e96167430c1b677f86388fcf589db3e812697e78fc72a`.
- **[Proven-from-firmware]** The requested script gates pass: `selftest` is 14/14, and `report` identifies the holder and installer, then reports: “no site pairs a table reference with stride/mode-id maths.” The report also says no PIC site materializes the holder address. These are bounded static-pattern results, not a proof that no selector exists. Script: [trace_rt_t14_selector.py](./scripts/trace_rt_t14_selector.py).
- **[Inferred]** The selector remains unresolved. I cannot provide its address, callers, or the words its selected entry dereferences from the evidence recovered here. The construction trace below does establish where `w2`, `w3`, `w12`, and `w20` are placed in each built row.

## Installer, holder, and direct references

- **[Proven-from-firmware]** `0x637b2dc0` sets `r1` to `0x2f` (47), forms the mode-ID source with the PC-relative pair at `0x637b2de8`/`0x637b2dee`, and calls `FUN_637b4a2c`. The resulting ID-list base is `0x63e20978`. The image bytes at that base contain 47 32-bit IDs; the relevant zero-based positions are `19 → 7`, `25 → 77`, and `28 → 31`. Installer decompilation: `ev_064837a53c442db08a4708ff7ad4357824465a66c39811a7bd581ba5e74f2190`; ID-list bytes: `ev_4fecc00035ca1c3fcbe8f2ea2d0f86dea70899c5670a765aaf396e9d34394f60`.
- **[Proven-from-firmware]** The sole resolved direct reference to GOT slot `0x64758200` is the load at `0x637b2dec`. The installer computes the GOT anchor `0x647538b4`, adds offset `0x494c`, loads the slot value `0x64200000`, and passes that value as constructor argument 5. The base constructor stores argument 5 at object offset `+0x14`, which is the `rt_t14` pointer field. Direct xrefs: `ev_972a7bc2174ae477abbbaf720dc39db8f04c70f29cd41d1c1513fa3011411af6`; installer assembly/decompilation: `ev_064837a53c442db08a4708ff7ad4357824465a66c39811a7bd581ba5e74f2190`; constructor: `ev_ecb4719fbdae3036e93e96167430c1b677f86388fcf589db3e812697e78fc72a`.
- **[Proven-from-firmware]** `0x64758200` contains `0x64200000` and is the image's only occurrence of that address. The script's gates rule out a code literal materializing the holder, a literal-pool word equal to the holder, and a plain `[gp,#imm12]` access: the holder is `0x494c` beyond the hot GOT anchor, outside Thumb's 12-bit immediate range. The supplied report gate also rules out a nearby register-offset load using the image's lone `0x494c` word. Holder bytes: `ev_0237dbde212acd0c7b90883330e4ad1150a6a0642b3a87b07661eb01097d676a`; anchor/pool bytes: `ev_20a72560f9f280f387729be74201e4d0c62e4eb2149b76760e2217ed39c7a334`.
- **[Proven-from-firmware]** “One direct slot reference” does not mean “one table reader.” After the constructor stores the pointer at object `+0x14`, methods can reach it through the object. The on-the-fly decompilation at `0x637b4920` returns `index * 0x78 + *(object + 0x14)` after checking the count; its input `param_2` is already an index. It is a row accessor, not the mode-ID-to-index selector. Pseudocode: `ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97`.
- **[Inferred]** Ghidra's direct-reference inventory is complete for the resolved slot xref it reports, but unresolved indirect calls and pointer flow prevent treating that list as a complete inventory of functions that later read the table.

## What builds the rows

- **[Proven-from-firmware]** `FUN_637b5b14` forms the output row as `index * 0x78 + *(object + 0x14)`. It calls `FUN_63ced824` with that destination, a `0x4c` source record at `*(object + 0x34) + index * 0x4c`, the per-row pointer passed into the initializer, and other parallel records. Pseudocode: `ev_25584bc23634dac82df7ceb388b0b98550d60ef4df2055b2d399b23db137180d`.
- **[Proven-from-firmware]** The installer supplies the `0x4c` record base at `0x63e21840` (`DAT_637b2f8c` plus the PC value used at `0x637b2e16`). In `FUN_63ced824`, the output row receives `w0 = modeID`, `w2 = *param_3`, `w3 = param_3[1]`, `w12 = param_2[7]`, and `w20 = param_2[15]`. Here `param_2` is the `0x4c` record; `param_3` is the per-row pointer supplied by the caller. Pseudocode: `ev_1803f6091e710ae7d477d35a94bf74c7b97fc8d60f08db00b41490f82bad6f66`.
- **[Proven-from-firmware]** The caller-side loop at `0x63ced952` iterates the row index, advances its per-row pointer by `0x18` each iteration, and passes that pointer and the same index through a virtual call. The concrete base selected for that `0x18` input is chosen through the outer object's fields and was not resolved to one absolute source address in this trace. Loop pseudocode: `ev_9f1758f6ed7f0f46ee28fd8d25b35ea0d81c9c330812b3c00956edf7227c72a`.
- **[Proven-from-firmware]** The constructor also supplies other parallel records, including a `0x24`-stride source at `0x63e22724` and a `0x20`-stride source at `0x63e20398`. The row initializer passes these to other helpers while filling related tables; `FUN_63ced824` also uses the first byte of the `0x24` record for its final halfword. This is further evidence that the row is assembled from parallel data, not copied from one source block. Installer and row-builder evidence: `ev_064837a53c442db08a4708ff7ad4357824465a66c39811a7bd581ba5e74f2190`, `ev_25584bc23634dac82df7ceb388b0b98550d60ef4df2055b2d399b23db137180d`, `ev_1803f6091e710ae7d477d35a94bf74c7b97fc8d60f08db00b41490f82bad6f66`.

| **[Proven-from-firmware] `rt_t14` row** | **[Proven-from-firmware] `0x4c` source record at `0x63e21840`** | **[Proven-from-firmware] copied geometry words** |
|---|---:|---:|
| e19 / zero-based index 19 (mode ID 7) | `0x63e21de4` | `w12 = 2000` at `+0x1c`; `w20 = 1124` at `+0x3c` |
| e25 / zero-based index 25 (mode ID 77) | `0x63e21fac` | `w12 = 3840` at `+0x1c`; `w20 = 2160` at `+0x3c` |
| e28 / zero-based index 28 (mode ID 31) | `0x63e22090` | `w12 = 6000` at `+0x1c`; `w20 = 3376` at `+0x3c` |

- **[Proven-from-firmware]** These values come from the image records themselves: e19 bytes `ev_f23a15bf193d893a08b4f4b74865fe4598d177c64de7bebdb76aa5887126b934`, e25 bytes `ev_0c5350a997f257623c74be10d726378c220a10ab095aa1cc7bf00ea251290b03`, and e28 bytes `ev_6e78e71386cfefff7512ebdac4e014d1a566612bd944fb8229bfd71b04d883e6`. “eN” is the row-index notation used by the handoff; the firmware ID list confirms the IDs at those indices.

## Same-row geometry/timing and H/HMAX

- **[Proven-from-firmware]** At build time, `w2/H` and `w3/V` are copied from adjacent words of the same per-row `param_3` pointer. `w12/width` and `w20/height` are copied from the `0x4c` source record at the same row index. The output address for all four is the same `index * 0x78` `rt_t14` row. Therefore the builder stores geometry and timing in the same output row, even though it obtains them from different parallel inputs.
- **[Inferred]** This makes Wave 55's e25-height negative result consistent with a row mismatch: if the active path uses e19 for timing and reads geometry from that same built row, changing e25's `w20` cannot change e19's geometry. The selector and its downstream field loads remain untraced, so this does not prove that e19 is the row used for geometry at runtime.
- **[Proven-from-firmware]** At construction, `w2/H` follows the same copy path and source pointer as `w3/V`; the row builder stores them consecutively at byte offsets `+0x08` and `+0x0c`. **[Inferred]** Whether the later hardware consumer uses both on the same path is unresolved because that consumer was not identified. The 24p H/HMAX requirement (455 → 384) is therefore not statically answered here.

## Selector search: negative result and limits

- **[Proven-from-firmware]** The scanner's bounded search found no site pairing a table reference with `0x78`-stride/index math or the mode-ID comparisons. The decompiled `0x637b4920` accessor accepts an index and scales it by `0x78`, but does not derive that index from a mode ID.
- **[Proven-from-firmware]** Defined procedures with both `cmp #77` and `cmp #31` patterns were inspected at `0x637872c4`, `0x639345d8`, `0x63966bd4`, `0x6397dff0`, `0x63bd17ac`, and `0x63ce01ac`; none of the inspected decompilations established the required mode-ID-to-`rt_t14`-index conversion with a 120-byte row access. `0x637872c4` contains a mode decision tree but returns mode-specific pointers without the row scale. The scan does not exclude a data-driven selector, an indirect flow, or a selector that does not compare those IDs as immediates.
- **[Inferred]** The best next static evidence is a resolved path from the object field holding `0x64200000` through its vtable/accessor to the consumer that chooses the row. That consumer must show its mode-ID-to-index conversion, its callers, and loads from row offsets `+0x0c` (`w3`), `+0x30` (`w12`), and `+0x50` (`w20`). To settle H/HMAX, trace the load from `+0x08` (`w2`) through the same caller/consumer path.

## Disproved leads and unresolved items

- **[Proven-from-firmware]** Do not retry the ruled-out addressing theories: no PIC site materializes `0x64758200`; no literal-pool word equals `0x64758200`; the lone image word equal to `0x494c` has no nearby register-offset `ldr`; and the slot is too far from the anchor for a plain Thumb `ldr [gp,#imm12]`. These are the script/context gates, not a selector result.
- **[Proven-from-firmware]** The known `0x78` accessor is not the selector: it uses an already supplied row index and returns that row's address.
- **[Inferred]** Still unknown: the runtime mode-ID-to-row selector and its callers; whether the downstream consumer reads geometry and timing from the same selected row; which input object supplies the `0x18` timing/context rows; and whether the live H/HMAX word reaches the same hardware path as V.


---

## Addendum (Claude, same day): the three source tables, located and gated

Codex left the build-time inputs partly unresolved -- "the concrete base
selected for that `0x18` input was not resolved to one absolute source
address". It is resolved now. All three are gated in
`scripts/trace_rt_t14_selector.py` (23/23), and `sources` prints the census.

| source | address | stride | fields |
|---|---|---|---|
| mode ids | `0x63e20978` | `0x04` | `w0` |
| **timing** | `0x63e20f58` | `0x18` | `w2`/H at `+0x00`, `w3`/V at `+0x04` |
| geometry | `0x63e21840` | `0x4c` | `w12`/W at `+0x1c`, `w20`/Ht at `+0x3c` |

The timing address is **unique**: it is the only stride-`0x18` base in the whole
image reproducing all five known (H,V) pairs (gate). All three tables live in
the image, not BSS, so the installer regenerates `rt_t14` from them at **every
boot**.

### Three findings that change the plan

1. **V headroom is already answered by stock firmware.** Open question 3 asked
   how far V can go. Stock rows 30-34 run **V=4500** and rows 35-39 run V=3260.
   A 3840x2560 frame needs V ~= 3911. So the needed V is well inside the range
   the firmware itself drives, and the 3620 ceiling tested on camera was never
   near the edge.
2. **Stock firmware already carries 3:2 geometry, including full sensor.**
   Rows 41-43 hold **6000x4000** and rows 44-46 hold 3936x2624, both exactly
   3:2, but with V=1 (no video timing -- these are stills). More useful: **row
   16, mode id 68, is 2000x1332 (3:2) with real video timing** H420 x V2860 =
   29.97 fps. Rows 17 and 29 are also 3:2 at video rates. Open gate therefore
   does not need a geometry this firmware has never described.
3. **H is a real, varied field** -- stock values include 420, 440, 455, 525,
   637, 800, 960, 1120, 1300. It has never been written or tested on camera.
   This matters because holding 23.976 at open-gate height needs H to fall.

### The clean arithmetic worth testing

Row 16 already pairs 3:2 geometry with video timing at 29.97. To put it at
23.976 the frame budget must be 1,501,500 clocks (e25's budget), and

        H 420 x V 3575 = 1,501,500 = exactly 23.976 fps   (gated)

is an exact integer solution, changing one V word from 2860 to 3575. That is a
far smaller change than growing e25's height against the six downstream
`3840 x 2160` assertions.

**Caveat, stated plainly.** None of this is a camera result. Whether patching a
source word persists across a restart is **untested**: Wave 47 showed the camera
resumes a saved RAM image and `.bss` writes survive, but these source tables are
in image data, not `.bss`. If they do survive, patching a source is strictly
better than patching `rt_t14`, because the installer rebuilds from source every
boot -- that would retire the handoff's worst pitfall. If they are restored from
flash on resume, patching the source is no more durable than patching the table.
The selector is still unidentified, so which row the 4K24 path actually uses
remains the open question; nothing here changes that.

---

## Addendum 2 (Claude): cross-read with bionz-x-research, and a field we had missed

The local clone at `~/bionz-x-research` analyses **the same image** — its pinned
SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`
equals ours — and uses the same load base `0x635C6000`. So its addresses are
directly comparable. Everything below was verified against our own firmware and
dumps; five new gates in `scripts/trace_rt_t14_selector.py` (33/33) hold it.

### It independently found the timing table, and independently fingered row 19

Its `SENSOR_WINDOWS_AND_EE_RATE_404.md` §6 documents a "Mode timing A" record at
**`0x63e20f58 + n * 0x18`** with `u32 hmax, u32 vmax` — the table this project
located today by stride search. Two methods, same address. It also singles out
**mode 19 at `0x63e21120`, H455/V3300**, as the mode in the open-gate freeze log
`DrvSgc0Start … H455,V3300`. Wave 56 proved e19 live on the camera. Converging.

### `rt_t14` has a readout line count, and we had never written it

The record carries two more fields than the installer trace recovered, and the
builder copies both into `rt_t14`, verified for **46 of 47 rows** (row 27 is the
H1/V1 sentinel, where the builder writes 1 instead of 0):

```
timing +0x0c -> rt_t14 w26     (e19 = 910)
timing +0x10 -> rt_t14 w27     (e19 = 1154)   the per-mode READOUT LINE COUNT
```

`w27` is the field we have been missing. For the 2000- and 1920-wide rows it is
the geometry height plus a small blanking margin (e19 1154 vs 1124; e22 1120 vs
1080), and **row 30's `w27` is 4064 for its 4000-line window** — exactly the
figure bionz-x quotes when it says a taller readout "needs a larger VMAX".

**This gives Wave 55 a mechanism.** Level 64 raised e25's `w20` 2160 → 2560 and
left `w27` at 1109. If `w27` is the line count the readout actually uses, that
write moved an output-geometry number and left the readout untouched, which is
precisely the nothing that was observed.

Addresses for e19: `w27` at **`0x64200954`** in `rt_t14`, sourced from
**`0x63e21130`** in the timing record.

### Our `--vtbias` site is their receiver V-total

All four of their receiver-baseline sites decode in our image as
`add.w rX, rX, #0x1000` (gated):

```
0x63b65f48  0x63b65f5e  0x63b66126  0x63b6613c
```

The first is the range this kit dumps as `vtotal_bias`, and `--vtbias` writes
these immediates — which is why wave40 prints four values, `[320, 0, 0, 0]`.
So **Wave 48's "fourth null" was a receiver-side change**, and its failing to
move the drive's V is expected rather than disappointing. It is not a dead
lever; it is a lever on the other side of the link.

### Two corrections, one to them and one to us

**To them:** their `E0825` doc proposes "Path A", patching a VTOTAL generator
`FUN_63b74f28` whose `0x1296` literals yield `4758 − 0x400 = 3734`. We verified
the function prologue, all three `movw rX,#0x1296` encodings and the arithmetic.
But their own later §6 **retracts the premise**: 3734 is not a line count, it is
14.586 µs — the period of two lines at HMAX 525 in 1/256 µs — and the `0x1296`
match is "a numeric coincidence of value, not a data path". So there is **no
3734 VTOTAL ceiling**, and a V of 3911 is not blocked by one. Their documents
disagree across dates; §6 is the newer and the one with a run behind it.

**To us:** the sensor clock is **72 MHz** (Clock C at `0x63e4e79c` reads
`72, 72, 2173, 2350`, verified), and the descriptor at `0x63e22724 + n*0x24`
has `u8 +1 = 2`, two lines per stored unit. Mode 19 therefore runs
`455 × 3300 / 72 MHz` = **47.952 Hz, which is 2 × 23.976**. Our "pixel clock is
exactly 36.000 MHz" is that half-rate, and it has been giving the right video
frame rate for the right reason only by accident of the factor 2. The ratio
arithmetic every height plan rests on is unaffected.

### What this means for levels 72/73, before they are run

Level 72 writes e19's `w3` (V) and `w20` (geometry height) and **not `w27`**.
On this reading that repeats Wave 55's shape: the readout line count stays at
1154 while the geometry claims 1332. The level is still a valid liveness probe
for `w20`, but it is **not** a complete tall-window change, and a null from it
would not mean the height path is dead. A complete attempt needs three fields
together — `w3` 3300→3911, `w20` 1124→1332, `w27` 1154→~1362 — and `w27` has
never been written by any level.

**[Inferred, not proven.]** That `w27` is the line count the readout consumes is
inference from its values and from bionz-x's §6 reading, not from a traced data
path. It is also unknown whether a taller window needs agreeing changes in the
front-end window records their §1 documents. No camera result here.

### What we can give back

Their §6 closes with "whether the sensor registers and the receiver take VMAX
from this record or from `rt_t18` is not established." **Wave 50 and Wave 56
establish it.** Writing `rt_t18`/`rt_t40` row 25 moves nothing and the drive
moves without them; e19's V in `rt_t14` moves the drive one-for-one, e22 and e25
do not. The drive takes its timing from the `rt_t14` row built from this record,
and the row is 19.
