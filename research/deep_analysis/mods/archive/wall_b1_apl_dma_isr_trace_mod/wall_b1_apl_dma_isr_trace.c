/* Telemetry-only APL DMA ISR trace; never reads through the MMIO pointer. */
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

#define LOG_PATH "/tmp_bt/wall_b1_apl_dma_isr_trace.log"
#define PAGE_SIZE 0x1000u
#define DEVMEM_DELTA 0x60000000u
#define HOOK_VA 0x637751ccu
#define HOOK_PA (HOOK_VA - DEVMEM_DELTA)
#define HOOK_PAGE_PA (HOOK_PA & ~(PAGE_SIZE - 1u))
#define HOOK_OFF (HOOK_PA & (PAGE_SIZE - 1u))
#define HOOK_STOCK 0xd0052901u
#define WINDOW_VA 0x64695f00u
#define WINDOW_END 0x6469617fu
#define WINDOW_SIZE 0x280u
#define WINDOW_PAGE_PA ((WINDOW_VA - DEVMEM_DELTA) & ~(PAGE_SIZE - 1u))
#define WINDOW_PAGE_OFF ((WINDOW_VA - DEVMEM_DELTA) & (PAGE_SIZE - 1u))
#define WINDOW_MAP_LEN 0x2000u
#define HEADER_SIZE 0x20u
#define HEADER_MAGIC 0x54414257u /* LE bytes spell "WBAT" */
#define TUPLES_OFF 0x20u
#define TUPLE_SIZE 0x20u
#define LATCH_COUNT 4u
#define RING_COUNT 4u
#define RING_OFF 0xa0u
#define TRAMP_OFF 0x120u
#define TRAMP_CAPACITY 0x140u
#define TRAILING_SLACK 0x20u
#define TRAMP_VA (WINDOW_VA + TRAMP_OFF)
#define DRAM_BASE 0x60000000u
#define DRAM_END 0x64800000u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

extern const u8 wall_b1_apl_dma_isr_tramp_start[]
    __attribute__((visibility("hidden")));
extern const u8 wall_b1_apl_dma_isr_tramp_end[]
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
    (void)write_all(fd, "\n", 1);
    (void)sys_close(fd);
}

NOINLINE void log_value(const char *label, u32 value)
{
    char line[128];
    u32 at = append_text(line, 0, label);
    at = append_text(line, at, "=0x");
    at = append_hex(line, at, value);
    line[at] = 0;
    log_line(line);
}

