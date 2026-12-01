# DEEPSEEK FINDINGS — A7III (ILCE-7M3 fw 4.04) uncompressed-1080p / AIC trace

**Author:** reviewing agent (DeepSeek) · **Date:** 2026-12-01
**Deliverable for:** the architect session that wrote `HANDOFF.md`
**Basis:** `av-cam.bin` (base `0x635C6000`), Ghidra 12.2 project at `re/ghidra_proj/avcam`
(ARM:LE:32:v7), capstone 5.0.7 for spot disassembly, live dumps in
`a7iii testing/windows/camera_private/`, and the second analyst's `REPLY_evidence_2026-12-01.zip`.

Everything below is against the **static image** unless marked "live". Where I could not
prove something I say so explicitly.

---

## 0. VERDICT ON HANDOFF §3 (the "Spica drives the encoder AIC units" hypothesis)

**BROKEN — the Spica/`FUN_63a42eb0` chain is a red herring.**

The Spica path is real (hd_comp0's observation that its `comp` is independent of
`yc_entry.comp` is correct), but it does **not** program the encoder-feeding AIC units.
The three units it programs are **`0x35`, `0x33`, `0x34`**, not `0x52–0x57 / 0x78–0x7D`.

Proof (three independent lines):

1. **Static literal stores.** `FUN_63a447c4` (called from `FUN_63a44f1c` ← `FUN_63a43334`,
   i.e. the control-block initialiser) writes exactly `0x35, 0x33, 0x34` into
   `apply+0x08/+0x0C/+0x10` (Ghidra):

   ```c
   void FUN_63a447c4(int *p) {      // p = apply+4
     *p = global+8;
     p[1] = 0x35;      // -> apply+0x08  == grp+0x04  (spica_program_pair unit A)
     p[2] = 0x33;      // -> apply+0x0C  == grp+0x08  (spica_program_pair unit B)
     p[3] = 0x34;      // -> apply+0x10  == grp+0x0C  (spica_comp_setup unit)
     p[4] = p[5] = 0; *(u8*)(p+6)=0; *(u8*)((int)p+0x19)=0; p[7]=p[8]=p[9]=0;
   }
   ```
   `FUN_63a44fc4(apply,…)` calls `FUN_63d7658a(apply+4,mode)` / `FUN_63d7670a(apply+4,comp)`,
   and those read `grp+4/+8/+0xC` = `apply+8/0xC/0x10` = `0x35/0x33/0x34`.

2. **Live port records** (second analyst, `PORT_DUMP_20261201T055150Z_dump.decoded.txt`):
   ```
   unit 0x33 sub 0 mode=4 fmt=7 stride=0   u12=0     [AIC compressed]
   unit 0x34 sub 0 mode=4 fmt=7 stride=128 u12=4095  [AIC compressed]   <-- 0x80 / 0xfff
   unit 0x35 sub 0 mode=4 fmt=7 stride=0   u12=0     [AIC compressed]
   ```
   `stride=0x80, u12=0xFFF` on 0x34 is **exactly** the `comp!=0` payload of
   `FUN_63d766b0` (`local_14=0x80, local_16=0xFFF, mode 4, fmt 7`), and the other two are
   exactly `FUN_63d7670a`'s `{4,7,1}`. This is a live fingerprint of the Spica path firing on
   0x33/0x34/0x35 during ordinary camera operation.

3. **The encoder-feeding units are different.** `FUN_637760ec` maps AIC ports to
   `0x52/0x53/0x54/0x78/0x79/0x7A` (param_3==0) or
   `0x55/0x56/0x57/0x7B/0x7C/0x7D` (param_3==1). The live dump shows these units separately,
   with mode 7/4 — never touched by Spica.

Consequences:

- **The candidate NOPs in HANDOFF §5/task 3 must NOT be applied.**
  - `0x63d7672A: 0d b9 → 00 bf` and `0x63d766C6: 3d b9 → 00 bf` would force
    `local_1c=6` unconditionally in `FUN_63d7670a`/`FUN_63d766b0`, i.e. force units
    **0x35/0x33/0x34** to uncompressed at all times. Those units are **not** the encoder
    input path, so this cannot fix the picture; and it changes whatever those engines do
    (they run with mode 4 today — see live dump), so it is a real regression risk.
