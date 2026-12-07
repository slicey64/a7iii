# Consumer and geometry assertion trace

## Evidence scope

- **[Proven-from-firmware]** This is a static Ghidra 12.2 trace of raw `av-cam.bin`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, mapped with entry point/base `0x635c6000`; the loaded image block is recorded in `ev_7519724799c5dc18162df3235c732509bfc25ce055643068267e2a2eb7cb3cfa`.
- **[Proven-from-firmware]** The required local gate run passed `selftest` 23/23 and `sources`; the source census identifies mode IDs at `0x63e20978`/stride `0x04`, timing at `0x63e20f58`/stride `0x18`, and geometry at `0x63e21840`/stride `0x4c` ([trace script](./scripts/trace_rt_t14_selector.py)).
- **[Inferred]** An REA reference proves the static edge Ghidra observed; it does not prove execution. Indirect calls and pointer provenance remain unknown unless the cited code resolves them.

## 1. Writer of `sgc1_param +0x3c`

- **[Proven-from-firmware]** `FUN_638e4814` is the resolved bulk writer for the 0x144-byte `sgc1_param` block. Its assembly at `0x638e4818` loads a PC-relative value, adds PC at `0x638e481e`, then uses the result as the copy destination. The pool word at `0x638e485c` is `0x00a425a2`; with the Thumb PC value `0x638e4822`, this resolves to `0x64326dc4`. The function passes destination `0x64326dc4`, source argument `param_1`, and length `0x144` to `FUN_63ad2a58` at `0x638e482e`. Evidence: assembly `ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, pool bytes `ev_00deacc74c74c48ef79468e632d81618ee4aa175a8bbd4c236372136286e31b3`, wrapper pseudocode `ev_2d7b0b4e69f4ec150bb10322ae981908188b0ecb70006c18a9727c2b37cf1559`, copy-loop pseudocode `ev_2a981e78769425f8447c6825e6e86a45a3c7ea14f7908cae810b911c902622a5`.
- **[Proven-from-firmware]** Because the copy spans the full 0x144-byte structure, source byte `param_1 +0x3c` is copied to `0x64326e00` (`0x64326dc4 +0x3c`). Ghidra finds one exact reference to `0x64326e00`: `ldr r3,[r6,#0x3c]` at `0x638e4f80` in `FUN_638e4d60`, a read, not a store (`ev_2e5e0b14d9548390c63a1eba54cbba74ea382c5a780016e955a4dfe9bd11036d`, `ev_3f61e79cf6ff236933714af0f2b8f0bee6096761b0abba315f30df1d7273a8c3`). Thus the write is through the bulk copy rather than a field-specific `str` xref.
- **[Proven-from-firmware]** The only direct caller Ghidra resolves for `FUN_638e4814` is `FUN_6394f350`, call site `0x6394f44c` (`ev_c7761d411ed6ffc46501f24d7bd8fe4e83256de96b671f32aa1fec4b66e299b9`, callers `ev_4fed04297fe1c6ed3b97d4accb0c90bd7c3bbdf0f4db8f927a856e55e86d726b`). In the relevant branch, `FUN_6394f350` sets `iVar4 = param_1[2]` and calls `FUN_638e4814(iVar4 +0x160, uVar5)`: the source block is therefore `param_1[2] +0x160` (`ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`).
- **[Proven-from-firmware]** `FUN_6394fc24` is the direct caller of `FUN_6394f350`; it gets `iVar1` from `FUN_6394d76c(1)` and dispatches `FUN_6394f350(iVar1)` from mode-event switch cases. Ghidra reports no direct callers for `FUN_6394fc24`, which leaves any indirect entry path open (`ev_788117f142cead90e5d3d451143c259aa136c39cb34e561bb7bd34f71bc21958`, `ev_1f195ebaed33b0d0ed18bd69f560b581c1173e3db422a4ef37a388a2cf91f80d`, `ev_c5ea07ac2e80025c0dbfbc69bc8e46739e847f5a667c75fbb8d6c6c9cf05d2cc`).
- **[Proven-from-firmware]** The value passed as `uVar5` is returned by `FUN_63d41f62`. That function returns its second argument except for a conditional override to `1`; it contains no row index or `rt_t14` lookup (`ev_a144f310fc1de1530bf5ba4ca77e0ef4b8b80fc8ee8943eb0bc2f81fa3297ece`).
- **[Proven-from-firmware]** A second base-address reference comes from `FUN_638e4870`, but its body forms a small command record and passes it through `FUN_637b23d4`; `0x64326dc4` is only supplied as a non-null check argument there. `FUN_637b23d4` checks that argument, then dispatches the command record through a virtual method. No direct store to `sgc1_param +0x3c` appears in that path (`ev_77d3b81925ccbcf376242d178c02c4604c8acaa24d7ed038597ce51b670335dc`, `ev_d97580671452f6b43e0459f65f9bc54950bf8bac20e5d420ac178408565acb54`, callers `ev_8d0950a72cb41399af1b9636ac79081ae8e771db4def5b715b2743f23efc0c5f`).
- **[Inferred]** The cell writer is resolved, but the `rt_t14` row consumer is not. `FUN_638e4814` copies an already-prepared state block; neither it nor the resolved `FUN_6394f350` branch shows the row index or a load from `rt_t14`. The needed evidence is a backward trace from `param_1[2] +0x160` to the code that fills it, including the selected index and any resolved virtual call to the row accessor. Until then, the block-copy writer must not be called the row selector.

## 2. The six listed 3840×2160 assertion sites

**[Inferred]** The live 3840×2160 values at the two BSS sites below are from the existing dump census, not this static firmware read; the firmware image has zero-filled BSS there. The static result separates the code that fills or consumes those fields from the still-unknown source of their runtime values.

| Site | Static result |
|---|---|
| `enc_state_yc` at `0x64134f20`: `+0x18/+0x1a`, `+0x20/+0x22`, `+0x28/+0x2a` | **[Proven-from-firmware]** The 0x80-byte image region is zero-filled (`ev_f39e51c4801887f3f8be723a48acc594a709398f4fc3b49617c7f58c1f5fa578`). `FUN_63911bd4` builds a request whose first word is `0x2c`, calls `FUN_635e383c`, then copies response words into state offsets `+0x798`, `+0x79c`, `+0x7a0`, `+0x7a4`, and `+0x7a8`; these include the three reported dimension pairs at `+0x798`, `+0x7a0`, and `+0x7a8` (`ev_178873ad8bd4827f05139ca4d1f5b1d16cc7d49901b233b39195b5d459f1c72d`, assembly `ev_a2f2ee9ae9c8fdc09be0f8e9d69dba903b4623a674081a43cc400aa3af93a659`). The caller/cache path is in `FUN_63d32e60` (`ev_191482213704e9e0b85d1cc23af5dcccc65249265f1a86fd196e3589aaf93773`). **[Inferred]** The immediate source is an indirect service response, not a literal in `enc_state_yc`; the handler behind the virtual call is unresolved, so the response’s ultimate relationship to `rt_t14` is unknown. |
| `yc_mode_table` at `0x6433a2ec`: `+0x8c/+0x8e` and `+0x96/+0x98` | **[Proven-from-firmware]** The 0x35c-byte image region is zero-filled (`ev_f90833d7655ed7f18085d12457e5016fc8d343c432088bcf1e0a70e3b66abbf1`). Runtime consumers use table records: `FUN_639345d8` passes a selected record beginning at table `+0x8c` to `FUN_63d41680`, which copies record fields into movie state (`ev_46b3076d3eb7e75e0e4205d81fe8607571ee4431f52d190814ccebb974e82ecc`, `ev_fad1bbdbe4204e66b42452d615dda31a4a413a00eb647676ddd7d02615bdf94d`); `FUN_6394c0d0` also copies from record `+0x96` in one branch (`ev_f7ff2ae3d85fccc704467e71bd9bbf0176ec6704ba508c1b430392942f3e6e32`). The exact field references are parameter/pointer edges, not evidence of how the table is initialized (`ev_78e61f8314f793109b0c722c32bdd335ecd2cecef841ea1eddfc59f4bd1b101f`, `ev_404cdbfadc0322ee702e9e0ab286f01081685e48615f4a60bd1c854a5af42428). **[Inferred]** This is a runtime BSS table, not a 3840×2160 constant baked into that BSS region. Its initializer/source was not resolved to either `0x63e21840` or an independent ROM table, so this site remains unclassified against the user’s two source alternatives. |
| `avc_row4` at `0x63e341e4`: `+0x4/+0x6` | **[Proven-from-firmware]** The image bytes at the record are `04 00 00 00 00 0f 70 08 ...`; the 16-bit values at `+0x4/+0x6` are `0x0f00/0x0870` (3840/2160), present in this separate ROM record (`ev_c536c31393f0bd4d2086fe7c198273d95ef30bc0a1661645be85832b1bdbf9e0`, pattern census `ev_a62ab400643bd6d24cbc9a6757af33e1db7b1ca1be8caba949005595a6ccf6ae`). This assertion is an independent baked table value, not a runtime read of the `0x63e21840` record. |
| `create_ch_23976` at `0x63e38a78`: `+0x18/+0x1a` | **[Proven-from-firmware]** The image bytes at the record contain `00 0f 70 08` at `+0x18`, so this separate ROM record also stores 3840/2160 directly (`ev_24edc4f0bd1b439b4186e1891c139082429075ca3e325cfe2d5a63ba19dcb76b`, pattern census `ev_a62ab400643bd6d24cbc9a6757af33e1db7b1ca1be8caba949005595a6ccf6ae`). This assertion is independent of the `0x63e21840` geometry record. |

- **[Proven-from-firmware]** The geometry source record for `rt_t14` row 25 is a separate image record at `0x63e21fac`; its width and height fields are at `+0x1c/+0x3c`. The installer is the only resolved direct reference to the geometry-source base in the gated selector trace (`ev_7604ea942c7e2b2a7b770cf90ca44ce4da7b5ba39d62a2b44e874e1dd0a53e31`, `ev_216cb58e49597dd7f684815dcc8f49214de8ab1330b7ac5e0fe393b137905381`).
- **[Inferred]** The one-source-patch claim is not established. `avc_row4` and `create_ch_23976` contain their own separate ROM constants; the two BSS assertion families are populated or consumed dynamically, but their ultimate sources remain unresolved. This trace therefore does not justify saying all six follow one geometry-source patch, nor does it prove that all six require independent writes.

## 3. Mode ID 68 and row 16

- **[Proven-from-firmware]** The installer’s mode-ID table at `0x63e20978` contains `68` at zero-based index 16, and the row initializer stores that entry as `rt_t14.w0`; the table has 47 rows. The list bytes, installer, and row initializer are `ev_4fecc00035ca1c3fcbe8f2ea2d0f86dea70899c5670a765aaf396e9d34394f60`, `ev_064837a53c442db08a4708ff7ad4357824465a66c39811a7bd581ba5e74f2190`, and `ev_1803f6091e710ae7d477d35a94bf74c7b97fc8d60f08db00b41490f82bad6f66`.
- **[Proven-from-firmware]** Row 16 is `mode id 68`, H420/V2860, 2000×1332 (3:2), about 29.97 fps. Row 25 is `mode id 77`, H455/V3300, 3840×2160 (16:9), about 23.976 fps. The source-table census and row source addresses are in the required `sources` gate; the geometry bytes for row 25 are also in `ev_7604ea942c7e2b2a7b770cf90ca44ce4da7b5ba39d62a2b44e874e1dd0a53e31`.
- **[Proven-from-firmware]** `FUN_637b4920` computes `index * 0x78 + *(object +0x14)` and accepts the index as an input; it is an accessor, not the ID-to-index selector (`ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97`).
- **[Inferred]** Row 16 is present and built, but this trace found no resolved path proving a caller supplies index 16. The selector remains unknown, so mode ID 68 is neither proven reachable nor proven dead. The 23/23 selector gate rules out only its named addressing patterns; it is not a proof of unreachability.

## 4. Same row for geometry and timing; H versus V

- **[Proven-from-firmware]** During row construction, `w2/H` and `w3/V` are copied from adjacent words of the same stride-`0x18` timing record. `w12/width` and `w20/height` are copied from the stride-`0x4c` geometry record at the same loop index into the same `rt_t14` row. Evidence: `FUN_637b5b14`/loop `ev_25584bc23634dac82df7ceb388b0b98550d60ef4df2055b2d399b23db137180d`, row initializer `ev_1803f6091e710ae7d477d35a94bf74c7b97fc8d60f08db00b41490f82bad6f66`, loop `ev_9f1758f6ed7f0f46ee28fd8d25b35ea0d81c9c330812b3c00956edf7227c72a`.
- **[Proven-from-firmware]** At the resolved downstream copy, `FUN_638e4814` transfers the whole 0x144-byte source block to `sgc1_param`; its H and V destination fields at `+0x38/+0x3c` therefore travel through the same copy operation (`ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, `ev_2a981e78769425f8447c6825e6e86a45a3c7ea14f7908cae810b911c902622a5`).
- **[Inferred]** The runtime row index and the source of that copied 0x144-byte block remain unresolved. Therefore same-row geometry/timing is proven for the builder, but not end-to-end for the hardware writer. The static evidence also does not establish that `rt_t14.w2/H` reaches `sgc1_param +0x38` by the same earlier path as `w3/V` or show the requested H=455→384 consumer.

## Disproved leads and remaining unknowns

- **[Proven-from-firmware]** `FUN_638e4d60` is a reader of `sgc1_param +0x3c`, not its direct writer; the resolved write is the 0x144-byte copy in `FUN_638e4814`.
- **[Proven-from-firmware]** `FUN_63d41f62` is not the row selector, and `FUN_637b4920` is not the selector; the latter receives an already-chosen index.
- **[Inferred]** Still unknown: which producer fills `param_1[2] +0x160`; whether that producer reads `rt_t14` and which row it selects; the initializer and source of `yc_mode_table`; the implementation behind the `0x2c` Y/C service request; whether row 16 is reachable; and whether the runtime hardware path uses the same selected row for H/V and geometry.
- **[Inferred]** The strongest next static evidence would be a resolved backward path from `param_1[2] +0x160` to its producer, including the selected `rt_t14` index and field loads at `+0x08/+0x0c/+0x30/+0x50`. For the assertion sites, the missing evidence is the `yc_mode_table` BSS initializer and the virtual service target that supplies the `enc_state_yc` response.

## 7a. Division of labour — binding, set by the operator 2026-12-07

[Process text carried forward from HANDOFF §7a; this is not a firmware finding.]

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

---

## Addendum (Claude): verification, and what the writer finding implies

Verified against the firmware, not relayed (§7a). All five facts below are now
gated in `scripts/trace_rt_t14_selector.py` (28/28).

- `avc_row4` `0x63e341e4` `+0x04/+0x06` = 3840/2160, **u16**, baked in ROM.
- `create_ch_23976` `0x63e38a78` `+0x18/+0x1a` = 3840/2160, **u16**, baked in ROM.
- `yc_mode_table` `0x6433a2ec` and `sgc1_param` `0x64326dc4` are zero in the
  image: genuinely BSS, filled at runtime.
- `FUN_638e4814`, `FUN_6394f350`, `FUN_6394fc24` all have valid Thumb prologues.

### The one-source-patch hope is dead, but the cost is now known

Two of the six assertion sites carry their own ROM constants and will not
follow a `GEO_SRC` patch. That is a negative result, and it is worth having:
the question "one patch or seven" is answered as "not one", with exact
addresses for the two that are known:

        avc_row4        height u16 @ 0x63e341ea   (2160)
        create_ch_23976 height u16 @ 0x63e38a92   (2160)

Note the **width difference**: `GEO_SRC` stores W/Ht as u32, these two store
them as u16. A helper that writes them must not reuse the 32-bit write path.
Three `enc_state_yc` sites arrive via an indirect service response and
`yc_mode_table`'s initializer is unresolved, so two of the six families are
still unclassified -- the tally is 2 independent, 4 unknown, 0 shared.

### The chain is longer than three links

§2 states the chain as `rt_t14 w3 -> sgc1_param +0x3c -> the drive`. The writer
found here is a **bulk copy**: `FUN_638e4814` moves `0x144` bytes from
`param_1[2] + 0x160` into `sgc1_param`. It does not read `rt_t14` field by
field. So there is a staging block between them:

        rt_t14 row -> [0x144-byte block at param_1[2]+0x160] -> memcpy -> sgc1_param -> drive

**This explains two standing observations at once.** `+0x3c` (live V), `+0xa8`
and `+0xfc` all lie inside the copied `0x144` window (gated). Wave 52 found
`+0xa8`/`+0xfc` holding **stale** `rt_t18` row copies while `+0x3c` tracked the
live V. One memcpy cannot produce both unless the staleness is already present
in the staging block -- so whatever builds that block refreshes the timing
fields and leaves the row copies alone. Wave 50/55's "the drive copies the
table at a mode change, not continuously" is the same memcpy firing on a mode
change.

**[Inferred]** The row choice therefore happens in whatever fills
`param_1[2]+0x160`, not in the sgc1_param writer. That is a sharper target than
"find the selector": the next codex task is to identify the writer of that
staging block and whether it indexes `rt_t14`. `FUN_6394f350` and
`FUN_6394fc24` are the known callers and the place to start.

**Still unresolved and not to be overstated:** which `rt_t14` row reaches the
block; whether row 16 / mode id 68 is reachable at all; `yc_mode_table`'s
initializer; and whether H (`w2`) reaches the drive by V's path. None of this is
a camera result.
