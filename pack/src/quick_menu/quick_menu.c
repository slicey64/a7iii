#include "quick_menu.h"

#define QM_TILE_COUNT 6u
#define QM_WORKER_OPEN_WAIT_NS 5000000L
#define QM_WORKER_CLOSED_WAIT_NS 100000000L
#define QM_FUTEX_WAIT_PRIVATE 128u
#define QM_FUTEX_WAKE_PRIVATE 129u
#define QM_KEY_TOGGLE_PRESS   0x150103b2u /* C3; C1=0x15010122/0x15010121, C2=0x150103a2/0x150103a1. */
#define QM_KEY_TOGGLE_RELEASE 0x150103b1u
#define QM_MENU_PRESS 0x15010112u
#define QM_MENU_REL   0x15010111u
#define QM_ENTER_PRESS 0x15010062u
#define QM_ENTER_REL   0x15010061u
#define QM_UP_PRESS    0x15010072u
#define QM_UP_REL      0x15010071u
#define QM_DOWN_PRESS  0x15010082u
#define QM_DOWN_REL    0x15010081u
#define QM_RIGHT_PRESS 0x15010092u
#define QM_RIGHT_REL   0x15010091u
#define QM_LEFT_PRESS  0x150100a2u
#define QM_LEFT_REL    0x150100a1u
#define QM_CONTROL_WHEEL_NEXT 0x150701dau
#define QM_CONTROL_WHEEL_PREV 0x150701dbu
#define QM_MAIN_DIAL1_NEXT    0x1507004au
#define QM_MAIN_DIAL1_PREV    0x1507004bu
#define QM_MAIN_DIAL2_A       0x1507003au
#define QM_MAIN_DIAL2_B       0x1507003bu
#define QM_PHOTO_A_PA  0x22a80000u
#define QM_PHOTO_B_PA  0x22b16000u
#define QM_MOVIE_PA_MIN 0xfe000000u

extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define QM_STATE ((volatile struct qm_state *)__smod_bss)

static const uint8_t qm_style_ids[7] = {1u, 2u, 3u, 4u, 6u, 9u, 14u};

static long qm_sc3(long nr, long a, long b, long c) {
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r7 __asm__("r7") = nr;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static long qm_sc6(long nr, long a, long b, long c, long d, long e, long f) {
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    register long r7 __asm__("r7") = nr;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}

struct qm_timespec { int32_t sec; int32_t nsec; };

static uint32_t qm_now_ms(void) {
    struct qm_timespec ts = {0, 0};
    long rc = qm_sc3(263, 1 /* CLOCK_MONOTONIC */, (long)&ts, 0);
    if (rc < 0) return 0u;
    return (uint32_t)ts.sec * 1000u + (uint32_t)ts.nsec / 1000000u;
}

static void qm_sleep_ns(int32_t nsec) {
    struct qm_timespec ts = {0, nsec};
    (void)qm_sc3(162, (long)&ts, 0, 0);
}

static void qm_wake_worker(volatile struct qm_state *s) {
    if (!__atomic_load_n(&s->worker_live, __ATOMIC_ACQUIRE)) return;
    (void)__atomic_add_fetch(&s->wake_seq, 1u, __ATOMIC_RELEASE);
    (void)qm_sc6(240, (long)&s->wake_seq, QM_FUTEX_WAKE_PRIVATE, 1, 0, 0, 0);
}

static void qm_wait_worker_tick(volatile struct qm_state *s) {
    uint32_t seq = __atomic_load_n(&s->wake_seq, __ATOMIC_ACQUIRE);
    int32_t wait_ns = __atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE)
                    ? QM_WORKER_OPEN_WAIT_NS : QM_WORKER_CLOSED_WAIT_NS;
    struct qm_timespec timeout = {0, wait_ns};
    (void)qm_sc6(240, (long)&s->wake_seq, QM_FUTEX_WAIT_PRIVATE, seq,
                 (long)&timeout, 0, 0);
}

static void qm_mark_dirty(volatile struct qm_state *s) {
    __atomic_store_n(&s->dirty, 1u, __ATOMIC_RELEASE);
    qm_wake_worker(s);
}

static void qm_close_overlay(volatile struct qm_state *s) {
    __atomic_store_n(&s->menu_open, 0u, __ATOMIC_RELEASE);
    __atomic_store_n(&s->dirty, 0u, __ATOMIC_RELEASE);
    __atomic_store_n(&s->clear_pending, 1u, __ATOMIC_RELEASE);
    s->touch_active = 0u;
    s->touch_tile = 0u;
    s->touch_in_panel = 0u;
    qm_wake_worker(s);
}

