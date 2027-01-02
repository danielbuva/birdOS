/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The quick panel on the Menu button (docs/MENU.md, The quick panel). Part of
 * bird-launcher.c. A box over whatever is on the screen, so every look has it
 * without knowing about it: like the screensaver, it draws on the screen while
 * all other drawing goes to a copy, which is put back when it closes. Closed it
 * costs nothing. Its colours and shape are the in-game menu's (bird-look.h). */


#include "bird-quick-style.h"

#ifndef BIRD_EDITABLE_QUICK_PANEL
#define BIRD_EDITABLE_QUICK_PANEL 0
#endif

static const u8 quick_offer[] = {MENU_NODE_PLAY_SEARCH, QUICK_RANDOM, QUICK_BRIGHTNESS,
                                 MENU_NODE_MANAGE_NETWORK_WIFI, MENU_NODE_MANAGE, MENU_NODE_QUIT_SLEEP, QUICK_MUSIC,
#ifdef LOOK_WAY_BACK
                                 QUICK_WAY_BACK,
#endif
};
static u8 quick_row[sizeof(quick_offer)];
static u32 quick_count, quick_at;
static u64 quick_light_max;
/* A second press this soon after the panel opened asks for what was played last
 * (docs/GAME_SWITCH.md, A double tap). Only while the trial file is there. */
#define QUICK_TWICE_MS 400U
#define QUICK_TWICE_FILE "/run/bird/game-switch"
static u64 quick_twice_until;

/* Music that plays on its own (tools/music): the panel has a row for it and its
 * name for a title. Nothing playing costs the one failed open. */
#define QUICK_MUSIC_NOW "/run/bird/music.now"
static u8 quick_playing, quick_paused;
static char quick_song[24];

static __attribute__((noinline, minsize)) void quick_music_read(void) {
    char text[64];
    long n, at = 0, fd = fixed_open(QUICK_MUSIC_NOW, O_RDONLY | O_CLOEXEC);
    u32 length = 0U;
    quick_playing = 0U;
    if (fd < 0) return;
    n = sys_read((int)fd, text, sizeof(text));
    sys_close((int)fd);
    if (n < 1) return;
    quick_playing = 1U;
    quick_paused = text[0] == 'p' && text[1] == 'a';
    while (at < n && text[at++] != '\n') {}
    while (at < n && text[at] != '\n' && length < sizeof(quick_song) - 1U) {
        char c = text[at++];
        quick_song[length++] = c >= 'a' && c <= 'z' ? (char)(c - 32) : c;
    }
    quick_song[length] = 0;
}

static __attribute__((noinline, minsize)) void quick_music_tell(const char *word, u32 length) {
    static const struct unix_address address = {1, "/run/bird/music.sock"};
    int fd = extras_socket();
    if (fd < 0) return;
    extras_send(fd, &address, sizeof("/run/bird/music.sock"), word, length);
    sys_close(fd);
}

static __attribute__((noinline, minsize)) const char *quick_title(void) {
    return quick_playing && quick_song[0] ? quick_song : menu_word[WORD_QUICK_TITLE];
}

static __attribute__((noinline, minsize)) const char *quick_music_word(void) {
    return menu_word[quick_paused ? WORD_PLAY_MUSIC : WORD_PAUSE_MUSIC];
}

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

/* The button program owns the volume (bird-fixed-controls): it is asked with
 * "+", "-" or "?" and answers on the level socket (bird-level.h). */
static u8 quick_volume = 255U; /* not known */

static __attribute__((noinline, minsize)) void quick_volume_ask(const char *what) {
    static const struct unix_address address = {1, "\0" "bird-controls-volume"};
    int fd = extras_socket();
    if (fd < 0) return;
    extras_send(fd, &address, sizeof("\0" "bird-controls-volume") - 1U, what, 1U);
    sys_close(fd);
}

static __attribute__((noinline, minsize)) void quick_percent_text(char *out, u64 percent,
                                                                  const char *after) {
    u32 length = 0U;
    if (percent >= 100U) out[length++] = '1';
    if (percent >= 10U) out[length++] = (char)('0' + percent / 10U % 10U);
    out[length++] = (char)('0' + percent % 10U);
    (void)append_text(out, length, after);
}

/* The Wi-Fi row says how Wi-Fi is, in every look. */
static __attribute__((noinline, minsize)) const char *quick_wifi_label(void) {
    int state = wifi_link_state();
    return menu_word[state == WIFI_IS_UP ? WORD_WIFI_CONNECTED
                     : state == WIFI_IS_WAITING ? WORD_WIFI_WAITING : WORD_WIFI_OFF];
}

