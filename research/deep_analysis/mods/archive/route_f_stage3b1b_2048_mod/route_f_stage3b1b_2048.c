/*
 * RouteFStage3B1b2048.mod: one st3cch[6] hook for ImolaCreateCh H=2048.
 * The only published camera pointer is 0x64717b58. The trampoline keeps the
 * proven queue snapshot and register-save logic. It records the selected
 * word before comparison and rewrites only stock 3840x2160 to 3840x2048.
 * The scratch block remains within Step3ADump's st3b0 range.
 */

#include <stdint.h>

typedef uint32_t u32;
typedef uint8_t u8;

__attribute__((visibility("hidden"), noinline))
void *memset(void *dst, int value, unsigned int count)
{
    u8 *p = (u8 *)dst;
    for (unsigned int i = 0; i < count; i++) p[i] = (u8)value;
    return dst;
}

#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 64
#define O_APPEND 1024
#define O_SYNC 0x101000

#define NR_read 3
#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_fsync 118
#define NR_pread64 180
#define NR_pwrite64 181
#define NR_cacheflush 0xf0002u

#define PHYS_DELTA 0x60000000u
#define LIRO_PA 0x035c6000u
#define CCH6_PA 0x04696000u
#define TRAMP_PA 0x04695f00u
#define WINDOW_PA TRAMP_PA
#define WINDOW_LEN 0x180u
#define TRAMP_LEN 0x100u
#define POINTER_PA 0x04717b58u
#define POINTER_STOCK 0x63d56f21u
#define POINTER_TARGET 0x64695f01u
#define SCRATCH_MAGIC 0x13373b1bu
#define REWRITE_STOCK 0x08700f00u
#define REWRITE_TARGET 0x08000f00u
#define SENTINEL 0x1337d001u
#define MOUNT_LINE_MAX 256u
#define MOUNT_CHUNK 128u
#define PATH_MAX 160u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

typedef struct {
    long durable_fd;
    long mirror_fd;
    int failed;
    char mountpoint[96];
    char source[96];
    char fstype[24];
    char options[96];
} log_context;

typedef struct {
    char *source;
    char *fstype;
    char *options;
    char mountpoint[96];
} mount_entry;

static const u8 LIRO_HEADER[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

/* 256-byte image: code, tail literal, queue constants, and zero padding. */
static const u32 STAGE3B1B_TRAMP[64] = {
    0x501fe92du, 0x8300f3efu, 0x4c29b408u, 0x60a09801u,
    0x31016861u, 0x28006061u, 0x6801d041u, 0x290060e1u,
    0xf64bd03du, 0x44610cc0u, 0x2a01680au, 0x2a02d001u,
    0x688ad135u, 0xd8322a01u, 0x0c0cf101u, 0x3022f85cu,
    0xd02c2b00u, 0x28007918u, 0x6920d129u, 0xd1152800u,
    0x61202001u, 0xf1042200u, 0xf8510c14u, 0xf84c0022u,
    0x32010022u, 0xd3f82a05u, 0xf1042200u, 0xf8530c28u,
    0xf84c0022u, 0x32010022u, 0xd3f82a0au, 0x6522691au,
    0x4282480cu, 0xd10ad001u, 0xbf00bf00u, 0x6118480bu,
    0x65606918u, 0x30016da0u, 0x480965a0u, 0xbc0865e0u,
    0x8800f383u, 0x501fe8bdu, 0xf000f8dfu, 0x63d56f21u,
    0x64696000u, 0x08700f00u, 0x08700f00u, 0x08000f00u,
    0x1337d001u, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
};

INLINE long sc3(long nr, long a, long b, long c)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7)
                     : "memory", "cc");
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
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3),
                     "r"(r4), "r"(r5), "r"(r7) : "memory", "cc");
    return r0;
}

INLINE long sys_open(const char *path, long flags, long mode)
{ return sc3(NR_open, (long)path, flags, mode); }
INLINE long sys_close(long fd) { return sc3(NR_close, fd, 0, 0); }
INLINE long sys_fsync(long fd) { return sc3(NR_fsync, fd, 0, 0); }
INLINE long sys_read(long fd, void *p, u32 n) { return sc3(NR_read, fd, (long)p, n); }

