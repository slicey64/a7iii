/*
 * LibmprTrace.mod: in-process libmpr.so Thumb entry tracing for A7 III FW 4.04.
 *
 * All persistent state is either the SMOD lifecycle BSS pointer or the mmap2
 * arena. There is no ELF .data/.bss, external library call, or /dev/mem path.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE __attribute__((noinline, used))

#define NR_read       3
#define NR_write      4
#define NR_open       5
#define NR_close      6
#define NR_gettid     224
#define NR_mprotect   125
#define NR_mmap2      192
#define NR_cacheflush 0xf0002u

#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT  64
#define O_APPEND 1024

#define PROT_READ  1
#define PROT_WRITE 2
#define PROT_EXEC  4

#define ARENA_BYTES 0x8000u
#define TRAMP_COUNT 4u
#define TRAMP_BYTES 128u
#define STICKY_COUNT 64u
#define RING_COUNT 128u

typedef struct {
    volatile u32 ready;
    u32 seq;
    u32 hook;
    u32 tid;
    u32 in_lib;
    u32 lr;
    u32 lr_off;
    u32 r0;
    u32 r1;
    u32 r2;
    u32 r3;
    u32 sp0;
    u32 sp1;
    u32 buf_valid;
    u8 buf[32];
} trace_entry_t;

typedef struct {
    u8 tramp[TRAMP_COUNT][TRAMP_BYTES] __attribute__((aligned(4)));
    volatile u32 hits[4];
    volatile u32 seq;
    volatile u32 sticky_cnt;
    volatile u32 sticky_drops;
    volatile u32 last_h4_lr;
    u32 libmpr_base;
    u32 libmpr_rx_end;
    u32 orig[4][2];
    trace_entry_t sticky[STICKY_COUNT];
    trace_entry_t ring[RING_COUNT];
} trace_arena_t;

static const u32 HOOK_OFF[4] = {
    0x85d574u, 0x35a48cu, 0x3567bcu, 0x5373d8u
};

__attribute__((section(".text.zdata"), used))
static volatile u32 trace_bss[4] = {0u, 0u, 0u, 0u};

static const u32 ORIG_W0[4] = {
    0x6f00f5b0u, 0x43f0e92du, 0xb082b5b0u, 0xb099b5f0u
};

static const u32 ORIG_W1[4] = {
    0x4604b5f8u, 0xaf00b085u, 0x4604af00u, 0x46044bb6u
};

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
    if (fd >= 0) (void)sc3(NR_close, fd, 0, 0);
}

INLINE long sys_read(int fd, void *buf, int count)
{
    return sc3(NR_read, fd, (long)buf, count);
}

INLINE int sys_write_all(int fd, const char *buf, int len)
{
    int done = 0;
    while (done < len) {
        long n = sc3(NR_write, fd, (long)(buf + done), len - done);
        if (n <= 0) return -1;
        done += (int)n;
    }
    return 0;
}

INLINE void put_lit(char *out, int *pos, const char *s)
{
    while (*s) out[(*pos)++] = *s++;
}

INLINE void put_u32(char *out, int *pos, u32 value)
{
    char rev[10];
    int used = 0;
    do {
        rev[used++] = (char)('0' + value % 10u);
        value /= 10u;
    } while (value);
    while (used) out[(*pos)++] = rev[--used];
}

INLINE void put_hex32(char *out, int *pos, u32 value)
{
    const char *digits = "0123456789abcdef";
    for (int shift = 28; shift >= 0; shift -= 4)
        out[(*pos)++] = digits[(value >> shift) & 0xfu];
}

INLINE void put_hex_buf(char *out, int *pos, const u8 *bytes, u32 len)
{
    const char *digits = "0123456789abcdef";
    for (u32 i = 0; i < len; ++i) {
        out[(*pos)++] = digits[bytes[i] >> 4];
        out[(*pos)++] = digits[bytes[i] & 0xfu];
    }
}

INLINE void finish_line(int fd, char *out, int *pos)
{
    out[(*pos)++] = '\n';
    if (fd >= 0) (void)sys_write_all(fd, out, *pos);
    *pos = 0;
}

INLINE int hex_value(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

INLINE int read_hex(const char *s, int len, int *pos, u32 *value)
{
    u32 v = 0;
    int digits = 0;
    while (*pos < len) {
        int d = hex_value(s[*pos]);
        if (d < 0) break;
        v = (v << 4) | (u32)d;
        ++*pos;
        ++digits;
    }
    if (!digits) return 0;
    *value = v;
    return 1;
}

INLINE int has_libmpr(const char *s, int len)
{
    static const char name[] = "libmpr.so";
    for (int i = 0; i + 9 <= len; ++i) {
        int j = 0;
        while (j < 9 && s[i + j] == name[j]) ++j;
        if (j == 9) return 1;
    }
    return 0;
}

INLINE int parse_maps_line(const char *line, int len, u32 *base, u32 *rx_end)
{
    int p = 0;
    u32 start, end, pgoff;
    if (!has_libmpr(line, len)) return 0;
    if (!read_hex(line, len, &p, &start) || p >= len || line[p++] != '-') return 0;
    if (!read_hex(line, len, &p, &end) || end <= start) return 0;
    while (p < len && line[p] == ' ') ++p;
    if (p + 5 > len || line[p] != 'r' || line[p + 1] != '-' ||
        line[p + 2] != 'x' || line[p + 3] != 'p' || line[p + 4] != ' ')
        return 0;
    p += 4;
    while (p < len && line[p] == ' ') ++p;
    if (!read_hex(line, len, &p, &pgoff) || pgoff != 0u) return 0;
    *base = start;
    *rx_end = end;
    return 1;
}

INLINE int find_libmpr(u32 *base, u32 *rx_end)
{
    int fd = sys_open("/proc/self/maps", O_RDONLY, 0);
    if (fd < 0) return 0;
    char chunk[128];
    char line[192];
    int line_len = 0;
    int dropping = 0;
    int found = 0;
    for (;;) {
        long count = sys_read(fd, chunk, (int)sizeof(chunk));
        if (count <= 0) break;
        for (int i = 0; i < (int)count; ++i) {
            char c = chunk[i];
            if (c == '\n') {
                if (!dropping && line_len && parse_maps_line(line, line_len, base, rx_end)) {
                    found = 1;
                    break;
                }
                line_len = 0;
                dropping = 0;
            } else if (!dropping) {
                if (line_len < (int)sizeof(line)) line[line_len++] = c;
                else dropping = 1;
            }
        }
        if (found) break;
    }
    if (!found && !dropping && line_len)
        found = parse_maps_line(line, line_len, base, rx_end);
    sys_close(fd);
    return found;
}

INLINE u32 load_u16(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8);
}

INLINE u32 load_u32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

INLINE void clear_arena(trace_arena_t *arena)
{
    volatile u8 *p = (volatile u8 *)arena;
    for (u32 i = 0; i < (u32)sizeof(*arena); ++i) p[i] = 0;
}

INLINE int syscall_error(long value)
{
    return (u32)value >= 0xfffff001u;
}

INLINE int protect_site(u32 target, u32 prot)
{
    u32 first = target & ~0xfffu;
    u32 end = (target + 8u + 0xfffu) & ~0xfffu;
    long result = sc3(NR_mprotect, first, end - first, prot);
    return syscall_error(result) ? -1 : 0;
}

INLINE int cacheflush(u32 first, u32 end)
{
    long result = sc3(NR_cacheflush, first, end, 0);
    return syscall_error(result) ? -1 : 0;
}

INLINE void emit16(u8 *code, u32 *pos, u16 value)
{
    ((u16 *)(void *)code)[*pos >> 1] = value;
    *pos += 2u;
}

INLINE void emit32(u8 *code, u32 *pos, u32 value)
{
    u16 *halves = (u16 *)(void *)code;
    halves[*pos >> 1] = (u16)value;
    halves[(*pos >> 1) + 1u] = (u16)(value >> 16);
    *pos += 4;
}

static NOINLINE u32 trace_dispatch_address(void)
{
    u32 address;
    __asm__ volatile("adr.w %0, trace_dispatch" : "=r"(address));
    return address | 1u;
}

INLINE void build_trampoline(trace_arena_t *arena, u32 hook_id)
{
    u8 *code = arena->tramp[hook_id];
    u32 pos = 0;
    u32 ldr_hook_arena = 8u;
    u32 ldr_dispatch = 10u;
    u32 special_literal_pos = 0;
    u32 target_off = HOOK_OFF[hook_id];

    emit16(code, &pos, 0xe92du); /* push.w {r0-r3,r12,lr} */
    emit16(code, &pos, 0x500fu);
    emit16(code, &pos, (u16)(0x2000u | hook_id)); /* movs r0,#hook_id */
    emit16(code, &pos, 0x4669u); /* mov r1,sp */
    emit16(code, &pos, 0x4a00u); /* ldr r2, arena literal; patched below */
    emit16(code, &pos, 0x4b00u); /* ldr r3, trace_dispatch literal */
    emit16(code, &pos, 0x4798u); /* blx r3 */
    emit16(code, &pos, 0xe8bdu); /* pop.w {r0-r3,r12,lr} */
    emit16(code, &pos, 0x500fu);

    if (hook_id == 3u) {
        emit16(code, &pos, 0xb5f0u); /* original push {r4-r7,lr} */
        emit16(code, &pos, 0xb099u); /* original sub sp,#0x64 */
        special_literal_pos = pos;
        emit16(code, &pos, 0xf8dfu); /* ldr.w r3,[pc,#literal] */
        emit16(code, &pos, 0x3000u);
        emit16(code, &pos, 0x681bu); /* ldr r3,[r3] */
        emit16(code, &pos, 0x4604u); /* original mov r4,r0 */
    } else {
        emit32(code, &pos, arena->orig[hook_id][0]);
        emit32(code, &pos, arena->orig[hook_id][1]);
    }

    while (pos & 3u) emit16(code, &pos, 0xbf00u); /* nop, align indirect branch */
    u32 jump_pos = pos;
    emit32(code, &pos, 0xf000f8dfu); /* ldr.w pc,[pc,#0] */
    u32 resume_literal_pos = pos;
    emit32(code, &pos, (arena->libmpr_base + target_off + 8u) | 1u);
    u32 arena_literal_pos = pos;
    emit32(code, &pos, (u32)arena);
    u32 dispatch_literal_pos = pos;
    emit32(code, &pos, trace_dispatch_address());
    u32 special_data_pos = 0;
    if (hook_id == 3u) {
        special_data_pos = pos;
        emit32(code, &pos, arena->libmpr_base + 0x5376b8u);
    }

    /* Thumb 16-bit LDR literals use Align(PC,4) plus imm8*4. */
    u32 pc_arena = (ldr_hook_arena + 4u) & ~3u;
    u32 pc_dispatch = (ldr_dispatch + 4u) & ~3u;
    u32 arena_delta = arena_literal_pos - pc_arena;
    u32 dispatch_delta = dispatch_literal_pos - pc_dispatch;
    ((u16 *)(void *)code)[ldr_hook_arena >> 1] =
        (u16)(0x4a00u | ((arena_delta >> 2) & 0xffu));
    ((u16 *)(void *)code)[ldr_dispatch >> 1] =
        (u16)(0x4b00u | ((dispatch_delta >> 2) & 0xffu));

    if (hook_id == 3u) {
        u32 pc_special = (special_literal_pos + 4u) & ~3u;
        u32 special_delta = special_data_pos - pc_special;
        ((u16 *)(void *)code)[special_literal_pos >> 1] = 0xf8dfu;
        ((u16 *)(void *)code)[(special_literal_pos >> 1) + 1u] =
            (u16)(0x3000u | (special_delta & 0xfffu));
    }

    (void)jump_pos;
    (void)resume_literal_pos;
}

