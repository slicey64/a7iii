/* Stateless SMOD v2 toggle for the Stage 3B-2 ImolaCreateCh hook. */
#include <stdint.h>

typedef uint32_t u32;
typedef uint8_t u8;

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

#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1

#define LOG_PATH "/tmp_bt/route_f_stage3b2.log"
#define PTR_PAGE 0x04719000u
#define PTR_OFF 0x700u
#define STOCK_HOOK 0x63d5ea6du
#define TRAMP_VA 0x64696280u
#define TRAMP_HOOK (TRAMP_VA | 1u)

#define SCRATCH_PAGE 0x04696000u
#define SCRATCH_OFF 0x200u
#define WINDOW_SIZE 0x100u
#define TELEMETRY_SIZE 0x40u
#define TELEMETRY_MAGIC 0x13373b20u
#define DONE_MAGIC 0x1337d002u
#define PATCH_BEFORE 0x08700f00u
#define PATCH_AFTER 0x09000f00u
#define TRAMP_OFFSET 0x80u
#define TRAMP_CAPACITY (WINDOW_SIZE - TRAMP_OFFSET)

#define NOINLINE static __attribute__((noinline))

extern const u8 route_f_stage3b2_tramp_start[]
    __attribute__((visibility("hidden")));
extern const u8 route_f_stage3b2_tramp_end[]
    __attribute__((visibility("hidden")));

typedef struct {
    long fd;
    volatile u8 *ptr_page;
    volatile u8 *scratch_page;
    int ptr_mapped;
    int scratch_mapped;
} devmem_maps;

static const char HEX[] = "0123456789abcdef";

static int syscall_failed(long value)
{
    return value < 0 && value >= -4095;
}

static u32 syscall_errno(long value)
{
    return (u32)(-value);
}

static long sc2(long nr, long a, long b)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r7)
                     : "memory", "cc");
    return r0;
}

static long sc3(long nr, long a, long b, long c)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7)
                     : "memory", "cc");
    return r0;
}

static long sc6(long nr, long a, long b, long c, long d, long e, long f)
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

static long sys_open(const char *path, long flags, long mode)
{
    return sc3(NR_open, (long)path, flags, mode);
}

static long sys_close(long fd)
{
    return sc3(NR_close, fd, 0, 0);
}

static int write_all(long fd, const char *data, u32 size)
{
    u32 written = 0;
    while (written < size) {
        long amount = sc3(NR_write, fd, (long)(data + written), size - written);
        if (amount <= 0 || (u32)amount > size - written) return -1;
        written += (u32)amount;
    }
    return 0;
}

