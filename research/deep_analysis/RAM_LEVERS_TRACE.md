# RAM Levers Static-Analysis Trace (`0x6433aa50` Driver Mode & `3240x2160` 3:2 Canvas)

Target binary: `ILCE-7M3` FW `4.04` `av-cam.bin` (`/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`)
- SHA-256: `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` `[Proven-from-firmware]`
- Image size: `0x1198578` (`18,449,784` bytes), Base VA `0x635c6000`, End VA `0x6475e578`, mapping `PA = VA - 0x60000000` `[Proven-from-firmware]`
- Reference camera dumps (`4K` movie live): `M3K2_20261208T223617Z_dump` and `M3K2_20261208T225544Z_dump` under `windows/camera_private/` `[Proven-from-camera]`

---

## Executive Verdicts

1. **Track A (`0x6433aa50` driver-mode override):** **LIVE RAM HOOK, LANDS BEFORE APS-C REMAP (`0x63d42290`), SUBSET-GATED BY `0x637872c4` & `t14` TIMING.** `[Proven-from-firmware]`
   - `FUN_63937a30` (`0x63937a30`) reads `*(u32*)0x6433aa50` (`cam_status + 0x10`) and, when non-zero, overwrites `[r1]` (the driver mode word returned to `FUN_639526ac` @ `0x63953cfa`) **before** `0x63937910` -> `0x639336dc` -> `0x63933290` -> `bl #0x63d42290` (APS-C/S35 remap). `[Proven-from-firmware]`
   - On camera in `4K` movie dumps (`223617Z`, `225544Z`), `0x6433aa40..0x6433aa5f` is `0` (`0` nonzero bytes), confirming `0x6433aa50` is idle/unused during normal operation. `[Proven-from-camera]`
   - **Safest first camera test:** **`0x4c` (`76`, `3840x2160`)** — APS-C invariant (`0x4c->0x4c`), `w1=3` streaming SLVS, active lines `2160 <= 3376` (freeze-safe & Stage-H-safe), `FE[16]/[18]` valid for `sub=10/25`. Second/experimental alternate if FF `w1=3` streaming mode with `>2160` vertical lines works without DMM/Stage-H rejection: **`0x13` (`19`, `5012x2820`, APS-C OFF)** (`2820 <= 3376`, `w1=3`, `sub=10/25` -> `FE[20]/[2]`). Do **not** test `0xac` (`6000x4000`, `4000 > 3376`, single-frame `V=1`, `sub=1` only) or `0x44` (`2000x1332`, `sub=0` only in `0x637872c4`, `w1=0`) as first blind writes without gating. `[Proven-from-firmware]` `[Inferred]`

2. **Track B (`3240x2160` / `1620x1080` 3:2 canvas reachability):** **`NEEDS .text/libmpr — 0x63750220 / 0x635dbdd6 / 0x63caf9a2 / 0x639f4564`** `[Proven-from-firmware]`
   - Although `DMM_0/1/2[6]` (`0x63de8f08 / 0x63de8fb0 / 0x63de9058`) and `DMM_0/1/2[3]` contain `3240x2160` (stride `3264`) and `1620x1080` (stride `1664`), a pure `/dev/mem` write to `av-cam` `.data`/`.bss` **cannot** deliver a `3240x2160` encoded movie:
     1. `[rX, #0x2e]` (the `r2` aspect selector into `buf_sel` @ `0x63caf9a2`) comes from IPC command `msg_id = 0xd1` (`[VDF] DEBUG UPDATE_YUV`) copied into stack buffer `PIN_YC_IMAGE_SIZE_INFO` in `SystemCmdSysv::Execute` (`0x63750220`), not a persistent RAM global. `[Proven-from-firmware]`
     2. `SA_PARAM_ASPECT_RATIO_SET_FIELD` (`0x635dbc48`) explicitly aborts if `ldrb r2, [r3, #0x2e]` is not `0` (`4:3`) or `2` (`16:9`) — it rejects `1` (`3:2`). `[Proven-from-firmware]`
     3. Downstream `IMOLA` (`FUN_639f44ec` @ `0x639f4564/0x639f456a`) hardcodes `mov.w r3, #0xf00` (`3840`) and `mov.w r3, #0x870` (`2160`) in `.text`, and its 168-entry `.rodata` table (`0x63e389d8`) contains **zero** `3240` widths. `[Proven-from-firmware]`

---

## Track A: `0x6433aa50` Driver-Mode Override

### A.1 Call Chain, R15 Controls, and `FUN_63937a30` Disassembly

