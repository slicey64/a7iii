/* FilmSims3D: Hardware 4-channel 3D LUT + 3x3 Matrix + 8-Coef + 96-knot EC Gamma
 * Live Picker (SMOD v2 + ACTION + RLC1) for Sony A7 III (ILCE-7M3 FW 4.04).
 *
 * 100% RAM-only (zero flash / Backup.bin writes):
 * - Installs a7m3_color_hook.bin into A7 III LIRO tail RAM (CODE PA 0x04864000, SHM PA 0x04860000), only if
 *   that 32 KiB window and 64 KiB on each side hold only the (decayed) 0xAAAAAAAA boot fill (or it already holds
 *   this hook); it is never assumed free.
 * - Hooks CC_Cap VTable A (PA 0x04725618) & CC_MonLV VTable B (PA 0x04725638) after strict signature check.
 * - Ships all 56 pre-trained ZPLOOK01 hardware 3D LUT looks (Sony Creative Looks, Fuji Classic Chrome /
 *   Classic Neg / Eterna / Provia / Velvia / Astia / Reala Ace / Nostalgic Neg / Bleach Bypass,
 *   ARRI Vision / Eastman, Hasselblad HNCS, Kodak, Leica, Ricoh) + idx 0 = STOCK (OFF).
 *
 * Controls in Live View:
 * - Left / Right : previous / next 3D LUT look (real-time hardware preview + photo/video bake)
 * - Up / Down    : jump -5 / +5 looks
 * - Center       : lock look & disarm key capture (look stays active in ISP hardware)
 * - MENU         : disarm key capture & open MENU normally
 */
#include <stdint.h>
#include "zvp_color_shm.h"
#include "a7m3_color_blob.h"
#include "zvp_zplook_default_only.h"

#define FS3D_MAGIC          0x46533344u /* "FS3D" */
#define ZPLOOK_HDR_BYTES    24u
#define ZPLOOK_ENTRY_BYTES  2604u
#define ZPLOOK_COUNT        56u
#define FS3D_TOTAL_SLOTS    (ZPLOOK_COUNT + 1u) /* 0 = STOCK/OFF, 1..56 = 3D LUT looks */

/* Key event IDs, ILCE-7M3 4.04: the d-pad block is 0x62..0xa2 (suffix 2 = press, 1 = release).
 * Observed in sony-a7m3 QEMU running stock 4.04 (Enter->0x62, Up->0x72, Down->0x82, Right->0x92,
 * Left unmatched by the old table) and backed by the eMMC image: 0x...52 occurs 89 times, while
 * 0x...62/82/92/a2 occur 5-6k times each. The old table (0x52..0x92, MENU 0x102) was one row low.
 * MENU is 0x15010112 (confirmed in QEMU: menu_disarm). core.bin's post_menu_key() posts
 * 0x15010102 after an action starts; the hook retags that one post to 0x15010112. */
#define KEY_ENTER_PRESS     0x15010062u
#define KEY_ENTER_REL       0x15010061u
#define KEY_UP_PRESS        0x15010072u
#define KEY_UP_REL          0x15010071u
#define KEY_DOWN_PRESS      0x15010082u
#define KEY_DOWN_REL        0x15010081u
#define KEY_RIGHT_PRESS     0x15010092u
#define KEY_RIGHT_REL       0x15010091u
#define KEY_LEFT_PRESS      0x150100a2u
#define KEY_LEFT_REL        0x150100a1u
#define KEY_MENU_EVENT      0x15010112u
#define KEY_CORE_MENU_POST  0x15010102u

#define OSD_W               640u
#define OSD_H               480u
#define OSD_BYTES           (OSD_W * OSD_H * 2u)
#define OSD_A_PA            0x22a80000u
#define OSD_B_PA            0x22b16000u
#define BANNER_X            30u
#define BANNER_Y            38u
#define BANNER_W            580u
#define BANNER_H            28u

/* Expected A7 III 4.04 stock VTable signatures (from verified av-cam.bin disassembly) */
#define A7M3_ORIG_CAP0      0x63b0d455u
#define A7M3_ORIG_LIVE0     0x63d9a34fu
#define A7M3_ORIG_EC0       0x63e7f708u

struct fs3d_state {
    uint32_t magic;
    uint32_t armed;
    uint32_t skip_first_menu;
    uint32_t swallow_enter_rel;
    uint32_t idx;
    uint32_t osd_a;
    uint32_t osd_b;
    uint32_t hook_ready;
    uint32_t keeper;      /* 1 while the banner keeper thread runs */
    uint32_t kstack;      /* keeper thread stack (mmap'd once, 64 KiB) */
    uint32_t install_err; /* last ensure_liro_hook_installed() failure (0 = none), logged once */
    uint32_t tripped;     /* kit watchdog unhooked a changed kit: refuse (ERR 27) until the next ON */
    uint32_t idle;        /* keeper ticks (50 ms) since the last d-pad press while armed */
    uint32_t osd_pa;      /* PA of the plane osd_a draws into (log only; was osd_mapped) */
    uint32_t mode_evt;    /* first 0x11012xxx (dial position) event seen since on(); a different one = dial turned */
    uint32_t is_on;       /* between fs3d_life(1) and fs3d_life(0) */
    uint32_t kit_lock;    /* install/apply (event thread) vs. watchdog (watch thread) */
    uint32_t watch;       /* 1 while the kit watchdog thread runs */
    uint32_t wstack;      /* its stack (mmap'd once) */
    uint32_t kit_ro;      /* own read-only /dev/mem map of the kit span (guards + window), never unmapped */
    uint32_t vt_ro;       /* own read-only /dev/mem map of the vtable page, never unmapped */
    uint32_t stock_valid; /* stock_vt_a/b + stock_ec hold the firmware's tables (for unhook) */
    uint32_t trip_pa;     /* first changed word found by kit_check() */
    uint32_t own_lock;    /* own_map() busy */
    uint32_t own_pa[4];   /* own /dev/mem OSD maps: PA ... */
    uint32_t own_va[4];   /* ... and VA (0 = free slot); made once, never unmapped */
    uint32_t stock_vt_a[8];
    uint32_t stock_vt_b[24];
    uint32_t stock_ec[ZVP_COLOR_EC_DIR_CNT];
    uint32_t pe_block;    /* look held in BYPASS: Recipe Lab has a Picture Effect recipe set */
};

_Static_assert(sizeof(struct fs3d_state) <= 576, "fs3d_state must fit --bss 576 (build_film_sims_3d.py)");
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define FS3D_STATE ((volatile struct fs3d_state *)__smod_bss)

/* clone(CLONE_VM|FS|FILES|SIGHAND|THREAD|SYSVSEM) running entry() on stack_top (trampoline .S). */
extern long fs3d_spawn_thread(void (*entry)(void), uint32_t stack_top)
    __attribute__((visibility("hidden")));

/* ---------------- Freestanding syscalls & helpers ---------------- */

