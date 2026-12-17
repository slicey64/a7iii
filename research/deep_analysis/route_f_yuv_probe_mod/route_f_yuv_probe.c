/*
 * Route F YUV Probe: observation-only wrapper at the command-table dispatch
 * immediately before the encode_picture_loop call chain. It captures the
 * encoder object's record-array root, then snapshots the first populated
 * post-loop APicture packet and dumps McAvcYcData headers, the YC table, and
 * live APL bank/port tables on OFF. It does not write geometry, frame data,
 * or codec state.
 */
#include <stdint.h>

typedef uint32_t u32;
typedef uint8_t u8;

#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 64
#define O_APPEND 1024
#define O_SYNC 0x00101000

#define NR_write 4
#define NR_open 5
#define NR_close 6
#define NR_munmap 91
#define NR_mmap2 192

#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1

#define LOG_PATH "/tmp_bt/route_f_yuv_probe.log"
#define TABLE_PAGE_PA 0x04718000u
#define TABLE_OFF 0xdf4u
#define STOCK_HOOK 0x63d5f031u
#define TRAMP_VA 0x64696414u
#define TRAMP_HOOK (TRAMP_VA | 1u)

#define SCRATCH_PAGE_PA 0x04696000u
#define SCRATCH_OFF 0x300u
#define WINDOW_SIZE 0x200u
#define TELEMETRY_SIZE 0x40u
#define TELEMETRY_MAGIC 0x59555650u /* "PUVY" */
#define DONE_MAGIC 0x1u
#define PACKET_SOURCE_WORD 13u
#define PACKET_SNAPSHOT_OFFSET 0x40u
#define PACKET_DUMP_LEN 0x60u
#define MIDREC_SNAPSHOT_OFFSET 0xa0u
#define MIDREC_SNAPSHOT_LEN 0x74u
#define MIDREC_SNAPSHOT_WORDS 29u
#define MIDREC_CAPTURED_WORD 14u
#define MIDREC_CALL_WORD 14u
#define MIDREC_TARGET_CALL 0x20u
#define MIDREC_DONE_OFFSET (MIDREC_CAPTURED_WORD * 4u)
#define MIDREC_CALL_OFFSET (MIDREC_CALL_WORD * 4u)
#define TRAMP_OFFSET 0x114u
#define TRAMP_CAPACITY (WINDOW_SIZE - TRAMP_OFFSET)

#define MANAGER_ROW14_VA 0x64347564u
#define MANAGER_ROW15_VA 0x64347598u
#define MANAGER_ROW1A_VA 0x6434769cu
#define MANAGER_ROW_LEN 0x34u

#define PHYS_DELTA 0x60000000u
#define ENCODER_STATE_FROM_OBJECT 0x10u
#define PICTURE_INFO_FROM_ENCODER_STATE 0x778u
#define PICTURE_INFO_FROM_OBJECT \
    (ENCODER_STATE_FROM_OBJECT + PICTURE_INFO_FROM_ENCODER_STATE)
#define RECORD_STRIDE 0x0b3cu
#define RECORDS_TO_SCAN 8u
#define RECORD_HEAD_LEN 0x40u
#define RECORD_LOOP_FIELD_174 0x174u
#define RECORD_LOOP_FIELD_178 0x178u
#define RECORD_FLAG_OFF 0x438u
#define RECORD_SLOT_OFF 0x533u
#define RECORD_SCAN_END_OFF 0x654u
#define YC_TABLE_VA 0x6433a354u
#define YC_TABLE_STRIDE 0x24u
#define YC_TABLE_ROWS 7u
#define YC_TABLE_DUMP_LEN (YC_TABLE_STRIDE * YC_TABLE_ROWS)
#define APL_SEL_BASES_VA 0x641f0828u
#define APL_SEL_BASES_LEN 0x20u
#define APL_BANK_EXT_VA 0x641f0960u
#define APL_BANK_EXT_LEN 0x40u
#define APL_RT_FLAGS_VA 0x64653a20u
#define APL_RT_FLAGS_LEN 0xe0u
#define APL_PORT_ROWS_VA 0x641ef754u
#define APL_PORT_ROWS_LEN 0x1c0u
#define APL_DESC_RING_VA 0x641f0844u
#define APL_DESC_RING_LEN 0x80u
#define APL_DESC_COUNT_VA 0x64653b18u
#define APL_DESC_COUNT_LEN 0x08u
#define APL_GATE_60D8_VA 0x641ef4f4u
#define APL_GATE_60D8_LEN 0x30u
#define ROUTE_P1_COUNTER_VA 0x641ef500u
#define ROUTE_GLOBAL_TABLE_VA 0x64355958u
#define ROUTE_GLOBAL_TABLE_LEN 0x08u
#define APL_GATE_6098_VA 0x641ef50cu
#define APL_GATE_6098_LEN 0x30u
#define APL_DESC_RING2_VA 0x641f0998u
#define APL_DESC_RING2_LEN 0xc0u
#define CACHED_MODE_ROW0_VA 0x641f06ccu
#define CACHED_MODE_ROW1_VA 0x641f0778u
#define CACHED_MODE_ROW_LEN 0xacu
#define FW_DRAM_VA_MIN 0x64000000u
#define FW_DRAM_VA_MAX 0x64800000u
/* PA 0x11000000..0x12000000 is the captured memrsv_dmm_11 window. */
#define DMM_VA_MIN 0x71000000u
#define DMM_VA_MAX 0x72000000u
#define DEVMEM_PAGE_SIZE 0x1000u
#define DEVMEM_PAGE_CACHE_MAX 64u

