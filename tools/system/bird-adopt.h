/* Bring progress over from builds that kept it in one folder per core binary
 * (docs/DATA_V1.md, "Managed core ownership").
 *
 * Those folders are only read. For each game the build with the newest battery
 * file wins. A different file already in place is kept beside the new one as
 * .bird-N. Every copy is synced before it gets its name, and repeating the
 * work after a cut finds the same answer. A finished game is then left alone
 * until an older build writes to its folders again, so file times never
 * compare the same old save with newer progress twice. The supervisor does
 * the whole card in the idle menu. A game chosen first brings over its own
 * files and nothing else. */
#define ADOPTED STATE_DIR "/saves-p2"
#define BROUGHT STATE_DIR "/saves-brought"
#define STAGED DATA "/Saves/.bird-adopt"
#define ADOPT_DEPTH 16
#define ADOPT_SLACK (2 * 1000000000LL)

static struct {
    const char *from, *to;      /* folders of one game */
    bool replace, failed;
    int64_t newest;
    uint64_t seen;
    bool renew;                 /* what a start that was cut had copied is out of date (bird-owner.h) */
    int64_t before;             /* leave out what was written since, 0 for nothing (bird-owner.h) */
    bool left_out;
    bool aside;                 /* the person starts without what can't be read: that file gets another name */
    int trouble;                /* what went wrong: UNREADABLE, or errno of the first failed write */
} adopting;

#define UNREADABLE (-1)
static bool went_wrong(int why)
{
    /* A person can do without an unreadable save, not without a card that takes writes. */
    if (adopting.trouble <= 0 && (why != UNREADABLE || !adopting.trouble))
        adopting.trouble = why ? why : ENOSPC;      /* a short write says no more than that */
    return false;
}

static int64_t changed(const struct stat *st)
{
    return st->st_mtim.tv_sec * 1000000000LL + st->st_mtim.tv_nsec;
}

/* Unused cartridge memory is all 00 or all FF. A game opened once without its
 * save leaves such a file, and it must not count as the newest progress. */
static bool blank(const char *path)
{
    char data[16384];
    int first = -1;
    ssize_t n;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    while ((n = read(fd, data, sizeof(data))) > 0) {
        if (first < 0)
            first = (unsigned char)*data;
        if ((first && first != 255) || (unsigned char)*data != first || memcmp(data, data + 1, n - 1))
            break;
    }
    close(fd);
    return !n;
}

static bool progress_name(const char *name)
{
    return *name != '.' && !bird_kept(name);
}

/* Every file with bytes below a folder. One that can't be looked at is a failure, never
 * an absent one: nftw() would end a folder there and say nothing. */
static void each(const char *folder, void (*with)(const char *path, const struct stat *st), int depth)
{
    char path[4096];
    struct stat st;
    struct dirent *e;
    DIR *dir = depth > ADOPT_DEPTH ? NULL : opendir(folder);
    bool unread = !dir && (depth || !bird_no_such(errno));
    while (dir && (e = bird_next(dir, &unread))) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, ".."))
            continue;
        if ((size_t)snprintf(path, sizeof(path), "%s/%s", folder, e->d_name) >= sizeof(path) || lstat(path, &st))
            unread = true;
        else if (S_ISDIR(st.st_mode))
            each(path, with, depth + 1);
        else if (S_ISREG(st.st_mode))
            with(path, &st);
    }
    if (dir)
        closedir(dir);
    if (unread) {
        adopting.failed = true;
        went_wrong(UNREADABLE);
    }
}

static void look(const char *path, const struct stat *st)
{
    const char *name = strrchr(path, '/') + 1, *dot = strrchr(name, '.');
    /* A clock alone is not progress. */
    if (st->st_size && progress_name(name) && !(dot && !strcmp(dot, ".rtc")) &&
        changed(st) > adopting.newest && !blank(path))
        adopting.newest = changed(st);
}

/* When this game's battery files last changed, or 0 without any. */
static int64_t newest(const char *folder)
{
    adopting.newest = 0;
    each(folder, look, 0);
    return adopting.newest;
}

