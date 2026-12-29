/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Treecreeper: the menu as a tree drawn in text characters
 * (apps/treecreeper/README.md). The roots are its branches, a new page's wood
 * grows outward character by character, and it gains leaves and blossoms as the
 * person plays. The idea of a tree grown in characters is cbonsai's, by John
 * Allbritten (gitlab.com/jallbrit/cbonsai). No code or art of it is here.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file only draws, and says where Left and Right go
 * on the front page. 80x40 cells of 9x12 pixels, a letter over 2x2 of them. It
 * keeps what stands in each cell and what is on the screen, so a change writes
 * the cells that differ and nothing else: no second screen, no wallpaper. At
 * rest nothing wakes. Part of bird-launcher.c. */

/* How long the wood of a new page takes to grow, and leaves to unfurl.
 * 0: everything is there at once. */
#ifndef TC_GROW_MS
#define TC_GROW_MS 500U
#endif
#define TC_FRAME_MS 16U

#define TC_COLUMNS 80
#define TC_ROWS 40
#define TC_W 9
#define TC_H 12
#define TC_WOOD 100U      /* wood grows over ranks 1..TC_WOOD, leaves above */
#define TC_MARKER "/run/bird/application-contract-ready"
#define TC_CACHE "/run/bird/treecreeper-grown"

/* A cell: what it shows in the low 12 bits, then its two colours. */
#define TC_CODE 0xfffU
#define TC_FG(colour) ((u32)(colour) << 12)
#define TC_BG(colour) ((u32)(colour) << 16)
#define TC_LETTER (1U << 20)  /* the top left of a letter's four cells */
#define TC_COVERED (1U << 21) /* one of the other three: draws nothing */
#define TC_WIDE (1U << 22)    /* half of a wide glyph */
#define TC_RIGHT (1U << 23)
#define TC_PICTURE (1U << 24) /* a game's picture stands here */

enum { TC_BLACK, TC_IVORY, TC_DIM, TC_AMBER, TC_BARK, TC_HEART, TC_LEAF, TC_LIGHT,
       TC_DEEP, TC_BLOSSOM, TC_POT, TC_SOIL, TC_MOSS, TC_RED, TC_BIRD };

static const u32 tc_colour[16] = {
    0x000000, 0xe8e2cf, 0x746f64, 0xf0c060, 0xb07a4c, 0x6e4a32, 0x5f9b46, 0x92c25a,
    0x3b7038, 0xf2a7c3, 0x8d93a0, 0x6b5a45, 0x5a7a3a, 0xd9685a, 0xd8b48a,
};

/* Our own tree characters, 9x12: each row's high bit is the left pixel. */
static const u16 tc_shape[][12] = {
    {0},                                                                  /* ' ' */
    {0x003, 0x007, 0x006, 0x00c, 0x01c, 0x018, 0x030, 0x070, 0x060, 0x0c0, 0x1c0, 0x180}, /* / */
    {0x180, 0x1c0, 0x0c0, 0x060, 0x070, 0x030, 0x018, 0x01c, 0x00c, 0x006, 0x007, 0x003}, /* \ */
    {0x030, 0x030, 0x030, 0x030, 0x030, 0x030, 0x030, 0x030, 0x030, 0x030, 0x030, 0x030}, /* | */
    {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0x1ff, 0x1ff},                         /* _ */
    {0, 0, 0, 0, 0x061, 0x0f3, 0x19e, 0x10c, 0, 0, 0, 0},                 /* ~ */
    {0, 0x038, 0x044, 0x044, 0x028, 0x030, 0x049, 0x085, 0x082, 0x0c6, 0x079, 0}, /* & */
    {0, 0, 0x010, 0x092, 0x054, 0x038, 0x1ff, 0x038, 0x054, 0x092, 0x010, 0}, /* * */
    {0, 0, 0, 0, 0, 0, 0, 0, 0x030, 0x030, 0, 0},                         /* . */
    {0x00c, 0x018, 0x030, 0x060, 0x060, 0x060, 0x060, 0x060, 0x060, 0x030, 0x018, 0x00c}, /* ( */
    {0x060, 0x030, 0x018, 0x00c, 0x00c, 0x00c, 0x00c, 0x00c, 0x00c, 0x018, 0x030, 0x060}, /* ) */
    {0, 0x003, 0x00c, 0x030, 0x0c0, 0x100, 0x0c0, 0x030, 0x00c, 0x003, 0, 0}, /* < */
    {0, 0x180, 0x060, 0x018, 0x006, 0x001, 0x006, 0x018, 0x060, 0x180, 0, 0}, /* > */
    {0, 0, 0x07c, 0x0fe, 0x1b7, 0x1ff, 0x1ff, 0x0fe, 0x07c, 0, 0, 0},     /* o: a head */
    {0, 0, 0x070, 0x0f8, 0x0f8, 0x070, 0, 0, 0, 0, 0, 0},                 /* a small leaf */
    {0, 0, 0, 0x03c, 0x07e, 0x0ff, 0x0ff, 0x07e, 0x03c, 0, 0, 0},         /* a round leaf */
    {0, 0x018, 0x03c, 0x03c, 0x018, 0x1c3, 0x1e7, 0x0c3, 0x018, 0x03c, 0x018, 0}, /* blossom */
};
enum { TC_SPACE, TC_SLASH, TC_BACK, TC_BAR, TC_LOW, TC_TILDE, TC_AMP, TC_STAR, TC_DOT,
       TC_OPEN, TC_CLOSE, TC_LT, TC_GT, TC_HEAD, TC_SMALL, TC_ROUND, TC_FLOWER };

static u32 tc_want[TC_ROWS][TC_COLUMNS];
static u32 tc_seen[TC_ROWS][TC_COLUMNS]; /* 0xffffffff: not known */
static u8 tc_rank[TC_ROWS][TC_COLUMNS];  /* when in the growing a cell shows */
static u16 tc_leaf_rank[TC_ROWS][TC_COLUMNS];

static u32 tc_ready, tc_page_id = 0xffffffffU;
static u32 tc_shown, tc_target;  /* ranks on the screen, and where growth ends */
static u32 tc_from;
static u64 tc_started, tc_next_ms, tc_history_ms, tc_history_end_ms;
static int tc_growing, tc_drawn;

/* What the play history adds: leaves for time played, a blossom for each game
 * played. */
static struct { u32 loaded, leaves, blossoms; } tc_tree;

#define TC_MAX_LEAVES 460U
#define TC_MAX_BLOSSOMS 90U

/* ---- cells ---- */

