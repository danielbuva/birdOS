/* Whose save is it? (docs/SECOND_CARD.md)
 *
 * A game keeps its saves by its name, and leaving out where the second card
 * had it means that a game moved to another card goes on. But another game
 * with that name can come with another card. So the first one played from a
 * second card is written down, and a different one gets places of its own,
 * with a copy of the saves for the case that it is a newer version. Nothing
 * is ever moved or replaced.
 *
 * A game played only from the first card was never written down. Once it is
 * gone, a second card's game of its name can't be told from the same game
 * moved there, so it goes on with those saves, and a copy of them is kept
 * under title@was. The start does not wait for the copy.
 *
 * A game on the first card pays one failed lookup, until a second card has
 * brought its name along. */
#define OWNERS DATA "/Saves/.games/"
#include <sys/vfs.h>
#include "bird-ds-saves.h"
#define SECOND_MARK "/.sd2/"
#define OWNER_LINKS BIRD_RUN "/second-games"
#ifndef SECOND_DISK
#define SECOND_DISK "/sys/class/block/mmcblk1"
#endif
#ifndef SECOND_SECONDS
#define SECOND_SECONDS 20   /* a slow card needs a few, and one that no longer answers never ends */
#endif
#ifndef SECOND_ATTACH
#define SECOND_ATTACH "/usr/bin/python3", "-B", "/flash/bird/bird-second-card.py", "attach"
#endif
#define PIECE 4096

/* SNES/.sd2/sfc/Shelf/Game.sfc is SNES/Shelf/Game.sfc wherever it lies. */
static bool plain_title(char *title)
{
    char *mark = strstr(title, SECOND_MARK), *rest;
    if (!mark || strchr(title, '/') != mark || !(rest = strchr(mark + sizeof(SECOND_MARK) - 1, '/')))
        return false;
    memmove(mark, rest, strlen(rest) + 1);
    return true;
}

/* A disc's list is the same text for many discs, so the first file it names
 * counts as well. */
static bool named_file(const char *path, const char *text, char *next, size_t size)
{
    const char *dot = strrchr(path, '.'), *leaf = strrchr(path, '/') + 1, *from = NULL;
    if (dot && !strcasecmp(dot, ".cue")) {
        if ((from = strchr(text, '"')))
            from++;
    } else if (dot && !strcasecmp(dot, ".m3u")) {
        for (from = text; *from == '#' || *from == '\r' || *from == '\n'; from++)
            if (*from == '#' && !(from = strchr(from, '\n')))
                break;
    }
    size_t n = from ? strcspn(from, "\"\r\n") : 0;
    return n && *from != '/' &&
           (size_t)snprintf(next, size, "%.*s%.*s", (int)(leaf - path), path, (int)n, from) < size;
}

/* Not there, and not merely unreadable: a card pulled or failing between two
 * files must not give a game another mark, and with it another place. */
static bool gone(const char *path)
{
    struct stat st;
    return lstat(path, &st) ? errno == ENOENT || errno == ENOTDIR : S_ISDIR(st.st_mode);
}

/* A name whose saves belong to nobody: each game that has it gets a place of its own
 * with a copy, and what lies under the name itself stays as it was. For DS games of one
 * name on the first card, whose saves were one file, and for a damaged note. */
#define NOBODY 1

/* A game's size and eight pieces of it, or 0 when it can't be read. *part: the list
 * can be read and a file it names is not there. That mark says nothing about other
 * games: the file may only be on its way to the card, or have been one yesterday. */
static uint64_t game_facts(const char *path, bool *part)
{
    char piece[PIECE + 1], text[PIECE + 1], next[4096], now[4096];
    uint64_t mark = 0xcbf29ce484222325;
    *part = false;
    snprintf(now, sizeof(now), "%s", path);
    for (int depth = 0; depth < 3; depth++) {
        struct stat st;
        int fd = open(now, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        bool ok = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode);
        uint64_t size = ok ? st.st_size : 0;
        mark = mix(mark, &size, sizeof(size));
        *text = 0;
        for (int i = 0; ok && i < 8; i++) {
            ssize_t n = pread(fd, piece, PIECE, (size > PIECE ? size - PIECE : 0) * i / 7);
            /* A short read would give the same game another mark. */
            if ((ok = n == (ssize_t)(size > PIECE ? PIECE : size))) {
                mark = mix(mark, piece, n);
                piece[n] = 0;
                if (!i)
                    memcpy(text, piece, n + 1);
            }
        }
        if (fd >= 0)
            close(fd);
        if (!ok)
            return (*part = depth && gone(now) && !access(path, R_OK)) ? mark : 0;
        if (!named_file(now, text, next, sizeof(next)))
            break;
        strcpy(now, next);
    }
    return mark > NOBODY ? mark : NOBODY + 1;
}

