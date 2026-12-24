# Route F Stage 3A (`3456x2304`, zero Standby edits)

Stage 3A tests `height = 2304 > 2160` (`0x09000d80` = `3456x2304`) with **zero** DMM idx-4, Slot-1, `libmpr.so 0x55c6b8`, or `0x63e08b3c/4c` edits.

## Targets

- **12 `st=4` `.rodata` words** (`0x63e34058..0x63e3424c`, `0x63e389f0..0x63e38ab8`): `0x08700f00 -> 0x09000d80`
- **2 `libmpr.so` words** (`0x85d7d4..0x85d7db`): `0x800b6370 0x6307f44f -> 0x800b6358 0x6310f44f` (`3456` & `2304`)
- **7 `.data` pointers:**
  - `vt_sfmc_timing[2]` (`0x646a8650`): `0x636b12e5 -> 0x64695d01`
  - `vt_sfmc_timing[5, 14]` (`0x646a865c`, `0x646a8680`): `0x636b17ad, 0x636b199d -> 0x64695e41, 0x64695e4d` (scoped `P+0x9c = 0x09000d80`, `P+0x94 = 0x08700f00` untouched, restored on return)
  - `st3cch[6, 7]` (`0x64717b58`, `0x64717b64`): `0x63d56f21, 0x63d56f3d -> 0x64695f01, 0x64695f15`
  - `st3vsy[6, 7]` (`0x64717978`, `0x64717984`): `0x63d5702d, 0x63d57049 -> 0x64695f29, 0x64695f3d`
- **Scratch (`w0..w23`):** `0x64695e00..0x64695e3f` (`canary`, `0x40` B) and `0x64696000..0x6469601f` (`st3scr`, `0x20` B).

## Build & Selftest

```sh
open_gate_mod/.venv/bin/python -I route_f_stage3a_mod/build_route_f_stage3a.py
open_gate_mod/.venv/bin/python -I route_f_stage3a_mod/test_route_f_stage3a_unicorn.py
```
