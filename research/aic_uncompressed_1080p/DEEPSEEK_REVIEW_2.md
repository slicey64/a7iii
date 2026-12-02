# DEEPSEEK_REVIEW_2 — A7III (ILCE-7M3 fw 4.04) clean uncompressed 1080p 4:2:2

**Reviewer:** DeepSeek (this pass)
**Date:** 2026-12-01
**Inputs used:** the user's own camera dumps in `~/a7iii testing/windows/camera_private/`,
the user's own clips C0159–C0167 (Desktop / GoogleDrive), the local firmware
`~/a7iii/fw_unpacked/.../av-cam.bin` (base `0x635C6000`), Ghidra 12.2, and the
tests in `~/Downloads` (`hd_comp0_test`, `saic_fix_test`, `d422_8bit_test`,
`depth0_test`, `perframe_test`, `port_dump_test`, plus the open-gate/10-bit notes).

**The kit author's `hd_comp0_clean_24p_C0002.MP4` was deliberately NOT used.**
Every pixel number below is from the user's own clips. Where a clip→patch mapping
is inferred rather than recorded, it is labelled.

Evidence labels: **verified** = I ran/read it here; **recorded** = found in an
existing log/doc/dump; **hypothesis** = not yet camera-tested.

---

## 0. VERDICT on HANDOFF §0 (“buffer-layout mismatch”)

**PARTIALLY CONFIRMED, with a corrected mechanism.** The encoder is not reading a
mis-tiled *linear* frame; it is reading **AIC-coded data**, because the record-side
VFX transfer configs are still hard-coded to AIC **mode 4**. hd_comp0 patches the
encoder flags, the *other* VFX function `FUN_63958ef4`, and (with perframe) the
SyncResMgr port writers — but **not** the transfer configs built by
`FUN_63941720` / `FUN_63943864`. Forcing those transfer configs to mode 6 is the
missing lever and the next camera test. (§3–§5.)

The two handoff hypotheses resolve as:
- **(a) “a writer re-stamps mode 4” — CORRECT, and it is not the port writers.**
  It is the per-frame transfer cfg in `FUN_63941720` (and the VFX sibling
  `FUN_63943864`), which builds `{mode=4, fmt=7, stride=0x80}` on the stack every
  call and hands it to `FUN_63a418e8`.
- **(b) “mode 6 itself tiles in 64” — NOT needed and not supported.** The comp=0
  producer sizer/pitch are linear, and the 8-bit d422 clip shows the identical
  64-px structure, so the period is in the *data* (coded AIC blocks), not in a
  mode-6 tile geometry. Detiling a linear frame does not recover a scene (§1).

**Second-sweep update (see §9):** there are three levers, not one — (i) the
record-side transfer cfg mode 4 (§2.1), (ii) the **Spica upstream compressor**
(resource 0x10/0x11, comp hard-coded 1 at `0x63931570`), and (iii) a cheap
**encoder-only 1080p 4:2:2 route** already validated at 4K by your own C0136
clip. The Spica stage is upstream of the patched VFX/AIC stages and was
dismissed too early by the first DeepSeek pass. Test the encoder-only route
first; then the Spica + transfer combination for uncompressed.

---

## 1. New on-camera evidence from the user's clips (all verified here)

Frame at t=2.0 s, 1920×1080. `Ylag64` = lag-64 autocorrelation of the Y column
means; `64seg` = correlation of adjacent 64-column mean segments; `U-V` = pixelwise
U/V correlation. Stock rows are references; patched rows are the artifacts.

| clip | source (mapping) | pix_fmt | Ylag64 | 64seg | U-V | Y uniq | U/V mean |
|---|---|---|---:|---:|---:|---:|---:|
| C0159 | stock 4:2:0 30p | yuv420p | 0.828 | −0.59 | −0.70 | 95 | 127/133 |
| C0162 | stock 4:2:0 30p | yuv420p | 0.827 | −0.77 | −0.56 | 247 | 130/129 |
| C0160 | hd_comp0 10-bit 30p (README-cited) | yuv422p10le | 0.964 | 0.998 | **0.96** | 1024 | 368/371 |
| C0161 | d422 8-bit 4:2:2 30p (inferred) | yuv422p | 0.920 | 0.964 | **0.95** | 256 | 95/95 |
| C0163 | hd_comp0 10-bit 30p | yuv422p10le | 0.928 | 0.994 | **0.97** | 1024 | 371/371 |
| C0164 | hd_comp0 10-bit 24p | yuv422p10le | 0.941 | 0.998 | **0.98** | 1024 | 370/371 |
| C0165 | hd_comp0 10-bit 24p | yuv422p10le | 0.959 | 0.998 | **0.97** | 1024 | 371/372 |
| C0166 | perframe 10-bit 24p | yuv422p10le | 0.954 | 0.995 | **0.98** | 1024 | 370/370 |
| C0167 | perframe 10-bit 24p | yuv422p10le | 0.957 | 0.998 | **0.98** | 1024 | 370/371 |

