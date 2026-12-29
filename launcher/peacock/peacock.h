/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Peacock: a theme for the menu (apps/peacock/README.md). One level at a
 * time, as a row of very large cards: the chosen one in the middle, its
 * neighbors half as large at both sides. A opens a card and the next level
 * rises out of it; B lets it fall back. A game with a picture shows it large;
 * every other card is drawn here from its name, so a card without any art looks
 * as made as one with it.
 *
 * The idea of a menu that is mostly large art, one level at a time, with moving
 * changes between levels, is that of iiSU for the AYN Thor. We have only read
 * about it: no code, picture or layout is taken from it.
 *
 * Speed is what the design is for. A press is answered by the next frame and
 * never waits for an animation or for the card: what is ready is shown, and a
 * picture is read afterwards, at rest, one for each turn of the loop. Each card
 * is made once into memory of its own; a frame composes the screen strip by
 * strip from those and writes each pixel of the screen once. At rest nothing
 * wakes.
 *
 * The menu itself is the launcher's. Built only as a look (-DBIRD_LOOK,
 * ../bird-look.h); part of bird-launcher.c. The letters and icons are xmbird's
 * generated tables. */

#include "../xmbird/assets.generated.h"

#define KW 720
#define KH 480
#define KSTRIP 24
#define KTOP 44             /* the header ends here */
#define KMID 220            /* the middle of the row of cards */
#define KNAME 414           /* the name under the chosen card */
#define KSUB 440
#define KHINT 466
#define KMAX_W 440
#define KMAX_H 344
#define KSQUARE 336         /* a drawn card */
#define KSLOTS 7            /* -2..+2, the card left behind and one to fade from */
#define KRADIUS 20
#ifndef PK_SLIDE_MS
#define PK_SLIDE_MS 160U    /* 0: every press cuts */
#endif
#ifndef PK_LEVEL_MS
#define PK_LEVEL_MS (PK_SLIDE_MS ? 200U : 0U)
#endif
#define PK_FADE_MS (PK_SLIDE_MS ? 140U : 0U)
#define PK_FRAME_MS 16U
#define PK_REST_MS 90U      /* a list being scrolled reads no picture */
#define PK_VSYNC 0x40044620UL

#define KINK 0xf6f7fbU
#define KSOFT 0xb9c0d0U

struct pk_card {
    u64 key;                /* what it shows; 0: nothing */
    u32 age, tint;
    int w, h;
    u32 px[KMAX_W * KMAX_H] __attribute__((aligned(16)));
};

static struct pk_card pk_card[KSLOTS];
static u32 pk_age;
static u32 pk_strip[KW * KSTRIP] __attribute__((aligned(16)));
static u32 pk_blocks_px[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
static u8 pk_blocks[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2U];

/* Where the helpers draw: rows pk_y0 to pk_y1 of a picture pk_w wide, its row
 * pk_y0 at pk_to. */
static u32 *pk_to;
static int pk_w, pk_y0, pk_y1;

static void pk_into(u32 *to, int w, int y0, int y1) {
    pk_to = to, pk_w = w, pk_y0 = y0, pk_y1 = y1;
}

/* What is on the screen. */
static struct {
    u32 place;              /* view_code() */
    u32 selection, count;
    int depth;
    u8 valid, first;
    /* The movement under way. */
    u8 kind;                /* PK_REST and on */
    u64 started;
    u32 length;
    int offset;             /* of a slide at its start, in 1/256 of a card */
    u32 tint, tint_from;
    struct pk_card *old;    /* the chosen card of the level left, or faded from */
    int old_w, old_h;
    u32 old_item;
    u64 shown_key;          /* the chosen card at rest */
} pk;

enum { PK_REST, PK_SLIDE, PK_ENTER, PK_BACK, PK_FADE };

/* Games found to have no picture, so that each is asked once. */
#define PK_NONE_KEPT 64U
static u32 pk_none[PK_NONE_KEPT];
static u32 pk_none_at, pk_none_count;
static u64 pk_next_ms, pk_rest_ms;
static u8 pk_wanted;        /* a picture near the chosen card is not read yet */
static u8 pk_alone;         /* the first frame: the chosen card only */

/* ---- colours and pixels ---- */

static inline u32 pk_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* A card's two colours: a deep ground and a bright second one. */
static const u32 pk_pairs[][2] = {
    {0x0f5468U, 0xffb53cU}, {0x5a2a8aU, 0xff9ecbU}, {0xb8362aU, 0xffd9a0U},
    {0x14603aU, 0xc3f26eU}, {0x1c3a66U, 0x7fdcffU}, {0xd8702bU, 0xfff0c9U},
    {0x0c7d79U, 0xf6f1bbU}, {0x40349aU, 0xffc21cU}, {0x86204cU, 0xffb8a4U},
    {0x2a4b58U, 0xf0c868U}, {0x24245cU, 0xff5c96U}, {0x2f679aU, 0xdcf2ffU},
};
#define PK_PAIRS (sizeof(pk_pairs) / sizeof(pk_pairs[0]))

static u32 pk_isqrt(u32 n) {
    u32 root = 0U, bit = 1U << 30;
    while (bit > n) bit >>= 2;
    while (bit) {
        if (n >= root + bit) n -= root + bit, root = (root >> 1) + bit;
        else root >>= 1;
        bit >>= 2;
    }
    return root;
}

/* How far a rounded corner of radius r comes in at line row of h, in 1/8 pixel. */
static int pk_inset(int row, int h, int r) {
    int d = row < r ? 2 * (r - row) - 1 : row >= h - r ? 2 * (row - (h - r)) + 1 : 0;
    if (d <= 0) return 0;
    return 8 * r - (int)pk_isqrt((u32)(16 * (4 * r * r - d * d)));
}

/* Four pixels at a time: fills are most of what a frame writes. */
typedef u32 pk_four __attribute__((vector_size(16), aligned(4), may_alias));

static void pk_line(u32 *out, int n, u32 tone, u32 share) {
    if (share >= 256U) {
        pk_four four = {tone, tone, tone, tone};
        for (; n >= 4; n -= 4, out += 4) *(pk_four *)out = four;
        while (n-- > 0) *out++ = tone;
        return;
    }
    u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
    for (; n >= 4; n -= 4, out += 4) {
        pk_four v = *(pk_four *)out;
        *(pk_four *)out = ((((v & 0xff00ffU) * keep + rb) >> 8) & 0xff00ffU) |
                          ((((v & 0x00ff00U) * keep + g) >> 8) & 0x00ff00U);
    }
    for (; n > 0; n--, out++) *out = pk_mix(*out, tone, share);
}

static void pk_fill(int x0, int y0, int x1, int y1, u32 tone, u32 share) {
    if (x0 < 0) x0 = 0;
    if (x1 > pk_w) x1 = pk_w;
    if (y0 < pk_y0) y0 = pk_y0;
    if (y1 > pk_y1) y1 = pk_y1;
    if (x1 <= x0) return;
    for (int y = y0; y < y1; y++) pk_line(pk_to + (y - pk_y0) * pk_w + x0, x1 - x0, tone, share);
}

/* A box with round corners, its edge softened. */
static void pk_box(int x, int y, int w, int h, int r, u32 tone, u32 share) {
    if (2 * r > h) r = h / 2;
    if (2 * r > w) r = w / 2;
    for (int row = y < pk_y0 ? pk_y0 - y : 0; row < h && y + row < pk_y1; row++) {
        int in = pk_inset(row, h, r), whole = (in + 7) >> 3;
        int cover = whole * 8 - in;
        pk_fill(x + whole, y + row, x + w - whole, y + row + 1, tone, share);
        if (cover) {
            u32 edge = share * (u32)cover >> 3;
            pk_fill(x + whole - 1, y + row, x + whole, y + row + 1, tone, edge);
            pk_fill(x + w - whole, y + row, x + w - whole + 1, y + row + 1, tone, edge);
        }
    }
}

static void pk_disc(int cx, int cy, int r, u32 tone, u32 share) {
    pk_box(cx - r, cy - r, 2 * r, 2 * r, r, tone, share);
}

/* A ring between two radii, softened at both. */
static void pk_ring(int cx, int cy, int inner, int outer, u32 tone, u32 share) {
    for (int y = cy - outer < pk_y0 ? pk_y0 : cy - outer; y <= cy + outer && y < pk_y1; y++) {
        int dy = y - cy;
        int far = (int)pk_isqrt((u32)(outer * outer - dy * dy));
        int near = dy < inner && -dy < inner ? (int)pk_isqrt((u32)(inner * inner - dy * dy)) : 0;
        if (!near) {
            pk_fill(cx - far, y, cx + far, y + 1, tone, share);
            continue;
        }
        pk_fill(cx - far, y, cx - near, y + 1, tone, share);
        pk_fill(cx + near, y, cx + far, y + 1, tone, share);
    }
}

/* A mask scaled to w by h, as coverage. sharp > 256 steepens the edge, so that
 * a small shape drawn large keeps a crisp outline. */
static void pk_cover_row(const u8 *mask, int mask_w, int mask_h, int w, int h, int row,
                         int sharp, u8 *out) {
    u32 step_x = ((u32)mask_w << 16) / (u32)w, step_y = ((u32)mask_h << 16) / (u32)h;
    /* The middle of this line, in the mask; outside it there is nothing. */
    int v = (int)((u32)row * step_y + step_y / 2U) - 32768;
    int my = v >> 16;
    u32 fy = (u32)v >> 8 & 255U;
    const u8 *upper = my >= 0 ? mask + my * mask_w : 0;
    const u8 *lower = my + 1 < mask_h ? mask + (my + 1) * mask_w : 0;
    int u = (int)(step_x / 2U) - 32768;
    for (int column = 0; column < w; column++, u += (int)step_x) {
        int mx = u >> 16, a;
        u32 p = 0U, q = 0U, r = 0U, t = 0U;
        if (mx >= 0) {
            if (upper) p = upper[mx];
            if (lower) r = lower[mx];
        }
        if (mx + 1 < mask_w) {
            if (upper) q = upper[mx + 1];
            if (lower) t = lower[mx + 1];
        }
        if (p == q && r == t && p == r) {
            a = (int)p; /* flat: most of any shape */
        } else {
            u32 fx = (u32)u >> 8 & 255U;
            u32 top = p * (256U - fx) + q * fx, bottom = r * (256U - fx) + t * fx;
            a = (int)((top * (256U - fy) + bottom * fy) >> 16);
        }
        if (sharp > 256 && (u32)(a - 1) < 254U) {
            a = 128 + ((a - 128) * sharp >> 8);
            a = a < 0 ? 0 : a > 255 ? 255 : a;
        }
        out[column] = (u8)a;
    }
}

static void pk_paint_row(int x, int y, const u8 *cover, int w, u32 tone, u32 alpha) {
    int column = x < 0 ? -x : 0;
    u32 *out;
    if (y < pk_y0 || y >= pk_y1) return;
    out = pk_to + (y - pk_y0) * pk_w;
    if (x + w > pk_w) w = pk_w - x;
    for (; column < w; column++) {
        u32 a = cover[column];
        if (!a) continue;
        a = a * alpha >> 8;
        out[x + column] = a >= 255U ? tone : pk_mix(out[x + column], tone, a);
    }
}

/* A mask drawn in one colour; with a shadow below and right of it when `drop`. */
static void pk_shape(int x, int y, const u8 *mask, int mask_w, int mask_h, int w, int h,
                     u32 tone, int sharp, u32 shadow, int drop) {
    u8 cover[KW];
    if (w <= 0 || h <= 0 || w > KW) return;
    for (int row = y < pk_y0 ? pk_y0 - y - drop : 0; row < h && y + row < pk_y1; row++) {
        if (row < 0) continue;
        pk_cover_row(mask, mask_w, mask_h, w, h, row, sharp, cover);
        /* The shadow of a line lies on lines drawn later, so it goes first. */
        if (drop) pk_paint_row(x + drop, y + row + drop, cover, w, shadow, 256U);
        pk_paint_row(x, y + row, cover, w, tone, 256U);
    }
}

static void pk_mask(int x, int y, const u8 *mask, int mask_w, int mask_h,
                    int w, int h, u32 tone, u32 alpha, int sharp) {
    u8 cover[KW];
    if (w <= 0 || h <= 0 || w > KW || !alpha) return;
    for (int row = y < pk_y0 ? pk_y0 - y : 0; row < h && y + row < pk_y1; row++) {
        pk_cover_row(mask, mask_w, mask_h, w, h, row, sharp, cover);
        pk_paint_row(x, y + row, cover, w, tone, alpha);
    }
}

/* ---- letters ---- */

struct pk_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct pk_font pk_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT, 3};
static const struct pk_font pk_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT, 2};
static const struct pk_font pk_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int pk_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 pk_utf8(const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return '?';
        }
        c = c << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return c;
}