static void qm_open_overlay(volatile struct qm_state *s) {
    s->selected = 0u;
    s->frame_count = 0u;
    s->last_scan_ms = 0u;
    s->osd_a = 0u;
    s->osd_b = 0u;
    s->osd_pa = 0u;
    __atomic_store_n(&s->refresh_osd, 1u, __ATOMIC_RELEASE);
    (void)__atomic_add_fetch(&s->osd_diag_pending, 1u, __ATOMIC_RELEASE);
    s->swallow_menu_release = 0u;
    __atomic_store_n(&s->clear_pending, 0u, __ATOMIC_RELEASE);
    __atomic_store_n(&s->menu_open, 1u, __ATOMIC_RELEASE);
    qm_mark_dirty(s);
}

static void qm_queue_event(volatile struct qm_state *s, uint32_t event_id) {
    uint32_t head;
    for (;;) {
        head = __atomic_load_n(&s->q_head, __ATOMIC_RELAXED);
        uint32_t tail = __atomic_load_n(&s->q_tail, __ATOMIC_ACQUIRE);
        if ((uint32_t)(head - tail) >= QM_RING_CAP) {
            (void)__atomic_fetch_add(&s->q_dropped, 1u, __ATOMIC_RELAXED);
            return;
        }
        uint32_t next = head + 1u;
        if (__atomic_compare_exchange_n(&s->q_head, &head, next, 1,
                                        __ATOMIC_ACQ_REL, __ATOMIC_RELAXED)) break;
    }
    struct qm_event_slot *slot = (struct qm_event_slot *)&s->events[head % QM_RING_CAP];
    slot->timestamp_ms = qm_now_ms();
    slot->event_id = event_id;
    __atomic_store_n(&slot->seq, head + 1u, __ATOMIC_RELEASE);
}

static void qm_move_selection(volatile struct qm_state *s, uint32_t event_id) {
    unsigned row = s->selected / 3u;
    unsigned col = s->selected % 3u;
    if (event_id == QM_UP_PRESS) row ^= 1u;
    else if (event_id == QM_DOWN_PRESS) row ^= 1u;
    else if (event_id == QM_LEFT_PRESS) col = (col + 2u) % 3u;
    else if (event_id == QM_RIGHT_PRESS) col = (col + 1u) % 3u;
    s->selected = row * 3u + col;
    qm_mark_dirty(s);
}

static void qm_move_linear(volatile struct qm_state *s, int direction) {
    if (direction > 0) s->selected = (s->selected + 1u) % QM_TILE_COUNT;
    else s->selected = (s->selected + QM_TILE_COUNT - 1u) % QM_TILE_COUNT;
    qm_mark_dirty(s);
}

static void qm_schedule_selected(volatile struct qm_state *s) {
    __atomic_store_n(&s->pending_action, s->selected + 1u, __ATOMIC_RELEASE);
    qm_wake_worker(s);
}

uint32_t qm_event_push(void *mgr, void *ev, uint32_t notify) {
    volatile struct qm_state *s = QM_STATE;
    uint32_t id = 0u;
    if (ev) id = *(const volatile uint32_t *)((uintptr_t)ev + 4u);
    if (id != 0u && s->magic == QM_MAGIC) {
        qm_queue_event(s, id);
        __atomic_store_n(&s->last_event, id, __ATOMIC_RELEASE);
        if (__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE)) qm_mark_dirty(s);

        if (id == QM_KEY_TOGGLE_PRESS) {
            if (__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE)) qm_close_overlay(s);
            else qm_open_overlay(s);
            return 0u;
        }
        if (id == QM_KEY_TOGGLE_RELEASE) return 0u;

        if (id == QM_MENU_PRESS && __atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE)) {
                s->swallow_menu_release = 1u;
                qm_close_overlay(s);
                return 0u;
        }
        if (id == QM_MENU_REL &&
            (__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE) ||
             __atomic_exchange_n(&s->swallow_menu_release, 0u, __ATOMIC_ACQ_REL))) return 0u;

        if (__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE)) {
            if (id == QM_UP_PRESS || id == QM_DOWN_PRESS || id == QM_LEFT_PRESS || id == QM_RIGHT_PRESS) {
                qm_move_selection(s, id);
                return 0u;
            }
            if (id == QM_UP_REL || id == QM_DOWN_REL || id == QM_LEFT_REL || id == QM_RIGHT_REL ||
                id == QM_ENTER_REL) return 0u;
            if (id == QM_CONTROL_WHEEL_NEXT || id == QM_MAIN_DIAL1_NEXT) {
                qm_move_linear(s, 1);
                return 0u;
            }
            if (id == QM_CONTROL_WHEEL_PREV || id == QM_MAIN_DIAL1_PREV) {
                qm_move_linear(s, -1);
                return 0u;
            }
            if (id == QM_MAIN_DIAL2_A || id == QM_MAIN_DIAL2_B || id == QM_ENTER_PRESS) {
                qm_schedule_selected(s);
                return 0u;
            }
        }
    }
    return qm_original_event_push(mgr, ev, notify);
}

