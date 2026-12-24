/*
 * Route F Stage 3B-0 — read-only observation hooks.
 *
 * [Proven-from-firmware] The seven redirected pointer words, their stock
 * values, and the 0x480-byte zero window are pinned by the paired Unicorn
 * selftest against av-cam.bin.
 * [Inferred] The four state-table labels are event/state interpretations;
 * this module records the per-slot identity and does not assume which one
 * fires on a recording start.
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

#define NR_read 3
#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_fsync 118
#define NR_pread64 180
#define NR_pwrite64 181
#define NR_cacheflush 0xf0002u

#define PHYS_DELTA 0x60000000u
#define FW_PA 0x035c6000u
#define LIRO_PA 0x035c6000u
#define ZERO_PA 0x04695d00u
#define ZERO_LEN 0x480u
#define LATCH_SNAPSHOT_PA 0x04696140u
#define LATCH_SNAPSHOT_LEN 0x40u
#define VT2_PA 0x04695d00u
#define VTWRAP_PA 0x04695e40u
#define TRAMP_PA 0x04695f00u
#define VT2_LEN 0x74u
#define VTWRAP_LEN 0x9cu
#define TRAMP_LEN 0x100u
#define NSLOTS 7u
#define NBLOBS 3u
#define NSNAP 4u
#define MOUNT_LINE_MAX 512u
#define PATH_MAX 256u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

typedef struct {
    u32 pa;
    u32 stock;
    u32 target;
} pointer_slot;

typedef struct {
    u32 pa;
    u32 len;
    u32 va;
    const u32 *words;
    const char *name;
} code_blob;

typedef struct {
    long durable_fd;
    long mirror_fd;
    int fallback;
    int removable_rw_seen;
    int failed;
    char sink_path[PATH_MAX];
    char mountpoint[160];
    char source[128];
    char fstype[48];
    char options[128];
} log_context;

static const u8 LIRO_HEADER[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

/*
 * [Proven-from-firmware] The stock pointer words and target entry VAs match
 * the pinned 4.04 image. Evidence: test_route_f_stage3b0_unicorn.py.
 * [Inferred] cch/vsy event names below label the two table families.
 */
static const pointer_slot POINTERS[NSLOTS] = {
    {0x046a8650u, 0x636b12e5u, 0x64695d01u},
    {0x046a865cu, 0x636b17adu, 0x64695e41u},
    {0x046a8680u, 0x636b199du, 0x64695e4du},
    {0x04717b58u, 0x63d56f21u, 0x64695f01u},
    {0x04717b64u, 0x63d56f3du, 0x64695f29u},
    {0x04717978u, 0x63d5702du, 0x64695f51u},
    {0x04717984u, 0x63d57049u, 0x64695f79u},
};

/*
 * [Proven-from-firmware] These are fixed Thumb-2 read-only wrappers and
 * trampolines. The route's Unicorn checks decode and execute the exact bytes.
 */
static const u32 STAGE3B0_VT2[29] = {
    0x51ffe92du, 0x8300f3efu, 0x9300b081u, 0x4d15b308u,
    0xb94e68eeu, 0x602e4e14u, 0x6094f8d0u, 0xf8d0606eu,
    0x60ae609cu, 0x60ee2601u, 0x6bee4d10u, 0xf100b98eu,
    0x46a8077cu, 0xe8a8cf0fu, 0xcf0f000fu, 0x000fe8a8u,
    0xe8a8cf0fu, 0xcf07000fu, 0x0007e8a8u, 0xf8c82601u,
    0x9b006000u, 0x8800f383u, 0xe8bdb001u, 0xf8df51ffu,
    0xbf00f010u, 0x64695e00u, 0x13373b02u, 0x64696140u,
    0x636b12e5u,
};

static const u32 STAGE3B0_VTWRAP[39] = {
    0xb80af000u, 0xbf00bf00u, 0xbf00bf00u, 0xb81ef000u,
    0xbf00bf00u, 0xbf00bf00u, 0x51ffe92du, 0x8300f3efu,
    0x9300b081u, 0xf8df4c06u, 0xf000c01cu, 0x9b00f829u,
    0x8800f383u, 0xe8bdb001u, 0xf8df51ffu, 0xbf00f00cu,
    0x64695e10u, 0x13373b05u, 0x636b17adu, 0x51ffe92du,
    0x8300f3efu, 0x9300b081u, 0xf8df4c06u, 0xf000c01cu,
    0x9b00f80fu, 0x8800f383u, 0xe8bdb001u, 0xf8df51ffu,
    0xbf00f00cu, 0x64695e20u, 0x13373b0eu, 0x636b199du,
    0x68e6b158u, 0xf8c4b94eu, 0xf8d0c000u, 0x60666094u,
    0x609cf8d0u, 0x260160a6u, 0x477060e6u,
};