static const struct xmb_glyph *pk_glyph(const struct pk_font *font, u32 code) {
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int pk_width(const struct pk_font *font, const char *text) {
    int width = 0;
    if (pk_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += pk_glyph(font, pk_utf8(&text))->advance;
    return width;
}

/* One line, its middle at y, no wider than limit, enlarged scale/256 times.
 * Returns where it ends. */
static int pk_text(const struct pk_font *font, int x, int y, const char *text, u32 tone,
                   int limit, int scale) {
    int top = y - (font->ascent * 55 / 100 + 2) * scale / 256;
    int end = x + limit, pen = x, cut;
    if (limit <= 0) return x;
    if (pk_coded(text)) {
        /* The menu's own letters draw on a screen 720 wide, so onto one set
         * aside (the picture's, which is idle now), and from there over. */
        int big = font->old_scale * (scale > 384 ? scale >> 8 : 1);
        u32 fits = (u32)(limit / (6 * big));
        int width = (int)string_length(text) * 6 * big, height = 14 * big;
        volatile u8 *display = fb;
        if (width > (int)fits * 6 * big) width = (int)fits * 6 * big;
        if (width > KW) width = KW;
        if (height > (int)(PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / KW))
            height = (int)(PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / KW);
        for (int i = 0; i < KW * height; i++) pk_blocks_px[i] = 0U;
        fb = (volatile u8 *)pk_blocks_px;
        draw_text_limited(0, 3 * big, text, big, 1U, fits);
        fb = display;
        for (int row = 0; row < height; row++)
            for (int column = 0; column < width; column++)
                if (pk_blocks_px[row * KW + column])
                    pk_fill(x + column, y - 13 * big / 2 + row, x + column + 1,
                            y - 13 * big / 2 + row + 1, tone, 256U);
        return x + width;
    }
    text = look_said(text);
    cut = pk_width(font, text) * scale / 256 > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance * scale / 256;
    while (*text) {
        const struct xmb_glyph *g = pk_glyph(font, pk_utf8(&text));
        if (pen + g->advance * scale / 256 > end) break;
        pk_mask(pen + g->left * scale / 256, top + g->top * scale / 256, font->bits + g->at,
                g->width, g->height, g->width * scale / 256, g->height * scale / 256, tone,
                256U, scale);
        pen += g->advance * scale / 256;
    }
    if (cut) pen = pk_text(font, pen, y, "...", tone, limit, scale);
    return pen;
}

/* The same with its middle at cx, made smaller to fit where it must. */
static void pk_centre(const struct pk_font *font, int cx, int y, const char *text, u32 tone,
                      int limit, int scale) {
    int width = pk_width(font, text) * scale / 256;
    if (width > limit && !pk_coded(text)) {
        int less = scale * limit / width;
        scale = less > scale * 2 / 3 ? less : scale * 2 / 3;
        width = pk_width(font, text) * scale / 256;
    }
    if (width > limit) width = limit;
    (void)pk_text(font, cx - width / 2, y, text, tone, limit + 2, scale);
}

/* The menu's words are capitals; here they are written as a title is. */
static const char *pk_title(const char *label, char *out, u32 size) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (pk_coded(label)) return label;
    for (const char *at = label; *at; at++)
        if (*at >= 'a' && *at <= 'z' && !look_marked(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '(' || c == '-';
        if (label[at] == '-' && at && label[at - 1U] == 'I') first = 0;
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') ||
                (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* A note is a sentence: one capital, then small letters. */
static const char *pk_sentence(const char *label, char *out, u32 size) {
    u32 length = 0U;
    if (pk_coded(label)) return label;
    for (const char *at = label; *at; at++)
        if (*at >= 'a' && *at <= 'z' && !look_marked(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, !length, out + length)) {
            length += 2U;
            continue;
        }
        out[length] = length && c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
        length++;
    }
    out[length] = 0;
    return out;
}

/* A name without its "(region)" tail, as a title. "SNES" stays as it is. */
static const char *pk_value(u32 item, int *changes);
static const char *pk_name(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    char bare[128];
    u32 length = 0U;
    if (!name) return "";
    int changes;
    /* A setting's row is "LABEL VALUE": the card shows the value. */
    if (pk_value(item, &changes)) name = menu_node[item & ITEM_INDEX].label;
    while (name[length] && length + 1U < sizeof(bare) &&
           !(length && name[length] == ' ' && (name[length + 1U] == '(' || name[length + 1U] == '[')))
        bare[length] = name[length], length++;
    bare[length] = 0;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        u32 space = 0U;
        for (u32 i = 0U; i < length; i++) space |= bare[i] == ' ';
        if (!space) {
            for (u32 i = 0U; i <= length && i < size; i++) out[i] = bare[i];
            return out;
        }
    }
    const char *title = pk_title(bare, out, size);
    if (title != out) { /* left as it was: the copy still has to outlive us */
        u32 i = 0U;
        for (; title[i] && i + 1U < size; i++) out[i] = title[i];
        out[i] = 0;
    }
    return out;
}

/* ---- what a card stands for ---- */

static u64 pk_hash(u64 key, const char *text) {
    for (; text && *text; text++) key = (key ^ (u8)*text) * 1099511628211UL;
    return (key ^ 0xffU) * 1099511628211UL;
}

static u32 pk_node_hue(u32 node) {
    static const struct { u8 node, pair; } roots[] = {
        {MENU_NODE_PLAY, 3}, {MENU_NODE_LISTEN, 5}, {MENU_NODE_READ, 9}, {MENU_NODE_WATCH, 4},
        {MENU_NODE_CREATE, 8}, {MENU_NODE_TOOLS, 6}, {MENU_NODE_MANAGE, 1},
        {MENU_NODE_QUIT, 2}, {MENU_NODE_FAVORITES, 7},
    };
    while (node && menu_parent(node)) node = menu_parent(node);
    for (u32 i = 0U; i < sizeof(roots) / sizeof(roots[0]); i++)
        if (roots[i].node == node) return roots[i].pair;
    return 10U; /* Recent, and any root added later */
}

static u32 pk_key_icon(const char *key) {
    static const struct { const char *start; u8 icon; } table[] = {
        {"menu-play-search", XI_SEARCH}, {"menu-play-systems", XI_SYSTEM},
        {"menu-play-ports-portmaster", XI_DOWNLOAD}, {"menu-play-ports", XI_FOLDER},
        {"menu-play-together", XI_USERS}, {"menu-play", XI_PLAY},
        {"menu-listen", XI_LISTEN}, {"menu-read", XI_READ}, {"menu-watch", XI_WATCH},
        {"menu-create", XI_CREATE}, {"menu-tools", XI_TOOLS}, {"menu-recent", XI_CLOCK},
        {"menu-manage-games-saves", XI_CARD}, {"menu-manage-games", XI_FOLDER},
        {"menu-manage-system-storage", XI_CARD}, {"menu-manage-system-updates", XI_DOWNLOAD},
        {"menu-manage-applications", XI_APP}, {"menu-manage-appearance-tiles", XI_APP},
        {"menu-manage-appearance", XI_PALETTE},
        {"menu-manage-screen", XI_SCREEN}, {"menu-manage-controls-tester", XI_PLAY},
        {"menu-manage-battery", XI_BATTERY}, 
        {"menu-manage-controls", XI_SYSTEM}, {"menu-manage-network-wifi", XI_WIFI},
        {"menu-manage-network-bluetooth", XI_BLUETOOTH}, {"menu-manage-network", XI_GLOBE},
        {"menu-manage-players", XI_USERS}, {"menu-manage-system-language", XI_GLOBE},
        {"menu-manage-system-menulock-mode", XI_LOCK}, {"menu-manage-system-menulock-code", XI_LOCK},
        {"menu-manage-system-about", XI_INFO}, {"menu-manage", XI_SLIDERS},
        {"menu-quit-sleep", XI_MOON}, {"menu-quit-restart", XI_RESTART},
        {"menu-quit", XI_POWER}, {"menu-favorites", XI_STAR},
        {"menu-collections", XI_STACK},
    };
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].icon;
    return XI_APP;
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *pk_value(u32 item, int *changes) {
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 size = string_length(node->label);
    if (!text[0] || size >= string_length(text)) return 0;
    *changes = node->kind == MENU_KIND_SETTING;
    text += size;
    while (*text == ' ') text++;
    return text;
}

/* ---- drawing a card ---- */

static void pk_card_start(struct pk_card *card, int w, int h) {
    card->w = w, card->h = h;
    pk_into(card->px, w, 0, h);
}

/* The ground: the deep colour, lighter to the upper left. Its colours are made
 * once, along the slant, and each line is a run of them. */
static void pk_ground(const struct pk_card *card, u32 deep, u32 bright) {
    u32 light = pk_mix(deep, bright, 56U), dark = pk_mix(deep, 0U, 72U);
    u32 run[KMAX_W + 2 * KMAX_H];
    int length = card->w + card->h * 2;
    for (int i = 0; i < length; i++) run[i] = pk_mix(light, dark, (u32)(i * 256 / length));
    for (int y = 0; y < card->h; y++) {
        u32 *out = pk_to + y * card->w;
        const u32 *from = run + 2 * y;
        int x = 0;
        for (; x + 4 <= card->w; x += 4) *(pk_four *)(out + x) = *(const pk_four *)(from + x);
        for (; x < card->w; x++) out[x] = from[x];
    }
}

/* One of six patterns, so that neighbors without art don't look alike. */
static void pk_motif(const struct pk_card *card, u32 seed, u32 bright) {
    int w = card->w, h = card->h;
    u32 kind = seed % 6U, turn = seed >> 8;
    if (kind == 0U) { /* a sun setting into stripes */
        int cx = w / 2 + (int)(turn % 61U) - 30, cy = h * 46 / 100;
        pk_disc(cx, cy, w * 30 / 100, bright, 210U);
        for (int i = 0; i < 6; i++)
            pk_fill(0, cy + 14 + i * 22, w, cy + 14 + i * 22 + 4 + i * 2,
                    card->px[(cy + 14 + i * 22 < h ? cy + 14 + i * 22 : h - 1) * w], 256U);
    } else if (kind == 1U) { /* rings from a corner */
        int cx = turn & 1U ? w : 0, cy = turn & 2U ? h : 0;
        for (int i = 0; i < 6; i++)
            pk_ring(cx, cy, 70 + i * 70, 100 + i * 70, bright, 150U - (u32)i * 18U);
    } else if (kind == 2U) { /* slanted bands */
        for (int y = 0; y < h; y++)
            for (int i = -6; i < 12; i++) {
                int x = i * 96 + (turn & 1U ? y : h - y) * 3 / 4 + (int)(turn % 80U) - 160;
                pk_fill(x, y, x + 34, y + 1, bright, 92U);
            }
    } else if (kind == 3U) { /* dots, and one large one */
        for (int y = 24; y < h; y += 34)
            for (int x = 24; x < w; x += 34) pk_disc(x, y, 3 + (x + y) % 68 / 17, bright, 120U);
        pk_disc(w * (turn & 1U ? 72 : 28) / 100, h * 34 / 100, w / 5, bright, 225U);
    } else if (kind == 4U) { /* hills under a moon */
        pk_disc(w * (25 + (int)(turn % 50U)) / 100, h * 24 / 100, w / 9, bright, 235U);
        for (int layer = 0; layer < 3; layer++)
            for (int x = 0; x < w; x++) {
                int at = (int)((u32)(x * (3 + layer) + (int)(turn % 997U) + layer * 331) & 1023U);
                int y = h * (58 + layer * 13) / 100 + xmb_sine[at] * (26 - layer * 6) / 32767;
                pk_fill(x, y, x + 1, h, bright, 66U + (u32)layer * 40U);
            }
    } else { /* waves */
        for (int i = 0; i < 9; i++)
            for (int x = 0; x < w; x++) {
                int at = (int)((u32)(x * 4 + i * 71 + (int)(turn % 997U)) & 1023U);
                int y = i * 46 + 10 + xmb_sine[at] * 18 / 32767;
                pk_fill(x, y, x + 1, y + 12, bright, 40U + (u32)i * 12U);
            }
    }
}

static u32 pk_letter_code(u32 c) { return c >= 'a' && c <= 'z' ? c - 32U : c; }

/* Up to two first letters, without "The". */
static void pk_initials(const char *name, char out[3]) {
    u32 count = 0U;
    const char *at = name;
    if ((at[0] == 'T' || at[0] == 't') && (at[1] == 'h' || at[1] == 'H') &&
        (at[2] == 'e' || at[2] == 'E') && at[3] == ' ' && at[4])
        at += 4;
    for (int start = 1; *at && count < 2U; at++) {
        u32 c = (u8)*at;
        int letter = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
        if (start && letter) out[count++] = (char)pk_letter_code(c);
        start = c == ' ' || c == '-' || c == '_';
    }
    if (!count) out[count++] = '?';
    out[count] = 0;
}

/* A card for anything that has no picture: its pattern, its letters. */
static void pk_poster(struct pk_card *card, const char *name, const char *tag) {
    u64 hash = pk_hash(14695981039346656037UL, name);
    const u32 *pair = pk_pairs[(u32)(hash >> 40) % PK_PAIRS];
    char letters[3];
    pk_card_start(card, KSQUARE, KSQUARE);
    pk_ground(card, pair[0], pair[1]);
    pk_motif(card, (u32)hash, pair[1]);
    pk_initials(name, letters);
    int width = pk_width(&pk_big, letters) * 6;
    int pen = (card->w - width) / 2, top = card->h / 2 - (pk_big.ascent * 55 / 100 + 2) * 6;
    for (u32 i = 0U; letters[i]; i++) {
        const struct xmb_glyph *g = pk_glyph(&pk_big, (u8)letters[i]);
        pk_shape(pen + g->left * 6, top + g->top * 6, pk_big.bits + g->at, g->width, g->height,
                 g->width * 6, g->height * 6, 0xffffffU, 6 * 256,
                 pk_mix(pair[0], 0U, 150U), 5);
        pen += g->advance * 6;
    }
    if (tag && tag[0]) {
        int wide = pk_width(&pk_small, tag) + 28;
        pk_box((card->w - wide) / 2, card->h - 48, wide, 30, 15, pk_mix(pair[0], 0U, 140U), 230U);
        (void)pk_text(&pk_small, (card->w - wide) / 2 + 14, card->h - 33, tag, KINK, wide, 256);
    }
    card->tint = pair[0];
}

/* A system: its name as large as the card takes, and how many games. */
static void pk_system(struct pk_card *card, const char *name, u32 count) {
    u64 hash = pk_hash(14695981039346656037UL, name);
    const u32 *pair = pk_pairs[(u32)(hash >> 40) % PK_PAIRS];
    char number[12];
    int scale = 5 * 256;
    pk_card_start(card, 420, 312);
    pk_ground(card, pair[0], pair[1]);
    pk_motif(card, (u32)hash, pair[1]);
    pk_fill(0, 0, card->w, card->h, pair[0], 80U); /* the name stands clear of it */
    int width = pk_width(&pk_big, name);
    if (width * 5 > 370) scale = 370 * 256 / width;
    if (scale < 2 * 256) scale = 2 * 256;
    pk_centre(&pk_big, card->w / 2 + 4, card->h / 2 + 5, name, pk_mix(pair[0], 0U, 150U), 390,
              scale);
    pk_centre(&pk_big, card->w / 2, card->h / 2, name, 0xffffffU, 390, scale);
    if (count) {
        (void)append_number(number, 0U, count);
        int wide = pk_width(&pk_mid, number) + 56;
        pk_box(card->w - wide - 16, card->h - 52, wide, 36, 18, pk_mix(pair[0], 0U, 140U), 230U);
        pk_mask(card->w - wide - 4, card->h - 46, xmb_icons_half + XI_GAME * 1024,
                XMB_ICON_SIZE / 2, XMB_ICON_SIZE / 2, 24, 24, KINK, 256U, 256);
        (void)pk_text(&pk_mid, card->w - wide + 26, card->h - 34, number, KINK, wide, 256);
    }
    card->tint = pair[0];
}

/* A row of the menu: a large emblem. */
static void pk_emblem(struct pk_card *card, u32 icon, u32 hue) {
    const u32 *pair = pk_pairs[hue];
    const u8 *mask = xmb_icons + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE);
    pk_card_start(card, KSQUARE, KSQUARE);
    pk_ground(card, pair[0], pair[1]);
    pk_disc(card->w * 80 / 100, card->h * 8 / 100, 150, pair[1], 40U);
    pk_disc(card->w * 6 / 100, card->h * 100 / 100, 118, pair[1], 30U);
    pk_disc(card->w / 2, card->h / 2, 124, pk_mix(pair[0], 0U, 90U), 120U);
    pk_ring(card->w / 2, card->h / 2, 124, 129, pair[1], 170U);
    pk_shape(card->w / 2 - 96, card->h / 2 - 96, mask, XMB_ICON_SIZE, XMB_ICON_SIZE, 192, 192,
             0xffffffU, 600, pk_mix(pair[0], 0U, 160U), 6);
    card->tint = pair[0];
}

/* A setting or a fact: its value, large, under a small emblem. */
static void pk_setting(struct pk_card *card, u32 icon, u32 hue, const char *value, int changes) {
    const u32 *pair = pk_pairs[hue];
    char words[64];
    const char *text = pk_title(value, words, sizeof(words));
    pk_card_start(card, 420, 312);
    pk_ground(card, pair[0], pair[1]);
    pk_disc(card->w / 2, 84, 46, pk_mix(pair[0], 0U, 90U), 150U);
    pk_mask(card->w / 2 - 32, 52, xmb_icons + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE),
            XMB_ICON_SIZE, XMB_ICON_SIZE, 64, 64, pair[1], 256U, 256);
    pk_centre(&pk_big, card->w / 2, 206, text, 0xffffffU, changes ? 300 : 380, 2 * 256);
    if (changes) {
        (void)pk_text(&pk_big, 24, 206, "<", pair[1], 60, 2 * 256);
        (void)pk_text(&pk_big, card->w - 24 - pk_width(&pk_big, ">") * 2, 206, ">", pair[1], 60,
                      2 * 256);
    }
    card->tint = pair[0];
}

/* A game's own picture, as large as the row takes it. */
static void pk_picture(struct pk_card *card, u32 width, u32 height) {
    u32 sum_r = 0U, sum_g = 0U, sum_b = 0U, seen = 0U;
    int w = KMAX_W, h = (int)(height * KMAX_W / width);
    if (h > KMAX_H) h = KMAX_H, w = (int)(width * KMAX_H / height);
    art_draw(pk_blocks_px, width, pk_blocks, width, height);
    for (u32 i = 0U; i < width * height; i += 37U) {
        u32 tone = pk_blocks_px[i];
        sum_r += tone >> 16 & 255U, sum_g += tone >> 8 & 255U, sum_b += tone & 255U, seen++;
    }
    pk_card_start(card, w, h);
    u32 step_x = (width << 16) / (u32)w, step_y = (height << 16) / (u32)h;
    for (int y = 0; y < h; y++) {
        int v = (int)((u32)y * step_y + step_y / 2U) - 32768;
        if (v < 0) v = 0;
        u32 sy = (u32)v >> 16, fy = (u32)v >> 8 & 255U;
        const u32 *upper = pk_blocks_px + sy * width;
        const u32 *lower = sy + 1U < height ? upper + width : upper;
        for (int x = 0; x < w; x++) {
            int u = (int)((u32)x * step_x + step_x / 2U) - 32768;
            if (u < 0) u = 0;
            u32 sx = (u32)u >> 16, fx = (u32)u >> 8 & 255U;
            u32 next = sx + 1U < width ? sx + 1U : sx;
            card->px[y * w + x] = pk_mix(pk_mix(upper[sx], upper[next], fx),
                                         pk_mix(lower[sx], lower[next], fx), fy);
        }
    }
    u32 mean = seen ? (sum_r / seen) << 16 | (sum_g / seen) << 8 | sum_b / seen : 0x304050U;
    card->tint = pk_mix(mean, 0U, 40U);
}

/* ---- the cards in memory ---- */

static int pk_pictures_on(void) {
    return pictures_installed && pictures_mode < PICTURES_OFF && !menu_dim_level && !saver;
}

static int pk_has_none(u32 item) {
    for (u32 i = 0U; i < pk_none_count; i++)
        if (pk_none[i] == item) return 1;
    return 0;
}

static struct pk_card *pk_find(u64 key) {
    for (u32 i = 0U; i < KSLOTS; i++)
        if (pk_card[i].key == key) {
            pk_card[i].age = ++pk_age;
            return &pk_card[i];
        }
    return 0;
}

/* The slot used longest ago, never the one still being faded from. */
static struct pk_card *pk_take(u64 key) {
    struct pk_card *card = 0;
    for (u32 i = 0U; i < KSLOTS; i++)
        if (&pk_card[i] != pk.old && (!card || pk_card[i].age < card->age)) card = &pk_card[i];
    card->key = key, card->age = ++pk_age;
    return card;
}

/* A picture's card is known by the game alone. */
static u64 pk_picture_key(u32 item) {
    const char *name = item_name(item);
    return pk_hash(0x517cc1b727220a95UL ^ item, name) | 1U;
}

/* The card of an item: made now if it is not in memory. A game whose picture
 * is not read yet gets the drawn card, and pk_wanted says so. */
static struct pk_card *pk_card_of(u32 item) {
    const char *name = item_name(item), *value;
    int changes = 0;
    struct pk_card *card;
    char words[128];
    if (item < ITEM_MEDIA && pk_pictures_on()) {
        card = pk_find(pk_picture_key(item));
        if (card) return card;
        if (!pk_has_none(item)) pk_wanted = 1;
    }
    value = pk_value(item, &changes);
    u64 key = pk_hash(pk_hash(0x9e3779b97f4a7c15UL ^ item, name), value) | 1U;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
        key ^= (u64)catalog_system_entry_count(item & ITEM_INDEX) << 20;
    card = pk_find(key);
    if (card) return card;
    card = pk_take(key);
    u32 *to = pk_to;
    int w = pk_w, y0 = pk_y0, y1 = pk_y1;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        pk_system(card, pk_name(item, words, sizeof(words)),
                  catalog_system_entry_count(item & ITEM_INDEX));
    } else if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 node = item & ITEM_INDEX;
        u32 icon = menu_node[node].app && !menu_node[node].key ? XI_APP
                                                               : pk_key_icon(menu_node[node].key);
        if (value) pk_setting(card, icon, pk_node_hue(node), value, changes);
        else pk_emblem(card, icon, pk_node_hue(node));
    } else if (item >= ITEM_CATEGORY) {
        const char *title = pk_name(item, words, sizeof(words));
        pk_poster(card, title, "");
    } else {
        const char *title = pk_name(item, words, sizeof(words));
        char of[32];
        const char *tag = item < ITEM_MEDIA
                              ? look_system_name(catalog_system_name(catalog_entry_system(item)),
                                                 of, sizeof(of))
                              : "";
        pk_poster(card, title, tag);
    }
    pk_into(to, w, y0, y1);
    return card;
}