static int qm_get_touch(void *system, void *message, int16_t *x, int16_t *y) {
    if (!system || !message) return 0;
    unsigned mouse = ((const uint8_t *)message)[0x14];
    if (mouse >= 4u) return 0;
    const volatile struct qm_api_table *api = &qm_api;
    void (*get_pos)(uint32_t, unsigned, int16_t *, int16_t *) =
        (void *)(uintptr_t)api->get_pos;
    get_pos((uint32_t)(uintptr_t)system, mouse, x, y);
    return (*x != 32767 && *y != 32767);
}

static int qm_hit_tile(int x, int y) {
    if (x < 0 || y < 0) return -1;
    for (unsigned tile = 0; tile < QM_TILE_COUNT; tile++) {
        uint32_t tx = QM_TILE_X0 + (tile % 3u) * (QM_TILE_W + QM_TILE_GAP_X);
        uint32_t ty = QM_TILE_Y0 + (tile / 3u) * (QM_TILE_H + QM_TILE_GAP_Y);
        if ((uint32_t)x >= tx && (uint32_t)x < tx + QM_TILE_W &&
            (uint32_t)y >= ty && (uint32_t)y < ty + QM_TILE_H) return (int)tile;
    }
    return -1;
}

static int qm_inside_panel(int x, int y) {
    return x >= 0 && y >= 0 && (uint32_t)x >= QM_PANEL_X && (uint32_t)y >= QM_PANEL_Y &&
           (uint32_t)x < QM_PANEL_X + QM_PANEL_W && (uint32_t)y < QM_PANEL_Y + QM_PANEL_H;
}

uint32_t qm_touch_press(void *system, void *message) {
    volatile struct qm_state *s = QM_STATE;
    if (s->magic != QM_MAGIC || !__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE))
        return qm_original_touch_press(system, message);
    int16_t x = 32767, y = 32767;
    if (qm_get_touch(system, message, &x, &y)) {
        int tile = qm_hit_tile(x, y);
        s->touch_active = 1u;
        s->touch_in_panel = (uint32_t)qm_inside_panel(x, y);
        s->touch_tile = tile < 0 ? 0u : (uint32_t)tile + 1u;
        if (tile >= 0) {
            s->selected = (uint32_t)tile;
            qm_mark_dirty(s);
        }
    } else {
        s->touch_active = 0u;
    }
    return 0u;
}

uint32_t qm_touch_release(void *system, void *message) {
    volatile struct qm_state *s = QM_STATE;
    if (s->magic != QM_MAGIC || !__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE))
        return qm_original_touch_release(system, message);
    int16_t x = 32767, y = 32767;
    int valid = qm_get_touch(system, message, &x, &y);
    int tile = valid ? qm_hit_tile(x, y) : -1;
    if (valid && !qm_inside_panel(x, y)) {
        qm_close_overlay(s);
    } else if (s->touch_active && tile >= 0 && s->touch_tile == (uint32_t)tile + 1u) {
        s->selected = (uint32_t)tile;
        qm_schedule_selected(s);
    }
    s->touch_active = 0u;
    s->touch_tile = 0u;
    s->touch_in_panel = 0u;
    return 0u;
}

static void qm_zero_state(volatile struct qm_state *s) {
    volatile uint32_t *words = (volatile uint32_t *)s;
    for (uint32_t i = 0; i < sizeof(*s) / sizeof(uint32_t); i++) words[i] = 0u;
}

static void *qm_make_param(const volatile struct qm_api_table *api, int32_t value) {
    void *(*op_new)(uint32_t) = (void *)(uintptr_t)api->op_new;
    void (*ctor)(void *, int32_t) = (void *)(uintptr_t)api->pint_ctor;
    void *param = op_new(0x14u);
    if (param) ctor(param, value);
    return param;
}

static void *qm_make_list(const volatile struct qm_api_table *api) {
    void *(*op_new)(uint32_t) = (void *)(uintptr_t)api->op_new;
    void (*ctor)(void *, uint32_t) = (void *)(uintptr_t)api->plist_ctor;
    void *list = op_new(0x14u);
    if (list) ctor(list, 0u);
    return list;
}

static void qm_add_param(const volatile struct qm_api_table *api, void *list, uint32_t key, int32_t value) {
    if (!list) return;
    void *param = qm_make_param(api, value);
    if (param) ((void (*)(void *, uint32_t, void *))(uintptr_t)api->plist_add)(list, key, param);
}

static void qm_apply_wb(volatile struct qm_state *s) {
    const volatile struct qm_api_table *api = &qm_api;
    void *list = qm_make_list(api);
    if (!list) return;
    qm_add_param(api, list, 0x136u, (int32_t)s->wb_mode); /* 1=AWB, 14=Kelvin */
    qm_add_param(api, list, 0x139u, 0);                  /* A-B reset */
    qm_add_param(api, list, 0x13cu, 0);                  /* G-M reset */
    if (s->wb_mode == 14u) qm_add_param(api, list, 0x13fu, 56); /* 5600 K / 100 */
    ((int (*)(const char *, uint32_t, void *))(uintptr_t)api->req_exec)
        ((const char *)(uintptr_t)api->model_name, 0x12u, list);
}

