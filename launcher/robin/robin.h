/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Robin: a menu that follows the seasons (apps/robin/README.md). One garden
 * with a robin in it goes through the year: snow and warm lights, blossom, long
 * summer evenings, falling leaves. The handheld's date decides. Start on
 * anything but a game opens the Seasons card: which season, and which half of
 * the world. A minute after the last press everything holds still and nothing
 * wakes.
 *
 * The menu itself is the launcher's: its tree, lists, buttons, saved places and
 * launches. This file only draws. The garden is drawn once for a season into a
 * picture in memory (scene.h); a press copies it, writes the letters and puts
 * the list's card on the screen; what falls or flies is drawn on the screen
 * over that frame. Part of bird-launcher.c. */

#include "../xmbird/assets.generated.h"
#include "scene.h"
#include "../kit/kept.h"

#ifndef ROBIN_REST_MS
#define ROBIN_REST_MS 60000U  /* after the last press. 0: nothing ever moves */
#endif
#define RB_FRAME_MS 100U
#define RB_ROWS 9U
#define RB_ROW_Y 98           /* the middle of the first row */
#define RB_PITCH 36
#define RB_LEFT 30
#define RB_END (RB_PANEL_X + RB_PANEL_W - 16)
#define RB_STATE "/storage/bird-data/Bird/state/robin.txt"
#define RB_STATE_TEMP "/storage/bird-data/Bird/state/robin.tmp"
#define RB_CACHE "/run/bird/robin"

#define RB_TEXT 0xf6f1eaU
#define RB_QUIET 0x9a97a6U
#define RB_INK 0x1c1620U

static u32 rb_frame[RW * RH] __attribute__((aligned(16)));
static u32 rb_line[RW * 48] __attribute__((aligned(16))); /* a text in the menu's own letters */

static struct {
    u8 choice;  /* 0: the date decides, 1 to 4: that season */
    u8 south;
    u8 last;    /* the season last shown by the date */
} rb_set = {0, 0, RB_SPRING};

static int rb_painted = -1;       /* season | lights << 2 in rb_bg */
static int rb_season, rb_holiday;
static int rb_known, rb_drawn, rb_shown; /* rb_shown: the screen holds our frame */
static u8 rb_kept, rb_unsaved;    /* the card's file (kept.h); 1: it is to be written */
static int rb_card_row;
static u64 rb_input_ms, rb_next_ms;
static u32 rb_tick;
static struct { u32 x, y, w, h; } rb_art; /* the game's picture, on the screen */

/* ---- the date, and what was chosen ---- */

/* Days since 1970 to a date (H. Hinnant's civil_from_days), by the handheld's
 * clock in UTC: at most some hours off at the turn of a season. A clock that
 * was never set says a year before this was written: then the season stays the
 * one last seen, spring at first, and there are no holidays. */
static __attribute__((noinline, minsize)) void rb_date(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    long z = (long)now.sec / 86400 + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    u32 day = (u32)(doy - (153 * mp + 2) / 5 + 1), month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    u32 year = (u32)(yoe + era * 400 + (month <= 2 ? 1 : 0));
    int season = rb_set.last;
    rb_holiday = 0;
    if (year >= 2026U) {
        season = (int)((month % 12U) / 3U); /* December to February is the first */
        if (rb_set.south) season = (season + 2) % 4;
        rb_set.last = (u8)season;
        rb_holiday = month == 12U || (month == 1U && day <= 6U);
    }
    rb_season = rb_set.choice ? (int)rb_set.choice - 1 : season;
    /* The lights belong to the season the calendar is in: a garden kept in
     * spring all year doesn't get them in December. */
    if (rb_season != season) rb_holiday = 0;
}

/* What it read is fine, damaged or could not be read (kept.h). */
static u8 rb_parse(const char *path) {
    char text[8];
    long count = read_small_file(path, text, sizeof(text));
    if (count < 3) return kept_after(count, 0);
    if (text[0] >= '0' && text[0] <= '4') rb_set.choice = (u8)(text[0] - '0');
    if (text[1] == '0' || text[1] == '1') rb_set.south = (u8)(text[1] - '0');
    if (text[2] >= '0' && text[2] <= '3') rb_set.last = (u8)(text[2] - '0');
    return kept_after(count, count == 3 && text[0] == '0' + rb_set.choice &&
                             text[1] == '0' + rb_set.south && text[2] == '0' + rb_set.last);
}

