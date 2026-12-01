# HANDOFF — A7III (ILCE-7M3 fw 4.04) uncompressed-1080p / AIC trace

**For:** a reviewing agent (DeepSeek) with access to this machine, the firmware, and Ghidra.
**From:** the Claude "architect" session.
**Date:** 2026-12-01.
**Your deliverable:** write everything you find into `/Users/brennanprice/a7iii/re/DEEPSEEK_FINDINGS.md`
(create it). Put raw facts, addresses, decompiled C, and your reasoning there. Treat this
file as context, not as gospel — verify claims against the firmware and flag anything I got
wrong.

---

## 0. The goal

hd_comp0 is a RAM-only patch that makes the A7III record **1080p H.264 High 4:2:2 10-bit**
internally (XAVC S HD 24/25/30p 50M). It applies cleanly but the **picture is garbage** on
this camera: full-frame green vertical stripes with a razor-sharp **64-pixel horizontal
period** (column autocorrelation ~0.94). We want a CLEAN uncompressed 4:2:2 picture. (True
>8-bit tonal depth is believed impossible on this body — see §4 — so the realistic target is
8-bit content in a 10-bit 4:2:2 container, with real 4:2:2 chroma and no AIC artifacts.)

## 1. Where everything is

- **Firmware:** `/Users/brennanprice/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`
  - ARM32, **base address `0x635C6000`**, Thumb-2 throughout. Little-endian.
- **Ghidra 12.2:** `/Users/brennanprice/Downloads/ghidra_12.2_PUBLIC`
  - Headless = `support/analyzeHeadless`. NOTE: 12.2 needs **Java** GhidraScripts or PyGhidra;
    plain Jython `.py` scripts fail ("Python is not available"). Java `.java` scripts work.
  - An analyzed project already exists but it is in Claude's **scratchpad** (ephemeral) at
    `.../scratchpad/ghidra_proj/avcam`, imported as `ARM:LE:32:Cortex`. If it's gone,
    re-import av-cam.bin at base 0x635C6000. (Project CLAUDE.md asks for `ARM:LE:32:v7`;
    Cortex also decompiled fine. Your call.)