/* The level a row shows: empty for the other rows. */
static __attribute__((noinline, minsize)) void quick_level_text(char *out, u32 what) {
    out[0] = 0;
    if (what == QUICK_BRIGHTNESS) quick_percent_text(out, quick_light_percent(), "%");
}

static int quick_is_level(u32 what) { return what == QUICK_BRIGHTNESS; }

static __attribute__((noinline, minsize)) void quick_copy_area(volatile u32 *to,
                                                               const volatile u32 *from) {
    for (int y = quick_area.y0; y < quick_area.y1; y++) {
        int at = y * (int)RG34XX_FB_WIDTH + quick_area.x0;
        copy_pixels(to + at, from + at, (u32)(quick_area.x1 - quick_area.x0));
    }
}

#if BIRD_EDITABLE_QUICK_PANEL
#include "bird-quick-edit.h"
#endif

/* Settings' own Brightness and Volume rows (bird-link-rows.h). The volume is
 * asked for each time: until it is told, the row has the last one known. */
static __attribute__((noinline, minsize)) int level_of_row(u32 link, char *value) {
    if (link == LINK_BRIGHTNESS) {
        if (!quick_has_light()) return 0;
        quick_level_text(value, QUICK_BRIGHTNESS);
        return 1;
    }
    quick_volume_ask("?");
    if (quick_volume > 100U) return 0;
    quick_percent_text(value, quick_volume, "%");
    return 1;
}

#ifdef LOOK_PANEL_DRAWS
/* Only the panel's rectangle goes from the page to the screen. */
static __attribute__((noinline, minsize)) void quick_show(struct quick_rect at) {
    if (at.x1 > at.x0) quick_area = at; /* else quick_art3 has shown it */
    quick_copy_area((volatile u32 *)saver_display, quick_page);
    framebuffer_barrier();
}

static __attribute__((noinline, minsize)) const char *quick_label(u32 what) {
    return what == MENU_NODE_MANAGE_NETWORK_WIFI ? quick_wifi_label()
           : what == QUICK_RANDOM ? menu_word[WORD_RANDOM_GAME]
           : what == QUICK_BRIGHTNESS ? menu_word[WORD_BRIGHTNESS]
           : what == QUICK_MUSIC ? quick_music_word()
                                      : menu_node_label(what);
}

/* The look draws all of it. */
static __attribute__((noinline, minsize)) void quick_draw_look(void) {
    struct quick_view v;
    volatile u8 *hold = fb;
    v.title = quick_title();
    v.open = menu_word[quick_is_level(quick_row[quick_at]) ? WORD_CHANGE : WORD_OPEN];
    v.back = menu_word[WORD_BACK];
    v.count = (u8)quick_count;
    v.at = (u8)quick_at;
    v.light = QUICK_ROWS;
    v.value[0] = v.battery[0] = 0;
    for (u32 row = 0U; row < quick_count; row++) {
        v.label[row] = quick_label(quick_row[row]);
        v.what[row] = quick_row[row];
        if (!quick_is_level(quick_row[row])) continue;
        v.light = (u8)row;
        quick_level_text(v.value, quick_row[row]);
    }
    if (battery_percent >= 0) quick_percent_text(v.battery, (u64)battery_percent, "%");
    copy_screen(quick_page, (volatile u32 *)saver_hold);
    fb = (volatile u8 *)quick_page;
    quick_show(look_panel_draw(&v));
    fb = hold;
}
#endif

#if defined LOOK_PANEL_DRAWS && !defined LOOK_PANEL_WHEN
static __attribute__((noinline, minsize)) void quick_draw(int whole) {
#if BIRD_EDITABLE_QUICK_PANEL
    if (quick_edit_available && storage_ready && !menu_lock) { quick_edit_draw(); return; }
#endif
    (void)whole;
    quick_draw_look();
}
#else
static __attribute__((noinline, minsize)) void quick_style_now(struct quick_style *s) {
    *s = (struct quick_style){
        .back = 0x0a0e14U, .edge = 0xffd24aU, .title_bar = 0xefe2d9U, .title = 0x240a12U,
        .line = 0x0a0e14U, .text = 0xf4f7faU, .lit = 0xffd24aU, .lit_ink = 0x240a12U,
        .lit_bar = 0xffd24aU, .quiet = 0x95a3b3U, .badge = 0x95a3b3U, .badge_ink = 0x0a0e14U,
        .width = 440, .row_h = 32, .edge_px = 4, .title_h = 40, .foot_h = 44,
        .button = 20, .badge_radius = 7};
#ifdef LOOK_PANEL
    look_panel(s);
#endif
}