static void tc_put(int column, int row, u32 cell, u32 rank) {
    if (row < 0 || row >= TC_ROWS || column < 0 || column >= TC_COLUMNS) return;
    tc_want[row][column] = cell;
    tc_rank[row][column] = (u8)rank;
    tc_leaf_rank[row][column] = 0U;
}

/* One letter, or half a wide one, over 2x2 cells from (column, row). */
static void tc_letter(int column, int row, u32 cell) {
    if (row < 0 || row + 1 >= TC_ROWS || column < 0 || column + 1 >= TC_COLUMNS) return;
    tc_put(column, row, cell | TC_LETTER, 0U);
    tc_put(column + 1, row, TC_COVERED, 0U);
    tc_put(column, row + 1, TC_COVERED, 0U);
    tc_put(column + 1, row + 1, TC_COVERED, 0U);
}

/* How many letter places a text takes. */
static int tc_length(const char *text) {
    int places = 0;
    for (; *text; text++, places++)
        if (language_byte(*text) && (u8)*text < 0x20U && (u8)*text > menu_glyphs[0] && text[1]) {
            text++;
            places++;
        }
    return places;
}

/* Text from cell (column, row), at most limit letters, ".." where it is cut.
 * Returns the column after it. */
static int tc_text(int column, int row, const char *text, u32 style, int limit) {
    int cut, end;
    if (limit <= 0) return column;
    cut = tc_length(text) > limit;
    end = column + 2 * (cut ? (limit > 2 ? limit - 2 : 0) : limit);
    while (*text && column < end) {
        u32 code = (u8)*text++, wide = 0U;
        if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] && (u8)*text >= 0x80U) {
            code = 0x100U + (code - menu_glyphs[0] - 1U) * 128U + ((u8)*text++ - 0x80U);
            wide = TC_WIDE;
        }
        tc_letter(column, row, code | style | wide);
        column += 2;
        if (wide) {
            tc_letter(column, row, code | style | wide | TC_RIGHT);
            column += 2;
        }
    }
    if (cut && limit > 2) column = tc_text(column, row, "..", style, 2);
    return column;
}

/* Ends at cell column end. Returns where it begins. */
static int tc_right(int end, int row, const char *text, u32 style) {
    int column = end - 2 * tc_length(text);
    if (column < 0) column = 0;
    (void)tc_text(column, row, text, style, (end - column) / 2);
    return column;
}

/* ---- the screen ---- */

/* The letter's eight rows of five points: the mark, then the seven. */
static void tc_rows(u32 code, u8 *rows) {
    for (u32 i = 0U; i < 8U; i++) rows[i] = 0U;
    if (bird_key_rows(code, rows)) return;
    if (code == ' ' || code > 0xffU) return;
    if (language_byte((char)code)) {
        if (code < 0x20U && code <= menu_glyphs[0])
            for (u32 i = 0U; i < 8U; i++) rows[i] = menu_glyphs[1U + (code - 1U) * 8U + i];
        return;
    }
    /* Two the launcher's font lacks. */
    if (code == '_') {
        rows[7] = 31U;
        return;
    }
    const struct glyph *glyph = find_glyph(code == '<' ? '>' : (char)code);
    for (u32 i = 0U; i < 7U; i++) {
        u32 row = glyph->row[i];
        if (code == '<')
            row = (row & 1U) << 4 | (row & 2U) << 2 | (row & 4U) | (row & 8U) >> 2 | (row & 16U) >> 4;
        rows[i + 1U] = (u8)row;
    }
    if (code - 'a' < sizeof(font_mark)) rows[0] = font_mark[code - 'a'];
}

static volatile u8 *tc_at(int column, int row) {
    return fb + (u64)(u32)(row * TC_H) * RG34XX_FB_STRIDE + (u64)(u32)(column * TC_W) * 4U;
}

/* A letter in 18x24: the 5x7 tripled, one pixel of air at its left. */
static void tc_draw_letter(int column, int row, u32 cell) {
    u32 fg = tc_colour[cell >> 12 & 15U], bg = tc_colour[cell >> 16 & 15U];
    u32 code = cell & TC_CODE;
    const u8 *wide = 0;
    volatile u8 *at = tc_at(column, row);
    u8 rows[8];
    if (cell & TC_WIDE) {
        if (code - 0x100U < menu_wide_glyphs)
            wide = menu_glyphs + 1U + menu_glyphs[0] * 8U + (code - 0x100U) * 24U;
    } else {
        tc_rows(code, rows);
    }
    for (u32 y = 0U; y < 2U * TC_H; y++, at += RG34XX_FB_STRIDE) {
        u32 mask = 0U; /* 18 pixels, the left one highest */
        if (cell & TC_WIDE) {
            /* 12x12 points doubled over two letters. */
            u32 bits = wide ? (u32)wide[y / 2U * 2U] | (u32)wide[y / 2U * 2U + 1U] << 8 : 0U;
            for (u32 x = 0U; x < 18U; x++) {
                u32 point = (x + (cell & TC_RIGHT ? 18U : 0U)) / 3U;
                if (bits >> (11U - point) & 1U) mask |= 1U << (17U - x);
            }
        } else if (y < 21U + 3U) {
            u32 line = y / 3U;
            u32 bits = line < 8U ? rows[line] : 0U;
            for (u32 x = 0U; x < 5U; x++)
                if (bits >> (4U - x) & 1U) mask |= 7U << (17U - 3U - x * 3U);
        }
        for (u32 x = 0U; x < 18U; x++)
            ((volatile u32 *)at)[x] = mask >> (17U - x) & 1U ? fg : bg;
    }
    BIRD_PROFILE_RECTANGLE(column * TC_W, row * TC_H, 2 * TC_W, 2 * TC_H);
}

static void tc_draw_cell(int column, int row, u32 cell) {
    if (cell & TC_COVERED) return;
    if (cell & TC_LETTER) {
        tc_draw_letter(column, row, cell);
        return;
    }
    u32 fg = tc_colour[cell >> 12 & 15U], bg = tc_colour[cell >> 16 & 15U];
    const u16 *shape = tc_shape[cell & TC_CODE];
    volatile u8 *at = tc_at(column, row);
    for (u32 y = 0U; y < TC_H; y++, at += RG34XX_FB_STRIDE) {
        u32 bits = shape[y];
        for (u32 x = 0U; x < TC_W; x++)
            ((volatile u32 *)at)[x] = bits >> (TC_W - 1U - x) & 1U ? fg : bg;
    }
    BIRD_PROFILE_RECTANGLE(column * TC_W, row * TC_H, TC_W, TC_H);
}

