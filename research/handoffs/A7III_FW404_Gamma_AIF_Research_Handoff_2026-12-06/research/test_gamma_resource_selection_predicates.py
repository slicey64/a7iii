"""Native predicate tests with synthetic state, plus reproducible static call windows."""
from pathlib import Path
import hashlib,json,struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes()
h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;word=lambda a:struct.unpack_from('<I',b,a)[0]
flag=(base+0x33d0d8+word(0x33d0ec))&0xffffffff
slot=(base+0x33d0da+word(0x33d0f0)+word(0x33d0f4))&0xffffffff
u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x4000)
# Globals may reside in the loaded image or its zero-initialized tail.
end=base+((len(b)+4095)&~4095)
for page in sorted({flag&~4095,slot&~4095}):
 if page>=end:u.mem_map(page,4096)
u.mem_write(slot,struct.pack('<I',m));rows=[]
for first in [0,1,255]:
 for second in [0,1,128]:
  u.mem_write(flag,bytes([first]));u.mem_write(m+0x73,bytes([second]));u.reg_write(UC_ARM_REG_LR,(m+0x3000)|1)
  u.emu_start((base+0x33d0d0)|1,m+0x3000,count=30)
  assert u.reg_read(UC_ARM_REG_PC)==m+0x3000
  value=u.reg_read(UC_ARM_REG_R0);assert value==int(bool(first and second))
  rows.append({'global_byte':first,'object_byte73':second,'result':value})
getter=[]
for value in [0,1,2,3,0xfffffffe,0xffffffff]:
 u.mem_write(m+0x24,struct.pack('<I',value));u.reg_write(UC_ARM_REG_R0,m);u.reg_write(UC_ARM_REG_LR,(m+0x3000)|1)
 u.emu_start((base+0x71f1b6)|1,m+0x3000,count=5)
 assert u.reg_read(UC_ARM_REG_R0)==value&1
 getter.append({'record_word24':hex(value),'result':value&1})
windows=[(0x33d0d0,0x33d0ec),(0x7768d4,0x7768e2),(0x7603cc,0x7603e8),(0x75ff9a,0x75ffba),(0x31cfa8,0x31d02a),(0x71f5dc,0x71f5ee),(0x71f1b6,0x71f1be),(0x1dd76c,0x1dd796)]
cs=Cs(CS_ARCH_ARM,CS_MODE_THUMB);p=r/'evidence/gamma-movie-goal'
(p/'resource-selection-predicates.txt').write_text('\n'.join(f'{i.address:08x}: {i.mnemonic} {i.op_str}' for a,z in windows for i in cs.disasm(b[a:z],a)))
out={'sha256':h,'override_flag_va':hex(flag),'override_pointer_slot_va':hex(slot),'override_cases':rows,'getter_cases':getter,'confirmed':['Override predicate33d0d0 returns1 exactly when byteVA64753452 and byte73 of the object referenced byVA647582ac are both nonzero. Nine native synthetic cases verify this.','Remap selector helper7768d4->7603cc->75ff9a builds a lookup through31cfa8, then71f5dc resolves the resulting key via1dd76c. On a match,71f1b6 returns recordword24 bit0; null lookup returns0.','Six native cases verify71f1b6 extracts bit0 and ignores the other31bits.'],'limits':['Synthetic state only; no actual recording-state values or names for these fields.','Lookup and full caller chain inspected statically, not executed end-to-end.','These predicates select allocation alternatives; they do not establish sample packing or precision.'],'next':['Identify lookup record schema and module24 downstream readers; trace override state writers if needed to classify its mode.']}
(p/'resource-selection-predicates.json').write_text(json.dumps(out,indent=2));c=json.loads((p/'checkpoint.json').read_text());c['confirmed']=list(dict.fromkeys(c['confirmed']+out['confirmed']));c['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(c,indent=2));print(json.dumps(out,indent=2))
