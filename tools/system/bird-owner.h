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
#define AS_MARK "/.as/"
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

/* SNES/.sd2/sfc/Shelf/Game.sfc is SNES/Shelf/Game.sfc wherever it lies, and
 * so is SNES/.as/snesna/Shelf/Game.sfc. True for the second card's. */
static bool plain_title(char *title)
{
    const char *const marks[] = { SECOND_MARK, AS_MARK };
    for (int i = 0; i < 2; i++) {
        char *mark = strstr(title, marks[i]), *rest;
        if (!mark || strchr(title, '/') != mark || !(rest = strchr(mark + strlen(marks[i]), '/')))
            continue;
        memmove(mark, rest, strlen(rest) + 1);
        return !i;
    }
    return false;
}

/* A folder that keeps its own name on the card ("megadrive", "Music") is listed
 * as MD/.as/megadrive/... For such a path, the folder itself and the place it is
 * shown at. 0: any other path, else how much of `to` is the games' or media's
 * own mount. */
static size_t alias_names(const char *path, char from[600], char to[600])
{
    size_t root = !strncmp(path, ROMS, sizeof(ROMS) - 1) ? sizeof(ROMS) - 1 :
                  !strncmp(path, MEDIA, sizeof(MEDIA) - 1) ? sizeof(MEDIA) - 1 : 0;
    const char *title = path + root, *mark;
    char name[256], *end;
    if (!root || !(mark = strstr(title, AS_MARK)) || strchr(title, '/') != mark ||
        (size_t)snprintf(name, sizeof(name), "%s", mark + sizeof(AS_MARK) - 1) >= sizeof(name) ||
        !(end = strchr(name, '/')))
        return 0;
    *end = 0;
    if (!*name || *name == '.' ||
        (size_t)snprintf(from, 600, "%.*s%s", (int)root, path, name) >= 600 ||
        (size_t)snprintf(to, 600, "%.*s%s%s", (int)(mark - path), path, AS_MARK, name) >= 600)
        return 0;
    return root;
}

/* Mount ROMS/megadrive where the list says it is, before anything opens it.
 * Two system calls once a start, none for any other game. */
static void alias_view(const char *path)
{
    char from[600], to[600];
    size_t root = alias_names(path, from, to);
    if (!root || !access(path, F_OK))
        return;
    /* The system's folder may not be there: each part in turn. */
    for (char *at = to + root; (at = strchr(at, '/')); at++) {
        *at = 0;
        mkdir(to, 0755);
        *at = '/';
    }
    mkdir(to, 0755);
    /* Read-only, or not at all: deleting the system's folder must never
     * reach into the one shown under it. */
    if (mount(from, to, NULL, MS_BIND, NULL))
        perror("Bird folder of another name");
    else if (mount(NULL, to, NULL, MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOATIME, NULL)) {
        perror("Bird folder of another name");
        umount2(to, MNT_DETACH);
    }
}

/* Computers, and the few engines that write beside the game. */
static bool writes_beside_itself(const char *title)
{
    static const char *const folders[] = { "AMIGA", "APPLE2", "ATARI800", "ATARIST", "C128", "C64",
        "CAVESTORY", "CPC", "DOS", "MSX", "ONSCRIPTER", "PC88", "PC98", "PET", "PLUS4", "VIC20",
        "X1", "X68000", "ZXS" };
    size_t n = strcspn(title, "/");
    for (size_t i = 0; i < sizeof(folders) / sizeof(*folders); i++)
        if (strlen(folders[i]) == n && !strncmp(folders[i], title, n))
            return true;
    return false;
}

/* A shown folder is read-only, so that deleting a system's folder never reaches
 * into it. A computer's game saves onto its own disk, so the process about to
 * become such a game gets a view of its own, in which that one folder can be
 * written. Everyone else keeps the read-only one, and no console pays for it. */
static void alias_write(const char *path)
{
    char from[600], to[600];
    if (strncmp(path, ROMS, sizeof(ROMS) - 1) || !writes_beside_itself(path + sizeof(ROMS) - 1) ||
        !alias_names(path, from, to))
        return;
    /* What is mounted later still arrives; nothing changed here leaves. */
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_SLAVE, NULL) ||
        mount(NULL, to, NULL, MS_REMOUNT | MS_BIND | MS_NOSUID | MS_NODEV | MS_NOATIME, NULL))
        perror("Bird folder of another name stays read-only");
}

/* A disc's list is the same text for many discs, so the first file it names
 * counts as well. In a .cue that is the name after FILE, and a TITLE may come
 * before it. A line of an .m3u may go on with |LABEL, and either may begin with
 * a byte order mark. before: as builds up to 22 read it, whose notes still count. */
