/*
 * m3perframe.c: saic_fix + force the two PER-FRAME AIC cfg writers to uncompressed mode 6.
 *
 *   Root cause (Ghidra, 2026-12-01): the encoder-feeding AIC units (0x52-0x57/0x78-0x7d)
 *   are re-stamped to AIC mode 4 on EVERY buffer by two per-frame writers,
 *     FUN_63957D50 (0x63957D66/0x63957D70) and FUN_63957FCC (0x63957FE2/0x63957FEC),
 *   which hd_comp0/saic_fix never patch. That overwrites hd_comp0's one-shot mode-6
 *   (set at SyncResMgr::Get) every frame, so the encoder reads linear uncompressed data
 *   as 64-byte AIC tiles -> 64px green stripes.
 *
 *   This build = saic_fix's 22 blocks + 4 bytes that change ONLY the AIC mode constant
 *   in those two writers from 4 to 6, keeping fmt=7, stride, every cfg zero-store, and the
 *   register passed to FUN_63cc94f4 byte-identical to stock:
 *     A FUN_63957D50: movs r3,#4 -> movs r3,#6 ; adds r3,#3 -> movs r3,#7 (keeps fmt=7 & r3=7)
 *     B FUN_63957FCC: movs r3,#4 -> movs r3,#6 ; subs r3,#4 -> subs r3,#6 (keeps zero-stores & r3=0)
 *   Unconditional mode 6 (fine for apply->record->putback). Verified: only cfg mode byte differs.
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

static const u8 MEM_STOCK[4]  = { 0x95, 0x02, 0x00, 0x00 }; /* pool 0x295 */
static const u8 MEM_TARGET[4] = { 0xd9, 0x02, 0x00, 0x00 }; /* pool 0x2d9 */
static const u8 CMP_STOCK[4]  = { 0x01, 0x00, 0x00, 0x00 }; /* comp = 1 */
static const u8 CMP_TARGET[4] = { 0x00, 0x00, 0x00, 0x00 }; /* comp = 0 */

static const u8 AVC_STOCK[6]  = { 0x64, 0x29, 0x01, 0x00, 0x05, 0x07 };
static const u8 AVC_TARGET[6] = { 0x7a, 0x29, 0x02, 0x01, 0x04, 0x06 };

static const u8 CH_STOCK[6]   = { 0x00, 0x01, 0x01, 0x03, 0x05, 0x07 };
static const u8 CH_TARGET[6]  = { 0x01, 0x02, 0x01, 0x03, 0x04, 0x06 };

static const u8 VFX_SRC_STOCK[6]  = { 0x04, 0x22, 0x12, 0x92, 0x03, 0x32 };
static const u8 VFX_SRC_TARGET[6] = { 0x06, 0x22, 0x12, 0x92, 0x01, 0x32 };
static const u8 VFX_DST_STOCK[6]  = { 0x04, 0x22, 0x24, 0x92, 0x03, 0x32 };
static const u8 VFX_DST_TARGET[6] = { 0x06, 0x22, 0x24, 0x92, 0x01, 0x32 };

static const u8 AIC1_STOCK[4]     = { 0x9d, 0xf8, 0x14, 0x31 };
static const u8 AIC1_TARGET[4]    = { 0x00, 0x23, 0x00, 0xbf };
static const u8 AIC2_STOCK[4]     = { 0x9d, 0xf8, 0x15, 0x31 };
static const u8 AIC2_TARGET[4]    = { 0x00, 0x23, 0x00, 0xbf };

static const u8 SAIC0_STOCK[2]    = { 0x05, 0x3b };
static const u8 SAIC0_TARGET[2]   = { 0x01, 0x3b };
static const u8 SAIC2_STOCK[8]    = { 0x02, 0x23, 0xcd, 0xf8, 0x78, 0x34, 0x01, 0x3b };
static const u8 SAIC2_TARGET[8]   = { 0x06, 0x23, 0xcd, 0xf8, 0x78, 0x34, 0x05, 0x3b }; /* param2 = 6-5 = 1 */
static const u8 SAIC4_STOCK[8]    = { 0x04, 0x23, 0xcd, 0xf8, 0x78, 0x34, 0x03, 0x3b };
static const u8 SAIC4_TARGET[8]   = { 0x06, 0x23, 0xcd, 0xf8, 0x78, 0x34, 0x05, 0x3b }; /* param2 = 6-5 = 1 */