INLINE int write_patch(trace_arena_t *arena, u32 hook_id)
{
    u32 target = arena->libmpr_base + HOOK_OFF[hook_id];
    volatile u32 *words = (volatile u32 *)target;
    u32 dst = ((u32)arena->tramp[hook_id]) | 1u;
    if (protect_site(target, PROT_READ | PROT_WRITE | PROT_EXEC) < 0) return -1;
    /* Write target word before leading ldr.w pc,[pc,#0] (matches mlv2 patch_code_words). */
    words[1] = dst;
    __asm__ volatile("dsb" ::: "memory");
    words[0] = 0xf000f8dfu;
    __asm__ volatile("dsb" ::: "memory");
    (void)cacheflush(target, target + 8u);
    __asm__ volatile("isb" ::: "memory");
    if (protect_site(target, PROT_READ | PROT_EXEC) < 0) return -2;
    __asm__ volatile("dsb\n\tisb" ::: "memory");
    if (words[0] != 0xf000f8dfu || words[1] != dst)
        return -3;
    return 0;
}

INLINE int restore_patch(trace_arena_t *arena, u32 hook_id)
{
    u32 target = arena->libmpr_base + HOOK_OFF[hook_id];
    volatile u32 *words = (volatile u32 *)target;
    if (protect_site(target, PROT_READ | PROT_WRITE | PROT_EXEC) < 0) return -1;
    words[1] = arena->orig[hook_id][1];
    __asm__ volatile("dsb" ::: "memory");
    words[0] = arena->orig[hook_id][0];
    __asm__ volatile("dsb" ::: "memory");
    (void)cacheflush(target, target + 8u);
    __asm__ volatile("isb" ::: "memory");
    if (protect_site(target, PROT_READ | PROT_EXEC) < 0) return -2;
    __asm__ volatile("dsb\n\tisb" ::: "memory");
    if (words[0] != arena->orig[hook_id][0] || words[1] != arena->orig[hook_id][1])
        return -3;
    return 0;
}

