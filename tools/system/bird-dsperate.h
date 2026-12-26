/* SPDX-License-Identifier: GPL-2.0-or-later */
/* DSperate, the open emulator for DS games, beside the person's own DraStic or without
 * it (docs/DSPERATE.md). Part of bird-run.h.
 *
 * It is a part of its own that people add, and the switch is the program: no build has
 * it yet, and without it nothing here does anything. It flips its own pages, as RetroArch does, so no compositor starts. Both
 * emulators use the same save file, in the same folder. */
#include "bird-ds-saves.h"
#define DSPERATE_DEFAULTS "/usr/share/dsperate/birdos.ini"

static const struct tuple dsperate_tuple = { "NDS", "nds", "dsperate", "dsperate", "", "" };

static bool dsperate(const struct game *g)
{
    return g->app == DS && g->tuple == &dsperate_tuple;
}

/* Everything but RetroArch and DSperate is shown by the compositor. */
static bool kiosk(const struct game *g)
{
    return g->app && !dsperate(g);
}

/* DraStic stays the usual one wherever its folder is on the card. DSperate plays when
 * it was chosen for the game or for DS, or when there is no DraStic at all. A link
 * counts too: the part it leads into is attached after this. */
static bool dsperate_wanted(const char *core)
{
    return on_card(DSPERATE) && (!strcmp(core, "dsperate") || drastic_copy() == DRASTIC_ABSENT);
}

/* The folder that holds this game's save. */
static bool ds_saves(const struct game *g, const char *player, char *saves, size_t size)
{
    char usual[256], save[300];
    const char *leaf = strrchr(g->path, '/') + 1, *dot = strrchr(leaf, '.');
    snprintf(save, sizeof(save), "%.*s.dsv", dot ? (int)(dot - leaf) : (int)strlen(leaf), leaf);
    if (*player)
        snprintf(usual, sizeof(usual), PLAYER_ROOT "players/%s/nds", player);
    else
        snprintf(usual, sizeof(usual), ROMS "NDS");
    return ds_folder(player, "backup", usual, save, saves, size);
}

/* The menu's language for its own menus, and for the games where the DS has it. */
static const char *ds_language(char *code, size_t size)
{
    static const char *const known[] = { "en", "fr", "de", "it", "es" }; /* the DS's 1 to 5 */
    char games[8];
    *code = 0;
    if (load(STATE_DIR "/language", code, size) < 0)
        return NULL;
    code[strcspn(code, "\n")] = 0;
    if (load(STATE_DIR "/game-language", games, sizeof(games)) > 0 && !strncmp(games, "off", 3))
        return NULL;
    for (size_t i = 1; i < sizeof(known) / sizeof(*known); i++)
        if (!strcmp(code, known[i])) {
            static char number[] = "user.language=1";
            number[sizeof(number) - 2] = '1' + i;
            return number;
        }
    return NULL;
}

/* In the game's own process. env is the profile's, complete. */
static void dsperate_exec(const struct game *g, const char **env)
{
    char player[PLAYER_ID + 1] = "", home[128], saves[256], code[16], words[40];
    const char *states = ROMS "savestates/nds/dsperate"; /* a player's own lies there while they play */
    if (!ds_player(player) || !ds_saves(g, player, saves, sizeof(saves)))
        _exit(1);
    mkdir(ROMS "savestates", 0755);
    mkdir(ROMS "savestates/nds", 0755);
    mkdir(states, 0755);
    const char *number = ds_language(code, sizeof(code));
    snprintf(words, sizeof(words), "ui.language=%s", *code ? code : "en");
    for (const char **e = env; *e; e++) {
        if (!strncmp(*e, "SDL_VIDEODRIVER=", 16)) {
            *e = "SDL_VIDEODRIVER=kmsdrm";
        } else if (!strncmp(*e, "WAYLAND_DISPLAY=", 16)) {
            /* No compositor, so no name for one. Its place serves another. */
            snprintf(home, sizeof(home), "XDG_CONFIG_HOME=" DS_PLAYERS "%s", player);
            *e = *player ? home : "XDG_CONFIG_HOME=/storage/.config";
        }
    }
    if (*player) {
        mkdir(DS_PLAYERS, 0755);
        mkdir(strchr(home, '=') + 1, 0755);
    }
    execve(DSPERATE, (char *const[]){ DSPERATE, "--defaults", DSPERATE_DEFAULTS, "--default", words,
        "--default", (char *)(number ? number : "user.language=1"), "--saves", saves,
        "--states", (char *)states, (char *)g->path, NULL }, (char **)env);
    _exit(127);
}
