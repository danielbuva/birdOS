/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Back on the same row after the card's list was replaced behind an open game
 * (docs/MENU.md, After a game). Part of bird-launcher.c.
 *
 * The record of the menu's place holds numbers, and in another list they mean
 * other rows. So the menu that is left also writes what its row stands for, as
 * the line that Favorites would hold: a file, app:NAME or SYSTEM NAME. The next
 * menu reads that line only when the record's list isn't the one it has. */

/* The menu is left. Only now, so a move writes nothing more. */
static __attribute__((noinline, minsize)) void save_return_row(void) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 item = view == VIEW_ADD ? add_item
               : view == VIEW_CHOICES ? choices_item() : item_on_row(selection);
    u32 length = item < ITEM_COLLECTION && item_exists(item) ? item_line(item, line) : 0U;
    if (!length || ui_resume_fd < 0 ||
        sys_pwrite(ui_resume_fd, line, length, sizeof(struct ui_resume_state)) != (long)length)
        return;
    /* Last: a record without it has no line, whatever an older menu left behind it. */
    (void)sys_pwrite(ui_resume_fd, &length, sizeof(length),
                     __builtin_offsetof(struct ui_resume_state, line_bytes));
}

static u32 return_item = ITEM_NONE; /* ITEM_NONE: the new list doesn't have it */
static u32 return_row;

/* The row of that thing in the open list. One that is gone leaves the row where
 * it was, or the last one. Favorites and Recent are read after the first
 * picture, so a person may have moved on by then. */
static __attribute__((noinline, minsize)) void go_to_return_row(void) {
    u32 count = current_count(), row;
    if (selection != return_row || selection == SEARCH_KEYS) return;
    if (!count) {
        if (view == VIEW_SEARCH) selection = SEARCH_KEYS;
        return;
    }
    for (row = 0U; return_item != ITEM_NONE && row < count; row++)
        if (item_on_row(row) == return_item) {
            selection = row;
            return;
        }
    if (selection >= count) selection = count - 1U;
}

/* The first file of a list that is in the same folder, or `count`. A console's
 * folders all show in one list, so there it is the one below the root. */
static __attribute__((noinline, minsize)) u32 same_folder(
    const char *line, u32 length, const char *(*path_of)(u32), u32 count) {
    u32 end = path_of == catalog_entry_path ? (u32)sizeof(ROM_ROOT) : length, index;
    if (path_of == catalog_entry_path)
        while (end < length && line[end++] != '/') {} /* with its slash: GB isn't GBA */
    else
        while (end && line[end - 1U] != '/') end--;
    for (index = 0U; index < count; index++) {
        const char *path = path_of(index);
        u32 at = 0U;
        while (at < end && path[at] == line[at]) at++;
        if (at == end) break;
    }
    return index;
}

/* The record's numbers, as the list of now has them. 0: Home. */
static __attribute__((noinline, minsize)) int read_return_row(
    int fd, struct ui_resume_state *state) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 length = state->line_bytes, found;
    if (!length || length > CATALOG_PATH_MAX_BYTES ||
        sys_read(fd, line, length) != (long)length)
        return 0;
    line[length] = 0;
    return_item = find_item(line, length);
    return_row = state->selection;
    state->selection = state->view == VIEW_SEARCH ? SEARCH_KEYS : 0U; /* it fits any list */
    if (state->view == VIEW_GAMES) {
        found = return_item < ITEM_MEDIA
                    ? return_item
                    : same_folder(line, length, catalog_entry_path, catalog.entry_count);
        if (found < catalog.entry_count) {
            state->active_index = catalog_entry_system(found);
        } else { /* that console has no game left */
            if (state->lock == MENU_LOCK_KIDS) return 0;
            state->view = VIEW_SYSTEMS;
            return_row = 0U;
        }
    } else if (state->view == VIEW_MEDIA_ENTRIES) {
        found = return_item >= ITEM_MEDIA && return_item < ITEM_NODE
                    ? return_item & ITEM_INDEX
                    : same_folder(line, length, catalog_media_entry_path, catalog.media_entry_count);
        if (found >= catalog.media_entry_count) return 0;
        state->active_index = catalog_media_entry_category(found);
    } else if (state->view == VIEW_FAVORITES || state->view == VIEW_RECENT) {
        state->selection = return_row;
    }
    return 1;
}
