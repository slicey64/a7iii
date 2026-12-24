# Task: Wave 125b — Build `WallB1FunnelTrace.mod` (`.text` `B.W` hook at `0x63930bc4`) + Unicorn + Repack `MLV2.TAR` (A7 III FW 4.04)

## Status: Design & window (`0x64695f00..0x6469617f`) CLEARED. Build + Unicorn + offline bundle repack ONLY — do NOT arm, do NOT touch the camera, do NOT rebuild `RouteFYuvProbe.mod` or `WallB1GateTrace.mod`.

## Ground Truth (verified Wave 125a)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **Hook site:** `0x63930bc4` (`FUN_63930bc4`, file offset `0x36abc4`, 4-byte aligned). Stock raw bytes `2d e9 f0 4f` = LE u32 `0x4ff0e92d` (`push.w {r4, r5, r6, r7, r8, sb, sl, fp, lr}`). Continuation `HOOK_CONTINUE = 0x63930bc8`. Zero interior branch/literal targets in `0x63930bc4..0x63930bc7`.
- **Direct callers of `0x63930bc4` (all 4 in image):** `0x638e61be` (wrapper `0x638e616c`, `LR = 0x638e61c3`), `0x638e626a` (wrapper `0x638e6214`, `LR = 0x638e626f`), self-calls `0x6393161c`/`0x6393168c` (`LR = 0x63931621`/`0x63931691`, `r0 = 0x1a`).
- **Wrapper stack/register invariant (both `0x638e616c` and `0x638e6214`):** Both begin with `push.w {r4-r8, sb, sl, fp, lr}` (`0x24` B, `lr` at `+0x20`) then `sub sp, #0x2c`, with no further `sp` changes before `bl 0x63930bc4`. Thus at `0x63930bc4` entry, `[sp_entry + 0x4c]` holds the exact outer caller `LR` above the wrapper, `r8` holds wrapper entry `r0` (`table_idx`), and `r7` holds wrapper entry `r1` (`row_idx`).
- **Approved window (`0x280` = 640 B):** `0x64695f00..0x6469617f` (with untouched 32-byte guard `0x64696180..0x6469619f` below `0x646961a0`). `B.W` from `0x63930bc4` (`0x63930bc8`) to `0x64696060` is `+0x00d65498` (`~13.40 MiB`), inside Thumb-2 `±16 MiB`.
- **Private bundle directory:** `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main` (repack via `build_custom_pack.py`). Do **not** modify `RouteFYuvProbe.mod` or `WallB1GateTrace.mod`.

---

## Window Layout & Exact Telemetry Format (`0x64695f00..0x6469617f`)

| Sub-region | Size | Contents |
|---|---|---|
| `0x64695f00..0x64695f1f` | `0x20` (32 B) | 8-word header: `magic` (`0x46544257` `"WBTF"`), `total_calls`, `cnt_sel14`, `cnt_sel15`, `cnt_sel1a`, `cnt_other`, `latched_14_15`, `ring_14_15_seq` |
| `0x64695f20..0x6469605f` | `0x140` (320 B) | 10 × 32-byte (8-word) tuples: **first-6** `r0 ∈ {0x14, 0x15}` write-once latch (`0x20..0xdf`) + **last-4** `r0 ∈ {0x14, 0x15}` rolling ring (`ring_14_15_seq & 3` at `0xe0..0x15f`) |
| `0x64696060..0x6469617f` | `0x120` (288 B) | Thumb-2 trampoline on exec page `0x64696000` |
| `0x64696180..0x6469619f` | `0x20` (32 B) | untouched guard gap below `0x646961a0` |

- **8-word tuple format:** `(call_idx, r0_sel, lr_funnel, caller_lr, wrapper_r8_r7, state_64653a78, sel1_641f0830, p0_p1_packed)`
  - `call_idx`: global 0-based `total_calls` ordinal claimed atomically via `ldrex`/`strex`.
  - `r0_sel`: entry `r0` (`0x14` or `0x15`).
  - `lr_funnel`: entry `lr` (`0x638e61c3`, `0x638e626f`, etc.).
  - `caller_lr` & `wrapper_r8_r7`: **Guard on `lr_funnel == 0x638e61c3 || lr_funnel == 0x638e626f`**: when true, `caller_lr = *(u32*)(sp_entry + 0x4c)` and `wrapper_r8_r7 = ((r8 & 0xffff) << 16) | (r7 & 0xffff)`; otherwise both MUST be `0`.
  - `state_64653a78`: `*(u32*)0x64653a78`.
  - `sel1_641f0830`: `*(u32*)0x641f0830` (captured BEFORE `FUN_63930bc4` runs teardown).
  - `p0_p1_packed`: `((*(u32*)0x641ef4f4 & 0xffff) << 16) | (*(u32*)0x641ef500 & 0xffff)`.
- **If the assembled trampoline exceeds `288 B` (`0x120`)**, reduce the write-once latch from 6 entries to 4 entries (`0x20..0x9f` latch, `0xa0..0x11f` ring, `0x120..0x25f` trampoline = 320 B). Do NOT grow past `0x6469617f`.

---

## Required Implementation (`research/deep_analysis/wall_b1_funnel_trace_mod/`)