static long sc3(long n, long a, long b, long c) {
    register long r0 __asm__("r0") = a, r1 __asm__("r1") = b, r2 __asm__("r2") = c;
    register long r7 __asm__("r7") = n;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static long sc6(long n, long a, long b, long c, long d, long e, long f) {
    register long r0 __asm__("r0") = a, r1 __asm__("r1") = b, r2 __asm__("r2") = c,
                  r3 __asm__("r3") = d, r4 __asm__("r4") = e, r5 __asm__("r5") = f;
    register long r7 __asm__("r7") = n;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}

static uint32_t rd_le32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int16_t rd_le16s(const uint8_t *p) {
    return (int16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static void log_raw(const char *buf, int n) {
    int fd = (int)sc3(5, (long)"/tmp_bt/mods/film_sims_3d.log", 0x441, 0644);
    if (fd >= 0) {
        sc3(4, fd, (long)buf, n);
        sc3(6, fd, 0, 0);
    }
}

static void log_line(const char *tag, uint32_t v) {
    char buf[48];
    int n = 0;
    while (tag[n] && n < 24) { buf[n] = tag[n]; n++; }
    buf[n++] = ' ';
    for (int s = 28; s >= 0; s -= 4) {
        unsigned d = (v >> s) & 0xfu;
        buf[n++] = (char)(d < 10u ? '0' + d : 'a' + d - 10u);
    }
    buf[n++] = '\n';
    log_raw(buf, n);
}

/* ---------------- Physical memory (/dev/mem) access ---------------- */

static int phys_read(int fd, uint32_t pa, void *out, uint32_t len) {
    uint8_t *dst = (uint8_t *)out;
    uint32_t done = 0u;
    while (done < len) {
        uint32_t cur = pa + done;
        uint32_t page = cur & ~0xfffu;
        uint32_t off = cur - page;
        uint32_t chunk = 4096u - off;
        if (chunk > len - done) chunk = len - done;
        long m = sc6(192, 0, 4096, 1, 1, fd, (long)(page >> 12));
        if (m < 0 && m > -4096) return -1;
        const volatile uint8_t *src = (const volatile uint8_t *)(uintptr_t)(m + (long)off);
        for (uint32_t i = 0u; i < chunk; i++) dst[done + i] = src[i];
        sc3(91, m, 4096, 0);
        done += chunk;
    }
    return 0;
}

static int phys_write(int fd, uint32_t pa, const void *in, uint32_t len) {
    const uint8_t *src = (const uint8_t *)in;
    uint32_t done = 0u;
    while (done < len) {
        uint32_t cur = pa + done;
        uint32_t page = cur & ~0xfffu;
        uint32_t off = cur - page;
        uint32_t chunk = 4096u - off;
        if (chunk > len - done) chunk = len - done;
        long m = sc6(192, 0, 4096, 3, 1, fd, (long)(page >> 12));
        if (m < 0 && m > -4096) return -1;
        if (((off & 3u) == 0u) && ((chunk & 3u) == 0u)) {
            volatile uint32_t *dst32 = (volatile uint32_t *)(uintptr_t)(m + (long)off);
            uint32_t words = chunk >> 2;
            for (uint32_t i = 0u; i < words; i++) {
                dst32[i] = rd_le32(src + done + i * 4u);
            }
        } else {
            volatile uint8_t *dst8 = (volatile uint8_t *)(uintptr_t)(m + (long)off);
            for (uint32_t i = 0u; i < chunk; i++) dst8[i] = src[done + i];
        }
        __asm__ volatile("dsb" ::: "memory");
        sc3(91, m, 4096, 0);
        done += chunk;
    }
    return 0;
}

/* ---------------- A7 III 4.04 LIRO Hook Installer (100% RAM-only, idempotent) ---------------- */

/* Unused RTOS RAM on the camera holds the boot fill 0xAAAAAAAA, with a few bits decayed (QEMU leaves it zero).
 * Camera sample (HANDOFF 4.16): 256 words of 0x04850000/0x04860000/0x048a0000/0x0481c000 were all within
 * 4 bits of the fill, mostly 0->1; real data words differ in ~16 of 32 bits. A word counts as "fill" when it
 * is 0 or within FILL_MAX_BITS of 0xAAAAAAAA (camera 2026-12-07 23:56: 0x2e2298aa = 7 bits after a restart;
 * a random word passes with p ~ 2.5%, a block of real data never does). The kit window counts as
 * free only if every word of it AND of a 64 KiB guard on each side is fill: any other word refuses. */
#define RTOS_FILL      0xAAAAAAAAu
#define FILL_MAX_BITS  10u
#define KIT_GUARD      0x00010000u
static uint32_t popcount32(uint32_t v) {
    uint32_t n = 0u;
    while (v) { v &= v - 1u; n++; }
    return n;
}
static int is_fill(uint32_t w) {
    return w == 0u || popcount32(w ^ RTOS_FILL) <= FILL_MAX_BITS;
}
static int region_is_free(int mfd, uint32_t *first_nz, uint32_t *max_bits) {
    uint32_t buf[64];
    uint32_t start = ZVP_COLOR_SHM_PA - KIT_GUARD;
    uint32_t end = ZVP_COLOR_SHM_PA + ZVP_COLOR_SHM_SIZE + ZVP_COLOR_CODE_SIZE + KIT_GUARD;
    *max_bits = 0u;
    for (uint32_t pa = start; pa < end; pa += sizeof(buf)) {
        if (phys_read(mfd, pa, buf, sizeof(buf)) != 0) return -1;
        for (uint32_t i = 0u; i < 64u; i++) {
            if (!is_fill(buf[i])) { *first_nz = pa + i * 4u; return 0; }
            if (buf[i]) {
                uint32_t b = popcount32(buf[i] ^ RTOS_FILL);
                if (b > *max_bits) *max_bits = b;
            }
        }
    }
    return 1;
}

/* The CODE window holds exactly this build's hook blob. */
/* The previous kit (pack 2207c9f6 and older, no stock restore): same window, same SHM layout prefix.
 * After a power cycle (vtables stock again) it is replaced by this one instead of refusing with ERR 22. */
#define A7M3_PREV_BLOB_SIZE 2634u
#define A7M3_PREV_BLOB_FNV  0xf323daecu
static int code_is_prev(int mfd) {
    uint8_t buf[256];
    uint32_t h = 0x811c9dc5u;
    for (uint32_t off = 0u; off < A7M3_PREV_BLOB_SIZE; off += sizeof(buf)) {
        uint32_t n = A7M3_PREV_BLOB_SIZE - off;
        if (n > sizeof(buf)) n = sizeof(buf);
        if (phys_read(mfd, ZVP_COLOR_CODE_PA + off, buf, n) != 0) return -1;
        for (uint32_t i = 0u; i < n; i++) h = (h ^ buf[i]) * 0x01000193u;
    }
    return h == A7M3_PREV_BLOB_FNV;
}

static int code_is_ours(int mfd) {
    uint8_t buf[256];
    for (uint32_t off = 0u; off < A7M3_COLOR_BLOB_SIZE; off += sizeof(buf)) {
        uint32_t n = A7M3_COLOR_BLOB_SIZE - off;
        if (n > sizeof(buf)) n = sizeof(buf);
        if (phys_read(mfd, ZVP_COLOR_CODE_PA + off, buf, n) != 0) return -1;
        for (uint32_t i = 0u; i < n; i++)
            if (buf[i] != A7M3_COLOR_BLOB[off + i]) return 0;
    }
    return 1;
}

/* Read-only word sample: "dump <pa> w0 .. w7" x 8 lines (256 B) at pa & ~0xff. Nothing is written. */
static void log_words(int mfd, uint32_t pa) {
    uint32_t w[8];
    char line[5 + 9 + 8 * 9 + 1];
    pa &= ~0xffu;
    for (uint32_t row = 0u; row < 8u; row++) {
        uint32_t at = pa + row * 32u;
        if (phys_read(mfd, at, w, sizeof(w)) != 0) return;
        int n = 0;
        const char *t = "dump ";
        while (*t) line[n++] = *t++;
        for (int k = -1; k < 8; k++) {
            uint32_t v = k < 0 ? at : w[k];
            for (int sh = 28; sh >= 0; sh -= 4) {
                unsigned d = (v >> sh) & 0xfu;
                line[n++] = (char)(d < 10u ? '0' + d : 'a' + d - 10u);
            }
            line[n++] = k < 7 ? ' ' : '\n';
        }
        log_raw(line, n);
    }
}

/* ---------------- Kit watchdog (stability, 2026-12-09) ----------------
 * The kit lives in RTOS RAM that only LOOKS free (boot fill); nothing proves the RTOS never allocates there at
 * run time (e.g. in other movie modes). The RTOS calls our hook every frame, so a kit overwritten under live
 * vtables would crash the camera. While the kit is hooked, a watch thread re-checks it every second through our
 * own read-only map and unhooks (stock vtables + EC dir back) at the first sign that something else writes there:
 *   1 SHM magic gone, 2 code != this blob, 3 code tail (after the blob) no longer fill,
 *   4 SHM tail (after zvp_color_shm_t, zeroed at install) no longer zero, 5 a 64 KiB guard no longer fill.
 * Checks 3-5 also gate every re-hook. With FS3D OFF and the stock colour fully restored, it unhooks too, so the
 * RTOS runs pure stock code whenever FS3D is off. */
#define KIT_LO        (ZVP_COLOR_SHM_PA - KIT_GUARD)
#define KIT_HI        (ZVP_COLOR_CODE_PA + ZVP_COLOR_CODE_SIZE + KIT_GUARD)
#define VT_PAGE_PA    (ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_A_VA) & ~0xfffu)
#define WATCH_STACK   0x4000u
#define WATCH_POLL_NS 1000000000L
#define ERR_TRIPPED   27
#define ERR_NOT_QUIET 28

static void nap_ms(long ms) {
    long ts[2] = {ms / 1000L, (ms % 1000L) * 1000000L};
    sc3(162, (long)ts, 0, 0);
}

static uint32_t map_ro(uint32_t pa, uint32_t len) {
    int fd = (int)sc3(5, (long)"/dev/mem", 0x101000 /* O_RDONLY|O_SYNC */, 0);
    if (fd < 0) return 0u;
    long m = sc6(192, 0, (long)len, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    sc3(6, fd, 0, 0);
    return (m < 0 && m > -4096) ? 0u : (uint32_t)m;
}

static int kit_maps(volatile struct fs3d_state *s) {
    if (!s->kit_ro) s->kit_ro = map_ro(KIT_LO, KIT_HI - KIT_LO);
    if (!s->vt_ro) s->vt_ro = map_ro(VT_PAGE_PA, 0x1000u);
    return s->kit_ro && s->vt_ro;
}

static uint32_t kit_word(volatile struct fs3d_state *s, uint32_t pa) {
    return *(const volatile uint32_t *)(uintptr_t)(s->kit_ro + (pa - KIT_LO));
}

/* 0 = kit as we left it; else the first failing check (1..5), its PA in s->trip_pa. from = first check to run. */
static int kit_check(volatile struct fs3d_state *s, int from) {
    const uint32_t shm_tail = ZVP_COLOR_SHM_PA + (((uint32_t)sizeof(zvp_color_shm_t) + 3u) & ~3u);
    const uint32_t code_tail = ZVP_COLOR_CODE_PA + ((A7M3_COLOR_BLOB_SIZE + 3u) & ~3u);
    const uint32_t code_end = ZVP_COLOR_CODE_PA + ZVP_COLOR_CODE_SIZE;
    if (from <= 1 && kit_word(s, ZVP_COLOR_SHM_PA) != ZVP_COLOR_MAGIC) { s->trip_pa = ZVP_COLOR_SHM_PA; return 1; }
    if (from <= 2) {
        const volatile uint8_t *c = (const volatile uint8_t *)(uintptr_t)(s->kit_ro + (ZVP_COLOR_CODE_PA - KIT_LO));
        for (uint32_t i = 0u; i < A7M3_COLOR_BLOB_SIZE; i++)
            if (c[i] != A7M3_COLOR_BLOB[i]) { s->trip_pa = ZVP_COLOR_CODE_PA + i; return 2; }
    }
    for (uint32_t pa = code_tail; pa < code_end; pa += 4u)
        if (!is_fill(kit_word(s, pa))) { s->trip_pa = pa; return 3; }
    for (uint32_t pa = shm_tail; pa < ZVP_COLOR_SHM_PA + ZVP_COLOR_SHM_SIZE; pa += 4u)
        if (kit_word(s, pa)) { s->trip_pa = pa; return 4; }
    for (uint32_t pa = KIT_LO; pa < ZVP_COLOR_SHM_PA; pa += 4u)
        if (!is_fill(kit_word(s, pa))) { s->trip_pa = pa; return 5; }
    for (uint32_t pa = code_end; pa < KIT_HI; pa += 4u)
        if (!is_fill(kit_word(s, pa))) { s->trip_pa = pa; return 5; }
    return 0;
}

static int kit_hooked(volatile struct fs3d_state *s) {
    const zvp_color_header_t *hdr = (const zvp_color_header_t *)A7M3_COLOR_BLOB;
    const volatile uint32_t *vt = (const volatile uint32_t *)(uintptr_t)s->vt_ro;
    uint32_t a0 = vt[(ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_A_VA) & 0xfffu) / 4u];
    uint32_t b2 = vt[(ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_B_VA) & 0xfffu) / 4u + 2u];
    return a0 == hdr->cap_thunks[0] || b2 == hdr->live_thunks[0];
}

static void kit_lock(volatile struct fs3d_state *s) {
    for (int i = 0; i < 100 && __sync_lock_test_and_set(&s->kit_lock, 1u); i++) nap_ms(5);
    /* After ~0.5 s proceed anyway: never leave a key event blocked on a stuck watch thread. */
}

static void kit_unlock(volatile struct fs3d_state *s) {
    __sync_lock_release(&s->kit_lock);
}

/* Remember the firmware's tables before the first vtable write (fresh install / re-hook). */
static void save_stock(volatile struct fs3d_state *s, const uint32_t *vt_a, const uint32_t *vt_b, const uint32_t *ec) {
    for (uint32_t i = 0u; i < 8u; i++) s->stock_vt_a[i] = vt_a[i];
    for (uint32_t i = 0u; i < 24u; i++) s->stock_vt_b[i] = vt_b[i];
    for (uint32_t i = 0u; i < ZVP_COLOR_EC_DIR_CNT; i++) s->stock_ec[i] = ec[i];
    s->stock_valid = 1u;
}

/* Kit hooked by an earlier load of this mod: rebuild the stock tables from the SHM's saved originals (the exact
 * values the thunks forward to), over the current vtables for the slots we never patch. */
static void stock_from_shm(volatile struct fs3d_state *s, int mfd, const uint32_t *vt_a, const uint32_t *vt_b) {
    uint32_t oc[ZVP_COLOR_CAP_HOOK_CNT], ol[ZVP_COLOR_LIVE_HOOK_CNT], ec[ZVP_COLOR_EC_DIR_CNT];
    if (phys_read(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, orig_cap_fn), oc, sizeof(oc)) != 0 ||
        phys_read(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, orig_live_fn), ol, sizeof(ol)) != 0 ||
        phys_read(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, orig_ec_dir), ec, sizeof(ec)) != 0)
        return;
    if (oc[0] != A7M3_ORIG_CAP0 || ol[0] != A7M3_ORIG_LIVE0 || ec[0] != A7M3_ORIG_EC0) {
        log_line("stock_unknown", oc[0]);
        return;
    }
    uint32_t a[8], b[24];
    for (uint32_t i = 0u; i < 8u; i++) a[i] = vt_a[i];
    for (uint32_t i = 0u; i < 24u; i++) b[i] = vt_b[i];
    static const uint8_t a_slot[ZVP_COLOR_CAP_HOOK_CNT] = {0, 1, 2, 3, 5, 6, 7};
    for (uint32_t j = 0u; j < ZVP_COLOR_CAP_HOOK_CNT; j++) a[a_slot[j]] = oc[j];
    /* vt_b slot -> live thunk index, as the installer patches them */
    static const uint8_t b_slot[17] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16, 17, 18, 19, 21, 22};
    static const uint8_t b_thk[17]  = {10, 0, 1, 2, 2, 3, 2, 4, 4, 5, 6, 7, 8, 5, 1, 2, 9};
    for (uint32_t j = 0u; j < 17u; j++) b[b_slot[j]] = ol[b_thk[j]];
    save_stock(s, a, b, ec);
}

