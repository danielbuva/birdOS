/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The page title and the text explaining a choice are always in the smooth
 * face. The active row, or its value when it has one, is made of blocks. */

static const char *toast_sentence(const char *words, char *out, u32 size);

struct cube_row {
    const char *name, *value;
    char label[MENU_TEXT_MAX+4U];
    int changes, quiet;
};

static void cube_read_row(struct cube_row *line, u32 row) {
    line->quiet = 0;
    if (view == VIEW_CHOICES) {
        line->name = menu_word[row ? WORD_POWER : WORD_EMULATOR];
        line->value = row ? choices_power_text() : choices_core_text();
        line->changes = 1;
        return;
    }
    u32 item = item_on_row(row);
    line->name = item_name(item);
    if (!line->name) line->name = "";
    line->quiet = row_is_muted(row);
    line->changes = 0;
    line->value = 0;
    if (view == VIEW_ADD && add_row_is_member(row)) line->value = "*";
    if (view != VIEW_MENU || item < ITEM_NODE || item >= ITEM_SYSTEM) return;
    line->changes = node_changes_here(item & ITEM_INDEX);
    struct row_value parts;
    if (!row_value_of(line->name, &parts)) return;
    u32 bytes = (u32)(parts.text - line->name) - 2U;
    if (bytes >= sizeof(line->label)) bytes = sizeof(line->label)-1U;
    for (u32 i = 0; i < bytes; i++) line->label[i] = line->name[i];
    line->label[bytes] = 0;
    line->name = line->label;
    line->value = parts.text;
}

static void cube_arrow(int x, int y, int way, u32 color) {
    for (int j = -10; j <= 10; j++) {
        int u = j < 0 ? -j : j;
        cube_fill(x - way*u - 2, y+j, 4, 1, color, 256U);
    }
}

static void cube_indexes(int x, int y, u32 chosen, u32 count, u32 color) {
    char words[32];
    u32 n = append_number(words, 0U, chosen+1U);
    n = append_text(words, n, " / ");
    append_number(words, n, count);
    cube_middle(&cube_small, x, y, 178, words, color, 256U);
}

static void cube_search(struct cube_ink ink, u32 age) {
    char words[SEARCH_LETTERS+1];
    u32 i = 0;
    for (; i < search_length && i+1 < sizeof(words); i++) words[i] = search_query[i];
    words[i] = 0;
    if (i) cube_letters(words, 360, 52, 550, 6, 1, ink.front, 256U, age, 0);
    else cube_caption(360, 52, 535, menu_word[WORD_SEARCH_HINT], 0xf6f6ffU, 256U);

    if (search_length && !search_count)
        cube_caption(360, 144, 530, menu_word[WORD_NO_MATCH], ink.text, 256U);
    u32 first = selection == SEARCH_KEYS ? 0U : selection/4U*4U;
    for (u32 j = first; j < search_count && j < first+4U; j++) {
        int y = 103 + (int)(j-first)*34, lit = selection == j;
        const char *name = item_name(item_on_row(j));
        if (!name) continue;
        if (lit) {
            cube_letters(name, 360, y, 580, 4, 1, ink.front, 256U, age, 0);
            look_chosen(y-16, y+16);
        } else cube_middle(&cube_small, 360, y, 576, name, 0xc4c6d2U, 256U);
    }
    if (selection != SEARCH_KEYS && selection < search_count) {
        const char *note = selected_note();
        if (note) cube_middle(&cube_small, 360, 236, 560, note, ink.text, 256U);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 108 + (int)search_key_column(key)*56 + (wide ? 28 : 0);
        int y = 271 + (int)search_key_row(key)*41;
        int width = wide ? 106 : 50;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *label = !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        if (lit) {
            cube_fill(x-width/2, y-18, width, 36, ink.front, 196U);
            cube_fill(x-width/2, y-18, width, 2, ink.text, 256U);
            look_chosen(y-18, y+18);
        }
        cube_middle(wide ? &cube_small : &cube_big, x, y, width, label,
                    lit ? 0xffffffU : 0xc6c6deU, 256U);
    }
}

