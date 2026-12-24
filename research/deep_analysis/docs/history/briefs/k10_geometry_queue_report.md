# k10 Geometry & Queue Analysis Report

**Scope & Verification Basis:** Read-only static disassembly and cross-referencing of the three stock firmware artifacts (all SHA-256 verified):
- `av-cam.bin`: `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (18,449,784 B; base `VA 0x635c6000`; `file_offset = VA - 0x635c6000`; SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`)
- `dataflowInfraFramework.so`: `/home/brennan/a7iii/nflasha15_ext/lib/dataflowInfraFramework.so` (ELF32 `PT_LOAD` `p_off == p_va` starting at `0x0`; SHA-256 `ad77c2ffd1497d919b401c0d8582eb5fad4c0cf807e109e1ec3fa87adc389780`)
- `libmpr.so`: `/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so` (SHA-256 `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`; unchanged reference pin)

Every claim is tagged **`[Proven-from-firmware]`** or **`[Inferred]`**. Where binary evidence contradicts a premise in Q3 or Q4, the report explicitly documents the discrepancy.

---

## Q1 — Complete `ImageSizeInfo` Struct (`+0x18..+0x2a` and Surrounding Fields)

### 1.1 Struct Base Offset & `dataflowInfraFramework.so` <-> `av-cam.bin` Equivalence `[Proven-from-firmware]`

In `dataflowInfraFramework.so`, `C_DataflowInfra_Entry_ImageSizeInfo` wraps a `0x3c`-byte (`15`-word) `DataflowInfra_StdYc::PIN_YC_IMAGE_SIZE_INFO` payload starting at **`Entry + 0x14`**:
- `SetData_All` (`0x23370`) and `GetData_All` (`0x23392`) copy 15 words (`0x3c` B) to/from `r0 + 0x14`.
- In `av-cam.bin`, the identical methods sit at `VA 0x63d8cd96` (`file 0x7c6d96`) and `VA 0x63d8cdb8` (`file 0x7c6db8`), both executing `add.w r6, r0, #0x14` and copying 15 words (`0x3c` B).
- Therefore, **`Entry_offset = payload_offset + 0x14`** across both binaries `[Proven-from-firmware]`.

Preceding fields in `PIN_YC_IMAGE_SIZE_INFO` (verified from `dataflowInfraFramework.so` `0x233b4..0x23466` and `av-cam.bin` `0x63d8cdda..0x63d8ce34`):

| Payload Off | Entry Off | Type | `dataflowInfraFramework.so` Symbol (`VA`) | `av-cam.bin` Setter (`VA` / `file`) | Notes |
|---:|---:|:---:|---|---|---|
| `+0x00` | `+0x14` | `u8` | `SetData_ImageAttach` (`0x233b4`) | `0x63d8cdda` (`0x7c6dda`) | `strb r1, [r0, #0x14]` |
| `+0x04` | `+0x18` | `u32` | `SetData_UnitType` (`0x233c6`) | `0x63d8cde2` (`0x7c6de2`) | `str r1, [r0, #0x18]` |
| `+0x08` | `+0x1c` | `u16` | `SetData_UnitHandle` (`0x233d8`) | `0x63d8cdf4` (`0x7c6df4`) | `strh r1, [r0, #0x1c]` |
| `+0x0c` | `+0x20` | `u32` | `SetData_UnitDataOffset` (`0x233ea`) | `0x63d8ce06` (`0x7c6e06`) | `str r1, [r0, #0x20]` |
| `+0x10` | `+0x24` | `u8` | `SetData_ExposureTime` (`0x233fc`) | `0x63d8ce18` (`0x7c6e18`) | `strb r1, [r0, #0x24]` |
| `+0x11` | `+0x25` | `u8` | `SetData_ExposePicDelay` (`0x23412`) | `0x63d8ce22` (`0x7c6e22`) | `strb r1, [r0, #0x25]` |
| `+0x12` | `+0x26` | `u8` | `SetData_ScenarioEnd` (`0x23428`) | *(not in setter block)* | `strb r1, [r0, #0x26]` in `.so` |
| `+0x13` | `+0x27` | `u8` | `SetData_Mirror` (`0x2343e`) | *(not in setter block)* | `strb r1, [r0, #0x27]` in `.so` |
| `+0x14` | `+0x28` | `u16` | `SetData_RecordSizeX` (`0x23454`) | `0x63d8ce2c` (`0x7c6e2c`) | `strh r1, [r0, #0x28]` |
| `+0x16` | `+0x2a` | `u16` | `SetData_RecordSizeY` (`0x23466`) | `0x63d8ce34` (`0x7c6e34`) | `strh r1, [r0, #0x2a]` |

### 1.2 The 10 Contiguous `u16` Geometry Fields (`Payload +0x18..+0x2a` / `Entry +0x2c..+0x3e`) `[Proven-from-firmware]`

In `av-cam.bin`, the 10 halfword setters at `0x63d8ce3c..0x63d8cede` (`file 0x7c6e3c..0x7c6ede`, each followed by its `GetData_*` getter) match 1:1 with `dataflowInfraFramework.so` `0x23478..0x2351a`. Downstream, `0x636898d0` (`file 0x0c38d0`) copies `ImageSizeInfo` fields into `m_start_param + 0x2c..+0x3e` (`[r4, #0]` = `m_start_param + 0x2c`), `0x6368a8fc` (`file 0x0c48fc`) logs every field with `[CODEC V   ]`, and `0x639f12bc` (`file 0x42b2bc`, `create_imola_enc_start_param`, reading the codec object at `r5 + 0x76c`, so `r5 + 0x798 = +0x2c`) maps a subset into the Imola IPC start struct (`r4 = start_ipc`):

