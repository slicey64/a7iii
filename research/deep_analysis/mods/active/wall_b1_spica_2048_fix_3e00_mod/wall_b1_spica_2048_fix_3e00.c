/* Reversible Path 1A 3e00 geometry variant for Spica 1984x2048. */
#include <stdint.h>

typedef uint8_t u8;
typedef uint32_t u32;

#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 64
#define O_APPEND 1024
#define O_SYNC 0x00101000

#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_nanosleep 162
#define NR_munmap 91
#define NR_mmap2 192

#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1

#define LOG_PATH "/tmp_bt/wall_b1_spica_2048_fix_3e00.log"
#define PAGE_PA 0x03a45000u
#define PAGE_SIZE 0x1000u
#define PATCH_COUNT 5u
#define BRANCH_TARGET_INDEX 4u

/* Page offset, VA, stock LE u32, patched LE u32. Keep order 1..4, then hook. */
#define PATCH_TARGETS(X) \
    X(0x494u, 0x63a45494u, 0x6f04f5b3u, 0x6ff8f5b3u) \
    X(0x49cu, 0x63a4549cu, 0x6f07f5b2u, 0x6f00f5b2u) \
    X(0x4a4u, 0x63a454a4u, 0x5170f44fu, 0x5178f44fu) \
    X(0x4a8u, 0x63a454a8u, 0x1029f240u, 0x1000f240u) \
    X(0x478u, 0x63a45478u, 0xd1226f07u, 0xd10b6f07u)

#define PATCH_ROW(offset_, va_, stock_, patched_) \
    { offset_, va_, stock_, patched_ },

typedef struct {
    u32 offset;
    u32 va;
    u32 stock;
    u32 patched;
} patch_t;

static const patch_t PATCHES[PATCH_COUNT] = {
    PATCH_TARGETS(PATCH_ROW)
};
static const char HEX[] = "0123456789abcdef";

