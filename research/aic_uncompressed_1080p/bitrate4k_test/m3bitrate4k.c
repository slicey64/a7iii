/*
 * m3bitrate4k.c: RAM-only 4K 100M -> 200 Mbps (config_start_param_avc bitrate words)
 *               + 1080p 50M avc422 encoder profile test for ILCE-7M3 4.04.
 *
 * MODE_APPLY=1 -> apply patches in RAM via /dev/mem
 * MODE_APPLY=0 -> putback (restore stock 4.04 bytes in RAM)
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;

#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR   2
#define O_CREAT  64
#define O_EXCL   128
#define EEXIST   17

#define NR_read     3
#define NR_write    4
#define NR_open     5
#define NR_close    6
#define NR_fsync    118
#define NR_pread64  180
#define NR_pwrite64 181
#define NR_getpid   20
#define NR_geteuid32 201

#define PHYS_DELTA  0x60000000u
#define AVCAM_PHYS  0x035c6000u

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
    __asm__ volatile("svc #0"
                     : "+r"(r0)
                     : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
                     : "memory");
    return r0;
}

static int sys_open(const char *p, int flags, int mode)
{
    return (int)sc3(NR_open, (long)p, flags, mode);
}

static void sys_close(int fd)
{
    sc3(NR_close, fd, 0, 0);
}

static int sys_pread64(int fd, void *buf, u32 n, u64 off)
{
    u32 lo = (u32)(off & 0xffffffffu);
    u32 hi = (u32)(off >> 32);
    return (int)sc6(NR_pread64, fd, (long)buf, (long)n, 0, (long)lo, (long)hi);
}

static int sys_pwrite64(int fd, const void *buf, u32 n, u64 off)
{
    u32 lo = (u32)(off & 0xffffffffu);
    u32 hi = (u32)(off >> 32);
    return (int)sc6(NR_pwrite64, fd, (long)buf, (long)n, 0, (long)lo, (long)hi);
}

static int out_fd = -1;
static char obuf[4096];
static u32 olen = 0;
static u32 out_total = 0;

static void flush(void)
{
    if (out_fd >= 0 && olen > 0) {
        sc3(NR_write, out_fd, (long)obuf, (long)olen);
        out_total += olen;
        olen = 0;
    }
}

static void pc(char c)
{
    if (olen >= sizeof(obuf)) flush();
    obuf[olen++] = c;
}

static void ps(const char *s)
{
    while (*s) pc(*s++);
}

static void nl(void) { pc('\n'); }

static void px(u32 v)
{
    static const char h[] = "0123456789abcdef";
    ps("0x");
    for (int i = 28; i >= 0; i -= 4) pc(h[(v >> i) & 0xfu]);
}

static void pbytes(const u8 *b, u32 n)
{
    static const char h[] = "0123456789abcdef";
    for (u32 i = 0; i < n; i++) {
        pc(h[b[i] >> 4]);
        pc(h[b[i] & 0xfu]);
    }
}

static int mem_eq(const u8 *a, const u8 *b, u32 n)
{
    for (u32 i = 0; i < n; i++) {
        if (a[i] != b[i]) return 0;
    }
    return 1;
}

static int mem_fd = -1;

static int pread_all(u32 phys, u8 *buf, u32 n)
{
    u32 got = 0;
    while (got < n) {
        int r = sys_pread64(mem_fd, buf + got, n - got, (u64)phys + got);
        if (r <= 0) return -1;
        got += (u32)r;
    }
    return 0;
}

static int pwrite_all(u32 phys, const u8 *buf, u32 n)
{
    u32 put = 0;
    while (put < n) {
        int r = sys_pwrite64(mem_fd, buf + put, n - put, (u64)phys + put);
        if (r <= 0) return -1;
        put += (u32)r;
    }
    return 0;
}

struct block {
    const char *name;
    u32 va;
    u32 len;
    const u8 *stock;
    const u8 *target;
};

static const u8 LIROHDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

/* config_start_param_avc 4K 100M rows -> 200 Mbps (peak 200.0, target 194.0, CPB 208.0; L5.1-safe).
 * Stock words are Sony's 4K 100M (tgt_v 0x172068, peak_v 0x2fae, cpb_v 0x31974; scales 0/7/5 unchanged).
 * Target words ported verbatim from ivica00/bionz-x-research mods/bitrate_boost 200M tier. */