#define INLINE static __attribute__((always_inline)) inline
#define NOINLINE static __attribute__((noinline))

extern const u8 route_f_yuv_probe_tramp_start[]
    __attribute__((visibility("hidden")));
extern const u8 route_f_yuv_probe_tramp_end[]
    __attribute__((visibility("hidden")));

typedef struct {
    u32 pa;
    volatile u8 *address;
} devmem_page;

typedef struct {
    long fd;
    volatile u8 *table_page;
    volatile u8 *scratch_page;
} devmem_maps;

#define WORK_WORDS 64u
static u32 work_words[WORK_WORDS]
    __attribute__((section(".data.route_f_yuv_workspace"), used)) = {0x57594f4bu};
static char work_line[192]
    __attribute__((section(".data.route_f_yuv_workspace"), used)) = {0};
static devmem_page page_cache[DEVMEM_PAGE_CACHE_MAX]
    __attribute__((section(".data.route_f_yuv_workspace"), used)) = {{0, 0}};
static u32 page_cache_count
    __attribute__((section(".data.route_f_yuv_workspace"), used)) = 0;

static const char HEX[] = "0123456789abcdef";

static const u32 MIDREC_SOURCE_ADDRESSES[MIDREC_SNAPSHOT_WORDS] = {
    0x64653a20u, 0x64653a78u, 0x64653b18u, 0x641f082cu,
    0x641f0830u, 0x641f0844u, 0x641f0850u, 0x641f0884u,
    0x641ef77cu, 0x641ef784u, 0x641ef7b4u, 0x641ef7bcu,
    0x64653a24u, 0x641ef4f4u, 0x641ef50cu, 0x641f099cu,
    0x641f0738u, 0x641f07e4u, 0x641ef500u, 0x64355958u,
    0x6435595cu, 0x64347570u, 0x643475a4u,
    0x64347568u, 0x6434759cu, 0x643476a0u,
    0x646bcb38u, 0x646bd0d8u, 0x646bc7b8u,
};

static int syscall_failed(long value)
{
    return value < 0 && value >= -4095;
}

static u32 syscall_errno(long value)
{
    return (u32)(-value);
}

INLINE long sc2(long nr, long a, long b)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r7)
                     : "memory", "cc");
    return r0;
}

INLINE long sc3(long nr, long a, long b, long c)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7)
                     : "memory", "cc");
    return r0;
}

INLINE long sc6(long nr, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3),
                     "r"(r4), "r"(r5), "r"(r7) : "memory", "cc");
    return r0;
}

INLINE long sys_open(const char *path, long flags, long mode)
{ return sc3(NR_open, (long)path, flags, mode); }
INLINE long sys_close(long fd) { return sc3(NR_close, fd, 0, 0); }

INLINE int write_all(long fd, const char *data, u32 size)
{
    u32 written = 0;
    while (written < size) {
        long amount = sc3(NR_write, fd, (long)(data + written), size - written);
        if (amount <= 0 || (u32)amount > size - written) return -1;
        written += (u32)amount;
    }
    return 0;
}

INLINE u32 append_text(char *out, u32 at, const char *text)
{
    while (*text) out[at++] = *text++;
    return at;
}

INLINE u32 append_hex(char *out, u32 at, u32 value)
{
    for (int shift = 28; shift >= 0; shift -= 4)
        out[at++] = HEX[(value >> (u32)shift) & 0xfu];
    return at;
}

