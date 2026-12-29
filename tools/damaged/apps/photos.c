/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Damaged pictures in the photo viewer (apps/photos): what the decoder writes
 * into the memory that it shares, and the viewer with its real workers under
 * any buttons. */
#include "fingers.h"
#define PHOTOS_NO_LIMIT
#include "../../../apps/photos/scale.c"
#include "../../../apps/photos/decode.c"
#define fork __real_fork
#define main photos_main
#include "../../../apps/photos/photos.c"
#undef main
#undef fork
#include <webp/encode.h>

static size_t make_jpeg(uint8_t *to, size_t room, int w, int h, const uint8_t *exif, size_t exif_size)
{
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr e;
    unsigned char *out = NULL, *row = malloc((size_t)w * 3);
    unsigned long n = 0;
    c.err = jpeg_std_error(&e);
    jpeg_create_compress(&c);
    jpeg_mem_dest(&c, &out, &n);
    c.image_width = (unsigned)w, c.image_height = (unsigned)h, c.input_components = 3, c.in_color_space = JCS_RGB;
    jpeg_set_defaults(&c);
    if (!chance(4))
        jpeg_simple_progression(&c);
    jpeg_start_compress(&c, TRUE);
    if (exif_size)
        jpeg_write_marker(&c, JPEG_APP0 + 1, exif, (unsigned)exif_size);
    while (c.next_scanline < c.image_height) {
        for (int i = 0; i < w * 3; i++)
            row[i] = (uint8_t)(i + (int)c.next_scanline * 3);
        jpeg_write_scanlines(&c, &row, 1);
    }
    jpeg_finish_compress(&c);
    jpeg_destroy_compress(&c);
    n = n < room ? n : room;
    memcpy(to, out, n);
    free(out);
    free(row);
    return n;
}

/* A camera's picture: turned, with a small one of about the same shape in it. */
static size_t make_camera(uint8_t *to, size_t room)
{
    static uint8_t exif[60000];
    uint8_t *t = exif + 6;
    int w = 1 + (int)chance(900), h = chance(6) ? 1 + (int)chance(900) : 1 + (int)chance(4);
    int small_w = 1 + (int)chance(320), small_h = small_w * h / w * (96 + (int)chance(8)) / 100;
    if (!chance(3) || h < 5)
        small_h = 1 + (int)chance(240);
    small_h = small_h < 1 ? 1 : small_h > 400 ? 400 : small_h;
    size_t small = make_jpeg(t + 100, 50000, small_w, small_h, NULL, 0);
    memset(exif, 0, 106);
    memcpy(exif, "Exif\0\0II*\0\10\0\0\0\1\0", 16);
    memcpy(t + 10, "\x12\1\3\0\1\0\0\0", 8), t[18] = (uint8_t)(1 + chance(8));      /* which way is up */
    t[22] = 26;
    memcpy(t + 26, "\2\0\1\2\4\0\1\0\0\0\x64\0\0\0\2\2\4\0\1\0\0\0", 22);
    memcpy(t + 48, &small, 4);
    return make_jpeg(to, room, w, h, exif, small + 106);
}

static size_t make_png(uint8_t *to, size_t room)
{
    int w = 1 + (int)chance(300), h = 1 + (int)chance(300);
    uint8_t *pixels = malloc((size_t)w * (size_t)h * 4);
    for (int i = 0; i < w * h * 4; i++)
        pixels[i] = (uint8_t)(i / 7);
    png_image image = { .version = PNG_IMAGE_VERSION, .width = (unsigned)w, .height = (unsigned)h, .format = PNG_FORMAT_RGBA };
    size_t n = room;
    if (!png_image_write_to_memory(&image, to, &n, 0, pixels, 0, NULL))
        n = 0;
    free(pixels);
    return n;
}

static size_t make_webp(uint8_t *to, size_t room)
{
    int w = 1 + (int)chance(300), h = 1 + (int)chance(300);
    uint8_t *pixels = malloc((size_t)w * (size_t)h * 4), *out = NULL;
    for (int i = 0; i < w * h * 4; i++)
        pixels[i] = (uint8_t)(i / 5);
    size_t n = chance(2) ? WebPEncodeRGBA(pixels, w, h, w * 4, 50, &out) : WebPEncodeLosslessRGBA(pixels, w, h, w * 4, &out);
    n = n < room ? n : room;
    memcpy(to, out, n);
    WebPFree(out);
    free(pixels);
    return n;
}

