/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Shape and frame of the picture (apps/picture): it changes lines of system.cfg,
 * which holds every other setting too, and a list of its own. Both damaged, or
 * on a card that fails, and the screens under any buttons. */
#include "fingers.h"
#define main picture_main
#include "../../../apps/picture/picture.c"
#undef main

#define CONFIG "/storage/.config/system/configs/system.cfg"
#define LOOK "/storage/bird-data/Bird/state/picture-look"

static bool of_look, *said;

static size_t make_config(char *out)
{
    size_t n = 0;
    for (int i = 0; i < 80; i++)
        n += (size_t)(of_look ? sprintf(out + n, "%s %s SNES/Game %d.sfc\n", i % 2 ? "slate" : "-", i % 3 ? "scanlines" : "off", i) :
                      i % 10 == 5 ? sprintf(out + n, "%s.ratio=full\n", i == 5 ? "gba" : all[i].name) :
                      sprintf(out + n, "setting.number%d=%d\n", i, i * 7));
    return n;
}

static int storing(void *data)
{
    static const bool which[SETTINGS] = { true, false, false };
    static const int value[SETTINGS] = { 2, -1, -1 };
    kit_open(0);
    strcpy(config, CONFIG), strcpy(look_file, LOOK), strcpy(folder_of, "/storage/roms");
    while (strcmp(all[shown[0]].folder, "GBA"))
        shown[0]++;
    systems = 1;
    if (!read_text(config, &now, false) || !read_text(look_file, &look, true))
        return 3;
    *said = of_look ? look_store("GBA", 0, 2) : store(1, which, value);
    return 0;
}

static void storing_case(void)
{
    static char text[8000];
    of_look = chance(2);
    size_t size, now_size = 0, n = make_config(text);
    const char *path = of_look ? LOOK : CONFIG;
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(of_look ? CONFIG : LOOK, "", 0);
    card_put(path, bytes, size);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 9 : 40);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    doing("%s: %s, fault %d at call %d%s", of_look ? "looks" : "settings", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    *said = false;
    int result = in_child(storing, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(path, &now_size);
    for (char *line = text, *end; (end = strchr(line, '\n')); line = end + 1) {
        size_t length = (size_t)(end - line) + 1;
        const uint8_t *was = memmem(bytes, size, line, length);
        if (was && (was == bytes || was[-1] == '\n') && strncmp(line, "gba.ratio", 9) && (!after || !memmem(after, now_size, line, length)))
            bad("a line is gone: %.*s", (int)length - 1, line);
    }
    const char *want = of_look ? "shell - GBA\n" : "gba.ratio=squarepixel\n";
    if (*said && !memmem(after, now_size, want, strlen(want)))
        bad("the choice is not in the file");
    if (how != INTACT && !result && !*said)
        bad("a damaged file can't be changed any more");
    if (how != INTACT && result == 3)
        bad("a damaged file can't be used any more");
    free(after);
    free(bytes);
}

static int choosing(void *data)
{
    presses_left = 80;
    return picture_main();
}

static void screens_case(void)
{
    static char text[2][8000];
    size_t size;
    setenv("BIRD_CONFIG_USUAL", "/storage/usual.cfg", 1);
    enum damage how = chance(DAMAGES);
    int which = (int)chance(3);
    for (int i = 0; i < 2; i++) {
        of_look = i;
        size_t n = make_config(text[i]);
        uint8_t *bytes = damaged(text[i], n, i == which || which == 2 ? how : INTACT, &size);
        card_put(i ? LOOK : CONFIG, bytes, size);
        free(bytes);
    }
    card_put_text("/storage/usual.cfg", "global.ratio=core\nglobal.smooth=0\nsnes.ratio=core\n");
    for (int i = 0; i < 12; i++) {
        char path[200];
        snprintf(path, sizeof(path), "/storage/roms/%s/Game %d%s", i % 2 ? "SNES" : "GBA", i, i % 3 ? ".gba" : " \xff.cue");
        card_put_text(path, "x");
    }
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(9);
        card.on = chance(2);
    }
    doing("screens: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(choosing, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { storing_case, screens_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv)
{
    said = mmap(NULL, 1, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return run_cases(argc, argv);
}
