import os,sys,json,struct,collections
from pathlib import Path
R=Path(__file__).resolve().parents[1]; BASE=0x635c6000
FW=Path(r'D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin')
img=FW.read_bytes(); funcs=json.loads((R/'functions.json').read_text(encoding='utf-8'))
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_OP_REG
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN); md.detail=True

def hx(x): return f'0x{x:08x}'
def dis(f):
 va=int(f['va'],16); size=min(f.get('size') or 0,8192); o=va-BASE
 return list(md.disasm(img[o:o+size],va)) if o>=0 and o+size<=len(img) else []
import importlib.util
spec=importlib.util.spec_from_file_location('picxref',R/'scripts'/'picxref.py'); picxref=importlib.util.module_from_spec(spec); spec.loader.exec_module(picxref)
def base_access(f):
 return picxref.analyse(img,f,want=0x645ff774)
# validated base-forming accesses and control
base=[]
for f in funcs:
 for inst in base_access(f):
  base += [(int(f['va'],16),a) for a in inst['accesses']]
ctrl=[(hx(fn),a['offset'],a['op'],hx(a['site'])) for fn,a in base if (a['offset']==0x110 and a['op'].startswith('str')) or (a['offset'] in (0x20,0x24) and a['op'].startswith('ldr'))]
print('N1 base-forming positive control',ctrl)
# broad PC base + register copy/displacement + call tracking is beyond picxref, implement sequential local propagation.
# references collected via pair resolution then calls; args r0-r3 value=(base, displacement)
calls=[]; accs=[]; event_hits=[]
for f in funcs:
 ins=dis(f)
 if not ins: continue
 pend={}; holds={};
 for x in ins:
  m=x.mnemonic.lower(); ops=x.operands
  if m.startswith('ldr') and len(ops)>1 and ops[1].type==ARM_OP_MEM and md.reg_name(ops[1].mem.base)=='pc':
   t=((x.address+4)&~3)+ops[1].mem.disp; o=t-BASE
   if 0<=o<=len(img)-4: pend[md.reg_name(ops[0].reg)]=struct.unpack_from('<I',img,o)[0]
  elif m.startswith('add') and len(ops)>=2 and any(o.type==ARM_OP_REG and md.reg_name(o.reg)=='pc' for o in ops):
   rd=md.reg_name(ops[0].reg)
   if rd in pend: holds[rd]=( (pend.pop(rd)+x.address+4)&0xffffffff,0)
  elif m in ('mov','mov.w') and len(ops)==2 and ops[1].type==ARM_OP_REG:
   s,d=md.reg_name(ops[1].reg),md.reg_name(ops[0].reg)
   if s in holds: holds[d]=holds[s]
   else: holds.pop(d,None)
  elif m.startswith('add') and len(ops)>=3 and ops[1].type==ARM_OP_REG:
   s,d=md.reg_name(ops[1].reg),md.reg_name(ops[0].reg)
   if s in holds:
    disp=ops[2].imm if ops[2].type==ARM_OP_IMM else 0
    holds[d]=(holds[s][0],holds[s][1]+disp)
  elif m.startswith(('ldr','str')) and len(ops)>1 and ops[1].type==ARM_OP_MEM:
   b=md.reg_name(ops[1].mem.base)
   if b in holds and holds[b][0]==0x645ff774:
    w=1 if m.startswith(('ldrb','strb')) else 2 if m.startswith(('ldrh','strh')) else 4
    accs.append((int(f['va'],16),{'op':m,'width':w,'offset':holds[b][1]+ops[1].mem.disp,'site':x.address}))
  if m in ('bl','blx','b.w','b'):
   args=[]
   for i in range(4):
    v=holds.get('r'+str(i)); args.append(v if v and v[0]==0x645ff774 else None)
   if any(args):
    callee=ops[0].imm if ops and ops[0].type==ARM_OP_IMM else None
    calls.append({'caller':int(f['va'],16),'site':x.address,'callee':callee,'args':args,'tail':m in ('b.w','b')})
  # collect immediates used by event ID checks / arguments
  for op in ops:
   if op.type==ARM_OP_IMM and op.imm in (0x2044,0x2042): event_hits.append((int(f['va'],16),x.address,m,op.imm))
print('N1 call sites tracked',len(calls));
for c in calls: print('CALL',json.dumps({**c,'caller':hx(c['caller']),'site':hx(c['site']),'callee':hx(c['callee']) if c['callee'] else None}))
# field summary
field=collections.defaultdict(lambda:{'readers':set(),'writers':set()})
for fn,a in base+accs:
 if a['op'].startswith('ldr'): field[a['offset']]['readers'].add(hx(fn))
 else: field[a['offset']]['writers'].add(hx(fn))
print('N1 fields total',len(field)); print('N1 near +100..120',json.dumps({hx(k):{z:sorted(v) for z,v in d.items()} for k,d in sorted(field.items()) if 0x100<=k<=0x120},indent=2))
print('N2 event immediate sites',len(set(event_hits)))
for h in sorted(set(event_hits)): print('EVENT',hx(h[0]),hx(h[1]),h[2],hex(h[3]))

