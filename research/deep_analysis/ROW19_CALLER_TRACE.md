# Stage A: `rt_t14[19]` caller trace

**Pipeline (binding, operator instruction): Claude does the thinking; Codex does the doing.** This is Codex's static disassembly/decompilation trace. Experiment design, evidence judgement, and verification remain with Claude; Claude verification is pending.

**Scope:** static analysis of `av-cam.bin` only (image base `0x635c6000`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). No camera interaction or firmware writes.

## R15 control and result

[Proven-from-firmware] A positive row-19 reader has to pass the live context (`r0 = [controller+0x270]`), pass an index derived from the context ID list (`r1`), and call vtable A slot `+0x18` with `r2=0`; `ID_LIST[19]` is mode ID 7. The `r2=0` condition matters because `FUN_637b4920` returns the safe fallback row for nonzero `r2`. Evidence: accessor/gate 35 in `trace_rt_t14_selector.py`; Wave 58 context dump and gate `+0x08 is the ID list`; selector pseudocode `ev_e1bafb3a4480d1bc4468912073977b343b3a70623cbcd130505d282c9f84ae75`.

[Proven-from-firmware] **A static row-19-capable reader exists:** `FUN_63ced432` (`imx410_copy_param_block`) looks up the requested ID through `FUN_63cecfe6`, then dispatches the context's slot `+0x18` at call site **`0x63ced4d0`**. Its receiver is `[this+0x270]`; `r1` is the lookup result in `r6`; `r2` is `param_2`. The context's `+0x08` is the ID-list pointer `0x63e20978`, `+0x04` is bound 47, and ID 7 maps to row 19. Therefore the call can select row 19 when the requested mode ID is 7, the guard `param_2 < t10[row][+0x1c]` passes, and `param_2=0`. For nonzero `param_2`, the accessor returns its fallback rather than the table row. Evidence: `ev_9615ae3b6c31f02c519c01d65daa894d0bf15d092fdc69b5bcaf472bcf2f4f60` (method pseudocode and assembly); `ev_e1bafb3a4480d1bc4468912073977b343b3a70623cbcd130505d282c9f84ae75` (`FUN_63cecfe6`); `ev_56b52cd7a9d03712f37d41f5779a6656def0e40de35ec6ffbf455f4c620486` and `ev_06923ef0d91dc6b4ff99bef90a4cfddef16a1aa804c886f5cfe6d72691cf3d0e` (context `+0x04`/`+0x08` getters); Wave 58 dump/gate; selector gate 54.

[Proven-from-firmware] In `FUN_63ced432`, the row returned at `0x63ced4d0` is copied as `0x78` bytes to `param_4+0x30` by `FUN_63ad2a58` at `0x63ced4da`. `FUN_63ced432` is named by outer-controller vtable word `0x646bb15c` (`0x646bb138+0x24`) as `0x63ced433`. Ghidra reports no resolved direct callers; it also reports another vtable data reference at `0x646bb2ac`. Evidence: `ev_9615ae3b6c31f02c519c01d65daa894d0bf15d092fdc69b5bcaf472bcf2f4f60`; outer-vptr constructor `ev_e704fa4870b70fbcdc8ef4963fed76bc634f4d59e28cfe9057cf727dde49f42c`; selector gate 54.

[Inferred] This meets the R15 **static call-shape** control, but does not prove that the method executes for 4K24 or that `param_4` aliases the SGc staging block. The output layout is a candidate producer: it places one whole `rt_t14` row at `+0x30`, but no resolved call edge ties that output pointer to `param_1[2]+0x160`.

## Caller channels

### Direct `bl` / `blx` immediates

[Proven-from-firmware] A Capstone scan disassembled the complete declared extents of all 112,059 functions in `functions.json` (0 skipped) and found **zero immediate `bl`/`blx` targets** resolving to `FUN_637b4920`, with the Thumb bit masked. The direct-call index has a positive control: it lists `FUN_637b549c` and `FUN_637b5578` as the two direct callers of `FUN_637b5268`, while listing no direct accessor caller. Evidence: reproducible scan over `av-cam.bin` and `functions.json`; `functions.json`; selector gate 53.

