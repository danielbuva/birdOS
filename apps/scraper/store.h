/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Writing what bird-art.h reads. Pictures are only added, and synced before a
 * table names them. The table has two places that take turns, so a power cut
 * leaves the older one whole. Nothing is ever renamed: exFAT can't do that
 * safely. */
#ifndef BIRD_STORE_H
#define BIRD_STORE_H
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird-art.h"

struct store {
    char folder[400], system[40];
    int pix, slot;              /* slot: the place the next table goes to */
    art_u64 serial, end;
    struct art_entry *entry;
    unsigned count, room, old;  /* old: loaded ones, sorted by game */
    struct { art_u64 picture; unsigned entry; } *by_picture;
    unsigned pictures;
    bool dirty;
    pthread_mutex_t lock;
};

static int store_order(const void *a, const void *b)
{
    art_u64 x = ((const struct art_entry *)a)->game, y = ((const struct art_entry *)b)->game;
    return x < y ? -1 : x > y;
}

static int store_picture_order(const void *a, const void *b)
{
    art_u64 x = *(const art_u64 *)a, y = *(const art_u64 *)b;
    return x < y ? -1 : x > y;
}

/* NULL with errno when the file can't be read, NULL and 0 when nothing of use is in it. */
static void *store_read(const char *name, size_t *size)
{
    struct stat s;
    void *data = NULL;
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK), error = 0;
    *size = 0;
    if (fd < 0)
        return NULL;
    if (fstat(fd, &s))
        error = errno;
    else if (!S_ISREG(s.st_mode) || s.st_size < 0 || s.st_size >= 64 << 20)
        error = EINVAL;
    else if (s.st_size && !(data = malloc((size_t)s.st_size + 1)))
        error = ENOMEM;
    else if (data) {
        while (*size < (size_t)s.st_size) {
            ssize_t n = read(fd, (char *)data + *size, (size_t)s.st_size - *size);
            if (n < 0 && errno == EINTR)
                continue;
            if (n <= 0) {
                error = n ? errno : EIO;
                break;
            }
            *size += (size_t)n;
        }
        ((char *)data)[*size] = 0;
    }
    close(fd);
    if (error) {
        *size = 0;
        free(data);
        data = NULL;
    }
    errno = error;
    return data;
}

/* Where the last thing ends that this table names. */
static art_u64 store_named_end(const void *table)
{
    const struct art_head *head = table;
    const struct art_entry *entry = (const struct art_entry *)(head + 1);
    art_u64 end = 0;
    for (unsigned i = 0; i < head->count; i++) {
        const struct art_entry *e = &entry[i];
        art_u64 picture = e->width ? art_offset(e, 1) + art_bytes(art_small(e->width), art_small(e->height)) : 0;
        art_u64 about = e->about ? (e->about + 1ULL) * ART_UNIT : 0;
        end = picture > end ? picture : end;
        end = about > end ? about : end;
    }
    return end;
}

/* Load an entry in game order. If room is needed for new games, the
 * surviving entries go through here again so picture links stay valid. */
static void store_load_entry(struct store *s, struct art_entry e)
{
    if (e.width) {
        s->by_picture[s->pictures].picture = e.picture;
        s->by_picture[s->pictures++].entry = s->count;
    }
    s->entry[s->count++] = e;
}

static void store_loaded(struct store *s)
{
    s->old = s->count;
    qsort(s->by_picture, s->pictures, sizeof(*s->by_picture), store_picture_order);
}

