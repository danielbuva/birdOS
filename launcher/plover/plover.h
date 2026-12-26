/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Plover: the menu as a small planet (apps/plover/README.md). Every row is a
 * place on it; a press turns the world until the next one stands on top. The
 * buildings, the ground and the hints' strata are pictures drawn at build time.
 * Nothing moves at rest. */

#define INK_PAPER 0xfff6ecU
#define INK_TEXT 0x2a2140U
#define INK_SOFT 0x665a7aU
#define INK_BACK 0xfffaf4U
#define INK_HUE 0xd8664fU
#define LK_MS 170U
#define LK_RADIUS 12
/* The hints stand in the earth under the planet. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf6e8dcU
#define FOOT_DISC 0xffd166U
#define FOOT_LETTER 0x2c1e3cU
#define FOOT_TEXT 0xfff6ecU
#include "../flock/kit.h"
#include "../flock/sprite.h"
#include "assets.generated.h"
#include "parts.generated.h" /* the buildings, the ground, the moon, the clouds */

#define PL_CX (FW / 2)
#define PL_CY 690
#define PL_R 390              /* the grass line */
#define PL_STEP 3500          /* between two places, 65536 to the full turn */
#define PL_TOP (PL_CY - PL_R - PL_GROUND_ABOVE)
#define PL_WHITE 0xffffffU
#define PL_WARM 0xffe8d6U
#define PL_NONE 0xffffffffU

static u8 pl_soil[PL_GROUND_W * PL_GROUND_H];
/* For each pixel of the planet: which texel of the strip it shows, before the
 * world is turned. */
static u32 pl_map[FW * (FH - PL_TOP)];
static u32 pl_sky[FW * FH] __attribute__((aligned(16)));
static short pl_solid[FH - PL_TOP][2]; /* each line's run of solid ground */
static int pl_painted;

/* The sky never moves: painted once, with the air around the planet. */
static void pl_paint_sky(void) {
    fk_gradient(0, 0, FW, 160, 0x141438U, 0x453270U);
    fk_gradient(0, 160, FW, FH, 0x453270U, 0xe08a78U);
    static const struct { short x, y, r; u32 tone; } haze[] = {
        {150, 90, 150, 0x6a3f86U}, {560, 60, 120, 0x2f4a86U}, {640, 230, 130, 0x8a4a86U}, {60, 260, 110, 0x7a4a90U}};
    for (u32 n = 0U; n < 4U; n++) /* soft clouds of dust between the stars */
        for (int y = haze[n].y - haze[n].r / 2; y < haze[n].y + haze[n].r / 2; y++)
            for (int x = haze[n].x - haze[n].r; x < haze[n].x + haze[n].r; x++) {
                if (x < 0 || x >= FW || y < 0 || y >= FH) continue;
                int dx = x - haze[n].x, dy = (y - haze[n].y) * 2, r2 = haze[n].r * haze[n].r;
                int d = dx * dx + dy * dy;
                if (d >= r2) continue;
                int q = 256 - (int)((long)d * 256 / r2);
                u32 *out = ink_to + y * ink_w + x;
                *out = ink_mix(*out, haze[n].tone, (u32)(q * q / 700));
            }
    for (int k = 0; k < 170; k++) {
        u32 h = (u32)k * 2654435761U;
        h = (h ^ h >> 15) * 0x2c1b3c6dU;
        int x = (int)(h % FW), y = (int)((h >> 11) % 280U);
        u32 share = 90U + (h >> 24) % 166U;
        if (k % 17 == 0) { /* a few that sparkle */
            ink_fill(x - 4, y, x + 5, y + 1, 0xfff0d8U, share / 2U);
            ink_fill(x, y - 4, x + 1, y + 5, 0xfff0d8U, share / 2U);
            ink_fill(x - 1, y - 1, x + 2, y + 2, 0xffffffU, 256U);
        } else {
            ink_fill(x, y, x + (k % 9 ? 1 : 2), y + (k % 9 ? 1 : 2), 0xe8e4ffU, share);
        }
    }
    fk_stamp(&pl_neighbour, 40, 130);
    fk_stamp(&pl_moon, FW - 132, 110);
}

