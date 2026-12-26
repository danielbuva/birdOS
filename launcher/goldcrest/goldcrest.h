/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Goldcrest: the menu as boxes inside boxes (apps/goldcrest/README.md). Home is
 * nine boxes, each with its rows to be seen inside. The chosen row of a box is
 * itself open a little, showing what it holds, and A brings that box up to fill
 * the screen; B puts it back where it was. The rims round the screen are the
 * boxes you are inside. Nothing wakes at rest.
 *
 * A place is drawn once, out of sight. A zoom scales that picture into a
 * growing frame over the one before. Only screen lines that differ from the
 * last frame are written. Built only as a look; part of bird-launcher.c. All
 * drawing is our own; the letters and icons are xmbird's generated tables. */

#define INK_PAPER 0xfbf6eaU
#define INK_TEXT 0x2a2420U
#define INK_SOFT 0x857a6dU
#define INK_BACK 0xece3cdU   /* the hints' ground, and fields on a sheet */
#include "../fantail/draw.h"

#ifndef GZOOM_MS
#define GZOOM_MS 160U       /* 0: every press cuts */
#endif
#define GFRAME_MS 16U
#define GROW 38             /* a closed row */
#define GOPEN 176           /* the chosen one */
#define GTOP 60             /* below the place's name */
#define GBOTTOM 432
#define GWHITE 0xfffdf8U

struct gc_rect { int x, y, w, h; };

static u32 gc_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 gc_other[INK_SW * INK_FOOT] __attribute__((aligned(16)));    /* where a zoom goes */
static u32 gc_old[INK_SW * INK_FOOT] __attribute__((aligned(16)));      /* and where it began */
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} gc_scratch;
static u32 gc_pictured;

static struct {
    int shown, flip;
    u32 view, page, place, level, chosen;
    int way;                    /* 1 into a box, -1 out of it, 0 at rest */
    struct gc_rect box, lit;    /* the zoom's box; where the chosen one is now */
    u64 started, next, foot;
} gc_at;

/* The box of a root on Home. */
/* The ordinary glyphs are drawn at their native mask size. The generic
 * sampler's bilinear coordinates reduce to the exact source pixel. */
static int gc_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    if (limit <= 0) return x;
    if (ink_coded(text)) return ink_text(font, x, y, text, tone, limit);
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut = ink_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        int left = pen + g->left, y0 = top + g->top;
        int from = left < 0 ? -left : 0;
        int to = left + g->width > ink_w ? ink_w - left : g->width;
        int first = y0 < ink_top ? ink_top - y0 : 0;
        int last = y0 + g->height > ink_end ? ink_end - y0 : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = ink_to + (y0 + row) * ink_w;
            const u8 *in = font->bits + g->at + row * g->width;
            for (int col = from; col < to; col++)
                if (in[col]) out[left+col] = ink_mix(out[left+col], tone, in[col]);
        }
        pen += g->advance;
    }
    if (cut) pen = gc_text(font, pen, y, "...", tone, limit);
    return pen;
}

static struct gc_rect gc_cell(u32 i) {
    struct gc_rect r = {12 + (int)(i % 3U) * 234, 52 + (int)(i / 3U) * 128, 228, 122};
    return r;
}

static int gc_leads(u32 item) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
    }
    return item >= ITEM_SYSTEM;
}

/* A box: a painted rim and a pale inside. */
static void gc_box(struct gc_rect r, int rim, u32 paint, u32 inside, int round) {
    ink_box(r.x, r.y, r.x + r.w, r.y + r.h, round, paint);
    ink_box(r.x + rim, r.y + rim, r.x + r.w - rim, r.y + r.h - rim, round - rim / 2, inside);
}