INLINE int sys_write_all(long fd, const char *p, u32 n)
{
    u32 done = 0;
    while (done < n) {
        long amount = sc3(NR_write, fd, (long)(p + done), n - done);
        if (amount <= 0 || (u32)amount > n - done) return -1;
        done += (u32)amount;
    }
    return 0;
}

INLINE int pread_exact(long fd, u32 pa, void *out, u32 n)
{
    u8 *p = (u8 *)out;
    u32 done = 0;
    while (done < n) {
        u32 left = n - done;
        long amount = sc6(NR_pread64, fd, (long)(p + done), left, 0,
                          (long)(pa + done), 0);
        if (amount <= 0 || (u32)amount > left) return -1;
        done += (u32)amount;
    }
    return 0;
}

INLINE int pwrite_exact(long fd, u32 pa, const void *in, u32 n)
{
    const u8 *p = (const u8 *)in;
    u32 done = 0;
    while (done < n) {
        u32 left = n - done;
        long amount = sc6(NR_pwrite64, fd, (long)(p + done), left, 0,
                          (long)(pa + done), 0);
        if (amount <= 0 || (u32)amount > left) return -1;
        done += (u32)amount;
    }
    return 0;
}

INLINE int cacheflush(u32 va, u32 len)
{ return sc3(NR_cacheflush, va, va + len, 0) < 0 ? -1 : 0; }

INLINE u32 load_u32(const u8 *p)
{ return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24); }

INLINE void store_u32(u8 *p, u32 v)
{
    p[0] = (u8)v; p[1] = (u8)(v >> 8);
    p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24);
}

INLINE u32 c_len(const char *s)
{ u32 n = 0; while (s[n]) n++; return n; }

INLINE int c_equal(const char *a, const char *b)
{
    u32 i = 0;
    while (a[i] && b[i] && a[i] == b[i]) i++;
    return a[i] == b[i];
}

INLINE int c_prefix(const char *s, const char *prefix)
{
    u32 i = 0;
    while (prefix[i]) { if (s[i] != prefix[i]) return 0; i++; }
    return 1;
}

INLINE void c_copy(char *dst, u32 cap, const char *src)
{
    u32 i = 0;
    if (!cap) return;
    while (i + 1u < cap && src[i]) { dst[i] = src[i]; i++; }
    dst[i] = 0;
}

INLINE void append_char(char *line, u32 *n, char c) { line[(*n)++] = c; }
INLINE void append_lit(char *line, u32 *n, const char *s)
{ while (*s) line[(*n)++] = *s++; }

INLINE void append_hex(char *line, u32 *n, u32 value)
{
    static const char digits[] = "0123456789abcdef";
    for (int shift = 28; shift >= 0; shift -= 4)
        line[(*n)++] = digits[(value >> (u32)shift) & 0xfu];
}

NOINLINE int emit_line(log_context *log, const char *line, u32 n)
{
    char output[384];
    if (n + 1u > sizeof(output)) { log->failed = 1; return -1; }
    for (u32 i = 0; i < n; i++) output[i] = line[i];
    output[n++] = '\n';
    for (u32 i = 0; i < 2u; i++) {
        long fd = i == 0 ? log->durable_fd : log->mirror_fd;
        if (fd < 0 || (i == 1u && fd == log->durable_fd)) continue;
        if (sys_write_all(fd, output, n) < 0 || sys_fsync(fd) < 0) {
            log->failed = 1; return -1;
        }
    }
    return 0;
}

INLINE int emit_text(log_context *log, const char *text)
{ return emit_line(log, text, c_len(text)); }

INLINE int fsync_logs(log_context *log)
{
    if (log->durable_fd >= 0 && sys_fsync(log->durable_fd) < 0) return -1;
    if (log->mirror_fd >= 0 && log->mirror_fd != log->durable_fd &&
        sys_fsync(log->mirror_fd) < 0) return -1;
    return 0;
}

