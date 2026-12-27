/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdcube: a theme for the menu (apps/birdcube/README.md). A glass cube on
 * black turns slowly; the roots of the menu are its faces, four neighbours named
 * on the edges of the front one. Inside a root, a grid of light and big letters
 * made of small squares.
 *
 * The sway is the only thing that moves by itself, and it waits as every look's
 * does (bird-look-run.h); the start's tumble is a build switch.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what the d-pad
 * means at the top. Drawn on the processor, so it works before any graphics
 * driver. Part of bird-launcher.c. */

#include "../xmbird/assets.generated.h" /* our own icons and the M PLUS 1p letters */

#define CW 720
#define CH 480
#define CUBE_COLUMNS 3       /* the home tiles in reading order, as the menu keeps them */
#define CUBE_X 360.0f
#define CUBE_Y 222.0f
#define CUBE_HALF 108.0f     /* half the front face, in pixels */
#define CUBE_FAR 6.0f        /* the eye, in half-sides from the middle */
#define CUBE_TOP 74          /* the rows the idle cube changes */
#define CUBE_END 380
#define TEX 256
#define GLASS 128
#define CUBE_FRAME_MS 16U
#ifndef CUBE_IDLE_FRAME_MS
#define CUBE_IDLE_FRAME_MS 33U
#endif
#ifndef CUBE_SWAY_MS
#define CUBE_SWAY_MS 60000U  /* after the last press; then the cube rests. 0: still */
#endif
#ifndef CUBE_TURN_MS
#define CUBE_TURN_MS 300U
#endif
#ifndef CUBE_BURST_MS
#define CUBE_BURST_MS 1100U  /* from a face into its screen; 0: at once */
#endif
#ifndef CUBE_DIVE_FAITHFUL
#define CUBE_DIVE_FAITHFUL 0 /* 1: as the original, the rows wait for the squares */
#endif
#ifndef CUBE_BACK_MS
#define CUBE_BACK_MS 260U
#endif
#ifndef CUBE_INTRO_MS
#define CUBE_INTRO_MS 700U   /* the cube tumbles in at start, under a live menu */
#endif
#define CUBE_VSYNC 0x40044620UL

enum { CUBE_STILL, CUBE_TURN_LEFT, CUBE_TURN_RIGHT, CUBE_TURN_UP, CUBE_TURN_DOWN,
       CUBE_DIVE, CUBE_BACK, CUBE_STEP, CUBE_INTRO };

static u32 cube_back[CW * CH] __attribute__((aligned(4096)));
static u32 cube_glass[GLASS * GLASS];          /* alpha in the top byte */
static u8 cube_ink[2][TEX * TEX];              /* white: the letters of a face */
static u8 cube_dots[2][TEX * TEX];             /* coloured: its picture of squares */
static struct { u32 says; u32 tone; } cube_face[2];
static int cube_glass_made, cube_shown;
static u32 cube_anim;                          /* what is moving */
static u64 cube_anim_at, cube_input_ms, cube_next_ms, cube_sway_last;
static u32 cube_sway_ms;
static int cube_runs;                          /* the lit name is too long to stand */
static struct { u32 home, view, page, level, selection, place; } cube_was = {
    1U, 99999U, 0U, 0U, 0U, 0U};

/* ---- pixels ---- */

static inline u32 cube_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void cube_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    int right = x + w > CW ? CW : x + w, bottom = y + h > CH ? CH : y + h;
    if (share > 256U) share = 256U;
    for (int row = y < 0 ? 0 : y; row < bottom; row++)
        for (int column = x < 0 ? 0 : x; column < right; column++)
            cube_back[row * CW + column] =
                share == 256U ? tone : cube_mix(cube_back[row * CW + column], tone, share);
}

static float cube_wrap(float a) {
    const float tau = 6.2831853f;
    a -= tau * (float)(int)(a / tau);
    if (a > 3.14159265f) a -= tau;
    if (a < -3.14159265f) a += tau;
    return a;
}

/* Good to a few thousandths, which no eye sees in a turning cube. */
static float cube_sin(float a) {
    float b, y;
    a = cube_wrap(a);
    b = a < 0.0f ? -a : a;
    y = 1.2732395f * a - 0.4052847f * a * b;
    return 0.225f * (y * (y < 0.0f ? -y : y) - y) + y;
}

static float cube_cos(float a) { return cube_sin(a + 1.5707963f); }

/* 0 to 1, quick at first. */
static float cube_ease(u64 now, u32 length) {
    float left;
    if (!length || now >= cube_anim_at + length) return 1.0f;
    left = 1.0f - (float)(now - cube_anim_at) / (float)length;
    return 1.0f - left * left * left;
}

/* ---- the glass ---- */

/* A rounded, tinted pane with a bright rim: oil on water, darker in the middle. */
static void cube_make_glass(void) {
    static const u32 corner[4] = {0x284a5aU, 0x2c6448U, 0x34307eU, 0x403060U};
    if (cube_glass_made) return;
    cube_glass_made = 1;
    for (int v = 0; v < GLASS; v++)
        for (int u = 0; u < GLASS; u++) {
            int du = u < GLASS - 1 - u ? u : GLASS - 1 - u;
            int dv = v < GLASS - 1 - v ? v : GLASS - 1 - v;
            int edge = du < dv ? du : dv;
            const int round = 13;
            u32 tone = cube_mix(cube_mix(corner[0], corner[1], (u32)u * 2U),
                                cube_mix(corner[2], corner[3], (u32)u * 2U), (u32)v * 2U);
            int cx = u - GLASS / 2, cy = v - GLASS / 2;
            u32 alpha = 120U;
            int middle = (cx * cx + cy * cy) * 256 / (GLASS * GLASS / 2);
            tone = cube_mix(0x04060aU, tone, 70U + (u32)(middle > 180 ? 180 : middle));
            if (du < round && dv < round) { /* the corner */
                int a = round - du, b = round - dv, far = a * a + b * b;
                if (far > round * round) alpha = 0U;
                else if (far > (round - 3) * (round - 3)) edge = 1;
            }
            if (alpha && edge < 2) tone = 0xc8d8f0U, alpha = 190U;
            else if (alpha && edge < 7) {
                tone = cube_mix(tone, 0x8090c0U, (u32)(7 - edge) * 28U);
                alpha = 150U;
            } else if (alpha && edge >= 11 && edge < 13) tone = cube_mix(tone, 0x8898c8U, 70U);
            /* A slant of light over the upper left. */
            if (alpha && u + v > 30 && u + v < 74) tone = cube_mix(tone, 0xffffffU, 16U);
            cube_glass[v * GLASS + u] = alpha << 24 | tone;
        }
}

