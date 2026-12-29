/* The menu's tree for any frontend (docs/MENU.md, docs/FRONTENDS.md): which rows
 * a page has on this card. menu.tsv says what exists, the card says what it
 * leaves out, which installed apps add rows and which roots are on Home. Nothing
 * here draws, and no frontend pays for a function it does not call.
 *
 * Include it once, after u8 to u64, ENOENT and menu.generated.h. These come from
 * the frontend, which knows the card and its lists: */
#ifndef BIRD_MENU_TREE_H
#define BIRD_MENU_TREE_H

static u64 string_length(const char *text);
static int string_starts_with(const char *text, const char *prefix);
static void log_text(const char *text);
/* Bytes read, at most size - 1 and with a zero behind them, or -errno. */
static long read_small_file(const char *path, char *text, u64 size);
/* Rows of a list (MENU_LIST_*), and whether that is known yet. A list that isn't
 * known counts as having some, so its row shows and opens as LOADING. */
static u32 list_count(u32 list);
static int list_known(u32 list);

/* Home holds 2 to HOME_MAX tiles: roots, and anything Favorites could hold (a
 * system, a game, an album, an app). A tile that is not a root is a node of its
 * own after the apps, with the address and the name the card's list gave it, so
 * Home can be drawn before the catalogue is read. */
#define HOME_TILE_FIRST (MENU_NODE_COUNT + MENU_APPS)
/* For a look built as a strip of categories (LOOK_GROUPED_HOME): the page that
 * holds a made Home's games or systems, first of the categories. */
#define HOME_SHELF (HOME_TILE_FIRST + HOME_MAX)
/* The rows of a page that another program fills (bird-page.h). */
#define SERVED_FIRST (HOME_SHELF + 1U)

/* The most rows a page can have: fixed ones, every app and the roots without a tile. */
#define MENU_ROWS_MAX (MENU_PAGE_MAX + MENU_APPS + MENU_ROOTS - MENU_TILES)

/* Kid and kiosk mode (docs/MENU.md, Locking the menu). */
#define MENU_LOCK_KIOSK 1U
#define MENU_LOCK_KIDS 2U
static u32 menu_lock; /* 0: everything */

/* A bit a node this card leaves out. Roots always stay, so the bits start
 * behind them. The first bit: the card has been asked. */
/* Two words. Shifts by a constant only: a 128-bit shift by a variable is a
 * library call, and the launcher has no library. */
typedef unsigned __int128 menu_mask;
static inline __attribute__((always_inline)) menu_mask hidden_bit(u32 bit) {
    u64 one = 1UL << (bit & 63U);
    return bit < 64U ? (menu_mask)one : (menu_mask)one << 64;
}
#define HIDDEN_BIT(node) hidden_bit((node) - MENU_ROOTS)
static menu_mask menu_hidden;
/* Rows of installed apps are the nodes after the fixed ones. */
static u32 menu_node_count = MENU_NODE_COUNT;
static char app_rows_text[8193]; /* APP_LIST_TEXT in tools/system/bird-app.h */
static u8 app_rows_left; /* the card has more than the list holds */
static u32 app_rows_tag; /* 0: none */
static int app_rows_read;
/* The node on each home tile, in reading order. */
static u8 home_tile[HOME_MAX] = {1, 2, 3, 4, 5, 6, 7, 8, 9};
static u32 home_count = MENU_TILES;
/* What the start archive says of Home before the card can (docs/MENU.md, Home in
 * the first picture): a bit for each root that led nowhere when all of it was last
 * read, and bit 0 for having said so. Home is drawn from it until all is read
 * again, so that no tile moves meanwhile. */
static u32 home_quiet;
static u8 home_unread; /* there is a file of tiles, but the card failed: what shows is not it */

static __attribute__((noinline, minsize)) int line_starts(const char *line, u32 length, const char *prefix) {
    while (*prefix) {
        if (!length || *line != *prefix) return 0;
        line++;
        prefix++;
        length--;
    }
    return 1;
}

static __attribute__((noinline, minsize)) int line_is(const char *line, u32 length, const char *text) {
    for (; length && *text; length--)
        if (*line++ != *text++) return 0;
    return !length && !*text;
}

static __attribute__((noinline, minsize)) u32 append_text(char *out, u32 length, const char *text) {
    while (*text) out[length++] = *text++;
    out[length] = 0;
    return length;
}