static void gc_home(void) {
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    int status;
    if (count > 9U) count = 9U;
    status = ink_status(INK_SW - 16, 27, INK_TEXT);
    (void)status;
    (void)gc_text(&ink_big, 16, 28, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), INK_TEXT, 200);
    for (u32 i = 0U; i < count; i++) {
        struct gc_rect r = gc_cell(i);
        u32 node = menu_row[i], hue = ink_hue(node), muted = 0U, n = 0U;
        const struct menu_node *at = &menu_node[node];
        int lit = i == selection, quiet = row_is_muted(i);
        u32 paint = quiet ? ink_mix(INK_PAPER, hue, 110U) : hue;
        u8 behind[MENU_ROWS_MAX];
        char words[40];
        if (lit) {
            r.x -= 5, r.y -= 5, r.w += 10, r.h += 10;
            ink_box(r.x - 3, r.y - 3, r.x + r.w + 3, r.y + r.h + 3, 17, INK_TEXT);
            gc_at.lit = r;
            look_chosen(r.y - 3, r.y + r.h + 3);
        }
        gc_box(r, 6, paint, lit ? GWHITE : ink_mix(GWHITE, hue, 22U), 14);
        ink_box(r.x, r.y, r.x + r.w, r.y + 32, 14, paint);
        ink_fill(r.x, r.y + 20, r.x + r.w, r.y + 32, paint, 256U);
        ink_icon(r.x + 22, r.y + 17, ink_node_icon(node), 24, GWHITE);
        (void)gc_text(&ink_mid, r.x + 40, r.y + 17,
                       ink_title(at->label, words, sizeof(words)), GWHITE, r.w - 50);
        if (at->kind == MENU_KIND_PAGE) n = menu_page_rows(node, behind, &muted);
        else if (at->kind == MENU_KIND_LIST && list_known(at->target)) n = list_count(at->target);
        if (at->kind == MENU_KIND_PAGE) {
            /* What is in it, in two columns of little boxes. */
            for (u32 j = 0U; j < n && j < 6U; j++) {
                int x = r.x + 11 + (int)(j & 1U) * ((r.w - 24) / 2 + 2);
                int y = r.y + 37 + (int)(j / 2U) * 26, w = (r.w - 24) / 2;
                ink_box(x, y, x + w, y + 22, 6, ink_mix(GWHITE, hue, lit ? 56U : 44U));
                (void)gc_text(&ink_small, x + 6, y + 11,
                               ink_title(menu_node[behind[j]].label, words, sizeof(words)), INK_TEXT,
                               w - 10);
            }
        } else if (n) {
            u32 length = append_number(words, 0U, n);
            words[length] = 0;
            (void)gc_text(&ink_big, r.x + (r.w - ink_width(&ink_big, words)) / 2, r.y + 76, words,
                           paint, r.w);
        } else {
            ink_icon(r.x + r.w / 2, r.y + 76, ink_node_icon(node), 46, ink_mix(GWHITE, hue, 110U));
        }
    }
}

