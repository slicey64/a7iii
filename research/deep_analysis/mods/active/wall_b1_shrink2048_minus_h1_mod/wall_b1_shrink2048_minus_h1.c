/*
 * Wall B1 Shrink 2048: reversible RAM-only height probe for Sony A7 III FW 4.04.
 *
 * This lifecycle edits one live YC .bss height and twenty-seven file-backed
 * av-cam .rodata fields through five exact /dev/mem pages. It installs no firmware
 * hooks, writes no firmware .text, and uses no RTOS scratch.
 */
#include <stdint.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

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

#define LOG_PATH "/tmp_bt/wall_b1_shrink2048_minus_h1.log"
#define PAGE_COUNT 5u
#define PAGE_SIZE 0x1000u
#define PHYS_DELTA 0x60000000u

static const u32 PAGE_PA[PAGE_COUNT] = {
    0x03e08000u, /* apl_mov_get_table rows */
    0x0433a000u, /* live YC table in firmware .bss */
    0x03e05000u, /* APL profile rows */
    0x03e4c000u, /* APL geometry rows */
    0x03e09000u, /* ID 0x13 APL port template row */
};

/* page-index, page-offset, width-in-bytes, stock, 2048-target */
#define PATCH_TARGETS(X) \
    X(0, 0xb3e, 2, 0x870, 0x800) \
    X(0, 0xb4e, 2, 0x870, 0x800) \
    X(1, 0x384, 2, 0x870, 0x800) \
    X(2, 0x2cc, 4, 0x21c, 0x200) \
    X(2, 0x2d4, 4, 0x21c, 0x200) \
    X(2, 0x6f4, 4, 0x21c, 0x200) \
    X(2, 0x6fc, 4, 0x21c, 0x200) \
    X(3, 0x180, 2, 0x870, 0x800) \
    X(3, 0x218, 2, 0x870, 0x800) \
    X(3, 0x228, 2, 0x21c, 0x200) \
    X(3, 0x2c0, 2, 0x21c, 0x200) \
    X(2, 0x154, 4, 0x1fe00, 0x1e000) \
    X(2, 0x1ec, 4, 0x1fe00, 0x1e000) \
    X(0, 0xc8c, 4, 0x10e00, 0x10000) \
    X(0, 0xc98, 4, 0x18e00, 0x18000) \
    X(0, 0xc9c, 4, 0x10e00, 0x10000) \
    X(4, 0x068, 4, 0x10e00, 0x10000) \
    X(4, 0x074, 4, 0x18e00, 0x18000) \
    X(4, 0x078, 4, 0x10e00, 0x10000) \
    X(4, 0x12c, 4, 0x870, 0x800) \
    X(4, 0xdf0, 4, 0x870, 0x800) \
    X(4, 0x134, 4, 0x21c, 0x200) \
    X(4, 0x13c, 4, 0x87, 0x80) \
    X(4, 0xdf8, 4, 0x21c, 0x200) \
    X(4, 0xe00, 4, 0x87, 0x80) \
    X(4, 0xe44, 4, 0x4380, 0x4000) \
    X(3, 0x2d0, 2, 0x4164, 0x3e00) \
    X(3, 0x368, 2, 0x4380, 0x4000)

#define TARGET_ROW(page_, off_, width_, stock_, patch_) \
    { page_, off_, width_, stock_, patch_ },

typedef struct {
    u32 page;
    u32 offset;
    u32 width;
    u32 stock;
    u32 patched;
} patch_t;

static const patch_t PATCHES[] = { PATCH_TARGETS(TARGET_ROW) };
#define PATCH_COUNT ((u32)(sizeof(PATCHES) / sizeof(PATCHES[0])))

static const char HEX[] = "0123456789abcdef";

static int syscall_failed(long value)
{
    return value < 0 && value >= -4095;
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
    u32 len = 0;
    while (text[len]) len++;
    if (write_all(fd, text, len) < 0) return -1;
    return write_all(fd, "\n", 1);
}

static int log_item(long fd, const char *label, u32 index, u32 value)
{
    char line[96];
    u32 at = append_text(line, 0, label);
    at = append_text(line, at, " index=");
    at = append_hex(line, at, index);
    at = append_text(line, at, " value=0x");
    at = append_hex(line, at, value);
    line[at] = 0;
    return log_line(fd, line);
}

static volatile u8 *map_page(long fd, u32 pa)
{
    long result = sc6(NR_mmap2, 0, PAGE_SIZE, PROT_READ | PROT_WRITE,
                      MAP_SHARED, fd, pa >> 12);
    if (syscall_failed(result) || result == 0) return (volatile u8 *)0;
    return (volatile u8 *)result;
}

static u32 read_target(volatile u8 *page, const patch_t *patch)
{
    volatile u8 *address = page + patch->offset;
    if (patch->width == 2u) return *(volatile const u16 *)address;
    return *(volatile const u32 *)address;
}

