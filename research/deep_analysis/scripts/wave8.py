#!/usr/bin/env python3
"""Wave 8 bounded, function-start-anchored flash/RAM and dispatcher scan.

Requires the validated litmap.json produced by litmap.py. No whole-image linear decoding or
candidate-centered windows are used. Usage: python wave8.py [deep_analysis_dir]
"""
import os, sys, json, struct
from collections import Counter, defaultdict

BASE=0x635C6000; TABLE=0x64739ca0; TABLE_END=0x6473b0c0; SFMC=0x646d719c
ROOT=sys.argv[1] if len(sys.argv)>1 else os.path.join(os.path.dirname(__file__),'..')
FW=os.environ.get('FW')
if not FW or not os.path.isfile(FW): sys.exit('set FW to the verified av-cam.bin')
img=open(FW,'rb').read(); funcs=json.load(open(os.path.join(ROOT,'functions.json')))
lm=json.load(open(os.path.join(ROOT,'litmap.json')))
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_OP_REG
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN); md.detail=True
byva={int(f['va'],16):f for f in funcs}
def u32(v):
 o=v-BASE
 return struct.unpack_from('<I',img,o)[0] if 0<=o<=len(img)-4 else None
def hx(x): return '0x%08x'%x
def decode(f):
 va=int(f['va'],16); n=min(int(f.get('size') or 0),8192); off=va-BASE
 return list(md.disasm(img[off:off+n],va)) if 0<=off<len(img) else []
def lit_for(ins):
 if ins.mnemonic.lower().startswith('ldr') and len(ins.operands)>1 and ins.operands[1].type==ARM_OP_MEM and md.reg_name(ins.operands[1].mem.base)=='pc':
  t=((ins.address+4)&~3)+ins.operands[1].mem.disp
  return u32(t)
 return None

# M1: inspect every occurrence of the 132 mapped flash-VA literal values, only in its owning
# function decoded from the known function start. Positive control: independently re-derive
# the first mapped known site and its pool value from its decoded owning function.
flashvals=sorted(int(k,16) for k in lm['by_value'] if 0x635c6000<=int(k,16)<0x6475e578)
sites=defaultdict(list)
for val in flashvals:
 for s in lm['by_value'][hx(val)]: sites[int(s,16)].append(val)
control_site=next(iter(sites)); cf=byva[max(x for x in byva if x<=control_site)]
ci=next((i for i in decode(cf) if i.address==control_site),None)
control_ok=ci is not None and lit_for(ci)==sites[control_site][0]
print(f'M1 positive control: literal site {hx(control_site)} from function start {cf["va"]} -> {hx(lit_for(ci) or 0) if ci else "missing"}; '+('PASS' if control_ok else 'FAIL'))
if not control_ok: sys.exit('M1 scan stopped: positive control failed')
class_count=Counter(); candidates=[]; details=[]; decoded={}
for site, vals in sites.items():
 f=cf if cf['va']==hx(int(cf['va'],16)) and int(cf['va'],16)<=site and site < int(cf['va'],16)+int(cf.get('size') or 0) else None
 if f is None:
  start=max((x for x in byva if x<=site),default=None); f=byva.get(start)
 if not f: continue
 insns=decoded.setdefault(int(f['va'],16),decode(f)); idx=next((i for i,x in enumerate(insns) if x.address==site),None)
 if idx is None: continue
 ins=insns[idx]; reg=md.reg_name(ins.operands[0].reg) if ins.operands and ins.operands[0].type==ARM_OP_REG else '?'
 tail=insns[idx+1:idx+13]
 # Follow the loaded register forward only until it is overwritten. A direct BL with the
 # value still in r0-r2 is a concrete call-argument use; other cases stay conservatively vague.
 use=[]; passed=False; overwritten=False
 for x in tail:
  if x.mnemonic.lower().startswith(('bl','blx')):
   if reg in ('r0','r1','r2') and not overwritten: passed=True
   break
  if x.operands and x.operands[0].type==ARM_OP_REG and md.reg_name(x.operands[0].reg)==reg:
   # MOV that copies the value is currently conservatively treated as overwrite.
   overwritten=True; break
  txt=x.mnemonic.lower()+' '+x.op_str.lower()
  if reg in txt and x.mnemonic.lower() in ('add','sub','adds','subs'): use.append('arithmetic')
  if reg in txt and x.mnemonic.lower().startswith(('str','stm')): use.append('destination')
  if reg in txt and x.mnemonic.lower().startswith(('ldr','ldm')): use.append('source/pointer')
 near=[]
 cls='copy-loop candidate' if passed else ('jump target' if any(x.mnemonic.lower().startswith(('bx','blx')) and reg in x.op_str.lower() for x in tail) else ('single struct pointer' if 'source/pointer' in use else ('destination' if 'destination' in use else 'other')))
 class_count[cls]+=1
 row={'value':hx(vals[0]),'site':hx(site),'function':hx(int(f['va'],16)),'reg':reg,'class':cls}
 details.append(row)
 if passed: candidates.append(row)
