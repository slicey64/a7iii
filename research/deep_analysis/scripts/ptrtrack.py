#!/usr/bin/env python3
"""Conservative ARM Thumb pointer tracker for the A7III firmware.

PIC rule: an LDR literal at A loads V from Align(A+4,4)+imm; a later ``add rD,pc``
at site B resolves V+B+4 (the ADD PC is NOT aligned).  Two known broken methods:
never sweep the whole image with Capstone (data desynchronizes and truncates it), and
never disassemble a fixed window before an address (it may start mid-instruction).
Decode only from ``functions.json`` starts and stop at each recorded extent.

Domain: TOP, Const(integer), Ptr(base, byte displacement). The scanner tracks local
register facts and records accesses, calls, and registered table target sets. It is
currently a linear anchored pass; it does NOT yet implement CFG joins/fixpoint, stack
slots, or interprocedural argument propagation. Its consumers/callers outputs are
therefore local evidence only, not valid whole-call-graph results. Global stores and
reloads are incomplete and must be treated as lower confidence.

CLI: selftest | build | consumers ADDRESS [--offset N] [--reads] [--depth N] |
callers FUNC | accesses FUNC. Cache: ptrtrack.json, schema 1, keyed by the firmware
SHA-256; stale hashes are refused. Registry and known bases are in ptrtrack_registry.json.

CURRENT BLIND SPOTS: CFG/fixpoint meet is not implemented; stack slots and incoming
argument abstractions are not propagated across calls; registered indirect-call target
sets are enumerated but callees are not enqueued; global reload recovery is incomplete;
no full ARM condition/predicate semantics; unknown pointer aliases, heap fields without
a tracked base, DMA/runtime writes, jump-table edges, exceptions, and paths beyond a
function are untracked. Disassembly is capped at 8192 bytes per function. Results are
static evidence, not proof of runtime reachability.
"""
import os, sys, json, struct, hashlib, argparse, time
from collections import defaultdict, deque
from pathlib import Path

BASE=0x635C6000; ROOT=Path(__file__).resolve().parents[1]
FW=Path(os.environ.get('FW',r'D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin'))
CACHE=ROOT/'ptrtrack.json'; REG=ROOT/'ptrtrack_registry.json'
def hx(x): return '0x%08x'%x
def load():
    b=FW.read_bytes(); sha=hashlib.sha256(b).hexdigest()
    expected='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7'
    if sha!=expected: raise SystemExit('firmware SHA mismatch: '+sha)
    return b,sha
def disasm(img, f, md):
    va=int(f['va'],16); n=min(int(f.get('size') or 0),8192); off=va-BASE
    if n<=0 or off<0 or off+n>len(img): return []
    return list(md.disasm(img[off:off+n],va))