static bool named_file(const char *path, const char *text, bool before, char *next, size_t size)
{
    const char *dot = strrchr(path, '.'), *leaf = strrchr(path, '/') + 1, *from = NULL;
    bool cue = dot && !strcasecmp(dot, ".cue"), m3u = dot && !strcasecmp(dot, ".m3u");
    size_t n = 0;
    if (before) {
        if (cue && (from = strchr(text, '"')))
            from++;
        for (const char *at = text; m3u && at; at++) {
            if (*at == '#' ? !(at = strchr(at, '\n')) : *at != '\r' && *at != '\n') {
                from = at;
                break;
            }
        }
        n = from ? strcspn(from, "\"\r\n") : 0;
    } else if (cue || m3u) {
        if (!strncmp(text, "\xef\xbb\xbf", 3))
            text += 3;
        for (const char *line = text; *line && !n; line += strcspn(line, "\r\n"), line += strspn(line, "\r\n")) {
            from = line;
            if (m3u) {
                n = *line == '#' ? 0 : strcspn(line, "|\r\n");
                continue;
            }
            from += strspn(from, " \t");
            if (strncasecmp(from, "FILE", 4) || !strspn(from + 4, " \t"))
                continue;
            from += 4 + strspn(from + 4, " \t");
            n = *from == '"' ? strcspn(++from, "\"\r\n") : strcspn(from, " \t\r\n");
        }
    }
    if (!n || *from == '/' || (size_t)snprintf(next, size, "%.*s%.*s", (int)(leaf - path), path, (int)n, from) >= size)
        return false;
    if (before)
        return true;
    for (char *at = next + (leaf - path); (at = strchr(at, '\\')); )
        *at = '/';
    /* The emulators take NAME.bin beside a list whose own file is not there (run-content.sh). */
    static const char *const beside_it[] = { "bin", "img", "iso" };
    char other[4096];
    for (size_t i = 0; access(next, F_OK) && errno == ENOENT && i < 3; i++) {
        snprintf(other, sizeof(other), "%.*s.%s", (int)(dot - path), path, beside_it[i]);
        if (!access(other, F_OK) && strlen(other) < size)
            strcpy(next, other);
    }
    return true;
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
static uint64_t game_facts(const char *path, bool before, bool *part)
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
        if (!named_file(now, text, before, next, sizeof(next)))
            break;
        strcpy(now, next);
    }
    return mark > NOBODY ? mark : NOBODY + 1;
}

/* Every start that can't be made has a reason, and the person sees that one (tell). */
enum why {
    WHY_NONE, WHY_ROOM, WHY_WRITE, WHY_GAME, WHY_PART, WHY_TWO, WHY_PLAYER, WHY_NAME, WHY_CARRY,
    WHY_READ, WHY_WHOSE, WHY_OLDER, WHY_VERSION     /* and these ask */
};
static enum why refused;
/* What the person said yes to at this start, a bit for each reason: a yes to one question answers no other. */
static unsigned agreed;
#define SAID_YES(why) (agreed >> (why) & 1)
/* Is it a new version of the game that was here? 0 not asked, 1 yes, 2 no. */
static int new_version;

static bool no(enum why why)
{
    if (!refused)
        refused = why;
    return false;
}

static bool not_written(int why)
{
    return no(!why || why == ENOSPC || why == EDQUOT ? WHY_ROOM : WHY_WRITE);
}

static bool not_copied(void)
{
    return adopting.trouble > 0 ? not_written(adopting.trouble) : no(WHY_READ);
}

/* A start straight into a game (launcher/bird-straight.h) keeps a picture up with no
 * menu behind it. So the game has this long to reach its emulator. Then our own TERM
 * ends the waits that watch for one, and the menu comes. Never KILL: saves are settled
 * on the way. Time a screen waits on the person (shown) doesn't count. */
#ifndef LIMIT_SECONDS
#define LIMIT_SECONDS 10
#endif
static timer_t limit_timer;
static struct itimerspec limit_left;
static bool limit_on, limit_ran_out;

/* Whether this game is the one a black start goes into: no menu was drawn for it. The
 * mark is taken away as it is read. Every later menu removes the first-frame mark when
 * it leaves for a game, so a mark left here would give each of those games the limit. */
static bool limit_wanted(void)
{
    bool black = !unlink(BIRD_RUN "/bird-black-ready");
    return black && access(BIRD_RUN "/bird-first-frame-ready", F_OK);
}

/* Only with the signals held back and watched (own_signals). */
static void limit_start(void)
{
    struct sigevent event = { .sigev_notify = SIGEV_SIGNAL, .sigev_signo = SIGTERM };
    struct itimerspec when = { .it_value.tv_sec = LIMIT_SECONDS };
    limit_on = !timer_create(CLOCK_MONOTONIC, &event, &limit_timer);
    if (limit_on && timer_settime(limit_timer, 0, &when, NULL))
        limit_on = timer_delete(limit_timer) != 0;
}

static void limit_hold(void)
{
    if (limit_on)
        timer_settime(limit_timer, 0, &(struct itimerspec){0}, &limit_left);
}

static void limit_go(void)
{
    if (limit_on)
        timer_settime(limit_timer, 0, &limit_left, NULL);
}

static void limit_stop(void)
{
    struct itimerspec left;
    if (!limit_on)
        return;
    limit_ran_out = !timer_gettime(limit_timer, &left) && !left.it_value.tv_sec && !left.it_value.tv_nsec;
    timer_delete(limit_timer);
    limit_on = false;
}

/* Waits for a screen. TURNED_OFF: the handheld is turned off meanwhile. This process
 * holds its signals back, so it passes them on. -1: the screen could not run. */
#define TURNED_OFF (-2)
static int shown(pid_t pid, int signals)
{
    int fd = pid > 0 ? pidfd_open(pid, 0) : -1, status = 0;
    struct pollfd p[] = { { .fd = fd, .events = POLLIN }, { .fd = signals, .events = POLLIN } };
    struct signalfd_siginfo info;
    bool leave = false;
    limit_hold();
    while (fd >= 0 && (poll(p, 2, -1) < 0 ? errno == EINTR : !p[0].revents))
        if (p[1].revents && read(signals, &info, sizeof(info)) == sizeof(info)) {
            leave = true;
            pidfd_send_signal(fd, SIGTERM, NULL, 0);
        }
    if (fd >= 0)
        close(fd);
    bool ended = pid > 0 && waitpid(pid, &status, 0) == pid && WIFEXITED(status);
    limit_go();
    return leave ? TURNED_OFF : ended ? WEXITSTATUS(status) : -1;
}

