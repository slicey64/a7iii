/*
 * OpenGateProbe.mod — Sony A7 III (ILCE-7M3 FW 4.04) SMOD v2 Toggle Mod
 * ============================================================================
 * PURPOSE: Run-1 candidate for testing the FileFormat=6 / stream_type=5 route.
 * [Inferred] This build and its Unicorn tests do not establish an actual camera
 * recording result or prove that the live process maps libmpr.so.
 *
 * ON applies:
 *   Stage A (av-cam .rodata via /dev/mem, 12 words): align the six
 *     config_start_param_avc rows 37-42 at +0x20 and +0x60 to the matched
 *     st=4 values. The six create_ch rows remain stock 3840x2160.
 *   Stage B (libmpr.so .text, 4 words, IN-PROCESS mprotect+cacheflush):
 *     - 0x35ea60, 0x35e64c, and 0x35e328: FileFormat 5 -> 6 at all three
 *       MovieEncoderIf builder sites.
 *     - 0x85d630: GetCodecInfoForCodecDrv stream_type 4 -> 5.
 * OFF restores every touched byte to exact 4.04 stock.
 *
 * [Inferred] Run-1 deliberately leaves create_ch rows 37-42 at stock 3840x2160;
 * its Stage-A readout target is patched=12/18, stock=6. No encoded-output
 * prediction is claimed here; that remains for the operator's camera run.
 *
 * SAFETY (same contract as Pro422Bitrate.mod):
 *   - Verifies LIRO magic at PA 0x035c6000 before any av-cam access.
 *   - Reads guard byte G+0x3c (VA 0x6433ccac); refuses ON unless 0x00. NEVER writes
 *     it, nor the forbidden addresses 0x635d6106 / 0x63957d66 / 0x63957fe2.
 *   - [Inferred] Every Stage-A word is checked as stock or target before writing;
 *     writes are read back and a failure rolls back the Stage-A write set.
 *   - [Inferred] Stage B resolves all four file offsets through this process's
 *     r-x /proc/self/maps entries, prechecks all four words, and patches only
 *     this process. If libmpr is absent it returns +1 after Stage A without a
 *     Stage-B write; an incomplete mapping or Stage-B failure returns -9.
 *   - RAM only. Battery pull (~10-15 s) returns the camera to stock.
 *
 * VALIDATION STATUS:
 *   [Inferred] The 19-case Unicorn test covers the write-set, rollback, mapping,
 *   cacheflush, and idempotency paths. It uses synthetic maps and syscall stubs;
 *   live /proc topology, live mprotect behavior, and camera output remain unknown.
 *
 * [Proven-from-firmware] Stock words below match av-cam.bin (base VA 0x635c6000)
 * and libmpr.so; test_open_gate_probe_unicorn.py checks them against those files.
 */

#include <stdint.h>

/* ---- syscalls (ARM EABI, r7 = number) ------------------------------------ */
#define O_RDONLY     0
#define O_WRONLY     1
#define O_RDWR       2
#define O_CREAT      64
#define O_APPEND     1024

#define NR_read      3
#define NR_write     4
#define NR_open      5
#define NR_close     6
#define NR_getpid    20
#define NR_mprotect  125
#define NR_pread64   180
#define NR_pwrite64  181
#define NR_cacheflush 0xf0002u   /* __ARM_NR_cacheflush(start, end, 0) */

#define PROT_READ    1
#define PROT_WRITE   2
#define PROT_EXEC    4

#define PHYS_DELTA   0x60000000u
#define AVCAM_PHYS   0x035c6000u
#define G3C_PHYS     (0x6433ccacu - PHYS_DELTA)

/* ---- Stage A: 12 av-cam .rodata blocks (len 4 each, LE u32) --------------- */
#define N_BLOCKS     12

typedef struct {
    uint32_t va;
    uint8_t  stock[4];
    uint8_t  target[4];
} block_t;

static const uint8_t LIRO_HDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

