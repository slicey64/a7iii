/*
 * RouteFStage3A.mod: guarded Route-F Stage 3A (3456x2304, zero Standby edits).
 *
 * The lifecycle entry follows the supplied SMOD v2 ABI:
 *     int route_f_stage3a_life(int on)
 *
 * ON validates the live state before writing. It patches the 12 retained
 * st=4 firmware words (0x08700f00 -> 0x09000d80), writes and verifies the
 * Slot-2 stub (0x64695d00), the Path-A ValidSizeX/Y wrapper (0x64695e40),
 * and the Stage-3 ImolaCreateCh queue-rewrite stub + trampolines (0x64695f00),
 * then publishes all 7 .data pointers (vt_sfmc_timing[2,5,14], st3cch[6,7],
 * st3vsy[6,7]) and patches the 8-byte GetPictureSize enum-3 pair in libmpr.so
 * (0x85d7d4..0x85d7db).
 *
 * OFF restores all 7 .data pointers first, logs w0..w23 from 0x64695e00..3c
 * and 0x64696000..1c without modifying scratch, clears the 3 code blobs, and
 * restores the 12 .rodata words and libmpr.so.
 *
 * [Inferred] This module leaves DMM idx-4, Slot 1, and 0x63e08b3c/4c stock so
 * Standby Live View is undisturbed during the height > 2160 test.
 */

#include <stdint.h>

typedef uint32_t u32;
typedef uint8_t u8;

#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 64
#define O_APPEND 1024
#define O_SYNC 0x101000

#define PROT_READ 1
#define PROT_WRITE 2
#define PROT_EXEC 4

#define NR_read 3
#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_mprotect 125
#define NR_pread64 180
#define NR_pwrite64 181
#define NR_cacheflush 0xf0002u

#define PHYS_DELTA 0x60000000u
#define AVCAM_PHYS 0x035c6000u
#define G3C_PHYS 0x0433ccacu

#define SLOT2_PA 0x04695d00u
#define PATHA_PA 0x04695e40u
#define QUEUE_PA 0x04695f00u
#define SCRATCH_PA 0x04695e00u
#define ST3SCR_PA 0x04696000u
#define ZERO_CHECK_LEN 0x320u

#define SLOT2_WORDS 22u
#define PATHA_WORDS 45u
#define QUEUE_WORDS 50u
#define MAX_CODE_BYTES (QUEUE_WORDS * 4u)
#define N_RODATA 12u
#define N_VTSLOTS 7u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

typedef struct {
    u32 pa;
    u32 stock;
    u32 target;
} word_patch;

static const u8 LIRO_HDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

/*
 * [Proven-from-firmware] 12 retained st=4 words in 4.04 av-cam.bin (3840x2160 -> 3456x2304).
 */
static const word_patch RODATA[N_RODATA] = {
    {0x03e34058u, 0x08700f00u, 0x09000d80u},
    {0x03e340bcu, 0x08700f00u, 0x09000d80u},
    {0x03e34120u, 0x08700f00u, 0x09000d80u},
    {0x03e34184u, 0x08700f00u, 0x09000d80u},
    {0x03e341e8u, 0x08700f00u, 0x09000d80u},
    {0x03e3424cu, 0x08700f00u, 0x09000d80u},
    {0x03e389f0u, 0x08700f00u, 0x09000d80u},
    {0x03e38a18u, 0x08700f00u, 0x09000d80u},
    {0x03e38a40u, 0x08700f00u, 0x09000d80u},
    {0x03e38a68u, 0x08700f00u, 0x09000d80u},
    {0x03e38a90u, 0x08700f00u, 0x09000d80u},
    {0x03e38ab8u, 0x08700f00u, 0x09000d80u},
};

/*
 * [Proven-from-firmware] 7 .data dispatch pointers in av-cam.bin:
 * vt_sfmc_timing[2, 5, 14] + st3cch[6, 7] + st3vsy[6, 7].
 */
static const word_patch VTSLOTS[N_VTSLOTS] = {
    {0x046a8650u, 0x636b12e5u, 0x64695d01u}, /* vt_sfmc_timing[2] */
    {0x046a865cu, 0x636b17adu, 0x64695e41u}, /* vt_sfmc_timing[5] -> slot5_wrap */
    {0x046a8680u, 0x636b199du, 0x64695e4du}, /* vt_sfmc_timing[14] -> slot14_wrap */
    {0x04717b58u, 0x63d56f21u, 0x64695f01u}, /* st3cch[6] -> tramp_cch6 */
    {0x04717b64u, 0x63d56f3du, 0x64695f15u}, /* st3cch[7] -> tramp_cch7 */
    {0x04717978u, 0x63d5702du, 0x64695f29u}, /* st3vsy[6] -> tramp_vsy6 */
    {0x04717984u, 0x63d57049u, 0x64695f3du}, /* st3vsy[7] -> tramp_vsy7 */
};

/*
 * Slot-2 stub at VA 0x64695d00 (88 B): rewrites [r1+4]+0x38 0x08700f00 -> 0x09000d80,
 * magic 0x133757a3, logs w0..w7 to 0x64695e00, chains to 0x636b12e5.
 */
