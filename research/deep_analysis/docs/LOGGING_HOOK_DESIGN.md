# Stage C — logging hook design

**Pipeline:** Claude does the thinking; Codex does the doing. Disassembly, helper C, builds, and hash pinning are Codex's work. Experiment design, evidence judgement, and verification stay with Claude.

## 1. Target and redirect mechanism

[Unverified-prior-stage] Stage A's closing recommendation names `0x646bb260`, the slot 6 word (`+0x18`) in vtable A for the selector context at `0x641fec38`. Stage B calls this the primary Stage C target when that recommendation exists; its copy-call trampoline is the alternate. Evidence: [ROW19_CALLER_TRACE.md](ROW19_CALLER_TRACE.md), final section; [SGC1_TRAMPOLINE_TRACE.md](SGC1_TRAMPOLINE_TRACE.md), final section.

[Proven-from-firmware] I re-read the 4.04 `av-cam.bin` bytes (SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). `0x646bb260` contains `21 49 7b 63`, the little-endian Thumb function pointer `0x637b4921` for `FUN_637b4920`. The named selector-context dump has vtable pointer `0x646bb248` at offset `+0x00`; slot 6 at `+0x18` is exactly `0x646bb260`. Evidence: raw image word; `M3K2_20261208T025348Z_context/mem_selector_context_0x641fec38.bin` (SHA-256 `8b6208fbde642d408acaa395a9080d31bf43151bcd3f9fe6dc6856ffadaead5b`); selector gates 39 and 54 in [trace_rt_t14_selector.py](scripts/trace_rt_t14_selector.py).

[Proven-from-firmware] `FUN_63ced432` loads the context from `[this+0x270]`, loads vtable A slot `+0x18`, and calls it with `blx r3` at `0x63ced4d0`. The replacement is a Thumb function pointer `0x648672e1` to the 396-byte interposer at `0x648672e0`. This is a data-pointer redirect, so there are no displaced instruction bytes and no PC-relative branch-range requirement. Evidence: bytes at `0x63ced4c4..0x63ced4d2`, bytes at `0x646bb260`, and the `FUN_637b4920` entry in the raw image.

[Proven-from-firmware] The same slot is also reached by three calls in `FUN_637b5268` at `0x637b52ec`, `0x637b52fc`, and `0x637b530c`; the staging method calls it at `0x63ced4d0`. All four set selector `r2=0`, so `r2` does not distinguish the consumers. The call return addresses do: raw Thumb LR values are `0x637b52ef`, `0x637b52ff`, `0x637b530f` for the gain helper and `0x63ced4d3` for the staging method. Evidence: re-decoded firmware bytes at those four call sites and the function extents in the local image map; [ROW19_CALLER_TRACE.md](ROW19_CALLER_TRACE.md), caller-channel section.

[Inferred] A write to this shared vtable word may also intercept calls from more than the named context; each record includes the context pointer so a later dump can separate contexts. The number of live vtable-A contexts is not established here.

## 2. Disassembly and live register state

[Proven-from-firmware] The vtable word itself is `21 49 7b 63` (`0x637b4921`); it redirects a call and does not replace a code window. The real accessor entry bytes and disassembly are:

```text
637b4920  43 68       ldr   r3, [r0, #4]
637b4922  99 42       cmp   r1, r3
637b4924  05 d2       bhs   0x637b4932
637b4926  3a b9       cbnz  r2, 0x637b4938
637b4928  43 69       ldr   r3, [r0, #0x14]
637b492a  78 20       movs  r0, #0x78
637b492c  00 fb 01 30 mla   r0, r0, r1, r3
637b4930  70 47       bx    lr
```

