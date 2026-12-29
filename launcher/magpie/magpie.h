/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Magpie: a look for children of about 8 to 10 (apps/magpie/README.md). Home is
 * an island map, its places are the menu's roots, and a magpie flies to the one
 * that is chosen. A list is a page of an explorer's journal, where a game with
 * no picture gets a stamp of its own. Select looks around: there are twelve
 * small things to find, which the magpie keeps in its nest.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places, the lock and every launch. Finding a game takes the same presses as
 * in the plain menu, or fewer on Home, and nothing useful is hidden: the things
 * to find are only things to find. No streaks, no timers, nothing for playing
 * longer. This file draws, says where the D-pad goes on the map, and answers
 * Select. Part of bird-launcher.c, which includes it after
 * bird-menu-extras.h.
 *
 * The screen is composed in a buffer of its own. A change composes and copies
 * the parts that differ, and nothing moves unless a button was pressed.
 *
 * -DMAGPIE_MOTION=0            the magpie is simply there
 * -DLOOK_ANIMATE_AFTER_APPS    it does so until applications are ready
 * Both exist to be measured against the plain build. */

#include "assets.generated.h"
#include "../kit/kept.h"

#ifndef MAGPIE_MOTION
#define MAGPIE_MOTION 1
#endif

#define MP_W 720
#define MP_H 480
#define MP_FRAME_MS 16U
#define MP_FLY_MS 260U /* from place to place */
#define MP_HOP_MS 130U /* from row to row */
#define MP_BURST_MS 420U
#define MP_ROW 42
#define MP_ROWS_Y 58
#define MP_BIRD_W 64
#define MP_BIRD_H 56
#define MP_THINGS 12U
#define MP_MARKER "/run/bird/application-contract-ready"
#define MP_KEPT LIVE_STORAGE_ROOT "/bird-data/Bird/state/magpie.txt"
#define MP_KEPT_TEMP LIVE_STORAGE_ROOT "/bird-data/Bird/state/magpie.tmp"

#define MP_INK 0x1c2430U
#define MP_PAPER 0xf6e9c6U
#define MP_PAPER2 0xe9d7a8U
#define MP_SEA 0x1f5e7aU
#define MP_WAVE 0x3a8098U
#define MP_WHITE 0xfcfaf4U
#define MP_YELLOW 0xffd23fU
#define MP_RED 0xd6523cU
#define MP_TEAL 0x2aa39aU
#define MP_MUTED 0x8a8270U
#define MP_WOOD 0x96623eU

static u32 mp_back[MP_W * MP_H] __attribute__((aligned(4096)));
static struct { int x0, y0, x1, y1; } mp_clip = {0, 0, MP_W, MP_H};

/* ---- what is shown, and what moves ---- */

#define MP_REGIONS 16U
static struct {
    u32 page;                  /* which screen: a new one is drawn whole */
    u32 hash[MP_REGIONS];
    int drawn;
} mp_seen;

static struct {
    int x, y, from_x, from_y, to_x, to_y; /* the magpie's top left */
    u64 started, ends;
    int mirrored, placed;
    u64 next;
} mp_bird;

static struct {
    u32 found;     /* a bit for each thing */
    u32 loaded;
    u64 look_ms, end_ms;
    u32 nest;      /* the nest is open */
    u32 cup;       /* the one chosen in it */
    u32 banner;    /* 1 + the thing just found */
    u32 banner_page, banner_row;
    u64 burst_ends;
    u8 kept;       /* the card's file (kept.h) */
} mp_things;

static const char mp_thing_name[MP_THINGS][16] = {
    "GOLD COIN", "SILVER BELL", "RED BOOKMARK", "GLASS MARBLE", "ACORN", "OLD KEY",
    "PINK SHELL", "LUCKY DIE", "BLUE FEATHER", "SNAIL", "RUBY", "GOLDEN EGG",
};
static const char mp_riddle[MP_THINGS][48] = {
    "SOMETHING SHINES BY THE CASTLE",
    "LISTEN AT THE BANDSTAND",
    "LOOK IN THE BOOK HOUSE",
    "LOOK UP AT THE OBSERVATORY",
    "SOMETHING DROPPED BY THE CAMP FIRE",
    "THE LIGHTHOUSE KEEPER LOST IT",
    "IT WASHED UP BY THE BOAT",
    "IT ROLLED IN AMONG THE GAMES",
    "IT FLOATS AMONG SONGS, BOOKS AND FILMS",
    "IT WAITS AT THE VERY END OF A LIST",
    "LOOK WHERE YOU KEEP WHAT YOU LIKE",
    "A NEST CAN HIDE THINGS TOO",
};
/* The place each of the first seven is at. */
static const u8 mp_thing_node[7] = {MENU_NODE_PLAY, MENU_NODE_LISTEN, MENU_NODE_READ,
                                    MENU_NODE_WATCH, MENU_NODE_RECENT, MENU_NODE_MANAGE,
                                    MENU_NODE_QUIT};

/* ---- pixels ---- */

static inline u32 mp_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static inline void mp_run_fill(u32 *out, int first, int last, u32 tone) {
    if (first >= last) return;
    if (first & 1) out[first++] = tone;
    u64 pair = (u64)tone << 32 | tone;
    xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
    for (; first + 3 < last; first += 4) *(xrgb_quad *)(out + first) = quad;
    if (first + 1 < last) { *(u64 *)(out + first) = pair; first += 2; }
    if (first < last) out[first] = tone;
}

static void mp_fill(int x, int y, int width, int height, u32 tone) {
    int x1 = x + width, y1 = y + height;
    if (x < mp_clip.x0) x = mp_clip.x0;
    if (y < mp_clip.y0) y = mp_clip.y0;
    if (x1 > mp_clip.x1) x1 = mp_clip.x1;
    if (y1 > mp_clip.y1) y1 = mp_clip.y1;
    if (x >= x1) return;
    for (; y < y1; y++) {
        u32 *out = mp_back + (u32)y * MP_W;
        mp_run_fill(out, x, x1, tone);
    }
}

static void mp_dot(int x, int y, u32 tone, u32 share) {
    if (x < mp_clip.x0 || x >= mp_clip.x1 || y < mp_clip.y0 || y >= mp_clip.y1) return;
    mp_back[y * MP_W + x] = mp_mix(mp_back[y * MP_W + x], tone, share);
}

/* A box with round corners. edge 0: none. */
static void mp_box(int x, int y, int width, int height, int r, u32 tone, u32 edge) {
    for (int row = 0; row < height; row++) {
        int in = 0, d = row < r ? r - row : row >= height - r ? r - (height - 1 - row) : 0;
        if (y + row < mp_clip.y0 || y + row >= mp_clip.y1) continue;
        while (in < r && (r - in) * (r - in) + d * d > r * r + r) in++;
        if (edge && (row < 2 || row >= height - 2)) {
            mp_fill(x + in, y + row, width - 2 * in, 1, edge);
            continue;
        }
        mp_fill(x + in, y + row, width - 2 * in, 1, tone);
        if (edge) {
            int wide = d ? 3 : 2;
            mp_fill(x + in, y + row, wide, 1, edge);
            mp_fill(x + width - in - wide, y + row, wide, 1, edge);
        }
    }
}