INLINE int has_rw(const char *options)
{
    u32 start = 0;
    for (u32 i = 0;; i++) {
        if (options[i] == ',' || options[i] == 0) {
            if (i - start == 2u && options[start] == 'r' && options[start + 1u] == 'w') return 1;
            if (!options[i]) break;
            start = i + 1u;
        }
    }
    return 0;
}

INLINE void decode_mount(char *dst, u32 cap, const char *src)
{
    u32 out = 0;
    if (!cap) return;
    for (u32 i = 0; src[i] && out + 1u < cap; i++) {
        if (src[i] == '\\' && src[i + 1u] >= '0' && src[i + 1u] <= '7' &&
            src[i + 2u] >= '0' && src[i + 2u] <= '7' &&
            src[i + 3u] >= '0' && src[i + 3u] <= '7') {
            dst[out++] = (char)((src[i + 1u] - '0') * 64 +
                                (src[i + 2u] - '0') * 8 + src[i + 3u] - '0');
            i += 3u;
        } else dst[out++] = src[i];
    }
    dst[out] = 0;
}

INLINE int parse_mount_line(char *line, mount_entry *e)
{
    char *field[4];
    u32 count = 0;
    char *p = line;
    while (*p && count < 4u) {
        while (*p == ' ' || *p == '\t') p++;
        if (!*p) break;
        field[count++] = p;
        while (*p && *p != ' ' && *p != '\t') p++;
        if (*p) *p++ = 0;
    }
    if (count < 4u) return -1;
    e->source = field[0];
    decode_mount(e->mountpoint, sizeof(e->mountpoint), field[1]);
    e->fstype = field[2];
    e->options = field[3];
    return 0;
}

INLINE int blocked_mount(const char *mountpoint)
{
    return c_equal(mountpoint, "/") || c_equal(mountpoint, "/tmp") ||
           c_equal(mountpoint, "/tmp_bt") || c_equal(mountpoint, "/etc") ||
           c_equal(mountpoint, "/system") || c_equal(mountpoint, "/setting") ||
           c_equal(mountpoint, "/var") || c_equal(mountpoint, "/dev");
}

INLINE int candidate_mount(const mount_entry *e)
{
    int fs_ok = c_equal(e->fstype, "vfat") || c_equal(e->fstype, "exfat") ||
                c_equal(e->fstype, "msdos");
    int source_ok = c_prefix(e->source, "/dev/mmcblk") || c_prefix(e->source, "/dev/sd");
    return fs_ok && has_rw(e->options) && source_ok && !blocked_mount(e->mountpoint);
}

INLINE int make_log_path(char *out, u32 cap, const char *mountpoint)
{
    static const char name[] = "route_f_stage3b1b_2048.log";
    u32 n = 0;
    if (!cap || !mountpoint[0]) return -1;
    while (mountpoint[n] && n + 1u < cap) { out[n] = mountpoint[n]; n++; }
    if (mountpoint[n]) return -1;
    if (n == 0 || out[n - 1u] != '/') {
        if (n + 1u >= cap) return -1;
        out[n++] = '/';
    }
    for (u32 i = 0; name[i]; i++) {
        if (n + 1u >= cap) return -1;
        out[n++] = name[i];
    }
    out[n] = 0;
    return 0;
}