static void qm_apply_style(volatile struct qm_state *s) {
    const volatile struct qm_api_table *api = &qm_api;
    void *list = qm_make_list(api);
    if (!list) return;
    uint32_t style = qm_style_ids[s->style_index % 7u];
    qm_add_param(api, list, 0x17fu, (int32_t)style);
    qm_add_param(api, list, 0x182u, 0);
    qm_add_param(api, list, 0x185u, 0);
    qm_add_param(api, list, 0x188u, 0);
    ((int (*)(const char *, uint32_t, void *))(uintptr_t)api->req_exec)
        ((const char *)(uintptr_t)api->model_name, 0x26u, list);
}

static void qm_apply_dro(volatile struct qm_state *s) {
    const volatile struct qm_api_table *api = &qm_api;
    void *(*get_model)(void) = (void *)(uintptr_t)api->get_model;
    void *model = get_model();
    if (!model) return;
    uint32_t *vt = *(uint32_t **)model;
    if (!vt || !vt[0x44u / 4u]) return;
    int (*set_item)(void *, uint32_t, uint32_t) = (void *)(uintptr_t)vt[0x44u / 4u];
    (void)set_item(model, 0x27u, s->dro_auto ? 1u : 0u);
}

static void qm_run_action(volatile struct qm_state *s, uint32_t action) {
    switch (action) {
    case 1u:
        s->wb_mode = (s->wb_mode == 1u) ? 14u : 1u;
        qm_apply_wb(s);
        qm_mark_dirty(s);
        break;
    case 2u:
        s->style_index = (s->style_index + 1u) % 7u;
        qm_apply_style(s);
        qm_mark_dirty(s);
        break;
    case 3u:
        s->dro_auto ^= 1u;
        qm_apply_dro(s);
        qm_mark_dirty(s);
        break;
    case 4u:
        (void)__atomic_add_fetch(&s->dump_request, 1u, __ATOMIC_ACQ_REL);
        qm_mark_dirty(s);
        break;
    case 5u:
        /* The FPS/frame tile is intentionally static until a future low-rate counter is added. */
        s->frame_count = 0u;
        qm_mark_dirty(s);
        break;
    case 6u:
        qm_close_overlay(s);
        break;
    default:
        break;
    }
}

static uint32_t qm_parse_hex(const char *line, unsigned len, unsigned *pos) {
    uint32_t value = 0u;
    unsigned i = *pos;
    while (i < len && line[i] == ' ') i++;
    unsigned digits = 0u;
    while (i < len) {
        char c = line[i];
        uint32_t d;
        if (c >= '0' && c <= '9') d = (uint32_t)(c - '0');
        else if (c >= 'a' && c <= 'f') d = (uint32_t)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') d = (uint32_t)(c - 'A' + 10);
        else break;
        value = (value << 4) | d;
        i++;
        digits++;
    }
    *pos = i;
    return digits ? value : 0u;
}

static int qm_contains(const char *line, unsigned len, const char *needle) {
    for (unsigned i = 0; i < len; i++) {
        unsigned j = 0u;
        while (needle[j] && i + j < len && line[i + j] == needle[j]) j++;
        if (!needle[j]) return 1;
    }
    return 0;
}

struct qm_osd_seen {
    uint32_t movie_pa;
    uint32_t a_va;
    uint32_t a_dev;
    uint32_t b_va;
    uint32_t b_dev;
};

static int qm_own_va_is(volatile struct qm_state *s, uint32_t addr);

static void qm_parse_map_line(volatile struct qm_state *s,
                              volatile struct qm_osd_seen *seen,
                              const char *line, unsigned len) {
    unsigned pos = 0u;
    uint32_t lo = qm_parse_hex(line, len, &pos);
    if (pos >= len || line[pos] != '-') return;
    pos++;
    uint32_t hi = qm_parse_hex(line, len, &pos);
    /* Our persistent /dev/mem movie map stays in /proc/self/maps after a mode
     * switch. Do not mistake that stale own mapping for the camera's active plane. */
    if (qm_own_va_is(s, lo)) return;
    while (pos < len && line[pos] == ' ') pos++;
    unsigned perms = pos;
    if (pos + 2u > len || line[pos] != 'r' || line[pos + 1u] != 'w') return;
    while (pos < len && line[pos] != ' ') pos++;
    while (pos < len && line[pos] == ' ') pos++;
    uint32_t offset = qm_parse_hex(line, len, &pos);
    int is_mem = qm_contains(line + pos, len - pos, "/dev/mem");
    int is_stream = qm_contains(line + pos, len - pos, "/dev/stream");
    if (line[perms] != 'r' || line[perms + 1u] != 'w' ||
        (!is_mem && !is_stream) || hi - lo != QM_OSD_BYTES) return;
    if (is_mem && offset >= QM_MOVIE_PA_MIN) seen->movie_pa = offset;
    if (is_stream && offset == QM_PHOTO_A_PA) {
        seen->a_va = lo;
        seen->a_dev = QM_DEV_STREAM;
    }
    if (is_stream && offset == QM_PHOTO_B_PA) {
        seen->b_va = lo;
        seen->b_dev = QM_DEV_STREAM;
    }
}