/* card: also to the card. The copy in memory is what the menu after a game
 * draws its first picture from. */
static __attribute__((noinline, minsize)) void rb_store(int card) {
    char text[3] = {(char)('0' + rb_set.choice), (char)('0' + rb_set.south),
                    (char)('0' + rb_set.last)};
    long fd = fixed_create(RB_CACHE, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) {
        (void)sys_write((int)fd, text, sizeof(text));
        sys_close((int)fd);
    }
    if (card && kept_store(RB_STATE_TEMP, RB_STATE, text, sizeof(text), &rb_kept))
        log_text("robin_save result=failed\n");
}

/* Once, when the card is there. */
static __attribute__((noinline, minsize)) void rb_read_card(void) {
    u8 last;
    rb_known = 1;
    rb_kept = rb_parse(RB_STATE);
    last = rb_set.last;
    rb_date();
    rb_store(0);
    /* Written once it has been drawn. A damaged file waits for a press. */
    rb_unsaved = rb_set.last != last && rb_kept == KEPT_FINE;
}

/* ---- letters ---- */

struct rb_font { const struct xmb_glyph *glyphs; const u8 *bits; int ascent, old_scale; };
static const struct rb_font rb_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT, 2};
static const struct rb_font rb_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int rb_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct xmb_glyph *rb_next_glyph(const struct rb_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    int i = 1;
    for (; i <= more && (s[i] & 0xc0) == 0x80; i++) code = code << 6 | (u32)(s[i] & 0x3f);
    if (i <= more) code = '?';
    *text += i;
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int rb_width(const struct rb_font *font, const char *text) {
    int width = 0;
    if (rb_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += rb_next_glyph(font, &text)->advance;
    return width;
}

/* One line in rb_frame, its middle at y, no wider than limit. Returns its end. */
static int rb_say(const struct rb_font *font, int x, int y, const char *text, u32 tone,
                  int limit) {
    int top = y - font->ascent * 55 / 100 - 2, end = x + limit, pen = x, cut;
    if (limit <= 0) return x;
    if (rb_coded(text)) {
        /* The menu's own letters draw on a screen 720 wide, so onto one set
         * aside, and from there over. */
        u32 fits = (u32)(limit / (6 * font->old_scale));
        int width = rb_width(font, text), height = 14 * font->old_scale;
        volatile u8 *display = fb;
        if (width > (int)fits * 6 * font->old_scale) width = (int)fits * 6 * font->old_scale;
        if (x + width > RW) width = RW - x;
        for (u32 i = 0U; i < RW * 48U; i++) rb_line[i] = 0U;
        fb = (volatile u8 *)rb_line;
        draw_text_limited(0, 3 * font->old_scale, text, font->old_scale, 1U, fits);
        fb = display;
        rb_to = rb_frame;
        for (int row = 0; row < height; row++)
            for (int column = 0; column < width; column++)
                if (rb_line[row * RW + column])
                    rb_dot(x + column, y - 13 * font->old_scale / 2 + row, tone, 256U);
        return x + width;
    }
    text = look_said(text);
    cut = rb_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = rb_next_glyph(font, &text);
        const u8 *mask = font->bits + g->at;
        if (pen + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int py = top + g->top + row;
            if (py < 0 || py >= RH) continue;
            for (int column = 0; column < g->width; column++) {
                int px = pen + g->left + column;
                u32 a = mask[row * g->width + column];
                if (!a || px < 0 || px >= RW) continue;
                rb_frame[py * RW + px] = rb_mix(rb_frame[py * RW + px], tone, a + (a >> 7));
            }
        }
        pen += g->advance;
    }
    if (cut) pen = rb_say(font, pen, y, "...", tone, limit);
    return pen;
}

/* Ends at end. Returns where it begins. */
static int rb_say_end(const struct rb_font *font, int end, int y, const char *text, u32 tone) {
    int x = end - rb_width(font, text);
    (void)rb_say(font, x < 0 ? 0 : x, y, text, tone, RW);
    return x;
}

/* The menu's words are capitals; here they are written as a title is. Names
 * that already have small letters are left as they are. */
static const char *rb_title_case(const char *name, char *out, u32 size) {
    u32 length = 0U;
    int first = 1;
    if (rb_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z' && !look_marked(name)) return name;
    int marked = look_marked(name);
    for (u32 at = 0U; name[at] && length + 2U < size; at++) {
        char c = name[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '-' || c == '(';
        out[length++] = c;
    }
    out[length] = 0;
    /* Roman numerals stay capitals. */
    for (u32 at = 0U; at < length;) {
        u32 end = at;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            char c = (char)(out[end] | 32);
            if (c != 'i' && c != 'v' && c != 'x') roman = 0;
            end++;
        }
        if (roman)
            for (u32 i = at; i < end; i++) out[i] = (char)(out[i] & ~32);
        at = end + 1U;
    }
    /* Three names that are written their own way. */
    static const char kept[][2][11] = {{"Portmaster", "PortMaster"}, {"Wi-fi", "Wi-Fi"}, {"Usb", "USB"}};
    for (u32 k = 0U; k < sizeof(kept) / sizeof(kept[0]); k++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[k][0][n] && out[at + n] == kept[k][0][n]) n++;
            if (!kept[k][0][n])
                for (u32 i = 0U; i < n; i++) out[at + i] = kept[k][1][i];
        }
    return out;
}

static const char *rb_name(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return look_system_name(name, out, size);
    return rb_title_case(name, out, size);
}

/* ---- the screen ---- */

static void rb_forget(void) { rb_shown = 0; }

static void rb_copy(const u32 *from, int x0, int y0, int w, int h) {
    for (int y = y0; y < y0 + h; y++) {
        volatile u32 *to = (volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE);
        const u32 *line = from + y * RW;
        int x = x0, end = x0 + w;
        for (; x < end && (x & 3); x++) to[x] = line[x];
        for (; x + 7 < end; x += 8) {
            *(volatile xrgb_quad *)(to + x) = *(const xrgb_quad *)(line + x);
            *(volatile xrgb_quad *)(to + x + 4) = *(const xrgb_quad *)(line + x + 4);
        }
        for (; x + 3 < end; x += 4) *(volatile xrgb_quad *)(to + x) = *(const xrgb_quad *)(line + x);
        for (; x < end; x++) to[x] = line[x];
    }
}

/* ---- what falls and flies ---- */

/* Up and back, -32 to 32, over 128 steps. */
static int rb_sway(u32 t) {
    int v = (int)(t & 127U);
    return v < 64 ? v - 32 : 96 - v;
}

#define RB_THINGS 64
static struct { short x, y; } rb_was[RB_THINGS];
static u32 rb_things;  /* how many are on the screen */

/* One pixel on the screen, but not over the list's card or the game's
 * picture. */
static void rb_speck(int x, int y, u32 tone, u32 share) {
    if (x >= RW || y >= RH || x < 0 || y < 0) return;
    if (x < RB_PANEL_X + RB_PANEL_W && x >= RB_PANEL_X && y >= RB_PANEL_Y &&
        y < RB_PANEL_Y + RB_PANEL_H)
        return;
    if (rb_art.w && (u32)x - rb_art.x < rb_art.w && (u32)y - rb_art.y < rb_art.h) return;
    volatile u32 *to = (volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE) + x;
    *to = share >= 256U ? tone : rb_mix(rb_frame[y * RW + x], tone, share);
}

#define RB_REACH 6  /* nothing is wider or taller than this from its middle */

static void rb_erase(void) {
    for (u32 i = 0U; i < rb_things; i++)
        for (int y = rb_was[i].y - RB_REACH; y <= rb_was[i].y + RB_REACH; y++)
            for (int x = rb_was[i].x - RB_REACH; x <= rb_was[i].x + RB_REACH; x++)
                if (x >= 0 && x < RW && y >= 0 && y < RH) rb_speck(x, y, rb_frame[y * RW + x], 256U);
    rb_things = 0U;
}

static void rb_draw_thing(u32 i, int x, int y, u32 h) {
    static const u32 petal[2] = {0xffd0e0, 0xff9fc0};
    if (rb_season == RB_WINTER) {
        int reach = i % 3U == 0U ? 4 : 1;
        for (int dy = -2; dy <= 2; dy++)
            for (int dx = -2; dx <= 2; dx++) {
                int d = dx * dx + dy * dy;
                if (d <= reach) rb_speck(x + dx, y + dy, 0xffffff, d ? 190U : 256U);
            }
    } else if (rb_season == RB_SUMMER) {
        if ((rb_tick + h) % 24U < 17U) /* a firefly blinks */
            for (int dy = -4; dy <= 4; dy++)
                for (int dx = -4; dx <= 4; dx++) {
                    int d = dx * dx + dy * dy;
                    if (d <= 16) rb_speck(x + dx, y + dy, 0xfff27a, d <= 2 ? 256U : d <= 5 ? 110U : 45U);
                }
    } else {
        u32 tone = rb_season == RB_SPRING ? petal[i & 1U] : rb_colors[RB_AUTUMN].leaf[h % 4U];
        int turn = (int)((rb_tick / 3U + h) % 4U); /* it tumbles */
        int rx = rb_season == RB_SPRING ? 3 : 5, ry = rb_season == RB_SPRING ? 2 : 3;
        for (int dy = -5; dy <= 5; dy++)
            for (int dx = -rx; dx <= rx; dx++) {
                int v = turn == 1 ? dy - dx / 2 : turn == 3 ? dy + dx / 2 : turn == 2 ? dy * 2 : dy;
                if (dx * dx * ry * ry + v * v * rx * rx <= rx * rx * ry * ry)
                    rb_speck(x + dx, y + dy, tone, 256U);
            }
    }
}

/* Where each is at this tick: worked out, nothing is kept but where it was
 * drawn. */
static void rb_place_things(void) {
    u32 count = rb_season == RB_WINTER ? 60U : rb_season == RB_SUMMER ? 16U : 26U;
    for (u32 i = 0U; i < count; i++) {
        u32 h = rb_hash(i + 77U);
        int x = 410 + (int)(h % 304U), y;
        if (rb_season == RB_SUMMER) {
            x += rb_sway(rb_tick * (1U + h % 2U) + (h >> 8)) * 3 / 4;
            y = 230 + (int)((h >> 10) % 210U) + rb_sway(rb_tick * 2U + (h >> 16)) / 2;
        } else {
            u32 speed = rb_season == RB_WINTER ? 2U + h % 3U : 2U + h % 2U;
            y = (int)(((h >> 10) + rb_tick * speed) % (u32)(RH + 12)) - 6;
            x += rb_sway(rb_tick * 2U + (h >> 4)) / (rb_season == RB_WINTER ? 4 : 1);
        }
        rb_draw_thing(i, x, y, h);
        rb_was[i].x = (short)x, rb_was[i].y = (short)y;
    }
    rb_things = count;
}

/* The robin blinks now and then. */
static void rb_blink(void) {
    int shut = rb_tick % 37U < 2U;
    for (int dy = -4; dy <= 4; dy++)
        for (int dx = -4; dx <= 4; dx++) {
            u32 tone = rb_frame[(RB_EYE_Y + dy) * RW + RB_EYE_X + dx];
            if (shut && dx * dx + dy * dy <= 18) tone = dy == 1 ? 0x2a1c16 : 0x6e5240;
            rb_speck(RB_EYE_X + dx, RB_EYE_Y + dy, tone, 256U);
        }
}

/* One frame of what moves. */
static void rb_move_things(void) {
    rb_tick++;
    rb_erase();
    rb_blink();
    rb_place_things();
    framebuffer_barrier();
}

/* ---- the list ---- */

static void rb_bar(int y) {
    rb_to = rb_frame;
    u32 tone = rb_colors[rb_season].accent;
    for (int row = -16; row < 17; row++) {
        int in = row < -10 ? -10 - row : row > 10 ? row - 10 : 0;
        in = in > 4 ? 6 : in > 2 ? 3 : in ? 1 : 0;
        rb_run(y + row, (RB_LEFT - 10 + in) * 16, (RB_END + 6 - in) * 16, tone, 256U);
    }
}

static void rb_entry(u32 index, int y) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value = 0;
    int lit = index == selection;
    int muted = view == VIEW_MENU && row_is_muted(index);
    int end = RB_END;
    u32 tone = lit ? RB_INK : muted ? RB_QUIET : RB_TEXT;
    char label[64], shown[96], told[64];
    if (!name) return;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 size = string_length(node->label);
            if (text[0] && size < string_length(text) && size < sizeof(label)) {
                for (u64 i = 0U; i < size; i++) label[i] = node->label[i];
                label[size] = 0;
                name = label;
                value = text + size;
                while (*value == ' ') value++;
            }
        }
    }
    if (lit) rb_bar(y);
    if (value) {
        int changes = lit && item >= ITEM_NODE &&
                      menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        u32 ink = lit ? RB_INK : rb_colors[rb_season].accent;
        value = rb_title_case(value, told, sizeof(told));
        if (changes) end = rb_say_end(&rb_small, end, y, ">", ink) - 5;
        end = rb_say_end(&rb_small, end, y, value, ink);
        if (changes) end = rb_say_end(&rb_small, end - 5, y, "<", ink);
        end -= 10;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item))
        end = rb_say_end(&rb_mid, end, y, "*", lit ? RB_INK : 0xff9ab4) - 8;
    (void)rb_say(&rb_mid, RB_LEFT, y, rb_name(item, name, shown, sizeof(shown)), tone,
                 end - RB_LEFT);
}

