/* SPDX-License-Identifier: GPL-2.0-or-later */
/* One emulator and one game without a frontend, for check-positions-kept.py.
 *
 *   check-positions-core CORE GAME FOLDER OPTIONS STEP...
 *
 * FOLDER is the BIOS folder and the save folder, OPTIONS a file with key = "value" lines or -.
 * Steps, in order:
 *   run N            N pictures, with buttons pressed now and then
 *   save FILE        the position
 *   load FILE        prints "loaded" or "refused"
 *   keep FILE        the in-game save
 *   bring FILE       puts it in, as the frontend does before the first picture
 *   watch N FILE     N pictures with the same buttons each time: a line for each with its sum,
 *                    then the last one as 48 x 36 dots, then the sums of both memories */
#define _GNU_SOURCE
#include "../../apps/player/play-libretro.h"
#ifndef NO_GL /* emulators that draw themselves need none */
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#endif
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>

/* What play-libretro.h leaves out, from the same libretro.h. */
#define RETRO_ENVIRONMENT_GET_LIBRETRO_PATH 19
#define RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK 21
#define RETRO_ENVIRONMENT_SET_AUDIO_CALLBACK 22
#define RETRO_ENVIRONMENT_GET_PERF_INTERFACE 28
#define RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY 30
#define RETRO_ENVIRONMENT_GET_CLEAR_ALL_THREAD_WAITS_CB (3 | 0x800000)
#define RETRO_ENVIRONMENT_SET_HW_SHARED_CONTEXT (44 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER 56
#define RETRO_HW_FRAME_BUFFER_VALID ((void *)-1)
#define RETRO_MEMORY_SYSTEM_RAM 2
typedef void (*retro_proc_address_t)(void);
struct retro_hw_render_callback {
    int context_type;
    void (*context_reset)(void);
    uintptr_t (*get_current_framebuffer)(void);
    retro_proc_address_t (*get_proc_address)(const char *name);
    bool depth, stencil, bottom_left_origin;
    unsigned version_major, version_minor;
    bool cache_context;
    void (*context_destroy)(void);
    bool debug_context;
};
struct retro_frame_time_callback { void (*callback)(int64_t usec); int64_t reference; };
struct retro_audio_callback { void (*callback)(void); void (*set_state)(bool enabled); };
struct retro_perf_counter;
struct retro_perf_callback {
    int64_t (*get_time_usec)(void);
    uint64_t (*get_cpu_features)(void);
    uint64_t (*get_perf_counter)(void);
    void (*perf_register)(struct retro_perf_counter *);
    void (*perf_start)(struct retro_perf_counter *);
    void (*perf_stop)(struct retro_perf_counter *);
    void (*perf_log)(void);
};

static struct {
    void (*set_environment)(retro_environment_t), (*set_video)(retro_video_refresh_t);
    void (*set_audio)(retro_audio_sample_t), (*set_batch)(retro_audio_sample_batch_t);
    void (*set_poll)(retro_input_poll_t), (*set_state)(retro_input_state_t);
    void (*init)(void), (*run)(void), (*info)(struct retro_system_info *), (*av)(struct retro_system_av_info *);
    void (*port)(unsigned, unsigned);
    bool (*load_game)(const struct retro_game_info *);
    size_t (*size)(void), (*memory_size)(unsigned);
    bool (*save)(void *, size_t), (*load)(const void *, size_t);
    void *(*memory)(unsigned);
} core;

static const char *folder, *core_path;
static char *wanted;          /* the options file */
static struct { char *key, *value; } option[2048];
static unsigned options, picture;
static uint32_t sum;
static uint8_t dots[36][48][3];
static enum retro_pixel_format format = RETRO_PIXEL_FORMAT_0RGB1555;
static struct retro_hw_render_callback hw;
static struct retro_frame_time_callback frame_time;
static struct retro_audio_callback audio;
static unsigned framebuffer;
#ifndef NO_GL
static unsigned wide, high;
#endif
static bool loud;

