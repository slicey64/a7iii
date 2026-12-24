#include "qm_draw.h"

static const uint8_t *glyph5x7(char c) {
    if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
    static const uint8_t g_space[5] = {0,0,0,0,0};
    static const uint8_t g_slash[5] = {0x20,0x10,0x08,0x04,0x02};
    static const uint8_t g_colon[5] = {0x00,0x36,0x36,0x00,0x00};
    static const uint8_t g_dash[5] = {0x08,0x08,0x08,0x08,0x08};
    static const uint8_t g_dot[5] = {0x00,0x60,0x60,0x00,0x00};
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
    if (c == '/') return g_slash;
    if (c == ':') return g_colon;
    if (c == '-') return g_dash;
    if (c == '.') return g_dot;
    return g_space;
}

static void fill_rect(volatile uint16_t *fb, uint32_t x, uint32_t y,
                      uint32_t w, uint32_t h, uint16_t color) {
    if (x < QM_PANEL_X || y < QM_PANEL_Y ||
        x >= QM_PANEL_X + QM_PANEL_W || y >= QM_PANEL_Y + QM_PANEL_H) return;
    x -= QM_PANEL_X;
    y -= QM_PANEL_Y;
    if (w > QM_PANEL_W - x) w = QM_PANEL_W - x;
    if (h > QM_PANEL_H - y) h = QM_PANEL_H - y;
    for (uint32_t py = y; py < y + h; py++)
        for (uint32_t px = x; px < x + w; px++)
            fb[py * QM_PANEL_W + px] = color;
}

static void border_rect(volatile uint16_t *fb, uint32_t x, uint32_t y,
                        uint32_t w, uint32_t h, uint16_t color) {
    if (!w || !h) return;
    fill_rect(fb, x, y, w, 1u, color);
    fill_rect(fb, x, y + h - 1u, w, 1u, color);
    fill_rect(fb, x, y, 1u, h, color);
    fill_rect(fb, x + w - 1u, y, 1u, h, color);
}

static void draw_char(volatile uint16_t *fb, uint32_t x, uint32_t y,
                      char c, uint16_t color, unsigned scale) {
    const uint8_t *glyph = glyph5x7(c);
    for (unsigned cx = 0; cx < 5u; cx++) {
        for (unsigned ry = 0; ry < 7u; ry++) {
            if (((glyph[cx] >> ry) & 1u) == 0u) continue;
            fill_rect(fb, x + cx * scale, y + ry * scale, scale, scale, color);
        }
    }
}

static void draw_text(volatile uint16_t *fb, uint32_t x, uint32_t y,
                      const char *text, uint16_t color, unsigned scale) {
    uint32_t step = 6u * scale;
    for (unsigned i = 0; text[i] && x + 5u * scale < QM_PANEL_X + QM_PANEL_W; i++, x += step)
        draw_char(fb, x, y, text[i], color, scale);
}

static unsigned tile_x(unsigned tile) {
    return QM_TILE_X0 + (tile % 3u) * (QM_TILE_W + QM_TILE_GAP_X);
}

static unsigned tile_y(unsigned tile) {
    return QM_TILE_Y0 + (tile / 3u) * (QM_TILE_H + QM_TILE_GAP_Y);
}

static void hex8(char *out, uint32_t value) {
    static const char digits[] = "0123456789ABCDEF";
    for (unsigned i = 0; i < 8u; i++) out[i] = digits[(value >> (28u - i * 4u)) & 15u];
    out[8] = '\0';
}

void qm_draw_tile(volatile uint16_t *fb, unsigned tile, const struct qm_view *view) {
    if (tile >= 6u) return;
    uint32_t x = tile_x(tile), y = tile_y(tile);
    uint16_t bg = tile == view->selected ? 0x334fu : 0x2238u;
    uint16_t edge = tile == view->selected ? 0xffffu : 0x778fu;
    fill_rect(fb, x, y, QM_TILE_W, QM_TILE_H, bg);
    border_rect(fb, x, y, QM_TILE_W, QM_TILE_H, edge);
    if (tile == 0u) draw_text(fb, x + 10u, y + 22u, "WB CYCLE", 0xffffu, 1u);
    else if (tile == 1u) draw_text(fb, x + 10u, y + 22u, "CREATIVE STYLE", 0xffffu, 1u);
    else if (tile == 2u) draw_text(fb, x + 10u, y + 22u, "DRO TOGGLE", 0xffffu, 1u);
    else if (tile == 3u) draw_text(fb, x + 10u, y + 22u, "LOG DUMP", 0xffffu, 1u);
    else if (tile == 4u) draw_text(fb, x + 10u, y + 22u, "FPS / FRAME", 0xffffu, 1u);
    else draw_text(fb, x + 10u, y + 22u, "CLOSE", 0xffffu, 1u);

    char value[20];
    value[0] = '\0';
    unsigned scale = 2u;
    switch (tile) {
    case 0:
        if (view->wb_mode == 14u) {
            value[0] = '5'; value[1] = '6'; value[2] = '0'; value[3] = '0';
            value[4] = 'K'; value[5] = '\0';
        } else {
            value[0] = 'A'; value[1] = 'W'; value[2] = 'B'; value[3] = '\0';
        }
        break;
    case 1:
        value[0] = 'S'; value[1] = 'T'; value[2] = 'Y'; value[3] = 'L'; value[4] = 'E'; value[5] = ' ';
        value[6] = (char)('0' + (view->style_id / 10u) % 10u);
        value[7] = (char)('0' + view->style_id % 10u); value[8] = '\0';
        break;
    case 2:
        if (view->dro_auto) {
            value[0] = 'A'; value[1] = 'U'; value[2] = 'T'; value[3] = 'O'; value[4] = '\0';
        } else {
            value[0] = 'O'; value[1] = 'F'; value[2] = 'F'; value[3] = '\0';
        }
        break;
    case 3:
        value[0] = 'L'; value[1] = 'A'; value[2] = 'S'; value[3] = 'T'; value[4] = ' ';
        hex8(value + 5u, view->last_event);
        value[13] = '\0';
        scale = 1u;
        break;
    case 4:
        value[0] = 'F'; value[1] = 'P'; value[2] = 'S'; value[3] = ' ';
        value[4] = 'P'; value[5] = 'A'; value[6] = 'U'; value[7] = 'S';
        value[8] = 'E'; value[9] = 'D'; value[10] = '\0';
        scale = 1u;
        break;
    default:
        value[0] = 'H'; value[1] = 'I'; value[2] = 'D'; value[3] = 'E'; value[4] = '\0';
        break;
    }
    draw_text(fb, x + 10u, y + 72u, value, 0xffffu, scale);
    if (tile == 3u) {
        draw_text(fb, x + 10u, y + 126u, view->flushed ? "FLUSHED" : "ENTER DUMP", 0xccffu, 1u);
    } else if (tile == 4u) {
        draw_text(fb, x + 10u, y + 126u, "COUNTER PAUSED", 0xccffu, 1u);
    }
}

