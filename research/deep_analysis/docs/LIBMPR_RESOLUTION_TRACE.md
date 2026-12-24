# LIBMPR RESOLUTION TRACE

**Verdict.** [Proven-from-binary] libmpr has a user-space geometry routine: MprLibCore::GetPictureSize maps VResolution enum 3 to 3840×2160 using Thumb immediates at VA/file offsets 0x85d7d2 and 0x85d7d8. [Proven-from-binary] MprIf::SetRecDefinition does not carry width or height; it forwards 8-byte key/enum records to FeaCore. [Proven-from-binary] av-cam’s open handler uses req[+8]/req[+0xa] to match its own format-5 rows, then takes emitted format-5 geometry from its create_ch row. Thus a libmpr-only edit is not enough for the RTOS open path. [Not confirmed statically; lead] No resolved libmpr dataflow connects GetPictureSize, either 0x94f884 table row, or SetRecDefinition to the 0x88-byte open request or names its IPC sender; this is the main limit on a complete user-space patch recipe.

## Scope and address mapping

- [Proven-from-binary] The target libmpr.so is ELF32 ARM. readelf reports .text VA/file offset 0x18ca10, .rodata VA/file offset 0x932620, .data VA 0xbd2680/file offset 0xbca680, and .bss VA 0xbf7668/file offset 0xbef668. The .data offset differs from its VA, so the VA=file-offset shortcut applies to the .text and .rodata patch sites below, not to .data.
- [Proven-from-binary] av-cam.bin is a raw image mapped at VA base 0x635c6000 in the existing static analysis. The file offsets below are VA minus 0x635c6000.

## 1. GetPictureSize: enum switch, not a row search

- [Proven-from-binary] MprLibCore::GetPictureSize starts at VA/file offset 0x85d798. At 0x85d79e it compares r0 with 0x0c; at 0x85d7a2 it uses TBB [pc,r0]. The enum is a jump-table selector for 13 code cases, not an index into 0x94f884.
- [Proven-from-binary] The enum-3 case starts at 0x85d7d2. Bytes 4f f4 70 63 decode as mov.w r3,#0xf00 (3840); bytes 0b 80 at 0x85d7d6 store the halfword to [r1], the width pointer. Bytes 4f f4 07 63 at 0x85d7d8 decode as mov.w r3,#0x870 (2160). The case branches to the common height store at 0x85d818, bytes 13 80, which stores a halfword to [r2]. The function returns 1 at 0x85d81a. Therefore enum 3 writes *w=3840 and *h=2160.
- [Proven-from-binary] Values above 12 take the error path beginning at 0x85d81e and return 0 at 0x85d83c; they do not reach the dimension stores. No code in GetPictureSize loads or references 0x94f884.
- [Proven-from-binary] A separate helper at 0x26d8c8 does search the 0x94f884 table. It copies 0xd8 bytes from the address literal at 0x26d948 (value 0x0094f884), then scans 18 records of 0x0c bytes. At 0x26d8f6/0x26d8fa it compares row width to r1; at 0x26d900/0x26d902 it compares row height to r2; at 0x26d906/0x26d90a it compares row byte +4 to r3. A match loads row dword +8 and writes it through the output pointer at 0x26d91c. This is a separate width/height/key-to-ID lookup, not GetPictureSize.

## 2. 4K24 row ID: not statically determined

