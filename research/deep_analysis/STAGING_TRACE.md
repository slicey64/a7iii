# Staging block trace

Static firmware analysis only. No camera, service mode, USB, sudo, helper rebuild, or firmware write was used. HEAD was 3b8620a9e3f12a7c7c61cc33224b5b120405bccb. Before tracing, the required selector gate passed its selftest (28/28) and its sources subcommand reported the already-gated rt_t14 source tables and row IDs.

Labels below distinguish code directly resolved in the firmware from conclusions limited by unresolved pointers or calls. REA evidence IDs are included with the claims they support.

## Findings

### 1. The staging block's producer is still unresolved

- **[Proven-from-firmware]** FUN_638e4814 is the bulk-copy writer to sgc1_param at 0x64326dc4. It copies 0x144 bytes from its first argument. Its only resolved direct caller is FUN_6394f350, at 0x6394f44c. Evidence: `ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, `ev_00deacc74c74c48ef79468e632d81618ee4aa175a8bbd4c236372136286e31b3`, `ev_2d7b0b4e69f4ec150bb10322ae981908188b0ecb70006c18a9727c2b37cf1559`, `ev_2a981e78769425f8447c682e6e86a45a3c7ea14f7908cae810b911c902622a5`, `ev_4fed04297fe1c6ed3b97d4accb0c90bd7c3bbdf0f4db8f927a856e55e86d726b`.

- **[Proven-from-firmware]** In FUN_6394f350's relevant branch, param_1[2] is loaded into iVar4, then FUN_638e4814 is called with iVar4 + 0x160 as its source. Thus the staging block is the 0x144-byte region beginning at param_1[2] + 0x160. The assembly forms that address at 0x6394f448 and calls the copier at 0x6394f44c. Evidence: `ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`, `ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0`.

- **[Proven-from-firmware]** The resolved mode-event path is FUN_6394fc24 -> FUN_6394f350 -> FUN_63936584's listener dispatch -> FUN_638e4814. FUN_6394fc24 gets its state argument from FUN_6394d76c(1) and dispatches FUN_6394f350 from event-switch cases 0–3, with additional conditions on cases 0 and 2. FUN_6394f350 enters the listener dispatch at 0x6394f3ba, then calls the copier at 0x6394f44c. No direct caller of FUN_6394fc24 is resolved, so its entry/registration path is open. Evidence: dispatcher `ev_1f195ebaed33b0d0ed18bd69f560b581c1173e3db422a4ef37a388a2cf91f80d`, direct-caller evidence `ev_788117f142cead90e5d3d451143c259aa136c39cb34e561bb7bd34f71bc21958`, `ev_c5ea07ac2e80025c0dbfbc69bc8e46739e847f5a667c75fbb8d6c6c9cf05d2cc`, and `ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0`.

- **[Proven-from-firmware]** FUN_6394d76c(1) resolves to the root state at 0x6435606c. The object used as param_1[2] is the pointer stored at root-state offset +8; the stage address is that pointee +0x160. The root itself is BSS and its pointer field is zero in the firmware image, so this static evidence does not give the pointee's runtime address. Evidence: `ev_d1b012c8ede62d1fda8ec1b803324e3554e2761c70766000ac3a80d1a0601613`, `ev_db96458beb22332005c66399bc790f8e85e96e359007b341906d41ffc29c42ab`, `ev_807115d5af29c83ddf3ba226b215f3daa251ddf5b6365cc9fc4e0e350d21008c`, `ev_278717d9f9278f595293fa4f6f3147365b9c78e9118be78f4da60d3fe186878a`.

- **[Inferred]** The allocation or initializer that installs the +8 object pointer was not identified. Therefore the object can be located structurally as the root state's third pointer-sized field, but its allocation site and concrete runtime address remain unknown.

- **[Proven-from-firmware]** FUN_6394f350 calls FUN_63936584 at 0x6394f3ba before the bulk copy. FUN_63936584 walks event listeners and invokes a virtual method through a vtable slot. This is the closest resolved pre-copy callback hook, and its indirect target is not resolved here. Evidence: `ev_8ea50bc69f27400668656707341a81a3722d2b9d140e18e3e8350b04ba79cb42`, `ev_aa87365f3646346f5953605f3cac2fb89e34226ee57152a752d39bb953b3fccd0`, `ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0`.

- **[Inferred]** A listener callback could fill the staging block before FUN_638e4814 copies it, but the resolved evidence does not show a callback writing param_1[2] +0x160. The callback is a lead, not an identified producer.

- **[Proven-from-firmware]** A bounded scan of the 42 resolved direct callers of FUN_6394d76c found a stage-block read in FUN_639345d8, not a resolved stage-block write. FUN_639345d8 copies from its own param_1[2] +0x160 into another structure at +0x1b4. Evidence: caller census `ev_9f6ce2945e10fb0d56c9c2d45561d4987fdd4e271bc9b9feb8e6b756e9829959`, decompilation batch `ev_77df0ccb346bb6544b7cf12b8e9bd817eb46d78d29e9b7977eecff7528fa6d84`, and reader pseudocode `ev_46b3076d3eb7e75e0e4205d81fe8607571ee4431f52d190814ccebb974e82ecc`.

- **[Inferred]** That bounded scan does not rule out an indirect callback, a writer reached through another object, or a write whose address is formed differently. The static analysis has not identified who fills the staging block.

### 2. Row 19 versus row 25 remains undetermined

- **[Proven-from-firmware]** The gated source census maps row 19 to mode ID 7 (H455/V3300, 2000x1124) and row 25 to mode ID 77 (H455/V3300, 3840x2160). The resolved FUN_6394f350 branch and FUN_6394fc24 dispatcher show no direct rt_t14 access or supplied row index, and FUN_63d41f62 only returns its second argument except for a conditional override to 1. Evidence: source gate `sources`; `ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`, `ev_1f195ebaed33b0d0ed18bd69f560b581c1173e3db422a4ef37a388a2cf91f80d`, `ev_a144f310fc1de1530bf5ba4ca77e0ef4b8b80fc8ee8943eb0bc2f81fa3297ece`.

- **[Proven-from-firmware]** FUN_637b4920 is a row accessor: it computes index * 0x78 + *(object + 0x14), taking the index as an input. It does not map a mode ID to a row. Evidence: `ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97`.

- **[Inferred]** It cannot be determined statically from the resolved path whether row 19 or row 25 supplies the 4K 24p staging values. The row selector has moved upstream into the unresolved staging producer; it has not been made obsolete by finding the bulk copy. The 4K geometry associated with row 25 alone does not prove that row 25's timing is selected.

### 3. H and geometry: the copy is clear, the staging provenance is not

- **[Proven-from-firmware]** In rt_t14 construction, timing fields w2/H and w3/V come from one stride-0x18 timing record, while w12/width and w20/height come from the stride-0x4c geometry record at the same row-loop index. Evidence: `ev_25584bc23634dac82df7ceb388b0b98550d60ef4df2055b2d399b23db137180d`, `ev_1803f6091e710ae7d477d35a94bf74c7b97fc8d60f08db00b41490f82bad6f66`, `ev_9f1758f6ed7f0f46ee28fd8d25b35ea0d81c9c330812b3c00956edf7227c72a`.

- **[Proven-from-firmware]** The 0x144-byte copy preserves offsets. Staging +0x38 is copied to sgc1_param +0x38 (0x64326dfc), and staging +0x3c to sgc1_param +0x3c (0x64326e00), in the same operation. So the staging H field reaches the live H parameter field through the same bulk copy as V. Evidence: copy wrapper and loop `ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, `ev_2a981e78769425f8447c682e6e86a45a3c7ea14f7908cae810b911c902622a5`.