static void rb_list(int top, u32 rows) {
    u32 count = current_count(), first = viewport_first(view, selection);
    if (!count) {
        if (view != VIEW_MENU)
            (void)rb_say(&rb_mid, RB_LEFT, top, menu_word[WORD_LOADING], rb_colors[rb_season].accent,
                         RB_END - RB_LEFT);
        return;
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && i < rows && first + i < count; i++)
        rb_entry(first + i, top + (int)i * RB_PITCH);
}

/* ---- the Seasons card ---- */

static int rb_card_may_open(void) {
    u32 item;
    if (!storage_ready || menu_lock || pending_launch.kind != PENDING_LAUNCH_NONE ||
        view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state)
        return 0;
    if (!current_count()) return 1;
    item = item_on_row(selection);
    /* On a game or a system Start opens its emulator and power, as anywhere. */
    return !item_exists(item) || (item >= ITEM_MEDIA && (item < ITEM_SYSTEM || item >= ITEM_CATEGORY));
}

static const char *const rb_season_word[4] = {"Winter", "Spring", "Summer", "Autumn"};

static void rb_card_row_draw(int row, int y, const char *label, const char *value) {
    int lit = row == rb_card_row;
    (void)rb_say(&rb_small, RB_LEFT, y, label, RB_QUIET, RB_END - RB_LEFT);
    if (lit) rb_bar(y + 34);
    (void)rb_say(&rb_mid, RB_LEFT, y + 34, value, lit ? RB_INK : RB_TEXT, RB_END - RB_LEFT - 50);
    (void)rb_say_end(&rb_mid, RB_END, y + 34, "<  >", lit ? RB_INK : rb_colors[rb_season].accent);
}

