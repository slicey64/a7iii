# Brief k11 — Pre-3B-0 Offline Disassembly Batch (analysis only, no build)

**Owner:** codex. **Deliverable:** one report file,
`research/deep_analysis/briefs/k11_offline_batch_report.md`. Nothing else.

**Scope overrides on the standing constraints:** this task is **read-only analysis**. Write
no C, build no module, and **do not run the HANDOFF section 6 gate suite** — there is no code
change for it to gate. Do not touch any `*_mod/` directory, `FINDINGS.md`, or
`/home/brennan/Downloads/a7iii-mods-private-main/`. Do not commit. Do not touch the camera,
service mode, USB or `sudo`. Write only the one report file named above.

Binaries (verify both digests before you start; abort and say so if either differs):
- `av-cam.bin` — `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`,
  18,449,784 B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
  Base `VA 0x635c6000`; `file_offset = VA - 0x635c6000`.
- `libmpr.so` — `/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so`, 12,516,292 B,
  SHA-256 `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`.

`rea`/Ghidra is yours. Use `functions.json` extents.

---

## Why this batch exists

Stage 3A drove `ValidSizeY = 2304` while leaving `CanvasSizeY`, DMM idx-4, Slot 1 and pool
665 at 2160, and **reset the body on Record press, wiping RAM and all logs** (see
`OPENGATE_HANDOFF_REPLY33.md`). Four candidate causes remain and nothing yet separates them:

1. allocation/stride overrun at channel creation (quantified: 144 lines x 3840 = 6.7% past
   the end of the stock descriptor);
2. VCD firmware rejecting `H = 2304`;
3. a front-end ceiling (Wall 1 / VTOTAL 3734);
4. one of four `st3cch`/`st3vsy` trampolines being unsafe in live record/vsync context —
   they have **never executed on silicon, not even read-only**.

This batch is the gate before `RouteFStage3B0.mod` (read-only observation) is built. Every
camera window costs a re-flash and, if the body resets, yields nothing. Answer these five
items and both 3B-0's hook safety and Stage 3B-2's DMM choice are settled offline.

**Already settled — do not re-derive:**
- DMM layout: three byte-identical 7-entry tables at `0x63de8e78`, `0x63de8f20`,
  `0x63de8fc8` (`0xa8` B each, entries `0x18` B, geometry stops at `0x63de9070`). Fields
  `+0x00` W, `+0x04` H, `+0x08` Hstride, `+0x0c` Vstride, `+0x10` flag, `+0x14` pool.
  idx-4 of each table is at `+0x60` (`0x63de8ed8`, `0x63de8f80`, `0x63de9028`).
- Stock stride rule `Hstride = roundup(W, 64)`, `Vstride = H`, exact for all 7 rows. DMM
  alignment floor is 64 bytes; 128 and 256 are violated by stock. **The DMM-side alignment
  question is closed** — only the IMOLA side remains (item 2).
- Stage 3B-2 target is locked: `W/Hstride = 0x00000d80` (3456), `H/Vstride = 0x00000900`
  (2304), `+0x10`/`+0x14` untouched; 96.0% of the stock allocation.
- `libmpr.so` picture-size switch: `0x85d7d2` = `mov.w r3, #0xf00` (3840, width),
  `0x85d7d6` = `strh`, `0x85d7d8` = `mov.w r3, #0x870` (2160, height).

---

## Item 1 — Record-context safety of the four `st3` hooks  **(gates 3B-0)**

Disassemble `0x639e757c` (`create_ch_command`, event[5] of `0x64717b0c`), `0x639e7c3c`
(`proc_vsync_command`, event[9] of `0x6471792c`), their caller chains up to task/ISR
registration, and the four stock thunks `0x63d56f21`, `0x63d56f3d`, `0x63d5702d`,
`0x63d57049`.

Answer, per entry point:
1. **Context:** task or ISR/high-priority? Name the task if identifiable. Can
   `0x639e7c3c` (vsync) and `0x639e757c` (create_ch) be entered concurrently or
   re-entrantly?
2. **Is `{r0-r4, r12, lr}` + APSR (`mrs`/`msr apsr_nzcvq`) save/restore sufficient** to
   cover every live register and flag at all four entries, or is more needed (r5-r11, FP/SIMD,
   stack alignment)?
3. **Stack depth available** at each entry, and whether a stub pushing 8 words is safe.
4. Any locking/critical-section the stock thunks rely on.

A **PASS** here means: all four can host a read-only trampoline with the stated
preservation. A **FAIL** means naming which entries are unsafe and why.