/* The node with this address or name, or 0. */
static __attribute__((noinline, minsize)) u32 find_menu_node(const char *line, u32 length) {
    for (u32 node = 1U; node < menu_node_count; node++)
        if (line_is(line, length, menu_node[node].app ? menu_node[node].app
                                                      : menu_node[node].key))
            return node;
    return 0U;
}

/* Locked, nothing under Manage or Tools opens, however it is reached. Kids also lose every root but Favorites and Quit: what a grown-up
 * made a favorite stays. */
static __attribute__((noinline, minsize)) int node_is_locked(u32 node) {
    u32 root = node;
    if (!menu_lock || !node) return 0;
    while (menu_node[root].parent) root = menu_node[root].parent;
    if (root == MENU_NODE_MANAGE || root == MENU_NODE_TOOLS) return 1;
    /* Search would list every game, also from a favorite of its row. */
    if (menu_lock == MENU_LOCK_KIDS && node == MENU_NODE_PLAY_SEARCH)
        return 1;
    return menu_lock == MENU_LOCK_KIDS && node <= MENU_ROOTS &&
           node != MENU_NODE_FAVORITES && node != MENU_NODE_QUIT;
}

/* What the job runner last said (bird-jobs.h): a line for each job, "name,
 * state, percent" with tabs between. It lies in memory, and nothing is read
 * before something asks: the Downloads row, or the marks with the battery. */
#define JOBS_READ 1U    /* looked at */
#define JOBS_LISTED 2U  /* a job waits, runs or has failed */
#define JOBS_RUNNING 4U /* one is downloading now */
#define JOBS_QUARTER 8U /* times 0 to 3: how far that one is */
static u8 jobs_seen;

#ifndef MENU_JOBS_LOOK /* only the launcher reads the runner's list */
#define MENU_JOBS_LOOK() ((void)0)
#endif

/* An app that is not wanted is removed, so only fixed rows can be hidden. */
static __attribute__((noinline, minsize)) int node_is_hidden(u32 node) {
    const char *part = menu_node[node].part;
    if (node_is_locked(node)) return 1;
    if (node == MENU_NODE_MANAGE_APPLICATIONS_DOWNLOADS) {
        if (!jobs_seen) MENU_JOBS_LOOK();
        return !(jobs_seen & JOBS_LISTED);
    }
    if (node >= MENU_NODE_COUNT || node <= MENU_ROOTS) return 0;
    if (part && string_starts_with(part, "app:") &&
        !find_menu_node(part, (u32)string_length(part)))
        return 1; /* a setting of an app that is not installed */
    return (menu_hidden & HIDDEN_BIT(node)) != 0U;
}

/* The next app on a page or in a list after the given node, or 0. */
static __attribute__((noinline, minsize)) u32 next_app(u32 page, u32 node) {
    if (node < MENU_NODE_COUNT) node = MENU_NODE_COUNT - 1U;
    while (++node < menu_node_count)
        if (menu_node[node].parent == page) return node;
    return 0U;
}

static __attribute__((noinline, minsize)) int root_has_no_tile(u32 node) {
    u32 tile = 0U;
    if (!node || node > MENU_ROOTS) return 0;
    while (tile < home_count && home_tile[tile] != node) tile++;
    return tile == home_count;
}

/* Every root stays in reach: one without a tile is the last row of a page. */
static __attribute__((noinline, minsize)) u32 menu_parent(u32 node) {
    if (menu_lock == MENU_LOCK_KIDS && node == MENU_NODE_FAVORITES) return 0U;
    if (menu_node[node].parent || !root_has_no_tile(node))
        return menu_node[node].parent;
    return node == MENU_NODE_FAVORITES || node == MENU_NODE_COLLECTIONS
               ? MENU_NODE_PLAY : MENU_NODE_MANAGE;
}

/* Different tiles, Manage and Quit among them: without those nobody could
 * change the tiles back or switch the handheld off. */
static __attribute__((noinline, minsize)) int tiles_are_valid(const u8 *tile, u32 count) {
    u32 seen = 0U;
    if (count < 2U || count > HOME_MAX) return 0;
    for (u32 i = 0U; i < count; i++) {
        if (!tile[i] || (tile[i] > MENU_ROOTS && tile[i] < HOME_TILE_FIRST) ||
            tile[i] >= HOME_TILE_FIRST + HOME_MAX) return 0;
        for (u32 j = 0U; j < i; j++)
            if (tile[j] == tile[i]) return 0;
        if (tile[i] <= MENU_ROOTS) seen |= 1U << tile[i];
    }
    return (seen >> MENU_NODE_MANAGE & 1U) && (seen >> MENU_NODE_QUIT & 1U);
}