- **RE workspace:** `/Users/brennanprice/a7iii/re/`
  - `exports/` — per-function decompiled C already pulled (the AIC call chain).
  - `symbols.csv` — address,name,note for everything named so far.
  - `types.h` — recovered structs (`aic_cfg_t`, `yc_entry_t`, `spica_group_t`).
  - `re/HANDOFF.md` — the detailed call-chain notes (read this; it's more granular than here).
- **Live camera dumps:** `/Users/brennanprice/a7iii testing/windows/camera_private/`
  (stock / patched / putback RAM dumps; `camlog_*.txt`, `mem_*.bin`, `m3og_result.txt`).
- **Patch kits:** `/Users/brennanprice/Downloads/hd_comp0_test` and `.../saic_fix_test`
  (source `m3*.c`, block tables, build.sh needs zig 0.13.0).
- **Second analyst's reply + evidence:** `/Users/brennanprice/Downloads/REPLY_to_FIRMWARE_TRACE_2026-11-30.md`
  and `REPLY_evidence_2026-12-01.zip` (static disasm, decoded port dumps, their garbage clip,
  their tools incl. `port_reg_dump`/`m3port_dump` + `decode_ports.py`).

## 2. What is already PROVEN (don't re-litigate; verify if you doubt it)

- **comp=0 buffer geometry is correct.** Sizer `FUN_63d42b14` = `comp ? aic(w,64)*h : w*h*2`
  → uncompressed 1080p = 4,147,200 B. Producer `FUN_63938454` pitch = `comp==1 ? AIC : linear(w)`.
  Pool id at the YC entry only picks WHICH pool (0x2d9 4K pool has 8.29 MB slots, fits).
  **So the pool/stride is NOT the cause.**
- **The SAIC patch is not the cause and err:0x04 is irrelevant to the picture.** hd_comp0's
  SyncAICSetter patch (`FUN_63930bc4`, logical ports 0/4/9/d/a/b) had a bug (set a buffer-grant
  arg to 0 → `SyncResMgr::Get` err:0x04 at camlog lines 812/819/826/833/840). A corrected
  build ("saic_fix", `subs #6`→`subs #5`) removed err:0x04 but the picture was still identical
  garbage. Plain hd_comp0 (broken SAIC) at 24p is also garbage. So neither SAIC state nor
  err:0x04 affects the recorded picture.
- **The "clean" reference clip is not from this camera.** `hd_comp0_clean_24p_C0002.MP4` ships
  INSIDE the kit zips (author's camera). The byte-identical hd_comp0 binary produces garbage on
  this body every time (clips C0163 30p, C0164 24p, C0165 24p — all 64px-stripe garbage).
- **The patch is fully active during the garbage recordings** (clips are yuv422p10le 4:2:2 →
  encoder rows patched; dumps show YC comp=0). So this is not patch reversion.

## 3. The LEADING ROOT-CAUSE HYPOTHESIS (verify / break this)

The encoder-feeding **AIC hardware units detile in 64-byte blocks** ("64-byte zero-padded AIC
blocks" per the kit guide). hd_comp0 sets the YC-table comp byte to 0 — which fixes the buffer
and producer — **but the AIC units get their comp from a DIFFERENT field that hd_comp0 never
patches.** Traced chain (all in `re/exports/`, Thumb-2 decompile):

```
FUN_63a42eb0(mode_desc, out)           mode descriptor passed in
  └ FUN_63a43588(., mode_desc)         reads mode_desc+0x04 (mode) and mode_desc+0x08 (COMP)
      └ FUN_63a44fc4(grp, mode=*(desc+4), comp=*(desc+8))
          ├ FUN_63d7658a(grp+4, mode)             (sensor/other path, param_2)
          ├ spica_program_pair  FUN_63d7670a(grp+4, comp)   units grp+0x04, grp+0x08
          └ spica_comp_setup    FUN_63d766b0(grp+4, comp)   unit  grp+0x0c
              mode byte written to each AIC unit = (comp==0) ? 6 (uncompressed) : 4 (AIC)
              via per-unit writer FUN_63d54140.
```

So the AIC units' compressed/uncompressed state is driven by **`mode_desc+0x08`**, which is
**separate from `yc_entry.comp` (+0x14)** that hd_comp0 patches. If `mode_desc+0x08` stays
nonzero, those units stay mode 4 (tiled) → the 64px stripes. The AIC dispatcher
`FUN_637760ec` maps ports to HW units **0x52–0x57 / 0x78–0x7d** (these feed the encoder);
the cfg builder `FUN_63cc8d40` defaults mode=6 but the live STOCK port dump (2nd analyst)
showed these units at **mode 4/7** — i.e., something sets them compressed at record time.

## 4. Context that bounds the effort

A second analyst concluded (and we independently confirmed the InputFormat map + buffer math):
the **encoder** supports 10-bit (InputFormats 1/2/5 exist; format 2 ran live) but **no producer
on this body writes 10-bit samples** — `McAvcYcData+0x36` (input depth) is never written in
av-cam, so depth is always 0. Their forced-InputFormat-2 test also produced green-stripe
garbage (same failure family, different patch). So the ceiling is 8-bit content; chasing true
10-bit is a dead end. We are only trying to get a CLEAN uncompressed 4:2:2 picture.

## 5. YOUR TASKS (write findings to `re/DEEPSEEK_FINDINGS.md`)

Highest value first. For each, give addresses + decompiled C + your reasoning.

1. **Where is `mode_desc+0x08` (the AIC comp) written?** Trace UP from the callers of
   `FUN_63a42eb0` (and `FUN_63a43588`). Is `mode_desc+0x08` sourced from the `yc_mode_table`
   comp byte (0x6433a2ec region, entries at +0x14), from `mov_mode_info` (0x64356f70, present
   in the dumps), or from a separate per-mode LUT? This is the crux: if it mirrors the YC comp,
   hd_comp0 *should* reach it and the root cause is elsewhere; if it's independent, that's the
   fix target.
2. **Resolve the runtime unit ids** at `spica_group` +0x04/+0x08/+0x0c. Are they the
   encoder-feeding units `0x52–0x57 / 0x78–0x7d` (from `FUN_637760ec`), or a different engine
   (the 2nd analyst noted a "SA/ZMA" set 0x5e–0x6a / 0x84–0x90)? If they are NOT the
   encoder-feeding units, the Spica path is a red herring and we need the function that
   programs 0x52–0x57 at record time — find it.
3. **Is there a mode-gated patch point** to force the AIC path uncompressed ONLY for
   XAVC S HD 1080p 50M (24/25/30p), without affecting other movie modes? (An unconditional
   force to mode 6 in the Spica funcs would likely corrupt normal compressed recording.)
   A candidate, UNVERIFIED and probably too broad: NOP the comp test —
   `FUN_63d7670a @ 0x63d7672a: 0d b9 → 00 bf`, `FUN_63d766b0 @ 0x63d766c6: 3d b9 → 00 bf`.
   Evaluate whether this is safe/mode-gated or not, and propose a better target if not.
4. **Empirical check you can do from the dumps:** compare `mem_mov_mode_info_0x64356f70.bin`
   (and any mode-descriptor-looking region) between a STOCK dump and a PATCHED dump in
   `.../camera_private/` — does any comp-like byte differ when hd_comp0 is applied? If the
   AIC-path comp is unchanged by the patch, that confirms hypothesis §3.

## 6. Output format you should produce

In `re/DEEPSEEK_FINDINGS.md`:
- A short VERDICT on hypothesis §3 (confirmed / broken / partial) with evidence.
- Answers to tasks 1–4 with addresses and decompiled C (annotated).
- Any new struct fields → suggest additions to `re/types.h`.
- `address,name` pairs → suggest additions to `re/symbols.csv`.
- A concrete, mode-gated FIX PROPOSAL if you find one: exact VA, stock bytes, patched bytes,
  and why it's safe for other modes. If you conclude no safe RAM patch exists, say so plainly
  and explain why.

Keep the firmware on this machine; don't exfiltrate it. Work from `re/exports/` where you can;
only run Ghidra headless for a new batch of functions.
