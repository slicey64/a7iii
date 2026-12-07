# Integration notes

This local index connects the supplied handoff to the wider A7 III and film-look research. The
original handoff files are preserved alongside this file. `MANIFEST.json` describes the original
bundle; it does not include this integration note.

## What this adds

- A conditional FW 4.04 development request route through `CamCore::DevelopController`, into
  `pbl_aif_set_func` and a 12-byte AIF register table.
- Bounded native evidence that the gamma-related core object and AIF channel object are assigned
  from the same bank selector in the tested initialization prefix.
- Static write-flow evidence that a separate larger resource receives JPEG marker/header bytes at
  `base + position` in the traced ready branch.

## How to read it with the older research

- The S-Log3 EC table and movie/live EC findings in
  [`docs/11-bionzx-targets-map.md`](../../../docs/11-bionzx-targets-map.md) remain their own path.
  Q6 coefficients show numerical precision, not framebuffer or encoded-video precision.
- The new AIF table is at VA `0x63E33158` / file offset `0x86D158`; it is not the RCRAW AIF base
  arrays documented later in that target map.
- The development/SplitEncode branch is not proven to be still capture, live preview, or the AVC
  movie encoder. The JPEG resource is an output destination on the traced branch, not evidence of
  high-precision source pixels.
- The actual registered controller/bank, selected AIF interface, source pixel format, and any
  still/preview connection remain unresolved. Do not use this handoff alone to select a camera
  patch point or claim a photo LUT path.

## Shared findings

The concise chronological integration is in
[`research/deep_analysis/FINDINGS.md`](../../deep_analysis/FINDINGS.md); the detailed gamma/AIF
section is in [`docs/11-bionzx-targets-map.md`](../../../docs/11-bionzx-targets-map.md).
The separate Creative Style thread now traces menu `ProcId=40` through the
`CmnViewProcessDataMgr` to `CmnViewProcessDataElementCustomCreativeStyle`, then to model key
`@M00B`, operation `0x26`, and its ParamList via the stock request dispatcher. Its remaining
registry-to-sequence and ParamList-field gaps are summarized in
[`A7M3_RESEARCH.md`](/home/brennan/bionz-x-research/mods/film_sims/live_picker/A7M3_RESEARCH.md).
This native menu route is not evidence that the separate DevelopController/SplitEncode path
provides a still-photo LUT or live-preview injection point.

The supplied `validation.json` is retained as provided. Its scripts were not rerun during this
integration, and no camera operation or firmware modification was performed.
