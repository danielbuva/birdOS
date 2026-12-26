/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Rook's screens (docs: apps/rook/README.md), drawn inside harrier's program:
 *   Home      a page for each console with a fan of its discs or cartridges,
 *             or (Select) a wall of painted console tiles
 *   A console its games as large discs, a grid of them, or names beside one
 *             large disc (Select goes round the three)
 * L1 and R1 go to the next console everywhere. A movement is one eased run of
 * LK_MS from the press; a new press starts it again from where it got to, and
 * nothing moves at rest. All shapes are our own; the pictures are the card's. */

/* Home: the wall. A console: large, grid, names. Both are in look_view. */
#define rk_way (look_view % 3U)
#define rk_wall (look_view / 3U)

static const char *const rk_ways[] = {"LARGE", "GRID", "LIST"};

/* Consoles that ran discs. The others get a cartridge. */
static int rk_disc_system(u32 system) {
    static const char *const names[] = {"PLAYSTATION", "DREAMCAST", "SEGA CD", "SEGA SATURN",
                                        "PSP", "PC ENGINE CD", "NEO GEO CD", "3DO", "LASERDISC"};
    for (u32 i = 0U; i < sizeof(names) / sizeof(names[0]); i++)
        if (bs_named(catalog_system_name(system), names[i])) return 1;
    return 0;
}

/* A game's cover, BS_PIX square, or 0 while it is not read (it is asked for). */
static const u32 *rk_pixels(u32 item) {
    int at = bs_find(item);
    if (at < 0) {
        if (bs_want == ITEM_NONE) bs_want = item;
        return 0;
    }
    bs_slot[at].stamp = ++bs_stamp;
    return bs_slot[at].there ? bs_slot[at].pixel : 0;
}

/* Rook's themes: the same screens and buttons, another ground and accent.
 * look_theme (bird-look-theme.h) is 0 the painted countries, 1 a dark studio
 * with a lamp in the console's color, 2 a poster in the console's flat color. */
static const struct rk_colors {
    u32 cream, warm, foot, top, low;
} rk_colors[3] = {
    {0xf6e7c4U, 0xf3b660U, 0U, 0U, 0x07080cU},
    {0xffffffU, 0xdfe6f2U, 0x9aa6bcU, 0x14161bU, 0x050507U},
    {0xfff4ccU, 0xffd83dU, 0xf0a818U, 0x2a1f4aU, 0x140f26U},
};
#define RK_CREAM (rk_colors[look_theme].cream)
#define RK_WARM (rk_colors[look_theme].warm)
/* The accent's lower edge. */
#define RK_FOOT(own, share) (look_theme ? rk_colors[look_theme].foot : ink_mix(RK_WARM, own, share))
#define RK_ON 0x1a1208U /* words on the accent */
#define RK_PAGE(own) (look_theme ? rk_colors[look_theme].top : (own))
#define RK_END (rk_colors[look_theme].low)

/* The ground of a console in themes 1 and 2, `w` by `h`: the lamp's pool, or
 * the flat color with a great ring cut into it. */
static void rk_ground(u32 hue, u32 *to, int w, int h) {
    int cx = w / 2, cy = h * 2 / 5, far = w * w / 5;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            if (look_theme == 1U) {
                int dx = x - cx, dy = (y - cy) * 3 / 2, d = dx * dx + dy * dy;
                u32 lit = d >= far ? 0U : (u32)((long)(far - d) * 150 / far);
                to[y * w + x] = ink_mix(RK_END, hue, lit);
            } else {
                int rx = x - w * 4 / 5, ry = y - h / 4, r = rx * rx + ry * ry, out = w * w / 9;
                u32 flat = ink_mix(hue, 0x0b0818U, 60U);
                to[y * w + x] = r < out && r > out / 2 ? ink_mix(flat, 0xffffffU, 30U) : flat;
            }
        }
}

/* What stands where a game has no cover: a printed label in the console's
 * colour, with the name. */
static void rk_label(u32 item, int x, int y, int w, int h, int r) {
    u32 hue = bs_hue(catalog_system_name(catalog_entry_system(item)));
    char words[96];
    pl_box(x, y, x + w, y + h, r, ink_mix(hue, 0xffffffU, 40U), ink_mix(hue, 0x07080cU, 130U), 256U);
    for (int k = 0; k < 3; k++)
        ink_fill(x, y + h / 6 + k * (h / 18 + 2), x + w, y + h / 6 + k * (h / 18 + 2) + h / 36 + 1,
                 0xffffffU, 30U);
    pl_text(&ink_small, x + w / 2, y + h * 2 / 3, ink_name(catalog_entry_name(item), words, sizeof(words)),
            INK_TEXT, w - 10);
}

/* A disc `r` in radius carrying the game's cover, turned by `turn` (65536 is
 * once round). The light lies still while the disc turns under it. */
