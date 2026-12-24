#ifndef A7_CFG_STORE_H
#define A7_CFG_STORE_H

/*
 * Small freestanding, SD-first config store for A7 III FW 4.04 mods.
 *
 * The library only addresses /mnt/sd/MLV2/cfg and, when that directory is
 * absent, /tmp_bt/cfg. It has no API for Backup.bin, Sony /setting, or flash.
 * The caller supplies filesystem operations so host/Unicorn tests can exercise
 * the exact serialization and failure paths without a camera or filesystem.
 *
 * The write_file_sync callback must create/truncate the named temp file, write
 * every byte, fsync it, close it, and return 0 only when the complete temp file
 * is durable. rename_file must perform a same-directory atomic rename. A caller
 * must serialize saves for a given filename.
 */

#include <stdint.h>

#define A7_CFG_MAGIC         0x31474643u /* little-endian bytes: "CFG1" */
#define A7_CFG_HEADER_SIZE   12u
#define A7_CFG_MAX_PAYLOAD   256u
#define A7_CFG_MAX_FILE      (A7_CFG_HEADER_SIZE + A7_CFG_MAX_PAYLOAD)
#define A7_CFG_PATH_MAX      128u
#define A7_CFG_NAME_MAX      48u
#define A7_CFG_SD_DIR        "/mnt/sd/MLV2/cfg"
#define A7_CFG_TMP_DIR       "/tmp_bt/cfg"

enum a7_cfg_result {
    A7_CFG_OK = 0,
    A7_CFG_DEFAULT_MISSING = 1,
    A7_CFG_DEFAULT_CORRUPT = 2,
    A7_CFG_DEFAULT_VERSION = 3,
    A7_CFG_ERR_ARGUMENT = -1,
    A7_CFG_ERR_IO = -2,
    A7_CFG_ERR_LIMIT = -3,
};

typedef struct a7_cfg_io {
    void *ctx;
    int (*directory_exists)(void *ctx, const char *path);
    int (*read_file)(void *ctx, const char *path, uint8_t *out,
                     uint32_t capacity, uint32_t *out_size);
    int (*write_file_sync)(void *ctx, const char *path, const uint8_t *data,
                           uint32_t size);
    int (*rename_file)(void *ctx, const char *old_path, const char *new_path);
    int (*remove_file)(void *ctx, const char *path);
} a7_cfg_io_t;