static uint64_t game_mark(const char *path)
{
    bool part;
    uint64_t mark = game_facts(path, &part);
    return part ? 0 : mark;
}

/* when: the time the note gets, or 0 for now. */
static bool note_at(const char *note, uint64_t mark, int64_t when)
{
    char dir[1200], text[24];
    snprintf(dir, sizeof(dir), "%s", note);
    *strrchr(dir, '/') = 0;
    struct timespec t = { when / 1000000000, when % 1000000000 };
    int n = snprintf(text, sizeof(text), "%016llx\n", (unsigned long long)mark);
    int fd = folders(dir) ? open(STAGED_NAME, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644) : -1;
    bool ok = fd >= 0 && write(fd, text, n) == n && (!when || !futimens(fd, (struct timespec[]){ t, t })) && !fsync(fd);
    if (fd >= 0 && close(fd))
        ok = false;
    return ok && !rename(STAGED_NAME, note) && sync_parent(note);
}

static bool note_owner(const char *note, uint64_t mark)
{
    return note_at(note, mark, 0);
}

/* Only "no such file" means that there is none. After any other error nobody
 * knows, and everything stays as it is. */
static bool absent(void)
{
    return errno == ENOENT || errno == ENOTDIR || errno == ENAMETOOLONG;
}

/* The note under this name, 0 without one and damaged when its bytes are no note.
 * False when that can't be found out. *when is its time. */
static bool note_read(const char *note, uint64_t damaged, uint64_t *mark, int64_t *when)
{
    char text[32];
    size_t used = 0;
    ssize_t n = -1;
    unsigned long long found = 0;
    struct stat st;
    *mark = 0;
    int fd = open(note, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0)
        return absent();
    bool ok = !fstat(fd, &st);
    while (ok && used < sizeof(text) - 1 && (n = read(fd, text + used, sizeof(text) - 1 - used)) > 0)
        used += n;
    close(fd);
    if (!ok || n < 0)
        return false;
    text[used] = 0;
    *mark = used == 17 && sscanf(text, "%16llx", &found) == 1 && found ? found : damaged;
    if (when)
        *when = changed(&st);
    return true;
}

/* The library index lists such names here before the menu shows the games. */
#define SAME_NAME DATA "/Bird/library/same-name/"

static bool lost_file(void)
{
    puts("Bird save owner unknown, a file of the game is missing");
    fflush(stdout);
    pid_t pid = spawn((char *const[]){ PART_SCREEN, "--notice", "A FILE OF THIS GAME IS MISSING",
        "ITS LIST NAMES A FILE THAT IS NOT ON THE CARD.\nANOTHER GAME HAS THE SAME NAME, SO THE SAVES\nCAN'T BE KEPT APART. NOTHING WAS CHANGED.", NULL });
    if (pid > 0)
        waitpid(pid, NULL, 0);
    return false;
}

/* tag stays empty, or becomes what this game adds to the name. Called with
 * the lock. title is the name its saves go by. *claim becomes this game's mark
 * when it takes the name and nobody can say whose the saves there are: the
 * caller writes it down, after the note that they are to be copied. *part: a file is
 * missing, so this game may use the place it has and gets no new one. */
static bool owner_tag(const char *path, const char *title, bool second, bool by_name, char tag[12], uint64_t *claim,
                      uint64_t *owner, bool *part)
{
    char note[1100], first[4096];
    if ((size_t)snprintf(note, sizeof(note), OWNERS "%s", title) >= 1024)
        return false;
    uint64_t mine;
    *part = false;
    if (!note_read(note, NOBODY, owner, NULL))
        return false;
    if (!*owner && by_name) {
        snprintf(first, sizeof(first), SAME_NAME "%s", title);
        if (!access(first, F_OK)) {
            if (!note_owner(note, *owner = NOBODY))
                return false;
        } else if (!absent())
            return false;
    }
    if (!*owner && !second)
        return true;
    if (!(mine = game_facts(path, part)))
        return false;
    if (!*owner) {
        /* One of this name on the first card has the older claim. The list
         * leaves out a DS game that shares its name with one there. */
        snprintf(first, sizeof(first), DATA "/ROMS/%s", title);
        if (by_name || gone(first)) {
            *claim = mine;
            return true;
        }
        if (*part)
            return lost_file();
        if (!(*owner = game_mark(first)) || !note_owner(note, *owner))
            return false;
    }
    if (*owner != mine)
        snprintf(tag, 12, "@%08x", (unsigned)(mine ^ mine >> 32));
    return true;
}