#ifndef LOOK_PANEL
/* The menu's own letters, and a round button made of four bars: a look's soft
 * corners and letters are in no program that has no use for them. */
static __attribute__((noinline, minsize)) void quick_box(int x, int y, int w, int h, int r,
                                                         u32 colour, const u32 *behind) {
    static const u8 cut[4] = {6, 3, 1, 0};
    (void)behind;
    if (!r) rectangle(x, y, w, h, colour);
    else
        for (int i = 0; i < 4; i++)
            rectangle(x + cut[i], y + 2 * i, w - 2 * cut[i], h - 4 * i, colour);
}

static __attribute__((noinline, minsize)) int quick_width(const struct quick_style *s,
                                                          int small, const char *text) {
    (void)s;
    return (int)string_length(text) * (small ? 12 : 18);
}

static __attribute__((noinline, minsize)) void quick_text(const struct quick_style *s,
                                                          int small, int x, int mid,
                                                          const char *text, u32 colour,
                                                          u32 back) {
    (void)s;
    (void)back;
    if (small) draw_text(x, mid - 7, text, 2, colour);
    else draw_item_text(x, mid - 10, text, colour);
}
#else
/* A box with soft round corners. behind: what shows around them, or 0 for the
 * screen as it was before the panel opened. */
static __attribute__((noinline)) void quick_box(int x, int y, int w, int h, int r,
                                               u32 colour, const u32 *behind) {
    volatile u32 *screen = (volatile u32 *)fb;
    if (r * 2 > h) r = h / 2;
    rectangle(x, y + r, w, h - 2 * r, colour);
    rectangle(x + r, y, w - 2 * r, r, colour);
    rectangle(x + r, y + h - r, w - 2 * r, r, colour);
    for (int row = 0; row < r; row++)
        for (int column = 0; column < r; column++) {
            u32 n = 0U;
            for (int i = 0; i < 16; i++) {
                int dx = (r - column) * 8 - (i % 4 * 2 + 1), dy = (r - row) * 8 - (i / 4 * 2 + 1);
                n += dx * dx + dy * dy <= r * r * 64;
            }
            for (int corner = 0; n && corner < 4; corner++) {
                int at = (y + (corner & 2 ? h - 1 - row : row)) * (int)RG34XX_FB_WIDTH +
                         x + (corner & 1 ? w - 1 - column : column);
                screen[at] = quick_mix(colour, behind ? *behind : saver_hold[at], n);
            }
        }
}

#define QUICK_LINE 96U /* what bird-toast.h says is longer than a row */

/* A look's letters. */
static __attribute__((noinline, minsize)) int quick_cased(int small, const char *text,
                                                          u32 letters, char *out) {
    int word = 1, width = 0;
    u32 length = 0U;
    struct quick_glyph g;
    for (; *text && length < QUICK_LINE; text++) {
        char c = *text;
        if (language_byte(c)) return -1; /* only the menu has these */
        if (c >= 'A' && c <= 'Z' && (letters == 2U || (letters == 1U && !word)))
            c = (char)(c + 32);
        word = c == ' ' || c == '-' || c == '&';
        if (!look_panel_glyph(small, (u8)c, &g)) return -1;
        width += g.advance;
        out[length++] = c;
    }
    out[length] = 0;
    return width;
}

static __attribute__((noinline, minsize)) int quick_width(const struct quick_style *s,
                                                          int small, const char *text) {
    char cased[QUICK_LINE + 1U];
    int width = quick_cased(small, text, s->letters, cased);
    return width >= 0 ? width : (int)string_length(text) * (small ? 12 : 18);
}

/* Text with its middle at mid, on a plain colour. */
static __attribute__((noinline, minsize)) void quick_text(const struct quick_style *s,
                                                          int small, int x, int mid,
                                                          const char *text, u32 colour,
                                                          u32 back) {
    char cased[QUICK_LINE + 1U];
    if (quick_cased(small, text, s->letters, cased) < 0) {
        if (small) draw_text(x, mid - 7, text, 2, colour);
        else draw_item_text(x, mid - 10, text, colour);
        return;
    }
    volatile u32 *screen = (volatile u32 *)fb;
    for (const char *at = cased; *at; at++) {
        struct quick_glyph g;
        const u8 *ink;
        u32 run = 0U, cover = 0U;
        (void)look_panel_glyph(small, (u8)*at, &g);
        ink = g.mask;
        for (int row = 0; row < g.h; row++)
            for (int column = 0; column < g.w; column++) {
                int px = x + g.left + column, py = mid + g.top + row;
                if (!g.runs) {
                    cover = (u32)(*ink++ + 8U) >> 4;
                } else {
                    if (!run) run = (u32)(*ink >> 4) + 1U, cover = (*ink++ & 15U) * 16U / 15U;
                    run--;
                }
                if (cover && px >= 0 && px < (int)RG34XX_FB_WIDTH && py >= 0 &&
                    py < (int)RG34XX_FB_HEIGHT)
                    screen[py * (int)RG34XX_FB_WIDTH + px] = quick_mix(colour, back, cover);
            }
        x += g.advance;
    }
}
#endif

