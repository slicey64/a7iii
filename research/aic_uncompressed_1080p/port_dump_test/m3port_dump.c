/*
 * m3port_dump.c: READ-ONLY dumper of the av-cam port-register shadow tables on ILCE-7M3 4.04.
 *
 * Goal: list every producer port's live `mode` (bits 2:0) and `fmt` (bits 6:4) so we can see
 * whether any port uses a mode other than 4 (AIC compressed) or 6 (uncompressed 8-bit 4:2:2).
 * Layout and addresses: research/tenbit/inputfmt_trace/ and HANDOFF.md
 * ("InputFormat decoder, pitch units and port register layout").
 *
 * Ranges (DRAM .bss only, never MMIO):
 *   0x6439d800..0x6439dc00  port shadow tables (0x6439d87c decoded at 0x63a97996, source 0x6439d96c)
 *   0x64356e58 + 4*0x3c     McAvcYcData (comp +0x2f, depth +0x36, canvas +0x18/+0x1a)
 *   0x64365580 / 0x64365f40 / 0x643672c0 / 0x64366900  per-unit port records for sub-ports 0/1/2/3
 *                           (16 B per unit, from 0x639da970; 0x63d54140 copies each cfg it writes:
 *                           +4 mode, +5 fmt, +6 b30, +7 b29:28, +8 b31, +0xa u12, +0xc stride, +0xe flag)
 *                           Encoder-feeding AIC units: 0x52-0x57 / 0x78-0x7d (dispatcher 0x637760ec).
 *
 * MODE_ARM=2: single in-session snapshot only (no fork). Use this: on this camera USB only
 *             returns after a restart, which wipes /tmp_network, so arm/collect cannot work.
 * MODE_ARM=1: writes a baseline snapshot (Stills) to m3og_result.txt, then double-forks a child
 *             that takes snapshots at t=+20s, +30s and +40s (user is recording in Movie) into
 *             /tmp_network/port_reg_live.txt and exits.
 * MODE_ARM=0: copies /tmp_network/port_reg_live.txt into m3og_result.txt and unlinks it.
 * /dev/mem is opened O_RDONLY; no write syscall ever targets /dev/mem.
 */
#if defined(MODE_APPLY) || defined(LEVEL)
#error "m3port_dump is read-only"
#endif
#ifndef MODE_ARM
#error "define MODE_ARM=2 (snapshot), 1 (arm) or 0 (collect)"
#endif

typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;

#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT  64
#define O_EXCL   128
#define O_TRUNC  512
#define EEXIST   17

#define NR_exit      1
#define NR_fork      2
#define NR_read      3
#define NR_write     4
#define NR_open      5
#define NR_close     6
#define NR_unlink    10
#define NR_getpid    20
#define NR_setsid    66
#define NR_wait4     114
#define NR_fsync     118
#define NR_nanosleep 162
#define NR_pread64   180
#define NR_geteuid32 201

#define PHYS_DELTA  0x60000000u
#define AVCAM_PHYS  0x035c6000u
#define LIVE_PATH   "/tmp_network/port_reg_live.txt"

static inline long sc1(long n, long a)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7) : "memory");
    return r0;
}

static inline long sc3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

#if MODE_ARM
#if MODE_ARM == 1
static inline long sc4(long n, long a, long b, long c, long d)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r7) : "memory");
    return r0;
}

#endif
static inline long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile(
        "svc #0"
        : "+r"(r0)
        : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
        : "memory");
    return r0;
}
#endif

static int out_fd = -1;
static char obuf[2048];
static u32 olen = 0, out_total = 0;

static void flush(void)
{
    u32 pos = 0;
    while (pos < olen) {
        int r = (int)sc3(NR_write, out_fd, (long)(obuf + pos), (long)(olen - pos));
        if (r <= 0) break;
        pos += (u32)r;
    }
    out_total += olen;
    olen = 0;
}

static void pc(char c) { if (olen >= sizeof(obuf)) flush(); obuf[olen++] = c; }
static void ps(const char *s) { while (*s) pc(*s++); }
static void nl(void) { pc('\n'); }

static void px(u32 v)
{
    static const char H[] = "0123456789abcdef";
    ps("0x");
    for (int i = 7; i >= 0; i--) pc(H[(v >> (i * 4)) & 0xfu]);
}

#if MODE_ARM
static void pb(u8 b)
{
    static const char H[] = "0123456789abcdef";
    pc(H[(b >> 4) & 0xfu]);
    pc(H[b & 0xfu]);
}

static int mem_eq(const u8 *a, const u8 *b, u32 n)
{
    for (u32 i = 0; i < n; i++) if (a[i] != b[i]) return 0;
    return 1;
}

static int pread64_all(int fd, u32 phys, u8 *buf, u32 n)
{
    u32 got = 0;
    while (got < n) {
        u64 off = (u64)phys + got;
        long r = sc6(NR_pread64, fd, (long)(buf + got), (long)(n - got),
                     0, (long)(u32)(off & 0xffffffffu), (long)(u32)(off >> 32));
        if (r <= 0) return -1;
        got += (u32)r;
    }
    return 0;
}

static const u8 LIROHDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

static void dump_mem_hex(int mfd, const char *tag, u32 va, u32 len)
{
    static u8 buf[1024];
    if (len > sizeof(buf)) len = sizeof(buf);
    ps("== "); ps(tag); ps(" va="); px(va); ps(" len="); px(len); nl();
    if (pread64_all(mfd, va - PHYS_DELTA, buf, len) < 0) {
        ps("  UNREAD\n");
        return;
    }
    for (u32 i = 0; i < len; i++) {
        if ((i & 15u) == 0u) { ps("  +"); px(i); ps(": "); }
        pb(buf[i]);
        pc(((i & 15u) == 15u) ? '\n' : ' ');
    }
    if ((len & 15u) != 0u) nl();
}

