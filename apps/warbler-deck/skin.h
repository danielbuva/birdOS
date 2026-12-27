/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Warbler's skin and how its windows are put together. Freestanding, so the menu
 * (launcher/warbler) and the player (deck.c) draw the same windows with it.
 *
 * A skin is one fixed block: colours, then the sheets of the classic skin format
 * at their usual sizes, one 0x00RRGGBB a pixel. skin.py makes it, from our own
 * drawing (own_skin.py) or from a person's .wsz file. Nothing here parses
 * anything, so the only thing to check is that the block is whole.
 *
 * Include after u8, u32 are defined. Windows are drawn at twice their size on the
 * 720 x 480 panel, 85 pixels in from each side. */
#ifndef WARBLER_SKIN_H
#define WARBLER_SKIN_H

#define WB_W 720
#define WB_H 480
#ifndef WB_X
#define WB_X 85                 /* the windows' left edge */
#endif
#define WB_MAIN_Y 0
#define WB_UNDER_Y 232          /* the equalizer, open or shut */
#define WB_LIST_Y 260           /* the list, while the equalizer is shut */
#define WB_ROWS 9
#define WB_ROW_H 18
#define WB_ROW_Y 301            /* the first row of the list */
#define WB_ROW_X (WB_X + 26)
#define WB_ROW_W 484
#define WB_BARS 19
#define WB_BAR_MAX 16
#define WB_BANDS 10
#define WB_TITLE_CHARS 30       /* what the running title shows at once */

/* Sheet, width, height: skin.py reads these lines too. */
#define WB_SHEETS(SHEET) \
    SHEET(MAIN, 275, 116) \
    SHEET(TITLEBAR, 344, 87) \
    SHEET(CBUTTONS, 136, 36) \
    SHEET(NUMBERS, 108, 13) \
    SHEET(TEXT, 155, 18) \
    SHEET(PLAYPAUS, 42, 9) \
    SHEET(MONOSTER, 58, 24) \
    SHEET(POSBAR, 307, 10) \
    SHEET(VOLUME, 68, 433) \
    SHEET(BALANCE, 68, 433) \
    SHEET(SHUFREP, 92, 85) \
    SHEET(EQMAIN, 275, 315) \
    SHEET(EQ_EX, 275, 82) \
    SHEET(PLEDIT, 280, 110)

enum {
#define WB_NAME(name, w, h) WB_##name,
    WB_SHEETS(WB_NAME)
#undef WB_NAME
    WB_SHEET_COUNT
};
enum {
#define WB_AT(name, w, h) WB_AT_##name, WB_END_##name = WB_AT_##name + (w) * (h) - 1,
    WB_SHEETS(WB_AT)
#undef WB_AT
    WB_PIXELS
};

static const struct { unsigned short w, h; unsigned int at; } wb_sheet[WB_SHEET_COUNT] = {
#define WB_ENTRY(name, w, h) {w, h, WB_AT_##name},
    WB_SHEETS(WB_ENTRY)
#undef WB_ENTRY
};

#define WB_MAGIC 0x314b5357U    /* "WSK1" */

struct wb_skin {
    u32 magic, pixels;          /* pixels: WB_PIXELS */
    u32 vis[24];                /* viscolor.txt: ground, dots, 16 bar rows, scope, peak */
    u32 text, current, ground, selected; /* the list, from pledit.txt */
    u32 px[WB_PIXELS];
};

struct wb_now {
    const char *title;          /* UTF-8 */
    u32 scroll;                 /* characters the title has run */
    int minutes, seconds;       /* -1: no digits */
    int state;                  /* 0 stopped, 1 playing, 2 paused */
    int position;               /* of 1000, -1: no slider */
    int volume;                 /* 0..100 */
    int kbps, khz;              /* -1: not known */
    int channels;               /* 0 not known, 1, 2 */
    int shuffle, repeat, eq_on;
    u8 bar[WB_BARS], peak[WB_BARS]; /* 0..WB_BAR_MAX */
};

static inline int wb_whole(const struct wb_skin *skin, unsigned long bytes) {
    return bytes == sizeof(*skin) && skin->magic == WB_MAGIC && skin->pixels == WB_PIXELS;
}

