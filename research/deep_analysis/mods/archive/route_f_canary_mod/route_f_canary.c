/*
 * RouteFCanary.mod: guarded Stage-1 Route-F dispatch canary.
 *
 * This module writes a fixed Thumb stub into a verified-zero RAM window,
 * verifies it through /dev/mem, and redirects one slot only after the stub
 * readback succeeds. OFF restores the stock slot and preserves scratch for
 * Step3ADump. It does not write the G+0x3c guard word or any code/data outside
 * the two explicitly allowed write ranges.
 */

#include <stdint.h>

typedef uint32_t u32;
typedef uint8_t u8;

#define O_RDWR 2
#define O_WRONLY 1
#define O_CREAT 64
#define O_APPEND 1024
#define O_SYNC 0x101000

#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_pread64 180
#define NR_pwrite64 181

#define PHYS_DELTA 0x60000000u
#define AVCAM_PHYS 0x035c6000u
#define G3C_PHYS 0x0433ccacu
#define VT_SLOT_PA 0x046a8650u
#define ORIG_SLOT 0x636b12e5u
#define CANARY_ENTRY 0x64695d01u
#define STUB_PA 0x04695d00u
#define SCRATCH_PA 0x04695e00u
#define ZERO_CHECK_LEN 0x140u

#define INLINE static __attribute__((always_inline)) inline

static const u8 LIRO_HDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

static const u32 CANARY_STUB[13] = {
    0x4a0ab40cu, /* push {r2, r3}; ldr r2, [pc, #0x28] */
    0x60134b0au, /* ldr r3, [pc, #0x28]; str r3, [r2, #0x00] */
    0xf1036853u, /* ldr r3, [r2, #0x04]; add.w r3, r3, #1 (first halfword) */
    0x60530301u, /* add.w r3, r3, #1 (second halfword); str r3, [r2, #0x04] */
    0x60d16090u, /* str r0, [r2, #0x08]; str r1, [r2, #0x0c] */
    0xe010f8c2u, /* str.w lr, [r2, #0x10] */
    0x7d0bb119u, /* cbz r1, 0x64695d22; ldrb r3, [r1, #0x14] */
    0x684b6153u, /* str r3, [r2, #0x14]; ldr r3, [r1, #0x04] */
    0xbc0c6193u, /* str r3, [r2, #0x18]; pop {r2, r3} */
    0xf000f8dfu, /* ldr.w pc, [pc, #0x0] */
    0x636b12e5u, /* sfmc_enc_timing::setup, Thumb bit set */
    0x64695e00u, /* scratch VA */
    0x1337cafeu, /* scratch magic */
};

INLINE long sc3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory", "cc");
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
    register long r7 __asm__("r7") = NR_close;
    register long r0 __asm__("r0") = fd;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7) : "memory", "cc");
    return r0;
}

INLINE long sys_write(long fd, const void *buffer, long count)
{
    return sc3(NR_write, fd, (long)buffer, count);
}

INLINE int pread_exact(long fd, u32 pa, void *buffer, u32 count)
{
    u8 *dst = (u8 *)buffer;
    u32 done = 0;
    while (done < count) {
        long got = sc6(NR_pread64, fd, (long)(dst + done), (long)(count - done),
                       0, (long)(pa + done), 0);
        if (got <= 0) return -1;
        done += (u32)got;
    }
    return 0;
}

INLINE int pwrite_exact(long fd, u32 pa, const void *buffer, u32 count)
{
    const u8 *src = (const u8 *)buffer;
    u32 done = 0;
    while (done < count) {
        long put = sc6(NR_pwrite64, fd, (long)(src + done), (long)(count - done),
                       0, (long)(pa + done), 0);
        if (put <= 0) return -1;
        done += (u32)put;
    }
    return 0;
}

INLINE u32 load_u32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

INLINE void store_u32(u8 *p, u32 value)
{
    p[0] = (u8)value;
    p[1] = (u8)(value >> 8);
    p[2] = (u8)(value >> 16);
    p[3] = (u8)(value >> 24);
}

