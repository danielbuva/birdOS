/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The browser's small overlay painters; included after the surface and state declarations. */

static void draw_words(struct layer *l, int y, const char *text)
{
    /* The kit's canvas is free while no screen of it is open. */
    int w = MIN(kit_text_width(text, 2) + 24, W), h = 30;
    kit_fill(0, 0, w, h, KIT_BAR);
    kit_text_cut(12, 7, w - 24, 2, KIT_BAR_TEXT, text);
    struct pixels *p = pixels(w, h, false);
    for (int row = 0; row < h; row++)
        memcpy(p->at + row * w, kit_canvas() + row * W, (size_t)w * 4);
    int a, b, c, d;
    kit_damage(&a, &b, &c, &d);
    layer_put(l, (W - w) / 2, y, w, h, p);
}

static void draw_ring(void)
{
    if (!target.w || in_panel) {
        layer_hide(&ring);
        return;
    }
    int x = MAX(target.l - 4, 0), y = MAX(target.t - 4, 0);
    int w = MIN(target.l + target.w + 4, W) - x, h = MIN(target.t + target.h + 4, H) - y;
    if (w < 8 || h < 8)
        return;
    struct pixels *p = pixels(w, h, true);
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++) {
            int edge = MIN(MIN(i, w - 1 - i), MIN(j, h - 1 - j));
            /* Dark outside, bright inside: visible on any page. */
            p->at[j * w + i] = edge == 0 ? 0xff000000 : edge < 4 ? 0xff000000 | KIT_ACTIVE : edge == 4 ? 0xa0000000 : 0;
            if (edge > 4 && i < w - 6)
                i = w - 6;
        }
    layer_put(&ring, x, y, w, h, p);
}

static void draw_arrow(void)
{
    if (!by_stick || in_panel) {
        layer_hide(&arrow);
        return;
    }
    int x = (int)px, y = (int)py;
    if (arrow.w) {
        layer_move(&arrow, x, y);
        return;
    }
    enum { A = 26 };
    struct pixels *p = pixels(A, A, true);
    for (int j = 0; j < A; j++)
        for (int i = 0; i < A; i++) {
            bool in = i <= j && i + j < 31 && j < 25, edge = in && (i < 2 || j - i < 2 || i + j > 27);
            p->at[j * A + i] = !in ? 0 : edge ? 0xff000000 : 0xff000000 | KIT_ACTIVE;
        }
    layer_put(&arrow, x, y, A, A, p);
}
