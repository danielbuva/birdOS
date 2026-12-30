// SPDX-License-Identifier: GPL-2.0-or-later
/* Several people on one handheld (docs/PLAYERS.md).
 *
 *   bird-players          Settings > Profiles, on the whole screen
 *   bird-players page     the same as a page of the menu
 *   bird-players enter    puts the chosen player's folders in place
 *
 * The first person's files are where they always were, and nothing here moves
 * or copies them. For anybody else the same paths show folders of their own:
 * their Saves is mounted over Saves, and so on, so no emulator, writer or
 * script has to know. Without a second player none of this runs.
 *
 * Exit 1 from "enter" means that the folders are not in place. Nothing may
 * start a game then: it would write into another person's saves. */
#define _GNU_SOURCE
#include "bird-kit.h"
#include "bird-kit-layout.h"
#include "bird-player.h"
#include "bird-read.h"
#include "bird-write.h"
#include <dirent.h>
#include <errno.h>
#include <ftw.h>
#include <stdlib.h>
#include <sys/file.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>

#define CARD "/run/bird-data/"              /* the card itself, never covered */
#define PLAYERS CARD "Bird/players/"        /* what may lie on exFAT */
#define PRIVATE "/storage/.config/bird-players/"   /* what needs links or ext4 */
#define CHOICE CARD "Bird/state/player"
#define LOCK_FILE CARD "Bird/state/lock"
#define NAMES PLAYERS "names"
#define MENU_STATE "/run/bird/bird-launcher-ui-resume"
#define MENU_PICTURE "/run/bird/bird-launcher-frame-resume"
#define DC "/storage/roms/bios/dc"
#define CLIENT "/usr/bin/bird-scope"
#define ASK "/run/bird/players-ask"         /* what the page left for the whole screen */
#define GUEST "guest"
#define FIRST "1"
#define MOST 7                              /* with guest and "add" a full page */
#define PEOPLE 64
#define NAME 16

enum { PLAYER, KID, IS_GUEST, REMOVED };
static const char *const kinds[] = { "player", "kid", "guest", "removed" };
static struct person { char id[PLAYER_ID + 1], name[NAME * 4 + 1]; int kind; bool was_kid; } people[PEOPLE];
static int people_count;
static bool names_unread, names_damaged;    /* the list of them: not to be written, not all understood */

/* A player's own folder, and where it is seen. The first person's place is
 * made if it is missing, because something has to be covered. */
static const struct place { const char *root, *own, *seen, *first; } places[] = {
    { PLAYERS, "Saves", "/storage/bird-data/Saves", CARD "Saves" },
    { PLAYERS, "States", "/storage/bird-data/States", CARD "States" },
    { PLAYERS, "savestates", "/storage/roms/savestates", CARD "ROMS/savestates" },
    { PLAYERS, "SAVEDATA", "/storage/roms/PSP/PSP/SAVEDATA", CARD "ROMS/PSP/PSP/SAVEDATA" },
    { PLAYERS, "dc", DC, CARD "ROMS/bios/dc" },
    { PRIVATE, "openbor", "/storage/openbor/Saves", "/storage/openbor/Saves" },
};
#define PLACES (sizeof(places) / sizeof(*places))

static bool folder(const char *path)
{
    char part[512];
    struct stat st;
    if ((size_t)snprintf(part, sizeof(part), "%s", path) >= sizeof(part))
        return false;
    for (char *at = part + 1;; at++) {
        if (*at && *at != '/')
            continue;
        char was = *at;
        *at = 0;
        if (mkdir(part, 0755) && errno != EEXIST)
            return false;
        if (!(*at = was))
            return !stat(part, &st) && S_ISDIR(st.st_mode);
    }
}

static bool sync_folder(const char *path)
{
    char dir[512];
    snprintf(dir, sizeof(dir), "%s", path);
    *strrchr(dir, '/') = 0;
    int fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    bool ok = fd >= 0 && !fsync(fd);
    if (fd >= 0)
        close(fd);
    return ok;
}

/* Whole or not at all. */
static bool store(const char *path, const char *text)
{
    char temp[512];
    snprintf(temp, sizeof(temp), "%s.new", path);
    int fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644);
    size_t n = strlen(text);
    bool ok = fd >= 0 && write(fd, text, n) == (ssize_t)n && !fsync(fd);
    if (fd >= 0 && close(fd))
        ok = false;
    if (ok && !rename(temp, path))
        return sync_folder(path);
    unlink(temp);
    return false;
}