static __attribute__((noinline, minsize)) int menu_node_leads_somewhere(u32 index) {
    const struct menu_node *node = &menu_node[index];
    if (node_is_hidden(index)) return 0;
#ifdef LOOK_GROUPED_HOME
    if (index == HOME_SHELF) return home_made;
#endif
    if (node->kind == MENU_KIND_LIST)
        return list_count(node->target) || !list_known(node->target);
    if (node->kind != MENU_KIND_PAGE) return 1;
    for (u32 child = node->first; child < node->first + node->count; child++)
        if (menu_node_leads_somewhere(child)) return 1;
    if (next_app(index, 0U)) return 1;
    /* Only these can hold a root that has no tile. */
    if (!index || index == MENU_NODE_PLAY || index == MENU_NODE_MANAGE)
        for (u32 root = 1U; root <= MENU_ROOTS; root++)
            if (root_has_no_tile(root) && menu_parent(root) == index &&
                menu_node_leads_somewhere(root))
                return 1;
    return 0;
}

static __attribute__((noinline, minsize)) int home_root_leads(u32 root) {
    return home_quiet && root <= MENU_ROOTS ? !(home_quiet >> root & 1U)
                                            : menu_node_leads_somewhere(root);
}

/* Fills row with the nodes of a page in screen order and returns how many. Home
 * shows its nine tiles, except Create and Tools while they hold no app; muted
 * gets a bit for each other row that leads nowhere. */
static __attribute__((noinline, minsize)) u32 menu_page_rows(u32 page, u8 *row, u32 *muted) {
    u32 count = 0U;
    *muted = 0U;
    if (!page && menu_lock == MENU_LOCK_KIDS) {
        row[0] = MENU_NODE_FAVORITES;
        row[1] = MENU_NODE_QUIT;
        *muted = !menu_node_leads_somewhere(MENU_NODE_FAVORITES);
        return 2U;
    }
#ifdef LOOK_GROUPED_HOME
    if (page == HOME_SHELF) {
        for (u32 tile = 0U; tile < home_count; tile++)
            if (home_tile[tile] >= HOME_TILE_FIRST) row[count++] = home_tile[tile];
        return count;
    }
#endif
    if (!page) {
#ifdef LOOK_GROUPED_HOME
        if (home_made) row[count++] = HOME_SHELF;
#endif
        for (u32 tile = 0U; tile < home_count; tile++) {
            u32 root = home_tile[tile];
#ifdef LOOK_GROUPED_HOME
            if (home_made && root >= HOME_TILE_FIRST) continue;
#endif
            if (node_is_locked(root)) continue;
            if (!home_root_leads(root)) {
                if (root == MENU_NODE_CREATE || root == MENU_NODE_TOOLS) continue;
                *muted |= 1U << count;
            }
            row[count++] = (u8)root;
        }
        return count;
    }
    for (u32 child = menu_node[page].first;
         child < menu_node[page].first + (u32)menu_node[page].count; child++)
        if (menu_node_leads_somewhere(child)
#ifdef MENU_SEARCH_IN_PANEL /* ours: the quick panel has it, not its page */
            && child != MENU_NODE_PLAY_SEARCH
#endif
        )
            row[count++] = (u8)child;
    for (u32 app = 0U; (app = next_app(page, app));)
        if (menu_node_leads_somewhere(app)) row[count++] = (u8)app;
    if (page == MENU_NODE_PLAY || page == MENU_NODE_MANAGE)
        for (u32 root = 1U; root <= MENU_ROOTS; root++)
            if (root_has_no_tile(root) && menu_parent(root) == page &&
                menu_node_leads_somewhere(root))
                row[count++] = (u8)root;
    return count;
}

/* The row to select for a node: its own, or on a page the one before it. */
static __attribute__((noinline, minsize)) u32 menu_row_for(u32 page, const u8 *row, u32 count, u32 node) {
    u32 selected = 0U;
    for (u32 i = 0U; i < count; i++)
        if (row[i] == node || (page && row[i] < node && row[i] > MENU_ROOTS))
            selected = i;
    return selected;
}

