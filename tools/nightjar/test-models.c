/* SPDX-License-Identifier: GPL-2.0-or-later
 * Exercise the menu's own file paths, cache and drawing on a film card. */
#include <assert.h>
#define BIRD_LOOK "nightjar/look.h"
#define main film_main
#include "../look/film.c"
#undef main

static void check_model(const char *name, u32 kind) {
    struct ni_slot *s = &ni_slot[0];
    s->thing.shell = 0U;
    s->model = name;
    s->thing.mesh = ni_model(name);
    assert(s->thing.mesh);
    s->art_kind = 1U;
    s->game = name[0] == '@';
    s->kind = name[0] == '#' ? NS_K_APP : kind;
    s->thing.tex[0] = s->tex[0];
    s->thing.tex[1] = s->tex[1];
    for (u32 i = 0; i < NS_TEX * NS_TEX; i++) s->tex[0][i] = 0xff00ffU;
    if (kind == NS_K_CASE || kind == NS_K_SHELL) {
        ns_platter(s->tex[1]);
        ns_print_disc(s->tex[1], s->tex[0], 1);
        assert(s->tex[1][32 * NS_TEX + 32] == 0x232536U);
    }
    ni_draw(s);
    if (s->game) {
        /* The kept sprite and the start of its animated turn coincide. */
        ni_turn(s, NI_CELL, 94.0f, 0U);
        assert(!memcmp(s->sprite, ni_front, sizeof(s->sprite)));
    }
    for (int y = 0; y < NI_CELL; y++)
        for (int x = 0; x < NI_CELL; x++)
            if (s->sprite[y * NI_CELL + x]) {
                assert(y >= NI_CELL / 2 - 45 && y < NI_CELL / 2 + 45);
                assert(x >= NI_CELL / 2 - 53 && x < NI_CELL / 2 + 53);
            }
    for (u32 t = 0; t < 5200U; t += 97U) {
        int side = nj_home_side(s);
        assert(s->thing.mesh[10] && side <= NI_LARGE);
        ni_turn(s, side, nj_home_size(s), t);
        for (int i = 0; i < side; i++) {
            int far = side - 1;
            assert(!ni_front[i] && !ni_front[far * side + i]);
            assert(!ni_front[i * side] && !ni_front[i * side + far]);
        }
        if (s->kind == NS_K_APP) {
            ni_turn(s, NI_CELL, nj_small_size(s), t);
            for (int i = 0; i < NI_CELL; i++) {
                int far = NI_CELL - 1;
                assert(!ni_front[i] && !ni_front[far * NI_CELL + i]);
                assert(!ni_front[i * NI_CELL] && !ni_front[i * NI_CELL + far]);
            }
        }
        ni_turn(s, NI_CHOSEN, 107.0f, t);
        u32 pixels = 0, ink = 0;
        for (int y = 0; y < NI_CHOSEN; y++) {
            int first = -1, last = -1, printed = 0;
            for (int x = 0; x < NI_CHOSEN; x++) {
                u32 p = ni_front[y * NI_CHOSEN + x];
                if (!p) continue;
                assert(x && y && x < NI_CHOSEN - 1 && y < NI_CHOSEN - 1);
                /* At most 52 pixels up or down, plus three of lift,
                 * beside a resting neighbor of at most 45. */
                assert(y >= NI_CHOSEN / 2 - 52 && y < NI_CHOSEN / 2 + 52);
                assert(x >= NI_CHOSEN / 2 - 65 && x < NI_CHOSEN / 2 + 65);
                pixels++;
                /* The shell can now pick up magenta from the label.
                 * Only the printed face loses nearly all its green. */
                if ((p & 255U) > 160U && (p >> 16 & 255U) > 160U && (p >> 8 & 255U) < 32U) {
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

/* A close-up can use the storage of both ordinary textures. The
 * two halves of each row must meet in the middle of the label. */
static void check_banner(void) {
    struct ni_slot *s = &ni_slot[0];
    s->model = "@wide";
    s->thing.mesh = ni_model(s->model);
    s->thing.tex[0] = s->banner;
    s->thing.wide = 1;
    s->thing.shell = 0U;
    s->game = 1U;
    s->kind = NS_K_CART_WIDE;
    for (int y = 0; y < 128; y++)
        for (int x = 0; x < 256; x++)
            ns_colour[y * 256 + x] = x < 128 ? 0xff0000U : 0x0000ffU;
    ns_picture(s->banner, ns_colour, 256, 256, 128, 2, 1, 0, 1);
    for (int y = 0; y < NS_TEX; y++) {
        assert(s->banner[y * 2 * NS_TEX + NS_TEX - 1] == 0xff0000U);
        assert(s->banner[y * 2 * NS_TEX + NS_TEX] == 0x0000ffU);
    }
    /* Keep flat ink flat, and never bleed a saturated channel into
     * its neighbors. A dull line should gain contrast on both sides. */
    ni_sharpen(s->banner);
    for (int i = 0; i < 2 * NS_TEX * NS_TEX; i++)
        assert(s->banner[i] == (i % (2 * NS_TEX) < NS_TEX ? 0xff0000U : 0x0000ffU));
    for (u32 t = 0; t < 4000U; t += 237U) {
        ni_turn(s, NI_CELL, 94.0f, t);
        u32 at = (NI_CELL / 2 - 6) * NI_CELL + NI_CELL / 2;
        assert((ni_front[at - 15] >> 16 & 255U) > 160U);
        assert((ni_front[at + 15] & 255U) > 160U);
    }
    for (int i = 0; i < 2 * NS_TEX * NS_TEX; i++) s->banner[i] = 0x808080U;
    int line = 5 * NS_TEX;
    s->banner[line] = 0x606060U;
    ni_sharpen(s->banner);
    assert(s->banner[line] == 0x505050U && s->banner[line - 1] == 0x848484U);
}

/* A portrait jacket has a red title area above its blue artwork.
 * Both the thumbnail, read before the model, and a close-up must
 * keep the top of the picture. The spinning disc has its own ink. */
static void check_sleeve(void) {
    struct ni_slot *s = &ni_slot[0];
    struct art_entry art = {.kind = 'B'};
    s->model = "@pocket";
    s->kind = NS_K_SHELL;
    s->game = 1;
    s->thing.tex[1] = s->tex[1];
    for (u32 step = 1U; step <= 4U; step *= 4U) {
        u32 w = 36U * step, h = 60U * step;
        s->model_due = step == 1U;
        s->thing.mesh = s->model_due ? 0 : ni_model(s->model);
        memset(picture_blocks, 0, art_bytes(w, h));
        for (u32 i = 0; i < art_bytes(w, h); i += 8U)
            if (i < art_bytes(w, h) / 5U) picture_blocks[i + 1] = 0xf8;
            else picture_blocks[i] = 0x1f;
        ni_label(s, &art, w, h);
        assert(!s->thing.wide && s->tex[0][32] == 0xff0000U);
        assert(s->tex[0][32 * NS_TEX + 32] == 0x0000ffU);
        ni_draw(s);
        assert(s->thing.mesh && s->tex[1][32 * NS_TEX + 32] == 0x232536U);
    }
}

/* Changing the hour must renew the dial. A partial frame must erase all
 * of the previous pose, even where a corner catches a bright reflection. */
static void check_dial(void) {
    struct nj_date clock = nj_date_of(1798143300);
    u32 prior = 0;
    for (u32 hour = 0; hour <= 12; hour++) {
        clock.hour = hour;
        nj_glass_wall(clock, 6720U, 0);
        u32 signature = 0;
        for (int k = 0; k < NW * NH; k++) signature = signature * 31U + nj_back[k];
        assert(!hour || signature != prior);
        prior = signature;
    }
    fb = (volatile u8 *)film_screen;
    memcpy(film_screen, nj_still, sizeof(nj_still));
    for (u32 t = 0; t < NJ_ALIVE_MS; t += 389U) {
        selection = t % 9U;
        nj_turn_glass(t);
        memcpy(nj_back, nj_still, sizeof(nj_still));
        nj_cubes(t, selection);
        assert(!memcmp(film_screen, nj_back, sizeof(nj_still)));
    }
}

/* A frame at either edge must not leave a strip of the glow, object or
 * shadow where subsequent partial frames won't erase it. */
static void check_rows(void) {
    ni_browser_wall(0, NH);
    memcpy(nj_still, nj_back, sizeof(nj_still));
    for (int i = 0; i < NI_CHOSEN * NI_CHOSEN; i++) ni_front[i] = 0xff36b4ceU;
    for (int row = 0; row < 3; row++) {
        int x = nj_grid_x((u32)(row * 2), 15U), y = nj_grid_y((u32)row, 15U);
        nj_light_rows(x, y + 4, 82, 0x65caffU, 232U, NJ_FOCUS);
        ni_shade(ni_front, NI_CHOSEN, x + 3 - NI_CHOSEN / 2, y - NI_CHOSEN / 2 + 8, 126U);
        ni_grid_sprite(ni_front, NI_CHOSEN, x, y - 3, 256U);
        assert(nj_back[y * NW + x] == 0x36b4ceU);
    }
    /* A halo over a still neighbor must leave its opaque pixels
     * intact, in both the groups of four and the final short span. */
    ni_put_rows(ni_front, NI_CHOSEN, 125, 130, 256U, NJ_GRID_TOP, NJ_GRID_END, ~0U);
    nj_light_rows(124, 195, 78, 0x65caffU, 224U, NJ_FOCUS);
    nj_light_rows(124, 195, 68, 0xffffffU, 256U, NJ_FOCUS);
    for (int y = 130; y < 130 + NI_CHOSEN; y++)
        for (int x = 125; x < 125 + NI_CHOSEN; x++)
            assert(nj_back[y * NW + x] == 0xff36b4ceU);
    nj_restore(0, NJ_GRID_TOP, NW, NJ_GRID_END);
    assert(!memcmp(nj_still, nj_back, sizeof(nj_still)));
}

/* A red band belongs on the case only. A picture of one's own can
 * have the same edge and must keep it. */
static void check_ink(void) {
    u32 art[NS_TEX * NS_TEX], foil[NS_TEX * NS_TEX];
    for (int top = 0; top <= 1; top++) {
        for (int y = 0; y < NS_TEX; y++)
            for (int x = 0; x < NS_TEX; x++)
                art[y * NS_TEX + x] = (top ? y : x) < 10 ? 0xff0000U : 0x0000ffU;
        int at = top ? 12 * NS_TEX + 32 : 32 * NS_TEX + 12;
        ns_platter(foil);
        ns_print_disc(foil, art, 1);
        assert((foil[at] & 255U) > (foil[at] >> 16));
        ns_platter(foil);
        ns_print_disc(foil, art, 0);
        assert((foil[at] & 255U) < (foil[at] >> 16));
    }
}

/* Every print on every shelf is distinct. After a full sheet, the
 * next sixteen start at the same place. Nothing is loaded for a title. */
static void check_prints(void) {
    static const char *const names[] = {"#album", "#track", "#books", "#volume", "#films", "#tape"};
    struct ni_slot *s = &ni_slot[0];
    u32 used = ni_used;
    for (u32 i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
        s->model = names[i];
        s->game = 0;
        s->kind = (i & 1) ? NS_K_SONG + i / 2 : NS_K_FOLDER;
        s->thing.mesh = ni_model(names[i]);
        assert(s->thing.mesh);
        u32 seen[16];
        for (u32 k = 0; k <= 16U; k++) {
            s->thing.print = k;
            ni_draw(s);
            u32 signature = 0;
            for (u32 p = 0; p < NI_CELL * NI_CELL; p++)
                signature = signature * 31U + s->sprite[p];
            if (k == 16U) assert(signature == seen[0]);
            else {
                for (u32 j = 0; j < k; j++) assert(signature != seen[j]);
                seen[k] = signature;
            }
        }
    }
    assert(ni_used == used);
}

/* The last two rows appear independently. Check that changing each
 * value affects the picture, and that no note reaches the button hints. */
static void check_choices(void) {
    view = VIEW_CHOICES;
    fb = (volatile u8 *)nj_back;
    choices.item = ITEM_SYSTEM;
    for (u32 i = 0; i < PLAY_SYSTEM_COUNT; i++)
        if (string_equal(play_systems[i].folder, "GBA")) choices.emulators = &play_systems[i];
    assert(choices_pair());
    for (u32 mode = 0; mode < 4U; mode++) {
        choices.small = mode & 1U;
        choices.starts = mode >> 1;
        for (selection = 0; selection < CHOICES_ROWS; selection++) {
            if (!choices_row(selection)) continue;
            u32 before = 0;
            for (u32 on = 0; on < 2U; on++) {
                choices.core = !selection && on;
                choices.power = selection == 1U && on;
                choices.extras = selection == 2U && on;
                choices.title = selection == 3U && on;
                memset(nj_back, 0, sizeof(nj_back));
                nj_choices();
                u32 signature = 0;
                for (int y = 0; y < NH; y++)
                    for (int x = 0; x < NW; x++) {
                        u32 p = nj_back[y * NW + x];
                        if (p) assert(y >= 44 && y < 432 && x > 320);
                        if (y < 335) signature = signature * 31U + p;
                    }
                assert(signature != before);
                before = signature;
            }
            choices.core = 0U;
        }
    }
}

/* Changing pages cannot clear, paint or present an evicted picture. */
static void check_slot(void) {
    struct ni_slot *s = &ni_slot[0];
    ni_make(s, ITEM_NODE | MENU_NODE_PLAY);
    assert(!s->thing.wide && s->thing.tex[0] == s->tex[0]);
    s->model = "@advance";
    s->kind = NS_K_CART_WIDE;
    for (int i = 0; i < NS_TEX * NS_TEX; i++) s->tex[0][i] = 0x8f8f8fU;
    assert(!ni_plastic(s));
    for (int i = 0; i < NS_TEX * NS_TEX; i++) s->tex[0][i] = i % 4 ? 0x20c060U : 0xc04040U;
    s->thing.shell = ni_plastic(s);
    assert((s->thing.shell >> 8 & 255U) > (s->thing.shell & 255U));
    assert((s->thing.shell & 255U) > (s->thing.shell >> 16));
    s->sprite[0] = 0xfeedbeefU;
    s->tex[0][0] = 0x123456U;
    ni_make(s, ITEM_NODE | MENU_NODE_PLAY);
    assert(!s->drawn && !s->fine && !s->art_kind && !s->thing.print && !s->thing.shell && !s->thing.wide);
    assert(s->sprite[0] == 0xfeedbeefU && s->tex[0][0] == 0x123456U);
    ni_draw(s);
    assert(s->drawn && s->fine && s->thing.mesh && !s->sprite[0]);
    assert(s->tex[0][0] == 0x123456U);
    for (u32 kind = 0; kind < NS_K_COUNT; kind++)
        for (const struct ns_part *p = ns_kinds[kind].part; p->shape != NS_END; p++)
            assert(p->tex <= 2U);
}

/* Check where each soft edge cuts off against the full circle. */
static void check_light(void) {
    static const u32 power[] = {0U, 1U, 2U, 4U, 5U, 9U, 10U, 16U, 17U, 36U, 37U, 64U, 65U, 256U};
    for (int radius = 3; radius <= 64; radius += 3) {
        int square = radius * radius;
        u32 step = 65536U * 256U / (u32)square;
        for (u32 k = 0; k < sizeof(power) / sizeof(power[0]); k++) {
            nj_qfill(0, 0, 129, 129, 0x130c21U);
            nj_light(64, 64, radius, 0xc5ecffU, power[k]);
            for (int y = -radius; y <= radius; y++) for (int x = -radius; x <= radius; x++) {
                int left = square - x * x - y * y;
                u32 f = left > 0 ? (u32)left * step >> 16 : 0U;
                u32 strength = (f * f >> 8) * power[k] >> 8;
                assert(nj_back[(64 + y) * NW + 64 + x] == nj_mix(0x130c21U, 0xc5ecffU, strength));
            }
        }
    }
}

static void check_orbit(void) {
    u32 shape[32 * 32] = {0};
    assert(nj_clearance(0, 0, 0, 0) == 256U);
    assert(nj_clearance(shape, 32, 10, 10) == 256U);
    for (int y = 0; y < 32; y++) for (int x = 16; x < 32; x++)
        shape[32 * y + x] = 0xff000000U;
    assert(nj_clearance(shape, 32, 0, 16) == 256U);
    assert(nj_clearance(shape, 32, 8, 16) > 0U && nj_clearance(shape, 32, 8, 16) < 128U);
    assert(nj_clearance(shape, 32, 12, 16) == 0U && nj_clearance(shape, 32, 32, 0) == 0U);
    assert(nj_clearance(shape, 32, 18, 2) == 0U && nj_clearance(shape, 32, 48, 0) == 256U);
}

static void check_names(void) {
    char first[128];
    const char *next = nj_split(&nj_mid, "Kirby - Nightmare in Dream Land", first, 340);
    assert(string_equal(first, "Kirby") && string_equal(next, "Nightmare in Dream Land"));
    next = nj_split(&nj_mid, "One Two Three Four", first, 140);
    assert(string_equal(first, "One Two") && string_equal(next, "Three Four"));
    next = nj_split(&nj_mid, "Le Château", first, 73);
    assert(*first && *next && ((u8)*next & 0xc0U) != 0x80U);
}

/* The close-up and the grid share a read. Only a settled selection
 * may request it, and input must discard any partial picture. */
static void check_detail(void) {
    view = VIEW_GAMES;
    nj_shown = pictures_installed = 1;
    pictures_mode = PICTURES_BESIDE;
    nj_focus = &ni_slot[0];
    nj_focus->fine = nj_focus->detail_due = 1U;
    nj_input_ms = nj_at.moved = film_ms;
    assert(!nj_detail_due(film_ms + 479U) && nj_detail_due(film_ms + 480U));
    nj_at.moved += 200U;
    assert(!nj_detail_due(film_ms + 500U) && nj_detail_due(film_ms + 680U));
    view = VIEW_ADD;
    assert(!nj_detail_due(film_ms + 319U) && nj_detail_due(film_ms + 320U));
    pictures_mode = PICTURES_OFF;
    assert(!nj_detail_due(film_ms + 680U));
    ni_have = 4096U;
    look_input();
    assert(!ni_have);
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
        ni_slot[0].seed = 0;
        check_model(name, kind);
        if (name[0] == '@') {
            /* The opposite side of the shell and both extremes of
             * the case's starting angle must also fit in the slot. */
            ni_slot[0].seed = 0xffffffffU;
            check_model(name, kind);
            ni_slot[0].seed = 31U << 13;
            check_model(name, kind);
        }
    }
    assert(ni_used * 4U + 8U + ni_model_count * 20U == (u32)lseek(ni_fd, 0, SEEK_END));
    char label[96];
    assert(!strcmp(nj_case("WHEN WI-FI IS ON", label, sizeof(label), 1), "When Wi-Fi is on"));
    assert(!strcmp(nj_case("WI-FI: OFF", label, sizeof(label), 0), "Wi-Fi: Off"));
    assert(!strcmp(nj_case("MGBA AND ARQGBA", label, sizeof(label), 1), "mGBA and arqGBA"));
    assert(!strcmp(nj_case("CPU. SOUND AT 65 KHZ", label, sizeof(label), 1), "CPU. Sound at 65 kHz"));
    assert(!strcmp(nj_case("RAMP", label, sizeof(label), 0), "Ramp"));
    check_prints();
    check_banner();
    check_sleeve();
    check_slot();
    check_ink();
    check_rows();
    check_choices();
    check_dial();
    check_detail();
    check_names();
    check_light();
    check_orbit();
    return 0;
}
