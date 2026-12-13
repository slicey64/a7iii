/*
 * Read-only process and libmpr mapping snapshot for the A7 III (SMOD v2).
 *
 * This module only reads procfs and writes one log line at a time.  It never
 * opens /dev/mem and contains no write-to-memory, ptrace, or protection-change
 * syscall path.  Scratch storage is on the lifecycle stack; no .data/.bss.
 */
typedef unsigned int u32;
typedef int s32;

#define NR_read     3
#define NR_write    4
#define NR_open     5
#define NR_close    6
#define NR_getpid   20
#define NR_pread64  180

#define O_RDONLY    0
#define O_WRONLY    1
#define O_CREAT     64
#define O_APPEND    1024

#define INLINE static __attribute__((always_inline)) inline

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

INLINE long sys_read(int fd, void *buf, int count)
{
    return sc3(NR_read, fd, (long)buf, count);
}

INLINE void emit_line(const char *buf, int len)
{
    int fd = sys_open("/tmp_bt/mods/libmpr_enum.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) {
        (void)sc3(NR_write, fd, (long)buf, len);
        sys_close(fd);
    }
}

INLINE void put_char(char *out, int *n, char c)
{
    out[(*n)++] = c;
}

INLINE void put_lit(char *out, int *n, const char *s)
{
    while (*s) out[(*n)++] = *s++;
}

