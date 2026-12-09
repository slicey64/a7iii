/*
 * OpenGateProbe.mod — Sony A7 III (ILCE-7M3 FW 4.04) SMOD v2 Toggle Mod
 * ============================================================================
 * PURPOSE (Reply 16 §5 "Section-5 probe"): the cheapest decisive on-silicon test
 * of the Option-1 open-gate route. It does NOT yet record open-gate; it answers
 * one question: does flipping XAVC-S FileFormat 5->6 (stream_type 4->5) route 4K
 * recording into av-cam Branch 1 (table-driven geometry) AND still mux to MP4?
 *
 * ON applies:
 *   Stage A (av-cam .rodata via /dev/mem, 18 words, Pro422-identical mechanism):
 *     - create_ch rows 37-42 +0x18: 0x08700f00 -> 0x08700cc0  (width 3840->3264,
 *       height 2160 kept) so Branch-1 output geometry is visibly non-stock.
 *     - config_start_param_avc rows 37-42 +0x20 and +0x60 aligned to the matched
 *       st=4 values, so ONLY geometry changes (no MXF GOP/flag false-negative).
 *   Stage B (libmpr.so .text, 1 word, IN-PROCESS mprotect+cacheflush):
 *     - 0x85d630 word 0x3b1b600b -> 0x3b1a600b  (GetCodecInfoForCodecDrv:
 *       subs r3,#0x1b -> #0x1a; XAVC-S FileFormat 5 -> 6 -> stream_type 5).
 * OFF restores every touched byte to exact 4.04 stock.
 *
 * EXPECTED RESULT after ON, recording Full-Frame 4K24p XAVC-S:
 *   - clean or sheared 3264x2160 MP4  -> Branch 1 live, st=5 muxes -> go Tier-1A.
 *   - broken / MXF / timing reject     -> Option 1 out -> pivot to Option 2 (Route F).
 *
 * SAFETY (same contract as Pro422Bitrate.mod):
 *   - Verifies LIRO magic at PA 0x035c6000 before any av-cam access.
 *   - Reads guard byte G+0x3c (VA 0x6433ccac); refuses ON unless 0x00. NEVER writes
 *     it, nor the forbidden addresses 0x635d6106 / 0x63957d66 / 0x63957fe2.
 *   - Every av-cam block must hold exact stock (or target) before writing; every
 *     write is read back; any failure rolls back ALL av-cam writes.
 *   - Stage B is IN-PROCESS only in v1: it patches libmpr.so's .text only if THIS
 *     process maps it (COW copy in the recording process = exactly what we want).
 *     If libmpr is not mapped here it writes NOTHING and logs the owning PID, so we
 *     learn the process topology safely before adding a cross-process path (v2).
 *   - RAM only. Battery pull (~10-15 s) returns the camera to stock.
 *
 * !!! VALIDATION GATE — DO NOT RUN ON CAMERA UNTIL: !!!
 *   1. /proc topology confirmed (which PID maps libmpr.so; is it the record process).
 *   2. A unicorn/QEMU selftest (mirror of test_pro_422_bitrate_unicorn.py) passes:
 *      stock-match, exact write-set, idempotent ON/OFF, byte-identical OFF restore,
 *      every refusal path, partial-write rollback.
 *   3. Stage B reviewed (codex) — mprotect/cacheflush and the maps parse especially.
 *
 * Byte values below were verified against av-cam.bin (BASE VA 0x635c6000) and
 * libmpr.so this session (FINDINGS Waves 72/73, Replies 15/16).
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

/* ---- Stage A: 18 av-cam .rodata blocks (len 4 each, LE u32) --------------- */
#define N_BLOCKS     18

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
    /* create_ch rows 37-42 +0x18 : 0x08700f00 -> 0x08700cc0 (W 3840->3264, H 2160) */
    { 0x63e38fb8u, {0x00,0x0f,0x70,0x08}, {0xc0,0x0c,0x70,0x08} },
    { 0x63e38fe0u, {0x00,0x0f,0x70,0x08}, {0xc0,0x0c,0x70,0x08} },
    { 0x63e39008u, {0x00,0x0f,0x70,0x08}, {0xc0,0x0c,0x70,0x08} },
    { 0x63e39030u, {0x00,0x0f,0x70,0x08}, {0xc0,0x0c,0x70,0x08} },
    { 0x63e39058u, {0x00,0x0f,0x70,0x08}, {0xc0,0x0c,0x70,0x08} },
    { 0x63e39080u, {0x00,0x0f,0x70,0x08}, {0xc0,0x0c,0x70,0x08} },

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

/* ---- Stage B: libmpr.so .text (file offset == VA; load-base relative) ------ */
#define LIBMPR_NAME   "libmpr.so"
#define LIBMPR_OFF    0x85d630u                 /* file offset of the 4-byte word  */
static const uint8_t LIBMPR_STOCK[4]  = {0x0b,0x60,0x1b,0x3b};  /* 0x3b1b600b */
static const uint8_t LIBMPR_TARGET[4] = {0x0b,0x60,0x1a,0x3b};  /* 0x3b1a600b */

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