- Therefore the encoder-input units are still being left compressed by something hd_comp0
  does not patch. That "something" is the subject of §3 below and is a **much stronger
  lead than Spica**.

**Task 2 answer in one line:** the Spica units are `0x35,0x33,0x34` (initialised at
`0x63a447c4`); they are **not** `0x52–0x57/0x78–0x7D`.

---

## 1. TASK 1 — where `mode_desc+0x08` (the Spica comp) is written

### 1.1 The descriptor and its fields

`FUN_63a43588(object, desc)` uses:

```c
mode = *(u32*)(desc + 4);     // "mode"  (spica mode selector: 0/1/2/3 used)
comp = *(u32*)(desc + 8);     // "comp"  (0 => units get mode 6, else 4)
… FUN_63a44fc4(object+0x3C, mode, comp);
```

and `FUN_63a44fc4(apply, mode, comp)` (Ghidra, verified) does:

```c
*(u32*)(apply+0x3C) = mode;
… FUN_63d6d0b6(*(u32*)(apply+0x38), &{mode-class});
FUN_63d7658a(apply+4, mode);   // programs units 0x35,0x33,0x34 with mode/format {4,7,1} or {…}
FUN_63d7670a(apply+4, comp);   // stores comp at grp+0x10 and writes cfg {4,7,1}/{6,7,1}
```

`desc` is a **7-word (28-byte) message**, `desc[0]` = Spica object key
(passed to `FUN_63a44df8` → `FUN_63a44d48`), `desc[1]` = mode, `desc[2]` = comp,
`desc[3..6]` are copied into the control block.

### 1.2 Every writer of the descriptor (all four callers of `FUN_63a42eb0`)

`FUN_63a42eb0` has exactly four call sites (Ghidra + BL scan):

| Caller | Descriptor source | `comp` (`desc+8`) |
|---|---|---|
| `FUN_63930bc4` @ `0x63931584` (case 0x10/0x11) | **literal stack copy** at `sp+0x45C` | **hard-coded `1`** |
| `FUN_63a43ffc` (SpicaControl op wrapper) @ `0x63a44034` | built at `sp+4` from `*(u32*)src[1..3]` | first word of 16-byte struct at `*src[2]` |
| `FUN_63a44080` (2nd wrapper) @ `0x63a440B8` | same pattern, different op | same pattern |
| `FUN_63c8c6de` @ `0x63c8c6ea` ← `FUN_63c8c724` ← `FUN_63c8131c` | caller-supplied 28-byte struct | `struct+8` (from its caller) |

Disassembly of the `FUN_63930bc4` site (the only one the movie path uses):

```
63931554: 34 21        movs r1,#0x34
63931556: 0d f5 8a 60  add.w r0,sp,#0x450
6393155a: 03 23        movs r3,#3
6393155c: 0c 30        adds r0,#0xc          ; desc = sp+0x45C
6393155e: 01 fb 06 71  mla  r1,r1,r6,r7      ; out = chan[0x34*idx]+0x0C
63931562: cd f8 60 34  str.w r3,[sp,#0x460] ; desc[1] = 3   (mode)
63931566: 00 25        movs r5,#0
63931568: 02 3b        subs r3,#2           ; r3 = 1
6393156a: cd f8 5c 54  str.w r5,[sp,#0x45C] ; desc[0] = 0   (object key 0)
6393156e: 0c 31        adds r1,#0xc
63931570: cd f8 64 34  str.w r3,[sp,#0x464] ; desc[2] = 1   (COMP, hard-coded)
63931574..: desc[3..6] = 1
63931584:              bl FUN_63a42eb0
```

The two `FUN_63a43xxx` wrappers build the descriptor dynamically:

```
63944006: ldr r0,[r1,#4] ; bl FUN_63d76538 ; str r0,[sp,#4]    ; desc[0] = *(u32*)src[1]
6394400e: ldr r0,[r4,#8] ; bl FUN_63d76538 ; str r0,[sp,#8]    ; desc[1] = *(u32*)src[2]  (mode)
63944016: ldr r0,[r4,#0xc];bl FUN_63d76538 ; str r0,[sp,#0xc]  ; desc[2] = *(u32*)src[3]  (comp)
```