1. **Sole `cam_status + 0x10` (`0x6433aa50`) Reader (`FUN_63937a30`):** `[Proven-from-firmware]`
   - Across the entire `18,449,784`-byte `av-cam.bin`, literal constant `0x00004298` (`GOT` offset resolving `GOT[0x64757b4c] = 0x6433aa40` `cam_status` via `0x63937a34..0x63937a3c` where `0x63937a38` adds PC `0x63937a40` to `pc+0x90`) appears `18` times at word-aligned addresses:
     `0x638e7c74, 0x638ec868, 0x638f2588, 0x638f2850, 0x63902094, 0x6390de94, 0x6390e3f8, 0x63929be4, 0x63929c30, 0x63933ff4, 0x63935858, 0x63936f08, 0x63937ad0, 0x6393d374, 0x63adf140, 0x63bec7b8, 0x63bec8dc, 0x63bec97c`.
   - Exhaustive check of all PC-relative `ldr`/`ldr.w` references to those 18 pool entries finds `8` active code sites (`0x638e7ae4`, `0x638ec80a`, `0x63901ff8`, `0x63933ed0`, `0x63935778`, `0x63937abc`, `0x6393ca6a`, `0x63adf102`); **`0x63937abc` (`0x63937ac0: ldr r3, [r3, #0x10]`) is the ONLY read (and zero writes) of `cam_status + 0x10` (`0x6433aa50`) in the firmware**. `[Proven-from-firmware]`
   - **Negative control (camera RAM):** `[Proven-from-camera]`
     - `windows/camera_private/M3K2_20261208T223617Z_dump/mem_cam_status_0x6433aa40.bin` (`+0x00..+0x20`): `['0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0']` (`0` nonzero bytes).
     - `windows/camera_private/M3K2_20261208T225544Z_dump/mem_cam_status_0x6433aa40.bin` (`+0x00..+0x20`): `['0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0']` (`0` nonzero bytes).

2. **`FUN_63937a30` (`0x63937a30..0x63937ac6`, PA `0x0371a30..0x0371ac6`) exact bytes & disassembly:** `[Proven-from-firmware]`
   ```text
   0x63937a30 (PA 0x0371a30): 70b5       push {r4, r5, r6, lr}
   0x63937a32 (PA 0x0371a32): 8568       ldr r5, [r0, #8]          ; r5 = *([r0+8]) state struct
   0x63937a34 (PA 0x0371a34): 244b       ldr r3, [pc, #0x90]       ; GOT base delta -> 0x647538b4
   0x63937a36 (PA 0x0371a36): c468       ldr r4, [r0, #0xc]        ; r4 = *([r0+0xc]) mode table entry
   0x63937a38 (PA 0x0371a38): 95f88a66   ldrb.w r6, [r5, #0x68a]
   0x63937a3c (PA 0x0371a3c): 7b44       add r3, pc                ; r3 = GOT base (0x647538b4)
   0x63937a3e (PA 0x0371a3e): 06f08006   and r6, r6, #0x80         ; check movie-mode / alt flag bit 7
   0x63937a42 (PA 0x0371a42): f6b2       uxtb r6, r6
   0x63937a44 (PA 0x0371a44): 1eb1       cbz r6, #0x63937a4e
   0x63937a46 (PA 0x0371a46): a669       ldr r6, [r4, #0x18]       ; movie/alt primary drive code
   0x63937a48 (PA 0x0371a48): e469       ldr r4, [r4, #0x1c]       ; movie/alt secondary code
   0x63937a4a (PA 0x0371a4a): 0e60       str r6, [r1]
   0x63937a4c (PA 0x0371a4c): 02e0       b #0x63937a54
   0x63937a4e (PA 0x0371a4e): 6668       ldr r6, [r4, #4]          ; standard drive code
   0x63937a50 (PA 0x0371a50): 2469       ldr r4, [r4, #0x10]
   0x63937a52 (PA 0x0371a52): 0e60       str r6, [r1]
   0x63937a54 (PA 0x0371a54): 1460       str r4, [r2]
   ... (special-case clamps 0x63937a56..0x63937aba for [r1] <= 1 / [r5+#0x68c] bit0 / [r0+0x54]+0x2c -> writes 1 or 2 to [r1], 0 to [r2]) ...
   0x63937abc (PA 0x0371abc): 044a       ldr r2, [pc, #0x10]       ; 0x63937ad0 = 0x00004298
   0x63937abe (PA 0x0371abe): 9b58       ldr r3, [r3, r2]          ; GOT[0x64757b4c] -> 0x6433aa40 (cam_status)
   0x63937ac0 (PA 0x0371ac0): 1b69       ldr r3, [r3, #0x10]       ; *(0x6433aa50)
   0x63937ac2 (PA 0x0371ac2): 03b1       cbz r3, #0x63937ac6       ; skip if 0
   0x63937ac4 (PA 0x0371ac4): 0b60       str r3, [r1]              ; FINAL OVERRIDE of *r1 before return
   0x63937ac6 (PA 0x0371ac6): 70bd       pop {r4, r5, r6, pc}
   ```
   - **Notice:** `[r1]` is stored at `0x63937ac4` *after* all `[r5, #0x528]` / `[r5, #0x68c]` / `[r0, #0x54]` special-case overrides (`0x63937a56..0x63937aba`), so **`0x6433aa50` wins unconditionally when non-zero**, while `[r2]` is left untouched! `[Proven-from-firmware]`

