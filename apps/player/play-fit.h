// SPDX-License-Identifier: GPL-3.0-or-later
/* Whether the small player gives this person what RetroArch would. It reads the same
 * settings, and at the first one it doesn't know how to honour RetroArch gets the game.
 * Nothing here is written, and no setting has another meaning than there. */
#ifndef PLAY_FIT_H
#define PLAY_FIT_H
#include <dirent.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include "play-core.h"

#ifndef PLAY_ROOT       /* tests only */
#define PLAY_ROOT ""
#endif
#define PLAY_STATE PLAY_ROOT "/storage/bird-data/Bird/state/"
#define PLAY_CONFIG PLAY_ROOT "/storage/.config/retroarch/retroarch.cfg"

/* bird_read_settings(), bird_supported() and the names they use, cut from
 * bird-session.h by build.sh. Its bird_off() is another one than bird-pair.h's. */
#define bird_off bird_setting_off
#include "play-settings.h"
#undef bird_off

/* The person's choices for one game, one system or all of them, read as RetroArch does. */
#define BIRD_FRAME_CHOICES PLAY_STATE "picture-look"
#define BIRD_FRAME_DRAWS_ONLY
#include "bird-frame.h"
#define BIRD_STATS_CHOICES PLAY_STATE "perf-look"
#include "bird-stats-choice.h"
#ifndef PLAY_TV
#define PLAY_TV PLAY_ROOT "/sys/module/bird_tv/parameters/sound"
#endif

static struct fit {
    struct bird_session game;
    const char *why;            /* it doesn't fit, or NULL */
    double ratio;               /* play-screen.h */
    bool stick, resume, keep, late, talk;
    int frame;                  /* a bezel, of bird-frame.h. 0: none */
    int most_kept;              /* states with their own number */
    char config[1024], system[1024], remaps[1024];
} fit;

static bool nothing(const char *why)
{
    if (!fit.why)
        fit.why = why;
    return false;
}

static bool on(const char *value) { return *value && !bird_setting_off(value); }

/* key = "value" in retroarch.cfg. The first one counts, as there. */
static char *config_text;
static bool config_value(const char *key, char *value, size_t room)
{
    size_t n = strlen(key);
    for (const char *line = config_text; line && *line; line = strchr(line, '\n'), line = line ? line + 1 : NULL) {
        line += strspn(line, " \t\n");
        if (strncmp(line, key, n) || !strchr(" \t=", line[n]))
            continue;
        const char *p = line + n + strspn(line + n, " \t");
        if (*p++ != '=')
            continue;
        p += strspn(p, " \t\"");
        size_t length = strcspn(p, "\"\r\n");
        if (length >= room)
            return false;
        memcpy(value, p, length);
        value[length] = 0;
        return true;
    }
    return false;
}

/* What changes the game's picture, sound, buttons or files, with the values that
 * leave it as the small player has it. Not being there is RetroArch's own default. */
static const struct { const char *key, *fine; } config_fine[] = {
    { "screen_orientation", "0" }, { "input_overlay_enable", "false" },
    { "video_black_frame_insertion", "0" }, { "video_vsync", "true" }, { "video_crop_overscan", "true" },
    { "vrr_runloop_enable", "false" }, { "video_driver", "gl3|glcore|gl|vulkan" },
    { "audio_enable", "true" }, { "audio_sync", "true" }, { "audio_mute_enable", "false" }, { "audio_volume", "0|0.0|0.000000" },
    { "audio_dsp_plugin", "" }, { "audio_rate_control", "true" },
    { "preemptive_frames_enable", "false" }, { "apply_cheats_after_load", "false" },
    { "global_core_options", "false" }, { "game_specific_options", "true" },
    { "savestate_file_compression", "true" }, { "save_file_compression", "false" }, { "block_sram_overwrite", "false" },
    { "savestate_thumbnail_enable", "true" }, { "input_turbo_enable", "false" }, { "input_turbo_mode", "0" },
    { "input_player2_joypad_index", "1" }, { "gamemode_enable", "false|true" }, { "patch_blocked", "false" },
};

static bool config_fits(void)
{
    char value[256];
    /* The session puts its own in the place of this one, if it has one. */
    if (!*bird_value(&fit.game, "ratio") && config_value("aspect_ratio_index", value, sizeof(value)) && strcmp(value, "22"))
        return nothing("aspect_ratio_index");
    for (unsigned i = 0; i < sizeof(config_fine) / sizeof(*config_fine); i++) {
        if (!config_value(config_fine[i].key, value, sizeof(value)))
            continue;
        const char *fine = config_fine[i].fine;
        if (strcmp(value, fine) && !(*value && strchr(fine, '|') && one_of(value, fine)))
            return nothing(config_fine[i].key);
    }
    return true;
}

static void config_folder(const char *key, const char *usual, char *to, size_t room)
{
    char value[900];
    if (!config_value(key, value, sizeof(value)) || !*value || !strcmp(value, "default"))
        strcpy(value, usual);
    if (*value == '~')
        snprintf(to, room, PLAY_ROOT "/storage%s", value + 1);
    else
        snprintf(to, room, PLAY_ROOT "%s", value);
}

