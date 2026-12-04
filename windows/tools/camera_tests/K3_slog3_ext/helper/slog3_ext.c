/*
 * ILCE-7M3 (A7 III) FW 4.04 — K3 slog3_ext RAM-only patcher & verifier.
 *
 * MODE=0 (check)   : READ-ONLY (/dev/mem O_RDONLY, no pwrite compiled in). Verifies av-cam 4.04 identity,
 *                    the .data gamma pointer at 0x6472949c -> 0x63e7d90c, fixed record header/tail SHA-256,
 *                    and dumps the current S-Log3 LUT slice [65..95] (0x63e7d98e..0x63e7d9cb).
 * MODE=1 (apply)   : Writes 62 bytes of unclipped S-Log3 continuation (Y10 = 672..887, Q6 = Y10 * 64) to
 *                    .rodata VA 0x63e7d98e (phys 0x03e7d98e) via /dev/mem pwrite64 after verifying identity
 *                    and stock-or-target precondition, then reads back and auto-undoes on mismatch.
 * MODE=2 (putback) : Restores the 62 stock 4.04 bytes at 0x63e7d98e and reads back to confirm.
 *
 * Output is written to /tmp_network/m3og_result.txt (RAM tmpfs) or /tmp/jiritsu/m3og_result.txt.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#ifndef MODE
#define MODE 0
#endif
#if MODE != 0 && MODE != 1 && MODE != 2
#error "MODE must be 0 (check), 1 (apply), or 2 (putback)"
#endif
#define WRITES (MODE != 0)

#define PHYS_DELTA 0x60000000u
#define AVCAM_PHYS 0x035c6000u
#define PTR_VA     0x6472949cu
#define REC_VA     0x63e7d90cu
#define SLICE_VA   0x63e7d98eu
#define SLICE_LEN  62u

#define NR_write    4
#define NR_open     5
#define NR_close    6
#define NR_getpid   20
#define NR_fsync    118
#define NR_pread64  180
#define NR_pwrite64 181
#define NR_geteuid32 201
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR   2
#define O_CREAT  0x40
#define O_EXCL   0x80
#define EEXIST   17

static long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    register long r7 __asm__("r7") = n;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}
#define sc3(n, a, b, c) sc6((n), (long)(a), (long)(b), (long)(c), 0, 0, 0)

static int sys_open(const char *p, int flags, int mode) { return (int)sc3(NR_open, p, flags, mode); }
static long sys_write(int fd, const void *b, u32 n) { return sc3(NR_write, fd, b, n); }
static void sys_close(int fd) { sc3(NR_close, fd, 0, 0); }
static long sys_pread(int fd, void *b, u32 n, u32 off) { return sc6(NR_pread64, fd, (long)b, n, 0, (long)off, 0); }
#if WRITES
static long sys_pwrite(int fd, const void *b, u32 n, u32 off) { return sc6(NR_pwrite64, fd, (long)b, n, 0, (long)off, 0); }
#endif

__attribute__((visibility("hidden"))) void *memcpy(void *d, const void *s, unsigned n)
{
    u8 *o = d;
    const u8 *i = s;
    while (n--) *o++ = *i++;
    return d;
}
__attribute__((visibility("hidden"))) void *memset(void *d, int v, unsigned n)
{
    u8 *o = d;
    while (n--) *o++ = (u8)v;
    return d;
}
static u32 slen(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static int same(const u8 *a, const u8 *b, u32 n) { for (u32 i = 0; i < n; i++) if (a[i] != b[i]) return 0; return 1; }

static int out_fd = -1;
static u32 out_total;
static char obuf[2048];
static u32 olen;

static void flush(void)
{
    u32 off = 0;
    while (off < olen) {
        long r = sys_write(out_fd, obuf + off, olen - off);
        if (r <= 0) break;
        off += (u32)r;
    }
    out_total += olen;
    olen = 0;
}
static void put(const char *s, u32 n)
{
    while (n) {
        u32 room = sizeof obuf - olen, k = n < room ? n : room;
        memcpy(obuf + olen, s, k);
        olen += k; s += k; n -= k;
        if (olen == sizeof obuf) flush();
    }
}
static void ps(const char *s) { put(s, slen(s)); }
static const char HEX[] = "0123456789abcdef";
static void px(u32 v)
{
    char b[10];
    b[0] = '0'; b[1] = 'x';
    for (int i = 0; i < 8; i++) b[2 + i] = HEX[(v >> (4 * (7 - i))) & 15];
    put(b, 10);
}
static void pbytes(const u8 *b, u32 n)
{
    char t[2];
    for (u32 i = 0; i < n; i++) { t[0] = HEX[b[i] >> 4]; t[1] = HEX[b[i] & 15]; put(t, 2); }
}
static void nl(void) { put("\n", 1); }

static const u32 K256[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
    0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
};
struct sha { u32 h[8]; u8 buf[64]; u32 n; u32 total; };
#define ROR(x, r) (((x) >> (r)) | ((x) << (32 - (r))))
static void sha_block(struct sha *s, const u8 *p)
{
    u32 w[64], a, b, c, d, e, f, g, h;
    for (int i = 0; i < 16; i++) w[i] = (u32)p[4 * i] << 24 | (u32)p[4 * i + 1] << 16 | (u32)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        u32 s0 = ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3);
        u32 s1 = ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3]; e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (int i = 0; i < 64; i++) {
        u32 t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i];
        u32 t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d; s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}
static void sha_init(struct sha *s)
{
    static const u32 iv[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    for (int i = 0; i < 8; i++) s->h[i] = iv[i];
    s->n = 0; s->total = 0;
}
static void sha_add(struct sha *s, const u8 *p, u32 n)
{
    s->total += n;
    while (n) {
        u32 k = 64 - s->n;
        if (k > n) k = n;
        memcpy(s->buf + s->n, p, k);
        s->n += k; p += k; n -= k;
        if (s->n == 64) { sha_block(s, s->buf); s->n = 0; }
    }
}
static void sha_end(struct sha *s, u8 out[32])
{
    u32 bits = s->total << 3, hi = s->total >> 29;
    u8 pad = 0x80, z = 0;
    sha_add(s, &pad, 1);
    while (s->n != 56) sha_add(s, &z, 1);
    u8 len[8] = {(u8)(hi >> 24), (u8)(hi >> 16), (u8)(hi >> 8), (u8)hi, (u8)(bits >> 24), (u8)(bits >> 16), (u8)(bits >> 8), (u8)bits};
    sha_add(s, len, 8);
    for (int i = 0; i < 8; i++) { out[4 * i] = (u8)(s->h[i] >> 24); out[4 * i + 1] = (u8)(s->h[i] >> 16); out[4 * i + 2] = (u8)(s->h[i] >> 8); out[4 * i + 3] = (u8)s->h[i]; }
}

static const u8 LIROHDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c, 0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};
struct ident { const char *name; u32 va; u32 len; u8 sha[32]; };
static const struct ident IDENT[2] = {
    {"imager_code", 0x637b0000u, 0x8000u, {0x0e, 0x67, 0xde, 0x41, 0xc9, 0xa7, 0x6f, 0xdb, 0x52, 0x85, 0xa4, 0xc5, 0x05, 0x08, 0x2e, 0xd9, 0xfe, 0x6f, 0x41, 0xc7, 0x42, 0x75, 0x6c, 0xad, 0x64, 0x60, 0x42, 0xdf, 0xb2, 0xb2, 0x00, 0xec}},
    {"fe_selector_code", 0x63780000u, 0x10000u, {0x04, 0xcd, 0xd7, 0x68, 0x81, 0x0c, 0x7b, 0xf0, 0xe7, 0x93, 0xea, 0xe3, 0x7a, 0x4c, 0x54, 0xa8, 0xe3, 0x6d, 0x08, 0x25, 0x88, 0x27, 0x20, 0x32, 0x93, 0xde, 0xef, 0x59, 0x3c, 0x43, 0xae, 0x2a}},
};
/* SHA-256 of rec[0..129] || rec[192..217] (156 surrounding bytes of 0x63e7d90c) */
static const u8 FIXED_SHA[32] = {
    0x46, 0x94, 0x64, 0x17, 0xce, 0x7f, 0x54, 0xde, 0xde, 0xf4, 0xf2, 0x27, 0x10, 0xc0, 0xcf, 0x70,
    0x8b, 0x37, 0x6d, 0xbe, 0xb4, 0x74, 0xc4, 0x40, 0xa7, 0x12, 0x89, 0x24, 0x92, 0x7f, 0xe9, 0xd7
};
static const u8 PTR_EXP[4] = {0x0c, 0xd9, 0xe7, 0x63};
static const u8 STOCK_SLICE[SLICE_LEN] = {
    0xc0, 0xa7, 0x80, 0xaa, 0x00, 0xad, 0x40, 0xaf, 0x40, 0xb1, 0x40, 0xb3, 0x00, 0xb5, 0xc0, 0xb6,
    0x80, 0xb8, 0x00, 0xba, 0x80, 0xbb, 0xc0, 0xbc, 0x00, 0xbe, 0x40, 0xbf, 0x80, 0xc0, 0xc0, 0xc1,
    0xc0, 0xc2, 0x00, 0xc4, 0x00, 0xc5, 0x00, 0xc6, 0x00, 0xc7, 0xc0, 0xc7, 0xc0, 0xc8, 0xc0, 0xc8,
    0xc0, 0xc8, 0xc0, 0xc8, 0xc0, 0xc8, 0xc0, 0xc8, 0xc0, 0xc8, 0xc0, 0xc8, 0xc0, 0xc8
};
static const u8 EXT_SLICE[SLICE_LEN] = {
    0x00, 0xa8, 0x00, 0xab, 0xc0, 0xad, 0x40, 0xb0, 0x80, 0xb2, 0x80, 0xb4, 0x80, 0xb6, 0x40, 0xb8,
    0x00, 0xba, 0xc0, 0xbb, 0x40, 0xbd, 0xc0, 0xbe, 0x00, 0xc0, 0x40, 0xc1, 0x80, 0xc2, 0xc0, 0xc3,
    0x00, 0xc5, 0x00, 0xc6, 0x40, 0xc7, 0x40, 0xc8, 0x40, 0xc9, 0x40, 0xca, 0x00, 0xcb, 0x00, 0xcc,
    0x40, 0xcf, 0x40, 0xd2, 0x00, 0xd5, 0x80, 0xd7, 0xc0, 0xd9, 0xc0, 0xdb, 0xc0, 0xdd
};

