/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Games by name, typed with the buttons (docs/MENU.md, Search). Part of
 * bird-launcher.c, which includes it after its drawing functions.
 *
 * The screen is one row for what was typed, four of results and a keyboard of
 * four rows. Every letter filters the whole library again: a few thousand
 * names take well under a millisecond, so there is no index to build or keep.
 *
 * The selection is the result row, or SEARCH_KEYS while the keyboard has the
 * highlight, so A, Y and the footer treat a result as any other game. */

#define SEARCH_LETTERS 36U /* A to Z and 0 to 9 */
#define SEARCH_KEY_SPACE 36U
#define SEARCH_KEY_ERASE 37U
#define SEARCH_KEY_COUNT 38U
#define SEARCH_COLUMNS 10U
#define SEARCH_KEY_ROWS 4U
#define SEARCH_FIRST_KEY_ROW (1U + SEARCH_ROWS)
#define SEARCH_KEY_WIDTH (MENU_ROW_WIDTH / (int)SEARCH_COLUMNS)

/* Letters and digits of a name, capitals, and where its words begin. Signs are
 * left out, so PACMAN finds PAC-MAN. */
static __attribute__((noinline, minsize)) u32 search_fold(
    const char *name, char *letters, u8 *starts, u32 room) {
    u32 length = 0U;
    int gap = 1;
    for (; *name && length < room; name++) {
        char c = *name;
        if (c >= 'a' && c <= 'z') c = (char)(c - 32);
        if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))) {
            if (c == ' ') gap = 1;
            continue;
        }
        starts[length] = (u8)gap;
        letters[length++] = c;
        gap = 0;
    }
    return length;
}

/* 0 the name begins with the first word typed, 1 one of its words does, 2 every
 * word is somewhere in it, 3 it is not a match. */
static __attribute__((noinline, minsize)) u32 search_rank(const char *name) {
    char letters[96];
    u8 starts[96];
    u32 length = search_fold(name, letters, starts, sizeof(letters));
    u32 rank = 3U, at = 0U;
    while (at < search_length) {
        u32 size = 0U, found = 0U;
        while (at + size < search_length && search_query[at + size] != ' ') size++;
        for (u32 from = 0U; from + size <= length; from++) {
            u32 i = 0U;
            while (i < size && letters[from + i] == search_query[at + i]) i++;
            if (i != size) continue;
            if (!found) found = 3U;
            if (!at) {
                if (!from) rank = 0U;
                else if (starts[from] && rank > 1U) rank = 1U;
                else if (rank > 2U) rank = 2U;
                if (rank) continue;
            }
            break;
        }
        if (!found) return 3U;
        at += size;
        while (at < search_length && search_query[at] == ' ') at++;
    }
    return rank;
}

/* A kid's menu finds only what it shows: favorite games and the games of a
 * favorite system. */
static __attribute__((noinline, minsize)) int kid_may_play(u32 game) {
    return menu_lock != MENU_LOCK_KIDS || is_favorite(game) ||
           is_item_favorite(ITEM_SYSTEM | catalog_entry_system(game));
}

/* Best matches first, each kind in the library's own order. */
static __attribute__((noinline, minsize)) void search_run(void) {
    static u8 ranks[CATALOG_ENTRY_CAPACITY];
    u32 count = catalog.entry_count < CATALOG_ENTRY_CAPACITY
                    ? catalog.entry_count : CATALOG_ENTRY_CAPACITY;
    search_count = 0U;
    if (!search_length) return;
    for (u32 i = 0U; i < count; i++)
        ranks[i] = (u8)(kid_may_play(i) ? search_rank(catalog_entry_name(i)) : 3U);
    for (u32 rank = 0U; rank < 3U; rank++)
        for (u32 i = 0U; i < count; i++)
            if (ranks[i] == rank) search_result[search_count++] = (u16)i;
}

static __attribute__((noinline, minsize)) void search_open(void) {
    search_length = 0U;
    search_count = 0U;
    search_key = 0U;
    selection = SEARCH_KEYS;
}

static const char *search_note(void) {
    u32 item = item_on_row(selection);
    return item < ITEM_MEDIA
               ? catalog_system_name(catalog_entry_system(item)) : 0;
}