static void mp_oval(int cx, int cy, int rx, int ry, u32 tone, u32 share) {
    int top = cy - ry > mp_clip.y0 ? cy - ry : mp_clip.y0;
    int bottom = cy + ry < mp_clip.y1 - 1 ? cy + ry : mp_clip.y1 - 1;
    int ry2 = ry * ry, rx2 = rx * rx, area = rx2 * ry2;
    u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
    int w = 0;
    for (int y = top; y <= bottom; y++) {
        int dy = y - cy, row = dy * dy * rx2;
        while (w < rx && (w + 1) * (w + 1) * ry2 + row <= area) w++;
        while (w > 0 && w * w * ry2 + row > area) w--;
        int first = cx - w > mp_clip.x0 ? cx - w : mp_clip.x0;
        int last = cx + w + 1 < mp_clip.x1 ? cx + w + 1 : mp_clip.x1;
        u32 *out = mp_back + (u32)y * MP_W;
        if (share == 256U) mp_run_fill(out, first, last, tone & 0xffffffU);
        else for (int x = first; x < last; x++) {
            u32 under = out[x];
            out[x] = (((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                     (((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
        }
    }
}

/* One of our pictures. half: at half size. twice: doubled. */
static inline __attribute__((always_inline)) void mp_sprite_mode(u32 which, int x, int y, int mirrored, int half, int twice) {
    const struct mp_sprite *s = &mp_sprite[which];
    int width = half ? s->width / 2 : twice ? s->width * 2 : s->width;
    int height = half ? s->height / 2 : twice ? s->height * 2 : s->height;
    int from = y < mp_clip.y0 ? mp_clip.y0 - y : 0;
    int to = y + height > mp_clip.y1 ? mp_clip.y1 - y : height;
    int first = x < mp_clip.x0 ? mp_clip.x0 - x : 0;
    int last = x + width > mp_clip.x1 ? mp_clip.x1 - x : width;
    for (int row = from; row < to; row++) {
        int line = half ? row * 2 : twice ? row / 2 : row;
        u32 *out = mp_back + (u32)(y + row) * MP_W;
        for (int column = first; column < last; column++) {
            int at = half ? column * 2 : twice ? column / 2 : column;
            u32 index, alpha;
            if (mirrored) at = s->width - 1 - at;
            index = s->at + (u32)line * s->width + (u32)at;
            alpha = mp_alpha[index];
            if (half) alpha = (alpha + mp_alpha[index + 1U] + mp_alpha[index + s->width] +
                               mp_alpha[index + s->width + 1U]) / 4U;
            if (!alpha) continue;
            u32 tone = mp_palette[mp_colour[index]];
            out[x + column] = alpha == 255U ? tone & 0xffffffU
                : mp_mix(out[x + column], tone, alpha + (alpha >> 7));
        }
    }
}

/* The scale and direction are constant across a sprite, not per pixel. */
static void mp_sprite_at(u32 which, int x, int y, int mirrored, int half, int twice) {
    if (half) {
        if (mirrored) mp_sprite_mode(which, x, y, 1, 1, 0);
        else mp_sprite_mode(which, x, y, 0, 1, 0);
    } else if (twice) {
        if (mirrored) mp_sprite_mode(which, x, y, 1, 0, 1);
        else mp_sprite_mode(which, x, y, 0, 0, 1);
    } else {
        if (mirrored) mp_sprite_mode(which, x, y, 1, 0, 0);
        else mp_sprite_mode(which, x, y, 0, 0, 0);
    }
}

/* The island, the part inside the clip, from its runs. */
static void mp_island(void) {
    for (int y = mp_clip.y0; y < mp_clip.y1; y++) {
        const unsigned char *run = mp_map + mp_map_row[y];
        u32 *out = mp_back + (u32)y * MP_W;
        int x = 0;
        while (x < mp_clip.x1) {
            int end = x + run[0], at = x < mp_clip.x0 ? mp_clip.x0 : x;
            u32 tone = mp_palette[run[1]];
            if (end > mp_clip.x1) end = mp_clip.x1;
            mp_run_fill(out, at, end, tone);
            x += run[0];
            run += 2;
        }
    }
}

/* ---- letters ---- */

struct mp_font {
    const struct mp_glyph *glyphs;
    const unsigned char *bits;
    int ascent, old_scale;
};

static const struct mp_font mp_big = {mp_big_glyphs, mp_big_bits, MP_BIG_ASCENT, 4};
static const struct mp_font mp_mid = {mp_mid_glyphs, mp_mid_bits, MP_MID_ASCENT, 3};
static const struct mp_font mp_small = {mp_small_glyphs, mp_small_bits, MP_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int mp_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct mp_glyph *mp_next_glyph(const struct mp_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    int took = 1;
    for (; took <= more; took++) {
        if ((s[took] & 0xc0) != 0x80) {
            code = '?', took = 1;
            break;
        }
        code = code << 6 | (u32)(s[took] & 0x3f);
    }
    *text += took;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U
                         : code >= 160U && code < 256U ? code - 160U + 95U
                         : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32)];
}

static int mp_width(const struct mp_font *font, const char *text) {
    int width = 0;
    if (mp_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += mp_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the letters at y. Cuts with two dots what would pass
 * limit. Returns where it ended. */
static int mp_text(const struct mp_font *font, int x, int y, const char *text,
                   u32 tone, int limit) {
    int middle = font->ascent * 64 / 100;
    int end = x + limit, pen = x, cut;
    if (limit <= 0) return x;
    if (mp_coded(text)) {
        volatile u8 *screen = fb;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        int top = y - 7 * font->old_scale / 2;
        if (top < 0 || top + 7 * font->old_scale >= MP_H || y + 16 < mp_clip.y0 ||
            y - 16 > mp_clip.y1)
            return x;
        fb = (volatile u8 *)mp_back;
        draw_text_limited(x, top, text, font->old_scale, tone, fits);
        fb = screen;
        return x + mp_width(font, text);
    }
    text = look_said(text);
    cut = mp_width(font, text) > limit;
    if (cut) end -= 2 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct mp_glyph *g = mp_next_glyph(font, &text);
        const unsigned char *bits = font->bits + g->at;
        if (pen + g->advance > end) break;
        int gx = pen + g->left, gy = y - middle + g->top;
        int from = gy < mp_clip.y0 ? mp_clip.y0 - gy : 0;
        int to = gy + g->height > mp_clip.y1 ? mp_clip.y1 - gy : g->height;
        int first = gx < mp_clip.x0 ? mp_clip.x0 - gx : 0;
        int last = gx + g->width > mp_clip.x1 ? mp_clip.x1 - gx : g->width;
        for (int row = from; row < to; row++) {
            u32 *out = mp_back + (u32)(gy + row) * MP_W;
            const u8 *in = bits + row * g->width;
            for (int column = first; column < last; column++) {
                u32 a = in[column];
                if (a) out[gx + column] = mp_mix(out[gx + column], tone, a + (a >> 7));
            }
        }
        pen += g->advance;
    }
    if (cut) pen = mp_text(font, pen, y, "..", tone, limit);
    return pen;
}

static void mp_centred(const struct mp_font *font, int x, int y, const char *text,
                       u32 tone, int limit) {
    int width = mp_width(font, text);
    if (width > limit) width = limit;
    (void)mp_text(font, x - width / 2, y, text, tone, width);
}

/* Up to lines of a name under each other, broken at spaces, centred on x. */
static void mp_wrapped(const struct mp_font *font, int x, int y, const char *name,
                       u32 tone, int limit, int lines, int leading) {
    char line[96];
    for (int row = 0; row < lines && *name; row++, y += leading) {
        u32 length = 0U, broke = 0U;
        while (name[length] && length + 1U < sizeof(line)) {
            line[length] = name[length];
            line[length + 1U] = 0;
            if (mp_width(font, line) > limit) break;
            if (name[length] == ' ') broke = length;
            length++;
        }
        if (name[length] && broke && row + 1 < lines) length = broke;
        else if (name[length] && row + 1 == lines) length = (u32)string_length(name);
        if (length >= sizeof(line)) length = sizeof(line) - 1U;
        for (u32 i = 0U; i < length; i++) line[i] = name[i];
        line[length] = 0;
        mp_centred(font, x, y, line, tone, limit);
        name += length;
        while (*name == ' ') name++;
    }
}

/* ---- what a row says ---- */

struct mp_row {
    const char *name, *value;
    u32 item;
    int changes, muted, mark;
    char label[64];
};

static int mp_row_of(u32 index, struct mp_row *row) {
    row->item = item_on_row(index);
    row->name = item_name(row->item);
    row->value = 0;
    row->changes = 0;
    if (!row->name) return 0;
    row->muted = view == VIEW_MENU && row_is_muted(index);
    row->mark = view == VIEW_ADD ? add_row_is_member(index)
                                 : view != VIEW_FAVORITES && is_item_favorite(row->item);
    if (row->item >= ITEM_NODE && row->item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[row->item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 size = string_length(node->label);
            if (text[0] && size < string_length(text) && size < sizeof(row->label)) {
                for (u64 i = 0U; i < size; i++) row->label[i] = node->label[i];
                row->label[size] = 0;
                row->name = row->label;
                row->value = text + size;
                while (*row->value == ':' || *row->value == ' ') row->value++;
                row->changes = node->kind == MENU_KIND_SETTING;
            }
        }
    }
    return 1;
}

/* What is queued, or what the menu has to say about the row. 0: nothing. */
static const char *mp_note(char *out, u32 size) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *first = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                          ? WORD_REPLACE : WORD_QUEUED];
        const char *second = pending_launch_name(&pending_launch);
        u32 length = 0U;
        for (; *first && length + 3U < size; first++) out[length++] = *first;
        out[length++] = ' ';
        out[length++] = ' ';
        for (; *second && length + 1U < size; second++) out[length++] = *second;
        out[length] = 0;
        return out;
    }
    return selected_note();
}

/* ---- the things to find ---- */

static int mp_has(u32 thing) { return (int)(mp_things.found >> thing & 1U); }

/* What can be found where the menu is now. MP_THINGS: nothing. */
static u32 mp_here(void) {
    u32 count = current_count();
    if (!mp_things.loaded) return MP_THINGS;
    if (view == VIEW_MENU && !menu_page) {
        u32 item = count ? item_on_row(selection) : ITEM_NONE;
        for (u32 i = 0U; i < 7U; i++)
            if (item == ITEM_NODE + mp_thing_node[i] && !mp_has(i)) return i;
        return MP_THINGS;
    }
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD) return MP_THINGS;
    if (count >= 3U && selection == count - 1U && !mp_has(9U)) return 9U;
    if (view == VIEW_GAMES && !mp_has(7U)) return 7U;
    if (view == VIEW_MEDIA_ENTRIES && !mp_has(8U)) return 8U;
    if ((view == VIEW_FAVORITES || view == VIEW_RECENT || view == VIEW_COLLECTION) && !mp_has(10U))
        return 10U;
    return MP_THINGS;
}

/* The nest's file: "magpie 1 " and three hex digits. Each player has their own. */
static void mp_load(void) {
    char text[16];
    long count = read_small_file(person_path(MP_KEPT), text, sizeof(text));
    u32 found = 0U;
    /* As mp_keep writes it: anything more or less is damage (kept.h). */
    int whole = count == 13 && string_starts_with(text, "magpie 1 ") && text[12] == '\n';
    if (count >= 12 && string_starts_with(text, "magpie 1 "))
        for (u32 i = 9U; i < 12U; i++) {
            u32 c = (u8)text[i];
            found = found << 4 | (c - '0' < 10U ? c - '0' : c - 'a' < 6U ? c - 'a' + 10U : 0U);
            whole &= c - '0' < 10U || c - 'a' < 6U;
        }
    mp_things.found |= found;
    mp_things.kept = kept_after(count, whole);
    mp_things.loaded = 1U;
}

static void mp_keep(void) {
    char text[16] = "magpie 1 000\n";
    for (u32 i = 0U; i < 3U; i++)
        text[9U + i] = "0123456789abcdef"[mp_things.found >> (8U - 4U * i) & 15U];
    log_text(kept_store(person_path(MP_KEPT_TEMP), person_path(MP_KEPT), text, 13U, &mp_things.kept)
                 ? "magpie_nest result=failed\n" : "magpie_nest result=ready\n");
}

/* ---- the map ---- */

struct mp_spot { int x, y; };

static u32 mp_places(void) {
    u32 count = current_count();
    return count > 9U ? 9U : count;
}

static u32 mp_in_a_row(u32 count) {
    static const u8 wide[10] = {1, 1, 2, 3, 2, 3, 3, 4, 4, 3};
    return wide[count];
}

/* The middle of place i of count, in reading order. A short last row is centred. */
static struct mp_spot mp_spot_of(u32 i, u32 count) {
    u32 wide = mp_in_a_row(count), rows = (count + wide - 1U) / wide, row = i / wide;
    u32 here = row + 1U < rows ? wide : count - row * wide;
    int apart = wide > 3U ? 172 : 222;
    struct mp_spot spot;
    spot.x = MP_W / 2 + ((int)(2U * (i - row * wide)) - (int)(here - 1U)) * apart / 2;
    spot.y = rows == 1U ? 230 : rows == 2U ? 150 + (int)row * 168 : 106 + (int)row * 122;
    return spot;
}

/* A dotted trail on the ground from one point to another. */
static void mp_trail(int ax, int ay, int bx, int by) {
    int dx = bx - ax, dy = by - ay;
    int steps = ((dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy)) / 16;
    for (int s = 1; s < steps; s++)
        mp_oval(ax + dx * s / steps, ay + dy * s / steps, 3, 2, 0x8a6a3cU, 230U);
}

/* The trail through the places in order. To the next row it goes between the
 * two, so that it crosses no place. */
static void mp_path(u32 count) {
    for (u32 i = 0U; i + 1U < count; i++) {
        struct mp_spot a = mp_spot_of(i, count), b = mp_spot_of(i + 1U, count);
        a.y += 18, b.y += 18;
        if (a.y == b.y) {
            mp_trail(a.x, a.y, b.x, b.y);
            continue;
        }
        int side = a.x + 92 < MP_W - 30 ? a.x + 92 : MP_W - 30;
        int between = b.y - 84, start = b.x - 92 > 30 ? b.x - 92 : 30;
        mp_trail(a.x, a.y, side, a.y);
        mp_trail(side, a.y, side, between);
        mp_trail(side, between, start, between);
        mp_trail(start, between, start, b.y);
        mp_trail(start, b.y, b.x, b.y);
    }
}

/* ---- the games on the island ---- */

/* A game's place on Home shows its cover as a print. The quarter-sized picture
 * is read when no button waits and kept at the size it is shown. */
#define MP_PRINT_W 108
#define MP_PRINT_H 80
#define MP_PRINTS 12U
static struct {
    u32 item, stamp; /* item + 1; 0: free */
    int w, h;        /* 0: it has no picture */
    u32 pixel[MP_PRINT_W * MP_PRINT_H];
} mp_print[MP_PRINTS];
static u32 mp_print_stamp, mp_print_want = ITEM_NONE;

static int mp_print_of(u32 item) {
    for (u32 i = 0U; i < MP_PRINTS; i++)
        if (mp_print[i].item == item + 1U) return (int)i;
    return -1;
}

static int mp_print_due(void) {
    return mp_print_want != ITEM_NONE && pictures_installed && !saver && !menu_dim_level &&
           view == VIEW_MENU && !menu_page;
}

static void mp_print_read(void) {
    static u32 whole[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    u32 item = mp_print_want, old = 0U, w = 0U, h = 0U;
    mp_print_want = ITEM_NONE;
    for (u32 i = 1U; i < MP_PRINTS; i++)
        if (mp_print[i].stamp < mp_print[old].stamp) old = i;
    mp_print[old].item = item + 1U;
    mp_print[old].stamp = ++mp_print_stamp;
    mp_print[old].w = mp_print[old].h = 0;
    if (!look_read_picture(item, 1, picture_blocks, &w, &h) || w < 4U || h < 4U) return;
    /* The plain menu's buffer was written over. */
    picture_item = PICTURE_NOT_READ;
    art_draw(whole, w, picture_blocks, w, h);
    int wide = MP_PRINT_W, high = (int)(h * MP_PRINT_W / w);
    if (high > MP_PRINT_H) high = MP_PRINT_H, wide = (int)(w * MP_PRINT_H / h);
    if (wide < 8 || high < 8) return;
    for (int y = 0; y < high; y++) {
        const u32 *from = whole + (u32)y * h / (u32)high * w;
        for (int x = 0; x < wide; x++) mp_print[old].pixel[y * MP_PRINT_W + x] = from[(u32)x * w / (u32)wide];
    }
    mp_print[old].w = wide, mp_print[old].h = high;
}

static u32 mp_hash(u32 h, const char *text);

/* What a home tile that is a game shows, its foot above the name: the cover on
 * white, a small stamp with its first letter if it has none, a blank print
 * while it is read. */
static void mp_game_place(u32 item, const char *name, int cx, int foot, int lit) {
    int at = mp_print_of(item);
    if (at < 0 && mp_print_want == ITEM_NONE) mp_print_want = item;
    if (at >= 0) mp_print[at].stamp = ++mp_print_stamp;
    int w = at >= 0 && mp_print[at].w ? mp_print[at].w : 64;
    int h = at >= 0 && mp_print[at].w ? mp_print[at].h : 72;
    int x = cx - w / 2, y = foot - h - 4;
    mp_fill(x - 4, y - 4, w + 8, h + 8, lit ? MP_YELLOW : MP_WHITE);
    mp_fill(x - 4, y + h + 4, w + 8, 2, MP_INK);
    if (at >= 0 && mp_print[at].w) {
        for (int row = 0; row < h; row++) {
            int sy = y + row;
            if (sy < mp_clip.y0 || sy >= mp_clip.y1) continue;
            for (int column = 0; column < w; column++)
                if (x + column >= mp_clip.x0 && x + column < mp_clip.x1)
                    mp_back[(u32)sy * MP_W + x + column] = mp_print[at].pixel[row * MP_PRINT_W + column];
        }
        return;
    }
    if (at < 0 && pictures_installed) {
        mp_fill(x, y, w, h, MP_PAPER2);
        return;
    }
    static const u32 tone[8] = {0xd6523cU, 0x2aa39aU, 0x426ebeU, 0x7c5aaaU,
                                0x5c924cU, 0xc4822eU, 0xc0508aU, 0x34506cU};
    char first[8];
    u32 length = 1U;
    mp_fill(x, y, w, h, tone[mp_hash(2166136261U, name) % 8U]);
    first[0] = name[0];
    while (length < 4U && (name[length] & 0xc0) == 0x80) first[length] = name[length], length++;
    first[length] = 0;
    mp_centred(&mp_big, cx, y + h / 2, first, MP_WHITE, w);
}

static void mp_place(u32 i, u32 count) {
    struct mp_spot at = mp_spot_of(i, count);
    struct mp_row row;
    int lit = i == selection, width, most = mp_in_a_row(count) > 3U ? 164 : 200;
    if (at.x + 84 < mp_clip.x0 || at.x - 84 >= mp_clip.x1 || at.y + 70 < mp_clip.y0 ||
        at.y - 70 >= mp_clip.y1 || !mp_row_of(i, &row))
        return;
    if (lit) {
        mp_oval(at.x, at.y + 18, 62, 16, MP_YELLOW, 235U);
        mp_oval(at.x, at.y + 18, 52, 11, 0xfff0a0U, 256U);
    }
    u32 node = row.item - ITEM_NODE;
    if (row.item < ITEM_MEDIA)
        mp_game_place(row.item, row.name, at.x, at.y + 26, lit);
    else
        mp_sprite_at(MP_PLACE + (node >= MENU_NODE_PLAY && node <= MENU_NODE_QUIT
                                     ? node - MENU_NODE_PLAY : 9U),
                     at.x - 56, at.y - 62, 0, 0, 0);
    u32 tone = row.muted && !lit ? MP_MUTED : MP_INK;
    width = mp_width(&mp_mid, row.name) + 28;
    if (width < 84) width = 84;
    if (width <= most) {
        mp_box(at.x - width / 2, at.y + 29, width, 30, 9, lit ? MP_YELLOW : MP_PAPER, MP_INK);
        mp_centred(&mp_mid, at.x, at.y + 44, row.name, tone, width - 14);
    } else { /* a long name takes two smaller lines */
        mp_box(at.x - most / 2, at.y + 27, most, 40, 9, lit ? MP_YELLOW : MP_PAPER, MP_INK);
        if (mp_width(&mp_small, row.name) <= most - 12)
            mp_centred(&mp_small, at.x, at.y + 47, row.name, tone, most - 12);
        else
            mp_wrapped(&mp_small, at.x, at.y + 38, row.name, tone, most - 12, 2, 18);
    }
    for (u32 t = 0U; t < 7U; t++)
        if (mp_things.loaded && row.item == ITEM_NODE + mp_thing_node[t] && !mp_has(t))
            mp_sprite_at(MP_SPARKLE, at.x + 34, at.y - 56, 0, 0, 0);
}

/* ---- what stands round every screen ---- */

BAR_PUT(magpie_mark_put, mp_dot(x, y, colour, share))

static void mp_battery(void) {
    char text[8];
    u32 length;
    int shown = battery_percent >= 0 && battery_percent <= 100 && bar_battery();
    if (menu_marks & (MARK_SHOWN)) {
        int wide = bar_marks_wide();
        int end = shown ? 606 : 712;
        mp_box(end - wide - 12, 8, wide + 12, 28, 12, MP_INK, 0U);
        (void)draw_bar_smooth(magpie_mark_put, end - 6, 13, MP_WHITE, BAR_BOLD);
    }
    if (!shown) return;
    u32 tone = charging_state == 1 ? 0x7fe0a0U : battery_percent <= 15 ? 0xff8a70U : MP_WHITE;
    mp_box(612, 8, 100, 28, 12, MP_INK, 0U);
    mp_box(622, 15, 30, 14, 3, tone, 0U);
    mp_fill(624, 17, 26, 10, MP_INK);
    mp_fill(652, 19, 3, 6, tone);
    mp_fill(625, 18, (battery_percent * 24 + 99) / 100, 8, tone);
    length = append_number(text, 0U, (u32)battery_percent);
    text[length++] = '%';
    text[length] = 0;
    (void)mp_text(&mp_small, 662, 22, text, tone, 48);
}

static void mp_key_dot(int x, int y, int w, int h, u32 tone) { mp_box(x, y, w, h, 0, tone, 0U); }
/* A button and what it does, in a pill. Returns where the next one starts. */
static int mp_hint(int x, const char *button, const char *word) {
    int key = mp_width(&mp_small, button) + 14;
    if (key < 24) key = 24;
    int width = mp_width(&mp_small, word);
    if (x + key + width > MP_W - 8) return x;
    /* Select is no face button: a paler, flatter key, as on the handheld. */
    int face = button[0] && !button[1];
    mp_box(x, face ? 449 : 451, key, face ? 24 : 20, face ? 11 : 9, bird_key_fill(button, face ? MP_YELLOW : 0xc9d4dcU), 0U);
    mp_centred(&mp_small, x + key / 2, 461, bird_key_mark(button), bird_key_ink(button, MP_INK), key);
    bird_key_over(button, x + key / 2, 461, 22, bird_key_ink(button, MP_INK), mp_key_dot);
    (void)mp_text(&mp_small, x + key + 7, 461, word, MP_WHITE, width);
    return x + key + width + 22;
}

static void mp_footer(void) {
    char note[128];
    const char *said = mp_note(note, sizeof(note)), *action = selected_action();
    int x = 12;
    mp_fill(0, 444, MP_W, 36, MP_INK);
    if (mp_things.nest) {
        x = mp_hint(x, "B", menu_word[WORD_BACK]);
        return;
    }
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = mp_hint(x, "B", menu_word[WORD_KEEP]);
        x = mp_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            x = mp_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                          selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) x = mp_hint(x, "A", action);
        if (selected_can_be_favorite())
            x = mp_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = mp_hint(x, "X", menu_word[WORD_RANDOM]);
    }
    if (said) {
        int width = mp_width(&mp_small, said);
        if (width > MP_W - x - 12) width = MP_W - x - 12;
        (void)mp_text(&mp_small, MP_W - 10 - width, 461, said, MP_YELLOW, width);
    } else if (mp_things.loaded && view != VIEW_SEARCH && view != VIEW_CHOICES &&
               view != VIEW_ADD) {
        const char *word = mp_here() < MP_THINGS ? "LOOK" : "NEST";
        int width = mp_width(&mp_small, "SELECT") + mp_width(&mp_small, word) + 21;
        if (MP_W - 10 - width > x) (void)mp_hint(MP_W - 10 - width, "SELECT", word);
    }
}

/* "You found a ...", until the next move. */
static void mp_banner(void) {
    if (!mp_things.banner) return;
    u32 thing = mp_things.banner - 1U;
    mp_box(140, 386, 440, 54, 16, MP_PAPER, MP_INK);
    mp_sprite_at(MP_THING + thing, 154, 391, 0, 0, 0);
    (void)mp_text(&mp_small, 210, 402, "YOU FOUND", MP_RED, 200);
    (void)mp_text(&mp_mid, 210, 423, mp_thing_name[thing], MP_INK, 350);
}

/* ---- the screens ---- */

static void mp_home(void) {
    u32 count = mp_places();
    mp_island();
    mp_path(count);
    for (u32 i = 0U; i < count; i++) mp_place(i, count);
}

static void mp_sea(void) {
    mp_fill(0, 0, MP_W, MP_H, MP_SEA);
    for (int row = 0; row < 8; row++)
        for (int column = 0; column < 7; column++) {
            int x = column * 112 + (row & 1) * 56 + 8, y = row * 64 + 30;
            for (int i = 0; i < 24; i++) {
                int d = i % 12 - 6;
                mp_fill(x + i, y + d * d / 9, 1, 2, MP_WAVE);
            }
        }
}

/* The root a page is under: its place stands at the top of the journal. */
static u32 mp_root(void) {
    u32 node = view_node();
    while (node > MENU_NODE_QUIT && menu_parent(node)) node = menu_parent(node);
    return node >= MENU_NODE_PLAY && node <= MENU_NODE_QUIT ? node - MENU_NODE_PLAY : 9U;
}

static void mp_head(const char *name) {
    char way[64], pages[16];
    u32 count = current_count(), length;
    mp_sprite_at(MP_PLACE + mp_root(), 14, 4, 0, 1, 0);
    way[0] = 0;
    if (view == VIEW_ADD) {
        const char *added = item_name(add_item);
        if (added) (void)append_text(way, 0U, added);
    } else if (view != VIEW_CHOICES) {
        length = current_breadcrumb(way, sizeof(way));
        u32 deeper = 0U;
        for (u32 i = 0U; i < length; i++) deeper |= way[i] == '/';
        if (!deeper) way[0] = 0;
    }
    /* A long title has the bar to itself. */
    int end = mp_text(&mp_big, 80, 28, name, MP_WHITE, way[0] ? 340 : 460);
    if (way[0]) (void)mp_text(&mp_small, end + 16, 31, way, 0xa8d4dcU, 500 - end);
    if (view != VIEW_SEARCH && view != VIEW_CHOICES && count > MENU_PAGE_ROWS) {
        length = append_number(pages, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
        pages[length++] = '/';
        length = append_number(pages, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
        pages[length] = 0;
        (void)mp_text(&mp_small, 552, 22, pages, MP_WHITE, 56);
    }
    mp_battery();
}

/* One row of the journal, its middle at y. */
static void mp_entry(u32 index, int y, int x, int width) {
    struct mp_row row;
    int lit = index == selection, end = x + width - 12;
    if (y + 20 < mp_clip.y0 || y - 20 >= mp_clip.y1 || !mp_row_of(index, &row)) return;
    if (lit) mp_box(x + 52, y - 20, width - 54, 40, 12, MP_YELLOW, MP_INK);
    else mp_fill(x + 62, y + 20, width - 76, 1, MP_PAPER2);
    u32 ink = row.muted && !lit ? MP_MUTED : MP_INK;
    if (row.value) {
        if (row.changes) {
            (void)mp_text(&mp_mid, end - 12, y, ">", MP_RED, 16);
            end -= 20;
        }
        int size = mp_width(&mp_mid, row.value);
        if (size > width / 2 - 40) size = width / 2 - 40;
        (void)mp_text(&mp_mid, end - size, y, row.value, lit ? MP_INK : MP_WOOD, size);
        end -= size + 8;
        if (row.changes) {
            (void)mp_text(&mp_mid, end - 12, y, "<", MP_RED, 16);
            end -= 20;
        }
    }
    if (row.mark) {
        mp_sprite_at(MP_SPARKLE, end - 20, y - 11, 0, 0, 0);
        end -= 28;
    }
    (void)mp_text(&mp_mid, x + 66, y, row.name, ink, end - x - 66);
}

static u32 mp_hash(u32 h, const char *text) {
    if (text)
        while (*text) h = (h ^ (u8)*text++) * 16777619U;
    return (h ^ 0xffU) * 16777619U;
}

static u32 mp_hash_word(u32 h, u32 word) {
    for (u32 i = 0U; i < 4U; i++, word >>= 8) h = (h ^ (word & 255U)) * 16777619U;
    return h;
}

static int mp_picture_ready(void) {
    return view_takes_pictures() && view != VIEW_ADD && picture_width &&
           picture_item == selected_game();
}

/* A stamp for what has no picture: its colour and emblem come from its name, so
 * a game always has the same one. */
static void mp_stamp(const char *name, int x, int y) {
    static const u32 tone[8] = {0xd6523cU, 0x2aa39aU, 0x426ebeU, 0x7c5aaaU,
                                0x5c924cU, 0xc4822eU, 0xc0508aU, 0x34506cU};
    u32 h = mp_hash(2166136261U, name), colour = tone[h % 8U], mark = (h >> 8) % MP_MARKS;
    char first[8];
    u32 length = 1U;
    mp_fill(x, y, 196, 208, MP_WHITE);
    for (int i = 6; i < 196; i += 16) {
        mp_oval(x + i + 2, y, 5, 5, MP_PAPER, 256U);
        mp_oval(x + i + 2, y + 208, 5, 5, MP_PAPER, 256U);
    }
    for (int i = 8; i < 208; i += 16) {
        mp_oval(x, y + i, 5, 5, MP_PAPER, 256U);
        mp_oval(x + 196, y + i, 5, 5, MP_PAPER, 256U);
    }
    mp_fill(x + 14, y + 14, 168, 180, colour);
    int sx = x + 42, sy = y + 30;
    const u8 *mask = mp_marks + mark * MP_MARK_SIZE * MP_MARK_SIZE;
    int top = sy < mp_clip.y0 ? mp_clip.y0 : sy, bottom = sy + 2 * MP_MARK_SIZE < mp_clip.y1 ? sy + 2 * MP_MARK_SIZE : mp_clip.y1;
    int start = sx < mp_clip.x0 ? mp_clip.x0 : sx, last = sx + 2 * MP_MARK_SIZE < mp_clip.x1 ? sx + 2 * MP_MARK_SIZE : mp_clip.x1;
    for (int row = top; row < bottom; row++) {
        const u8 *in = mask + (u32)((row - sy) / 2) * MP_MARK_SIZE;
        u32 *out = mp_back + (u32)row * MP_W;
        for (int at = start; at < last;) {
            int stop = at + (2 - ((at - sx) & 1));
            if (stop > last) stop = last;
            u32 a = in[(at - sx) / 2];
            if (a) {
                u32 share = (a + (a >> 7)) * 232U >> 8;
                for (; at < stop; at++) out[at] = mp_mix(out[at], MP_WHITE, share);
            } else at = stop;
        }
    }
    first[0] = name[0];
    while (length < 4U && (name[length] & 0xc0) == 0x80) first[length] = name[length], length++;
    first[length] = 0;
    mp_box(x + 74, y + 146, 48, 40, 12, MP_WHITE, MP_INK);
    mp_centred(&mp_big, x + 98, y + 166, first, MP_INK, 40);
}

/* What is known of the game, at the foot of the right side. */
static void mp_told(const struct look_lines *told) {
    mp_centred(&mp_mid, 562, 396, told->who, MP_INK, 272);
    mp_centred(&mp_mid, 562, 418, told->what, MP_MUTED, 272);
}

/* The right side: the picture, a stamp, or the place itself. */
static void mp_side(void) {
    struct look_lines told;
    int known = view != VIEW_ADD && look_lines(&told, in_small);
    struct mp_row row;
    mp_box(414, 54, 296, 384, 18, MP_PAPER, MP_INK);
    if (!current_count() || !mp_row_of(selection, &row)) {
        mp_sprite_at(MP_PLACE + mp_root(), 450, 130, 0, 0, 1);
        return;
    }
    if (mp_picture_ready()) {
        int w = (int)picture_width, h = (int)picture_height;
        int x = 562 - w / 2, y = 58 + ((known ? 296 : 312) - h) / 2;
        if (y < 62) y = 62;
        mp_fill(x - 5, y - 5, w + 10, h + 10, MP_WHITE);
        if (x >= mp_clip.x0 && x + w <= mp_clip.x1 && y >= mp_clip.y0 && y + h <= mp_clip.y1)
            art_draw(mp_back + (u32)y * MP_W + (u32)x, MP_W, picture_blocks, picture_width,
                     picture_height);
        mp_fill(540, y - 11, 44, 12, 0xd8c690U);
        int most = known ? 392 : 436;
        if (y + h + 24 < most - 8)
            mp_wrapped(&mp_mid, 562, y + h + 24, row.name, MP_INK, 270,
                       y + h + 50 < most ? 2 : 1, 24);
        if (known) mp_told(&told);
        return;
    }
    if (row.item >= ITEM_NODE && row.item < ITEM_SYSTEM) {
        mp_sprite_at(MP_PLACE + mp_root(), 450, 92, 0, 0, 1);
        mp_wrapped(&mp_big, 562, 308, row.name, MP_INK, 270, 2, 32);
        if (row.value) mp_wrapped(&mp_mid, 562, 384, row.value, MP_WOOD, 270, 2, 24);
        return;
    }
    mp_stamp(row.name, 464, 70);
    mp_wrapped(&mp_mid, 562, 318, row.name, MP_INK, 272, known ? 3 : 4, 26);
    if (known) mp_told(&told);
}

static void mp_journal(void) {
    u32 count = current_count(), first = viewport_first(view, selection);
    const char *name = view == VIEW_ADD ? menu_word[WORD_ADD_TO]
                       : view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    mp_sea();
    mp_head(name ? name : "");
    mp_box(10, 54, 396, 384, 18, MP_PAPER, MP_INK);
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        mp_entry(first + i, MP_ROWS_Y + 20 + (int)i * MP_ROW, 12, 392);
    if (!count && view != VIEW_MENU)
        (void)mp_text(&mp_mid, 74, MP_ROWS_Y + 20, menu_word[WORD_LOADING], MP_MUTED, 300);
    mp_side();
}

static void mp_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    mp_sea();
    mp_head(menu_node[view_node()].label);
    mp_box(10, 54, 700, 384, 18, MP_PAPER, MP_INK);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)mp_text(&mp_big, 40, 80, text, MP_INK, 460);
    if (search_length && search_count) {
        length = append_number(text, 0U, search_count);
        text[length] = 0;
        (void)mp_text(&mp_mid, 640, 80, text, MP_MUTED, 60);
    } else {
        (void)mp_text(&mp_mid, 40, 124,
                      menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT], MP_WOOD, 600);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        mp_entry(first + i, 120 + (int)i * 36, 12, 696);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 24 + (int)search_key_column(key) * 70;
        int y = 266 + (int)search_key_row(key) * 34;
        int across = wide ? 130 : 56;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        mp_box(x, y, across, 31, 9, lit ? MP_YELLOW : MP_WHITE, lit ? MP_INK : 0U);
        mp_centred(&mp_mid, x + across / 2, y + 15,
                   !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                   MP_INK, across - 8);
    }
}

