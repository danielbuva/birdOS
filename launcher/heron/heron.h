/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Heron: the menu as a museum at night (apps/heron/README.md). Each row is a
 * framed work on one long wall; a press walks to the next. The chosen one
 * stands under a lamp, and in a list a placard beside it holds what is known
 * about it. Nothing moves at rest. */

#define INK_PAPER 0xefe8d8U
#define INK_TEXT 0x24211cU
#define INK_SOFT 0x6f6757U
#define INK_BACK 0xfffaeeU
#define INK_HUE 0x8a6a3bU
#define LK_MS 160U
#define LK_RADIUS 0
/* The hints stand on the skirting board, under a brass rail. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf0e4ccU
#define FOOT_DISC 0xd8bb82U
#define FOOT_LETTER 0x24180fU
#define FOOT_TEXT 0xf0e4ccU
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define HE_WALL 0x2b3a36U
#define HE_GOLD 0xb08d57U
#define HE_GILT 0xd8bb82U
#define HE_FLOOR 0x5a3d2bU
#define HE_LINE 372         /* where wall meets floor */

static void he_paint_room(int lamp) {
    /* Plaster in the night, darker up under the ceiling, with its panels. */
    fk_gradient(0, 0, FW, HE_LINE, 0x202d2aU, HE_WALL);
    for (int x = 8; x < FW; x += 40) {
        ink_fill(x, 56, x + 2, HE_LINE - 30, 0x34463fU, 256U);
        ink_fill(x + 2, 56, x + 3, HE_LINE - 30, 0x1c2825U, 256U);
    }
    /* The lamp's light falls in a soft cone and pools behind the work. */
    for (int y = 0; y < HE_LINE - 18; y++) {
        int half = 34 + y * 170 / HE_LINE;
        u32 share = (u32)(52 - y * 36 / HE_LINE);
        for (int k = 0; k < 7; k++)
            ink_fill(lamp - half + k * 7, y, lamp + half - k * 7, y + 1, 0xffe6b4U, share / 6U + 1U);
    }
    fn_grain(0, 0, FW, HE_LINE - 18, 7);
    /* The moulding where wall meets floor. */
    ink_fill(0, HE_LINE - 18, FW, HE_LINE, 0x1d2724U, 256U);
    ink_fill(0, HE_LINE - 18, FW, HE_LINE - 16, 0x55685fU, 256U);
    ink_fill(0, HE_LINE - 12, FW, HE_LINE - 11, 0x3a4a44U, 256U);
    ink_fill(0, HE_LINE - 2, FW, HE_LINE, 0x0e1412U, 256U);
    /* A polished floor: boards toward the lamp, each its own brown. */
    fk_gradient(0, HE_LINE, FW, FH, 0x3f2a1dU, 0x6a4932U);
    for (int k = -8; k <= 8; k++) {
        int p[4][2] = {{lamp + k * 62, HE_LINE}, {lamp + (k + 1) * 62, HE_LINE},
                       {lamp + (k + 1) * 112, FH}, {lamp + k * 112, FH}};
        if (k & 1) fk_poly(p, 4, 0x000000U, 22U);
        fk_line(lamp + k * 62, HE_LINE, lamp + k * 112, FH + 4, 2, 0x35231aU);
    }
    for (int k = 0; k < 5; k++) /* the light on the varnish */
        ink_fill(lamp - 150 + k * 22, HE_LINE, lamp + 150 - k * 22, HE_LINE + 30 - k * 4, 0xffe2a8U, 7U);
    fn_grain(0, HE_LINE, FW, FH, 9);
    /* The brass lamp on its arm. */
    ink_fill(lamp - 3, 0, lamp + 3, 8, 0x6e5326U, 256U);
    ink_box(lamp - 40, 4, lamp + 40, 16, 6, 0x8a6a2eU);
    ink_box(lamp - 38, 5, lamp + 38, 11, 3, 0xd9b56cU);
    ink_fill(lamp - 30, 6, lamp + 12, 8, 0xfff0c4U, 256U);
    ink_fill(lamp - 34, 16, lamp + 34, 18, 0xfff6d8U, 256U);
}

/* The wall, the floor and the lamp's light around `lamp`: painted once for each
 * place the lamp hangs and kept, so that a moving frame only copies it. */
static void he_room(int lamp) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int kept_lamp = -1;
    if (kept_lamp == lamp) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    he_paint_room(lamp);
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    kept_lamp = lamp;
}

/* A gilt frame and its mat: the moulding steps in, lit from the upper left,
 * with a row of beads and a flower at each corner. Drawn once for each size. */