/* What the chosen box holds, in the room `r` inside it. */
static void gc_inside(u32 item, struct gc_rect r, u32 hue) {
    const struct menu_node *node = 0;
    u32 n = 0U, muted = 0U;
    u8 behind[MENU_ROWS_MAX];
    char words[96];
    u32 place = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
    struct look_lines details;
    int told = ink_details(&details);
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) {
        int high = r.h, wide = (int)picture_width * high / (int)picture_height;
        if (wide > r.w) wide = r.w, high = (int)picture_height * wide / (int)picture_width;
        int px = r.x + r.w - wide, py = r.y + (r.h - high) / 2;
        art_draw(gc_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
        u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
        for (int y = 0; y < high; y++) {
            const u32 *row = gc_scratch.art + (((u32)y * sy) >> 16) * picture_width;
            u32 *out = ink_to + (py + y) * ink_w + px;
            for (int x = 0; x < wide; x++) out[x] = row[((u32)x * sx) >> 16];
        }
        gc_pictured = place;
        if (told && r.w - wide > 120) {
            (void)gc_text(&ink_small, r.x + 8, r.y + r.h / 2 + 30, details.who, INK_TEXT, r.w - wide - 24);
            (void)gc_text(&ink_small, r.x + 8, r.y + r.h / 2 + 52, details.what, INK_SOFT, r.w - wide - 24);
        }
        if (item < ITEM_MEDIA && r.w - wide > 180)
            (void)gc_text(&ink_mid, r.x + 8, r.y + r.h / 2,
                           ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                      sizeof(words)),
                           INK_SOFT, r.w - wide - 24);
        return;
    }
    if (item < ITEM_MEDIA && view_takes_pictures() && gc_pictured == place && picture_item != item) {
        ink_box(r.x + r.w - r.h, r.y, r.x + r.w, r.y + r.h, 8, ink_mix(GWHITE, hue, 30U));
        return;
    }
    if (node && node->kind == MENU_KIND_PAGE) n = menu_page_rows(item & ITEM_INDEX, behind, &muted);
    if (node && node->kind == MENU_KIND_PAGE && n) {
        int w = (r.w - 12) / 3;
        for (u32 i = 0U; i < n && i < 9U; i++) {
            int x = r.x + (int)(i % 3U) * (w + 6), y = r.y + (int)(i / 3U) * 34;
            if (y + 28 > r.y + r.h) break;
            ink_box(x, y, x + w, y + 28, 8, hue);
            ink_box(x + 3, y + 3, x + w - 3, y + 25, 6, GWHITE);
            (void)gc_text(&ink_small, x + 10, y + 14,
                           ink_title(menu_node[behind[i]].label, words, sizeof(words)), INK_TEXT,
                           w - 18);
        }
        return;
    }
    if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
        list_known(node->target))
        n = list_count(node->target);
    ink_icon(r.x + r.w - 50, r.y + r.h / 2, ink_item_icon(item), 76, ink_mix(GWHITE, hue, 200U));
    if (told) {
        (void)gc_text(&ink_small, r.x + 8, r.y + r.h / 2 + 30, details.who, INK_TEXT, r.w - 110);
        (void)gc_text(&ink_small, r.x + 8, r.y + r.h / 2 + 52, details.what, INK_SOFT, r.w - 110);
    }
    if (n) {
        u32 length = append_number(words, 0U, n);
        words[length] = 0;
        (void)gc_text(&ink_big, r.x + 8, r.y + r.h / 2, words, hue, 200);
    } else if (item < ITEM_MEDIA) {
        (void)gc_text(&ink_mid, r.x + 8, r.y + r.h / 2,
                       ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                  sizeof(words)),
                       INK_SOFT, r.w - 110);
    }
}

static void gc_list(u32 hue, u32 level) {
    u32 count = current_count();
    int rim = (int)level * 7, x0, x1, first, y = GTOP + rim / 2;
    int bottom = GBOTTOM - rim, fit;
    if (rim > 28) rim = 28;
    x0 = rim + 16, x1 = INK_SW - rim - 16;
    fit = 1 + (bottom - y - GOPEN - 4) / GROW;
    first = (int)selection - 2;
    if (first > (int)count - fit) first = (int)count - fit;
    if (first < 0) first = 0;
    for (int n = 0; n < fit && first + n < (int)count; n++) {
        u32 row = (u32)(first + n), item = item_on_row(row);
        int lit = row == selection, muted, star, x = x0 + 14, right = x1 - 16, middle;
        struct gc_rect r = {x0, y, x1 - x0, lit ? GOPEN : GROW - 4};
        const char *name = item_name(item), *value = 0;
        char small[96], value_words[64];
        u32 ink, paint;
        y += r.h + 4;
        if (!name) continue;
        muted = view == VIEW_MENU && row_is_muted(row);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
        else name = ink_system(name, small, sizeof(small));
        ink = muted ? INK_SOFT : INK_TEXT;
        paint = muted ? ink_mix(INK_PAPER, hue, 110U) : hue;
        if (lit) {
            gc_at.lit = r;
            gc_box(r, 6, paint, GWHITE, 14);
        } else {
            gc_box(r, 2, ink_mix(INK_PAPER, hue, 120U), ink_mix(GWHITE, hue, 20U), 8);
        }
        middle = lit ? r.y + 24 : r.y + r.h / 2;
        ink_icon(x + 10, middle, ink_item_icon(item), lit ? 28 : 22, paint);
        x += 32;
        if (value) {
            const char *shown = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&ink_mid, shown);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 200) width = 200;
            if (chevrons) {
                (void)gc_text(&ink_mid, right - 12, middle, ">", ink, 16);
                (void)gc_text(&ink_mid, right - 32 - width, middle, "<", ink, 16);
                right -= 16;
            }
            (void)gc_text(&ink_mid, right - width, middle, shown, lit ? ink : INK_SOFT, width + 4);
            right -= width + (chevrons ? 28 : 14);
        } else if (gc_leads(item)) {
            /* A box with a box in it. */
            ink_box(right - 16, middle - 8, right, middle + 8, 3, paint);
            ink_box(right - 13, middle - 5, right - 3, middle + 5, 2, GWHITE);
            ink_box(right - 11, middle - 3, right - 5, middle + 3, 1, paint);
            right -= 26;
        }
        {
            const struct ink_font *font = lit ? &ink_big : &ink_mid;
            int end = gc_text(font, x, middle, name, ink, right - x - (star ? 28 : 0));
            if (star) ink_icon(end + 16, middle, XI_STAR, 18, 0xd99a00U);
        }
        if (lit) {
            struct gc_rect room = {r.x + 46, r.y + 48, r.w - 62, r.h - 60};
            gc_inside(item, room, hue);
        }
    }
}

