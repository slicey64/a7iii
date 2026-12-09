/*
 * m3og: the helper library of the A7 III (ILCE-7M3, firmware 4.04) open-gate test kit 2 (a7m3_map, design og_m3_v2).
 *
 * How it runs: the kit writes this file to /tmp/jiritsu/libJit.so with the service file-write command; libJiritsu.so's
 * adj_cmd_set_file2 then loads it with dlopen (a7m3_map M3-F011), which runs the constructor below once inside the
 * service process; the firmware calls dlclose and the kit deletes the file again. The kit sends Jiritsu MOUNT first
 * (M3-F030). Built once per level (build_m3og.sh):
 *
 *   level 1   DUMP, read-only. /proc and /sys facts, the kernel log, where av-cam sits in memory (checked against the 4.04
 *             file), what each block of the design holds now, copies of the sensor and front-end tables, and (v3)
 *             the camera's application log and the state of its output-sync refresh loop.
 *   level 11  TEST 1. Writes the seven sensor bytes of og_m3_v1 into the IMX410 register list (column 14 = drives 0x1f
 *             and 0x89, 4K 24p/25p full frame): the sensor reads 4036 rows from row 61 instead of 3412 from row 373.
 *   level 21  TEST 2. Test 1 plus both front-end records of those drives (heights +624, vertical step 6888) and, new
 *             in v3, the camera-core timing pair of the drive (line count 2030 for the 4050-line head, cycle 726 /
 *             696): the whole sensor height, squeezed into the stock 4K frame. v2's test 2 left the timing pair at
 *             the stock 3436 lines; the camera lost its output sync and restarted itself (M3-F039..F041).
 *   level 22  TEST 3. The same three parts for half the extra height (3724 rows from row 217, heights +312).
 *   level 23  TEST 4. The same for a quarter (3568 rows from row 295, heights +156): the smallest change of line rate.
 *   level 24  TEST 5 (v7). Test 3's bytes (92 more rows, stock line period) plus the size row's inner height in three more
 *             blocks of the TV-system slot: the ROM size row, the runtime entry and the runtime read-out row the
 *             firmware derives from it. Two clips showed the valid picture ending at the stock last sensor row
 *             (M3-F046); this tests whether the size row is what sets that row.
 *   level 25  TEST 6 (v8). Test 3 with the first sensor row moved up by the whole 92 rows (row 281, not 327). Tests whether
 *             the valid picture ends at a fixed sensor row (M3-F048): if so, this frame is whole.
 *   level 26  TEST 7 (v9). Test 3 with the line-pair count of the timing pair raised by twice as much (1810; the period
 *             shortens to 815 / 781 to keep the blank). Whole frame if a stale stock count is added to ours.
 *   level 27  TEST 8 (v9). Test 3 with the sensor's row-count register raised by twice as much (3596 rows from row 327).
 *             Whole frame if a second sensor row count stays stock (M3-F049).
 *   level 28  TEST 9 (v10). Test 3 plus the front end's own register lists for the 4K full-frame drives (M3-F051): every
 *             line count + 92 in the receiver, link, image, output-format and transfer generators of both channels,
 *             the two frame totals derived from them, and the transfer generator's cycle. No earlier test wrote them.
 *   level 29  TEST 10 (v10). Test 9 plus the front end's drive table: its twelve height words + 92.
 *   level 30  TEST 11 (v11). Test 9 with the line period of the timing pair and of the front end's transfer generator
 *             shortened so that the taller frame ends when the stock one does (814 instead of 836 on the 59.94
 *             system; on the 50 system test 9 already holds that value, 801, and the two tests are the same bytes).
 *             With test 9 the frame ran out of time 64 lines before its end (M3-F056).
 *   level 51  TEST 12 (v12). Test 11 plus the front end's three frame-memory port entries at 3529 lines instead of 3437
 *             (two write ports, one read port). With tests 9 and 11 the output stage stopped at line 3437, the
 *             line count of those ports, and the rest of the frame was never written (M3-F058).
 *   level 52  TEST 13 (v12). Test 9 plus the same three entries: the stock line period on the 59.94 system.
 *   level 53  TEST 14 (v13). Test 12 plus the twelve heights of the front end's drive table raised by 92 (the words
 *             test 10 changed). With tests 12 and 13 the picture stood still after one frame: the image generator
 *             missed its second start and the link generator stood at line 156 = 64 + 92 (M3-F060). The drive
 *             table was the one front-end table still at the stock height.
 *   level 54  TEST 15 (v13). Test 12 plus ten of those heights: the two inner-window heights stay stock.
 *   level 55  TEST 16 (v14). Test 12 with the sensor window at first row 329 and the sensor's block registers left at
 *             the 4K column's own values. Tests 12 to 15 stood still after one frame: the link and receiver
 *             generators were restarted while the sensor's frame was still arriving (M3-F065). Every test since
 *             test 3 had 327 sensor rows between the scan start and the window; stock has 45, this test 1.
 *   level 56  TEST 17 (v14). Test 12 with first row 281 and the block registers the stock rule gives for it
 *             (2 / 19 / 25): 117 rows before the window, and the window ends at the stock last row.
 *   level 57  TEST 18. The receiver V-total bias (code at 0x63b65f48, block vtotal_bias): +320 lines. Confirmation step.
 *   level 58  TEST 19 (10-bit). The image stage's output format in both pipes (dfe_img0 / dfe_img1) from 8 to 10 bit:
 *             clamp 0xfc0a1e68 0xff -> 0x3ff and the two depth fields 0xfc0a1eac / 0xfc0a1eb4 8 -> 10 (and the same in
 *             the 0xfc0a2xxx bank). Six bytes, nothing else; open-gate blocks stay stock.
 *   level 59  TEST 20 (10-bit). Test 19 plus AVC profile row 4 (0x63e341e4, the 4K row the encoder selects, seen live
 *             in both stock encscan runs): profile 100 -> 122 (High 4:2:2), chroma 1 -> 2, depth 0 -> 1 (10 bit).
 *             Nine bytes. Crashed the camera while recording (2026-11-28): 4:2:2 asked of a 4:2:0 ISP output?
 *   level 60  TEST 21 (10-bit, 4:2:0). Test 19 plus row 4 as High 10 (profile 110), chroma 4:2:0, depth 10 bit: only the
 *             depth changes, the chroma matches what the ISP sends. Eight bytes.
 *   level 61  TEST 22. Test 20's row-4 bytes alone (High 4:2:2, 4:2:2, 10 bit), the image stage stock: does the
 *             crash of test 20 come from the encoder row by itself? Three bytes. (Both 21 and 22 crashed in libmpr.)
 *   level 62  TEST 23 (10-bit control). Kit 3's avc10 for 4K 23.976p 100M: AVC row 4 +0x25..+0x2a 64 33 01 00 05 07 ->
 *             6e 33 01 01 04 06 and create_ch row 0x63e38a94 00 01 01 03 05 07 -> 01 01 01 03 04 06. Seven bytes. Kit 3's
 *             avc10 recorded real 10-bit coding (C0135, tb1_clip CODED 10-BIT).
 *   level 63  TEST 24 (gate 4). Test 23 plus test 19's six image-stage cells (img output 8 -> 10 bit). Thirteen bytes.
 *             Compare with test 23 on a smooth gradient: does the 10-bit file carry more than 8 bits of picture?
 *             Tests 9 to 24 also set the no-restart bit (level 41) and the status-print bits (level 43) themselves.
 *   level 64  VHEIGHT ON. Raises rt_t14 e25's height 2160 -> 2560 and V 3300 -> 3620; level 65 restores both.
 *   levels 66/67 VE19 ON/OFF. Changes only rt_t14 e19's V 3300 <-> 3620, with stock-state interlocks.
 *   levels 68/69 VE22 ON/OFF. Changes only rt_t14 e22's V 3300 <-> 3620, with stock-state interlocks.
 *   levels 74/76 VE19 W27 ON/OFF. Changes only e19 w27 1154 <-> 1362.
 *   levels 75/77 VE19 TALL ON/OFF. Changes e19 w3/w20/w27 3300/1124/1154 <-> 3911/1332/1362.
 *   level 31  PUT BACK. Writes the 4.04 bytes back wherever a test changed them, and clears the switch bits below.
 *   level 41  NO RESTART (v4). Sets bit 0x40 of the firmware's own switch byte for its output-sync refresh loop: the loop
 *             keeps retrying but never forces the restart. One byte.
 *   level 42  NO CHECK (v4). Sets bit 0x02 of the same byte: the refresh loop does nothing at all. One byte.
 *             With tests 2 to 4 of v3 the picture came up, then the loop retried ten times and forced a restart
 *             (M3-F042). These two steps show how often it retries (the dump reads its counters) and whether the
 *             picture is good without it.
 *   level 43  FRONT-END LOG (v10). Sets four bits of one flag byte: the firmware's own status print for its front end
 *             (FUN_637a35bc) then writes the generators' cycles, counters and states to the camera's log each time the
 *             sensor's drive mode changes. The dump copies that log (below). One byte; put back clears it.
 *
 * v10, dump: the camera core's own log lines. av-cam's print function sends each line to the kernel's log module, which
 * keeps them in RAM (log buffer at 0x03085000, laid out from /setting/ulogio.bin): subsystem 3, area 1 = the latest
 * 8 KB, area 3 = the first 40 KB since the camera started. Both are copied as text if their headers are where the
 * layout says (M3-F054). v11: the header check of v10 required a word that changes while the camera runs and so
 * copied nothing (M3-F056); it now checks the marker, the start pointer and the size. The copy of the kernel's
 * application log (alog) is gone: it was 14 bytes on every camera, and the library has to fit one upload packet.
 *
 * Memory: av-cam.bin runs from RAM at physical = link address - 0x60000000 (kernel command line: klog at 0x035A5000,
 * size 0x20000; av-cam's LIRO image follows at 0x035C6000; the reservation 0x02E68000 + 0x1A5E000 ends where av-cam's
 * data ends). It is read and written with pread/pwrite on /dev/mem, the method the original A7S kits used on the
 * same platform family (A7s Claude a7s_poke). Confirmed on a camera by the first kit-2 run (M3-F038): the LIRO header
 * is at 0x035C6000 and liro's own parameter adr is 0x635C6000. Before anything else the LIRO header and two code ranges
 * must equal the 4.04 file, or nothing is written. If only the header matches, the dump still reads the tables.
 * v2: the first 64 KB of the image change while the camera runs. They are reported page by page and no longer required
 * (v1 required them and refused on every camera).
 *
 * A write level writes only bytes of its blocks (the register list, the two records, the front end's lists and drive
 * table, and the small timing and size blocks in the slot of the camera's TV system), only where the
 * 4.04 values and the target differ, only if every byte of every block holds the 4.04 byte or the target byte. Each
 * run of bytes is read back; on any mismatch every byte written is put back. A restart undoes everything: av-cam is
 * loaded again from the warm-boot image (seen after the forced restart of the second run, and after a battery pull).
 * The power switch alone does not reset RAM on this platform family.
 *
 * It writes ONE file: /tmp_network/m3og_result.txt (a RAM tmpfs in service mode), or if that cannot be created,
 * /tmp/jiritsu/m3og_result.txt. If either already exists it does nothing at all. No other file is written, no ioctl,
 * no mmap, no process, no library call (the library has no imports).
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int s32;
typedef unsigned long long u64;

#ifndef LEVEL
#define LEVEL 1
#endif
#if LEVEL != 1 && LEVEL != 11 && !(LEVEL >= 21 && LEVEL <= 30) && LEVEL != 31 && !(LEVEL >= 41 && LEVEL <= 49) && !(LEVEL >= 51 && LEVEL <= 63) && !(LEVEL >= 64 && LEVEL <= 69) && !(LEVEL >= 70 && LEVEL <= 90)
#error "LEVEL must be 1, 11, 21 to 30, 31, 41 to 49, 51 to 63, 64 to 69, 70 to 90"
#endif
#define READ_ONLY_RANGE_LEVEL (LEVEL >= 78 && LEVEL <= 85)
#define READ_ONLY_LEVEL (LEVEL == 1 || READ_ONLY_RANGE_LEVEL)
#define GUARD_ONLY (LEVEL == 41 || LEVEL == 42 || LEVEL == 43)
/* Wave 39 stage 2: 44 sets the VTOTAL bias halfword, 45 puts it back to zero. Neither touches a
 * design block, so `putback` does not undo them. Level 45 is the ONLY reliable undo: a restart does
 * not clear the write. The camera warm-boots by resuming a saved RAM image, and the write was read
 * back as 320 on two later boots, one after a 10-second battery pull (Wave 47). */
#define VTBIAS_ONLY (LEVEL == 44 || LEVEL == 45)
/* Wave 48 stage 1: 46 raises the live drive row's VTOTAL, 47 puts the stock value back. Neither
 * touches a design block, so `putback` does not undo them, and a restart does not either (Wave
 * 47: this camera warm-boots by resuming a saved RAM image). Level 47 is the only undo. */
#define VROW_ONLY (LEVEL == 46 || LEVEL == 47)
/* Wave 50: 48 raises rt_t14's V for the live drive, 49 puts it back. Level 49 is the only undo. */
#define VROW14_ONLY (LEVEL == 48 || LEVEL == 49)
/* Wave 54: 64 raises the 4K entry's HEIGHT (and V with it), 65 puts both back. 64/65 rather than
 * 50/51 because 51 to 63 are already test12 to test24. Level 65 is the only undo. */
#define VHEIGHT_ONLY (LEVEL == 64 || LEVEL == 65)
/* Wave 56 experiment: isolate the rt_t14 V word in one of the two same-timing sibling entries. */
#define T14_SINGLE_ONLY (LEVEL >= 66 && LEVEL <= 69)
/* e19 liveness probes: H only (70/71), then height plus its matching frame budget (72/73). */
#define E19_PROBE_ONLY (LEVEL >= 70 && LEVEL <= 73)
/* e19 readout isolation (74/76) and the combined tall window (75/77). */
#define E19_TALL_PROBE_ONLY (LEVEL >= 74 && LEVEL <= 77)
/* Stage C: 86 installs the RAM-only selector logger and 87 restores its vtable pointer. */
#define HOOK_ONLY (LEVEL == 86 || LEVEL == 87)
/* Wave 66-68: guarded driver-mode override ON/control, ON/probe and OFF. */
#define MODEOV_ONLY (LEVEL >= 88 && LEVEL <= 90)
#ifndef VTBIAS_VALUE
#define VTBIAS_VALUE 320u      /* test18's +320, so the two experiments are comparable */
#endif
/* v10: tests 9 to 17 also set the no-restart bit and the status-print bits themselves (one session instead of three) */
#define TEST_SETS_FLAGS (LEVEL == 28 || LEVEL == 29 || LEVEL == 30 || (LEVEL >= 51 && LEVEL <= 63))
/* the test a level writes: test1 = 0, test2..test11 = 1..10 (levels 21..30), test12..test24 = 11..23 (levels 51..63) */
#if LEVEL == 11
#define TEST_IDX 0
#elif LEVEL >= 21 && LEVEL <= 30
#define TEST_IDX (LEVEL - 20)
#elif LEVEL >= 51 && LEVEL <= 63
#define TEST_IDX (LEVEL - 40)
#endif
#define WRITES (!READ_ONLY_LEVEL)
#if MODEOV_ONLY && !WRITES
#error "modeov levels must be built as writing levels"
#endif
#if READ_ONLY_RANGE_LEVEL && WRITES
#error "the added coverage levels must fail closed with WRITES disabled"
#endif

struct ident { const char *name; u32 va; u32 len; u8 sha[32]; };
/* poff[n]: where in PATCHES the bytes of test n+1 that differ from stock start; npatch[n] triplets {offset low,
 * offset high, value} (v11: offsets into one table instead of a pointer each, to keep the library in one packet) */
struct block { const char *name; u32 va; u32 len; const u8 *stock; u16 poff[24]; u8 npatch[24]; };
struct range { const char *name; u32 va; u32 len; };
#include "m3og_design.h"

#if T14_SINGLE_ONLY
#define VERSION "m3og_v15"
#elif E19_PROBE_ONLY
#define VERSION "m3og_v16"
#elif E19_TALL_PROBE_ONLY
#define VERSION "m3og_v17"
#elif HOOK_ONLY
#define VERSION "m3og_v19"
#elif MODEOV_ONLY
#define VERSION "m3og_v20"
#else
#define VERSION "m3og_v14"
#endif
#define KLOG_PHYS 0x035A5000u
#define KLOG_LEN 0x20000u
#define RESULT_CAP (900u * 1024u)        /* /tmp_network is a 1024 KB tmpfs: the log copies stop here */
#define FILE_CAP (64 * 1024)

/* ------------------------------------------------------------------ system calls (ARM EABI, ARM state) */