| Payload Off | Entry Off | Type | Field Name (`C_DataflowInfra_Entry_ImageSizeInfo` `.so` VA) | `av-cam.bin` Setter (`VA`) | `0x6368a8fc` Log String (`VA`) | `0x639f12bc` Consumer (`start_ipc`) | Semantic Role |
|---:|---:|:---:|---|---|---|---|---|
| `+0x18` | `+0x2c` | `u16` | `CanvasSizeX` (`0x23478`) | `0x63d8ce3c` | `canvas_size_x` (`0x63eb9d89`) | `0x639f135c`: `ldrh.w r3,[r5,#0x798]` -> `str r3,[r4,#0x1c]` (`InputBufferWidth` in `[ENCHANDLER]ImolaEncStart` `[Inferred]`) | Buffer width / line stride `[Proven-from-firmware]` |
| `+0x1a` | `+0x2e` | `u16` | `CanvasSizeY` (`0x2348a`) | `0x63d8ce4e` | `canvas_size_y` (`0x63eb9dba`) | Not read by `0x639f12bc` | Buffer height `[Proven-from-firmware]` |
| `+0x1c` | `+0x30` | `u16` | `ValidOffsetX` (`0x2349c`) | `0x63d8ce60` | `valid_offset_x` (`0x63eb9deb`) | `0x639f1334..42`: if `[r5,#0x79c]!=0` (`X\|Y`), writes `[r5,#0x79c]` (`u16`) -> `str r3,[r4,#0xc]` & sets `[r4,#9]=1` (`InputCropEnable`, `InputCropHOffset` `[Inferred]`) | Crop origin X `[Proven-from-firmware]` |
| `+0x1e` | `+0x32` | `u16` | `ValidOffsetY` (`0x234ae`) | `0x63d8ce72` | `valid_offset_y` (`0x63eb9e1c`) | `0x639f1344..48`: if `[r5,#0x79c]!=0`, `ldrh r3,[r5,#0x79e]` -> `str r3,[r4,#0x10]` (`InputCropVOffset` `[Inferred]`) | Crop origin Y `[Proven-from-firmware]` |
| `+0x20` | `+0x34` | `u16` | `ValidSizeX` (`0x234c0`) | `0x63d8ce84` | `valid_size_x` (`0x63eb9e4d`) | `0x639f134e..54`: `ldrh.w r3,[r5,#0x7a0]` -> `str r3,[r4,#0x14]` (`InputHSize` `[Inferred]`) | Active / encoded width `[Proven-from-firmware]` |
| `+0x22` | `+0x36` | `u16` | `ValidSizeY` (`0x234d2`) | `0x63d8ce96` | `valid_size_y` (`0x63eb9e7e`) | `0x639f1356..5a`: `ldrh.w r3,[r5,#0x7a2]` -> `str r3,[r4,#0x18]` (`InputVSize` `[Inferred]`) | Active / encoded height `[Proven-from-firmware]` |
| `+0x24` | `+0x38` | `u16` | `TargetOffsetX` (`0x234e4`) | `0x63d8cea8` | `target_offset_x` (`0x63eb9eaf`) | Not read by `0x639f12bc` | Target crop origin X `[Proven-from-firmware]` |
| `+0x26` | `+0x3a` | `u16` | `TargetOffsetY` (`0x234f6`) | `0x63d8ceba` | `target_offset_y` (`0x63eb9ee0`) | Not read by `0x639f12bc` | Target crop origin Y `[Proven-from-firmware]` |
| `+0x28` | `+0x3c` | `u16` | `TargetSizeX` (`0x23508`) | `0x63d8cecc` | `target_size_x` (`0x63eb9f11`) & `0x6368995a` (`0x63eb9197`) | Not read by `0x639f12bc`; logged in `0x636898d0` (`[CODEC V   ]input image target_size_x = %d, target_size_y = %d`) | Target / scaled window width `[Inferred]` (name/logging proven; exact downstream scaler use outside `0x639f12bc` not traced) |
| `+0x2a` | `+0x3e` | `u16` | `TargetSizeY` (`0x2351a`) | `0x63d8cede` | `target_size_y` (`0x63eb9f42`) & `0x63689960` (`0x63eb9197`) | Not read by `0x639f12bc`; logged in `0x636898d0` | Target / scaled window height `[Inferred]` |

Trailing bytes in `av-cam.bin` (`0x63d8cef0..0x63d8cf48`, `Entry +0x40..+0x48` / payload `+0x2c..+0x34`) also match 1:1 with `dataflowInfraFramework.so` (`0x2352c..0x235e4`): `DataSite`, `IibNumber`, `Aspect`, `YcCompress`, `DataTransfer`, `DataPlacement`, `DataContent`, `DataScan`, `StripWidth` `[Proven-from-firmware]`.

> **Note on pintab `0x64356e94` `[Proven-from-firmware]`:** In `av-cam.bin`, the pintab array starting at `VA 0x64356e58` (stride `0x3c`, Row 1 at `VA 0x64356e94`, `file 0xd90e94`) resides in `.bss` and is all zeros on disk; it is populated at runtime by `0x63955c24` from descriptors at `0x63948094..0x639480ca`.

---

## Q2 — Timing Layer (`vt_sfmc_timing` Slots 5 & 14) and `get_yc_info` (`0x63c48e60`)

### 2.1 How Slots 5 and 14 Read and Pass YC Geometry `[Proven-from-firmware]`

`vt_sfmc_timing` is at `VA 0x646a8640` (`file 0x10e2640`), with `vptr = 0x646a8648`:
- **Slot 5** (`vptr + 0x14`, `VA 0x646a865c`) -> `0x636b17ad` (`file 0x0eb7ad`, logs `[TIMING    ]start`).
- **Slot 14** (`vptr + 0x38`, `VA 0x646a8680`) -> `0x636b199d` (`file 0x0eb99d`, logs `[TIMING    ][CHK_STOP_TIMING_NOT_AHEAD_OF_DEADLINE][m_state:%s]`).