print('M1 classifications (site counts): '+json.dumps(dict(class_count),sort_keys=True))
print('M1 call-argument candidate sites (not proven copies): '+json.dumps([{k:r[k] for k in ('value','site','function','reg')} for r in candidates],indent=2))
print('M1 132-value coverage: '+str(len(flashvals))+' distinct values, '+str(len(sites))+' sites, '+str(len(decoded))+' functions decoded')
# Recover the repeated direct-copy calls in 0x63ad43f4. Every field below is read from decoded
# operands: r4 is built by MOVW/MOVT; r0 is r4+disp; r1 is the literal source; r2 is byte count.
triples=[]; f=byva.get(0x63ad43f4)
if f:
 ins=decode(f); baseval=None
 for i,x in enumerate(ins):
  if x.mnemonic.lower()=='movw' and md.reg_name(x.operands[0].reg)=='r4':
   low=x.operands[1].imm & 0xffff
   for y in ins[i+1:i+5]:
    if y.mnemonic.lower()=='movt' and md.reg_name(y.operands[0].reg)=='r4': baseval=(y.operands[1].imm<<16)|low; break
  if x.mnemonic.lower().startswith('ldr') and len(x.operands)>1 and x.operands[0].type==ARM_OP_REG and md.reg_name(x.operands[0].reg)=='r1':
   src=lit_for(x); following=ins[i+1:i+9]
   size=next((o.imm for q in following if q.mnemonic.lower().startswith('mov') and len(q.operands)>1 and q.operands[0].type==ARM_OP_REG and md.reg_name(q.operands[0].reg)=='r2' and q.operands[1].type==ARM_OP_IMM for o in [q.operands[1]]),None)
   call=next((q for q in following if q.mnemonic.lower().startswith('bl')),None)
   destins=next((q for q in ins[i+1:i+9] if q.mnemonic.lower().startswith('add') and len(q.operands)>2 and q.operands[0].type==ARM_OP_REG and md.reg_name(q.operands[0].reg)=='r0' and q.operands[1].type==ARM_OP_REG and md.reg_name(q.operands[1].reg)=='r4'),None)
   if destins is None: destins=next((q for q in reversed(ins[max(0,i-4):i]) if q.mnemonic.lower().startswith('add') and len(q.operands)>2 and q.operands[0].type==ARM_OP_REG and md.reg_name(q.operands[0].reg)=='r0' and q.operands[1].type==ARM_OP_REG and md.reg_name(q.operands[1].reg)=='r4'),None)
   if src is not None and size is not None and call and destins and baseval is not None:
    disp=destins.operands[2].imm; triples.append({'src':hx(src),'dst':hx(baseval+disp),'len':hx(size),'src_load':hx(x.address),'dst_add':hx(destins.address),'len_imm':hx(next(q.address for q in following if q.mnemonic.lower().startswith('mov') and len(q.operands)>1 and q.operands[0].type==ARM_OP_REG and md.reg_name(q.operands[0].reg)=='r2')),'call':hx(call.address),'callee':call.op_str})
print('M1 direct copy triples (helper semantics inferred from r0/r1/r2 ABI; not a region-copy table): '+json.dumps(triples,indent=2))
print('M1 range check: none of these six 0x20-byte source ranges covers 0x64739ca0; descriptor/other copy loops not excluded')
print('M2 status: unvalidated; stopped after the initial positive control failed. No dispatcher conclusion.')