static void mp_choice(void) {
    const char *note = choices_note(), *name = item_name(choices.item);
    mp_sea();
    mp_head(name ? name : "");
    mp_box(10, 54, 700, 384, 18, MP_PAPER, MP_INK);
    for (u32 index = 0U; index < current_count(); index++) {
        int top = 90 + (int)index * 120, lit = index == selection;
        int fixed = !index && !choices.emulators;
        (void)mp_text(&mp_mid, 60, top, menu_word[index ? WORD_POWER : WORD_EMULATOR], MP_WOOD,
                      500);
        mp_box(40, top + 26, 640, 56, 16, lit ? MP_YELLOW : MP_WHITE, MP_INK);
        mp_centred(&mp_big, 360, top + 54, index ? choices_power_text() : choices_core_text(),
                   fixed ? MP_MUTED : MP_INK, 500);
        if (!fixed) {
            (void)mp_text(&mp_big, 60, top + 53, "<", MP_RED, 30);
            (void)mp_text(&mp_big, 640, top + 53, ">", MP_RED, 30);
        }
    }
    if (note) mp_wrapped(&mp_mid, 360, 350, note, MP_WOOD, 640, 2, 28);
}

static struct mp_spot mp_cup_spot(u32 cup) {
    struct mp_spot spot = {120 + (int)(cup % 4U) * 160, 112 + (int)(cup / 4U) * 90};
    return spot;
}