static const u32 STAGE3A_SLOT2_STUB[SLOT2_WORDS] = {
    0x4a12b41cu, 0x60134b12u, 0xf1036853u, 0x60530301u,
    0x60d16090u, 0xe010f8c2u, 0x7d0bb1a1u, 0x684b6153u,
    0xb17b6193u, 0xf5b48f1cu, 0xd1096f70u, 0xf5b48f5cu,
    0xd1056f07u, 0x6458f44fu, 0xf44f871cu, 0x875c6410u,
    0x61d46b9cu, 0xf8dfbc1cu, 0xbf00f00cu, 0x64695e00u,
    0x133757a3u, 0x636b12e5u,
};

/*
 * Path-A ValidSizeX/Y wrapper at VA 0x64695e40 (180 B):
 *   slot5_wrap  @ 0x64695e41 (+0x00) -> blx 0x636b17ad
 *   slot14_wrap @ 0x64695e4d (+0x0c) -> blx 0x636b199d
 * Scopes *(u32*)(P + 0x9c) = 0x09000d80 strictly to the call when P != 0,
 * *(u8*)(P + 0x78) != 0, and *(u32*)(P + 0x9c) == 0x08700f00, leaving
 * CanvasSize (P + 0x94) untouched at 0x08700f00, then restores 0x08700f00.
 * Latches w8..w15 at 0x64695e20..0x64695e3c.
 */
static const u32 STAGE3A_PATHA_WRAPPER[PATHA_WORDS] = {
    0x41f0e92du, 0x4d262400u, 0xbf00e004u, 0x41f0e92du,
    0x4d242404u, 0x59374e24u, 0x51371c7fu, 0xf8d02400u,
    0x6977c010u, 0xd1012f00u, 0xc008f8c6u, 0x0f00f1bcu,
    0xf89cd026u, 0xf89c7078u, 0xf8d680b8u, 0xf1bee014u,
    0xd10b0f00u, 0xf8867637u, 0xf8dc8019u, 0xf8c68094u,
    0xf8dc800cu, 0xf8c6809cu, 0xe0018010u, 0x809cf8dcu,
    0x4f12b177u, 0xd10b45b8u, 0xf8cc4f11u, 0xf8dc709cu,
    0xf8d6709cu, 0xf1bee014u, 0xd1000f00u, 0x46646177u,
    0xb15447a8u, 0xf8c44f09u, 0xf8d4709cu, 0xf8d6709cu,
    0xf1bee01cu, 0xd1000f00u, 0xe8bd61f7u, 0xbf0081f0u,
    0x636b17adu, 0x636b199du, 0x64695e20u, 0x08700f00u,
    0x09000d80u,
};

/*
 * Stage-3 ImolaCreateCh queue-rewrite helper + 4 trampolines at VA 0x64695f00 (200 B):
 *   tramp_cch6 @ 0x64695f01 (+0x00) -> 0x63d56f21
 *   tramp_cch7 @ 0x64695f15 (+0x14) -> 0x63d56f3d
 *   tramp_vsy6 @ 0x64695f29 (+0x28) -> 0x63d5702d
 *   tramp_vsy7 @ 0x64695f3d (+0x3c) -> 0x63d57049
 * Guards r0!=0, M=*(u32*)r0!=0, Q=M+0xb8c0, count in {1,2}, ridx<=1, elem!=0,
 * *(u8*)(elem+4)==0, *(u32*)(elem+0x10) in {0x08700f00, 0x08700d80} -> 0x09000d80.
 * Logs w16..w23 to 0x64696000..0x6469601c (st3scr). Zero FP/SIMD.
 */
static const u32 STAGE3A_QUEUE_STUB[QUEUE_WORDS] = {
    0x2400b51fu, 0xf824f000u, 0x401fe8bdu, 0xf000f8dfu, 0x63d56f21u,
    0x2401b51fu, 0xf81af000u, 0x401fe8bdu, 0xf000f8dfu, 0x63d56f3du,
    0x2402b51fu, 0xf810f000u, 0x401fe8bdu, 0xf000f8dfu, 0x63d5702du,
    0x2403b51fu, 0xf806f000u, 0x401fe8bdu, 0xf000f8dfu, 0x63d57049u,
    0x4a194918u, 0x684a600au, 0x604a1c52u, 0x7a1a190bu, 0xd2012affu,
    0x721a1c52u, 0x6802b318u, 0xb30260cau, 0x03c0f64bu, 0x681318d2u,
    0x2b011e5bu, 0x6893d819u, 0xd8162b01u, 0x0283eb02u, 0x610a68d2u,
    0x7913b18au, 0xd10e2b00u, 0x614b6913u, 0x42a34c08u, 0x4c08d002u,
    0xd10642a3u, 0x61144c07u, 0x618b6913u, 0x1c5b69cbu, 0x477061cbu,
    0x64696000u, 0x133757a3u, 0x08700f00u, 0x08700d80u, 0x09000d80u,
};

INLINE long sc3(long nr, long a, long b, long c)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory", "cc");
    return r0;
}

INLINE long sc6(long nr, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0"
                     : "+r"(r0)
                     : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
                     : "memory", "cc");
    return r0;
}

INLINE long sys_open(const char *path, long flags, long mode)
{
    return sc3(NR_open, (long)path, flags, mode);
}