/* A file made for this game, its folder or this core: other settings, other buttons, a
 * shader. One look at the folder answers for all of them. */
static bool folder_empty(const char *folder, const char *const names[3], const char *endings)
{
    struct dirent *e;
    DIR *dir = opendir(folder);
    bool found = false;
    while (dir && !found && (e = readdir(dir))) {
        const char *ending = ending_of(e->d_name);
        size_t n = *ending ? (size_t)(ending - 1 - e->d_name) : 0;
        for (int i = 0; n && i < 3 && !found; i++)
            found = strlen(names[i]) == n && !strncasecmp(names[i], e->d_name, n) && one_of(ending, endings);
    }
    if (dir)
        closedir(dir);
    return !found;
}

/* After the core said its name. */
static bool fit_files(const char *folder, const char *stem)
{
    const char *const names[3] = { stem, folder, core.info.library_name };
    const char *const all[3] = { "global", "global", "global" };
    char path[2048];
    snprintf(path, sizeof(path), "%s/%s", fit.config, core.info.library_name);
    if (!folder_empty(path, names, "cfg|slangp|glslp|cgp"))
        return nothing("a config or shader for this game");
    if (!folder_empty(fit.config, all, "slangp|glslp|cgp"))
        return nothing("a shader for all games");
    snprintf(path, sizeof(path), "%s/%s", fit.remaps, core.info.library_name);
    if (!folder_empty(path, names, "rmp"))
        return nothing("buttons for this game");
    return true;
}

/* The word is in this file. Anything else, or no file, is off (bird-recap.h). */
static bool word_on(const char *path)
{
    char word[4] = "";
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    const ssize_t n = read(fd, word, 3);
    close(fd);
    return n >= 2 && !memcmp(word, "on", 2) && (n == 2 || word[2] == '\n');
}

/* A bezel is drawn into the black around the picture. An effect lies over it and needs whole
 * steps, and the performance display counts what RetroArch does. */
static bool fit_looks(const char *game)
{
    int effect = 0;
    FILE *file = fopen(BIRD_FRAME_CHOICES, "re");
    if (file) {
        bird_frame_choose(file, game, &fit.frame, &effect);
        fclose(file);
    }
    if (effect)
        return nothing("a screen effect");
    return !bird_stats_level(game) || nothing("the performance display");
}

/* Another pad, a headset, a USB sound card or a TV. Sound and buttons of those go through
 * programs that this one leaves out. */
static bool fit_devices(void)
{
    struct dirent *e;
    char tv[2] = "";
    int from = open(PLAY_TV, O_RDONLY | O_CLOEXEC);
    if (from >= 0) {
        (void)!read(from, tv, 1);
        close(from);
    }
    if (*tv == '1' || *tv == 'Y')
        return nothing("a TV");
    DIR *dir = opendir("/sys/class/bluetooth");
    bool found = false;
    while (dir && !found && (e = readdir(dir)))
        found = strchr(e->d_name, ':') != NULL;     /* hci0:11 is somebody connected */
    if (dir)
        closedir(dir);
    if (found)
        return nothing("Bluetooth");
    int64_t size;
    char *cards = (char *)read_file("/proc/asound/cards", &size);
    int fd = cards ? -1 : open("/proc/asound/cards", O_RDONLY | O_CLOEXEC);
    char text[1024] = "";
    if (fd >= 0) {
        (void)!read(fd, text, sizeof(text) - 1);
        close(fd);
    }
    found = strstr(cards && *cards ? cards : text, "USB-Audio") != NULL;
    free(cards);
    if (found)
        return nothing("USB sound");
    dir = opendir("/dev/input");
    while (dir && !found && (e = readdir(dir))) {
        uint8_t keys[KEY_MAX / 8 + 1] = {0};
        if (strncmp(e->d_name, "event", 5) || !strcmp(e->d_name, "event4") ||
            (fd = openat(dirfd(dir), e->d_name, O_RDONLY | O_NONBLOCK | O_CLOEXEC)) < 0)
            continue;
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keys)), keys) > 0)
            found = keys[BTN_SOUTH / 8] >> BTN_SOUTH % 8 & 1;
        close(fd);
    }
    if (dir)
        closedir(dir);
    return !found || nothing("a second pad");
}

