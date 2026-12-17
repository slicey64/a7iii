/* Telemetry-only mask selector trace for Wall B1. */
#include <stdint.h>

typedef uint8_t u8;
typedef uint16_t u16;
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

#define LOG_PATH "/tmp_bt/wall_b1_mask_trace.log"
#define PAGE_SIZE 0x1000u
#define HOOK_VA 0x639301c8u
#define HOOK_PA (HOOK_VA - 0x60000000u)
#define HOOK_PAGE_PA (HOOK_PA & ~(PAGE_SIZE - 1u))
#define HOOK_OFF (HOOK_PA & (PAGE_SIZE - 1u))
#define HOOK_STOCK 0xb92eb130u
#define HOOK_TAIL_CC_VA 0x639301ccu
#define HOOK_TAIL_1D8_VA 0x639301d8u
#define TRAMP_VA 0x64696020u
#define TRAMP_HOOK_BRANCH_VA TRAMP_VA
#define WINDOW_VA 0x64695f00u
#define WINDOW_END 0x6469617fu
#define WINDOW_SIZE 0x280u
#define WINDOW_PAGE_PA ((WINDOW_VA - 0x60000000u) & ~(PAGE_SIZE - 1u))
#define WINDOW_PAGE_OFF ((WINDOW_VA - 0x60000000u) & (PAGE_SIZE - 1u))
#define WINDOW_MAP_LEN 0x2000u
#define HEADER_SIZE 0x20u
#define TUPLES_OFF 0x20u
#define TUPLE_SIZE 0x20u
#define TUPLE_COUNT 8u
#define LATCH_COUNT 4u
#define RING_COUNT 4u
#define RING_OFF 0xa0u
#define TRAMP_OFF 0x120u
#define TRAMP_CAPACITY 0x140u
#define GUARD_OFF 0x280u
#define GUARD_SIZE 0x20u
#define HEADER_MAGIC 0x544d4257u /* "WBMT" */
#define MASK_LO_VA 0x640dc0f0u
#define MASK_HI_VA 0x640dc0f4u
#define STATE_VA 0x64653a78u
#define SEL1_VA 0x641f0830u
#define P0_VA 0x641ef4f4u
#define P1_VA 0x641ef500u
#define DEVMEM_DELTA 0x60000000u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

extern const u8 wall_b1_mask_tramp_start[]
    __attribute__((visibility("hidden")));
extern const u8 wall_b1_mask_tramp_tail_cc[]
    __attribute__((visibility("hidden")));
extern const u8 wall_b1_mask_tramp_tail_1d8[]
    __attribute__((visibility("hidden")));
extern const u8 wall_b1_mask_tramp_end[]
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
    char line[112];
    u32 at = append_text(line, 0, label);
    at = append_text(line, at, "=0x");
    at = append_hex(line, at, value);
    line[at] = 0;
    log_line(line);
}

