/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A downloaded PNG or JPEG to the two stored sizes, one row at a time: a 2000x3000
 * scan never lies in memory as pixels. */
#ifndef BIRD_PICTURE_H
#define BIRD_PICTURE_H
#include <png.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <jpeglib.h>
#include <stdlib.h>
#include <string.h>
#include "bird-art.h"

struct picture {
    unsigned width, height;
    uint8_t *blocks;            /* large, then small */
    size_t size;
};

/* ---- 4x4 pixels to 8 bytes ---- */

static inline unsigned pack565(const float *c)
{
    int r = (int)(c[0] * 31 / 255 + .5f), g = (int)(c[1] * 63 / 255 + .5f), b = (int)(c[2] * 31 / 255 + .5f);
#define LIMIT(v, m) ((v) < 0 ? 0 : (v) > (m) ? (m) : (v))
    return (unsigned)(LIMIT(r, 31) << 11 | LIMIT(g, 63) << 5 | LIMIT(b, 31));
#undef LIMIT
}

static inline int block_fit(const uint8_t (*p)[3], unsigned c0, unsigned c1, uint8_t *index)
{
    int color[4][3], total = 0;
    const unsigned c[2] = { c0, c1 };
    for (int i = 0; i < 2; i++) {
        color[i][0] = (int)((c[i] >> 11) * 527 + 23 >> 6);
        color[i][1] = (int)((c[i] >> 5 & 63) * 259 + 33 >> 6);
        color[i][2] = (int)((c[i] & 31) * 527 + 23 >> 6);
    }
    for (int k = 0; k < 3; k++) {
        color[2][k] = (2 * color[0][k] + color[1][k]) / 3;
        color[3][k] = (color[0][k] + 2 * color[1][k]) / 3;
    }
    for (int i = 0; i < 16; i++) {
        int best = 1 << 30;
        for (int j = 0; j < 4; j++) {
            int r = p[i][0] - color[j][0], g = p[i][1] - color[j][1], b = p[i][2] - color[j][2];
            int far = 3 * r * r + 6 * g * g + b * b;
            if (far < best)
                best = far, index[i] = (uint8_t)j;
        }
        total += best;
    }
    return total;
}

static inline void block_encode(const uint8_t (*p)[3], uint8_t *out)
{
    float mean[3] = { 0 }, axis[3] = { 1, 1, 1 }, cov[6] = { 0 }, low = 1e9f, high = -1e9f;
    uint8_t index[16], other[16];
    unsigned c0, c1, d0, d1;
    int error;
    for (int i = 0; i < 16; i++)
        for (int k = 0; k < 3; k++)
            mean[k] += p[i][k] / 16.f;
    for (int i = 0; i < 16; i++) {
        float r = p[i][0] - mean[0], g = p[i][1] - mean[1], b = p[i][2] - mean[2];
        cov[0] += r * r, cov[1] += r * g, cov[2] += r * b, cov[3] += g * g, cov[4] += g * b, cov[5] += b * b;
    }
    for (int turn = 0; turn < 4; turn++) {
        float r = axis[0] * cov[0] + axis[1] * cov[1] + axis[2] * cov[2];
        float g = axis[0] * cov[1] + axis[1] * cov[3] + axis[2] * cov[4];
        float b = axis[0] * cov[2] + axis[1] * cov[4] + axis[2] * cov[5];
        float most = r * r > g * g ? r * r : g * g;
        if (b * b > most)
            most = b * b;
        if (most < 1e-6f)
            break;
        most = 1.f / __builtin_sqrtf(most);
        axis[0] = r * most, axis[1] = g * most, axis[2] = b * most;
    }
    float length = axis[0] * axis[0] + axis[1] * axis[1] + axis[2] * axis[2];
    for (int i = 0; i < 16; i++) {
        float at = ((p[i][0] - mean[0]) * axis[0] + (p[i][1] - mean[1]) * axis[1] + (p[i][2] - mean[2]) * axis[2]) / length;
        low = at < low ? at : low;
        high = at > high ? at : high;
    }
    float a[3], b[3], inset = (high - low) / 32;
    for (int k = 0; k < 3; k++) {
        a[k] = mean[k] + axis[k] * (high - inset);
        b[k] = mean[k] + axis[k] * (low + inset);
    }
    c0 = pack565(a), c1 = pack565(b);
    error = block_fit(p, c0, c1, index);
    /* The ends that suit this choice of steps best, by least squares. */
    for (int turn = 0; turn < 2 && error; turn++) {
        static const float share[4] = { 1, 0, 2 / 3.f, 1 / 3.f };
        float aa = 0, ab = 0, bb = 0, ax[3] = { 0 }, bx[3] = { 0 }, det;
        for (int i = 0; i < 16; i++) {
            float s = share[index[i]], t = 1 - s;
            aa += s * s, ab += s * t, bb += t * t;
            for (int k = 0; k < 3; k++)
                ax[k] += s * p[i][k], bx[k] += t * p[i][k];
        }
        det = aa * bb - ab * ab;
        if (det < 1e-3f)
            break;
        for (int k = 0; k < 3; k++) {
            a[k] = (ax[k] * bb - bx[k] * ab) / det;
            b[k] = (bx[k] * aa - ax[k] * ab) / det;
        }
        d0 = pack565(a), d1 = pack565(b);
        int now = block_fit(p, d0, d1, other);
        if (now >= error)
            break;
        error = now, c0 = d0, c1 = d1;
        memcpy(index, other, 16);
    }
    /* Four colors need the larger end first. Equal ends have one color. */
    if (c0 < c1) {
        unsigned swap = c0;
        c0 = c1, c1 = swap;
        for (int i = 0; i < 16; i++)
            index[i] ^= 1;
    } else if (c0 == c1)
        memset(index, 0, 16);
    out[0] = (uint8_t)c0, out[1] = (uint8_t)(c0 >> 8), out[2] = (uint8_t)c1, out[3] = (uint8_t)(c1 >> 8);
    for (int row = 0; row < 4; row++)
        out[4 + row] = (uint8_t)(index[row * 4] | index[row * 4 + 1] << 2 | index[row * 4 + 2] << 4 | index[row * 4 + 3] << 6);
}