/* ---- what a face says ---- */

struct cube_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent;
};

static const struct cube_font cube_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT};
static const struct cube_font cube_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT};
static const struct cube_font cube_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT};

static const struct xmb_glyph *cube_glyph(const struct cube_font *font, char c) {
    u32 code = (u8)c;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U : (u32)('?' - 32)];
}

static int cube_coded(const char *text) {
    if (look_marked(text)) return 1;
    for (; *text; text++)
        if (language_byte(*text) || (u8)*text >= 0x7fU) return 1;
    return 0;
}

static int cube_width(const struct cube_font *font, const char *text) {
    int width = 0;
    if (cube_coded(text)) return (int)string_length(text) * 12;
    while (*text) width += cube_glyph(font, *text++)->advance;
    return width;
}

/* A language's own fixed-cell letters. Keep their overflow path out of
 * the ordinary proportional font painter. */
static __attribute__((noinline, cold)) int cube_coded_text(int x, int y, const char *text,
                                                      u32 tone, u32 alpha, int limit) {
    u32 fits = (u32)(limit / 12), length = (u32)string_length(text);
    u32 colour = cube_mix(0x000000U, tone, alpha);
    if (length > fits && fits >= 3U) {
        u32 prefix = fits - 3U;
        if (prefix && menu_glyphs && (u8)text[prefix - 1U] > menu_glyphs[0] &&
            (u8)text[prefix - 1U] < 0x20U) prefix--;
        draw_text_limited(x, y - 7, text, 2, colour, prefix);
        draw_text(x + (int)prefix * 12, y - 7, "...", 2, colour);
    } else draw_text_limited(x, y - 7, text, 2, colour, fits);
    return x + (int)length * 12;
}

/* Words on the screen, their middle at y. Returns where they ended. */
static int cube_text(const struct cube_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha, int limit) {
    int top = y - font->ascent * 55 / 100 - 2, end = x + limit, cut;
    if (!alpha) return x;
    if (cube_coded(text)) {
        /* A language's own letters, which only the menu's font knows. */
        return cube_coded_text(x, y, text, tone, alpha, limit);
    }
    cut = cube_width(font, text) > limit;
    if (cut) end -= 3 * cube_glyph(font, '.')->advance;
    while (*text) {
        const struct xmb_glyph *g = cube_glyph(font, *text++);
        const u8 *mask = font->bits + g->at;
        if (x + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = top + g->top + row;
            if (at < 0 || at >= CH) continue;
            for (int column = 0; column < g->width; column++) {
                u32 a = mask[row * g->width + column];
                int px = x + g->left + column;
                if (a && px >= 0 && px < CW)
                    cube_back[at * CW + px] =
                        cube_mix(cube_back[at * CW + px], tone, a * alpha >> 8);
            }
        }
        x += g->advance;
    }
    if (cut) x = cube_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

/* A language's own letters are only in the menu's font, which draws on a
 * screen: draw them out of sight and lift them into the face. The frame that
 * follows a new face is drawn whole or clears these rows first. */
static void cube_write_coded(u8 *mask, int cx, int cy, const char *text, int turn) {
    volatile u8 *display = fb;
    int width = (int)string_length(text) * 18, height = 36;
    if (width > 240) width = 240;
    for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++) cube_back[y * CW + x] = 0U;
    fb = (volatile u8 *)cube_back;
    draw_text_limited(0, 10, text, 3, 0xffffffU, (u32)(width / 18));
    fb = display;
    for (int v = 0; v < height; v++)
        for (int u = 0; u < width; u++) {
            int du = u - width / 2, dv = v - height / 2 - 3;
            int px = turn == 0 ? cx + du : turn < 0 ? cx + dv : cx - dv;
            int py = turn == 0 ? cy + dv : turn < 0 ? cy - du : cy + du;
            if (cube_back[v * CW + u] && px >= 0 && px < TEX && py >= 0 && py < TEX)
                mask[py * TEX + px] = 255U;
        }
}

/* The same letters into a face. turn: 0 upright, -1 reading upwards, 1
 * downwards. (cx, cy) is the middle of the words. */
static void cube_write(u8 *mask, int cx, int cy, const char *text, int turn) {
    int width = cube_width(&cube_big, text);
    int x = -width / 2, top = -cube_big.ascent * 55 / 100 - 2;
    if (cube_coded(text)) {
        cube_write_coded(mask, cx, cy, text, turn);
        return;
    }
    while (*text) {
        const struct xmb_glyph *g = cube_glyph(&cube_big, *text++);
        const u8 *from = cube_big.bits + g->at;
        for (int row = 0; row < g->height; row++)
            for (int column = 0; column < g->width; column++) {
                int u = x + g->left + column, v = top + g->top + row;
                int px = turn == 0 ? cx + u : turn < 0 ? cx + v : cx - v;
                int py = turn == 0 ? cy + v : turn < 0 ? cy - u : cy + u;
                u8 a = from[row * g->width + column];
                if (a && px >= 0 && px < TEX && py >= 0 && py < TEX && a > mask[py * TEX + px])
                    mask[py * TEX + px] = a;
            }
        x += g->advance;
    }
}

/* The menu's words are capitals; on a face they are written as a title. */
static const char *cube_title(const char *label, char *out, u32 size) {
    u32 length = 0U;
    int first = 1;
    if (cube_coded(label)) return label;
    for (; label[length] && length + 1U < size; length++) {
        char c = label[length];
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '-';
        out[length] = c;
    }
    out[length] = 0;
    return out;
}

static const struct cube_look {
    const char *key;
    u32 tone;
    u8 icon;
} cube_looks[] = {
    {"menu-play", 0xff6478U, XI_PLAY},        {"menu-listen", 0xffb030U, XI_LISTEN},
    {"menu-read", 0xc0e030U, XI_READ},        {"menu-watch", 0x38e0a8U, XI_WATCH},
    {"menu-create", 0x38c8ffU, XI_CREATE},    {"menu-tools", 0x8494ffU, XI_TOOLS},
    {"menu-recent", 0xc478ffU, XI_CLOCK},     {"menu-manage", 0x58e058U, XI_SLIDERS},
    {"menu-quit", 0xff7840U, XI_POWER},       {"menu-favorites", 0xffd840U, XI_STAR},
    {"menu-collections", 0x60b0ffU, XI_STACK},
};

static struct cube_look cube_look_of(u32 node) {
    struct cube_look look = {"", 0x9a8cffU, XI_APP};
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(cube_looks) / sizeof(cube_looks[0]); i++)
        if (string_starts_with(key, cube_looks[i].key)) return cube_looks[i];
    return look;
}