NOINLINE void log_word_line(const char *label, u32 index, u32 offset,
                            volatile const u32 *words, u32 count)
{
    for (u32 start = 0; start < count; start += 8u) {
        u32 line_words = count - start;
        if (line_words > 8u) line_words = 8u;
        char line[160];
        u32 at = append_text(line, 0, label);
        at = append_text(line, at, " index=");
        at = append_hex(line, at, index);
        at = append_text(line, at, " off=");
        at = append_hex(line, at, offset + start * 4u);
        for (u32 i = 0; i < line_words; i++) {
            line[at++] = ' ';
            at = append_hex(line, at, words[start + i]);
        }
        line[at] = 0;
        log_line(line);
    }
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
        log_value("devmem_open_errno", syscall_errno(maps->fd));
        maps->fd = -1;
        return -1;
    }
    long mapped = sc6(NR_mmap2, 0, PAGE_SIZE, PROT_READ | PROT_WRITE,
                      MAP_SHARED, maps->fd, (long)(HOOK_PAGE_PA >> 12));
    if (syscall_failed(mapped)) {
        log_value("hook_page_map_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->hook_page = (volatile u8 *)mapped;
    mapped = sc6(NR_mmap2, 0, WINDOW_MAP_LEN, PROT_READ | PROT_WRITE,
                 MAP_SHARED, maps->fd, (long)(WINDOW_PAGE_PA >> 12));
    if (syscall_failed(mapped)) {
        log_value("window_pages_map_errno", syscall_errno(mapped));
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
    return (u32)(uintptr_t)wall_b1_mask_tramp_end -
           (u32)(uintptr_t)wall_b1_mask_tramp_start;
}

static u32 trampoline_tail_cc_offset(void)
{
    return (u32)(uintptr_t)wall_b1_mask_tramp_tail_cc -
           (u32)(uintptr_t)wall_b1_mask_tramp_start;
}

static u32 trampoline_tail_1d8_offset(void)
{
    return (u32)(uintptr_t)wall_b1_mask_tramp_tail_1d8 -
           (u32)(uintptr_t)wall_b1_mask_tramp_start;
}

static u8 expected_trampoline_byte(const u8 *source, u32 offset,
                                   u32 tail_cc_offset, u32 tail_cc_word,
                                   u32 tail_1d8_offset, u32 tail_1d8_word)
{
    if (offset >= tail_cc_offset && offset < tail_cc_offset + 4u)
        return (u8)(tail_cc_word >> ((offset - tail_cc_offset) * 8u));
    if (offset >= tail_1d8_offset && offset < tail_1d8_offset + 4u)
        return (u8)(tail_1d8_word >> ((offset - tail_1d8_offset) * 8u));
    return source[offset];
}

NOINLINE void wall_b1_mask_trace_on(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("wall_b1_mask_trace precheck=FAIL mapping");
        return;
    }
    volatile u32 *hook = hook_address(&maps);
    volatile u8 *window = window_address(&maps);
    u32 hook_word = *hook;
    log_value("wall_b1_mask_trace precheck_hook_raw", hook_word);
    if (hook_word != HOOK_STOCK) {
        log_line("wall_b1_mask_trace precheck=FAIL hook_not_stock");
        close_maps(&maps);
        return;
    }
    u32 bad_offset = 0;
    u8 bad_value = 0;
    if (!window_is_zero(window, &bad_offset, &bad_value)) {
        log_value("wall_b1_mask_trace precheck_window_bad_offset", bad_offset);
        log_value("wall_b1_mask_trace precheck_window_bad_byte", bad_value);
        log_line("wall_b1_mask_trace precheck=FAIL window_not_zero");
        close_maps(&maps);
        return;
    }
    u32 size = trampoline_size();
    u32 tail_cc_offset = trampoline_tail_cc_offset();
    u32 tail_1d8_offset = trampoline_tail_1d8_offset();
    u32 site_branch = 0, tail_cc_branch = 0, tail_1d8_branch = 0;
    if (size == 0 || size > TRAMP_CAPACITY || (size & 3u) ||
        tail_cc_offset + 4u > size || (tail_cc_offset & 3u) ||
        tail_1d8_offset + 4u > size || (tail_1d8_offset & 3u) ||
        make_bw_word(HOOK_VA, TRAMP_HOOK_BRANCH_VA, &site_branch) < 0 ||
        make_bw_word(TRAMP_VA + tail_cc_offset, HOOK_TAIL_CC_VA,
                     &tail_cc_branch) < 0 ||
        make_bw_word(TRAMP_VA + tail_1d8_offset, HOOK_TAIL_1D8_VA,
                     &tail_1d8_branch) < 0) {
        log_value("wall_b1_mask_trace trampoline_size", size);
        log_line("wall_b1_mask_trace precheck=FAIL trampoline_layout");
        close_maps(&maps);
        return;
    }
    log_line("wall_b1_mask_trace precheck=PASS stock_hook zero_0x280");

    const u8 *source = wall_b1_mask_tramp_start;
    volatile u32 *window_words = (volatile u32 *)window;
    volatile u8 *destination = window + TRAMP_OFF;
    for (u32 i = 0; i < size; i++) destination[i] = source[i];
    volatile u32 *tail_cc = (volatile u32 *)(destination + tail_cc_offset);
    volatile u32 *tail_1d8 = (volatile u32 *)(destination + tail_1d8_offset);
    *tail_cc = tail_cc_branch;
    *tail_1d8 = tail_1d8_branch;
    window_words[0] = HEADER_MAGIC;
    __asm__ volatile("dmb sy" ::: "memory");

    int readback_ok = window_words[0] == HEADER_MAGIC;
    for (u32 i = 0; i < size; i++) {
        u8 expected = expected_trampoline_byte(source, i, tail_cc_offset,
                                               tail_cc_branch, tail_1d8_offset,
                                               tail_1d8_branch);
        if (destination[i] != expected) readback_ok = 0;
    }
    for (u32 i = TRAMP_OFF + size; i < WINDOW_SIZE; i++)
        if (window[i] != 0) readback_ok = 0;
    if (!readback_ok) {
        log_line("wall_b1_mask_trace armed=FAIL scratch_readback");
        close_maps(&maps);
        return;
    }

    *hook = site_branch;
    __asm__ volatile("dmb sy" ::: "memory");
    u32 hook_after = *hook;
    log_value("wall_b1_mask_trace armed_hook_raw", hook_after);
    if (hook_after != site_branch) {
        log_line("wall_b1_mask_trace armed=FAIL hook_readback scratch_kept");
        close_maps(&maps);
        return;
    }
    log_value("wall_b1_mask_trace trampoline_bytes", size);
    log_line("wall_b1_mask_trace armed=PASS telemetry_only");
    close_maps(&maps);
}

static void sleep_50ms(void)
{
    struct { u32 sec; u32 nsec; } request = {0u, 50000000u};
    (void)sc2(NR_nanosleep, (long)&request, 0);
}

static void dump_tuple_set(const char *label, volatile const u32 *window_words,
                           u32 first_slot, u32 count)
{
    for (u32 i = 0; i < count; i++) {
        u32 slot = first_slot + i;
        log_word_line(label, i, TUPLES_OFF + slot * TUPLE_SIZE,
                      window_words + TUPLES_OFF / 4u + slot * 8u, 8u);
    }
}

NOINLINE void wall_b1_mask_trace_off(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("wall_b1_mask_trace status=FAIL mapping");
        return;
    }
    volatile u32 *hook = hook_address(&maps);
    volatile u8 *window = window_address(&maps);
    volatile u32 *window_words = (volatile u32 *)window;
    u32 hook_before = *hook;
    log_value("wall_b1_mask_trace off_hook_raw", hook_before);
    u32 site_branch = 0;
    (void)make_bw_word(HOOK_VA, TRAMP_HOOK_BRANCH_VA, &site_branch);
    if (hook_before == site_branch || hook_before == HOOK_STOCK) {
        *hook = HOOK_STOCK;
        __asm__ volatile("dmb sy" ::: "memory");
    } else {
        log_line("wall_b1_mask_trace status=FAIL hook_not_owned scratch_kept");
        close_maps(&maps);
        return;
    }
    u32 hook_after = *hook;
    log_value("wall_b1_mask_trace off_hook_after", hook_after);
    if (hook_after != HOOK_STOCK) {
        log_line("wall_b1_mask_trace status=FAIL stock_restore scratch_kept");
        close_maps(&maps);
        return;
    }

    u32 drain_first = window_words[1];
    u32 drain_final = drain_first;
    u32 previous = drain_first;
    u32 stable_reads = 1u;
    u32 drain_polls = 0u;
    int drain_ok = 0;
    while (drain_polls < 30u && stable_reads < 3u) {
        sleep_50ms();
        drain_polls++;
        drain_final = window_words[1];
        if (drain_final == previous) stable_reads++;
        else stable_reads = 1u;
        previous = drain_final;
    }
    if (stable_reads >= 3u) drain_ok = 1;
    log_value("wall_b1_mask_trace drain_polls", drain_polls);
    log_value("wall_b1_mask_trace drain_first", drain_first);
    log_value("wall_b1_mask_trace drain_final", drain_final);

    u32 size = trampoline_size();
    u32 tail_cc_offset = trampoline_tail_cc_offset();
    u32 tail_1d8_offset = trampoline_tail_1d8_offset();
    u32 tail_cc_branch = 0, tail_1d8_branch = 0;
    int layout_ok = size != 0 && size <= TRAMP_CAPACITY &&
                    tail_cc_offset + 4u <= size && (tail_cc_offset & 3u) == 0 &&
                    tail_1d8_offset + 4u <= size && (tail_1d8_offset & 3u) == 0 &&
                    make_bw_word(TRAMP_VA + tail_cc_offset, HOOK_TAIL_CC_VA,
                                 &tail_cc_branch) == 0 &&
                    make_bw_word(TRAMP_VA + tail_1d8_offset, HOOK_TAIL_1D8_VA,
                                 &tail_1d8_branch) == 0;
    int trampoline_ok = layout_ok;
    u32 mismatch_offset = 0, expected_value = 0, actual_value = 0;
    if (layout_ok) {
        const u8 *source = wall_b1_mask_tramp_start;
        volatile const u8 *installed = window + TRAMP_OFF;
        for (u32 i = 0; i < size; i++) {
            u8 expected = expected_trampoline_byte(source, i, tail_cc_offset,
                                                   tail_cc_branch, tail_1d8_offset,
                                                   tail_1d8_branch);
            if (installed[i] != expected) {
                trampoline_ok = 0;
                mismatch_offset = i;
                expected_value = expected;
                actual_value = installed[i];
                break;
            }
        }
    }
    if (trampoline_ok) {
        log_value("wall_b1_mask_trace trampoline_readback_bytes", size);
        log_line("wall_b1_mask_trace trampoline_readback=PASS");
    } else {
        log_value("wall_b1_mask_trace trampoline_mismatch_offset", mismatch_offset);
        log_value("wall_b1_mask_trace trampoline_mismatch_expected", expected_value);
        log_value("wall_b1_mask_trace trampoline_mismatch_actual", actual_value);
        log_line("wall_b1_mask_trace trampoline_readback=FAIL");
    }

    int slack_ok = 1;
    u32 slack_start = layout_ok ? TRAMP_OFF + size : TRAMP_OFF;
    for (u32 i = slack_start; i < WINDOW_SIZE; i++) {
        if (window[i] != 0) {
            u32 word_offset = i & ~3u;
            u32 word_value = *(volatile const u32 *)(window + word_offset);
            log_value("wall_b1_mask_trace slack_dirty_offset", i);
            log_value("wall_b1_mask_trace slack_dirty_word_offset", word_offset);
            log_value("wall_b1_mask_trace slack_dirty_word", word_value);
            slack_ok = 0;
            break;
        }
    }
    if (slack_ok) log_line("wall_b1_mask_trace unused_slack=PASS");

    log_word_line("wall_b1_mask_trace header", 0u, 0u,
                  window_words, 8u);
    dump_tuple_set("wall_b1_mask_trace enter_14_15", window_words, 0u,
                   LATCH_COUNT);
    dump_tuple_set("wall_b1_mask_trace rolling_ring", window_words, LATCH_COUNT,
                   RING_COUNT);

    int header_ok = window_words[0] == HEADER_MAGIC;
    if (!header_ok) log_line("wall_b1_mask_trace header_magic=FAIL");
    else log_line("wall_b1_mask_trace header_magic=PASS");
    if (!drain_ok) {
        log_line("wall_b1_mask_trace drain_ok=FAIL");
        log_line("wall_b1_mask_trace zero_window=SKIPPED_DRAIN_FAIL");
        log_line("wall_b1_mask_trace status=FAIL stock_restored diagnostics_failed");
        close_maps(&maps);
        return;
    }
    log_line("wall_b1_mask_trace drain_ok=PASS");

    zero_window(window_words);
    u32 zero_bad_offset = 0;
    u8 zero_bad_value = 0;
    int zero_ok = window_is_zero(window, &zero_bad_offset, &zero_bad_value);
    if (!zero_ok) {
        log_value("wall_b1_mask_trace zero_bad_offset", zero_bad_offset);
        log_value("wall_b1_mask_trace zero_bad_byte", zero_bad_value);
    }
    if (trampoline_ok && slack_ok && header_ok && zero_ok)
        log_line("wall_b1_mask_trace status=PASS stock_restored");
    else
        log_line("wall_b1_mask_trace status=FAIL stock_restored diagnostics_failed");
    close_maps(&maps);
}

__attribute__((visibility("default")))
void wall_b1_mask_trace_life(int on)
{
    if (on) wall_b1_mask_trace_on();
    else wall_b1_mask_trace_off();
}