/* What this card says about the menu: the parts and rows it leaves out
 * (docs/CHOICES.md: a header, then one a line, -name when left out, padded with
 * spaces) and the roots on the home tiles. Read once a start behind the menu,
 * then it travels in the return record. */
#define CARD_CHOICES_PATH "/storage/bird-data/Bird/choices.txt"
static __attribute__((noinline, minsize)) int choices_leave_out(const char *text, const char *part) {
    u64 length = string_length(part);
    for (; *text; text++)
        if (text[0] == '\n' && text[1] == '-' &&
            string_starts_with(text + 2, part) &&
            (u8)text[length + 2U] <= ' ')
            return 1;
    return 0;
}

#ifdef BIRD_TILE_WORD
static void remember_home_tiles(void);
#endif
/* One entry a line: an address, a tab and a name, or root names, which may
 * share a line with spaces between (the only form before 2026-12-26). The file
 * is read whole into a buffer the item tiles' names point into. Anything wrong
 * in it gives the usual nine. */
#define HOME_TEXT_MAX 4096U
#ifdef MENU_HOME_STYLE
/* Fills a buffer of HOME_TEXT_MAX with a Home made from the card, or 0. */
static long menu_home_style(char *text);
#endif
/* The tiles this text says, or 0 if anything is wrong in it. Only with take do
 * they become Home's: their names and addresses point into the text then. */
static __attribute__((noinline, minsize)) u32 read_home_text(char *at, u8 *tile, int take) {
    static char name[HOME_MAX][MENU_TEXT_MAX + 1U];
    const char *address[HOME_MAX];
    u32 count = 0U;
    while (*at) {
        char *end = at, *tab = 0;
        while (*end && *end != '\n') {
            if (*end == '\t' && !tab) tab = end;
            end++;
        }
        char *next = *end ? end + 1 : end;
        if (tab) {
            u32 n = 0U, node = HOME_TILE_FIRST + count;
            if (count == HOME_MAX || tab == at) return 0U;
            *tab = 0;
            *end = 0;
            for (const char *from = tab + 1; *from && n < MENU_TEXT_MAX; from++, n++)
                if (take)
                    /* The font's small letters are the letters with marks. */
                    name[count][n] = (u8)*from < ' ' ? ' '
                        : *from >= 'a' && *from <= 'z' ? (char)(*from - 32) : *from;
            if (!n) return 0U;
            for (u32 i = 0U; i < count; i++)
                if (tile[i] >= HOME_TILE_FIRST && line_is(at, (u32)(tab - at), address[i])) return 0U;
            if (take) {
                name[count][n] = 0;
                menu_node[node].label = name[count];
                menu_node[node].key = menu_node[node].app = at;
                menu_node[node].kind = MENU_KIND_OPEN;
                menu_node[node].recent = 0U;
            }
            address[count] = at;
            tile[count++] = (u8)node;
        } else {
            while (at < end) {
                u32 length = 0U, root = 1U;
                while (at < end && *at == ' ') at++;
                while (at + length < end && (u8)at[length] > ' ') length++;
                if (!length) {
                    if (!take && at < end && *at != '\r') return 0U; /* garbage, passed over */
                    break;
                }
                while (root <= MENU_ROOTS && !line_is(at, length, menu_node[root].key + 5)) root++;
                if (root > MENU_ROOTS || count == HOME_MAX) return 0U;
                tile[count++] = (u8)root;
                at += length;
            }
        }
        at = next;
    }
    return tiles_are_valid(tile, count) ? count : 0U;
}

static __attribute__((noinline, minsize)) void read_home_tiles(void) {
    static char text[HOME_TEXT_MAX];
    u8 tile[HOME_MAX];
    u32 count;
    long size = read_small_file(HOME_TILES_PATH, text, sizeof(text));
    home_unread = size < 0 && size != -ENOENT;
#ifdef MENU_HOME_STYLE
    /* A made Home takes the tiles' place. Before the card, when their file
     * can't be there, it is what the start archive says. */
    if (storage_ready || size <= 0) {
        long made = menu_home_style(text);
        if (made > 0) {
            size = made;
            text[made] = 0;
        }
    }
#endif
    /* A list that fills the buffer is cut off: not used. */
    if (size <= 0 || size >= (long)sizeof(text) - 1) text[0] = 0;
    count = read_home_text(text, tile, 1);
    if (!count)
        for (; count < MENU_TILES; count++) tile[count] = (u8)(count + 1U);
    for (u32 i = 0U; i < count; i++) home_tile[i] = tile[i];
    home_count = count;
#ifdef BIRD_TILE_WORD
    remember_home_tiles();
#endif
}