static const block_t BLK[N_BLOCKS] = {
    /* config_start_param_avc rows 37-42 +0x20 : align to matched st=4 value       */
    /* rows 37,38 (30p): 0x08004650 -> 0x0800001e ; rows 39-42 (24p): 0x08003840 -> 0x08000018 */
    { 0x63e34ee8u, {0x50,0x46,0x00,0x08}, {0x1e,0x00,0x00,0x08} },
    { 0x63e34f4cu, {0x50,0x46,0x00,0x08}, {0x1e,0x00,0x00,0x08} },
    { 0x63e34fb0u, {0x40,0x38,0x00,0x08}, {0x18,0x00,0x00,0x08} },
    { 0x63e35014u, {0x40,0x38,0x00,0x08}, {0x18,0x00,0x00,0x08} },
    { 0x63e35078u, {0x40,0x38,0x00,0x08}, {0x18,0x00,0x00,0x08} },
    { 0x63e350dcu, {0x40,0x38,0x00,0x08}, {0x18,0x00,0x00,0x08} },

    /* config_start_param_avc rows 37-42 +0x60 : 0x00000008 -> 0x00000000 (table idx 8->0) */
    { 0x63e34f28u, {0x08,0x00,0x00,0x00}, {0x00,0x00,0x00,0x00} },
    { 0x63e34f8cu, {0x08,0x00,0x00,0x00}, {0x00,0x00,0x00,0x00} },
    { 0x63e34ff0u, {0x08,0x00,0x00,0x00}, {0x00,0x00,0x00,0x00} },
    { 0x63e35054u, {0x08,0x00,0x00,0x00}, {0x00,0x00,0x00,0x00} },
    { 0x63e350b8u, {0x08,0x00,0x00,0x00}, {0x00,0x00,0x00,0x00} },
    { 0x63e3511cu, {0x08,0x00,0x00,0x00}, {0x00,0x00,0x00,0x00} },
};

/* ---- Stage B: libmpr.so .text (file offsets resolved through /proc/maps) --- */
#define LIBMPR_NAME   "libmpr.so"
#define N_LIBMPR     4

typedef struct {
    uint32_t off;
    uint8_t stock[4];
    uint8_t target[4];
} libmpr_site_t;

static const libmpr_site_t LIBMPR[N_LIBMPR] = {
    /* MovieEncoderIf builder 0x35ea08 (FileFormat 0x3002). */
    { 0x35ea60u, {0x5b,0x46,0x07,0xf1}, {0x06,0x23,0x07,0xf1} },
    /* MovieEncoderIf builder 0x35e5ec (FileFormat 0x3005). */
    { 0x35e64cu, {0x04,0x93,0x5b,0x46}, {0x04,0x93,0x06,0x23} },
    /* MovieEncoderIf builder 0x35e2c8 (FileFormat 0x3007). */
    { 0x35e328u, {0x04,0x93,0x5b,0x46}, {0x04,0x93,0x06,0x23} },
    /* MprLibCore::PreProc at 0x85d632 (stream_type 4 -> 5). */
    { 0x85d630u, {0x0b,0x60,0x1b,0x3b}, {0x0b,0x60,0x1a,0x3b} },
};

/* ---- raw syscall shims ---------------------------------------------------- */
static inline long sc3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}
static inline long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0" : "+r"(r0)
                     : "r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5),"r"(r7) : "memory");
    return r0;
}
static int  sys_open(const char *p, int fl, int m){ return (int)sc3(NR_open,(long)p,fl,m); }
static void sys_close(int fd){ sc3(NR_close,fd,0,0); }

static int pread_all(int fd, uint32_t phys, uint8_t *buf, uint32_t n)
{
    uint32_t got=0;
    while (got<n){ int r=(int)sc6(NR_pread64,fd,(long)(buf+got),(long)(n-got),0,(long)(phys+got),0);
                   if (r<=0) return -1; got+=(uint32_t)r; }
    return 0;
}
static int pwrite_all(int fd, uint32_t phys, const uint8_t *buf, uint32_t n)
{
    uint32_t put=0;
    while (put<n){ int r=(int)sc6(NR_pwrite64,fd,(long)(buf+put),(long)(n-put),0,(long)(phys+put),0);
                   if (r<=0) return -1; put+=(uint32_t)r; }
    return 0;
}
static int mem_eq(const uint8_t *a, const uint8_t *b, uint32_t n)
{ for (uint32_t i=0;i<n;i++) if (a[i]!=b[i]) return 0; return 1; }

