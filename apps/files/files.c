/* Tools > Files: look at, copy, move, rename and delete the person's files with
 * the buttons (docs/TRANSFER.md#the-file-browser).
 *
 *   files [PATH]               the screen, with PATH highlighted
 *   files do JOB ARGUMENTS     one job, run by the screen as a second program:
 *     copy FOLDER PATH...      a taken name becomes "Name (2)", nothing is replaced
 *     move FOLDER PATH...      the same
 *     rename PATH NEW
 *     folder PATH
 *     remove PATH...
 *     again SAVE.bird-N        an old save back in place, the current one kept
 *     put                      what place.py says on the input
 *
 * A job says "step DONE ALL NAME" as it goes and ends with "end MESSAGE". The screen
 * stays quick and B stops a job, also in the middle of a big file. */
#define _GNU_SOURCE
#include <ctype.h>
#include <signal.h>
#include <sys/prctl.h>
#include <time.h>
#include "bird-files.h"
#include "bird-online.h"

#ifndef FILES_ROOT
#define FILES_ROOT "/storage/bird-data"
#endif
#ifndef FILES_PYTHON
#define FILES_PYTHON "/usr/bin/python3"
#endif

/* ---- Jobs ---- */

#define BATCH 200
#define BATCH_BYTES (64ULL << 20)

static struct files files;
static struct files_item batch[BATCH];
static int batched;
static uint64_t batch_bytes, done_bytes, all_bytes, said;
static int problems, written;
static char problem[FILES_PATH + 64];
static volatile sig_atomic_t stop;

static void on_signal(int sig)
{
    (void)sig;
    stop = 1;
}

static void step(const char *path, bool now)
{
    const char *leaf = strrchr(path, '/');
    if (!now && done_bytes - said < (2 << 20))
        return;
    said = done_bytes;
    printf("step\t%llu\t%llu\t%s\n", (unsigned long long)(done_bytes >> 10), (unsigned long long)(all_bytes >> 10), leaf ? leaf + 1 : path);
    fflush(stdout);
}

static void trouble(const char *path, const char *why)
{
    const char *leaf = strrchr(path, '/');
    if (!problems++)
        snprintf(problem, sizeof(problem), "%s: %s", leaf ? leaf + 1 : path, why);
}

static const char *reason(int error)
{
    return error == ENOSPC ? "the card is full" : error == ENOENT ? "it's gone" : error == EROFS ? "the card can't be written"
         : error == EBUSY ? "the last game is still being saved" : "it didn't work";
}

static void flush(void)
{
    if (batched)
        files_commit(&files, batch, batched);
    for (int i = 0; i < batched; i++) {
        if (batch[i].result == FILES_OK)
            written++;
        else {
            trouble(batch[i].path, batch[i].result == FILES_FULL ? "the card is full" : batch[i].result == FILES_CHANGED ? "there is one already"
                                   : batch[i].result == FILES_BAD_NAME ? "the name doesn't work there"
                                   : batch[i].result == FILES_PSP ? "the files of a PSP save belong together. Delete the old save here first"
                                   : batch[i].result == FILES_BUSY ? "the last game is still being saved" : "it didn't work");
            files_drop(&files, batch[i].stage);
        }
        free(batch[i].path);
        free(batch[i].kept);
    }
    memset(batch, 0, sizeof(batch));
    batched = 0;
    batch_bytes = 0;
}

/* A finished stage, to get its name with the next flush. */
static void queue(const char *path, unsigned stage, uint64_t size, const struct files_seen *seen)
{
    batch[batched] = (struct files_item){.path = strdup(path), .stage = stage};
    if (seen)
        batch[batched].seen = *seen;
    batched++;
    batch_bytes += size;
    if (batched == BATCH || batch_bytes >= BATCH_BYTES)
        flush();
}

/* size bytes from a file or a pipe into a new stage. */
static bool take(int from, uint64_t size, int64_t when, const char *path, const struct files_seen *seen)
{
    static char data[1 << 18];
    struct timespec times[2] = {{.tv_nsec = UTIME_OMIT}, {.tv_sec = when}};
    unsigned stage;
    int to = files_stage(&files, &stage);
    uint64_t left = size;
    bool good = to >= 0;
    while (left && !stop) {
        ssize_t n = read(from, data, left < sizeof(data) ? (size_t)left : sizeof(data));
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            good = false;
            break;
        }
        for (ssize_t at = 0, wrote; good && at < n; at += wrote)
            if ((wrote = write(to, data + at, (size_t)(n - at))) <= 0) {
                good = false;
                trouble(path, reason(wrote ? errno : EIO));
                wrote = 0;
                break;
            }
        left -= (uint64_t)n;
        done_bytes += (uint64_t)n;
        step(path, false);
    }
    good = good && !left;
    if (to >= 0) {
        if (when > 0)
            futimens(to, times);
        good = !close(to) && good;
    }
    if (!good) {
        if (to >= 0)
            files_drop(&files, stage);
        if (!stop && !problems)
            trouble(path, "it didn't work");
        return false;
    }
    queue(path, stage, size, seen);
    return true;
}