static void rk_disc(u32 item, int cx, int cy, int r, int turn) {
    const u32 *art = rk_pixels(item);
    u32 hue = bs_hue(catalog_system_name(catalog_entry_system(item)));
    u32 light = ink_mix(hue, 0xffffffU, 90U), dark = ink_mix(hue, 0x05060cU, 120U);
    pl_shadow(cx - r, cy - r, cx + r, cy + r, r, r / 10, r / 6 + 3, 150U);
    pl_box(cx - r, cy - r, cx + r, cy + r, r, 0xeef0f7U, 0x8a90a4U, 256U);
    int in = r - 3, c = fk_cos(turn), sn = fk_sin(turn);
    /* A PlayStation box has the console's strip down its left side: the disc
     * takes the square beside it. */
    int strip = bs_named(catalog_system_name(catalog_entry_system(item)), "PLAYSTATION") ? BS_PIX / 8 : 0;
    int step = ((BS_PIX - strip) << 15) / (2 * in);
    for (int dy = -in; dy < in; dy++) {
        int y = cy + dy, py = dy * 2 + 1;
        if (y < ink_top || y >= ink_end || y < 0 || y >= ink_h) continue;
        int wide = (int)pl_root((u32)(in * in * 4 - py * py)) / 2;
        for (int dx = -wide; dx < wide; dx++) {
            if (cx + dx < 0 || cx + dx >= ink_w) continue;
            int px = dx * 2 + 1;
            u32 tone;
            if (art) {
                int u = (int)(((long)(px * c + py * sn) * step) >> 23),
                    v = (int)(((long)(py * c - px * sn) * step) >> 23);
                tone = pl_sample(art, BS_PIX, BS_PIX, (BS_PIX + strip) * 128 + u, BS_PIX * 128 + v);
            } else {
                int v = (py * c - px * sn) >> 16; /* bands that turn with it */
                tone = ink_mix(light, dark, (u32)((v + in) * 255 / (2 * in)) & 255U);
                if ((v > in / 3 && v < in / 3 + in / 8) || (v > in / 2 && v < in / 2 + in / 16))
                    tone = ink_mix(tone, 0xffffffU, 90U);
            }
            /* Two wedges of light, upper left and lower right. */
            int across = px - py < 0 ? py - px : px - py, along = px + py < 0 ? -px - py : px + py;
            if (across * 3 < along) tone = ink_mix(tone, 0xffffffU, (u32)(58 - across * 174 / (along + 1)));
            ink_to[y * ink_w + cx + dx] = tone;
        }
    }
    pl_ring(cx - in - 1, cy - in - 1, cx + in + 1, cy + in + 1, in + 1, 2, 0xc9cedcU, 256U);
    pl_ring(cx - in, cy - in, cx + in, cy + in, in, 1, 0x20242eU, 150U);
    if (!art && r > 50) {
        char words[96];
        pl_text(&ink_small, cx, cy + r / 2, ink_name(catalog_entry_name(item), words, sizeof(words)),
                INK_TEXT, r * 3 / 2);
    }
    /* The hub: clear plastic, a silver ring and the hole. */
    int hub = r * 2 / 7, ring = r / 6, hole = r / 10;
    pl_box(cx - hub, cy - hub, cx + hub, cy + hub, hub, 0xdfe4f2U, 0x9aa0b4U, 120U);
    pl_ring(cx - hub, cy - hub, cx + hub, cy + hub, hub, 1, 0xffffffU, 170U);
    pl_box(cx - ring, cy - ring, cx + ring, cy + ring, ring, 0xf4f6fcU, 0x8d93a8U, 256U);
    pl_box(cx - hole, cy - hole, cx + hole, cy + hole, hole, 0x05060aU, 0x161a24U, 256U);
    pl_ring(cx - hole, cy - hole, cx + hole, cy + hole, hole, 1, 0x6a7084U, 256U);
}

/* A cartridge 2r tall, the cover its label. `open` (0..256) is how far it has
 * turned to face us. */
static void rk_cart(u32 item, int cx, int cy, int r, int open) {
    const u32 *art = rk_pixels(item);
    u32 system = catalog_entry_system(item);
    int grey = bs_named(catalog_system_name(system), "GAME BOY") ||
               bs_named(catalog_system_name(system), "NES FAMICOM") ||
               bs_named(catalog_system_name(system), "SNES");
    u32 body = grey ? 0xa4a8b6U : 0x454b5eU, shade = ink_mix(body, 0x07080cU, 100U);
    int half = r * 7 / 8 * (64 + open * 3 / 4) / 256, round = r / 9 + 2;
    if (half < 8) half = 8;
    pl_shadow(cx - half, cy - r, cx + half, cy + r, round, r / 10, r / 7 + 3, 150U);
    pl_box(cx - half, cy - r, cx + half, cy + r, round, ink_mix(body, 0xffffffU, 46U), shade, 256U);
    pl_ring(cx - half, cy - r, cx + half, cy + r, round, 1, 0xffffffU, 80U);
    int rib = r / 18 + 2, gw = half * 3 / 4;
    for (int i = 0; i < 4; i++) { /* the grip: each rib lit above, shaded below */
        int y = cy - r + r / 12 + i * rib;
        ink_fill(cx - gw, y, cx + gw, y + rib / 2, 0x000000U, 80U);
        ink_fill(cx - gw, y + rib / 2, cx + gw, y + rib / 2 + 1, 0xffffffU, 60U);
    }
    int lw = half * 2 - half / 4, top = cy - r + r * 9 / 20, high = r * 21 / 16;
    int left = cx - lw / 2;
    pl_box(left - 3, top - 3, left + lw + 3, top + high + 3, 7, shade, ink_mix(body, 0xffffffU, 30U), 256U);
    if (art) { /* the whole width of the cover, cut to the label's shape */
        int sh = BS_PIX * high / lw, sw = BS_PIX;
        if (sh > BS_PIX) sh = BS_PIX, sw = BS_PIX * lw / high;
        pl_blit(left, top, lw, high, 5, art, BS_PIX, BS_PIX, (BS_PIX - sw) / 2, (BS_PIX - sh) / 2, sw,
                sh, 1);
    } else {
        rk_label(item, left, top, lw, high, 5);
    }
    for (int k = 0; k < r / 14; k++) /* which way it goes in */
        ink_fill(cx - r / 14 + k, cy + r - r / 8 + k, cx + r / 14 - k, cy + r - r / 8 + k + 1,
                 0x000000U, 110U);
}