static void rb_draw_card(void) {
    (void)rb_say(&rb_mid, RB_LEFT, 44, "Seasons", rb_colors[rb_season].accent, 300);
    rb_card_row_draw(0, 112, "Season", rb_set.choice ? rb_season_word[rb_set.choice - 1]
                                                      : "Follows the date");
    rb_card_row_draw(1, 204, "Where you live", rb_set.south ? "Southern half" : "Northern half");
    (void)rb_say(&rb_small, RB_LEFT, 306, rb_set.choice ? "All year, until you change it."
                                                        : "Now in the garden:", RB_QUIET,
                 RB_END - RB_LEFT);
    if (!rb_set.choice)
        (void)rb_say(&rb_mid, RB_LEFT, 336, rb_season_word[rb_season], RB_TEXT, 200);
}

/* ---- the rest of the frame ---- */

static const char *rb_title(void) {
    if (view == VIEW_SEARCH) return menu_word[WORD_SEARCH_HINT];
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    return menu_node[node].label;
}

BAR_PUT(robin_mark_put, rb_rect(x, y, x + 1, y + 1, colour, share))

static void rb_header(void) {
    char text[8], shown[64];
    int end = RB_END;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        end = rb_say_end(&rb_small, end, 44, text, charging_state == 1 ? 0x9be08c : RB_QUIET) - 12;
    }
    if (menu_marks & (MARK_SHOWN)) {
        u32 *was = rb_to;
        rb_to = rb_frame;
        end = draw_bar_smooth(robin_mark_put, end + 4, 35, RB_QUIET, BAR_REGULAR) - 8;
        rb_to = was;
    }
    const char *title = rb_title();
    if (view == VIEW_GAMES)
        title = look_system_name(title, shown, sizeof(shown));
    else if (view == VIEW_MENU ? menu_page != 0 : view != VIEW_SEARCH)
        title = rb_title_case(title, shown, sizeof(shown));
    (void)rb_say(&rb_mid, RB_LEFT, 44, title, rb_colors[rb_season].accent, end - RB_LEFT);
    rb_to = rb_frame;
    rb_rect(RB_LEFT, 67, RB_END, 68, rb_colors[rb_season].accent, 90U);
}