static NOINLINE void trace_dispatch(u32 hook_id, u32 *regs, trace_arena_t *arena)
{
    if (hook_id >= 4u) return;
    u32 r0 = regs[0];
    u32 r1 = regs[1];
    u32 r2 = regs[2];
    u32 r3 = regs[3];
    u32 lr = regs[5];
    u32 sp0 = (hook_id == 1u) ? regs[6] : 0u;
    u32 sp1 = (hook_id == 1u) ? regs[7] : 0u;
    u32 tid = (u32)sc3(NR_gettid, 0, 0, 0);
    u32 in_lib = (lr >= arena->libmpr_base && lr < arena->libmpr_rx_end) ? 1u : 0u;
    u32 lr_off = in_lib ? lr - arena->libmpr_base : 0xffffffffu;
    trace_entry_t sample;
    sample.ready = 0;
    sample.seq = 0;
    sample.hook = hook_id + 1u;
    sample.tid = tid;
    sample.in_lib = in_lib;
    sample.lr = lr;
    sample.lr_off = lr_off;
    sample.r0 = r0;
    sample.r1 = r1;
    sample.r2 = r2;
    sample.r3 = r3;
    sample.sp0 = sp0;
    sample.sp1 = sp1;
    sample.buf_valid = 0;
    for (u32 i = 0; i < 32u; ++i) sample.buf[i] = 0;

    if (hook_id == 2u && r0 >= 0x00010000u && r0 < 0xbf000000u) {
        const volatile u8 *src = (const volatile u8 *)r0;
        for (u32 i = 0; i < 32u; ++i) sample.buf[i] = src[i];
        sample.buf_valid = 1u;
    }

    __sync_fetch_and_add(&arena->hits[hook_id], 1u);
    u32 seq = __sync_add_and_fetch(&arena->seq, 1u);
    sample.seq = seq;
    if (hook_id == 3u) arena->last_h4_lr = lr;

    int sticky = hook_id == 0u || hook_id == 3u;
    if (hook_id == 1u) {
        u32 sub = r1 & 0xffffu;
        sticky = r3 == 5u || r3 == 6u || r0 == 0x210u || r0 == 0x1520u ||
                 r0 == 0x1610u || sub == 0x3002u || sub == 0x3005u || sub == 0x3028u;
    } else if (hook_id == 2u && sample.buf_valid) {
        const u8 *b = sample.buf;
        u32 tag = load_u32(b + 0x1cu);
        u32 c0 = load_u16(b + 0);
        u32 c2 = load_u16(b + 2);
        sticky = b[0x14] == 5u || b[0x14] == 6u || tag == 0x210u ||
                 tag == 0x1520u || tag == 0x1610u || c0 == 0x3002u ||
                 c0 == 0x3005u || c0 == 0x3028u || c2 == 0x3002u ||
                 c2 == 0x3005u || c2 == 0x3028u;
    }

    if (sticky) {
        u32 index = __sync_fetch_and_add(&arena->sticky_cnt, 1u);
        if (index < STICKY_COUNT) {
            trace_entry_t *dst = &arena->sticky[index];
            dst->ready = 0;
            dst->seq = sample.seq;
            dst->hook = sample.hook;
            dst->tid = sample.tid;
            dst->in_lib = sample.in_lib;
            dst->lr = sample.lr;
            dst->lr_off = sample.lr_off;
            dst->r0 = sample.r0;
            dst->r1 = sample.r1;
            dst->r2 = sample.r2;
            dst->r3 = sample.r3;
            dst->sp0 = sample.sp0;
            dst->sp1 = sample.sp1;
            dst->buf_valid = sample.buf_valid;
            for (u32 i = 0; i < 32u; ++i) dst->buf[i] = sample.buf[i];
            __sync_synchronize();
            dst->ready = 1;
        } else {
            __sync_fetch_and_add(&arena->sticky_drops, 1u);
        }
    }

    u32 ring_index = (seq - 1u) & (RING_COUNT - 1u);
    trace_entry_t *ring = &arena->ring[ring_index];
    ring->ready = 0;
    ring->seq = sample.seq;
    ring->hook = sample.hook;
    ring->tid = sample.tid;
    ring->in_lib = sample.in_lib;
    ring->lr = sample.lr;
    ring->lr_off = sample.lr_off;
    ring->r0 = sample.r0;
    ring->r1 = sample.r1;
    ring->r2 = sample.r2;
    ring->r3 = sample.r3;
    ring->sp0 = sample.sp0;
    ring->sp1 = sample.sp1;
    ring->buf_valid = sample.buf_valid;
    for (u32 i = 0; i < 32u; ++i) ring->buf[i] = sample.buf[i];
    __sync_synchronize();
    ring->ready = 1;
}

