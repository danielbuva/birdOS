/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Covers for a look's Home tiles that hold a game (docs/MENU.md, Home style).
 * A look sets COVER_PIX, the side of the square it draws, and COVER_SLOTS, more
 * than it can show at once, then asks cover_of() while it draws. A press never
 * waits: what isn't kept yet is drawn as before, and read one at a time when no
 * button waits (cover_due, cover_read), after which the look draws again.
 */
#ifndef BIRD_COVERS_H
#define BIRD_COVERS_H

struct cover {
    u64 key; /* of the game's path: it survives a new list of games */
    u32 stamp;
    u8 there;
    u32 pixel[COVER_PIX * COVER_PIX];
};
static struct cover cover_slot[COVER_SLOTS];
static u32 cover_art[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
static u32 cover_want = ITEM_NONE, cover_stamp;

static u64 cover_key(u32 item) {
    return art_hash(catalog_entry_path(item)) | 1U;
}

/* The square picture of a game, or 0: not read yet (it is asked for), or none. */
static const u32 *cover_of(u32 item) {
    if (item >= ITEM_MEDIA || !pictures_installed || pictures_mode >= PICTURES_OFF) return 0;
    u64 key = cover_key(item);
    for (u32 i = 0U; i < COVER_SLOTS; i++) {
        if (cover_slot[i].key != key) continue;
        cover_slot[i].stamp = ++cover_stamp;
        return cover_slot[i].there ? cover_slot[i].pixel : 0;
    }
    if (cover_want == ITEM_NONE) cover_want = item;
    return 0;
}

static int cover_due(void) {
    return cover_want != ITEM_NONE && !saver && !menu_dim_level;
}

/* One cover. 1: there is one more to show, so draw again. A game without one
 * still needs that, so the next in line gets asked for. */
static void cover_read(void) {
    u32 item = cover_want, old = 0U, w = 0U, h = 0U;
    cover_want = ITEM_NONE;
    for (u32 i = 1U; i < COVER_SLOTS; i++)
        if (cover_slot[i].stamp < cover_slot[old].stamp) old = i;
    struct cover *to = &cover_slot[old];
    to->key = cover_key(item);
    to->stamp = ++cover_stamp;
    to->there = 0U;
    int got = look_read_picture(item, 0, picture_blocks, &w, &h);
    /* The selected game's picture was in that room: it is read again. */
    picture_item = ITEM_NONE;
    picture_width = picture_height = 0U;
    picture_has_about = 0;
    if (!got || w < 4U || h < 4U) return;
    art_draw(cover_art, w, picture_blocks, w, h);
    u32 side = w < h ? w : h;
    for (u32 y = 0U; y < COVER_PIX; y++)
        for (u32 x = 0U; x < COVER_PIX; x++)
            to->pixel[y * COVER_PIX + x] =
                cover_art[((h - side) / 2U + y * side / COVER_PIX) * w + (w - side) / 2U +
                          x * side / COVER_PIX];
#ifdef COVER_CORNER /* round corners painted in, over a flat back */
    for (int y = 0; y < COVER_CORNER; y++)
        for (int x = 0; x < COVER_CORNER; x++) {
            int dx = COVER_CORNER - x, dy = COVER_CORNER - y;
            if (dx * dx + dy * dy <= COVER_CORNER * COVER_CORNER + COVER_CORNER) continue;
            u32 r = COVER_PIX - 1U - (u32)x, b = COVER_PIX - 1U - (u32)y;
            to->pixel[y * COVER_PIX + x] = to->pixel[y * COVER_PIX + r] = COVER_BACK;
            to->pixel[b * COVER_PIX + x] = to->pixel[b * COVER_PIX + r] = COVER_BACK;
        }
#endif
    to->there = 1U;
}

/* A cover with round corners at x, y of a picture stride wide, within left,
 * top, right and end. radius COVER_PIX / 2: a disc. */
static __attribute__((unused)) void cover_put(u32 *to, int stride, int left, int top, int right,
                                              int end, int x, int y, int radius, const u32 *pixel) {
    for (int row = 0; row < (int)COVER_PIX; row++) {
        int d = row < radius ? radius - row
                : (int)COVER_PIX - 1 - row < radius ? row - ((int)COVER_PIX - 1 - radius) : 0;
        int in = 0;
        while (d && (radius - in) * (radius - in) + d * d > radius * radius + radius) in++;
        if (y + row < top || y + row >= end) continue;
        for (int column = in; column < (int)COVER_PIX - in; column++)
            if (x + column >= left && x + column < right)
                to[(y + row) * stride + x + column] = pixel[row * (int)COVER_PIX + column];
    }
}
#endif
