/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A split-flap board: a grid of cells, each a face on a drum. It knows nothing
 * of the menu: the caller sets what every cell should read, commits, and draws
 * until nothing turns. Needs u8, u16, u32, u64 and assets.generated.h. */

#define SP_W 720
#define SP_H 480
#define SP_COLS 29
#define SP_ROWS 10            /* the header and nine rows */
#define SP_PITCH_X 24
#define SP_LEFT 13
#define SP_HEADER_Y 8
#define SP_BODY_Y 70
#define SP_PITCH_Y 42

#ifndef SP_FLIPS
#define SP_FLIPS 3U           /* faces that pass before the last one; 0: still */
#endif
#ifndef SP_FLIP_MS
#define SP_FLIP_MS 64U        /* one face falling */
#endif
#define SP_FRAME_MS 16U

enum { SP_INK, SP_LIT, SP_HEAD, SP_MUTED, SP_VALUE, SP_STYLES };

struct sp_cell {
    u16 face, want;     /* on the drum now or falling to, and the last one */
    u16 from;           /* the face that is falling away */
    u8 style, want_style, from_style;
    u8 left;            /* faces still to pass, the falling one included */
    u32 begins;         /* when the falling one started, in ms */
};

static struct sp_cell sp_cells[SP_ROWS][SP_COLS];
static u32 sp_dirty[SP_ROWS]; /* a bit a column: cells to draw again */
#define SP_WHOLE_ROW ((1U << SP_COLS) - 1U)
static u32 sp_turning;        /* cells not at rest */

static const struct { u32 top, bottom, ink; } sp_style[SP_STYLES] = {
    {0x2b2b29, 0x222220, 0xf1ece0}, /* a row */
    {0xf5bd3d, 0xe4a828, 0x17140c}, /* the chosen row */
    {0x2b2b29, 0x222220, 0xffd35a}, /* the header */
    {0x242422, 0x1e1e1c, 0x77736a}, /* a row that leads nowhere yet */
    {0x2b2b29, 0x222220, 0x9fd8cb}, /* a setting's value */
};
#define SP_BOARD 0x0d0d0cU

static inline u32 sp_hash(u32 n) {
    n = (n ^ 61U) ^ (n >> 16);
    n *= 9U;
    n ^= n >> 4;
    n *= 0x27d4eb2dU;
    return n ^ (n >> 15);
}

/* The faces that pass before `face`: the ones before it on its own drum, and
 * now and then a bird among them. */
static u16 sp_before(u16 face, u32 back, u32 seed) {
    u32 code = (u32)face + 32U; /* the drum starts at a space */
    if (!back) return face;
    if (back == 1U && sp_hash(seed) % 23U == 0U) return SP_FLYING;
    if (code >= 'A' && code <= 'Z') return (u16)('A' + (code - 'A' + 26U - back) % 26U - 32U);
    if (code >= '0' && code <= '9') return (u16)('0' + (code - '0' + 10U - back) % 10U - 32U);
    return (u16)('A' + sp_hash(seed + back) % 26U - 32U);
}

static void sp_set(u32 column, u32 row, u16 face, u8 style) {
    if (column >= SP_COLS || row >= SP_ROWS) return;
    sp_cells[row][column].want = face;
    sp_cells[row][column].want_style = style;
}

/* Turns every cell that should read something else. A bit in `still` puts that
 * row there at once. */