#define NR_read 3
#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_getpid 20
#define NR_fsync 118
#define NR_pread64 180
#define NR_pwrite64 181
#define NR_geteuid32 201
#define NR_getdents64 217
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 0x40
#define O_EXCL 0x80
#define O_DIRECTORY 0x4000
#define EEXIST 17

static long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    register long r7 __asm__("r7") = n;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}
#define sc3(n, a, b, c) sc6((n), (long)(a), (long)(b), (long)(c), 0, 0, 0)

static int sys_open(const char *p, int flags, int mode) { return (int)sc3(NR_open, p, flags, mode); }
static long sys_read(int fd, void *b, u32 n) { return sc3(NR_read, fd, b, n); }
static long sys_write(int fd, const void *b, u32 n) { return sc3(NR_write, fd, b, n); }
static void sys_close(int fd) { sc3(NR_close, fd, 0, 0); }
/* EABI: the 64-bit offset goes in an even register pair (r4, r5); r3 is padding */
static long sys_pread(int fd, void *b, u32 n, u32 off) { return sc6(NR_pread64, fd, (long)b, n, 0, (long)off, 0); }
#if WRITES                                   /* the read-only dump build has no write call at all */
static long sys_pwrite(int fd, const void *b, u32 n, u32 off) { return sc6(NR_pwrite64, fd, (long)b, n, 0, (long)off, 0); }
#endif

/* ------------------------------------------------------------------ small library */

__attribute__((visibility("hidden"))) void *memcpy(void *d, const void *s, unsigned n)
{
    u8 *o = d;
    const u8 *i = s;
    while (n--) *o++ = *i++;
    return d;
}
__attribute__((visibility("hidden"))) void *memset(void *d, int v, unsigned n)
{
    u8 *o = d;
    while (n--) *o++ = (u8)v;
    return d;
}
static u32 slen(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static int same(const u8 *a, const u8 *b, u32 n) { for (u32 i = 0; i < n; i++) if (a[i] != b[i]) return 0; return 1; }

/* ------------------------------------------------------------------ the result file */

static int out_fd = -1;
static u32 out_total;
static char obuf[8192];
static u32 olen;

static void flush(void)
{
    u32 off = 0;
    while (off < olen) {
        long r = sys_write(out_fd, obuf + off, olen - off);
        if (r <= 0) break;
        off += (u32)r;
    }
    out_total += olen;
    olen = 0;
}
static void put(const char *s, u32 n)
{
    while (n) {
        u32 room = sizeof obuf - olen, k = n < room ? n : room;
        memcpy(obuf + olen, s, k);
        olen += k; s += k; n -= k;
        if (olen == sizeof obuf) flush();
    }
}
static void ps(const char *s) { put(s, slen(s)); }
static const char HEX[] = "0123456789abcdef";
static void phex(u32 v, int digits)
{
    char b[10];
    b[0] = '0'; b[1] = 'x';
    for (int i = 0; i < digits; i++) b[2 + i] = HEX[(v >> (4 * (digits - 1 - i))) & 15];
    put(b, 2 + digits);
}
static void px(u32 v) { phex(v, 8); }
static void __attribute__((unused)) pdec(u32 v)
{
    char b[10];
    int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) put(&b[--n], 1);
}
static void pbytes(const u8 *b, u32 n)
{
    char t[2];
    for (u32 i = 0; i < n; i++) { t[0] = HEX[b[i] >> 4]; t[1] = HEX[b[i] & 15]; put(t, 2); }
}
static void nl(void) { put("\n", 1); }

/* ------------------------------------------------------------------ SHA-256 */

static const u32 K256[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
    0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
struct sha { u32 h[8]; u8 buf[64]; u32 n; u32 total; };
#define ROR(x, r) (((x) >> (r)) | ((x) << (32 - (r))))
static void sha_block(struct sha *s, const u8 *p)
{
    u32 w[64], a, b, c, d, e, f, g, h;
    for (int i = 0; i < 16; i++) w[i] = (u32)p[4 * i] << 24 | (u32)p[4 * i + 1] << 16 | (u32)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        u32 s0 = ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3);
        u32 s1 = ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3]; e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (int i = 0; i < 64; i++) {
        u32 t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i];
        u32 t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d; s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}