static void measure(int folder, const char *name)
{
    struct stat info;
    if (fstatat(folder, name, &info, AT_SYMLINK_NOFOLLOW))
        return;
    if (!S_ISDIR(info.st_mode)) {
        all_bytes += (uint64_t)info.st_size;
        return;
    }
    int fd = openat(folder, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    for (struct dirent *entry; dir && (entry = readdir(dir));)
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, ".."))
            measure(fd, entry->d_name);
    if (dir)
        closedir(dir);
}

static void copy_tree(int folder, const char *name, const char *to)
{
    struct stat info;
    if (stop)
        return;
    int fd = fstatat(folder, name, &info, AT_SYMLINK_NOFOLLOW) ? -1 :
             openat(folder, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) {
        trouble(to, "it can't be read");
        return;
    }
    if (S_ISREG(info.st_mode)) {
        step(to, done_bytes == 0);
        take(fd, (uint64_t)info.st_size, info.st_mtime, to, NULL);
        close(fd);
        return;
    }
    DIR *dir = S_ISDIR(info.st_mode) ? fdopendir(fd) : NULL;
    bool empty = true, failed = S_ISDIR(info.st_mode) && !dir;
    for (struct dirent *entry; dir && (entry = files_next(dir, &failed));) {
        char *path;
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..") || asprintf(&path, "%s/%s", to, entry->d_name) < 0)
            continue;
        empty = false;
        copy_tree(fd, entry->d_name, path);
        free(path);
    }
    if (failed)     /* a part of a folder must not pass for all of it */
        trouble(to, "it can't be read");
    if (dir && empty) {
        char *path;
        const char *leaf;
        if (asprintf(&path, "%s/x", to) >= 0) {
            int made = files_folder(files.root, path, true, &leaf);
            if (made >= 0)
                close(made);
            free(path);
        }
    }
    if (dir)
        closedir(dir);
    else
        close(fd);
}

/* FOLDER/NAME, or "NAME (2).ext" when that is taken. */
static char *free_name(const char *folder, const char *source)
{
    const char *leaf = strrchr(source, '/'), *dot;
    struct stat info;
    leaf = leaf ? leaf + 1 : source;
    dot = strrchr(leaf, '.');
    if (!dot || dot == leaf || (!files_stat(files.root, source, &info) && S_ISDIR(info.st_mode)))
        dot = leaf + strlen(leaf);
    for (int i = 1; i < 1000; i++) {
        char *path, count[16] = "";
        if (i > 1)
            snprintf(count, sizeof(count), " (%d)", i);
        if (asprintf(&path, "%s/%.*s%s%s", folder, (int)(dot - leaf), leaf, count, dot) < 0)
            return NULL;
        bool taken = !files_stat(files.root, path, &info);
        if (!taken && errno == ENOENT)
            return path;
        free(path);
        if (!taken)
            return NULL;        /* nobody can say whether that name is free */
    }
    return NULL;
}

static bool inside(const char *path, const char *folder)
{
    size_t n = strlen(folder);
    return !strncasecmp(path, folder, n) && (!path[n] || path[n] == '/');
}

static void job_copy(char **paths, int count, bool move)
{
    const char *folder = paths[0], *leaf;
    for (int i = 1; !move && i < count; i++) {
        int fd = files_folder(files.root, paths[i], false, &leaf);
        if (fd >= 0) {
            measure(fd, leaf);
            close(fd);
        }
    }
    if (all_bytes > files_free(&files)) {
        trouble(folder, "there isn't enough space");
        return;
    }
    for (int i = 1; i < count && !stop; i++) {
        if (inside(folder, paths[i])) {
            trouble(paths[i], "a folder can't go into itself");
            continue;
        }
        char *to = free_name(folder, paths[i]);
        if (!to || !files_may_change(to) || (move && (!files_may_change(paths[i]) || files_is_save(paths[i]))))
            trouble(paths[i], "it can't go there");
        else if (move) {
            if (files_move(files.root, paths[i], to))
                trouble(paths[i], reason(errno));
            else
                written++;
        } else {
            int fd = files_folder(files.root, paths[i], false, &leaf);
            if (fd >= 0) {
                copy_tree(fd, leaf, to);
                close(fd);
            } else
                trouble(paths[i], "it can't be read");
        }
        free(to);
    }
    flush();
}

static void job_remove(char **paths, int count)
{
    all_bytes = (uint64_t)count << 10;
    for (int i = 0; i < count && !stop; i++) {
        done_bytes = (uint64_t)i << 10;
        step(paths[i], true);
        if (!files_may_change(paths[i]))
            trouble(paths[i], "it has to stay");
        else if (files_delete(files.root, paths[i]))
            trouble(paths[i], reason(errno));
        else
            written++;
    }
}