- [Proven-from-binary] The table at 0x94f884 has 0x0c-byte rows. Row 0 at 0x94f884 has bytes 00 0f 70 08 00 00 00 00 0d 00 00 00: packed 3840×2160, key byte 0, ID 13. Row 1 at 0x94f890 has bytes 00 0f 70 08 01 00 00 00 0e 00 00 00: packed 3840×2160, key byte 1, ID 14.
- [Proven-from-binary] The separate helper selects ID 13 only for exact key (3840,2160,0) and ID 14 only for (3840,2160,1). Its code treats row +4 as an opaque equality key; it does not label 0/1 as interlaced/progressive.
- [Proven-from-binary] GetPictureSize has no call or reference to that helper. Its three direct callers are at 0x85d918, 0x85dc0a, and 0x85de16. In MprLibCore::EncOpen at 0x85dc0a the enum comes from [r5,#4]; the code does not establish which enum or table key an external caller supplies for a 4K24 XAVC-S open.
- [Proven-from-binary] The three direct callers of the 0x94f884 lookup are 0x2af4ee, 0x2b3ba6, and 0x2b7182. Each passes width from [r6,#8], height from [r6,#0xa], and the key byte from [r6,#0xc]. Their call paths are not statically connected to MprCore::EncOpen or the RTOS open request.
- [Not confirmed statically; lead] The exact 4K24 XAVC-S row ID is therefore unknown. The progressive=key 1 hypothesis is not confirmed. If this lookup is used with the new 3:2 dimensions, changing both duplicate 4K rows preserves either key value; that is a conditional compatibility change, not a proven requirement for the movie-open path.

## 3. SetRecDefinition and the missing 0x88 handoff

- [Proven-from-binary] MprIf::SetRecDefinition begins at 0x867f20. It treats each VResolutionParam as an 8-byte record: it reads halfwords at record +0 and +4 for logging, reads the next record at +8/+0xc when count permits, then calls FeaIf::SetRecDefinition at 0x867f56. It does not build an open command.
- [Proven-from-binary] FeaIf::SetRecDefinition at 0x52f4c8 iterates records with an 8-byte stride. It loads the enum dword at parameter +4 at 0x52f532 and calls MprMonCtrl::CnvResolution at 0x52f538 for logging. It then tail-calls FeaCore::SetRecDefinition at 0x52f55a.
- [Proven-from-binary] FeaCore::SetRecDefinition at 0x51dad0 uses the first dword as a key and the second dword as VResolution. It validates the enum <=12 at 0x51db42–0x51db48 and stores it at the core record offset +0x164c at 0x51db1e–0x51db26. The stored value is an enum, not width or height.
- [Proven-from-binary] A different function, MprLibCore::EncOpen at 0x85db9c, calls GetPictureSize at 0x85dc0a with enum [r5,#4]. Its local width and height outputs are at local-record offsets +0x3c/+0x3e (stack offsets sp+0x44/+0x46, because r7=sp+8). At 0x85dc9e it passes the local record pointer sp+0x0c to internal helper 0x35ea08. This proves local geometry construction and an internal handoff, but not that the record becomes av-cam req[+8]/req[+0xa].
- [Proven-from-binary] FeaIf::EncOpen at 0x5373d8 follows a separate path: at 0x537676 it copies 0x50 bytes into a local record, then calls 0x508b4c at 0x53768c and dispatches through an object vtable at 0x537656/0x53769e. This is not a 0x88-byte request builder.
- [Proven-from-binary] libmpr imports OSAL send functions, but no direct OSAL send call is present in the bounded GetPictureSize, SetRecDefinition, FeaCore setter, or MprCore::EncOpen spans above. Direct OSAL send call sites elsewhere include 0x272fb2, 0x33a940, 0x346ff6, and 0x78568e; no static dataflow from those sites to the RTOS open handler was found.
- [Not confirmed statically; lead] I cannot name a libmpr IPC/queue/send call that forwards this geometry in a 0x88-byte message, prove the 0x88 layout on the user-space side, or prove there is no intermediate dimension rejection. SetRecDefinition is not that sender in the disassembled code.

## 4. Other 3840/2160 consumers and geometry fields

### Packed 3840×2160 data hits

- [Proven-from-binary] A byte scan for 00 0f 70 08 finds these six sites: 0x7b9cfc, 0x7bb5a8, 0x8d8064, 0x94f884, 0x94f890, and 0xa414a8. The packed u32 stores both halfwords in one word, although either halfword can be edited independently.
- [Proven-from-binary] Only 0x94f884 had a decoded PC-literal reference in the scanned .text: instruction 0x26d8da loads the literal at 0x26d948. The other packed sites have no resolved reader in this trace; do not treat their presence alone as proof of an active movie-open consumer.
- [Proven-from-binary] The second .rodata table at 0xa414a8 starts with bytes 00 0f 70 08 11 00 00 00, i.e. packed 3840×2160 followed by 0x11. No direct PC-literal reader was found for this table.
- [lead] The packed hits at 0x7b9cfc, 0x7bb5a8, 0x8d8064, and the table at 0xa414a8 need their own reader trace before assigning them to UI, buffer sizing, or movie geometry.

### Exact Thumb immediate census

- [Proven-from-binary] The following is the complete linear Thumb-disassembly census in libmpr .text for decoded mov/cmp/and instructions whose immediate is 0xf00 or 0x870. Addresses are VA and file offsets (the .text file offset equals VA); bytes are shown once per instruction encoding. This is a raw site census, not proof that every instruction is on the movie-open path.

| Status | Decoded instruction; bytes | Every VA/file offset found |
|---|---|---|
| [Proven-from-binary] | and r3,r0,#0xf00; 00 f4 70 63 | 0x209b92, 0x209cb2 |
| [Proven-from-binary] | mov.w r3,#0xf00; 4f f4 70 63 | 0x2539e4, 0x253b26, 0x253b88, 0x2679e2, 0x267a74, 0x5abf76, 0x85d7d2, 0x897442, 0x8db2e0, 0x90c9f8 |
| [Proven-from-binary] | mov.w r3,#0x870; 4f f4 07 63 | 0x2539ea, 0x253d62, 0x253e30, 0x3d718a, 0x3d71b0, 0x5ab580, 0x5abf7c, 0x85d7d8, 0x8db2e6 |
| [Proven-from-binary] | mov.w r4,#0x870; 4f f4 07 64 | 0x253b2e, 0x253b90, 0x253bda, 0x253e5e, 0x2679e6, 0x267a70, 0x8dcc3a |
| [Proven-from-binary] | mov.w r1,#0xf00; 4f f4 70 61 | 0x253b3e, 0x253ba2, 0x253bf8, 0x2679ca, 0x3db3bc, 0x511d04, 0x511e7e, 0x511f40, 0x511ffe, 0x5ab588, 0x81d9cc |
| [Proven-from-binary] | mov.w r2,#0x870; 4f f4 07 62 | 0x253b42, 0x253ba6, 0x253bfc, 0x2679d2, 0x2e0766, 0x3db3c0, 0x5427d6, 0x586a78, 0x5ab58c, 0x6dcb90, 0x6e376e, 0x897448 |
| [Proven-from-binary] | mov.w r4,#0xf00; 4f f4 70 64 | 0x253bbc, 0x253d74, 0x253e1c, 0x253e46, 0x2679aa, 0x8dcd0e |
| [Proven-from-binary] | mov.w r1,#0x870; 4f f4 07 61 | 0x253bc0, 0x253d78, 0x253e20, 0x253e4a, 0x267980, 0x609446, 0x67b806 |
| [Proven-from-binary] | mov.w r2,#0xf00; 4f f4 70 62 | 0x253bd6, 0x253d6a, 0x253e38, 0x253e5a, 0x3d718e |
| [Proven-from-binary] | mov.w r0,#0xf00; 4f f4 70 60 | 0x26797c |
| [Proven-from-binary] | mov.w r0,#0x870; 4f f4 07 60 | 0x2679ae, 0x3cf33c |
| [Proven-from-binary] | cmp.w r6,#0xf00; b6 f5 70 6f | 0x27a034 |
| [Proven-from-binary] | cmp.w r5,#0x870; b5 f5 07 6f | 0x27a03a, 0x7b1050 |
| [Proven-from-binary] | and r2,r0,#0xf00; 00 f4 70 62 | 0x2ef4f4, 0x2ef640, 0x70c768, 0x70c7e6, 0x70c9f6 |
| [Proven-from-binary] | mov.w lr,#0x870; 4f f4 07 6e | 0x3db3f6 |
| [Proven-from-binary] | cmp.w r3,#0x870; b3 f5 07 6f | 0x44f038, 0x5feb0a, 0x7582de, 0x75831c, 0x8b73ca, 0x8b74ae, 0x90ac8e |
| [Proven-from-binary] | cmp.w r1,#0xf00; b1 f5 70 6f | 0x55eae0 |
| [Proven-from-binary] | and r0,r0,#0xf00; 00 f4 70 60 | 0x579c2c |
| [Proven-from-binary] | and r3,r6,#0xf00; 06 f4 70 63 | 0x57a072 |
| [Proven-from-binary] | cmp.w r2,#0x870; b2 f5 07 6f | 0x608880, 0x8975b2 |
| [Proven-from-binary] | cmp.w r1,#0x870; b1 f5 07 6f | 0x72d41c |
| [Proven-from-binary] | mov.w ip,#0xf00; 4f f4 70 6c | 0x730086 |
| [Proven-from-binary] | mov.w fp,#0x870; 4f f4 07 6b | 0x73009c |
| [Proven-from-binary] | cmp.w r3,#0xf00; b3 f5 70 6f | 0x7582d6, 0x7bd098, 0x7bd232, 0x7be744, 0x8975a6, 0x8b73c2, 0x8b74a4, 0x90ac84 |
| [Proven-from-binary] | cmp.w r4,#0xf00; b4 f5 70 6f | 0x7b1056, 0x8db486 |
| [Proven-from-binary] | cmp.w r0,#0x870; b0 f5 07 6f | 0x7b85a4, 0x7b8682 |
| [Proven-from-binary] | cmp.w r0,#0xf00; b0 f5 70 6f | 0x7b861c |
| [Proven-from-binary] | cmp.w r2,#0xf00; b2 f5 70 6f | 0x7bbf12, 0x7bd31a |
| [Proven-from-binary] | mov.w r5,#0xf00; 4f f4 70 65 | 0x86eadc |
| [Proven-from-binary] | cmp.w r6,#0x870; b6 f5 07 6f | 0x8db48c |
| [Proven-from-binary] | and ip,r3,#0xf00; 03 f4 70 6c | 0x90fb8e |
| [Proven-from-binary] | and r8,r3,#0xf00; 03 f4 70 68 | 0x90fc4c |

- [Proven-from-binary] The 3840×2160 conversion in mxfIfo_CommonSequence::CnvResolutionMBtoMPR is a separate switch: mov.w r3,#0xf00 at 0x897442 and mov.w r2,#0x870 at 0x897448, followed by halfword stores at 0x8973ca/0x8973cc. Direct callers include 0x89470e, 0x8a1770, 0x8a1b52, 0x8a2cb2, and 0x8a2dda. No static edge from these callers to the RTOS XAVC-S open handler was found.
- [Proven-from-binary] MprLibCore also handles aspect independently of dimensions. GetPictureAspectForCodecDrv at 0x85d6c4 maps enum 0 to byte 2 and enum 1 to byte 3; other values map to byte 0, stored through [r1] at 0x85d6da. MprLibCore::EncOpen calls it with input [r5,#0x18] at 0x85dc3e and writes a separate local byte at local offset +0x4f. GetPictureSize does not change that aspect field.
- [Not confirmed statically; lead] The immediate census includes many setters, comparisons, and masks outside the two named resolution converters. Their exact bytes are reported above, but their callers and roles were not all resolved to movie-record geometry. In particular, no separate libmpr bitrate/level lookup was proven to be selected by the new WxH. The geometry patch does not itself update the independent VAspect-derived byte.

## 7. Pool 665 capacity check (Tier 1B)

- [Proven-from-binary] FUN_63729a6c at av-cam VA 0x63729a6c/file offset 0x163a6c is a three-instruction message-header helper: bytes 01 4b load a literal at 0x63729a74; bytes 40 f8 04 3c store that word at [r0-4]; bytes 70 47 return. The literal bytes 0e 00 59 00 are tag 0x0059000e. This function has no pool-size lookup.
- [Proven-from-binary] FUN_63729e60 builds a 0x50-byte request: movs r2,#0x50 at 0x63729e72; allocation call at 0x63729e86; pool-ID argument r7 is stored at [r4,#4] at 0x63729e96; the next argument r8 is stored at [r4,#8] at 0x63729e9c; the header helper is called at 0x63729ea6; a virtual call follows at 0x63729eb4. No byte-capacity table is read in this span.
- [Proven-from-binary] The three DMM records at 0x63de8ed8/file offset 0x822ed8, 0x63de8f80/0x822f80, and 0x63de9028/0x823028 each begin with u32 values {3840,2160,3840,2160,1,665}; bytes at the first record are 00 0f 00 00 70 08 00 00 00 0f 00 00 70 08 00 00 01 00 00 00 99 02 00 00. These records carry pool ID 665, not its byte capacity.
- [Not confirmed statically; lead] The capacity behind pool ID 665 is unresolved. The stated 7% Tier-1B increase cannot be shown to fit from FUN_63729a6c or the DMM records. Tier-1A is fewer pixels than stock 4K, but this trace does not prove its allocator capacity either.

## 5. Candidate libmpr patch recipe

- [Proven-from-binary] The only directly verified libmpr code site that makes GetPictureSize(enum 3) return the output dimensions is the pair at file offsets 0x85d7d2 and 0x85d7d8. Because .text file offset equals VA, the file offsets are the same as the VAs.

| Target | Offset | Before bytes / instruction | After bytes / instruction |
|---|---:|---|---|
| 3456×2304 | 0x85d7d2 | 4f f4 70 63 / mov.w r3,#0xf00 | 4f f4 58 63 / mov.w r3,#0xd80 |
| 3456×2304 | 0x85d7d8 | 4f f4 07 63 / mov.w r3,#0x870 | 4f f4 10 63 / mov.w r3,#0x900 |
| 3648×2432 | 0x85d7d2 | 4f f4 70 63 / mov.w r3,#0xf00 | 4f f4 64 63 / mov.w r3,#0xe40 |
| 3648×2432 | 0x85d7d8 | 4f f4 07 63 / mov.w r3,#0x870 | 4f f4 18 63 / mov.w r3,#0x980 |

- [Proven-from-binary] If the separate 0x94f884 lookup is also used with the new dimensions, its packed WxH word is at offsets 0x94f884 and 0x94f890. For Tier 1A each 00 0f 70 08 becomes 80 0d 00 09; for Tier 1B each becomes 40 0e 80 09. Changing both rows preserves either third-byte key and leaves IDs 13/14 unchanged. [Not confirmed statically; lead] These are not GetPictureSize rows, and the current trace does not prove this table participates in 4K24 open.
- [Proven-from-binary] The getter patch changes its width and height independently in two Thumb instructions. It does not change the separate aspect field at local +0x4f, the format-5 RTOS table keys, the DMM geometry records, the APL resolution lookup, or any potential bitrate policy.
- [Not confirmed statically; lead] Consequently these bytes are a candidate to steer GetPictureSize(enum 3), not a proven complete recipe to make the 0x88-byte RTOS request contain 3648×2432. The user-space request builder and IPC handoff remain unresolved.
- [Proven-from-binary] An on-disk edit targets the listed file offsets. A loaded-memory edit targets the mapped address (load base + VA), not the file offset interpreted as an absolute address; .text is normally executable/read-only after load, and a runtime code change also needs the platform’s instruction-cache synchronization. No patch was applied.

## 6. Is an RTOS edit required?

- [Proven-from-binary] Yes for the format-5 XAVC-S open path: libmpr alone is insufficient. action_open_command at 0x639f45c4 receives req in r5, logs req+8 at 0x639f4654 and req+0xa at 0x639f4684, and matches table values against those halfwords at 0x639f46b0–0x639f46bc. Its format selector compares table row +0 with req+0x14 at 0x639f4690–0x639f4694.
- [Proven-from-binary] Raw create_ch row 4 at VA 0x63e38a78/file offset 0x872a78 begins with 04 00 and is a format-4 row. It is not the XAVC-S format-5 row family. Raw row 37 at VA 0x63e38fa0/file offset 0x872fa0 begins with 05 00 and contains 3840×2160 at +0x18/+0x1a. Rows 37–42, not row 4, are the six format-5 4K rows relevant when req+0x14 is 5.
- [Proven-from-binary] For req+0x14 values 5–7, FUN_639f44ec enters its table-copy branch: it computes create_ch + row_index×0x28 at 0x639f4530–0x639f4534, loads row +0x18 at 0x639f453c for width, and loads row +0x1a at 0x639f4544 for height before storing the geometry record. The hard-coded 3840/2160 pair at 0x639f4564/0x639f456a is a fallback for the other selector branch; it is not the format-5 table-copy path.
- [Proven-from-binary] The second table, config_start_param_avc at 0x63e34054, has format-5 rows 37–42 with width/height at row +4/+6. Its matcher FUN_639f1e78 is called from action_open_command at 0x639f4622 and compares requested width/height to those table fields. These geometry fields select the matching AVC configuration row, which also carries the row’s profile/rate parameters.
- [Proven-from-binary] The exact table fields for both format-5 row families are below. The paired bytes are 3840/2160; Tier-1A would replace them with 3456/2304, Tier-1B with 3648/2432. For row-specific XAVC-S variants, changing all six format-5 4K rows preserves their existing non-geometry keys.

| Row | create_ch W/H VA (file offset) | config_start_param_avc W/H VA (file offset) |
|---:|---|---|
| [Proven-from-binary] 37 | 0x63e38fb8/0x63e38fba (0x872fb8/0x872fba) | 0x63e34ecc/0x63e34ece (0x86eecc/0x86eece) |
| [Proven-from-binary] 38 | 0x63e38fe0/0x63e38fe2 (0x872fe0/0x872fe2) | 0x63e34f30/0x63e34f32 (0x86ef30/0x86ef32) |
| [Proven-from-binary] 39 | 0x63e39008/0x63e3900a (0x873008/0x87300a) | 0x63e34f94/0x63e34f96 (0x86ef94/0x86ef96) |
| [Proven-from-binary] 40 | 0x63e39030/0x63e39032 (0x873030/0x873032) | 0x63e34ff8/0x63e34ffa (0x86eff8/0x86effa) |
| [Proven-from-binary] 41 | 0x63e39058/0x63e3905a (0x873058/0x87305a) | 0x63e3505c/0x63e3505e (0x86f05c/0x86f05e) |
| [Proven-from-binary] 42 | 0x63e39080/0x63e39082 (0x873080/0x873082) | 0x63e350c0/0x63e350c2 (0x86f0c0/0x86f0c2) |

- [Not confirmed statically; lead] The exact 4K24 sub-row among 37–42 depends on the upstream values that populate req’s other match keys. The rows with selector value 2 are plausible 24p candidates if that tag is the frame-rate code, but the writer of those fields was not traced here. The six rows are all 4K format-5 records; no single row is asserted as the 24p selection.
- [Proven-from-binary] A separate dimension-indexed lookup exists in the RTOS mode-setting path. FUN_6396c230 copies input width/height from parameter +4/+6 into a local record and calls FUN_637791b8 at 0x6396c2e0. The reader compares requested width at 0x637791e0 and height at 0x637791ec against a 0x10-byte-stride table row, then checks additional keys and returns row +0xc. Its rows at 0x63e08b3c and 0x63e08b4c (file offsets 0x842b3c and 0x842b4c) both start with packed 3840×2160; the first row has tags 2 and 0, the second tags 3 and 0x13. If this mode-setting path receives the new dimensions, those two resolution words also need to change for it to match.
- [Not confirmed statically; lead] FUN_6396c230 is reached from the 0x6396c0f8 mode-setting helper, but the resolved graph does not show a direct edge from action_open_command to that lookup. Its necessity to the exact open command is therefore not proven; it is a separate live candidate gate.
- [Proven-from-binary] The lower-priority literal at 0x6368631c/file offset 0x0c031c is 00 0f 70 08. Its helper at 0x6368630c loads [r0,#0x38], compares it to that literal, and returns an equality result; caller 0x63c4658a branches on it. This is a real packed-4K equality check, but the object is not statically tied here to the 0x88 open request.
- [Proven-from-binary] The sibling table at 0x63e33e78 begins with 3840×2160 and is a different format family from the format-5 rows above. The still/aspect table at 0x63e6726a contains packed 3840×2160 and 3840×2560 entries; it is not called by the traced action_open path. Its presence does not remove the two format-5 open-table requirements.
- [Proven-from-binary] The DMM geometry records at 0x63de8ed8, 0x63de8f80, and 0x63de9028 contain two width/height pairs each and pool ID 665. Those geometry words are additional fields to review when changing raster size. For Tier 1B the pool’s byte capacity is unresolved, and the required FE vertical-register updates remain separate from this libmpr trace.

**Answer:** [Proven-from-binary] The RTOS IMOLA table edits are required for the format-5 XAVC-S open path: update the relevant create_ch row(s) 37–42 and the matching config_start_param_avc row(s) 37–42. Patching libmpr alone does not suffice. [Not confirmed statically; lead] Also review the separate APL mode lookup and the 4K equality helper if their callers are active for this request; the user-space 0x88 sender and pool-665 capacity are not resolved by these binaries’ traced paths.
