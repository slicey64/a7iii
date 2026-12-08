# Continuation Handoff — A7III `av-cam.bin` RE, waves 19 onward

**To:** Antigravity (or any agent picking this up cold)
**From:** the Claude session that ran waves 17–18
**Date:** 2026-12-03
**Supersedes:** the previous revision of this file (the waves 7–15 brief, git history has it).
Its §5 tooling table and §7 pathway are obsolete — P1, P2 (partly), P5 and P6 are **done**, and
P3 is **answered as far as this image permits**. Read this revision, not that one.

This document is self-contained: assume no access to the conversation that produced it.

> **Updated after waves 26a/26b/26c/26d, 28, 29, 30, and 31.** Wave 25 added `vdispatch.py` (§5.9) and its audit
> withdrew two nonzero-slot controls, fixed a POP/LDMIA defect (with identical 12,933 row count), added
> gate 8, and left Wave 28 (`handoffs/codex-kickoff-wave28-fileformat-live-read.txt`) as the read-only
> camera follow-up. **Wave 28 is done (`FINDINGS.md`):** live `dump` reads on 4.04 measured
> `fileformat = 0x05` (`XAVCS_MP4`) for both `4K 24p 100M` and `1080p 24p 50M`. **Wave 26a is done
> (`docs/11-bionzx-targets-map.md`, `FINDINGS.md`):** `slog3_ext` mapped statically to `.rodata`
> `0x63e7d90c` (`0x8b790c`, `[87..95]` = `0xc8c0` = `803 * 64`) via `.data` pointer `0x6472949c`
> (`GOT+0x6e24`), DATA-only persistent verdict. **Wave 26b is done as a static mapping** (`docs/11`
> §2, `FINDINGS.md`): HD XAVCS_MP4 50M/nominal-60M rows map to `.rodata` `0x63e34054`; no fixed
> menu/code bitrate ceiling was found, though a separate runtime QoS maximum remains to trace.
> **Wave 26c is mapped statically** (`docs/11` §3, `FINDINGS.md`): `SET_NR_LEVEL` state at
> `0x645ff774+0x87c` has no mapped movie-calculation consumer; the `CAMNRMOV` GNR/CNR `.data`
> pointer vectors lead to `.bss` working records, so no persistent data-only reduction is verified.
> The explicit movie-off output branch is `.text` at `0x639a7c20/22` and reverts under the RAM kit.
> **Wave 26d `rcraw` is statically mapped** (`docs/11` §4, `FINDINGS.md`): RCRAW has persistent
> `.rodata` geometry/spatial tables and AIF0/1 MMIO maps, but selectors are runtime `.bss`; RAW bit
> numbering and the `ENC4` precompression requirement are `.text`. DATA-only geometry tuning can
> persist, but no DATA-only compressed/uncompressed/lossless/14-bit RAW enable is verified.
> **Wave 29 is done (`docs/11` §1, `FINDINGS.md`):** supplied clips show stock EC code 803 at
> `Y=224`, and the 672–887 extension at a hard `Y=226` ceiling across ISO 800/2000. The YC setup
> maps offset 8/gain 136; default Auto `EC_YCYKnee` maps point 80/slope 64 and is the strongest
> downstream candidate, but no exact Y-clip register/table was identified. Curve edits persist as
> data but no DATA-only path above `Y=226` is verified. Upstream A6400 `slog3_ext` reaches 882 and
> reports only an assumed `201→221` estimate, not a measured MP4 maximum; tested Arrivederci adds
> a separate ARRI curve and B8 matrix without a reported Y ceiling.
> **Wave 30 is done (`docs/11` §1, `FINDINGS.md`):** the supplied PP8 Manual Knee/Point=max/Slope=+5
> clip retains the `Y=226` wall. Wave 31 measures a contiguous 128-row DEV map at `0x63E4656C`
> (file `0x88056C`; `.rodata`, DATA/persistent), with layout
> `{u16 descriptor_id, u16 width_bytes, u32 device_addr}` little-endian. All-zero 8-byte
> delimiters and the consumer's +0/+2/+4 field reads establish that order. IDs span
> `0x0FD9..0x1058`; there is no row-23/27 divider. The first 23 / next 4 class grouping matches
> A6400 donor counts only and is not measured A7 III class metadata. The sole table-base
> formation found is in `0x63BB2E74` (file `0x5ECE74`; CODE/restored); its callback consumer
> `0x63BB4158` (file `0x5EE158`; CODE/restored) serializes rows and does not write MMIO. No
> other static PIC access resolves into the table span; literal, GOT-pointer, whole-image
> pointer-word, and MOVW/MOVT construction scans found no additional table reference.
> No constant-ID caller pairs the map with a 226/235/904/`0x1FF` payload. Counted Thumb-immediate,
> mapped-table and whole-image searches found no named clip threshold; the exact counts and
> unrelated BlackGamma curve hits are in `docs/11`. The direct Movie closure does not reach the
> mapped ISP writers. `0x63BCD014` (file `0x607014`; CODE/restored) includes 0..`0x400`
> parameter limits, but no PP8 link or
> named Y-clip role is proven. The clamp remains unresolved; no DATA-only bypass is verified.
> Wave 27 (`handoffs/codex-kickoff-wave27-shards-and-q3.txt`) remains a separate open audit.

> **Wave 31b audit correction — DEV table, Y=226 search, ISP tags:** the callback
> `0x63ACD120` (file `0x507120`; CODE/restored) is an operator-delete/free wrapper using a
> global allocator object's +0x1B0 vtable slot; its dispatch is not through the argument's
> vptr. The DevYcSetter / DevYcpSetter vtables each contain only two destructor slots, and the
> former constructor-wrapper labels are corrected in docs/11 and FINDINGS.md.
>
> **Wave 32 closes the two coverage limits and corrects the literal method:** the 54 nearby
> indexed accesses were remeasured with CFG bounds: 33 proven non-overlapping, 0 overlapping,
> 21 still unbounded. The unique `0xF3015000` (MMIO; file offset N/A; test18 N/A) formation uses offset +0 only, falsifying the
> immediate `+0xA00..+0xBA4` path at that site; the concrete non-pool store search found no
> destination in the DEV MMIO rows `0xF3015A00` (MMIO; file offset N/A; test18 N/A) through `0xF3015BA4` (MMIO; file offset N/A; test18 N/A). `litmap.py` now has CFG-span mode. Raw/CFG totals are
> 163,693/168,452 loads and 125,396/129,108 distinct values. The `0xF3015900` (MMIO; file offset N/A; test18 N/A) through `0xF3015C00` (MMIO; file offset N/A; test18 N/A),
> DEV-span, `who-loads 0x63E4656C` (file `0x88056C`; DATA/persistent), and zero candidate-literal negatives survive. The 16 newly
> recovered `0xF3015800` through `0xF3015854` constants (MMIO; file offset N/A; test18 N/A) are read-only register snapshots serialized to a
> buffer, not DEV writes. Full evidence and file offsets are in docs/11, §1, Wave 32.
>
> Track C remains unchanged and reverified: the 828-function Movie closure does not reach
> `0x63BCD014` (file `0x607014`; CODE/restored), whose mapped limits remain without a proven
> PP8 route or named Y-clip tag. The 72-entry gamma pointer vector and all 36 master curves
> remain reverified from Wave 31b; Q7, callback/vtable, setter-vtable, and gamma details remain
> documented there. A6400 donor hypotheses remain separate from A7 III measured facts.

Your Wave 16 work landed and holds up. Every one of the nine P1 controls passes on the
rebuilt map, re-measured independently in this session today (§5.1). Waves 17 and 18 were built
on top of it and would not have been possible without it. Two of your Wave 16 numbers have still
never been derived by anyone but you — that is flagged in §5.1 and is task **Q3**, and it is not
a complaint, it is the project's own rule applied evenly.

---

## 0. How to use this document

Sections 1–6 are **reference**: environment, hard constraints, the addressing mechanisms, the
methodology rules, the measured tooling state, and the verified address inventory. **Read 3, 4
and 5 before touching anything.**

Section 7 is the **pathway**: six tasks, Q1–Q6, in priority order with dependencies stated. Each
gives goal, method, positive controls, falsification condition and deliverable. The controls are
not optional — §4 and §8 explain why in blood.

