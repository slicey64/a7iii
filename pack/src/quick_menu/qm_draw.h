#ifndef QM_DRAW_H
#define QM_DRAW_H

#include <stdint.h>

#define QM_OSD_W       640u
#define QM_OSD_H       480u
#define QM_OSD_BYTES   (QM_OSD_W * QM_OSD_H * 2u)
#define QM_PANEL_X     40u
#define QM_PANEL_Y     32u
#define QM_PANEL_W     560u
#define QM_PANEL_H     416u
#define QM_PANEL_BYTES (QM_PANEL_W * QM_PANEL_H * 2u)
#define QM_PANEL_STRIPS 6u
#define QM_TILE_W      168u
#define QM_TILE_H      168u
#define QM_TILE_GAP_X  10u
#define QM_TILE_GAP_Y  16u
#define QM_TILE_X0     54u
#define QM_TILE_Y0     72u

struct qm_view {
    uint32_t selected;
    uint32_t frame_count;
    uint32_t last_event;
    uint32_t wb_mode;
    uint32_t style_id;
    uint32_t dro_auto;
    uint32_t flushed;
};

void qm_draw_panel(volatile uint16_t *fb, const struct qm_view *view);
void qm_draw_tile(volatile uint16_t *fb, unsigned tile, const struct qm_view *view);
void qm_blit_panel(volatile uint16_t *osd, const volatile uint16_t *backbuffer);
void qm_blit_panel_strip(volatile uint16_t *osd, const volatile uint16_t *backbuffer,
                         unsigned strip);
void qm_clear_panel(volatile uint16_t *fb);
uint32_t qm_panel_damage_mask(const volatile uint16_t *fb);

#endif