/* A save file, or a game's folder of them. What is already there stays. */
static bool copy_saves(const char *from, const char *to)
{
    struct stat st;
    adopting.failed = adopting.replace = false;
    if (lstat(from, &st))
        return absent();
    if (S_ISREG(st.st_mode))
        return !st.st_size || too_new(&st, to) || place(from, to, false);
    adopting.from = from;
    adopting.to = to;
    return !nftw(from, bring, ADOPT_DEPTH, FTW_PHYS) && !adopting.failed;
}

enum { SAVES, STATES };

/* The saves or states of this name with this tag, before the game gets one of its own.
 * For DS a file and the start of a name: DraStic's slots are NAME_0.dss and so on. */
static bool place_of(const struct game *g, const char *title, const char *tag, int kind, char *path, size_t size)
{
    char player[PLAYER_ID + 1], usual[256], folder[300];
    int stem = strlen(title) - 8;
    if (g->app != DS)
        return (size_t)snprintf(path, size, "%s%s", kind ? g->states : g->saves, tag) < size;
    if (!ds_player(player))
        return false;
    if (*player)
        snprintf(usual, sizeof(usual), DATA "/Bird/players/%s/%s", player, kind ? "savestates/nds" : "nds");
    else
        snprintf(usual, sizeof(usual), DATA "/ROMS/%s", kind ? "savestates/nds" : "NDS");
    return ds_folder(player, kind ? "savestates" : "backup", usual, kind ? NULL : title + 4, folder, sizeof(folder)) &&
           (size_t)snprintf(path, size, "%s/%.*s%s%s", folder, stem, title + 4, tag, kind ? "" : ".dsv") < size;
}

/* DraStic's slots: how many there are, each copied if to is given. -1: it did not work. */
static int slots(const char *from, const char *to)
{
    char dir[4096], a[4400], b[4400];
    const char *stem = strrchr(from, '/') + 1;
    size_t n = strlen(stem);
    struct dirent *e;
    struct stat st;
    int count = 0;
    snprintf(dir, sizeof(dir), "%.*s", (int)(stem - 1 - from), from);
    DIR *d = opendir(dir);
    if (!d)
        return absent() ? 0 : -1;
    while (count >= 0 && (errno = 0, e = readdir(d))) {
        const char *rest = e->d_name + n;
        if (strncmp(e->d_name, stem, n) || strcmp(rest + (*rest == '_' ? 1 + strspn(rest + 1, "0123456789") : 0), ".dss"))
            continue;
        count++;
        if (to && ((size_t)snprintf(a, sizeof(a), "%s%s", from, rest) >= sizeof(a) ||
                   (size_t)snprintf(b, sizeof(b), "%s%s", to, rest) >= sizeof(b) || lstat(a, &st) ||
                   (S_ISREG(st.st_mode) && st.st_size && !too_new(&st, b) && !place(a, b, false))))
            count = -1;
    }
    if (count >= 0 && errno)
        count = -1;
    closedir(d);
    return count;
}

static bool copy_place(const struct game *g, const char *title, const char *from_tag, const char *to_tag, int kind)
{
    char from[4096], to[4096];
    if (!place_of(g, title, from_tag, kind, from, sizeof(from)) || !place_of(g, title, to_tag, kind, to, sizeof(to)))
        return false;
    if (g->app != DS)
        return copy_saves(from, to);
    char *leaf = strrchr(to, '/');
    *leaf = 0;
    bool ok = folders(to);
    *leaf = '/';
    return ok && (kind ? slots(from, to) >= 0 : copy_saves(from, to));
}

/* 1 when something is there, 0 when nothing is, -1 when nobody knows. */
static int holds(const char *path)
{
    struct stat st;
    if (lstat(path, &st))
        return absent() ? 0 : -1;
    if (!S_ISDIR(st.st_mode))
        return st.st_size > 0;
    adopting.failed = false;
    adopting.seen = 0;
    if (nftw(path, weigh, ADOPT_DEPTH, FTW_PHYS) || adopting.failed)
        return -1;
    return adopting.seen != 0;
}

/* What was done for this name and tag with one emulator, as each has saves of its own.
 * Up to build 22 a note without the emulator said it for all of them. */
