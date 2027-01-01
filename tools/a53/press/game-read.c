// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. One independent libretro run for game_read.py. Keep a checksum
 * per visible row, ignoring pitch padding and unused alpha bits. No timing
 * is inferred from the speed of the test computer. */
#define _POSIX_C_SOURCE 200809L
#include "../ahead/ahead-core.h"
#include <inttypes.h>

enum { WIDTH = 2048, HEIGHT = 1024, WINDOW = 64 };
static struct picture {
    unsigned asked, at_draw, drawn, width, height, format;
    uint64_t row[HEIGHT];
} pictures[WINDOW + 1], *current;
static unsigned buttons;

/* Legacy libretro options put the default first. Some cores free the
 * list as soon as SET_VARIABLES returns. Omitting the defaults altogether
 * can leave a coprocessor at zero speed and every picture identical. */
static struct option { char *key, *value; } *defaults;

static void set_defaults(const struct retro_variable *list)
{
    for (struct option *p = defaults; p && p->key; p++) {
        free(p->key);
        free(p->value);
    }
    free(defaults);
    defaults = NULL;
    if (!list) return;
    size_t n = 0;
    while (list[n].key) n++;
    defaults = calloc(n + 1, sizeof(*defaults));
    if (!defaults) exit(4);
    struct option *p = defaults;
    for (size_t i = 0; i < n; i++) {
        const char *v = list[i].value ? strchr(list[i].value, ';') : NULL;
        if (!v) continue;
        v += 1 + strspn(v + 1, " ");
        p->key = strdup(list[i].key);
        p->value = strndup(v, strcspn(v, "|"));
        if (!p->key || !p->value) exit(4);
        p++;
    }
}

static bool environment(unsigned command, void *data)
{
    if (command == RETRO_ENVIRONMENT_SET_VARIABLES)
        set_defaults(data);
    if (core_environment(command, data)) return true;
    if (command == RETRO_ENVIRONMENT_GET_VARIABLE) {
        struct retro_variable *v = data;
        for (struct option *p = defaults; p && p->key; p++)
            if (!strcmp(p->key, v->key)) {
                v->value = p->value;
                return true;
            }
    }
    return false;
}

static int16_t pad(unsigned port, unsigned device, unsigned index, unsigned id)
{
    if (port || device != RETRO_DEVICE_JOYPAD || index)
        return 0;
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK) {
        if (current) current->asked = 65535;
        return (int16_t)buttons;
    }
    if (id >= 16) return 0;
    if (current) current->asked |= 1u << id;
    return (int16_t)((buttons >> id) & 1);
}

static void video(const void *data, unsigned width, unsigned height, size_t pitch)
{
    if (!current || !data) return;
    unsigned bytes = core_pixel_bytes();
    if (data == (void *)UINTPTR_MAX || !height || !width || height > HEIGHT ||
        width > WIDTH || width * bytes > pitch || pitch > SIZE_MAX / height ||
        core.format > RETRO_PIXEL_FORMAT_RGB565 || current->drawn) {
        fputs("expected one software picture per run at most\n", stderr);
        exit(3);
    }
    current->drawn = 1;
    current->at_draw = current->asked;
    current->width = width;
    current->height = height;
    current->format = core.format;
    uint32_t mask = bytes == 4 ? 0xffffff :
        (core.format == RETRO_PIXEL_FORMAT_RGB565 ? 0xffff : 0x7fff);
    for (unsigned y = 0; y < height; y++) {
        const uint8_t *row = (const uint8_t *)data + y * pitch;
        uint64_t sum = 0xcbf29ce484222325ull;
        for (unsigned x = 0; x < width; x++) {
            uint32_t value = 0;
            memcpy(&value, row + x * bytes, bytes);
            value &= mask;
            /* Same byte checksum as line-probe.c, with unused bits cleared. */
            for (unsigned i = 0; i < bytes; i++, value >>= 8)
                sum = (sum ^ (value & 255)) * 0x100000001b3ull;
        }
        current->row[y] = sum;
    }
}

static void sample(int16_t l, int16_t r) { (void)l; (void)r; }
static size_t batch(const int16_t *data, size_t frames) { (void)data; return frames; }

int main(int argc, char **argv)
{
    unsigned first, end;
    if (argc != 3 || scanf("%u %u", &first, &end) != 2 ||
        !first || first >= end || end > 100000 || end - first > WINDOW)
        return 2;
    core_environment_override = environment;
    core_options = getenv("AHEAD_CORE_OPTIONS");
    const char *error = core_load(argv[1], argv[2], 0, video, sample, batch);
    if (error) {
        fprintf(stderr, "%s\n", error);
        return 3;
    }
    core.set_input_state(pad);
    for (core_frame = 1; core_frame <= end; core_frame++) {
        if (scanf("%u", &buttons) != 1 || buttons > 65535) return 2;
        if (core_frame >= first) current = pictures + (core_frame - first);
        core.run();
        current = NULL;
    }
    core.unload_game();
    core.deinit();
    set_defaults(NULL);
    core_result();
    for (unsigned i = 0; i <= end - first; i++) {
        const struct picture *p = pictures + i;
        printf("%u %u %u %u %u %u", first + i, p->asked, p->at_draw, p->width, p->height, p->format);
        for (unsigned y = 0; y < p->height; y++) printf(" %" PRIu64, p->row[y]);
        putchar('\n');
    }
    return ferror(stdout) != 0;
}
