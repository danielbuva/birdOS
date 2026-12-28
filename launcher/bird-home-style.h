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
/* The Home this program has when the person has not chosen one. */
#ifdef LOOK_HOME_DEFAULT
#define HOME_DEFAULT LOOK_HOME_DEFAULT
#else
#define HOME_DEFAULT 0U
#endif
/* The row under the games or systems, which must end with Settings and Quit. */
static const u8 home_dock[] = {MENU_NODE_PLAY,  MENU_NODE_LISTEN, MENU_NODE_READ,
                               MENU_NODE_WATCH, MENU_NODE_TOOLS,  MENU_NODE_MANAGE,
                               MENU_NODE_QUIT};

__attribute__((noinline, minsize)) static u32 recent_shown(void);
static __attribute__((noinline, minsize)) u32 ports_system(const struct catalog_view *c);
static __attribute__((noinline, minsize)) void load_recent(void);
static u32 item_on_row(u32 row);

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

static u8 welcome_asked; /* the note is a new card's: its start stays plain (bird-launcher.c) */

/* What the start archive was made with (themes.py home), for the first picture,
 * before the card can say: the word "games" or "systems", or else the person's
 * own tiles as the card keeps them. Last a line "-create recent", the roots that
 * lead nowhere, or only the "-". The word "welcome" among them is no root: a
 * welcome is still to open, and no menu is shown before it. */
#define HOME_BUILT "/opt/bird/theme/home"
static __attribute__((noinline, minsize)) int built_home_note(void) {
    char text[2];
    return read_small_file(HOME_BUILT, text, sizeof(text)) > 0;
}

/* Takes that last line in and off the note. Returns what is left of its length. */
static __attribute__((noinline, minsize)) long take_quiet_roots(char *text, long size) {
    char *at = text;
    while (*at && *at != '-') {
        while (*at && *at != '\n') at++;
        if (*at) at++;
    }
    if (!*at) return size;
    size = at - text;
    *at++ = 0;
    home_quiet = 1U;
    while (*at) {
        u32 length = 0U;
        while ((u8)at[length] > ' ') length++;
        if (line_is(at, length, "welcome")) welcome_asked = 1U;
        for (u32 root = 1U; root <= MENU_ROOTS; root++)
            if (line_is(at, length, menu_node[root].key + 5)) home_quiet |= 1U << root;
        at += length;
        if (*at) at++;
    }
    return size;
}

#ifdef LOOK_HOME_DEFAULT
/* A look with a Home of its own takes it until the person says otherwise: a
 * word under Home, or tiles they moved. */
static __attribute__((noinline, minsize)) int look_home_default(void) {
    static const char usual[] = "play listen read watch create tools recent manage quit";
    char text[sizeof(usual) + 8U];
    long n = read_small_file(HOME_TILES_PATH, text, sizeof(text));
    while (n > 0 && (text[n - 1] == '\n' || text[n - 1] == ' ')) text[--n] = 0;
    return n <= 0 || string_equal(text, usual);
}
#endif

/* Bytes written, or 0: the person's own tiles. */
static long menu_home_style(char *text) {
    u32 style, length = 0U, count = 0U, docks = 0U, room;
    u8 dock[sizeof(home_dock)];
    home_made = home_made_of = 0U;
    if (storage_ready) {
        style = read_setting(SETTING_HOME_STYLE);
    } else {
        long size = read_small_file(HOME_BUILT, text, HOME_TEXT_MAX);
        if (size > 0) size = take_quiet_roots(text, size);
#ifdef LOOK_HOME_DEFAULT
        if (size <= 0) {
            style = LOOK_HOME_DEFAULT;
            goto made;
        }
#endif
        if (size <= 0) return 0;
        style = line_is(text, 5U, "games") && text[5] == '\n' ? HOME_STYLE_GAMES
                : line_is(text, 7U, "systems") && text[7] == '\n' ? HOME_STYLE_SYSTEMS : 0U;
        if (!style) return size; /* the person's own tiles */
    }
#ifdef LOOK_HOME_DEFAULT
made:
#endif
    if (!style) return 0;
    if (storage_ready) {
        if (!favorites_loaded) load_favorites();
        if (!recent_loaded) load_recent();
    }
    for (u32 i = 0U; i < sizeof(home_dock); i++) {
        u32 root = home_dock[i];
        if (root == MENU_NODE_MANAGE || root == MENU_NODE_QUIT ||
            home_root_leads(root))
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
    home_made_of = (u8)style;
#ifdef LOOK_GROUPED_HOME
    /* The shelf is called what the setting's value is. */
    menu_node[HOME_SHELF].label = menu_setting[SETTING_HOME_STYLE].choice[style].label;
    menu_node[HOME_SHELF].key = "menu-shelf";
    menu_node[HOME_SHELF].kind = MENU_KIND_PAGE;
#endif
    return (long)length;
}

static int tile_is_item(u32 row) {
    return view == VIEW_MENU && !menu_page && row < menu_row_count &&
           menu_row[row] >= HOME_TILE_FIRST;
}

/* A frame of a made Home with nothing in it yet: a look leaves it blank. */
static __attribute__((unused)) int tile_is_empty(u32 row) {
    return tile_is_item(row) && menu_node[menu_row[row]].app[0] == HELD_TILE;
}

/* Whether Home still stands on the empty frames of the first picture. */
static __attribute__((noinline, minsize)) int home_has_frames(void) {
    return home_made && home_count && home_tile[0] >= HOME_TILE_FIRST &&
           menu_node[home_tile[0]].app[0] == HELD_TILE;
}

/* A tile whose system or game the card has yet to show, or a root whose apps it
 * has yet to name. A on it is kept by its place, and done when the card has said
 * what stands there. Any other button lets it go. */
static __attribute__((noinline, minsize)) int tile_waits(u32 row) {
    if (home_quiet && view == VIEW_MENU && !menu_page && row < menu_row_count &&
        menu_row[row] <= MENU_ROOTS)
        return home_root_leads(menu_row[row]) && !menu_node_leads_somewhere(menu_row[row]);
    return tile_is_item(row) &&
           (tile_is_empty(row) || (!storage_ready && item_on_row(row) >= ITEM_NODE &&
                                   item_on_row(row) < ITEM_SYSTEM));
}

/* What A was on while the card could not yet say: the tile's address, or for
 * an empty frame the style it stood for. The press is by its place, and is
 * dropped if something else stands there once the card has been read (the
 * start archive's note can be older than the card). */
static char held_tile[CATALOG_PATH_MAX_BYTES + 1U];
static u8 held_style;

static const char *tile_address(u32 row) {
    const struct menu_node *node = &menu_node[menu_row[row]];
    return node->app ? node->app : node->key;
}

static __attribute__((noinline, minsize)) void hold_press(u32 row) {
    const char *address = tile_address(row);
    u32 n = 0U;
    for (; address[n] && n < CATALOG_PATH_MAX_BYTES; n++) held_tile[n] = address[n];
    held_tile[n] = 0;
    held_style = home_made_of;
    held_press = row + 1U;
}

static __attribute__((noinline, minsize)) int held_is_there(u32 row) {
    if (row >= menu_row_count || tile_waits(row)) return 0;
    if (held_tile[0] == HELD_TILE) return home_made && home_made_of == held_style;
    return string_equal(tile_address(row), held_tile);
}

#endif
