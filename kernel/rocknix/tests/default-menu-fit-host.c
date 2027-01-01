/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Render the ordinary, reachable fixed pages of an empty, generated card.
 * Setting choices are composed in memory, not selected by an actual button. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>
#include "screen-text-audit.h"

static unsigned rows, choice_checks, notes, held, pages, audit_runs, allowed_cuts, reported_cuts, headers, helps;
static int current_choice;

static void audit_check(const char *part, unsigned node)
{
    struct screen_text_result r=screen_text_result();
    audit_runs+=r.runs;
    allowed_cuts+=r.allowed_cuts;
    if(r.cuts) {
        printf("CUT %s %u %s %d %u\n",part,language,
               menu_node[node].key ? menu_node[node].key : "home",current_choice,r.cuts);
        reported_cuts+=r.cuts;
    }
    if(r.box||r.screen||r.overlaps||r.missing) {
        fprintf(stderr,"audit %s: language %u node %u box %u screen %u overlap %u glyph %u\n",
                part,language,node,r.box,r.screen,r.overlaps,r.missing);
        held++;
    }
}

static void check_row(const struct launcher_palette *pal, u32 row, int choice)
{
    current_choice=choice;
    selection = row;
    reset_selected_text_scroll();
    text_scale_x = MENU_ITEM_SCALE_X;
    unsigned node = menu_row[row];
    const char *label = item_name(item_on_row(row));
    assert(label);
    int left = 0, right = 0;
    struct row_value val;
    int ok = 1, scroll_value = 0;
    if (row_may_have_value(item_on_row(row)) && menu_row_value(label, &val, &left, &right)) {
        unsigned full = (unsigned)(val.text - label) - 2U;
        scroll_value = val.label == full && val.length > val.room;
        /* Names and values use their ordinary letters. Long content has a
         * bounded visible window instead of being horizontally squeezed. */
        if (!val.label || val.label > full || !val.room || val.room > val.length ||
            text_scale_x != MENU_ITEM_SCALE_X ||
            left + (int)val.label * 6 * MENU_ITEM_SCALE_X >
                right - (int)val.room * 6 * MENU_VALUE_SCALE)
            ok = 0;
    } else if (string_length(label) > row_text_limit(rows_have_pictures())) {
        ok = 0;
    }
    text_scale_x = MENU_ITEM_SCALE_X;
    if (!ok) {
        fprintf(stderr, "row does not fit: language %u node %u\n", language, node);
        held++;
        return;
    }
    int top = MENU_CONTENT_Y + (row % MENU_PAGE_ROWS) * MENU_ROW_SPACING;
    screen_text_frame("menu row");
    screen_text_box(MENU_ROW_LEFT,top,MENU_ROW_WIDTH,MENU_ROW_H);
    screen_text_allow_cut(scroll_value);
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, pal->background);
    draw_list_row(row, row % MENU_PAGE_ROWS, pal);
    audit_check("row",node);
    unsigned pixels = 0;
    for (int y = top; y < top + MENU_ROW_H; y++)
        for (int x = MENU_TEXT_X - 8; x < MENU_CONTENT_RIGHT; x++)
            if (((u32 *)film_screen)[y * RG34XX_FB_WIDTH + x] == pal->ink) pixels++;
    if (!pixels) {
        fprintf(stderr, "row has no ink: language %u node %u\n", language, node);
        held++;
        return;
    }
    if (choice>=0) choice_checks++; else rows++;

    /* Each selected ordinary row also presents its actual button help. */
    screen_text_frame("menu help");
    screen_text_box(0,MENU_HELP_TOP,RG34XX_FB_WIDTH,RG34XX_FB_HEIGHT-MENU_HELP_TOP);
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, pal->background);
    draw_help(pal);
    audit_check("help",node);
    helps++;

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
        screen_text_frame("menu note");
        screen_text_box(MENU_FOOTER_X,MENU_FOOTER_Y,MENU_TOP_BAR_WIDTH,MENU_HELP_TOP-MENU_FOOTER_Y);
        rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, pal->background);
        note_above = 0;
        draw_pending_status(pal);
        audit_check("note",node);
        unsigned ink = 0;
        int outside = 0;
        for (int y = 0; y < RG34XX_FB_HEIGHT; y++)
            for (int x = 0; x < RG34XX_FB_WIDTH; x++)
                if (((u32 *)film_screen)[y * RG34XX_FB_WIDTH + x] == pal->muted) {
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
    selection=0;
    current_choice=-1;
    screen_text_frame("menu header");
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, pal->background);
    if(page) {
        screen_text_box(SIDEBAR_X,SIDEBAR_Y,SIDEBAR_WIDTH,MENU_CONTENT_H);
        draw_sidebar_label(pal);
        audit_check("sidebar",page);
        screen_text_frame("menu breadcrumb");
        screen_text_box(MENU_TOP_BAR_X,MENU_TOP_BAR_Y,MENU_TOP_BAR_WIDTH,MENU_TOP_BAR_H);
        draw_breadcrumb(pal);
        audit_check("breadcrumb",page);
        headers++;
    }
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
                check_row(pal, r, (int)v);
            }
        } else {
            check_row(pal, r, -1);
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
    printf("rows=%u choices=%u notes=%u held=%u pages=%u headers=%u helps=%u text_runs=%u allowed_cuts=%u reported_cuts=%u\n", rows, choice_checks, notes, held, pages, headers, helps, audit_runs, allowed_cuts, reported_cuts);
    assert(rows && choice_checks && notes && pages);
    return held != 0;
}