static void he_paint_frame(int w, int h) {
    ink_fill(0, 0, w, h, HE_GOLD, 256U);
    fn_bevel(0, 0, w, h, 4, 0xf6dfa8U, 0x5c431fU, 220U);
    fn_bevel(4, 4, w - 4, h - 4, 3, 0x7a5c2cU, 0xf1d79bU, 200U);
    ink_fill(7, 7, w - 7, h - 7, 0x9c7a42U, 256U);
    for (int x = 14; x < w - 10; x += 8) {
        ink_disc((float)x, 9.5f, 2.4f, 0xe9cc8cU);
        ink_disc((float)x, (float)h - 9.5f, 2.4f, 0xc7a35fU);
    }
    for (int y = 18; y < h - 14; y += 8) {
        ink_disc(9.5f, (float)y, 2.4f, 0xe9cc8cU);
        ink_disc((float)w - 9.5f, (float)y, 2.4f, 0xc7a35fU);
    }
    for (int k = 0; k < 4; k++) {
        float x = k & 1 ? (float)w - 9.0f : 9.0f, y = k & 2 ? (float)h - 9.0f : 9.0f;
        ink_disc(x, y, 8.0f, 0x6b4f24U);
        ink_disc(x - 0.5f, y - 0.5f, 6.5f, 0xd8bb82U);
        ink_disc(x - 1.5f, y - 1.5f, 2.5f, 0xfff0c4U);
    }
    fn_bevel(12, 12, w - 12, h - 12, 3, 0x5c431fU, 0xf6dfa8U, 220U);
    ink_fill(15, 15, w - 15, h - 15, INK_PAPER, 256U);
    fn_grain(15, 15, w - 15, h - 15, 6);
    fn_bevel(21, 21, w - 21, h - 21, 2, 0x9a8f76U, 0xffffffU, 150U);
}

static void he_frame(int cx, int top, int w, int h) {
    static u32 kept[2][260 * 300];
    static int painted[2];
    int which = w > 240, x = cx - w / 2;
    fn_shadow(x, top, x + w, top + h, 8, 14, 150U);
    if (!painted[which]) {
        u32 *to = ink_to;
        int tw = ink_w, th = ink_h;
        ink_into(kept[which], w, h);
        he_paint_frame(w, h);
        ink_into(to, tw, th);
        painted[which] = 1;
    }
    fn_copy(kept[which], w, h, x, top, 0);
}

/* A work of the museum's own, for what has no picture: a plain composition in
 * the row's colour with its sign, on canvas. Which one is by the row, so it
 * stays. */
static void he_work(int x0, int y0, int x1, int y1, u32 row, u32 icon) {
    static const u32 hues[] = {0xc9655aU, 0x3f7268U, 0x35557fU, 0xb98a32U, 0x7a5a86U, 0x4f7d46U,
                               0xa9525aU, 0x3c6f8cU, 0x8d6a45U};
    u32 hue = fk_hue(row, hues, 9U);
    int w = x1 - x0, h = y1 - y0, cx = x0 + w / 2, cy = y0 + h / 2;
    fk_gradient(x0, y0, x1, y1, ink_mix(hue, INK_PAPER, 74U), ink_mix(hue, 0x000000U, 30U));
    u32 light = ink_mix(hue, INK_PAPER, 206U), shade = ink_mix(hue, 0x000000U, 96U);
    if (row % 3U == 0U) {
        int r = w * 30 / 100;
        ink_disc((float)(cx + 5), (float)(cy - h / 12 + 6), (float)r, shade);
        ink_disc((float)cx, (float)(cy - h / 12), (float)r, light);
        ink_fill(x0 + w / 10 + 4, cy + h * 24 / 100 + 4, x1 - w / 10 + 4, cy + h * 24 / 100 + 10,
                 shade, 256U);
        ink_fill(x0 + w / 10, cy + h * 24 / 100, x1 - w / 10, cy + h * 24 / 100 + 6, light, 256U);
    } else if (row % 3U == 1U) {
        int p[3][2] = {{cx, y0 + h / 8}, {x1 - w / 8, y1 - h / 6}, {x0 + w / 8, y1 - h / 6}};
        int q[3][2] = {{cx, y0 + h / 8}, {x1 - w / 8, y1 - h / 6}, {cx + w / 10, y1 - h / 6}};
        ink_fill(x0, y1 - h / 6, x1, y1, shade, 120U);
        fk_poly(p, 3, light, 256U);
        fk_poly(q, 3, hue, 90U);
    } else {
        ink_fill(x0 + w / 7 + 5, y0 + h / 7 + 6, x1 - w * 2 / 7 + 5, y1 - h * 2 / 7 + 6, shade, 150U);
        ink_fill(x0 + w / 7, y0 + h / 7, x1 - w * 2 / 7, y1 - h * 2 / 7, light, 256U);
        ink_fill(x0 + w * 2 / 7 + 5, y0 + h * 2 / 7 + 6, x1 - w / 7 + 5, y1 - h / 7 + 6, shade, 150U);
        ink_fill(x0 + w * 2 / 7, y0 + h * 2 / 7, x1 - w / 7, y1 - h / 7, ink_mix(hue, 0x000000U, 70U), 256U);
    }
    /* The weave of the canvas, and the frame's shade on it. */
    for (int y = y0 + 1; y < y1; y += 3) ink_fill(x0, y, x1, y + 1, 0x000000U, 16U);
    for (int x = x0 + 2; x < x1; x += 3) ink_fill(x, y0, x + 1, y1, 0xffffffU, 12U);
    ink_fill(x0, y0, x1, y0 + 5, 0x000000U, 60U);
    ink_fill(x0, y0 + 5, x0 + 4, y1, 0x000000U, 45U);
    int size = w * 34 / 100;
    ink_icon(cx, cy, icon, size, row % 3U == 2U ? INK_BACK : ink_mix(hue, 0x000000U, 120U));
}

