"""Native processing-descriptor dispatch with synthetic offline input."""
from pathlib import Path
import hashlib,json,struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x10000)
source=struct.pack('<9I',2,0x21000000,0x4000,0x22000000,0x5000,0,0,0,0)+bytes(range(10))
rows=[]
for selector,subtype in [(0,1),(1,1),(2,1)]+[(3,n) for n in range(1,13)]:
 u.mem_write(m,source);u.mem_write(m+0x100,bytes([0xa5])*0x80);u.mem_write(m+0x8000,struct.pack('<I',m+0x100))
 for reg,value in [(UC_ARM_REG_R0,0),(UC_ARM_REG_R1,selector),(UC_ARM_REG_R2,m),(UC_ARM_REG_R3,subtype),(UC_ARM_REG_SP,m+0x8000),(UC_ARM_REG_LR,(m+0x9000)|1)]:u.reg_write(reg,value)
 u.emu_start((base+0x6c1226)|1,m+0x9000,count=180);assert u.reg_read(UC_ARM_REG_PC)==m+0x9000;assert u.reg_read(UC_ARM_REG_R0)==0
 output=bytes(u.mem_read(m+0x100,0x40))
 if selector<3:
  assert struct.unpack_from('<I',output)[0]==int(selector==2)
  assert output[4:4+len(source)]==source
 else:
  assert struct.unpack_from('<II',output)==(2,subtype-1)
  assert output[8:]==bytes([0xa5])*0x38
 rows.append({'selector':selector,'subtype':subtype,'output_prefix':list(struct.unpack_from('<II',output)),'extent_copy':selector<3})
out={'sha256':h,'native_cases':rows,'confirmed':['Translator12e0bc passes request+8 as descriptor to6c1226, selector=request38, subtype=request3c, output=translated+2c.','Native6c1226 selectors0/1 emit tag0, selector2 emits tag1, followed by6c11c2 copying four extent pairs, count and ten trailing metadata bytes.','Native selector3 subtypes1..12 emit tag2 and subtype-1 only; the supplied extent descriptor is not copied. Fifteen valid native cases verify these paths.'],'limits':['Numeric selector meaning remains unknown; no tag identified as bit depth or packing.','Synthetic descriptor values verify field transfer, not actual image contents or runtime selection.','Enclosing caller identity and eventual processing backend remain unresolved.'],'next':['Trace request38/3c provenance and translated descriptor consumer; verify enclosing module call chain.']}
p=r/'evidence/gamma-movie-goal';(p/'processing-descriptor-tests.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print('PASS 15 native processing descriptor dispatch cases.')
