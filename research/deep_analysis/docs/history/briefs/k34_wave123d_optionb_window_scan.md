# Task: Wave 123d — Option B Cold-Window Scan (read-only, scan-and-report ONLY, no build) for the `WallB1GateTrace` trampoline (A7 III FW 4.04)

## Status: Option A BLOCKED (its band is a `0xde` test-fill buffer). Find a clean `0x400` window for executable trampoline code. SCAN AND REPORT ONLY — do NOT build, do NOT arm.

## Ground Truth
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Read 32-bit literals only at 4-byte-aligned addresses.
- **Why Option A was rejected:** the Wall-A band `0x64695f00..0x646962ff` is written by a registered test/service callback `0x63a873ec` that fills `0x646963a0` with byte `0xde` (`0x200` bytes) and zero-fills `0x646961a0` (`0x200` bytes). Its Movie/Menu reachability is behind unresolved indirect vtable dispatch, so it cannot be proven safe. A `.text` trampoline there risks executing `0xde` garbage if the callback ever fires mid-REC — unacceptable for executable code (unlike the data mods that previously ran in that band, where a fill is merely a corrupt reading).
- **The window will hold EXECUTABLE trampoline code** (~0xa0 bytes) plus a read/write accumulator (~0x160 bytes), total `0x400`. It is far more sensitive than a data scratch: ANY firmware write into it during Movie 4K standby/REC/STOP/Menu could crash the camera, and any firmware READ of it could fetch our code/data as if it were the expected structure.
- **Hook site / branch range:** trampoline must be within Thumb-2 `B.W` ±16 MiB of `0x63777828` (i.e. trampoline VA in roughly `0x62777828..0x64777828`). The scan region below is comfortably in range.
- **Known references near the search region (from Wave 123c Track 2):** nearest GOT value below `0x64695f00` is `0x64695d9c` (slot `0x64754c24`, loaded at `0x63a7a242`, reads 4 bytes at offset 0, ends `0x64695d9f`); PIC bases `0x64695310` (1 byte r + 1 byte w at offset 0) and `0x64695311` (through +2, highest `0x64695313`). These are examples, NOT a complete census of the search region.
- **Goal:** identify one or more `0x400`-byte windows that are provably cold for EXECUTABLE use, each fully characterized, and RECOMMEND the best. Build is a separate later brief after external review.
- **DO NOT touch the camera, service mode, USB or sudo. Do NOT build any `.mod`. Do NOT arm anything. Do NOT edit `.text`. This is a read-only static scan-and-report.**

## Window acceptance criteria (a candidate must meet ALL)
1. **All-zero** in the static image across the full `0x400`.
2. Inside the mappable zero-fill DRAM range `0x64045400..0x64696c00` and within `B.W` range of `0x63777828`.
3. **No GOT slot anywhere in the image holds a value that lands inside the window** (full `gotxref` census, not just nearest). For any that does, the window is rejected unless the loading function is proven unreachable in Movie/Menu AND does not `0xde`/zero/struct-fill the window.
4. **No PIC base + accessed-offset envelope reaches into the window** (full `picxref`/`picmap` census).
5. **The nearest referenced symbol BELOW the window ends before the window base** (preceding-symbol extent audit, as in Wave 123c Track 2).
6. **Not a fill/copy target:** a `recscan.py copies`/fill census must show no `memset`/`memcpy`/byte-fill routine writing into the window.
7. **Avoid the `.bss`-interior trap:** do NOT pick the largest arbitrary zero run. Prefer a window immediately below a KNOWN module region or bounded by audited small symbols, where the preceding object's extent is provable — not mid-array/mid-stack space whose base reference is far away.

## Execution Rules
1. **Read-only static scan.** No builds, no camera, no arming.
2. Use `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`, `functions.json`.
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3, then consolidate and rank candidates.
4. Sub-agent budget: <= 32 lines each.

---

## Parallel Read-Only Sub-Agent Tasks

### Sub-Agent 1 — Reference census of `0x64695000..0x64695eff` and just below
- **Questions:**
  1. Full `gotxref` census: list EVERY GOT slot whose stored value lands in `0x64694c00..0x64695eff`, with slot, loader site, value, and loading function. Identify any `0x200`-stride sibling pattern (like the rejected band's `0x646961a0/63a0/65a0`).
  2. Full `picxref`/`picmap` census over the same range: every PIC base and its max accessed offset.
  3. From those, report the LARGEST contiguous `0x400`-aligned-ish run with ZERO references of either kind, and the nearest referenced symbol immediately below it (extent).

### Sub-Agent 2 — Fill/copy and callback-writer census for the search region
- **Questions:**
  1. `recscan.py copies`/fill census: does any `memset`/`memcpy`/byte-fill routine write into `0x64695000..0x64695eff`? List destinations and byte extents. Specifically look for other `0xde`/zero debug-fill callbacks like `0x63a873ec`.
  2. Is any part of the search region a sibling of the `0x63a873ec` test-buffer family (same callback, same `0x200` stride, same vtable path)? If a candidate window is a sibling buffer, reject it.
  3. For any writer found, is its function reachable in Movie/Menu, or boot/service-only? Give the caller evidence.

### Sub-Agent 3 — Executability and a safer alternative: a dedicated far window
- **Questions:**
  1. Confirm the DRAM range used here is RTOS-executable (the probe's trampoline at `0x64696xxx` executes, so `.bss` in this band runs). State the basis.
  2. **Propose an alternative that may beat Option B:** is there a LARGE, provably-unreferenced zero region elsewhere within `B.W` range of `0x63777828` that is NOT part of any test-buffer family and NOT mid-array — e.g. a gap between named subsystems — that could host the `0x400` window with a clean preceding-symbol audit? Compare its safety to the `0x64695000..0x64695eff` candidate.
  3. Give the single best recommendation with its full reference/extent evidence.

---

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE123D_REPORT.md`; append a **Wave 123d** section to `WALL_B_TRACE.md`.
2. Present a ranked table of candidate windows, each with: base..end, all-zero check, full GOT/PIC/fill census result, preceding-symbol extent, `B.W` displacement, and a CLEAR/RESIDUAL-RISK verdict.
3. Name the single RECOMMENDED window and why. If NO window meets all seven criteria, say so and describe the closest candidate with its residual risk.
4. State explicitly: nothing was built, armed, or written; no camera touched.
5. Concise user summary (<= 25 lines). **Do not build — a separate brief will follow external review.**