/* Stock vtables first (the RTOS stops calling the kit), then the stock EC dir; written twice 100 ms apart so a
 * hook call already in flight cannot leave its EC redirection behind. The kit stays in RAM, untouched. */
static int kit_unhook(volatile struct fs3d_state *s) {
    if (!s->stock_valid) { log_line("unhook_nostock", 0u); return -1; }
    int mfd = (int)sc3(5, (long)"/dev/mem", 0x101002, 0);
    if (mfd < 0) { log_line("unhook_err", (uint32_t)(-mfd)); return -1; }
    uint32_t a[8], b[24], ec[ZVP_COLOR_EC_DIR_CNT];
    for (uint32_t i = 0u; i < 8u; i++) a[i] = s->stock_vt_a[i];
    for (uint32_t i = 0u; i < 24u; i++) b[i] = s->stock_vt_b[i];
    for (uint32_t i = 0u; i < ZVP_COLOR_EC_DIR_CNT; i++) ec[i] = s->stock_ec[i];
    int rc = 0;
    for (int pass = 0; pass < 2; pass++) {
        if (phys_write(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_A_VA), a, sizeof(a)) != 0) rc = -2;
        if (phys_write(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_B_VA), b, sizeof(b)) != 0) rc = -3;
        if (phys_write(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_EC_DIR_VA), ec, sizeof(ec)) != 0) rc = -4;
        if (!pass) nap_ms(100);
    }
    sc3(6, mfd, 0, 0);
    s->hook_ready = 0u;
    if (rc) log_line("unhook_err", (uint32_t)(-rc));
    return rc;
}

/* FS3D off, mode BYPASS, EC dir back, and every coord the hook saved stock for is restored: safe to unhook. */
static int kit_clean(volatile struct fs3d_state *s) {
    const uint32_t sp = ZVP_COLOR_SHM_PA;
    if (kit_word(s, sp + __builtin_offsetof(zvp_color_shm_t, mode)) != ZVP_COLOR_MODE_BYPASS) return 0;
    if (kit_word(s, sp + __builtin_offsetof(zvp_color_shm_t, ec_dir_redirected))) return 0;
    for (uint32_t i = 0u; i < ZVP_COLOR_STOCK_SAVE_CNT; i++) {
        const volatile zvp_color_stock_save_t *ss = (const volatile zvp_color_stock_save_t *)(uintptr_t)
            (s->kit_ro + (sp - KIT_LO) + __builtin_offsetof(zvp_color_shm_t, stock_save) + i * sizeof(zvp_color_stock_save_t));
        if (ss->valid && ss->dirty) return 0;
    }
    return 1;
}

