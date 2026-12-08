# A7 III (ILCE-7M3, fw 4.04) — Reverse-Engineering & Test Kit

Working fork and reverse-engineering notes built on top of **[ArcaneLantern/a7iii-open-gate-test](https://github.com/ArcaneLantern/a7iii-open-gate-test)**.

> **Credits:** All base USB/service tooling (`CT1`, `K1`, `K2` / `m3og`), helper ELF build pipeline, SHA-256 pinning, and open-gate test kits (`v1`–`v14`, `test1`–`test17`) are by **ArcaneLantern** ([`arcanelantern/a7iii-open-gate-test`](https://github.com/ArcaneLantern/a7iii-open-gate-test)). See [`PROVENANCE.json`](PROVENANCE.json) and [`LICENSE`](LICENSE) for upstream attribution.

---

## Documentation Index

All detailed findings are maintained in [`docs/`](docs/), tagged by confidence (**[verified]** = read directly from public 4.04 `av-cam.bin` at flat load `VA = file_offset + 0x635C6000`; **[decomp]** = from Ghidra decompilation; **[hypothesis]** = unconfirmed):

| File | Contents |
|---|---|
| [`docs/README.md`](docs/README.md) | Docs index and tagging legend |
| [`docs/00-overview.md`](docs/00-overview.md) | Goals, BIONZ X hardware context, `av-cam.bin` layout, toolchain |
| [`docs/01-open-gate.md`](docs/01-open-gate.md) | Open gate: freeze mechanism, why data patches stall, Path A (`FUN_63b74f28` VTOTAL generator) & Path B |
| [`docs/02-ten-bit.md`](docs/02-ten-bit.md) | 10-bit 4:2:2: AVC/HEVC profile tables, verdict, tooling caveat |
| [`docs/03-address-map.md`](docs/03-address-map.md) | Consolidated 4.04 virtual address reference |
| [`docs/04-status-next.md`](docs/04-status-next.md) | Current status, next Ghidra & camera steps, open questions |
| [`docs/05-audit-2026-12-01.md`](docs/05-audit-2026-12-01.md) | Independent audit of firmware, tests, videos and conflicting handoffs |
| [`docs/06-real-10bit.md`](docs/06-real-10bit.md) | Settles "is there real 10-bit?" — no (8-bit source); why it is architectural |
| [`docs/07-opengate-vs-bionzx.md`](docs/07-opengate-vs-bionzx.md) | Why the A6400 bionz-x open-gate mod is emulation-only and does not port |
| [`docs/08-mod-portability-triage.md`](docs/08-mod-portability-triage.md) | Triage of every bionz-x-research mod for A7III |
| [`docs/09-bitrate-table-map.md`](docs/09-bitrate-table-map.md) | `config_start_param_avc` bitrate table — full record map |
| [`docs/10-deep-analysis-a7iii.md`](docs/10-deep-analysis-a7iii.md) | Systematic whole-binary RE plan, KPI scorecard, domain shards |
| [`docs/11-deep-analysis-findings.md`](docs/11-deep-analysis-findings.md) | Deep-analysis findings in the encoder/YC shard: five addressing channels, `fileformat` map, the absent `YcBitDepth` setter, methodology rules |

---

## Goals & Hardware Context

1. **Open gate** — full-height 3:2 sensor readout instead of the cropped 16:9 4K window.
2. **10-bit 4:2:2** — internal 10-bit recording instead of 8-bit 4:2:0.

- **Body / Firmware:** Sony A7 III (`ILCE-7M3`), **BIONZ X**, firmware **4.04**.
- **Stock output:** 8-bit 4:2:0 H.264 (XAVC S), 4K up to 100 Mbit/s; 8-bit even over HDMI.
- **Firmware image (`av-cam.bin`):** single ~18.4 MB LIRO image (`ORIL` magic at `+0x04`), flat-loaded at **`VA = file_offset + 0x635C6000`**. Runtime/BSS tables (`0x64xxxxxx`) are zero at rest in the image and populated in RAM at mode-init. Codec chip firmware lives separately in `vcd_firmware.bin`.
- **Shared-codebase caveat:** 4.04 shares strings and enum tables with newer BIONZ XR bodies (A7 IV / A7S III), so capability names in `av-cam.bin` do not by themselves prove hardware support.

---

## Current Status

### 1. Open Gate (`docs/01-open-gate.md`)

- **Why capture-side patches freeze:** the taller frame arrives whole, but the receiver's `VTOTAL` (`3734` in `rt_t18` `0x641fece8` / `rt_t40` `0x641ff674`) is **invariant** across stock, `test14`, and a `size_rows` raise to `3468`. Frame 1 never completes before the next start → `camlog` shows `misfire?:Resource61`, `imgSGC/ZpdPreSGC: Last frame is not started`, and `DrvSgc0Start … H455,V3300`.
- **What those tables actually are (2026-12-07, Wave 41):** `rt_t18` and `rt_t40` are each exactly 2444 bytes = **47 rows x 52**, 26 halfword columns per row. `c0` is the mode base constant (4758 for 24p/NTSC), `c2 = c0 - 0x400` is the `3734` above, `c21 = c0 - 0x500` is the `3478` sibling, and `c12 == c13` is the drive V. **The `V3300` of `DrvSgc0Start` is `c12`/`c13` of row 25, whose own `c2` is 3236** — so the `3734` column and the live drive V are different quantities, and the ten byte offsets earlier waves watched are one column (`c2`) of ten rows. Decode with [`linux/rt_table.py`](linux/rt_table.py) (37-gate selftest). Separately: `FUN_63b652d0` stores its computed VTOTAL into its **fourth argument** at `+0x72`/`+0x74`/`+0x76`/`+0x78`, a caller-supplied descriptor of at least `0x1b2` bytes — not into these tables — so a *null* result in `rt_t18` does not by itself falsify a VTOTAL lever.
- **The bias was measured, and nothing moved (2026-12-07, Wave 44/45):** a 320 bias sat in `0x643451a8` through a recording; afterwards `sgc1_param` (where the kit reads the camera's own `H455 x V3300`) was byte-identical to stock, as were `rt_t18`/`rt_t40` in all 1222 halfwords each. The null is **ambiguous**, and Wave 45 found why: `0x63b652d0` is one arm of a four-way dispatch in its only caller `0x63b7081c`, behind **byte +6 of `0x64616546`** — non-zero there and `0x63b6ed18` runs instead, so the generator never executes. The read-only dump now carries that byte as the `mode_sel` range. Its sibling fact is more useful still: the descriptor the generator writes VTOTAL into (`+0x72`/`+0x74`, bias-fed addend raw at `+0x4e`) is **the same object on all four arms**, so one address would read out every path.
- **Path A — VTOTAL Generator ([verified + decomp]; BLOCKED on-camera since 2026-11-28):**
  - `rt_t18` / `rt_t40` are zero at rest in `av-cam.bin` and generated at Movie-mode init by **`FUN_63b74f28`**.
  - In 24p/NTSC, `FUN_63b74f28` selects base constant **`0x1296` (`4758`)** (literals at `0x63b7536c`, `0x63b7539c`, `0x63b75414`) and computes `VTOTAL = 4758 − 0x400 = 3734` (sibling `3478 = 4758 − 0x500`).
  - ~~Because `FUN_63b74f28` is **ROM code** (`0x63b7xxxx`), patching the base constant or VTOTAL derivation persists across mode-init.~~ **Withdrawn — falsified on camera.** `test18` patched code immediates at `0x63b65f48` (the receiver V-total baseline in `FUN_63b652d0`), verified the write by read-back, and the camera **restored the code bytes** while a data byte written in the *same apply* persisted. Executable code in this region is not RAM-patchable by the kit, so "it is ROM, therefore the patch sticks" does not hold for any code lever, `FUN_63b74f28` included. See [`docs/01-open-gate.md`](docs/01-open-gate.md) §UPDATE 2026-11-28 and [`docs/04-status-next.md`](docs/04-status-next.md).
  - **Status:** open gate is a **confirmed wall** for the RAM-patch kit. A C-level decompilation of `FUN_63b74f28` remains useful documentation, but a kit step built from it cannot persist. Only a permanent reflash could target it (brick risk, out of scope).
- **Path B — Receiver-side tolerance (parallel option):** patch the SGC frame-start predicate (`0x637a8928` / `0x637a8948`) or `SetZpdPreOutParams` resource-busy check (`0x637a1e26`), complementary to upstream kit `v14` (`test16`/`test17` sensor-row trimming).
- **Working fallback:** a 4-byte sensor-window patch (`0x646f0320 +0x10aa/+0x10c2/+0x10da/+0x10f2`) cleanly shifts the 4K frame ~9% vertically.

### 2. 10-bit 4:2:2 (`docs/02-ten-bit.md`)

- **Current verdict:** likely a **processor-generation wall** (BIONZ X emits 8-bit everywhere, including HDMI), though the encoder config path itself is parameterized.
- **Profile tables [verified]:** `FUN_639f1e78` picks a row and `FUN_639f12bc` copies `Profile` (`+0x25`), `Level` (`+0x26`), `ChromaFormat` (`+0x27`), and `BitDepth` (`+0x28`) into `enc_open`:
  - **AVC table (`0x63e34054`, 148 × 100):** 4K rows (`0–5` fmt `0x04`, `37–42` fmt `0x05`) are `100 / 1 / 0` (High, 4:2:0, 8-bit). Rows `43–65` (`0x63e35120`, fmt `0x05`, ≤1080p) already hold **`122 / 2 / 1`** (High 4:2:2, 4:2:2, 10-bit).
  - **HEVC table (`0x63e33e74`, 4 × 96):** 4K/1080p Main, 4:2:0, 8-bit.
- **Tooling caveat:** verify any `open_gate_tenbit` helper binary before trusting it — if its patch block table matches `test14.so` instead of targeting `0x63e34054`, it only reproduces the open-gate freeze. A clean 10-bit test must target the 4K rows in `0x63e34054` directly.

---

## Key 4.04 Addresses (Summary)

Full table in [`docs/03-address-map.md`](docs/03-address-map.md).

| Subsystem | What | VA (`0x635C6000` base) |
|---|---|---|
| Open gate (Path A) | VTOTAL generator `FUN_63b74f28` | `0x63b74f28` |
| Open gate (Path A) | Mode base `0x1296` (4758) literals | `0x63b7536c`, `0x63b7539c`, `0x63b75414` |
| Open gate (Path A) | Receiver VTOTAL runtime tables (`3734`) | `0x641fece8` (`rt_t18`), `0x641ff674` (`rt_t40`) |
| Open gate (Path B) | `imgSGC` / `ZpdPreSGC` start & predicate | `0x637a8948`/`28`, `0x637abd88`/`68` |
| Open gate (Path B) | `SetZpdPreOutParams` busy check | `0x637a1e26` |
| Open gate (fallback) | Sensor-window reglist (`+0x10aa/+c2/+da/+f2`) | `0x646f0320` |
| 10-bit | Row selector / field-copy | `0x639f1e78` / `0x639f12bc` |
| 10-bit | AVC profile table (4K rows `0–5`, `37–42`; 1080p 10-bit `43–65`) | `0x63e34054` |
| 10-bit | HEVC profile table (4 × 96) | `0x63e33e74` |

---

## Naming Note

Test numbers collide between upstream and local work:
- **Upstream kit (`arcanelantern/a7iii-open-gate-test` v14):** `test16` / `test17` are sensor-row trimming tests (`rows 329..3832` / `281..3784`).
- **Earlier local notes:** `test16` referred to a `size_rows` (`3376 → 3468`) raise combined with `test14`.

---

## Running the Kit (macOS / Windows)

- **Safety:** all kit operations patch **working memory (RAM) only** — nothing is flashed to NAND. A **10-second battery pull** or `putback` reverts the camera to stock 4.04. Every helper `.so` is SHA-256 pinned in `windows/tools/camera_tests/K2_open_gate/m3og.py` and checked before upload.
- **macOS launchers:** `macos/` (`setup.command`, `open_gate_dump.command`, `open_gate_test*.command`, `open_gate_putback.command`).
- **Windows / shared tools:** `windows/tools/camera_tests/K2_open_gate/` (`m3og.py`, `helper/m3og.c`, `helper/m3og_design.h`).
- **Logs & dumps:** written to `windows/camera_private/M3K2_<timestamp>_<step>/`.
- **Additional guides:** [`PMHOME_TEST.md`](PMHOME_TEST.md), [`PROVENANCE.json`](PROVENANCE.json).