static _Noreturn void die(const char *what) {
    fprintf(stderr, "check-positions-core: %s\n", what);
    _exit(2);
}
static void logger(enum retro_log_level level, const char *text, ...) {
    va_list list;
    if (!loud && level < RETRO_LOG_ERROR) return;
    va_start(list, text);
    vfprintf(stderr, text, list);
    va_end(list);
}
static int64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}
static uint64_t ticks(void) { return (uint64_t)now(); }
static uint64_t features(void) { return 0; }
static void counter(struct retro_perf_counter *unused) { (void)unused; }
static void nothing(void) {}
static bool waits(unsigned clear, void *unused) { (void)clear; (void)unused; return true; }
static bool rumble(unsigned port, enum retro_rumble_effect effect, uint16_t strength) {
    (void)port; (void)effect; (void)strength;
    return true;
}
static uintptr_t current_framebuffer(void) { return framebuffer; }

/* ---- Options: what the file says, else the core's own ---- */

static const char *from_file(const char *key) {
    static char value[256];
    size_t n = strlen(key);
    for (const char *line = wanted; line && *line; line = strchr(line, '\n') ? strchr(line, '\n') + 1 : NULL) {
        const char *at = line + n, *end;
        if (strncmp(line, key, n)) continue;
        at += strspn(at, " ");
        if (*at != '=') continue;
        at += 1 + strspn(at + 1, " \"");
        end = at + strcspn(at, "\"\n");
        snprintf(value, sizeof(value), "%.*s", (int)(end - at), at);
        return value;
    }
    return NULL;
}
static void take_option(const char *key, const char *usual) {
    const char *own = from_file(key);
    if (!usual || options == sizeof(option) / sizeof(*option)) return;
    option[options].key = strdup(key);
    option[options++].value = strdup(own ? own : usual);
}
static void take_v1(const struct retro_core_option_definition *d) {
    for (; d && d->key; d++) take_option(d->key, d->default_value ? d->default_value : d->values[0].value);
}
static void take_v2(const struct retro_core_options_v2 *all) {
    const struct retro_core_option_v2_definition *d = all ? all->definitions : NULL;
    for (; d && d->key; d++) take_option(d->key, d->default_value ? d->default_value : d->values[0].value);
}
static void take_old(const struct retro_variable *v) {
    for (; v->key; v++) {
        const char *first = strstr(v->value, "; ");
        char one[256];
        if (!first) continue;
        snprintf(one, sizeof(one), "%.*s", (int)strcspn(first + 2, "|"), first + 2);
        take_option(v->key, one);
    }
}

/* ---- OpenGL ES without a display ---- */

#ifndef NO_GL
static retro_proc_address_t address(const char *name) {
    void *p = (void *)eglGetProcAddress(name);
    return (retro_proc_address_t)(p ? p : dlsym(RTLD_DEFAULT, name));
}
static void open_gl(void) {
    static const EGLint config[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_RED_SIZE, 8,
                                    EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_DEPTH_SIZE, 24, EGL_STENCIL_SIZE, 8, EGL_NONE};
    static const EGLint context[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE}, surface[] = {EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE};
    struct retro_system_av_info av = {0};
    EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLConfig chosen;
    EGLContext made;
    EGLSurface buffer;
    EGLint count = 0;
    GLuint texture, depth;
    if (!eglInitialize(display, NULL, NULL) || !eglChooseConfig(display, config, &chosen, 1, &count) || !count)
        die("no OpenGL ES here (EGL_PLATFORM=surfaceless?)");
    eglBindAPI(EGL_OPENGL_ES_API);
    made = eglCreateContext(display, chosen, EGL_NO_CONTEXT, context);
    buffer = eglCreatePbufferSurface(display, chosen, surface);
    if (!eglMakeCurrent(display, buffer, buffer, made)) die("no OpenGL ES context");
    core.av(&av);
    wide = av.geometry.max_width;
    high = av.geometry.max_height;
    glGenTextures(1, &texture);
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)wide, (GLsizei)high, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glGenRenderbuffers(1, &depth);
    glBindRenderbuffer(GL_RENDERBUFFER, depth);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, (GLsizei)wide, (GLsizei)high);
    glGenFramebuffers(1, &framebuffer);
    glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, depth);
    glBindTexture(GL_TEXTURE_2D, 0);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) die("no framebuffer");
    hw.context_reset();
}
static void read_picture(unsigned w, unsigned h, uint8_t *raw) {
    glBindFramebuffer(GL_FRAMEBUFFER, framebuffer);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glPixelStorei(GL_PACK_ROW_LENGTH, 0);
    glBindBuffer(GL_PIXEL_PACK_BUFFER, 0);
    glReadPixels(0, 0, (GLsizei)w, (GLsizei)h, GL_RGBA, GL_UNSIGNED_BYTE, raw);
}
#else
static retro_proc_address_t address(const char *name) { (void)name; return NULL; }
static void open_gl(void) { die("built without OpenGL ES"); }
static void read_picture(unsigned w, unsigned h, uint8_t *raw) { memset(raw, 0, (size_t)w * h * 4); }
#endif