/* The person wants an older save again. The one in place becomes a kept one. */
static void job_again(const char *kept)
{
    struct stat info;
    struct files_seen seen = {0};
    char path[FILES_PATH];
    const char *end = strstr(kept, ".bird-"), *leaf;
    snprintf(path, sizeof(path), "%.*s", end ? (int)(end - kept) : 0, kept);
    if (!files_may_change(kept) || !files_keeps_old(path) || !end || end[6 + strspn(end + 6, "0123456789")]) {
        trouble(kept, "it isn't an old save");
        return;
    }
    if (!files_stat(files.root, path, &info))
        seen = (struct files_seen){true, (uint64_t)info.st_size, info.st_mtime};
    int folder = files_folder(files.root, kept, false, &leaf);
    int fd = folder < 0 ? -1 : openat(folder, leaf, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode))
        trouble(kept, "it can't be read");
    else
        take(fd, (uint64_t)info.st_size, info.st_mtime, path, &seen);
    if (fd >= 0)
        close(fd);
    if (folder >= 0)
        close(folder);
    flush();
}

/* What place.py decided, a line for each step:
 *   s TAB BYTES                       how much will come
 *   m TAB FROM TAB TO                 into its place, no byte is copied
 *   f TAB PATH TAB SIZE TAB TIME TAB REPLACE   and the bytes after the line
 *   d TAB PATH                        its content is in place, so it can go
 *   e TAB PATH                        a folder that can go if nothing is left in it */
static void job_put(void)
{
    char line[2 * FILES_PATH + 64];
    while (!stop && !problems) {
        size_t n = 0;
        char *field[5] = {line};
        ssize_t got = 0;
        while (n < sizeof(line) - 1 && (got = read(STDIN_FILENO, line + n, 1)) == 1 && line[n] != '\n')
            n++;
        if (got != 1 || line[n] != '\n')
            break;
        line[n] = 0;
        for (int i = 1; i < 5 && (field[i] = strchr(field[i - 1], '\t')); i++)
            *field[i]++ = 0;
        if (*line == 's' && field[1]) {
            all_bytes = strtoull(field[1], NULL, 10);
            if (all_bytes > files_free(&files))
                trouble("Not enough space", "nothing was changed");
        } else if (*line == 'm' && field[2]) {
            step(field[2], false);
            if (!files_may_change(field[1]) || files_is_save(field[1]) || !files_may_change(field[2]))
                trouble(field[1], "it can't go there");
            else if (files_move(files.root, field[1], field[2]))
                trouble(field[1], errno == EEXIST ? "there is one already" : reason(errno));
            else
                written++;
        } else if (*line == 'f' && field[4]) {
            struct files_seen seen = {0};
            struct stat info;
            step(field[1], done_bytes == 0);
            if (!files_may_change(field[1])) {
                trouble(field[1], "the name doesn't work there");
                break;
            }
            if (*field[4] == '1' && !files_stat(files.root, field[1], &info))
                seen = (struct files_seen){true, (uint64_t)info.st_size, info.st_mtime};
            if (!take(STDIN_FILENO, strtoull(field[2], NULL, 10), strtoll(field[3], NULL, 10), field[1], &seen))
                break;
        } else if (*line == 'd' && field[1]) {
            flush(); /* only once everything from it has its name */
            if (!problems && files_may_change(field[1]) && !files_is_save(field[1]) && files_remove(files.root, field[1]))
                trouble(field[1], reason(errno));
        } else if (*line == 'e' && field[1] && files_may_change(field[1])) {
            const char *leaf;
            int folder = files_folder(files.root, field[1], false, &leaf);
            if (folder >= 0) {
                unlinkat(folder, leaf, AT_REMOVEDIR);
                close(folder);
            }
        }
    }
    /* Half a download is of no use, and the download itself is still there. */
    for (int i = 0; (problems || stop) && i < batched; i++) {
        files_drop(&files, batch[i].stage);
        free(batch[i].path);
        batch[i] = (struct files_item){0};
    }
    if (problems || stop)
        batched = 0;
    flush();
}

static int job(int argc, char **argv)
{
    struct sigaction action = {.sa_handler = on_signal};
    sigaction(SIGTERM, &action, NULL);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (!files_open(&files, FILES_ROOT)) {
        puts(errno == EWOULDBLOCK ? "end\tAnother program is still changing files" : "end\tThe card can't be written");
        return 1;
    }
    const char *what = argv[0];
    if (!strcmp(what, "copy") && argc > 2)
        job_copy(argv + 1, argc - 1, false);
    else if (!strcmp(what, "move") && argc > 2)
        job_copy(argv + 1, argc - 1, true);
    else if (!strcmp(what, "remove") && argc > 1)
        job_remove(argv + 1, argc - 1);
    else if (!strcmp(what, "again") && argc == 2)
        job_again(argv[1]);
    else if (!strcmp(what, "put"))
        job_put();
    else if (!strcmp(what, "folder") && argc == 2) {
        char path[FILES_PATH + 2];
        const char *leaf;
        struct stat info;
        snprintf(path, sizeof(path), "%s/x", argv[1]);
        int fd = -1;
        if (!files_may_change(argv[1]))
            trouble(argv[1], "that name doesn't work");
        else if (!files_stat(files.root, argv[1], &info))
            trouble(argv[1], "that name is taken");
        else if ((fd = files_folder(files.root, path, true, &leaf)) < 0)
            trouble(argv[1], reason(errno));
        if (fd >= 0)
            close(fd);
    } else if (!strcmp(what, "rename") && argc == 3) {
        if (!files_may_change(argv[1]) || !files_may_change(argv[2]) || files_is_save(argv[1]))
            trouble(argv[2], "that name doesn't work");
        else if (files_move(files.root, argv[1], argv[2]))
            trouble(argv[2], errno == EEXIST ? "that name is taken" : reason(errno));
        else
            written++;
    } else
        return 2;
    if (files_settle(files.root) && !problems)
        trouble("", "Couldn't write to the card");
    if (problems > 1)
        printf("end\t%.180s, and %d more\n", problem, problems - 1);
    else
        printf("end\t%s\n", problems ? problem : "");
    fflush(stdout);
    return problems ? 1 : 0;
}

