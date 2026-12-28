/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pages another program fills: Wi-Fi, Bluetooth, Profiles and Multiplayer's game
 * (docs/MENU.md, Pages with a program behind them). Part of bird-launcher.c.
 *
 * Opening the row starts its program through bird-init. The program writes the
 * whole page to a file and says "Page" on the menu's level socket; the menu draws
 * it as rows of its own, so every layout has them, moves the highlight without
 * asking, and says each press that is about a row back in a datagram. Nothing here
 * runs, and nothing is read, before such a row is opened.
 *
 * Each program listens on a socket of its own, "bird-page-" and the page's name, so
 * that one still ending never holds up the next. "Q" says its page was left. It is
 * one datagram and is lost on a program that has not bound yet, so whatever still
 * says "Page" for a page that is not open is told again. A program that heard "Q"
 * writes nothing more.
 *
 * The file is fields that each end in a zero (launcher/bird-page-out.h writes it):
 * the page's name, flags, a note, then for each row its flags and id, its text
 * ("LABEL  VALUE"), its label alone, what A and X do, and a note. An empty row ends it. */
#define PAGE_FILE "/run/bird/page"
#define PAGE_BYTES 12288U
#define PAGE_ASK_MS 8000U
#define PAGE_ASKS 3U /* then its program isn't there, or never answers */
_Static_assert(MENU_NODES_ALL <= 256U, "a row's node is one byte");
_Static_assert(MENU_SERVED <= MENU_ROWS_MAX, "a page holds them");

static u8 page_leaves; /* it wants its screen: the menu makes way */
static u8 page_moved;  /* the person moved the highlight on this page */
static u64 page_ask_ms;
static u8 page_asks;
static u8 page_side;
static char page_text[2][PAGE_BYTES];

/* What opens as a page here is a program's own screen in any other menu. */
static const char *page_name(u32 node) {
    if (menu_node[node].kind != MENU_KIND_OPEN) return 0;
    switch (menu_node[node].target) {
    case ACTION_WIFI: return "bird-page-wifi";
    case ACTION_BLUETOOTH: return "bird-page-bluetooth";
    case ACTION_PLAYERS: return "bird-page-players";
    case ACTION_TOGETHER: return "bird-page-together";
    default: return 0;
    }
}

/* A datagram to the program of one page. False: nobody listens. */
static __attribute__((noinline, minsize)) int page_send_to(const char *page, const char *text) {
    struct unix_address address;
    u32 length = 1U;
    int fd = extras_socket(), told;
    if (fd < 0) return 0;
    address.family = 1;
    address.path[0] = 0;
    for (const char *at = "bird-page-"; *at; at++) address.path[length++] = *at;
    while (*page && length < 40U) address.path[length++] = *page++;
    told = syscall6(206, fd, (long)text, string_length(text), 0x40 /* MSG_DONTWAIT */,
                    (long)&address, 2U + length) >= 0;
    sys_close(fd);
    return told;
}

/* One press on the page that is open, and the row it is about. */
static __attribute__((noinline, minsize)) int page_tell(char what) {
    char text[PAGE_ID_MAX + 2U];
    text[0] = what;
    (void)append_text(text, 1U, view == VIEW_MENU && served_row(selected_node())
                                    ? served[selected_node() - SERVED_FIRST].id : "");
    return page_send_to(page_name(page_node) + 10, text);
}

/* The page with one line of the menu's own on it. */
static __attribute__((noinline, minsize)) void page_line(u32 node, const char *text, const char *note) {
    struct menu_node *row = &menu_node[SERVED_FIRST];
    served[0] = (struct served_row){"", text, 0, 0, note, SERVED_MUTED, 0};
    row->label = text;
    row->kind = MENU_KIND_SERVED;
    row->parent = (u8)node;
    menu_node[node].first = (u8)SERVED_FIRST;
    menu_node[node].count = 1U;
    page_node = node;
    page_note = 0;
    page_backs = page_leaves = page_moved = 0U;
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    (void)go_to_menu_page(node, 0U);
}

/* The caller draws. */
static __attribute__((noinline, minsize)) void page_open(u32 node) {
    /* One page straight from another, before page_service saw the first one left. */
    if (page_state >= PAGE_ASKED && page_node != node) (void)page_send_to(page_name(page_node) + 10, "Q");
    page_line(node, menu_word[WORD_LOADING], 0);
    page_state = PAGE_ASKED;
    page_ask_ms = 0U;
    page_asks = 0U;
}

/* A heading is passed, in the direction of the move. */
static __attribute__((noinline, minsize)) u32 served_land(u32 row, int direction) {
    if (menu_page != page_node) return row;
    page_moved = 1U;
    for (u32 tries = 0U; tries < menu_row_count && served[row].flags & SERVED_HEADING; tries++)
        row = moved_row(row, menu_row_count, direction, 1U);
    return row;
}