/* ---- What a core asks ---- */

static bool environment(unsigned command, void *data) {
    switch (command) {
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        if (data) *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_GET_OVERSCAN:
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
    case RETRO_ENVIRONMENT_GET_FASTFORWARDING:
        *(bool *)data = false;
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = folder;
        return true;
    case RETRO_ENVIRONMENT_GET_LIBRETRO_PATH:
        *(const char **)data = core_path;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        format = *(enum retro_pixel_format *)data;
        return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)data)->log = logger;
        return true;
    case RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE:
        ((struct retro_rumble_interface *)data)->set_rumble_state = rumble;
        return true;
    case RETRO_ENVIRONMENT_GET_PERF_INTERFACE:
        *(struct retro_perf_callback *)data =
            (struct retro_perf_callback){now, features, ticks, counter, counter, counter, nothing};
        return true;
    case RETRO_ENVIRONMENT_GET_LANGUAGE:
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:
        *(unsigned *)data = 0;
        return true;
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        *(int *)data = 3;
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        *(unsigned *)data = 2;
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES: take_old(data); return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS: take_v1(data); return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL: take_v1(((struct retro_core_options_intl *)data)->us); return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2: take_v2(data); return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL: take_v2(((struct retro_core_options_v2_intl *)data)->us); return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = data;
        v->value = NULL;
        for (unsigned i = 0; i < options; i++)
            if (!strcmp(option[i].key, v->key)) v->value = option[i].value;
        return v->value != NULL;
    }
    case RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK:
        frame_time = *(struct retro_frame_time_callback *)data;
        return true;
    case RETRO_ENVIRONMENT_SET_AUDIO_CALLBACK:
        audio = *(struct retro_audio_callback *)data;
        return true;
    case RETRO_ENVIRONMENT_GET_CLEAR_ALL_THREAD_WAITS_CB:
        *(bool (**)(unsigned, void *))data = waits;
        return true;
    case RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER:
        *(unsigned *)data = 2; /* OpenGL ES 2, as on the handheld */
        return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER:
        if (((struct retro_hw_render_callback *)data)->context_type != 2 &&
            ((struct retro_hw_render_callback *)data)->context_type != 4 &&
            ((struct retro_hw_render_callback *)data)->context_type != 5) return false;
        ((struct retro_hw_render_callback *)data)->get_current_framebuffer = current_framebuffer;
        ((struct retro_hw_render_callback *)data)->get_proc_address = address;
        hw = *(struct retro_hw_render_callback *)data;
        return true;
    case RETRO_ENVIRONMENT_SHUTDOWN: die("the emulator ended by itself");
    case RETRO_ENVIRONMENT_SET_HW_SHARED_CONTEXT:
    case RETRO_ENVIRONMENT_SET_MESSAGE:
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
    case RETRO_ENVIRONMENT_SET_SUBSYSTEM_INFO:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
    case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS:
    case RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS:
        return true;
    }
    return false;
}

