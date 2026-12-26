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
#include "../flock/kit.h"
#include "assets.generated.h"

#define HE_WALL 0x2b3a36U
#define HE_GOLD 0xb08d57U
#define HE_GILT 0xd8bb82U
#define HE_FLOOR 0x5a3d2bU
#define HE_LINE 372         /* where wall meets floor */

static void he_paint_room(int lamp) {
    ink_fill(0, 0, FW, HE_LINE, HE_WALL, 256U);
    for (int x = 8; x < FW; x += 40) ink_fill(x, 56, x + 2, HE_LINE - 12, 0x31423dU, 256U);
    ink_fill(0, HE_LINE - 12, FW, HE_LINE, 0x1d2724U, 256U);
    ink_fill(0, HE_LINE, FW, FH, HE_FLOOR, 256U);
    for (int k = -7; k <= 7; k++)
        fk_line(lamp + k * 62, HE_LINE, lamp + k * 112, FH + 6, 3, 0x4a3123U);
    for (int y = 0; y < HE_LINE - 12; y++) {
        int half = 30 + y * 170 / HE_LINE;
        ink_fill(lamp - half, y, lamp + half, y + 1, 0xffeabeU, (u32)(58 - y * 44 / HE_LINE));
    }
    ink_box(lamp - 34, 0, lamp + 34, 10, 4, HE_GOLD);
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

/* The frame and its mat; the canvas inside is left to the caller. */
static void he_frame(int cx, int top, int w, int h) {
    int x = cx - w / 2;
    /* Only the strips that show past the frame are blended. */
    ink_fill(x + w, top + 10, x + w + 10, top + h, 0x000000U, 70U);
    ink_fill(x + 8, top + h, x + w + 10, top + h + 12, 0x000000U, 70U);
    ink_fill(x, top, x + w, top + h, HE_GOLD, 256U);
    ink_fill(x + 4, top + 4, x + w - 4, top + h - 4, HE_GILT, 256U);
    ink_fill(x + 8, top + 8, x + w - 8, top + h - 8, 0x8a6a3bU, 256U);
    ink_fill(x + 14, top + 14, x + w - 14, top + h - 14, INK_PAPER, 256U);
}

/* A work of the museum's own, for what has no picture: a plain composition in
 * the row's colour with its sign. Which one is by the row, so it stays. */
static void he_work(int x0, int y0, int x1, int y1, u32 row, u32 icon) {
    static const u32 hues[] = {0xc9655aU, 0x3f7268U, 0x35557fU, 0xb98a32U, 0x7a5a86U, 0x4f7d46U,
                               0xa9525aU, 0x3c6f8cU, 0x8d6a45U};
    u32 hue = fk_hue(row, hues, 9U);
    int w = x1 - x0, h = y1 - y0, cx = x0 + w / 2, cy = y0 + h / 2;
    ink_fill(x0, y0, x1, y1, ink_mix(hue, INK_PAPER, 40U), 256U);
    u32 light = ink_mix(hue, INK_PAPER, 200U);
    if (row % 3U == 0U) {
        ink_disc((float)cx, (float)(cy - h / 12), (float)(w * 30 / 100), light);
        ink_fill(x0 + w / 10, cy + h * 24 / 100, x1 - w / 10, cy + h * 24 / 100 + 6, light, 256U);
    } else if (row % 3U == 1U) {
        int p[3][2] = {{cx, y0 + h / 8}, {x1 - w / 8, y1 - h / 6}, {x0 + w / 8, y1 - h / 6}};
        fk_poly(p, 3, light, 256U);
    } else {
        ink_fill(x0 + w / 7, y0 + h / 7, x1 - w * 2 / 7, y1 - h * 2 / 7, light, 256U);
        ink_fill(x0 + w * 2 / 7, y0 + h * 2 / 7, x1 - w / 7, y1 - h / 7, ink_mix(hue, 0x000000U, 70U), 256U);
    }
    int size = w * 34 / 100;
    ink_icon(cx, cy, icon, size, row % 3U == 2U ? INK_BACK : ink_mix(hue, 0x000000U, 120U));
}

/* The brass-edged name plate under a frame. */
static void he_plate(int cx, int y, const char *name, int limit) {
    int width = ink_width(&heron_text, name);
    if (width > limit) width = limit;
    ink_box(cx - width / 2 - 14, y, cx + width / 2 + 14, y + 34, 2, HE_GOLD);
    ink_fill(cx - width / 2 - 12, y + 2, cx + width / 2 + 12, y + 32, INK_PAPER, 256U);
    (void)ink_text(&heron_text, cx - width / 2, y + 17, name, INK_TEXT, limit);
}

static void he_head(const struct fk *s) {
    char words[96];
    u32 root = s->root;
    int right = ink_status(FW - 16, 26, INK_PAPER);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    ink_fill(12, 8, 24 + ink_width(&heron_title, title), 46, 0x1d2724U, 256U);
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
    ink_fill(x1, 74, x1 + 6, 350, 0x000000U, 70U);
    ink_fill(x0 + 6, 350, x1 + 6, 356, 0x000000U, 70U);
    ink_fill(x0, 66, x1, 350, INK_PAPER, 256U);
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

static void lk_draw(const struct fk *s) {
    if (s->home) he_home(s);
    else he_list(s);
    he_head(s);
}

static void lk_start(void) {
    he_room(FW / 2);
    he_frame(FW / 2, 70, 224, 240);
}