static void snapshot(int mfd, const char *label)
{
    ps("#### snapshot "); ps(label); nl();
    dump_mem_hex(mfd, "port_shadow", 0x6439d800u, 0x400u);
    dump_mem_hex(mfd, "mcavc_yc", 0x64356e58u, 4u * 0x3cu);
    /* per-unit port records: 4 sub-port tables of 0x9c0 bytes (156 units x 16 B), read in 0x340 chunks */
    static const u32 rec[4] = { 0x64365580u, 0x64365f40u, 0x643672c0u, 0x64366900u };
    static const char *const rtag[4] = { "port_rec0", "port_rec1", "port_rec2", "port_rec3" };
    for (u32 s = 0; s < 4u; s++)
        for (u32 o = 0; o < 0x9c0u; o += 0x340u)
            dump_mem_hex(mfd, rtag[s], rec[s] + o, 0x340u);
}

#if MODE_ARM == 1
static void sleep_s(long s)
{
    struct { long sec; long nsec; } ts = { s, 0 };
    sc3(NR_nanosleep, (long)&ts, 0, 0);
}

static void child_capture(void)
{
    static const char *const labels[3] = { "t=+20s", "t=+30s", "t=+40s" };
    sc1(NR_setsid, 0);
    sleep_s(20);
    int fd = (int)sc3(NR_open, (long)LIVE_PATH, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) sc1(NR_exit, 1);
    out_fd = fd; olen = 0; out_total = 0;
    int mfd = (int)sc3(NR_open, (long)"/dev/mem", O_RDONLY, 0);
    if (mfd < 0) { ps("!! no /dev/mem in child\n"); goto out; }
    for (int i = 0; i < 3; i++) {
        if (i) sleep_s(10);
        snapshot(mfd, labels[i]);
        flush();
        sc1(NR_fsync, out_fd);
    }
    sc3(NR_close, mfd, 0, 0);
out:
    flush();
    sc1(NR_fsync, out_fd);
    sc3(NR_close, out_fd, 0, 0);
    sc1(NR_exit, 0);
}
#endif
#endif

__attribute__((constructor, used)) static void m3port_dump_main(void)
{
    static const char *const paths[2] = {
        "/tmp_network/m3og_result.txt",
        "/tmp/jiritsu/m3og_result.txt"
    };
    for (int i = 0; i < 2 && out_fd < 0; i++) {
        int fd = (int)sc3(NR_open, (long)paths[i], O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd == -EEXIST) return;
        if (fd >= 0) out_fd = fd;
    }
    if (out_fd < 0) return;

#if MODE_ARM
#if MODE_ARM == 2
    ps("m3og m3port_dump level snapshot for ILCE-7M3 4.04\n");
#else
    ps("m3og m3port_dump level arm for ILCE-7M3 4.04\n");
#endif
    ps("euid "); px((u32)sc1(NR_geteuid32, 0));
    ps(" pid "); px((u32)sc1(NR_getpid, 0)); nl();

    int mfd = (int)sc3(NR_open, (long)"/dev/mem", O_RDONLY, 0);
    if (mfd < 0) { ps("VERDICT NOT READY (no /dev/mem)\n"); goto done; }
    u8 hdr[16];
    int hok = (pread64_all(mfd, AVCAM_PHYS, hdr, 16) == 0 && mem_eq(hdr, LIROHDR, 16));
    if (!hok) { sc3(NR_close, mfd, 0, 0); ps("VERDICT NOT READY (firmware identity)\n"); goto done; }
    ps("lirohdr phys "); px(AVCAM_PHYS); ps(" SAME as the 4.04 file\n");
    snapshot(mfd, "in-session (dial as set when run)");
    sc3(NR_close, mfd, 0, 0);
#if MODE_ARM == 2
    ps("VERDICT READ-ONLY SNAPSHOT COMPLETE\n");
#else

    sc1(NR_unlink, (long)LIVE_PATH);
    long p1 = sc1(NR_fork, 0);
    if (p1 == 0) {
        long p2 = sc1(NR_fork, 0);
        if (p2 == 0) child_capture();
        sc1(NR_exit, 0);
    } else if (p1 > 0) {
        sc4(NR_wait4, p1, 0, 0, 0);
        ps("VERDICT ARMED (snapshots at +20s, +30s, +40s)\n");
    } else {
        ps("VERDICT NOT READY (fork failed)\n");
    }
#endif
#else
    ps("m3og m3port_dump level collect for ILCE-7M3 4.04\n");
    int lfd = (int)sc3(NR_open, (long)LIVE_PATH, O_RDONLY, 0);
    if (lfd < 0) {
        ps("VERDICT NOT READY (no port_reg_live.txt yet)\n");
        goto done;
    }
    static char rbuf[2048];
    for (;;) {
        int r = (int)sc3(NR_read, lfd, (long)rbuf, sizeof(rbuf));
        if (r <= 0) break;
        for (int i = 0; i < r; i++) pc(rbuf[i]);
    }
    sc3(NR_close, lfd, 0, 0);
    sc1(NR_unlink, (long)LIVE_PATH);
    ps("VERDICT COLLECTED\n");
#endif

done:
    ps("== done, bytes before this line: "); px(out_total + olen); nl();
    flush();
    sc1(NR_fsync, out_fd);
    sc3(NR_close, out_fd, 0, 0);
}