What this establishes:

1. **The 64-px structure is independent of bit depth / encoder InputFormat depth.**
   C0161 is an **8-bit 4:2:2** recording (d422: profile 122, chroma 2, depth 0,
   pair `05 07`) and it has the *same* 64-px coded structure as the 10-bit
   hd_comp0 clips. The “encoder reads 2 bytes/sample from an 8-bit buffer”
   (doubling/stride) theory is therefore not the cause of the stripes.
2. **Perframe changed nothing measurable.** C0166/C0167 are statistically
   indistinguishable from C0163–C0165 (Ylag64, 64seg, U-V, uniq, means). Its
   apply log is all 26 blocks `STOCK→TARGET`, `Outcome: DONE` (**recorded**), so
   this is not a failed apply — the patched port writers simply are not the
   picture stomp.
3. **The chroma is not scene chroma.** U and V are nearly identical (ρ≈0.95–0.98)
   and their means sit below neutral (≈370/1024, ≈95/256). U≈V below neutral is
   exactly the green cast. Real stock clips have U-V correlation ≈ −0.6 to −0.7.
4. **The luma is coded data, not a mis-tiled scene.** I tried detiling the Y plane
   as 64×8, 64×4, 64×64 (partial bottom row), and 128×8 tile raster, plus
   64-wide column-major strips. None reduced horizontal total variation
   (TVx ratio 1.00 for tile layouts, 1.97 for column-major strips); no coherent
   image appeared. A pure permutation of a real image would have scored better.
   The periodic 64-column mean profile repeats with segment correlation ≈0.99 —
   the signature of fixed-size coded blocks, not adjacent scene strips.
5. **It is dynamic, not a frozen buffer.** Frames 0.2 s vs 5.0 s correlate ~0.5
   within a clip, and cross-clip correlation is ~0.43–0.60 — consistent with a
   changing coded bitstream, not a static memory pattern.
6. C0160 shows a visually different flavor (smoother vertical bars plus a coded
   rectangle) than C0163–C0165, but shares the same metrics; treat the artifact
   as content/state-dependent coded data, not as two root causes.

Reproduce with `analysis/clip_artifact_metrics.py` (added next to this file).

**Dumps agree with the applied state (verified from the dump files):**
- `mem_yc_mode_table` at `0x6433a2ec`: stock `…95020000 / 01000000`, hd_comp0/d422/
  saic_fix `…d9020000 / 00000000` at all three 1080p rows (pool 0x2d9, comp 0).
  After putback it is stock again.
- `camlog_first/last` in the hd_comp0 and d422 dumps contain five
  `SyncResMgr::Get … err:0x04` lines (812, 819, 826, 833, 840), absent in the
  saic_fix dump — the grants are a separate issue from the picture.
- `McAvcYcData` in the port snapshot: pin0 comp=0, depth=0, canvas 1920×1080,
  pool 0x2d9 — the encoder really is told “uncompressed 8-bit 4:2:2”.
- The post-perframe port snapshot is idle (u12=0, stride=128, mode 7/4); it does
  not contain record-time port state. Nothing here depends on it.

---

## 2. Why the existing patches could not have reached the stomp

The movie pipeline contains several AIC-capable transfer stages. Stock always
runs 1080p with `comp=1`, so **every** stage may legitimately hard-code AIC mode
4; flipping the YC row to `comp=0` changes the buffer size/pitch but not those
hard-coded transfer configs.

### 2.1 The record-side transfer cfg is hard-coded mode 4 (verified, disasm)

`FUN_63941720` (`video_producer_perframe`) builds **two 28-byte transfer configs**
on the stack and passes them to `FUN_63a418e8(handle, cfg_src, cfg_dst)`:

- **case 1** (`FUN_63d32558 == 1`): mode constant at `0x63941834`
  `04 27` = `movs r7,#4`; stored into both cfgs at `0x639418b4`
  (`str r7,[sp,#0x140]`) and `0x639418de` (`str r7,[sp,#0x15c]`).
- **case 2** (`== 2`, the per-frame record path): mode constant at `0x63941bc6`
  `4f f0 04 09` = `mov.w sb,#4`; stored at `0x63941c4e` (`str.w sb,[sp,#0x140]`)
  and `0x63941c28` (`str.w sb,[sp,#0x15c]`). `fmt` is `sl=7` (`0x63941c20`),
  stride `0x80` (`0x63941c1a/0x63941c26`).

