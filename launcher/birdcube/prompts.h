/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A small control with a pool of light, three dots, then its action. */

struct cube_hint {
    const char *key, *action;
    u32 tone;
    int width;
};

static void cube_key(int x, int y, const char *key, u32 tone, u32 alpha) {
    tone = key ? bird_key_fill(key, tone) : 0xc1c3cdU;
    for (int j = -20; j <= 20; j++)
        for (int i = -20; i <= 20; i++) {
            int d = i*i+j*j;
            if (d >= 400) continue;
            u32 glow = (u32)(400-d);
            u32 a = glow*glow*glow >> 19;
            if (!key) {
                a >>= 1;
                if (d < 137) a = d < 4 || (d >= 14 && d < 21) || (d >= 41 && d < 56) ||
                                 (d >= 89 && d < 110) ? 202U : 97U;
            }
            cube_fill(x+i, y+j, 1, 1, tone, a*alpha >> 8);
        }
    if (key) {
        const char *glyph = bird_key_mark(key);
        (void)cube_text(&cube_big, x-cube_width(&cube_big,glyph)/2, y, glyph,
                        0xffffffU, alpha, 40);
        bird_key_over(key, x, y, 20, 0xffffffU, cube_dot);
    }
    for (int i = 0; i < 3; i++) cube_fill(x+21+i*7, y-2, 3, 3, 0xffffffU, alpha*7U/8U);
}

static void cube_hints(int level, u64 now) {
    const struct cube_face *face = cube_face;
    u32 alpha = 256U;
    /* Let the former action go dark before writing its replacement.
     * Simultaneous sets of words make both unreadable. */
    if (!level && cube_anim >= CUBE_TURN_LEFT && cube_anim <= CUBE_TURN_DOWN &&
        cube_from->hub != cube_face->hub) {
        float t = cube_turn(now);
        if (t < .47f) face = cube_from;
        alpha = 73U + (u32)(183.0f*cube_sat(cube_abs(t-.47f)*3.05f));
    } else if (!level && cube_anim == CUBE_BACK) {
        float t = (float)(now-cube_anim_at)/(CUBE_BACK_MS + !CUBE_BACK_MS);
        alpha = (u32)(256.0f*cube_sat((t-.40f)*1.94f));
    }
    if (!alpha) return;
    struct cube_hint hints[5];
    char words[5][64];
    int n = 0, total = 0;
    const char *action = selected_action();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        hints[n++] = (struct cube_hint){"B", menu_word[WORD_KEEP], 0xec1554U, 0};
        hints[n++] = (struct cube_hint){"A", menu_word[WORD_REPLACE], 0x00e99cU, 0};
    } else {
        if (!level && face->hub) {
            hints[n++] = (struct cube_hint){0, menu_word[WORD_SELECT], 0, 0};
            if (action) action = menu_node[face->node].label;
        } else {
            if (level && !selected_can_be_favorite() && random_scope() == RANDOM_NONE)
                hints[n++] = (struct cube_hint){0, menu_word[WORD_SELECT], 0, 0};
            if (level || selection || face == cube_from)
                hints[n++] = (struct cube_hint){"B", menu_word[level ? WORD_BACK : WORD_CANCEL],
                                               0xe40052U, 0};
        }
        if (action) hints[n++] = (struct cube_hint){"A", action, 0x00e397U, 0};
        if (level && selected_can_be_favorite())
            hints[n++] = (struct cube_hint){"Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO],
                                           0xffae0aU, 0};
        if (level && random_scope() != RANDOM_NONE)
            hints[n++] = (struct cube_hint){"X", menu_word[WORD_RANDOM], 0x558dffU, 0};
    }
    if (!n) return;
    int room = 660/n-53;
    for (int i = 0; i < n; i++) {
        struct cube_hint *h = &hints[i];
        h->action = cube_title(h->action, words[i], sizeof(words[i]));
        h->width = cube_width(&cube_small, h->action);
        if (h->width > room) h->width = room;
        total += h->width + 55;
    }
    int gap = n > 1 ? (666 - total)/(n - 1) : 0;
    int space = !level && face->hub ? 20 : 54;
    if (gap > space) gap = space;
    int x = (CW - total - gap*(n-1))/2 + 12, y = 444;
    for (int i = 0; i < n; i++) {
        struct cube_hint *h = &hints[i];
        cube_key(x, y, h->key, h->tone, alpha);
        cube_text(&cube_small, x+43, y, h->action, 0xf5f5f6U, alpha, h->width);
        x += h->width + 55 + gap;
    }
}