static void rk_media(u32 item, int cx, int cy, int r, int turn, int open) {
    if (rk_disc_system(catalog_entry_system(item))) rk_disc(item, cx, cy, r, turn);
    else rk_cart(item, cx, cy, r, open);
}

/* The short name large, with its shadow. */
static void rk_title(int cx, int cy, const char *text, u32 tone) {
    static u32 aside[240 * 36];
    static u8 mask[240 * 36];
    u32 *to = ink_to;
    int w = ink_w, h = ink_h, top = ink_top, end = ink_end;
    ink_to = aside, ink_w = 240, ink_h = 36, ink_top = 0, ink_end = 36;
    ink_fill(0, 0, 240, 36, 0x000000U, 256U);
    (void)fk_text_c(&ink_big, 120, 18, text, 0xffffffU, 238);
    ink_to = to, ink_w = w, ink_h = h, ink_top = top, ink_end = end;
    for (int i = 0; i < 240 * 36; i++) mask[i] = (u8)(aside[i] & 255U);
    static u8 big[432 * 65] __attribute__((aligned(8))); /* grown once, drawn twice */
    pl_grow(big, mask, 240, 36, 432, 65);
    ink_mask(cx - 213, cy - 29, big, 432, 65, 432, 65, 0x05060aU, 180U);
    ink_mask(cx - 216, cy - 32, big, 432, 65, 432, 65, tone, 256U);
}

/* "n GAMES" */
static void rk_count(u32 games, char *out) {
    u32 m = append_number(out, 0U, games);
    for (const char *w = games == 1U ? " GAME" : " GAMES"; *w; w++) out[m++] = *w;
    out[m] = 0;
}

/* The consoles with games as pills across the top, the chosen one filled and
 * held in the middle. */
static void rk_tabs(u32 chosen) {
    char words[64];
    u32 list[32], n = 0U, at = 0U, ports = ports_system(&catalog);
    for (u32 i = 0U; i < catalog.system_count && n < 32U; i++)
        if (i != ports && catalog_system_entry_count(i)) {
            if (i == chosen) at = n;
            list[n++] = i;
        }
    if (!n) return;
    for (int y = 0; y < 60; y++) ink_fill(0, y, FW, y + 1, 0x05060aU, (u32)(150 - y * 5 / 2));
    /* Outwards from the chosen one; with many consoles they go round, so the
     * row is full on both sides. */
    int mid = ink_width(&ink_small, pl_console(list[at], words, sizeof(words))) + 26;
    for (int way = -1; way <= 1; way += 2) {
        int x = way < 0 ? FW / 2 - mid / 2 - 8 : FW / 2 + mid / 2 + 8;
        for (u32 k = way < 0 ? 1U : 0U; k < n; k++) {
            int i = (int)at + (way < 0 ? -(int)k : (int)k);
            if (way > 0 && !k) i = (int)at;
            if (i < 0 || i >= (int)n) {
                if (n < 6U) break;
                i = (i + (int)n) % (int)n;
            }
            if (k > n / 2U) break;
            const char *name = pl_console(list[i], words, sizeof(words));
            int w = ink_width(&ink_small, name) + 26, left;
            if (way > 0 && !k) left = FW / 2 - mid / 2, x = left + w + 8;
            else if (way < 0) left = x - w, x = left - 8;
            else left = x, x += w + 8;
            if (left > FW || left + w < 0) break;
            pl_pill(left, 26, w, 30, i == (int)at, RK_WARM);
            (void)ink_text(&ink_small, left + 13, 26, name, i == (int)at ? RK_ON : INK_TEXT, w);
        }
    }
    for (int x = 0; x < 58; x++) { /* the pills fade out under the two keys */
        u32 share = x < 40 ? 256U : (u32)(58 - x) * 14U;
        ink_fill(x, 6, x + 1, 46, 0x0a0b14U, share);
        ink_fill(FW - 1 - x, 6, FW - x, 46, 0x0a0b14U, share);
    }
    for (int side = 0; side < 2; side++) {
        int k = side ? FW - 40 : 8;
        pl_box(k, 13, k + 32, 39, 7, 0x3a4054U, 0x262b3aU, 256U);
        (void)fk_text_c(&ink_small, k + 16, 26, side ? "R1" : "L1", INK_TEXT, 30);
    }
}

/* The small pill at lower left that says what Select gives. */
static void rk_hint(const char *words) {
    int w = ink_width(&ink_small, words) + 108;
    pl_box(10, 396, 10 + w, 430, 17, 0x05060aU, 0x05060aU, 160U);
    pl_ring(10, 396, 10 + w, 430, 17, 1, 0xffffffU, 46U);
    pl_box(16, 402, 80, 424, 6, 0x3a4054U, 0x2a3042U, 256U);
    (void)fk_text_c(&ink_small, 48, 413, "SELECT", INK_TEXT, 62);
    (void)ink_text(&ink_small, 90, 413, words, INK_TEXT, w - 90);
}

/* "3 / 18" in its own pill. */
static void rk_counter(int cx, const char *words) {
    int w = ink_width(&ink_small, words) + 28;
    pl_box(cx - w / 2, 398, cx + w / 2, 428, 15, 0x05060aU, 0x05060aU, 170U);
    (void)fk_text_c(&ink_small, cx, 413, words, INK_TEXT, w);
}