static inline uint32_t a7_cfg_get_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static inline uint16_t a7_cfg_get_u16(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static inline void a7_cfg_put_u32(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

static inline void a7_cfg_put_u16(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static inline uint32_t a7_cfg_fnv1a(const uint8_t *data, uint32_t size,
                                    uint32_t hash)
{
    for (uint32_t i = 0; i < size; i++) {
        hash ^= data[i];
        hash *= 16777619u;
    }
    return hash;
}

static inline uint32_t a7_cfg_checksum(const uint8_t *file, uint32_t payload_size)
{
    uint32_t hash = 2166136261u;
    hash = a7_cfg_fnv1a(file + 4u, 4u, hash); /* schema and payload length */
    return a7_cfg_fnv1a(file + A7_CFG_HEADER_SIZE, payload_size, hash);
}

static inline uint32_t a7_cfg_copy(uint8_t *dst, const uint8_t *src, uint32_t size)
{
    if (dst == (uint8_t *)0) return 0u;
    for (uint32_t i = 0; i < size; i++) dst[i] = src ? src[i] : 0u;
    return size;
}

static inline int a7_cfg_valid_name(const char *name)
{
    if (name == (const char *)0 || name[0] == '\0' || name[0] == '.') return 0;
    uint32_t n = 0;
    while (name[n] != '\0') {
        char c = name[n];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.')) return 0;
        if (++n > A7_CFG_NAME_MAX) return 0;
    }
    return n != 0u;
}

static inline int a7_cfg_make_path(char *out, uint32_t capacity,
                                   const char *directory, const char *name,
                                   const char *suffix)
{
    uint32_t at = 0;
    if (out == (char *)0 || directory == (const char *)0 ||
        !a7_cfg_valid_name(name) || suffix == (const char *)0) return 0;
    for (uint32_t i = 0; directory[i] != '\0'; i++) {
        if (at + 1u >= capacity) return 0;
        out[at++] = directory[i];
    }
    if (at + 1u >= capacity) return 0;
    out[at++] = '/';
    for (uint32_t i = 0; name[i] != '\0'; i++) {
        if (at + 1u >= capacity) return 0;
        out[at++] = name[i];
    }
    for (uint32_t i = 0; suffix[i] != '\0'; i++) {
        if (at + 1u >= capacity) return 0;
        out[at++] = suffix[i];
    }
    out[at] = '\0';
    return 1;
}

static inline const char *a7_cfg_directory(const a7_cfg_io_t *io)
{
    if (io->directory_exists(io->ctx, A7_CFG_SD_DIR)) return A7_CFG_SD_DIR;
    return A7_CFG_TMP_DIR;
}

/*
 * Copies defaults to out_payload before any IO. A missing SD directory selects
 * /tmp_bt/cfg; a missing/corrupt file then returns an explicit defaults status.
 */
static inline int a7_cfg_store_load(const a7_cfg_io_t *io, const char *name,
                                    uint16_t schema_version,
                                    const uint8_t *defaults, uint16_t payload_size,
                                    uint8_t *out_payload)
{
    uint8_t file[A7_CFG_MAX_FILE];
    char path[A7_CFG_PATH_MAX];
    uint32_t file_size = 0u;
    if (payload_size > A7_CFG_MAX_PAYLOAD) return A7_CFG_ERR_LIMIT;
    a7_cfg_copy(out_payload, defaults, payload_size);
    if (io == (const a7_cfg_io_t *)0 || io->directory_exists == 0 ||
        io->read_file == 0 || out_payload == (uint8_t *)0 || !a7_cfg_valid_name(name))
        return A7_CFG_ERR_ARGUMENT;
    if (!a7_cfg_make_path(path, sizeof(path), a7_cfg_directory(io), name, ""))
        return A7_CFG_ERR_ARGUMENT;
    if (io->read_file(io->ctx, path, file, sizeof(file), &file_size) != 0)
        return A7_CFG_DEFAULT_MISSING;
    if (file_size < A7_CFG_HEADER_SIZE || file_size > sizeof(file) ||
        a7_cfg_get_u32(file) != A7_CFG_MAGIC ||
        a7_cfg_get_u16(file + 6u) != payload_size ||
        file_size != A7_CFG_HEADER_SIZE + (uint32_t)payload_size)
        return A7_CFG_DEFAULT_CORRUPT;
    if (a7_cfg_get_u16(file + 4u) != schema_version)
        return A7_CFG_DEFAULT_VERSION;
    if (a7_cfg_get_u32(file + 8u) != a7_cfg_checksum(file, payload_size))
        return A7_CFG_DEFAULT_CORRUPT;
    a7_cfg_copy(out_payload, file + A7_CFG_HEADER_SIZE, payload_size);
    return A7_CFG_OK;
}

/* Temp and destination are in the same directory; only rename publishes a save. */
static inline int a7_cfg_store_save(const a7_cfg_io_t *io, const char *name,
                                    uint16_t schema_version,
                                    const uint8_t *payload, uint16_t payload_size)
{
    uint8_t file[A7_CFG_MAX_FILE];
    char path[A7_CFG_PATH_MAX];
    char temp_path[A7_CFG_PATH_MAX];
    if (payload_size > A7_CFG_MAX_PAYLOAD) return A7_CFG_ERR_LIMIT;
    if (io == (const a7_cfg_io_t *)0 || io->directory_exists == 0 ||
        io->write_file_sync == 0 || io->rename_file == 0 || io->remove_file == 0 ||
        (payload == (const uint8_t *)0 && payload_size != 0u) || !a7_cfg_valid_name(name))
        return A7_CFG_ERR_ARGUMENT;
    const char *directory = a7_cfg_directory(io);
    if (!io->directory_exists(io->ctx, directory)) return A7_CFG_ERR_IO;
    if (!a7_cfg_make_path(path, sizeof(path), directory, name, "") ||
        !a7_cfg_make_path(temp_path, sizeof(temp_path), directory, name, ".tmp"))
        return A7_CFG_ERR_ARGUMENT;
    a7_cfg_put_u32(file, A7_CFG_MAGIC);
    a7_cfg_put_u16(file + 4u, schema_version);
    a7_cfg_put_u16(file + 6u, payload_size);
    a7_cfg_put_u32(file + 8u, 0u);
    for (uint32_t i = 0; i < payload_size; i++) file[A7_CFG_HEADER_SIZE + i] = payload[i];
    a7_cfg_put_u32(file + 8u, a7_cfg_checksum(file, payload_size));
    uint32_t file_size = A7_CFG_HEADER_SIZE + (uint32_t)payload_size;
    if (io->write_file_sync(io->ctx, temp_path, file, file_size) != 0) {
        (void)io->remove_file(io->ctx, temp_path);
        return A7_CFG_ERR_IO;
    }
    if (io->rename_file(io->ctx, temp_path, path) != 0) {
        (void)io->remove_file(io->ctx, temp_path);
        return A7_CFG_ERR_IO;
    }
    return A7_CFG_OK;
}

#endif