static uint64_t mix(uint64_t h, const void *data, size_t n)
{
    for (const unsigned char *p = data; n--; p++)
        h = (h ^ *p) * 0x100000001b3;
    return h;
}

static void weigh(const char *path, const struct stat *st)
{
    int64_t facts[] = { changed(st), st->st_size };
    /* A sum, because a folder lists its files in any order. */
    adopting.seen += mix(mix(0xcbf29ce484222325, path, strlen(path)), facts, sizeof(facts));
}

/* What was brought over for each game: a hash of its name, then one of the
 * names, times and sizes in its older folders. The last record of a game
 * counts. A torn one matches nothing, and the game is looked at again. */
struct brought { uint64_t game, seen; };

static bool brought_already(const struct brought *now)
{
    struct brought old[256];
    bool same = false;
    ssize_t n;
    FILE *f = fopen(BROUGHT, "re");
    while (f && (n = fread(old, sizeof(*old), sizeof(old) / sizeof(*old), f)) > 0)
        for (ssize_t i = 0; i < n; i++)
            if (old[i].game == now->game)
                same = old[i].seen == now->seen;
    if (f && ferror(f))
        same = false;
    if (f)
        fclose(f);
    return same;
}

/* Losing this only means looking at the game once more. */
static void remember(const struct brought *now)
{
    struct stat st;
    int fd = open(BROUGHT, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0644);
    if (fd < 0)
        return;
    if (fstat(fd, &st) || pwrite(fd, now, sizeof(*now), st.st_size - st.st_size % sizeof(*now)) != sizeof(*now) ||
        fsync(fd))
        puts("Bird save record unavailable");
    close(fd);
}

static bool sync_parent(const char *path)
{
    char dir[4096];
    snprintf(dir, sizeof(dir), "%s", path);
    *strrchr(dir, '/') = 0;
    int fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    bool ok = fd >= 0 && !fsync(fd);
    if (fd >= 0)
        close(fd);
    return ok;
}

static bool same_bytes(int a, const char *path)
{
    char x[16384], y[16384];
    off_t at = 0;
    ssize_t n;
    int b = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (b < 0)
        return false;
    while ((n = pread(a, x, sizeof(x), at)) > 0 && pread(b, y, sizeof(y), at) == n && !memcmp(x, y, n))
        at += n;
    bool same = !n && !pread(b, y, 1, at);      /* the other may go on */
    close(b);
    return same;
}

/* Set in the process that copies old saves aside (bird-owner.h), which works beside
 * a start and has a lock and a staging name of its own. */
static bool beside;
#define STAGED_NAME (beside ? DATA "/Saves/.bird-was" : STAGED)

/* For anyone but the first person Saves and States are mounts of their own
 * (docs/PLAYERS.md), and a rename can't leave one. */
static const char *staging(const char *to)
{
    static const char states[] = DATA "/States/";
    static char near[4200];
    /* An old card's DS folder lies on the other partition (bird-ds-saves.h). */
    if (strncmp(to, DATA "/", sizeof(DATA))) {
        snprintf(near, sizeof(near), "%.*s/%s", (int)(strrchr(to, '/') - to), to, beside ? ".bird-was" : ".bird-adopt");
        return near;
    }
    return strncmp(to, states, sizeof(states) - 1) || access(BIRD_RUN "/player", F_OK) ? STAGED_NAME :
           beside ? DATA "/States/.bird-was" : DATA "/States/.bird-adopt";
}

/* The copy keeps its time, so a later look still knows which is newer. The
 * caller holds the lock, so one staging name is enough and a cut leaves
 * nothing beside the saves. */
static bool copy(int in, const char *to, bool *unread)
{
    const char *staged = staging(to);
    char data[65536];
    struct stat st;
    ssize_t n = -1;
    if ((*unread = fstat(in, &st) || lseek(in, 0, SEEK_SET)))
        return false;
    int out = open(staged, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644);
    bool ok = out >= 0 || went_wrong(errno);
    while (ok && (n = read(in, data, sizeof(data))) > 0) {
        errno = 0;
        ok = write(out, data, n) == n || went_wrong(errno);
    }
    *unread = ok && n;
    ok = ok && !n &&
         ((!futimens(out, (struct timespec[]){ st.st_mtim, st.st_mtim }) && !fsync(out)) || went_wrong(errno));
    if (out >= 0 && close(out))
        ok = went_wrong(errno);
    ok = ok && ((!rename(staged, to) && sync_parent(to)) || went_wrong(errno));
    if (!ok)
        unlink(staged);
    return ok;
}