/* ---- The screen ---- */

struct entry {
    const char *name;
    uint64_t size;
    int64_t time;
    bool folder, marked;
};

/* Only real folders need a growable list and copies of the names from readdir. */
static struct entry top[sizeof(files_tops) / sizeof(*files_tops)], *entries;
static int entry_count, root = -1;
static char here[FILES_PATH]; /* "" is the top */
static struct kit_list list;
static char **held; /* what Copy or Move picked up */
static int held_count;
static bool held_moves;
static struct {
    pid_t pid;
    int in, out;
    struct pollfd set;
    char line[2048], name[256], message[256], question[1024];
    size_t size;
    unsigned long long done, all;
    bool fresh;
} work;

static int by_name(const void *a, const void *b)
{
    const struct entry *x = a, *y = b;
    if (x->folder != y->folder)
        return y->folder - x->folder;
    int order = strcasecmp(x->name, y->name);
    return order ? order : strcmp(x->name, y->name);
}

static const char *amount(unsigned long long n)
{
    static char out[24];
    if (n >= 1000000000)
        snprintf(out, sizeof(out), kit_word("%llu.%llu GB"), n / 1000000000, n / 100000000 % 10);
    else {
        /* Up to four digits. KB rounds up, MB rounds down. */
        bool mb = n >= 1000000;
        unsigned value = mb ? (unsigned)(n / 1000000) : (unsigned)((n + 999) / 1000);
        char *p = out + sizeof(out);
        *--p = 0;
        *--p = 'B';
        *--p = mb ? 'M' : 'K';
        *--p = ' ';
        do {
            *--p = '0' + value % 10;
            value /= 10;
        } while (value);
        return p;
    }
    return out;
}

static bool add_entry(int folder, const char *name, size_t path_length, bool *unreadable)
{
    struct stat info;
    /* A path cut short could name another file, so such a name isn't shown. */
    if (path_length + strlen(name) + 2 > FILES_PATH)
        return true;
    if (fstatat(folder, name, &info, AT_SYMLINK_NOFOLLOW)) {
        /* A top folder may be absent, or a file may have just gone away.
         * Report other failures once, after reading the remaining names. */
        if (errno != ENOENT)
            *unreadable = true;
        return true;
    }
    if (!S_ISDIR(info.st_mode) && !S_ISREG(info.st_mode))
        return true;
    if (entries != top) {
        if (entry_count % 256 == 0) {
            struct entry *more = realloc(entries, (size_t)(entry_count + 256) * sizeof(*entries));
            if (!more)
                return false;
            entries = more;
        }
        if (!(name = strdup(name)))
            return false;
    }
    entries[entry_count++] = (struct entry){name, (uint64_t)info.st_size, info.st_mtime, S_ISDIR(info.st_mode), false};
    return true;
}

static void path_of(int row, char out[FILES_PATH])
{
    snprintf(out, FILES_PATH, "%s%s%s", here, *here ? "/" : "", entries[row].name);
}

static void clear_entries(void)
{
    if (entries && entries != top) {
        for (int i = 0; i < entry_count; i++)
            free((void *)entries[i].name);
        free(entries);
    }
    entries = NULL;
    entry_count = 0;
}