static void log_line(const char *tag, uint32_t val)
{
    char buf[80]; int p=0;
    while (tag[p] && p<60){ buf[p]=tag[p]; p++; }
    buf[p++]=' ';
    for (int sh=28; sh>=0; sh-=4){ uint32_t d=(val>>sh)&0xfu;
        buf[p++]=(char)(d<10?('0'+d):('a'+d-10)); }
    buf[p++]='\n';
    int fd=sys_open("/tmp_bt/mods/open_gate_probe.log", O_WRONLY|O_CREAT|O_APPEND, 0644);
    if (fd>=0){ sc3(NR_write,fd,(long)buf,p); sys_close(fd); }
}

/* ---- streaming /proc/self/maps parse for all libmpr r-x mappings ---------- */
/* No static scratch (SMOD v2 forbids .bss/.data): all parse state is on stack. */
static int is_hex(char c)
{ return (c>='0'&&c<='9') || (c>='a'&&c<='f') || (c>='A'&&c<='F'); }

static uint32_t hex_value(char c)
{ if (c>='0'&&c<='9') return (uint32_t)(c-'0');
  if (c>='a'&&c<='f') return (uint32_t)(c-'a'+10);
  return (uint32_t)(c-'A'+10); }

static int parse_hex(const char *s, int len, int *pos, char stop, uint32_t *out)
{
    uint32_t v=0; int n=0, k=*pos;
    while (k<len && s[k]==' ') k++;
    while (k<len && is_hex(s[k])) {
        if (n==8) return 0;
        v=(v<<4)|hex_value(s[k]); k++; n++;
    }
    if (!n || (stop && (k>=len || s[k]!=stop))) return 0;
    if (stop) k++;
    *pos=k; *out=v; return 1;
}

/* Parse one maps line; return 0 for another file, 1 for libmpr, -1 malformed. */
static int maps_line(const char *line, int len, int has_libmpr,
                     uint32_t *start, uint32_t *end, uint32_t *pgoff, int *is_rx)
{
    if (!has_libmpr) return 0;
    int k=0, perms=0; uint32_t st=0, en=0, pg=0;
    if (!parse_hex(line,len,&k,'-',&st) || !parse_hex(line,len,&k,' ',&en)) return -1;
    while (k<len && line[k]==' ') k++;
    int ps=k;
    while (k<len && line[k]!=' ') k++;
    if (k-ps<3 || k>=len) return -1;
    perms=(line[ps]=='r' && line[ps+1]=='-' && line[ps+2]=='x');
    if (!parse_hex(line,len,&k,0,&pg) || en<=st) return -1;
    *start=st; *end=en; *pgoff=pg; *is_rx=perms;
    return 1;
}

/* Return 0 if absent, 1 if every requested file offset resolved, -1 on maps I/O,
 * and -2 if libmpr is mapped but the RX segments do not cover every site. */
static int find_libmpr_self(uint32_t *vaddr)
{
    int fd=sys_open("/proc/self/maps",O_RDONLY,0);
    if (fd<0) return -1;
    char chunk[256], line[256];
    int ll=0, overlong=0, saw_libmpr=0, saw_rx=0, bad=0, read_err=0;
    int name_seen=0, name_match=0;
    uint32_t found_mask=0;
    for (;;) {
        int r=(int)sc3(NR_read,fd,(long)chunk,(long)(int)sizeof(chunk));
        if (r<0) { read_err=1; break; }
        if (r==0) break;
        for (int i=0;i<r;i++) {
            char c=chunk[i];
            if (c=='\n') {
                if (name_seen && ll) {
                    uint32_t st=0,en=0,pg=0; int rx=0;
                    int mr=maps_line(line,ll,1,&st,&en,&pg,&rx);
                    if (mr<0) bad=1;
                    else if (mr>0) {
                        saw_libmpr=1;
                        if (rx) {
                            saw_rx=1;
                            for (int j=0;j<N_LIBMPR;j++) {
                                uint32_t off=LIBMPR[j].off;
                                if (off<pg || en-st<4) continue;
                                uint32_t delta=off-pg, span=en-st;
                                if (delta>span || 4u>span-delta) continue;
                                uint32_t va=st+delta;
                                if (va<st || va>0xffffffffu-4u || va+4u>en) continue;
                                uint32_t bit=1u<<j;
                                if ((found_mask&bit) && vaddr[j]!=va) { bad=1; continue; }
                                vaddr[j]=va; found_mask|=bit;
                            }
                        }
                    }
                }
                ll=0; overlong=0; name_seen=0; name_match=0;
            } else {
                if (!name_seen) {
                    if (c==LIBMPR_NAME[name_match]) {
                        name_match++;
                        if (LIBMPR_NAME[name_match]=='\0') { name_seen=1; name_match=0; }
                    } else name_match=(c==LIBMPR_NAME[0])?1:0;
                }
                if (!overlong) {
                    if (ll<(int)sizeof(line)) line[ll++]=c;
                    else overlong=1;
                }
            }
        }
    }
    sys_close(fd);
    if (read_err) return -1;
    if (bad) return -2;
    if (!saw_libmpr) return 0;
    if (!saw_rx || found_mask!=((1u<<N_LIBMPR)-1u)) return -2;
    return 1;
}

