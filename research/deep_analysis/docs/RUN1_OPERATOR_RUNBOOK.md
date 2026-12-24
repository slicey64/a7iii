# Run 1 — operator runbook (FF 4K24p XAVC-S, open-gate Step 3C)

Everything below needs the camera physically connected and `sudo`; none of it can be done
offline. Specs are locked — see `OPENGATE_HANDOFF_REPLY27.md` and `FINDINGS.md` Waves 75-82.

## 0. Prerequisites

| item | state | owner |
|---|---|---|
| `LibmprTrace.mod` entry hooks on `0x35ea08` / `0x35e5ec` | **to build** | codex |
| `Step3ADump` + the three `RAWBLK` ranges | **to build** — spec in `briefs/k4_step3a_dump_targets.md` | codex |
| Run-1 patch words | **verified** 2026-12-09, pre-images match (see below) | done |
| `create_ch` rows 37..42 | **leave at stock `3840x2160`** | — |

### The four userspace patch words (verified against `libmpr.so`, 12,516,292 B)
| file offset | before (verified) | after |
|---|---|---|
| `0x35ea60` | `0xf107465b` | `0xf1072306` |
| `0x35e64c` | `0x465b9304` | `0x23069304` |
| `0x35e328` | `0x465b9304` | `0x23069304` |
| `0x85d630` | `0x3b1b600b` | `0x3b1a600b` |

All 4-byte aligned. RTOS side: the 12 `config_start_param_avc` `+0x20`/`+0x60` alignment words on
rows 37..42 **only**.

## 1. Pre-flight (no camera needed)
```
cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
python3 run_a7m3_ram_test.py --check
```
Expect hash + USB-readiness PASS. `--check` is the default and touches nothing.

## 2. Arm Run 1 (camera connected, service mode)
```
sudo python3 run_a7m3_ram_test.py --run
```
Omit `--yes` the first time so the confirmation prompt is shown. This is a **RAM-only** write —
nothing is flashed.

## 3. Record
One **3-second Full-Frame 4K24p XAVC-S** clip. Nothing else — no zoom, no mode changes, no
S&Q/HFR (those run `Sequence_ShsMovie`, a different path).

## 4. Disarm, then arm the dump, then fetch

**Order matters. Do not skip step 4a** — `libmpr_trace.log` is written/flushed and the hooked
prologues are restored by the mod's OFF lifecycle entry, not by the clip ending.

**4a. Toggle `LibmprTrace.mod` OFF.** Expect `lt_unarmed restored=4` and `lt_done` in the log.
If you fetch without this, the trace log may be empty or truncated and the detours stay installed.

**4b. Disarm the Run-1 `FileFormat=6` builder patches before changing shooting mode.** The three
builder words force `ff=6 -> st=5` unconditionally. `st=5` rows `43..65` are HD/FHD entries
carrying 10-bit 4:2:2 Profile 122, so leaving the patches armed while switching out of FF 4K24p
XAVC-S points the encoder at the wrong profile family. Disarm first, then change modes.

**4c.** Enable the updated `Step3ADump`, then:
```
cd /home/brennan/a7iii-deep-analysis/research/deep_analysis
sudo python3 scripts/fetch_mod_log.py
```
`run_a7m3_ram_test.py --fetch-logs` also works; its `FETCH_LOG_PATHS` was corrected on
2026-12-09 to include `step3a_dump.log` and `libmpr_trace.log` (a duplicate
`libmpr_enum.log` entry was replaced).

## 5. Deliverables to hand back
1. `step3a_dump.log` — the `sfmc_enc_timing` scan, the Stage-A readback, and the 35 `rawblk` lines.
2. `libmpr_trace.log` — the `0x35ea08` / `0x35e5ec` entry hooks: `lr`, `r0..r3`, and the
   bounds-checked `*(u16*)(r0+0x38/+0x3a)` on `0x35ea08`.
3. `ffprobe -hide_banner -show_streams <clip>` on the recorded file.

## 6. How to read the result (so a failed run is still informative)

**The `FileFormat` question — read it from `step3a_dump.log`, NOT from the entry hooks.**
Look for `s3a_timing ... ff=00000006 f1f8=50 f200=50`. That is the authoritative confirmation.

> **Do not misread the entry hooks as a failure.** Run 1's new hooks sit at the **entry** of
> `0x35ea08` / `0x35e5ec`, which is *before* the patch sites at `0x35ea60` / `0x35e64e` inside
> those same function bodies. So on a **fully successful** run they still log the caller's
> original arguments — `r2=00000005` (FileFormat) and `r3=00000000` (tag selector). Seeing `5`
> there means nothing is wrong.
>
> The `r3=00000006` reading belongs to **Step 3B's hook on `0x35a48c`**, whose `lr` values are
> `0x35ea73` and `0x35e657` (returns from `bl 0x35a48c` at `0x35ea6e` and `0x35e652`, both *after*
> the patch sites). If you want that confirmation in `libmpr_trace.log` too, keep Hook 2 on
> `0x35a48c` armed alongside the two new entry hooks.

**Stage-A readback — expect `12/18`, not `18/18`.** A clean run logs
`s3a_stagea patched=12/18 stock=6 other=0 rerr=0`. `BLK[18]` holds 6 `create_ch` entries
(rows 37..42, `+0x18`, stock `3840x2160`) plus 12 `config_start_param_avc` alignment words, and
Run 1 deliberately patches **only the 12** while leaving the 6 `create_ch` rows at stock.
`patched=12/18 stock=6` is the success condition; `18/18` would mean the create_ch rows were
patched by mistake.

**The descriptor question** (`rawblk desc`, VA `0x6433a35e` and `0x6433a36a`):
- reads `3840x2160` -> geometry survives into standby; a pre-record RAM poke is worth testing next.
- reads Live-View geometry (`2000x1124`) or `0` -> standby overwrites it; resume the static trace
  at the `mov r1, r5` callee in `0x63941720` (`0x63941b5c`) / `0x63949358`, or go to Route F.

**The clamp question** (`rawblk latch`, VA `0x64688b25`, and `rawblk pintab`, VA `0x64356e5c`):
- `0x64688b25 == 0` -> the `1920x1080` MovieSplit clamp is **not armed**; it leaves the Tier-1A
  risk list.
- non-zero -> read `0x64356e5c`. It arms iff that word is `802 (0x322)` or `811 (0x32b)`. If so,
  the clamp dies to a single-byte write of `0x64688b25 = 0`.

**Cross-check:** `rawblk pintab` row 1 (REC) geometry at VA `0x64356eac..0x64356ebe` should agree
with the descriptor's W/H. A disagreement means a second geometry producer we have not mapped.