/* Writes the cells that differ from the screen, as far as the tree has grown. */
static void tc_flush(void) {
    int picture = 0;
    for (u32 row = 0U; row < TC_ROWS; row++)
        for (u32 column = 0U; column < TC_COLUMNS; column++) {
            u32 cell = tc_want[row][column];
            if (tc_rank[row][column] > tc_shown ||
                (tc_leaf_rank[row][column] && tc_leaf_rank[row][column] > tc_shown))
                cell = 0U;
            if (cell == tc_seen[row][column]) continue;
            tc_seen[row][column] = cell;
            if (cell & TC_PICTURE) {
                /* The picture is not made of whole cells: what stood here
                 * would show around it. */
                picture = 1;
                tc_draw_cell((int)column, (int)row, 0U);
            } else tc_draw_cell((int)column, (int)row, cell);
        }
    if (picture && picture_width) {
        u32 x = RG34XX_FB_WIDTH - 2U * TC_W - picture_width;
        u32 y = 34U * TC_H - picture_height;
        art_draw((u32 *)(fb + (u64)y * RG34XX_FB_STRIDE) + x, RG34XX_FB_WIDTH,
                 picture_blocks, picture_width, picture_height);
    }
    framebuffer_barrier();
}

/* ---- the tree ---- */

/* The same "random" every time, so the tree is the same tree. */
static u32 tc_noise(u32 a, u32 b) {
    u32 h = a * 0x9e3779b1U ^ b * 0x85ebca6bU;
    h ^= h >> 15;
    h *= 0x2c1b3c6dU;
    return h ^ h >> 13;
}

/* Wood goes where nothing else stands. */
static void tc_wood(int column, int row, u32 shape, u32 colour, u32 rank) {
    if (row < 0 || row >= TC_ROWS || column < 0 || column >= TC_COLUMNS) return;
    if (tc_want[row][column] &&
        (tc_want[row][column] & (TC_LETTER | TC_COVERED | TC_PICTURE)))
        return;
    tc_put(column, row, shape | TC_FG(colour), rank);
}

/* The middle of the trunk at a row: an S from the pot to the crown. */
static int tc_trunk_at(int row) {
    static const signed char sway[TC_ROWS] = {
        2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 0, -1, -1, -2, -2, -2, -2, -1, -1, 0,
        1, 1, 2, 2, 2, 2, 1, 1, 0, 0, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
    };
    return 40 + sway[row];
}

static void tc_trunk(int top, int bottom) {
    for (int row = bottom; row >= top; row--) {
        int middle = tc_trunk_at(row);
        int lean = tc_trunk_at(row > top ? row - 1 : row) - middle;
        int half = row >= bottom - 1 ? 4 : row >= bottom - 7 ? 3 : row >= bottom - 15 ? 2 :
                   row > top + 6 ? 1 : 0;
        u32 shape = lean > 0 ? TC_SLASH : lean < 0 ? TC_BACK : TC_BAR;
        u32 rank = 1U + (u32)(bottom - row) * 2U;
        if (rank > TC_WOOD) rank = TC_WOOD;
        for (int x = -half; x <= half; x++) {
            u32 mark = shape, colour = TC_BARK;
            if (x > -half && x < half) {
                u32 n = tc_noise((u32)row, (u32)(x + 8)) % 5U;
                mark = n == 0U ? TC_TILDE : n < 4U ? shape : TC_SPACE;
                colour = TC_HEART;
            }
            if (row >= bottom - 1 && x == -half) mark = TC_SLASH;
            if (row >= bottom - 1 && x == half) mark = TC_BACK;
            if (mark != TC_SPACE) tc_wood(middle + x, row, mark, colour, rank);
        }
    }
}

/* A branch from the trunk out to column end at row. It leaves lower down and
 * rises, then runs level: the rank counts outward from the trunk. */
static void tc_branch(int end, int row, int start_row) {
    int side = end < 40 ? -1 : 1;
    int column = tc_trunk_at(start_row) + side, at = start_row;
    u32 rank = 1U + (u32)(36 - start_row) * 2U, step = 0U;
    while (column != end + side) {
        u32 shape = TC_LOW, colour = TC_BARK;
        if (at > row) {
            shape = side < 0 ? TC_BACK : TC_SLASH;
            if (++step & 1U) at--;
        } else if (tc_noise((u32)column, (u32)row) % 4U == 0U) {
            shape = TC_TILDE;
        }
        tc_wood(column, at, shape, colour, rank > TC_WOOD ? TC_WOOD : rank);
        if (at > row && step < 4U) tc_wood(column - side, at, shape, TC_HEART, rank > TC_WOOD ? TC_WOOD : rank);
        column += side;
        rank += 3U;
    }
}

static void tc_pot(void) {
    for (int column = 26; column <= 53; column++) {
        u32 n = tc_noise((u32)column, 7U);
        tc_put(column, 32, (n % 3U ? TC_TILDE : TC_DOT) | TC_FG(n & 8U ? TC_MOSS : TC_SOIL), 0U);
    }
    tc_put(25, 32, TC_OPEN | TC_FG(TC_POT), 0U);
    tc_put(54, 32, TC_CLOSE | TC_FG(TC_POT), 0U);
    for (int column = 27; column <= 52; column++) {
        tc_put(column, 33, TC_LOW | TC_FG(TC_POT), 0U);
        tc_put(column, 35, TC_LOW | TC_FG(TC_POT), 0U);
    }
    tc_put(26, 34, TC_BACK | TC_FG(TC_POT), 0U);
    tc_put(53, 34, TC_SLASH | TC_FG(TC_POT), 0U);
    tc_put(27, 35, TC_BACK | TC_FG(TC_POT), 0U);
    tc_put(52, 35, TC_SLASH | TC_FG(TC_POT), 0U);
    for (int column = 32; column <= 47; column += 15) {
        tc_put(column - 1, 36, TC_OPEN | TC_FG(TC_POT), 0U);
        tc_put(column, 36, TC_LOW | TC_FG(TC_POT), 0U);
        tc_put(column + 1, 36, TC_CLOSE | TC_FG(TC_POT), 0U);
    }
}

/* The clumps of leaves: centre and half widths, in cells. */
struct tc_clump { signed char column, row, wide, high; u8 rank, young; };
static struct tc_clump tc_clump[12];
static u32 tc_clumps;

static void tc_add_clump(int column, int row, int wide, int high, u32 rank, u32 young) {
    struct tc_clump *c;
    if (tc_clumps >= 12U) return;
    c = &tc_clump[tc_clumps++];
    c->column = (signed char)column;
    c->row = (signed char)row;
    c->wide = (signed char)wide;
    c->high = (signed char)high;
    c->rank = (u8)rank;
    c->young = (u8)young;
}

/* A place in a clump for its n-th leaf: near the middle first, filling out.
 * Returns 0 when nothing free was found. */
