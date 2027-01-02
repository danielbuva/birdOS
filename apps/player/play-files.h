// SPDX-License-Identifier: GPL-3.0-or-later
/* Files of the small player: whole reads, RetroArch's packed form of a state
 * ("#RZIPv", pieces of zlib) both ways, and a game inside a .zip. The names
 * rzipstream_* and intfstream_* are what the shared save code calls. */
#ifndef PLAY_FILES_H
#define PLAY_FILES_H
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
#include <zlib.h>
#ifdef BIRD_LIBDEFLATE
#include <libdeflate.h>
#endif

#define PLAY_FILE_MOST (512LL << 20)
enum { RZIP_HEAD = 20, RZIP_PIECE = 131072, RZIP_PIECE_MOST = 64 << 20 };
static const uint8_t rzip_tag[8] = {'#', 'R', 'Z', 'I', 'P', 'v', 1, '#'};

static uint32_t get32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint64_t get64(const uint8_t *p) { return get32(p) | (uint64_t)get32(p + 4) << 32; }
static void put32(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; i++) p[i] = (uint8_t)(v >> 8 * i); }

static bool read_exactly(int fd, void *data, size_t size)
{
    uint8_t *p = data;
    while (size) {
        ssize_t n = read(fd, p, size);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        p += n;
        size -= n;
    }
    return true;
}

/* A whole regular file and a zero after it, or NULL. */
static uint8_t *read_open_file(int fd, int64_t *size)
{
    struct stat st;
    uint8_t *data = NULL;
    if (fd < 0)
        return NULL;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size >= 0 && st.st_size <= PLAY_FILE_MOST &&
        (data = malloc((size_t)st.st_size + 1)) && !read_exactly(fd, data, (size_t)st.st_size)) {
        free(data);
        data = NULL;
    }
    close(fd);
    if (data) {
        data[st.st_size] = 0;
        *size = st.st_size;
    }
    return data;
}

static uint8_t *read_file(const char *path, int64_t *size)
{
    return read_open_file(open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK), size);
}

/* The same bytes when it isn't packed. Anything torn is NULL. */
static uint8_t *unpack(uint8_t *data, int64_t *size)
{
    uint8_t *out = NULL, *p = data + RZIP_HEAD, *end = data + *size;
    if (!data || *size < RZIP_HEAD || memcmp(data, rzip_tag, sizeof(rzip_tag)))
        return data;
    uint32_t piece = get32(data + 8);
    uint64_t total = get64(data + 12), done = 0;
    if (!piece || piece > RZIP_PIECE_MOST || !total || total > (uint64_t)PLAY_FILE_MOST || !(out = malloc(total + 1)))
        goto bad;
    while (done < total) {
        uint32_t packed;
        uLongf room = total - done < piece ? total - done : piece;
        const uLongf want = room;
        if (end - p < 4 || (packed = get32(p)) > (size_t)(end - p - 4) ||
            uncompress(out + done, &room, p + 4, packed) != Z_OK || room != want)
            goto bad;
        p += 4 + packed;
        done += room;
    }
    out[total] = 0;
    free(data);
    *size = (int64_t)total;
    return out;
bad:
    free(out);
    free(data);
    return NULL;
}

static bool rzipstream_read_file(const char *path, void **data, int64_t *size)
{
    *data = NULL;
    uint8_t *raw = read_file(path, size);
    return raw && (*data = unpack(raw, size));
}

static bool filestream_read_file(const char *path, void **data, int64_t *size)
{
    return (*data = read_file(path, size)) != NULL;
}

/* A state opened now and read later, perhaps after its name is gone. */
typedef struct intfstream_internal { int fd; } intfstream_t;
static intfstream_t *intfstream_open_rzip_file(const char *path, unsigned mode)
{
    (void)mode;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    intfstream_t *stream = fd < 0 ? NULL : malloc(sizeof(*stream));
    if (stream)
        stream->fd = fd;
    else if (fd >= 0)
        close(fd);
    return stream;
}

static uint8_t *intfstream_take(intfstream_t *stream, int64_t *size)
{
    uint8_t *raw = read_open_file(stream->fd, size);
    free(stream);
    return raw ? unpack(raw, size) : NULL;
}

/* Writes one, level 1 as RetroArch does (bird-compress.patch). */
typedef struct rzipstream { int fd; bool bad; uint64_t total; size_t held; uint8_t in[RZIP_PIECE], out[]; } rzipstream_t;

static bool rzip_put(rzipstream_t *z, const void *data, size_t size)
{
    const uint8_t *p = data;
    while (size && !z->bad) {
        ssize_t n = write(z->fd, p, size);
        if (n < 0 && errno == EINTR)
            continue;
        z->bad = n <= 0;
        p += n;
        size -= n > 0 ? n : 0;
    }
    return !z->bad;
}

static rzipstream_t *rzipstream_open(const char *path, unsigned mode)
{
    uint8_t head[RZIP_HEAD] = {0};
    (void)mode;
    rzipstream_t *z = calloc(1, sizeof(*z) + 4 + compressBound(RZIP_PIECE));
    if (!z || (z->fd = open(path, O_WRONLY | O_CLOEXEC)) < 0) {
        free(z);
        return NULL;
    }
    rzip_put(z, head, sizeof(head));
    return z;
}

static void rzip_piece(rzipstream_t *z)
{
    uLongf packed = compressBound(RZIP_PIECE);
    if (compress2(z->out + 4, &packed, z->in, z->held, 1) != Z_OK)
        z->bad = true;
    put32(z->out, (uint32_t)packed);
    rzip_put(z, z->out, 4 + packed);
    z->total += z->held;
    z->held = 0;
}