3. **Caller & R15 Control Proof (`FUN_639526ac` @ `0x63953cfa` -> `0x63937910` -> `0x639336dc` -> `0x63933290`):** `[Proven-from-firmware]`
   - Exhaustive `BL` scan across `av-cam.bin` finds **exactly 1 direct `BL` caller** of `0x63937a30`: **`0x63953cfa`** inside `FUN_639526ac` (`r5 = 0x640e0998`). `[Proven-from-firmware]`
   ```text
   0x63953ce4 (PA 0x038dce4): 0df58462   add.w r2, sp, #0x420      ; r2 = sp+0x42c after adds #0xc
   0x63953ce8 (PA 0x038dce8): 3846       mov r0, r7                ; r0 = r7 (mode context obj)
   0x63953cea (PA 0x038dcea): 0df58661   add.w r1, sp, #0x430      ; r1 = sp+0x430 (out_mode)
   0x63953cee (PA 0x038dcee): 0c32       adds r2, #0xc             ; r2 = sp+0x42c (out_sub)
   0x63953cf0 (PA 0x038dcf0): 0023       movs r3, #0
   0x63953cf2 (PA 0x038dcf2): cdf83034   str.w r3, [sp, #0x430]
   0x63953cf6 (PA 0x038dcf6): cdf82c34   str.w r3, [sp, #0x42c]
   0x63953cfa (PA 0x038dcfa): e3f799fe   bl #0x63937a30            ; populates [sp+0x430] (mode), [sp+0x42c]
   0x63953cfe (PA 0x038dcfe): 95f8f93a   ldrb.w r3, [r5, #0xaf9]   ; 0x640e1491 (mode-update enable)
   0x63953d02 (PA 0x038dd02): 53b1       cbz r3, #0x63953d1a       ; else "Mode cannot update: minfo=%d, pin=%d, omit=%d"
   0x63953d04 (PA 0x038dd04): dff8f019   ldr.w r1, [pc, #0x9f0]    ; r1 = 0x64356498 after add r1, pc
   0x63953d08 (PA 0x038dd08): 3846       mov r0, r7
   0x63953d0a (PA 0x038dd0a): ddf83024   ldr.w r2, [sp, #0x430]    ; overwritten driver mode code
   0x63953d0e (PA 0x038dd0e): 7944       add r1, pc
   0x63953d10 (PA 0x038dd10): ddf82c34   ldr.w r3, [sp, #0x42c]
   0x63953d14 (PA 0x038dd14): e3f7fcfd   bl #0x63937910
   ```
   - Inside `FUN_63937910` (`0x63937910..0x63937a00`): `[Proven-from-firmware]`
     - `0x63937914..0x6393791a`: saves `sb = r2` (mode), `sl = r3` (sub), `r8 = r1` (`0x64356498`), `r6 = r0` (`r7`).
     - `0x6393797a..0x63937984`: loads `ldr.w r7, [r1, #0x568]` (`[r0+8] + 0x568`, APS-C/S35 active flag), normalizes `r7 = (r7 != 0) ? 1 : 0`.
     - `0x639379e0..0x639379fc`: stores `{r4, r7}` onto `[sp+0, sp+4]`, restores `r1 = sb` (the mode from `0x6433aa50`), `r2 = sl`, `r3 = r5`, `r0 = r6`, `[sp+0x14] = r8`, and calls `bl #0x639336dc`.
   - **R15 Control proving `[r1]` = 4K movie driver mode code:** `[Proven-from-firmware]`
     - When `4K` movie live runs in FF (`A0` active row `28` `0x1f`, APS-C row `25` `0x4d`, as verified in `HEIGHT_SOURCE_TRACE.md` and `M3K2_20261208T225544Z_dump`), the drive-mode selector `[r1]` enters `0x63937910(..., r2=0x1f/0x4d, ...)` -> `0x639336dc` -> `0x63933290`, where `str r0, [r4]` (`0x639332cc`) writes the final mode code (`0x1f` FF / `0x4d` APS-C, after `0x63d42290`) to `[r4]` (`0x64356498`). Downstream runtime lookup `0x63cecfe6` resolves `0x1f -> row 28` (`rt_t14` `6000x3376`, `t18[28]` line period `3734`), and FE selector `0x637872c4` resolves `0x1f, sub=10/25 -> FE[10]/[26]` (`3156x3376` / `3164x3376` per sub-channel). Replacing `[r1]` at `0x63937ac4` via `*(0x6433aa50)` injects an arbitrary `u32` mode code directly into `sb -> r1` of `0x639336dc`.

---

### A.2 Ordering Relative to APS-C/S35 Remap (`0x63d42290`)

`0x6433aa50` lands **BEFORE** the APS-C/S35 remap `0x63d42290`. `[Proven-from-firmware]`

Proof chain from `0x639379fc` (`bl #0x639336dc`):
1. `0x639336dc`: saves `r8 = r1` (the `0x6433aa50` mode), loads `r1 = [sp, #0x58]` (which is `r7`, the APS-C/S35 flag `( [ [r0+8] + 0x568 ] != 0 )` pushed at `0x639379e0` + `0x54` callee push), and switches at `0x63933726` via `tbh [pc, r2, lsl #1]` on `r2 = ubfx([r3, #0x68a], #2, #5)`: `[Proven-from-firmware]`
   - `case 0` (`0x63933764`) -> `0x63933aca` -> `0x639335e4` / `0x63933538` -> **`bl #0x63933290`**
   - `case 1` (`0x639337c6`) -> `0x63933f68`
   - `case 2` (`0x639337da..0x639338ea`): calls `0x637cad08(r0, r1, r2=r8, r3=fp, [sp]=1)`; `tbb` (`0x63933866`) dispatches to `0x63933a08`/`0x63933a12` (`bl #0x63933a90`/`0x63933a9e` -> `0x639335e4`/`0x639335bc`) or `0x63933920`/`0x63933928`, while `bhi 0x639338b8 -> 0x63933f5a` handles default.
   - `case 20 (0x14)` (`0x639338ea`): calls `0x637cad08(r0, r1, r2=r8, r3=fp, [sp]=0)` -> `tbb` (`0x63933906`) dispatches `0x63933914` (`0x63933a08`) / `0x6393391a` (`0x63933a12`) -> `0x639335bc` (`0x639335d4: bl #0x63933290`).