/* ---- the top: the home tiles, three across ---- */

static u32 cube_rows(u8 *row, u32 *muted) { return menu_page_rows(MENU_NODE_HOME, row, muted); }

/* The tile one step from here, round the end of its row or column. A tile alone
 * in its row (Quit, on a card with seven tiles) has nothing beside it, so Left
 * and Right go on to the tile before and after it in Home's order. */
static u32 cube_neighbour(u32 at, u32 count, int turn) {
    u32 column = at % CUBE_COLUMNS, row = at / CUBE_COLUMNS;
    u32 rows = (count + CUBE_COLUMNS - 1U) / CUBE_COLUMNS;
    if (!count) return 0U;
    if (turn == CUBE_TURN_LEFT || turn == CUBE_TURN_RIGHT) {
        u32 start = row * CUBE_COLUMNS, length = count - start;
        if (length > CUBE_COLUMNS) length = CUBE_COLUMNS;
        if (length == 1U) return (at + (turn == CUBE_TURN_LEFT ? count - 1U : 1U)) % count;
        return start + (column + (turn == CUBE_TURN_LEFT ? length - 1U : 1U)) % length;
    }
    row = (row + (turn == CUBE_TURN_UP ? rows - 1U : 1U)) % rows;
    at = row * CUBE_COLUMNS + column;
    return at < count ? at : count - 1U;
}

/* What a face would say: the card can change the tiles or the language under a
 * face that is already painted. */
static u32 cube_signature(const u8 *row, u32 count, u32 at) {
    u32 sum = 2166136261U;
    for (int turn = CUBE_STILL; turn <= CUBE_TURN_DOWN; turn++) {
        u32 tile = turn ? cube_neighbour(at, count, turn) : at;
        u32 node = count ? row[tile] : 0U;
        sum = (sum ^ node) * 16777619U;
        for (const char *c = menu_node[node].label; *c; c++) sum = (sum ^ (u8)*c) * 16777619U;
    }
    return sum;
}

/* A face for a root: its picture and name in the middle, its neighbours on the
 * four edges. */
static void cube_paint(u32 slot, const u8 *row, u32 count, u32 at) {
    u32 node = count ? row[at] : 0U;
    struct cube_look look = cube_look_of(node);
    u8 *ink = cube_ink[slot], *dots = cube_dots[slot];
    char title[64];
    for (u32 i = 0U; i < TEX * TEX; i += 8U)
        *(u64 *)(ink + i) = 0U, *(u64 *)(dots + i) = 0U;
    cube_face[slot].says = cube_signature(row, count, at);
    cube_face[slot].tone = look.tone;
    if (!count) return;
    /* The icon as 14 by 14 small squares. */
    for (int cy = 0; cy < 14; cy++)
        for (int cx = 0; cx < 14; cx++) {
            u32 sum = 0U;
            const u8 *icon = xmb_icons + (u32)look.icon * (XMB_ICON_SIZE * XMB_ICON_SIZE);
            for (int y = cy * XMB_ICON_SIZE / 14; y < (cy + 1) * XMB_ICON_SIZE / 14; y++)
                for (int x = cx * XMB_ICON_SIZE / 14; x < (cx + 1) * XMB_ICON_SIZE / 14; x++)
                    sum += icon[y * XMB_ICON_SIZE + x] > 127U ? 1U : 0U;
            if (sum < 8U) continue;
            for (int y = 0; y < 6; y++)
                for (int x = 0; x < 6; x++) dots[(54 + cy * 7 + y) * TEX + 79 + cx * 7 + x] = 255U;
        }
    /* Its name in its colour, so that it is not read as the neighbour below. */
    cube_write(dots, TEX / 2, 172, cube_title(menu_node[node].label, title, sizeof(title)), 0);
    for (int turn = CUBE_TURN_LEFT; turn <= CUBE_TURN_DOWN; turn++) {
        u32 other = cube_neighbour(at, count, turn);
        if (other == at) continue;
        const char *name = cube_title(menu_node[row[other]].label, title, sizeof(title));
        if (turn == CUBE_TURN_UP) cube_write(ink, TEX / 2, 27, name, 0);
        else if (turn == CUBE_TURN_DOWN) cube_write(ink, TEX / 2, TEX - 27, name, 0);
        else if (turn == CUBE_TURN_LEFT) cube_write(ink, 30, TEX / 2, name, -1);
        else cube_write(ink, TEX - 30, TEX / 2, name, 1);
    }
}

/* ---- the cube ---- */

struct cube_point { float x, y, w; };

/* A side of the cube: a corner and the two edges from it, as a face that turns
 * to the front reads upright. */
static const signed char cube_side[6][9] = {
    {-1, 1, 1, 2, 0, 0, 0, -2, 0},   /* front */
    {1, 1, 1, 0, 0, -2, 0, -2, 0},   /* right */
    {1, 1, -1, -2, 0, 0, 0, -2, 0},  /* back */
    {-1, 1, -1, 0, 0, 2, 0, -2, 0},  /* left */
    {-1, 1, -1, 2, 0, 0, 0, 0, 2},   /* top */
    {-1, -1, 1, 2, 0, 0, 0, 0, -2},  /* bottom */
};

static void cube_rotate(float *x, float *y, float *z, const float *turn) {
    float a = *x * turn[1] + *z * turn[0], b = *z * turn[1] - *x * turn[0];
    float c = *y * turn[3] - b * turn[2], d = *y * turn[2] + b * turn[3];
    *x = a, *y = c, *z = d;
}