/* Where a key is, in cells of the grid. */
static u32 search_key_column(u32 key) {
    if (key == SEARCH_KEY_SPACE) return 6U;
    if (key == SEARCH_KEY_ERASE) return 8U;
    return key % SEARCH_COLUMNS;
}

static u32 search_key_row(u32 key) {
    return key < SEARCH_LETTERS ? key / SEARCH_COLUMNS : SEARCH_KEY_ROWS - 1U;
}

static __attribute__((noinline, minsize)) u32 search_key_at(u32 row, u32 column) {
    u32 key = row * SEARCH_COLUMNS + column;
    if (row < SEARCH_KEY_ROWS - 1U || key < SEARCH_LETTERS) return key;
    return column < 8U ? SEARCH_KEY_SPACE : SEARCH_KEY_ERASE;
}

static __attribute__((noinline, minsize)) void search_draw_key(
    u32 key, const struct launcher_palette *palette) {
    int x = MENU_ROW_LEFT + (int)search_key_column(key) * SEARCH_KEY_WIDTH;
    int y = MENU_CONTENT_Y +
            (int)(SEARCH_FIRST_KEY_ROW + search_key_row(key)) * MENU_ROW_SPACING;
    int width = key < SEARCH_LETTERS ? SEARCH_KEY_WIDTH : 2 * SEARCH_KEY_WIDTH;
    int lit = selection == SEARCH_KEYS && key == search_key;
    u32 tone = lit ? palette->ink : palette->primary;
    rectangle(x, y, width, MENU_ROW_H,
              lit ? palette->selected : palette->menu_panel);
    if (key < SEARCH_LETTERS) {
        char c = (char)(key < 26U ? 'A' + key : '0' + key - 26U);
        draw_character_scaled(x + (width - 5 * MENU_ITEM_SCALE_X) / 2, y + 5, c,
                              MENU_ITEM_SCALE_X, MENU_ITEM_SCALE_Y, tone);
    } else {
        const char *label = menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE
                                                              : WORD_ERASE];
        draw_text(x + (width - (int)string_length(label) * 6 * MENU_LABEL_SCALE) / 2,
                  y + 9, label, MENU_LABEL_SCALE, tone);
    }
}

/* What was typed, with a cursor, and how many games match. */
static __attribute__((noinline, minsize)) void search_draw_query(
    const struct launcher_palette *palette) {
    char text[SEARCH_MAX + 8U];
    int y = MENU_CONTENT_Y + 5;
    u32 length = 0U;
    rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y, MENU_ROW_WIDTH, MENU_ROW_H,
              palette->menu_panel);
    if (!search_length) {
        draw_text(MENU_TEXT_X, y + 4, menu_word[WORD_SEARCH_HINT],
                  MENU_LABEL_SCALE, palette->muted);
        return;
    }
    while (length < search_length) {
        text[length] = search_query[length];
        length++;
    }
    text[length] = 0;
    draw_item_text(MENU_TEXT_X, y, text, palette->primary);
    rectangle(MENU_TEXT_X + (int)length * 6 * MENU_ITEM_SCALE_X, y + 18,
              5 * MENU_ITEM_SCALE_X, 3, palette->primary);
    if (!search_count) {
        draw_text(MENU_TEXT_X, MENU_CONTENT_Y + MENU_ROW_SPACING + 9,
                  menu_word[WORD_NO_MATCH], MENU_LABEL_SCALE, palette->muted);
        return;
    }
    length = append_number(text, 0U, search_count);
    text[length] = 0;
    /* The count stands aside once the name reaches it. */
    if (search_length < 14U)
        draw_text(MENU_CONTENT_RIGHT - 8 - (int)length * 6 * MENU_LABEL_SCALE,
                  y + 4, text, MENU_LABEL_SCALE, palette->muted);
}

static __attribute__((noinline, minsize)) void search_draw(
    const struct launcher_palette *palette) {
    u32 first = selection == SEARCH_KEYS
                    ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    search_draw_query(palette);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        draw_list_row(first + i, 1U + i, palette);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++)
        search_draw_key(key, palette);
}