static const u32 STAGE3B0_TRAMPS[64] = {
    0x501fe92du, 0x8300f3efu, 0x4c05b408u, 0xf848f000u,
    0xf383bc08u, 0xe8bd8800u, 0xf8df501fu, 0xbf00f008u,
    0x64696000u, 0x63d56f21u, 0x501fe92du, 0x8300f3efu,
    0x4c05b408u, 0xf834f000u, 0xf383bc08u, 0xe8bd8800u,
    0xf8df501fu, 0xbf00f008u, 0x64696050u, 0x63d56f3du,
    0x501fe92du, 0x8300f3efu, 0x4c05b408u, 0xf820f000u,
    0xf383bc08u, 0xe8bd8800u, 0xf8df501fu, 0xbf00f008u,
    0x646960a0u, 0x63d5702du, 0x501fe92du, 0x8300f3efu,
    0x4c05b408u, 0xf80cf000u, 0xf383bc08u, 0xe8bd8800u,
    0xf8df501fu, 0xbf00f008u, 0x646960f0u, 0x63d57049u,
    0x31016861u, 0x43c9bf08u, 0x69216061u, 0xb330bb39u,
    0xb3216801u, 0x02c0f64bu, 0x6813440au, 0x2b013b01u,
    0x6893d81du, 0xd81a2b01u, 0xf8523303u, 0x4663c023u,
    0xf89cb1abu, 0xb9933004u, 0xc4033408u, 0xca0b3404u,
    0xca03c40bu, 0x4662c403u, 0xc40bca0bu, 0xc40bca0bu,
    0xc40bca0bu, 0xc401ca01u, 0x20013c50u, 0x47706120u,
};

static const u32 SNAPSHOT_PA[NSNAP] = {
    0x04696000u, 0x04696050u, 0x046960a0u, 0x046960f0u
};
static const u32 SNAPSHOT_MAGIC[NSNAP] = {
    0x13373b00u, 0x13373b01u, 0x13373b02u, 0x13373b03u
};
static const char POINTER_NAMES[NSLOTS][24] = {
    "vt_sfmc_timing[2]", "vt_sfmc_timing[5]", "vt_sfmc_timing[14]",
    "st3cch[6]", "st3cch[7]", "st3vsy[6]", "st3vsy[7]"
};
static const char SNAPSHOT_NAMES[NSNAP][5] = {
    "cch6", "cch7", "vsy6", "vsy7"
};

INLINE const char *pointer_name(u32 index)
{
    return POINTER_NAMES[index < NSLOTS ? index : NSLOTS - 1u];
}

INLINE const char *snapshot_name(u32 index)
{
    return SNAPSHOT_NAMES[index < NSNAP ? index : NSNAP - 1u];
}

INLINE u32 describe_blob(u32 index, code_blob *blob)
{
    if (index == 0) {
        blob->pa = VT2_PA;
        blob->len = VT2_LEN;
        blob->va = VT2_PA + PHYS_DELTA;
        blob->words = STAGE3B0_VT2;
        blob->name = "vt2";
    } else if (index == 1) {
        blob->pa = VTWRAP_PA;
        blob->len = VTWRAP_LEN;
        blob->va = VTWRAP_PA + PHYS_DELTA;
        blob->words = STAGE3B0_VTWRAP;
        blob->name = "vt5_vt14";
    } else {
        blob->pa = TRAMP_PA;
        blob->len = TRAMP_LEN;
        blob->va = TRAMP_PA + PHYS_DELTA;
        blob->words = STAGE3B0_TRAMPS;
        blob->name = "trampolines_helper";
    }
    return blob->len;
}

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

INLINE long sys_fsync(long fd)
{
    return sc3(NR_fsync, fd, 0, 0);
}

INLINE long sys_read(long fd, void *buffer, u32 count)
{
    return sc3(NR_read, fd, (long)buffer, count);
}

INLINE int sys_write_all(long fd, const char *buffer, u32 count)
{
    u32 done = 0;
    while (done < count) {
        long amount = sc3(NR_write, fd, (long)(buffer + done), count - done);
        if (amount <= 0 || (u32)amount > count - done) return -1;
        done += (u32)amount;
    }
    return 0;
}

INLINE int pread_exact(long fd, u32 pa, void *buffer, u32 count)
{
    u8 *dst = (u8 *)buffer;
    u32 done = 0;
    while (done < count) {
        u32 left = count - done;
        long amount = sc6(NR_pread64, fd, (long)(dst + done), left,
                          0, (long)(pa + done), 0);
        if (amount <= 0 || (u32)amount > left) return -1;
        done += (u32)amount;
    }
    return 0;
}

