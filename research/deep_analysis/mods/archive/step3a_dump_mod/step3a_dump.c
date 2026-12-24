/*
 * Step3ADump.mod: read-only Step 3A timing, Stage-A, and Route-F snapshot.
 *
 * This SMOD v2 lifecycle reads /dev/mem with O_RDONLY, checks the LIRO header,
 * and writes one line at a time to /tmp_bt/mods/step3a_dump.log. ON and OFF
 * intentionally take the same snapshot. There are no memory writes, hooks,
 * pointer tables, .data, or .bss.
 */

#include <stdint.h>

typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;

#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 64
#define O_APPEND 1024

#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_pread64 180

#define PHYS_DELTA 0x60000000u
#define LIRO_PA 0x035c6000u
#define SINGLETON_PA 0x041ae8a4u
#define TIMING_VPTR 0x646a8648u
#define SCAN_START 0x11000000u
#define SCAN_END 0x12000000u
#define SCAN_CHUNK 512u
#define VT1_PA 0x046a8640u
#define VT1_SIZE 0x50u
#define VT2_PA 0x046bb138u
#define VT2_SIZE 0x180u
#define BSS_PA 0x04695000u
#define BSS_SIZE 0x1b00u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

static const u8 LIRO_HDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

typedef struct {
    u32 va;
    u32 stock;
    u32 patched;
} stagea_block_t;

typedef struct {
    u32 pa;
    u32 len;
    char tag[8];
} rawblk_t;

/* Same 18 rows as open_gate_probe.c; this module only reads them. */
static const stagea_block_t BLK[18] = {
    {0x63e38fb8u, 0x08700f00u, 0x08700cc0u},
    {0x63e38fe0u, 0x08700f00u, 0x08700cc0u},
    {0x63e39008u, 0x08700f00u, 0x08700cc0u},
    {0x63e39030u, 0x08700f00u, 0x08700cc0u},
    {0x63e39058u, 0x08700f00u, 0x08700cc0u},
    {0x63e39080u, 0x08700f00u, 0x08700cc0u},
    {0x63e34ee8u, 0x08004650u, 0x0800001eu},
    {0x63e34f4cu, 0x08004650u, 0x0800001eu},
    {0x63e34fb0u, 0x08003840u, 0x08000018u},
    {0x63e35014u, 0x08003840u, 0x08000018u},
    {0x63e35078u, 0x08003840u, 0x08000018u},
    {0x63e350dcu, 0x08003840u, 0x08000018u},
    {0x63e34f28u, 0x00000008u, 0x00000000u},
    {0x63e34f8cu, 0x00000008u, 0x00000000u},
    {0x63e34ff0u, 0x00000008u, 0x00000000u},
    {0x63e35054u, 0x00000008u, 0x00000000u},
    {0x63e350b8u, 0x00000008u, 0x00000000u},
    {0x63e3511cu, 0x00000008u, 0x00000000u},
};

typedef struct {
    u32 ff;
    u8 f1f8, f1f9, f1fa, f1fb, f200;
    u8 src34;
    u16 w, h;
    u8 codec, src48;
    u16 fps;
    u32 w39c, w3a0;
    u8 b3a4;
    int sig_ok;
} timing_fields_t;

INLINE long sc3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

INLINE long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0" : "+r"(r0)
                     : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
                     : "memory");
    return r0;
}

INLINE int sys_open(const char *path, int flags, int mode)
{
    return (int)sc3(NR_open, (long)path, flags, mode);
}

INLINE void sys_close(int fd)
{
    (void)sc3(NR_close, fd, 0, 0);
}

INLINE int pread_exact(int fd, u32 pa, u8 *buf, u32 count)
{
    u32 done = 0;
    while (done < count) {
        long got = sc6(NR_pread64, fd, (long)(buf + done), (long)(count - done),
                       0, (long)(pa + done), 0);
        if (got <= 0) return -1;
        done += (u32)got;
    }
    return 0;
}

INLINE u32 load_u32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

INLINE u16 load_u16(const u8 *p)
{
    return (u16)((u16)p[0] | ((u16)p[1] << 8));
}

INLINE int read_value(int fd, u32 pa, u32 size, u32 *value)
{
    u8 bytes[4];
    if (pread_exact(fd, pa, bytes, size) < 0) return -1;
    if (size == 1) *value = bytes[0];
    else if (size == 2) *value = load_u16(bytes);
    else *value = load_u32(bytes);
    return 0;
}

INLINE void put_char(char *out, int *n, char c)
{
    out[(*n)++] = c;
}