2. Inside `0x63933290` (`PA 0x036d290`, entered from both `0x63933538` @ `0x63933556` and `0x639335bc` @ `0x639335d4`, passing `[sp+0x48] = APS-C flag` and `r0 = r8` mode): `[Proven-from-firmware]`
   ```text
   0x639332ac (PA 0x036d2ac): 9df84820   ldrb.w r2, [sp, #0x48]    ; APS-C/S35 flag
   ...
   0x639332c0 (PA 0x036d2c0): 0ab1       cbz r2, #0x639332c6       ; skip if APS-C OFF
   0x639332c2 (PA 0x036d2c2): 0ef0e5f7   bl #0x63d42290            ; APS-C mode remap(r0) -> r0
   0x639332c6 (PA 0x036d2c6): 814b       ldr r3, [pc, #0x204]
   0x639332c8 (PA 0x036d2c8): 84f805a0   strb.w sl, [r4, #5]
   0x639332cc (PA 0x036d2cc): 2060       str r0, [r4]              ; stores REMAP(0x6433aa50)
   ```
3. **Remap table `0x63d42290` (`PA 0x077c290`):** `[Proven-from-firmware]`
   - If APS-C/S35 is **ON** (`[sp, #0x48] != 0`):
     `0x01->0x30`, `0x03->0x31`, `0x05->0x32`, `0x07->0x33`, `0x08->0x58`, `0x0a->0x36`, `0x0b->0x35`, `0x10->0x3c`, `0x12->0x3f`, **`0x13->0x4c`**, **`0x1f->0x4d`**, `0x37->0x38`, `0x39->0x3a`, **`0x44->0x45`**, `0x46->0x59`, `0x47->0x5a`, `0x54->0x56`, `0x55->0x57`, `0x5b->...`, `0xa8->0xa9`.
   - Values **`0x4c`, `0x4d`, `0x32`, `0x33`, `0x59`, `0x45`, `0xac`, `0xaf`** are **identity-mapped** under `0x63d42290` (safe whether APS-C is ON or OFF).
   - Values **`0x13` (`5012x2820`), `0x44` (`2000x1332`), `0x1f` (`6000x3376`)** are **only reachable with APS-C/S35 = OFF** via `0x6433aa50`.

---

### A.3 Mode Resolution & FE Record (`0x637872c4`) Constraint

All 47 valid driver-mode codes are listed in `ID_LIST` @ `0x63e20978` (`PA 0x085a978`, searched by `0x63cecfe6` -> `row 0..46`, returning `0xff` on miss): `[Proven-from-firmware]`
- `ID_LIST[0..46]`:
  `0x01, 0x12, 0x08, 0x66, 0x0a, 0x03, 0xa8, 0x55, 0x30, 0x3f, 0x58, 0x67, 0x36, 0x31, 0xa9, 0x57, 0x44, 0x45, 0x05, 0x07, 0x46, 0x32, 0x33, 0x59, 0x4c, 0x4d, 0x13, 0x89, 0x1f, 0x0f, 0x0b, 0x37, 0x50, 0x68, 0x4e, 0x35, 0x38, 0x51, 0x69, 0x4f, 0x2f, 0xac, 0xb0, 0xc6, 0xaf, 0xb3, 0xc9`.

**Critical FE-Selector (`0x637872c4`) sub-channel gate discovered:** `[Proven-from-firmware]`
- Every `FE` record in `0x63e0a318 + n*0x540` (`30` records verified statically) matches ONLY specific values of `[r0, #8]` (`sub`):
  - `0x6394c5b0 -> bl #0x6377979c`: when `r4 == 0`, calls `0x637872c4` with `sub = 0`, fallback `sub = 1`. When `r4 != 0` (`0x637797e4`), calls `0x637872c4` with `sub = 0xa (10)` and (if `[FE+0xf2] == 0`) `sub = 0x19 (25)`! (`r4` in `0x6394c5b0` selects streaming FE vs non-streaming/bypass).
  - `0x63954f2c -> bl #0x6377985c` (`r7 = 0x640e0998`, same structure as `FUN_639526ac`): **UNCONDITIONALLY** calls `0x637872c4` with `sub = 0xa (10)` at `0x63779884` and `sub = 0x19 (25)` at `0x637798ac` — returning `NULL` (`0`) if `sub=10` misses!
- **Only `7` mode codes** in `ID_LIST` have `sub = 10/25` records in `0x637872c4`: `0x1f`, `0x89`, `0x13`, `0x4c`, `0x4d`, `0x46`, `0x59`. All others return **`NULL` (`0`)** if queried with `sub = 10/25` (`0x44`, `0x45`, `0x05`, `0x07`, `0x32`, `0x33` require `sub = 0`; `0xac`, `0xaf`, `0x0b` require `sub = 1`). `[Proven-from-firmware]`

---

### A.4 Track A Candidate Mode Table (`M3K2_20261208T225544Z_dump` + `av-cam.bin`)