INLINE long sys_close(long fd)
{
    return sc3(NR_close, fd, 0, 0);
}

INLINE int sys_write_all(long fd, const char *buffer, u32 count)
{
    u32 done = 0;
    while (done < count) {
        long n = sc3(NR_write, fd, (long)(buffer + done), (long)(count - done));
        if (n <= 0 || (u32)n > count - done) return -1;
        done += (u32)n;
    }
    return 0;
}

INLINE int pread_exact(long fd, u32 pa, void *buffer, u32 count)
{
    u8 *dst = (u8 *)buffer;
    u32 done = 0;
    while (done < count) {
        u32 left = count - done;
        long n = sc6(NR_pread64, fd, (long)(dst + done), (long)left,
                     0, (long)(pa + done), 0);
        if (n <= 0 || (u32)n > left) return -1;
        done += (u32)n;
    }
    return 0;
}

INLINE int pwrite_exact(long fd, u32 pa, const void *buffer, u32 count)
{
    const u8 *src = (const u8 *)buffer;
    u32 done = 0;
    while (done < count) {
        u32 left = count - done;
        long n = sc6(NR_pwrite64, fd, (long)(src + done), (long)left,
                     0, (long)(pa + done), 0);
        if (n <= 0 || (u32)n > left) return -1;
        done += (u32)n;
    }
    return 0;
}

INLINE u32 load_u32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

INLINE void store_u32(u8 *p, u32 value)
{
    p[0] = (u8)value;
    p[1] = (u8)(value >> 8);
    p[2] = (u8)(value >> 16);
    p[3] = (u8)(value >> 24);
}

INLINE int bytes_equal(const u8 *a, const u8 *b, u32 n)
{
    for (u32 i = 0; i < n; i++) if (a[i] != b[i]) return 0;
    return 1;
}

INLINE void append_char(char *line, u32 *n, char value)
{
    line[(*n)++] = value;
}

INLINE void append_lit(char *line, u32 *n, const char *value)
{
    while (*value) line[(*n)++] = *value++;
}

INLINE void append_hex(char *line, u32 *n, u32 value)
{
    static const char digits[] = "0123456789abcdef";
    for (int shift = 28; shift >= 0; shift -= 4)
        line[(*n)++] = digits[(value >> (u32)shift) & 0x0fu];
}

NOINLINE void log_line(long logfd, const char *text)
{
    if (logfd < 0) return;
    char line[224];
    u32 n = 0;
    append_lit(line, &n, text);
    append_char(line, &n, '\n');
    (void)sys_write_all(logfd, line, n);
}

NOINLINE void log_value(long logfd, const char *text, u32 value)
{
    if (logfd < 0) return;
    char line[96];
    u32 n = 0;
    append_lit(line, &n, text);
    append_hex(line, &n, value);
    append_char(line, &n, '\n');
    (void)sys_write_all(logfd, line, n);
}

NOINLINE void log_scratch_block(long logfd, const char *prefix, const u32 words[8], u32 base_idx)
{
    if (logfd < 0) return;
    char line[224];
    u32 n = 0;
    append_lit(line, &n, prefix);
    for (u32 i = 0; i < 8u; i++) {
        u32 idx = base_idx + i;
        append_lit(line, &n, " w");
        if (idx >= 10u) append_char(line, &n, (char)('0' + (idx / 10u)));
        append_char(line, &n, (char)('0' + (idx % 10u)));
        append_char(line, &n, '=');
        append_hex(line, &n, words[i]);
    }
    append_char(line, &n, '\n');
    (void)sys_write_all(logfd, line, n);
}

INLINE int read_word(long fd, u32 pa, u32 *value)
{
    u8 bytes[4];
    if (pread_exact(fd, pa, bytes, sizeof(bytes)) < 0) return -1;
    *value = load_u32(bytes);
    return 0;
}

INLINE int write_word(long fd, u32 pa, u32 value)
{
    u8 bytes[4];
    store_u32(bytes, value);
    return pwrite_exact(fd, pa, bytes, sizeof(bytes));
}

NOINLINE int write_verified(long fd, u32 pa, const u8 *want, u32 count)
{
    u8 readback[MAX_CODE_BYTES];
    if (count > sizeof(readback)) return -1;
    if (pwrite_exact(fd, pa, want, count) < 0) return -1;
    if (pread_exact(fd, pa, readback, count) < 0 || !bytes_equal(readback, want, count))
        return -1;
    return 0;
}

INLINE int read_liro(long fd)
{
    u8 header[16];
    return pread_exact(fd, AVCAM_PHYS, header, sizeof(header)) == 0 &&
           bytes_equal(header, LIRO_HDR, sizeof(header));
}

/* ---- Streaming /proc/self/maps parser ---- */
INLINE int is_space(char c)
{
    return c == ' ' || c == '\t';
}

INLINE int hex_digit(char c)
{
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') ||
           (c >= 'A' && c <= 'F');
}

INLINE u32 hex_value(char c)
{
    if (c >= '0' && c <= '9') return (u32)(c - '0');
    if (c >= 'a' && c <= 'f') return (u32)(c - 'a' + 10);
    return (u32)(c - 'A' + 10);
}

