// Lab only. Press to sound: writes a button into the pad's event node and
// times the first changed sample at the speaker. It never goes into SYSTEM.
//
// One file, three programs (docs/AUDIO_SESSION.md, "Press to sound"):
//   press-sound              listens to the default output's monitor, presses
//                            the button and prints one JSON line
//   -DPRESS_CORE -shared     a libretro core, so the whole of RetroArch is
//                            timed: pad driver, run loop, rate control, buffer
//   -DPRESS_SDL              an SDL game: buttons once a frame, sound from the
//                            callback
//
// Both games play a constant level, below zero while no button is held and
// above zero while one is. A constant has no tone, and digital silence is
// neither, so a missing sample shows as a gap. All that can be heard is a
// faint click at each press.
//
// The time is the one PipeWire's driver gives for the sample leaving the
// sound card's buffer. It leaves out the codec and the speaker (under 1 ms).
#define _GNU_SOURCE
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define LEVEL 0.02f
#define NS 1000000000LL

static int64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * NS + t.tv_nsec;
}

static void sleep_until(int64_t ns)
{
    struct timespec t = {ns / NS, ns % NS};
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == EINTR)
        ;
}

/* A game without a screen has nothing to wait for. PRESS_SOUND_HZ stands in
 * for the refresh and PRESS_SOUND_WORK_US for the time one frame takes. Every
 * PRESS_SOUND_MISS frames one takes a whole refresh longer, or K of them as
 * "N:K", which is what a save state or a slow card does to a core. */
static __attribute__((unused)) void next_frame(void)
{
    static int64_t at, period = -1, work, miss, longer = 1, frames;
    if (period < 0) {
        const char *hz = getenv("PRESS_SOUND_HZ"), *us = getenv("PRESS_SOUND_WORK_US");
        period = hz && atof(hz) > 0 ? (int64_t)(NS / atof(hz)) : 0;
        work = us ? atoll(us) * 1000 : 0;
        const char *late = getenv("PRESS_SOUND_MISS"), *by = late ? strchr(late, ':') : NULL;
        miss = late ? atoll(late) : 0;
        longer = by ? atoll(by + 1) : 1;
        at = now_ns();
    }
    if (period) {
        int64_t now = now_ns();
        /* A late frame waits for the next refresh, as a flip does. */
        do
            at += period;
        while (at < now);
        if (miss > 0 && ++frames % miss == 0)
            at += period * longer;
        sleep_until(at);
    }
    if (work)
        for (int64_t end = now_ns() + work; now_ns() < end;)
            ;
}

#if defined(PRESS_CORE)
#include <libretro.h>

static retro_environment_t env;
static retro_video_refresh_t video;
static retro_audio_sample_batch_t audio;
static retro_input_poll_t poll_pad;
static retro_input_state_t pad;
static uint32_t picture[160 * 144];
static unsigned frames, waits;

