#!/usr/bin/env python3
"""A7III av-cam.bin structural recon — baseline coverage metrics.
Mirrors the A6400 'Deep-Analysis Progress' KPI model for the A7III (IMX410) binary.
Run with the capstone venv python. Prints the baseline numbers in docs/10."""
import re, struct, sys
from collections import Counter
FW = sys.argv[1] if len(sys.argv)>1 else \
  "/Users/brennanprice/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
data=open(FW,"rb").read(); BASE=0x635C6000; END=BASE+len(data)
def u32(o): return struct.unpack_from("<I",data,o)[0]

# 1. function inventory (Thumb push{..,lr} prologues)
push16=sum(1 for o in range(0,len(data)-1,2) if (data[o]|(data[o+1]<<8))&0xFF00==0xB500)
push32=sum(1 for o in range(0,len(data)-3,2)
           if (data[o]|(data[o+1]<<8))==0xE92D and ((data[o+2]|(data[o+3]<<8))&0x4000))
print(f"[functions]  push{{lr}} prologues: {push16+push32:,}  (16b {push16:,} / 32b {push32:,})")

# 2. strings + source module tree
rx=re.compile(rb'[ -~]{4,}')
strs=[m.group().decode('ascii','replace') for m in rx.finditer(data)]
paths=set()
for s in strs:
    for m in re.finditer(r'(FC/[A-Za-z0-9_/]+\.[ch]\w*)', s): paths.add(m.group(1))
tree=Counter('/'.join(p.split('/')[:2]) for p in paths)
print(f"[strings]    ASCII>=4: {len(strs):,}   FC/* source files: {len(paths)}")
print(f"[modules]    "+", ".join(f"{k}={v}" for k,v in sorted(tree.items())))

# 3. TAG subsystems (leading tokens)
lead=Counter()
for s in strs:
    m=re.match(r'^([A-Z][A-Za-z0-9]{2,15})[:_ \]]', s)
    if m: lead[m.group(1)]+=1
print(f"[tags]       distinct leading-token tags: {len(lead)}   top: "+
      ", ".join(f"{k}({v})" for k,v in lead.most_common(12)))

# 4. dispatch / vtables (runs of code pointers)
def is_cp(v): return (BASE<=(v&~1)<END) and (v&1)
runs=[]; o=0; n=len(data)
while o+4<=n:
    if is_cp(u32(o)):
        st=o; c=0
        while o+4<=n and is_cp(u32(o)): c+=1; o+=4
        if c>=6: runs.append((BASE+st,c))
    else: o+=4
print(f"[dispatch]   pointer tables(>=6): {len(runs):,}   total handler ptrs: {sum(c for _,c in runs):,}"
      f"   largest: {max(runs,key=lambda x:x[1])[1]} @ {max(runs,key=lambda x:x[1])[0]:#x}")