static __attribute__((noinline)) void pl_paint_world(void) {
    pl_paint_sky();
    fk_unpack_index(&pl_ground, pl_soil);
    const int outer = PL_R + PL_GROUND_ABOVE;
    for (int row = 0; row < FH - PL_TOP; row++) {
        float up = (float)(PL_CY - (PL_TOP + row)) - 0.5f;
        for (int x = 0; x < FW; x++) {
            float dx = (float)(x - PL_CX) + 0.5f;
            float r = ink_sqrt(dx * dx + up * up);
            int v = (int)((float)outer - r);
            pl_map[row * FW + x] = PL_NONE;
            if (r >= (float)PL_R && r < (float)(PL_R + 60)) { /* the air */
                int q = (int)((float)(PL_R + 60) - r);
                u32 *out = ink_to + (PL_TOP + row) * ink_w + x;
                *out = ink_mix(*out, 0xffd8c8U, (u32)(q * q / 20));
            }
            if (v < 0 || v >= PL_GROUND_H) continue;
            /* The angle from the top, by a close fit to the arctangent. */
            float t = dx / up, a = t < 0.0f ? -t : t, angle;
            if (a <= 1.0f) angle = t * (0.785398f + 0.273f * (1.0f - a));
            else {
                float u = 1.0f / a, turned = 1.570796f - u * (0.785398f + 0.273f * (1.0f - u));
                angle = t < 0.0f ? -turned : turned;
            }
            int texel = (int)(angle * (float)(PL_GROUND_W / 6.283185f) + 4096.0f) & (PL_GROUND_W - 1);
            pl_map[row * FW + x] = (u32)v * PL_GROUND_W | (u32)texel;
        }
    }
    for (int row = 0; row < FH - PL_TOP; row++) {
        int from = 0, till = 0;
        for (int x = 0, run = 0; x < FW; x++) { /* below the grass line */
            u32 at = pl_map[row * FW + x];
            run = at != PL_NONE && at / PL_GROUND_W > PL_GROUND_ABOVE + 6U ? run + 1 : 0;
            if (run > till - from) till = x + 1, from = till - run;
        }
        pl_solid[row][0] = (short)from, pl_solid[row][1] = (short)till;
    }
    for (int i = 0; i < FW * FH; i++) pl_sky[i] = ink_to[i];
    pl_painted = 1;
}

/* The texel `at` names, `shift` texels round the planet: the row stays. */
static inline u32 pl_turn(u32 at, u32 shift) {
    return (at & ~(PL_GROUND_W - 1U)) | ((at + shift) & (PL_GROUND_W - 1U));
}

/* The sky, and over it the ground turned `turn` of 65536, in one pass: on a
 * line of the planet the solid ground is one run, with nothing to copy under it. */
static void pl_planet(int turn) {
    u32 shift = (u32)(turn >> 5);
    const u64 *sky = (const u64 *)pl_sky;
    u64 *to = (u64 *)ink_to;
    for (int i = 0; i < FW * PL_TOP / 2; i++) to[i] = sky[i];
    const u32 *map = pl_map;
    for (int y = PL_TOP; y < FH; y++, map += FW) {
        u32 *out = ink_to + y * ink_w;
        const u32 *under = pl_sky + y * FW;
        int from = pl_solid[y - PL_TOP][0], till = pl_solid[y - PL_TOP][1];
        for (int x = 0; x < FW; x++) {
            if (x == from) {
                for (; x < till; x++) out[x] = pl_ground_pal[pl_soil[pl_turn(map[x], shift)]];
                if (x >= FW) break;
            }
            out[x] = under[x];
            u32 at = map[x];
            if (at == PL_NONE) continue;
            fk_over(out + x, pl_ground_pal[pl_soil[pl_turn(at, shift)]]);
        }
    }
}

/* What stands for a row: the parts of the menu have their own building, the
 * rest take turns at houses, a windmill and trees. */
static u32 pl_which(u32 row, u32 icon) {
    switch (icon) {
    case XI_PLAY: return PL_ARCADE;
    case XI_LISTEN: case XI_SONG: return PL_BANDSTAND;
    case XI_READ: case XI_PAGE: return PL_LIBRARY;
    case XI_WATCH: case XI_SCREEN: return PL_CINEMA;
    case XI_CREATE: case XI_PALETTE: return PL_STUDIO;
    case XI_TOOLS: case XI_WRENCH: return PL_WORKSHOP;
    case XI_CLOCK: return PL_CLOCKTOWER;
    case XI_SLIDERS: return PL_LIGHTHOUSE;
    case XI_POWER: case XI_MOON: return PL_CAMP;
    default: break;
    }
    static const u8 others[] = {PL_COTTAGE_CORAL, PL_GREAT_TREE, PL_COTTAGE_BLUE, PL_WINDMILL,
                                PL_COTTAGE_GREEN, PL_PINES};
    return others[row % sizeof(others)];
}