static uint32_t qm_own_map(volatile struct qm_state *s, uint32_t pa, uint32_t dev) {
    uint32_t key = pa | dev;
    for (unsigned i = 0; i < QM_OWN_MAX; i++)
        if (s->own_va[i] && s->own_pa[i] == key) return s->own_va[i];
    if (__sync_lock_test_and_set(&s->own_lock, 1u)) return 0u;

    uint32_t va = 0u;
    unsigned free_slot = QM_OWN_MAX;
    for (unsigned i = 0; i < QM_OWN_MAX; i++) {
        if (s->own_va[i] && s->own_pa[i] == key) {
            va = s->own_va[i];
            break;
        }
        if (!s->own_va[i] && free_slot == QM_OWN_MAX) free_slot = i;
    }
    if (!va && free_slot < QM_OWN_MAX) {
        const char *path = dev == QM_DEV_STREAM ? "/dev/stream" : "/dev/mem";
        long flags = (dev == QM_DEV_MEM) ? 0x101002 /* movie: O_RDWR|O_SYNC */ : 0x2 /* O_RDWR */;
        int fd = (int)qm_sc3(5, (long)path, flags, 0);
        if (fd >= 0) {
            long mapped = qm_sc6(192, 0, (long)QM_OSD_BYTES, 3, 1 /* MAP_SHARED */,
                                 fd, (long)(pa >> 12));
            (void)qm_sc3(6, fd, 0, 0);
            if (!(mapped < 0 && mapped > -4096) && mapped) {
                s->own_pa[free_slot] = key;
                __sync_synchronize();
                s->own_va[free_slot] = (uint32_t)mapped;
                va = (uint32_t)mapped;
            }
        }
    }
    __sync_lock_release(&s->own_lock);
    return va;
}

static int qm_own_va_is(volatile struct qm_state *s, uint32_t addr) {
    for (unsigned i = 0; i < QM_OWN_MAX; i++)
        if (s->own_va[i] && s->own_va[i] == addr) return 1;
    return 0;
}

static void qm_scan_osd_views(volatile struct qm_state *s, volatile struct qm_osd_seen *seen) {
    seen->movie_pa = 0u;
    seen->a_va = 0u;
    seen->a_dev = 0u;
    seen->b_va = 0u;
    seen->b_dev = 0u;
    int fd = (int)qm_sc3(5, (long)"/proc/self/maps", 0, 0);
    if (fd < 0) return;
    char buf[2048];
    unsigned fill = 0u;
    for (;;) {
        int n = (int)qm_sc3(3, fd, (long)(buf + fill), (long)(sizeof(buf) - 1u - fill));
        if (n <= 0) break;
        fill += (unsigned)n;
        buf[fill] = '\0';
        unsigned pos = 0u;
        for (unsigned i = 0u; i < fill; i++) {
            if (buf[i] != '\n') continue;
            buf[i] = '\0';
            qm_parse_map_line(s, seen, buf + pos, i - pos);
            pos = i + 1u;
        }
        if (pos == 0u && fill == sizeof(buf) - 1u) {
            fill = 0u;
        } else {
            unsigned rem = fill - pos;
            for (unsigned i = 0u; i < rem; i++) buf[i] = buf[pos + i];
            fill = rem;
        }
    }
    if (fill) {
        buf[fill] = '\0';
        qm_parse_map_line(s, seen, buf, fill);
    }
    (void)qm_sc3(6, fd, 0, 0);
}

static void qm_find_osd(volatile struct qm_state *s) {
    volatile struct qm_osd_seen seen;
    qm_scan_osd_views(s, &seen);
    /* Prefer every active /dev/stream view, as Film Sims does. If none are mapped,
     * try the two photo PAs through /dev/mem with O_RDWR (without O_SYNC). */
    if (seen.a_va || seen.b_va) {
        s->osd_a = seen.a_va;
        s->osd_b = seen.b_va;
        s->osd_pa = seen.a_va ? (QM_PHOTO_A_PA | QM_DEV_STREAM) :
                    (QM_PHOTO_B_PA | QM_DEV_STREAM);
        return;
    }
    if (seen.movie_pa) {
        s->osd_b = 0u;
        s->osd_a = qm_own_map(s, seen.movie_pa, QM_DEV_MEM);
        s->osd_pa = seen.movie_pa;
        return;
    }
    s->osd_a = qm_own_map(s, QM_PHOTO_A_PA, QM_DEV_MEM_PHOTO);
    s->osd_b = qm_own_map(s, QM_PHOTO_B_PA, QM_DEV_MEM_PHOTO);
    s->osd_pa = QM_PHOTO_A_PA;
}

