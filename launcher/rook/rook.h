/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Rook's screens (docs: apps/rook/README.md), drawn inside harrier's program:
 *   Home      a page for each console with a fan of its discs or cartridges,
 *             or (Select) a wall of painted console tiles
 *   A console its games as large discs, a grid of them, or names beside one
 *             large disc (Select goes round the three)
 * L1 and R1 go to the next console everywhere. A movement is one eased run of
 * LK_MS from the press; a new press starts it again from where it got to, and
 * nothing moves at rest. All shapes are our own; the pictures are the card's. */

static u32 rk_wall, rk_way; /* Home: the wall. A console: large, grid, names */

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

/* A disc `r` in radius carrying the game's cover, turned by `turn` (65536 is
 * once round). Without a cover it has the console's colour and the name. */
static void rk_disc(u32 item, int cx, int cy, int r, int turn) {
    const u32 *art = rk_pixels(item);
    u32 hue = bs_hue(catalog_system_name(catalog_entry_system(item)));
    ink_disc((float)cx, (float)(cy + r / 16), (float)(r + 3), 0x07080cU);
    ink_disc((float)cx, (float)cy, (float)(r + 2), 0xd9dde8U);
    ink_disc((float)cx, (float)cy, (float)(r - 2), art ? 0x20242eU : hue);
    if (art) {
        int c = fk_cos(turn), s = fk_sin(turn), in = r - 3;
        int step = (BS_PIX << 15) / (2 * in); /* cover pixels a screen pixel, 16.16 halved */
        for (int dy = -in; dy <= in; dy++) {
            int y = cy + dy;
            if (y < ink_top || y >= ink_end) continue;
            int wide = 0;
            while ((wide + 1) * (wide + 1) + dy * dy <= in * in) wide++;
            for (int dx = -wide; dx <= wide; dx++) {
                if (cx + dx < 0 || cx + dx >= ink_w) continue;
                int u = (dx * c + dy * s) >> 15, v = (dy * c - dx * s) >> 15;
                int px = BS_PIX / 2 + (u * step >> 14), py = BS_PIX / 2 + (v * step >> 14);
                px = px < 0 ? 0 : px >= BS_PIX ? BS_PIX - 1 : px;
                py = py < 0 ? 0 : py >= BS_PIX ? BS_PIX - 1 : py;
                ink_to[y * ink_w + cx + dx] = art[py * BS_PIX + px];
            }
        }
        /* The light lies still on the turning disc. */
        for (int dy = -in; dy <= 0; dy++) {
            int y = cy + dy, x = cx - dy / 2 - in / 3;
            if (y >= ink_top && y < ink_end) ink_fill(x, y, x + in / 4, y + 1, 0xffffffU, 34U);
        }
    } else if (r > 50) {
        char words[96];
        (void)fk_text_c(&ink_small, cx, cy + r / 2,
                        ink_name(catalog_entry_name(item), words, sizeof(words)), INK_TEXT, r * 3 / 2);
    }
    ink_disc((float)cx, (float)cy, (float)(r / 5), 0xc3c8d6U);
    ink_disc((float)cx, (float)cy, (float)(r / 9), 0x0b0d13U);
}

/* A cartridge as tall as 2r, the cover its label. `open` (0..256) is how far it
 * has turned to face us. */
static void rk_cart(u32 item, int cx, int cy, int r, int open) {
    const u32 *art = rk_pixels(item);
    u32 system = catalog_entry_system(item), hue = bs_hue(catalog_system_name(system));
    int grey = bs_named(catalog_system_name(system), "GAME BOY") ||
               bs_named(catalog_system_name(system), "NES FAMICOM") ||
               bs_named(catalog_system_name(system), "SNES");
    u32 body = grey ? 0x8b8f9cU : 0x363b4aU;
    int half = r * 7 / 8 * (64 + open * 3 / 4) / 256, h = r;
    if (half < 8) half = 8;
    ink_box(cx - half - 2, cy - h - 2, cx + half + 2, cy + h + 4, r / 8 + 2, 0x07080cU);
    ink_box(cx - half, cy - h, cx + half, cy + h, r / 8, body);
    for (int i = 0; i < 4; i++) /* the grip */
        ink_fill(cx - half * 2 / 3, cy - h + 5 + i * (r / 12 + 1), cx + half * 2 / 3,
                 cy - h + 5 + i * (r / 12 + 1) + r / 30 + 1, 0x000000U, 70U);
    int lw = half * 2 - half / 4, top = cy - h + r * 9 / 20, high = r * 27 / 20;
    int left = cx - lw / 2;
    ink_box(left - 2, top - 2, left + lw + 2, top + high + 2, 6, 0x12141bU);
    for (int y = 0; y < high; y++) {
        if (top + y < ink_top || top + y >= ink_end) continue;
        u32 *out = ink_to + (top + y) * ink_w;
        const u32 *from = art ? art + (BS_PIX / 12 + y * (BS_PIX * 10 / 12) / high) * BS_PIX : 0;
        for (int x = 0; x < lw; x++)
            if (left + x >= 0 && left + x < ink_w) out[left + x] = from ? from[x * BS_PIX / lw] : hue;
    }
    if (!art && r > 50) {
        char words[96];
        (void)fk_text_c(&ink_small, cx, top + high / 2,
                        ink_name(catalog_entry_name(item), words, sizeof(words)), INK_TEXT, lw - 6);
    }
}

