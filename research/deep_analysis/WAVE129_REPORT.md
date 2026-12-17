# Wave 129 — Wall B1 error trace, Unicorn verification, and offline repack

**PIPELINE (binding, `HANDOFF.md` §7a):** [Inferred] Claude does the thinking; Codex does the doing. Disassembly, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. This report records the mechanical build and gate results for review.

## Hook and trampoline

- **[Proven-from-firmware]** The builder matched `av-cam.bin` at 18,449,784 bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Hook `0x639383a4` contains `02 4b 01 22` (`ldr r3, [pc, #8]; movs r2, #1`); the tail at `0x639383a8` is `add r3, pc; strb r2, [r3]; bx lr`. The `0x64695f00..0x6469617f` scratch window is zero in the pinned firmware. Evidence: `build_wall_b1_err_trace.py` firmware identity, hook/tail disassembly, and window checks.
- **[Inferred]** The built trampoline is 308 bytes (`0x134`) inside the 320-byte (`0x140`) execution envelope, leaving 44 zero bytes (`0x2c`) after it in the `0x280` window. The 99 decoded Thumb instructions include four exclusive update loops for `total_calls`, the caller counter, the first-four latch count, and the ring sequence. The image contains seven in-range constants, no calls or syscalls, and one patched return `B.W` to `0x639383a8`. The hook branch is `0x963cf15d`; the return branch is `0x9138f6a2`. Evidence: final builder output and disassembly gates.
- **[Inferred]** The frame pushes 56 bytes, allocates a 32-byte tuple, then sets `r11` to the tuple base. Thus `caller_sp = r11 + 0x58`; the saved entry LR/r4/r5/r6 are at `r11+0x54`, `r11+0x30`, `r11+0x34`, and `r11+0x38`. Caller fields resolve to `[r11+0x70]` for RCV `[sp_entry+0x18]`, `[r11+0x21c]` for Expand `[sp_entry+0x1c4]`, and `[r11+0x8c]`/`[r11+0x90]` for Execute `[sp_entry+0x34]`/`[sp_entry+0x38]`. Evidence: trampoline source and the caller-stack fixtures in `verify_wall_b1_err_trace.py`.
- **[Inferred]** Each tuple is `(call_idx, lr_caller, r4, r5, reg_or_dims, ctx_w0, state_64653a78, p0_p1_packed)`. The three verified LR classes are `0x6393964c` (RCV), `0x63958ae0` (Expand), and `0x63958ca2` (Execute); other LRs increment `cnt_other`. Header words are magic `0x54454257` (`WBET`), total calls, the three caller counters, other count, first-four latch count, and ring sequence. Evidence: `wall_b1_err_trace_trampoline.S`, C header logging, and Unicorn tuple/counter checks.
- **[Inferred]** The module is 4,920 bytes, with 4,852 code bytes, FNV-1a `0x3edde2d3`, and SHA-256 `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42`. Builder relocation, data, source-contract, firmware, branch, trampoline, and SMOD gates passed. Stack-usage reporting was skipped because this Zig clang build emitted no `.su` file.

## Unicorn verification

- **[Inferred]** The caller matrix invoked all four LR categories and checked tuple values for caller LR, `r4`, `r5`, dimensions, each caller stack word, state, and packed `p0/p1`. It verified `r5=7` for the RCV site and `r5=incoming r2` for Expand and Execute. Evidence: final `verify_wall_b1_err_trace.py --selftest` output.
- **[Inferred]** Ten calls saturated the first-four write-once slots and wrapped the rolling ring. Final header counters were `(total=10, rcv=3, expand=3, execute=2, other=2, latched=4, ring_seq=10)`. Evidence: tuple and header assertions in `check_call_matrix()`.
- **[Inferred]** Every trampoline call preserved `{r0, r1, r4-r12, lr}`, caller `sp`, and caller stack bytes. It set `r3=0x00d5070c` and `r2=1`; executing the original tail at `0x639383a8` set `byte[0x64688ab8]` to `1` and returned to the Unicorn sentinel. Evidence: `trampoline_call()` and the stock-tail replay check.
- **[Inferred]** ON installed one aligned 32-bit hook word after stock-hook and zero-window checks, and verified the live hook/trampoline/slack. Clean OFF restored stock, observed three equal `total_calls` reads after two 50 ms polls, logged both tuple banks, and zeroed all `0x280` bytes. Timeout OFF restored stock after 30 polls / 1,500 ms, logged `zero_window=SKIPPED_DRAIN_FAIL`, and retained the trampoline and diagnostics. Evidence: Unicorn ON, clean OFF, and timeout OFF cases.