static void mp_nest(void) {
    char text[32];
    u32 found = 0U, length;
    for (u32 i = 0U; i < MP_THINGS; i++) found += (u32)mp_has(i);
    mp_sea();
    (void)mp_text(&mp_big, 24, 28, "THE NEST", MP_WHITE, 320);
    length = append_number(text, 0U, found);
    length = append_text(text, length, " OF 12 FOUND");
    text[length] = 0;
    (void)mp_text(&mp_small, 200, 31, text, 0xa8d4dcU, 300);
    mp_battery();
    mp_box(10, 54, 700, 384, 18, MP_PAPER, MP_INK);
    for (u32 i = 0U; i < MP_THINGS; i++) {
        struct mp_spot at = mp_cup_spot(i);
        int lit = i == mp_things.cup;
        if (lit) mp_oval(at.x, at.y + 6, 54, 38, MP_YELLOW, 256U);
        mp_oval(at.x, at.y + 16, 40, 20, MP_WOOD, 256U);
        mp_oval(at.x, at.y + 13, 32, 13, 0x6e4628U, 256U);
        for (int twig = -34; twig <= 30; twig += 13)
            mp_fill(at.x + twig, at.y + 24 + (twig / 13 & 1) * 4, 12, 2, 0xc69a6aU);
        if (mp_has(i)) mp_sprite_at(MP_THING + i, at.x - 22, at.y - 24, 0, 0, 0);
        else mp_centred(&mp_big, at.x, at.y + 6, "?", MP_PAPER, 30);
    }
    mp_box(30, 374, 660, 52, 14, MP_WHITE, MP_INK);
    mp_centred(&mp_mid, 360, 400,
               mp_has(mp_things.cup) ? mp_thing_name[mp_things.cup] : mp_riddle[mp_things.cup],
               MP_INK, 640);
}