static bool done_note(const struct game *g, const char *title, const char *tag, char *note, size_t size)
{
    return (size_t)snprintf(note, size, OWNERS ".emulators/%s/%s%s", g->app == DS ? "nds" : g->tuple->saves, title, tag) < size;
}

#define DONE 1
#define DUE 2       /* begun: a copy that was cut off goes on */
#define PARTLY 3    /* some of the old saves were written over before they could be copied */

/* The first start in a place of its own. A cut only repeats it. */
static bool own_place(const struct game *g, const char *title, const char *tag, const char *from_tag, bool slots, bool part)
{
    char note[1200], old_note[1100], own[4096];
    uint64_t done, old;
    if (!done_note(g, title, tag, note, sizeof(note)) ||
        (size_t)snprintf(old_note, sizeof(old_note), OWNERS "%s%s", title, tag) >= 1024 || !note_read(note, DUE, &done, NULL))
        return false;
    if (done == DONE)
        return true;
    if (!note_read(old_note, DONE, &old, NULL))
        return false;
    if (part && !done && !old)
        return lost_file();
    if (old && !done) {
        /* The old note may be about this emulator, or about another one, whose saves were the only ones copied. */
        int there = place_of(g, title, tag, SAVES, own, sizeof(own)) ? holds(own) : -1;
        if (there)
            return there > 0 && note_owner(note, DONE);
        if (!note_owner(note, DUE))
            return false;
    }
    adopting.before = 0;
    return copy_place(g, title, from_tag, tag, SAVES) && (!slots || copy_place(g, title, from_tag, tag, STATES)) &&
           note_owner(note, DONE);
}

static bool not_kept(void)
{
    puts("Bird old saves could not be kept");
    fflush(stdout);
    pid_t pid = spawn((char *const[]){ PART_SCREEN, "--notice", "OLD SAVES COULD NOT BE KEPT",
        "ANOTHER GAME OF THIS NAME HAS SAVES, AND THEY\nCOULD NOT BE COPIED. NOTHING WAS CHANGED.\nMAKE ROOM ON THE CARD AND CHOOSE IT AGAIN.", NULL });
    if (pid > 0)
        waitpid(pid, NULL, 0);
    return false;
}

static int64_t weighed;

static int add_size(const char *path, const struct stat *st, int type, struct FTW *at)
{
    (void)path, (void)at;
    if (type == FTW_F)
        weighed += st->st_size;
    return 0;
}

/* Is there room for a copy of the states? DS slots are few, and are not counted. */
static bool room_for(const char *states)
{
    struct statfs fs;
    weighed = 0;
    nftw(states, add_size, ADOPT_DEPTH, FTW_PHYS);
    return statfs(DATA, &fs) || (uint64_t)weighed + (1 << 20) < (uint64_t)fs.f_bavail * fs.f_bsize;
}

/* Has another emulator saves of this name? */
static bool others_hold(const struct game *g, const char *title)
{
    size_t n = strcspn(title, "/");
    char path[4096];
    for (size_t i = 0; g->app != DS && i <= sizeof(other_tuples) / sizeof(*other_tuples); i++) {
        const struct tuple *t = i ? &other_tuples[i - 1] : folder_tuple(title);
        if (!t || t == g->tuple || !*t->saves || strlen(t->folder) != n || strncmp(t->folder, title, n))
            continue;
        snprintf(path, sizeof(path), DATA "/Saves/%s/%s", t->saves, title);
        if (holds(path))
            return true;
        snprintf(path, sizeof(path), DATA "/States/%s/%s", t->states, title);
        if (holds(path))
            return true;
    }
    return false;
}

/* Copies what lies under this game's name to title@was, for each emulator at
 * its first start. The note title@was stands from the moment the game took the
 * name, and its time says which files are older than that. The battery save is
 * copied before the game runs, and without that copy it doesn't. The states
 * follow in a process of its own that keeps its lock and nothing else of this
 * one. Only a start with such a copy to make waits for the one before it, and
 * does so here: a copy that began once the game runs could find that game's own
 * save. A cut off copy is finished at a later start, without replacing what it
 * already holds and without taking the new game's saves for the old ones. Only
 * after the note does the game get the name: with a claim and no note, a cut
 * would leave saves nobody copies. */