/* Everything that can be known before the core is opened. */
static bool fit_settings(char **args)
{
    static const char *const cores[] = { "gambatte", "mgba", "nestopia", "snes9x", "genesis_plus_gx", "gearsystem" };
    static const char *const platforms = "gb|gbc|gba|famicom|snes|megadrive|mastersystem|gamegear|sg-1000";
    static const char *const files[] = { "shortcuts", "clips" }, *const words[] = { "last-time", "keep-song" };
    struct bird_session *g = &fit.game;
    char path[256], word[16];
    int64_t size;
    unsigned i;
    g->platform = args[2];
    g->core = args[3];
    g->saves = args[5];
    g->states = args[6];
    for (i = 0; i < sizeof(cores) / sizeof(*cores) && strcmp(g->core, cores[i]); i++) {}
    if (i == sizeof(cores) / sizeof(*cores) || !one_of(g->platform, platforms))
        return nothing("this system");
    /* These share the sound service with the game. A direct PCM owner
     * would leave them silent, even if music is paused at launch. */
    if (!access(PLAY_ROOT "/run/bird/music.now", F_OK))
        return nothing("music that plays on");
    if (!access(PLAY_ROOT "/run/bird/pip", F_OK))
        return nothing("a video window");
    if (getenv("BIRD_SONG"))
        return nothing("a kept song");
    for (i = 0; i < sizeof(files) / sizeof(*files); i++) {
        snprintf(path, sizeof(path), PLAY_STATE "%s", files[i]);
        if (!access(path, F_OK))
            return nothing(files[i]);
    }
    for (i = 0; i < sizeof(words) / sizeof(*words); i++) {
        snprintf(path, sizeof(path), PLAY_STATE "%s", words[i]);
        if (word_on(path))
            return nothing(words[i]);
    }
    if (!fit_looks(args[4]))
        return false;
    if (!access(PLAY_ROOT "/storage/.config/bird-apps/achievements/on", F_OK))
        return nothing("achievements");

    FILE *file = fopen(PLAY_ROOT "/storage/.config/system/configs/system.cfg", "re");
    if (!file || !bird_read_settings(file, g))
        nothing("system.cfg");
    if (file)
        fclose(file);
    if (fit.why || !bird_supported(g))
        return nothing("a setting that needs RetroArch");
#define VALUE(key) bird_value(g, key)
    if (strcmp(VALUE("system.autohotkeys"), "1"))
        return nothing("own button settings");
    static const char *const off[] = { "showFPS", "rewind", "runahead", "rotation", "smooth", "integerscale", "rgascale" };
    for (i = 0; i < sizeof(off) / sizeof(*off); i++)
        if (on(VALUE(off[i])))
            return nothing(off[i]);
    const char *ratio = VALUE("ratio");
    unsigned a, b;
    char more;
    if (!strcmp(ratio, "full"))
        fit.ratio = -1;
    else if (sscanf(ratio, "%u/%u%c", &a, &b, &more) == 2 && a && b)
        fit.ratio = (double)a / b;
    else if (*ratio && !bird_setting_off(ratio) && strcmp(ratio, "core"))
        return nothing("ratio");
    const char *stick = VALUE("analogue");      /* RetroArch: 1 is the left stick, and its default */
    if (*stick && strcmp(stick, "0") && strcmp(stick, "1"))
        return nothing("analogue");
    fit.stick = strcmp(stick, "0");
    const char *resume = VALUE("autosave");
    fit.resume = resume[0] >= '1' && resume[0] <= '3' && !resume[1];
    fit.keep = !bird_setting_off(VALUE("incrementalsavestates"));
    fit.most_kept = -1;         /* retroarch.cfg's */
    if (*VALUE("maxincrementalsaves"))
        fit.most_kept = atoi(VALUE("maxincrementalsaves"));
#undef VALUE
    if (!(config_text = (char *)read_file(PLAY_CONFIG, &size)))
        return nothing("retroarch.cfg");
    if (!config_fits())
        return false;
    if (fit.most_kept < 0)
        fit.most_kept = config_value("savestate_max_keep", word, sizeof(word)) ? atoi(word) : 0;
    config_folder("rgui_config_directory", "~/.config/retroarch/config", fit.config, sizeof(fit.config));
    config_folder("input_remapping_directory", "~/remappings", fit.remaps, sizeof(fit.remaps));
    config_folder("system_directory", "~/roms/bios", fit.system, sizeof(fit.system));
    core.system = fit.system;
    return true;
}

/* The language games are asked to use: RetroArch's own, else the menu's. */
static unsigned fit_language(void)
{
    static const struct { const char *code; unsigned id; } known[] = {
        { "es", RETRO_LANGUAGE_SPANISH }, { "pt", RETRO_LANGUAGE_PORTUGUESE_BRAZIL }, { "fr", RETRO_LANGUAGE_FRENCH },
        { "de", RETRO_LANGUAGE_GERMAN }, { "it", RETRO_LANGUAGE_ITALIAN },
    };
    char own[16], *word;
    int64_t size;
    unsigned language = RETRO_LANGUAGE_ENGLISH;
    if (config_value("user_language", own, sizeof(own)) && atoi(own) > 0)
        return (unsigned)atoi(own);
    if ((word = (char *)read_file(PLAY_STATE "game-language", &size))) {
        bool off = !strncmp(word, "off", 3);
        free(word);
        if (off)
            return language;
    }
    if ((word = (char *)read_file(PLAY_STATE "language", &size)))
        for (unsigned i = 0; i < sizeof(known) / sizeof(*known); i++)
            if (!strncmp(word, known[i].code, 2))
                language = known[i].id;
    free(word);
    return language;
}
#endif