static inline void blocks_encode(uint8_t *out, const uint8_t *rgb, unsigned width, unsigned height)
{
    for (unsigned y = 0; y < height; y += 4)
        for (unsigned x = 0; x < width; x += 4, out += 8) {
            uint8_t p[16][3];
            for (unsigned i = 0; i < 16; i++) {     /* the last pixel fills an edge */
                unsigned px = x + i % 4 < width ? x + i % 4 : width - 1;
                unsigned py = y + i / 4 < height ? y + i / 4 : height - 1;
                memcpy(p[i], rgb + (py * width + px) * 3, 3);
            }
            block_encode((const uint8_t (*)[3])p, out);
        }
}

/* ---- smaller, by area, a row at a time ---- */

struct shrink {
    unsigned from_w, from_h, w, h, y;   /* y: rows taken in */
    uint32_t *sum;                      /* the row being made, 16.16 of a source row */
    uint8_t *out;
    uint32_t *line;
};

static inline void shrink_row(struct shrink *s, const uint8_t *rgb)
{
    /* across: pixel x covers [x, x+1) * w / from_w of the result */
    memset(s->line, 0, s->w * 3 * sizeof(*s->line));
    for (unsigned x = 0; x < s->from_w; x++) {
        unsigned left = x * s->w, to = left / s->from_w, room = (to + 1) * s->from_w - left;
        unsigned first = room < s->w ? room : s->w;
        for (int k = 0; k < 3; k++) {
            s->line[to * 3 + k] += rgb[x * 3 + k] * first;
            if (first < s->w)
                s->line[(to + 1) * 3 + k] += rgb[x * 3 + k] * (s->w - first);
        }
    }
    /* down, the same way */
    unsigned top = s->y * s->h, to = top / s->from_h, room = (to + 1) * s->from_h - top;
    unsigned first = room < s->h ? room : s->h;
    for (unsigned i = 0; i < s->w * 3; i++)
        s->sum[i] += (uint32_t)((uint64_t)s->line[i] * first * 256 / ((uint64_t)s->from_w * s->from_h));
    if (first == room) {
        for (unsigned i = 0; i < s->w * 3; i++) {
            uint32_t v = (s->sum[i] + 128) >> 8;
            s->out[to * s->w * 3 + i] = (uint8_t)(v > 255 ? 255 : v);
            s->sum[i] = first < s->h
                ? (uint32_t)((uint64_t)s->line[i] * (s->h - first) * 256 / ((uint64_t)s->from_w * s->from_h)) : 0;
        }
    }
    s->y++;
}