`FUN_63d76538` is `memcpy(&tmp, ptr, 0x10); return tmp;` (dereferences a pointer and
returns the **first word of a 16-byte struct**).

### 1.3 Answer to "does it mirror `yc_mode_table`?"

**No.** No path in this chain loads the `yc_mode_table` comp byte (`0x6433A3B0` et al.) or
`mov_mode_info` (`0x64356F70`). The comp is either a literal `1`, the first word of a
16-byte SpicaControl operation record, or a field of a caller struct that is not the YC
entry. The HANDOFF's statement that `mode_desc+0x08` is "separate from `yc_entry.comp`" is
**correct** — hd_comp0cannot reach it. That half of the hypothesis was right.

But because the Spica units are `0x35/0x33/0x34` (not the encoder units), this separation is
**irrelevant to the picture**. Task 4's dump check (§4) also shows no
`mov_mode_info` change.

---

## 2. TASK 2 — resolving the `spica_group` unit ids (`grp+4/+8/+0xC`)

**Resolved: `0x35`, `0x33`, `0x34` (in that order).** Not the encoder units.

### 2.1 The object chain (Ghidra, verified)

- `FUN_63a44cc4()` returns the manager address (`0x64391090`, statically allocated in .bss).
- `FUN_63a44df8(manager, desc[0], &key)` picks/creates a pool object; object stride `0xB4`,
  key at `object+4`, state at `object+8`.
- `FUN_63a44d48(manager, key)` matches `object+4 == key`, sets state, and **returns
  `object+0xC`** (the control block).
- `FUN_63a42eb0` passes that control block to `FUN_63a43588`.
- `FUN_63a43588` calls `FUN_63a44fc4(control+0x3C, mode, comp)`.
- `FUN_63a44fc4` calls `FUN_63d7658a(control+0x40, mode)` and `FUN_63d7670a(control+0x40, comp)`.
  So `grp = control+0x40`, units at `control+0x44/+0x48/+0x4C`.
- The control block is initialised by `FUN_63a43334(control)`:
  `FUN_63a44f1c(control+0x3C)` → `FUN_63a447c4(control+0x40)` (the function in §0).

### 2.2 The resulting struct