NOINLINE void log_word_line(const char *label, u32 index, u32 offset,
                            volatile const u32 *words, u32 count)
{
    char line[160];
    u32 at = append_text(line, 0, label);
    at = append_text(line, at, " index=");
    at = append_hex(line, at, index);
    at = append_text(line, at, " off=");
    at = append_hex(line, at, offset);
    for (u32 i = 0; i < count; i++) {
        line[at++] = ' ';
        at = append_hex(line, at, words[i]);
    }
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
        log_value("wall_b1_apl_dma_isr_trace devmem_open_errno", syscall_errno(maps->fd));
        maps->fd = -1;
        return -1;
    }
    long mapped = sc6(NR_mmap2, 0, PAGE_SIZE, PROT_READ | PROT_WRITE,
                      MAP_SHARED, maps->fd, (long)(HOOK_PAGE_PA >> 12));
    if (syscall_failed(mapped) || mapped == 0) {
        log_value("wall_b1_apl_dma_isr_trace hook_page_map_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->hook_page = (volatile u8 *)mapped;
    mapped = sc6(NR_mmap2, 0, WINDOW_MAP_LEN, PROT_READ | PROT_WRITE,
                 MAP_SHARED, maps->fd, (long)(WINDOW_PAGE_PA >> 12));
    if (syscall_failed(mapped) || mapped == 0) {
        log_value("wall_b1_apl_dma_isr_trace window_map_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->window_pages = (volatile u8 *)mapped;
    return 0;
}

static int make_bw_word(u32 site, u32 destination, u32 *word)
{
    s32 delta = (s32)destination - (s32)(site + 4u);
    if ((delta & 1) || delta < -0x1000000 || delta > 0xfffffe) return -1;
    u32 bits = (u32)delta & 0x01ffffffu;
    u32 s = (bits >> 24) & 1u;
    u32 i1 = (bits >> 23) & 1u;
    u32 i2 = (bits >> 22) & 1u;
    u32 j1 = (~(i1 ^ s)) & 1u;
    u32 j2 = (~(i2 ^ s)) & 1u;
    u32 first = 0xf000u | (s << 10) | ((bits >> 12) & 0x03ffu);
    u32 second = 0x9000u | (j1 << 13) | (j2 << 11) |
                 ((bits >> 1) & 0x07ffu);
    *word = first | (second << 16);
    return 0;
}

static volatile u8 *window_address(devmem_maps *maps)
{ return maps->window_pages + WINDOW_PAGE_OFF; }

static volatile u32 *hook_address(devmem_maps *maps)
{ return (volatile u32 *)(maps->hook_page + HOOK_OFF); }

NOINLINE void write_hook_word(volatile u32 *hook, u32 value)
{
    *hook = value;
    __asm__ volatile("dmb sy" ::: "memory");
}

static int window_is_zero(volatile const u8 *window, u32 *bad_offset,
                          u8 *bad_value)
{
    for (u32 i = 0; i < WINDOW_SIZE; i++) {
        if (window[i] != 0) {
            *bad_offset = i;
            *bad_value = window[i];
            return 0;
        }
    }
    return 1;
}

static void zero_window(volatile u32 *words)
{
    for (u32 i = 0; i < WINDOW_SIZE / 4u; i++) words[i] = 0;
    __asm__ volatile("dmb sy" ::: "memory");
}

static u32 trampoline_size(void)
{
    u32 start = (u32)(uintptr_t)wall_b1_apl_dma_isr_tramp_start & ~1u;
    u32 end = (u32)(uintptr_t)wall_b1_apl_dma_isr_tramp_end & ~1u;
    return end - start;
}

static const u8 *trampoline_source(void)
{
    return (const u8 *)((uintptr_t)wall_b1_apl_dma_isr_tramp_start & ~(uintptr_t)1u);
}

static volatile u32 *window_words(volatile u8 *window)
{ return (volatile u32 *)window; }

static int trampoline_readback(volatile u8 *window, u32 size)
{
    const u8 *source = trampoline_source();
    volatile const u8 *installed = window + TRAMP_OFF;
    if (!size || size > TRAMP_CAPACITY || (size & 1u) ||
        WINDOW_SIZE - (TRAMP_OFF + size) < TRAILING_SLACK)
        return 0;
    for (u32 i = 0; i < size; i++)
        if (installed[i] != source[i]) return 0;
    return 1;
}

static int slack_is_zero(volatile const u8 *window, u32 size)
{
    if (size > TRAMP_CAPACITY) return 0;
    for (u32 i = TRAMP_OFF + size; i < WINDOW_SIZE; i++)
        if (window[i] != 0) return 0;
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

static void log_header_and_tuples(volatile u32 *words)
{
    log_word_line("wall_b1_apl_dma_isr_trace header", 0u, 0u, words, 8u);
    log_value("wall_b1_apl_dma_isr_trace total_calls", words[1]);
    log_value("wall_b1_apl_dma_isr_trace cnt_core0", words[2]);
    log_value("wall_b1_apl_dma_isr_trace cnt_core1", words[3]);
    log_value("wall_b1_apl_dma_isr_trace cnt_err_c0", words[4]);
    log_value("wall_b1_apl_dma_isr_trace cnt_err_c1", words[5]);
    log_value("wall_b1_apl_dma_isr_trace latched_cnt", words[6]);
    log_value("wall_b1_apl_dma_isr_trace ring_seq", words[7]);
    for (u32 slot = 0; slot < LATCH_COUNT; slot++)
        log_word_line("wall_b1_apl_dma_isr_trace first4_latch", slot,
                      TUPLES_OFF + slot * TUPLE_SIZE,
                      words + TUPLES_OFF / 4u + slot * 8u, 8u);
    for (u32 slot = 0; slot < RING_COUNT; slot++)
        log_word_line("wall_b1_apl_dma_isr_trace rolling_ring", slot,
                      RING_OFF + slot * TUPLE_SIZE,
                      words + RING_OFF / 4u + slot * 8u, 8u);
}

static void rollback_on_failure(volatile u32 *hook, volatile u8 *window,
                                u32 site_branch)
{
    if (*hook != site_branch) return;
    write_hook_word(hook, HOOK_STOCK);
    u32 polls = 0, first = 0, final = 0;
    int drained = drain_calls(window_words(window), &polls, &first, &final);
    log_value("wall_b1_apl_dma_isr_trace rollback_drain_polls", polls);
    log_value("wall_b1_apl_dma_isr_trace rollback_drain_first", first);
    log_value("wall_b1_apl_dma_isr_trace rollback_drain_final", final);
    if (drained) zero_window(window_words(window));
    else log_line("wall_b1_apl_dma_isr_trace zero_window=SKIPPED_DRAIN_FAIL");
}

NOINLINE void wall_b1_apl_dma_isr_trace_on(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("wall_b1_apl_dma_isr_trace precheck=FAIL mapping");
        return;
    }
    volatile u32 *hook = hook_address(&maps);
    volatile u8 *window = window_address(&maps);
    volatile u32 *words = window_words(window);
    u32 hook_word = *hook;
    log_value("wall_b1_apl_dma_isr_trace precheck_hook_raw", hook_word);
    if (hook_word != HOOK_STOCK) {
        log_line("wall_b1_apl_dma_isr_trace precheck=FAIL hook_not_stock");
        close_maps(&maps);
        return;
    }
    u32 bad_offset = 0;
    u8 bad_value = 0;
    if (!window_is_zero(window, &bad_offset, &bad_value)) {
        log_value("wall_b1_apl_dma_isr_trace precheck_window_bad_offset", bad_offset);
        log_value("wall_b1_apl_dma_isr_trace precheck_window_bad_byte", bad_value);
        log_line("wall_b1_apl_dma_isr_trace precheck=FAIL window_not_zero");
        close_maps(&maps);
        return;
    }
    u32 size = trampoline_size();
    u32 site_branch = 0;
    if (!size || size > TRAMP_CAPACITY || (size & 1u) ||
        WINDOW_SIZE - (TRAMP_OFF + size) < TRAILING_SLACK ||
        make_bw_word(HOOK_VA, TRAMP_VA, &site_branch) < 0) {
        log_value("wall_b1_apl_dma_isr_trace trampoline_size", size);
        log_line("wall_b1_apl_dma_isr_trace precheck=FAIL trampoline_layout");
        close_maps(&maps);
        return;
    }
    log_line("wall_b1_apl_dma_isr_trace precheck=PASS stock_hook zero_0x280");

    const u8 *source = trampoline_source();
    volatile u8 *destination = window + TRAMP_OFF;
    for (u32 i = 0; i < size; i++) destination[i] = source[i];
    words[0] = HEADER_MAGIC;
    __asm__ volatile("dmb sy" ::: "memory");
    int readback_ok = words[0] == HEADER_MAGIC && trampoline_readback(window, size) &&
                      slack_is_zero(window, size);
    if (!readback_ok) {
        log_line("wall_b1_apl_dma_isr_trace armed=FAIL scratch_readback");
        zero_window(words);
        close_maps(&maps);
        return;
    }

    /* One aligned word store installs B.W; the barrier orders the initialized window. */
    write_hook_word(hook, site_branch);
    u32 hook_after = *hook;
    log_value("wall_b1_apl_dma_isr_trace armed_hook_raw", hook_after);
    if (hook_after != site_branch) {
        log_line("wall_b1_apl_dma_isr_trace armed=FAIL hook_readback");
        rollback_on_failure(hook, window, site_branch);
        close_maps(&maps);
        return;
    }
    log_value("wall_b1_apl_dma_isr_trace trampoline_bytes", size);
    log_line("wall_b1_apl_dma_isr_trace armed=PASS telemetry_only");
    close_maps(&maps);
}

NOINLINE void wall_b1_apl_dma_isr_trace_off(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("wall_b1_apl_dma_isr_trace status=FAIL mapping");
        return;
    }
    volatile u32 *hook = hook_address(&maps);
    volatile u8 *window = window_address(&maps);
    volatile u32 *words = window_words(window);
    u32 site_branch = 0;
    u32 hook_before = *hook;
    log_value("wall_b1_apl_dma_isr_trace off_before", hook_before);
    log_value("wall_b1_apl_dma_isr_trace off_hook_raw", hook_before);
    if (make_bw_word(HOOK_VA, TRAMP_VA, &site_branch) < 0 ||
        (hook_before != site_branch && hook_before != HOOK_STOCK)) {
        log_line("wall_b1_apl_dma_isr_trace status=FAIL hook_not_owned scratch_kept");
        close_maps(&maps);
        return;
    }
    /* Re-read the live site immediately before the one-word stock restore. */
    u32 hook_live = *hook;
    log_value("wall_b1_apl_dma_isr_trace off_hook_live_raw", hook_live);
    if (hook_live != site_branch && hook_live != HOOK_STOCK) {
        log_line("wall_b1_apl_dma_isr_trace status=FAIL hook_changed scratch_kept");
        close_maps(&maps);
        return;
    }
    write_hook_word(hook, HOOK_STOCK);
    u32 hook_after = *hook;
    log_value("wall_b1_apl_dma_isr_trace off_hook_after", hook_after);
    if (hook_after != HOOK_STOCK) {
        log_line("wall_b1_apl_dma_isr_trace status=FAIL stock_restore scratch_kept");
        close_maps(&maps);
        return;
    }

    u32 zero_bad_offset = 0;
    u8 zero_bad_value = 0;
    if (window_is_zero(window, &zero_bad_offset, &zero_bad_value)) {
        log_line("wall_b1_apl_dma_isr_trace drain_ok=PASS already_stock_zero_window");
        log_line("wall_b1_apl_dma_isr_trace status=PASS already_stock");
        close_maps(&maps);
        return;
    }
    if (words[0] != HEADER_MAGIC) {
        log_value("wall_b1_apl_dma_isr_trace off_window_bad_magic", words[0]);
        log_line("wall_b1_apl_dma_isr_trace status=FAIL foreign_scratch_kept");
        close_maps(&maps);
        return;
    }

    u32 drain_polls = 0, drain_first = 0, drain_final = 0;
    int drain_ok = drain_calls(words, &drain_polls, &drain_first, &drain_final);
    log_value("wall_b1_apl_dma_isr_trace drain_polls", drain_polls);
    log_value("wall_b1_apl_dma_isr_trace drain_first", drain_first);
    log_value("wall_b1_apl_dma_isr_trace drain_final", drain_final);

    u32 size = trampoline_size();
    int trampoline_ok = size && size <= TRAMP_CAPACITY &&
                        trampoline_readback(window, size);
    int slack_ok = size && size <= TRAMP_CAPACITY && slack_is_zero(window, size);
    if (trampoline_ok) {
        log_value("wall_b1_apl_dma_isr_trace trampoline_readback_bytes", size);
        log_line("wall_b1_apl_dma_isr_trace trampoline_readback=PASS");
    } else {
        log_line("wall_b1_apl_dma_isr_trace trampoline_readback=FAIL");
    }
    log_line(slack_ok ? "wall_b1_apl_dma_isr_trace unused_slack=PASS" :
                        "wall_b1_apl_dma_isr_trace unused_slack=FAIL");
    log_header_and_tuples(words);
    int header_ok = words[0] == HEADER_MAGIC;
    log_line(header_ok ? "wall_b1_apl_dma_isr_trace header_magic=PASS" :
                         "wall_b1_apl_dma_isr_trace header_magic=FAIL");

    if (!drain_ok) {
        log_line("wall_b1_apl_dma_isr_trace drain_ok=FAIL");
        log_line("wall_b1_apl_dma_isr_trace zero_window=SKIPPED_DRAIN_FAIL");
        log_line("wall_b1_apl_dma_isr_trace status=FAIL stock_restored diagnostics_failed");
        close_maps(&maps);
        return;
    }
    log_line("wall_b1_apl_dma_isr_trace drain_ok=PASS");

    /* Scratch is erased only after the hook is stock and three stable reads pass. */
    zero_window(words);
    int zero_ok = window_is_zero(window, &zero_bad_offset, &zero_bad_value);
    if (!zero_ok) {
        log_value("wall_b1_apl_dma_isr_trace zero_bad_offset", zero_bad_offset);
        log_value("wall_b1_apl_dma_isr_trace zero_bad_byte", zero_bad_value);
    }
    if (trampoline_ok && slack_ok && header_ok && zero_ok)
        log_line("wall_b1_apl_dma_isr_trace status=PASS stock_restored");
    else
        log_line("wall_b1_apl_dma_isr_trace status=FAIL stock_restored diagnostics_failed");
    close_maps(&maps);
}

__attribute__((visibility("default")))
void wall_b1_apl_dma_isr_trace_life(int on)
{
    if (on) wall_b1_apl_dma_isr_trace_on();
    else wall_b1_apl_dma_isr_trace_off();
}
