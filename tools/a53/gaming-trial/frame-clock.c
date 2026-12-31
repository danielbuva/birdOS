/* SPDX-License-Identifier: GPL-2.0-or-later
 * Lab only. Count runs, including those with no picture. Keep the time on
 * the game's own thread separate from waits and from the video callback.
 * The regular player opens this file as its core. The core is unchanged.
 * Build with the matching libretro.h. See frame_clock.py. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <libretro.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>

#ifndef LAB
#define LAB "/run/bird-lab/"
#endif

struct frame {
    uint64_t start, end, cpu, video;
    uint32_t pictures, repeats;
};

struct trace {
    uint64_t version;
    _Atomic uint64_t count, lost, other;
    uint64_t opening, loaded, ending, ended;
    struct frame frames[65536];
};

static struct trace *trace;
static void *core;
static retro_video_refresh_t show;
static void (*run)(void);
static _Thread_local struct frame *current;

static uint64_t ns(clockid_t id)
{
    struct timespec t;
    if (clock_gettime(id, &t))
        return 0;
    return (uint64_t)t.tv_sec * 1000000000 + (uint64_t)t.tv_nsec;
}

static void *symbol(const char *name)
{
    if (!core)
        core = dlopen(LAB "frame-core.so", RTLD_NOW | RTLD_LOCAL);
    void *f = core ? dlsym(core, name) : NULL;
    if (!f) {
        fprintf(stderr, "frame-clock: cannot find %s (%s)\n", name, dlerror());
        exit(1);
    }
    return f;
}

#define REAL(name) ((__typeof__(&retro_##name))symbol("retro_" #name))

#ifdef BIRD_PRESS_CAPTURE
#include "../press/button.h"
#endif

void retro_init(void)
{
    run = REAL(run);
    int fd = open(LAB "frame-clock", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    struct stat st;
    if (fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_nlink == 1 &&
        st.st_size == sizeof(*trace)) {
        void *m = mmap(NULL, sizeof(*trace), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (m != MAP_FAILED && !((struct trace *)m)->version) {
            trace = m;
            trace->version = 1;
        } else if (m != MAP_FAILED)
            munmap(m, sizeof(*trace));
    }
    if (fd >= 0)
        close(fd);
    if (!trace)
        fputs("frame-clock: no empty clock file\n", stderr);
    REAL(init)();
}

static void video(const void *data, unsigned width, unsigned height, size_t pitch)
{
    struct frame *f = current;
    if (!f) {
        if (trace)
            trace->other++;
        show(data, width, height, pitch);
        return;
    }
#ifdef BIRD_PRESS_CAPTURE
    bird_press_video(data, width, height, pitch);
#endif
    uint64_t before = ns(CLOCK_THREAD_CPUTIME_ID);
    show(data, width, height, pitch);
    f->video += ns(CLOCK_THREAD_CPUTIME_ID) - before;
    if (data)
        f->pictures++;
    else
        f->repeats++;
}

void retro_set_video_refresh(retro_video_refresh_t cb)
{
    show = cb;
    REAL(set_video_refresh)(cb ? video : NULL);
}

void retro_run(void)
{
    uint64_t n = trace ? atomic_load_explicit(&trace->count, memory_order_relaxed) : 0;
    if (!trace || n >= sizeof(trace->frames) / sizeof(*trace->frames)) {
        if (trace)
            trace->lost++;
        run();
        return;
    }
    struct frame *f = &trace->frames[n];
    *f = (struct frame){0};
    current = f;
#ifdef BIRD_PRESS_CAPTURE
    bird_press_read = false;
    bird_press_point('R', n);
#endif
    f->start = ns(CLOCK_MONOTONIC);
    uint64_t before = ns(CLOCK_THREAD_CPUTIME_ID);
    run();
    f->cpu = ns(CLOCK_THREAD_CPUTIME_ID) - before;
    f->end = ns(CLOCK_MONOTONIC);
    current = NULL;
    atomic_store_explicit(&trace->count, n + 1, memory_order_release);
}

bool retro_load_game(const struct retro_game_info *game)
{
    if (trace)
        trace->opening = ns(CLOCK_MONOTONIC);
    bool loaded = REAL(load_game)(game);
    if (loaded && trace)
        trace->loaded = ns(CLOCK_MONOTONIC);
    return loaded;
}

/* Only when comparing what was handed to the next core. The checksum
 * touches the whole state, so leave it out of any timing of a resume. */
static void position(const char *how, const void *data, size_t n, bool ok)
{
    if (trace && !access(LAB "frame-verify", F_OK))
        fprintf(stderr, "frame-clock: %s %zu %08lx %s\n", how, n,
                ok ? crc32_z(0, data, n) : 0UL, ok ? "ok" : "refused");
}

bool retro_serialize(void *data, size_t n)
{
    bool ok = REAL(serialize)(data, n);
    position("saved", data, n, ok);
    return ok;
}

bool retro_unserialize(const void *data, size_t n)
{
    bool ok = REAL(unserialize)(data, n);
    position("loaded", data, n, ok);
    return ok;
}

void retro_deinit(void)
{
    if (trace)
        trace->ending = ns(CLOCK_MONOTONIC);
    REAL(deinit)();
    if (trace) {
        trace->ended = ns(CLOCK_MONOTONIC);
        munmap(trace, sizeof(*trace));
        trace = NULL;
    }
}

/* The frontend also opens a core just to ask its name. */
__attribute__((destructor)) static void finish(void)
{
    if (core)
        dlclose(core);
}

#ifndef BIRD_PRESS_CAPTURE
void retro_set_environment(retro_environment_t cb) { REAL(set_environment)(cb); }
void retro_set_input_state(retro_input_state_t cb) { REAL(set_input_state)(cb); }
#endif
void retro_set_audio_sample(retro_audio_sample_t cb) { REAL(set_audio_sample)(cb); }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t cb) { REAL(set_audio_sample_batch)(cb); }
void retro_set_input_poll(retro_input_poll_t cb) { REAL(set_input_poll)(cb); }
unsigned retro_api_version(void) { return REAL(api_version)(); }
void retro_get_system_info(struct retro_system_info *i) { REAL(get_system_info)(i); }
void retro_get_system_av_info(struct retro_system_av_info *i) { REAL(get_system_av_info)(i); }
void retro_set_controller_port_device(unsigned p, unsigned d) { REAL(set_controller_port_device)(p, d); }
void retro_reset(void) { REAL(reset)(); }
size_t retro_serialize_size(void) { return REAL(serialize_size)(); }
void retro_cheat_reset(void) { REAL(cheat_reset)(); }
void retro_cheat_set(unsigned i, bool on, const char *s) { REAL(cheat_set)(i, on, s); }
bool retro_load_game_special(unsigned t, const struct retro_game_info *g, size_t n)
{
    return REAL(load_game_special)(t, g, n);
}
void retro_unload_game(void) { REAL(unload_game)(); }
unsigned retro_get_region(void) { return REAL(get_region)(); }
void *retro_get_memory_data(unsigned i) { return REAL(get_memory_data)(i); }
size_t retro_get_memory_size(unsigned i) { return REAL(get_memory_size)(i); }