#ifndef ASK
#define ASK "/usr/bin/bird-ask"
#endif

/* Why the game does not start. True: the person found a way, so try again. */
static bool tell(int signals)
{
    static const char *const say[][2] = {
        [WHY_NONE] = { "THE SAVES COULD NOT BE SETTLED", "NOTHING WAS CHANGED. TRY AGAIN." },
        [WHY_ROOM] = { "NO ROOM FOR A COPY", "SAVES HAVE TO BE COPIED BEFORE THIS GAME STARTS, AND\n"
            "THE SD CARD IS TOO FULL FOR THAT.\nMAKE ROOM ON IT AND TRY AGAIN.\n\nTHE GAME IS FINE, AND NO SAVE WAS CHANGED." },
        [WHY_WRITE] = { "THE CARD CAN'T BE WRITTEN", "SAVES HAVE TO BE COPIED BEFORE THIS GAME STARTS, AND\n"
            "THE SD CARD DID NOT TAKE THE COPY.\n\nTHE GAME IS FINE, AND NO SAVE WAS CHANGED." },
        [WHY_GAME] = { "THE GAME CAN'T BE READ", "THE SD CARD DID NOT GIVE ALL OF THE GAME'S FILE.\n\nNO SAVE WAS CHANGED." },
        [WHY_PART] = { "A FILE OF THIS GAME IS MISSING", "ITS LIST NAMES A FILE THAT IS NOT ON THE CARD.\n"
            "SAVES OF THIS NAME MAY BE ANOTHER GAME'S, AND ONLY\nTHE WHOLE GAME CAN SHOW THAT.\n\nNO SAVE WAS CHANGED." },
        [WHY_TWO] = { "TWO SAVES OF THIS GAME", "ONE IS IN ROMS/NDS AND ANOTHER IN DRASTIC'S OWN\n"
            "FOLDER. MOVE ONE OF THEM AWAY ON A COMPUTER.\n\nNO SAVE WAS CHANGED." },
        [WHY_PLAYER] = { "WHO IS PLAYING?", "CHOOSE IN SETTINGS > PROFILES. THE SAVES OF THIS\nGAME ARE NOT TOUCHED BEFORE THAT." },
        [WHY_NAME] = { "THE NAME IS TOO LONG", "THE SAVES OF THIS GAME CAN'T GET A NAME OF THEIR\nOWN. GIVE THE GAME A SHORTER NAME." },
        [WHY_CARRY] = { "COULDN'T CHECK YOUR SAVES", "YOU LAST PLAYED THIS GAME WITH ANOTHER EMULATOR,\n"
            "AND ITS SAVES COULDN'T BE CHECKED.\n\nNO SAVE WAS CHANGED. TRY AGAIN, OR SWITCH BACK\nTO THE OTHER EMULATOR." },
        [WHY_READ] = { "OLD SAVES CAN'T BE READ", "SAVES OF THIS NAME ARE DAMAGED OR THE SD CARD DOES\n"
            "NOT GIVE THEM BACK.\n\nNO SAVE WAS CHANGED." },
        [WHY_WHOSE] = { "WHOSE SAVES ARE THESE?", "ANOTHER GAME HAS THIS NAME, AND THE SD CARD DOES\n"
            "NOT SAY WHOSE THE SAVES ARE.\n\nNO SAVE WAS CHANGED." },
        [WHY_OLDER] = { "OLDER SAVES CAN'T BE READ", "THE SD CARD DOES NOT GIVE BACK YOUR SAVES FROM AN\n"
            "EARLIER VERSION.\n\nNO SAVE WAS CHANGED. TRY AGAIN." },
        [WHY_VERSION] = { "A NEW VERSION?", "ANOTHER FILE OF THIS NAME WAS HERE BEFORE. THE\n"
            "QUESTION ABOUT ITS SAVES COULD NOT BE SHOWN.\n\nNO SAVE WAS CHANGED." },
    };
    static const char *const ask[][4] = {
        [WHY_READ] = { "OLD SAVES CAN'T BE READ", "There are old saves under this game's name that the SD card doesn't give back. "
            "The game can start without them. They stay on the card.", "START WITHOUT THEM", "BACK" },
        [WHY_WHOSE] = { "WHOSE SAVES ARE THESE?", "Another game has this name, and the SD card doesn't say whose the saves are. "
            "This game can start with a copy of them. The saves themselves are kept as they are.", "START WITH A COPY", "BACK" },
        [WHY_OLDER] = { "OLDER SAVES CAN'T BE READ", "The SD card doesn't give back your saves from an earlier version. "
            "You can play without them. They stay on the card.", "START WITHOUT THEM", "BACK" },
        [WHY_VERSION] = { "A NEW VERSION OF THE GAME?", "Another file of this name was here before, and it has saves of its own. "
            "Is this a newer version of the same game? Either way those saves are kept.", "YES, USE THEM", "NO" },
    };
    enum why why = refused;
    printf("Bird saves not settled reason=%d\n", why);
    if (why >= WHY_READ && !(why == WHY_VERSION ? new_version != 0 : SAID_YES(why))) {
        int said = shown(spawn((char *const[]){ ASK, "confirm", (char *)ask[why][0], (char *)ask[why][1],
                                                (char *)ask[why][2], (char *)ask[why][3], NULL }), signals);
        if (why == WHY_VERSION && (said == 0 || said == 1)) {
            new_version = said + 1;
            return true;
        }
        if (said == 0) {
            agreed |= 1u << why;
            return true;
        }
        if (said == 1 || said == TURNED_OFF)
            return false;
    }
    shown(spawn((char *const[]){ PART_SCREEN, "--notice", (char *)say[why][0], (char *)say[why][1], NULL }), signals);
    return false;
}

