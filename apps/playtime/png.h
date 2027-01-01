/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A small PNG writer for the picture of a year. Screens are flat colours, so
 * it only looks for two repeats, the pixel to the left and the row above, with
 * the fixed code of deflate (RFC 1951). No library. */

struct bits { uint8_t *at; size_t n; uint32_t hold; int count; };

static void put_bits(struct bits *b, uint32_t value, int count)
{
    b->hold |= value << b->count;
    for (b->count += count; b->count >= 8; b->count -= 8, b->hold >>= 8)
        b->at[b->n++] = b->hold;
}

/* Codes go in with their first bit first. */
static void put_code(struct bits *b, uint32_t code, int count)
{
    uint32_t turned = 0;
    for (int i = 0; i < count; i++)
        turned |= (code >> i & 1) << (count - 1 - i);
    put_bits(b, turned, count);
}

static void put_symbol(struct bits *b, int symbol)
{
    if (symbol < 144)
        put_code(b, 0x30 + symbol, 8);
    else if (symbol < 256)
        put_code(b, 0x190 + symbol - 144, 9);
    else if (symbol < 280)
        put_code(b, symbol - 256, 7);
    else
        put_code(b, 0xc0 + symbol - 280, 8);
}

static void put_match(struct bits *b, int length, int distance)
{
    static const short length_base[] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
        35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258 };
    static const uint16_t distance_base[] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129,
        193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
    int i = 28, d = distance == 3 ? 2 : 29;
    while (length_base[i] > length)
        i--;
    put_symbol(b, 257 + i);
    if (i >= 8 && i < 28)
        put_bits(b, length - length_base[i], (i - 4) / 4);
    while (distance_base[d] > distance)
        d--;
    put_code(b, d, 5);
    if (d >= 4)
        put_bits(b, distance - distance_base[d], (d - 2) / 2);
}

static uint32_t crc_of(const uint8_t *p, size_t n)
{
    uint32_t c = ~0u;
    while (n--) {
        c ^= *p++;
        for (int i = 0; i < 8; i++)
            c = c >> 1 ^ (0xedb88320u & -(c & 1));
    }
    return ~c;
}

static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = v >> 24, p[1] = v >> 16, p[2] = v >> 8, p[3] = v;
}

static bool put_chunk(FILE *f, const char *type, const uint8_t *data, size_t size)
{
    uint8_t *chunk = malloc(size + 12);
    if (!chunk)
        return false;
    put_u32(chunk, size);
    memcpy(chunk + 4, type, 4);
    if (size)
        memcpy(chunk + 8, data, size);
    put_u32(chunk + 8 + size, crc_of(chunk + 4, size + 4));
    bool ok = fwrite(chunk, 1, size + 12, f) == size + 12;
    free(chunk);
    return ok;
}

/* XRGB pixels, each drawn as a square of `scale`. The file is on the card
 * whole or not at all. */
static bool write_png(const char *path, const uint32_t *pixels, int width, int height, int scale)
{
    size_t row = 1 + (size_t)width * scale * 3, size = row * height * scale;
    uint8_t *raw = malloc(size), *out = malloc(size + size / 8 + 64), head[13] = {0};
    char part[600];
    bool ok = false;
    if (!raw || !out || row > 32768)
        goto done;
    for (int y = 0; y < height; y++) {
        uint8_t *line = raw + y * scale * row, *to = line;
        *to++ = 0; /* no filter */
        for (int x = 0; x < width; x++) {
            uint32_t c = *pixels++;
            for (int i = 0; i < scale; i++) {
                *to++ = c >> 16, *to++ = c >> 8, *to++ = c;
            }
        }
        for (int i = 1; i < scale; i++)
            memcpy(line + i * row, line, row);
    }
    struct bits b = { .at = out };
    out[b.n++] = 0x78, out[b.n++] = 0x01; /* zlib */
    put_bits(&b, 1, 1);                   /* the last block */
    put_bits(&b, 1, 2);                   /* with the fixed code */
    for (size_t i = 0; i < size;) {
        int best = 0, distance = 0;
        const size_t back[] = { 3, row };
        /* A row can beat the left pixel only if the next byte also matches. */
        int limit = size - i < 258 ? (int)(size - i) : 258;
        for (int k = 0; k < 2 && best < limit; k++) {
            if (i < back[k] || raw[i + best] != raw[i + best - back[k]])
                continue;
            const uint8_t *a = raw + i, *previous = a - back[k];
            int n = 0;
            if (!memcmp(a, previous, (size_t)limit))
                n = limit;
            else  /* memcmp found a difference within limit */
                while (a[n] == previous[n])
                    n++;
            if (n > best)
                best = n, distance = back[k];
        }
        if (best >= 3) {
            put_match(&b, best, distance);
            i += best;
        } else
            put_symbol(&b, raw[i++]);
    }
    put_symbol(&b, 256);
    put_bits(&b, 0, 7);
    uint32_t low = 1, high = 0;
    /* Even 4096 bytes of 255 leave both Adler sums below 2^32. */
    for (size_t i = 0; i < size;) {
        size_t end = size - i < 4096 ? size : i + 4096;
        while (i < end) {
            low += raw[i++];
            high += low;
        }
        low %= 65521;
        high %= 65521;
    }
    put_u32(out + b.n, high << 16 | low);
    put_u32(head, width * scale);
    put_u32(head + 4, height * scale);
    head[8] = 8, head[9] = 2; /* RGB */
    snprintf(part, sizeof(part), "%s.new", path);
    FILE *f = fopen(part, "w");
    if (!f)
        goto done;
    ok = fwrite("\x89PNG\r\n\x1a\n", 1, 8, f) == 8 && put_chunk(f, "IHDR", head, 13) &&
         put_chunk(f, "IDAT", out, b.n + 4) && put_chunk(f, "IEND", NULL, 0) && !fflush(f) &&
         !fsync(fileno(f));
    ok = !fclose(f) && ok && !rename(part, path);
    if (!ok)
        unlink(part);
done:
    free(raw);
    free(out);
    return ok;
}