void retro_set_environment(retro_environment_t f)
{
    bool yes = true;
    (env = f)(RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME, &yes);
}
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { audio = f; }
void retro_set_input_poll(retro_input_poll_t f) { poll_pad = f; }
void retro_set_input_state(retro_input_state_t f) { pad = f; }
void retro_init(void)
{
    enum retro_pixel_format format = RETRO_PIXEL_FORMAT_XRGB8888;
    env(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &format);
}
void retro_deinit(void)
{
    fprintf(stderr, "press-sound core: %u frames, %u held up by a full sound buffer\n", frames, waits);
}
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_set_controller_port_device(unsigned a, unsigned b) { (void)a; (void)b; }
void retro_get_system_info(struct retro_system_info *i)
{
    *i = (struct retro_system_info){"Press to sound", "1", "", false, false};
}
void retro_get_system_av_info(struct retro_system_av_info *i)
{
    i->geometry = (struct retro_game_geometry){160, 144, 160, 144, 0};
    i->timing = (struct retro_system_timing){60, 44100};
}
void retro_reset(void) {}
void retro_run(void)
{
    int16_t sound[735 * 2];
    bool held = false;
    next_frame();
    poll_pad();
    for (unsigned i = 0; i < 16; i++)
        held |= pad(0, RETRO_DEVICE_JOYPAD, 0, i);
    for (unsigned i = 0; i < 735 * 2; i++)
        sound[i] = (int16_t)(held ? LEVEL * 32767 : -LEVEL * 32767);
    for (unsigned i = 0; i < 160 * 144; i++)
        picture[i] = held ? 0xffffff : 0x101010;
    int64_t before = now_ns();
    audio(sound, 735);
    frames++;
    waits += now_ns() - before > 2000000;
    video(picture, 160, 144, 160 * 4);
}
size_t retro_serialize_size(void) { return 0; }
bool retro_serialize(void *p, size_t n) { (void)p; (void)n; return false; }
bool retro_unserialize(const void *p, size_t n) { (void)p; (void)n; return false; }
void retro_cheat_reset(void) {}
void retro_cheat_set(unsigned i, bool on, const char *s) { (void)i; (void)on; (void)s; }
bool retro_load_game(const struct retro_game_info *g) { (void)g; return true; }
bool retro_load_game_special(unsigned t, const struct retro_game_info *g, size_t n)
{
    (void)t; (void)g; (void)n;
    return false;
}
void retro_unload_game(void) {}
unsigned retro_get_region(void) { return RETRO_REGION_NTSC; }
void *retro_get_memory_data(unsigned i) { (void)i; return NULL; }
size_t retro_get_memory_size(unsigned i) { (void)i; return 0; }

#elif defined(PRESS_SDL)
#include <SDL.h>

static SDL_atomic_t held;

static int64_t busy_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec * NS + t.tv_nsec;
}

static void SDLCALL fill(void *data, Uint8 *out, int bytes)
{
    Sint16 level = (Sint16)(SDL_AtomicGet(&held) ? LEVEL * 32767 : -LEVEL * 32767), *s = (Sint16 *)out;
    for (int i = 0; i < bytes / 2; i++)
        s[i] = level;
    /* A game that mixes or decodes here, or an emulated one. */
    int64_t work = bytes / 4 * *(int64_t *)data, begin = busy_ns();
    while (work && busy_ns() - begin < work)
        for (volatile int i = 0; i < 20000; i++)    /* not a storm of system calls */
            ;
}

/* press-sdl [RATE [SAMPLES]]: 0 samples asks for SDL's own default. The
 * callback takes PRESS_SOUND_CALLBACK percent of the time its sound lasts. */
int main(int argc, char **argv)
{
    SDL_AudioSpec want = {.freq = argc > 1 ? atoi(argv[1]) : 48000, .format = AUDIO_S16SYS, .channels = 2,
                          .samples = argc > 2 ? (Uint16)atoi(argv[2]) : 0, .callback = fill}, got;
    const char *load = getenv("PRESS_SOUND_CALLBACK");
    int64_t frame_ns = load ? NS / want.freq * atoi(load) / 100 : 0;
    want.userdata = &frame_ns;
    SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");
    if (!getenv("PRESS_SOUND_HZ"))
        setenv("PRESS_SOUND_HZ", "60", 1);
    if (SDL_Init(SDL_INIT_AUDIO | SDL_INIT_JOYSTICK) < 0) {
        fprintf(stderr, "SDL: %s\n", SDL_GetError());
        return 1;
    }
    for (int i = 0; i < SDL_NumJoysticks(); i++)
        SDL_JoystickOpen(i);
    SDL_AudioDeviceID device = SDL_OpenAudioDevice(NULL, 0, &want, &got, 0);
    if (!device) {
        fprintf(stderr, "SDL: %s\n", SDL_GetError());
        return 1;
    }
    fprintf(stderr, "SDL %s: %d Hz, %d samples (%.1f ms) a callback\n", SDL_GetCurrentAudioDriver(),
            got.freq, got.samples, 1000.0 * got.samples / got.freq);
    SDL_PauseAudioDevice(device, 0);
    for (;;) {
        SDL_Event e;
        next_frame();
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT)
                return 0;
            if (e.type == SDL_JOYBUTTONDOWN || e.type == SDL_JOYBUTTONUP)
                SDL_AtomicSet(&held, e.type == SDL_JOYBUTTONDOWN);
            if (e.type == SDL_JOYDEVICEADDED)
                SDL_JoystickOpen(e.jdevice.which);
        }
    }
}

