# Stage D — producer caller and fourth argument

**Pipeline (binding):** Claude owns experiment design, evidence judgment, and verification; Codex owns firmware disassembly/decompilation, helper and gate implementation, builds, and hash pinning.

[Proven-from-firmware] This report analyzes only the read-only image av-cam.bin at base 0x635c6000, with PA = VA - 0x60000000 and SHA-256 e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7.

## R15 control and exhaustive +0x24 scan

[Proven-from-firmware] Before interpreting a zero, the R15 positive control was a CFG-anchored sequence that loads the receiver vptr, loads slot +0x24, and BLXes the function pointer, with receiver r0 known to be an object whose vptr is 0x646bb138 or 0x646bb288; the vtable word must identify the called implementation.

[Proven-from-firmware] That positive exists at 0x63ced0d0–0x63ced0d8: ldr r3,[r0] at 0x63ced0d0; ldr r4,[r3,#0x24] at 0x63ced0d4; blx r4 at 0x63ced0d8. The two controller tables both hold 0x63ced433 at +0x24, so this dispatch targets FUN_63ced432.

[Proven-from-firmware] FUN_63ced0d0 is itself present at +0x28 in both tables (word 0x63ced0d1), which establishes that its unadjusted r0 receiver is the controller object for this method. Ghidra’s decompilation describes the operation as a virtual call through this+0x24 (Evidence ev_d16204ed5b13403aade93718121f2d946b6e56ab32ff71778c2463ee9ebdfe68); the anchored register dataflow result is pinned by trace gate g60.

[Proven-from-firmware] The full vdispatch scan covered 112,059 anchored functions with the tool’s 0x10000-byte function-span cap, yielding 12,933 virtual-dispatch shapes and 398 slot +0x24 sites. Filtering those 398 by controller table membership leaves two class-associated rows:

| Tag | Function and call site | Receiver model | Interpretation |
|---|---|---|---|
| [Proven-from-firmware] | FUN_63ced0d0, BLX at 0x63ced0d8 | r0@entry, sub-object offset 0 | The controller’s own slot +0x24 dispatch; target is FUN_63ced432. |
| [Proven-from-firmware] | FUN_63ced432, BLX at 0x63ced538 | r0@entry, sub-object offset +0x270 | A nested context dispatch. The captured context vptr is 0x646bb248, so this receiver is not either target controller vtable. |

[Proven-from-firmware] The remaining 396 slot +0x24 shapes do not have the target vtable membership in functions.json. The generated enumeration is appended below as Appendix A; the same full anchored scan and the two-row filter are checked by trace gate g60.

[Proven-from-firmware] The separate vdispatch slot +0x28 census found 243 sites globally. The only three controller-class rows were 0x637b3012, 0x637b3026, and 0x63ced550; all use receiver offset +0x270, the nested context, and none is an anchored slot +0x28 dispatch on controller this. The full counts and receiver filter are asserted in trace gate g60.

## GOT channel and vptr installation

[Proven-from-firmware] gotxref.py’s pointer-loader channel found the image word 0x646bb130 in GOT slot 0x64758a90, loaded by FUN_637b2340 and FUN_637b2dc0; the constructors add 8 before storing, producing vptr 0x646bb138. Evidence ev_d300195f1696ddea3ff9651b4d1742f90f75024de15b4a81e83fe1513865ffac lists the references to 0x646bb138, and the gotxref resolves output shows the two GOT loaders.

[Proven-from-firmware] gotxref.py found 0x646bb280 in GOT slot 0x64755634, loaded by FUN_637b2328 and FUN_637b4f78; adding 8 produces vptr 0x646bb288. Evidence ev_65de36324728d791cb5d8787a61ec8a8cf1fcaf8949fd0647902dbd2d90926af lists the references to 0x646bb288, and the gotxref resolves output shows the two GOT loaders.

[Proven-from-firmware] The two vtables both map +0x24 to FUN_63ced432 and +0x28 to FUN_63ced0d0. FUN_637b2340 writes the 0x646bb138 vptr through its param_1, then calls FUN_637b2328 with that same pointer; FUN_637b2328 writes 0x646bb288. FUN_637b2dc0 also writes 0x646bb138 while initializing the controller’s indexed tables. Ghidra evidence: ev_e704fa4870b70fbcdc8ef4963fed76bc634f4d59e28cfe9057cf727dde49f42, ev_eeea2587505a702d8a94a29d56be1f6bd0aff71ddbdd7cdf994a020439f4cc00, and ev_7d7cd244a9a1fd7c6c6fba36ea783df5c18c94770f859615d3c80afe22076485.

[Inferred] These are IMX410/ImagerCtrlBase controller initialization paths, based on the class hints and the vtable contents. The static evidence does not identify either constructor parameter as FUN_6394f350’s param_1, nor does it connect this controller object to the mode-event route’s source-block owner.

[Proven-from-firmware] gotxref.py found no stored word equal to the final table addresses 0x646bb138 or 0x646bb288. Its useful hits came through the GOT base values plus the constructor’s +8 arithmetic; gotxref resolves those pointer loaders, while vdispatch supplies the dispatch-site evidence. The two tools therefore cover different channels.

## What the resolved caller passes as r3

[Proven-from-firmware] FUN_63ced0d0 saves r4 and lr, then executes ldr r3,[sp,#8] at 0x63ced0d6 and blx r4 at 0x63ced0d8. Since the push consumes 8 bytes, this loads the wrapper’s first incoming stack argument, which was at [entry_sp], into r3. r0–r2 pass through unchanged. Bytes at 0x63ced0d0 are 03 68 10 b5 5c 6a 02 9b a0 47 10 bd. This contract is pinned by trace gate g62.

[Proven-from-firmware] Ghidra reports no resolved direct callers for FUN_63ced0d0 (Evidence ev_a813a9c7f4265d0cf08000664081729666981f106e98c598b701fe08d794bcc3). The vdispatch slot +0x28 census did not resolve an anchored call on the controller’s own receiver; it found only the nested-context calls listed above.

[Proven-from-firmware] Ghidra also reports no resolved direct callers for FUN_63ced432 (Evidence ev_d052599cbbb85a36a4143d4e2c2329e92f62b3a9d4c60a5219052fb1bd4ebe70). The anchored virtual dispatch in FUN_63ced0d0 is an indirect caller shape that the direct-call index does not record.

[Proven-from-firmware] The consumer path’s source is separately identified: FUN_6394f350 passes FUN_638e4814 the address param_1[2] + 0x160 at 0x6394f448, and the writer copies 0x144 bytes to sgc1_param. Evidence ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba and ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0.

[Inferred] No resolved caller supplies that source address to FUN_63ced0d0’s incoming stack slot. The immediate producer caller is resolved, but its r3 value is only known as the wrapper’s first stack argument; the available static evidence does not make that value param_1[2] + 0x160.

## Listener callback and mode-event object

[Proven-from-firmware] FUN_63936584 walks a listener list and invokes slot +0x0c on the callback pointer stored at listener-entry +0x1c. Ghidra renders the target as (**(code **)(**(int **)(entry + 0x1c) + 0x0c))(); it does not resolve the callback object or target. Evidence ev_8ea50bc69f27400668656707341a81a3722d2b9d140e18e3e8350b04ba79cb42.

[Proven-from-firmware] If that callback object had vptr 0x646bb138, slot +0x0c would target 0x63ceccb9, whose code sets r1=7 and branches to 0x637b4d98. The base table 0x646bb288 instead has the pure-virtual target 0x63acd035 at +0x0c. Ghidra’s on-the-fly decompilation of the 0x637b4d98 path describes a mode-7 helper ending in FUN_637bb9bc, not a call to FUN_63ced432 (Evidence ev_247795d00327e032097d26327d462bdf579fac1dc5ca60e31b251d48aeeb6d71).

[Inferred] The listener callback does not close the chain: its entry’s object pointer is data-driven, and no static registration or callback edge identifies it as the controller object or proves that its vptr is either target table. The callback remains a lead, not a resolved caller.

[Proven-from-firmware] FUN_6394fc24 directly calls FUN_6394f350, whose relevant branch dispatches FUN_63936584 and later publishes the source block. The available static evidence does not connect that route’s param_1 to the controller parameter used by FUN_63ced0d0. The route’s unresolved listener target and FUN_6394fc24’s unresolved incoming registration path are the missing object edges.

## Mode-ID lookup harness

[Proven-from-firmware] hook_harness.py now executes the real Thumb bytes at FUN_63ced10a, FUN_63ced106, and FUN_63cecfe6 in Unicorn. It maps the pinned M3K2_20261208T025348Z_context fixture at 0x641fec38, calls the two firmware getters to obtain the ID-list pointer 0x63e20978 and bound 47, then runs the firmware’s bounded linear search with mode ID 7. The result is row 19. No rt_t14 row is supplied to this lookup.

[Proven-from-firmware] The harness passed 18 gates, including the new firmware-byte contract, live-context getter results, and executed 7-to-19 lookup gates. This establishes the selector mapping in emulation from firmware code and the named context; it does not establish that the camera executed the producer.

## Evidence limits

[Inferred] This is a static/emulated result, not execution evidence. It cannot show that FUN_63ced432 runs for 4K24, that the producer’s output becomes the block FUN_638e4814 publishes, or that the logged path runs on a camera. The Stage C log is still required for those runtime claims.

[Proven-from-firmware] The dispatch negative is bounded to vdispatch’s anchored CFG spans in functions.json, with each function limited to 0x10000 bytes. Its receiver model tracks known object offsets and selected stack/PIC flows; it cannot see computed branches or all data-driven dispatch and callback registration.

[Proven-from-firmware] The GOT negative is bounded to gotxref.py’s resolved PIC-base slot loads; that tool finds loaders, not virtual dispatchers, and skips functions larger than 0x8000 bytes. Ghidra’s empty direct-caller results cover resolved direct references only. These results do not rule out runtime-registered callbacks, computed targets, or data-driven dispatch.

[Inferred] No firmware bytes were modified, no camera or service-mode action was taken, no waveNN.py or FINDINGS.md section was added, and no commit was made.

## Full gate suite results

[Proven-from-firmware] The section-6 wave selftests passed: wave40 47/47, wave45 25/25, wave47 16/16, wave48 34/34, wave49 34/34, wave50 32/32, wave51 22/22, wave52 29/29, wave53 15/15, wave54 35/35, and wave55 21/21.

[Proven-from-firmware] The required newer wave selftests passed: wave56 35/35, wave57 17/17, wave58 18/18, wave59 42/42, and wave60 34/34.

[Proven-from-firmware] The Linux helper selftests passed: `rt_table.py` 37 checks, `diff_dump.py` 3 checks, and `extract_result.py` 6 checks; each printed its `SELFTEST PASS` summary.

[Proven-from-firmware] `windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` exited 0 and reported 0 failed; its output contained 286 `pass` status lines.

[Proven-from-firmware] The analysis-specific gates passed: `trace_rt_t14_selector.py` 62/62 (including the exhaustive virtual-dispatch and R15 gates g60–g62), `hook_harness.py` 18/18, `vdispatch.py` 8 checks, and `gotxref.py` 6 checks.

[Inferred] During development, the first run of trace gates g61 and g62 was red because their new assertions used incorrect expected bytes/offsets. Disassembly and raw firmware bytes showed constructor instructions at 0x637b234c and 0x637b234e, and wrapper bytes `5c 6a` at 0x63ced0d4. I corrected those expectations to the observed firmware bytes; the final trace run passed 62/62. No gate condition was weakened.

## Appendix A — all anchored slot +0x24 sites

[Proven-from-firmware] Appendix A is generated from the same vdispatch anchored-CFG scan used by gate g60. The receiver column is the scanner’s symbolic model, not a runtime observation; only the controller-table filter and saved evidence above identify the producer-relevant receiver.

| Tag | Function | BLX site | Receiver model | Function/table hint |
|---|---:|---:|---|---|
| [Proven-from-firmware] | 0x635e3100 | 0x635e310e | mem[0x6475a218] + 0x14; vptr-load 0x635e310a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635e6e78 | 0x635e6ec0 | ret(0x635e5954)@0x635e6eb4 + 0x0; vptr-load 0x635e6eba | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ea410 | 0x635ea454 | ret(0x63a1686c)@0x635ea44a + 0x0; vptr-load 0x635ea450 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635eaa58 | 0x635eaa84 | ret(0x63a1686c)@0x635eaa7a + 0x0; vptr-load 0x635eaa80 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ec364 | 0x635ec394 | ret(0x63a1686c)@0x635ec38a + 0x0; vptr-load 0x635ec390 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ec4fc | 0x635ec52c | ret(0x63a1686c)@0x635ec522 + 0x0; vptr-load 0x635ec528 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ec690 | 0x635ec6c0 | ret(0x63a1686c)@0x635ec6b6 + 0x0; vptr-load 0x635ec6bc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ec7ac | 0x635ec7d4 | ret(0x63a1686c)@0x635ec7ca + 0x0; vptr-load 0x635ec7d0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ecfc8 | 0x635ecff2 | ret(0x63a1686c)@0x635ecfe8 + 0x0; vptr-load 0x635ecfee | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ed33c | 0x635ed370 | ret(0x63a1686c)@0x635ed366 + 0x0; vptr-load 0x635ed36c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ed520 | 0x635ed53e | ret(0x63a1686c)@0x635ed534 + 0x0; vptr-load 0x635ed53a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635ef55c | 0x635ef58a | ret(0x63a1686c)@0x635ef580 + 0x0; vptr-load 0x635ef586 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f11b0 | 0x635f11f0 | ret(0x63a1686c)@0x635f11e6 + 0x0; vptr-load 0x635f11ec | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f12fc | 0x635f1330 | ret(0x63a1686c)@0x635f1326 + 0x0; vptr-load 0x635f132c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f12fc | 0x635f1354 | ret(0x63a1686c)@0x635f134a + 0x0; vptr-load 0x635f1350 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f23a4 | 0x635f23cc | ret(0x63a1686c)@0x635f23c2 + 0x0; vptr-load 0x635f23c8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f2410 | 0x635f2438 | ret(0x63a1686c)@0x635f242e + 0x0; vptr-load 0x635f2434 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f31d8 | 0x635f31fa | ret(0x63a1686c)@0x635f31f0 + 0x0; vptr-load 0x635f31f6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f3238 | 0x635f325a | ret(0x63a1686c)@0x635f3250 + 0x0; vptr-load 0x635f3256 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f3304 | 0x635f336e | ret(0x63a1686c)@0x635f3364 + 0x0; vptr-load 0x635f336a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f3d94 | 0x635f3dbe | ret(0x63a1686c)@0x635f3db4 + 0x0; vptr-load 0x635f3dba | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f3dcc | 0x635f3df6 | ret(0x63a1686c)@0x635f3dec + 0x0; vptr-load 0x635f3df2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f547c | 0x635f54da | ret(0x63a1686c)@0x635f54d0 + 0x0; vptr-load 0x635f54d6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f54ec | 0x635f5536 | ret(0x63a1686c)@0x635f552c + 0x0; vptr-load 0x635f5532 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f5548 | 0x635f5592 | ret(0x63a1686c)@0x635f5588 + 0x0; vptr-load 0x635f558e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f55a4 | 0x635f5602 | ret(0x63a1686c)@0x635f55f8 + 0x0; vptr-load 0x635f55fe | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f5f94 | 0x635f5ff2 | ret(0x63a1686c)@0x635f5fe8 + 0x0; vptr-load 0x635f5fee | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f6004 | 0x635f604e | ret(0x63a1686c)@0x635f6044 + 0x0; vptr-load 0x635f604a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f6060 | 0x635f60aa | ret(0x63a1686c)@0x635f60a0 + 0x0; vptr-load 0x635f60a6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f60bc | 0x635f611a | ret(0x63a1686c)@0x635f6110 + 0x0; vptr-load 0x635f6116 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f6aac | 0x635f6b0a | ret(0x63a1686c)@0x635f6b00 + 0x0; vptr-load 0x635f6b06 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f6b1c | 0x635f6b66 | ret(0x63a1686c)@0x635f6b5c + 0x0; vptr-load 0x635f6b62 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f6b78 | 0x635f6bc2 | ret(0x63a1686c)@0x635f6bb8 + 0x0; vptr-load 0x635f6bbe | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f6bd4 | 0x635f6c32 | ret(0x63a1686c)@0x635f6c28 + 0x0; vptr-load 0x635f6c2e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f7cdc | 0x635f7ddc | ret(0x63a1686c)@0x635f7dd2 + 0x0; vptr-load 0x635f7dd8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f8084 | 0x635f8136 | ret(0x63a1686c)@0x635f812c + 0x0; vptr-load 0x635f8132 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f8160 | 0x635f81aa | ret(0x63a1686c)@0x635f81a0 + 0x0; vptr-load 0x635f81a6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f81d4 | 0x635f821e | ret(0x63a1686c)@0x635f8214 + 0x0; vptr-load 0x635f821a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f8230 | 0x635f82c6 | ret(0x63a1686c)@0x635f82bc + 0x0; vptr-load 0x635f82c2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f9200 | 0x635f9268 | ret(0x63a1686c)@0x635f925e + 0x0; vptr-load 0x635f9264 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f927c | 0x635f92c6 | ret(0x63a1686c)@0x635f92bc + 0x0; vptr-load 0x635f92c2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f92d8 | 0x635f9322 | ret(0x63a1686c)@0x635f9318 + 0x0; vptr-load 0x635f931e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f9334 | 0x635f9392 | ret(0x63a1686c)@0x635f9388 + 0x0; vptr-load 0x635f938e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f9d74 | 0x635f9dbe | ret(0x63a1686c)@0x635f9db4 + 0x0; vptr-load 0x635f9dba | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635f9dd0 | 0x635f9e1e | ret(0x63a1686c)@0x635f9e14 + 0x0; vptr-load 0x635f9e1a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fa070 | 0x635fa0ba | ret(0x63a1686c)@0x635fa0b0 + 0x0; vptr-load 0x635fa0b6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fa0cc | 0x635fa11a | ret(0x63a1686c)@0x635fa110 + 0x0; vptr-load 0x635fa116 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fa67c | 0x635fa6d0 | ret(0x63a1686c)@0x635fa6c6 + 0x0; vptr-load 0x635fa6cc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fa6e4 | 0x635fa72e | ret(0x63a1686c)@0x635fa724 + 0x0; vptr-load 0x635fa72a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fa740 | 0x635fa78a | ret(0x63a1686c)@0x635fa780 + 0x0; vptr-load 0x635fa786 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fa79c | 0x635fa7f0 | ret(0x63a1686c)@0x635fa7e6 + 0x0; vptr-load 0x635fa7ec | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fb184 | 0x635fb1d8 | ret(0x63a1686c)@0x635fb1ce + 0x0; vptr-load 0x635fb1d4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fb1ec | 0x635fb236 | ret(0x63a1686c)@0x635fb22c + 0x0; vptr-load 0x635fb232 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fb248 | 0x635fb292 | ret(0x63a1686c)@0x635fb288 + 0x0; vptr-load 0x635fb28e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fb2a4 | 0x635fb2f8 | ret(0x63a1686c)@0x635fb2ee + 0x0; vptr-load 0x635fb2f4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fbc88 | 0x635fbcdc | ret(0x63a1686c)@0x635fbcd2 + 0x0; vptr-load 0x635fbcd8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fbcf0 | 0x635fbd3a | ret(0x63a1686c)@0x635fbd30 + 0x0; vptr-load 0x635fbd36 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fbd4c | 0x635fbd96 | ret(0x63a1686c)@0x635fbd8c + 0x0; vptr-load 0x635fbd92 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fbda8 | 0x635fbdfc | ret(0x63a1686c)@0x635fbdf2 + 0x0; vptr-load 0x635fbdf8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fc78c | 0x635fc7e0 | ret(0x63a1686c)@0x635fc7d6 + 0x0; vptr-load 0x635fc7dc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fc7f4 | 0x635fc83e | ret(0x63a1686c)@0x635fc834 + 0x0; vptr-load 0x635fc83a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fc850 | 0x635fc89a | ret(0x63a1686c)@0x635fc890 + 0x0; vptr-load 0x635fc896 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fc8ac | 0x635fc900 | ret(0x63a1686c)@0x635fc8f6 + 0x0; vptr-load 0x635fc8fc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fd294 | 0x635fd2e8 | ret(0x63a1686c)@0x635fd2de + 0x0; vptr-load 0x635fd2e4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fd2fc | 0x635fd346 | ret(0x63a1686c)@0x635fd33c + 0x0; vptr-load 0x635fd342 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fd358 | 0x635fd3aa | ret(0x63a1686c)@0x635fd3a0 + 0x0; vptr-load 0x635fd3a6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x635fd3c8 | 0x635fd424 | ret(0x63a1686c)@0x635fd41a + 0x0; vptr-load 0x635fd420 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63604384 | 0x636043d2 | ret(0x63a1686c)@0x636043c8 + 0x0; vptr-load 0x636043ce | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6360454c | 0x63604652 | ret(0x63a1686c)@0x63604648 + 0x0; vptr-load 0x6360464e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63604684 | 0x636046d2 | ret(0x63a1686c)@0x636046c8 + 0x0; vptr-load 0x636046ce | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63604850 | 0x63604974 | ret(0x63a1686c)@0x6360496a + 0x0; vptr-load 0x63604970 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x636049a8 | 0x63604a48 | ret(0x63a1686c)@0x63604a3e + 0x0; vptr-load 0x63604a44 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63604b1c | 0x63604bbe | ret(0x63a1686c)@0x63604bb4 + 0x0; vptr-load 0x63604bba | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63604c90 | 0x63604d20 | ret(0x63a1686c)@0x63604d16 + 0x0; vptr-load 0x63604d1c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63604e14 | 0x63604e6e | ret(0x63a1686c)@0x63604e64 + 0x0; vptr-load 0x63604e6a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63605300 | 0x63605322 | ret(0x63a1686c)@0x63605318 + 0x0; vptr-load 0x6360531e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63606e24 | 0x63606e58 | ret(0x63a1686c)@0x63606e4e + 0x0; vptr-load 0x63606e54 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x636070ec | 0x63607120 | ret(0x63a1686c)@0x63607116 + 0x0; vptr-load 0x6360711c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63607328 | 0x636073c8 | r0@entry + 0x0; vptr-load 0x636073c0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63607894 | 0x63607926 | ret(0x63a1686c)@0x6360791c + 0x0; vptr-load 0x63607922 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6360c4bc | 0x6360c4e8 | ret(0x63a1686c)@0x6360c4de + 0x0; vptr-load 0x6360c4e4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6360c8ec | 0x6360c93a | ret(0x63a1686c)@0x6360c930 + 0x0; vptr-load 0x6360c936 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6360d070 | 0x6360d0be | ret(0x63a1686c)@0x6360d0b4 + 0x0; vptr-load 0x6360d0ba | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6360de68 | 0x6360dec2 | r0@entry + 0x0; vptr-load 0x6360debc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6361af1c | 0x6361af52 | ret(0x63a1686c)@0x6361af48 + 0x0; vptr-load 0x6361af4e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6361b8cc | 0x6361b92e | ret(0x63a1686c)@0x6361b924 + 0x0; vptr-load 0x6361b92a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6361bd5a | 0x6361be0e | ret(0x63a1686c)@0x6361be04 + 0x0; vptr-load 0x6361be0a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6361c0ac | 0x6361c13a | ret(0x63a1686c)@0x6361c130 + 0x0; vptr-load 0x6361c136 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6361ce7c | 0x6361ceb6 | ret(0x63a1686c)@0x6361ceac + 0x0; vptr-load 0x6361ceb2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6367e260 | 0x6367e2b0 | r0@entry + 0x8; vptr-load 0x6367e2ac | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x636c89cc | 0x636c89fa | r0@entry + 0x0; vptr-load 0x636c89f4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x636d73f0 | 0x636d73f8 | r0@entry + 0x0; vptr-load 0x636d73f0 | classes: none; table_vas: 0x646a9bb0, 0x646a9be8, 0x646a9c20, 0x646a9c58, 0x646a9c90, 0x646a9cc8, 0x646a9d00 |
| [Proven-from-firmware] | 0x63705338 | 0x637053f2 | ret(0x63c8f94a)@0x637053c8 + 0x0; vptr-load 0x637053e0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63705470 | 0x6370552a | ret(0x63c8f94a)@0x63705500 + 0x0; vptr-load 0x63705518 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63708110 | 0x63708144 | ret(0x63c977cc)@0x63708136 + 0x0; vptr-load 0x6370813e | classes: N4tcub23TCRunModeChangeRejectorE; table_vas: none |
| [Proven-from-firmware] | 0x637088b8 | 0x63708924 | ret(0x63c8f94a)@0x63708906 + 0x0; vptr-load 0x63708916 | classes: N4tcub13TCRunInitModeE, N4tcub19AttrUpdateTCRunModeE, N4tcub19WaitForBackupTcModeE, N4tcub23TCRunInitModeWithTcMenuE, N4tcub24BackupTcUnprocessingModeE; table_vas: 0x646ad2a0, 0x646ad310, 0x646ad380, 0x646ad458, 0x646ad4c8 |
| [Proven-from-firmware] | 0x63708940 | 0x637089a8 | ret(0x63c8f94a)@0x6370898a + 0x0; vptr-load 0x6370899a | classes: N4tcub13TCRunInitModeE, N4tcub19AttrUpdateTCRunModeE, N4tcub19WaitForBackupTcModeE, N4tcub24BackupTcUnprocessingModeE; table_vas: 0x646ad310, 0x646ad380, 0x646ad458, 0x646ad4c8 |
| [Proven-from-firmware] | 0x63712d14 | 0x63712d84 | ret-indirect@0x63712d78 + 0x0; vptr-load 0x63712d7a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63713ad4 | 0x63713afa | ret(0x63c8f94a)@0x63713ae0 + 0x0; vptr-load 0x63713aec | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x637166f4 | 0x63716706 | r1@entry + 0x0; vptr-load 0x63716700 | classes: N4tcub3pin20DisconnectedPinStateE; table_vas: none |
| [Proven-from-firmware] | 0x637198f0 | 0x6371998a | r0@entry + 0x0; vptr-load 0x63719982 | classes: N4tcub6regene19RegeneProcessorImplE, N4tcub6regene23AbstructRegeneProcessorE; table_vas: 0x646b2770, 0x646b27b0 |
| [Proven-from-firmware] | 0x6371a7a0 | 0x6371a89a | ret(0x63c8f94a)@0x6371a886 + 0x0; vptr-load 0x6371a890 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6371b744 | 0x6371b8a2 | r0@entry + 0x0; vptr-load 0x6371b898 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6371c3c4 | 0x6371c45a | ret(0x63c8f94a)@0x6371c440 + 0x0; vptr-load 0x6371c44a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6371cd38 | 0x6371cd46 | ret(0x6370f6b4)@0x6371cd3c + 0x0; vptr-load 0x6371cd40 | classes: N4tcub20SysVMsgProcessorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63730e80 | 0x63730eae | r1@entry + 0x0; vptr-load 0x63730ea6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63732724 | 0x63732de8 | ret(0x63752214)@0x63732db8 + 0x0; vptr-load 0x63732de4 | classes: N3VDF24VdfInputReleasePinAndMemE; table_vas: none |
| [Proven-from-firmware] | 0x63732724 | 0x63732e72 | ret(0x63752214)@0x63732e42 + 0x0; vptr-load 0x63732e6e | classes: N3VDF24VdfInputReleasePinAndMemE; table_vas: none |
| [Proven-from-firmware] | 0x63735dcc | 0x63735df6 | r0@entry + 0x0; vptr-load 0x63735dec | classes: N3VDF20VdfInputCmdUpdateOsdE; table_vas: none |
| [Proven-from-firmware] | 0x637376b4 | 0x63737b94 | ret(0x63752214)@0x63737a6a + 0x0; vptr-load 0x63737b90 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63737c24 | 0x63738406 | ret(0x63752214)@0x6373836e + 0x0; vptr-load 0x63738402 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63747aac | 0x63747ada | r0@entry + 0x0; vptr-load 0x63747acc | classes: N3VDF21VdfSrvcDrawOsdManagerE; table_vas: none |
| [Proven-from-firmware] | 0x63747d84 | 0x63747dce | r0@entry + 0x0; vptr-load 0x63747dc4 | classes: N3VDF35VdfSrvcDrawOsdProcessorDoubleBufferE; table_vas: none |
| [Proven-from-firmware] | 0x63754bfc | 0x63754c34 | r2@entry + 0x0; vptr-load 0x63754c28 | classes: N3VDF13SystemCmdSysvE; table_vas: none |
| [Proven-from-firmware] | 0x63754bfc | 0x63755362 | r1@entry + 0x0; vptr-load 0x63755350 | classes: N3VDF13SystemCmdSysvE; table_vas: none |
| [Proven-from-firmware] | 0x63754bfc | 0x63755498 | r1@entry + 0x0; vptr-load 0x63755488 | classes: N3VDF13SystemCmdSysvE; table_vas: none |
| [Proven-from-firmware] | 0x63756328 | 0x637565fc | r1@entry + 0x0; vptr-load 0x637565d8 | classes: N3VEF19PathProcessColorbarE; table_vas: none |
| [Proven-from-firmware] | 0x637569a8 | 0x63756adc | r1@entry + 0x0; vptr-load 0x63756abc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x637569a8 | 0x63756aee | r1@entry + 0x0; vptr-load 0x63756ade | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x637569a8 | 0x63756b00 | r1@entry + 0x0; vptr-load 0x63756af0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6375c114 | 0x6375c1e2 | r1@entry + 0x0; vptr-load 0x6375c1d8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6375c114 | 0x6375c1fe | r1@entry + 0x0; vptr-load 0x6375c1ee | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6375c114 | 0x6375c242 | r1@entry + 0x0; vptr-load 0x6375c23c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6375cf60 | 0x6375d088 | r1@entry + 0x0; vptr-load 0x6375d07e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6375cf60 | 0x6375d09c | r1@entry + 0x0; vptr-load 0x6375d08a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6375cf60 | 0x6375d0b0 | r1@entry + 0x0; vptr-load 0x6375d09e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63761614 | 0x6376166e | ret(0x63cc6b58)@0x63761620 + 0x0; vptr-load 0x63761664 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761614 | 0x637616b4 | r0@entry + 0x0; vptr-load 0x637616a2 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761614 | 0x63761798 | r0@entry + 0x0; vptr-load 0x6376178e | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761ac2 | ret(0x63cc6b58)@0x63761a58 + 0x0; vptr-load 0x63761ab6 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761c22 | r0@entry + 0x0; vptr-load 0x63761c18 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761c30 | ret(0x63cc6b58)@0x63761a58 + 0x0; vptr-load 0x63761c24 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761c5c | ret(0x63cc6b58)@0x63761a58 + 0x0; vptr-load 0x63761c4e | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761cee | r0@entry + 0x0; vptr-load 0x63761ce2 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761d14 | r0@entry + 0x0; vptr-load 0x63761d04 | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x63761a4c | 0x63761dc8 | r0@entry + 0x0; vptr-load 0x63761dbe | classes: N3VEF21VefEffectCmdSetEffectE; table_vas: none |
| [Proven-from-firmware] | 0x637686bc | 0x637686ca | mem[0x641ea7a0] + 0x0; vptr-load 0x637686c6 | classes: N3VEF10MapManagerE; table_vas: none |
| [Proven-from-firmware] | 0x6383fcf0 | 0x6383fdaa | mem[0x642b4a8c] + 0x0; vptr-load 0x6383fda6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x6383fcf0 | 0x6383fedc | mem[0x642b4a8c] + 0x0; vptr-load 0x6383fed8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a039fc | 0x63a03a40 | r0@entry + 0x318; vptr-load 0x63a03a3c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a15d38 | 0x63a15d82 | ret(0x63d69b2c)@0x63a15d78 + 0x0; vptr-load 0x63a15d7e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a15d98 | 0x63a15dce | ret(0x63d69b2c)@0x63a15dc4 + 0x0; vptr-load 0x63a15dca | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a15ddc | 0x63a15f38 | ret(0x63d69b2c)@0x63a15f2e + 0x0; vptr-load 0x63a15f34 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a15f44 | 0x63a1609e | ret(0x63d69b2c)@0x63a16094 + 0x0; vptr-load 0x63a1609a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a160ac | 0x63a160cc | ret(0x63d69b2c)@0x63a160c2 + 0x0; vptr-load 0x63a160c8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a160ec | 0x63a1610c | ret(0x63d69b2c)@0x63a16102 + 0x0; vptr-load 0x63a16108 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a1612c | 0x63a1617e | ret(0x63d69b2c)@0x63a16174 + 0x0; vptr-load 0x63a1617a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a16198 | 0x63a161ea | ret(0x63d69b2c)@0x63a161e0 + 0x0; vptr-load 0x63a161e6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a16204 | 0x63a16256 | ret(0x63d69b2c)@0x63a1624c + 0x0; vptr-load 0x63a16252 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a16270 | 0x63a162c2 | ret(0x63d69b2c)@0x63a162b8 + 0x0; vptr-load 0x63a162be | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a162dc | 0x63a1630e | ret(0x63d69b2c)@0x63a16304 + 0x0; vptr-load 0x63a1630a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a18b14 | 0x63a18b34 | ret(0x63d69b2c)@0x63a18b2a + 0x0; vptr-load 0x63a18b30 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a31adc | 0x63a31c3c | r0@entry + 0x0; vptr-load 0x63a31c28 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a37aec | 0x63a37af4 | r0@entry + 0x0; vptr-load 0x63a37aec | classes: none; table_vas: 0x646bf168, 0x646bf1c8, 0x646bf230 |
| [Proven-from-firmware] | 0x63a3c144 | 0x63a3c2a2 | r0@entry + 0x0; vptr-load 0x63a3c28e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a3c3d0 | 0x63a3c52c | r0@entry + 0x0; vptr-load 0x63a3c518 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a3c674 | 0x63a3c9ac | r0@entry + 0x0; vptr-load 0x63a3c998 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a3cc38 | 0x63a3cdb2 | r0@entry + 0x0; vptr-load 0x63a3cd9c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a3e200 | 0x63a3e4f6 | r0@entry + 0x0; vptr-load 0x63a3e4e2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a3ea14 | 0x63a3ec12 | r0@entry + 0x0; vptr-load 0x63a3ebfe | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a468c4 | 0x63a468f2 | r0@entry + 0x8; vptr-load 0x63a468ec | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a468fc | 0x63a46934 | r0@entry + 0x8; vptr-load 0x63a46930 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a4693c | 0x63a469b8 | r0@entry + 0x8; vptr-load 0x63a469b0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a469d4 | 0x63a46a1e | r0@entry + 0x8; vptr-load 0x63a46a1a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a46a28 | 0x63a46b06 | r0@entry + 0x8; vptr-load 0x63a46b02 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a46b1c | 0x63a46b54 | r0@entry + 0x8; vptr-load 0x63a46b50 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63a46b5c | 0x63a46b94 | r0@entry + 0x8; vptr-load 0x63a46b90 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63aaa6d4 | 0x63aaa6f8 | r0@entry + 0x0; vptr-load 0x63aaa6f0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63aab01c | 0x63aab052 | r1@entry + 0x0; vptr-load 0x63aab04c | classes: N15NS_SCALAR_INFRA25ScalarInfraPathCmdSetPathE; table_vas: none |
| [Proven-from-firmware] | 0x63aaf598 | 0x63aaf5b6 | r0@entry + 0x0; vptr-load 0x63aaf5b0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ab8210 | 0x63ab82fc | r2@entry + 0x0; vptr-load 0x63ab82f6 | classes: N15NS_SCALAR_INFRA14SystemCmdDebugE; table_vas: none |
| [Proven-from-firmware] | 0x63ac12f8 | 0x63ac14b0 | ret(0x63ac12b4)@0x63ac130c + 0x0; vptr-load 0x63ac14a6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ac1644 | 0x63ac17fc | ret(0x63ac1600)@0x63ac1658 + 0x0; vptr-load 0x63ac17f2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63aca558 | 0x63aca562 | r0@entry + 0x0; vptr-load 0x63aca558 | classes: St13basic_filebufIcSt11char_traitsIcEE, St15basic_streambufIcSt11char_traitsIcEE; table_vas: 0x63dd63a0, 0x63dd66c8 |
| [Proven-from-firmware] | 0x63b324f4 | 0x63b32540 | r0@entry + 0x0; vptr-load 0x63b3253a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63b3b03c | 0x63b3b19c | r0@entry + 0x4; vptr-load 0x63b3b198 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0e5a2 | 0x63c0e5da | ret(0x63a1686c)@0x63c0e5d0 + 0x0; vptr-load 0x63c0e5d6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0e5a2 | 0x63c0e5fc | ret(0x63a1686c)@0x63c0e5f2 + 0x0; vptr-load 0x63c0e5f8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0ede2 | 0x63c0ee0c | ret(0x63a1686c)@0x63c0ee02 + 0x0; vptr-load 0x63c0ee08 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0ef1a | 0x63c0ef3e | ret(0x63a1686c)@0x63c0ef34 + 0x0; vptr-load 0x63c0ef3a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0f174 | 0x63c0f1a4 | ret(0x63a1686c)@0x63c0f19a + 0x0; vptr-load 0x63c0f1a0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0f240 | 0x63c0f26a | ret(0x63a1686c)@0x63c0f260 + 0x0; vptr-load 0x63c0f266 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c0f498 | 0x63c0f4c2 | ret(0x63a1686c)@0x63c0f4b8 + 0x0; vptr-load 0x63c0f4be | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c10070 | 0x63c10096 | ret(0x63a1686c)@0x63c1008c + 0x0; vptr-load 0x63c10092 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c100ae | 0x63c100d4 | ret(0x63a1686c)@0x63c100ca + 0x0; vptr-load 0x63c100d0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c10798 | 0x63c107c2 | ret(0x63a1686c)@0x63c107b8 + 0x0; vptr-load 0x63c107be | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c10822 | 0x63c10842 | ret(0x63a1686c)@0x63c10838 + 0x0; vptr-load 0x63c1083e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1084a | 0x63c10880 | ret(0x63a1686c)@0x63c10876 + 0x0; vptr-load 0x63c1087c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c10888 | 0x63c108aa | ret(0x63a1686c)@0x63c108a0 + 0x0; vptr-load 0x63c108a6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c10c4e | 0x63c10c7a | ret(0x63a1686c)@0x63c10c70 + 0x0; vptr-load 0x63c10c76 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c11148 | 0x63c11172 | ret(0x63a1686c)@0x63c11168 + 0x0; vptr-load 0x63c1116e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c11320 | 0x63c1135a | ret(0x63a1686c)@0x63c11350 + 0x0; vptr-load 0x63c11356 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c113da | 0x63c113f2 | ret(0x63a1686c)@0x63c113e8 + 0x0; vptr-load 0x63c113ee | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1152e | 0x63c1155a | ret(0x63a1686c)@0x63c11550 + 0x0; vptr-load 0x63c11556 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c115ea | 0x63c11602 | ret(0x63a1686c)@0x63c115f8 + 0x0; vptr-load 0x63c115fe | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c119a8 | 0x63c119fe | ret(0x63a1686c)@0x63c119f4 + 0x0; vptr-load 0x63c119fa | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1207e | 0x63c120a6 | ret(0x63a1686c)@0x63c1209c + 0x0; vptr-load 0x63c120a2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c123b4 | 0x63c123e0 | ret(0x63a1686c)@0x63c123d6 + 0x0; vptr-load 0x63c123dc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c12508 | 0x63c1253a | ret(0x63a1686c)@0x63c12530 + 0x0; vptr-load 0x63c12536 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c12750 | 0x63c1277e | ret(0x63a1686c)@0x63c12774 + 0x0; vptr-load 0x63c1277a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c13dce | 0x63c13df4 | ret(0x63a1686c)@0x63c13dea + 0x0; vptr-load 0x63c13df0 | classes: none; table_vas: 0x646a4858, 0x646a4880, 0x646a48a8, 0x646a48d0, 0x646a48f8, 0x646a4920, 0x646a4948 |
| [Proven-from-firmware] | 0x63c13eae | 0x63c13ef4 | ret(0x63a1686c)@0x63c13eea + 0x0; vptr-load 0x63c13ef0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1418a | 0x63c141aa | r0@entry + 0x0; vptr-load 0x63c141a0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c141c2 | 0x63c141f2 | ret(0x63a1686c)@0x63c141e8 + 0x0; vptr-load 0x63c141ee | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c14226 | 0x63c14256 | ret(0x63a1686c)@0x63c1424c + 0x0; vptr-load 0x63c14252 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c14372 | 0x63c143b4 | ret(0x63a1686c)@0x63c143aa + 0x0; vptr-load 0x63c143b0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c14ade | 0x63c14ae4 | r0@entry + 0x0; vptr-load 0x63c14ae0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c15078 | 0x63c15094 | r0@entry + 0x0; vptr-load 0x63c1508c | classes: none; table_vas: 0x646a4bf8, 0x646a4c50, 0x646a4ca8, 0x646a4d00, 0x646a4d58, 0x646a4db0, 0x646a4e08, 0x646a4e60, 0x646a4ec0 |
| [Proven-from-firmware] | 0x63c15e42 | 0x63c15e48 | r0@entry + 0x0; vptr-load 0x63c15e44 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c15f1e | 0x63c15f60 | ret(0x63a1686c)@0x63c15f56 + 0x0; vptr-load 0x63c15f5c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c15f7e | 0x63c15f84 | r0@entry + 0x0; vptr-load 0x63c15f80 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16106 | 0x63c1612c | ret(0x63a1686c)@0x63c16122 + 0x0; vptr-load 0x63c16128 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c162d6 | 0x63c162fc | ret(0x63a1686c)@0x63c162f2 + 0x0; vptr-load 0x63c162f8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1631a | 0x63c16320 | r0@entry + 0x0; vptr-load 0x63c1631c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16412 | 0x63c16454 | ret(0x63a1686c)@0x63c1644a + 0x0; vptr-load 0x63c16450 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16472 | 0x63c16478 | r0@entry + 0x0; vptr-load 0x63c16474 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16632 | 0x63c16658 | ret(0x63a1686c)@0x63c1664e + 0x0; vptr-load 0x63c16654 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16852 | 0x63c16878 | ret(0x63a1686c)@0x63c1686e + 0x0; vptr-load 0x63c16874 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16896 | 0x63c1689c | r0@entry + 0x0; vptr-load 0x63c16898 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1698a | 0x63c169d4 | ret(0x63a1686c)@0x63c169ca + 0x0; vptr-load 0x63c169d0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16ab0 | 0x63c16ad6 | ret(0x63a1686c)@0x63c16acc + 0x0; vptr-load 0x63c16ad2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16b72 | 0x63c16b78 | r0@entry + 0x0; vptr-load 0x63c16b74 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16c86 | 0x63c16cc8 | ret(0x63a1686c)@0x63c16cbe + 0x0; vptr-load 0x63c16cc4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16cfa | 0x63c16d20 | ret(0x63a1686c)@0x63c16d16 + 0x0; vptr-load 0x63c16d1c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16e76 | 0x63c16e7e | r0@entry + 0x0; vptr-load 0x63c16e76 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c16e76 | 0x63c16e86 | r0@entry + 0x0; vptr-load 0x63c16e80 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c17066 | 0x63c17094 | ret(0x63a1686c)@0x63c1708a + 0x0; vptr-load 0x63c17090 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1743e | 0x63c1745e | ret(0x63a1686c)@0x63c17454 + 0x0; vptr-load 0x63c1745a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c174d8 | 0x63c174fe | ret(0x63a1686c)@0x63c174f4 + 0x0; vptr-load 0x63c174fa | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c17510 | 0x63c17532 | ret(0x63a1686c)@0x63c17528 + 0x0; vptr-load 0x63c1752e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c175e2 | 0x63c17622 | ret(0x63a1686c)@0x63c17618 + 0x0; vptr-load 0x63c1761e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c17636 | 0x63c17656 | ret(0x63a1686c)@0x63c1764c + 0x0; vptr-load 0x63c17652 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c179a8 | 0x63c179cc | ret(0x63a1686c)@0x63c179c2 + 0x0; vptr-load 0x63c179c8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1a72e | 0x63c1a74e | ret(0x63a1686c)@0x63c1a744 + 0x0; vptr-load 0x63c1a74a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1a7f6 | 0x63c1a820 | ret(0x63a1686c)@0x63c1a816 + 0x0; vptr-load 0x63c1a81c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c1a82e | 0x63c1a854 | ret(0x63a1686c)@0x63c1a84a + 0x0; vptr-load 0x63c1a850 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c299b6 | 0x63c299d0 | r0@entry + 0x8; vptr-load 0x63c299cc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c3c72c | 0x63c3c744 | r0@entry + 0x8; vptr-load 0x63c3c740 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c57b90 | 0x63c57b9a | r0@entry + 0xc; vptr-load 0x63c57b96 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c5d226 | 0x63c5d22e | r0@entry + 0xc; vptr-load 0x63c5d22a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c81896 | 0x63c818f0 | r0@entry + 0x0; vptr-load 0x63c818e8 | classes: none; table_vas: 0x646aa328, 0x646aa358, 0x646aa390, 0x646aa3c8, 0x646aa400, 0x646aa430, 0x646aa460 |
| [Proven-from-firmware] | 0x63c83710 | 0x63c83718 | r0@entry + 0x0; vptr-load 0x63c83710 | classes: N8TanzTool13LimitedEndBufE, N8TanzTool3AplE, N8TanzTool3CamE, N8TanzTool3JpgE, N8TanzTool3PfrE, N8TanzTool3RchE, N8TanzTool3RcvE, N8TanzTool3RdcE, N8TanzTool3SpcE, N8TanzTool3SrcE, N8TanzTool6BaseIpE, N8TanzTool6EndBufE, N8TanzTool7DummyIpE, N8TanzTool8StartBufE, N8TanzTool9EndBufJpgE; table_vas: 0x646aa4c8, 0x646aa528, 0x646aa588, 0x646aa658, 0x646aa6c8, 0x646aa738, 0x646aa798, 0x646aa7f8, 0x646aa860, 0x646aa980, 0x646aaa28, 0x646aaac0, 0x646aab20, 0x646aab80, 0x646aac18 |
| [Proven-from-firmware] | 0x63c83804 | 0x63c8381a | r0@entry + 0x10; vptr-load 0x63c83816 | classes: N8TanzTool3AplE, N8TanzTool3CamE, N8TanzTool3JpgE, N8TanzTool3PfrE, N8TanzTool3RchE, N8TanzTool3RcvE, N8TanzTool3RdcE, N8TanzTool3SrcE, N8TanzTool6BaseIpE, N8TanzTool8StartBufE; table_vas: 0x646aa4c8, 0x646aa528, 0x646aa588, 0x646aa738, 0x646aa798, 0x646aa860, 0x646aaa28, 0x646aaac0, 0x646aab80, 0x646aac18 |
| [Proven-from-firmware] | 0x63c86da8 | 0x63c86dbe | r0@entry + 0x10; vptr-load 0x63c86db0 | classes: N8TanzTool3VfxE; table_vas: none |
| [Proven-from-firmware] | 0x63c86da8 | 0x63c86dd4 | r0@entry + 0x10; vptr-load 0x63c86dc2 | classes: N8TanzTool3VfxE; table_vas: none |
| [Proven-from-firmware] | 0x63c8f6d0 | 0x63c8f738 | r0@entry + 0x0; vptr-load 0x63c8f734 | classes: N4tcub26TC24HzConverterImplementorE, N4tcub26TC25HzConverterImplementorE, N4tcub26TC30HzConverterImplementorE, N4tcub36AbstractTimeCodeConverterImplementorE; table_vas: 0x646ab728, 0x646ab770, 0x646ab7d0, 0x646ab818 |
| [Proven-from-firmware] | 0x63c9011c | 0x63c90142 | ret(0x63c8f94a)@0x63c90122 + 0x0; vptr-load 0x63c90134 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c9094c | 0x63c90974 | ret(0x63701da4)@0x63c9095c + 0x0; vptr-load 0x63c90966 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c90978 | 0x63c9099c | ret(0x63c8f94a)@0x63c9098a + 0x0; vptr-load 0x63c90992 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c90a0c | 0x63c90a30 | ret(0x63c8f94a)@0x63c90a1e + 0x0; vptr-load 0x63c90a26 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c90af6 | 0x63c90b4a | ret(0x63c8f94a)@0x63c90b36 + 0x0; vptr-load 0x63c90b3e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c90b94 | 0x63c90c02 | ret(0x63c8f94a)@0x63c90bde + 0x0; vptr-load 0x63c90bf0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c90b94 | 0x63c90c2c | ret(0x63c8f94a)@0x63c90c10 + 0x0; vptr-load 0x63c90c1e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c90c54 | 0x63c90c86 | ret(0x63c8f94a)@0x63c90c74 + 0x0; vptr-load 0x63c90c7c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c914d0 | 0x63c9151a | ret(0x63c8f94a)@0x63c914f8 + 0x0; vptr-load 0x63c91506 | classes: N4tcub18DateTimeModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c9158c | 0x63c91600 | ret(0x63c8f94a)@0x63c915d8 + 0x0; vptr-load 0x63c915ec | classes: N4tcub18DateTimeModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c9186e | 0x63c91876 | r0@entry + 0x0; vptr-load 0x63c9186e | classes: N4tcub30DateTimeModeChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c91a46 | 0x63c91a4e | r0@entry + 0xc; vptr-load 0x63c91a4a | classes: N4tcub32DateTimeModeChangeMediatorLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c91a6a | 0x63c91a84 | r0@entry + 0x0; vptr-load 0x63c91a80 | classes: N4tcub32DateTimeModeChangeMediatorLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c923b8 | 0x63c923ee | ret(0x63c8f94a)@0x63c923ce + 0x0; vptr-load 0x63c923de | classes: N4tcub4fifo22RecTC24HzScanRegistrarE; table_vas: none |
| [Proven-from-firmware] | 0x63c923f2 | 0x63c92428 | ret(0x63c8f94a)@0x63c92408 + 0x0; vptr-load 0x63c92418 | classes: N4tcub4fifo22RecTC24HzScanRegistrarE; table_vas: none |
| [Proven-from-firmware] | 0x63c9243e | 0x63c92474 | ret(0x63c8f94a)@0x63c92454 + 0x0; vptr-load 0x63c92464 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c9248a | 0x63c924c0 | ret(0x63c8f94a)@0x63c924a0 + 0x0; vptr-load 0x63c924b0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c924d6 | 0x63c9250c | ret(0x63c8f94a)@0x63c924ec + 0x0; vptr-load 0x63c924fc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c93460 | 0x63c93468 | r0@entry + 0xc; vptr-load 0x63c93464 | classes: N4tcub14TcInModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c9463a | 0x63c946b2 | ret(0x63c8f94a)@0x63c94686 + 0x0; vptr-load 0x63c9469e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c94a86 | 0x63c94ab2 | r0@entry + 0xc; vptr-load 0x63c94aae | classes: N4tcub29TCRunModeChangeMediatorLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c94c0a | 0x63c94c36 | ret(0x63c8f94a)@0x63c94c1a + 0x0; vptr-load 0x63c94c28 | classes: N4tcub29TCRunModeChangeMediatorLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c94e3c | 0x63c94e46 | r1@entry + 0x0; vptr-load 0x63c94e40 | classes: N4tcub18RegeneTCRecRunModeE; table_vas: none |
| [Proven-from-firmware] | 0x63c95270 | 0x63c9527a | r1@entry + 0x0; vptr-load 0x63c95274 | classes: N4tcub18PresetTCRecRunModeE; table_vas: none |
| [Proven-from-firmware] | 0x63c95382 | 0x63c9538a | r0@entry + 0xc; vptr-load 0x63c95386 | classes: N4tcub16MenuMsgPostponerE; table_vas: none |
| [Proven-from-firmware] | 0x63c9547e | 0x63c9548e | ret-indirect@0x63c95486 + 0x0; vptr-load 0x63c9548a | classes: N4tcub14PresetTCRunnerE, N4tcub14RegeneTCRunnerE, N4tcub16AbstractTCRunnerE, N4tcub17PresetTCRecRunnerE, N4tcub18PresetTCFreeRunnerE; table_vas: 0x646add50, 0x646ade48, 0x646adf80, 0x646adfe8, 0x646ae050 |
| [Proven-from-firmware] | 0x63c956fe | 0x63c9572c | r0@entry + 0x4; vptr-load 0x63c95722 | classes: N4tcub9LogFilterE; table_vas: none |
| [Proven-from-firmware] | 0x63c96b22 | 0x63c96b34 | r0@entry + 0x4; vptr-load 0x63c96b30 | classes: N4tcub20TcInModeEventTrackerE; table_vas: none |
| [Proven-from-firmware] | 0x63c96c36 | 0x63c96c5a | r0@entry + 0x4; vptr-load 0x63c96c48 | classes: N4tcub4util14LogWriterProxyE; table_vas: none |
| [Proven-from-firmware] | 0x63c97496 | 0x63c974d8 | ret(0x63c8f94a)@0x63c974b6 + 0x0; vptr-load 0x63c974c4 | classes: N4tcub15TCRunModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c97496 | 0x63c974f2 | ret(0x63c8f94a)@0x63c974dc + 0x0; vptr-load 0x63c974e4 | classes: N4tcub15TCRunModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c97542 | 0x63c97598 | ret(0x63c8f94a)@0x63c97550 + 0x0; vptr-load 0x63c97558 | classes: N4tcub15TCRunModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c975fe | 0x63c9764e | ret(0x63c8f94a)@0x63c9760c + 0x0; vptr-load 0x63c97614 | classes: N4tcub15TCRunModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c97662 | 0x63c976ac | r0@entry + 0xc; vptr-load 0x63c976a6 | classes: N4tcub15TCRunModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c981b8 | 0x63c98200 | ret(0x63c8f94a)@0x63c981c6 + 0x0; vptr-load 0x63c981cc | classes: N4tcub12UBModeLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63c982e6 | 0x63c98312 | r0@entry + 0x4; vptr-load 0x63c98304 | classes: N4tcub4util24DisableDispatchLogWriterE; table_vas: none |
| [Proven-from-firmware] | 0x63c98454 | 0x63c9847e | r1@entry + 0x0; vptr-load 0x63c98468 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c99154 | 0x63c991ae | ret(0x63c8f94a)@0x63c99164 + 0x0; vptr-load 0x63c99172 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c997c4 | 0x63c997e8 | ret(0x63c8f94a)@0x63c997d4 + 0x0; vptr-load 0x63c997dc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c997c4 | 0x63c99808 | ret(0x63c8f94a)@0x63c997f2 + 0x0; vptr-load 0x63c997fc | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c99b1e | 0x63c99b2c | ret(0x63c99b1a)@0x63c99b22 + 0x0; vptr-load 0x63c99b28 | classes: N4tcub22DateTimeRunnerSwitcherE; table_vas: none |
| [Proven-from-firmware] | 0x63c9a46e | 0x63c9a4a6 | ret(0x63c8f94a)@0x63c9a482 + 0x0; vptr-load 0x63c9a496 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c9a59a | 0x63c9a5d2 | ret(0x63c8f94a)@0x63c9a5ae + 0x0; vptr-load 0x63c9a5c2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c9c4f4 | 0x63c9c508 | r1@entry + 0x0; vptr-load 0x63c9c502 | classes: N4tcub4util14Bit24LappedVFCE; table_vas: none |
| [Proven-from-firmware] | 0x63c9c596 | 0x63c9c5a8 | r1@entry + 0x0; vptr-load 0x63c9c5a0 | classes: N4tcub4util14Bit24LappedVFCE; table_vas: none |
| [Proven-from-firmware] | 0x63c9c5d4 | 0x63c9c5e6 | r1@entry + 0x0; vptr-load 0x63c9c5de | classes: N4tcub4util14Bit24LappedVFCE; table_vas: none |
| [Proven-from-firmware] | 0x63c9c612 | 0x63c9c624 | r1@entry + 0x0; vptr-load 0x63c9c61c | classes: N4tcub4util14Bit24LappedVFCE; table_vas: none |
| [Proven-from-firmware] | 0x63c9d342 | 0x63c9d378 | r0@entry + 0x4; vptr-load 0x63c9d36e | classes: N4tcub3log18OsalPrintLogWriterE; table_vas: none |
| [Proven-from-firmware] | 0x63c9e8ca | 0x63c9e908 | r0@entry + 0x4; vptr-load 0x63c9e902 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63c9f3d8 | 0x63c9f3e2 | r1@entry + 0x0; vptr-load 0x63c9f3dc | classes: N4tcub6memory17ClosedMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f3e6 | 0x63c9f3f0 | r1@entry + 0x0; vptr-load 0x63c9f3ea | classes: N4tcub6memory17ClosedMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f3f4 | 0x63c9f3fe | r1@entry + 0x0; vptr-load 0x63c9f3f8 | classes: N4tcub6memory17ClosedMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f402 | 0x63c9f40c | r1@entry + 0x0; vptr-load 0x63c9f406 | classes: N4tcub6memory17ClosedMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f410 | 0x63c9f41a | r1@entry + 0x0; vptr-load 0x63c9f414 | classes: N4tcub6memory17ClosedMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f41e | 0x63c9f428 | r1@entry + 0x0; vptr-load 0x63c9f422 | classes: N4tcub6memory17ClosedMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f4de | 0x63c9f4e8 | r1@entry + 0x0; vptr-load 0x63c9f4e2 | classes: N4tcub6memory18LibertyMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f4ec | 0x63c9f4f6 | r1@entry + 0x0; vptr-load 0x63c9f4f0 | classes: N4tcub6memory18LibertyMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f4fa | 0x63c9f504 | r1@entry + 0x0; vptr-load 0x63c9f4fe | classes: N4tcub6memory18LibertyMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f508 | 0x63c9f512 | r1@entry + 0x0; vptr-load 0x63c9f50c | classes: N4tcub6memory18LibertyMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f614 | 0x63c9f636 | r0@entry + 0x0; vptr-load 0x63c9f62c | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f63c | 0x63c9f65e | r0@entry + 0x0; vptr-load 0x63c9f654 | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f664 | 0x63c9f686 | r0@entry + 0x0; vptr-load 0x63c9f67c | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f68c | 0x63c9f6ae | r0@entry + 0x0; vptr-load 0x63c9f6a4 | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f6b4 | 0x63c9f6d6 | r0@entry + 0x0; vptr-load 0x63c9f6cc | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f6dc | 0x63c9f6fe | r0@entry + 0x0; vptr-load 0x63c9f6f4 | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f704 | 0x63c9f726 | r0@entry + 0x0; vptr-load 0x63c9f71c | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f72c | 0x63c9f74e | r0@entry + 0x0; vptr-load 0x63c9f744 | classes: N4tcub6memory29MemoryStateChangeMediatorImplE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f850 | 0x63c9f85a | r1@entry + 0x0; vptr-load 0x63c9f854 | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f85e | 0x63c9f868 | r1@entry + 0x0; vptr-load 0x63c9f862 | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f86c | 0x63c9f876 | r1@entry + 0x0; vptr-load 0x63c9f870 | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f87a | 0x63c9f884 | r1@entry + 0x0; vptr-load 0x63c9f87e | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f888 | 0x63c9f892 | r1@entry + 0x0; vptr-load 0x63c9f88c | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f896 | 0x63c9f8a0 | r1@entry + 0x0; vptr-load 0x63c9f89a | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f8a4 | 0x63c9f8ae | r1@entry + 0x0; vptr-load 0x63c9f8a8 | classes: N4tcub6memory16OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f902 | 0x63c9f90c | r1@entry + 0x0; vptr-load 0x63c9f906 | classes: N4tcub6memory17Share1MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f910 | 0x63c9f91a | r1@entry + 0x0; vptr-load 0x63c9f914 | classes: N4tcub6memory17Share1MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f91e | 0x63c9f928 | r1@entry + 0x0; vptr-load 0x63c9f922 | classes: N4tcub6memory17Share1MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9f92c | 0x63c9f94c | r1@entry + 0x0; vptr-load 0x63c9f944 | classes: N4tcub6memory17Share1MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fa18 | 0x63c9fa22 | r1@entry + 0x0; vptr-load 0x63c9fa1c | classes: N4tcub6memory22Share1OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fa26 | 0x63c9fa30 | r1@entry + 0x0; vptr-load 0x63c9fa2a | classes: N4tcub6memory22Share1OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fa34 | 0x63c9fa3e | r1@entry + 0x0; vptr-load 0x63c9fa38 | classes: N4tcub6memory22Share1OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fa42 | 0x63c9fa4c | r1@entry + 0x0; vptr-load 0x63c9fa46 | classes: N4tcub6memory22Share1OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fa50 | 0x63c9fa70 | r1@entry + 0x0; vptr-load 0x63c9fa68 | classes: N4tcub6memory22Share1OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fb14 | 0x63c9fb1e | r1@entry + 0x0; vptr-load 0x63c9fb18 | classes: N4tcub6memory17Share2MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fb22 | 0x63c9fb2c | r1@entry + 0x0; vptr-load 0x63c9fb26 | classes: N4tcub6memory17Share2MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fb30 | 0x63c9fb3a | r1@entry + 0x0; vptr-load 0x63c9fb34 | classes: N4tcub6memory17Share2MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fb3e | 0x63c9fb48 | r1@entry + 0x0; vptr-load 0x63c9fb42 | classes: N4tcub6memory17Share2MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fb4c | 0x63c9fb56 | r1@entry + 0x0; vptr-load 0x63c9fb50 | classes: N4tcub6memory17Share2MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fb5a | 0x63c9fb7a | r1@entry + 0x0; vptr-load 0x63c9fb72 | classes: N4tcub6memory17Share2MemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fc0a | 0x63c9fc14 | r1@entry + 0x0; vptr-load 0x63c9fc0e | classes: N4tcub6memory22Share2OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fc18 | 0x63c9fc22 | r1@entry + 0x0; vptr-load 0x63c9fc1c | classes: N4tcub6memory22Share2OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fc26 | 0x63c9fc30 | r1@entry + 0x0; vptr-load 0x63c9fc2a | classes: N4tcub6memory22Share2OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fc34 | 0x63c9fc3e | r1@entry + 0x0; vptr-load 0x63c9fc38 | classes: N4tcub6memory22Share2OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fc42 | 0x63c9fc4c | r1@entry + 0x0; vptr-load 0x63c9fc46 | classes: N4tcub6memory22Share2OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fc50 | 0x63c9fc70 | r1@entry + 0x0; vptr-load 0x63c9fc68 | classes: N4tcub6memory22Share2OpendMemoryStateE; table_vas: none |
| [Proven-from-firmware] | 0x63c9fd08 | 0x63c9fd12 | r0@entry + 0x14; vptr-load 0x63c9fd0e | classes: N4tcub6memory21AutoMemoryHandlerImplE; table_vas: none |
| [Proven-from-firmware] | 0x63ca09c6 | 0x63ca09d2 | r1@entry + 0x0; vptr-load 0x63ca09c6 | classes: N4tcub3pin17ConnectedPinStateE; table_vas: none |
| [Proven-from-firmware] | 0x63ca2188 | 0x63ca21a2 | r0@entry + 0x0; vptr-load 0x63ca2198 | classes: N4tcub6regene17RegeneHandlerImplE, N4tcub6regene20RegeneHandlerErrImplE, N4tcub6regene21AbstractRegeneHandlerE; table_vas: 0x646b2550, 0x646b2590, 0x646b25d0 |
| [Proven-from-firmware] | 0x63ca21a6 | 0x63ca21c0 | r0@entry + 0x0; vptr-load 0x63ca21b6 | classes: N4tcub6regene17RegeneHandlerImplE, N4tcub6regene20RegeneHandlerErrImplE, N4tcub6regene21AbstractRegeneHandlerE; table_vas: 0x646b2550, 0x646b2590, 0x646b25d0 |
| [Proven-from-firmware] | 0x63ca2872 | 0x63ca287a | r0@entry + 0x0; vptr-load 0x63ca2876 | classes: N4tcub6regene19RegeneProcessorImplE, N4tcub6regene23AbstructRegeneProcessorE; table_vas: 0x646b2770, 0x646b27b0 |
| [Proven-from-firmware] | 0x63ca2ab2 | 0x63ca2ad4 | ret(0x63c8f94a)@0x63ca2ab8 + 0x0; vptr-load 0x63ca2ac6 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca30ea | 0x63ca312c | ret(0x63c8f94a)@0x63ca3110 + 0x0; vptr-load 0x63ca311e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca31aa | 0x63ca3218 | ret(0x63c8f94a)@0x63ca31fe + 0x0; vptr-load 0x63ca3208 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca36b6 | 0x63ca3704 | ret(0x63c8f94a)@0x63ca36ee + 0x0; vptr-load 0x63ca36f8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca48d8 | 0x63ca4910 | ret(0x63c8f94a)@0x63ca48f2 + 0x0; vptr-load 0x63ca4900 | classes: N4tcub21RecFIFOVSyncProcessorE; table_vas: none |
| [Proven-from-firmware] | 0x63ca50f6 | 0x63ca513e | ret(0x63c8f94a)@0x63ca5124 + 0x0; vptr-load 0x63ca5130 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca5144 | 0x63ca5174 | ret(0x63c8f94a)@0x63ca5152 + 0x0; vptr-load 0x63ca5168 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca607e | 0x63ca60c0 | ret(0x63701da4)@0x63ca60a4 + 0x0; vptr-load 0x63ca60b2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca60c6 | 0x63ca6166 | r0@entry + 0x28; vptr-load 0x63ca6162 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca61ca | 0x63ca61e8 | r0@entry + 0x0; vptr-load 0x63ca61e0 | classes: N4tcub20SysVMsgProcessorImplE, N4tcub24SysVMsgProcessorSkeletonE; table_vas: 0x646b2fd8, 0x646b3020 |
| [Proven-from-firmware] | 0x63ca6228 | 0x63ca6260 | ret(0x63c8f94a)@0x63ca6248 + 0x0; vptr-load 0x63ca6252 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ca6772 | 0x63ca677c | ret(0x63729950)@0x63ca6774 + 0x0; vptr-load 0x63ca6778 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cae560 | 0x63cae616 | r1@entry + 0x0; vptr-load 0x63cae60c | classes: N3VDF25VdfInputCmdSetShutterMuteE; table_vas: none |
| [Proven-from-firmware] | 0x63cb8728 | 0x63cb876a | r0@entry + 0x0; vptr-load 0x63cb8758 | classes: N3VDF11MsgAccessorE; table_vas: none |
| [Proven-from-firmware] | 0x63cbd3ec | 0x63cbd402 | ret(0x63752f58)@0x63cbd3fa + 0x0; vptr-load 0x63cbd3fe | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cbdd84 | 0x63cbdd8c | r0@entry + 0x4; vptr-load 0x63cbdd88 | classes: N3VDF27VdfSafeMemoryReleaserLoggerE; table_vas: none |
| [Proven-from-firmware] | 0x63cc097c | 0x63cc0a1a | r1@entry + 0x0; vptr-load 0x63cc0a10 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cc0b0e | 0x63cc0b8e | r1@entry + 0x0; vptr-load 0x63cc0b80 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cc0bce | 0x63cc0c3c | r1@entry + 0x0; vptr-load 0x63cc0bfa | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cc0cca | 0x63cc0d04 | r1@entry + 0x0; vptr-load 0x63cc0ce2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cc0d1c | 0x63cc0d6c | r1@entry + 0x0; vptr-load 0x63cc0d5c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cc0d72 | 0x63cc0de0 | r1@entry + 0x0; vptr-load 0x63cc0d9e | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cc6342 | 0x63cc63f8 | r0@entry + 0x11f0; vptr-load 0x63cc63e8 | classes: N3VEF11PathManagerE; table_vas: none |
| [Proven-from-firmware] | 0x63cc6420 | 0x63cc651a | ret-indirect@0x63cc6460 + 0x23b0; vptr-load 0x63cc650c | classes: N3VEF11PathManagerE; table_vas: none |
| [Proven-from-firmware] | 0x63cc6420 | 0x63cc6664 | ret-indirect@0x63cc6460 + 0x4730; vptr-load 0x63cc6656 | classes: N3VEF11PathManagerE; table_vas: none |
| [Proven-from-firmware] | 0x63cc7910 | 0x63cc7926 | ret(0x6376f59c)@0x63cc791e + 0x0; vptr-load 0x63cc7922 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ccb1ba | 0x63ccb316 | r0@entry + 0x18; vptr-load 0x63ccb312 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ccb1ba | 0x63ccb350 | r0@entry + 0x1c; vptr-load 0x63ccb34c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63cdd4a4 | 0x63cdd4cc | r1@entry + 0x0; vptr-load 0x63cdd4c2 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ce1e2c | 0x63ce1e3a | ret(0x6378e5e4)@0x63ce1e30 + 0x0; vptr-load 0x63ce1e36 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ce1e2c | 0x63ce1e5a | ret(0x6378e638)@0x63ce1e50 + 0x0; vptr-load 0x63ce1e56 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ce1e76 | 0x63ce1e84 | ret(0x6378e5e4)@0x63ce1e7a + 0x0; vptr-load 0x63ce1e80 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ce1e76 | 0x63ce1e9e | ret(0x6378e638)@0x63ce1e94 + 0x0; vptr-load 0x63ce1e9a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63ced0d0 | 0x63ced0d8 | r0@entry + 0x0; vptr-load 0x63ced0d0 | classes: N6Camera6Imager14ImagerCtrlBaseE, N6Camera6Imager6IMX41019C_ImagerCtrl_IMX410E; table_vas: 0x646bb138, 0x646bb288 |
| [Proven-from-firmware] | 0x63ced432 | 0x63ced538 | r0@entry + 0x270; vptr-load 0x63ced534 | classes: N6Camera6Imager14ImagerCtrlBaseE, N6Camera6Imager6IMX41019C_ImagerCtrl_IMX410E; table_vas: 0x646bb138, 0x646bb288 |
| [Proven-from-firmware] | 0x63d3eab8 | 0x63d3eae4 | r0@entry + 0x4; vptr-load 0x63d3eae0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d3eab8 | 0x63d3eb1c | r0@entry + 0x8; vptr-load 0x63d3eb18 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6a27c | 0x63d6a2a4 | ret(0x63a1686c)@0x63d6a29a + 0x0; vptr-load 0x63d6a2a0 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6ad68 | 0x63d6adb0 | r0@entry + 0x0; vptr-load 0x63d6ada8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6b9ca | 0x63d6b9f0 | ret(0x63a1686c)@0x63d6b9e6 + 0x0; vptr-load 0x63d6b9ec | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6ba00 | 0x63d6ba24 | ret(0x63a1686c)@0x63d6ba1a + 0x0; vptr-load 0x63d6ba20 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6ba6c | 0x63d6ba8e | ret(0x63a1686c)@0x63d6ba84 + 0x0; vptr-load 0x63d6ba8a | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6baaa | 0x63d6bace | ret(0x63a1686c)@0x63d6bac4 + 0x0; vptr-load 0x63d6baca | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6c0de | 0x63d6c0f8 | ret(0x63d69b2c)@0x63d6c0ee + 0x0; vptr-load 0x63d6c0f4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d6c586 | 0x63d6c5a0 | ret(0x63d69b2c)@0x63d6c596 + 0x0; vptr-load 0x63d6c59c | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d7337e | 0x63d73386 | r0@entry + 0x0; vptr-load 0x63d7337e | classes: none; table_vas: 0x646bf110, 0x646bf290, 0x646bf2e8 |
| [Proven-from-firmware] | 0x63d75d70 | 0x63d75edc | r0@entry + 0x0; vptr-load 0x63d75ec8 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63d890ce | 0x63d890fc | r1@entry + 0x0; vptr-load 0x63d890f6 | classes: N15NS_SCALAR_INFRA25ScalarInfraPathCmdSetPathE; table_vas: none |
| [Proven-from-firmware] | 0x63d8c1a2 | 0x63d8c1b8 | ret(0x63abb734)@0x63d8c1b0 + 0x0; vptr-load 0x63d8c1b4 | classes: none; table_vas: none |
| [Proven-from-firmware] | 0x63da798c | 0x63da7992 | r0@entry + 0x0; vptr-load 0x63da798e | classes: N6Camera2FC11SequencePrcE, N6Camera2FC12SequencePoolINS0_11SequencePmvELi1EEE, N6Camera2FC12SequencePoolINS0_11SequencePrcELi1EEE, N6Camera2FC12SequencePoolINS0_13SequenceTouchELi1EEE, N6Camera2FC12SequencePoolINS0_14SequenceReInitELi1EEE, N6Camera2FC12SequencePoolINS0_15SequenceMonFaceELi1EEE, N6Camera2FC12SequencePoolINS0_15SequenceOneshotELi1EEE, N6Camera2FC12SequencePoolINS0_15SequenceRecFaceELi1EEE, N6Camera2FC12SequencePoolINS0_17SequenceAttributeELi2EEE, N6Camera2FC12SequencePoolINS0_17SequenceMonAnimalELi1EEE, N6Camera2FC12SequencePoolINS0_2BT17SequenceMonObjectELi1EEE, N6Camera2FC12SequencePoolINS0_2BT17SequenceTrackInitELi1EEE, N6Camera2FC12SequencePoolINS0_6Staple17SequenceMonObjectELi1EEE, N6Camera2FC12SequencePoolINS0_6Staple17SequenceTrackInitELi1EEE, N6Camera2FC13SequenceTouchE, N6Camera2FC14SequenceReInitE, N6Camera2FC15SequenceOneshotE, N6Camera2FC15SequenceRecFaceE, N6Camera2FC2BT17SequenceTrackInitE, N6Camera2FC6Staple17SequenceTrackInitE, N6Camera2FC8SequenceE; table_vas: 0x646c1950, 0x646c1988, 0x646c1a38, 0x646c1a70, 0x646c1af8, 0x646c1b70, 0x646c1bc8, 0x646c1eb8, 0x646c1f28, 0x646c1f98, 0x646c2008, 0x646c2040, 0x646c20b0, 0x646c20e8, 0x646c2120, 0x646c2158, 0x646c2190, 0x646c21c8, 0x646c2200, 0x646c2238, 0x646c2688 |
| [Proven-from-firmware] | 0x63da7998 | 0x63da799e | r0@entry + 0x0; vptr-load 0x63da799a | classes: N6Camera2FC11SequencePmvE, N6Camera2FC11SequencePrcE, N6Camera2FC12SequencePoolINS0_11SequencePmvELi1EEE, N6Camera2FC12SequencePoolINS0_11SequencePrcELi1EEE, N6Camera2FC12SequencePoolINS0_13SequenceTouchELi1EEE, N6Camera2FC12SequencePoolINS0_14SequenceReInitELi1EEE, N6Camera2FC12SequencePoolINS0_15SequenceMonFaceELi1EEE, N6Camera2FC12SequencePoolINS0_15SequenceOneshotELi1EEE, N6Camera2FC12SequencePoolINS0_15SequenceRecFaceELi1EEE, N6Camera2FC12SequencePoolINS0_17SequenceAttributeELi2EEE, N6Camera2FC12SequencePoolINS0_17SequenceMonAnimalELi1EEE, N6Camera2FC12SequencePoolINS0_2BT17SequenceMonObjectELi1EEE, N6Camera2FC12SequencePoolINS0_2BT17SequenceTrackInitELi1EEE, N6Camera2FC12SequencePoolINS0_6Staple17SequenceMonObjectELi1EEE, N6Camera2FC12SequencePoolINS0_6Staple17SequenceTrackInitELi1EEE, N6Camera2FC13SequenceTouchE, N6Camera2FC15SequenceMonFaceE, N6Camera2FC15SequenceOneshotE, N6Camera2FC15SequenceRecFaceE, N6Camera2FC17SequenceAttributeE, N6Camera2FC17SequenceMonAnimalE, N6Camera2FC2BT17SequenceMonObjectE, N6Camera2FC6Staple17SequenceMonObjectE, N6Camera2FC8SequenceE; table_vas: 0x646c1950, 0x646c1988, 0x646c1a38, 0x646c1a70, 0x646c1af8, 0x646c1b70, 0x646c1bc8, 0x646c1e80, 0x646c1eb8, 0x646c1ef0, 0x646c1f28, 0x646c1f60, 0x646c1f98, 0x646c1fd0, 0x646c2008, 0x646c2040, 0x646c2078, 0x646c20b0, 0x646c2120, 0x646c2158, 0x646c2190, 0x646c2200, 0x646c2688, 0x646c26c0 |
| [Proven-from-firmware] | 0x63db3c10 | 0x63db3c46 | r0@entry + 0x4; vptr-load 0x63db3c42 | classes: none; table_vas: none |

## Verdict on the Wave 60 producer claim

[Inferred] NARROWED — an anchored virtual caller resolves through FUN_63ced0d0, but r3 is only the wrapper’s unresolved incoming stack argument; no static edge ties it to param_1[2] + 0x160.