def build():
    from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_OP_REG
    img,sha=load(); funcs=json.loads((ROOT/'functions.json').read_text()); reg=json.loads(REG.read_text())
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN); md.detail=True
    # Known absolute targets plus registered data tables.
    tables={int(t['base'],16):t for t in reg['tables']}; decoded=0
    accesses=[]; calls=[]; const_comps=[]; pic=[]; trunc=[]; global_mem={}
    # Prefer the lower true function start when malformed +2 duplicates overlap it.
    # This avoids double-counting one access decoded from two competing anchors.
    ordered=sorted(funcs,key=lambda z:int(z['va'],16)); accepted=[]; collapsed=0; cover_end=-1
    for f in ordered:
        va=int(f['va'],16)
        if va < cover_end:
            collapsed+=1; continue
        accepted.append(f)
        cover_end=max(cover_end,va+min(int(f.get('size') or 0),8192))
    # Function-anchored local abstract interpretation. Facts are killed on every destination write.
    for f in accepted:
        fn=int(f['va'],16); ins=disasm(img,f,md)
        if not ins: continue
        decoded+=1
        regs={}; stack={}; pending={}; last_cmp=[]; chain=[hx(fn)]
        for x in ins:
            m=x.mnemonic.lower(); o=x.operands; site=x.address
            def rn(op): return md.reg_name(op.reg) if op.type==ARM_OP_REG else None
            # PC literal load
            if m.startswith('ldr') and len(o)>=2 and o[1].type==ARM_OP_MEM and md.reg_name(o[1].mem.base)=='pc':
                a=((site+4)&~3)+o[1].mem.disp; off=a-BASE
                if 0<=off<=len(img)-4:
                    v=struct.unpack_from('<I',img,off)[0]; regs[rn(o[0])]=('C',v); pending[rn(o[0])]=v
                else: regs[rn(o[0])]=None
                continue
            # Resolve PIC base before generic add handling.
            if m.startswith('add') and len(o)>=2 and any(z.type==ARM_OP_REG and md.reg_name(z.reg)=='pc' for z in o[1:]):
                d=rn(o[0]); v=pending.pop(d,None)
                if v is not None:
                    target=(v+site+4)&0xffffffff; regs[d]=('P',hx(target),0); pic.append({'site':hx(site),'target':hx(target),'func':hx(fn)})
                else: regs[d]=None
                continue
            # Memory accesses, including exact stack slots and known globals.
            if (m.startswith('ldr') or m.startswith('str')) and len(o)>=2 and o[1].type==ARM_OP_MEM:
                d=rn(o[0]); mem=o[1].mem; breg=md.reg_name(mem.base); bv=regs.get(breg); disp=mem.disp
                width=1 if m.endswith('b') or m.endswith('bt') else 2 if m.endswith('h') else 4
                if bv and bv[0]=='P':
                    target=bv[1]; ofs=(bv[2]+disp) if bv[2] is not None else disp
                    accesses.append({'func':hx(fn),'site':hx(site),'op':m,'width':width,'base':target,'offset':ofs,'chain':chain,'confidence':'medium' if bv[2] is None else 'high'})
                    if m.startswith('str') and d and regs.get(d) and regs[d][0]=='P' and target in reg.get('known_globals',[]):
                        global_mem[(target,ofs)]=regs[d]
                    if m.startswith('ldr'):
                        val=global_mem.get((target,ofs))
                        tab=tables.get(int(target,16)) if target.startswith('0x') else None
                        if val: regs[d]=val
                        elif tab and ofs in (tab.get('handler_offset'),tab.get('checker_offset')):
                            # Unknown record index: enumerate the registered field across all records.
                            base=int(tab['base'],16); stride=int(tab['stride']); count=int(tab['count']); field=ofs
                            targets=[]
                            for ix in range(count):
                                pos=base-BASE+ix*stride+field
                                if 0<=pos<=len(img)-4: targets.append(hx(struct.unpack_from('<I',img,pos)[0]&~1))
                            regs[d]=('TABLE',tab['name'],field,targets)
                        else: regs[d]=None
                else:
                    regs[d]=None if m.startswith('ldr') else regs.get(d)
                continue
            if m in ('bl','blx','b','b.w'):
                target=None
                if o and o[0].type==ARM_OP_IMM: target=o[0].imm & ~1
                elif o and o[0].type==ARM_OP_REG:
                    tv=regs.get(rn(o[0]))
                    if tv and tv[0]=='P':
                        tab=tables.get(int(tv[1],16));
                        if tab: target={'table':tab['name'],'offset':tv[2]}
                    elif tv and tv[0]=='TABLE': target={'table':tv[1],'field':tv[2],'targets':tv[3]}
                args=[regs.get('r%d'%i) for i in range(4)]
                calls.append({'caller':hx(fn),'site':hx(site),'target':hx(target) if isinstance(target,int) else target,'args':args,'tail':m in ('b','b.w'),'chain':chain})
                for r in ('r0','r1','r2','r3','r12'): regs[r]=None
                continue
            if m in ('mov','mov.w') and len(o)>=2:
                d=rn(o[0]); s=rn(o[1]); regs[d]=regs.get(s) if s else (('C',o[1].imm) if o[1].type==ARM_OP_IMM else None); continue
            if m.startswith(('add','sub')) and len(o)>=3 and rn(o[0]):
                d=rn(o[0]); s=rn(o[1]); a=regs.get(s); b=o[2]
                if a and b.type==ARM_OP_IMM:
                    k=b.imm*(1 if m.startswith('add') else -1)
                    regs[d]=(('P',a[1],(a[2]+k if a[2] is not None else None)) if a[0]=='P' else ('C',(a[1]+k)&0xffffffff) if a[0]=='C' else None)
                elif a and a[0]=='P' and b.type==ARM_OP_REG:
                    regs[d]=('P',a[1],None)
                else: regs[d]=None
                continue
            if m.startswith('cmp'):
                last_cmp=[v for v in o if v.type==ARM_OP_IMM]
                if last_cmp: const_comps.append({'func':hx(fn),'site':hx(site),'imm':hx(last_cmp[-1].imm & 0xffffffff)})
            # Generic conservative destination invalidation. Capstone writeback lists destination regs.
            try:
                writes,_=x.regs_access()
                for rid in writes:
                    name=md.reg_name(rid)
                    if name in ('r0','r1','r2','r3','r4','r5','r6','r7','r8','r9','r10','r11','r12','sp','lr'): regs[name]=None
            except Exception: pass
        # cap marker: oversized functions are intentionally bounded
        if (f.get('size') or 0)>8192: trunc.append({'func':hx(fn),'reason':'8192-byte function decode cap'})
    data={'schema':2,'sha256':sha,'functions':decoded,'duplicate_function_entries_collapsed':collapsed,'accesses':accesses,'calls':calls,'pic':pic,'comparisons':const_comps,'truncated':trunc,'tables':reg['tables'],'built_at':time.time()}
    CACHE.write_text(json.dumps(data,separators=(',',':')))
    return data
