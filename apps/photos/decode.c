#include "decode.h"
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <jpeglib.h>
#include <jerror.h>
#include <png.h>
#include <webp/decode.h>
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_GIF
#define STBI_ONLY_BMP
#define STBI_NO_STDIO
#define STBI_NO_HDR
#define STBI_NO_LINEAR
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wsign-compare"
#include "stb_image.h"
#pragma GCC diagnostic pop

#define MOST (200 * 1000 * 1000)        /* pixels in one picture */
#define MOST_WHOLE (40 * 1000 * 1000)   /* for kinds that can't be read row by row */
#define PAPER 0x101010                  /* behind what is see-through */

static void finish(const struct job *job, int state)
{
    __sync_synchronize();
    job->out->state = state;
    job->tell();
}

static void rgb_of_rgba(uint8_t *rgb, const uint8_t *rgba, int count)
{
    for (int i = 0; i < count; i++, rgb += 3, rgba += 4)
        for (int c = 0; c < 3; c++) {
            int paper = PAPER >> (16 - 8 * c) & 255;
            rgb[c] = (uint8_t)((rgba[c] * rgba[3] + paper * (255 - rgba[3]) + 127) / 255);
        }
}

/* ---- What a camera wrote beside the picture ---- */

struct exif {
    int orientation;
    const uint8_t *small;       /* a whole JPEG, about 160 x 120 */
    size_t small_size;
};

static uint32_t get(const uint8_t *p, int bytes, bool little)
{
    uint32_t v = 0;
    for (int i = 0; i < bytes; i++)
        v |= (uint32_t)p[i] << 8 * (little ? i : bytes - 1 - i);
    return v;
}

static void read_tiff(const uint8_t *t, size_t size, struct exif *exif)
{
    if (size < 8 || (memcmp(t, "II*\0", 4) && memcmp(t, "MM\0*", 4)))
        return;
    bool little = *t == 'I';
    size_t at = get(t + 4, 4, little), offset = 0, length = 0;
    for (int directory = 0; directory < 2 && at && at + 2 <= size; directory++) {
        size_t count = get(t + at, 2, little);
        at += 2;
        if (count * 12 + 4 > size - at)
            return;
        for (size_t i = 0; i < count; i++, at += 12) {
            unsigned tag = get(t + at, 2, little), kind = get(t + at + 2, 2, little);
            uint32_t value = get(t + at + 8, kind == 3 ? 2 : 4, little);
            if (!directory && tag == 0x112 && value >= 1 && value <= 8)
                exif->orientation = (int)value;
            else if (directory && tag == 0x201)
                offset = value;
            else if (directory && tag == 0x202)
                length = value;
        }
        at = get(t + at, 4, little);
    }
    if (offset && length > 100 && offset < size && length <= size - offset && t[offset] == 0xff && t[offset + 1] == 0xd8) {
        exif->small = t + offset;
        exif->small_size = length;
    }
}

static struct exif read_exif(const uint8_t *data, size_t size)
{
    struct exif exif = { .orientation = 1 };
    size_t at = 2;
    while (at + 4 <= size && data[at] == 0xff) {
        int marker = data[at + 1];
        if (marker == 0xff) {           /* padding */
            at++;
            continue;
        }
        size_t length = get(data + at + 2, 2, false);
        if (marker == 0xda || length < 2 || length > size - at - 2)
            break;
        if (marker == 0xe1 && length > 8 && !memcmp(data + at + 4, "Exif\0\0", 6)) {
            read_tiff(data + at + 10, length - 8, &exif);
            break;
        }
        at += 2 + length;
    }
    return exif;
}

/* ---- JPEG: made smaller while it is unpacked, one row at a time ---- */

struct jpeg_fail {
    struct jpeg_error_mgr base;
    jmp_buf back;
    int why;
};

static void jpeg_stop(j_common_ptr c)
{
    struct jpeg_fail *fail = (struct jpeg_fail *)c->err;
    fail->why = c->err->msg_code == JERR_OUT_OF_MEMORY ? TOO_BIG : DAMAGED;
    longjmp(fail->back, 1);
}