INLINE int bytes_equal(const u8 *a, const u8 *b, u32 count)
{
    for (u32 i = 0; i < count; i++) if (a[i] != b[i]) return 0;
    return 1;
}

INLINE void put_char(char *line, u32 *n, char value)
{
    line[(*n)++] = value;
}

INLINE void put_lit(char *line, u32 *n, const char *value)
{
    while (*value) line[(*n)++] = *value++;
}

INLINE void put_hex(char *line, u32 *n, u32 value)
{
    static const char digits[] = "0123456789abcdef";
    for (int shift = 28; shift >= 0; shift -= 4)
        line[(*n)++] = digits[(value >> (u32)shift) & 0x0fu];
}

INLINE void emit_line(long logfd, char *line, u32 n)
{
    if (logfd < 0) return;
    line[n++] = '\n';
    (void)sys_write(logfd, line, (long)n);
}

INLINE void emit_simple(long logfd, const char *message)
{
    char line[64];
    u32 n = 0;
    put_lit(line, &n, message);
    emit_line(logfd, line, n);
}

INLINE void emit_value(long logfd, const char *message, u32 value)
{
    char line[80];
    u32 n = 0;
    put_lit(line, &n, message);
    put_hex(line, &n, value);
    emit_line(logfd, line, n);
}

INLINE void emit_scratch(long logfd, const u32 *words)
{
    char line[192];
    u32 n = 0;
    put_lit(line, &n, "rfc_scratch");
    for (u32 i = 0; i < 8u; i++) {
        put_lit(line, &n, " w");
        put_char(line, &n, (char)('0' + i));
        put_char(line, &n, '=');
        put_hex(line, &n, words[i]);
    }
    emit_line(logfd, line, n);
}

INLINE int check_liro(long fd)
{
    u8 header[16];
    return pread_exact(fd, AVCAM_PHYS, header, sizeof(header)) == 0 &&
           bytes_equal(header, LIRO_HDR, sizeof(header));
}

INLINE int read_word(long fd, u32 pa, u32 *value)
{
    u8 bytes[4];
    if (pread_exact(fd, pa, bytes, sizeof(bytes)) < 0) return -1;
    *value = load_u32(bytes);
    return 0;
}

INLINE int write_word(long fd, u32 pa, u32 value)
{
    u8 bytes[4];
    store_u32(bytes, value);
    return pwrite_exact(fd, pa, bytes, sizeof(bytes));
}

INLINE int stub_matches(const u8 *bytes)
{
    for (u32 i = 0; i < 13u; i++)
        if (load_u32(bytes + i * 4u) != CANARY_STUB[i]) return 0;
    return 1;
}

INLINE int read_stub(long fd, u8 *bytes)
{
    return pread_exact(fd, STUB_PA, bytes, sizeof(u32) * 13u);
}

INLINE int clear_stub(long fd, u8 *zero_stub)
{
    for (u32 i = 0; i < sizeof(u32) * 13u; i++) zero_stub[i] = 0;
    return pwrite_exact(fd, STUB_PA, zero_stub, sizeof(u32) * 13u);
}

INLINE void restore_slot_and_clear_stub(long fd, u8 *zero_stub)
{
    (void)write_word(fd, VT_SLOT_PA, ORIG_SLOT);
    (void)clear_stub(fd, zero_stub);
}

