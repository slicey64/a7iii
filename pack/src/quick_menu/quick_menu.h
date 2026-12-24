#ifndef QUICK_MENU_H
#define QUICK_MENU_H

#include <stdint.h>
#include "qm_draw.h"

#define QM_MAGIC       0x514d3031u
#define QM_RING_CAP    128u
#define QM_STACK_BYTES 0x10000u
#define QM_OWN_MAX     4u
#define QM_DEV_MEM     0u
#define QM_DEV_STREAM  1u
#define QM_DEV_MEM_PHOTO 2u

struct qm_event_slot {
    uint32_t seq;
    uint32_t timestamp_ms;
    uint32_t event_id;
};

struct qm_state {
    uint32_t magic;
    uint32_t running;
    uint32_t worker_live;
    uint32_t menu_open;
    uint32_t dirty;
    uint32_t clear_pending;
    uint32_t selected;
    uint32_t q_head;
    uint32_t q_tail;
    uint32_t q_dropped;
    uint32_t last_event;
    uint32_t frame_count;
    uint32_t redraw_count;
    uint32_t dump_request;
    uint32_t dump_done;
    uint32_t wb_mode;
    uint32_t style_index;
    uint32_t dro_auto;
    uint32_t touch_active;
    uint32_t touch_tile;
    uint32_t touch_in_panel;
    uint32_t last_scan_ms;
    uint32_t refresh_osd;
    uint32_t osd_diag_pending;
    uint32_t osd_a;
    uint32_t osd_b;
    uint32_t osd_pa;
    uint32_t own_lock;
    uint32_t own_pa[QM_OWN_MAX];
    uint32_t own_va[QM_OWN_MAX];
    uint32_t backbuffer_va;
    uint32_t kstack;
    int32_t  log_fd;
    uint32_t error_flags;
    uint32_t pending_action;
    uint32_t swallow_menu_release;
    uint32_t wake_seq;
    struct qm_event_slot events[QM_RING_CAP];
};

struct qm_api_table {
    uint32_t op_new;
    uint32_t plist_ctor;
    uint32_t plist_add;
    uint32_t req_exec;
    uint32_t pint_ctor;
    uint32_t get_model;
    uint32_t model_name;
    uint32_t get_pos;
};

extern const struct qm_api_table qm_api __attribute__((visibility("hidden")));
extern uint32_t qm_original_event_push(void *mgr, void *ev, uint32_t notify);
extern uint32_t qm_original_touch_press(void *system, void *message);
extern uint32_t qm_original_touch_release(void *system, void *message);
extern long qm_spawn_thread(void (*entry)(void), uint32_t stack_top);

uint32_t qm_event_push(void *mgr, void *ev, uint32_t notify);
uint32_t qm_touch_press(void *system, void *message);
uint32_t qm_touch_release(void *system, void *message);
void qm_life(int on);
void qm_worker(void);

#endif
