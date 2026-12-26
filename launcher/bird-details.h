/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A game's own page, opened with Select on its row (docs/MENU.md, A game's
 * page). Part of bird-launcher.c. Like the quick panel it takes the screen
 * while the list is drawn to a copy, so every look has it without knowing
 * about it. Left and right go to the games beside this one, A plays, B or
 * Select closes. Closed it costs nothing: all it reads is read when it opens. */

/* The page's colours. A look names its own with #define LOOK_PAGE in its
 * look.h: the ground, words, quiet words, the accent and words on the accent. */
#ifndef LOOK_PAGE
#define LOOK_PAGE 0x0a0e14U, 0xf4f7faU, 0x95a3b3U, 0xffd24aU, 0x240a12U
#endif

struct details_colours { u32 back, text, quiet, accent, ink; };
static const struct details_colours details_colour = {LOOK_PAGE};

#define PLAYED_TOTALS LIVE_STORAGE_ROOT "/.config/bird-apps/playtime/playtime-totals"
#define PLAYED_LOG LIVE_STORAGE_ROOT "/bird-data/Bird/state/play-log"

/* The row is a game: it can have a page. */
static int details_row(void) {
    if (menu_lock == MENU_LOCK_KIDS || view == VIEW_ADD || view == VIEW_CHOICES ||
        view == VIEW_MENU)
        return 0;
    return current_count() && item_on_row(selection) < ITEM_MEDIA;
}

#include "bird-played.h"

/* "3 H 20 MIN" */
static __attribute__((noinline, minsize)) void details_time(char *out, u64 seconds) {
    u64 minutes = seconds / 60U;
    u32 length = 0U;
    if (minutes >= 60U) {
        length = append_number(out, length, (u32)(minutes / 60U));
        length = append_text(out, length, " H ");
    }
    length = append_number(out, length, (u32)(minutes % 60U));
    (void)append_text(out, length, " MIN");
}

static __attribute__((noinline, minsize)) void details_fact(int *y, const char *name,
                                                            const char *value) {
    if (!value[0]) return;
    draw_text(384, *y, name, 2, details_colour.quiet);
    draw_text_limited(384, *y + 20, value, 2, details_colour.text, 26U);
    *y += 50;
}

static __attribute__((noinline, minsize)) void details_button(int *x, const char *button,
                                                              const char *word) {
    int wide = (int)string_length(button) * 12 + 10;
    rectangle(*x, 444, wide, 22, details_colour.accent);
    draw_text(*x + 6, 448, button, 2, details_colour.ink);
    draw_text(*x + wide + 8, 448, word, 2, details_colour.text);
    *x += wide + 8 + (int)string_length(word) * 12 + 22;
}

/* The font has capitals only. */
static __attribute__((noinline, minsize)) void details_copy(char *to, const char *from, u32 size) {
    u32 i = 0U;
    for (; i < size && from[i]; i++)
        to[i] = from[i] >= 'a' && from[i] <= 'z' ? (char)(from[i] - 32) : from[i];
    to[i] = 0;
}

/* Left and right, drawn: the font has no chevrons. */
static __attribute__((noinline, minsize)) void details_arrows(int *x, const char *word) {
    rectangle(*x, 444, 40, 22, details_colour.accent);
    for (int i = 0; i < 5; i++) {
        int in = 3 * (i < 3 ? i : 4 - i);
        rectangle(*x + 12 - in, 448 + i * 3, 3, 3, details_colour.ink);
        rectangle(*x + 26 + in, 448 + i * 3, 3, 3, details_colour.ink);
    }
    draw_text(*x + 48, 448, word, 2, details_colour.text);
    *x += 48 + (int)string_length(word) * 12 + 22;
}

/* Draws on the screen itself: the words first, so that a step to the next game
 * never waits for its picture, then the picture, then the time played. */