/* The place on screen, whole, into `to`. */
static void gc_compose(u32 *to) {
    u32 root, level, hue, count = current_count();
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    ink_where(&root, &level);
    hue = root ? ink_hue(root) : INK_TEXT;
    ink_into(to, INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, level ? hue : INK_PAPER, 256U);
    gc_at.lit = gc_cell(4);
    if (!level) {
        gc_home();
        return;
    }
    {
        /* The rims of the boxes we are in, then the inside of this one. */
        int rims = level > 4U ? 4 : (int)level;
        for (int i = 1; i <= rims; i++)
            ink_box((i - 1) * 7 + 3, (i - 1) * 4 + 3, INK_SW - (i - 1) * 7 - 3,
                    INK_FOOT - (i - 1) * 7 - 3, 18, i & 1 ? ink_mix(hue, GWHITE, 90U) : hue);
        ink_box(rims * 7 + 3, rims * 4 + 3, INK_SW - rims * 7 - 3, INK_FOOT - rims * 7 - 3, 14,
                INK_PAPER);
    }
    if (sheet) {
        ink_sheet(gc_scratch.sheet, 384, hue);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(36 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = gc_scratch.sheet[y * INK_W + x];
        return;
    }
    {
        int left = (level > 4U ? 4 : (int)level) * 7 + 18, y = 34 + ((int)level - 1) * 4;
        char words[96], crumb[64];
        int status = ink_status(INK_SW - left, y, INK_TEXT);
        if (level > 1U) {
            const char *s = ink_title(menu_node[root].label, crumb, sizeof(crumb));
            left = gc_text(&ink_mid, left, y + 2, s, INK_SOFT, 180) + 10;
            left = gc_text(&ink_mid, left, y + 2, "/", INK_SOFT, 20) + 10;
        }
        left = gc_text(&ink_big, left, y, ink_place(root, words, sizeof(words)), hue,
                        status - left - 120);
        if (count > 6U) {
            u32 length = append_number(words, 0U, selection + 1U);
            words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
            length = append_number(words, length, count);
            words[length] = 0;
            (void)gc_text(&ink_small, status - 20 - ink_width(&ink_small, words), y, words,
                           INK_SOFT, 120);
        }
    }
    gc_list(hue, level);
    if (!count && view != VIEW_MENU) {
        char words[48];
        (void)gc_text(&ink_mid, 60, GTOP + 40, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                       INK_SOFT, 300);
    }
    {
        const char *note = selected_note();
        if (note) {
            char words[96];
            const char *shown = ink_note(note, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > 500) width = 500;
            ink_box(INK_SW / 2 - width / 2 - 12, INK_FOOT - 30, INK_SW / 2 + width / 2 + 12,
                    INK_FOOT - 6, 10, INK_TEXT);
            (void)gc_text(&ink_small, INK_SW / 2 - width / 2, INK_FOOT - 18, shown, GWHITE, 500);
        }
    }
}

/* A frame of a zoom: the smaller place, whole, and the larger one shrunk into a
 * frame between its box and the screen. gc_back[flip] holds the screen, the new
 * place is in gc_other. t: 0 to 256 of the way. */
static void gc_zoom(int t) {
    u32 *to = gc_back[!gc_at.flip];
    int ease = 256 - ((256 - t) * (256 - t) >> 8);
    /* In: the old stays still and the new grows. Out: the new shows and the
     * old shrinks. gc_other is the new place either way; gc_old the old. */
    const u32 *under = gc_at.way > 0 ? gc_old : gc_other;
    const u32 *over = gc_at.way > 0 ? gc_other : gc_old;
    int k = gc_at.way > 0 ? ease : 256 - ease;
    struct gc_rect b = gc_at.box, r;
    r.x = b.x - b.x * k / 256;
    r.y = b.y - b.y * k / 256;
    r.w = b.w + (INK_SW - b.w) * k / 256;
    r.h = b.h + (INK_FOOT - b.h) * k / 256;
    for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)under)[i];
    if (r.w < 2 || r.h < 2) return;
    u32 sx = (INK_SW << 16) / (u32)r.w, sy = ((u32)INK_FOOT << 16) / (u32)r.h;
    for (int y = 0; y < r.h; y++) {
        const u32 *row = over + (((u32)y * sy) >> 16) * INK_SW;
        u32 *out = to + (r.y + y) * INK_SW + r.x;
        for (int x = 0; x < r.w; x++) out[x] = row[((u32)x * sx) >> 16];
    }
}

