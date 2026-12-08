# 11 — Deep-analysis findings: the encoder/YC shard (waves 17–24)

_As of 2026-12-03._

[10](10-deep-analysis-a7iii.md) set out the systematic plan and the coverage scorecard. This doc
records what the effort has actually **found** so far, in the shard it went deepest on: the
stillvideo/encoder path (shard 2D) and its YC interface into the ISP (2C).

Tagging is the repo convention — **[verified]** read out of the public 4.04 `av-cam.bin` at flat
base `0x635C6000`, **[decomp]** interpretation on top of the bytes, **[hypothesis]** not confirmed
either way. Nothing here reproduces Sony firmware: addresses, offsets, field values and
instruction mnemonics only, no image bytes.

One addition to the legend, because this shard produced several results that *look* like findings
and are not: a **[controlled]** mark means a zero/negative result whose scanner was first shown to
find a known-present positive on the same mechanism. An uncontrolled zero is written here as
"unvalidated", never as "none found". §6 explains why that distinction cost several waves to learn.

> **Scope honesty.** None of this is a hardware-validated behavioural claim. It is static analysis
> of one firmware image. Where it touches a question [02](02-ten-bit.md) or [06](06-real-10bit.md)
> already settled, §5 says explicitly whether it changes that verdict. It mostly does not.

---

## 1. How this image addresses data — five channels

The single most reusable result, and the one that invalidated the most earlier work. A pointer to
a data structure in this image is formed in one of **five** ways, and a scanner that models only
some of them returns confident zeros on structures that are plainly in use.

| # | Channel | Shape | Note |
|---|---|---|---|
| 1 | Inline PIC | `ldr rD,[pc,#a]` then `add rD,pc` | target = literal + add-site + 4. **`LDR` aligns PC down to 4; `ADD` does not** — the commonest off-by-two source |
| 2 | `MOVW`/`MOVT` | absolute halves into one register | invisible to any PIC-based scan |
| 3 | Thunks | `ldr r0,[pc]; add r0,pc; bx lr` (getter) or ending `b.w` (argument thunk) | 1,611 getters; 312 real argument thunks of 3,241 raw candidates |
| 4 | Accessor returns | base is a **runtime** return value, e.g. `0x63ca6390(acc,idx) -> [acc+4] + entry[idx].payload_off` | no PIC formation, no thunk, no constant anywhere |
| 5 | **GOT-indirect slot loads** | `ldr rB,[pc]; ldr rO,[pc]; add rB,pc; ldr rT,[rB,rO]` | **[verified]** GOT base `0x647538b4`. **33,358 slot loads, 29,540 through the GOT** |

Channel 5 is the nasty one: the instruction that does the work carries **no target address at
all** — the address is `base + displacement`, and the displacement arrives in a register from a
literal pool. Any tool that resolves *targets* sees the base and misses the slot. Register-offset
form is required rather than cosmetic, because Thumb-2 `ldr.w rT,[rN,#imm12]` caps at 4095 and the
slots in use run past that (`0x7628`).

**Consequence for anyone reading older notes, here or anywhere:** a "no code references X"
statement made before channel 5 was modelled was made with roughly thirty thousand pointer loads
invisible. Treat such negatives as unvalidated until re-run.

---

## 2. The 10-bit YC field — named, and its writer is absent from the image

The most directly relevant result to [02](02-ten-bit.md) / [06](06-real-10bit.md).

- **[verified]** The codec's YC descriptor record (`McAvcYcData`, `0x3c` bytes) carries a bit-depth
  byte at **`+0x36`**.
- **[verified]** Its name is not a guess. The image's external `.dynsym` carries
  **`SetData_YcBitDepth`** at `0x235f3`, whose body is a single `strb.w r1,[r0,#0x4a]`.
- **[verified]** **That setter was never linked into `av-cam.bin`.** The setter block present in
  the image runs `+0x42..+0x48` and then ends — `+0x4a` is not written by it.
