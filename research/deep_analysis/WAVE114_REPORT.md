# Wave 114 — Codex build and static handoff

**Pipeline (binding; HANDOFF.md §7a):** Claude owns experiment design, evidence judgement, and verification. Codex owns disassembly, decompilation, helper C, builds, and hash pinning. The two-clip order below follows the authorized brief; Claude owns interpretation of the camera logs.

## Track A — IPC owner lookup

- [Proven-from-firmware] `av-cam.bin` at `0x635e3b70` (20 bytes) loads a GOT-indexed object, follows `[object+0x14]`, loads a method at `[object+0x2e4]`, and calls it with `blx r3`. The wrapper is an indirect object-method call. Its disassembly does not encode a mailbox, queue, message port, MMIO doorbell, task ID, or co-processor ID. The derived method slot at `0x635c6398` is zero in the on-disk image, so this image does not resolve the runtime destination. Evidence: Capstone disassembly of `av-cam.bin` at `0x635e3b70`; literal values at `0x635e3b84` and `0x635e3b88`.
- [Proven-from-firmware] `0x6396b3ec` (`FreeRdv`) constructs command `0x000d` and token `0x55`, calls the wrapper, then checks response command `0x800d` and token `0x55`; its error-string references identify return-code and component-mismatch checks. The bounded caller disassembly contains no frame-geometry, line-count, or strip-count validation. Evidence: `av-cam.bin` disassembly at `0x6396b3ec` and strings at `0x63f26061` / `0x63f2608c`.
- [Proven-from-firmware] `0x6396b2c8` (`Free`) constructs command `0x0004` and token `0x55`, calls the same wrapper, then checks response `0x8004` and token `0x55`. Its bounded caller disassembly contains no frame-geometry, line-count, or strip-count validation. Evidence: `av-cam.bin` disassembly at `0x6396b2c8` and error strings at `0x63f25ff7` / `0x63f2601f`.
- [Inferred] The reviewed `0x63778b1c` descriptor path passes fields `+4`, `+0xc`, and `+0x10`; parsed live ring dumps identify these as handle, frame tick, and constant `0x54`. The payload carries no geometry, so any geometry-mismatch rejection would have to depend on peer-side state. Evidence: `camera_logs/20261214_{165004,183746,201242}/route_f_yuv_probe.log` and the reviewed descriptor trace.
- [Inferred] The receiver, command handler, and processor/block remain unidentified. The bounded CFG/string pass found no consuming dispatch entry or handler for either command, and the indirect destination is unresolved in the image. Therefore the evidence does not settle whether the receiver is on this ARM core, the MIPS VCD, or another block; handler-owned geometry state is also unknown. The sender's response checks do not answer that question. Ghidra pseudocode requests for these functions hit its 2 GiB heap limit; the bounded Capstone pass supplied the caller facts above.

## Track B — probe gate-state additions

- [Inferred] The OFF dump set now includes `apl_gate_60d8`: VA `0x641ef4f4`, length `0x30`; `apl_gate_6098`: VA `0x641ef50c`, length `0x30`; and `apl_desc_ring2`: aligned dump base `0x641f0998`, length `0xc0`. The ring-2 log line names the halfword cursor and alignment: `apl_desc_ring2_cursor=641f099e dump_base=641f0998 halfword_aligned=yes`. Evidence: `route_f_yuv_probe_mod/route_f_yuv_probe.c` constants and dump calls.
- [Inferred] The mid-REC address list remains positional for its original 12 entries; the full 16-word list is:

  | Index | Address | Field |
  |---:|---:|---|
  | 0 | `0x64653a20` | existing runtime flag word |
  | 1 | `0x64653a78` | existing profile-0 state word |
  | 2 | `0x64653b18` | existing descriptor-count word |
  | 3 | `0x641f082c` | existing selector word |
  | 4 | `0x641f0830` | existing selector word |
  | 5 | `0x641f0844` | descriptor-ring cursor |
  | 6 | `0x641f0850` | buffer-address field |
  | 7 | `0x641f0884` | descriptor-ring cursor |
  | 8 | `0x641ef77c` | port field |
  | 9 | `0x641ef784` | existing port-adjacent field |
  | 10 | `0x641ef7b4` | port field |
  | 11 | `0x641ef7bc` | existing port-adjacent field |
  | 12 | `0x64653a24` | invalidation-branch byte, captured in its containing word |
  | 13 | `0x641ef4f4` | gate-table profile-0 word |
  | 14 | `0x641ef50c` | gate-table profile-0 word |
  | 15 | `0x641f099c` | aligned word containing halfword cursor `0x641f099e` |