static void shrink(const uint8_t *rgb, unsigned w, unsigned h, bool upside) {
    for (unsigned y = 0; y < 36; y++)
        for (unsigned x = 0; x < 48; x++) {
            unsigned x0 = x * w / 48, x1 = (x + 1) * w / 48, y0 = y * h / 36, y1 = (y + 1) * h / 36, n = 0, all[3] = {0};
            if (x1 == x0) x1++;
            if (y1 == y0) y1++;
            for (unsigned b = y0; b < y1; b++)
                for (unsigned a = x0; a < x1; a++, n++)
                    for (unsigned c = 0; c < 3; c++) all[c] += rgb[((upside ? h - 1 - b : b) * w + a) * 3 + c];
            for (unsigned c = 0; c < 3; c++) dots[y][x][c] = (uint8_t)(all[c] / n);
        }
}
static void video(const void *data, unsigned w, unsigned h, size_t pitch) {
    static uint8_t *rgb, *raw;
    static size_t room;
    if (!data || !w || !h) return; /* the last picture again */
    if (room < (size_t)w * h) {
        room = (size_t)w * h;
        rgb = realloc(rgb, room * 3);
        raw = realloc(raw, room * 4);
        if (!rgb || !raw) die("memory");
    }
    if (data == RETRO_HW_FRAME_BUFFER_VALID) {
        read_picture(w, h, raw);
        for (size_t i = 0; i < (size_t)w * h; i++) memcpy(rgb + i * 3, raw + i * 4, 3);
    } else
        for (unsigned y = 0; y < h; y++)
            for (unsigned x = 0; x < w; x++) {
                const uint8_t *row = (const uint8_t *)data + y * pitch;
                uint8_t *to = rgb + ((size_t)y * w + x) * 3;
                if (format == RETRO_PIXEL_FORMAT_XRGB8888) {
                    uint32_t p = ((const uint32_t *)(const void *)row)[x];
                    to[0] = (uint8_t)(p >> 16), to[1] = (uint8_t)(p >> 8), to[2] = (uint8_t)p;
                } else {
                    uint16_t p = ((const uint16_t *)(const void *)row)[x];
                    unsigned green = format == RETRO_PIXEL_FORMAT_RGB565 ? p >> 3 & 252 : p >> 2 & 248;
                    to[0] = (uint8_t)(format == RETRO_PIXEL_FORMAT_RGB565 ? p >> 8 & 248 : p >> 7 & 248);
                    to[1] = (uint8_t)green, to[2] = (uint8_t)(p << 3);
                }
            }
    sum = (uint32_t)crc32(crc32(0, (const Bytef *)&w, sizeof(w)), rgb, w * h * 3);
    shrink(rgb, w, h, data == RETRO_HW_FRAME_BUFFER_VALID && hw.bottom_left_origin);
}
static void sample(int16_t left, int16_t right) { (void)left; (void)right; }
static size_t batch(const int16_t *data, size_t frames) { (void)data; return frames; }
/* Start and A now and then, to get past title screens, and the pad to the right in between. */
static int16_t pressed(unsigned id) {
    unsigned n = picture % 180;
    return (id == RETRO_DEVICE_ID_JOYPAD_START && n < 8) || (id == RETRO_DEVICE_ID_JOYPAD_A && n >= 60 && n < 68) ||
           (id == RETRO_DEVICE_ID_JOYPAD_RIGHT && n >= 100 && n < 140);
}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id) {
    int16_t all = 0;
    (void)index;
    if (port || (device & 255) != RETRO_DEVICE_JOYPAD) return 0;
    if (id != RETRO_DEVICE_ID_JOYPAD_MASK) return pressed(id);
    for (unsigned i = 0; i < 16; i++) all |= (int16_t)(pressed(i) << i);
    return all;
}

/* ---- Files and steps ---- */

