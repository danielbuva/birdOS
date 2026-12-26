/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The words that are there to be read: smooth letters (assets.generated.h) on
 * the screen's own 720 x 480 dots, not the shop's large ones. The includer
 * gives struct xmb_glyph, struct ink_font and the two fonts. */

static int rd_width(const struct ink_font *f, const char *text) {
    int width = 0;
    for (; *text; text++) {
        u32 c = (u8)*text;
        width += f->glyphs[c >= 32U && c < 127U ? c - 32U : (u32)('?' - 32)].advance;
    }
    return width;
}

/* y is the line the letters stand on; stops before x + limit. */
static int rd_text(u32 *to, const struct ink_font *f, int x, int y, const char *text, u32 tone, int limit) {
    int end = x + limit;
    for (; *text; text++) {
        u32 c = (u8)*text;
        const struct xmb_glyph *g = &f->glyphs[c >= 32U && c < 127U ? c - 32U : (u32)('?' - 32)];
        if (x + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int py = y - f->ascent + g->top + row;
            for (int col = 0; col < g->width; col++) {
                int px = x + g->left + col;
                u32 share = f->bits[g->at + (u32)(row * g->width + col)];
                if (!share || px < 0 || px >= 720 || py < 0 || py >= 480) continue;
                u32 *at = &to[py * 720 + px], keep = 256U - share;
                u32 rb = ((*at & 0xff00ffU) * keep + (tone & 0xff00ffU) * share) >> 8;
                u32 gr = ((*at & 0x00ff00U) * keep + (tone & 0x00ff00U) * share) >> 8;
                *at = (rb & 0xff00ffU) | (gr & 0x00ff00U);
            }
        }
        x += g->advance;
    }
    return x;
}

/* Where a hint names one of the four buttons: a letter by itself. */
static int rd_names_button(const char *hint, u32 i) {
    char c = hint[i];
    return (c == 'A' || c == 'B' || c == 'X' || c == 'Y') && (!i || hint[i - 1U] == ' ') &&
           (hint[i + 1U] == ' ' || !hint[i + 1U]);
}

static u32 *rd_shape_to;
static void rd_shape_box(int x, int y, int w, int h, u32 tone) {
    for (int j = y < 0 ? 0 : y; j < y + h && j < 480; j++)
        for (int i = x < 0 ? 0 : x; i < x + w && i < 720; i++) rd_shape_to[j * 720 + i] = tone;
}

/* A line of hints, its buttons as the person's layout names them
 * (bird-key.h): a letter in the button's own color where it has one, or its
 * shape. */
static void rd_hint(u32 *to, const struct ink_font *f, int x, int y, const char *hint, u32 tone, int limit) {
    int end = x + limit;
    for (u32 i = 0U; hint[i]; i++) {
        char one[2] = {hint[i], 0};
        u32 ink = tone;
        if (rd_names_button(hint, i)) {
            char mark = bird_key_letter(one);
            ink = bird_key_fill(one, tone);
            if (!mark) {
                rd_shape_to = to;
                bird_key_shape(one, x + 7, y - 6, 24, ink, rd_shape_box);
                x += 18;
                continue;
            }
            one[0] = mark;
        }
        x = rd_text(to, f, x, y, one, ink, end - x);
    }
}

/* Words over several lines, broken between words. Returns the lines used. */
static int rd_wrap(u32 *to, const struct ink_font *f, int x, int y, const char *text, u32 tone,
                   int limit, int lines, int step) {
    int used = 0;
    while (*text && used < lines) {
        char line[64];
        u32 n = 0U, cut = 0U;
        while (*text == ' ') text++;
        while (text[n] && n < sizeof(line) - 1U) {
            line[n] = text[n], line[n + 1U] = 0;
            if (rd_width(f, line) > limit) break;
            n++;
            if (!text[n] || text[n] == ' ') cut = n;
        }
        if (!cut || used == lines - 1) cut = n;
        line[cut] = 0;
        (void)rd_text(to, f, x, y + used * step, line, tone, limit);
        text += cut;
        used++;
        if (!cut) break;
    }
    return used;
}

struct rd_game {
    const char *name, *system, *year, *maker, *genre, *players, *about, *hint;
};

/* Beside the picture (which the caller has put at 28..388 x 60..): the name,
 * then each fact as a small label with air under it. */
static void rd_facts(u32 *to, const struct rd_game *g) {
    int y = 62 + rd_wrap(to, &pipit_big, 416, 80, g->name, 0xfff0c0U, 280, 3, 34) * 34;
    (void)rd_text(to, &pipit_text, 416, y + 16, g->system, 0x90b8c8U, 280);
    y += 58;
    const char *const fact[4][2] = {{"Year", g->year}, {"Made by", g->maker}, {"Genre", g->genre}, {"Players", g->players}};
    for (u32 i = 0U; i < 4U; i++) {
        if (!fact[i][1] || !fact[i][1][0]) continue;
        (void)rd_text(to, &pipit_text, 416, y, fact[i][0], 0x8890a8U, 100);
        (void)rd_text(to, &pipit_text, 524, y, fact[i][1], 0xf4f4f4U, 180);
        y += 36;
    }
    if (g->about && g->about[0]) (void)rd_wrap(to, &pipit_text, 28, 356, g->about, 0xd8dce8U, 664, 3, 27);
    rd_hint(to, &pipit_text, 28, 452, g->hint, 0xc8ccd8U, 664);
}
