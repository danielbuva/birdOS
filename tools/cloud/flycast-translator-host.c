// SPDX-License-Identifier: GPL-2.0-or-later
// Plays a disc in Flycast with no picture: HOST CORE DISC FRAMES STATE {xtrct|skip} [RESTORE]. See check-flycast-translator.py.
#include "libretro.h"
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned long long ah = 14695981039346656037ULL;
static size_t an;
static struct retro_hw_render_callback hw;
static long zero(void) { return 0; }
static const char *str(unsigned n)
{
    (void)n;
    return "stub";
}
static uintptr_t fb(void) { return 0; }
static retro_proc_address_t proc(const char *n)
{
    return (retro_proc_address_t)(!strcmp(n, "glGetString") ? (void *)str : (void *)zero);
}
static void lg(enum retro_log_level l, const char *f, ...)
{
    (void)l;
    va_list a;
    if (!getenv("V"))
        return;
    va_start(a, f);
    vfprintf(stderr, f, a);
    va_end(a);
}
static bool env(unsigned c, void *p)
{
    switch (c) {
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)p)->log = lg;
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)p = ".";
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        *(unsigned *)p = 0;
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = p;
        const char *k = v->key;
        v->value = 0;
        if (strstr(k, "_threaded_rendering") || strstr(k, "_enable_dsp"))
            v->value = "disabled";
        else if (strstr(k, "_hle_bios"))
            v->value = "enabled";
        return v->value;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)p = false;
        return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER: {
        struct retro_hw_render_callback *q = p;
        q->get_current_framebuffer = fb;
        q->get_proc_address = proc;
        hw = *q;
        return true;
    }
    }
    return false;
}
static void video(const void *d, unsigned w, unsigned h, size_t p)
{
    (void)d;
    (void)w;
    (void)h;
    (void)p;
}
static size_t batch(const int16_t *d, size_t n)
{
    for (size_t i = 0; i < 2 * n; i++)
        ah = (ah ^ (uint16_t)d[i]) * 1099511628211ULL;
    an += n;
    return n;
}
static void one(int16_t a, int16_t b)
{
    int16_t p[2] = {a, b};
    batch(p, 1);
}
static void poll_(void) {}
static int16_t in(unsigned a, unsigned b, unsigned c, unsigned d)
{
    (void)a;
    (void)b;
    (void)c;
    (void)d;
    return 0;
}
static void *symbol(void *core, const char *name)
{
    void *p = dlsym(core, name);
    if (!p) {
        fprintf(stderr, "%s\n", dlerror());
        exit(1);
    }
    return p;
}
#define S(n) __typeof__(&retro_##n) n = symbol(h, "retro_" #n)
int main(int c, char **v)
{
    if ((c != 6 && c != 7) || atoi(v[3]) <= 0 || (strcmp(v[5], "skip") && strcmp(v[5], "xtrct")))
        return 2;
    void *h = dlopen(v[1], RTLD_NOW);
    if (!h) {
        puts(dlerror());
        return 1;
    }
    S(set_environment);
    S(set_video_refresh);
    S(set_audio_sample);
    S(set_audio_sample_batch);
    S(set_input_poll);
    S(set_input_state);
    S(init);
    S(load_game);
    S(run);
    S(serialize_size);
    S(serialize);
    S(unserialize);
    S(get_memory_data);
    S(get_memory_size);
    S(get_system_av_info);
    set_environment(env);
    set_video_refresh(video);
    set_audio_sample(one);
    set_audio_sample_batch(batch);
    set_input_poll(poll_);
    set_input_state(in);
    init();
    struct retro_game_info g = {.path = v[2]};
    if (!load_game(&g)) {
        puts("refused");
        return 1;
    }
    if (hw.context_reset)
        hw.context_reset();
    struct retro_system_av_info av;
    get_system_av_info(&av);

    uint32_t *ram = get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    if (!ram || get_memory_size(RETRO_MEMORY_SYSTEM_RAM) < 0x210008)
        return 1;
    int frames = atoi(v[3]);
    for (int i = 0; i < frames; i++)
        run();

    if (c == 7) {
        FILE *saved = fopen(v[6], "rb");
        if (!saved || fseek(saved, 0, SEEK_END))
            return 1;
        long len = ftell(saved);
        if (len <= 0 || len > (64 << 20) || fseek(saved, 0, SEEK_SET))
            return 1;
        unsigned char *data = malloc(len);
        if (!data || fread(data, 1, len, saved) != (size_t)len || fclose(saved))
            return 1;
        if (!unserialize(data, len)) {
            fprintf(stderr, "Save refused\n");
            return 1;
        }
        free(data);
        ram = get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
        if (!ram || get_memory_size(RETRO_MEMORY_SYSTEM_RAM) < 0x210008)
            return 1;
        uint32_t previous = ram[0x200000 / 4];
        size_t samples = an;
        for (int i = 0; i < frames; i++)
            run();
        if (ram[0x200000 / 4] <= previous || an == samples) {
            fprintf(stderr, "No progress after restore\n");
            return 1;
        }
    }

    // The SH4 program folds registers into the first pair and counts interrupts in the second.
    const uint32_t *game = ram + 0x200000 / 4, *timer = ram + 0x210000 / 4;
    if (!strcmp(v[5], "xtrct") && (game[64] != 0xabcdef12 || game[65] != 0x0023abcd ||
        game[66] != 0xef12ffff || game[67] != 0xef12abcd)) {
        fprintf(stderr, "xtrct: %08x %08x %08x %08x\n", game[64], game[65], game[66], game[67]);
        return 1;
    }
    if (!game[0] || !timer[0] || !an) {
        fprintf(stderr, "Only %u rounds, %u interrupts and %zu audio frames\n", game[0], timer[0], an);
        return 1;
    }
    size_t n = serialize_size();
    if (!n || n > (64u << 20))
        return 1;
    unsigned char *s = calloc(1, n);
    if (!s || !serialize(s, n))
        return 1;
    FILE *f = fopen(v[4], "wb");
    if (!f || fwrite(s, 1, n, f) != n || fclose(f))
        return 1;
    printf("rounds %u hash %08x interrupts %u %08x audio %zu %016llx state %zu\n", game[0], game[1], timer[0],
           timer[1], an, ah, n);
    fflush(stdout);
    _Exit(0);
}