/* Compare exact scanline damage in eight-pixel groups. */
static int gc_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void gc_draw_changed(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && gc_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !gc_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i+1] = in[i+1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void gc_present(int shown) {
    gc_draw_changed(gc_back[!gc_at.flip], gc_back[gc_at.flip], shown);
    gc_at.flip = !gc_at.flip;
}

static void gc_frame_at(u64 now) {
    int shown = gc_at.shown;
#ifdef GOLDCREST_ALWAYS_WHOLE /* for the test: every line written */
    shown = 0;
#endif
    if (gc_at.way && now < gc_at.started + GZOOM_MS) {
        gc_zoom((int)((now - gc_at.started) * 256U / (GZOOM_MS ? GZOOM_MS : 1U)));
    } else {
        u32 *to = gc_back[!gc_at.flip];
        if (gc_at.way) {
            for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)gc_other)[i];
            gc_at.way = 0;
        } else {
            gc_compose(to);
        }
    }
    gc_present(shown);
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = gc_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = gc_at.shown && view == gc_at.view && menu_page == gc_at.page && place == gc_at.place;
    if (!same) {
        int sheet = view == VIEW_ADD || gc_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    gc_at.view == VIEW_CHOICES;
        gc_at.way = 0;
        if (may && !sheet && level != gc_at.level) {
            struct gc_rect from = gc_at.lit; /* the chosen box, before */
            gc_at.way = level > gc_at.level ? 1 : -1;
            for (int i = 0; i < INK_SW * INK_FOOT / 2; i++)
                ((u64 *)gc_old)[i] = ((const u64 *)gc_back[gc_at.flip])[i];
            gc_compose(gc_other);
            /* Out of the box we were in: it is where the new choice is. */
            gc_at.box = gc_at.way > 0 ? from : gc_at.lit;
            /* One step already, so the first frame shows the press. */
            gc_at.started = now - GFRAME_MS;
        }
    } else {
        gc_at.way = 0;
    }
    gc_at.view = view, gc_at.page = menu_page, gc_at.place = place, gc_at.level = level;
    gc_at.chosen = selection;
    gc_frame_at(now);
    ink_show_foot(&gc_at.foot, gc_at.shown, level);
    gc_at.shown = 1;
    gc_at.next = now + GFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: one closed box. */
