/* One way to change the person's files, for the transfer page and the file
 * browser (docs/TRANSFER.md#writing-a-file).
 *
 * A new file is written into Bird/incoming and gets its real name only after
 * its bytes are on the card. A file already there is moved aside first and is
 * put back if the change can't finish, also when the power goes. Whoever asks
 * says which old file they saw. If it is another one by now, nothing changes.
 * An old save always stays, beside the new one, as NAME.bird-N. It is copied there,
 * so no moment is without a save: a game may start after a cut, before we run again.
 *
 * exFAT has no journal, so every step reaches the card before the next one
 * that depends on it. The number of syncs is the same for 1 and 500 files, but
 * each replaced save adds those of its copy. */
#ifndef BIRD_FILES_H
#define BIRD_FILES_H
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <unistd.h>

#define FILES_PATH 1024
#define FILES_SPARE (16ULL << 20) /* always left free, for saves */
#ifndef FILES_UNSAVED
#define FILES_UNSAVED "/run/bird/unsaved-*"
#endif
/* Held while a save is put in place, also by a sync that runs behind us. */
#ifndef FILES_SAVES
#define FILES_SAVES "/run/bird/save-adopt.lock"
#endif

/* The only top folders anything here may change. States belong to one exact
 * emulator build, and Bird is the system's own. */
static const char *const files_tops[] = {"ROMS", "MEDIA", "Saves", "Downloads"};

struct files {
    int root;     /* the games drive */
    int incoming; /* Bird/incoming, locked by us */
    unsigned next;
    bool keep_journal; /* an unfinished move did not fit in memory */
    char *left;   /* journal lines that the card would not let us finish */
};

/* What the asker saw under that name: nothing, or a size and a time. */
struct files_seen {
    bool there;
    uint64_t size;
    int64_t time;
};

enum files_result { FILES_OK, FILES_CHANGED, FILES_FULL, FILES_BAD_NAME, FILES_BUSY, FILES_FAILED, FILES_PSP };
static const char *const files_words[] = {"ok", "changed", "full", "name", "busy", "failed", "psp"};

struct files_item {
    char *path;
    unsigned stage; /* its name in Bird/incoming */
    struct files_seen seen;
    enum files_result result;
    char *kept; /* where the old one went, or NULL */
    unsigned copy; /* of an old save, in Bird/incoming */
};

static bool files_utf8(const unsigned char *s)
{
    while (*s) {
        int more = *s < 0x80 ? 0 : *s >= 0xc2 && *s < 0xe0 ? 1 : (*s & 0xf0) == 0xe0 ? 2 : *s >= 0xf0 && *s < 0xf5 ? 3 : -1;
        unsigned lead = *s++;
        if (more < 0)
            return false;
        for (int i = 0; i < more; i++, s++) {
            if ((*s & 0xc0) != 0x80)
                return false;
            if (!i && ((lead == 0xe0 && *s < 0xa0) || (lead == 0xed && *s >= 0xa0) ||
                       (lead == 0xf0 && *s < 0x90) || (lead == 0xf4 && *s >= 0x90)))
                return false;
        }
    }
    return true;
}

/* Everything written so far is on the card. On exFAT syncfs does not empty the
 * card's own write cache; fsync does. */
static int files_settle(int root)
{
    return syncfs(root) || fsync(root) ? -1 : 0;
}

/* A plain relative path of names exFAT can hold. Never "..", never one of
 * our own scratch names. */
static bool files_path_ok(const char *path)
{
    size_t length = strlen(path);
    if (!length || length >= FILES_PATH || !files_utf8((const unsigned char *)path))
        return false;
    for (const char *part = path;;) {
        size_t n = strcspn(part, "/");
        if (!n || n > 250 || part[n - 1] == '.' || part[n - 1] == ' ' || !strncmp(part, ".bird", 5))
            return false;
        for (size_t i = 0; i < n; i++)
            if ((unsigned char)part[i] < 32 || part[i] == 127 || strchr("\\:*?\"<>|", part[i]))
                return false;
        if (!part[n])
            return true;
        part += n + 1;
    }
}