static void sha_init(struct sha *s)
{
    static const u32 iv[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    for (int i = 0; i < 8; i++) s->h[i] = iv[i];
    s->n = 0; s->total = 0;
}
static void sha_add(struct sha *s, const u8 *p, u32 n)
{
    s->total += n;
    while (n) {
        u32 k = 64 - s->n;
        if (k > n) k = n;
        memcpy(s->buf + s->n, p, k);
        s->n += k; p += k; n -= k;
        if (s->n == 64) { sha_block(s, s->buf); s->n = 0; }
    }
}
static void sha_end(struct sha *s, u8 out[32])
{
    u32 bits = s->total << 3, hi = s->total >> 29;
    u8 pad = 0x80, z = 0;
    sha_add(s, &pad, 1);
    while (s->n != 56) sha_add(s, &z, 1);
    u8 len[8] = {(u8)(hi >> 24), (u8)(hi >> 16), (u8)(hi >> 8), (u8)hi, (u8)(bits >> 24), (u8)(bits >> 16), (u8)(bits >> 8), (u8)bits};
    sha_add(s, len, 8);
    for (int i = 0; i < 8; i++) { out[4 * i] = (u8)(s->h[i] >> 24); out[4 * i + 1] = (u8)(s->h[i] >> 16); out[4 * i + 2] = (u8)(s->h[i] >> 8); out[4 * i + 3] = (u8)s->h[i]; }
}

/* ------------------------------------------------------------------ reading files (dump) */

static u8 fbuf[FILE_CAP];

static void dump_file(const char *path)
{
    ps("== file "); ps(path); nl();
    int fd = sys_open(path, O_RDONLY, 0);
    if (fd < 0) { ps("!! open failed "); px((u32)fd); ps("\n== end 0 bytes\n"); return; }
    u32 got = 0;
    for (;;) {
        if (got == FILE_CAP) break;
        long r = sys_read(fd, fbuf + got, FILE_CAP - got);
        if (r <= 0) break;
        got += (u32)r;
    }
    sys_close(fd);
    /* /proc/cpuinfo on ARM can carry a "Serial" line: it is not copied */
    u32 i = 0;
    while (i < got) {
        u32 j = i;
        while (j < got && fbuf[j] != '\n') j++;
        if (j - i >= 6 && fbuf[i] == 'S' && fbuf[i + 1] == 'e' && fbuf[i + 2] == 'r' && fbuf[i + 3] == 'i' && fbuf[i + 4] == 'a' && fbuf[i + 5] == 'l')
            ps("Serial\t\t: (not copied by m3og)");
        else
            put((const char *)fbuf + i, j - i);
        if (j < got) nl();
        i = j + 1;
    }
    if (got && fbuf[got - 1] != '\n') nl();
    ps("== end "); px(got); ps(" bytes"); if (got == FILE_CAP) ps(" (cut at the cap)"); nl();
}

#if LEVEL == 1
struct dirent64 { u64 ino; u64 off; u16 reclen; u8 type; char name[1]; };

/* list a directory; with read_each, also copy each regular entry (small /sys parameter files) */
static void dump_dir(const char *path, int read_each)
{
    static u8 dbuf[4096];
    static char p2[160];
    ps("== dir "); ps(path); nl();
    int fd = sys_open(path, O_RDONLY | O_DIRECTORY, 0);
    if (fd < 0) { ps("!! open failed "); px((u32)fd); ps("\n== end\n"); return; }
    u32 count = 0;
    for (;;) {
        long n = sc3(NR_getdents64, fd, dbuf, sizeof dbuf);
        if (n <= 0) break;
        for (long o = 0; o < n;) {
            struct dirent64 *d = (struct dirent64 *)(dbuf + o);
            if (d->reclen == 0) break;
            o += d->reclen;
            if (d->name[0] == '.' && (d->name[1] == 0 || (d->name[1] == '.' && d->name[2] == 0))) continue;
            ps(d->name); ps(" type "); phex(d->type, 2); nl();
            if (++count > 256) break;
            if (read_each && d->type == 8) {
                u32 a = slen(path), b = slen(d->name);
                if (a + 1 + b + 1 < sizeof p2) {
                    memcpy(p2, path, a); p2[a] = '/'; memcpy(p2 + a + 1, d->name, b); p2[a + 1 + b] = 0;
                    int f = sys_open(p2, O_RDONLY, 0);
                    if (f >= 0) {
                        long r = sys_read(f, fbuf, 256);
                        sys_close(f);
                        ps("  = ");
                        if (r > 0) {
                            for (long k = 0; k < r; k++) if (fbuf[k] == '\n') fbuf[k] = ' ';
                            put((const char *)fbuf, (u32)r);
                        }
                        nl();
                    }
                }
            }
        }
        if (count > 256) break;
    }
    sys_close(fd);
    ps("== end\n");
}
#endif

/* ------------------------------------------------------------------ memory */

static int mem_fd = -1;
static int mem_rd(u32 phys, u8 *b, u32 n) { return sys_pread(mem_fd, b, n, phys) == (long)n; }
#if WRITES
static int mem_wr(u32 phys, const u8 *b, u32 n) { return sys_pwrite(mem_fd, b, n, phys) == (long)n; }
#endif

static u8 page[4096];

/* v2: the first 64 KB of the image hold data that changes while the camera runs (first kit-2 run, M3-F038): they are
 * hashed page by page and reported, never required. Up to four pages that differ are remembered for the dump. */
static u32 live_pages[4];
static int n_live;

static void image_pages(void)
{
    for (u32 k = 0; k < N_PAGES; k++) {
        struct sha s;
        u8 d[32];
        u32 va = PAGES_VA + 0x1000 * k;
        ps("page va "); px(va);
        if (!mem_rd(va - PHYS_DELTA, page, sizeof page)) { ps("  read failed (not required)\n"); continue; }
        sha_init(&s); sha_add(&s, page, sizeof page); sha_end(&s, d);
        ps(" sha256 "); pbytes(d, 32);
        if (same(d, PAGE_SHA[k], 32)) ps("  matches 4.04\n");
        else {
            ps("  differs from 4.04 (live data, not required)\n");
            if (n_live < 4) live_pages[n_live++] = va;
        }
    }
}

/* *loc: the LIRO header is where the kit expects it (av-cam's location is confirmed). Return: the location and every
 * required code range match the 4.04 file (writes are allowed only then). */
static int identity(int *loc)
{
    int ok = 1;
    u8 hdr[16];
    *loc = 0;
    ps("== identity\n");
    if (!mem_rd(AVCAM_PHYS, hdr, 16)) {
        ps("!! /dev/mem read at "); px(AVCAM_PHYS); ps(" failed\n");
        return 0;
    }
    ps("lirohdr phys "); px(AVCAM_PHYS); ps(" bytes "); pbytes(hdr, 16);
    if (same(hdr, LIROHDR, 16)) ps("  SAME as the 4.04 file\n"); else { ps("  DIFFERS from the 4.04 file\n"); ok = 0; }
    if (!ok) return 0;
    *loc = 1;
    for (int i = 0; i < N_IDENT; i++) {
        struct sha s;
        u8 d[32];
        sha_init(&s);
        int rd_ok = 1;
        for (u32 o = 0; o < IDENT[i].len; o += sizeof page) {
            u32 k = IDENT[i].len - o < sizeof page ? IDENT[i].len - o : sizeof page;
            if (!mem_rd(IDENT[i].va - PHYS_DELTA + o, page, k)) { rd_ok = 0; break; }
            sha_add(&s, page, k);
        }
        sha_end(&s, d);
        ps("range "); ps(IDENT[i].name); ps(" va "); px(IDENT[i].va); ps(" len "); px(IDENT[i].len);
        if (!rd_ok) { ps("  READ FAILED\n"); ok = 0; continue; }
        ps(" sha256 "); pbytes(d, 32);
        if (same(d, IDENT[i].sha, 32)) ps("  SAME as the 4.04 file\n"); else { ps("  DIFFERS from the 4.04 file\n"); ok = 0; }
    }
    image_pages();
    return ok;
}

/* v3: six blocks. Three are the same in every camera (register list, two front-end records); three hold the
 * camera-core timing pair of the 4K full-frame drive and sit in the slot of the camera's TV system (59.94: slot 28,
 * 50: slot 27). Until the system is known only the first three are read and nothing can be written. */
#define N_BLOCKS (N_COMMON + N_SYSBLK)
#if !READ_ONLY_RANGE_LEVEL
static const struct block *B[N_BLOCKS];
static int n_blk;
static int tv_sys = -1;
/* v10: the blocks' bytes sit one after another in a row of POOL_STEP bytes: one row for what the camera holds now and
 * one per test for its full bytes (built from stock + patch when a block is taken). */
static u32 boff[N_BLOCKS];
static u32 pool_used;
static u8 cur_pool[POOL_STEP];
static u8 tgt_pool[N_STEPS][POOL_STEP];
#define CUR(i) (cur_pool + boff[i])
#define TGT(n, i) (tgt_pool[n] + boff[i])
static u32 eq[N_BLOCKS];                /* bit 0: every byte is the stock byte; bit n: every byte is test n's byte */
#if N_STEPS != 24
#error "the state names below are for twenty-four tests (eq[] has one bit for stock and one per test: thirty-two)"
#endif
enum { ST_STOCK, ST_T1, ST_MIXED = ST_T1 + N_STEPS, ST_OTHER, ST_UNREAD };
static const char *const STATE_NAME[] = {"STOCK", "TEST1", "TEST2", "TEST3", "TEST4", "TEST5", "TEST6", "TEST7", "TEST8", "TEST9", "TEST10", "TEST11", "TEST12", "TEST13", "TEST14", "TEST15", "TEST16", "TEST17", "TEST18", "TEST19", "TEST20", "TEST21", "TEST22", "TEST23", "TEST24",
                                         "MIXED", "OTHER", "NOT READ"};

static void take_block(int i, const struct block *b)
{
    B[i] = b;
    boff[i] = pool_used;
    pool_used += b->len;                 /* the design's POOL_STEP is the sum of one system's block lengths */
    for (int n = 0; n < N_STEPS; n++) {
        memcpy(TGT(n, i), b->stock, b->len);
        for (u32 k = 0; k < b->npatch[n]; k++) {
            const u8 *p = PATCHES + b->poff[n] + 3 * k;
            TGT(n, i)[p[0] | (u32)p[1] << 8] = p[2];
        }
    }
}

/* The runtime drive table has a real row (HMAX 525) in the slot of the active TV system and a placeholder (1) in the
 * other one. */
static void pick_system(void)
{
    u8 a[4], b[4];
    for (int i = 0; i < N_COMMON; i++) take_block(i, &BLK_COMMON[i]);
    n_blk = N_COMMON;
    ps("== tv system\n");
    if (!mem_rd(T14_VA + 28 * T14_STRIDE + T14_HMAX_OFF - PHYS_DELTA, a, 4) ||
        !mem_rd(T14_VA + 27 * T14_STRIDE + T14_HMAX_OFF - PHYS_DELTA, b, 4)) { ps("tv system  READ FAILED\n"); return; }
    u32 h28 = a[0] | a[1] << 8 | a[2] << 16 | (u32)a[3] << 24, h27 = b[0] | b[1] << 8 | b[2] << 16 | (u32)b[3] << 24;
    ps("slot 28 hmax "); px(h28); ps(" slot 27 hmax "); px(h27);
    if (h28 == HMAX_4K && h27 == 1) tv_sys = 0;
    else if (h27 == HMAX_4K && h28 == 1) tv_sys = 1;
    if (tv_sys < 0) { ps("  tv system NOT RECOGNISED\n"); return; }
    ps(tv_sys == 0 ? "  tv system 59.94 (slot 28)\n" : "  tv system 50 (slot 27)\n");
    for (int i = 0; i < N_SYSBLK; i++) take_block(N_COMMON + i, &BLK_SYS[tv_sys][i]);
    n_blk = N_BLOCKS;
}

/* state of one block from its current bytes */
static int block_state(int i)
{
    const struct block *b = B[i];
    u32 ds = 0, d[N_STEPS], other = 0;
    for (int n = 0; n < N_STEPS; n++) d[n] = 0;
    for (u32 k = 0; k < b->len; k++) {
        u8 c = CUR(i)[k];
        int known = c == b->stock[k];
        if (!known) ds++;
        for (int n = 0; n < N_STEPS; n++) {
            if (c != TGT(n, i)[k]) d[n]++; else known = 1;
        }
        if (!known) other++;
    }
    int st = ST_MIXED;
    eq[i] = ds == 0;
    for (int n = N_STEPS - 1; n >= 0; n--) if (d[n] == 0) { eq[i] |= 2u << n; st = ST_T1 + n; }
    if (ds == 0) st = ST_STOCK;
    else if (st == ST_MIXED && other) st = ST_OTHER;
    ps("block "); ps(b->name); ps(" va "); px(b->va); ps(" len "); phex(b->len, 4);
    ps(" differs from stock "); phex(ds, 4);
    for (int n = 0; n < N_STEPS; n++) { ps(" from test"); pdec((u32)n + 1); ps(" "); phex(d[n], 4); }
    ps("  "); ps(STATE_NAME[st]); nl();
    if (other) {
        u32 shown = 0;
        for (u32 k = 0; k < b->len && shown < 16; k++) {
            u8 c = CUR(i)[k];
            int known = c == b->stock[k];
            for (int n = 0; n < N_STEPS; n++) known = known || c == TGT(n, i)[k];
            if (!known) {
                ps("  other at "); px(b->va + k); ps(" now "); phex(c, 2); ps(" stock "); phex(b->stock[k], 2); nl();
                shown++;
            }
        }
    }
    return st;
}

static int read_blocks(int st[N_BLOCKS])
{
    int ok = 1;
    ps("== blocks\n");
    for (int i = 0; i < N_BLOCKS; i++) { st[i] = ST_UNREAD; eq[i] = 0; }
    for (int i = 0; i < n_blk; i++) {
        if (!mem_rd(B[i]->va - PHYS_DELTA, CUR(i), B[i]->len)) {
            ps("block "); ps(B[i]->name); ps("  READ FAILED\n");
            ok = 0; continue;
        }
        st[i] = block_state(i);
    }
    return ok;
}

static void verdict(int idok, const int st[N_BLOCKS])
{
    ps("VERDICT ");
    if (!idok) { ps("NOT READY (av-cam is not where or what the 4.04 file says)\n"); return; }
    if (n_blk != N_BLOCKS) { ps("NOT READY (the TV system slot of the 4K drive was not recognised)\n"); return; }
    u32 all = (2u << N_STEPS) - 1;
    for (int i = 0; i < N_BLOCKS; i++) all &= st[i] == ST_UNREAD ? 0 : eq[i];
    if (all & 1) { ps("READY (stock)\n"); return; }
#ifdef TEST_IDX
    /* two tests can be the same bytes on one TV system (9 and 11 on the 50 system): a test level names its own */
    if (all & (2u << TEST_IDX)) { ps("READY (test "); pdec((u32)TEST_IDX + 1); ps(" applied)\n"); return; }
#endif
    for (int n = 0; n < N_STEPS; n++)
        if (all & (2u << n)) { ps("READY (test "); pdec((u32)n + 1); ps(" applied)\n"); return; }
    ps("NOT READY (the design's bytes are partly applied or changed by something else)\n");
}

/* v4: the firmware's own switches for its output-sync refresh loop. FUN_63935730 reads this byte every frame:
 * bit 0x02 = the loop does nothing; bit 0x40 = the loop never forces the restart. */
static void guard_show(void)
{
    u8 g;
    ps("GUARD ");
    if (!mem_rd(GUARD_VA - PHYS_DELTA, &g, 1)) { ps("NOT READ\n"); return; }
    ps("flag byte "); phex(g, 2);
    ps((g & GUARD_OFF) ? "  refresh loop OFF" : (g & GUARD_NOFORCE) ? "  refresh loop on, NO FORCED RESTART" : "  refresh loop STOCK");
    nl();
    /* v10: the flag byte of the firmware's front-end status print */
    ps("DFELOG ");
    if (!mem_rd(DFELOG_VA - PHYS_DELTA, &g, 1)) { ps("NOT READ\n"); return; }
    ps("flag byte "); phex(g, 2);
    ps((g & DFELOG_BITS) == DFELOG_BITS ? "  front-end status print ON" : (g & DFELOG_BITS) ? "  front-end status print PARTLY ON" : "  front-end status print off");
    nl();
}
#endif

#if LEVEL == 31 || GUARD_ONLY || TEST_SETS_FLAGS
/* sets and clears bits of one flag byte, leaving its other bits alone. Returns 1 if a byte was written and read
 * back, 0 if nothing had to change, 0xffffffff on a failure (the old byte is written back). */
static u32 flag_write(u32 va, u8 set, u8 clear)
{
    u8 g, w, back;
    if (!mem_rd(va - PHYS_DELTA, &g, 1)) return 0xffffffffu;
    w = (u8)((g | set) & (u8)~clear);
    if (w == g) return 0;
    if (!mem_wr(va - PHYS_DELTA, &w, 1) || !mem_rd(va - PHYS_DELTA, &back, 1) || back != w) {
        mem_wr(va - PHYS_DELTA, &g, 1);
        return 0xffffffffu;
    }
    return 1;
}
#endif

#if READ_ONLY_LEVEL
static void __attribute__((unused)) dump_range(const char *name, u32 va, u32 len)
{
    ps("== mem "); ps(name); ps(" va "); px(va); ps(" phys "); px(va - PHYS_DELTA); ps(" len "); px(len); nl();
    for (u32 o = 0; o < len; o += 32) {
        u32 k = len - o < 32 ? len - o : 32;
        u8 b[32];
        if (!mem_rd(va - PHYS_DELTA + o, b, k)) { ps("!! read failed\n"); break; }
        px(va + o); ps(" "); pbytes(b, k); nl();
    }
    ps("== end\n");
}

#if LEVEL == 78 || LEVEL == 79 || LEVEL == 80 || LEVEL == 81 || LEVEL == 83 || LEVEL == 84
static void dump_coverage_range(void)
{
#if LEVEL == 78
    dump_range("liro_tail_pre_a", 0x6481b300u, 0x22680u);
#elif LEVEL == 79
    dump_range("liro_shm", 0x64860000u, 0x4000u);
#elif LEVEL == 80
    dump_range("liro_code", 0x64864000u, 0x4000u);
#elif LEVEL == 81
    dump_range("liro_tail_post_a", 0x64868000u, 0x2f000u);
#elif LEVEL == 83
    dump_range("liro_tail_pre_b", 0x6483d980u, 0x22680u);
#else /* LEVEL == 84 */
    dump_range("liro_tail_post_b", 0x64897000u, 0x2effdu);
#endif
}
#endif

#if LEVEL == 85
static u32 context_le32(const u8 *p)
{
    return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}

static void dump_selector_context(void)
{
    enum { CONTEXT_LEN = 0xb0 };
    static const u32 offsets[5] = {0x10, 0x14, 0x18, 0x1c, 0x20};
    static const u32 strides[5] = {0x30, 0x78, 0x34, 0x12, 0x08};
    static const char *const names[5] = {"table_0x10", "rt_t14", "rt_t18_rt_t40", "table_0x1c", "table_0x20"};
    u8 data[CONTEXT_LEN];
    const u32 va = 0x641fec38u;

    if (!mem_rd(va - PHYS_DELTA, data, sizeof data)) {
        ps("== mem selector_context va "); px(va); ps(" phys "); px(va - PHYS_DELTA);
        ps(" len "); px(CONTEXT_LEN); ps("\n!! read failed\n== end\n");
        return;
    }
    ps("== mem selector_context va "); px(va); ps(" phys "); px(va - PHYS_DELTA);
    ps(" len "); px(CONTEXT_LEN); nl();
    for (u32 off = 0; off < CONTEXT_LEN; off += 32) {
        u32 n = CONTEXT_LEN - off < 32 ? CONTEXT_LEN - off : 32;
        px(va + off); ps(" "); pbytes(data + off, n); nl();
    }
    ps("== end\n== decoded selector context at "); px(va); nl();
    ps("context bound +0x04: "); px(context_le32(data + 0x04)); nl();
    for (u32 i = 0; i < 5; i++) {
        ps("context base +"); phex(offsets[i], 2); ps(" stride "); px(strides[i]);
        ps(" "); ps(names[i]); ps(": "); px(context_le32(data + offsets[i])); nl();
    }
    u32 t14 = context_le32(data + 0x14), t18 = context_le32(data + 0x18);
    ps("selector prediction +0x14 should hold 0x64200000, observed "); px(t14);
    ps(t14 == 0x64200000u ? " MATCH\n" : " MISMATCH\n");
    ps("selector prediction +0x18 should hold 0x641fece8, observed "); px(t18);
    ps(t18 == 0x641fece8u ? " MATCH\n" : " MISMATCH\n");
}
#endif
#endif /* READ_ONLY_LEVEL */

#if LEVEL == 1
static int hexd(u8 c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'); }

/* A log ring as text: printable bytes as they are, zero bytes dropped, anything else as '.' (a run of them as one
 * '.' when squeeze is set), MAC-address-like patterns (hh:hh:hh:hh:hh:hh) blanked. Stops when the result file would
 * pass RESULT_CAP, so the closing lines of the result always fit. */
static void dump_log(const char *name, u32 phys, u32 len, int squeeze)
{
    ps("== "); ps(name); ps(" phys "); px(phys); ps(" len "); px(len); nl();
    u32 col = 0;
    int dot = 0, cut = 0;
    for (u32 o = 0; o < len && !cut; o += sizeof page) {
        u32 n = len - o < sizeof page ? len - o : sizeof page;
        if (!mem_rd(phys + o, page, n)) { ps("\n!! read failed\n"); break; }
        for (u32 k = 0; k + 17 <= n; k++) {
            int mac = 1;
            for (u32 j = 0; j < 17 && mac; j++) mac = (j % 3 == 2) ? page[k + j] == ':' : hexd(page[k + j]);
            if (mac) for (u32 j = 0; j < 17; j++) if (j % 3 != 2) page[k + j] = 'x';
        }
        for (u32 k = 0; k < n; k++) {
            u8 c = page[k];
            if (c == '\n') { nl(); col = 0; dot = 0; continue; }
            if (c == 0) continue;
            int printable = c >= 0x20 && c < 0x7f;
            if (!printable && squeeze && dot) continue;
            dot = !printable;
            char t = printable ? (char)c : '.';
            put(&t, 1);
            if (++col >= 200) { nl(); col = 0; }
        }
        if (out_total + olen > RESULT_CAP) cut = 1;
    }
    ps(cut ? "\n== cut (result size limit)\n" : "\n== end\n");
}

static u32 le32(const u8 *p) { return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }

/* v10: one area of the camera core's log (see the top of this file). The log module's area header is 0x24 bytes
 * (osal_ulogio.ko, ulogio_lbm_init). v11: on a camera it reads "RBUF", the address of the area's data as av-cam sees
 * it (physical + PHYS_DELTA) at +4, and the data size at +8; the word at +12 counts down as lines arrive (run 13). The
 * area is copied as text only if those three are what the layout says. */
static void dump_camlog(const char *name, u32 phys, u32 size)
{
    u8 h[0x24];
    ps("camlog area "); ps(name); ps(" phys "); px(phys); ps(" size "); px(size);
    if (!mem_rd(phys, h, sizeof h)) { ps("  HEADER NOT READ\n"); return; }
    ps(" header "); pbytes(h, sizeof h);
    if (le32(h) != 0x46554252u || le32(h + 4) != phys + 0x24 + PHYS_DELTA || le32(h + 8) != size - 0x24) { ps("  NOT AS EXPECTED, not copied\n"); return; }
    ps("  as expected, written up to "); px(le32(h + 20) - le32(h + 4)); nl();
    dump_log(name, phys + 0x24, size - 0x24, 1);
}

static void dump_camlogs(void)
{
    u8 h[12];
    ps("== camlog\n");
    ps("camlog subsystem phys "); px(ULOG_SUB_PHYS);
    if (!mem_rd(ULOG_SUB_PHYS, h, sizeof h)) { ps("  NOT READ\n"); return; }
    ps(" header "); pbytes(h, sizeof h);
    ps(le32(h + 4) == 3 && le32(h + 8) == ULOG_SUB_TOTAL ? "  as expected\n" : "  NOT AS EXPECTED\n");
    dump_camlog("camlog_first", CAMLOG_FIRST_PHYS, CAMLOG_FIRST_SIZE);
    dump_camlog("camlog_last", CAMLOG_LAST_PHYS, CAMLOG_LAST_SIZE);
}

/* Wave 28: read-only scan for live/retained sfmc_enc_timing instances (vptr 0x646a8648) and validate via
 * 0x636b12e4 signature fields (+0x1f8/+0x200 both 0x50 or 0x20, +0x1f9/+0x1fa/+0x1fb, +0x39c/+0x3a0/+0x3a4,
 * +0x2b8 copy) before reporting +0x1f4 (fileformat). */
#define SFMC_TIMING_VPTR 0x646a8648u
#define SFMC_SINGLETON_VA 0x641ae8a4u
#define SFMC_TIMING_IN_COMP 0x1ce8u

static void inspect_timing_hit(u32 phys, int shown, int *sig_pass, int *sig_fail)
{
    static u8 obj[0x3b0];
    if (!mem_rd(phys, obj, sizeof obj)) {
        if (shown) { ps("hit phys "); px(phys); ps(" READ FAILED\n"); }
        (*sig_fail)++;
        return;
    }
    u32 vptr = le32(obj);
    u32 ff = le32(obj + 0x1f4);
    u8 b1f8 = obj[0x1f8], b1f9 = obj[0x1f9], b1fa = obj[0x1fa], b1fb = obj[0x1fb], b200 = obj[0x200];
    u32 w39c = le32(obj + 0x39c), w3a0 = le32(obj + 0x3a0);
    u8 b3a4 = obj[0x3a4];
    u32 w = (u32)obj[0x2b8 + 0x38] | ((u32)obj[0x2b8 + 0x39] << 8);
    u32 h = (u32)obj[0x2b8 + 0x3a] | ((u32)obj[0x2b8 + 0x3b] << 8);
    u32 fps = (u32)obj[0x2b8 + 0x4e] | ((u32)obj[0x2b8 + 0x4f] << 8);
    u8 codec = obj[0x2b8 + 0x42];
    u8 src48 = obj[0x2b8 + 0x48], src34 = obj[0x2b8 + 0x34];
    int sig_ok = (vptr == SFMC_TIMING_VPTR) && (b1f8 == 0x50u || b1f8 == 0x20u) && (b1f8 == b200);
    u8 exp_1f8 = (ff >= 6u && ff <= 8u) ? 0x50u : 0x20u;
    int xcheck = sig_ok && (ff <= 0xffu) && (b1f8 == exp_1f8) && (w39c == src48) && (w3a0 == src34);
    if (sig_ok) (*sig_pass)++; else (*sig_fail)++;
    if (!shown && !sig_ok) return;
    ps("hit phys "); px(phys);
    ps(" comp_phys "); px(phys - 0x6b0u);
    ps(" fileformat "); px(ff);
    ps(" f1f8 "); phex(b1f8, 2); ps(" f200 "); phex(b200, 2);
    ps(" f1f9 "); phex(b1f9, 2); ps(" f1fa "); phex(b1fa, 2); ps(" f1fb "); phex(b1fb, 2);
    ps(" w39c "); px(w39c); ps(" w3a0 "); px(w3a0); ps(" b3a4 "); phex(b3a4, 2);
    ps(" w "); pdec(w); ps(" h "); pdec(h); ps(" fps "); pdec(fps);
    ps(" codec "); phex(codec, 2); ps(" src48 "); phex(src48, 2); ps(" src34 "); phex(src34, 2);
    ps(" sig "); ps(sig_ok ? "PASS" : "FAIL");
    ps(" xcheck "); ps(xcheck ? "PASS" : "FAIL");
    nl();
}

static void scan_vptr_range(const char *tag, u32 start, u32 end_excl, int *hits, int *sig_pass, int *sig_fail, int *fail_shown)
{
    u32 rhits = 0, rerrs = 0;
    for (u32 addr = start; addr < end_excl; addr += FILE_CAP) {
        u32 n = end_excl - addr;
        if (n > FILE_CAP) n = FILE_CAP;
        if (!mem_rd(addr, fbuf, n)) {
            rerrs++;
            continue;
        }
        for (u32 off = 0; off + 4u <= n; off += 4u) {
            if (le32(fbuf + off) == SFMC_TIMING_VPTR) {
                int show = (*fail_shown < 8);
                int prev_fail = *sig_fail;
                (*hits)++;
                rhits++;
                inspect_timing_hit(addr + off, show, sig_pass, sig_fail);
                if (*sig_fail > prev_fail && show) (*fail_shown)++;
            }
        }
    }
    ps("scan "); ps(tag); ps(" "); px(start); ps(".."); px(end_excl);
    ps(" hits "); pdec(rhits); ps(" errs "); pdec(rerrs); nl();
}

static void dump_sfmc_enc_timing(void)
{
    u8 sbuf[28];
    ps("== sfmc_enc_timing\n");
    int hits = 0, sig_pass = 0, sig_fail = 0, fail_shown = 0;
    if (mem_rd(SFMC_SINGLETON_VA - PHYS_DELTA, sbuf, sizeof sbuf)) {
        ps("singleton va "); px(SFMC_SINGLETON_VA);
        for (int i = 0; i < 7; i++) { ps(" "); px(le32(sbuf + 4 * i)); }
        nl();
        for (int idx = 4; idx <= 6; idx++) {
            u32 p = le32(sbuf + 4 * idx);
            if (p != 0xffffffffu && p >= 0x10000u) {
                u32 pp = p >= PHYS_DELTA ? p - PHYS_DELTA : p;
                u32 tp = pp + SFMC_TIMING_IN_COMP;
                ps("singleton_slot "); pdec((u32)(idx - 4));
                ps(" ptr "); px(p); ps(" phys "); px(pp);
                ps(" timing_phys "); px(tp);
                nl();
                hits++;
                inspect_timing_hit(tp, 1, &sig_pass, &sig_fail);
            }
        }
    } else {
        ps("singleton va "); px(SFMC_SINGLETON_VA); ps(" READ FAILED\n");
    }
    /* Scan the observed DMM composite window first (~0.2s) so SET_FILE2 stays well under USB timeouts;
     * fall back to the remaining cached pools only if no validated instance was found. */
    scan_vptr_range("memrsv_dmm_11", 0x11000000u, 0x12000000u, &hits, &sig_pass, &sig_fail, &fail_shown);
    if (!sig_pass) {
        scan_vptr_range("memrsv_dmm_hi", 0x12000000u, 0x14000000u, &hits, &sig_pass, &sig_fail, &fail_shown);
        scan_vptr_range("memrsv_dmm_lo", 0x09915000u, 0x11000000u, &hits, &sig_pass, &sig_fail, &fail_shown);
        scan_vptr_range("avcam_bss",     0x04046000u, 0x048c6000u, &hits, &sig_pass, &sig_fail, &fail_shown);
        scan_vptr_range("liro_pre",      0x02e68000u, 0x035c6000u, &hits, &sig_pass, &sig_fail, &fail_shown);
    }
    ps("sfmc_enc_timing summary hits "); pdec((u32)hits);
    ps(" sig_pass "); pdec((u32)sig_pass);
    ps(" sig_fail "); pdec((u32)sig_fail); nl();
}
#endif

#if LEVEL == 82
#define SWEEP_CONFIG_MAGIC 0x53575030u
#define SWEEP_MAX_BYTES 0x00400000u
#define SWEEP_MAX_HITS 32768u
/* m3og.py pins this zeroed template, then patches only the three caller parameters.
 * A nonzero flags word is a write request and is refused before the first /dev/mem read. */
__attribute__((used, section(".rodata.sweep_config")))
static const volatile u32 SWEEP_CONFIG[5] = {SWEEP_CONFIG_MAGIC, 0, 0, 0, 0};
static u32 sweep_hits[SWEEP_MAX_HITS];

static void sweep_word(void)
{
    u32 magic = SWEEP_CONFIG[0], start = SWEEP_CONFIG[1], len = SWEEP_CONFIG[2];
    u32 needle = SWEEP_CONFIG[3], flags = SWEEP_CONFIG[4];
    u64 end64 = (u64)start + len;
    u32 hit_count = 0;
    int read_ok = 1;
    u32 failed_va = 0;

    ps("== sweep va "); px(start);
    ps(" phys "); px(start >= PHYS_DELTA ? start - PHYS_DELTA : 0);
    ps(" end_exclusive "); px(end64 <= 0xffffffffu ? (u32)end64 : 0xffffffffu);
    ps(" len "); px(len); ps(" needle "); px(needle); nl();

    if (WRITES) {
        ps("SWEEP NOT DONE: this level is compiled with WRITES enabled; refusing to scan\n");
        return;
    }
    if (magic != SWEEP_CONFIG_MAGIC) {
        ps("SWEEP NOT DONE: parameter marker is invalid; refusing to scan\n");
        return;
    }
    if (flags) {
        ps("SWEEP NOT DONE: a write was requested; this level is read-only\n");
        return;
    }
    if (start < PHYS_DELTA || !len || len > SWEEP_MAX_BYTES || (start & 3u) || (len & 3u) ||
        end64 > 0xffffffffu) {
        ps("SWEEP NOT DONE: require a 4-byte-aligned VA range, size 1..0x00400000, no address overflow, and VA >= PHYS_DELTA\n");
        return;
    }

    for (u32 off = 0; off < len;) {
        u32 n = len - off;
        if (n > FILE_CAP) n = FILE_CAP;
        if (!mem_rd(start - PHYS_DELTA + off, fbuf, n)) {
            failed_va = start + off;
            read_ok = 0;
            break;
        }
        for (u32 i = 0; i < n; i += 4) {
            u32 word = (u32)fbuf[i] | (u32)fbuf[i + 1] << 8 |
                       (u32)fbuf[i + 2] << 16 | (u32)fbuf[i + 3] << 24;
            if (word == needle) {
                if (hit_count < SWEEP_MAX_HITS) sweep_hits[hit_count] = start + off + i;
                hit_count++;
            }
        }
        off += n;
    }

    if (!read_ok) {
        ps("SWEEP INCOMPLETE: read failed at va "); px(failed_va);
        ps("; no address list emitted because the requested range was not fully read\n");
        return;
    }
    if (hit_count > SWEEP_MAX_HITS) {
        ps("SWEEP NOT DONE: "); pdec(hit_count);
        ps(" hits exceed the 32768-address report cap; no partial list emitted; split the range and retry\n");
        return;
    }
    for (u32 i = 0; i < hit_count; i++) {
        ps("hit "); px(sweep_hits[i]); nl();
    }
    ps("SWEEP COMPLETE: "); pdec(hit_count); ps(" hit(s)\n");
}
#endif

#if GUARD_ONLY
static void write_level(int idok, const int st[N_BLOCKS])
{
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }
#if LEVEL == 43
    u32 w = flag_write(DFELOG_VA, DFELOG_BITS, 0);
#else
    u32 w = flag_write(GUARD_VA, LEVEL == 41 ? GUARD_NOFORCE : GUARD_OFF, 0);
#endif
    if (w == 0xffffffffu) ps("NOT DONE: the switch byte could not be written; it was put back\n");
    else if (!w) ps("NOTHING TO DO: the switch bit is already set\n");
    else ps("DONE: 0x00000001 bytes written in 0x00000001 runs, each read back\n");
}
#elif MODEOV_ONLY
static u32 modeov_rd32(int *ok)
{
    u8 w[4];
    if (!mem_rd(MODEOV_VA - PHYS_DELTA, w, sizeof w)) {
        *ok = 0;
        return 0;
    }
    return (u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24;
}

static int modeov_wr32(u32 value)
{
    u8 w[4], back[4];
    w[0] = (u8)value;
    w[1] = (u8)(value >> 8);
    w[2] = (u8)(value >> 16);
    w[3] = (u8)(value >> 24);
    return mem_wr(MODEOV_VA - PHYS_DELTA, w, sizeof w) &&
           mem_rd(MODEOV_VA - PHYS_DELTA, back, sizeof back) && same(w, back, sizeof w);
}

static void modeov_show(const char *when)
{
    int ok = 1;
    u32 v = modeov_rd32(&ok);
    ps("modeov "); ps(when); ps(" VA "); phex(MODEOV_VA, 8);
    ps(" phys "); phex(MODEOV_VA - PHYS_DELTA, 8); ps(" u32 ");
    if (ok) phex(v, 8); else ps("READ FAILED");
    nl();
}

static void modeov_write_level(int idok)
{
    int ok = 1;
    u32 before, want;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }
    before = modeov_rd32(&ok);
    modeov_show("before");
    if (!ok) { ps("NOT DONE: MODEOV_VA could not be read; nothing was written\n"); return; }

#if LEVEL == 88
    want = MODEOV_CTRL;
    if (before != MODEOV_STOCK) {
        ps("NOT DONE: MODEOV_VA is not stock ("); phex(before, 8);
        ps("); run --modeov_off first if this is a prior modeov value; unknown values are not cleared\n");
        return;
    }
#elif LEVEL == 89
    want = MODEOV_PROBE;
    if (before != MODEOV_STOCK) {
        ps("NOT DONE: MODEOV_VA is not stock ("); phex(before, 8);
        ps("); run --modeov_off first if this is a prior modeov value; unknown values are not cleared\n");
        return;
    }
#else
    want = MODEOV_STOCK;
    if (before != MODEOV_CTRL && before != MODEOV_PROBE) {
        ps("NOT DONE: MODEOV_VA is not a known modeov value ("); phex(before, 8);
        ps("); modeov_off only undoes 0x4c or 0x13\n");
        return;
    }
#endif

    if (!modeov_wr32(want)) {
        int restored = modeov_wr32(before);
        ps("NOT DONE: MODEOV_VA write/read-back mismatch; original word put-back ");
        ps(restored ? "succeeded\n" : "FAILED\n");
        modeov_show("after put-back attempt");
        return;
    }
    modeov_show("after");
#if LEVEL == 88
    ps("NOTE: 0x4c is the remap-identity control. In 4K movie, cycle 4K 24p -> 4K 30p -> 4K 24p\n"
       "(stay in the 4K family; do NOT record in HD 120p while armed -- the override is not 4K-gated\n"
       "and would force the 4K drive code onto HD 120p), record a short clip in each, then dump. This\n"
       "proves the override hook takes effect (the dump will show which drive the forced 0x4c\n"
       "selected) without risking geometry. Undo with modeov_off.\n");
#elif LEVEL == 89
    ps("HARD PRECONDITION: MUST be shot in FULL-FRAME (APS-C/S35 OFF). In Super35 the remap collapses\n"
       "0x13 to 0x4c and the test is void. 0x13 is the 5012x2820 drive (2820<=3376, freeze-safe).\n"
       "Cycle 4K 24p -> 4K 30p -> 4K 24p full-frame (stay in the 4K family; do NOT record in HD 120p\n"
       "while armed), record each, dump. Output assertions downstream are untouched; this tests\n"
       "whether the override redirects the 4K movie drive and does not promise a taller file. Undo\n"
       "with modeov_off.\n");
#else
    ps("NOTE: MODEOV_VA restored to stock; this is the undo for modeov4c and modeov13.\n");
#endif
    ps("DONE: 0x00000004 bytes written in 0x00000001 run, read back\n");
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    (void)st;
    modeov_write_level(idok);
}
#elif T14_SINGLE_ONLY
/* Wave 56: isolate the timing word in one rt_t14 entry at a time.
 *
 * Wave 55 showed that e25 alone is not the active 4K timing source. Wave 51 changed e19, e22 and
 * e25 together, so this pair of steps tests e19 and e22 independently. Each step writes one 32-bit
 * V word only. The matching *_off level is the only undo; a restart is not relied on to undo it.
 *
 * Interlocks keep this a one-variable experiment: the other same-timing entry and e25 must have
 * stock V; e25 must also have stock 4K geometry; rt_t18/rt_t40 row 25 must be stock; and the old
 * VTOTAL bias object's eight bytes must be zero. The selected entry's H/width/height must match
 * its known row. Every check happens before the write, then the one V word is read back and put
 * back if verification fails.
 */
#if LEVEL == 66 || LEVEL == 67
#define T14_SINGLE_ENTRY T14_E_A
#define T14_SINGLE_SIBLING T14_E_B
#define T14_SIBLING_WIDTH 1920u
#define T14_SIBLING_HEIGHT 1080u
#define T14_SINGLE_WIDTH 2000u
#define T14_SINGLE_HEIGHT 1124u
#define T14_SINGLE_LABEL "e19"
#elif LEVEL == 68 || LEVEL == 69
#define T14_SINGLE_ENTRY T14_E_B
#define T14_SINGLE_SIBLING T14_E_A
#define T14_SIBLING_WIDTH 2000u
#define T14_SIBLING_HEIGHT 1124u
#define T14_SINGLE_WIDTH 1920u
#define T14_SINGLE_HEIGHT 1080u
#define T14_SINGLE_LABEL "e22"
#endif
#if LEVEL == 66 || LEVEL == 68
#define T14_SINGLE_NEED T14_STOCK_V
#define T14_SINGLE_WANT T14_VALUE
#else
#define T14_SINGLE_NEED T14_VALUE
#define T14_SINGLE_WANT T14_STOCK_V
#endif

struct t14_fields { u32 h, v, w, ht; };

static u32 rd32(u32 va, int *ok)
{
    u8 w[4];
    if (!mem_rd(va - PHYS_DELTA, w, 4)) { *ok = 0; return 0; }
    return (u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24;
}

static int read_t14(u32 ent, struct t14_fields *f)
{
    int ok = 1;
    u32 base = T14_VA + ent * T14_STRIDE;
    f->h = rd32(base + T14_HMAX_OFF, &ok);
    f->v = rd32(base + T14_V_OFF, &ok);
    f->w = rd32(base + T14_W_OFF, &ok);
    f->ht = rd32(base + T14_H2_OFF, &ok);
    return ok;
}

static int write_t14_v(u32 ent, u32 v)
{
    u8 w[4], back[4];
    u32 va = T14_VA + ent * T14_STRIDE + T14_V_OFF;
    w[0] = (u8)v;
    w[1] = (u8)(v >> 8);
    w[2] = (u8)(v >> 16);
    w[3] = (u8)(v >> 24);
    return mem_wr(va - PHYS_DELTA, w, 4) && mem_rd(va - PHYS_DELTA, back, 4)
           && same(w, back, 4);
}

static void show_t14_entry(u32 ent, const char *when)
{
    struct t14_fields f;
    ps("t14["); phex(ent, 2); ps("] "); ps(when); ps(":");
    if (!read_t14(ent, &f)) { ps(" READ FAILED\n"); return; }
    ps(" H"); phex(f.h, 8); ps(" V"); phex(f.v, 8);
    ps(" W"); phex(f.w, 8); ps(" Ht"); phex(f.ht, 8); nl();
}

static void show_t14_entries(const char *when)
{
    show_t14_entry(T14_E_A, when);
    show_t14_entry(T14_E_B, when);
    show_t14_entry(T14_E_C, when);
}

static void show_drive(const char *when)
{
    u8 w[4];
    ps("drive "); ps(when); ps(": H");
    if (mem_rd(SGC1_VA + SGC1_H_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else ps("????????");
    ps(" V");
    if (mem_rd(SGC1_VA + SGC1_V_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else ps("????????");
    nl();
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    struct t14_fields selected, sibling, e25;
    u8 bias[8];
    int ok = 1;
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }

    show_t14_entries("before");
    show_drive("before");

    if (!mem_rd(VTBIAS_VA - PHYS_DELTA, bias, sizeof bias)) {
        ps("NOT DONE: the VTOTAL bias fields could not be read\n"); return;
    }
    for (int i = 0; i < (int)sizeof bias; i++) {
        if (bias[i]) {
            ps("NOT DONE: the VTOTAL bias fields are not all zero; run --off first\n"); return;
        }
    }

    /* The sibling entry and the 4K geometry row must be stock, so a drive change can be assigned
     * to this selected V word alone. */
    if (!read_t14(T14_SINGLE_ENTRY, &selected) || !read_t14(T14_SINGLE_SIBLING, &sibling) ||
        !read_t14(T14_E_C, &e25)) {
        ps("NOT DONE: an rt_t14 entry could not be read\n"); return;
    }
    if (selected.h != T14_STOCK_H || selected.w != T14_SINGLE_WIDTH ||
        selected.ht != T14_SINGLE_HEIGHT ||
        (selected.v != T14_SINGLE_NEED && selected.v != T14_SINGLE_WANT)) {
        ps("NOT DONE: "); ps(T14_SINGLE_LABEL); ps(" does not match its known geometry or V state\n"); return;
    }
    if (sibling.h != T14_STOCK_H || sibling.v != T14_STOCK_V ||
        sibling.w != T14_SIBLING_WIDTH || sibling.ht != T14_SIBLING_HEIGHT ||
        e25.h != T14_STOCK_H || e25.v != T14_STOCK_V || e25.w != T14_STOCK_WIDTH ||
        e25.ht != T14_STOCK_HEIGHT) {
        ps("NOT DONE: the other timing entry or e25 is not stock; clear prior table edits first\n"); return;
    }

    /* rt_t18/rt_t40 are an independently disproven path, but keep their Wave 48 write undone so
     * the experiment has no stale table edit alongside the rt_t14 change. */
    {
        const u32 tables[2] = {RT_T18_VA, RT_T40_VA};
        for (int i = 0; i < 2; i++) {
            u32 c8 = rd32(tables[i] + VROW_C8_OFF, &ok) & 0xffffu;
            u32 c12c13 = rd32(tables[i] + VROW_C12_OFF, &ok);
            if (!ok) { ps("NOT DONE: rt_t18/rt_t40 row 25 could not be read\n"); return; }
            if (c8 != T14_STOCK_V - 1u || c12c13 != (T14_STOCK_V | (T14_STOCK_V << 16))) {
                ps("NOT DONE: rt_t18/rt_t40 row 25 is not stock; run --vrow-off first\n"); return;
            }
        }
    }

    if (selected.v == T14_SINGLE_WANT) {
        ps("NOTHING TO DO: "); ps(T14_SINGLE_LABEL); ps(" already holds this level's V\n"); return;
    }
    if (!write_t14_v(T14_SINGLE_ENTRY, T14_SINGLE_WANT)) {
        if (write_t14_v(T14_SINGLE_ENTRY, selected.v))
            ps("NOT DONE: the V write or read-back failed; the original word was put back\n");
        else
            ps("!! UNDO INCOMPLETE: the V write failed and the original word could not be verified\n");
        show_t14_entry(T14_SINGLE_ENTRY, "after the put-back");
        return;
    }
    show_t14_entries("after");
    show_drive("after");
    ps("NOTE: only "); ps(T14_SINGLE_LABEL); ps(" V changed. Force 4K 24p -> HD 120p -> 4K 24p,\n"
       "recording in each, then dump. If the drive stays at V3300, undo this entry before trying the other.\n");
    ps("DONE: 0x00000004 bytes written in 0x00000001 run, read back\n");
}
#elif VHEIGHT_ONLY
/* Wave 54: is rt_t14's HEIGHT word live, as its V word turned out to be?
 *
 * Wave 53 settled that the V lever is isolated: raising V moved nothing downstream, in any of 23
 * encoder and readout ranges, so more frame time does not buy more picture. The height is a
 * separate field and this asks the same question of it that Wave 51 answered for V.
 *
 * WHAT TO EXPECT, STATED HONESTLY. Not a taller recording. 3840 x 2160 is asserted in at least
 * six more places -- enc_state_yc three times over, yc_mode_table, avc_row4, create_ch_23976 --
 * and none of them will follow this write. The readout and the encoder will disagree. The point
 * is liveness: whether the drive picks the height up at all, which is what decides if open gate
 * is reachable by writing a short list of fields or needs something else entirely.
 *
 * THE INTERLOCK. Only e25 is touched, because e19 and e22 share its timing but not its geometry.
 * Level 64 refuses unless e25 reads exactly (H 455, width 3840, height 2160) and its V is either
 * the stock 3300 or the 3620 of Wave 51; and it refuses unless e19 and e22 are back at V 3300, so
 * e25 is the only modified entry -- run vrow14_off first, as the refusal says. Both words are
 * read back and a failure restores both.
 */
static void show_e25(const char *when)
{
    const u32 base = RT_T14_VA + T14_E_4K * T14_STRIDE;
    static const struct { u32 off; const char *name; } f[4] = {
        {T14_HMAX_OFF, " H"}, {T14_V_OFF, " V"},
        {T14_W_OFF, " W"}, {T14_H2_OFF, " Ht"}};
    ps("e25 ");
    ps(when);
    ps(":");
    for (int i = 0; i < 4; i++) {
        u8 w[4];
        ps(f[i].name);
        ps("=");
        if (mem_rd(base + f[i].off - PHYS_DELTA, w, 4))
            phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
        else
            ps("????????");
    }
    nl();
}

static void show_drive(const char *when)
{
    u8 w[4];
    ps("drive ");
    ps(when);
    ps(": H");
    if (mem_rd(SGC1_VA + SGC1_H_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else
        ps("????????");
    ps(" V");
    if (mem_rd(SGC1_VA + SGC1_V_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else
        ps("????????");
    nl();
}

static u32 rd32(u32 va, int *ok)
{
    u8 w[4];
    if (!mem_rd(va - PHYS_DELTA, w, 4)) { *ok = 0; return 0; }
    return (u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24;
}

static int wr32(u32 va, u32 v)
{
    u8 w[4], back[4];
    w[0] = (u8)(v & 0xffu);
    w[1] = (u8)((v >> 8) & 0xffu);
    w[2] = (u8)((v >> 16) & 0xffu);
    w[3] = (u8)((v >> 24) & 0xffu);
    return mem_wr(va - PHYS_DELTA, w, 4) && mem_rd(va - PHYS_DELTA, back, 4)
           && back[0] == w[0] && back[1] == w[1] && back[2] == w[2] && back[3] == w[3];
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    const u32 base = RT_T14_VA + T14_E_4K * T14_STRIDE;
#if LEVEL == 64
    const u32 want_h = T14_HEIGHT_VALUE, want_v = T14_VALUE;
#else
    const u32 want_h = T14_STOCK_HEIGHT, want_v = T14_STOCK_V;
#endif
    u32 old_h, old_v;
    int ok = 1;
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }

    show_e25("before");
    show_drive("before");

    /* e19 and e22 share e25's timing but not its geometry, so they must be back at stock: then
     * e25 is the only entry this experiment has changed. */
    {
        static const u32 sib[2] = {T14_E_A, T14_E_B};
        for (int i = 0; i < 2; i++) {
            u32 v = rd32(RT_T14_VA + sib[i] * T14_STRIDE + T14_V_OFF, &ok);
            if (!ok) { ps("NOT DONE: a sibling entry could not be read\n"); return; }
            if (v != T14_STOCK_V) {
                ps("NOT DONE: t14["); phex(sib[i], 2); ps("] V reads "); phex(v, 8);
                ps(" and not the stock "); phex(T14_STOCK_V, 8); nl();
                ps("Run the vrow14_off step first, so only e25 is changed.\n");
                return;
            }
        }
    }

    {
        u32 h = rd32(base + T14_HMAX_OFF, &ok);
        u32 w = rd32(base + T14_W_OFF, &ok);
        old_h = rd32(base + T14_H2_OFF, &ok);
        old_v = rd32(base + T14_V_OFF, &ok);
        if (!ok) { ps("NOT DONE: e25 could not be read\n"); return; }
        if (h != T14_STOCK_H || w != T14_STOCK_WIDTH) {
            ps("NOT DONE: e25 reads H="); phex(h, 8); ps(" W="); phex(w, 8);
            ps(" and not the 4K entry this level expects\n");
            return;
        }
        if (old_v != T14_STOCK_V && old_v != T14_VALUE) {
            ps("NOT DONE: e25 V reads "); phex(old_v, 8);
            ps(", neither the stock value nor the one Wave 51 set\n");
            return;
        }
        if (old_h != T14_STOCK_HEIGHT && old_h != T14_HEIGHT_VALUE) {
            ps("NOT DONE: e25 height reads "); phex(old_h, 8);
            ps(" and this level only acts on "); phex(T14_STOCK_HEIGHT, 8);
            ps(" or "); phex(T14_HEIGHT_VALUE, 8); nl();
            return;
        }
    }

    if (old_h == want_h && old_v == want_v) {
        ps("NOTHING TO DO: e25 already holds this level's values\n");
        return;
    }
    if (!wr32(base + T14_H2_OFF, want_h)) {
        wr32(base + T14_H2_OFF, old_h);
        ps("NOT DONE: the height write or its read-back failed; it was put back\n");
        show_e25("after the put-back");
        return;
    }
    if (!wr32(base + T14_V_OFF, want_v)) {
        wr32(base + T14_V_OFF, old_v);
        wr32(base + T14_H2_OFF, old_h);
        ps("NOT DONE: the V write or its read-back failed; both words were put back\n");
        show_e25("after the put-back");
        return;
    }
    show_e25("after");
    show_drive("after");
    ps("NOTE: expect the readout and the encoder to DISAGREE -- 3840x2160 is asserted in six\n"
       "other places that this does not touch. The question is only whether the drive follows\n"
       "the height at all. Force a mode change (4K 24p -> HD 120p -> 4K 24p) and dump.\n");
    ps("DONE: 0x00000008 bytes written in 0x00000002 runs, each read back\n");
}
#elif VROW14_ONLY
/* Wave 50: write rt_t14, the table that carries BOTH of the live drive's numbers.
 *
 * Levels 46/47 wrote rt_t18/rt_t40 row 25 and the hardware did not follow -- across a mode cycle
 * with three recordings the drive stayed 455 x 3300 while the cell read 3620. That dissociated
 * those tables from the hardware experimentally. rt_t14 survived the same test still matching it,
 * and it is the only one of the three that carries H as well as V: entry 25 is (455, 3300) and
 * equals sgc1_param +0x38/+0x3c in all 11 dump sessions, while 455 occurs nowhere in rt_t18.
 *
 * Entries 19, 22 and 25 are all (455, 3300) -- three copies of the same drive -- so this writes V
 * in all three and whichever the runtime selects will respond. H is read but never written: it is
 * the sanity check that the entry still describes the drive we think it does.
 *
 * THE INTERLOCK. Level 48 reads all three entries first and refuses unless each one is exactly
 * (455, 3300). It ALSO refuses unless rt_t18/rt_t40 row 25 is back at its stock 3300, so the
 * experiment stays single-variable -- run vrow_off first, as the refusal says. Every write is
 * read back, and a failure puts back every word written in the run.
 */
#define NT14 3

static void show_t14(const char *when)
{
    static const u32 ent[NT14] = {T14_E_A, T14_E_B, T14_E_C};
    for (int i = 0; i < NT14; i++) {
        u8 w[4];
        u32 base = RT_T14_VA + ent[i] * T14_STRIDE;
        ps("t14[");
        phex(ent[i], 2);
        ps("] ");
        ps(when);
        ps(": H");
        if (mem_rd(base + T14_HMAX_OFF - PHYS_DELTA, w, 4))
            phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
        else
            ps("????????");
        ps(" V");
        if (mem_rd(base + T14_V_OFF - PHYS_DELTA, w, 4))
            phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
        else
            ps("????????");
        nl();
    }
}

static void show_drive(const char *when)
{
    u8 w[4];
    ps("drive ");
    ps(when);
    ps(": H");
    if (mem_rd(SGC1_VA + SGC1_H_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else
        ps("????????");
    ps(" V");
    if (mem_rd(SGC1_VA + SGC1_V_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else
        ps("????????");
    nl();
}

static u32 rd32(u32 va, int *ok)
{
    u8 w[4];
    if (!mem_rd(va - PHYS_DELTA, w, 4)) { *ok = 0; return 0; }
    return (u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24;
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    static const u32 ent[NT14] = {T14_E_A, T14_E_B, T14_E_C};
    const u32 need = (LEVEL == 48) ? T14_STOCK_V : T14_VALUE;
    const u32 want = (LEVEL == 48) ? T14_VALUE : T14_STOCK_V;
    u32 old_v[NT14];
    int ok = 1, nwr = 0;
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }

    show_t14("before");
    show_drive("before");

    /* Single-variable guard: rt_t18/rt_t40 row 25 must be back at stock, so that if the drive
     * moves there is only one thing it can have followed. */
    {
        u32 a = rd32(RT_T18_VA + VROW_C12_OFF, &ok) & 0xffffu;
        u32 b = rd32(RT_T40_VA + VROW_C12_OFF, &ok) & 0xffffu;
        if (!ok) { ps("NOT DONE: rt_t18/rt_t40 row 25 could not be read\n"); return; }
        if (a != VROW_STOCK_V || b != VROW_STOCK_V) {
            ps("NOT DONE: rt_t18/rt_t40 row 25 still holds ");
            phex(a, 4); ps("/"); phex(b, 4);
            ps(" and not the stock "); phex(VROW_STOCK_V, 4); nl();
            ps("Run the vrow_off step first, so this experiment changes one thing only.\n");
            return;
        }
    }

    for (int i = 0; i < NT14; i++) {
        u32 base = RT_T14_VA + ent[i] * T14_STRIDE;
        u32 h = rd32(base + T14_HMAX_OFF, &ok);
        old_v[i] = rd32(base + T14_V_OFF, &ok);
        if (!ok) { ps("NOT DONE: an rt_t14 entry could not be read\n"); return; }
        if (h != T14_STOCK_H) {
            ps("NOT DONE: t14["); phex(ent[i], 2); ps("] H reads "); phex(h, 8);
            ps(" and not "); phex(T14_STOCK_H, 8);
            ps("; this entry is not the drive this level expects\n");
            return;
        }
        if (old_v[i] != want && old_v[i] != need) {
            ps("NOT DONE: t14["); phex(ent[i], 2); ps("] V reads "); phex(old_v[i], 8);
            ps(" and this level only acts on "); phex(need, 8); nl();
            return;
        }
    }

    for (int i = 0; i < NT14; i++) {
        const u32 base = RT_T14_VA + ent[i] * T14_STRIDE;
        u8 w[4], back[4];
        if (old_v[i] == want) continue;
        w[0] = (u8)(want & 0xffu);
        w[1] = (u8)((want >> 8) & 0xffu);
        w[2] = (u8)((want >> 16) & 0xffu);
        w[3] = (u8)((want >> 24) & 0xffu);
        if (mem_wr(base + T14_V_OFF - PHYS_DELTA, w, 4) &&
            mem_rd(base + T14_V_OFF - PHYS_DELTA, back, 4) &&
            back[0] == w[0] && back[1] == w[1] && back[2] == w[2] && back[3] == w[3]) {
            nwr++;
            continue;
        }
        for (int j = i; j >= 0; j--) {
            u8 o[4];
            o[0] = (u8)(old_v[j] & 0xffu);
            o[1] = (u8)((old_v[j] >> 8) & 0xffu);
            o[2] = (u8)((old_v[j] >> 16) & 0xffu);
            o[3] = (u8)((old_v[j] >> 24) & 0xffu);
            mem_wr(RT_T14_VA + ent[j] * T14_STRIDE + T14_V_OFF - PHYS_DELTA, o, 4);
        }
        ps("NOT DONE: a write or its read-back failed; every word written in this run was put "
           "back\n");
        show_t14("after the put-back");
        return;
    }

    if (!nwr) { ps("NOTHING TO DO: rt_t14 already holds this level's values\n"); return; }
    show_t14("after");
    show_drive("after");
    ps("NOTE: the drive above may not have moved yet -- force a mode change (4K 24p -> HD 120p ->\n"
       "4K 24p, recording in each) and dump to see whether the hardware follows.\n");
    ps("DONE: "); phex((u32)nwr * 4u, 8); ps(" bytes written in "); phex((u32)nwr, 8);
    ps(" runs, each read back\n");
}
#elif E19_PROBE_ONLY
/* Levels 70/71 test whether e19 H is live with a near-free 455 -> 456 change. Levels 72/73
 * then test e19 height liveness with the V increase required to give the extra lines room.
 * Neither pair promises a taller recording: Wave 53 isolated the V lever, Wave 56 confirmed it
 * twice more, and output geometry is asserted elsewhere, including the baked ROM u16 heights at
 * avc_row4 0x63e341ea and create_ch_23976 0x63e38a92. */
struct e19_t14_fields { u32 h, v, w, ht; };

static u32 e19_rd32(u32 va, int *ok)
{
    u8 w[4];
    if (!mem_rd(va - PHYS_DELTA, w, 4)) { *ok = 0; return 0; }
    return (u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24;
}

static int e19_wr32(u32 va, u32 value)
{
    u8 w[4], back[4];
    w[0] = (u8)value;
    w[1] = (u8)(value >> 8);
    w[2] = (u8)(value >> 16);
    w[3] = (u8)(value >> 24);
    return mem_wr(va - PHYS_DELTA, w, 4) && mem_rd(va - PHYS_DELTA, back, 4)
           && same(w, back, 4);
}

static int e19_read_t14(u32 ent, struct e19_t14_fields *f)
{
    int ok = 1;
    u32 base = RT_T14_VA + ent * T14_STRIDE;
    f->h = e19_rd32(base + T14_HMAX_OFF, &ok);
    f->v = e19_rd32(base + T14_V_OFF, &ok);
    f->w = e19_rd32(base + T14_W_OFF, &ok);
    f->ht = e19_rd32(base + T14_H2_OFF, &ok);
    return ok;
}

static void e19_show_t14(u32 ent, const char *when)
{
    struct e19_t14_fields f;
    ps("t14["); phex(ent, 2); ps("] "); ps(when); ps(":");
    if (!e19_read_t14(ent, &f)) { ps(" READ FAILED\n"); return; }
    ps(" H"); phex(f.h, 8); ps(" V"); phex(f.v, 8);
    ps(" W"); phex(f.w, 8); ps(" Ht"); phex(f.ht, 8); nl();
}

static void e19_show_drive(const char *when)
{
    u8 w[4];
    ps("drive "); ps(when); ps(": H");
    if (mem_rd(SGC1_VA + SGC1_H_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else ps("????????");
    ps(" V");
    if (mem_rd(SGC1_VA + SGC1_V_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else ps("????????");
    nl();
}

static int e19_state_is(const struct e19_t14_fields *f, u32 h, u32 v, u32 ht)
{
    return f->h == h && f->v == v && f->w == 2000u && f->ht == ht;
}

static int e19_stock_side_tables(int *ok)
{
    struct e19_t14_fields e22, e25;
    if (!e19_read_t14(T14_E_B, &e22) || !e19_read_t14(T14_E_C, &e25)) {
        ps("NOT DONE: e22 or e25 could not be read\n");
        return 0;
    }
    if (e22.h != T14_STOCK_H || e22.v != T14_STOCK_V || e22.w != 1920u || e22.ht != 1080u) {
        ps("NOT DONE: e22 is not stock (expected H455 V3300 1920x1080)\n");
        return 0;
    }
    if (e25.h != T14_STOCK_H || e25.v != T14_STOCK_V || e25.w != T14_STOCK_WIDTH ||
        e25.ht != T14_STOCK_HEIGHT) {
        ps("NOT DONE: e25 is not stock (expected H455 V3300 3840x2160, including height 2160)\n");
        return 0;
    }

    {
        u8 bias[8];
        if (!mem_rd(VTBIAS_VA - PHYS_DELTA, bias, sizeof bias)) {
            ps("NOT DONE: the eight VTOTAL-bias bytes could not be read\n");
            return 0;
        }
        for (int i = 0; i < (int)sizeof bias; i++) {
            if (bias[i]) {
                ps("NOT DONE: the eight VTOTAL-bias bytes are not all zero; run --off first\n");
                return 0;
            }
        }
    }

    {
        const u32 tables[2] = {RT_T18_VA, RT_T40_VA};
        for (int i = 0; i < 2; i++) {
            u32 c8 = e19_rd32(tables[i] + VROW_C8_OFF, ok) & 0xffffu;
            u32 c12c13 = e19_rd32(tables[i] + VROW_C12_OFF, ok);
            if (!*ok) {
                ps("NOT DONE: rt_t18/rt_t40 row 25 could not be read\n");
                return 0;
            }
            if (c8 != T14_STOCK_V - 1u || c12c13 != (T14_STOCK_V | (T14_STOCK_V << 16))) {
                ps("NOT DONE: rt_t18/rt_t40 row 25 is not stock; run --vrow-off first\n");
                return 0;
            }
        }
    }
    return 1;
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    const u32 base = RT_T14_VA + T14_E_A * T14_STRIDE;
    struct e19_t14_fields e19;
    int ok = 1;
#if LEVEL == 70
    const u32 need_h = T14_STOCK_H, need_v = T14_STOCK_V, need_ht = 1124u;
    const u32 want_h = 456u, want_v = T14_STOCK_V, want_ht = 1124u;
    const int h_only = 1;
#elif LEVEL == 71
    const u32 need_h = 456u, need_v = T14_STOCK_V, need_ht = 1124u;
    const u32 want_h = T14_STOCK_H, want_v = T14_STOCK_V, want_ht = 1124u;
    const int h_only = 1;
#elif LEVEL == 72
    const u32 need_h = T14_STOCK_H, need_v = T14_STOCK_V, need_ht = 1124u;
    const u32 want_h = T14_STOCK_H, want_v = 3911u, want_ht = 1332u;
    const int h_only = 0;
#else
    const u32 need_h = T14_STOCK_H, need_v = 3911u, need_ht = 1332u;
    const u32 want_h = T14_STOCK_H, want_v = T14_STOCK_V, want_ht = 1124u;
    const int h_only = 0;
#endif
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    ps("WARNING: do not promise a taller recording. Output geometry is asserted in at least six other\n"
       "places this level does not write, including baked ROM u16 heights at avc_row4 0x63e341ea\n"
       "and create_ch_23976 0x63e38a92; the rt_t14 source height word is u32. This level tests e19\n"
       "field liveness only.\n");
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }

    e19_show_t14(T14_E_A, "before");
    e19_show_t14(T14_E_B, "before");
    e19_show_t14(T14_E_C, "before");
    e19_show_drive("before");

    if (!e19_read_t14(T14_E_A, &e19)) {
        ps("NOT DONE: e19 could not be read\n"); return;
    }
#if LEVEL == 72 || LEVEL == 73
    if (e19.h == 456u) {
        ps("NOT DONE: e19 H=456 shows the ve19h write is still in place; run --ve19h-off first\n");
        return;
    }
#endif
    if (!e19_stock_side_tables(&ok)) return;

    if (e19_state_is(&e19, want_h, want_v, want_ht)) {
        ps("NOTHING TO DO: e19 already holds this level's values\n"); return;
    }
    if (!e19_state_is(&e19, need_h, need_v, need_ht)) {
        ps("NOT DONE: e19 is not in the exact state this level expects; no write was attempted\n");
        return;
    }

    if (h_only) {
        if (!e19_wr32(base + T14_HMAX_OFF, want_h)) {
            int restored = e19_wr32(base + T14_HMAX_OFF, e19.h);
            ps("NOT DONE: the H write or read-back failed; original H restore ");
            ps(restored ? "succeeded\n" : "FAILED\n");
            e19_show_t14(T14_E_A, "after restore attempt");
            return;
        }
        e19_show_t14(T14_E_A, "after");
        e19_show_drive("after");
#if LEVEL == 70
        ps("NOTE: only e19 H changed 455 -> 456. Force 4K 24p -> HD 120p -> 4K 24p, recording\n"
           "in each, then dump sgc1_param +0x38/+0x3c.\n");
#else
        ps("NOTE: only e19 H was restored 456 -> 455. Force 4K 24p -> HD 120p -> 4K 24p,\n"
           "recording in each, then dump sgc1_param +0x38/+0x3c.\n");
#endif
        ps("DONE: 0x00000004 bytes written in 0x00000001 run, read back\n");
        return;
    }

    /* Keep enough frame time for whichever height is present if a mode latch happens between
     * the two stores: raise V before height, and lower height before V on undo. */
    if (want_ht > e19.ht) {
        if (!e19_wr32(base + T14_V_OFF, want_v)) {
            int restored = e19_wr32(base + T14_V_OFF, e19.v);
            ps("NOT DONE: the V write or read-back failed; original V restore ");
            ps(restored ? "succeeded\n" : "FAILED\n");
            e19_show_t14(T14_E_A, "after restore attempt");
            return;
        }
        if (!e19_wr32(base + T14_H2_OFF, want_ht)) {
            int h_restored = e19_wr32(base + T14_H2_OFF, e19.ht);
            int v_restored = e19_wr32(base + T14_V_OFF, e19.v);
            ps("NOT DONE: the height write or read-back failed; original restores: height ");
            ps(h_restored ? "succeeded" : "FAILED"); ps(", V ");
            ps(v_restored ? "succeeded\n" : "FAILED\n");
            e19_show_t14(T14_E_A, "after restore attempt");
            return;
        }
    } else {
        if (!e19_wr32(base + T14_H2_OFF, want_ht)) {
            int restored = e19_wr32(base + T14_H2_OFF, e19.ht);
            ps("NOT DONE: the height write or read-back failed; original height restore ");
            ps(restored ? "succeeded\n" : "FAILED\n");
            e19_show_t14(T14_E_A, "after restore attempt");
            return;
        }
        if (!e19_wr32(base + T14_V_OFF, want_v)) {
            int v_restored = e19_wr32(base + T14_V_OFF, e19.v);
            int h_restored = e19_wr32(base + T14_H2_OFF, e19.ht);
            ps("NOT DONE: the V write or read-back failed; original restores: V ");
            ps(v_restored ? "succeeded" : "FAILED"); ps(", height ");
            ps(h_restored ? "succeeded\n" : "FAILED\n");
            e19_show_t14(T14_E_A, "after restore attempt");
            return;
        }
    }

    e19_show_t14(T14_E_A, "after");
    e19_show_drive("after");
#if LEVEL == 72
    ps("NOTE: e19 height/V liveness ON: V=3911 and height=1332. Force 4K 24p -> HD 120p ->\n"
       "4K 24p, recording in each, then dump. Height=1332 is a 3:2 hypothesis, not proof of\n"
       "recorded output geometry.\n");
#else
    ps("NOTE: e19 height/V liveness OFF restored V=3300 and height=1124. Force 4K 24p ->\n"
       "HD 120p -> 4K 24p, recording in each, then dump to verify the reversal.\n");
#endif
    ps("DONE: 0x00000008 bytes written in 0x00000002 runs, each read back\n");
}
#elif E19_TALL_PROBE_ONLY
/* Levels 74/76 isolate e19 w27. Levels 75/77 change the live timing budget, geometry height,
 * and readout line count together. The static trace does not resolve w27's consumer, so these
 * levels test it without treating the proposed field meaning as proven. */
struct e19_tall_fields { u32 h, v, w, ht, readout; };

static u32 e19_tall_rd32(u32 va, int *ok)
{
    u8 w[4];
    if (!mem_rd(va - PHYS_DELTA, w, 4)) { *ok = 0; return 0; }
    return (u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24;
}

static int e19_tall_wr32(u32 va, u32 value)
{
    u8 w[4], back[4];
    w[0] = (u8)value;
    w[1] = (u8)(value >> 8);
    w[2] = (u8)(value >> 16);
    w[3] = (u8)(value >> 24);
    return mem_wr(va - PHYS_DELTA, w, 4) && mem_rd(va - PHYS_DELTA, back, 4)
           && same(w, back, 4);
}

static int e19_tall_read_t14(u32 ent, struct e19_tall_fields *f)
{
    int ok = 1;
    u32 base = RT_T14_VA + ent * T14_STRIDE;
    f->h = e19_tall_rd32(base + T14_HMAX_OFF, &ok);
    f->v = e19_tall_rd32(base + T14_V_OFF, &ok);
    f->w = e19_tall_rd32(base + T14_W_OFF, &ok);
    f->ht = e19_tall_rd32(base + T14_H2_OFF, &ok);
    f->readout = e19_tall_rd32(base + T14_READOUT_OFF, &ok);
    return ok;
}

static void e19_tall_show_t14(u32 ent, const char *when)
{
    struct e19_tall_fields f;
    ps("t14["); phex(ent, 2); ps("] "); ps(when); ps(":");
    if (!e19_tall_read_t14(ent, &f)) { ps(" READ FAILED\n"); return; }
    ps(" H"); phex(f.h, 8); ps(" V"); phex(f.v, 8);
    ps(" W"); phex(f.w, 8); ps(" Ht"); phex(f.ht, 8);
    ps(" R"); phex(f.readout, 8); nl();
}

static void e19_tall_show_drive(const char *when)
{
    u8 w[4];
    ps("drive "); ps(when); ps(": H");
    if (mem_rd(SGC1_VA + SGC1_H_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else ps("????????");
    ps(" V");
    if (mem_rd(SGC1_VA + SGC1_V_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else ps("????????");
    nl();
}

static int e19_tall_state_is(const struct e19_tall_fields *f, u32 v, u32 ht, u32 readout)
{
    return f->h == T14_STOCK_H && f->v == v && f->w == 2000u &&
           f->ht == ht && f->readout == readout;
}

static int e19_tall_stock_side_tables(int *ok)
{
    struct e19_tall_fields e22, e25;
    if (!e19_tall_read_t14(T14_E_B, &e22) || !e19_tall_read_t14(T14_E_C, &e25)) {
        ps("NOT DONE: e22 or e25 could not be read\n");
        return 0;
    }
    if (e22.h != T14_STOCK_H || e22.v != T14_STOCK_V || e22.w != 1920u || e22.ht != 1080u) {
        ps("NOT DONE: e22 is not stock (expected H455 V3300 1920x1080)\n");
        return 0;
    }
    if (e25.h != T14_STOCK_H || e25.v != T14_STOCK_V || e25.w != T14_STOCK_WIDTH ||
        e25.ht != T14_STOCK_HEIGHT) {
        ps("NOT DONE: e25 is not stock (expected H455 V3300 3840x2160, including height 2160)\n");
        return 0;
    }

    {
        u8 bias[8];
        if (!mem_rd(VTBIAS_VA - PHYS_DELTA, bias, sizeof bias)) {
            ps("NOT DONE: the eight VTOTAL-bias bytes could not be read\n");
            return 0;
        }
        for (int i = 0; i < (int)sizeof bias; i++) {
            if (bias[i]) {
                ps("NOT DONE: the eight VTOTAL-bias bytes are not all zero; run --off first\n");
                return 0;
            }
        }
    }

    {
        const u32 tables[2] = {RT_T18_VA, RT_T40_VA};
        for (int i = 0; i < 2; i++) {
            u32 c8 = e19_tall_rd32(tables[i] + VROW_C8_OFF, ok) & 0xffffu;
            u32 c12c13 = e19_tall_rd32(tables[i] + VROW_C12_OFF, ok);
            if (!*ok) {
                ps("NOT DONE: rt_t18/rt_t40 row 25 could not be read\n");
                return 0;
            }
            if (c8 != T14_STOCK_V - 1u || c12c13 != (T14_STOCK_V | (T14_STOCK_V << 16))) {
                ps("NOT DONE: rt_t18/rt_t40 row 25 is not stock; run --vrow-off first\n");
                return 0;
            }
        }
    }
    return 1;
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    const u32 base = RT_T14_VA + T14_E_A * T14_STRIDE;
    struct e19_tall_fields e19;
    u32 write_off[3], old_value[3], new_value[3];
    u32 nwrite;
    u32 need_v, need_ht, need_readout, want_v, want_ht, want_readout;
    int ok = 1;
    (void)st;

#if LEVEL == 74
    need_v = want_v = T14_STOCK_V;
    need_ht = want_ht = 1124u;
    need_readout = 1154u; want_readout = 1362u;
    nwrite = 1;
    write_off[0] = T14_READOUT_OFF; old_value[0] = need_readout; new_value[0] = want_readout;
#elif LEVEL == 76
    need_v = want_v = T14_STOCK_V;
    need_ht = want_ht = 1124u;
    need_readout = 1362u; want_readout = 1154u;
    nwrite = 1;
    write_off[0] = T14_READOUT_OFF; old_value[0] = need_readout; new_value[0] = want_readout;
#elif LEVEL == 75
    need_v = T14_STOCK_V; want_v = 3911u;
    need_ht = 1124u; want_ht = 1332u;
    need_readout = 1154u; want_readout = 1362u;
    nwrite = 3;
    /* Give the taller readout enough frame time first, then extend the readout count and window. */
    write_off[0] = T14_V_OFF; old_value[0] = need_v; new_value[0] = want_v;
    write_off[1] = T14_READOUT_OFF; old_value[1] = need_readout; new_value[1] = want_readout;
    write_off[2] = T14_H2_OFF; old_value[2] = need_ht; new_value[2] = want_ht;
#else
    need_v = 3911u; want_v = T14_STOCK_V;
    need_ht = 1332u; want_ht = 1124u;
    need_readout = 1362u; want_readout = 1154u;
    nwrite = 3;
    /* Restore the smaller geometry and readout before reducing the frame-time budget. */
    write_off[0] = T14_H2_OFF; old_value[0] = need_ht; new_value[0] = want_ht;
    write_off[1] = T14_READOUT_OFF; old_value[1] = need_readout; new_value[1] = want_readout;
    write_off[2] = T14_V_OFF; old_value[2] = need_v; new_value[2] = want_v;
#endif
    ps("== write level "); phex(LEVEL, 2); nl();
    ps("WARNING: the static consumer of e19 w27 is unresolved, and output geometry is asserted in\n"
       "at least six other places this level does not write, including baked ROM u16 heights at\n"
       "avc_row4 0x63e341ea and create_ch_23976 0x63e38a92. These levels do not prove a taller\n"
       "recording.\n");
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }

    e19_tall_show_t14(T14_E_A, "before");
    e19_tall_show_t14(T14_E_B, "before");
    e19_tall_show_t14(T14_E_C, "before");
    e19_tall_show_drive("before");

    if (!e19_tall_read_t14(T14_E_A, &e19)) {
        ps("NOT DONE: e19 could not be read\n"); return;
    }
    if (!e19_tall_stock_side_tables(&ok)) return;

    if (e19_tall_state_is(&e19, want_v, want_ht, want_readout)) {
        ps("NOTHING TO DO: e19 already holds this level's values\n"); return;
    }
    if (!e19_tall_state_is(&e19, need_v, need_ht, need_readout)) {
        ps("NOT DONE: e19 w3, w20 or w27 is not in the exact state this level expects; no write was attempted\n");
        return;
    }

    for (u32 i = 0; i < nwrite; i++) {
        if (e19_tall_wr32(base + write_off[i], new_value[i])) continue;
        int current_restored = e19_tall_wr32(base + write_off[i], old_value[i]);
        int earlier_restored = 1;
        for (u32 j = i; j > 0; j--) {
            u32 k = j - 1u;
            if (!e19_tall_wr32(base + write_off[k], old_value[k])) earlier_restored = 0;
        }
        ps("NOT DONE: a write or read-back failed; failed word restore ");
        ps(current_restored ? "succeeded" : "FAILED"); ps(", earlier words restore ");
        ps(earlier_restored ? "succeeded\n" : "FAILED\n");
        e19_tall_show_t14(T14_E_A, "after restore attempt");
        return;
    }

    e19_tall_show_t14(T14_E_A, "after");
    e19_tall_show_drive("after");
#if LEVEL == 74
    ps("NOTE: only e19 w27 changed 1154 -> 1362. This isolates w27; it does not by itself identify\n"
       "the field's consumer. Force 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump.\n");
    ps("DONE: 0x00000004 bytes written in 0x00000001 run, read back\n");
#elif LEVEL == 76
    ps("NOTE: only e19 w27 was restored 1362 -> 1154. Force 4K 24p -> HD 120p -> 4K 24p,\n"
       "recording in each, then dump to verify the reversal.\n");
    ps("DONE: 0x00000004 bytes written in 0x00000001 run, read back\n");
#elif LEVEL == 75
    ps("NOTE: e19 w3/w20/w27 changed to 3911/1332/1362. The resulting timing is about 40.4 Hz\n"
       "(2 x 20.2), not 2 x 23.976; a downstream rate check may refuse it, and that is useful\n"
       "information. Force 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump.\n");
    ps("DONE: 0x0000000c bytes written in 0x00000003 runs, each read back\n");
#else
    ps("NOTE: e19 w3/w20/w27 were restored to 3300/1124/1154. Force 4K 24p -> HD 120p -> 4K 24p,\n"
       "recording in each, then dump to verify the reversal.\n");
    ps("DONE: 0x0000000c bytes written in 0x00000003 runs, each read back\n");
#endif
}
#elif VROW_ONLY
/* Wave 48: write the table cell the hardware actually follows.
 *
 * rt_t18/rt_t40 row 25 is the live 4K 24p drive row, and its c12/c13 have equalled the hardware's
 * own V (sgc1_param +0x3c) in every dump session on record -- two days, four boots, nine
 * sessions. c8 is V-1, the register form. This level writes all three, in BOTH tables, because
 * they agree byte for byte on that row and which one the runtime reads is not yet known.
 *
 * THE INTERLOCK. Level 46 reads all six halfwords first and refuses unless every one is exactly
 * the stock 3299/3300/3300. So it cannot fire twice, cannot run on a camera in another mode, and
 * cannot half-apply: nothing is written until all six have been read and checked. Level 47
 * requires the six to hold the written values and declines if they are already stock. Every write
 * is read back, and if any read-back fails every byte already written in this run is put back.
 *
 * WHAT TO EXPECT. The tables are installed once, by 0x637b2dc0, during initialisation, so the
 * runtime may only consult them when a mode is entered. If the drive does not move immediately,
 * force a mode change (4K 24p -> HD 120p -> 4K 24p) and read the drive again -- Wave 48 showed
 * that really does tear the sensor drive down and rebuild it.
 */
#define NVCELL 3

static void show_row(const char *when)
{
    static const u32 tbl[2] = {RT_T18_VA, RT_T40_VA};
    static const u16 off[NVCELL] = {VROW_C8_OFF, VROW_C12_OFF, VROW_C13_OFF};
    for (int t = 0; t < 2; t++) {
        ps("row25 ");
        ps(t ? "rt_t40 " : "rt_t18 ");
        ps(when);
        ps(":");
        for (int k = 0; k < NVCELL; k++) {
            u8 h[2];
            ps(" ");
            if (!mem_rd(tbl[t] + off[k] - PHYS_DELTA, h, 2)) { ps("????"); continue; }
            phex((u32)(h[0] | (u32)h[1] << 8), 4);
        }
        nl();
    }
}

static void show_drive(const char *when)
{
    u8 w[4];
    ps("drive ");
    ps(when);
    ps(": H");
    if (mem_rd(SGC1_VA + SGC1_H_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else
        ps("????????");
    ps(" V");
    if (mem_rd(SGC1_VA + SGC1_V_OFF - PHYS_DELTA, w, 4))
        phex((u32)w[0] | (u32)w[1] << 8 | (u32)w[2] << 16 | (u32)w[3] << 24, 8);
    else
        ps("????????");
    nl();
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    static const u32 tbl[2] = {RT_T18_VA, RT_T40_VA};
    static const u16 off[NVCELL] = {VROW_C8_OFF, VROW_C12_OFF, VROW_C13_OFF};
    const u16 stock[NVCELL] = {VROW_STOCK_V - 1u, VROW_STOCK_V, VROW_STOCK_V};
    const u16 set[NVCELL] = {VROW_VALUE - 1u, VROW_VALUE, VROW_VALUE};
    u8 cur[2][NVCELL][2];
    const u16 *want;
    const u16 *need;
    int nwr = 0;
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }

    /* Read all six cells BEFORE deciding anything, so a half-written row is impossible. */
    for (int t = 0; t < 2; t++)
        for (int k = 0; k < NVCELL; k++)
            if (!mem_rd(tbl[t] + off[k] - PHYS_DELTA, cur[t][k], 2)) {
                ps("NOT DONE: the row-25 cells could not all be read; nothing is written\n");
                return;
            }
    show_row("before");
    show_drive("before");

#if LEVEL == 46
    need = stock; want = set;
#else
    need = set; want = stock;
#endif
    for (int t = 0; t < 2; t++)
        for (int k = 0; k < NVCELL; k++) {
            u16 v = (u16)(cur[t][k][0] | (u16)cur[t][k][1] << 8);
            if (v == want[k]) continue;                 /* already where this level wants it */
            if (v != need[k]) {
                ps("NOT DONE: ");
                ps(t ? "rt_t40" : "rt_t18");
                ps(" cell +"); phex(off[k], 4);
                ps(" reads "); phex(v, 4);
                ps(" and this level only acts on "); phex(need[k], 4);
                ps("; nothing is written\n");
                return;
            }
        }

    for (int t = 0; t < 2; t++)
        for (int k = 0; k < NVCELL; k++) {
            u8 w[2], back[2];
            u16 v = (u16)(cur[t][k][0] | (u16)cur[t][k][1] << 8);
            if (v == want[k]) continue;
            w[0] = (u8)(want[k] & 0xffu);
            w[1] = (u8)((want[k] >> 8) & 0xffu);
            if (mem_wr(tbl[t] + off[k] - PHYS_DELTA, w, 2) &&
                mem_rd(tbl[t] + off[k] - PHYS_DELTA, back, 2) &&
                back[0] == w[0] && back[1] == w[1]) { nwr++; continue; }
            /* put back every byte this run has written, newest first */
            for (int bt = 1; bt >= 0; bt--)
                for (int bk = NVCELL - 1; bk >= 0; bk--)
                    if (bt * NVCELL + bk <= t * NVCELL + k)
                        mem_wr(tbl[bt] + off[bk] - PHYS_DELTA, cur[bt][bk], 2);
            ps("NOT DONE: a write or its read-back failed; every byte written in this run was "
               "put back\n");
            show_row("after the put-back");
            return;
        }

    if (!nwr) { ps("NOTHING TO DO: the row already holds this level's values\n"); return; }
    show_row("after");
    show_drive("after");
    ps("NOTE: the drive above may not have moved yet -- the tables are installed once, so force a\n"
       "mode change (4K 24p -> HD 120p -> 4K 24p) and dump to see whether the hardware follows.\n");
    ps("DONE: "); phex((u32)nwr * 2u, 8); ps(" bytes written in "); phex((u32)nwr, 8);
    ps(" runs, each read back\n");
}
#elif VTBIAS_ONLY
/* Stage 2 of the Wave 38/39 experiment.
 *
 * 0x63b74e18 stores h[VTBIAS_VA] + h[VTBIAS_VA+4] into VTOTAL's first addend, and ONLY if one of
 * them is non-zero; otherwise it leaves the addend alone. Wave 39 stage 1 read all four halfwords
 * of that object as zero on a running camera while 52 of its 256 bytes were live, so the pair is a
 * dormant hook in an active structure.
 *
 * The interlock: level 44 refuses unless all eight bytes at VTBIAS_VA are still zero. If a future
 * build or boot ever fills them, this declines instead of destroying live state. Level 45 has no
 * such check -- its job is to put zeros back.
 *
 * Note it REPLACES the addend, it does not add to it, so the quantity to read afterwards is the
 * delta in rt_t18/rt_t40: VTOTAL_after - VTOTAL_before = VTBIAS_VALUE - the addend's normal value.
 */
/* The ten slots per runtime table that hold the receiver's VTOTAL. Reading them here means the
 * measurement rides in this level's own small result, instead of needing a separate dump whose
 * 352 KB read-back fails intermittently (FINDINGS Wave 39 run 1). */
static void show_vtotal(const char *when)
{
    static const u32 tbl[2] = {RT_T18_VA, RT_T40_VA};
    static const u16 slot[10] = {0x1a4, 0x1d8, 0x20c, 0x240, 0x274, 0x2a8, 0x2dc, 0x310, 0x378, 0x5b4};
    for (int t = 0; t < 2; t++) {
        ps("vtotal ");
        ps(t ? "rt_t40 " : "rt_t18 ");
        ps(when);
        ps(":");
        for (int k = 0; k < 10; k++) {
            u8 h[2];
            ps(" ");
            if (!mem_rd(tbl[t] + slot[k] - PHYS_DELTA, h, 2)) { ps("????"); continue; }
            phex((u32)(h[0] | (u32)h[1] << 8), 4);
        }
        nl();
    }
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    u8 b[8], w[2], back[2];
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }
    if (!mem_rd(VTBIAS_VA - PHYS_DELTA, b, 8)) {
        ps("NOT DONE: the bias fields could not be read\n"); return;
    }
    ps("bias fields before: "); px(VTBIAS_VA); ps(" "); pbytes(b, 8); nl();
    show_vtotal("before");
#if LEVEL == 44
    for (int i = 0; i < 8; i++) {
        if (b[i]) {
            ps("NOT DONE: the bias fields are not all zero, so something live owns them;"
               " nothing is written\n");
            ps("(the fields holding a value is how an EARLIER vtbias run proves it survived)\n");
            return;
        }
    }
    w[0] = (u8)(VTBIAS_VALUE & 0xffu);
    w[1] = (u8)((VTBIAS_VALUE >> 8) & 0xffu);
#else
    if (!b[0] && !b[1]) { ps("NOTHING TO DO: the bias halfword is already zero\n"); return; }
    w[0] = 0;
    w[1] = 0;
#endif
    if (!mem_wr(VTBIAS_VA - PHYS_DELTA, w, 2) ||
        !mem_rd(VTBIAS_VA - PHYS_DELTA, back, 2) ||
        back[0] != w[0] || back[1] != w[1]) {
        mem_wr(VTBIAS_VA - PHYS_DELTA, b, 2);           /* put the original two bytes back */
        ps("NOT DONE: the write or its read-back failed; the original bytes were put back\n");
        return;
    }
    ps("bias halfword after:  "); pbytes(back, 2); nl();
    show_vtotal("after");
    ps("DONE: 0x00000002 bytes written in 0x00000001 runs, each read back\n");
}
#elif HOOK_ONLY
/* Stage C: a bounded logger around the rt_t14 row accessor in vtable A slot 6.
 * Pipeline: Claude does the thinking; Codex does the doing. Claude owns evidence judgement and verification.
 * All camera edits are RAM-only. Every write is read back; the redirect is written last. */
#define HOOK_SITE_VA       0x646bb260u
#define HOOK_ORIGINAL      0x637b4921u
#define HOOK_ENTRY         (HOOK_CODE_VA | 1u)
#define HOOK_CODE_BASE_VA  0x64864000u
#define HOOK_CODE_VA       0x648672e0u
#define HOOK_CODE_LEN      0x4000u
#define HOOK_SHM_VA        0x64860000u
#define HOOK_SHM_LEN       0x4000u
#define HOOK_RECORD_SIZE   28u
#define HOOK_RING_SLOTS    64u
#define HOOK_SCRATCH_LEN   (16u + HOOK_RECORD_SIZE * HOOK_RING_SLOTS)
#define HOOK_MAGIC         0x31434753u
#define HOOK_VERSION       2u
#define HOOK_MAX_BLOB      512u
#define HOOK_BLOCK_SIZE    256u
static const u8 hook_stock_entry[4] = {0x21, 0x49, 0x7b, 0x63};
extern const u8 hook_trampoline_start[];
extern const u8 hook_trampoline_end[];
static u8 hook_old_code[HOOK_MAX_BLOB];
static u8 hook_old_scratch[HOOK_SCRATCH_LEN];
static u8 hook_new_scratch[HOOK_SCRATCH_LEN];

static u32 hook_load32(const u8 *p)
{
    return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}

static void hook_store32(u8 *p, u32 v)
{
    p[0] = (u8)v;
    p[1] = (u8)(v >> 8);
    p[2] = (u8)(v >> 16);
    p[3] = (u8)(v >> 24);
}

static int hook_near_aa(u8 b)
{
    u8 x = (u8)(b ^ 0xaau);
    x = (u8)(x - ((x >> 1) & 0x55u));
    x = (u8)((x & 0x33u) + ((x >> 2) & 0x33u));
    x = (u8)((x + (x >> 4)) & 0x0fu);
    return x <= 2;
}

static int hook_span_near_aa(const u8 *b, u32 n, u32 minimum_percent)
{
    u32 near = 0;
    for (u32 i = 0; i < n; i++) near += (u32)hook_near_aa(b[i]);
    return near * 100u >= n * minimum_percent;
}

static int hook_poison_window(u32 base, u32 len, u32 own_va, const u8 *own_bytes,
                              u32 own_len, int own_exact)
{
    for (u32 off = 0; off < len; off += HOOK_BLOCK_SIZE) {
        u32 n = len - off;
        if (n > HOOK_BLOCK_SIZE) n = HOOK_BLOCK_SIZE;
        if (!mem_rd(base + off - PHYS_DELTA, page, n)) return 0;
        if (own_exact && own_bytes && own_len && base + off < own_va + own_len &&
            own_va < base + off + n) {
            u32 lo = own_va > base + off ? own_va - (base + off) : 0;
            u32 hi = own_va + own_len < base + off + n ? own_va + own_len - (base + off) : n;
            for (u32 i = lo; i < hi; i++) page[i] = 0xaau;
        }
        u32 near = 0;
        for (u32 i = 0; i < n; i++) near += (u32)hook_near_aa(page[i]);
        if (near * 100u < n * 89u) return 0;
    }
    return 1;
}

static int hook_scratch_owned(const u8 *s)
{
    u32 count = hook_load32(s + 8), overrun = hook_load32(s + 12);
    if (hook_load32(s) != HOOK_MAGIC || hook_load32(s + 4) != HOOK_VERSION ||
        count > 0x7fffffffu || (overrun != 0xffffffffu && overrun > count)) return 0;
    for (u32 i = 0; i < 64u; i++) {
        u32 seq = hook_load32(s + 16u + i * HOOK_RECORD_SIZE);
        if ((seq & 0x80000000u) || seq > count) return 0;
    }
    return 1;
}

static int hook_write_verify(u32 va, const u8 *bytes, u32 len)
{
    if (!mem_wr(va - PHYS_DELTA, bytes, len) ||
        !mem_rd(va - PHYS_DELTA, page, len) || !same(page, bytes, len)) return 0;
    return 1;
}

static int hook_restore_owned(u32 va, const u8 *bytes, u32 len)
{
    if (hook_write_verify(va, bytes, len)) return 1;
    return hook_write_verify(va, bytes, len);
}

static int hook_rollback(int scratch_maybe_written, int code_maybe_written)
{
    int ok = 1;
    if (scratch_maybe_written && !hook_restore_owned(HOOK_SHM_VA, hook_old_scratch, HOOK_SCRATCH_LEN)) ok = 0;
    if (code_maybe_written && !hook_restore_owned(HOOK_CODE_VA, hook_old_code,
            (u32)(hook_trampoline_end - hook_trampoline_start))) ok = 0;
    return ok;
}

static int hook_install(int idok)
{
    u32 blob_len = (u32)(hook_trampoline_end - hook_trampoline_start);
    u8 site[4], redirect[4];
    int code_owned, scratch_owned, code_written = 0, scratch_written = 0;
    if (!idok) return -22;
    if (!blob_len || blob_len > HOOK_MAX_BLOB) return -22;
    if (!mem_rd(HOOK_SITE_VA - PHYS_DELTA, site, sizeof site)) return -5;
    if (!same(site, hook_stock_entry, sizeof site)) return -16;
    if (!mem_rd(HOOK_CODE_VA - PHYS_DELTA, hook_old_code, blob_len) ||
        !mem_rd(HOOK_SHM_VA - PHYS_DELTA, hook_old_scratch, HOOK_SCRATCH_LEN)) return -5;
    code_owned = same(hook_old_code, hook_trampoline_start, blob_len);
    scratch_owned = hook_scratch_owned(hook_old_scratch);
    if (!code_owned && !hook_span_near_aa(hook_old_code, blob_len, 99u)) return -16;
    if (!hook_poison_window(HOOK_CODE_BASE_VA, HOOK_CODE_LEN, HOOK_CODE_VA,
                            hook_trampoline_start, blob_len, code_owned)) return -16;
    if (!hook_poison_window(HOOK_SHM_VA, HOOK_SHM_LEN, HOOK_SHM_VA,
                            hook_old_scratch, HOOK_SCRATCH_LEN, scratch_owned)) return -16;
    if (!scratch_owned && !hook_span_near_aa(hook_old_scratch, HOOK_SCRATCH_LEN, 97u)) return -16;

    if (!code_owned) {
        if (!hook_write_verify(HOOK_CODE_VA, hook_trampoline_start, blob_len)) {
            code_written = 1;
            return hook_rollback(0, code_written) ? -12 : -5;
        }
        code_written = 1;
    }
    memset(hook_new_scratch, 0, sizeof hook_new_scratch);
    hook_store32(hook_new_scratch, HOOK_MAGIC);
    hook_store32(hook_new_scratch + 4, HOOK_VERSION);
    if (!hook_write_verify(HOOK_SHM_VA, hook_new_scratch, HOOK_SCRATCH_LEN)) {
        scratch_written = 1;
        if (!hook_rollback(scratch_written, code_written)) return -5;
        return -12;
    }
    scratch_written = 1;

    /* The vtable pointer is the final write. No earlier failure reaches it. */
    hook_store32(redirect, HOOK_ENTRY);
    if (!hook_write_verify(HOOK_SITE_VA, redirect, sizeof redirect)) {
        if (!hook_restore_owned(HOOK_SITE_VA, hook_stock_entry, sizeof hook_stock_entry)) {
            ps("!! vtable restore failed read-back; code and scratch were retained for a possible function-pointer target\n");
            return -5;
        }
        if (!hook_rollback(scratch_written, code_written)) return -5;
        return -5;
    }
    return 0;
}

static int hook_undo(int idok)
{
    u32 blob_len = (u32)(hook_trampoline_end - hook_trampoline_start);
    u8 site[4], redirect[4], code[HOOK_MAX_BLOB], scratch[HOOK_SCRATCH_LEN];
    if (!idok) return -22;
    if (!blob_len || blob_len > HOOK_MAX_BLOB) return -22;
    if (!mem_rd(HOOK_SITE_VA - PHYS_DELTA, site, sizeof site)) return -5;
    if (same(site, hook_stock_entry, sizeof site)) return 1;
    hook_store32(redirect, HOOK_ENTRY);
    if (!same(site, redirect, sizeof site)) return -16;
    if (
        !mem_rd(HOOK_CODE_VA - PHYS_DELTA, code, blob_len) ||
        !same(code, hook_trampoline_start, blob_len) ||
        !mem_rd(HOOK_SHM_VA - PHYS_DELTA, scratch, sizeof scratch) || !hook_scratch_owned(scratch)) return -16;
    if (!hook_poison_window(HOOK_CODE_BASE_VA, HOOK_CODE_LEN, HOOK_CODE_VA,
                            hook_trampoline_start, blob_len, 1) ||
        !hook_poison_window(HOOK_SHM_VA, HOOK_SHM_LEN, HOOK_SHM_VA,
                            scratch, sizeof scratch, 1)) return -16;
    if (!hook_write_verify(HOOK_SITE_VA, hook_stock_entry, sizeof hook_stock_entry)) {
        (void)hook_restore_owned(HOOK_SITE_VA, hook_stock_entry, sizeof hook_stock_entry);
        return -5;
    }
    return 0;
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    (void)st;
    ps("== write level "); phex(LEVEL, 2); nl();
    int rc = LEVEL == 86 ? hook_install(idok) : hook_undo(idok);
    if (rc == 0) {
        if (LEVEL == 86) {
            ps("NOTE: each record samples caller LR, context, selected row, selector, returned row pointer, and row w27\n");
            ps("DONE: hook code, 1808-byte SHM ring, and last-write vtable pointer were all read back\n");
        } else {
            ps("DONE: stock vtable pointer restored and read back; LIRO code and scratch remain inert\n");
        }
    } else if (rc == 1) {
        ps("NOTHING TO DO: stock vtable pointer is already restored\n");
    } else if (rc == -5) {
        ps("NOT DONE: memory I/O/read-back failed (negative errno -5); verified rollback was attempted\n");
    } else if (rc == -12) {
        ps("NOT DONE: code or scratch write/read-back failed (negative errno -12); redirect was not installed\n");
    } else if (rc == -16) {
        ps("NOT DONE: unexpected/foreign redirect or LIRO contents (negative errno -16); nothing was repaired\n");
    } else {
        ps("NOT DONE: firmware identity or blob-size check failed (negative errno -22)\n");
    }
}
#elif WRITES
/* the target of this level for block i */
static const u8 *target(int i)
{
#ifdef TEST_IDX
    return TGT(TEST_IDX, i);
#else
    return B[i]->stock;
#endif
}

struct run { int blk; u32 off; u32 len; };
static struct run done_runs[512];
static int n_done;

static void undo(void)
{
    int bad = 0;
    for (int r = n_done - 1; r >= 0; r--) {
        struct run *w = &done_runs[r];
        u8 back[64];
        if (!mem_wr(B[w->blk]->va - PHYS_DELTA + w->off, CUR(w->blk) + w->off, w->len) ||
            !mem_rd(B[w->blk]->va - PHYS_DELTA + w->off, back, w->len) || !same(back, CUR(w->blk) + w->off, w->len))
            bad = 1;
    }
    ps(bad ? "!! UNDO INCOMPLETE: battery out for ten seconds now\n" : "everything written was put back\n");
}

static void write_level(int idok, const int st[N_BLOCKS])
{
    ps("== write level "); phex(LEVEL, 2); nl();
    if (!idok) { ps("NOT DONE: av-cam identity not confirmed; nothing is written\n"); return; }
    u32 total = 0, extra_runs = 0;
#if LEVEL == 31
    /* put back clears the refresh loop's two switch bits first, whatever the blocks hold */
    {
        u32 w = flag_write(GUARD_VA, 0, GUARD_OFF | GUARD_NOFORCE);
        if (w == 0xffffffffu) { ps("NOT DONE: the refresh loop's switch byte could not be cleared\n"); return; }
        if (w) { ps("guard: switch bits cleared, 1 byte written and read back\n"); total = 1; extra_runs = 1; }
        w = flag_write(DFELOG_VA, 0, DFELOG_BITS);
        if (w == 0xffffffffu) { ps("NOT DONE: the front-end status print's flag byte could not be cleared\n"); return; }
        if (w) { ps("dfelog: status print bits cleared, 1 byte written and read back\n"); total++; extra_runs++; }
    }
#endif
    if (n_blk != N_BLOCKS) { ps("NOT DONE: the TV system slot of the 4K drive was not recognised; nothing is written\n"); return; }
    /* every byte must already be the stock byte or this level's target byte (put back: or any test's byte) */
    for (int i = 0; i < N_BLOCKS; i++) {
        if (st[i] == ST_UNREAD) { ps("NOT DONE: a block could not be read; nothing is written\n"); return; }
        const u8 *t = target(i);
        for (u32 k = 0; k < B[i]->len; k++) {
            u8 c = CUR(i)[k];
            int fine = c == B[i]->stock[k] || c == t[k], test_byte = 0;
            for (int n = 0; n < N_STEPS; n++) test_byte = test_byte || c == TGT(n, i)[k];
#if LEVEL == 31
            fine = fine || test_byte;
#endif
            if (!fine) {
                ps("NOT DONE: block "); ps(B[i]->name); ps(" byte at "); px(B[i]->va + k); ps(" holds "); phex(c, 2);
                if (test_byte) ps(" (another test is applied: run the put-back first)");
                ps("; nothing is written\n");
                return;
            }
        }
    }
    for (int i = 0; i < N_BLOCKS; i++) {
        const u8 *t = target(i);
        u32 k = 0;
        while (k < B[i]->len) {
            if (CUR(i)[k] == t[k]) { k++; continue; }
            u32 s = k;
            while (k < B[i]->len && CUR(i)[k] != t[k] && k - s < 64) k++;
            u8 back[64];
            u32 n = k - s;
            if (n_done >= (int)(sizeof done_runs / sizeof done_runs[0])) { ps("NOT DONE: too many runs\n"); undo(); return; }
            int okw = mem_wr(B[i]->va - PHYS_DELTA + s, t + s, n);
            done_runs[n_done].blk = i; done_runs[n_done].off = s; done_runs[n_done].len = n; n_done++;
            if (!okw || !mem_rd(B[i]->va - PHYS_DELTA + s, back, n) || !same(back, t + s, n)) {
                ps("NOT DONE: write or read-back at "); px(B[i]->va + s); ps(" failed; putting back\n");
                undo();
                return;
            }
            total += n;
        }
    }
#if TEST_SETS_FLAGS
    {
        u32 w = flag_write(GUARD_VA, GUARD_NOFORCE, 0);
        if (w == 0xffffffffu) { ps("NOT DONE: the no-restart bit could not be set; putting back\n"); undo(); return; }
        if (w) { ps("guard: no-restart bit set, 1 byte written and read back\n"); total++; extra_runs++; }
        u32 w2 = flag_write(DFELOG_VA, DFELOG_BITS, 0);
        if (w2 == 0xffffffffu) {
            ps("NOT DONE: the status-print bits could not be set; putting back\n");
            if (w) flag_write(GUARD_VA, 0, GUARD_NOFORCE);
            undo();
            return;
        }
        if (w2) { ps("dfelog: status print bits set, 1 byte written and read back\n"); total++; extra_runs++; }
    }
#endif
    if (!total) { ps("NOTHING TO DO: every byte already holds the target\n"); return; }
    ps("DONE: "); px(total); ps(" bytes written in "); px((u32)n_done + extra_runs); ps(" runs, each read back\n");
}
#endif

/* ------------------------------------------------------------------ the constructor */

static const char *const LEVEL_NAME =
#if LEVEL == 1
    "dump";
#elif LEVEL == 11
    "test1";
#elif LEVEL == 21
    "test2";
#elif LEVEL == 22
    "test3";
#elif LEVEL == 23
    "test4";
#elif LEVEL == 24
    "test5";
#elif LEVEL == 25
    "test6";
#elif LEVEL == 26
    "test7";
#elif LEVEL == 27
    "test8";
#elif LEVEL == 28
    "test9";
#elif LEVEL == 29
    "test10";
#elif LEVEL == 30
    "test11";
#elif LEVEL == 51
    "test12";
#elif LEVEL == 52
    "test13";
#elif LEVEL == 53
    "test14";
#elif LEVEL == 54
    "test15";
#elif LEVEL == 55
    "test16";
#elif LEVEL == 56
    "test17";
#elif LEVEL == 57
    "test18";
#elif LEVEL == 58
    "test19";
#elif LEVEL == 59
    "test20";
#elif LEVEL == 60
    "test21";
#elif LEVEL == 61
    "test22";
#elif LEVEL == 62
    "test23";
#elif LEVEL == 63
    "test24";
#elif LEVEL == 41
    "norestart";
#elif LEVEL == 42
    "nocheck";
#elif LEVEL == 43
    "dfelog";
#elif LEVEL == 44
    "vtbias";
#elif LEVEL == 45
    "vtbias_off";
#elif LEVEL == 46
    "vrow";
#elif LEVEL == 47
    "vrow_off";
#elif LEVEL == 48
    "vrow14";
#elif LEVEL == 49
    "vrow14_off";
#elif LEVEL == 64
    "vheight";
#elif LEVEL == 65
    "vheight_off";
#elif LEVEL == 66
    "ve19";
#elif LEVEL == 67
    "ve19_off";
#elif LEVEL == 68
    "ve22";
#elif LEVEL == 69
    "ve22_off";
#elif LEVEL == 70
    "ve19h";
#elif LEVEL == 71
    "ve19h_off";
#elif LEVEL == 72
    "ve19ht";
#elif LEVEL == 73
    "ve19ht_off";
#elif LEVEL == 74
    "ve19w27";
#elif LEVEL == 75
    "ve19tall";
#elif LEVEL == 76
    "ve19w27_off";
#elif LEVEL == 77
    "ve19tall_off";
#elif LEVEL == 78
    "tail_pre";
#elif LEVEL == 79
    "liro_shm";
#elif LEVEL == 80
    "liro_code";
#elif LEVEL == 81
    "tail_post";
#elif LEVEL == 82
    "sweep";
#elif LEVEL == 83
    "tail_pre_2";
#elif LEVEL == 84
    "tail_post_2";
#elif LEVEL == 85
    "context";
#elif LEVEL == 86
    "hook";
#elif LEVEL == 87
    "hook_off";
#elif LEVEL == 88
    "modeov4c";
#elif LEVEL == 89
    "modeov13";
#elif LEVEL == 90
    "modeov_off";
#else
    "putback";
#endif

__attribute__((constructor, used)) static void m3og_main(void)
{
    /* v2: /tmp_network is a RAM tmpfs (1 MB) in service mode; /ramdsk does not exist there (first kit-2 run) */
    static const char *const paths[2] = {"/tmp_network/m3og_result.txt", "/tmp/jiritsu/m3og_result.txt"};
    for (int i = 0; i < 2 && out_fd < 0; i++) {
        int fd = sys_open(paths[i], O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd == -EEXIST) return;                      /* an earlier result is still there: do nothing at all */
        if (fd >= 0) out_fd = fd;
    }
    if (out_fd < 0) return;

    ps("m3og "); ps(VERSION); ps(" level "); ps(LEVEL_NAME); ps(" for ILCE-7M3 4.04"); nl();
    ps("euid "); px((u32)sc3(NR_geteuid32, 0, 0, 0)); ps(" pid "); px((u32)sc3(NR_getpid, 0, 0, 0)); nl();
    dump_file("/proc/cmdline");
    dump_file("/proc/version");
#if LEVEL == 1
    dump_file("/proc/uptime");
    dump_file("/proc/cpuinfo");
    dump_file("/proc/meminfo");
    dump_file("/proc/iomem");
    dump_file("/proc/modules");
    dump_file("/proc/interrupts");
    dump_file("/proc/mounts");
    dump_file("/proc/devices");
    dump_file("/proc/self/status");
    dump_file("/proc/self/maps");
    dump_dir("/sys/module/liro/parameters", 1);
    dump_dir("/sys/module/dmm/parameters", 1);
    dump_dir("/tmp_network", 0);
    dump_dir("/tmp/jiritsu", 0);
#endif

    mem_fd = sys_open("/dev/mem", WRITES ? O_RDWR : O_RDONLY, 0);
    if (mem_fd < 0) {
        ps("!! /dev/mem open failed "); px((u32)mem_fd); nl();
        ps("VERDICT NOT READY (no /dev/mem)\n");
    } else {
#if READ_ONLY_RANGE_LEVEL
        int loc = 0;
        (void)identity(&loc);
        if (!loc) {
            ps("VERDICT NOT READY (LIRO header not confirmed; coverage step refused)\n");
        } else {
#if LEVEL == 78 || LEVEL == 79 || LEVEL == 80 || LEVEL == 81 || LEVEL == 83 || LEVEL == 84
            dump_coverage_range();
#elif LEVEL == 85
            dump_selector_context();
#else
            sweep_word();
#endif
        }
#else
        int st[N_BLOCKS];
        int loc = 0;
        int idok = identity(&loc);
        /* v2: the blocks are read (and the dump copies its ranges) once the location is confirmed, so a code-range
         * mismatch still shows what the tables hold; writes still need the full identity */
        if (loc) { pick_system(); read_blocks(st); }
        else for (int i = 0; i < N_BLOCKS; i++) st[i] = ST_UNREAD;
        verdict(idok, st);
        if (loc) guard_show();
#if WRITES
        write_level(idok, st);
        if (idok && n_blk == N_BLOCKS) {
            ps("after:\n");
            read_blocks(st);
            verdict(idok, st);
        }
        if (idok) guard_show();
#else
        if (loc) {
            for (int i = 0; i < N_DUMP; i++) dump_range(DUMP[i].name, DUMP[i].va, DUMP[i].len);
            for (int i = 0; i < n_blk; i++) dump_range(B[i]->name, B[i]->va, B[i]->len);
            for (int i = 0; i < n_live; i++) dump_range("image_page", live_pages[i], 0x1000);
            dump_sfmc_enc_timing();
        }
        dump_log("klog", KLOG_PHYS, KLOG_LEN, 0);
        /* v10: the camera core's own log lines, kept in RAM by the kernel's log module */
        dump_camlogs();
#endif
#endif
        sys_close(mem_fd);
    }
    ps("== done, bytes before this line: ");
    px(out_total + olen);
    nl();
    flush();
    sc3(NR_fsync, out_fd, 0, 0);
    sys_close(out_fd);
}