static void cube_page(u32 root, u32 age, float enter, u32 alpha) {
    struct cube_ink ink = cube_ink(root);
    if (view == VIEW_SEARCH) {
        cube_search(ink, age);
        return;
    }
    u32 count = current_count();
    const char *title = view == VIEW_CHOICES ? item_name(choices.item)
                      : view == VIEW_ADD ? item_name(add_item) : cube_place(root);
    const char *note = count ? selected_note() : 0;
    if (!count || selection >= count) {
        cube_caption(360, 210, 618, menu_word[WORD_LOADING], 0xe0e0f0U, 256U);
        return;
    }

    struct cube_row chosen;
    cube_read_row(&chosen, selection);
    int values = (chosen.value || chosen.changes) && view != VIEW_ADD;
    u32 shown = values ? 2U : 4U;
    if (shown > count) shown = count;
    u32 first = values ? selection/2U*2U : selection ? selection-1U : 0U;
    if (values && first != selection && selection+1U < count) {
        struct cube_row before;
        cube_read_row(&before, first);
        if (!before.value && !before.changes) first = selection;
    }
    if (first+shown > count) first = count-shown;
    int at = (int)(selection-first);
    int y = values ? 180 + 143*at : 140 + at*68;
    int center = 360;
    int size = 10;
    int wide = values ? 464 : 589;
    const char *focus = values && chosen.value ? chosen.value : chosen.name;
    if (count == 1) y = 229;
    else if (count == 2 && !values) y = 162 + at*124;
    else if (count == 3 && !values) y = 147 + at*94;

    struct cube_flight target;
    if (enter < 1.0f) {
        target.enter = enter;
        target.count = 0;
        target.center = y;
        target.half = (int)string_length(focus)*3*size;
        if (target.half > wide/2) target.half = wide/2;
        target.row_step = values ? 143 : shown == 2 ? 124 : shown == 3 ? 94 : 72;
        target.above = at;
        target.below = (int)shown-1-at;
        cube_letters(focus, center, y, wide, size, 1, ink.front, alpha, age, &target);
        cube_orbit(&target, ink.front);
    }
    if (title) {
        if (view == VIEW_CHOICES || view == VIEW_ADD)
            cube_middle(&cube_big, 360, 51, 545, title, 0xfaf8ffU, alpha);
        else cube_caption(360, 51, 532, title, 0xfaf8ffU, alpha);
    }
    if (note && *note) {
        char sentence[172];
        const char *line = cube_coded(note) || look_marked(note) ? note :
                           toast_sentence(note, sentence, sizeof(sentence));
        cube_middle(&cube_small, 360, 84, 623, line, 0xf3f1fcU, alpha);
    }
    for (u32 i = first; i < first+shown; i++) {
        int lit = i == selection;
        int diff = (int)i - (int)selection;
        struct cube_row row;
        cube_read_row(&row, i);
        u32 color = lit ? ink.front : ink.dark;
        struct cube_flight *flight = lit && enter < 1.0f && target.count ? &target : 0;
        u32 a = row.quiet ? alpha/3U : alpha;
        int mid = y;
        if (values) {
            mid += diff*143;
            if (row.value) {
                cube_caption(360, mid-59, 504, row.name, ink.text, a);
                cube_letters(row.value, center, mid, wide, 10, lit, color, a, age, flight);
            } else {
                cube_letters(row.name, center, mid, wide, 7, lit, color, a, age, flight);
            }
            if (row.changes) {
                u32 c = cube_mix(0, lit ? ink.text : ink.dark, a);
                cube_arrow(106, mid, -1, c);
                cube_arrow(614, mid, 1, c);
            }
        } else {
            mid += diff*(shown == 2 ? 124 : shown == 3 ? 94 : 68);
            if (shown == 4 && diff) mid += diff < 0 ? -12 : 12;
            int normal = 7;
            if (row.value && view != VIEW_ADD) {
                cube_middle(&cube_small, 205, mid, 262, row.name, ink.text, a);
                cube_letters(row.value, 485, mid, 253, normal, 0, color, a, age, 0);
            } else {
                cube_letters(row.name, 360, mid, 589, lit ? size : normal, lit, color, a, age, flight);
                if (row.value) cube_middle(&cube_big, 49, mid, 48, row.value, ink.text, a);
            }
            if (row.changes) {
                cube_arrow(329, mid, -1, color);
                cube_arrow(634, mid, 1, color);
            }
        }
        if (lit) look_chosen(mid-(values ? 78 : 38), mid+39);
    }
    if (count > shown) cube_indexes(360, 402, selection, count, 0xc1bfceU);
}