static int libmpr_restore(uint32_t vaddr, const uint8_t *old)
{
    uint32_t page=vaddr&~0xfffu;
    volatile uint8_t *p=(volatile uint8_t *)vaddr;
    int ok=1;
    if (sc3(NR_mprotect,(long)page,0x1000,PROT_READ|PROT_WRITE|PROT_EXEC)<0) {
        log_line("libmpr_rollback_mprotect_err",vaddr); return -1;
    }
    for (int i=0;i<4;i++) p[i]=old[i];
    if (sc3(NR_cacheflush,(long)vaddr,(long)(vaddr+4),0)<0) {
        log_line("libmpr_rollback_cacheflush_err",vaddr); ok=0;
    }
    if (sc3(NR_mprotect,(long)page,0x1000,PROT_READ|PROT_EXEC)<0) {
        log_line("libmpr_rollback_rx_err",vaddr); ok=0;
    }
    if (!mem_eq((const uint8_t *)p,old,4)) {
        log_line("libmpr_rollback_readback_fail",vaddr); ok=0;
    }
    return ok?0:-1;
}

static int libmpr_apply(uint32_t *vaddr, int on)
{
    uint8_t prev[N_LIBMPR][4];
    uint8_t need[N_LIBMPR];
    uint32_t pre_mask=0, changed_mask=0;

    /* Precheck every site before the first mprotect or code write. */
    for (int i=0;i<N_LIBMPR;i++) {
        volatile const uint8_t *p=(volatile const uint8_t *)vaddr[i];
        for (int j=0;j<4;j++) prev[i][j]=p[j];
        int is_stock=mem_eq(prev[i],LIBMPR[i].stock,4);
        int is_target=mem_eq(prev[i],LIBMPR[i].target,4);
        if (!is_stock && !is_target) {
            log_line("libmpr_unexpected",vaddr[i]); return -1;
        }
        if (is_target) pre_mask|=1u<<i;
        need[i]=(uint8_t)(on ? !is_target : !is_stock);
    }
    log_line(on?"og_pre_libmpr_on":"og_pre_libmpr_off",pre_mask);

    for (int i=0;i<N_LIBMPR;i++) {
        if (!need[i]) continue;
        const uint8_t *want=on?LIBMPR[i].target:LIBMPR[i].stock;
        uint32_t page=vaddr[i]&~0xfffu;
        volatile uint8_t *p=(volatile uint8_t *)vaddr[i];
        if (sc3(NR_mprotect,(long)page,0x1000,PROT_READ|PROT_WRITE|PROT_EXEC)<0) {
            log_line("libmpr_mprotect_err",vaddr[i]); goto fail;
        }
        for (int j=0;j<4;j++) p[j]=want[j];
        changed_mask|=1u<<i;
        if (sc3(NR_cacheflush,(long)vaddr[i],(long)(vaddr[i]+4),0)<0) {
            log_line("libmpr_cacheflush_err",vaddr[i]); goto fail;
        }
        if (sc3(NR_mprotect,(long)page,0x1000,PROT_READ|PROT_EXEC)<0) {
            log_line("libmpr_rx_err",vaddr[i]); goto fail;
        }
        if (!mem_eq((const uint8_t *)p,want,4)) {
            log_line("libmpr_readback_fail",vaddr[i]); goto fail;
        }
    }
    log_line(on?"og_libmpr_on":"og_libmpr_off",changed_mask);
    return 0;

fail:
    for (int i=N_LIBMPR-1;i>=0;i--)
        if (changed_mask&(1u<<i)) (void)libmpr_restore(vaddr[i],prev[i]);
    log_line("libmpr_rollback",changed_mask);
    return -1;
}