static int same_words(const char *a, const char *b) {
    return a == b || (a && b && string_equal(a, b));
}

static char *page_next(char **at, const char *end) {
    char *field = *at;
    while (*at < end && **at) ++*at;
    if (*at < end) ++*at;
    return field;
}

/* The program wrote the page anew. Rows that read as before are left alone. */
static __attribute__((noinline, minsize)) void page_take(void) {
    static struct served_row before[MENU_SERVED];
    const char *was[MENU_SERVED];
    struct launcher_palette palette;
    char *text = page_text[page_side ^= 1U], *at = text, *flags;
    const char *old_note = selected_note(), *old_a = selected_action();
    const char *name = page_name(page_node);
    u32 count = 0U, old_count = menu_row_count, old = selection, select = SERVED_NONE;
    u32 wanted = SERVED_NONE;
    u8 moved;
    u32 random = random_scope(), old_first = viewport_first(view, selection), first;
    long size;
    size = read_small_file(PAGE_FILE, text, PAGE_BYTES);
    if (size > 0) {
        const char *from = page_next(&at, text + size);
        if (page_state < PAGE_ASKED || view != VIEW_MENU || menu_page != page_node ||
            !string_equal(from, name + 10)) {
            (void)page_send_to(from, "Q"); /* it missed that its page was left */
            size = 0;
        }
    }
    if (size <= 0) {
        page_side ^= 1U;
        return;
    }
    flags = page_next(&at, text + size);
    page_backs = page_leaves = 0U;
    for (; *flags; flags++) {
        page_backs |= *flags == 'b';
        page_leaves |= *flags == 'e';
        if (*flags == 'q') { /* it has ended */
            page_backs = 0U;
            (void)go_back();
            return;
        }
    }
    if (page_leaves) return;
    page_note = page_next(&at, text + size);
    if (!*page_note) page_note = 0;
    for (u32 i = 0U; i < MENU_SERVED; i++) {
        before[i] = served[i];
        was[i] = menu_node[SERVED_FIRST + i].label;
    }
    while (count < MENU_SERVED && at < text + size && *at) {
        struct served_row *row = &served[count];
        struct menu_node *node = &menu_node[SERVED_FIRST + count];
        const char *head = page_next(&at, text + size);
        row->flags = (u8)(head[0] - '@');
        row->bars = (u8)(head[1] - '0');
        row->id = head + 2;
        node->label = page_next(&at, text + size);
        row->label = page_next(&at, text + size);
        row->a = page_next(&at, text + size);
        row->x = page_next(&at, text + size);
        row->note = page_next(&at, text + size);
        node->kind = MENU_KIND_SERVED;
        node->parent = (u8)page_node;
        if (row->flags & SERVED_SELECT) wanted = count;
        if (!(row->flags & SERVED_HEADING) && old < MENU_SERVED && string_equal(row->id, before[old].id))
            select = count;
        count++;
    }
    if (!count) return;
    menu_node[page_node].count = (u8)count;
    (void)go_to_menu_page(page_node, SERVED_FIRST);
    /* The highlight stays on its row. The program's own wish counts until the person
     * has moved, and again once that row has gone. */
    if (wanted != SERVED_NONE && (!page_moved || select == SERVED_NONE)) select = wanted;
    page_moved &= select != SERVED_NONE;
    moved = page_moved;
    selection = served_land(select == SERVED_NONE ? old < count ? old : count - 1U : select, 1);
    page_moved = moved;
    page_state = PAGE_SHOWN;
    reset_selected_text_scroll();
    /* The words stand in the file's other half now: compared by letter. */
    if (!same_words(old_note, selected_note())) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    if (!same_words(old_a, selected_action()) || random || random_scope())
        pending_render_invalid |= RENDER_INVALID_HELP;
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    first = viewport_first(view, selection);
    for (u32 i = 0U; i < MENU_PAGE_ROWS; i++) {
        u32 row = first + i;
        if (first == old_first && row < count && row < old_count && row < MENU_SERVED &&
            (row == selection) == (row == old) && same_words(was[row], menu_node[SERVED_FIRST + row].label) &&
            before[row].flags == served[row].flags && before[row].bars == served[row].bars)
            continue;
        rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y + (int)i * MENU_ROW_SPACING, MENU_ROW_WIDTH,
                  MENU_ROW_H, palette.menu_panel);
        if (row < count) draw_list_row(row, i, &palette);
    }
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

/* Between presses while a page is open, or due after its program had the screen.
 * Whichever way the page was left, this is where its program hears of it. */