static int qm_osd_ok(volatile struct qm_state *s, uint32_t addr) {
    if (!addr) return 0;
    if (qm_own_va_is(s, addr)) return 1;
    uint32_t lo = (addr + QM_PANEL_Y * QM_OSD_W * 2u + QM_PANEL_X * 2u) & ~0xfffu;
    uint32_t hi = (addr + (QM_PANEL_Y + QM_PANEL_H) * QM_OSD_W * 2u - 1u) & ~0xfffu;
    /* Film Sims uses MS_ASYNC as a mapped-range check; -ENOMEM means the camera's view vanished. */
    return qm_sc3(144, (long)lo, (long)(hi - lo + 0x1000u), 1 /* MS_ASYNC */) != -12;
}

static void qm_clear_targets(volatile struct qm_state *s) {
    if (s->osd_a && qm_osd_ok(s, s->osd_a)) qm_clear_panel((volatile uint16_t *)(uintptr_t)s->osd_a);
    else s->osd_a = 0u;
    if (s->osd_b && qm_osd_ok(s, s->osd_b)) qm_clear_panel((volatile uint16_t *)(uintptr_t)s->osd_b);
    else s->osd_b = 0u;
}

static void qm_refresh_osd(volatile struct qm_state *s) {
    uint32_t old_a = s->osd_a;
    uint32_t old_b = s->osd_b;
    qm_find_osd(s);
    if (old_a && old_a != s->osd_a && old_a != s->osd_b && qm_osd_ok(s, old_a))
        qm_clear_panel((volatile uint16_t *)(uintptr_t)old_a);
    if (old_b && old_b != old_a && old_b != s->osd_a && old_b != s->osd_b &&
        qm_osd_ok(s, old_b)) qm_clear_panel((volatile uint16_t *)(uintptr_t)old_b);
}

static int qm_ensure_backbuffer(volatile struct qm_state *s) {
    if (s->backbuffer_va) return 1;
    long mapped = qm_sc6(192, 0, (long)QM_PANEL_BYTES, 3, 0x22 /* MAP_PRIVATE|MAP_ANONYMOUS */,
                         -1, 0);
    if ((mapped < 0 && mapped > -4096) || !mapped) {
        s->error_flags |= 1u;
        return 0;
    }
    s->backbuffer_va = (uint32_t)mapped;
    return 1;
}

static void qm_make_view(volatile struct qm_state *s, struct qm_view *view) {
    view->selected = s->selected;
    view->frame_count = s->frame_count;
    view->last_event = __atomic_load_n(&s->last_event, __ATOMIC_ACQUIRE);
    view->wb_mode = s->wb_mode;
    view->style_id = qm_style_ids[s->style_index % 7u];
    view->dro_auto = s->dro_auto;
    view->flushed = s->dump_done == s->dump_request && s->dump_done != 0u;
}

static void qm_render_backbuffer(volatile struct qm_state *s) {
    if (!qm_ensure_backbuffer(s)) return;
    struct qm_view view;
    qm_make_view(s, &view);
    (void)__atomic_add_fetch(&s->redraw_count, 1u, __ATOMIC_RELAXED);
    qm_draw_panel((volatile uint16_t *)(uintptr_t)s->backbuffer_va, &view);
}

static void qm_blit_targets(volatile struct qm_state *s) {
    if (!s->backbuffer_va) return;
    const volatile uint16_t *backbuffer = (const volatile uint16_t *)(uintptr_t)s->backbuffer_va;
    if (s->osd_a) {
        if (qm_osd_ok(s, s->osd_a)) {
            qm_blit_panel((volatile uint16_t *)(uintptr_t)s->osd_a, backbuffer);
        } else s->osd_a = 0u;
    }
    if (s->osd_b) {
        if (qm_osd_ok(s, s->osd_b)) {
            qm_blit_panel((volatile uint16_t *)(uintptr_t)s->osd_b, backbuffer);
        } else s->osd_b = 0u;
    }
}

static void qm_blit_damaged_strips(volatile struct qm_state *s,
                                   uint32_t damage_a, uint32_t damage_b) {
    if (!s->backbuffer_va) return;
    int valid_a = s->osd_a && qm_osd_ok(s, s->osd_a);
    int valid_b = s->osd_b && qm_osd_ok(s, s->osd_b);
    if (!valid_a) s->osd_a = 0u;
    if (!valid_b) s->osd_b = 0u;
    const volatile uint16_t *backbuffer = (const volatile uint16_t *)(uintptr_t)s->backbuffer_va;
    for (unsigned strip = 0u; strip < QM_PANEL_STRIPS; strip++) {
        uint32_t bit = 1u << strip;
        if ((damage_a & bit) && valid_a)
            qm_blit_panel_strip((volatile uint16_t *)(uintptr_t)s->osd_a, backbuffer, strip);
        if ((damage_b & bit) && valid_b)
            qm_blit_panel_strip((volatile uint16_t *)(uintptr_t)s->osd_b, backbuffer, strip);
    }
}

