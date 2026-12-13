# Brief k12 — `RouteFStage3B0.mod`: read-only observation mod (build + Unicorn verify)

**Owner:** codex. **Deliverables, and nothing else:**
- `research/deep_analysis/route_f_stage3b0_mod/route_f_stage3b0.c`
- `research/deep_analysis/route_f_stage3b0_mod/build_route_f_stage3b0.py`
- `research/deep_analysis/route_f_stage3b0_mod/test_route_f_stage3b0_unicorn.py`
- `research/deep_analysis/route_f_stage3b0_mod/README.md`
- `research/deep_analysis/route_f_stage3b0_mod/build/RouteFStage3B0.mod`
- the `st3b0` + DMM additions to `step3a_dump_mod/` (§6 only)

**Standing constraints, plus these overrides:** do **not** touch the camera, service mode, USB or
`sudo`. Do **not** flash anything. Do **not** commit. Do not modify
`/home/brennan/Downloads/a7iii-mods-private-main/`, `FINDINGS.md`, or any other `*_mod/`
directory except `step3a_dump_mod/` per §6. Model `route_f_stage3a_mod/` for structure, build
flow and test style — this module is its read-only sibling.

Binaries (verify both digests first; abort if either differs):
- `av-cam.bin` — 18,449,784 B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
  Base `VA 0x635c6000`. `PA = VA - 0x60000000`.
- `libmpr.so` — 12,516,292 B, SHA-256 `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`.

---

## 0. THE ONE HARD RULE: this module writes no geometry, anywhere

Stage 3A drove `ValidSizeY = 2304` against a `2160` descriptor and **reset the body on Record
press, wiping RAM and every log**. 3B-0 exists to observe, so that the next write is informed.

**Forbidden in this module, with no exceptions:**
- any write to the 12 `st=4` `.rodata` words, or any other `.rodata`
- any write to `libmpr.so`
- any write to DMM idx-4 / idx-anything, Slot 1, or `0x63e08b3c/4c`
- any write to `P + 0x94` (CanvasSize), `P + 0x9c` (ValidSize), `[r1+4] + 0x38`, or
  `elem + 0x10`
- any write to the state-table **cells** other than the seven `.data` **pointer slots** in §2

The only writes this module performs are: the seven `.data` pointer redirections (§2), the code
blobs into the verified-zero cold `.bss` window (§3), and its own disjoint scratch (§4).
`libmpr.so` is **not opened**.

If a Unicorn check cannot prove a write path is absent, treat that as a failure, not a pass.

---

## 1. Why four hooks, and what each one means

The state-table array is **12 tables x 8 states x 12 B = `0x480` B, contiguous at
`0x647177ac`** `[Proven-binary]`. Each table belongs to one command event; the dispatcher
indexes it by state machine state `0..7` and calls column 1 at entry `+0x04`.

- `st3cch` = `table[9]` @ `0x64717b0c` (create_ch side)
- `st3vsy` = `table[4]` @ `0x6471792c` (proc_vsync side)

States 6 and 7 of **both** tables dispatch the same action, `alloc_mem_done`
(`0x639e6158`) — verified by chasing the `b.w` chains:
`0x63d56f21/3d` -> `0x63d567d8` -> `0x63d56376` -> `0x639e6158`, and
`0x63d5702d` -> `0x63d567f0` -> `0x63d56372` -> `0x639e6158`,
`0x63d57049` -> `0x63d567f6` -> `0x63d5636e` -> `0x639e6158`.

So **which of the four cells fires at 4K24p Record start is a two-axis discriminator** (which
event, and which state), and we do not know which it is. Hooking fewer than four risks
spending a camera window on zero hits. `[Inferred]` The event/state *labels* are structural
inferences; the per-slot magic words are what will identify them at runtime, so **do not
hard-code any assumption that a particular slot must fire.**

`alloc_mem_done` is the right observation point: it loads `u16 W = [r0]` and
`u16 H = [r0,#2]` and passes both into `ImolaCreateCh` with no `<= 2160` clamp
(`REPLY32 §1.1`), and k11 Item 2 found no ARM-side geometry gate downstream.

**Concurrency is the known hazard.** Stage 3A put four trampolines on four cells that share one
destination function **and had them share one non-atomic read-modify-write counter block**. That
is the defect to avoid. Every trampoline in 3B-0 touches **only its own disjoint scratch slot
and its own stack frame**. There must be **no shared writable global, no shared counter, no
shared latch flag, and no read-modify-write of any byte or word reachable from more than one
trampoline.**

