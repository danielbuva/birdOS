/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Small files that many programs read: which games show the performance display
 * (tools/system/bird-stats-choice.h), and the look, the button layout and the
 * language that the app kit draws with (apps/kit), and a look's own sounds. */
#include "fingers.h"
#include "../../system/bird-stats-choice.h"
#include "../../system/bird-look-sounds.h"

#define GAME "/storage/roms/GB/Tetris (World).gb"
#define SOUNDS "/storage/bird-data/Bird/state/menu-sounds"

static int chosen_level;
static bool chosen_game;

static int choosing(void *data) { return bird_stats_set(GAME, chosen_level, chosen_game) ? 0 : 3; }
static int asked(void *data) { return 10 + bird_stats_level(GAME); }

static size_t make_choices(char *out, int count, bool *mine)
{
    size_t n = 0;
    for (int i = 0; i < count; i++) {
        bool ours = i == count / 2 && chance(2);
        *mine |= ours;
        n += ours ? (size_t)sprintf(out + n, "small GB/Tetris (World).gb\n") :
             (size_t)sprintf(out + n, "%s SNES/Game %d (Europe).sfc\n", bird_stats_names[i % 4], i);
    }
    return n;
}

static void choice_case(void)
{
    static char text[40000];
    char line[100];
    bool mine = false;
    int count = 1 + (int)chance(200);
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, now = 0, n = make_choices(text, count, &mine);
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(BIRD_STATS_CHOICES, bytes, size);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(4);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    chosen_level = (int)chance(BIRD_STATS_LEVELS);
    chosen_game = chance(2);
    doing("choices: %s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    enum fault failed = card.fault;
    int kept = in_child(choosing, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(BIRD_STATS_CHOICES, &now);
    for (int i = 0; i < count; i++) {
        size_t length = (size_t)sprintf(line, "%s SNES/Game %d (Europe).sfc\n", bird_stats_names[i % 4], i);
        const uint8_t *at = memmem(bytes, size, line, length);
        if (at && (at == bytes || at[-1] == '\n') && (!after || !memmem(after, now, line, length)))
            bad("the choice of game %d is gone", i);
    }
    if (kept > 0 && !card_is(BIRD_STATS_CHOICES, bytes, size))
        bad("refused, but the file has changed");
    if (kept > 0 && !failed)
        bad("the choice was not kept");
    if (!kept && in_child(asked, NULL) != 10 + chosen_level)
        bad("another level than the chosen one");
    free(after);
    free(bytes);
}

static const char look[] =
    "back 101418\npanel 202830\nbar 303840\ntext f0f0f0\nquiet c0c0c0\nbar-text ffffff\nactive ffd000\nactive-text 101010\n"
    "bad ff8080\nedge 808080\nbutton f0f0f0\nbutton-text 101010\ngame-menu-width 500\ngame-menu-rows 6\n"
    "game-menu-border 3\ngame-menu-place right bottom\n# a remark\n";

static size_t make_language(uint8_t *out)
{
    static const char menu[] = "the menu's own part, which the apps pass over";
    static const char words[] =
        "Settings\tParam\xc3\xa8tres\nBack\tRetour\nYes\tOui\nA long text that does not fit in one line of the screen at all\t"
        "\xe8\xa8\xad\xe5\xae\x9a \xe8\xa8\xad\xe5\xae\x9a \xc5\x81\xc3\xb3" "d\xc5\xba \xe2\x80\x9cun texte\xe2\x80\x9d tr\xc3\xa8s long pour l'\xc3\xa9" "cran, encore plus long\n"
        "Delete %d games?\tSupprimer %d jeux ?\n# a remark\n";
    static const char rows[] =
        "U+0141 10 10 14 18 10 30 1f\nU+017A 4 8 1f 2 4 8 1f\nU+5B9A 080 7fe 402 3f8 040 27c 240 5fe 83e\nU+8A2D f78 048 78a f0a 006 7fc 444 4a8 710\n";
    uint32_t parts[3] = { sizeof(menu), sizeof(words), sizeof(rows) };
    size_t n = 8;
    memcpy(out, "BIRDLANG", 8);
    memcpy(out + n, parts, 12), n += 12;
    memcpy(out + n, menu, sizeof(menu)), n += sizeof(menu);
    memcpy(out + n, words, sizeof(words)), n += sizeof(words);
    memcpy(out + n, rows, sizeof(rows));
    return n + sizeof(rows);
}

#define LONG "A long text that does not fit in one line of the screen at all"

static int drawing(void *data)
{
    static const char *const items[] = { "Settings", "Back", LONG };
    char text[200] = "";
    presses_left = 30;
    kit_open(0);
    kit_page("Settings");
    kit_text(20, 80, 2, KIT_TEXT, LONG);
    kit_text(20, 120, 2, KIT_TEXT, "\xe8\xa8\xad\xc5\x81\xef\xbf\xbd\xe2\x80\x9c");
    kit_text_cut(20, 140, 200, 2, KIT_TEXT, LONG);
    kit_text_center(160, 3, KIT_TEXT, "Settings");
    kit_text_wrap(20, 180, 300, 2, KIT_TEXT, LONG);
    kit_help("A Yes   B Back");
    kit_confirm("Settings", "Delete %d games?", "Yes", "Back");
    kit_choose("Back", items, 3);
    kit_ask("Settings", LONG, text, sizeof(text), 0);
    kit_message("Settings", LONG);
    kit_language("fr");
    kit_message("Settings", LONG);
    kit_language("");
    kit_show();
    return 0;
}

static void drawing_case(void)
{
    static uint8_t language[4000];
    struct { const char *path; const void *bytes; size_t size; } files[] = {
        { "/run/bird/look", look, sizeof(look) - 1 },
        { "/storage/bird-data/Bird/languages/fr.birdlang", language, make_language(language) },
        { "/storage/bird-data/Bird/state/language", "fr\n", 3 },
        { "/storage/bird-data/Bird/state/button-layout", "xbox\n", 5 },
    };
    size_t size;
    int which = (int)chance(5);
    enum damage how = chance(DAMAGES);
    for (int i = 0; i < 4; i++) {
        uint8_t *bytes = damaged(files[i].bytes, files[i].size, i == which || which == 4 ? how : INTACT, &size);
        card_put(files[i].path, bytes, size);
        free(bytes);
    }
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(5);
        card.on = chance(2);
    }
    doing("drawing: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(drawing, NULL);
}

static struct look_sounds sounds;

static int playing(void *data)
{
    static struct look_sounds in;
    int fd = open(SOUNDS, O_RDONLY);
    long n = fd < 0 ? -1 : read(fd, &in, sizeof(in));
    if (!look_sounds_good(&in, n, "Forest\n", 7))
        return 0;
    long sum = 0;
    for (int i = 0; i < 9; i++) {
        struct click press = { 0 };
        press_start(&press, "msbve1234"[i], &in);
        for (uint32_t k = 0; press.data && k < press.length; k++)
            sum += press.data[k];
    }
    return sum == 1 ? 1 : 2;
}

static void sounds_case(void)
{
    memcpy(sounds.magic, "BSOUNDS1", 8);
    strcpy(sounds.name, "Forest");
    uint32_t total = 0;
    for (int i = 0; i < 9; i++)
        total += sounds.count[i] = chance(2) ? chance(7000) : 0;
    size_t size, n = offsetof(struct look_sounds, samples) + 2 * total;
    enum damage how = chance(DAMAGES);
    /* The head is the part with something to go wrong. */
    size_t part = chance(2) && how != CUT_OFF && how != EMPTIED ? offsetof(struct look_sounds, samples) : n;
    uint8_t *bytes = damaged(&sounds, part, how, &size);
    uint8_t *file = calloc(1, size + n - part + 1);
    memcpy(file, bytes, size);
    card_put(SOUNDS, file, size + n - part);
    doing("sounds: %s", damage_names[how]);
    int played = in_child(playing, NULL);
    if (how == INTACT && played != 2)
        bad("good sounds are refused");
    free(file);
    free(bytes);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { choice_case, drawing_case, sounds_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
