/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Compare the real Lifelist note area with a deliberately shortened reference.
 * These original test letters are not translations or user data. */
#define main film_main
#define BIRD_LOOK "lifelist/look.h"
#include "../../../tools/look/film.c"
#undef main

static void render_note(const char *note) {
    menu_setting[SETTING_BRIGHTNESS_STEP].choice[0].note = note;
    ll_compose();
}

static int check_note(const char *long_note, const char *visible) {
    static u32 actual[LW * LH];
    static unsigned number; ++number;
    render_note(long_note);
    memcpy(actual, ll_back, sizeof(actual));
    render_note("");
    /* Use literal reference letters, without taking sentence case again. */
    volatile u8 *display = fb;
    fb = (volatile u8 *)ll_back;
    (void)ll_text(&ll_note, 384, 428, visible, LL_LEAF, 220);
    fb = display;
    if (memcmp(actual, ll_back, sizeof(actual))) {
        fprintf(stderr, "lifelist: note case %u does not match its visible ellipsis\n", number);
        return 1;
    }
    return 0;
}

int main(void) {
    static u8 glyphs[1 + 8 + 24];
    glyphs[0] = 1U;
    for (u32 i = 1U; i < sizeof(glyphs); i++) glyphs[i] = 0xffU;
    menu_glyphs = glyphs;
    menu_wide_glyphs = 0U;
    film_root = "/nonexistent-bird-lifelist-note-card";
    fb = film_screen;
    storage_ready = 1;
    view = VIEW_MENU;
    menu_page = menu_node[MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS].parent;
    menu_row_count = 1U;
    menu_row[0] = MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS;
    selection = 0U;
    (void)set_setting_value(menu_row[0], 0U);
    /* A prefix using 15 cells, a wide lead on its last cell, and a
     * completely Latin prefix before a later encoded character. */
    if (check_note("\1" "ABCDEFGHIJKLMN" "OPQRSTUV", "\1" "ABCDEFGHIJKLMN...") ||
        check_note("ABCDEFGHIJKLMNO" "\1" "PQRSTUV", "ABCDEFGHIJKLMNO..."))
        return 1;
    menu_wide_glyphs = 1U;
    if (check_note("\1" "ABCDEFGHIJ" "\2\200" "KLMNOPQRST", "\1" "ABCDEFGHIJ..."))
        return 1;
    puts("lifelist: visible ellipsis ends inside the note area");
    return 0;
}