- **[controlled]** Sixteen waves of scans found no writer for `+0x36` because **there is none in
  this binary**, not because the scans were weak. The scanners were re-run at raised limits with
  same-channel positive controls; a neighbouring-field control (`+0x2f`, 4 accesses) passes in the
  same sweep where `+0x36` returns 0.

Read plainly: the field that would carry YC bit depth into the codec exists and is addressable,
and the code that would set it is **not in this image**. That is consistent with
[06](06-real-10bit.md)'s verdict (8-bit source, architectural) and adds a mechanism for it, rather
than overturning it.

---

## 3. `fileformat` → `stream_type`: the mapping, fully decoded

**[verified]** A `tbb` jump table converts the `fileformat` byte into the encoder's internal
`stream_type`:

```
subs r1,#1
cmp  r1,#0x30
bhi  0x63689508          ; reject
tbb  [pc,r1]             ; table base 0x63689430
```

Accepted `fileformat` set: `{1,2,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18}`. Key rows:

| `fileformat` | `stream_type` | What |
|---|---|---|
| 5 | 4 | `XAVCS_MP4` — **the active path** |
| 6 | 5 | `XAVC_MXF_L` — 10-bit 4:2:2 |
| 15 | 14 | `HEVC_MP4` |

**[verified]** The provenance chain that carries `fileformat` from a message into that table was
traced end to end, by tool and confirmed by hand:

```
sfmc_enc_timing_setup  0x636b12e4     sb = r1 (arg2); fileformat = *(sb+0x14)
   | 0x636b175c  mov r1, sb
   v 0x63c641da    r5 = r1
   | 0x63c641fc  bl 0x63c4724c  (r1 = r5)
   v 0x63c4724c    r1 untouched; copies [r1+0x14] -> [r0+0x67f8]
   | 0x63c4726a  bl 0x6368b7f4
   v 0x6368b7f4    r7 = r1; r5 = [r1+4]  (0x68-byte block, memcpy to this+0x360)
   | 0x6368b8ae  ldrb r1,[r7,#0x14]      <-- the fileformat argument
   v 0x63689420    tbb -> stream_type
```

**[verified]** `0x636b1436` is an *interior label* of `0x636b12e4`, not a function of its own. It
switches on `[sb,#0x14]` with an explicit `cmp r7,#5` and `cmp r7,#6` — so the code distinguishes
the active format from the 10-bit-capable one deliberately, at a named site.

---

## 4. Is `st=5` reachable? Undetermined — and stated in both directions

**[controlled]** **No static gate in this image excludes `stream_type = 5`.**

- The mapper admits `fileformat = 6` and it sits adjacent to the active `fileformat = 5`.
- `0x636b1436` compares against 6 explicitly rather than folding it into a default.
- The channel-creation table has **29 `st=5` rows** (3840×2160 at rows 37–42; 1920×1080/540 and
  1280×720 at rows 43–65), and AVC ROM Table 1 at `0x63e34054` carries the same 29, of which **23
  have `BitDepth = 1`**. These are the same rows [02](02-ten-bit.md) and
  [03](03-address-map.md) already identify.

**And equally: it is not demonstrated.** No producer that sets `fileformat = 6` was found. The
honest verdict is *not excluded, not shown* — see §5 before reading anything else into it.

---

## 5. What this does and does not change about the 10-bit verdict

Stated flatly, because this is the easiest place in the whole record to overclaim:

- **It does not overturn [06](06-real-10bit.md).** That verdict is about the **source** being
  8-bit and the sizer being architectural. Nothing in waves 17–24 touches the sizer or the source.
- **It does narrow where the wall is.** The encoder's *configuration space* is not the blocker:
  the format mapper accepts the 10-bit format, and 29 table rows for it exist with `BitDepth = 1`.
- **It adds a concrete mechanism on the YC side** (§2): the bit-depth field is addressable and its
  setter is absent from the binary.