static void read_folder(const char *select)
{
    bool unreadable = false;
    size_t path_length = strlen(here);
    clear_entries();
    if (!*here) {
        entries = top;
        for (size_t i = 0; i < sizeof(files_tops) / sizeof(*files_tops); i++)
            add_entry(root, files_tops[i], path_length, &unreadable);
    } else {
        const char *leaf;
        int parent = files_folder(root, here, false, &leaf);
        int fd = parent < 0 ? -1 : openat(parent, leaf, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        DIR *dir = fd < 0 ? NULL : fdopendir(fd);
        if (parent >= 0)
            close(parent);
        bool failed = !dir;
        if (dir) {
            for (;;) {
                errno = 0;
                struct dirent *entry = readdir(dir);
                if (!entry) {
                    failed = errno != 0;
                    break;
                }
                if (entry->d_name[0] != '.' && !add_entry(fd, entry->d_name, path_length, &unreadable)) {
                    failed = true;
                    break;
                }
            }
            closedir(dir);
        } else if (fd >= 0)
            close(fd);
        if (failed) {
            clear_entries();
            unreadable = true;
        }
        if (entry_count)
            qsort(entries, (size_t)entry_count, sizeof(*entries), by_name);
    }
    if (unreadable)
        kit_message("FILES", "Couldn't open it.");
    list.count = entry_count;
    /* Names within a directory are unique, including the top's fixed
     * names. Once the requested exact name is found no later row can
     * change the selection. */
    for (int i = 0; select && i < entry_count; i++)
        if (!strcmp(entries[i].name, select)) {
            list.selected = i;
            break;
        }
}

static const char *row_label(void *data, int row)
{
    static char text[300];
    (void)data;
    const struct entry *item = &entries[row];
    size_t prefix = item->marked ? 2U : 0U;
    size_t limit = sizeof(text) - 1U - prefix;
    size_t length = strnlen(item->name, limit + 1U);
    /* The ordinary name already lives for the whole draw. Decorations
     * keep exactly the old combined-label truncation and terminator. */
    if (!prefix && !item->folder && length <= limit)
        return item->name;
    if (length > limit)
        length = limit;
    if (prefix) {
        text[0] = '*';
        text[1] = ' ';
    }
    memcpy(text + prefix, item->name, length);
    size_t end = prefix + length;
    if (item->folder && end < sizeof(text) - 1U)
        text[end++] = '/';
    text[end] = 0;
    return text;
}

static const char *row_value(void *data, int row)
{
    (void)data;
    return entries[row].folder ? NULL : amount(entries[row].size);
}

static int marked(void)
{
    int count = 0;
    for (int i = 0; i < entry_count; i++)
        count += entries[i].marked;
    return count;
}

/* The count and the kind of status only change when something is marked,
 * picked up or dropped, or a folder opens. No directory scan on a step. */
static bool follows_selection;
static char footer[400];

static size_t selection_text(char text[static sizeof(footer)])
{
    const struct entry *entry = &entries[list.selected];
    time_t t = entry->time;
    struct tm local;
    size_t used = 0;
    if (!entry->folder && localtime_r(&t, &local))
        used = strftime(text, sizeof(footer), "%e %b %Y %H:%M  ", &local);
    if (kit_text_width(entry->name, 3) > KIT_W - 300) {
        size_t n = strnlen(entry->name, sizeof(footer) - used - 1);
        memcpy(text + used, entry->name, n);
        used += n;
    }
    text[used] = 0;
    return used;
}

static void status_count(int count)
{
    follows_selection = false;
    if (held_count)
        snprintf(footer, sizeof(footer), held_count == 1 ? kit_word("START: paste %d item here   SELECT: cancel")
                                                         : kit_word("START: paste %d items here   SELECT: cancel"), held_count);
    else if (count)
        snprintf(footer, sizeof(footer), kit_word("%d selected"), count);
    else if (!entry_count)
        snprintf(footer, sizeof(footer), "This folder is empty");
    else {
        follows_selection = true;
        selection_text(footer);
    }
    kit_status(footer);
}

static void status(void)
{
    status_count(held_count ? 0 : marked());
}

/* Keep the formatting buffer off the path for a repeat at the end of
 * the list and for every move with a selection or paste in progress. */
static __attribute__((noinline)) void change_status(void)
{
    char next[sizeof(footer)];
    size_t used = selection_text(next);
    kit_status_change(footer, next);
    memcpy(footer, next, used + 1);
}

/* With marked or held entries the status is independent of the selection;
 * a held repeat at the end changes nothing at all. */
static bool list_motion(struct kit_event e)
{
    int was = list.selected;
    if (!kit_list_event(&list, e))
        return false;
    if (list.selected != was && follows_selection)
        change_status();
    return true;
}

/* Where this is: the folders down to here small, this one large. A long trail
 * loses its middle, then its start, and keeps the folders nearest to here. */
static void trail(int width)
{
    char *part[64] = {(char *)kit_word("FILES")}, names[FILES_PATH], text[FILES_PATH + 256];
    int count = 1;
    snprintf(names, sizeof(names), "%s", here);
    for (char *at = strtok(names, "/"); at && count < 64; at = strtok(NULL, "/"))
        part[count++] = at;
    const char *last = part[count - 1];
    int room = width - kit_text_width(last, 3);
    /* The whole way, then ever fewer of the nearest folders after the first,
     * then without the first. Dots stand for what is left out. */
    for (int root_kept = 1; count > 1 && root_kept >= 0; root_kept--)
        for (int from = 1; from < count; from++) {
            int length = root_kept ? snprintf(text, sizeof(text), "%s > ", part[0]) : 0;
            if (from > 1 || !root_kept)
                length += snprintf(text + length, sizeof(text) - length, ".. > ");
            for (int i = from; i < count - 1 && length < (int)sizeof(text); i++)
                length += snprintf(text + length, sizeof(text) - length, "%s > ", part[i]);
            int used = kit_text_width(text, 2);
            if (used <= room) {
                kit_text(66, 32, 2, KIT_TEXT, text);
                kit_text_cut(66 + used, 26, width - used, 3, KIT_TEXT, last);
                return;
            }
        }
    /* A name that leaves no room at all: cut it, and still say there is more. */
    if (count > 1)
        kit_text(66, 32, 2, KIT_TEXT, ".. > ");
    int used = count > 1 ? kit_text_width(".. > ", 2) : 0;
    kit_text_cut(66 + used, 26, width - used, 3, KIT_TEXT, last);
}

static void draw(void)
{
    struct statvfs info;
    char room[48] = "";
    kit_page("");
    if (!fstatvfs(root, &info))
        snprintf(room, sizeof(room), "%s free", amount((unsigned long long)info.f_bavail * info.f_frsize));
    kit_text_right(KIT_W - 66, 32, 2, KIT_TEXT, room);
    trail(KIT_W - 132 - (*room ? kit_text_width(room, 2) + 16 : 0));
    kit_list_draw(&list);
    status();
    kit_help(*here ? "A OPEN   X MORE   Y SELECT   B BACK" : "A OPEN   B EXIT");
}

static void work_line(char *line)
{
    char *field[4] = {line, NULL, NULL, NULL};
    if (!strncmp(line, "ask\t", 4)) {
        snprintf(work.question, sizeof(work.question), "%s", line + 4);
        return;
    }
    for (int i = 1; i < 4 && (field[i] = strchr(field[i - 1], '\t')); i++)
        *field[i]++ = 0;
    if (!strcmp(line, "step") && field[3]) {
        work.done = strtoull(field[1], NULL, 10);
        work.all = strtoull(field[2], NULL, 10);
        snprintf(work.name, sizeof(work.name), "%s", field[3]);
        work.fresh = true;
    } else if (!strcmp(line, "end") && field[1])
        snprintf(work.message, sizeof(work.message), "%s", field[1]);
}

static void work_ready(void *data)
{
    (void)data;
    while (work.pid > 0) {
        char c;
        ssize_t n = read(work.out, &c, 1);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0)
            return;
        if (!n) {
            close(work.out);
            close(work.in);
            while (waitpid(work.pid, NULL, 0) < 0 && errno == EINTR)
                ;
            work.pid = 0;
            work.set.fd = -1;
        } else if (c != '\n') {
            if (work.size < sizeof(work.line) - 1)
                work.line[work.size++] = c;
            continue;
        } else {
            work.line[work.size] = 0;
            work.size = 0;
            work_line(work.line);
        }
        kit_post();
    }
}