static void fs3d_watch(void) {
    volatile struct fs3d_state *s = FS3D_STATE;
    uint32_t all[2] = {0xffffffffu, 0xffffffffu};
    sc6(175, 0 /* SIG_BLOCK */, (long)all, 0, 8, 0, 0);
    for (;;) {
        nap_ms(WATCH_POLL_NS / 1000000L);
        if (__sync_lock_test_and_set(&s->kit_lock, 1u)) continue;   /* install/apply running: next round */
        int done = 0;
        if (!kit_hooked(s)) {
            done = 1;                                                /* not (or no longer) hooked: nothing to watch */
        } else {
            int why = kit_check(s, 1);
            if (why) {
                s->tripped = 1u;
                s->install_err = ERR_TRIPPED;
                kit_unhook(s);
                log_line("kit_trip", (uint32_t)why);
                log_line("kit_trip_pa", s->trip_pa);
                log_line("kit_trip_word", kit_word(s, s->trip_pa & ~3u));
                done = 1;
            } else if (!s->is_on && kit_clean(s)) {
                if (kit_unhook(s) == 0) log_line("unhooked", 0u);
                done = 1;
            }
        }
        if (done) {
            s->watch = 0u;
            __sync_synchronize();
            __sync_lock_release(&s->kit_lock);
            return;
        }
        __sync_lock_release(&s->kit_lock);
    }
}

static void watch_start(volatile struct fs3d_state *s) {
    if (!s->wstack) {
        long m = sc6(192, 0, (long)WATCH_STACK, 3 /* RW */, 0x22 /* PRIVATE|ANON */, -1, 0);
        if (m < 0 && m > -4096) { log_line("watch_nomem", (uint32_t)(-m)); return; }
        s->wstack = (uint32_t)m;
    }
    if (!__sync_bool_compare_and_swap(&s->watch, 0u, 1u)) return; /* already running */
    long tid = fs3d_spawn_thread(fs3d_watch, (s->wstack + WATCH_STACK - 16u) & ~7u);
    if (tid < 0) { s->watch = 0u; log_line("watch_err", (uint32_t)(-tid)); return; }
    log_line("watch_on", (uint32_t)tid);
}

/* Install states (checked on every call, cheap when already hooked):
 *  - SHM magic + both vtables point at our thunks         -> installed, nothing to do.
 *  - SHM magic + vtables stock + CODE == this blob        -> a camera OFF/ON warm boot restored .data
 *    (vtables, EC dir) but kept RAM: install again over our own window.
 *  - no magic + window and 64 KiB guards hold only fill (is_fill) + stock -> fresh install, then a
 *    read-back of code + header must match before any vtable is patched (else -12, vtables untouched).
 *  - anything else (foreign data in the window, unknown vtables) -> refuse, write nothing. */
static int ensure_liro_hook_installed(int mfd) {
    const zvp_color_header_t *hdr = (const zvp_color_header_t *)A7M3_COLOR_BLOB;
    volatile struct fs3d_state *s = FS3D_STATE;
    if (s->tripped) return -ERR_TRIPPED;          /* the watchdog saw the kit change: no re-hook this ON */
    if (!kit_maps(s)) return -29;                 /* no read-only view for the watchdog: do not hook */
    uint32_t shm_magic = 0u;
    if (phys_read(mfd, ZVP_COLOR_SHM_PA, &shm_magic, 4u) != 0) return -1;

    /* Read stock VTable A (8 words), VTable B (24 words), EC_DIR (72 words) */
    uint32_t vt_a[8];
    uint32_t vt_b[24];
    uint32_t ec_dir[ZVP_COLOR_EC_DIR_CNT];
    if (phys_read(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_A_VA), vt_a, sizeof(vt_a)) != 0) return -2;
    if (phys_read(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_B_VA), vt_b, sizeof(vt_b)) != 0) return -3;

    int hooked = vt_a[0] == hdr->cap_thunks[0] && vt_b[2] == hdr->live_thunks[0];
    int stock = vt_a[0] == A7M3_ORIG_CAP0 && vt_b[2] == A7M3_ORIG_LIVE0;
    if (shm_magic == ZVP_COLOR_MAGIC) {
        if (hooked) {                                 /* installed (and really this code) */
            if (code_is_ours(mfd) != 1) return -26;
            if (!s->stock_valid) stock_from_shm(s, mfd, vt_a, vt_b);
            return 0;
        }
        if (!stock) return -20;                       /* our SHM, but vtables belong to someone else */
        int ours = code_is_ours(mfd);
        if (ours < 0) return -21;
        if (!ours) {
            int prev = code_is_prev(mfd);
            if (prev != 1) return -22;                /* magic without our code: not ours to reuse */
            log_line("kit_upgrade", A7M3_PREV_BLOB_SIZE);
        }
        /* The window is about to be rewritten: only if nothing else has written around or into it. */
        int q = kit_check(s, 3);
        if (q) {
            if (s->install_err != (uint32_t)ERR_NOT_QUIET) { log_line("not_quiet", (uint32_t)q); log_line("not_quiet_pa", s->trip_pa); }
            return -ERR_NOT_QUIET;
        }
        log_line("rehook_after_warmboot", vt_a[0]);
    } else {
        if (hooked) return -23;                       /* thunks live but SHM gone: inconsistent */
        uint32_t first_nz = 0u, max_bits = 0u;
        int zero = region_is_free(mfd, &first_nz, &max_bits);
        if (zero < 0) return -24;
        if (!zero) {
            if (FS3D_STATE->install_err != 25u) {                                   /* once */
                log_line("region_busy", first_nz);
                log_words(mfd, first_nz);                 /* the first blocking data, in context */
                log_words(mfd, ZVP_COLOR_SHM_PA);         /* start of the kit window */
                log_words(mfd, 0x048a0000u);              /* middle of the tail..limit area */
                log_words(mfd, 0x0481c000u);              /* first page after `tail` */
            }
            return -25;
        }
        log_line("fill_maxbits", max_bits);
    }
    if (phys_read(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_EC_DIR_VA), ec_dir, sizeof(ec_dir)) != 0) return -4;

    /* Strict A7 III 4.04 signature verification before writing ANY byte! */
    if (vt_a[0] != A7M3_ORIG_CAP0 || vt_b[2] != A7M3_ORIG_LIVE0 || ec_dir[0] != A7M3_ORIG_EC0) {
        log_line("sig_fail_a0", vt_a[0]);
        log_line("sig_fail_b2", vt_b[2]);
        log_line("sig_fail_ec0", ec_dir[0]);
        return -5;
    }

    /* 1. Zero the 16 KiB SHM window (PA ZVP_COLOR_SHM_PA = 0x04860000) */
    {
        uint32_t zeros[64];
        for (uint32_t i = 0u; i < 64u; i++) zeros[i] = 0u;
        for (uint32_t off = 0u; off < ZVP_COLOR_SHM_SIZE; off += sizeof(zeros)) {
            if (phys_write(mfd, ZVP_COLOR_SHM_PA + off, zeros, sizeof(zeros)) != 0) return -6;
        }
    }

    /* 2. Write the LIRO hook code blob (PA ZVP_COLOR_CODE_PA = 0x04864000) */
    if (phys_write(mfd, ZVP_COLOR_CODE_PA, A7M3_COLOR_BLOB, A7M3_COLOR_BLOB_SIZE) != 0) return -7;

    /* 3. Populate orig_cap_fn[7], orig_live_fn[11], orig_ec_dir[72] in SHM */
    uint32_t orig_cap[ZVP_COLOR_CAP_HOOK_CNT] = {
        vt_a[0], vt_a[1], vt_a[2], vt_a[3], vt_a[5], vt_a[6], vt_a[7]
    };
    uint32_t orig_live[ZVP_COLOR_LIVE_HOOK_CNT] = {
        vt_b[2], vt_b[3], vt_b[4], vt_b[6], vt_b[8], vt_b[10],
        vt_b[11], vt_b[16], vt_b[17], vt_b[22], vt_b[1]
    };
    if (phys_write(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, orig_cap_fn),
                   orig_cap, sizeof(orig_cap)) != 0) return -8;
    if (phys_write(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, orig_live_fn),
                   orig_live, sizeof(orig_live)) != 0) return -9;
    if (phys_write(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, orig_ec_dir),
                   ec_dir, sizeof(ec_dir)) != 0) return -10;

    /* Publish proto_ver = 1, mode = BYPASS, magic = "ZPCL" */
    uint32_t hdr_words[5] = { ZVP_COLOR_MAGIC, ZVP_COLOR_PROTO_VER, ZVP_COLOR_MODE_BYPASS, 0u, 0u };
    if (phys_write(mfd, ZVP_COLOR_SHM_PA, hdr_words, sizeof(hdr_words)) != 0) return -11;

    /* Read back before touching any vtable: the window must hold exactly what was written. */
    {
        uint32_t back[5];
        int ok = code_is_ours(mfd);
        if (ok != 1 || phys_read(mfd, ZVP_COLOR_SHM_PA, back, sizeof(back)) != 0) {
            log_line("readback_fail", 1u);
            return -12;
        }
        for (uint32_t i = 0u; i < 5u; i++)
            if (back[i] != hdr_words[i]) { log_line("readback_fail", 2u + i); return -12; }
    }

    /* 4. Patch VTable A & VTable B to point to our LIRO thunks (stock copies kept for the watchdog) */
    save_stock(s, vt_a, vt_b, ec_dir);
    vt_a[0] = hdr->cap_thunks[0];
    vt_a[1] = hdr->cap_thunks[1];
    vt_a[2] = hdr->cap_thunks[2];
    vt_a[3] = hdr->cap_thunks[3];
    /* vt_a[4] skipped (passthrough copy helper) */
    vt_a[5] = hdr->cap_thunks[4];
    vt_a[6] = hdr->cap_thunks[5];
    vt_a[7] = hdr->cap_thunks[6];

    vt_b[1]  = hdr->live_thunks[10];
    vt_b[2]  = hdr->live_thunks[0];
    vt_b[3]  = hdr->live_thunks[1];
    vt_b[4]  = hdr->live_thunks[2];
    vt_b[5]  = hdr->live_thunks[2];
    vt_b[6]  = hdr->live_thunks[3];
    vt_b[7]  = hdr->live_thunks[2];
    vt_b[8]  = hdr->live_thunks[4];
    vt_b[9]  = hdr->live_thunks[4];
    vt_b[10] = hdr->live_thunks[5];
    vt_b[11] = hdr->live_thunks[6];
    vt_b[16] = hdr->live_thunks[7];
    vt_b[17] = hdr->live_thunks[8];
    vt_b[18] = hdr->live_thunks[5];
    vt_b[19] = hdr->live_thunks[1];
    vt_b[21] = hdr->live_thunks[2];
    vt_b[22] = hdr->live_thunks[9];

    if (phys_write(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_A_VA), vt_a, sizeof(vt_a)) != 0) return -12;
    if (phys_write(mfd, ZVP_COLOR_VMA_TO_PA(ZVP_COLOR_CC_VTABLE_B_VA), vt_b, sizeof(vt_b)) != 0) return -13;

    log_line("hook_installed", A7M3_COLOR_BLOB_SIZE);
    return 0;
}