/* The page an app asks for. A name this build does not have leads to the
 * nearest page above it, and to Tools if there is none. */
static __attribute__((noinline, minsize)) u32 find_app_page(const char *name, u32 length) {
    while (length) {
        for (u32 node = 1U; node < MENU_NODE_COUNT; node++) {
            const char *key = menu_node[node].key + 5; /* without menu- */
            u32 i = 0U;
            if (menu_node[node].kind != MENU_KIND_PAGE &&
                (menu_node[node].kind != MENU_KIND_LIST ||
                 menu_node[node].target < MENU_LIST_LISTEN ||
                 menu_node[node].target > MENU_LIST_WATCH))
                continue;
            while (i < length && key[i] == (name[i] == '.' ? '-' : name[i])) i++;
            if (i == length && !key[i] && node != MENU_NODE_QUIT &&
                node != MENU_NODE_MANAGE_APPEARANCE_TILES)
                return node;
        }
        while (--length && name[length] != '.') {}
    }
    return MENU_NODE_TOOLS;
}

/* The list of installed apps, written whole by whatever installs and removes
 * them (docs/MENU.md, Rows of installed apps). Its row lines become nodes like
 * the fixed ones, so every list, Recent and Favorites treat them the same. The
 * text stays in memory because the nodes point into it. */
#define APP_ROWS_PATH "/storage/bird-data/Bird/apps/installed.tsv"
#define APP_ROWS_HEADER "bird-apps 1\n"
#define APP_ADDRESS_MAX 40U

/* The last line counts the ones before it. Without it the file is half there. */
static __attribute__((noinline, minsize)) int app_rows_are_whole(const char *text) {
    u32 lines = 0U, count = 0U;
    for (; *text && !string_starts_with(text, "end\t"); lines++) {
        while (*text && *text != '\n') text++;
        if (*text) text++;
    }
    if (!*text) return 0;
    for (text += 4; *text >= '0' && *text <= '9' && count < 10000U; text++)
        count = count * 10U + (u32)(*text - '0');
    return text[-1] != '\t' && text[0] == '\n' && !text[1] && count == lines;
}

/* Small letters, digits and dashes, and for one of several rows of an app a
 * slash and its name. */
static __attribute__((noinline, minsize)) int app_address_is_valid(const char *text, u32 length) {
    u32 part = 0U, slashes = 0U;
    if (length > APP_ADDRESS_MAX) return 0;
    for (u32 i = 0U; i < length; i++, part++) {
        char c = text[i];
        if (c == '/' && part && !slashes++) {
            part = (u32)-1;
            continue;
        }
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-'))
            return 0;
    }
    return part != 0U;
}

static __attribute__((noinline, minsize)) void add_app_row(const char *line, u32 length) {
    static char address[MENU_APPS][4U + APP_ADDRESS_MAX + 1U];
    struct menu_node *node = &menu_node[menu_node_count];
    char *own = address[menu_node_count - MENU_NODE_COUNT];
    /* Where each field starts; a fifth would start after the end. */
    u32 at[4] = {0U, length, length, length}, fields = 1U, size, root;
    for (u32 i = 0U; i < length; i++) {
        if (line[i] != '\t') continue;
        if (fields == 4U) return;
        at[fields++] = i + 1U;
    }
    if (fields != 4U || !line_starts(line, at[1], "row\t")) return;
    size = at[2] - at[1] - 1U;
    if (!app_address_is_valid(line + at[1], size) || at[3] == length ||
        length - at[3] > MENU_TEXT_MAX)
        return;
    for (u32 i = at[3]; i < length; i++)
        if (line[i] < ' ' || line[i] > 'Z') return;
    (void)append_text(own, 0U, "app:");
    for (u32 i = 0U; i < size; i++) own[4U + i] = line[at[1] + i];
    own[4U + size] = 0;
    /* A fixed row or an earlier line has that name. */
    if (find_menu_node(own, size + 4U)) return;
    node->label = line + at[3];
    node->key = node->app = own;
    node->kind = MENU_KIND_OPEN;
    node->target = ACTION_OPEN_APP;
    node->parent = (u8)find_app_page(line + at[2], at[3] - at[2] - 1U);
    for (root = node->parent; menu_node[root].parent;)
        root = menu_node[root].parent;
    /* Under Manage it is a setting: no Recent, no Favorites. */
    node->recent = root != MENU_NODE_MANAGE;
    menu_node_count++;
}