static bool store_open(struct store *s, const char *folder, const char *system)
{
    char name[480];
    struct stat st;
    void *best = NULL;
    memset(s, 0, sizeof(*s));
    s->pix = -1;
    pthread_mutex_init(&s->lock, NULL);
    snprintf(s->folder, sizeof(s->folder), "%s", folder);
    snprintf(s->system, sizeof(s->system), "%s", system);
    snprintf(name, sizeof(name), "%s/%s.pix", folder, system);
    s->pix = open(name, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (s->pix < 0 || fstat(s->pix, &st))
        return false;
    art_u64 named = 0;
    for (int i = 0; i < 2; i++) {
        size_t size;
        snprintf(name, sizeof(name), "%s/%s.%c", folder, system, 'a' + i);
        void *table = store_read(name, &size);
        /* It may be the newest one: the next table must not go over it, nor
         * the next picture over what it names. */
        if (!table && errno && errno != ENOENT) {
            free(best);
            return false;
        }
        art_u64 serial = table ? art_check(table, size) : 0;
        if (serial && store_named_end(table) > named)
            named = store_named_end(table);
        if (serial > s->serial) {
            free(best);
            best = table, s->serial = serial, s->slot = !i;
        } else
            free(table);
    }
    /* What lies behind that was added by a run that was ended before it could
     * name it, and is written over. Never cut off: whoever reads an older
     * table finds all it names. */
    if (named > (art_u64)st.st_size)
        named = (art_u64)st.st_size;
    s->end = (named + ART_UNIT - 1) / ART_UNIT;
    s->end += !s->end;                  /* nothing is at 0, which means "none" */
    unsigned count = best ? ((struct art_head *)best)->count : 0;
    s->room = count + 256;
    if (s->room > ART_MAX_ENTRIES)
        s->room = ART_MAX_ENTRIES;
    s->entry = malloc(s->room * sizeof(*s->entry));
    s->by_picture = malloc((count + 1) * sizeof(*s->by_picture));
    if (!s->entry || !s->by_picture) {
        free(best);
        return false;
    }
    for (unsigned i = 0; i < count; i++) {
        struct art_entry e = ((struct art_entry *)((struct art_head *)best + 1))[i];
        art_u64 last = art_offset(&e, 1) + art_bytes(art_small(e.width), art_small(e.height));
        if (e.about && (e.about + 1ULL) * ART_UNIT > (art_u64)st.st_size)
            e.about = 0;
        if (e.width > ART_WIDTH || e.height > ART_HEIGHT || (e.width && last > (art_u64)st.st_size))
            continue;           /* its pixels are gone: fetch it again */
        store_load_entry(s, e);
    }
    store_loaded(s);
    free(best);
    return true;
}

static struct art_entry *store_find(struct store *s, art_u64 game)
{
    struct art_entry key = { .game = game };
    return bsearch(&key, s->entry, s->old, sizeof(key), store_order);
}

static const struct art_entry *store_find_picture(struct store *s, art_u64 picture)
{
    void *found = bsearch(&picture, s->by_picture, s->pictures, sizeof(*s->by_picture), store_picture_order);
    return found ? &s->entry[((__typeof__(s->by_picture))found)->entry] : NULL;
}

/* With the lock held. *place is where the game's entry is, or -1 for a game
 * not set in this run. Its details stay unless e brings some. */
static bool store_set(struct store *s, const struct art_entry *e, int *place)
{
    struct art_entry *old = *place >= 0 ? &s->entry[*place] : store_find(s, e->game);
    struct art_entry new = *e;
    if (!old) {
        if (s->count >= ART_MAX_ENTRIES)
            return false;               /* both readers reject a larger table */
        if (s->count == s->room) {
            struct art_entry *more = realloc(s->entry, (s->room + 1024) * sizeof(*more));
            if (!more)
                return false;
            s->entry = more, s->room += 1024;
        }
        old = &s->entry[s->count++];
        memset(old, 0, sizeof(*old));
    }
    if (!new.about) {
        new.about = old->about;
        memcpy(new.about_sum, old->about_sum, sizeof(new.about_sum));
    }
    *old = new;
    *place = (int)(old - s->entry);
    return s->dirty = true;
}

/* A copy of what is known about a game, or about any game with this picture. */
static bool store_get(struct store *s, art_u64 game, struct art_entry *to)
{
    pthread_mutex_lock(&s->lock);
    const struct art_entry *e = store_find(s, game);
    if (e)
        *to = *e;
    pthread_mutex_unlock(&s->lock);
    return e != NULL;
}

static bool store_get_picture(struct store *s, art_u64 picture, struct art_entry *to)
{
    pthread_mutex_lock(&s->lock);
    const struct art_entry *e = store_find_picture(s, picture);
    bool good = e && e->picture == picture && e->width;
    if (good)
        *to = *e;
    pthread_mutex_unlock(&s->lock);
    return good;
}

/* Puts a picture behind the others. 0 and errno when the card doesn't take it. */
static bool store_add(struct store *s, const void *blocks, size_t size, struct art_entry *e)
{
    size_t done = 0;
    pthread_mutex_lock(&s->lock);
    art_u64 at = s->end;
    s->end += (size + ART_UNIT - 1) / ART_UNIT;
    pthread_mutex_unlock(&s->lock);
    e->at = (art_u32)at;
    while (done < size) {
        ssize_t n = pwrite(s->pix, (const char *)blocks + done, size - done, (off_t)(at * ART_UNIT + done));
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            if (!n)
                errno = ENOSPC;
            return false;
        }
        done += (size_t)n;
    }
    return true;
}

/* Makes everything added so far count, also after a power cut. */
static bool store_keep(struct store *s)
{
    char name[480];
    struct art_head *head;
    size_t size;
    bool good;
    pthread_mutex_lock(&s->lock);
    if (!s->dirty) {
        pthread_mutex_unlock(&s->lock);
        return true;
    }
    size = sizeof(*head) + s->count * sizeof(struct art_entry);
    head = calloc(1, size);
    if (head) {
        memcpy(head + 1, s->entry, s->count * sizeof(struct art_entry));
        head->magic = ART_MAGIC, head->serial = s->serial + 1, head->count = s->count;
    }
    s->dirty = !head;
    pthread_mutex_unlock(&s->lock);
    if (!head)
        return false;
    qsort(head + 1, head->count, sizeof(struct art_entry), store_order);
    head->sum = art_sum(head);
    snprintf(name, sizeof(name), "%s/%s.%c", s->folder, s->system, 'a' + s->slot);
    good = !fsync(s->pix);
    int fd = good ? open(name, O_WRONLY | O_CREAT | O_CLOEXEC, 0644) : -1;
    good = fd >= 0 && pwrite(fd, head, size, 0) == (ssize_t)size && !fsync(fd);
    if (fd >= 0 && close(fd))
        good = false;
    free(head);
    if (good)
        s->serial++, s->slot = !s->slot;
    else {
        pthread_mutex_lock(&s->lock);
        s->dirty = true;
        pthread_mutex_unlock(&s->lock);
    }
    return good;
}

static void store_close(struct store *s)
{
    if (s->pix >= 0)
        close(s->pix);
    free(s->entry), free(s->by_picture);
    s->entry = NULL, s->by_picture = NULL, s->pix = -1;
}
#endif