NOINLINE void log_line(const char *text)
{
    u32 size = 0;
    while (text[size]) size++;
    long fd = sys_open(LOG_PATH, O_WRONLY | O_CREAT | O_APPEND | O_SYNC, 0644);
    if (syscall_failed(fd)) return;
    (void)write_all(fd, text, size);
    (void)write_all(fd, "\n", 1);
    (void)sys_close(fd);
}

NOINLINE void log_value(const char *label, u32 value)
{
    u32 at = append_text(work_line, 0, label);
    at = append_text(work_line, at, "=0x");
    at = append_hex(work_line, at, value);
    work_line[at] = 0;
    log_line(work_line);
}

NOINLINE void log_word_line(const char *label, u32 index, u32 offset,
                            volatile const u32 *words, u32 count)
{
    for (u32 start = 0; start < count; start += 10u) {
        u32 line_words = count - start;
        if (line_words > 10u) line_words = 10u;
        u32 at = append_text(work_line, 0, label);
        at = append_text(work_line, at, " index=");
        at = append_hex(work_line, at, index);
        at = append_text(work_line, at, " off=");
        at = append_hex(work_line, at, offset + start * 4u);
        for (u32 i = 0; i < line_words; i++) {
            work_line[at++] = ' ';
            at = append_hex(work_line, at, words[start + i]);
        }
        work_line[at] = 0;
        log_line(work_line);
    }
}

NOINLINE void log_telemetry(volatile const u32 *words)
{
    log_value("slot136_calls", words[2]);
    if (words[12] == DONE_MAGIC && words[3] != 0u)
        log_value("apicture_first_nonzero_call", words[3]);
    else
        log_line("apicture_first_nonzero_call=unavailable");
    log_word_line("route_f_yuv_probe_off telemetry", 0u, 0u, words,
                  TELEMETRY_SIZE / 4u);
}

static void close_maps(devmem_maps *maps)
{
    for (u32 i = 0; i < page_cache_count; i++)
        (void)sc2(NR_munmap, (long)page_cache[i].address,
                  DEVMEM_PAGE_SIZE);
    page_cache_count = 0;
    if (maps->fd >= 0) {
        (void)sys_close(maps->fd);
        maps->fd = -1;
    }
}

static volatile u8 *map_physical_page(devmem_maps *maps, u32 pa)
{
    u32 page_pa = pa & ~(DEVMEM_PAGE_SIZE - 1u);
    for (u32 i = 0; i < page_cache_count; i++)
        if (page_cache[i].pa == page_pa) return page_cache[i].address;
    if (page_cache_count >= DEVMEM_PAGE_CACHE_MAX || maps->fd < 0) {
        log_value("devmem_page_cache_full_pa", page_pa);
        return 0;
    }
    long mapped = sc6(NR_mmap2, 0, DEVMEM_PAGE_SIZE,
                      PROT_READ | PROT_WRITE, MAP_SHARED,
                      maps->fd, (long)(page_pa >> 12));
    if (syscall_failed(mapped)) {
        log_value("devmem_page_map_errno", syscall_errno(mapped));
        log_value("devmem_page_map_pa", page_pa);
        return 0;
    }
    devmem_page *entry = &page_cache[page_cache_count++];
    entry->pa = page_pa;
    entry->address = (volatile u8 *)mapped;
    return entry->address;
}

static volatile u8 *map_virtual_page(devmem_maps *maps, u32 va)
{
    return map_physical_page(maps, va - PHYS_DELTA);
}

static int read_u8_va(devmem_maps *maps, u32 va, u8 *value)
{
    volatile u8 *page = map_virtual_page(maps, va);
    if (!page) return -1;
    *value = page[(va - PHYS_DELTA) & (DEVMEM_PAGE_SIZE - 1u)];
    return 0;
}

static int read_u32_va(devmem_maps *maps, u32 va, u32 *value)
{
    u32 pa = va - PHYS_DELTA;
    if (pa & 3u) return -1;
    volatile u8 *page = map_physical_page(maps, pa);
    if (!page) return -1;
    *value = *(volatile const u32 *)(page + (pa & (DEVMEM_PAGE_SIZE - 1u)));
    return 0;
}

static int read_words_va(devmem_maps *maps, u32 va, u32 *words, u32 count)
{
    for (u32 i = 0; i < count; i++)
        if (read_u32_va(maps, va + i * 4u, &words[i]) < 0) return -1;
    return 0;
}

