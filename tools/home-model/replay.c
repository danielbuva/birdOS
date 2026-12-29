/* The real menu (launcher/bird-launcher.c) through random presses on Home. Prints each run as a Blood test
 * that asks model.blood for the same. The menu, its made-up library and its fake card come from the menu's
 * own test, launcher-runtime-host.c, whose main() is not used. replay.py builds and runs this. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "host.inc"

enum { CARD_READ = 61, CARD_WRITE = 62, STYLE_READ = 63, ASIDE_READ = 64 };
static char card[HOME_TEXT_MAX], half[HOME_TEXT_MAX];
static char aside[HOME_TEXT_MAX]; /* home-tiles.damaged */
static u32 card_size, half_size, card_at, aside_size;
static int refuses;
static int refuses_move;  /* a damaged file can't go aside: nothing may be written over it */
static const char *style; /* a Home made from the card's games or systems, or none */

/* The tile file is a real one here: written beside, then renamed. */
long bird_test_syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    if (number == 56 && strstr((const char *)a1, "home-tiles.damaged")) {
        card_at = 0U;
        return aside_size ? ASIDE_READ : -ENOENT;
    }
    if (number == 63 && a0 == ASIDE_READ) {
        u32 n = aside_size - card_at < (u32)a2 ? aside_size - card_at : (u32)a2;
        memcpy((void *)a1, aside + card_at, n);
        card_at += n;
        return n;
    }
    if (number == 276 && strstr((const char *)a3, "home-tiles")) { /* one of the two names is free, or it is refused */
        int away = strstr((const char *)a3, ".damaged") != 0;
        if (refuses_move) return -EIO_LINUX;
        if (away ? aside_size : card_size) return -17;
        memcpy(away ? aside : card, away ? card : aside, HOME_TEXT_MAX);
        *(away ? &aside_size : &card_size) = away ? card_size : aside_size;
        *(away ? &card_size : &aside_size) = 0U;
        return 0;
    }
    if (number == 56 && strstr((const char *)a1, "home-tiles")) {
        if ((int)a2 & O_CREAT) { half_size = 0U; return CARD_WRITE; }
        card_at = 0U;
        return card_size ? CARD_READ : -ENOENT;
    }
    if (number == 56 && strstr((const char *)a1, "home-style")) {
        card_at = 0U;
        return style ? STYLE_READ : -ENOENT;
    }
    if (number == 63 && a0 == STYLE_READ) {
        u32 n = card_at ? 0U : (u32)strlen(style);
        memcpy((void *)a1, style, n);
        card_at = 1U;
        return n;
    }
    if (number == 35 && strstr((const char *)a1, "home-style")) {
        style = 0;
        return 0;
    }
    if (number == 63 && a0 == CARD_READ) {
        u32 n = card_size - card_at < (u32)a2 ? card_size - card_at : (u32)a2;
        memcpy((void *)a1, card + card_at, n);
        card_at += n;
        return n;
    }
    if (number == 64 && a0 == CARD_WRITE) {
        memcpy(half + half_size, (const void *)a1, (size_t)a2);
        half_size += (u32)a2;
        return a2;
    }
    if (number == 38 && strstr((const char *)a3, "home-tiles")) {
        if (refuses) return -EIO_LINUX;
        memcpy(card, half, card_size = half_size);
        return 0;
    }
    return host_syscall6(number, a0, a1, a2, a3, a4, a5);
}

static int one_of(int n) { return rand() / 7 % n; }

/* The names of the roots here, as the model has them. */
static const char *root_name(u32 node) {
    static const struct { u32 node; const char *name; } roots[] = {
        {MENU_NODE_PLAY, "Play"}, {MENU_NODE_LISTEN, "Listen"}, {MENU_NODE_READ, "Read"}, {MENU_NODE_WATCH, "Watch"},
        {MENU_NODE_CREATE, "Create"}, {MENU_NODE_TOOLS, "Tools"}, {MENU_NODE_RECENT, "Recent"},
        {MENU_NODE_MANAGE, "Manage"}, {MENU_NODE_QUIT, "Quit"}, {MENU_NODE_FAVORITES, "Favorites"},
        {MENU_NODE_COLLECTIONS, "Collections"}};
    for (u32 i = 0U; i < sizeof(roots) / sizeof(roots[0]); i++) if (roots[i].node == node) return roots[i].name;
    return "Empty";
}