/* ---- the magpie ---- */

/* Where it stands on this screen. 0: it is not on it. */
static int mp_perch(int *x, int *y) {
    if (mp_things.nest) {
        struct mp_spot at = mp_cup_spot(mp_things.cup);
        *x = at.x - 92, *y = at.y - 24;
        return 1;
    }
    if (view == VIEW_CHOICES) {
        *x = 6, *y = 102 + (int)selection * 120;
        return 1;
    }
    if (view == VIEW_SEARCH) {
        if (selection == SEARCH_KEYS) return 0;
        *x = 4, *y = 120 + (int)(selection % SEARCH_ROWS) * 36 - 34;
        return 1;
    }
    if (!current_count()) return 0;
    if (view == VIEW_MENU && !menu_page) {
        struct mp_spot at = mp_spot_of(selection < 9U ? selection : 8U, mp_places());
        *x = at.x - 82, *y = at.y - 30;
        return 1;
    }
    *x = 10;
    *y = MP_ROWS_Y + (int)(selection - viewport_first(view, selection)) * MP_ROW - 14;
    return 1;
}

static void mp_magpie(void) {
    int x, y;
    if (!mp_perch(&x, &y)) return;
    u32 pose = 0U;
    if (mp_bird.ends) pose = 1U + (u32)((mp_bird.next / 64U) & 1U);
    mp_sprite_at(MP_BIRD + pose, mp_bird.x, mp_bird.y, mp_bird.mirrored, 0, 0);
}

