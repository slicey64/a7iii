/*
 * RouteFStage2.mod: guarded width-only Route-F hook and table patch.
 *
 * The lifecycle entry follows the supplied SMOD v2 ABI:
 *     int route_f_stage2_life(int on)
 *
 * ON validates the live state before writing. It patches the 18 selected
 * firmware words and the two Slot-1 descriptor words, writes and verifies the
 * Thumb stub, then publishes the vtable pointer. OFF first restores that
 * pointer, captures scratch without changing it, and restores the patch set.
 *
 * [Inferred] This module only prepares the requested runtime experiment; its
 * offline checks do not establish dispatch reachability or a recording result.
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
#define SLOT1A_PA 0x0433a378u
#define SLOT1B_PA 0x0433a380u
#define VT_SLOT_PA 0x046a8650u
#define ORIG_SLOT 0x636b12e5u
#define STAGE2_ENTRY 0x64695d01u
#define STUB_PA 0x04695d00u
#define SCRATCH_PA 0x04695e00u
#define ZERO_CHECK_LEN 0x140u
#define STUB_BYTES 80u
#define N_RODATA 18u

#define INLINE static __attribute__((always_inline)) inline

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
 * [Proven-from-firmware] These stock words are in the supplied 4.04 av-cam.bin.
 * Evidence: test_route_f_stage2_unicorn.py checks each PA against that image.
 */
static const word_patch RODATA[N_RODATA] = {
    {0x03e34058u, 0x08700f00u, 0x08700cc0u},
    {0x03e340bcu, 0x08700f00u, 0x08700cc0u},
    {0x03e34120u, 0x08700f00u, 0x08700cc0u},
    {0x03e34184u, 0x08700f00u, 0x08700cc0u},
    {0x03e341e8u, 0x08700f00u, 0x08700cc0u},
    {0x03e3424cu, 0x08700f00u, 0x08700cc0u},
    {0x03e389f0u, 0x08700f00u, 0x08700cc0u},
    {0x03e38a18u, 0x08700f00u, 0x08700cc0u},
    {0x03e38a40u, 0x08700f00u, 0x08700cc0u},
    {0x03e38a68u, 0x08700f00u, 0x08700cc0u},
    {0x03e38a90u, 0x08700f00u, 0x08700cc0u},
    {0x03e38ab8u, 0x08700f00u, 0x08700cc0u},
    {0x03de8ed8u, 0x00000f00u, 0x00000cc0u},
    {0x03de8ee0u, 0x00000f00u, 0x00000cc0u},
    {0x03de8f80u, 0x00000f00u, 0x00000cc0u},
    {0x03de8f88u, 0x00000f00u, 0x00000cc0u},
    {0x03de9028u, 0x00000f00u, 0x00000cc0u},
    {0x03de9030u, 0x00000f00u, 0x00000cc0u},
};

/*
 * [Proven-from-firmware] This fixed 80-byte Thumb-2 sequence is the requested
 * Stage-2 stub. Evidence: the disassembly and per-mode Unicorn checks in
 * test_route_f_stage2_unicorn.py.
 */