static void rk_dock(const struct fk *s, u32 front, u32 solid) {
    u32 n = s->count - front;
    if (!n) return;
    int step = 54, x = FW / 2 + 40 - (int)n * step / 2, y = 406;
    if (x + (int)n * step + 10 > FW - 8) x = FW - 18 - (int)n * step;
    pl_shadow(x - 10, y - 24, x + (int)n * step + 10, y + 24, 18, 5, 12, 150U);
    pl_box(x - 10, y - 24, x + (int)n * step + 10, y + 24, 18, 0x181c28U, 0x0a0c12U, solid);
    pl_ring(x - 10, y - 24, x + (int)n * step + 10, y + 24, 18, 1, 0xffffffU, 46U);
    for (u32 i = 0U; i < n; i++) {
        int cx = x + (int)i * step + step / 2, lit = front + i == s->sel;
        if (lit) pl_box(cx - 23, y - 19, cx + 23, y + 19, 12, RK_WARM, RK_FOOT(0xd06030U, 90U), 256U);
        ink_icon(cx, y, ink_item_icon(item_on_row(front + i)), 26, lit ? RK_ON : INK_TEXT);
    }
}

/* The country behind a console's page, painted once at half size, its pixels
 * left square. */
/* A run of pixels copied four at a time: the start has no memcpy, and the
 * compiler would ask for one over a plain loop. */
typedef u32 rk_four __attribute__((vector_size(16), aligned(4), may_alias));
static void rk_copy(u32 *to, const u32 *from, int n) {
    int i = 0;
    for (; i + 4 <= n; i += 4) *(rk_four *)(to + i) = *(const rk_four *)(from + i);
    for (; i < n; i++) ((volatile u32 *)to)[i] = from[i];
}

static void rk_country(u32 kind, int slide) {
    static u32 land[360 * 220], of = ITEM_NONE;
    u32 hue = look_theme ? hr_tone(item_on_row(kind)) : kind, key = hue * 4U + look_theme;
    if (of != key) {
        of = key;
        if (look_theme) rk_ground(hue, land, 360, 220);
        else pl_country(kind, land, 360, 220);
    }
    static u32 line[FW]; /* a painted line, each pixel two wide as on the screen */
    int shift = (2 * FW - slide / 4) % FW;
    for (int y = 0; y < FH; y++) {
        u32 *out = ink_to + y * ink_w;
        u32 dim = (look_theme ? 0U : 88U) + (y > 290 ? (u32)(y - 290) : 0U);
        if ((y & 1) && y <= 290) { /* the same pixels as the line above */
            rk_copy(out, out - ink_w, FW);
            continue;
        }
        const u32 *from = land + y / 2 * 360;
        for (int at = 0; at < FW / 2; at++)
            line[2 * at] = line[2 * at + 1] = ink_mix(from[at], 0x07080cU, dim);
        rk_copy(out, line + shift, FW - shift);
        rk_copy(out + FW - shift, line, shift);
    }
}

static void rk_page(const struct fk *s) {
    u32 front = hr_front(), at = s->sel < front ? s->sel : 0U, item = item_on_row(at);
    int inside = s->sel >= front, slide = inside ? 0 : s->off * 300 / 256;
    char words[96], line[24];
    if (!(item >= ITEM_SYSTEM && item < ITEM_CATEGORY)) {
        rk_country(at, slide);
        hr_thing(at, FW / 2 + slide, 180, 208, !inside);
        rk_title(FW / 2 + slide, 318, ink_item_title(item, words, sizeof(words)), INK_TEXT);
        (void)ink_status(FW - 16, 26, INK_TEXT);
        rk_hint("WALL");
        rk_dock(s, front, 240U);
        return;
    }
    u32 system = item & ITEM_INDEX, games = catalog_system_entry_count(system);
    u32 base = catalog_system_first(system);
    rk_country(at, slide);
    rk_tabs(system);
    rk_title(FW / 2 + slide, 98, pl_console(system, words, sizeof(words)),
             INK_TEXT);
    /* The count and the random pick on one line. */
    rk_count(games, line);
    int cw = ink_width(&ink_small, line), roll = random_scope() != RANDOM_NONE ? 132 : 0;
    int x = FW / 2 + slide - (cw + (roll ? roll + 18 : 0)) / 2;
    pl_text(&ink_small, x + cw / 2, 146, line, INK_TEXT, cw + 4);
    if (roll) {
        x += cw + 18;
        pl_shadow(x, 130, x + roll, 164, 12, 4, 8, 130U);
        pl_box(x, 130, x + roll, 164, 12, 0xf59a50U, 0xc85a30U, 256U);
        pl_ring(x, 130, x + roll, 164, 12, 1, 0xffffffU, 90U);
        pl_box(x + 9, 136, x + 31, 158, 7, 0x8a3416U, 0x8a3416U, 200U);
        (void)fk_text_c(&ink_small, x + 20, 147, "X", INK_TEXT, 20);
        (void)ink_text(&ink_small, x + 40, 147, "RANDOM", INK_TEXT, roll - 44);
    }
    /* The fan: opening from the middle, the front one last. */
    u32 n = games < 7U ? games : 7U;
    int open = 256 - (s->off < 0 ? -s->off : s->off);
    if (open > s->enter) open = s->enter;
    if (open < 0) open = 0;
    int mid = (int)n / 2, lean = n & 1U ? 0 : 30;
    for (int far = mid; far >= 0; far--)
        for (int side = -1; side <= 1; side += 2) {
            int i = mid + side * far;
            if (i < 0 || i >= (int)n || (!far && side > 0)) continue;
            int k = side * far;
            rk_media(base + (u32)i, FW / 2 + (k * 64 + lean) * open / 256 + slide / 3,
                     266 + far * 3, 86 - far * 8, 0, 256);
        }
    (void)ink_status(FW - 16, 62, INK_TEXT);
    rk_hint("WALL");
    rk_dock(s, front, 240U);
}

