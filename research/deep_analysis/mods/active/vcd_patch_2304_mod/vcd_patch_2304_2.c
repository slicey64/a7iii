/*
 * VcdPatch2304.mod — Sony A7 III (ILCE-7M3 FW 4.04), SMOD v2 lifecycle mod.
 *
 * The firmware image on flash is opened read-only. ON copies the verified
 * image to RAM, changes only CREATE_CH's height immediate at file offset
 * 0x118ae8, and uses MS_BIND to cover the original path. OFF detaches that
 * bind and removes the staged copy. No remount or write-open of /usr occurs.
 *
 * Optional RTOS counters wrap the two verified PA function pointers with
 * Thumb trampolines in the supplied scratch area. If either stock pointer,
 * /dev/mem access, mapping, or volatile readback check fails, the bind
 * patch remains active and the counter installer reports the reason.
 */

#include <stddef.h>
#include <stdint.h>

/* ARM EABI Linux syscall numbers used by the camera's 32-bit process. */
#define NR_read       3
#define NR_write      4
#define NR_open       5
#define NR_close      6
#define NR_unlink     10
#define NR_lseek      19
#define NR_mount      21
#define NR_mkdir      39
#define NR_rmdir      40
#define NR_umount2    52
#define NR_munmap     91
#define NR_fsync      118
#define NR_fstat64    197
#define NR_pread64    180
#define NR_pwrite64   181
#define NR_mmap2      192
#define NR_statfs     99

#define O_RDONLY      0
#define O_WRONLY      1
#define O_RDWR        2
#define O_CREAT       64
#define O_EXCL        128
#define O_SYNC        0x00101000
#define O_APPEND      1024

#define PROT_READ     1
#define PROT_WRITE    2
#define MAP_SHARED    1
#define MS_BIND       4096
#define MNT_DETACH    2

#define STOCK_PATH    "/usr/codec/vcd_firmware.bin"
#define RAM_PATH      "/tmp_bt/vcd_fw_2304.bin"
#define TMPFS_DIR_PATH "/tmp_bt/vcd_ram"
#define TMPFS_PATH     "/tmp_bt/vcd_ram/vcd_fw_2304.bin"
#define LOG_PATH      "/tmp_bt/vcd_patch_2304.log"

#define STOCK_SIZE    5445340u
#define PATCH_OFFSET  0x00118ae8u
#define STOCK_WORD    0x2c420811u
#define PATCH_WORD    0x2c4208a1u

#define STOCK_LOAD    0x63d56fc1u
#define STOCK_EXIT    0x63d56f89u
#define LOAD_PTR_PA   0x0471793cu
#define EXIT_PTR_PA   0x04717c18u
#define PTR_PAGE      0x04717000u
#define LOAD_PTR_OFF  0x0000093cu
#define EXIT_PTR_OFF  0x00000c18u

#define SCRATCH_VA    0x64696100u
#define SCRATCH_PAGE  0x04696000u
#define SCRATCH_OFF   0x00000100u
#define SCRATCH_SIZE  0x80u
#define LOAD_TRAMP_VA 0x64696120u
#define EXIT_TRAMP_VA 0x64696140u
#define LOAD_TRAMP_OFF 0x00000120u
#define EXIT_TRAMP_OFF 0x00000140u
#define COUNTER_LOAD_OFF 0x00000104u
#define COUNTER_EXIT_OFF 0x00000108u

#define EXPECTED_FREE_BYTES (7u * 1024u * 1024u)
#define TMPFS_OPTIONS "size=8m"
#define COPY_CHUNK 1024u

_Static_assert(PTR_PAGE + LOAD_PTR_OFF == LOAD_PTR_PA, "LOADFW pointer page offset mismatch");
_Static_assert(PTR_PAGE + EXIT_PTR_OFF == EXIT_PTR_PA, "VCDEXIT pointer page offset mismatch");
_Static_assert((LOAD_PTR_OFF & 3u) == 0 && (EXIT_PTR_OFF & 3u) == 0,
               "RTOS pointer slots must be word aligned");
_Static_assert(SCRATCH_OFF + SCRATCH_SIZE == 0x180u,
               "scratch mapping span must cover VA 0x64696100..0x6469617f");

/* Linux ARM EABI's stat64 field layout; the image size is well below 2 GiB. */
typedef struct {
    uint64_t st_dev;
    uint32_t pad0;
    uint32_t st_ino_compat;
    uint32_t st_mode;
    uint32_t st_nlink;
    uint32_t st_uid;
    uint32_t st_gid;
    uint64_t st_rdev;
    uint32_t pad3;
    int64_t  st_size;
    uint32_t st_blksize;
    uint64_t st_blocks;
    uint32_t st_atime;
    uint32_t st_atime_nsec;
    uint32_t st_mtime;
    uint32_t st_mtime_nsec;
    uint32_t st_ctime;
    uint32_t st_ctime_nsec;
    uint64_t st_ino;
} arm_stat64_t;