/* Fills one side. ink, dots: what is written on it, or 0. light: 0 to 256. */
static void cube_quad(const struct cube_point *o, const struct cube_point *u,
                      const struct cube_point *v, const u8 *ink, const u8 *dots,
                      u32 tone, u32 light, u32 writing) {
    /* (u, v, 1) goes to (X, Y, W), with x = X / W. Its inverse goes back. */
    float a = u->x, b = v->x, c = o->x, d = u->y, e = v->y, f = o->y, g = u->w, h = v->w, i = o->w;
    float m0 = e * i - f * h, m1 = c * h - b * i, m2 = b * f - c * e;
    float m3 = f * g - d * i, m4 = a * i - c * g, m5 = c * d - a * f;
    float m6 = d * h - e * g, m7 = b * g - a * h, m8 = a * e - b * d;
    float px[4], py[4], top = 100000.0f, bottom = -100000.0f;
    int y0, y1;
    for (u32 n = 0U; n < 4U; n++) {
        float s = n == 1U || n == 2U ? 1.0f : 0.0f, t = n >= 2U ? 1.0f : 0.0f;
        float w = i + g * s + h * t;
        px[n] = (c + a * s + b * t) / w, py[n] = (f + d * s + e * t) / w;
        if (py[n] < top) top = py[n];
        if (py[n] > bottom) bottom = py[n];
    }
    y0 = (int)top < 0 ? 0 : (int)top;
    y1 = (int)bottom + 1 > CH ? CH : (int)bottom + 1;
    for (int y = y0; y < y1; y++) {
        float line = (float)y + 0.5f, left = 100000.0f, right = -100000.0f;
        int x, end;
        for (u32 n = 0U; n < 4U; n++) {
            u32 next = (n + 1U) & 3U;
            float from = py[n], to = py[next];
            if ((from <= line && to > line) || (to <= line && from > line)) {
                float at = px[n] + (px[next] - px[n]) * (line - from) / (to - from);
                if (at < left) left = at;
                if (at > right) right = at;
            }
        }
        x = (int)(left + 0.5f) < 0 ? 0 : (int)(left + 0.5f);
        end = (int)(right + 0.5f) > CW ? CW : (int)(right + 0.5f);
        if (x >= end) continue;
        /* Right at both ends of every eight pixels, straight in between. */
        float sx = (float)x + 0.5f;
        float un = m0 * sx + m1 * line + m2, vn = m3 * sx + m4 * line + m5;
        float wn = m6 * sx + m7 * line + m8;
        int tu = (int)(un / wn * 65535.0f), tv = (int)(vn / wn * 65535.0f);
        u32 *out = cube_back + y * CW;
        while (x < end) {
            int run = end - x < 8 ? end - x : 8;
            un += m0 * (float)run, vn += m3 * (float)run, wn += m6 * (float)run;
            int next_u = (int)(un / wn * 65535.0f), next_v = (int)(vn / wn * 65535.0f);
            int du = (next_u - tu) / run, dv = (next_v - tv) / run;
            for (int n = 0; n < run; n++, x++, tu += du, tv += dv) {
                u32 cu = tu < 0 ? 0U : tu > 65535 ? 65535U : (u32)tu;
                u32 cv = tv < 0 ? 0U : tv > 65535 ? 65535U : (u32)tv;
                u32 glass = cube_glass[(cv >> 9) * GLASS + (cu >> 9)];
                u32 alpha = (glass >> 24) * light >> 8;
                u32 pixel = out[x];
                if (!alpha) continue;
                pixel = cube_mix(pixel, glass & 0xffffffU, alpha);
                if (ink) {
                    u32 at = (cv >> 8) * TEX + (cu >> 8);
                    if (dots[at]) pixel = cube_mix(pixel, tone, dots[at] * writing >> 8);
                    if (ink[at]) pixel = cube_mix(pixel, 0xffffffU, ink[at] * writing >> 8);
                }
                out[x] = pixel;
            }
            tu = next_u, tv = next_v;
        }
    }
}

/* The cube turned by yaw and pitch, size times as big. front, side: which face
 * texture the front and one other side carry. */
static void cube_draw(float yaw, float pitch, float size, int other, u32 writing) {
    float turn[4] = {cube_sin(yaw), cube_cos(yaw), cube_sin(pitch), cube_cos(pitch)};
    float focus = CUBE_HALF * (CUBE_FAR - 1.0f) * size;
    struct cube_point point[6][3];
    u8 faces[6];
    cube_make_glass();
    for (u32 side = 0U; side < 6U; side++) {
        const signed char *q = cube_side[side];
        for (u32 edge = 0U; edge < 3U; edge++) {
            float x = (float)q[edge * 3U], y = (float)q[edge * 3U + 1U], z = (float)q[edge * 3U + 2U];
            struct cube_point *p = &point[side][edge];
            float depth;
            cube_rotate(&x, &y, &z, turn);
            /* A corner is a place; an edge is a difference of places. */
            depth = edge ? -z : CUBE_FAR - z;
            p->x = CUBE_X * depth + focus * x;
            p->y = CUBE_Y * depth - focus * y;
            p->w = depth;
        }
        {
            const struct cube_point *o = &point[side][0], *u = &point[side][1], *v = &point[side][2];
            float w1 = o->w + u->w, w3 = o->w + v->w;
            float ax = (o->x + u->x) / w1 - o->x / o->w, ay = (o->y + u->y) / w1 - o->y / o->w;
            float bx = (o->x + v->x) / w3 - o->x / o->w, by = (o->y + v->y) / w3 - o->y / o->w;
            faces[side] = ax * by - ay * bx > 0.0f;
        }
    }
    /* The far sides first, faint: the glass shows them. */
    for (u32 pass = 0U; pass < 2U; pass++)
        for (u32 side = 0U; side < 6U; side++) {
            const u8 *ink = 0, *dots = 0;
            u32 tone = 0U;
            if (faces[side] != pass) continue;
            if (pass && (side == 0U || (int)side == other)) {
                u32 slot = side ? 1U : 0U;
                ink = cube_ink[slot], dots = cube_dots[slot], tone = cube_face[slot].tone;
            }
            cube_quad(&point[side][0], &point[side][1], &point[side][2], ink, dots, tone,
                      pass ? 256U : 120U, writing);
        }
}

/* ---- letters made of small squares ---- */

static int cube_dot_width(const char *text, int cell) {
    return (int)string_length(text) * 6 * cell - cell;
}

/* One square for each dot of the menu's own letters, its top left at (x, y).
 * fly 0 to 256: the squares come in from a ring around the middle. */
static void cube_dot_text(int x, int y, const char *text, int cell, u32 tone, u32 alpha,
                          u32 limit, u32 fly) {
    u32 n = 0U;
    int size = cell - 1;
    for (u32 i = 0U; text[i] && i < limit; i++, x += 6 * cell) {
        if (language_byte(text[i])) {
            draw_character(x, y, text[i], cell, cube_mix(0U, tone, alpha));
            continue;
        }
        const struct glyph *g = find_glyph(text[i]);
        if ((u32)text[i] - 'a' < sizeof(font_mark)) /* the mark above, a row up */
            for (int column = 0; column < 5; column++)
                if (font_mark[text[i] - 'a'] >> (4 - column) & 1U)
                    cube_fill(x + column * cell, y - cell, size, size, tone, alpha);
        for (int row = 0; row < 7; row++)
            for (int column = 0; column < 5; column++) {
                int dx = x + column * cell, dy = y + row * cell;
                if (!(g->row[row] >> (4 - column) & 1U)) continue;
                if (fly < 256U) {
                    float angle = (float)(n * 137U % 628U) / 100.0f;
                    int reach = 120 + (int)(n * 53U % 90U);
                    int rx = (int)CUBE_X + (int)(cube_cos(angle) * (float)reach);
                    int ry = (int)CUBE_Y + (int)(cube_sin(angle) * (float)reach);
                    dx = rx + (dx - rx) * (int)fly / 256;
                    dy = ry + (dy - ry) * (int)fly / 256;
                }
                n++;
                cube_fill(dx, dy, size, size, tone, alpha);
            }
    }
}