static uint64_t game_mark(const char *path)
{
    bool part;
    uint64_t mark = game_facts(path, false, &part);
    return part ? 0 : mark;
}

/* when: the time the note gets, or 0 for now. game: where the note's game lies, or NULL. */
static bool note_at(const char *note, uint64_t mark, int64_t when, const char *game)
{
    char dir[1200], text[1100];
    snprintf(dir, sizeof(dir), "%s", note);
    *strrchr(dir, '/') = 0;
    struct timespec t = { when / 1000000000, when % 1000000000 };
    int n = snprintf(text, sizeof(text), "%016llx\n%s%s", (unsigned long long)mark, game ? game : "", game ? "\n" : "");
    errno = 0;
    int fd = folders(dir) ? open(STAGED_NAME, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644) : -1;
    bool ok = fd >= 0 && write(fd, text, n) == n && (!when || !futimens(fd, (struct timespec[]){ t, t })) && !fsync(fd);
    int why = errno;
    if (fd >= 0 && close(fd) && ok) {
        ok = false;
        why = errno;
    }
    if (ok && !rename(STAGED_NAME, note))
        return sync_parent(note) || not_written(errno);
    why = ok ? errno : why;
    unlink(STAGED_NAME);
    return not_written(why);
}

static bool note_owner(const char *note, uint64_t mark)
{
    return note_at(note, mark, 0, NULL);
}

/* Only "no such file" means that there is none. After any other error nobody
 * knows, and everything stays as it is. */
static bool absent(void)
{
    return bird_no_such(errno);
}

/* The note under this name, 0 without one, and damaged when its bytes are no note
 * or can't be read. False when nobody knows if there is one, unless the person has agreed.
 * *when is its time, game (1024 bytes) where its game lies. */
static bool note_read(const char *note, uint64_t damaged, uint64_t *mark, int64_t *when, char *game)
{
    char text[1100];
    size_t used = 0;
    ssize_t n = -1;
    unsigned long long found = 0;
    struct stat st = { 0 };
    *mark = 0;
    if (game)
        *game = 0;
    int fd = open(note, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0 && absent())
        return true;
    if (fd < 0 && !SAID_YES(WHY_WHOSE))
        return no(WHY_WHOSE);
    if (fd >= 0) {
        fstat(fd, &st);
        while (used < sizeof(text) - 1 && (n = read(fd, text + used, sizeof(text) - 1 - used)) > 0)
            used += n;
        close(fd);
    }
    text[used] = 0;
    bool whole = !n && used >= 17 && text[16] == '\n' && text[used - 1] == '\n' && sscanf(text, "%16llx", &found) == 1 && found;
    /* An owner that can't be read just now is not a name without an owner. */
    if (n && damaged == NOBODY && !SAID_YES(WHY_WHOSE))
        return no(WHY_WHOSE);
    *mark = whole ? found : damaged;
    if (when)
        *when = changed(&st);
    if (whole && game)
        snprintf(game, 1024, "%.*s", used > 17 ? (int)strcspn(text + 17, "\n") : 0, text + 17);
    return true;
}

/* The library index lists such names here before the menu shows the games, with a
 * line for each file that has the name. */
#define SAME_NAME DATA "/Bird/library/same-name/"

/* A save file, or a game's folder of them. What is already there stays, or is set aside to renew it. */
static bool copy_saves(const char *from, const char *to)
{
    struct stat st;
    adopting.failed = false;
    adopting.replace = adopting.renew;
    adopting.trouble = 0;
    if (lstat(from, &st))
        return absent() || went_wrong(UNREADABLE);
    if (S_ISREG(st.st_mode))
        return !st.st_size || too_new(&st, to) || place(from, to, adopting.renew);
    adopting.from = from;
    adopting.to = to;
    each(from, bring, 0);
    return !adopting.failed;
}

enum { SAVES, STATES };

/* The saves or states of this name with this tag, before the game gets one of its own.
 * For DS a file and the start of a name: DraStic's slots are NAME_0.dss and so on. */
