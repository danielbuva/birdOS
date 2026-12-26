/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Made-up libraries of any size, for the stills and the handheld's kit. */
static const char *title(u32 game) {
    static const char *const first[] = {"Lantern", "Copper", "Moss", "Star", "Paper", "Iron", "Tide", "Cloud", "Ember", "Glass"};
    static const char *const second[] = {"Hollow", "Harbor", "Knight", "Racer", "Garden", "Frontier", "Quest", "Kingdom", "Circuit"};
    static char names[4096][24];
    char *out = names[game % 4096U];
    snprintf(out, 24, "%s %s", first[game % 10U], second[(game * 7U + game / 10U) % 9U]);
    return out;
}

static void library(struct sh_library *lib, u32 games) {
    static const char *const name[] = {"Super NES", "Game Boy", "PlayStation", "Game Boy Advance", "Mega Drive", "NES", "Arcade", "DS"};
    u32 consoles = games < 150U ? 3U : games < 2000U ? 6U : 8U, at = 0U;
    memset(lib, 0, sizeof(*lib));
    lib->consoles = consoles, lib->title = title;
    for (u32 i = 0U; i < consoles; i++) {
        lib->console[i].name = name[i], lib->console[i].first = at, lib->console[i].games = games / consoles;
        at += games / consoles;
    }
    lib->corners = 0xfffU & ~(1U << SH_AT_STAND);
    static const char *const label[SH_KINDS] = {"", "Recent", "Manage", "Listen", "Read", "Watch", "Create", "Tools", "Play", "Quit", ""};
    for (u32 i = 0U; i < SH_KINDS; i++) lib->label[i] = label[i];
}