[Inferred] This negative covers immediate direct calls in those indexed function extents. It cannot see register calls, computed branches, runtime-registered callbacks, or data-driven dispatch.

### Slot `+0x18` / vtable A

[Proven-from-firmware] `vdispatch.py`'s anchored CFG scan found 12,933 virtual-dispatch-shaped sites overall and 376 slot `+0x18` sites. Exactly four of those have the target controller subobject offset `+0x270`: the three known `FUN_637b5268` calls and `FUN_63ced432` at `0x63ced4d0`. Wave 58 maps the gain helper's `[r4+0x270]` receiver to context `0x641fec38`, whose vptr is A; `FUN_63ced432` loads the same field from its controller `this`. Evidence: `scripts/vdispatch.py` scan using `trace_cfg_lite`; `ev_9615ae3b6c31f02c519c01d65daa894d0bf15d092fdc69b5bcaf472bcf2f4f60`; Wave 58 and selector gates 39, 47, and 54.

[Proven-from-firmware] For context `0x641fec38`, vtable A `0x646bb248` slot 6 is the word at **`0x646bb260`**, value `0x637b4921` (Thumb entry for `FUN_637b4920`). The gain helper's selector remaps its candidate IDs to rows 41, 44, and 29; the separate `FUN_63ced432` method can select row 19 under the conditions above. Evidence: verified Wave 58 fields; `VTABLE_SLOT_TRACE.md`; selector gates 39, 50, and 54; `ev_9615ae3b6c31f02c519c01d65daa894d0bf15d092fdc69b5bcaf472bcf2f4f60`.

### Vtable B and receiver

[Proven-from-firmware] Vtable B slot 6 at `0x646bb3b0` also contains `0x637b4921`, but the verified live context object installs vtable A. The only resolved references to B's table are in base construction (`0x637b582e`, `0x637b587c`); the resolved caller `FUN_637b4a2c` then overwrites the receiver's vptr with A. The global slot scan found no `+0x270` receiver whose live vptr is established as B. Evidence: `ev_b8a798141ada8d853e559099589ade915529028f7efa3e4e10079966d17b7da4` (B-table refs); `ev_71edb8cb113eed274af6ebe5c9bbf830a1474a6714c97d60db5332bd00aececb` (B slot-word refs); `ev_8e74ae356d199010bad884ec317456a4447a8261f76cbc5864dfef3f16f7062b`; constructor pseudocode `ev_c9ee29d3cc5eb21c6af0a518b83807c945ab4019ac105ef37009f8311d385f6a` and `ev_79c1ce3912a188b66c28dd3a3ffc044e770274c7019325ce05ee4d42aa6055a9`; Wave 58.

[Inferred] This does not rule out a runtime-created B receiver or dispatch missed by the anchored CFG/dataflow model. No such receiver is identified in the scanned code.

### GOT xrefs

[Proven-from-firmware] `gotxref.py` resolves the `rt_t14` base holder `0x64758200` to one loader in installer `FUN_637b2dc0` at `0x637b2dec`; this is the table-builder route, not a row-reader caller. The root-object GOT route is `0x647596ac` to `0x641fe888`, from which the installer creates the context at `0x641fec38`. Evidence: `gotxref.py slot 0x64758200`, `gotxref.py slot 0x647596ac`, installer/constructor trace, and selector gates 7 and 39.

[Inferred] GOT-xref results cover recognized GOT loads. They do not resolve computed code pointers, runtime registration, or arbitrary data-driven calls.

## Mode-path dispatches in `FUN_637b3a2c` and `FUN_637b418c`

