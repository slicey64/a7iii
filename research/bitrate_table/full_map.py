#!/usr/bin/env python3
import struct
FW = "/Users/brennanprice/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
BASE=0x635C6000
data=open(FW,"rb").read()
def off(va): return va-BASE
def u32(va): return struct.unpack_from("<I",data,off(va))[0]
STRIDE=0x64; LO=0x63e34054; N=66
OFF_RES,OFF_MODE,OFF_FPS,OFF_TGT,OFF_PEAK,OFF_CPB=0x04,0x14,0x20,0x38,0x40,0x48
def tgt(v): return v/15625.0
def peak(v): return v*8192/1e6
print(f"{'i':>2} {'va':>10} {'res':>10} {'fps':>4} {'mode':>4} | {'tgt_raw':>9} {'tgtMbps':>7} | {'peak_raw':>8} {'pkMbps':>6}")
rows=[]
for i in range(N):
    b=LO+i*STRIDE
    res=u32(b+OFF_RES); w=res&0xffff; h=(res>>16)&0xffff
    fps=u32(b+OFF_FPS)&0xff
    mode=u32(b+OFF_MODE)
    t=u32(b+OFF_TGT); p=u32(b+OFF_PEAK)
    rlabel=f"{w}x{h}"
    rows.append((i,b,w,h,fps,mode,t,p))
    print(f"{i:>2} {b:#010x} {rlabel:>10} {fps:>4} {mode:>4} | {t:>9} {tgt(t):>7.1f} | {p:>8} {peak(p):>6.1f}")
# group counts by resolution
from collections import Counter
byres=Counter(f"{w}x{h}" for (_,_,w,h,_,_,_,_) in rows)
print("\nrecords by resolution:", dict(byres))
# distinct (res, tgtMbps, peakMbps) combos
combos=Counter((f"{w}x{h}",round(tgt(t)),round(peak(p))) for (_,_,w,h,_,_,t,p) in rows)
print("\ndistinct (res, tgtMbps, peakMbps) -> count:")
for k,v in sorted(combos.items(), key=lambda x:(x[0][0],-x[0][1])):
    print(f"  {k[0]:>10}  tgt~{k[1]:>3} peak~{k[2]:>3}  x{v}")