/* place.py can't tell: "TITLE TAB KEY TAB NAME TAB KEY TAB NAME ..." */
static void answer(void)
{
    char *title = work.question, *keys[64];
    const char *names[65];
    int count = 0;
    char *at = strchr(title, '\t');
    while (at && count < 64) {
        *at++ = 0;
        keys[count] = at;
        if (!(at = strchr(at, '\t')))
            break;
        *at++ = 0;
        names[count++] = at;
        at = strchr(at, '\t');
    }
    int row = kit_choose(title, names, count);
    dprintf(work.in, "%s\n", row < 0 ? "" : keys[row]);
    work.question[0] = 0;
}

/* Runs a job with its progress on the screen. False: it was stopped or failed. */
static bool run(const char *title, const char *const argv[])
{
    bool stopped = false, shown = false;
    memset(&work, 0, sizeof(work));
    work.pid = online_spawn(argv, &work.in, &work.out);
    if (work.pid < 0) {
        kit_message(title, "Couldn't open it.");
        return false;
    }
    work.set = (struct pollfd){work.out, POLLIN, 0};
    kit_watch(&work.set, 1, work_ready, NULL);
    int64_t began = kit_now();
    while (work.pid > 0) {
        /* A quick job shows nothing at all: no flicker for a rename. */
        int64_t elapsed = kit_now() - began;
        if (elapsed > 300) {
            if (!shown) {
                kit_page(title);
                kit_help("B STOP");
                shown = work.fresh = true;
            }
            if (work.fresh) {
                kit_fill(50, 180, KIT_W - 100, 40, KIT_BACK);
                kit_text_cut(50, 180, KIT_W - 100, 3, KIT_TEXT, work.name);
                kit_progress(240, (int)work.done, (int)work.all);
                work.fresh = false;
            }
        }
        if (work.question[0]) {
            answer();
            shown = false;
            elapsed = kit_now() - began;
        }
        /* One deadline until the progress page, then wait for events. */
        struct kit_event e = kit_wait(shown ? -1 : (elapsed > 300 ? 0 : (int)(301 - elapsed)));
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B)) {
            stopped = true;
            kill(work.pid, SIGTERM);
        }
    }
    kit_watch(NULL, 0, NULL, NULL);
    if (work.message[0] && !stopped)
        kit_message(title, work.message);
    const char *changed = getenv("BIRD_CHANGED");
    if (changed && *changed)
        close(open(changed, O_WRONLY | O_CREAT | O_CLOEXEC, 0644));
    return !stopped && !work.message[0];
}

/* The marked rows, or the highlighted one, as "do JOB [FIRST] PATH...". */
static bool run_on(const char *title, const char *job_name, const char *first, char **paths, int count)
{
    const char **argv = calloc((size_t)count + 5, sizeof(*argv));
    int n = 0;
    if (!argv)
        return false;
    argv[n++] = "/proc/self/exe";
    argv[n++] = "do";
    argv[n++] = job_name;
    if (first)
        argv[n++] = first;
    for (int i = 0; i < count; i++)
        argv[n++] = paths[i];
    bool good = run(title, argv);
    free(argv);
    return good;
}