[Proven-from-firmware] In `imx410_apply_mode_settings` (`FUN_637b3a2c`), context slot `+0x14` is dispatched at `0x637b3b24`; vtable A word **`0x646bb25c`** contains `0x637b48f9`, targeting `FUN_637b48f8`. That accessor reads object field `+0x10` and uses stride `0x30`, so it reads the sibling table at context `+0x10` (`0x64201608`), not `rt_t14`. It can return that table's caller-selected row, including index 19 if supplied, but it is not the `0x78`-stride `rt_t14` reader. Evidence: `ev_99b1b46452b1034df5cedf3443a7aa7884c1f21dbda5296b40b68574fa0a1f41`, `ev_df19c02efb10245fa81fa25c4e0d7e45f5053df195dd1dbebf21bb095dd82247`, `ev_931bb8d27b238bf1960f4160440c122153acb8b78f12d44d73122b13642ddc34`; selector gates 48 and 51.

[Proven-from-firmware] The same mode-apply routine dispatches context slot `+0x1c` at `0x637b3a8c`, `0x637b3ab8`, and `0x637b3ad0`. Vtable A word **`0x646bb264`** contains `0x637b4949`, targeting `FUN_637b4948`, which reads context field `+0x18 = 0x641fece8` (`rt_t18`) with stride `0x34`. It does not read `rt_t14`; neither accessor reads the source-table pointers at context `+0x34`/`+0x38`. Evidence: mode-apply assembly `ev_df19c02efb10245fa81fa25c4e0d7e45f5053df195dd1dbebf21bb095dd82247`; accessor pseudocode `ev_deb3c78b5cb3f4c5e1fde4365d5aeb0879ccd295f3ab87ebdee0231c41767a55`; Wave 58; selector gates 48 and 51.

[Proven-from-firmware] `imx410_set_mode` (`FUN_637b418c`) dispatches the **outer controller** slot `+0xf4` at `0x637b41e2`. Its vtable word is **`0x646bb22c`**, value `0x637b280d`, targeting `FUN_637b280c`. That routine walks mode register-patch records; the inspected body has no `rt_t14` read or context slot `+0x18` dispatch. This is not vtable A. Evidence: set-mode pseudocode `ev_e032bd42dff6f0eeb23a9da3d940a9d6b9c4a7a5dc0994b9b49764fc03c306a0`; patch routine `ev_3fc39d3ca1957ebee6d3fbdb06514301b9129d9f512e787b8abcad119a415fc6`; selector gates 49 and 52.

[Inferred] The named mode-path slots themselves do not explain the `rt_t14` row-19 image. The row-19-capable method is `FUN_63ced432`, a separate controller method that uses context slot `+0x18` after mapping a requested mode ID.

## SGc staging producer and what reaches the drive block

[Proven-from-firmware] `FUN_6394f350` calls listener dispatcher `FUN_63936584` at `0x6394f3ba`, then calls `FUN_638e4814` at `0x6394f44c` with source `param_1[2]+0x160`. The copier publishes `0x144` bytes to `sgc1_param` at `0x64326dc4`. The listener call at `FUN_63936584` dispatches slot `+0x0c` on a separate callback object at `0x639365d6`; its target remains unresolved. Evidence: `ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`, `ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0`, `ev_2d7b0b4e69f4ec150bb10322ae981908188b0ecb70006c18a9727c2b37cf1559`, `ev_8ea50bc69f27400668656707341a81a3722d2b9d140e18e3e8350b04ba79cb42`; `vdispatch.py about-func 0x63936584`.

[Inferred] The producer of `param_1[2]+0x160` remains unidentified. `FUN_63ced432` is a concrete row-19-capable reader and writes a row at output offset `+0x30`, but no resolved call or dataflow ties its `param_4` to that SGc source block. The listener callback remains a lead, not a proven producer.