INLINE void emit_entry(char *out, int *pos, const char *tag, u32 index,
                       const trace_entry_t *entry)
{
    put_lit(out, pos, tag);
    put_lit(out, pos, " i="); put_u32(out, pos, index);
    put_lit(out, pos, " seq="); put_u32(out, pos, entry->seq);
    put_lit(out, pos, " h="); put_u32(out, pos, entry->hook);
    put_lit(out, pos, " tid="); put_u32(out, pos, entry->tid);
    put_lit(out, pos, " in="); put_u32(out, pos, entry->in_lib);
    put_lit(out, pos, " lr="); put_hex32(out, pos, entry->lr);
    put_lit(out, pos, " off="); put_hex32(out, pos, entry->lr_off);
    put_lit(out, pos, " r0="); put_hex32(out, pos, entry->r0);
    put_lit(out, pos, " r1="); put_hex32(out, pos, entry->r1);
    put_lit(out, pos, " r2="); put_hex32(out, pos, entry->r2);
    put_lit(out, pos, " r3="); put_hex32(out, pos, entry->r3);
    put_lit(out, pos, " sp0="); put_hex32(out, pos, entry->sp0);
    put_lit(out, pos, " sp1="); put_hex32(out, pos, entry->sp1);
    if (entry->buf_valid) {
        put_lit(out, pos, " buf=");
        put_hex_buf(out, pos, entry->buf, 32u);
    }
}

