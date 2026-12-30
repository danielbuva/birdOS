/* Moving things by hand (docs/MENU.md, Moving things): A picks up, the D-pad
 * carries, A puts down, B puts back. The same on Home, in Favorites and in a
 * collection. While it lasts every button comes here, the whole view is drawn
 * after each, and a strip over the bottom says what A and B do. Included once,
 * after handle_event. */
#ifndef BIRD_MOVE_H
#define BIRD_MOVE_H

static u32 move_at, move_from; /* where the held thing is, and was */
static u32 move_view;          /* what is being arranged */
static u32 move_kept[COLLECTION_ROWS_MAX]; /* the order before it was picked up */
static char move_label[48];
static const char *move_label_was;
static u8 move_label_node;

static u32 move_index(void) { return view == VIEW_MENU ? home_skip + selection : selection; }

/* How many rows can be moved among. Favorite games keep the catalogue's order,
 * after the other favorites. */
static __attribute__((noinline, minsize)) u32 move_count(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted;
    if (view == VIEW_MENU) return menu_page_rows(0U, row, &muted);
    return view == VIEW_FAVORITES ? favorite_place_count : open_count;
}

/* The list behind the view, and how long it is. */
static u32 *move_list(u32 *count) {
    *count = view == VIEW_FAVORITES ? favorite_place_count : open_count;
    return view == VIEW_FAVORITES ? favorite_places : open_items;
}

/* Takes the thing at row from and puts it at row to; the rest close up. */
static __attribute__((noinline, minsize)) void move_shift(u32 from, u32 to) {
    u32 count, *list;
    if (view == VIEW_MENU) {
        u8 row[MENU_ROWS_MAX];
        u32 muted, a = 0U, b = 0U;
        (void)menu_page_rows(0U, row, &muted);
        while (home_tile[a] != row[from]) a++;
        while (home_tile[b] != row[to]) b++;
        for (; a < b; a++) home_tile[a] = home_tile[a + 1U];
        for (; a > b; a--) home_tile[a] = home_tile[a - 1U];
        home_tile[b] = row[from];
        menu_row_count = home_page_rows(menu_row, &menu_row_muted);
        return;
    }
    list = move_list(&count);
    u32 held = list[from];
    for (; from < to; from++) list[from] = list[from + 1U];
    for (; from > to; from--) list[from] = list[from - 1U];
    list[to] = held;
}

/* The held tile's name is marked, for a look that draws names. */
static __attribute__((noinline, minsize)) void move_mark(int on) {
    if (move_label_was) {
        menu_node[move_label_node].label = move_label_was;
        move_label_was = 0;
    }
    if (!on || view != VIEW_MENU) return;
    move_label_node = menu_row[selection];
    move_label_was = menu_node[move_label_node].label;
    u32 length = append_text(move_label, 0U, "> ");
    for (const char *c = move_label_was; *c && length < sizeof(move_label) - 3U; c++)
        move_label[length++] = *c;
    (void)append_text(move_label, length, " <");
    menu_node[move_label_node].label = move_label;
}

/* Drawn over the menu as the volume bar is, so that a look that redraws only
 * what changed never has it in its picture. The next press takes it away. */
static __attribute__((noinline, minsize)) void move_strip(void) {
    volatile u8 *under;
    int take = framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    struct bird_level_colours c;
    char text[96];
    u32 length = 0U;
    const char *say = menu_word[move_mode == MOVE_HOLDING ? WORD_MOVE_DROP : WORD_MOVE_PICK];
    if (take) {
        level_take();
        level_at = (struct quick_rect){12, 420, SCREEN_W - 12, 468};
        level_until_ms = (u64)-1;
    }
    under = fb;
    if (take) fb = saver_display;
    level_colours(&c); /* the look's, as the volume bar wears them */
    for (; say[length] && length < sizeof(text) - 1U; length++) text[length] = say[length];
    text[length] = 0;
    bird_level_box(level_rect, 0, 12, 420, SCREEN_W - 24, 48, c.edge); /* over the help line */
    bird_level_box(level_rect, 0, 15, 423, SCREEN_W - 30, 42, c.back);
    draw_text(SCREEN_W / 2 - (int)length * 6, 437, text, 2, c.ink);
    fb = under;
    framebuffer_barrier();
}

static __attribute__((noinline, minsize)) void move_draw(void) {
    show_view();
    if (move_mode) move_strip();
    else level_hide();
}

static __attribute__((noinline, minsize)) void move_pick(void) {
    u32 count;
    if (move_index() >= move_count()) return;
    if (view == VIEW_MENU) {
        for (u32 i = 0U; i < home_count; i++) move_kept[i] = home_tile[i];
    } else {
        const u32 *list = move_list(&count);
        for (u32 i = 0U; i < count; i++) move_kept[i] = list[i];
    }
    move_at = move_from = move_index();
    move_mode = MOVE_HOLDING;
    move_mark(1);
}