/* ---- composing the screen ---- */

/* A card at a size of its own, into the strip. The columns to read are worked
 * out once, and only the two ends of a line are looked at pixel by pixel. */
static void pk_place(const struct pk_card *card, int cx, int cy, int w, int h, u32 alpha) {
    static u16 column_of[KW];
    int x = cx - w / 2, y = cy - h / 2;
    int r = KRADIUS * w / (card->w > 0 ? card->w : 1);
    int from_x = x < 0 ? -x : 0, to_x = x + w > KW ? KW - x : w;
    u32 step_x, step_y;
    int half;
    if (w < 8 || h < 8 || !alpha || to_x <= from_x || y >= pk_y1 || y + h <= pk_y0) return;
    step_x = ((u32)card->w << 16) / (u32)w;
    step_y = ((u32)card->h << 16) / (u32)h;
    half = w * 4 < card->w * 3; /* small: four of its pixels make one */
    for (int column = from_x; column < to_x; column++)
        column_of[column - from_x] = (u16)(((u32)column * step_x + step_x / 2U) >> 16);
    for (int row = y < pk_y0 ? pk_y0 - y : 0; row < h && y + row < pk_y1; row++) {
        u32 sy = ((u32)row * step_y + step_y / 2U) >> 16;
        const u32 *from = card->px + sy * (u32)card->w;
        const u32 *under = sy + 1U < (u32)card->h ? from + card->w : from;
        u32 *out = pk_to + (y + row - pk_y0) * KW;
        int in = pk_inset(row, h, r), whole = (in + 7) >> 3, cover = whole * 8 - in;
        int first = whole > from_x ? whole : from_x;
        int end = w - whole < to_x ? w - whole : to_x;
        const u16 *pick = column_of + (first - from_x);
        u32 *to = out + x + first;
        int n = end - first;
        if (n <= 0) continue;
        if (cover) { /* the softened pixel at each end */
            int ends[2] = {whole - 1, w - whole};
            for (int i = 0; i < 2; i++)
                if (ends[i] >= from_x && ends[i] < to_x)
                    out[x + ends[i]] = pk_mix(out[x + ends[i]], from[column_of[ends[i] - from_x]],
                                              alpha * (u32)cover >> 3);
        }
        if (w == card->w) {
            const u32 *source = from + first;
            if (alpha >= 256U) {
                for (; n >= 4; n -= 4, to += 4, source += 4)
                    *(pk_four *)to = *(const pk_four *)source;
                while (n-- > 0) *to++ = *source++;
            } else {
                for (; n > 0; n--, to++) *to = pk_mix(*to, *source++, alpha);
            }
        } else if (half) {
            u32 last = (u32)card->w - 1U;
            for (; n > 0; n--, to++) {
                u32 sx = *pick++, next = sx < last ? sx + 1U : sx;
                u32 a = ((from[sx] & 0xfefefeU) >> 1) + ((from[next] & 0xfefefeU) >> 1);
                u32 b = ((under[sx] & 0xfefefeU) >> 1) + ((under[next] & 0xfefefeU) >> 1);
                u32 tone = ((a & 0xfefefeU) >> 1) + ((b & 0xfefefeU) >> 1);
                *to = alpha >= 256U ? tone : pk_mix(*to, tone, alpha);
            }
        } else if (alpha >= 256U) {
            while (n-- > 0) *to++ = from[*pick++];
        } else {
            for (; n > 0; n--, to++) *to = pk_mix(*to, from[*pick++], alpha);
        }
    }
}