static const char *files_top(const char *path)
{
    size_t n = strcspn(path, "/");
    for (size_t i = 0; i < sizeof(files_tops) / sizeof(*files_tops); i++)
        if (strlen(files_tops[i]) == n && !strncasecmp(path, files_tops[i], n))
            return files_tops[i];
    return NULL;
}

/* May something be written here? The top folders themselves stay. */
static bool files_may_change(const char *path)
{
    return files_path_ok(path) && files_top(path) && strchr(path, '/') &&
           strncasecmp(path, "ROMS/savestates/", 16);
}

static bool files_is_save(const char *path)
{
    return !strncasecmp(path, "Saves/", 6);
}

/* The old one stays beside a new one: also what DraStic, Dreamcast and ports keep under ROMS. */
static bool files_keeps_old(const char *path)
{
    static const char *const ends[] = {".dsv", ".sav", ".save", ".srm"};
    const char *leaf = strrchr(path, '/'), *end = strrchr(path, '.');
    if (files_is_save(path))
        return true;
    if (strncasecmp(path, "ROMS/", 5))
        return false;
    for (size_t i = 0; i < sizeof(ends) / sizeof(*ends); i++)
        if (end && !strcasecmp(end, ends[i]))
            return true;
    return (leaf && !strncasecmp(leaf, "/vmu_save_", 10)) ||
           (!strncasecmp(path, "ROMS/Ports/", 11) &&
            (strcasestr(path, "/save/") || strcasestr(path, "/saves/") || strcasestr(path, "/savedata/")));
}

/* The files of one PSP save belong together, so none is replaced alone. */
static bool files_in_psp_save(const char *path)
{
    return !strncasecmp(path, "ROMS/PSP/PSP/SAVEDATA/", 22);
}

/* A save on its way out of a game that just closed must land first. */
static bool files_saving(void)
{
    glob_t found;
    bool any = !glob(FILES_UNSAVED, 0, NULL, &found);
    if (any)
        globfree(&found);
    return any;
}

