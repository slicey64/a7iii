/*
 * ModsUI (SMOD v2, auto-on): Modern 60 FPS animated & touch-enabled Mods menu for Sony ILCE-7M3 FW 4.04.
 *
 * Preserves Sony's stock top tab bar (y = 0..65) untouched and renders a modern dark card UI
 * across y = 66..479 on a native 640x480 RGBA4444 OSD A/B canvas
 * whenever Sony's menu is on Tab 7 (Mods).
 *
 * Architecture:
 *   - Hooks InfraInput::SendAttachEvent (libObj.so + 0x883c7c, ILCE-7M3 FW 4.04). Zero conflict with
 *     MenuTouchFull (which hooks ux::wgtsys touch press/release).
 *   - Discovers OSD A/B (/dev/stream PA 0x22A80000 / 0x22B16000) and MlUiApi (via libtestcmd.so
 *     shim slot) dynamically from /proc/self/maps.
 *   - Single-owner render thread (generation-guarded) runs a 60 FPS Q8.8 fixed-point animation
 *     engine with dirty-scanline OSD writes and zero-work idle sleep when not on Tab 7.
 *   - Build rules: -mgeneral-regs-only, -fpie, zero absolute relocations, zero VFP/NEON,
 *     zero libgcc div/memcpy/memset helpers.
 */
#include <stdint.h>
#include "../mlv2_v6/mlv2.h"
#include "modsui_font.h"
#include "mods_ui_layout.h"

#define W            MUI_W
#define PW           MUI_W
#define H            MUI_H
#define CONTENT_Y0   MUI_CONTENT_Y0 /* Sony stock tab bar occupies y = 0..65 */
#define OSD_A_PA    0x22a80000u /* A7 III FW 4.04 /dev/stream offsets */
#define OSD_B_PA    0x22b16000u
#define SHIM_OFF    0x2800u      /* libtestcmd.so reference-layout cave */

/* A7 III key event IDs:
 * - InfraInput::SendAttachEvent may deliver base codes (0x...0) with status in e[2]
 *   (1=press, 2=hold, 0=release), while EventManager uses suffixed IDs (+2 press, +1 release,
 *   +0xa/+0xb wheel/dial ticks). Accept both encodings cleanly. */
#define KEY_CENTER_BASE    0x15010060u
#define KEY_UP_BASE        0x15010070u
#define KEY_DOWN_BASE      0x15010080u
#define KEY_RIGHT_BASE     0x15010090u
#define KEY_LEFT_BASE      0x150100a0u
#define KEY_MENU_BASE      0x15010110u
#define KEY_MOVIE_BASE     0x15010050u /* KEY_TACT_STARTSTOP on ILCE-7M3 */
#define KEY_SHUTTER_BASE   0x15040010u
#define KEY_DIAL2_BASE     0x15070030u /* front/rear dial */
#define KEY_DIAL1_BASE     0x15070040u /* top/main dial */
#define KEY_MODEDIAL_BASE  0x15070050u
#define KEY_WHEEL_BASE     0x150701d0u /* rear control wheel */

/* Observed in pinned A7 III event/code data. Their precise physical meanings are not inferred here. */
#define TP_CODE_MAIN 0x11013001u
#define TP_CODE_A    0x000f69b5u
#define TP_CODE_B    0x000f69b6u
#define TP_CODE_C    0x06000001u
#define TP_CODE_D    0x06000081u

#define MAX_MODS     16u
#define MAX_ROWS     24u
#define EVT_SLOTS    32u
#define DBG_SLOTS    16u
#define ESCAPE_MS    3000u
#define FULL_REPAINT_MS 250u   /* sentinel-check owned scanlines; repaint only damaged rows */

/* View modes */
#define VIEW_TOP     0
#define VIEW_FOLDER  1
#define VIEW_SUBMENU 2
#define VIEW_APPEARANCE 3

#define LAYOUT_GRID  0
#define LAYOUT_LIST  1
#define THEME_AMBER  0
#define THEME_RED    1
#define THEME_CYAN   2

/* Palette (matching custom_os/hybrid/hybrid_gui.c) */
static inline uint32_t rgba(uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    return ((uint32_t)a << 24) | ((uint32_t)b << 16) | ((uint32_t)g << 8) | r;
}

static inline uint32_t div255_round(uint32_t v) {
    v += 128u;
    return (v + (v >> 8)) >> 8;
}

static inline uint32_t mix_col(uint32_t c0, uint32_t c1, uint32_t t) {
    if (t == 0u) return c0;
    if (t >= 255u) return c1;
    uint32_t inv = 255u - t;
    uint32_t r = div255_round((c0 & 0xFFu) * inv + (c1 & 0xFFu) * t);
    uint32_t g = div255_round(((c0 >> 8) & 0xFFu) * inv + ((c1 >> 8) & 0xFFu) * t);
    uint32_t b = div255_round(((c0 >> 16) & 0xFFu) * inv + ((c1 >> 16) & 0xFFu) * t);
    uint32_t a = div255_round(((c0 >> 24) & 0xFFu) * inv + ((c1 >> 24) & 0xFFu) * t);
    return rgba((uint8_t)r, (uint8_t)g, (uint8_t)b, (uint8_t)a);
}

/* All base palette channels are exact RGBA4444-expanded values. */
#define C_BG        rgba(0x00, 0x00, 0x00, 0xff)
#define C_CARD      rgba(0x11, 0x11, 0x11, 0xff)
#define C_CARD_HI   rgba(0x22, 0x22, 0x22, 0xff)
#define C_LINE      rgba(0x33, 0x33, 0x33, 0xff)
#define C_LINE_HI   rgba(0x55, 0x55, 0x55, 0xff)
#define C_TEXT      rgba(0xee, 0xee, 0xee, 0xff)
#define C_SUB       rgba(0x99, 0x99, 0x99, 0xff)
#define C_FAINT     rgba(0x66, 0x66, 0x66, 0xff)
#define C_ERR       rgba(0xee, 0x33, 0x33, 0xff)
#define C_TOAST_BG  rgba(0x11, 0x11, 0x11, 0xee)

extern void mui_original_send(void *, void *, void *) __attribute__((visibility("hidden")));
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));

typedef struct {
    uint32_t code;
    int32_t  status;
    int16_t  tp_x;
    int16_t  tp_y;
    uint16_t repeat;
    uint16_t pad;
} mui_evt_t;

typedef struct {
    int16_t kind;      /* >=0: mod; -2..-5: folder; -10: Appearance */
    int16_t sub_idx;   /* for VIEW_SUBMENU: -1 = Mod Status, 0..7 = sub item index */
} mui_row_t;

typedef struct {
    uint32_t code;
    uint32_t xy;
    uint32_t status;
    uint32_t repeat;
} mui_dbg_t;

typedef struct {
    volatile uint32_t on;
    volatile uint32_t ui_active;       /* 1 while ModsUI owns OSD y=66..479 + input */
    volatile uint32_t in_subview;      /* 1 when inside folder or submenu (swallow Left/Right) */
    volatile uint32_t escape;
    volatile uint32_t clear_pending;   /* 1 when OSD y=66..479 must be cleared transparent */
    volatile uint32_t menu_down_ms;
    volatile uint32_t thread_gen;      /* single-owner generation counter */
    volatile uint32_t evt_head;
    volatile uint32_t evt_tail;
    volatile uint32_t dbg_head;
    volatile uint32_t dbg_tail;
    volatile uint32_t cached_api;      /* MlUiApi * cached by render thread for sync yield in hook */
    volatile uint32_t thread_alive;
    uint32_t written;
    uint32_t dbg_logged;
    uint8_t *osd_a;
    uint8_t *osd_b;
    uint32_t shim_slot_addr;
    void    *gfx_mem;                  /* mmap2'd mui_gfx_t */
    void    *stack_mem;                /* reusable 64 KiB thread stack */
    mui_evt_t evt[EVT_SLOTS];
    mui_dbg_t dbg[DBG_SLOTS];
} mui_state_t;

_Static_assert(sizeof(mui_state_t) <= 2048u, "mui_state_t exceeds 2048-byte SMOD BSS");

typedef struct {
    uint32_t bb[W * H];                /* native 640x480 logical RGBA8888 canvas */
    uint16_t prev_osd[PW * H];         /* 640x480 previous RGBA4444 frame for dirty scanlines */
    uint8_t  corner_lut[21][20][20];   /* precomputed 4x4 supersampled corner coverage */
    int      tables_ready;
    int      cx0, cy0, cx1, cy1;
    /* UI state */
    int      view_mode;                /* VIEW_TOP / VIEW_FOLDER / VIEW_SUBMENU */
    int      layout;                   /* LAYOUT_GRID / LAYOUT_LIST */
    int      theme;                    /* THEME_AMBER / THEME_RED / THEME_CYAN */
    int      folder_idx;               /* 0..3 when VIEW_FOLDER */
    int      sub_mod_idx;              /* mod index when VIEW_SUBMENU */
    int      sel;                      /* selected row index */
    int      row_count;
    mui_row_t rows[MAX_ROWS];
    MlUiModInfo mods[MAX_MODS];
    uint32_t mod_count;
    uint32_t folder_count;
    char     folder_names[4][24];
    /* 60 FPS Q8.8 fixed-point animations */
    int32_t  anim_focus_x;             /* Q8.8 native X of moving focus outline */
    int32_t  anim_focus_y;             /* Q8.8 native Y within the scrolled view */
    int32_t  anim_scroll_y;            /* Q8.8 scroll offset */
    int32_t  target_scroll_y;          /* Q8.8 target scroll offset */
    int32_t  anim_slide_x;             /* Q8.8 horizontal slide transition */
    int32_t  anim_enter;               /* Q8.8 0..256 entrance fade/slide */
    int32_t  anim_knob[MAX_MODS];      /* Q8.8 0..256 toggle switch knob per mod */
    int32_t  anim_toast;               /* Q8.8 0..256 toast alpha/slide */
    uint32_t toast_until_ms;
    uint32_t toast_col;
    char     toast_msg[48];
    /* Touch gesture tracking */
    int      tp_down;
    int      tp_dragging;
    int      tp_start_x, tp_start_y;
    int      tp_last_x, tp_last_y;
    int      tp_velocity_y;             /* pixel step used for a short scroll release glide */
    int32_t  tp_scroll_start;
    int      force_full;
} mui_gfx_t;

static uint32_t accent_col(const mui_gfx_t *g) {
    if (g->theme == THEME_RED) return rgba(0xee, 0x22, 0x22, 0xff);
    if (g->theme == THEME_CYAN) return rgba(0x00, 0xdd, 0xff, 0xff);
    return rgba(0xff, 0xaa, 0x00, 0xff);
}