static void rk_media(u32 item, int cx, int cy, int r, int turn, int open) {
    if (rk_disc_system(catalog_entry_system(item))) rk_disc(item, cx, cy, r, turn);
    else rk_cart(item, cx, cy, r, open);
}

/* The short name three times as large as the menu's big letters allow. */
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
    ink_mask(cx - 216, cy - 32, mask, 240, 36, 432, 65, tone, 256U);
}

/* Small shapes drifting across the page's dark, the same for each console. */
static void rk_specks(u32 system, u32 tone, int slide) {
    u32 seed = system * 2654435761U + 12345U;
    for (int i = 0; i < 46; i++) {
        seed = seed * 1103515245U + 12345U;
        int x = (int)(seed >> 8) % FW, y = 56 + (int)(seed >> 19) % 330, n = 3 + (int)(seed & 5U);
        x = (x + slide / (2 + (i & 3)) + 4 * FW) % FW;
        if (i % 3 == 0) ink_disc((float)x, (float)y, (float)n, tone);
        else if (i % 3 == 1) fk_line(x - n, y - n, x + n, y + n, 2, tone), fk_line(x + n, y - n, x - n, y + n, 2, tone);
        else ink_box(x - n, y - n, x + n, y + n, 1, tone);
    }
}

/* "n GAMES" */
static void rk_count(u32 games, char *out) {
    u32 m = append_number(out, 0U, games);
    for (const char *w = games == 1U ? " GAME" : " GAMES"; *w; w++) out[m++] = *w;
    out[m] = 0;
}

static void rk_hint(int x, const char *words) {
    (void)fk_text_r(&ink_small, x, 424, words, INK_SOFT, 340);
}

static void rk_page(const struct fk *s) {
    u32 front = hr_front(), at = s->sel < front ? s->sel : 0U, item = item_on_row(at);
    int inside = s->sel >= front, slide = inside ? 0 : s->off * 300 / 256;
    char words[96], line[24];
    if (!(item >= ITEM_SYSTEM && item < ITEM_CATEGORY)) {
        ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
        hr_thing(at, FW / 2 + slide, 200, 208, !inside);
        (void)fk_text_c(&ink_big, FW / 2, 330, ink_item_title(item, words, sizeof(words)), INK_TEXT, 600);
        (void)ink_status(FW - 16, 22, INK_TEXT);
        hr_dock(s, front);
        return;
    }
    u32 system = item & ITEM_INDEX, games = catalog_system_entry_count(system);
    u32 base = catalog_system_first(system), hue = bs_hue(catalog_system_name(system));
    fk_gradient(0, 0, FW, FH, ink_mix(hue, 0x07080cU, 190U), 0x07080cU);
    rk_specks(system, ink_mix(hue, 0x07080cU, 130U), slide);
    hr_tabs(system);
    rk_title(FW / 2 + slide, 104, ink_system(catalog_system_name(system), words, sizeof(words)),
             INK_TEXT);
    rk_count(games, line);
    (void)fk_text_c(&ink_small, FW / 2 + slide, 150, line, INK_SOFT, 300);
    /* The fan: opening from the middle, the front one last. */
    u32 n = games < 7U ? games : 7U;
    int open = 256 - (s->off < 0 ? -s->off : s->off);
    if (open > s->enter) open = s->enter;
    if (open < 0) open = 0;
    int mid = (int)n / 2;
    for (int far = mid; far >= 0; far--)
        for (int side = -1; side <= 1; side += 2) {
            int i = mid + side * far;
            if (i < 0 || i >= (int)n || (!far && side > 0)) continue;
            int k = side * far;
            rk_media(base + (u32)i, FW / 2 + k * 84 * open / 256 + slide / 3,
                     270 + far * far * 6 * open / 256, 96 - far * 10, k * 2600 * open / 256, 256);
        }
    if (random_scope() != RANDOM_NONE) {
        ink_box(24, 62, 140, 92, 15, ink_mix(hue, 0x07080cU, 60U));
        (void)fk_text_c(&ink_small, 82, 77, "X  RANDOM", INK_TEXT, 108);
    }
    (void)ink_status(FW - 16, 77, INK_TEXT);
    rk_hint(FW - 14, "SELECT  WALL");
    hr_dock(s, front);
}

