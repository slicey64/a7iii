/* Three reversible, one-byte .text immediate edits for Wall B1. */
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
#define NR_munmap 91
#define NR_mmap2 192

#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1

#define LOG_PATH "/tmp_bt/wall_b1_text_imm.log"
#define PAGE_SIZE 0x1000u
#define PAGE_COUNT 2u
#define SITE_COUNT 3u

/* page index, page offset, VA, stock bytes as LE u32, patched bytes as LE u32 */
#define TEXT_IMM_SITES(X) \
    X(0u, 0x132u, 0x63779132u, 0x7207f44fu, 0x7200f44fu) \
    X(0u, 0x16au, 0x6377916au, 0x6287f44fu, 0x6280f44fu) \
    X(1u, 0x9a8u, 0x637779a8u, 0x6287f44fu, 0x6280f44fu)

#define TEXT_IMM_ROW(page_, off_, va_, stock_, patched_) \
    { page_, off_, va_, stock_, patched_ },

typedef struct {
    u32 page;
    u32 offset;
    u32 va;
    u32 stock;
    u32 patched;
} patch_t;

static const u32 PAGE_PA[PAGE_COUNT] = {0x03779000u, 0x03777000u};
static const patch_t PATCHES[] = { TEXT_IMM_SITES(TEXT_IMM_ROW) };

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
                    const patch_t *patch, u32 bytes)
{
    char line[144];
    u32 at = append_text(line, 0, "wall_b1_text_imm ");
    at = append_text(line, at, phase);
    at = append_text(line, at, " site=");
    at = append_hex(line, at, index);
    at = append_text(line, at, " va=");
    at = append_hex(line, at, patch->va);
    at = append_text(line, at, " bytes=");
    for (u32 i = 0; i < 4u; i++) {
        u8 byte = (u8)(bytes >> (i * 8u));
        line[at++] = HEX[byte >> 4];
        line[at++] = HEX[byte & 0xfu];
    }
    line[at] = 0;
    return log_line(fd, line);
}