static void sp_commit(u32 now, u32 still) {
    sp_turning = 0U;
    for (u32 row = 0U; row < SP_ROWS; row++)
        for (u32 column = 0U; column < SP_COLS; column++) {
            struct sp_cell *c = &sp_cells[row][column];
            u32 seed = row * SP_COLS + column;
            int moved = c->want != c->face || c->want_style != c->style;
            if (still >> row & 1U || !SP_FLIPS) {
                if (moved || c->left) sp_dirty[row] |= 1U << column;
                c->face = c->from = c->want;
                c->style = c->from_style = c->want_style;
                c->left = 0;
                continue;
            }
            /* Already on its way there: let it arrive. */
            if (c->left) {
                u32 last = c->left > 1U ? 0U : 1U;
                if (last && c->face == c->want && c->style == c->want_style) {
                    sp_turning++;
                    continue;
                }
            } else if (!moved) {
                continue;
            }
            /* A blank that stays blank has nothing to show in a new colour. */
            u32 flips = c->want == c->face || (!c->want && !c->face) ? 1U : SP_FLIPS + 1U;
            c->from = c->face;
            c->from_style = c->style;
            c->face = sp_before(c->want, flips - 1U, seed + now);
            c->style = c->want_style;
            c->left = (u8)flips;
            /* A wave from the left, never quite even. */
            c->begins = now + column * 5U + row * 9U + sp_hash(seed) % 22U;
            sp_turning++;
            sp_dirty[row] |= 1U << column;
        }
}

/* Moves every falling face on to `now`. */
static void sp_step(u32 now) {
    sp_turning = 0U;
    for (u32 row = 0U; row < SP_ROWS; row++)
        for (u32 column = 0U; column < SP_COLS; column++) {
            struct sp_cell *c = &sp_cells[row][column];
            while (c->left && (int)(now - c->begins) >= (int)SP_FLIP_MS) {
                sp_dirty[row] |= 1U << column;
                c->from = c->face;
                c->from_style = c->style;
                c->begins += SP_FLIP_MS;
                if (--c->left)
                    c->face = sp_before(c->want, c->left - 1U, row * SP_COLS + column + c->begins);
                c->style = c->want_style;
            }
            if (c->left) sp_turning++;
            if (c->left && (int)(now - c->begins) >= 0) sp_dirty[row] |= 1U << column;
        }
}

static inline u32 sp_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* One face flat on the board. Each slat is a little its own shade. */
static void sp_face(u16 face, u8 style, u32 seed, u32 *tile, int stride) {
    const u8 *mask = sp_faces + (u32)face * (SP_CELL_W * SP_CELL_H);
    u32 shade = sp_hash(seed * 7U) % 14U;
    for (int y = 0; y < SP_CELL_H; y++) {
        u32 flap = y < SP_SEAM ? sp_style[style].top : sp_style[style].bottom;
        flap = sp_mix(flap, 0U, shade + (u32)(y < SP_SEAM ? SP_SEAM - y : SP_CELL_H - y) / 2U);
        if (!face) {
            /* The generated space mask is empty. Its flap is all one shade. */
            typedef u32 sp_four __attribute__((vector_size(16),aligned(4),may_alias));
            sp_four fill = {flap,flap,flap,flap};
            u32 *row = tile + y * stride;
            int x = 0;
            for (; x + 4 <= SP_CELL_W; x += 4) *(sp_four *)(row + x) = fill;
            for (; x < SP_CELL_W; x++) row[x] = flap;
        } else {
            for (int x = 0; x < SP_CELL_W; x++) {
                u32 ink = mask[y * SP_CELL_W + x];
                tile[y * stride + x] = ink ? sp_mix(flap, sp_style[style].ink, ink + (ink >> 7)) : flap;
            }
        }
    }
}

/* Finish the few rows and corners that differ from a flat face. */
static void sp_finish(u32 *out) {
    u32 *seam = out + (SP_SEAM - 1) * SP_W;
    for (int x = 0; x < SP_CELL_W; x++) seam[x] = 0x050505U;
    seam += SP_W;
    for (int x = 0; x < SP_CELL_W; x++) seam[x] = sp_mix(seam[x], 0xffffffU, 26U);
    /* The drum's pins, at the ends of the seam. */
    for (int y = SP_SEAM - 3; y < SP_SEAM + 2; y++)
        out[y * SP_W] = out[y * SP_W + SP_CELL_W - 1] = 0x3a3832U;
    out[0] = out[SP_CELL_W - 1] = SP_BOARD;
    out[(SP_CELL_H - 1) * SP_W] = out[(SP_CELL_H - 1) * SP_W + SP_CELL_W - 1] = SP_BOARD;
}

