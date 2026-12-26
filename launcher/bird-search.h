/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Games by name, typed with the buttons (docs/MENU.md, Search). Part of
 * bird-launcher.c, which includes it after its drawing functions.
 *
 * The screen is one row for what was typed, four of results and a keyboard of
 * four rows. An added letter searches the results already on the screen
 * and the pages after them. Erasing or changing cards starts over.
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

/* One bit per position in the query. A bit in 'active' means the part of a
 * word through that position just matched. Each letter advances every such
 * match and tries every word's first letter too. Spaces in the query leave
 * holes so a match can't carry into the next word. */
_Static_assert(SEARCH_MAX < 32U, "the search query must fit in one word");
struct search_pattern {
    u32 letters[256], start, end, first_end;
};

static __attribute__((noinline, minsize)) void search_prepare(struct search_pattern *p) {
    for (u32 c = 0U; c < 256U; c++)
        p->letters[c] = (c | 32U) - 'a' < 26U || c - '0' < 10U ? 0U : (u32)-1;
    p->start = p->end = 0U;
    for (u32 i = 0U; i < search_length; i++) {
        u32 c = (u8)search_query[i], bit = 1U << i;
        if (c == ' ') continue;
        p->letters[c] |= bit;
        if (c - 'A' < 26U) p->letters[c + 32U] |= bit;
        if (!i || search_query[i - 1U] == ' ') p->start |= bit;
        if (i + 1U == search_length || search_query[i + 1U] == ' ') p->end |= bit;
    }
    p->first_end = p->end & (0U - p->end);
}

/* Scan the whole name without making a shortened copy. Signs are ignored.
 * Only a space starts a new word. A later match can outrank a substring. */
static __attribute__((noinline)) u32 search_rank(
    const char *name, const struct search_pattern *p) {
    u32 active = 0U, missing = p->end, rank = 2U;
    u32 first = 1U, starts = 0U, gap = 1U;
    for (; *name; name++) {
        u32 mask = p->letters[(u8)*name];
        if (mask == (u32)-1) {
            if (*name == ' ') gap = 1U;
            continue;
        }
        active = ((active << 1) | p->start) & mask;
        starts = (starts << 1) | gap;
        gap = 0U;
        missing &= ~active;
        if (active & p->first_end) {
            if (first & p->first_end) rank = 0U;
            else if (rank == 2U && (starts & p->first_end)) rank = 1U;
        }
        if (!missing && rank < 2U) break;
        first <<= 1;
    }
    return missing || !p->end ? 3U : rank;
}

/* A kid's menu finds only what it shows: favorite games and the games of a
 * favorite system. */
static __attribute__((noinline, minsize)) int kid_may_play(u32 game) {
    return menu_lock != MENU_LOCK_KIDS || is_favorite(game) ||
           is_item_favorite(ITEM_SYSTEM | catalog_entry_system(game));
}

/* Kids can pick a favorite game or any game in a favorite system.
 * Merge the two in catalog order, skipping individual stars inside
 * those systems. Search and Random must offer the same games. */
struct kid_list {
    u64 systems[CATALOG_SYSTEM_CAPACITY / 64U];
    u32 word, favorite;
};

static __attribute__((noinline, minsize)) void kid_begin(struct kid_list *list) {
    list->word = list->favorite = 0U;
    for (u32 i = 0; i < CATALOG_SYSTEM_CAPACITY / 64U; i++) list->systems[i] = 0U;
    for (u32 i = 0; i < favorite_place_count; i++) {
        u32 s = favorite_places[i] - ITEM_SYSTEM;
        if (s < catalog.system_count) list->systems[s >> 6] |= 1UL << (s & 63U);
    }
}

/* The next group is either a slice of favorite_indices or a whole
 * system starting at first. A zero count means the list is exhausted. */