## Item 2 — ARM-side gates between `ImolaCreateCh` and the IPC send  **(gates 3B-1)**

Disassemble `0x639dc0fc` (`ImolaCreateCh`) and its callees down to the IMOLA IPC/mailbox
send, plus the `0x639e09b0` (`ImolaEncStart`) -> `0x639e4498` -> `0x639fc0be` ->
`0x639fcaa4` chain.

Answer:
1. Any ARM-side **height `<= 2160` clamp or validation** on the path? Prior work cleared
   `0x6368b7f4`, `0x639db6d4` and `0x639e6158` (`alloc_mem_done`) — is anything else gating?
2. Any **macroblock-count check**?
3. Any **`elem + 0x0c` (Size) validation** against the requested geometry?
4. Any **stride/alignment bitmask on `CanvasSizeX` or `W`** (the surviving half of the
   alignment question — DMM side is closed at 64 B; IMOLA may differ).
5. Any check on `start_ipc + 0x18` (ValidSizeY) or `start_ipc + 0x1c` (CanvasSizeX).
6. *(low priority, does not gate 3B-0/3B-1)* Is a **non-mod-16 `ValidSizeX`** auto-cropped
   to `coded_width` or rejected/misaligned? Needed only for a future Stage 2C at
   `W = 3240` (`3240 % 16 == 8`); 3456 is mod-16 so the ladder does not depend on it.

## Item 3 — The `elem + 0x0c` (DMM Size) writer  **(gates 3B-2)**

In `action_open_command` (`0x639f45c4..0x639f4950`), identify the exact instructions that
write `r4_enc + 0xe97c` (`elem + 0x08`, DMM Adr) and `r4_enc + 0xe980` (`elem + 0x0c`, DMM
Size) before `bl 0x639db6d4` at `0x639f4860`.

Answer: **does Size derive from `Hstride x Vstride`, from `W x H`, or from a separate
encoder work/reference-buffer formula** (e.g. built from `FUN_639f44ec`'s hardcoded
3840x2160)? Show the arithmetic. This decides whether Stage 3B-2's 96%-of-stock footprint is
actually what gets requested, and whether stride padding is counted.

## Item 4 — DMM consumer load offsets  **(informational for 3B-2)**

For consumers `0x63737e3a`, `0x6373c990`, `0x6373df22` and `0x63cb030a` (the last being
coordinate scaling), report **which offset each instruction loads** — `+0x00` vs `+0x08`,
and `+0x04` vs `+0x0c`.

Answer: does any consumer use `+0x08` (Hstride) as an **active width** rather than a stride?
Note: stock already exercises `Hstride != W` in three of seven rows, including idx-6
(`3240`/`3264`) on a flag-1 pool-665 entry, so this is expected to pass; confirm it.

## Item 5 — Is the DMM index RAM-reachable, and how far does it propagate?

Earlier traces tie `0x63737e3a`, `0x6373c9ae` and `0x6373df18` to `buf_sel` at
`0x63caf9a2`. Inspect `0x63caf9a2` and the enum feeding it.

Answer:
1. **Is the DMM index RAM-reachable** (a writable selector), or is it computed in `.text`?
2. **Does index selection propagate upstream into `ImageParam_Sync` / SyncYCOut REC
   (`P + 0x9c`) / `ImolaEncStart`, or does it stop at VDF display?**

Context: idx-6 is `3240x2160` (exactly 3:2, flag 1, pool 665). The aspect triplet across both
resolutions (16:9 / 4:3 / 3:2 at fixed height 1080 and 2160) plus `VdfInputCmdUpdateYuv.cpp`
suggests these are VDF display/playback buffers, not IMOLA recording presets — reinforced by
the only two non-mod-16 widths in the table being exactly the two 3:2 rows. If that is right,
flipping `buf_sel` moves display geometry only. Confirm or refute.

---

## Report format

`briefs/k11_offline_batch_report.md`, one section per item, each answer prefixed
**PASS** / **FAIL** / **UNRESOLVED** followed by the evidence.

- Tag every claim `[Proven-from-firmware]` or `[Inferred]`. Show the bytes/disassembly behind
  each claim — addresses and instruction text, not prose summaries.
- A negative or UNRESOLVED answer is valuable; do not guess to fill a slot. If an item cannot
  be settled from the image, say so plainly and say what would settle it.
- Where a finding **changes** the locked Stage 3B-0 hook set or the Stage 3B-2 Option A DMM
  values, say so explicitly in a short "impact" line — that is the output the next stage
  consumes.
