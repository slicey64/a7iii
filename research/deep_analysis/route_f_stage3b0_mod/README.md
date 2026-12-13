# RouteFStage3B0.mod

## Pipeline (binding)

Claude does the thinking, Codex does the doing. Disassembly, decompilation,
helper C, builds, and hash pinning are Codex's work. Experiment design,
evidence judgement, and verification stay with Claude. The operator runs the
camera.

## Hooks and capture

- [Proven-from-firmware] The four state-table pointer cells are
  st3cch[6] at 0x64717b58, st3cch[7] at 0x64717b64, st3vsy[6] at
  0x64717978, and st3vsy[7] at 0x64717984. Their stock words match the pinned
  image. Evidence: the pinned-image selftest.
- [Inferred] The cells redirect to `tramp_cch6` at 0x64695f01,
  `tramp_cch7` at 0x64695f29, `tramp_vsy6` at 0x64695f51, and `tramp_vsy7`
  at 0x64695f79; each then calls its replaced stock thunk. Evidence: the
  embedded Thumb-2 arrays and register/call checks in the Unicorn test.
- [Inferred] st3cch[6] and [7] are the create-channel side, states 6 and 7;
  st3vsy[6] and [7] are the proc-vsync side, states 6 and 7. These are
  event/state labels inferred from table layout and branch chains. The module
  does not assume which cell fires.
- [Inferred] Each callback increments only its private saturating counter and
  captures once when the queue and active element pass the guards. The helper
  copies the 20-byte queue header and 40-byte active element into that slot's
  private snapshot. Evidence: the emitted Thumb-2 bytes and the Unicorn memory
  write/read trace.
- [Inferred] This module writes **no geometry**. It never writes P+0x94,
  P+0x9c, [r1+4]+0x38, elem+0x10, the DMM blocks, Slot 1, or firmware
  .rodata. Its only physical-memory writes are the seven pointer words, code
  in the verified-zero 0x480-byte window, and the allocated observation
  scratch. Evidence: C write paths, Unicorn write hooks, and lifecycle syscall
  assertions.
- [Inferred] The three vt_sfmc_timing wrappers read and latch P+0x94 and
  P+0x9c in their own small observation slots. The slot-2 wrapper also
  copies 0x3c bytes from P+0x7c once to 0x64696140; the last word at
  0x6469617c is its latch flag. Neither wrapper writes the source object.
  Evidence: wrapper disassembly and Unicorn write hooks.

## Scratch map

| VA | Size | Use |
|---|---:|---|
| 0x64695d00 | 0x74 | Slot-2 read-only wrapper |
| 0x64695e00 | 0x40 | vt[2] (+0x00), vt[5] (+0x10), and vt[14] (+0x20) read snapshots; +0x30..+0x3f reserved |
| 0x64695e40 | 0x9c | Slot-5 and slot-14 read-only wrappers |
| 0x64695f00 | 0x100 | Four trampolines and the pure-code queue helper |
| 0x64696000 | 0x50 | cch6: magic, private counter, S_sm, M, latch, 20-byte Q, 40-byte elem |
| 0x64696050 | 0x50 | cch7, same layout |
| 0x646960a0 | 0x50 | vsy6, same layout |
| 0x646960f0 | 0x50 | vsy7, same layout |
| 0x64696140 | 0x40 | 60-byte P+0x7c copy and its 4-byte latch flag |

- [Inferred] Each 0x50-byte queue slot uses the same field layout, verified by
  helper disassembly and exact Unicorn snapshots:

  | Offset | Size | Field |
  |---|---:|---|
  | +0x00 | 4 | magic `0x13373b00` with `slot_id` in the low bits |
  | +0x04 | 4 | private saturating hit counter |
  | +0x08 | 4 | entry `r0` (`S_sm`) |
  | +0x0c | 4 | `M = *(u32 *)S_sm` |
  | +0x10 | 4 | per-slot capture-once flag |
  | +0x14 | 0x14 | copied queue header `Q` |
  | +0x28 | 0x28 | copied active element |

- [Proven-from-firmware] The full window 0x64695d00..0x6469617f is zero in
  the pinned firmware image. ON checks all 0x480 live bytes before writing.
  Evidence: test_route_f_stage3b0_unicorn.py.
- [Inferred] Each state-table helper writes only its own 0x50-byte slot; the
  slot-2 wrapper's separate latch writes are limited to 0x64696140..0x6469617f.
  Evidence: Unicorn memory hooks over the complete DRAM mapping.
- [Inferred] The queue helper has no shared writable state and uses no
  FP/SIMD instructions. The four scratch ranges are disjoint, and the
  preemption check interrupts one helper while another slot runs.
  Evidence: disassembly and Unicorn write-set checks.

## Logging and lifecycle

- [Inferred] The lifecycle reads /proc/mounts, selects a writable non-tmpfs
  mount whose log file opens with O_SYNC, and mirrors each line to
  /tmp_bt/mods/route_f_stage3b0.log. If none is available, the first line
  records the fallback to /tmp_bt/mods/. Every line is followed by fsync().
  Evidence: source inspection and syscall interception in the lifecycle tests.
- [Inferred] ON logs the selected sink, seven pointer read-backs, the full
  zero-window result, each code blob write/readback, then pointer publishes.
  OFF restores all seven pointer words, logs the four unchanged 0x50-byte
  slots, and then clears only the code blobs. Evidence: ordered syscall and log
  assertions in the Unicorn test.
- [Inferred] The module opens /dev/mem but does not open libmpr.so.
  Evidence: the complete lifecycle open trace.
- [Inferred] Unicorn verifies offline module behavior only. It cannot show
  which slot fires on a camera, what the live snapshot contains, or whether the
  camera records successfully. No camera result is claimed.

## Build and selftest

Run from the repository root:

    research/deep_analysis/open_gate_mod/.venv/bin/python -I \
      research/deep_analysis/route_f_stage3b0_mod/build_route_f_stage3b0.py
    /home/brennan/.venv-a7iii/bin/python3 -I -B \
      research/deep_analysis/route_f_stage3b0_mod/test_route_f_stage3b0_unicorn.py \
      /home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin \
      /home/brennan/a7iii/nflasha15_ext/lib/libmpr.so

- [Inferred] The build command checks both pinned digests before compiling and
  emits build/RouteFStage3B0.mod. Evidence: builder checks and build output.
