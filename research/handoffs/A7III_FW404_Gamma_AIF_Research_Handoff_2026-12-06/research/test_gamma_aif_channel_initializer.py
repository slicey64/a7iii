"""Native AIF initializer suffix, without base-class or MMIO calls."""
from pathlib import Path
import hashlib,json,struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x10000);rows=[]
for index in range(12):
 u.mem_write(m,bytes(0x40));u.reg_write(UC_ARM_REG_R4,m);u.reg_write(UC_ARM_REG_R6,index);u.reg_write(UC_ARM_REG_R7,0)
 u.emu_start((base+0x707080)|1,base+0x7070f0,count=40);assert u.reg_read(UC_ARM_REG_PC)==base+0x7070f0
 vals=struct.unpack('<5I',u.mem_read(m+0x1c,20));expected=(1<<(12+index%6),index,1<<(index%6),0,0x2100+0x100*(index%6));assert vals==expected
 rows.append({'index':index,'mask':hex(vals[0]),'stored_index':vals[1],'shifted_mask':hex(vals[2]),'offset_field':hex(vals[4])})
out={'sha256':h,'native_cases':rows,'confirmed':['Initializer707070 saves itsR2 channel index inR6 and stores it atobject20. Twelve native suffix cases verify indices0..11, paired masks and offset fields.','Direct initialization calls1b9b78..1b9bc0 supply indices1..5 to objects owner6f4/724/754/784/7b4;1b9b66 usesR5 for owner6c4 and still needs its value verified.','Calls1b9cc4..1b9d14 supply indices6..11 to ownerf24/f54/f84/fb4/fe4/1014. These correspond to the second bank of the packaged AIF table.'],'limits':['Only initializer suffix executed, using ordinary synthetic memory. Base initializer and hardware-binding calls not executed.','These are concrete available channel objects; which one is held by the traced backend at+28 remains unresolved.'],'next':['Find backend+28 assignment and match it to the initialized channel object; resolve virtual execution target.']}
p=r/'evidence/gamma-movie-goal';(p/'aif-channel-initializer-tests.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print('PASS twelve native channel initializer suffix cases.')