static char **chosen(int *count)
{
    int all = marked();
    char **paths = calloc((size_t)(all ? all : 1) + 1, sizeof(*paths)), path[FILES_PATH];
    *count = 0;
    for (int i = 0; paths && i < entry_count; i++)
        if (all ? entries[i].marked : i == list.selected) {
            path_of(i, path);
            paths[(*count)++] = strdup(path);
        }
    return paths;
}

static void let_go(char **paths, int count)
{
    for (int i = 0; i < count; i++)
        free(paths[i]);
    free(paths);
}

static void forget(void)
{
    let_go(held, held_count);
    held = NULL;
    held_count = 0;
}

static void reread(void)
{
    char name[256] = "";
    if (entry_count)
        snprintf(name, sizeof(name), "%s", entries[list.selected].name);
    read_folder(name);
    draw();
}

/* A new name or place means a game starts without its saves, or with those that
 * already have that name. False: leave it. */
static bool saves_agreed(char **from, int count, const char *folder, const char *name)
{
    char target[FILES_PATH + 260];
    bool leaves = false, takes = false;
    for (int i = 0; i < count; i++) {
        const char *leaf = strrchr(from[i], '/');
        struct stat taken;
        snprintf(target, sizeof(target), "%s/%s", folder, name ? name : leaf ? leaf + 1 : from[i]);
        bool there = !files_stat(root, target, &taken); /* a move gets a number then, a rename is refused */
        leaves = leaves || (!(there && name) && files_leaves_saves(root, from[i], target));
        takes = takes || (!there && files_leaves_saves(root, target, from[i]));
    }
    return (!leaves || kit_confirm("CONTINUE WITHOUT THE SAVES?", "The saves stay with the old name and folder, so the game will start without them. If you move it back, the saves return.", "CONTINUE", "CANCEL")) &&
           (!takes || kit_confirm("USE THE EXISTING SAVES?", "Saves with the new name already exist, and the game will use them. Do they belong to this game?", "USE SAVES", "CANCEL"));
}

static void paste(void)
{
    if (!held_count || !*here || (held_moves && !saves_agreed(held, held_count, here, NULL)))
        return;
    if (run_on(held_moves ? "MOVING" : "COPYING", held_moves ? "move" : "copy", here, held, held_count) || held_moves)
        forget();
    reread();
}

static bool ask_name(const char *title, char name[256])
{
    if (!kit_ask(title, "", name, 256, 0))
        return false;
    for (char *c = name; *c; c++)
        if (*c == '/')
            *c = '_';
    return name[0] != 0;
}

static bool kept_save(const char *path)
{
    const char *end = strstr(path, ".bird-");
    char now[FILES_PATH];
    snprintf(now, sizeof(now), "%.*s", end ? (int)(end - path) : 0, path);
    return end && end[6] && !end[6 + strspn(end + 6, "0123456789")] && files_keeps_old(now);
}

/* Something a game, port or film could be in, lying where the menu doesn't look. */
static bool can_place(const char *path)
{
    return !strncasecmp(path, "Downloads/", 10);
}