static __attribute__((noinline, minsize)) void read_app_rows(void) {
    char *at = app_rows_text;
    long size;
    if (app_rows_read) return;
    size = read_small_file(APP_ROWS_PATH, at, sizeof(app_rows_text));
    app_rows_read = size >= 0 || size == -ENOENT;
    if (size <= 0 || !string_starts_with(at, APP_ROWS_HEADER)) return;
    at += sizeof(APP_ROWS_HEADER) - 1U;
    if (!app_rows_are_whole(at)) {
        log_text("app_rows result=incomplete\n");
        return;
    }
    app_rows_tag = 2166136261U;
    for (const char *byte = at; *byte; byte++)
        app_rows_tag = (app_rows_tag ^ (u8)*byte) * 16777619U;
    app_rows_tag |= 1U;
    while (*at && menu_node_count < MENU_NODE_COUNT + MENU_APPS) {
        char *line = at;
        while (*at != '\n') at++; /* the last line has one too */
        *at++ = 0;
        app_rows_left |= (u8)line_starts(line, (u32)(at - line) - 1U, "left\t");
        add_app_row(line, (u32)(at - line) - 1U);
    }
}

/* Glyphs a language file brought for letters the launcher's font does not have
 * (Russian, Chinese, Japanese, Korean), or 0: a count of narrow ones, those
 * with 8 rows of 5 dots, then wide ones with 12 rows of 12. */
static const u8 *menu_glyphs;
static u32 menu_wide_glyphs;

static u32 menu_u32(const char *at) {
    u32 value = 0U;
    for (u32 i = 4U; i--;) value = value << 8 | (u8)at[i];
    return value;
}

/* Where each text of the menu is kept, in the order of menu_text_key. */
static __attribute__((noinline, minsize)) void menu_text_slots(const char ***slot) {
    u32 n = 0U;
    for (u32 i = 0U; i < MENU_NODE_COUNT; i++) slot[n++] = &menu_node[i].label;
    for (u32 i = 0U; i < SETTING_COUNT; i++)
        for (u32 j = 0U; j < menu_setting[i].count; j++) {
            slot[n++] = &menu_setting[i].choice[j].label;
            slot[n++] = &menu_setting[i].choice[j].note;
        }
    for (u32 i = 0U; i < WORD_COUNT; i++) slot[n++] = &menu_word[i];
}

/* The most letters that menu.tsv and the languages allow a text of this number
 * (generate-launcher-menu.py): the screens have room for no more. */
static __attribute__((noinline, minsize)) u32 menu_text_room(u32 number, const char *english) {
    if (number < MENU_NODE_COUNT) return MENU_TEXT_MAX;
    if (number < MENU_TEXT_COUNT - WORD_COUNT)
        return (number - MENU_NODE_COUNT) & 1U ? MENU_NOTE_MAX : MENU_TEXT_MAX;
    while (*english && *english != ' ') english++;
    return *english ? MENU_NOTE_MAX : MENU_WORD_MAX;
}

/* Puts every text of the menu in one language (docs/LANGUAGES.md), or back in
 * English for path 0. A text the file doesn't have, or has too long for its
 * place, stays English, and a file that is missing or damaged leaves all as it
 * was. The texts in use stay whole
 * while the next ones are read. Rows of installed apps keep the name they
 * brought. */