- **[Inferred]** The trace does not show that staging +0x38 is loaded from rt_t14.w2, that staging +0x3c is loaded from rt_t14.w3, or that staging geometry comes from w12/w20 at the same selected row. Thus same-row H/V/geometry is proven at table construction, not end-to-end at the staging writer. This evidence also does not establish the requested H=455 to H=384 transformation.

### 4. Row 16 / mode ID 68

- **[Proven-from-firmware]** The installer builds rt_t14 row 16 with mode ID 68; its table values are H420/V2860 and 2000x1332. Row 25 has mode ID 77. Evidence: mode table and initializer `ev_4fecc00035ca1c3fcbe8f2ea2d0f86dea70899c5670a765aaf396e9d34394f60`, `ev_064837a53c442db08a4708ff7ad4357824465a66c39811a7bd581ba5e74f2190`, `ev_1803f6091e710ae7d477d35a94bf74c7b97fc8d60f08db00b41490f82bad6f66`, and source census `sources`.

- **[Proven-from-firmware]** No direct caller of FUN_637b4920 is resolved; its function pointer appears in vtables at 0x646bb260 and 0x646bb3b0, leaving indirect calls possible. Evidence: `ev_c945516ab8429406ff3177a70fd159c79f880e58e352c0b130f51f318d0deee0`, `ev_222f88d8a901fe80508b22ec249cba98b9c0bd814dee333d4593d9ab7a2c67f7`.

