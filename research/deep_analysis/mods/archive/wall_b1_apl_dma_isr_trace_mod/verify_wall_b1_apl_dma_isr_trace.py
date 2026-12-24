#!/usr/bin/env python3
"""Firmware, SMOD, branch replay, and Unicorn telemetry checks for Wave 134b."""
import argparse, hashlib, os, struct, importlib.util
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE, UC_PROT_ALL
from unicorn.arm_const import *

HERE=Path(__file__).resolve().parent
FW=Path(os.environ.get('FW','/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin'))
MOD=HERE/'build/WallB1AplDmaIsrTrace.mod'; TRAMP=HERE/'build/wall_b1_apl_dma_isr_trace_trampoline.bin'
BASE=0x635c6000; HOOK=0x637751cc; STOCK=0xd0052901; SCR=0x64695f00; TV=0x64696020; MAGIC=0x54414257

def check(cond,msg):
    if not cond: raise SystemExit(msg)

def encode_bw(site,destination):
    delta=destination-(site+4)
    check(not(delta&1) and -(1<<24)<=delta<=(1<<24)-2,'B.W range/alignment')
    b=delta&0x1ffffff; s=(b>>24)&1; i1=(b>>23)&1; i2=(b>>22)&1
    j1=(~(i1^s))&1; j2=(~(i2^s))&1
    return (0xf000|(s<<10)|((b>>12)&0x3ff))|((0x9000|(j1<<13)|(j2<<11)|((b>>1)&0x7ff))<<16)

def check_lifecycle(fw, code, on, off, trampoline):
    # Reuse the isolated syscall/devmem model from the previous trace verifier.
    old_path=HERE.parent/'wall_b1_spica_isr_trace_mod'/'verify_wall_b1_spica_isr_trace.py'
    spec=importlib.util.spec_from_file_location('apl_lifecycle_model',old_path)
    model=importlib.util.module_from_spec(spec); spec.loader.exec_module(model)
    for name,value in {
        'HOOK_VA':HOOK,'HOOK_STOCK':STOCK,'HOOK_BYTES':bytes.fromhex('01 29 05 d0'),
        'HOOK_PAGE':HOOK&~0xfff,'HOOK_PA_PAGE':(HOOK-0x60000000)&~0xfff,
        'WINDOW_VA':SCR,'WINDOW_SIZE':0x280,'WINDOW_PAGE':SCR&~0xfff,
        'WINDOW_PA_PAGE':(SCR-0x60000000)&~0xfff,'WINDOW_MAP_LEN':0x2000,
        'HEADER_MAGIC':MAGIC,'TRAMP_VA':TV,'TRAMP_OFF':0x120,
        'TRAMP_CAPACITY':0x140,'TRAILING_SLACK':0x20,
        'LOG_PATH':'/tmp_bt/wall_b1_apl_dma_isr_trace.log',
    }.items(): setattr(model,name,value)
    sim=model.Simulator(fw,code)
    sim.lifecycle(on,True)
    branch=encode_bw(HOOK,TV)
    check(struct.unpack('<I',sim.uc.mem_read(HOOK,4))[0]==branch and sim.hook_writes==[(HOOK,4,branch)],'ON hook must be one aligned word store')
    check(struct.unpack('<8I',sim.uc.mem_read(SCR,32))==(MAGIC,0,0,0,0,0,0,0),'ON header init')
    check(bytes(sim.uc.mem_read(TV,len(trampoline)))==trampoline,'ON trampoline readback')
    check(any(x in model.log_text(sim) for x in ('armed=PASS telemetry_only','armed_hook_raw=')),'ON log')
    clean=model.Simulator(fw,code); clean.lifecycle(on,True); clean.hook_writes.clear(); clean.lifecycle(off,False)
    check(struct.unpack('<I',clean.uc.mem_read(HOOK,4))[0]==STOCK and clean.hook_writes==[(HOOK,4,STOCK)],'clean OFF restore')
    check(clean.nanosleeps==[(0,50_000_000)]*2,'clean OFF drain must use three equal reads')
    check(bytes(clean.uc.mem_read(SCR,0x280))==bytes(0x280),'clean OFF zero window')
    check('status=PASS stock_restored' in model.log_text(clean),'clean OFF status')
    timeout=model.Simulator(fw,code); timeout.lifecycle(on,True); timeout.hook_writes.clear(); timeout.rise_total_calls_on_sleep=True; timeout.lifecycle(off,False)
    check(len(timeout.nanosleeps)==30 and timeout.hook_writes==[(HOOK,4,STOCK)],'timeout OFF bounded restore')
    check('zero_window=SKIPPED_DRAIN_FAIL' in model.log_text(timeout) and any(timeout.uc.mem_read(SCR,0x280)),'timeout OFF must retain scratch')
    already=model.Simulator(fw,code); already.lifecycle(off,False)
    check('status=PASS already_stock' in model.log_text(already),'already-stock OFF path')
    print('Unicorn lifecycle PASS: ON readbacks; clean OFF; 30x50ms timeout retains scratch; already-stock OFF')