Neither slot 5 nor slot 14 writes individual geometry fields or reads pintab `0x64356e94`. Instead, both execute the same retrieval pattern:
1. Both allocate a **`0xd0`-byte** buffer on the stack at `sp + 0x20` (`sp + 0x20 .. sp + 0xef`) and call **`0x63c48e60(P = *(r4 + 0x10), r1 = sp + 0x20)`** (`get_yc_info`).
2. `0x63c48e60` (`adds r0, #8; b.w 0x63c48faa`) enters `0x63c48faa` (`get_yc_info_inner`), which checks `*(u8*)(P + 0x78) != 0` (`[r0, #0x70]`) and `*(u8*)(P + 0xb8) != 0` (`[r0, #0xb0]`), then calls `memcpy(dst = sp + 0x20, src = P + 0x78, len = 0xd0)` via `0x63ad2a58` at `0x63c48fc2` and returns `1`.
3. `P + 0x78` is populated by **`0x63c491c8`**: `0x63c491d4` computes `r1 = P + 0x7c` (`add.w r1, r4, #0x74`), `0x63c491d8` calls `0x63c22f82` -> `0x63d8d648` (`GetEntry_ImageSizeInfo`) + `0x63d8cdb8` (`GetData_All`, copying `0x3c` B into `P + 0x7c`), and `0x63c491e0` sets `*(u8*)(P + 0x78) = 1` (`strb.w r0, [r4, #0x70]`). Callers of `0x63c491c8` are `0x6368f0e4` (in `0x6368f070`, gated on `image_tim_info.recordingState != 0` at `0x6368f0de`), `0x6368f348` (in `0x6368f310`), `0x6368f94e` (in `0x6368f910`), and `0x63c494ac`.
4. Both **slot 5** (`0x636b1906: adds r3, r4, #4`, where `r4 = sp + 0x20`) and **slot 14** (`0x636b1c4a: add r3, sp, #0x24`, when `*(r4 + 0x1ec) == 1`) pass `r3 = sp + 0x24` (the `0x3c`-byte `P + 0x7c` `ImageSizeInfo` copy), `[sp] = [sp + 0xe4]` (`P + 0x13c`), and `[sp + 4] = [sp + 0xec]` (`P + 0x144`) to **`0x636af830` -> `0x63c47074` -> `0x6368bda8` (`VIDEO_ENC_START`) -> `0x636898d0`**.
5. Inside `0x636898d0`, only `[param_4 + 0x18 .. +0x2a]` (`sp + 0x3c .. sp + 0x4e`, i.e., `P + 0x94 .. P + 0xa6`), `u8 +0x2f`, and `u8 +0x36` are read.

### 2.2 All Callers of `0x63c48e60` (`get_yc_info`) `[Proven-from-firmware]`

There are **8 `BL` callers** of `0x63c48e60` in `av-cam.bin`, plus `0x6368eb70` calling `0x63c48faa` directly:
- `0x636b07cc`, `0x636b07f0` (inside `0x636b073c`)
- `0x636b1036` (inside `0x636b0f48`)
- `0x636b1860`, `0x636b1884` (inside **slot 5**, `0x636b17ad`)
- `0x636b1ac2`, `0x636b1ae8` (inside **slot 14**, `0x636b199d`)
- `0x63c641e8` (inside `0x63c641da`, reached from `slot 2` `ENC_OPEN` at `0x636b1760 -> 0x63c4724c -> 0x6368b7f4` `sfmc_enc_codec_video::open`)

### 2.3 Which Path Runs on an `st=4` Record Press? `[Proven-from-firmware]` / `[Inferred]`

- **Static control flow `[Proven-from-firmware]`:** On `ENC_START` (`0x63c63b96 -> 0x63c5d1c8`), **slot 5** (`0x636b17ad`) executes first. If `get_yc_info != 0` **and** `check_audio_pin_rec_status != 0`, slot 5 calls `0x636af830` (`VIDEO_ENC_START`) immediately. Otherwise, slot 5 sets `m_state = 1` (`STATE_YC_PIN_WAITING`) and enqueues an event at `r4 + 0x264`, deferring `0x636af830` until **slot 14** (`0x636b199d`) runs when the pins become active.
- **Runtime expectation `[Inferred]`:** Because `0x6368f0e4` (`0x6368f070`) is gated on `image_tim_info.recordingState != 0` at `0x6368f0de`, `P + 0x78` is likely unpopulated before recording begins, making **slot 14** the expected path on a Record press; however, static disassembly alone cannot prove whether `P + 0x78` is pre-populated by another caller on `st=4` standby.

### 2.4 Candidate Ranking for a Record-Only Active-Width Edit (`ValidSizeX` only) `[Proven-from-firmware]`

Cross-referencing all callers (`BL` and stored pointers) along `sp + 0x24 -> 0x636af830 -> 0x63c47074 -> 0x6368bda8` (`VIDEO_ENC_START`) -> `0x636898d0`:
- `0x636af830` has only **2 `BL` callers** (`0x636b1908` in slot 5, `0x636b1c50` in slot 14) and `0` stored pointer references.
- `0x63c47074` has **1 `BL` caller** (`0x636af85c` in `0x636af830`) and `0` stored pointer references.
- `0x6368bda8` (`VIDEO_ENC_START`) has **1 `BL` caller** (`0x63c47088` in `0x63c47074`) and `0` stored pointer references.
- `0x636898d0` has **2 `BL` callers**: `0x6368b91a` (inside `0x6368b7f4` `ENC_OPEN`) and `0x6368be20` (inside `VIDEO_ENC_START`).

Ranking the three candidate edit points from latest/narrowest (best) to earliest/widest:

