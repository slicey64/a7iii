/* RAM-only RCV vtable/result probe with a self-contained scratch trampoline. */
#include <stdint.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;

#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 64
#define O_APPEND 1024
#define O_SYNC 0x00101000
#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_munmap 91
#define NR_mmap2 192
#define NR_nanosleep 162
#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1

#define LOG_PATH "/tmp_bt/wall_b1_rcv_vtable_probe.log"
#define PAGE_SIZE 0x1000u
#define DEVMEM_DELTA 0x60000000u
#define HOOK_VA 0x63a34e08u
#define HOOK_PA (HOOK_VA - DEVMEM_DELTA)
#define HOOK_PAGE_PA (HOOK_PA & ~(PAGE_SIZE - 1u))
#define HOOK_OFF (HOOK_PA & (PAGE_SIZE - 1u))
#define HOOK_STOCK 0x46074798u
#define HOOK_TAIL_VA 0x63a34e0cu
#define WINDOW_VA 0x64695f00u
#define WINDOW_END 0x6469617fu
#define WINDOW_SIZE 0x280u
#define WINDOW_PAGE_PA ((WINDOW_VA - DEVMEM_DELTA) & ~(PAGE_SIZE - 1u))
#define WINDOW_PAGE_OFF ((WINDOW_VA - DEVMEM_DELTA) & (PAGE_SIZE - 1u))
#define WINDOW_MAP_LEN 0x2000u
#define HEADER_MAGIC 0x50565257u
#define HEADER_SIZE 0x20u
#define SLOT_OFF 0x20u
#define SLOT_COUNT 1u
#define SLOT_WORDS 10u
#define SLOT_SIZE (SLOT_WORDS * 4u)
#define TRAMP_OFF 0x48u
#define TRAMP_CAP (WINDOW_SIZE - TRAMP_OFF - 0x20u)
#define TRAILING_SLACK 0x20u
#define TRAMP_VA (WINDOW_VA + TRAMP_OFF)

_Static_assert(WINDOW_VA + WINDOW_SIZE - 1u == WINDOW_END,
               "scratch end mismatch");
_Static_assert(SLOT_OFF == HEADER_SIZE &&
               SLOT_OFF + SLOT_COUNT * SLOT_SIZE == TRAMP_OFF,
               "header/latch/trampoline layout mismatch");
_Static_assert(TRAMP_OFF + TRAMP_CAP + TRAILING_SLACK == WINDOW_SIZE,
               "trampoline/slack exceed scratch window");
_Static_assert((WINDOW_VA & 3u) == 0u && (TRAMP_OFF & 3u) == 0u,
               "scratch/trampoline alignment failure");

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

extern const u8 wall_b1_rcv_vtable_probe_tramp_start[]
    __attribute__((visibility("hidden")));
extern const u8 wall_b1_rcv_vtable_probe_tramp_tail_return[]
    __attribute__((visibility("hidden")));
extern const u8 wall_b1_rcv_vtable_probe_tramp_end[]
    __attribute__((visibility("hidden")));

typedef struct {
    long fd;
    volatile u8 *hook_page;
    volatile u8 *window_pages;
} devmem_maps;

static const char HEX[] = "0123456789abcdef";

INLINE long sc2(long nr, long a, long b)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r7)
                     : "memory", "cc");
    return r0;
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
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3),
                     "r"(r4), "r"(r5), "r"(r7) : "memory", "cc");
    return r0;
}

INLINE long sys_open(const char *path, long flags, long mode)
{ return sc3(NR_open, (long)path, flags, mode); }
INLINE long sys_close(long fd) { return sc3(NR_close, fd, 0, 0); }

static int syscall_failed(long value)
{ return value < 0 && value >= -4095; }

static u32 syscall_errno(long value)
{ return (u32)(-value); }