static bool keep_was(const struct game *g, const char *title, const char *was, uint64_t claim)
{
    char owner[1100], note[1200], from[2][4096];
    uint64_t due, done;
    int64_t since = 0;
    snprintf(owner, sizeof(owner), OWNERS "%s", title);
    if (!done_note(g, title, "@was", note, sizeof(note)) || !note_read(was, DUE, &due, &since) ||
        !note_read(note, DUE, &done, NULL))
        return false;
    if (!claim && (done == DONE || done == PARTLY))
        return true;
    if (!place_of(g, title, "", SAVES, from[0], sizeof(from[0])) || !place_of(g, title, "", STATES, from[1], sizeof(from[1])))
        return false;
    int saves = holds(from[0]), states = g->app == DS ? slots(from[1], NULL) : holds(from[1]);
    if (saves < 0 || states < 0)
        return false;
    if (!saves && !states) {      /* nothing to keep with this emulator */
        if (claim && !due && !others_hold(g, title))
            return note_owner(owner, claim);
        return (due || note_owner(was, DONE)) && note_owner(note, DONE) && (!claim || note_owner(owner, claim));
    }
    int lock = one_at_a_time(BIRD_RUN "/save-was.lock");
    if (lock < 0)
        return false;
    bool ok = note_read(note, DUE, &done, NULL) && note_read(was, DUE, &due, &since);
    if (ok && !claim && (done == DONE || done == PARTLY)) {
        close(lock);        /* the copy before this one has done it */
        return true;
    }
    if (ok && claim && states && g->app != DS && !room_for(from[1])) {
        close(lock);
        return not_kept();
    }
    ok = ok && (due || (note_owner(was, DUE) && note_read(was, DUE, &due, &since)));
    adopting.before = claim ? 0 : since;
    adopting.left_out = false;
    beside = true;
    bool kept = ok && copy_place(g, title, "", "@was", SAVES);
    beside = false;
    if (!kept || (claim && !note_owner(owner, claim))) {
        close(lock);
        return ok && !kept ? not_kept() : false;
    }
    fflush(stdout);
    pid_t pid = states ? fork() : -1;
    if (pid > 0) {
        waitpid(pid, NULL, 0);
        close(lock);
        return true;
    }
    if (!pid) {
        if (fork() > 0)
            _exit(0);       /* nobody waits for the copy */
        int quiet = open("/dev/null", O_RDWR);
        for (int i = 0; i < 3; i++)
            dup2(quiet, i);
        for (int i = 3; i < 1024; i++)
            if (i != lock)
                close(i);
        (void)!nice(19);
    }
    beside = true;
    if ((!states || copy_place(g, title, "", "@was", STATES)) && note_owner(note, adopting.left_out ? PARTLY : DONE))
        note_at(was, DONE, since);
    if (!pid)
        _exit(0);
    beside = false;
    close(lock);
    return true;
}

/* Before a game starts, once its older saves are in place. */
static bool owned_saves(struct game *g)
{
    char title[1024], tag[12] = "", from[4096], to[4096], link[600];
    if (g->app != RETROARCH && g->app != DS)
        return true;
    /* As long as a save folder may be, with room for ".dsv". */
    if ((size_t)snprintf(title, sizeof(title) - 4, "%s", g->path + sizeof(ROMS) - 1) >= sizeof(title) - 4)
        return false;
    bool second = plain_title(title);
    if (g->app == DS) {
        /* DraStic names saves after the file alone. */
        char *leaf = strrchr(title, '/') + 1, *dot = strrchr(leaf, '.');
        if (dot)
            *dot = 0;
        memmove(title + 4, leaf, strlen(leaf) + 1);
        memcpy(title, "NDS/", 4);
        strcat(title, ".dsv");
    }
    snprintf(from, sizeof(from), OWNERS "%s", title);
    uint64_t claim = 0, owner = 0, due = 0;
    if (!second && access(from, F_OK)) {
        if (!absent())
            return false;
        if (g->app != DS)
            return true;
        snprintf(from, sizeof(from), SAME_NAME "%s", title);
        if (access(from, F_OK))
            return absent();
    }
    int lock = adopt_lock();
    if (lock < 0)
        return false;
    bool part = false, ok = owner_tag(g->path, title, second, g->app == DS, tag, &claim, &owner, &part);
    char was[1100];
    snprintf(from, sizeof(from), OWNERS "%s", title);
    if (ok && (size_t)snprintf(was, sizeof(was), OWNERS "%s@was", title) >= 1024)
        ok = !claim || note_owner(from, claim);     /* no room for a copy's name */
    else if (ok && (ok = note_read(was, DUE, &due, NULL)) && (claim || due))
        ok = keep_was(g, title, was, claim);
    if (ok && *tag) {
        /* A game back on the first card finds what lay under the name before another one took it. */
        const char *old = "";
        if (!second && due && owner != NOBODY) {
            int there = place_of(g, title, "@was", SAVES, to, sizeof(to)) ? holds(to) : -1;
            ok = there >= 0;
            old = there > 0 ? "@was" : "";
        }
        ok = ok && own_place(g, title, tag, old, g->app == DS && !second, part);
    }
    if (ok && *tag && g->app == DS) {
        size_t n = strlen(title) - 4;
        const char *dot = strrchr(g->path, '.');
        mkdir(OWNER_LINKS, 0755);
        ok = (size_t)snprintf(link, sizeof(link), OWNER_LINKS "/%.*s%s%s", (int)n - 4, title + 4, tag, dot ? dot : "") <
                 sizeof(link) &&
             (!unlink(link) || errno == ENOENT) && !symlink(g->path, link);
        if (ok)
            strcpy(g->path, link);
    } else if (ok && *tag) {
        ok = strlen(g->saves) + strlen(tag) < 1024 && strlen(g->states) + strlen(tag) < 1024;
        if (ok) {
            strcat(g->saves, tag);
            strcat(g->states, tag);
        }
    }
    close(lock);
    if (*tag)
        printf("Bird saves of its own title=%s tag=%s ready=%d\n", title, tag, ok);
    return ok;
}