1. **Rank 1 (Best / Latest): `VIDEO_ENC_START` (`0x6368bda8`) — `r3` (`ImageSizeInfo +0x20` `ValidSizeX`) or post-`0x636898d0` (`m_start_param +0x34` at `sp + 0x58`):**
   - Latest point in the timing-to-codec handoff; single `BL` caller (`0x63c47088`), exclusively on Record start (`slot 5` / `slot 14`), **0 Standby consumers**, and does **not** fire on `ENC_OPEN` (`0x6368b7f4`).
   - Editing `*(u16*)(r3 + 0x20)` (`ValidSizeX`) on entry to `0x6368bda8` (or `0x636af830` where `r3 = sp + 0x24` also arrives already populated) leaves `CanvasSizeX` (`+0x18`, buffer/line stride `3840`) untouched and modifies only the stack-local copy for this `VIDEO_ENC_START` call. *(Implementation note: `0x6368bda8` and `0x636af830` are direct `BL` targets rather than vtable slots, so hooking them requires a `.text` detour or hooking `vt_sfmc_timing` slots 5/14; see Rank 2.)*
2. **Rank 2 (Middle): `sp + 0x24` inside `vt_sfmc_timing` slot 5 (`0x646a865c -> 0x636b17ad`) and slot 14 (`0x646a8680 -> 0x636b199d`):**
   - Stack-local copy, so **0 Standby consumers** and **0 other consumers** after `0x63c48e60` fills it.
   - **Caveat:** `sp + 0x24` does **not** exist at the vtable entry of slot 5 or slot 14 — both functions allocate `0xd0` bytes on their own stack and populate it mid-function via `bl 0x63c48e60` (`0x636b1884` / `0x636b1ae8`) before calling `0x636af830`. A pure vtable hook at `vt_sfmc_timing[5]`/`[14]` cannot read or patch `sp + 0x24` at function entry without also intercepting after `0x63c48e60` (or hooking `0x636af830`, which merges both slots right before `0x63c47074 -> 0x6368bda8`).
3. **Rank 3 (Worst / Earliest — FLAGGED): `P + 0x7c` inside the timing-pin object `P`:**
   - **Shared across multiple consumers and refreshed dynamically:** `P + 0x78`/`P + 0x7c` is read by all **8 `BL` callers** of `0x63c48e60` plus `0x6368eb70` (`0x63c48faa`), including `ENC_OPEN` (`0x63c641e8`, slot 2) and timing helpers `0x636b073c` and `0x636b0f48`, and is overwritten by `0x63c491c8` (`GetEntry_ImageSizeInfo -> GetData_All`, called at `0x6368f0e4`, `0x6368f348`, `0x6368f94e`, `0x63c494ac`). Modifying `P + 0x7c` directly risks affecting other consumers and being overwritten before `VIDEO_ENC_START` reads it.

---

## Q3 — Channel-Creation Geometry Queue (`M + 0xb8c0`), `0x639f44ec`, and `FUN_639e6158`

### 3.1 Explicit Correction to Prompt Premises `[Proven-from-firmware]`

Two premises in Q3 are contradicted by the binary:
1. **`0x63d54576` is NOT a queue pop helper.** Its complete body at `0x63d54576` (`file 0x78e576`) is:
   `adds r0, #8; bx lr`. It simply returns `elem + 8` (`r5 + 8`).
2. **The words loaded after `bl 0x63d54576` at `0x639e6216` are `(Adr, Size)`, NOT `(W, H)`.**
   Inside `FUN_639e6158`, `0x639e6214..0x639e6220` calls `0x63d54576(r5)` and stores `[r0]` and `[r0, #4]` into `[sp, #0xec]` and `[sp, #0xf0]` for `0x639e624a` (`0x639e4890` DMM alloc; `"fail to alloc Frame Buffer dmm area"` on failure). Those are the Frame Buffer DMM `(Adr, Size)` pair (`r5 + 8`, `r5 + 0xc`), **not** width/height.
   Instead, `FUN_639e6158` fetches **`(W, H)`** later at **`0x639e62be`** via **`bl #0x63d55496`**, which returns `r5 + 0x10` (`adds r0, #0x10; bx lr` at `0x63d55496`).

### 3.2 Object Hierarchy (`G`, `M`, `Q`, `S_outer`, `S_sm`) `[Proven-from-firmware]`

Static singletons in `.bss` and their verified pointer links:
- **`G` (`VA 0x6436de90`)**: outer `imola_common` wrapper singleton constructed by `0x639db688 -> 0x639db650`, stored in `[r4_enc + 8]`.
- **`M = G + 0x6de0` (`VA 0x64374c70`)**: inner `imola_common` context (`0x639db662`: `add.w r0, r4, #0x6d00; adds r0, #0xe0; bl #0x63d55fa0`).
- **`Q = M + 0xb8c0` (`VA 0x64380530`)**: the 2-slot channel-request pointer queue inside `M` (`0x63d55fe8`, `0x63d55788`, `0x639e66f4`).
- **`S_outer = VA 0x643829f0`**: returned by `0x639e6c80(M)` and stored at **`[M + 0]`** (`0x63d55fb8: str r0, [r4]`).
- **`S_sm = VA 0x643827cc`**: the `0x208`-byte common state-machine struct initialized by `0x63d56aec` (`0x639e6c9a`) and stored at **`[S_outer + 0]`** (`0x63d56d8e: str r2, [r0]`). Inside `S_sm`:
  - **`[S_sm + 0]` = `M` (`0x64374c70`)**, written by `0x63d56d7c -> 0x63d567b0` (`str r1, [r0]`).
  - **`[S_sm + 4]` = `cur_state`** (`0..7`), initialized to `0` by `0x63d56cea -> 0x63d56d0e`.
  - **`[S_sm + 8]` = `in_transition`** (`u8`).
  - **`[S_sm + 0x1e4]`** = deferred-event 10-slot ring queue (managed by `0x63d568f6` / `0x63d5691a` / `0x63d56926` / `0x63d56930`).

### 3.3 Exact Layout of Queue `Q` (`M + 0xb8c0` = `VA 0x64380530`) and Element `r5` (`r4_enc + 0xe974`) `[Proven-from-firmware]`

Verified from `0x63d55764` (push), `0x63d55788` (enqueue to `+0xb8c0`), `0x63d557d8` (`is_empty`), `0x63d557e4` (peek), and `0x63d557ee` (pop):