INLINE int parse_hex_token(const char *line, u32 len, u32 *pos, char stop, u32 *out)
{
    u32 p = *pos;
    while (p < len && is_space(line[p])) p++;
    u32 value = 0;
    u32 count = 0;
    while (p < len && hex_digit(line[p])) {
        if (count == 8u) return 0;
        value = (value << 4) | hex_value(line[p]);
        p++;
        count++;
    }
    if (!count || (stop && (p >= len || line[p] != stop))) return 0;
    if (stop) p++;
    *pos = p;
    *out = value;
    return 1;
}

INLINE int parse_maps_prefix(const char *line, u32 len, u32 *start, u32 *end,
                             u32 *pgoff, int *is_rx)
{
    u32 pos = 0;
    u32 st = 0, en = 0, pg = 0;
    if (!parse_hex_token(line, len, &pos, '-', &st) ||
        !parse_hex_token(line, len, &pos, ' ', &en)) return -1;
    while (pos < len && is_space(line[pos])) pos++;
    u32 perms = pos;
    while (pos < len && !is_space(line[pos])) pos++;
    if (pos - perms < 3u || pos >= len) return -1;
    int rx = line[perms] == 'r' && line[perms + 1u] == '-' && line[perms + 2u] == 'x';
    if (!parse_hex_token(line, len, &pos, 0, &pg) || en <= st) return -1;
    *start = st;
    *end = en;
    *pgoff = pg;
    *is_rx = rx;
    return 0;
}

INLINE int resolve_libmpr_offset(u32 start, u32 end, u32 pgoff, u32 off, u32 *va)
{
    if (off < pgoff || end <= start) return 0;
    u32 span = end - start;
    u32 delta = off - pgoff;
    if (delta > span || 8u > span - delta) return 0;
    u32 address = start + delta;
    if (address < start || address > 0xffffffffu - 8u || address + 8u > end) return 0;
    *va = address;
    return 1;
}

INLINE int maps_finish_line(const char *prefix, u32 prefix_len, int name_match,
                            u32 *resolved, u32 *found, int *saw_libmpr,
                            int *saw_rx, int *bad)
{
    if (!name_match) return 0;
    *saw_libmpr = 1;
    u32 start = 0, end = 0, pgoff = 0;
    int rx = 0;
    if (parse_maps_prefix(prefix, prefix_len, &start, &end, &pgoff, &rx) < 0) {
        *bad = 1;
        return 0;
    }
    if (!rx) return 0;
    *saw_rx = 1;
    u32 va = 0;
    if (resolve_libmpr_offset(start, end, pgoff, 0x85d7d4u, &va)) {
        if ((*found & 1u) && resolved[0] != va) *bad = 1;
        resolved[0] = va;
        *found |= 1u;
    }
    return 0;
}

/* 0 absent, 1 resolved, -1 maps I/O failure, -2 malformed/unresolved/ambiguous. */
NOINLINE int find_libmpr_self(u32 *vaddr)
{
    static const char name[] = "libmpr.so";
    long fd = sys_open("/proc/self/maps", O_RDONLY, 0);
    if (fd < 0) return -1;

    char chunk[256];
    char prefix[128];
    u32 prefix_len = 0;
    u32 field = 0;
    u32 name_pos = 0;
    u32 resolved[1] = {0};
    u32 found = 0;
    int saw_libmpr = 0;
    int in_token = 0;
    int in_path = 0;
    int saw_name = 0;
    int saw_rx = 0;
    int bad = 0;
    int read_error = 0;
    int overlong_prefix = 0;

    for (;;) {
        long amount = sc3(NR_read, fd, (long)chunk, (long)sizeof(chunk));
        if (amount < 0 || (u32)amount > sizeof(chunk)) {
            read_error = 1;
            break;
        }
        if (amount == 0) break;
        for (u32 i = 0; i < (u32)amount; i++) {
            char c = chunk[i];
            if (c == '\n') {
                (void)maps_finish_line(prefix, prefix_len, saw_name, resolved,
                                       &found, &saw_libmpr, &saw_rx, &bad);
                prefix_len = 0;
                field = 0;
                name_pos = 0;
                in_token = 0;
                in_path = 0;
                saw_name = 0;
                overlong_prefix = 0;
                continue;
            }

            if (!overlong_prefix) {
                if (prefix_len < sizeof(prefix)) prefix[prefix_len++] = c;
                else overlong_prefix = 1;
            }

            if (is_space(c)) {
                if (in_token) {
                    in_token = 0;
                    if (field < 0xffffffffu) field++;
                    if (field >= 5u) in_path = 1;
                }
                continue;
            }

            if (!in_token) {
                in_token = 1;
                if (field >= 5u) in_path = 1;
            }
            if (in_path && !saw_name) {
                if (c == name[name_pos]) {
                    name_pos++;
                    if (name[name_pos] == '\0') {
                        saw_name = 1;
                        name_pos = 0;
                    }
                } else {
                    name_pos = (c == name[0]) ? 1u : 0u;
                }
            }
        }
    }
    sys_close(fd);
    if (read_error) return -1;
    if (bad) return -2;
    if (!saw_libmpr) return 0;
    if (!saw_rx || found != 1u) return -2;
    *vaddr = resolved[0];
    return 1;
}