static uint32_t accent_dim_col(const mui_gfx_t *g) {
    if (g->theme == THEME_RED) return rgba(0x33, 0x11, 0x11, 0xff);
    if (g->theme == THEME_CYAN) return rgba(0x00, 0x22, 0x33, 0xff);
    return rgba(0x33, 0x22, 0x00, 0xff);
}

static const char *theme_name(const mui_gfx_t *g) {
    if (g->theme == THEME_RED) return "Leica Red";
    if (g->theme == THEME_CYAN) return "Ice Cyan";
    return "Amber";
}

static const char *layout_name(const mui_gfx_t *g) {
    return g->layout == LAYOUT_LIST ? "List" : "Grid";
}

/* ---------------- Freestanding syscalls & integer math (zero libgcc) ---------------- */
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

static uint32_t u32_div(uint32_t num, uint32_t den) {
    if (!den) return 0u;
    uint32_t q = 0u, r = 0u;
    for (int i = 31; i >= 0; i--) {
        r = (r << 1) | ((num >> i) & 1u);
        if (r >= den) { r -= den; q |= (1u << i); }
    }
    return q;
}

static int iabs(int v) { return v < 0 ? -v : v; }

static void copy_str(char *dst, const char *src, uint32_t cap) {
    uint32_t i = 0;
    while (src[i] && i + 1u < cap) { dst[i] = src[i]; i++; }
    dst[i] = 0;
}

