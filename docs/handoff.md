# Handoff — A7 III internal 10-bit 4:2:2 (img-stage trace + `test19` patch)

_Last updated 2026-11-30. Camera: ILCE-7M3, firmware 4.04. ROM base `0x635C6000` (`av-cam.bin`)._

## TL;DR
The 8-bit video ceiling on the A7 III is **not** the sensor, the sensor→DFE link, or the
encoder. The sensor front end runs 14-bit and the encoder already knows a 4:2:2 10-bit class.
The cut to 8-bit happens **inside the ISP image stage (`dfe_img0`/`dfe_img1`)**, in a handful of
output-format register cells that are **hard-coded identically across every video mode**. Those
cells live in a **static ROM reg/val table that the K2 kit already patches as data** (so a patch
there persists). `test19` is a new kit step that flips exactly those cells to 10-bit so a camera
test can settle whether the ISP passes real 10-bit or pads 8-in-10. **Not yet applied to the
camera.**

---

## Goal
Internal 10-bit 4:2:2 recording on the A7 III, via persistent RAM-data patches only (no ROM
reflash). Open gate was separately ruled out (code-patch persistence wall — see `01-open-gate.md`).

## The trace (what the firmware shows)

**Pipeline order** (DFE descriptor arrays `0x646eeed4` NTSC / `0x646ef4ec` PAL):

```
sensor → rcv0/rcv1 → lnk0/lnk1 → img0/img1 → of0 → mux0 → encoder
```

**Stage-by-stage bit-depth signature** (stock 4K 24p capture, dump `M3K2_20261128T051608Z`,
movie `mode45 H455 V3300`):

| Stage | 14-bit clamp (`0x3ffe`/`0x3fff`/`0x3ffc`) | 8-bit marker |
|---|---|---|
| `rcv0`/`rcv1` (receiver) | present (regs `0x…1230–123c`, `1248–1254`) | none |
| `lnk0`/`lnk1` (link) | present (19–20 cells) | none |
| `img` **input** sub-block `0xfc0a14xx` | present (`0x3fff`/`0x3ffc`) | none |
| `img` **output** sub-block `0xfc0a1exx` | gone | **`0xff` + literal `8`s** |
| `of0` / `mux0` | ~none | none |

So 14-bit survives through the receiver, the link, **and the input side of the image stage**,
then drops inside `img` itself.

**The exact fields** (in `dfe_img0` @ `0x63e16a38`; `dfe_img1` @ `0x63e17ab4` mirrors them in the
`0xfc0a2xxx` bank):

| Register | Stock value | Reading |
|---|---|---|
| `0xfc0a1e68` | `0x000000ff` | 8-bit output clamp/mask |
| `0xfc0a1eac` | `0x00000008` | output depth (component, type `0x1ea8`=2) |
| `0xfc0a1eb4` | `0x00000008` | output depth (component, type `0x1eb0`=2) |
| `0xfc0a1d34` | `0x0000000a` | upstream sub-block already at **10** |

**Why these are the lever, not noise:** across **all six** img-bank config tables in the ROM, these
depth/format cells are **byte-identical** (`0xff`, `8`, `8`), while every geometry field
(widths/heights/strides) varies per mode. Invariant depth + varying geometry = a hard-coded output
format, sitting at exactly the stage where `0x3fff`→`0xff`.

**Encoder is not the limiter:** codec-class enum table @ `0x63ebfb97` contains `220_422_10BIT`
alongside `220_422_8BIT` / `145_422_8BIT`. The encoder subsystem knows 4:2:2 10-bit. Matches the
author's "10-bit accepted by the encoder."

**Table is patchable data:** ROM bytes at `0x63e16a38` are **identical** to the live RAM dump — it's
a static `(reg_u32, value_u32)` table, same region/kind the K2 kit already patches for open gate, so
a patch here is DATA and persists (unlike the open-gate VTOTAL code patch, which reverted).

### Honest limit
Firmware only *writes* these registers; the field semantics live in the ISP silicon, which isn't in
`av-cam.bin`. So "`0x1e68`/`0x1eac` = output bit depth" is strongly evidenced, not proven. The
camera test is the arbiter — expected outcomes below.

---

## `test19` — the patch

New K2 step that rewrites the img output-format cells to 10-bit, in **both** pipes.