static uint8_t made[1200000];
static size_t make_picture(void)
{
    static const char gif[] = "GIF89a\1\0\1\0\0\0\0;";
    switch (chance(7)) {
    case 0: return make_png(made, sizeof(made));
    case 1: return make_webp(made, sizeof(made));
    case 2: memcpy(made, gif, sizeof(gif)); return sizeof(gif);
    default: return make_camera(made, sizeof(made));
    }
}

static struct { uint8_t *bytes; size_t size; int w, h, turn; bool small; } one;
static void told(void) { }

static int decoding(void *data)
{
    struct picture *out = malloc(ROOM(one.w, one.h));
    out->state = WORKING;
    struct job job = { out, one.w, one.h, one.turn, one.small, told };
    decode(one.bytes, one.size, &job);
    if (out->state == DONE && (out->w < 1 || out->h < 1 || out->w > one.w || out->h > one.h || out->full_w < 1 || out->full_h < 1))
        return 3;
    long sum = 0;
    for (int i = 0; out->state == DONE && i < out->w * out->h; i++)
        sum += out->pixel[i];
    return out->state == DONE ? 0 : 4 + (sum == 1);
}

static void decode_case(void)
{
    static const int boxes[][2] = { { CELL_W, CELL_H }, { KIT_W, KIT_H }, { KIT_W * 4, KIT_H * 4 } };
    size_t n = make_picture();
    enum damage how = chance(3) ? chance(DAMAGES) : INTACT;
    bool gif = made[0] == 'G';
    const int *box = boxes[chance(3)];
    one.bytes = damaged(made, n, how, &one.size);
    one.w = box[0], one.h = box[1], one.turn = (int)chance(4), one.small = box == boxes[0];
    doing("picture: %02x %s for %d x %d", made[0], damage_names[how], one.w, one.h);
    int result = in_child(decoding, NULL);
    if (result == 3)
        bad("a picture without a size, or larger than its place");
    if (how == INTACT && !gif && result > 3)
        bad("a whole picture is not shown");
    free(one.bytes);
}

static int viewing(void *data)
{
    char *args[] = { "photos", data, NULL };
    presses_left = 40;
    finger_patience = 3;
    signal(SIGCHLD, SIG_DFL);
    int result = photos_main(data ? 2 : 1, args);
    while (wait(NULL) > 0) {}
    return result;
}

static void viewer_case(void)
{
    static const char *const names[] = { "a.jpg", "b.JPG", "c.png", "d.webp", "e.heic", "f.gif", "Trip/g.jpg", "Trip/h\n\xff.jpg" };
    char path[200];
    size_t size;
    int count = 1 + (int)chance(8);
    setenv("BIRD_MEDIA", "/storage/media", 1);
    setenv("BIRD_ROMS", "/storage/roms", 1);
    for (int i = 0; i < count; i++) {
        enum damage how = chance(DAMAGES);
        uint8_t *bytes = damaged(made, make_picture(), how, &size);
        snprintf(path, sizeof(path), "/storage/media/Photos/%s", names[i]);
        if (chance(12))
            card_put(path, bytes, size);
        else
            card_put_folder(path);
        free(bytes);
    }
    if (chance(3)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(9);
        card.on = chance(2);
    }
    doing("viewer: %d pictures, fault %d at call %d", count, card.fault, card.at);
    in_child(viewing, chance(3) ? NULL : strdup("/storage/media/Photos/a.jpg"));
}

/* A zoomed picture of any size, moved past all of its edges. */
static int moving(void *data)
{
    static struct entry shown = { "a.jpg", NOTHING, 0, 0 };
    kit_open(0);
    entry = &shown, count = 1;
    if (!places_open())
        return 1;
    struct picture *p = fit[0].picture;
    *p = (struct picture){ DONE, 1 + (int)chance(KIT_W), 1 + (int)chance(KIT_H), 1 + (int)chance(9000), 1 + (int)chance(9000) };
    middle_x = middle_y = 32768;
    for (int i = 0; i < 60; i++) {
        level = i / 20;
        move_picture((int)chance(3) * 120 - 120, (int)chance(3) * 120 - 120);
    }
    return 0;
}

static void moving_case(void)
{
    doing("moving a zoomed picture");
    in_child(moving, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { decode_case, viewer_case, moving_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