/* Picture Effect guard (2026-12-09): the camera restarted when Picture Effect recipes were applied under a live look.
 * Recipe Lab writes '1' to /tmp_bt/mods/rl_pe while its recipe uses a Picture Effect; then no look is applied. */
static int rl_pe_active(void) {
    int fd = (int)sc3(5, (long)"/tmp_bt/mods/rl_pe", 0 /* O_RDONLY */, 0);
    if (fd < 0) return 0;
    char c = 0;
    long r = sc3(3, fd, (long)&c, 1);
    sc3(6, fd, 0, 0);
    return r == 1 && c == '1';
}

/* ---------------- Apply 3D LUT Look via Ping-Pong SHM ---------------- */

static void apply_3d_look(uint32_t idx) {
    if (idx >= FS3D_TOTAL_SLOTS) return;
    int mfd = (int)sc3(5, (long)"/dev/mem", 0x101002, 0);
    if (mfd < 0) {
        log_line("mem_open_err", (uint32_t)(-mfd));
        return;
    }
    kit_lock(FS3D_STATE);
    int irc = ensure_liro_hook_installed(mfd);
    if (irc != 0) {
        if (FS3D_STATE->install_err != (uint32_t)(-irc)) log_line("install_refused", (uint32_t)(-irc));
        FS3D_STATE->install_err = (uint32_t)(-irc);
        FS3D_STATE->hook_ready = 0u;
        kit_unlock(FS3D_STATE);
        sc3(6, mfd, 0, 0);
        return;
    }
    FS3D_STATE->install_err = 0u;
    FS3D_STATE->hook_ready = 1u;
    watch_start(FS3D_STATE);

    uint32_t pe = idx != 0u && rl_pe_active();
    if (pe && !FS3D_STATE->pe_block) log_line("pe_block", idx);
    FS3D_STATE->pe_block = pe;
    if (idx == 0u || pe) {
        /* Bypass -> LIRO hook cleanly restores stock EC_DIR, 3x3 matrix, coef8, and 3D LUT; the watchdog then
         * unhooks once that is done (when FS3D is off). */
        uint32_t mode = ZVP_COLOR_MODE_BYPASS;
        phys_write(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, mode), &mode, 4u);
        kit_unlock(FS3D_STATE);
        sc3(6, mfd, 0, 0);
        return;
    }

    const uint8_t *e = g_zvp_zplook_default_blob + ZPLOOK_HDR_BYTES + (idx - 1u) * ZPLOOK_ENTRY_BYTES;

    uint32_t cur_bank = 0u, cur_gen = 0u;
    phys_read(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, active_bank), &cur_bank, 4u);
    phys_read(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, generation), &cur_gen, 4u);
    uint32_t next_bank = (cur_bank ^ 1u) & 1u;
    uint32_t next_gen = cur_gen + 1u;
    if (next_gen == 0u) next_gen = 1u;

    zvp_color_bank_t bank;
    {
        uint8_t *bp = (uint8_t *)&bank;
        for (uint32_t i = 0u; i < sizeof(bank); i++) bp[i] = 0u;
    }
    bank.generation = next_gen;
    bank.ch_mask = rd_le32(e + 112u);
    /* Force live LUT write on bank switch; disable dyn_chroma until 6500K ref is calibrated on A7 III */
    bank.flags = (rd_le32(e + 116u) & ~ZVP_COLOR_FLAG_DYN_CHROMA) | ZVP_COLOR_FLAG_FORCE_LUT_WRITE;

    for (uint32_t i = 0u; i < 9u; i++) {
        bank.photo_mat3x3[i] = rd_le16s(e + 120u + i * 2u);
        bank.live_mat3x3[i]  = rd_le16s(e + 138u + i * 2u);
    }
    for (uint32_t i = 0u; i < 8u; i++) {
        bank.photo_coef8[i] = rd_le16s(e + 156u + i * 2u);
        bank.live_coef8[i]  = rd_le16s(e + 172u + i * 2u);
    }
    bank.lut_blend_y   = e[188];
    bank.lut_blend_c   = e[189];
    bank.lut_mode_flag = e[190];
    bank.reserved0     = 0u;

    for (uint32_t i = 0u; i < 405u; i++) {
        bank.lut3d_hw[i] = rd_le32(e + 192u + i * 4u);
    }

    /* Convert ZPLOOK01 uint32_t y[96] + uint8_t exps[9] -> A7 III 4.04 uint16_t[109] (bit_depth=7) */
    for (uint32_t i = 0u; i < 96u; i++) {
        uint32_t y0 = rd_le32(e + 1812u + i * 4u);
        uint32_t y1 = rd_le32(e + 2196u + i * 4u);
        bank.ec_rec_sub0.y[i] = (uint16_t)(y0 > 65535u ? 65535u : y0);
        bank.ec_rec_sub1.y[i] = (uint16_t)(y1 > 65535u ? 65535u : y1);
    }
    for (uint32_t i = 0u; i < 9u; i++) {
        bank.ec_rec_sub0.exps[i] = (uint16_t)e[2580u + i];
        bank.ec_rec_sub1.exps[i] = (uint16_t)e[2589u + i];
    }
    bank.ec_rec_sub0.bit_depth = 7u;
    bank.ec_rec_sub0.flag0     = 0u;
    bank.ec_rec_sub0.flag1     = 1u;
    bank.ec_rec_sub0.flag2     = 1u;

    bank.ec_rec_sub1.bit_depth = 7u;
    bank.ec_rec_sub1.flag0     = 0u;
    bank.ec_rec_sub1.flag1     = 0u;
    bank.ec_rec_sub1.flag2     = 1u;

    uint32_t bank_pa = ZVP_COLOR_SHM_PA +
                       __builtin_offsetof(zvp_color_shm_t, banks) +
                       next_bank * (uint32_t)sizeof(zvp_color_bank_t);
    phys_write(mfd, bank_pa, &bank, sizeof(bank));

    /* Atomically flip active_bank, generation, and mode = ACTIVE */
    uint32_t ctrl[3] = { ZVP_COLOR_MODE_ACTIVE, next_bank, next_gen };
    phys_write(mfd, ZVP_COLOR_SHM_PA + __builtin_offsetof(zvp_color_shm_t, mode), ctrl, sizeof(ctrl));
    kit_unlock(FS3D_STATE);
    sc3(6, mfd, 0, 0);
}

/* ---------------- OSD banner (A7 III 4.04 640x480 RGBA4444) ---------------- */

static uint32_t parse_hex(const char *p, int *len) {
    uint32_t v = 0;
    int i = 0;
    for (;;) {
        char c = p[i];
        uint32_t d;
        if (c >= '0' && c <= '9') d = (uint32_t)(c - '0');
        else if (c >= 'a' && c <= 'f') d = (uint32_t)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') d = (uint32_t)(c - 'A' + 10);
        else break;
        v = (v << 4) | d;
        i++;
    }
    *len = i;
    return v;
}

/* Movie mode (camera 2026-12-08, see Recipe Lab): im.elf drops its /dev/stream maps of the photo planes and maps
 * one 640x480x2 plane from /dev/mem at PA 0xfe33a000. A writable /dev/mem map of exactly OSD_BYTES at an offset in
 * the 0xfe000000 display area is that plane; the banner goes there alone. */