/* A thing by its address. A game that is gone has a number no game here has. */
static void say_tile(const char *address, u32 length) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    for (u32 i = 0U; i < catalog.entry_count; i++)
        if (line_is(address, length, catalog_entry_path(i))) { printf(".Game(%u)", i); return; }
    for (u32 i = 0U; i < catalog.system_count; i++) {
        snprintf(line, sizeof(line), "system:%s", catalog_system_name(i));
        if (line_is(address, length, line)) { printf(".System(%u)", i); return; }
    }
    printf(".Game(%d)", 9000 + atoi(address + strlen("/storage/roms/gba/Gone ")));
}
static void say_order(const char *before, const u8 *tile, u32 count) {
    printf("%s.{ count: %u, row: [", before, count);
    for (u32 i = 0U; i < HOME_MAX; i++) {
        if (i) printf(", ");
        if (i >= count) printf(".Empty");
        else if (tile[i] <= MENU_ROOTS) printf(".%s", root_name(tile[i]));
        else say_tile(menu_node[tile[i]].app, (u32)strlen(menu_node[tile[i]].app));
    }
    printf("] }");
}
/* What a new start would show. The names point into one buffer, so the live order is put back after. */
static void say_saved(void) {
    u8 live[HOME_MAX];
    static char kept[2][HOME_MAX][CATALOG_PATH_MAX_BYTES + 1U];
    static u32 side;
    u32 count = home_count;
    side ^= 1U; /* the order may point into the other one already */
    for (u32 i = 0U; i < count; i++) {
        live[i] = home_tile[i];
        if (live[i] > MENU_ROOTS) snprintf(kept[side][i], sizeof(kept[side][i]), "%s", menu_node[live[i]].app);
    }
    int card = storage_ready;
    storage_ready = 1;
    read_home_tiles();
    storage_ready = card;
    say_order("    assert s.saved == ", home_tile, home_count);
    puts("");
    for (u32 i = 0U; i < count; i++) {
        home_tile[i] = live[i];
        if (live[i] > MENU_ROOTS) menu_node[live[i]].key = menu_node[live[i]].app = kept[side][i];
    }
    home_count = count;
}

static void press(u16 code) {
    struct input_event key = {.type = EV_KEY, .code = code, .value = 1};
    if (move_mode) move_input(&key);
    else (void)handle_event(&key);
}
/* The row of "Add to" for Home or Move, or none. */
static int choose(u32 what) {
    for (u32 row = 0U; row < add_rows(); row++)
        if (add_item_on_row(row) == (ITEM_HOME | what)) {
            selection = row;
            press(BTN_EAST);
            return 1;
        }
    return 0;
}

static int on_home; /* the model's cursor is the lit row */