`spica_group_t` (corrected; `grp = control+0x40`, i.e. the handoff's `grp`):

| offset | field | init value |
|---|---|---|
| `+0x00` (`grp+4` = control+0x44) | unit id A | `0x35` |
| `+0x04` (`grp+8` = control+0x48) | unit id B | `0x33` |
| `+0x08` (`grp+0xC` = control+0x4C) | unit id C | `0x34` |
| `+0x14` | cached mode | `FUN_63d7658a` writes it |
| `+0x18` | write-in-progress flag | 0 |

### 2.3 What those units are

They are **not** in `0x52–0x57 / 0x78–0x7D`. Live, 0x33/0x34/0x35 run at mode 4 (AIC
compressed), fmt 7 — see the probe in §0. They belong to the same broad AIC port space but
are a different sub-engine (the second analyst's "SA/ZMA" set starts at `0x5E`; I did not
attempt to name 0x33–0x35 beyond "Spica's three ports"). The important, proven fact is only
that **they are not the units the encoder input uses**, which is all task 2 needs.

### 2.4 Method note

`FUN_637760ec` (AIC dispatcher) is the only function that maps AIC *port indices* to
`0x52–0x57/0x78–0x7D`:
- `param_3 == 0` → `0x52,0x53,0x54` (low bank) and `0x78,0x79,0x7A` (high bank)
- `param_3 == 1` → `0x55,0x56,0x57` and `0x7B,0x7C,0x7D`

Its only callers are `FUN_63cc8d74`, `FUN_63cc8dcc` (fixed mode-6 channel-create cfgs) and
`FUN_63cc94f4` (SyncResMgr Get/Free wrapper). **No Spica function calls it**, which is the
structural reason the Spica hypothesis cannot be the answer.

---

## 3. TASK 3 — is there a mode-gated patch point? (and a better target)

### 3.1 Evaluating the handoff's candidate

As stated in §0: the NOPs at `0x63d7672A` / `0x63D766C6` are **not safe and not
effective**:
- not effective — they only change units `0x35/0x33/0x34`;
- not safe — `FUN_63d7670a`/`FUN_63d766b0` are reached from `FUN_63a44fc4`, which is used by
  every Spica user (stills, VFX, AIC setup). Forcing mode 6 unconditionally changes all of
  them, and the live state today is mode 4.

### 3.2 The real picture: who writes the encoder units?

Static enumeration of every `FUN_63cc94f4` call site (port-programming path) gives these
writers of `0x52–0x57/0x78–0x7D`:

| Writer | Function | cfg mode | When |
|---|---|---|---|
| Channel create | `FUN_63776a44` → `FUN_63cc8d74` (`FUN_63cc8d40` cfg) | **6** (uncompressed), fmt 6 | movie channel open |
| SyncResMgr Get ("AIC on") | `FUN_63930bc4` case 0x14/0x15, `0x639313CC..0x6393152C` | **2/4** stock, **6** after hd_comp0 | record start / mode change |
| SyncResMgr Free ("AIC off") | `FUN_6393018c` case 0x14/0x15, `0x63930412..0x63930588` | **7**, fmt 7, 0x80 | resource release |
| **Per-frame producer** | `FUN_63957D50` (called by `FUN_63941720`) | **4**, fmt 7, 0x80 | **every buffer/frame** |
| **Per-frame 2nd writer** | `FUN_63957FCC` (called by `FUN_63942428`/`FUN_63943864`) | **4**, fmt 7, 0x80 | per buffer/frame |

hd_comp0 patches the "Get" row (ports 0/4/9/0xD/0xA/0xB → 6). It **never touches the two
per-frame writers**, and it never touches the Free row.

This also explains a fact already in the handoff: `saic_fix` (corrected grant index, no
`err:0x04`) did successfully program those six ports to mode 6, and the picture was still
the same garbage. A one-shot mode-6 write from the Get path cannot survive if every buffer
re-stamps mode 4 through the two per-frame functions. Note also what the hd_comp0 `subs
#6` bug actually broke: the value `r3` after `subs` feeds `adds r3,#0x33; mla r3,r3,chan,base`,
i.e. it selects *which per-channel struct* (0x33 vs 0x34 index) supplies the SyncResMgr
handle. The "buffer-grant arg" reading of that bug is therefore imprecise — it changed the
acquired handle (hence `err:0x04`), not a cfg byte (`FUN_63cc94f4` never uses its 4th
argument).

Live evidence that the per-frame writers really run and are not dead code — on the **second
analyst's body** (same firmware), the in-session dump (`PORT_DUMP…055150Z`, shipped in
`REPLY_evidence_2026-12-01.zip`; our body has no recording/port snapshot) can be explained
**only** by (i) `FUN_63957D50` writing mode 4 to ports 0,1,3,4,0xA,0xB,0x10,0x11, then
(ii) `FUN_6393018c` case 0x14/0x15 writing mode 7 to ports 0,4,9,0xD,0xA,0xB on top:

| unit | expected after (i) | expected after (ii) | **observed live** |
|---|---|---|---|
| 0x52 | 4,4 | 7,7 (port 0) | **7,7** |
| 0x53 | 4,4 | 4,7 (port 9 = sub2 only) | **4,7** |
| 0x54 | 4,4 | 7,7 (ports 0xA,0xB) | **7,7** |
| 0x78 | 4,4 | 4,7 (port 0xD = sub2 only) | **4,7** |
| 0x79 | 4,4 | 7,7 (port 4) | **7,7** |
| 0x7A | 4,4 | untouched | **4,4** |

This is an exact match for the decompiled writers, so `FUN_63957D50`'s port calls
**succeed on at least one A7III 4.04 body** (ownership check passes), and the writers are
certainly live code. In stock, mode 4 is what the compressed producer needs, so it is
invisible. With hd_comp0 (`comp=0`, linear producer) the same per-frame mode-4 writes make
the AIC unit treat linear data as 64-byte AIC blocks — the 64-px-stripe family. (The same
snapshot also shows the body-to-body variable that matters: which of Get/Free/perp-frame
ran last per unit.)