`rt_t14` layout (`mem_rt_t14_0x64200000.bin`, `47 * 120` B): `+0x00=code`, `+0x04=w1` (`0` or `3`), `+0x08=H_val`, `+0x0c=V_total`, `+0x30=t14_W`, `+0x34=bpp`, `+0x50=t14_H`.
`rt_t18` layout (`mem_rt_t18_0x641fece8.bin`, `47 * 52` B): `+0x04=h4` (`u16`), `+0x08=u16[4]` (not `V`), `+0x18=t18_V` (`u16[12]`).
`FE[n]` (`0x63e0a318 + n*0x540`): `+0x10/+0x12` = active `(W, H)`, `+0x44` = `u16` alt/crop width, `+0xf2` = `u8` dual-channel veto flag. `[Proven-from-firmware]` `[Proven-from-camera]`

| Write (`0x6433aa50`) | Row | `w1` | APS-C (`0x63d42290`) | `rt_t14` W x H | `t14` `H` / `V` | `t18` (`t18_V`, `h4`) | FE Selector `0x637872c4` (`sub`) | `FE` Active W x H | Freeze-Safe (`H_lines <= 3376`) | Stage-H-Safe (`H == 2160`) | Notes / Verdict `[Proven-from-firmware]` / `[Proven-from-camera]` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **`0x1f`** (baseline FF 4K) | `28` | `3` | `0x4d` | `6000 x 3376` | `525 / 2860` | `2860, 3734` | `s10->FE[10]`, `s25->FE[26]` | `3156x3376` / `3164x3376` (`f2=0`) | **Yes (`3376`)** | Scaling `->2160` (`A0`) | Stock FF 4K baseline (`FE[10]/[26]`). `[Proven-from-camera]` |
| **`0x4c`** | `24` | `3` | **`0x4c`** | **`3840 x 2160`** | `455 / 2640` | `2640, 3236` | `s10->FE[16]`, `s25->FE[18]` | `2164x2160` / `2188x2160` (`f2=0`) | **Yes (`2160`)** | **Yes (`2160`)** | **SAFEST FIRST CAMERA TEST**: `1:1` S35 4K `3840x2160` native height, `w1=3` SLVS, `sub=10/25`, APS-C invariant. `[Inferred]` |
| **`0x4d`** (baseline APS-C 4K) | `25` | `3` | `0x4d` | `3840 x 2160` | `455 / 3300` | `3300, 3236` | `s10->FE[16]`, `s25->FE[18]` | `2164x2160` / `2188x2160` (`f2=0`) | **Yes (`2160`)** | **Yes (`2160`)** | Stock APS-C 4K (`24p`/`30p`-tier `V=3300`). `[Proven-from-firmware]` |
| **`0x13`** | `26` | `3` | `0x4c` | **`5012 x 2820`** | `440 / 2730` | `2730, 3129` | `s10->FE[20]`, `s25->FE[2]` | `2746x2820` / `2714x2820` (`f2=0`) | **Yes (`2820`)** | No (`2820`) | Best non-`0x4c` test (requires **APS-C OFF**). `16:9` `6bpp`, `w1=3`, `sub=10/25`; note Stage-H clamp if height not rescaled to `2160`. |
| **`0x44`** | `16` | `0` | `0x45` | **`2000 x 1332`** | `420 / 2860` | `1430, 2987` | **`s0->FE[28]` ONLY** | `2000x1332` (`f2=1`) | **Yes (`1332`)** | No (`1332`) | **FF 3:2 LV/binning (`sub=0` only!)**: `0x637872c4` returns **`NULL`** for `sub=10/25` (`0x63954f2c`), and `w1=0` (non-4K SLVS). High chance of clean rejection/fallback unless `r4==0` path runs. |
| **`0x45`** | `17` | `0` | `0x45` | `1312 x 872` | `525 / 2288` | `1144, 3734` | `s0->FE[11]` ONLY | `1312x872` (`f2=1`) | Yes (`872`) | No (`872`) | APS-C 3:2 LV, `sub=0` only (`NULL` on `sub=10/25`). |
| **`0x05` / `0x07`** | `18/19` | `0` | `0x32/0x33` | `2000 x 1124` | `455 / 2640,3300` | `1320/1650, 3236` | `s0->FE[12]` ONLY | `2000x1124` (`f2=1`) | Yes (`1124`) | No (`1124`) | FF 1080p readout (`sub=0` only; `NULL` on `sub=10/25`). |
| **`0x46`** | `20` | `0` | `0x59` | `2000 x 1124` | `455 / 1320` | `660, 3236` | `s10->FE[6]`, `s25->FE[1]` | `1242x1124` / `1238x1124` (`f2=0`) | Yes (`1124`) | No (`1124`) | FF 1080p HFR/120p (`sub=10/25` valid, `w1=0`). |
| **`0x59`** | `23` | `0` | `0x59` | `1920 x 1080` | `455 / 1320` | `660, 3236` | `s10->FE[8]`, `s25->FE[13]` | `1208x1080` (`f2=0`) | Yes (`1080`) | No (`1080`) | APS-C 1080p HFR (`sub=10/25` valid, `w1=0`). |
| **`0x32` / `0x33`** | `21/22` | `0` | `0x32/0x33` | `1920 x 1080` | `455 / 2640,3300` | `1320/1650, 3236` | `s0->FE[5]` ONLY | `1920x1080` (`f2=1`) | Yes (`1080`) | No (`1080`) | APS-C 1080p (`sub=0` only). |
| **`0x89`** | `27` | `3` | `0x4c` | `6000 x 3376` | `1 / 1` | `1, 8` | `s10->FE[10]`, `s25->FE[26]` | `3156x3376` / `3164x3376` (`f2=0`) | Yes (`3376`) | No | **DANGER**: `H=1, V=1` sentinel timing! Avoid. |
| **`0x0b` / `0x37` / `0x50`** | `30-32` | `0` | `0x35/0x38/0x50` | **`2000 x 4000`** | `1120 / 4500` | `2250, 7965` | **`s1->FE[22]` ONLY** | `2000x4000` (`f2=1`) | **NO (`4000 > 3376`)** | No (`4000`) | Exceeds `3376` active lines & `sub=1` only -> freeze risk. |
| **`0xac`** | `41` | `0` | `0xac` | **`6000 x 4000`** | `800 / 1` | `0, 5689` | **`s1->FE[4]` ONLY** | `6000x4000` (`f2=1`) | **NO (`4000 > 3376`)** | No (`4000`) | **DO NOT USE**: Full still single-frame (`V=1`, `t18_V=0`, `4000 > 3376`, `sub=1` only). |
| **`0xaf`** | `44` | `0` | `0xaf` | `3936 x 2624` | `800 / 1` | `0, 5689` | **`s1->FE[29]` ONLY** | `3936x2624` (`f2=1`) | Yes (`2624`) | No (`2624`) | Still-capture single-frame (`V=1`, `t18_V=0`, `sub=1` only). |

