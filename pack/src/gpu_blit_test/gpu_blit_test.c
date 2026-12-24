/* Offline-testable PRH1 slot-6 drawing probe. This uses Sony fillRect only;
 * no direct GLES calls, /dev/stream writes, worker thread, or AUTO_ON. */
#include <stdint.h>
#include "../common/a7_pr_hub.h"

#define GPU_SLOT 6u
#define GPU_LOG "/tmp_bt/mods/gpu_blit_test.log"
#define GPU_LOG_APPEND ML_O_WR_CREAT_APP
#define GPU_LOG_TRUNC  ML_O_WR_CREAT_TRUNC

extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
extern const uint32_t gpu_obj_api[] __attribute__((visibility("hidden")));
extern void gpu_post_render_callback(void) __attribute__((visibility("hidden")));

typedef struct { uint8_t r, g, b, a; } gpu_color_t;
typedef struct { int16_t x, y, w, h; } gpu_rect16_t;

typedef struct {
    volatile uint32_t on;
    volatile uint32_t frames;
    volatile uint32_t first_frame_logged;
    volatile uint32_t guard_bits;
    volatile uint32_t gfxeng;
} gpu_state_t;

#define G ((volatile gpu_state_t *)(__smod_bss + 16u))

static const uint8_t SYS_GET_INSTANCE_FP[16] = {
    0x03, 0x4b, 0x04, 0x4a, 0x7b, 0x44, 0x80, 0xb5,
    0x00, 0xaf, 0x9b, 0x58, 0x18, 0x68, 0x80, 0xbd
};
static const uint8_t POST_RENDER_FP[16] = {
    0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46,
    0x00, 0xaf, 0x9b, 0xb1, 0xd0, 0xf8, 0x2c, 0x32
};

static uint32_t gpu_fp_match(uint32_t thumb_addr, const uint8_t expected[16]) {
    const volatile uint8_t *actual =
        (const volatile uint8_t *)(uintptr_t)(thumb_addr & ~1u);
    for (uint32_t i = 0; i < 16u; ++i)
        if (actual[i] != expected[i]) return 0u;
    return 1u;
}

static uint32_t gpu_guards(void) {
    uint32_t bits = 0u;
    if (gpu_fp_match(gpu_obj_api[0], SYS_GET_INSTANCE_FP)) bits |= 1u;
    if (gpu_fp_match(gpu_obj_api[1], POST_RENDER_FP)) bits |= 2u;
    return bits;
}

static void gpu_draw_marker(void *canvas) {
    static const gpu_color_t mark = { 0xffu, 0x20u, 0xe0u, 0xffu };
    gpu_rect16_t rects[4] = {
        { 8, 70, 24, 2 },
        { 8, 88, 24, 2 },
        { 8, 72, 2, 16 },
        { 30, 72, 2, 16 }
    };
    typedef void (*fill_rect_fn)(void *, const gpu_color_t *, const gpu_rect16_t *);
    fill_rect_fn fill = (fill_rect_fn)gpu_obj_api[5];
    for (uint32_t i = 0; i < 4u; ++i) fill(canvas, &mark, &rects[i]);
}

__attribute__((used, visibility("hidden")))
void gpu_post_render_body(void) {
    volatile gpu_state_t *s = G;
    if (!s->on) return;
    uint32_t count = ++s->frames;
    if (!s->first_frame_logged) {
        s->first_frame_logged = 1u;
        ml_log_to(GPU_LOG, GPU_LOG_APPEND, "frames", count);
    }

    typedef void *(*get_canvas_fn)(void);
    typedef void (*begin_scene_fn)(const void *);
    typedef void (*end_scene_fn)(void);
    void *canvas = ((get_canvas_fn)gpu_obj_api[2])();
    if (!canvas) return;

    uint32_t in_scene = (*(const volatile uint8_t *)((const uint8_t *)canvas + 0x404u)) & 1u;
    if (!in_scene) ((begin_scene_fn)gpu_obj_api[3])((const void *)0);
    gpu_draw_marker(canvas);
    if (!in_scene) ((end_scene_fn)gpu_obj_api[4])();
}

static void gpu_log_on(uint32_t base, uint32_t guards, uint32_t hub_ok) {
    ml_log_to(GPU_LOG, GPU_LOG_TRUNC, "base", base);
    ml_log_to(GPU_LOG, GPU_LOG_APPEND, "guards", guards);
    ml_log_to(GPU_LOG, GPU_LOG_APPEND, "hub_ok", hub_ok);
    ml_log_to(GPU_LOG, GPU_LOG_APPEND, "tex_ok", 0u);
}

__attribute__((used))
void gpu_life(int on) {
    volatile gpu_state_t *s = G;
    if (!on) {
        s->on = 0u;
        __sync_synchronize();
        uint32_t off_ok = 0u;
        uint32_t guards = gpu_guards();
        if (guards == 3u) {
            typedef uint8_t *(*get_instance_fn)(void);
            uint8_t *ge = ((get_instance_fn)gpu_obj_api[0])();
            if (ge) {
                s->gfxeng = (uint32_t)(uintptr_t)ge;
                off_ok = (uint32_t)prh_unregister(ge, GPU_SLOT);
            }
        }
        ml_log_to(GPU_LOG, GPU_LOG_APPEND, "frames", s->frames);
        ml_log_to(GPU_LOG, GPU_LOG_APPEND, "off_ok", off_ok);
        return;
    }

    s->on = 0u;
    s->frames = 0u;
    s->first_frame_logged = 0u;
    s->gfxeng = 0u;
    uint32_t guards = gpu_guards();
    if (guards != 3u) {
        gpu_log_on(gpu_obj_api[0] & ~1u, guards, 0u);
        return;
    }

    typedef uint8_t *(*get_instance_fn)(void);
    uint8_t *ge = ((get_instance_fn)gpu_obj_api[0])();
    if (!ge) {
        gpu_log_on(gpu_obj_api[0] & ~1u, guards, 0u);
        return;
    }

    s->gfxeng = (uint32_t)(uintptr_t)ge;
    s->on = 1u;
    __sync_synchronize();
    uint32_t hub_ok = (uint32_t)prh_register(
        ge, GPU_SLOT, (uint32_t)(uintptr_t)&gpu_post_render_callback);
    if (!hub_ok) s->on = 0u;
    __sync_synchronize();
    gpu_log_on(gpu_obj_api[0] & ~1u, guards, hub_ok);
}