static void mp_burst(u64 now) {
    if (!mp_things.burst_ends) return;
    static const signed char way[8][2] = {{0, -8}, {6, -6}, {8, 0}, {6, 6},
                                          {0, 8}, {-6, 6}, {-8, 0}, {-6, -6}};
    u64 left = mp_things.burst_ends > now ? mp_things.burst_ends - now : 0U;
    int far = 3 + (int)((MP_BURST_MS - (left > MP_BURST_MS ? MP_BURST_MS : left)) / 60U);
    for (u32 i = 0U; i < 8U; i++)
        mp_sprite_at(MP_SPARKLE, mp_bird.x + 21 + way[i][0] * far, mp_bird.y + 17 + way[i][1] * far,
                     0, 0, 0);
}

/* ---- composing and showing ---- */

static void mp_render(void) {
    if (mp_things.nest) mp_nest();
    else if (view == VIEW_SEARCH) mp_search();
    else if (view == VIEW_CHOICES) mp_choice();
    else if (view == VIEW_MENU && !menu_page) mp_home();
    else mp_journal();
    if (view == VIEW_MENU && !menu_page && !mp_things.nest) mp_battery();
    mp_magpie();
    mp_burst(mp_bird.next);
    mp_banner();
    mp_footer();
}

static struct mp_box_out { short x0, y0, x1, y1; } mp_dirty[MP_REGIONS + 4U];
static u32 mp_dirty_count;