**Queue `Q` (`0x14` bytes at `M + 0xb8c0`):**
- `Q + 0x00` (`u32`): `count` (capacity `2`; `cmp r2, #2` at `0x63d55768`)
- `Q + 0x04` (`u32`): `write_idx` (`0` or `1`, increments mod `2` at `0x63d5577a..0x63d55784`)
- `Q + 0x08` (`u32`): `read_idx` (`0` or `1`, increments mod `2` at `0x63d557fc..0x63d55802`)
- `Q + 0x0c` (`u32`): `elems[0]` — **a 4-byte pointer** (`add.w r4, r0, r3, lsl #2; str r1, [r4, #0xc]` at `0x63d55774`/`0x63d5577e`)
- `Q + 0x10` (`u32`): `elems[1]` — **a 4-byte pointer**

**Element pointed to (`r5 = r4_enc + 0xe974` for encode):**
- `r5 + 0x04` (`u8`): `mode` (`0` = encode, `1` = decode; read by `0x63d54572` `ldrb r0, [r0, #4]`)
- `r5 + 0x08` (`u32`): `Adr` (DMM buffer address; accessed via `0x63d54576` `adds r0, #8`)
- `r5 + 0x0c` (`u32`): `Size` (DMM buffer size)
- **`r5 + 0x10` (`r4_enc + 0xe984`, `0x10` bytes):** parameter payload copied from `0x639f44ec`'s `sp + 0x18` via `0x63d5895c` (`adds r0, #0x10; movs r2, #0x10; memcpy`):
  - **`r5 + 0x10` (`+0x00` in payload, `u16`): `W`** (`Hsize`)
  - **`r5 + 0x12` (`+0x02` in payload, `u16`): `H`** (`Vsize`)
  - `r5 + 0x14 .. +0x1d` (`+0x04..+0x0d`): 10 `u8` codec/chroma/scan metadata bytes (`BitDepth`, `ChromaFormat`, `CodecType`, etc., packed at `0x639f457a..0x639f45ac`)

### 3.4 Producer -> Queue -> Consumer Lifecycle (`ENC_OPEN` to `ImolaCreateCh`) `[Proven-from-firmware]`

1. **Producer (`0x639f45c4` `action_open_command`, dispatched on `ENC_OPEN` via `0x6471976c -> 0x63d5e9fd -> 0x63d5e1a4`):**
   - Calls `0x639f44ec(r0 = r4_enc, r1 = open_param, r2 = table_idx, r3 = sp + 0x18)`.
   - `0x639f44ec` writes `u16 W` to `[sp + 0x18]` and `u16 H` to `[sp + 0x1a]` (`0x639f4526..0x639f456e`: from `config_create_ch_param` table for types `5..7` with `*2` height if `[open_param + 0x1c] != 0`, else `1920x1080` for `[open_param + 0x20] in 6..9`, else **`0xf00` x `0x870` (`3840x2160`)**), plus the 10 `u8` metadata bytes (`+4..+0xd`).
   - `0x639f484e` calls `0x63d5895c(r4_enc + 0xe974, sp + 0x18)` copying those `0x10` bytes into `r4_enc + 0xe984`.
   - `0x639f4860` calls **`0x639db6d4(r0 = *(r4_enc + 8) = G, r1 = 0, r2 = r4_enc + 0xe974, r3 = r4_enc + 0xe9a4)`** (`create_ch`).
2. **Enqueue (`0x639db6d4` `create_ch`):**
   - `0x639db71a` computes `r4 = sb + 0x6de0` (`G + 0x6de0 = M`).
   - `0x639db73e` calls `0x63d55788(r0 = M, r1 = r6 = r4_enc + 0xe974)`, which pushes pointer `r4_enc + 0xe974` onto `M + 0xb8c0` (`Q`).
   - Since `mode == 0` (encode, checked at `0x639db74c`), `0x639db89e` checks `*(u32*)(M + 4)` (`channel_ref_count`):
     - If `0` (cold boot from `POWER_OFF`): sends `alloc_mem_command` (`0x639db7cc: 0x63d554e8 -> 0x639e6d0c`, table `0x64717a4c` row 0: `POWER_OFF -> MEM_WAIT`). `FUN_639e6158` runs asynchronously later on `IMOLA_INIT_DONE` (`0x639e5a42 -> 0x63d55570 -> 0x639e757c`, table **`0x64717b0c`** rows 6/7).
     - If `!= 0` (`READY`/`ACTIVE`): `0x639db82a` immediately calls `0x63d55588` (`proc_vsync_command`, `0x639e7c3c`, table **`0x6471792c`** rows 6/7) -> `FUN_639e6158`.
3. **Consumer (`0x639e6158` `alloc_mem_done`):**
   - `0x639e66f4..0x639e6704`: computes `r6 = r4 + 0xb8c0` (`M + 0xb8c0`), checks `0x63d557d8(r6)` (`count == 0`). If non-empty, jumps to `0x639e616a`:
   - `0x639e616c`: `0x63d557e4(r6)` returns `&Q.elems[Q.read_idx]`; `ldr r5, [r0]` loads **`r5 = r4_enc + 0xe974`**.
   - `0x639e6174`: `0x63d557ee(r6)` decrements `Q.count` and advances `Q.read_idx` mod 2.
   - `0x639e6184` & `0x639e6216`: use `r5 + 4` (`mode`) and `r5 + 8` (`Adr`, `Size` via `0x63d54576`) for DMM allocations.
   - `0x639e62be`: calls `0x63d55496(r5)` -> `r0 = r5 + 0x10` (`r4_enc + 0xe984`), loads **`u16 H` at `[r0, #2]`** (`ldrh r3, [r0, #2]`, `0x639e62c6`) and **`u16 W` at `[r0, #0]`** (`ldrh.w sl, [r0]`, `0x639e62d0`).
   - `0x639e6300..0x639e6348`: when `mode == 0` (encode), writes `W` (`sl`) to `[sp + 0x3a]` (`create_ch_ipc + 2`, `Hsize`) and `H` (`r3`) to `[sp + 0x3c]` (`create_ch_ipc + 4`, `Vsize`), packs the 10 `u8` flags (`+0x3e..+0x47`), and calls `0x639dc0fc(M + 8, sp + 0x38, mode)` (`[CMNHANDLER]ImolaCreateCh`). (Note: when `mode == 1` decode, `0x639e634a..0x639e6390` skips `W`/`H` from `r5 + 0x10`.)

