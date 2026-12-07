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
| [01-open-gate.md](01-open-gate.md) | Open gate: K2 VTOTAL code patch blocked; movie-aspect to native sensor-mode route remains untraced |
| [02-ten-bit.md](02-ten-bit.md) | 10-bit 4:2:2: profile tables, verdict, the mislabeled tooling |
| [03-address-map.md](03-address-map.md) | Consolidated 4.04 address reference |
| [04-status-next.md](04-status-next.md) | Where things stand and the next concrete steps |
| [05-audit-2026-12-01.md](05-audit-2026-12-01.md) | Independent audit of the current firmware, tests, videos, and conflicting handoffs |
| [06-real-10bit.md](06-real-10bit.md) | Settles "is there real 10-bit?" — no (8-bit source); the sizer proof and why it is architectural |
| [07-opengate-vs-bionzx.md](07-opengate-vs-bionzx.md) | Open gate: the A6400 bionz-x mod is emulation-only and does not port; the ExlHelper lever is deep + multi-binary |
| [Open gate REA handoff](../research/handoffs/open_gate_rea_inventory_2026-12-06.md) | Reconciles the saved Ghidra projects under `/home/brennan/a7iii` and `/tmp`, records input hashes, and gives the next REA trace target |
| [08-mod-portability-triage.md](08-mod-portability-triage.md) | Triage of every bionz-x-research mod for A7III: quick ports (slog3, HD bitrate, movie_nr) vs sensor-specific/other-binary |
| [11-bionzx-targets-map.md](11-bionzx-targets-map.md) | Wave 26 BIONZ X mod mapping (`slog3_ext`, `HD 50->100M`, `movie_nr`, and `rcraw` mapped; `rcraw` has persistent geometry tables but no verified DATA-only RAW-mode enable) |

For overall status, read **05-audit-2026-12-01.md** first. For the current open-gate route and REA trace status, read [01-open-gate.md](01-open-gate.md) and the linked 2026-12-06 workspace handoff. Older claims are superseded where the saved test timeline or newer trace inventory says so.

_Last updated: 2026-12-06._
