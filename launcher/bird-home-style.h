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

/* Bytes written, or 0: the person's own tiles. */
static long menu_home_style(char *text) {
    u32 style = read_setting(SETTING_HOME_STYLE), length = 0U, count = 0U, docks = 0U, room;
    u8 dock[sizeof(home_dock)];
    home_made = 0U;
    if (!style) return 0;
    if (!favorites_loaded) load_favorites();
    if (!recent_loaded) load_recent();
    for (u32 i = 0U; i < sizeof(home_dock); i++) {
        u32 root = home_dock[i];
        if (root == MENU_NODE_MANAGE || root == MENU_NODE_QUIT ||
            menu_node_leads_somewhere(root))
            dock[docks++] = (u8)root;
    }
    room = HOME_MAX - docks;
    if (style == HOME_STYLE_GAMES) {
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

#endif