static int open_maps(devmem_maps *maps)
{
    maps->fd = -1;
    maps->table_page = 0;
    maps->scratch_page = 0;
    page_cache_count = 0;

    maps->fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (syscall_failed(maps->fd)) {
        log_value("devmem_open_errno", syscall_errno(maps->fd));
        maps->fd = -1;
        return -1;
    }
    maps->table_page = map_physical_page(maps, TABLE_PAGE_PA);
    maps->scratch_page = map_physical_page(maps, SCRATCH_PAGE_PA);
    if (!maps->table_page || !maps->scratch_page) {
        log_line("devmem_initial_page_map=FAIL");
        close_maps(maps);
        return -1;
    }
    return 0;
}

static void zero_window(volatile u32 *words)
{
    for (u32 i = 0; i < WINDOW_SIZE / 4u; i++) words[i] = 0;
    __sync_synchronize();
}

static int window_is_zero(volatile const u8 *window, u32 *bad_offset, u8 *bad_value)
{
    for (u32 i = 0; i < WINDOW_SIZE; i++) {
        u8 value = window[i];
        if (value != 0) {
            *bad_offset = i;
            *bad_value = value;
            return 0;
        }
    }
    return 1;
}

NOINLINE int dump_record_block(devmem_maps *maps, u32 index, u32 record_va)
{
    u8 flag = 0, slot = 0;
    u32 loop_field_174 = 0, loop_field_178 = 0;
    if (read_u8_va(maps, record_va + RECORD_FLAG_OFF, &flag) < 0 ||
        read_u8_va(maps, record_va + RECORD_SLOT_OFF, &slot) < 0 ||
        read_u32_va(maps, record_va + RECORD_LOOP_FIELD_174,
                    &loop_field_174) < 0 ||
        read_u32_va(maps, record_va + RECORD_LOOP_FIELD_178,
                    &loop_field_178) < 0) {
        log_value("record_map_failed_index", index);
        return -1;
    }
    u32 at = append_text(work_line, 0, "record index=");
    at = append_hex(work_line, at, index);
    at = append_text(work_line, at, " va=");
    at = append_hex(work_line, at, record_va);
    at = append_text(work_line, at, " flag438=");
    at = append_hex(work_line, at, flag);
    at = append_text(work_line, at, " slot533=");
    at = append_hex(work_line, at, slot);
    work_line[at] = 0;
    log_line(work_line);

    at = append_text(work_line, 0, "record loop_fields index=");
    at = append_hex(work_line, at, index);
    at = append_text(work_line, at, " +174=");
    at = append_hex(work_line, at, loop_field_174);
    at = append_text(work_line, at, " +178=");
    at = append_hex(work_line, at, loop_field_178);
    work_line[at] = 0;
    log_line(work_line);

    if (flag != 1u) {
        at = append_text(work_line, 0, "record dump skipped index=");
        at = append_hex(work_line, at, index);
        at = append_text(work_line, at, " reason=flag438_not_one");
        work_line[at] = 0;
        log_line(work_line);
        return 0;
    }

    if (read_words_va(maps, record_va, work_words,
                      RECORD_HEAD_LEN / 4u) < 0) {
        log_value("record_map_failed_index", index);
        return -1;
    }
    log_word_line("picrec_head", index, 0u,
                  (volatile const u32 *)work_words,
                  RECORD_HEAD_LEN / 4u);
    return 1;
}

static int dump_span_is_mapped(u32 start_va, u32 end_va)
{
    int in_firmware_dram = start_va >= FW_DRAM_VA_MIN &&
                           end_va <= FW_DRAM_VA_MAX;
    int in_dmm_reserved = start_va >= DMM_VA_MIN && end_va <= DMM_VA_MAX;
    return in_firmware_dram || in_dmm_reserved;
}