/* A rounded box of which only the part outside a hole is drawn: nothing is
 * laid under a card that will cover it. */
static void pk_around(int x, int y, int w, int h, int r, u32 tone, u32 share,
                      int left, int top, int right, int bottom) {
    for (int row = y < pk_y0 ? pk_y0 - y : 0; row < h && y + row < pk_y1; row++) {
        int in = (pk_inset(row, h, r) + 4) >> 3, at = y + row;
        if (at >= top && at < bottom) {
            pk_fill(x + in, at, left, at + 1, tone, share);
            pk_fill(right, at, x + w - in, at + 1, tone, share);
        } else {
            pk_fill(x + in, at, x + w - in, at + 1, tone, share);
        }
    }
}

/* The shadow under a card, and the white edge round the chosen one. A card
 * that is still fading in covers nothing, so then all of both is drawn. */
static void pk_frame(int cx, int cy, int w, int h, u32 ring, u32 alpha) {
    int r = KRADIUS * w / KSQUARE;
    int x = cx - w / 2, y = cy - h / 2;
    int hole = alpha >= 256U ? r + 2 : w;
    int left = x + 2, right = x + w - 2, top = y + hole, bottom = y + h - hole;
    pk_around(x - 2, y + 12, w + 4, h + 4, r + 4, 0U, 80U * alpha >> 8, left, top, right,
              bottom);
    if (ring)
        pk_around(x - 5, y - 5, w + 10, h + 10, r + 5, 0xffffffU, ring, left, top, right,
                  bottom);
}

