# Wave 130a — Static Audit of `rcct_DistCorrectionV` (`6`/`9`), `SpicaApi*` Lifecycle, and `0x63a45850`

**Scope:** Read-only static disassembly of [av-cam.bin](file:///home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin) (`18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Zero builds, zero camera writes, zero commits.

---

## 1. Answers to Wave 130a Questions

1. **Q1 (`rcct_DistCorrectionV` datasets `6` and `9`, and Spica coupling):**
   - `job_RCV_dataset_main` (`0x63939178`) calls `0x63d76414 -> 0x63a422fc -> 0x63a34cd4` (`rcct_DistCorrectionV`) at `0x63939632`; error `7` comes solely from `0x63a34e08: blx r3` (`[r6]->+0x14(sl)`) returning `0`, where `r6` is the dataset node returned by `0x63d76144(0x63a405e0(), id)` (`6` and `9`) and `sl` comes from `0x63a3fbdc`.
   - `job_RCV_dataset_main` does **not** call `SpicaApiSetTaneKeisuu` (`0x63a4303c` is called solely by `0x63958a62` inside `Sequence_Movie` `FUN_63958a18`) or any other `SpicaApi*` function. Because `[r6]->+0x14` is resolved via dynamic dataset-node vtable dispatch rather than a single static `.rodata` height table, no 29th missing `2048` table row was exposed statically to block Wave 130b.

2. **Q2 (Why `SpicaApiExpandParam` passes Frame 1 then fails `457` times after teardown):**
   - **Proven from firmware:** **`0x63930594`** inside **`FUN_6393018c`** (the 8-selector teardown function) directly calls **`0x63a42f78` (`SpicaApiClose`)**, which clears the Spica slot via `0x63a44d10` (`spica_mgr` static VA **`0x64391090`** from `0x63a44cf8 + 0x0094c398`).
   - On Frame 1 (`first4_latch`, `state = [2, 2]`), Spica is still open so `SpicaApiExpandParam` (`0x63a430c6 -> 0x63a44d48`) succeeds (`0`). Once `idx = 0..3` triggers `0x64688ab8 = 1` -> `FUN_63935c38` -> `FUN_6393018c`, `0x63930594` closes Spica (`0x63a42f78`), causing both `SpicaApiExpandParam` and `SpicaApiExecute` to fail `0x63a44d48` (`SPC_ERR = 3`) in `457` lockstep pairs until recovery.

3. **Q3 (`0x63a45850` mechanics & critical `r3` pointer-safety check):**
   - `0x63a45850` (`mod4 = 0`, stock bytes `7f b5 0e 4c` = LE `0x4c0eb57f`): `push {r0-r6, lr}; ldr r4, [pc, #0x38]` (`[0x63a4588c] = 0x00c45672`), followed at `0x63a45854` by `7c 44` (`add r4, pc` -> `0x63a45858 + 0x00c45672 = 0x6468aeca`). Zero interior branches in `0x63a45850..0x63a45853`, zero stored 32-bit pointers, 9 direct `BL` callers (`0x63a42fc4`, `0x63a43026`, `0x63a43092`, `0x63a430f8`, `0x63a43166`, `0x63a431da`, `0x63a43598`, `0x63a44e52`, `0x63a44ea0`).
   - **Critical safety finding:** `r3` at the `SpicaApi*` exit sites (`0x63a42fc4`, `0x63a43026`, `0x63a43092`, `0x63a430f8`, `0x63a43166`, `0x63a431da`, `0x63a44e52`, `0x63a44ea0`) is an **integer handle** (`0x0000000x` / `0x1000000x` whose upper nibble selects slot `0`/`1`), **NOT** a memory pointer! **Never dereference `r3`** inside `WallB1SpicaRetTrace.mod`. Instead log raw `r3` verbatim and read flags safely from fixed `.bss` address **`0x64391090`** (`spica_mgr`).

4. **Q4 Branch Gate Decision:**
   Proceed directly to **Wave 130b (`WallB1SpicaRetTrace.mod` at `0x63a45850`)** per [k48_wave130b_spica_ret_trace_brief.md](k48_wave130b_spica_ret_trace_brief.md).