_Static_assert(__builtin_offsetof(arm_stat64_t, st_size) == 48,
               "unexpected ARM fstat64 ABI");
_Static_assert(sizeof(arm_stat64_t) == 104, "unexpected ARM fstat64 size");

/* 32-bit ARM statfs layout; f_bavail * f_frsize matches statvfs semantics. */
typedef struct {
    int32_t f_type;
    int32_t f_bsize;
    int32_t f_blocks;
    int32_t f_bfree;
    int32_t f_bavail;
    int32_t f_files;
    int32_t f_ffree;
    int32_t f_fsid[2];
    int32_t f_namelen;
    int32_t f_frsize;
    int32_t f_flags;
    int32_t f_spare[4];
} arm_statfs32_t;

_Static_assert(sizeof(arm_statfs32_t) == 64, "unexpected ARM statfs ABI");
_Static_assert(__builtin_offsetof(arm_statfs32_t, f_bavail) == 16,
               "unexpected ARM statfs f_bavail offset");
_Static_assert(__builtin_offsetof(arm_statfs32_t, f_frsize) == 40,
               "unexpected ARM statfs f_frsize offset");

static inline long sc3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static inline long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0" : "+r"(r0)
                     : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
                     : "memory");
    return r0;
}

static int syscall_failed(long r)
{
    return r < 0 && r >= -4095;
}

static uint32_t syscall_errno(long r)
{
    return syscall_failed(r) ? (uint32_t)(-r) : 0u;
}

static int sys_open(const char *path, int flags, int mode)
{
    return (int)sc3(NR_open, (long)path, flags, mode);
}

static int sys_close(int fd)
{
    return (int)sc3(NR_close, fd, 0, 0);
}

static int write_all(int fd, const uint8_t *buf, uint32_t len)
{
    uint32_t done = 0;
    while (done < len) {
        long r = sc3(NR_write, fd, (long)(buf + done), (long)(len - done));
        if (r == -4) continue; /* EINTR */
        if (r <= 0) return -1;
        done += (uint32_t)r;
    }
    return 0;
}

static int pread_all(int fd, uint32_t off, uint8_t *buf, uint32_t len)
{
    uint32_t done = 0;
    while (done < len) {
        long r = sc6(NR_pread64, fd, (long)(buf + done), (long)(len - done),
                     0, (long)(off + done), 0);
        if (r == -4) continue; /* EINTR */
        if (r <= 0) return -1;
        done += (uint32_t)r;
    }
    return 0;
}

static int pwrite_all(int fd, uint32_t off, const uint8_t *buf, uint32_t len)
{
    uint32_t done = 0;
    while (done < len) {
        long r = sc6(NR_pwrite64, fd, (long)(buf + done), (long)(len - done),
                     0, (long)(off + done), 0);
        if (r == -4) continue; /* EINTR */
        if (r <= 0) return -1;
        done += (uint32_t)r;
    }
    return 0;
}

static void log_write(const char *key, const char *value)
{
    char line[160];
    uint32_t n = 0;
    while (*key && n < sizeof(line) - 2u) line[n++] = *key++;
    line[n++] = ' ';
    while (*value && n < sizeof(line) - 2u) line[n++] = *value++;
    line[n++] = '\n';
    int fd = sys_open(LOG_PATH, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) {
        (void)write_all(fd, (const uint8_t *)line, n);
        (void)sys_close(fd);
    }
}

static void log_hex(const char *key, uint32_t value)
{
    static const char digits[] = "0123456789abcdef";
    char out[11];
    out[0] = '0';
    out[1] = 'x';
    for (uint32_t i = 0; i < 8; i++)
        out[2u + i] = digits[(value >> (28u - 4u * i)) & 0xfu];
    out[10] = 0;
    log_write(key, out);
}

static void log_result(const char *key, long result)
{
    log_hex(key, (uint32_t)result);
}

