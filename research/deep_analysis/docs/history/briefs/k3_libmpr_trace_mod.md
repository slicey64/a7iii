# Codex Task — Build & Selftest `LibmprTrace.mod` (Step 3B Linux `libmpr.so` Trace Hook)

Build a clean SMOD v2 toggle mod (`LibmprTrace.mod`) inside
`research/deep_analysis/libmpr_trace_mod/` using `research/deep_analysis/open_gate_mod/`
and `research/deep_analysis/libmpr_enum_mod/` as templates.

## Scope & Paths

Create `research/deep_analysis/libmpr_trace_mod/` containing:
1. `libmpr_trace.c`
2. `build_libmpr_trace.py`
3. `test_libmpr_trace_unicorn.py`
4. `README.md`
5. Built output `build/LibmprTrace.mod` (+ `build/libmpr_trace.o`, `build/libmpr_trace.elf`)

Use `research/deep_analysis/open_gate_mod/.venv/bin/python` (`ziglang`, `pyelftools`,
`unicorn`), `/home/brennan/bionz-x-research` (`tools/native_camera/mlv2/mod_v2.ld`,
`tools/research/pack_mod_v2.py`), and stock firmware library
`/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so` (or `/home/brennan/a7iii/a7iii/nflasha15_ext/lib/libmpr.so`
— verify actual existing path in Unicorn test!).

## Critical Target Correction (Verified on `libmpr.so`)

Inspection of `libmpr.so` showed that `0x3707bc` is ONLY a debug-gated hex-dump printer,
while **`0x3567bc`** is the actual `osal_valloc_msg_wait` + `memcpy(0x24)` + `osal_snd_msg@plt`
McIf IPC sender called right after `0x35a48c` (65 callers). Therefore Hook 3 MUST hook
`0x3567bc`!

Exact first 8 bytes at each 4-byte-aligned hook target in `libmpr.so` (verified):
- **Hook 1 (`0x85d574`, `MprLibCore::GetCodecInfoForCodecDrv`)**:
  - Bytes: `b0 f5 00 6f f8 b5 04 46` (`cmp.w r0, #0x800; push {r3..r7, lr}; mov r4, r0`)
  - Resume at: `base + 0x85d57c + 1`
  - **CRITICAL:** `cmp.w r0, #0x800` sets APSR flags for `0x85d57e: beq`. The trampoline
    MUST execute `trace_dispatch` FIRST (inside `push.w {r0..r3, r12, lr}` / `pop.w {r0..r3, r12, lr}`),
    and execute `cmp.w r0, #0x800; push {r3..r7, lr}; mov r4, r0` AFTER `pop.w` so APSR is
    completely preserved when jumping back to `base + 0x85d57d`!
- **Hook 2 (`0x35a48c`, `PRM_AVSC_CMD+0x14` builder, 64+ callers)**:
  - Bytes: `2d e9 f0 43 85 b0 00 af` (`push.w {r4..r9, lr}; sub sp, #0x14; add r7, sp, #0`)
  - Resume at: `base + 0x35a494 + 1`
  - AAPCS args on entry: `r0` = cmd type/tag (stored to `[r4+0x1c]`), `r1` = subcmd (stored to
    `[r4+0x02]`), `r2` = `CodecType` (stored to `[r4+0x10]`), **`r3` = `FileFormat`**
    (copied to `r9` -> `[r4+0x14]`), **`[sp+0]` = msg len**, **`[sp+4]` = `PRM_AVSC_CMD*`**.
- **Hook 3 (`0x3567bc`, McIf `osal_snd_msg` sender)**:
  - Bytes: `b0 b5 82 b0 00 af 04 46` (`push {r4, r5, r7, lr}; sub sp, #0x8; add r7, sp, #0; mov r4, r0`)
  - Resume at: `base + 0x3567c4 + 1`
  - Note `0x3567c6: ldr r0, [pc, #0x44]` stays untouched past the 8-byte patch!
  - `r0` on entry = pointer to outgoing `0x24`-byte McIf command buffer (`msg_buf`).
- **Hook 4 (`0x5373d8`, `FeaIf::EncOpen`)**:
  - Bytes: `f0 b5 99 b0 b6 4b 04 46` (`push {r4..r7, lr}; sub sp, #0x64; ldr r3, [pc, #0x2d8]; mov r4, r0`)
  - Resume at: `base + 0x5373e0 + 1`
  - **CRITICAL:** `0x5373dc` (`b6 4b`) is `ldr r3, [pc, #0x2d8]` reading from
    `base + 0x5376b8`. Do NOT execute `b6 4b` raw in the trampoline! Instead emit:
    `ldr.w r3, [pc, #imm_to_lit]` -> `ldr r3, [r3]` (`681b`) to load `*(u32*)(base + 0x5376b8)`
    into `r3`, preserving `mov r4, r0` (`4604`). Verify in Unicorn that `r3` receives the
    exact word from `base + 0x5376b8`!