INLINE void libmpr_read_bytes(u32 vaddr, u8 bytes[8])
{
    volatile const u8 *p = (volatile const u8 *)vaddr;
    for (u32 i = 0; i < 8u; i++) bytes[i] = p[i];
}

NOINLINE int libmpr_patch8(u32 vaddr, const u8 want[8])
{
    u32 page = vaddr & ~0xfffu;
    volatile u8 *p = (volatile u8 *)vaddr;
    if (sc3(NR_mprotect, (long)page, 0x1000, PROT_READ | PROT_WRITE | PROT_EXEC) < 0)
        return -1;
    for (u32 i = 0; i < 8u; i++) p[i] = want[i];
    int flush_failed = sc3(NR_cacheflush, (long)vaddr, (long)(vaddr + 8u), 0) < 0;
    int rx_failed = sc3(NR_mprotect, (long)page, 0x1000, PROT_READ | PROT_EXEC) < 0;
    if (flush_failed) return -2;
    if (rx_failed) return -3;
    for (u32 i = 0; i < 8u; i++) if (p[i] != want[i]) return -4;
    return 0;
}

NOINLINE int libmpr_apply(long logfd, u32 vaddr, const u8 old[8], const u8 want[8])
{
    static const u8 STOCK[8] = {0x70, 0x63, 0x0b, 0x80, 0x4f, 0xf4, 0x07, 0x63};
    static const u8 TARGET[8] = {0x58, 0x63, 0x0b, 0x80, 0x4f, 0xf4, 0x10, 0x63};
    u8 cur[8];
    if (!bytes_equal(old, STOCK, 8) && !bytes_equal(old, TARGET, 8)) {
        log_value(logfd, "rfs3a_libmpr_unexpected ", vaddr);
        return -1;
    }
    libmpr_read_bytes(vaddr, cur);
    if (bytes_equal(cur, want, 8)) return 0;
    if (!bytes_equal(cur, old, 8)) {
        log_value(logfd, "rfs3a_libmpr_changed ", vaddr);
        return -1;
    }
    int patched = libmpr_patch8(vaddr, want);
    if (patched == 0) return 0;
    log_value(logfd, "rfs3a_libmpr_patch_err ", (u32)(-patched));
    (void)libmpr_patch8(vaddr, old);
    return -1;
}

NOINLINE int rollback_write(long fd, long logfd, u32 pa, const u8 *old, u32 count)
{
    u8 check[MAX_CODE_BYTES];
    if (count > sizeof(check) || pwrite_exact(fd, pa, old, count) < 0 ||
        pread_exact(fd, pa, check, count) < 0 || !bytes_equal(check, old, count)) {
        log_value(logfd, "rfs3a_rollback_fail ", pa);
        return -1;
    }
    return 0;
}

NOINLINE void rollback_on(long fd, long logfd, const u32 old_rows[N_RODATA],
                        const u32 old_vt[N_VTSLOTS],
                        const u8 row_written[N_RODATA], int slot2_written,
                        int patha_written, int queue_written,
                        const u8 vt_written[N_VTSLOTS])
{
    u8 zeros[MAX_CODE_BYTES];
    for (u32 i = 0; i < sizeof(zeros); i++) zeros[i] = 0;
    for (int i = (int)N_VTSLOTS - 1; i >= 0; i--) {
        if (!vt_written[i]) continue;
        u8 vt_bytes[4];
        store_u32(vt_bytes, old_vt[i]);
        (void)rollback_write(fd, logfd, VTSLOTS[i].pa, vt_bytes, 4);
    }
    if (queue_written) (void)rollback_write(fd, logfd, QUEUE_PA, zeros, QUEUE_WORDS * 4u);
    if (patha_written) (void)rollback_write(fd, logfd, PATHA_PA, zeros, PATHA_WORDS * 4u);
    if (slot2_written) (void)rollback_write(fd, logfd, SLOT2_PA, zeros, SLOT2_WORDS * 4u);
    for (int i = (int)N_RODATA - 1; i >= 0; i--) {
        if (!row_written[i]) continue;
        u8 row_bytes[4];
        store_u32(row_bytes, old_rows[i]);
        (void)rollback_write(fd, logfd, RODATA[i].pa, row_bytes, 4);
    }
    log_line(logfd, "rfs3a_rollback");
}

NOINLINE int check_stub_words(long fd, long logfd, u32 pa, const u32 *words, u32 nwords,
                              const char *read_err, const char *bad_err)
{
    u8 readback[MAX_CODE_BYTES];
    u32 count = nwords * 4u;
    if (count > sizeof(readback) || pread_exact(fd, pa, readback, count) < 0) {
        log_line(logfd, read_err);
        return -1;
    }
    for (u32 i = 0; i < nwords; i++) {
        if (load_u32(readback + i * 4u) != words[i]) {
            log_line(logfd, bad_err);
            return -2;
        }
    }
    return 0;
}

NOINLINE int write_code_words(long fd, u32 pa, const u32 *words, u32 nwords)
{
    u8 buf[MAX_CODE_BYTES];
    u32 count = nwords * 4u;
    if (count > sizeof(buf)) return -1;
    for (u32 i = 0; i < nwords; i++) store_u32(buf + i * 4u, words[i]);
    return write_verified(fd, pa, buf, count);
}