- [Proven-from-firmware] Firmware references identify words 5 and 7 as ring cursors, word 6 (`0x641f0850`) as a buffer-address field, and descriptor records beginning at `0x641f0848` with `0x14` stride and fields `{status, handle, buffer, tick, 0x54}`. The decoder now labels word 6 `profile0_ring_buffer_address`. Evidence: functions `0x63778ab4`, `0x63778b1c`, `0x63778a8c`, plus the probe's source-address map.
- [Inferred] The task-supplied recheck of `camera_logs/20261214_{165004,183746,201242}/route_f_yuv_probe.log` reports words 8 and 10 (`0x641ef77c`, `0x641ef7b4`) as ports reading zero under the stall and verifies the ring-2 cursor at `0x641f099e`. After STOP in C0268, slot 0 is active and slot 1 cleared, matching stock C0267's pattern. Evidence: the named camera logs and reviewed ring dumps.
- [Inferred] `MIDREC_SNAPSHOT_WORDS` is 16 and `MIDREC_SNAPSHOT_LEN` is `0x40`; the snapshot starts at scratch offset `0xa0`. The existing echo-back integrity comparison covers all 16 source addresses. Capture remains gated by `slot136_calls == 0x20`. The three OFF dumps and appended mid-REC reads are read-only with respect to those firmware addresses. Evidence: probe C source and builder source gates.

## Track C — built and pinned modules

