/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Albatross: a list in which the chosen row opens into a wide banner, with the
 * other rows folded thin above and below it, and in long lists the other letters
 * folded into tabs. Built only as a look (launcher/bird-look.h). Part of
 * bird-launcher.c.
 *
 * The menu is the launcher's; this file draws. A press draws its first step at
 * once with whatever pictures are already here. Box art is read afterwards, one
 * picture for each turn of the loop, so a press waits for one read at most. */

#include "assets.generated.h"

#define PT_INK 0xffffffU
#define PT_QUIET 0xb8c0c4U
#define PT_FAINT 0x6a7276U
#define PT_ACCENT 0x8fe3d0U
#define PT_ON_ACCENT 0x041512U
#define PT_PANEL 0x1b1e22U

/* Black, as the theme that gave the idea has it. */
static u32 pt_back(int y) {
    (void)y;
    return 0x000000U;
}

#include "../shearwater/paint.h"

static u32 letter_on_row(u32 row);

#define AL_HEAD 48
#define AL_TABS 22   /* the folded letters, above and below */
#define AL_TOP (AL_HEAD + AL_TABS + 2)
#define AL_SLAT 30
#define AL_BANNER 168
#define AL_ROWS 7
#define AL_BODY ((AL_ROWS - 1) * AL_SLAT + AL_BANNER)
#define AL_BOTTOM (AL_TOP + AL_BODY + 2)
#define AL_FOOT 442
#define AL_ART 152
#define AL_THUMB_W 36
#define AL_THUMB_H 26
#define AL_BIGS 4
#define AL_THUMBS 20
#define AL_LETTERS 40
#define AL_STEP_MS 16U
#ifndef AL_FOLD_MS
#define AL_FOLD_MS 130U /* 0: the banner cuts */
#endif
#define AL_REST_MS 70U /* a list being run along reads nothing */

enum { AL_UNREAD, AL_ART_HERE, AL_NO_ART };
struct al_slot {
    u32 item, used; /* item plus one: 0 is empty */
    int state;
};

static u32 al_big[AL_BIGS][AL_ART * AL_ART];
static u32 al_thumb[AL_THUMBS][AL_THUMB_W * AL_THUMB_H];
static struct al_slot al_bigs[AL_BIGS], al_thumbs[AL_THUMBS];

static struct {
    u32 code, selected, count, first;
    u32 grow;       /* how far the banner has opened, of 256 */
    u32 closing;    /* the row that folds as it does */
    int shift;      /* rows the window moved by */
    int jump;       /* more than one row on: the whole list folds */
    u64 start, next, due;
    u32 draws, pictures, about_tried;
    u64 head_key, body_key, foot_key, tabs_key;
    /* The letters of the list on the screen. */
    u32 letters_code, letters_count, letter_count;
    const char *letters_pool;
    u32 letter[AL_LETTERS], letter_row[AL_LETTERS];
} al = {.code = ITEM_NONE, .grow = 256U, .about_tried = ITEM_NONE, .letters_code = ITEM_NONE};

/* ---- the pictures ---- */

static int al_slot_of(struct al_slot *slots, int count, u32 item) {
    int oldest = 0;
    for (int i = 0; i < count; i++) {
        if (slots[i].item == item + 1U) {
            slots[i].used = al.draws;
            return i;
        }
        if (slots[i].used < slots[oldest].used) oldest = i;
    }
    slots[oldest].item = item + 1U;
    slots[oldest].used = al.draws;
    slots[oldest].state = item < ITEM_MEDIA ? AL_UNREAD : AL_NO_ART;
    return oldest;
}

static void al_read(struct al_slot *slot, u32 *pixels, int w, int h, int small) {
    u32 item = slot->item - 1U;
    pt_into(pixels, w, h);
    pt_fill(0, 0, w, h, 0x08090aU);
    slot->state = pt_picture(item, small, 0, 0, w, h) ? AL_ART_HERE : AL_NO_ART;
    pt_into_screen();
    al.pictures++;
}

static void al_blit(const u32 *from, int w, int h, int x, int y, u32 dim) {
    for (int row = 0; row < h; row++) {
        if (y + row < pt_y0 || y + row >= pt_y1) continue;
        u32 *to = pt_canvas + (y + row) * PT_W + x;
        for (int i = 0; i < w; i++)
            to[i] = dim ? pt_mix(from[row * w + i], 0U, dim) : from[row * w + i];
    }
}