static u32 read_site(volatile u8 *page, const patch_t *patch)
{
    volatile const u8 *p = page + patch->offset;
    return (u32)p[0] | ((u32)p[1] << 8) |
           ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static void write_patch_byte(volatile u8 *page, const patch_t *patch, u32 value)
{
    page[patch->offset + 2u] = (u8)(value >> 16);
    __asm__ volatile("dmb sy" ::: "memory");
}

static volatile u8 *map_page(long fd, u32 pa)
{
    long result = sc6(NR_mmap2, 0, PAGE_SIZE, PROT_READ | PROT_WRITE,
                      MAP_SHARED, fd, pa >> 12);
    if (syscall_failed(result) || result == 0) return (volatile u8 *)0;
    return (volatile u8 *)result;
}

static void close_maps(long fd, volatile u8 *pages[PAGE_COUNT])
{
    for (u32 i = 0; i < PAGE_COUNT; i++)
        if (pages[i]) (void)sc3(NR_munmap, (long)pages[i], PAGE_SIZE, 0);
    if (fd >= 0) (void)sc3(NR_close, fd, 0, 0);
}

static int restore_previous(long log_fd, volatile u8 *pages[PAGE_COUNT],
                            const u32 previous[SITE_COUNT])
{
    int failed = 0;
    for (u32 i = 0; i < SITE_COUNT; i++)
        write_patch_byte(pages[PATCHES[i].page], &PATCHES[i], previous[i]);
    for (u32 i = 0; i < SITE_COUNT; i++) {
        u32 got = read_site(pages[PATCHES[i].page], &PATCHES[i]);
        (void)log_site(log_fd, "rollback_site", i, &PATCHES[i], got);
        if (got != previous[i]) failed = 1;
    }
    if (failed) {
        (void)log_line(log_fd, "wall_b1_text_imm rollback=FAIL byte_restore");
        return -1;
    }
    (void)log_line(log_fd, "wall_b1_text_imm rollback=PASS prior_state_restored");
    return 0;
}

__attribute__((visibility("default")))
int wall_b1_text_imm_life(int on)
{
    long log_fd = sc3(NR_open, (long)LOG_PATH,
                      O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (syscall_failed(log_fd)) return -1;
    if (log_line(log_fd, on ? "wall_b1_text_imm action=ON" :
                              "wall_b1_text_imm action=OFF") < 0) {
        (void)sc3(NR_close, log_fd, 0, 0);
        return -2;
    }

    long fd = sc3(NR_open, (long)"/dev/mem", O_RDWR | O_SYNC, 0);
    if (syscall_failed(fd)) {
        (void)log_line(log_fd, "wall_b1_text_imm status=FAIL devmem_open");
        (void)sc3(NR_close, log_fd, 0, 0);
        return -2;
    }

    volatile u8 *pages[PAGE_COUNT];
    for (u32 i = 0; i < PAGE_COUNT; i++) pages[i] = (volatile u8 *)0;
    for (u32 i = 0; i < PAGE_COUNT; i++) {
        pages[i] = map_page(fd, PAGE_PA[i]);
        if (!pages[i]) {
            (void)log_value(log_fd, "wall_b1_text_imm map_page_fail_pa", PAGE_PA[i]);
            close_maps(fd, pages);
            (void)sc3(NR_close, log_fd, 0, 0);
            return -3 - (int)i;
        }
    }
    (void)sc3(NR_close, fd, 0, 0);

    u32 previous[SITE_COUNT];
    int precheck_failed = 0;
    for (u32 i = 0; i < SITE_COUNT; i++) {
        previous[i] = read_site(pages[PATCHES[i].page], &PATCHES[i]);
        if (log_site(log_fd, on ? "on_precheck" : "off_precheck",
                     i, &PATCHES[i], previous[i]) < 0)
            precheck_failed = 1;
        if (on) {
            if (previous[i] != PATCHES[i].stock) precheck_failed = 1;
        } else if (previous[i] != PATCHES[i].stock &&
                   previous[i] != PATCHES[i].patched) {
            precheck_failed = 1;
        }
    }
    if (precheck_failed) {
        (void)log_line(log_fd, "wall_b1_text_imm precheck=FAIL refusing_all_writes");
        close_maps(-1, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -4;
    }
    if (log_line(log_fd, on ? "wall_b1_text_imm precheck=PASS all_stock" :
                              "wall_b1_text_imm precheck=PASS stock_or_patched") < 0) {
        close_maps(-1, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -5;
    }

    int failed = 0;
    for (u32 i = 0; i < SITE_COUNT; i++) {
        u32 desired = on ? PATCHES[i].patched : PATCHES[i].stock;
        if (previous[i] != desired)
            write_patch_byte(pages[PATCHES[i].page], &PATCHES[i], desired);
        u32 got = read_site(pages[PATCHES[i].page], &PATCHES[i]);
        if (log_site(log_fd, on ? "on_readback" : "off_readback",
                     i, &PATCHES[i], got) < 0 || got != desired) {
            failed = 1;
            break;
        }
    }
    if (failed) {
        (void)restore_previous(log_fd, pages, previous);
        (void)log_line(log_fd, "wall_b1_text_imm status=FAIL write_or_readback");
        close_maps(-1, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -6;
    }

    if (log_line(log_fd, on ?
                 "wall_b1_text_imm armed=PASS edits=3 cache_maintenance=none" :
                 "wall_b1_text_imm status=PASS stock_restored") < 0) {
        (void)restore_previous(log_fd, pages, previous);
        (void)log_line(log_fd, "wall_b1_text_imm status=FAIL final_log_write_rolled_back");
        close_maps(-1, pages);
        (void)sc3(NR_close, log_fd, 0, 0);
        return -7;
    }

    close_maps(-1, pages);
    (void)sc3(NR_close, log_fd, 0, 0);
    return 0;
}