/* Where a card stands, `at` 1/256 cards from the middle: its middle across and
 * how large it is of its own size, in 1/256. */
static void pk_stand(int at, int *cx, int *size) {
    int far = at < 0 ? -at : at;
    if (far <= 256) {
        *cx = KW / 2 + at * 304 / 256;
        *size = 256 - far * 118 / 256;
    } else {
        *cx = KW / 2 + (at < 0 ? -1 : 1) * (304 + (far - 256) * 190 / 256);
        *size = 138 - (far - 256) * 26 / 256;
    }
}

static int pk_favorite(u32 index) {
    if (view == VIEW_ADD) return add_row_is_member(index);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(index));
}

/* How far the movement under way has come, 0 to 256, fast at first. */
static int pk_progress(u64 now) {
    u64 gone;
    int left;
    if (pk.kind == PK_REST || !pk.length) return 256;
    gone = now > pk.started ? now - pk.started : 0U;
    if (gone >= pk.length) return 256;
    left = 256 - (int)(gone * 256U / pk.length);
    return 256 - (left * left / 256) * left / 256;
}

struct pk_shot {
    struct pk_card *card;
    int cx, cy, w, h;
    u32 alpha, ring, dim;
};
#define PK_SHOTS 7

/* The cards of this frame, back to front, made before any strip is drawn. */
static int pk_cards_now(int done, struct pk_shot *shot, int *star_x, int *star_y) {
    u32 count = current_count(), shots = 0U;
    int offset = pk.kind == PK_SLIDE ? pk.offset * (256 - done) / 256 : 0;
    *star_x = -1;
    if (!count || selection >= count) return 0;
    /* The card left behind: it grows away going in, and shrinks going back. */
    if (pk.old && done < 256 && (pk.kind == PK_ENTER || pk.kind == PK_BACK ||
                                 pk.kind == PK_FADE)) {
        int size = pk.kind == PK_ENTER ? 256 + done / 2
                   : pk.kind == PK_BACK ? 256 - done / 2 : 256;
        struct pk_shot *s = &shot[shots++];
        s->card = pk.old, s->cx = KW / 2, s->cy = KMID;
        s->w = pk.old_w * size / 256, s->h = pk.old_h * size / 256;
        s->alpha = pk.kind == PK_FADE ? 256U : (u32)(256 - done), s->ring = 0U, s->dim = 0U;
    }
    for (int order = 0; order < 5; order++) {
        static const signed char step[5] = {-2, 2, -1, 1, 0};
        int by = step[order], at, cx, size, far;
        long row = (long)selection + by;
        struct pk_shot *s;
        if (count >= 3U) row = (long)((u32)(row + (long)count * 2) % count);
        else if (row < 0 || row >= (long)count) continue;
        at = by * 256 + offset;
        far = at < 0 ? -at : at;
        if (far >= 512 || (pk_alone && by)) continue;
        pk_stand(at, &cx, &size);
        if (cx < -150 || cx > KW + 150) continue;
        u32 item = item_on_row((u32)row);
        if (item == ITEM_NONE || !item_name(item)) continue;
        s = &shot[shots++];
        s->card = pk_card_of(item);
        s->cy = KMID, s->cx = cx, s->alpha = 256U;
        s->dim = far >= 256 ? 118U : (u32)far * 118U / 256U;
        if (view == VIEW_MENU && row_is_muted((u32)row)) s->dim = 170U;
        s->ring = far < 256 ? (u32)(256 - far) : 0U;
        if (pk.kind == PK_ENTER || pk.kind == PK_BACK) {
            /* In: the new level rises out of the card. Back: it comes down. */
            int from = pk.kind == PK_ENTER ? (by ? 200 : 140) : (by ? 320 : 356);
            size = size * (from + (256 - from) * done / 256) / 256;
            s->cx = KW / 2 + (cx - KW / 2) * (pk.kind == PK_ENTER ? 128 + done / 2
                                                                  : 384 - done / 2) / 256;
            s->alpha = (u32)(done > 192 ? 256 : 64 + done);
            s->ring = s->ring * (u32)done >> 8;
        } else if (pk.kind == PK_FADE && !by && pk.old_item == item) {
            s->alpha = (u32)done;
        }
        s->w = s->card->w * size / 256, s->h = s->card->h * size / 256;
        if (!by && !offset && done >= 256 && pk_favorite(selection))
            *star_x = s->cx + s->w / 2 - 24, *star_y = KMID - s->h / 2 + 24;
    }
    return (int)shots;
}