static void log_raw(const char *data, u32 size)
{
    long fd = sys_open(LOG_PATH, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (syscall_failed(fd)) return;
    (void)write_all(fd, data, size);
    (void)write_all(fd, "\n", 1);
    (void)sys_close(fd);
}

static u32 append_text(char *out, u32 at, const char *text)
{
    while (*text) out[at++] = *text++;
    return at;
}

static u32 append_hex(char *out, u32 at, u32 value)
{
    for (int shift = 28; shift >= 0; shift -= 4)
        out[at++] = HEX[(value >> (u32)shift) & 0xfu];
    return at;
}

static void log_text(const char *text)
{
    u32 size = 0;
    while (text[size]) size++;
    log_raw(text, size);
}

static void log_value(const char *label, u32 value)
{
    char line[96];
    u32 at = append_text(line, 0, label);
    at = append_text(line, at, "=0x");
    at = append_hex(line, at, value);
    log_raw(line, at);
}

static void log_telemetry(volatile const u32 *words)
{
    char line[192];
    u32 at = append_text(line, 0, "route_f_stage3b2_off telemetry");
    for (u32 i = 0; i < TELEMETRY_SIZE / 4u; i++) {
        line[at++] = ' ';
        at = append_hex(line, at, words[i]);
    }
    log_raw(line, at);
}

static void close_maps(devmem_maps *maps)
{
    if (maps->scratch_mapped) {
        (void)sc2(NR_munmap, (long)maps->scratch_page, 4096);
        maps->scratch_mapped = 0;
    }
    if (maps->ptr_mapped) {
        (void)sc2(NR_munmap, (long)maps->ptr_page, 4096);
        maps->ptr_mapped = 0;
    }
    if (maps->fd >= 0) {
        (void)sys_close(maps->fd);
        maps->fd = -1;
    }
}

static int open_maps(devmem_maps *maps)
{
    maps->fd = -1;
    maps->ptr_page = 0;
    maps->scratch_page = 0;
    maps->ptr_mapped = 0;
    maps->scratch_mapped = 0;

    maps->fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (syscall_failed(maps->fd)) {
        log_value("devmem_open_errno", syscall_errno(maps->fd));
        maps->fd = -1;
        return -1;
    }
    long mapped = sc6(NR_mmap2, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED,
                      maps->fd, (long)(PTR_PAGE >> 12));
    if (syscall_failed(mapped)) {
        log_value("ptr_mmap_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->ptr_page = (volatile u8 *)mapped;
    maps->ptr_mapped = 1;

    mapped = sc6(NR_mmap2, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED,
                 maps->fd, (long)(SCRATCH_PAGE >> 12));
    if (syscall_failed(mapped)) {
        log_value("scratch_mmap_errno", syscall_errno(mapped));
        close_maps(maps);
        return -1;
    }
    maps->scratch_page = (volatile u8 *)mapped;
    maps->scratch_mapped = 1;
    return 0;
}

static void zero_window(volatile u32 *words)
{
    for (u32 i = 0; i < WINDOW_SIZE / 4u; i++) words[i] = 0;
    __sync_synchronize();
}

static int window_is_zero(volatile const u8 *window, u32 *bad_offset, u8 *bad_value)
{
    for (u32 i = 0; i < WINDOW_SIZE; i++) {
        u8 value = window[i];
        if (value != 0) {
            *bad_offset = i;
            *bad_value = value;
            return 0;
        }
    }
    __sync_synchronize();
    return 1;
}

NOINLINE void route_f_stage3b2_on(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_text("route_f_stage3b2_on precheck=FAIL mapping");
        return;
    }

    volatile u32 *hook = (volatile u32 *)(maps.ptr_page + PTR_OFF);
    volatile u8 *window = maps.scratch_page + SCRATCH_OFF;
    volatile u32 *window_words = (volatile u32 *)window;
    __sync_synchronize();
    u32 pointer = *hook;
    __sync_synchronize();
    if (pointer != STOCK_HOOK) {
        log_value("route_f_stage3b2_on precheck_hook", pointer);
        log_text("route_f_stage3b2_on precheck=FAIL hook_not_stock");
        close_maps(&maps);
        return;
    }

    u32 bad_offset = 0;
    u8 bad_value = 0;
    if (!window_is_zero(window, &bad_offset, &bad_value)) {
        log_value("route_f_stage3b2_on precheck_scratch_offset", bad_offset);
        log_value("route_f_stage3b2_on precheck_scratch_value", bad_value);
        log_text("route_f_stage3b2_on precheck=FAIL scratch_not_zero");
        close_maps(&maps);
        return;
    }
    log_text("route_f_stage3b2_on precheck=PASS hook_stock scratch_zero");

    u32 trampoline_size = (u32)(uintptr_t)route_f_stage3b2_tramp_end -
                          (u32)(uintptr_t)route_f_stage3b2_tramp_start;
    if (trampoline_size == 0 || trampoline_size > TRAMP_CAPACITY ||
        (trampoline_size & 3u) != 0) {
        log_value("route_f_stage3b2_on trampoline_size", trampoline_size);
        log_text("route_f_stage3b2_on armed=FAIL invalid_trampoline_size");
        close_maps(&maps);
        return;
    }

    zero_window(window_words);
    const u32 *source = (const u32 *)route_f_stage3b2_tramp_start;
    volatile u32 *destination = (volatile u32 *)(window + TRAMP_OFFSET);
    for (u32 i = 0; i < trampoline_size / 4u; i++) destination[i] = source[i];
    window_words[0] = TELEMETRY_MAGIC;
    __sync_synchronize();

    int readback_ok = window_words[0] == TELEMETRY_MAGIC;
    for (u32 i = 1; i < TELEMETRY_SIZE / 4u; i++)
        if (window_words[i] != 0) readback_ok = 0;
    for (u32 i = 0; i < trampoline_size / 4u; i++)
        if (destination[i] != source[i]) readback_ok = 0;
    __sync_synchronize();
    if (!readback_ok) {
        zero_window(window_words);
        log_text("route_f_stage3b2_on armed=FAIL scratch_readback");
        close_maps(&maps);
        return;
    }

    *hook = TRAMP_HOOK;
    __sync_synchronize();
    u32 hook_after = *hook;
    __sync_synchronize();
    if (hook_after != TRAMP_HOOK) {
        if (hook_after == TRAMP_HOOK) *hook = STOCK_HOOK;
        __sync_synchronize();
        if (*hook == STOCK_HOOK) zero_window(window_words);
        log_value("route_f_stage3b2_on armed_hook_readback", hook_after);
        log_text("route_f_stage3b2_on armed=FAIL hook_readback");
        close_maps(&maps);
        return;
    }

    log_value("route_f_stage3b2_on armed_hook", hook_after);
    log_text("route_f_stage3b2_on armed=PASS");
    close_maps(&maps);
}

NOINLINE void route_f_stage3b2_off(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_text("route_f_stage3b2_off status=FAIL mapping");
        return;
    }

    volatile u32 *hook = (volatile u32 *)(maps.ptr_page + PTR_OFF);
    volatile u32 *window_words =
        (volatile u32 *)(maps.scratch_page + SCRATCH_OFF);
    __sync_synchronize();
    log_telemetry(window_words);

    u32 hook_before = *hook;
    log_value("route_f_stage3b2_off hook_before", hook_before);
    *hook = STOCK_HOOK;
    __sync_synchronize();
    u32 hook_after = *hook;
    __sync_synchronize();
    log_value("route_f_stage3b2_off hook_after", hook_after);
    if (hook_after != STOCK_HOOK) {
        log_text("route_f_stage3b2_off status=FAIL hook_restore scratch_kept");
        close_maps(&maps);
        return;
    }

    zero_window(window_words);
    u32 bad_offset = 0;
    u8 bad_value = 0;
    int zero_ok = window_is_zero((volatile const u8 *)window_words,
                                 &bad_offset, &bad_value);
    if (zero_ok) {
        log_text("route_f_stage3b2_off status=PASS hook_stock scratch_zero");
    } else {
        log_value("route_f_stage3b2_off scratch_bad_offset", bad_offset);
        log_value("route_f_stage3b2_off scratch_bad_value", bad_value);
        log_text("route_f_stage3b2_off status=FAIL scratch_zero_readback");
    }
    close_maps(&maps);
}

__attribute__((visibility("default")))
void route_f_stage3b2_life(int on)
{
    if (on) route_f_stage3b2_on();
    else route_f_stage3b2_off();
}
