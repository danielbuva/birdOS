// SPDX-License-Identifier: GPL-3.0-or-later
/* The emulator core and what it may ask the small player: its options (the files
 * RetroArch saves them in), its game, its messages. What the player can't give is
 * answered with no, and core.unfit when RetroArch has to take the game. */
#ifndef PLAY_CORE_H
#define PLAY_CORE_H
#include <dlfcn.h>
#include <stdarg.h>
#include "play-files.h"
#include "play-libretro.h"

struct option { char *key, *value; };
struct options { struct option *of; unsigned count; };

static struct {
    void *lib;
    struct retro_system_info info;
    struct retro_system_av_info av;
    enum retro_pixel_format format;
    struct options saved, now;      /* in the person's file, and as the core has them */
    struct retro_game_info_ext ext;
    const struct retro_system_content_info_override *kinds;
    const char *system, *saves;
    unsigned language;
    bool options_changed, shape_changed, unfit, closed, fast;
    void (*set_environment)(retro_environment_t);
    void (*set_video_refresh)(retro_video_refresh_t);
    void (*set_audio_sample)(retro_audio_sample_t);
    void (*set_audio_sample_batch)(retro_audio_sample_batch_t);
    void (*set_input_poll)(retro_input_poll_t);
    void (*set_input_state)(retro_input_state_t);
    void (*init)(void), (*deinit)(void), (*reset)(void), (*run)(void), (*unload_game)(void);
    void (*get_system_info)(struct retro_system_info *);
    void (*get_system_av_info)(struct retro_system_av_info *);
    void (*set_controller_port_device)(unsigned, unsigned);
    bool (*load_game)(const struct retro_game_info *);
    size_t (*serialize_size)(void), (*get_memory_size)(unsigned);
    bool (*serialize)(void *, size_t), (*unserialize)(const void *, size_t);
    void *(*get_memory_data)(unsigned);
    unsigned (*api_version)(void);
} core;

static void play_say(const char *text, unsigned ms);
static bool pad_rumble(unsigned port, enum retro_rumble_effect effect, uint16_t strength);

/* ---- Options ---- */

static const char *option_get(const struct options *list, const char *key)
{
    for (unsigned i = 0; i < list->count; i++)
        if (!strcmp(list->of[i].key, key))
            return list->of[i].value;
    return NULL;
}

static void option_set(struct options *list, const char *key, const char *value)
{
    struct option *more;
    for (unsigned i = 0; i < list->count; i++)
        if (!strcmp(list->of[i].key, key)) {
            char *copy = strdup(value);
            if (copy) {
                free(list->of[i].value);
                list->of[i].value = copy;
            }
            return;
        }
    if (!(more = realloc(list->of, (list->count + 1) * sizeof(*more))))
        return;
    list->of = more;
    more += list->count;
    if ((more->key = strdup(key)) && (more->value = strdup(value)))
        list->count++;
}

/* key = "value", one a line. */
static bool options_read(const char *path)
{
    int64_t size;
    char *text = (char *)read_file(path, &size), *next = text;
    for (char *line; text && (line = strsep(&next, "\n"));) {
        char *equals = strchr(line, '='), *key = line + strspn(line, " \t"), *end, *value;
        if (!equals || *key == '#')
            continue;
        value = equals + 1 + strspn(equals + 1, " \t\"");
        *equals = 0;
        key[strcspn(key, " \t")] = 0;
        end = value + strcspn(value, "\"\r");
        *end = 0;
        if (*key && !option_get(&core.saved, key))      /* the first one counts */
            option_set(&core.saved, key, value);
    }
    free(text);
    return text != NULL;
}

/* One file, as in RetroArch: the game's, else its folder's, else the core's. */
static void options_find(const char *config, const char *folder, const char *stem)
{
    const char *const names[] = { stem, folder, core.info.library_name };
    char path[4096];
    for (unsigned i = 0; i < 3; i++)
        if ((size_t)snprintf(path, sizeof(path), "%s/config/%s/%s.opt", config, core.info.library_name, names[i]) < sizeof(path) &&
            options_read(path))
            return;
    snprintf(path, sizeof(path), "%s/retroarch-core-options.cfg", config);
    options_read(path);
}

static void option_offer(const char *key, const struct retro_core_option_value *values, const char *usual)
{
    const char *saved = option_get(&core.saved, key), *use = NULL;
    for (unsigned i = 0; i < RETRO_NUM_CORE_OPTION_VALUES_MAX && values[i].value; i++) {
        if (saved && !strcmp(values[i].value, saved)) {
            use = saved;
            break;
        }
        if (!use && (!usual || !strcmp(values[i].value, usual)))
            use = values[i].value;
    }
    if (use || values[0].value)
        option_set(&core.now, key, use ? use : values[0].value);
}

