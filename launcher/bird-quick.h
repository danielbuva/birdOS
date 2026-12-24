/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The quick panel on the Menu button (docs/MENU.md, The quick panel). Part of
 * bird-launcher.c. A box over whatever is on the screen, so every look has it
 * without knowing about it: like the screensaver, it draws on the screen while
 * all other drawing goes to a copy, which is put back when it closes. Closed it
 * costs nothing. Its colours and shape are the in-game menu's (bird-look.h). */

#define QUICK_RANDOM 0U       /* the other rows are nodes of the menu */
#define QUICK_BRIGHTNESS 255U

#define QUICK_W 440
#define QUICK_X (((int)RG34XX_FB_WIDTH - QUICK_W) / 2)
#define QUICK_ROWS_Y 54
#define QUICK_ROW_H 32
#define QUICK_FOOT_H 44

#define QUICK_BACK 0x0a0e14U
#define QUICK_BAR 0xefe2d9U
#define QUICK_INK 0x240a12U
#define QUICK_TEXT 0xf4f7faU
#define QUICK_QUIET 0x95a3b3U
#define QUICK_LIT 0xffd24aU

static const u8 quick_offer[] = {MENU_NODE_PLAY_SEARCH, QUICK_RANDOM, QUICK_BRIGHTNESS,
                                 MENU_NODE_MANAGE_NETWORK_WIFI, MENU_NODE_QUIT_SLEEP};
static u8 quick_row[sizeof(quick_offer)];
static u32 quick_count, quick_at;
static u64 quick_light_max;

static __attribute__((noinline, minsize)) u64 quick_light_percent(void) {
    return (read_menu_dim_number(menu_dim_light_fd) * 100UL + quick_light_max / 2U) /
           quick_light_max;
}

static __attribute__((noinline, minsize)) int quick_has_light(void) {
    int fd;
    if (backlight_dir_fd < 0 || !open_menu_light()) return 0;
    fd = (int)syscall6(56, backlight_dir_fd, (long)"max_brightness",
                       O_RDONLY | O_CLOEXEC, 0, 0, 0);
    if (fd < 0) return 0;
    quick_light_max = read_menu_dim_number(fd);
    sys_close(fd);
    return quick_light_max != 0U;
}

static __attribute__((noinline, minsize)) void quick_percent_text(char *out, u64 percent,
                                                                  const char *after) {
    u32 length = 0U;
    if (percent >= 100U) out[length++] = '1';
    if (percent >= 10U) out[length++] = (char)('0' + percent / 10U % 10U);
    out[length++] = (char)('0' + percent % 10U);
    (void)append_text(out, length, after);
}

/* Draws on the screen itself. whole: the box too, not only its rows. */
static __attribute__((noinline, minsize)) void quick_draw(int whole) {
    struct launcher_palette hint;
    const char *action;
    char text[12];
    volatile u8 *hold = fb;
    int height = QUICK_ROWS_Y + (int)quick_count * QUICK_ROW_H + QUICK_FOOT_H;
    int top = ((int)RG34XX_FB_HEIGHT - height) / 2;
    int y, x;
    fb = saver_display;
    if (whole) {
        rectangle(QUICK_X, top, QUICK_W, height, QUICK_LIT);
        rectangle(QUICK_X + 4, top + 4, QUICK_W - 8, height - 8, QUICK_BACK);
        rectangle(QUICK_X + 8, top + 8, QUICK_W - 16, 40, QUICK_BAR);
        draw_item_text(QUICK_X + 20, top + 17, menu_word[WORD_QUICK_TITLE], QUICK_INK);
        if (battery_percent >= 0) {
            quick_percent_text(text, (u64)battery_percent, "%");
            draw_text(QUICK_X + QUICK_W - 20 - (int)string_length(text) * 12,
                      top + 21, text, 2, QUICK_INK);
        }
    }
    for (u32 row = 0U; row < quick_count; row++) {
        u32 what = quick_row[row];
        int lit = row == quick_at;
        y = top + QUICK_ROWS_Y + (int)row * QUICK_ROW_H;
        rectangle(QUICK_X + 8, y, QUICK_W - 16, QUICK_ROW_H - 2, lit ? QUICK_LIT : QUICK_BACK);
        draw_item_text(QUICK_X + 20, y + 5,
                       what == QUICK_RANDOM ? menu_word[WORD_RANDOM]
                       : what == QUICK_BRIGHTNESS ? menu_word[WORD_BRIGHTNESS]
                                                  : menu_node_label(what),
                       lit ? QUICK_INK : QUICK_TEXT);
        if (what == QUICK_BRIGHTNESS) {
            u32 tone = lit ? QUICK_INK : QUICK_QUIET;
            int right = QUICK_X + QUICK_W - 29, left;
            quick_percent_text(text, quick_light_percent(), "%");
            left = right - 3 - (int)string_length(text) * 18;
            draw_item_text(left, y + 5, text, tone);
            /* Chevrons as on a setting: the font has no "<". */
            for (int i = 0; i < 5; i++) {
                int in = 3 * (i < 3 ? i : 4 - i);
                rectangle(left - 12 - in, y + 8 + i * 3, 3, 3, tone);
                rectangle(right + 3 + in, y + 8 + i * 3, 3, 3, tone);
            }
        }
    }
    /* What A and B do, small and centred at the bottom. */
    y = top + height - 28;
    action = menu_word[quick_row[quick_at] == QUICK_BRIGHTNESS ? WORD_CHANGE : WORD_OPEN];
    hint.primary = QUICK_QUIET;
    hint.ink = QUICK_BACK;
    x = QUICK_X + (QUICK_W - control_group_width(action) - 20 -
                   control_group_width(menu_word[WORD_BACK])) / 2;
    rectangle(QUICK_X + 8, y - 6, QUICK_W - 16, 26, QUICK_BACK);
    for (u32 i = 0U; i < 2U; i++) {
        const char *word = i ? menu_word[WORD_BACK] : action;
        draw_face_button(x, y, i ? 'B' : 'A', &hint);
        draw_text(x + 14 + MENU_CONTROL_TEXT_GAP, y, word, MENU_LABEL_SCALE, QUICK_QUIET);
        x += control_group_width(word) + 20;
    }
    framebuffer_barrier();
    fb = hold;
}

