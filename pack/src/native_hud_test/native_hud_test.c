#include <stdint.h>
#include <stddef.h>

#define NHT_MAGIC 0x4e485454u
#define NHT_W 640u
#define NHT_H 480u
#define NHT_ALLOC_BYTES 0x400u
#define NHT_BITMAP_FALLBACK_PITCH 640u
#define NHT_LAYER_NAME "A7M3_NATIVE_HUD_TEST"
#ifndef NHT_STOP_STAGE
#define NHT_STOP_STAGE 1
#endif
#if NHT_STOP_STAGE < 1 || NHT_STOP_STAGE > 3
#error "NHT_STOP_STAGE must be 1, 2, or 3"
#endif

extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));

struct nht_state {
    uint32_t magic;
    uint32_t active;
    uint32_t lib_base;
    uint32_t widget;
    uint32_t layer;
    uint32_t bitmap;
    uint32_t gfx_image;
    uint32_t layer_id;
    int32_t log_tmp_fd;
};

_Static_assert(sizeof(struct nht_state) <= 64u, "NativeHudTest BSS contract");
#define NHT_STATE ((volatile struct nht_state *)__smod_bss)

static void nht_hex(uint32_t value);

static long nht_sc3(long nr, long a0, long a1, long a2) {
    register long r0 __asm__("r0") = a0;
    register long r1 __asm__("r1") = a1;
    register long r2 __asm__("r2") = a2;
    register long r7 __asm__("r7") = nr;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static long nht_sc6(long nr, long a0, long a1, long a2,
                    long a3, long a4, long a5) {
    register long r0 __asm__("r0") = a0;
    register long r1 __asm__("r1") = a1;
    register long r2 __asm__("r2") = a2;
    register long r3 __asm__("r3") = a3;
    register long r4 __asm__("r4") = a4;
    register long r5 __asm__("r5") = a5;
    register long r7 __asm__("r7") = nr;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3),
                     "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}

static void nht_write(const char *s) {
    if (!s) return;
    uint32_t n = 0;
    while (s[n] != '\0') n++;
    if (n == 0u) return;
    if (NHT_STATE->log_tmp_fd >= 0)
        (void)nht_sc3(4, NHT_STATE->log_tmp_fd, (long)s, n);
}

static void nht_flush_logs(void) {
    if (NHT_STATE->log_tmp_fd >= 0) (void)nht_sc3(118, NHT_STATE->log_tmp_fd, 0, 0);
}

static void nht_checkpoint(const char *name) {
    nht_write(name);
    nht_write("\n");
    nht_flush_logs();
}

static void nht_checkpoint_value(const char *prefix, uint32_t value) {
    nht_write(prefix);
    nht_hex(value);
    nht_write("\n");
    nht_flush_logs();
}

static void nht_close_logs(void) {
    nht_flush_logs();
    if (NHT_STATE->log_tmp_fd >= 0) (void)nht_sc3(6, NHT_STATE->log_tmp_fd, 0, 0);
    NHT_STATE->log_tmp_fd = -1;
}

static void nht_hex(uint32_t value) {
    static const char digits[] = "0123456789abcdef";
    char out[11] = {'0', 'x', '0', '0', '0', '0', '0', '0', '0', '0', '\0'};
    for (uint32_t i = 0; i < 8u; i++) {
        uint32_t shift = (7u - i) * 4u;
        out[2u + i] = digits[(value >> shift) & 0xfu];
    }
    nht_write(out);
}

static void nht_log_value(const char *label, uint32_t value) {
    nht_write(label);
    nht_hex(value);
    nht_write("\n");
}

#if NHT_STOP_STAGE >= 2
static void nht_log_result(const char *label, int32_t value) {
    nht_log_value(label, (uint32_t)value);
}
#endif

static int nht_has_libobj(const char *line) {
    static const char needle[] = "libObj.so";
    for (uint32_t i = 0; line[i] != '\0'; i++) {
        uint32_t j = 0;
        while (needle[j] != '\0' && line[i + j] == needle[j]) j++;
        if (needle[j] == '\0') return 1;
    }
    return 0;
}

static int nht_parse_hex(const char **cursor, uint32_t *out) {
    const char *p = *cursor;
    uint32_t value = 0;
    uint32_t count = 0;
    for (;;) {
        uint32_t digit;
        char ch = *p;
        if (ch >= '0' && ch <= '9') digit = (uint32_t)(ch - '0');
        else if (ch >= 'a' && ch <= 'f') digit = (uint32_t)(ch - 'a') + 10u;
        else if (ch >= 'A' && ch <= 'F') digit = (uint32_t)(ch - 'A') + 10u;
        else break;
        value = (value << 4) | digit;
        p++;
        count++;
    }
    if (count == 0u) return 0;
    *cursor = p;
    *out = value;
    return 1;
}

static void nht_parse_map_line(const char *line, uint32_t *base, uint32_t *end) {
    if (!nht_has_libobj(line)) return;
    const char *p = line;
    uint32_t start = 0, map_end = 0, file_off = 0;
    if (!nht_parse_hex(&p, &start) || *p != '-') return;
    p++;
    if (!nht_parse_hex(&p, &map_end)) return;
    while (*p == ' ') p++;
    while (*p != '\0' && *p != ' ') p++; /* permissions */
    while (*p == ' ') p++;
    if (!nht_parse_hex(&p, &file_off) || start < file_off) return;
    uint32_t candidate = start - file_off;
    if (*base == 0u || candidate < *base) *base = candidate;
    if (map_end > *end) *end = map_end;
}

static int nht_find_libobj(uint32_t *out_base, uint32_t *out_end) {
    static const char maps_path[] = "/proc/self/maps";
    char input[2048];
    char line[256];
    uint32_t line_len = 0;
    uint32_t base = 0;
    uint32_t end = 0;
    long fd = nht_sc3(5, (long)maps_path, 0, 0);
    if (fd < 0) return 0;
    for (;;) {
        long n = nht_sc3(3, fd, (long)input, sizeof(input));
        if (n <= 0) break;
        for (long i = 0; i < n; i++) {
            char ch = input[i];
            if (ch == '\n') {
                line[line_len] = '\0';
                nht_parse_map_line(line, &base, &end);
                line_len = 0;
            } else if (line_len + 1u < sizeof(line)) {
                line[line_len++] = ch;
            }
        }
    }
    if (line_len != 0u) {
        line[line_len] = '\0';
        nht_parse_map_line(line, &base, &end);
    }
    (void)nht_sc3(6, fd, 0, 0);
    if (base == 0u || end <= base) return 0;
    *out_base = base;
    *out_end = end;
    return 1;
}

static int nht_guard(uint32_t base, uint32_t end) {
    static const uint32_t offsets[] = {
        0x005f3bacu, 0x005f3c8cu, 0x005f3ea6u,
        0x005f6762u, 0x00611c32u, 0x006132bcu,
        0x0081cf64u, 0x0081d13au, 0x00611c40u
    };
    static const uint8_t expected[][12] = {
        {0xb1,0xf1,0xff,0x3f,0x2d,0xe9,0xf0,0x43,0x85,0xb0,0x04,0x46},
        {0xf0,0xb5,0x00,0xf1,0x48,0x04,0x85,0xb0,0x06,0x46,0x20,0x46},
        {0xb0,0xb5,0x0a,0x46,0x00,0xaf,0x00,0xf1,0x7c,0x01,0x04,0x46},
        {0xb0,0xb5,0x04,0x46,0x00,0xaf,0x09,0xb1,0xff,0xf7,0x05,0xff},
        {0x80,0xb5,0x00,0xaf,0xbd,0xe8,0x80,0x40,0x01,0xf0,0x3f,0xbb},
        {0x80,0xb5,0x01,0x23,0x00,0xaf,0x43,0x84,0x80,0xbd,0xc0,0x69},
        {0xb0,0xb5,0x00,0xaf,0x04,0x46,0xff,0xf7,0xef,0xff,0x30,0xb1},
        {0xb0,0xb5,0x00,0xaf,0x04,0x46,0xff,0xf7,0x88,0xff,0x30,0xb1},
        {0x90,0xb5,0x83,0xb0,0x04,0x46,0x02,0xaf,0x50,0xb9,0x40,0xf2}
    };
    for (uint32_t k = 0; k < (uint32_t)(sizeof(offsets) / sizeof(offsets[0])); k++) {
        uint32_t address = base + offsets[k];
        if (address < base || address + 12u > end) {
            nht_write("guard_fail_va=");
            nht_hex(address);
            nht_write("\n");
            return 0;
        }
        const volatile uint8_t *actual = (const volatile uint8_t *)(uintptr_t)address;
        for (uint32_t i = 0; i < 12u; i++) {
            if (actual[i] != expected[k][i]) {
                nht_write("guard_fail_va=");
                nht_hex(address);
                nht_write("\n");
                nht_write("guard_byte_index=");
                nht_hex(i);
                nht_write("\n");
                return 0;
            }
        }
    }
    return 1;
}

static void nht_zero(void *ptr, uint32_t size) {
    volatile uint8_t *p = (volatile uint8_t *)ptr;
    for (uint32_t i = 0; i < size; i++) p[i] = 0u;
}

static uint32_t nht_mapped_buffer(void) {
    long result = nht_sc6(192, 0, 0x1000, 3, 0x22, -1, 0);
    if (result < 0 || (uint32_t)result >= 0xfffff001u) return 0u;
    nht_zero((void *)(uintptr_t)result, NHT_ALLOC_BYTES);
    return (uint32_t)result;
}

static void nht_deactivate(uint32_t base, void *layer) {
    if (!base || !layer) return;
    typedef int32_t (*fn_layer_active_t)(void *, uint32_t);
    fn_layer_active_t set_active = (fn_layer_active_t)(uintptr_t)(base + 0x005e41bfu);
    nht_checkpoint("pre_set_active0");
    (void)set_active(layer, 0u);
}

void nht_life(int on) {
    static const char log_path[] = "/tmp_bt/native_hud_test.log";
    NHT_STATE->log_tmp_fd = -1;
    NHT_STATE->log_tmp_fd = (int32_t)nht_sc3(5, (long)log_path, 0x441, 0644);
    nht_flush_logs();
    if (on == 0) {
        if (NHT_STATE->magic == NHT_MAGIC && NHT_STATE->layer != 0u) {
            nht_deactivate(NHT_STATE->lib_base, (void *)(uintptr_t)NHT_STATE->layer);
            NHT_STATE->active = 0u;
            nht_write("layer_deactivated=1\n");
        } else {
            nht_write("layer_deactivated=0\n");
        }
        nht_close_logs();
        return;
    }

    if (NHT_STATE->magic == NHT_MAGIC && NHT_STATE->active != 0u) {
        nht_write("already_active=1\n");
        nht_close_logs();
        return;
    }

    uint32_t base = 0u, map_end = 0u;
    if (!nht_find_libobj(&base, &map_end)) {
        nht_write("libObj_base=missing\nstatus=abort\n");
        goto done;
    }
    nht_log_value("libObj_base=", base);
    nht_checkpoint_value("step=01_base base=", base);
    if (!nht_guard(base, map_end)) {
        nht_write("prologue_guards=FAIL\nstatus=abort\n");
        goto done;
    }
    nht_write("prologue_guards=PASS\n");
    nht_checkpoint("step=02_guards");

    typedef void *(*fn_ws_get_t)(void);
    typedef void *(*fn_layer_op_t)(void *, const uint32_t *);
    typedef int32_t (*fn_layer_active_t)(void *, uint32_t);
    typedef uint32_t (*fn_id_gen_t)(const char *);
    typedef void (*fn_cache_ctor_t)(void *);
    typedef void (*fn_cache_size_t)(void *, float, float);
    typedef void (*fn_widget_layer_t)(void *, const uint32_t *);
    typedef void (*fn_widget_pos_t)(void *, const float *);
    typedef void (*fn_widget_size_t)(void *, float, float);
#if NHT_STOP_STAGE >= 2
    typedef void (*fn_param_ctor_t)(void *, uint16_t, uint16_t, int32_t);
    typedef int32_t (*fn_create_image_t)(const void *, void *);
    typedef void *(*fn_image_sys_get_t)(void *);
    typedef uint32_t (*fn_image_resid_t)(void *);
    typedef void *(*fn_gfx_get_bmp_t)(void *);
    typedef int32_t (*fn_lock_t)(void *, int32_t, void **);
    typedef int32_t (*fn_row_pixels_t)(void *, uint16_t *);
    typedef int32_t (*fn_unlock_t)(void *);
    typedef int32_t (*fn_sprite_set_t)(void *, uint32_t, uint32_t);
    typedef void (*fn_sprite_refresh_t)(void *);
#endif
#if NHT_STOP_STAGE == 3
    typedef void (*fn_sprite_slot23_t)(void *, const uint32_t *);
    typedef void (*fn_element_invalidate_t)(void *, int32_t);
    typedef void (*fn_gfx_dirty_t)(void *);
#endif

    fn_ws_get_t ws_get = (fn_ws_get_t)(uintptr_t)(base + 0x005e5dc1u);
    fn_layer_op_t get_layer = (fn_layer_op_t)(uintptr_t)(base + 0x005e7ae1u);
    fn_layer_op_t create_layer = (fn_layer_op_t)(uintptr_t)(base + 0x005e5fd9u);
    fn_layer_active_t set_active = (fn_layer_active_t)(uintptr_t)(base + 0x005e41bfu);
    fn_id_gen_t id_gen = (fn_id_gen_t)(uintptr_t)(base + 0x0060d6b1u);
    fn_cache_ctor_t cache_ctor = (fn_cache_ctor_t)(uintptr_t)(base + 0x00145f8du);
    fn_cache_size_t cache_size = (fn_cache_size_t)(uintptr_t)(base + 0x00145addu);
    fn_widget_layer_t widget_layer = (fn_widget_layer_t)(uintptr_t)(base + 0x005e259du);
    fn_widget_pos_t widget_pos = (fn_widget_pos_t)(uintptr_t)(base + 0x005e24edu);
    fn_widget_size_t widget_size = (fn_widget_size_t)(uintptr_t)(base + 0x005e2ab9u);
#if NHT_STOP_STAGE >= 2
    fn_param_ctor_t param_ctor = (fn_param_ctor_t)(uintptr_t)(base + 0x0082071bu);
    fn_create_image_t create_image = (fn_create_image_t)(uintptr_t)(base + 0x005df609u);
    fn_image_sys_get_t image_sys_get = (fn_image_sys_get_t)(uintptr_t)(base + 0x0081cf65u);
    fn_image_resid_t image_resid = (fn_image_resid_t)(uintptr_t)(base + 0x0081d13bu);
    fn_gfx_get_bmp_t gfx_get_bmp = (fn_gfx_get_bmp_t)(uintptr_t)(base + 0x00611c41u);
    fn_lock_t lock_bits = (fn_lock_t)(uintptr_t)(base + 0x0064f9f9u);
    fn_row_pixels_t row_pixels = (fn_row_pixels_t)(uintptr_t)(base + 0x0064fb23u);
    fn_unlock_t unlock_bits = (fn_unlock_t)(uintptr_t)(base + 0x0064fa09u);
    fn_sprite_set_t sprite_set = (fn_sprite_set_t)(uintptr_t)(base + 0x005f3badu);
    fn_sprite_refresh_t sprite_refresh = (fn_sprite_refresh_t)(uintptr_t)(base + 0x005f3c8du);
#endif
#if NHT_STOP_STAGE == 3
    fn_sprite_slot23_t sprite_slot23 = (fn_sprite_slot23_t)(uintptr_t)(base + 0x005f3ea7u);
    fn_element_invalidate_t element_invalidate = (fn_element_invalidate_t)(uintptr_t)(base + 0x005f6763u);
    fn_gfx_dirty_t gfx_dirty_thunk = (fn_gfx_dirty_t)(uintptr_t)(base + 0x00611c33u);
    fn_gfx_dirty_t gfx_dirty_setter = (fn_gfx_dirty_t)(uintptr_t)(base + 0x006132bdu);
#endif

    nht_checkpoint("pre_ws_get");
    void *ws = ws_get();
    if (!ws) {
        nht_write("widget_system=null\nstatus=abort\n");
        goto done;
    }
    nht_checkpoint_value("step=03_ws ws=", (uint32_t)(uintptr_t)ws);
    nht_checkpoint("pre_id_gen");
    uint32_t layer_id = id_gen(NHT_LAYER_NAME);
    if (layer_id == 0u) layer_id = 0xa7d40401u;
    nht_checkpoint("pre_get_layer");
    void *layer = get_layer(ws, &layer_id);
    if (!layer) {
        nht_checkpoint("pre_create_layer");
        layer = create_layer(ws, &layer_id);
    }
    nht_log_value("layer_ptr=", (uint32_t)(uintptr_t)layer);
    if (!layer) {
        nht_write("status=abort\n");
        goto done;
    }
    nht_checkpoint_value("step=04_layer layer=", (uint32_t)(uintptr_t)layer);

    if (NHT_STATE->magic == NHT_MAGIC && NHT_STATE->widget != 0u &&
        NHT_STATE->bitmap != 0u && NHT_STATE->gfx_image != 0u) {
        NHT_STATE->lib_base = base;
        NHT_STATE->layer = (uint32_t)(uintptr_t)layer;
        NHT_STATE->layer_id = layer_id;
#if NHT_STOP_STAGE == 3
        nht_checkpoint("pre_set_active1");
        (void)set_active(layer, 1u);
        NHT_STATE->active = 1u;
        nht_write("existing_canvas=1\nlayer_active=1\nstatus=ok\n");
        nht_checkpoint("done_ok");
#elif NHT_STOP_STAGE == 2
        NHT_STATE->active = 0u;
        nht_checkpoint("stage2_ok=1");
#else
        NHT_STATE->active = 0u;
        nht_checkpoint("stage1_ok=1");
#endif
        goto done;
    }

    nht_checkpoint("pre_set_active0");
    (void)set_active(layer, 0u);
    nht_write("layer_active=0\n");

    uint32_t widget_address = NHT_STATE->widget;
    if (widget_address == 0u) {
        nht_checkpoint("pre_mmap");
        widget_address = nht_mapped_buffer();
    }
    nht_log_value("widget_ptr=", widget_address);
    if (widget_address == 0u) {
        nht_deactivate(base, layer);
        nht_write("mmap_widget=FAIL\nstatus=abort\n");
        goto done;
    }
    void *widget = (void *)(uintptr_t)widget_address;
    if (NHT_STATE->widget == 0u) {
        nht_zero(widget, NHT_ALLOC_BYTES);
        nht_checkpoint("pre_cache_ctor");
        cache_ctor(widget);
        NHT_STATE->widget = widget_address;
    }
    nht_checkpoint_value("step=05_ctor widget=", widget_address);
    NHT_STATE->magic = NHT_MAGIC;
    NHT_STATE->lib_base = base;
    NHT_STATE->layer = (uint32_t)(uintptr_t)layer;
    NHT_STATE->layer_id = layer_id;
    NHT_STATE->active = 0u;

    const float origin[2] = {0.0f, 0.0f};
    nht_checkpoint("pre_widget_attach");
    widget_layer(widget, &layer_id);
    nht_checkpoint("pre_widget_attach");
    widget_pos(widget, origin);
    nht_checkpoint("pre_widget_attach");
    widget_size(widget, (float)NHT_W, (float)NHT_H);
    nht_checkpoint("pre_widget_attach");
    cache_size(widget, (float)NHT_W, (float)NHT_H);
    ((volatile uint8_t *)widget)[0x20cu] = 1u;

#if NHT_STOP_STAGE == 1
    NHT_STATE->active = 0u;
    nht_checkpoint("stage1_ok=1");
    goto done;
#else
    uint32_t param_words[16];
    for (uint32_t i = 0; i < 16u; i++) param_words[i] = 0u;
    nht_checkpoint("pre_param_ctor");
    param_ctor(param_words, (uint16_t)NHT_W, (uint16_t)NHT_H, 7);
    void *image_data = (void *)(uintptr_t)(widget_address + 0x15cu);
    nht_checkpoint("pre_create_image");
    int32_t created = create_image(param_words, image_data);
    nht_log_result("createImage_ret=", created);
    nht_checkpoint_value("step=06_createImage rc=", (uint32_t)created);
    if (created == 0) {
        nht_deactivate(base, layer);
        nht_write("status=abort_createImage\n");
        goto done;
    }

    nht_checkpoint("pre_gfx_getters");
    void *gfx_image = image_sys_get(image_data);
    void *bitmap = (void *)0;
    if (gfx_image) {
        nht_checkpoint("pre_gfx_getters");
        bitmap = gfx_get_bmp(gfx_image);
    }
    nht_checkpoint("pre_gfx_getters");
    uint32_t resource_id = image_resid(image_data);
    nht_log_value("resource_id=", resource_id);
    nht_log_value("gfx_image=", (uint32_t)(uintptr_t)gfx_image);
    nht_log_value("bitmap=", (uint32_t)(uintptr_t)bitmap);
    if (!gfx_image || !bitmap || resource_id == 0xffffffffu) {
        nht_deactivate(base, layer);
        nht_write("status=abort_image_data\n");
        goto done;
    }
    NHT_STATE->gfx_image = (uint32_t)(uintptr_t)gfx_image;
    NHT_STATE->bitmap = (uint32_t)(uintptr_t)bitmap;

    void *sprite = (void *)(uintptr_t)(widget_address + 0x164u);
    nht_checkpoint("pre_sprite_set");
    (void)sprite_set(sprite, resource_id, 0x80u);
    nht_checkpoint("pre_sprite_set");
    sprite_refresh(sprite);
    ((volatile uint8_t *)widget)[0x20du] = 1u;
    ((volatile uint8_t *)widget)[0x20eu] = 1u;

    void *bits = (void *)0;
    nht_log_value("bitmap_ptr=", (uint32_t)(uintptr_t)bitmap);
    nht_log_value("bitmap_lock_fn=", base + 0x0064f9f9u);
    nht_checkpoint("pre_lock_bits");
    int32_t lock_rc = lock_bits(bitmap, -1, &bits);
    nht_log_result("bitmap_lock_rc=", lock_rc);
    nht_log_value("bitmap_bits=", (uint32_t)(uintptr_t)bits);
    nht_checkpoint_value("step=07_lock rc=", (uint32_t)lock_rc);
    if (lock_rc != 0 || !bits) {
        nht_deactivate(base, layer);
        nht_write("status=abort_lock\n");
        goto done;
    }

    uint16_t pitch_px = (uint16_t)NHT_BITMAP_FALLBACK_PITCH;
    uint16_t detected_px = 0u;
    nht_checkpoint("pre_gfx_getters");
    int32_t pitch_rc = row_pixels(bitmap, &detected_px);
    if (pitch_rc == 0 && detected_px >= NHT_W && detected_px <= 2048u) pitch_px = detected_px;
    volatile uint16_t *pixels = (volatile uint16_t *)bits;
    uint32_t count = (uint32_t)pitch_px * NHT_H;
    for (uint32_t i = 0; i < count; i++) pixels[i] = 0u;
    for (uint32_t y = 40u; y < 100u; y++) {
        uint32_t row = y * (uint32_t)pitch_px;
        for (uint32_t x = 40u; x < 120u; x++) pixels[row + x] = 0xf00fu;
        for (uint32_t x = 120u; x < 200u; x++) pixels[row + x] = 0x0ff0u;
    }
    nht_checkpoint("pre_unlock_bits");
    int32_t unlock_rc = unlock_bits(bitmap);
    nht_log_result("bitmap_unlock_rc=", unlock_rc);
    if (unlock_rc != 0) {
        nht_deactivate(base, layer);
        nht_write("status=abort_unlock\n");
        goto done;
    }

#if NHT_STOP_STAGE == 2
    NHT_STATE->active = 0u;
    nht_checkpoint("stage2_ok=1");
    goto done;
#else
    uint32_t vtable = *(volatile uint32_t *)sprite;
    uint32_t slot_target = *(volatile uint32_t *)(uintptr_t)(vtable + 23u * 4u);
    uint32_t expected_slot = base + 0x005f3ea7u;
    if (slot_target != expected_slot) {
        nht_log_value("sprite_slot23=", slot_target);
        nht_log_value("sprite_slot23_expected=", expected_slot);
        nht_deactivate(base, layer);
        nht_write("status=abort_vtable\n");
        goto done;
    }
    uint32_t rect_snapshot[2];
    volatile uint32_t *rect_source = (volatile uint32_t *)(uintptr_t)(widget_address + 0x164u + 0x7cu);
    rect_snapshot[0] = rect_source[0];
    rect_snapshot[1] = rect_source[1];
    nht_checkpoint("pre_commit");
    sprite_slot23(sprite, rect_snapshot);
    nht_checkpoint("pre_commit");
    element_invalidate(sprite, 0);
    nht_checkpoint("pre_commit");
    gfx_dirty_thunk(gfx_image);
    nht_checkpoint("pre_commit");
    gfx_dirty_setter(gfx_image);
    nht_write("commit_done=1\n");
    nht_checkpoint("step=08_commit");

    nht_checkpoint("pre_set_active1");
    (void)set_active(layer, 1u);
    NHT_STATE->active = 1u;
    nht_write("layer_active=1\nstatus=ok\n");
    nht_checkpoint("step=09_active");
    nht_checkpoint("done_ok");
#endif
#endif

done:
    nht_close_logs();
}