static const u32 STAGE2_STUB[20] = {
    0x4a10b41cu, /* +00 push {r2, r3, r4}; ldr r2, [pc, #0x40] */
    0x60134b10u, /* +04 ldr r3, [pc, #0x40]; str r3, [r2] */
    0xf1036853u, /* +08 ldr r3, [r2, #4]; add.w r3, r3, #1 */
    0x60530301u, /* +0c add.w r3, r3, #1; str r3, [r2, #4] */
    0x60d16090u, /* +10 str r0, [r2, #8]; str r1, [r2, #0xc] */
    0xe010f8c2u, /* +14 str.w lr, [r2, #0x10] */
    0x7d0bb189u, /* +18 cbz r1, done_stub; ldrb r3, [r1, #0x14] */
    0x684b6153u, /* +1c str r3, [r2, #0x14]; ldr r3, [r1, #4] */
    0xb1636193u, /* +20 str r3, [r2, #0x18]; cbz r3, done_stub */
    0xf5b48f1cu, /* +24 ldrh r4, [r3, #0x38]; cmp.w r4, #0xf00 */
    0xd1066f70u, /* +28 cmp.w r4, #0xf00; bne log_wh */
    0xf5b48f5cu, /* +2c ldrh r4, [r3, #0x3a]; cmp.w r4, #0x870 */
    0xd1026f07u, /* +30 cmp.w r4, #0x870; bne log_wh */
    0x644cf44fu, /* +34 mov.w r4, #0xcc0 */
    0x6b9c871cu, /* +38 strh r4, [r3, #0x38]; log_wh: ldr r4, [r3, #0x38] */
    0xbc1c61d4u, /* +3c str r4, [r2, #0x1c]; done_stub: pop {r2, r3, r4} */
    0xf008f8dfu, /* +40 ldr.w pc, [pc, #8] */
    0x64695e00u, /* +44 scratch VA */
    0x1337c0deu, /* +48 Stage-2 magic */
    0x636b12e5u, /* +4c sfmc_enc_timing::setup, Thumb bit set */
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

/* Linux ARM EABI pread64/pwrite64: r3 is padding, r4:r5 is the 64-bit offset. */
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

INLINE void log_line(long logfd, const char *text)
{
    if (logfd < 0) return;
    char line[224];
    u32 n = 0;
    append_lit(line, &n, text);
    append_char(line, &n, '\n');
    (void)sys_write_all(logfd, line, n);
}

INLINE void log_value(long logfd, const char *text, u32 value)
{
    if (logfd < 0) return;
    char line[96];
    u32 n = 0;
    append_lit(line, &n, text);
    append_hex(line, &n, value);
    append_char(line, &n, '\n');
    (void)sys_write_all(logfd, line, n);
}

INLINE void log_scratch(long logfd, const u32 words[8])
{
    if (logfd < 0) return;
    char line[192];
    u32 n = 0;
    append_lit(line, &n, "rfs2_scratch");
    for (u32 i = 0; i < 8u; i++) {
        append_lit(line, &n, " w");
        append_char(line, &n, (char)('0' + i));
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

INLINE int write_verified(long fd, u32 pa, const u8 *want, u32 count)
{
    u8 readback[STUB_BYTES];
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

/* ---- Streaming /proc/self/maps parser. It retains only the short prefix. --- */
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
    if (delta > span || 4u > span - delta) return 0;
    u32 address = start + delta;
    if (address < start || address > 0xffffffffu - 4u || address + 4u > end) return 0;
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
INLINE int find_libmpr_self(u32 *vaddr)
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

INLINE int libmpr_read_word(u32 vaddr, u8 bytes[4])
{
    volatile const u8 *p = (volatile const u8 *)vaddr;
    for (u32 i = 0; i < 4u; i++) bytes[i] = p[i];
    return 0;
}

INLINE int libmpr_patch(u32 vaddr, const u8 want[4])
{
    u32 page = vaddr & ~0xfffu;
    volatile u8 *p = (volatile u8 *)vaddr;
    if (sc3(NR_mprotect, (long)page, 0x1000, PROT_READ | PROT_WRITE | PROT_EXEC) < 0)
        return -1;
    for (u32 i = 0; i < 4u; i++) p[i] = want[i];
    int flush_failed = sc3(NR_cacheflush, (long)vaddr, (long)(vaddr + 4u), 0) < 0;
    int rx_failed = sc3(NR_mprotect, (long)page, 0x1000, PROT_READ | PROT_EXEC) < 0;
    if (flush_failed) return -2;
    if (rx_failed) return -3;
    for (u32 i = 0; i < 4u; i++) if (p[i] != want[i]) return -4;
    return 0;
}

INLINE int libmpr_restore(u32 vaddr, const u8 old[4])
{
    return libmpr_patch(vaddr, old);
}

INLINE int libmpr_apply(long logfd, u32 vaddr, const u8 old[4], const u8 want[4])
{
    static const u8 STOCK[4] = {0x70, 0x63, 0x0b, 0x80};
    static const u8 TARGET[4] = {0x4c, 0x63, 0x0b, 0x80};
    u8 cur[4];
    if (!bytes_equal(old, STOCK, 4) && !bytes_equal(old, TARGET, 4)) {
        log_value(logfd, "rfs2_libmpr_unexpected ", vaddr);
        return -1;
    }
    libmpr_read_word(vaddr, cur);
    if (bytes_equal(cur, want, 4)) return 0;
    if (!bytes_equal(cur, old, 4)) {
        log_value(logfd, "rfs2_libmpr_changed ", vaddr);
        return -1;
    }
    int patched = libmpr_patch(vaddr, want);
    if (patched == 0) return 0;
    log_value(logfd, "rfs2_libmpr_patch_err ", (u32)(-patched));
    (void)libmpr_restore(vaddr, old);
    return -1;
}

INLINE int rollback_write(long fd, long logfd, u32 pa, const u8 *old, u32 count)
{
    u8 check[STUB_BYTES];
    if (count > sizeof(check) || pwrite_exact(fd, pa, old, count) < 0 ||
        pread_exact(fd, pa, check, count) < 0 || !bytes_equal(check, old, count)) {
        log_value(logfd, "rfs2_rollback_fail ", pa);
        return -1;
    }
    return 0;
}

INLINE void rollback_on(long fd, long logfd, const u32 old_rows[N_RODATA],
                        u32 old_slot1a, u32 old_slot1b, u32 old_vt,
                        const u8 old_stub[STUB_BYTES], const u8 row_written[N_RODATA],
                        int slot1a_written, int slot1b_written,
                        int stub_written, int vt_written)
{
    u8 bytes[STUB_BYTES];
    if (vt_written) {
        store_u32(bytes, old_vt);
        (void)rollback_write(fd, logfd, VT_SLOT_PA, bytes, 4);
    }
    if (stub_written) (void)rollback_write(fd, logfd, STUB_PA, old_stub, STUB_BYTES);
    if (slot1b_written) {
        store_u32(bytes, old_slot1b);
        (void)rollback_write(fd, logfd, SLOT1B_PA, bytes, 4);
    }
    if (slot1a_written) {
        store_u32(bytes, old_slot1a);
        (void)rollback_write(fd, logfd, SLOT1A_PA, bytes, 4);
    }
    for (int i = (int)N_RODATA - 1; i >= 0; i--) {
        if (!row_written[i]) continue;
        store_u32(bytes, old_rows[i]);
        (void)rollback_write(fd, logfd, RODATA[i].pa, bytes, 4);
    }
    log_line(logfd, "rfs2_rollback");
}

INLINE int route_on(long fd, long logfd)
{
    u8 g3c = 0xffu;
    if (pread_exact(fd, G3C_PHYS, &g3c, 1) < 0) {
        log_line(logfd, "rfs2_g3c_read_err");
        return -3;
    }
    if (g3c != 0) {
        log_value(logfd, "rfs2_g3c_nonzero ", g3c);
        return -4;
    }

    u32 libmpr_va = 0;
    int libmpr_state = find_libmpr_self(&libmpr_va);
    if (libmpr_state < 0) {
        log_value(logfd, "rfs2_maps_bad ", (u32)(-libmpr_state));
        return -5;
    }
    static const u8 LIBMPR_STOCK[4] = {0x70, 0x63, 0x0b, 0x80};
    static const u8 LIBMPR_TARGET[4] = {0x4c, 0x63, 0x0b, 0x80};
    u8 old_libmpr[4] = {0, 0, 0, 0};
    int libmpr_target = 1;
    if (libmpr_state == 1) {
        libmpr_read_word(libmpr_va, old_libmpr);
        if (!bytes_equal(old_libmpr, LIBMPR_STOCK, 4) &&
            !bytes_equal(old_libmpr, LIBMPR_TARGET, 4)) {
            log_value(logfd, "rfs2_libmpr_unexpected ", libmpr_va);
            return -6;
        }
        libmpr_target = bytes_equal(old_libmpr, LIBMPR_TARGET, 4);
    }

    u32 old_rows[N_RODATA];
    u8 row_target[N_RODATA];
    u8 row_written[N_RODATA];
    for (u32 i = 0; i < N_RODATA; i++) {
        row_written[i] = 0;
        if (read_word(fd, RODATA[i].pa, &old_rows[i]) < 0) {
            log_value(logfd, "rfs2_rodata_read_err ", i);
            return -7;
        }
        if (old_rows[i] != RODATA[i].stock && old_rows[i] != RODATA[i].target) {
            log_value(logfd, "rfs2_rodata_unexpected ", RODATA[i].pa + PHYS_DELTA);
            return -8;
        }
        row_target[i] = (u8)(old_rows[i] == RODATA[i].target);
    }

    u32 old_slot1a = 0, old_slot1b = 0, old_vt = 0;
    if (read_word(fd, SLOT1A_PA, &old_slot1a) < 0 ||
        read_word(fd, SLOT1B_PA, &old_slot1b) < 0 ||
        read_word(fd, VT_SLOT_PA, &old_vt) < 0) {
        log_line(logfd, "rfs2_descriptor_read_err");
        return -9;
    }
    if (old_slot1a != 0x08700f00u && old_slot1a != 0x08700cc0u) {
        log_value(logfd, "rfs2_slot1a_unexpected ", old_slot1a);
        return -10;
    }
    u32 slot1b_high = old_slot1b & 0xffff0000u;
    if (slot1b_high != 0x0f000000u && slot1b_high != 0x0cc00000u) {
        log_value(logfd, "rfs2_slot1b_unexpected ", old_slot1b);
        return -11;
    }
    if (old_vt != ORIG_SLOT && old_vt != STAGE2_ENTRY) {
        log_value(logfd, "rfs2_vt_unexpected ", old_vt);
        return -12;
    }

    u8 old_stub[STUB_BYTES];
    if (old_vt == ORIG_SLOT) {
        u8 zero_chunk[32];
        for (u32 offset = 0; offset < ZERO_CHECK_LEN; offset += sizeof(zero_chunk)) {
            if (pread_exact(fd, STUB_PA + offset, zero_chunk, sizeof(zero_chunk)) < 0) {
                log_line(logfd, "rfs2_zero_check_read_err");
                return -13;
            }
            for (u32 i = 0; i < sizeof(zero_chunk); i++) {
                if (zero_chunk[i] != 0) {
                    log_value(logfd, "rfs2_stub_window_dirty ", STUB_PA + offset + i);
                    return -14;
                }
            }
        }
        for (u32 i = 0; i < STUB_BYTES; i++) old_stub[i] = 0;
    } else {
        if (pread_exact(fd, STUB_PA, old_stub, STUB_BYTES) < 0) {
            log_line(logfd, "rfs2_stub_read_err");
            return -15;
        }
        for (u32 i = 0; i < 20u; i++) {
            u8 word[4];
            store_u32(word, STAGE2_STUB[i]);
            if (!bytes_equal(old_stub + i * 4u, word, 4)) {
                log_line(logfd, "rfs2_active_stub_bad");
                return -16;
            }
        }
    }

    int rows_all_target = 1;
    for (u32 i = 0; i < N_RODATA; i++) if (!row_target[i]) rows_all_target = 0;
    int descriptors_target = old_slot1a == 0x08700cc0u && slot1b_high == 0x0cc00000u;
    if (old_vt == STAGE2_ENTRY) {
        if (rows_all_target && descriptors_target && libmpr_target) {
            log_line(logfd, "rfs2_already_on");
            return 0;
        }
        log_line(logfd, "rfs2_active_incomplete");
        return -17;
    }

    int slot1a_written = 0;
    int slot1b_written = 0;
    int stub_written = 0;
    int vt_written = 0;
    for (u32 i = 0; i < N_RODATA; i++) {
        if (row_target[i]) continue;
        u8 want[4];
        store_u32(want, RODATA[i].target);
        row_written[i] = 1;
        if (write_verified(fd, RODATA[i].pa, want, 4) < 0) {
            log_value(logfd, "rfs2_rodata_write_err ", RODATA[i].pa + PHYS_DELTA);
            rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                        old_stub, row_written, slot1a_written, slot1b_written,
                        stub_written, vt_written);
            return -18;
        }
    }

    if (old_slot1a != 0x08700cc0u) {
        slot1a_written = 1;
        if (write_verified(fd, SLOT1A_PA, (const u8 *)&(u32){0x08700cc0u}, 4) < 0) {
            log_line(logfd, "rfs2_slot1a_write_err");
            rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                        old_stub, row_written, slot1a_written, slot1b_written,
                        stub_written, vt_written);
            return -19;
        }
    }

    u32 slot1b_cur = 0;
    if (read_word(fd, SLOT1B_PA, &slot1b_cur) < 0 ||
        ((slot1b_cur & 0xffff0000u) != 0x0f000000u &&
         (slot1b_cur & 0xffff0000u) != 0x0cc00000u)) {
        log_line(logfd, "rfs2_slot1b_changed");
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -20;
    }
    if ((slot1b_cur & 0xffff0000u) != 0x0cc00000u) {
        old_slot1b = slot1b_cur;
        u32 slot1b_target = (slot1b_cur & 0x0000ffffu) | 0x0cc00000u;
        u8 want[4];
        store_u32(want, slot1b_target);
        slot1b_written = 1;
        if (write_verified(fd, SLOT1B_PA, want, 4) < 0) {
            log_line(logfd, "rfs2_slot1b_write_err");
            rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                        old_stub, row_written, slot1a_written, slot1b_written,
                        stub_written, vt_written);
            return -21;
        }
    }

    u8 stub_bytes[STUB_BYTES];
    for (u32 i = 0; i < 20u; i++) store_u32(stub_bytes + i * 4u, STAGE2_STUB[i]);
    stub_written = 1;
    if (write_verified(fd, STUB_PA, stub_bytes, STUB_BYTES) < 0) {
        log_line(logfd, "rfs2_stub_write_err");
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -22;
    }

    /* Re-read every data target and the full stub before publishing the slot. */
    for (u32 i = 0; i < N_RODATA; i++) {
        u32 value = 0;
        if (read_word(fd, RODATA[i].pa, &value) < 0 || value != RODATA[i].target) {
            log_value(logfd, "rfs2_rodata_verify_err ", RODATA[i].pa + PHYS_DELTA);
            rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                        old_stub, row_written, slot1a_written, slot1b_written,
                        stub_written, vt_written);
            return -23;
        }
    }
    u32 verify_word = 0;
    if (read_word(fd, SLOT1A_PA, &verify_word) < 0 || verify_word != 0x08700cc0u ||
        read_word(fd, SLOT1B_PA, &verify_word) < 0 ||
        (verify_word & 0xffff0000u) != 0x0cc00000u) {
        log_line(logfd, "rfs2_slot1_verify_err");
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -24;
    }
    u8 stub_readback[STUB_BYTES];
    if (pread_exact(fd, STUB_PA, stub_readback, STUB_BYTES) < 0 ||
        !bytes_equal(stub_readback, stub_bytes, STUB_BYTES)) {
        log_line(logfd, "rfs2_stub_verify_err");
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -25;
    }

    vt_written = 1;
    if (write_word(fd, VT_SLOT_PA, STAGE2_ENTRY) < 0 ||
        read_word(fd, VT_SLOT_PA, &verify_word) < 0 || verify_word != STAGE2_ENTRY) {
        log_line(logfd, "rfs2_vt_write_err");
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -26;
    }

    g3c = 0xffu;
    if (pread_exact(fd, G3C_PHYS, &g3c, 1) < 0 || g3c != 0) {
        log_line(logfd, "rfs2_g3c_postwrite_bad");
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -27;
    }

    if (libmpr_state == 1 && libmpr_apply(logfd, libmpr_va, old_libmpr, LIBMPR_TARGET) < 0) {
        rollback_on(fd, logfd, old_rows, old_slot1a, old_slot1b, old_vt,
                    old_stub, row_written, slot1a_written, slot1b_written,
                    stub_written, vt_written);
        return -28;
    }

    log_line(logfd, "rfs2_on");
    if (libmpr_state == 0) {
        log_line(logfd, "libmpr_not_in_self");
        return 1;
    }
    return 0;
}

