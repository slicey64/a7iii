/*
 * RouteFStage3B1.mod: ImolaCreateCh-only H=2304 trial with ValidSize=3456x2160.
 *
 * Pipeline (binding): Claude does the thinking, Codex does the doing.
 * Disassembly, decompilation, helper C, builds, and hash pinning are Codex's
 * work. Experiment design, evidence judgement, and verification stay with
 * Claude. The operator runs the camera.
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
#define NR_fsync 118
#define NR_mprotect 125
#define NR_pread64 180
#define NR_pwrite64 181
#define NR_cacheflush 0xf0002u

#define PHYS_DELTA 0x60000000u
#define LIRO_PA 0x035c6000u
#define ZERO_PA 0x04695d00u
#define ZERO_LEN 0x380u
#define VT2_PA 0x04695d00u
#define SCRATCH_PA 0x04695e00u
#define PATHA_PA 0x04695e40u
#define CCH6_PA 0x04696000u
#define TRAMP_PA 0x04695f00u
#define VT2_LEN 0x100u
#define PATHA_LEN 0x0c0u
#define TRAMP_LEN 0x100u
#define N_RODATA 12u
#define N_POINTERS 4u
#define MOUNT_LINE_MAX 256u
#define MOUNT_CHUNK 128u
#define MAP_LINE_MAX 256u
#define MAP_CHUNK 128u
#define PATH_MAX 160u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

typedef struct {
    u32 pa;
    u32 stock;
    u32 target;
} word_patch;

typedef struct {
    long durable_fd;
    long mirror_fd;
    int fallback;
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

/* Clang may lower bounded zero-fill loops to this freestanding helper. */
__attribute__((visibility("hidden"), noinline))
void *memset(void *dst, int value, unsigned int count)
{
    u8 *p = (u8 *)dst;
    for (unsigned int i = 0; i < count; i++) p[i] = (u8)value;
    return dst;
}

