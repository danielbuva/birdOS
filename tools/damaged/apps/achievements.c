/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What the achievements app and the emulators keep: unlocks that wait, those of
 * each game and the list of games, damaged or on a card that fails
 * (docs/ACHIEVEMENTS.md). No unlock whose line is whole may be lost. */
#include "card.h"
#include "site.h"
#define GAP_MS 0
#define main achievements_main
#include "../../../apps/achievements/achievements.c"
#undef main
#define BIRD_CHEEVOS_BODY
#include "../../../apps/achievements/emulator/bird-cheevos.h"

int screen(const char *home) { return 0; }
uint32_t game_console(const char *roms, const char *path) { return 9; }
bool game_hash(char hash[33], uint32_t console, const char *path) { return strcpy(hash, "0123456789abcdef0123456789abcdef"); }

#define HOME "/storage/.config/bird-apps/achievements"

static size_t queue_line(char *out, int id, int game)
{
    struct bc_unlock u = { (unsigned)id, (unsigned)game, "0123456789abcdef0123456789abcdef" };
    bc_line(out, 1100, "U\t%u\t%u\t%s\t%lld\t%s\t%lld\t%s\t%s", u.id, u.game, u.hash, 1798000000LL + id, "a-boot", 100LL, "Me", "Agent/1");
    return strlen(out);
}

static int syncing(void *data)
{
    bc_home = HOME;
    make_home();
    return sync_all(false);
}

/* What a game asks for as it starts. */
static int starting(void *data)
{
    struct bc_text out = {0};
    bc_home = HOME;
    bc_unlocked(&out, 1);
    return 0;
}

/* What was handed in just before is noted behind it. */
static bool begins(const char *path, const void *bytes, size_t n)
{
    size_t size = 0;
    char *now = card_get(path, &size);
    bool same = now && size >= n && !memcmp(now, bytes, n);
    free(now);
    return same;
}

static bool line_in(const void *bytes, size_t n, const char *line)
{
    for (const uint8_t *at = bytes; bytes && (at = memmem(at, n - (size_t)(at - (uint8_t *)bytes), line, strlen(line))); at++)
        if (at == bytes || at[-1] == '\n')
            return true;
    return false;
}

/* Unlock ID of a game: with the site's, waiting in the queue, or in a copy. */
static bool somewhere(int id, int game)
{
    static const char *const queues[] = { HOME "/queue", HOME "/queue.damaged" };
    char name[100], line[1100];
    size_t n;
    snprintf(name, sizeof(name), HOME "/done/%d", game);
    char *text = card_get(name, &n);
    snprintf(line, sizeof(line), "%d\t%lld\n", id, 1798000000LL + id);
    bool found = line_in(text, n, line);
    free(text);
    queue_line(line, id, game);
    for (int i = 0; i < 2 && !found; i++) {
        text = card_get(queues[i], &n);
        found = line_in(text, n, line);
        free(text);
    }
    return found;
}