static bool drop(const char *path)
{
    return (!unlink(path) && sync_folder(path)) || errno == ENOENT;
}

/* ---- Folders ---- */

/* The memory card of all Dreamcast games and the console's own settings lie
 * beside the BIOS files, which everybody shares. */
static bool dreamcast_own(const char *name)
{
    return *name == '.' || !strncasecmp(name, "vmu_save_", 9) || strcasestr(name, "nvmem");
}

static bool same(const char *a, const char *b)
{
    struct stat x, y;
    return !stat(a, &x) && !stat(b, &y) && x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}

/* Everything of any player, the last mounted first. A program that still has a
 * file open keeps that file: it is the right person's. */
static bool uncover(void)
{
    for (int pass = 0; pass < 8; pass++) {
        static char where[128][256];
        char line[4096], root[1024], at[256];
        int n = 0;
        FILE *f = fopen("/proc/self/mountinfo", "re");
        if (!f)
            return false;
        while (n < 128 && fgets(line, sizeof(line), f))
            if (sscanf(line, "%*s %*s %*s %1023s %255s", root, at) == 2 && !strncmp(at, "/storage/", 9) &&
                (strstr(root, "/Bird/players/") || strstr(root, "/bird-players/") || !strncmp(at, DC "/", sizeof(DC))))
                strcpy(where[n++], at);
        fclose(f);
        if (!n)
            return true;
        while (n--)
            umount2(where[n], MNT_DETACH);
    }
    return false;
}

/* The usual paths show the first person's files then, so "-" stays: nothing may
 * write by path until somebody is in place (drain_saves, the supervisor). */
static void nobody(void)
{
    store(PLAYER_NOW, "-\n");
    uncover();
}

static bool in_place(const char *id)
{
    char on[PLAYER_ID + 1];
    if (access(PLAYER_NOW, F_OK))
        return errno == ENOENT && !strcmp(id, FIRST);
    return player_read(PLAYER_NOW, on) && !strcmp(on, id);
}

/* A save on its way to the card is still going to the folders of before. The
 * queue first, then the one writer, which can outlive a queue that was killed.
 * Both are held until this program ends. False: it is stuck in the card. The
 * supervisor waits for us, so the power button would wait too. */