static int str_eq(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

static uint32_t now_ms(void) {
    uint32_t ts[2];
    ts[0] = 0; ts[1] = 0;
    sc3(263 /* clock_gettime */, 1 /* CLOCK_MONOTONIC */, (long)ts, 0);
    return ts[0] * 1000u + u32_div(ts[1], 1000000u);
}

static void sleep_ms(uint32_t ms) {
    uint32_t ts[2];
    ts[0] = u32_div(ms, 1000u);
    ts[1] = (ms - ts[0] * 1000u) * 1000000u;
    sc3(162 /* nanosleep */, (long)ts, 0, 0);
}

static char *put_str(char *d, const char *s) { while (*s) *d++ = *s++; return d; }
static char *put_hex(char *d, uint32_t v, int n) {
    for (int i = (n - 1) * 4; i >= 0; i -= 4) {
        uint32_t x = (v >> i) & 15u;
        *d++ = (char)(x < 10 ? '0' + x : 'a' + x - 10);
    }
    return d;
}

static char *put_uint(char *d, uint32_t v) {
    char tmp[12];
    int n = 0;
    if (v == 0u) { *d++ = '0'; return d; }
    while (v > 0u && n < 10) {
        uint32_t q = u32_div(v, 10u);
        tmp[n++] = (char)('0' + (v - q * 10u));
        v = q;
    }
    while (n > 0) *d++ = tmp[--n];
    return d;
}

static void mui_log(mui_state_t *st, const char *msg, uint32_t v) {
    char line[96], *p = line;
    if (st->written > 8192u) return;
    p = put_str(p, "mui "); p = put_str(p, msg); *p++ = ' '; p = put_hex(p, v, 8); *p++ = '\n';
    long fd = sc3(5, (long)"/tmp_bt/mods/modsui.log", 01 | 0100 | 02000, 0644);
    if (fd < 0) return;
    if (sc3(4, fd, (long)line, p - line) == p - line) st->written += (uint32_t)(p - line);
    sc3(6, fd, 0, 0);
}

/* ---------------- /proc/self/maps: find OSD A/B & libtestcmd.so shim slot ---------------- */
static uint32_t parse_hex(const char **pp) {
    const char *p = *pp; uint32_t v = 0;
    for (;;) {
        char c = *p;
        uint32_t d = (c >= '0' && c <= '9') ? (uint32_t)(c - '0') :
                     (c >= 'a' && c <= 'f') ? (uint32_t)(c - 'a' + 10) : 99u;
        if (d > 15u) break;
        v = (v << 4) | d; p++;
    }
    *pp = p;
    return v;
}

static int line_contains(const char *s, const char *e, const char *needle, int nlen) {
    for (const char *p = s; p + nlen <= e; p++) {
        int k = 0;
        while (k < nlen && p[k] == needle[k]) k++;
        if (k == nlen) return 1;
    }
    return 0;
}

static int discover_maps(mui_state_t *st) {
    long buf = sc6(192 /* mmap2 */, 0, 65536, 3, 0x22, -1, 0);
    if (buf < 0 && buf > -4096) return 0;
    long fd = sc3(5, (long)"/proc/self/maps", 0, 0), n = 0, r;
    if (fd >= 0) {
        while (n < 65535 && (r = sc3(3, fd, buf + n, 65535 - n)) > 0) n += r;
        sc3(6, fd, 0, 0);
    }
    ((char *)buf)[n] = 0;
    const char *p = (const char *)buf;
    uint8_t *a = 0, *b = 0;
    uint32_t tc_base = 0;
    while (*p) {
        const char *q = p;
        uint32_t lo = parse_hex(&q), hi = 0, off;
        if (*q == '-') { q++; hi = parse_hex(&q); }
        while (*q == ' ') q++;
        while (*q && *q != ' ') q++;
        while (*q == ' ') q++;
        off = parse_hex(&q);
        const char *e = q;
        while (*e && *e != '\n') e++;
        if (line_contains(q, e, "/dev/stream", 11) && hi - lo >= (uint32_t)(PW * H * 2)) {
            if (off == OSD_A_PA) a = (uint8_t *)lo;
            if (off == OSD_B_PA) b = (uint8_t *)lo;
        }
        if (!tc_base && off == 0u && line_contains(q, e, "libtestcmd.so", 13)) {
            tc_base = lo;
        }
        p = *e ? e + 1 : e;
    }
    sc3(91 /* munmap */, buf, 65536, 0);
    st->osd_a = a;
    st->osd_b = b;
    if (tc_base) st->shim_slot_addr = tc_base + SHIM_OFF;
    return a && b && st->shim_slot_addr;
}

static MlUiApi *get_ui_api(mui_state_t *st) {
    if (!st->shim_slot_addr) return 0;
    ShimState *s = *(ShimState *volatile *)st->shim_slot_addr;
    if (!s || s->magic != MLV2_SHIM_MAGIC || s->ui_api_magic != MLV2_UI_API_MAGIC) return 0;
    MlUiApi *api = (MlUiApi *)s->ui_api;
    if (!api || api->magic != MLV2_UI_API_MAGIC) return 0;
    return api;
}

/* ---------------- Fast native 640x480 software rasterizer ---------------- */
static void gfx_init_tables(mui_gfx_t *g) {
    if (g->tables_ready) return;
    for (int r = 1; r <= 20; r++) {
        int r2_64 = r * r * 64;
        for (int dy = 0; dy < r; dy++) {
            for (int dx = 0; dx < r; dx++) {
                int inside = 0;
                for (int sy = 0; sy < 4; sy++) {
                    int py = dy * 8 + sy * 2 + 1 - r * 8;
                    int py2 = py * py;
                    for (int sx = 0; sx < 4; sx++) {
                        int px = dx * 8 + sx * 2 + 1 - r * 8;
                        if (px * px + py2 <= r2_64) inside++;
                    }
                }
                g->corner_lut[r][dy][dx] = (uint8_t)((inside * 255) >> 4);
            }
        }
    }
    g->tables_ready = 1;
}

static void gfx_clip(mui_gfx_t *g, int x, int y, int w, int h) {
    g->cx0 = x < 0 ? 0 : x;
    g->cy0 = y < CONTENT_Y0 ? CONTENT_Y0 : y;
    g->cx1 = x + w > W ? W : x + w;
    g->cy1 = y + h > H ? H : y + h;
    if (g->cx1 < g->cx0) g->cx1 = g->cx0;
    if (g->cy1 < g->cy0) g->cy1 = g->cy0;
}

static void gfx_reset_clip(mui_gfx_t *g) {
    g->cx0 = 0; g->cy0 = CONTENT_Y0; g->cx1 = W; g->cy1 = H;
}

static inline void blend_px(uint32_t *dst, uint32_t col, uint32_t cov) {
    uint32_t sa = div255_round((col >> 24) * cov);
    if (sa == 0u) return;
    if (sa >= 255u) { *dst = col | 0xFF000000u; return; }
    uint32_t sr = col & 0xFFu, sg = (col >> 8) & 0xFFu, sb = (col >> 16) & 0xFFu;
    uint32_t d = *dst, inv = 255u - sa;
    uint32_t dr = d & 0xFFu, dg = (d >> 8) & 0xFFu, db = (d >> 16) & 0xFFu;
    *dst = rgba((uint8_t)div255_round(sr * sa + dr * inv),
                (uint8_t)div255_round(sg * sa + dg * inv),
                (uint8_t)div255_round(sb * sa + db * inv),
                255);
}

static void fill_rect(mui_gfx_t *g, int x, int y, int w, int h, uint32_t col) {
    uint32_t ca = col >> 24;
    if (ca == 0u || w <= 0 || h <= 0) return;
    int x0 = x < g->cx0 ? g->cx0 : x;
    int y0 = y < g->cy0 ? g->cy0 : y;
    int x1 = x + w > g->cx1 ? g->cx1 : x + w;
    int y1 = y + h > g->cy1 ? g->cy1 : y + h;
    if (x0 >= x1 || y0 >= y1) return;
    if (ca == 255u) {
        int cnt = x1 - x0;
        for (int yy = y0; yy < y1; yy++) {
            uint32_t *dst = &g->bb[yy * W + x0];
            for (int n = 0; n < cnt; n++) dst[n] = col;
        }
        return;
    }
    uint32_t sr = (col & 0xFFu) * ca;
    uint32_t sg = ((col >> 8) & 0xFFu) * ca;
    uint32_t sb = ((col >> 16) & 0xFFu) * ca;
    uint32_t inv = 255u - ca;
    for (int yy = y0; yy < y1; yy++) {
        uint32_t *dst = &g->bb[yy * W + x0];
        for (int n = 0; n < x1 - x0; n++) {
            uint32_t d = dst[n];
            uint32_t dr = d & 0xFFu, dg = (d >> 8) & 0xFFu, db = (d >> 16) & 0xFFu;
            dst[n] = rgba((uint8_t)div255_round(sr + dr * inv),
                          (uint8_t)div255_round(sg + dg * inv),
                          (uint8_t)div255_round(sb + db * inv), 255);
        }
    }
}

static void round_rect(mui_gfx_t *g, int x, int y, int w, int h, int r, uint32_t col) {
    if ((col >> 24) == 0u || w <= 0 || h <= 0) return;
    if (r * 2 > h) r = h >> 1;
    if (r * 2 > w) r = w >> 1;
    if (r > 20) r = 20;
    if (r <= 0) { fill_rect(g, x, y, w, h, col); return; }
    fill_rect(g, x + r, y, w - 2 * r, r, col);
    fill_rect(g, x, y + r, w, h - 2 * r, col);
    fill_rect(g, x + r, y + h - r, w - 2 * r, r, col);
    int xr = x + w - r, yb = y + h - r;
    for (int dy = 0; dy < r; dy++) {
        int ty = y + dy, by = yb + (r - 1 - dy);
        for (int dx = 0; dx < r; dx++) {
            uint8_t cov = g->corner_lut[r][dy][dx];
            if (!cov) continue;
            int lx = x + dx, rx = xr + (r - 1 - dx);
            if (ty >= g->cy0 && ty < g->cy1) {
                if (lx >= g->cx0 && lx < g->cx1) blend_px(&g->bb[ty * W + lx], col, cov);
                if (rx >= g->cx0 && rx < g->cx1) blend_px(&g->bb[ty * W + rx], col, cov);
            }
            if (by >= g->cy0 && by < g->cy1) {
                if (lx >= g->cx0 && lx < g->cx1) blend_px(&g->bb[by * W + lx], col, cov);
                if (rx >= g->cx0 && rx < g->cx1) blend_px(&g->bb[by * W + rx], col, cov);
            }
        }
    }
}

static void round_border(mui_gfx_t *g, int x, int y, int w, int h, int r, int t, uint32_t col) {
    if (t <= 0 || (col >> 24) == 0u) return;
    if (r * 2 > h) r = h >> 1;
    if (r * 2 > w) r = w >> 1;
    if (r > 20) r = 20;
    if (r <= t) {
        fill_rect(g, x, y, w, t, col);
        fill_rect(g, x, y + h - t, w, t, col);
        fill_rect(g, x, y + t, t, h - 2 * t, col);
        fill_rect(g, x + w - t, y + t, t, h - 2 * t, col);
        return;
    }
    fill_rect(g, x + r, y, w - 2 * r, t, col);
    fill_rect(g, x + r, y + h - t, w - 2 * r, t, col);
    fill_rect(g, x, y + r, t, h - 2 * r, col);
    fill_rect(g, x + w - t, y + r, t, h - 2 * r, col);
    int xr = x + w - r, yb = y + h - r;
    int inner_r = r - t;
    for (int dy = 0; dy < r; dy++) {
        int ty = y + dy, by = yb + (r - 1 - dy);
        for (int dx = 0; dx < r; dx++) {
            uint8_t outer = g->corner_lut[r][dy][dx];
            int idx = dx - t, idy = dy - t;
            uint8_t inner = (idx >= 0 && idy >= 0 && inner_r > 0) ? g->corner_lut[inner_r][idy][idx] : 0;
            int cov = (int)outer - (int)inner;
            if (cov <= 0) continue;
            int lx = x + dx, rx = xr + (r - 1 - dx);
            if (ty >= g->cy0 && ty < g->cy1) {
                if (lx >= g->cx0 && lx < g->cx1) blend_px(&g->bb[ty * W + lx], col, (uint32_t)cov);
                if (rx >= g->cx0 && rx < g->cx1) blend_px(&g->bb[ty * W + rx], col, (uint32_t)cov);
            }
            if (by >= g->cy0 && by < g->cy1) {
                if (lx >= g->cx0 && lx < g->cx1) blend_px(&g->bb[by * W + lx], col, (uint32_t)cov);
                if (rx >= g->cx0 && rx < g->cx1) blend_px(&g->bb[by * W + rx], col, (uint32_t)cov);
            }
        }
    }
}

/* ---------------- Compact 4-bit antialiased text rendering ---------------- */
static int text_w24(const char *s) {
    int pen = 0, right = 0;
    while (*s) {
        unsigned c = (unsigned)(uint8_t)*s++;
        if (c < 32u || c > 127u) c = 32u;
        const mf24_glyph_t *gl = &mf24_meta[c - 32u];
        int edge = pen + gl->x0 + gl->w;
        if (edge > right) right = edge;
        pen += gl->adv;
    }
    return pen > right ? pen : right;
}

static int text_w19(const char *s) {
    int pen = 0, right = 0;
    while (*s) {
        unsigned c = (unsigned)(uint8_t)*s++;
        if (c < 32u || c > 127u) c = 32u;
        const mf19_glyph_t *gl = &mf19_meta[c - 32u];
        int edge = pen + gl->x0 + gl->w;
        if (edge > right) right = edge;
        pen += gl->adv;
    }
    return pen > right ? pen : right;
}

static void draw_text24(mui_gfx_t *g, int x, int y, const char *s, uint32_t col) {
    while (*s) {
        unsigned c = (unsigned)(uint8_t)*s++;
        if (c < 32u || c > 127u) c = 32u;
        const mf24_glyph_t *gl = &mf24_meta[c - 32u];
        if (gl->w && gl->h) {
            const uint8_t *src = &mf24_data[gl->off];
            int stride = (gl->w + 1) >> 1;
            int gx0 = x + gl->x0, gy0 = y + gl->y0;
            for (int yy = 0; yy < gl->h; yy++) {
                int py = gy0 + yy;
                if (py < g->cy0 || py >= g->cy1) continue;
                const uint8_t *row = src + yy * stride;
                uint32_t *dst = &g->bb[py * W];
                for (int xx = 0; xx < gl->w; xx++) {
                    int px = gx0 + xx;
                    if (px < g->cx0 || px >= g->cx1) continue;
                    uint8_t b = row[xx >> 1];
                    uint32_t a4 = (xx & 1) ? (b >> 4) : (b & 0xFu);
                    if (a4) blend_px(&dst[px], col, a4 * 17u);
                }
            }
        }
        x += gl->adv;
    }
}

static void draw_text19(mui_gfx_t *g, int x, int y, const char *s, uint32_t col) {
    while (*s) {
        unsigned c = (unsigned)(uint8_t)*s++;
        if (c < 32u || c > 127u) c = 32u;
        const mf19_glyph_t *gl = &mf19_meta[c - 32u];
        if (gl->w && gl->h) {
            const uint8_t *src = &mf19_data[gl->off];
            int stride = (gl->w + 1) >> 1;
            int gx0 = x + gl->x0, gy0 = y + gl->y0;
            for (int yy = 0; yy < gl->h; yy++) {
                int py = gy0 + yy;
                if (py < g->cy0 || py >= g->cy1) continue;
                const uint8_t *row = src + yy * stride;
                uint32_t *dst = &g->bb[py * W];
                for (int xx = 0; xx < gl->w; xx++) {
                    int px = gx0 + xx;
                    if (px < g->cx0 || px >= g->cx1) continue;
                    uint8_t b = row[xx >> 1];
                    uint32_t a4 = (xx & 1) ? (b >> 4) : (b & 0xFu);
                    if (a4) blend_px(&dst[px], col, a4 * 17u);
                }
            }
        }
        x += gl->adv;
    }
}

/* ---------------- Dirty-scanline RGBA4444 flush (strictly y = CONTENT_Y0 .. H-1) ---------------- */
static void clear_osd_transparent(mui_state_t *st, mui_gfx_t *g) {
    if (st->osd_a && st->osd_b) {
        for (int y = CONTENT_Y0; y < H; y++) {
            volatile uint32_t *da = (volatile uint32_t *)(st->osd_a + y * PW * 2);
            volatile uint32_t *db = (volatile uint32_t *)(st->osd_b + y * PW * 2);
            for (int i = 0; i < PW / 2; i++) {
                da[i] = 0u;
                db[i] = 0u;
            }
        }
    }
    if (g) {
        for (int y = CONTENT_Y0; y < H; y++) {
            uint32_t *dp = (uint32_t *)&g->prev_osd[y * PW];
            for (int i = 0; i < PW / 2; i++) dp[i] = 0u;
        }
        g->force_full = 1;
    }
}

static void repair_damaged_lines(mui_state_t *st, mui_gfx_t *g) {
    if (!st->osd_a || !st->osd_b || !g) return;
    for (int y = CONTENT_Y0; y < H; y++) {
        if (!st->ui_active || !st->on || st->escape || st->clear_pending) return;
        const uint16_t *prev = &g->prev_osd[y * PW];
        volatile const uint16_t *da = (volatile const uint16_t *)(st->osd_a + y * PW * 2);
        volatile const uint16_t *db = (volatile const uint16_t *)(st->osd_b + y * PW * 2);
        /* Sample 4 evenly spaced sentinels across both planes; only repaint if Sony overwrote a row. */
        int damaged = (da[8] != prev[8]) || (db[8] != prev[8]) ||
                      (da[212] != prev[212]) || (db[212] != prev[212]) ||
                      (da[424] != prev[424]) || (db[424] != prev[424]) ||
                      (da[PW - 9] != prev[PW - 9]) || (db[PW - 9] != prev[PW - 9]);
        if (!damaged) continue;
        volatile uint32_t *wa = (volatile uint32_t *)(st->osd_a + y * PW * 2);
        volatile uint32_t *wb = (volatile uint32_t *)(st->osd_b + y * PW * 2);
        const uint32_t *sp = (const uint32_t *)prev;
        for (int i = 0; i < PW / 2; i++) {
            uint32_t w = sp[i];
            wa[i] = w;
            wb[i] = w;
        }
    }
}

static void flush_to_osd(mui_state_t *st, mui_gfx_t *g) {
    if (!st->osd_a || !st->osd_b) return;
    uint16_t line_buf[PW];
    for (int y = CONTENT_Y0; y < H; y++) {
        /* Abort immediately if MENU / MOVIE / OFF took ownership back mid-frame. */
        if (!st->ui_active || !st->on || st->escape || st->clear_pending) return;
        const uint32_t *src = &g->bb[y * W];
        uint16_t *prev = &g->prev_osd[y * PW];
        int dirty = g->force_full;
        for (int x = 0; x < PW; x++) {
            uint32_t c = src[x];
            uint16_t px = (uint16_t)((((c >> 4) & 0xFu) << 12) |
                                     (((c >> 12) & 0xFu) << 8) |
                                     (((c >> 20) & 0xFu) << 4) |
                                     ((c >> 28) & 0xFu));
            line_buf[x] = px;
            if (px != prev[x]) dirty = 1;
        }
        if (!dirty) continue;
        if (!st->ui_active || !st->on || st->escape || st->clear_pending) return;
        volatile uint32_t *da = (volatile uint32_t *)(st->osd_a + y * PW * 2);
        volatile uint32_t *db = (volatile uint32_t *)(st->osd_b + y * PW * 2);
        uint32_t *dp = (uint32_t *)prev;
        const uint32_t *sp = (const uint32_t *)line_buf;
        for (int i = 0; i < PW / 2; i++) {
            uint32_t w = sp[i];
            dp[i] = w;
            da[i] = w;
            db[i] = w;
        }
    }
    g->force_full = 0;
}

/* ---------------- Model sync & navigation ---------------- */
static void set_toast(mui_gfx_t *g, const char *a, const char *b, uint32_t col, uint32_t t_ms) {
    char *p = g->toast_msg;
    uint32_t rem = sizeof(g->toast_msg) - 1u;
    while (*a && rem) { *p++ = *a++; rem--; }
    if (b && *b && rem > 2u) { *p++ = ':'; *p++ = ' '; rem -= 2u; }
    while (b && *b && rem) { *p++ = *b++; rem--; }
    *p = 0;
    g->toast_col = col;
    g->toast_until_ms = t_ms + 1500u;
    g->anim_toast = 256;
}

static void sync_model(mui_gfx_t *g, MlUiApi *api) {
    uint32_t mc = api->mod_count;
    if (mc > MAX_MODS) mc = MAX_MODS;
    g->mod_count = mc;
    g->folder_count = api->folder_count;
    if (g->folder_count > 4u) g->folder_count = 4u;
    for (uint32_t i = 0; i < g->folder_count; i++)
        copy_str(g->folder_names[i], api->folder_names[i], 24u);
    for (uint32_t i = 0; i < mc; i++)
        api->get_mod(i, &g->mods[i]);

    /* Rebuild visible rows for the current view. */
    g->row_count = 0;
    if (g->view_mode == VIEW_APPEARANCE) {
        g->rows[0].kind = MUI_ROW_APPEARANCE;
        g->rows[0].sub_idx = 0; /* layout */
        g->rows[1].kind = MUI_ROW_APPEARANCE;
        g->rows[1].sub_idx = 1; /* theme */
        g->row_count = 2;
    } else if (g->view_mode == VIEW_SUBMENU) {
        if (g->sub_mod_idx < 0 || (uint32_t)g->sub_mod_idx >= mc || !g->mods[g->sub_mod_idx].sub_count) {
            g->view_mode = VIEW_TOP;
        } else {
            g->rows[g->row_count].kind = (int16_t)g->sub_mod_idx;
            g->rows[g->row_count].sub_idx = -1; /* Mod Status master toggle */
            g->row_count++;
            for (uint32_t s = 0; s < g->mods[g->sub_mod_idx].sub_count && g->row_count < (int)MAX_ROWS; s++) {
                g->rows[g->row_count].kind = (int16_t)g->sub_mod_idx;
                g->rows[g->row_count].sub_idx = (int16_t)s;
                g->row_count++;
            }
        }
    }
    if (g->view_mode == VIEW_FOLDER) {
        if (g->folder_idx < 0 || (uint32_t)g->folder_idx >= g->folder_count) {
            g->view_mode = VIEW_TOP;
        } else {
            const char *fn = g->folder_names[g->folder_idx];
            for (uint32_t i = 0; i < mc && g->row_count < (int)MAX_ROWS; i++) {
                if (str_eq(g->mods[i].folder, fn)) {
                    g->rows[g->row_count].kind = (int16_t)i;
                    g->rows[g->row_count].sub_idx = -1;
                    g->row_count++;
                }
            }
        }
    }
    if (g->view_mode == VIEW_TOP) {
        for (uint32_t f = 0; f < g->folder_count && g->row_count < (int)MAX_ROWS; f++) {
            g->rows[g->row_count].kind = (int16_t)(-2 - (int)f);
            g->rows[g->row_count].sub_idx = -1;
            g->row_count++;
        }
        for (uint32_t i = 0; i < mc && g->row_count < (int)MAX_ROWS; i++) {
            if (!g->mods[i].folder[0]) {
                g->rows[g->row_count].kind = (int16_t)i;
                g->rows[g->row_count].sub_idx = -1;
                g->row_count++;
            }
        }
        if (g->row_count < (int)MAX_ROWS) {
            g->rows[g->row_count].kind = MUI_ROW_APPEARANCE;
            g->rows[g->row_count].sub_idx = -1;
            g->row_count++;
        }
    }
    if (g->sel >= g->row_count) g->sel = g->row_count > 0 ? g->row_count - 1 : 0;
    if (g->sel < 0) g->sel = 0;
}

#define GRID_X0    MUI_GRID_X0
#define GRID_Y0    MUI_GRID_Y0
#define GRID_Y1    MUI_GRID_Y1
#define GRID_W     MUI_GRID_CARD_W
#define GRID_H     MUI_GRID_CARD_H
#define GRID_XSTEP MUI_GRID_COL_STEP
#define GRID_STEP  MUI_GRID_ROW_STEP
#define LIST_X0    MUI_LIST_X0
#define LIST_Y0    MUI_LIST_Y0
#define LIST_Y1    MUI_LIST_Y1
#define LIST_W     MUI_LIST_W
#define LIST_H     MUI_LIST_CARD_H
#define LIST_STEP  MUI_LIST_ROW_STEP

static int row_step(const mui_gfx_t *g) { return g->layout == LAYOUT_GRID ? GRID_STEP : LIST_STEP; }
static int card_height(const mui_gfx_t *g) { return g->layout == LAYOUT_GRID ? GRID_H : LIST_H; }
static int view_y0(const mui_gfx_t *g) { return g->layout == LAYOUT_GRID ? GRID_Y0 : LIST_Y0; }
static int view_y1(const mui_gfx_t *g) { return g->layout == LAYOUT_GRID ? GRID_Y1 : LIST_Y1; }
static int content_row_count(const mui_gfx_t *g) {
    return g->layout == LAYOUT_GRID ? (g->row_count + 1) / 2 : g->row_count;
}

static int32_t focus_x_target(const mui_gfx_t *g) {
    return (g->layout == LAYOUT_GRID ? GRID_X0 + (g->sel & 1) * GRID_XSTEP : LIST_X0) << 8;
}

static int32_t focus_y_target(const mui_gfx_t *g) {
    int row = g->layout == LAYOUT_GRID ? g->sel / 2 : g->sel;
    return (row * row_step(g)) << 8;
}

/* Pure helpers are exported only so the offline Unicorn suite can exercise the exact UI math. */
__attribute__((used, visibility("default")))
int mui_test_nav_step(int sel, int count, int layout, int vertical, int delta) {
    if (count <= 0) return 0;
    int step = layout == LAYOUT_GRID && vertical ? 2 : 1;
    int next = sel + delta * step;
    if (next < 0) next = 0;
    if (next >= count) next = count - 1;
    return next;
}

__attribute__((used, visibility("default")))
int mui_test_grid_hit(int x, int y, int scroll_px, int count) {
    if (count <= 0 || y < GRID_Y0 || y >= GRID_Y1) return -1;
    int col;
    if (x >= GRID_X0 && x < GRID_X0 + GRID_W) col = 0;
    else if (x >= GRID_X0 + GRID_XSTEP && x < GRID_X0 + GRID_XSTEP + GRID_W) col = 1;
    else return -1;
    int content_y = y - GRID_Y0 + scroll_px;
    if (content_y < 0) return -1;
    int row = content_y / GRID_STEP;
    if (content_y % GRID_STEP >= GRID_H) return -1;
    int hit = row * 2 + col;
    return hit < count ? hit : -1;
}

__attribute__((used, visibility("default")))
int mui_test_list_hit(int x, int y, int scroll_px, int count) {
    if (count <= 0 || x < LIST_X0 || x >= LIST_X0 + LIST_W || y < LIST_Y0 || y >= LIST_Y1) return -1;
    int content_y = y - LIST_Y0 + scroll_px;
    if (content_y < 0) return -1;
    int row = content_y / LIST_STEP;
    if (content_y % LIST_STEP >= LIST_H) return -1;
    return row < count ? row : -1;
}

__attribute__((used, visibility("default")))
int mui_test_max_scroll(int count, int layout) {
    int rows = layout == LAYOUT_GRID ? (count + 1) / 2 : count;
    int step = layout == LAYOUT_GRID ? GRID_STEP : LIST_STEP;
    int visible = layout == LAYOUT_GRID ? GRID_Y1 - GRID_Y0 : LIST_Y1 - LIST_Y0;
    int total = rows * step;
    return total > visible ? total - visible : 0;
}

__attribute__((used, visibility("default")))
int mui_test_cycle_appearance(int field, int value, int delta) {
    if (field == 0) return value == LAYOUT_GRID ? LAYOUT_LIST : LAYOUT_GRID;
    if (field == 1) {
        int next = value + (delta < 0 ? -1 : 1);
        if (next < THEME_AMBER) next = THEME_CYAN;
        if (next > THEME_CYAN) next = THEME_AMBER;
        return next;
    }
    return value;
}

static int max_scroll_px(const mui_gfx_t *g) {
    return mui_test_max_scroll(g->row_count, g->layout);
}

static void ensure_sel_visible(mui_gfx_t *g) {
    if (g->row_count <= 0) { g->target_scroll_y = 0; return; }
    int vis_h = view_y1(g) - view_y0(g);
    int max_scroll = max_scroll_px(g);
    int item_row = g->layout == LAYOUT_GRID ? g->sel / 2 : g->sel;
    int row_top = item_row * row_step(g);
    int row_bot = row_top + card_height(g);
    int cur = g->target_scroll_y >> 8;
    if (row_top < cur) cur = row_top;
    if (row_bot > cur + vis_h) cur = row_bot - vis_h;
    if (cur < 0) cur = 0;
    if (cur > max_scroll) cur = max_scroll;
    g->target_scroll_y = cur << 8;
}

static void go_back(mui_state_t *st, mui_gfx_t *g, MlUiApi *api) {
    if (g->view_mode == VIEW_APPEARANCE) {
        g->view_mode = VIEW_TOP;
        g->anim_slide_x = -(W << 8);
        sync_model(g, api);
        g->sel = 0;
        for (int i = 0; i < g->row_count; i++)
            if (g->rows[i].kind == MUI_ROW_APPEARANCE) { g->sel = i; break; }
        g->target_scroll_y = 0;
        ensure_sel_visible(g);
    } else if (g->view_mode == VIEW_SUBMENU) {
        int prev_mod = g->sub_mod_idx;
        if (prev_mod >= 0 && (uint32_t)prev_mod < g->mod_count && g->mods[prev_mod].folder[0]) {
            g->view_mode = VIEW_FOLDER;
        } else {
            g->view_mode = VIEW_TOP;
        }
        g->anim_slide_x = -(W << 8);
        sync_model(g, api);
        g->sel = 0;
        for (int i = 0; i < g->row_count; i++)
            if (g->rows[i].kind == prev_mod) { g->sel = i; break; }
        g->target_scroll_y = 0;
        ensure_sel_visible(g);
        g->anim_focus_x = focus_x_target(g);
        g->anim_focus_y = focus_y_target(g);
    } else if (g->view_mode == VIEW_FOLDER) {
        int prev_f = g->folder_idx;
        g->view_mode = VIEW_TOP;
        g->anim_slide_x = -(W << 8);
        sync_model(g, api);
        g->sel = (prev_f >= 0 && prev_f < g->row_count) ? prev_f : 0;
        g->target_scroll_y = 0;
        ensure_sel_visible(g);
        g->anim_focus_x = focus_x_target(g);
        g->anim_focus_y = focus_y_target(g);
    }
    st->in_subview = (g->view_mode != VIEW_TOP) ? 1u : 0u;
}

static void activate_row(mui_state_t *st, mui_gfx_t *g, MlUiApi *api, int dir, uint32_t t_ms) {
    if (g->sel < 0 || g->sel >= g->row_count) return;
    mui_row_t r = g->rows[g->sel];
    if (g->view_mode == VIEW_APPEARANCE) {
        if (r.sub_idx == 0) {
            g->layout = mui_test_cycle_appearance(0, g->layout, dir);
            set_toast(g, "Layout", layout_name(g), accent_col(g), t_ms);
        } else if (r.sub_idx == 1) {
            g->theme = mui_test_cycle_appearance(1, g->theme, dir);
            set_toast(g, "Theme", theme_name(g), accent_col(g), t_ms);
        }
        ensure_sel_visible(g);
        return;
    }
    if (g->view_mode == VIEW_SUBMENU) {
        uint32_t mi = (uint32_t)r.kind;
        if (r.sub_idx < 0) {
            int rc = api->toggle_mod(mi);
            sync_model(g, api);
            if (mi < g->mod_count)
                set_toast(g, g->mods[mi].name, rc > 0 ? "ON" : (rc == 0 ? "OFF" : "ERR"),
                          rc > 0 ? accent_col(g) : (rc == 0 ? C_SUB : C_ERR), t_ms);
        } else {
            uint32_t s = (uint32_t)r.sub_idx;
            if (mi < g->mod_count && s < g->mods[mi].sub_count) {
                uint8_t cnt = g->mods[mi].sub_items[s].opt_count;
                if (cnt > 0u) {
                    int nxt = (int)g->mods[mi].sub_vals[s] + (dir < 0 ? -1 : 1);
                    if (nxt < 0) nxt = (int)cnt - 1;
                    if (nxt >= (int)cnt) nxt = 0;
                    api->set_sub_val(mi, s, (uint8_t)nxt);
                    sync_model(g, api);
                    set_toast(g, g->mods[mi].sub_items[s].label,
                              g->mods[mi].sub_items[s].opts[nxt], accent_col(g), t_ms);
                }
            }
        }
        return;
    }
    if (r.kind == MUI_ROW_APPEARANCE) {
        g->view_mode = VIEW_APPEARANCE;
        g->anim_slide_x = (W << 8);
        sync_model(g, api);
        g->sel = 0;
        g->target_scroll_y = 0;
        g->anim_scroll_y = 0;
        g->anim_focus_x = focus_x_target(g);
        g->anim_focus_y = focus_y_target(g);
        st->in_subview = 1u;
        return;
    }
    if (r.kind <= -2) {
        g->folder_idx = -r.kind - 2;
        g->view_mode = VIEW_FOLDER;
        g->anim_slide_x = (W << 8);
        sync_model(g, api);
        g->sel = 0;
        g->target_scroll_y = 0;
        g->anim_scroll_y = 0;
        g->anim_focus_x = focus_x_target(g);
        g->anim_focus_y = focus_y_target(g);
        st->in_subview = 1u;
        return;
    }
    uint32_t mi = (uint32_t)r.kind;
    if (mi >= g->mod_count) return;
    if (g->mods[mi].sub_count > 0u && !g->mods[mi].invalid) {
        g->sub_mod_idx = (int)mi;
        g->view_mode = VIEW_SUBMENU;
        g->anim_slide_x = (W << 8);
        sync_model(g, api);
        g->sel = 0;
        g->target_scroll_y = 0;
        g->anim_scroll_y = 0;
        g->anim_focus_x = focus_x_target(g);
        g->anim_focus_y = focus_y_target(g);
        st->in_subview = 1u;
        return;
    }
    int was_action = g->mods[mi].is_action;
    int was_on = g->mods[mi].enabled;
    int rc = api->toggle_mod(mi);
    sync_model(g, api);
    if (!st->on) {
        /* User switched Mods UI itself OFF: yield and restore classic Sony menu rows */
        st->ui_active = 0u;
        api->ui_active = 0u;
        if (api->force_stock_refresh) api->force_stock_refresh();
        return;
    }
    if (was_action && !was_on && rc > 0) {
        st->ui_active = 0u;
        api->ui_active = 0u;
        return;
    }
    if (mi < g->mod_count)
        set_toast(g, g->mods[mi].name, rc > 0 ? "ON" : (rc == 0 ? "OFF" : "ERR"),
                  rc > 0 ? accent_col(g) : (rc == 0 ? C_SUB : C_ERR), t_ms);
}

/* ---------------- 60 FPS Q8.8 Fixed-Point Animation Step ---------------- */
static int32_t approach_q8(int32_t cur, int32_t target, int shift) {
    int32_t diff = target - cur;
    if (diff == 0) return cur;
    int32_t step = diff >> shift;
    if (step == 0) step = diff > 0 ? 1 : -1;
    cur += step;
    if ((diff > 0 && cur > target) || (diff < 0 && cur < target)) cur = target;
    return cur;
}

static int step_animations(mui_gfx_t *g, uint32_t t_ms) {
    int moving = 0;
    int32_t prev;

    prev = g->anim_enter;
    g->anim_enter = approach_q8(g->anim_enter, 256, 2);
    if (g->anim_enter != prev) moving = 1;

    prev = g->anim_slide_x;
    g->anim_slide_x = approach_q8(g->anim_slide_x, 0, 2);
    if (g->anim_slide_x != prev) moving = 1;

    prev = g->anim_scroll_y;
    g->anim_scroll_y = approach_q8(g->anim_scroll_y, g->target_scroll_y, 2);
    if (g->anim_scroll_y != prev) moving = 1;

    int32_t target_fx = focus_x_target(g);
    prev = g->anim_focus_x;
    g->anim_focus_x = approach_q8(g->anim_focus_x, target_fx, 2);
    if (g->anim_focus_x != prev) moving = 1;

    int32_t target_fy = focus_y_target(g);
    prev = g->anim_focus_y;
    g->anim_focus_y = approach_q8(g->anim_focus_y, target_fy, 2);
    if (g->anim_focus_y != prev) moving = 1;

    for (uint32_t i = 0; i < g->mod_count && i < MAX_MODS; i++) {
        int32_t tk = g->mods[i].enabled ? 256 : 0;
        prev = g->anim_knob[i];
        g->anim_knob[i] = approach_q8(g->anim_knob[i], tk, 2);
        if (g->anim_knob[i] != prev) moving = 1;
    }

    int32_t target_toast = (g->toast_msg[0] && (int32_t)(g->toast_until_ms - t_ms) > 0) ? 256 : 0;
    prev = g->anim_toast;
    g->anim_toast = approach_q8(g->anim_toast, target_toast, 2);
    if (g->anim_toast != prev) moving = 1;
    if (target_toast == 0 && g->anim_toast == 0) g->toast_msg[0] = 0;

    return moving;
}

/* ---------------- Cinema Deck renderer (y = 66..479) ---------------- */
static void draw_chevron(mui_gfx_t *g, int cx, int cy, int size, int dir_right, uint32_t col) {
    /* Crisp minimalist '<' (dir_right=0) or '>' (dir_right=1) stroke chevron */
    for (int i = 0; i <= size; i++) {
        int x = dir_right ? (cx - size / 2 + i) : (cx + size / 2 - i);
        int dy = size - i;
        fill_rect(g, x, cy - dy - 1, 3, 3, col);
        fill_rect(g, x, cy + dy - 1, 3, 3, col);
    }
}

static void draw_toggle_pill(mui_gfx_t *g, int x, int y, int32_t knob_q8) {
    uint32_t t = (uint32_t)(knob_q8 < 0 ? 0 : (knob_q8 > 255 ? 255 : knob_q8));
    uint32_t track = mix_col(accent_dim_col(g), accent_col(g), t);
    round_rect(g, x, y, 32, 16, 8, track);
    round_border(g, x, y, 32, 16, 8, 1, t ? accent_col(g) : C_LINE_HI);
    int kx = x + 2 + (int)((12u * t) >> 8);
    round_rect(g, kx, y + 2, 12, 12, 6, C_TEXT);
}

static void fit_label(const char *src, char *dst, uint32_t cap, int max_w, int small) {
    if (!cap) return;
    uint32_t n = 0;
    int width = 0;
    while (src && *src && n + 1u < cap) {
        char one[2] = {*src, 0};
        int glyph_w = small ? text_w19(one) : text_w24(one);
        if (width + glyph_w > max_w) break;
        dst[n++] = *src++;
        dst[n] = 0;
        width += glyph_w;
    }
    if (src && *src) {
        int dots_w = small ? text_w19("...") : text_w24("...");
        while (n && width + dots_w > max_w) {
            char one[2] = {dst[n - 1u], 0};
            width -= small ? text_w19(one) : text_w24(one);
            dst[--n] = 0;
        }
        if (dots_w <= max_w && n + 3u < cap) {
            dst[n++] = '.'; dst[n++] = '.'; dst[n++] = '.'; dst[n] = 0;
        }
    }
}

static void draw_fit24(mui_gfx_t *g, int x, int y, const char *s, int max_w, uint32_t col) {
    char tmp[64];
    tmp[0] = 0;
    fit_label(s, tmp, sizeof(tmp), max_w, 0);
    draw_text24(g, x, y, tmp, col);
}

static void draw_fit19(mui_gfx_t *g, int x, int y, const char *s, int max_w, uint32_t col) {
    char tmp[64];
    tmp[0] = 0;
    fit_label(s, tmp, sizeof(tmp), max_w, 1);
    draw_text19(g, x, y, tmp, col);
}

static void row_text(mui_gfx_t *g, mui_row_t r, char *title, uint32_t title_cap,
                     char *sub, uint32_t sub_cap, const char **value, int *control,
                     int *mod_index) {
    *value = 0;
    *control = 0; /* 0 none, 1 toggle, 2 chevron */
    *mod_index = -1;
    title[0] = 0; sub[0] = 0;
    if (g->view_mode == VIEW_APPEARANCE) {
        if (r.sub_idx == 0) { copy_str(title, "Layout", title_cap); *value = layout_name(g); }
        else { copy_str(title, "Theme", title_cap); *value = theme_name(g); }
        return;
    }
    if (r.kind == MUI_ROW_APPEARANCE) {
        copy_str(title, "Appearance", title_cap);
        char *p = sub;
        p = put_str(p, layout_name(g)); p = put_str(p, " / "); p = put_str(p, theme_name(g)); *p = 0;
        *control = 2;
        return;
    }
    if (r.kind <= -2) {
        uint32_t fi = (uint32_t)(-r.kind - 2);
        const char *fn = g->folder_names[fi];
        copy_str(title, fn, title_cap);
        copy_str(sub, "Folder", sub_cap);
        for (uint32_t i = 0; i < g->mod_count; i++) {
            if (g->mods[i].enabled && str_eq(g->mods[i].folder, fn)) {
                copy_str(sub, g->mods[i].name, sub_cap);
                break;
            }
        }
        *control = 2;
        return;
    }
    if (r.kind < 0 || (uint32_t)r.kind >= g->mod_count) return;
    uint32_t mi = (uint32_t)r.kind;
    const MlUiModInfo *m = &g->mods[mi];
    *mod_index = (int)mi;
    if (g->view_mode == VIEW_SUBMENU) {
        if (r.sub_idx < 0) {
            copy_str(title, "Enable", title_cap);
            copy_str(sub, m->invalid ? "ERR" : (m->enabled ? "Enabled" : "Disabled"), sub_cap);
            if (!m->invalid) *control = 1;
        } else {
            uint32_t s = (uint32_t)r.sub_idx;
            if (s >= m->sub_count) return;
            copy_str(title, m->sub_items[s].label, title_cap);
            uint8_t opt_count = m->sub_items[s].opt_count;
            uint8_t selected = m->sub_vals[s] < opt_count ? m->sub_vals[s] : 0u;
            copy_str(sub, opt_count ? m->sub_items[s].opts[selected] : "", sub_cap);
            *control = 3;
        }
        return;
    }
    copy_str(title, m->name, title_cap);
    if (m->invalid) {
        copy_str(sub, "ERR", sub_cap);
    } else if (m->sub_count > 0u) {
        copy_str(sub, m->enabled ? "Submenu / ON" : "Submenu / OFF", sub_cap);
        *control = 2;
    } else if (m->is_action) {
        copy_str(sub, m->status_text[0] ? m->status_text : "Action", sub_cap);
        *control = 2;
    } else {
        copy_str(sub, m->enabled ? "Enabled" : "Disabled", sub_cap);
        *control = 1;
    }
}

static void draw_row(mui_gfx_t *g, int index, int x, int y, int w, int h, int grid) {
    int selected = index == g->sel;
    mui_row_t r = g->rows[index];
    int mi;
    int control;
    const char *value;
    char title[64], sub[64];
    row_text(g, r, title, sizeof(title), sub, sizeof(sub), &value, &control, &mi);

    round_rect(g, x, y, w, h, grid ? 8 : 6, selected ? C_CARD_HI : C_CARD);
    round_border(g, x, y, w, h, grid ? 8 : 6, 1, C_LINE);
    int enabled = (mi >= 0 && (uint32_t)mi < g->mod_count && g->mods[mi].enabled);
    if (enabled || (selected && g->layout == LAYOUT_LIST))
        round_rect(g, x + 1, y + 9, 3, h - 18, 1, accent_col(g));

    int right = x + w - 12;
    if (control == 1) {
        right = x + w - 48;
    } else if (control == 2) {
        right = x + w - 42;
    } else if (value) {
        int value_w = text_w19(value);
        draw_fit19(g, x + w - 16 - (value_w > w - 190 ? w - 190 : value_w),
                   y + (grid ? 41 : 12), value, w - 190,
                   selected ? accent_col(g) : C_SUB);
        right = x + w - 190;
    }

    if (grid) {
        draw_fit24(g, x + 14, y + 3, title, right - (x + 18), C_TEXT);
        uint32_t sub_col = (r.kind >= 0 && (uint32_t)r.kind < g->mod_count && g->mods[r.kind].invalid)
            ? C_ERR : C_SUB;
        draw_fit19(g, x + 14, y + 39, sub, w - 28, sub_col);
    } else {
        int title_w = right - (x + 20);
        if (control == 2 || control == 3) {
            right = x + w - 170;
            title_w = right - (x + 20);
            draw_fit19(g, x + w - 158, y + 12, sub, 104, C_SUB);
        } else if (control == 0 && sub[0]) {
            right = x + w - 70;
            title_w = right - (x + 20);
            draw_fit19(g, x + w - 58, y + 12, sub, 48, C_ERR);
        }
        draw_fit19(g, x + 14, y + 12, title, title_w, C_TEXT);
    }

    if (control == 1 && mi >= 0) {
        draw_toggle_pill(g, x + w - 44, y + (h - 16) / 2, g->anim_knob[mi]);
    } else if (control == 1 && r.kind == MUI_ROW_APPEARANCE) {
        /* No appearance option uses a toggle currently. */
    } else if (control == 2) {
        draw_chevron(g, x + w - 20, y + h / 2, 6, 1, selected ? accent_col(g) : C_SUB);
    }
}

static void render_frame(mui_gfx_t *g) {
    gfx_reset_clip(g);
    fill_rect(g, 0, CONTENT_Y0, W, H - CONTENT_Y0, C_BG);
    /* Full-width hairline; the small left marker avoids guessing Tab 7's empty rect slot. */
    fill_rect(g, 0, CONTENT_Y0, W, 1, C_LINE);
    fill_rect(g, 18, CONTENT_Y0, 44, 2, accent_col(g));

    int enter_dy = ((256 - g->anim_enter) * 12) >> 8;
    int slide_dx = g->anim_slide_x >> 8;
    const char *title = "MODS";
    int title_x = 18;
    if (g->view_mode == VIEW_FOLDER && g->folder_idx >= 0) {
        title = g->folder_names[g->folder_idx];
        title_x = 56;
    } else if (g->view_mode == VIEW_SUBMENU && g->sub_mod_idx >= 0) {
        title = g->mods[g->sub_mod_idx].name;
        title_x = 56;
    } else if (g->view_mode == VIEW_APPEARANCE) {
        title = "Appearance";
        title_x = 56;
    }
    if (g->view_mode != VIEW_TOP) draw_chevron(g, 30, 87, 8, 0, C_TEXT);
    draw_fit24(g, title_x, 67, title, 270, C_TEXT);

    if (g->view_mode == VIEW_TOP) {
        uint32_t active_cnt = 0;
        for (uint32_t i = 0; i < g->mod_count; i++) if (g->mods[i].enabled) active_cnt++;
        char status[40], *p = status;
        p = put_uint(p, active_cnt); p = put_str(p, " ACTIVE  ");
        p = put_uint(p, g->row_count ? (uint32_t)(g->sel + 1) : 0u);
        p = put_str(p, "/"); p = put_uint(p, (uint32_t)g->row_count); *p = 0;
        round_rect(g, 382, 80, 7, 7, 3, active_cnt ? accent_col(g) : C_SUB);
        int sw = text_w19(status);
        if (sw > 146) sw = 146;
        draw_fit19(g, 398 + 136 - sw, 75, status, 136, active_cnt ? accent_col(g) : C_SUB);
        round_rect(g, 548, 73, 74, 28, 8, C_CARD);
        round_border(g, 548, 73, 74, 28, 8, 1, C_LINE);
        int stw = text_w19("STYLE");
        draw_fit19(g, 548 + (74 - stw) / 2, 77, "STYLE", 66, accent_col(g));
    } else if (g->row_count > 0) {
        char idx[24], *p = idx;
        p = put_uint(p, (uint32_t)(g->sel + 1)); p = put_str(p, " / ");
        p = put_uint(p, (uint32_t)g->row_count); *p = 0;
        draw_fit19(g, W - 28 - text_w19(idx), 76, idx, 120, C_SUB);
    }
    fill_rect(g, 0, MUI_HEADER_Y1, W, 1, C_LINE);

    int y0 = view_y0(g), y1 = view_y1(g);
    int scroll_px = g->anim_scroll_y >> 8;
    gfx_clip(g, 0, y0, W, y1 - y0);
    if (g->row_count == 0) {
        draw_fit24(g, (W - text_w24("No mods found")) / 2, 245, "No mods found", W - 36, C_SUB);
    } else {
        int row_count = content_row_count(g);
        int total_h = row_count * row_step(g);
        for (int i = 0; i < g->row_count; i++) {
            int item_row = g->layout == LAYOUT_GRID ? i / 2 : i;
            int x = g->layout == LAYOUT_GRID ? GRID_X0 + (i & 1) * GRID_XSTEP : LIST_X0;
            int y = y0 + item_row * row_step(g) - scroll_px + enter_dy;
            int w = g->layout == LAYOUT_GRID ? GRID_W : LIST_W;
            int h = card_height(g);
            if (y + h < y0 || y + h > y1) continue;
            draw_row(g, i, x + slide_dx, y, w, h, g->layout == LAYOUT_GRID);
        }

        /* Q8.8 focus outline glides in both axes in grid mode, with scroll tracking. */
        int fx = (g->anim_focus_x >> 8) + slide_dx;
        int fy = y0 + (g->anim_focus_y >> 8) - scroll_px + enter_dy;
        int fw = g->layout == LAYOUT_GRID ? GRID_W : LIST_W;
        int fh = card_height(g);
        round_border(g, fx, fy, fw, fh, g->layout == LAYOUT_GRID ? 8 : 6, 2, accent_col(g));

        int vis_h = y1 - y0;
        if (total_h > vis_h) {
            int max_s = total_h - vis_h;
            int bar_h = (int)u32_div((uint32_t)(vis_h * vis_h), (uint32_t)total_h);
            if (bar_h < 32) bar_h = 32;
            int bar_y = y0 + (int)u32_div((uint32_t)(scroll_px * (vis_h - bar_h)), (uint32_t)max_s);
            round_rect(g, W - 8, bar_y, 3, bar_h, 1, accent_col(g));
        }
    }

    gfx_reset_clip(g);
    if (g->anim_toast > 4 && g->toast_msg[0]) {
        int tw = text_w19(g->toast_msg) + 40;
        if (tw > W - 60) tw = W - 60;
        int tx = (W - tw) / 2;
        int ty = 398 + (((256 - g->anim_toast) * 28) >> 8);
        round_rect(g, tx, ty, tw, 36, 18, C_TOAST_BG);
        round_border(g, tx, ty, tw, 36, 18, 1, g->toast_col);
        draw_fit19(g, tx + 20, ty + 8, g->toast_msg, tw - 40, C_TEXT);
    }

    fill_rect(g, 0, MUI_FOOTER_Y0, W, 1, C_LINE);
    const char *hint;
    if (g->view_mode == VIEW_TOP) hint = "OK / Tap: Toggle   Wheel: Move   L/R: Tabs   MENU: Exit";
    else if (g->view_mode == VIEW_APPEARANCE) hint = "OK / Right: Change   Wheel: Move   Left: Back";
    else hint = "OK / Tap: Toggle   Wheel: Move   Left: Back   MENU: Exit";
    int hw = text_w19(hint);
    draw_fit19(g, (W - hw) / 2, 450, hint, W - 24, C_FAINT);
}

/* ---------------- Touch & Key Event Processing ---------------- */
static int is_touch_code(uint32_t code) {
    return (code >= 0x11013001u && code <= 0x11013004u) ||
           code == TP_CODE_A || code == TP_CODE_B || code == TP_CODE_C || code == TP_CODE_D;
}

static int is_dial_base(uint32_t base) {
    return base == KEY_WHEEL_BASE || base == KEY_DIAL1_BASE || base == KEY_DIAL2_BASE;
}

/* Returns: 1=press/tick, 0=release, -1=ignore/unrecognized */
static int classify_key(uint32_t code, int32_t status, uint16_t repeat,
                        uint32_t *out_base, int *out_delta) {
    uint32_t base = code & ~0xFu;
    uint32_t low = code & 0xFu;
    *out_base = base;
    *out_delta = 1;

    if (is_dial_base(base)) {
        if (low == 0xAu) { *out_delta = 1; return 1; }
        if (low == 0xBu) { *out_delta = -1; return 1; }
        if (low == 0u) {
            if (status > 0) { *out_delta = 1; return 1; }
            if (status < 0) { *out_delta = -1; return 1; }
            return -1;
        }
        return -1;
    }
    if (low == 2u) return 1;
    if (low == 1u) return 0;
    if (low == 0u) {
        if (status == 1 || status == 2 || repeat != 0u) return 1;
        if (status == 0) return 0;
    }
    return -1;
}

static void drain_dbg_logs(mui_state_t *st) {
    while (st->dbg_tail != st->dbg_head) {
        mui_dbg_t d = st->dbg[st->dbg_tail % DBG_SLOTS];
        st->dbg_tail++;
        mui_log(st, "ev_code", d.code);
        mui_log(st, "ev_xy", d.xy);
        mui_log(st, "ev_st", d.status);
        mui_log(st, "ev_rp", d.repeat);
    }
}

static void process_events(mui_state_t *st, mui_gfx_t *g, MlUiApi *api, uint32_t t_ms) {
    while (st->evt_tail != st->evt_head) {
        mui_evt_t e = st->evt[st->evt_tail % EVT_SLOTS];
        st->evt_tail++;

        if (is_touch_code(e.code)) {
            /* Native 640x480 OSD coordinates map 1:1 to the render canvas. */
            int lx = e.tp_x;
            int ly = (int)(e.tp_y < 0 ? 0 : e.tp_y);
            if (e.status == 1) {
                g->tp_down = 1;
                g->tp_dragging = 0;
                g->tp_start_x = g->tp_last_x = lx;
                g->tp_start_y = g->tp_last_y = ly;
                g->tp_scroll_start = g->target_scroll_y;
                g->tp_velocity_y = 0;
            } else if (e.status == 0) {
                if (g->tp_down) {
                    int dx = lx - g->tp_start_x;
                    int dy = ly - g->tp_start_y;
                    g->tp_down = 0;
                    if (!g->tp_dragging && iabs(dx) < 28 && iabs(dy) < 24) {
                        /* Tap */
                        if (g->view_mode != VIEW_TOP && ly >= CONTENT_Y0 && ly < MUI_LIST_Y0 && lx < 160) {
                            go_back(st, g, api);
                        } else if (g->view_mode == VIEW_TOP && ly >= CONTENT_Y0 && ly < MUI_HEADER_Y1 &&
                                   lx >= 544 && lx < 626) {
                            for (int i = 0; i < g->row_count; i++) {
                                if (g->rows[i].kind == MUI_ROW_APPEARANCE) { g->sel = i; break; }
                            }
                            activate_row(st, g, api, 1, t_ms);
                        } else if (g->row_count > 0) {
                            int scroll_px = g->anim_scroll_y >> 8;
                            int hit = g->layout == LAYOUT_GRID
                                ? mui_test_grid_hit(lx, ly, scroll_px, g->row_count)
                                : mui_test_list_hit(lx, ly, scroll_px, g->row_count);
                            if (hit >= 0) {
                                g->sel = hit;
                                ensure_sel_visible(g);
                                activate_row(st, g, api, 1, t_ms);
                            }
                        }
                    } else if (g->view_mode != VIEW_TOP && dx > 90 && iabs(dy) < 60) {
                        /* Swipe right to go back */
                        go_back(st, g, api);
                    } else if (g->tp_dragging) {
                        int ns = (g->target_scroll_y >> 8) + g->tp_velocity_y * 2;
                        int max_s = max_scroll_px(g);
                        if (ns < 0) ns = 0;
                        if (ns > max_s) ns = max_s;
                        g->target_scroll_y = ns << 8;
                    }
                }
                g->tp_dragging = 0;
            } else if (g->tp_down) {
                /* Move / drag */
                int dy = ly - g->tp_start_y;
                if (iabs(dy) > 14) g->tp_dragging = 1;
                if (g->tp_dragging) {
                    int max_s = max_scroll_px(g);
                    int ns = (g->tp_scroll_start >> 8) - dy;
                    if (ns < 0) ns = 0;
                    if (ns > max_s) ns = max_s;
                    g->target_scroll_y = ns << 8;
                    g->tp_velocity_y = g->tp_last_y - ly;
                }
                g->tp_last_x = lx;
                g->tp_last_y = ly;
            }
            continue;
        }

        uint32_t base = 0u;
        int delta = 1;
        int kind = classify_key(e.code, e.status, e.repeat, &base, &delta);
        if (kind != 1) continue;

        if (is_dial_base(base)) {
            if (g->view_mode == VIEW_SUBMENU && g->sel > 0) {
                activate_row(st, g, api, delta, t_ms);
            } else if (g->row_count > 0) {
                g->sel += delta;
                if (g->sel < 0) g->sel = g->row_count - 1;
                if (g->sel >= g->row_count) g->sel = 0;
                ensure_sel_visible(g);
            }
            continue;
        }

        if (base == KEY_UP_BASE && g->row_count > 0) {
            g->sel = mui_test_nav_step(g->sel, g->row_count, g->layout, 1, -1);
            ensure_sel_visible(g);
        } else if (base == KEY_DOWN_BASE && g->row_count > 0) {
            g->sel = mui_test_nav_step(g->sel, g->row_count, g->layout, 1, 1);
            ensure_sel_visible(g);
        } else if (base == KEY_CENTER_BASE) {
            activate_row(st, g, api, 1, t_ms);
        } else if (base == KEY_RIGHT_BASE && (g->view_mode == VIEW_SUBMENU || g->view_mode == VIEW_APPEARANCE)) {
            activate_row(st, g, api, 1, t_ms);
        } else if (base == KEY_LEFT_BASE && g->view_mode != VIEW_TOP) {
            if (g->view_mode == VIEW_SUBMENU && g->sel > 0) {
                activate_row(st, g, api, -1, t_ms);
            } else {
                go_back(st, g, api);
            }
        }
    }
}

/* ---------------- 60 FPS Single-Owner Render Thread ---------------- */
__attribute__((noreturn, used)) static void mui_thread(void) {
    mui_state_t *st = (mui_state_t *)__smod_bss;
    uint32_t my_gen = st->thread_gen;
    st->thread_alive = 1u;
    sc3(172 /* prctl */, 15 /* PR_SET_NAME */, (long)"ModsUI", 0);
    mui_log(st, "thread", my_gen);

    mui_gfx_t *g = (mui_gfx_t *)st->gfx_mem;
    if (!g) {
        uint32_t sz = (sizeof(mui_gfx_t) + 0xfffu) & ~0xfffu;
        long m = sc6(192 /* mmap2 */, 0, (long)sz, 3, 0x22, -1, 0);
        if (m < 0 && m > -4096) {
            mui_log(st, "gfx_oom", (uint32_t)m);
            st->thread_alive = 0u;
            sc3(1 /* exit */, 0, 0, 0);
        }
        g = (mui_gfx_t *)m;
        st->gfx_mem = g;
    }
    gfx_init_tables(g);

    uint32_t last_enter_seq = 0u;
    uint32_t yielded_seq = 0u;
    uint32_t has_yielded = 0u;
    uint32_t last_full_repaint_ms = 0u;
    uint32_t was_active = 0u;
    uint32_t need_redraw = 0u;

    for (;;) {
        if (st->thread_gen != my_gen) {
            if (was_active || st->clear_pending) {
                clear_osd_transparent(st, g);
                st->clear_pending = 0u;
            }
            mui_log(st, "thread_exit", my_gen);
            st->thread_alive = 0u;
            sc3(1 /* exit */, 0, 0, 0);
        }
        drain_dbg_logs(st);
        uint32_t t = now_ms();
        if (st->menu_down_ms && (int32_t)(t - st->menu_down_ms) > (int32_t)ESCAPE_MS)
            st->escape = 1u;

        if (!st->on || st->escape) {
            if (was_active || st->clear_pending) {
                st->ui_active = 0u;
                st->in_subview = 0u;
                MlUiApi *a = get_ui_api(st);
                if (a) a->ui_active = 0u;
                clear_osd_transparent(st, g);
                st->clear_pending = 0u;
                was_active = 0u;
                has_yielded = 0u;
            }
            sleep_ms(40u);
            continue;
        }

        if (!st->osd_a || !st->shim_slot_addr) {
            if (!discover_maps(st)) { sleep_ms(200u); continue; }
            mui_log(st, "maps_ok", (uint32_t)st->osd_a);
        }

        MlUiApi *api = get_ui_api(st);
        st->cached_api = (uint32_t)api;
        if (!api) { sleep_ms(100u); continue; }

        if (st->clear_pending) {
            st->ui_active = 0u;
            st->in_subview = 0u;
            api->ui_active = 0u;
            clear_osd_transparent(st, g);
            st->clear_pending = 0u;
            if (was_active) {
                yielded_seq = api->enter_seq;
                has_yielded = 1u;
                was_active = 0u;
                mui_log(st, "yield_clear", yielded_seq);
            }
            sleep_ms(25u);
            continue;
        }

        if (!api->on_mods_tab) {
            has_yielded = 0u;
            if (was_active) {
                st->ui_active = 0u;
                st->in_subview = 0u;
                api->ui_active = 0u;
                clear_osd_transparent(st, g);
                was_active = 0u;
                mui_log(st, "leave_tab", 0u);
            }
            sleep_ms(25u);
            continue;
        }

        uint32_t seq = api->enter_seq;
        if (has_yielded) {
            /* Stay yielded until Sony refreshes Tab 7 again (new enter_seq). */
            if (seq == yielded_seq) {
                sleep_ms(25u);
                continue;
            }
            has_yielded = 0u;
        }

        /* Entered or refreshed Tab 7 (Mods) */
        if (!was_active || seq != last_enter_seq) {
            last_enter_seq = seq;
            if (!was_active) {
                /* Wait briefly in small steps so MENU spam aborts entry immediately. */
                int aborted = 0;
                for (int w = 0; w < 6; w++) {
                    sleep_ms(10u);
                    if (!api->on_mods_tab || !st->on || st->escape || st->clear_pending) {
                        aborted = 1;
                        break;
                    }
                }
                if (aborted) continue;
                g->view_mode = VIEW_TOP;
                g->sel = 0;
                g->target_scroll_y = 0;
                g->anim_scroll_y = 0;
                g->anim_focus_y = 0;
                g->anim_slide_x = 0;
                g->anim_enter = 0;
                st->in_subview = 0u;
                st->evt_tail = st->evt_head;
                sync_model(g, api);
                for (uint32_t i = 0; i < g->mod_count && i < MAX_MODS; i++)
                    g->anim_knob[i] = g->mods[i].enabled ? 256 : 0;
                st->ui_active = 1u;
                api->ui_active = 1u;
                __sync_synchronize();
                was_active = 1u;
                last_full_repaint_ms = now_ms();
                mui_log(st, "enter_tab", g->mod_count);
            } else {
                sync_model(g, api);
            }
            g->force_full = 1;
            need_redraw = 1u;
        }

        if (!st->ui_active) {
            /* Yielded by MENU / MOVIE / SHUTTER / MODEDIAL / action mod */
            api->ui_active = 0u;
            clear_osd_transparent(st, g);
            yielded_seq = api->enter_seq;
            has_yielded = 1u;
            was_active = 0u;
            st->in_subview = 0u;
            sleep_ms(25u);
            continue;
        }

        if (st->evt_tail != st->evt_head) {
            process_events(st, g, api, t);
            need_redraw = 1u;
            if (!st->ui_active || st->clear_pending) {
                api->ui_active = 0u;
                clear_osd_transparent(st, g);
                st->clear_pending = 0u;
                yielded_seq = api->enter_seq;
                has_yielded = 1u;
                was_active = 0u;
                st->in_subview = 0u;
                continue;
            }
        }

        int moving = step_animations(g, t);
        if (moving || need_redraw) {
            render_frame(g);
            flush_to_osd(st, g);
            need_redraw = 0u;
            last_full_repaint_ms = t;
            sleep_ms(33u); /* ~30 FPS keeps /dev/stream bus clean with zero tearing */
        } else {
            if ((uint32_t)(t - last_full_repaint_ms) >= FULL_REPAINT_MS) {
                repair_damaged_lines(st, g);
                last_full_repaint_ms = t;
            }
            sleep_ms(16u); /* responsive input polling, zero OSD writes when clean */
        }
    }
}

static void start_thread(mui_state_t *st) {
    st->thread_gen++;
    for (int w = 0; w < 20 && st->thread_alive; w++) sleep_ms(10u);
    long stk = (long)st->stack_mem;
    if (!stk) {
        stk = sc6(192, 0, 65536, 3, 0x22, -1, 0);
        if (stk < 0 && stk > -4096) { mui_log(st, "stack_fail", (uint32_t)stk); return; }
        st->stack_mem = (void *)stk;
    }
    register long r0 __asm__("r0") = 0x00050f00; /* VM|FS|FILES|SIGHAND|THREAD|SYSVSEM */
    register long r1 __asm__("r1") = stk + 65536 - 64;
    register long r2 __asm__("r2") = 0, r3 __asm__("r3") = 0, r4 __asm__("r4") = 0;
    register long r5 __asm__("r5") = (long)mui_thread;
    register long r7 __asm__("r7") = 120;        /* clone */
    __asm__ volatile(
        "svc #0\n\t"
        "cmp r0, #0\n\t"
        "bne 1f\n\t"
        "blx r5\n\t"
        "movs r7, #1\n\t"
        "svc #0\n\t"
        "1:\n\t"
        : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory", "cc", "lr");
    mui_log(st, "clone", (uint32_t)r0);
}

/* ---------------- InfraInput::SendAttachEvent hook ---------------- */
/* Keep this callback lock-free and free of file I/O syscalls. */
__attribute__((visibility("default")))
void mui_send_hook(void *self, void *node, void *ev) {
    mui_state_t *st = (mui_state_t *)__smod_bss;
    if (ev && st->on && !st->escape) {
        const volatile uint32_t *e = (const volatile uint32_t *)ev;
        uint32_t code = e[0], status = e[2];
        uint32_t base = 0u;
        int delta = 1;
        int kind = classify_key(code, (int32_t)status, (uint16_t)e[5], &base, &delta);

        if (base == KEY_MENU_BASE) {
            if (kind == 1) st->menu_down_ms = now_ms() | 1u;
            else if (kind == 0) st->menu_down_ms = 0u;
        }

        if (st->ui_active) {
            if (st->dbg_logged < 12u) {
                uint32_t dh = st->dbg_head;
                if (dh - st->dbg_tail < DBG_SLOTS) {
                    mui_dbg_t *ds = &st->dbg[dh % DBG_SLOTS];
                    ds->code = code;
                    ds->xy = e[1];
                    ds->status = status;
                    ds->repeat = (uint32_t)(uint16_t)e[5];
                    __sync_synchronize();
                    st->dbg_head = dh + 1u;
                    st->dbg_logged++;
                }
            }
            /* Touch events: e[1] packs y in low 16 bits, x in high 16 bits (640x480 OSD space). */
            if (is_touch_code(code)) {
                int16_t tx = (int16_t)(e[1] >> 16);
                int16_t ty = (int16_t)(e[1] & 0xFFFFu);
                /* Sony owns taps on the stock top tab bar (y < 66). */
                if (ty >= 0 && ty < CONTENT_Y0) {
                    mui_original_send(self, node, ev);
                    return;
                }
                uint32_t h = st->evt_head;
                if (h - st->evt_tail < EVT_SLOTS) {
                    mui_evt_t *slot = &st->evt[h % EVT_SLOTS];
                    slot->code = code;
                    slot->status = (int32_t)status;
                    slot->tp_x = tx;
                    slot->tp_y = ty;
                    slot->repeat = (uint16_t)e[5];
                    __sync_synchronize();
                    st->evt_head = h + 1u;
                }
                return;
            }

            /* MENU / MOVIE / SHUTTER / MODEDIAL yield synchronously and clear OSD. */
            if (base == KEY_MENU_BASE || base == KEY_MOVIE_BASE ||
                base == KEY_SHUTTER_BASE || base == KEY_MODEDIAL_BASE) {
                if (kind == 1 || base == KEY_MODEDIAL_BASE) {
                    st->ui_active = 0u;
                    st->in_subview = 0u;
                    st->clear_pending = 1u;
                    MlUiApi *api = (MlUiApi *)st->cached_api;
                    if (api) api->ui_active = 0u;
                    __sync_synchronize();
                }
                mui_original_send(self, node, ev);
                return;
            }

            /* At top-level Mods list, Left/Right pass through to switch Sony stock tabs. */
            if (!st->in_subview && (base == KEY_LEFT_BASE || base == KEY_RIGHT_BASE)) {
                mui_original_send(self, node, ev);
                return;
            }

            /* Navigation & dial events (both base+status and suffixed IDs) are owned by ModsUI. */
            if (base == KEY_UP_BASE || base == KEY_DOWN_BASE || base == KEY_CENTER_BASE ||
                base == KEY_LEFT_BASE || base == KEY_RIGHT_BASE || is_dial_base(base)) {
                if (kind == 1) {
                    uint32_t h = st->evt_head;
                    if (h - st->evt_tail < EVT_SLOTS) {
                        mui_evt_t *slot = &st->evt[h % EVT_SLOTS];
                        slot->code = code;
                        slot->status = (int32_t)status;
                        slot->tp_x = 0;
                        slot->tp_y = 0;
                        slot->repeat = (uint16_t)e[5];
                        __sync_synchronize();
                        st->evt_head = h + 1u;
                    }
                }
                return;
            }
        }
    }
    mui_original_send(self, node, ev);
}

__attribute__((visibility("default")))
int mui_life(int on) {
    mui_state_t *st = (mui_state_t *)__smod_bss;
    st->escape = 0u;
    st->on = (uint32_t)(on ? 1u : 0u);
    if (!on) {
        st->ui_active = 0u;
        st->in_subview = 0u;
        st->clear_pending = 1u;
        MlUiApi *api = (MlUiApi *)st->cached_api;
        if (api) api->ui_active = 0u;
        __sync_synchronize();
    }
    mui_log(st, on ? "ON" : "OFF", st->thread_gen);
    if (on) start_thread(st);
    return 0;
}