INLINE int route_on(long fd, long logfd)
{
    u8 g3c = 0xffu;
    if (pread_exact(fd, G3C_PHYS, &g3c, 1) < 0) {
        emit_simple(logfd, "rfc_g3c_read_err");
        return -3;
    }
    if (g3c != 0) {
        emit_value(logfd, "rfc_g3c_nonzero ", (u32)g3c);
        return -4;
    }

    u32 slot = 0;
    if (read_word(fd, VT_SLOT_PA, &slot) < 0) {
        emit_simple(logfd, "rfc_slot_read_err");
        return -5;
    }

    u8 stub_readback[sizeof(u32) * 13u];
    if (slot == CANARY_ENTRY && read_stub(fd, stub_readback) == 0 &&
        stub_matches(stub_readback)) {
        emit_simple(logfd, "rfc_already_armed");
        return 0;
    }
    if (slot != ORIG_SLOT) {
        emit_value(logfd, "rfc_slot_unexpected ", slot);
        return -6;
    }

    u8 region[ZERO_CHECK_LEN];
    if (pread_exact(fd, STUB_PA, region, sizeof(region)) < 0) {
        emit_simple(logfd, "rfc_zero_check_read_err");
        return -7;
    }
    for (u32 i = 0; i < sizeof(region); i++) {
        if (region[i] != 0) {
            emit_simple(logfd, "rfc_bss_nonzero");
            return -8;
        }
    }

    u8 zero_stub[sizeof(u32) * 13u];
    if (pwrite_exact(fd, STUB_PA, CANARY_STUB, sizeof(CANARY_STUB)) < 0) {
        (void)clear_stub(fd, zero_stub);
        emit_simple(logfd, "rfc_stub_write_err");
        return -9;
    }
    if (read_stub(fd, stub_readback) < 0 || !stub_matches(stub_readback)) {
        (void)clear_stub(fd, zero_stub);
        emit_simple(logfd, "rfc_stub_readback_err");
        return -10;
    }

    if (write_word(fd, VT_SLOT_PA, CANARY_ENTRY) < 0) {
        restore_slot_and_clear_stub(fd, zero_stub);
        emit_simple(logfd, "rfc_slot_write_err");
        return -11;
    }
    u32 slot_readback = 0;
    if (read_word(fd, VT_SLOT_PA, &slot_readback) < 0 || slot_readback != CANARY_ENTRY) {
        restore_slot_and_clear_stub(fd, zero_stub);
        emit_simple(logfd, "rfc_slot_readback_err");
        return -12;
    }

    emit_simple(logfd, "rfc_armed 646a8650->64695d01");
    return 0;
}

INLINE int route_off(long fd, long logfd)
{
    int result = 0;
    u32 slot = 0;
    if (read_word(fd, VT_SLOT_PA, &slot) < 0) {
        emit_simple(logfd, "rfc_slot_read_err");
        result = -13;
    } else if (slot != ORIG_SLOT) {
        u32 restored = 0;
        if (write_word(fd, VT_SLOT_PA, ORIG_SLOT) == 0 &&
            read_word(fd, VT_SLOT_PA, &restored) == 0 && restored == ORIG_SLOT) {
            emit_simple(logfd, "rfc_restored");
        } else {
            emit_simple(logfd, "rfc_restore_err");
            result = -14;
        }
    } else {
        emit_simple(logfd, "rfc_already_stock");
    }

    u8 scratch_bytes[32];
    u32 scratch[8];
    if (pread_exact(fd, SCRATCH_PA, scratch_bytes, sizeof(scratch_bytes)) < 0) {
        emit_simple(logfd, "rfc_scratch_read_err");
        if (result == 0) result = -15;
    } else {
        for (u32 i = 0; i < 8u; i++) scratch[i] = load_u32(scratch_bytes + i * 4u);
        emit_scratch(logfd, scratch);
    }
    return result;
}

__attribute__((visibility("default")))
int route_f_canary_life(int on)
{
    long logfd = sys_open("/tmp_bt/mods/route_f_canary.log",
                          O_WRONLY | O_CREAT | O_APPEND, 0644);
    long fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        emit_simple(logfd, "rfc_devmem_bad");
        if (logfd >= 0) (void)sys_close(logfd);
        return -1;
    }

    int result;
    if (!check_liro(fd)) {
        emit_simple(logfd, "rfc_liro_bad");
        result = -2;
    } else {
        result = on ? route_on(fd, logfd) : route_off(fd, logfd);
    }

    (void)sys_close(fd);
    if (logfd >= 0) (void)sys_close(logfd);
    return result;
}
