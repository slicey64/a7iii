# Brief k4 — add three merged raw `.bss`/table ranges to `Step3ADump`

**Owner:** codex. **Scope:** `step3a_dump_mod/step3a_dump.c` only. Do not touch `FINDINGS.md`,
the Run-1 builder patches, or the Stage-A `BLK[18]` table.

## Why
Run 1's static trace is complete up to two runtime unknowns (see `FINDINGS.md` Waves 80-82 and
`OPENGATE_HANDOFF_REPLY27.md`):
1. what populates the ImageParam W/H descriptor, and
2. whether the `1920x1080` MovieSplit clamp is armed.

Both are answered by reading four fixed addresses during/after the Run-1 clip.

## The change
`step3a_dump.c` already has `#define PHYS_DELTA 0x60000000u` and a `BSS_PA` dump loop
(`pread_exact` over offset/count, `emit` per chunk). Add a small table and reuse that loop shape.

```c
/* Wave 82: runtime reads for the ImageParam descriptor and the MovieSplit clamp chain. */
typedef struct { u32 pa; u32 len; const char *tag; } rawblk_t;

static const rawblk_t RAWBLK[3] = {
    /* VA 0x6433a2ec -- ImageParam descriptor. Base+0x68 = 0x6433a354 is the struct;
       W/H pair 1 at 0x6433a35e, pair 2 at 0x6433a36a (both 2-mod-4 aligned). */
    { 0x0433a2ecu, 0x100u, "desc" },
    /* VA 0x64688b20 -- 4-byte-aligned slice holding the latch predicate byte 0x64688b25. */
    { 0x04688b20u, 0x010u, "latch" },
    /* VA 0x64356e58 len 0x120 -- MERGED block (supersedes the separate 0x40 + 0x20 entries).
       Length is 0x120, not 0x118: 0x120/16 = 18 EXACT, so every rawblk line is a full 16-byte
       read and emit_vt_line needs no short-tail case. The line total is unchanged (35).
       Covers all four 0x3c-byte SyncYCOut pin rows AND the adjacent SyncUtilitySpc control
       words in one contiguous read:
         0x64356e58..0x64356e93  row 0  EE     (+0x04 @0x64356e5c = the 802/811 latch source)
         0x64356e94..0x64356ecf  row 1  REC    (geometry +0x18..+0x2a @0x64356eac..0x64356ebe)
         0x64356ed0..0x64356f0b  row 2  PROXY
         0x64356f0c..0x64356f47  row 3  4K EE
         0x64356f54..0x64356f63  0x6395830c counter + trio 0x64356f58/5c/60
       End = 0x64356e58 + 0x120 = 0x64356f78 (trio ends 0x64356f63, comfortably covered). */
    { 0x04356e58u, 0x120u, "pintab" },
};
```

Emit one line per 16 bytes, in the existing `emit_vt_line` style, prefixed with the `tag` and the
**VA** (`pa + PHYS_DELTA`) so the log is readable without re-converting:

```
rawblk desc   6433a2ec  <16 bytes hex>
rawblk desc   6433a2fc  <16 bytes hex>
...
rawblk latch  64688b20  <16 bytes hex>
rawblk pintab 64356e58  <16 bytes hex>
rawblk pintab 64356e68  <16 bytes hex>
...
```

On a failed `pread_exact`, emit `rawblk <tag> <va> ERR` and continue — never abort the dump.

## Acceptance
- `test_step3a_dump_unicorn.py` still passes.
- A dry run emits exactly `0x100/16 + 0x10/16 + 0x120/16 = 16 + 1 + 18 = 35` `rawblk` lines,
  **every one a full 16 bytes** — no short tail, no special case.
- Existing output (the `sfmc_enc_timing` scan, the Stage-A `BLK[18]` readback, the `BSS_PA`
  section) is byte-for-byte unchanged.

## What we read out of it
| address | question it answers |
|---|---|
| `0x6433a35e` / `0x6433a36a` | `3840x2160` retained post-record => a pre-record RAM poke is worth testing. Live-View geometry or `0` => standby overwrites it; trace the writer or use Route F. |
| `0x64688b25` | `0` => the `1920x1080` clamp is NOT armed and leaves the Tier-1A risk list. |
| `0x64356e5c` | *why*: clamp arms iff this is `802`/`811`. Also shows whether `ff=6` moved it. |
| `0x64356eac..0x64356ebe` | REC pin row 1 geometry — cross-checks the descriptor's W/H against the live REC row on silicon. |
| `0x64356f54` | latch invocation count — non-zero means `0x6395830c` ran at all. |


## Pre-flight: the four userspace patch words, verified against `libmpr.so` (12,516,292 B)

All four offsets are 4-byte aligned and every pre-image matches. Verified 2026-12-09.

| file offset | before (verified) | after | meaning |
|---|---|---|---|
| `0x35ea60` | `0xf107465b` | `0xf1072306` | builder `0x35ea08` (msg `0x3002`): `mov r3,fp` -> `movs r3,#6` |
| `0x35e64c` | `0x465b9304` | `0x23069304` | builder `0x35e5ec` (msg `0x3005`): `mov r3,fp` -> `movs r3,#6` |
| `0x35e328` | `0x465b9304` | `0x23069304` | builder `0x35e2c8` (msg `0x3007`): `mov r3,fp` -> `movs r3,#6` |
| `0x85d630` | `0x3b1b600b` | `0x3b1a600b` | `0x85d632`: `subs r3,#0x1b` -> `subs r3,#0x1a` (`0x20-0x1b=5` -> `0x20-0x1a=6`); single differing byte at `0x85d632`. |

**Precision on `0x85d630` (corrects a loose reading of Wave 76):** it is dead for the
`MovieEncoderIf` **EncOpen/EncStart** route — which is what Wave 76 actually established — but it
is **live for `MprLibCore::PreProc`**, the one path Step 3B did observe (`h=1`, `tid=365`,
`lr=0x0085d939`, `r0=0x100`; msg `0x3028` per the external model's attribution). Keeping it armed
is therefore not merely a control: it keeps **all** `FileFormat`-bearing sends aligned at `6`.