static int tc_place(const struct tc_clump *c, u32 index, u32 n, u32 *column, u32 *row) {
    for (u32 go = 0U; go < 12U; go++) {
        u32 h = tc_noise(index * 1009U + n, go + 1U);
        /* The reach grows with the leaf's number: an early leaf stays close. */
        int reach = 3 + (int)(n > 30U ? 5U : n / 6U);
        int wide = c->wide * reach / 8 + 1, high = c->high * reach / 8 + 1;
        int dx = (int)(h % (u32)(2 * wide + 1)) - wide;
        int dy = (int)((h >> 9) % (u32)(2 * high + 1)) - high;
        int x = c->column + dx, y = c->row + dy;
        if (dx * dx * high * high + dy * dy * wide * wide > wide * wide * high * high) continue;
        if (x < 0 || x >= TC_COLUMNS || y < 2 || y >= 32 || tc_want[y][x]) continue;
        *column = (u32)x;
        *row = (u32)y;
        return 1;
    }
    return 0;
}

/* Every clump's own young leaves, then what was earned, dealt round the clumps.
 * Ranks: young leaves follow the wood, earned ones follow those in order. */
static void tc_foliage(void) {
    u32 earned = tc_tree.leaves, flowers = tc_tree.blossoms, made = 0U;
    u32 number[12];
    for (u32 i = 0U; i < tc_clumps; i++) number[i] = 0U;
    for (u32 pass = 0U; pass < 2U; pass++) {
        u32 wanted = pass ? earned + flowers : 0U;
        if (!pass)
            for (u32 i = 0U; i < tc_clumps; i++) wanted += tc_clump[i].young;
        for (u32 leaf = 0U, i = 0U; leaf < wanted; i = (i + 1U) % tc_clumps) {
            const struct tc_clump *c = &tc_clump[i];
            u32 column, row, shape, colour, kind, rank;
            if (!pass && number[i] >= c->young) continue;
            leaf++;
            if (!tc_place(c, i, number[i]++, &column, &row)) continue;
            kind = tc_noise(column, row);
            shape = (kind & 7U) < 4U ? TC_AMP : (kind & 7U) < 6U ? TC_ROUND : TC_SMALL;
            colour = (kind >> 4 & 7U) < 4U ? TC_LEAF : (kind >> 4 & 7U) < 6U ? TC_DEEP : TC_LIGHT;
            /* Blossoms are spread evenly among the earned. */
            if (pass && flowers && (leaf * flowers) / wanted != ((leaf - 1U) * flowers) / wanted) {
                shape = TC_FLOWER;
                colour = TC_BLOSSOM;
            }
            rank = TC_WOOD + 1U + made++;
            tc_want[row][column] = shape | TC_FG(colour);
            tc_leaf_rank[row][column] = (u16)rank;
        }
    }
    tc_target = TC_WOOD + made;
}

/* The treecreeper, on the branch beside what is chosen. side: which way it
 * looks from the name. */
static void tc_bird(int column, int row, int side) {
    if (side < 0) {
        tc_put(column, row, TC_LT | TC_FG(TC_AMBER), 0U);
        tc_put(column + 1, row, TC_HEAD | TC_FG(TC_BIRD), 0U);
        tc_put(column + 2, row, TC_CLOSE | TC_FG(TC_BIRD), 0U);
        tc_put(column + 3, row, TC_TILDE | TC_FG(TC_HEART), 0U);
    } else {
        tc_put(column, row, TC_TILDE | TC_FG(TC_HEART), 0U);
        tc_put(column + 1, row, TC_OPEN | TC_FG(TC_BIRD), 0U);
        tc_put(column + 2, row, TC_HEAD | TC_FG(TC_BIRD), 0U);
        tc_put(column + 3, row, TC_GT | TC_FG(TC_AMBER), 0U);
    }
}

/* A place the highlight or the bird may take. Leaves keep off it on every row,
 * so that none moves when the selection does. */
static void tc_keep(int column, int row, int cells) {
    for (int x = column; x < column + cells; x++)
        if (row >= 0 && row < TC_ROWS && x >= 0 && x < TC_COLUMNS && !tc_want[row][x])
            tc_put(x, row, TC_SPACE | TC_FG(TC_DIM), 0U);
}

/* Where the front page's n rows stand. */
static int tc_front_row(u32 index, u32 count) {
    return count > 1U ? 6 + (int)(index * 22U / (count - 1U)) / 2 * 2 : 16;
}

static void tc_front(void) {
    u32 count = current_count();
    int top = 8;
    if (count > 9U) count = 9U;
    tc_clumps = 0U;
    /* Names first, so that wood and leaves keep clear of them. */
    for (u32 i = 0U; i < count; i++) {
        u32 item = item_on_row(i);
        const char *name = item_name(item);
        int side = i & 1U ? 1 : -1, row = tc_front_row(i, count), lit = i == selection;
        int muted = row_is_muted(i);
        u32 style = TC_FG(lit ? TC_BLACK : muted ? TC_DIM : TC_IVORY) | TC_BG(lit ? TC_AMBER : TC_BLACK);
        int places, column;
        if (!name) continue;
        places = tc_length(name);
        if (places > 11) places = 11;
        column = side < 0 ? 24 - 2 * places : 56;
        if (lit) {
            look_chosen(row * TC_H, (row + 2) * TC_H);
            tc_letter(column - 2, row, ' ' | style);
            tc_letter(column + 2 * places, row, ' ' | style);
        }
        (void)tc_text(column, row, name, style, places);
        if (lit) tc_bird(side < 0 ? 27 : 49, row, side);
        for (int y = row; y < row + 2; y++) {
            tc_keep(column - 2, y, 2 * places + 4);
        }
        tc_keep(side < 0 ? 27 : 49, row, 4);
    }
    tc_pot();
    for (u32 i = 0U; i < count; i++) {
        int side = i & 1U ? 1 : -1, row = tc_front_row(i, count);
        int start = row + 5 > 30 ? 30 : row + 5;
        tc_branch(side < 0 ? 25 : 54, row + 1, start);
        tc_add_clump(40 + side * 9, row - 1, 7, 2, 1U, 7U);
    }
    tc_trunk(top, 31);
    tc_add_clump(tc_trunk_at(top) + 1, 5, 14, 4, 1U, 34U);
    tc_add_clump(tc_trunk_at(top) - 8, 6, 8, 3, 1U, 10U);
    tc_foliage();
}

/* ---- the pages under a root ---- */

#define TC_LIST_TOP 7