[Inferred] Existing Wave 57 dump gates report that `sgc1_param+0x30` equals `rt_t14` row 19 byte-for-byte in 21 sessions, and that the live V field is at `+0x3c`. Together with the static `0x144` copy, this supports a pre-staged row image reaching the published SGc parameter block. It does not prove which routine filled the staging block or that the drive reads `rt_t14` directly after boot. Evidence: `scripts/wave57.py` gates 1–2 and its 21 session dumps; `FUN_638e4814` evidence above.

[Inferred] **This is not a “row 19 is never read” result.** Static code contains a mode-ID-indexed `rt_t14` accessor call that can select row 19. Static evidence does not show that the call is taken for 4K24 or that its output becomes the SGc staging image. Stage C needs runtime logging to settle both links.

## Bounds and experiment check

[Inferred] The direct-call negative covers only immediate calls in indexed function extents. `vdispatch.py` covers anchored Thumb functions through its `trace_cfg_lite` spans and symbolic object-offset model (default cap `0x10000`); it does not prove absence of unanchored functions, computed branches outside that model, runtime-registered callbacks, or data-driven dispatch. Ghidra xrefs to vtable words do not enumerate every dynamic call. GOT xrefs prove recognized pointer loads, not arbitrary indirect flow.

[Inferred] An accessor hook can show whether the code requests row 19 and can log the returned row bytes. It cannot by itself prove those bytes become the SGc staging source. If Stage C's acceptance criterion is “row 19 reaches `sgc1_param`,” its log must correlate the accessor call with the copy at `0x638e482e` (or capture the published copy directly).

## Gate runs

Final run used the `FW` path required by HANDOFF §6. All commands below exited 0.

| Gate | Result |
|---|---|
| `wave40.py selftest` | PASS, 47/47 |
| `wave45.py selftest` | PASS, 25/25 |
| `wave47.py selftest` | PASS, 16/16 |
| `wave48.py selftest` | PASS, 34/34 |
| `wave49.py selftest` | PASS, 34/34 |
| `wave50.py selftest` | PASS, 32/32 |
| `wave51.py selftest` | PASS, 22/22 |
| `wave52.py selftest` | PASS, 29/29 |
| `wave53.py selftest` | PASS, 15/15 |
| `wave54.py selftest` | PASS, 35/35 |
| `wave55.py selftest` | PASS, 21/21 |
| `linux/rt_table.py --selftest` | PASS, 37/37 |
| `linux/diff_dump.py --selftest` | PASS |
| `linux/extract_result.py --selftest` | PASS, 6/6 |
| `m3og.py --selftest` | PASS, exit 0 |
| `wave56.py selftest` | PASS, 35/35 |
| `wave57.py` | PASS, 17/17 |
| `wave58.py` | PASS, 18/18 |
| `wave59.py` | PASS, 42/42 |
| `trace_rt_t14_selector.py selftest` | PASS, 54/54 |
| `vdispatch.py selftest` | PASS |
| `gotxref.py selftest` | PASS |

**Run notes:** the first `g53` attempt failed with `NameError: R is not defined`; the path lookup was corrected, without changing the gate condition, and the final selector suite passes. An initial batch omitted `FW`, so `wave40`, `wave45`, `vdispatch`, and `gotxref` exited with “set FW to av-cam.bin”; rerunning the complete suite with the HANDOFF firmware path produced the PASS results above. No gate assertion was changed to match a result.

## Recommended hook point for stage C

**Target address:** `0x646bb260`.

**What it is:** the four-byte vtable A slot-6 word for context `0x641fec38`; it currently names the Thumb entry `FUN_637b4920` (`0x637b4921`).

**Redirected bytes:** stock word `0x637b4921`, little-endian bytes `21 49 7b 63`.

**What the logger would observe:** calls through context vtable A, including the conditional `FUN_63ced432` read at `0x63ced4d0`, with the context, selected row index, and selector argument (`r2`); row 19 is possible for mode ID 7 when `r2=0`, while copy-to-SGc correlation still requires observing the publish copy at `0x638e482e`.