Why the author's camera can differ: the per-frame write only happens if
`FUN_637760ec`'s ownership check (`FUN_637760d8(bank) == handle`) passes; the bank is
`bit31([ctx+0xD64])`. If on their body the Get-side handle owns the bank, the per-frame
writes are dropped and hd_comp0's mode-6 survives. Nowhere in the patch list is that
ownership/timing difference handled — so hd_comp0 is body-state dependent.

### 3.3 Proposed fix — comp-gated per-frame mode (two 34-byte patches)

Both per-frame functions build their cfg on the stack and pass the **same context pointer**
they already use for everything else (`param_1`). That context is the one whose `+0x140` is
the yc comp byte (read by `FUN_63941720` at `0x63941AC6`, and by the second analyst's
`ctx+0x140` audit). So the mode can simply be derived from comp:

```
mode = comp ? 4 : 6      (comp==0 -> 6 = uncompressed; comp!=0 -> 4 = stock)
```

This is **mode-gated by construction**: all non-hd_comp0 modes keep `comp=1` and therefore
keep writing mode 4 (bit-identical stock behaviour); only the three 1080p 50M rows hd_comp0
sets to `comp=0` write mode 6.

#### Patch A — `FUN_63957D50` (`0x63957D5C..0x63957D7D`)

Stock (34 bytes, VA `0x63957D5C`):
```
00 21 80 22 98 46 ad f8 60 21 04 23 d0 f8 64 0d 56 aa 56 93 03 33 59 91 5a 91 5b 91 ad f8 62 11 57 93
```
Patched (34 bytes):
```
00 21 5a 91 80 22 98 46 58 92 d4 f8 64 0d 07 23 57 93 94 f8 40 31 5b 00 5b 42 06 33 56 aa 56 93 00 bf
```
Disassembles as (capstone-verified):
```
movs r1,#0              ; port 0 / zero for later stores
str  r1,[sp,#0x168]     ; cfg[0x10] = flag = 0
movs r2,#0x80
mov  r8,r3              ; preserve incoming r3 (param_4)
str  r2,[sp,#0x160]     ; cfg[8..11] = 80 00 00 00  (stride 0x80, cfg[0xA]=0)
ldr.w r0,[r4,#0xd64]    ; handle
movs r3,#7
str  r3,[sp,#0x15c]     ; cfg[4] = fmt = 7
ldrb.w r3,[r4,#0x140]   ; comp
lsls r3,r3,#1           ; 0 or 2
rsbs r3,r3,#0           ; 0 or -2
adds r3,r3,#6           ; 6 (comp=0) / 4 (comp=1)
add  r2,sp,#0x158       ; &cfg for the call
str  r3,[sp,#0x158]     ; cfg[0] = mode
nop
```
Then the existing `bl FUN_63cc94f4` at `0x63957D7E` runs with the right r0/r1/r2.

#### Patch B — `FUN_63957FCC` (VA `0x63957FD8`, same length)

Stock (34 bytes):
```
07 21 80 22 1e 46 ad f8 d8 21 04 23 d0 f8 64 0d 74 aa 74 93 04 3b 75 91 77 93 78 93 79 93 ad f8 da 31
```
Patched (34 bytes):
```
07 21 75 91 80 22 1e 46 76 92 d4 f8 64 0d 74 aa 94 f8 40 31 5b 00 5b 42 06 33 74 93 00 23 78 93 00 bf
```
Disassembles as:
```
movs r1,#7              ; port for 1st call + fmt value
str  r1,[sp,#0x1d4]     ; cfg[4] = fmt = 7
movs r2,#0x80
mov  r6,r3
str  r2,[sp,#0x1d8]     ; cfg[8..11] = 80 00 00 00
ldr.w r0,[r4,#0xd64]
add  r2,sp,#0x1d0
ldrb.w r3,[r4,#0x140]   ; comp
lsls r3,r3,#1
rsbs r3,r3,#0
adds r3,r3,#6           ; 6 / 4
str  r3,[sp,#0x1d0]     ; cfg[0] = mode
movs r3,#0
str  r3,[sp,#0x1e0]     ; cfg[0x10] = flag = 0
nop
```