#define RK_TILE 166
#define RK_PITCH 176
/* A console's name on its tile, on two lines when one is too narrow. */
static void rk_name(const char *name, int cx, int cy, int room) {
    if (ink_width(&ink_mid, name) <= room) {
        pl_text(&ink_mid, cx, cy, name, INK_TEXT, room);
        return;
    }
    char first[64];
    int cut = 0;
    for (int i = 0; name[i] && i < 63; i++)
        if (name[i] == ' ') {
            for (int k = 0; k < i; k++) first[k] = name[k];
            first[i] = 0;
            if (ink_width(&ink_mid, first) > room) break;
            cut = i;
        }
    if (!cut) {
        pl_text(&ink_small, cx, cy, name, INK_TEXT, room);
        return;
    }
    for (int k = 0; k < cut; k++) first[k] = name[k];
    first[cut] = 0;
    pl_text(&ink_mid, cx, cy - 13, first, INK_TEXT, room);
    pl_text(&ink_mid, cx, cy + 13, name + cut + 1, INK_TEXT, room);
}

/* A square on the wall: a painted country in square pixels, and over it what
 * stands there. */
static void rk_painted(u32 row, int x, int y) {
    static u32 art[12][83 * 83];
    static u32 drawn[12];
    u32 slot = row % 12U, item = item_on_row(row);
    char words[96], line[24];
    u32 key = (look_theme ? hr_tone(item) + 1U : row % PL_COUNTRIES + 1U) * 4U + look_theme;
    if (drawn[slot] != key) {
        drawn[slot] = key;
        if (look_theme) rk_ground(hr_tone(item), art[slot], 83, 83);
        else pl_country(row, art[slot], 83, 83);
    }
    pl_blit(x, y, RK_TILE, RK_TILE, 14, art[slot], 83, 83, 0, 0, 83, 83, 0);
    for (int k = 0; !look_theme && k < 64; k++) /* darker where the words are */
        ink_fill(x + 3, y + 51 + k, x + RK_TILE - 3, y + 52 + k, 0x05060aU,
                 (u32)(80 - (k < 32 ? 32 - k : k - 32) * 5 / 2));
    int cx = x + RK_TILE / 2;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const char *shown = pl_console(item & ITEM_INDEX, words, sizeof(words));
        rk_name(shown, cx, y + 80, RK_TILE - 16);
        rk_count(catalog_system_entry_count(item & ITEM_INDEX), line);
        pl_text(&ink_small, cx, y + RK_TILE - 18, line, RK_CREAM, RK_TILE - 12);
    } else {
        ink_icon(cx + 1, y + 67, ink_item_icon(item), 40, 0x07080cU);
        ink_icon(cx, y + 66, ink_item_icon(item), 40, INK_TEXT);
        pl_text(&ink_mid, cx, y + 104, ink_item_title(item, words, sizeof(words)), INK_TEXT, RK_TILE - 12);
    }
    pl_ring(x, y, x + RK_TILE, y + RK_TILE, 14, 1, 0xffffffU, 44U);
}

/* The wall: squares four across, the chosen row second from the top at the
 * most, the row after it half in sight under the dock. */
static void rk_wall_page(const struct fk *s) {
    static int from, to;
    u32 front = hr_front(), at = s->sel < front ? s->sel : 0U;
    int rows = ((int)front + 3) / 4, row = (int)at / 4;
    int first = row > 0 ? row - 1 : 0;
    if (first > rows - 2) first = rows > 2 ? rows - 2 : 0;
    int want = first * RK_PITCH, gone = s->off < 0 ? -s->off : s->off;
    if (want != to) from = gone ? to : want, to = want;
    int scroll = to - (to - from) * gone / 256;
    fk_gradient(0, 0, FW, FH, RK_PAGE(0x171a26U), RK_END);
    for (u32 i = 0U; i < front; i++) {
        int x = 13 + (int)(i % 4U) * 176, y = 10 + (int)(i / 4U) * RK_PITCH - scroll;
        if (y >= FH || y + RK_TILE <= 0) continue;
        if (i == s->sel) {
            pl_shadow(x - 4, y - 4, x + RK_TILE + 4, y + RK_TILE + 4, 17, 6, 12, 190U);
            rk_painted(i, x, y);
            int grow = 5 + gone * 6 / 256;
            pl_ring(x - grow, y - grow, x + RK_TILE + grow, y + RK_TILE + grow, 14 + grow, 3, RK_CREAM, 256U);
        } else {
            rk_painted(i, x, y);
        }
    }
    rk_dock(s, front, 150U);
}

/* The chosen cover, very soft and dim, behind a console's games: made small and
 * drawn four times its size. */
#define RK_BW 180
#define RK_BH 110
/* The scraper's picture of the game in play (its Screenshots, off unless the
 * person turned them on), read once no press waits. */
static u32 rk_shot[RK_BW * RK_BH], rk_shot_of = ITEM_NONE;
static int rk_shot_there;
static __attribute__((noinline, minsize)) int details_shot(u32 item, struct art_entry *to);