/* A building as it stands at one of the seven places, turned and sized once
 * when it first stands there, so that a moving picture only copies it. */
#define PL_SLOT 260
#define PL_FOOT_X 130
#define PL_FOOT_Y 200
static struct pl_slot {
    u32 pixel[PL_SLOT * PL_SLOT];
    short lo[PL_SLOT], hi[PL_SLOT];
    u32 key;
} pl_slots[7];

static const struct pl_slot *pl_stood(int k, u32 which, int games) {
    static u32 whole[PL_PLACE_W * PL_PLACE_H];
    struct pl_slot *slot = &pl_slots[k + 3];
    u32 key = 1U + which + (games ? 64U : 0U);
    if (slot->key == key) return slot;
    int size = games ? (k ? 126 : 156) : (k ? 180 : 256);
    u32 *to = ink_to;
    int tw = ink_w, th = ink_h, top = ink_top, end = ink_end;
    fk_unpack(pl_places_art[which], whole);
    ink_into(slot->pixel, PL_SLOT, PL_SLOT);
    for (int i = 0; i < PL_SLOT * PL_SLOT; i++) slot->pixel[i] = 0U;
    fk_turned(whole, PL_PLACE_W, PL_PLACE_H, PL_PLACE_W / 2, PL_PLACE_BASE, PL_FOOT_X, PL_FOOT_Y,
              k * PL_STEP, size, FK_KEEP);
    ink_into(to, tw, th);
    ink_top = top, ink_end = end;
    for (int y = 0; y < PL_SLOT; y++) {
        const u32 *row = slot->pixel + y * PL_SLOT;
        int lo = 0, hi = PL_SLOT - 1;
        while (lo < PL_SLOT && !row[lo]) lo++;
        while (hi >= lo && !row[hi]) hi--;
        slot->lo[y] = (short)lo, slot->hi[y] = (short)hi;
    }
    slot->key = key;
    return slot;
}

/* The places over the top of the world, the chosen one highest and largest. A
 * list has ends; Home goes all the way round when there are places enough. */
static void pl_places(const struct fk *s, int games) {
    int n = (int)s->count;
    /* The furthest first, so that the chosen one stands in front. */
    static const signed char order[] = {-3, 3, -2, 2, -1, 1, 0};
    for (u32 o = 0U; o < sizeof(order); o++) {
        struct fk_row row;
        int k = order[o], i = (int)s->sel + k;
        if (s->home && n >= 7) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        if (!fk_row((u32)i, &row)) continue;
        int angle = (k * 256 - s->off) * PL_STEP / 256;
        int x = PL_CX + fk_sin(angle) * (PL_R - 3) / 32768 - PL_FOOT_X;
        int y = PL_CY - fk_cos(angle) * (PL_R - 3) / 32768 - PL_FOOT_Y;
        if (x < -PL_SLOT || x > FW || y > FH) continue;
        const struct pl_slot *slot = pl_stood(k, pl_which((u32)i, row.icon), games);
        for (int v = 0; v < PL_SLOT; v++) {
            if (y + v < ink_top || y + v >= ink_end) continue;
            int from = slot->lo[v], till = slot->hi[v];
            if (x + from < 0) from = -x;
            if (x + till >= ink_w) till = ink_w - 1 - x;
            const u32 *in = slot->pixel + v * PL_SLOT;
            u32 *out = ink_to + (y + v) * ink_w;
            for (int u = from; u <= till; u++) {
                u32 c = in[u];
                if (c >= 0xff000000U) out[x + u] = c;
                else if (c) fk_over(out + x + u, c);
            }
        }
    }
}

/* Words with a shadow, so that they stand off the sky. */
static int pl_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    (void)ink_text(font, x + 2, y + 2, text, 0x1a1233U, limit);
    return ink_text(font, x, y, text, tone, limit);
}

static void pl_centred(const struct ink_font *font, int y, const char *text, u32 tone, int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    (void)pl_text(font, FW / 2 - width / 2, y, text, tone, limit);
}

/* A see-through strip behind small words. */
static void pl_pill(int cx, int cy, int width, int half) {
    int x0 = cx - width / 2 - half, x1 = cx + width / 2 + half;
    for (int y = cy - half; y < cy + half; y++) {
        int dy = 2 * (y - cy) + 1, in = 0;
        while ((2 * in + 1) * (2 * in + 1) + dy * dy <= 4 * half * half) in++;
        ink_fill(x0 + half - in, y, x1 - half + in, y + 1, 0x241845U, 150U);
    }
}