### 3.5 Exact Operational Expression for Reading/Rewriting `H` In Place `[Proven-from-firmware]`

Given base pointer `M` (known statically at `VA 0x64374c70`, or recovered via `*(S_sm + 0)` inside `FUN_639e6158` / `S_sm` thunks, or `r4 + 0x6de0` inside `create_ch`):
- Queue base: `Q = M + 0xb8c0` (`VA 0x64380530`)
- Valid-entry invariant (must hold before dereferencing):
  - `*(u32*)(Q + 0x00) > 0` and `<= 2` (`count` nonzero), and
  - Either `slot = *(u32*)(Q + 0x08)` (`read_idx`, next element to be popped by `FUN_639e6158`), or `slot = (*(u32*)(Q + 0x04) - 1) & 1` (`(write_idx - 1) & 1`, most recently pushed element; identical to `read_idx` when `count == 1`), with `slot < 2`.
- Element pointer: `elem = *(u32*)(Q + 0x0c + 4 * slot)`
- Guard checks before rewriting `H`: `elem != 0` and `*(u8*)(elem + 4) == 0` (encode mode; decode ignores `elem + 0x10..0x13`).
- In-place geometry halfwords:
  - **`W` (`u16`):** `*(u16*)(elem + 0x10)`
  - **`H` (`u16`):** **`*(u16*)(elem + 0x12)`**

---

## Q4 — Common State Table `0x64717aac` (`FUN_639e7f9c`), `0x64717b0c` (`0x639e757c`), and `ImolaEnc*` Reachability

### 4.1 Critical Discrepancy: `0x64717aac` / `FUN_639e7f9c` is `reset_command`, NOT `IDLE -> OPEN` / `alloc_mem_done` `[Proven-from-firmware]`

`av-cam.bin` contains **12** common state-machine dispatchers (`0x639e6d0c..0x639e7f9c`), one for each of the 12 events (`event[0..11]` at `VA 0x647176cc`), across 8 states (`state[0..7]` at `VA 0x64717700`: `0=POWER_OFF`, `1=MEM_WAIT`, `2=POWER_ON`, `3=BOOTED_WAIT`, `4=BOOTED`, `5=INIT_WAIT`, `6=READY`, `7=ACTIVE`):
- **`FUN_639e7f9c`** (`0x639e7fa8 -> 0x63d56960` sets event ID **`0xb` = `event[11] reset_command`**) loads the `0x60`-byte table at **`VA 0x64717aac` (`file 0x1151aac`)** (`0x639e8026..0x639e8034`).
- Every col1 handler in rows 1..7 of `0x64717aac` (`0x63d56e25..0x63d56ecd`) jumps to `0x63d567c6`: **`ldr r0, [r0]; b.w #0x639e6070` (`[IMLCMNSTATE]action_reset_command`)**, and every col2 returns next state **`0` (`POWER_OFF`)**.
- **`FUN_639e6070` (`action_reset_command`) does NOT touch `M + 0xb8c0`!** Instead, at `0x639e60f2..0x639e6146` it drains the separate queue at **`M + 0xd9f8`** (`add.w r4, r4, #0xd800; add.w r4, r4, #0x1f8`).
- The function that **actually consumes `M + 0xb8c0`** and creates channels is **`FUN_639e6158` (`alloc_mem_done`)**, which is dispatched in states `6` (`READY`) and `7` (`ACTIVE`) by **two other dispatchers/tables**:
  1. **`0x639e757c`** (`event[5] = create_ch_command`, table **`VA 0x64717b0c`**, `file 0x1151b0c`, rows `6` and `7`, triggered on `IMOLA_INIT_DONE` at `0x639e5a42`), and
  2. **`0x639e7c3c`** (`event[9] = proc_vsync_command`, table **`VA 0x6471792c`**, `file 0x115192c`, rows `6` and `7`, triggered by `create_ch` at `0x639db82a` and `proc_vsync` at `0x639dbcb8`).

### 4.2 All 24 Stock Words & Exact Thunk Resolution for `VA 0x64717aac..0x64717b0b` (`file 0x1151aac`) `[Proven-from-firmware]`

In `FUN_639e7f9c`, each row (`state * 12`) has 3 function pointers (Thumb bit `| 1`): `col0` = guard, `col1` = action (called at `0x639e80ce`), `col2` = next-state getter (called at `0x639e8050`).