NOINLINE void dump_runtime_bss(devmem_maps *maps, const char *label,
                               u32 start_va, u32 length, int compact)
{
    u32 end_va = start_va + length;
    if (length == 0u || (length & 3u) != 0u || end_va < start_va ||
        start_va < FW_DRAM_VA_MIN || end_va > FW_DRAM_VA_MAX) {
        u32 at = append_text(work_line, 0, label);
        at = append_text(work_line, at, " skipped_range");
        work_line[at] = 0;
        log_line(work_line);
        return;
    }

    if (!compact) {
        u32 at = append_text(work_line, 0, label);
        at = append_text(work_line, at, " va=0x");
        at = append_hex(work_line, at, start_va);
        at = append_text(work_line, at, " pa=0x");
        at = append_hex(work_line, at, start_va - PHYS_DELTA);
        at = append_text(work_line, at, " bytes=0x");
        at = append_hex(work_line, at, length);
        work_line[at] = 0;
        log_line(work_line);
    }

    for (u32 offset = 0; offset < length; offset += 0x40u) {
        u32 remaining_words = (length - offset) / 4u;
        u32 line_words = remaining_words < 16u ? remaining_words : 16u;
        if (read_words_va(maps, start_va + offset, work_words, line_words) < 0) {
            u32 at = append_text(work_line, 0, label);
            at = append_text(work_line, at, "_map=FAIL");
            work_line[at] = 0;
            log_line(work_line);
            return;
        }
        if (!compact) {
            log_word_line(label, 0u, offset,
                          (volatile const u32 *)work_words, line_words);
        } else {
            u32 at = append_text(work_line, 0, label);
            at = append_text(work_line, at, " off=");
            at = append_hex(work_line, at, offset);
            for (u32 i = 0; i < line_words; i++)
                at = append_hex(work_line, at, work_words[i]);
            work_line[at] = 0;
            log_line(work_line);
        }
    }
    u32 map_at = append_text(work_line, 0, label);
    map_at = append_text(work_line, map_at, "_map=PASS");
    work_line[map_at] = 0;
    log_line(work_line);
}

NOINLINE void dump_apl_runtime_tables(devmem_maps *maps)
{
    log_line("apl_bss_layout=sel=641f0828/20 bank=641f0960/40 flags=64653a20/e0 desc=641f0844/80 desc_cnt=64653b18/08 gate60d8=641ef4f4/30 gate6098=641ef50c/30 desc2=641f0998/c0");
    log_line("apl_desc_ring2_cursor=641f099e dump_base=641f0998 halfword_aligned=yes");
    dump_runtime_bss(maps, "apl_sel_bases", APL_SEL_BASES_VA,
                     APL_SEL_BASES_LEN, 1);
    dump_runtime_bss(maps, "apl_bank_ext", APL_BANK_EXT_VA,
                     APL_BANK_EXT_LEN, 1);
    dump_runtime_bss(maps, "apl_rt_flags", APL_RT_FLAGS_VA,
                     APL_RT_FLAGS_LEN, 1);
    dump_runtime_bss(maps, "apl_desc_ring", APL_DESC_RING_VA,
                     APL_DESC_RING_LEN, 1);
    dump_runtime_bss(maps, "apl_desc_cnt", APL_DESC_COUNT_VA,
                     APL_DESC_COUNT_LEN, 1);
    dump_runtime_bss(maps, "apl_gate_60d8", APL_GATE_60D8_VA,
                     APL_GATE_60D8_LEN, 1);
    dump_runtime_bss(maps, "route_p1_counter", ROUTE_P1_COUNTER_VA,
                     4u, 1);
    dump_runtime_bss(maps, "route_global_table", ROUTE_GLOBAL_TABLE_VA,
                     ROUTE_GLOBAL_TABLE_LEN, 1);
    dump_runtime_bss(maps, "apl_gate_6098", APL_GATE_6098_VA,
                     APL_GATE_6098_LEN, 1);
    dump_runtime_bss(maps, "apl_desc_ring2", APL_DESC_RING2_VA,
                     APL_DESC_RING2_LEN, 1);
    dump_runtime_bss(maps, "cached_mode_row_profile0", CACHED_MODE_ROW0_VA,
                     CACHED_MODE_ROW_LEN, 1);
    dump_runtime_bss(maps, "cached_mode_row_profile1", CACHED_MODE_ROW1_VA,
                     CACHED_MODE_ROW_LEN, 1);
    dump_runtime_bss(maps, "manager_row_14", MANAGER_ROW14_VA,
                     MANAGER_ROW_LEN, 1);
    dump_runtime_bss(maps, "manager_row_15", MANAGER_ROW15_VA,
                     MANAGER_ROW_LEN, 1);
    dump_runtime_bss(maps, "manager_row_1a", MANAGER_ROW1A_VA,
                     MANAGER_ROW_LEN, 1);
    dump_runtime_bss(maps, "apl_dma_ports", APL_PORT_ROWS_VA,
                     APL_PORT_ROWS_LEN, 0);
}

