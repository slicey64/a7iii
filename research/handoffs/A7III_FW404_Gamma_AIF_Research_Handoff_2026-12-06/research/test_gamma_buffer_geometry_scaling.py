"""Native geometry scaling helper; numeric modes deliberately unnamed."""
from pathlib import Path
import hashlib,json
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x10000);rows=[]
for mode in range(5):
 for size in [1,15,16,17,1920,3840]:
  for reg,v in [(UC_ARM_REG_R0,mode),(UC_ARM_REG_R1,size),(UC_ARM_REG_SP,m+0x8000),(UC_ARM_REG_LR,(m+0x9000)|1)]:u.reg_write(reg,v)
  u.emu_start((base+0x70717c)|1,m+0x9000,count=40);assert u.reg_read(UC_ARM_REG_PC)==m+0x9000
  expected=size*2 if mode==0 else (size+1)//2 if mode in (1,4) else ((size+15)&~15)*3//4 if mode==3 else size
  result=u.reg_read(UC_ARM_REG_R0);assert result==expected;rows.append({'mode':mode,'input':size,'result':result})
p=r/'evidence/gamma-movie-goal';c=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
(p/'buffer-geometry-consumer.txt').write_text('\n'.join(f'{i.address:08x}: {i.mnemonic} {i.op_str}' for a,z in [(0x707170,0x707200),(0x1b7768,0x1b785e)] for i in c.disasm(b[a:z],a)))
out={'sha256':h,'native_cases':rows,'confirmed':['7071a8 calls70717c three times using the same selector, transforms three dimension/offset arguments, and forwards the original descriptor unchanged to1b7768.','Native70717c mode0 doubles, modes1/4 halve rounding up, mode2 preserves, and mode3 rounds input up to16 then multiplies by3/4. Thirty valid synthetic cases reproduce this.','1b7768 reads descriptor tag and extent count, checks extent capacity against computed geometry, and writes an address/stride-like output descriptor. On the inspected one-extent success path it computes outputaddress=firstextentaddress+convertedoffset. No image samples are dereferenced in this function.'],'limits':['Numeric modes are not named pixel formats. Scaling alone cannot establish sample bit depth or packing.','Whole7071a8/1b7768 chain not emulated; capacity behavior is static evidence.','Virtual execution target and actual data reader remain unresolved.'],'next':['Identify selector provenance and type names; follow generated descriptor into1b7870 and backend virtual execution.']}
(p/'buffer-geometry-scaling-tests.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print('PASS 30 native scaling cases; format meanings remain unresolved.')