- **[Inferred]** Row 16 is built, but this trace proves neither a path that supplies index 16 nor that row 16 is dead. The unresolved indirect selection path prevents a reachability conclusion.

## Disproved or narrowed leads

- **[Proven-from-firmware]** FUN_638e4814 is the sgc1_param bulk writer, not a demonstrated producer of the staging block. Its source is already the block at param_1[2] +0x160. Evidence: `ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, `ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`.

- **[Proven-from-firmware]** FUN_63d41f62 is not the row selector, and FUN_637b4920 is not the mode-ID-to-row selector; the former forwards a value with a conditional override, and the latter receives an index. Evidence: `ev_a144f310fc1de1530bf5ba4ca77e0ef4b8b80fc8ee8943eb0bc2f81fa3297ece`, `ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97`.

- **[Inferred]** Open items are the staging producer and its object allocation, whether it reads rt_t14 and how it gets the row index, whether the 4K 24p path selects row 19 or 25, whether row 16 is reachable, and whether staging geometry and timing share one row.

## §7a carried forward from HANDOFF.md

The following is process guidance from HANDOFF §7a, not a firmware finding.

## 7a. Division of labour — binding, set by the operator 2026-12-07

**Claude does the thinking, codex does the doing.** This is the operator's
instruction, not a suggestion, and it applies to the rest of this project.

| Work | Agent |
|---|---|
| Firmware disassembly or decompilation, anything needing REA/Ghidra | **codex** |
| Reading dumps, findings and transcripts; census and arithmetic over already-extracted data | Claude |
| Designing the next experiment; deciding what the evidence supports | Claude |
| Writing the brief that codex runs; evaluating what codex returns | Claude |
| Building/re-pinning helper libraries, running the camera kit | codex or the operator |

Why it is split this way: codex has the `rea` MCP server (Ghidra 12.2, 1200s
tool timeout) and runs at max reasoning effort. Claude has no decompiler, so a
question that a decompiler answers in one call costs Claude a long detour
through byte patterns. The `trace_rt_t14_selector.py` work is the worked
example: Claude narrowed the target and gated the dead ends statically, codex
decompiled the installer, then Claude verified the result against the firmware
and extended it.

How to hand off to codex, from the repo root:

```sh
codex exec --approve-for-me - < brief.txt
```

`--approve-for-me` is required: every `rea` tool is `approval_mode = "approve"`
in `~/.codex/config.toml`, so a non-interactive run stalls on the first tool
call without it. It cannot be combined with `-s/--sandbox`; it already implies
workspace-write. Scope the brief explicitly — state what not to touch (camera,
commits, helper rebuilds), name the one output file, and list the dead ends
already gated so codex does not re-walk them.

Two standing rules:

- **Verify, do not relay.** Whatever codex reports, check it against the
  firmware or the dumps before it becomes a finding. Codex's selector trace was
  sound, but its build-input address was left unresolved and was found by a
  stride search afterwards.
- **Carry this section into every future handoff.** Any agent writing the next
  handoff copies §7a forward.