| State (`idx`) | Stock Words (`col0`, `col1`, `col2`) | `col0` Target (Guard) | `col1` Thunk -> Exact Chain & Target (Action) | `col2` Thunk -> Next State (`+0x14` / body) |
|---|---|---|---|---|
| `0` (`POWER_OFF`) | `0x63d5643f`, `0x63d56443`, `0x63d56e1d` | `0x63d5643e`: `movs r0, #1; bx lr` | `0x63d56442`: `movs r0, #1; bx lr` *(no-op)* | `0x63d56e1c -> 0x63d56e0c -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `1` (`MEM_WAIT`) | `0x63d56447`, `0x63d56e25`, `0x63d56e39` | `0x63d56446`: `movs r0, #1; bx lr` | `0x63d56e24 -> 0x63d56e20 -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56e38 -> 0x63d56e28 -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `2` (`POWER_ON`) | `0x63d5644b`, `0x63d56e41`, `0x63d56e55` | `0x63d5644a`: `movs r0, #1; bx lr` | `0x63d56e40 -> 0x63d56e3c -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56e54 -> 0x63d56e44 -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `3` (`BOOTED_WAIT`) | `0x63d5644f`, `0x63d56e5d`, `0x63d56e71` | `0x63d5644e`: `movs r0, #1; bx lr` | `0x63d56e5c -> 0x63d56e58 -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56e70 -> 0x63d56e60 -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `4` (`BOOTED`) | `0x63d56453`, `0x63d56e79`, `0x63d56e8d` | `0x63d56452`: `movs r0, #1; bx lr` | `0x63d56e78 -> 0x63d56e74 -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56e8c -> 0x63d56e7c -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `5` (`INIT_WAIT`) | `0x63d56457`, `0x63d56e95`, `0x63d56ea9` | `0x63d56456`: `movs r0, #1; bx lr` | `0x63d56e94 -> 0x63d56e90 -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56ea8 -> 0x63d56e98 -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `6` (`READY`) | `0x63d5645b`, `0x63d56eb1`, `0x63d56ec5` | `0x63d5645a`: `movs r0, #1; bx lr` | `0x63d56eb0 -> 0x63d56eac -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56ec4 -> 0x63d56eb4 -> 0x63d568c4` -> `0` (`POWER_OFF`) |
| `7` (`ACTIVE`) | `0x63d5645f`, `0x63d56ecd`, `0x63d56ee1` | `0x63d5645e`: `movs r0, #1; bx lr` | `0x63d56ecc -> 0x63d56ec8 -> 0x63d567c6` -> `FUN_639e6070` | `0x63d56ee0 -> 0x63d56ed0 -> 0x63d568c4` -> `0` (`POWER_OFF`) |

Raw 24 `u32` words at `file 0x1151aac..0x1151b0b`:
`0x63d5643f, 0x63d56443, 0x63d56e1d, 0x63d56447, 0x63d56e25, 0x63d56e39, 0x63d5644b, 0x63d56e41, 0x63d56e55, 0x63d5644f, 0x63d56e5d, 0x63d56e71, 0x63d56453, 0x63d56e79, 0x63d56e8d, 0x63d56457, 0x63d56e95, 0x63d56ea9, 0x63d5645b, 0x63d56eb1, 0x63d56ec5, 0x63d5645f, 0x63d56ecd, 0x63d56ee1`

