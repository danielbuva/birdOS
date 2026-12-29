// SPDX-License-Identifier: GPL-2.0-or-later
// Disposable host-only Flycast fixture. No BIOS or commercial content.
#define _POSIX_C_SOURCE 200809L
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <assert.h>
#include <dlfcn.h>
#include <libretro.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static struct retro_hw_render_callback hw;
static uint64_t batches, samples, audio_hash, nonzero;
static retro_time_t audio_started, first_audio, last_audio, longest_gap;
static void audio_window(void);
static void report_audio(const char *label, uint32_t mark);
static void logger(enum retro_log_level l, const char *f, ...) {
    (void)l;
    va_list a;
    va_start(a, f);
    vfprintf(stderr, f, a);
    va_end(a);
}
static retro_time_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}
static void nap(void) { nanosleep(&(struct timespec){.tv_nsec = 500000000}, NULL); }
static retro_perf_tick_t tick(void) { return now(); }
static uint64_t features(void) { return 0; }
static uintptr_t framebuffer(void) { return 0; }
static retro_proc_address_t proc(const char *name) {
    void *p = (void *)eglGetProcAddress(name);
    return (retro_proc_address_t)(p ? p : dlsym(RTLD_DEFAULT, name));
}
static const char *threads = "disabled", *rumble; /* the options, once they are set */
static bool changed;
static bool waits(unsigned clear, void *unused) {
    (void)clear;
    (void)unused;
    return true;
}
static bool env(unsigned cmd, void *p) {
    switch (cmd) {
    case 3 | 0x800000: /* RETRO_ENVIRONMENT_GET_CLEAR_ALL_THREAD_WAITS_CB, called while the machine's thread ends */
        *(bool (**)(unsigned, void *))p = waits;
        return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)p)->log = logger;
        return true;
    case RETRO_ENVIRONMENT_GET_PERF_INTERFACE: {
        struct retro_perf_callback *q = p;
        memset(q, 0, sizeof(*q));
        q->get_time_usec = now;
        q->get_perf_counter = tick;
        q->get_cpu_features = features;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)p = ".";
        return true;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        *(bool *)p = true;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        *(unsigned *)p = 0;
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = p;
        v->value = NULL;
        if (!strcmp(v->key, "flycast2021_threaded_rendering"))
            v->value = threads;
        else if (!strcmp(v->key, "flycast2021_hle_bios"))
            v->value = "enabled";
        else if (!strcmp(v->key, "flycast2021_enable_dsp"))
            v->value = "disabled";
        else if (!strcmp(v->key, "flycast2021_enable_purupuru"))
            v->value = rumble;
        return v->value != NULL;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)p = changed;
        changed = false;
        return true;
    case RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER:
        *(unsigned *)p = RETRO_HW_CONTEXT_OPENGLES2;
        return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER: {
        struct retro_hw_render_callback *q = p;
        q->get_current_framebuffer = framebuffer;
        q->get_proc_address = proc;
        hw = *q;
        return true;
    }
    default:
        return false;
    }
}
static void video(const void *d, unsigned w, unsigned h, size_t p) {
    (void)d;
    (void)w;
    (void)h;
    (void)p;
}
static void audio_window(void) {
    batches = samples = nonzero = 0;
    audio_hash = 14695981039346656037ULL;
    audio_started = now();
    first_audio = last_audio = longest_gap = 0;
}
static size_t batch(const int16_t *d, size_t n) {
    retro_time_t t = now();
    if (!batches)
        first_audio = t - audio_started;
    else if (t - last_audio > longest_gap)
        longest_gap = t - last_audio;
    last_audio = t;
    ++batches;
    samples += n;
    for (size_t i = 0; i < 2 * n; i++) {
        uint16_t v = (uint16_t)d[i];
        nonzero += (v != 0);
        audio_hash = (audio_hash ^ (v & 255)) * 1099511628211ULL;
        audio_hash = (audio_hash ^ (v >> 8)) * 1099511628211ULL;
    }
    return n;
}
static void sample(int16_t a, int16_t b) {
    int16_t pair[2] = {a, b};
    batch(pair, 1);
}
static void report_audio(const char *label, uint32_t mark) {
    printf("%s mark=%u batches=%llu samples=%llu pcm=%016llx nonzero=%llu host_first_us=%lld "
           "host_gap_us=%lld\n",
           label, mark, (unsigned long long)batches, (unsigned long long)samples,
           (unsigned long long)audio_hash, (unsigned long long)nonzero, (long long)first_audio,
           (long long)longest_gap);
    fflush(stdout);
}
static void poll_(void) {}
static int16_t input(unsigned p, unsigned d, unsigned i, unsigned id) {
    (void)p;
    (void)d;
    (void)i;
    (void)id;
    return 0;
}
#ifdef STATE_SIZE
enum { KNOWN = 64 };
/* The least size that is taken is a state with an empty list. 0: it wrote past one of the sizes. */
static size_t least_size(__typeof__(&retro_serialize) serialize, unsigned char *b, size_t most) {
    size_t least = 0;
    while (most - least > 1) {
        size_t half = least + (most - least) / 2;
        memset(b + half, 0xa5, KNOWN);
        bool ok = serialize(b, half);
        for (size_t i = 0; i < KNOWN; i++)
            if (b[half + i] != 0xa5) {
                printf("WRONG - wrote past %zu\n", half);
                return 0;
            }
        if (ok)
            most = half;
        else
            least = half;
    }
    return most;
}
#endif
int main(int argc, char **argv) {
    assert(argc == 3 || argc == 4);
    if (argc == 4) {
        threads = "enabled";
        alarm(60); /* a stop that is lost would wait for ever */
    }
    EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint m, n, k;
    if (display == EGL_NO_DISPLAY || !eglInitialize(display, &m, &n)) {
        fprintf(stderr, "EGL unavailable\n");
        return 77;
    }
    assert(eglBindAPI(EGL_OPENGL_ES_API));
    EGLint attrs[] = {EGL_SURFACE_TYPE,
                      EGL_PBUFFER_BIT,
                      EGL_RENDERABLE_TYPE,
                      EGL_OPENGL_ES2_BIT,
                      EGL_RED_SIZE,
                      8,
                      EGL_GREEN_SIZE,
                      8,
                      EGL_BLUE_SIZE,
                      8,
                      EGL_ALPHA_SIZE,
                      8,
                      EGL_DEPTH_SIZE,
                      24,
                      EGL_NONE};
    EGLConfig cfg;
    assert(eglChooseConfig(display, attrs, &cfg, 1, &k) && k);
    EGLint pa[] = {EGL_WIDTH, 640, EGL_HEIGHT, 480, EGL_NONE},
           ca[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
    EGLSurface surface = eglCreatePbufferSurface(display, cfg, pa);
    EGLContext ctx = eglCreateContext(display, cfg, EGL_NO_CONTEXT, ca);
    assert(surface != EGL_NO_SURFACE && ctx != EGL_NO_CONTEXT &&
           eglMakeCurrent(display, surface, surface, ctx));
    fprintf(stderr, "EGL renderer: %s\n", glGetString(GL_RENDERER));
    void *h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        fprintf(stderr, "dlopen: %s\n", dlerror());
        return 1;
    }
#define SYM(name)                                                                                  \
    __typeof__(&retro_##name) name = (void *)dlsym(h, "retro_" #name);                             \
    assert(name)
    SYM(set_environment);
    SYM(set_video_refresh);
    SYM(set_audio_sample);
    SYM(set_audio_sample_batch);
    SYM(set_input_poll);
    SYM(set_input_state);
    SYM(init);
    SYM(load_game);
    SYM(run);
    SYM(serialize_size);
    SYM(serialize);
    SYM(unserialize);
    SYM(get_memory_data);
    SYM(get_memory_size);
    SYM(unload_game);
    SYM(deinit);
    SYM(get_system_av_info);
    set_environment(env);
    set_video_refresh(video);
    set_audio_sample(sample);
    set_audio_sample_batch(batch);
    set_input_poll(poll_);
    set_input_state(input);
    init();
    struct retro_game_info game = {.path = argv[2]};
    if (!load_game(&game)) {
        fprintf(stderr, "fixture load refused\n");
        return 1;
    }
    if (hw.context_reset)
        hw.context_reset();
    struct retro_system_av_info av = {0};
    get_system_av_info(&av);
    uint32_t *ram = get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    assert(ram && get_memory_size(RETRO_MEMORY_SYSTEM_RAM) > 0x20004);
#ifdef STATE_SIZE
    /* check-flycast-state-size.py */
    int bad = 0;
#define CHECK(ok, ...) (printf((ok) ? "ok - " : "WRONG - "), printf(__VA_ARGS__), puts(""), bad += !(ok))
#define ASK(what) do { ram[0x20004 / 4] = (what); for (int i = 0; i < 8; i++) run(); assert(!ram[0x20004 / 4]); } while (0)
#define PAST(b, n) ({ size_t past = 0; for (size_t i = 0; i < KNOWN; i++) if ((b)[(n) + i] != 0xa5) past = i + 1; past; })
    if (argc == 4) {
        /* The machine in a thread of its own, and a program that draws nothing. The menu is open while run isn't called. */
        volatile uint32_t *clock = &ram[0x20000 / 4];
#define STANDS() ({ nap(); uint32_t was = *clock; nap(); *clock == was; })
        run();
        if (*argv[3] == 's') {
            while (!*clock)
                run();
            CHECK(STANDS(), "nobody calls run: the machine stands");
            size_t size = serialize_size();
            void *kept = malloc(size);
            CHECK(serialize(kept, size) && STANDS(), "a save from there");
            CHECK(unserialize(kept, size) && STANDS(), "a load from there");
            uint32_t was = *clock;
            run();
            CHECK(*clock != was, "and it goes on");
            assert(serialize(kept, size));
            free(kept);
        }
        unload_game();
        CHECK(true, "closed right after %s", *argv[3] == 's' ? "a save" : "the first run");
        return bad != 0;
    }
    for (int i = 0; i < 30; i++)
        run();
    assert(ram[0x20000 / 4]);
    const size_t none = serialize_size(), room = none + (4 << 20);
    unsigned char *a = malloc(room), *b = malloc(room);
    ASK(1);
    memset(a, 0xa5, room);
    bool ok = serialize(a, none);
    CHECK(ok && !PAST(a, none), "size asked without a list, saved with one: %zu bytes past %zu", PAST(a, none), none);
    CHECK(unserialize(a, none), "that state loads");
    ASK(1000);
    const size_t len = serialize_size();
    memset(a, 0xa5, room);
    CHECK(serialize(a, len) && !PAST(a, len), "a list of 32000 bytes: %zu bytes past %zu", PAST(a, len), len);
    CHECK(unserialize(a, len) && serialize_size() == len, "the list is there again");
    memset(b, 0xa5, room);
    size_t found = 0, differ = 0;
    assert(serialize(b, len));
    for (size_t i = 0, held = 0; i + 32 <= len && !found; held && b[i + 3] == 0x80 ? (i += 32) : (i++, held = 0)) {
        static const unsigned char block[32] = {0, 0, 0, 0x80};
        held = memcmp(b + i, block, 32) ? 0 : held + 1;
        found = held == 1000;
    }
    for (size_t i = 0; i < len; i++)
        differ += a[i] != b[i];
    /* The scheduler works out its next stop anew after a load. */
    CHECK(found && differ < 32, "saved again it holds the whole list, and %zu other bytes", differ);
    size_t most = least_size(serialize, b, len);
    if (!most)
        return 1;
    memset(b, 0xa5, room);
    CHECK(serialize(b, most) && most < len && !PAST(b, most), "short form: %zu of %zu", most, len);
    CHECK(unserialize(b, most), "the short form loads");
    ASK(1000);
    uint32_t count = ram[0x20000 / 4];
    for (int i = 0; i < 30; i++)
        run();
    CHECK(ram[0x20000 / 4] != count, "and goes on");
    CHECK(unserialize(b, most - 8), "without its last 8 bytes it loads");
    for (int i = 0; i < 30; i++)
        run();
    count = ram[0x20000 / 4];
    CHECK(!unserialize(b, most - 9) && !unserialize(b, most - 100), "without 9 or 100 it doesn't");
    CHECK(ram[0x20000 / 4] == count, "and the machine is as it was");
    /* A state of other devices than those plugged in now: rumble for a memory card, and a controller in port 2. */
    SYM(set_controller_port_device);
    /* Both ways, for a loaded state brings its devices and the core only acts on a change. */
#define PLUG(shake, second)                                                                        \
    for (int way = 1; way >= 0; way--) {                                                           \
        rumble = (shake) != way ? "enabled" : "disabled";                                          \
        changed = true;                                                                            \
        set_controller_port_device(1, (second) != way ? RETRO_DEVICE_JOYPAD : RETRO_DEVICE_NONE);  \
        for (int k = 0; k < 60; k++)                                                               \
            run();                                                                                 \
    }
    for (int i = 0; i < 4; i++) {
        bool port = i > 1, was = i & 1;
        PLUG(!port && was, port && was);
        ASK(1);
        size_t shortest = least_size(serialize, b, serialize_size());
        assert(shortest && serialize(b, shortest));
        PLUG(!port && !was, port && !was);
        count = ram[0x20000 / 4];
        ok = least_size(serialize, a, serialize_size()) != shortest && unserialize(b, shortest);
        uint32_t back = ram[0x20000 / 4];
        for (int k = 0; k < 30; k++)
            run();
        CHECK(ok && back < count && ram[0x20000 / 4] != back, "%s %s when saved, not so now: loads and goes on",
              port ? "controller 2" : "rumble", was ? "on" : "off");
        PLUG(!port && !was, port && !was);
        CHECK(unserialize(b, shortest - 8), "without its last 8 bytes too");
        PLUG(!port && !was, port && !was);
        CHECK(!unserialize(b, shortest - 9) && !unserialize(b, shortest - 100), "without 9 or 100 it doesn't");
        CHECK(unserialize(b, shortest), "and a whole one loads after that");
    }
    free(a);
    free(b);
    unload_game();
    deinit();
    return bad != 0;
#else
    audio_window();
    for (int i = 0; i < 8; i++)
        run();
    uint32_t mark = ram[0x20000 / 4];
    uint16_t *code = (uint16_t *)((uint8_t *)ram + 0x11000);
    uint16_t original = *code;
    report_audio("original", mark);
    assert(mark);
    size_t len = serialize_size();
    assert(len);
    void *save = malloc(len), *changed = malloc(len);
    assert(save && changed && serialize(save, len));
    ram[0x20004 / 4] = 1;
    for (int i = 0; i < 8; i++)
        run();
    assert(ram[0x20004 / 4] == 2 && *code != original);
    uint16_t replacement = *code;
    uint32_t later = ram[0x20000 / 4];
    assert(later != mark && serialize(changed, len));
    audio_window();
    assert(unserialize(save, len));
    assert(ram[0x20000 / 4] == mark && *code == original);
    for (int i = 0; i < 120; i++)
        run();
    report_audio("restored A/resumed", ram[0x20000 / 4]);
    assert(ram[0x20000 / 4] != mark && *code == original);
    audio_window();
    assert(unserialize(changed, len));
    assert(ram[0x20000 / 4] == later && *code == replacement);
    for (int i = 0; i < 120; i++)
        run();
    report_audio("restored B/resumed", ram[0x20000 / 4]);
    assert(ram[0x20000 / 4] != later && *code == replacement);
    audio_window();
    for (int i = 0; i < 120; i++)
        run();
    report_audio("warm no-load", ram[0x20000 / 4]);
    free(save);
    free(changed);
    unload_game();
    deinit();
    return 0;
#endif
}