static __attribute__((noinline, minsize, unused)) int read_menu_language(const char *path) {
    static char texts[2][MENU_TEXT_BYTES + 1U];
    static const char *english[MENU_TEXT_COUNT];
    static const char *found[2U * MENU_TEXT_COUNT + 1U]; /* and where the last one ends */
    static const char **slot[MENU_TEXT_COUNT];
    static u32 side, ready;
    char *file = texts[side];
    const char *keys = 0, *at = 0, *end = 0;
    u32 count = 0U, glyph_bytes = 0U, narrow = 0U;
    if (path) {
        long size = read_small_file(path, file, sizeof(texts[0]));
        if (size <= 24 || !string_starts_with(file, "BIRDLANG")) return 0;
        u32 bytes = menu_u32(file + 8);
        if (bytes < 4U || bytes > (u32)size - 20U) return 0;
        end = file + 20 + bytes;
        count = menu_u32(file + 20);
        if (count > 2U * MENU_TEXT_COUNT || 4U + 4U * count > bytes) return 0;
        keys = file + 24;
        at = keys + 4U * count;
        for (u32 i = 0U; i < count; i++) {
            found[i] = at;
            while (at < end && *at) at++;
            if (at++ == end) return 0;
        }
        found[count] = at;
        glyph_bytes = (u32)(end - at);
        narrow = glyph_bytes ? (u8)*at : 0U;
        if (narrow > 31U || (glyph_bytes && (glyph_bytes < 1U + narrow * 8U ||
                                             (glyph_bytes - 1U - narrow * 8U) % 24U)))
            return 0;
    }
    if (!ready) {
        menu_text_slots(slot);
        for (u32 i = 0U; i < MENU_TEXT_COUNT; i++) english[i] = *slot[i];
        ready = 1U;
    }
    for (u32 i = 0U; i < MENU_TEXT_COUNT; i++) {
        u32 key = menu_text_key[i], low = 0U, high = count;
        const char *text = english[i];
        while (key && low < high) {
            u32 middle = (low + high) / 2U, other = menu_u32(keys + 4U * middle);
            if (other == key) {
                if ((u32)(found[middle + 1U] - found[middle]) <= menu_text_room(i, text) + 1U)
                    text = found[middle];
                break;
            }
            if (other < key) low = middle + 1U;
            else high = middle;
        }
        *slot[i] = text;
    }
    menu_glyphs = glyph_bytes ? (const u8 *)at : 0;
    menu_wide_glyphs = glyph_bytes ? (glyph_bytes - 1U - narrow * 8U) / 24U : 0U;
    if (path) side ^= 1U;
    return 1;
}

/* The mode in force, one word. A file that says anything but kids locks as a
 * kiosk: a damaged one must not open the settings. */
#define CARD_LOCK_PATH "/storage/bird-data/Bird/state/lock"
#define CARD_LOCK_TEMP CARD_LOCK_PATH ".new"
static __attribute__((noinline, minsize)) u32 read_menu_lock(void) {
    char text[8];
    if (read_small_file(CARD_LOCK_PATH, text, sizeof(text)) == -ENOENT) return 0U;
    return string_starts_with(text, "kids") ? MENU_LOCK_KIDS : MENU_LOCK_KIOSK;
}

/* Once the card is there. The second call does nothing. */
static __attribute__((noinline, minsize)) void read_menu_from_card(void) {
    char text[4097];
    read_app_rows();
    if (menu_hidden & 1U) return;
    menu_hidden = 1U;
#ifndef LOOK_HAS_CLOCK
    menu_hidden |= HIDDEN_BIT(MENU_NODE_MANAGE_APPEARANCE_TOPBAR_CLOCK);
#endif
#ifndef LOOK_THEMES
    menu_hidden |= HIDDEN_BIT(MENU_NODE_MANAGE_APPEARANCE_COLORS);
#endif
    read_home_tiles();
    if (read_small_file(CARD_CHOICES_PATH, text, sizeof(text)) <= 0 ||
        !string_starts_with(text, "bird-choices 1\n"))
        text[0] = 0;
    /* Roots stay: their tile is set in Home tiles. */
    for (u32 node = MENU_ROOTS + 1U; text[0] && node < MENU_NODE_COUNT; node++)
        if (choices_leave_out(text, menu_node[node].key) ||
            (menu_node[node].part &&
             choices_leave_out(text, menu_node[node].part)))
            menu_hidden |= HIDDEN_BIT(node);
    /* A row for something a person adds to the card themselves. */
    for (u32 node = MENU_ROOTS + 1U; node < MENU_NODE_COUNT; node++) {
        const char *part = menu_node[node].part;
        char path[64];
        if (!part || !string_starts_with(part, "own:")) continue;
        (void)append_text(path, append_text(path, 0U, "/storage/bird-data/"), part + 4);
        /* A folder can't be read as a file, but then it is there. */
        if (read_small_file(path, text, sizeof(text)) == -ENOENT)
            menu_hidden |= HIDDEN_BIT(node);
    }
    /* Ask again, here and in the menu after a game: the card may answer then. */
    if (home_unread) menu_hidden &= ~(menu_mask)1U;
}

#endif
