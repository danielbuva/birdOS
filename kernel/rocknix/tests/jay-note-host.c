/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Compare the real Jay note area with a deliberately shortened reference.
 * These original test letters are not translations or user data. */
#define main film_main
#define BIRD_LOOK "jay/look.h"
#include "../../../tools/look/film.c"
#undef main

static void render_note(const char *note, u32 *to) {
    menu_setting[SETTING_BRIGHTNESS_STEP].choice[0].note = note;
    jy_compose(to);
}

static int check_note(const char *long_note, const char *visible) {
    static unsigned number; ++number;
    render_note(long_note, jy_back[0]);
    render_note("", jy_back[1]);
    /* Draw the literal expected reference, without passing it through note
     * sentence case a second time. A mixed note may have an ASCII prefix. */
    (void)jy_draw_text(&jy_note, 130, 424, visible, JRED, 224);
    if (memcmp(jy_back[0], jy_back[1], sizeof(jy_back[0]))) {
        fprintf(stderr,"jay: note case %u does not match its visible ellipsis\n",number);
        return 1;
    }
    return 0;
}

int main(void) {
    static u8 glyphs[1 + 8 + 24];
    glyphs[0] = 1U;
    for (u32 i = 1U; i < sizeof(glyphs); i++) glyphs[i] = 0xffU;
    menu_glyphs = glyphs;
    menu_wide_glyphs = 1U;
    film_root = "/nonexistent-bird-jay-note-card";
    fb = film_screen;
    storage_ready = 1;
    view = VIEW_MENU;
    menu_page = menu_node[MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS].parent;
    menu_row_count = 1U;
    menu_row[0] = MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS;
    selection = 0U;
    (void)set_setting_value(menu_row[0], 0U);
    /* 15 cells plus dots; a lead byte in the final prefix cell must not
     * survive without its matching trail. A purely Latin prefix is also
     * permitted when the encoded character lies past the visible edge. */
    if (check_note("\1" "ABCDEFGHIJKLMN" "OPQRSTUV", "\1" "ABCDEFGHIJKLMN...") ||
        check_note("\1" "ABCDEFGHIJKLM" "\2\200" "NOPQRST", "\1" "ABCDEFGHIJKLM...") ||
        check_note("ABCDEFGHIJKLMNO" "\1" "PQRSTUV", "ABCDEFGHIJKLMNO..."))
        return 1;
    puts("jay: note ellipsis ends inside the note area");
    return 0;
}