INLINE void put_lit(char *out, int *n, const char *s)
{
    while (*s) out[(*n)++] = *s++;
}

INLINE void put_hex(char *out, int *n, u32 value, int digits)
{
    for (int shift = (digits - 1) * 4; shift >= 0; shift -= 4) {
        u32 d = (value >> shift) & 0xfu;
        out[(*n)++] = (char)(d < 10u ? ('0' + d) : ('a' + d - 10u));
    }
}

INLINE void put_dec(char *out, int *n, u32 value)
{
    char rev[10];
    int used = 0;
    do {
        rev[used++] = (char)('0' + (value % 10u));
        value /= 10u;
    } while (value);
    while (used) out[(*n)++] = rev[--used];
}

INLINE void emit(int logfd, char *line, int length)
{
    if (logfd >= 0) (void)sc3(NR_write, logfd, (long)line, length);
}

NOINLINE void emit_begin(int logfd, int on)
{
    char line[32];
    int n = 0;
    put_lit(line, &n, "s3a_begin on=");
    put_dec(line, &n, on ? 1u : 0u);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_simple(int logfd, const char *text)
{
    char line[32];
    int n = 0;
    put_lit(line, &n, text);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_timing(int logfd, const char *source, u32 phys,
                          const timing_fields_t *f)
{
    char line[256];
    int n = 0;
    put_lit(line, &n, "s3a_timing src="); put_lit(line, &n, source);
    put_lit(line, &n, " phys="); put_hex(line, &n, phys, 8);
    put_lit(line, &n, " ff="); put_hex(line, &n, f->ff, 8);
    put_lit(line, &n, " f1f8="); put_hex(line, &n, f->f1f8, 2);
    put_lit(line, &n, " f200="); put_hex(line, &n, f->f200, 2);
    put_lit(line, &n, " w="); put_dec(line, &n, f->w);
    put_lit(line, &n, " h="); put_dec(line, &n, f->h);
    put_lit(line, &n, " fps="); put_dec(line, &n, f->fps);
    put_lit(line, &n, " codec="); put_hex(line, &n, f->codec, 2);
    put_lit(line, &n, " src34="); put_hex(line, &n, f->src34, 2);
    put_lit(line, &n, " src48="); put_hex(line, &n, f->src48, 2);
    put_lit(line, &n, " w39c="); put_hex(line, &n, f->w39c, 8);
    put_lit(line, &n, " w3a0="); put_hex(line, &n, f->w3a0, 8);
    put_lit(line, &n, " sig="); put_lit(line, &n, f->sig_ok ? "PASS" : "FAIL");
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_timing_done(int logfd, u32 hits, u32 sig_pass, u32 rerrs)
{
    char line[96];
    int n = 0;
    put_lit(line, &n, "s3a_timing_done hits="); put_dec(line, &n, hits);
    put_lit(line, &n, " sig_pass="); put_dec(line, &n, sig_pass);
    put_lit(line, &n, " rerrs="); put_dec(line, &n, rerrs);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_stagea_diff(int logfd, u32 idx, u32 va, u32 value, const char *state)
{
    char line[112];
    int n = 0;
    put_lit(line, &n, "s3a_blk_diff idx="); put_dec(line, &n, idx);
    put_lit(line, &n, " va="); put_hex(line, &n, va, 8);
    put_lit(line, &n, " val="); put_hex(line, &n, value, 8);
    put_lit(line, &n, " state="); put_lit(line, &n, state);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_stagea_done(int logfd, u32 patched, u32 stock, u32 other, u32 rerr)
{
    char line[112];
    int n = 0;
    put_lit(line, &n, "s3a_stagea patched="); put_dec(line, &n, patched);
    put_lit(line, &n, "/18 stock="); put_dec(line, &n, stock);
    put_lit(line, &n, " other="); put_dec(line, &n, other);
    put_lit(line, &n, " rerr="); put_dec(line, &n, rerr);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_vt_line(int logfd, const char *tag, u32 va, const u8 *words)
{
    char line[112];
    int n = 0;
    put_lit(line, &n, tag); put_lit(line, &n, " va="); put_hex(line, &n, va, 8);
    for (int i = 0; i < 4; i++) {
        put_char(line, &n, ' ');
        put_hex(line, &n, load_u32(words + (u32)i * 4u), 8);
    }
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_rawblk_line(int logfd, const char *tag, u32 va, const u8 *words)
{
    char line[128];
    int n = 0;
    put_lit(line, &n, "rawblk ");
    int tag_len = 0;
    while (tag[tag_len]) {
        put_char(line, &n, tag[tag_len]);
        tag_len++;
    }
    while (tag_len < 6) {
        put_char(line, &n, ' ');
        tag_len++;
    }
    put_char(line, &n, ' ');
    put_hex(line, &n, va, 8);
    for (int i = 0; i < 4; i++) {
        put_char(line, &n, ' ');
        put_hex(line, &n, load_u32(words + (u32)i * 4u), 8);
    }
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_rawblk_error(int logfd, const char *tag, u32 va)
{
    char line[64];
    int n = 0;
    put_lit(line, &n, "rawblk ");
    put_lit(line, &n, tag);
    put_char(line, &n, ' ');
    put_hex(line, &n, va, 8);
    put_lit(line, &n, " ERR\n");
    emit(logfd, line, n);
}

NOINLINE void emit_bss_run(int logfd, u32 start, u32 length)
{
    char line[96];
    int n = 0;
    put_lit(line, &n, "s3a_bss_zero pa="); put_hex(line, &n, start, 8);
    put_lit(line, &n, " va="); put_hex(line, &n, start + PHYS_DELTA, 8);
    put_lit(line, &n, " len="); put_hex(line, &n, length, 8);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

NOINLINE void emit_bss_best(int logfd, u32 start, u32 length)
{
    char line[96];
    int n = 0;
    put_lit(line, &n, "s3a_bss_zero_best pa="); put_hex(line, &n, start, 8);
    put_lit(line, &n, " va="); put_hex(line, &n, start + PHYS_DELTA, 8);
    put_lit(line, &n, " len="); put_hex(line, &n, length, 8);
    put_char(line, &n, '\n');
    emit(logfd, line, n);
}

INLINE void get_timing_fields(int fd, u32 phys, timing_fields_t *f, u32 *rerrs)
{
    u32 value = 0;
#define READ_FIELD(member, offset, size) \
    do { value = 0; if (read_value(fd, phys + (offset), (size), &value) < 0) (*rerrs)++; \
         f->member = value; } while (0)
    READ_FIELD(ff, 0x1f4u, 4);
    READ_FIELD(f1f8, 0x1f8u, 1);
    READ_FIELD(f1f9, 0x1f9u, 1);
    READ_FIELD(f1fa, 0x1fau, 1);
    READ_FIELD(f1fb, 0x1fbu, 1);
    READ_FIELD(f200, 0x200u, 1);
    READ_FIELD(src34, 0x2ecu, 1);
    READ_FIELD(w, 0x2f0u, 2);
    READ_FIELD(h, 0x2f2u, 2);
    READ_FIELD(codec, 0x2fau, 1);
    READ_FIELD(src48, 0x300u, 1);
    READ_FIELD(fps, 0x306u, 2);
    READ_FIELD(w39c, 0x39cu, 4);
    READ_FIELD(w3a0, 0x3a0u, 4);
    READ_FIELD(b3a4, 0x3a4u, 1);
#undef READ_FIELD
    f->sig_ok = (f->f1f8 == 0x50u || f->f1f8 == 0x20u) && (f->f1f8 == f->f200);
}

INLINE void record_timing_hit(int fd, int logfd, const char *source, u32 phys,
                              u32 *hits, u32 *sig_pass, u32 *rerrs)
{
    timing_fields_t fields;
    get_timing_fields(fd, phys, &fields, rerrs);
    (*hits)++;
    if (fields.sig_ok) (*sig_pass)++;
    if (*hits <= 32u) emit_timing(logfd, source, phys, &fields);
}

NOINLINE void scan_timing(int fd, int logfd)
{
    u32 hits = 0, sig_pass = 0, rerrs = 0;
    u8 chunk[SCAN_CHUNK];
    u8 singleton[28];

    if (pread_exact(fd, SINGLETON_PA, singleton, sizeof(singleton)) < 0) {
        rerrs++;
    } else {
        for (u32 slot = 4; slot <= 6; slot++) {
            u32 p = load_u32(singleton + slot * 4u);
            if (p == 0xffffffffu || p < 0x10000u) continue;
            u32 phys = (p >= PHYS_DELTA ? p - PHYS_DELTA : p) + 0x1ce8u;
            u32 vptr = 0;
            if (read_value(fd, phys, 4, &vptr) < 0) {
                rerrs++;
                continue;
            }
            if (vptr == TIMING_VPTR)
                record_timing_hit(fd, logfd, "singleton", phys, &hits, &sig_pass, &rerrs);
        }
    }

    for (u32 pa = SCAN_START; pa < SCAN_END; pa += SCAN_CHUNK) {
        if (pread_exact(fd, pa, chunk, SCAN_CHUNK) < 0) {
            rerrs++;
            continue;
        }
        for (u32 offset = 0; offset < SCAN_CHUNK; offset += 4u) {
            if (load_u32(chunk + offset) == TIMING_VPTR)
                record_timing_hit(fd, logfd, "scan", pa + offset,
                                  &hits, &sig_pass, &rerrs);
        }
    }
    emit_timing_done(logfd, hits, sig_pass, rerrs);
}

NOINLINE void scan_stagea(int fd, int logfd)
{
    u32 patched = 0, stock = 0, other = 0, rerr = 0;
    for (u32 i = 0; i < 18u; i++) {
        u32 value = 0;
        u32 pa = BLK[i].va - PHYS_DELTA;
        if (read_value(fd, pa, 4, &value) < 0) {
            rerr++;
            emit_stagea_diff(logfd, i, BLK[i].va, value, "err");
        } else if (value == BLK[i].patched) {
            patched++;
        } else if (value == BLK[i].stock) {
            stock++;
            emit_stagea_diff(logfd, i, BLK[i].va, value, "stock");
        } else {
            other++;
            emit_stagea_diff(logfd, i, BLK[i].va, value, "other");
        }
    }
    emit_stagea_done(logfd, patched, stock, other, rerr);
}

NOINLINE void dump_vtable(int fd, int logfd, const char *tag, u32 pa, u32 size)
{
    u8 words[16];
    for (u32 offset = 0; offset < size; offset += 16u) {
        for (u32 i = 0; i < sizeof(words); i++) words[i] = 0xffu;
        if (pread_exact(fd, pa + offset, words, sizeof(words)) < 0) {
            char errline[48];
            int n = 0;
            put_lit(errline, &n, "s3a_vt_rerr pa=");
            put_hex(errline, &n, pa + offset, 8);
            put_char(errline, &n, '\n');
            emit(logfd, errline, n);
        }
        emit_vt_line(logfd, tag, pa + PHYS_DELTA + offset, words);
    }
}

NOINLINE void dump_rawblk(int fd, int logfd)
{
    /* [Proven-from-firmware] These spans are 0x60 bytes each: table[8] at 0x64717aac,
       table[9] at 0x64717b0c, and table[4] at 0x6471792c. [Inferred] The
       semantic tags st3tbl/st3cch/st3vsy are labels. [Inferred] event[5] and
       event[9] are semantic labels. [Inferred] READY and ACTIVE are semantic
       labels, not firmware table-index facts. The three spans are not part of
       this dump table. */
    /* Inline tag bytes keep the static .rodata table free of absolute pointers.
       Volatile reads at the use site preserve the descriptor access behavior. */
    static const rawblk_t rawblk[] = {
        {0x0433a2ecu, 0x100u, "desc"},
        {0x04688b20u, 0x010u, "latch"},
        {0x04356e58u, 0x120u, "pintab"},
        {0x04696000u, 0x180u, "st3b0"},
        {0x03de8ed8u, 0x020u, "dmm4a"},
        {0x03de8f80u, 0x020u, "dmm4b"},
        {0x03de9028u, 0x020u, "dmm4c"},
    };
    /* VA 0x6433a2ec -- ImageParam descriptor. Base+0x68 = 0x6433a354 is the struct;
       W/H pair 1 at 0x6433a35e, pair 2 at 0x6433a36a (both 2-mod-4 aligned). */
    /* VA 0x64688b20 -- 4-byte-aligned slice holding the latch predicate byte 0x64688b25. */
    /* VA 0x64356e58 len 0x120 -- MERGED block (supersedes the separate 0x40 + 0x20 entries).
       Length is 0x120, not 0x118: 0x120/16 = 18 EXACT, so every rawblk line is a full 16-byte
       read and emit_rawblk_line needs no short-tail case. With the 0x180 st3b0 range and
       the three DMM blocks below, this table emits 65 lines.
       Covers all four 0x3c-byte SyncYCOut pin rows AND the adjacent SyncUtilitySpc control
       words in one contiguous read:
         0x64356e58..0x64356e93  row 0  EE     (+0x04 @0x64356e5c = the 802/811 latch source)
         0x64356e94..0x64356ecf  row 1  REC    (geometry +0x18..+0x2a @0x64356eac..0x64356ebe)
         0x64356ed0..0x64356f0b  row 2  PROXY
         0x64356f0c..0x64356f47  row 3  4K EE
         0x64356f54..0x64356f63  0x6395830c counter + trio 0x64356f58/5c/60
       End = 0x64356e58 + 0x120 = 0x64356f78 (trio ends 0x64356f63, comfortably covered). */
    u8 words[16];
    for (u32 block = 0; block < sizeof(rawblk) / sizeof(rawblk[0]); block++) {
        const volatile rawblk_t *spec = &rawblk[block];
        u32 pa_start = spec->pa;
        u32 len = spec->len;
        char tag[sizeof(spec->tag)];
        for (u32 i = 0; i < sizeof(tag); i++) tag[i] = spec->tag[i];
        for (u32 offset = 0; offset < len; offset += sizeof(words)) {
            u32 pa = pa_start + offset;
            if (pread_exact(fd, pa, words, sizeof(words)) < 0) {
                emit_rawblk_error(logfd, tag, pa + PHYS_DELTA);
                continue;
            }
            emit_rawblk_line(logfd, tag, pa + PHYS_DELTA, words);
        }
    }
}

NOINLINE void scan_bss(int fd, int logfd)
{
    u8 chunk[SCAN_CHUNK];
    u32 run_start = BSS_PA, run_len = 0;
    u32 best_start = BSS_PA, best_len = 0;
    u32 run_lines = 0, rerrs = 0;

    for (u32 offset = 0; offset < BSS_SIZE; offset += SCAN_CHUNK) {
        u32 count = BSS_SIZE - offset;
        if (count > SCAN_CHUNK) count = SCAN_CHUNK;
        int failed = pread_exact(fd, BSS_PA + offset, chunk, count) < 0;
        if (failed) {
            rerrs++;
            for (u32 i = 0; i < count; i++) chunk[i] = 0xffu;
        }
        for (u32 i = 0; i < count; i++) {
            u32 pa = BSS_PA + offset + i;
            if (chunk[i] == 0) {
                if (!run_len) run_start = pa;
                run_len++;
            } else if (run_len) {
                if (run_len >= 0x100u && run_lines < 16u) {
                    emit_bss_run(logfd, run_start, run_len);
                    run_lines++;
                }
                if (run_len > best_len) { best_start = run_start; best_len = run_len; }
                run_len = 0;
            }
        }
    }
    if (run_len) {
        if (run_len >= 0x100u && run_lines < 16u) emit_bss_run(logfd, run_start, run_len);
        if (run_len > best_len) { best_start = run_start; best_len = run_len; }
    }
    emit_bss_best(logfd, best_start, best_len);
    if (rerrs) {
        char line[64];
        int n = 0;
        put_lit(line, &n, "s3a_bss_zero_rerr="); put_dec(line, &n, rerrs);
        put_char(line, &n, '\n');
        emit(logfd, line, n);
    }
}

__attribute__((visibility("default")))
int step3a_dump_life(void *bss, int on)
{
    (void)bss;
    int logfd = sys_open("/tmp_bt/mods/step3a_dump.log",
                         O_WRONLY | O_CREAT | O_APPEND, 0644);
    emit_begin(logfd, on);

    int fd = sys_open("/dev/mem", O_RDONLY, 0);
    if (fd < 0) {
        emit_simple(logfd, "s3a_devmem_bad");
        if (logfd >= 0) sys_close(logfd);
        return -1;
    }

    u8 header[16];
    if (pread_exact(fd, LIRO_PA, header, sizeof(header)) < 0) {
        emit_simple(logfd, "s3a_liro_bad");
        sys_close(fd);
        if (logfd >= 0) sys_close(logfd);
        return -2;
    }
    for (u32 i = 0; i < sizeof(header); i++) {
        if (header[i] != LIRO_HDR[i]) {
            emit_simple(logfd, "s3a_liro_bad");
            sys_close(fd);
            if (logfd >= 0) sys_close(logfd);
            return -2;
        }
    }

    scan_timing(fd, logfd);
    scan_stagea(fd, logfd);
    dump_vtable(fd, logfd, "s3a_vt1", VT1_PA, VT1_SIZE);
    dump_vtable(fd, logfd, "s3a_vt2", VT2_PA, VT2_SIZE);
    scan_bss(fd, logfd);
    dump_rawblk(fd, logfd);
    emit_simple(logfd, "s3a_done");

    sys_close(fd);
    if (logfd >= 0) sys_close(logfd);
    return 0;
}