static void jpeg_quiet(j_common_ptr c, int level)
{
    (void)c;
    (void)level;
}

/* preview_of: the size of the picture it stands for, else 0. Its black bars are cut off. */
static int jpeg(const uint8_t *data, size_t size, const struct job *job, int orientation, int preview_of_w, int preview_of_h)
{
    volatile int like_w = preview_of_w, like_h = preview_of_h;
    struct jpeg_decompress_struct j;
    struct jpeg_fail fail;
    struct scaler scaler = { 0 };
    uint8_t *volatile row = NULL;
    j.err = jpeg_std_error(&fail.base);
    fail.base.error_exit = jpeg_stop;
    fail.base.emit_message = jpeg_quiet;
    if (setjmp(fail.back)) {
        jpeg_destroy_decompress(&j);
        free(row);
        return fail.why;
    }
    jpeg_create_decompress(&j);
    jpeg_mem_src(&j, data, size);
    jpeg_read_header(&j, TRUE);
    int64_t w = j.image_width, h = j.image_height;
    if (w * h > MOST || (j.progressive_mode && w * h * j.num_components * 2 > 220000000)) {
        jpeg_destroy_decompress(&j);
        return TOO_BIG;
    }
    if (!like_w) {
        like_w = (int)w;
        like_h = (int)h;
    }
    int out_w, out_h;
    scaler_size(job, like_w, like_h, orientation, &out_w, &out_h);
    /* The smallest eighths that still have a pixel for each one on the screen. */
    j.scale_denom = 8;
    for (j.scale_num = 1; j.scale_num < 8; j.scale_num++)
        if (w * j.scale_num / 8 >= out_w && h * j.scale_num / 8 >= out_h)
            break;
    j.do_fancy_upsampling = j.scale_num == 8;
    bool ink = j.num_components == 4;
    j.out_color_space = ink ? JCS_CMYK : JCS_RGB;
    jpeg_start_decompress(&j);
    int in_w = (int)j.output_width, in_h = (int)j.output_height, skip_x = 0, skip_y = 0;
    if ((int64_t)in_w * like_h > (int64_t)in_h * like_w * 102 / 100)
        skip_x = (int)(in_w - (int64_t)in_h * like_w / like_h) / 2;
    else if ((int64_t)in_h * like_w > (int64_t)in_w * like_h * 102 / 100)
        skip_y = (int)(in_h - (int64_t)in_w * like_h / like_w) / 2;
    if (in_w <= 2 * skip_x || in_h <= 2 * skip_y) {     /* another shape: nothing of it stays */
        fail.why = DAMAGED;
        longjmp(fail.back, 1);
    }
    /* A preview smaller than the place it has is shown at its own size and enlarged there. */
    int full_w = like_w, full_h = like_h;
    if (in_w - 2 * skip_x < out_w) {
        full_w = in_w - 2 * skip_x;
        full_h = in_h - 2 * skip_y;
    }
    row = malloc((size_t)in_w * 4);
    if (!row || !scaler_open(&scaler, job, full_w, full_h, in_w - 2 * skip_x, in_h - 2 * skip_y, orientation)) {
        fail.why = TOO_BIG;
        longjmp(fail.back, 1);
    }
    while (j.output_scanline < j.output_height) {
        int y = (int)j.output_scanline;
        uint8_t *line = row;
        jpeg_read_scanlines(&j, &line, 1);
        if (ink)                /* as Adobe writes it, inverted */
            for (int i = 0; i < in_w; i++)
                for (int c = 0; c < 3; c++)
                    line[i * 3 + c] = (uint8_t)(line[i * 4 + c] * line[i * 4 + 3] / 255);
        if (y >= skip_y)
            scaler_row(&scaler, line + 3 * skip_x);
    }
    jpeg_finish_decompress(&j);
    jpeg_destroy_decompress(&j);
    bool side = job->out->full_w == full_h && job->out->full_h == full_w && full_w != full_h;
    job->out->full_w = side ? like_h : like_w;
    job->out->full_h = side ? like_w : like_h;
    scaler_close(&scaler);
    free(row);
    return DONE;
}