/* A piece of a sheet, twice its size, at x, y of the panel. */
static void wb_blit(u32 *fb, const struct wb_skin *skin, int sheet, int sx, int sy,
                    int w, int h, int x, int y) {
    int width = wb_sheet[sheet].w, height = wb_sheet[sheet].h;
    const u32 *from = skin->px + wb_sheet[sheet].at;
    if (sx < 0 || sy < 0 || sx >= width || sy >= height) return;
    if (w > width - sx) w = width - sx;
    if (h > height - sy) h = height - sy;
    int left = x < 0 ? -x : 0, right = x + w * 2 > WB_W ? WB_W - x : w * 2;
    int first = y < 0 ? -y : 0, last = y + h * 2 > WB_H ? WB_H - y : h * 2;
    if (left >= right) return;
    /* The 2x nearest-neighbor image has identical pairs in both axes.
     * Clip once and expand each source pixel into its visible pair. */
    for (int row = first; row < last; ) {
        const u32 *line = from + (sy + row / 2) * width + sx;
        u32 *out = fb + (y + row) * WB_W + (x + left);
        int rows = !(row & 1) && row + 1 < last ? 2 : 1;
        int column = left;
        if (rows == 2) {
            u32 *next = out + WB_W;
            if (column & 1) { u32 p = line[column / 2]; out[column - left] = next[column - left] = p; column++; }
            for (; column + 1 < right; column += 2) {
                u32 p = line[column / 2];
                out[column - left] = out[column + 1 - left] = next[column - left] = next[column + 1 - left] = p;
            }
            if (column < right) out[column - left] = next[column - left] = line[column / 2];
        } else {
            if (column & 1) { out[column - left] = line[column / 2]; column++; }
            for (; column + 1 < right; column += 2) {
                u32 p = line[column / 2];
                out[column - left] = out[column + 1 - left] = p;
            }
            if (column < right) out[column - left] = line[column / 2];
        }
        row += rows;
    }
}

/* The same, repeated down to fill high rows of the sheet's size. */
static void wb_blit_down(u32 *fb, const struct wb_skin *skin, int sheet, int sx, int sy,
                         int w, int h, int x, int y, int high) {
    for (int done = 0; done < high; done += h)
        wb_blit(fb, skin, sheet, sx, sy, w, high - done < h ? high - done : h, x, y + done * 2);
}

/* A piece onto a window: x and y in the window's own pixels. */
#define WB_PUT(sheet, sx, sy, w, h, x, y) \
    wb_blit(fb, skin, WB_##sheet, sx, sy, w, h, WB_X + (x) * 2, top + (y) * 2)

static void wb_fill(u32 *fb, int x, int y, int w, int h, u32 color) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < WB_H; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < WB_W; column++)
            fb[row * WB_W + column] = color;
}

/* One code point of UTF-8, and past it. */
static u32 wb_code(const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return '?';
        }
        code = code << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return code;
}

/* Where a character stands in text.bmp, as row * 31 + column. */
static u32 wb_glyph(u32 code) {
    static const char second[] = "0123456789.:()-'!_+\\/[]^&%,=$#";
    /* Latin-1 from 0xC0, without its accent. */
    static const char plain[] =
        "AAAAAAACEEEEIIIIDNOOOOOXOUUUUY?SAAAAAAACEEEEIIIIDNOOOOO/OUUUUY?Y";
    if (code >= 0xc0U && code <= 0xffU) code = (u32)plain[code - 0xc0U];
    if (code >= 'a' && code <= 'z') code -= 32U;
    if (code >= 'A' && code <= 'Z') return code - 'A';
    if (code == '"') return 26U;
    if (code == '@') return 27U;
    if (code == ' ') return 30U;
    if (code == 0x2026U) return 31U + 10U;
    if (code == 0x2019U) code = '\'';
    if (code == '*') return 62U + 4U;
    if (code == ';') code = ':';
    if (code == '{') code = '(';
    if (code == '}') code = ')';
    if (code >= '0' && code <= '9') return 31U + code - '0';
    for (u32 i = 10U; second[i]; i++)             /* the ellipsis stands before them */
        if (code == (u8)second[i]) return 31U + i + 1U;
    return 62U + 3U;            /* ? */
}

/* Letters of the skin, five wide, from a window's x, y. */
static void wb_word(u32 *fb, const struct wb_skin *skin, int top, int x, int y,
                    const char *text, u32 skip, u32 room) {
    u32 drawn = 0U;
    while (*text && drawn < room) {
        u32 code = wb_code(&text), glyph;
        if (skip) {
            skip--;
            continue;
        }
        glyph = wb_glyph(code);
        WB_PUT(TEXT, (int)(glyph % 31U) * 5, (int)(glyph / 31U) * 6, 5, 6, x + (int)drawn * 5, y);
        drawn++;
    }
}

static u32 wb_length(const char *text) {
    u32 count = 0U;
    while (*text) {
        (void)wb_code(&text);
        count++;
    }
    return count;
}