static int syscall_failed(long value)
{
    return value < 0 && value >= -4095;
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

static int write_all(long fd, const char *data, u32 size)
{
    u32 done = 0;
    while (done < size) {
        long amount = sc3(NR_write, fd, (long)(data + done), size - done);
        if (amount <= 0 || (u32)amount > size - done) return -1;
        done += (u32)amount;
    }
    return 0;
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

static int log_line(long fd, const char *text)
{
    u32 length = 0;
    while (text[length]) length++;
    if (write_all(fd, text, length) < 0) return -1;
    return write_all(fd, "\n", 1);
}

static int log_value(long fd, const char *label, u32 value)
{
    char line[112];
    u32 at = append_text(line, 0, label);
    at = append_text(line, at, "=0x");
    at = append_hex(line, at, value);
    line[at] = 0;
    return log_line(fd, line);
}

static int log_site(long fd, const char *phase, u32 index,
                    const patch_t *patch, u32 value)
{
    char line[144];
    u32 at = append_text(line, 0, "wall_b1_spica_2048_fix_3e00 ");
    at = append_text(line, at, phase);
    at = append_text(line, at, " site=");
    at = append_hex(line, at, index);
    at = append_text(line, at, " va=");
    at = append_hex(line, at, patch->va);
    at = append_text(line, at, " value=");
    at = append_hex(line, at, value);
    line[at] = 0;
    return log_line(fd, line);
}

static u32 read_word(volatile u8 *page, const patch_t *patch)
{
    volatile const u32 *word =
        (volatile const u32 *)(const void *)(page + patch->offset);
    return *word;
}

static void write_word(volatile u8 *page, const patch_t *patch, u32 value)
{
    volatile u32 *word = (volatile u32 *)(void *)(page + patch->offset);
    *word = value;
    __asm__ volatile("dmb sy" ::: "memory");
}

static volatile u8 *map_page(long fd)
{
    long result = sc6(NR_mmap2, 0, PAGE_SIZE, PROT_READ | PROT_WRITE,
                      MAP_SHARED, fd, PAGE_PA >> 12);
    if (syscall_failed(result) || result == 0) return (volatile u8 *)0;
    return (volatile u8 *)result;
}

static void close_map(volatile u8 *page)
{
    if (page) (void)sc2(NR_munmap, (long)page, PAGE_SIZE);
}

static int wait_50ms(void)
{
    long request[2] = {0, 50000000};
    long remaining[2] = {0, 0};
    for (;;) {
        long result = sc2(NR_nanosleep, (long)request, (long)remaining);
        if (result == 0) return 0;
        if (result != -4) return -1;
        request[0] = remaining[0];
        request[1] = remaining[1];
    }
}

static int all_stock(const u32 values[PATCH_COUNT])
{
    for (u32 i = 0; i < PATCH_COUNT; i++)
        if (values[i] != PATCHES[i].stock) return 0;
    return 1;
}

static int precheck_values(long log_fd, int on, volatile u8 *page,
                           u32 previous[PATCH_COUNT])
{
    int failed = 0;
    for (u32 i = 0; i < PATCH_COUNT; i++) {
        previous[i] = read_word(page, &PATCHES[i]);
        if (on) {
            if (log_site(log_fd, "on_precheck", i, &PATCHES[i], previous[i]) < 0)
                failed = 1;
            if (previous[i] != PATCHES[i].stock) failed = 1;
        } else {
            if (i == BRANCH_TARGET_INDEX &&
                log_value(log_fd, "wall_b1_spica_2048_fix_3e00 precheck_hook_raw",
                          previous[i]) < 0)
                failed = 1;
            if (log_site(log_fd, "off_before", i, &PATCHES[i], previous[i]) < 0)
                failed = 1;
            if (previous[i] != PATCHES[i].stock &&
                previous[i] != PATCHES[i].patched)
                failed = 1;
        }
    }
    return failed ? -1 : 0;
}

static int restore_after_on_failure(long log_fd, volatile u8 *page)
{
    int failed = 0;
    write_word(page, &PATCHES[BRANCH_TARGET_INDEX],
               PATCHES[BRANCH_TARGET_INDEX].stock);
    if (wait_50ms() < 0) failed = 1;
    for (u32 i = 0; i < BRANCH_TARGET_INDEX; i++)
        write_word(page, &PATCHES[i], PATCHES[i].stock);
    for (u32 i = 0; i < PATCH_COUNT; i++) {
        u32 got = read_word(page, &PATCHES[i]);
        (void)log_site(log_fd, "rollback_readback", i, &PATCHES[i], got);
        if (got != PATCHES[i].stock) failed = 1;
    }
    (void)log_line(log_fd, failed ?
        "wall_b1_spica_2048_fix_3e00 rollback=FAIL" :
        "wall_b1_spica_2048_fix_3e00 rollback=PASS stock_restored");
    return failed ? -1 : 0;
}

__attribute__((visibility("default")))
int wall_b1_spica_2048_fix_3e00_life(int on)
{
    long log_fd = sc3(NR_open, (long)LOG_PATH,
                      O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (syscall_failed(log_fd)) return -1;
    if (log_line(log_fd, on ?
            "wall_b1_spica_2048_fix_3e00 action=ON" :
            "wall_b1_spica_2048_fix_3e00 action=OFF") < 0) {
        (void)sc3(NR_close, log_fd, 0, 0);
        return -2;
    }

    long mem_fd = sc3(NR_open, (long)"/dev/mem", O_RDWR | O_SYNC, 0);
    if (syscall_failed(mem_fd)) {
        (void)log_line(log_fd,
            "wall_b1_spica_2048_fix_3e00 status=FAIL devmem_open");
        (void)sc3(NR_close, log_fd, 0, 0);
        return -3;
    }
    volatile u8 *page = map_page(mem_fd);
    (void)sc3(NR_close, mem_fd, 0, 0);
    if (!page) {
        (void)log_line(log_fd,
            "wall_b1_spica_2048_fix_3e00 status=FAIL map_page pa=03a45000");
        (void)sc3(NR_close, log_fd, 0, 0);
        return -4;
    }

    u32 previous[PATCH_COUNT];
    if (precheck_values(log_fd, on != 0, page, previous) < 0) {
        (void)log_line(log_fd,
            "wall_b1_spica_2048_fix_3e00 precheck=FAIL refusing_all_writes");
        close_map(page);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -5;
    }
    if (log_line(log_fd, on ?
            "wall_b1_spica_2048_fix_3e00 precheck=PASS all_stock" :
            "wall_b1_spica_2048_fix_3e00 precheck=PASS stock_or_patched") < 0) {
        close_map(page);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -6;
    }

    if (on) {
        for (u32 i = 0; i < BRANCH_TARGET_INDEX; i++)
            write_word(page, &PATCHES[i], PATCHES[i].patched);
        /* The hook/redirect word is last; sites 1..4 are live before entry. */
        write_word(page, &PATCHES[BRANCH_TARGET_INDEX],
                   PATCHES[BRANCH_TARGET_INDEX].patched);
    } else if (all_stock(previous)) {
        (void)log_line(log_fd,
            "wall_b1_spica_2048_fix_3e00 status=PASS already_stock");
        close_map(page);
        (void)sc3(NR_close, log_fd, 0, 0);
        return 0;
    } else {
        /* Remove the redirect first, then allow in-flight executions to drain. */
        write_word(page, &PATCHES[BRANCH_TARGET_INDEX],
                   PATCHES[BRANCH_TARGET_INDEX].stock);
        if (wait_50ms() < 0) {
            (void)log_line(log_fd,
                "wall_b1_spica_2048_fix_3e00 status=FAIL nanosleep_after_hook_restore");
            close_map(page);
            (void)sc3(NR_close, log_fd, 0, 0);
            return -7;
        }
        for (u32 i = 0; i < BRANCH_TARGET_INDEX; i++)
            write_word(page, &PATCHES[i], PATCHES[i].stock);
    }

    int failed = 0;
    for (u32 i = 0; i < PATCH_COUNT; i++) {
        u32 expected = on ? PATCHES[i].patched : PATCHES[i].stock;
        u32 got = read_word(page, &PATCHES[i]);
        if (log_site(log_fd, on ? "on_readback" : "off_readback",
                     i, &PATCHES[i], got) < 0 || got != expected)
            failed = 1;
    }
    if (failed) {
        if (on) (void)restore_after_on_failure(log_fd, page);
        (void)log_line(log_fd,
            "wall_b1_spica_2048_fix_3e00 status=FAIL write_or_readback");
        close_map(page);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -8;
    }

    if (log_line(log_fd, on ?
            "wall_b1_spica_2048_fix_3e00 armed=PASS" :
            "wall_b1_spica_2048_fix_3e00 status=PASS stock_restored") < 0) {
        if (on) (void)restore_after_on_failure(log_fd, page);
        close_map(page);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -9;
    }

    close_map(page);
    (void)sc3(NR_close, log_fd, 0, 0);
    return 0;
}
