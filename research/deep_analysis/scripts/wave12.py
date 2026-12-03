#!/usr/bin/env python3
"""Wave 12 targeted PIC-aware analysis; all decoding starts at functions.json starts."""
import os, sys, json, struct
from collections import defaultdict
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_OP_MEM, ARM_OP_REG, ARM_OP_IMM

HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
BASE=0x635c6000; FW=os.environ.get('FW')
if not FW: raise SystemExit('set FW to verified av-cam.bin')
img=open(FW,'rb').read(); funcs=json.load(open(os.path.join(ROOT,'functions.json')))
byva={int(f['va'],16):f for f in funcs}; md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN); md.detail=True
def hx(n): return '0x%08x'%n
def insns(f):
 va=int(f['va'],16); sz=min(f.get('size') or 0,8192); off=va-BASE
 return list(md.disasm(img[off:off+sz],va)) if 0<=off and off+sz<=len(img) else []
def refscan(f):
 pending={}; out=[]
 for x in insns(f):
  o=x.operands; m=x.mnemonic.lower()
  if m.startswith('ldr') and len(o)>1 and o[1].type==ARM_OP_MEM and md.reg_name(o[1].mem.base)=='pc':
   a=((x.address+4)&~3)+o[1].mem.disp; z=a-BASE
   if 0<=z<=len(img)-4: pending[md.reg_name(o[0].reg)]=struct.unpack_from('<I',img,z)[0]
  elif m.startswith('add') and len(o)>=2 and any(a.type==ARM_OP_REG and md.reg_name(a.reg)=='pc' for a in o):
   r=md.reg_name(o[0].reg)
   if r in pending: out.append((x.address,(pending.pop(r)+x.address+4)&0xffffffff))
 return out
def cstr(a):
 z=a-BASE
 if not 0<=z<len(img): return None
 b=bytearray()
 while z<len(img) and len(b)<120 and img[z]:
  if not 9<=img[z]<127:return None
  b.append(img[z]);z+=1
 return b.decode() if len(b)>=3 else None
def pic_accesses(f):
 holds={}; pending={}; out=[]
 for x in insns(f):
  o=x.operands;m=x.mnemonic.lower()
  if m.startswith('ldr') and len(o)>1 and o[1].type==ARM_OP_MEM and md.reg_name(o[1].mem.base)=='pc':
   a=((x.address+4)&~3)+o[1].mem.disp; z=a-BASE
   if 0<=z<=len(img)-4:pending[md.reg_name(o[0].reg)]=struct.unpack_from('<I',img,z)[0]
   continue
  if m.startswith('add') and len(o)>=2 and any(a.type==ARM_OP_REG and md.reg_name(a.reg)=='pc' for a in o):
   r=md.reg_name(o[0].reg)
   if r in pending:
    t=(pending.pop(r)+x.address+4)&0xffffffff;holds[r]=t;out.append([x.address,t,[]])
   continue
  if m in ('mov','mov.w') and len(o)==2 and o[1].type==ARM_OP_REG:
   s,d=md.reg_name(o[1].reg),md.reg_name(o[0].reg)
   if s in holds:holds[d]=holds[s]
  if (m.startswith('ldr') or m.startswith('str')) and len(o)>1 and o[1].type==ARM_OP_MEM:
   b=md.reg_name(o[1].mem.base)
   if b in holds:
    width=1 if m.startswith(('ldrb','strb')) else 2 if m.startswith(('ldrh','strh')) else 4
    out.append([None,holds[b],{'op':m,'width':width,'offset':o[1].mem.disp,'site':x.address}])
 return out

tbl=json.load(open(os.path.join(ROOT,'av_command_table.json')))
ids=['0x411b','0x411d','0x411e','0x4121','0x4122','0x4002']
print('P1 positive control 0x4002:')
ctrl=next(r for r in tbl if r['command_id']=='0x4002'); hf=byva[int(ctrl['handler_va'],16)&~1]
print(' handler',ctrl['handler_va'],'accesses',[(hx(a[2]['site']),a[2]['op'],a[2]['width'],hex(a[2]['offset'])) for a in pic_accesses(hf) if a[2] and a[1]==0x645ff774])
print(' request byte reads',[(hx(x.address),x.mnemonic,x.op_str) for x in insns(hf) if x.mnemonic.lower().startswith('ldrb')])
for cid in ids[:-1]:
 row=next(r for r in tbl if r['command_id']==cid);print('\nCOMMAND',cid,'handler',row['handler_va'],'checker',row['checker_va'])
 for role in ('handler','checker'):
  va=int(row[role+'_va'],16)&~1;f=byva.get(va)
  if not f: print(role,'NO FUNCTION START');continue
  print(role,'fn',hx(va),'strings',[(hx(site),hx(t),cstr(t)) for site,t in refscan(f) if cstr(t)])
  acc=[]
  for site,t,a in pic_accesses(f):
   if a and 0x645ff774<=t<=0x645ff774+0x1000: acc.append((a['op'],a['width'],a['offset'],a['site']))
  print(' LiroSeq accesses',[(op,w,hex(o),hx(s)) for op,w,o,s in acc])
  print(' byte loads',[(hx(x.address),x.op_str) for x in insns(f) if x.mnemonic.lower().startswith('ldrb')])
  print(' event-ish calls',[(hx(x.address),x.op_str) for x in insns(f) if x.mnemonic.lower().startswith('bl') and '6396a2dc' in x.op_str.lower()])

# P2 direct callers according to functions.json plus decoded direct calls / resolved refs.
for target in (0x63be58a2,0x63be5850):
 target_fn=byva.get(target)
 callers=[int(v,16) for v in (target_fn or {}).get('callers',[])]
 print('\nP2 target',hx(target),'metadata matches',[hx(x) for x in callers])
 resolved=[(int(f['va'],16),site) for f in funcs for site,t in refscan(f) if t==target]
 direct=[]
 for f in funcs:
  for x in insns(f):
   if x.mnemonic.lower().startswith(('bl','blx')) and x.operands and x.operands[-1].type==ARM_OP_IMM and (x.operands[-1].imm&~1)==(target&~1): direct.append((int(f['va'],16),x.address))
 print(' PIC-formed target refs',[(hx(a),hx(b)) for a,b in resolved])
 print(' decoded direct-call sites',[(hx(a),hx(b)) for a,b in direct])
 for va in sorted(set(callers+[a for a,b in resolved]+[a for a,b in direct])):
  f=byva.get(va)
  if f: print(' caller',hx(va),'strings',[s for _,t in refscan(f) if (s:=cstr(t))])

# P2c/P3 references into attribute data range, access offsets, stores.
lo=0x63f932b6; hi=lo+354*5
hits=[]
for f in funcs:
 for site,t in refscan(f):
  if lo<=t<hi:
   # PIC xref analyzer's intra-function base/register-offset tracking, compact local equivalent
   accesses=[]
   for s,target,a in pic_accesses(f):
    if a and target==t: accesses.append((a['op'],a['width'],a['offset'],a['site']))
   hits.append((int(f['va'],16),site,t,accesses))
print('\nP2c/P3 PIC formations inside attribute range',len(hits))
for fn,site,t,acc in hits: print(hx(fn),'forms',hx(t),'at',hx(site),'accesses',[(op,w,hex(o),hx(s)) for op,w,o,s in acc])