void qm_draw_panel(volatile uint16_t *fb, const struct qm_view *view) {
    fill_rect(fb, QM_PANEL_X, QM_PANEL_Y, QM_PANEL_W, QM_PANEL_H, 0x000cu);
    border_rect(fb, QM_PANEL_X, QM_PANEL_Y, QM_PANEL_W, QM_PANEL_H, 0xffffu);
    draw_text(fb, QM_PANEL_X + 194u, QM_PANEL_Y + 16u, "QUICK MENU", 0xffffu, 2u);
    for (unsigned i = 0; i < 6u; i++) qm_draw_tile(fb, i, view);
    draw_text(fb, QM_PANEL_X + 202u, QM_PANEL_Y + QM_PANEL_H - 20u,
              "MENU CLOSES", 0xccccu, 1u);
}

static void qm_blit_rows(volatile uint16_t *osd, const volatile uint16_t *backbuffer,
                         uint32_t row0, uint32_t row1) {
    for (uint32_t row = row0; row < row1; row++) {
        volatile uint32_t *dst = (volatile uint32_t *)(uintptr_t)
            &osd[(QM_PANEL_Y + row) * QM_OSD_W + QM_PANEL_X];
        const volatile uint32_t *src = (const volatile uint32_t *)(uintptr_t)
            &backbuffer[row * QM_PANEL_W];
        for (uint32_t x = 0; x < QM_PANEL_W / 2u; x++) dst[x] = src[x];
    }
}

void qm_blit_panel(volatile uint16_t *osd, const volatile uint16_t *backbuffer) {
    if (!osd || !backbuffer) return;
    __asm__ volatile("dmb sy" ::: "memory");
    qm_blit_rows(osd, backbuffer, 0u, QM_PANEL_H);
    __asm__ volatile("dmb sy" ::: "memory");
}

void qm_blit_panel_strip(volatile uint16_t *osd, const volatile uint16_t *backbuffer,
                         unsigned strip) {
    if (!osd || !backbuffer || strip >= QM_PANEL_STRIPS) return;
    uint32_t row0 = ((uint32_t)strip * QM_PANEL_H) / QM_PANEL_STRIPS;
    uint32_t row1 = ((uint32_t)(strip + 1u) * QM_PANEL_H) / QM_PANEL_STRIPS;
    __asm__ volatile("dmb sy" ::: "memory");
    qm_blit_rows(osd, backbuffer, row0, row1);
    __asm__ volatile("dmb sy" ::: "memory");
}

void qm_clear_panel(volatile uint16_t *fb) {
    for (uint32_t y = 0; y < QM_PANEL_H; y++) {
        volatile uint16_t *row = &fb[(QM_PANEL_Y + y) * QM_OSD_W + QM_PANEL_X];
        for (uint32_t x = 0; x < QM_PANEL_W; x++) row[x] = 0u;
    }
}

uint32_t qm_panel_damage_mask(const volatile uint16_t *fb) {
    if (!fb) return 0;
    const uint32_t x = QM_PANEL_X + 5u;
    uint32_t damaged = 0u;
    for (uint32_t strip = 0u; strip < QM_PANEL_STRIPS; strip++) {
        uint32_t row0 = (strip * QM_PANEL_H) / QM_PANEL_STRIPS;
        uint32_t row1 = ((strip + 1u) * QM_PANEL_H) / QM_PANEL_STRIPS;
        uint32_t row = row0 + (row1 - row0) / 2u;
        if (fb[(QM_PANEL_Y + row) * QM_OSD_W + x] != 0x000cu) damaged |= 1u << strip;
    }
    return damaged;
}
