/* What Home holds, changed with Y (docs/MENU.md, Tiles): the "Add to" page has
 * a HOME row that puts the thing on a tile or takes it off, and Y on a tile
 * also moves it. The card's file is written whole and read again, so item tiles
 * are numbered as at the next start. Included once, after bird-collections.h. */
#ifndef BIRD_HOME_H
#define BIRD_HOME_H

#define HOME_ROW_ON 0U /* the HOME row: on Home or not */
#define HOME_ROW_EARLIER 1U
#define HOME_ROW_LATER 2U
#define HOME_NEW 255U  /* in a list to write: the thing being added */

static int store_setting(const char *temp, const char *path, const char *text);
static u32 read_setting(u32 index);

static u8 add_head[3];  /* the page's Home rows */
static u32 add_heads;
static u8 add_listable; /* it can be in Favorites and collections */
static u8 add_tile;     /* opened on this tile of home_tile, or HOME_MAX */

/* The tile that holds an item, or HOME_MAX. */
static __attribute__((noinline, minsize)) u32 home_place_of(u32 item) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 length = item_exists(item) && item < ITEM_COLLECTION ? item_line(item, line) : 0U;
    for (u32 i = 0U; i < home_count; i++) {
        u32 node = home_tile[i];
        if (node < HOME_TILE_FIRST ? item == (ITEM_NODE | node)
                                   : length && line_is(line, length, menu_node[node].app))
            return i;
    }
    return HOME_MAX;
}

/* Anything Favorites takes, and the roots. */
static int item_can_be_home(u32 item) {
    u32 node = item & ITEM_INDEX;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM && node && node <= MENU_ROOTS) return 1;
    return item_can_be_favorite(item);
}

/* Writes a list of tiles. 0: written. */
static __attribute__((noinline, minsize)) int write_home(const u8 *tile, u32 count,
                                                         const char *address,
                                                         const char *name) {
    static char text[HOME_TEXT_MAX];
    const struct menu_setting *setting = &menu_setting[SETTING_TILE_1];
    u32 length = 0U, was_root = 0U;
    for (u32 i = 0U; i < count; i++) {
        u32 node = tile[i], root = node && node <= MENU_ROOTS;
        /* A root's id is its key without menu-. */
        const char *id = root ? menu_node[node].key + 5
                              : node == HOME_NEW ? address : menu_node[node].app;
        const char *label = root ? 0 : node == HOME_NEW ? name : menu_node[node].label;
        u32 need = (i != 0U) + (u32)string_length(id) +
                   (label ? 1U + (u32)string_length(label) : 0U) + 1U; /* \n */
        /* The reader refuses a file of HOME_TEXT_MAX - 1 bytes or more. */
        if (length + need > HOME_TEXT_MAX - 2U) return 1;
        /* Roots share a line, as older builds wrote them. */
        if (i) length = append_text(text, length, root && was_root ? " " : "\n");
        length = append_text(text, length, id);
        if (label) {
            length = append_text(text, length, "\t");
            length = append_text(text, length, label);
        }
        was_root = root;
    }
    (void)append_text(text, length, "\n");
    if (store_setting(setting->temp, setting->path, text)) return 1;
    /* A changed tile keeps what was on screen and ends a made Home. */
    const char *style = menu_setting[SETTING_HOME_STYLE].path;
    if (read_setting(SETTING_HOME_STYLE)) (void)fixed_unlink(style);
    home_changed = 1U;
    return 0;
}

/* The rows of the "Add to" page: Favorites, each collection, a new one, and
 * last the HOME row, so the other rows stay where they were and Y, Up, A is
 * Home. Opened on a tile, the Home rows come first. */
static u32 add_rows(void) {
    return add_heads + (add_listable ? collection_count + 2U : 0U);
}

static u32 add_item_on_row(u32 row) {
    if (add_tile < HOME_MAX) {
        if (row < add_heads) return ITEM_HOME | add_head[row];
        row -= add_heads;
    }
    if (add_listable) {
        if (!row) return ITEM_NODE | MENU_NODE_FAVORITES;
        if (row <= collection_count) return ITEM_COLLECTION | (row - 1U);
        if (row == collection_count + 1U) return ITEM_NEW_COLLECTION;
        row -= collection_count + 2U;
    }
    return add_tile >= HOME_MAX && row < add_heads ? ITEM_HOME | HOME_ROW_ON : ITEM_NONE;
}