static void one_case(void)
{
    enum { QUEUE_DAMAGED, DONE_DAMAGED, GAMES_DAMAGED, CARD_FAILS, HUGE, KINDS } kind = kind_of(KINDS);
    static char text[200000];
    char name[100], line[1100];
    size_t n = 0, size;
    int waits = 1 + (int)chance(30), games = 3;
    enum damage how = chance(DAMAGES);
    uint8_t *bytes;
    card_put_text(HOME "/account", "Me\ttoken\n");
    card_put_text("/storage/bird-data/Bird/state/recent.txt", "/storage/roms/GB/a.gb\n");
    card_put_text("/storage/roms/GB/a.gb", "game");
    /* Unlocks 1 and on wait, those from 100 and on are done. */
    for (int i = 0; i < waits; i++)
        n += queue_line(text + n, i + 1, 1 + i % games);
    bytes = damaged(text, n, kind == QUEUE_DAMAGED ? how : INTACT, &size);
    card_put(HOME "/queue", bytes, size);
    site->count = 0;
    for (int game = 1; game <= games; game++) {
        size_t small, m = 0;
        char done_text[2000];
        for (int i = 0; i < 20; i++)
            m += (size_t)sprintf(done_text + m, "%d\t%lld\n", 100 * game + i, 1798000000LL + 100 * game + i);
        uint8_t *other = damaged(done_text, m, kind == DONE_DAMAGED ? how : INTACT, &small);
        snprintf(name, sizeof(name), HOME "/done/%d", game);
        if (kind == HUGE) {
            free(other);
            other = malloc(small = 4u << 20);
            m = 0;
            for (unsigned id = 1; m + 12 < small; id++)
                m += (size_t)sprintf((char *)other + m, "%u\n", id * 7);
            small = m;
        }
        card_put(name, other, small);
        free(other);
    }
    for (int i = 0; i < 20; i++)
        for (int game = 1; game <= games; game++)
            site->id[site->count++] = (uint32_t)(100 * game + i);
    size_t listed = 0;
    for (int i = 0; i < 40; i++)
        listed += (size_t)sprintf(text + listed, "/storage/roms/GB/%d.gb\t4\t17\t0123456789abcdef0123456789abcdef\t%d\t5\t1797990000\n", i, i + 1);
    size_t list_size;
    uint8_t *list = damaged(text, listed, kind == GAMES_DAMAGED ? how : INTACT, &list_size);
    card_put(HOME "/games", list, list_size);
    doing("%s: %s, %d wait", kind == QUEUE_DAMAGED ? "queue" : kind == DONE_DAMAGED ? "unlocked" : "games", damage_names[how], waits);

    if (kind == HUGE) {
        doing("a file of unlocks with half a million lines");
        in_child(starting, NULL);
        goto out;
    }
    if (kind == CARD_FAILS) {
        static const char *const only[] = { NULL, "/queue", "/done/1", "/done/2", "/games" };
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.only = card.fault < WRITE_FAILS ? only[chance(5)] : NULL;
        card.at = 1 + (int)chance(card.only ? 3 : 60);
        card.on = card.fault != POWER_CUT && (chance(2) || card.only);
        doing("fault %d at call %d%s %s, %d wait", card.fault, card.at, card.on ? " and on" : "", card.only ? card.only : "", waits);
    }
    bool one_game = card.only && strstr(card.only, "/done/") && card.fault == READ_FAILS;
    in_child(syncing, NULL);
    card.fault = NO_FAULT;
    /* One game's file that can't be read keeps no other game waiting. */
    if (one_game && card.at == 1)
        for (int i = 0; i < waits; i++) {
            int game = 1 + i % games;
            snprintf(name, sizeof(name), HOME "/done/%d", game);
            snprintf(line, sizeof(line), "%d\t", i + 1);
            size_t m = 0;
            char *now = card_get(name, &m);
            if (name[strlen(name) - 1] != card.only[6] && !line_in(now, m, line))
                bad("unlock %d of game %d was not handed in", i + 1, game);
            free(now);
        }
    for (int look = 0; look < 2; look++) {
        for (int i = 0; i < waits; i++) {
            queue_line(line, i + 1, 1 + i % games);
            if (line_in(bytes, size, line) && how != TWICE && !somewhere(i + 1, 1 + i % games))
                bad("unlock %d is gone", i + 1);
        }
        if (kind == QUEUE_DAMAGED && memchr(bytes, 0, size) && !card_is(HOME "/queue", bytes, size) &&
            !begins(HOME "/queue.damaged", bytes, size))
            bad("no copy of the damaged queue");
        for (int game = 1; kind != DONE_DAMAGED && game <= games; game++)
            for (int i = 0; i < 20; i++)
                if (!somewhere(100 * game + i, game))
                    bad("the date of unlock %d is gone", 100 * game + i);
        size_t now_size = 0;
        char *games_now = card_get(HOME "/games", &now_size);
        for (int i = 0; i < 40; i++) {
            snprintf(line, sizeof(line), "/storage/roms/GB/%d.gb\t4\t17\t0123456789abcdef0123456789abcdef\t%d\t5\t1797990000\n", i, i + 1);
            char path[60];
            snprintf(path, sizeof(path), "/storage/roms/GB/%d.gb\t", i);
            const char *one = memmem(list, list_size, path, strlen(path));
            /* Damage can make one game's address into another's. */
            if (one && !memmem(one + 1, list_size - (size_t)(one + 1 - (char *)list), path, strlen(path)) &&
                line_in(list, list_size, line) && !line_in(games_now, now_size, line))
                bad("game %d is no longer listed", i);
        }
        free(games_now);
        int status = look ? 0 : in_child(syncing, NULL);
        if (status > 0)
            bad("exit %d when everything works again", status);
    }
out:
    free(list);
    free(bytes);
}

int main(int argc, char **argv)
{
    site = mmap(NULL, sizeof(*site), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return run_cases(argc, argv);
}