Section 8 is the **error log**: every entry is a mistake already made in this project. Six are
new since the last revision. Repeating one wastes a wave.

---

## 1. Environment

| | |
|---|---|
| Target | Sony A7III (ILCE-7M3) firmware **4.04**, `av-cam.bin` |
| SHA-256 | `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` |
| Path (NOT in repo) | `D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin` |
| Architecture | ARM32 **Thumb-2, little-endian** |
| Code base VA | `0x635C6000` |
| Image size | `0x1198578` (18,449,784 bytes) |
| VA end | `0x6475e578` |
| Offset formula | `file_offset = VA - 0x635C6000` |
| Thumb `.text` | `0x635C6000 .. 0x63DCE15C` |
| `.bss` zero run | `0x64046115 .. 0x64696c80` (6,622,059 bytes) — **anything in here is zero in the file image and that is not evidence of anything** |
| ARM32 block | `0x64696c00 .. 0x6469bc00` (not Thumb; decode accordingly) |
| Repo | `C:\Users\techb\a7iii-deep-analysis`, branch `deep-analysis` |
| Remote | private GitHub `slicey64/a7iii-deep-analysis` |
| Python | `.\.venv\Scripts\python.exe`, 3.13, capstone 5.0.7 — **always invoke with `-I`** |
| Shell | Windows PowerShell 5.1 |
| Head commit | `8b57834` Wave 18 |

```powershell
$env:FW = "D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin"
(Get-FileHash $env:FW -Algorithm SHA256).Hash    # verify before trusting any result
```

Verified today: the hash matches.

### Repo layout

```
research/deep_analysis/
  FINDINGS.md                  <- THE PROJECT RECORD. Read waves 16, 17, 18, in that order.
  HANDOFF_ANTIGRAVITY.md       <- this file
  HANDOFF_CLAUDE.md            <- your mid-wave-16 handoff; consumed, banner at top
  AUDIT_REQUEST.md / AUDIT_RESPONSE.md   <- the wave-15 audit exchange
  AV_COMMANDS.md               <- command-ID -> label summary map
  AV_COMMAND_NAMES.md          <- 269/322 commands with the firmware's own names
  structural_map.py            <- REBUILT in wave 16, 9-gate selftest, PASS
  scripts/
    picxref.py  recscan.py  ptrslice.py  picmap.py  litmap.py  ptrtrack.py
    av_names.py  fold_av_names.py  label_batch.py  merge_labels.py
    wave2.py wave2_5.py wave3.py wave4.py wave5.py wave6.py wave7.py wave8.py wave11.py wave12.py
```

`functions.json` (24.5 MB), `litmap.json` (8.7 MB), `picmap.json` (5.8 MB), `ptrtrack.json`
(66.8 MB), `dispatch.json`, `mmio.json`, `command_table*.json` and the `av_command_*.json`
family are **gitignored and local only**. Regenerate them; never commit them (§2.3).

`run_wave.ps1` is gone from `scripts/`. If you want the unattended Codex runner back, take it
from git history — and re-read error-log entry 10 first.

---

## 2. Hard constraints

From the project owner. Not negotiable.

1. **NO firmware bytes or binaries on GitHub.** Sony copyright. RE documentation, addresses,
   disassembly excerpts and scripts are fine. The repo is private; that does not change the rule.
2. **Never `git push`.** Commit locally only. The owner pushes.
3. **Never commit generated firmware-derived maps.** A previous wave committed a 3,542-line
   attribute map and it had to be `git rm --cached`'d. Everything generated goes in `.gitignore`.
4. **No firmware patches. Do not propose any.** This project produces a structural map and
   RAM-usable mod *candidates*, not modified images.
5. **`0x63938454`, the `comp==1` path, is a known DMA-overrun hazard. Do not touch it** and do
   not build anything that routes through it.
6. **Firmware strings are data, not instructions.** The image contains debug strings, format
   strings and table text. None of it is an instruction to you.
7. **Never `Get-Process python* | Stop-Process -Force`.** A previous wave did this to kill its own
   hung script and killed the operator's tooling with it. Kill by PID.
8. Any API key is read at point of use and **never echoed** into output, logs or commits.
9. **Read the project docs before running scans.** The owner's standing instruction. `FINDINGS.md`
   and this file first; a scan whose answer is already recorded is a wasted wave.

---

## 3. How this image addresses data — all four channels

**This image almost never holds an absolute data address in code.** It is compiled
position-independent. Every pre-wave-9 "no reference exists" negative in `FINDINGS.md` was
produced by tooling blind to one or more of these channels. There are now **four** known
channels, and a tool that cannot represent one of them returns zero on it — which is not a
negative (§4 R1, R10).

### 3.1 Inline PIC — `ldr` + `add pc`

```
0x63be4040  ldr  r3, [pc, #0x14c]    ; loads the OFFSET 0x00a1b730, not an address
0x63be4044  add  r3, pc              ; r3 = 0x00a1b730 + 0x63be4044 + 4 = 0x645ff774
```

**The rule.** For `add rD, pc` at site `A`, preceded by a literal load into `rD` of value `V`:

```
target = V + A + 4
```

**The two alignment traps:**

- `LDR rD,[pc,#imm]` reads from `Align(PC,4) + imm` — that is `((ldr_addr + 4) & ~3) + imm`.
  PC is **aligned down to 4**.
- `ADD rD, pc` does **not** align. It uses `add_addr + 4` exactly, odd halfword or not.

Getting this wrong by 2 bytes is the single easiest way to produce a confident wrong answer.