static const u8 TGT_STOCK[4]  = { 0x68, 0x20, 0x17, 0x00 }; /* 0x00172068  -> 97.0 Mbps */
static const u8 TGT_200[4]    = { 0xd1, 0x40, 0x2e, 0x00 }; /* 0x002E40D1  -> 194.0 Mbps */
static const u8 PEAK_STOCK[4] = { 0xae, 0x2f, 0x00, 0x00 }; /* 0x00002fae  -> 100.0 Mbps */
static const u8 PEAK_200[4]   = { 0x5d, 0x5f, 0x00, 0x00 }; /* 0x00005F5D  -> 200.0 Mbps */
static const u8 CPB_STOCK[4]  = { 0x74, 0x19, 0x03, 0x00 }; /* 0x00031974  -> 104.0 Mbit */
static const u8 CPB_200[4]    = { 0xe9, 0x32, 0x06, 0x00 }; /* 0x000632E9  -> 208.0 Mbit */

#define N_BLOCKS 18
static const struct block BLK[N_BLOCKS] = {
    {"r0_2997_tgt",  0x63e3408cu, 4, TGT_STOCK,  TGT_200},
    {"r0_2997_peak", 0x63e34094u, 4, PEAK_STOCK, PEAK_200},
    {"r0_2997_cpb",  0x63e3409cu, 4, CPB_STOCK,  CPB_200},
    {"r0_25_tgt",  0x63e340f0u, 4, TGT_STOCK,  TGT_200},
    {"r0_25_peak", 0x63e340f8u, 4, PEAK_STOCK, PEAK_200},
    {"r0_25_cpb",  0x63e34100u, 4, CPB_STOCK,  CPB_200},
    {"r0_2398_tgt",  0x63e3421cu, 4, TGT_STOCK,  TGT_200},
    {"r0_2398_peak", 0x63e34224u, 4, PEAK_STOCK, PEAK_200},
    {"r0_2398_cpb",  0x63e3422cu, 4, CPB_STOCK,  CPB_200},
    {"r1_2997_tgt",  0x63e34f00u, 4, TGT_STOCK,  TGT_200},
    {"r1_2997_peak", 0x63e34f08u, 4, PEAK_STOCK, PEAK_200},
    {"r1_2997_cpb",  0x63e34f10u, 4, CPB_STOCK,  CPB_200},
    {"r1_25_tgt",  0x63e34fc8u, 4, TGT_STOCK,  TGT_200},
    {"r1_25_peak", 0x63e34fd0u, 4, PEAK_STOCK, PEAK_200},
    {"r1_25_cpb",  0x63e34fd8u, 4, CPB_STOCK,  CPB_200},
    {"r1_2398_tgt",  0x63e35090u, 4, TGT_STOCK,  TGT_200},
    {"r1_2398_peak", 0x63e35098u, 4, PEAK_STOCK, PEAK_200},
    {"r1_2398_cpb",  0x63e350a0u, 4, CPB_STOCK,  CPB_200},
};

enum { ST_UNREAD = 0, ST_STOCK = 1, ST_TARGET = 2, ST_OTHER = 3 };

static void read_blocks(int st[N_BLOCKS], u8 cur[N_BLOCKS][8])
{
    for (int i = 0; i < N_BLOCKS; i++) {
        if (pread_all(BLK[i].va - PHYS_DELTA, cur[i], BLK[i].len) < 0) {
            st[i] = ST_UNREAD;
        } else if (mem_eq(cur[i], BLK[i].stock, BLK[i].len)) {
            st[i] = ST_STOCK;
        } else if (mem_eq(cur[i], BLK[i].target, BLK[i].len)) {
            st[i] = ST_TARGET;
        } else {
            st[i] = ST_OTHER;
        }
        ps("  "); ps(BLK[i].name); ps(" @ "); px(BLK[i].va); ps(" = ");
        if (st[i] == ST_UNREAD) ps("UNREAD");
        else {
            pbytes(cur[i], BLK[i].len);
            if (st[i] == ST_STOCK) ps(" (STOCK)");
            else if (st[i] == ST_TARGET) ps(" (TARGET)");
            else ps(" (OTHER)");
        }
        nl();
    }
}