/* A console's tile on the wall: a painted country of its colour. */
static void rk_painted(u32 system, int x, int y, int w, int h) {
    const char *name = catalog_system_name(system);
    u32 hue = bs_hue(name), seed = system * 2654435761U;
    char words[96], line[24];
    for (int r = 0; r < h; r++)
        ink_fill(x, y + r, x + w, y + r + 1, ink_mix(ink_mix(hue, 0xffe9c0U, 120U), hue, (u32)(r * 256 / h)), 256U);
    int sun = 22 + (int)(seed >> 8) % (w / 6); /* at one side, clear of the name */
    ink_disc((float)(x + (seed >> 4 & 1U ? sun : w - sun)), (float)(y + 24 + (int)(seed >> 20) % 12),
             15.0f, 0xfff2cfU);
    for (int k = 0; k < 3; k++) {
        u32 tone = ink_mix(hue, 0x0a0d18U, 60U + (u32)k * 70U);
        for (int c = 0; c < w; c++) {
            int top = h * (8 + 3 * k) / 16 +
                      (fk_sin(c * (210 + k * 90) + (int)(seed >> (k * 5)) % 60000) * (16 - k * 3) >> 15);
            ink_fill(x + c, y + top, x + c + 1, y + h, tone, 256U);
        }
    }
    const char *shown = ink_system(name, words, sizeof(words));
    (void)fk_text_c(&ink_mid, x + w / 2 + 1, y + h / 2 - 5, shown, 0x07080cU, w - 12);
    (void)fk_text_c(&ink_mid, x + w / 2, y + h / 2 - 6, shown, INK_TEXT, w - 12);
    rk_count(catalog_system_entry_count(system), line);
    (void)fk_text_c(&ink_small, x + w / 2, y + h - 16, line, INK_TEXT, w - 12);
}

static void rk_wall_page(const struct fk *s) {
    u32 front = hr_front(), at = s->sel < front ? s->sel : 0U, first = at / 9U * 9U;
    ink_fill(0, 0, FW, FH, 0x0b0c11U, 256U);
    for (u32 i = first; i < front && i < first + 9U; i++) {
        int x = 12 + (int)((i - first) % 3U) * 234, y = 14 + (int)((i - first) / 3U) * 122;
        int grow = i == s->sel ? 6 - (s->off < 0 ? -s->off : s->off) * 6 / 256 : 0;
        u32 item = item_on_row(i);
        if (i == s->sel) ink_box(x - grow - 4, y - grow - 4, x + 228 + grow + 4, y + 114 + grow + 4, 8, INK_TEXT);
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
            rk_painted(item & ITEM_INDEX, x - grow, y - grow, 228 + 2 * grow, 114 + 2 * grow);
        else {
            char words[96];
            ink_box(x, y, x + 228, y + 114, 4, 0x20242eU);
            (void)fk_text_c(&ink_mid, x + 114, y + 57, ink_item_title(item, words, sizeof(words)),
                            INK_TEXT, 210);
        }
    }
    hr_dock(s, front);
}

/* The chosen cover, very soft and dim, behind a console's games: made small and
 * drawn four times its size. */