[Proven-from-firmware] At the real caller dispatch, instructions `0x63ced4c4..0x63ced4d0` set `r2=r7`, load `r0=[r4,#0x270]`, set `r1=r6`, load vtable A from `[r0]`, load its `+0x18` entry, and execute `blx r3`. Thus the accessor receives `r0=context`, `r1=selected row index`, `r2=selector`; the stock call returns to `0x63ced4d2` with Thumb link `0x63ced4d3`. The original accessor reads the row at `context+0x14 + 0x78*r1` when `r1 < context[+4]` and `r2 == 0`; otherwise it returns its fallback pointer. Evidence: raw image bytes at the caller and accessor; selector gate 54.

[Proven-from-firmware] The gain-helper call setup at `0x637b52e0..0x637b52ec` loads `r0=[r4,#0x270]`, passes its selected row index in `r1`, sets `r2=0`, and calls the same slot with `blx r3`. Its first return is `0x637b52ee` / raw LR `0x637b52ef`; the other two return at `0x637b52fe` and `0x637b530e`. Evidence: raw image bytes for the three indirect calls and surrounding argument setup.

[Proven-from-firmware] At the staging call, the hook entry sees `r0=context`, `r1=selected row index`, `r2=selector`, `r3=the loaded vtable function pointer`, `r4=outer-controller this`, `r5=the staging destination base`, `r6=selected row index`, `r7=selector`, and `lr=0x63ced4d3`. The gain helper passes `r0=context`, `r1=selected row index` (from `r7` at the first call), `r2=0`, `r3=the loaded vtable function pointer`, and `lr=0x637b52ef`; its saved `r4-r12` remain its own live caller values. These are call contracts; the harness seeds deterministic sentinel values for otherwise unspecified preserved registers and does not claim to capture a camera register dump. Evidence: raw caller instructions and the emulated register entry captured by the harness.

[Emulated] The interposer saves all registers and APSR, calls the original accessor through its absolute Thumb pointer `0x637b4921`, records the returned pointer and the entry LR, then restores the accessor's caller-visible state. The Unicorn control and hooked states match through the caller resume for both the staging and first gain-helper call. Evidence: the built `hook_trampoline.bin` and the final `hook_harness.py selftest` result in §5.

## 3. Scratch record format

[Inferred] The 1808-byte record region begins at `0x64860000`. All words are little-endian.

| Offset | Size | Meaning |
|---|---:|---|
| `+0x00` | 4 | Magic `0x31434753` (`SGC1` in little-endian bytes) |
| `+0x04` | 4 | Format version, `2` |
| `+0x08` | 4 | Monotonic sequence count; the high bit is reserved and count stops before it is set |
| `+0x0c` | 4 | Overwrite count; `0xffffffff` means a reservation or counter race made loss unknown |
| `+0x10` | 64 × 28 | 64-slot ring, seven `u32` words per record |

[Inferred] Each ring record is `sequence`, `context`, `selected_row`, `selector`, `returned_row_pointer`, `returned_row_w27`, and raw Thumb `caller_LR`. The w27 field reads `[returned_row_pointer+0x6c]` only when selector is zero and the returned pointer matches the context's in-range `rt_t14` row; otherwise it is `0xffffffff`. A slot's sequence high bit marks an in-progress write; the final sequence word is published after the fields. The assembly uses one `LDREX/STREX` attempt and never spins.

[Emulated] For the named row-19 staging fixture, the first record is `(1, 0x641fec38, 19, 0, 0x642008e8, 1154, 0x63ced4d3)`. Evidence: harness record gate in §5.

## 4. Install and undo sequences

[Inferred] The helper levels are 86 (`hook`) and 87 (`hook_off`). They write RAM through the existing `/dev/mem` `pwrite64`/`pread64` helpers. The selected code span is `0x648672e0..0x6486746c`; the full LIRO code window is `0x64864000..0x64868000`. The record region is the first `0x710` bytes of the SHM window `0x64860000..0x64864000`.

### Install, level 86