/* The bough a list grows on: a stem at the left with a twig to every row. */
static void tc_bough(u32 rows) {
    tc_clumps = 0U;
    for (int row = 33; row >= 5; row--) {
        int lean = (row / 6) & 1;
        u32 rank = 1U + (u32)(33 - row) * 2U;
        tc_wood(2 + lean, row, row % 6 == 0 ? (lean ? TC_SLASH : TC_BACK) : TC_BAR, TC_BARK, rank);
        if (row > 20) tc_wood(3 + lean, row, TC_BAR, TC_HEART, rank);
    }
    for (u32 i = 0U; i < rows; i++) {
        int row = TC_LIST_TOP + (int)i * 3 + 1;
        u32 rank = 1U + (u32)(33 - row) * 2U;
        for (int column = 4; column < 9; column++)
            tc_wood(column, row, tc_noise((u32)column, i) % 3U ? TC_LOW : TC_TILDE, TC_BARK,
                    rank + (u32)(column - 3) * 5U);
        tc_keep(5, row - 1, 4);
        if (i & 1U) tc_add_clump(6, row - 2, 3, 1, 1U, 2U);
    }
    for (u32 i = rows; i < 8U; i += 2U) {
        int row = TC_LIST_TOP + (int)i * 3 + 2;
        u32 rank = 1U + (u32)(33 - row) * 2U;
        for (int column = 4; column < 7; column++)
            tc_wood(column, row - (column > 5), column > 5 ? TC_SLASH : TC_LOW, TC_BARK,
                    rank + (u32)(column - 3) * 5U);
        tc_add_clump(8, row - 2, 3, 1, 1U, 5U);
    }
    tc_wood(1, 34, TC_SLASH, TC_BARK, 1U);
    tc_wood(5, 34, TC_BACK, TC_BARK, 1U);
    for (int column = 0; column < 8; column++)
        tc_wood(column, 35, TC_TILDE, TC_MOSS, 0U);
    tc_add_clump(4, 3, 5, 2, 1U, 14U);
}

/* One row of a list. narrow: a picture stands to the right. */
static void tc_entry(u32 index, int row, int narrow) {
    u32 item = item_on_row(index), style;
    const char *name = item_name(item), *value = 0;
    int lit = index == selection, end = 78;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 back = lit ? TC_AMBER : TC_BLACK;
    char label[64];
    if (!name) return;
    style = TC_FG(lit ? TC_BLACK : muted ? TC_DIM : TC_IVORY) | TC_BG(back);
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
    if (narrow) end = 76 - (int)(picture_width + TC_W - 1U) / TC_W;
    end &= ~1;
    if (lit)
        for (int column = 10; column < end; column += 2) tc_letter(column, row, ' ' | style);
    if (value) {
        int changes = lit && item >= ITEM_NODE &&
                      menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        u32 tone = TC_FG(lit ? TC_BLACK : TC_LIGHT) | TC_BG(back);
        end = tc_right(changes ? end - 2 : end, row, value, tone);
        if (changes) {
            (void)tc_text(end - 4, row, "<", tone, 1);
            (void)tc_text(end + 2 * tc_length(value), row, ">", tone, 1);
            end -= 4;
        }
        end -= 2;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        (void)tc_text(end - 2, row, "*", TC_FG(lit ? TC_BLACK : TC_BLOSSOM) | TC_BG(back), 1);
        end -= 4;
    }
    (void)tc_text(10, row, name, style, (end - 10) / 2);
    if (lit) tc_bird(5, row, 1);
    /* A name too long for its row goes on under the list, from where it was
     * cut. Nothing scrolls: nothing wakes for it. */
    if (lit && tc_length(name) > (end - 10) / 2 && !language_byte(name[0]))
        (void)tc_text(10, 35, name + ((end - 10) / 2 - 2), TC_FG(TC_AMBER), 34);
}

static u32 tc_list(int narrow) {
    u32 count = current_count(), first = viewport_first(view, selection), shown = 0U;
    if (!count) {
        if (view != VIEW_MENU)
            (void)tc_text(10, TC_LIST_TOP, menu_word[WORD_LOADING], TC_FG(TC_LIGHT), 30);
        return 0U;
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && i < 9U && first + i < count; i++, shown++)
        tc_entry(first + i, TC_LIST_TOP + (int)i * 3, narrow);
    return shown;
}

static void tc_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)tc_text(10, 4, text, TC_FG(TC_LIGHT), 26);
    if (search_length) {
        if (search_count) {
            length = append_number(text, 0U, search_count);
            text[length] = 0;
            (void)tc_right(78, 4, text, TC_FG(TC_DIM));
        } else {
            (void)tc_text(10, 7, menu_word[WORD_NO_MATCH], TC_FG(TC_AMBER), 34);
        }
    } else {
        (void)tc_text(10, 7, menu_word[WORD_SEARCH_HINT], TC_FG(TC_DIM), 34);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        tc_entry(first + i, 7 + (int)i * 3, 0);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int column = 2 + (int)search_key_column(key) * 8;
        int row = 22 + (int)search_key_row(key) * 3;
        u32 style = TC_FG(lit ? TC_BLACK : TC_IVORY) | TC_BG(lit ? TC_AMBER : TC_BLACK);
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = !wide ? letter
                           : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        if (lit)
            for (int i = 0; i < (wide ? 7 : 3); i++)
                tc_letter(column - 2 + 2 * i, row, ' ' | style);
        (void)tc_text(column, row, word, style, wide ? 6 : 1);
    }
}

static void tc_choices(void) {
    const char *note = choices_note();
    (void)tc_text(10, 5, item_name(choices.item), TC_FG(TC_LIGHT), 34);
    for (u32 index = 0U; index < current_count(); index++) {
        int top = 10 + (int)index * 8, lit = index == selection;
        int fixed = !index && !choices.emulators;
        u32 style = TC_FG(lit ? TC_BLACK : fixed ? TC_DIM : TC_IVORY) | TC_BG(lit ? TC_AMBER : TC_BLACK);
        (void)tc_text(10, top, menu_word[index ? WORD_POWER : WORD_EMULATOR], TC_FG(TC_DIM), 34);
        if (lit)
            for (int column = 10; column < 78; column += 2)
                tc_letter(column, top + 3, ' ' | style);
        (void)tc_text(14, top + 3, index ? choices_power_text() : choices_core_text(), style, 30);
        if (!fixed) {
            (void)tc_text(10, top + 3, "<", style, 1);
            (void)tc_text(76, top + 3, ">", style, 1);
        }
    }
    if (note) (void)tc_text(10, 28, note, TC_FG(TC_LIGHT), 34);
}

/* ---- what stands round the page ---- */