static int mem_fd = -1;
static u8 page[4096];
static int mem_rd(u32 phys, u8 *b, u32 n) { return sys_pread(mem_fd, b, n, phys) == (long)n; }
#if WRITES
static int mem_wr(u32 phys, const u8 *b, u32 n) { return sys_pwrite(mem_fd, b, n, phys) == (long)n; }
#endif

static int identity(void)
{
    int ok = 1;
    u8 hdr[16];
    ps("== identity\n");
    if (!mem_rd(AVCAM_PHYS, hdr, 16)) { ps("!! lirohdr read failed\n"); return 0; }
    ps("lirohdr "); pbytes(hdr, 16);
    if (same(hdr, LIROHDR, 16)) ps(" SAME\n"); else { ps(" DIFFERS\n"); return 0; }
    for (int i = 0; i < 2; i++) {
        struct sha s; u8 d[32]; int rd_ok = 1;
        sha_init(&s);
        for (u32 o = 0; o < IDENT[i].len; o += sizeof page) {
            u32 k = IDENT[i].len - o < sizeof page ? IDENT[i].len - o : sizeof page;
            if (!mem_rd(IDENT[i].va - PHYS_DELTA + o, page, k)) { rd_ok = 0; break; }
            sha_add(&s, page, k);
        }
        sha_end(&s, d);
        ps("range "); ps(IDENT[i].name); ps(" ");
        if (!rd_ok) { ps("READ FAILED\n"); ok = 0; continue; }
        pbytes(d, 32);
        if (same(d, IDENT[i].sha, 32)) ps(" SAME\n"); else { ps(" DIFFERS\n"); ok = 0; }
    }
    return ok;
}