/* The title and the file, one line each, for run-content.sh. */
static int print_owner(const char *path)
{
    static struct game g;
    size_t n = strlen(path);
    if (n < sizeof(ROMS) || n >= sizeof(g.path) || strncmp(path, ROMS, sizeof(ROMS) - 1))
        return 1;
    strcpy(g.path, path);
    n = strcspn(path + sizeof(ROMS) - 1, "/");
    for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
        if (strlen(tuples[i].folder) == n && !strncmp(tuples[i].folder, path + sizeof(ROMS) - 1, n))
            g.tuple = &tuples[i];
    if (!g.tuple)
        return 1;
    g.app = !strcmp(g.tuple->program, "retroarch") ? RETROARCH : !strcmp(g.tuple->program, "drastic") ? DS : PSP;
    apply_choice(&g);
    int out = dup(1);
    if (out < 0 || dup2(2, 1) < 0 || !save_paths(&g) || !owned_saves(&g))
        return 1;
    fflush(stdout);
    return dprintf(out, "%s\n%s\n", g.saves + sizeof(DATA "/Saves/") + strlen(g.tuple->saves), g.path) < 0;
}

/* A game can be chosen before the card has been attached, and one the list
 * still shows after the card is gone. */
static bool second_ready(const char *path)
{
    bool silent = false;
    if (!strstr(path, SECOND_MARK) || !access(path, F_OK))
        return true;
    if (!access(SECOND_DISK, F_OK)) {
        pid_t pid = spawn((char *const[]){ SECOND_ATTACH, NULL });
        int fd = pid > 0 ? pidfd_open(pid, 0) : -1;
        struct pollfd p = { .fd = fd, .events = POLLIN };
        int64_t end = now_us() + SECOND_SECONDS * (int64_t)SECOND, left;
        while (fd >= 0 && (left = end - now_us()) > 0 && poll(&p, 1, left / 1000 + 1) < 0 && errno == EINTR)
            ;
        silent = fd >= 0 && !p.revents;
        if (silent)
            kill(pid, SIGKILL);  /* Not waited for: it may be stuck in a read. */
        else if (pid > 0)
            waitpid(pid, NULL, 0);
        if (fd >= 0)
            close(fd);
        if (!silent && !access(path, F_OK))
            return true;
    }
    puts("Bird second card unavailable");
    fflush(stdout);
    bool out = access(SECOND_DISK, F_OK);
    pid_t pid = spawn((char *const[]){ PART_SCREEN, "--notice", out ? "SECOND CARD IS NOT IN" :
        silent ? "NO ANSWER FROM CARD 2" : "NOT FOUND ON THE CARD",
        out ? "THIS GAME IS ON THE OTHER SD CARD.\nPUT IT IN AND CHOOSE THE GAME AGAIN." :
        silent ? "TAKE THE SECOND SD CARD OUT, PUT IT\nIN AGAIN AND CHOOSE THE GAME AGAIN." :
        "THIS GAME IS NOT ON THE SECOND SD CARD\nTHAT IS IN NOW.", NULL });
    if (pid > 0)
        waitpid(pid, NULL, 0);
    return false;
}
