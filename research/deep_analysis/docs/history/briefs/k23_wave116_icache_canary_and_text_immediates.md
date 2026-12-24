# Wave 116 — Probe canary reads, and the first `.text` immediate module

Two builds. **Build and stage only — do not arm anything, do not run any camera
script, do not record a clip.** Authorised by the external reviewer after Wave
115 falsified the `sub_h` low-byte hypothesis.

Settled facts, do not re-derive:

- `0x63778d8c` reads `ldrb.w r3, [sp, #4]` from a 20-byte row copied by
  `0x63778d5c`; **zero status returns 1**, so it never blocks the `r6 != 0`
  gate. The `sub_h` hypothesis is dead.
- The ring-2 cursor is a **byte** at `table_base + 0x54*profile` —
  `0x641f09a0` / `0x641f09f4` — not `0x641f099e`. Status bytes are at
  `block_base + 4 + 0x14*n`.
- `RouteFYuvProbe`'s existing `0xc0`-byte dump from `0x641f0998` already covers
  `0x641f0998..0x641f0a57`, so **both cursors and all eight status bytes are
  already captured**. Add no new ring-2 range.

## Build 1 — probe canary reads

Append to `RouteFYuvProbe` two read-only words, **both OFF and mid-REC**:

- `0x641f0738` — cached mode row `+0x6c`, profile 0 (`0x641f06cc + 0xac*0 + 0x6c`)
- `0x641f07e4` — cached mode row `+0x6c`, profile 1 (`0x641f06cc + 0xac*1 + 0x6c`)

These are the I-cache canary for Build 2: `0x637778ec` writes the `0x637779a8`
immediate into exactly these words when
`[0x64653a23 + profile] != 0 && [0x64653a78 + profile] == 0`.

**Keep the existing 16 `MIDREC_SOURCE_ADDRESSES` at their current indices** and
append the two new ones at indices 16 and 17; raise
`MIDREC_SNAPSHOT_WORDS`/`MIDREC_SNAPSHOT_LEN` and keep the echo-back integrity
check covering the whole set. If the larger snapshot pushes `TRAMP_OFFSET` such
that the trampoline no longer fits `TRAMP_CAPACITY`, **stop and report** rather
than shrinking any existing dump — the window is `0x180` bytes at `SCRATCH_OFF
0x300` and the trampoline is currently `0xa0` bytes with zero headroom. Also
dump the full cached rows `0x641f06cc` and `0x641f0778` (`0xac` bytes each) in
the OFF path. Update `scripts/decode_yuv_probe.py` in step, selftest included.

## Build 2 — `WallB1TextImm.mod`, three single-byte `.text` edits

The project's first `.text` writes. Verified encodings, re-read from the pinned
image this session:

| VA | file offset | stock | patched |
|---|---|---|---|
| `0x63779132` | `0x1b3132` | `4f f4 07 72` (`mov.w r2,#0x21c`) | `4f f4 00 72` (`#0x200`) |
| `0x6377916a` | `0x1b316a` | `4f f4 87 62` (`mov.w r2,#0x438`) | `4f f4 80 62` (`#0x400`) |
| `0x637779a8` | `0x1b19a8` | `4f f4 87 62` (`mov.w r2,#0x438`) | `4f f4 80 62` (`#0x400`) |

Requirements:

1. **Each edit is one byte** at `VA+2` (`07 -> 00`, `87 -> 80`, `87 -> 80`). Do
   not rewrite the halfword; leave `0xf44f` untouched. Model the lifecycle on
   `wall_b1_shrink2048_minus_h1_mod`: map pages, read all three sites, refuse
   **all** writes unless every site matches its exact stock 4 bytes, write,
   read back, roll back on any readback failure, and restore exact stock on OFF.
2. **Log the full 4 bytes read at each site** on ON and OFF, not just pass/fail,
   so a stale or unexpected encoding is visible in the log.
3. **Attempt no cache maintenance.** Linux cannot invalidate the RTOS CPU's L1
   I-cache, and these lines have already executed during boot and standby. A
   stale line is expected to present as a silent no-op, which Build 1's canary
   detects. Say so in the module's README; do not add speculative flush code.
4. Own log path, `/tmp_bt/wall_b1_text_imm.log`, and add it plus the two Wave
   114 paths to `scripts/fetch_mod_log.py` if not already present.
5. No `.data` pointer, no trampoline, no BSS, no geometry writes. Three bytes,
   nothing else.

## Staging and report

Stage both into `MLV2.TAR`. Report per-module SHA-256, the new `MLV2.TAR` and
`libJit.so` SHA-256, the probe's full mid-REC address list in index order, and
the `TRAMP_OFFSET`/`TRAMP_CAPACITY` headroom figure. Then give the single-clip
operator sequence for one cold boot: 28-target shrink ON, text-immediate module
ON, probe ON, first REC of the boot, OFF in reverse — and the precheck lines the
operator should expect from each. Flag explicitly any gap you could not verify.
