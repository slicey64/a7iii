# VcdPatch2304

Standalone SMOD v2 module for the A7 III FW 4.04 VCD firmware height gate.
The source firmware is opened read-only; the module stages and patches a RAM
copy, bind-mounts that copy at `/usr/codec/vcd_firmware.bin`, and removes the
bind and staged file on OFF. RTOS load/exit counters are optional: a failed
pointer or `/dev/mem` check leaves the verified bind patch active and logs the
counter status.

Build from the workspace root:

```sh
python3 -I vcd_patch_2304_mod/build_vcd_patch_2304.py
```

The build uses the local `~/bionz-x-research` SMOD v2 linker/packer and the
`~/.local/bin/python-zig` compiler wrapper by default. It writes the standalone
`VcdPatch2304.mod` at the workspace root. Use `--bionz` and `--zig` to select
other local toolchain paths.