**Cells changed (per pipe, block-relative byte offsets):**

| Block offset | Stock → patched | Register / meaning |
|---|---|---|
| `0x15d` | `00 → 03` | value word `0xfc0a1e68`: `0x0000_00ff` → `0x0000_03ff` (clamp 8→10-bit) |
| `0x1e4` | `08 → 0a` | `0xfc0a1eac`: depth 8 → 10 |
| `0x1f4` | `08 → 0a` | `0xfc0a1eb4`: depth 8 → 10 |

Applied to `dfe_img0` (`0x63e16a38`) and `dfe_img1` (`0x63e17ab4`) → **6 byte-cells total**. All three
offsets verified identical in both pipes against the real stock bytes.

Pairs with (apply together for the camera test): the **profile-row 10-bit patch** at the AVC table
`0x63e34054` → `122/2/1` (Profile High-4:2:2 / Chroma 4:2:2 / BitDepth 10) on the selected 4K row, so
the encoder is actually *asked* for 10-bit. (See `02-ten-bit.md`; the Antigravity `tenbit.so` is
mislabeled — do not reuse it.)

### Kit integration
- Patch model: each `struct block` carries per-step columns `poff[N]`/`npatch[N]` indexing the shared
  `PATCHES` pool; each pool entry is 3 bytes `[off_lo, off_hi, value]` = write one byte in the block.
  The write path writes only differing bytes, reads each back, auto-undoes on failure, and refuses to
  stack on another test.
- To add `test19`: widen the fixed `poff`/`npatch` arrays from `[18]`→`[19]` and bump `N_STEPS`
  (→19), then populate **index 18** only on `img0` and `img1` (3 cells each); every other block
  zero-fills safely. Append the 6 new 3-byte entries to the `PATCHES` pool and point the two new
  columns at them.
- Build: `zig cc` → 32-bit ARM, step selected by `-DLEVEL=19`. Re-pin the built `.so` SHA in the
  `STEPS` registry in `m3og.py` (the kit verifies the pin before sending).

### Build & verify (before any camera contact)
- Toolchain: zig 0.13.0, builds clean to 32-bit ARM.
- Verify the helper carries no FP/SIMD (stock helpers are integer-only) — confirmed 0 FP/SIMD
  instructions.
- Correctness, two ways, no hardware:
  1. Replicate the kit's `take_block` against the **ROM stock bytes** and confirm `test19` changes
     **exactly the 6 intended cells** and nothing else.
  2. Confirm the patched bytes (`03`/`0a`/`0a`) are actually baked into the built `.so`.
  - (The author's `emu_m3og.py` ARM emulator can run the `.so` end-to-end, but its seed JSON
    `modding/designs/og_m3_v2.json` is **not** in this working copy, so the two checks above stand in.)

---

## Camera test procedure
1. Apply `test19` + the `0x63e34054` profile-row patch to a 4K-capable row.
2. Record a few seconds of 4K.
3. `ffprobe` / `mediainfo` the clip.

**Expected outcomes (all informative):**
- **Real 10-bit 4:2:2** → the ISP passes >8-bit; goal reached.
- **8-in-10 padding** (bit depth 10, no real tonal gain) → ISP downconverts before output; the author
  expects this is possible.
- **Codec reject / ISP mismatch** → the cells aren't the output depth, or need a partner field.

**Reversibility:** all changes are RAM-data patches; a battery pull reverts everything. The kit's
write path also auto-undoes on any failed readback.

---

## Risks / unknowns
- BIONZ **X** (A7 III) vs BIONZ **XR** (a7siii/a7iv, where 10-bit works) — their success is not a
  guarantee here. Real possibility of a hard 8-bit video floor in the BIONZ X ISP.
- `0x1e68`/`0x1eac`/`0x1eb4` semantics unconfirmed (see Honest limit). A cheap pre-test that avoids
  hardware: dump a **different mode** (e.g. 1080p) and diff these cells — if they ever change, the
  field is mode-driven and the depth reading weakens; if they never move, the hard-coded reading holds.
- `0xfc0a1e08 = 0x303` (constant) is an unidentified format field near the depth cells — worth a look
  if the first test misbehaves.

