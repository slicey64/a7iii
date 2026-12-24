/* Mod Loader v2 shim: code in the libtestcmd.so cave (see mlv2.h), relocated by the guard.
 *
 * The three view hooks (mlv2_trampoline.S) land here. The shim keeps a ShimState in mmap
 * memory (pointer in the first word of the cave) and loads the core from MLV2_CORE_PATH.
 * When the menu root is set it re-reads the core header; a different hash loads the new core
 * into fresh memory and lets it adopt the context. Old cores are never unmapped, so code that
 * the menu still references stays valid. Without a core the shim behaves like stock firmware.
 */
#include "mlv2.h"
#include "mlv2_sys.h"

typedef struct {
    volatile uint32_t state;
    uint32_t view_bias, testcmd_bias, set_mode_addr;
    uint32_t core_path, disabled_path, log_path;
    uint32_t log_core_bad, log_core_reject, log_core_load;
} Mlv2Slot;
static const char ml_core_path[] = MLV2_CORE_PATH;
static const char ml_disabled_path[] = MLV2_SD_DISABLED;
static const char ml_log_path[] = "/tmp_bt/mods/mod_loader.log";
static const char ml_log_core_bad[] = "core_bad";
static const char ml_log_core_reject[] = "core_reject";
static const char ml_log_core_load[] = "core_load";
__attribute__((section(".text.slot"), used)) volatile Mlv2Slot mlv2_slot = {
    0, MLV2_VIEW_BASE - MLV2_REF_VIEW_BASE,
    MLV2_SHIM_ADDR - MLV2_REF_SHIM_ADDR, MLV2_SET_MODE,
    (uint32_t)ml_core_path, (uint32_t)ml_disabled_path, (uint32_t)ml_log_path,
    (uint32_t)ml_log_core_bad, (uint32_t)ml_log_core_reject,
    (uint32_t)ml_log_core_load
};
extern volatile Mlv2Slot *mlv2_get_slot_addr(void);

static ShimState *shim_state(int create) {
    volatile Mlv2Slot *slot = mlv2_get_slot_addr();
    ShimState *s = (ShimState *)slot->state;
    if (s && s->magic == MLV2_SHIM_MAGIC) {
        if (s->layout_magic != MLV2_LAYOUT_MAGIC) {      /* state from an older shim */
            s->view_bias = slot->view_bias;
            s->testcmd_bias = slot->testcmd_bias;
            s->layout_magic = MLV2_LAYOUT_MAGIC;
        }
        return s;
    }
    if (!create) return 0;
    uint32_t m = ml_mmap_rwx(4096u);
    if (!m) return 0;
    if (ml_make_rwx((uint32_t)slot, 4u) < 0) {
        ml_munmap(m, 4096u);
        return 0;
    }
    s = (ShimState *)m;
    ml_memset(s, 0, sizeof(*s));
    s->magic = MLV2_SHIM_MAGIC;
    s->view_bias = slot->view_bias;
    s->testcmd_bias = slot->testcmd_bias;
    s->layout_magic = MLV2_LAYOUT_MAGIC;
    slot->state = m;
    return s;
}

static void shim_try_core(ShimState *s) {
    volatile Mlv2Slot *slot = mlv2_get_slot_addr();
    int fd = ml_open((const char *)slot->core_path, ML_O_RDONLY);
    if (fd < 0) return;
    MlCoreHeader h;
    if (ml_read(fd, &h, sizeof(h)) != (int)sizeof(h) || h.magic != MLV2_CORE_MAGIC ||
        h.version != MLV2_CORE_VERSION || !h.code_size || h.code_size > MLV2_CORE_MAX ||
        (h.code_size & 3u) || !(h.init_off & 1u) || h.init_off >= h.code_size || h.fnv1a_32 == s->core_fnv) {
        ml_close(fd);
        return;
    }
    uint32_t map_len = (h.code_size + 0xfffu) & ~0xfffu;
    uint32_t base = ml_mmap_rwx(h.code_size);
    int n = base ? ml_read(fd, (void *)base, h.code_size) : -1;
    ml_close(fd);
    if (n != (int)h.code_size || ml_fnv1a((const uint8_t *)base, h.code_size) != h.fnv1a_32) {
        if (base) ml_munmap(base, map_len);
        ml_log_to((const char *)slot->log_path, ML_O_WR_CREAT_APP, (const char *)slot->log_core_bad, h.fnv1a_32);
        return;
    }
    ml_flush_all(base, base + h.code_size);
    int rc = ((int (*)(ShimState *))(base + h.init_off))(s);
    if (rc) {
        ml_munmap(base, map_len);
        ml_log_to((const char *)slot->log_path, ML_O_WR_CREAT_APP, (const char *)slot->log_core_reject, (uint32_t)rc);
        return;
    }   /* previous core stays active */
    s->core_fnv = h.fnv1a_32;
    s->core_base = base;
    s->core_loads++;
    ml_log_to((const char *)slot->log_path, ML_O_WR_CREAT_APP, (const char *)slot->log_core_load, h.fnv1a_32);
}

uint32_t ml_before_set_root(uint32_t menu, uint32_t root) {
    ShimState *s = shim_state(1);
    if (!s) return root;
    shim_try_core(s);
    return s->before_set_root ? s->before_set_root(menu, root) : root;
}

void ml_after_refresh(uint32_t menu) {
    volatile Mlv2Slot *slot = mlv2_get_slot_addr();
    int fd = ml_open((const char *)slot->disabled_path, ML_O_RDONLY);
    if (fd < 0)
        ((void (*)(void *, int))slot->set_mode_addr)((void *)(menu + MLV2_MENU_TABBAR_ICON), 3);   /* as in v1 */
    else
        ml_close(fd);
    ShimState *s = shim_state(0);
    if (s && s->after_refresh) s->after_refresh(menu);
}

int ml_before_enter(uint32_t menu, uint32_t leaf) {
    ShimState *s = shim_state(0);
    return (s && s->before_enter) ? s->before_enter(menu, leaf) : -1;
}
