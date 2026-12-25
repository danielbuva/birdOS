/* Runs a core that draws with the GPU, without a screen, and keeps its picture every so often.
 *
 *   cc -O2 -I TREE/libretro-common/include tools/cloud/frames.c -o frames -lEGL -ldl
 *   frames CORE.so GAME FOLDER RUNS EVERY [press=FROM-TO:BUTTON,...] [option=value ...]
 *
 * Every EVERY runs the next new picture goes to FOLDER/<run>.ppm. A run is one retro_run(), so
 * two cores or two renderers can be compared at the same moment of the game. press= holds
 * buttons of the RetroPad (libretro.h, RETRO_DEVICE_ID_JOYPAD_*). Options not named get the
 * core's own first choice, as in RetroArch. Saves go to FOLDER. Mesa's processor renderer is enough:
 * EGL_PLATFORM=surfaceless. Used by check-games.py. */
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <dlfcn.h>
#include <libretro.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define FAIL(...) do { fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); exit(1); } while (0)

static struct { char key[96], value[96]; } options[512];
static int option_count;
static const char *folder, *press;
static long now, every, due;
static struct retro_hw_render_callback hw;
static unsigned frame, color, depth;

/* The few calls of OpenGL this needs, from the same place the core gets its own. */
#define GL(result, name, ...) static result (*name)(__VA_ARGS__);
#define CALLS \
    GL(void, glGenFramebuffers, int, unsigned *) GL(void, glBindFramebuffer, unsigned, unsigned) \
    GL(void, glGenRenderbuffers, int, unsigned *) GL(void, glBindRenderbuffer, unsigned, unsigned) \
    GL(void, glRenderbufferStorage, unsigned, unsigned, int, int) \
    GL(void, glFramebufferRenderbuffer, unsigned, unsigned, unsigned, unsigned) \
    GL(void, glReadPixels, int, int, int, int, unsigned, unsigned, void *) \
    GL(void, glPixelStorei, unsigned, int) GL(void, glBindBuffer, unsigned, unsigned)
CALLS
#undef GL

static void set(const char *key, const char *value, size_t length, int again)
{
    int at;
    for (at = 0; at < option_count && strcmp(options[at].key, key); at++) {}
    if (at < option_count && !again)
        return;
    if (at == 512)
        FAIL("too many options");
    snprintf(options[at].key, sizeof options[at].key, "%s", key);
    snprintf(options[at].value, sizeof options[at].value, "%.*s", (int)length, value);
    option_count += at == option_count;
}

static void say(enum retro_log_level level, const char *text, ...)
{
    static int lines;
    va_list rest;
    if (level < RETRO_LOG_INFO || lines++ > 500) /* a core in trouble can say the same for ever */
        return;
    va_start(rest, text);
    vfprintf(stderr, text, rest);
    va_end(rest);
}

static uintptr_t current(void) { return frame; }
static retro_proc_address_t address(const char *name) { return (retro_proc_address_t)eglGetProcAddress(name); }

static bool environment(unsigned what, void *data)
{
    switch (what) {
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)data)->log = say;
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES: /* "what it is; first|second" */
        for (const struct retro_variable *one = data; one->key; one++) {
            const char *value = one->value ? strstr(one->value, "; ") : NULL;
            if (value)
                set(one->key, value + 2, strcspn(value + 2, "|"), 0);
        }
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *one = data;
        one->value = NULL;
        for (int at = 0; at < option_count; at++)
            if (!strcmp(options[at].key, one->key))
                one->value = options[at].value;
        return one->value != NULL;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)data = false;
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = folder;
        return true;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER:
        if (((struct retro_hw_render_callback *)data)->context_type == RETRO_HW_CONTEXT_VULKAN)
            return false;
        ((struct retro_hw_render_callback *)data)->get_current_framebuffer = current;
        ((struct retro_hw_render_callback *)data)->get_proc_address = address;
        hw = *(struct retro_hw_render_callback *)data;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        return *(enum retro_pixel_format *)data == RETRO_PIXEL_FORMAT_XRGB8888;
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_HW_SHARED_CONTEXT:
        return true;
    default:
        return false;
    }
}

