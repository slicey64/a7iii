# Vtable slot trace: `rt_t14` accessor on the IMX410 path

**Pipeline (binding):** Claude owns experiment design, evidence judgement, and verification. Codex owns firmware disassembly/decompilation, helper code, builds, and hash pinning.

## R15 control

[Proven-from-firmware] **Positive-control shape:** a drive-path caller must load the context object, load `[vptr + 0x18]`, then `blx` that function with the row index in `r1` and `r2=0`. `FUN_637b5268` matches the instruction shape at `0x637b52ec`, `0x637b52fc`, and `0x637b530c`; its context pointer comes from `[r4,#0x270]`, which the installer points at `0x641fec38`. This confirms a slot-6 dispatch in the gain helper, not that the helper is reached by mode setup. Evidence: Capstone disassembly and `vdispatch.py about-func 0x637b5268`; installer pseudocode at `0x637b2dc0`.

## Result

[Inferred] **The static trace does not establish that mode or sensor-drive setup reads `rt_t14[19]`.** The rt_t14 accessor is dispatched through slot 6 inside a gain/geometry helper, but the mode setter and mode-apply routine do not reach that helper in the observed call graph. The helper’s own selector remaps its candidate indices to rows 41, 44, and 29; it does not read row 19. Evidence: `vdispatch.py about-func` for `0x637b5268`, `0x637b3a2c`, and `0x637b418c`; Ghidra pseudocode for `0x637b5268` and `0x63ced98c`; source ID list at `0x63e20978`; the added gates 47–50 in [`trace_rt_t14_selector.py`](scripts/trace_rt_t14_selector.py).

[Proven-from-firmware] **The slot-6 dispatch itself is real.** `FUN_637b5268` loads the object pointer from `[r4,#0x270]`, loads its vtable, loads vtable offset `+0x18`, then executes `blx r3` at `0x637b52ec`, `0x637b52fc`, and `0x637b530c`. At each call, `r1` is the selected row index and `r2=0`. The installer sets that field to the child object at `parent+0x3b0`; the verified parent is `0x641fe888`, so the receiver is `0x641fec38`. That object’s vptr is vtable A, whose slot 6 word at `0x646bb260` is `0x637b4921`, the Thumb entry for `FUN_637b4920`. Evidence: `vdispatch.py about-func 0x637b5268`; `FUN_637b2dc0` pseudocode; `gotxref.py slot 0x647596ac`; trace gate 39; verified Wave 58 object fields.

## Path and row selection

[Proven-from-firmware] The direct callers recorded for `FUN_637b5268` are `FUN_637b549c` and `FUN_637b5578` (`imx410_calc_gain_pair` and `imx410_calc_gain_cached` in `functions.json`). Both call the helper directly. `FUN_637b5268` then calls `FUN_63ced98c`, which searches the context’s bounded ID list and returns the matching row index or `0xff`. Evidence: `functions.json` entries at `0x637b5268`, `0x637b549c`, and `0x637b5578`; Ghidra pseudocode at `0x637b5268` and `0x63ced98c`.

[Proven-from-firmware] In that helper, the initial selector result for `param6[4]` is replaced whenever ID `172` exists. The stock ID list has ID `172` at row 41 and ID `175` at row 44, so the first dispatched index is row 41 when the input is ID 11, and row 44 otherwise. The second index is changed from ID 11’s row 30 to ID 172’s row 41. The third index is selected from ID 15 and is row 29. The list also has ID 7 at row 19, but that initial result is replaced by row 44 when the input is ID 7. Thus this helper’s three slot-6 reads are rows 41, 44-or-41, and 29; they are not `rt_t14[19]`. Evidence: pseudocode at `0x637b5268` and `0x63ced98c`; source ID list at `0x63e20978`; gate 50 in [`trace_rt_t14_selector.py`](scripts/trace_rt_t14_selector.py).

