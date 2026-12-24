# Brief k10 — Offline Geometry Naming and the ImolaEncOpen Queue Layout (analysis only, no build)

**Owner:** codex. **Deliverable:** one report file,
`research/deep_analysis/briefs/k10_geometry_queue_report.md`. Nothing else.

**Scope overrides on the standing constraints:** this task is **read-only analysis**. Write
no C, build no module, and **do not run the HANDOFF section 6 gate suite** — there is no code
change for it to gate. Do not touch any `*_mod/` directory, `FINDINGS.md`, or
`/home/brennan/Downloads/a7iii-mods-private-main/`. Do not commit. Do not touch the camera,
service mode, USB or `sudo`. This brief runs in parallel with k9, which is editing
`route_f_stage2a_mod/` and `step3a_dump_mod/` — stay out of both.

Binaries: `av-cam.bin` (18,449,784 B, SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`),
`/home/brennan/a7iii/nflasha15_ext/lib/dataflowInfraFramework.so`, and
`/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so` (12,516,292 B, SHA-256
`16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`). `rea`/Ghidra is yours.

---

## Why these four questions

Two experiments are blocked on naming, not on code.

**Stage 2B** wants to resize the encoded H.264 raster on Record only, leaving DMM idx-4 and
RTOS Slot 1 completely stock in Standby (both are live in 4K Movie Standby; see brief k9
§0). The static trace at `0x639f12bc` indicates `PIN_YC_IMAGE_SIZE_INFO` — not
`ImolaEncOpen` — governs the encoded raster. So the question is whether a **3264 active
width inside a 3840-stride YC buffer** is expressible, which requires knowing which
halfword is active width and which is buffer/line stride. Q1 and Q2 answer that.

**Stage 3** wants an in-flight `IDLE -> OPEN` rewrite of height (`2160 -> 2304`) in the
queued ImolaEnc command, for a future Tier-1A `3456x2304`. A stub cannot call
`0x63d54576` to find the entry — that would double-pop the queue — so it has to read the
queued entry in place, and it has to know which dispatch rows reach the handler at all.
Q3 and Q4 answer that.

---

## Q1 — Name the `PIN_YC_IMAGE_SIZE_INFO` halfwords

Ten halfword setters sit at `0x63d8ce3c..0x63d8cede` and write payload offsets
`+0x18..+0x2a`. Match them against the demangled
`C_DataflowInfra_Entry_ImageSizeInfo::SetData_*` methods in
`dataflowInfraFramework.so`.

Deliver a table with one row per halfword: payload offset, setter VA, the `SetData_*` name
it corresponds to, the store width and the role it implies (active width, active height,
buffer width, buffer height, line stride, crop origin, or unknown). Then carry the same
mapping onto `m_start_param +0x2c..+0x36`, which `0x636898d0` copies, and say which
`m_start_param` halfword holds which role.

State your matching evidence explicitly — symbol table, string, vtable position or
argument-order correspondence — and mark each row `[Proven-from-firmware]` or `[Inferred]`.
If a halfword cannot be named from the evidence, say `unknown`; a named guess is worse than
an honest gap here, because Claude will write a `/dev/mem` patch against this table.

## Q2 — Trace the `McAvcYcData` buffer that reaches `VIDEO_ENC_START`

`vt_sfmc_timing` slot 5 (`VA 0x646a865c -> 0x636b17ad`) and slot 14
(`VA 0x646a8680 -> 0x636b199d`) both populate an `McAvcYcData` buffer at `sp+0x24` and pass
it down `0x636af830 -> 0x63c47074 -> 0x6368bda8` (`VIDEO_ENC_START`).

For each of the two slots report: every geometry field written into that buffer, with its
buffer offset, store width, and the **source** it is read from — specifically whether the
geometry comes from the SSYC blob at `P + 0x7c` (where `P = *(this + 0x10)`), from pintab
Row 1 at `0x64356e94`, or from somewhere else; name it. Note which of the two slots actually
runs on an `st=4` Record press if the disassembly shows that, and say so plainly if it does
not.

Then answer the decision question: **what is the single cheapest in-flight edit point that
changes active width only, on Record only, without touching anything live in Standby?**
Rank the candidates you find — `P + 0x7c`, the `sp+0x24` buffer at the slot-5/slot-14 entry,
or the `VIDEO_ENC_START` entry itself — by how late they are in the chain and how many other
consumers read the same bytes. Flag any candidate whose bytes are also read by a Standby
path.

## Q3 — `r9 + 0xb8c0` width, and the queue layout

Disassemble `FUN_639f44ec` over `0x639f480c..0x639f4864`, plus `0x63d55788` (the push side)
and `0x63d54576` (the pop side).

Report:
1. Whether `r9 + 0xb8c0` holds the `(W, H)` pair as `u16` halfwords or `u32` words, and the
   exact offset of each. Note the apparent conflict to resolve: `FUN_639f44ec` writes `u16`
   via `strh` to `sp+0x18`/`sp+0x1a`, while the traced `FUN_639e6070` loads `[r0]` and
   `[r0, #4]` after `bl 0x63d54576` — say which is actually the queue element layout and
   which is a local copy.
2. The queue's full layout: element size, head/tail or ring indices and their addresses,
   element count, and how `0x63d55788` advances it.
3. **The operational answer:** the exact address expression a Thumb stub can use to read and
   rewrite the just-queued element's `H` field **in place**, without calling `0x63d54576`.
   Give it as a register-relative expression plus the constant offsets, and state what
   invariant has to hold for it to be the newest entry.

## Q4 — Which rows of the `0x64717aac` 8-state table fire on `IDLE -> OPEN`

`FUN_639e7f9c` dispatches through the 8-state table at `VA 0x64717aac`. Report:
1. Which row indices among states 1..7 dispatch `FUN_639e6070` via
   `0x63d56e25..0x63d56ecd`. Give the full row -> handler map for all 8 rows.
2. Whether `r0` on entry to the col1 handler is `r9` (so `r9 + 0xb8c0` is reachable from it);
   if not, what `r0` is and how `r9` is recovered.
3. Whether col1 is **shared** with other `ImolaEnc*` commands — list every command that
   reaches the same col1 handler. This decides whether the Stage-3 stub must guard on the
   request geometry (rewrite `H: 2160 -> 2304` only when `W/H` is `3840x2160` or
   `3456x2160`) rather than unconditionally.
4. The table's **stock contents**: the 24 `u32` words at `VA 0x64717aac..0x64717b0b` as hex,
   with the file offset you read them from. (Step3ADump's new `st3tbl` row dumps this live
   on the next camera run; the stock words are the baseline it gets diffed against. k9 is
   asked for the same 24 words independently — if the two disagree, say so loudly.)

---

## Report rules

One file, `briefs/k10_geometry_queue_report.md`, four sections matching Q1..Q4, every claim
tagged `[Proven-from-firmware]` or `[Inferred]`, every claim naming the evidence it rests
on. Negative results are as valuable as positive ones: if a symbol match or a queue layout
cannot be established from these binaries, say that and say what would settle it. End with a
short "what this cannot show" section. Push back if you think a question is misposed.