/* ---- PNG ---- */

struct png_from { const uint8_t *data; size_t size, at; };

static void png_take(png_structp png, png_bytep to, size_t size)
{
    struct png_from *f = png_get_io_ptr(png);
    if (size > f->size - f->at)
        png_error(png, "short");
    memcpy(to, f->data + f->at, size);
    f->at += size;
}
static void png_quiet(png_structp png, png_const_charp text) { (void)png, (void)text; }
static void png_stop(png_structp png, png_const_charp text) { (void)text; png_longjmp(png, 1); }

/* Fit new artwork to the list. The file format also accepts a wider
 * picture, e.g. when a person brings a library from another handheld. */
#if defined(KIT_NARROW) && KIT_NARROW
#define STORED_WIDTH ART_NARROW_WIDTH
#else
#define STORED_WIDTH ART_WIDTH
#endif
static bool fitted(struct shrink *s)
{
    s->w = s->from_w, s->h = s->from_h;
    if (s->w > STORED_WIDTH || s->h > ART_HEIGHT) {
        if (s->w * ART_HEIGHT >= s->h * STORED_WIDTH)
            s->h = (s->h * STORED_WIDTH + s->w / 2) / s->w, s->w = STORED_WIDTH;
        else
            s->w = (s->w * ART_HEIGHT + s->h / 2) / s->h, s->h = ART_HEIGHT;
        if (s->w < 8 || s->h < 8)
            return false;
    }
    return true;
}

/* The fitted pixels to blocks, large and small. sums: the shrinker's room. */
static bool stored(struct picture *out, const struct shrink *s, const uint8_t *rgb, uint32_t *sums)
{
    unsigned lw = art_small(s->w), lh = art_small(s->h), w3 = s->w, h3 = s->h;
    size_t large = art_bytes(w3, h3), small = art_bytes(lw, lh);
    uint8_t *blocks = malloc(large + small);
    uint8_t *little = malloc((size_t)lw * lh * 3);
    if (!blocks || !little) {
        free(blocks), free(little);
        return false;
    }
    blocks_encode(blocks, rgb, w3, h3);
    struct shrink t = { .from_w = w3, .from_h = h3, .w = lw, .h = lh, .out = little, .sum = sums, .line = sums + w3 * 3 };
    memset(sums, 0, ((size_t)w3 * 6 + 6) * sizeof(uint32_t));
    for (unsigned y = 0; y < h3; y++)
        shrink_row(&t, rgb + (size_t)y * w3 * 3);
    blocks_encode(blocks + large, little, lw, lh);
    out->width = w3, out->height = h3, out->blocks = blocks, out->size = large + small;
    free(little);
    return true;
}

static bool jpeg_make(struct picture *out, const uint8_t *data, size_t size);