static uint32_t load_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void store_u32_le(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

static int file_size64(int fd, uint64_t *out)
{
    arm_stat64_t st;
    long r = sc3(NR_fstat64, fd, (long)&st, 0);
    if (syscall_failed(r) || st.st_size < 0) return -1;
    *out = (uint64_t)st.st_size;
    return 0;
}

/* Raw statfs provides statvfs's available-block and fragment-size values. */
static int statvfs_available_bytes(const char *path, uint64_t *out)
{
    arm_statfs32_t st;
    uint8_t *raw = (uint8_t *)&st;
    for (uint32_t i = 0; i < sizeof(st); i++) raw[i] = 0;
    long r = sc3(NR_statfs, (long)path, (long)&st, 0);
    if (syscall_failed(r)) {
        log_hex("statvfs_errno", syscall_errno(r));
        return -1;
    }
    uint32_t frsize = st.f_frsize > 0 ? (uint32_t)st.f_frsize :
                      (st.f_bsize > 0 ? (uint32_t)st.f_bsize : 0u);
    if (!frsize || st.f_bavail < 0) return -1;
    *out = (uint64_t)(uint32_t)st.f_bavail * (uint64_t)frsize;
    return 0;
}

static int read_file_word(const char *path, uint32_t *word)
{
    uint8_t b[4];
    int fd = sys_open(path, O_RDONLY, 0);
    if (fd < 0) return fd;
    int rc = pread_all(fd, PATCH_OFFSET, b, sizeof(b));
    int close_rc = sys_close(fd);
    if (rc < 0 || close_rc < 0) return -1;
    *word = load_u32_le(b);
    return 0;
}

static const char *stage_path(int used_tmpfs)
{
    return used_tmpfs ? TMPFS_PATH : RAM_PATH;
}

static void cleanup_stage_on_error(const char *path, int stage_created,
                                   int tmpfs_mounted, int tmpfs_dir_created)
{
    int stage_gone = !stage_created;
    if (stage_created) {
        long r = sc3(NR_unlink, (long)path, 0, 0);
        log_result("stage_unlink_result", r);
        stage_gone = !syscall_failed(r) || syscall_errno(r) == 2u;
        if (syscall_failed(r) && syscall_errno(r) != 2u)
            log_hex("stage_unlink_errno", syscall_errno(r));
    }

    int tmpfs_gone = !tmpfs_mounted;
    if (tmpfs_mounted && stage_gone) {
        long r = sc3(NR_umount2, (long)TMPFS_DIR_PATH, MNT_DETACH, 0);
        log_result("tmpfs_umount_result", r);
        tmpfs_gone = !syscall_failed(r) || syscall_errno(r) == 2u || syscall_errno(r) == 22u;
        if (syscall_failed(r) && !tmpfs_gone)
            log_hex("tmpfs_umount_errno", syscall_errno(r));
    }

    if (tmpfs_dir_created && tmpfs_gone && stage_gone) {
        long r = sc3(NR_rmdir, (long)TMPFS_DIR_PATH, 0, 0);
        log_result("tmpfs_rmdir_result", r);
        if (syscall_failed(r) && syscall_errno(r) != 2u && syscall_errno(r) != 22u)
            log_hex("tmpfs_rmdir_errno", syscall_errno(r));
    }
}

static int copy_and_patch(int src_fd, int dst_fd)
{
    uint8_t buf[COPY_CHUNK];
    uint32_t off = 0;
    while (off < STOCK_SIZE) {
        uint32_t n = STOCK_SIZE - off;
        if (n > sizeof(buf)) n = sizeof(buf);
        if (pread_all(src_fd, off, buf, n) < 0) return -1;
        if (write_all(dst_fd, buf, n) < 0) return -2;
        off += n;
    }

    uint8_t patch[4];
    store_u32_le(patch, PATCH_WORD);
    if (pwrite_all(dst_fd, PATCH_OFFSET, patch, sizeof(patch)) < 0) return -3;
    long r = sc3(NR_fsync, dst_fd, 0, 0);
    if (syscall_failed(r)) {
        log_hex("stage_fsync_errno", syscall_errno(r));
        return -4;
    }
    return 0;
}

static int prepare_stage(uint64_t free_bytes, int *used_tmpfs,
                         int *tmpfs_dir_created, int *tmpfs_mounted)
{
    log_hex("statvfs_free_mb", (uint32_t)(free_bytes >> 20));

    if (free_bytes >= EXPECTED_FREE_BYTES) {
        *used_tmpfs = 0;
        log_write("stage_path", RAM_PATH);
        log_hex("used_tmpfs", 0);
        return 0;
    }

    long r = sc3(NR_mkdir, (long)TMPFS_DIR_PATH, 0755, 0);
    log_result("tmpfs_mkdir_result", r);
    if (syscall_failed(r)) {
        log_hex("tmpfs_mkdir_errno", syscall_errno(r));
        return -1;
    }
    *tmpfs_dir_created = 1;
    r = sc6(NR_mount, (long)"tmpfs", (long)TMPFS_DIR_PATH, (long)"tmpfs", 0,
            (long)TMPFS_OPTIONS, 0);
    log_result("tmpfs_mount_result", r);
    if (syscall_failed(r)) {
        log_hex("tmpfs_mount_errno", syscall_errno(r));
        cleanup_stage_on_error(TMPFS_PATH, 0, 0, *tmpfs_dir_created);
        return -1;
    }
    *used_tmpfs = 1;
    *tmpfs_mounted = 1;
    log_write("stage_path", TMPFS_PATH);
    log_hex("used_tmpfs", 1);
    return 0;
}

static int make_staged_copy(const char *path, int src_fd, int *stage_created)
{
    int dst_fd = sys_open(path, O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (dst_fd < 0) {
        log_result("stage_open_result", dst_fd);
        log_hex("stage_open_errno", syscall_errno(dst_fd));
        return -1;
    }
    *stage_created = 1;

    int rc = copy_and_patch(src_fd, dst_fd);
    if (rc < 0) {
        log_hex("stage_copy_status", (uint32_t)(-rc));
        (void)sys_close(dst_fd);
        return -1;
    }
    long close_rc = sys_close(dst_fd);
    if (syscall_failed(close_rc)) {
        log_hex("stage_close_errno", syscall_errno(close_rc));
        return -1;
    }

    int verify_fd = sys_open(path, O_RDONLY, 0);
    if (verify_fd < 0) {
        log_result("stage_verify_open_result", verify_fd);
        log_hex("stage_verify_open_errno", syscall_errno(verify_fd));
        return -1;
    }
    uint64_t size = 0;
    uint8_t word_bytes[4];
    int size_rc = file_size64(verify_fd, &size);
    int read_rc = pread_all(verify_fd, PATCH_OFFSET, word_bytes, sizeof(word_bytes));
    close_rc = sys_close(verify_fd);
    if (size_rc < 0 || read_rc < 0 || syscall_failed(close_rc)) {
        log_write("stage_verify_status", "io_error");
        return -1;
    }
    log_hex("stage_size_lo", (uint32_t)size);
    log_hex("stage_size_hi", (uint32_t)(size >> 32));
    log_hex("stage_patch_word", load_u32_le(word_bytes));
    if (size != STOCK_SIZE || load_u32_le(word_bytes) != PATCH_WORD) {
        log_write("stage_verify_status", "mismatch");
        return -1;
    }
    log_write("stage_verify_status", "ok");
    return 0;
}

static void release_devmem_maps(int fd, volatile uint8_t *ptr_page, int ptr_mapped,
                                volatile uint8_t *scratch_page, int scratch_mapped)
{
    if (scratch_mapped) (void)sc3(NR_munmap, (long)scratch_page, 4096, 0);
    if (ptr_mapped) (void)sc3(NR_munmap, (long)ptr_page, 4096, 0);
    (void)sys_close(fd);
}

static int sync_scratch_mapping(volatile uint8_t *scratch)
{
    static const uint16_t expected_code[8] = {
        0xb40c, 0x4a03, 0x6813, 0x3301,
        0x6013, 0xbc0c, 0xf8df, 0xf004
    };
    volatile uint32_t *header = (volatile uint32_t *)scratch;
    volatile uint32_t *load_lit =
        (volatile uint32_t *)(scratch + (LOAD_TRAMP_OFF - SCRATCH_OFF) + 16u);
    volatile uint32_t *exit_lit =
        (volatile uint32_t *)(scratch + (EXIT_TRAMP_OFF - SCRATCH_OFF) + 16u);

    __sync_synchronize();
    if (header[0] != 0x32333034u || header[1] != 0 ||
        header[2] != 0 || header[3] != 1u) return -1;

    for (uint32_t i = 0; i < 8; i++) {
        uint32_t load_off = LOAD_TRAMP_OFF - SCRATCH_OFF + i * 2u;
        uint32_t exit_off = EXIT_TRAMP_OFF - SCRATCH_OFF + i * 2u;
        uint16_t load_word = (uint16_t)scratch[load_off] |
                             ((uint16_t)scratch[load_off + 1u] << 8);
        uint16_t exit_word = (uint16_t)scratch[exit_off] |
                             ((uint16_t)scratch[exit_off + 1u] << 8);
        if (load_word != expected_code[i] || exit_word != expected_code[i]) return -1;
    }
    if (load_lit[0] != SCRATCH_VA + 4u || load_lit[1] != STOCK_LOAD ||
        exit_lit[0] != SCRATCH_VA + 8u || exit_lit[1] != STOCK_EXIT) return -1;
    __sync_synchronize();
    return 0;
}

static int zero_scratch(volatile uint8_t *scratch)
{
    for (uint32_t i = 0; i < SCRATCH_SIZE; i++) scratch[i] = 0;
    __sync_synchronize();
    for (uint32_t i = 0; i < SCRATCH_SIZE; i++) {
        if (scratch[i] != 0) return -1;
    }
    __sync_synchronize();
    return 0;
}

static int restore_one_pointer(volatile uint32_t *ptr_words, uint32_t index,
                               uint32_t trampoline, uint32_t stock, uint32_t *after)
{
    uint32_t value = ptr_words[index];
    if (value == trampoline) {
        ptr_words[index] = stock;
        __sync_synchronize();
        value = ptr_words[index];
    } else if (value != stock) {
        *after = value;
        return -2;
    }
    *after = value;
    return value == stock ? 0 : -1;
}

/* Returns 1 if at least one of this mod's pointer hooks remains installed. */
static int install_counters(void)
{
    int fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        log_write("rtos_counter_status", "devmem_open_failed");
        log_hex("rtos_devmem_errno", syscall_errno(fd));
        return 0;
    }

    long ptr_map_rc = sc6(NR_mmap2, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED,
                          fd, (long)(PTR_PAGE >> 12));
    if (syscall_failed(ptr_map_rc)) {
        log_write("rtos_counter_status", "pointer_page_mmap_failed");
        log_hex("rtos_ptr_mmap_errno", syscall_errno(ptr_map_rc));
        release_devmem_maps(fd, 0, 0, 0, 0);
        return 0;
    }
    volatile uint8_t *ptr_page = (volatile uint8_t *)ptr_map_rc;

    long scratch_map_rc = sc6(NR_mmap2, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED,
                              fd, (long)(SCRATCH_PAGE >> 12));
    if (syscall_failed(scratch_map_rc)) {
        log_write("rtos_counter_status", "scratch_page_mmap_failed");
        log_hex("rtos_scratch_mmap_errno", syscall_errno(scratch_map_rc));
        release_devmem_maps(fd, ptr_page, 1, 0, 0);
        return 0;
    }
    volatile uint8_t *scratch_page = (volatile uint8_t *)scratch_map_rc;
    volatile uint8_t *scratch = scratch_page + SCRATCH_OFF;
    volatile uint32_t *ptr_words = (volatile uint32_t *)ptr_page;

    __sync_synchronize();
    uint32_t initial_load_ptr = ptr_words[LOAD_PTR_OFF / 4u];
    uint32_t initial_exit_ptr = ptr_words[EXIT_PTR_OFF / 4u];
    __sync_synchronize();
    log_hex("load_ptr_pre_scratch", initial_load_ptr);
    log_hex("exit_ptr_pre_scratch", initial_exit_ptr);
    if (initial_load_ptr != STOCK_LOAD || initial_exit_ptr != STOCK_EXIT) {
        log_write("rtos_counter_status", "stock_pointer_mismatch_before_scratch");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return 0;
    }

    if (zero_scratch(scratch) < 0) {
        log_write("rtos_counter_status", "scratch_zero_verify_failed");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return 0;
    }
    volatile uint32_t *scratch_words = (volatile uint32_t *)scratch;
    scratch_words[0] = 0x32333034u;
    scratch_words[1] = 0;
    scratch_words[2] = 0;
    scratch_words[3] = 1;

    static const uint16_t trampoline_code[8] = {
        0xb40c, 0x4a03, 0x6813, 0x3301,
        0x6013, 0xbc0c, 0xf8df, 0xf004
    };
    for (uint32_t i = 0; i < 8; i++) {
        uint16_t value = trampoline_code[i];
        uint32_t load_off = LOAD_TRAMP_OFF - SCRATCH_OFF + i * 2u;
        uint32_t exit_off = EXIT_TRAMP_OFF - SCRATCH_OFF + i * 2u;
        scratch[load_off] = (uint8_t)value;
        scratch[load_off + 1u] = (uint8_t)(value >> 8);
        scratch[exit_off] = (uint8_t)value;
        scratch[exit_off + 1u] = (uint8_t)(value >> 8);
    }
    volatile uint32_t *load_lit =
        (volatile uint32_t *)(scratch + (LOAD_TRAMP_OFF - SCRATCH_OFF) + 16u);
    volatile uint32_t *exit_lit =
        (volatile uint32_t *)(scratch + (EXIT_TRAMP_OFF - SCRATCH_OFF) + 16u);
    load_lit[0] = SCRATCH_VA + 4u;
    load_lit[1] = STOCK_LOAD;
    exit_lit[0] = SCRATCH_VA + 8u;
    exit_lit[1] = STOCK_EXIT;

    if (sync_scratch_mapping(scratch) < 0) {
        log_write("rtos_counter_status", "scratch_readback_failed");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return 0;
    }

    /* Recheck the stock hooks after the trampoline bytes are visible. */
    __sync_synchronize();
    uint32_t load_ptr = ptr_words[LOAD_PTR_OFF / 4u];
    uint32_t exit_ptr = ptr_words[EXIT_PTR_OFF / 4u];
    __sync_synchronize();
    log_hex("load_ptr_before", load_ptr);
    log_hex("exit_ptr_before", exit_ptr);
    if (load_ptr != STOCK_LOAD || exit_ptr != STOCK_EXIT) {
        int ours_live = load_ptr == (LOAD_TRAMP_VA | 1u) ||
                        exit_ptr == (EXIT_TRAMP_VA | 1u);
        log_write("rtos_counter_status", ours_live ? "concurrent_own_trampoline_detected" :
                                                       "stock_pointer_mismatch_scratch_preserved");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return ours_live;
    }

    ptr_words[LOAD_PTR_OFF / 4u] = LOAD_TRAMP_VA | 1u;
    __sync_synchronize();
    ptr_words[EXIT_PTR_OFF / 4u] = EXIT_TRAMP_VA | 1u;
    __sync_synchronize();
    uint32_t now_load = ptr_words[LOAD_PTR_OFF / 4u];
    uint32_t now_exit = ptr_words[EXIT_PTR_OFF / 4u];
    if (now_load == (LOAD_TRAMP_VA | 1u) && now_exit == (EXIT_TRAMP_VA | 1u)) {
        log_write("rtos_counter_status", "installed");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return 1;
    }

    log_write("rtos_counter_status", "pointer_write_failed_rolling_back");
    log_hex("load_ptr_after_failed_install", now_load);
    log_hex("exit_ptr_after_failed_install", now_exit);
    uint32_t after_load = 0;
    uint32_t after_exit = 0;
    int restore_load = restore_one_pointer(ptr_words, LOAD_PTR_OFF / 4u,
                                           LOAD_TRAMP_VA | 1u, STOCK_LOAD, &after_load);
    int restore_exit = restore_one_pointer(ptr_words, EXIT_PTR_OFF / 4u,
                                           EXIT_TRAMP_VA | 1u, STOCK_EXIT, &after_exit);
    log_hex("load_ptr_after_rollback", after_load);
    log_hex("exit_ptr_after_rollback", after_exit);
    if (restore_load == 0 && restore_exit == 0) {
        int zero_ok = zero_scratch(scratch) == 0;
        log_write("rtos_counter_rollback", zero_ok ? "stock_and_scratch_zero" :
                                                      "stock_scratch_zero_verify_failed");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return 0;
    }

    log_write("rtos_counter_rollback", "incomplete_scratch_preserved");
    int ours_live = after_load == (LOAD_TRAMP_VA | 1u) ||
                    after_exit == (EXIT_TRAMP_VA | 1u);
    release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
    return ours_live;
}

static int vcd_on(void)
{
    int used_tmpfs = 0;
    int tmpfs_dir_created = 0;
    int tmpfs_mounted = 0;
    int stage_created = 0;
    int bind_mounted = 0;
    const char *path = RAM_PATH;

    log_write("stage_path", "not_selected");
    log_write("statvfs_free_mb", "unavailable");
    log_hex("used_tmpfs", 0);

    int src_fd = sys_open(STOCK_PATH, O_RDONLY, 0);
    if (src_fd < 0) {
        log_write("on_status", "stock_open_failed");
        log_hex("stock_open_errno", syscall_errno(src_fd));
        return -1;
    }
    uint64_t stock_size = 0;
    if (file_size64(src_fd, &stock_size) < 0) {
        log_write("on_status", "stock_fstat64_failed");
        (void)sys_close(src_fd);
        return -2;
    }
    log_hex("stock_size_lo", (uint32_t)stock_size);
    log_hex("stock_size_hi", (uint32_t)(stock_size >> 32));
    if (stock_size != STOCK_SIZE) {
        log_write("on_status", "stock_size_mismatch");
        (void)sys_close(src_fd);
        return -3;
    }

    uint8_t word_bytes[4];
    if (pread_all(src_fd, PATCH_OFFSET, word_bytes, sizeof(word_bytes)) < 0) {
        log_write("on_status", "stock_gate_read_failed");
        (void)sys_close(src_fd);
        return -4;
    }
    uint32_t stock_word = load_u32_le(word_bytes);
    log_hex("stock_gate_word", stock_word);
    if (stock_word == PATCH_WORD) {
        log_write("on_status", "already_mounted_skip_duplicate");
        log_hex("vcd_readback_word", stock_word);
        (void)sys_close(src_fd);
        return 0;
    }
    if (stock_word != STOCK_WORD) {
        log_write("on_status", "stock_gate_mismatch");
        (void)sys_close(src_fd);
        return -5;
    }

    uint64_t free_bytes = 0;
    if (statvfs_available_bytes("/tmp_bt", &free_bytes) < 0) {
        log_write("on_status", "statvfs_failed");
        (void)sys_close(src_fd);
        return -6;
    }
    if (prepare_stage(free_bytes, &used_tmpfs, &tmpfs_dir_created,
                      &tmpfs_mounted) < 0) {
        log_write("on_status", "stage_location_failed");
        (void)sys_close(src_fd);
        cleanup_stage_on_error(stage_path(used_tmpfs), 0,
                               tmpfs_mounted, tmpfs_dir_created);
        return -7;
    }
    path = stage_path(used_tmpfs);
    if (make_staged_copy(path, src_fd, &stage_created) < 0) {
        log_write("on_status", "ram_copy_or_verify_failed");
        (void)sys_close(src_fd);
        cleanup_stage_on_error(path, stage_created, tmpfs_mounted,
                               tmpfs_dir_created);
        return -8;
    }
    long close_rc = sys_close(src_fd);
    if (syscall_failed(close_rc)) {
        log_hex("stock_close_errno", syscall_errno(close_rc));
        cleanup_stage_on_error(path, stage_created, tmpfs_mounted,
                               tmpfs_dir_created);
        return -9;
    }

    long bind_rc = sc6(NR_mount, (long)path, (long)STOCK_PATH, 0,
                       MS_BIND, 0, 0);
    log_result("ms_bind_result", bind_rc);
    log_hex("ms_bind_errno", syscall_errno(bind_rc));
    if (syscall_failed(bind_rc)) {
        log_write("on_status", "ms_bind_failed");
        cleanup_stage_on_error(path, stage_created, tmpfs_mounted,
                               tmpfs_dir_created);
        return -10;
    }
    bind_mounted = 1;

    uint32_t readback = 0;
    int verify_rc = read_file_word(STOCK_PATH, &readback);
    if (verify_rc == 0) log_hex("vcd_readback_word", readback);
    else log_write("vcd_readback_word", "read_error");
    if (verify_rc < 0 || readback != PATCH_WORD) {
        log_write("on_status", "bind_readback_failed_detaching");
        long ur = sc3(NR_umount2, (long)STOCK_PATH, MNT_DETACH, 0);
        log_result("bind_verify_rollback_result", ur);
        if (syscall_failed(ur)) {
            log_hex("bind_verify_rollback_errno", syscall_errno(ur));
        } else {
            bind_mounted = 0;
        }
        if (!bind_mounted) {
            cleanup_stage_on_error(path, stage_created, tmpfs_mounted,
                                   tmpfs_dir_created);
        }
        return -11;
    }

    log_write("on_status", "bind_patch_verified");
    int counter_owned = install_counters();
    log_write("rtos_counter_install_summary", counter_owned ? "hook_active" :
                                                               "not_installed_bind_left_active");
    return 0;
}

static int restore_counters_if_live(void)
{
    int fd = sys_open("/dev/mem", O_RDWR | O_SYNC, 0);
    if (fd < 0) {
        log_write("rtos_counter_off_status", "devmem_open_failed");
        log_hex("rtos_off_devmem_errno", syscall_errno(fd));
        return -1;
    }

    long ptr_map_rc = sc6(NR_mmap2, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED,
                          fd, (long)(PTR_PAGE >> 12));
    if (syscall_failed(ptr_map_rc)) {
        log_write("rtos_counter_off_status", "pointer_page_mmap_failed");
        log_hex("rtos_off_ptr_mmap_errno", syscall_errno(ptr_map_rc));
        release_devmem_maps(fd, 0, 0, 0, 0);
        return -1;
    }
    volatile uint8_t *ptr_page = (volatile uint8_t *)ptr_map_rc;

    long scratch_map_rc = sc6(NR_mmap2, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED,
                              fd, (long)(SCRATCH_PAGE >> 12));
    if (syscall_failed(scratch_map_rc)) {
        log_write("rtos_counter_off_status", "scratch_page_mmap_failed");
        log_hex("rtos_off_scratch_mmap_errno", syscall_errno(scratch_map_rc));
        release_devmem_maps(fd, ptr_page, 1, 0, 0);
        return -1;
    }
    volatile uint8_t *scratch_page = (volatile uint8_t *)scratch_map_rc;
    volatile uint8_t *scratch = scratch_page + SCRATCH_OFF;
    volatile uint32_t *ptr_words = (volatile uint32_t *)ptr_page;

    __sync_synchronize();
    uint32_t load_ptr = ptr_words[LOAD_PTR_OFF / 4u];
    uint32_t exit_ptr = ptr_words[EXIT_PTR_OFF / 4u];
    __sync_synchronize();
    int load_live = load_ptr == (LOAD_TRAMP_VA | 1u);
    int exit_live = exit_ptr == (EXIT_TRAMP_VA | 1u);
    if (!load_live && !exit_live) {
        log_write("rtos_counter_off_status", "no_owned_counter_hooks");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return 0;
    }

    volatile uint32_t *scratch_words = (volatile uint32_t *)scratch;
    __sync_synchronize();
    log_hex("final_load_fw_cnt", scratch_words[1]);
    log_hex("final_vcd_exit_cnt", scratch_words[2]);
    __sync_synchronize();

    ptr_words[LOAD_PTR_OFF / 4u] = STOCK_LOAD;
    ptr_words[EXIT_PTR_OFF / 4u] = STOCK_EXIT;
    __sync_synchronize();
    uint32_t load_after = ptr_words[LOAD_PTR_OFF / 4u];
    uint32_t exit_after = ptr_words[EXIT_PTR_OFF / 4u];
    __sync_synchronize();
    log_hex("load_ptr_off_readback", load_after);
    log_hex("exit_ptr_off_readback", exit_after);
    if (load_after != STOCK_LOAD || exit_after != STOCK_EXIT) {
        log_write("rtos_counter_off_status", "pointer_restore_failed_scratch_kept");
        release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
        return -1;
    }

    int zero_ok = zero_scratch(scratch) == 0;
    log_write("rtos_counter_off_status", zero_ok ? "pointers_stock_scratch_zero" :
                                                   "scratch_zero_verify_failed");
    release_devmem_maps(fd, ptr_page, 1, scratch_page, 1);
    return zero_ok ? 1 : -1;
}

static void cleanup_staging_best_effort(void)
{
    long r = sc3(NR_unlink, (long)RAM_PATH, 0, 0);
    log_result("off_unlink_ram_result", r);
    if (syscall_failed(r) && syscall_errno(r) != 2u && syscall_errno(r) != 22u)
        log_hex("off_unlink_ram_errno", syscall_errno(r));

    r = sc3(NR_unlink, (long)TMPFS_PATH, 0, 0);
    log_result("off_unlink_tmpfs_result", r);
    if (syscall_failed(r) && syscall_errno(r) != 2u && syscall_errno(r) != 22u)
        log_hex("off_unlink_tmpfs_errno", syscall_errno(r));

    r = sc3(NR_umount2, (long)TMPFS_DIR_PATH, MNT_DETACH, 0);
    log_result("off_tmpfs_umount_result", r);
    if (syscall_failed(r) && syscall_errno(r) != 2u && syscall_errno(r) != 22u)
        log_hex("off_tmpfs_umount_errno", syscall_errno(r));

    r = sc3(NR_rmdir, (long)TMPFS_DIR_PATH, 0, 0);
    log_result("off_tmpfs_rmdir_result", r);
    if (syscall_failed(r) && syscall_errno(r) != 2u && syscall_errno(r) != 22u)
        log_hex("off_tmpfs_rmdir_errno", syscall_errno(r));
}

static void vcd_off(void)
{
    (void)restore_counters_if_live();

    uint32_t word = 0;
    int read_rc = read_file_word(STOCK_PATH, &word);
    if (read_rc < 0) {
        log_write("off_vcd_readback_word", "read_error");
        log_write("off_status", "firmware_word_unavailable_no_stage_cleanup");
        return;
    }
    log_hex("off_vcd_readback_word", word);

    if (word == PATCH_WORD) {
        long r = sc3(NR_umount2, (long)STOCK_PATH, MNT_DETACH, 0);
        log_result("bind_umount_result", r);
        if (syscall_failed(r)) log_hex("bind_umount_errno", syscall_errno(r));
        read_rc = read_file_word(STOCK_PATH, &word);
        if (read_rc < 0) {
            log_write("off_vcd_readback_word", "read_error_after_umount");
            log_write("off_status", "stock_gate_not_verified_no_stage_cleanup");
            return;
        }
        log_hex("off_vcd_readback_word", word);
    }

    if (word != STOCK_WORD) {
        log_write("off_status", "stock_gate_not_verified_no_stage_cleanup");
        return;
    }
    log_write("off_status", "stock_gate_verified");
    cleanup_staging_best_effort();
}

/* SMOD v2 lifecycle entry: the loader passes ON/OFF in r0 when BSS is zero. */
__attribute__((visibility("default")))
void vcd_patch_2304_life(int on)
{
    if (on) (void)vcd_on();
    else    (void)vcd_off();
}