static void one_step(void) {
    static const u16 way[] = {BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT, BTN_DPAD_RIGHT};
    char act[80];
    int kind = one_of(8);
    if (kind == 7 && !move_mode && view != VIEW_ADD && node_is_hidden(MENU_NODE_MANAGE_APPEARANCE_TILES)) kind = 0;
    static char before[HOME_TEXT_MAX];
    u8 was[HOME_MAX];
    memcpy(before, card, sizeof(before));
    before[card_size] = 0;
    int broken = card_size && !read_home_text(before, was, 0);
    refuses = !one_of(5);
    refuses_move = !one_of(5);
    storage_ready = favorites_loaded = 1;
    if (view == VIEW_ADD) {
        if (kind < 4) { strcpy(act, ".ChooseHome"); (void)choose(HOME_ROW_ON); }
        else if (kind < 6) { strcpy(act, ".ChooseMove"); (void)choose(HOME_ROW_MOVE); }
        else if (kind < 7) { strcpy(act, ".B"); press(BTN_SOUTH); }
        else { strcpy(act, ".CloseAdd"); press(BTN_NORTH); }
    } else if (move_mode) {
        if (kind < 4) {
            press(way[one_of(4)]);
            snprintf(act, sizeof(act), ".Go(%u)", home_skip + selection);
        } else if (kind < 6) { strcpy(act, ".A"); press(BTN_EAST); }
        else if (kind < 7) { strcpy(act, ".B"); press(BTN_SOUTH); }
        else {
            strcpy(act, ".LeaveView");
            view = VIEW_SYSTEMS;
            (void)move_still();
            on_home = 0;
        }
    } else {
        u8 row[MENU_ROWS_MAX];
        u32 muted, rows = menu_page_rows(0U, row, &muted);
        storage_ready = one_of(9) > 0;
        favorites_loaded = one_of(9) > 0;
        on_home = kind < 4;
        if (kind < 4) {
            u32 at = (u32)one_of((int)rows);
            snprintf(act, sizeof(act), ".YOnTile(%u)", at);
            open_test_page(MENU_NODE_HOME, row[at]);
            press(BTN_NORTH);
        } else if (kind < 7) {
            int what = one_of(menu_node_leads_somewhere(MENU_NODE_MANAGE_SCREEN_DIMMING) ? 6 : 4);
            if (what < 2) {
                active_system = (u32)one_of((int)catalog.system_count);
                selection = (u32)one_of((int)catalog_system_entry_count(active_system));
                view = VIEW_GAMES;
                snprintf(act, sizeof(act), ".YElsewhere(.Game(%u))", catalog_system_first(active_system) + selection);
            } else if (what < 4) {
                view = VIEW_SYSTEMS;
                selection = (u32)one_of((int)list_count(MENU_LIST_SYSTEMS));
                snprintf(act, sizeof(act), ".YElsewhere(.System(%u))", system_on_row(&catalog, selection));
            } else {
                u32 root = 1U + (u32)one_of(MENU_ROOTS);
                if (what == 4 && root_has_no_tile(root) && menu_node_leads_somewhere(root)) {
                    open_test_page(menu_parent(root), root);
                    snprintf(act, sizeof(act), ".YElsewhere(.%s)", root_name(root));
                } else {
                    open_test_page(MENU_NODE_MANAGE_SCREEN, MENU_NODE_MANAGE_SCREEN_DIMMING);
                    strcpy(act, ".YElsewhere(.Setting)");
                }
            }
            menu_lock = one_of(9) ? 0U : MENU_LOCK_KIOSK;
            press(BTN_NORTH);
        } else {
            strcpy(act, ".Arrange");
            storage_ready = 1;
            open_test_page(MENU_NODE_MANAGE_APPEARANCE, MENU_NODE_MANAGE_APPEARANCE_TILES);
            press(BTN_EAST);
            on_home = 1;
        }
    }
    printf("    s = step(State { can_save: %s, storage: %s, favorites_loaded: %s, locked: %s, ..s }, %s)\n",
           refuses || (refuses_move && broken) ? "false" : "true", storage_ready ? "true" : "false", favorites_loaded ? "true" : "false",
           menu_lock ? "true" : "false", act);
    menu_lock = 0U;
    if (move_mode) move_mark(0); /* only the held tile's name */
    say_order("    assert s.live == ", home_tile, home_count);
    puts("");
    say_saved();
    if (!strcmp(act, ".B") && view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_APPEARANCE) {
        puts("    assert s.mode == .Appearance\n    s.mode = .Browse");
        on_home = 0;
    } else
        printf("    assert s.mode == .%s\n", view == VIEW_ADD ? "AddTo" : move_mode == MOVE_HOLDING ? "Holding"
               : move_mode ? "Arranging" : "Browse");
    if (view == VIEW_ADD) {
        const char *home = "Hidden";
        int move = 0;
        for (u32 row = 0U; row < add_rows(); row++) {
            if (add_item_on_row(row) == (ITEM_HOME | HOME_ROW_ON)) home = add_row_is_member(row) ? "Remove" : "Add";
            if (add_item_on_row(row) == (ITEM_HOME | HOME_ROW_MOVE)) move = 1;
        }
        printf("    assert home_row(s) == .%s && offers_move(s) == %s\n", home, move ? "true" : "false");
    } else if (on_home)
        printf("    assert s.cursor == %u\n", home_skip + selection);
}

