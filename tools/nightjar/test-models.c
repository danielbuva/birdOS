/* SPDX-License-Identifier: GPL-2.0-or-later
 * Exercise the menu's own file paths, cache and drawing on a film card. */
#include <assert.h>
#define BIRD_LOOK "nightjar/look.h"
#define main film_main
#include "../look/film.c"
#undef main

static void check_model(const char *name, u32 kind) {
    struct ni_slot *s = &ni_slot[0];
    s->model = name;
    s->thing.mesh = ni_model(name);
    assert(s->thing.mesh);
    s->game = name[0] == '@';
    s->kind = name[0] == '#' ? NS_K_APP : kind;
    s->thing.tex[0] = s->tex[0];
    s->thing.tex[1] = s->tex[1];
    for (u32 i = 0; i < NS_TEX * NS_TEX; i++) s->tex[0][i] = 0xff00ffU;
    if (kind == NS_K_CASE) {
        ns_platter(s->tex[1]);
        ns_print_disc(s->tex[1], s->tex[0]);
        assert(s->tex[1][32 * NS_TEX + 32] == 0x232536U);
    }
    for (u32 t = 0; t < 5200U; t += 97U) {
        assert(s->thing.mesh[10] && nj_home_size(s) <= 152.0f);
        ni_turn(s, NI_CHOSEN, nj_home_size(s), t);
        for (int i = 0; i < NI_CHOSEN; i++) {
            int far = NI_CHOSEN - 1;
            assert(!ni_front[i] && !ni_front[far * NI_CHOSEN + i]);
            assert(!ni_front[i * NI_CHOSEN] && !ni_front[i * NI_CHOSEN + far]);
        }
        ni_turn(s, NI_CHOSEN, 113.0f, t);
        u32 pixels = 0, ink = 0;
        for (int y = 0; y < NI_CHOSEN; y++) {
            int first = -1, last = -1, printed = 0;
            for (int x = 0; x < NI_CHOSEN; x++) {
                u32 p = ni_front[y * NI_CHOSEN + x];
                if (!p) continue;
                assert(x && y && x < NI_CHOSEN - 1 && y < NI_CHOSEN - 1);
                /* A resting neighbor reaches 45 pixels toward this row.
                 * Leave clearance for three pixels of vertical motion. */
                assert(y >= NI_CHOSEN / 2 - 55 && y < NI_CHOSEN / 2 + 55);
                pixels++;
                if ((p & 255U) > 160U && (p >> 16 & 255U) > 160U && (p >> 8 & 255U) < 60U) {
                    if (first < 0) first = x;
                    last = x;
                    printed++;
                }
            }
            /* A projected label is convex. Check the middle, away from
             * partially covered pixels along the top and bottom edges. */
            if ((kind == NS_K_FLOPPY || kind == NS_K_CART_WIDE) && y > 55 && y < 79 && printed)
                assert(last - first + 1 == printed);
            ink += (u32)printed;
        }
        assert(pixels > 400U);
        /* The cover, or the printed disc when the case opens. */
        if (s->game) assert(ink > 100U);
    }
}

int main(int argc, char **argv) {
    assert(argc == 3);
    film_root = argv[1];
    read_app_rows();
    assert(app_rows_tag);
    if (!strcmp(argv[2], "broken")) {
        assert(!ni_load_models() && ni_fd == -1);
        return 0;
    }
    /* An expired animation hold alone must never enable file reads. */
    storage_ready = 1;
    look_service();
    film_ms += LOOK_HOLD_MS + 1;
    look_service();
    assert(look_may_animate() && !nj_files_ready && !ni_models_tried);
    char path[4096];
    snprintf(path, sizeof(path), "%s%s", film_root, LOOK_APPS_READY);
    FILE *marker = fopen(path, "w");
    assert(marker);
    fclose(marker);
    film_ms += 100;
    look_input();
    look_service();
    assert(nj_files_ready && !ni_models_tried);
    assert(!unlink(path));

    assert(ni_load_models() && !ni_used);
    if (!strcmp(argv[2], "short")) {
        assert(!ni_read_model(0) && !ni_used);
        return 0;
    }
    assert(!ni_model("unknown"));
    assert(ni_model("FBNEO"));
    u32 used = ni_used;
    assert(ni_model("FBNEO") == ni_model("MAME") && ni_used == used);
    for (u32 i = 0; i < sizeof(ns_systems) / sizeof(ns_systems[0]); i++) {
        const struct ns_system *sys = &ns_systems[i];
        assert(ni_model(sys->name) && ni_model(ni_medium(sys)));
    }
    for (u32 i = 0; i < ni_model_count; i++) {
        assert(ni_read_model(i));
        if (!ni_at[i]) continue; /* another name for a model already checked */
        char name[13] = {0};
        memcpy(name, ni_heads + 2U + 5U * i, 12);
        const struct ns_system *sys = ni_system_of(name);
        u32 kind = sys ? sys->machine : 0U;
        for (u32 k = 0; k < sizeof(ns_systems) / sizeof(ns_systems[0]); k++)
            if (string_equal(ni_medium(&ns_systems[k]), name)) kind = ns_systems[k].medium;
        check_model(name, kind);
    }
    assert(ni_used * 4U + 8U + ni_model_count * 20U == (u32)lseek(ni_fd, 0, SEEK_END));
    return 0;
}