The sibling VFX per-frame path `FUN_63943864` does the same in its case 5:

- `0x63943ec2` `4f f0 04 08` = `mov.w r8,#4` (mode), stored at `0x63943ed2`
  (`str.w r8,[sp,#0x540]`) and `0x63943f0a` (`str.w r8,[sp,#0x524]`);
  fmt `sb=7` at `0x63943eca`; stride `ip=0x80` at `0x63943ec6`/`0x63943ece`.

The two configs are then consumed by:

```
FUN_63a418e8(handle, cfg_src, cfg_dst)
  -> FUN_63d72dbe(api, cfg, out32)     // copies cfg[0..6] to out32[0..7]; out32[7]=0
  -> FUN_63a33964(api, handle, out32_src, out32_dst)
  -> FUN_63d73376(...)                 // submits the transfer/VFX job
```

`FUN_63d72dbe` is a plain 7-word copy (verified disasm); **cfg[0] is the mode**.
There is **no ownership check** on this path. Contrast the SyncResMgr port path
`FUN_63cc94f4`, which checks the readiness table and `FUN_637760d8` ownership
before calling `FUN_637760ec`/`FUN_63d54140`. That is why the handoff's ownership
analysis correctly explains the *port* writes but not the picture.

### 2.2 hd_comp0 patches a different VFX function

hd_comp0's `vfx_src_fmt` / `vfx_dst_fmt` blocks are at `0x63958fa6` and
`0x639590c0` inside **`FUN_63958ef4`** (both `movs r2,#4` → `#6`, with `adds
r2,#3` → `#1` to keep fmt=7). `FUN_63958ef4` is called only from
`FUN_639475f8`, `FUN_63944628`, `FUN_63945a28`, `FUN_63949358` (verified BL scan /
Ghidra xrefs) — **not** from `FUN_63941720` or `FUN_63943864`. It is a different
VFX stage.

Other record-family `FUN_63a418e8` callers also build/copy `{4,7,0x80}` cfgs, e.g.
`FUN_6393b8e4` (`movs r3,#4; adds r3,#3` at `0x6393b634`), and the cfg-copy sites
at `0x6393c0ea/0x6393c0f6` and `0x6394339c`. A complete audit of every active
stage is still needed; §4 gives a one-patch way to test the whole API at once.

### 2.3 Why perframe had no effect

`FUN_63957d50` / `FUN_63957fcc` call `FUN_63cc94f4(handle, port, cfg)` with
`{mode=4, fmt=7, stride=0x80}`; perframe forces them to mode 6. Those calls
program the **AIC port records** (units 0x52–0x57 / 0x78–0x7d) and are gated by
the ownership table. They are not the transfer configs built in §2.1, and the
per-frame transfer still runs mode 4 either way. The measured clips agree: no
change.

### 2.4 The resulting mismatch

With hd_comp0: `comp=0` makes the sizer linear
(`FUN_63d42b14`: `comp==0 → w*h*2`; pitch `FUN_63d423e6(w)=roundup(w,64)`), so the
buffer is linear-sized. But the transfer still AIC-codes the frame (mode 4), and
the encoder is told InputFormat 6 (uncompressed). The encoder therefore reads a
coded bitstream as linear pixels → 64-px coded block structure, chroma noise,
green cast. Stock is coherent: `comp=1` + mode-4 transfer + InputFormat 4.

This is also why the author's clean clip cannot be reproduced from this binary
without an additional patch: the same 4.04 image hard-codes 4 at these sites.
The clean clip is almost certainly a different kit revision/path (or additional
patches); per the user's instruction it is excluded from this analysis.

---

## 3. One-line cause

> **The producer/VFX transfer stage still compresses every frame (AIC mode 4)
> even after hd_comp0 sets `comp=0` and the encoder to InputFormat 6; the
> patches so far changed the encoder, the *other* VFX function, and the
> SyncResMgr ports — never this transfer config.**

---

## 4. FIX PROPOSAL

### 4.1 Decisive diagnostic — force every `FUN_63a418e8` transfer cfg to mode 6

`FUN_63d72dbe` copies `cfg[0]` (mode) with the first instruction pair
`0b 68` (`ldr r3,[r1]`) / `13 60` (`str r3,[r2]`). Replace the load:

| VA | stock | patched | meaning |
|---|---|---|---|
| `0x63d72dbe` | `0b 68` | `06 23` | `ldr r3,[r1]` → `movs r3,#6` |

This forces **every** transfer made through `FUN_63a418e8` (both src and dst
cfg copies) to mode 6, while leaving fmt=7, stride=0x80, sizes and all other
fields untouched. It has no ownership gate and catches every record-family call
site in §2.1/§2.2 at once.