/* 0: nothing to open here. A kid's menu has no panel. */
static __attribute__((noinline, minsize)) int quick_open(void) {
    if (menu_lock == MENU_LOCK_KIDS ||
        framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        return 0;
    if (view == VIEW_ADD) close_add();
    if (view == VIEW_CHOICES) {
        choices_leave();
        show_view();
    }
    quick_count = 0U;
    quick_at = 0U;
    for (u32 i = 0U; i < sizeof(quick_offer); i++) {
        u32 what = quick_offer[i];
        if (what == QUICK_RANDOM ? !catalog.entry_count
            : what == QUICK_BRIGHTNESS ? !quick_has_light()
                                       : node_is_hidden(what))
            continue;
        quick_row[quick_count++] = (u8)what;
    }
    finish_slide();
    clip_stop();
    copy_screen(saver_hold, (volatile u32 *)fb);
    saver_display = fb;
    fb = (volatile u8 *)saver_hold;
    saver = SAVER_PANEL;
    quick_draw(1);
    return 1;
}

/* Search from wherever the panel was opened. B comes back there. */
static __attribute__((noinline, minsize)) void quick_search(void) {
    if (view == VIEW_RECENT) return_from_recent();
    if (view != VIEW_SEARCH) {
        remember_origin();
        search_from_panel = 1;
    }
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    view = VIEW_SEARCH;
    search_open();
    reset_selected_text_scroll();
    show_view();
    preserve_early_handoff_state();
}

/* Wi-Fi and Sleep, as their rows in the tree do them: queued before the card. */
static __attribute__((noinline, minsize)) int quick_launch(u32 node) {
    struct pending_launch_state launch = launch_of_item(ITEM_NODE | node);
    if (pending_launch.kind != PENDING_LAUNCH_NONE)
        visibly_cancel_pending_launch("direct-selection");
    if (storage_ready || !STORAGE_ANCHOR_MARKER[0]) return start_launch(&launch);
    queue_pending_launch(launch.kind, launch.index, launch.active_index);
    selected_status = "QUEUED // STORAGE MOUNTING";
    draw_status_update();
    preserve_early_handoff_state();
    log_pending_queued(&pending_launch);
    return ACTION_NONE;
}

static __attribute__((noinline, minsize)) void quick_brightness(int direction) {
    u32 raw = (u32)bird_brightness_step(read_menu_dim_number(menu_dim_light_fd),
                                        quick_light_max, direction);
    (void)write_menu_dim_number(menu_dim_light_fd, raw);
    quick_draw(0);
    chime(CHIME_VALUE);
}

/* A press while the panel is open. */
static __attribute__((noinline, minsize)) int quick_press(u32 code) {
    u32 what = quick_row[quick_at];
    menu_chord = 0;
    if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
        quick_at = (quick_at + (code == BTN_DPAD_UP ? quick_count - 1U : 1U)) % quick_count;
        quick_draw(0);
        chime(CHIME_MOVE);
    } else if (what == QUICK_BRIGHTNESS &&
               (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT || code == BTN_EAST)) {
        quick_brightness(code == BTN_DPAD_LEFT ? -1 : 1);
    } else if (code == BTN_SOUTH || code == BTN_MODE) {
        stop_saver();
        chime(CHIME_BACK);
    } else if (code == BTN_EAST) {
        stop_saver();
        chime(CHIME_SELECT);
        if (what == QUICK_RANDOM) {
            /* From the list on the screen, else any game. */
            u32 scope = random_scope();
            random_pick(scope == RANDOM_NONE ? RANDOM_GAMES : scope);
        } else if (what == MENU_NODE_PLAY_SEARCH) {
            quick_search();
        } else {
            return quick_launch(what);
        }
    }
    return ACTION_NONE;
}