static bool place_of(const struct game *g, const char *title, const char *tag, int kind, char *path, size_t size)
{
    char player[PLAYER_ID + 1], usual[256], folder[300];
    int stem = strlen(title) - 8;
    if (g->app != DS)
        return (size_t)snprintf(path, size, "%s%s", kind ? g->states : g->saves, tag) < 1024 || no(WHY_NAME);
    if (!ds_player(player))
        return no(WHY_PLAYER);
    if (*player)
        snprintf(usual, sizeof(usual), DATA "/Bird/players/%s/%s", player, kind ? "savestates/nds" : "nds");
    else
        snprintf(usual, sizeof(usual), DATA "/ROMS/%s", kind ? "savestates/nds" : "NDS");
    if (!ds_folder(player, kind ? "savestates" : "backup", usual, kind ? NULL : title + 4, folder, sizeof(folder)))
        return no(errno == EEXIST ? WHY_TWO : WHY_READ);
    return (size_t)snprintf(path, size, "%s/%.*s%s%s", folder, stem, title + 4, tag, kind ? "" : ".dsv") < size || no(WHY_NAME);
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
    bool unread = false;
    adopting.trouble = 0;
    snprintf(dir, sizeof(dir), "%.*s", (int)(stem - 1 - from), from);
    DIR *d = opendir(dir);
    if (!d)
        return absent() ? 0 : -1;
    while (count >= 0 && (e = bird_next(d, &unread))) {
        const char *rest = e->d_name + n;
        if (strncmp(e->d_name, stem, n) || strcmp(rest + (*rest == '_' ? 1 + strspn(rest + 1, "0123456789") : 0), ".dss"))
            continue;
        count++;
        if (to && ((size_t)snprintf(a, sizeof(a), "%s%s", from, rest) >= sizeof(a) ||
                   (size_t)snprintf(b, sizeof(b), "%s%s", to, rest) >= sizeof(b) || lstat(a, &st) ||
                   (S_ISREG(st.st_mode) && st.st_size && !too_new(&st, b) && !place(a, b, adopting.renew))))
            count = -1;
    }
    if (unread)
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
    adopting.trouble = 0;
    bool ok = folders(to) || went_wrong(errno);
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
    each(path, weigh, 0);
    if (adopting.failed)
        return -1;
    return adopting.seen != 0;
}

/* What was done for this name and tag with one emulator, as each has saves of its own.
 * Up to build 22 a note without the emulator said it for all of them. */
static bool done_note(const struct game *g, const char *title, const char *tag, char *note, size_t size)
{
    return (size_t)snprintf(note, size, OWNERS ".emulators/%s/%s%s", g->app == DS ? "nds" : g->tuple->saves, title, tag) < size ||
           no(WHY_NAME);
}

#define DONE 1
#define DUE 2       /* begun: a copy that was cut off goes on */
#define PARTLY 3    /* some of the old saves were written over before they could be copied */

static void make_tag(char tag[12], uint64_t mark)
{
    snprintf(tag, 12, "@%08x", (unsigned)(mark ^ mark >> 32));
}

/* Has this game a place of its own already? */
static bool placed(const struct game *g, const char *title, const char *tag)
{
    char note[1200];
    snprintf(note, sizeof(note), OWNERS "%s%s", title, tag);
    return !access(note, F_OK) || (done_note(g, title, tag, note, sizeof(note)) && !access(note, F_OK));
}

/* The other place of this name whose game was the last one at this path, so this file
 * took that one's place: a newer version of it. 0 none, 1 found, -1 nobody knows: is it the
 * one found, or, with none found, is there one? */
static int last_here(const struct game *g, const char *title, const char *tag, const char *path, char found[12])
{
    char dir[1200], note[1500], game[1024], text[8192], other[12], file[sizeof(ROMS) + sizeof(text)];
    uint64_t mark;
    struct dirent *e;
    if (!done_note(g, title, "", dir, sizeof(dir)))
        return -1;
    char *leaf = strrchr(dir, '/');
    *leaf++ = 0;
    size_t n = strlen(leaf);
    DIR *d = opendir(dir);
    bool unsure = !d && !absent();
    *found = 0;
    while (d && !*found && (e = bird_next(d, &unsure))) {
        const char *end = e->d_name + n;
        if (strncmp(e->d_name, leaf, n) || *end != '@' || strlen(end) != 9 || strspn(end + 1, "0123456789abcdef") != 8 ||
            !strcmp(end, tag))
            continue;
        snprintf(note, sizeof(note), "%s/%s", dir, e->d_name);
        enum why before = refused;
        if (!note_read(note, DUE, &mark, NULL, game))
            unsure = true;
        else if (!strcasecmp(game, path))
            strcpy(found, end);
        refused = before;       /* another place's note is not this start's trouble */
    }
    if (d)
        closedir(d);
    if (!*found)
        return unsure ? -1 : 0;
    if (g->app != DS)
        return 1;
    /* A DS game keeps its name in another folder. If its file is there now, this one is another game. */
    snprintf(note, sizeof(note), SAME_NAME "%s", title);
    ssize_t size = load(note, text, sizeof(text));
    int result = 1;
    for (char *line = text, *next; size > 0 && *line; line = next) {
        next = line + strcspn(line, "\n");
        if (*next)
            *next++ = 0;
        snprintf(file, sizeof(file), ROMS "%s", line);
        if (!strcasecmp(line, path) || gone(file))
            continue;
        if (!(mark = game_mark(file))) {
            result = -1;
            continue;
        }
        make_tag(other, mark);
        if (strcmp(other, found))
            continue;
        if (done_note(g, title, found, note, sizeof(note)))
            note_at(note, DONE, 0, line);
        *found = 0;     /* its path is right now, and stays */
        return 0;
    }
    return result;
}

/* The place is ready, and its note says which game lies at path. One path is in one
 * note at most, that of the game played there last, so last's note loses it first. */
static bool settled(const struct game *g, const char *title, const char *note, const char *last, const char *path)
{
    char other[1200];
    return (!*last || (done_note(g, title, last, other, sizeof(other)) && note_owner(other, DONE))) &&
           note_at(note, DONE, 0, path);
}

/* A copy that did not work. True: the person starts without what can't be read. */
static bool unread(void)
{
    return SAID_YES(WHY_READ) && !refused && adopting.trouble <= 0;
}