**Apply on top of the `perframe` kit** (which already has hd_comp0 + saic_fix +
the two port writers at mode 6 + hd_comp0's `FUN_63958ef4` mode-6 patch):
record 1080p 24/30p 50M, dump, putback. Expected:
- **clean picture** → confirms the transfer stage is the missing stomp; then
  narrow to the surgical constants below;
- **still coded garbage** → the compression is *upstream* of the transfer API
  (`FUN_63a4af18`/RCV/Spica); go to §6.4.

**Risk:** broad. Every caller of `FUN_63a418e8` during the session sees mode 6,
including stills/JPEG/playback transfers if they run. The camera is only in
movie mode for the test and a battery pull/putback restores stock, but treat it
as a diagnostic, not a production patch. It may glitch live view or fail a
non-movie transfer; do not stack it on other kits.

### 4.2 Surgical variant — the record-path constants

Same effect, limited to the two per-frame producer paths, with fmt/stride kept:

| site | VA | stock | patched | function / effect |
|---|---|---|---|---|
| T1 | `0x63941834` | `04 27` | `06 27` | `FUN_63941720` case 1: `movs r7,#4→#6`; fed to both cfg modes |
| T2 | `0x63941bc6` | `4f f0 04 09` | `4f f0 06 09` | `FUN_63941720` case 2: `mov.w sb,#4→#6`; both cfg modes |
| T3 | `0x63943ec2` | `4f f0 04 08` | `4f f0 06 08` | `FUN_63943864` case 5: `mov.w r8,#4→#6`; both cfg modes |

Register-safety (verified disasm):
- case 2 `sb` is used only for the two mode stores (`0x63941c28`, `0x63941c4e`)
  before being reassigned `sb=0` at `0x63941c92`;
- case 1 `r7` is used only for the two mode stores (`0x639418b4`,
  `0x639418de`), then case 1 branches to the epilogue (`0x63941946 → 0x63941d70`);
- `FUN_63943864` `r8` is used for the two mode stores (`0x63943ed2`,
  `0x63943f0a`) and is overwritten with a size at `0x63943f32`.

`fmt=7` and `stride=0x80` are separate registers (`sl`/`sb` in `FUN_63941720`,
`sb`/`ip` in `FUN_63943864`), so only the mode byte changes. This mirrors the
stock-safe construction of hd_comp0's `FUN_63958ef4` patch.

**Optional T4** if the `FUN_6393b8e4` stage is active: `0x6393b634`
`04 23 03 33` (`movs r3,#4; adds r3,#3`) → `06 23 01 33`
(`movs r3,#6; adds r3,#1`), keeping fmt=7 exactly as hd_comp0 did. Do not add
this until T1–T3 are tested, or audit `0x6393c0ea/0x6393c0f6` and `0x6394339c`
first.

### 4.3 Production (comp-gated) variant

The unconditional constants are acceptable under the existing apply→record→
putback model (the uncompressed session is the only thing live). For a reusable
patch, derive the mode from `ctx+0x140` (`comp`): `mode = comp ? 4 : 6`. That
needs ~10 bytes (`ldrb; lsls; rsbs; adds`) and a code cave or a larger block at
the per-frame sites; do it only after §4.1/§4.2 proves the lever.

### 4.4 Keep the existing layers

- hd_comp0: YC rows `comp=0`, pool `0x2d9`; avc/create_ch 4:2:2 rows; encoder
  InputFormat 6; `FUN_63958ef4` src/dst mode 6.
- saic_fix: the five `subs #6→#5` grant fixes (otherwise the APL grant path
  logs `err:0x04`); not picture-related but affects stability.
- perframe: port writers `FUN_63957D50/FCC` mode 6, so the AIC port units also
  run uncompressed once the transfer stage does.

---

## 5. Answers to HANDOFF §4 tasks

**Task 1 — ownership / last writer.** The ownership table at `~0x641EF4F4`
(getter `FUN_637760d8`, setter `FUN_637760ac`, clear `FUN_637760c0`, readiness
`FUN_63776098`) gates only `FUN_63cc94f4` → `FUN_637760ec` → `FUN_63d54140`, i.e.
the SyncResMgr port programming. The transfer cfg path
`FUN_63941720/FUN_63943864 → FUN_63a418e8 → FUN_63d72dbe → FUN_63a33964 →
FUN_63d73376` has **no ownership check**. During record the per-frame producer
runs and stamps mode 4 into its own transfer cfgs every call; that is the last
writer that matters for the picture. `FUN_63957D50/FCC` are port-only and were
disproved by the perframe clips. The Free path `FUN_6393018c` (mode 7) is
returned/gated separately and does not explain a persistent 64-px artifact.

**Task 2 — does mode 6 tile?** For comp=0 the producer sizer is `w*h*2` and the
pitch is `roundup(w,64)=1920`, i.e. linear, no padding. The artifact is present
in 8-bit 4:2:2 (d422, C0161) as well as 10-bit, and detiling does not recover a
scene, so the 64-px period is the coded AIC block size, not a mode-6 tile
geometry. Whether the AIC hardware mode 6 itself tiles remains unproven but is
not required to explain the data; the first stage that must change is the
mode-4 transfer.

**Task 3 — end-to-end layout.** Producer descriptor `ctx+0x7cc` (built in
`FUN_63941720` case 2) describes the buffer; `FUN_63938b94` programs pitch/size
from it using `comp` (`0x140`) and the `0x138` format byte; `FUN_63a418e8`
issues the src/dst transfer with cfg mode from the hard-coded constant. The
encoder input format comes from `McAvcYcData` (pin0 comp=0/depth=0 → InputFormat
6). The mismatch is at the transfer cfg, not in the encoder's plane fetch.

**Task 4 — adversarial approach.** “Flip the encoder/flags” was indeed the wrong
layer. The producer’s own per-frame transfer config is the gate. Clean 8-bit
4:2:2 in a 10-bit container is plausible via this patch. True >8-bit content
still has no producer in this body; treat that as out of reach unless a 10-bit
write path is found.

**Task 5 — body dependence.** The clean reference clip is not usable evidence.
The same 4.04 image hard-codes mode 4 at `0x63941834/0x63941bc6/0x63943ec2`, so a
clean result on another body with the *shipped hd_comp0-only* patch would need a
different code path or additional patches. Do not chase menu settings/timing
until the transfer-mode test is run; if it is still garbage, then compare
runtime paths (which per-frame function runs) with the other body.

**Task 6 — record-time measurement.** The port-record snapshot is the wrong
target: it is torn down by the USB switch and the port cfg is not the picture
stomp. The useful record-time objects are (i) `ctx+0x7cc` descriptor and
`ctx+0x140` comp, and (ii) the VFX API global pointer at `0x64753b7c`
(`FUN_63a323e8` = `*(0x64753b7c)`), which holds the API/job structures the
transfer copies go into. Add `0x64753b7c` and the ctx block to the dumper. The
§4.1 two-byte patch is a cheaper decisive experiment than a daemon; build a
during-recording daemon only if the API state is also torn down on USB reconnect.

---

## 6. Further work

1. **Build the §4.1 variant** (perframe + `0x63d72dbe: 0b 68 → 06 23`). Offline
   verify the stock byte and that the second apply is a no-op; keep putback and
   rollback semantics.
2. **Camera test** 1080p 24/30p 50M, same session, dump + putback. Compare
   `Ylag64`, 64seg, U-V and the green cast with §1.
3. If clean: re-test with only T1–T3 (§4.2) to see whether the two producer
   paths suffice, then narrow which of `FUN_63941720` case 1/2 vs `FUN_63943864`
   runs for 24p vs 30p. Then build the comp-gated form (§4.3).
4. If still coded with §4.1: the compression is upstream of `FUN_63a418e8` or in
   the `FUN_63a4af18` VFX API. Audit the `FUN_63a4af18` callers
   (`0x6375aef2`, `0x6375c95c`, `0x6375c9c6`, `0x6375cf08`, `0x63760b26`,
   `0x639590ea`) the same way; force their mode fields and re-test. Also check
   whether the RCV/Spica source is itself AIC-coded before the transfer.
5. **Chroma follow-up.** If Y becomes clean but chroma stays noisy, investigate
   plane pointers/pitch in `FUN_63938b94` (it passes the luma width `*param_6` to
   `FUN_63d423e6` for multiple plane descriptors) and the U/V aliasing suggested
   by U≈V. This is a separate bug from the transfer mode and should not be
   conflated with it.
6. **Dump additions:** `ctx+0x7cc` descriptor, `ctx+0x140` comp, and the VFX API
   global `0x64753b7c` + its pointed struct. Re-run `decode_ports.py` only for
   the port units; it cannot see the transfer mode.
7. **Re-run `clip_artifact_metrics.py` on every new clip** and record the table
   row; a clean clip should drop Ylag64 to stock-like and make U-V negative.

---

## 7. Symbols / types additions

`symbols.csv`:

```
0x63941720,sequence_movie_producer_perframe,per-frame producer: builds transfer cfgs + descriptor; calls FUN_63a418e8/FUN_63957d50
0x63943864,video_vfx_perframe_B,per-frame VFX transfer: builds {4,7,0x80} cfgs; calls FUN_63a418e8/FUN_63957fcc
0x6393b8e4,sequence_transfer_stage_A,record-family transfer caller; template {4,7} at 0x6393b634
0x63a418e8,vfx_transfer_start_api,wraps cfg src/dst into a VFX job: FUN_63d72dbe -> FUN_63a33964 -> FUN_63d73376
0x63d72dbe,vfx_cfg_copy,copies 28-byte cfg to 32-byte job cfg; cfg[0]=mode
0x63a33964,vfx_transfer_dispatch,allocates channel and submits the job
0x63d73376,vfx_job_submit,hardware job submission for the transfer cfg
0x63957a10,sequence_desc_build,builds per-frame sequence descriptor; AIC enable flags read at sp+0x114/sp+0x115 (hd_comp0 patches)
0x64753b7c,vfx_api_global_ptr,pointer to the VFX API singleton (computed from FUN_63a323e8 literals)
```

`types.h`:

```c
/* 28-byte transfer cfg copied by FUN_63d72dbe (cfg[0] = mode) */
typedef struct vfx_cfg {
    uint32_t mode;     /* +0x00  4 = AIC, 6 = uncompressed 8-bit 4:2:2 */
    uint32_t fmt;      /* +0x04  stock 7 */
    uint16_t stride;   /* +0x08  stock 0x80 (bytes? see port docs) */
    uint16_t pad0a;    /* +0x0a  0 */
    uint32_t size;     /* +0x0c  packed-size field (e.g. 0x8d) */
    uint32_t a;        /* +0x10 */
    uint32_t b;        /* +0x14 */
    uint32_t c;        /* +0x18 */
} vfx_cfg_t;

/* producer descriptor at ctx+0x7cc (FUN_63941720 case 2) */
typedef struct seq_producer_desc {
    uint32_t f00;      /* +0x000 = 0x0b */
    uint32_t f01;      /* +0x004 = 0 */
    uint32_t f02;      /* +0x008 */
    uint32_t f03;      /* +0x00c */
    uint32_t f04;      /* +0x010 */
    uint32_t f05;      /* +0x014 */
    uint32_t f06;      /* +0x018 */
    uint32_t f07;      /* +0x01c */
    uint32_t f08;      /* +0x020 */
    uint32_t f09;      /* +0x024 */
    uint32_t f10;      /* +0x028 */
    uint32_t f11;      /* +0x02c */
    uint8_t  f12;      /* +0x030 = comp/0x138 copy */
    uint8_t  pad[0x53];
} seq_producer_desc_t;
```

---

## 8. Caveats / confidence

- **Verified here:** the clip metrics, yc-mode-table diffs, camlog errors, apply
  `Outcome: DONE` lines, the mode-4 instruction sites, `FUN_63d72dbe` copy
  semantics, and the absence of an ownership check on the transfer path.
- **Hypothesis:** that setting the transfer cfg mode to 6 yields a clean frame.
  The static argument is strong and consistent with every clip metric, but only
  the camera test proves it.
- **Provenance:** C0163–C0167 ↔ hd_comp0/perframe is from the handoff/README;
  C0161 ↔ d422 is inferred from its unique 8-bit 4:2:2 format and its timestamp.
  Even if C0161 were another 8-bit variant, the fact that an 8-bit 4:2:2 user
  clip carries the identical 64-px coded structure still rules out the
  bit-depth/doubling explanation.
- The author's clean clip was not used; no conclusion depends on it.
- The post-record port snapshot cannot prove record-time port modes; this review
  does not rely on it.

## 9. SECOND SWEEP — additional controls and overlooked paths (same day, later)

After the first pass I swept the older clips, the 10-bit kit results, the second
analyst's evidence, the earlier handoff chain, and the remaining dump regions.
Three things change the plan.

### 9.1 Your own clean 4:2:2 10-bit control (verified)

`~/Downloads/a7iii_10bit_private/C0136.MP4` is a **4K H.264 High 4:2:2 10-bit**
clip from your camera (the `tenbit_avc422` test: it patches only the 4K encoder
rows `avc_start`/`create_ch` and leaves the producer stock). It is **clean**:

| clip | format | Ylag64 | 64seg | U−V | Yuniq | verdict |
|---|---|---:|---:|---:|---:|---|
| C0136 | 4K High 4:2:2 10-bit | 0.859 | 0.975 | **−0.611** | 667 | clean scene |
| C0135 | 4K High 10 4:2:0 | 0.925 | — | −0.885 | 653 | clean |
| C0137 | 4K High 10 4:2:0 | 0.930 | — | −0.720 | 742 | clean |
| C0142 | 4K High 10 4:2:0 | 0.857 | — | −0.726 | 621 | clean |

Visual check: C0136 is a normal hand/controller scene. This proves the encoder,
the 4:2:2/10-bit path, and the 100M pipeline are fine on your body **when the
producer stays at comp=1/AIC and the encoder decodes it**. It is the positive
control the earlier work never had. (C0136 is from your own
`a7iii_10bit_private` kit results; the kit author's 1080p clean clip remains
excluded.)

### 9.2 Overlooked path A — encoder-only 1080p avc422 (cheap, low risk)

The clean 4K avc422 result is produced by exactly the six 4K encoder-row edits
and **no** YC/VFX/SAIC edits. The same shape exists at 1080p in the hd_comp0 kit:

| block | VA | stock | target |
|---|---|---|---|
| avc_start_30p_50m | `0x63e34529` | `642901000507` | `7a2902010406` |
| create_ch_30p_50m | `0x63e38bd4` | `000101030507` | `010201030406` |
| avc_start_25p_50m | `0x63e3458d` | `642901000507` | `7a2902010406` |
| create_ch_25p_50m | `0x63e38bfc` | `000101030507` | `010201030406` |
| avc_start_24p_50m | `0x63e345f1` | `642901000507` | `7a2902010406` |
| create_ch_24p_50m | `0x63e38c24` | `000101030507` | `010201030406` |

**Untested on this body** (hd_comp0 always applied these together with comp=0).
Expected: clean H.264 High 4:2:2 10-bit 1080p at 50M, with the AIC input decoded
by the encoder exactly as in C0136. Chroma is 4:2:0 detail upsampled to 4:2:2
and tonal depth is 10-bit encoding of 8-bit source (the realistic ceiling), but
the picture should be clean and the container 4:2:2 10-bit. This is the cheapest
possible win and should be the **first** new test: it touches only the encoder
rows, leaves the producer/YC/VFX/SAIC completely stock, and avoids the comp=0
mismatch entirely.

Build note: take `m3hd_comp0.c` and keep only the six encoder blocks above (drop
the YC comp/pool, VFX, AIC-enable and SAIC blocks). Offline-verify stock bytes,
apply, record 1080p 24/30p 50M, putback.

### 9.3 Overlooked path B — Spica is an upstream compressor, not just a red herring

The earlier handoff's Spica lead was declared dead because units 0x33/0x34/0x35
are not the encoder-feeding units 0x52–0x57/0x78–0x7D. **That is true but
incomplete: Spica is upstream of VFX/AIC and the movie VFX path requests it.**

- `SyncResMgr::Get` case 0x10/0x11 builds the Spica descriptor and hard-codes
  **comp = 1** at `0x63931570` (`str.w r3,[sp,#0x464]`; r3 = 1 from
  `0x63931568 subs r3,#2`; desc[3..6] also use r3=1).
- The movie VFX functions request those resources: `FUN_63949358` requests
  **0x10** at `0x6394970e`; `FUN_63945a28` and `FUN_639475f8` request **0x11**
  (call-site scan). These are the same functions that call `FUN_63958ef4` (the
  VFX function hd_comp0 patches). So the movie chain is
  RCV → **Spica (comp=1 → mode 4)** → VFX → AIC → encoder.
- The second analyst's live Movie-mode port dump shows units 0x33/0x34/0x35 at
  **mode 4, fmt 7**, with 0x34 carrying `stride=128 u12=4095` — exactly the
  comp≠0 payload of `FUN_63d766b0`. This is the configured compressed state.
- `FUN_63d7670a`/`FUN_63d766b0` take the comp==0 branch when comp=0 and write
  **mode 6**; the units are upstream of the patched VFX/AIC stages.

**Patch (1 byte) at `0x63931570`:** `cd f8 64 34` (`str.w r3,[sp,#0x464]`) →
`cd f8 64 54` (`str.w r5,[sp,#0x464]`). r5 is already zero (`0x63931566 movs
r5,#0`), so desc[2] (comp) becomes 0 while desc[1]=3 and desc[3..6]=1 stay
unchanged. This is narrower than the earlier candidate NOPs at
`0x63d7672a/0x63d766c6` (which force comp=0 inside the Spica functions for every
user); it only changes the movie resource request. Apply→record→putback only;
it may glitch live view if the resource is shared.

Why this matters: if Spica compresses first, neither the VFX mode-6 patch nor the
transfer mode-6 patch can produce a linear frame — the data is already coded.
This is the most likely reason a transfer-only fix would still fail. It is also
the piece the DeepSeek pass dismissed on unit-identity grounds alone.

### 9.4 Revised full uncompressed patch set

On top of `perframe` (hd_comp0 + saic_fix + AIC port writers mode 6 + VFX
`FUN_63958ef4` mode 6), add:

1. **Spica comp=0:** `0x63931570 cd f8 64 34 → cd f8 64 54`.
2. **Transfer cfg mode=6:** decisive 2-byte `0x63d72dbe 0b 68 → 06 23` (forces
   every `FUN_63a418e8` cfg mode to 6), or the surgical T1/T2/T3 from §4.2. Use
   the API force for the first full test; it covers every record-side transfer
   stage at once.

The chain is Spica → VFX → AIC → encoder, so both compressors must be 6/0. Keep
the existing hd_comp0/saic_fix/perframe layers.

### 9.5 Record-time gaps to dump (cheap, read-only)

- The sequence context lives at **0x6434a574 / 0x6434b42c / 0x6434d19c /
  0x6434e054** (second analyst's `K4_CTXPROBE`); it holds `size 0x780x0x438`,
  `pool 0x295`, `pool2 0x297`, `comp 1` at stock. These are **not** in your
  existing dumps. Dump one or all (e.g. 0x6434a000–0x6434e800) after a patched
  recording to read `+0x138/+0x140/+0x834/+0x82c` directly.
- The mode descriptor/settings object is at **0x6435606c / 0x64356128**
  (`FUN_6394d76c`, +4 points to 0x640e1374). The settings object is runtime
  counters (checked across all dumps), but the descriptor is what the producer
  uses to select the YC entry — dump it.
- The VFX API global pointer is at **0x64753b7c** (`FUN_63a323e8`); dump it and
  the pointed struct.
- Add the patched 1080p encoder rows (0x63e34529/0x63e3458d/0x63e345f1,
  0x63e38bd4/bfc/c24) to the dumper for direct read-back (the apply log already
  verifies them).

### 9.6 Dump and table findings from this sweep

- **Full `mem_cam_core_state` diff, stock vs hd_comp0/d422/putback/saic_fix:**
  the only patch-attributable differences are the six `yc_mode_table` bytes;
  everything else in that region is time/frame state. No hidden comp/format
  field changed. The settings object at 0x640e1374 is counters, not a comp copy.
- **YC row layout corrected** (row base 0x6433a310, stride 0x24):
  `u32 idA@0, u16 flag@4, u16 w@6, u16 h@8, u16 pad@0A, u32 idB@0C,
  u16 comp@0x10, u16 aux@0x12, rest`. The 1080p rows are rows 4/6/7
  (0x6433a3a0/3e8/40c), idA=0x297, flag=1, idB 0x295→0x2d9, comp 1→0. Row 5
  (1920x540) is the half-height/interlaced entry and is not patched.
- **Stock comp=0 rows exist** (rows 16–19: 800x480, 720x240/288; flag=0), but
  none are full-res 1080p, so they do not give a clean 1080p reference. The
  `flag` at +4 is 1 for movie rows and 0 for those low-res rows; it is not read
  by the producer paths traced here, so do not treat it as an AIC-enable.
- **The archive zips** (`Archive*.zip`, `giggidy.zip`, `freewave3.zip`) are
  older open-gate/M3K2 dumps or duplicates of the Dec 1 dumps; no new AIC state.
- **The kit author's 1080p kit source is byte-identical** to your
  `hd_comp0_test` (same `.so` hashes, same 22 blocks). So the clean 1080p
  reference cannot be explained by an extra block in that kit; it is either a
  different runtime path/body state or a different patch revision. Your
  instruction to exclude it is correct.

### 9.7 Practical fallback

The clean 4K High 4:2:2 10-bit clip (C0136) is already a usable result on your
camera: record 4K `avc422` and downscale to 1080p in post. That gives a clean
1080p 4:2:2 10-bit deliverable today, with 4:2:0-origin chroma and 8-bit source
tonal depth. It is not the internal-uncompressed goal, but it is a real,
reproducible win and a benchmark for the 1080p encoder-only test.

### 9.8 Revised test order

1. **Encoder-only 1080p avc422** (§9.2) — cheap, low risk, expected clean
   4:2:2 10-bit.
2. **Full uncompressed:** perframe + Spica comp=0 + transfer API force (§9.4).
   Dump the ctx/mode descriptor/VFX global in the same session (§9.5).
3. If still coded: isolate Spica vs transfer (one patch at a time), then audit
   the remaining `FUN_63a4af18` VFX callers and the RCV source.
4. Re-run `analysis/clip_artifact_metrics.py` on every clip; a clean clip has
   U−V negative and scene-like luma, not U≈V.

*Firmware-derived material: keep local, do not push to GitHub.*