static void rk_shot_read(u32 item) {
    struct art_entry snap;
    u32 w, h;
    rk_shot_of = item, rk_shot_there = 0;
    if (!details_shot(item, &snap) || (w = snap.width) < 16U || (h = snap.height) < 16U ||
        read_exact(art_pix_fd, picture_blocks, art_bytes(w, h), art_offset(&snap, 0)))
        goto done;
    art_draw(bs_large, w, picture_blocks, w, h);
    for (u32 y = 0U; y < RK_BH; y++)
        for (u32 x = 0U; x < RK_BW; x++)
            rk_shot[y * RK_BW + x] =
                ink_mix(bs_large[y * h / RK_BH * w + x * w / RK_BW], 0x07080cU, 140U);
    rk_shot_there = 1;
done: /* the selected game's picture was in that room: it is read again */
    picture_item = ITEM_NONE;
    picture_width = picture_height = 0U;
    picture_has_about = 0;
}

static void rk_backdrop(u32 item, u32 hue) {
    static u32 small[RK_BW * RK_BH], of = ITEM_NONE, of_theme;
    if (item == rk_shot_of && rk_shot_there) {
        for (int y = 0; y < FH; y++) {
            const u32 *from = rk_shot + (y / 4 < RK_BH ? y / 4 : RK_BH - 1) * RK_BW;
            u32 *out = ink_to + y * ink_w;
            for (int x = 0; x < FW; x++) out[x] = from[x / 4];
        }
        return;
    }
    /* The other two themes keep the console's own ground behind its games. */
    const u32 *art = !look_theme && item < ITEM_MEDIA ? rk_pixels(item) : 0;
    u32 key = art ? item : ITEM_NONE - 1U - hue % 997U;
    if (of != key || of_theme != look_theme) {
        u32 cell[5][5];
        of = key, of_theme = look_theme;
        if (look_theme) {
            rk_ground(hue, small, RK_BW, RK_BH);
            goto made;
        }
        for (u32 j = 0U; j < 5U; j++)
            for (u32 i = 0U; i < 5U; i++) {
                u32 r = 0U, g = 0U, b = 0U;
                for (u32 y = 0U; art && y < BS_PIX / 5U; y += 3U)
                    for (u32 x = 0U; x < BS_PIX / 5U; x += 3U) {
                        u32 p = art[(j * (BS_PIX / 5U) + y) * BS_PIX + i * (BS_PIX / 5U) + x];
                        r += p >> 16 & 255U, g += p >> 8 & 255U, b += p & 255U;
                    }
                u32 count = ((BS_PIX / 5U + 2U) / 3U) * ((BS_PIX / 5U + 2U) / 3U);
                cell[j][i] = art ? (r / count) << 16 | (g / count) << 8 | b / count
                                 : ink_mix(hue, INK_PAPER, (j + i) * 24U);
            }
        for (u32 y = 0U; y < RK_BH; y++)
            for (u32 x = 0U; x < RK_BW; x++) {
                u32 fx = x * 4U * 256U / (RK_BW - 1U), fy = y * 4U * 256U / (RK_BH - 1U);
                u32 i = fx >> 8 > 3U ? 3U : fx >> 8, j = fy >> 8 > 3U ? 3U : fy >> 8;
                u32 ax = fx - i * 256U, ay = fy - j * 256U;
                u32 top = ink_mix(cell[j][i], cell[j][i + 1U], ax);
                u32 low = ink_mix(cell[j + 1U][i], cell[j + 1U][i + 1U], ax);
                small[y * RK_BW + x] = ink_mix(ink_mix(top, low, ay), 0x07080cU, 130U);
            }
    }
made:
    for (int y = 0; y < FH; y++) {
        const u32 *from = small + (y / 4 < RK_BH ? y / 4 : RK_BH - 1) * RK_BW;
        u32 *out = ink_to + y * ink_w;
        for (int x = 0; x < FW; x++) out[x] = from[x / 4];
    }
}

/* Name and what is known of it, at the foot of a console's games. */
static int lk_spins(void) {
    return view == VIEW_GAMES && current_count() && active_system < catalog.system_count &&
           rk_disc_system(active_system);
}

static void rk_about(int cx, int y, int room) {
    struct fk_game game;
    char told[120];
    if (!fk_game(&game)) return;
    hr_told(&game, told, sizeof(told));
    pl_text(&ink_big, cx, y, game.name, INK_TEXT, room);
    pl_text(&ink_small, cx, y + 30, told, 0xc4c9d8U, room);
}

