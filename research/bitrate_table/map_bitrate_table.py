#!/usr/bin/env python3
import struct, sys

FW = "/Users/brennanprice/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
BASE = 0x635C6000
data = open(FW, "rb").read()

def va2off(va): return va - BASE
def rd32(va): return struct.unpack_from("<I", data, va2off(va))[0]

# field offsets inside a 0x64-stride record (from working kit)
STRIDE = 0x64
OFF_TGT, OFF_PEAK, OFF_CPB = 0x38, 0x40, 0x48

# scale anchors from known 4K-100M row: tgt 0x172068=97.0, peak 0x2fae=100.0, cpb 0x31974=104.0
def tgt_mbps(v):  return v/15625.0
def peak_mbps(v): return v*8192/1e6
def cpb_mbit(v):  return v*8192/1e6   # same unit family as peak (buffer in Mbit)

# Known anchor row bases (tgt is at base+0x38): r0_2997 tgt@0x63e3408c -> base 0x63e34054
anchor = 0x63e34054
# Walk backward/forward over plausible records. A record is "plausible" if its
# target decodes to a sane Mbps (0.1..1000) and peak>=target-ish.
def plausible(base):
    try:
        t = rd32(base+OFF_TGT); p = rd32(base+OFF_PEAK); c = rd32(base+OFF_CPB)
    except Exception:
        return None
    tm = tgt_mbps(t)
    if not (0.5 <= tm <= 1200): return None
    pm = peak_mbps(p); cm = cpb_mbit(c)
    if not (0.5 <= pm <= 1200): return None
    return (t,p,c,tm,pm,cm)

# find table extent
lo = anchor
while True:
    prev = lo - STRIDE
    if plausible(prev) is None: break
    lo = prev
hi = anchor
while True:
    nxt = hi + STRIDE
    if plausible(nxt) is None: break
    hi = nxt

print(f"table: {lo:#x} .. {hi+STRIDE-1:#x}  ({(hi-lo)//STRIDE+1} records, stride {STRIDE:#x})")
print(f"{'idx':>3} {'va':>12} | {'tgt_raw':>9} {'Mbps':>7} | {'peak_raw':>8} {'Mbps':>7} | {'cpb_raw':>8} {'Mbit':>7}")
rec = lo
i = 0
rows=[]
while rec <= hi:
    r = plausible(rec)
    if r:
        t,p,c,tm,pm,cm = r
        rows.append((i,rec,t,p,c,tm,pm,cm))
        print(f"{i:>3} {rec:#012x} | {t:>9} {tm:>7.1f} | {p:>8} {pm:>7.1f} | {c:>8} {cm:>7.1f}")
    rec += STRIDE; i += 1

# summarize distinct bitrate tiers
from collections import Counter
tiers = Counter(round(tm) for (_,_,_,_,_,tm,_,_) in rows)
print("\ntarget-Mbps tiers (rounded) -> count:", dict(sorted(tiers.items())))
