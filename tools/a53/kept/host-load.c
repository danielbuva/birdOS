// SPDX-License-Identifier: GPL-2.0-or-later
// Plays a disc in Flycast with no picture and loads a saved position back in the middle: HOST CORE DISC
// FRAMES STATE LOADS. After FRAMES pictures a position is written. Then, LOADS times, two more pictures
// are played, the position is loaded again and FRAMES pictures are played from it. The last line and
// STATE are what check.py compares. After the optimizer's tools/cloud/flycast-translator-host.c, which
// check.py uses when no position is loaded; this one also closes the game, so that the core's end runs.
#include "libretro.h"
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned long long ah = 14695981039346656037ULL; static size_t an; static struct retro_hw_render_callback hw;
static long zero(void) { return 0; }
static const char *str(unsigned n) { (void)n; return "stub"; }
static uintptr_t fb(void) { return 0; }
static retro_proc_address_t proc(const char *n) { return (retro_proc_address_t)(!strcmp(n, "glGetString") ? (void *)str : (void *)zero); }
static void lg(enum retro_log_level l, const char *f, ...) { va_list a; (void)l; if (!getenv("V")) return; va_start(a, f); vfprintf(stderr, f, a); va_end(a); }
static bool env(unsigned c, void *p) {
    switch (c) {
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback *)p)->log = lg; return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)p = "."; return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: case RETRO_ENVIRONMENT_SET_VARIABLES: return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned *)p = 0; return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: { struct retro_variable *v = p; const char *k = v->key; v->value = 0;
        if (strstr(k, "_threaded_rendering") || strstr(k, "_enable_dsp")) v->value = "disabled"; else if (strstr(k, "_hle_bios")) v->value = "enabled"; return v->value; }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)p = false; return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER: { struct retro_hw_render_callback *q = p; q->get_current_framebuffer = fb; q->get_proc_address = proc; hw = *q; return true; }
    } return false; }
static void video(const void *d, unsigned w, unsigned h, size_t p) { (void)d; (void)w; (void)h; (void)p; }
static size_t batch(const int16_t *d, size_t n) { for (size_t i = 0; i < 2 * n; i++) ah = (ah ^ (uint16_t)d[i]) * 1099511628211ULL; an += n; return n; }
static void one(int16_t a, int16_t b) { int16_t p[2] = {a, b}; batch(p, 1); }
static void poll_(void) {}
static int16_t in(unsigned a, unsigned b, unsigned c, unsigned d) { (void)a; (void)b; (void)c; (void)d; return 0; }
#define S(n) __typeof__(&retro_##n) n = (void *)dlsym(h, "retro_" #n)
int main(int c, char **v) {
    if (c < 6) { puts("HOST CORE DISC FRAMES STATE LOADS"); return 1; }
    void *h = dlopen(v[1], RTLD_NOW); if (!h) { puts(dlerror()); return 1; }
    S(set_environment); S(set_video_refresh); S(set_audio_sample); S(set_audio_sample_batch); S(set_input_poll); S(set_input_state);
    S(init); S(load_game); S(run); S(serialize_size); S(serialize); S(unserialize); S(get_memory_data); S(get_system_av_info); S(unload_game);
    set_environment(env); set_video_refresh(video); set_audio_sample(one); set_audio_sample_batch(batch); set_input_poll(poll_); set_input_state(in);
    init(); struct retro_game_info g = {.path = v[2]}; if (!load_game(&g)) { puts("refused"); return 1; }
    if (hw.context_reset) hw.context_reset();
    struct retro_system_av_info av; get_system_av_info(&av);
    unsigned *ram = get_memory_data(RETRO_MEMORY_SYSTEM_RAM), *o = ram + 0x200000 / 4; if (!ram) return 1;
    int frames = atoi(v[3]), loads = atoi(v[5]);
    for (int i = 0; i < frames; i++) run();
    size_t n0 = serialize_size(); unsigned char *s0 = calloc(1, n0); if (!serialize(s0, n0)) { puts("no position"); return 1; }
    for (int l = 0; l < loads; l++) {
        run(); run();
        if (!unserialize(s0, n0)) { puts("load refused"); return 1; }
        for (int i = 0; i < frames; i++) run();
    }
    size_t n = serialize_size(); unsigned char *s = calloc(1, n); bool ok = serialize(s, n);
    { FILE *f = fopen(v[4], "wb"); if (!f) return 1; fwrite(s, 1, n, f); fclose(f); }
    printf("rounds %u hash %08x audio %zu %016llx state %d %zu\n", o[0], o[1], an, ah, ok, n); fflush(stdout);
    unload_game(); _Exit(0); }