1. [Inferred] Check firmware identity, then read the vtable word. Continue only if it is the exact stock bytes `21 49 7b 63` (`0x637b4921`). Any other value returns `-16` without repairing it.
2. [Inferred] Read the current 396-byte code span and the 1808-byte scratch span. Refuse foreign state: an unowned code span must be at least 99% near the observed `0xaa` poison; unowned scratch must be at least 97% near it; every 256-byte block of each 16 KiB window must be at least 89% near it. The selected spans and all window blocks pass those floors in both named dumps (§5). An already installed redirect is not overwritten by another install attempt.
3. [Inferred] Write the 396-byte interposer first and read it back byte-for-byte. A write/read-back failure attempts a verified rollback and leaves the vtable stock.
4. [Inferred] Initialize the 1808-byte SHM record region with magic/version 2 and an empty ring; write it and read it back. A failure rolls back prior writes; the vtable remains stock.
5. [Inferred] Write replacement pointer `0x648672e1` to `0x646bb260` last and read it back. If verification fails, restore and verify the stock pointer before rolling back code and scratch. If the stock-pointer restore itself cannot be verified, the redirect state is uncertain; code and scratch are retained for a possible live function-pointer target and the helper reports `-5`. The existing `/dev/mem` write path cannot guarantee recovery from a failed final write plus failed restore, so treat that error as an unsafe state requiring operator recovery, not as a successful refusal.

[Inferred] Refusal codes are `-22` for identity/size checks, `-5` for memory I/O or failed restore verification, `-12` for code/scratch write verification, and `-16` for a non-stock redirect or unexpected/foreign LIRO contents. Every helper write is followed by read-back verification. No firmware file is written.

### Undo, level 87

1. [Inferred] Read the vtable word. If it is already stock, report a no-op.
2. [Inferred] Otherwise require the exact pointer `0x648672e1`, exact interposer bytes, a valid SGC1/version-2 scratch header and ring, and passing LIRO poison-window checks. Any mismatch returns `-16` and writes nothing.
3. [Inferred] Restore `21 49 7b 63` at `0x646bb260` and read it back. The code and records remain inert in RAM so the captured ring is available for the next read-only SHM dump. A restart or battery pull discards the RAM changes and records.

## 5. Harness results and gates

[Emulated] `research/deep_analysis/scripts/hook_harness.py selftest` maps the pinned `av-cam.bin` at `0x635c6000`, overlays the named context and `rt_t14` dumps, seeds `sgc1_param` at its real address from the named dump, and executes real staging and gain-helper dispatch bytes plus the real accessor. It compares stock control to each hooked path. The outer-controller address and caller stack are deterministic emulator fixtures; the context, table, and `sgc1_param` bytes come from named dumps. The staging case starts at its call setup with `r6=19` and `r7=0`, so it does not execute the preceding mode-ID lookup. The gain case starts at `0x637b52e0` with the call-site row index `r7=41`, so it does not execute the helper's preceding candidate-to-row mapping. Evidence: harness fixture declarations and gates below.