INLINE int restore_word(long fd, long logfd, u32 pa, u32 stock, u32 target)
{
    u32 current = 0;
    if (read_word(fd, pa, &current) < 0) {
        log_value(logfd, "rfs2_off_read_err ", pa);
        return -1;
    }
    if (current == stock) return 0;
    if (current != target) {
        log_value(logfd, "rfs2_off_unexpected ", pa);
        return -1;
    }
    u8 bytes[4];
    store_u32(bytes, stock);
    if (write_verified(fd, pa, bytes, 4) < 0) {
        log_value(logfd, "rfs2_off_write_err ", pa);
        return -1;
    }
    return 0;
}

INLINE int restore_slot1b(long fd, long logfd)
{
    u32 current = 0;
    if (read_word(fd, SLOT1B_PA, &current) < 0) {
        log_line(logfd, "rfs2_off_slot1b_read_err");
        return -1;
    }
    u32 high = current & 0xffff0000u;
    if (high == 0x0f000000u) return 0;
    if (high != 0x0cc00000u) {
        log_value(logfd, "rfs2_off_slot1b_unexpected ", current);
        return -1;
    }
    u32 stock = (current & 0x0000ffffu) | 0x0f000000u;
    u8 bytes[4];
    store_u32(bytes, stock);
    if (write_verified(fd, SLOT1B_PA, bytes, 4) < 0) {
        log_line(logfd, "rfs2_off_slot1b_write_err");
        return -1;
    }
    return 0;
}