/* The first start in a place of its own. A cut only repeats it. path: where the game
 * lies on the first card, or NULL. */
static bool own_place(const struct game *g, const char *title, const char *tag, const char *from_tag, const char *path, bool part)
{
    char note[1200], old_note[1100], own[4096], game[1024], last[12] = "";
    uint64_t done, old;
    if (!done_note(g, title, tag, note, sizeof(note)))
        return false;
    if ((size_t)snprintf(old_note, sizeof(old_note), OWNERS "%s%s", title, tag) >= 1024)
        return no(WHY_NAME);
    if (!note_read(note, DUE, &done, NULL, game))
        return false;
    if (done == DONE && (!path || !strcasecmp(game, path)))
        return true;
    int here = path ? last_here(g, title, tag, path, last) : 0;
    if (done == DONE) {
        /* Another file was here meanwhile, or this one was moved. Not worth a start that fails. */
        if (here >= 0 || *last)
            settled(g, title, note, last, path);
        refused = WHY_NONE;
        return true;
    }
    if (!note_read(old_note, DONE, &old, NULL, NULL))
        return false;
    if (part && !done && !old)
        return no(WHY_PART);
    if (old && !done) {
        /* The old note may be about this emulator, or about another one, whose saves were the only ones
         * copied. A place that can't be read is this game's own, and the emulator's to report. */
        if (!place_of(g, title, tag, SAVES, own, sizeof(own)))
            return false;
        if (holds(own))
            return settled(g, title, note, last, path);
        if (!note_owner(note, DUE))
            return false;
    }
    if (here < 0 && !*last && !SAID_YES(WHY_WHOSE))
        return no(WHY_WHOSE);
    if (here < 0 && *last && !new_version)
        return no(WHY_VERSION);
    if (here > 0 || (*last && new_version == 1))
        from_tag = last;
    adopting.before = 0;
    adopting.renew = false;
    if (!copy_place(g, title, from_tag, tag, SAVES) && !unread())
        return not_copied();
    if (path && g->app == DS && !copy_place(g, title, from_tag, tag, STATES) && !unread())
        return not_copied();
    return settled(g, title, note, last, path);
}

static int64_t weighed;

static void add_size(const char *path, const struct stat *st)
{
    (void)path;
    weighed += st->st_size;
}