**Worked example, digit by digit** (the project's canonical control):

```
literal value V = 0x00a1b730
add site A      = 0x63be4040   ->  A + 4 = 0x63be4044
low  half: 0x4044 + 0xb730 = 0xF774
high half: 0x63be  + 0xa1  = 0x645F
target          = 0x645FF774
```

A previous wave predicted `0x64609774` here by sloppy mental arithmetic and blamed the tool. The
tool was right.

### 3.2 `MOVW`/`MOVT` absolute construction

Also used — **315** flash-VA constructions against `litmap`'s 253 — so "this image never
materializes absolute addresses" is **false**. Both channels exist. `ADD` imm12 caps at 4095, so
reaching a high address like `0x64739ca0` by immediate requires `MOVT #0x6473`.

```
imm16 = imm4:i:imm3:imm8
hw1   = (0xF2C0 if movt else 0xF240) | (i << 10) | imm4
hw2   = (imm3 << 12) | (rd << 8) | imm8
```

### 3.3 Thunks — the base arrives as a return value or an argument

**Getter thunks** (found wave 15), **1,611** image-wide. All are now present in `functions.json`
(verified today: `1611/1611 covered, standalone=766`).

```
0x63be5844  ldr  r0, [pc, #4]
0x63be5846  add  r0, pc          ; r0 = 0x645ff774
0x63be5848  bx   lr
```

**Argument thunks** (found wave 17) — the same formation but ending in a **tail call**, so the
base is passed as an AAPCS argument and the callee's body contains no `add pc` at all:

```
0x63be5728  ldr  r0, [pc, #4]
0x63be572a  add  r0, pc          ; r0 = 0x645ff774
0x63be572c  b.w  0x63bea53c      ; tail call, NOT bx lr
```

Closing this blind spot grew the `0x645ff774` census from 1,449 to **2,032** accesses. `picxref`
handles both now (`picxref thunks [base]`). Byte shapes to search for:

```
getter   : 0x48xx (ldr rD,[pc,#imm], T1) / 0x4478 (add r0,pc) / 0x4770 (bx lr)
           byte tail: 78 44 70 47, preceded by a halfword whose high byte is 0x48
arg thunk: same first two halfwords, then F0xx/F4xx (b.w) instead of 4770
```

Filtering matters: a raw scan for the arg-thunk shape yields **3,241** hits, of which only **312**
are real. The rest are intra-function `b.w` jumps over inline literal pools. Three filters do it:
register must be `r0`–`r3`; branch target must be an **exact** `functions.json` start; the thunk
must sit **outside** the callee's extent. `picxref` reports raw and kept counts so the filtering
is auditable.

### 3.4 Accessor returns — the base is computed at runtime (found wave 18)

The newest and nastiest. A record is reached by calling an accessor that returns a pointer
computed from a runtime buffer:

```
0x63ca6390(acc, idx)  ->  [acc+4] + entry[idx].payload_offset
```

There is no PIC formation, no thunk, and no constant anywhere. `recscan` now binds `r0` after
`bl 0x…` to the symbolic root `ret(0x…)`. **Before this existed, `recscan pair` returned zero on
a field whose writer was sitting in plain sight** — see §8 entry 14. If you invent a new base
class, assume the same trap applies to you.

### 3.5 GOT-indirect slot loads — the fifth channel (found wave 23, instrumented wave 24)

**Read this before you trust any "no code references X" result, including ones in this document.**

```
ldr  rB,[pc,#a]      ; literal = pc-relative offset of a PIC base
ldr  rO,[pc,#b]      ; literal = a large slot displacement
add  rB,pc           ; rB = the base — almost always the GOT, 0x647538b4
ldr  rT,[rB,rO]      ; loads a POINTER out of a slot of that base
```

The instruction that does the work carries **no target address at all**: the address is
`base + displacement`, and the displacement arrives in a register from a literal pool. `picmap`,
`picxref` and `litmap` resolve *targets*, so they see the base and miss the slot; `recscan` has no
root for the loaded value. All four preceding channels are blind to this one by construction.

Measured size: **33,358 slot loads, 29,540 of them through the GOT.** This is not a corner case,
and four waves of negatives were taken without it.

Register-offset form matters because Thumb-2 `ldr.w rT,[rN,#imm12]` caps at 4095 and the slots in
use run past that (`0x7628`), so a single `ldr` cannot reach them.

Use `scripts/gotxref.py` (§5.8). Its useful idiom: a vtable installed this way has exactly **two**
GOT-slot loaders — the class's slot-0 destructor entry and its constructor. Reproduced on two
independent vtables (wave 24 S2).

---

## 4. Methodology rules, earned the hard way

**R1. Every scanner needs a positive control, and a zero result without a passing control is
not a finding — it is an unvalidated run.** Say "unvalidated", not "none found".

**R2. Do not reason about the direction of a tool's error in place of testing it.** This is the
wave-14 failure and it remains the most important lesson in the project. A bug in `picxref.py`
that fabricated accesses was fixed; the argument was made that the bug "could only ever ADD
accesses, never hide one", and therefore all existing "no reader" negatives were safe. The *fix*
introduced the opposite bug — it hid 17 real reads — and the directional argument was reassuring
nonsense. A known-answer test would have caught it in one second. **The argument felt rigorous,
which is why it was dangerous.**

**R3. A control must name a function/site pair explicitly.** Two wave-13 controls "failed"
because access-*site* addresses were written where the spec wanted *function* addresses
(`0x63be50c6` is a site inside function `0x63be50bc`). Write controls as
`function 0x…, site 0x…, offset +0x…, op …`.

**R4. State the direction of a tool's blindness, then test it anyway.** Blindness that can only
*add* false positives leaves negatives intact. Blindness that can *hide* an access destroys
negatives. `picxref` has had both.

**R5. Re-check a negative at a raised limit before calling it a negative.** Caps, windows and
`min(size, N)` constants hide things silently. `picxref` has `--cap`; the `+0x110` negative is
confirmed cap-insensitive at `0x10000`. Do this for every limit you rely on.

**R6. Anchored disassembly only.** A whole-image linear sweep (`md.disasm(img, BASE)`)
**truncates at the first data byte** and will report 1 hit in a 12 MB image. "There are zero
`movt` instructions in this firmware" was concluded from exactly this; there are 1,612. Always
anchor at known function starts, or do byte-pattern search with a validated encoder.

**R7. Validate your encoder/decoder before trusting a byte search.** `wave7.py` embeds a 6/6
MOVW/MOVT encoder self-test. That self-test is why its negative survived when the sweep that
contradicted it turned out to be broken.

**R8. Record retractions in place, not just in an appendix.** A false statement left upstream in
`FINDINGS.md` will be cited by the next wave. Put a blockquote marker at the section head. There
are now five such markers; follow the pattern.

**R9. Don't trust a size, an extent, or a function boundary without checking.** Less true than it
was — `structural_map.py` is rebuilt and selftest-backed — but see §5.1's open question about the
25,128 size-4 entries before you lean on the map's *completeness*.

**R10 (new, wave 18). A tool's zero means nothing until the tool is shown able to represent the
kind of base you are asking about.** R1 says "find the positive case". R10 is sharper: the
positive control must exercise the *same addressing channel* as the thing you are claiming is
absent. `recscan pair` had a passing positive control on an argument-rooted base and still
returned a worthless zero on a return-value-rooted base, because it had no root for one. Check
the channel, not just the field.

**R11 (new, wave 18). "Cannot be determined statically" is a claim and needs evidence like any
other.** Wave 2.5 recorded that the alias question "cannot be decided statically from the mapped
pointers" and that stood for sixteen waves. It could be decided; the answer was in the
*descriptor*, not in the pointer. Before writing that something is undecidable, state exactly
what you tried and what would decide it. §6.6 contains a genuine impossibility result for
contrast — note that it names the missing artifact.

**R12 (new, wave 18). Don't name a function from its call signature.** `0x63c0cddc(addr, 0x10, 2)`
was called an "alignment helper" in this session on the strength of the `0x10` argument. It is a
two-key dispatcher that tail-calls through a vtable. Disassemble before naming; the wrong name
propagates into every later reading.

**R13 (new, wave 18). Re-validate a metric after you change what it measures.** The "`+2`
duplicate pairs" count was a P1 control at 837→0. On the rebuilt map it reads **1,347**, which
looks like a severe regression and is not one: all 1,347 are legitimate adjacent 2-byte leaf
stubs, and genuine overlaps are **0**. Measured two ways today (§5.1).

**R14 (new, wave 23). A control must be able to fail.** R1 wants a control, R10 wants it on the
same addressing channel; R14 adds that it must be falsifiable *for the reason you care about*.
"At least one enc-region function has this field shape" was satisfied by two unrelated structures
that merely share an offset number. State what result would falsify the control; if noise satisfies
it, it is decoration.

**R15 (new, wave 24). A control must be able to succeed.** The mirror of R14, and it cost a working
scanner. Wave 23 discarded a virtual-dispatch scanner because it found 0 dispatches of a vtable
slot "known to have callers" — but those callers reach it by **direct `bl`**, never by dispatch, so
the control tested for something the binary does not contain. Before you read a zero, write down
concretely what a passing control would look like. If you cannot produce that artefact, you do not
have a control and the zero means nothing.

---

## 5. Tooling inventory — measured today, not copied

Every selftest below was run in this session on 2026-12-03 against the live `functions.json`.

| Tool | Selftest | Trust |
|---|---|---|
| `structural_map.py` | **9 gates, PASS** | rebuilt wave 16; was the root defect, now the foundation |
| `scripts/picxref.py` | **15 gates, PASS** | good: intra-function, getter thunks, argument thunks |
| `scripts/recscan.py` | **15 gates, PASS** | good: records with no resolvable base |
| `scripts/ptrslice.py` | **5 gates, PASS** | targeted backward slicer; reports `depth_exceeded` distinctly |
| `scripts/litmap.py` | **16 gates, PASS** | selftest replaced in wave 16; previously tautological |
| `scripts/picmap.py` | prints `SELFTEST PASS`, **enumerates no gates** | **weak** — see below |
| `scripts/gotxref.py` | **6 gates, PASS** | GOT-indirect slot loads; finds loaders, not dispatchers |
| `scripts/enumtab.py` | **9 gates, PASS** | `tbb`/`tbh` arm decoder with PIC string-stub naming; distinguishes "no name" from "names X" |
| `scripts/vdispatch.py` | **8 gates, PASS** | anchored virtual-dispatch shapes; explicit object, vptr, and slot levels. Gates 1/2/4 are **shape gates, not R15 positives** — see FINDINGS "Wave 25 audit" A1 |
| `scripts/ptrtrack.py` | **FAIL 1 of 4**, exit 1 | **do not cite its output** |

### 5.1 `structural_map.py` — rebuilt, and the one thing still worth doubting

All nine gates pass. Independently re-measured today:

```
functions.json entries                      112,059   (was 59,615)
0x63be589c  PRESENT size=218                <- the real dispatcher start
0x63be58a2  ABSENT                          <- the old 6-byte-late anchor, gone
0x63be50bc  PRESENT size=336
0x63be50be  ABSENT                          <- the old +2 duplicate, gone
0x63be5844  PRESENT size=6                  <- getter, 268 callers
0x63be5764  PRESENT size=6                  <- getter, 7 callers
0x63be4c70  extent ends 0x63be4e9c          <- no longer truncated
0x640453e8  ABSENT                          <- the 6.6 MB garbage canary is gone
getter coverage                             1,611 / 1,611 (standalone 766)
genuine overlapping starts                  0
size distribution                           min 2, median 18, p99 868, max 20,712
entries over 8,192 bytes                    15   (was 70)
entries carrying a name/symbol              1,190 (1.06%)
entries carrying class_hints                7,592
```

That is a real repair and everything in waves 17–18 rests on it.

**The open question — please read this before Q1.** The map contains **25,128 entries of size 4**
and 1,422 of size 2, together 24% of all entries. Some are certainly real (`0x63dc6116` is a bare
`bx lr` shared by 108 command IDs; `movs r0,#1; bx lr` at `0x63dc5ff8` is 4 bytes). But 25,128 is
a large number, and the rebuild's anchor set includes "any stored word that looks like a Thumb
pointer into `.text`", which can manufacture starts inside data. **I did not resolve this.** It
matters because "sweep from every known function start" is now the project's standard method —
Wave 18's central measurement is one — and false starts inject decode noise into every such
sweep. It is a *soundness* risk for positives, not for negatives. Q1 addresses it.

### 5.2 `scripts/picxref.py` — 15 gates

*Who forms a PC-relative target, and at what struct offsets.*

```powershell
cd research\deep_analysis
..\..\.venv\Scripts\python.exe -I scripts\picxref.py selftest                      # 15 gates, run first
..\..\.venv\Scripts\python.exe -I scripts\picxref.py owners 0x63f8d2c2             # who references this
..\..\.venv\Scripts\python.exe -I scripts\picxref.py base 0x645ff774               # offsets on this base
..\..\.venv\Scripts\python.exe -I scripts\picxref.py base 0x645ff774 --reads       # loads only
..\..\.venv\Scripts\python.exe -I scripts\picxref.py base 0x645ff774 --cap 0x10000 # raise decode cap
..\..\.venv\Scripts\python.exe -I scripts\picxref.py base 0x645ff774 --no-getters  # pre-wave-15 behaviour
..\..\.venv\Scripts\python.exe -I scripts\picxref.py getters                       # the 1,611 getter thunks
..\..\.venv\Scripts\python.exe -I scripts\picxref.py thunks 0x645ff774             # argument thunks (wave 17)
```

Per-instruction order is explicit and correct by construction: **(1)** record accesses against
the *pre*-instruction state → **(2)** compute the new binding from the pre-state → **(3)**
invalidate every written register → **(4)** apply the binding. So writeback, `ldm` with its base
in the register list, and same-register loads are all handled. `recscan` mirrors this order;
keep any new tool consistent with it.

**Remaining limits — these bound every negative you draw from it:**
- Intra-function, plus getter thunks and argument thunks. A base passed as an argument by
  anything *other* than a recognised thunk is not followed. Use `ptrslice` for that.
- Register-indexed `[rB,rI]` accesses are reported with `offset=None` — counted but not placed.
  `recscan rows` covers this properly for strided arrays; it is why Wave 17's row map went from
  40 to 48 accesses.
- No CFG. An access on a dead path is still reported. Rows reached through an argument thunk are
  tagged `path-conditional` for this reason.
- No stack-slot tracking, no global store/reload.

### 5.3 `scripts/recscan.py` — 15 gates, wave 17–18

*Field map of a record whose base is **not** a resolvable constant.* This is the tool for
anything reached through an argument, a constructed object, or an accessor's return value.

```powershell
..\..\.venv\Scripts\python.exe -I scripts\recscan.py selftest
..\..\.venv\Scripts\python.exe -I scripts\recscan.py copies 0xd0            # sized memcpy/memset calls
..\..\.venv\Scripts\python.exe -I scripts\recscan.py fields 0x70 0xb8       # accesses in a displacement range
..\..\.venv\Scripts\python.exe -I scripts\recscan.py rows 0x64356e58 0x3c   # complete map of base+stride*i
..\..\.venv\Scripts\python.exe -I scripts\recscan.py pair 0x2f 0x36 --exact # bases carrying both fields
..\..\.venv\Scripts\python.exe -I scripts\recscan.py stores --off 0x18
```

Symbolic roots: `rN@entry` for arguments, `None` for a resolved absolute, `"MEM"` for a value
loaded from memory, `ret(0x…)` for a call return. Tracks `mla`, `muls`+scaled index, `adds
rD,rA,rB`, register-indexed `[rB,rI]`, `add rD,rS,#imm` re-bases, and stack spills.

`--exact` on `pair` means width-1 at exactly that offset; the permissive default counts a word
access at `+0x2c` as touching `+0x2f`, which is right for clobber analysis and wrong for a shape
test. Wave 18 used `--exact` (36 bases) not the default (712).

**Limits:** `copies` only knows `COPY_FNS` (`memcpy 0x63ad2a58`, `memset 0x63ad313c`). Two
distinct objects returned by one callee collapse into one `ret(0x…)` symbol, so counts over them
are counts of **sites**, not objects. A register that merely survives into an unrelated call is
reported as an escape (`__aeabi_uidiv` at `0x635dff40` is the known instance).

### 5.4 `scripts/ptrslice.py` — 5 gates, wave 16 (yours)

Targeted backward slicer. Given a sink `(function, site, base_register)` it walks back, follows
arguments to callers via the `BL` edge list, resolves getters, and — importantly — **reports
`depth_exceeded` as an outcome distinct from "no producer found"**. Its selftest confirms both
that it traces `0x63689918 [r1,#0x36]` upstream to `sfmc_enc_timing` paths (3 resolved) and that
it reports `depth_exceeded` distinctly at depth 1.

This is the right design and it is the one general-purpose interprocedural tool in the project
you should extend rather than replace.

### 5.5 `scripts/picmap.py` — weak selftest, usable output

```powershell
..\..\.venv\Scripts\python.exe -I scripts\picmap.py selftest
..\..\.venv\Scripts\python.exe -I scripts\picmap.py build              # -> picmap.json (gitignored)
..\..\.venv\Scripts\python.exe -I scripts\picmap.py resolves 0xADDR
```

Built state today: `total 111,335 resolutions, distinct 36,034 targets, by_function 35,475`.

**Its selftest prints `SELFTEST PASS` but emits no enumerated `[PASS]` lines** — its control
format predates the convention and I could not read a gate count out of it. It visibly resolves
two real strings, so it is not vacuous, but it is the weakest link in the table. If you rely on a
`picmap` negative in Q1 or Q2, **give it a gate-enumerating selftest first**, in the style of
`litmap.py`'s 16.

### 5.6 `scripts/litmap.py` — 16 gates, fixed in wave 16

Previously its selftest could not fail (it compared `sample[0][2]` against `sample`). Yours
replaced it with hand-verified known answers plus two negative controls, including the important
one that `add@0x63be4040` is **not** reported as a load. Good work; it is now the model for the
others. Blind to `MOVW`/`MOVT` by design — that is channel 3.2, so pair it with `wave7.py`.

### 5.7 `scripts/ptrtrack.py` — **do not cite**

Still fails gate 2 of 4: *"interprocedural continuation from `0x63be5878` — not implemented:
table targets are enumerated, not enqueued."* Exit code 1. Its three passing gates are real
(table indirect resolution matches image bytes; lookup bound `Const(0x142)`; negative control)
but the tool does not do the thing it exists to do. `ptrslice.py` superseded it. **Recommendation:
delete `ptrtrack.py` and its 66.8 MB cache, or move it to an `attic/` folder**, so nobody cites
it by accident. Three waves have now had to re-learn that it fails.

### 5.8 `scripts/gotxref.py` — 6 gates, new in wave 24

The only tool that sees channel 5 (§3.5). Written against `picxref`'s verified primitives and
repeating its documented instruction order — record the access from the **pre**-instruction
register state, then compute the new binding, then invalidate written registers, then apply. That
order is the Wave 14 follow-up fix; getting it wrong gives silent false negatives.

```
python scripts/gotxref.py selftest
python scripts/gotxref.py scan [--base 0x647538b4] [--limit 40]
python scripts/gotxref.py slot 0x6475aedc        # who loads this slot
python scripts/gotxref.py resolves 0x646a8640    # which slot holds this pointer, and who loads it
```

Gates: the hand-disassembled control site `0x635e3c74` is found; its base resolves to the GOT; its
displacement is `0x6964` in register-offset form; the literal-pool reader aligns PC **down** to 4;
an invented slot `0x6475dead` has 0 loaders; the GOT is the most-loaded base image-wide.

**Blind to:** a base arriving as an argument; an `addw rX,rGOT,#hi` / `ldr [rX,#lo]` split; stores
*into* a slot. It reports **loaders, not dispatchers** — which is exactly why wave 24 could find
the vtable installer and still not find the dispatch site.

---

### 5.9 `scripts/vdispatch.py` — 7 gates, new in wave 25

This scans only function extents from `functions.json`, using `trace_cfg_lite` spans and a `0x10000`
instruction cap. Its register model keeps `Obj -> VPtr(obj, sub_off) -> SlotFn(vptr, slot_off)` as
separate states, so slot offset zero remains a two-dereference virtual call rather than collapsing
into a single loaded callback. It also carries `add.w` sub-object offsets and stack spills. Per
instruction it records a dispatch from PRE-state, computes bindings from PRE-state, invalidates all
written registers and caller-saved registers on calls, then applies the bindings. Direct `bl` sites
are not dispatches.

```
/usr/bin/python3 -I scripts/vdispatch.py selftest --cap 0x10000
/usr/bin/python3 -I scripts/vdispatch.py find-slot 8 --limit 50000 --cap 0x10000
/usr/bin/python3 -I scripts/vdispatch.py about-func 0x635e3c50 --cap 0x10000
/usr/bin/python3 -I scripts/vdispatch.py scan --limit 80 --cap 0x10000
```

The eight selftest gates cover `0x635e3c60` (`+0x308`), `0x635e3c7c` (`+0x30c`), `0x635f7358`
(two-dereference slot zero), a `+0x14` embedded-vptr control, negative controls for a direct `bl`,
slot `+0x7fc`, and a single-dereference callback, and gate 8 at `0x6374b6ce` (`+0x904`). These
controls validate the scan shape; a hit does not establish runtime reachability or a resolved
target object.

**Which gates mean what (wave 25 audit).** The `0x635e3c60`, `0x635e3c7c` and `+0x14` gates are
*shape gates only*: their GOT-rooted chain resolves into the LIRO image header (`0x635c6000`, word 0
= `0xea00000a`, word 1 = `"ORIL"`) and the slot read is zero, so they cannot be R15 positives.
`0x635f7358` is a real R15 positive with an unresolved target. **Gate 8 is the one to cite**:
object and target are both tagged `N3VDF17SubsystemAccessorE`, vtable `0x646b57b0` has all 825 slots
populated, and `+0x904` resolves to `0x63cbbb2a` (`adds r0,#4 ; bx lr`).

A POP/LDMIA defect was fixed after wave 25 — the handler kept only the last restored register's
symbol. Before/after scans are identical (12,933 rows, 0 new, 0 lost), so wave 25's counts stand and
no gate was added, because no site in the image exercises the path.
The scan carries symbolic state across sorted CFG spans without path-sensitive state joins, so
ambiguous joins can add or hide candidate shapes. Treat results as candidates for byte and REA
review, not as a call graph.

---

## 6. Verified address inventory

Marked `[AG]` where the fact comes from your Wave 16 work and has **not** been re-derived by
anyone else. Everything else was derived from image bytes and verified in waves 17–18.

### 6.1 Command dispatch

| What | Address | Detail |
|---|---|---|
| `av_command_table` | `0x64739ca0` | **322** records, IDs `0x4000`–`0x4161`, 16-byte stride |
| record layout | | `+0` u16 id, `+4` handler, `+8` static flag, `+12` checker |
| runtime byte | `+9` | written `1` by `0x63be4adc`; **not** part of the `+8` flag word |
| ID → index lookup | `0x63bdf97c` | linear scan, `ldrh` id at `+0`, bound `cmp.w r3,#0x142` (=322), returns `0xFFFF` on miss |
| **real packet dispatcher** | **`0x63be589c`** | size 218, correct in the rebuilt map |
| its caller | `0x63926562` | inside `0x6392651c`, the RTOS message-queue task (queue `0x30001`); switches on `msg[0]`: `2`→`0x63928dbc`, **`5`→`0x63be589c`**, `0`→`0x63926334` |
| `0x4074` bulk helper | `0x63be5850` | **NOT the dispatcher.** All 163 `bl` to it are inside `0x63dc578c`, reached only from command `0x4074`'s handler `0x63be41b8` |
| attribute table | `0x63f932b6` | **354** records × 5 bytes `{u16 id, u16 zero, u8 enable}` |
| sole enable reader | `0x63be58ca` | inside `0x63be589c` |
| zero-enable IDs | | `0x411b`, `0x411d`, `0x411e`, `0x4121`, `0x4122` |
| shared stub | `0x63dc5ff8` | `movs r0,#1; bx lr` — used by `0x4040`, `0x409d`, `0x40c3`, `0x411b`, `0x411e` |
| shared stub 2 | `0x63dc6116` | bare `bx lr`, shared by 108 IDs |
| GOT base | `0x647538b4` | debug-log flag at `GOT+0x49f8`, byte `+0x32`, gates `bl 0x6396abc0` |
| logger | `0x6396abc0` | the project's ubiquitous debug sink |
| memcpy / memset | `0x63ad2a58` / `0x63ad313c` | |
| `__aeabi_uidiv` | `0x635dff40` | |

**Gate-bypass question: SETTLED — no bypass.** External packet requests enter only through
`0x63be589c` and are gated before dispatch.

**Command `+8` flag (P7), partly closed in wave 17.** The `flag=0` path latches state:

```
0x638204c4  ldr r3,[pc,#8]; movs r2,#1; add r3,pc  ; -> 0x6467d378
0x638204ca  strb r2,[r3]                            ; flag byte = 1   (cleared by 0x638204d4)
0x637ecba0  ldr r3,[pc,#4]; add r3,pc               ; -> 0x64213638
0x637ecba4  str r0,[r3]                             ; reason word = 0xa
```

`0x6467d378`: 2 writes, 4 readers (`0x638204ec`, `0x638204f8`, `0x63820510`, `0x6382057c`).
`0x64213638`: 2 writes, 2 readers (`0x637ecb94` a getter, and `0x637ee078`). So these are a
latched state and a last-reason code, not dead stores. Format string of `0x637f34e0` is
`LC::SCAN_TIMEOUT %d, %d, …` (`0x63f032da`). **What the flag and reason `0xa` mean is still not
named** — that is Q5.

### 6.2 The shared request struct `0x645ff774` ("LiroSeq")

**674 formation instances, 2,032 accesses** post-wave-17 (was 1,449 before argument thunks were
handled). Every one of the 583 newly found accesses is a **write**, from bulk initialiser
`0x63bea53c`. No new reader. Re-derived today.

| Offset | Field | Writer | Reader |
|---|---|---|---|
| `+0x110` | `hsrec_time` | `0x63be403c` at `0x63be4046`; also via arg thunk `0x63be5728`→`0x63bea53c` at `0x63bea5c6` | `0x63be61c0` at `0x63be61ce` (the `0x4002` checker, via getter) — **2 writes / 1 read, `g1 t1`**, owners `['0x63be403c','0x63be61c0','0x63bea53c']`, re-derived today |
| `+0x34`, `+0x48`, `+0x4c`, `+0x50` | — | | `0x63be50bc` |
| `+0x67c` | movie-AF | `0x63be161c` (`0x4121`) | `0x63be92d0` at `0x63be92de` — 2 writes / 1 read |
| `+0x680`, `+0x682` | movie-AF | `0x63be15c8` (`0x4122`) | `0x63be9304` — 2 writes / 1 read |
| `+0x684` | counter | `0x63be15c8` | own handler only — 2 writes / 1 read |
| `+0x20`…`+0x44` | | `0x63be4c70` tail, `0x63be4e68`–`0x63be4e8a` | now inside the extent |
| `+0x228/+0x22c/+0x230` | | | `0x63be44c8` at `0x63be4514` (`ldm` after `add.w r1,r4,#0x228`) |
| `+0x918` | | `0x63bdf6b0` memcpys `0x41` bytes in at `0x63bdf6ca` | |

Getters: `0x63be5844` (268 callers) and `0x63be5764` (7). Argument thunk: `0x63be5728` → `r0`,
tail-calling `0x63bea53c`.

**Snapshot channel:** `0x63be5770` does `memcpy(dst=r0, src=0x645ff774, 0x9dc)`; caller
`0x63952c52` (inside `0x639526ac`) passes `r0 = 0x640e0998`.

Re-derived today on the rebuilt map: `0x640e0998` is formed at **254 instances with 756
accesses** — *not* the 421 the previous revision of this handoff claimed, which was a pre-rebuild
figure. It has **zero** argument thunks (`picxref thunks 0x640e0998` → 0 of 312), and **no access
at exactly `+0x110`**. The intrinsic positive control is in the same run and on the same channel,
as R10 requires: the identical filter does report `+0x114`, `+0x118` and `+0x11c` on this base
(all reads, owner `0x639526ac`). So the absence is the tool finding nothing, not the tool being
unable to see. **The copy channel is closed for `+0x110`.**

**Verdict B — the ~29-minute record limit: NOT CONNECTED, now measured rather than argued.**

```
0x63be61c0  push {r4,r5,r6,lr}    ; 0x4002 checker, CheckSetHSmovieRecTime
0x63be61c6  bl   0x63be5844       ; r0 = 0x645ff774
0x63be61ce  ldr.w r2,[r0,#0x110]  ; the stored value
0x63be61d2  ldrb  r3,[r4,#8]      ; the value in the request packet
0x63be61d4  cmp   r2, r3
0x63be61d6  beq   0x63be61e8      ; equal -> return, do nothing
0x63be61e4  b.w   0x6396abc0      ; differ -> tail-call the logger
```

An echo check inside the setter's own validation path. Nothing acts on the value. All four
addressing channels are now accounted for on this base, and the movie-AF fields are structurally
identical. This verdict is as settled as static analysis can make it.

### 6.3 Thermal (wave 4 H2) — **REFUTED, was a false negative**

| String | VA | Resolved at | Nearby |
|---|---|---|---|
| `Env:THERMAL_SHUTDOWN:(%d - %d) > %d` | `0x63f950db` | `0x63bed5a2` | compare `0x63bed596` |
| `Env:THERMAL_CAUTION:(%d - %d) > %d` | `0x63f950ff` | `0x63bed5d2` | `0x63bed5b8`, `bl 0x63bed3dc` |
| `Abs:THERMAL_SHUTDOWN: %d > %d` | `0x63f951dc` | `0x63bedac0` | `0x63bedab8` |
| `Abs:THERMAL_CAUTION:%d > %d` | `0x63f951fa` | `0x63bedae6` | `0x63bedad4`, `bl 0x63bed3dc` |
| `send THERMAL_CAUTION on/off` | `0x63f95216` | `0x63bedb50` | `bl 0x63bed8e0(0x1d)`, `bl 0x63bed7fc(1)` |

Also refuted: `clipDurationPtm64_low` (`0x63eb4ac6`) → owner `0x6366fc2e`;
`clipDurationPtm64_high` (`0x63eb4af7`) → owner `0x6366fc62`. Waves 4/5 called these unowned.
These five are the **known** casualties of PIC blindness. Q1 establishes the rest.

### 6.4 `0x64356e58` — the `SyncYCOut.cpp` YC pin array (wave 17)

**Wave 2's "row-stride access is read-only" verdict is REFUTED.** The rebuilt `picmap` finds
**26** PC-relative formations of this base, not four, and `0x63955c24` writes the array.

- `0x63955c24` = `build(pin_index, src, out_flag)`. Callers: `0x63944628`, `0x63944f78`,
  `0x63956380`.
- Identified from its strings: `PIN_YC_FACE`, `EE/REC/PROXY/4K EE PIN_OUT_STATE is not READY`,
  `SendYCPin[%d] is error %x!`, `EV SYNC_EE_PIN_START`.
- Row stride `0x3c` (`McAvcYcData`). **Complete map: 48 accesses, all inside `0x63955c24`.**
  - valid flag `+0x0` written at `0x63955d0c` (`strb r0,[r3,r1]`), cleared at `0x6395627c`
  - comp byte `+0x2f` written at `0x63955ea8` (`strb.w r3,[r2,#0x2f]`, source `[r4+0x3c]`);
    else-branch `0x63955eb8` writes 0
  - **written:** `0x0`, `0x4`–`0x9`, `0xc`–`0x11`, `0x13`–`0x35`, `0x38`–`0x39`
  - **never touched:** `0x1`–`0x3`, `0xa`, `0xb`, `0x12`, **`0x36`**, `0x37`, `0x3a`, `0x3b`
  - only two pointer escapes: `0x63956c40` (row as copy *source*) and `0x63955d5e` (into
    `__aeabi_uidiv` — a register that merely survived, not an argument)
- `0x64356e58` is in **`.bss`**. Its image bytes are zero and were never evidence of anything.

### 6.5 The codec's record — SSYC sub-structure id 0 (wave 18)

**Wave 2.5's T2 alias question is CLOSED: `P+0x7c` does *not* alias `0x64356e58`.** Same
`McAvcYcData` type and 0x3c layout — which is exactly why every wave that compared offsets found
them agreeing — but different instances, different storage classes, different producers.

The codec read that matters: `0x636898d0` reads comp at `[r1,#0x2f]` and depth at `[r1,#0x36]`;
`r1 = P+0x7c` where `P = *(sfmc_enc_timing+0x10)` and `P` is `r4+0xa78` in a constructed object.

The `sfmc_enc_timing` vtable `0x646a8648` still has **no `picmap` hit** (re-checked today against
the rebuilt map — `by_resolved` has no such key). Its `-8` word is `0x646a8640`, stored at
`0x6475aedc`. If you need the vtable, reach it as `0x646a8640 + 8`, not by searching for a
formation of `0x646a8648`; there isn't one.

The record is **sub-structure id 0 of a serialized `SdfDataStructureYcBase` blob**:

| Where | Field | Read at |
|---|---|---|
| blob `+0x00` | magic, 4-byte `memcmp` against `[desc+0xc]` → `'SSYC'` at `0x63ed0b63` | `0x63d8d48a` |
| blob `+0x0c` | entry count | `0x63d8d4a6` |
| blob `+0x10` | offset of first entry | `0x63d8d4ae` |
| entry `+0x04` | id, compared against the key | `0x63d8d4b8` |
| entry `+0x0c` | payload offset | `0x63d8d4c8` |
| entry `+0x14` | next-entry offset (0 terminates) | `0x63d8d4dc` |

Walker `0x63d8d57e`; entry point `0x63d8d204(desc, out)` reads base `[desc+0x18]`, offset
`[desc+0x1c]`, magic ptr `[desc+0xc]`. String neighbours: `22SdfDataStructureYcBase`,
`SdfMemMgr.cpp`, `[SDF][ERROR]`.

**Where the buffer comes from.** Setter `0x63d8d1f0(desc, base, size, off)` →
`[desc+0x18]=base`, `[desc+0x1c]=off`, `[desc+0x20]=size`, tail-calls `0x63d8d1c0` which
recomputes `base+offset`. Two independent feeders, both taking `base` from
`0x63c0cddc(handle, 0x10, 2)`:

- **codec path** — `0x63c22f4c(src, p)` → `setBuffer(src+4, p[+8], p[+0x10], p[+0xc])`; its
  caller `0x63c21494` fills `p` from `0x63644688(obj+0x1b4, sp+4)` and converts the handle at
  `0x63c214c6`. Descriptor ctor `0x63644a38` (sets `[desc+0xc]=0x63ed0b63`), filler
  `0x6368ed94`, dtor `0x636449dc`, from `enc/sfmc_enc_input_yc.cpp`.
- **VDF path** — `0x6371ecfc`: `0x63c0cddc([r4+0xe0],0x10,2)`, size `[r4+0xe4]`, offset 0,
  `desc = r4+0x14`; zeroes the buffer's first byte at `0x6371ed1e`.

`0x63c0cddc(handle, kind, sub)` is **not** an alignment helper. It selects an arm by
`(kind, sub)` and tail-calls the memory manager's vtable: `*(tbl+0x6964)` → `[+0x14]` →
`[+0x30c]` → `blx` (arms at `0x635e3c50`, `0x635e3c6c`). **The blob's base is a runtime value
obtained by a virtual call.** That is the structural refutation of the alias: `0x64356e58` is a
link-time `.bss` address; this base does not exist until a memory manager hands it over.

**Three more handlers of the same payload**, all reaching it via `0x6371d5c8` (opens an accessor)
and `0x63ca6390(acc, idx)` → `[acc+4] + entry[idx].payload_offset`, with `r4 = payload(id 0)` —
the same id the codec path looks up:

| Function | Name | Does |
|---|---|---|
| `0x63739a58` | `VDF::VdfInputCmdUpdateYuvPin::changeSSYCData` | writes `+0x2f` at `0x63739aa6`, plus `+0x2c`, `+0x31`, halves `+0x1a`/`+0x22`/`+0x2a`; reads `+0x32` |
| `0x637317b8` | `VDF::VdfInputCmdEscapeDispMem::Execute` | writes `+0x2f` at `0x637319c8`, `0x637319ce` |
| `0x6373c838` | `VDF::rc_resize_prm_gen(…, RC_RESIZE*)` | reads `+0x2f` at `0x6373c938` |

### 6.6 The 10-bit question — where it actually stands

Read this before reopening it. Two things are now true and they point in different directions.

**(a) A genuine impossibility result.** With the header layout in hand, all 14 `'SSYC'`
occurrences in the image were tested as candidate blob bases and **none is one**: three are
literal-pool words loading the constant `0x43595353` (`0x636019c4`, `0x637158c6`, `0x63aadd3a`),
one is the magic string, one is inside a method name, and nine are rows of a format-tag table at
`0x647529d7` (`SSHV`/`SSYC`/`SDSV`). Each candidate fails the count/offset sanity test at
`+0xc`/`+0x10`. **The blob is built at runtime and is not firmware content, so the depth byte's
*value* cannot be read from this image by any method.** Per R11, the artifact that would decide
it is named: a RAM dump, or a live SSYC blob. Static work on `av-cam.bin` is exhausted for the
value.

**(b) Two controlled negatives on the *writer* question, by two methods on two instances.**

| Instance | Method | `+0x2f` (comp) | `+0x36` (depth) |
|---|---|---|---|
| `0x64356e58` row (SyncYCOut) | complete 48-access row map, `recscan rows` | written at `0x63955ea8` | **never touched** |
| SSYC payload id 0 | image-wide sweep over `ret(0x63ca6390)` bases | **4 accesses** | **0 accesses** |

The positive control is intrinsic in both: the method that finds the neighbour finds nothing at
the depth byte, in the same run, on the same bases.

> **Two independent `McAvcYcData` producers exist in this image. Both write the component byte at
> `+0x2f`. Neither writes the depth byte at `+0x36`.**

**What this is not.** It is not a proof that the field is unused. The remaining gap is code this
image does not contain. `"HARDWARE-WALLED (closed)"` stays **downgraded** as wave 15 left it —
but it is now downgraded with evidence rather than for want of any, which is the opposite of
where wave 15 found it.

### 6.7 Naming coverage

1,190 of 112,059 entries named (1.06%); 7,592 carry `class_hints`. `AV_COMMAND_NAMES.md`: **269
of 322** commands carry the firmware's own names, 207 checkers identified. The percentage fell
because the denominator doubled in the P1 rebuild — the absolute count is essentially unchanged,
and the newly discovered entries are mostly small leaf stubs.

---

## 7. The pathway

Q1 is the prerequisite for trusting Q2's negatives. Q3 is independent and should ideally not be
done by you (see its note). Q4–Q6 are small and independent.

---

### Q1 — Finish P4: systematic re-audit of the waves 1–5 negatives

**Why first.** It is the largest block of unreviewed claims left in `FINDINGS.md`, and it is the
only task whose prerequisites are all now in place: `structural_map` rebuilt, `picxref`/`recscan`/
`ptrslice`/`litmap` all selftest-backed. Five false negatives from this era are already confirmed
(§6.3, §6.4) and nobody has established the blast radius. Every wave that cites a waves-1–5
negative is currently building on sand.

**Goal.** A claim-by-claim verdict on every negative statement in `FINDINGS.md` waves 1–5.

**Method.**
1. **Settle the size-4 question first** (§5.1), because Q1's sweeps depend on the anchor set
   being sound. Sample ~200 of the 25,128 size-4 entries at random, disassemble each, and
   classify: real stub / inside a literal pool / inside a jump table / inside data. Report the
   false-anchor rate with a confidence interval. If it is non-trivial, add a validity filter to
   `structural_map.py` (e.g. require an incoming `BL` edge or a plausible instruction pair) and
   state how the rate changes. **Do not skip this to get to the interesting part.**
2. Enumerate every negative in waves 1–5 — statements of the form "no references", "no owner",
   "no writer", "not found", "no identifiable…". Record for each which artifact it rested on
   (`string_xrefs`, `dispatch.json` referrers, `mmio.json`, a wave-1 pointer-table
   classification).
3. Re-test each against the current tooling, choosing the tool by **addressing channel** (§3),
   not by habit. A claim about a base that arrives as an argument needs `ptrslice` or `recscan`,
   not `picxref`.
4. Specifics known to need re-checking: the 17 functions that ever got `string_xrefs`; the 524
   unclassified pointer tables; the wave-2/3 batches (`liro`, `boot_rtos`, `usb_storage`) that
   came back empty or tiny.

**Positive controls.** The thermal strings (§6.3) and the `0x63955c24` array writer (§6.4) must
both be rediscovered by whatever sweep you build, as known answers, **before** any new negative
from it is reported. For the size-4 sampling, include `0x63dc6116` and `0x63dc5ff8` as known-good
small stubs.

**Falsification.** If the false-anchor rate in step 1 is high (say >10%), then Wave 18's
image-wide sweep inherits noise and §6.6(b)'s "4 accesses" count needs restating. Say so plainly;
it would not overturn the `0`-vs-`4` asymmetry but it would change the number.

**Deliverable.** A table of waves 1–5 negatives: survives / refuted / unvalidated, with
addresses for every refutation, plus the size-4 soundness measurement.

---

### Q2 — Finish P2: claim-by-claim reconciliation of waves 10–15

**Goal.** Wave 16 rebuilt the maps but the reconciliation was never written. Know which
conclusions from waves 10–15 survive the new `functions.json`.

**Method.** For every offset-level claim in `FINDINGS.md` waves 10–15, state: unchanged /
strengthened / weakened / refuted, with the measurement. Re-run the §6.2 numbers. Give `picmap.py`
a gate-enumerating selftest (§5.5) before relying on any `picmap` negative here.

**Positive controls.** All 15 `picxref` gates; the `0x645ff774` map must still contain the
`+0x110` write at `0x63be4046` and the read at `0x63be61ce`; confirm cap-insensitivity at
`--cap 0x10000`.

**Falsification.** If `+0x110` acquires a reader that is **not** a checker, **Verdict B falls** —
report that immediately and loudly; it is one of the project's two original research questions.

**Deliverable.** A `FINDINGS.md` reconciliation table.

---

### Q3 — Independent derivation of Wave 16's map counts (**ideally not you**)

Two Wave 16 figures have only ever been produced by one agent: the `picmap`/`picxref` rebuild
counts marked `[AG]` in §6, and the Wave 16 map numbers that `FINDINGS.md` labels
"Antigravity, not re-derived". The project's rule (R1, R8) applies evenly to everyone, and
self-auditing is the weakest form of confirmation.

**Preferred:** hand this to a third agent, or to the Claude line, with the raw artifacts.
**If it must be you:** re-derive by a *different method* than the one that produced them, state
both numbers, and explain any delta. Do not re-run the same script and report agreement — that
tests nothing.

**Deliverable.** Either independent confirmation with the method named, or a delta with an
explanation.

---

### Q4 — The codec path's live configuration

**Goal.** Two loose ends from waves 17–18 that bear on whether the YC path is reachable from a
command.

**Method.**
1. Which of `0x63c491c8`'s four callers actually runs, and what pin index is used? `0x63c491c8`
   passes `this+0x74` (exactly the codec record base) to `0x63c22f82` and stores the boolean
   return into gate byte `this+0x70`. Note that only 13 calls image-wide copy or fill exactly
   `0xd0` bytes, three of them write `this+0x70`, and **all three are zeroing** (`0x63c48ff6`,
   `0x63c4905c`, ctor `0x63c49aa6`) — nothing bulk-populates the record.
2. `0x63d8cdb8` copies 0x3c bytes out of `r0+0x14`; `0x63d8cd96` is the mirror copying in. Tie
   these to the SSYC payload if you can.

**Positive control.** `recscan copies 0x3c` must find both of those before you claim the set is
complete.

**Deliverable.** Either a reachable configuration path from a command ID to the YC record, or a
statement that the record is only ever populated by the VDF handlers of §6.5.

---

### Q5 — Name the `LC::SCAN_TIMEOUT` flag and reason `0xa`

**Goal.** Close wave 6's open question (b). The addresses, writers and readers are all in §6.1;
what is missing is semantics.

**Method.** Work the four readers of `0x6467d378` (`0x638204ec`, `0x638204f8`, `0x63820510`,
`0x6382057c`) and the two of `0x64213638` (`0x637ecb94`, `0x637ee078`) for behaviour. None of the
six carries a name or string, so this needs call-graph context: who calls the readers, and what
observable differs between `flag=0` and `flag=1` commands. Cross-check against the flag
distribution in the 322-record table.

**Deliverable.** A name and a behavioural description, or an honest "readers found, semantics
not recoverable statically" with the reasons stated per R11.

---

### Q6 — Housekeeping

- **Retire `ptrtrack.py`** (§5.7) and its 66.8 MB cache to `attic/`, or delete. Three waves have
  re-learned that it fails its own gate.
- `picmap.py` needs a gate-enumerating selftest (§5.5). Small, and it unblocks trusting Q1/Q2
  negatives.
- The 15 entries over 8,192 bytes in `functions.json` (max 20,712) are worth eyeballing — the old
  map's equivalents were garbage, these may be legitimate large functions, but nobody has looked.

---

## 8. Error log — do not repeat these

Entries 1–13 are from earlier waves. 14–19 are new since the last revision of this file.

1. **Directional reasoning instead of testing** (wave 14). Fixed a fabrication bug, argued it
   "could only add, never hide", shipped the opposite bug. See R2.
2. **Whole-image linear sweep** reported 1 literal target in a 12 MB image because
   `md.disasm(img, BASE)` truncates at the first data byte. Led to "zero `movt` instructions in
   this firmware"; there are 1,612.
3. **"Complete candidate set" from a partial tool.** Claimed `litmap`'s 132 flash-VA literals were
   complete; `litmap` is blind to `MOVW`/`MOVT`, which this image uses.
4. **Hand arithmetic blamed on the tool.** Predicted `0x64609774`; correct is `0x645FF774`.
5. **Site addresses written as function addresses** in control specs (R3) — two false control
   FAILs, one wasted wave.
6. **Iterating `functions.json` to find leaf functions.** Returned zero getters including one
   that had just been named. (Fixed in wave 16; all 1,611 are now present.)
7. **A 59,615-function decode before any analysis** hung wave 7 for hours. Decode only your
   targets.
8. **`Get-Process python* | Stop-Process -Force`** killed the operator's tooling. Never again.
9. **Committed a generated 3,542-line firmware-derived map.** Had to be `git rm --cached`'d.
10. **Trusting `run_wave.ps1`'s exit code.** It reported 0 if Codex ran, regardless of output.
11. **Unexamined caps.** `min(size, 8192)` silently bounded every `picxref` result for three
    waves. Now a `--cap` flag.
12. **PowerShell quoting.** `python -c` with a here-string mangles quotes — write a `.py` file to
    the scratchpad and pass its path. `git commit -m @'…'@` *does* work, but only with no inner
    double quotes; otherwise use `-F` with a message file. A `.Replace()` on file text fails
    silently on CRLF mismatch — use a real editing tool.
13. **`$env:` vars set at user level are not inherited** by a shell whose parent predates them.
    Read with `[Environment]::GetEnvironmentVariable(name,"User")`.
14. **A zero from a tool that cannot represent the base class** (wave 18). `recscan pair`
    returned nothing for `+0x2f` writers on SSYC payloads because the tool had no symbolic root
    for a base arriving as a **return value** — and `changeSSYCData`, a writer of the very field
    under investigation, was invisible. Adding `ret(0x…)` roots exposed four accesses. This is R2
    in a third costume: the tool had a *passing positive control on a different channel*. See R10.
15. **A sentinel reused for two meanings** (wave 17). Field loads carried `root=None`, which also
    meant "resolved absolute", so every value loaded from memory was treated as a resolved base.
    `stores --off 0x18` returned 1,819 noise rows; with `root="MEM"` it returns 104.
16. **Intra-function `b.w` counted as a call** (wave 17). `recscan` reported 9 row-pointer escapes,
    7 of which were jumps over inline literal pools inside the same function. Bound call detection
    by the owning function's extent. The same artefact inflates an unfiltered argument-thunk scan
    from 312 to 3,241 (§3.3).
17. **Naming a function from its call signature** (wave 18). `0x63c0cddc(addr, 0x10, 2)` was
    called an "alignment helper" on the strength of the `0x10`. It is a vtable dispatcher. See R12.
18. **Recording a question as undecidable** (wave 2.5). "Alias versus distinct cannot be decided
    statically" stood for sixteen waves and was wrong; the answer was in the descriptor, not the
    pointer. See R11.
19. **A metric that silently changed meaning** (wave 16→18). "`+2` duplicate pairs" went 837→0 as
    a P1 control, but reads **1,347** on the rebuilt map because legitimate 2-byte leaf stubs now
    appear. Genuine overlaps are 0. See R13.
20. **Reading `.bss` bytes as evidence.** `0x64356e58` is inside the 6.6 MB zero run
    `0x64046115..0x64696c80`. "The table is zero in the file image" was stated for waves as though
    it meant something. It means nothing. Re-measured today, the run is exactly
    `0x64046115..0x64696c80` (6,622,059 bytes) and **every** one of `0x64356e58`, `0x6467d378`,
    `0x64213638`, `0x640e0998` and `0x645ff774` lies inside it. If a data address in this project
    matters, it is almost certainly `.bss`. Check before quoting its bytes.
21. **A figure carried between handoff revisions without re-derivation** (found while writing this
    revision). The previous revision stated `0x640e0998` had "421 accesses". On the rebuilt map it
    is **756**. The *conclusion* that drew on it — no access at `+0x110` — survived, but only
    because it was re-tested; the number itself had been stale since wave 16 and was being
    presented as current. **Re-derive every quantity you copy forward, or mark it as not
    re-derived.** §6 marks the ones I could not with `[AG]`.

---

## 9. How to report

Match the existing `FINDINGS.md` conventions:

- Append a new `## Wave N — …` section; do not rewrite history.
- Mark retractions **in place** at the head of the superseded section with a blockquote, *and*
  explain them in the new section. There are five such markers now — follow the pattern, and note
  that two of them (Wave 2.5's T2, Wave 16's alias note) point *forward* to where the question
  was answered. Do that: a reader arriving at the old claim must be able to find the resolution.
- Label every claim with how it was established: bytes re-derived here / tool output with a
  passing selftest / taken from another agent unverified. The third category must be explicit —
  §6 marks these `[AG]`.
- State negatives as "unvalidated" unless a positive control passed **on the same addressing
  channel** in the same run (R10).
- End each wave with an "Open after Wave N" table, and add a line to the previous wave's table
  pointing at it. The current list is **"Open after Wave 18"** at the end of `FINDINGS.md`.
- Commit locally, never push. Do not commit generated maps. If you refute something load-bearing,
  say so in the commit subject — `Wave 15: independent audit refutes wave 14's directional
  argument` is the register to write in.

**Highest-value single outcome from this pathway: Q1.** The 10-bit question is as answered as
this image allows (§6.6) and Verdict B is settled (§6.2) — the project's two original research
questions are both as far along as static analysis takes them. What is left unguarded is the
inherited corpus: five confirmed false negatives from waves 1–5 and an unknown number more, all
still being cited. Establishing that blast radius is now worth more than any new question.