INLINE int pwrite_exact(long fd, u32 pa, const void *buffer, u32 count)
{
    const u8 *src = (const u8 *)buffer;
    u32 done = 0;
    while (done < count) {
        u32 left = count - done;
        long amount = sc6(NR_pwrite64, fd, (long)(src + done), left,
                          0, (long)(pa + done), 0);
        if (amount <= 0 || (u32)amount > left) return -1;
        done += (u32)amount;
    }
    return 0;
}

INLINE int cacheflush(u32 va, u32 size)
{
    return sc3(NR_cacheflush, (long)va, (long)(va + size), 0) < 0 ? -1 : 0;
}

INLINE u32 load_u32(const u8 *bytes)
{
    return (u32)bytes[0] | ((u32)bytes[1] << 8) |
           ((u32)bytes[2] << 16) | ((u32)bytes[3] << 24);
}

INLINE void store_u32(u8 *bytes, u32 value)
{
    bytes[0] = (u8)value;
    bytes[1] = (u8)(value >> 8);
    bytes[2] = (u8)(value >> 16);
    bytes[3] = (u8)(value >> 24);
}

INLINE u32 c_len(const char *s)
{
    u32 n = 0;
    while (s[n]) n++;
    return n;
}

INLINE int c_equal(const char *a, const char *b)
{
    u32 i = 0;
    while (a[i] && b[i] && a[i] == b[i]) i++;
    return a[i] == b[i];
}

INLINE void c_copy(char *dst, u32 cap, const char *src)
{
    u32 i = 0;
    if (!cap) return;
    while (i + 1u < cap && src[i]) {
        dst[i] = src[i];
        i++;
    }
    dst[i] = 0;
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
        append_char(line, n, digits[(value >> (u32)shift) & 0xfu]);
}

NOINLINE int emit_line(log_context *log, const char *line, u32 length)
{
    char output[512];
    if (length + 1u > sizeof(output)) {
        log->failed = 1;
        return -1;
    }
    for (u32 i = 0; i < length; i++) output[i] = line[i];
    output[length++] = '\n';

    long fds[2] = {log->durable_fd, log->mirror_fd};
    long previous = -1;
    for (u32 i = 0; i < 2u; i++) {
        if (fds[i] < 0 || fds[i] == previous) continue;
        previous = fds[i];
        if (sys_write_all(fds[i], output, length) < 0 ||
            sys_fsync(fds[i]) < 0) {
            log->failed = 1;
            return -1;
        }
    }
    return 0;
}

INLINE int fsync_logs(log_context *log)
{
    if (log->durable_fd >= 0 && sys_fsync(log->durable_fd) < 0) {
        log->failed = 1;
        return -1;
    }
    if (log->mirror_fd >= 0 && log->mirror_fd != log->durable_fd &&
        sys_fsync(log->mirror_fd) < 0) {
        log->failed = 1;
        return -1;
    }
    return 0;
}

INLINE int emit_text(log_context *log, const char *text)
{
    return emit_line(log, text, c_len(text));
}

INLINE int emit_value(log_context *log, const char *prefix, u32 value)
{
    char line[192];
    u32 n = 0;
    append_lit(line, &n, prefix);
    append_hex(line, &n, value);
    return emit_line(log, line, n);
}

INLINE int emit_pointer(log_context *log, const char *phase, u32 index,
                        const pointer_slot *slot, u32 value)
{
    char line[192];
    u32 n = 0;
    append_lit(line, &n, "pointer ");
    append_lit(line, &n, phase);
    append_char(line, &n, ' ');
    append_lit(line, &n, pointer_name(index));
    append_lit(line, &n, " va=");
    append_hex(line, &n, slot->pa + PHYS_DELTA);
    append_lit(line, &n, " value=");
    append_hex(line, &n, value);
    append_lit(line, &n, " stock=");
    append_hex(line, &n, slot->stock);
    return emit_line(log, line, n);
}

INLINE void decode_mount_path(char *dst, u32 cap, const char *src)
{
    u32 out = 0;
    if (!cap) return;
    for (u32 i = 0; src[i] && out + 1u < cap; i++) {
        if (src[i] == '\\' && src[i + 1u] && src[i + 2u] && src[i + 3u]) {
            if (src[i + 1u] >= '0' && src[i + 1u] <= '7' &&
                src[i + 2u] >= '0' && src[i + 2u] <= '7' &&
                src[i + 3u] >= '0' && src[i + 3u] <= '7') {
                u32 value = (u32)(src[i + 1u] - '0') * 64u +
                            (u32)(src[i + 2u] - '0') * 8u +
                            (u32)(src[i + 3u] - '0');
                dst[out++] = (char)value;
                i += 3u;
                continue;
            }
        }
        dst[out++] = src[i];
    }
    dst[out] = 0;
}