## Offline repack

- **[Inferred]** `WallB1ErrTrace.mod` was copied into the private kit and `build_custom_pack.py` rebuilt the pack offline. `MLV2.TAR` is 440,320 bytes, SHA-256 `db6f48b451bd626055f50287b2234b34b703c9bff52a49be2074bbc210a1a97a`; `libJit.so` is 17,116 bytes, SHA-256 `9b0e288afca1448b1c36a0362f4419911989a9e2ee85014c73b250e4abc794ce`. Its change from the template is digest-only.
- **[Inferred]** All 30 `.mod` members byte-match their `components/` files. All seven protected module hashes match the k47 pins: `RouteFYuvProbe.mod`, `WallB1GateTrace.mod`, `WallB1FunnelTrace.mod`, `WallB1Shrink2048MinusH1.mod`, `WallB1TeardownTrace.mod`, `WallB1MaskTrace.mod`, and `WallB1WrapperTrace.mod`. Evidence: offline archive/component comparison and SHA-256 audit.
- **[Inferred]** `manifest.json` and `run_a7m3_ram_test.py` pin the rebuilt archive and library. Their SHA-256 values are `2d556a586454ef9cfc9af5e363a4578fcc452c810e495efaeef90d15f719e7ce` and `db5b62e681f3571a4c410cbf67f94eff4ba009d2c62db28e648fca7b2d0f578c`. The new module is listed as 4,920 bytes with the hash above. `fetch_mod_log.py` includes `/tmp_bt/wall_b1_err_trace.log` in `DEFAULT_PATHS`.

## Gate results

**[Inferred] All 15 literal `HANDOFF.md` §6 commands passed**, with `FW` set to the pinned firmware:

- `wave40.py selftest` — 47/47; `wave45.py` — 26/26; `wave47.py` — 16/16; `wave48.py` — 34/34.
- `wave51.py selftest` — 22/22; `wave52.py` — 29/29; `wave53.py` — 15/15; `wave55.py` — 21/21.
- `wave49.py selftest` — 37/37; `wave50.py` — 33/33; `wave54.py` — 35/35.
- `linux/rt_table.py --selftest` — 37/37; `linux/diff_dump.py --selftest` — PASS; `linux/extract_result.py --selftest` — 6/6.
- `windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` — PASS, 0 failed.

**[Inferred] All four additional Wave 129 gates passed:** `wave56.py selftest` — 35/35; `trace_rt_t14_selector.py selftest` — 66/66; `decode_yuv_probe.py --selftest` — PASS; `verify_wall_b1_err_trace.py --selftest` — PASS. The same gate log records the command and exit status for all 19 runs at `/tmp/wave129-gate-results.txt`.

## Limits and scope

- **[Inferred]** This offline build and Unicorn model do not establish live hook reachability, actual camera register/stack traffic, cache behavior, real drain timing, on-camera logging, or recording behavior. The two-clip operator procedure is in `WALL_B_OPERATOR_RUNBOOK.md`.
- **[Inferred]** No camera, service mode, USB, `sudo`, flash, or commit was used. No firmware was written. Evidence: the commands executed in this pass and the explicit task scope.
