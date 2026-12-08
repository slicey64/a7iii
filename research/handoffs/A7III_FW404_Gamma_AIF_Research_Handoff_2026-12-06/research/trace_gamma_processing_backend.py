"""Record processing-route join and test selector assignment offline."""
from pathlib import Path
import hashlib,json,struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x10000)
u.mem_write(m,bytes(0x100));u.reg_write(UC_ARM_REG_R4,m);u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_SP,m+0x8000)
u.mem_write(m+0x8050,struct.pack('<I',0xdeadbeef));u.emu_start((base+0x1226ec)|1,base+0x1226fc,count=10)
assert u.reg_read(UC_ARM_REG_PC)==base+0x1226fc;assert struct.unpack('<I',u.mem_read(m+0x8050,4))[0]==0
p=r/'evidence/gamma-movie-goal';c=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
windows=[(0x1248a4,0x1248c0),(0x1249d0,0x124a16),(0x124b5e,0x124b76),(0x124d34,0x124d48),(0x1226ac,0x1226b0),(0x1226ec,0x1226fc),(0x12e5ae,0x12e5c8),(0x12e490,0x12e4ac),(0x1b3b1c,0x1b3b5c)]
(p/'processing-backend-join.txt').write_text('\n'.join(f'{i.address:08x}: {i.mnemonic} {i.op_str}' for a,z in windows for i in c.disasm(b[a:z],a)))
out={'sha256':h,'native_test':'1226ec success suffix overwrites request38 with zero','confirmed':['Enclosing caller1248a4 saves moduleR0 inR4 and configurationR1 inR7. It is called from124c78 at124d44 using the same module/configuration previously passed to123710 Open.','The successful branch at124b68 passes that module/configuration to123f2c and onward12265c. R4 replacement with1000 at1249e0 belongs to an error path exiting via124c1c.','After1189e8 returns0,1226ec stores that zero atSP50, which is request38 relative toSP18. Native success-suffix test confirms the assignment. Thus this successful request uses selector0 in6c1226, the extent-copy branch.','12e538 sends translated buffer structure asR2 to12e490;12e490 forwards it asR1 to1b3b1c; following object lookup/type checks,1b3b1c tail-calls705a38 with that pointer asR1.'],'limits':['Conditional static caller-chain join, not full firmware execution or proof of live movie reachability.','Backend705a38 and image packing remain unclassified; selector0 is not identified as an8-bit or10-bit mode.'],'next':['Inspect705a38 consumption of translated+2c buffer descriptor and associated format fields; compare processing backend with movie/ISP endpoints.']}
(p/'processing-backend-join.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print(json.dumps(out,indent=2))