*(Note: `+0x14` from each `col1` word in rows 1..7 is the `col2` target's inner implementation, e.g. `0x63d56e24 + 0x14 = 0x63d56e38`, which is the `b.w 0x63d56e28` target of `col2 = 0x63d56e39`, calling `0x63d568c4` and returning `0`.)*

### 4.3 Reference: The Actual `alloc_mem_done` (`FUN_639e6158`) Table at `VA 0x64717b0c` (`file 0x1151b0c`) `[Proven-from-firmware]`

For completeness, `0x639e757c` (`event[5] create_ch_command`) uses the adjacent table **`0x64717b0c..0x64717b6b`**:
- Rows `0..5` (`POWER_OFF .. INIT_WAIT`): `col0` = `ret1` (`0x63d564db..0x63d56503`), `col1` = `ret1` (`0x63d564df..0x63d56507`), `col2` = `0x63d5783f..0x63d577db` -> next_state `9` (no transition).
- Row `6` (`READY`): `0x63d5650b` (`ret1`), **`0x63d56f21`** (`0x63d56f1c -> 0x63d567d8 -> 0x63d56376 -> FUN_639e6158`), `0x63d56f35` (next_state `7` = `ACTIVE`).
- Row `7` (`ACTIVE`): `0x63d5650f` (`ret1`), **`0x63d56f3d`** (`0x63d56f38 -> 0x63d567d8 -> 0x63d56376 -> FUN_639e6158`), `0x63d56f51` (next_state `7` = `ACTIVE`).

Similarly, `0x639e7c3c` (`event[9] proc_vsync_command`, table `0x6471792c`) has:
- Row `6` (`READY`): `col1 = 0x63d5702d` -> `0x63d567f0 -> 0x63d56372 -> FUN_639e6158`, next_state `6`.
- Row `7` (`ACTIVE`): `col1 = 0x63d57049` -> `0x63d567f6 -> 0x63d5636e -> FUN_639e6158`, next_state `7`.

### 4.4 What `r0` Is on Entry to `col1`, and How `M` (`"r9"`) Is Recovered `[Proven-from-firmware]`

- In `FUN_639e7f9c` (`0x639e80be`), `0x639e757c` (`0x639e769e`), and `0x639e7c3c`: **`r0` on entry to `col1` is `r4` = `S_sm` (`VA 0x643827cc`)**, the `0x208`-byte common state-machine instance (`r1 = r8 = event`, `r2 = cur_state`, `r3 = next_state`).
- **`S_sm + 0` holds the pointer to `M` (`VA 0x64374c70`)**, written during construction (`0x639e6cc8 -> 0x63d56d8a -> 0x63d56d6a -> 0x63d567b0: str r1, [r0]`).
- Therefore, every real `col1` thunk recovers **`M` (= `"r9"` in Q3/Q4 notation, i.e. the object whose `+0xb8c0` offset is queue `Q`) simply by executing `ldr r0, [r0]`** before tail-calling the action:
  - `0x63d567c6`: `ldr r0, [r0]; b.w #0x639e6070` (for `0x64717aac`)
  - `0x63d567d8`: `ldr r0, [r0]; b.w #0x63d56376` (`-> 0x639e6158`, for `0x64717b0c`)
  - `0x63d567f0` / `0x63d567f6`: `ldr r0, [r0]; b.w #0x63d56372` / `0x63d5636e` (`-> 0x639e6158`, for `0x6471792c`)
- Conversely, entering `0x639e7f9c` (`reset_command`), `0x639e757c` (`create_ch_command`), or `0x639e7c3c` (`proc_vsync_command`) via their wrappers passes **`M`** into the wrapper (`0x63d5555a`, `0x63d55570`, `0x63d55588`), which performs `ldr r0, [r0]` (`[M] -> S_outer = 0x643829f0`), and the inner bridge (`0x63d57504`, `0x63d572ec`, `0x63d5743e`) performs a second `ldr r0, [r0]` (`[S_outer] -> S_sm = 0x643827cc`) before calling the dispatcher.

### 4.5 Which `ImolaEnc*` / Encoder Commands Reach `col1`? `[Proven-from-firmware]`

1. **`ImolaEnc*` symbol check:** Across `av-cam.bin`, the only `ImolaEnc*` strings present are `[ENCHANDLER]ImolaEncStart` (`0x63f51680`) and `[ENCHANDLER]ImolaEncStop` (`0x63f511e2`); there are **no** `ImolaEncOpen` or `ImolaEncReset` symbols in `av-cam.bin`. Internally, the encoder state machine (`enc/imola_enc_state.cpp`) handles `ENC_OPEN`, `ENC_CLOSE`, `ENC_INITIALIZE`, `ENC_FINALIZE`, `ENC_START`, `ENC_STOP`, `ENC_ENCODE_PICTURE_FINAL`, `ENC_SET_QOS_PARAM`, `ENC_WHISTLE_SET_GOP_MODE`, `ENC_RESET`, `ENC_WHISTLE_START`, `ENC_WHISTLE_STOP`.
2. **Callers reaching `col1` of `0x64717aac` (`FUN_639e7f9c` / `action_reset_command` via `0x63d5555a`):**
   Exhaustive scan of `av-cam.bin` (`0x635c6000..0x63e80000`) finds **only** these paths (all are error/reset paths; normal `ENC_OPEN` does **not** run `action_reset_command`):
   - **`ENC_OPEN` -> `action_open_command` (`0x639f45c4`) -> `create_ch` (`0x639db6d4`)**: calls `0x63d5555a` at `0x639db7ae`, `0x639db80e`, `0x639db86c` **only on error** (`alloc_mem_command` non-encode error, `init_command` guard `0x63d554e8 == 0`, or `proc_vsync_command` `0x63d55588 == 0`).
   - **`ENC_CLOSE` / `ENC_RESET` / `fatal_error_callback` -> `remove_ch` (`0x639db8cc`)**: via `0x639f412a` (`action_reset_enc_stop_done_result` during `ENC_RESET`), `0x639f4394` (`0x639f443c` `action_reset_exec_command_removech`, `0x639f4484` `action_close_command` on `ENC_CLOSE`, `0x639f449c` fatal error); calls `0x63d5555a` at `0x639db97c`, `0x639dbac8` **only on error** (`ref_count` underflow, `handler empty`, `remove ch error`, `remove_ch_all_done_command error`, `exit_command error`).
   - **`exec_sys_v` (`0x639f4afe`) -> `proc_vsync` (`0x639dbc8c`)**: calls `0x63d5555a` at `0x639dbcfa` **only when `0x63d55588` fails** (`proc_vsync error`).
   - **Common-layer error paths**: `load_firmware_done` (`0x639dbb30` -> `0x639dbc28`), `alloc_mem_command` action (`0x639e5328` -> `0x639e5414`), and VCD interrupt/msg dispatcher (`0x639e58ee` -> `0x639e5944`/`0x639e59bc` on `IMOLA FATAL ERROR`, `init_command error`, `create_ch_command error`, `can't find handler`).
   - Neither `ImolaEncStart` nor `ImolaEncStop` directly triggers `0x63d5555a` (except indirectly if a VCD fatal error / `ENC_RESET` later occurs `[Inferred]`).
3. **Callers reaching `col1` of `0x64717b0c` / `0x6471792c` (`FUN_639e6158` `alloc_mem_done`):**
   - `ENC_OPEN` -> `0x639f45c4` -> `0x639db6d4` (`create_ch`): when already `READY`/`ACTIVE` (`ref_count != 0`), directly invokes `0x63d55588` (`0x639db82a` -> table `0x6471792c` rows 6/7 -> `FUN_639e6158`); when cold (`POWER_OFF`), `IMOLA_INIT_DONE` in `0x639e58ee` invokes `0x63d55570` (`0x639e5a42` -> table `0x64717b0c` rows 6/7 -> `FUN_639e6158`).
   - `exec_sys_v` (`0x639f4afe`) -> `0x639dbc8c` (`proc_vsync`) -> `0x63d55588` (`0x639dbcb8` -> table `0x6471792c` rows 6/7 -> `FUN_639e6158`).

---

## What This Cannot Show

1. **Runtime state on `st=4` Record press:** Static code proves both slot 5 and slot 14 funnel `P + 0x7c` into `0x636af830 -> 0x636898d0`, and `0x6368f0de` gates `0x6368f0e4` on `recordingState != 0`, but cannot observe whether `P + 0x78` is already non-zero when `st=4` Record starts (slot 5) or delayed until YC pin arrival (slot 14).
2. **Exact encoder use of `TargetSizeX`/`TargetSizeY`:** `0x639f12bc` ignores `CanvasSizeY`, `TargetOffsetX/Y`, and `TargetSizeX/Y`; whether any other encoder/scaler reader outside `0x639f12bc` consumes `m_start_param + 0x3c/+0x3e` was not exhaustively traced.
3. **Runtime values in `Q` (`M + 0xb8c0`) and VCD cold-vs-warm path on `st=4`:** Static inspection proves `0x64717b0c` (cold `IMOLA_INIT_DONE`) vs `0x6471792c` (warm `create_ch`/`proc_vsync`) both reach `FUN_639e6158`, and `0x64717aac` only runs `FUN_639e6070` on reset/error, but cannot prove whether VCD is cold or already `READY` at the moment `ENC_OPEN` runs on hardware.
4. **Hardware output / VCD firmware internals:** `av-cam.bin` only shows ARM-side packing up to `ImolaCreateCh` (`0x639dc0fc`) and `create_imola_enc_start_param` (`0x639f12bc`); actual `/usr/codec/vcd_firmware.bin` behavior on modified `(W, H)` cannot be determined from ARM disassembly alone.