/* Composes one box anew. mp_flush puts it on the screen. */
static void mp_show(int x0, int y0, int x1, int y1) {
#ifdef MAGPIE_WHOLE /* the test's: its film must be the same, pixel for pixel */
    x0 = 0, y0 = 0, x1 = MP_W, y1 = MP_H;
#endif
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > MP_W) x1 = MP_W;
    if (y1 > MP_H) y1 = MP_H;
    x0 &= ~3; /* sixteen bytes a store */
    x1 = (x1 + 3) & ~3;
    if (x0 >= x1 || y0 >= y1 || mp_dirty_count >= MP_REGIONS + 4U) return;
    mp_clip.x0 = x0, mp_clip.y0 = y0, mp_clip.x1 = x1, mp_clip.y1 = y1;
    mp_render();
    mp_dirty[mp_dirty_count++] = (struct mp_box_out){(short)x0, (short)y0, (short)x1, (short)y1};
}

/* Everything composed reaches the screen after one wait for its blank, so a
 * press never waits more than one frame however many boxes changed. */
static void mp_flush(void) {
    u32 wait = 0U;
    if (!mp_dirty_count) return;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
    for (u32 i = 0U; i < mp_dirty_count; i++) {
        struct mp_box_out box = mp_dirty[i];
        for (int y = box.y0; y < box.y1; y++) {
            const xrgb_quad *from = (const xrgb_quad *)(mp_back + (u32)y * MP_W + box.x0);
            volatile xrgb_quad *to =
                (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)box.x0 * 4U);
            for (int n = (box.x1 - box.x0) / 4; n > 0; n--) *to++ = *from++;
        }
        BIRD_PROFILE_RECTANGLE(box.x0, box.y0, box.x1 - box.x0, box.y1 - box.y0);
    }
    mp_dirty_count = 0U;
    framebuffer_barrier();
}

/* The box the magpie and its sparkles take. */
static void mp_show_bird(int x, int y) {
    int wide = mp_things.burst_ends ? 90 : 0;
    mp_show(x - wide, y - wide, x + MP_BIRD_W + wide, y + MP_BIRD_H + wide);
}

static void mp_whole(void) {
    mp_seen.drawn = 0;
    mp_show(0, 0, MP_W, MP_H);
    mp_flush();
}

/* The parts of a screen that change by themselves, each with a number that is
 * different when it looks different. */
struct mp_region { short x0, y0, x1, y1; u32 hash; };

static u32 mp_row_hash(u32 index) {
    struct mp_row row;
    u32 h = 2166136261U;
    if (index >= current_count() || !mp_row_of(index, &row)) return h;
    h = mp_hash(mp_hash(h, row.name), row.value);
    return mp_hash_word(h, row.item * 8U + (u32)row.muted * 4U + (u32)row.mark * 2U +
                               (u32)(index == selection));
}

static u32 mp_regions(struct mp_region *part) {
    char note[128], way[64];
    u32 n = 0U, h;
    const char *said = mp_note(note, sizeof(note)), *action = selected_action();
    h = mp_hash(mp_hash(2166136261U, said), action);
    h = mp_hash_word(h, (u32)selected_can_be_favorite() + 2U * (u32)(random_scope() != RANDOM_NONE) +
                            4U * mp_here() + 64U * (u32)pending_replacement + 256U * button_layout);
    part[n++] = (struct mp_region){0, 444, MP_W, MP_H, h};
    h = mp_hash_word(2166136261U, (u32)battery_percent * 4U + (u32)(charging_state == 1) + (menu_marks << 16));
    if (view == VIEW_MENU && !menu_page) {
        u32 count = mp_places();
        part[n++] = (struct mp_region){540, 4, MP_W, 40, h};
        for (u32 i = 0U; i < count; i++) {
            struct mp_spot at = mp_spot_of(i, count);
            u32 sparkle = 0U;
            for (u32 t = 0U; t < 7U; t++)
                sparkle |= (u32)(item_on_row(i) == ITEM_NODE + mp_thing_node[t] && !mp_has(t));
            u32 item = item_on_row(i);
            int print = item < ITEM_MEDIA ? mp_print_of(item) : -1;
            part[n++] = (struct mp_region){(short)(at.x - 100), (short)(at.y - 64),
                                           (short)(at.x + 100), (short)(at.y + 68),
                                           mp_hash_word(mp_row_hash(i),
                                                        sparkle * mp_things.loaded +
                                                            2U * (u32)(print + 1))};
        }
        return n;
    }
    way[0] = 0;
    if (current_count() > MENU_PAGE_ROWS)
        (void)append_number(way, 0U, viewport_first(view, selection)), way[0] ^= 1;
    part[n++] = (struct mp_region){0, 0, MP_W, 52, mp_hash_word(h, viewport_first(view, selection))};
    u32 first = viewport_first(view, selection);
    for (u32 i = 0U; i < MENU_PAGE_ROWS; i++) {
        int y = MP_ROWS_Y + 20 + (int)i * MP_ROW;
        part[n++] = (struct mp_region){12, (short)(y - 21), 404, (short)(y + 21),
                                       mp_row_hash(first + i)};
    }
    h = mp_row_hash(selection);
    h = mp_hash_word(h, mp_picture_ready() ? picture_item * 3U + picture_width : 0U);
    h = mp_hash_word(h, picture_has_about ? picture_item + 1U : 0U);
    part[n++] = (struct mp_region){414, 54, 710, 438, h};
    return n;
}

/* Which screen: another one is composed whole. */
static u32 mp_screen(void) {
    u32 h = mp_hash_word(2166136261U, (u32)view | (u32)menu_page << 8 |
                                          mp_things.nest << 24 | mp_things.banner << 25);
    h = mp_hash_word(h, view == VIEW_GAMES ? active_system
                        : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section);
    if (view == VIEW_MENU && !menu_page) h = mp_hash_word(h, mp_places());
    if (view == VIEW_ADD) h = mp_hash_word(h, add_item);
    return h;
}

static void mp_bird_step(u64 now) {
    u64 all = mp_bird.ends - mp_bird.started;
    u64 gone = now - mp_bird.started;
    if (now >= mp_bird.ends || saver || menu_dim_level) {
        mp_bird.x = mp_bird.to_x, mp_bird.y = mp_bird.to_y;
        mp_bird.ends = 0U;
        mp_bird.mirrored = 0;
        return;
    }
    int t = (int)(gone * 256U / all);
    int ease = t * (512 - t) / 256;
    int high = all > MP_HOP_MS ? 46 : 16;
    mp_bird.x = mp_bird.from_x + (mp_bird.to_x - mp_bird.from_x) * ease / 256;
    mp_bird.y = mp_bird.from_y + (mp_bird.to_y - mp_bird.from_y) * ease / 256 -
                high * 4 * t * (256 - t) / 65536;
}

/* Sends the magpie to where it now stands: by the air, or at once. */
static void mp_follow(int same_screen, u64 now) {
    int x, y;
    if (!mp_perch(&x, &y)) {
        mp_bird.ends = 0U;
        mp_bird.placed = 0;
        return;
    }
    if (mp_bird.placed && x == mp_bird.to_x && y == mp_bird.to_y && same_screen) return;
    int fly = MAGPIE_MOTION && same_screen && mp_bird.placed && look_may_animate() && !saver &&
              !menu_dim_level;
    mp_bird.from_x = mp_bird.x, mp_bird.from_y = mp_bird.y;
    mp_bird.to_x = x, mp_bird.to_y = y;
    mp_bird.placed = 1;
    mp_bird.ends = 0U;
    mp_bird.mirrored = 0;
    if (!fly) {
        mp_bird.x = x, mp_bird.y = y;
        return;
    }
    mp_bird.started = now - MP_FRAME_MS; /* the press shows the first step */
    mp_bird.ends = mp_bird.started +
                   (view == VIEW_MENU && !menu_page && !mp_things.nest ? MP_FLY_MS : MP_HOP_MS);
    mp_bird.mirrored = x < mp_bird.from_x - 8;
    mp_bird.next = now;
    mp_bird_step(now);
}