| Named check | Result |
|---|---|
| `[Emulated]` Firmware hash, vtable word, real dispatch bytes, accessor entry | PASS |
| `[Emulated]` Named context, `rt_t14`, and `sgc1_param` fixtures establish row 19 | PASS; row `+0x6c` and `sgc1_param+0x9c` are 1154 |
| `[Emulated]` 396-byte code span at `0x648672e0` is ≥99% near-AA poison in both named code dumps | PASS; 0.995 / 0.997 |
| `[Emulated]` 1808-byte scratch span is ≥97% near-AA poison in both named SHM dumps | PASS; 0.975 / 0.975 |
| `[Emulated]` Every 256-byte code-window block meets the installer's 89% poison floor | PASS; minima 0.8984 / 0.9023 |
| `[Emulated]` Every 256-byte SHM-window block meets the installer's 89% poison floor | PASS; minima 0.9062 / 0.8984 |
| `[Emulated]` Interposer embeds absolute Thumb accessor pointer and fits LIRO slot | PASS; 396 bytes, SHA-256 `db4664d4be7a7a4073b327c7bc8797033ce037bdd84a309db59bc8df172ec70c` |
| `[Emulated]` Stock staging call executes real accessor and returns through caller | PASS; result `0x642008e8`, resume `0x63ced4d2`, raw LR `0x63ced4d3` |
| `[Emulated]` Hook restores `r0-r12`, SP, LR, flags, and caller resume state | PASS; full captured state matches control |
| `[Emulated]` SHM header and first record capture caller LR, context, row, selector, result, and w27 | PASS; header `(SGC1,2,1,0)`, record `(1,0x641fec38,19,0,0x642008e8,1154,0x63ced4d3)` |
| `[Emulated]` Accessor result, context, `rt_t14`, and `sgc1_param` remain unchanged | PASS |
| `[Emulated]` Real gain-helper call is distinguished by its saved LR | PASS; row 41, return `0x64201338`, raw LR `0x637b52ef` (call site `0x637b52ec`) |
| `[Emulated]` SP and caller's saved stack frame are preserved | PASS |
| `[Emulated]` No persistent write outside SHM beyond temporary stack saves | PASS; stack spills are restored before return |
| `[Emulated]` 64-slot ring wraps after 66 calls | PASS; count 66, overwrite count 2, sequence order valid including LR |

[Inferred] The full HANDOFF §6 gate suite and requested newer gates were rerun with the HANDOFF firmware path exported. Every required command exited 0:

| Gate | Result |
|---|---|
| `wave40.py selftest` | PASS, 47/47 |
| `wave45.py selftest` | PASS, 25/25 |
| `wave47.py selftest` | PASS, 16/16 |
| `wave48.py selftest` | PASS, 34/34 |
| `wave49.py selftest` | PASS, 34/34 |
| `wave50.py selftest` | PASS, 32/32 |
| `wave51.py selftest` | PASS, 22/22 |
| `wave52.py selftest` | PASS, 29/29 |
| `wave53.py selftest` | PASS, 15/15 |
| `wave54.py selftest` | PASS, 35/35 |
| `wave55.py selftest` | PASS, 21/21 |
| `linux/rt_table.py --selftest` | PASS, 37/37 |
| `linux/diff_dump.py --selftest` | PASS |
| `linux/extract_result.py --selftest` | PASS, 6/6 |
| `m3og.py --selftest` | PASS, 0 failed |
| `wave56.py selftest` | PASS, 35/35 |
| `wave57.py selftest` | PASS, 17/17 |
| `wave58.py selftest` | PASS, 18/18 |
| `wave59.py selftest` | PASS, 42/42 |
| `wave60.py selftest` (already present from the prior chain state) | PASS, 31/31 |
| `trace_rt_t14_selector.py selftest` | PASS, 59/59 |
| `hook_harness.py selftest` | PASS, 15/15 |
| `bash -n linux/vtotal_bias_stage2.sh` | PASS |

[Inferred] Supplemental `vdispatch.py selftest` passed. Supplemental `gotxref.py selftest` did not complete; it was stopped after a long scan (exit 130). It is not in HANDOFF §6, and no hook correctness claim here depends on it. The vtable target, call-site bytes, and row contract were re-derived directly from the image and the passing selector trace.

[Inferred] The full helper build succeeded with Zig 0.13.0 using Zig caches in `/tmp`. `hook_trampoline.bin` is 396 bytes, SHA-256 `db4664d4be7a7a4073b327c7bc8797033ce037bdd84a309db59bc8df172ec70c`. `libJit_m3og_hook.so` is 58,188 bytes, SHA-256 `80a37cb6d14187df63205bb22f6e42dfd80afb55806cfd242fe6e0586116f562`; `libJit_m3og_hook_off.so` is 56,616 bytes, SHA-256 `5a4e05c75878b1bc5978c8fb4e799a71163f020a313ce396fdfd8985bccbf66f`. Both library hashes are pinned in `m3og.py`'s `STEPS`. `readelf` showed the `libJit.so` SONAME and no `DT_NEEDED` dependencies; `nm -D --undefined-only` returned no imports.