NOINLINE int route_on(long fd, long logfd)
{
    u8 g3c = 0xffu;
    if (pread_exact(fd, G3C_PHYS, &g3c, 1) < 0) {
        log_line(logfd, "rfs3a_g3c_read_err");
        return -3;
    }
    if (g3c != 0) {
        log_value(logfd, "rfs3a_g3c_nonzero ", g3c);
        return -4;
    }

    u32 libmpr_va = 0;
    int libmpr_state = find_libmpr_self(&libmpr_va);
    if (libmpr_state < 0) {
        log_value(logfd, "rfs3a_maps_bad ", (u32)(-libmpr_state));
        return -5;
    }
    static const u8 LIBMPR_STOCK[8] = {0x70, 0x63, 0x0b, 0x80, 0x4f, 0xf4, 0x07, 0x63};
    static const u8 LIBMPR_TARGET[8] = {0x58, 0x63, 0x0b, 0x80, 0x4f, 0xf4, 0x10, 0x63};
    u8 old_libmpr[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    int libmpr_target = 1;
    if (libmpr_state == 1) {
        libmpr_read_bytes(libmpr_va, old_libmpr);
        if (!bytes_equal(old_libmpr, LIBMPR_STOCK, 8) &&
            !bytes_equal(old_libmpr, LIBMPR_TARGET, 8)) {
            log_value(logfd, "rfs3a_libmpr_unexpected ", libmpr_va);
            return -6;
        }
        libmpr_target = bytes_equal(old_libmpr, LIBMPR_TARGET, 8);
    }

    u32 old_rows[N_RODATA];
    u8 row_target[N_RODATA];
    u8 row_written[N_RODATA];
    for (u32 i = 0; i < N_RODATA; i++) {
        row_written[i] = 0;
        if (read_word(fd, RODATA[i].pa, &old_rows[i]) < 0) {
            log_value(logfd, "rfs3a_rodata_read_err ", i);
            return -7;
        }
        if (old_rows[i] != RODATA[i].stock && old_rows[i] != RODATA[i].target) {
            log_value(logfd, "rfs3a_rodata_unexpected ", RODATA[i].pa + PHYS_DELTA);
            return -8;
        }
        row_target[i] = (u8)(old_rows[i] == RODATA[i].target);
    }

    u32 old_vt[N_VTSLOTS];
    u8 vt_target[N_VTSLOTS];
    u8 vt_written[N_VTSLOTS];
    int all_vt_stock = 1;
    int all_vt_target = 1;
    for (u32 i = 0; i < N_VTSLOTS; i++) {
        vt_written[i] = 0;
        if (read_word(fd, VTSLOTS[i].pa, &old_vt[i]) < 0) {
            log_value(logfd, "rfs3a_vt_read_err ", i);
            return -9;
        }
        if (old_vt[i] != VTSLOTS[i].stock && old_vt[i] != VTSLOTS[i].target) {
            log_value(logfd, "rfs3a_vt_unexpected ", old_vt[i]);
            return -10;
        }
        vt_target[i] = (u8)(old_vt[i] == VTSLOTS[i].target);
        if (vt_target[i]) all_vt_stock = 0;
        else all_vt_target = 0;
    }
    if (!all_vt_stock && !all_vt_target) {
        log_line(logfd, "rfs3a_vt_mixed");
        return -11;
    }

    if (all_vt_stock) {
        u8 zero_chunk[32];
        for (u32 offset = 0; offset < ZERO_CHECK_LEN; offset += sizeof(zero_chunk)) {
            if (pread_exact(fd, SLOT2_PA + offset, zero_chunk, sizeof(zero_chunk)) < 0) {
                log_line(logfd, "rfs3a_zero_check_read_err");
                return -13;
            }
            for (u32 i = 0; i < sizeof(zero_chunk); i++) {
                if (zero_chunk[i] != 0) {
                    log_value(logfd, "rfs3a_stub_window_dirty ", SLOT2_PA + offset + i);
                    return -14;
                }
            }
        }
    } else {
        int r1 = check_stub_words(fd, logfd, SLOT2_PA, STAGE3A_SLOT2_STUB, SLOT2_WORDS,
                                  "rfs3a_slot2_read_err", "rfs3a_active_slot2_bad");
        if (r1 < 0) return r1 == -1 ? -15 : -16;
        int r2 = check_stub_words(fd, logfd, PATHA_PA, STAGE3A_PATHA_WRAPPER, PATHA_WORDS,
                                  "rfs3a_patha_read_err", "rfs3a_active_patha_bad");
        if (r2 < 0) return r2 == -1 ? -15 : -16;
        int r3 = check_stub_words(fd, logfd, QUEUE_PA, STAGE3A_QUEUE_STUB, QUEUE_WORDS,
                                  "rfs3a_queue_read_err", "rfs3a_active_queue_bad");
        if (r3 < 0) return r3 == -1 ? -15 : -16;
    }

    int rows_all_target = 1;
    for (u32 i = 0; i < N_RODATA; i++) if (!row_target[i]) rows_all_target = 0;
    if (all_vt_target) {
        if (rows_all_target && libmpr_target) {
            log_line(logfd, "rfs3a_already_on");
            return 0;
        }
        log_line(logfd, "rfs3a_active_incomplete");
        return -17;
    }

    for (u32 i = 0; i < N_RODATA; i++) {
        if (row_target[i]) continue;
        u8 want[4];
        store_u32(want, RODATA[i].target);
        row_written[i] = 1;
        if (write_verified(fd, RODATA[i].pa, want, 4) < 0) {
            log_value(logfd, "rfs3a_rodata_write_err ", RODATA[i].pa + PHYS_DELTA);
            rollback_on(fd, logfd, old_rows, old_vt, row_written, 0, 0, 0, vt_written);
            return -18;
        }
    }

    int slot2_written = 1, patha_written = 0, queue_written = 0;
    if (write_code_words(fd, SLOT2_PA, STAGE3A_SLOT2_STUB, SLOT2_WORDS) < 0) {
        log_line(logfd, "rfs3a_slot2_write_err");
        rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
        return -22;
    }
    patha_written = 1;
    if (write_code_words(fd, PATHA_PA, STAGE3A_PATHA_WRAPPER, PATHA_WORDS) < 0) {
        log_line(logfd, "rfs3a_patha_write_err");
        rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
        return -22;
    }
    queue_written = 1;
    if (write_code_words(fd, QUEUE_PA, STAGE3A_QUEUE_STUB, QUEUE_WORDS) < 0) {
        log_line(logfd, "rfs3a_queue_write_err");
        rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
        return -22;
    }

    for (u32 i = 0; i < N_RODATA; i++) {
        u32 value = 0;
        if (read_word(fd, RODATA[i].pa, &value) < 0 || value != RODATA[i].target) {
            log_value(logfd, "rfs3a_rodata_verify_err ", RODATA[i].pa + PHYS_DELTA);
            rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
            return -23;
        }
    }
    if (check_stub_words(fd, logfd, SLOT2_PA, STAGE3A_SLOT2_STUB, SLOT2_WORDS,
                         "rfs3a_slot2_verify_err", "rfs3a_slot2_verify_err") < 0 ||
        check_stub_words(fd, logfd, PATHA_PA, STAGE3A_PATHA_WRAPPER, PATHA_WORDS,
                         "rfs3a_patha_verify_err", "rfs3a_patha_verify_err") < 0 ||
        check_stub_words(fd, logfd, QUEUE_PA, STAGE3A_QUEUE_STUB, QUEUE_WORDS,
                         "rfs3a_queue_verify_err", "rfs3a_queue_verify_err") < 0) {
        rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
        return -25;
    }

    for (u32 i = 0; i < N_VTSLOTS; i++) {
        u32 verify_word = 0;
        vt_written[i] = 1;
        if (write_word(fd, VTSLOTS[i].pa, VTSLOTS[i].target) < 0 ||
            read_word(fd, VTSLOTS[i].pa, &verify_word) < 0 ||
            verify_word != VTSLOTS[i].target) {
            log_value(logfd, "rfs3a_vt_write_err ", i);
            rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
            return -26;
        }
    }

    g3c = 0xffu;
    if (pread_exact(fd, G3C_PHYS, &g3c, 1) < 0 || g3c != 0) {
        log_line(logfd, "rfs3a_g3c_postwrite_bad");
        rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
        return -27;
    }

    if (libmpr_state == 1 && libmpr_apply(logfd, libmpr_va, old_libmpr, LIBMPR_TARGET) < 0) {
        rollback_on(fd, logfd, old_rows, old_vt, row_written, slot2_written, patha_written, queue_written, vt_written);
        return -28;
    }

    log_line(logfd, "rfs3a_on");
    if (libmpr_state == 0) {
        log_line(logfd, "libmpr_not_in_self");
        return 1;
    }
    return 0;
}

NOINLINE int restore_word(long fd, long logfd, u32 pa, u32 stock, u32 target)
{
    u32 current = 0;
    if (read_word(fd, pa, &current) < 0) {
        log_value(logfd, "rfs3a_off_read_err ", pa);
        return -1;
    }
    if (current == stock) return 0;
    if (current != target) {
        log_value(logfd, "rfs3a_off_unexpected ", pa);
        return -1;
    }
    u8 bytes[4];
    store_u32(bytes, stock);
    if (write_verified(fd, pa, bytes, 4) < 0) {
        log_value(logfd, "rfs3a_off_write_err ", pa);
        return -1;
    }
    return 0;
}

NOINLINE int clear_code_off(long fd, long logfd, u32 pa, const u32 *words, u32 nwords,
                            const char *read_err, const char *bad_err, const char *write_err)
{
    u32 count = nwords * 4u;
    u8 current[MAX_CODE_BYTES];
    if (count > sizeof(current)) return -1;
    if (pread_exact(fd, pa, current, count) < 0) {
        log_line(logfd, read_err);
        return -1;
    }
    int all_zero = 1;
    for (u32 i = 0; i < count; i++) {
        if (current[i] != 0) {
            all_zero = 0;
            break;
        }
    }
    if (all_zero) return 0;
    for (u32 i = 0; i < nwords; i++) {
        if (load_u32(current + i * 4u) != words[i]) {
            log_line(logfd, bad_err);
            return -1;
        }
    }
    for (u32 i = 0; i < count; i++) current[i] = 0;
    if (write_verified(fd, pa, current, count) < 0) {
        log_line(logfd, write_err);
        return -1;
    }
    return 0;
}

NOINLINE int log_scratch_range(long fd, long logfd, u32 pa, const char *prefix,
                               u32 base_idx, const char *err_msg)
{
    u8 bytes[32];
    u32 words[8];
    if (pread_exact(fd, pa, bytes, sizeof(bytes)) < 0) {
        log_line(logfd, err_msg);
        return -1;
    }
    for (u32 i = 0; i < 8u; i++) words[i] = load_u32(bytes + i * 4u);
    log_scratch_block(logfd, prefix, words, base_idx);
    return 0;
}

NOINLINE int route_off(long fd, long logfd)
{
    for (int i = (int)N_VTSLOTS - 1; i >= 0; i--) {
        u32 vt = 0;
        if (read_word(fd, VTSLOTS[i].pa, &vt) < 0) {
            log_value(logfd, "rfs3a_off_vt_read_err ", (u32)i);
            return -30;
        }
        if (vt == VTSLOTS[i].target) {
            if (write_word(fd, VTSLOTS[i].pa, VTSLOTS[i].stock) < 0 ||
                read_word(fd, VTSLOTS[i].pa, &vt) < 0 || vt != VTSLOTS[i].stock) {
                log_value(logfd, "rfs3a_off_vt_restore_err ", (u32)i);
                return -31;
            }
        } else if (vt != VTSLOTS[i].stock) {
            log_value(logfd, "rfs3a_off_vt_unexpected ", vt);
            return -32;
        }
    }
    log_line(logfd, "rfs3a_vt_off");

    int failed = 0;
    static const u8 LIBMPR_STOCK[8] = {0x70, 0x63, 0x0b, 0x80, 0x4f, 0xf4, 0x07, 0x63};
    static const u8 LIBMPR_TARGET[8] = {0x58, 0x63, 0x0b, 0x80, 0x4f, 0xf4, 0x10, 0x63};
    u32 libmpr_va = 0;
    int libmpr_state = find_libmpr_self(&libmpr_va);
    if (libmpr_state == 1) {
        u8 old[8];
        libmpr_read_bytes(libmpr_va, old);
        if (!bytes_equal(old, LIBMPR_STOCK, 8) && !bytes_equal(old, LIBMPR_TARGET, 8)) {
            log_value(logfd, "rfs3a_off_libmpr_unexpected ", libmpr_va);
            failed = 1;
        } else if (libmpr_apply(logfd, libmpr_va, old, LIBMPR_STOCK) < 0) {
            log_line(logfd, "rfs3a_off_libmpr_err");
            failed = 1;
        }
    } else if (libmpr_state == 0) {
        log_line(logfd, "libmpr_not_in_self");
    } else {
        log_value(logfd, "rfs3a_off_maps_bad ", (u32)(-libmpr_state));
        failed = 1;
    }

    if (log_scratch_range(fd, logfd, SCRATCH_PA, "rfs3a_scratch", 0u, "rfs3a_scratch_read_err") < 0 ||
        log_scratch_range(fd, logfd, SCRATCH_PA + 0x20u, "rfs3a_scratch2b", 8u, "rfs3a_scratch_read_err") < 0 ||
        log_scratch_range(fd, logfd, ST3SCR_PA, "rfs3a_st3scr", 16u, "rfs3a_st3scr_read_err") < 0) {
        return -33;
    }

    if (clear_code_off(fd, logfd, SLOT2_PA, STAGE3A_SLOT2_STUB, SLOT2_WORDS,
                       "rfs3a_off_slot2_read_err", "rfs3a_off_slot2_unexpected",
                       "rfs3a_off_slot2_write_err") < 0) failed = 1;
    if (clear_code_off(fd, logfd, PATHA_PA, STAGE3A_PATHA_WRAPPER, PATHA_WORDS,
                       "rfs3a_off_patha_read_err", "rfs3a_off_patha_unexpected",
                       "rfs3a_off_patha_write_err") < 0) failed = 1;
    if (clear_code_off(fd, logfd, QUEUE_PA, STAGE3A_QUEUE_STUB, QUEUE_WORDS,
                       "rfs3a_off_queue_read_err", "rfs3a_off_queue_unexpected",
                       "rfs3a_off_queue_write_err") < 0) failed = 1;
    for (u32 i = 0; i < N_RODATA; i++)
        if (restore_word(fd, logfd, RODATA[i].pa, RODATA[i].stock, RODATA[i].target) < 0)
            failed = 1;

    log_line(logfd, "rfs3a_off");
    if (failed) return -34;
    return (libmpr_state == 0) ? 1 : 0;
}

__attribute__((visibility("default")))
int route_f_stage3a_life(int on)
{
    long logfd = sys_open("/tmp_bt/mods/route_f_stage3a.log",
                          O_WRONLY | O_CREAT | O_APPEND, 0644);
    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        log_line(logfd, "rfs3a_devmem_bad");
        if (logfd >= 0) (void)sys_close(logfd);
        return -1;
    }

    int result;
    if (!read_liro(fd)) {
        log_line(logfd, "rfs3a_liro_bad");
        result = -2;
    } else {
        result = on ? route_on(fd, logfd) : route_off(fd, logfd);
    }

    (void)sys_close(fd);
    if (logfd >= 0) (void)sys_close(logfd);
    return result;
}