static const u8 LIRO_HEADER[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

/* [Proven-from-firmware] Pre-images are checked against pinned av-cam.bin. */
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

/* [Proven-from-firmware] Exactly the four requested .data pointer cells. */
static const word_patch POINTERS[N_POINTERS] = {
    {0x046a8650u, 0x636b12e5u, 0x64695d01u},
    {0x046a865cu, 0x636b17adu, 0x64695e41u},
    {0x046a8680u, 0x636b199du, 0x64695e4du},
    {0x04717b58u, 0x63d56f21u, 0x64695f01u},
};

/*
 * Fixed Thumb-2 code. The first 22 words of VT2 and first 45 of PATHA are
 * the already exercised Stage-3A stubs, with only the requested magic and
 * scoped ValidSize target changed. The queue hook saves APSR and the complete
 * requested GPR set before inspecting the live ImolaCreateCh queue.
 */
static const u32 STAGE3B1_VT2[64] = {
    0x4a12b41cu, 0x60134b12u, 0xf1036853u, 0x60530301u,
    0x60d16090u, 0xe010f8c2u, 0x7d0bb1a1u, 0x684b6153u,
    0xb17b6193u, 0xf5b48f1cu, 0xd1096f70u, 0xf5b48f5cu,
    0xd1056f07u, 0x6458f44fu, 0xf44f871cu, 0x875c6410u,
    0x61d46b9cu, 0xf8dfbc1cu, 0xbf00f00cu, 0x64695e00u,
    0x13373b10u, 0x636b12e5u, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
};

static const u32 STAGE3B1_PATHA[48] = {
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
    0x08700d80u, 0, 0, 0,
};

static const u32 STAGE3B1_TRAMP[64] = {
    0x501fe92du, 0x8300f3efu, 0x4c29b408u, 0x60a09801u,
    0x31016861u, 0x28006061u, 0x6801d041u, 0x290060e1u,
    0xf64bd03du, 0x44610cc0u, 0x2a01680au, 0x2a02d001u,
    0x688ad135u, 0xd8322a01u, 0x0c0cf101u, 0x3022f85cu,
    0xd02c2b00u, 0x28007918u, 0x6920d129u, 0xd1152800u,
    0x61202001u, 0xf1042200u, 0xf8510c14u, 0xf84c0022u,
    0x32010022u, 0xd3f82a05u, 0xf1042200u, 0xf8530c28u,
    0xf84c0022u, 0x32010022u, 0xd3f82a0au, 0x480d691au,
    0xd0024282u, 0x4282480cu, 0x6522d109u, 0x6118480bu,
    0x65606918u, 0x30016da0u, 0x480965a0u, 0xbc0865e0u,
    0x8800f383u, 0x501fe8bdu, 0xf000f8dfu, 0x63d56f21u,
    0x64696000u, 0x08700f00u, 0x08700d80u, 0x09000d80u,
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

INLINE long sys_open(const char *p, long f, long m)
{ return sc3(NR_open, (long)p, f, m); }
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

INLINE int c_contains(const char *s, const char *needle)
{
    u32 n = c_len(needle);
    if (!n) return 1;
    for (u32 i = 0; s[i]; i++) {
        u32 j = 0;
        while (j < n && s[i + j] == needle[j]) j++;
        if (j == n) return 1;
    }
    return 0;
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
    long fds[2] = {log->durable_fd, log->mirror_fd};
    long previous = -1;
    for (u32 i = 0; i < 2u; i++) {
        if (fds[i] < 0 || fds[i] == previous) continue;
        previous = fds[i];
        if (sys_write_all(fds[i], output, n) < 0 || sys_fsync(fds[i]) < 0) {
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

INLINE int virtual_fs(const char *fs)
{
    return c_equal(fs, "proc") || c_equal(fs, "sysfs") || c_equal(fs, "devpts") ||
           c_equal(fs, "tmpfs") || c_equal(fs, "devtmpfs") ||
           c_equal(fs, "cgroup") || c_equal(fs, "debugfs") || c_equal(fs, "rootfs");
}

INLINE int blocked_mount(const char *mountpoint)
{
    return c_equal(mountpoint, "/") || c_equal(mountpoint, "/tmp") ||
           c_equal(mountpoint, "/tmp_bt") || c_equal(mountpoint, "/setting") ||
           c_equal(mountpoint, "/var") || c_equal(mountpoint, "/etc") ||
           c_equal(mountpoint, "/dev");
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
    static const char name[] = "route_f_stage3b1.log";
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

NOINLINE int emit_mount_rw_lines(log_context *log)
{
    long fd = sys_open("/proc/mounts", O_RDONLY, 0);
    if (fd < 0) return -1;
    char chunk[MOUNT_CHUNK];
    char line[MOUNT_LINE_MAX];
    u32 used = 0;
    int overflow = 0;
    for (;;) {
        long got = sys_read(fd, chunk, sizeof(chunk));
        if (got < 0 || (u32)got > sizeof(chunk)) { sys_close(fd); return -1; }
        if (!got) break;
        for (u32 i = 0; i < (u32)got; i++) {
            char c = chunk[i];
            if (c != '\n') {
                if (used + 1u < sizeof(line)) line[used++] = c;
                else overflow = 1;
                continue;
            }
            line[used] = 0;
            if (!overflow) {
                mount_entry e;
                if (parse_mount_line(line, &e) == 0 && has_rw(e.options) && !virtual_fs(e.fstype)) {
                    char out[256]; u32 n = 0;
                    append_lit(out, &n, "proc_mounts_rw "); append_lit(out, &n, e.source);
                    append_char(out, &n, ' '); append_lit(out, &n, e.mountpoint);
                    append_char(out, &n, ' '); append_lit(out, &n, e.fstype);
                    if (emit_line(log, out, n) < 0) { sys_close(fd); return -1; }
                }
            }
            used = 0; overflow = 0;
        }
    }
    if (used && !overflow) {
        line[used] = 0;
        mount_entry e;
        if (parse_mount_line(line, &e) == 0 && has_rw(e.options) && !virtual_fs(e.fstype)) {
            char out[256]; u32 n = 0;
            append_lit(out, &n, "proc_mounts_rw "); append_lit(out, &n, e.source);
            append_char(out, &n, ' '); append_lit(out, &n, e.mountpoint);
            append_char(out, &n, ' '); append_lit(out, &n, e.fstype);
            if (emit_line(log, out, n) < 0) { sys_close(fd); return -1; }
        }
    }
    return sys_close(fd) < 0 ? -1 : 0;
}

NOINLINE int resolve_log_sink(log_context *log)
{
    static const char fallback[] = "/tmp_bt/mods/route_f_stage3b1.log";
    log->durable_fd = -1; log->mirror_fd = -1; log->fallback = 1; log->failed = 0;
    long mirror = sys_open(fallback, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (mirror < 0) return -1;
    long mounts = sys_open("/proc/mounts", O_RDONLY, 0);
    long durable = -1;
    log->mountpoint[0] = 0; log->source[0] = 0;
    log->fstype[0] = 0; log->options[0] = 0;
    if (mounts >= 0) {
        char chunk[MOUNT_CHUNK]; char line[MOUNT_LINE_MAX];
        u32 used = 0; int overflow = 0;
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
                if (!overflow) {
                    mount_entry e; char path[PATH_MAX];
                    if (parse_mount_line(line, &e) == 0 && candidate_mount(&e) &&
                        make_log_path(path, sizeof(path), e.mountpoint) == 0) {
                        durable = sys_open(path, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
                        if (durable >= 0) {
                            c_copy(log->mountpoint, sizeof(log->mountpoint), e.mountpoint);
                            c_copy(log->source, sizeof(log->source), e.source);
                            c_copy(log->fstype, sizeof(log->fstype), e.fstype);
                            c_copy(log->options, sizeof(log->options), e.options);
                            break;
                        }
                    }
                }
                used = 0; overflow = 0;
            }
            if (durable >= 0) break;
        }
        if (durable < 0 && used && !overflow) {
            line[used] = 0;
            mount_entry e; char path[PATH_MAX];
            if (parse_mount_line(line, &e) == 0 && candidate_mount(&e) &&
                make_log_path(path, sizeof(path), e.mountpoint) == 0) {
                durable = sys_open(path, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
                if (durable >= 0) {
                    c_copy(log->mountpoint, sizeof(log->mountpoint), e.mountpoint);
                    c_copy(log->source, sizeof(log->source), e.source);
                    c_copy(log->fstype, sizeof(log->fstype), e.fstype);
                    c_copy(log->options, sizeof(log->options), e.options);
                }
            }
        }
        sys_close(mounts);
    }
    log->mirror_fd = mirror;
    if (durable >= 0) { log->durable_fd = durable; log->fallback = 0; }
    if (log->fallback) {
        if (emit_text(log, "rfs3b1_sink=NON-DURABLE reason=no_removable_sd_mount") < 0 ||
            emit_mount_rw_lines(log) < 0) return -1;
    } else {
        char out[384]; u32 n = 0;
        append_lit(out, &n, "rfs3b1_sink mount="); append_lit(out, &n, log->mountpoint);
        append_lit(out, &n, " source="); append_lit(out, &n, log->source);
        append_lit(out, &n, " fs="); append_lit(out, &n, log->fstype);
        append_lit(out, &n, " opts="); append_lit(out, &n, log->options);
        if (emit_line(log, out, n) < 0) return -1;
    }
    return 0;
}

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

INLINE int bytes_equal(const u8 *a, const u8 *b, u32 n)
{ for (u32 i = 0; i < n; i++) if (a[i] != b[i]) return 0; return 1; }

INLINE int read_liro(long fd)
{
    u8 b[16];
    return pread_exact(fd, LIRO_PA, b, sizeof(b)) == 0 && bytes_equal(b, LIRO_HEADER, sizeof(b));
}

NOINLINE int check_zero_window(long fd, log_context *log)
{
    u8 b[32];
    for (u32 offset = 0; offset < ZERO_LEN; offset += sizeof(b)) {
        if (pread_exact(fd, ZERO_PA + offset, b, sizeof(b)) < 0) {
            emit_text(log, "rfs3b1_precheck_zero=READ_FAIL"); return -1;
        }
        for (u32 i = 0; i < sizeof(b); i++) if (b[i]) {
            char out[112]; u32 n = 0;
            append_lit(out, &n, "rfs3b1_precheck_zero=DIRTY va=");
            append_hex(out, &n, ZERO_PA + PHYS_DELTA + offset + i);
            append_lit(out, &n, " value="); append_hex(out, &n, b[i]);
            emit_line(log, out, n); return 1;
        }
    }
    return 0;
}

INLINE const u32 *blob_words(u32 which)
{
    if (which == 0) return STAGE3B1_VT2;
    if (which == 1) return STAGE3B1_PATHA;
    return STAGE3B1_TRAMP;
}
INLINE u32 blob_pa(u32 which)
{ return which == 0 ? VT2_PA : (which == 1 ? PATHA_PA : TRAMP_PA); }
INLINE u32 blob_va(u32 which) { return blob_pa(which) + PHYS_DELTA; }
INLINE u32 blob_len(u32 which)
{ return which == 0 ? VT2_LEN : (which == 1 ? PATHA_LEN : TRAMP_LEN); }
INLINE const char *blob_name(u32 which)
{ return which == 0 ? "vt2" : (which == 1 ? "vt5_vt14" : "st3cch6"); }

NOINLINE int verify_blob(long fd, u32 which)
{
    u8 got[TRAMP_LEN]; u32 len = blob_len(which);
    if (pread_exact(fd, blob_pa(which), got, len) < 0) return 0;
    const u32 *want = blob_words(which);
    for (u32 i = 0; i < len / 4u; i++) {
        u8 b[4]; store_u32(b, want[i]);
        if (!bytes_equal(got + i * 4u, b, 4)) return 0;
    }
    return 1;
}

NOINLINE int blob_is_zero(long fd, u32 which)
{
    u8 b[32]; u32 len = blob_len(which);
    for (u32 off = 0; off < len; off += sizeof(b)) {
        u32 take = len - off < sizeof(b) ? len - off : sizeof(b);
        if (pread_exact(fd, blob_pa(which) + off, b, take) < 0) return 0;
        for (u32 i = 0; i < take; i++) if (b[i]) return 0;
    }
    return 1;
}

NOINLINE int write_blob(long fd, log_context *log, u32 which)
{
    const u32 *words = blob_words(which); u32 nwords = blob_len(which) / 4u;
    u8 data[TRAMP_LEN];
    for (u32 i = 0; i < nwords; i++) store_u32(data + i * 4u, words[i]);
    if (pwrite_exact(fd, blob_pa(which), data, blob_len(which)) < 0 ||
        cacheflush(blob_va(which), blob_len(which)) < 0 || !verify_blob(fd, which)) {
        char out[96]; u32 n = 0;
        append_lit(out, &n, "blob "); append_lit(out, &n, blob_name(which));
        append_lit(out, &n, " write_verify=FAIL"); emit_line(log, out, n); return -1;
    }
    char out[96]; u32 n = 0;
    append_lit(out, &n, "blob "); append_lit(out, &n, blob_name(which));
    append_lit(out, &n, " write_verify=PASS va="); append_hex(out, &n, blob_va(which));
    return emit_line(log, out, n);
}

NOINLINE int clear_blob(long fd, log_context *log, u32 which)
{
    u8 zero[TRAMP_LEN]; u32 len = blob_len(which);
    for (u32 i = 0; i < len; i++) zero[i] = 0;
    if (!blob_is_zero(fd, which) &&
        (pwrite_exact(fd, blob_pa(which), zero, len) < 0 ||
         cacheflush(blob_va(which), len) < 0 || !blob_is_zero(fd, which))) {
        emit_text(log, "rfs3b1_off_blob_clear=FAIL"); return -1;
    }
    char out[96]; u32 n = 0;
    append_lit(out, &n, "blob "); append_lit(out, &n, blob_name(which));
    append_lit(out, &n, " clear=PASS"); return emit_line(log, out, n);
}

INLINE int read_u32_array(long fd, const word_patch *patch, u32 count, u32 *out)
{
    for (u32 i = 0; i < count; i++) if (read_word(fd, patch[i].pa, &out[i]) < 0) return -1;
    return 0;
}

INLINE int all_patch_value(const word_patch *patch, const u32 *values, u32 n, int target)
{
    for (u32 i = 0; i < n; i++) if (values[i] != (target ? patch[i].target : patch[i].stock)) return 0;
    return 1;
}

INLINE int parse_hex_until(const char *line, u32 *pos, char stop, u32 *value)
{
    u32 n = 0; *value = 0;
    while (line[*pos] && line[*pos] != stop) {
        char c = line[(*pos)++];
        u32 d = c >= '0' && c <= '9' ? (u32)(c - '0') :
            (c >= 'a' && c <= 'f' ? (u32)(c - 'a' + 10) :
             (c >= 'A' && c <= 'F' ? (u32)(c - 'A' + 10) : 16u));
        if (d > 15u || *value > 0x0fffffffu) return -1;
        *value = (*value << 4) | d; n++;
    }
    return n ? 0 : -1;
}

INLINE int lib_resolve_line(const char *line, u32 *resolved, int *found)
{
    if (!c_contains(line, "libmpr.so")) return 0;
    u32 p = 0, start = 0, end = 0, offset = 0;
    if (parse_hex_until(line, &p, '-', &start) < 0 || line[p] != '-') return -1;
    p++;
    if (parse_hex_until(line, &p, ' ', &end) < 0 || end <= start || line[p] != ' ') return -1;
    while (line[p] == ' ') p++;
    u32 perm = p;
    while (line[p] && line[p] != ' ') p++;
    if (p - perm < 3u || line[perm] != 'r' || line[perm + 1u] != '-' ||
        line[perm + 2u] != 'x') return 0;
    while (line[p] == ' ') p++;
    if (parse_hex_until(line, &p, ' ', &offset) < 0) return -1;
    if (0x85d7d4u < offset) return 0;
    u32 delta = 0x85d7d4u - offset;
    if (delta > end - start || 4u > end - start - delta) return 0;
    u32 va = start + delta;
    if (va < start || va > 0xfffffffbu) return -1;
    if (*found && *resolved != va) return -1;
    *resolved = va; *found = 1;
    return 1;
}

NOINLINE int find_libmpr_self(u32 *vaddr)
{
    long fd = sys_open("/proc/self/maps", O_RDONLY, 0);
    if (fd < 0) return -1;
    char chunk[MAP_CHUNK]; char line[MAP_LINE_MAX];
    u32 used = 0, resolved = 0; int found = 0, bad = 0, overflow = 0;
    for (;;) {
        long got = sys_read(fd, chunk, sizeof(chunk));
        if (got < 0 || (u32)got > sizeof(chunk)) { bad = 1; break; }
        if (!got) break;
        for (u32 i = 0; i < (u32)got; i++) {
            char c = chunk[i];
            if (c != '\n') {
                if (used + 1u < sizeof(line)) line[used++] = c;
                else overflow = 1;
                continue;
            }
            line[used] = 0;
            if (!overflow && lib_resolve_line(line, &resolved, &found) < 0) bad = 1;
            used = 0; overflow = 0;
        }
    }
    if (used && !overflow) { line[used] = 0; if (lib_resolve_line(line, &resolved, &found) < 0) bad = 1; }
    sys_close(fd);
    if (bad) return -2;
    if (!found) return 0;
    *vaddr = resolved; return 1;
}

INLINE u32 lib_read_word(u32 va) { return *(volatile u32 *)va; }

NOINLINE int lib_write_word(u32 va, u32 value)
{
    u32 page = va & ~0xfffu;
    if (sc3(NR_mprotect, page, 0x1000, PROT_READ | PROT_WRITE | PROT_EXEC) < 0) return -1;
    *(volatile u32 *)va = value;
    int flush_bad = sc3(NR_cacheflush, va, va + 4u, 0) < 0;
    int protect_bad = sc3(NR_mprotect, page, 0x1000, PROT_READ | PROT_EXEC) < 0;
    if (flush_bad || protect_bad || lib_read_word(va) != value) return -1;
    return 0;
}

NOINLINE int lib_set_guarded(log_context *log, u32 va, u32 expected, u32 desired)
{
    u32 cur = lib_read_word(va);
    if (cur == desired) return 0;
    if (cur != expected || lib_write_word(va, desired) < 0) {
        emit_text(log, "rfs3b1_libmpr_write=FAIL");
        if (lib_read_word(va) == desired) (void)lib_write_word(va, expected);
        return -1;
    }
    return 0;
}

NOINLINE int check_lib_words(log_context *log, u32 va, int target)
{
    u32 want = target ? 0x800b6358u : 0x800b6370u;
    if (lib_read_word(va) != want || lib_read_word(va + 4u) != 0x6307f44fu) {
        emit_text(log, "rfs3b1_libmpr_preimage=FAIL"); return -1;
    }
    return 0;
}

NOINLINE int emit_raw_words(long fd, log_context *log, const char *tag, u32 pa, u32 length)
{
    u8 bytes[16];
    for (u32 offset = 0; offset < length; offset += sizeof(bytes)) {
        if (pread_exact(fd, pa + offset, bytes, sizeof(bytes)) < 0) {
            emit_text(log, "rfs3b1_off_rawblk=READ_FAIL"); return -1;
        }
        char out[160]; u32 n = 0;
        append_lit(out, &n, "rawblk "); append_lit(out, &n, tag);
        append_char(out, &n, ' '); append_hex(out, &n, pa + PHYS_DELTA + offset);
        for (u32 i = 0; i < 4u; i++) {
            append_char(out, &n, ' '); append_hex(out, &n, load_u32(bytes + i * 4u));
        }
        if (emit_line(log, out, n) < 0) return -1;
    }
    return 0;
}

NOINLINE int restore_pointers(long fd, log_context *log)
{
    int failed = 0;
    for (u32 i = 0; i < N_POINTERS; i++) {
        u32 cur = 0;
        if (read_word(fd, POINTERS[i].pa, &cur) < 0 ||
            (cur != POINTERS[i].stock && cur != POINTERS[i].target)) {
            emit_text(log, "rfs3b1_pointer_restore=REFUSE"); return -1;
        }
    }
    for (u32 i = 0; i < N_POINTERS; i++) {
        u32 cur = 0;
        if (read_word(fd, POINTERS[i].pa, &cur) < 0 ||
            (cur != POINTERS[i].stock && cur != POINTERS[i].target) ||
            write_word(fd, POINTERS[i].pa, POINTERS[i].stock) < 0) failed = 1;
    }
    if (failed) emit_text(log, "rfs3b1_pointer_restore=FAIL");
    return failed ? -1 : 0;
}

NOINLINE int restore_rodata(long fd, log_context *log)
{
    int failed = 0;
    for (u32 i = 0; i < N_RODATA; i++) {
        u32 cur = 0;
        if (read_word(fd, RODATA[i].pa, &cur) < 0 ||
            (cur != RODATA[i].stock && cur != RODATA[i].target) ||
            write_word(fd, RODATA[i].pa, RODATA[i].stock) < 0) failed = 1;
    }
    if (failed) emit_text(log, "rfs3b1_rodata_restore=FAIL");
    return failed ? -1 : 0;
}

NOINLINE int clear_full_window(long fd, log_context *log)
{
    u8 zero[32] = {0}; u8 check[32];
    for (u32 offset = 0; offset < ZERO_LEN; offset += sizeof(zero))
        if (pwrite_exact(fd, ZERO_PA + offset, zero, sizeof(zero)) < 0) {
            emit_text(log, "rfs3b1_rollback_window_clear=FAIL"); return -1;
        }
    if (cacheflush(VT2_PA + PHYS_DELTA, VT2_LEN) < 0 ||
        cacheflush(PATHA_PA + PHYS_DELTA, PATHA_LEN) < 0 ||
        cacheflush(TRAMP_PA + PHYS_DELTA, TRAMP_LEN) < 0) {
        emit_text(log, "rfs3b1_rollback_window_clear=FAIL"); return -1;
    }
    for (u32 offset = 0; offset < ZERO_LEN; offset += sizeof(check)) {
        if (pread_exact(fd, ZERO_PA + offset, check, sizeof(check)) < 0) return -1;
        for (u32 i = 0; i < sizeof(check); i++) if (check[i]) return -1;
    }
    return 0;
}

NOINLINE int rollback_on(long fd, log_context *log, u32 libva)
{
    int bad = 0;
    if (restore_pointers(fd, log) < 0) return -1;
    if (lib_read_word(libva) == 0x800b6358u &&
        lib_set_guarded(log, libva, 0x800b6358u, 0x800b6370u) < 0) bad = 1;
    if (clear_full_window(fd, log) < 0) bad = 1;
    if (restore_rodata(fd, log) < 0) bad = 1;
    emit_text(log, bad ? "rfs3b1_rollback=PARTIAL" : "rfs3b1_rollback=PASS");
    return bad ? -1 : 0;
}

NOINLINE int read_patch_values(long fd, const word_patch *patch, u32 n, u32 *values)
{ return read_u32_array(fd, patch, n, values); }

NOINLINE int route_on(long fd, log_context *log)
{
    u32 row_values[N_RODATA], ptr_values[N_POINTERS], libva = 0;
    if (read_patch_values(fd, RODATA, N_RODATA, row_values) < 0 ||
        read_patch_values(fd, POINTERS, N_POINTERS, ptr_values) < 0) {
        emit_text(log, "rfs3b1_precheck=READ_FAIL"); return -1;
    }
    int rows_stock = all_patch_value(RODATA, row_values, N_RODATA, 0);
    int rows_target = all_patch_value(RODATA, row_values, N_RODATA, 1);
    int ptrs_stock = all_patch_value(POINTERS, ptr_values, N_POINTERS, 0);
    int ptrs_target = all_patch_value(POINTERS, ptr_values, N_POINTERS, 1);
    int map_state = find_libmpr_self(&libva);
    if (map_state != 1 || (!rows_stock && !rows_target) || (!ptrs_stock && !ptrs_target)) {
        emit_text(log, "rfs3b1_precheck=REFUSE mixed_or_unresolved_state"); return -2;
    }
    int active = rows_target && ptrs_target;
    if (check_lib_words(log, libva, active) < 0) return -3;
    if (active) {
        int intact = 1;
        for (u32 i = 0; i < 3u; i++) if (!verify_blob(fd, i)) intact = 0;
        u32 m0 = 0, m1 = 0;
        if (read_word(fd, SCRATCH_PA, &m0) < 0 || read_word(fd, CCH6_PA, &m1) < 0 ||
            m0 != 0x13373b10u || m1 != 0x13373b16u) intact = 0;
        if (!intact) { emit_text(log, "rfs3b1_active_state=REFUSE"); return -4; }
        if (emit_text(log, "rfs3b1_precheck=PASS already_armed=1") < 0) return -5;
        return emit_text(log, "rfs3b1_already_armed=4/4 rodata=12/12 libmpr=1/1");
    }
    if (!rows_stock || !ptrs_stock) { emit_text(log, "rfs3b1_precheck=REFUSE"); return -6; }
    int zero_state = check_zero_window(fd, log);
    if (zero_state != 0) { emit_text(log, "rfs3b1_precheck=REFUSE cold_window"); return -7; }
    if (emit_text(log, "rfs3b1_precheck=PASS") < 0) return -8;

    u32 pointers_written = 0;
    for (u32 i = 0; i < N_RODATA; i++) {
        if (write_word(fd, RODATA[i].pa, RODATA[i].target) < 0) {
            emit_text(log, "rfs3b1_rodata_write=FAIL");
            rollback_on(fd, log, libva); return -9;
        }
    }
    for (u32 i = 0; i < 3u; i++) {
        if (write_blob(fd, log, i) < 0) { rollback_on(fd, log, libva); return -10; }
    }
    if (write_word(fd, SCRATCH_PA, 0x13373b10u) < 0 ||
        write_word(fd, CCH6_PA, 0x13373b16u) < 0) {
        emit_text(log, "rfs3b1_magic_init=FAIL"); rollback_on(fd, log, libva); return -11;
    }
    for (u32 i = 0; i < N_POINTERS; i++) {
        if (write_word(fd, POINTERS[i].pa, POINTERS[i].target) < 0) {
            emit_text(log, "rfs3b1_pointer_publish=FAIL"); rollback_on(fd, log, libva); return -12;
        }
        pointers_written++;
    }
    (void)pointers_written;
    if (lib_set_guarded(log, libva, 0x800b6370u, 0x800b6358u) < 0) {
        rollback_on(fd, log, libva); return -13;
    }
    char out[96]; u32 n = 0;
    append_lit(out, &n, "rfs3b1_armed=4/4 rodata=12/12 libmpr=1/1");
    if (emit_line(log, out, n) < 0 || fsync_logs(log) < 0) {
        rollback_on(fd, log, libva); return -14;
    }
    return 0;
}

NOINLINE int route_off(long fd, log_context *log)
{
    u32 libva = 0, rows[N_RODATA], ptrs[N_POINTERS];
    if (read_patch_values(fd, RODATA, N_RODATA, rows) < 0 ||
        read_patch_values(fd, POINTERS, N_POINTERS, ptrs) < 0 ||
        find_libmpr_self(&libva) != 1) {
        emit_text(log, "rfs3b1_off_precheck=FAIL"); return -1;
    }
    for (u32 i = 0; i < N_RODATA; i++)
        if (rows[i] != RODATA[i].stock && rows[i] != RODATA[i].target) {
            emit_text(log, "rfs3b1_off_rodata=REFUSE"); return -2;
        }
    if (check_lib_words(log, libva, lib_read_word(libva) == 0x800b6358u) < 0) return -3;
    if (restore_pointers(fd, log) < 0) return -4;
    if (lib_set_guarded(log, libva,
                        lib_read_word(libva) == 0x800b6358u ? 0x800b6358u : 0x800b6370u,
                        0x800b6370u) < 0) return -5;
    if (emit_raw_words(fd, log, "vt_scratch", SCRATCH_PA, 0x40u) < 0 ||
        emit_raw_words(fd, log, "st3cch6", CCH6_PA, 0x60u) < 0 ||
        fsync_logs(log) < 0) {
        emit_text(log, "rfs3b1_off_snapshot_fsync=FAIL"); return -6;
    }
    if (emit_text(log, "rfs3b1_off_snapshot_fsync=PASS") < 0) return -7;
    for (u32 i = 0; i < 3u; i++) if (clear_blob(fd, log, i) < 0) return -8;
    if (restore_rodata(fd, log) < 0) return -9;
    if (emit_text(log, "rfs3b1_off=PASS scratch_preserved=1 rodata=12/12" ) < 0 ||
        fsync_logs(log) < 0) return -10;
    return 0;
}

__attribute__((visibility("default")))
int route_f_stage3b1_life(int on)
{
    log_context log; log.durable_fd = -1; log.mirror_fd = -1;
    log.fallback = 0; log.failed = 0; log.mountpoint[0] = 0;
    log.source[0] = 0; log.fstype[0] = 0; log.options[0] = 0;
    if (resolve_log_sink(&log) < 0) return -1;
    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        emit_text(&log, "rfs3b1_devmem=FAIL");
        if (log.durable_fd >= 0) sys_close(log.durable_fd);
        if (log.mirror_fd >= 0) sys_close(log.mirror_fd);
        return -2;
    }
    int result;
    if (!read_liro(fd)) { emit_text(&log, "rfs3b1_liro=FAIL"); result = -3; }
    else result = on ? route_on(fd, &log) : route_off(fd, &log);
    sys_close(fd);
    if (log.durable_fd >= 0) sys_close(log.durable_fd);
    if (log.mirror_fd >= 0 && log.mirror_fd != log.durable_fd) sys_close(log.mirror_fd);
    return result;
}