INLINE void put_u32(char *out, int *n, u32 v)
{
    char rev[10];
    int used = 0;
    do {
        rev[used++] = (char)('0' + (v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (used) out[(*n)++] = rev[--used];
}

INLINE void put_s32(char *out, int *n, s32 v)
{
    if (v < 0) {
        put_char(out, n, '-');
        put_u32(out, n, (u32)(-v));
    } else {
        put_u32(out, n, (u32)v);
    }
}

INLINE void put_hex32(char *out, int *n, u32 v)
{
    const char *digits = "0123456789abcdef";
    for (int shift = 28; shift >= 0; shift -= 4)
        out[(*n)++] = digits[(v >> shift) & 0xfu];
}

INLINE void put_hex_byte(char *out, int *n, unsigned char v)
{
    const char *digits = "0123456789abcdef";
    out[(*n)++] = digits[(v >> 4) & 0xfu];
    out[(*n)++] = digits[v & 0xfu];
}

INLINE void path_pid(char *path, u32 pid, const char *tail)
{
    int n = 0;
    put_lit(path, &n, "/proc/");
    put_u32(path, &n, pid);
    put_lit(path, &n, tail);
    path[n] = '\0';
}

/* Returns the updated prefix length, or -1 when a complete token was seen. */
INLINE int token_step(const char *needle, int state, char c)
{
    if (c == needle[state]) {
        state++;
        if (needle[state] == '\0') return -1;
        return state;
    }
    return c == needle[0] ? 1 : 0;
}

INLINE int hex_value(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

INLINE int read_hex_field(const char *line, int len, int *pos, u32 *value)
{
    int p = *pos;
    int digits = 0;
    u32 v = 0;
    while (p < len) {
        int d = hex_value(line[p]);
        if (d < 0) break;
        if (digits == 8) return 0;
        v = (v << 4) | (u32)d;
        digits++;
        p++;
    }
    if (digits == 0) return 0;
    *pos = p;
    *value = v;
    return 1;
}

/*
 * Process one complete maps line.  tokens uses bit 0=libmpr, 1=libObj,
 * 2=libMWF, 3=libmprctrl.  The token matcher sees the whole streamed line,
 * including any path bytes after the bounded 255-byte parse prefix.
 */
INLINE void maps_line(const char *line, int len, unsigned int tokens,
                      unsigned int *flags, int *found, u32 *base, u32 *pgoff)
{
    u32 start, end, off;
    int p = 0;
    int perm_start, perm_end;
    int writable = 0;
    int rx;

    if (tokens & 2u) *flags |= 1u;
    if (tokens & 4u) *flags |= 2u;
    if (tokens & 8u) *flags |= 4u;
    if (!(tokens & 1u)) return;

    if (!read_hex_field(line, len, &p, &start) || p >= len || line[p] != '-') return;
    p++;
    if (!read_hex_field(line, len, &p, &end) || end < start) return;
    if (p >= len || line[p] != ' ') return;
    while (p < len && line[p] == ' ') p++;
    perm_start = p;
    while (p < len && line[p] != ' ') {
        if (line[p] == 'w') writable = 1;
        p++;
    }
    perm_end = p;
    rx = perm_end - perm_start >= 3 && line[perm_start] == 'r' && line[perm_start + 2] == 'x';
    if (writable) *flags |= 8u;
    while (p < len && line[p] == ' ') p++;
    if (!read_hex_field(line, len, &p, &off)) return;

    if (!*found && rx && off <= 0x85d630u &&
        (0x85d7d8u + 4u - off) <= (end - start)) {
        *base = start;
        *pgoff = off;
        *found = 1;
    }
}

INLINE void emit_memerr(char *out, int pid, int err)
{
    int n = 0;
    put_lit(out, &n, "lm pid=");
    put_u32(out, &n, (u32)pid);
    put_lit(out, &n, " memerr=");
    put_s32(out, &n, err);
    put_char(out, &n, '\n');
    emit_line(out, n);
}

INLINE void emit_hit(char *out, int pid, const char *comm, u32 base, u32 pgoff,
                     const unsigned char *words, unsigned int flags)
{
    int n = 0;
    u32 va = base + (0x85d630u - pgoff);
    put_lit(out, &n, "lm pid=");
    put_u32(out, &n, (u32)pid);
    put_lit(out, &n, " comm=");
    put_lit(out, &n, comm);
    put_lit(out, &n, " base=");
    put_hex32(out, &n, base);
    put_lit(out, &n, " pgoff=");
    put_hex32(out, &n, pgoff);
    put_lit(out, &n, " va=");
    put_hex32(out, &n, va);
    put_lit(out, &n, " w0=");
    for (int i = 0; i < 4; i++) put_hex_byte(out, &n, words[i]);
    put_lit(out, &n, " w1=");
    for (int i = 4; i < 8; i++) put_hex_byte(out, &n, words[i]);
    put_lit(out, &n, " w2=");
    for (int i = 8; i < 12; i++) put_hex_byte(out, &n, words[i]);
    put_lit(out, &n, " f=");
    put_char(out, &n, (flags & 1u) ? 'O' : '-');
    put_char(out, &n, (flags & 2u) ? 'M' : '-');
    put_char(out, &n, (flags & 4u) ? 'C' : '-');
    if (flags & 8u) put_char(out, &n, 'W');
    put_char(out, &n, '\n');
    emit_line(out, n);
}

/* SMOD v2 lifecycle entry: ON and OFF intentionally perform the same scan. */
__attribute__((visibility("default")))
int libmpr_enum_life(void *bss, int on)
{
    char chunk[256];
    char line[256];
    char path[32];
    char out[192];
    int out_len;
    int self;
    int yfd;
    int yama_found = 0;
    char yama_value = 0;
    u32 scanned = 0;
    u32 hits = 0;
    unsigned int emitted = 0;

    (void)bss;
    self = (int)sc3(NR_getpid, 0, 0, 0);
    out_len = 0;
    put_lit(out, &out_len, "lm_begin on=");
    put_char(out, &out_len, on ? '1' : '0');
    put_lit(out, &out_len, " self=");
    put_s32(out, &out_len, self);
    put_char(out, &out_len, '\n');
    emit_line(out, out_len);

    yfd = sys_open("/proc/sys/kernel/yama/ptrace_scope", O_RDONLY, 0);
    if (yfd >= 0) {
        for (;;) {
            long nr = sys_read(yfd, chunk, (int)sizeof(chunk));
            if (nr <= 0) break;
            for (int i = 0; i < (int)nr; i++) {
                if (chunk[i] != '\0') {
                    yama_value = chunk[i];
                    yama_found = 1;
                    break;
                }
            }
            if (yama_found) break;
        }
        sys_close(yfd);
    }
    out_len = 0;
    put_lit(out, &out_len, "lm_yama ");
    if (yama_found) put_char(out, &out_len, yama_value);
    else put_lit(out, &out_len, "absent");
    put_char(out, &out_len, '\n');
    emit_line(out, out_len);

    for (u32 pid = 1; pid <= 32768u; pid++) {
        int fd;
        int line_len = 0;
        int overlong = 0;
        int mpr_state = 0, obj_state = 0, mwf_state = 0, ctrl_state = 0;
        unsigned int tokens = 0;
        unsigned int flags = 0;
        int found = 0;
        u32 base = 0, pgoff = 0;

        path_pid(path, pid, "/maps");
        fd = sys_open(path, O_RDONLY, 0);
        if (fd < 0) continue;
        scanned++;

        for (;;) {
            long nr = sys_read(fd, chunk, (int)sizeof(chunk));
            if (nr <= 0) break;
            for (int i = 0; i < (int)nr; i++) {
                char c = chunk[i];
                if (c == '\n') {
                    if (line_len || overlong) {
                        line[line_len] = '\0';
                        maps_line(line, line_len, tokens, &flags, &found, &base, &pgoff);
                    }
                    line_len = 0;
                    overlong = 0;
                    mpr_state = obj_state = mwf_state = ctrl_state = 0;
                    tokens = 0;
                } else {
                    int m;
                    m = token_step("libmpr.so", mpr_state, c);
                    if (m < 0) { tokens |= 1u; mpr_state = 0; } else mpr_state = m;
                    m = token_step("libObj.so", obj_state, c);
                    if (m < 0) { tokens |= 2u; obj_state = 0; } else obj_state = m;
                    m = token_step("libMWF.so", mwf_state, c);
                    if (m < 0) { tokens |= 4u; mwf_state = 0; } else mwf_state = m;
                    m = token_step("libmprctrl.so", ctrl_state, c);
                    if (m < 0) { tokens |= 8u; ctrl_state = 0; } else ctrl_state = m;
                    if (line_len < 255) line[line_len++] = c;
                    else overlong = 1;
                }
            }
        }
        if (line_len || overlong) {
            line[line_len] = '\0';
            maps_line(line, line_len, tokens, &flags, &found, &base, &pgoff);
        }
        sys_close(fd);

        if (found) {
            int cfd;
            int memfd;
            int comm_len = 0;
            int comm_ok = 0;
            int memerr = 0;
            hits++;

            path_pid(path, pid, "/comm");
            cfd = sys_open(path, O_RDONLY, 0);
            if (cfd >= 0) {
                long nr = sys_read(cfd, line, 16);
                sys_close(cfd);
                if (nr > 0) {
                    comm_len = (int)nr;
                    while (comm_len > 0 && line[comm_len - 1] == '\n') comm_len--;
                    line[comm_len] = '\0';
                    if (comm_len > 0) comm_ok = 1;
                }
            }
            if (!comm_ok) {
                line[0] = '?';
                line[1] = '\0';
            }

            path_pid(path, pid, "/mem");
            memfd = sys_open(path, O_RDONLY, 0);
            if (memfd < 0) {
                emit_memerr(out, (int)pid, memfd);
                continue;
            }
            for (int site = 0; site < 3; site++) {
                u32 offset = site == 0 ? 0x85d630u : (site == 1 ? 0x85d7d2u : 0x85d7d8u);
                u32 va = base + (offset - pgoff);
                long nr = sc6(NR_pread64, memfd, (long)(chunk + site * 4), 4, 0,
                              (long)va, 0);
                if (nr != 4) {
                    memerr = nr < 0 ? (int)nr : -5;
                    break;
                }
            }
            sys_close(memfd);
            if (memerr) emit_memerr(out, (int)pid, memerr);
            else emit_hit(out, (int)pid, line, base, pgoff,
                          (const unsigned char *)chunk, flags);
        }
    }

    out_len = 0;
    put_lit(out, &out_len, "lm_done scanned=");
    put_u32(out, &out_len, scanned);
    put_lit(out, &out_len, " hits=");
    put_u32(out, &out_len, hits);
    put_char(out, &out_len, '\n');
    emit_line(out, out_len);

    for (u32 pid = 1; pid <= 32768u && emitted < 256u; pid++) {
        int fd;
        int comm_len;
        long nr;
        path_pid(path, pid, "/comm");
        fd = sys_open(path, O_RDONLY, 0);
        if (fd < 0) continue;
        nr = sys_read(fd, line, 16);
        sys_close(fd);
        if (nr <= 0) continue;
        comm_len = (int)nr;
        while (comm_len > 0 && line[comm_len - 1] == '\n') comm_len--;
        if (comm_len == 0) continue;
        line[comm_len] = '\0';
        out_len = 0;
        put_lit(out, &out_len, "lm_ps ");
        put_u32(out, &out_len, pid);
        put_char(out, &out_len, ' ');
        put_lit(out, &out_len, line);
        put_char(out, &out_len, '\n');
        emit_line(out, out_len);
        emitted++;
    }

    return 0;
}
