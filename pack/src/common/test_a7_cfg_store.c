#include "a7_cfg_store.h"

typedef struct test_file {
    int used;
    char path[A7_CFG_PATH_MAX];
    uint8_t data[A7_CFG_MAX_FILE];
    uint32_t size;
} test_file_t;

typedef struct test_fs {
    int sd_present;
    int tmp_present;
    int tear_next_write;
    uint32_t write_count;
    uint32_t rename_count;
    uint32_t remove_count;
    test_file_t files[4];
} test_fs_t;

static test_fs_t fs;
static const uint8_t defaults[4] = {0x10u, 0x20u, 0x30u, 0x40u};

static int str_equal(const char *a, const char *b)
{
    uint32_t i = 0;
    while (a[i] != '\0' && b[i] != '\0') {
        if (a[i] != b[i]) return 0;
        i++;
    }
    return a[i] == b[i];
}

static void str_copy(char *dst, const char *src)
{
    uint32_t i = 0;
    do { dst[i] = src[i]; } while (src[i++] != '\0');
}

static test_file_t *find_file(const char *path, int create)
{
    test_file_t *free_slot = (test_file_t *)0;
    for (uint32_t i = 0; i < 4u; i++) {
        if (fs.files[i].used && str_equal(fs.files[i].path, path)) return &fs.files[i];
        if (!fs.files[i].used && free_slot == (test_file_t *)0) free_slot = &fs.files[i];
    }
    if (!create || free_slot == (test_file_t *)0) return (test_file_t *)0;
    free_slot->used = 1;
    str_copy(free_slot->path, path);
    free_slot->size = 0u;
    return free_slot;
}

static int mock_directory_exists(void *ctx, const char *path)
{
    test_fs_t *f = (test_fs_t *)ctx;
    if (str_equal(path, A7_CFG_SD_DIR)) return f->sd_present;
    if (str_equal(path, A7_CFG_TMP_DIR)) return f->tmp_present;
    return 0;
}

static int mock_read_file(void *ctx, const char *path, uint8_t *out,
                          uint32_t capacity, uint32_t *out_size)
{
    (void)ctx;
    test_file_t *f = find_file(path, 0);
    if (!f || f->size > capacity) return -1;
    for (uint32_t i = 0; i < f->size; i++) out[i] = f->data[i];
    *out_size = f->size;
    return 0;
}

static int mock_write_file_sync(void *ctx, const char *path, const uint8_t *data,
                                uint32_t size)
{
    (void)ctx;
    test_file_t *f = find_file(path, 1);
    if (!f || size > A7_CFG_MAX_FILE) return -1;
    fs.write_count++;
    uint32_t bytes = size;
    if (fs.tear_next_write) {
        fs.tear_next_write = 0;
        bytes = size / 2u;
    }
    for (uint32_t i = 0; i < bytes; i++) f->data[i] = data[i];
    f->size = bytes;
    return bytes == size ? 0 : -1;
}

static int mock_rename_file(void *ctx, const char *old_path, const char *new_path)
{
    (void)ctx;
    test_file_t *src = find_file(old_path, 0);
    test_file_t *dst = find_file(new_path, 1);
    if (!src || !dst) return -1;
    for (uint32_t i = 0; i < src->size; i++) dst->data[i] = src->data[i];
    dst->size = src->size;
    fs.files[(uint32_t)(src - fs.files)].used = 0;
    fs.rename_count++;
    return 0;
}

static int mock_remove_file(void *ctx, const char *path)
{
    (void)ctx;
    test_file_t *f = find_file(path, 0);
    if (f) {
        f->used = 0;
        f->size = 0u;
    }
    fs.remove_count++;
    return 0;
}

static const a7_cfg_io_t io = {
    &fs, mock_directory_exists, mock_read_file,
    mock_write_file_sync, mock_rename_file, mock_remove_file
};

static void reset_fs(void)
{
    uint8_t *p = (uint8_t *)&fs;
    for (uint32_t i = 0; i < sizeof(fs); i++) p[i] = 0u;
}

static int bytes_equal(const uint8_t *a, const uint8_t *b, uint32_t size)
{
    for (uint32_t i = 0; i < size; i++) if (a[i] != b[i]) return 0;
    return 1;
}