- **A tempting non-finding, recorded so nobody re-publishes it.** One sweep returned "0 sites
  anywhere in the image store `fileformat = 6`". That sentence is true and worthless: the same
  sweep's positive control (value 5, which the camera demonstrably records) also returned 0,
  because the subcommand only reports resolved-address destinations and the message is a
  heap/stack object. 524 of 800 stores to that offset carry a non-constant value — the field is
  **copied**, not assigned a literal.

---

## 6. The encoder timing object: installed through the GOT, identified by ABI

This is where channel 5 paid off, and it is a worked example of the method.

**[verified]** The `sfmc_enc_timing` vtable `0x646a8648` has **0** channel-1 (PIC) references,
while 386 comparable vtable-shaped targets have them. Its stored-word and `MOVW`/`MOVT` counts are
also 0 — and those zeros are **explicitly discounted**, because a control vtable that *does* have
3 PIC references (`0x646e231c`) likewise has 0 of both. Those channels are simply not how vtables
are referenced in this image, so a zero there carries no information.

**[verified]** It is installed by a channel-5 load. The constructor at `0x63651850`:

```
0x6365185c  ldr   r5,[pc,#0x184]
0x6365186a  ldr   r3,[pc,#0x17c]
0x6365186c  add   r5,pc              ; -> GOT 0x647538b4
0x63651874  ldr   r3,[r5,r3]         ; *(GOT+0x7628) = 0x646a8640
0x6365187c  adds  r3,#8              ; = 0x646a8648, the vtable
0x6365187e  stm.w r4,{r3,r6,r7,r8}   ; [this+0]=vtable, +4,+8,+0xc = args 1..3
```