static void context(unsigned width, unsigned height)
{
    int es = hw.context_type == RETRO_HW_CONTEXT_OPENGLES2 || hw.context_type == RETRO_HW_CONTEXT_OPENGLES3 ||
             hw.context_type == RETRO_HW_CONTEXT_OPENGLES_VERSION;
    int major = hw.context_type == RETRO_HW_CONTEXT_OPENGLES2 ? 2 : hw.context_type == RETRO_HW_CONTEXT_OPENGLES3 ? 3 : (int)hw.version_major;
    int plain = hw.context_type == RETRO_HW_CONTEXT_OPENGL;
    const EGLint config_wants[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE,
                                   es ? EGL_OPENGL_ES2_BIT : EGL_OPENGL_BIT, EGL_NONE};
    const EGLint context_wants[] = {plain ? EGL_NONE : EGL_CONTEXT_MAJOR_VERSION, major,
                                    EGL_CONTEXT_MINOR_VERSION, es && major < 3 ? 0 : (int)hw.version_minor, EGL_NONE};
    PFNEGLGETPLATFORMDISPLAYEXTPROC get = (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    EGLDisplay display = get ? get(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL) : eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLConfig config;
    EGLContext made;
    EGLint count;

    if (!eglInitialize(display, NULL, NULL) || !eglBindAPI(es ? EGL_OPENGL_ES_API : EGL_OPENGL_API) ||
        !eglChooseConfig(display, config_wants, &config, 1, &count) || !count ||
        (made = eglCreateContext(display, config, EGL_NO_CONTEXT, context_wants)) == EGL_NO_CONTEXT ||
        !eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, made))
        FAIL("no OpenGL%s %d.%u: EGL error %x", es ? " ES" : "", major, hw.version_minor, eglGetError());
#define GL(result, name, ...) if (!(name = (void *)eglGetProcAddress(#name))) FAIL("no " #name);
    CALLS
#undef GL
    glGenFramebuffers(1, &frame);
    glBindFramebuffer(0x8D40, frame);
    glGenRenderbuffers(1, &color);
    glBindRenderbuffer(0x8D41, color);
    glRenderbufferStorage(0x8D41, 0x8058, width, height);                 /* RGBA8 */
    glFramebufferRenderbuffer(0x8D40, 0x8CE0, 0x8D41, color);
    if (hw.depth) {
        glGenRenderbuffers(1, &depth);
        glBindRenderbuffer(0x8D41, depth);
        glRenderbufferStorage(0x8D41, 0x88F0, width, height);             /* DEPTH24_STENCIL8 */
        glFramebufferRenderbuffer(0x8D40, 0x8D00, 0x8D41, depth);
        if (hw.stencil)
            glFramebufferRenderbuffer(0x8D40, 0x8D20, 0x8D41, depth);
    }
    glBindRenderbuffer(0x8D41, 0);
    hw.context_reset();
}

static void picture(const void *data, unsigned width, unsigned height, size_t pitch)
{
    static unsigned char *pixels;
    static size_t room;
    char name[4096];
    FILE *out;

    if (!data || now < due)
        return;
    if ((size_t)width * height * 7 > room) {
        room = (size_t)width * height * 7;
        if (!(pixels = realloc(pixels, room)))
            FAIL("no memory");
    }
    if (data == RETRO_HW_FRAME_BUFFER_VALID) {
        glBindBuffer(0x88EB, 0);                                          /* PIXEL_PACK_BUFFER */
        glPixelStorei(0x0D05, 4);
        glBindFramebuffer(0x8CA8, frame);                                 /* READ_FRAMEBUFFER */
        glReadPixels(0, 0, width, height, 0x1908, 0x1401, pixels);
    }
    unsigned char *to = pixels + (size_t)width * height * 4;
    for (unsigned y = 0; y < height; y++) {
        const unsigned char *from = data == RETRO_HW_FRAME_BUFFER_VALID
            ? pixels + (size_t)(hw.bottom_left_origin ? height - 1 - y : y) * width * 4 : (const unsigned char *)data + y * pitch;
        int blue = data != RETRO_HW_FRAME_BUFFER_VALID;
        for (unsigned x = 0; x < width; x++, from += 4, to += 3) {
            to[0] = from[blue ? 2 : 0];
            to[1] = from[1];
            to[2] = from[blue ? 0 : 2];
        }
    }
    snprintf(name, sizeof name, "%s/%06ld.ppm", folder, due);
    if (!(out = fopen(name, "wb")) || fprintf(out, "P6\n%u %u\n255\n", width, height) < 0 ||
        fwrite(pixels + (size_t)width * height * 4, 3, (size_t)width * height, out) != (size_t)width * height || fclose(out))
        FAIL("can't write %s", name);
    while (due <= now)
        due += every;
}