def cache():
    _,sha=load()
    if not CACHE.exists(): raise SystemExit('cache missing; run build')
    d=json.loads(CACHE.read_text())
    if d.get('sha256')!=sha: raise SystemExit('stale ptrtrack cache; run build')
    return d
def control(d):
    tests=[]
    def add(n,ok,detail): tests.append((n,bool(ok),detail))
    pic={int(p['site'],16):int(p['target'],16) for p in d['pic']}
    add('PIC 0x63be4040 -> 0x645ff774',pic.get(0x63be4040)==0x645ff774,hx(pic.get(0x63be4040,0)))
    a=d['accesses'];
    def has(fn,off,op=None,site=None): return any(int(x['func'],16)==fn and x['offset']==off and (not op or x['op'].startswith(op)) and (not site or int(x['site'],16)==site) for x in a)
    add('handler store +0x110 at 0x63be4046',has(0x63be403c,0x110,'str',0x63be4046),str([x for x in a if x['func']=='0x63be403c' and x['offset']==0x110]))
    expected = [
        (0x110,'str',4,0x63be403c,0x63be4046),
        (0x20,'ldr',4,0x63be4afc,0x63be4b2e), (0x24,'ldr',4,0x63be4afc,0x63be4b36),
        (0x20,'ldr',4,0x63be4c70,0x63be4c96), (0x24,'ldr',4,0x63be4c70,0x63be4c9e),
        (0x20,'ldr',4,0x63be4c70,0x63be4dc4), (0x24,'ldr',4,0x63be4c70,0x63be4dcc),
        (0x20,'str',4,0x63be4c70,0x63be4e1a), (0x24,'str',4,0x63be4c70,0x63be4e20),
        (0x24,'ldr',4,0x63be50bc,0x63be516e),
        (0x48,'ldr',4,0x63be50bc,0x63be50c6), (0x48,'ldr',4,0x63be50bc,0x63be5140),
        (0x4c,'ldr',4,0x63be50bc,0x63be50d4), (0x4c,'ldr',4,0x63be50bc,0x63be5146),
        (0x50,'ldr',4,0x63be50bc,0x63be50dc), (0x50,'ldr',4,0x63be50bc,0x63be514c),
        (0x48,'ldr',1,0x63be234c,0x63be243a),
    ]
    for off,op,width,fn,site in expected:
        found=[x for x in a if int(x['func'],16)==fn and int(x['site'],16)==site and x['offset']==off and x['width']==width and x['op'].startswith(op)]
        add(f'{op} w{width} +{off:#x} func {hx(fn)} site {hx(site)}',bool(found),str(len(found)))
    exact=[x for x in a if int(x['func'],16)==0x63be58a2 and int(x['base'],16)==0x63f932b6]
    add('attribute table sole +4 byte read',len(exact)==1 and exact[0]['offset']==4 and exact[0]['width']==1 and exact[0]['op']=='ldrb' and int(exact[0]['site'],16)==0x63be58ca,str(exact))
    direct=[x for x in d['calls'] if x['target']=='0x63be5850' and x['caller']=='0x63dc578c']
    add('repeated direct dispatcher calls',len(direct)>1,str(len(direct)))
    for site,field in ((0x63be5872,12),(0x63be5878,4)):
        c=[x for x in d['calls'] if int(x['site'],16)==site]
        targets=(c[0]['args'][3][3] if c and c[0]['args'][3] and c[0]['args'][3][0]=='TABLE' else [])
        expected=[]
        raw=FW.read_bytes(); count=322; stride=16; base=0x64739ca0
        for ix in range(count): expected.append(hx(struct.unpack_from('<I',raw,base-BASE+ix*stride+field)[0]&~1))
        ok=bool(c) and len(targets)==322 and targets==expected
        add(f'table indirect resolution {hx(site)} field {field:+#x}',ok,f'{len(targets)} entries / {len(set(targets))} unique targets; matches image bytes={targets==expected}')
        # The current cache enumerates target sets but does not execute those callees with
        # inherited argument abstractions; make that limitation a visible blocking control.
        add(f'interprocedural continuation from {hx(site)}',False,'not implemented: table targets are enumerated, not enqueued')
    cmps=[x for x in d['comparisons'] if x['func']=='0x63bdf97c' and x['imm']=='0x00000142']
    add('lookup bound Const(0x142)',bool(cmps),str(cmps))
    none=[x for x in a if x['base']=='0x12345678']; add('negative invented base has no accesses',not none,'count='+str(len(none)))
    for n,ok,v in tests: print(('PASS' if ok else 'FAIL')+' | '+n+' | '+v)
    return all(t[1] for t in tests)