/* 0: the card has the new order. */
static __attribute__((noinline, minsize)) int move_save(void) {
    if (view == VIEW_MENU) {
        if (write_home(home_tile, home_count, 0, 0)) return 1;
#ifdef BIRD_TILE_WORD
        remember_home_tiles();
#endif
        return 0;
    }
    if (view == VIEW_FAVORITES) return save_favorites() < 0;
    char line[CATALOG_PATH_MAX_BYTES + 1U], next[CATALOG_PATH_MAX_BYTES + 1U];
    u32 length = item_line(open_items[move_at], line), after = 0U;
    if (!length) return 1;
    line[length] = 0;
    if (move_at + 1U < open_count) after = item_line(open_items[move_at + 1U], next);
    next[after] = 0;
    return move_in_collection(open_name, line, after ? next : 0);
}

/* The order from before the pick up, in memory. The view may have changed. */
static __attribute__((noinline, minsize)) void move_put_back(void) {
    move_mark(0);
    if (move_view == VIEW_MENU) {
        for (u32 i = 0U; i < home_count; i++) home_tile[i] = (u8)move_kept[i];
        if (view == VIEW_MENU && !menu_page)
            menu_row_count = home_page_rows(menu_row, &menu_row_muted);
        return;
    }
    u32 *list = move_view == VIEW_FAVORITES ? favorite_places : open_items;
    u32 count = move_view == VIEW_FAVORITES ? favorite_place_count : open_count;
    for (u32 i = 0U; i < count; i++) list[i] = move_kept[i];
}

/* Ends arranging with nothing written: what is held goes back. 1 if there was
 * anything to end. Before a new game list is taken over, too: the kept order
 * holds the old list's numbers. */
static __attribute__((noinline, minsize)) int move_end(void) {
    if (!move_mode) return 0;
    if (move_mode == MOVE_HOLDING) move_put_back();
    move_mode = MOVE_NONE;
    level_hide(); /* the strip */
    return 1;
}

/* The row lit, on whatever page it is. */
static __attribute__((noinline, minsize)) void move_light(u32 at) {
    if (view == VIEW_MENU) {
        u8 row[MENU_ROWS_MAX];
        u32 muted;
        (void)menu_page_rows(0U, row, &muted);
        (void)go_to_menu_page(0U, row[at]);
    } else
        selection = at;
}

/* Y > Move picks up at once and ends when put down. From Settings > Home tiles
 * nothing is held yet, and B leaves. */
static void move_start(int hold) {
    move_mode = MOVE_ARRANGING;
    move_once = (u8)hold;
    move_view = view;
    if (hold) move_pick();
}

/* 0: what was being arranged is no longer on screen, so it is over. */
static __attribute__((noinline, minsize)) int move_still(void) {
    if (view == move_view && !(view == VIEW_MENU && menu_page) &&
        (move_mode != MOVE_HOLDING || move_at < move_count()))
        return 1;
    (void)move_end();
    draw_screen();
    return 0;
}

static __attribute__((noinline, minsize)) void move_input(const struct input_event *event) {
    int direction, failed = 0;
    u32 steps;
    int key = event->type == EV_KEY && event->value == 1;
    if (decode_navigation_event(event, &direction, &steps) == NAVIGATION_EVENT_MOVEMENT ||
        (key && (event->code == BTN_DPAD_UP || event->code == BTN_DPAD_DOWN ||
                 event->code == BTN_DPAD_LEFT || event->code == BTN_DPAD_RIGHT ||
                 event->code == H700_BTN_TL || event->code == H700_BTN_TR))) {
        move_mark(0);
        (void)handle_event(event);
        /* A look may use a direction to leave: what was held goes back. */
        if (view != move_view || (view == VIEW_MENU && menu_page)) {
            (void)move_end();
            draw_screen();
            return;
        }
        if (move_mode == MOVE_HOLDING) {
            u32 to = move_index(), count = move_count();
            if (to >= count) to = count - 1U;
            move_shift(move_at, to);
            move_at = to;
            move_light(to);
            move_mark(1);
        }
    } else if (key && event->code == BTN_EAST) { /* A */
        chime(CHIME_SELECT);
        if (move_mode == MOVE_HOLDING) {
            move_mark(0);
            failed = move_at != move_from && move_save();
            if (failed) move_put_back();
            move_mode = move_once ? MOVE_NONE : MOVE_ARRANGING;
            log_text(failed ? "move result=failed\n" : "move result=saved\n");
        } else
            move_pick();
    } else if (key && event->code == BTN_SOUTH) { /* B */
        chime(CHIME_BACK);
        if (move_mode == MOVE_HOLDING) {
            move_put_back();
            move_light(move_from);
            move_mode = move_once ? MOVE_NONE : MOVE_ARRANGING;
        } else {
            move_mode = MOVE_NONE;
            (void)go_to_menu_page(MENU_NODE_MANAGE_APPEARANCE, MENU_NODE_MANAGE_APPEARANCE_TILES);
        }
    } else {
        if (key) move_strip(); /* the press took it away */
        return;
    }
    move_draw();
    if (failed) {
        level_hide(); /* the strip is over the line that says it */
        draw_status_with(menu_word[WORD_NOT_SAVED]);
    }
}

#endif