INLINE int mount_candidate_to_log(log_context *log, char *line)
{
    mount_entry e;
    char path[PATH_MAX];
    if (parse_mount_line(line, &e) < 0 || !candidate_mount(&e) ||
        make_log_path(path, sizeof(path), e.mountpoint) < 0) return 0;
    long fd = sys_open(path, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (fd < 0) return 0;
    log->durable_fd = fd;
    c_copy(log->mountpoint, sizeof(log->mountpoint), e.mountpoint);
    c_copy(log->source, sizeof(log->source), e.source);
    c_copy(log->fstype, sizeof(log->fstype), e.fstype);
    c_copy(log->options, sizeof(log->options), e.options);
    return 1;
}

NOINLINE int resolve_log_sink(log_context *log)
{
    static const char fallback[] = "/tmp_bt/mods/route_f_stage3b1b_2048.log";
    log->durable_fd = -1; log->mirror_fd = -1; log->failed = 0;
    log->mountpoint[0] = 0; log->source[0] = 0;
    log->fstype[0] = 0; log->options[0] = 0;
    long mirror = sys_open(fallback, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (mirror < 0) return -1;
    log->mirror_fd = mirror;
    long mounts = sys_open("/proc/mounts", O_RDONLY, 0);
    if (mounts >= 0) {
        char chunk[MOUNT_CHUNK]; char line[MOUNT_LINE_MAX];
        u32 used = 0; int overflow = 0; int found = 0;
        for (;;) {
            long got = sys_read(mounts, chunk, sizeof(chunk));
            if (got < 0 || (u32)got > sizeof(chunk)) break;
            if (!got) break;
            for (u32 i = 0; i < (u32)got; i++) {
                char c = chunk[i];
                if (c != '\n') {
                    if (used + 1u < sizeof(line)) line[used++] = c;
                    else overflow = 1;
                    continue;
                }
                line[used] = 0;
                if (!overflow && mount_candidate_to_log(log, line)) { found = 1; break; }
                used = 0; overflow = 0;
            }
            if (found) break;
        }
        if (!found && used && !overflow) {
            line[used] = 0;
            found = mount_candidate_to_log(log, line);
        }
        sys_close(mounts);
    }
    if (log->durable_fd < 0) {
        if (emit_text(log, "rfs3b1b_sink=NON-DURABLE reason=no_removable_sd_mount") < 0) return -1;
    } else {
        char out[384]; u32 n = 0;
        append_lit(out, &n, "rfs3b1b_sink mount="); append_lit(out, &n, log->mountpoint);
        append_lit(out, &n, " source="); append_lit(out, &n, log->source);
        append_lit(out, &n, " fs="); append_lit(out, &n, log->fstype);
        append_lit(out, &n, " opts="); append_lit(out, &n, log->options);
        if (emit_line(log, out, n) < 0) return -1;
    }
    return 0;
}

INLINE int bytes_equal(const u8 *a, const u8 *b, u32 n)
{ for (u32 i = 0; i < n; i++) if (a[i] != b[i]) return 0; return 1; }

INLINE int read_word(long fd, u32 pa, u32 *value)
{
    u8 b[4];
    if (pread_exact(fd, pa, b, 4) < 0) return -1;
    *value = load_u32(b); return 0;
}

INLINE int write_word(long fd, u32 pa, u32 value)
{
    u8 b[4]; u32 back = 0;
    store_u32(b, value);
    if (pwrite_exact(fd, pa, b, 4) < 0 || read_word(fd, pa, &back) < 0 || back != value) return -1;
    return 0;
}

INLINE int read_liro(long fd)
{
    u8 got[16];
    return pread_exact(fd, LIRO_PA, got, sizeof(got)) == 0 &&
           bytes_equal(got, LIRO_HEADER, sizeof(got));
}

NOINLINE int check_zero_window(long fd, log_context *log)
{
    u8 b[32];
    for (u32 offset = 0; offset < WINDOW_LEN; offset += sizeof(b)) {
        if (pread_exact(fd, WINDOW_PA + offset, b, sizeof(b)) < 0) {
            emit_text(log, "rfs3b1b_precheck_zero=READ_FAIL"); return -1;
        }
        for (u32 i = 0; i < sizeof(b); i++) if (b[i]) {
            char out[112]; u32 n = 0;
            append_lit(out, &n, "rfs3b1b_precheck_zero=DIRTY va=");
            append_hex(out, &n, WINDOW_PA + PHYS_DELTA + offset + i);
            append_lit(out, &n, " byte="); append_hex(out, &n, b[i]);
            emit_line(log, out, n); return 1;
        }
    }
    return 0;
}

NOINLINE int verify_tramp(long fd)
{
    u8 got[32];
    const u8 *want = (const u8 *)STAGE3B1B_TRAMP;
    for (u32 offset = 0; offset < TRAMP_LEN; offset += sizeof(got)) {
        u32 take = TRAMP_LEN - offset < sizeof(got) ? TRAMP_LEN - offset : sizeof(got);
        if (pread_exact(fd, TRAMP_PA + offset, got, take) < 0 ||
            !bytes_equal(got, want + offset, take)) return 0;
    }
    return 1;
}

NOINLINE int clear_window(long fd)
{
    u8 zero[32] = {0}; u8 check[32];
    for (u32 offset = 0; offset < WINDOW_LEN; offset += sizeof(zero))
        if (pwrite_exact(fd, WINDOW_PA + offset, zero, sizeof(zero)) < 0) return -1;
    if (cacheflush(TRAMP_PA + PHYS_DELTA, TRAMP_LEN) < 0) return -1;
    for (u32 offset = 0; offset < WINDOW_LEN; offset += sizeof(check)) {
        if (pread_exact(fd, WINDOW_PA + offset, check, sizeof(check)) < 0) return -1;
        for (u32 i = 0; i < sizeof(check); i++) if (check[i]) return -1;
    }
    return 0;
}

NOINLINE int clear_code(long fd)
{
    u8 zero[32] = {0}; u8 check[32];
    for (u32 offset = 0; offset < TRAMP_LEN; offset += sizeof(zero))
        if (pwrite_exact(fd, TRAMP_PA + offset, zero, sizeof(zero)) < 0) return -1;
    if (cacheflush(TRAMP_PA + PHYS_DELTA, TRAMP_LEN) < 0) return -1;
    for (u32 offset = 0; offset < TRAMP_LEN; offset += sizeof(check)) {
        if (pread_exact(fd, TRAMP_PA + offset, check, sizeof(check)) < 0) return -1;
        for (u32 i = 0; i < sizeof(check); i++) if (check[i]) return -1;
    }
    return 0;
}

NOINLINE int rollback_on(long fd, log_context *log)
{
    int bad = 0;
    if (write_word(fd, POINTER_PA, POINTER_STOCK) < 0) bad = 1;
    if (clear_window(fd) < 0) bad = 1;
    (void)emit_text(log, bad ? "rfs3b1b_rollback=PARTIAL" : "rfs3b1b_rollback=PASS");
    return bad ? -1 : 0;
}

NOINLINE int route_on(long fd, log_context *log)
{
    u32 pointer = 0, magic = 0;
    if (read_word(fd, POINTER_PA, &pointer) < 0) {
        emit_text(log, "rfs3b1b_precheck=READ_FAIL pointer"); return -1;
    }
    if (pointer == POINTER_TARGET) {
        if (read_word(fd, CCH6_PA, &magic) == 0 && magic == SCRATCH_MAGIC && verify_tramp(fd))
            return emit_text(log, "rfs3b1b_already_armed=1/1 target=3840x2048 (0x08000f00)");
        emit_text(log, "rfs3b1b_precheck=REFUSE active_state_mismatch"); return -2;
    }
    if (pointer != POINTER_STOCK) {
        emit_text(log, "rfs3b1b_precheck=REFUSE pointer_mismatch"); return -3;
    }
    int zero = check_zero_window(fd, log);
    if (zero != 0) { emit_text(log, "rfs3b1b_precheck=REFUSE cold_window"); return -4; }
    if (emit_text(log, "rfs3b1b_precheck=PASS pointer=stock cold_window=0x180 zero") < 0) return -5;

    if (pwrite_exact(fd, TRAMP_PA, STAGE3B1B_TRAMP, TRAMP_LEN) < 0 ||
        cacheflush(TRAMP_PA + PHYS_DELTA, TRAMP_LEN) < 0 || !verify_tramp(fd)) {
        emit_text(log, "rfs3b1b_tramp_write_verify=FAIL"); rollback_on(fd, log); return -6;
    }
    if (write_word(fd, CCH6_PA, SCRATCH_MAGIC) < 0) {
        emit_text(log, "rfs3b1b_magic_write_verify=FAIL"); rollback_on(fd, log); return -7;
    }
    if (write_word(fd, POINTER_PA, POINTER_TARGET) < 0) {
        emit_text(log, "rfs3b1b_pointer_publish=FAIL"); rollback_on(fd, log); return -8;
    }
    if (emit_text(log, "rfs3b1b_armed=1/1 target=3840x2048 (0x08000f00)") < 0 ||
        fsync_logs(log) < 0) {
        rollback_on(fd, log); return -9;
    }
    return 0;
}

NOINLINE int emit_raw_words(long fd, log_context *log)
{
    u32 observed = 0, post = 0, rewrite_count = 0, candidate_seen = 0;
    if (read_word(fd, CCH6_PA + 0x10u, &candidate_seen) < 0 ||
        read_word(fd, CCH6_PA + 0x50u, &observed) < 0 ||
        read_word(fd, CCH6_PA + 0x54u, &post) < 0 ||
        read_word(fd, CCH6_PA + 0x58u, &rewrite_count) < 0) {
        emit_text(log, "rfs3b1b_rewrite=unavailable observed=0x00000000 telemetry_read=FAIL");
    } else {
        char summary[128]; u32 n = 0;
        append_lit(summary, &n, rewrite_count ?
                   "rfs3b1b_rewrite=matched observed=0x" :
                   "rfs3b1b_rewrite=skipped observed=0x");
        append_hex(summary, &n, observed);
        append_lit(summary, &n, " post=0x"); append_hex(summary, &n, post);
        append_lit(summary, &n, candidate_seen ?
                   " observation=present" : " observation=missing");
        if (emit_line(log, summary, n) < 0) return -1;
    }
    u8 bytes[16];
    for (u32 offset = 0; offset < 0x60u; offset += sizeof(bytes)) {
        if (pread_exact(fd, CCH6_PA + offset, bytes, sizeof(bytes)) < 0) {
            emit_text(log, "rfs3b1b_off_snapshot=READ_FAIL"); return -1;
        }
        char out[160]; u32 n = 0;
        append_lit(out, &n, "rawblk st3cch6 ");
        append_hex(out, &n, CCH6_PA + PHYS_DELTA + offset);
        for (u32 i = 0; i < 4u; i++) {
            append_char(out, &n, ' '); append_hex(out, &n, load_u32(bytes + i * 4u));
        }
        if (emit_line(log, out, n) < 0) return -1;
    }
    return 0;
}

NOINLINE int route_off(long fd, log_context *log)
{
    u32 pointer = 0;
    if (read_word(fd, POINTER_PA, &pointer) < 0 ||
        (pointer != POINTER_STOCK && pointer != POINTER_TARGET)) {
        emit_text(log, "rfs3b1b_off_pointer=REFUSE"); return -1;
    }
    if (write_word(fd, POINTER_PA, POINTER_STOCK) < 0) {
        emit_text(log, "rfs3b1b_off_pointer=FAIL"); return -2;
    }
    if (emit_raw_words(fd, log) < 0 || fsync_logs(log) < 0) {
        emit_text(log, "rfs3b1b_off_snapshot_fsync=FAIL"); return -3;
    }
    if (clear_code(fd) < 0) {
        emit_text(log, "rfs3b1b_off_code_clear=FAIL"); return -4;
    }
    if (emit_text(log, "route_f_stage3b1b_off=PASS snapshots_preserved=1") < 0 ||
        fsync_logs(log) < 0) return -5;
    return 0;
}

__attribute__((visibility("default")))
int route_f_stage3b1b_life(int on)
{
    log_context log;
    log.durable_fd = -1; log.mirror_fd = -1; log.failed = 0;
    log.mountpoint[0] = 0; log.source[0] = 0;
    log.fstype[0] = 0; log.options[0] = 0;
    if (resolve_log_sink(&log) < 0) return -1;
    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        emit_text(&log, "rfs3b1b_devmem=FAIL");
        if (log.durable_fd >= 0) sys_close(log.durable_fd);
        if (log.mirror_fd >= 0) sys_close(log.mirror_fd);
        return -2;
    }
    int result;
    if (!read_liro(fd)) { emit_text(&log, "rfs3b1b_liro=FAIL"); result = -3; }
    else result = on ? route_on(fd, &log) : route_off(fd, &log);
    sys_close(fd);
    if (log.durable_fd >= 0) sys_close(log.durable_fd);
    if (log.mirror_fd >= 0 && log.mirror_fd != log.durable_fd) sys_close(log.mirror_fd);
    return result;
}
