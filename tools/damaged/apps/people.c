/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Settings > Profiles (tools/system/bird-players.c) with a damaged list of
 * names, a card that fails while it is read or written, and power cuts. */
#include "fingers.h"
#include <ftw.h>
#include <sys/mount.h>
/* Nothing is mounted here, and only the guest's own folders may ever go. */
#define mount(...) (errno = EPERM, -1)
#define umount2(...) (errno = EINVAL, -1)
static bool deleted_wrong;
static int folders_deleted(const char *path, int (*with)(const char *, const struct stat *, int, struct FTW *), int fds, int flags)
{
    deleted_wrong |= !strstr(path, "/guest");
    return nftw(card_path(path), with, fds, flags);
}
#define nftw folders_deleted
#define main players_main
#include "../../system/bird-players.c"
#undef main
#undef nftw

static const struct { const char *id, *line; } whole[] = {
    { "1", "1\tDANI\tplayer\n" }, { "2", "2\tSARA\tkid\n" }, { "3", "3\tJOS\xc3\x89\tplayer\n" },
    { "guest", "guest\tGUEST\tguest\n" }, { "5", "5\tGONE\tremoved\n" }, { "12", "12\tTIO\tplayer\n" } };
#define WHOLE (sizeof(whole) / sizeof(*whole))

/* A whole line of its own in these bytes? */
static bool says(const char *bytes, size_t size, const char *line)
{
    size_t n = strlen(line);
    for (const char *at = bytes; at && at < bytes + size && size - (size_t)(at - bytes) >= n; at = memchr(at, '\n', size - (size_t)(at - bytes)), at = at ? at + 1 : NULL)
        if (!memcmp(at, line, n))
            return true;
    return false;
}

/* Do two lines begin with this number? */
static bool again(const char *bytes, size_t size, const char *id)
{
    char start[24];
    size_t n = (size_t)sprintf(start, "%s\t", id);
    int lines = 0;
    for (const char *at = bytes; at && size - (size_t)(at - bytes) >= n; at = memchr(at, '\n', size - (size_t)(at - bytes)), at = at ? at + 1 : NULL)
        lines += !memcmp(at, start, n);
    return lines > 1;
}

static int adds(void *unused)
{
    load_names();
    struct person *p = person("77", "NEW", PLAYER);
    return p ? save_names() ? 0 : 3 : 4;
}

static int numbers(void *id)
{
    char fresh[PLAYER_ID + 1] = "";
    load_names();
    bool known = new_id(fresh);
    card_put(id, fresh, known ? strlen(fresh) : 0);
    return 0;
}

static int pressing(void *unused)
{
    presses_left = 150;
    int result = players_main(1, (char *[]){ "bird-players", NULL });
    return deleted_wrong ? 5 : result;
}

static int entering(void *unused)
{
    return players_main(2, (char *[]){ "bird-players", "enter", NULL });
}

static size_t good(char *text)
{
    *text = 0;
    for (size_t i = 0; i < WHOLE; i++) {
        strcat(text, whole[i].line);
        char folder[100];
        snprintf(folder, sizeof(folder), PLAYERS "%s/Saves", whole[i].id);
        if (strcmp(whole[i].id, FIRST))
            card_put_folder(folder);
    }
    return strlen(text);
}

