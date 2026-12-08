"""Resolve RTTI and matching vtable from firmware bytes, offline."""
from pathlib import Path
import hashlib,json,struct
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
base=0x635c6000;w=lambda a:struct.unpack_from('<I',b,a)[0];got=(base+0x1b3b2e+w(0x1b3b5c))&0xffffffff
types=[]
for literal in [0x1b3b60,0x1b3b64]:
 slot=(got+w(literal))&0xffffffff;ptr=w(slot-base);nameptr=w(ptr-base+4);o=nameptr-base;name=b[o:b.index(b'\0',o)].decode();types.append({'slot_va':hex(slot),'rtti_va':hex(ptr),'name':name})
assert types[0]['name']=='N6Camera7CamCore14CoreControllerE';assert types[1]['name']=='N6Camera7CamCore17DevelopControllerE'
assert w(0x10f3160)==0 and w(0x10f3164)==0x646edaf8
vtable=base+0x10f3168;target=w(0x10f3168+0xc);assert target==base+0x7046b3
out={'sha256':h,'dynamic_type_check_at':'file1b3b3e','types':types,'matching_vtable_va':hex(vtable),'slot_c_target_va':hex(target),'slot_c_target_file':'0x7046b2 Thumb','confirmed':['1b3b1c type-check507c9c receives RTTI CoreController and DevelopController, resolved through actual GOT slots and mangled names.','A zero-offset vtable header atfile10f3160 refers toDevelopController RTTI; its callable table beginsVA646b9168 and slotc points to7046b2.','7046b2 tests active channelobject28 and flagbyte90, then invokes channelvirtual10; analogous dispatch follows for other active channel slots.'],'limits':['RTTI establishes expected compatible class; a derived runtime type can override the matching base-class vtable. Concrete object constructor and vptr installation still need verification.','Channel execution dispatch is not proof of AVC encoding or higher-precision image data.'],'next':['Trace registry insertion and constructor of this DevelopController instance; resolve its bank argument and channelvirtual10 implementation.']}
ctor_got=(base+0x1b557a+w(0x1b559c))&0xffffffff
ctor_vptr=w(((ctor_got+w(0x1b55a0))&0xffffffff)-base)+8
assert ctor_vptr==vtable
assert w(0x10f3168+0x50)==base+0x705805
out['constructor_vptr_va']=hex(ctor_vptr)
out['confirmed'].extend(['Constructor1b5568 installs the matching DevelopController vtable at1b557c, resolved through PIC/GOT operands.','Provider705f0e accepts bank0/1 and invokes initialization virtual50 with selector5 and that bank; matching vtable virtual50 is705804.','Extended native core-link test verifies gamma object20 and AIF object4c share a bank: core0 pairsF3000000 withF3002200, core1 pairsF3100000 withF3102200.'])
out['limits'][0]='Constructor vptr verified statically; registry instance and actual request bank remain unresolved. No complete runtime initialization executed.'
out['next']=['Resolve registry key and actual bank of SplitEncode request; compare paired gamma/AIF path with SyncYCOut and AVC input. Shared bank alone does not establish shared pixel data.']
p=r/'evidence/gamma-movie-goal';(p/'backend-rtti.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print(json.dumps(out,indent=2))