/* ---- a folded row and the open one ---- */

/* far: how many rows from the chosen one, which shades the fold. */
static void al_slat(u32 row, int y, int h, int far) {
    u32 item = item_on_row(row), dim;
    const char *name = item_name(item), *value;
    int changes, end = PT_W - 32, x = 46;
    if (!name || h < 4) return;
    value = pt_value(item, &name, &changes);
    dim = (u32)(far > 4 ? 4 : far) * 20U;
    int inset = 16 + (far > 4 ? 4 : far) * 4;
    pt_round(inset, y + 1, PT_W - 2 * inset, h - 2, 6, pt_mix(PT_PANEL, 0U, dim));
    pt_fill(inset + 6, y + 4, 4, h - 8, pt_mix(pt_colour(item), 0U, dim));
    if (h < 20) return;
    int text = y + (h - 18) / 2;
    if (item < ITEM_MEDIA && h >= AL_THUMB_H) {
        for (int i = 0; i < AL_THUMBS; i++)
            if (al_thumbs[i].item == item + 1U && al_thumbs[i].state == AL_ART_HERE) {
                al_blit(al_thumb[i], AL_THUMB_W, AL_THUMB_H, inset + 18, y + (h - AL_THUMB_H) / 2, dim);
                x = inset + 18 + AL_THUMB_W + 10;
            }
    }
    if (x < inset + 24) x = inset + 24;
    u32 ink = pt_mix(view == VIEW_MENU && row_is_muted(row) ? PT_FAINT : PT_INK, 0U, dim);
    end -= inset - 16;
    if (pt_marked(row, item)) pt_round(end - 8, y + h / 2 - 4, 8, 8, 4, PT_ACCENT), end -= 18;
    if (value) {
        int wide = pt_wide(PT_ROW, value);
        if (wide > 280) wide = 280;
        (void)pt_line(PT_ROW, end - wide, text, value, wide, pt_mix(PT_QUIET, 0U, dim));
        end -= wide + 14;
    }
    (void)pt_line(PT_ROW, x, text, name, end - x, ink);
}

static void al_banner(u32 row, int y, int h) {
    u32 item = item_on_row(row), colour = pt_colour(item);
    const char *name = item_name(item), *value;
    int changes, art = AL_ART, x = 24;
    char line[96];
    if (!name || h < 8) return;
    value = pt_value(item, &name, &changes);
    u32 deep = pt_mix(colour, 0U, 130U);
    /* The console's or place's colour, fading into the black. */
    pt_round(8, y + 1, PT_W - 16, h - 2, 12, deep);
    for (int i = 0; i < 160; i += 4)
        pt_fill(PT_W - 180 + i, y + 3, 4, h - 6, pt_mix(deep, 0U, (u32)i));
    pt_fill(8, y + 1, PT_W - 16, 2, PT_ACCENT);
    pt_fill(8, y + h - 3, PT_W - 16, 2, PT_ACCENT);
    if (h - 16 < art) art = h - 16;
    if (art >= 24) {
        int top = y + (h - art) / 2, found = 0;
        /* A picture half unfolded shows its middle. */
        for (int i = 0; i < AL_BIGS; i++)
            if (al_bigs[i].item == item + 1U && al_bigs[i].state == AL_ART_HERE) {
                al_blit(al_big[i] + (AL_ART - art) / 2 * AL_ART, AL_ART, art, x, top, 0U);
                found = 1;
            }
        if (!found) {
            /* A made-up cover in its place, cut the same way. */
            static u32 cover[AL_ART * AL_ART];
            pt_into(cover, AL_ART, AL_ART);
            pt_cover(AL_ART, AL_ART, item, name);
            pt_to = pt_canvas, pt_stride = PT_W;
            pt_clip(0, AL_TOP, PT_W, AL_TOP + AL_BODY);
            al_blit(cover + (AL_ART - art) / 2 * AL_ART, AL_ART, art, x, top, 0U);
        }
        x += AL_ART + 20;
    }
    if (h < 96) return; /* the words come when there is room */
    int room = PT_W - x - 28;
    u32 lines = pt_wrapped(PT_TITLE, x, 0, name, room, 3U, 36, 0xff000000U, 0);
    int text = y + (h - (int)lines * 36 - (value || item < ITEM_MEDIA ? 36 : 0)) / 2 + 6;
    (void)pt_wrapped(PT_TITLE, x, text, name, room, 3U, 36, PT_INK, 0);
    text += (int)lines * 36 + 6;
    line[0] = 0;
    if (value) {
        if (changes) (void)pt_word(PT_ROW, x, text, "<", PT_ACCENT);
        int wide = pt_wide(PT_ROW, value);
        (void)pt_line(PT_ROW, x + (changes ? 24 : 0), text, value, room - 48, PT_ACCENT);
        if (changes) (void)pt_word(PT_ROW, x + 34 + (wide < room - 48 ? wide : room - 48), text, ">",
                                   PT_ACCENT);
    } else if (item < ITEM_MEDIA) {
        pt_facts(item, line, sizeof(line));
        (void)pt_wrapped(PT_SMALL, x, text, line, room, 2U, 22, PT_QUIET, 0);
    }
    if (pt_marked(row, item)) pt_round(PT_W - 34, y + 14, 12, 12, 6, PT_ACCENT);
}