static int rollback_avcam(int fd, const uint8_t prev[N_BLOCKS][4],
                         const uint8_t need[N_BLOCKS], int last)
{
    int failed=0;
    for (int i=0;i<=last;i++) {
        if (!need[i]) continue;
        uint32_t pa=BLK[i].va-PHYS_DELTA;
        uint8_t rb[4];
        int wr=pwrite_all(fd,pa,prev[i],4);
        int rd=pread_all(fd,pa,rb,4);
        if (wr<0 || rd<0 || !mem_eq(rb,prev[i],4)) {
            log_line("avcam_rollback_fail",BLK[i].va);
            failed=1;
        }
    }
    return failed?-1:0;
}

/* ---- SMOD v2 lifecycle entry: on!=0 apply, on==0 restore ------------------ */
__attribute__((visibility("default")))
int open_gate_life(void *bss, int on)
{
    (void)bss;
    int fd = sys_open("/dev/mem", O_RDWR, 0);
    if (fd < 0) { log_line("open_err", (uint32_t)(-fd)); return -1; }

    uint8_t hdr[16];
    if (pread_all(fd, AVCAM_PHYS, hdr, 16) < 0 || !mem_eq(hdr, LIRO_HDR, 16))
        { log_line("liro_bad", 0); sys_close(fd); return -2; }

    uint8_t g3c = 0xff;
    if (pread_all(fd, G3C_PHYS, &g3c, 1) < 0) { log_line("g3c_read_err",0); sys_close(fd); return -3; }
    if (on && g3c != 0x00) { log_line("g3c_nonzero", g3c); sys_close(fd); return -4; }

    /* inspect all av-cam blocks (must be stock or target) before writing */
    uint8_t prev[N_BLOCKS][4]; uint8_t need[N_BLOCKS]; uint32_t pre_mask = 0;
    for (int i=0;i<N_BLOCKS;i++){
        uint32_t pa = BLK[i].va - PHYS_DELTA;
        if (pread_all(fd, pa, prev[i], 4) < 0) { log_line("pread_err",(uint32_t)i); sys_close(fd); return -5; }
        int is_stock  = mem_eq(prev[i], BLK[i].stock, 4);
        int is_target = mem_eq(prev[i], BLK[i].target, 4);
        if (!is_stock && !is_target) { log_line("unexpected_blk", BLK[i].va); sys_close(fd); return -6; }
        if (is_target) pre_mask |= 1u << i;
        need[i] = on ? (is_target?0:1) : (is_stock?0:1);
    }
    log_line(on ? "og_pre_on" : "og_pre_off", pre_mask);

    /* apply av-cam writes with full rollback */
    int fail_idx = -1, written = 0;
    for (int i=0;i<N_BLOCKS;i++){
        if (!need[i]) continue;
        uint32_t pa = BLK[i].va - PHYS_DELTA;
        const uint8_t *want = on ? BLK[i].target : BLK[i].stock;
        uint8_t rb[4];
        if (pwrite_all(fd,pa,want,4)<0 || pread_all(fd,pa,rb,4)<0 || !mem_eq(rb,want,4)) { fail_idx=i; break; }
        written++;
    }
    if (fail_idx >= 0) {
        (void)rollback_avcam(fd,prev,need,fail_idx);
        log_line("write_fail_rb",(uint32_t)fail_idx); sys_close(fd); return -7;
    }

    uint8_t g3c_after=0xff;
    if (pread_all(fd, G3C_PHYS, &g3c_after,1)<0 || (on && g3c_after!=0x00))
        {
            (void)rollback_avcam(fd,prev,need,N_BLOCKS-1);
            log_line("g3c_after_bad",g3c_after); sys_close(fd); return -8;
        }
    log_line(on ? "og_avcam_on" : "og_avcam_off", (uint32_t)written);
    sys_close(fd);

    /* Stage B: libmpr .text, in-process only ------------------------------- */
    uint32_t vaddr[N_LIBMPR];
    int mr=find_libmpr_self(vaddr);
    if (mr==0) {
        /* Not mapped here: report the process and leave Stage B untouched. */
        log_line("libmpr_not_in_self", (uint32_t)sc3(NR_getpid,0,0,0));
        return 1;   /* av-cam applied; libmpr deferred — SAFE sentinel */
    }
    if (mr<0) { log_line("libmpr_maps_bad",(uint32_t)(-mr)); return -9; }
    if (libmpr_apply(vaddr,on)<0) { log_line("libmpr_fail",0); return -9; }
    return 0;
}