**[verified]** A vtable installed this way has exactly **two** GOT-slot loaders: the class's slot-0
destructor entry and its constructor. Reproduced on a second, independent vtable (the containing
class's, at `GOT+0x556c`), so it is a usable idiom rather than one table's accident.

**[verified]** Object layout: `sfmc_enc_timing` is a **sub-object at `composite + 0x6b0`**. Every
instruction between the `add.w r3,r4,#0x6b0` / `mov r0,r3` pair and the `bl` was disassembled to
confirm `r0` survives, rather than assumed. Constructor chain:
`0x63651ca0 -> 0x63651b58 -> 0x636519ec -> 0x63651850`.

**[verified]** Class identity, established from ABI layout rather than from a mangled-name hint:

| Slot | Target | Direct callers |
|---|---|---|
| 0 | `0x636515a0` | 2 (`0x63651694`, `0x63c237c4`) |
| 1 | `0x63c237c4` | 0 — carries the symbol **`sfmc_enc_timing_dtor`** |
| 2 | `0x636b12e4` | **0** — `sfmc_enc_timing_setup` |
| 3 | `0x636af7d0` | 0 — left unnamed, no symbol, not disassembled |

Slots 0 and 1 are the Itanium C++ ABI complete-object / deleting destructor pair, and slot 1 is
symbol-named. That confirms `0x646a8648` is a genuine vtable for that class **without relying on
the `class_hints` string**, and places `sfmc_enc_timing_setup` as its first declared virtual.

**The open link.** `0x636b12e4` has **0 direct callers**, so virtual dispatch through slot 2 is the
only route into it and no call-graph walk can reach the producer that writes `msg+0x14`. The
object address, its vtable, the slot index and the enclosing class are all now known; what is
missing is the dispatch site.

---

## 7. Other closures worth recording

- **[controlled]** The codec's `P+0x7c` record and the `.bss` array at `0x64356e58` are **not
  aliases**. Same `McAvcYcData` type, different instances: `P+0x7c` is SSYC sub-structure id 0 in a
  runtime buffer whose base a memory-manager vtable returns, while `0x64356e58` is a link-time
  `.bss` array belonging to `SyncYCOut.cpp`. No `SSYC` blob exists anywhere in the image — all 14
  candidate occurrences were tested and rejected.
- **[verified]** Image layout cross-check: Thumb `.text` `0x635C6000..0x63DCE15C`; a verified
  `.bss` zero run `0x64046115..0x64696c80` (6,622,059 bytes); an ARM32 block
  `0x64696c00..0x6469bc00`.
- **[verified]** `0x63c0cddc` is **not** an alignment helper, despite a `(addr, 0x10, 2)` call
  signature that reads exactly like one. It is a two-key dispatcher that tail-calls the memory
  manager's vtable. See R12.

---

## 8. Methodology rules — the transferable part

These were each earned by a wave that went wrong. They apply to any scanner written against this
image, in any tool.

| Rule | |
|---|---|
| **R1** | Every scanner needs a positive control. A zero without a passing control is an *unvalidated run*, not a finding — say "unvalidated", not "none found". |
| **R2** | Never substitute directional reasoning for a test. |
| **R3** | A control names a **function/site pair**, not an address. Check containment: an address inside a known function is not a function. |
| **R5** | Re-check every negative at raised limits before believing it. |
| **R6** | Anchored disassembly only — decode from recorded function starts, stop at recorded extents. |
| **R7** | Validate an encoder against real bytes from the image before trusting any zero it produces. |
| **R8** | Retract **in place**. A withdrawn claim gets a marker where it was made, not only a note in a later section. |
| **R10** | The control must be on the **same addressing channel** as the thing sought (see §1). |
| **R11** | "Cannot be determined statically" is itself a claim, and needs the same evidence. |
| **R12** | Don't name a function from its call signature. `(addr, 0x10, 2)` is not an aligner (§7). |
| **R13** | Re-validate a metric after changing what it measures. A control that reads 837→1,347 looks like a regression and was not one. |
| **R14** | A control must be able to **fail**, for the reason you care about. "Some function has this field shape" was satisfied by two unrelated structures sharing an offset number — decoration, not a control. |
| **R15** | A control must be able to **succeed**. State concretely what a pass looks like before reading a zero. |

R15 is the newest and cost the most: a vtable-dispatch scanner was discarded because it found 0
dispatches of a slot "known to have callers" — but those callers reach that slot by **direct
`bl`**, never by dispatch. The control tested for something the binary does not contain, so its
failure carried no information, and a possibly-working scanner was thrown away on it.

---

## 9. Still open

| Item | State |
|---|---|
| Producer that writes `fileformat` into `msg+0x14` | **open**, reduced to one question: who dispatches slot 2 of `0x646a8648` on `composite+0x6b0` (§6) |
| Is `st=5` reachable on the A7 III? | **undetermined** — not excluded by any static gate, not demonstrated (§4) |
| Allocation site of the composite | open — above `0x63651ca0`, not traced |
| Slot 3 `0x636af7d0` | open — unnamed by design (R12) |
| Pre-channel-5 "0 references" negatives, here and in older docs | **re-examine before reuse** (§1) |
| Everything outside this shard | as [10](10-deep-analysis-a7iii.md) has it — boot/ORIL, MMIO carve, IMX410 sensor, mode sequencer all still unmapped |

---

## 10. Where the full record lives, and why the tools are not in this repo

The wave-by-wave record — every scan, every control, every retraction, with the figures — is
`research/deep_analysis/FINDINGS.md` in the companion working repo
(`slicey64/a7iii-deep-analysis`), together with the scanner sources and the agent handoffs.

The scanners are deliberately **not** copied here. They are anchored tools: they decode from a
recorded function table (`functions.json`) and the channel-5 resolver imports the channel-1
resolver's verified primitives. `functions.json` and the other generated maps are firmware-derived
and `.gitignore`d by policy, so a copied scanner could not run in this repo — it would be dead
code that reads as available. §1 and §6 specify the channel-5 pattern precisely enough to
reimplement it against any function table.

If a scanner is ever brought over, bring its selftest with it: the channel-5 resolver's six gates
include a hand-disassembled control site and an invented-slot negative, and per R1 the gates are
the only reason to trust anything it prints.

---

_Companion working repo: `slicey64/a7iii-deep-analysis`, branch `deep-analysis`._