[Proven-from-firmware] The mode routines use the same installed context object but dispatch different slots. `imx410_set_mode` (`0x637b418c`) has one observed virtual call at `+0xf4`, then directly calls `0x637b40f8`. `imx410_apply_mode_settings` (`0x637b3a2c`) dispatches context slots `+0x1c` three times and `+0x14` once; it has no `+0x18` dispatch. Evidence: `vdispatch.py about-func 0x637b418c` and `0x637b3a2c`; gates 48–49 in [`trace_rt_t14_selector.py`](scripts/trace_rt_t14_selector.py).

[Proven-from-firmware] The set-mode body’s direct callee list goes through `0x637b40f8`; that routine calls `0x63cecf00` for its register-sequence operation. The inspected `0x63cecf00` body iterates register records through `0x637b40b0`; neither body contains an observed slot-6 dispatch or a call to `FUN_637b5268`. The SGc block writer `0x638e4814` has direct caller `0x6394f350`; the anchored direct-call and vdispatch scans do not connect that writer to `FUN_637b5268`. Evidence: `functions.json`; Ghidra pseudocode at `0x637b40f8`, `0x63cecf00`, and `0x637b40b0`; `vdispatch.py about-func 0x6394f350`.

[Inferred] The best-supported answer to the drive-path question is **not established**: slot 6 is used in the gain/geometry helper, but the examined mode setter, mode-apply body, and SGc writer do not provide a static caller path to that helper. The anchored direct-call index lists only the two gain methods as direct callers of `FUN_637b5268`; the global vdispatch scan found no IMX410 dispatch sites at the gain methods’ `+0xbc`/`+0xc0` entries. This bounded negative does not prove that no unanchored or externally initiated callback can reach them.

## Slot choice and installation

[Proven-from-firmware] If intercepting the helper’s slot-6 reads, the relevant word for this object is **`0x646bb260`** (vtable A `0x646bb248` + `0x18`). The alternate word **`0x646bb3b0`** is slot 6 of vtable B at `0x646bb398`; the constructor for object `0x641fec38` installs vtable A, so that second word is not this object’s dispatch slot. Evidence: `gotxref.py resolves 0x646bb240`; Ghidra pseudocode at `0x637b4a2c`; trace gate 39; verified Wave 58 fields.

[Proven-from-firmware] The root pointer is loaded by `0x637b2698` from GOT slot `0x647596ac` as `0x641fe888`, and that wrapper calls installer `0x637b2dc0`. The installer stores `param1+0xec` (byte offset `+0x3b0`) into `param1[0x9c]` (byte offset `+0x270`) and calls `FUN_637b4a2c` on the child at `parent+0x3b0`. Base constructor `FUN_637b5868` writes the field at `+0x14`; derived constructor `FUN_637b4a2c` overwrites `+0x00` with `0x646bb248`. Evidence: `gotxref.py slot 0x647596ac`; Ghidra pseudocode and Thumb disassembly at `0x637b2dc0`, `0x637b4a2c`, and `0x637b5868`; `gotxref.py resolves 0x646bb240`.

[Proven-from-firmware] The object fields are boot-installed in BSS, while the slot word is image data at `0x646bb260` (file offset `0x10f5260`). The constructors write the object’s vptr and base pointer; they do not write the vtable slot word. The indexed function inventory has no function overlapping page `0x646bb000–0x646bbfff`. Evidence: installer/constructor disassembly; raw image mapping at base `0x635c6000`; `functions.json` page-overlap scan.

[Inferred] The raw binary does not describe runtime page permissions, so this trace cannot establish that `0x646bb260` is writable at runtime or how an in-memory slot edit would persist. A fresh firmware image load would restore the stock image word; a call to `FUN_637b2dc0` alone only rebuilds the object fields. Do not treat this as a confirmed drive hook point.

## Gate runs

The entries below are command outcomes, not firmware claims.