## Exact SMOD v2 Architecture & Behaviour

1. **Pack / ELF / Syscall Rules**:
   - `--name "Libmpr Trace" --on libmpr_trace_life --off libmpr_trace_life --bss 16`
   - `0` static `--hook` entries (`hooks == 0`), `0` forbidden relocs (`{2,21,22,24,25,26,27,38}`),
     empty/absent `.bss` and `.data` in ELF (all mutable persistent state lives in SMOD
     `void *bss` and the runtime `mmap2` arena).
   - Never open `/dev/mem` (`0` `/dev/mem` touches — strictly Linux user-space inside `im.elf`!).
   - Keep stack usage of `libmpr_trace_life` (including helpers) `< 1024` bytes AND keep
     stack usage of runtime `trace_dispatch` tiny (`<= 256` bytes) since recording threads
     in `im.elf` invoke it!
   - Fix the prologue stack analyzer regex in `build_libmpr_trace.py` to match BOTH `sub sp, #imm`
     AND `sub.w sp, sp, #imm` (`r"\bsub(?:\.w)?\s+sp,\s*(?:sp,\s*)?#((?:0x)?[0-9a-fA-F]+|[0-9]+)"`).

2. **Persistent BSS (`u32 *st_bss = (u32 *)bss`)**:
   - `st_bss[0]` = `arena_va` (`trace_arena_t*`, allocated once via `__NR_mmap2 (192)` with
     `len = 0x8000` (32 KiB), `prot = 7 (RWX)`, `flags = 0x22 (MAP_PRIVATE|MAP_ANONYMOUS)`).
   - `st_bss[1]` = `libmpr_base`.
   - `st_bss[2]` = `armed` (`1` = hooks live, `0` = disarmed).
   - `st_bss[3]` = `reserved`.

3. **ON (`on == 1`)**:
   - Open `/tmp_bt/mods/libmpr_trace.log` (`O_WRONLY|O_CREAT|O_APPEND`, `0644`), emit
     `lt_begin on=1`.
   - If `st_bss[2] == 1` (already armed): log `lt_already_armed` and return `0`.
   - Parse `/proc/self/maps` (`O_RDONLY`) to locate `libmpr.so` RX segment (`r-xp`, `pgoff == 0`
     -> `libmpr_base = start`, `libmpr_rx_end = end`). If not found, log `lt_no_libmpr` and
     return `-1`.
   - Verify exact 8-byte prologues (`orig_w0`, `orig_w1`) at all 4 offsets (`0x85d574`,
     `0x35a48c`, `0x3567bc`, `0x5373d8`) BEFORE patching any site! If any word mismatches,
     log `lt_bad_bytes idx=<n> off=<8hex> w0=<8hex> w1=<8hex>` and return `-2` cleanly.
   - Allocate `arena` via `mmap2` if `st_bss[0] == 0`; zero header/counters/ring/sticky arrays
     (preserving nothing stale across toggle cycles); set `arena->libmpr_base` and `libmpr_rx_end`,
     and save original `(w0, w1)` for hooks `0..3`.
   - Build the 4 Thumb-2 trampolines into `arena->tramp[4][128]` (4-byte aligned!).
     Each trampoline pushes `{r0, r1, r2, r3, r12, lr}` (`0xe92d, 0x500f` = 24 bytes, maintaining
     8-byte SP alignment; note `sp_in = sp_cur + 24`), passes `(hook_id, sp_cur, arena)` in
     `(r0, r1, r2)` to `trace_dispatch` (calling `((u32)trace_dispatch)` via literal load +
     `blx r3`), pops `{r0, r1, r2, r3, r12, lr}` (`0xe8bd, 0x500f`), executes the displaced
     8-byte prologue (relocated for Hook 4!), then jumps via 4-byte-aligned `ldr.w pc, [pc, #0]`
     + `.word (target + 8 + 1)`.
   - Call `__NR_cacheflush (0xf0002)` on `arena->tramp` + `__sync_synchronize()`.
   - For each hook `0..3`:
     - Align page range `[target & ~0xfff, (target + 8 + 0xfff) & ~0xfff)`.
     - `__NR_mprotect (125)` -> `7` (`RWX`).
     - Write 8-byte patch: `[0xf8df, 0xf000]` (`ldr.w pc, [pc, #0]`) + `(u32)(&arena->tramp[i][0]) | 1u`.
     - `__NR_cacheflush (0xf0002)` `(target, target + 8, 0)`.
     - `__NR_mprotect (125)` -> `5` (`RX`).
     - Read back patched words to confirm patch landed.
   - Set `st_bss[1] = libmpr_base`, `st_bss[2] = 1`. Log `lt_armed base=<8hex> rx_end=<8hex> arena=<8hex> h=4`.