[Inferred] Development run notes: the first full-suite invocation did not export `FW` and stopped at `wave40` with “set FW to av-cam.bin”; the complete rerun exported the HANDOFF path and passed. The first vtable-harness run had a bad synthetic outer-object fixture and failed before the control return; the fixture was corrected to hold the named context pointer at `[outer+0x270]`. During final review, firmware call-site disassembly showed the vtable slot also serves the gain helper; the logger and harness were extended to record and check raw LR before the final 15/15 pass. A later spot-check mistakenly invoked `m3og.py --selftest` with plain `python3`; it failed at import because that interpreter lacks `Crypto`/`Cryptodome`. The documented venv invocation then passed with 0 failures; no gate was changed. An earlier copy-call candidate was discarded after I confirmed Stage A had named the vtable word. No HANDOFF §6 or wave gate assertion was changed. The first two build attempts hit Zig cache issues; the full build succeeded with both Zig caches in `/tmp`.

## 6. What this cannot show, and what one run would teach

[Inferred] The helper writes code and data with `/dev/mem` `pwrite64` and verifies them by reading memory back. It contains no explicit data-cache or instruction-cache synchronization. Read-back proves the RAM bytes, not that the camera core's cached vtable load sees the new pointer or that instruction fetch sees the new code. **This is an install blocker:** do not treat levels 86/87 as run-ready until Claude reviews and resolves cache visibility for the actual camera process. No cache behavior is modeled by the harness.

[Inferred] The harness also cannot model camera hardware, real frame timing or instrumentation overhead, hardware memory ordering, concurrent selector calls or table updates, concurrent access to `sgc1_param`, or any peripheral effects. The hook itself does not read or write `sgc1_param`; its emitted `DMB` instructions and single-attempt exclusive ring are only emulated in Unicorn.

[Inferred] A camera run during a chosen observation period could show that this vtable slot fired and record its raw caller LR, context pointer, selected row index, selector argument, returned row pointer, and returned row's w27. The raw LR separates the known staging call (`0x63ced4d3`) from the three known gain-helper calls (`0x637b52ef`, `0x637b52ff`, `0x637b530f`); another LR would identify an unclassified caller for follow-up. The record has no mode-ID field; mapping its context to a mode ID needs separate context evidence. If that evidence identifies mode ID 7, a staging-call / row-19 / selector-zero record would show the accessor returned row 19 on that firing. It would **not** prove that `FUN_63ced432` runs for the drive's 4K24 path or that its returned row becomes the later `sgc1_param` staging block; those links remain unresolved. No camera result is claimed here.

## 7. Operator command and camera-state notes

[Inferred] The following is the requested future command sequence, **not an instruction to run now**. The hook is blocked pending cache review. The camera was not touched in this task.

```sh
./linux/vtotal_bias_stage2.sh --hook-dry --firmware-shown 4.04
./linux/vtotal_bias_stage2.sh --hook --firmware-shown 4.04
# Leave service mode; return to movie mode and select 4K 24p in the same power-on.
# Let the normal selector path run; do not restart or pull the battery.
./linux/vtotal_bias_stage2.sh --hook-off-dry --firmware-shown 4.04
./linux/vtotal_bias_stage2.sh --hook-off --firmware-shown 4.04
./linux/vtotal_bias_stage2.sh --liro-shm --firmware-shown 4.04
```

[Inferred] Install and off use the powered camera in the existing service / USB Mass Storage helper workflow, with recording stopped because that helper session pauses the imaging path. The observation period is in ordinary movie mode, ideally the 4K24 mode associated with ID 7. Reconnect for off and the read-only SHM dump without restarting between install, observation, off, and dump. A restart or battery pull clears this RAM hook and its records. These state notes do not prove when the selector function executes.

[Inferred] No camera, service mode, USB, sudo, firmware write, or `linux/vtotal_bias_stage2.sh --go` action was performed. No commit was made.