- [Inferred] `WallB1Shrink2048MinusH1.mod` contains 28 write targets. Its row list omits only YC row 1 H1 at `0x6433a37a` (mem ID `0x02d7`) and retains H2 at `0x6433a384`; the other 27 rows match `wall_b1_shrink2048_mod` byte-for-byte. The 28-entry `previous[]` array, all-stock ON precheck, stock-or-patched OFF precheck, and rollback/readback lifecycle are present. Log: `/tmp_bt/wall_b1_shrink2048_minus_h1.log`. Evidence: row-list comparison, `wall_b1_shrink2048_minus_h1_mod/wall_b1_shrink2048_minus_h1.c`, and successful module build.
- [Inferred] `RouteFStage3B1b2048.mod` targets one geometry word, with `REWRITE_STOCK=0x08700f00` and `REWRITE_TARGET=0x08000f00`, plus its hook pointer. Its trampoline stores the observed pre-value before the comparison. OFF telemetry prints `rfs3b1b_rewrite=matched observed=...` or `rfs3b1b_rewrite=skipped observed=...`, including the no-match case. The unique log filename is `route_f_stage3b1b_2048.log` on an eligible writable card mount; fallback log: `/tmp_bt/mods/route_f_stage3b1b_2048.log`. Evidence: `route_f_stage3b1b_2048_mod/route_f_stage3b1b_2048.c`, Capstone trampoline gate, and successful module build.
- [Inferred] `RouteFYuvProbe.mod` uses one hook slot, table entry 136, and retains the `slot136_calls == 0x20` capture trigger. Its log is `/tmp_bt/route_f_yuv_probe.log`. Evidence: probe C/assembly source and successful module build.
- [Inferred] Built module pins:

  | Artifact | Bytes | SHA-256 | Target count | Log path |
  |---|---:|---|---|---|
  | `WallB1Shrink2048MinusH1.mod` | 2460 | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` | 28 writes | `/tmp_bt/wall_b1_shrink2048_minus_h1.log` |
  | `RouteFStage3B1b2048.mod` | 8136 | `1463076035322887d07597448510a01ddd597c5da94563255c01c588f8444655` | 1 geometry word + 1 hook pointer | card mount `route_f_stage3b1b_2048.log`; fallback `/tmp_bt/mods/route_f_stage3b1b_2048.log` |
  | `RouteFYuvProbe.mod` | 7880 | `6d7b5321125814318a79ad6c8b4c734c1ee9d3ec55f920f9ca8650cca74ce6ef` | 1 hook slot | `/tmp_bt/route_f_yuv_probe.log` |

- [Inferred] The three artifacts were staged into the private kit checkout's `MLV2.TAR`; each TAR member was byte-compared with its standalone module. `manifest.json` and `run_a7m3_ram_test.py` pins were updated. Pack hashes: `MLV2.TAR` 399360 bytes, SHA-256 `d483f2f3bc9bc7ea9a4db7ac2055d7187d73142a5cb7cef2a39b5e3a54ef9696`; `libJit.so` 17116 bytes, SHA-256 `2d4aecfb99c29e2e700e4301f233a785b5f4a1779b9184c7713f66ff7067158e`. Evidence: offline pack build and verification in `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`; manifest, runner pins, and TAR member byte comparisons.
- [Inferred] No new Stage3B2 variant was built or staged. The probe additions and all three builds passed their source/build gates; the probe trampoline is 160 bytes and remains within capacity. `scripts/decode_yuv_probe.py --selftest` passes after the field-label correction. Evidence: builder output, Capstone checks, and decoder selftest.
- [Inferred] The task-supplied C0264/C0266/C0268 logs show every `McAvcYcData` size pair as `08000f00`; Stage3B2's trampoline rewrites only a pre-value of `0x08700f00`. This is why Stage3B2 is excluded from the camera plan. Evidence: `camera_logs/20261214_{165004,183746,201242}/route_f_yuv_probe.log` and the Stage3B2 source predicate.

## Operator sequence for Claude's review

- [Inferred] One cold boot, Clip A: turn ON `WallB1Shrink2048MinusH1`, then turn ON `RouteFYuvProbe`; after both report their expected prechecks and armed lines, record Clip A. Turn OFF in reverse order: probe first, shrink second. Expected ON lines are shrink `apl_templates=patched targets=28`, `precheck=PASS all_stock`, `armed=PASS`; probe `route_f_yuv_probe_on precheck=PASS hook_stock scratch_zero`, `route_f_yuv_probe_on armed=PASS geometry_writes=0`. Evidence: module lifecycle log strings and the authorized sequence.
- [Inferred] Without rebooting, Clip B: turn ON `WallB1Shrink2048MinusH1`, then ON `RouteFStage3B1b2048`, then ON `RouteFYuvProbe`; after the prechecks and armed lines, record Clip B. Turn OFF in reverse order: probe, Stage3B1b2048, shrink. Expected ON lines are shrink as above; Stage3B1b `rfs3b1b_precheck=PASS pointer=stock cold_window=0x180 zero` and `rfs3b1b_armed=1/1 target=3840x2048 (0x08000f00)`; probe as above. Evidence: guarded module lifecycle strings and the authorized sequence.
- [Inferred] After Clip B, preserve the Stage3B1b OFF line `rfs3b1b_rewrite=... observed=...` exactly as logged; its OFF completion line is `route_f_stage3b1b_off=PASS snapshots_preserved=1`. Claude owns the evidence judgement on the observed value. Evidence: `emit_raw_words()` and `route_off()` in the Stage3B1b source.

## Full gate suite and limits

- [Inferred] The first gate invocation lacked `FW`: Wave 40 and Wave 45 stopped on the missing firmware setting, and Wave 48 skipped firmware checks. I reran the full suite with `FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`; no gate was adjusted. Results from that rerun:

  | Gate | Result |
  |---|---|
  | `wave40.py` | PASS, 47/47 |
  | `wave45.py` | PASS, 26/26 |
  | `wave47.py` | PASS, 16/16 |
  | `wave48.py` | PASS, 34/34 |
  | `wave49.py` | PASS, 37/37 |
  | `wave50.py` | PASS, 33/33 |
  | `wave51.py` | PASS, 22/22 |
  | `wave52.py` | PASS, 29/29 |
  | `wave53.py` | PASS, 15/15 |
  | `wave54.py` | PASS, 35/35 |
  | `wave55.py` | PASS, 21/21 |
  | `linux/rt_table.py --selftest` | PASS, 37/37 |
  | `linux/diff_dump.py --selftest` | PASS |
  | `linux/extract_result.py --selftest` | PASS, 6/6 |
  | `windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` | PASS, exit 0, 0 failed |
  | `wave56.py` | PASS, 35/35 |
  | `scripts/trace_rt_t14_selector.py selftest` | PASS, 66/66 |

- [Inferred] The decoder selftest also passed after the label correction (`decode_yuv_probe selftest: PASS`). The initial missing-`FW` failures were setup failures; the corrected full run passed, and no gate was changed. Evidence: captured gate command outputs.
- [Inferred] This work cannot identify the IPC receiver or its processor, cannot establish handler-side geometry state, and cannot show whether a camera clip succeeds. No camera script, service mode, USB, sudo, or `--go` action was used, and no clip was recorded. The C2 observed pre-value remains unknown until the operator runs Clip B and Claude reviews its log. No firmware was flashed and no commit was made. Evidence: this task's execution scope and the absence of runtime capture data.