/* The grid behind a screen, strongest in the middle. */
static void cube_grid(u32 tone, u32 alpha) {
    for (int y = 40; y <= 440; y += 10) {
        int far = y > 240 ? y - 240 : 240 - y;
        u32 fall = (u32)(210 - far) * alpha / 210U;
        for (int x = 60; x < 660; x++) {
            int side = x > 360 ? x - 360 : 360 - x;
            cube_back[y * CW + x] = cube_mix(cube_back[y * CW + x], tone,
                                             fall * (u32)(310 - side) / 310U);
        }
    }
    for (int x = 60; x <= 660; x += 10) {
        int side = x > 360 ? x - 360 : 360 - x;
        u32 fall = (u32)(310 - side) * alpha / 310U;
        for (int y = 40; y < 440; y++) {
            int far = y > 240 ? y - 240 : 240 - y;
            if (y % 10 == 0) continue;
            cube_back[y * CW + x] = cube_mix(cube_back[y * CW + x], tone,
                                             fall * (u32)(210 - far) / 210U);
        }
    }
}

/* ---- the corners and the foot ---- */

BAR_PUT(birdcube_mark_put, cube_fill(x, y, 1, 1, colour, share))

static void cube_status(void) {
    char text[24];
    u32 length, tone = charging_state == 1 ? 0x8ee08eU : 0xc0c0d0U;
    int x = 696;
    if (battery_percent >= 0 && battery_percent <= 100) {
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= cube_width(&cube_small, text);
            (void)cube_text(&cube_small, x, 24, text, tone, 256U, 80);
            x -= 7;
        }
        if (bar_battery_icon()) {
            x -= 25;
            cube_fill(x, 18, 22, 2, tone, 256U), cube_fill(x, 28, 22, 2, tone, 256U);
            cube_fill(x, 18, 2, 12, tone, 256U), cube_fill(x + 20, 18, 2, 12, tone, 256U);
            cube_fill(x + 22, 22, 3, 4, tone, 256U);
            cube_fill(x + 4, 22, battery_percent * 14 / 100, 4, tone, 256U);
            x -= 8;
        }
    }
    (void)draw_bar_smooth(birdcube_mark_put, x, 15, 0xc0c0d0U, BAR_REGULAR);
}

static void cube_dot(int x, int y, int w, int h, u32 tone) { cube_fill(x, y, w, h, tone, 256U); }
/* A round button and what it does; returns where the next one starts. */
static int cube_hint(int x, const char *button, u32 tone, const char *word) {
    char title[48];
    tone = bird_key_fill(button, tone);
    const char *name = cube_title(word, title, sizeof(title));
    for (int dy = -9; dy <= 9; dy++)
        for (int dx = -9; dx <= 9; dx++)
            if (dx * dx + dy * dy <= 82) cube_back[(460 + dy) * CW + x + 9 + dx] = tone;
    (void)cube_text(&cube_small, x + 9 - cube_width(&cube_small, button) / 2, 460, bird_key_mark(button),
                    bird_key_ink(button, 0x08080cU), 256U, 24);
    bird_key_over(button, x + 9, 460, 18, bird_key_ink(button, 0x08080cU), cube_dot);
    x = cube_text(&cube_small, x + 24, 460, name, 0xd0d0dcU, 256U, 150);
    return x + 22;
}

static void cube_footer(int level) {
    const char *action = selected_action();
    int x = 236;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = cube_hint(x, "A", 0x58d8a0U, menu_word[WORD_REPLACE]);
        (void)cube_hint(x, "B", 0xf06078U, menu_word[WORD_KEEP]);
    } else {
        if (level) x = cube_hint(x, "B", 0xf06078U, menu_word[WORD_BACK]);
        if (action) x = cube_hint(x, "A", 0x58d8a0U, action);
        if (selected_can_be_favorite())
            x = cube_hint(x, "Y", 0xe0d060U,
                          menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) (void)cube_hint(x, "X", 0x7090f0U, menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = cube_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                    ? WORD_REPLACE : WORD_QUEUED],
                                      title, sizeof(title));
        int end = cube_text(&cube_small, 24, 24, head, 0xffd860U, 256U, 120);
        (void)cube_text(&cube_small, end + 10, 24, pending_launch_name(&pending_launch),
                        0xffffffU, 220U, 260);
    }
}

/* ---- a screen inside a root ---- */

#define CUBE_LIST_ROWS 6
#define CUBE_ROW_Y 142
#define CUBE_ROW_STEP 40

static const char *cube_row_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ') text++;
    *name = label;
    return text;
}

/* Which root this is, and how far down. */
static void cube_where(u32 *root, u32 *level) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U;
    if (view == VIEW_MENU && !menu_page) {
        *root = menu_row_count ? menu_row[selection < menu_row_count ? selection : 0U] : 0U;
        *level = 0U;
        return;
    }
    while (node && menu_parent(node)) node = menu_parent(node), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = node;
    *level = depth + 1U;
}

/* What the screen is called. */
static const char *cube_place(u32 root) {
    if (view == VIEW_MENU) return menu_node[menu_page].label;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return catalog_media_category_name(active_media_category);
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_SEARCH) return menu_node[menu_list_node[MENU_LIST_SEARCH]].label;
    return menu_node[view_node() ? view_node() : root].label;
}

static void cube_search_keys(u32 tone) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 286 + (int)search_key_row(key) * 36;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *label = !wide ? letter
                                  : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        int cell = 2;
        if (lit) cube_fill(x + 4, y - 16, width - 8, 32, tone, 90U);
        cube_dot_text(x + (width - cube_dot_width(label, cell)) / 2, y - 7, label, cell,
                      lit ? 0xffffffU : 0x9090a0U, 256U, 12U, 256U);
    }
}

/* The way from a face into its screen, t from 0 to 255: the cube falls away to
 * a point and a ring of squares opens. strength: how bright, of 256. */
static void cube_burst(u32 tone, u32 t, u32 strength) {
    if (t < 56U) cube_draw(-0.16f, 0.07f, 1.0f - (float)t / 58.0f, -1, 256U);
    if (t >= 40U && t < 160U)
        for (u32 i = 0U; i < 48U; i++) {
            float angle = (float)i * 0.1309f + (float)t / 120.0f;
            float reach = 14.0f + (float)(t - 40U) * 1.9f + (float)(i % 3U) * 9.0f;
            cube_fill((int)CUBE_X + (int)(cube_cos(angle) * reach),
                      (int)CUBE_Y + (int)(cube_sin(angle) * reach * 0.8f), 7, 7, tone,
                      (160U - t) * 2U * strength >> 8);
        }
}