**Additional Track A Notes `[Proven-from-firmware]`:**
- In `0x639336dc`, when `r2 == 2` (`0x63933842`) or `r2 == 20` (`0x639338ea`), `0x63933858`/`0x639338fc` calls `bl #0x637cad08` with `r2 = r8` (`0x6433aa50` mode), and if `0x637cad08` returns `1..4` it dispatches via `tbb` (`0x63933866`/`0x63933906`) into `0x63933a08`/`0x63933a12` -> `0x639335bc` -> `0x63933290` -> `bl #0x63d42290`. Every reachable branch that writes `[r4]` (`0x64356498`) goes through `0x63933290` (`0x63d42290` before `str r0, [r4]`).
- **Flagged Safest First Camera Test:** Write **`0x4c`** (`76`) to `0x6433aa50` while in `4K` movie live (`FF`, Stage H untouched). Why: (1) proves end-to-end that `0x6433aa50` steers `FUN_639526ac` on live hardware (`FF` should switch from `0x1f` `6000x3376` to `0x4c` `3840x2160` APS-C crop — immediately observable in FOV and `0x64356498`); (2) matches `w1=3` SLVS mode, `sub=10/25` FE tables (`FE[16]/[18]`), `2160 <= 3376` lines, and exact `Stage-H` height (`2160`); (3) completely APS-C invariant (`0x4c->0x4c`). Once `0x4c` proves the `0x6433aa50` lever works cleanly, `0x13` (`5012x2820`, APS-C OFF) tests a non-stock `w1=3`, `sub=10/25`, `<=3376`-line sensor window. `[Proven-from-firmware]` `[Inferred]`

---

## Track B: `3240x2160` / `1620x1080` (3:2 Canvas) Reachability

### B.1 `buf_sel` (`0x63caf9a2`) and `DMM_0 / DMM_1 / DMM_2` Verification

1. **`buf_sel` (`0x63caf9a2..0x63caf9f4`, `PA 0x06e99a2..0x06e99f4`):** `[Proven-from-firmware]`
   - Inputs: `r1` (`6` = active YUV canvas selector; any other `r1` branches at `0x63caf9a6` -> `movs r0, #0`), **`r2` = aspect index** (`0` = 4:3, **`1` = 3:2**, else = 16:9), `r3` = `[r7, #0x20]` (`u16`), and `[sp]` loaded into `r0` at `0x63caf9a4` = `[r7, #0x22]` (`u16`).
   - Exact disassembly (`0x63caf9a2..0x63caf9f4`):
     ```text
     0x63caf9a2 (PA 0x06e99a2): 0629       cmp r1, #6
     0x63caf9a4 (PA 0x06e99a4): 0098       ldr r0, [sp]              ; r0 = [r7, #0x22]
     0x63caf9a6 (PA 0x06e99a6): 1ed1       bne #0x63caf9e6           ; !=6 -> return 0
     0x63caf9a8 (PA 0x06e99a8): 12b1       cbz r2, #0x63caf9b0       ; r2==0 -> 4:3 (returns 2 or 5)
     0x63caf9aa (PA 0x06e99aa): 012a       cmp r2, #1
     0x63caf9ac (PA 0x06e99ac): 12d1       bne #0x63caf9d4           ; r2!=0,1 -> 16:9 (returns 1 or 4)
     0x63caf9ae (PA 0x06e99ae): 08e0       b #0x63caf9c2             ; r2==1 -> 3:2 (returns 3 or 6)
     ...
     0x63caf9c2 (PA 0x06e99c2): b3f5f06f   cmp.w r3, #0x780          ; [r7, #0x20] <= 1920?
     0x63caf9c6 (PA 0x06e99c6): 12d9       bls #0x63caf9ee           ; yes -> mov r0, r1 (returns 6)
     0x63caf9c8 (PA 0x06e99c8): b0f5f06f   cmp.w r0, #0x780          ; [r7, #0x22] > 1920?
     0x63caf9cc (PA 0x06e99cc): 8cbf       ite hi
     0x63caf9ce (PA 0x06e99ce): 0320       movhi r0, #3              ; returns 3 (1620x1080)
     0x63caf9d0 (PA 0x06e99d0): 0620       movls r0, #6              ; returns 6 (3240x2160)
     0x63caf9d2 (PA 0x06e99d2): 7047       bx lr
     ...
     0x63caf9d4..0x63caf9e4: ; r2==2 (16:9): [r7,#0x20]>1920 && [r7,#0x22]>1920 -> 1, else 4
     ```
   - Summary of `r1 == 6`: when **`r2 == 1` (`3:2`)**, `buf_sel` returns index **`3`** (`1620x1080`) if both `[r7, #0x20]` and `[r7, #0x22]` exceed `0x780` (`1920`), and index **`6`** (`3240x2160`) if either is `<= 1920`. Both `[3]` and `[6]` are reachable **only** when `r2 == 1`. `[Proven-from-firmware]`

