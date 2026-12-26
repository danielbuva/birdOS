/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Home made from what the card holds, instead of the tiles a person chose
 * (docs/MENU.md, Home style). It is written as the same lines as
 * Bird/state/home-tiles, so every look draws it like any other Home, and a
 * game on it is that game: its picture and facts come along. Included once,
 * after bird-home.h. */
#ifndef BIRD_HOME_STYLE_H
#define BIRD_HOME_STYLE_H

#define HOME_STYLE_GAMES 1U
#define HOME_STYLE_SYSTEMS 2U
#define HELD_TILE '?'
/* The row under the games or systems, which must end with Manage and Quit. */
static const u8 home_dock[] = {MENU_NODE_PLAY,  MENU_NODE_LISTEN, MENU_NODE_READ,
                               MENU_NODE_WATCH, MENU_NODE_TOOLS,  MENU_NODE_MANAGE,
                               MENU_NODE_QUIT};

__attribute__((noinline, minsize)) static u32 recent_shown(void);
static __attribute__((noinline, minsize)) u32 ports_system(const struct catalog_view *c);
static __attribute__((noinline, minsize)) void load_recent(void);

/* One tile's line, unless it is there already. Returns the new length. */
static __attribute__((noinline, minsize)) u32 home_style_add(char *text, u32 length,
                                                             u32 item, u32 *count) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    const char *label = item_name(item);
    u32 size = item_exists(item) ? item_line(item, line) : 0U, n = 0U;
    if (!size || !label || length + size + MENU_TEXT_MAX + 128U > HOME_TEXT_MAX)
        return length;
    for (u32 at = 0U; at < length;) {
        u32 i = 0U;
        while (i < size && text[at + i] == line[i]) i++;
        if (i == size && text[at + i] == '\t') return length;
        while (text[at++] != '\n') {}
    }
    for (u32 i = 0U; i < size; i++) text[length++] = line[i];
    text[length++] = '\t';
    for (; *label && n < MENU_TEXT_MAX; label++, n++)
        text[length++] = (char)(*label >= 'a' && *label <= 'z' ? *label - 32 : *label);
    text[length++] = '\n';
    ++*count;
    return length;
}

/* The style the start archive was made with (themes.py home): what the first
 * picture shows, before the card can say. */
#define HOME_STYLE_BUILT "/opt/bird/theme/home"
static __attribute__((noinline, minsize)) u32 built_home_style(void) {
    char text[12];
    long count = read_small_file(HOME_STYLE_BUILT, text, sizeof(text));
    if (count <= 0) return 0U;
    return text[0] == 'g' ? HOME_STYLE_GAMES : text[0] == 's' ? HOME_STYLE_SYSTEMS : 0U;
}

/* Bytes written, or 0: the person's own tiles. */
static long menu_home_style(char *text) {
    u32 style = read_setting(SETTING_HOME_STYLE), length = 0U, count = 0U, docks = 0U, room;
    u8 dock[sizeof(home_dock)];
    home_made = 0U;
    if (!storage_ready) style = built_home_style();
    if (!style) return 0;
    if (storage_ready) {
        if (!favorites_loaded) load_favorites();
        if (!recent_loaded) load_recent();
    }
    for (u32 i = 0U; i < sizeof(home_dock); i++) {
        u32 root = home_dock[i];
        if (root == MENU_NODE_MANAGE || root == MENU_NODE_QUIT ||
            menu_node_leads_somewhere(root))
            dock[docks++] = (u8)root;
    }
    room = HOME_MAX - docks;
    if (!storage_ready) {
        /* Empty frames in the games' places until the card is read: an item
         * tile with no item, a blank name and an address no item has. */
        for (; count < room; count++) {
            text[length++] = HELD_TILE;
            text[length++] = (char)('a' + count);
            text[length++] = '\t';
            text[length++] = ' ';
            text[length++] = '\n';
        }
    } else if (style == HOME_STYLE_GAMES) {
        /* What was played last, then favorites, then each system in turn. */
        for (u32 i = 0U; i < (u32)recent_shown() && count < room; i++)
            if (recent_items[i] < ITEM_MEDIA)
                length = home_style_add(text, length, recent_items[i], &count);
        for (u32 i = 0U; i < favorite_rows() && count < room; i++)
            if (favorite_item(i) < ITEM_MEDIA)
                length = home_style_add(text, length, favorite_item(i), &count);
        for (u32 nth = 0U, more = 1U; more && count < room; nth++) {
            more = 0U;
            for (u32 s = 0U; s < catalog.system_count && count < room; s++)
                if (nth < catalog_system_entry_count(s)) {
                    more = 1U;
                    length = home_style_add(text, length, catalog_system_first(s) + nth, &count);
                }
        }
    } else {
        u32 ports = ports_system(&catalog);
        for (u32 s = 0U; s < catalog.system_count && count < room; s++)
            if (s != ports && catalog_system_entry_count(s))
                length = home_style_add(text, length, ITEM_SYSTEM | s, &count);
    }
    if (!count) return 0; /* a card without games keeps its own Home */
    for (u32 i = 0U; i < docks; i++) {
        length = append_text(text, length, menu_node[dock[i]].key + 5);
        length = append_text(text, length, i + 1U < docks ? " " : "\n");
    }
    home_made = 1U;
    return (long)length;
}

/* A on an empty frame is kept by its place, and done when the card has said
 * what stands there. Any other button lets it go. */
static int tile_is_empty(u32 row) {
    return view == VIEW_MENU && !menu_page && row < menu_row_count &&
           menu_row[row] >= HOME_TILE_FIRST &&
           menu_node[menu_row[row]].app[0] == HELD_TILE;
}

#endif