/* Draws what differs from the screen. */
static void mp_update(void) {
    struct mp_region part[MP_REGIONS];
    u64 now = boot_ms();
    u32 screen, n = 0U;
    int old_x = mp_bird.x, old_y = mp_bird.y, placed = mp_bird.placed, same;
    if (mp_things.banner && (mp_things.banner_row != selection ||
                             mp_things.banner_page != ((u32)view | (u32)menu_page << 8)))
        mp_things.banner = 0U, mp_things.burst_ends = 0U;
    screen = mp_screen();
    same = mp_seen.drawn && screen == mp_seen.page;
    mp_follow(mp_seen.drawn && (same || mp_seen.page == screen), now);
    if (!(mp_things.nest || view == VIEW_SEARCH || view == VIEW_CHOICES)) n = mp_regions(part);
    if (!same || !n) {
        mp_show(0, 0, MP_W, MP_H);
    } else {
        for (u32 i = 0U; i < n; i++)
            if (part[i].hash != mp_seen.hash[i])
                mp_show(part[i].x0, part[i].y0, part[i].x1, part[i].y1);
        if (placed) mp_show_bird(old_x, old_y);
        if (mp_bird.placed) mp_show_bird(mp_bird.x, mp_bird.y);
    }
    mp_flush();
    for (u32 i = 0U; i < n; i++) mp_seen.hash[i] = part[i].hash;
    mp_seen.page = screen;
    mp_seen.drawn = 1;
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    mp_update();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the island. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    mp_clip.x0 = 0, mp_clip.y0 = 0, mp_clip.x1 = MP_W, mp_clip.y1 = MP_H;
    mp_island();
    for (u32 i = 0U; i < MP_W * MP_H; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(mp_back + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* On the map Up and Down go to the place above or below. Left and Right go on
 * along the path, as they do in the plain menu. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = mp_places(), wide, rows, row, best = 0U;
    int off = 1 << 30;
    if (mp_things.nest) {
        *steps = 0U;
        return 1;
    }
    if (view != VIEW_MENU || menu_page || (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) ||
        count < 4U || count != current_count())
        return 0;
    wide = mp_in_a_row(count);
    rows = (count + wide - 1U) / wide;
    row = (selection / wide + (code == BTN_DPAD_UP ? rows - 1U : 1U)) % rows;
    for (u32 i = row * wide; i < count && i < (row + 1U) * wide; i++) {
        int d = mp_spot_of(i, count).x - mp_spot_of(selection, count).x;
        if (d < 0) d = -d;
        if (d < off) off = d, best = i;
    }
    *direction = 1;
    *steps = (best + count - selection) % count;
    return 1;
}

static void mp_find(u32 thing) {
    u64 now = boot_ms();
    mp_things.found |= 1U << thing;
    mp_things.banner = thing + 1U;
    mp_things.banner_row = selection;
    mp_things.banner_page = (u32)view | (u32)menu_page << 8;
    mp_things.burst_ends = MAGPIE_MOTION && look_may_animate() ? now + MP_BURST_MS : 0U;
    mp_bird.next = now;
    chime('2');
    mp_update();
    mp_keep(); /* after it has been seen */
}

/* Menu closes this first, so the panel is not drawn before it is let go. */
#define LOOK_MENU_FIRST mp_things.nest
static int look_press(u32 code, int *redraw) {
    u64 held[12] = {0};
    *redraw = 0;
    if (mp_things.nest) {
        u32 cup = mp_things.cup;
        if (code == BTN_MODE || code == BTN_START) {
            mp_things.nest = 0U;
            mp_update();
            return 0;
        }
        if (code == BTN_DPAD_LEFT) cup = (cup + MP_THINGS - 1U) % MP_THINGS;
        else if (code == BTN_DPAD_RIGHT) cup = (cup + 1U) % MP_THINGS;
        else if (code == BTN_DPAD_UP) cup = (cup + MP_THINGS - 4U) % MP_THINGS;
        else if (code == BTN_DPAD_DOWN) cup = (cup + 4U) % MP_THINGS;
        if (cup != mp_things.cup) {
            mp_things.cup = cup;
            mp_things.banner = 0U;
            chime(CHIME_MOVE);
            mp_update();
        } else if (code == BTN_SELECT && cup == 11U && !mp_has(11U)) {
            mp_find(11U);
        } else if (code == BTN_EAST || code == BTN_SOUTH || code == BTN_SELECT) {
            mp_things.nest = 0U;
            mp_things.banner = 0U;
            chime(CHIME_BACK);
            mp_update();
        }
        return 1;
    }
    if (code != BTN_SELECT || !mp_things.loaded || view == VIEW_ADD) return 0;
    /* L1 L2 R1 R2 and Select is the menu's lock: leave it to the menu. */
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
        (held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64)))
        return 0;
    u32 here = mp_here();
    if (here < MP_THINGS) {
        mp_find(here);
        return 1;
    }
    mp_things.nest = 1U;
    mp_things.banner = 0U;
    chime(CHIME_SELECT);
    mp_update();
    return 1;
}

static void look_input(void) {}

static int mp_owed(void) { return storage_ready && !mp_things.loaded && mp_seen.drawn; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (mp_bird.ends || mp_things.burst_ends) {
        wait = mp_bird.next + MP_FRAME_MS > now ? mp_bird.next + MP_FRAME_MS - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    if (mp_owed()) {
        wait = mp_things.look_ms > now ? mp_things.look_ms - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    if (mp_print_due() && mp_seen.drawn) return 0U;
    return timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if ((mp_bird.ends || mp_things.burst_ends) && now >= mp_bird.next + MP_FRAME_MS) {
        int x = mp_bird.x, y = mp_bird.y;
        mp_bird.next = now;
        if (mp_bird.ends) mp_bird_step(now);
        /* Once more with the box still wide, to take the sparkles away. */
        int done = mp_things.burst_ends && (now >= mp_things.burst_ends || saver || menu_dim_level);
        if (done) mp_bird.next = mp_things.burst_ends + MP_BURST_MS;
        mp_show_bird(x, y);
        if (x != mp_bird.x || y != mp_bird.y) mp_show_bird(mp_bird.x, mp_bird.y);
        if (done) {
            mp_things.burst_ends = 0U;
            mp_bird.next = now;
            mp_show(mp_bird.x - 90, mp_bird.y - 90, mp_bird.x + MP_BIRD_W + 90,
                    mp_bird.y + MP_BIRD_H + 90);
        }
        mp_flush();
    }
    if (mp_print_due() && mp_seen.drawn) {
        mp_print_read();
        mp_update();
        return;
    }
    /* The nest is read once applications are ready, never before. */
    if (mp_owed() && now >= mp_things.look_ms) {
        long fd = fixed_open(MP_MARKER, O_RDONLY | O_CLOEXEC);
        if (!mp_things.end_ms) mp_things.end_ms = now + 10000U;
        mp_things.look_ms = now + 100U;
        if (fd >= 0) sys_close((int)fd);
        else if (now < mp_things.end_ms) return;
        mp_load();
        mp_update();
    }
}

/* For counting a whole screen's cost (tools/look/film.c). */
static void mp_redraw(void) { mp_whole(); }

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void mp_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) mp_back[row * 720 + column] = tone;
}

static void mp_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        mp_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A piece of the island map with a sea edge and a dotted path; a red flag on the chosen line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 20;
    mp_clip.x0 = 0, mp_clip.y0 = 0, mp_clip.x1 = MP_W, mp_clip.y1 = MP_H;
    mp_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, MP_SEA);
    mp_slab(x0, top, x1, bottom, r, MP_PAPER);
    for (int y = top + 62; y < top + 82 + (v->count - 1) * 46; y += 10) mp_qfill(x0 + 24, y, 4, 5, MP_MUTED);
    (void)mp_text(&mp_big, x0 + 26, top + 30, v->title, MP_INK, 220);
    if (v->battery[0])
        (void)mp_text(&mp_small, x1 - 26 - mp_width(&mp_small, v->battery), top + 30, v->battery, MP_MUTED, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? MP_WHITE : MP_INK;
        if (lit) mp_slab(x0 + 36, mid - 21, x1 - 18, mid + 21, 12, MP_RED);
        mp_slab(x0 + 19, mid - 7, x0 + 33, mid + 7, 7, lit ? MP_RED : MP_SEA);
        if (row == v->light) {
            (void)mp_text(&mp_mid, end - 10, mid, ">", tone, 20), end -= 22;
            end -= mp_width(&mp_mid, v->value);
            (void)mp_text(&mp_mid, end, mid, v->value, tone, 90);
            (void)mp_text(&mp_mid, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)mp_text(&mp_mid, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = mp_text(&mp_small, x, y, "A ", MP_RED, 40) + 8;
    x = mp_text(&mp_small, x, y, v->open, MP_MUTED, 130) + 24;
    x = mp_text(&mp_small, x, y, "B ", MP_RED, 40) + 8;
    (void)mp_text(&mp_small, x, y, v->back, MP_MUTED, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(mp_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(mp_back);
    mp_centred(&mp_big, 360, 240, goodbye_title(), 0xffffffU, 600);
    goodbye_give(mp_back);
}
#endif
