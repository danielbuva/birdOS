/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Small square covers, read one at a time when no press waits, and kept. For a
 * look with LOOK_PICTURES 2 and LK_IDLE, after kit.h. Used by basics and by the
 * classic frontends (harrier). */
#ifndef BIRD_THUMBS_H
#define BIRD_THUMBS_H

#define BS_SLOTS 24U
#define BS_PIX 152
static struct { u32 item, stamp; u8 there; u32 pixel[BS_PIX * BS_PIX]; } bs_slot[BS_SLOTS];
static u32 bs_tint, bs_share; /* bs_art mixes this much of it in */
static u32 bs_stamp, bs_large[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
/* What the last frame wanted a picture for and did not have. */
static u32 bs_want = ITEM_NONE;


static int bs_find(u32 item) {
    for (u32 i = 0U; i < BS_SLOTS; i++)
        if (bs_slot[i].item == item + 1U) return (int)i;
    return -1;
}

#ifdef THUMBS_MORE /* a look's own reading, once no cover waits */
static int more_due(void);
static void more_read(void);
#endif

static int lk_idle_wanted(void) {
#ifdef THUMBS_MORE
    if (bs_want == ITEM_NONE && !saver && !menu_dim_level && more_due()) return 1;
#endif
#ifdef THUMBS_ABOUT /* and the chosen game's details, once no cover waits */
    if (look_about_due()) return 1;
#endif
    return bs_want != ITEM_NONE && pictures_installed && !saver && !menu_dim_level;
}

static void lk_idle(void) {
    u32 item = bs_want, old = 0U, w = 0U, h = 0U;
#ifdef THUMBS_MORE
    if (item == ITEM_NONE && more_due()) {
        more_read();
        return;
    }
#endif
#ifdef THUMBS_ABOUT
    if (item == ITEM_NONE || !pictures_installed) {
        look_read_about();
        return;
    }
#endif
    bs_want = ITEM_NONE;
    for (u32 i = 1U; i < BS_SLOTS; i++)
        if (bs_slot[i].stamp < bs_slot[old].stamp) old = i;
    bs_slot[old].item = item + 1U;
    bs_slot[old].stamp = ++bs_stamp;
    bs_slot[old].there = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U) return;
    art_draw(bs_large, w, picture_blocks, w, h);
    u32 side = w < h ? w : h; /* cut square, nearer the top: titles sit there */
    for (u32 y = 0U; y < BS_PIX; y++)
        for (u32 x = 0U; x < BS_PIX; x++)
            bs_slot[old].pixel[y * BS_PIX + x] =
                bs_large[((h - side) / 4U + y * side / BS_PIX) * w + (w - side) / 2U +
                         x * side / BS_PIX];
    bs_slot[old].there = 1U;
}

/* A square picture with round corners. 0: none yet, or none at all. */
static int bs_art(u32 item, int x0, int y0, int size, int r) {
    if (item >= ITEM_MEDIA) return 0;
    int at = bs_find(item);
    if (at < 0) {
        if (bs_want == ITEM_NONE) bs_want = item;
        return 0;
    }
    bs_slot[at].stamp = ++bs_stamp;
    if (!bs_slot[at].there) return 0;
    for (int y = 0; y < size; y++) {
        int d = y < r ? r - y : size - 1 - y < r ? y - (size - 1 - r) : 0, in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        if (y0 + y < ink_top || y0 + y >= ink_end) continue;
        const u32 *from = bs_slot[at].pixel + y * BS_PIX / size * BS_PIX;
        for (int x = in; x < size - in; x++)
            if (x0 + x >= 0 && x0 + x < ink_w)
                ink_to[(y0 + y) * ink_w + x0 + x] =
                    bs_share ? ink_mix(from[x * BS_PIX / size], bs_tint, bs_share)
                             : from[x * BS_PIX / size];
    }
    return 1;
}

#endif