static int tc_key(int column, const char *button, const char *word) {
    if (column > TC_COLUMNS - 12) return column;
    column = tc_text(column, 37, bird_key_ascii(button), TC_FG(TC_AMBER), 1) + 2;
    column = tc_text(column, 37, word, TC_FG(TC_DIM), (TC_COLUMNS - column) / 2);
    return column + 4;
}

static void tc_footer(void) {
    const char *action = selected_action();
    int column = 2;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        column = tc_key(column, "B", menu_word[WORD_KEEP]);
        (void)tc_key(column, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            column = tc_key(column, "B",
                            menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) column = tc_key(column, "A", action);
        if (selected_can_be_favorite())
            column = tc_key(column, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE)
            (void)tc_key(column, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        int at;
        for (int x = 0; x < TC_COLUMNS; x += 2) tc_letter(x, 35, ' ');
        at = tc_text(10, 35, head, TC_FG(TC_LIGHT), 14);
        (void)tc_text(at + 2, 35, pending_launch_name(&pending_launch), TC_FG(TC_IVORY),
                      (TC_COLUMNS - at - 4) / 2);
    } else {
        const char *note = selected_note();
        struct look_lines told;
        char line[120];
        /* A game's details, under the list. */
        if (!note && view != VIEW_ADD && view != VIEW_SEARCH && view != VIEW_CHOICES &&
            !tc_want[35][10] && look_lines(&told, 0))
        {
            note = join_facts(line, sizeof(line), told.who, " - ", told.what);
            /* Too long for the line: the players go first. */
            if (string_length(line) > 34U)
                for (u64 i = string_length(line); i && line[i - 1U] != '-'; i--)
                    if (line[i - 1U] == ',') { line[i - 1U] = 0; break; }
        }
        if (note) {
            /* Home's pot stands on this line: it gives way to the words. */
            for (int x = 0; x < TC_COLUMNS; x += 2) tc_letter(x, 35, ' ');
            (void)tc_text(10, 35, note, TC_FG(TC_LIGHT), 34);
        }
    }
}

static void tc_battery(void) {
    char text[8];
    u32 length;
    int end = 78;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        end = tc_right(end, 1, text, TC_FG(charging_state == 1 ? TC_LIGHT : TC_DIM)) - 2;
    }
    if (menu_marks & MARK_BLUETOOTH) end = tc_right(end, 1, "BT", TC_FG(TC_LIGHT)) - 2;
    if (menu_marks & MARK_WIFI) (void)tc_right(end, 1, "WIFI", TC_FG(TC_LIGHT));
}