/* Someone is added to a damaged list. */
static void names_case(void)
{
    char text[400];
    enum damage how = chance(DAMAGES);
    size_t size, now_size = 0, kept_size = 0;
    uint8_t *bytes = damaged(text, good(text), how, &size);
    bool earlier = !chance(4);
    card_put(NAMES, bytes, size);
    if (earlier)
        card_put_text(NAMES ".damaged", "an earlier one\n");
    if (!chance(3)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(14);
    } else if (earlier && chance(2))
        card.fault = OPEN_FAILS, card.at = 1, card.only = ".damaged";
    doing("names: %s, fault %d at call %d", damage_names[how], card.fault, card.at);
    int result = in_child(adds, NULL);
    char *now = card_get(NAMES, &now_size), *kept = card_get(NAMES ".damaged", &kept_size);
    bool same = now && now_size == size && !memcmp(now, bytes, size);
    if (!same) {
        /* Written again: every whole line is in it, and the bytes of before are beside it when some were none. */
        bool lost = false;
        for (size_t i = 0; i < WHOLE; i++)
            /* A changed digit can make two whole lines of one number: the last counts. */
            if (says((char *)bytes, size, whole[i].line) && !again((char *)bytes, size, whole[i].id) && !(now && says(now, now_size, whole[i].line)))
                bad("the line of %s is gone", whole[i].id);
        for (const char *at = (char *)bytes; at < (char *)bytes + size;) {
            const char *end = memchr(at, '\n', size - (size_t)(at - (char *)bytes));
            size_t n = end ? (size_t)(end - at) + 1 : size - (size_t)(at - (char *)bytes);
            char line[200];
            if (n >= sizeof(line) || memchr(at, 0, n))
                lost = true;
            else {
                memcpy(line, at, n), line[n] = 0;
                lost |= !end || !now || !says(now, now_size, line);
            }
            at += n;
        }
        if (lost && !earlier && !(kept && kept_size == size && !memcmp(kept, bytes, size)))
            bad("the damaged list is gone");
    }
    if (earlier && !(kept && kept_size == 15 && !memcmp(kept, "an earlier one\n", 15)))
        bad("an earlier damaged list was replaced");
    if (result == 0 && !(now && says(now, now_size, "77\tNEW\tplayer\n")))
        bad("said saved and is not");
    if (result == 3 && !card.fault)
        bad("refused without a reason");
    free(now), free(kept), free(bytes);
}

/* A new player's number is nobody's folder, whatever the card says. */
static void number_case(void)
{
    static const char *const odd[] = { "7", "0031", "2147483647", "4294967297", "999999999", "9999999999999999",
                                       "99999999999999999999", "18446744073709551616" };
    char text[400], path[200], *fresh;
    good(text);
    size_t size;
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(text, strlen(text), chance(2) ? how : INTACT, &size);
    card_put(NAMES, bytes, size);
    for (int i = 0; i < 2; i++)
        if (chance(2)) {
            snprintf(path, sizeof(path), "%s%s/Saves", chance(4) ? PLAYERS : PRIVATE, odd[chance(8)]);
            card_put_folder(path);
        }
    if (chance(2)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(30);
    }
    doing("numbers: fault %d at call %d", card.fault, card.at);
    if (in_child(numbers, "/tmp/fresh"))
        bad("no number");
    card.fault = NO_FAULT;
    fresh = card_get("/tmp/fresh", NULL);
    if (fresh && *fresh) {
        static const char *const roots[] = { PLAYERS, PRIVATE };
        for (int i = 0; i < 2; i++) {
            snprintf(path, sizeof(path), "%s%s", roots[i], fresh);
            if (!__real_access(card_path(path), F_OK))
                bad("number %s has a folder already", fresh);
        }
        if (!player_id_valid(fresh) || *fresh == '0' || !strcmp(fresh, "1"))
            bad("%s is no number", fresh);
    } else if (!card.hit && !fresh)
        bad("nothing was said");
    free(fresh), free(bytes);
}

/* The screen itself, and the start. */
static void screen_case(void)
{
    char text[400], choice[24];
    enum damage how = chance(DAMAGES);
    size_t size;
    uint8_t *bytes = damaged(text, good(text), how, &size);
    card_put(NAMES, bytes, size);
    free(bytes);
    snprintf(choice, sizeof(choice), "%s\n", whole[chance(WHOLE)].id);
    bytes = damaged(choice, strlen(choice), chance(DAMAGES), &size);
    if (chance(2))
        card_put(CHOICE, bytes, size);
    card_put_folder("/run/bird");
    if (chance(2)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(60);
        card.on = chance(2);
    }
    doing("screen: %s, fault %d at call %d", damage_names[how], card.fault, card.at);
    if (in_child(chance(3) ? pressing : entering, NULL) == 5)
        bad("something else than the guest's was deleted");
    free(bytes);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { names_case, number_case, screen_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