static void write_target(volatile u8 *page, const patch_t *patch, u32 value)
{
    volatile u8 *address = page + patch->offset;
    if (patch->width == 2u) *(volatile u16 *)address = (u16)value;
    else *(volatile u32 *)address = value;
    __asm__ volatile("dmb sy" ::: "memory");
}

static void close_maps(long fd, volatile u8 *pages[PAGE_COUNT])
{
    for (u32 i = 0; i < PAGE_COUNT; i++)
        if (pages[i]) (void)sc3(NR_munmap, (long)pages[i], PAGE_SIZE, 0);
    if (fd >= 0) (void)sc3(NR_close, fd, 0, 0);
}

static int rollback(long log_fd, volatile u8 *pages[PAGE_COUNT],
                    const u32 previous[28])
{
    int failed = 0;
    for (u32 i = 0; i < PATCH_COUNT; i++)
        write_target(pages[PATCHES[i].page], &PATCHES[i], previous[i]);
    for (u32 i = 0; i < PATCH_COUNT; i++) {
        u32 got = read_target(pages[PATCHES[i].page], &PATCHES[i]);
        if (got != previous[i]) {
            log_item(log_fd, "rollback=FAIL", i, got);
            failed = 1;
        }
    }
    if (!failed) log_line(log_fd, "rollback=PASS previous_values_restored");
    return failed ? -1 : 0;
}

__attribute__((visibility("default")))
int wall_b1_shrink2048_minus_h1_life(int on)
{
    long log_fd = sys_open(LOG_PATH, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (syscall_failed(log_fd)) return -1;
    if (log_line(log_fd, on ? "wall_b1_shrink2048_minus_h1 action=ON" :
                              "wall_b1_shrink2048_minus_h1 action=OFF") < 0) {
        (void)sc3(NR_close, log_fd, 0, 0);
        return -2;
    }
    if (log_line(log_fd, "apl_templates=patched targets=28") < 0) {
        (void)sc3(NR_close, log_fd, 0, 0);
        return -2;
    }

    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (syscall_failed(fd)) {
        log_line(log_fd, "status=FAIL devmem_open");
        (void)sc3(NR_close, log_fd, 0, 0);
        return -2;
    }

    volatile u8 *pages[PAGE_COUNT];
    for (u32 i = 0; i < PAGE_COUNT; i++) pages[i] = (volatile u8 *)0;
    for (u32 i = 0; i < PAGE_COUNT; i++) {
        pages[i] = map_page(fd, PAGE_PA[i]);
        if (!pages[i]) {
            log_item(log_fd, "status=FAIL map_page", i, PAGE_PA[i]);
            close_maps(fd, pages);
            (void)sc3(NR_close, log_fd, 0, 0);
            return -3 - (int)i;
        }
    }

    u32 previous[28];
    int precheck_failed = 0;
    for (u32 i = 0; i < PATCH_COUNT; i++) {
        previous[i] = read_target(pages[PATCHES[i].page], &PATCHES[i]);
        int stock = previous[i] == PATCHES[i].stock;
        int patched = previous[i] == PATCHES[i].patched;
        if ((on && !stock) || (!on && !stock && !patched)) {
            log_item(log_fd, "precheck=FAIL", i, previous[i]);
            precheck_failed = 1;
        }
    }
    if (precheck_failed) {
        log_line(log_fd, "precheck=FAIL refusing_all_writes");
        close_maps(fd, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -5;
    }
    if (log_line(log_fd, on ? "precheck=PASS all_stock" :
                              "precheck=PASS stock_or_patched") < 0) {
        close_maps(fd, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -5;
    }

    int failed = 0;
    for (u32 i = 0; i < PATCH_COUNT; i++) {
        u32 desired = on ? PATCHES[i].patched : PATCHES[i].stock;
        if (previous[i] != desired)
            write_target(pages[PATCHES[i].page], &PATCHES[i], desired);
        u32 got = read_target(pages[PATCHES[i].page], &PATCHES[i]);
        if (got != desired) {
            log_item(log_fd, "readback=FAIL", i, got);
            failed = 1;
            break;
        }
    }

    if (failed) {
        (void)rollback(log_fd, pages, previous);
        log_line(log_fd, "status=FAIL write_or_readback");
        close_maps(fd, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -6;
    }

    if (log_line(log_fd, on ? "armed=PASS" :
                              "status=PASS stock_restored") < 0) {
        (void)rollback(log_fd, pages, previous);
        (void)log_line(log_fd, "status=FAIL final_log_write_rolled_back");
        close_maps(fd, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -7;
    }
    close_maps(fd, pages);
    (void)sc3(NR_close, log_fd, 0, 0);
    return 0;
}