/* Is there room for a copy of the states? DS slots are few, and are not counted. */
static bool room_for(const char *states)
{
    struct statfs fs;
    weighed = 0;
    each(states, add_size, 0);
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

static bool anything_held(const struct game *g, const char *title)
{
    char path[4096];
    for (int kind = SAVES; kind <= STATES; kind++)
        if (!place_of(g, title, "", kind, path, sizeof(path)) || (g->app == DS && kind ? slots(path, NULL) : holds(path)))
            return true;
    return others_hold(g, title);
}

/* tag stays empty, or becomes what this game adds to the name. Called with
 * the lock. title is the name its saves go by. *claim becomes this game's mark
 * when it takes the name and nobody can say whose the saves there are: the
 * caller writes it down, after the note that they are to be copied. *part: a file is
 * missing, so this game may use the place it has and gets no new one. */
static bool owner_tag(const struct game *g, const char *title, bool second, char tag[12], uint64_t *claim,
                      uint64_t *owner, bool *part)
{
    char note[1100], first[4096], old_tag[12];
    bool by_name = g->app == DS, old_part;
    uint64_t mine, before;
    if ((size_t)snprintf(note, sizeof(note), OWNERS "%s", title) >= 1024)
        return no(WHY_NAME);
    *part = false;
    if (!note_read(note, NOBODY, owner, NULL, NULL) || (SAID_YES(WHY_WHOSE) && *owner == NOBODY && !note_owner(note, NOBODY)))
        return false;
    if (!*owner && by_name) {
        snprintf(first, sizeof(first), SAME_NAME "%s", title);
        bool listed = !access(first, F_OK);
        if (!listed && !absent()) {
            if (!SAID_YES(WHY_WHOSE))
                return no(WHY_WHOSE);
            listed = true;
        }
        if (listed && !note_owner(note, *owner = NOBODY))
            return false;
    }
    if (!*owner && !second)
        return true;
    if (!(mine = game_facts(g->path, false, part)))
        return no(WHY_GAME);
    if (!*owner) {
        /* One of this name on the first card has the older claim. The list
         * leaves out a DS game that shares its name with one there. */
        snprintf(first, sizeof(first), DATA "/ROMS/%s", title);
        if (by_name || gone(first)) {
            /* Half a game takes no name. Where nothing is saved it can do no harm,
             * and the emulator says what is missing. */
            if (*part)
                return !anything_held(g, title) || no(WHY_PART);
            *claim = mine;
            return true;
        }
        if (*part)
            return no(WHY_PART);
        if (!(*owner = game_mark(first))) {
            if (!SAID_YES(WHY_WHOSE))
                return no(WHY_WHOSE);
            *owner = NOBODY;
        }
        if (!note_owner(note, *owner))
            return false;
    }
    if (*owner == mine)
        return true;
    make_tag(tag, mine);
    /* As a build before 23 read a disc's list. Its notes and places still count. */
    const char *dot = strrchr(g->path, '.');
    if (!dot || (strcasecmp(dot, ".cue") && strcasecmp(dot, ".m3u")) || !(before = game_facts(g->path, true, &old_part)) ||
        before == mine)
        return true;
    make_tag(old_tag, before);
    if (*owner == before) {
        *tag = 0;
        if (!*part && !note_owner(note, mine))
            refused = WHY_NONE;     /* the old one counts as well */
    } else if (!placed(g, title, tag) && placed(g, title, old_tag))
        strcpy(tag, old_tag);
    return true;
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
static bool keep_was(const struct game *g, const char *title, const char *was, uint64_t claim, uint64_t *taken)
{
    char owner[1100], note[1200], from[2][4096];
    uint64_t due, done;
    int64_t since = 0;
    snprintf(owner, sizeof(owner), OWNERS "%s", title);
    if (!done_note(g, title, "@was", note, sizeof(note)) || !note_read(was, DUE, &due, &since, NULL) ||
        !note_read(note, DUE, &done, NULL, NULL))
        return false;
    if (!claim && (done == DONE || done == PARTLY))
        return true;
    if (!place_of(g, title, "", SAVES, from[0], sizeof(from[0])) || !place_of(g, title, "", STATES, from[1], sizeof(from[1])))
        return false;
    /* What can't be read counts as there, and the copy finds out. */
    int saves = holds(from[0]), states = g->app == DS ? slots(from[1], NULL) : holds(from[1]);
    if (!saves && !states) {      /* nothing to keep with this emulator */
        if (claim && !due && !others_hold(g, title))
            return note_owner(owner, claim);
        return ((due && !claim) || note_owner(was, DONE)) && note_owner(note, DONE) && (!claim || note_owner(owner, claim));
    }
    int lock = one_at_a_time(BIRD_RUN "/save-was.lock");
    if (lock < 0)
        return no(WHY_WRITE);
    bool ok = note_read(note, DUE, &done, NULL, NULL) && note_read(was, DUE, &due, &since, NULL);
    if (ok && !claim && (done == DONE || done == PARTLY)) {
        close(lock);        /* the copy before this one has done it */
        return true;
    }
    if (ok && claim && states && g->app != DS && !room_for(from[1]))
        ok = no(WHY_ROOM);
    /* Whoever takes the name copies what lies there now. A start that was cut may have done so
     * already, and the older game was played since. */
    ok = ok && ((due && !claim) || (note_owner(was, DUE) && note_read(was, DUE, &due, &since, NULL)));
    if (!ok) {
        close(lock);
        return false;
    }
    adopting.before = claim ? 0 : since;
    adopting.left_out = false;
    adopting.renew = claim;
    /* A name that is this game's already: a file nobody can read and that is older than the note
     * makes room for the game's own, and keeps its bytes beside it. Nothing else moves. */
    adopting.aside = !claim && SAID_YES(WHY_READ);
    beside = true;
    bool kept = copy_place(g, title, "", "@was", SAVES);
    beside = adopting.aside = false;
    if (!kept && !unread()) {
        close(lock);
        return not_copied();
    }
    if (!kept && claim) {
        /* The person starts without them. The name goes to nobody, so nothing writes there. */
        close(lock);
        return note_owner(owner, *taken = NOBODY);
    }
    if (!kept)
        adopting.left_out = true;       /* a folder that can't be read, so it stays where it is */
    if (claim && !note_owner(owner, claim)) {
        close(lock);
        return false;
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
        note_at(was, DONE, since, NULL);
    if (!pid)
        _exit(0);
    beside = false;
    close(lock);
    return true;
}

static bool settle_saves(struct game *g)
{
    char title[1024], tag[12] = "", from[4096], to[4096], link[600];
    if (g->app != RETROARCH && g->app != DS)
        return true;
    /* As long as a save folder may be, with room for ".dsv". */
    if ((size_t)snprintf(title, sizeof(title) - 4, "%s", g->path + sizeof(ROMS) - 1) >= sizeof(title) - 4)
        return no(WHY_NAME);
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
        if (!absent()) {
            if (!SAID_YES(WHY_WHOSE))
                return no(WHY_WHOSE);
        } else if (g->app != DS) {
            return true;
        } else {
            snprintf(from, sizeof(from), SAME_NAME "%s", title);
            if (access(from, F_OK) && absent())
                return true;
        }
    }
    int lock = adopt_lock();
    if (lock < 0)
        return no(WHY_WRITE);
    bool part = false, ok = owner_tag(g, title, second, tag, &claim, &owner, &part);
    char was[1100];
    snprintf(from, sizeof(from), OWNERS "%s", title);
    if (ok && (size_t)snprintf(was, sizeof(was), OWNERS "%s@was", title) >= 1024)
        ok = !claim || note_owner(from, claim);     /* no room for a copy's name */
    else if (ok && (ok = note_read(was, DUE, &due, NULL, NULL)) && (claim || due) && owner != NOBODY) {
        if (*tag) {
            /* It writes nothing under the name, so a copy that fails is not its trouble. */
            unsigned said = agreed;
            agreed = 0;
            keep_was(g, title, was, 0, &owner);
            refused = WHY_NONE;
            agreed = said;
        } else if ((ok = keep_was(g, title, was, claim, &owner)) && claim && owner == NOBODY)
            make_tag(tag, claim);
    }
    if (ok && *tag) {
        /* A game back on the first card finds what lay under the name before another one took it. */
        const char *old = "";
        if (!second && due && owner != NOBODY && place_of(g, title, "@was", SAVES, to, sizeof(to)) && holds(to))
            old = "@was";
        /* Where the file really lies, as the library index writes it down. */
        const char *lies = strstr(g->path, AS_MARK);
        lies = lies ? lies + sizeof(AS_MARK) - 1 : g->path + sizeof(ROMS) - 1;
        ok = own_place(g, title, tag, old, second ? NULL : lies, part);
    }
    if (ok && *tag && g->app == DS) {
        size_t n = strlen(title) - 4;
        const char *dot = strrchr(g->path, '.');
        mkdir(OWNER_LINKS, 0755);
        if ((size_t)snprintf(link, sizeof(link), OWNER_LINKS "/%.*s%s%s", (int)n - 4, title + 4, tag, dot ? dot : "") >= sizeof(link))
            ok = no(WHY_NAME);
        else if ((unlink(link) && errno != ENOENT) || symlink(g->path, link))
            ok = no(WHY_WRITE);
        else
            strcpy(g->path, link);
    } else if (ok && *tag) {
        ok = (strlen(g->saves) + strlen(tag) < 1024 && strlen(g->states) + strlen(tag) < 1024) || no(WHY_NAME);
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

/* Before a game starts, once its older saves are in place. False: the person has
 * been told why, or chose to go back. No lock is held while a screen is up. */
static bool owned_saves(struct game *g)
{
    agreed = 0;
    new_version = 0;
    do {
        refused = WHY_NONE;
        if (settle_saves(g))
            return true;
    } while (tell(g->signals));
    return false;
}

/* The saves of older builds were not brought over. True: start without them. */
static bool without_older(int signals)
{
    agreed = 0;
    refused = WHY_NONE;
    if (adopting.trouble > 0)
        not_copied();
    else
        no(WHY_OLDER);
    return tell(signals);
}

static bool game_at(struct game *g, const char *path)
{
    size_t n = strlen(path);
    if (n < sizeof(ROMS) || n >= sizeof(g->path) || strncmp(path, ROMS, sizeof(ROMS) - 1))
        return false;
    strcpy(g->path, path);
    n = strcspn(path + sizeof(ROMS) - 1, "/");
    for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
        if (strlen(tuples[i].folder) == n && !strncmp(tuples[i].folder, path + sizeof(ROMS) - 1, n))
            g->tuple = &tuples[i];
    if (!g->tuple)
        return false;
    g->app = !strcmp(g->tuple->program, "retroarch") ? RETROARCH : !strcmp(g->tuple->program, "drastic") ? DS : PSP;
    g->signals = -1;
    return true;
}

/* The title and the file, one line each, for run-content.sh. */
static int print_owner(const char *path)
{
    static struct game g;
    if (!game_at(&g, path))
        return 1;
    alias_view(g.path);
    apply_choice(&g);
    int out = dup(1);
    if (out < 0 || dup2(2, 1) < 0 || !save_paths(&g))
        return 1;
    if (!owned_saves(&g))
        return TOLD;
    fflush(stdout);
    return dprintf(out, "%s\n%s\n", g.saves + sizeof(DATA "/Saves/") + strlen(g.tuple->saves), g.path) < 0;
}

/* For other_saves.py, which found an old save of a game on the second card: may it lie under the
 * game's own name? 0: yes, and the name is this game's from now on, as after its first
 * start. OTHERS_NAME: another game has it, or nobody can say whose the saves there are.
 * Shows no screen, as nobody asked for anything. */
#define OTHERS_NAME 3
static int claim_title(const char *path)
{
    static struct game g;
    char title[1024], leaf[1024], note[1100], first[4096], folder[4400] = "";
    uint64_t mine, owner;
    bool part, yes;
    struct stat a, b;
    if (!game_at(&g, path) || (g.app != RETROARCH && g.app != DS) || !save_paths(&g) ||
        (size_t)snprintf(title, sizeof(title) - 4, "%s", path + sizeof(ROMS) - 1) >= sizeof(title) - 4 || !plain_title(title))
        return 1;
    if (g.app == DS) {
        snprintf(leaf, sizeof(leaf), "%s", strrchr(title, '/') + 1);
        if (strrchr(leaf, '.'))
            *strrchr(leaf, '.') = 0;
        if ((size_t)snprintf(title, sizeof(title), "NDS/%s.dsv", leaf) >= sizeof(title) ||
            !ds_folder("", "backup", ROMS "NDS", strchr(title, '/') + 1, folder, sizeof(folder)))
            return OTHERS_NAME;
        /* An old card's saves in DraStic's own folder: not a place to add to. */
        if (stat(folder, &a) || stat(ROMS "NDS", &b) || a.st_dev != b.st_dev || a.st_ino != b.st_ino)
            return OTHERS_NAME;
        snprintf(first, sizeof(first), SAME_NAME "%s", title);
        if (!access(first, F_OK) || !absent())
            return OTHERS_NAME;
    }
    if ((size_t)snprintf(note, sizeof(note), OWNERS "%s", title) >= sizeof(note) || !(mine = game_facts(g.path, false, &part)) || part)
        return 1;
    int lock = adopt_lock();
    if (lock < 0)
        return 1;
    snprintf(first, sizeof(first), DATA "/ROMS/%s", title);
    if (!note_read(note, NOBODY, &owner, NULL, NULL))
        yes = false;
    else if (owner)
        yes = owner == mine;
    else if (g.app != DS && !gone(first))
        yes = game_mark(first) == mine;     /* the same game on both cards needs no note */
    else
        yes = !anything_held(&g, title) && note_owner(note, mine);
    close(lock);
    return yes ? 0 : OTHERS_NAME;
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
