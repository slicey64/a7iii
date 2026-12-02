# a7iii hd_comp0 garbage — Ghidra trace (2026-12-01)

Firmware av-cam.bin (base 0x635C6000), fw 4.04. Decompiled in Ghidra 12.2.
Goal: find why hd_comp0 / saic_fix give 64px green-stripe garbage on this camera.

## What is CONFIRMED correct for comp=0 (so NOT the cause)
- Buffer sizer FUN_63d42b14:  `comp==0 ? w*h*2 : aic(w,64)*h`.
  comp=0 → 1920*1080*2 = 4,147,200 B. Correct, and independent of pool id.
- Producer setup FUN_63938454: pitch = `comp==1 ? AIC_pitch() : linear_pitch(w)`.
  comp=0 → linear. Correct.
- Pool id (0x295/0x2d9 at YC entry +0x10) only selects WHICH pool; 0x2d9 (4K pool,
  8.29 MB/slot) easily fits 4.15 MB. Size/pitch are computed from w,comp — not the pool.
  => The "4K pool gives wrong stride" theory is DISPROVEN. Geometry from the entry is fine.

## Where the garbage actually is: the AIC read path into the encoder
The guide itself blames "64-byte zero-padded AIC blocks". The encoder is fed by AIC
hardware units programmed through the dispatcher FUN_637760ec:
  - param_3==0 → units 0x52,0x53,0x54,0x78,0x79,0x7a
  - else       → units 0x55,0x56,0x57,0x7b,0x7c,0x7d
  Each unit is programmed by FUN_63d54140(unit,0,&cfg,...). Mode byte = (byte)cfg[0].
Programmed in batches of 6 by:
  - FUN_63cc8d74 → dispatcher(0..5, cfg=FUN_63cc8d40, bank 0)
  - FUN_63cc8dcc → dispatcher(0..5, cfg mostly FUN_63cc8d40, unit 2 uses FUN_63cc8d56, bank incl 1)
  - FUN_63cc94f4 (== SyncResMgr::Get, the fn the SAIC patch's acquire calls) programs one unit.
cfg builders:
  - FUN_63cc8d40: cfg[0]=6, cfg[1]=6, (u16)cfg[2]=4, cfg[5]=0   (mode 6 = uncompressed)
  - FUN_63cc8d56: cfg[0]=6, cfg[1]=6, (u16)cfg[2]=0x200, +10=0x13f, cfg[5]=1
Callers of the batch programmers: FUN_637763f8, FUN_63776a44, FUN_6377926c.

## The key point for the patch
hd_comp0's SyncAICSetter patch (FUN_63930bc4, logical ports 0,4,9,0xd,0xa,0xb) is a
DIFFERENT path from the encoder-feeding units above. So patching those 6 ports — even
correctly (saic_fix) — does not switch the units that actually detile the encoder input.
That is why broken AND fixed SAIC both give identical 64px garbage, and why err:0x04
(a buffer-grant failure on the SAIC/SA-ZMA path) is irrelevant to the recorded picture.

## Unresolved (the same wall the 2nd analyst hit)
FUN_63cc8d40 defaults these encoder units to mode 6, yet the analyst's live STOCK port
dump showed mode 4/7 on encoder-feeding AIC units. So the record-time mode is set/overridden
on a path not yet pinned statically. Pinning the exact byte needs a RECORDING-TIME port
register snapshot (reviewer's port_reg_dump / m3port_dump + decode_ports.py), which their
in-session method could not capture (USB is down while recording).

## Net
The uncompressed-1080p route's remaining problem is the encoder-feeding AIC units
(0x52-0x57/0x78-0x7d), not the pool, not the encoder rows, not the SyncAICSetter ports
hd_comp0 touches. A corrected patch would have to force THOSE units to uncompressed at
record time — target not yet identified with certainty.
