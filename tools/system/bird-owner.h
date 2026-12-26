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

/* A folder that keeps its own name on the card (keep-layout) is listed as
 * MD/.as/megadrive/...: mount ROMS/megadrive there before anything opens it.
 * Two system calls once a start, none for any other game. */
static void alias_view(const char *path)
{
    const char *title = path + sizeof(ROMS) - 1, *mark;
    char name[256], from[600], to[600], *end;
    if (strncmp(path, ROMS, sizeof(ROMS) - 1) || !(mark = strstr(title, AS_MARK)) ||
        strchr(title, '/') != mark || !access(path, F_OK))
        return;
    if ((size_t)snprintf(name, sizeof(name), "%s", mark + sizeof(AS_MARK) - 1) >= sizeof(name) ||
        !(end = strchr(name, '/')))
        return;
    *end = 0;
    if (!*name || *name == '.' ||
        (size_t)snprintf(from, sizeof(from), ROMS "%s", name) >= sizeof(from) ||
        (size_t)snprintf(to, sizeof(to), ROMS "%.*s%s%s", (int)(mark - title), title, AS_MARK, name) >= sizeof(to))
        return;
    /* The system's folder may not be there: each part in turn. */
    for (char *at = to + sizeof(ROMS) - 1; (at = strchr(at, '/')); at++) {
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

/* A game's size and eight pieces of it, or 0 when it can't be read. */
static uint64_t game_mark(const char *path)
{
    char piece[PIECE + 1], text[PIECE + 1], next[4096], now[4096];
    uint64_t mark = 0xcbf29ce484222325;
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
            if ((ok = n >= 0)) {
                mark = mix(mark, piece, n);
                piece[n] = 0;
                if (!i)
                    memcpy(text, piece, n + 1);
            }
        }
        if (fd >= 0)
            close(fd);
        if (!ok)
            return depth && gone(now) && !access(path, R_OK) ? mark : 0;  /* the emulator says what is missing */
        if (!named_file(now, text, next, sizeof(next)))
            break;
        strcpy(now, next);
    }
    return mark ? mark : 1;
}

static bool note_owner(const char *note, uint64_t mark)
{
    char dir[1100], text[24];
    snprintf(dir, sizeof(dir), "%s", note);
    *strrchr(dir, '/') = 0;
    int n = snprintf(text, sizeof(text), "%016llx\n", (unsigned long long)mark);
    int fd = folders(dir) ? open(STAGED_NAME, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644) : -1;
    bool ok = fd >= 0 && write(fd, text, n) == n && !fsync(fd);
    if (fd >= 0 && close(fd))
        ok = false;
    return ok && !rename(STAGED_NAME, note) && sync_parent(note);
}

/* The note under this name, or 0 without one. */
static uint64_t owner_of(const char *note)
{
    char text[32];
    unsigned long long mark = 0;
    return load(note, text, sizeof(text)) == 17 && sscanf(text, "%16llx", &mark) == 1 ? mark : 0;
}

/* tag stays empty, or becomes what this game adds to the name. Called with
 * the lock. title is the name its saves go by. *claim becomes this game's mark
 * when it takes the name and nobody can say whose the saves there are: the
 * caller writes it down, after the note that they are to be copied. */
static bool owner_tag(const char *path, const char *title, bool second, bool by_name, char tag[12], uint64_t *claim)
{
    char note[1100], first[4096];
    if ((size_t)snprintf(note, sizeof(note), OWNERS "%s", title) >= 1024)
        return false;
    uint64_t owner = owner_of(note), mine;
    if (!owner && !second)
        return true;
    if (!(mine = game_mark(path)))
        return false;
    if (!owner) {
        /* One of this name on the first card has the older claim. The list
         * leaves out a DS game that shares its name with one there. */
        snprintf(first, sizeof(first), DATA "/ROMS/%s", title);
        if (by_name || gone(first)) {
            *claim = mine;
            return true;
        }
        if (!(owner = game_mark(first)) || !note_owner(note, owner))
            return false;
    }
    if (owner != mine)
        snprintf(tag, 12, "@%08x", (unsigned)(mine ^ mine >> 32));
    return true;
}

/* A save file, or a game's folder of them. What is already there stays. */
static bool copy_saves(const char *from, const char *to)
{
    struct stat st;
    adopting.failed = adopting.replace = false;
    if (lstat(from, &st))
        return errno == ENOENT;
    if (S_ISREG(st.st_mode))
        return !st.st_size || place(from, to, false);
    adopting.from = from;
    adopting.to = to;
    return !nftw(from, bring, ADOPT_DEPTH, FTW_PHYS) && !adopting.failed;
}