__attribute__((section(".text.arri_life"), visibility("default"), used))
int libmpr_trace_life(int on)
{
    volatile u32 *st_bss = trace_bss;
    char line[256];
    int pos = 0;
    int fd = sys_open("/tmp_bt/mods/libmpr_trace.log",
                      O_WRONLY | O_CREAT | O_APPEND, 0644);
    put_lit(line, &pos, "lt_begin on="); put_u32(line, &pos, on ? 1u : 0u);
    finish_line(fd, line, &pos);

    if (on) {
        if (st_bss[2] == 1u) {
            put_lit(line, &pos, "lt_already_armed"); finish_line(fd, line, &pos);
            sys_close(fd);
            return 0;
        }

        u32 libmpr_base = 0, libmpr_rx_end = 0;
        if (!find_libmpr(&libmpr_base, &libmpr_rx_end)) {
            put_lit(line, &pos, "lt_no_libmpr"); finish_line(fd, line, &pos);
            sys_close(fd);
            return -1;
        }

        for (u32 i = 0; i < 4u; ++i) {
            u32 target = libmpr_base + HOOK_OFF[i];
            if (target < libmpr_base || target + 8u > libmpr_rx_end) {
                put_lit(line, &pos, "lt_bad_bytes idx="); put_u32(line, &pos, i);
                put_lit(line, &pos, " off="); put_hex32(line, &pos, HOOK_OFF[i]);
                put_lit(line, &pos, " w0="); put_hex32(line, &pos, 0u);
                put_lit(line, &pos, " w1="); put_hex32(line, &pos, 0u);
                finish_line(fd, line, &pos);
                sys_close(fd);
                return -2;
            }
            volatile u32 *words = (volatile u32 *)target;
            u32 w0 = words[0], w1 = words[1];
            if (w0 != ORIG_W0[i] || w1 != ORIG_W1[i]) {
                put_lit(line, &pos, "lt_bad_bytes idx="); put_u32(line, &pos, i);
                put_lit(line, &pos, " off="); put_hex32(line, &pos, HOOK_OFF[i]);
                put_lit(line, &pos, " w0="); put_hex32(line, &pos, w0);
                put_lit(line, &pos, " w1="); put_hex32(line, &pos, w1);
                finish_line(fd, line, &pos);
                sys_close(fd);
                return -2;
            }
        }

        trace_arena_t *arena = (trace_arena_t *)st_bss[0];
        if (!arena) {
            long mapped = sc6(NR_mmap2, 0, ARENA_BYTES,
                              PROT_READ | PROT_WRITE | PROT_EXEC, 0x22, -1, 0);
            if (syscall_error(mapped)) {
                put_lit(line, &pos, "lt_mmap_err"); finish_line(fd, line, &pos);
                sys_close(fd);
                return -3;
            }
            arena = (trace_arena_t *)(u32)mapped;
            st_bss[0] = (u32)arena;
        }

        clear_arena(arena);
        arena->libmpr_base = libmpr_base;
        arena->libmpr_rx_end = libmpr_rx_end;
        for (u32 i = 0; i < 4u; ++i) {
            arena->orig[i][0] = ORIG_W0[i];
            arena->orig[i][1] = ORIG_W1[i];
            build_trampoline(arena, i);
        }
        __sync_synchronize();
        (void)cacheflush((u32)arena->tramp,
                         (u32)arena->tramp + TRAMP_COUNT * TRAMP_BYTES);

        u32 patched = 0;
        for (u32 i = 0; i < 4u; ++i) {
            int result = write_patch(arena, i);
            if (result < 0) {
                for (u32 j = 0; j <= i; ++j) (void)restore_patch(arena, j);
                put_lit(line, &pos, "lt_patch_err idx="); put_u32(line, &pos, i);
                put_lit(line, &pos, " rc="); put_u32(line, &pos, (u32)(-result));
                finish_line(fd, line, &pos);
                sys_close(fd);
                return -4;
            }
            ++patched;
        }
        st_bss[1] = libmpr_base;
        st_bss[2] = 1u;
        put_lit(line, &pos, "lt_armed base="); put_hex32(line, &pos, libmpr_base);
        put_lit(line, &pos, " rx_end="); put_hex32(line, &pos, libmpr_rx_end);
        put_lit(line, &pos, " arena="); put_hex32(line, &pos, (u32)arena);
        put_lit(line, &pos, " h="); put_u32(line, &pos, patched);
        finish_line(fd, line, &pos);
        sys_close(fd);
        return 0;
    }

    if (!st_bss[0] || !st_bss[2]) {
        put_lit(line, &pos, "lt_not_armed"); finish_line(fd, line, &pos);
        sys_close(fd);
        return 0;
    }

    trace_arena_t *arena = (trace_arena_t *)st_bss[0];
    for (u32 i = 0; i < 4u; ++i) {
        if (restore_patch(arena, i) < 0) {
            put_lit(line, &pos, "lt_restore_err idx="); put_u32(line, &pos, i);
            finish_line(fd, line, &pos);
            sys_close(fd);
            return -5;
        }
    }
    put_lit(line, &pos, "lt_unarmed restored=4"); finish_line(fd, line, &pos);
    st_bss[2] = 0u;

    put_lit(line, &pos, "lt_counts seq="); put_u32(line, &pos, arena->seq);
    put_lit(line, &pos, " h1="); put_u32(line, &pos, arena->hits[0]);
    put_lit(line, &pos, " h2="); put_u32(line, &pos, arena->hits[1]);
    put_lit(line, &pos, " h3="); put_u32(line, &pos, arena->hits[2]);
    put_lit(line, &pos, " h4="); put_u32(line, &pos, arena->hits[3]);
    put_lit(line, &pos, " sticky="); put_u32(line, &pos, arena->sticky_cnt);
    put_lit(line, &pos, " drops="); put_u32(line, &pos, arena->sticky_drops);
    finish_line(fd, line, &pos);

    u32 sticky_limit = arena->sticky_cnt < STICKY_COUNT ? arena->sticky_cnt : STICKY_COUNT;
    for (u32 i = 0; i < sticky_limit; ++i) {
        trace_entry_t *entry = &arena->sticky[i];
        if (!entry->ready) continue;
        __sync_synchronize();
        put_lit(line, &pos, "lt_sticky");
        emit_entry(line, &pos, "", i, entry);
        finish_line(fd, line, &pos);
    }

    u32 seq = arena->seq;
    u32 oldest = seq > RING_COUNT ? seq - RING_COUNT : 1u;
    for (u32 expected = oldest; expected <= seq && expected != 0u; ++expected) {
        u32 index = (expected - 1u) & (RING_COUNT - 1u);
        trace_entry_t *entry = &arena->ring[index];
        if (!entry->ready) continue;
        __sync_synchronize();
        if (entry->seq != expected) continue;
        put_lit(line, &pos, "lt_ring");
        emit_entry(line, &pos, "", index, entry);
        finish_line(fd, line, &pos);
    }
    put_lit(line, &pos, "lt_done"); finish_line(fd, line, &pos);
    sys_close(fd);
    return 0;
}