static int add_row_is_member(u32 row) {
    u32 item = add_item_on_row(row);
    if (item == (ITEM_HOME | HOME_ROW_ON))
        return add_tile < HOME_MAX || home_place_of(add_item) < HOME_MAX;
    if (item == (ITEM_NODE | MENU_NODE_FAVORITES)) return is_item_favorite(add_item);
    return item >= ITEM_COLLECTION && item < ITEM_NEW_COLLECTION &&
           (add_members >> (item & ITEM_INDEX) & 1U);
}

/* The Home rows for an item, on the tile it was opened from if any. */
static __attribute__((noinline, minsize)) void add_home_rows(u32 item, u32 tile,
                                                             u32 row, u32 rows) {
    add_heads = 0U;
    add_tile = (u8)tile;
    add_listable = (u8)item_can_be_favorite(item);
    if (tile < HOME_MAX) {
        u32 node = home_tile[tile];
        if (row) add_head[add_heads++] = HOME_ROW_EARLIER;
        if (row + 1U < rows) add_head[add_heads++] = HOME_ROW_LATER;
        /* Without these nobody could change Home back or switch off. */
        if (node != MENU_NODE_MANAGE && node != MENU_NODE_QUIT)
            add_head[add_heads++] = HOME_ROW_ON;
    } else if (item_can_be_home(item)) {
        u32 place = home_place_of(item);
        u32 node = place < HOME_MAX ? home_tile[place] : 0U;
        if (node != MENU_NODE_MANAGE && node != MENU_NODE_QUIT &&
            (place < HOME_MAX || home_count < HOME_MAX))
            add_head[add_heads++] = HOME_ROW_ON;
    }
}

/* A on a Home row. row_on_home is the row of the tile the page was opened
 * from. Writes the new list and returns the tile to select, HOME_MAX if none
 * in particular, or -1 if it was not saved. */
static __attribute__((noinline, minsize)) int change_home(u32 what, u32 row_on_home) {
    u8 tile[HOME_MAX + 1U];
    char address[CATALOG_PATH_MAX_BYTES + 1U], name[MENU_TEXT_MAX + 1U];
    u32 count = home_count, at = add_tile, select = HOME_MAX, place;
    for (u32 i = 0U; i < count; i++) tile[i] = home_tile[i];
    if (what != HOME_ROW_ON) {
        u8 all[MENU_ROWS_MAX];
        u32 muted;
        (void)menu_page_rows(0U, all, &muted);
        /* The neighbour on screen: a hidden tile is passed over. */
        u32 other = all[what == HOME_ROW_EARLIER ? row_on_home - 1U : row_on_home + 1U];
        for (place = 0U; place < count && tile[place] != other; place++) {}
        if (at >= count || place >= count) return -1;
        tile[place] = tile[at];
        tile[at] = (u8)other;
        select = place;
    } else if ((place = at < HOME_MAX ? at : home_place_of(add_item)) < count) {
        for (count--; place < count; place++) tile[place] = tile[place + 1U];
    } else {
        u32 node = add_item & ITEM_INDEX, length;
        if (count >= HOME_MAX) return -1;
        if (add_item >= ITEM_NODE && add_item < ITEM_SYSTEM && node <= MENU_ROOTS) {
            length = 0U;
        } else {
            const char *label = item_name(add_item);
            u32 n = 0U;
            length = item_line(add_item, address);
            if (!length || !label) return -1;
            address[length] = 0;
            for (; *label && n < MENU_TEXT_MAX; label++)
                name[n++] = (char)(*label >= 'a' && *label <= 'z' ? *label - 32 : *label);
            name[n] = 0;
            node = HOME_NEW;
        }
        /* Before Manage, where Home ends as it came. */
        for (place = 0U; place < count && tile[place] != MENU_NODE_MANAGE; place++) {}
        for (u32 i = count++; i > place; i--) tile[i] = tile[i - 1U];
        tile[place] = (u8)node;
    }
    if (write_home(tile, count, address, name)) return -1;
    read_home_tiles();
    return (int)select;
}

#endif