#else
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <signal.h>
#include <stdatomic.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <pipewire/extensions/metadata.h>
#include <pipewire/pipewire.h>
#include <spa/param/audio/format-utils.h>

#define RATE 48000
#define PULSE (-0.10f)          /* the tool's own mark, to find the monitor's lag */
#define MAX_PRESSES 1000

enum { NOTHING, IDLE, HELD };

static struct spa_io_position *position;    /* the monitor stream's */
static struct spa_io_position *mark_position;
static _Atomic int64_t edge_ns;             /* when the last change reaches the card */
static _Atomic int edge_state = NOTHING;
static _Atomic int64_t mark_at = -1, lag = -1;
static _Atomic bool counting, settled;
/* Written by the sound thread only, read after it stopped. */
static struct {
    int state, zeros, marks;
    uint64_t frames, gap_frames, longest, xrun0, xrun, cycles, seen;
    unsigned gaps, start_gaps, odd;
    int64_t late, least;
    uint32_t quantum_min, quantum_max;
} m;

static void close_gap(void)
{
    if (m.zeros < 16)
        return;
    if (atomic_load(&settled)) {
        m.gaps++;
        m.gap_frames += (uint64_t)m.zeros;
        if ((uint64_t)m.zeros > m.longest)
            m.longest = (uint64_t)m.zeros;
    } else
        m.start_gaps++;
}

static void listen(void *data)
{
    struct pw_stream *stream = *(struct pw_stream **)data;
    struct pw_buffer *b = pw_stream_dequeue_buffer(stream);
    struct spa_io_position *p = position;
    if (!b)
        return;
    struct spa_data *d = &b->buffer->datas[0];
    if (d->data && p) {
        const float *s = SPA_PTROFF(d->data, d->chunk->offset, const float);
        uint32_t n = d->chunk->size / (2 * sizeof(float));
        const struct spa_io_clock *c = &p->clock;
        int64_t behind = atomic_load(&lag);
        for (uint32_t i = 0; i < n; i++) {
            float v = s[2 * i];
            if (v < PULSE / 2) {
                if (behind < 0 && atomic_load(&mark_at) >= 0)
                    atomic_store(&lag, behind = (int64_t)c->position + i - atomic_load(&mark_at));
                continue;
            }
            if (v > -LEVEL / 4 && v < LEVEL / 4) {
                m.zeros++;
                continue;
            }
            if (m.state != NOTHING && atomic_load(&counting))
                close_gap();
            m.zeros = 0;
            int state = v > 0 ? HELD : IDLE;
            if (state != m.state) {
                m.state = state;
                atomic_store(&edge_ns, (int64_t)c->nsec + (c->delay + i - (behind < 0 ? 0 : behind)) * NS / RATE);
                atomic_store(&edge_state, state);
            }
        }
        if (atomic_load(&counting) && atomic_load(&settled)) {
            struct timespec t;
            clock_gettime(CLOCK_MONOTONIC, &t);
            /* What was left in the card's buffer when this cycle had come as
             * far as this program. Below zero the speaker ran dry. */
            int64_t late = t.tv_sec * NS + t.tv_nsec - (int64_t)c->nsec;
            int64_t left = c->delay * NS / RATE - late;
            if (!m.cycles++) {
                m.xrun0 = c->xrun;
                m.least = left;
                m.quantum_min = (uint32_t)c->duration;
            }
            m.xrun = c->xrun;
            m.frames += n;
            m.late = SPA_MAX(m.late, late);
            m.least = SPA_MIN(m.least, left);
            m.quantum_min = SPA_MIN(m.quantum_min, (uint32_t)c->duration);
            m.quantum_max = SPA_MAX(m.quantum_max, (uint32_t)c->duration);
        }
    }
    pw_stream_queue_buffer(stream, b);
}