static int64_t rzipstream_write(rzipstream_t *z, const void *data, int64_t size)
{
    const uint8_t *p = data;
    for (int64_t left = size; left > 0;) {
        size_t n = (size_t)left < RZIP_PIECE - z->held ? (size_t)left : RZIP_PIECE - z->held;
        memcpy(z->in + z->held, p, n);
        z->held += n;
        p += n;
        left -= n;
        if (z->held == RZIP_PIECE)
            rzip_piece(z);
    }
    return z->bad ? -1 : size;
}

static int rzipstream_close(rzipstream_t *z)
{
    uint8_t head[RZIP_HEAD];
    if (z->held)
        rzip_piece(z);
    memcpy(head, rzip_tag, sizeof(rzip_tag));
    put32(head + 8, RZIP_PIECE);
    put32(head + 12, (uint32_t)z->total);
    put32(head + 16, (uint32_t)(z->total >> 32));
    bool ok = !z->bad && pwrite(z->fd, head, sizeof(head), 0) == (ssize_t)sizeof(head);
    ok &= !close(z->fd);
    free(z);
    return ok ? 0 : -1;
}

/* Is this file's ending in "gb|gbc|dmg"? */
static bool one_of(const char *ending, const char *list)
{
    size_t n = strlen(ending);
    for (const char *p = list; n && p && *p;) {
        size_t m = strcspn(p, "|");
        if (m == n && !strncasecmp(p, ending, n))
            return true;
        p += m + (p[m] == '|');
    }
    return false;
}

static const char *ending_of(const char *path)
{
    const char *slash = strrchr(path, '/'), *dot = strrchr(slash ? slash : path, '.');
    return dot ? dot + 1 : "";
}

/* Stored and deflated entries both have a CRC. A deflated one is a raw
 * stream, with no zlib header. The result must fill the given size exactly. */
static bool zip_contents(unsigned method, const uint8_t *in, uint32_t packed, uint8_t *out, uint32_t whole, uint32_t crc)
{
    if (method) {
#ifdef BIRD_LIBDEFLATE
        struct libdeflate_decompressor *d = libdeflate_alloc_decompressor();
        bool ok = d && libdeflate_deflate_decompress(d, in, packed, out, whole, NULL) == LIBDEFLATE_SUCCESS;
        libdeflate_free_decompressor(d);
#else
        z_stream z = { .next_in = (Bytef *)in, .avail_in = packed, .next_out = out, .avail_out = whole };
        if (inflateInit2(&z, -MAX_WBITS) != Z_OK)
            return false;
        bool ok = inflate(&z, Z_FINISH) == Z_STREAM_END && z.total_out == whole;
        inflateEnd(&z);
#endif
        if (!ok)
            return false;
    } else
        memcpy(out, in, whole);
#ifdef BIRD_LIBDEFLATE
    return libdeflate_crc32(0, out, whole) == crc;
#else
    return crc32_z(0, out, whole) == crc;
#endif
}

/* The only file in a .zip that this core plays. More than one, or anything rare
 * (encrypted, over 4 GB, another method): NULL, and RetroArch gets the game. */
static uint8_t *unzip_game(const uint8_t *zip, int64_t size, const char *endings, char *name, size_t room, size_t *length)
{
    const uint8_t *entry = NULL, *p;
    int64_t at = size - 22, low = at > 65535 ? at - 65535 : 0;
    while (at >= low && memcmp(zip + at, "PK\5\6", 4))
        at--;
    if (at < low)
        return NULL;
    unsigned count = zip[at + 10] | zip[at + 11] << 8;
    uint32_t start = get32(zip + at + 16);
    if (start > at)
        return NULL;
    for (p = zip + start; count--;) {
        if (zip + at - p < 46 || memcmp(p, "PK\1\2", 4))
            return NULL;
        unsigned n = p[28] | p[29] << 8, more = (p[30] | p[31] << 8) + (p[32] | p[33] << 8);
        if ((size_t)(zip + at - p) < 46 + (size_t)n + more || n >= room)
            return NULL;
        memcpy(name, p + 46, n);
        name[n] = 0;
        if (n && name[n - 1] != '/' && one_of(ending_of(name), endings)) {
            if (entry)
                return NULL;
            entry = p;
        }
        p += 46 + n + more;
    }
    if (!entry)
        return NULL;
    unsigned n = entry[28] | entry[29] << 8, method = entry[10] | entry[11] << 8;
    uint32_t crc = get32(entry + 16), packed = get32(entry + 20), whole = get32(entry + 24), local = get32(entry + 42);
    memcpy(name, entry + 46, n);
    name[n] = 0;
    if ((entry[8] & 1) || (method && method != Z_DEFLATED) || !whole || whole > PLAY_FILE_MOST ||
        (int64_t)local + 30 > size || memcmp(zip + local, "PK\3\4", 4))
        return NULL;
    int64_t body = (int64_t)local + 30 + (zip[local + 26] | zip[local + 27] << 8) + (zip[local + 28] | zip[local + 29] << 8);
    uint8_t *out = body + packed <= size && (method || packed == whole) ? malloc(whole + 1) : NULL;
    if (!out)
        return NULL;
    if (!zip_contents(method, zip + body, packed, out, whole, crc)) {
        free(out);
        return NULL;
    }
    *length = whole;
    return out;
}
#endif
