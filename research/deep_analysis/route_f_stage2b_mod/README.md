# Route F Stage 2B

Guarded Route-F Stage 2A plus Path-A scoped `ValidSizeX` (`P + 0x9c`) wrapper on `vt_sfmc_timing` slots 5 and 14 (`3264x2160` active width inside a `3840x2160` `CanvasSizeX` buffer).

## Offline Verification & Path-A Selection

- [Proven-from-firmware] Neither `0x636b17ac` (slot 5) nor `0x636b199c` (slot 14) calls `0x63c491c8` or `0x636b0690` before `0x63c48e60` (`get_yc_info`); slot 5 does not call either, and slot 14 calls `0x63c48e60` (`0x636b1ac2`, `0x636b1ae8`) before `0x636b073c` (`0x636b1b4e`), while `0x636b0690` calls `0x6368e6b4` rather than `0x63c491c8`. Path A therefore applies cleanly with zero `av-cam.bin` `.text` detours.

## Targets

| Target | Operation | Notes |
|---|---|---|
| 12 `st=4` `.rodata` words (`0x63e34058..0x63e3424c`, `0x63e389f0..0x63e38ab8`) | `0x08700f00 -> 0x08700cc0` | Retained from Stage 2A |
| `libmpr.so` offset `0x85d7d4` | `0x800b6370 -> 0x800b634c` | Retained from Stage 2A |
| `vt_sfmc_timing[2]` (`0x646a8650`) -> `STAGE2_STUB[20]` (`0x64695d00`) | `0x636b12e5 -> 0x64695d01` | Retained Slot-2 width rewrite (`3840 -> 3264`), logs to `0x64695e00..+0x1c` |
| `vt_sfmc_timing[5]` (`0x646a865c`) -> `slot5_wrap` (`0x64695e40`) | `0x636b17ad -> 0x64695e41` | Scopes `*(u16*)(P + 0x9c) = 0x0cc0` to the call when `P != 0`, `*(u8*)(P + 0x78) != 0`, `*(u32*)(P + 0x9c) == 0x08700f00`; restores `0x0f00` on return; leaves `CanvasSizeX` (`P + 0x94`) at `3840` |
| `vt_sfmc_timing[14]` (`0x646a8680`) -> `slot14_wrap` (`0x64695e4c`) | `0x636b199d -> 0x64695e4d` | Shares common wrapper with `slot5_wrap`; logs Stage-2B scratch to `0x64695e20..+0x3c` |
| DMM idx-4 (`6` words) & Slot 1 (`0x6433a378`/`80`) | Omitted | Left stock so Standby 4K EE and pool 665 are undisturbed |

## Build & Selftest

```sh
open_gate_mod/.venv/bin/python -I route_f_stage2b_mod/build_route_f_stage2b.py
open_gate_mod/.venv/bin/python -I route_f_stage2b_mod/test_route_f_stage2b_unicorn.py
```