static void rb_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)rb_say(&rb_mid, RB_LEFT, 88, text, RB_TEXT, 280);
    if (search_length) {
        if (search_count) {
            length = append_number(text, 0U, search_count);
            text[length] = 0;
            (void)rb_say_end(&rb_small, RB_END, 88, text, RB_QUIET);
        } else {
            (void)rb_say(&rb_mid, RB_LEFT, 124, menu_word[WORD_NO_MATCH], rb_colors[rb_season].accent,
                         RB_END - RB_LEFT);
        }
    }
    for (u32 i = 0U; i < 5U && i < SEARCH_ROWS && first + i < search_count; i++)
        rb_entry(first + i, 124 + (int)i * RB_PITCH);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = RB_LEFT + (int)search_key_column(key) * 40;
        int y = 308 + (int)search_key_row(key) * 24;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = !wide ? letter
                           : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        char shown[24];
        if (wide) word = rb_title_case(word, shown, sizeof(shown));
        rb_to = rb_frame;
        if (lit) rb_rect(x - 8, y - 12, x + (wide ? 100 : 26), y + 12, rb_colors[rb_season].accent, 256U);
        (void)rb_say(&rb_small, x, y, word, lit ? RB_INK : RB_TEXT, wide ? 110 : 30);
    }
}