1. **Module identity & files:**
   - Display name: `"Wall B1 Funnel Trace"` (SMOD v2, `bss=0`, `flags=0`, `hooks=0`, `on=off=wall_b1_funnel_trace_life`).
   - Log path: `"/tmp_bt/wall_b1_funnel_trace.log"`; add to `DEFAULT_PATHS` in `scripts/fetch_mod_log.py`.
   - Overlap gate in `build_wall_b1_funnel_trace.py`: MUTUALLY EXCLUSIVE with `WallB1GateTrace`, `RouteFStage3B1b`, `VcdPatch2304`, `RouteFStage3B2`; DISJOINT from `RouteFYuvProbe` (`0x64696300..0x646964ff`).
2. **Trampoline ABI (`wall_b1_funnel_trace_trampoline.S` at `0x64696060`):**
   - Preserve ALL entry registers (`r0..r12`, `lr`) and `sp_entry` + caller stack bytes! Save working registers + `lr` on entry (e.g., `push.w {r0-r3, r12, lr}` so `r4-r11` remain untouched, adjust stack offsets accordingly).
   - Fast path (`r0 != 0x14 && r0 != 0x15`): atomically increment `total_calls` (`+4`) and `cnt_sel1a` (`+16` if `r0 == 0x1a`) or `cnt_other` (`+20`), restore saved regs, replay **exact replaced instruction** `push.w {r4, r5, r6, r7, r8, sb, sl, fp, lr}` (`2d e9 f0 4f`), then `b.w 0x63930bc8`. Do NOT touch tuple slots on the fast path.
   - Slow path (`r0 == 0x14 || r0 == 0x15`): atomically increment `total_calls` (`+4`), `cnt_sel14` (`+8`) or `cnt_sel15` (`+12`); build the 8-word tuple; atomically claim write-once latch (`+24`, up to 6, `ldrex`/`strex` + `clrex` when full) and copy tuple; atomically claim rolling ring sequence (`+28`, `ldrex`/`strex`), copy tuple to slot `old_seq & 3`; restore saved regs; replay `push.w {r4, r5, r6, r7, r8, sb, sl, fp, lr}`; `b.w 0x63930bc8`.
   - No syscalls in the trampoline.
3. **Safety envelope (`wall_b1_funnel_trace.c` — match `WallB1GateTrace`):**
   - ON precheck: LE u32 at `0x63930bc4` == `0x4ff0e92d`; all `0x280` window bytes == `0`. Log `wall_b1_funnel_trace precheck=PASS stock_hook zero_0x280`.
   - ON write: install trampoline + tail `B.W`, verify scratch readback, write single aligned 32-bit `B.W` (`0x63930bc4 -> 0x64696060`) + `dmb sy`, read back `armed_hook_raw`, log `armed=PASS telemetry_only`.
   - OFF: read & log live 4 bytes at `0x63930bc4` (`off_hook_raw`); if owned, restore `0x4ff0e92d` via aligned 32-bit `str` + `dmb sy`; verify `off_hook_after=0x4ff0e92d`; two 50 ms `nanosleep` drains (`total_calls_drain1 == total_calls_drain2`); full trampoline byte readback (`trampoline_readback=PASS`); unused-slack dirty scan (`unused_slack=PASS`); dump header, 6 `first_14_15` latch tuples, and 4 `rolling_ring` tuples; verify `HEADER_MAGIC` and `drain_ok`; `zero_window()`, verify zero, log `status=PASS stock_restored`.
4. **Unicorn verification (`verify_wall_b1_funnel_trace.py --selftest`):**
   - Exercise `r0 ∈ {0x14, 0x15, 0x1a, 0x05}` with simulated `0x638e616c` (`lr=0x638e61c3`, `sub sp, #0x2c` + `push.w` stack frame), `0x638e6214` (`lr=0x638e626f`), and self-call (`lr=0x63931621`, verifying `caller_lr == 0` and `wrapper_r8_r7 == 0`).
   - Verify exact preservation of `r0..r12`, `lr`, caller stack words, `sp_exit == sp_entry - 0x24`, exact 9 pushed register words `{r4-r8, sb, sl, fp, lr}` at `[sp_exit..sp_exit+0x24)`, and branch target `0x63930bc8`.
   - Verify back-to-back calls (10+ calls): fast-path filtering (non-`0x14/0x15` leave latch/ring untouched), write-once saturation at 6, ring wrap at 4, monotonic `call_idx`, `p0_p1_packed`, `sel1_641f0830`, and full ON/OFF restore/drain/readback/slack/zero lifecycle.
5. **Offline bundle repack & full gate suite:**
   - Copy `WallB1FunnelTrace.mod` to `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/WallB1FunnelTrace.mod` and run `python3 build_custom_pack.py` (leave `RouteFYuvProbe.mod` and `WallB1GateTrace.mod` untouched). Verify `MLV2.TAR` members byte-match standalone `.mod`s and `manifest.json` / `run_a7m3_ram_test.py` pins.
   - Run the full `HANDOFF.md §6` gate suite with `FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`, plus `wave56.py`, `scripts/trace_rt_t14_selector.py selftest`, `scripts/decode_yuv_probe.py --selftest`, `verify_wall_b1_funnel_trace.py --selftest`, and static tool selftests (`picmap`, `picxref`, `gotxref`, `recscan`).

---

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE125B_REPORT.md` and append a **Wave 125b** section to `research/deep_analysis/WALL_B_TRACE.md`.
2. Report `WallB1FunnelTrace.mod`, `MLV2.TAR`, and `libJit.so` sizes + SHA-256s, exact `B.W` words, trampoline size, all Unicorn cases, and every §6 gate result.
3. State plainly that nothing was armed or touched on the camera and no commit was made. Concise summary (<= 25 lines).