static void listen_io(void *data, uint32_t id, void *area, uint32_t size)
{
    (void)data;
    if (id == SPA_IO_Position)
        position = size >= sizeof(*position) ? area : NULL;
}

/* Eight samples no game here plays, at a known place in the graph's time. */
static void mark(void *data)
{
    struct pw_stream *stream = *(struct pw_stream **)data;
    struct pw_buffer *b = pw_stream_dequeue_buffer(stream);
    if (!b)
        return;
    struct spa_data *d = &b->buffer->datas[0];
    uint32_t n = d->maxsize / (2 * sizeof(float));
    if (b->requested)
        n = SPA_MIN(n, (uint32_t)b->requested);
    memset(d->data, 0, n * 2 * sizeof(float));
    if (mark_position && m.marks++ == 50) {
        for (int i = 0; i < 16; i++)
            ((float *)d->data)[i] = PULSE;
        atomic_store(&mark_at, (int64_t)mark_position->clock.position);
    }
    *d->chunk = (struct spa_chunk){.stride = 2 * sizeof(float), .size = n * 2 * sizeof(float)};
    pw_stream_queue_buffer(stream, b);
}

static void mark_io(void *data, uint32_t id, void *area, uint32_t size)
{
    (void)data;
    if (id == SPA_IO_Position)
        mark_position = size >= sizeof(*mark_position) ? area : NULL;
}

static struct pw_stream *open_stream(struct pw_core *core, enum spa_direction way, const char *name,
                                     const struct pw_stream_events *events, struct pw_stream **self,
                                     struct spa_hook *hook)
{
    uint8_t space[1024];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(space, sizeof(space));
    struct spa_audio_info_raw format = {.format = SPA_AUDIO_FORMAT_F32, .rate = RATE, .channels = 2,
                                        .position = {SPA_AUDIO_CHANNEL_FL, SPA_AUDIO_CHANNEL_FR}};
    const struct spa_pod *params[] = {spa_format_audio_raw_build(&b, SPA_PARAM_EnumFormat, &format)};
    /* No node.latency: listening must not change the size being measured. */
    struct pw_properties *p = pw_properties_new(PW_KEY_MEDIA_TYPE, "Audio", PW_KEY_NODE_NAME, name,
        PW_KEY_MEDIA_CATEGORY, way == PW_DIRECTION_INPUT ? "Capture" : "Playback", NULL);
    if (way == PW_DIRECTION_INPUT)
        pw_properties_set(p, PW_KEY_STREAM_CAPTURE_SINK, "true");
    struct pw_stream *stream = pw_stream_new(core, name, p);
    pw_stream_add_listener(stream, hook, events, self);
    if (pw_stream_connect(stream, way, PW_ID_ANY, PW_STREAM_FLAG_AUTOCONNECT | PW_STREAM_FLAG_MAP_BUFFERS |
                          PW_STREAM_FLAG_RT_PROCESS, params, 1) < 0) {
        fprintf(stderr, "press-sound: no stream\n");
        exit(1);
    }
    return *self = stream;
}

static int find_pad(const char *name)
{
    char path[300], got[128];
    DIR *dir = opendir("/dev/input");
    struct dirent *e;
    while (dir && (e = readdir(dir))) {
        if (strncmp(e->d_name, "event", 5))
            continue;
        snprintf(path, sizeof(path), "/dev/input/%s", e->d_name);
        int fd = open(path, O_RDWR | O_CLOEXEC);
        if (fd >= 0 && ioctl(fd, EVIOCGNAME(sizeof(got)), got) > 0 && !strcmp(got, name)) {
            closedir(dir);
            return fd;
        }
        if (fd >= 0)
            close(fd);
    }
    fprintf(stderr, "press-sound: no input device named \"%s\"\n", name);
    exit(1);
}

