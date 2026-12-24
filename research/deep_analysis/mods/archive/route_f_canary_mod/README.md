# RouteFCanary.mod

`RouteFCanary.mod` is an SMOD v2 Stage-1 Route-F dispatch canary. Its canonical
lifecycle entry is `int route_f_canary_life(int on)`; ON and OFF share the entry,
with zero BSS and no registered hooks.

ON checks the 16-byte LIRO header, requires the read-only `G+0x3c` guard word to
be zero, and accepts only the stock slot or an already armed slot with an exact
stub match. It requires all `0x140` bytes at PA `0x04695d00..0x04695e3f` to be
zero before the first write. It writes and reads back the fixed 52-byte Thumb
stub before changing the slot at PA `0x046a8650`. A failed stub readback clears
the stub and leaves the slot untouched.

OFF checks LIRO, restores the stock slot value `0x636b12e5` if needed, and logs
all eight words at PA `0x04695e00..0x04695e1f`. It leaves scratch in place so
`Step3ADump.mod` can independently read the two 16-byte `canary` RAWBLK lines.
The helper only writes the stub range and the one slot; `G+0x3c` and the other
guarded firmware addresses are read-only.

Build with:

```sh
cd research/deep_analysis
open_gate_mod/.venv/bin/python -I route_f_canary_mod/build_route_f_canary.py
```

Run its offline harness with:

```sh
cd research/deep_analysis
open_gate_mod/.venv/bin/python -I route_f_canary_mod/test_route_f_canary_unicorn.py
```

The harness checks the real `av-cam.bin` constants, disassembles and emulates
the stub, and emulates the lifecycle syscalls. These checks establish the
offline code and memory contract only. They do not establish runtime execute
permission, instruction-cache behavior, dispatch reachability, or a camera
result. The camera operator owns all live experiments.

## Pipeline (binding)

Claude does the thinking; codex does the doing. Firmware disassembly and
decompilation, helper C, builds, and hash pinning belong to codex. Experiment
design, evidence judgement, and verification belong to Claude. The operator
runs the camera.