/* Out of the way, whatever it is and whether or not it can be read. */
static bool set_aside(const char *path)
{
    char name[4096];
    for (int i = 1; i < 1000; i++) {
        if ((size_t)snprintf(name, sizeof(name), "%s.bird-%d", path, i) >= sizeof(name))
            return false;
        if (bird_absent(name))
            return !rename(path, name) && sync_parent(name);
    }
    return false;
}

/* The same for a save that gets a successor. A copy, so that one is in place at every
 * moment. What a cut left is used again. One that can't be read has only its name to keep. */
static bool keep_aside(const char *path)
{
    char name[4096], byte[65536];
    bool ok = false, unread = false;
    ssize_t n;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    while (fd >= 0 && (n = read(fd, byte, sizeof(byte))) > 0)
        ;
    if (fd < 0 || n) {
        if (fd >= 0)
            close(fd);
        return set_aside(path) || went_wrong(errno);
    }
    for (int i = 1; i < 1000; i++) {
        if ((size_t)snprintf(name, sizeof(name), "%s.bird-%d", path, i) >= sizeof(name))
            break;
        bool free = bird_absent(name);
        if (free || same_bytes(fd, name)) {
            ok = free ? copy(fd, name, &unread) || (unread && went_wrong(UNREADABLE)) : sync_parent(name) || went_wrong(errno);
            break;
        }
    }
    close(fd);
    return ok;
}