static int64_t press(int fd, int code, int value)
{
    struct input_event e[2] = {{.type = EV_KEY, .code = (uint16_t)code, .value = value}, {.type = EV_SYN}};
    int64_t t = now_ns();
    if (write(fd, e, sizeof(e)) != sizeof(e)) {
        perror("press-sound: button");
        exit(1);
    }
    return t;
}

/* A stand-in pad for a guest. Lives until it is killed. */
static int make_pad(const char *name)
{
    static const int keys[] = {BTN_SOUTH, BTN_EAST, BTN_NORTH, BTN_WEST, BTN_TL, BTN_TR, BTN_SELECT, BTN_START};
    static const int axes[] = {ABS_X, ABS_Y};
    int fd = open("/dev/uinput", O_WRONLY | O_CLOEXEC);
    struct uinput_setup setup = {.id = {.bustype = BUS_VIRTUAL, .vendor = 1, .product = 1}};
    snprintf(setup.name, sizeof(setup.name), "%s", name);
    ioctl(fd, UI_SET_EVBIT, EV_KEY);
    for (size_t i = 0; i < SPA_N_ELEMENTS(keys); i++)
        ioctl(fd, UI_SET_KEYBIT, keys[i]);
    ioctl(fd, UI_SET_EVBIT, EV_ABS);
    for (size_t i = 0; i < SPA_N_ELEMENTS(axes); i++) {
        struct uinput_abs_setup a = {.code = (uint16_t)axes[i], .absinfo = {.minimum = -1000, .maximum = 1000}};
        ioctl(fd, UI_ABS_SETUP, &a);
    }
    if (ioctl(fd, UI_DEV_SETUP, &setup) < 0 || ioctl(fd, UI_DEV_CREATE) < 0) {
        perror("press-sound: uinput");
        return 1;
    }
    for (;;)
        pause();
}

