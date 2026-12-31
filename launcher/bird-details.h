/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A game's own page, opened with Select on its row (docs/MENU.md, A game's
 * page). Part of bird-launcher.c. Like the quick panel it takes the screen
 * while the list is drawn to a copy, so every look has it without knowing
 * about it. Left and right go to the games beside this one, A plays, B or
 * Select closes. Closed it costs nothing: all it reads is read when it opens.
 * With a screenshot (the scraper's choice, docs/SCRAPER.md) the box and the
 * game in play stand side by side and the facts go under them. */

/* The page's colours. A look names its own with #define LOOK_PAGE in its
 * look.h: the ground, words, quiet words, the accent and words on the accent. */
#ifndef LOOK_PAGE
#define LOOK_PAGE 0x0a0e14U, 0xf4f7faU, 0x95a3b3U, 0xffd24aU, 0x240a12U
#endif

struct details_colours { u32 back, text, quiet, accent, ink; };
static const struct details_colours details_colour = {LOOK_PAGE};

#define PLAYED_TOTALS LIVE_STORAGE_ROOT "/.config/bird-apps/playtime/playtime-totals"
#define PLAYED_LOG LIVE_STORAGE_ROOT "/bird-data/Bird/state/play-log"

/* The row is a game: it can have a page. On a menu page that is a Home tile
 * holding a game; every other row there is a node. */
static int details_row(void) {
    if (menu_lock == MENU_LOCK_KIDS || view == VIEW_ADD || view == VIEW_CHOICES)
        return 0;
    return current_count() && item_on_row(selection) < ITEM_MEDIA;
}

#include "bird-played.h"

/* The page's right edge and its column of facts: 696 and 384 on 720. */
#define DETAILS_RIGHT ((int)RG34XX_FB_WIDTH - 24)
#define DETAILS_FACT_X ((int)RG34XX_FB_WIDTH >= 720 ? 384 : 328)
#define DETAILS_FACT_CHARS ((int)RG34XX_FB_WIDTH >= 720 ? 26U : 24U)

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
    draw_text(DETAILS_FACT_X, *y, name, 2, details_colour.quiet);
    draw_text_limited(DETAILS_FACT_X, *y + 20, value, 2, details_colour.text, DETAILS_FACT_CHARS);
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

/* The game's screenshot, in a store of its own beside the boxes'
 * (SYSTEM.snap). */
static __attribute__((noinline, minsize)) int details_shot(u32 item, struct art_entry *to) {
    const char *path = catalog_entry_path(item);
    char system[sizeof(current_art->name)];
    const struct art_entry *entry;
    if (!string_starts_with(path, CATALOG_GAME_ROOT "/") || !art_system_of(path, system))
        return 0;
    u64 length = string_length(system);
    if (length + 6U > sizeof(system)) return 0;
    (void)append_text(system, (u32)length, ".snap");
    if (!open_art(system)) return 0;
    entry = art_find(current_art->table, art_hash(path));
    if (!entry || !entry->width || !entry->height || entry->width > PICTURE_MAX_WIDTH ||
        entry->height > PICTURE_MAX_HEIGHT)
        return 0;
    *to = *entry;
    return 1;
}

/* One fact after another along a line, for the page with a screenshot. */
static __attribute__((noinline, minsize)) void details_along(int *x, int y, const char *value) {
    int room = (DETAILS_RIGHT - *x) / 12;
    if (!value[0] || room < 4) return;
    u32 length = (u32)string_length(value);
    draw_text_limited(*x, y, value, 2, details_colour.text, (u32)room);
    *x += ((int)length < room ? (int)length : room) * 12 + 30;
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
    int y = 100, x = 24, known, shot, along = 24;
    struct art_entry snap;

    shot = details_shot(item, &snap);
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
    draw_text(DETAILS_RIGHT - (int)length * 12, 16, text, 2, details_colour.quiet);
    if (name) draw_text_limited(24, 46, name, 3, details_colour.text, (DETAILS_RIGHT - 24) / 18);
    rectangle(24, 80, DETAILS_RIGHT - 24, 3, details_colour.accent);
    if (known) {
        char year[5] = {0}, players[4] = {0}, maker[41], genre[29];
        const char *who = about.developer[0] ? about.developer : about.publisher;
        if (about.year) (void)append_number(year, 0U, about.year % 10000U);
        details_copy(maker, who, 40U);
        details_copy(genre, about.genre, 28U);
        if (about.players) (void)append_number(players, 0U, about.players % 100U);
        if (shot) {
            details_along(&along, 384, year);
            details_along(&along, 384, maker);
            along = 24;
            /* On a narrower page keep the whole player count beside the
             * genre, clear of the tick. Leave the usual 30 pixels between. */
            if (SCREEN_W < 720 && players[0]) {
                u32 word = (u32)string_length(menu_word[about.players == 1U ? WORD_PLAYER : WORD_PLAYERS]);
                u32 count = (u32)string_length(players) + 1U + (word > 16U ? 16U : word);
                u32 room = (DETAILS_RIGHT - 136U - 24U - 30U) / 12U;
                if (room < 28U + count && is_finished(item)) genre[room > count ? room - count : 0U] = 0;
            }
            details_along(&along, 410, genre);
            if (players[0]) {
                char line[32];
                u32 length = append_text(line, append_text(line, 0U, players), " ");
                details_copy(line + length,
                             menu_word[about.players == 1U ? WORD_PLAYER : WORD_PLAYERS], 16U);
                details_along(&along, 410, line);
            }
        } else {
            details_fact(&y, "YEAR", year);
            details_fact(&y, "MADE BY", maker);
            details_fact(&y, "GENRE", genre);
            details_fact(&y, "PLAYERS", players);
        }
    }
    if (is_finished(item)) {
        int tick = shot ? DETAILS_RIGHT - 122 : DETAILS_FACT_X, line = shot ? 410 : 366;
        draw_tick(tick, line, details_colour.accent);
        draw_text(tick + 26, line, "FINISHED", 2, details_colour.text);
    }
    details_button(&x, "A", menu_word[WORD_PLAY]);
    details_button(&x, "B", menu_word[WORD_BACK]);
    details_arrows(&x, "OTHER GAMES");
    framebuffer_barrier();

    /* The same store the list reads. Without a screenshot the box has the
     * left half to itself, above the facts' height; with one, both sit higher. */
    int middle = SCREEN_W < 720 ? SCREEN_W / 4 : (shot ? 192 : 184);
    int top = shot ? 96 : 100, tall = shot ? 272 : 288;
    read_cover(item, entry); /* the page has already read the facts */
    if (picture_width)
        art_draw((u32 *)(void *)fb + (top + (tall - (int)picture_height) / 2) * (int)RG34XX_FB_WIDTH +
                     middle - (int)picture_width / 2,
                 RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
    else {
        rectangle(middle - 120, top + 24, 240, 240, details_colour.quiet);
        rectangle(middle - 117, top + 27, 234, 234, details_colour.back);
        draw_text(middle - 60, top + 137, "NO PICTURE", 2, details_colour.quiet);
    }
    framebuffer_barrier();

    if (shot) {
        if (details_shot(item, &snap) &&
            read_exact(art_pix_fd, picture_blocks, art_bytes(snap.width, snap.height),
                       art_offset(&snap, 0)) == 0) {
            art_draw((u32 *)(void *)fb +
                         (96 + (272 - (int)snap.height) / 2) * (int)RG34XX_FB_WIDTH +
                         SCREEN_W - middle - (int)snap.width / 2,
                     RG34XX_FB_WIDTH, picture_blocks, snap.width, snap.height);
            framebuffer_barrier();
        }
        /* What the list read is gone from the buffer. */
        picture_item = PICTURE_NOT_READ;
        picture_width = picture_height = 0U;
    }

    u64 seconds = played_seconds(catalog_entry_path(item));
    if (seconds >= 60U) {
        details_time(text, seconds);
        if (shot) {
            char line[64];
            (void)append_text(line, append_text(line, 0U, "PLAYED "), text);
            /* On the second line, unless the first words and the tick fill it. */
            if (along + (int)string_length(line) * 12 <= (is_finished(item) ? DETAILS_RIGHT - 136 : DETAILS_RIGHT))
                details_along(&along, 410, line);
        } else {
            details_fact(&y, "PLAYED", text);
        }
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
    level_clear();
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