Both patches were assembled by hand and **re-disassembled with capstone**; lengths match
the stock ranges exactly, and the following `bl` is untouched. File offsets:
`0x391D5C` and `0x391FD8` (VA − `0x635C6000`).

Why it is safe to drop the original zero-stores at `cfg[0xC]`/`cfg[0x14]`: the hardware
writer is `FUN_639d92C8` (reached via `FUN_63d54140`→`FUN_63d5409C` case 0→`FUN_63d53F50`),
and it packs only `cfg[0]` (mode), `cfg[1]` (fmt), `cfg[2]` (bit30), `cfg[4]/cfg[5]`
(bits 28-29/31), `u16 cfg[6..7]` (u12), `u16 cfg[8..9]` (stride) plus the flag argument.
`cfg[0xC]`/`cfg[0x14]` only end up in the diagnostic shadow record
(`FUN_63d54140` stores them at record `+7`/`+8`), never in the register write. With the
patches the hardware cfg is `{mode, fmt=7, flag=0, stride=0x80, u12=0, f2=f4=f5=0}` —
identical to stock except the mode byte.

#### Why this should work where hd_comp0 doesn't

After hd_comp0, the Get path already writes mode 6 to the encoder units, but every buffer
`FUN_63957D50`/`FUN_63957FCC` re-write mode 4 because their cfg is a hard-coded constant.
These two patches make those per-frame writes follow the same `comp` that the producer and
the encoder's `InputFormat` already follow, so `mode 6` is no longer stomped. In stock
(`comp=1`) the emitted bytes/behaviour are identical to the original (`mode 4`), so normal
compressed recording is unchanged.

#### Residual risks / what I could NOT prove

- **No record-time port snapshot.** Our only port dumps are at arm or in a released state
  (USB is unavailable while recording), so "mode 4 is the last writer during recording"
  is inferred from (a) the exact live-state match in §3.2 and (b) the fact that these are
  the only per-frame writers. A record-time snapshot (or an on-camera test of these two
  patches) is the decisive experiment.
- **Free path.** `FUN_6393018c` case 0x14/0x15 still writes mode 7 on release. If that runs
  mid-recording it would override. It is a "SyncResMgr::Free" path and should not run while
  the movie pipeline owns the ports, but I cannot prove it from static alone.
- **comp is assumed ∈ {0,1}.** This holds for every yc row in our dumps and per the second
  analyst's audit; if a future patch writes comp=2/3 into `ctx+0x140`, `6-2·comp` yields
  2/0 rather than 4. If that is a concern, use the branch form
  `ldrb; cbz; movs #4; b; movs #6` (12 bytes) — it still fits patch A (34-byte window) but
  not patch B without reclaiming bytes elsewhere.
- **Spica's own units** remain mode 4; that is stock behaviour and is untouched.

---

## 4. TASK 4 — dump comparisons (stock vs patched), and what they prove

Dumps compared (both in `a7iii testing/windows/camera_private/`):
`M3K2_20261201T032546Z_dump` (stock) vs `M3K2_20261201T033931Z_dump` (hd_comp0 applied).

- `mem_yc_mode_table_0x6433a2ec.bin`: **6 bytes differ**, exactly hd_comp0's three rows:
  `0x6433A3AC 95→D9`, `0x6433A3B0 01→00`; `0x6433A3F4`, `0x6433A3F8`;
  `0x6433A418`, `0x6433A41C`. (Note: the table dump starts at the table header; the rows
  hd_comp0 patches are byte positions `+0xC0/+0xC4`, `+0x108/+0x10C`, `+0x12C/+0x130`.)
  The idB field sits **at `comp-4`** and comp is a 32-bit `0/1`; the 1080p rows read as
  `idA=0x297, flag=1, w=0x780, h=0x438, pad, idB, comp` starting at row base
  `0x6433A3A0 / 0x6433A3E8 / 0x6433A40C` (stride `0x24`). See §6 for the `types.h` note.
- `mem_mov_mode_info_0x64356F70.bin`: **byte-identical in all five dumps** (stock and
  patched). hd_comp0 does not touch it, and it is not the comp source.