static int inspect_slog3(u8 cur_slice[SLICE_LEN], int *state_out)
{
    u8 ptrb[4], rec[218], d[32];
    struct sha s;
    *state_out = -1;
    if (!mem_rd(PTR_VA - PHYS_DELTA, ptrb, 4)) { ps("ptr read FAILED\n"); return 0; }
    ps("ptr "); px(PTR_VA); ps(" = "); pbytes(ptrb, 4);
    int ptr_ok = same(ptrb, PTR_EXP, 4);
    ps(ptr_ok ? " OK\n" : " MISMATCH\n");

    if (!mem_rd(REC_VA - PHYS_DELTA, rec, 218)) { ps("rec read FAILED\n"); return 0; }
    sha_init(&s);
    sha_add(&s, rec, 130);
    sha_add(&s, rec + 192, 26);
    sha_end(&s, d);
    ps("fixed_sha "); pbytes(d, 32);
    int fix_ok = same(d, FIXED_SHA, 32);
    ps(fix_ok ? " OK\n" : " MISMATCH\n");

    memcpy(cur_slice, rec + 130, SLICE_LEN);
    ps("slice "); px(SLICE_VA); ps(" = "); pbytes(cur_slice, SLICE_LEN); nl();

    if (same(cur_slice, STOCK_SLICE, SLICE_LEN)) { *state_out = 0; ps("STATE STOCK\n"); }
    else if (same(cur_slice, EXT_SLICE, SLICE_LEN)) { *state_out = 1; ps("STATE SLOG3_EXT\n"); }
    else { *state_out = 2; ps("STATE OTHER\n"); }
    return ptr_ok && fix_ok;
}