INLINE int write_all(long fd, const char *data, u32 size)
{
    u32 written = 0;
    while (written < size) {
        long amount = sc3(NR_write, fd, (long)(data + written), size - written);
        if (amount <= 0 || (u32)amount > size - written) return -1;
        written += (u32)amount;
    }
    return 0;
}

INLINE u32 append_text(char *out, u32 at, const char *text)
{
    while (*text) out[at++] = *text++;
    return at;
}

INLINE u32 append_hex(char *out, u32 at, u32 value)
{
    for (int shift = 28; shift >= 0; shift -= 4)
        out[at++] = HEX[(value >> (u32)shift) & 0xfu];
    return at;
}

NOINLINE void log_line(const char *text)
{
    u32 size = 0;
    while (text[size]) size++;
    long fd = sys_open(LOG_PATH, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (syscall_failed(fd)) return;
    (void)write_all(fd, text, size);
    (void)write_all(fd, "\n", 1u);
    (void)sys_close(fd);
}

NOINLINE void log_value(const char *label, u32 value)
{
    char line[128];
    u32 at = append_text(line, 0u, label);
    at = append_text(line, at, "=0x");
    at = append_hex(line, at, value);
    line[at] = 0;
    log_line(line);
}

static void close_maps(devmem_maps *maps)
{
    if (maps->window_pages)
        (void)sc2(NR_munmap, (long)maps->window_pages, WINDOW_MAP_LEN);
    if (maps->hook_page)
        (void)sc2(NR_munmap, (long)maps->hook_page, PAGE_SIZE);
    if (maps->fd >= 0) {
        (void)sys_close(maps->fd);
        maps->fd = -1;
    }
}

static int open_maps(devmem_maps *maps)
{
    maps->fd = -1;
    maps->hook_page = 0;
    maps->window_pages = 0;
    maps->fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (syscall_failed(maps->fd)) {
        log_value("wall_b1_rcv_vtable_probe devmem_open_errno", syscall_errno(maps->fd));
        maps->fd = -1;
        return -1;
    }
    long mapped = sc6(NR_mmap2, 0, PAGE_SIZE, PROT_READ | PROT_WRITE,
                      MAP_SHARED, maps->fd, (long)(HOOK_PAGE_PA >> 12));
    if (syscall_failed(mapped) || mapped == 0) {
        log_value("wall_b1_rcv_vtable_probe hook_map_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->hook_page = (volatile u8 *)mapped;
    mapped = sc6(NR_mmap2, 0, WINDOW_MAP_LEN, PROT_READ | PROT_WRITE,
                 MAP_SHARED, maps->fd, (long)(WINDOW_PAGE_PA >> 12));
    if (syscall_failed(mapped) || mapped == 0) {
        log_value("wall_b1_rcv_vtable_probe window_map_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->window_pages = (volatile u8 *)mapped;
    return 0;
}

static volatile u8 *window_address(devmem_maps *maps)
{ return maps->window_pages + WINDOW_PAGE_OFF; }

static volatile u32 *hook_address(devmem_maps *maps)
{ return (volatile u32 *)(maps->hook_page + HOOK_OFF); }

static int window_is_zero(volatile const u8 *window, u32 *bad_offset,
                          u8 *bad_value)
{
    for (u32 i = 0; i < WINDOW_SIZE; i++) {
        if (window[i] != 0u) {
            *bad_offset = i;
            *bad_value = window[i];
            return 0;
        }
    }
    return 1;
}

static void zero_window(volatile u32 *words)
{
    for (u32 i = 0; i < WINDOW_SIZE / 4u; i++) words[i] = 0u;
    __asm__ volatile("dmb sy" ::: "memory");
}

static int make_bw_word(u32 site, u32 destination, u32 *word)
{
    s32 delta = (s32)destination - (s32)(site + 4u);
    if ((delta & 1) || delta < -0x1000000 || delta > 0xfffffe) return -1;
    u32 bits = (u32)delta & 0x01ffffffu;
    u32 sign = (bits >> 24) & 1u;
    u32 i1 = (bits >> 23) & 1u;
    u32 i2 = (bits >> 22) & 1u;
    u32 j1 = (~(i1 ^ sign)) & 1u;
    u32 j2 = (~(i2 ^ sign)) & 1u;
    u32 first = 0xf000u | (sign << 10) | ((bits >> 12) & 0x03ffu);
    u32 second = 0x9000u | (j1 << 13) | (j2 << 11) |
                 ((bits >> 1) & 0x07ffu);
    *word = first | (second << 16);
    return 0;
}

static u32 trampoline_size(void)
{
    u32 start = (u32)(uintptr_t)wall_b1_rcv_vtable_probe_tramp_start & ~1u;
    u32 end = (u32)(uintptr_t)wall_b1_rcv_vtable_probe_tramp_end & ~1u;
    return end - start;
}

static const u8 *trampoline_source(void)
{
    return (const u8 *)((uintptr_t)wall_b1_rcv_vtable_probe_tramp_start &
                        ~(uintptr_t)1u);
}

static u32 trampoline_tail_return_offset(void)
{
    u32 start = (u32)(uintptr_t)wall_b1_rcv_vtable_probe_tramp_start & ~1u;
    u32 tail = (u32)(uintptr_t)wall_b1_rcv_vtable_probe_tramp_tail_return & ~1u;
    return tail - start;
}

static u8 expected_trampoline_byte(const u8 *source, u32 offset,
                                   u32 tail_offset, u32 tail_word)
{
    if (offset >= tail_offset && offset < tail_offset + 4u)
        return (u8)(tail_word >> ((offset - tail_offset) * 8u));
    return source[offset];
}

static int trampoline_readback(volatile const u8 *window, u32 size,
                               u32 tail_offset, u32 tail_word)
{
    const u8 *source = trampoline_source();
    volatile const u8 *installed = window + TRAMP_OFF;
    if (!size || size > TRAMP_CAP || (size & 3u) ||
        tail_offset + 4u > size || (tail_offset & 3u) ||
        WINDOW_SIZE - (TRAMP_OFF + size) < TRAILING_SLACK) return 0;
    for (u32 i = 0; i < size; i++)
        if (installed[i] != expected_trampoline_byte(source, i,
                                                      tail_offset, tail_word)) return 0;
    return 1;
}

static int slack_is_zero(volatile const u8 *window, u32 size)
{
    if (size > TRAMP_CAP) return 0;
    for (u32 i = TRAMP_OFF + size; i < WINDOW_SIZE; i++)
        if (window[i] != 0u) return 0;
    return 1;
}

static int sleep_50ms(void)
{
    struct { u32 sec; u32 nsec; } request = {0u, 50000000u};
    long result = sc2(NR_nanosleep, (long)&request, 0);
    return syscall_failed(result) ? -1 : 0;
}

static int drain_calls(volatile u32 *words, u32 *polls_out,
                       u32 *first_out, u32 *final_out)
{
    u32 first = words[1];
    u32 final = first;
    u32 previous = first;
    u32 stable_reads = 1u;
    u32 polls = 0u;
    while (polls < 30u && stable_reads < 3u) {
        if (sleep_50ms() < 0) break;
        polls++;
        final = words[1];
        if (final == previous) stable_reads++;
        else stable_reads = 1u;
        previous = final;
    }
    *polls_out = polls;
    *first_out = first;
    *final_out = final;
    return stable_reads >= 3u;
}

static void log_snapshot(volatile u32 *words)
{
    log_value("wall_b1_rcv_vtable_probe in_flight", words[1]);
    log_value("wall_b1_rcv_vtable_probe total_calls", words[2]);
    log_value("wall_b1_rcv_vtable_probe cnt_p6", words[3]);
    log_value("wall_b1_rcv_vtable_probe cnt_p9", words[4]);
    log_value("wall_b1_rcv_vtable_probe cnt_ret0", words[5]);
    log_value("wall_b1_rcv_vtable_probe latch_state", words[6]);
    if (words[6] == 2u) {
        volatile const u32 *slot = words + SLOT_OFF / 4u;
        log_value("wall_b1_rcv_vtable_probe port", slot[0]);
        log_value("wall_b1_rcv_vtable_probe r6", slot[1]);
        log_value("wall_b1_rcv_vtable_probe acq_idx", slot[2]);
        log_value("wall_b1_rcv_vtable_probe proc_idx", slot[3]);
        log_value("wall_b1_rcv_vtable_probe s0", slot[4]);
        log_value("wall_b1_rcv_vtable_probe s1", slot[5]);
        log_value("wall_b1_rcv_vtable_probe s2", slot[6]);
        log_value("wall_b1_rcv_vtable_probe s3", slot[7]);
        log_value("wall_b1_rcv_vtable_probe s4", slot[8]);
        log_value("wall_b1_rcv_vtable_probe s5", slot[9]);
    }
}

static void wall_b1_rcv_vtable_probe_on(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("wall_b1_rcv_vtable_probe precheck=FAIL mapping");
        return;
    }
    volatile u32 *hook = hook_address(&maps);
    volatile u8 *window = window_address(&maps);
    volatile u32 *words = (volatile u32 *)window;
    u32 hook_before = *hook;
    log_value("wall_b1_rcv_vtable_probe hook_before", hook_before);
    if (hook_before != HOOK_STOCK) {
        log_line("wall_b1_rcv_vtable_probe precheck=FAIL hook_not_stock");
        close_maps(&maps);
        return;
    }
    u32 bad_offset = 0u;
    u8 bad_value = 0u;
    if (!window_is_zero(window, &bad_offset, &bad_value)) {
        log_value("wall_b1_rcv_vtable_probe window_bad_offset", bad_offset);
        log_value("wall_b1_rcv_vtable_probe window_bad_byte", bad_value);
        log_line("wall_b1_rcv_vtable_probe precheck=FAIL window_not_zero");
        close_maps(&maps);
        return;
    }

    u32 size = trampoline_size();
    u32 tail_offset = trampoline_tail_return_offset();
    u32 site_branch = 0u;
    u32 tail_branch = 0u;
    if (!size || size > TRAMP_CAP || (size & 3u) ||
        WINDOW_SIZE - (TRAMP_OFF + size) < TRAILING_SLACK ||
        tail_offset + 4u > size || (tail_offset & 3u) ||
        make_bw_word(HOOK_VA, TRAMP_VA, &site_branch) < 0 ||
        make_bw_word(TRAMP_VA + tail_offset, HOOK_TAIL_VA, &tail_branch) < 0) {
        log_value("wall_b1_rcv_vtable_probe trampoline_size", size);
        log_line("wall_b1_rcv_vtable_probe precheck=FAIL trampoline_layout");
        close_maps(&maps);
        return;
    }
    log_line("wall_b1_rcv_vtable_probe precheck=PASS hook_stock scratch_zero");

    const u8 *source = trampoline_source();
    volatile u8 *destination = window + TRAMP_OFF;
    for (u32 i = 0; i < size; i++) destination[i] = source[i];
    *(volatile u32 *)(destination + tail_offset) = tail_branch;
    words[0] = HEADER_MAGIC;
    __asm__ volatile("dmb sy" ::: "memory");

    if (!trampoline_readback(window, size, tail_offset, tail_branch) ||
        !slack_is_zero(window, size)) {
        log_line("wall_b1_rcv_vtable_probe armed=FAIL scratch_readback");
        close_maps(&maps);
        return;
    }
    *hook = site_branch;
    __asm__ volatile("dmb sy" ::: "memory");
    u32 hook_after = *hook;
    log_value("wall_b1_rcv_vtable_probe armed_hook_raw", hook_after);
    if (hook_after != site_branch) {
        log_line("wall_b1_rcv_vtable_probe armed=FAIL hook_readback scratch_kept");
        close_maps(&maps);
        return;
    }
    log_value("wall_b1_rcv_vtable_probe trampoline_bytes", size);
    log_line("wall_b1_rcv_vtable_probe armed=PASS self_contained_trampoline");
    close_maps(&maps);
}

static void wall_b1_rcv_vtable_probe_off(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("wall_b1_rcv_vtable_probe status=FAIL mapping");
        return;
    }
    volatile u32 *hook = hook_address(&maps);
    volatile u8 *window = window_address(&maps);
    volatile u32 *words = (volatile u32 *)window;
    u32 site_branch = 0u;
    if (make_bw_word(HOOK_VA, TRAMP_VA, &site_branch) < 0) {
        log_line("wall_b1_rcv_vtable_probe status=FAIL branch_encoding");
        close_maps(&maps);
        return;
    }
    u32 before = *hook;
    log_value("wall_b1_rcv_vtable_probe off_hook_raw", before);
    if (before != HOOK_STOCK && before != site_branch) {
        log_line("wall_b1_rcv_vtable_probe status=FAIL hook_not_owned scratch_kept");
        close_maps(&maps);
        return;
    }
    *hook = HOOK_STOCK;
    __asm__ volatile("dmb sy" ::: "memory");
    u32 after = *hook;
    log_value("wall_b1_rcv_vtable_probe off_hook_after", after);
    if (after != HOOK_STOCK) {
        log_line("wall_b1_rcv_vtable_probe status=FAIL stock_restore scratch_kept");
        close_maps(&maps);
        return;
    }
    u32 bad_offset = 0u;
    u8 bad_value = 0u;
    if (window_is_zero(window, &bad_offset, &bad_value)) {
        log_line("wall_b1_rcv_vtable_probe status=PASS already_stock");
        close_maps(&maps);
        return;
    }
    if (words[0] != HEADER_MAGIC) {
        log_value("wall_b1_rcv_vtable_probe off_bad_magic", words[0]);
        log_line("wall_b1_rcv_vtable_probe status=FAIL foreign_scratch_kept");
        close_maps(&maps);
        return;
    }

    u32 polls = 0u, first = 0u, final = 0u;
    int drained = drain_calls(words, &polls, &first, &final);
    log_value("wall_b1_rcv_vtable_probe drain_polls", polls);
    log_value("wall_b1_rcv_vtable_probe drain_first", first);
    log_value("wall_b1_rcv_vtable_probe drain_final", final);
    log_snapshot(words);
    if (!drained) {
        log_line("wall_b1_rcv_vtable_probe drain_ok=FAIL");
        log_line("wall_b1_rcv_vtable_probe zero_window=SKIPPED_DRAIN_FAIL");
        log_line("wall_b1_rcv_vtable_probe status=FAIL stock_restored scratch_kept");
        close_maps(&maps);
        return;
    }
    if (words[0] != HEADER_MAGIC) {
        log_line("wall_b1_rcv_vtable_probe status=FAIL foreign_scratch_kept");
        close_maps(&maps);
        return;
    }
    log_line("wall_b1_rcv_vtable_probe drain_ok=PASS");
    zero_window(words);
    u32 zero_offset = 0u;
    u8 zero_byte = 0u;
    if (window_is_zero(window, &zero_offset, &zero_byte))
        log_line("wall_b1_rcv_vtable_probe status=PASS stock_restored");
    else {
        log_value("wall_b1_rcv_vtable_probe zero_bad_offset", zero_offset);
        log_value("wall_b1_rcv_vtable_probe zero_bad_byte", zero_byte);
        log_line("wall_b1_rcv_vtable_probe status=FAIL zero_readback");
    }
    close_maps(&maps);
}

__attribute__((visibility("default")))
void wall_b1_rcv_vtable_probe_life(int on)
{
    if (on) wall_b1_rcv_vtable_probe_on();
    else wall_b1_rcv_vtable_probe_off();
}