static bool jpeg_size(const uint8_t *data, size_t size, int *w, int *h)
{
    struct jpeg_decompress_struct j;
    struct jpeg_fail fail;
    j.err = jpeg_std_error(&fail.base);
    fail.base.error_exit = jpeg_stop;
    fail.base.emit_message = jpeg_quiet;
    if (setjmp(fail.back)) {
        jpeg_destroy_decompress(&j);
        return false;
    }
    jpeg_create_decompress(&j);
    jpeg_mem_src(&j, data, size);
    jpeg_read_header(&j, TRUE);
    *w = (int)j.image_width;
    *h = (int)j.image_height;
    jpeg_destroy_decompress(&j);
    return true;
}

static void open_jpeg(const uint8_t *data, size_t size, const struct job *job)
{
    struct exif exif = read_exif(data, size);
    int w, h;
    if (exif.small && jpeg_size(data, size, &w, &h) && w > 0 && h > 0 &&
        jpeg(exif.small, exif.small_size, job, exif.orientation, w, h) == DONE) {
        if (job->small) {
            finish(job, DONE);
            return;
        }
        finish(job, PREVIEW);
        /* The viewer draws from this memory: the sharp one takes its place row by row,
         * so it goes through memory of its own first. */
        size_t bytes = sizeof(struct picture) + (size_t)job->box_w * (size_t)job->box_h * 4;
        struct picture *sharp = malloc(bytes);
        if (sharp) {
            struct job second = *job;
            second.out = sharp;
            int state = jpeg(data, size, &second, exif.orientation, 0, 0);
            if (state == DONE) {
                job->out->state = WORKING;
                __sync_synchronize();
                memcpy((char *)job->out + sizeof(int), (char *)sharp + sizeof(int),
                       sizeof(struct picture) - sizeof(int) + (size_t)sharp->w * (size_t)sharp->h * 4);
            }
            finish(job, state);
            return;
        }
    }
    finish(job, jpeg(data, size, job, exif.orientation, 0, 0));
}

/* ---- PNG ---- */

struct source {
    const uint8_t *data;
    size_t left;
};

static void png_get(png_structp png, png_bytep to, size_t size)
{
    struct source *s = png_get_io_ptr(png);
    if (size > s->left)
        png_error(png, "short");
    memcpy(to, s->data, size);
    s->data += size;
    s->left -= size;
}

static void png_stop(png_structp png, png_const_charp text)
{
    (void)text;
    longjmp(png_jmpbuf(png), 1);
}

static void png_quiet(png_structp png, png_const_charp text)
{
    (void)png;
    (void)text;
}

static int open_png(const uint8_t *data, size_t size, const struct job *job)
{
    struct source source = { data, size };
    struct scaler scaler = { 0 };
    uint8_t *volatile whole = NULL, *volatile rgb = NULL;
    volatile int state = DAMAGED;
    png_structp png = png_create_read_struct(PNG_LIBPNG_VER_STRING, NULL, png_stop, png_quiet);
    png_infop info = png ? png_create_info_struct(png) : NULL;
    if (!info || setjmp(png_jmpbuf(png)))
        goto out;
    png_set_user_limits(png, 30000, 30000);
    png_set_read_fn(png, &source, png_get);
    png_read_info(png, info);
    size_t w = png_get_image_width(png, info), h = png_get_image_height(png, info);
    bool woven = png_get_interlace_type(png, info) != PNG_INTERLACE_NONE;
    if (w * h > (woven ? MOST_WHOLE : MOST)) {
        state = TOO_BIG;
        goto out;
    }
    png_set_expand(png);
    png_set_scale_16(png);
    png_set_gray_to_rgb(png);
    png_set_add_alpha(png, 255, PNG_FILLER_AFTER);
    int passes = png_set_interlace_handling(png);
    png_read_update_info(png, info);
    whole = malloc(w * 4 * (woven ? h : 1));
    rgb = malloc(w * 3);
    if (!whole || !rgb || !scaler_open(&scaler, job, (int)w, (int)h, (int)w, (int)h, 1)) {
        state = TOO_BIG;
        goto out;
    }
    for (int pass = 0; pass < passes; pass++)
        for (size_t y = 0; y < h; y++) {
            uint8_t *row = whole + (woven ? y * w * 4 : 0);
            png_read_row(png, row, NULL);
            if (pass == passes - 1) {
                rgb_of_rgba(rgb, row, (int)w);
                scaler_row(&scaler, rgb);
            }
        }
    state = DONE;
out:
    png_destroy_read_struct(&png, &info, NULL);
    scaler_close(&scaler);
    free(whole);
    free(rgb);
    return state;
}

