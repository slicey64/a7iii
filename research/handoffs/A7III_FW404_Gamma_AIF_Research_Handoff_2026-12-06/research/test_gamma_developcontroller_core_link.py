from pathlib import Path
import json,struct,hashlib
from unicorn import *
from unicorn.arm_const import *
R=Path(__file__).resolve().parent;B=0x635c6000;M=0x20000000;b=(R/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();assert hashlib.sha256(b).hexdigest()=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7';rows=[]
for selector,core,base in [(5,0,0xf3000000),(5,1,0xf3100000)]:
 u=Uc(UC_ARCH_ARM,UC_MODE_THUMB);u.mem_map(B,(len(b)+4095)&~4095);u.mem_write(B,b);u.mem_map(M,0x20000)
 ctx=M;collection=M+0x4000;parent=M+0x8000;stack=M+0x1e000
 u.mem_write(ctx,bytes([0xa5])*0x600)
 for reg,v in [(UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,ctx+0x518),(UC_ARM_REG_SP,stack),(UC_ARM_REG_LR,M+0x1f001)]:u.reg_write(reg,v)
 u.emu_start((B+0x1b46dc)|1,M+0x1f000,count=1000);assert u.reg_read(UC_ARM_REG_PC)==M+0x1f000
 assert bytes(u.mem_read(ctx+0x20,4))==bytes(4)
 for reg,v in [(UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,selector),(UC_ARM_REG_R2,collection),(UC_ARM_REG_R3,core),(UC_ARM_REG_SP,stack)]:u.reg_write(reg,v)
 u.emu_start((B+0x705804)|1,B+0x1b527c,count=1000);assert u.reg_read(UC_ARM_REG_PC)==B+0x1b527c
 obj=struct.unpack('<I',u.mem_read(ctx+0x20,4))[0]
 if selector==1:
  assert obj==0
  rows.append(dict(selector=1,context20_unchanged=True));continue
 assert obj==collection+core*0x860+0x5a0
 channel=struct.unpack('<I',u.mem_read(ctx+0x4c,4))[0]
 assert channel==collection+core*0x860+0x6c4
 # Real initializer prefix supplies core base, stopping before hardware-facing code.
 for reg,v in [(UC_ARM_REG_R4,collection),(UC_ARM_REG_R6,collection+core*0x860+0x804),(UC_ARM_REG_SP,stack)]:u.reg_write(reg,v)
 u.emu_start((B+(0x1b9b26 if core==0 else 0x1b9c94))|1,B+0x707e00,count=1000);assert u.reg_read(UC_ARM_REG_PC)==B+0x707e00
 assert struct.unpack('<I',u.mem_read(obj+4,4))[0]==base
 for reg,v in [(UC_ARM_REG_R4,parent),(UC_ARM_REG_R5,0),(UC_ARM_REG_R6,ctx),(UC_ARM_REG_SP,stack)]:u.reg_write(reg,v)
 u.emu_start((B+0x1bcf00)|1,B+0x1bcfb4,count=1000);assert u.reg_read(UC_ARM_REG_PC)==B+0x1bcfb4
 actual=struct.unpack('<I',u.mem_read(parent+0x310,4))[0];assert actual==base
 rows.append(dict(selector=selector,core=core,context20_offset=hex(obj-collection),gamma_base=hex(actual),channel4c_offset=hex(channel-collection),aif_index=6*core,aif_register_base=hex(base+0x2200)))
x=dict(passed=True,cases=rows,confirmed='Native shared base constructor plus DevelopController initialization prefix writes context+20=collection+860*core+5a0. This matches native core initializer location; later gamma rebinding consumes that pointer.',limits='Three bounded native stages composed in synthetic state; stops before controller initialization completes and before hardware access. Shared base constructor only executed, not full derived constructor; later common initialization and runtime modifications remain outside test. No live mode identity or pixel precision proof.')
(R/'evidence/gamma-movie-goal/developcontroller-core-link-tests.json').write_text(json.dumps(x,indent=2));print(json.dumps(x,indent=2))