NOINLINE void dump_records(devmem_maps *maps, u32 record_base_va)
{
    if ((record_base_va & 3u) != 0) {
        log_value("picture_info_dump_skipped_unaligned_base", record_base_va);
        return;
    }
    u32 final_end = record_base_va +
                    (RECORDS_TO_SCAN - 1u) * RECORD_STRIDE +
                    RECORD_SCAN_END_OFF;
    if (final_end < record_base_va ||
        !dump_span_is_mapped(record_base_va, final_end)) {
        log_value("picture_info_dump_skipped_range_end", final_end);
        return;
    }
    log_value("picture_info_dump_base", record_base_va);
    log_value("picture_info_dump_phys_base", record_base_va - PHYS_DELTA);
    log_value("picture_info_records_to_scan", RECORDS_TO_SCAN);
    log_value("picture_info_head_bytes", RECORD_HEAD_LEN);
    log_value("picture_info_record_stride", RECORD_STRIDE);
    log_value("picture_info_flag_offset", RECORD_FLAG_OFF);
    log_value("picture_info_slot_offset", RECORD_SLOT_OFF);
    log_value("picture_info_loop_field_174_offset", RECORD_LOOP_FIELD_174);
    log_value("picture_info_loop_field_178_offset", RECORD_LOOP_FIELD_178);
    u32 active_dump_count = 0;
    for (u32 i = 0; i < RECORDS_TO_SCAN; i++) {
        u32 record_va = record_base_va + i * RECORD_STRIDE;
        int result = dump_record_block(maps, i, record_va);
        if (result < 0) break;
        active_dump_count += (u32)result;
    }
    log_value("picture_info_active_dump_count", active_dump_count);
}

NOINLINE void dump_packet_snapshot(volatile const u32 *telemetry)
{
    log_value("apicture_snapshot_bytes", PACKET_DUMP_LEN);
    log_value("apicture_snapshot_source_va", telemetry[PACKET_SOURCE_WORD]);
    volatile const u32 *packet = (volatile const u32 *)
        ((volatile const u8 *)telemetry + PACKET_SNAPSHOT_OFFSET);
    for (u32 offset = 0; offset < PACKET_DUMP_LEN; offset += 0x40u) {
        u32 remaining_words = (PACKET_DUMP_LEN - offset) / 4u;
        u32 line_words = remaining_words < 16u ? remaining_words : 16u;
        log_word_line("apicture_packet", 0u, offset,
                      packet + offset / 4u, line_words);
    }
}

NOINLINE void dump_packet_off_live(devmem_maps *maps, u32 packet_va)
{
    if (packet_va < FW_DRAM_VA_MIN ||
        packet_va > FW_DRAM_VA_MAX - PACKET_DUMP_LEN) {
        log_value("apicture_packet_off_live_source_va_rejected", packet_va);
        return;
    }

    if (read_words_va(maps, packet_va, work_words,
                      PACKET_DUMP_LEN / 4u) < 0) {
        log_line("apicture_packet_off_live_map=FAIL");
        return;
    }
    log_value("apicture_packet_off_live_source_va", packet_va);
    log_value("apicture_packet_off_live_bytes", PACKET_DUMP_LEN);
    log_word_line("apicture_packet_off_live", 0u, 0u,
                  (volatile const u32 *)work_words, 16u);
    log_word_line("apicture_packet_off_live", 0u, 0x40u,
                  (volatile const u32 *)(work_words + 16u), 8u);
    log_line("apicture_packet_off_live_map=PASS");
}

NOINLINE void dump_yc_table(devmem_maps *maps)
{
    u32 end_va = YC_TABLE_VA + YC_TABLE_DUMP_LEN;
    if (end_va < YC_TABLE_VA ||
        !dump_span_is_mapped(YC_TABLE_VA, end_va)) {
        log_value("yc_table_dump_skipped_range_end", end_va);
        return;
    }

    if (read_words_va(maps, YC_TABLE_VA, work_words,
                      YC_TABLE_DUMP_LEN / 4u) < 0) {
        log_line("yc_table_map=FAIL");
        return;
    }

    log_value("yc_table_base_va", YC_TABLE_VA);
    log_value("yc_table_bytes", YC_TABLE_DUMP_LEN);
    log_value("yc_table_rows", YC_TABLE_ROWS);
    for (u32 row = 0; row < YC_TABLE_ROWS; row++) {
        volatile const u32 *row_words =
            (volatile const u32 *)(work_words + row * (YC_TABLE_STRIDE / 4u));
        log_word_line("yc_table_row", row, 0u, row_words,
                      YC_TABLE_STRIDE / 4u);
    }
    log_line("yc_table_map=PASS");
}