static void pk_dot(int x, int y, int w, int h, u32 tone) { pk_box(x, y, w, h, 0, tone, 256U); }
/* A button's letter in a white circle, then what it does. */
static int pk_hint(int x, const char *button, const char *word) {
    char words[32];
    pk_disc(x + 11, KHINT, 11, bird_key_fill(button, KINK), 235U);
    (void)pk_text(&pk_small, x + 11 - pk_width(&pk_small, button) / 2, KHINT, bird_key_mark(button), bird_key_ink(button, 0x101420U),
                  30, 256);
    bird_key_over(button, x + 11, KHINT, 22, bird_key_ink(button, 0x101420U), pk_dot);
    return pk_text(&pk_small, x + 29, KHINT, pk_title(word, words, sizeof(words)), KSOFT, 200,
                   256) + 22;
}

static void pk_footer(void) {
    const char *action = selected_action();
    int x = 18;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = pk_hint(x, "A", menu_word[WORD_REPLACE]);
        (void)pk_hint(x, "B", menu_word[WORD_KEEP]);
        return;
    }
    if (action) x = pk_hint(x, "A", action);
    if (view != VIEW_MENU || menu_page)
        x = pk_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                              selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (selected_can_be_favorite())
        x = pk_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE && x < 560)
        (void)pk_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* Where you are on the left, the place in the row and the battery on the right.
 * Something queued, or a question about it, takes the whole line. */
BAR_PUT(peacock_mark_put, pk_fill(x, y, x + 1, y + 1, colour, share))

static void pk_header(void) {
    char text[24], words[96];
    const char *title;
    int end = KW - 18;
    u32 length, count = current_count();
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        pk_box(8, 6, KW - 16, 34, 17, 0xffd24aU, 256U);
        int x = pk_text(&pk_mid, 24, 23, pk_title(head, words, sizeof(words)), 0x101420U, 240, 256);
        (void)pk_text(&pk_mid, x + 16, 23, pending_launch_name(&pending_launch), 0x101420U,
                      KW - 40 - x, 256);
        return;
    }
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 tone = charging_state == 1 ? 0x8dff9aU : battery_percent <= 15 ? 0xff8a7aU : KINK;
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        end -= pk_width(&pk_small, text);
        if (bar_battery_percent()) (void)pk_text(&pk_small, end, 23, text, tone, 80, 256);
        else end += pk_width(&pk_small, text);
        if (bar_battery_icon()) {
            pk_box(end - 32, 16, 24, 14, 3, tone, 110U);
            pk_box(end - 8, 20, 3, 6, 1, tone, 110U);
            pk_box(end - 30, 18, 20 * battery_percent / 100 + 1, 10, 2, tone, 256U);
            end -= 32;
        }
        end -= 18;
    }
    if (menu_marks & (MARK_SHOWN))
        end = draw_bar_smooth(peacock_mark_put, end + 8, 14, KINK, BAR_REGULAR) - 14;
    if (view != VIEW_CHOICES && !(view == VIEW_SEARCH && selection == SEARCH_KEYS) && count > 1U &&
        selection < count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = ' ';
        text[length++] = '/';
        text[length++] = ' ';
        length = append_number(text, length, count);
        text[length] = 0;
        end -= pk_width(&pk_small, text);
        (void)pk_text(&pk_small, end, 23, text, KSOFT, 160, 256);
        end -= 20;
    }
    title = view == VIEW_CHOICES ? item_name(choices.item)
            : view == VIEW_SEARCH ? menu_node[view_node()].label
#ifdef BIRD_GOODBYE
            : view == VIEW_MENU ? (menu_page ? menu_node[menu_page].label : LOOK_SAYS("Home"))
#else
            : view == VIEW_MENU ? (menu_page ? menu_node[menu_page].label : menu_node[MENU_NODE_HOME].label)
#endif
                                : current_sidebar_label();
    if (!title) return;
    title = view == VIEW_GAMES ? look_system_name(title, words, sizeof(words))
                               : pk_title(title, words, sizeof(words));
    (void)pk_text(&pk_mid, 18, 23, title, KINK, end - 30, 256);
}

/* The chosen card's name and what goes with it. */
static void pk_names(int done) {
    u32 count = current_count(), item, ink;
    char words[128], value_words[64];
    const char *sub = 0;
    int changes = 0;
    if (!count) {
        if (view != VIEW_MENU)
            pk_centre(&pk_big, KW / 2, KMID,
                      pk_title(menu_word[WORD_LOADING], words, sizeof(words)), KSOFT, 600, 256);
        return;
    }
    if (selection >= count) return;
    item = item_on_row(selection);
    if (item == ITEM_NONE || !item_name(item)) return;
    ink = view == VIEW_MENU && row_is_muted(selection) ? KSOFT : KINK;
    ink = pk_mix(pk.tint, ink, (u32)(pk.kind == PK_REST ? 256 : 96 + done * 160 / 256));
    pk_centre(&pk_big, KW / 2, KNAME, pk_name(item, words, sizeof(words)), ink, KW - 48, 256);
    sub = selected_note();
    if (sub) sub = pk_sentence(sub, value_words, sizeof(value_words));
    else if (!pk_value(item, &changes) && item < ITEM_MEDIA && view != VIEW_GAMES)
        sub = look_system_name(catalog_system_name(catalog_entry_system(item)), value_words,
                               sizeof(value_words));
    /* A game's details, under its name. */
    struct look_lines told;
    if (!sub && view != VIEW_ADD && look_lines(&told, in_small))
        sub = join_facts(words, sizeof(words), told.who, " - ", told.what);
    if (sub) pk_centre(&pk_small, KW / 2, KSUB, sub, KSOFT, KW - 48, 256);
}