- `mem_enc_state_yc`, `cam_core_state`, `sync_stamps`: differ, but these are time-varying
  session state, not attributable to the patch; I did not use them as evidence.
- Live port evidence for Spica: `unit 0x33/0x34/0x35 = mode 4 fmt 7` with `0x34` carrying
  `stride=0x80, u12=0xFFF` — the exact `FUN_63d766b0` payload (§0/§2).

**What the dumps confirm:** hd_comp0 changes the YC rows (comp=0) and nothing else in the
mode tables; the independent AIC-comp descriptor cannot be the thing it failed to reach —
the failure is in the *forward* AIC writers (§3), not in a hidden comp field.

---

## 5. Corrections / additions for the existing notes

### 5.1 Corrections

1. **HANDOFF §3 / re/HANDOFF.md "RESOLVED CHAIN":** the chain exists, but its last step
   (units = encoder units 0x52–0x57/0x78–0x7D) is wrong. Units are `0x35/0x33/0x34`.
   Mark the "leading root cause" as disproven.
2. **HANDOFF task 3 candidate NOPs:** reject (see §3.1).
3. **`types.h` `yc_entry_t`:** the field names/offsets do not match the live bytes. Observed
   1080p rows (row base `0x6433A3A0`, stride `0x24`):
   `u32 idA @0x00`, `u16 flagA @0x04`, `u16 w @0x06`, `u16 h @0x08`, `u16 pad @0x0A`,
   `u32 idB @0x0C`, `u32 comp @0x10` (0/1), rest zero. The current header has everything
   shifted +4 (`w0,h0 @0`, `idA @4`, … `comp @0x14`). hd_comp0's byte addresses are
   self-consistent either way; only the struct comments are wrong.
4. **`spica_group_t` comment** ("the three unit ids are encoder-path AIC HW units") is
   wrong — they are `0x35/0x33/0x34`.