/* ---- the fold ---- */

static u32 al_first(u32 count) {
    if (count <= AL_ROWS || selection < AL_ROWS / 2U) return 0U;
    u32 first = selection - AL_ROWS / 2U;
    return first > count - AL_ROWS ? count - AL_ROWS : first;
}

static int al_high(u32 row) {
    int more = AL_BANNER - AL_SLAT;
    if (al.jump) {
        /* Far away: every pleat is squeezed and springs open. */
        int high = row == selection ? AL_BANNER : AL_SLAT;
        return high * (int)(128U + al.grow / 2U) / 256;
    }
    if (row == selection) return AL_SLAT + more * (int)al.grow / 256;
    if (row == al.closing) return AL_SLAT + more * (int)(256U - al.grow) / 256;
    return AL_SLAT;
}

static void al_list(void) {
    u32 count = current_count(), first = al.first;
    u32 from = first ? first - 1U : 0U, to = first + AL_ROWS + 1U;
    int total = 0, y;
    if (to > count) to = count;
    for (u32 row = first; row < count && row < first + AL_ROWS; row++) total += al_high(row);
    y = AL_TOP + (AL_BODY - total) / 2;
    if (!al.jump) y += al.shift * AL_SLAT * (int)(256U - al.grow) / 256;
    if (from < first) y -= al_high(from);
    pt_clip(0, AL_TOP, PT_W, AL_TOP + AL_BODY);
    for (u32 row = from; row < to; row++) {
        int high = al_high(row);
        int far = row < selection ? (int)(selection - row) : (int)(row - selection);
        /* A row beyond the window shows only while the list slides. */
        if ((row >= first && row < first + AL_ROWS) || (al.shift && al.grow < 256U)) {
            if (row == selection) al_banner(row, y, high);
            else al_slat(row, y, high, far);
        }
        y += high;
    }
    pt_unclip();
}

/* ---- the folded letters ---- */

static int al_lettered(void) {
    return (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) && current_count() > AL_ROWS;
}

static void al_find_letters(void) {
    u32 count = current_count(), code = view_code();
    if (code == al.letters_code && count == al.letters_count && catalog.pool == al.letters_pool) return;
    al.letters_code = code, al.letters_count = count, al.letters_pool = catalog.pool;
    al.letter_count = 0U;
    u32 last = 0U;
    for (u32 row = 0U; row < count && al.letter_count < AL_LETTERS; row++) {
        u32 letter = letter_on_row(row);
        if (row && letter == last) continue;
        last = letter;
        al.letter[al.letter_count] = letter;
        al.letter_row[al.letter_count++] = row;
    }
}

/* One folded letter: a small leaning pleat. */
static void al_tab(int x, int y, u32 letter, int lit) {
    char text[2] = {letter ? (char)(letter - 32U) : '#', 0};
    u32 back = lit ? PT_ACCENT : PT_PANEL;
    for (int row = 0; row < 18; row++) pt_fill(x + (17 - row) / 4, y + row, 24, 1, back);
    pt_centred(PT_SMALL, x + 14, y + 2, text, 24, lit ? PT_ON_ACCENT : PT_QUIET);
}

/* Above: the letters already passed, ending in the one the list is in. Below:
 * the ones to come. L2 and R2 go to them. */