/* The folder of path, one name at a time and never through a link. */
static int files_folder(int root, const char *path, bool make, const char **leaf)
{
    int fd = fcntl(root, F_DUPFD_CLOEXEC, 0);
    const char *part = path;
    char name[256];
    for (size_t n; fd >= 0 && part[n = strcspn(part, "/")]; part += n + 1) {
        int next;
        if (n >= sizeof(name)) {
            close(fd);
            errno = ENAMETOOLONG;
            return -1;
        }
        memcpy(name, part, n);
        name[n] = 0;
        if (make && mkdirat(fd, name, 0755) && errno != EEXIST)
            next = -1;
        else
            next = openat(fd, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        int saved = errno;
        close(fd);
        errno = saved;
        fd = next;
    }
    *leaf = part;
    return fd;
}

static int files_stat(int root, const char *path, struct stat *info)
{
    const char *leaf;
    int fd = files_folder(root, path, false, &leaf);
    if (fd < 0)
        return -1;
    int result = fstatat(fd, leaf, info, AT_SYMLINK_NOFOLLOW), saved = errno;
    close(fd);
    errno = saved;
    return result;
}

static bool files_gone(int error)
{
    return error == ENOENT || error == ENOTDIR;
}

/* All bytes and the date. Closes both. */
static bool files_pour(int from, int to, bool flush)
{
    char block[16384];
    struct stat info;
    ssize_t n = -1;
    if (from >= 0 && to >= 0 && !fstat(from, &info)) {
        while ((n = read(from, block, sizeof(block))) > 0 && write(to, block, (size_t)n) == n) {}
        if (!n && (futimens(to, (struct timespec[]){info.st_atim, info.st_mtim}) || lseek(to, 0, SEEK_CUR) != info.st_size ||
                   (flush && fsync(to))))
            n = -1;
    }
    int saved = errno;
    if (to >= 0 && close(to))
        n = -1;
    if (from >= 0)
        close(from);
    errno = saved;
    return !n;
}

/* One rename. Another player's Saves are a mount of their own (docs/PLAYERS.md), which a rename can't
 * enter: then a copy beside the new name takes it, and the old one goes. */
static int files_rename(int source, const char *a, int target, const char *b, bool over)
{
    static const char fresh[] = ".bird-new";
    int result = -1;
    if (!over)
        result = (int)syscall(SYS_renameat2, source, a, target, b, 1 /* RENAME_NOREPLACE */);
    if (over || (result && (errno == EINVAL || errno == ENOSYS))) /* not every file system has it */
        result = renameat(source, a, target, b);
    if (!result || errno != EXDEV)
        return result;
    int from = openat(source, a, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (files_pour(from, from < 0 ? -1 : openat(target, fresh, O_RDWR | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0644), true) &&
        !files_rename(target, fresh, target, b, over))
        return unlinkat(source, a, 0);
    int saved = errno;
    unlinkat(target, fresh, 0);
    errno = saved;
    return -1;
}

/* Rename, but never over something, also not over what the card can't show us. */
static int files_move(int root, const char *from, const char *to)
{
    const char *a, *b;
    struct stat info;
    int result = -1, source = files_folder(root, from, false, &a);
    int target = source < 0 ? -1 : files_folder(root, to, true, &b);
    if (target >= 0) {
        /* Another spelling of one name is the same file on exFAT. */
        struct stat self;
        if (fstatat(target, b, &info, AT_SYMLINK_NOFOLLOW)) {
            if (errno == ENOENT)
                result = files_rename(source, a, target, b, false);
        } else if (fstatat(source, a, &self, AT_SYMLINK_NOFOLLOW) || self.st_ino != info.st_ino || self.st_dev != info.st_dev)
            errno = EEXIST;
        else
            result = files_rename(source, a, target, b, true);
    }
    int saved = errno;
    if (target >= 0)
        close(target);
    if (source >= 0)
        close(source);
    errno = saved;
    return result;
}

static int files_remove_tree(int folder, const char *name)
{
    if (!unlinkat(folder, name, 0))
        return 0;
    if (errno != EISDIR && errno != EPERM)
        return -1;
    int fd = openat(folder, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    int result = 0;
    if (!dir) {
        if (fd >= 0)
            close(fd);
        return -1;
    }
    for (struct dirent *entry; (entry = readdir(dir));)
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, "..") &&
            files_remove_tree(fd, entry->d_name))
            result = -1;
    closedir(dir);
    return result ? result : unlinkat(folder, name, AT_REMOVEDIR);
}

static int files_remove(int root, const char *path)
{
    const char *leaf;
    int fd = files_folder(root, path, false, &leaf);
    if (fd < 0)
        return -1;
    int result = files_remove_tree(fd, leaf), saved = errno;
    close(fd);
    errno = saved;
    return result;
}

/* The next name in a folder. One that can't be read to its end is not one without
 * the rest: failed is set then. */
static struct dirent *files_next(DIR *dir, bool *failed)
{
    errno = 0;
    struct dirent *entry = readdir(dir);
    *failed = *failed || (!entry && errno);
    return entry;
}

/* Did a folder not open for another reason than that there is none? */
static bool files_unread(int fd)
{
    return fd < 0 && errno != ENOENT && errno != ENOTDIR && errno != ELOOP;
}

/* Is there a file in it, at any depth? A game's folders are made at its first
 * start, and stay empty until it saves. Takes fd. What can't be read counts. */
static bool files_any(int fd)
{
    DIR *dir = fdopendir(fd);
    struct dirent *entry;
    struct stat info;
    bool any = false;
    if (!dir) {
        close(fd);
        return true;
    }
    while (!any && (entry = files_next(dir, &any))) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."))
            continue;
        if (fstatat(dirfd(dir), entry->d_name, &info, AT_SYMLINK_NOFOLLOW) || !S_ISDIR(info.st_mode)) {
            any = true;
        } else {
            int next = openat(dirfd(dir), entry->d_name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            any = next < 0 || files_any(next);
        }
    }
    closedir(dir);
    return any;
}

/* Has this folder a save by this name, or by NAME@1234abcd, the place of its own that a
 * game gets when another one has its name (docs/SECOND_CARD.md)? Takes fd. */
static bool files_saves_named(int fd, const char *name, int n, const char *end)
{
    bool any = files_unread(fd);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    struct stat info;
    if (!dir) {
        if (fd >= 0)
            close(fd);
        return any;
    }
    for (struct dirent *entry; !any && (entry = files_next(dir, &any));) {
        const char *rest = entry->d_name + n;
        if (strncasecmp(entry->d_name, name, n))
            continue;
        if (*rest == '@' && strspn(rest + 1, "0123456789abcdef") == 8)
            rest += 9;
        if (strcasecmp(rest, end) || fstatat(dirfd(dir), entry->d_name, &info, AT_SYMLINK_NOFOLLOW))
            continue;
        if (!S_ISDIR(info.st_mode)) {
            any = info.st_size > 0;
        } else {
            int next = openat(dirfd(dir), entry->d_name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            any = next < 0 || files_any(next);
        }
    }
    closedir(dir);
    return any;
}

/* Saves/EMULATOR/SNES/Shelf/Game.sfc in one of the folders that hold saves. */
static bool files_saves_in(int root, const char *base, const char *game)
{
    char path[2 * FILES_PATH];
    const char *leaf;
    snprintf(path, sizeof(path), "%s/x", base);
    int fd = files_folder(root, path, false, &leaf);
    bool any = files_unread(fd);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    if (!dir) {
        if (fd >= 0)
            close(fd);
        return any;
    }
    for (struct dirent *entry; !any && (entry = files_next(dir, &any));) {
        if (*entry->d_name == '.')
            continue;
        snprintf(path, sizeof(path), "%s/%s", entry->d_name, game);
        int saves = files_folder(dirfd(dir), path, false, &leaf);
        any = files_saves_named(saves, leaf, strlen(leaf), "");
    }
    closedir(dir);
    return any;
}

/* A game's saves go by its folders and its name, a DS game's by its name alone
 * (docs/SECOND_CARD.md). True if from has any, of any player, and to would leave
 * them behind. The other way round: to has saves that from would take over. from may be a folder of games. PSP saves go by the disc.
 * What can't be read counts. */
static bool files_leaves_saves(int root, const char *from, const char *to)
{
    char path[2 * FILES_PATH];
    if (strncasecmp(from, "ROMS/", 5) || !strcasecmp(from, to))
        return false;
    const char *game = from + 5, *a = strrchr(from, '/') + 1, *b = strrchr(to, '/'), *leaf;
    const char *dot = strrchr(a, '.');
    int stem = dot ? (int)(dot - a) : (int)strlen(a);
    b = b ? b + 1 : to;
    bool ds = !strncasecmp(game, "NDS/", 4) && (strncasecmp(a, b, stem) || strrchr(b, '.') != b + stem);
    if ((ds && files_saves_named(files_folder(root, "ROMS/NDS/x", false, &leaf), a, stem, ".dsv")) || files_saves_in(root, "Saves", game) ||
        files_saves_in(root, "States", game))
        return true;
    int fd = files_folder(root, "Bird/players/x", false, &leaf);
    bool any = files_unread(fd);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    if (!dir) {
        if (fd >= 0)
            close(fd);
        return any;
    }
    for (struct dirent *entry; !any && (entry = files_next(dir, &any));) {
        if (*entry->d_name == '.')
            continue;
        snprintf(path, sizeof(path), "%s/nds/x", entry->d_name);
        any = ds && files_saves_named(files_folder(dirfd(dir), path, false, &leaf), a, stem, ".dsv");
        for (int i = 0; !any && i < 2; i++) {
            snprintf(path, sizeof(path), "%s/%s", entry->d_name, i ? "States" : "Saves");
            any = files_saves_in(dirfd(dir), path, game);
        }
    }
    closedir(dir);
    return any;
}

static int files_get(int root, const char *path)
{
    const char *leaf;
    int folder = files_folder(root, path, false, &leaf);
    int fd = folder < 0 ? -1 : openat(folder, leaf, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (folder >= 0)
        close(folder);
    return fd;
}

/* The same bytes? What can't be read is not. */
static bool files_same(int root, const char *one, const char *other)
{
    char a[4096], b[4096];
    int x = files_get(root, one), y = files_get(root, other);
    ssize_t n = 0;
    bool same = x >= 0 && y >= 0;
    while (same && (n = read(x, a, sizeof(a))) > 0)
        same = read(y, b, (size_t)n) == n && !memcmp(a, b, (size_t)n);
    same = same && !n && !read(y, b, 1);
    if (x >= 0)
        close(x);
    if (y >= 0)
        close(y);
    return same;
}

/* Not finished: this line is for the next one that opens. */
static bool files_leave(struct files *files, const char *path, const char *kept)
{
    char *left;
    if (asprintf(&left, "%s%s\t%s\n", files->left ? files->left : "", path, kept) < 0)
        return false;
    free(files->left);
    files->left = left;
    return true;
}

/* What is left from before, then the files about to move aside. Lines from before
 * are still needed, so then the new journal takes the old one's place whole. */
static bool files_note(const struct files *files, const struct files_item *items, int count)
{
    const char *name = files->left ? "journal.new" : "journal";
    int fd = openat(files->incoming, name, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    bool saved = fd >= 0 && (!files->left || dprintf(fd, "%s", files->left) > 0);
    for (int i = 0; i < count && saved; i++)
        if (items[i].kept)
            saved = dprintf(fd, "%s\t%s\n", items[i].path, items[i].kept) > 0;
    if (files->left)
        saved = saved && !fsync(fd);
    saved = !(fd >= 0 && close(fd)) && saved;
    return saved && (!files->left || !renameat(files->incoming, name, files->incoming, "journal"));
}

/* A sync behind us waits, and we for it. Closed, it is free again. */
static int files_lock_saves(void)
{
    int lock = open(FILES_SAVES, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    while (lock >= 0 && flock(lock, LOCK_EX) && errno == EINTR) {}
    return lock;
}

/* Is path a save, or a folder with one in it? What can't be read counts. */
static bool files_holds_save(int root, const char *path)
{
    const char *leaf;
    char *inner;
    if (files_keeps_old(path) || files_in_psp_save(path))
        return true;
    if (asprintf(&inner, "%s/x", path) < 0)
        return true;
    int fd = files_folder(root, inner, false, &leaf);
    free(inner);
    if (fd < 0)
        return errno != ENOTDIR && errno != ELOOP && errno != ENOENT;
    DIR *dir = fdopendir(fd);
    bool any = !dir;
    for (struct dirent *entry; !any && (entry = files_next(dir, &any));) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."))
            continue;
        if (asprintf(&inner, "%s/%s", path, entry->d_name) < 0) {
            any = true;
            break;
        }
        any = entry->d_type == DT_REG ? files_keeps_old(inner) || files_in_psp_save(inner) : files_holds_save(root, inner);
        free(inner);
    }
    if (dir)
        closedir(dir);
    else
        close(fd);
    return any;
}

/* The person deletes path. A save that is still on its way would come back, so then
 * nothing goes (EBUSY), and a sync behind us waits. The rest can always go: a full
 * card may be why that save has not landed. */
static int files_delete(int root, const char *path)
{
    int lock = -1, result = -1;
    if (files_holds_save(root, path)) {
        lock = files_lock_saves();
        if (files_saving()) {
            errno = EBUSY;
            goto out;
        }
    }
    result = files_remove(root, path);
out:;
    int saved = errno;
    if (lock >= 0)
        close(lock);
    errno = saved;
    return result;
}

/* The two names in a line of the journal, or false. The name aside is the other one
 * and ".bird-N", so it is enough when the first one is damaged. It may be longer
 * than a name anybody can give. */
static bool files_line(char *line, size_t n, char **path, char **kept)
{
    char *tab = memrchr(line, '\t', n), *end;
    if (!n || line[n - 1] != '\n' || !tab)
        return false;
    line[n - 1] = 0;
    *path = line;
    *kept = tab + 1;
    if (*kept + strlen(*kept) != line + n - 1 || !(end = strrchr(*kept, '.')) ||
        strncmp(end, ".bird-", 6) || !end[6] || end[6 + strspn(end + 6, "0123456789")])
        return false;
    size_t length = (size_t)(end - *kept);
    if ((size_t)(tab - line) == length && !memcmp(line, *kept, length)) {
        *tab = 0;
        return files_may_change(line);
    }
    *path = strndup(*kept, length);
    if (*path && files_may_change(*path))
        return true;
    free(*path);
    return false;
}

/* Finish what a power cut interrupted. The journal names each old file that
 * was moved aside. If nothing took its place, it goes back. A card that can't say
 * whether something did is asked again the next time. A line that is damaged stops
 * none of the others, and the journal then stays as journal.damaged. False: the
 * card can't be read, so nothing here may change yet. */
static bool files_recover(struct files *files)
{
    FILE *in = NULL;
    char *line = NULL;
    size_t room = 0;
    bool damaged = false, good = true;
    int lock = -1, fd = openat(files->incoming, "journal", O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 && !files_gone(errno))
        return false;
    if (fd >= 0 && !(in = fdopen(fd, "r"))) {
        close(fd);
        return false;
    }
    for (ssize_t n; in && good && (n = getline(&line, &room, in)) > 0;) {
        char *path, *kept;
        struct stat info;
        if (!files_line(line, (size_t)n, &path, &kept)) {
            damaged = true;
            continue;
        }
        if (lock < 0 && files_keeps_old(path))
            lock = files_lock_saves();
        int aside = files_stat(files->root, kept, &info) ? errno : 0;
        int place = files_stat(files->root, path, &info) ? errno : 0;
        if (files_gone(aside)) {
        } else if (aside || (place && !files_gone(place)) || (place && files_move(files->root, kept, path)))
            good = files_leave(files, path, kept);
        else if (!place && (!files_keeps_old(path) || files_same(files->root, kept, path)))
            files_remove(files->root, kept);
        if (path != line)
            free(path);
    }
    free(line);
    if (in) {
        good = good && feof(in) && !ferror(in);
        fclose(in);
    }
    good = !files_settle(files->root) && good;
    if (lock >= 0)
        close(lock);
    /* Keep the original journal live until every move in a damaged
     * journal has settled. A cut or a full card can stop a rewrite. */
    if (!good || (damaged && files->left))
        return false;
    if (damaged && fstatat(files->incoming, "journal.damaged", &(struct stat){0}, AT_SYMLINK_NOFOLLOW) &&
        (errno != ENOENT || renameat(files->incoming, "journal", files->incoming, "journal.damaged")))
        return false;
    fd = fcntl(files->incoming, F_DUPFD_CLOEXEC, 0);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    if (dir)
        rewinddir(dir);
    for (struct dirent *entry; dir && (entry = readdir(dir));)
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, "..") && strcmp(entry->d_name, "journal.damaged") &&
            !(files->left && !strcmp(entry->d_name, "journal")))
            files_remove_tree(files->incoming, entry->d_name);
    if (dir)
        closedir(dir);
    else if (fd >= 0)
        close(fd);
    return !files->left || files_note(files, NULL, 0);
}

/* False with EWOULDBLOCK when another of our programs is at work, with another
 * error when the card doesn't let us finish what was begun before. */
static bool files_open(struct files *files, const char *root)
{
    const char *leaf;
    files->next = 1;
    files->keep_journal = false;
    files->left = NULL;
    files->root = open(root, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    files->incoming = files->root < 0 ? -1 : files_folder(files->root, "Bird/incoming/x", true, &leaf);
    if (files->incoming < 0 || flock(files->incoming, LOCK_EX | LOCK_NB))
        return false;
    return files_recover(files);
}

static uint64_t files_free(const struct files *files)
{
    struct statvfs info;
    uint64_t room = fstatvfs(files->root, &info) ? 0 : (uint64_t)info.f_bavail * info.f_frsize;
    return room > FILES_SPARE ? room - FILES_SPARE : 0;
}

/* A new place to write to. Close it, then name it in files_commit. */
static int files_stage(struct files *files, unsigned *stage)
{
    char name[16];
    *stage = files->next++;
    snprintf(name, sizeof(name), "%u", *stage);
    return openat(files->incoming, name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
}

/* A copy of an old save among the stages, with its date. */
static bool files_copy(struct files *files, struct files_item *item)
{
    int from = files_get(files->root, item->path);
    return files_pour(from, from < 0 ? -1 : files_stage(files, &item->copy), false);
}

/* The new save takes the old one's place in one step. The old one has its copy by now. */
static int files_place_save(struct files *files, const struct files_item *item, const char *stage)
{
    const char *leaf;
    int folder = files_folder(files->root, item->path, false, &leaf);
    int result = folder < 0 ? -1 : files_rename(files->root, stage, folder, leaf, true), saved = errno;
    if (folder >= 0)
        close(folder);
    errno = saved;
    return result;
}

static void files_drop(const struct files *files, unsigned stage)
{
    char name[16];
    snprintf(name, sizeof(name), "%u", stage);
    unlinkat(files->incoming, name, 0);
}

static bool files_as_seen(const struct stat *info, int missing, const struct files_seen *seen)
{
    if (missing)
        return missing == ENOENT && !seen->there;
    return seen->there && S_ISREG(info->st_mode) && (uint64_t)info->st_size == seen->size &&
           info->st_mtime == seen->time;
}

static char *files_kept_name(int root, const char *path)
{
    char *name;
    struct stat info;
    for (int i = 1; i < 10000; i++) {
        if (asprintf(&name, "%s.bird-%d", path, i) < 0)
            return NULL;
        if (files_stat(root, name, &info) && errno == ENOENT)
            return name;
        free(name);
    }
    return NULL;
}

/* A test stands in for the power going away at each step. */
#ifndef FILES_STEP
#define FILES_STEP(name) ((void)0)
#endif

static void files_commit_held(struct files *files, struct files_item *items, int count)
{
    bool replacing = false, saved = true;
    /* Only reopening can read the list of unfinished moves again. */
    if (files->keep_journal) {
        for (int i = 0; i < count; i++)
            if (items[i].result == FILES_OK)
                items[i].result = FILES_FAILED;
        return;
    }
    for (int i = 0; i < count; i++) {
        struct files_item *item = &items[i];
        struct stat info;
        if (item->result != FILES_OK)
            continue;
        int missing = files_stat(files->root, item->path, &info) ? errno : 0;
        if (!files_may_change(item->path))
            item->result = FILES_BAD_NAME;
        else if (missing && missing != ENOENT)
            item->result = FILES_FAILED; /* a file where a folder should be */
        else if (!missing && files_in_psp_save(item->path))
            item->result = FILES_PSP;
        else if (files_keeps_old(item->path) && files_saving())
            item->result = FILES_BUSY;
        else if (!files_as_seen(&info, missing, &item->seen))
            item->result = FILES_CHANGED;
        else if (item->seen.there && !(item->kept = files_kept_name(files->root, item->path)))
            item->result = FILES_FAILED;
        /* Two files for one name in one go: the second waits for an answer. */
        for (int j = 0; j < i && item->result == FILES_OK; j++)
            if (items[j].result == FILES_OK && !strcasecmp(items[j].path, item->path))
                item->result = FILES_CHANGED;
        if (item->result != FILES_OK) {
            free(item->kept);
            item->kept = NULL;
        }
        if (item->kept && files_keeps_old(item->path) && !files_copy(files, item)) {
            item->result = errno == ENOSPC ? FILES_FULL : FILES_FAILED;
            files_drop(files, item->copy);
            free(item->kept);
            item->kept = NULL;
        }
        replacing |= item->kept != NULL;
    }
    if (replacing)
        saved = files_note(files, items, count);
    FILES_STEP("written");
    if (!saved || files_settle(files->root)) {
        for (int i = 0; i < count; i++)
            if (items[i].result == FILES_OK)
                items[i].result = errno == ENOSPC ? FILES_FULL : FILES_FAILED;
        return;
    }
    FILES_STEP("synced");
    if (replacing) {
        for (int i = 0; i < count; i++) {
            char copy[48];
            if (items[i].result != FILES_OK || !items[i].kept)
                continue;
            snprintf(copy, sizeof(copy), "Bird/incoming/%u", items[i].copy);
            if (files_move(files->root, items[i].copy ? copy : items[i].path, items[i].kept))
                items[i].result = FILES_FAILED;
        }
        FILES_STEP("moved aside");
        /* The card may not have the copies: then their saves stay as they are. */
        if (files_settle(files->root))
            for (int i = 0; i < count; i++)
                if (items[i].copy && items[i].result == FILES_OK)
                    items[i].result = FILES_FAILED;
        FILES_STEP("aside synced");
    }
    for (int i = 0; i < count; i++) {
        char stage[48];
        if (items[i].result != FILES_OK)
            continue;
        snprintf(stage, sizeof(stage), "Bird/incoming/%u", items[i].stage);
        if (items[i].copy ? files_place_save(files, &items[i], stage) : files_move(files->root, stage, items[i].path)) {
            items[i].result = errno == ENOSPC ? FILES_FULL : FILES_FAILED;
            /* An error says nothing about which save is in place now. */
            if (items[i].kept && !(!items[i].copy ? files_move(files->root, items[i].kept, items[i].path)
                                   : !files_same(files->root, items[i].kept, items[i].path) ||
                                     files_remove(files->root, items[i].kept))) {
                free(items[i].kept);
                items[i].kept = NULL;
            } else if (items[i].kept && !files_leave(files, items[i].path, items[i].kept))
                files->keep_journal = true;
        }
    }
    FILES_STEP("named");
    if (files_settle(files->root)) {
        for (int i = 0; i < count; i++)
            if (items[i].result == FILES_OK)
                items[i].result = FILES_FAILED;
        return;
    }
    FILES_STEP("names synced");
    if (replacing && !files->keep_journal) {
        for (int i = 0; i < count; i++)
            if (items[i].result == FILES_OK && items[i].kept && !files_keeps_old(items[i].path)) {
                files_remove(files->root, items[i].kept);
                free(items[i].kept);
                items[i].kept = NULL;
            }
        if (files->left)
            files_note(files, NULL, 0);
        else
            unlinkat(files->incoming, "journal", 0);
        FILES_STEP("cleaned");
    }
}

static void files_commit(struct files *files, struct files_item *items, int count)
{
    int lock = -1;
    for (int i = 0; i < count && lock < 0; i++)
        if (files_keeps_old(items[i].path))
            lock = files_lock_saves();
    files_commit_held(files, items, count);
    if (lock >= 0)
        close(lock);
}
#endif