static void wb_number(u32 *fb, const struct wb_skin *skin, int top, int x, int y,
                      int value, int places) {
    char digits[8];
    if (places > 7) return;
    digits[places] = 0;
    for (int i = places - 1; i >= 0; i--) {
        digits[i] = value < 0 || (value == 0 && i < places - 1) ? ' ' : (char)('0' + value % 10);
        value /= 10;
    }
    wb_word(fb, skin, top, x, y, digits, 0U, (u32)places);
}

/* The spectrum alone, for a frame where nothing else moved. */
static void wb_bars(u32 *fb, const struct wb_skin *skin, const struct wb_now *now) {
    int top = WB_MAIN_Y;
    WB_PUT(MAIN, 24, 43, 76, 16, 24, 43);
    for (int i = 0; i < WB_BARS; i++) {
        int x = WB_X + (24 + i * 4) * 2;
        for (int level = 0; level < now->bar[i] && level < WB_BAR_MAX; level++)
            wb_fill(fb, x, top + (43 + 15 - level) * 2, 6, 2, skin->vis[2 + 15 - level]);
        if (now->peak[i] && now->peak[i] <= WB_BAR_MAX)
            wb_fill(fb, x, top + (43 + 16 - now->peak[i]) * 2, 6, 2, skin->vis[23]);
    }
}

/* The player window: title, time, spectrum, sliders, buttons. */
static void wb_main(u32 *fb, const struct wb_skin *skin, const struct wb_now *now) {
    int top = WB_MAIN_Y;
    u32 length = wb_length(now->title);
    WB_PUT(MAIN, 0, 0, 275, 116, 0, 0);
    WB_PUT(TITLEBAR, 27, 0, 275, 14, 0, 0);
    WB_PUT(PLAYPAUS, now->state == 1 ? 0 : now->state == 2 ? 9 : 18, 0, 9, 9, 26, 28);
    if (now->minutes >= 0) {
        int minutes = now->minutes % 100;
        WB_PUT(NUMBERS, minutes / 10 * 9, 0, 9, 13, 48, 26);
        WB_PUT(NUMBERS, minutes % 10 * 9, 0, 9, 13, 60, 26);
        WB_PUT(NUMBERS, now->seconds / 10 * 9, 0, 9, 13, 78, 26);
        WB_PUT(NUMBERS, now->seconds % 10 * 9, 0, 9, 13, 90, 26);
    }
    wb_bars(fb, skin, now);
    if (length <= WB_TITLE_CHARS) {
        wb_word(fb, skin, top, 111, 27, now->title, 0U, WB_TITLE_CHARS);
    } else {
        /* It runs round, with a gap before its start comes again. */
        u32 from = now->scroll % (length + 5U), used = 0U;
        if (from < length) {
            wb_word(fb, skin, top, 111, 27, now->title, from, WB_TITLE_CHARS);
            used = length - from;
        }
        if (used < WB_TITLE_CHARS) {
            u32 gap = from < length ? 5U : length + 5U - from;
            if (from < length)
                wb_word(fb, skin, top, 111 + (int)used * 5, 27, "  *  ", 0U, WB_TITLE_CHARS - used);
            used += gap;
            if (used < WB_TITLE_CHARS)
                wb_word(fb, skin, top, 111 + (int)used * 5, 27, now->title, 0U,
                        WB_TITLE_CHARS - used);
        }
    }
    if (now->kbps >= 0) wb_number(fb, skin, top, 111, 43, now->kbps > 999 ? 999 : now->kbps, 3);
    if (now->khz >= 0) wb_number(fb, skin, top, 156, 43, now->khz > 99 ? 99 : now->khz, 2);
    WB_PUT(MONOSTER, 29, now->channels == 1 ? 0 : 12, 27, 12, 212, 41);
    WB_PUT(MONOSTER, 0, now->channels == 2 ? 0 : 12, 29, 12, 239, 41);
    int volume = now->volume < 0 ? 0 : now->volume > 100 ? 100 : now->volume;
    WB_PUT(VOLUME, 0, volume * 27 / 100 * 15, 68, 13, 107, 57);
    WB_PUT(VOLUME, 15, 422, 14, 11, 107 + volume * 51 / 100, 58);
    WB_PUT(BALANCE, 9, 0, 38, 13, 177, 57);
    WB_PUT(BALANCE, 15, 422, 14, 11, 189, 58);
    WB_PUT(SHUFREP, 0, now->eq_on ? 73 : 61, 23, 12, 219, 58);
    WB_PUT(SHUFREP, 23, 73, 23, 12, 242, 58);
    WB_PUT(POSBAR, 0, 0, 248, 10, 16, 72);
    if (now->position >= 0)
        WB_PUT(POSBAR, 248, 0, 29, 10, 16 + (now->position > 1000 ? 1000 : now->position) * 219 / 1000,
               72);
    for (int i = 0; i < 4; i++)
        WB_PUT(CBUTTONS, i * 23, (i == 1 && now->state == 1) || (i == 2 && now->state == 2) ? 18 : 0,
               23, 18, 16 + i * 23, 88);
    WB_PUT(CBUTTONS, 92, 0, 22, 18, 108, 88);
    WB_PUT(CBUTTONS, 114, 0, 22, 16, 136, 89);
    WB_PUT(SHUFREP, 28, now->shuffle ? 30 : 0, 47, 15, 164, 89);
    WB_PUT(SHUFREP, 0, now->repeat ? 30 : 0, 28, 15, 211, 89);
}