/* The keys, ten across, and what was typed. */
static void pk_typing(void) {
    char text[SEARCH_MAX + 2U], words[128];
    u32 length = 0U;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    pk_centre(&pk_big, KW / 2, 82, text, KINK, 640, 2 * 256);
    if (search_count) {
        const char *name = item_name(item_on_row(0U));
        if (name) pk_centre(&pk_mid, KW / 2, 146, pk_name(item_on_row(0U), words, sizeof(words)),
                            KSOFT, 660, 256);
    } else {
        pk_centre(&pk_mid, KW / 2, 146,
                  menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT], KSOFT, 660, 256);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = 10 + (int)search_key_column(key) * 70, y = 186 + (int)search_key_row(key) * 62;
        int width = wide ? 140 : 70;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? pk_title(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE
                                                                             : WORD_ERASE],
                                           words, sizeof(words))
                                : letter;
        pk_box(x + 3, y + 3, width - 6, 56, 14, lit ? 0xffffffU : 0U, lit ? 256U : 90U);
        pk_centre(wide ? &pk_mid : &pk_big, x + width / 2, y + 31, word, lit ? 0x101420U : KINK,
                  width - 12, 256);
    }
}

/* A game's or a system's emulator and power: two large cards, one over the other. */
static void pk_two(void) {
    const char *note = choices_note();
    char sentence[96];
    for (u32 row = 0U; row < current_count(); row++) {
        int top = 60 + (int)row * 168, lit = row == selection;
        int fixed = !row && !choices.emulators;
        const char *value = row ? choices_power_text() : choices_core_text();
        char words[64], label[64];
        if (lit) pk_box(55, top - 5, 610, 160, 25, 0xffffffU, 256U);
        pk_box(60, top, 600, 150, 20, pk_pairs[row ? 7 : 4][0], 256U);
        (void)pk_text(&pk_mid, 88, top + 32,
                      pk_title(menu_word[row ? WORD_POWER : WORD_EMULATOR], label, sizeof(label)),
                      KSOFT, 500, 256);
        pk_centre(&pk_big, KW / 2, top + 96, pk_title(value, words, sizeof(words)),
                  fixed ? KSOFT : KINK, 440, 2 * 256);
        if (!fixed) {
            (void)pk_text(&pk_big, 84, top + 96, "<", KINK, 60, 2 * 256);
            (void)pk_text(&pk_big, 606, top + 96, ">", KINK, 60, 2 * 256);
        }
    }
    if (note) pk_centre(&pk_small, KW / 2, 412, pk_sentence(note, sentence, sizeof(sentence)), KSOFT,
                        660, 256);
}

/* The strip is separate from the framebuffer. Keep every volatile
 * 64-bit store in order, while loading a group without a branch per pair. */
static __attribute__((noinline)) void pk_flush_strip(int top) {
    volatile u64 *to = (volatile u64 *)(fb + (u64)top * RG34XX_FB_STRIDE);
    const u64 *from = (const u64 *)pk_strip;
    _Static_assert((KSTRIP * KW / 2U) % 8U == 0U, "whole strip groups");
    for (u32 n = KSTRIP * KW / 2U; n; n -= 8U, from += 8, to += 8) {
        u64 a = from[0], b = from[1], c = from[2], d = from[3];
        u64 e = from[4], f = from[5], g = from[6], h = from[7];
        to[0] = a; to[1] = b; to[2] = c; to[3] = d;
        to[4] = e; to[5] = f; to[6] = g; to[7] = h;
    }
}

/* One frame at `now`, strip by strip: ground, cards, words. */
static void pk_draw(u64 now) {
    struct pk_shot shot[PK_SHOTS];
    int done = pk_progress(now), shots = 0, star_x = -1, star_y = 0;
    int typing = view == VIEW_SEARCH && selection == SEARCH_KEYS;
    int cards = view != VIEW_CHOICES && !typing;
    u32 tint = pk.tint ? pk.tint : 0x1a2436U;
    pk_wanted = 0;
    if (cards) {
        shots = pk_cards_now(done, shot, &star_x, &star_y);
        for (int i = 0; i < shots; i++)
            if (shot[i].ring >= 128U) pk.tint = shot[i].card->tint;
    } else {
        pk.tint = 0x1c2c48U;
    }
    if (pk.tint) tint = done >= 256 ? pk.tint : pk_mix(pk.tint_from ? pk.tint_from : pk.tint,
                                                       pk.tint, (u32)done);
    u32 high = pk_mix(tint, 0x05070cU, 96U), low = pk_mix(tint, 0x05070cU, 212U);
    for (int top = 0; top < KH; top += KSTRIP) {
        pk_into(pk_strip, KW, top, top + KSTRIP);
        for (int y = top; y < top + KSTRIP; y++) {
            u32 tone = pk_mix(high, low, (u32)(y * 256 / KH));
            pk_line(pk_strip + (y - top) * KW, KW, tone, 256U);
        }
        if (cards) {
            for (int i = 0; i < shots; i++) {
                const struct pk_shot *s = &shot[i];
                if (s->card == pk.old && !s->ring && !i)
                    pk_place(s->card, s->cx, s->cy, s->w, s->h, s->alpha);
                else {
                    pk_frame(s->cx, s->cy, s->w, s->h, s->ring * s->alpha >> 8, s->alpha);
                    pk_place(s->card, s->cx, s->cy, s->w, s->h, s->alpha);
                    if (s->dim)
                        pk_box(s->cx - s->w / 2, s->cy - s->h / 2, s->w, s->h,
                               KRADIUS * s->w / KSQUARE, low, s->dim);
                }
            }
            if (star_x >= 0 && top < star_y + 24 && top + KSTRIP > star_y - 24) {
                pk_disc(star_x, star_y, 18, 0x101420U, 220U);
                pk_mask(star_x - 13, star_y - 13, xmb_icons_half + XI_STAR * 1024,
                        XMB_ICON_SIZE / 2, XMB_ICON_SIZE / 2, 26, 26, 0xffd24aU, 256U, 256);
            }
        }
        if (top + KSTRIP > KTOP && top < KHINT) {
            if (typing) pk_typing();
            else if (view == VIEW_CHOICES) pk_two();
        }
        if (cards && top + KSTRIP > KMID - 24 && (top + KSTRIP > KNAME - 30 || !current_count()))
            pk_names(done);
        if (top < KTOP) pk_header();
        if (top + KSTRIP > KHINT - 16) pk_footer();
        pk_flush_strip(top);
    }
    BIRD_PROFILE_RECTANGLE(0, 0, KW, KH);
    framebuffer_barrier();
}

/* ---- what changed ---- */

static int pk_depth(void) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    int depth = 0;
    for (u32 at = node; at; at = menu_parent(at)) depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION || view == VIEW_ADD ||
        view == VIEW_CHOICES)
        depth++;
    return depth;
}

/* Built with -DLOOK_ANIMATE_AFTER_APPS, every press cuts until applications are ready. */
static int pk_may_move(void) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    return look_may_animate();
#else
    return 1;
#endif
}

/* A press or a new state: what moves from here, then the first frame of it. */
static void pk_show(void) {
    u64 now = boot_ms();
    u32 place = view_code(), count = current_count();
    int depth = pk_depth(), done = pk_progress(now);
    u8 kind = pk.kind;
    u32 length = 0U;
    int offset = 0;
    if (!pk.valid) {
        kind = PK_REST;
    } else if (place != pk.place) {
        kind = depth < pk.depth ? PK_BACK : PK_ENTER;
        length = PK_LEVEL_MS;
    } else if (selection != pk.selection && count == pk.count && count > 1U) {
        long by = (long)selection - (long)pk.selection;
        if (by > (long)count / 2) by -= (long)count;
        else if (by < -(long)count / 2) by += (long)count;
        kind = PK_SLIDE, length = PK_SLIDE_MS;
        /* From where the row stands now, so quick presses chain. */
        offset = pk.kind == PK_SLIDE ? pk.offset * (256 - done) / 256 : 0;
        offset += by > 0 ? 256 : -256;
        if (offset > 256) offset = 256;
        if (offset < -256) offset = -256;
    } else {
        /* The same place: a value, a battery step, the card arriving. A
         * movement under way goes on. */
        if (done >= 256) pk.kind = PK_REST, pk.old = 0;
        pk.count = count, pk.selection = selection;
        pk_rest_ms = now + PK_REST_MS;
        pk_draw(now);
        return;
    }
    if (!pk_may_move()) length = 0U;
    pk.old = 0;
    if ((kind == PK_ENTER || kind == PK_BACK) && length && pk.old_item != ITEM_NONE) {
        /* The card that was chosen, if it is still in memory. */
        for (u32 i = 0U; i < KSLOTS; i++)
            if (pk_card[i].key == pk.shown_key) pk.old = &pk_card[i];
        if (pk.old) pk.old_w = pk.old->w, pk.old_h = pk.old->h;
    }
    pk.tint_from = pk.tint;
    pk.kind = length ? kind : PK_REST;
    pk.length = length;
    pk.offset = offset;
    /* The first frame is already a step along. */
    pk.started = now > PK_FRAME_MS ? now - PK_FRAME_MS : 0U;
    pk.place = place, pk.selection = selection, pk.count = count, pk.depth = depth;
    pk.valid = 1;
    pk_rest_ms = now + PK_REST_MS;
    pk_next_ms = now + PK_FRAME_MS;
    /* The very first frame carries the chosen card alone, so that the menu is
     * there sooner; the neighbors follow in the next turn of the loop. */
    if (pk.first) pk.first = 0, pk_alone = 1;
    if (length) {
        u32 waited = 0U;
        (void)sys_ioctl(fb_fd, PK_VSYNC, &waited);
    }
    pk_draw(now);
}