static unsigned qm_append_dec(char *out, unsigned p, uint32_t value) {
    char tmp[10];
    unsigned n = 0u;
    do {
        uint32_t q = 0u;
        while (value >= 10u) { value -= 10u; q++; }
        tmp[n++] = (char)('0' + value);
        value = q;
    } while (value && n < sizeof(tmp));
    while (n) out[p++] = tmp[--n];
    return p;
}

static unsigned qm_event_line(char *out, uint32_t ms, uint32_t id) {
    static const char hex[] = "0123456789abcdef";
    unsigned p = qm_append_dec(out, 0u, ms);
    out[p++] = ',';
    out[p++] = '0';
    out[p++] = 'x';
    for (unsigned i = 0; i < 8u; i++) out[p++] = hex[(id >> (28u - i * 4u)) & 15u];
    out[p++] = '\n';
    return p;
}

static void qm_write_all(int fd, const char *data, unsigned length) {
    unsigned done = 0u;
    while (done < length) {
        long rc = qm_sc3(4, fd, (long)(data + done), (long)(length - done));
        if (rc <= 0) break;
        done += (unsigned)rc;
    }
}

static unsigned qm_append_literal(char *out, unsigned p, const char *literal) {
    while (*literal) out[p++] = *literal++;
    return p;
}

static unsigned qm_append_hex32(char *out, unsigned p, uint32_t value) {
    static const char digits[] = "0123456789abcdef";
    for (unsigned i = 0u; i < 8u; i++)
        out[p++] = digits[(value >> (28u - 4u * i)) & 15u];
    return p;
}

static void qm_log_osd_diag(volatile struct qm_state *s) {
    const char *mode = s->osd_pa >= QM_MOVIE_PA_MIN ? "movie" : "photo";
    const char *source = s->osd_pa >= QM_MOVIE_PA_MIN || !(s->osd_pa & QM_DEV_STREAM)
                       ? "/dev/mem" : "/dev/stream";
    uint32_t count = (s->osd_a != 0u) + (s->osd_b != 0u);
    char line[112];
    unsigned p = 0u;
    p = qm_append_literal(line, p, "mode=");
    p = qm_append_literal(line, p, mode);
    p = qm_append_literal(line, p, " source=");
    p = qm_append_literal(line, p, source);
    p = qm_append_literal(line, p, " buf_count=");
    p = qm_append_dec(line, p, count);
    p = qm_append_literal(line, p, " a=0x");
    p = qm_append_hex32(line, p, s->osd_a);
    p = qm_append_literal(line, p, " b=0x");
    p = qm_append_hex32(line, p, s->osd_b);
    line[p++] = '\n';

    int fd = (int)qm_sc3(5, (long)"/tmp_bt/quickmenu_osd.log", 0x441, 0644);
    if (fd >= 0) {
        qm_write_all(fd, line, p);
        (void)qm_sc3(6, fd, 0, 0);
    }
}

static int qm_drain_events(volatile struct qm_state *s, int fd) {
    char batch[32u * 24u];
    unsigned used = 0u;
    unsigned count = 0u;
    while (count < 32u) {
        uint32_t tail = __atomic_load_n(&s->q_tail, __ATOMIC_RELAXED);
        uint32_t head = __atomic_load_n(&s->q_head, __ATOMIC_ACQUIRE);
        if (tail == head) break;
        struct qm_event_slot *slot = (struct qm_event_slot *)&s->events[tail % QM_RING_CAP];
        if (__atomic_load_n(&slot->seq, __ATOMIC_ACQUIRE) != tail + 1u) break;
        uint32_t ms = slot->timestamp_ms;
        uint32_t id = slot->event_id;
        used += qm_event_line(batch + used, ms, id);
        __atomic_store_n(&s->q_tail, tail + 1u, __ATOMIC_RELEASE);
        count++;
    }
    if (used && fd >= 0) qm_write_all(fd, batch, used);
    return __atomic_load_n(&s->q_tail, __ATOMIC_ACQUIRE) ==
           __atomic_load_n(&s->q_head, __ATOMIC_ACQUIRE);
}