/* The equalizer, shut to its title bar. */
static void wb_eq_shut(u32 *fb, const struct wb_skin *skin) {
    int top = WB_UNDER_Y;
    WB_PUT(EQ_EX, 0, 0, 275, 14, 0, 0);
}

/* The equalizer open. gain: -12..12 dB, preamp first. lit: -1 ON, 0 preamp,
 * 1..10 a band. */
static void wb_eq(u32 *fb, const struct wb_skin *skin, int on, const int *gain, int lit) {
    int top = WB_UNDER_Y;
    WB_PUT(EQMAIN, 0, 0, 275, 116, 0, 0);
    WB_PUT(EQMAIN, 0, 134, 275, 14, 0, 0);
    WB_PUT(EQMAIN, on ? 69 : 10, 119, 26, 12, 14, 18);
    WB_PUT(EQMAIN, 36, 119, 32, 12, 39, 18);
    WB_PUT(EQMAIN, 224, 164, 44, 12, 217, 18);
    WB_PUT(EQMAIN, 0, 294, 113, 19, 86, 17);
    for (int i = 0; i <= WB_BANDS; i++) {
        int x = i ? 78 + (i - 1) * 18 : 21;
        int level = gain[i] < -12 ? -12 : gain[i] > 12 ? 12 : gain[i];
        int frame = (level + 12) * 27 / 24;
        WB_PUT(EQMAIN, 13 + frame % 14 * 15, 164 + frame / 14 * 65, 14, 63, x, 38);
        WB_PUT(EQMAIN, 0, lit == i ? 176 : 164, 11, 11, x + 1, 38 + (12 - level) * 51 / 24);
    }
    /* The curve in the small graph, in the colours of the spectrum. */
    for (int i = 0; i < WB_BANDS; i++) {
        int level = gain[i + 1] < -12 ? -12 : gain[i + 1] > 12 ? 12 : gain[i + 1];
        int y = 17 + 9 - level * 9 / 12;
        wb_fill(fb, WB_X + (86 + 5 + i * 11) * 2, top + y * 2, 12, 2, skin->vis[2 + (y - 17) * 15 / 18]);
    }
}

/* The list's window. Its rows are the caller's to write, at WB_ROW_X,
 * WB_ROW_Y + n * WB_ROW_H, on skin->ground or skin->selected. */
static void wb_list(u32 *fb, const struct wb_skin *skin) {
    int top = WB_LIST_Y;
    int high = (WB_H - WB_LIST_Y) / 2;          /* 110: 20 of title, 82 of rows, 8 */
    WB_PUT(PLEDIT, 0, 0, 25, 20, 0, 0);
    for (int x = 25; x < 250; x += 25) WB_PUT(PLEDIT, 127, 0, 25, 20, x, 0);
    WB_PUT(PLEDIT, 26, 0, 100, 20, 87, 0);
    WB_PUT(PLEDIT, 153, 0, 25, 20, 250, 0);
    wb_blit_down(fb, skin, WB_PLEDIT, 0, 42, 12, 29, WB_X, top + 40, high - 28);
    wb_blit_down(fb, skin, WB_PLEDIT, 31, 42, 20, 29, WB_X + 255 * 2, top + 40, high - 28);
    wb_fill(fb, WB_X + 24, top + 40, 486, (high - 28) * 2, skin->ground);
    WB_PUT(PLEDIT, 0, 72 + 30, 125, 8, 0, high - 8);
    WB_PUT(PLEDIT, 126, 72 + 30, 150, 8, 125, high - 8);
}

/* How far down the list is, on its right edge. */
static void wb_list_bar(u32 *fb, const struct wb_skin *skin, u32 selected, u32 count) {
    int room = WB_ROWS * WB_ROW_H - 36;
    int at = count > 1U ? (int)((u64)selected * (u64)room / (count - 1U)) : 0;
    wb_blit(fb, skin, WB_PLEDIT, 52, 53, 8, 18, WB_X + 260 * 2, WB_ROW_Y - 1 + at);
}

#endif
