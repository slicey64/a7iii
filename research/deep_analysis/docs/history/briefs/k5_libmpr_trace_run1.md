# Brief k5 — retarget `LibmprTrace.mod` for Run 1 (two builder **entry** hooks)

**Owner:** codex. **Scope:** `libmpr_trace_mod/` only.
Do not touch `FINDINGS.md`, `step3a_dump_mod/` (that is brief k4), `open_gate_mod/`,
`libmpr_enum_mod/`, or any `.rodata`/patch tooling. Do not commit. Do not touch the camera,
service mode, USB or `sudo`.

## 1. What changes, and why

The Step 3B build (`HOOK_OFF[4] = {0x85d574, 0x35a48c, 0x3567bc, 0x5373d8}`) ran clean
(`lt_armed h=4`, `lt_unarmed restored=4`, `drops=0`) and answered its question. Run 1 asks a
different one — **who calls `MovieEncoderIf`** — so two of the four hooks are retargeted.

**Keep `HOOK_OFF` at exactly 4 entries.** Do not extend the array, the arena, the counters or the
ring to 5 or 6. The 4-slot shape is the one that has flown; a one-shot capture is not the place
to change it.

| slot | Step 3B | **Run 1** | reason |
|---|---|---|---|
| h1 | `0x85d574` | **`0x85d574`** (keep) | `MprLibCore::PreProc` route. `0x85d632` is dead for EncOpen/EncStart but **live** here, so this confirms the fourth `FileFormat`-bearing send. |
| h2 | `0x35a48c` | **`0x35a48c`** (keep) | **The `ff=6` confirmation.** Its `r3` is the `FileFormat` argument *after* the builder patches, and its `lr` values (`0x35ea73`, `0x35e657`) identify which builder called it. |
| h3 | `0x3567bc` | **`0x35ea08`** (NEW) | retired: Hook 3's job was the byte-level `0x24` field map, confirmed byte-for-byte in Step 3B. Replaced by the EncOpen builder **entry**. |
| h4 | `0x5373d8` | **`0x35e5ec`** (NEW) | retired: `FeaIf::EncOpen` logged `h4=0` — it never fired. Replaced by the EncStart builder **entry**. |

## 2. Prologue words — verified against `libmpr.so` (12,516,292 B), 2026-12-09

The mod already verifies `ORIG_W0`/`ORIG_W1` before patching any site. Keep that check; these are
the values it must find.

| slot | offset | bytes | `ORIG_W0` | `ORIG_W1` |
|---|---|---|---|---|
| h1 | `0x85d574` | `b0 f5 00 6f f8 b5 04 46` | `0x6f00f5b0` | `0x4604b5f8` |
| h2 | `0x35a48c` | `2d e9 f0 43 85 b0 00 af` | `0x43f0e92d` | `0xaf00b085` |
| h3 | `0x35ea08` | `2d e9 f0 4f 1d 46 93 b0` | `0x4ff0e92d` | `0xb093461d` |
| h4 | `0x35e5ec` | `2d e9 f0 4f 1d 46 93 b0` | `0x4ff0e92d` | `0xb093461d` |

**h3 and h4 have byte-identical prologues.** That is correct, not a copy-paste slip — do not
"deduplicate" the table.

Both new sites displace exactly 8 bytes:
```
0x35ea08 (4B) push.w {r4,r5,r6,r7,r8,sb,sl,fp,lr}
0x35ea0c (2B) mov    r5, r3
0x35ea0e (2B) sub    sp, #0x4c
0x35ea10      <- resume.  ldr r3, [pc, #0x104]
```
**No PC-relative instruction is displaced** at either site: the `ldr r3,[pc,#0x104]` sits *at* the
resume address, so it executes with its own correct PC and needs **no relocation**. This is unlike
h1, which displaces `cmp.w r0,#0x800` and therefore still needs that instruction executed *after*
the `pop.w` to preserve APSR — keep h1's existing trampoline exactly as it is.

**Patch-site overlap check (do not skip):** the Run-1 builder patches are at `0x35ea60`,
`0x35e64c`/`0x35e64e` and `0x35e328`. The h3/h4 detours occupy `0x35ea08..0x35ea0f` and
`0x35e5ec..0x35e5f3`. No overlap. Assert this in the selftest.

## 3. What the new hooks must log

Both are **entry** hooks, so they see the caller's arguments *before* the in-body patches run.
Expected on a successful Run 1: `r2 = 00000005`, `r3 = 00000000`. That is correct and is **not**
a failure — see §6 of `RUN1_OPERATOR_RUNBOOK.md`.

**h3 (`0x35ea08`) and h4 (`0x35e5ec`):**
- `lr` — **the point of the whole run.** Reply 24/25 established the builders are reached by
  `b.w` tail-calls from `MovieEncoderIf` vtable thunks (`0x5505b0 -> 0x35ea08`,
  `0x550558 -> 0x35e5ec`). An `lr` of `0x5505b1`/`0x550559` confirms the vtable route; anything
  else is a caller we have not mapped and is the most interesting possible result.
- `r0..r3` and `tid`.

**h3 only, additionally:** `*(u16*)(r0+0x38)` and `*(u16*)(r0+0x3a)`. `r0` is the `0x5c`-byte
payload pointer. **Bounds-check before dereferencing**, same guard Hook 3 used in Step 3B:
```c
if (r0 >= 0x00010000u && r0 < 0xbf000000u) { /* read +0x38, +0x3a */ }
```
On a failed guard, record zeros and a `valid=0` flag — never fault. A fault here costs the capture.

## 4. Keep unchanged
- The SMOD v2 entry ABI: **one** argument, `int on`, in `r0`.
- The detour: 8-byte `ldr.w pc,[pc,#0]` (`f8df f000`) + a 4-byte literal, installed **literal
  first**, then the `ldr.w pc` word, with `dsb` + `__ARM_NR_cacheflush (0xf0002)` + `isb`, under
  `mprotect(RWX)` -> write -> `mprotect(RX)`.
- The `--off` lifecycle restoring all four prologues and flushing the log. `lt_unarmed restored=4`
  is what the operator checks before fetching.
- The log path `/tmp_bt/mods/libmpr_trace.log` and the existing `lt_*` line formats.

## 5. Acceptance
1. `test_libmpr_trace_unicorn.py` passes, extended with:
   - prologue-word assertions for all four slots against the table in §2;
   - an h3 entry case asserting `lr`, `r0..r3` and the two `u16` reads are logged, plus a
     guard-fail case with an out-of-range `r0` that must record `valid=0` and not fault;
   - an h4 entry case asserting `lr` and `r0..r3`;
   - the §2 non-overlap assertion against `0x35ea60` / `0x35e64c` / `0x35e328`.
2. A stock-window control: run the unhooked 8-byte window and assert the hooked path's observable
   register/stack state matches it, for all four slots.
3. Report the built `.mod` path, its size and sha256.
4. Mark every claim `[Proven-from-firmware]` or `[Inferred]`.

## 6. What this cannot show
Nothing here proves `FileFormat=6` reached the RTOS — that is `step3a_dump.log`'s
`s3a_timing ... ff=00000006`. This mod answers only *who calls the builders* and *what arguments
they pass on entry*. Say so in the report rather than implying the hooks confirm the patch.
