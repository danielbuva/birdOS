// SPDX-License-Identifier: GPL-2.0-or-later
// Use cycles.c for a whole window or ahead/line-count.c for individual frames.
// Use exactly the settings and buttons of compare.c, without copying output.
#define BIRD_CORE_CALLBACKS
#include "../core-probe.c"
#include "pad.h"

time_t time(time_t *t)
{
    if (t) *t = 1000000000;
    return 1000000000;
}

static bool setup(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_SHUTDOWN:
        CHECK(0 && "unexpected shutdown");
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        if (data) *(int *)data = RETRO_AV_ENABLE_AUDIO | RETRO_AV_ENABLE_VIDEO;
        return true;
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:
        if (data) *(int *)data = RETRO_SAVESTATE_CONTEXT_NORMAL;
        return true;
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
        return true;
    default:
        return environment(command, data);
    }
}

static void single(int16_t l, int16_t r)
{
    (void)l;
    (void)r;
    ++samples;
}

static void poll_pad(void) {}

static int16_t read_pad(unsigned port, unsigned device, unsigned index, unsigned id)
{
    if (port || (device & RETRO_DEVICE_MASK) != RETRO_DEVICE_JOYPAD || index) return 0;
    uint16_t buttons = light_pad(frame);
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return (int16_t)buttons;
    return id < 16 ? (buttons >> id) & 1 : 0;
}

static unsigned count(const char *s)
{
    char *end;
    unsigned long n = strtoul(s, &end, 10);
    CHECK(*s && !*end && n <= 1000000);
    return (unsigned)n;
}

// The lab's line counter records the running instruction total at this
// unused Linux system call. Keep the loop and the next frame number outside.
static inline void mark(unsigned tag, unsigned index)
{
    register long x0 __asm__("x0") = tag;
    register long x1 __asm__("x1") = index;
    register long x8 __asm__("x8") = 1000;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x8) : "memory", "cc");
}

static unsigned callbacks;

static void picture(const void *data, unsigned width, unsigned height, size_t pitch)
{
    ++callbacks;
    refresh(data, width, height, pitch);
}

static bool waiting;

static void first(const void *data, unsigned width, unsigned height, size_t pitch)
{
    // A request to repeat the previous picture cannot be the first picture.
    if (waiting && data && width && height && data != RETRO_HW_FRAME_BUFFER_VALID) {
        __asm__ volatile("hint #42" ::: "memory");
        mark(4, frame);
        waiting = false;
    }
    refresh(data, width, height, pitch);
}

int main(int argc, char **argv)
{
    CHECK(argc == 5);
    bool each = !strcmp(argv[3], "each");
    bool start = !strcmp(argv[3], "start");
    unsigned warm = (each || start) ? 0 : count(argv[3]), n = count(argv[4]);
    CHECK(n);
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
#define LOAD(fn) __typeof__(&retro_##fn) fn = dlsym(lib, "retro_" #fn); CHECK(fn)
    LOAD(api_version); LOAD(get_system_info); LOAD(set_environment);
    LOAD(set_video_refresh); LOAD(set_audio_sample); LOAD(set_audio_sample_batch);
    LOAD(set_input_poll); LOAD(set_input_state); LOAD(init); LOAD(deinit);
    LOAD(load_game); LOAD(get_system_av_info); LOAD(run); LOAD(unload_game);
    CHECK(api_version() == RETRO_API_VERSION);
    struct retro_system_info info = {0};
    get_system_info(&info);
    provide_defaults = true;
    set_environment(setup);
    set_video_refresh(start ? first : each ? picture : refresh);
    set_audio_sample(single);
    set_audio_sample_batch(batch);
    set_input_poll(poll_pad);
    set_input_state(read_pad);
    init();
    struct retro_game_info game = {.path = argv[2]};
    if (start) mark(1, 0);
    if (!info.need_fullpath) game.data = read_file(game.path, &game.size);
    if (start) {
        waiting = true;
        mark(2, 0);
        __asm__ volatile("hint #42" ::: "memory");
    }
    CHECK(load_game(&game));
    if (waiting) mark(3, 0);
    struct retro_system_av_info av = {0};
    get_system_av_info(&av);
    if (start) {
        for (frame = 0; waiting && frame < n; ++frame) run_frame(run);
        CHECK(!waiting && pixels);
        printf("First picture at call %u, %" PRIu64 " pixels\n", frame, pixels);
    } else {
        for (frame = 0; frame < warm; ++frame) run_frame(run);
        samples = pixels = 0;
        if (each) {
            for (; frame < n; ++frame) {
                callbacks = 0;
                mark(1, frame);
                run_frame(run);
                mark(2, frame);
                CHECK(callbacks == 1);
            }
        } else {
            __asm__ volatile("hint #42" ::: "memory");
            for (; frame < warm + n; ++frame) run_frame(run);
            __asm__ volatile("hint #42" ::: "memory");
        }
        CHECK(pixels && samples);
        printf("%u frames, %" PRIu64 " pixels, %" PRIu64 " stereo pairs\n", n, pixels, samples);
    }
    unload_game();
    deinit();
    clear_defaults();
    free((void *)game.data);
    // Leave the library mapped so the plugin can resolve every address on exit.
    return 0;
}