static void rk_games(const struct fk *s) {
    u32 base = catalog_system_first(active_system), n = s->count, sel = s->sel;
    u32 hue = bs_hue(catalog_system_name(active_system));
    int off = s->off, gone = off < 0 ? -off : off;
    /* Turned a good part round at the press; at rest upright, until the
     * buttons have rested and it starts to turn, once round in six seconds. */
    int turn = off * 190 + (256 - s->enter) * 160 + (int)(s->spin % 6000U * 65536U / 6000U);
    int open = 256 - gone < s->enter ? 256 - gone : s->enter;
    char count[24], view_name[8];
    rk_backdrop(base + sel, hue);
    for (int y = 300; y < FH; y++) ink_fill(0, y, FW, y + 1, 0x05060aU, (u32)(y - 300));
    rk_tabs(active_system);
    u32 m = append_number(count, 0U, sel + 1U);
    count[m++] = ' ', count[m++] = '/', count[m++] = ' ';
    m = append_number(count, m, n);
    count[m] = 0;
    u32 h = 0U;
    for (const char *w = rk_ways[(rk_way + 1U) % 3U]; *w && h < 7U; w++) view_name[h++] = *w;
    view_name[h] = 0;
    if (rk_way == 0U) { /* large */
        for (int far = 2; far >= 0; far--)
            for (int side = -1; side <= 1; side += 2) {
                int i = (int)sel + side * far;
                if (i < 0 || i >= (int)n || (!far && side > 0)) continue;
                int k = side * far * 256 + off, a = k < 0 ? -k : k;
                /* Size and place follow how far it still is from the middle. */
                int r = a < 256 ? 128 - a * 56 / 256 : 72 - (a - 256) * 16 / 256;
                int x = FW / 2 + (a < 256 ? k * 258 / 256 : (k < 0 ? -1 : 1) * (258 + (a - 256) * 112 / 256));
                rk_media(base + (u32)i, x, 198, r, far ? 0 : turn, far ? 256 : open);
            }
        rk_about(FW / 2, 348, FW - 60);
        rk_counter(FW - 60, count);
    } else if (rk_way == 1U) { /* grid */
        u32 first = sel / 15U * 15U;
        for (u32 i = first; i < n && i < first + 15U; i++) {
            int x = 84 + (int)((i - first) % 5U) * 138, y = 110 + (int)((i - first) / 5U) * 116;
            if (i != sel) rk_media(base + i, x, y, 50, 0, 256);
        }
        int x = 84 + (int)((sel - first) % 5U) * 138, y = 110 + (int)((sel - first) / 5U) * 116;
        int big = 62 - gone * 12 / 256;
        pl_box(x - big - 6, y - big - 6, x + big + 6, y + big + 6, 18, RK_CREAM, RK_CREAM, 46U);
        pl_ring(x - big - 6, y - big - 6, x + big + 6, y + big + 6, 18, 2, RK_CREAM, 256U);
        rk_media(base + sel, x, y, big - 2, turn, open);
        struct fk_game game;
        if (fk_game(&game)) pl_text(&ink_mid, FW / 2 + 44, 413, game.name, INK_TEXT, 360);
        rk_counter(FW - 60, count);
    } else { /* names, the chosen one large beside them */
        struct fk_row row;
        u32 first = sel > 4U ? sel - 4U : 0U;
        if (n > 8U && first > n - 8U) first = n - 8U;
        if (n <= 8U) first = 0U;
        for (u32 i = 0U; i < 8U && first + i < n; i++) {
            int y = 78 + (int)i * 40, lit = first + i == sel;
            if (!fk_row(first + i, &row)) continue;
            if (lit) {
                pl_shadow(14, y - 18, 370, y + 18, 13, 4, 10, 120U);
                pl_box(14, y - 18, 370, y + 18, 13, RK_WARM, RK_FOOT(0xb06028U, 100U), 236U);
            }
            int right = 354;
            if (row.star) ink_icon(right - 8, y, XI_STAR, 14, lit ? RK_ON : RK_WARM), right -= 22;
            if (lit) (void)ink_text(&ink_small, 30, y, row.name, RK_ON, right - 30);
            else {
                (void)ink_text(&ink_small, 31, y + 1, row.name, 0x07080cU, right - 30);
                (void)ink_text(&ink_small, 30, y, row.name, INK_TEXT, right - 30);
            }
        }
        rk_media(base + sel, 546 + off * 90 / 256, 206, 138, turn, open);
        struct fk_game game;
        char told[120];
        if (fk_game(&game)) {
            hr_told(&game, told, sizeof(told));
            pl_text(&ink_small, 546, 376, told, INK_TEXT, 330);
        }
        rk_counter(546, count);
    }
    rk_hint(view_name);
}

/* Collections as piles: the first three games of each, and how many. */
#define RK_PILES 24U
static struct { u32 item[3], games; u8 read; } rk_pile[RK_PILES];
static u32 rk_piles_due = ITEM_NONE;

static int rk_pile_line(char *line, u32 length, void *context) {
    u32 at = *(u32 *)context, item;
    if (!item_line_well_formed(line, length)) return 0;
    item = find_item(line, length);
    if (item >= ITEM_MEDIA) return 0;
    if (rk_pile[at].games < 3U) rk_pile[at].item[rk_pile[at].games] = item;
    rk_pile[at].games++;
    return 0;
}

static int more_due(void) {
    if (view == VIEW_COLLECTIONS) return rk_piles_due != ITEM_NONE;
    if (view != VIEW_GAMES) return 0;
    return pictures_installed && selected_game() < ITEM_MEDIA && selected_game() != rk_shot_of;
}

static void more_read(void) {
    if (view == VIEW_GAMES) {
        rk_shot_read(selected_game());
        return;
    }
    u32 at = rk_piles_due;
    char path[COLLECTION_PATH_BYTES];
    rk_piles_due = ITEM_NONE;
    rk_pile[at].games = 0U, rk_pile[at].read = 1U;
    collection_path(collection_file[at], COLLECTION_SUFFIX, path);
    (void)walk_addresses(path, rk_pile_line, &at);
}

/* A game as its box, standing: the cover's middle, or its label. */
static void rk_box(u32 item, int cx, int cy, int w, int h) {
    const u32 *art = rk_pixels(item);
    int x = cx - w / 2, y = cy - h / 2;
    pl_shadow(x, y, x + w, y + h, 6, 4, 9, 170U);
    if (art) {
        int sw = BS_PIX * w / h;
        pl_blit(x, y, w, h, 6, art, BS_PIX, BS_PIX, (BS_PIX - sw) / 2, 0, sw, BS_PIX, 1);
    } else {
        rk_label(item, x, y, w, h, 6);
    }
    pl_ring(x, y, x + w, y + h, 6, 1, 0xffffffU, 70U);
}

