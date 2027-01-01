// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. The least a libretro core needs to play without a screen, a
 * speaker or a person: shared by line-probe.c and core-race.c. The pad is a
 * script, so that two runs of a game are the same run. */
#ifndef AHEAD_CORE_H
#define AHEAD_CORE_H

#include <dlfcn.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "play-libretro.h"

/* What the patches in patches/ add to a core. Rows first to first+count-1 of
 * the NEXT picture it shows are final. count 0: what it handed over for that
 * picture does not hold, take the finished picture. */
typedef void (*bird_line_t)(unsigned first, unsigned count, const void *pixels, unsigned width, size_t pitch);

static struct ahead_core {
    void (*init)(void);
    void (*deinit)(void);
    void (*run)(void);
    bool (*load_game)(const struct retro_game_info *);
    void (*unload_game)(void);
    void (*get_system_info)(struct retro_system_info *);
    void (*get_system_av_info)(struct retro_system_av_info *);
    void (*set_environment)(retro_environment_t);
    void (*set_video_refresh)(retro_video_refresh_t);
    void (*set_audio_sample)(retro_audio_sample_t);
    void (*set_audio_sample_batch)(retro_audio_sample_batch_t);
    void (*set_input_poll)(retro_input_poll_t);
    void (*set_input_state)(retro_input_state_t);
    void (*set_controller_port_device)(unsigned, unsigned);
    void (*set_line)(bird_line_t);              /* NULL: a core without the patch */
    void (*set_strip)(unsigned);
    struct retro_system_info info;
    struct retro_system_av_info av;
    enum retro_pixel_format format;
} core = { .format = RETRO_PIXEL_FORMAT_0RGB1555 };

static const char *core_options;                /* key=value,key=value */
static retro_environment_t core_environment_override; /* optional lab callback */
static unsigned core_frame, core_press_every, core_pressed;
static void (*core_pad_asked)(void);            /* the core reads the pad */

static unsigned core_pixel_bytes(void)
{
    return core.format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
}

static const char *core_option(const char *key)
{
    static char value[128];
    size_t n = strlen(key);
    for (const char *p = core_options; p && *p; p = strchr(p, ',') ? strchr(p, ',') + 1 : NULL)
        if (!strncmp(p, key, n) && p[n] == '=') {
            size_t len = strcspn(p + n + 1, ",");
            if (len >= sizeof(value))
                len = sizeof(value) - 1;
            memcpy(value, p + n + 1, len);
            value[len] = 0;
            return value;
        }
    return NULL;
}

static void core_log(enum retro_log_level level, const char *text, ...)
{
    if (level < RETRO_LOG_WARN || !getenv("AHEAD_CORE_LOG"))
        return;
    va_list more;
    va_start(more, text);
    vfprintf(stderr, text, more);
    va_end(more);
}

static bool core_environment(unsigned command, void *data)
{
    switch (command) {
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        core.format = *(enum retro_pixel_format *)data;
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = getenv("AHEAD_CORE_DIR") ? getenv("AHEAD_CORE_DIR") : "/tmp";
        return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)data)->log = core_log;
        return true;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = data;
        v->value = core_option(v->key);
        return v->value != NULL;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)data = false;
        return true;
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_VARIABLES:
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_SUBSYSTEM_INFO:
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
    case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
    case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS:
    case RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS:
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
        return true;
    default:
        return false;
    }
}

static void core_poll(void)
{
}

/* A pad that changes every core_press_every frames: a direction, two buttons
 * in turn, Start now and then. */
