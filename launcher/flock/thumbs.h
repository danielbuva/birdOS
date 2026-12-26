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

#ifdef THUMBS_WHOLE
/* bs_large (w by h) fitted whole into a square. What it leaves open is filled
 * with a few of its own colours run into each other and darkened. */
static void bs_whole(u32 *out, u32 w, u32 h) {
    u32 side = w > h ? w : h;
    u32 dw = w * BS_PIX / side, dh = h * BS_PIX / side;
    u32 ox = (BS_PIX - dw) / 2U, oy = (BS_PIX - dh) / 2U;
    u32 cell[4][4];
    for (u32 j = 0U; j < 4U; j++)
        for (u32 i = 0U; i < 4U; i++) {
            u32 r = 0U, g = 0U, b = 0U;
            for (u32 y = 0U; y < 6U; y++)
                for (u32 x = 0U; x < 6U; x++) {
                    u32 p = bs_large[(j * 6U + y) * h / 24U * w + (i * 6U + x) * w / 24U];
                    r += p >> 16 & 255U, g += p >> 8 & 255U, b += p & 255U;
                }
            cell[j][i] = ink_mix((r / 36U) << 16 | (g / 36U) << 8 | b / 36U, 0x07080cU, 44U);
        }
    for (u32 y = 0U; y < BS_PIX; y++)
        for (u32 x = 0U; x < BS_PIX; x++) {
            u32 *to = out + y * BS_PIX + x;
            if (x - ox < dw && y - oy < dh) {
                *to = bs_large[(y - oy) * h / dh * w + (x - ox) * w / dw];
                continue;
            }
            u32 fx = x * 3U * 256U / BS_PIX, fy = y * 3U * 256U / BS_PIX;
            u32 i = fx >> 8, j = fy >> 8;
            u32 tone = ink_mix(ink_mix(cell[j][i], cell[j][i + 1U], fx & 255U),
                               ink_mix(cell[j + 1U][i], cell[j + 1U][i + 1U], fx & 255U), fy & 255U);
            /* a soft shade beside the cover */
            u32 away = x < ox ? ox - x : x >= ox + dw ? x - (ox + dw) + 1U
                       : y < oy ? oy - y : y - (oy + dh) + 1U;
            if (away < 8U) tone = ink_mix(tone, 0x000000U, (8U - away) * 10U);
            *to = tone;
        }
}
#endif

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
#ifdef THUMBS_WHOLE /* the whole cover, on a soft ground of its own colours */
    bs_whole(bs_slot[old].pixel, w, h);
#else
    u32 side = w < h ? w : h; /* cut square, nearer the top: titles sit there */
    for (u32 y = 0U; y < BS_PIX; y++)
        for (u32 x = 0U; x < BS_PIX; x++)
            bs_slot[old].pixel[y * BS_PIX + x] =
                bs_large[((h - side) / 4U + y * side / BS_PIX) * w + (w - side) / 2U +
                         x * side / BS_PIX];
#endif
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