/* ---- streaming /proc/self/maps parse: find libmpr.so r-xp mapping --------- */
/* No static scratch (SMOD v2 forbids .bss/.data): scan with stack locals only. */
static uint32_t hex32(const char *s)   /* parse up to 8 hex digits, stop at non-hex */
{ uint32_t v=0; for (int i=0;i<8;i++){ char c=s[i]; uint32_t d;
    if (c>='0'&&c<='9') d=(uint32_t)(c-'0');
    else if (c>='a'&&c<='f') d=(uint32_t)(c-'a'+10);
    else if (c>='A'&&c<='F') d=(uint32_t)(c-'A'+10); else break; v=(v<<4)|d; } return v; }

static int str_in(const char *hay, int hlen, const char *needle)
{ int nl=0; while (needle[nl]) nl++;
  for (int j=0;j+nl<=hlen;j++){ int k=0; while (k<nl && hay[j+k]==needle[k]) k++;
      if (k==nl) return 1; } return 0; }

/* one maps line: "start-end perms pgoff dev inode path"; if libmpr r-x, set *vaddr */
static int maps_line(const char *line, int len, uint32_t *vaddr)
{
    if (!str_in(line, len, "r-x") || !str_in(line, len, LIBMPR_NAME)) return 0;
    uint32_t start = hex32(line);
    int sp=0, k=0;
    while (k<len && sp<2){ if (line[k]==' ') sp++; k++; }  /* k -> pgoff field (field 2) */
    uint32_t pgoff = hex32(&line[k]);
    *vaddr = start + (LIBMPR_OFF - pgoff);
    return 1;
}

static int find_libmpr_self(uint32_t *vaddr)
{
    int fd = sys_open("/proc/self/maps", O_RDONLY, 0);
    if (fd < 0) return 0;
    char chunk[256];
    char line[256];
    int ll = 0, found = 0;
    for (;;){
        int r = (int)sc3(NR_read, fd, (long)chunk, (long)(int)sizeof(chunk));
        if (r <= 0) break;
        for (int i=0;i<r;i++){
            char c = chunk[i];
            if (c == '\n'){
                if (ll && maps_line(line, ll, vaddr)) { found=1; break; }
                ll = 0;
            } else if (ll < (int)sizeof(line)) {
                line[ll++] = c;
            }
            /* overlong line: stop appending, resume at next newline (start/pgoff are early) */
        }
        if (found) break;
    }
    sys_close(fd);
    return found;
}

/* patch (or restore) the 4 bytes at *vaddr in THIS process. want=target|stock.  */
static int libmpr_inproc(uint32_t vaddr, const uint8_t *want, const uint8_t *expect)
{
    uint32_t page = vaddr & ~0xfffu;
    volatile uint8_t *p = (volatile uint8_t *)vaddr;
    if (mem_eq((const uint8_t *)p, want, 4)) return 0;   /* already in desired state: idempotent */
    if (!mem_eq((const uint8_t *)p, expect, 4)) { log_line("libmpr_unexpected", vaddr); return -1; }
    if (sc3(NR_mprotect, (long)page, 0x1000, PROT_READ|PROT_WRITE|PROT_EXEC) < 0)
        { log_line("libmpr_mprotect_err", vaddr); return -2; }
    for (int i=0;i<4;i++) p[i]=want[i];
    sc3(NR_cacheflush, (long)vaddr, (long)(vaddr+4), 0);
    (void)sc3(NR_mprotect, (long)page, 0x1000, PROT_READ|PROT_EXEC);
    if (!mem_eq((const uint8_t *)p, want, 4)) { log_line("libmpr_readback_fail", vaddr); return -3; }
    return 0;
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
        for (int j=0;j<=fail_idx;j++){ if (!need[j]) continue;
            pwrite_all(fd, BLK[j].va - PHYS_DELTA, prev[j], 4); }
        log_line("write_fail_rb",(uint32_t)fail_idx); sys_close(fd); return -7;
    }

    uint8_t g3c_after=0xff;
    if (pread_all(fd, G3C_PHYS, &g3c_after,1)<0 || (on && g3c_after!=0x00))
        { log_line("g3c_after_bad",g3c_after); sys_close(fd); return -8; }
    log_line(on ? "og_avcam_on" : "og_avcam_off", (uint32_t)written);
    sys_close(fd);

    /* Stage B: libmpr .text, in-process only in v1 ------------------------- */
    uint32_t vaddr = 0;
    if (!find_libmpr_self(&vaddr)) {
        /* not mapped here: report owning PID(s) for v2, patch nothing */
        log_line("libmpr_not_in_self", (uint32_t)sc3(NR_getpid,0,0,0));
        return 1;   /* av-cam applied; libmpr deferred — SAFE sentinel */
    }
    const uint8_t *want   = on ? LIBMPR_TARGET : LIBMPR_STOCK;
    const uint8_t *expect = on ? LIBMPR_STOCK  : LIBMPR_TARGET;
    int br = libmpr_inproc(vaddr, want, expect);
    if (br < 0) { log_line("libmpr_fail", (uint32_t)(-br)); return -9; }
    log_line(on ? "og_libmpr_on" : "og_libmpr_off", vaddr);
    return 0;
}