INLINE int has_mount_option(const char *options, const char *wanted)
{
    u32 start = 0;
    u32 wanted_len = c_len(wanted);
    for (u32 i = 0;; i++) {
        if (options[i] == ',' || options[i] == 0) {
            if (i - start == wanted_len) {
                u32 j = 0;
                while (j < wanted_len && options[start + j] == wanted[j]) j++;
                if (j == wanted_len) return 1;
            }
            if (!options[i]) break;
            start = i + 1u;
        }
    }
    return 0;
}

INLINE int ignored_fs(const char *fs)
{
    return c_equal(fs, "tmpfs") || c_equal(fs, "rootfs") ||
           c_equal(fs, "proc") || c_equal(fs, "sysfs") ||
           c_equal(fs, "devtmpfs") || c_equal(fs, "devpts") ||
           c_equal(fs, "ramfs");
}

INLINE int removable_fs(const char *fs)
{
    return c_equal(fs, "vfat") || c_equal(fs, "exfat") ||
           c_equal(fs, "msdos");
}

INLINE void copy_decoded(char *dst, u32 cap, const char *src)
{
    decode_mount_path(dst, cap, src);
}

typedef struct {
    int present;
    char mountpoint[160];
    char source[128];
    char fstype[48];
    char options[128];
} mount_entry;

INLINE int parse_mount_line(char *line, mount_entry *entry)
{
    char *fields[4];
    u32 field_count = 0;
    char *p = line;
    while (*p && field_count < 4u) {
        while (*p == ' ' || *p == '\t') p++;
        if (!*p) break;
        fields[field_count++] = p;
        while (*p && *p != ' ' && *p != '\t') p++;
        if (*p) *p++ = 0;
    }
    if (field_count < 4u) return -1;
    c_copy(entry->source, sizeof(entry->source), fields[0]);
    copy_decoded(entry->mountpoint, sizeof(entry->mountpoint), fields[1]);
    c_copy(entry->fstype, sizeof(entry->fstype), fields[2]);
    c_copy(entry->options, sizeof(entry->options), fields[3]);
    entry->present = 1;
    return 0;
}

INLINE int make_log_path(char *path, u32 cap, const char *mountpoint)
{
    static const char filename[] = "route_f_stage3b0.log";
    u32 n = 0;
    if (!cap) return -1;
    while (mountpoint[n] && n + 1u < cap) {
        path[n] = mountpoint[n];
        n++;
    }
    if (mountpoint[n]) return -1;
    if (n == 0u || path[n - 1u] != '/') {
        if (n + 1u >= cap) return -1;
        path[n++] = '/';
    }
    for (u32 i = 0; filename[i]; i++) {
        if (n + 1u >= cap) return -1;
        path[n++] = filename[i];
    }
    path[n] = 0;
    return 0;
}