static void al_tabs(void) {
    u32 here = 0U;
    pt_clear(AL_HEAD, AL_TABS);
    pt_clear(AL_BOTTOM, AL_FOOT - AL_BOTTOM);
    if (!al_lettered() || pt_special()) return;
    al_find_letters();
    while (here + 1U < al.letter_count && al.letter_row[here + 1U] <= selection) here++;
    u32 before = here + 1U > 22U ? 22U : here + 1U;
    for (u32 i = 0U; i < before; i++) {
        u32 at = here + 1U - before + i;
        al_tab(16 + (int)i * 28, AL_HEAD + 2, al.letter[at], at == here);
    }
    for (u32 i = here + 1U; i < al.letter_count && i < here + 23U; i++)
        al_tab(16 + (int)(i - here - 1U) * 28, AL_BOTTOM, al.letter[i], 0);
    (void)pt_word(PT_SMALL, PT_W - 66, AL_HEAD + 4, "L2 R2", PT_FAINT);
}

/* ---- the screen ---- */

static void al_head(void) {
    struct pt_top top;
    int end = PT_W - 20;
    pt_top_now(&top);
    u64 key = pt_top_key(&top);
    if (key == al.head_key) return;
    al.head_key = key;
    pt_clear(0, AL_HEAD);
    end -= pt_wide(PT_ROW, top.charge);
    (void)pt_word(PT_ROW, end, 14, top.charge, PT_QUIET);
    if (menu_marks & (MARK_WIFI | MARK_BLUETOOTH))
        end = draw_bar_smooth(shearwater_mark_put, end - 6, 12, PT_QUIET, BAR_BOLD) - 6;
    if (top.at[0]) {
        end -= pt_wide(PT_ROW, top.at) + 22;
        (void)pt_word(PT_ROW, end, 14, top.at, PT_QUIET);
    }
    (void)pt_line(PT_TITLE, 20, top.note ? 4 : 11, top.title, end - 40, PT_INK);
    if (top.note) (void)pt_line(PT_SMALL, 20, 33, top.note, end - 40, PT_ACCENT);
    pt_copy(0, 0, PT_W, AL_HEAD);
}

static u64 al_body_key(void) {
    u32 count = current_count();
    u64 key = pt_hash(pt_hash(pt_hash(view_code(), selection), count), al.grow);
    if (pt_special()) return pt_hash(key, pt_special_key());
    key = pt_hash(pt_hash(pt_hash(key, al.pictures), pt_about_of), al.first);
    for (u32 row = al.first; row < al.first + AL_ROWS && row < count; row++) {
        u32 item = item_on_row(row);
        const char *name = item_name(item), *value;
        int changes;
        value = pt_value(item, &name, &changes);
        key = pt_hash_text(pt_hash_text(pt_hash(key, item), name), value);
        key = pt_hash(key, (u64)pt_marked(row, item) |
                               (u64)(view == VIEW_MENU && row_is_muted(row)) << 1);
    }
    return key;
}

static void al_body(void) {
    u64 key = al_body_key();
    if (key == al.body_key) return;
    al.body_key = key;
    al.draws++;
    pt_clear(AL_TOP, AL_BODY);
    if (pt_special()) {
        if (view == VIEW_CHOICES) pt_choose(AL_TOP);
        else pt_typing(AL_TOP - 8);
    } else if (!current_count()) {
        if (view != VIEW_MENU)
            pt_centred(PT_TITLE, PT_W / 2, 230, menu_word[WORD_LOADING], PT_W - 40, PT_QUIET);
    } else {
        al_list();
    }
    pt_copy(0, AL_TOP, PT_W, AL_BODY);
}

static void al_bands(void) {
    u64 key = pt_hash(pt_hash(pt_hash(view_code(), selection), current_count()), pt_special());
    key = pt_hash(key, (u64)catalog.pool) | 1U;
    if (key == al.tabs_key) return;
    al.tabs_key = key;
    al_tabs();
    pt_copy(0, AL_HEAD, PT_W, AL_TABS);
    pt_copy(0, AL_BOTTOM, PT_W, AL_FOOT - AL_BOTTOM);
}

static void al_foot(void) {
    u64 key = pt_hints(AL_FOOT + 8, 0);
    if (key == al.foot_key) return;
    al.foot_key = key;
    pt_clear(AL_FOOT, PT_H - AL_FOOT);
    (void)pt_hints(AL_FOOT + 8, 1);
    pt_copy(0, AL_FOOT, PT_W, PT_H - AL_FOOT);
}

