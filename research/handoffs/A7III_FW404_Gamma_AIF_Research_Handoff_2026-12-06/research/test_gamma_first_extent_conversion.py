"""Execute first-resource extent conversion with synthetic descriptors, offline."""
from pathlib import Path
import hashlib,json,struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x10000)
rows=[]
for count in [1,2]:
 for offset in [0,0x100,0x1fff]:
  u.mem_write(m,bytes(0x1000));u.mem_write(m+8,struct.pack('<I',offset));u.mem_write(m+0x100,struct.pack('<IIIII',count,0x20000000,0x2000,0x30000000,0x9000))
  for reg,value in [(UC_ARM_REG_R0,0),(UC_ARM_REG_R1,m),(UC_ARM_REG_R2,m+0x100),(UC_ARM_REG_R3,m+0x200),(UC_ARM_REG_SP,m+0x8000),(UC_ARM_REG_LR,(m+0x9000)|1)]:u.reg_write(reg,value)
  u.emu_start((base+0x1189e8)|1,m+0x9000,count=80);assert u.reg_read(UC_ARM_REG_PC)==m+0x9000
  out=list(struct.unpack('<9I',u.mem_read(m+0x200,36)));assert out[:3]==[count,0x20000000+offset,0x2000-offset]
  assert out[3:5]==([0x30000000,0x2000-offset] if count==2 else [0,0]);assert out[5:]==[0]*4
  rows.append({'extent_count':count,'offset':offset,'output_words':out})
p=r/'evidence/gamma-movie-goal';cs=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
(p/'first-extent-conversion.txt').write_text('\n'.join(f'{i.address:08x}: {i.mnemonic} {i.op_str}' for a,z in [(0x12265c,0x1226ac),(0x1189e8,0x118a78)] for i in cs.disasm(b[a:z],a)))
out={'sha256':h,'cases':rows,'confirmed':['Function12265c preserves its first argument inR6; at12268e it passes object+24 extent list to1189e8, alongside configuration+4 and destinationSP20.','1189e8 accepts at most two extents, requires config triple offset+8 below first extent length, and emits first address+offset with remaining length.','For two extents, output second address is unchanged and its emitted length equals first remaining length, rather than copying the original second extent length. Six valid native synthetic cases reproduce this behavior.'],'limits':['This is address/length conversion, not a pixel reader or packing proof.','Caller12265c object identity still needs caller-chain verification to join it conclusively to Split Open module24.','Error paths inspected statically but not executed; no camera code/services executed.'],'next':['Verify12265c callers and follow its stack20 descriptor into the processing request; determine buffer read/write role and format.']}
(p/'first-extent-conversion.json').write_text(json.dumps(out,indent=2));c=json.loads((p/'checkpoint.json').read_text());c['confirmed']=list(dict.fromkeys(c['confirmed']+out['confirmed']));c['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(c,indent=2));print('PASS six native extent conversion cases; caller identity remains unverified.')