#define RK_BW 180
#define RK_BH 110
static void rk_backdrop(u32 item, u32 hue) {
    static u32 small[RK_BW * RK_BH], of = ITEM_NONE;
    const u32 *art = item < ITEM_MEDIA ? rk_pixels(item) : 0;
    u32 key = art ? item : ITEM_NONE - 1U - hue % 997U;
    if (of != key) {
        u32 cell[5][5];
        of = key;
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
    for (int y = 0; y < FH; y++) {
        const u32 *from = small + (y / 4 < RK_BH ? y / 4 : RK_BH - 1) * RK_BW;
        u32 *out = ink_to + y * ink_w;
        for (int x = 0; x < FW; x++) out[x] = from[x / 4];
    }
}

/* Name and what is known of it, at the foot of a console's games. */
static void rk_about(int cx, int y, int room) {
    struct fk_game game;
    char told[120];
    if (!fk_game(&game)) return;
    hr_told(&game, told, sizeof(told));
    (void)fk_text_c(&ink_big, cx, y, game.name, INK_TEXT, room);
    (void)fk_text_c(&ink_small, cx, y + 34, told, INK_SOFT, room);
}

static void rk_games(const struct fk *s) {
    u32 base = catalog_system_first(active_system), n = s->count, sel = s->sel;
    u32 hue = bs_hue(catalog_system_name(active_system));
    int off = s->off, gone = off < 0 ? -off : off;
    /* Turned a good part round at the press, at rest upright. */
    int turn = off * 190 + (256 - s->enter) * 160;
    int open = 256 - gone < s->enter ? 256 - gone : s->enter;
    char words[96], count[24];
    rk_backdrop(base + sel, hue);
    hr_tabs(active_system);
    u32 m = append_number(count, 0U, sel + 1U);
    count[m++] = '/';
    m = append_number(count, m, n);
    count[m] = 0;
    if (rk_way == 0U) { /* large */
        for (int far = 2; far >= 0; far--)
            for (int side = -1; side <= 1; side += 2) {
                int i = (int)sel + side * far;
                if (i < 0 || i >= (int)n || (!far && side > 0)) continue;
                int k = side * far * 256 + off, a = k < 0 ? -k : k;
                /* Size and height follow how far it still is from the middle. */
                int r = a < 256 ? 124 - a * 56 / 256 : 68 - (a - 256) * 16 / 256;
                int x = FW / 2 + (a < 256 ? k * 232 / 256 : (k < 0 ? -1 : 1) * (232 + (a - 256) * 112 / 256));
                rk_media(base + (u32)i, x, 214, r, k ? 0 : turn, 256 - (far ? 0 : gone / 2));
                if (!far) rk_media(base + (u32)i, x, 214, r, turn, open);
            }
        rk_about(FW / 2, 372, FW - 60);
        (void)fk_text_r(&ink_small, FW - 14, 72, count, INK_SOFT, 100);
    } else if (rk_way == 1U) { /* grid */
        u32 first = sel / 15U * 15U;
        for (u32 i = first; i < n && i < first + 15U; i++) {
            int x = 84 + (int)((i - first) % 5U) * 138, y = 122 + (int)((i - first) / 5U) * 100;
            if (i == sel) continue;
            rk_media(base + i, x, y, 46, 0, 256);
        }
        int x = 84 + (int)((sel - first) % 5U) * 138, y = 122 + (int)((sel - first) / 5U) * 100;
        ink_disc((float)x, (float)y, (float)(62 - gone * 10 / 256), INK_HUE);
        rk_media(base + sel, x, y, 58 - gone * 12 / 256, turn, open);
        struct fk_game game;
        if (fk_game(&game))
            (void)ink_text(&ink_mid, 30, 418, game.name, INK_TEXT, 400);
    } else { /* names, the chosen disc large */
        struct fk_row row;
        u32 first = sel > 4U ? sel - 4U : 0U;
        if (n > 9U && first > n - 9U) first = n - 9U;
        if (n <= 9U) first = 0U;
        for (u32 i = 0U; i < 9U && first + i < n; i++) {
            int y = 82 + (int)i * 36, lit = first + i == sel;
            if (!fk_row(first + i, &row)) continue;
            if (lit) ink_box(16, y - 17, 356, y + 17, 17, INK_HUE);
            int right = 340;
            if (row.star) ink_icon(right - 8, y, XI_STAR, 14, lit ? INK_PAPER : INK_HUE), right -= 22;
            (void)ink_text(&ink_small, 30, y, row.name, lit ? INK_PAPER : INK_TEXT, right - 30);
        }
        rk_media(base + sel, 540 + off * 90 / 256, 200, 128, turn, open);
        struct fk_game game;
        char told[120];
        if (fk_game(&game)) {
            hr_told(&game, told, sizeof(told));
            (void)fk_text_c(&ink_small, 540, 362, told, INK_TEXT, 344);
        }
        (void)fk_text_c(&ink_small, 540, 392, count, INK_SOFT, 100);
    }
    (void)words;
    char view_hint[32] = "SELECT  ";
    u32 h = 8U;
    for (const char *w = rk_ways[(rk_way + 1U) % 3U]; *w; w++) view_hint[h++] = *w;
    view_hint[h] = 0;
    rk_hint(FW - 14, view_hint);
}

/* Select changes the view; the new one comes in as a new page does. */
static int rk_select(int *redraw) {
    u64 held[12] = {0};
    if (!look_screen()) return 0;
    /* With the four shoulders, Select is the menu's lock. */
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 && held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64))
        return 0;
    if (view == VIEW_GAMES) rk_way = (rk_way + 1U) % 3U;
    else if (hr_carousel()) rk_wall ^= 1U;
    else return 0;
    fk_at.view = ~0U;
    reset_selected_text_scroll();
    *redraw = 1;
    return 1;
}