/* The composed turning tile, then its seam, pins and corners. */
static void sp_place(u32 *out, const u32 *tile) {
    for (int y = 0; y < SP_CELL_H; y++)
        for (int x = 0; x < SP_CELL_W; x++)
            out[y * SP_W + x] = tile[y * SP_CELL_W + x];
    sp_finish(out);
}

static void sp_cell_draw(u32 *frame, u32 row, u32 column, u32 now) {
    static u32 shown[SP_CELL_W * SP_CELL_H], old[SP_CELL_W * SP_CELL_H],
        mixed[SP_CELL_W * SP_CELL_H];
    const struct sp_cell *c = &sp_cells[row][column];
    u32 seed = row * SP_COLS + column;
    /* Some slats sit a row lower than their neighbours. */
    u32 y = (row ? SP_BODY_Y + (row - 1U) * SP_PITCH_Y : SP_HEADER_Y) + (sp_hash(seed) % 5U == 0U);
    u32 *out = frame + y * SP_W + SP_LEFT + column * SP_PITCH_X;
    int t = c->left ? (int)(now - c->begins) : -1;
    if (t < 0) {
        /* Waiting to turn shows the old face; at rest, the face. */
        sp_face(c->left ? c->from : c->face, c->left ? c->from_style : c->style, seed, out, SP_W);
        sp_finish(out);
        return;
    }
    u32 p = (u32)t * 256U / SP_FLIP_MS;
    if (p > 255U) p = 255U;
    sp_face(c->face, c->style, seed, shown, SP_CELL_W);
    sp_face(c->from, c->from_style, seed, old, SP_CELL_W);
    /* Behind the flap: the new top, the old bottom. */
    for (u32 i = 0U; i < SP_CELL_W * SP_CELL_H; i++)
        mixed[i] = i < SP_SEAM * SP_CELL_W ? shown[i] : old[i];
    if (p < 128U) { /* the old top falls towards us */
        int high = SP_SEAM * (int)(128U - p) / 128;
        for (int r = SP_SEAM - high; r < SP_SEAM; r++) {
            int from = SP_SEAM - (SP_SEAM - r) * SP_SEAM / high;
            for (int x = 0; x < SP_CELL_W; x++)
                mixed[r * SP_CELL_W + x] = sp_mix(old[from * SP_CELL_W + x], 0U, p * 3U / 4U);
        }
    } else { /* and shows its back, the new bottom */
        int deep = SP_CELL_H - SP_SEAM, high = deep * (int)(p - 128U) / 128;
        for (int r = SP_SEAM; r < SP_SEAM + high; r++) {
            int from = SP_SEAM + (r - SP_SEAM) * deep / high;
            for (int x = 0; x < SP_CELL_W; x++)
                mixed[r * SP_CELL_W + x] = sp_mix(shown[from * SP_CELL_W + x], 0U, (255U - p) * 3U / 4U);
        }
        /* Its shadow on what it has not covered yet. */
        for (int r = SP_SEAM + high; r < SP_SEAM + high + 3 && r < SP_CELL_H; r++)
            for (int x = 0; x < SP_CELL_W; x++)
                mixed[r * SP_CELL_W + x] = sp_mix(mixed[r * SP_CELL_W + x], 0U, 120U);
    }
    sp_place(out, mixed);
}

static u32 sp_row_top(u32 row) { return row ? SP_BODY_Y + (row - 1U) * SP_PITCH_Y : SP_HEADER_Y; }

/* Draws the cells of a row that changed. */
static void sp_row_draw(u32 *frame, u32 row, u32 now) {
    for (u32 column = 0U; column < SP_COLS; column++)
        if (sp_dirty[row] >> column & 1U) sp_cell_draw(frame, row, column, now);
}