/* Draws on the screen itself. whole: the box too, not only its rows. */
static __attribute__((noinline, minsize)) void quick_draw(int whole) {
#if BIRD_EDITABLE_QUICK_PANEL
    if (quick_edit_available && storage_ready && !menu_lock) { quick_edit_draw(); return; }
#endif
    struct quick_style s, buttons;
    const char *action;
    char text[12], name[16];
    volatile u8 *hold = fb;
    int height, top, left, inner, rows_y, y, x, badge_w;
#ifdef LOOK_PANEL_WHEN
    if (LOOK_PANEL_WHEN) { /* else the plain one: the look has no art now */
        quick_draw_look();
        return;
    }
#endif
    quick_style_now(&s);
    height = 16 + s.title_h + (int)quick_count * s.row_h + s.foot_h;
    top = ((int)RG34XX_FB_HEIGHT - height) / 2;
    left = ((int)RG34XX_FB_WIDTH - s.width) / 2;
    inner = s.width - 16;
    rows_y = top + 14 + s.title_h;
    quick_area = (struct quick_rect){left, top, left + s.width, top + height};
    /* Round corners leave some of the screen behind them as it was. */
    if (quick_screen) quick_copy_area((volatile u32 *)saver_display, saver_hold);
    fb = saver_display;
    if (whole) {
        quick_box(left, top, s.width, height, s.radius, s.edge_px ? s.edge : s.back, 0);
        if (s.edge_px)
            quick_box(left + s.edge_px, top + s.edge_px, s.width - 2 * s.edge_px,
                      height - 2 * s.edge_px, s.radius > s.edge_px ? s.radius - s.edge_px : 0,
                      s.back, &s.edge);
        rectangle(left + 8, top + 8, inner, s.title_h, s.title_bar);
        if (s.line != s.back) rectangle(left + 20, top + 10 + s.title_h, inner - 24, 1, s.line);
        y = top + 8 + s.title_h / 2;
        quick_text(&s, 0, left + 20, y, quick_title(), s.title, s.title_bar);
        if (battery_percent >= 0) {
            quick_percent_text(text, (u64)battery_percent, "%");
            quick_text(&s, 1, left + s.width - 20 - quick_width(&s, 1, text), y, text, s.title,
                       s.title_bar);
        }
    }
    for (u32 row = 0U; row < quick_count; row++) {
        u32 what = quick_row[row];
        int lit = row == quick_at;
        u32 back = lit ? s.lit : s.back, tone = lit ? s.lit_ink : s.text;
        int mid;
        y = rows_y + (int)row * s.row_h;
        mid = y + (s.row_h - 2) / 2;
        rectangle(left + 8, y, inner, s.row_h - 2, s.back);
        if (lit) {
            quick_box(left + 8, y, inner, s.row_h - 2, s.row_radius, s.lit, &s.back);
            if (s.lit_bar != s.lit) rectangle(left + 10, y + 5, 4, s.row_h - 12, s.lit_bar);
        }
        const char *value = text;
        quick_level_text(text, what);
        if (what == MENU_NODE_MANAGE_NETWORK_WIFI) {
            /* "WI-FI: OFF" is its name at the left and how it is at the right. */
            u32 length = 0U;
            for (value = quick_wifi_label(); *value && *value != ':'; value++)
                if (length < sizeof(name) - 1U) name[length++] = *value;
            name[length] = 0;
            while (*value == ':' || *value == ' ') value++;
        }
        quick_text(&s, 0, left + 24, mid,
                   what == MENU_NODE_MANAGE_NETWORK_WIFI ? name
                   : what == QUICK_RANDOM ? menu_word[WORD_RANDOM_GAME]
                   : what == QUICK_BRIGHTNESS ? menu_word[WORD_BRIGHTNESS]
                   : what == QUICK_MUSIC ? quick_music_word()
#ifdef LOOK_WAY_BACK
                   : what == QUICK_WAY_BACK ? menu_word[WORD_BUILT_IN_MENU]
#endif
                                              : menu_node_label(what),
                   tone, back);
        if (*value || what == QUICK_MUSIC) {
            int right = left + s.width - 34, from;
            if (!lit) tone = s.quiet;
            /* Music: the chevrons alone, for the song before and after. */
            from = right - quick_width(&s, 0, value);
            quick_text(&s, 0, from, mid, value, tone, back);
            if (value == text) draw_chevrons(from, right + 6, mid - 10, tone);
        }
    }
    /* What A and B do, small and centred at the bottom. */
    y = top + height - 2 - s.foot_h / 2;
    action = menu_word[quick_is_level(quick_row[quick_at]) ? WORD_CHANGE : WORD_OPEN];
    badge_w = s.button;
    buttons = s;
    buttons.letters = 0; /* a button is named as it is printed */
    x = left + (s.width - 2 * (badge_w + 8) - 24 - quick_width(&s, 1, action) -
                quick_width(&s, 1, menu_word[WORD_BACK])) / 2;
    rectangle(left + 8, y - badge_w / 2 - 2, inner, badge_w + 4, s.back);
    for (u32 i = 0U; i < 2U; i++) {
        const char *word = i ? menu_word[WORD_BACK] : action, *button = i ? "B" : "A";
        u32 behind = s.back;
        if (s.badge != s.back) {
            quick_box(x, y - badge_w / 2, badge_w, badge_w, s.badge_radius, s.badge, &s.back);
            behind = s.badge;
        }
        quick_text(&buttons, 1, x + (badge_w - quick_width(&buttons, 1, button)) / 2, y, button,
                   s.badge_ink, behind);
        x += badge_w + 8;
        quick_text(&s, 1, x, y, word, s.quiet, s.back);
        x += quick_width(&s, 1, word) + 24;
    }
    framebuffer_barrier();
    fb = hold;
}