/* A game's or a system's emulator and power. */
static void rb_choices(void) {
    const char *note = choices_note();
    char shown[96];
    (void)rb_say(&rb_mid, RB_LEFT, 98, rb_title_case(item_name(choices.item), shown, sizeof(shown)),
                 RB_TEXT, RB_END - RB_LEFT);
    for (u32 row = 0U; row < current_count(); row++) {
        int y = 150 + (int)row * 84, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 tone = lit ? RB_INK : fixed ? RB_QUIET : RB_TEXT;
        (void)rb_say(&rb_small, RB_LEFT, y, menu_word[row ? WORD_POWER : WORD_EMULATOR], RB_QUIET,
                     RB_END - RB_LEFT);
        if (lit) rb_bar(y + 34);
        (void)rb_say(&rb_mid, RB_LEFT, y + 34, row ? choices_power_text() : choices_core_text(), tone,
                     RB_END - RB_LEFT - 50);
        if (!fixed) (void)rb_say_end(&rb_mid, RB_END, y + 34, "<  >", tone);
    }
    if (note) (void)rb_say(&rb_small, RB_LEFT, 340, note, rb_colors[rb_season].accent, RB_END - RB_LEFT);
}

/* What the buttons do, along the bottom of the card, and what is queued above. */
static void rb_key_dot(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h && row < RH; row++)
        for (int column = x; column < x + w && column < RW; column++)
            if (row >= 0 && column >= 0) rb_dot(column, row, tone, 256U);
}

static int rb_key(int x, const char *button, const char *word) {
    char shown[32];
    if (x > RB_END - 40) return x;
    int start = x;
    x = rb_say(&rb_small, x, 446, bird_key_mark(button), rb_colors[rb_season].accent, 80) + 6;
    if (!bird_key_letter(button)) { /* a shape: give it room of its own */
        bird_key_shape(button, start + 6, 454, 14, rb_colors[rb_season].accent, rb_key_dot);
        x = start + 18;
    }
    return rb_say(&rb_small, x, 446, rb_title_case(word, shown, sizeof(shown)), RB_QUIET,
                  RB_END - x) + 16;
}