static __attribute__((noinline, minsize)) void details_draw(void) {
    u32 item = item_on_row(selection);
    volatile u8 *hold = fb;
    const struct art_entry *entry;
    struct art_about about;
    char text[48];
    const char *name = item_name(item);
    int y = 100, x = 24, known;

    /* The setting for pictures beside the list does not hide anything from a
     * page that was asked for. */
    entry = entry_of_game(item);
    known = entry && entry->about &&
            read_exact(art_pix_fd, &about, sizeof(about), (u64)entry->about * ART_UNIT) == 0;

    fb = saver_display;
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, details_colour.back);
    draw_text_limited(24, 16, catalog_system_name(catalog_entry_system(item)), 2,
                      details_colour.quiet, 48U);
    u32 length = append_number(text, 0U, selection + 1U);
    text[length++] = '/';
    length = append_number(text, length, current_count());
    text[length] = 0;
    draw_text(696 - (int)length * 12, 16, text, 2, details_colour.quiet);
    if (name) draw_text_limited(24, 46, name, 3, details_colour.text, 37U);
    rectangle(24, 80, 672, 3, details_colour.accent);
    if (known) {
        char year[5] = {0}, players[4] = {0}, maker[41], genre[29];
        const char *who = about.developer[0] ? about.developer : about.publisher;
        if (about.year) (void)append_number(year, 0U, about.year % 10000U);
        details_copy(maker, who, 40U);
        details_copy(genre, about.genre, 28U);
        if (about.players) (void)append_number(players, 0U, about.players % 100U);
        details_fact(&y, "YEAR", year);
        details_fact(&y, "MADE BY", maker);
        details_fact(&y, "GENRE", genre);
        details_fact(&y, "PLAYERS", players);
    }
    if (is_finished(item)) {
        draw_tick(384, 366, details_colour.accent);
        draw_text(410, 366, "FINISHED", 2, details_colour.text);
    }
    details_button(&x, "A", menu_word[WORD_PLAY]);
    details_button(&x, "B", menu_word[WORD_BACK]);
    details_arrows(&x, "OTHER GAMES");
    framebuffer_barrier();

    /* The same store the list reads. */
    read_picture(item);
    if (picture_width)
        art_draw((u32 *)(void *)fb + (100 + (288 - (int)picture_height) / 2) * (int)RG34XX_FB_WIDTH +
                     24 + (320 - (int)picture_width) / 2,
                 RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
    else {
        rectangle(64, 124, 240, 240, details_colour.quiet);
        rectangle(67, 127, 234, 234, details_colour.back);
        draw_text(124, 237, "NO PICTURE", 2, details_colour.quiet);
    }
    framebuffer_barrier();

    u64 seconds = played_seconds(catalog_entry_path(item));
    if (seconds >= 60U) {
        details_time(text, seconds);
        details_fact(&y, "PLAYED", text);
        framebuffer_barrier();
    }
    fb = hold;
}

static __attribute__((noinline, minsize)) void details_open(void) {
#ifdef LOOK_GUEST
    if (fb_fix.line_length == RG34XX_FB_STRIDE && fb_var.bits_per_pixel == 32U)
        framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
#endif
    if (!details_row() || framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
    finish_slide();
    clip_stop();
    copy_screen(saver_hold, (volatile u32 *)fb);
    saver_display = fb;
    fb = (volatile u8 *)saver_hold;
    saver = SAVER_DETAILS;
    chime(CHIME_SELECT);
    details_draw();
}

/* The game before or after that is a game, if there is one. */
static __attribute__((noinline, minsize)) void details_step(int direction) {
    u32 count = current_count(), row = selection, steps = 0U;
    while (++steps < count) {
        row = direction < 0 ? (row ? row : count) - 1U : (row + 1U) % count;
        if (item_on_row(row) >= ITEM_MEDIA) continue;
        move_selection(direction, steps); /* the list, out of sight */
        chime(CHIME_MOVE);
        details_draw();
        return;
    }
}

/* A press while the page is open. */
static __attribute__((noinline, minsize)) int details_press(u32 code) {
    menu_chord = 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_UP) {
        details_step(-1);
    } else if (code == BTN_DPAD_RIGHT || code == BTN_DPAD_DOWN) {
        details_step(1);
    } else if (code == BTN_SOUTH || code == LOOK_PAGE_BUTTON || code == BTN_MODE) {
        stop_saver();
        chime(CHIME_BACK);
    } else if (code == BTN_EAST) {
        stop_saver();
        chime(CHIME_SELECT);
        return select_current();
    }
    return ACTION_NONE;
}