/* The first start in a place of its own. A cut only repeats it. */
static bool own_place(const char *title, const char *tag, const char *from, const char *to)
{
    char note[1100];
    if ((size_t)snprintf(note, sizeof(note), OWNERS "%s%s", title, tag) >= 1024)
        return false;
    return owner_of(note) || (copy_saves(from, to) && note_owner(note, 1));
}

#define WAS_DUE 2
#define WAS_KEPT 1

/* Copies what lies under this game's name to title@was, in a process of its
 * own that keeps its lock and nothing else of this one. Only a start with such a
 * copy to make waits for the one before it, and does so here: a copy that began
 * once the game runs could find that game's own save. The note says it is
 * still due until it is done, so a cut off copy is finished at a later start,
 * without replacing what it already holds. Only then does the game get the
 * name: with a claim and no note, a cut would leave saves nobody copies. */
static bool keep_was(const struct game *g, const char *title, const char *note, uint64_t claim)
{
    char from[2][4096], to[2][4096 + sizeof("@was")], owner[1100];
    int folders_of = g->app == DS ? 1 : 2;
    snprintf(owner, sizeof(owner), OWNERS "%s", title);
    if (g->app == DS) {
        snprintf(from[0], sizeof(from[0]), DATA "/ROMS/%s", title);
        snprintf(to[0], sizeof(to[0]), DATA "/ROMS/%.*s@was.dsv", (int)strlen(title) - 4, title);
    } else {
        snprintf(from[0], sizeof(from[0]), "%s", g->saves);
        snprintf(to[0], sizeof(to[0]), "%s@was", g->saves);
        snprintf(from[1], sizeof(from[1]), "%s", g->states);
        snprintf(to[1], sizeof(to[1]), "%s@was", g->states);
    }
    if (!owner_of(note) && access(from[0], F_OK) && (folders_of < 2 || access(from[1], F_OK)))
        return !claim || note_owner(owner, claim);     /* nothing to keep */
    int lock = one_at_a_time(BIRD_RUN "/save-was.lock");
    if (lock < 0)
        return false;
    if (!claim && owner_of(note) != WAS_DUE) {
        close(lock);        /* the copy before this one has done it */
        return true;
    }
    if ((owner_of(note) != WAS_DUE && !note_owner(note, WAS_DUE)) || (claim && !note_owner(owner, claim))) {
        close(lock);
        return false;
    }
    fflush(stdout);
    pid_t pid = fork();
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
    bool ok = true;
    for (int i = 0; i < folders_of; i++)
        ok = copy_saves(from[i], to[i]) && ok;
    if (ok)
        note_owner(note, WAS_KEPT);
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
    uint64_t claim = 0;
    if (!second && access(from, F_OK))
        return true;
    int lock = adopt_lock();
    if (lock < 0)
        return false;
    bool ok = owner_tag(g->path, title, second, g->app == DS, tag, &claim);
    char was[1100];
    if (ok && (size_t)snprintf(was, sizeof(was), OWNERS "%s@was", title) >= 1024)
        ok = !claim || note_owner(from, claim);     /* no room for a copy's name */
    else if (ok && (claim || owner_of(was) == WAS_DUE))
        ok = keep_was(g, title, was, claim);
    if (ok && *tag && g->app == DS) {
        size_t n = strlen(title) - 4;
        const char *dot = strrchr(g->path, '.');
        snprintf(from, sizeof(from), DATA "/ROMS/%s", title);
        snprintf(to, sizeof(to), DATA "/ROMS/%.*s%s.dsv", (int)n, title, tag);
        mkdir(OWNER_LINKS, 0755);
        ok = own_place(title, tag, from, to) &&
             (size_t)snprintf(link, sizeof(link), OWNER_LINKS "/%.*s%s%s", (int)n - 4, title + 4, tag, dot ? dot : "") <
                 sizeof(link) &&
             (!unlink(link) || errno == ENOENT) && !symlink(g->path, link);
        if (ok)
            strcpy(g->path, link);
    } else if (ok && *tag) {
        strcpy(from, g->saves);
        ok = strlen(g->saves) + strlen(tag) < 1024 && strlen(g->states) + strlen(tag) < 1024;
        if (ok) {
            strcat(g->saves, tag);
            strcat(g->states, tag);
            ok = own_place(title, tag, from, g->saves);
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
    alias_view(g.path);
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
