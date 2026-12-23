/* SPDX-License-Identifier: GPL-2.0-or-later
 * The Watara Supervision core stays inside its memory and refuses a damaged
 * state. The game is authored here: it moves the picture, and uses the copy unit
 * and sampled sound past the end of what they may reach, as any game can.
 * check-potator CORE */
#include <assert.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "libretro.h"

static unsigned long picture;

static bool environment(unsigned command, void *data)
{
    (void)data;
    return command == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT;
}

static void video(const void *pixels, unsigned width, unsigned height, size_t pitch)
{
    assert(width == 160 && height == 160 && pitch == 320);
    picture = 5381;
    for (size_t i = 0; i < pitch * height; i++)
        picture = picture * 33 + ((const unsigned char *)pixels)[i];
}

static void sample(int16_t left, int16_t right) { (void)left; (void)right; }
static size_t batch(const int16_t *data, size_t frames) { (void)data; return frames; }
static void poll(void) {}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id)
{
    (void)port; (void)device; (void)index; (void)id;
    return 0;
}

static const unsigned char game[] = {
    0xa9, 0xa0, 0x8d, 0x00, 0x20, 0x8d, 0x01, 0x20,             /* 160 by 160 */
    0xa9, 0xff, 0x8d, 0x02, 0x20, 0x8d, 0x03, 0x20,             /* scrolled to the last lines */
    0xa2, 0x00,
    0xe6, 0x00, 0xa5, 0x00, 0x9d, 0x00, 0x40, 0x9d, 0xe0, 0x5f, 0xe8,
    0xa9, 0x00, 0x8d, 0x08, 0x20, 0x8d, 0x09, 0x20,             /* copy 4 KB from 0000 */
    0xa9, 0xf0, 0x8d, 0x0a, 0x20, 0xa9, 0x5f, 0x8d, 0x0b, 0x20, /* to the last 16 bytes */
    0xa9, 0x00, 0x8d, 0x0c, 0x20, 0xa9, 0x80, 0x8d, 0x0d, 0x20,
    0xa9, 0x00, 0x8d, 0x18, 0x20, 0xa9, 0x80, 0x8d, 0x19, 0x20, /* sound from bank 7 of 2 */
    0xa9, 0x7c, 0x8d, 0x1b, 0x20, 0xa9, 0x80, 0x8d, 0x1c, 0x20,
    0x4c, 0x12, 0xc0,
};

int main(int argc, char **argv)
{
    enum { ROM = 0x8000, FRAMES = 60 };
    void *core = argc == 2 ? dlopen(argv[1], RTLD_NOW | RTLD_LOCAL) : NULL;
    unsigned char *rom = malloc(ROM), *state, *damaged;
    struct retro_game_info info = { "Check.sv", rom, 100, NULL };
    unsigned long seen[FRAMES];
    unsigned taken = 0;
    size_t size;
    if (!core || !rom) {
        fprintf(stderr, "%s\n", argc == 2 ? dlerror() : "check-potator CORE");
        return 2;
    }
#define GET(name) __typeof__(&name) p_##name = (__typeof__(&name))dlsym(core, #name); assert(p_##name)
    GET(retro_set_environment); GET(retro_set_video_refresh); GET(retro_set_audio_sample);
    GET(retro_set_audio_sample_batch); GET(retro_set_input_poll); GET(retro_set_input_state);
    GET(retro_init); GET(retro_load_game); GET(retro_run); GET(retro_serialize_size);
    GET(retro_serialize); GET(retro_unserialize); GET(retro_unload_game); GET(retro_deinit);
    p_retro_set_environment(environment);
    p_retro_set_video_refresh(video);
    p_retro_set_audio_sample(sample);
    p_retro_set_audio_sample_batch(batch);
    p_retro_set_input_poll(poll);
    p_retro_set_input_state(input);
    p_retro_init();
    memset(rom, 0xea, ROM);
    memcpy(rom + 0x4000, game, sizeof(game));
    rom[0x5000] = 0x40; /* both interrupts only return */
    memcpy(rom + 0x7ffa, "\x00\xd0\x00\xc0\x00\xd0", 6);
    assert(!p_retro_load_game(&info)); /* no game has this size */
    p_retro_unload_game();
    info.size = ROM;
    assert(p_retro_load_game(&info));
    for (int i = 0; i < 200; i++)
        p_retro_run();
    size = p_retro_serialize_size();
    state = malloc(size);
    damaged = malloc(size);
    assert(state && damaged && p_retro_serialize(state, size));
    for (int i = 0; i < FRAMES; i++) {
        p_retro_run();
        seen[i] = picture;
    }
    assert(seen[0] != seen[FRAMES - 1]);
    assert(p_retro_unserialize(state, size) && !p_retro_unserialize(state, size - 1));
    for (int i = 0; i < FRAMES; i++) {
        p_retro_run();
        assert(seen[i] == picture);
    }
    srand(1);
    for (int round = 0; round < 300; round++) {
        memcpy(damaged, state, size);
        for (size_t i = 0; i < (round & 1 ? 400 : size); i++)
            damaged[round & 1 ? (size_t)rand() % size : i] = rand();
        taken += p_retro_unserialize(damaged, size);
        for (int i = 0; i < 3; i++)
            p_retro_run();
    }
    p_retro_unload_game();
    p_retro_deinit();
    free(rom); free(state); free(damaged);
    printf("PASS Supervision: plays, goes on from a state, %u of 300 damaged states refused\n", 300 - taken);
    return 0;
}