## Key addresses
| What | VA |
|---|---|
| `dfe_img0` table (ISP img pipe 0) | `0x63e16a38` |
| `dfe_img1` table (ISP img pipe 1) | `0x63e17ab4` |
| img output clamp / depth regs | `0xfc0a1e68` (=`0xff`), `0xfc0a1eac`/`0xfc0a1eb4` (=`8`) |
| AVC profile table (row → `122/2/1`) | `0x63e34054` |
| codec-class enum (`220_422_10BIT`) | `0x63ebfb97` |
| DFE descriptor arrays (pipeline order) | `0x646eeed4` (NTSC) / `0x646ef4ec` (PAL) |
| encoder bit-depth strings | `input_image_bit_depth 0x63eb98f2`, `inputBitLength 0x63eb26eb`, `outputBitLength 0x63eb2737` |

## Where things live
- Firmware ROM (unpacked): `~/a7iii/fw_unpacked/.../nflasha3_unpacked/av-cam.bin` (not in the kit
  working copy).
- Kit + RE notes: `~/a7iii testing/` (kit under `windows/tools/camera_tests/K2_open_gate/`, notes in
  `docs/`).

---

## UPDATE 2026-11-28 (evening) — `test19` built, verified offline, installed in the kit. NOT run on the camera.

- **Level is 58, not 19.** Levels map 51..58 -> test12..test19 (`TEST_IDX = LEVEL - 40`). `-DLEVEL=19` does not compile.
- Changes: `m3og.c` (`poff/npatch[19]`, level 58, `TEST19` state, name), `m3og_design.h` (`N_STEPS 19`,
  `PATCHES[1215]` with one shared 3-triplet entry at pool 1206 = `5d 01 03 / e4 01 0a / f4 01 0a`, used by
  both `dfe_img0` and `dfe_img1` at index 18), `build_m3og.sh` (`58:test19`), `m3og.py` (pin, flag list,
  docs), `windows/open_gate_test19.cmd`. Originals kept as `*.pre_test19`.
- test19 also sets no-restart + front-end log (like tests 9-18).
- **dump and putback were re-pinned.** The old pinned dump/putback were built before test18 (stale vs the
  source). Old putback over test19 clears the flags, then stops NOT DONE and leaves the 6 cells patched.
  New pins: test19 `0fe2925d…0187`, dump `4e9044db…7474`, putback `510fb20f…833b`. test1-18 keep their pins.
- Toolchain proven identical: test18 rebuilds to its pinned SHA.
- Verified with `helper/verify_test19.py <av-cam.bin>` (the kit's emulator, model camera seeded from the
  design header, no JSON needed), both TV systems: exactly the 6 cells change (`0x1e68 0xff->0x3ff`,
  `0x1eac/0x1eb4 8->10`, both banks) + guard 0x40 + dfelog 0x0f; dump reads `READY (test 19 applied)`;
  re-run writes nothing; test12 refuses to stack; new putback restores every byte; write failures at
  runs 0/1/3/5 all fully undone; 0 FP/SIMD, no imports, sizes <= 65520.
- **Do not run `build_m3og.sh` inside the helper folder**: every .so gets a new SHA (the whole design is
  compiled in) and test1-18 would no longer match their pins.
- Still open: the AVC profile-row patch (`0x63e34054` -> `122/2/1`) is NOT in the kit. Which row the 4K
  recording selects is unknown. test19 alone shows whether the ISP change survives (no reject, picture
  OK), but the file stays 8-bit until the encoder is asked for 10.

### 2026-11-28 (later) — the selected AVC row is row 4
Both stock encscan runs (`Downloads/a7iii-open-gate-test-main 16/.../M3K2_20261128T014635Z_encscan`, `..T014932Z..`)
hold a live pointer `0x63e341e4` = AVC table `0x63e34054` + 4*100 at RAM `0x64134f80`. This was the only pointer
to an AVC or HEVC row in 567 captured windows. The same state block holds `0x0f00`/`0x0870` (3840x2160) and `90000`
(the 90 kHz timescale). Row 4: fmt 0x04 3840x2160, `+0x0c`=5 (shared only with row 5; rows 0-3 are 2/3),
`+0x14`=0x0b, GOP fields 12/24. Probably 4K 24p, 100 Mbps; row 5 = 24p at the other bitrate code. Field meanings
are inferred. The profile-row patch is therefore row 4 at `0x63e341e4`: `+0x25` 0x64->0x7a (122), `+0x27` 1->2,
`+0x28` 0->1. Level `+0x26` = 51 already covers 4K 24p High 4:2:2 at 100 Mbps, so no level bump is needed for 24p.
Note: the "dump a 1080p mode and diff the img cells" pre-test cannot work. The dump reads the static ROM table,
which reads the same in every mode. The live ISP registers (0xfc0a....) are not in any dump.

