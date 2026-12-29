/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What a look remembers on the card, when that file is damaged or can't be
 * read: a look keeps one of these words beside each file and saves through
 * kept_store. A file that is there but could not be read is never written over.
 * One that was damaged is first set aside as NAME.damaged. */
#ifndef BIRD_KIT_KEPT_H
#define BIRD_KIT_KEPT_H

enum { KEPT_FINE, KEPT_DAMAGED, KEPT_UNREAD };

/* After read_small_file gave count. whole: all of it was understood. A missing
 * or an empty file is fine, there is nothing in it to lose. */
static __attribute__((unused)) u8 kept_after(long count, int whole) {
    if (count < 0) return count == -ENOENT ? KEPT_FINE : KEPT_UNREAD;
    return whole || !count ? KEPT_FINE : KEPT_DAMAGED;
}

/* 0: it is on the card. An older NAME.damaged stays, it was the first. */
static __attribute__((noinline, minsize, unused)) int kept_store(const char *temp, const char *path,
                                                                 const char *text, u32 length, u8 *kept) {
    char aside[128];
    int moved = 0;
    if (*kept == KEPT_UNREAD) return -1;
    if (*kept == KEPT_DAMAGED) {
        if (string_length(path) + sizeof(".damaged") > sizeof(aside)) return -1;
        (void)append_text(aside, append_text(aside, 0U, path), ".damaged");
        moved = keep_bad_setting(path, aside);
        if (moved < 0) return -1;
    }
    if (store_setting_bytes(temp, path, text, length)) {
        if (moved) (void)move_to_free_name(aside, path);
        return -1;
    }
    *kept = KEPT_FINE;
    return 0;
}

#endif