#ifndef WRITER_SECONDS
#define WRITER_SECONDS 100      /* two tries of 45 s, and the supervisor's own limit */
#endif
static bool after_the_writer(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    const time_t end = t.tv_sec + WRITER_SECONDS;
    static const char *const locks[] = { "/run/bird/save-queue.lock", "/run/bird/save-writer.lock" };
    for (int i = 0; i < 2; i++) {
        int lock = open(locks[i], O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (lock < 0)
            return false;       /* nobody knows whether it still writes */
        while (flock(lock, LOCK_EX | LOCK_NB)) {
            if (errno != EWOULDBLOCK && errno != EINTR)
                return false;
            clock_gettime(CLOCK_BOOTTIME, &t);
            if (t.tv_sec >= end)
                return false;
            usleep(50000);
        }
    }
    return true;
}

/* The BIOS files of the card show in a player's own folder. An empty file is
 * what one is put on. */
static bool share_bios(const char *own)
{
    char from[900], to[900];
    struct dirent *e;
    struct stat st;
    bool ok = true;
    DIR *dir = opendir(own);
    while (dir && (e = readdir(dir))) {
        snprintf(to, sizeof(to), "%s/%s", own, e->d_name);
        if (!dreamcast_own(e->d_name) && !lstat(to, &st) && S_ISREG(st.st_mode) && !st.st_size)
            unlink(to);
    }
    if (dir)
        closedir(dir);
    if (!(dir = opendir(CARD "ROMS/bios/dc")))
        return false;
    while ((e = readdir(dir))) {
        snprintf(from, sizeof(from), CARD "ROMS/bios/dc/%s", e->d_name);
        /* A space would be written otherwise in the list of mounts, and no BIOS has one. */
        if (dreamcast_own(e->d_name) || strpbrk(e->d_name, " \t\\") || stat(from, &st) || !S_ISREG(st.st_mode))
            continue;
        snprintf(to, sizeof(to), "%s/%s", own, e->d_name);
        int fd = open(to, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0644);
        if (fd >= 0)
            close(fd);
        snprintf(to, sizeof(to), DC "/%s", e->d_name);
        ok &= fd >= 0 && !mount(from, to, NULL, MS_BIND, NULL);
    }
    closedir(dir);
    return ok;
}

static bool cover(const char *id)
{
    char own[512], base[128];
    for (size_t i = 0; i < PLACES; i++) {
        snprintf(own, sizeof(own), "%s%s/%s", places[i].root, id, places[i].own);
        if (!folder(own) || !folder(places[i].first) || mount(own, places[i].seen, NULL, MS_BIND, NULL) ||
            !same(own, places[i].seen) || (!strcmp(places[i].own, "dc") && !share_bios(own)))
            return false;
    }
    /* PPSSPP's starter wants its folder there. DraStic's is in start_drastic.sh. */
    snprintf(own, sizeof(own), PLAYERS "%s/savestates/psp/ppsspp-sa", id);
    snprintf(base, sizeof(base), PLAYERS "%s/nds", id);
    return folder(own) && folder(base);
}

/* Puts one player's folders in place, or none at all. "-" says that it is not
 * done: the supervisor that finds it after a crash enters again. */
static bool put_in_place(const char *id)
{
    char line[PLAYER_ID + 2];
    if (!store(PLAYER_NOW, "-\n") || !uncover())
        return false;
    if (!strcmp(id, FIRST))
        return !unlink(PLAYER_NOW);
    snprintf(line, sizeof(line), "%s\n", id);
    if (cover(id) && store(PLAYER_NOW, line))
        return true;
    nobody();
    return false;
}

/* Who was chosen. False: the file says something else, or that person's
 * folder is gone. */
static bool chosen(char id[PLAYER_ID + 1])
{
    char own[128];
    struct stat st;
    strcpy(id, FIRST);
    if (access(CHOICE, F_OK))
        return errno == ENOENT;
    if (!player_read(CHOICE, id)) {
        *id = 0;
        return false;
    }
    if (!strcmp(id, FIRST))
        return true;
    snprintf(own, sizeof(own), PLAYERS "%s", id);
    return !stat(own, &st) && S_ISDIR(st.st_mode);
}

static int enter(void)
{
    char id[PLAYER_ID + 1];
    bool known = chosen(id);
    /* A supervisor that started again finds it all in place. */
    if (known && in_place(id))
        return 0;
    if (!after_the_writer()) {
        /* Its folders stay, as it may wake up. With "-" nothing starts and no
         * other save is written, and a power off keeps what is in RAM. */
        store(PLAYER_NOW, "-\n");
        fputs("bird players: a save is stuck on its way to the card\n", stderr);
        return 1;
    }
    if (known && put_in_place(id))
        return 0;
    nobody();
    fprintf(stderr, "bird players: %s is not in place\n", *id ? id : "nobody");
    return 1;
}

/* ---- Names ---- */

static struct person *find(const char *id)
{
    for (int i = 0; i < people_count; i++)
        if (!strcmp(people[i].id, id))
            return &people[i];
    return NULL;
}

/* As they came, and the guest, who has no number, behind them. */
static int number(const struct person *p)
{
    return strcmp(p->id, GUEST) ? atoi(p->id) : 1 << 30;
}

static int by_number(const void *a, const void *b)
{
    int x = number(a), y = number(b);
    return (x > y) - (x < y);
}

static void load_names(void)
{
    char line[256];
    FILE *f = bird_read(NAMES);
    struct bird_lines in = { .file = f, .left = 1 << 20 };
    people_count = 0;
    names_unread = !f && errno != ENOENT;
    while (f && bird_line(&in, line, sizeof(line))) {
        struct person p = { .kind = -1 };
        char *at = line, *id = strsep(&at, "\t"), *name = strsep(&at, "\t"), *kind = strsep(&at, "\t"),
             *was = strsep(&at, "\t");
        for (int i = 0; kind && i <= REMOVED; i++)
            if (!strcmp(kind, kinds[i]))
                p.kind = i;
        bool good = name && *name && strlen(name) < sizeof(p.name) && p.kind >= 0 && !at &&
                    (!was || (p.kind == REMOVED && !strcmp(was, "kid")));
        struct person *again = player_id_valid(id) ? find(id) : NULL;
        in.damaged |= !good || again;
        if (!name || !*name || !player_id_valid(id) || (again ? !good : people_count == PEOPLE)) {
            in.damaged = true;
            continue;
        }
        if (p.kind < 0)
            p.kind = PLAYER;
        p.was_kid = good && was;
        strcpy(p.id, id);
        snprintf(p.name, sizeof(p.name), "%s", name);
        *(again ? again : &people[people_count++]) = p;
    }
    if (f) {
        names_unread = ferror(f);
        fclose(f);
    }
    names_damaged = in.damaged;
    /* Without the file, or with a damaged one, nobody's saves get lost to sight. */
    if (!find(FIRST)) {
        if (people_count == PEOPLE)
            people_count--;
        memmove(people + 1, people, people_count++ * sizeof(*people));
        people[0] = (struct person){ .id = FIRST, .name = "PLAYER 1" };
    }
    DIR *dir = opendir(PLAYERS);
    struct dirent *e;
    while (dir && (e = readdir(dir)) && people_count < PEOPLE)
        if (strspn(e->d_name, "0123456789") == strlen(e->d_name) && player_id_valid(e->d_name) && !find(e->d_name)) {
            struct person *p = &people[people_count++];
            *p = (struct person){ .kind = PLAYER };
            strcpy(p->id, e->d_name);
            snprintf(p->name, sizeof(p->name), "PLAYER %.9s", e->d_name);
        }
    if (dir)
        closedir(dir);
    qsort(people, people_count, sizeof(*people), by_number);
}

static bool save_names(void)
{
    static char text[PEOPLE * 128];
    size_t n = 0;
    if (names_unread || (names_damaged && !bird_keep_damaged(NAMES)))
        return false;
    *text = 0;
    for (int i = 0; i < people_count; i++)
        /* A removed child keeps that in a fourth column: a build that doesn't
         * know it still reads "removed". */
        n += snprintf(text + n, sizeof(text) - n, "%s\t%s\t%s%s\n", people[i].id, people[i].name,
                      kinds[people[i].kind], people[i].kind == REMOVED && people[i].was_kid ? "\tkid" : "");
    return folder(PLAYERS) && store(NAMES, text);
}

static struct person *person(const char *id, const char *name, int kind)
{
    struct person *p = find(id);
    if (p || people_count == PEOPLE)
        return p;
    p = &people[people_count++];
    *p = (struct person){ .kind = kind };
    snprintf(p->id, sizeof(p->id), "%s", id);
    snprintf(p->name, sizeof(p->name), "%s", name);
    return p;
}

/* A longer one is none that was given here. */
static long id_number(const char *name)
{
    size_t n = strlen(name);
    return n < PLAYER_ID && strspn(name, "0123456789") == n ? atol(name) : 0;
}

/* A number that no name and no folder has had, so nobody meets old saves. False:
 * the card doesn't say which folders there are. */
static bool new_id(char id[PLAYER_ID + 1])
{
    long highest = 1;
    bool known = true;
    for (int i = 0; i < people_count; i++)
        if (id_number(people[i].id) > highest)
            highest = id_number(people[i].id);
    static const char *const roots[] = { PLAYERS, PRIVATE };
    for (int r = 0; r < 2; r++) {
        DIR *dir = opendir(roots[r]);
        struct dirent *e;
        known &= dir || errno == ENOENT;
        while (dir && (errno = 0, e = readdir(dir)))
            if (id_number(e->d_name) > highest)
                highest = id_number(e->d_name);
        if (dir) {
            known &= !errno;
            closedir(dir);
        }
    }
    return known && snprintf(id, PLAYER_ID + 1, "%ld", highest + 1) < PLAYER_ID;
}

/* ---- Changing ---- */

static char now[PLAYER_ID + 1];     /* who plays, or empty: nobody's folders are in place */

/* A refused save whose later one is on the card. No start reads it, it is only
 * kept for rescue, and a power off copies it to the card: under its owner's name. */
static bool only_for_rescue(const char *claim)
{
    char path[320], id[PLAYER_ID + 2] = FIRST;
    snprintf(path, sizeof(path), "%s/job", claim);
    if (!access(path, F_OK) || errno != ENOENT)
        return false;
    snprintf(path, sizeof(path), "%s/superseded", claim);
    if (access(path, F_OK))
        return false;
    snprintf(path, sizeof(path), "%s/player", claim);
    if (!access(path, F_OK))
        return true;
    if (!player_read(PLAYER_NOW, id) && !access(PLAYER_NOW, F_OK))
        return false;
    strcat(id, "\n");
    return store(path, id);
}

/* A save that only RAM has. It is kept by its path, and the next game at that
 * path takes it, so it must be on the card before the path is someone else's.
 * A folder that can't be read to its end may hold one more. */
static bool saves_waiting(void)
{
    char path[300];
    struct dirent *e, *in;
    bool waiting = false;
    DIR *dir = opendir("/run/bird");
    if (!dir)
        return true;
    while (!waiting) {
        errno = 0;
        if (!(e = readdir(dir))) {
            waiting = errno;
            break;
        }
        if (strncmp(e->d_name, "unsaved-", 8))
            continue;
        snprintf(path, sizeof(path), "/run/bird/%s", e->d_name);
        if (only_for_rescue(path))
            continue;
        DIR *claim = opendir(path);
        /* An empty one is a game that crashed before it wrote anything. */
        if (!claim)
            waiting = errno != ENOENT;
        while (claim && !waiting) {
            errno = 0;
            if (!(in = readdir(claim))) {
                waiting = errno;
                break;
            }
            waiting = strcmp(in->d_name, ".") && strcmp(in->d_name, "..");
        }
        if (claim)
            closedir(claim);
    }
    closedir(dir);
    return waiting;
}

static bool saves_finished(void)
{
    if (!saves_waiting())
        return true;
    if (!*now) {
        /* Nobody's folders are in place, so it would be written into the first person's. */
        kit_message("NOT NOW", "A game's last save isn't on the card yet, and it's unclear whose it is. Restart the handheld to save it to the card.");
        return false;
    }
    kit_status("SAVING THE LAST GAME");
    kit_show();
    pid_t pid = fork();
    if (!pid) {
        execl(CLIENT, CLIENT, "save-again", (char *)NULL);
        _exit(127);
    }
    while (pid > 0 && waitpid(pid, NULL, 0) < 0 && errno == EINTR)
        ;
    kit_status("");
    if (!saves_waiting())
        return true;
    kit_message("NOT NOW", "The card doesn't have room for a game's last save. Free up space and try again. If that doesn't help, open that game again and quit it.");
    return false;
}

/* The films of Last time go to their games by path (bird-recap.h), behind the
 * menu. The next person's folders have the same paths, so none may be on its way:
 * the one being written stops, and the waiting ones are dropped. No save waits
 * any more, so no new one can come. Until the lock is closed nothing writes. */
static int stop_films(void)
{
    char path[300];
    struct dirent *e;
    struct flock whole = { .l_type = F_WRLCK, .l_whence = SEEK_SET };
    int lock = open("/run/bird/films.lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    struct flock holder = whole;
    if (lock >= 0 && !fcntl(lock, F_GETLK, &holder) && holder.l_type != F_UNLCK && holder.l_pid > 0)
        kill(holder.l_pid, SIGTERM);
    while (lock >= 0 && fcntl(lock, F_SETLKW, &whole) && errno == EINTR)
        ;
    DIR *dir = opendir("/run/bird");
    while (dir && (e = readdir(dir)))
        if (!strncmp(e->d_name, "film-", 5)) {
            snprintf(path, sizeof(path), "/run/bird/%s", e->d_name);
            unlink(path);
        }
    if (dir)
        closedir(dir);
    return lock;
}

/* The page is part of the menu, and two things need the menu gone: the keyboard, and
 * another person's folders. It leaves what to do, and the run that has the screen does
 * it at once. */
static bool handed;
static bool hand_over(const char *what, const char *id)
{
    if (!kit_is_page())
        return false;
    FILE *f = fopen(ASK, "we");
    if (f && fprintf(f, "%s %s\n", what, id) > 0 && !fclose(f)) {
        handed = true;
        kit_page_leave();
    }
    return true;
}

static bool change_to(const struct person *to)
{
    char line[PLAYER_ID + 2];
    if (hand_over("play", to->id))
        return true;
    bool locked = !access(LOCK_FILE, F_OK);
    if (!locked && errno != ENOENT) {
        kit_message("NOT CHANGED", "Couldn't check the menu lock.");
        return false;
    }
    if (!saves_finished())
        return false;
    int films = stop_films();
    snprintf(line, sizeof(line), "%s\n", to->id);
    /* The menu for kids first: a cut in between leaves it locked, not open. */
    bool ok = (to->kind != KID || store(LOCK_FILE, "kids")) && put_in_place(to->id) &&
              (strcmp(to->id, FIRST) ? store(CHOICE, line) : drop(CHOICE));
    if (films >= 0)
        close(films);
    if (!ok) {
        /* A rename may have worked even if syncing its directory failed.
         * Use the player on the card and keep the lock until we know. */
        char id[PLAYER_ID + 1];
        bool ready = chosen(id) && put_in_place(id);
        bool unchanged = ready && !strcmp(id, now);
        if (!ready) {
            nobody();
            *now = 0;
        }
        if (unchanged && to->kind == KID && !locked)
            drop(LOCK_FILE);
        kit_message(unchanged ? "NOT CHANGED" : "NOT SAVED", "Couldn't write to the card. It may be full.");
        if (!ready || unchanged)
            return false;
    }
    /* The menu starts on Home and reads whose lists it shows. */
    unlink(MENU_STATE);
    unlink(MENU_PICTURE);
    return true;
}

static int remove_one(const char *path, const struct stat *st, int type, struct FTW *ftw)
{
    (void)st, (void)type, (void)ftw;
    return remove(path);
}

/* Only ever the guest's. */
static bool guest_fresh(void)
{
    static const char *const roots[] = { PLAYERS GUEST, PRIVATE GUEST };
    for (int i = 0; i < 2; i++)
        if (!access(roots[i], F_OK) && nftw(roots[i], remove_one, 16, FTW_DEPTH | FTW_PHYS | FTW_MOUNT))
            return false;
    return true;
}

/* ---- The screen ---- */

static struct person *rows[MOST + 1];
static int row_count;
#define RESTORE_LIMIT 32  /* Keep every menu page under PAGE_OUT_ROWS. */
static struct person *restore_rows[RESTORE_LIMIT];
static int restore_first, restore_count, restore_total;

static struct person nobody_yet = { .id = GUEST, .name = "GUEST", .kind = IS_GUEST };

static void fill_rows(void)
{
    row_count = 0;
    for (int i = 0; i < people_count && row_count < MOST; i++)
        if (people[i].kind == PLAYER || people[i].kind == KID)
            rows[row_count++] = &people[i];
    struct person *guest = find(GUEST);
    rows[row_count++] = guest ? guest : &nobody_yet;
    restore_total = 0;
    for (int i = 0; i < people_count; i++)
        restore_total += people[i].kind == REMOVED;
    if (restore_first >= restore_total)
        restore_first = restore_total ? (restore_total - 1) / RESTORE_LIMIT * RESTORE_LIMIT : 0;
    restore_count = 0;
    int skipped = 0;
    for (int i = people_count; i-- && restore_count < RESTORE_LIMIT;)
        if (people[i].kind == REMOVED && skipped++ >= restore_first)
            restore_rows[restore_count++] = &people[i];
}

static int item_count(void)
{
    return row_count + 1 + restore_count + (restore_first > 0) +
           (restore_first + restore_count < restore_total);
}

static struct person *restore_item(int row)
{
    int at = row - row_count - 1;
    return at >= 0 && at < restore_count ? restore_rows[at] : NULL;
}

static const char *label(void *data, int row)
{
    (void)data;
    static char restored[NAME * 4 + 64];
    if (row < row_count)
        return rows[row]->name;
    if (row == row_count)
        return "CREATE NEW PROFILE";
    struct person *p = restore_item(row);
    if (p) {
        snprintf(restored, sizeof(restored), kit_word("RESTORE %s"), p->name);
        return restored;
    }
    return restore_first && row == row_count + 1 + restore_count ? "PREVIOUS PROFILES" : "MORE PROFILES";
}

static const char *value(void *data, int row)
{
    (void)data;
    return row >= row_count ? NULL : !strcmp(rows[row]->id, now) ? "PLAYING" :
           rows[row]->kind == KID ? "CHILD" : NULL;
}

static bool ask_name(const char *title, char name[NAME * 4 + 1])
{
    char text[NAME * 4 + 1];
    snprintf(text, sizeof(text), "%s", name);
    if (!kit_ask(title, "UP TO 16 LETTERS", text, sizeof(text), 0))
        return false;
    /* No tab or line end may reach the file, no space at either end the screen. */
    char *from = text, *to = name;
    int letters = 0;
    while (*from == ' ')
        from++;
    for (; *from; from++) {
        if ((unsigned char)*from < ' ')
            continue;
        if ((*from & 0xc0) != 0x80 && ++letters > NAME)
            break;
        *to++ = *from;
    }
    while (to > name && to[-1] == ' ')
        to--;
    *to = 0;
    return to > name;
}

static void not_saved(void)
{
    load_names();
    kit_message("NOT SAVED", "Couldn't write to the card. It may be full.");
}

/* The row of the new or restored player, or -1. */
static int keep_person(struct person *p)
{
    char own[128];
    snprintf(own, sizeof(own), PLAYERS "%s", p->id);
    if (!folder(own) || !save_names()) {
        not_saved();
        return -1;
    }
    fill_rows();
    for (int i = 0; i < row_count; i++)
        if (rows[i] == p)
            return i;
    return -1;
}

static bool room_for_person(void)
{
    if (row_count <= MOST)
        return true;
    kit_message("PROFILE LIMIT REACHED", "This handheld has room for seven profiles and a guest.");
    return false;
}

static int add(void)
{
    char id[PLAYER_ID + 1], name[NAME * 4 + 1] = "";
    if (!room_for_person() || hand_over("add", FIRST) || !ask_name("WHO IS PLAYING?", name))
        return -1;
    if (!new_id(id)) {
        not_saved();
        return -1;
    }
    struct person *p = person(id, name, PLAYER);
    if (!p) {
        kit_message("PROFILE LIMIT REACHED", "This card has reached its profile limit.");
        return -1;
    }
    return keep_person(p);
}

static int restore(struct person *p)
{
    if (!p || !room_for_person())
        return -1;
    p->kind = p->was_kid ? KID : PLAYER;
    return keep_person(p);
}

static const char *edit_label(void *unused, int row)
{
    (void)unused;
    static const char *const names[] = { "RENAME", "KID MODE", "REMOVE" };
    return names[row];
}

static const char *edit_value(void *data, int row)
{
    const struct person *p = data;
    return row == 1 ? p->kind == KID ? "ON" : "OFF" : NULL;
}

static int edit_choice(struct person *p, bool first)
{
    struct kit_list list = { .count = first ? 1 : 3, .label = edit_label,
                             .value = edit_value, .data = p };
    return kit_choose_rows(p->name, NULL, &list);
}

static const char *remove_label(void *unused, int row)
{
    (void)unused;
    return row ? "REMOVE" : "KEEP";
}

static bool confirm_remove(void)
{
    const char *note = "Saves stay on the card. You can restore this profile later.";
    struct kit_list list = { .count = 2, .label = remove_label, .rows = 2 };
    return kit_choose_rows("REMOVE THIS PROFILE?", note, &list) == 1;
}

static void more(struct person *p)
{
    bool first = !strcmp(p->id, FIRST);
    if (p->kind == IS_GUEST)
        return;
    int at = edit_choice(p, first);
    if (at == 0) {
        if (hand_over("rename", p->id) || !ask_name("NAME", p->name))
            return;
    } else if (at == 1) {
        if (p->kind != KID && !kit_confirm("KID MODE", "Choosing this profile locks the menu and shows only their Favorites. To unlock, hold L1 L2 R1 R2 and press SELECT.", "YES", "NO"))
            return;
        p->kind = p->kind == KID ? PLAYER : KID;
    } else if (at == 2) {
        if (!strcmp(p->id, now)) {
            kit_message("CURRENTLY PLAYING", "Switch to another profile first.");
            return;
        }
        if (!confirm_remove())
            return;
        p->was_kid = p->kind == KID;
        p->kind = REMOVED;
    } else
        return;
    if (!save_names())
        not_saved();
}

/* True: someone else plays now. */
static bool choose(struct person *p)
{
    if (!strcmp(p->id, now)) {
        more(p);
        return false;
    }
    if (p->kind == IS_GUEST) {
        static const char *const choices[] = { "START FRESH", "KEEP THE LAST SAVES" };
        if (!access(PLAYERS GUEST "/Saves", F_OK)) {
            int at = kit_choose("GUEST", choices, 2);
            if (at < 0 || (!at && !kit_confirm("START FRESH?", "This deletes the last guest's saves. Other profiles' saves aren't affected.", "DELETE", "BACK")))
                return false;
            if (!at && !guest_fresh()) {
                kit_message("NOT CHANGED", "The last guest's saves could not be deleted.");
                return false;
            }
        }
        if (!folder(PLAYERS GUEST) || (!find(GUEST) && !(p = person(GUEST, "GUEST", IS_GUEST))) || !save_names()) {
            not_saved();
            return false;
        }
    }
    return change_to(p);
}

/* What the page handed over. False: nothing. */
static bool asked(void)
{
    char what[8] = "", id[PLAYER_ID + 1] = "", name[NAME * 4 + 1];
    FILE *f = fopen(ASK, "re");
    if (!f)
        return false;
    bool whole = fscanf(f, "%7s %16s", what, id) == 2;
    fclose(f);
    unlink(ASK);
    fill_rows();
    struct person *p = whole ? find(id) : NULL;
    if (whole && !strcmp(what, "add"))
        add();
    else if (p && !strcmp(what, "play"))
        change_to(p);
    else if (p && !strcmp(what, "rename")) {
        snprintf(name, sizeof(name), "%s", p->name);
        if (ask_name("NAME", name)) {
            snprintf(p->name, sizeof(p->name), "%s", name);
            if (!save_names())
                not_saved();
        }
    }
    return true;
}

static const char *word(int row, bool x)
{
    const struct person *p = row < row_count ? rows[row] : NULL;
    bool may = p && p->kind != IS_GUEST;
    bool plays = p && !strcmp(p->id, now);
    if (x)
        return may && !plays ? "EDIT" : NULL;
    if (p)
        return !plays ? "PLAY" : may ? "EDIT" : NULL;
    return row == row_count ? "CREATE" : restore_item(row) ? "RESTORE" : "OPEN";
}

/* Shared display-only profile list setup and drawing. */
static struct kit_list profile_list(void)
{
    struct kit_list list = { .label = label, .value = value };
#if KIT_NARROW
    list.scale = 2;
    list.margin = 12;
#endif
    return list;
}

static void profile_picture(struct kit_list *list)
{
    fill_rows();
    list->count = item_count();
    if (list->selected >= list->count)
        list->selected = list->count - 1;
    kit_page("PROFILES");
    kit_list_draw(list);
#if KIT_NARROW
    kit_status_margin(*now ? "EACH PROFILE HAS SEPARATE SAVES AND LISTS" : "CHOOSE WHO IS PLAYING", 20);
#else
    kit_status(*now ? "EACH PROFILE HAS SEPARATE SAVES AND LISTS" : "CHOOSE WHO IS PLAYING");
#endif
    kit_help("A SELECT   X EDIT   B BACK");
}

static int screen(bool page)
{
    struct kit_list list = profile_list();
    if (page)
        unlink(ASK);
    if (page ? !kit_open_page("players") : !kit_open(0)) {
        fputs("no panel or no buttons\n", stderr);
        return 1;
    }
    load_names();
    if (!chosen(now) || !in_place(now))
        *now = 0;       /* nobody: a game would not start either */
    if (!page && asked()) {
        kit_close();
        return 0;
    }
    fill_rows();
    for (int i = 0; i < row_count; i++)
        if (!strcmp(rows[i]->id, now))
            list.selected = i;
    for (;;) {
        profile_picture(&list);
        if (page)
            kit_page_words(word);
        struct kit_event e = kit_wait_press(-1);
        while (kit_list_event(&list, e))
            e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_X && list.selected < row_count)
            more(rows[list.selected]);
        else if (e.code == KIT_A && list.selected == row_count) {
            int row = add();
            if (row >= 0)
                list.selected = row;
        } else if (e.code == KIT_A && list.selected < row_count) {
            if (choose(rows[list.selected]))
                break;
        } else if (e.code == KIT_A) {
            struct person *p = restore_item(list.selected);
            if (p) {
                int row = restore(p);
                if (row >= 0)
                    list.selected = row;
            } else {
                bool previous = restore_first && list.selected == row_count + 1 + restore_count;
                restore_first += previous ? -RESTORE_LIMIT : RESTORE_LIMIT;
                list.selected = row_count + 1;
                list.top = list.selected;
            }
        }
        if (handed)
            break;
    }
    kit_close();
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 1 || (argc == 2 && !strcmp(argv[1], "page")))
        return screen(argc == 2);
    if (argc == 2 && !strcmp(argv[1], "enter"))
        return enter();
    fputs("usage: bird-players [page|enter]\n", stderr);
    return 2;
}