### 2026-11-28 (night) — `test20` built (full 10-bit test), verified offline. NOT run on the camera.
- `test20` = level 59 = test19's 6 img cells + AVC row 4 (`0x63e341e4`): `+0x25` 0x64->0x7a, `+0x27` 1->2,
  `+0x28` 0->1. New common block `avc_row4` (100 bytes, stock = ROM = live encscan window). `N_STEPS 20`,
  `N_COMMON 17`, `POOL_STEP 12373` (checked against the block lengths), `PATCHES[1224]`.
- Re-pinned: test19 `489e989d…1c81`, test20 `a74ede0d…5787`, dump `d40a4ece…46ae`, putback `fb725718…a3b`
  (the earlier test19-era putback would leave row 4 patched after test20). test1-18 pins unchanged.
- `helper/verify_10bit.py <av-cam.bin>`: all pass on both TV systems. Exact cells only, dump verdicts, idempotent,
  open-gate test refuses to stack, put-back restores every byte, every single-write failure fully undone,
  test20 over test19 adds only row 4, test19 over test20 refuses.
- Launchers: `windows/open_gate_test19.cmd`, `open_gate_test20.cmd`.
- Suggested camera order: dump -> test19 -> record 4K 24p -> ffprobe -> test20 -> record -> ffprobe -> putback.
  A restart or battery pull also undoes everything.

### 2026-11-28 (night) — camera results + test21 / test22
- **test19 on camera:** applied (dump `READY (test 19 applied)`), 4K 24p 100 Mbps records normally, picture clean.
  ffprobe: h264 3840x2160 yuv420p, 8-bit (expected, because the encoder row was untouched). The ISP tolerates the
  img output-format cells.
- **test20 on camera** (from stock, after a battery pull): applied, then **crashed the camera while recording**.
  Leading theory: row 4 asks the encoder for 4:2:2, but the ISP still outputs 4:2:0 (the img cells widen depth
  only). `0xfc0a1e08 = 0x303` near the depth cells is a chroma-format candidate.
- New: **test21** (level 60) = test19 + row 4 as High 10 (0x6e) / 4:2:0 / 10-bit: depth only, chroma matching the
  ISP. **test22** (level 61) = test20's 3 row-4 bytes alone, img stock: is the row alone the crash?
- Re-pinned test19-22, dump, putback (27 pins match; verify_10bit.py all pass). Note: the pinned open-gate
  builds (test1-18) predate the avc_row4 block, so they will go on top of test22. The new putback clears both.
- Order: dump -> test21 -> record -> ffprobe -> battery -> test22 -> record -> battery.

### 2026-11-28 (late) — test21 and test22 both crash: the crash is in the file writer (libmpr.so), not the ISP
- Camera: test21 (High 10, 4:2:0, plus img cells) and test22 (High 4:2:2 row alone, img stock) both applied
  cleanly and both crashed as recording started. After the restart, dumps `M3K2_20261129T014840Z_dump` and
  `..T014953Z_dump` contain the full exception report in klog (it survives the warm boot).
- Both crashes are identical: thread `im.elf(XAVCWriter)`, page translation fault at 0x4 (NULL+4 write),
  pc `0x07a2c86c` = **`/usr/lib/libmpr.so` file offset 0x5de86c** (stripped; the "isTakeContent" symbol in the
  report is just the nearest export). Regs r0=r1=r3=0.
- Faulting function `libmpr 0x5de848`: an initialiser called with this=NULL (`str r4,[r5,#4]`, then a memset of
  this+0x30 for 0x1a8 bytes). Caller `0x5d6970` passes member `[obj+0x84]` with no NULL check. It sits in
  `write/base/baseMovieWriterFilter.cpp` teardown (nearby strings `mp_driveMonitor->StopAccess()`,
  `ForceClearEtcInfo() Error`). So the writer most likely failed or aborted the stream first and crashed while
  cleaning up. The NULL is the symptom, not the cause.