#endif

/* 0: nothing to open here. A kid's menu has Search, Random game and
 * Brightness; a look for children who can't read, only a surprise. */
static __attribute__((noinline, minsize)) int quick_open(int hidden) {
#ifdef LOOK_GUEST /* an emulated screen, for tools/frontend/check.py */
    if (fb_fix.line_length == RG34XX_FB_STRIDE && fb_var.bits_per_pixel == 32U)
        framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
#endif
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        return 0;
    if (view == VIEW_ADD) close_add();
    if (view == VIEW_CHOICES) {
        choices_leave();
        show_view();
    }
    quick_count = 0U;
    quick_at = 0U;
    quick_music_read();
#if BIRD_EDITABLE_QUICK_PANEL
    quick_editing=quick_edit_unsaved=0;
    quick_edit_available=storage_ready && !menu_lock;
    const u8 *offer=quick_offer;
    u32 offer_count=sizeof(quick_offer);
    u8 chosen[QUICK_PICK_MAX+2U];
    if (quick_edit_available) {
        quick_read_picks();
        offer_count=0;
        for (u32 i=0;i<quick_pick_count;i++) chosen[offer_count++]=quick_choices[quick_pick[i]].node;
        chosen[offer_count++]=QUICK_MUSIC;
#ifdef LOOK_WAY_BACK
        chosen[offer_count++]=QUICK_WAY_BACK;
#endif
        offer=chosen;
    }
again:
    quick_count=0U;
    for (u32 i=0;i<offer_count;i++) {
        u32 what=offer[i];
#else
    for (u32 i = 0U; i < sizeof(quick_offer); i++) {
        u32 what = quick_offer[i];
#endif
#ifdef LOOK_PANEL_SURPRISE
        if (menu_lock && what != QUICK_RANDOM) continue;
#endif
#ifdef LOOK_WAY_BACK
        /* Once the card is there; not under a lock, as no setting is. */
        if (what == QUICK_WAY_BACK) {
            if (LOOK_WAY_BACK_WHEN && storage_ready && !menu_lock) quick_row[quick_count++] = (u8)what;
            continue;
        }
#endif
        if (what == QUICK_MUSIC) {
            if (quick_playing && !menu_lock) {
#if BIRD_EDITABLE_QUICK_PANEL
                /* Keep the old six-slot capacity, even if Settings was not
                 * in the saved list. A transient song never rewrites it. */
                if (offer==chosen && quick_count==QUICK_PICK_MAX) quick_count--;
#endif
                quick_row[quick_count++] = (u8)what;
            }
            continue;
        }
        if (what == QUICK_RANDOM ? !catalog.entry_count
            : what == QUICK_BRIGHTNESS ? !quick_has_light()
            /* The kid lock takes the Search row, not the panel's search. */
            : what == MENU_NODE_PLAY_SEARCH && menu_lock == MENU_LOCK_KIDS
                ? (menu_hidden & HIDDEN_BIT(what)) != 0U
                : menu_lock == MENU_LOCK_KIDS || node_is_hidden(what) ||
                  /* No setting under a lock. While something plays its row has this
                   * one's place: six rows are what every look has room for. */
                  (what == MENU_NODE_MANAGE && (menu_lock || quick_playing)))
            continue;
        quick_row[quick_count++] = (u8)what;
    }
#if BIRD_EDITABLE_QUICK_PANEL
    if (!quick_count && offer==chosen) {
        offer=quick_offer;offer_count=sizeof(quick_offer);
        goto again;
    }
    if (!quick_count && quick_edit_available) return 0;
#endif
    level_clear();
    finish_slide();
    clip_stop();
    copy_screen(saver_hold, (volatile u32 *)fb);
    saver_display = fb;
    if (hidden) {
        quick_screen = fb;
        saver_display = (volatile u8 *)quick_ready;
    }
    fb = (volatile u8 *)saver_hold;
    saver = SAVER_PANEL;
    quick_draw(1);
    quick_twice_until = boot_ms() + QUICK_TWICE_MS;
    return 1;
}

/* A level went up or down while Settings' row of it is on the page. */
static __attribute__((noinline, minsize)) void show_level_row(u32 link, u32 node) {
    char value[8];
    if (view != VIEW_MENU || menu_page != MENU_NODE_MANAGE_SCREEN) return;
    for (u32 row = 0U; row < menu_row_count; row++) {
        if (menu_row[row] != node) continue;
        quick_percent_text(value, link == LINK_VOLUME ? quick_volume : quick_light_percent(), "%");
        if (set_link_row(link, node, value))
            draw_selection_update(row, viewport_first(view, selection));
    }
}

/* The button program told a level (bird-level.h). */
static void quick_level_told(int volume, u32 percent) {
    if (volume) {
        quick_volume = (u8)percent;
        show_level_row(LINK_VOLUME, MENU_NODE_MANAGE_SCREEN_VOLUME);
    } else if (quick_light_max) {
        show_level_row(LINK_BRIGHTNESS, MENU_NODE_MANAGE_SCREEN_BRIGHTNESS);
    }
    if (saver == SAVER_PANEL && !quick_screen) quick_draw(0);
}

/* Menu was let go with nothing else pressed: the panel that waits is shown. */
static __attribute__((noinline, minsize)) void quick_present(void) {
    saver_display = quick_screen;
    quick_screen = 0;
    quick_copy_area((volatile u32 *)saver_display, quick_ready);
    framebuffer_barrier();
    discard_pages(quick_ready, sizeof(quick_ready));
}

static void menu_cancel(void) {
    menu_armed = 0;
    if (quick_screen) stop_saver();
}

/* The second tap: Recent, as from its root, with the game left last on top, so A
 * goes back to it and B to where one was. Before the card is there it opens all the
 * same and fills when the card comes, as from its root. Where Recent is not to be had, kids'
 * menus and RECENT LIST off, the second press closes the panel as ever. */
static __attribute__((noinline, minsize)) int quick_twice(void) {
    long fd;
    if (menu_lock == MENU_LOCK_KIDS || view == VIEW_RECENT || menu_down_ms > quick_twice_until)
        return 0;
    fd = fixed_open(QUICK_TWICE_FILE, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    sys_close((int)fd);
    /* Loading without the card would call the list empty for good. */
    if (storage_ready && !recent_loaded) load_recent();
    if (recent_loaded && !recent_shown()) return 0;
    stop_saver();
    open_recent();
    reset_selected_text_scroll();
    show_view();
    preserve_early_handoff_state();
    chime(CHIME_SELECT);
    return 1;
}

/* Search from wherever the panel was opened. B comes back there. */
static __attribute__((noinline, minsize)) void quick_search(void) {
    if (view == VIEW_RECENT) return_from_recent();
    if (view != VIEW_SEARCH) {
        /* In Kids, B always goes Home. The system under Search could
         * disappear and leave the full list of systems in its place. */
        search_from_panel = menu_lock != MENU_LOCK_KIDS;
        if (search_from_panel) remember_origin(&search_origin);
    }
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    view = VIEW_SEARCH;
    search_open();
    reset_selected_text_scroll();
    show_view();
    preserve_early_handoff_state();
}

/* ITEM_NONE asks for the count before the draw. */
static __attribute__((noinline, minsize)) u32 kid_game_at(u32 pick) {
    struct kid_list kids;
    const u16 *indices;
    u32 first, count, total = 0U;
    kid_begin(&kids);
    while ((count = kid_next(&kids, &indices, &first))) {
        if (pick - total < count)
            return indices ? indices[pick - total] : first + (pick - total);
        total += count;
    }
    return pick == ITEM_NONE ? total : ITEM_NONE;
}

/* Random in a kid's menu picks what that menu shows, and stays inside it: the
 * game's row in Favorites, or in its favorite system, where B leads back. */
static __attribute__((noinline, minsize)) void quick_kid_random(void) {
    u32 count = kid_game_at(ITEM_NONE), game, system, row = 0U;
    if (!count) return;
    game = kid_game_at(random_below(count));
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    view = VIEW_FAVORITES;
    favorite_exit = 0U;
    if (is_favorite(game)) {
        selection = favorite_place_count +
                    game_index_lower_bound(favorite_indices, favorite_count, game);
    } else {
        system = catalog_entry_system(game);
        while (row < favorite_place_count &&
               favorite_places[row] != (ITEM_SYSTEM | system)) row++;
        selection = row;
        open_place(ITEM_SYSTEM | system);
        selection = game - catalog_system_first(system);
    }
    reset_selected_text_scroll();
    show_view();
    preserve_early_handoff_state();
}

/* The Settings page, from wherever the panel was opened. B goes Home, as from
 * its tile. */
static __attribute__((noinline, minsize)) void quick_settings(void) {
    if (view == VIEW_RECENT) return_from_recent();
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    (void)go_to_menu_page(MENU_NODE_MANAGE, 0U);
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

static __attribute__((noinline, minsize)) void step_light(int direction) {
    u32 raw = (u32)bird_brightness_step(read_menu_dim_number(menu_dim_light_fd),
                                        quick_light_max, direction, light_step);
    (void)write_menu_dim_number(menu_dim_light_fd, raw);
}

/* Left, right or A on Settings' Brightness or Volume row. The volume's owner
 * answers with the new one. */
static __attribute__((noinline, minsize)) void change_level(u32 node, int direction) {
    if (node == MENU_NODE_MANAGE_SCREEN_VOLUME) {
        quick_volume_ask(direction < 0 ? "-" : "+");
    } else if (quick_has_light()) {
        step_light(direction);
        show_level_row(LINK_BRIGHTNESS, node);
    }
}

#if BIRD_EDITABLE_QUICK_PANEL
static int quick_keep_picks(void) {
    char text[128];
    u32 n=0;
    int same=quick_pick_count==quick_draft_count;
    for(u32 i=0;same && i<quick_pick_count;i++) same=quick_pick[i]==quick_draft[i];
    if(same) return 0;
    n=append_text(text,n,"bird-quick 1\n");
    for(u32 i=0;i<quick_draft_count;i++){
        n=append_text(text,n,quick_choices[quick_draft[i]].word);
        n=append_text(text,n,"\n");
    }
    return store_setting_bytes(QUICK_PICK_TEMP,QUICK_PICK_PATH,text,n);
}

static void quick_edit_begin(void) {
    quick_draft_count=quick_pick_count;
    for(u32 i=0;i<quick_pick_count;i++) quick_draft[i]=quick_pick[i];
    quick_edit_at=0U;quick_editing=1;quick_edit_unsaved=0;
    quick_draw(1);
}

static int quick_edit_press(u32 code) {
    if (!storage_ready || menu_lock) {
        quick_editing=0;stop_saver();return ACTION_NONE;
    }
    if(code==BTN_SOUTH || code==BTN_MODE) {
        quick_editing=0;
    } else if(code==BTN_DPAD_UP || code==BTN_DPAD_DOWN) {
        quick_edit_at=(quick_edit_at+(code==BTN_DPAD_UP?QUICK_CHOICE_COUNT:1U))%(QUICK_CHOICE_COUNT+1U);
    } else if(code==H700_BTN_TL || code==H700_BTN_TR) {
        u32 row=quick_edit_at;
        if(row<quick_draft_count && (code==H700_BTN_TL?row>0:row+1U<quick_draft_count)) {
            u32 next=code==H700_BTN_TL?row-1U:row+1U;
            u8 old=quick_draft[row];quick_draft[row]=quick_draft[next];quick_draft[next]=old;
            quick_edit_at=next;
        }
    } else if(code==BTN_NORTH) {
        quick_defaults(quick_draft,&quick_draft_count);quick_edit_at=0U;
    } else if(code==BTN_EAST) {
        if(quick_edit_at==QUICK_CHOICE_COUNT) {
            if(quick_keep_picks()) quick_edit_unsaved=1;
            else {
                quick_editing=0;stop_saver();(void)quick_open(0);return ACTION_NONE;
            }
        } else {
            u32 id=quick_edit_id(quick_edit_at);
            if(quick_edit_at<quick_draft_count) {
                if(quick_draft_count>1U) {
                    for(u32 i=quick_edit_at;i+1U<quick_draft_count;i++)quick_draft[i]=quick_draft[i+1U];
                    quick_draft_count--;
                    for(u32 i=0;i<QUICK_CHOICE_COUNT;i++)if(quick_edit_id(i)==id){quick_edit_at=i;break;}
                }
            } else if(quick_draft_count<QUICK_PICK_MAX) {
                quick_edit_at=quick_draft_count;quick_draft[quick_draft_count++]=(u8)id;
            }
        }
    }
    quick_draw(1);
    return ACTION_NONE;
}
#endif

/* A press while the panel is open. */
static __attribute__((noinline, minsize)) int quick_press(u32 code) {
#if BIRD_EDITABLE_QUICK_PANEL
    if (quick_editing) return quick_edit_press(code);
    if (quick_edit_available && (!storage_ready || menu_lock)) {
        stop_saver();return ACTION_NONE;
    }
    if (quick_edit_available && code==BTN_WEST && !quick_screen) {
        quick_edit_begin();return ACTION_NONE;
    }
#endif
    u32 what = quick_row[quick_at];
    if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
        quick_at = (quick_at + (code == BTN_DPAD_UP ? quick_count - 1U : 1U)) % quick_count;
        quick_draw(0);
        chime(CHIME_MOVE);
    } else if (what == QUICK_MUSIC &&
               (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT || code == BTN_EAST)) {
        /* The new name isn't known yet after a skip: the plain title then. */
        if (code == BTN_EAST) {
            quick_music_tell("toggle", 6U);
            quick_paused ^= 1U;
        } else {
            quick_music_tell(code == BTN_DPAD_LEFT ? "prev" : "next", 4U);
            quick_song[0] = 0;
        }
        quick_draw(1);
        chime(CHIME_VALUE);
    } else if (what == QUICK_BRIGHTNESS &&
               (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT || code == BTN_EAST)) {
        step_light(code == BTN_DPAD_LEFT ? -1 : 1);
        quick_draw(0);
        chime(CHIME_VALUE);
    } else if (code == BTN_MODE && quick_twice()) {
        return ACTION_NONE;
    } else if (code == BTN_SOUTH || code == BTN_MODE) {
        stop_saver();
        chime(CHIME_BACK);
    } else if (code == BTN_EAST) {
        stop_saver();
        chime(CHIME_SELECT);
#ifdef LOOK_PANEL_SURPRISE
        int shown_only = menu_lock != 0U;
#else
        int shown_only = menu_lock == MENU_LOCK_KIDS;
#endif
#ifdef LOOK_WAY_BACK
        /* As the theme's own row: the updater asks before it goes back. */
        if (what == QUICK_WAY_BACK) {
            if (write_app_request(LOOK_WAY_BACK) < 0 || save_ui_resume() != 0) return ACTION_NONE;
            selected_status = "OPENING";
            return ACTION_OPEN_APP;
        }
#endif
        if (what == QUICK_RANDOM && shown_only) {
            quick_kid_random();
        } else if (what == QUICK_RANDOM) {
            /* From the games or the system on the screen, else any game. */
            random_pick(view == VIEW_GAMES || view == VIEW_SYSTEMS
                            ? random_scope() ? random_scope() : RANDOM_GAMES
                            : RANDOM_GAMES);
        } else if (what == MENU_NODE_PLAY_SEARCH) {
            quick_search();
        } else if (what == MENU_NODE_MANAGE) {
            quick_settings();
#if BIRD_EDITABLE_QUICK_PANEL
        } else if (what == MENU_NODE_MANAGE_CONTROLS_PAD && quick_edit_available) {
            if (storage_ready && !menu_lock && !node_is_hidden(what)) {
                if (view==VIEW_RECENT) return_from_recent();
                (void)go_to_menu_page(menu_parent(what),what);
                reset_selected_text_scroll();show_view();preserve_early_handoff_state();
            }
#endif
        } else {
            return quick_launch(what);
        }
    }
    return ACTION_NONE;
}
