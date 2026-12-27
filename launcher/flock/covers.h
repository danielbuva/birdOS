/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Game covers for the looks that show several, or one at their own size. Each
 * is read when no press waits, fitted into CV_W by CV_H and kept, so a moving
 * frame only copies. Define CV_W, CV_H and CV_SLOTS, include after kit.h, with
 * LK_IDLE defined and LOOK_PICTURES 2. */
#ifndef BIRD_FLOCK_COVERS_H
#define BIRD_FLOCK_COVERS_H

struct cv_cover {
    u32 item, stamp; /* item + 1; 0: free */
    int w, h;        /* 0: it has no picture */
    u32 pixel[CV_W * CV_H];
};
static struct cv_cover cv_slot[CV_SLOTS];
static u32 cv_stamp, cv_want = ITEM_NONE; /* the first cover a frame lacked */

static int cv_find(u32 item) {
    for (u32 i = 0U; i < CV_SLOTS; i++)
        if (cv_slot[i].item == item + 1U) return (int)i;
    return -1;
}

/* A game's cover, or 0 while it has not been read. Asked for this frame, it is
 * read next; ask for the chosen one first. */
static const struct cv_cover *cv_get(u32 item) {
    if (item >= ITEM_MEDIA || !pictures_installed) return 0;
    int at = cv_find(item);
    if (at < 0) {
        if (cv_want == ITEM_NONE) cv_want = item;
        return 0;
    }
    cv_slot[at].stamp = ++cv_stamp;
    return &cv_slot[at];
}

static __attribute__((unused)) void cv_put(const struct cv_cover *c, int left, int top) {
    for (int y = 0; y < c->h; y++) {
        if (top + y < ink_top || top + y >= ink_end) continue;
        const u32 *from = c->pixel + y * CV_W;
        for (int x = 0; x < c->w; x++)
            if (left + x >= 0 && left + x < ink_w) ink_to[(top + y) * ink_w + left + x] = from[x];
    }
}

/* Where to break a name too wide for one line: at the last space whose first
 * part fits. 0: it needs no break, or has none. */
static __attribute__((unused)) u32 cv_break(const struct ink_font *font, char *name, int limit) {
    u32 cut = 0U;
    if (ink_width(font, name) <= limit) return 0U;
    for (u32 i = 1U; name[i]; i++) {
        if (name[i] != ' ') continue;
        name[i] = 0;
        if (ink_width(font, name) <= limit) cut = i;
        name[i] = ' ';
    }
    return cut;
}

static int lk_idle_wanted(void) {
    if (look_about_due()) return 1; /* the chosen game's details */
    return cv_want != ITEM_NONE && pictures_installed && !saver && !menu_dim_level;
}

static void lk_idle(void) {
    u32 item = cv_want, old = 0U, w = 0U, h = 0U;
    if (item == ITEM_NONE || !pictures_installed) {
        look_read_about();
        return;
    }
    cv_want = ITEM_NONE;
    for (u32 i = 1U; i < CV_SLOTS; i++)
        if (cv_slot[i].stamp < cv_slot[old].stamp) old = i;
    struct cv_cover *to = &cv_slot[old];
    to->item = item + 1U;
    to->stamp = ++cv_stamp;
    to->w = to->h = 0;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U || w > 288U ||
        h > 272U)
        return;
    art_draw(fk_scratch.art, w, picture_blocks, w, h);
    int wide = CV_W, high = (int)(h * CV_W / w);
    if (high > CV_H) high = CV_H, wide = (int)(w * CV_H / h);
    if (wide < 16 || high < 16) return;
    u32 sx = (w << 16) / (u32)wide, sy = (h << 16) / (u32)high;
    for (int y = 0; y < high; y++) {
        u32 v = (u32)y * sy, up = v >> 16, down = up + 1U < h ? up + 1U : up;
        for (int x = 0; x < wide; x++) {
            u32 u = (u32)x * sx, at = u >> 16, next = at + 1U < w ? at + 1U : at;
            to->pixel[y * CV_W + x] = ink_mix(
                ink_mix(fk_scratch.art[up * w + at], fk_scratch.art[up * w + next], u >> 8 & 255U),
                ink_mix(fk_scratch.art[down * w + at], fk_scratch.art[down * w + next],
                        u >> 8 & 255U),
                v >> 8 & 255U);
        }
    }
    to->w = wide, to->h = high;
}

#endif
