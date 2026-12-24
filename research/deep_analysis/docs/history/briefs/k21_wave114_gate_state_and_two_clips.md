# Wave 114 — IPC owner lookup, probe gate-state dump, and two camera-clip builds

Authorised by the external reviewer's arbitration of handoff reply 44. The
reviewer kept the cheap-reversible-test-first order but **rejected** the
`CREATE_CH` cross-check hypothesis from reply 44 section 5/7.1. Three of its
corrections were re-verified locally against the camera logs before this brief
was written; treat them as settled ground truth:

1. **The shrink already drives the derived geometry to 2048.** In `C0264`,
   `C0266` and `C0268`, every `McAvcYcData` size pair in the `picture_info`
   records reads `08000f00`, not `08700f00` (verbatim from
   `camera_logs/20261214_{165004,183746,201242}/route_f_yuv_probe.log`). So
   `RouteFStage3B2`, whose trampoline rewrites `[r1+0x34]` only when it equals
   `PATCH_BEFORE = 0x08700f00`, is very likely a no-op in any shrink run.
   **Stage3B2 is excluded from the camera plan.**
2. **The `0x6396b3ec` IPC payload carries no geometry.** Track 1 says
   `0x63778b1c` passes descriptor fields `+4`, `+0xc`, `+0x10`. Parsed from the
   live `apl_desc_ring` dumps those are the handle (`0x4b91`/`0x73f6`), the
   frame tick (`+0x200`/frame), and the constant `0x54`. A geometry-mismatch
   rejection would therefore have to be peer-side state, not a rejected
   argument.
3. **Descriptor record layout.** `0x641f0844` is the **cursor**; records start at
   `0x641f0848` with stride `0x14`, as `{status, handle, buffer, tick, 0x54}`.
   Track 1's "descriptor at `0x641f0844 + 0x40*profile + 0x14*slot`" omits the
   `+4`. Verified: `C0268` after STOP has slot 0 `status=1`, slot 1 `status=0` —
   the **same** active/cleared pattern as stock `C0267` — so `0x6396b3ec` was
   not rejecting every 2048 descriptor.

Also correct the probe field map wherever it appears in your notes: the
descriptor cursors are mid-REC words 5 and 7 (`0x641f0844`, `0x641f0884`);
word 6 is `0x641f0850`, a buffer-address field, not a port register. Both ports
(`0x641ef77c`, `0x641ef7b4`, words 8 and 10) read `0` under the stall.

**Target: three builds and one static answer, no camera action.** Do not arm
anything, do not run any camera script, do not record a clip.

---

## Track A — who owns IPC `0x800d` / token `0x55` (read-only static)

`0x6396b3ec` sends a command through `0x635e3b70` and requires a `0x800d` /
`0x55` response with zero status; `0x63778d8c` uses the sibling `0x6396b2c8`.
Nobody has identified the receiver.

1. Disassemble `0x635e3b70`: what transport is it (mailbox, queue, message port,
   MMIO doorbell), and what identifies the destination task or co-processor?
2. For command `0x800d`, find the handler — the dispatch table, string, or task
   entry that consumes it — and report whether that handler holds or validates
   any frame geometry, line count, or strip count of its own.
3. Do the same for `0x6396b2c8`'s command.
4. State plainly whether the receiver is on this ARM core, the MIPS VCD, or
   another block, and what evidence settles it.

Budget this track to a bounded CFG/string pass. If the receiver cannot be
identified from the image, say so and stop rather than speculating.

## Track B — extend `RouteFYuvProbe` with the remaining gate state

Pure read-only additions to the existing single-hook probe. **Keep the existing
12 `MIDREC_SOURCE_ADDRESSES` at their current indices**, so
`scripts/decode_yuv_probe.py` and every published A/B table stay valid; append
new words after index 11.

Add to the OFF dump set (new `*_VA` / `*_LEN` pairs in the same style as
`APL_SEL_BASES_VA`):

