# Route F YUV Trace

Observation-only wrapper for command-table slot 136 at `0x64718df4`. It calls
the stock thunk, reports `geometry_writes=0`, and changes no firmware `.text`
or geometry. ON temporarily installs the dispatch pointer and trampoline in its
reserved scratch window; OFF restores the stock pointer before reading data.

## Latest capture evidence

C0256 recorded cleanly at 3840×2304, High@L5.1. Its
`route_f_yuv_probe_5.log` shows `owner+0x4bc8` (`0x64379844`) was all zero on
slot-136 call 1, before the first `ImolaEncAPicture` packet had been sent.
`0x639e08c8` clears the 0x20c-byte owner buffer at construction;
`0x639e3080` copies a packet to it only after queue/validation gates and leaves
it intact. `encode_picture_loop` has paths that skip that copier, so an early
slot callback can legitimately see zeros.

The trampoline now counts every slot-136 call with an atomic increment. After
the stock callback returns, it retries unless dword 0 at `owner+0x4bc8` equals
the initialized `0x000000ff` sentinel. It records `slot136_calls`, the call
ordinal that first latched a packet, the source VA (`owner+0x4bc8`), and the
first 24 packet words before publishing DONE. Packet word semantics beyond
this sentinel remain unresolved.

## Current OFF dump

- Up to eight `0xb3c`-stride picture-info records: active rows (`flag438=1`)
  dump only `+0x00..+0x3f` (`McAvcYcData`) plus `+0x174/+0x178` summaries.
- Seven complete `0x24`-byte YC table rows, `0x6433a354..0x6433a44f`.
- APL active-bank snapshot `[0x641f0974,0x641f0994)` and eight port rows
  `[0x641ef754,0x641ef914)`, both mutable `.bss` mapped as `PROT_READ`.

The table's Row 1 at `0x6433a378` has 3840×2160, first ID `0x02d7`, and second
ID `0x02d9`. Its `+0x0a/+0x0c` width/height pair is copied by `0x63d41680` to
sequence `+0x14e/+0x150`. The seven rows are zero in the firmware file and no
ROM initializer has been identified. Selector kind `0x10`/sub-1 returns its
input unchanged; the four packet words passed through it are not resolved
physical addresses or identified Y/UV fields.

APL bank and port data are runtime state. The ranges are inside the firmware
zero-fill `.bss` interval `0x64045400..0x64696c00`; the port table has
`0x38`-byte rows written by `apl_mov_set_dma_addr` (`0x63777a34`). Their raw
words may help correlate runtime configuration, but their pitch/address
semantics are not established. The trace has not found a 2160-line pixel-writer
clamp.

## Wave 116b scratch extension and build

- [Inferred] The Wave 116b module is 8,040 bytes, SHA-256
  `ea2561b16473a1de4179b534666dcdab473498328dab696a7284f1d49d8b5c19`.
  The pinned-firmware build passed its source, CFG, relocation, stack, RTOS
  trampoline, branch, ABI, and SMOD gates; it reports `bss/f34=0` and no
  out-of-bounds branches. Evidence: `build_route_f_yuv_probe.py` output.
- [Inferred] The window at `0x64696300` is `0x200` bytes. Its layout is:
  telemetry `0x00..0x3f`, packet snapshot `0x40..0x9f`, 18-word mid-REC
  snapshot `0xa0..0xe7`, trampoline `0xe8..0x187`, and slack
  `0x188..0x1ff`. Evidence: `route_f_yuv_probe.c` constants and the source
  layout gate.
- [Proven-from-firmware] The expanded window `0x64696300..0x646964ff` lies
  inside firmware zero-fill `0x64045400..0x64696c00`. Evidence: pinned
  `av-cam.bin` memory-range review recorded in the Wave 116b brief.
- [Inferred] The range is disjoint from the registered overlay intervals:
  `RouteFStage3B1b` `0x64695f00..0x6469607f`, `VcdPatch2304`
  `0x64696100..0x6469617f`, and `RouteFStage3B2`
  `0x64696200..0x646962ff`. The build gate checks the half-open ranges and
  reports the inclusive window end as `0x646964ff`; the extension
  `0x64696480..0x646964ff` overlaps none of them. Evidence: builder
  `OVERLAY_RANGES` and the passing scratch gate.
- [Inferred] ON's zero precheck, `zero_window()`, and `window_is_zero()` use
  `WINDOW_SIZE`, so they cover all `0x200` bytes and report the first dirty
  byte. Evidence: C loops and the source contract gate.
- [Inferred] `TRAMP_OFFSET=0xe8`, `TRAMP_CAPACITY=0x118`, and the trampoline
  image is `0xa0` bytes, leaving `0x78` bytes of headroom. `TRAMP_VA` is
  `0x646963e8`; the hook value logged by ON is `0x646963e9`. Evidence: build
  constants, scratch gate, and trampoline disassembly.
- [Inferred] OFF retains the two full `0xac`-byte cached rows at
  `0x641f06cc` and `0x641f0778`; mid-REC appends their `+0x6c` words at
  indices 16 and 17 without changing the first 16 addresses. Evidence:
  source address array, OFF dump calls, and decoder selftest.
- [Inferred] The standalone module was built and statically gated only. It has
  not been armed or run on camera; this build cannot show live snapshot values,
  cache behavior, recording output, or geometry. Evidence: this build's
  artifact and gate outputs contain no runtime capture.

Build command:

```sh
python3 -I -B route_f_yuv_probe_mod/build_route_f_yuv_probe.py
```

[Inferred] Pipeline (binding): Claude owns experiment design, evidence
judgement, and verification; Codex owns disassembly, decompilation, helper C,
builds, and hash pinning. Carry this rule into any handoff for the probe.

## Wave 120 update

- [Proven-from-firmware] The probe now samples P1 counter `0x641ef500` and the
  two words at `0x64355958/0x6435595c` in the mid-REC snapshot and the OFF
  dump. The table's expected-handle identity remains unresolved; preserve these
  as raw values. Evidence: Wave 120 static trace and probe address lists.
- [Proven-from-firmware] `0x63d2c33e` is `ldr r0,[r0]; bx lr`, so it has no
  fixed object address. The probe omits `seq+0xd64`. Evidence: pinned image
  instruction bytes at file offset `0x76633e`.
- [Inferred] The Wave 120 snapshot has 21 words (`0x54` bytes) at scratch
  `+0xa0`; the trampoline moves to `+0xf4` (`0x646963f4`) and remains 160 bytes
  inside a 268-byte capacity, leaving 108 bytes. Indices 0–17 are preserved;
  indices 18–20 are P1, global table word 0, and global table word 1.
  Evidence: C/assembly constants and passing builder capacity/trampoline gates.
- [Inferred] The module has no `.text` patch. ON still temporarily redirects
  the command-table data slot and copies its trampoline into the reserved
  scratch window; the module was built only and was not armed or run on camera.
  Evidence: module source and build output.

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does
the doing. Disassembly, decompilation, helper C, builds, and hash pinning are
Codex work; experiment design, evidence judgement, and verification stay with
Claude.
