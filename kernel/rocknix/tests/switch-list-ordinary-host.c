/* SPDX-License-Identifier: GPL-2.0-or-later
 * Ordinary selection only. No launch, mount, service or input operation. */
#define main scope_main
#include "../../../tools/system/bird-scope.c"
#undef main
#include <assert.h>

int __wrap_mount(const char *source, const char *target, const char *fstype,
                 unsigned long flags, const void *data)
{
    (void)source; (void)target; (void)fstype; (void)flags; (void)data;
    abort();
}

int main(void)
{
    const char *expected[] = {ROMS "GB/Blue Pond.gb", ROMS "SFC/Green Hill.sfc",
                             ROMS "Ports/Cloud Walk.sh"};
    const char *titles[] = {"BLUE POND", "GREEN HILL", "CLOUD WALK"};
    const char kinds[] = {'1', '1', '3'};
    const char *cores[] = {"gambatte", "snes9x", "-"};
    char text[SWITCH_LOG + 1], *games[SWITCH_GAMES];
    for (int i = 3; i >= 1; --i) {
        FILE *f = fopen(RECENT_SHOWN, "w");
        assert(f && fprintf(f, "%d\n", i) > 0 && !fclose(f));
        memset(text, 0, sizeof(text));
        assert(switch_limit() == i);
        assert(switch_games(text, games, switch_limit()) == i);
        for (int j = 0; j < i; ++j) {
            char name[80], kind = 0;
            assert(!strcmp(games[j], expected[j]));
            const struct tuple *t = switch_request(games[j], name, sizeof(name), &kind);
            assert(t && kind == kinds[j] && !strcmp(name, titles[j]) &&
                   !strcmp(t->core, cores[j]));
        }
    }
    puts("ordinary switch selection: 3/2/1 recent choices, 6 title/core/kind matches");
    return 0;
}