/* ---- WebP, GIF and BMP ---- */

static int from_rgba(const uint8_t *rgba, int w, int h, int full_w, int full_h, const struct job *job)
{
    struct scaler scaler = { 0 };
    uint8_t *rgb = malloc((size_t)w * 3);
    if (!rgb || !scaler_open(&scaler, job, full_w, full_h, w, h, 1))
        return TOO_BIG;
    for (int y = 0; y < h; y++) {
        rgb_of_rgba(rgb, rgba + (size_t)y * (size_t)w * 4, w);
        scaler_row(&scaler, rgb);
    }
    scaler_close(&scaler);
    free(rgb);
    return DONE;
}

static int open_webp(const uint8_t *data, size_t size, const struct job *job)
{
    WebPDecoderConfig config;
    if (!WebPInitDecoderConfig(&config) || WebPGetFeatures(data, size, &config.input) != VP8_STATUS_OK)
        return DAMAGED;
    if (config.input.has_animation)
        return UNKNOWN;
    if ((int64_t)config.input.width * config.input.height > MOST)
        return TOO_BIG;
    int w, h;
    scaler_size(job, config.input.width, config.input.height, 1, &w, &h);
    config.options.use_scaling = w != config.input.width || h != config.input.height;
    config.options.scaled_width = w;
    config.options.scaled_height = h;
    config.output.colorspace = MODE_RGBA;
    VP8StatusCode status = WebPDecode(data, size, &config);
    int state = status == VP8_STATUS_OUT_OF_MEMORY ? TOO_BIG : DAMAGED;
    if (status == VP8_STATUS_OK)
        state = from_rgba(config.output.u.RGBA.rgba, w, h, config.input.width, config.input.height, job);
    WebPFreeDecBuffer(&config.output);
    return state;
}

static int open_other(const uint8_t *data, size_t size, const struct job *job)
{
    int w, h, kind;
    if (size > 0x7fffffff || !stbi_info_from_memory(data, (int)size, &w, &h, &kind))
        return DAMAGED;
    if ((int64_t)w * h > MOST_WHOLE)
        return TOO_BIG;
    uint8_t *rgba = stbi_load_from_memory(data, (int)size, &w, &h, &kind, 4);
    int state = rgba ? from_rgba(rgba, w, h, w, h, job) : DAMAGED;
    stbi_image_free(rgba);
    return state;
}

bool is_heic(const uint8_t *data, size_t size)
{
    static const char kinds[][5] = { "heic", "heix", "heim", "heis", "hevc", "hevx", "mif1", "msf1" };
    if (size < 12 || memcmp(data + 4, "ftyp", 4))
        return false;
    for (size_t i = 0; i < sizeof(kinds) / sizeof(*kinds); i++)
        if (!memcmp(data + 8, kinds[i], 4))
            return true;
    return false;
}

/* By its first bytes: phones and people rename files. */
void decode(const uint8_t *data, size_t size, const struct job *job)
{
    if (size > 4 && !memcmp(data, "\xff\xd8\xff", 3))
        open_jpeg(data, size, job);
    else if (size > 8 && !memcmp(data, "\x89PNG\r\n\x1a\n", 8))
        finish(job, open_png(data, size, job));
    else if (size > 16 && !memcmp(data, "RIFF", 4) && !memcmp(data + 8, "WEBP", 4))
        finish(job, open_webp(data, size, job));
    else if (size > 6 && (!memcmp(data, "GIF8", 4) || !memcmp(data, "BM", 2)))
        finish(job, open_other(data, size, job));
    else
        finish(job, UNKNOWN);
}
