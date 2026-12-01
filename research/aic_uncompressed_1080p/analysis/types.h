/* a7iii av-cam.bin recovered types (fw 4.04, base 0x635C6000) */
#ifndef A7III_TYPES_H
#define A7III_TYPES_H
#include <stdint.h>

/* AIC per-unit config as assembled in aic_dispatch_unit (FUN_637760ec):
 *   byte mode;   // cfg[0] low byte  -> 4=AIC-compressed, 6=uncompressed 8-bit 4:2:2
 *   byte fmt;    // cfg[1] low byte  -> 7 typical
 *   byte flag;   // cfg[4] low byte
 *   ... (burst/size fields packed into the 16-byte HW record)
 */
typedef struct aic_cfg {
    uint8_t  mode;     /* +0x00 */
    uint8_t  fmt;      /* +0x01 */
    uint16_t field2;   /* +0x02 (u16; 4 in mode6 build) */
    uint8_t  flag;     /* +0x04 */
    uint8_t  pad5;     /* +0x05 */
    /* remaining packed fields TBD */
} aic_cfg_t;

/* YC mode table entry (stride 0x24) — two {w,h,id,flag} groups */
typedef struct yc_entry {
    uint16_t w0, h0;   /* +0x00 display/out size   */
    uint32_t idA;      /* +0x04 group-A pool/desc id (1080p=0x297) */
    uint16_t flagA;    /* +0x08 */
    uint16_t w1, h1;   /* +0x0a buffer size        */
    uint16_t pad0e;    /* +0x0e */
    uint32_t idB;      /* +0x10 group-B pool id (1080p=0x295; hd_comp0 -> 0x2d9) */
    uint32_t comp;     /* +0x14 1=AIC, 0=uncompressed (hd_comp0 -> 0) */
    uint8_t  rest[0x0c];
} yc_entry_t;          /* 0x24 bytes */

#endif

/* Spica AIC-unit group descriptor (Codex-recovered, FUN_63d7670a/63d766b0).
 * The three unit ids are encoder-path AIC HW units; mode set purely from comp. */
typedef struct spica_group {
    uint8_t  unknown_00[0x04]; /* +0x00 */
    uint32_t unit_id_04;       /* +0x04 */
    uint32_t unit_id_08;       /* +0x08 */
    uint32_t unit_id_0c;       /* +0x0c */
    int32_t  comp;             /* +0x10 cached comp */
} spica_group_t;

/* Mode descriptor passed through FUN_63a43588 -> FUN_63a44fc4:
 *   +0x04 = "mode" selector (-> FUN_63d6d0b6 / sensor path)
 *   +0x08 = COMP flag that drives the AIC units (0 => uncompressed mode 6)
 * This +0x08 is SEPARATE from yc_entry.comp (+0x14). hd_comp0 patches yc_entry.comp
 * but NOT this, so the AIC units stay compressed -> 64px stripes. (working hypothesis) */

/* ===== DeepSeek 2026-12-01 corrections / additions =====
 * (a) yc_entry_t above is shifted +4 vs the live bytes. Observed 1080p row base
 *     0x6433A3A0 (stride 0x24): u32 idA@0x00, u16 flagA@0x04, u16 w@0x06,
 *     u16 h@0x08, u16 pad@0x0A, u32 idB@0x0C, u32 comp@0x10 (0/1), rest zero.
 * (b) spica_group_t targets units 0x35/0x33/0x34, NOT the encoder units
 *     0x52-0x57/0x78-0x7D. See DEEPSEEK_FINDINGS.md section 0-2.
 */
typedef struct spica_obj {
    uint32_t ref;              /* +0x00 = global+8 */
    uint32_t key;              /* +0x04 = desc[0] (object selector; FUN_63a44d48 match) */
    uint32_t state;            /* +0x08 0=free, 1=alloc, 2=in-use */
    uint8_t  control[0xA8];    /* +0x0C control block */
} spica_obj_t;

typedef struct spica_group_fixed {
    uint32_t ref;              /* +0x00 = global+8 */
    uint32_t unit_a;           /* +0x04 = 0x35 */
    uint32_t unit_b;           /* +0x08 = 0x33 */
    uint32_t unit_c;           /* +0x0C = 0x34 */
    uint32_t mode;             /* +0x10 (FUN_63d7658a) */
    uint32_t comp;             /* +0x14 (FUN_63d7670a) */
    uint8_t  busy;             /* +0x18 */
    uint8_t  pad19[3];
} spica_group_fixed_t;

typedef struct seq_ctx {
    uint8_t  pad000[0x140];
    uint8_t  yc_comp;          /* +0x140 0=uncompressed, 1=AIC (yc row comp) */
    uint8_t  pad141[0xC23];
    uint32_t aic_handle;       /* +0xD64 SyncResMgr handle; bit31 selects AIC bank */
} seq_ctx_t;