def main():
    fw=FW.read_bytes(); check(len(fw)==18449784 and hashlib.sha256(fw).hexdigest()=='e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7','firmware pin mismatch')
    word=fw[HOOK-BASE:HOOK-BASE+4]; check(word==bytes.fromhex('01 29 05 d0'),'hook stock bytes mismatch')
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN); md.detail=True
    print('Firmware PASS: SHA-256 pinned; stock 0x637751cc cmp r1,#1; beq 0x637751dc')
    raw=MOD.read_bytes(); check(len(raw)>=68,'short SMOD')
    magic,ver,flags,name,sz,fnv,bss,on,off,hooks=struct.unpack_from('<III32s6I',raw)
    code=raw[68:]; h=0x811c9dc5
    for b in code: h=((h^b)*0x01000193)&0xffffffff
    check((magic,ver,flags,name.split(b'\0')[0],sz,h,bss,hooks,on,off)==(0x444f4d53,2,0,b'Wall B1 APL DMA ISR Trace',len(code),fnv,0,0,on,on) and on&1,'SMOD validation failed')
    t=TRAMP.read_bytes(); check(len(t)<=0x140 and len(t)%2==0 and 0x280-0x120-len(t)>=0x20,'trampoline cap/slack')
    dis=list(md.disasm(word,HOOK)); check([(i.mnemonic,i.op_str.replace(' ','')) for i in dis]==[('cmp','r1,#1'),('beq','#0x637751dc')],'stock decode')
    patched=list(md.disasm(struct.pack('<I',0x9728f320),HOOK)); check(len(patched)==1 and patched[0].mnemonic=='b.w' and (patched[0].operands[0].imm&~1)==TV,'site branch decode')
    ti=list(md.disasm(t,TV)); branches=[i.operands[0].imm&~1 for i in ti if i.mnemonic=='b.w']; check(0x637751d0 in branches and 0x637751dc in branches,'replay branch decode')
    print(f'SMOD PASS: {len(raw)} B code={len(code)} B FNV={fnv:#010x} BSS=0 reloc-free build; trampoline={len(t)} B, slack={0x280-0x120-len(t):#x}')
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_LITTLE_ENDIAN)
    regs=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_LR]
    for a,n in [(0x64695000,0x2000),(0x641ee000,0x3000),(0x64653000,0x2000),(0x63775000,0x3000),(0x0ff00000,0x10000)]: u.mem_map(a,n,UC_PROT_ALL)
    u.mem_write(SCR,struct.pack('<8I',MAGIC,0,0,0,0,0,0,0)); u.mem_write(TV,t)
    u.mem_write(0x63775000,fw[0x63775000-BASE:0x63778000-BASE])
    for x in [0x641ef4f4,0x641ef500,0x641f082c,0x641f0830,0x641f0848,0x641f0888,0x64653a78,0x64653b18]: u.mem_write(x,bytes(4))
    stop=[None]
    def hook(uc,addr,size,data):
        if (addr&~1)==stop[0]: uc.emu_stop()
    u.hook_add(UC_HOOK_CODE,hook)
    p0=0x641ef4f4; p1=0x641ef500
    rows=[]
    for idx in range(13):
        ch=idx%4; status=[1,0x0f000001,0x123,0xffffffff][idx%4]
        u.mem_write(p0,struct.pack('<I',3 if idx<9 else 2)); u.mem_write(p1,struct.pack('<I',3))
        u.mem_write(0x64653a78,struct.pack('<I',0xabc000+idx)); u.mem_write(0x64653b18,struct.pack('<I',0x100+idx))
        u.mem_write(0x641f082c,struct.pack('<I',0x00020001)); u.mem_write(0x641f0830,struct.pack('<I',0x00040003))
        u.mem_write(0x641f0848,struct.pack('<H',5)); u.mem_write(0x641f0888,struct.pack('<H',7))
        sp=0x0ff08000; u.reg_write(UC_ARM_REG_SP,sp)
        initial={r:(0x11000000|idx*32|j) for j,r in enumerate(regs)}; initial[UC_ARM_REG_R0]=status; initial[UC_ARM_REG_R1]=ch; initial[UC_ARM_REG_LR]=0x0ff0f001
        for r,v in initial.items(): u.reg_write(r,v)
        dest=0x637751dc if ch==1 else 0x637751d0; stop[0]=dest
        u.emu_start(TV|1,0x637751ee,count=5000)
        check((u.reg_read(UC_ARM_REG_PC)&~1)==dest,f'core {ch} replay destination')
        for r,v in initial.items(): check(u.reg_read(r)==v,f'reg preservation {r}')
        check(u.reg_read(UC_ARM_REG_SP)==sp,f'SP changed at call {idx}')
        row=struct.unpack('<8I',u.mem_read(SCR+0x20+(idx%4)*32,32)) if idx<4 else None
        rows.append(row)
    head=struct.unpack('<8I',u.mem_read(SCR,32)); check(head==(MAGIC,13,4,3,0,3,4,13),f'header counters {head!r}')
    for i,row in enumerate(rows[:4]):
        check(row[0] == i, f'latch tuple {i} call_idx')
        check(row[1] == i%4, f'latch tuple {i} core_r1')
        check(row[2] == [1,0x0f000001,0x123,0xffffffff][i%4], f'latch tuple {i} dma_status_r0')
        check(row[3] == 0xabc000+i, f'latch tuple {i} state_64653a78')
        check(row[4] == 0x100+i, f'latch tuple {i} desc_cnt_64653b18')
        check(row[5] == 0x00010003, f'latch tuple {i} sel0_sel1_packed')
        check(row[6] == 0x00070005, f'latch tuple {i} changed_ring_words_packed')
        check(row[7] == 0x00030003, f'latch tuple {i} p0_p1_packed')
    check(struct.unpack('<8I',u.mem_read(SCR+0xa0,32))[0]==12,'ring wrap last tuple')
    print('Unicorn PASS: cores 0/1/2/3, error masks, full GPR/LR/SP preservation, p0 latch gate, 4-slot latch saturation and ring wrap; no DMA MMIO mapped')
    check_lifecycle(fw,code,on,off,t)
    print('WallB1AplDmaIsrTrace Unicorn selftest PASS')
    return 0
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--selftest',action='store_true'); ap.add_argument('--firmware',type=Path,default=FW); ap.add_argument('--module',type=Path,default=MOD); ap.add_argument('--trampoline',type=Path,default=TRAMP); a=ap.parse_args()
    FW=a.firmware; MOD=a.module; TRAMP=a.trampoline
    check(a.selftest,'--selftest required'); raise SystemExit(main())
