# OpenGateProbe.mod — the Option-1 open-gate silicon probe (SMOD v2)

Draft MLV2 RAM-mod implementing the Reply-16 §5 probe. Built on the Pro422Bitrate.mod
pattern (`~/Downloads/a7iii-mods-private-main/.../src/pro_422_bitrate/`). See FINDINGS.md
Waves 72/73 and OPENGATE_HANDOFF_REPLY15/16 for the derivation.

## What it does (ON)
Flips XAVC-S `FileFormat` 5→6 (→ `stream_type` 5 → av-cam Branch 1, table-driven geometry)
and makes the st=5 4K rows record **3264×2160** so the result is visibly non-stock while
staying 4:2:0/8-bit MP4. OFF restores exact 4.04 stock.

- **Stage A** — 18 av-cam `.rodata` words via `/dev/mem` (PA = VA − 0x60000000), identical
  mechanism to Pro422: 6× create_ch `+0x18` (3840→3264), 6× config `+0x20` + 6× config
  `+0x60` aligned to the matched st=4 values (so a reject means "st=5 unmuxable", not "MXF
  GOP param"). Full LIRO/G+0x3c/stock-verify/read-back/rollback.
- **Stage B** — 1 libmpr.so `.text` word `0x85d630` `0x3b1b600b→0x3b1a600b` (the 5→6 flip).
  **In-process only in v1**: patches libmpr via `mprotect`+`__ARM_NR_cacheflush` *iff this
  process maps libmpr.so*; otherwise writes nothing and logs the owning PID.

## Expected outcome (record FF 4K24p XAVC-S after ON)
- clean/sheared **3264×2160 MP4** → Branch 1 live + st=5 muxes → proceed to full Tier-1A.
- broken / MXF / timing reject → Option 1 out → pivot to Option 2 (Route F).

## Status
- All 18 av-cam stock bytes + the libmpr word **re-verified against av-cam.bin / libmpr.so**
  this session.
- Build toolchain present locally (`~/bionz-x-research/tools/...`); **`ziglang` not installed**
  — `pip install ziglang pyelftools` into a venv, then
  `python3 -I build_open_gate_probe.py --python <venv>/bin/python`.

## Build + selftest status
- Builds clean: `build/OpenGateProbe.mod` (2524 B, 0 hooks, 0 relocs).
- **Selftest PASSES 12/12** (`test_open_gate_probe_unicorn.py`, Unicorn vs real 4.04
  av-cam.bin + libmpr.so): stock-match, exact 18-word write-set, idempotent ON/OFF,
  byte-identical OFF restore, every refusal (G+0x3c/LIRO/unexpected/open-err), partial-write
  rollback, Stage-B in-process patch + idempotency + unexpected-refuse + not-mapped sentinel.

## GATES remaining before this touches a camera
1. **[DONE] Selftest** — 12/12 above; Stage B logic (maps parse, idempotency, refusal,
   sentinel) is now exercised.
2. **/proc topology (camera-only)** — confirm which PID maps `libmpr.so` and whether the mod
   runs in that process. If not, Stage B logs `libmpr_not_in_self <pid>` and defers (sentinel
   +1); v2 then adds a ptrace path for that PID. This is the one thing emulation cannot settle.
3. **Review Stage B** (codex) — the `mprotect`/cacheflush path against the live loader once
   topology is known (the emulator stubs those syscalls).

## Log (via MLV2 `--fetch-logs`, `/tmp_bt/mods/open_gate_probe.log`)
`og_pre_on <mask>` (blocks already patched) · `og_avcam_on <n>` (av-cam words written) ·
`og_libmpr_on <vaddr>` (libmpr patched in-process) **or** `libmpr_not_in_self <pid>`
(deferred). Refusals: `liro_bad`, `g3c_nonzero`, `unexpected_blk <va>`, `write_fail_rb <i>`,
`libmpr_unexpected`/`_mprotect_err`/`_readback_fail`.