/* `cart`: the label of a PICO-8 cartridge, which is a picture itself. */
static bool picture_make(struct picture *out, const uint8_t *data, size_t size, bool cart)
{
    if (size > 3 && data[0] == 0xff && data[1] == 0xd8)
        return !cart && jpeg_make(out, data, size);
    struct png_from from = { data, size, 0 };
    struct shrink s = { 0 };
    uint8_t *volatile row = NULL, *volatile rgb = NULL;
    uint32_t *volatile sums = NULL, *volatile whole = NULL;
    png_structp png = png_create_read_struct(PNG_LIBPNG_VER_STRING, NULL, png_stop, png_quiet);
    png_infop info = png ? png_create_info_struct(png) : NULL;
    png_uint_32 w, h;
    unsigned x0 = 0, y0 = 0;
    int depth, type;
    memset(out, 0, sizeof(*out));
    if (!info || setjmp(png_jmpbuf(png))) {
fail:
        png_destroy_read_struct(&png, info ? &info : NULL, NULL);
        free(row), free(rgb), free(sums), free(whole);
        return false;
    }
    png_set_user_limits(png, 6000, 6000);
    png_set_crc_action(png, PNG_CRC_ERROR_QUIT, PNG_CRC_QUIET_USE);
    png_set_read_fn(png, &from, png_take);
    png_read_info(png, info);
    png_get_IHDR(png, info, &w, &h, &depth, &type, NULL, NULL, NULL);
    if (w < 8 || h < 8)
        goto fail;
    png_set_expand(png);
    png_set_strip_16(png);
    png_set_gray_to_rgb(png);
    png_color_16 black = { 0 };
    png_set_background(png, &black, PNG_BACKGROUND_GAMMA_SCREEN, 0, 1.0);
    png_set_strip_alpha(png);
    int passes = png_set_interlace_handling(png);
    png_read_update_info(png, info);
    size_t stride = png_get_rowbytes(png, info);
    if (stride != (size_t)w * 3)
        goto fail;
    s.from_w = w, s.from_h = h;
    if (cart) {
        if (w != 160 || h != 205)
            goto fail;
        x0 = 16, y0 = 24, s.from_w = s.from_h = 128;
    }
    if (!fitted(&s))
        goto fail;
    row = malloc(stride);
    rgb = malloc((size_t)s.w * s.h * 3);
    sums = calloc((size_t)s.w * 6 + 6, sizeof(uint32_t));
    if (!row || !rgb || !sums)
        goto fail;
    s.out = rgb, s.sum = sums, s.line = sums + s.w * 3;
    if (passes > 1) {                   /* interlaced: rare, needs it whole */
        whole = calloc(h, stride);
        if (!whole)
            goto fail;
        for (int pass = 0; pass < passes; pass++)
            for (unsigned y = 0; y < h; y++)
                png_read_row(png, (uint8_t *)whole + y * stride, NULL);
    }
    for (unsigned y = 0; y < y0 + s.from_h; y++) {
        const uint8_t *line = whole ? (uint8_t *)whole + y * stride : row;
        if (!whole)
            png_read_row(png, row, NULL);
        if (y >= y0)
            shrink_row(&s, line + x0 * 3);
    }
    if (!stored(out, &s, rgb, sums))
        goto fail;
    png_destroy_read_struct(&png, &info, NULL);
    free(row), free(rgb), free(sums), free(whole);
    return true;
}

/* ---- JPEG, as IGDB and SteamGridDB hand them out ---- */

struct jpeg_stop { struct jpeg_error_mgr manager; jmp_buf back; };
static void jpeg_fail(j_common_ptr c) { longjmp(((struct jpeg_stop *)c->err)->back, 1); }
static void jpeg_quiet(j_common_ptr c) { (void)c; }

static bool jpeg_make(struct picture *out, const uint8_t *data, size_t size)
{
    struct jpeg_decompress_struct j;
    struct jpeg_stop stop;
    struct shrink s = { 0 };
    uint8_t *volatile row = NULL, *volatile rgb = NULL;
    uint32_t *volatile sums = NULL;
    memset(out, 0, sizeof(*out));
    j.err = jpeg_std_error(&stop.manager);
    stop.manager.error_exit = jpeg_fail, stop.manager.output_message = jpeg_quiet;
    if (setjmp(stop.back)) {
fail:
        jpeg_destroy_decompress(&j);
        free(row), free(rgb), free(sums);
        return false;
    }
    jpeg_create_decompress(&j);
    jpeg_mem_src(&j, (unsigned char *)data, size);
    jpeg_read_header(&j, TRUE);
    if (j.image_width < 8 || j.image_height < 8 || j.image_width > 6000 || j.image_height > 6000)
        goto fail;
    j.out_color_space = JCS_RGB;
    jpeg_start_decompress(&j);
    s.from_w = j.output_width, s.from_h = j.output_height;
    if (j.output_components != 3 || !fitted(&s))
        goto fail;
    row = malloc((size_t)s.from_w * 3);
    rgb = malloc((size_t)s.w * s.h * 3);
    sums = calloc((size_t)s.w * 6 + 6, sizeof(uint32_t));
    if (!row || !rgb || !sums)
        goto fail;
    s.out = rgb, s.sum = sums, s.line = sums + s.w * 3;
    while (j.output_scanline < j.output_height) {
        JSAMPROW line = row;
        jpeg_read_scanlines(&j, &line, 1);
        shrink_row(&s, row);
    }
    if (!stored(out, &s, rgb, sums))
        goto fail;
    jpeg_destroy_decompress(&j);
    free(row), free(rgb), free(sums);
    return true;
}
#endif