static void more(void)
{
    enum { COPY, MOVE, RENAME, REMOVE, FOLDER, PLACE, AGAIN };
    const char *names[8];
    int what[8], count = 0, several = marked(), n;
    char path[FILES_PATH] = "", name[256] = "", target[FILES_PATH + 260];
    bool save = files_is_save(here) || !strcasecmp(here, "Saves");
    if (!*here)
        return;
    if (entry_count) {
        path_of(list.selected, path);
        snprintf(name, sizeof(name), "%s", entries[list.selected].name);
        if (can_place(path)) {
            what[count] = PLACE;
            names[count++] = "Move to the right folder";
        }
        if (!several && kept_save(path)) {
            what[count] = AGAIN;
            names[count++] = "Restore this save";
        }
        what[count] = COPY;
        names[count++] = "Copy";
        if (!save) {
            what[count] = MOVE;
            names[count++] = "Move";
            if (!several) {
                what[count] = RENAME;
                names[count++] = "Rename";
            }
        }
        what[count] = REMOVE;
        names[count++] = "Delete";
    }
    if (!save) {
        what[count] = FOLDER;
        names[count++] = "New folder";
    }
    if (!count)
        return;
    char title[64];
    if (several)
        snprintf(title, sizeof(title), kit_word("%d SELECTED"), several);
    else
        snprintf(title, sizeof(title), "%.40s", *name ? name : "HERE");
    int row = kit_choose(title, names, count);
    if (row < 0)
        return;
    char **paths = chosen(&n);
    switch (what[row]) {
    case COPY:
    case MOVE:
        forget();
        held = paths;
        held_count = n;
        held_moves = what[row] == MOVE;
        for (int i = 0; i < entry_count; i++)
            entries[i].marked = false;
        draw();
        return;
    case RENAME:
        if (ask_name("NEW NAME", name)) {
            snprintf(target, sizeof(target), "%s/%s", here, name);
            char *both[2] = {path, target};
            if (strcmp(path, target) && saves_agreed(both, 1, here, name) && run_on("RENAME", "rename", NULL, both, 2)) {
                read_folder(name);
                draw();
                break;
            }
        }
        reread();
        break;
    case FOLDER:
        name[0] = 0;
        if (ask_name("NEW FOLDER", name)) {
            snprintf(target, sizeof(target), "%s/%s", here, name);
            char *one[1] = {target};
            if (run_on("NEW FOLDER", "folder", NULL, one, 1))
                read_folder(name);
        }
        draw();
        break;
    case REMOVE: {
        char text[400];
        if (n == 1)
            snprintf(text, sizeof(text), "%.200s%s", name, save ? " is progress in a game. It can't come back." : entries[list.selected].folder ? " and all in it. It can't come back." : ". It can't come back.");
        else
            snprintf(text, sizeof(text), "%d items. They can't come back.", n);
        /* A folder of its own name says what goes, the marked one may not be the highlighted. */
        if (kit_confirm("DELETE?", text, "DELETE", "KEEP"))
            run_on("DELETING", "remove", NULL, paths, n);
        reread();
        break;
    }
    case AGAIN:
        if (kit_confirm("RESTORE THIS SAVE?", "Your current save will be kept as an older save.", "RESTORE", "CANCEL"))
            run_on("SAVE", "again", NULL, paths, 1);
        reread();
        break;
    case PLACE: {
        const char **argv = calloc((size_t)n + 6, sizeof(*argv));
        char program[256];
        const char *app = getenv("BIRD_APP");
        snprintf(program, sizeof(program), "%s/lib/place.py", app ? app : ".");
        if (argv) {
            argv[0] = FILES_PYTHON;
            argv[1] = "-IB";
            argv[2] = program;
            argv[3] = FILES_ROOT;
            char self[256];
            ssize_t size = readlink("/proc/self/exe", self, sizeof(self) - 1);
            self[size > 0 ? size : 0] = 0;
            argv[4] = self;
            for (int i = 0; i < n; i++)
                argv[5 + i] = paths[i];
            run("MOVE TO THE RIGHT FOLDER", argv);
            free(argv);
        }
        reread();
        break;
    }
    }
    let_go(paths, n);
}

static void go_in(const char *name)
{
    size_t n = strlen(here);
    snprintf(here + n, sizeof(here) - n, "%s%s", n ? "/" : "", name);
    list.selected = list.top = 0;
    read_folder(NULL);
    draw();
}

static bool go_up(void)
{
    char *slash = strrchr(here, '/'), name[256];
    if (!*here)
        return false;
    snprintf(name, sizeof(name), "%s", slash ? slash + 1 : here);
    *(slash ? slash : here) = 0;
    list.selected = list.top = 0;
    read_folder(name);
    draw();
    return true;
}

/* Open with one file highlighted, such as a finished download. */
static void start_at(const char *start)
{
    char path[FILES_PATH] = "";
    size_t n = strlen(FILES_ROOT);
    if (!strncmp(start, FILES_ROOT "/", n + 1))
        start += n + 1;
    if (files_path_ok(start) && files_top(start) && strchr(start, '/')) {
        snprintf(path, sizeof(path), "%s", start);
        char *slash = strrchr(path, '/');
        *slash = 0;
        snprintf(here, sizeof(here), "%s", path);
        read_folder(slash + 1);
        if (entry_count)
            return;
    }
    here[0] = 0;
    read_folder(NULL);
}

static int screen(const char *start)
{
    if (!kit_open(0)) {
        fputs("files: no card, no panel or no buttons\n", stderr);
        return 1;
    }
    if ((root = open(FILES_ROOT, O_RDONLY | O_DIRECTORY | O_CLOEXEC)) < 0) {
        kit_page("FILES");
        kit_message("FILES", "Couldn't open it.");
        kit_close();
        return 0;
    }
    signal(SIGPIPE, SIG_IGN);
    mkdirat(root, "Downloads", 0755);
    list = (struct kit_list){.label = row_label, .value = row_value};
    if (*start)
        start_at(start);
    else
        read_folder(NULL);
    draw();
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            break;
        if (list_motion(e)) {
            continue;
        }
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_B && !go_up())
            break;
        if (e.code == KIT_A && entry_count && entries[list.selected].folder)
            go_in(entries[list.selected].name);
        else if (e.code == KIT_X || (e.code == KIT_A && entry_count))
            more();
        else if (e.code == KIT_Y && *here && entry_count) {
            entries[list.selected].marked ^= true;
            kit_list_row(&list, list.selected);
            status();
        } else if (e.code == KIT_START)
            paste();
        else if (e.code == KIT_SELECT && held_count) {
            forget();
            status();
        }
    }
    clear_entries();
    forget();
    close(root);
    kit_close();
    return 0;
}

int main(int argc, char **argv)
{
    if (argc > 2 && !strcmp(argv[1], "do"))
        return job(argc - 2, argv + 2);
    return screen(argc > 1 ? argv[1] : "");
}