/* The chosen card's key, to find it again when its level is left. */
static void pk_remember(void) {
    u32 count = current_count();
    u32 item = count && selection < count ? item_on_row(selection) : ITEM_NONE;
    pk.old_item = item;
    pk.shown_key = 0U;
    if (item == ITEM_NONE || !item_name(item) || view == VIEW_CHOICES) return;
    pk.shown_key = pk_card_of(item)->key;
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    pk_show();
    pk_remember();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work, so there is nothing to
 * draw here then. Before that, the ground and the name. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    pk.valid = 0, pk.kind = PK_REST, pk.first = 1;
    if (input_fd >= 0) return 1;
    for (int top = 0; top < KH; top += KSTRIP) {
        pk_into(pk_strip, KW, top, top + KSTRIP);
        pk_fill(0, top, KW, top + KSTRIP, 0x0e1a2cU, 256U);
#ifdef BIRD_GOODBYE
        pk_centre(&pk_big, KW / 2, KMID, LOOK_SAYS("Home"), KINK, 600, 2 * 256);
#else
        pk_centre(&pk_big, KW / 2, KMID, menu_node[MENU_NODE_HOME].label, KINK, 600, 2 * 256);
#endif
        pk_flush_strip(top);
    }
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

/* A and B do what they always do. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

/* The row lies across the screen: Left and Right go along it, one card each.
 * On a setting they change it, as everywhere. */
static int look_move(u32 code, int *direction, u32 *steps) {
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT) return 0;
    if (view == VIEW_MENU && selection < menu_row_count && selected_kind() == MENU_KIND_SETTING)
        return 0;
    *direction = code == BTN_DPAD_LEFT ? -1 : 1;
    *steps = 1U;
    return 1;
}

static void look_input(void) {}

static int pk_may_read(void) {
    return pk.valid && pk_wanted && pk.kind == PK_REST && look_may_animate() &&
           pk_pictures_on() && view != VIEW_CHOICES;
}

/* The chosen game's details are read at rest, like its picture. */
static int pk_may_tell(void) {
    return pk.valid && pk.kind == PK_REST && look_may_animate() && view != VIEW_CHOICES &&
           look_about_due();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due;
#ifdef LOOK_ANIMATE_AFTER_APPS
    timeout_ms = look_hold_timeout(now, timeout_ms);
#endif
    if (pk_alone) return 0U;
    if (pk.kind != PK_REST) due = pk_next_ms;
    else if (pk_may_read() || pk_may_tell()) due = pk_rest_ms;
    else return timeout_ms;
    due = due > now ? due - now : 0U;
    return due < timeout_ms ? due : timeout_ms;
}

/* One picture: the chosen card's first, then its neighbors'. One at a time, so
 * that the buttons are looked at between two reads. */
static void pk_read_one(u64 now) {
    static const signed char step[5] = {0, 1, -1, 2, -2};
    u32 count = current_count();
    for (int i = 0; count && i < 5; i++) {
        long row = (long)selection + step[i];
        u32 width, height;
        if (count >= 5U) row = (long)((u32)(row + (long)count * 2) % count);
        else if (row < 0 || row >= (long)count) continue;
        u32 item = item_on_row((u32)row);
        if (item >= ITEM_MEDIA || !item_name(item) || pk_has_none(item) ||
            pk_find(pk_picture_key(item)))
            continue;
        if (!look_read_picture(item, 0, pk_blocks, &width, &height)) {
            pk_none[pk_none_at] = item;
            pk_none_at = (pk_none_at + 1U) % PK_NONE_KEPT;
            if (pk_none_count < PK_NONE_KEPT) pk_none_count++;
            return;
        }
        /* The chosen one fades in over its drawn card. */
        struct pk_card *drawn = step[i] ? 0 : pk_card_of(item);
        pk.old = drawn;
        struct pk_card *card = pk_take(pk_picture_key(item));
        pk_picture(card, width, height);
        if (step[i] > 1 || step[i] < -1) return; /* not on the screen */
        if (drawn && PK_FADE_MS && pk_may_move()) {
            pk.old_w = drawn->w, pk.old_h = drawn->h, pk.old_item = item;
            pk.kind = PK_FADE, pk.length = PK_FADE_MS, pk.started = now;
            pk.tint_from = pk.tint;
            pk_next_ms = now;
        } else {
            pk.old = 0;
            pk_draw(now);
            pk_remember();
        }
        return;
    }
    pk_wanted = 0;
}

static void look_service(void) {
    u64 now = boot_ms();
#ifdef LOOK_ANIMATE_AFTER_APPS
    (void)look_hold_over(now);
#endif
    if (pk_alone) {
        pk_alone = 0;
        pk_draw(now);
        return;
    }
    if (pk.kind != PK_REST) {
        if (now < pk_next_ms) return;
        pk_next_ms = now + PK_FRAME_MS;
        if (pk_progress(now) >= 256) {
            pk.kind = PK_REST, pk.old = 0;
            pk_draw(now);
            pk_remember();
            return;
        }
        u32 waited = 0U;
        (void)sys_ioctl(fb_fd, PK_VSYNC, &waited);
        pk_draw(now);
        return;
    }
    if (pk_may_tell() && now >= pk_rest_ms) {
        look_read_about();
        pk_draw(now);
        pk_remember();
        return;
    }
    if (pk_may_read() && now >= pk_rest_ms) pk_read_one(now);
}

/* For counting a frame's cost (tools/look/film.c): every card made anew, and one
 * frame of a slide with the cards at hand. */
static void pk_rebuild(void) {
    for (u32 i = 0U; i < KSLOTS; i++) pk_card[i].key = 0U;
    pk_draw(boot_ms());
}
static void pk_compose_moving(void) {
    u64 now = boot_ms();
    pk.kind = PK_SLIDE, pk.length = 1000U, pk.offset = 256, pk.started = now - 100U;
    pk_draw(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void pk_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        pk_fill(x0 + in, y, (x0 + in) + (x1 - x0 - 2 * in), (y) + (1), tone, 256U);
    }
}

/* A small stack of large cards: the chosen one stands wider and brighter than the rest. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 22;
    pk_to = (u32 *)(void *)fb, pk_w = 720, pk_y0 = 0, pk_y1 = 480;
    pk_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x3a4058U);
    pk_slab(x0, top, x1, bottom, r, 0x12141eU);

    (void)pk_text(&pk_big, x0 + 26, top + 30, v->title, KINK, 220, 256);
    if (v->battery[0])
        (void)pk_text(&pk_small, x1 - 26 - pk_width(&pk_small, v->battery), top + 30, v->battery, KSOFT, 90, 256);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0x12141eU : KINK;
        static const u32 hue[QUICK_ROWS] = {0x9a3048U, 0x1f6e62U, 0x8c5c14U, 0x2c4e92U, 0x5c3a86U, 0x4f6d7aU};
        pk_slab(lit ? x0 + 8 : x0 + 26, mid - 21, lit ? x1 - 8 : x1 - 26, mid + 21, 14, lit ? KINK : hue[row]);
        if (lit) pk_slab(x0 + 18, mid - 13, x0 + 28, mid + 13, 5, hue[row]);
        if (row == v->light) {
            (void)pk_text(&pk_mid, end - 10, mid, ">", tone, 20, 256), end -= 22;
            end -= pk_width(&pk_mid, v->value);
            (void)pk_text(&pk_mid, end, mid, v->value, tone, 90, 256);
            (void)pk_text(&pk_mid, end - 20, mid, "<", tone, 20, 256), end -= 34;
        }
        (void)pk_text(&pk_mid, x0 + 44, mid, v->label[row], tone, end - x0 - 44, 256);
    }
    int x = x0 + 30, y = bottom - 24;
    x = pk_text(&pk_small, x, y, "A ", 0xffc85aU, 40, 256) + 8;
    x = pk_text(&pk_small, x, y, v->open, KSOFT, 130, 256) + 24;
    x = pk_text(&pk_small, x, y, "B ", 0xffc85aU, 40, 256) + 8;
    (void)pk_text(&pk_small, x, y, v->back, KSOFT, 130, 256);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    return at;
}