static void *read_file(const char *path, size_t *size) {
    FILE *file = fopen(path, "rb");
    char *data;
    long n;
    if (!file || fseek(file, 0, SEEK_END) || (n = ftell(file)) < 0) return NULL;
    rewind(file);
    data = calloc(1, (size_t)n + 1);
    if (!data || fread(data, 1, (size_t)n, file) != (size_t)n) die(path);
    fclose(file);
    *size = (size_t)n;
    return data;
}
static void write_file(const char *path, const void *data, size_t size) {
    FILE *file = fopen(path, "wb");
    if (!file || fwrite(data, 1, size, file) != size || fclose(file)) die(path);
}
static void one(void) {
    if (frame_time.callback) frame_time.callback(frame_time.reference);
    core.run();
    if (audio.callback) audio.callback();
    picture++;
}
static uint32_t memory_sum(unsigned id) {
    const void *data = core.memory(id);
    size_t size = data ? core.memory_size(id) : 0;
    return size ? (uint32_t)crc32(0, data, (uInt)size) : 0;
}
static void watch(unsigned count, const char *path) {
    FILE *file = fopen(path, "w");
    if (!file) die(path);
    picture = 0;
    for (unsigned i = 0; i < count; i++) {
        one();
        fprintf(file, "%08x\n", sum);
    }
    fprintf(file, "dots ");
    for (unsigned i = 0; i < sizeof(dots); i++) fprintf(file, "%02x", ((uint8_t *)dots)[i]);
    fprintf(file, "\nmemory %08x\nsave %08x\n", memory_sum(RETRO_MEMORY_SYSTEM_RAM), memory_sum(RETRO_MEMORY_SAVE_RAM));
    fclose(file);
}
static void step(char **at) {
    size_t size = 0, held;
    void *data, *save;
    if (!strcmp(at[0], "save")) {
        size = core.size();
        if (!size || !(data = calloc(1, size + 4096))) die("the emulator has no positions");
        memset((char *)data + size, 0xa5, 4096);
        if (!core.save(data, size)) die("the emulator didn't save");
        for (unsigned i = 0; i < 4096; i++)
            if (((uint8_t *)data)[size + i] != 0xa5) die("the position is longer than its size");
        write_file(at[1], data, size);
        printf("saved %zu\n", size);
        free(data);
    } else if (!strcmp(at[0], "load")) {
        if (!(data = read_file(at[1], &size))) die(at[1]);
        puts(core.load(data, size) ? "loaded" : "refused");
        free(data);
    } else if (!strcmp(at[0], "keep")) {
        save = core.memory(RETRO_MEMORY_SAVE_RAM);
        held = save ? core.memory_size(RETRO_MEMORY_SAVE_RAM) : 0;
        write_file(at[1], held ? save : "", held);
    } else if (!strcmp(at[0], "bring")) {
        save = core.memory(RETRO_MEMORY_SAVE_RAM);
        held = save ? core.memory_size(RETRO_MEMORY_SAVE_RAM) : 0;
        if (!(data = read_file(at[1], &size))) die(at[1]);
        if (held && size) memcpy(save, data, size < held ? size : held);
        free(data);
    } else
        die(at[0]);
    fflush(stdout);
}

#define FIND(field, name) (*(void **)&core.field = dlsym(library, "retro_" name))

int main(int argc, char **argv) {
    struct retro_system_info info = {0};
    struct retro_game_info game = {0};
    void *library;
    size_t size;
    if (argc < 5) die("CORE GAME FOLDER OPTIONS STEP...");
    loud = getenv("LOUD") != NULL;
    core_path = argv[1];
    folder = argv[3];
    if (strcmp(argv[4], "-") && !(wanted = read_file(argv[4], &size))) die(argv[4]);
    if (!(library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL))) die(dlerror());
    if (!FIND(set_environment, "set_environment") || !FIND(set_video, "set_video_refresh") || !FIND(set_audio, "set_audio_sample") ||
        !FIND(set_batch, "set_audio_sample_batch") || !FIND(set_poll, "set_input_poll") || !FIND(set_state, "set_input_state") ||
        !FIND(init, "init") || !FIND(run, "run") || !FIND(info, "get_system_info") || !FIND(av, "get_system_av_info") ||
        !FIND(port, "set_controller_port_device") || !FIND(load_game, "load_game") || !FIND(size, "serialize_size") ||
        !FIND(save, "serialize") || !FIND(load, "unserialize") || !FIND(memory, "get_memory_data") ||
        !FIND(memory_size, "get_memory_size"))
        die("not an emulator");
    core.set_environment(environment);
    core.init();
    core.set_video(video);
    core.set_audio(sample);
    core.set_batch(batch);
    core.set_poll(nothing);
    core.set_state(input);
    core.info(&info);
    game.path = argv[2];
    if (!info.need_fullpath && !(game.data = read_file(argv[2], &game.size))) die(argv[2]);
    if (!core.load_game(&game)) die("the game doesn't open");
    if (hw.context_reset) open_gl();
    core.port(0, RETRO_DEVICE_JOYPAD);
    if (audio.set_state) audio.set_state(true);
    for (int i = 5; i + 1 < argc; i += 2)
        if (!strcmp(argv[i], "run"))
            for (int n = atoi(argv[i + 1]); n; n--) one();
        else if (!strcmp(argv[i], "watch") && i + 2 < argc)
            watch((unsigned)atoi(argv[i + 1]), argv[i + 2]), i++;
        else
            step(argv + i);
    /* Some emulators don't survive their own end without a frontend. What was asked for is done. */
    fflush(NULL);
    _exit(0);
}