static void al_forget(void) {
    al.head_key = al.body_key = al.foot_key = al.tabs_key = 0U;
}

static void al_compose(void) {
    al_head();
    al_bands();
    al_body();
    al_foot();
    framebuffer_barrier();
}

/* The next picture the screen lacks: the banner's first, then the thumbnails,
 * nearest the chosen row first. Returns its slot and says which kind. */
static int al_wanted(int *big) {
    if (!pt_art_allowed() || pt_special()) return -1;
    u32 count = current_count();
    if (selection >= count) return -1;
    u32 item = item_on_row(selection);
    for (int i = 0; item < ITEM_MEDIA && i < AL_BIGS; i++)
        if (al_bigs[i].item == item + 1U && al_bigs[i].state == AL_UNREAD) return *big = 1, i;
    for (int ring = 1; ring < AL_ROWS; ring++)
        for (int side = 1; side >= -1; side -= 2) {
            int row = (int)selection + side * ring;
            if (row < (int)al.first || row >= (int)(al.first + AL_ROWS) || row >= (int)count) continue;
            u32 other = item_on_row((u32)row);
            for (int i = 0; other < ITEM_MEDIA && i < AL_THUMBS; i++)
                if (al_thumbs[i].item == other + 1U && al_thumbs[i].state == AL_UNREAD)
                    return *big = 0, i;
        }
    return -1;
}

static int al_wants_about(void) {
    u32 item;
    if (!pt_art_allowed() || pt_special() || selection >= current_count()) return 0;
    item = item_on_row(selection);
    return item < ITEM_MEDIA && al.about_tried != item;
}

/* Keeps a slot for everything on screen that could have a picture. */
static void al_claim(void) {
    u32 count = current_count();
    if (pt_special()) return;
    for (u32 row = al.first; row < al.first + AL_ROWS && row < count; row++) {
        u32 item = item_on_row(row);
        if (item >= ITEM_MEDIA) continue;
        (void)al_slot_of(al_thumbs, AL_THUMBS, item);
        if (row == selection) (void)al_slot_of(al_bigs, AL_BIGS, item);
    }
}

/* The screen as it stands now. The first step of the fold is drawn here, so a
 * press shows at once. */
static void al_show(void) {
    u64 now = boot_ms();
    u32 code = view_code(), count = current_count();
    int moving = look_may_animate() && AL_FOLD_MS != 0U;
    /* The card's library has taken over: the same numbers are other games. */
    if (pt_library != catalog.pool) {
        pt_library = catalog.pool;
        for (int i = 0; i < AL_BIGS; i++) al_bigs[i].item = 0U, al_bigs[i].used = 0U;
        for (int i = 0; i < AL_THUMBS; i++) al_thumbs[i].item = 0U, al_thumbs[i].used = 0U;
        pt_about_of = al.about_tried = ITEM_NONE;
        al_forget();
    }
    if (code != al.code || selection != al.selected || count != al.count) {
        u32 first = al_first(count);
        int same = code == al.code && count == al.count;
        int by = same ? (int)selection - (int)al.selected : 0;
        al.jump = !same || by > 1 || by < -1;
        al.shift = al.jump ? 0 : (int)first - (int)al.first;
        al.closing = al.jump ? ITEM_NONE : al.selected;
        al.first = first;
        al.start = 0U;
        al.grow = 256U;
        if (moving && !pt_special() && al.code != ITEM_NONE) {
            al.start = now - AL_STEP_MS;
            al.grow = pt_eased(AL_STEP_MS, AL_FOLD_MS);
            al.next = now + AL_STEP_MS;
        }
        al.code = code, al.selected = selection, al.count = count;
        al.due = now + AL_REST_MS;
    }
    al_claim();
    al_compose();
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    al_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: an empty screen. After, the whole frame follows at once. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    al_forget();
    if (input_fd >= 0) return 1;
    pt_clear(0, PT_H);
#ifdef BIRD_GOODBYE
    pt_centred(PT_TITLE, PT_W / 2, 224, LOOK_SAYS("HOME"), PT_W, PT_INK);
#endif
    pt_copy(0, 0, PT_W, PT_H);
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms();
    int big;
    if (al.start) timeout_ms = pt_until(al.next, now, timeout_ms);
    else if (al_wanted(&big) >= 0 || al_wants_about()) timeout_ms = pt_until(al.due, now, timeout_ms);
    return look_hold_timeout(now, timeout_ms);
}