2. **All Three `DMM` Table References & Exact `.rodata` Entries:** `[Proven-from-firmware]`
   - Call sites reading `r2` from `[r7, #0x2e]` / `[r5, #0x2e]`, calling `bl #0x63caf9a2`, and indexing `DMM_0 / DMM_1 / DMM_2` (24 bytes/entry):
     - **`DMM_0` (`0x63de8e78`, `PA 0x0822e78`)**: called at `0x63737e2c..0x63737e4e` (`VdfInputCmdUpdateYuv::Execute`; `0x63737e2e: 97f82e20 ldrb.w r2, [r7, #0x2e]`, `0x63737e44: 7b44 add r3, pc -> 0x63de8e78`).
     - **`DMM_1` (`0x63de8f20`, `PA 0x0822f20`)**: called at `0x6373c9a0..0x6373c9ba` (`VDF::rc_resize_prm_gen`; `0x6373c9a2: 95f82e20 ldrb.w r2, [r5, #0x2e]`, `0x6373c9ba: 7b44 add r3, pc -> 0x63de8f20`).
     - **`DMM_2` (`0x63de8fc8`, `PA 0x0822fc8`)**: called at `0x6373df0a..0x6373df22` (`0x6373dec4`; `0x6373df0e: 95f82e20 ldrb.w r2, [r5, #0x2e]`, `0x6373df22: 7b44 add r3, pc -> 0x63de8fc8`).
   - Exact bytes of all 7 entries (`[0..6]`, identical across `DMM_0`, `DMM_1`, `DMM_2`):
     - `[0]` (`0x63de8e78`): `w=640, h=480, stride=640, h2=480, f4=0x0, f5=0x240b2e`
     - `[1]` (`0x63de8e90`): `w=1920, h=1080, stride=1920, h2=1080, f4=0x0, f5=0x50b3f` (16:9 HD)
     - `[2]` (`0x63de8ea8`): `w=1440, h=1080, stride=1472, h2=1080, f4=0x0, f5=0x50b3f` (4:3 HD)
     - `[3]` (`0x63de8ec0`): **`w=1620, h=1080, stride=1664, h2=1080, f4=0x0, f5=0x50b3f`** (3:2 HD)
     - `[4]` (`0x63de8ed8`): `w=3840, h=2160, stride=3840, h2=2160, f4=0x1, f5=0x299` (16:9 4K)
     - `[5]` (`0x63de8ef0`): `w=2880, h=2160, stride=2880, h2=2160, f4=0x1, f5=0x299` (4:3 4K)
     - `[6]` (`0x63de8f08` / `0x63de8fb0` / `0x63de9058`): **`a80c0000 70080000 c00c0000 70080000 01000000 99020000`** = **`w=3240, h=2160, stride=3264, h2=2160, f4=0x1, f5=0x299`** (3:2 4K)

---

### B.2 Backward Trace of `r2` (`[r7, #0x2e]`), `ExlHelper`, and `SA_PARAM_ASPECT_RATIO_SET_FIELD`

1. **Origin of `[r7, #0x2e]` (`+0x2e` of `PIN_YC_IMAGE_SIZE_INFO`):** `[Proven-from-firmware]`
   - `VdfInputCmdUpdateYuv::Execute` (`0x63737e2e`) receives `r7 = [obj + 0x20]` -> `0x63ca6390(..., r1=0)` -> `0x6371d5c8` -> `0x63722780(r1=0)` -> **`SystemCmdSysv::Execute` (`0x6374eeac`)** handling IPC **`msg_id == 0xd1`** (`0x6374ef76: cmp r7, #0xd1; beq.w #0x63750220`, logging `"[VDF] DEBUG UPDATE_YUV size_x =%d, size_y = %d, aspect = %x"`).
   - At `0x63750220..0x637502dc`:
     ```text
     0x63750220 (PA 0x018a220): b0f802c0   ldrh.w ip, [r0, #2]         ; aspect from MsgAccessorIf IPC msg
     0x637502dc (PA 0x018a2dc): 8df822c4   strb.w ip, [sp, #0x422]     ; +0x2e of sp+0x3f4 (PIN_YC_IMAGE_SIZE_INFO)
     ```
   - Thus `+0x2e` is **populated transiently on the task stack from the `msg_id 0xd1` IPC packet** sent by the middleware/UI (`libmpr.so` / VDF host), not from a static `.data`/`.bss` table. `[Proven-from-firmware]`