static void rb_footer(void) {
    const char *action = selected_action();
    int x = RB_LEFT - 6;
    char shown[96];
    if (rb_card) {
        (void)rb_key(x, "B", "Done");
        return;
    }
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = rb_key(x, "B", menu_word[WORD_KEEP]);
        (void)rb_key(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            x = rb_key(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                         selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) x = rb_key(x, "A", action);
        if (selected_can_be_favorite())
            x = rb_key(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = rb_key(x, "X", menu_word[WORD_RANDOM]);
        if (view == VIEW_MENU && !menu_page && rb_card_may_open())
            (void)rb_key(x, "START", "Seasons");
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        int at = rb_say(&rb_small, RB_LEFT, 420,
                        menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                      : WORD_QUEUED],
                        rb_colors[rb_season].accent, 150);
        (void)rb_say(&rb_small, at + 8, 420,
                     rb_title_case(pending_launch_name(&pending_launch), shown, sizeof(shown)),
                     RB_TEXT, RB_END - at - 8);
    } else if (view != VIEW_SEARCH && view != VIEW_CHOICES && selected_note()) {
        (void)rb_say(&rb_small, RB_LEFT, 420, selected_note(), rb_colors[rb_season].accent,
                     RB_END - RB_LEFT);
    }
}

/* ---- the frame ---- */

static void rb_copy_garden(void) {
    for (u32 i = 0U; i < RW * RH / 4U; i += 2) {
        ((xrgb_quad *)rb_frame)[i] = ((const xrgb_quad *)rb_bg)[i];
        ((xrgb_quad *)rb_frame)[i + 1] = ((const xrgb_quad *)rb_bg)[i + 1];
    }
}

static void rb_repaint(void) {
    rb_paint(rb_season, rb_holiday);
    rb_painted = rb_season | rb_holiday << 2;
}

/* Draws what belongs on the screen now and writes it. */
static void rb_show(void) {
    int picture, whole;
    u32 had_w = rb_art.w, had_h = rb_art.h, had_x = rb_art.x, had_y = rb_art.y;
    /* What was chosen comes with the card: the first frame after it is there
     * already shows it. */
    if (storage_ready && !rb_known) rb_read_card();
    rb_date();
    whole = !rb_shown || (rb_season | rb_holiday << 2) != rb_painted;
    if ((rb_season | rb_holiday << 2) != rb_painted) rb_repaint();
    picture = !rb_card && view_takes_pictures() && picture_width && picture_item == selected_game() &&
              view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD;
    rb_art.w = picture ? picture_width : 0U;
    rb_art.h = picture ? picture_height : 0U;
    rb_art.x = picture ? RW - 16U - picture_width : 0U;
    rb_art.y = picture ? 24U : 0U;
    if (had_w != rb_art.w || had_h != rb_art.h || had_x != rb_art.x || had_y != rb_art.y) whole = 1;
#ifdef ROBIN_ALWAYS_WHOLE /* for the test: the same pictures, frame for frame */
    whole = 1;
#endif

    rb_copy_garden();
    if (rb_card) {
        rb_draw_card();
    } else {
        rb_header();
        if (view == VIEW_SEARCH) {
            rb_search();
        } else if (view == VIEW_CHOICES) {
            rb_choices();
        } else if (view == VIEW_ADD) {
            char shown[96];
            (void)rb_say(&rb_small, RB_LEFT, 88,
                         rb_title_case(item_name(add_item), shown, sizeof(shown)), RB_QUIET,
                         RB_END - RB_LEFT);
            rb_list(RB_ROW_Y + 26, 8U);
        } else {
            /* What is known of the game takes the last rows' place. */
            struct look_lines told;
            if (!look_lines(&told, in_small)) rb_list(RB_ROW_Y, RB_ROWS);
            else {
                rb_list(RB_ROW_Y, (RB_ROWS - 2U));
                (void)rb_say(&rb_small, RB_LEFT, 364, told.who, 0xffffffU, RB_END - RB_LEFT);
                (void)rb_say(&rb_small, RB_LEFT, 388, told.what, RB_QUIET, RB_END - RB_LEFT);
            }
        }
    }
    rb_footer();
    if (picture) { /* a card behind the picture */
        rb_to = rb_frame;
        rb_rect((int)rb_art.x - 6, 18, (int)(rb_art.x + rb_art.w) + 6, 30 + (int)rb_art.h,
                rb_colors[rb_season].panel, 224U);
    }

    if (whole) {
        rb_things = 0U;
        rb_copy(rb_frame, 0, 0, RW, RH);
    } else {
        rb_copy(rb_frame, RB_PANEL_X, RB_PANEL_Y, RB_PANEL_W, RB_PANEL_H);
    }
    if (picture)
        art_draw((u32 *)(fb + (u64)rb_art.y * RG34XX_FB_STRIDE) + rb_art.x, RG34XX_FB_WIDTH,
                 picture_blocks, rb_art.w, rb_art.h);
    if (whole && ROBIN_REST_MS != 0U) rb_place_things();
    rb_shown = 1;
    framebuffer_barrier();
}

