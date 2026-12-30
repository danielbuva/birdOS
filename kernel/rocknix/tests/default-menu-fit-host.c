/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Render the ordinary, reachable fixed pages of an empty, generated card.
 * Setting choices are composed in memory, not selected by an actual button. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

static unsigned rows, choice_checks, notes, held, pages;

static void check_row(const struct launcher_palette *pal, u32 row, int is_choice)
{
    selection = row;
    reset_selected_text_scroll();
    text_scale_x = MENU_ITEM_SCALE_X;
    unsigned node = menu_row[row];
    const char *label = item_name(item_on_row(row));
    assert(label);
    int left = 0, right = 0;
    struct row_value val;
    int ok = 1;
    if (row_may_have_value(item_on_row(row)) && menu_row_value(label, &val, &left, &right)) {
        unsigned full = (unsigned)(val.text - label) - 2U;
        /* Names and values use their ordinary letters. Long content has a
         * bounded visible window instead of being horizontally squeezed. */
        if (!val.label || val.label > full || !val.room || val.room > val.length ||
            text_scale_x != MENU_ITEM_SCALE_X ||
            left + (int)val.label * 6 * MENU_ITEM_SCALE_X >
                right - (int)val.room * 6 * MENU_ITEM_SCALE_X)
            ok = 0;
    } else if (string_length(label) > row_text_limit()) {
        ok = 0;
    }
    text_scale_x = MENU_ITEM_SCALE_X;
    if (!ok) {
        fprintf(stderr, "row does not fit: language %u node %u\n", language, node);
        held++;
        return;
    }
    rectangle(0, 0, 720, 480, pal->background);
    draw_list_row(row, row % MENU_PAGE_ROWS, pal);
    unsigned pixels = 0;
    int top = MENU_CONTENT_Y + (row % MENU_PAGE_ROWS) * MENU_ROW_SPACING;
    for (int y = top; y < top + MENU_ROW_H; y++)
        for (int x = MENU_TEXT_X - 8; x < MENU_CONTENT_RIGHT; x++)
            if (((u32 *)film_screen)[y * 720 + x] == pal->ink) pixels++;
    if (!pixels) {
        fprintf(stderr, "row has no ink: language %u node %u\n", language, node);
        held++;
        return;
    }
    if (is_choice) choice_checks++; else rows++;

    const char *note = selected_note();
    if (note && *note) {
        unsigned n = (unsigned)string_length(note), cut = 0;
        for (unsigned i = 0; i < n && i <= MENU_STATUS_TEXT_LIMIT; i++)
            if (note[i] == ' ') cut = i;
        if (n > MENU_STATUS_TEXT_LIMIT) {
            if (!cut) cut = MENU_STATUS_TEXT_LIMIT;
            if (n - cut - (note[cut] == ' ') > MENU_STATUS_TEXT_LIMIT) {
                fprintf(stderr, "note does not fit: language %u node %u\n", language, node);
                held++;
                return;
            }
        }
        rectangle(0, 0, 720, 480, pal->background);
        note_above = 0;
        draw_pending_status(pal);
        unsigned ink = 0;
        int outside = 0;
        for (int y = 0; y < 480; y++)
            for (int x = 0; x < 720; x++)
                if (((u32 *)film_screen)[y * 720 + x] == pal->muted) {
                    ink++;
                    if (x < MENU_FOOTER_X || x >= MENU_FOOTER_X + MENU_TOP_BAR_WIDTH ||
                        y < MENU_FOOTER_Y || y >= MENU_HELP_TOP) outside = 1;
                }
        if (!ink || outside) {
            fprintf(stderr, "note ink outside its strip: language %u node %u\n", language, node);
            held++;
            return;
        }
        notes++;
    }
}

static void visit(const struct launcher_palette *pal, u32 page)
{
    view = VIEW_MENU;
    menu_page = page;
    menu_row_count = menu_page_rows(page, menu_row, &menu_row_muted);
    unsigned kids[MENU_ROWS_MAX], n = 0;
    pages++;
    for (unsigned r = 0; r < menu_row_count; r++) {
        unsigned node = menu_row[r];
        if (node >= MENU_NODE_COUNT || row_is_muted(r)) continue;
        if (menu_node[node].kind == MENU_KIND_PAGE) kids[n++] = node;
        if (menu_node[node].kind == MENU_KIND_SETTING) {
            u32 s = menu_node[node].target;
            /* These are numeric or separately maintained/special choices. Do
             * not change lock settings, theme selection, card state or power. */
            if (s == SETTING_LOCK_MODE || s == SETTING_LOCK_CODE || s == SETTING_LOOK_THEME ||
                s == SETTING_RECENT_GAMES || s == SETTING_CHARGE_LIMIT) continue;
            for (unsigned v = 0; v < menu_setting[s].count; v++) {
                setting_text[s][0] = 0;
                set_setting_value(node, v);
                check_row(pal, r, 1);
            }
        } else {
            check_row(pal, r, 0);
        }
    }
    for (unsigned k = 0; k < n; k++) visit(pal, kids[k]);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    film_root = argv[1];
    fb = film_screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready = 1;
    catalog_load_result = 1;
    struct launcher_palette p;
    load_launcher_palette(&p);
    for (unsigned l = 0; l < menu_setting[SETTING_LANGUAGE].count; l++) {
        assert(use_language(l));
        memset(setting_text, 0, sizeof(setting_text));
        visit(&p, 0);
    }
    printf("rows=%u choices=%u notes=%u held=%u pages=%u\n", rows, choice_checks, notes, held, pages);
    assert(rows && choice_checks && notes && pages);
    return held != 0;
}