INLINE int clear_stub_off(long fd, long logfd)
{
    u8 current[STUB_BYTES];
    u8 zeros[STUB_BYTES];
    u8 expected[STUB_BYTES];
    for (u32 i = 0; i < STUB_BYTES; i++) zeros[i] = 0;
    for (u32 i = 0; i < 20u; i++) store_u32(expected + i * 4u, STAGE2_STUB[i]);
    if (pread_exact(fd, STUB_PA, current, STUB_BYTES) < 0) {
        log_line(logfd, "rfs2_off_stub_read_err");
        return -1;
    }
    if (bytes_equal(current, zeros, STUB_BYTES)) return 0;
    if (!bytes_equal(current, expected, STUB_BYTES)) {
        log_line(logfd, "rfs2_off_stub_unexpected");
        return -1;
    }
    if (write_verified(fd, STUB_PA, zeros, STUB_BYTES) < 0) {
        log_line(logfd, "rfs2_off_stub_write_err");
        return -1;
    }
    return 0;
}

INLINE int route_off(long fd, long logfd)
{
    u32 vt = 0;
    if (read_word(fd, VT_SLOT_PA, &vt) < 0) {
        log_line(logfd, "rfs2_off_vt_read_err");
        return -30;
    }
    if (vt == STAGE2_ENTRY) {
        if (write_word(fd, VT_SLOT_PA, ORIG_SLOT) < 0 ||
            read_word(fd, VT_SLOT_PA, &vt) < 0 || vt != ORIG_SLOT) {
            log_line(logfd, "rfs2_off_vt_restore_err");
            return -31;
        }
    } else if (vt != ORIG_SLOT) {
        log_value(logfd, "rfs2_off_vt_unexpected ", vt);
        return -32;
    }
    log_line(logfd, "rfs2_vt_off");

    u8 scratch_bytes[32];
    u32 scratch[8];
    if (pread_exact(fd, SCRATCH_PA, scratch_bytes, sizeof(scratch_bytes)) < 0) {
        log_line(logfd, "rfs2_scratch_read_err");
        return -33;
    }
    for (u32 i = 0; i < 8u; i++) scratch[i] = load_u32(scratch_bytes + i * 4u);
    log_scratch(logfd, scratch);

    int failed = 0;
    if (clear_stub_off(fd, logfd) < 0) failed = 1;
    if (restore_word(fd, logfd, SLOT1A_PA, 0x08700f00u, 0x08700cc0u) < 0) failed = 1;
    if (restore_slot1b(fd, logfd) < 0) failed = 1;
    for (u32 i = 0; i < N_RODATA; i++)
        if (restore_word(fd, logfd, RODATA[i].pa, RODATA[i].stock, RODATA[i].target) < 0)
            failed = 1;

    u32 libmpr_va = 0;
    int libmpr_state = find_libmpr_self(&libmpr_va);
    static const u8 LIBMPR_STOCK[4] = {0x70, 0x63, 0x0b, 0x80};
    static const u8 LIBMPR_TARGET[4] = {0x4c, 0x63, 0x0b, 0x80};
    if (libmpr_state == 1) {
        u8 old[4];
        libmpr_read_word(libmpr_va, old);
        if (!bytes_equal(old, LIBMPR_STOCK, 4) && !bytes_equal(old, LIBMPR_TARGET, 4)) {
            log_value(logfd, "rfs2_off_libmpr_unexpected ", libmpr_va);
            failed = 1;
        } else if (libmpr_apply(logfd, libmpr_va, old, LIBMPR_STOCK) < 0) {
            log_line(logfd, "rfs2_off_libmpr_err");
            failed = 1;
        }
    } else if (libmpr_state == 0) {
        log_line(logfd, "libmpr_not_in_self");
        log_line(logfd, "rfs2_off");
        return 1;
    } else {
        log_value(logfd, "rfs2_off_maps_bad ", (u32)(-libmpr_state));
        failed = 1;
    }

    log_line(logfd, "rfs2_off");
    return failed ? -34 : 0;
}

__attribute__((visibility("default")))
int route_f_stage2_life(int on)
{
    long logfd = sys_open("/tmp_bt/mods/route_f_stage2.log",
                          O_WRONLY | O_CREAT | O_APPEND, 0644);
    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        log_line(logfd, "rfs2_devmem_bad");
        if (logfd >= 0) (void)sys_close(logfd);
        return -1;
    }

    int result;
    if (!read_liro(fd)) {
        log_line(logfd, "rfs2_liro_bad");
        result = -2;
    } else {
        result = on ? route_on(fd, logfd) : route_off(fd, logfd);
    }

    (void)sys_close(fd);
    if (logfd >= 0) (void)sys_close(logfd);
    return result;
}
