/* P3: actual plain menu choice writer, on a disposable generated directory. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

static void select_game(const char *folder, const char *address)
{
    memset(&choices, 0, sizeof choices);
    snprintf(choices.address, sizeof choices.address, "%s", address);
    snprintf(choices.folder, sizeof choices.folder, "%s", folder);
    choices.item = 0;
    for (unsigned i = 0; i < PLAY_SYSTEM_COUNT; i++)
        if (!strcmp(play_systems[i].folder, choices.folder))
            choices.emulators = &play_systems[i];
    assert(choices.emulators && choices.emulators->count >= 2);
    long n = choices_read();
    assert(n > 0);
    choices_scan((u32)n, NULL);
}
static void same_title(void)
{
    select_game("GB", "/storage/roms/GB/Original.bin");
    assert(choices.power == 2 && choices.core == 2 && !choices.extras && !choices.title);
    select_game("GBA", "/storage/roms/GBA/Original.bin");
    assert(choices.power == 3 && choices.core == 2 && choices.extras && choices.title);
    select_game("GB", "/storage/roms/GB/Original.bin");
    choices.power = 1;
    assert(!choices_write());
    select_game("GBA", "/storage/roms/GBA/Original.bin");
    assert(choices.power == 3 && choices.core == 2 && choices.extras && choices.title);
    select_game("GB", "/storage/roms/GB/Original.bin");
    assert(choices.power == 1 && choices.core == 2 && !choices.extras && !choices.title);
}
int main(int argc, char **argv)
{
    assert(argc == 2 || argc == 3);
    film_root = argv[1];
    if (argc == 3) {
        assert(!strcmp(argv[2], "same-title"));
        same_title();
        return 0;
    }
    select_game("GB", "/storage/roms/GB/Original.gb");
    assert(!strcmp(play_cores[choices.emulators->cores[choices.core - 1]], "mgba"));
    assert(choices.power == 2 && !choices.extras && !choices.title);
    assert(choices.system_extras && choices.system_title);
    /* The menu's own default values are inherited, not stored as overrides. */
    choices.core = 0;
    choices.power = 0;
    choices.extras = choices.system_extras;
    choices.title = choices.system_title;
    assert(!choices_write());
    select_game("GB", "/storage/roms/GB/Original.gb");
    assert(!choices.core && !choices.power);
    assert(choices.extras == 1 && choices.title == 1);
    assert(!choices_write()); /* Selecting the already inherited default is stable. */
    return 0;
}