/* "What it is; usual|other|other" */
static void option_offer_old(const struct retro_variable *v)
{
    struct retro_core_option_value values[RETRO_NUM_CORE_OPTION_VALUES_MAX] = {{0}};
    char *copy = v->value ? strdup(v->value) : NULL, *at = copy ? strchr(copy, ';') : NULL, *one;
    if (at) {
        at += 1 + strspn(at + 1, " ");
        for (unsigned i = 0; i < RETRO_NUM_CORE_OPTION_VALUES_MAX - 1 && (one = strsep(&at, "|")); i++)
            values[i].value = one;
        if (values[0].value)
            option_offer(v->key, values, NULL);
    }
    free(copy);
}

static void option_offer_v2(const struct retro_core_options_v2 *list)
{
    for (const struct retro_core_option_v2_definition *d = list ? list->definitions : NULL; d && d->key; d++)
        option_offer(d->key, d->values, d->default_value);
}

static void option_offer_v1(const struct retro_core_option_definition *d)
{
    for (; d && d->key; d++)
        option_offer(d->key, d->values, d->default_value);
}

/* ---- What a core may ask ---- */

__attribute__((format(printf, 2, 3))) static void core_log(enum retro_log_level level, const char *format, ...)
{
    va_list args;
    if (level < RETRO_LOG_WARN || level > RETRO_LOG_ERROR)
        return;
    va_start(args, format);
    vfprintf(stderr, format, args);
    va_end(args);
}

static bool environment(unsigned command, void *data)
{
    /* Capability probes and withdrawals may have no payload. In
     * particular, Genesis Plus GX unsets its disc interface. Never
     * promise an output structure or an interface we do not supply. */
    if (!data) {
        switch (command) {
        case RETRO_ENVIRONMENT_SHUTDOWN:
            core.closed = true;
            return true;
        case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:
        case RETRO_ENVIRONMENT_SET_VARIABLE:
        case RETRO_ENVIRONMENT_SET_VARIABLES:
        case RETRO_ENVIRONMENT_SET_CORE_OPTIONS:
        case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2:
        case RETRO_ENVIRONMENT_SET_CONTENT_INFO_OVERRIDE:
        case RETRO_ENVIRONMENT_SET_SUBSYSTEM_INFO:
        case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
        case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
        case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS:
            return true;
        default:
            return false;
        }
    }
    switch (command) {
    case RETRO_ENVIRONMENT_GET_OVERSCAN:            /* video_crop_overscan */
        *(bool *)data = false;
        return true;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        *(bool *)data = true;
        return true;
    case RETRO_ENVIRONMENT_SET_MESSAGE:
        play_say(((struct retro_message *)data)->msg, ((struct retro_message *)data)->frames * 1000 / 60);
        return true;
    case RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION:
        *(unsigned *)data = 1;
        return true;
    case RETRO_ENVIRONMENT_SET_MESSAGE_EXT: {
        const struct retro_message_ext *m = data;
        if (m->target == 2)     /* the log alone */
            core_log(m->level, "%s\n", m->msg);
        else
            play_say(m->msg, m->duration);
        return true;
    }
    case RETRO_ENVIRONMENT_SHUTDOWN:
        core.closed = true;
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
        *(const char **)data = core.system;
        return core.system != NULL;
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char **)data = core.saves;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        if (*(enum retro_pixel_format *)data > RETRO_PIXEL_FORMAT_RGB565)
            return false;
        core.format = *(enum retro_pixel_format *)data;
        return true;
    case RETRO_ENVIRONMENT_SET_HW_RENDER:
        core.unfit = true;
        return false;
    case RETRO_ENVIRONMENT_SET_ROTATION:
        if (*(unsigned *)data & 3)
            core.unfit = true;
        return !(*(unsigned *)data & 3);
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = data;
        v->value = v->key ? option_get(&core.now, v->key) : NULL;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)data = core.options_changed;
        core.options_changed = false;
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
        *(unsigned *)data = 2;
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        for (const struct retro_variable *v = data; v->key; v++)
            option_offer_old(v);
        return true;
    case RETRO_ENVIRONMENT_SET_VARIABLE: {
        const struct retro_variable *v = data;
        if (v->key && v->value) {
            if (!option_get(&core.now, v->key))
                return false;
            option_set(&core.now, v->key, v->value);
            core.options_changed = true;
        }
        return true;
    }
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS:
        option_offer_v1(data);
        return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL:
        option_offer_v1(((struct retro_core_options_intl *)data)->us);
        return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2:
        option_offer_v2(data);
        return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL:
        option_offer_v2(((struct retro_core_options_v2_intl *)data)->us);
        return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)data)->log = core_log;
        return true;
    case RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE:
        ((struct retro_rumble_interface *)data)->set_rumble_state = pad_rumble;
        return true;
    case RETRO_ENVIRONMENT_GET_INPUT_DEVICE_CAPABILITIES:
        *(uint64_t *)data = 1u << RETRO_DEVICE_JOYPAD | 1u << RETRO_DEVICE_ANALOG;
        return true;
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
        core.av = *(struct retro_system_av_info *)data;
        core.shape_changed = true;
        return true;
    case RETRO_ENVIRONMENT_SET_GEOMETRY: {
        /* It can't change the largest size, only the one in use. */
        const struct retro_game_geometry *g = data;
        core.av.geometry.base_width = g->base_width;
        core.av.geometry.base_height = g->base_height;
        core.av.geometry.aspect_ratio = g->aspect_ratio;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_LANGUAGE:
        *(unsigned *)data = core.language;
        return true;
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        *(int *)data = 3;       /* both wanted, no shortcut in a state */
        return true;
    case RETRO_ENVIRONMENT_GET_SAVESTATE_CONTEXT:
        *(int *)data = 0;
        return true;
    case RETRO_ENVIRONMENT_GET_FASTFORWARDING:
        *(bool *)data = core.fast;
        return true;
    case RETRO_ENVIRONMENT_SET_CONTENT_INFO_OVERRIDE:
        core.kinds = data;
        return true;
    case RETRO_ENVIRONMENT_GET_GAME_INFO_EXT:
        if (!core.ext.full_path)
            return false;
        *(const struct retro_game_info_ext **)data = &core.ext;
        return true;
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_SUBSYSTEM_INFO:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
    case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS:
    case RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY:
        return true;
    default:
        return false;
    }
}