/* A lit board on two posts: the picture and what is known of a game. */
static void pl_billboard(const struct fk_game *game, const struct fk_row *row) {
    char words[96], line[64];
    ink_fill(96, 214, 106, 320, 0x4a2f4fU, 256U), ink_fill(FW - 106, 214, FW - 96, 320, 0x4a2f4fU, 256U);
    ink_box(22, 44, FW - 22, 222, 16, 0x6e4560U);
    ink_box(22, 44, FW - 22, 218, 16, 0xa9707aU);
    ink_box(30, 52, FW - 30, 212, 10, 0x221a42U);
    for (int x = 50; x < FW - 40; x += 44) { /* a string of bulbs */
        ink_disc((float)x, 48.0f, 6.0f, 0x8a5a68U);
        ink_disc((float)x, 48.0f, 3.5f, 0xffe9a0U);
    }
    int shown = fk_art(40, 60, 156, 144);
    int x = shown ? 214 : 50, room = FW - 44 - x;
    (void)ink_text(&plover_title, x, 84, row->name, PL_WHITE, room);
    join_facts(line, sizeof(line), game->system, ", ", game->year);
    (void)ink_text(&plover_note, x, 128, line, PL_WARM, room);
    join_facts(line, sizeof(line), game->genre, ", ", game->maker);
    (void)ink_text(&plover_note, x, 156, line, PL_WARM, room);
    if (game->players[0])
        (void)ink_text(&plover_note, x, 184, ink_note(game->players, words, sizeof(words)), 0xcfe3ffU, room);
}

static void lk_draw(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    if (!pl_painted) pl_paint_world();
    int turn = ((int)s->sel * 256 - s->off) * PL_STEP / 256;
    int is_game = !s->home && s->count && fk_game(&game);
    pl_planet(turn);
    /* The clouds drift a little as the world turns under them. */
    int drift = (turn / 90) % (FW + 200);
    fk_stamp(&pl_cloud_wide, (FW + 240 - drift) % (FW + 200) - 170, 214);
    fk_stamp(&pl_cloud_small, (2 * FW - 40 - drift) % (FW + 200) - 110, 156);
    static const short birds[][2] = {{150, 182}, {170, 172}, {196, 186}, {548, 236}, {566, 226}};
    for (u32 i = 0U; i < 5U; i++) {
        int x = birds[i][0] - (int)(drift % 60), y = birds[i][1];
        fk_line(x - 6, y - 2, x, y + 2, 2, 0x2a1c48U);
        fk_line(x, y + 2, x + 6, y - 2, 2, 0x2a1c48U);
    }
    pl_places(s, is_game);
    int right = ink_status(FW - 16, 24, PL_WHITE);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(s->root, words, sizeof(words));
    (void)pl_text(&plover_note, 16, 24, title, PL_WARM, right - 30);
    if (!s->count || !fk_row(s->sel, &row)) return;
    if (is_game) {
        pl_billboard(&game, &row);
    } else {
        pl_centred(&plover_big, 74, row.name, PL_WHITE, FW - 60);
        if (row.value[0]) {
            pl_centred(&plover_title, 120, row.value, PL_WARM, FW - 60);
        } else {
            u32 n = fk_behind(s->sel, behind, 9U), length = 0U;
            for (u32 i = 0U; i < n; i++) {
                u32 size = (u32)string_length(behind[i]);
                if (length + size + 4U > sizeof(words)) break;
                if (length) words[length++] = ' ', words[length++] = ' ', words[length++] = ' ';
                for (u32 j = 0U; behind[i][j]; j++) words[length++] = behind[i][j];
                words[length] = 0;
                if (ink_width(&plover_note, words) > FW - 90) { /* only whole names */
                    length -= size + (length > size ? 3U : 0U);
                    break;
                }
            }
            words[length] = 0;
            if (length) {
                pl_pill(FW / 2, 116, ink_width(&plover_note, words), 16);
                (void)fk_text_c(&plover_note, FW / 2, 116, words, PL_WARM, FW - 60);
            }
        }
    }
    if (row.star) ink_icon(FW - 46, 66, XI_STAR, 28, 0xffd166U);
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    pl_pill(FW / 2, 420, ink_width(&plover_note, words), 13);
    (void)fk_text_c(&plover_note, FW / 2, 420, words, PL_WHITE, 200);
}

static void ink_own_foot(void) { fk_stamp(&pl_strata, -(PL_STRATA_W - INK_SW) / 2, 0); }

static void lk_start(void) {
    pl_paint_world();
    pl_planet(0);
}