static int ascending(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static bool wait_state(int state, int64_t after, int ms)
{
    for (int64_t end = now_ns() + ms * 1000000LL; now_ns() < end; usleep(1000))
        if (atomic_load(&edge_state) == state && atomic_load(&edge_ns) > after)
            return true;
    return false;
}

static void usage(void)
{
    fprintf(stderr, "press-sound [--presses N] [--settle SECONDS] [--listen SECONDS] [--pad NAME] [--button CODE]\n"
                    "press-sound --make-pad NAME\n");
    exit(2);
}

int main(int argc, char **argv)
{
    const char *name = "H700 Gamepad";
    int presses = 40, settle = 5, extra = 0, button = BTN_SOUTH;
    static double ms[MAX_PRESSES];
    static const struct pw_stream_events listen_events = {
        PW_VERSION_STREAM_EVENTS, .process = listen, .io_changed = listen_io};
    static const struct pw_stream_events mark_events = {
        PW_VERSION_STREAM_EVENTS, .process = mark, .io_changed = mark_io};
    for (int i = 1; i < argc; i += 2) {
        if (i + 1 == argc)
            usage();
        else if (!strcmp(argv[i], "--make-pad"))
            return make_pad(argv[i + 1]);
        else if (!strcmp(argv[i], "--presses"))
            presses = SPA_CLAMP(atoi(argv[i + 1]), 0, MAX_PRESSES);
        else if (!strcmp(argv[i], "--settle"))
            settle = atoi(argv[i + 1]);
        else if (!strcmp(argv[i], "--listen"))
            extra = atoi(argv[i + 1]);
        else if (!strcmp(argv[i], "--pad"))
            name = argv[i + 1];
        else if (!strcmp(argv[i], "--button"))
            button = atoi(argv[i + 1]);
        else
            usage();
    }
    int pad = presses ? find_pad(name) : -1;

    pw_init(NULL, NULL);
    struct pw_thread_loop *loop = pw_thread_loop_new("press-sound", NULL);
    /* Real time, or the card runs dry waiting for this program. */
    struct pw_context *context = pw_context_new(pw_thread_loop_get_loop(loop),
        pw_properties_new(PW_KEY_CONFIG_NAME, "client-rt.conf", NULL), 0);
    pw_thread_loop_start(loop);
    pw_thread_loop_lock(loop);
    struct pw_core *core = pw_context_connect(context, NULL, 0);
    if (!core) {
        fprintf(stderr, "press-sound: PipeWire does not answer\n");
        return 1;
    }
    static struct pw_stream *monitor, *marker;
    static struct spa_hook monitor_hook, marker_hook;
    open_stream(core, PW_DIRECTION_INPUT, "press-sound", &listen_events, &monitor, &monitor_hook);
    pw_thread_loop_unlock(loop);
    atomic_store(&counting, true);
    if (!wait_state(IDLE, 0, 20000)) {
        fprintf(stderr, "press-sound: no test game is playing\n");
        return 1;
    }
    sleep((unsigned)settle);

    pw_thread_loop_lock(loop);
    open_stream(core, PW_DIRECTION_OUTPUT, "press-sound-mark", &mark_events, &marker, &marker_hook);
    pw_thread_loop_unlock(loop);
    for (int i = 0; i < 500 && atomic_load(&lag) < 0; i++)
        usleep(10000);
    pw_thread_loop_lock(loop);
    pw_stream_destroy(marker);
    pw_thread_loop_unlock(loop);
    if (atomic_load(&lag) < 0) {
        fprintf(stderr, "press-sound: the monitor never showed the mark\n");
        return 1;
    }
    usleep(300000);
    atomic_store(&settled, true);

    int missed = 0, n = 0;
    unsigned seed = (unsigned)now_ns();
    int64_t begin = now_ns();
    for (int i = 0; i < presses; i++) {
        /* Any phase of the frame, never a beat with it. */
        usleep((useconds_t)(150000 + rand_r(&seed) % 100000));
        int64_t t = press(pad, button, 1);
        if (wait_state(HELD, t, 1000))
            ms[n++] = (double)(atomic_load(&edge_ns) - t) / 1e6;
        else
            missed++;
        t = press(pad, button, 0);
        wait_state(IDLE, t, 1000);
    }
    sleep((unsigned)extra);
    atomic_store(&counting, false);
    double seconds = (double)(now_ns() - begin) / 1e9;
    pw_thread_loop_stop(loop);
    qsort(ms, (size_t)n, sizeof(*ms), ascending);
    printf("{\"presses\": %d, \"missed\": %d, ", n, missed);
    if (n)
        printf("\"press_to_speaker_ms\": {\"median\": %.1f, \"min\": %.1f, \"max\": %.1f}, ",
               (ms[(n - 1) / 2] + ms[n / 2]) / 2, ms[0], ms[n - 1]);
    printf("\"quantum\": [%u, %u], \"monitor_lag\": %lld, \"seconds\": %.1f, \"gaps\": %u, \"gap_ms\": %.1f, "
           "\"longest_gap_ms\": %.1f, \"start_gaps\": %u, \"card_xrun_ms\": %.1f, \"cycle_ms_max\": %.2f, "
           "\"least_left_ms\": %.2f}\n",
           m.quantum_min, m.quantum_max, (long long)atomic_load(&lag), seconds, m.gaps,
           (double)m.gap_frames * 1000 / RATE, (double)m.longest * 1000 / RATE, m.start_gaps,
           (double)(m.xrun - m.xrun0) * 1000 / RATE, (double)m.late / 1e6, (double)m.least / 1e6);
    return 0;
}
#endif