/* A whole new frame, after anything changed. 0: not the handheld's screen, and
 * the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    if (!rb_drawn) {
        rb_drawn = 1;
        rb_input_ms = boot_ms();
        rb_next_ms = rb_input_ms + RB_FRAME_MS;
        if (!rb_known) (void)rb_parse(RB_CACHE);
    }
    rb_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the garden and the empty card. With the pad
 * already open the whole frame follows at once. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    (void)rb_parse(RB_CACHE);
    rb_date();
    rb_repaint();
    rb_copy(rb_bg, 0, 0, RW, RH);
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

static void rb_card_change(int by) {
    if (rb_card_row) rb_set.south ^= 1U;
    else rb_set.choice = (u8)((rb_set.choice + 5 + by) % 5);
    rb_date();
    rb_unsaved = 1;
    chime(CHIME_VALUE);
}

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (rb_card) {
        if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
            rb_card_row ^= 1;
            chime(CHIME_MOVE);
        } else if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
            rb_card_change(code == BTN_DPAD_LEFT ? -1 : 1);
        } else if (code == BTN_EAST) {
            rb_card_change(1);
        } else {
            rb_card = 0;
            chime(CHIME_BACK);
        }
        *redraw = 1;
        return 1;
    }
    if (code == BTN_START && rb_card_may_open()) {
        rb_card = 1;
        rb_card_row = 0;
        chime(CHIME_SELECT);
        *redraw = 1;
        return 1;
    }
    return 0; /* every other button does what it does in the plain menu */
}

static void look_input(void) {
    u64 now = boot_ms();
    if (now - rb_input_ms >= ROBIN_REST_MS) rb_next_ms = now + RB_FRAME_MS;
    rb_input_ms = now;
}

static int rb_moving(u64 now) {
    return rb_drawn && now - rb_input_ms < ROBIN_REST_MS && !menu_dim_level && !saver &&
           look_may_animate();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!rb_moving(now)) return timeout_ms;
    wait = rb_next_ms > now ? rb_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    if (rb_unsaved && storage_ready) { /* what was chosen is on the screen already */
        rb_unsaved = 0;
        rb_store(1);
    }
    if (look_hold_over(now)) rb_input_ms = now;
    if (!rb_moving(now) || now < rb_next_ms) return;
    rb_next_ms = now + RB_FRAME_MS;
    rb_move_things();
}

/* ---- the quick panel (bird-quick-style.h) ---- */

static void look_panel(struct quick_style *s) {
    const struct rb_colors *c = &rb_colors[rb_season];
    s->back = s->title_bar = s->badge = c->panel;
    s->edge_px = 0;
    s->radius = 14;
    s->row_radius = 7;
    s->row_h = 36;
    s->title = s->badge_ink = c->accent;
    s->line = quick_mix(c->accent, c->panel, 6U);
    s->text = RB_TEXT;
    s->lit = s->lit_bar = c->accent;
    s->lit_ink = RB_INK;
    s->quiet = RB_QUIET;
    s->letters = 1;
}

static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    const struct rb_font *font = small ? &rb_small : &rb_mid;
    QUICK_XMB_GLYPH(g, font->glyphs, font->bits, font->ascent, c);
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(rb_frame);
    (void)rb_say(&rb_mid, 80, 220, goodbye_title(), 0xffffffU, 280);
    goodbye_give(rb_frame);
}
#endif