static const char *const MODE_NAME =
#if MODE == 0
    "check";
#elif MODE == 1
    "apply";
#else
    "putback";
#endif

__attribute__((constructor, used)) static void slog3_main(void)
{
    static const char *const paths[2] = {"/tmp_network/m3og_result.txt", "/tmp/jiritsu/m3og_result.txt"};
    for (int i = 0; i < 2 && out_fd < 0; i++) {
        int fd = sys_open(paths[i], O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd == -EEXIST) return;
        if (fd >= 0) out_fd = fd;
    }
    if (out_fd < 0) return;

    ps("slog3_ext_v1 mode "); ps(MODE_NAME); ps(" for ILCE-7M3 4.04\n");
    ps("euid "); px((u32)sc3(NR_geteuid32, 0, 0, 0)); ps(" pid "); px((u32)sc3(NR_getpid, 0, 0, 0)); nl();

    mem_fd = sys_open("/dev/mem", WRITES ? O_RDWR : O_RDONLY, 0);
    if (mem_fd < 0) {
        ps("!! /dev/mem open failed "); px((u32)mem_fd); nl();
    } else {
        int idok = identity();
        u8 cur[SLICE_LEN];
        int st = -1;
        ps("== before\n");
        int rec_ok = inspect_slog3(cur, &st);
        if (!idok || !rec_ok) {
            ps("VERDICT NOT READY (identity or record check failed)\n");
        } else {
            ps("VERDICT READY\n");
        }
#if WRITES
        const u8 *tgt = (MODE == 1) ? EXT_SLICE : STOCK_SLICE;
        ps("== write "); ps(MODE_NAME); nl();
        if (!idok || !rec_ok || (st != 0 && st != 1)) {
            ps("NOT DONE: precondition failed; nothing written\n");
        } else if (same(cur, tgt, SLICE_LEN)) {
            ps("NOTHING TO DO: already at target bytes\n");
        } else {
            u8 back[SLICE_LEN];
            int okw = mem_wr(SLICE_VA - PHYS_DELTA, tgt, SLICE_LEN);
            if (!okw || !mem_rd(SLICE_VA - PHYS_DELTA, back, SLICE_LEN) || !same(back, tgt, SLICE_LEN)) {
                ps("NOT DONE: write or read-back failed; putting back\n");
                mem_wr(SLICE_VA - PHYS_DELTA, cur, SLICE_LEN);
            } else {
                ps("DONE: 0x0000003e bytes written and read back\n");
            }
        }
        ps("== after\n");
        inspect_slog3(cur, &st);
#endif
        sys_close(mem_fd);
    }
    ps("== done, bytes before this line: "); px(out_total + olen); nl();
    flush();
    sc3(NR_fsync, out_fd, 0, 0);
    sys_close(out_fd);
}