/* per-frame AIC mode writers: change ONLY the mode constant 4 -> 6 */
static const u8 PFA_MODE_STOCK[2]  = { 0x04, 0x23 }; /* movs r3,#4  (FUN_63957D50 mode) */
static const u8 PFA_MODE_TARGET[2] = { 0x06, 0x23 }; /* movs r3,#6 */
static const u8 PFA_FMT_STOCK[2]   = { 0x03, 0x33 }; /* adds r3,#3  (-> fmt 7 via reuse) */
static const u8 PFA_FMT_TARGET[2]  = { 0x07, 0x23 }; /* movs r3,#7  (keeps fmt 7 & r3=7 at bl) */
static const u8 PFB_MODE_STOCK[2]  = { 0x04, 0x23 }; /* movs r3,#4  (FUN_63957FCC mode) */
static const u8 PFB_MODE_TARGET[2] = { 0x06, 0x23 }; /* movs r3,#6 */
static const u8 PFB_SUBS_STOCK[2]  = { 0x04, 0x3b }; /* subs r3,#4  (-> 0 for zero-stores) */
static const u8 PFB_SUBS_TARGET[2] = { 0x06, 0x3b }; /* subs r3,#6  (keeps zero-stores & r3=0) */

#define N_BLOCKS 26
static const struct block BLK[N_BLOCKS] = {
    {"yc_mode_b0_mem",    0x6433a3acu, 4, MEM_STOCK, MEM_TARGET},
    {"yc_mode_b0_comp",   0x6433a3b0u, 4, CMP_STOCK, CMP_TARGET},
    {"yc_mode_f8_mem",    0x6433a3f4u, 4, MEM_STOCK, MEM_TARGET},
    {"yc_mode_f8_comp",   0x6433a3f8u, 4, CMP_STOCK, CMP_TARGET},
    {"yc_mode_11c_mem",   0x6433a418u, 4, MEM_STOCK, MEM_TARGET},
    {"yc_mode_11c_comp",  0x6433a41cu, 4, CMP_STOCK, CMP_TARGET},
    {"avc_start_30p_50m", 0x63e34529u, 6, AVC_STOCK, AVC_TARGET},
    {"create_ch_30p_50m", 0x63e38bd4u, 6, CH_STOCK,  CH_TARGET},
    {"avc_start_25p_50m", 0x63e3458du, 6, AVC_STOCK, AVC_TARGET},
    {"create_ch_25p_50m", 0x63e38bfcu, 6, CH_STOCK,  CH_TARGET},
    {"avc_start_24p_50m", 0x63e345f1u, 6, AVC_STOCK, AVC_TARGET},
    {"create_ch_24p_50m", 0x63e38c24u, 6, CH_STOCK,  CH_TARGET},
    {"vfx_src_fmt",       0x63958fa6u, 6, VFX_SRC_STOCK, VFX_SRC_TARGET},
    {"vfx_dst_fmt",       0x639590c0u, 6, VFX_DST_STOCK, VFX_DST_TARGET},
    {"aic_en1_off",       0x63957c5eu, 4, AIC1_STOCK, AIC1_TARGET},
    {"aic_en2_off",       0x63957cd6u, 4, AIC2_STOCK, AIC2_TARGET},
    {"saic_port0_off",    0x639313fau, 2, SAIC0_STOCK, SAIC0_TARGET},
    {"saic_port4_off",    0x63931422u, 8, SAIC2_STOCK, SAIC2_TARGET},
    {"saic_port9_off",    0x6393145eu, 8, SAIC4_STOCK, SAIC4_TARGET},
    {"saic_portd_off",    0x6393149au, 8, SAIC4_STOCK, SAIC4_TARGET},
    {"saic_porta_off",    0x639314d6u, 8, SAIC2_STOCK, SAIC2_TARGET},
    {"saic_portb_off",    0x63931512u, 8, SAIC4_STOCK, SAIC4_TARGET},
    {"pf_a_mode",         0x63957d66u, 2, PFA_MODE_STOCK, PFA_MODE_TARGET},
    {"pf_a_fmt",          0x63957d70u, 2, PFA_FMT_STOCK,  PFA_FMT_TARGET},
    {"pf_b_mode",         0x63957fe2u, 2, PFB_MODE_STOCK, PFB_MODE_TARGET},
    {"pf_b_subs",         0x63957fecu, 2, PFB_SUBS_STOCK, PFB_SUBS_TARGET},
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

__attribute__((constructor, used)) static void m3hd_main(void)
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

    ps("m3hd_comp0 level ");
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
            if (pwrite_all(BLK[i].va - PHYS_DELTA, BLK[i].target, BLK[i].len) < 0) {
                fail = 1; break;
            }
            u8 rb[8];
            if (pread_all(BLK[i].va - PHYS_DELTA, rb, BLK[i].len) < 0 ||
                !mem_eq(rb, BLK[i].target, BLK[i].len)) {
                fail = 1; break;
            }
            written[i] = 1;
        }
#else
        if (st[i] == ST_TARGET) {
            if (pwrite_all(BLK[i].va - PHYS_DELTA, BLK[i].stock, BLK[i].len) < 0) {
                fail = 1; break;
            }
            u8 rb[8];
            if (pread_all(BLK[i].va - PHYS_DELTA, rb, BLK[i].len) < 0 ||
                !mem_eq(rb, BLK[i].stock, BLK[i].len)) {
                fail = 1; break;
            }
            written[i] = 1;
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