static __attribute__((noinline, minsize)) int page_service(void) {
    if (page_state == PAGE_DUE) {
        if (!storage_ready) return ACTION_NONE;
        if (view == VIEW_MENU && menu_node_leads_somewhere(page_node) && !node_is_locked(page_node)) {
            page_open(page_node);
            show_view();
        } else {
            page_state = PAGE_CLOSED;
            return ACTION_NONE;
        }
    }
    if (view != VIEW_MENU || menu_page != page_node) {
        (void)page_tell('Q');
        page_state = PAGE_CLOSED;
        menu_node[page_node].count = 0U;
        return ACTION_NONE;
    }
    if (page_leaves) {
        /* The menu is left on the page's row, or on the game it was opened for,
         * and the next one opens a page of settings again. */
        u32 node = page_node;
        int action;
        page_state = PAGE_CLOSED;
        page_leaves = 0U;
        page_comes_back = !together;
        (void)go_back();
        action = launch_tool(node);
        page_comes_back = 0U;
        return action;
    }
    if (page_state == PAGE_ASKED && storage_ready && boot_ms() >= page_ask_ms) {
        char text[40];
        if (page_asks++ == PAGE_ASKS) {
            (void)go_back();
            show_view();
            return ACTION_NONE;
        }
        tell_init(text, append_text(text, append_text(text, 0U, "restart "), page_name(page_node)));
        page_ask_ms = boot_ms() + PAGE_ASK_MS;
    }
    return ACTION_NONE;
}

static __attribute__((noinline, minsize)) u64 page_poll_timeout(u64 timeout_ms) {
    u64 now, wait;
    if (page_state != PAGE_ASKED || !storage_ready) return timeout_ms;
    now = boot_ms();
    wait = page_ask_ms > now ? page_ask_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* Select and Start together leave the page, whatever its program shows. */
static __attribute__((noinline, minsize)) int page_chord(void) {
    u64 held[12] = {0};
    if (page_state < PAGE_ASKED || sys_ioctl(input_fd, EVIOCGKEY_HELD, held) < 0 ||
        !(held[BTN_SELECT / 64] >> (BTN_SELECT % 64) & held[BTN_START / 64] >> (BTN_START % 64) & 1U))
        return 0;
    page_backs = 0U;
    chime(CHIME_BACK);
    (void)go_back();
    return 1;
}

/* ---- Multiplayer (docs/NETPLAY.md) ---- */

/* The games' folders two handhelds can play together: tools/system/bird-together.c
 * holds the same, with what runs each. */
#define TOGETHER_FOLDERS "GB GBC FC SNES MD MS SG1000 PCE A2600 NEOGEO CPS1 CPS2 FBNEO PSP "
#define TOGETHER_GAME "/run/bird/together-game"

static __attribute__((noinline, minsize)) int together_folder(const char *path) {
    const char *word = TOGETHER_FOLDERS;
    if (!catalog_path_supported(path)) return 0;
    path += sizeof(CATALOG_GAME_ROOT); /* and the slash after it */
    if (string_starts_with(path, ".sd2/")) path += 5;
    while (*word) {
        u32 length = 0U;
        while (word[length] != ' ' && word[length] == path[length]) length++;
        if (word[length] == ' ' && path[length] == '/') return 1;
        while (*word++ != ' ') {}
    }
    return 0;
}

/* The person's own systems of these, in the order of their Systems page. */
static __attribute__((noinline, minsize)) void together_read(void) {
    together_count = 0U;
    for (u32 system = 0U; system < catalog.system_count; system++)
        if (catalog_system_entry_count(system) &&
            together_folder(catalog_entry_path(catalog_system_first(system))))
            together_row[together_count++] = (u8)system;
}

static __attribute__((noinline, minsize)) void together_open(void) {
    together_read();
    selection = 0U;
    if (together_count) {
        together = 1U;
        view = VIEW_SYSTEMS;
        return;
    }
    page_line(MENU_NODE_PLAY_TOGETHER, menu_word[WORD_NO_TOGETHER], menu_word[WORD_TOGETHER_NOTE]);
    page_state = PAGE_SHOWN;
}

/* Host or Join for this game: the page's program reads which one it is. */
static __attribute__((noinline, minsize)) void together_choose(u32 game) {
    const char *path = catalog_entry_path(game);
    long fd = storage_ready ? fixed_create(TOGETHER_GAME, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600) : -1;
    int written = fd >= 0 && write_exact((int)fd, path, string_length(path)) == 0;
    if (fd >= 0) sys_close((int)fd);
    if (!written) return;
    together_from = selection;
    page_open(MENU_NODE_PLAY_TOGETHER);
    show_view();
}