---

## 2. The seven `.data` pointer redirections (the only `.data` writes)

| Slot | VA | PA | Stock value | Redirect to |
|---|---|---|---|---|
| `vt_sfmc_timing[2]` | `0x646a8650` | `0x046a8650` | `0x636b12e5` | `0x64695d01` |
| `vt_sfmc_timing[5]` | `0x646a865c` | `0x046a865c` | `0x636b17ad` | `0x64695e41` |
| `vt_sfmc_timing[14]` | `0x646a8680` | `0x046a8680` | `0x636b199d` | `0x64695e4d` |
| `st3cch[6]` | `0x64717b58` | `0x04717b58` | `0x63d56f21` | `tramp_cch6` |
| `st3cch[7]` | `0x64717b64` | `0x04717b64` | `0x63d56f3d` | `tramp_cch7` |
| `st3vsy[6]` | `0x64717978` | `0x04717978` | `0x63d5702d` | `tramp_vsy6` |
| `st3vsy[7]` | `0x64717984` | `0x04717984` | `0x63d57049` | `tramp_vsy7` |

Refuse to arm unless **every** stock value reads back exactly as above. ON publishes the seven
pointers **last**, after all code blobs are written and verified. OFF restores all seven
**first**, before clearing any blob. Each trampoline must `blx` the stock thunk it replaced and
return its result unchanged.

## 3. Cold `.bss` window — verify all `0x480` B zero before arming

`0x64695d00 .. 0x6469617f` (`0x480` = 1152 B). All zero in `av-cam.bin` `[Proven-binary]`;
**re-verify the full `0x480` in live DRAM and refuse to arm on any non-zero byte.** Stage 3A
checked only `0x320` — that is no longer sufficient.

| Range | Size | Contents |
|---|---|---|
| `0x64695d00..0x64695dff` | `0x100` | read-only `vt_sfmc_timing[2]` stub; latch-once copy of `0x3c` B at `P + 0x7c` into `0x64696140` |
| `0x64695e00..0x64695e3f` | `0x40` | existing `w0..w15` scratch (vt[2,5,14]) |
| `0x64695e40..0x64695eff` | `0xc0` | read-only `vt_sfmc_timing[5]` / `[14]` wrappers |
| `0x64695f00..0x64695fff` | `0x100` | 4 trampolines + one **pure-code** helper |
| `0x64696000..0x6469613f` | `4 x 0x50` | disjoint per-slot scratch |
| `0x64696140..0x6469617f` | `0x40` | latch-once `0x3c`-B copy of `P + 0x7c` |

The vt[2], vt[5] and vt[14] stubs are **read-only in 3B-0**: they may read and latch
`P + 0x94` / `P + 0x9c`, and must **not** write either.

## 4. Per-slot disjoint scratch (`0x50` B each)

`cch6 = 0x64696000`, `cch7 = 0x64696050`, `vsy6 = 0x646960a0`, `vsy7 = 0x646960f0`.

| Offset | Size | Field |
|---|---|---|
| `+0x00` | 4 | magic `0x13373b00 \| slot_id` (`0`=cch6, `1`=cch7, `2`=vsy6, `3`=vsy7) |
| `+0x04` | 4 | **private** hit counter, this slot only |
| `+0x08` | 4 | `r0` (`S_sm`) |
| `+0x0c` | 4 | `M = *(u32*)r0` |
| `+0x10` | 4 | **private** write-once latch flag |
| `+0x14..+0x27` | `0x14` | verbatim copy of `Q = M + 0xb8c0` (count, widx, ridx, elems[0], elems[1]) |
| `+0x28..+0x4f` | `0x28` | verbatim copy of the active `elem` (`+0x00..+0x27`: mode, Adr, Size, W/H, 5 trailing words) |

Capture the Q/elem snapshot only when `r0 != 0`, `M != 0`, `0 < count <= 2`, `ridx <= 1`,
`elem != 0` and `*(u8*)(elem + 4) == 0`. Latch **once** per slot via that slot's own flag, so
later vsync ticks cannot clobber the channel-creation snapshot. Saturate the private counter
rather than wrapping. **Zero FP/SIMD instructions.**

