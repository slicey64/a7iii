# A7 III (ILCE-7M3, fw 4.04) — RE working docs

My own tracking of the reverse-engineering effort on top of ArcaneLantern's open-gate kit.
These are notes for *me*; the kit's own docs (`../README.md`, `../K2_TEST.md`) are upstream.

Everything here is tagged:
- **[verified]** — read directly out of the public 4.04 `av-cam.bin` (flat load, VA = file-offset + `0x635C6000`).
- **[decomp]** — from the Ghidra / Antigravity decompile; interpretation on top of the bytes.
- **[hypothesis]** — not yet confirmed either way.

Nothing here reproduces Sony firmware — only addresses, offsets, and field values.

## Contents
| File | What |
|---|---|
| [00-overview.md](00-overview.md) | Goals, hardware, firmware image layout, toolchain |
| [01-open-gate.md](01-open-gate.md) | Open gate: the wall, the mechanism, and the live Path A lead (the VTOTAL generator) |
| [02-ten-bit.md](02-ten-bit.md) | 10-bit 4:2:2: profile tables, verdict, the mislabeled tooling |
| [03-address-map.md](03-address-map.md) | Consolidated 4.04 address reference |
| [04-status-next.md](04-status-next.md) | Where things stand and the next concrete steps |
| [05-audit-2026-12-01.md](05-audit-2026-12-01.md) | Independent audit of the current firmware, tests, videos, and conflicting handoffs |
| [06-real-10bit.md](06-real-10bit.md) | Settles "is there real 10-bit?" — no (8-bit source); the sizer proof and why it is architectural |
| [07-opengate-vs-bionzx.md](07-opengate-vs-bionzx.md) | Open gate: the A6400 bionz-x mod is emulation-only and does not port; the ExlHelper lever is deep + multi-binary |
| [08-mod-portability-triage.md](08-mod-portability-triage.md) | Triage of every bionz-x-research mod for A7III: quick ports (slog3, HD bitrate, movie_nr) vs sensor-specific/other-binary |
| [09-bitrate-table-map.md](09-bitrate-table-map.md) | `config_start_param_avc` bitrate table — full record map |
| [10-deep-analysis-a7iii.md](10-deep-analysis-a7iii.md) | Systematic whole-binary RE plan, KPI scorecard and domain shards |
| [11-deep-analysis-findings.md](11-deep-analysis-findings.md) | What the deep-analysis effort found in the encoder/YC shard: the five addressing channels, the `fileformat` map, the absent `YcBitDepth` setter, the methodology rules |

For current status, read **05-audit-2026-12-01.md** first. It records the latest evidence and identifies older status claims that have been superseded or are not supported by the saved test timeline.

> **Note on negatives (added 2026-12-03).** [11](11-deep-analysis-findings.md) §1 documents a
> **fifth addressing channel** (GOT-indirect slot loads — 33,358 of them) that earlier analysis
> did not model. Any "no code references X" statement in these docs predates it and should be
> re-run before being relied on.

_Last updated: 2026-12-03._