- `0x641ef4f4`, `0x30` bytes — the `0x637760d8` gate table (stride `12*profile`).
- `0x641ef50c`, `0x30` bytes — the `0x63776098` gate table
  (`+12*profile + 4*index`).
- `0x641f0998`, `0xc0` bytes — the second descriptor ring and its cursors,
  covering `0x641f099e..0x641f0a48`. Note `0x641f099e` is halfword-aligned;
  dump from an aligned base and say so in the log line.

Add to the **mid-REC** snapshot (appended, indices 12+):

- `0x64653a24` — the byte the `0x637783fe` invalidation branch tests. Mid-REC
  capture of this is the point of the change; only OFF values exist today.
- `0x641ef4f4` and `0x641ef50c` — profile-0 words of both gate tables.
- `0x641f099e`-containing aligned word — second-ring cursor.

Raise `MIDREC_SNAPSHOT_WORDS`/`MIDREC_SNAPSHOT_LEN` accordingly and keep the
window-integrity check (the `MIDREC_SOURCE_ADDRESSES` echo-back comparison)
covering the whole new set. Keep the capture trigger at
`slot136_calls == 0x20`. No new `.text` hook, no second hook, no write of any
kind to any of these addresses.

## Track C — two camera modules, built and staged only

### C1 — `WallB1Shrink2048` minus H1 (28 targets)

Copy `wall_b1_shrink2048_mod` to a 28-target variant that **drops exactly one
row**, `X(1, 0x37a, 2, 0x870, 0x800)` — YC row 1 **H1** at `0x6433a37a`, the
pair tagged with mem id `0x02d7`. Keep H2 (`X(1, 0x384, ...)`, `0x6433a384`) and
the other 27 rows byte-identical. Track 3 proved H1 and H2 feed different
consumers (`seq+0x168/+0x16a` -> MovieSplit pin `+0x20/+0x22` versus
`seq+0x14e/+0x150`), and `C0268` showed a garbled rainbow EVF.

Keep the precheck/rollback lifecycle exactly as it is, including
`previous[]`-sized arrays — adjust the hard-coded `29` to the new count. Give it
its own log path so its logs cannot be confused with the 29-target module's.

### C2 — `RouteFStage3B1b` retargeted down to 2048

A variant whose `REWRITE_TARGET` is `0x08000f00` (3840x2048) instead of
`0x09000f00`, with `REWRITE_STOCK` unchanged at `0x08700f00`. Update the two log
strings that currently read `target=3840x2304 (0x09000f00)`.

**Required addition:** its telemetry must record the **observed** pre-value of
the word it is about to rewrite, and the log must print it, whether or not the
rewrite matched. If the shrink has already driven that word to `0x08000f00`,
this variant will not match, and that fact is itself the answer to whether
`CREATE_CH` was ever the 2160 party — so the measurement must survive a no-match
run. Log `rewrite=skipped observed=0x........` rather than failing.

Do **not** build or stage any Stage3B2 variant. Do **not** arm `VcdPatch2304`:
2048 is below the stock MIPS height cap, so the stock `0x2c420811` gate passes.

### Staging

Stage all three artifacts into `MLV2.TAR` by the established procedure, then
report: per-module SHA-256, the new `MLV2.TAR` SHA-256, `libJit.so` SHA-256, and
each module's target count and log path. Re-pin whatever hash tables in the
checkout record these.

---

## Report back

- Track A: the receiver of `0x800d`/`0x55`, with the evidence, or an explicit
  negative.
- Track B: the new dump ranges and the full mid-REC address list in index order.
- Track C: the hashes above, plus a two-clip operator sequence for one cold
  boot — Clip A = 28-target shrink + probe; Clip B = 28-target shrink +
  Stage3B1b@2048 + probe — with the exact ON/OFF order and the precheck lines
  the operator should see.
- Anything you could not verify, as an explicit gap. Do not report a gate suite
  or an address as confirmed unless you decoded it in this run.