static void look_service(void) {
    u64 now = boot_ms();
    int big = 0, slot;
    if (look_hold_over(now)) al.due = now;
    if (al.start) {
        if (now < al.next) return;
        al.next = now + AL_STEP_MS;
        al.grow = pt_eased(now - al.start, AL_FOLD_MS);
        if (al.grow >= 256U) al.start = 0U;
        al_compose();
        return;
    }
    if (now < al.due) return;
    slot = al_wanted(&big);
    if (slot >= 0) {
        if (big) al_read(&al_bigs[slot], al_big[slot], AL_ART, AL_ART, 0);
        else al_read(&al_thumbs[slot], al_thumb[slot], AL_THUMB_W, AL_THUMB_H, 1);
        al_compose();
    } else if (al_wants_about()) {
        al.about_tried = item_on_row(selection);
        pt_read_about(al.about_tried);
        al_compose();
    }
}

/* For counting a whole frame's cost (tools/look/film.c). */
static void al_redraw(void) {
    al_forget();
    al_compose();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* The accordion: folded slats, and the chosen one opens into a banner wider
 * than the rest. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0x2f6f62U, 0x7a3b62U, 0x86591fU, 0x2d5a8cU, 0x4b4a86U, 0x4f6d7aU};
    int h = 108 + (v->count - 1) * 40 + 90, x0 = 150, x1 = 570, top = (PT_H - h) / 2, bottom = top + h;
    pt_into((u32 *)(void *)fb, PT_W, PT_H);
    pt_fill(x0, top, x1 - x0, h, 0x000000U);
    pt_fill(x0, top, x1 - x0, 2, PT_ACCENT);
    pt_fill(x0, bottom - 2, x1 - x0, 2, PT_ACCENT);
    (void)pt_word(PT_TITLE, x0 + 22, top + 18, v->title, PT_INK);
    if (v->battery[0])
        (void)pt_word(PT_SMALL, x1 - 22 - pt_wide(PT_SMALL, v->battery), top + 24, v->battery, PT_QUIET);
    int y = top + 58;
    for (int row = 0; row < v->count; row++) {
        int lit = row == v->at, high = lit ? 90 : 40;
        int left = lit ? x0 - 30 : x0 + 6, right = lit ? x1 + 30 : x1 - 6;
        u32 tone = lit ? 0xffffffU : PT_QUIET;
        for (int line = 0; line < high - 2; line++) {
            /* A slat is lighter at its upper fold. */
            u32 base = lit ? hue[row] : PT_PANEL;
            u32 part = line < high / 2 ? (u32)(high / 2 - line) * 56U / (u32)(high / 2) : 0U;
            pt_fill(left, y + 1 + line, right - left, 1, pt_mix(base, 0xffffffU, part));
        }
        pt_fill(left, y + 1, 6, high - 2, hue[row]);
        u32 size = lit ? PT_TITLE : PT_ROW;
        int mid = y + high / 2 - pt_cap[size] / 2, end = right - 24;
        if (row == v->light) {
            (void)pt_word(PT_ROW, end - 10, y + high / 2 - 9, ">", tone), end -= 22;
            end -= pt_wide(PT_ROW, v->value);
            (void)pt_word(PT_ROW, end, y + high / 2 - 9, v->value, tone);
            (void)pt_word(PT_ROW, end - 20, y + high / 2 - 9, "<", tone), end -= 34;
        }
        (void)pt_line(size, left + 26, mid, v->label[row], end - left - 26, tone);
        y += high;
    }
    int x = x0 + 22, foot = bottom - 34;
    x = pt_word(PT_SMALL, x, foot, "A ", PT_ACCENT);
    x = pt_word(PT_SMALL, x + 4, foot, v->open, PT_QUIET) + 26;
    x = pt_word(PT_SMALL, x, foot, "B ", PT_ACCENT);
    (void)pt_word(PT_SMALL, x + 4, foot, v->back, PT_QUIET);
    pt_into_screen();
    /* The banner reaches past the panel; a row chosen before may have too. */
    return (struct quick_rect){x0 - 30, top, x1 + 30, bottom};
}