4. **Runtime Capture (`trace_dispatch(u32 hook_id, u32 *regs, trace_arena_t *arena)`)**:
   - `regs[0..3] = r0..r3`, `regs[4] = r12`, `regs[5] = lr`, `regs[6] = sp[0]`, `regs[7] = sp[1]`.
   - Keep stack small (`<= 256` bytes), zero syscalls except optional `__NR_gettid (224)` for `tid`.
   - Atomic `__sync_fetch_and_add(&arena->hits[hook_id], 1)` and global `seq = __sync_add_and_fetch(&arena->seq, 1)`.
   - Compute `in_lib = (lr >= libmpr_base && lr < libmpr_rx_end) ? 1 : 0`,
     `lr_off = in_lib ? (lr - libmpr_base) : 0xffffffffu`.
   - For **Hook 3 (`0x3567bc`)**: if `r0 >= 0x00010000u && r0 < 0xbf000000u`, copy `32` bytes from
     `(const u8 *)r0` into `buf[32]`; set `buf_valid = 1`.
   - For Hook 2 (`0x35a48c`) / Hook 1 / Hook 4: store `r0..r3, sp0=regs[6], sp1=regs[7]`; zero `buf[32]`, `buf_valid = 0`.
   - **Anti-eviction split storage (note: Hook 4 only updates counters + last_lr unless sticky/ring wanted — actually logging Hook 4 into `hits[3]`/`last_h4_lr` OR sticky if hit at all is tiny and cheap since `FeaIf::EncOpen` only runs once at rec start!)**:
     - Sticky condition (non-evicting **64-entry** `sticky[64]`):
       Latch if:
       - `hook_id == 0` (Hook 1 `0x85d574` hit), OR
       - `hook_id == 3` (Hook 4 `0x5373d8` hit), OR
       - `hook_id == 1` (`0x35a48c`) AND (`r3 == 5u || r3 == 6u || r0 == 0x210u || r0 == 0x1520u || r0 == 0x1610u || (r1 & 0xffffu) == 0x3002u || (r1 & 0xffffu) == 0x3005u || (r1 & 0xffffu) == 0x3028u`), OR
       - `hook_id == 2` (`0x3567bc`) AND `buf_valid` AND (`buf[0x14] == 5u || buf[0x14] == 6u || load_u32(buf+0x1c) == 0x210u || load_u32(buf+0x1c) == 0x1520u || load_u32(buf+0x1c) == 0x1610u || load_u16(buf+0) == 0x3002u || load_u16(buf+0) == 0x3005u || load_u16(buf+0) == 0x3028u || load_u16(buf+2) == 0x3002u || load_u16(buf+2) == 0x3005u || load_u16(buf+2) == 0x3028u`).
       Atomic reserve `s_idx = __sync_fetch_and_add(&arena->sticky_cnt, 1)`: if `s_idx < 64u`,
       write entry into `arena->sticky[s_idx]` and `__sync_synchronize(); arena->sticky[s_idx].ready = 1;`.
       Else `__sync_fetch_and_add(&arena->sticky_drops, 1)`.
     - Always also write every Hook 1..4 hit into the **128-entry general ring**
       `r_idx = (seq - 1u) & 127u` (`arena->ring[r_idx].ready = 0; ... __sync_synchronize(); .ready = 1;`).

5. **OFF (`on == 0`)**:
   - Open `/tmp_bt/mods/libmpr_trace.log`, emit `lt_begin on=0`.
   - If `st_bss[0] == 0 || st_bss[2] == 0`: log `lt_not_armed` and return `0` (safe idempotent OFF).
   - Restore saved `(orig_w0, orig_w1)` at all 4 hook sites via `mprotect(RWX)` -> write ->
     `__ARM_NR_cacheflush` -> `mprotect(RX)` BEFORE reading buffers! Emit `lt_unarmed restored=4`.
   - Set `st_bss[2] = 0` (leave `arena` mapped so any in-flight thread cannot segfault!).
   - Emit summary:
     `lt_counts seq=<dec> h1=<dec> h2=<dec> h3=<dec> h4=<dec> sticky=<dec> drops=<dec>`
   - Emit every valid `sticky[0..min(sticky_cnt, 64)-1]` line:
     `lt_sticky i=<dec> seq=<dec> h=<1..4> tid=<dec> in=<0|1> lr=<8hex> off=<8hex> r0=<8hex> r1=<8hex> r2=<8hex> r3=<8hex> sp0=<8hex> sp1=<8hex>` (plus ` buf=<64hex>` if `buf_valid`)
   - Emit up to 128 valid `ring` entries ordered chronologically (oldest valid `(seq > 128 ? seq - 128 : 1)..seq`):
     `lt_ring i=<dec> seq=<dec> h=<1..4> tid=<dec> in=<0|1> lr=<8hex> off=<8hex> r0=<8hex> r1=<8hex> r2=<8hex> r3=<8hex> sp0=<8hex> sp1=<8hex>` (plus ` buf=<64hex>` if `buf_valid`)
   - Emit `lt_done` and return `0`.