/* Only what a move changed: two keys, two rows, or all of the content. */
static __attribute__((noinline, minsize)) void search_update(u32 old_selection,
                                                             u32 old_key,
                                                             int typed) {
    struct launcher_palette palette;
    LOOK(if (look_frame()) return;)
    u32 old_first = old_selection / SEARCH_ROWS, first = selection / SEARCH_ROWS;
    load_launcher_palette(&palette);
    reset_selected_text_scroll();
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                              RENDER_INVALID_HELP;
    if (typed || (pending_render_invalid & RENDER_INVALID_CONTENT) ||
        (old_selection == SEARCH_KEYS ? selection != SEARCH_KEYS && first
                                      : selection == SEARCH_KEYS ? old_first
                                                                 : first != old_first)) {
        redraw_content_region(&palette);
    } else {
        if (old_selection == SEARCH_KEYS) {
            search_draw_key(old_key, &palette);
        } else {
            u32 row = 1U + old_selection % SEARCH_ROWS;
            rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y + (int)row * MENU_ROW_SPACING,
                      MENU_ROW_WIDTH, MENU_ROW_H, palette.menu_panel);
            draw_list_row(old_selection, row, &palette);
        }
        if (selection == SEARCH_KEYS)
            search_draw_key(search_key, &palette);
        else
            draw_list_row(selection, 1U + selection % SEARCH_ROWS, &palette);
    }
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static void search_type(u32 key) {
    if (key == SEARCH_KEY_ERASE) {
        if (search_length) search_length--;
    } else if (search_length < SEARCH_MAX) {
        if (key == SEARCH_KEY_SPACE) {
            if (!search_length || search_query[search_length - 1U] == ' ') return;
            search_query[search_length++] = ' ';
        } else {
            search_query[search_length++] =
                (char)(key < 26U ? 'A' + key : '0' + key - 26U);
        }
    }
    search_run();
}

/* A press on the search screen. Returns 0 to leave it to the menu: A, Y and B
 * on a result, B with nothing typed, and the Menu button. */
static __attribute__((noinline, minsize)) int search_input(u32 code) {
    u32 old_selection = selection, old_key = search_key;
    int keys = selection == SEARCH_KEYS, typed = 0;
    if (code == BTN_START) return keys; /* on a result: its choices */
    int up = code == BTN_DPAD_UP, down = code == BTN_DPAD_DOWN;
    int left = code == BTN_DPAD_LEFT, right = code == BTN_DPAD_RIGHT;
    int page = code == H700_BTN_TL ? -1 : code == H700_BTN_TR ? 1 : 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) return 0;
    if (keys) {
        u32 row = search_key_row(search_key);
        u32 column = search_key_column(search_key);
        if (left || right) {
            u32 width = search_key < SEARCH_LETTERS ? 1U : 2U;
            column = left ? (column + SEARCH_COLUMNS - 1U) % SEARCH_COLUMNS
                          : (column + width) % SEARCH_COLUMNS;
            search_key = search_key_at(row, column);
        } else if (up && !row && search_count) {
            selection = (search_count < SEARCH_ROWS ? search_count : SEARCH_ROWS) - 1U;
        } else if (down && row == SEARCH_KEY_ROWS - 1U && search_count) {
            selection = 0U;
        } else if (up || down) {
            row = (row + (up ? SEARCH_KEY_ROWS - 1U : 1U)) % SEARCH_KEY_ROWS;
            search_key = search_key_at(row, column);
        } else if (page && search_count) {
            selection = 0U;
        } else if (code == BTN_EAST) { /* A */
            search_type(search_key);
            typed = 1;
        } else if (code == BTN_SOUTH && search_length) { /* B */
            search_type(SEARCH_KEY_ERASE);
            typed = 1;
        } else if (code == BTN_SOUTH || code == BTN_MODE ||
                   code == BTN_SELECT) {
            return 0;
        } else {
            return 1;
        }
    } else if (up) {
        selection = selection ? selection - 1U : SEARCH_KEYS;
    } else if (down) {
        selection = selection + 1U < search_count ? selection + 1U : SEARCH_KEYS;
    } else if (page) {
        if (page < 0)
            selection = selection < SEARCH_ROWS ? 0U : selection - SEARCH_ROWS;
        else
            selection = selection + SEARCH_ROWS < search_count
                            ? selection + SEARCH_ROWS : search_count - 1U;
    } else if (code == BTN_SOUTH) { /* B */
        selection = SEARCH_KEYS;
    } else if (left || right) {
        return 1;
    } else {
        return 0;
    }
    if (typed) selection = SEARCH_KEYS;
    search_update(old_selection, old_key, typed);
    preserve_early_handoff_state();
    return 1;
}
