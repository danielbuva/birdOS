/* SPDX-License-Identifier: GPL-2.0-or-later */
/* DSperate, the open emulator for DS games, as a second choice beside the person's
 * own DraStic (docs/DSPERATE.md, "A second choice for DS in build 22"). Part of bird-run.h.
 *
 * The switch is the program: no build has it yet, and without it nothing here does
 * anything. It flips its own pages, as RetroArch does, so no compositor starts. Both
 * emulators use the same save file, in the same folder. */
#ifndef DSPERATE
#define DSPERATE "/usr/bin/dsperate"
#endif
#define DSPERATE_DEFAULTS "/usr/share/dsperate/birdos.ini"
#define DS_PLAYERS "/storage/.config/bird-players/"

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
    return present(DSPERATE) && (!strcmp(core, "dsperate") || drastic_copy() == DRASTIC_ABSENT);
}

/* The folder that holds this game's save, as start_drastic.sh finds it: "backup" in
 * DraStic's profile, a link into ROMS or, on an old card, a real folder. Two different
 * saves of one game in the two places are nobody's to choose between. */
static bool ds_saves(const struct game *g, const char *player, char *saves, size_t size)
{
    char profile[256], first[4400], second[4400];
    const char *leaf = strrchr(g->path, '/') + 1, *dot = strrchr(leaf, '.');
    int stem = dot ? (int)(dot - leaf) : (int)strlen(leaf);
    struct stat link, a, b;
    if (*player) {
        snprintf(profile, sizeof(profile), DS_PLAYERS "%s/drastic/backup", player);
        snprintf(saves, size, PLAYER_ROOT "players/%s/nds", player);
    } else {
        snprintf(profile, sizeof(profile), "/storage/.config/drastic/backup");
        snprintf(saves, size, ROMS "NDS");
    }
    if (lstat(profile, &link))
        return errno == ENOENT;
    if (S_ISDIR(link.st_mode)) {
        snprintf(first, sizeof(first), "%s/%.*s.dsv", profile, stem, leaf);
        snprintf(second, sizeof(second), "%s/%.*s.dsv", saves, stem, leaf);
        if (!stat(second, &b) && (stat(first, &a) || a.st_dev != b.st_dev || a.st_ino != b.st_ino)) {
            fprintf(stderr, "DSperate could not start. Check %s and %s.\n", profile, second);
            return false;
        }
    }
    if (!stat(profile, &a) && S_ISDIR(a.st_mode))
        snprintf(saves, size, "%s", profile);
    return true;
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
    if (present(PLAYER_NOW) && !player_read(PLAYER_NOW, player))
        _exit(1);
    if (!ds_saves(g, player, saves, sizeof(saves)))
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