5. **Symbols:** `0x63d54140` is not a "per-unit HW AIC config writer" in the sense of
   writing `0x52–0x57` only — it is the generic 16-byte port-record writer used by all AIC
   ports (including Spica's 0x33–0x35). Also `FUN_637760ec`'s bank-select argument should
   read "param_3 = 0 → 0x52/0x53/0x54/0x78/0x79/0x7A; param_3 = 1 → 0x55/0x56/0x57/0x7B/0x7C/0x7D".

### 5.2 Suggested `symbols.csv` additions

```
0x63957d50,video_aic_cfg_perframe_A,"Sequence_Movie per-buffer AIC cfg: ports 0,1,3,4,0x10,0x11,0xA,0xB; hard-coded mode 4 fmt 7 0x80; caller FUN_63941720"
0x63957fcc,video_aic_cfg_perframe_B,"Sequence_Movie per-buffer AIC cfg (src/dst variant): ports 7,1,0xB,3,4,0x11,0xA,0x10,6; hard-coded mode 4 fmt 7 0x80"
0x63941720,video_producer_perframe,"per-frame producer setup; reads yc comp at ctx+0x140; calls 0x63957d50"
0x63942428,video_vfx_perframe_A,"calls 0x63957fcc"
0x63943864,video_vfx_perframe_B,"calls 0x63957fcc"
0x6393018c,syncres_free_state,"SyncResMgr::Free resource state machine; case 0x14/0x15 programs AIC ports 0,4,9,0xD,0xA,0xB to mode 7"
0x63930bc4,syncres_get_aic,"SyncResMgr::Get; case 0x14/0x15 programs AIC ports to 2/4 (hd_comp0 -> 6); case 0x10/0x11 Spica desc {0,3,1...}"
0x63a43334,spica_control_init,"control block init; apply = ctl+0x3C; calls 0x63a44f1c"
0x63a44f1c,spica_apply_init,"init apply struct; calls 0x63a447c4(apply+4)"
0x63a447c4,spica_units_set,"apply+0x08/+0x0C/+0x10 = 0x35/0x33/0x34"
0x63a44cc4,spica_mgr_addr,"returns manager @0x64391090"
0x63a44d48,spica_obj_get,"key match object+4; returns control=object+0xC; stride 0xB4"
0x64391090,spica_mgr,"3 object pool, 0xB4 stride; control blocks at +0xC/+0xC0"
```

### 5.3 Suggested `types.h` additions

```c
/* Spica pool object (0xB4 bytes), manager @0x64391090 */
typedef struct spica_obj {
    uint32_t ref;        /* +0x00 = global+8 */
    uint32_t key;        /* +0x04 = desc[0] match value (object selector) */
    uint32_t state;      /* +0x08 0=free,1=alloc,2=in-use */
    uint8_t  control[0xA8]; /* +0x0C control block (see below) */
} spica_obj_t;

/* Spica control block (base = spica_obj+0x0C) */
typedef struct spica_ctl {
    uint8_t  pad00[0x3C];
    uint8_t  apply[0x54];  /* +0x3C: apply struct; passed to FUN_63a44fc4 */
    /* apply+0x00: ref; apply+0x04: spica_group; ... */
} spica_ctl_t;

/* The group FUN_63d7658a/FUN_63d7670a use (apply+0x04) */
typedef struct spica_group {
    uint32_t ref;         /* +0x00 = global+8 */
    uint32_t unit_a;      /* +0x04 = 0x35 */
    uint32_t unit_b;      /* +0x08 = 0x33 */
    uint32_t unit_c;      /* +0x0C = 0x34 */
    uint32_t mode;        /* +0x10 (FUN_63d7658a writes it) */
    uint32_t comp;        /* +0x14 (FUN_63d7670a writes it) */
    uint8_t  busy;        /* +0x18 */
    uint8_t  pad19[3];
} spica_group_t;

/* Sequence context (FUN_63d2c33e() singleton); only fields we touched */
typedef struct seq_ctx {
    uint8_t  pad000[0x140];
    uint8_t  yc_comp;     /* +0x140  0=uncompressed, 1=AIC (from yc row comp) */
    uint8_t  pad141[0xC23];
    uint32_t aic_handle;  /* +0xD64  SyncResMgr handle; bit31 selects AIC bank */
} seq_ctx_t;
```

### 5.4 Suggested additions to the patch kit (for the next agent)

Add the two 34-byte blocks from §3.3 as a new test ("hd_comp0 per-frame AIC mode"):
- `aic_perframe_a_mode` @ `0x63957D5C`, stock/patched as in §3.3 Patch A
- `aic_perframe_b_mode` @ `0x63957FD8`, stock/patched as in §3.3 Patch B

Apply on top of stock and **without** hd_comp0 first (to verify no regression): stock
`comp=1` must record exactly as before (identical modes, mode 4). Then apply together with
hd_comp0 and record 24p/30p 50M. If the picture is still striped, the next experiment is a
recording-time or post-stop port-record snapshot (or NOP the mode-7 Free block on the
channel actually used) to see which writer is last.

---

## 6. Evidence index (local paths)

- Decompiled batches: `re/exports/batch1_decompile.txt`, `batch2_decompile.txt`,
  `batch3_decompile.txt` (Ghidra, project `re/ghidra_proj/avcam`).
- Raw disassembly helper: `re/tools/thumbdis.py` (capstone; use a Python with capstone —
  I used a venv at `/tmp/capenv`).
- Patch-site stock bytes re-extracted directly from `av-cam.bin` at the VAs in §3.3.
- Live port decode: `REPLY_evidence_2026-12-01.zip` →
  `evidence/decoded/PORT_DUMP_20261201T055150Z_dump.decoded.txt`.
- Stock/patched dumps: `M3K2_20261201T032546Z_dump`, `M3K2_20261201T033931Z_dump`
  (`mem_yc_mode_table`, `mem_mov_mode_info`).

**Bottom line for the architect:** stop chasing `mode_desc+0x08`/Spica — it is independent
of the YC comp *and* points at the wrong hardware units (proven three ways). The
best-supported explanation for the stripes is that the two per-frame AIC cfg writers, which
hd_comp0 never patches, re-stamp mode 4 every buffer and stomp the Get path's mode 6.
Making those two writers follow `ctx+0x140` (comp) is a small, mode-gated, stock-preserving
patch and the best next test on the camera. If that test still shows stripes, a
recording-time/release-time port snapshot is needed to identify the last writer per
sub-port; the candidates are already enumerated in §3.2.
