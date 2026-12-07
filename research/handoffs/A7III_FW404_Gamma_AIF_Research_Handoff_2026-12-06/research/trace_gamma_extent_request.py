"""Reproduce static caller and request evidence; no device operations."""
from pathlib import Path
import hashlib,json
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
r=Path(__file__).resolve().parent;b=(r/'extracted_dat/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin').read_bytes();h=hashlib.sha256(b).hexdigest();assert h=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
c=Cs(CS_ARCH_ARM,CS_MODE_THUMB);c.skipdata=True
callers=[{'offset':hex(a),'target':o} for a,s,m,o in c.disasm_lite(b[:0x810000],0) if m in ('bl','b.w') and o in ('#0x12265c','#0x123f2c')]
assert callers==[{'offset':'0x1240e2','target':'#0x12265c'},{'offset':'0x124b6e','target':'#0x123f2c'}]
windows=[(0x123f2c,0x123f50),(0x1240dc,0x1240ea),(0x124b5e,0x124b76),(0x12265c,0x1226ac),(0x1228f8,0x12290c),(0x6b5d38,0x6b5d5c),(0x12e538,0x12e570)]
p=r/'evidence/gamma-movie-goal';(p/'first-extent-request.txt').write_text('\n'.join(f'{i.address:08x}: {i.mnemonic} {i.op_str}' for a,z in windows for i in c.disasm(b[a:z],a)))
out={'sha256':h,'direct_thumb_callers':callers,'confirmed':['123f2c preserves incoming objectR0 asR5 and configurationR1 asR6;1240dc passes these unchanged to12265c.','Caller124b6e invokes123f2c only on the inspected branch where configuration1c->8->64 equals1. The semantics of this field remain unknown.','12265c converts object24 extents to stack20, then passes requestbaseSP18 to6b5d38 at122904: the converted descriptor is request+8.','6b5d38 preserves request pointer inR7 and passes it asR1 to12e538. That function passes it to translator12e374 with three output areas and an auxiliary area.'],'limits':['Static flow and direct-call candidates, not complete execution or exhaustive indirect-call discovery.','Identity with the object initialized by Split Open still needs the enclosing124b6e caller verified.','No sample precision, input/output role or movie-route connection established by request construction.'],'next':['Trace enclosing caller of124b6e back to124c78 and inspect12e374 conversion of request+8 and downstream submission.']}
(p/'first-extent-request.json').write_text(json.dumps(out,indent=2));ck=json.loads((p/'checkpoint.json').read_text());ck['confirmed']=list(dict.fromkeys(ck['confirmed']+out['confirmed']));ck['next']=out['next'];(p/'checkpoint.json').write_text(json.dumps(ck,indent=2));print(json.dumps(out,indent=2))
