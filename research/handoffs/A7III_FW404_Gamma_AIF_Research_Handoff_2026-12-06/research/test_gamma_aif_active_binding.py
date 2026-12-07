"""Composed native pointer slices: channel binding and active acquisition."""
from pathlib import Path
import hashlib,json,struct
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import *
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;m=0x10000000;u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(base,(len(b)+4095)&~4095);u.mem_write(base,b);u.mem_map(m,0x10000);rows=[]
owner=m+0x2000;backend=m;vt=m+0x5000
for bank in [0,1]:
 channel=owner+bank*0x860+0x6c4;u.mem_write(channel,struct.pack('<I',vt));u.mem_write(vt+8,struct.pack('<I',0x12345679))
 u.reg_write(UC_ARM_REG_R4,backend);u.reg_write(UC_ARM_REG_R5,owner);u.reg_write(UC_ARM_REG_R8,bank*0x860)
 u.emu_start((base+0x705b28)|1,base+0x705b34,count=8);assert u.reg_read(UC_ARM_REG_PC)==base+0x705b34
 assert struct.unpack('<I',u.mem_read(backend+0x4c,4))[0]==channel
 u.reg_write(UC_ARM_REG_R4,backend);u.emu_start((base+0x704d50)|1,base+0x704d58,count=8);assert u.reg_read(UC_ARM_REG_PC)==base+0x704d58
 assert struct.unpack('<I',u.mem_read(backend+0x28,4))[0]==channel
 rows.append({'bank':bank,'owner_relative_channel':hex(channel-owner),'channel_index_from_initializer':bank*6,'register_base_from_table':hex(0xf3002200+bank*0x100000)})
out={'sha256':h,'native_composed_cases':rows,'confirmed':['705ace initializer uses stride860 times its bank argument;705b28..705b32 binds backend4c to owner+bank*860+6c4.','704ad4 acquisition logic tests whether a requested backend28 slot is null; on successful acquisition704d50..704d54 copies backend4c into28 before invoking the channel virtual slot8.','Two composed native pointer slices verify bank0 binds owner6c4 and bank1 binds ownerf24; no virtual calls executed.','Owner initializer1b9a96 setsR5=0, passed at1b9b5e to707070 for owner6c4; ownerf24 receives explicit index6 at1b9cc0. These map to packaged AIF basesF3002200 andF3102200.'],'limits':['Bank selection for this particular development request is unresolved.','Existing nonnull active channel can bypass assignment; the full acquisition and construction chain has not been executed.','Same channel family does not prove identical runtime routing or pixel precision.'],'next':['Resolve the concrete backend class, constructor bank argument and virtual execution slot; compare channel0/6 format with gamma and movie routes.']}
p=r/'evidence/gamma-movie-goal';(p/'aif-active-binding-tests.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print('PASS two composed native channel-binding cases, no virtual or MMIO execution.')