static void tc_heading(void) {
    char path[64], text[16];
    u32 count = current_count(), length;
    const char *title = view == VIEW_MENU || view == VIEW_SEARCH || view == VIEW_CHOICES
                            ? menu_node[view == VIEW_MENU ? menu_page : view_node()].label
                            : current_sidebar_label();
    (void)tc_text(10, 1, title, TC_FG(TC_AMBER), 24);
    length = current_breadcrumb(path, sizeof(path));
    for (u32 i = 0U; i < length; i++)
        if (path[i] == '/') {
            if (view != VIEW_SEARCH) (void)tc_text(10, 4, path, TC_FG(TC_DIM), 26);
            break;
        }
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || count <= MENU_PAGE_ROWS) return;
    length = append_number(text, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
    text[length++] = '/';
    length = append_number(text, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
    text[length] = 0;
    (void)tc_right(78, 4, text, TC_FG(TC_DIM));
}

static void tc_compose(void) {
    int front = view == VIEW_MENU && !menu_page;
    for (u32 row = 0U; row < TC_ROWS; row++)
        for (u32 column = 0U; column < TC_COLUMNS; column++) {
            tc_want[row][column] = 0U;
            tc_rank[row][column] = 0U;
            tc_leaf_rank[row][column] = 0U;
        }
    tc_target = TC_WOOD;
    if (front) tc_front(); /* before the footer, whose note covers the pot */
    tc_footer();
    tc_battery();
    if (front) return;
    tc_heading();
    if (view == VIEW_SEARCH) {
        tc_search();
    } else if (view == VIEW_CHOICES) {
        tc_choices();
        tc_bough(0U);
        tc_foliage();
    } else {
        int narrow = view_takes_pictures() && picture_width && picture_item == selected_game() &&
                     view != VIEW_ADD;
        u32 rows = tc_list(narrow);
        if (narrow) {
            /* The cells the picture covers, numbered so a new one is drawn. */
            int columns = (int)(picture_width + TC_W - 1U) / TC_W;
            int high = (int)(picture_height + TC_H - 1U) / TC_H;
            for (int y = 34 - high; y < 34; y++)
                for (int x = 78 - columns; x < 78; x++)
                    tc_put(x, y, TC_PICTURE | (picture_item & (TC_PICTURE - 1U)), 0U);
        }
        tc_bough(rows);
        tc_foliage();
    }
}

/* ---- what the play history says ---- */

#define TC_SEEN_BITS 8192U
static u8 tc_seen_games[TC_SEEN_BITS / 8U];
static u32 tc_games, tc_seconds;
static char tc_folded[64][8]; /* boots the totals hold already */
static u32 tc_folded_count;
static struct { char boot[8]; u32 since, slept, asleep, game; } tc_run;

static u32 tc_number(const char **at) {
    u32 value = 0U;
    while (**at == ' ') (*at)++;
    while (**at >= '0' && **at <= '9') value = value * 10U + (u32)(*(*at)++ - '0');
    while (**at == ' ') (*at)++;
    return value;
}

static void tc_game(const char *path, u32 length) {
    u32 hash = 2166136261U;
    for (u32 i = 0U; i < length; i++) hash = (hash ^ (u8)path[i]) * 16777619U;
    hash %= TC_SEEN_BITS;
    if (tc_seen_games[hash / 8U] >> (hash & 7U) & 1U) return;
    tc_seen_games[hash / 8U] |= (u8)(1U << (hash & 7U));
    tc_games++;
}

/* "t SECONDS STARTS LAST PATH" and "b BOOT" (docs/PLAYTIME.md). */
static void tc_total_line(const char *line, u32 length) {
    const char *at = line + 2;
    if (length >= 10U && line[0] == 'b' && line[1] == ' ') {
        if (tc_folded_count < 64U) {
            for (u32 i = 0U; i < 8U; i++) tc_folded[tc_folded_count][i] = line[2 + i];
            tc_folded_count++;
        }
    } else if (length > 4U && line[0] == 't' && line[1] == ' ') {
        u32 seconds = tc_number(&at), rest;
        (void)tc_number(&at);
        (void)tc_number(&at);
        rest = length - (u32)(at - line);
        if (rest) {
            tc_seconds += seconds;
            tc_game(at, rest);
        }
    }
}

static int tc_is_game(const char *path, u32 length) {
    static const char roms[] = "/roms/";
    for (u32 i = 0U; i + 6U <= length; i++) {
        u32 n = 0U;
        while (n < 6U && path[i + n] == roms[n]) n++;
        if (n == 6U) return 1;
    }
    return 0;
}

/* The journal: a game runs from its "g" to the "e" of the same boot, less the
 * sleeps between. */
static void tc_log_line(const char *line, u32 length) {
    const char *at = line + 11;
    u32 up, same = 1U;
    if (length < 12U || line[1] != ' ') return;
    for (u32 i = 0U; i < tc_folded_count; i++) {
        u32 n = 0U;
        while (n < 8U && line[2 + n] == tc_folded[i][n]) n++;
        if (n == 8U) return;
    }
    up = tc_number(&at);
    (void)tc_number(&at);
    for (u32 i = 0U; i < 8U; i++) same &= tc_run.boot[i] == line[2 + i];
    if (line[0] == 'g') {
        u32 rest = length - (u32)(at - line);
        /* A game or a port: what Playtime counts, not a song or a film. */
        tc_run.game = rest && *at == '/' && tc_is_game(at, rest);
        if (!tc_run.game) return;
        for (u32 i = 0U; i < 8U; i++) tc_run.boot[i] = line[2 + i];
        tc_run.since = up;
        tc_run.slept = tc_run.asleep = 0U;
        tc_game(at, rest);
    } else if (!same || !tc_run.game) {
        return;
    } else if (line[0] == 's') {
        tc_run.asleep = up;
    } else if (line[0] == 'w' && tc_run.asleep) {
        tc_run.slept += up - tc_run.asleep;
        tc_run.asleep = 0U;
    } else if (line[0] == 'e') {
        if (up > tc_run.since + tc_run.slept) tc_seconds += up - tc_run.since - tc_run.slept;
        tc_run.game = 0U;
    }
}

/* At most 4 MB, ten times what five years of play make: a damaged length would
 * hold the menu up. A pipe in the file's place is not waited for. */
static void tc_read_lines(const char *path, void (*each)(const char *, u32)) {
    static char buffer[4096];
    u32 have = 0U, passing = 0U; /* passing: over the rest of a line too long */
    long fd = fixed_open(path, O_RDONLY | O_NONBLOCK), got;
    if (fd < 0) return;
    for (u32 reads = 0U; reads < 1024U && (got = sys_read((int)fd, buffer + have, sizeof(buffer) - 1U - have)) > 0; reads++) {
        u32 start = 0U;
        have += (u32)got;
        for (u32 i = 0U; i < have; i++) {
            if (buffer[i] != '\n') continue;
            buffer[i] = 0;
            if (i > start && !passing) each(buffer + start, i - start);
            passing = 0U;
            start = i + 1U;
        }
        if (!start && have >= sizeof(buffer) - 1U) start = have, passing = 1U; /* a line too long */
        for (u32 i = start; i < have; i++) buffer[i - start] = buffer[i];
        have -= start;
    }
    sys_close((int)fd);
}

static u32 tc_root_of(u32 value) {
    u32 root = 0U;
    while ((root + 1U) * (root + 1U) <= value) root++;
    return root;
}

static void tc_earn(u32 seconds, u32 games) {
    u32 leaves = tc_root_of(seconds / 36U); /* an hour 10, a hundred 100, a thousand 316 */
    tc_tree.leaves = leaves > TC_MAX_LEAVES ? TC_MAX_LEAVES : leaves;
    tc_tree.blossoms = games > TC_MAX_BLOSSOMS ? TC_MAX_BLOSSOMS : games;
    tc_tree.loaded = 1U;
}

/* Read once, after applications are ready. Without the Playtime app there is
 * no record of hours, and the games in Recent still blossom. */
static __attribute__((noinline, minsize)) void tc_load(void) {
    char text[32];
    long fd;
    u32 length;
    tc_read_lines(LIVE_STORAGE_ROOT "/.config/bird-apps/playtime/playtime-totals", tc_total_line);
    tc_read_lines(LIVE_STORAGE_ROOT "/bird-data/Bird/state/play-log", tc_log_line);
    tc_earn(tc_seconds, tc_games ? tc_games : recent_count);
    /* For the menu after the next game: the tree it starts with. In memory. */
    fd = fixed_create(TC_CACHE, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return;
    length = append_number(text, 0U, tc_seconds);
    text[length++] = ' ';
    length = append_number(text, length, tc_games ? tc_games : recent_count);
    text[length++] = '\n';
    (void)sys_write((int)fd, text, length);
    sys_close((int)fd);
}

/* The tree as it was already this boot. 1: it need not grow again. */
static int tc_recall(void) {
    char text[32];
    long count = read_small_file(TC_CACHE, text, sizeof(text));
    const char *at = text;
    u32 seconds;
    if (count <= 0) return 0;
    seconds = tc_number(&at);
    tc_earn(seconds, tc_number(&at));
    tc_tree.loaded = 0U; /* the card is still read once, for what is new */
    return 1;
}

static int tc_apps_ready(void) {
    long fd;
    if (!storage_ready) return 0;
    fd = fixed_open(TC_MARKER, O_RDONLY);
    if (fd >= 0) sys_close((int)fd);
    return fd >= 0;
}

/* ---- growing ---- */

static void tc_grow_to_end(void) {
    tc_growing = 0;
    tc_shown = tc_target;
}

static void tc_begin(u32 from, u64 now) {
    tc_growing = 1;
    tc_from = tc_shown = from;
    tc_started = now;
    tc_next_ms = now + TC_FRAME_MS;
}

static void tc_claim(void) {
    if (tc_ready) return;
    tc_ready = 1U;
    for (u32 row = 0U; row < TC_ROWS; row++)
        for (u32 column = 0U; column < TC_COLUMNS; column++) tc_seen[row][column] = 0xffffffffU;
}

/* The page again, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 id;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    tc_claim();
    id = view | menu_page << 4 |
         (view == VIEW_GAMES ? active_system : view == VIEW_MEDIA_ENTRIES ? active_media_category
          : view == VIEW_MENU || view == VIEW_CHOICES ? 0U : media_section) << 12;
    if (!tc_drawn) {
        /* The first picture has its wood whole: it is what the buttons act on.
         * The leaves come when the card is there, or are here already. */
        int grown = tc_recall();
        tc_compose();
        if (grown || TC_GROW_MS == 0U) {
            tc_grow_to_end();
        } else {
            tc_shown = TC_WOOD;
        }
        tc_drawn = 1;
    } else {
        tc_compose();
        /* A new page's wood grows out. Its words are there at once, and so is
         * every press: only wood and leaves have to grow. */
        if (id != tc_page_id) {
            if (TC_GROW_MS != 0U && look_may_animate() && !menu_dim_level && !saver)
                tc_begin(0U, now);
            else
                tc_grow_to_end();
        }
    }
    tc_page_id = id;
    tc_flush();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work. Before that, the pot. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    tc_claim();
    for (u32 row = 0U; row < TC_ROWS; row++)
        for (u32 column = 0U; column < TC_COLUMNS; column++) {
            tc_want[row][column] = 0U;
            tc_rank[row][column] = 0U;
            tc_leaf_rank[row][column] = 0U;
        }
    tc_pot();
    tc_flush();
    pending_render_invalid = 0U;
    return 1;
}

