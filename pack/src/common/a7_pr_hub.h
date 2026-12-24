/* Shared PRH1 postRender hub for A7 III FW 4.04 GPU test modules.
 * The only permanent callback installed into Sony's GraphicsEngine is the
 * page-local dispatcher. Mods own slots[0..7]; they never clear ge+0x22c.
 */
#ifndef A7_PR_HUB_H
#define A7_PR_HUB_H

#include <stdint.h>
#include "../mlv2_v6/mlv2_sys.h"

#define PRH_MAGIC       0x31485250u /* "PRH1" */
#define PRH_CODE_OFF    0x40u
#define PRH_SLOT_COUNT  8u
#define PRH_CB_OFF      0x22cu
#define PRH_ENABLED_OFF 0x231u

typedef struct {
    volatile uint32_t magic;
    volatile uint32_t prev_cb;
    volatile uint32_t slots[PRH_SLOT_COUNT];
} prh_hub_t;

/* Copies the position-independent Thumb dispatcher into dst and returns its
 * exact byte count. The copied dispatcher has no external references. */
extern uint32_t prh_dispatcher_copy(uint8_t *dst)
    __attribute__((visibility("hidden")));

static inline uint32_t prh_callback_word(uint32_t page) {
    return page + PRH_CODE_OFF + 1u;
}

static inline volatile prh_hub_t *prh_find(uint8_t *ge) {
    if (!ge) return (volatile prh_hub_t *)0;
    uint32_t cur = *(volatile uint32_t *)(ge + PRH_CB_OFF);
    if (cur < 0x10000u || (cur & 0xfffu) != (PRH_CODE_OFF | 1u))
        return (volatile prh_hub_t *)0;
    volatile prh_hub_t *hub =
        (volatile prh_hub_t *)(uintptr_t)(cur & ~0xfffu);
    return hub->magic == PRH_MAGIC ? hub : (volatile prh_hub_t *)0;
}

static inline volatile prh_hub_t *prh_get_or_create(uint8_t *ge) {
    if (!ge) return (volatile prh_hub_t *)0;
    volatile prh_hub_t *hub = prh_find(ge);
    if (hub) return hub;

    uint32_t original = *(volatile uint32_t *)(ge + PRH_CB_OFF);
    uint32_t page = ml_mmap_rwx(4096u);
    if (!page) return (volatile prh_hub_t *)0;

    hub = (volatile prh_hub_t *)(uintptr_t)page;
    hub->magic = PRH_MAGIC;
    hub->prev_cb = original;
    for (uint32_t i = 0; i < PRH_SLOT_COUNT; ++i) hub->slots[i] = 0u;

    uint32_t n = prh_dispatcher_copy((uint8_t *)(uintptr_t)(page + PRH_CODE_OFF));
    if (!n || n > 4096u - PRH_CODE_OFF) {
        ml_munmap(page, 4096u);
        return (volatile prh_hub_t *)0;
    }
    __sync_synchronize();
    /* Cortex-A5 cacheflush is local to the calling CPU. Install the freshly
     * emitted code only after flushing every schedulable CPU via affinity. */
    ml_flush_all(page + PRH_CODE_OFF, page + PRH_CODE_OFF + n);

    uint32_t expected = original;
    uint32_t dispatch = prh_callback_word(page);
    if (!__atomic_compare_exchange_n((volatile uint32_t *)(ge + PRH_CB_OFF),
                                     &expected, dispatch, 0,
                                     __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)) {
        ml_munmap(page, 4096u);
        hub = prh_find(ge);
        if (!hub) return (volatile prh_hub_t *)0;
    }

    __sync_synchronize();
    *(volatile uint8_t *)(ge + PRH_ENABLED_OFF) = 1u;
    __sync_synchronize();
    return hub;
}

static inline int prh_register(uint8_t *ge, uint32_t slot, uint32_t cb_thumb) {
    if (!ge || slot >= PRH_SLOT_COUNT || !cb_thumb || !(cb_thumb & 1u)) return 0;
    volatile prh_hub_t *hub = prh_get_or_create(ge);
    if (!hub) return 0;
    uint32_t current = hub->slots[slot];
    if (current && current != cb_thumb) return 0;
    hub->slots[slot] = cb_thumb;
    __sync_synchronize();
    *(volatile uint8_t *)(ge + PRH_ENABLED_OFF) = 1u;
    __sync_synchronize();
    return 1;
}

static inline int prh_unregister(uint8_t *ge, uint32_t slot) {
    if (!ge || slot >= PRH_SLOT_COUNT) return 0;
    volatile prh_hub_t *hub = prh_find(ge);
    if (!hub) return 0;
    uint32_t dispatch = *(volatile uint32_t *)(ge + PRH_CB_OFF);
    /* The permanent Sony callback remains linked. Only this module's slot is
     * cleared; the dispatcher and hub page stay available for a later ON. */
    hub->slots[slot] = 0u;
    __sync_synchronize();
    int32_t ts[2] = { 0, 20000000 };
    ml_sc3(162, (int)ts, 0, 0); /* drain an in-flight render callback for 20 ms */
    return hub->slots[slot] == 0u &&
           *(volatile uint32_t *)(ge + PRH_CB_OFF) == dispatch &&
           dispatch == prh_callback_word((uint32_t)(uintptr_t)hub);
}

#endif /* A7_PR_HUB_H */