| Gate | Result |
|---|---|
| `wave40.py` | PASS, 47/47 |
| `wave45.py` | PASS, 25/25 |
| `wave47.py` | PASS, 16/16 |
| `wave48.py` | PASS, 34/34 |
| `wave49.py` | PASS, 34/34 |
| `wave50.py` | PASS, 32/32 |
| `wave51.py` | PASS, 22/22 |
| `wave52.py` | PASS, 29/29 |
| `wave53.py` | PASS, 15/15 |
| `wave54.py` | PASS, 35/35 |
| `wave55.py` | PASS, 21/21 |
| `wave56.py` | PASS, 35/35 |
| `wave57.py` | PASS, 17/17 |
| `wave58.py` | PASS, 18/18 |
| `wave59.py` | PASS, 42/42 |
| `trace_rt_t14_selector.py` | PASS, 50/50 |
| `linux/rt_table.py` | PASS, 37/37 |
| `linux/diff_dump.py` | PASS |
| `linux/extract_result.py` | PASS, 6/6 |
| `m3og.py --selftest` | PASS, 0 failures |
| `gotxref.py` | PASS, 6 gates |
| `vdispatch.py` | PASS, 8 gates |
| `enumtab.py` | PASS, 9 gates |
| `ptrslice.py` | PASS, 5 gates |
| `recscan.py` | PASS, 15 gates |
| `litmap.py` | PASS |

## Limits

[Inferred] Static analysis establishes the dispatch instructions and their object/slot dataflow, not that firmware takes those calls during a particular mode or at frame time. A runtime observation through HOOK_PLAN Step 2 would still be needed to establish that. This trace also cannot show whether an unobserved callback reaches the gain helper.

---

## Addendum (Claude): independent verification against `av-cam.bin`

Checked here, not relayed, on 2026-12-08. Every load-bearing fact holds.

- **Slot-6 dispatch is real.** Disassembled `FUN_637b5268` at `0x637b52e0`:
  three times, `ldr.w r0,[r4,#0x270]; … ; ldr r3,[r0]; ldr r3,[r3,#0x18]; blx r3`
  (`0x637b52ec`/`52fc`/`530c`), with `r1` the index (`r7`/`r6`/`sb`) and
  `r2 = 0`. A clean virtual call on the object at `[r4,#0x270]`. `[Proven]`
- **The receiver resolves to the Wave 58 object.** GOT word `[0x647596ac] =
  0x641fe888`; installer `FUN_637b2dc0` forms the child at `r4+0x3b0` and passes
  `movs r1,#0x2f` (47). `0x641fe888 + 0x3b0 = 0x641fec38`, whose dump-verified
  `+0x00` is vtable A. `[Proven]`
- **The slot word is `0x646bb260`** (vtable A `0x646bb248 + 0x18`), value
  `0x637b4921`; `0x646bb3b0` is vtable B at `0x646bb398`, a different object.
  File offset `0x10f5260`. `[Proven]`
- **The helper does not read row 19.** ID list `0x63e20978` (47×u32): ID 7 is at
  row 19 **only**, ID 172 at row 41, ID 175 at row 44, ID 15 at row 29. The
  helper's selector replaces ID 7's row with 172/175, so its three slot-6 reads
  are rows 41/44/29. `[Proven]`

**The judgement this supports.** The 4-byte dispatch word `0x646bb260` is a real,
confirmed virtual-call site for the `rt_t14` accessor — but the **only** code
statically shown to take it is the IMX410 gain/geometry helper, which reads rows
41/44/29 by mode-ID, never e19's row 19. The mode setter (`0x637b418c`) and
mode-apply (`0x637b3a2c`) dispatch other slots (`+0xf4`, `+0x1c`, `+0x14`), not
slot 6. So redirecting `0x646bb260` would hook gain/geometry reads, **not** the
timing row the drive consumes. Two caveats stand, both codex's and both correct:
the negative is bounded (anchored call graph only; an unobserved callback could
still reach the helper), and the slot word is **image data, not BSS** — a boot
rebuild restores it and the constructors never write it, so runtime writability
and persistence are unestablished. Not a confirmed drive hook point; recorded as
a static result, not a wave (no camera observation).