static int test_missing_sd_fallback(void)
{
    reset_fs();
    fs.tmp_present = 1;
    uint8_t loaded[4] = {0u, 0u, 0u, 0u};
    int rc = a7_cfg_store_load(&io, "ui.bin", 1u, defaults, sizeof(defaults), loaded);
    if (rc != A7_CFG_DEFAULT_MISSING || !bytes_equal(loaded, defaults, sizeof(defaults))) return 1;
    const uint8_t value[4] = {1u, 3u, 5u, 7u};
    if (a7_cfg_store_save(&io, "ui.bin", 1u, value, sizeof(value)) != A7_CFG_OK) return 2;
    if (!find_file("/tmp_bt/cfg/ui.bin", 0) || find_file("/mnt/sd/MLV2/cfg/ui.bin", 0)) return 3;
    loaded[0] = 0u;
    if (a7_cfg_store_load(&io, "ui.bin", 1u, defaults, sizeof(defaults), loaded) != A7_CFG_OK) return 4;
    if (!bytes_equal(loaded, value, sizeof(value))) return 5;
    return 0;
}

static int test_atomic_and_torn_write(void)
{
    reset_fs();
    fs.sd_present = 1;
    const uint8_t old_value[4] = {2u, 4u, 6u, 8u};
    const uint8_t new_value[4] = {9u, 7u, 5u, 3u};
    if (a7_cfg_store_save(&io, "ui.bin", 2u, old_value, sizeof(old_value)) != A7_CFG_OK) return 10;
    if (fs.rename_count != 1u || find_file("/mnt/sd/MLV2/cfg/ui.bin.tmp", 0)) return 11;
    fs.tear_next_write = 1;
    if (a7_cfg_store_save(&io, "ui.bin", 2u, new_value, sizeof(new_value)) != A7_CFG_ERR_IO) return 12;
    if (find_file("/mnt/sd/MLV2/cfg/ui.bin.tmp", 0) || fs.rename_count != 1u) return 13;
    uint8_t loaded[4] = {0u, 0u, 0u, 0u};
    if (a7_cfg_store_load(&io, "ui.bin", 2u, defaults, sizeof(defaults), loaded) != A7_CFG_OK) return 14;
    if (!bytes_equal(loaded, old_value, sizeof(old_value))) return 15;
    return 0;
}

static int test_bad_checksum_defaults(void)
{
    reset_fs();
    fs.sd_present = 1;
    const uint8_t value[4] = {2u, 4u, 6u, 8u};
    if (a7_cfg_store_save(&io, "ui.bin", 3u, value, sizeof(value)) != A7_CFG_OK) return 20;
    test_file_t *f = find_file("/mnt/sd/MLV2/cfg/ui.bin", 0);
    if (!f) return 21;
    f->data[A7_CFG_HEADER_SIZE + 1u] ^= 0x80u;
    uint8_t loaded[4] = {0u, 0u, 0u, 0u};
    int rc = a7_cfg_store_load(&io, "ui.bin", 3u, defaults, sizeof(defaults), loaded);
    if (rc != A7_CFG_DEFAULT_CORRUPT || !bytes_equal(loaded, defaults, sizeof(defaults))) return 22;
    return 0;
}

static int test_version_mismatch_defaults(void)
{
    reset_fs();
    fs.sd_present = 1;
    const uint8_t value[4] = {8u, 6u, 4u, 2u};
    if (a7_cfg_store_save(&io, "ui.bin", 1u, value, sizeof(value)) != A7_CFG_OK) return 30;
    uint8_t loaded[4] = {0u, 0u, 0u, 0u};
    int rc = a7_cfg_store_load(&io, "ui.bin", 2u, defaults, sizeof(defaults), loaded);
    if (rc != A7_CFG_DEFAULT_VERSION || !bytes_equal(loaded, defaults, sizeof(defaults))) return 31;
    return 0;
}

int main(void)
{
    int rc = test_missing_sd_fallback();
    if (rc) return rc;
    rc = test_atomic_and_torn_write();
    if (rc) return rc;
    rc = test_bad_checksum_defaults();
    if (rc) return rc;
    rc = test_version_mismatch_defaults();
    return rc;
}