NOINLINE void route_f_yuv_probe_on(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("route_f_yuv_probe_on precheck=FAIL mapping");
        return;
    }
    volatile u32 *hook = (volatile u32 *)(maps.table_page + TABLE_OFF);
    volatile u8 *window = maps.scratch_page + SCRATCH_OFF;
    volatile u32 *window_words = (volatile u32 *)window;
    __sync_synchronize();
    u32 pointer = *hook;
    __sync_synchronize();
    if (pointer != STOCK_HOOK) {
        log_value("route_f_yuv_probe_on precheck_hook", pointer);
        log_line("route_f_yuv_probe_on precheck=FAIL hook_not_stock");
        close_maps(&maps);
        return;
    }
    u32 bad_offset = 0;
    u8 bad_value = 0;
    if (!window_is_zero(window, &bad_offset, &bad_value)) {
        log_value("route_f_yuv_probe_on precheck_scratch_offset", bad_offset);
        log_value("route_f_yuv_probe_on precheck_scratch_value", bad_value);
        log_line("route_f_yuv_probe_on precheck=FAIL scratch_not_zero");
        close_maps(&maps);
        return;
    }
    log_value("route_f_yuv_probe_on precheck_window_bytes", WINDOW_SIZE);
    log_line("route_f_yuv_probe_on precheck=PASS hook_stock scratch_zero");

    u32 trampoline_size = (u32)(uintptr_t)route_f_yuv_probe_tramp_end -
                          (u32)(uintptr_t)route_f_yuv_probe_tramp_start;
    if (trampoline_size == 0 || trampoline_size > TRAMP_CAPACITY ||
        (trampoline_size & 3u) != 0) {
        log_value("route_f_yuv_probe_on trampoline_size", trampoline_size);
        log_line("route_f_yuv_probe_on armed=FAIL invalid_trampoline_size");
        close_maps(&maps);
        return;
    }
    zero_window(window_words);
    for (u32 i = 0; i < MIDREC_SNAPSHOT_WORDS; i++)
        window_words[MIDREC_SNAPSHOT_OFFSET / 4u + i] =
            MIDREC_SOURCE_ADDRESSES[i];
    const u32 *source = (const u32 *)route_f_yuv_probe_tramp_start;
    volatile u32 *destination = (volatile u32 *)(window + TRAMP_OFFSET);
    for (u32 i = 0; i < trampoline_size / 4u; i++) destination[i] = source[i];
    window_words[0] = TELEMETRY_MAGIC;
    __sync_synchronize();
    int readback_ok = window_words[0] == TELEMETRY_MAGIC;
    for (u32 i = 1; i < TELEMETRY_SIZE / 4u; i++)
        if (window_words[i] != 0) readback_ok = 0;
    for (u32 i = 0; i < MIDREC_SNAPSHOT_WORDS; i++)
        if (window_words[MIDREC_SNAPSHOT_OFFSET / 4u + i] !=
            MIDREC_SOURCE_ADDRESSES[i])
            readback_ok = 0;
    for (u32 i = 0; i < trampoline_size / 4u; i++)
        if (destination[i] != source[i]) readback_ok = 0;
    __sync_synchronize();
    if (!readback_ok) {
        zero_window(window_words);
        log_line("route_f_yuv_probe_on armed=FAIL scratch_readback");
        close_maps(&maps);
        return;
    }
    *hook = TRAMP_HOOK;
    __sync_synchronize();
    u32 hook_after = *hook;
    __sync_synchronize();
    if (hook_after != TRAMP_HOOK) {
        if (*hook == STOCK_HOOK) zero_window(window_words);
        log_value("route_f_yuv_probe_on armed_hook_readback", hook_after);
        log_line("route_f_yuv_probe_on armed=FAIL hook_readback");
        close_maps(&maps);
        return;
    }
    log_value("route_f_yuv_probe_on armed_hook", hook_after);
    log_line("route_f_yuv_probe_on armed=PASS geometry_writes=0");
    close_maps(&maps);
}