/* The rows of whatever list is on, the chosen one in big squares. come: how far
 * the rows have come in; gather: the name's squares and the grid. under: where
 * the burst is if it goes on behind the rows, or 256. */
static void cube_list(u32 root, float come, float gather, u32 under) {
    struct cube_look look = cube_look_of(root);
    u32 tone = look.tone, count = current_count();
    u32 fade = (u32)(come * 256.0f), fly = (u32)(gather * 256.0f);
    u32 shown = view == VIEW_SEARCH ? 4U : CUBE_LIST_ROWS;
    u32 chosen = selection, first;
    const char *place = view == VIEW_CHOICES ? item_name(choices.item)
                        : view == VIEW_ADD ? item_name(add_item) : cube_place(root);
    char words[96];
    cube_runs = 0;
    cube_grid(cube_mix(0x808090U, tone, 90U), fly * 70U >> 8);
    if (under < 256U) cube_burst(tone, under, 130U);
    if (view == VIEW_CHOICES) count = current_count();
    if (view == VIEW_ADD) count = add_rows();
    if (view == VIEW_SEARCH) {
        count = search_count;
        if (chosen == SEARCH_KEYS) chosen = 99999U;
        u32 length = 0U;
        while (length < search_length) words[length] = search_query[length], length++;
        words[length] = 0;
        place = length ? words : menu_word[WORD_SEARCH_HINT];
    }
    {
        /* The name of the screen, as big as fits. */
        int letters = (int)string_length(place);
        int cell = letters * 36 - 6 <= 600 ? 6 : letters * 24 - 4 <= 600 ? 4 : 3;
        int width = letters * 6 * cell - cell;
        u32 room = (u32)(600 / (6 * cell));
        char clipped[34];
        if (letters > (int)room) {
            u32 prefix = room - 3U;
            /* A pending wide-language glyph takes two cells. */
            if (menu_glyphs && (u8)place[prefix - 1U] > menu_glyphs[0] &&
                (u8)place[prefix - 1U] < 0x20U) prefix--;
            for (u32 i = 0; i < prefix; ++i) clipped[i] = place[i];
            clipped[prefix] = clipped[prefix + 1U] = clipped[prefix + 2U] = '.';
            clipped[prefix + 3U] = 0;
            place = clipped;
        }
        cube_dot_text(width < 600 ? 360 - width / 2 : 60, 56, place, cell, tone, 256U,
                      room, fly);
    }
    if (!count && view != VIEW_SEARCH) {
        (void)cube_text(&cube_mid, 300, 220, menu_word[WORD_LOADING], 0xd0d0dcU, fade, 300);
        return;
    }
    first = chosen < count && chosen >= shown ? chosen - shown / 2U : 0U;
    if (first + shown > count) first = count > shown ? count - shown : 0U;
    for (u32 i = first; i < count && i < first + shown; i++) {
        int y = (view == VIEW_SEARCH ? 126 : CUBE_ROW_Y) + (int)(i - first) * CUBE_ROW_STEP;
        u32 item, lit = i == chosen, alpha = fade;
        const char *name, *value;
        if (view == VIEW_CHOICES) {
            name = menu_word[i ? WORD_POWER : WORD_EMULATOR];
            value = i ? choices_power_text() : choices_core_text();
        } else {
            item = item_on_row(i);
            name = item_name(item);
            if (!name) continue;
            value = cube_row_value(item, &name);
            if (!value && view == VIEW_ADD && add_row_is_member(i)) value = "*";
        }
        if (view == VIEW_MENU && row_is_muted(i)) alpha /= 3U;
        if (lit) {
            int room = (value ? 372 : 564) / (6 * 4);
            int length = (int)string_length(name), skip = 0;
            cube_fill(72, y - 19, 576, 38, tone, 34U * fade >> 8);
            /* A long name runs by, once it has rested. */
            if (length > room && !cube_coded(name)) {
                cube_runs = 1;
                u32 since = (u32)(boot_ms() - cube_anim_at);
                if (since > 1200U) skip = (int)((since - 1200U) / 250U % (u32)(length - room + 4));
                if (skip > length - room) skip = length - room;
            }
            cube_dot_text(84, y - 14, name + skip, 4, tone, alpha, (u32)room,
                          CUBE_DIVE_FAITHFUL ? fly : 256U);
        } else {
            (void)cube_text(&cube_mid, 84, y, name, 0xc8c8d8U, alpha * 200U >> 8,
                            value ? 380 : 560);
        }
        if (value) {
            if (lit) {
                int width = cube_dot_width(value, 3);
                if (width > 160) width = 160;
                cube_dot_text(618 - width, y - 10, value, 3, 0xffffffU, alpha, 9U,
                              CUBE_DIVE_FAITHFUL ? fly : 256U);
                if (view == VIEW_CHOICES ||
                    (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING)) {
                    cube_dot_text(618 - width - 24, y - 10, "<", 3, tone, alpha, 1U, 256U);
                    cube_dot_text(628, y - 10, ">", 3, tone, alpha, 1U, 256U);
                }
            } else {
                int width = cube_width(&cube_mid, value);
                if (width > 170) width = 170;
                (void)cube_text(&cube_mid, 618 - width, y, value, 0xc8c8d8U, alpha * 200U >> 8, 170);
            }
        }
    }
    if (view == VIEW_SEARCH) {
        if (search_length && !search_count)
            (void)cube_text(&cube_mid, 84, 126, menu_word[WORD_NO_MATCH], 0xc8c8d8U, fade, 500);
        cube_search_keys(tone);
        return;
    }
    /* How far down the list this is. */
    if (count > shown) {
        int room = (int)shown * CUBE_ROW_STEP - 8;
        int size = room * (int)shown / (int)count;
        if (size < 8) size = 8;
        cube_fill(660, CUBE_ROW_Y - 16, 3, room, 0x505060U, 200U);
        cube_fill(660, CUBE_ROW_Y - 16 + (room - size) * (int)first / (int)(count - shown), 3,
                  size, tone, 256U);
    }
    /* The strip at the foot: what there is to know about the chosen row. */
    {
        const char *note = view == VIEW_CHOICES ? choices_note() : selected_note();
        u32 item = view == VIEW_CHOICES || view == VIEW_ADD || chosen >= count ? ITEM_NONE
                                                                                : item_on_row(chosen);
        struct look_lines details;
        char told[120];
        if (!note && view != VIEW_CHOICES && view != VIEW_ADD && look_lines(&details, 0))
            note = join_facts(told, sizeof(told), details.who, "   ", details.what);
        if (!note && item < ITEM_MEDIA && view != VIEW_GAMES)
            note = catalog_system_name(catalog_entry_system(item));
        cube_fill(72, 392, 576, 46, 0x2830a0U, 110U * fade >> 8);
        cube_fill(72, 392, 576, 2, 0x8890ffU, 160U * fade >> 8);
        if (note) (void)cube_text(&cube_small, 88, 416, note, 0xf0f0ffU, fade, 420);
        if (chosen < count) {
            u32 length = append_number(words, 0U, chosen + 1U);
            words[length++] = '/';
            length = append_number(words, length, count);
            words[length] = 0;
            (void)cube_text(&cube_small, 636 - cube_width(&cube_small, words), 416, words,
                            0xc8c8ffU, fade, 120);
        }
    }
    if (view_takes_pictures() && picture_width && picture_item == selected_game()) {
        u32 x = CW - 66U - picture_width;
        u32 y = 386U - picture_height;
        art_draw(cube_back + y * CW + x, CW, picture_blocks, picture_width, picture_height);
    }
}