#define MOVIE_OSD_PA_MIN 0xfe000000u

/* Stability (2026-12-09): the banner is ALWAYS drawn through our own /dev/mem maps of the plane's PA, made once per
 * PA and never unmapped; im.elf's views (which the camera unmaps on mode/menu changes) are only read in
 * /proc/self/maps to learn which plane is shown. A draw can at worst land in a plane that is not shown, never fault. */
#define OWN_MAX 4
#define DEV_MEM    0u
#define DEV_STREAM 1u

static int path_has(const char *line, const char *dev) {
    for (int q = 0; line[q]; q++) {
        int k = 0;
        while (dev[k] && line[q + k] == dev[k]) k++;
        if (!dev[k]) return 1;
    }
    return 0;
}

/* Own map of one plane through the SAME device the camera maps it from: the photo planes are offsets of
 * /dev/stream (camera 2026-12-09: a /dev/mem map of PA 0x22a80000 is NOT the shown plane, no banner in photo),
 * the movie plane is /dev/mem PA 0xfe33a000. Made once per (device, offset) and never unmapped. */
static uint32_t own_map(volatile struct fs3d_state *s, uint32_t pa, uint32_t dev) {
    uint32_t key = pa | dev;
    for (int i = 0; i < OWN_MAX; i++)
        if (s->own_va[i] && s->own_pa[i] == key) return s->own_va[i];
    if (__sync_lock_test_and_set(&s->own_lock, 1u)) return 0u;
    uint32_t va = 0u;
    int slot = -1;
    for (int i = 0; i < OWN_MAX; i++) {
        if (s->own_va[i] && s->own_pa[i] == key) { va = s->own_va[i]; break; }
        if (!s->own_va[i] && slot < 0) slot = i;
    }
    if (!va && slot >= 0) {
        int fd = dev == DEV_STREAM ? (int)sc3(5, (long)"/dev/stream", 0x2 /* O_RDWR, as im.elf */, 0)
                                   : (int)sc3(5, (long)"/dev/mem", 0x101002 /* O_RDWR|O_SYNC */, 0);
        if (fd >= 0) {
            long m = sc6(192, 0, (long)OSD_BYTES, 3, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
            sc3(6, fd, 0, 0);
            if (!(m < 0 && m > -4096) && m) {
                s->own_pa[slot] = key;
                __sync_synchronize();
                s->own_va[slot] = (uint32_t)m;
                va = (uint32_t)m;
            } else {
                log_line(dev == DEV_STREAM ? "own_map_err_s" : "own_map_err", (uint32_t)(-m));
            }
        } else {
            log_line(dev == DEV_STREAM ? "own_open_err_s" : "own_open_err", (uint32_t)(-fd));
        }
    }
    __sync_lock_release(&s->own_lock);
    return va;
}

static int own_va_is(uint32_t addr) {
    volatile struct fs3d_state *s = FS3D_STATE;
    for (int i = 0; i < OWN_MAX; i++)
        if (s->own_va[i] && s->own_va[i] == addr) return 1;
    return 0;
}

/* What the camera maps right now (read only, never written through): the movie plane, and the views of the
 * two photo planes (VA + device). */
struct osd_seen { uint32_t movie_pa, a_va, a_dev, b_va, b_dev; };

static void scan_osd_views(struct osd_seen *v) {
    v->movie_pa = v->a_va = v->a_dev = v->b_va = v->b_dev = 0u;
    int fd = (int)sc3(5, (long)"/proc/self/maps", 0, 0);
    if (fd < 0) return;
    char buf[2048];
    int fill = 0;
    for (;;) {
        int r = (int)sc3(3, fd, (long)(buf + fill), (long)(sizeof(buf) - 1u - (unsigned)fill));
        if (r <= 0) break;
        fill += r;
        buf[fill] = '\0';
        int pos = 0;
        for (int i = 0; i < fill; i++) {
            if (buf[i] != '\n') continue;
            buf[i] = '\0';
            const char *line = buf + pos;
            int n1 = 0;
            uint32_t lo = parse_hex(line, &n1);
            if (n1 > 0 && line[n1] == '-') {
                /* "lo-hi perms offset dev inode path" */
                int nh = 0, no = 0;
                uint32_t hi = parse_hex(line + n1 + 1, &nh);
                int k = n1 + 1 + nh;
                while (line[k] == ' ') k++;
                int kp = k;                                       /* perms */
                while (line[k] && line[k] != ' ') k++;
                while (line[k] == ' ') k++;
                uint32_t off = parse_hex(line + k, &no);
                int is_mem = path_has(line + k, "/dev/mem");
                int is_stream = path_has(line + k, "/dev/stream");
                int rw = line[kp] == 'r' && line[kp + 1] == 'w';
                if (rw && hi - lo == OSD_BYTES && (is_mem || is_stream)) {
                    if (is_mem && off >= MOVIE_OSD_PA_MIN) v->movie_pa = off;
                    if (off == OSD_A_PA) { v->a_va = lo; v->a_dev = is_stream ? DEV_STREAM : DEV_MEM; }
                    if (off == OSD_B_PA) { v->b_va = lo; v->b_dev = is_stream ? DEV_STREAM : DEV_MEM; }
                }
            }
            pos = i + 1;
        }
        if (pos == 0 && fill == (int)sizeof(buf) - 1) fill = 0;
        else {
            int rem = fill - pos;
            for (int i = 0; i < rem; i++) buf[i] = buf[pos + i];
            fill = rem;
        }
    }
    sc3(6, fd, 0, 0);
}

/* Banner target: the movie plane if the camera shows it (our own /dev/mem map, never unmapped), else the photo
 * planes through the camera's own views (none mapped = no banner), msync-checked before every use. */
static void find_osd_maps(volatile struct fs3d_state *s, int log) {
    struct osd_seen v;
    scan_osd_views(&v);
    if (v.movie_pa) {
        s->osd_b = 0u;
        s->osd_a = own_map(s, v.movie_pa, DEV_MEM);
        s->osd_pa = v.movie_pa;
        if (log) log_line("osd_movie", v.movie_pa);
        return;
    }
    /* Photo: the camera's own views (camera 2026-12-09: neither a /dev/mem map of PA 0x22a80000 nor our own
     * /dev/stream map of that offset is the shown plane; only im.elf's view is). Checked before each use (osd_ok). */
    s->osd_a = v.a_va;
    s->osd_b = v.b_va;
    s->osd_pa = v.a_va ? (OSD_A_PA | v.a_dev) : 0u;   /* bit 0 = /dev/stream */
}

/* Own maps never go away; a borrowed camera view is msync-checked (-ENOMEM = no longer mapped) before each use. */
static int osd_ok(uint32_t addr) {
    if (!addr) return 0;
    if (own_va_is(addr)) return 1;
    uint32_t lo = (addr + BANNER_Y * OSD_W * 2u) & ~0xfffu;
    uint32_t hi = (addr + (BANNER_Y + BANNER_H) * OSD_W * 2u - 1u) & ~0xfffu;
    return sc3(144, (long)lo, (long)(hi - lo + 0x1000u), 1 /* MS_ASYNC */) != -12;
}


static const uint8_t *glyph5x7(char c) {
    if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
    static const uint8_t g_space[5]  = {0x00,0x00,0x00,0x00,0x00};
    static const uint8_t g_lparen[5] = {0x00,0x1c,0x22,0x41,0x00};
    static const uint8_t g_rparen[5] = {0x00,0x41,0x22,0x1c,0x00};
    static const uint8_t g_lbrack[5] = {0x00,0x7f,0x41,0x41,0x00};
    static const uint8_t g_rbrack[5] = {0x00,0x41,0x41,0x7f,0x00};
    static const uint8_t g_slash[5]  = {0x20,0x10,0x08,0x04,0x02};
    static const uint8_t g_dash[5]   = {0x08,0x08,0x08,0x08,0x08};
    static const uint8_t g_plus[5]   = {0x08,0x08,0x3e,0x08,0x08};
    static const uint8_t g_under[5]  = {0x40,0x40,0x40,0x40,0x40};
    static const uint8_t g_lt[5]     = {0x08,0x14,0x22,0x41,0x00};
    static const uint8_t g_gt[5]     = {0x41,0x22,0x14,0x08,0x00};
    static const uint8_t g_digits[10][5] = {
        {0x3e,0x51,0x49,0x45,0x3e}, {0x00,0x42,0x7f,0x40,0x00},
        {0x42,0x61,0x51,0x49,0x46}, {0x21,0x41,0x45,0x4b,0x31},
        {0x18,0x14,0x12,0x7f,0x10}, {0x27,0x45,0x45,0x45,0x39},
        {0x3c,0x4a,0x49,0x49,0x30}, {0x01,0x71,0x09,0x05,0x03},
        {0x36,0x49,0x49,0x49,0x36}, {0x06,0x49,0x49,0x29,0x1e},
    };
    static const uint8_t g_alpha[26][5] = {
        {0x7e,0x11,0x11,0x11,0x7e}, {0x7f,0x49,0x49,0x49,0x36},
        {0x3e,0x41,0x41,0x41,0x22}, {0x7f,0x41,0x41,0x22,0x1c},
        {0x7f,0x49,0x49,0x49,0x41}, {0x7f,0x09,0x09,0x09,0x01},
        {0x3e,0x41,0x49,0x49,0x7a}, {0x7f,0x08,0x08,0x08,0x7f},
        {0x00,0x41,0x7f,0x41,0x00}, {0x20,0x40,0x41,0x3f,0x01},
        {0x7f,0x08,0x14,0x22,0x41}, {0x7f,0x40,0x40,0x40,0x40},
        {0x7f,0x02,0x0c,0x02,0x7f}, {0x7f,0x04,0x08,0x10,0x7f},
        {0x3e,0x41,0x41,0x41,0x3e}, {0x7f,0x09,0x09,0x09,0x06},
        {0x3e,0x41,0x51,0x21,0x5e}, {0x7f,0x09,0x19,0x29,0x46},
        {0x46,0x49,0x49,0x49,0x31}, {0x01,0x01,0x7f,0x01,0x01},
        {0x3f,0x40,0x40,0x40,0x3f}, {0x1f,0x20,0x40,0x20,0x1f},
        {0x3f,0x40,0x38,0x40,0x3f}, {0x63,0x14,0x08,0x14,0x63},
        {0x07,0x08,0x70,0x08,0x07}, {0x61,0x51,0x49,0x45,0x43},
    };
    if (c >= 'A' && c <= 'Z') return g_alpha[c - 'A'];
    if (c >= '0' && c <= '9') return g_digits[c - '0'];
    if (c == '(') return g_lparen;
    if (c == ')') return g_rparen;
    if (c == '[') return g_lbrack;
    if (c == ']') return g_rbrack;
    if (c == '/') return g_slash;
    if (c == '-') return g_dash;
    if (c == '+') return g_plus;
    if (c == '_') return g_under;
    if (c == '<') return g_lt;
    if (c == '>') return g_gt;
    return g_space;
}

static void draw_char_2x(volatile uint16_t *fb, uint32_t x, uint32_t y, char c, uint16_t col) {
    const uint8_t *g = glyph5x7(c);
    for (uint32_t cx = 0; cx < 5u; cx++) {
        uint8_t bits = g[cx];
        for (uint32_t ry = 0; ry < 7u; ry++) {
            if (!((bits >> ry) & 1u)) continue;
            uint32_t px = x + cx * 2u;
            uint32_t py = y + ry * 2u;
            fb[py * OSD_W + px] = col;
            fb[py * OSD_W + px + 1u] = col;
            fb[(py + 1u) * OSD_W + px] = col;
            fb[(py + 1u) * OSD_W + px + 1u] = col;
        }
    }
}

static void render_banner_to(uint32_t addr, const char *text, int clear) {
    if (!osd_ok(addr)) return;
    volatile uint16_t *fb = (volatile uint16_t *)addr;
    for (uint32_t y = BANNER_Y; y < BANNER_Y + BANNER_H; y++) {
        for (uint32_t x = BANNER_X; x < BANNER_X + BANNER_W; x++) {
            uint16_t c = 0x0000u;
            if (!clear) {
                int border = (y == BANNER_Y || y == BANNER_Y + BANNER_H - 1u ||
                              x == BANNER_X || x == BANNER_X + BANNER_W - 1u);
                c = border ? 0x2cfcu : 0x112cu; /* Cyan-teal accent border for 3D LUT mode */
            }
            fb[y * OSD_W + x] = c;
        }
    }
    if (clear) return;
    uint32_t len = 0;
    while (text[len]) len++;
    uint32_t tw = len * 12u;
    uint32_t sx = BANNER_X + (BANNER_W > tw ? (BANNER_W - tw) / 2u : 4u);
    uint32_t sy = BANNER_Y + 7u;
    for (uint32_t i = 0; i < len && sx + 10u < BANNER_X + BANNER_W; i++, sx += 12u) {
        uint16_t col = (text[i] == '<' || text[i] == '>' || text[i] == '[' || text[i] == ']') ? 0x2cfcu : 0xffffu;
        draw_char_2x(fb, sx, sy, text[i], col);
    }
}

static int append_uint(char *buf, int n, uint32_t v) {
    char tmp[10];
    int k = 0;
    do {
        uint32_t q = 0;
        while (v >= 10u) { v -= 10u; q++; }
        tmp[k++] = (char)('0' + (int)v);
        v = q;
    } while (v && k < 10);
    while (k > 0) buf[n++] = tmp[--k];
    return n;
}

static void draw_banner(volatile struct fs3d_state *s) {
    if (s->idx >= FS3D_TOTAL_SLOTS) return;
    const char *name = "STOCK (OFF)";
    if (s->idx > 0u) {
        const uint8_t *e = g_zvp_zplook_default_blob + ZPLOOK_HDR_BYTES + (s->idx - 1u) * ZPLOOK_ENTRY_BYTES;
        name = (const char *)(e + 32u);
    }
    char msg[52];
    int n = 0;
    msg[n++] = '<'; msg[n++] = ' ';
    msg[n++] = '['; msg[n++] = '3'; msg[n++] = 'D'; msg[n++] = ' ';
    msg[n++] = 'L'; msg[n++] = 'U'; msg[n++] = 'T'; msg[n++] = ']'; msg[n++] = ' ';
    for (int i = 0; name[i] && n < 36; i++) msg[n++] = name[i];
    msg[n++] = ' '; msg[n++] = '(';
    n = append_uint(msg, n, s->idx);
    msg[n++] = '/';
    n = append_uint(msg, n, ZPLOOK_COUNT);
    msg[n++] = ')'; msg[n++] = ' '; msg[n++] = '>';
    msg[n] = '\0';
    if (s->pe_block && !s->install_err) {
        const char *t = "[3D LUT] OFF - PICTURE EFFECT ON";
        n = 0;
        for (int i = 0; t[i]; i++) msg[n++] = t[i];
        msg[n] = '\0';
    }
    if (s->install_err) {
        /* Hook refused (RTOS RAM in use or foreign vtables): looks are NOT applied. */
        const char *t = "[3D LUT] NOT INSTALLED (ERR ";
        n = 0;
        for (int i = 0; t[i]; i++) msg[n++] = t[i];
        n = append_uint(msg, n, s->install_err);
        msg[n++] = ')';
        msg[n] = '\0';
    }
    render_banner_to(s->osd_a, msg, 0);
    render_banner_to(s->osd_b, msg, 0);
}

static void clear_banner(volatile struct fs3d_state *s) {
    render_banner_to(s->osd_a, "", 1);
    render_banner_to(s->osd_b, "", 1);
}

/* ---------------- Banner keeper thread ----------------
 * On the shooting screen the camera repaints its OSD plane a few seconds after every key
 * (measured in QEMU on 4.04: the banner survives ~2-3 s at 0x22a80000, then is wiped), so a
 * banner drawn only from the key handler disappears. While armed, a small thread checks six
 * border pixels every 50 ms and redraws the banner only when the camera has painted over it.
 * It exits as soon as the mod is disarmed (lock, MENU, OFF); off() waits for it. */
#define KEEPER_STACK    0x10000u
#define KEEPER_POLL_NS  50000000L

static int banner_intact(uint32_t addr) {
    if (!osd_ok(addr)) return 1;
    volatile const uint16_t *fb = (volatile const uint16_t *)addr;
    const uint32_t x0 = BANNER_X, x1 = BANNER_X + BANNER_W - 1u, xm = BANNER_X + BANNER_W / 2u;
    const uint32_t y0 = BANNER_Y, y1 = BANNER_Y + BANNER_H - 1u;
    return fb[y0 * OSD_W + x0] == 0x2cfcu && fb[y0 * OSD_W + x1] == 0x2cfcu &&
           fb[y1 * OSD_W + x0] == 0x2cfcu && fb[y1 * OSD_W + x1] == 0x2cfcu &&
           fb[y0 * OSD_W + xm] == 0x2cfcu && fb[y1 * OSD_W + xm] == 0x2cfcu;
}

/* Auto-lock: while armed, a key press the mod does not use, or AUTOLOCK_TICKS keeper ticks (~10 s) without a
 * d-pad press, locks the current look (same as Enter: banner off, look kept). The armed state crashed the
 * camera in M mode (HANDOFF 4.17); locked never did. */
#define AUTOLOCK_TICKS 200u
static void auto_lock(volatile struct fs3d_state *s, const char *why, uint32_t v) {
    if (!s->armed) return;
    s->armed = 0u;
    s->skip_first_menu = 0u;
    clear_banner(s);
    log_line(why, v);
}

static int keeper_should_run(volatile struct fs3d_state *s) {
    return s->magic == FS3D_MAGIC && s->armed;
}

static void fs3d_keeper(void) {
    volatile struct fs3d_state *s = FS3D_STATE;
    uint32_t all[2] = {0xffffffffu, 0xffffffffu};
    sc6(175, 0 /* SIG_BLOCK */, (long)all, 0, 8, 0, 0); /* process signals never land on this thread */
    for (;;) {
        while (keeper_should_run(s)) {
            if (!banner_intact(s->osd_a) || !banner_intact(s->osd_b)) {
                draw_banner(s);
                if (!keeper_should_run(s)) clear_banner(s); /* disarmed while drawing */
            }
            long ts[2] = {0, KEEPER_POLL_NS};
            sc3(162, (long)ts, 0, 0);
            if (keeper_should_run(s)) {
                ++s->idle;
                if (s->idle >= AUTOLOCK_TICKS) auto_lock(s, "autolock_idle", s->idx);
            }
        }
        s->keeper = 0u;
        __sync_synchronize();
        /* Re-armed between the loop test and the store above: keep running unless a new keeper took over. */
        if (!keeper_should_run(s) || !__sync_bool_compare_and_swap(&s->keeper, 0u, 1u)) break;
    }
}

static void keeper_start(volatile struct fs3d_state *s) {
    if (!s->osd_a && !s->osd_b) return;
    if (!s->kstack) {
        long m = sc6(192, 0, (long)KEEPER_STACK, 3 /* RW */, 0x22 /* PRIVATE|ANON */, -1, 0);
        if (m < 0 && m > -4096) { log_line("keeper_nomem", (uint32_t)(-m)); return; }
        s->kstack = (uint32_t)m;
    }
    if (!__sync_bool_compare_and_swap(&s->keeper, 0u, 1u)) return; /* already running */
    long tid = fs3d_spawn_thread(fs3d_keeper, (s->kstack + KEEPER_STACK - 16u) & ~7u);
    if (tid < 0) { s->keeper = 0u; log_line("keeper_err", (uint32_t)(-tid)); return; }
    log_line("keeper_on", (uint32_t)tid);
}

static void keeper_wait(volatile struct fs3d_state *s) {
    for (int i = 0; i < 40 && s->keeper; i++) {   /* <= 400 ms; the thread polls every 50 ms */
        long ts[2] = {0, 10000000L};
        sc3(162, (long)ts, 0, 0);
    }
}

/* ---------------- EventManager::push hook & lifecycle ---------------- */

/* Key filter, called by fs3d_hook_entry (trampoline .S) from inside EventManager::push at +0x14.
 * Returns 1 to swallow the event (push returns 0 without queueing it), 0 to let push continue. */
uint32_t fs3d_event_filter(void *ev) {
    volatile struct fs3d_state *s = FS3D_STATE;
    if (s->magic == FS3D_MAGIC && ev) {
        uint32_t id = *(const volatile uint32_t *)((uintptr_t)ev + 4u);
        if (!s->armed) {
            if (s->swallow_enter_rel && id == KEY_ENTER_REL) {
                s->swallow_enter_rel = 0u;
                return 1u;
            }
            return 0u;
        }
        if ((id & 0xfffff000u) == 0x11012000u) {
            /* Mode dial (camera log 2026-12-07): every arm posts one 0x11012xxx (M: 0x11012002); turning the
             * dial posts a different one right after 0x15070050. Switching to movie while armed restarted
             * the camera, so a changed dial position locks at once. */
            if (!s->mode_evt) s->mode_evt = id;
            else if (id != s->mode_evt) auto_lock(s, "autolock_dial", id);
        } else if (id == 0x15070050u) {
            /* First event of a mode-dial turn, before the 0x11012xxx position event. */
            auto_lock(s, "autolock_dial", id);
        }
        if (!s->armed) return 0u;
        if (id == KEY_LEFT_PRESS || id == KEY_RIGHT_PRESS || id == KEY_UP_PRESS || id == KEY_DOWN_PRESS)
            s->idle = 0u;
        if (id == KEY_CORE_MENU_POST) {
            /* core.bin posts 0x15010102 right after starting the action to close MENU, but the
             * A7 III 4.04 MENU key is 0x15010112. Retag only that first post (skip_first_menu is
             * set by on() and the core posts synchronously after it); later 0x15010102 events are
             * some other real input and pass through untouched. Never a disarm. */
            if (s->skip_first_menu) {
                *(volatile uint32_t *)((uintptr_t)ev + 4u) = KEY_MENU_EVENT;
                log_line("menu_close", s->idx);
            }
            s->skip_first_menu = 0u;
            return 0u;
        }
        if (id == KEY_MENU_EVENT) {
            s->skip_first_menu = 0u;
            s->armed = 0u;
            clear_banner(s);
            log_line("menu_disarm", s->idx);
            return 0u;
        }
        if (id == KEY_LEFT_PRESS) {
            s->skip_first_menu = 0u;
            s->idx = (s->idx == 0u) ? (FS3D_TOTAL_SLOTS - 1u) : (s->idx - 1u);
            apply_3d_look(s->idx);
            draw_banner(s);
            log_line("look", s->idx);
            return 1u;
        }
        if (id == KEY_RIGHT_PRESS) {
            s->skip_first_menu = 0u;
            s->idx = (s->idx + 1u >= FS3D_TOTAL_SLOTS) ? 0u : (s->idx + 1u);
            apply_3d_look(s->idx);
            draw_banner(s);
            log_line("look", s->idx);
            return 1u;
        }
        if (id == KEY_UP_PRESS) {
            s->skip_first_menu = 0u;
            s->idx = (s->idx >= 5u) ? (s->idx - 5u) : (FS3D_TOTAL_SLOTS - 5u + s->idx);
            apply_3d_look(s->idx);
            draw_banner(s);
            log_line("look_jump", s->idx);
            return 1u;
        }
        if (id == KEY_DOWN_PRESS) {
            s->skip_first_menu = 0u;
            s->idx = (s->idx + 5u) % FS3D_TOTAL_SLOTS;
            apply_3d_look(s->idx);
            draw_banner(s);
            log_line("look_jump", s->idx);
            return 1u;
        }
        if (id == KEY_LEFT_REL || id == KEY_RIGHT_REL ||
            id == KEY_UP_REL || id == KEY_DOWN_REL) {
            return 1u;
        }
        if (id == KEY_ENTER_PRESS) {
            s->armed = 0u;
            s->swallow_enter_rel = 1u;
            clear_banner(s);
            log_line("lock", s->idx);
            return 1u;
        }
        if (id == 0x15070300u || id == 0x15070190u) {
            draw_banner(s);
        }
        if ((id & 0xffff000fu) == 0x15010002u) {
            /* Any other key press while armed (dials, shutter, REC, other buttons): lock and pass it on. */
            auto_lock(s, "autolock_key", id);
        }
    }
    return 0u;
}

void fs3d_life(int on) {
    volatile struct fs3d_state *s = FS3D_STATE;
    if (!on) {
        uint32_t was_armed = s->armed;
        s->armed = 0u;
        s->is_on = 0u;
        __sync_synchronize();
        apply_3d_look(0u); /* Clean bypass when toggled OFF in menu; the watchdog unhooks once stock is back */
        keeper_wait(s);
        if (was_armed) {
            /* Locked mods already cleared their banner; only an armed one draws, and then re-finds which
             * plane is shown (always through our own maps). */
            find_osd_maps(s, 0);
            clear_banner(s);
        }
        log_line("fs3d_off", was_armed);
        return;
    }
    /* Default to ClassicChrome (idx 16 in default_blob: 0=off, 1..12=M2_*, 13=Provia, 14=Velvia, 15=Astia, 16=ClassicChrome) */
    uint32_t init_idx = (s->magic == FS3D_MAGIC && s->idx < FS3D_TOTAL_SLOTS) ? s->idx : 16u;
    s->magic = 0u;
    __sync_synchronize();
    s->armed = 1u;
    s->skip_first_menu = 1u;
    s->swallow_enter_rel = 0u;
    s->idx = init_idx;
    s->idle = 0u;
    s->mode_evt = 0u;
    s->tripped = 0u;      /* a new ON may re-hook, but only through the full install / quiet checks */
    s->is_on = 1u;
    find_osd_maps(s, 1);
    log_line("osd", s->osd_a);       /* own /dev/mem map of the shown plane (0 = none) */
    log_line("osd_pa", s->osd_pa);
    apply_3d_look(s->idx);
    draw_banner(s);
    __sync_synchronize();
    s->magic = FS3D_MAGIC;
    __sync_synchronize();
    keeper_start(s);
    log_line("fs3d_on", (s->idx << 16) | (s->hook_ready ? 1u : 0u));
    __sync_synchronize();
}