/* The brass name plate under a frame, screwed on. */
static void he_plate(int cx, int y, const char *name, int limit) {
    int width = ink_width(&heron_text, name);
    if (width > limit - 30) width = limit - 30;
    int x0 = cx - width / 2 - 24, x1 = cx + (width + 1) / 2 + 24;
    fn_shadow(x0, y, x1, y + 34, 4, 8, 120U);
    fk_gradient(x0, y, x1, y + 34, 0xf0d9a4U, 0xb48e4cU);
    fn_bevel(x0, y, x1, y + 34, 2, 0xfff3d0U, 0x6b4f24U, 220U);
    for (int k = 0; k < 2; k++) {
        float sx = k ? (float)x1 - 11.0f : (float)x0 + 11.0f;
        ink_disc(sx, (float)y + 17.0f, 3.5f, 0x6b4f24U);
        ink_disc(sx - 0.7f, (float)y + 16.3f, 2.2f, 0xe9cc8cU);
    }
    (void)ink_text(&heron_text, cx - width / 2, y + 18, name, 0xfff0c8U, limit - 30);
    (void)ink_text(&heron_text, cx - width / 2, y + 17, name, 0x2a1c0eU, limit - 30);
}

static void he_head(const struct fk *s) {
    char words[96];
    u32 root = s->root;
    int right = ink_status(FW - 16, 26, INK_PAPER);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    int name = ink_width(&heron_title, title);
    ink_fill(12, 8, 24 + name, 46, 0x17201eU, 256U);
    fn_bevel(12, 8, 24 + name, 46, 2, 0x8a7446U, 0x0a0f0eU, 200U);
    (void)ink_text(&heron_title, 18, 27, title, INK_PAPER, right - 40);
}

static void he_home(const struct fk *s) {
    int cx = FW / 2, gap = FW * 40 / 100;
    he_room(cx);
    if (!s->count) return;
    for (int k = -2; k <= 2; k++) {
        struct fk_row row;
        int i = (int)s->sel + k, n = (int)s->count;
        i = ((i % n) + n) % n;
        if (n < 3 && (k < 0 || k >= n)) continue;
        int x = cx + k * gap - s->off * gap / 256;
        if (x < -130 || x > FW + 130 || !fk_row((u32)i, &row)) continue;
        he_frame(x, 70, 224, 240);
        he_work(x - 90, 92, x + 90, 288, (u32)i, row.icon);
        he_plate(x, 326, row.name, 210);
    }
    char behind[8][48];
    u32 n = fk_behind(s->sel, behind, 8U), shown = 0U;
    int wide = 0;
    for (; shown < n && shown < 6U; shown++) {
        int more = ink_width(&heron_note, behind[shown]) + 24;
        if (wide + more > FW - 40) break;
        wide += more;
    }
    int x = (FW - wide + 24) / 2;
    if (shown) ink_fill(x - 16, 392, x + wide - 8, 424, 0x2a1c12U, 190U);
    for (u32 i = 0U; i < shown; i++)
        x = ink_text(&heron_note, x, 408, behind[i], 0xf3e7cfU, FW) + 24;
}