- **Conclusions:** (1) the img cells are not the problem (test22 crashes without them; test19 alone records fine);
  (2) changing only the AVC row hands the writer a stream it was not set up for. libmpr has its own recording
  bit-depth path: `MprIf::SetRecVideoBitDepth(VBitdepthParam*)`, `FeaCore::SetRecVideoBitDepth`,
  `MprMonCtrl::CnvVideoBitDepth`, plus SPS-parsing fields `m_bit_depth_luma_minus8` / `m_chroma_format`. This
  matches the a7siii port, which also patched libmpr.so (+0x1150), not just the encoder table.
- Next RE targets: who calls `SetRecVideoBitDepth` and with what (av-cam/app -> MPR IPC); what libmpr checks
  between stream open and that teardown (look for an error log just before StopAccess); whether the writer
  validates the SPS bit depth/chroma against VBitdepthParam. libmpr.so is a code file in flash
  (nflasha15). Code patches did not persist on this kit (the VTOTAL lesson), so a fix needs a DATA lever: the
  VBitdepthParam value, or a table libmpr reads.

### 2026-11-28 (late night) — the author's kit 3 records 10-bit; the encoder really codes 10 bits
Kit 3 (`~/Downloads/a7iii_10bit_private`, private) patches, per frame rate (29.97p / 25p / 23.976p rows):
- **AVC start row** (+0x25..+0x2a, 6 bytes): stock `64 33 01 00 05 07` -> avc10 `6e 33 01 01 04 06`, avc422 `7a 33 02 01 04 06`.
  +0x29/+0x2a = the encoder's EBC storage modes (05/07 -> 04/06), which our test20-22 left stock.
- **create_ch row** (`0x63e389f4` / `0x63e38a1c` / `0x63e38a94`, 6 bytes): `00 01 01 03 05 07` -> `01 01 01 03 04 06` (avc10) /
  `01 02 01 03 04 06` (avc422). The channel-creation side, which our tests never touched: the most likely reason ours crashed in libmpr.
- codec10: patches the codec program (`/usr/codec/vcd_firmware.bin` page 0x119, span 0x130+0x7c, live at 0x81119130) so the
  encoder codes 10 bits while av-cam still asks for 8. hevc8: xavcs_stream_type `0x63689434` 0x1d -> 0x31.
- No crashes in any kit-3 dump. codec10 dump confirms `span codec10`.