2. **`ExlHelper` (`0x637804b4 / 0x63780900`):** `[Proven-from-firmware]`
   - `0x637804b4: 0025 movs r5, #0` ... `0x637804c4: 6564 str r5, [r4, #0x44]` hardcodes the struct field `[r4, #0x44]` to **`0`** in `.text`.
   - `0x63780900` reads `[r5, #0x44]` and writes the EXIF metadata ratio (`16/9`) to `0x640ca490`; it does **not** drive `VdfInputCmdUpdateYuv` or `[r7, #0x2e]`. `[Proven-from-firmware]`

3. **`SA_PARAM_ASPECT_RATIO_SET_FIELD` (`0x635dbc48`):** `[Proven-from-firmware]`
   ```text
   0x635dbdd6 (PA 0x0015dd6): 93f82e20   ldrb.w r2, [r3, #0x2e]
   0x635dbdda (PA 0x0015dda): 12b1       cbz r2, #0x635dbde2        ; allow 0 (4:3)
   0x635dbddc (PA 0x0015ddc): 022a       cmp r2, #2
   0x635dbdde (PA 0x0015dde): 28d1       bne #0x635dbe32            ; REJECT 1 (3:2) -> error abort!
   ```
   Even if `msg_id 0xd1` supplied `aspect = 1`, `SA_PARAM_ASPECT_RATIO_SET_FIELD` explicitly **aborts** on `1` unless `.text` at `0x635dbddc/0x635dbdde` is patched. `[Proven-from-firmware]`

4. **`VDF::set_vph_input_info_qfhd` (`0x6373f228`) RAM table `0x646e70c4`:** `[Proven-from-firmware]`
   - At `0x6373f302`, `ldr r2, [r7, r3]` points to `.data` table `0x646e70c4` (3 x 20-byte entries): `[0] 3840x2160` (`0xf00x0x870`), `[1] 1920x1080` (`0x780x0x438`), `[2] 1280x720` (`0x500x0x2d0`). No `3240` entry exists here either. `[Proven-from-firmware]`

---

### B.3 Downstream `IMOLA` Width Verification (`FUN_639f44ec` & `0x63e389d8`)

1. **`FUN_639f44ec` (`0x639f4550..0x639f4570`, `PA 0x042e550..0x042e570`):** `[Proven-from-firmware]`
   ```text
   0x639f4550 (PA 0x042e550): 336a       ldr r3, [r6, #0x20]
   0x639f4552 (PA 0x042e552): 063b       subs r3, #6
   0x639f4554 (PA 0x042e554): 032b       cmp r3, #3
   0x639f4556 (PA 0x042e556): 05d8       bhi #0x639f4564
   0x639f4558 (PA 0x042e558): 4ff4f063   mov.w r3, #0x780          ; 1920
   0x639f455c (PA 0x042e55c): 2380       strh r3, [r4]
   0x639f455e (PA 0x042e55e): 4ff48763   mov.w r3, #0x438          ; 1080
   0x639f4562 (PA 0x042e562): 04e0       b #0x639f456e
   0x639f4564 (PA 0x042e564): 4ff47063   mov.w r3, #0xf00          ; HARDCODED 3840
   0x639f4568 (PA 0x042e568): 2380       strh r3, [r4]
   0x639f456a (PA 0x042e56a): 4ff40763   mov.w r3, #0x870          ; HARDCODED 2160 (Stage-H)
   0x639f456e (PA 0x042e56e): 6380       strh r3, [r4, #2]
   ```
   `0x639f4564` hardcodes encoder output width `3840` (`0xf00`) right alongside `0x639f456a` (`2160` / `0x870`). `[Proven-from-firmware]`

2. **`IMOLA` `.rodata` Table `0x63e389d8` & Exhaustive `3240` Negative Search:** `[Proven-from-firmware]`
   - Scanning all `0xa8` (`168`) 40-byte entries (`0x1a40` bytes) of `0x63e389d8` yields distinct `(w, h)` pairs at `+0x18/+0x1a`:
     `[(320, 180), (480, 270), (640, 360), (800, 480), (960, 540), (1280, 720), (1440, 540), (1920, 540), (1920, 1080), (3840, 2160)]`.
   - Raw `u16` `3240` (`0x0ca8`) hits inside `0x63e389d8..+0x1a40`: **`0`** (`[]`).
   - Exhaustive scan of all `18,449,784` bytes of `av-cam.bin` for `u16 3240` (`0x0ca8`) within `±16` bytes of `u32 2160` or `1080` yields **exact 3 hits — exclusively `DMM_0[6]` (`0x63de8f08`), `DMM_1[6]` (`0x63de8fb0`), and `DMM_2[6]` (`0x63de9058`)**. `[Proven-from-firmware]`

### B.4 Track B Final Verdict

`NEEDS .text/libmpr — 0x63750220 / 0x635dbdd6 / 0x63caf9a2 / 0x639f4564` `[Proven-from-firmware]`
- Even though `DMM_0/1/2[6]` (`3240x2160`) exists in `.rodata`, pure `/dev/mem` `.data`/`.bss` writes cannot inject `aspect = 1` across `msg_id 0xd1` (`0x63750220`), bypass `SA_PARAM_ASPECT_RATIO_SET_FIELD` (`0x635dbdd6`), or override `IMOLA`'s hardcoded `3840` width (`0x639f4564`) and `168`-entry table (`0x63e389d8`). Reaching `3240x2160` requires `.text` patching (or `libmpr.so` + `.text` hook) alongside any height/canvas work.
