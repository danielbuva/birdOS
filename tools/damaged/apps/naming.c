/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The screen that names and renames a collection (launcher/bird-collection-screen.h
 * in bird-input-tester.c): a damaged list, and a card that fails on the way. */
#include "card.h"

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"

#define LISTS "/storage/bird-data/Bird/state/collections/"

static long result_of(long value) { return value < 0 ? -errno : value; }

long bird_test_syscall6(long n, long a0, long a1, long a2, long a3, long a4, long a5)
{
    int fd = (int)a0;
    errno = 0;
    switch (n) {
    case 56: return result_of(__wrap_openat(fd, (const char *)a1, (int)a2, (int)a3));
    case 57: return result_of(__wrap_close(fd));
    case 63: return result_of(__wrap_read(fd, (void *)a1, (size_t)a2));
    case 64: return result_of(__wrap_write(fd, (void *)a1, (size_t)a2));
    case 82: return result_of(__wrap_fsync(fd));
    case 34: return result_of(__wrap_mkdirat(fd, (const char *)a1, (mode_t)a2));
    case 35: return result_of(__wrap_unlinkat(fd, (const char *)a1, 0));
    case 276:
        if (!__real_access(card_path((const char *)a3), F_OK)) return -EEXIST;
        /* fall through */
    case 38: return result_of(__wrap_renameat(fd, (const char *)a1, (int)a2, (const char *)a3));
    }
    return -ENOSYS;
}

static int renaming;
static int change(void *unused)
{
    if (renaming) (void)collection_rename("Role play", renaming == 1 ? "ROLE PLAY" : "Slow games");
    else return collection_add("Role play", "/storage/roms/GBA/New.gba");
    return 0;
}

static void one_case(void)
{
    static const char list[] = "/storage/roms/GBA/One.gba\n/storage/roms/SNES/Two.sfc\nsystem:SNES\n";
    static const char *const names[] = { "Role play.txt", "ROLE PLAY.txt", "ROLE PLAY~.txt", "Slow games.txt" };
    size_t size, now_size;
    enum damage how = chance(2) ? INTACT : chance(DAMAGES);
    uint8_t *was = damaged(list, sizeof(list) - 1, how, &size);
    int whole = 0;
    renaming = (int)chance(3);
    card_put(LISTS "Role play.txt", was, size);
    if (!card_now->number) {
        /* 40 MB stand for a length with no end: it is not copied. */
        doing("a game added: a length of 40 MB");
        renaming = 0;
        (void)!truncate(card_path(LISTS "Role play.txt"), 40 << 20);
        if (in_child(change, NULL)) bad("a list with a damaged length was written anew");
        free(was);
        return;
    }
    if (chance(4)) card.fault = (enum fault[]){ READ_FAILS, OPEN_FAILS, WRITE_FAILS, CARD_FULL, POWER_CUT, POWER_CUT }[chance(6)], card.at = 1 + (int)chance(6), card.on = chance(2);
    doing("%s: %s, fault %d at %d", renaming ? "renamed" : "a game added", damage_names[how], card.fault, card.at);
    long before = card_wrong;
    in_child(change, NULL);
    card.fault = NO_FAULT;
    for (int i = 0; i < 4 && card_wrong == before; i++) {
        char path[200];
        snprintf(path, sizeof(path), LISTS "%s", names[i]);
        char *now = card_get(path, &now_size);
        whole += now && now_size >= size && !memcmp(now, was, size);
        free(now);
    }
    if (!whole && card_wrong == before) bad("no collection that the menu shows holds the old list");
    free(was);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