NOINLINE long try_mount_log(const mount_entry *entry, char *path, u32 path_cap)
{
    if (!entry->present || ignored_fs(entry->fstype) ||
        !removable_fs(entry->fstype) ||
        !has_mount_option(entry->options, "rw")) return -1;
    if (make_log_path(path, path_cap, entry->mountpoint) < 0) return -1;
    return sys_open(path, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
}

NOINLINE int resolve_log_sink(log_context *log)
{
    static const char mounts_path[] = "/proc/mounts";
    static const char fallback_path[] = "/tmp_bt/mods/route_f_stage3b0.log";
    char chunk[256];
    char line[MOUNT_LINE_MAX];
    char try_path[PATH_MAX];
    u32 used = 0;
    log->removable_rw_seen = 0;
    long mounts_fd = sys_open(mounts_path, O_RDONLY, 0);
    long durable = -1;

    if (mounts_fd >= 0) {
        for (;;) {
            long amount = sys_read(mounts_fd, chunk, sizeof(chunk));
            if (amount < 0 || (u32)amount > sizeof(chunk)) break;
            if (amount == 0) break;
            for (u32 i = 0; i < (u32)amount; i++) {
                char c = chunk[i];
                if (c == '\n') {
                    line[used] = 0;
                    mount_entry entry;
                    entry.present = 0;
                    if (parse_mount_line(line, &entry) == 0 &&
                        !ignored_fs(entry.fstype) && removable_fs(entry.fstype) &&
                        has_mount_option(entry.options, "rw")) {
                        log->removable_rw_seen = 1;
                        durable = try_mount_log(&entry, try_path,
                                                sizeof(try_path));
                        if (durable >= 0) {
                            c_copy(log->sink_path, sizeof(log->sink_path), try_path);
                            c_copy(log->mountpoint, sizeof(log->mountpoint),
                                   entry.mountpoint);
                            c_copy(log->source, sizeof(log->source), entry.source);
                            c_copy(log->fstype, sizeof(log->fstype), entry.fstype);
                            c_copy(log->options, sizeof(log->options), entry.options);
                            break;
                        }
                    }
                    used = 0;
                } else if (used + 1u < sizeof(line)) {
                    line[used++] = c;
                } else {
                    used = 0;
                }
            }
            if (durable >= 0) break;
        }
        if (durable < 0 && used) {
            line[used] = 0;
            mount_entry entry;
            entry.present = 0;
            if (parse_mount_line(line, &entry) == 0 &&
                !ignored_fs(entry.fstype) && removable_fs(entry.fstype) &&
                has_mount_option(entry.options, "rw")) {
                log->removable_rw_seen = 1;
                durable = try_mount_log(&entry, try_path, sizeof(try_path));
                if (durable >= 0) {
                    c_copy(log->sink_path, sizeof(log->sink_path), try_path);
                    c_copy(log->mountpoint, sizeof(log->mountpoint), entry.mountpoint);
                    c_copy(log->source, sizeof(log->source), entry.source);
                    c_copy(log->fstype, sizeof(log->fstype), entry.fstype);
                    c_copy(log->options, sizeof(log->options), entry.options);
                }
            }
        }
        (void)sys_close(mounts_fd);
    }

    long mirror = sys_open(fallback_path,
                           O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (mirror < 0) {
        if (durable >= 0) (void)sys_close(durable);
        return -1;
    }
    if (durable >= 0) {
        log->durable_fd = durable;
        log->mirror_fd = mirror;
        log->fallback = 0;
        return 0;
    }

    log->durable_fd = mirror;
    log->mirror_fd = -1;
    log->fallback = 1;
    c_copy(log->sink_path, sizeof(log->sink_path), fallback_path);
    c_copy(log->mountpoint, sizeof(log->mountpoint), "none");
    c_copy(log->source, sizeof(log->source), "none");
    c_copy(log->fstype, sizeof(log->fstype), "none");
    c_copy(log->options, sizeof(log->options), "none");
    return 0;
}

NOINLINE int emit_sink_choice(log_context *log)
{
    char line[512];
    u32 n = 0;
    if (log->fallback) {
        append_lit(line, &n, "rfs3b0_sink=NON-DURABLE path=");
        append_lit(line, &n, log->sink_path);
        if (log->removable_rw_seen) {
            append_lit(line, &n, " why=vfat/exfat/msdos rw mount found but log open failed");
        } else {
            append_lit(line, &n, " why=no vfat/exfat/msdos rw mount in /proc/mounts");
        }
        append_lit(line, &n, "; this sink will not survive a reset");
    } else {
        append_lit(line, &n, "sink mount=");
        append_lit(line, &n, log->mountpoint);
        append_lit(line, &n, " source=");
        append_lit(line, &n, log->source);
        append_lit(line, &n, " fs=");
        append_lit(line, &n, log->fstype);
        append_lit(line, &n, " opts=");
        append_lit(line, &n, log->options);
        append_lit(line, &n, " why=/proc/mounts rw entry and O_SYNC log open succeeded; mirror=");
        append_lit(line, &n, "/tmp_bt/mods/route_f_stage3b0.log");
    }
    return emit_line(log, line, n);
}

INLINE int bytes_equal(const u8 *a, const u8 *b, u32 length)
{
    for (u32 i = 0; i < length; i++) if (a[i] != b[i]) return 0;
    return 1;
}

INLINE int read_word(long fd, u32 pa, u32 *value)
{
    u8 bytes[4];
    if (pread_exact(fd, pa, bytes, sizeof(bytes)) < 0) return -1;
    *value = load_u32(bytes);
    return 0;
}

INLINE int write_word_verified(long fd, u32 pa, u32 value)
{
    u8 expected[4];
    u32 actual = 0;
    store_u32(expected, value);
    if (pwrite_exact(fd, pa, expected, sizeof(expected)) < 0) return -1;
    if (read_word(fd, pa, &actual) < 0 || actual != value) return -1;
    return 0;
}

INLINE int read_liro(long fd)
{
    u8 got[sizeof(LIRO_HEADER)];
    return pread_exact(fd, LIRO_PA, got, sizeof(got)) == 0 &&
           bytes_equal(got, LIRO_HEADER, sizeof(got));
}

NOINLINE int check_zero_window(long fd, log_context *log)
{
    u8 bytes[32];
    for (u32 offset = 0; offset < ZERO_LEN; offset += sizeof(bytes)) {
        if (pread_exact(fd, ZERO_PA + offset, bytes, sizeof(bytes)) < 0) {
            (void)emit_value(log, "window 0x480 read-error pa=", ZERO_PA + offset);
            return -1;
        }
        for (u32 i = 0; i < sizeof(bytes); i++) {
            if (bytes[i] != 0) {
                char line[128];
                u32 n = 0;
                append_lit(line, &n, "rfs3b0_precheck_zero=DIRTY va=");
                append_hex(line, &n, ZERO_PA + PHYS_DELTA + offset + i);
                append_lit(line, &n, " value=");
                append_hex(line, &n, bytes[i]);
                (void)emit_line(log, line, n);
                return 1;
            }
        }
    }
    (void)emit_text(log, "rfs3b0_precheck_zero=PASS (0x480 B)");
    return 0;
}

NOINLINE int blob_matches(long fd, const code_blob *blob)
{
    u8 got[TRAMP_LEN];
    u32 length = blob->len;
    if (length > sizeof(got)) return 0;
    if (pread_exact(fd, blob->pa, got, length) < 0) return 0;
    return bytes_equal(got, (const u8 *)blob->words, length);
}

NOINLINE int blob_zero(long fd, const code_blob *blob)
{
    u8 got[TRAMP_LEN];
    if (blob->len > sizeof(got) ||
        pread_exact(fd, blob->pa, got, blob->len) < 0) return 0;
    for (u32 i = 0; i < blob->len; i++) if (got[i]) return 0;
    return 1;
}

NOINLINE int write_blob(long fd, log_context *log, const code_blob *blob)
{
    if (pwrite_exact(fd, blob->pa, blob->words, blob->len) < 0 ||
        cacheflush(blob->va, blob->len) < 0 ||
        !blob_matches(fd, blob)) {
        char line[128];
        u32 n = 0;
        append_lit(line, &n, "blob ");
        append_lit(line, &n, blob->name);
        append_lit(line, &n, " write_verify=FAIL va=");
        append_hex(line, &n, blob->va);
        (void)emit_line(log, line, n);
        return -1;
    }
    char line[128];
    u32 n = 0;
    append_lit(line, &n, "blob ");
    append_lit(line, &n, blob->name);
    append_lit(line, &n, " write_verify=PASS va=");
    append_hex(line, &n, blob->va);
    append_lit(line, &n, " bytes=");
    append_hex(line, &n, blob->len);
    return emit_line(log, line, n);
}

NOINLINE int restore_pointers(long fd, log_context *log, const char *phase)
{
    u32 current[NSLOTS];
    for (u32 i = 0; i < NSLOTS; i++) {
        if (read_word(fd, POINTERS[i].pa, &current[i]) < 0) {
            (void)emit_pointer(log, "restore-read-error", i, &POINTERS[i], 0xffffffffu);
            return -1;
        }
    }
    int failed = 0;
    for (u32 i = 0; i < NSLOTS; i++) {
        if (write_word_verified(fd, POINTERS[i].pa, POINTERS[i].stock) < 0) {
            (void)emit_pointer(log, "restore-fail", i, &POINTERS[i], current[i]);
            failed = 1;
        } else {
            (void)emit_pointer(log, phase, i, &POINTERS[i], POINTERS[i].stock);
        }
    }
    return failed ? -1 : 0;
}

NOINLINE int clear_window(long fd, log_context *log)
{
    u8 zeroes[ZERO_LEN];
    u8 verify[32];
    for (u32 i = 0; i < sizeof(zeroes); i++) zeroes[i] = 0;
    if (pwrite_exact(fd, ZERO_PA, zeroes, sizeof(zeroes)) < 0 ||
        cacheflush(ZERO_PA + PHYS_DELTA, ZERO_LEN) < 0) {
        (void)emit_text(log, "rollback window_clear=FAIL");
        return -1;
    }
    for (u32 offset = 0; offset < ZERO_LEN; offset += sizeof(verify)) {
        if (pread_exact(fd, ZERO_PA + offset, verify, sizeof(verify)) < 0) {
            (void)emit_text(log, "rollback window_verify=FAIL");
            return -1;
        }
        for (u32 i = 0; i < sizeof(verify); i++) {
            if (verify[i]) {
                (void)emit_value(log, "rollback window_nonzero_va=",
                                 ZERO_PA + PHYS_DELTA + offset + i);
                return -1;
            }
        }
    }
    (void)emit_text(log, "rollback window_clear=PASS bytes=0x480");
    return 0;
}

NOINLINE int rollback_on(long fd, log_context *log, const char *reason)
{
    (void)emit_text(log, reason);
    if (restore_pointers(fd, log, "rollback-stock") < 0) {
        (void)emit_text(log, "rollback stopped: pointer restore failed");
        return -1;
    }
    return clear_window(fd, log);
}

NOINLINE int initialize_snapshot_magic(long fd, log_context *log)
{
    for (u32 i = 0; i < NSNAP; i++) {
        if (write_word_verified(fd, SNAPSHOT_PA[i], SNAPSHOT_MAGIC[i]) < 0) {
            (void)emit_text(log, "scratch magic initialize=FAIL");
            return -1;
        }
        char line[128];
        u32 n = 0;
        append_lit(line, &n, "scratch ");
        append_lit(line, &n, snapshot_name(i));
        append_lit(line, &n, " magic_verify=PASS va=");
        append_hex(line, &n, SNAPSHOT_PA[i] + PHYS_DELTA);
        if (emit_line(log, line, n) < 0) return -1;
    }
    return 0;
}

NOINLINE int route_on(long fd, log_context *log)
{
    u32 values[NSLOTS];
    int all_stock = 1;
    int all_target = 1;
    for (u32 i = 0; i < NSLOTS; i++) {
        if (read_word(fd, POINTERS[i].pa, &values[i]) < 0) {
            (void)emit_pointer(log, "stock-read-error", i, &POINTERS[i], 0xffffffffu);
            return -10;
        }
        (void)emit_pointer(log, "readback", i, &POINTERS[i], values[i]);
        if (values[i] != POINTERS[i].stock) all_stock = 0;
        if (values[i] != POINTERS[i].target) all_target = 0;
    }

    if (all_target) {
        int intact = 1;
        for (u32 i = 0; i < NBLOBS; i++) {
            code_blob blob;
            (void)describe_blob(i, &blob);
            if (!blob_matches(fd, &blob)) intact = 0;
            char line[128];
            u32 n = 0;
            append_lit(line, &n, "blob ");
            append_lit(line, &n, blob.name);
            append_lit(line, &n, " active_verify=");
            append_lit(line, &n, blob_matches(fd, &blob) ? "PASS" : "FAIL");
            (void)emit_line(log, line, n);
        }
        if (intact) {
            (void)emit_text(log, "window 0x480 result=active-on; code blobs match");
            return 0;
        }
        if (restore_pointers(fd, log, "rollback-stock") < 0) return -11;
        (void)emit_text(log, "refuse active pointers with a mismatched code blob");
        return -12;
    }

    int window_state = check_zero_window(fd, log);
    if (!all_stock) {
        if (restore_pointers(fd, log, "rollback-stock") < 0) return -13;
        (void)emit_text(log, "refuse: at least one pointer differs from both pinned states");
        return -14;
    }
    if (window_state != 0) {
        (void)emit_text(log, "refuse: cold window is not fully zero");
        return -15;
    }

    for (u32 i = 0; i < NBLOBS; i++) {
        code_blob blob;
        (void)describe_blob(i, &blob);
        if (write_blob(fd, log, &blob) < 0) {
            (void)rollback_on(fd, log, "rollback after blob write or verify failure");
            return -16;
        }
    }
    if (initialize_snapshot_magic(fd, log) < 0) {
        (void)rollback_on(fd, log, "rollback after scratch initialization failure");
        return -17;
    }

    for (u32 i = 0; i < NSLOTS; i++) {
        if (write_word_verified(fd, POINTERS[i].pa, POINTERS[i].target) < 0) {
            (void)emit_pointer(log, "publish-fail", i, &POINTERS[i], POINTERS[i].target);
            (void)rollback_on(fd, log, "rollback after pointer publication failure");
            return -18;
        }
        if (emit_pointer(log, "published", i, &POINTERS[i], POINTERS[i].target) < 0) {
            (void)rollback_on(fd, log, "rollback after publication log failure");
            return -19;
        }
    }
    (void)emit_text(log, "route_f_stage3b0_on=PASS geometry_writes=0");
    if (emit_text(log, "rfs3b0_armed=7/7") < 0) {
        (void)rollback_on(fd, log, "rollback after armed log failure");
        return -20;
    }
    return 0;
}

NOINLINE int log_snapshot(long fd, log_context *log, u32 index)
{
    u32 pa = SNAPSHOT_PA[index];
    u8 bytes[16];
    for (u32 offset = 0; offset < 0x50u; offset += sizeof(bytes)) {
        if (pread_exact(fd, pa + offset, bytes, sizeof(bytes)) < 0) {
            (void)emit_text(log, "off snapshot read=FAIL");
            return -1;
        }
        char line[160];
        u32 n = 0;
        append_lit(line, &n, "off slot=");
        append_lit(line, &n, snapshot_name(index));
        append_lit(line, &n, " va=");
        append_hex(line, &n, pa + PHYS_DELTA + offset);
        append_lit(line, &n, " bytes=");
        for (u32 i = 0; i < sizeof(bytes); i++) append_hex(line, &n, bytes[i]);
        if (emit_line(log, line, n) < 0) return -1;
    }
    return 0;
}

NOINLINE int log_all_snapshots(long fd, log_context *log)
{
    for (u32 i = 0; i < NSNAP; i++)
        if (log_snapshot(fd, log, i) < 0) return -1;
    return 0;
}

NOINLINE int log_latch_snapshot(long fd, log_context *log)
{
    u8 bytes[16];
    for (u32 offset = 0; offset < LATCH_SNAPSHOT_LEN; offset += sizeof(bytes)) {
        if (pread_exact(fd, LATCH_SNAPSHOT_PA + offset, bytes, sizeof(bytes)) < 0) {
            (void)emit_text(log, "off latch snapshot read=FAIL");
            return -1;
        }
        char line[192];
        u32 n = 0;
        append_lit(line, &n, "off latch va=");
        append_hex(line, &n, LATCH_SNAPSHOT_PA + PHYS_DELTA + offset);
        append_lit(line, &n, " bytes=");
        for (u32 i = 0; i < sizeof(bytes); i++) append_hex(line, &n, bytes[i]);
        if (emit_line(log, line, n) < 0) return -1;
    }
    return 0;
}

NOINLINE int blobs_known(long fd)
{
    for (u32 i = 0; i < NBLOBS; i++) {
        code_blob blob;
        (void)describe_blob(i, &blob);
        if (!blob_zero(fd, &blob) && !blob_matches(fd, &blob)) return 0;
    }
    return 1;
}

NOINLINE int clear_blob(long fd, log_context *log, const code_blob *blob)
{
    u8 zeroes[TRAMP_LEN];
    for (u32 i = 0; i < blob->len; i++) zeroes[i] = 0;
    if (blob_zero(fd, blob)) {
        char line[128];
        u32 n = 0;
        append_lit(line, &n, "blob ");
        append_lit(line, &n, blob->name);
        append_lit(line, &n, " clear=already-zero");
        return emit_line(log, line, n);
    }
    if (pwrite_exact(fd, blob->pa, zeroes, blob->len) < 0 ||
        cacheflush(blob->va, blob->len) < 0 ||
        !blob_zero(fd, blob)) {
        (void)emit_text(log, "off blob clear=FAIL");
        return -1;
    }
    char line[128];
    u32 n = 0;
    append_lit(line, &n, "blob ");
    append_lit(line, &n, blob->name);
    append_lit(line, &n, " clear=PASS");
    return emit_line(log, line, n);
}

NOINLINE int route_off(long fd, log_context *log)
{
    if (restore_pointers(fd, log, "restored-stock") < 0) {
        (void)emit_text(log, "off stopped: pointer restore failed");
        return -30;
    }
    (void)emit_text(log, "off pointers restored before snapshots and blob clearing");
    if (log_all_snapshots(fd, log) < 0) return -31;
    if (log_latch_snapshot(fd, log) < 0 || fsync_logs(log) < 0) return -31;
    if (emit_text(log, "off snapshots fsync=PASS slots=4 latch=0x40") < 0) return -31;
    if (!blobs_known(fd)) {
        (void)emit_text(log, "off refuse: a code blob differs from both zero and pinned bytes");
        return -32;
    }
    for (u32 i = 0; i < NBLOBS; i++) {
        code_blob blob;
        (void)describe_blob(i, &blob);
        if (clear_blob(fd, log, &blob) < 0) return -33;
    }
    (void)emit_text(log, "route_f_stage3b0_off=PASS snapshots_preserved=1");
    return 0;
}

__attribute__((visibility("default")))
int route_f_stage3b0_life(int on)
{
    log_context log;
    log.durable_fd = -1;
    log.mirror_fd = -1;
    log.fallback = 0;
    log.removable_rw_seen = 0;
    log.failed = 0;
    log.sink_path[0] = 0;
    log.mountpoint[0] = 0;
    log.source[0] = 0;
    log.fstype[0] = 0;
    log.options[0] = 0;
    if (resolve_log_sink(&log) < 0) return -1;
    if (emit_sink_choice(&log) < 0) {
        if (log.mirror_fd >= 0) (void)sys_close(log.mirror_fd);
        if (log.durable_fd >= 0) (void)sys_close(log.durable_fd);
        return -2;
    }

    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        (void)emit_text(&log, "devmem open=FAIL");
        if (log.mirror_fd >= 0) (void)sys_close(log.mirror_fd);
        (void)sys_close(log.durable_fd);
        return -3;
    }
    int result;
    if (!read_liro(fd)) {
        (void)emit_text(&log, "LIRO guard=FAIL");
        result = -4;
    } else {
        (void)emit_text(&log, on ? "route_f_stage3b0_begin on=1" :
                                   "route_f_stage3b0_begin on=0");
        result = on ? route_on(fd, &log) : route_off(fd, &log);
    }
    (void)sys_close(fd);
    if (log.mirror_fd >= 0) (void)sys_close(log.mirror_fd);
    (void)sys_close(log.durable_fd);
    return result;
}