## Unicorn Selftest (`test_libmpr_trace_unicorn.py`)

Must load real `libmpr.so` RX segment (`pgoff=0`, `p_filesz`) at `0x0744e000` in Unicorn and test:
1. **`on=1` arming**: verifies `/proc/self/maps` read, `mmap2`, `mprotect(RWX -> RX)` transitions,
   `cacheflush`, and 8-byte detour installation at all 4 targets. Double-`on=1` is idempotent.
2. **Real Thumb-2 execution through every hook**:
   - Execute **Hook 1 (`0x85d574`)** at `0x0744e000 + 0x85d574` with `r0 = 0x800` (must take
     `beq 0x85d646` — proving APSR Z flag survived trampoline! Writes `*r1=0x20, *r2=6, ret=1`)
     AND `r0 = 0x100` (takes `0x85d62e`, writes `*r1=0x20, *r2=5, ret=1`), verifying log entry.
   - Execute **Hook 2 (`0x35a48c`)** with `r0=0x210, r1=0, r2=0x20, r3=5, sp0=0x5c, sp1=cmd_buf`
     (halt at `0x35a4aa` call target `0x6f9fb0` or return sentinel): verify `r4==cmd_buf`,
     stack args `[sp+0]/[sp+4]` logged verbatim.
   - Execute **Hook 3 (`0x3567bc`)** passing a synthetic `0x24`-byte `PRM_AVSC_CMD` buffer (`r0`)
     containing `0x210` at `+0x1c` and `5` at `+0x14` (stub `osal_valloc_msg_wait@plt` /
     `osal_snd_msg@plt` PLT entries in Unicorn or return at `0x3567cc`): verify `32`-byte `buf=`
     hex logged with exact `+0x14 == 05`.
   - Execute **Hook 4 (`0x5373d8`)**: place sentinel word `0x11223300` (low byte `0`) at
     `0x0744e000 + 0x5376b8` pointing to `[rw_page]`, execute `0x5373d8` (`push; sub sp;
     relocated ldr r3, [r3]; mov r4, r0; add r7; mov r6; ldrb r3, [r3]; cmp r3,#0; beq 0x537646`)
     -> stop at `0x5373e8` branch target (`0x537646`) to verify relocated PC-relative `r3`
     dereferenced the EXACT right address! Also test non-zero byte taking `0x5373ec`.
   - Also test **external LR (`in=0`)**: call Hook 2 with `LR = 0x05001235` (outside `libmpr.so`)
     and assert `in=0 lr=05001235 off=ffffffff`.
3. **Anti-eviction rule**: After recording the sticky calls above (`h1`, `h2 ff=5`, `h3 +0x14=05`,
   `h4`), flood `200` non-sticky Hook 2 calls (`r0=0x230, r3=0x43`) so the 128-entry `ring`
   wraps completely, then toggle **`on=0`**. Verify:
   - All 4 8-byte prologues in `libmpr.so` are restored **byte-identical to stock**!
   - All sticky calls survived in `lt_sticky` (0 evictions!), `lt_ring` holds the latest 128 calls.
   - Double-`on=0` is idempotent.
4. **Prologue mismatch check**: corrupt 1 byte at Hook 3 prologue, call `on=1`, verify negative
   return `-2` and ZERO writes (`mprotect` not called, prologues untouched).

## Exclusions
- Do NOT touch `open_gate_mod/`, `libmpr_enum_mod/`, `step3a_dump_mod/`, `FINDINGS.md`,
  camera, USB, `sudo`, or git.
- Run `build_libmpr_trace.py` and `test_libmpr_trace_unicorn.py` (plus regression on
  `open_gate_mod/test_open_gate_probe_unicorn.py` and `step3a_dump_mod/test_step3a_dump_unicorn.py`).