Clips (4K 23.976p 100M, same scene), checked with the author's `tb1_clip.py check` (selftest PASS; VM copy with
`-vsync` instead of `-fps_mode` for ffmpeg 4.4, and a 4:2:2 frame-size fix), 8 slices a frame, 24 frames, 2 I frames:
| clip | test | stream | band10 | band8 | verdict |
|---|---|---|---|---|---|
| C0134 | stock | High 8-bit 4:2:0 | 21.96 | 1.37 | CODED 8-BIT (control) |
| C0135 | avc10 | High 10 4:2:0 | 1.19 | 19.09 | **CODED 10-BIT** |
| C0136 | avc422 | High 4:2:2 10-bit | 1.52 | 21.46 | **CODED 10-BIT** |
| C0137 | codec10 | High 10 4:2:0 | 1.30 | 11.20 | **CODED 10-BIT** |
So the A7 III encoder really codes 10 bits (author's gate 3 passed). Open: gate 4, whether the picture feeding it has >8
bits of real content. Our test19 (img output 8 -> 10 bit, records cleanly on its own) is the candidate lever: next test =
kit-3 avc10 + test19's 6 img cells together, compared against avc10 alone on a smooth gradient.

### 2026-11-28 (night) — test23 / test24 built (gate 4), verified offline. NOT run on the camera.
- **test23** (level 62) = kit 3's avc10 for 23.976p only: AVC row 4 +0x25..+0x2a -> `6e 33 01 01 04 06`, and a new block
  `create_ch_23976` (0x63e38a78, 40 bytes) +0x1c..+0x21 -> `01 01 01 03 04 06`. Seven bytes. Control.
- **test24** (level 63) = test23 + test19's six img cells. Thirteen bytes. The gate-4 test.
- In the emulator, after test23/24 both rows equal byte for byte the rows kit 3's dump read live from the camera after
  its avc10 (`a7iii_10bit_private/.../M3K3_20261129T030719Z_dump`). That run recorded real 10-bit (C0135).
- N_STEPS 24, N_COMMON 18, POOL_STEP 12413, PATCHES[1251]. Re-pinned test19-24, dump, putback (29 pins match).
  verify_10bit.py: all pass, both TV systems, with failure injection at every write.
- Run: battery pull -> test23 -> record 4K 24p 100M gradient -> battery pull -> test24 -> same shot -> battery pull.
  Compare the two clips: real >8-bit picture content shows as a smooth 10-bit histogram in flat gradients. A comb at
  every 4th code means 8-bit content padded to 10.

### 2026-11-29 — the encoder's input format, traced (gate 4)
- `0x639f12bc` (create_imola_enc_start_param): r5 = encoder state, r4 = request. InputFormat is stored at request +0x50
  (`0x639f13ba`) from state +0x7b0 compress / +0x7b4 chroma / +0x7ac depth: compress 0 -> chroma 1 ? 4+depth : 6;
  **compress 1 -> 3** (`0x639f1400`); compress 2 -> depth (0/1).
- `0x636898d0` (sfmc_enc_codec_video) fills that info from the YC pin: pin +0x2f compress -> info +0x18, pin +0x36 != 0 ->
  info +0x14 depth, info +0x1c = 0 (chroma, constant). The info sits at state +0x798.
- Encoder state is at **0x641347a0** (fixed: the AVC row pointer at +0x7e0 = 0x64134f80 in both stock encscan runs).
  Stock encscan values: +0x798 3840x2160, **+0x7ac depth 0, +0x7b0 compress 1, +0x7b4 chroma 0 -> InputFormat 3**. The
  encoder is told it reads a compressed 8-bit picture; format 3 does not even use the depth flag.
- Callers of the pin read: FUN_6368b7f4 (<- FUN_636b12e4, FUN_63c6458c), FUN_6368bda8 (<- FUN_636b17ac, FUN_636b199c).
  The writer of pin +0x36 (the YC producer) is not found yet.
- dump (re-pinned `917dde63…9af3`) now also reads `enc_state_yc` 0x64134f20 len 0x80. Write levels unchanged.
  Gate-4 test: stock record -> dump vs test24 record -> dump; compare +0x7ac / +0x7b0 (file offsets +0x2c / +0x30).

### 2026-11-29 01:50 — gate-4 read: test24 does NOT change the encoder's input
- Dumps `M3K2_20261129T064903Z_dump` (stock, after a 4K recording) and `..T065030Z_dump` (test24 applied, after a
  4K recording), `mem_enc_state_yc_0x64134f20.bin`: both read 3840x2160, **depth 0, compress 1, chroma 0 -> InputFormat
  3**, row pointer 0x63e341e4. The only difference is one buffer pointer at +0x7d0, so the state was refreshed by the
  new recording.
- So with test23/test24 (and kit 3's avc10/avc422/codec10, which do not touch this path) the encoder codes 10 bits
  from a picture it is told is compressed 8-bit. The 10-bit files so far carry 8-bit content. test19's img cells do
  not reach the YC pin's description.
- Next: find the writer of YC pin byte +0x36 (depth) / +0x2f (compress): callers of 0x636898d0 FUN_6368b7f4 /
  FUN_6368bda8 -> FUN_636b12e4, FUN_63c6458c, FUN_636b17ac, FUN_636b199c. That stage decides the movie surface format.

---

### 2026-11-30 — YC producer search: `strb.w` scan for the pin-descriptor writer

Gate 4's one open lever is the **writer of the YC pin description** (`0x636898d0` reads pin `+0x2f`
compress / `+0x36` depth; test19/test24 never move it, so the encoder is still told "compressed
8-bit" and the 10-bit files carry 8-bit content). Ran a Ghidra scan for `strb.w rX,[rY,#imm]` at the
container-relative offsets where the descriptor is assumed to sit at **`+0x74`** inside a parent
object, to find that writer.

**The decode (why these offsets).** Every scanned offset is a known pin field shifted by a constant
`+0x74`. Two independent fields agree on the same delta, so this is the descriptor block, not noise:

| scanned offset | = pin + | field |
|---|---|---|
| `0xa3` | `+0x2f` | **compress** |
| `0xaa` | `+0x36` | **depth** |
| `0xab` | `+0x37` | **chroma** (byte after depth; completes the compress/depth/chroma trio) |
| `0xb0` | `+0x3c` | format/geometry (unconfirmed) |
| `0xb2` | `+0x3e` | format/geometry (unconfirmed) |

`0xa3-0x2f == 0xaa-0x36 == 0x74`.

**Confirmation the decode is right:** `FUN_639f12bc` (the `create_imola_enc_start_param` already
known to copy compress/depth/chroma into the encoder request) appears in the scan writing `0xa3 x3`
and `0xb0 x2`. The known descriptor-copier landing exactly on these offsets validates the `+0x74`
reading.

**Prime producer candidates** — functions that write compress+depth (+chroma) into an object passed
by pointer (`r0`/`r4`), i.e. the right shape for "fills one live pin/surface":

| function | fields (offsets) | note |
|---|---|---|
| `FUN_63bc5298` | compress+depth+chroma+`0xb2` (via r0) | full descriptor into a passed object |
| `FUN_63d9f692` | compress+depth+chroma+`0xb2` (via r0) | same |
| `FUN_63dc9eaa` | compress+depth+chroma+`0xb2` (via r0) | same |
| `FUN_63dca95c` | compress+depth+chroma (via r0) | exact `0x2f/0x36/0x37` trio |
| `FUN_63cf5cb6` / `FUN_63bff7bc` / `FUN_637f96c4` | compress+depth+chroma (r0/r4) | same trio |
| `FUN_63d81e7e` | trio once + a 5x `0xb2` run | mixed; likely a struct copier/initializer |

**Static format templates (a possible persistent DATA lever).** Three functions write the full block
to **fixed global addresses** rather than a passed pointer — these look like static format templates
that a producer copies into the live pin:

- `FUN_63876f88` -> all 5 fields at `DAT_0x646809fa`
- `FUN_63967c44` -> `DAT_0x64358ae3`
- `FUN_637f96c4` -> `DAT_0x64213d6f`

If the producer copies its descriptor from one of these, the depth byte in that global is a
**persistent data patch** (the kind of lever libmpr/YC needs, vs. the code patches that revert). The
template bases minus `0x74` are `0x64680986` / `0x64358a6f` / `0x64213cfb` — check whether any is
referenced near the `0x636898d0` read path.

**Discarded as noise:** `FUN_63b9eae0` (writes `0xaa` ~40x with a `switchD_63b9eca8` default =
jump-table/unrolled fill); unnamed `[r1,#0xaa]`/`[r1,#0xab]` runs at `0x63ae0cxx` and
`0x63d915xx-0x63d91axx` (bytewise buffer fills); `FUN_63d1c878` (`0xab` x5), `FUN_639989fc` (`0xb0`
x8), `FUN_63bce2dc` (`0xb2` x4) = loops; `[sp,#0xb0]` at `0x6375302c`/`0x6390a3b2` = stack locals.

**Caveat (this is static inference, not byte-verified).** `av-cam.bin` was not reachable this session
(it lives at `~/a7iii/...`, outside this repo copy), so the `+0x74` embedding and the candidate list
were derived from the scan output only, not confirmed against the ROM bytes. The read site
dereferences a pin **pointer** at `+0x2f`/`+0x36`; these `0xa3`/`0xaa` writers only match if the
function fills a container and later hands `container+0x74` down as the pin.

**Next cut (needs `av-cam.bin` mounted):**
1. Take the top pointer candidate (`FUN_63bc5298` / `FUN_63d9f692` / `FUN_63dc9eaa`) and check whether
   the object it fills is later passed to `0x636898d0`, or stored where the encoder state reads the pin.
2. Complementary scan: `strb [r,#0x2f]` / `[r,#0x36]` (a producer writing the pin directly), filtered
   to the sfmc/YC neighborhood (~`0x63689xxx`) to cut the noise those tiny offsets generate.
3. Confirm the `+0x74` embedding on the real bytes before trusting the whole shortlist.

## SESSION SUMMARY — 2026-11-28 -> 30 (read this first)

### Kit changes (K2, `windows/tools/camera_tests/K2_open_gate/`)
- New steps (helper `m3og.c` / `m3og_design.h`; launchers in `macos/` and `windows/`):
  | step | level | writes | camera result |
  |---|---|---|---|
  | test19 | 58 | img output cells 8->10 bit, both pipes (6 B) | records fine, 8-bit file (encoder untouched) |
  | test20 | 59 | test19 + AVC row 4 High 4:2:2 10-bit (3 B) | crash while recording (libmpr) |
  | test21 | 60 | test19 + AVC row 4 High 10 (2 B) | crash while recording (libmpr) |
  | test22 | 61 | AVC row 4 High 4:2:2 10-bit only | crash while recording (libmpr) |
  | test23 | 62 | kit 3 avc10 for 23.976p: AVC row 4 + create_ch row (7 B) | records, CODED 10-BIT |
  | test24 | 63 | test23 + test19 img cells (13 B) | records, CODED 10-BIT |
- `dump` now also reads `enc_state_yc` (0x64134f20, 0x80 B). All 29 pins in `m3og.py` match.
- `helper/verify_10bit.py <av-cam.bin>`: emulator check of tests 19-24 (exact cells, dump verdicts, stacking,
  putback, failure at every write). Set `K3_AVC10_DUMP` to also compare test23/24 rows with kit 3's live dump.
- Do NOT run `build_m3og.sh` inside `helper/` (it re-SHAs test1-18). Originals of the first edits: `*.pre_test19`.

### What was learned
1. **Row 4 = XAVC S 4K 24p 100M** (live pointer at state +0x7e0 = 0x64134f80 -> 0x63e341e4; kit 3 names it 23.976p).
2. **Crash cause of test20-22:** the AVC row alone is not enough. The create_ch row (0x63e38a94) and the EBC bytes
   (+0x29/+0x2a) must change with it. Without them, XAVCWriter (libmpr.so 0x5de86c) dereferences NULL in teardown.
3. **Kit 3** (author, `~/Downloads/a7iii_10bit_private`, private): avc10 / avc422 / codec10 all record. tb1_clip:
   C0134 stock CODED 8-BIT; C0135 avc10, C0136 avc422, C0137 codec10, C0142/C0143 and C0144/C0145
   (test23/test24) all CODED 10-BIT. **The A7 III encoder really codes 10 bits.**
4. **Gate 4 (real >8-bit picture): NOT reached.** The encoder input is set in 0x639f12bc from encoder state
   (0x641347a0) +0x7ac depth / +0x7b0 compress / +0x7b4 chroma, filled by 0x636898d0 from the YC pin's
   description (+0x36 depth, +0x2f compress). Live dumps, stock AND test24: depth 0, compress 1, chroma 0 ->
   InputFormat 3 (compressed 8-bit). The 10-bit files so far carry 8-bit content. test19's img cells do not
   change what the encoder is fed.
5. Clip histogram tests cannot settle gate 4: sensor noise and 100 Mbps coding error hide the 8-bit comb, even at
   ISO 100. The live state read (point 4) is the reliable check.

### Open
- **YC producer (gate 4's lever): shortlist in hand, not yet confirmed.** The writer of the pin
  descriptor (compress pin+0x2f / depth pin+0x36) is one of the `strb.w` candidates in the 2026-11-30
  section — pointer-based `FUN_63bc5298` / `FUN_63d9f692` / `FUN_63dc9eaa` / `FUN_63dca95c` write the
  compress+depth+chroma trio into a passed object. Confirm which one reaches the pin that `0x636898d0`
  reads (needs `av-cam.bin` for the xref). Also check whether the three static templates (globals
  `0x646809fa` / `0x64358ae3` / `0x64213d6f`) are a persistent DATA lever.
- Earlier static trace: the description reaches the encoder via getter 0x63c48faa (not finished).
- Container labels: avcC/PROF/NRT still say High (guide §6.3). ffmpeg follows the SPS.

### Housekeeping
- Delete `~/Downloads/_claude_ghidra_transfer` (~1 GB) and `~/Downloads/a7iii_10bit_private/_claude_compare`.
- Camera: a battery pull returns everything to stock.