static void rk_piles(const struct fk *s) {
    u32 first = s->sel / 6U * 6U;
    int gone = s->off < 0 ? -s->off : s->off;
    char words[96], line[24];
    fk_gradient(0, 0, FW, FH, RK_PAGE(0x141622U), RK_END);
    for (int y = 62; y < FH; y += 26)
        for (int x = 14; x < FW; x += 26) ink_fill(x, y, x + 2, y + 2, 0xffffffU, 30U);
    const char *head = ink_place(s->root, words, sizeof(words));
    pl_pill(20, 26, ink_width(&ink_small, head) + 30, 32, 1, 0xc8b4f4U);
    (void)ink_text(&ink_small, 35, 26, head, 0x1a1030U, 460);
    (void)ink_status(FW - 16, 26, INK_TEXT);
    rk_piles_due = ITEM_NONE;
    for (u32 i = first; i < s->count && i < first + 6U; i++) {
        int x = 18 + (int)((i - first) % 3U) * 232, y = 52 + (int)((i - first) / 3U) * 192;
        int lit = i == s->sel, spread = lit ? 256 - gone : 0;
        if (lit) {
            pl_shadow(x, y, x + 220, y + 186, 20, 6, 14, 170U);
            pl_box(x, y, x + 220, y + 186, 20, 0x5c5484U, 0x3c3660U, 256U);
        }
        u32 games = i < RK_PILES && rk_pile[i].read ? rk_pile[i].games : 0U;
        if (i < RK_PILES && !rk_pile[i].read && rk_piles_due == ITEM_NONE) rk_piles_due = i;
        u32 n = games < 3U ? games : 3U;
        for (int k = (int)n - 1; k >= 0; k--) { /* the first on top */
            int side = k == 1 ? -1 : k == 2 ? 1 : 0;
            int cx = x + 110 + side * (40 + 16 * spread / 256);
            rk_box(rk_pile[i].item[k], cx, y + 68 + (side ? 6 : 0), side ? 72 : 84, side ? 96 : 112);
        }
        if (!n) ink_icon(x + 110, y + 68, ink_item_icon(item_on_row(i)), 56, INK_SOFT);
        pl_text(&ink_mid, x + 110, y + 146, ink_item_title(item_on_row(i), words, sizeof(words)),
                INK_TEXT, 204);
        if (i < RK_PILES && rk_pile[i].read) {
            rk_count(games, line);
            (void)fk_text_c(&ink_small, x + 110, y + 170, line, 0xc4c0dcU, 204);
        }
    }
}

/* A list of the menu or of games: rounded rows on the same dark ground, the
 * chosen game large beside its names. */
static void rk_list(const struct fk *s) {
    struct fk_row row;
    char words[96];
    int games = hr_games();
    u32 first = s->sel > 4U ? s->sel - 4U : 0U;
    if (s->count > 8U && first > s->count - 8U) first = s->count - 8U;
    if (s->count <= 8U) first = 0U;
    int right_edge = games ? 420 : FW - 20;
    fk_gradient(0, 0, FW, FH, RK_PAGE(0x1a1d2cU), RK_END);
    for (int y = 62; y < FH; y += 26)
        for (int x = 14; x < FW; x += 26) ink_fill(x, y, x + 2, y + 2, 0xffffffU, 20U);
    const char *head = ink_place(s->root, words, sizeof(words));
    pl_pill(20, 28, ink_width(&ink_small, head) + 30, 32, 1, RK_WARM);
    (void)ink_text(&ink_small, 35, 28, head, RK_ON, 460);
    (void)ink_status(FW - 16, 28, INK_TEXT);
    for (u32 i = 0U; i < 8U && first + i < s->count; i++) {
        int y = 76 + (int)i * 46, lit = first + i == s->sel;
        if (!fk_row(first + i, &row)) continue;
        if (lit) {
            pl_shadow(20, y - 21, right_edge, y + 21, 14, 4, 10, 140U);
            pl_box(20, y - 21, right_edge, y + 21, 14, RK_WARM, RK_FOOT(0xc06028U, 100U), 256U);
        } else {
            pl_box(20, y - 21, right_edge, y + 21, 14, 0xffffffU, 0xffffffU, 10U);
        }
        u32 ink = lit ? RK_ON : row.muted ? INK_SOFT : INK_TEXT;
        int x = 36, right = right_edge - 16;
        if (!games) ink_icon(46, y, row.icon, 22, ink), x = 72;
        else if (row.star) ink_icon(right - 8, y, XI_STAR, 14, lit ? RK_ON : RK_WARM), right -= 22;
        if (row.value[0]) right = fk_text_r(&ink_small, right, y, row.value, ink, 240) - 12;
        (void)ink_text(&ink_mid, x, y, row.name, ink, right - x);
    }
    if (!games || !s->count) return;
    u32 item = item_on_row(s->sel);
    if (item >= ITEM_MEDIA) return;
    rk_media(item, 570, 200, 124, 0, 256);
    struct fk_game game;
    char told[120];
    if (fk_game(&game)) {
        hr_told(&game, told, sizeof(told));
        pl_text(&ink_small, 570, 362, told, INK_TEXT, 280);
    }
}

/* Select changes the view; the new one comes in as a new page does. */
static int rk_select(int *redraw) {
    u64 held[12] = {0};
    if (!look_screen()) return 0;
    /* With the four shoulders, Select is the menu's lock. */
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 && held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64))
        return 0;
    if (view == VIEW_GAMES) look_choose_view(rk_wall * 3U + (rk_way + 1U) % 3U);
    else if (hr_carousel()) look_choose_view((look_view + 3U) % 6U);
    else return 0;
    fk_at.view = ~0U;
    reset_selected_text_scroll();
    *redraw = 1;
    return 1;
}