def main():
    p=argparse.ArgumentParser(); p.add_argument('cmd',choices=['selftest','build','consumers','callers','accesses']); p.add_argument('address',nargs='?'); p.add_argument('--offset',default='0'); p.add_argument('--reads',action='store_true'); p.add_argument('--depth',type=int,default=4); args=p.parse_args()
    if args.cmd=='build':
        t=time.time(); d=build(); print(json.dumps({'cache':str(CACHE),'functions':d['functions'],'accesses':len(d['accesses']),'calls':len(d['calls']),'elapsed_s':round(time.time()-t,2)})); return
    d=cache()
    if args.cmd=='selftest': sys.exit(0 if control(d) else 1)
    q=int(args.address,0); out=[]
    if args.cmd=='accesses': out=[x for x in d['accesses'] if int(x['func'],16)==q]
    elif args.cmd=='callers': out=[x for x in d['calls'] if x['target']==hx(q) or isinstance(x['target'],dict)]
    else:
        off=int(args.offset,0)
        out=[x for x in d['accesses'] if int(x['base'],16)==q and x['offset']==off and (not args.reads or x['op'].startswith('ldr'))]
    print(json.dumps({'query':args.cmd,'results':out,'count':len(out),'depth_cap':args.depth,'truncated':d['truncated']},indent=2))
if __name__=='__main__': main()
