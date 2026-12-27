// SPDX-License-Identifier: GPL-2.0-or-later
/* From the in-game menu to an emulator that bird-kiosk shows (docs/GAME_MENU.md): one
 * page of memory both have open. bird-kiosk writes what was picked, the emulator looks
 * at one number for each picture. No page (it could not be made): the emulator's
 * own menu opens. C and C++. */
#ifndef BIRD_PICK_H
#define BIRD_PICK_H
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#ifndef BIRD_PICK_PAGE
#define BIRD_PICK_PAGE "/run/bird/menu-pick"
#endif

struct bird_pick {
    unsigned count;     /* one more for each pick */
    char id[28];        /* "settings", "reset", "save 0", "load 0", "fast" */
    unsigned ready;     /* the emulator has filled in the next two */
    int slot;           /* the place for states it is at */
    char states[1024];  /* its state files, "/path/name_%d.ppst" */
    int fast;           /* below. 0: this emulator can't be sped up from the menu */
};
enum { BIRD_FAST_OFF = 1, BIRD_FAST_ON, BIRD_FAST_UNSAID };     /* unsaid: only the emulator knows */

/* Whoever comes first makes it. bird-run removes the last game's. */
static inline struct bird_pick *bird_pick_open(void)
{
    void *page = MAP_FAILED;
    int fd;
    fd = open(BIRD_PICK_PAGE, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (fd >= 0 && !ftruncate(fd, 4096))
        page = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (fd >= 0)
        close(fd);
    return page == MAP_FAILED ? NULL : (struct bird_pick *)page;
}

static inline void bird_pick_send(struct bird_pick *p, const char *id)
{
    snprintf(p->id, sizeof(p->id), "%s", id);
    __atomic_fetch_add(&p->count, 1, __ATOMIC_RELEASE);
}

/* True once for each pick. */
static inline bool bird_pick_new(struct bird_pick *p, unsigned *seen, char id[28])
{
    unsigned count = p ? __atomic_load_n(&p->count, __ATOMIC_ACQUIRE) : *seen;
    if (count == *seen)
        return false;
    *seen = count;
    memcpy(id, p->id, 28);
    id[27] = 0;
    return true;
}
#endif