/* On the front page Left and Right cross the trunk. Elsewhere they are the
 * menu's own. */
static int look_move(u32 code, int *direction, u32 *steps) {
    if (view != VIEW_MENU || menu_page || (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT))
        return 0;
    *steps = 0U;
    if (code == BTN_DPAD_LEFT && (selection & 1U)) *direction = -1, *steps = 1U;
    if (code == BTN_DPAD_RIGHT && !(selection & 1U) && selection + 1U < current_count())
        *direction = 1, *steps = 1U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

/* Whether the history is still to be read, and worth waking for. */
static int tc_history_owed(u64 now) {
    if (!storage_ready || !tc_drawn || tc_tree.loaded) return 0;
    if (!tc_history_end_ms) tc_history_end_ms = now + 10000U;
    return now < tc_history_end_ms;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (tc_growing) {
        /* The history waits for the growing to end (look_service). */
        wait = tc_next_ms > now ? tc_next_ms - now : 0U;
        return wait < timeout_ms ? wait : timeout_ms;
    }
    if (tc_drawn && tc_shown < tc_target && look_may_animate()) return 0U;
    if (tc_history_owed(now)) {
        wait = tc_history_ms > now ? tc_history_ms - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    return timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if (tc_growing) {
        if (now < tc_next_ms) return;
        u64 passed = now - tc_started;
        /* A dimmed or saved screen is not watched. */
        if (passed >= TC_GROW_MS || menu_dim_level || saver) tc_grow_to_end();
        else tc_shown = tc_from + (u32)((tc_target - tc_from) * passed / (TC_GROW_MS ? TC_GROW_MS : 1U));
        tc_next_ms = now + TC_FRAME_MS;
        tc_flush();
        return;
    }
    if (tc_drawn && tc_shown < tc_target && look_may_animate()) {
        tc_begin(tc_shown, now); /* the leaves unfurl */
        return;
    }
    if (tc_history_owed(now) && now >= tc_history_ms) {
        tc_history_ms = now + 100U;
        if (tc_apps_ready()) {
            u32 before = tc_target, whole = tc_shown >= tc_target;
            tc_load();
            tc_compose();
            /* What the card adds grows on from what was there. */
            if (whole && tc_target > before && TC_GROW_MS != 0U && !saver) tc_begin(before, now);
            else if (whole) tc_grow_to_end();
            tc_flush();
        }
    }
}

/* For counting a whole page's cost (tools/look/film.c). */
static void tc_redraw(void) {
    tc_ready = 0U;
    tc_claim();
    tc_compose();
    tc_grow_to_end();
    tc_flush();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static u32 page[TC_ROWS][TC_COLUMNS];
    static u8 rank[TC_ROWS][TC_COLUMNS];
    static u16 leaf[TC_ROWS][TC_COLUMNS];
    const int left = 14, wide = 52, top = 7, high = 27;
    for (int row = 0; row < TC_ROWS; row++)
        for (int col = 0; col < TC_COLUMNS; col++)
            page[row][col] = tc_want[row][col], rank[row][col] = tc_rank[row][col],
            leaf[row][col] = tc_leaf_rank[row][col];
    for (int row = top; row < top + high; row++)
        for (int col = left; col < left + wide; col++) {
            int edge_row = row == top || row == top + high - 1;
            int edge_col = col == left || col == left + wide - 1;
            u32 shape = edge_row && edge_col ? TC_AMP : edge_row ? TC_TILDE : edge_col ? TC_BAR : TC_SPACE;
            tc_put(col, row, shape | (u32)TC_BARK << 12 | (u32)TC_BLACK << 16, 0U);
        }
    (void)tc_text(left + 3, top + 2, v->title, (u32)TC_AMBER << 12, 16);
    if (v->battery[0]) (void)tc_right(left + wide - 3, top + 2, v->battery, (u32)TC_DIM << 12);
    for (int i = 0; i < v->count; i++) {
        int row = top + 6 + i * 3, lit = i == v->at;
        u32 style = lit ? (u32)TC_BLACK << 12 | (u32)TC_LIGHT << 16 : (u32)TC_IVORY << 12;
        if (lit)
            for (int y = row; y < row + 2; y++)
                for (int x = left + 2; x < left + wide - 2; x++)
                    tc_put(x, y, TC_SPACE | (u32)TC_LIGHT << 16, 0U);
        (void)tc_text(left + 5, row, v->label[i], style, 16);
        if (i == v->light) {
            (void)tc_right(left + wide - 6, row, v->value, style);
            (void)tc_text(left + wide - 9 - 2 * tc_length(v->value), row, "<", style, 1);
            (void)tc_text(left + wide - 5, row, ">", style, 1);
        }
    }
    (void)tc_text(left + 4, top + high - 3, "A", (u32)TC_LEAF << 12, 1);
    (void)tc_text(left + 8, top + high - 3, v->open, (u32)TC_DIM << 12, 8);
    (void)tc_text(left + 28, top + high - 3, "B", (u32)TC_BLOSSOM << 12, 1);
    (void)tc_text(left + 32, top + high - 3, v->back, (u32)TC_DIM << 12, 8);
    for (int row = top; row < top + high; row++)
        for (int col = left; col < left + wide; col++) tc_draw_cell(col, row, tc_want[row][col]);
    for (int row = 0; row < TC_ROWS; row++)
        for (int col = 0; col < TC_COLUMNS; col++)
            tc_want[row][col] = page[row][col], tc_rank[row][col] = rank[row][col],
            tc_leaf_rank[row][col] = leaf[row][col];
    return (struct quick_rect){left * TC_W, top * TC_H, (left + wide) * TC_W, (top + high) * TC_H};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    (void)tc_text((TC_COLUMNS - (int)string_length(goodbye_word)) / 2, 16, goodbye_word, TC_FG(TC_POT), 30);
    tc_flush();
}
#endif