__attribute__((constructor, used)) static void m3bitrate4k_main(void)
{
    static const char *const paths[2] = {
        "/tmp_network/m3og_result.txt",
        "/tmp/jiritsu/m3og_result.txt"
    };
    for (int i = 0; i < 2 && out_fd < 0; i++) {
        int fd = sys_open(paths[i], O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd == -EEXIST) return;
        if (fd >= 0) out_fd = fd;
    }
    if (out_fd < 0) return;

    ps("m3bitrate4k level ");
#if MODE_APPLY
    ps("apply");
#else
    ps("putback");
#endif
    ps(" for ILCE-7M3 4.04\n");
    ps("euid "); px((u32)sc3(NR_geteuid32, 0, 0, 0));
    ps(" pid "); px((u32)sc3(NR_getpid, 0, 0, 0)); nl();

    mem_fd = sys_open("/dev/mem", O_RDWR, 0);
    if (mem_fd < 0) {
        ps("!! /dev/mem open failed "); px((u32)mem_fd); nl();
        ps("Outcome: NOT DONE (no /dev/mem)\n");
        goto done;
    }

    u8 hdr[16];
    if (pread_all(AVCAM_PHYS, hdr, 16) < 0 || !mem_eq(hdr, LIROHDR, 16)) {
        ps("!! LIRO header mismatch\n");
        ps("Outcome: NOT DONE (firmware identity mismatch)\n");
        goto close_mem;
    }
    ps("LIRO header matches ILCE-7M3 4.04\n");

    int st[N_BLOCKS];
    u8 cur[N_BLOCKS][8];
    ps("before:\n");
    read_blocks(st, cur);

    for (int i = 0; i < N_BLOCKS; i++) {
        if (st[i] != ST_STOCK && st[i] != ST_TARGET) {
            ps("Outcome: NOT DONE (unexpected bytes in ");
            ps(BLK[i].name);
            ps(")\n");
            goto close_mem;
        }
    }

    int written[N_BLOCKS];
    for (int i = 0; i < N_BLOCKS; i++) written[i] = 0;

    int fail = 0;
    for (int i = 0; i < N_BLOCKS; i++) {
#if MODE_APPLY
        if (st[i] == ST_STOCK) {
            written[i] = 1;
            if (pwrite_all(BLK[i].va - PHYS_DELTA, BLK[i].target, BLK[i].len) < 0) {
                fail = 1; break;
            }
            u8 rb[8];
            if (pread_all(BLK[i].va - PHYS_DELTA, rb, BLK[i].len) < 0 ||
                !mem_eq(rb, BLK[i].target, BLK[i].len)) {
                fail = 1; break;
            }
        }
#else
        if (st[i] == ST_TARGET) {
            written[i] = 1;
            if (pwrite_all(BLK[i].va - PHYS_DELTA, BLK[i].stock, BLK[i].len) < 0) {
                fail = 1; break;
            }
            u8 rb[8];
            if (pread_all(BLK[i].va - PHYS_DELTA, rb, BLK[i].len) < 0 ||
                !mem_eq(rb, BLK[i].stock, BLK[i].len)) {
                fail = 1; break;
            }
        }
#endif
    }

    if (fail) {
        for (int i = 0; i < N_BLOCKS; i++) {
            if (written[i]) {
#if MODE_APPLY
                pwrite_all(BLK[i].va - PHYS_DELTA, BLK[i].stock, BLK[i].len);
#else
                pwrite_all(BLK[i].va - PHYS_DELTA, BLK[i].target, BLK[i].len);
#endif
            }
        }
        ps("Outcome: NOT DONE (write/readback failed, rolled back)\n");
        goto close_mem;
    }

    ps("after:\n");
    read_blocks(st, cur);
    ps("Outcome: DONE\n");

close_mem:
    sys_close(mem_fd);
done:
    ps("== done, bytes before this line: ");
    px(out_total + olen);
    nl();
    flush();
    sc3(NR_fsync, out_fd, 0, 0);
    sys_close(out_fd);
}