static int look_startup(void) {
    struct gc_rect r = {200, 130, 320, 200};
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(gc_back[1], INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    gc_box(r, 14, ink_hue(MENU_NODE_PLAY), GWHITE, 24);
    ink_show(gc_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* The d-pad on Home: from box to box. */
static int look_press(u32 code, int *redraw) {
    u32 count = menu_row_count > 9U ? 9U : menu_row_count, next = selection;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !count) return 0;
    if (code == BTN_DPAD_LEFT) next = selection % 3U ? selection - 1U : selection + 2U;
    else if (code == BTN_DPAD_RIGHT) next = selection % 3U < 2U ? selection + 1U : selection - 2U;
    else if (code == BTN_DPAD_UP) next = selection >= 3U ? selection - 3U : selection + 6U;
    else if (code == BTN_DPAD_DOWN) next = selection < 6U ? selection + 3U : selection - 6U;
    else return 0;
    if (next >= count) next = count - 1U;
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, menu_row[next]);
    *redraw = 1;
    chime(CHIME_MOVE);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!gc_at.way || saver || menu_dim_level) return timeout_ms;
    wait = gc_at.next > now ? gc_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!gc_at.way || saver || menu_dim_level || now < gc_at.next) return;
    gc_at.next = now + GFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    gc_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* One more box, come up out of the others: the rows are boxes in it, and the
 * chosen one stands open in its own colour. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xe0583fU, 0x3a86c8U, 0xd9a020U, 0x3f9d62U, 0x8d5cc0U,
                                        0x4f6d7aU, 0xb5567aU};
    char text[64];
    int h = 112 + v->count * 48, x0 = 140, x1 = 580, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0 - 8, top - 8, x1 + 8, bottom + 8, 24, hue[v->at % 5]);
    ink_box(x0, top, x1, bottom, 18, INK_BACK);
    ink_box(x0 + 8, top + 8, x1 - 8, bottom - 8, 14, INK_PAPER);
    gc_text(&ink_mid, x0 + 30, top + 36, ink_title(v->title, text, sizeof(text)), INK_TEXT, 280);
    if (v->battery[0])
        gc_text(&ink_small, x1 - 30 - ink_width(&ink_small, v->battery), top + 36, v->battery, INK_SOFT, 80);
    for (int row = 0; row < v->count; row++) {
        int y = top + 64 + row * 48, lit = row == v->at;
        u32 tone = lit ? GWHITE : INK_TEXT;
        ink_box(x0 + 22, y + 2, x1 - 22, y + 44, 10, hue[row % 5U]);
        if (!lit) ink_box(x0 + 25, y + 5, x1 - 25, y + 41, 8, GWHITE);
        else ink_box(x1 - 66, y + 12, x1 - 34, y + 34, 5, GWHITE); /* a box inside */
        gc_text(&ink_mid, x0 + 40, y + 23, ink_title(v->label[row], text, sizeof(text)), tone, 240);
        if (row == v->light) {
            int end = lit ? x1 - 80 : x1 - 44, at = end - 16 - ink_width(&ink_small, v->value);
            gc_text(&ink_small, at, y + 23, v->value, tone, 80);
            gc_text(&ink_small, at - 16, y + 23, "<", tone, 20);
            gc_text(&ink_small, end - 10, y + 23, ">", tone, 20);
        }
    }
    int x = x0 + 30, y = bottom - 30;
    x = gc_text(&ink_small, x, y, "A ", INK_TEXT, 40);
    x = gc_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 150) + 24;
    x = gc_text(&ink_small, x, y, "B ", INK_TEXT, 40);
    gc_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 150);
    return (struct quick_rect){x0 - 8, top - 8, x1 + 8, bottom + 8};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(gc_back[1], INK_SW, INK_FOOT);
    (void)gc_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 270, goodbye_title(), INK_TEXT, 640);
    ink_show(gc_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