The shared helper must be **pure code**: parameterised by `r4 = slot_scratch_base`, holding no
state and writing to no address outside `[r4, r4+0x50)`. Each trampoline saves and restores
`{r0-r4, r12, lr}` **and** APSR (`mrs`/`msr apsr_nzcvq`) on its own frame, preserves 8-byte
stack alignment, and must be safe if preempted mid-sequence by any other of the four.

## 5. Logging — must survive a reset

Stage 3A's window produced nothing because every sink was tmpfs and the log fd had no
`O_SYNC`. Required:
1. Resolve a writable **non-tmpfs** mount by reading and parsing `/proc/mounts` at runtime. Do
   not hard-code a card path. If no writable non-tmpfs mount is found, log to `/tmp_bt/mods/`
   and record that fact in the first line.
2. Open the log with `O_WRONLY | O_CREAT | O_APPEND | O_SYNC` and call `fsync()` **after every
   line**.
3. Mirror to `/tmp_bt/mods/route_f_stage3b0.log` as well.
4. Emit, in order: the chosen mount and why, the seven stock-pointer read-backs, the `0x480`
   zero-window result, each blob write+verify, then each pointer publish — so a reset at Record
   press still proves arming completed.
5. On OFF, log all four slots' `0x50` B without modifying them.

## 6. `step3a_dump_mod/` additions — these two only

Add dump ranges `{ 0x04696000u, 0x180u, "st3b0" }` (24 clean 16-byte `rawblk` lines covering all
four disjoint slots plus the `P + 0x7c` copy) and the three `0x20`-B DMM idx-4 blocks
`0x03de8ed8`, `0x03de8f80`, `0x03de9028`. Change nothing else in that module, and keep its
existing ranges intact.

## 7. Unicorn verification — required groups

Follow `test_route_f_stage3a_unicorn.py`'s structure. All must pass:

1. **Pinned binaries**: both digests; the seven stock `.data` values at their PAs; the full
   `0x480` zero window; the 12 `st=4` `.rodata` words **unchanged** at `0x08700f00`; the
   `libmpr.so` bytes at `0x85d7d4..0x85d7db` **unchanged**.
2. **Disassembly**: all four trampolines and the helper decode cleanly; no FP/SIMD.
3. **READ-ONLY PROOF — the most important group.** Run each trampoline and both vt wrappers
   under Unicorn with a write hook over all of DRAM, and assert that the **only** addresses
   written are inside that slot's own `0x50` B scratch (plus `0x64696140..0x6469617f` for the
   latch-once copy). Assert specifically that `P + 0x94`, `P + 0x9c`, `elem + 0x10`, every DMM
   word, every `.rodata` word and the `libmpr` range are **never** written.
4. **Disjointness**: for every pair of the four slots, assert their written address sets do not
   intersect; assert no address outside `[base, base+0x50)` is written by any slot; assert no
   read-modify-write touches an address another slot can write.
5. **Register/flag discipline**: each trampoline preserves `r0-r4`, `r12`, `lr`, `sp` and APSR
   across the call, returns the stock thunk's result unchanged, and keeps 8-byte SP alignment.
6. **Guards and latch**: wrong `count`, `ridx > 1`, `elem == 0`, `*(u8*)(elem+4) != 0`,
   `r0 == 0`, `M == 0` all skip capture without writing; second and later hits bump only the
   private counter and do not overwrite the latched snapshot; counter saturates.
7. **ON/OFF**: ON writes blobs before publishing pointers; refusal on any bad stock value or any
   non-zero window byte rolls back fully, leaving all seven pointers stock; OFF restores the
   seven pointers first, logs the four slots intact, then clears the blobs; ON is idempotent.
8. **Preemption**: simulate a trampoline interrupted mid-sequence by another slot's trampoline
   and assert both snapshots and both counters remain self-consistent.

## 8. README

State the four hooks and their `[Inferred]` (event, state) labels, the scratch map, the
read-only guarantee, the log-sink rule, and the exact build/selftest commands. Mark every claim
`[Proven-from-firmware]` or `[Inferred]`. State plainly that this module writes **no geometry**.

## 9. Report back

A short summary: file list, `.mod` byte size and SHA-256, the Unicorn group results, and
anything in §0–§7 you could not satisfy — say so rather than relaxing a check.