static int16_t core_pad(unsigned port, unsigned device, unsigned index, unsigned id)
{
    (void)index;
    if (core_pad_asked)
        core_pad_asked();
    if (port || device != RETRO_DEVICE_JOYPAD)
        return 0;
    unsigned bits = 0;
    if (core_press_every) {
        unsigned step = core_frame / core_press_every;
        static const unsigned way[4] = { RETRO_DEVICE_ID_JOYPAD_RIGHT, RETRO_DEVICE_ID_JOYPAD_DOWN,
                                         RETRO_DEVICE_ID_JOYPAD_LEFT, RETRO_DEVICE_ID_JOYPAD_UP };
        bits |= 1u << way[step % 4];
        if (step % 3 == 1)
            bits |= 1u << RETRO_DEVICE_ID_JOYPAD_B;
        if (step % 5 == 2)
            bits |= 1u << RETRO_DEVICE_ID_JOYPAD_A;
        if (step % 7 == 3)
            bits |= 1u << RETRO_DEVICE_ID_JOYPAD_START;
    }
    core_pressed += bits != 0;
    return id == RETRO_DEVICE_ID_JOYPAD_MASK ? (int16_t)bits : (int16_t)(bits >> id & 1);
}

/* A core may print to standard output by itself (Snes9x names its memory
 * map there), and a program's result is one line that a script reads. So
 * what anybody prints goes to standard error from core_load() on, until
 * core_result() gives standard output back for that one line. */
static int core_out = -1;

static void core_quiet(void)
{
    fflush(stdout);
    if (core_out < 0 && (core_out = dup(STDOUT_FILENO)) >= 0)
        dup2(STDERR_FILENO, STDOUT_FILENO);
}

static void core_result(void)
{
    fflush(stdout);
    if (core_out >= 0) {
        dup2(core_out, STDOUT_FILENO);
        close(core_out);
        core_out = -1;
    }
}

/* Loads the core and the game. NULL, or what went wrong. */
static const char *core_load(const char *core_path, const char *game_path, unsigned strip,
                             retro_video_refresh_t video, retro_audio_sample_t sample,
                             retro_audio_sample_batch_t batch)
{
    static const struct { const char *name; size_t at; } wanted[] = {
#define WANT(field) { "retro_" #field, offsetof(struct ahead_core, field) }
        WANT(init), WANT(deinit), WANT(run), WANT(load_game), WANT(unload_game), WANT(get_system_info),
        WANT(get_system_av_info), WANT(set_environment), WANT(set_video_refresh), WANT(set_audio_sample),
        WANT(set_audio_sample_batch), WANT(set_input_poll), WANT(set_input_state),
        WANT(set_controller_port_device),
#undef WANT
    };
    core_quiet();
    void *lib = dlopen(core_path, RTLD_NOW | RTLD_LOCAL);
    if (!lib)
        return dlerror();
    for (size_t i = 0; i < sizeof(wanted) / sizeof(*wanted); i++) {
        void *p = dlsym(lib, wanted[i].name);
        if (!p)
            return wanted[i].name;
        memcpy((char *)&core + wanted[i].at, &p, sizeof(p));
    }
    void *line = dlsym(lib, "retro_set_bird_line"), *strips = dlsym(lib, "retro_set_bird_strip");
    memcpy(&core.set_line, &line, sizeof(line));
    memcpy(&core.set_strip, &strips, sizeof(strips));
    if (core.set_strip)
        core.set_strip(strip);

    core.set_environment(core_environment_override ? core_environment_override : core_environment);
    core.set_video_refresh(video);
    core.set_audio_sample(sample);
    core.set_audio_sample_batch(batch);
    core.set_input_poll(core_poll);
    core.set_input_state(core_pad);
    core.init();
    core.get_system_info(&core.info);

    struct retro_game_info game = { .path = game_path };
    FILE *f = fopen(game_path, "rb");
    if (!f)
        return "can't read the game";
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    rewind(f);
    void *bytes = malloc(size > 0 ? (size_t)size : 1);
    if (!bytes || fread(bytes, 1, (size_t)size, f) != (size_t)size)
        return "can't read the game";
    fclose(f);
    if (!core.info.need_fullpath) {
        game.data = bytes;
        game.size = (size_t)size;
    }
    if (!core.load_game(&game))
        return "the core refused the game";
    core.set_controller_port_device(0, RETRO_DEVICE_JOYPAD);
    core.get_system_av_info(&core.av);
    return NULL;
}

#endif