NOINLINE void route_f_yuv_probe_off(void)
{
    devmem_maps maps;
    if (open_maps(&maps) < 0) {
        log_line("route_f_yuv_probe_off status=FAIL mapping");
        return;
    }
    volatile u32 *hook = (volatile u32 *)(maps.table_page + TABLE_OFF);
    volatile u32 *window_words =
        (volatile u32 *)(maps.scratch_page + SCRATCH_OFF);
    __sync_synchronize();
    u32 hook_before = *hook;
    if (hook_before == TRAMP_HOOK) {
        *hook = STOCK_HOOK;
        __sync_synchronize();
    } else if (hook_before != STOCK_HOOK) {
        log_value("route_f_yuv_probe_off hook_unexpected", hook_before);
        log_line("route_f_yuv_probe_off status=FAIL hook_not_owned scratch_kept");
        close_maps(&maps);
        return;
    }
    u32 hook_after = *hook;
    __sync_synchronize();
    log_value("route_f_yuv_probe_off hook_before", hook_before);
    log_value("route_f_yuv_probe_off hook_after", hook_after);
    if (hook_after != STOCK_HOOK) {
        log_line("route_f_yuv_probe_off status=FAIL hook_restore scratch_kept");
        close_maps(&maps);
        return;
    }
    log_telemetry(window_words);
    log_value("midrec_captured", window_words[MIDREC_CAPTURED_WORD]);
    log_value("midrec_call", window_words[MIDREC_CALL_WORD]);
    if (window_words[MIDREC_CAPTURED_WORD] == MIDREC_TARGET_CALL &&
        window_words[MIDREC_CALL_WORD] == MIDREC_TARGET_CALL) {
        log_word_line("midrec_active_bss", 0u, 0u,
                      window_words + MIDREC_SNAPSHOT_OFFSET / 4u,
                      MIDREC_SNAPSHOT_WORDS);
    } else {
        log_line("midrec_active_bss=unavailable reason=call_20_not_captured");
    }
    if (window_words[0] != TELEMETRY_MAGIC) {
        u32 bad_offset = 0;
        u8 bad_value = 0;
        int zero_ok = window_is_zero((volatile const u8 *)window_words,
                                     &bad_offset, &bad_value);
        if (!zero_ok) {
            log_value("route_f_yuv_probe_off scratch_bad_offset", bad_offset);
            log_value("route_f_yuv_probe_off scratch_bad_value", bad_value);
            log_line("route_f_yuv_probe_off status=FAIL unknown_scratch_kept");
            close_maps(&maps);
            return;
        }
        log_line("route_f_yuv_probe_off status=PASS hook_stock scratch_already_zero");
        close_maps(&maps);
        return;
    }
    u32 slot_calls = window_words[2];
    int packet_captured = window_words[1] != 0u &&
                          window_words[12] == DONE_MAGIC;
    log_value("packet_captured", packet_captured ? 1u : 0u);
    if (packet_captured) {
        dump_packet_snapshot(window_words);
    } else {
        log_line("apicture_packet_snapshot=unavailable reason=no_nonzero_packet");
        u32 packet_va = window_words[PACKET_SOURCE_WORD];
        if (packet_va >= FW_DRAM_VA_MIN &&
            packet_va <= FW_DRAM_VA_MAX - PACKET_DUMP_LEN) {
            dump_packet_off_live(&maps, packet_va);
        } else if (packet_va != 0u) {
            log_value("apicture_packet_off_live_source_va_rejected", packet_va);
        } else {
            log_line("apicture_packet_off_live=unavailable reason=no_source_va");
        }
    }
    if (window_words[9] != 0u) {
        dump_records(&maps, window_words[9]);
    } else {
        log_line("picture_info_dump=skipped reason=no_picture_info_base");
    }
    dump_yc_table(&maps);
    dump_apl_runtime_tables(&maps);

    zero_window(window_words);
    u32 bad_offset = 0;
    u8 bad_value = 0;
    int zero_ok = window_is_zero((volatile const u8 *)window_words,
                                 &bad_offset, &bad_value);
    if (zero_ok) {
        if (slot_calls != 0u && !packet_captured)
            log_line("route_f_yuv_probe_off status=INCOMPLETE hook_stock packet_captured=0 scratch_zero");
        else if (slot_calls == 0u)
            log_line("route_f_yuv_probe_off status=PASS hook_stock no_slot136_calls scratch_zero");
        else
            log_line("route_f_yuv_probe_off status=PASS hook_stock scratch_zero");
    } else {
        log_value("route_f_yuv_probe_off scratch_bad_offset", bad_offset);
        log_value("route_f_yuv_probe_off scratch_bad_value", bad_value);
        log_line("route_f_yuv_probe_off status=FAIL scratch_zero_readback");
    }
    close_maps(&maps);
}

__attribute__((visibility("default")))
void route_f_yuv_probe_life(int on)
{
    if (on) route_f_yuv_probe_on();
    else    route_f_yuv_probe_off();
}