static void he_placard(const struct fk *s, int x0, const struct fk_row *row) {
    struct fk_game game;
    char words[96], behind[9][48];
    int x1 = FW - 18, limit = x1 - x0 - 36, y = 106;
    fn_shadow(x0, 66, x1, 350, 7, 14, 150U);
    fk_gradient(x0, 66, x1, 350, 0xfaf3e2U, 0xe4dac4U);
    fn_grain(x0, 66, x1, 350, 5);
    fn_bevel(x0, 66, x1, 350, 2, 0xffffffU, 0x8d8064U, 180U);
    ink_fill(x0 + 7, 73, x1 - 7, 74, HE_GOLD, 180U);
    ink_fill(x0 + 7, 342, x1 - 7, 343, HE_GOLD, 180U);
    ink_disc((float)(x0 + x1) * 0.5f, 73.0f, 5.0f, 0x6b4f24U);
    ink_disc((float)(x0 + x1) * 0.5f - 1.0f, 72.0f, 3.0f, 0xf0d9a4U);
    (void)ink_text(&heron_title, x0 + 18, y, row->name, INK_TEXT, limit);
    ink_fill(x0 + 18, y + 26, x0 + 90, y + 28, HE_GOLD, 256U);
    y += 52;
    if (fk_game(&game)) {
        char line[64];
        (void)ink_text(&heron_text, x0 + 18, y,
                       join_facts(line, sizeof(line), game.system, ", ", game.year), INK_TEXT, limit);
        const char *rest[3] = {game.genre, game.maker, game.players};
        for (u32 i = 0U; i < 3U; i++)
            if (rest[i][0]) {
                y += 34;
                (void)ink_text(&heron_note, x0 + 18, y, i == 2U ? ink_note(rest[i], words, sizeof(words))
                               : rest[i], INK_SOFT, limit);
            }
        if (game.favorite) ink_icon(x1 - 26, 326, XI_STAR, 26, HE_GOLD);
    } else if (row->value[0]) {
        (void)ink_text(&heron_title, x0 + 18, y + 10, row->value, INK_HUE, limit);
    } else {
        u32 n = fk_behind(s->sel, behind, 9U);
        for (u32 i = 0U; i < n && i < 5U; i++, y += 31)
            (void)ink_text(&heron_note, x0 + 18, y, behind[i], INK_SOFT, limit);
    }
    if (s->count > 1U) {
        u32 length = append_number(words, 0U, s->sel + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, s->count);
        words[length] = 0;
        (void)ink_text(&heron_note, x0 + 18, 328, words, INK_SOFT, 140);
    }
}

static void he_list(const struct fk *s) {
    int cx = FW * 27 / 100 + 8, gap = FW * 44 / 100;
    struct fk_row chosen;
    he_room(cx);
    if (!s->count) return;
    for (int k = -1; k <= 2; k++) {
        struct fk_row row;
        int i = (int)s->sel + k;
        if (i < 0 || i >= (int)s->count) continue; /* a list has ends */
        int x = cx + k * gap - s->off * gap / 256;
        if (x < -140 || x > FW + 140 || !fk_row((u32)i, &row)) continue;
        he_frame(x, 62, 256, 296);
        /* The chosen game's own picture; any other row shows the museum's work. */
        if (i == (int)s->sel && ink_picture_shown()) {
            ink_fill(x - 106, 84, x + 106, 336, 0x1b1b1bU, 256U);
            if (fk_art(x - 106, 84, 212, 252)) continue;
        }
        he_work(x - 106, 84, x + 106, 336, (u32)i, row.icon);
    }
    if (fk_row(s->sel, &chosen)) he_placard(s, FW * 52 / 100 + 8, &chosen);
    /* The names to either side, on the floor: where a press goes. */
    struct fk_row near;
    if (s->sel && fk_row(s->sel - 1U, &near))
        (void)ink_text(&heron_note, 16, 408, near.name, 0xd9c8a8U, FW / 3);
    if (s->sel + 1U < s->count && fk_row(s->sel + 1U, &near))
        (void)fk_text_r(&heron_note, FW - 16, 408, near.name, 0xd9c8a8U, FW / 3);
}

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    fk_gradient(0, 0, INK_SW, h, 0x3a2517U, 0x1d120bU);
    fn_grain(0, 5, INK_SW, h, 9);
    fk_gradient(0, 0, INK_SW, 5, 0xf0d9a4U, 0x8a6a2eU);
    ink_fill(0, 5, INK_SW, 7, 0x000000U, 110U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) he_home(s);
    else he_list(s);
    he_head(s);
}

static void lk_start(void) {
    he_room(FW / 2);
    he_frame(FW / 2, 70, 224, 240);
}