/* ---- the frame ---- */

static void cube_clear(int top, int end) {
    for (u64 *to = (u64 *)(cube_back + top * CW), *stop = (u64 *)(cube_back + end * CW);
         to < stop; to++)
        *to = 0U;
}

static void cube_show(int top, int end) {
    u32 none = 0U;
    const u64 *from = (const u64 *)(cube_back + top * CW);
    volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
    (void)sys_ioctl(fb_fd, CUBE_VSYNC, &none);
    BIRD_PROFILE_RECTANGLE(0, top, CW, end - top);
    for (u32 n = (u32)(end - top) * CW / 2U; n; n -= 4U, from += 4, to += 4) {
        xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
        ((volatile xrgb_quad *)to)[0] = a;
        ((volatile xrgb_quad *)to)[1] = b;
    }
    framebuffer_barrier();
}

/* The home cube as it stands at this moment. */
static void cube_home_cube(u64 now) {
    float t = (float)cube_sway_ms / 1000.0f;
    float yaw = -0.16f + 0.13f * cube_sin(t * 0.95f);
    float pitch = 0.07f + 0.05f * cube_sin(t * 0.61f);
    float size = 1.0f, turned = 0.0f;
    int other = -1;
    if (cube_anim >= CUBE_TURN_LEFT && cube_anim <= CUBE_TURN_DOWN) {
        float come = cube_ease(now, CUBE_TURN_MS);
        /* The new face is in front (slot 0) and starts a quarter turn away; the
         * one that leaves (slot 1) starts in front, on the opposite side. */
        static const u8 leaving[4] = {1U, 3U, 5U, 4U};
        turned = 1.5707963f * (1.0f - come);
        other = leaving[cube_anim - CUBE_TURN_LEFT];
        if (cube_anim == CUBE_TURN_LEFT) yaw -= turned;
        else if (cube_anim == CUBE_TURN_RIGHT) yaw += turned;
        else if (cube_anim == CUBE_TURN_UP) pitch -= turned;
        else pitch += turned;
    } else if (cube_anim == CUBE_BACK) {
        float come = cube_ease(now, CUBE_BACK_MS);
        size = 0.55f + 0.45f * come;
    } else if (cube_anim == CUBE_INTRO) {
        float come = cube_ease(now, CUBE_INTRO_MS);
        size = 0.15f + 0.85f * come;
        yaw -= 4.7f * (1.0f - come);
        pitch += 1.3f * (1.0f - come);
    }
    cube_draw(yaw, pitch, size, other, 256U);
}

static void cube_compose(int top, int end) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, root, level, count = cube_rows(row, &muted);
    u64 now = boot_ms();
    volatile u8 *display = fb;
    cube_where(&root, &level);
    if (view == VIEW_MENU && !menu_page) cube_runs = 0;
    cube_clear(top, end);
    fb = (volatile u8 *)cube_back;
    if (view == VIEW_MENU && !menu_page) {
        cube_home_cube(now);
        if (top == 0) {
            /* Which of the tiles this is: a small map at the left. */
            for (u32 i = 0U; i < count; i++)
                cube_fill(24 + (int)(i % CUBE_COLUMNS) * 14, 440 + (int)(i / CUBE_COLUMNS) * 10,
                          10, 6, i == selection ? cube_look_of(row[i]).tone : 0x404050U, 256U);
            cube_status();
            cube_footer(0);
        }
    } else if (cube_anim == CUBE_DIVE && now < cube_anim_at + CUBE_BURST_MS) {
        /* The squares settle into the name of the screen. Its rows are there
         * from the first frame and the rest forms around them; the faithful
         * way brings them in after the burst, as the original does. */
        u32 t = (u32)(now - cube_anim_at) * 256U / (CUBE_BURST_MS + !CUBE_BURST_MS);
        float come = t < 90U ? 0.0f : (float)(t - 90U) / 166.0f;
        if (CUBE_DIVE_FAITHFUL) {
            cube_list(root, come, come, 256U);
            cube_burst(cube_look_of(root).tone, t, 256U);
        } else {
            cube_list(root, 1.0f, (float)t / 256.0f, t);
        }
        cube_status();
        cube_footer((int)level);
    } else {
        float come = 1.0f;
        if (cube_anim == CUBE_STEP) come = 0.35f + 0.65f * cube_ease(now, CUBE_BACK_MS);
        cube_list(root, CUBE_DIVE_FAITHFUL ? come : 1.0f, come, 256U);
        cube_status();
        cube_footer((int)level);
    }
    fb = display;
    cube_show(top, end);
}

static u32 cube_length(u32 anim) {
    return anim == CUBE_DIVE ? CUBE_BURST_MS : anim == CUBE_INTRO ? CUBE_INTRO_MS
           : anim == CUBE_BACK || anim == CUBE_STEP ? CUBE_BACK_MS
           : anim ? CUBE_TURN_MS : 0U;
}

/* A whole new frame, after anything changed: notes what changed and starts the
 * movement that belongs to it. 0: not the handheld's screen. */