/* ---- Opening it ---- */

static bool core_open(const char *path)
{
    if (!(core.lib = dlopen(path, RTLD_LAZY | RTLD_LOCAL))) {
        fprintf(stderr, "%s\n", dlerror());
        return false;
    }
#define CORE(name) if (!(*(void **)&core.name = dlsym(core.lib, "retro_" #name))) return false;
    CORE(set_environment) CORE(set_video_refresh) CORE(set_audio_sample) CORE(set_audio_sample_batch)
    CORE(set_input_poll) CORE(set_input_state) CORE(init) CORE(deinit) CORE(reset) CORE(run) CORE(unload_game)
    CORE(get_system_info) CORE(get_system_av_info) CORE(set_controller_port_device) CORE(load_game)
    CORE(serialize_size) CORE(serialize) CORE(unserialize) CORE(get_memory_data) CORE(get_memory_size)
    CORE(api_version)
#undef CORE
    core.get_system_info(&core.info);
    return core.api_version() == RETRO_API_VERSION && core.info.library_name && *core.info.library_name;
}

/* false with core.unfit unset is a game this core refuses, which RetroArch would refuse
 * too. Every string and the memory of a game that stays live to the end. */
static bool core_load(const char *path)
{
    static char full[8192], dir[4096], stem[4096], inside[1024], ending[16];
    struct retro_game_info game = {0};
    const char *slash = strrchr(path, '/');
    bool zipped = !strcasecmp(ending_of(path), "zip"), whole = core.info.need_fullpath, keep = false;
    int64_t size = 0;
    size_t length;
    uint8_t *data = NULL, *zip = NULL;
    if (!slash || strlen(path) >= sizeof(dir) || !*ending_of(path) || (zipped && core.info.block_extract)) {
        core.unfit = true;
        return false;
    }
    /* A patch beside the game: RetroArch applies those. */
    for (unsigned i = 0; i < 4; i++) {
        static const char *const patches[] = { "ips", "bps", "ups", "xdelta" };
        snprintf(full, sizeof(full), "%.*s%s", (int)(ending_of(path) - path), path, patches[i]);
        if (!access(full, F_OK)) {
            core.unfit = true;
            return false;
        }
    }
    snprintf(full, sizeof(full), "%s", path);
    if (zipped) {
        if (!(zip = read_file(path, &size)) ||
            !(data = unzip_game(zip, size, core.info.valid_extensions, inside, sizeof(inside), &length))) {
            free(zip);
            core.unfit = true;
            return false;
        }
        free(zip);
        size = (int64_t)length;
        snprintf(full, sizeof(full), "%s#%s", path, inside);
    }
    snprintf(ending, sizeof(ending), "%s", ending_of(full));
    for (char *p = ending; *p; p++)
        *p |= *p >= 'A' && *p <= 'Z' ? 32 : 0;
    for (const struct retro_system_content_info_override *k = core.kinds; k && k->extensions; k++)
        if (one_of(ending, k->extensions)) {
            whole = k->need_fullpath;
            keep = k->persistent_data;
        }
    if (whole && zipped) {
        free(data);
        core.unfit = true;
        return false;
    }
    if (!whole && !zipped && (!(data = read_file(path, &size)) || !size)) {
        free(data);
        return false;
    }
    snprintf(dir, sizeof(dir), "%.*s", (int)(slash - path), path);
    snprintf(stem, sizeof(stem), "%.*s", (int)(ending_of(path) - 1 - slash - 1), slash + 1);
    core.ext = (struct retro_game_info_ext){
        .full_path = full, .archive_path = zipped ? path : NULL, .archive_file = zipped ? inside : NULL,
        .dir = dir, .name = stem, .ext = ending, .data = data, .size = data ? (size_t)size : 0,
        .file_in_archive = zipped, .persistent_data = keep };
    game = (struct retro_game_info){ .path = full, .data = data, .size = core.ext.size };
    bool loaded = core.load_game(&game) && !core.unfit;
    if (!keep) {
        free(data);
        core.ext.data = NULL;
    }
    return loaded;
}
#endif