static __attribute__((noinline, minsize)) u32 kid_next(
    struct kid_list *list, const u16 **indices, u32 *first) {
    u32 at = list->favorite;
    while (list->word < CATALOG_SYSTEM_CAPACITY / 64U) {
        u64 *bits = &list->systems[list->word];
        if (!*bits) {
            list->word++;
            continue;
        }
        u32 s = list->word * 64U + (u32)__builtin_ctzl(*bits);
        *first = catalog_system_first(s);
        if (at < favorite_count && favorite_indices[at] < *first) {
            *indices = favorite_indices + at;
            list->favorite = game_index_lower_bound(favorite_indices, favorite_count, *first);
            return list->favorite - at;
        }
        *bits &= *bits - 1U;
        u32 count = catalog_system_entry_count(s);
        if (!count) continue;
        if (at < favorite_count && favorite_indices[at] < *first + count)
            list->favorite = game_index_lower_bound(favorite_indices, favorite_count, *first + count);
        *indices = 0;
        return count;
    }
    *indices = favorite_indices + at;
    list->favorite = favorite_count;
    return favorite_count - at;
}

/* Each of the three groups is sorted by game number. Keep its end so the
 * highlighted game can be found again after the catalog changes. */
static u32 search_end[3];

/* An added letter can only remove matches or change their rank. The old
 * results are in rank order, so collect the new ones by game number. Each
 * bit names a matching game, each bit in 'used' a nonempty word of bits.
 * Empty both as we publish the rows in rank and then library order. */
static __attribute__((noinline, minsize)) void search_filter(int narrower) {
    static u64 hits[CATALOG_ENTRY_CAPACITY / 64U][3];
    static u64 used[3][CATALOG_ENTRY_CAPACITY / 4096U];
    struct search_pattern p;
    struct kid_list kids;
    int restricted = menu_lock == MENU_LOCK_KIDS;
    u32 count = narrower ? search_count : catalog.entry_count;
    search_count = 0U;
    if (!search_length || !count) return;
    search_prepare(&p);
    const u16 *indices = narrower ? search_result : 0;
    u32 first = 0U;
    if (restricted) kid_begin(&kids);
    do {
        if (restricted && !narrower) count = kid_next(&kids, &indices, &first);
        for (u32 i = 0U; i < count; i++) {
            u32 game = indices ? indices[i] : first + i;
            if (restricted && narrower) {
                u32 s = catalog_entry_system(game);
                if (!(kids.systems[s >> 6] >> (s & 63U) & 1U) && !is_favorite(game)) continue;
            }
            u32 rank = search_rank(catalog_entry_name(game), &p);
            if (rank == 3U) continue;
            hits[game >> 6][rank] |= 1UL << (game & 63U);
            used[rank][game >> 12] |= 1UL << ((game >> 6) & 63U);
        }
    } while (restricted && !narrower && count);
    for (u32 rank = 0U; rank < 3U; rank++) {
        for (u32 i = 0U; i < (catalog.entry_count + 4095U) / 4096U; i++) {
            u64 words = used[rank][i];
            used[rank][i] = 0U;
            for (; words; words &= words - 1U) {
                u32 word = i * 64U + (u32)__builtin_ctzl(words);
                u64 bits = hits[word][rank];
                hits[word][rank] = 0U;
                for (; bits; bits &= bits - 1U)
                    search_result[search_count++] = (u16)(word * 64U + (u32)__builtin_ctzl(bits));
            }
        }
        search_end[rank] = search_count;
    }
}

static void search_run(void) {
    search_filter(0);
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
        search_run();
    } else if (search_length < SEARCH_MAX) {
        if (key == SEARCH_KEY_SPACE) {
            if (!search_length || search_query[search_length - 1U] == ' ') return;
            search_query[search_length++] = ' ';
        } else {
            search_query[search_length++] =
                (char)(key < 26U ? 'A' + key : '0' + key - 26U);
            search_filter(search_length > 1U);
        }
    }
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