static int look_frame(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, root, level, count, home, anim = cube_anim;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    count = cube_rows(row, &muted);
    cube_where(&root, &level);
    home = view == VIEW_MENU && !menu_page;
    u32 place = view == VIEW_GAMES ? active_system : view == VIEW_MEDIA_ENTRIES
                    ? active_media_category : menu_page;
    if (!cube_shown) {
        cube_input_ms = now;
        anim = CUBE_INTRO_MS ? CUBE_INTRO : CUBE_STILL;
    } else if (home && !cube_was.home) {
        anim = CUBE_BACK;
    } else if (!home && cube_was.home) {
        anim = CUBE_BURST_MS ? CUBE_DIVE : CUBE_STILL;
    } else if (!home && (view != cube_was.view || place != cube_was.place)) {
        anim = CUBE_STEP;
    } else if (!home && selection != cube_was.selection) {
        anim = CUBE_STILL;
    }
    if (home) {
        u32 at = selection < count ? selection : 0U;
        if (cube_face[0].says != cube_signature(row, count, at) || !cube_shown || !cube_was.home) {
            /* A press of the d-pad: the face that was in front leaves. */
            if (anim >= CUBE_TURN_LEFT && anim <= CUBE_TURN_DOWN) {
                for (u32 i = 0U; i < TEX * TEX; i += 8U) {
                    *(u64 *)(cube_ink[1] + i) = *(const u64 *)(cube_ink[0] + i);
                    *(u64 *)(cube_dots[1] + i) = *(const u64 *)(cube_dots[0] + i);
                }
                cube_face[1] = cube_face[0];
            }
            cube_paint(0U, row, count, at);
        }
    }
    if (anim != cube_anim || !cube_shown ||
        selection != cube_was.selection || place != cube_was.place)
        cube_anim_at = now - CUBE_FRAME_MS; /* one step in, so the first frame shows the press */
    cube_anim = anim;
    cube_was.home = home, cube_was.view = view, cube_was.page = menu_page;
    cube_was.level = level, cube_was.selection = selection, cube_was.place = place;
    cube_compose(0, CH);
    cube_shown = 1;
    cube_next_ms = boot_ms() + CUBE_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: black. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    cube_clear(0, CH);
    cube_make_glass();
    cube_show(0, CH);
    pending_render_invalid = 0U;
    return 1;
}

/* Someone is here. Nothing waits for a movement to end: every press acts at
 * once, and the frame after it shows where it led. */
static void look_input(void) { cube_input_ms = boot_ms(); }

/* The d-pad at the top: a quarter turn to the neighbouring tile. 1: done. */
static int look_press(u32 code, int *redraw) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, next;
    int turn = code == BTN_DPAD_LEFT ? CUBE_TURN_LEFT : code == BTN_DPAD_RIGHT ? CUBE_TURN_RIGHT
               : code == BTN_DPAD_UP ? CUBE_TURN_UP : code == BTN_DPAD_DOWN ? CUBE_TURN_DOWN : 0;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state) return 0;
    if (code == BTN_SOUTH && pending_replacement != PENDING_REPLACEMENT_CONFIRM) return 1;
    if (!turn) return 0;
    count = cube_rows(row, &muted);
    next = cube_neighbour(selection, count, turn);
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[next]);
    cube_anim = (u32)turn;
    *redraw = 1;
    chime('1'); /* the look's sideways sound */
    return 1;
}

static int cube_moving(u64 now) {
    return cube_shown && cube_anim && !saver && !menu_dim_level &&
           now < cube_anim_at + cube_length(cube_anim) + CUBE_FRAME_MS;
}

/* The cube sways while someone is here: not dimmed, not behind a screensaver. */
static int cube_swaying(u64 now) {
    return cube_shown && ((view == VIEW_MENU && !menu_page) || cube_runs) &&
           !menu_dim_level && !saver &&
           look_may_animate() && now - cube_input_ms < CUBE_SWAY_MS;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!cube_moving(now) && !cube_swaying(now)) {
        cube_sway_last = 0U;
        return timeout_ms;
    }
    wait = cube_next_ms > now ? cube_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    int moving, swaying;
    if (look_hold_over(now)) cube_next_ms = now; /* the sway may begin */
    moving = cube_moving(now), swaying = cube_swaying(now);
    if ((!moving && !swaying) || now < cube_next_ms) return;
    if (swaying && cube_sway_last)
        cube_sway_ms += (u32)(now - cube_sway_last < 100U ? now - cube_sway_last : 100U);
    cube_sway_last = swaying ? now : 0U;
    cube_next_ms = now + (moving ? CUBE_FRAME_MS : CUBE_IDLE_FRAME_MS);
    if (view == VIEW_MENU && !menu_page && cube_anim != CUBE_INTRO)
        cube_compose(CUBE_TOP, CUBE_END);
    else
        cube_compose(0, CH);
    if (cube_anim && now >= cube_anim_at + cube_length(cube_anim)) cube_anim = CUBE_STILL;
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void cube_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        cube_fill(x0 + in, y, x1 - x0 - 2 * in, 1, tone, 256U);
    }
}

/* Glass in the cube's violet, with bright edges on two sides of the chosen line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 10;

    cube_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x9d8cffU);
    cube_slab(x0, top, x1, bottom, r, 0x1b1240U);
    cube_fill(x0 + 8, top + 8, x1 - x0 - 16, 1, 0x6c5cd0U, 256U);
    cube_fill(x0 + 8, top + 54, x1 - x0 - 16, 1, 0x6c5cd0U, 256U);
    (void)cube_text(&cube_big, x0 + 26, top + 30, v->title, 0xf2efffU, 256U, 220);
    if (v->battery[0])
        (void)cube_text(&cube_small, x1 - 26 - cube_width(&cube_small, v->battery), top + 30, v->battery, 0xa99ee0U, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0xffffffU : 0xd8d2ffU;
        if (lit) {
            cube_fill(x0 + 18, mid - 21, x1 - x0 - 36, 42, 0x5b45c8U, 256U);
            cube_fill(x0 + 18, mid - 21, x1 - x0 - 36, 2, 0xc9beffU, 256U);
            cube_fill(x0 + 18, mid - 21, 4, 42, 0xc9beffU, 256U);
        }
        if (row == v->light) {
            (void)cube_text(&cube_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= cube_width(&cube_mid, v->value);
            (void)cube_text(&cube_mid, end, mid, v->value, tone, 256U, 90);
            (void)cube_text(&cube_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)cube_text(&cube_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = cube_text(&cube_small, x, y, "A ", 0x9d8cffU, 256U, 40) + 8;
    x = cube_text(&cube_small, x, y, v->open, 0xa99ee0U, 256U, 130) + 24;
    x = cube_text(&cube_small, x, y, "B ", 0x9d8cffU, 256U, 40) + 8;
    (void)cube_text(&cube_small, x, y, v->back, 0xa99ee0U, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(cube_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(cube_back);
    (void)cube_text(&cube_big, 360 - cube_width(&cube_big, goodbye_title()) / 2, 250, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(cube_back);
}
#endif