static bool place(const char *from, const char *to, bool replace)
{
    struct stat st, old;
    /* What is there stays, whether or not the old one can still be read. */
    if (!replace && !lstat(to, &old) && S_ISREG(old.st_mode) && old.st_size)
        return true;
    int in = open(from, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    bool ok = in >= 0 && !fstat(in, &st) && S_ISREG(st.st_mode), there = ok && !lstat(to, &old);
    if (there && (!S_ISREG(old.st_mode) || (old.st_size && !replace) ||
                  (old.st_size == st.st_size && same_bytes(in, to)))) {
        close(in);
        return S_ISREG(old.st_mode) || went_wrong(EEXIST);
    }
    bool unread = !ok;
    if (ok && !there && errno != ENOENT)
        ok = went_wrong(errno);
    /* A power cut can leave a name without its bytes. That is no save. */
    ok = ok && (!there || !old.st_size || blank(to) || keep_aside(to)) && copy(in, to, &unread);
    if (in >= 0)
        close(in);
    if (unread) {
        ok = adopting.aside ? set_aside(from) || went_wrong(errno) : went_wrong(UNREADABLE);
        adopting.left_out |= ok;
    } else if (ok)
        printf("Bird save brought over from=%s\n", from);
    return ok;
}

/* Written since the copy fell due, and no copy of an older one there: not the old save. */
static bool too_new(const struct stat *st, const char *to)
{
    struct stat old;
    if (!adopting.before || changed(st) <= adopting.before || (!lstat(to, &old) && old.st_size))
        return false;
    return adopting.left_out = true;
}

static void bring(const char *path, const struct stat *st)
{
    char to[4096], *leaf;
    if (!st->st_size || !progress_name(strrchr(path, '/') + 1))
        return;
    if ((size_t)snprintf(to, sizeof(to), "%s%s", adopting.to, path + strlen(adopting.from)) >= sizeof(to)) {
        adopting.failed = true;
        return;
    }
    if (too_new(st, to))
        return;
    leaf = strrchr(to, '/');
    *leaf = 0;
    bool ok = folders(to);
    *leaf = '/';
    if (!ok)
        went_wrong(errno);
    if (!ok || !place(path, to, adopting.replace && !blank(path)))
        adopting.failed = true;
}

/* CORE_p1_<binary>_<info>, the folder of one older build. */
static bool older_build(const char *name, const char *core)
{
    static const char hex[] = "0123456789abcdef";
    size_t n = strlen(core);
    return !strncmp(name, core, n) && !strncmp(name + n, "_p1_", 4) && strspn(name + n + 4, hex) == 64 &&
           name[n + 68] == '_' && strspn(name + n + 69, hex) == 64 && !name[n + 133];
}

/* The newest file of this name among the older builds, preferring one. */
static bool newest_state(const struct tuple *t, const char *title, const char *leaf, const char *prefer,
                         char *found, size_t size, int64_t *when)
{
    char path[4096];
    struct stat st;
    struct dirent *e;
    DIR *dir = opendir(DATA "/States");
    *when = 0;
    if (!dir)
        adopting.failed = true;
    while (dir && (e = bird_next(dir, &adopting.failed))) {
        if (!older_build(e->d_name, t->core) ||
            (size_t)snprintf(path, sizeof(path), DATA "/States/%s/%s/%s", e->d_name, title, leaf) >= size)
            continue;
        if (lstat(path, &st)) {
            adopting.failed |= errno != ENOENT;
            continue;
        }
        if (!S_ISREG(st.st_mode) || !st.st_size)
            continue;
        bool first = prefer && !strcmp(prefer, e->d_name);
        if (first || changed(&st) > *when) {
            strcpy(found, path);
            *when = changed(&st);
        }
        if (first)
            break;
    }
    if (dir)
        closedir(dir);
    return *when && !adopting.failed;
}

/* A state brings its picture along. Losing that one loses no progress. */
static void place_state(const char *from, const char *to, bool replace)
{
    char image[4100], copy[4100];
    struct stat st;
    if (!place(from, to, replace)) {
        adopting.failed = true;
        return;
    }
    snprintf(image, sizeof(image), "%s.png", from);
    snprintf(copy, sizeof(copy), "%s.png", to);
    if (!lstat(image, &st) && lstat(copy, &st))
        place(image, copy, false);
}

/* One game. `lead` is the build its battery files came from, if any. */
static void adopt_states(const struct tuple *t, const char *title, const char *lead, bool ours)
{
    char folder[4096], from[4096], to[4096], path[4096];
    struct dirent *e, *f;
    struct stat st;
    int64_t when;
    DIR *dir = opendir(DATA "/States");
    if ((size_t)snprintf(folder, sizeof(folder), DATA "/States/%s/%s", t->states, title) >= sizeof(folder))
        adopting.failed = true;
    if (!dir && errno != ENOENT)
        adopting.failed = true;
    while (dir && !adopting.failed && (e = bird_next(dir, &adopting.failed))) {
        if (!older_build(e->d_name, t->core) ||
            (size_t)snprintf(path, sizeof(path), DATA "/States/%s/%s", e->d_name, title) >= sizeof(path))
            continue;
        DIR *game = opendir(path);
        if (!game && errno != ENOENT)
            adopting.failed = true;
        while (game && (f = bird_next(game, &adopting.failed))) {
            const char *dot = strrchr(f->d_name, '.');
            bool automatic = dot && !strcmp(dot, ".auto");
            if (!progress_name(f->d_name) || !dot || !strcmp(dot, ".png") ||
                (size_t)snprintf(to, sizeof(to), "%s/%s", folder, f->d_name) >= sizeof(to))
                continue;
            /* A resume point belongs with its battery files. If this build
             * has newer ones, an older point has nothing to offer. */
            if ((automatic && ours) ||
                !newest_state(t, title, f->d_name, automatic ? lead : NULL, from, sizeof(from), &when))
                continue;
            bool there = !lstat(to, &st) && st.st_size;
            if (!folders(folder))
                adopting.failed = true;
            else
                place_state(from, to, there && ((automatic && lead && adopting.replace) ||
                                                when > changed(&st) + ADOPT_SLACK));
        }
        if (game)
            closedir(game);
    }
    if (dir)
        closedir(dir);
}

/* Everything the older builds hold for one game, or 0 without any. */
static uint64_t older_files(const struct tuple *t, const char *title)
{
    static const char *const roots[] = { DATA "/Saves", DATA "/States" };
    char path[4096];
    struct dirent *e;
    adopting.seen = 0;
    for (size_t i = 0; i < 2; i++) {
        DIR *dir = opendir(roots[i]);
        if (!dir && errno != ENOENT)
            adopting.failed = true;
        while (dir && (e = bird_next(dir, &adopting.failed))) {
            if (!older_build(e->d_name, t->core))
                continue;
            if ((size_t)snprintf(path, sizeof(path), "%s/%s/%s", roots[i], e->d_name, title) >= sizeof(path))
                adopting.failed = true;
            else
                each(path, weigh, 0);
        }
        if (dir)
            closedir(dir);
    }
    return adopting.seen;
}

static bool adopt_title(const struct tuple *t, const char *title)
{
    char from[4096], to[4096], lead[256] = "";
    struct dirent *e;
    int64_t best = 0, when, own;
    adopting.failed = adopting.replace = false;
    adopting.trouble = 0;
    if ((size_t)snprintf(to, sizeof(to), DATA "/Saves/%s/%s", t->saves, title) >= 1024)
        return false;
    struct brought now = { .seen = older_files(t, title) };
    now.game = mix(mix(0xcbf29ce484222325, t->core, strlen(t->core) + 1), title, strlen(title));
    if (!adopting.failed && (!now.seen || brought_already(&now)))
        return true;
    DIR *dir = opendir(DATA "/Saves");
    if (!dir)
        return errno == ENOENT;
    while ((e = bird_next(dir, &adopting.failed))) {
        if (!older_build(e->d_name, t->core))
            continue;
        snprintf(from, sizeof(from), DATA "/Saves/%s/%s", e->d_name, title);
        when = newest(from);
        if (when > best || (when && when == best && strcmp(e->d_name, lead) > 0)) {
            best = when;
            snprintf(lead, sizeof(lead), "%s", e->d_name);
        }
    }
    closedir(dir);
    own = newest(to);
    bool ours = own > best + ADOPT_SLACK;
    if (best && !ours && !adopting.failed) {
        snprintf(from, sizeof(from), DATA "/Saves/%s/%s", lead, title);
        adopting.from = from;
        adopting.to = to;
        adopting.replace = best > own + ADOPT_SLACK;
        each(from, bring, 0);
    }
    /* Battery first. A resume point without it would be refused or, in an
     * unfinished copy, trusted. */
    size_t n = strlen(t->states);
    /* Older builds wrote format 1. A core with a newer one can misread it. */
    if (!adopting.failed && n > 3 && !strcmp(t->states + n - 3, "_s1"))
        adopt_states(t, title, *lead ? lead : NULL, ours);
    if (!adopting.failed)
        remember(&now);
    else
        printf("Bird save could not be brought over core=%s\n", t->core);
    return !adopting.failed;
}

static int one_at_a_time(const char *lock)
{
    mkdir(BIRD_RUN, 0755);
    int fd = open(lock, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    while (fd >= 0 && flock(fd, LOCK_EX))
        if (errno != EINTR) {
            close(fd);
            return -1;
        }
    return fd;
}

static int adopt_lock(void)
{
    return one_at_a_time(BIRD_RUN "/save-adopt.lock");
}

/* A sync puts a save in place under this lock, and only while no game has its
 * lease. Ours stands by now: once nobody holds the lock, no save changes any
 * more. Nobody has used it since the start in most cases, so no file. */
static void saves_quiet(void)
{
    int fd = open(BIRD_RUN "/save-adopt.lock", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    while (fd >= 0 && flock(fd, LOCK_SH) && errno == EINTR)
        ;
    if (fd >= 0)
        close(fd);
}

/* Before a game starts. Once the card is done this is one failed or
 * successful name lookup beside the save profile just read. */
static bool adopted(const struct tuple *t, const char *title)
{
    /* Only the first person has saves of older builds (docs/PLAYERS.md). */
    if (!access(ADOPTED, F_OK) || !access(BIRD_RUN "/player", F_OK))
        return true;
    int lock = adopt_lock();
    bool ok = lock >= 0 && adopt_title(t, title);
    if (lock >= 0)
        close(lock);
    fflush(stdout);
    return ok;
}

/* A game is open, or its save is still on the way to the card. */
static bool playing(void)
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    char path[320];
    bool busy = false;
    while (dir && !busy && (e = bird_next(dir, &busy))) {
        snprintf(path, sizeof(path), BIRD_RUN "/%s/job", e->d_name);
        busy = !strncmp(e->d_name, "content-runner-", 15) ||
               (!strncmp(e->d_name, "unsaved-", 8) && !access(path, F_OK));
    }
    if (dir)
        closedir(dir);
    return busy;
}

static bool adopt_idle(const struct tuple *t, const char *title)
{
    for (;;) {
        int lock = adopt_lock();
        if (lock < 0)
            return false;
        bool wait = playing(), ok = wait || adopt_title(t, title);
        close(lock);
        if (!wait)
            return ok;
        sleep(2);
    }
}

/* Find each game below an older build's folder: SYSTEM/[SHELF/]GAME. A game is
 * a file in the library, a name with an extension that has left the library,
 * or a folder with files directly in it. */
static bool adopt_below(const struct tuple *t, char *path, size_t title, int depth)
{
    struct stat st;
    struct dirent *e;
    char game[4096];
    size_t n = strlen(path);
    bool ok = true, failed = false;
    if (depth > ADOPT_DEPTH)
        return false;
    if (n > title && strchr(path + title, '/')) {
        snprintf(game, sizeof(game), DATA "/ROMS/%s", path + title);
        if (stat(game, &st) ? strchr(strrchr(path, '/'), '.') != NULL : !S_ISDIR(st.st_mode))
            return adopt_idle(t, path + title);
    }
    DIR *dir = opendir(path);
    if (!dir)
        return false;
    /* One bad game must not hold up the others. */
    while ((e = bird_next(dir, &failed))) {
        if (*e->d_name == '.')
            continue;
        if (n + strlen(e->d_name) + 2 > sizeof(game)) {
            ok = false;
            continue;
        }
        path[n] = '/';
        strcpy(path + n + 1, e->d_name);
        if (lstat(path, &st))
            ok = false;
        else if (S_ISDIR(st.st_mode))
            ok &= adopt_below(t, path, title, depth + 1);
        else if (n > title) {
            path[n] = 0;
            ok &= adopt_idle(t, path + title);
            break;
        }
        path[n] = 0;
    }
    path[n] = 0;
    closedir(dir);
    return ok && !failed;
}

static int adopt_all(void)
{
    static const char *const roots[] = { DATA "/Saves", DATA "/States" };
    char path[4096];
    bool ok = true, failed = false;
    if (!access(ADOPTED, F_OK) || !access(BIRD_RUN "/player", F_OK))
        return 0;
    if (load(SAVE_PROFILE, path, sizeof(path)) < 0 || strcmp(path, "bird-saves-v1\n"))
        return 0;
    for (size_t r = 0; r < 2; r++) {
        DIR *dir = opendir(roots[r]);
        struct dirent *e;
        if (!dir)
            return 1;
        while ((e = bird_next(dir, &failed)))
            for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
                if (*tuples[i].saves && older_build(e->d_name, tuples[i].core)) {
                    int n = snprintf(path, sizeof(path), "%s/%s", roots[r], e->d_name);
                    ok &= adopt_below(&tuples[i], path, n + 1, 0);
                    break;
                }
        closedir(dir);
    }
    if (!ok || failed)
        return 1;
    /* The marker must not reach the card before the copies. */
    int fd = open(DATA, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    ok = fd >= 0 && !syncfs(fd) && !fsync(fd);  /* syncfs leaves the card's own cache. */
    if (fd >= 0)
        close(fd);
    fd = ok ? open(ADOPTED, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0644) : -1;
    if (fd < 0)
        return 1;
    ok = !fsync(fd);
    close(fd);
    return ok && sync_parent(ADOPTED) ? 0 : 1;
}