void qm_worker(void) {
    volatile struct qm_state *s = QM_STATE;
    __atomic_store_n(&s->worker_live, 1u, __ATOMIC_RELEASE);
    int fd = (int)qm_sc3(5, (long)"/tmp_bt/quickmenu_events.log", 0x641 /* WRONLY|CREAT|TRUNC|APPEND */, 0644);
    s->log_fd = fd;
    while (__atomic_load_n(&s->running, __ATOMIC_ACQUIRE)) {
        if (__atomic_exchange_n(&s->clear_pending, 0u, __ATOMIC_ACQ_REL)) qm_clear_targets(s);
        uint32_t action = __atomic_exchange_n(&s->pending_action, 0u, __ATOMIC_ACQ_REL);
        if (action) qm_run_action(s, action);
        (void)qm_drain_events(s, fd);

        uint32_t dump = __atomic_load_n(&s->dump_request, __ATOMIC_ACQUIRE);
        if (dump != __atomic_load_n(&s->dump_done, __ATOMIC_ACQUIRE) &&
            qm_drain_events(s, fd) && fd >= 0) {
            (void)qm_sc3(118, fd, 0, 0); /* fsync: event-hook path never performs I/O. */
            __atomic_store_n(&s->dump_done, dump, __ATOMIC_RELEASE);
            qm_mark_dirty(s);
        }

        uint32_t now = qm_now_ms();
        int menu_open = __atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE) != 0u;
        uint32_t refresh = __atomic_exchange_n(&s->refresh_osd, 0u, __ATOMIC_ACQ_REL);
        if (refresh || (menu_open && (uint32_t)(now - s->last_scan_ms) >= 1000u)) {
            qm_refresh_osd(s);
            s->last_scan_ms = now;
        }
        uint32_t diag_count = __atomic_exchange_n(&s->osd_diag_pending, 0u, __ATOMIC_ACQ_REL);
        while (diag_count != 0u) {
            diag_count--;
            qm_log_osd_diag(s);
        }

        if (menu_open) {
            uint32_t damage_a = 0u;
            uint32_t damage_b = 0u;
            if (s->osd_a && qm_osd_ok(s, s->osd_a))
                damage_a = qm_panel_damage_mask((const volatile uint16_t *)(uintptr_t)s->osd_a);
            else s->osd_a = 0u;
            if (s->osd_b && qm_osd_ok(s, s->osd_b))
                damage_b = qm_panel_damage_mask((const volatile uint16_t *)(uintptr_t)s->osd_b);
            else s->osd_b = 0u;
            if (__atomic_exchange_n(&s->dirty, 0u, __ATOMIC_ACQ_REL)) {
                qm_render_backbuffer(s);
                qm_blit_targets(s);
            } else if (damage_a || damage_b) qm_blit_damaged_strips(s, damage_a, damage_b);
        }
        qm_wait_worker_tick(s);
    }

    if (__atomic_load_n(&s->menu_open, __ATOMIC_ACQUIRE)) {
        __atomic_store_n(&s->menu_open, 0u, __ATOMIC_RELEASE);
        qm_clear_targets(s);
    } else if (__atomic_exchange_n(&s->clear_pending, 0u, __ATOMIC_ACQ_REL)) {
        qm_clear_targets(s);
    }
    while (!qm_drain_events(s, fd)) { }
    if (fd >= 0) {
        (void)qm_sc3(118, fd, 0, 0);
        (void)qm_sc3(6, fd, 0, 0);
    }
    if (s->backbuffer_va) {
        (void)qm_sc3(91, (long)s->backbuffer_va, (long)QM_PANEL_BYTES, 0);
        s->backbuffer_va = 0u;
    }
    s->osd_a = 0u;
    s->osd_b = 0u;
    __atomic_store_n(&s->worker_live, 0u, __ATOMIC_RELEASE);
}

void qm_life(int on) {
    volatile struct qm_state *s = QM_STATE;
    if (on) {
        qm_zero_state(s);
        s->log_fd = -1;
        s->wb_mode = 1u;
        s->style_index = 0u;
        s->dro_auto = 1u;
        long stack = qm_sc6(192, 0, (long)QM_STACK_BYTES, 3, 0x22 /* PRIVATE|ANON */, -1, 0);
        if (stack < 0 && stack > -4096) return;
        s->kstack = (uint32_t)stack;
        s->running = 1u;
        s->worker_live = 1u;
        __sync_synchronize();
        s->magic = QM_MAGIC;
        long tid = qm_spawn_thread(qm_worker, (s->kstack + QM_STACK_BYTES - 16u) & ~7u);
        if (tid < 0) {
            s->magic = 0u;
            s->running = 0u;
            s->worker_live = 0u;
            (void)qm_sc3(91, (long)s->kstack, (long)QM_STACK_BYTES, 0);
            s->kstack = 0u;
        }
        return;
    }

    if (s->magic != QM_MAGIC) return;
    qm_close_overlay(s);
    s->magic = 0u;
    __atomic_store_n(&s->running, 0u, __ATOMIC_RELEASE);
    qm_wake_worker(s);
    for (unsigned i = 0; i < 200u && __atomic_load_n(&s->worker_live, __ATOMIC_ACQUIRE); i++)
        qm_sleep_ns(10000000);
    if (!__atomic_load_n(&s->worker_live, __ATOMIC_ACQUIRE) && s->kstack) {
        (void)qm_sc3(91, (long)s->kstack, (long)QM_STACK_BYTES, 0);
        s->kstack = 0u;
    }
}