static void sound(int16_t left, int16_t right) { (void)left; (void)right; }
static size_t sounds(const int16_t *data, size_t count) { (void)data; return count; }
static void poll_buttons(void) {}

static int16_t button(unsigned port, unsigned device, unsigned index, unsigned id)
{
    long from, to;
    unsigned which;
    int length;
    (void)index;
    if (port || device != RETRO_DEVICE_JOYPAD)
        return 0;
    for (const char *at = press; at && sscanf(at, "%ld-%ld:%u%n", &from, &to, &which, &length) == 3; at += length + (at[length] == ','))
        if (now >= from && now <= to && which == id)
            return 1;
    return 0;
}

int main(int count, char **word)
{
    struct retro_game_info game = {0};
    struct retro_system_av_info about;
    struct retro_system_info wants = {0};
    struct timespec start, end;
    void *core;
    FILE *in;
    long runs, size;

    if (count < 6)
        FAIL("frames CORE.so GAME FOLDER RUNS EVERY [press=FROM-TO:BUTTON,...] [option=value ...]");
    folder = word[3];
    runs = atol(word[4]);
    every = due = atol(word[5]);
    for (int at = 6; at < count; at++) {
        char *value = strchr(word[at], '=');
        if (!value)
            FAIL("not an option: %s", word[at]);
        *value++ = 0;
        if (!strcmp(word[at], "press"))
            press = value;
        else
            set(word[at], value, strlen(value), 1);
    }
    if (every < 1 || !(core = dlopen(word[1], RTLD_NOW | RTLD_LOCAL)))
        FAIL("%s", every < 1 ? "EVERY starts at 1" : dlerror());
#define TAKE(name) __typeof__(&retro_##name) name = (__typeof__(&retro_##name))dlsym(core, "retro_" #name); if (!name) FAIL("no retro_" #name);
    TAKE(set_environment) TAKE(get_system_info) TAKE(set_video_refresh) TAKE(set_audio_sample) TAKE(set_audio_sample_batch) TAKE(set_input_poll)
    TAKE(set_input_state) TAKE(init) TAKE(load_game) TAKE(get_system_av_info) TAKE(run)
#undef TAKE
    get_system_info(&wants);
    game.path = word[2];
    if (!wants.need_fullpath) {                                           /* a disc is read by the core */
        if (!(in = fopen(word[2], "rb")) || fseek(in, 0, SEEK_END) || (size = ftell(in)) < 1 || fseek(in, 0, SEEK_SET) ||
            !(game.data = malloc(size)) || fread((void *)game.data, 1, size, in) != (size_t)size)
            FAIL("can't read %s", word[2]);
        game.size = size;
    }
    set_environment(environment);
    set_video_refresh(picture);
    set_audio_sample(sound);
    set_audio_sample_batch(sounds);
    set_input_poll(poll_buttons);
    set_input_state(button);
    init();
    if (!load_game(&game))
        FAIL("the core doesn't take %s", word[2]);
    get_system_av_info(&about);
    if (hw.context_reset)
        context(about.geometry.max_width, about.geometry.max_height);
    clock_gettime(CLOCK_MONOTONIC, &start);
    for (now = 1; now <= runs; now++)
        run();
    clock_gettime(CLOCK_MONOTONIC, &end);
    printf("%ld runs in %.1f s, %.2f a second in the game's own time\n", runs,
           end.tv_sec - start.tv_sec + (end.tv_nsec - start.tv_nsec) / 1e9, about.timing.fps);
    /* The process ends here. The core isn't taken down: this looks at pictures, not at leaving. */
    fflush(NULL);
    _exit(0);
}