/* A file as a person's card has it, now and then a broken one. */
static void make_card(void) {
    static const char *const ids[] = {"play", "listen", "read", "watch", "create", "tools", "recent", "manage", "quit",
                                      "favorites", "collections"};
    char line[20][CATALOG_PATH_MAX_BYTES + 40U];
    u32 lines = 0U, chance = (u32)one_of(4) * 2U + 2U;
    int broken = !one_of(8);
    card_size = 0U;
    if (!one_of(4)) return;
    for (u32 i = 0U; i < 11U; i++)
        if (i == 7U || i == 8U ? !(broken && !one_of(2)) : (u32)one_of(9) < chance) strcpy(line[lines++], ids[i]);
    for (u32 i = (u32)one_of(10); i-- && lines < 19U;) {
        int what = one_of(5);
        if (what < 2) snprintf(line[lines++], sizeof(line[0]), "%s\tA GAME", catalog_entry_path((u32)one_of((int)catalog.entry_count)));
        else if (what < 4) snprintf(line[lines++], sizeof(line[0]), "system:%s\tA SYSTEM", catalog_system_name((u32)one_of((int)catalog.system_count)));
        else snprintf(line[lines++], sizeof(line[0]), "/storage/roms/gba/Gone %d\tGONE", one_of(50));
    }
    for (u32 i = lines; i > 1U;) {
        u32 j = (u32)one_of((int)i--);
        char other[sizeof(line[0])];
        memcpy(other, line[i], sizeof(other));
        memcpy(line[i], line[j], sizeof(other));
        memcpy(line[j], other, sizeof(other));
    }
    /* Twice the same thing is a broken file too. */
    for (u32 i = 0U; i < lines; i++)
        card_size += (u32)snprintf(card + card_size, sizeof(card) - card_size, "%s\n", line[i]);
    card[card_size] = 0;
}
/* The same file for the model, which starts from decoded rows. */
static void say_card(void) {
    char *at = card;
    u32 count = 0U, i = 0U;
    for (u32 k = 0U; k < card_size; k++) count += card[k] == '\n';
    /* The model's order ends at 18. */
    printf("    let s = read(.{ count: %u, row: [", card_size ? count : 0U);
    for (; i < HOME_MAX; i++) {
        if (i) printf(", ");
        if (i >= count || !card_size) { printf(".Empty"); continue; }
        char *end = strchr(at, '\n'), *tab = memchr(at, '\t', (size_t)(end - at));
        if (tab) say_tile(at, (u32)(tab - at));
        else {
            u32 root = 1U;
            while (!line_is(at, (u32)(end - at), menu_node[root].key + 5)) root++;
            printf(".%s", root_name(root));
        }
        at = end + 1;
    }
    printf("] })\n");
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    srand((unsigned)atoi(argv[2]));
    puts("// SPDX-License-Identifier: GPL-2.0-or-later\nnamespace home\n");
    reset_fake_file(-ENOENT, 0, 0);
    setup_test_framebuffer(1U, fake_framebuffer);
    collections_read = 1;
    for (int run = 0; run < atoi(argv[1]); run++) {
        menu_hidden = one_of(2) ? 0U : ~(menu_mask)0U;
        printf("test \"run %d\" {\n", run);
        make_card();
        aside_size = one_of(3) ? 0U : (u32)strlen(strcpy(aside, "an older one\n"));
        char first[HOME_TEXT_MAX], text[HOME_TEXT_MAX];
        u8 was[HOME_MAX];
        u32 first_size = card_size;
        memcpy(first, card, sizeof(first));
        memcpy(text, card, sizeof(text));
        text[card_size] = 0;
        int broken = card_size && !read_home_text(text, was, 0), older = aside_size != 0U;
        style = one_of(3) ? 0 : one_of(2) ? "games" : "systems";
        if (!style) say_card();
        move_mode = MOVE_NONE;
        view = VIEW_MENU;
        storage_ready = favorites_loaded = 1;
        read_home_tiles();
        if (style) {
            if (!home_made) return 3;
            say_order("    let s = read(", home_tile, home_count);
            puts(")");
        }
        open_test_page(MENU_NODE_HOME, 0U);
        printf("    s.create_empty = %s\n    s.tools_empty = %s\n",
               menu_node_leads_somewhere(MENU_NODE_CREATE) ? "false" : "true",
               menu_node_leads_somewhere(MENU_NODE_TOOLS) ? "false" : "true");
        say_order("    assert s.live == ", home_tile, home_count);
        puts("");
        for (int i = 0; i < 14; i++) {
            fake_syscall_trace_count = 0U;
            fake_open_path_count = 0U;
            one_step();
        }
        /* A damaged file is where it was or beside the new one, unless there is an older one. */
        if (broken && !older && !(card_size == first_size && !memcmp(card, first, first_size)) &&
            !(aside_size == first_size && !memcmp(aside, first, first_size))) return 4;
        if (!broken && !older && aside_size) return 5;
        puts("}");
    }
    return 0;
}
