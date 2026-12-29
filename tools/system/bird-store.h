/* What the app store does to the card (docs/APPS.md). The screen is
 * bird-store.c.
 *
 * The packages in Bird/apps are the truth and installed.tsv is made from
 * them, so every cut in the middle ends in one of two whole states:
 *   add     the hidden file is checked and synced, then gets its real name,
 *           then the list names it, then an older version goes
 *   remove  its files go, then the package, then the list
 * store_index() finishes whatever a cut left. It runs when the store opens.
 *
 * Every function returns 0, or what to say on the screen. */
#include "bird-app.h"
#include <dirent.h>
#include <poll.h>
#include <signal.h>
#include <sys/mount.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>

typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;
#include "bird-sign.h"

#define STORE_MARGIN (16ull << 20)  /* always left free on the games drive */
#define STORE_PARTIAL ".get-"
#ifndef STORE_SELECTOR
#define STORE_SELECTOR "/flash/extlinux/extlinux.conf"
#endif
#define STORE_CACHE STORAGE "/.cache/bird-store"
#define STORE_CATALOGUE STORE_CACHE "/apps.tsv"
#define STORE_CATALOGUE_TEXT (256 << 10)
#ifndef STORE_URL
#define STORE_URL "https://github.com/danielbuva/birdOS/releases/download/apps/apps.tsv"
#endif
#ifndef STORE_PROTO
#define STORE_PROTO "=https"
#endif
#ifndef STORE_SCOPE
#define STORE_SCOPE "/usr/bin/bird-scope"
#endif
#ifndef STORE_CURL
#define STORE_CURL "/usr/bin/curl"
#endif

#define SAY_STOPPED "STOPPED"
#define SAY_CARD "COULDN'T WRITE TO THE CARD"
#define SAY_SPACE "NOT ENOUGH FREE SPACE"
#define SAY_DAMAGED "THE FILE IS DAMAGED"
#define SAY_UNTRUSTED "NOT SIGNED FOR THIS HANDHELD"
#define SAY_OLDER "A NEWER VERSION IS ALREADY ADDED"
#define SAY_SAME "ALREADY ADDED"
#define SAY_FULL "TOO MANY APPS AND THEMES. REMOVE SOME"
#define SAY_NETWORK "COULDN'T DOWNLOAD THE FILE"
#define SAY_PARTIAL "PART OF THE FILE IS SAVED. TRY AGAIN."

/* Called during long work. False stops it: the person pressed B. */
typedef bool (*store_progress)(const char *what, u64 done, u64 total);
static store_progress store_tick;

/* Tests stop at the Nth change to the card, as a lost battery would. */
static void store_change(void)
{
#ifdef STORE_TEST
    static int count;
    const char *stop = getenv("STORE_CUT");
    if (stop && ++count == atoi(stop))
        _exit(91);
#endif
}

static bool store_sync(const char *path)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    store_change();
    bool ok = fd >= 0 && !syncfs(fd) && !fsync(fd);  /* syncfs leaves the card's own cache. */
    if (fd >= 0)
        close(fd);
    return ok;
}

/* Deleting, as offline.erase does it. Linux frees a file's blocks at its last
 * close, and writes exFAT's map of free blocks before the folder. After a cut
 * between the two a new save could get blocks that an old name still leads to.
 * So the file stays open until its name is off the card. */
static int store_held[64], store_holding;
static char store_held_in[512];  /* the folder of the last one */

static bool store_let_go(void)
{
    bool ok = !store_holding || store_sync(store_held_in);
    while (store_holding)
        close(store_held[--store_holding]);
    return ok;
}

/* A file or an empty folder. Many can share one store_let_go(), which must
 * follow before the program ends. */
static bool store_erase(const char *path, bool folder)
{
    const char *slash = strrchr(path, '/');
    if ((store_holding == sizeof(store_held) / sizeof(*store_held) && !store_let_go()) ||
        !slash || slash - path >= (long)sizeof(store_held_in))
        return false;
    int fd = open(path, O_PATH | O_NOFOLLOW | O_CLOEXEC);  /* holds it, whatever it is */
    if (fd < 0)
        return errno == ENOENT;
    store_change();
    if (folder ? rmdir(path) : unlink(path)) {
        close(fd);
        return false;
    }
    store_held[store_holding++] = fd;
    snprintf(store_held_in, sizeof(store_held_in), "%.*s", (int)(slash - path), path);
    return true;
}

/* One file, or none. */
static bool store_drop(const char *path)
{
    bool gone = store_erase(path, false);
    return store_let_go() && gone;
}

/* The name is on the card when this returns. A file it replaces keeps its
 * blocks until then. */
static bool store_rename(const char *from, const char *to)
{
    char folder[512];
    const char *slash = strrchr(to, '/');
    if (!slash || slash - to >= (long)sizeof(folder))
        return false;
    snprintf(folder, sizeof(folder), "%.*s", (int)(slash - to), to);
    int old = open(to, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (old < 0 && errno != ENOENT)
        return false;
    store_change();
    bool ok = !rename(from, to) && store_sync(folder);
    if (old >= 0)
        close(old);
    return ok;
}

/* A new file's bytes. fsync alone puts the name on the card before the map of
 * free blocks, syncfs the map first. */
static bool store_settle(int fd)
{
    return !syncfs(fd) && !fsync(fd);
}

/* A new file. What a cut left there is not emptied but dropped. */
static int store_create(const char *path)
{
    if (!store_drop(path))
        return -1;
    store_change();
    return open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0644);
}

static bool store_folders(const char *path, mode_t mode)
{
    char at[512];
    if (strlen(path) >= sizeof(at))
        return false;
    strcpy(at, path);
    for (char *p = at + 1; ; p++) {
        char c = *p;
        if (c && c != '/')
            continue;
        *p = 0;
        if (mkdir(at, c ? 0755 : mode) && errno != EEXIST)
            return false;
        *p = c;
        if (!c)
            return true;
    }
}

static u64 store_free(void)
{
#ifdef STORE_TEST
    const char *space = getenv("STORE_FREE");
    if (space)
        return strtoull(space, NULL, 10);
#endif
    struct statvfs v;
    return statvfs(DATA, &v) ? 0 : (u64)v.f_bavail * v.f_frsize;
}

/* ---- trust ---- */
static struct key store_keys[3];
static int store_key_count;

/* One to three PEM public keys, the only form openssl writes for RSA with
 * exponent 65537. They belong to the signed build. */
static bool store_trust(const char *path)
{
    static const char begin[] = "-----BEGIN PUBLIC KEY-----\n", end[] = "-----END PUBLIC KEY-----";
    static const char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    char text[8192];
    store_key_count = 0;
    if (app_load(path, text, sizeof(text)) <= 0)
        return false;
    for (char *at = text; (at = strstr(at, begin)); ) {
        u8 der[600];
        size_t n = 0;
        u32 bits = 0;
        int have = 0;
        char *stop = strstr(at += sizeof(begin) - 1, end);
        if (!stop || store_key_count == 3)
            return (store_key_count = 0);
        for (; at < stop; at++) {
            const char *digit = strchr(digits, *at);
            if (*at == '\n' || *at == '=')
                continue;
            if (!digit)
                return (store_key_count = 0);
            bits = bits << 6 | (u32)(digit - digits);
            if ((have += 6) >= 8) {
                have -= 8;
                if (n == sizeof(der))
                    return (store_key_count = 0);
                der[n++] = (u8)(bits >> have);
            }
        }
        if (n < 294 || (n - 38 != 256 && n - 38 != 384 && n - 38 != 512) || der[32] || !(der[33] & 0x80) ||
            memcmp(der + n - 5, "\2\3\1\0\1", 5) || memcmp(der + 4, "\x30\x0d\x06\x09\x2a\x86\x48\x86\xf7\x0d\1\1\1", 13))
            return (store_key_count = 0);
        store_keys[store_key_count].bytes = (u32)(n - 38);
        memcpy(store_keys[store_key_count++].modulus, der + 33, n - 38);
    }
    return store_key_count > 0;
}

static bool store_signed(const struct app_package *p)
{
    struct sha s;
    u8 digest[32];
    sha_start(&s);
    sha_add(&s, (const u8 *)p->text, p->text_bytes);
    sha_end(&s, digest);
    for (int i = 0; i < store_key_count; i++)
        if (signed_by(&store_keys[i], digest, p->signature, p->signature_bytes))
            return true;
    return false;
}

/* ---- packages ---- */
struct store_app {
    char id[APP_ID + 1], version[16], name[20];
    unsigned long number;
};

static bool store_about(const struct app_package *p, struct store_app *a)
{
    char number[12];
    memset(a, 0, sizeof(*a));
    return app_value(p->text, "id", a->id, sizeof(a->id)) && app_id_ok(a->id) &&
           app_value(p->text, "number", number, sizeof(number)) && (a->number = app_number(number)) &&
           app_value(p->text, "version", a->version, sizeof(a->version)) &&
           app_value(p->text, "name", a->name, sizeof(a->name));
}

static bool store_hex(const u8 digest[32], const char *hex)
{
    char text[65];
    for (int i = 0; i < 32; i++)
        snprintf(text + 2 * i, 3, "%02x", digest[i]);
    return !strcmp(text, hex);
}

/* Read bytes of from, and copy them when to is a file. */
static const char *store_hash(int from, int to, u64 bytes, const char *what, struct sha *s)
{
    static u8 buffer[1 << 18];
    for (u64 done = 0; done < bytes; ) {
        size_t want = bytes - done < sizeof(buffer) ? (size_t)(bytes - done) : sizeof(buffer);
        ssize_t n = pread(from, buffer, want, (off_t)done);
        if (n <= 0)
            return SAY_DAMAGED;
        if (s)
            sha_add(s, buffer, (u64)n);
        if (to >= 0) {
            store_change();
            if (write(to, buffer, (size_t)n) != n)
                return errno == ENOSPC ? SAY_SPACE : SAY_CARD;
        }
        done += (u64)n;
        if (store_tick && !store_tick(what, done, bytes))
            return SAY_STOPPED;
    }
    return NULL;
}

/* Signature, format and every byte of the image. */
static const char *store_check(int fd, struct app_package *p, struct store_app *a)
{
    char hex[68];
    struct sha s;
    u8 digest[32];
    if (!app_read(fd, p))
        return SAY_DAMAGED;
    if (!store_signed(p))
        return SAY_UNTRUSTED;
    if (!store_about(p, a) || !app_value(p->text, "sha256", hex, sizeof(hex)))
        return SAY_DAMAGED;
    /* What the card holds, not what is still in memory. */
    posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED);
    sha_start(&s);
    const char *why = store_hash(fd, -1, p->image_bytes, "CHECKING", &s);
    sha_end(&s, digest);
    return why ? why : store_hex(digest, hex) ? NULL : SAY_DAMAGED;
}

/* Bird/apps/<id>-<number>.birdapp */
static bool store_name(const char *name, char id[APP_ID + 1], unsigned long *number)
{
    char text[APP_ID + 12];
    size_t n = strlen(name);
    if (n <= 8 || n - 8 >= sizeof(text) || strcmp(name + n - 8, ".birdapp"))
        return false;
    memcpy(text, name, n - 8);
    text[n - 8] = 0;
    char *dash = strrchr(text, '-');
    if (!dash || !(*number = app_number(dash + 1)))
        return false;
    *dash = 0;
    if (!app_id_ok(text))
        return false;
    strcpy(id, text);
    return true;
}

/* ---- the list ---- */
/* at, len: its lines, once it is in the list. */
struct store_found { char id[APP_ID + 1]; unsigned long number; size_t at, len; int rank; bool read; };

/* A row kept from the old list after a read error is no proof that
 * its package can replace another copy. Package numbers start at 1. */
static unsigned long store_confirmed(const struct store_found *found, size_t count, const char *id)
{
    for (size_t i = 0; i < count; i++)
        if (found[i].len && found[i].read && !strcmp(found[i].id, id))
            return found[i].number;
    return 0;
}

static int store_order(const void *a, const void *b)
{
    const struct store_found *x = a, *y = b;
    int c = strcmp(x->id, y->id);
    return c ? c : x->number < y->number ? 1 : -1;
}

static bool store_put(char *out, size_t *used, int *lines, const char *text)
{
    size_t n = strlen(text);
    if (*used + n + 32 > APP_LIST_TEXT) /* the left and end lines too */
        return false;
    memcpy(out + *used, text, n + 1);
    *used += n;
    ++*lines;
    return true;
}

/* The lines of one package. */
static bool store_lines(const struct app_package *p, const struct store_app *a,
                        char *out, size_t *used, int *lines, int *rows)
{
    char line[600], text[700], name[20], *field[APP_FIELDS];
    const char *at = p->text;
    int n;
    for (n = 0; a->name[n]; n++)
        name[n] = a->name[n] >= 'a' && a->name[n] <= 'z' ? (char)(a->name[n] - 32) : a->name[n];
    name[n] = 0;
    snprintf(text, sizeof(text), "app\t%s\t%lu\t%s\t%llu\t%s\n", a->id, a->number, a->version,
             (unsigned long long)p->file_bytes, name);
    if (!store_put(out, used, lines, text))
        return false;
    while ((n = app_line(&at, "row", line, sizeof(line), field))) {
        if (n < 3 || n > 4 || ++*rows > APP_MOST)
            return false;
        snprintf(text, sizeof(text), "row\t%s%s%s\t%s\t%s\n", a->id, n == 4 ? "/" : "", n == 4 ? field[3] : "",
                 field[1], field[2]);
        if (!store_put(out, used, lines, text))
            return false;
    }
    static const char *const others[] = { "on", "use", "opens" };
    for (size_t i = 0; i < sizeof(others) / sizeof(*others); i++)
        for (at = p->text; (n = app_line(&at, others[i], line, sizeof(line), field)); ) {
            snprintf(text, sizeof(text), "%s\t%s\t%s%s%s%s%s\n", field[0], a->id, field[1], n > 2 ? "\t" : "",
                     n > 2 ? field[2] : "", n > 3 ? "\t" : "", n > 3 ? field[3] : "");
            if (!store_put(out, used, lines, text))
                return false;
        }
    return true;
}

/* The lines that an app has in a list already. */
static bool store_lines_of(const char *list, const char *id, char *out, size_t *used, int *lines, int *rows)
{
    size_t length = strlen(id);
    bool there = false;
    for (const char *at = list, *end; (end = strchr(at, '\n')); at = end + 1) {
        char line[800];
        const char *owner = memchr(at, '\t', (size_t)(end - at));
        if (!owner || strncmp(owner + 1, id, length) || !strchr("\t/\n", owner[1 + length]) ||
            (size_t)snprintf(line, sizeof(line), "%.*s", (int)(end + 1 - at), at) >= sizeof(line))
            continue;
        if (!store_put(out, used, lines, line))
            return false;
        *rows += !strncmp(line, "row\t", 4);
        there = true;
    }
    return there;
}

static const char *store_write(const char *path, const char *text)
{
    char temp[512];
    const char *slash = strrchr(path, '/');
    size_t n = strlen(text);
    snprintf(temp, sizeof(temp), "%.*s/.new-%s", (int)(slash - path), path, slash + 1);
    int fd = store_create(temp);
    if (fd < 0)
        return SAY_CARD;
    bool ok = write(fd, text, n) == (ssize_t)n && store_settle(fd);
    if (close(fd) || !ok || !store_rename(temp, path)) {
        store_drop(temp);
        return SAY_CARD;
    }
    return NULL;
}

static void store_unmount(const char *id, unsigned long number)
{
    char path[160];
    /* Its programs that stay (bird-app-run.h) end first. */
    static const char *const stay[] = { "waiting", "wifi" };
    bool there = false;
    for (int i = 0; i < 2; i++) {
        snprintf(path, sizeof(path), "/sys/fs/cgroup/system.slice/bird-hook-%s-%s.scope", stay[i], id);
        there |= !access(path, F_OK);
    }
    if (there) {
        snprintf(path, sizeof(path), "app-%s", id);
        pid_t pid = fork();
        if (!pid) {
            execl(STORE_SCOPE, "bird-scope", "hook", "stop", path, (char *)NULL);
            _exit(127);
        }
        if (pid > 0)
            waitpid(pid, NULL, 0);
    }
    snprintf(path, sizeof(path), APP_MOUNTS "/%s-%lu", id, number);
    if (!umount2(path, MNT_DETACH))
        rmdir(path);
}

/* The look the next start shows, from the line of the boot selector that names
 * its file (themes.py writes it), or nothing. The two made themes are drawn by
 * an app each. */
static void store_chosen(char id[APP_ID + 1])
{
    static char text[4096];
    const char *at, *end;
    *id = 0;
    if (app_load(STORE_SELECTOR, text, sizeof(text)) <= 0 || !(at = strstr(text, "/bird-menu/")) ||
        !(at = strchr(at + strlen("/bird-menu/"), '/')) || !(end = strstr(++at, ".cpio.gz")))
        return;
    while (end > at && end[-1] >= '0' && end[-1] <= '9')
        end--;
    if (end - at < 2 || end[-1] != '-' || end - at > APP_ID + 1)
        return;
    snprintf(id, APP_ID + 1, "%.*s", (int)(end - at - 1), at);
    if (!strcmp(id, "own-theme"))
        strcpy(id, "plumage");
    else if (!strcmp(id, "own-theme-made"))
        strcpy(id, "wren");
}

/* Who gets a place first when not all fit: the chosen look, then apps that do
 * something by themselves (an "on", "use" or "opens" line), then what the list
 * had already, then the rest. */
static int store_rank(const struct store_found *f, const char *old, const char *chosen, struct app_package *p)
{
    static const char *const does[] = { "on", "use", "opens" };
    char path[512], line[600], *field[APP_FIELDS];
    unsigned long number;
    uint64_t bytes;
    if (!strcmp(f->id, chosen))
        return 0;
    app_file(path, sizeof(path), f->id, f->number);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    bool read = fd >= 0 && app_read(fd, p);
    if (fd >= 0)
        close(fd);
    for (size_t i = 0; read && i < sizeof(does) / sizeof(*does); i++) {
        const char *at = p->text;
        if (app_line(&at, does[i], line, sizeof(line), field))
            return 1;
    }
    return *old && app_find(old, f->id, &number, &bytes) ? 2 : 3;
}

/* Make the list agree with the packages, and finish what a cut left behind.
 * Each package that fits is listed, by rank and then the alphabet, and a
 * "left" line counts those that did not. */
static const char *store_index(void)
{
    static struct app_package p;
    static char old[APP_LIST_TEXT + 1], lines_text[APP_LIST_TEXT + 1], text[APP_LIST_TEXT + 1];
    static struct store_found found[512]; /* a card can hold far more than are listed, and two versions of each */
    size_t count = 0, used = strlen("bird-apps 1\n");
    int lines = 0, rows = 0, apps = 0, left = 0;
    char path[512];
    if (!store_folders(APP_DIR, 0755))
        return SAY_CARD;
    errno = 0;
    if (!app_list(old)) {
        if (errno && errno != ENOENT)   /* it is there, and is not made again without what it says */
            return SAY_CARD;
        *old = 0;
    }
    DIR *dir = opendir(APP_DIR);
    struct dirent *e;
    if (!dir)
        return SAY_CARD;
    while ((errno = 0, e = readdir(dir)))
        if (count < sizeof(found) / sizeof(*found) && store_name(e->d_name, found[count].id, &found[count].number)) {
            found[count].len = 0;
            count++;
        }
    bool unread = errno;
    closedir(dir);
    if (unread)
        return SAY_CARD;
    qsort(found, count, sizeof(*found), store_order);
    char chosen[APP_ID + 1];
    store_chosen(chosen);
    for (size_t i = 0; i < count; i++) /* one rank for all of a name, so the newest is tried first */
        found[i].rank = i && !strcmp(found[i].id, found[i - 1].id) ? found[i - 1].rank
                                                                  : store_rank(&found[i], old, chosen, &p);
    for (int pass = 0; pass < 4; pass++) {
        const char *done = "", *full = "";
        for (size_t i = 0; i < count; i++) {
            struct store_app a;
            unsigned long number = 0;
            uint64_t bytes = 0;
            bool listed = *old && app_find(old, found[i].id, &number, &bytes);
            if (found[i].rank != pass || !strcmp(found[i].id, done))
                continue;  /* or older than one that is whole */
            app_file(path, sizeof(path), found[i].id, found[i].number);
            errno = 0;
            int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
            listed = listed && number == found[i].number;
            /* One the list already names was checked when it came. While the card
             * doesn't give it back, it stays in the list as it was. */
            const char *why = NULL;
            bool as_before = false;
            if (fd < 0)
                as_before = listed && errno != ENOENT;
            else if (listed) {
                if (!app_read(fd, &p)) {
                    as_before = errno;
                    why = SAY_DAMAGED;
                } else if (p.file_bytes != bytes)       /* the package or the list is wrong */
                    why = store_check(fd, &p, &a);
                else if (!store_about(&p, &a))
                    why = SAY_DAMAGED;
            } else {
                why = store_check(fd, &p, &a);
            }
            if (fd >= 0)
                close(fd);
            else if (!as_before)
                continue;
            if (as_before) {
                why = NULL;
                strcpy(a.id, found[i].id);
                a.number = number;
            }
            if (why && !strcmp(why, SAY_STOPPED))
                return why;
            if (why || strcmp(a.id, found[i].id) || a.number != found[i].number)
                continue;
            size_t before = used;
            int lines_before = lines, rows_before = rows;
            if (apps == APP_MOST || !(as_before ? store_lines_of(old, a.id, lines_text, &used, &lines, &rows) :
                                      store_lines(&p, &a, lines_text, &used, &lines, &rows))) {
                used = before;
                lines = lines_before;
                rows = rows_before;
                /* An older one of it may still fit. */
                if (strcmp(found[i].id, full))
                    left++;
                full = found[i].id;
                continue;
            }
            found[i].at = before;
            found[i].len = used - before;
            found[i].read = !as_before;
            apps++;
            done = found[i].id;
            if (!strcmp(full, done))
                left--;
        }
    }
    size_t n = strlen("bird-apps 1\n");
    memcpy(text, "bird-apps 1\n", n);
    for (size_t i = 0; i < count; i++)
        if (found[i].len) {
            memcpy(text + n, lines_text + found[i].at, found[i].len);
            n += found[i].len;
        }
    if (left) {
        n += (size_t)snprintf(text + n, sizeof(text) - n, "left\t%d\n", left);
        lines++;
    }
    snprintf(text + n, sizeof(text) - n, "end\t%d\n", lines);
    const char *problem = left ? SAY_FULL : NULL;
    if (strcmp(text, old)) {
        const char *why = store_write(APP_LIST, text);
        if (why)
            return why;
    }
    /* Only now that the list names a readable newer one. */
    for (size_t i = 0; i < count; i++) {
        if (found[i].number < store_confirmed(found, count, found[i].id)) {
            store_unmount(found[i].id, found[i].number);
            app_file(path, sizeof(path), found[i].id, found[i].number);
            store_erase(path, false);
        }
    }
    /* A copy or download that a cut left, of what is in by now. */
    dir = opendir(APP_DIR);
    while (dir && (e = readdir(dir))) {
        struct store_found one;
        if (!strncmp(e->d_name, STORE_PARTIAL, sizeof(STORE_PARTIAL) - 1) &&
            store_name(e->d_name + sizeof(STORE_PARTIAL) - 1, one.id, &one.number) &&
            one.number <= store_confirmed(found, count, one.id)) {
            snprintf(path, sizeof(path), APP_DIR "/%s", e->d_name);
            store_erase(path, false);
        }
    }
    if (dir)
        closedir(dir);
    store_let_go();
    return problem;
}

/* ---- adding ---- */
static void store_partial(char *path, size_t size, const char *id, unsigned long number)
{
    snprintf(path, size, APP_DIR "/" STORE_PARTIAL "%s-%lu.birdapp", id, number);
}

/* Would the list still hold everything? Asked before a new app gets its name,
 * so it can never push out one that is already there. */
static bool store_fits(const struct app_package *p, const struct store_app *a)
{
    static char old[APP_LIST_TEXT + 1], text[APP_LIST_TEXT + 1];
    char line[600], *field[APP_FIELDS], id[APP_ADDRESS + 1];
    size_t used = 12;
    int lines = 0, rows = 0, apps = 1;
    if (!app_list(old))
        return true;
    for (const char *at = old + used; *at; at = strchr(at, '\n') + 1) {
        const char *one = at;
        size_t n = strcspn(at, "\n") + 1;
        char key[8];
        if (n >= sizeof(line) || sscanf(at, "%7[a-z]\t", key) != 1 || app_line(&one, key, line, sizeof(line), field) < 3)
            continue;
        snprintf(id, sizeof(id), "%.*s", (int)strcspn(field[1], "/"), field[1]);
        if (!strcmp(id, a->id))
            continue;
        used += n;
        rows += !strcmp(key, "row");
        apps += !strcmp(key, "app");
    }
    return apps <= APP_MOST && used < APP_LIST_TEXT && store_lines(p, a, text, &used, &lines, &rows);
}

/* An update may bring an extra file under the old name. By its size alone the
 * old one would pass for it, so it goes before the new package is there. */
static void store_extra_changed(const char *id, const char *now)
{
    static struct app_package old;
    static char list[APP_LIST_TEXT + 1];
    char path[512], line[1200], other[1200], *f[APP_FIELDS], *g[APP_FIELDS];
    const char *at, *next;
    unsigned long number;
    uint64_t bytes;
    if (!app_list(list) || !app_find(list, id, &number, &bytes))
        return;
    app_file(path, sizeof(path), id, number);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    bool ok = fd >= 0 && app_read(fd, &old);
    if (fd >= 0)
        close(fd);
    for (at = now; ok && app_line(&at, "get", line, sizeof(line), f) == 7; )
        for (next = old.text; app_line(&next, "get", other, sizeof(other), g) == 7; )
            if (!strcmp(f[3], g[3]) && strcmp(f[5], g[5]) && app_path_ok(f[3])) {
                snprintf(path, sizeof(path), APP_FILES "/%s/%s", id, f[3]);
                store_drop(path);
            }
}

/* A checked hidden file becomes the app. */
static const char *store_publish(const char *partial, const struct store_app *a)
{
    static struct app_package p;
    static char text[APP_LIST_TEXT + 1];
    struct store_app now;
    char path[512];
    unsigned long number;
    uint64_t bytes;
    int fd = open(partial, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return SAY_CARD;
    store_change();
    const char *why = !store_settle(fd) ? SAY_CARD : store_check(fd, &p, &now);
    close(fd);
    if (!why && (strcmp(now.id, a->id) || now.number != a->number))
        why = SAY_DAMAGED;
    if (!why && !store_fits(&p, a))
        why = SAY_FULL;
    if (why) {
        if (strcmp(why, SAY_STOPPED))
            store_drop(partial);
        return why;
    }
    store_extra_changed(a->id, p.text);
    app_file(path, sizeof(path), a->id, a->number);
    if (!store_rename(partial, path))
        return SAY_CARD;
    why = store_index();
    /* Another app may be the one that doesn't fit. */
    if (app_list(text) && app_find(text, a->id, &number, &bytes) && number == a->number)
        return NULL;
    store_drop(path);
    return why ? why : SAY_CARD;
}

/* 0 when this number may be installed. */
static const char *store_newer(const struct store_app *a)
{
    static char text[APP_LIST_TEXT + 1];
    unsigned long number;
    uint64_t bytes;
    if (!app_list(text) || !app_find(text, a->id, &number, &bytes))
        return NULL;
    return number == a->number ? SAY_SAME : number > a->number ? SAY_OLDER : NULL;
}

/* From a file somebody copied to the card. It goes once the app is in. */
static const char *store_add(const char *source)
{
    static struct app_package p;
    struct store_app a;
    char partial[512];
    int from = open(source, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (from < 0)
        return SAY_DAMAGED;
    const char *why = !app_read(from, &p) ? SAY_DAMAGED : !store_signed(&p) ? SAY_UNTRUSTED :
                      !store_about(&p, &a) ? SAY_DAMAGED : store_newer(&a);
    if (!why && store_free() < p.file_bytes + STORE_MARGIN)
        why = SAY_SPACE;
    if (!why && !store_folders(APP_DIR, 0755))
        why = SAY_CARD;
    if (!why) {
        store_partial(partial, sizeof(partial), a.id, a.number);
        int to = store_create(partial);
        why = to < 0 ? SAY_CARD : store_hash(from, to, p.file_bytes, "COPYING", NULL);
        if (to >= 0 && close(to) && !why)
            why = SAY_CARD;
        if (why)
            store_drop(partial);
        else
            why = store_publish(partial, &a);
    }
    close(from);
    if (!why)
        store_drop(source);
    return why;
}

/* ---- the network ---- */
/* One https file to path, continuing what is there. Only size is known here:
 * the caller checks the bytes. */
static const char *store_curl(const char *url, const char *path, u64 bytes, const char *what)
{
    struct stat st;
    int status = 0;
    for (int attempt = 0; attempt < 4; attempt++) {
        if (attempt)
            for (int i = 0; i < 10 * attempt; i++) {
                if (store_tick && !store_tick("TRYING AGAIN", 0, 0))
                    return SAY_STOPPED;
                usleep(100000);
            }
        if (bytes && !stat(path, &st) && (u64)st.st_size == bytes)
            return NULL;
        if (bytes && !stat(path, &st) && (u64)st.st_size > bytes)
            store_drop(path);
        char most[24];
        snprintf(most, sizeof(most), "%llu", bytes ? bytes : (u64)STORE_CATALOGUE_TEXT);
        store_change();
        pid_t pid = fork();
        if (!pid) {
            sigset_t none;
            sigemptyset(&none);
            sigprocmask(SIG_SETMASK, &none, NULL);
            int null = open("/dev/null", O_RDWR);
            dup2(null, 0);
            dup2(null, 1);
            /* bytes known: go on where the last try stopped. */
            execl(STORE_CURL, "curl", "-q", "-fsSL", "--proto", STORE_PROTO, "--proto-redir", STORE_PROTO,
                  "-A", "birdOS", "--connect-timeout", "15", "--speed-limit", "1", "--speed-time", "20",
                  "--max-filesize", most, "-o", path, "--url", url, bytes ? "-C" : NULL, "-", (char *)NULL);
            _exit(127);
        }
        if (pid < 0)
            return SAY_NETWORK;
        while (waitpid(pid, &status, WNOHANG) == 0) {
            u64 done = stat(path, &st) ? 0 : (u64)st.st_size;
            if ((store_tick && !store_tick(what, done, bytes)) || (bytes && done > bytes)) {
                kill(pid, SIGTERM);
                waitpid(pid, &status, 0);
                if (bytes && done > bytes) {
                    store_drop(path);
                    return SAY_DAMAGED;
                }
                return SAY_STOPPED;
            }
            usleep(50000);
        }
        int code = WIFEXITED(status) ? WEXITSTATUS(status) : 1;
        if (!code && !stat(path, &st) && (!bytes || (u64)st.st_size == bytes))
            return NULL;
        if (code == 33 || code == 36 || code == 63)  /* it can't go on in the middle, or is too long */
            store_drop(path);
        else if (code == 23)
            return store_free() < STORE_MARGIN ? SAY_SPACE : SAY_CARD;
        else if (code == 22)
            break;  /* The server refused this request. It may be temporary. */
        else if (code == 127)
            return "THIS CARD HAS NO WI-FI PART";
    }
    /* Only a download with a known size can continue on the next try. */
    if (bytes && !lstat(path, &st) && S_ISREG(st.st_mode) && st.st_size > 0 && (u64)st.st_size < bytes)
        return SAY_PARTIAL;
    return SAY_NETWORK;
}

/* Fetch one file with a known size and hash into its hidden name. A continued
 * file that turns out wrong is fetched once more from its beginning. */
static const char *store_fetch(const char *url, const char *path, u64 bytes, const char *hex)
{
    struct stat st;
    u64 have = stat(path, &st) ? 0 : (u64)st.st_size;
    if (bytes > have && store_free() < bytes - have + STORE_MARGIN)
        return SAY_SPACE;
    for (;;) {
        struct sha s;
        u8 digest[32];
        const char *why = store_curl(url, path, bytes, "DOWNLOADING");
        if (why)
            return why;
        int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (fd < 0)
            return SAY_CARD;
        sha_start(&s);
        why = store_hash(fd, -1, bytes, "CHECKING", &s);
        sha_end(&s, digest);
        close(fd);
        if (why || store_hex(digest, hex))
            return why;
        store_drop(path);
        if (!have)
            return SAY_DAMAGED;
        have = 0;
    }
}

/* The list of all apps. The last whole one stays until a new one is whole. */
static const char *store_refresh(void)
{
    static char text[STORE_CATALOGUE_TEXT + 1];
    if (!store_folders(STORE_CACHE, 0755))
        return SAY_CARD;
    unlink(STORE_CACHE "/.get");
    const char *why = store_curl(STORE_URL, STORE_CACHE "/.get", 0, "LOOKING FOR APPS");
    if (!why && (app_load(STORE_CACHE "/.get", text, sizeof(text)) <= 0 || !app_whole(text, "bird-catalogue\t1\n")))
        why = SAY_DAMAGED;
    if (!why && rename(STORE_CACHE "/.get", STORE_CATALOGUE))
        why = SAY_CARD;
    unlink(STORE_CACHE "/.get");
    return why;
}

struct store_offer {
    struct store_app app;
    u64 bytes;
    char hex[65], url[400];
};

static bool store_offered(const char *catalogue, const char *id, struct store_offer *o)
{
    char line[1200], *f[APP_FIELDS];
    const char *at = catalogue;
    int n;
    while ((n = app_line(&at, "app", line, sizeof(line), f)))
        if (n == 11 && !strcmp(f[1], id)) {
            memset(o, 0, sizeof(*o));
            snprintf(o->app.id, sizeof(o->app.id), "%s", f[1]);
            snprintf(o->app.version, sizeof(o->app.version), "%s", f[3]);
            snprintf(o->app.name, sizeof(o->app.name), "%s", f[6]);
            snprintf(o->hex, sizeof(o->hex), "%s", f[5]);
            snprintf(o->url, sizeof(o->url), "%s", f[10]);
            o->app.number = app_number(f[2]);
            o->bytes = strtoull(f[4], NULL, 10);
            return app_id_ok(o->app.id) && o->app.number && o->bytes && strlen(f[10]) < sizeof(o->url);
        }
    return false;
}

/* Hidden files of other versions of this app. */
static void store_sweep(const char *id, unsigned long number)
{
    DIR *dir = opendir(APP_DIR);
    struct dirent *e;
    char found[APP_ID + 1], path[512];
    unsigned long n;
    while (dir && (e = readdir(dir)))
        if (!strncmp(e->d_name, STORE_PARTIAL, sizeof(STORE_PARTIAL) - 1) &&
            store_name(e->d_name + sizeof(STORE_PARTIAL) - 1, found, &n) && !strcmp(found, id) && n != number) {
            store_partial(path, sizeof(path), found, n);
            store_erase(path, false);
        }
    if (dir)
        closedir(dir);
    store_let_go();
}

static const char *store_download(const struct store_offer *o)
{
    char partial[512];
    const char *why = store_newer(&o->app);
    if (!why && !store_folders(APP_DIR, 0755))
        why = SAY_CARD;
    if (why)
        return why;
    store_sweep(o->app.id, o->app.number);
    store_partial(partial, sizeof(partial), o->app.id, o->app.number);
    why = store_fetch(o->url, partial, o->bytes, o->hex);
    return why ? why : store_publish(partial, &o->app);
}

/* ---- extra files ---- */
/* f: get GROUP LABEL FILE SIZE SHA256 URL, from a signed app.tsv. */
static bool store_extra_there(const char *id, char *const f[])
{
    char path[512];
    struct stat st;
    snprintf(path, sizeof(path), APP_FILES "/%s/%s", id, f[3]);
    return app_path_ok(f[3]) && !stat(path, &st) && S_ISREG(st.st_mode) &&
           (u64)st.st_size == strtoull(f[4], NULL, 10);
}

static const char *store_extra(const char *id, char *const f[])
{
    char path[512], partial[600], beside[512];
    struct stat st;
    u64 bytes = strtoull(f[4], NULL, 10);
    if (!app_path_ok(f[3]) || !bytes)
        return SAY_DAMAGED;
    if (store_extra_there(id, f))
        return NULL;
    snprintf(path, sizeof(path), APP_FILES "/%s/%s", id, f[3]);
    char *slash = strrchr(path, '/');
    *slash = 0;
    bool ok = store_folders(path, 0755);
    *slash = '/';
    if (!ok)
        return SAY_CARD;
    snprintf(partial, sizeof(partial), "%.*s/" STORE_PARTIAL "%s", (int)(slash - path), path, slash + 1);
    /* Copied to the card beside the package: check it and take it over. */
    snprintf(beside, sizeof(beside), DATA "/%s", slash + 1);
    if (!lstat(beside, &st) && S_ISREG(st.st_mode) && (u64)st.st_size == bytes) {
        if (!store_rename(beside, partial))
            return SAY_CARD;
    }
    const char *why = store_fetch(f[6], partial, bytes, f[5]);
    if (why)
        return why;
    int fd = open(partial, O_RDWR | O_CLOEXEC);
    store_change();
    ok = fd >= 0 && store_settle(fd);
    if (fd >= 0)
        close(fd);
    return ok && store_rename(partial, path) ? NULL : SAY_CARD;
}

/* ---- removing ---- */
/* store_let_go() follows. */
static bool store_clear(const char *path)
{
    struct stat st;
    char at[1024];
    struct dirent *e;
    if (lstat(path, &st))
        return errno == ENOENT;
    if (!S_ISDIR(st.st_mode))
        return store_erase(path, false);
    DIR *dir = opendir(path);
    bool ok = dir;
    while (ok && (e = readdir(dir)))
        if (strcmp(e->d_name, ".") && strcmp(e->d_name, ".."))
            ok = (size_t)snprintf(at, sizeof(at), "%s/%s", path, e->d_name) < sizeof(at) && store_clear(at);
    if (dir)
        closedir(dir);
    return ok && store_erase(path, true);
}

/* The package and what can be fetched again. Settings only when asked, and the
 * person's own folders never. */
static const char *store_remove(const char *id, bool settings)
{
    char path[512], found[APP_ID + 1];
    unsigned long number;
    struct dirent *e;
    if (!app_id_ok(id))
        return SAY_DAMAGED;
    store_sweep(id, 0);
    /* Its programs end first. Then its files go, and the package last: after a
     * cut the app is still in the list, and removing it again finishes. */
    for (int gone = 0; gone < 2; gone++) {
        bool ok = true;
        DIR *dir = opendir(APP_DIR);
        while (dir && (e = readdir(dir)))
            if (store_name(e->d_name, found, &number) && !strcmp(found, id)) {
                app_file(path, sizeof(path), id, number);
                if (gone)
                    ok &= store_erase(path, false);
                else
                    store_unmount(id, number);
            }
        if (dir)
            closedir(dir);
        if (!gone) {
            snprintf(path, sizeof(path), APP_FILES "/%s", id);
            ok = store_clear(path);
            if (settings) {
                ok &= store_let_go();  /* the settings are on another drive */
                snprintf(path, sizeof(path), APP_HOMES "/%s", id);
                ok &= store_clear(path);
            }
        }
        if (!store_let_go() || !ok)
            return SAY_CARD;
    }
    const char *why = store_index();
    return why && strcmp(why, SAY_FULL) ? why : NULL;
}

/* ---- languages (docs/LANGUAGES.md) ---- */

/* ---- languages: Settings > System > Language (docs/LANGUAGES.md) ----
 *
 * Not apps: their list has its own place, beside the one that names the newest
 * update, and is signed with the key the build's updates are signed with. */
#define LANGUAGE_DIR DATA "/Bird/languages"
#define LANGUAGE_CHOSEN DATA "/Bird/state/language"
#define LANGUAGE_LIST STORE_CACHE "/languages"
#define LANGUAGE_LIST_BYTES 8192

struct store_language {
    u64 bytes;
    char hex[65], url[400];
};

static void language_path(char *path, size_t size, const char *before, const char *code)
{
    snprintf(path, size, LANGUAGE_DIR "/%s%.3s%s", before, code, *before ? "" : ".birdlang");
}

static bool language_code_ok(const char *code)
{
    size_t n = strlen(code);
    return n >= 2 && n <= 3 && strspn(code, "abcdefghijklmnopqrstuvwxyz") == n;
}

/* The list is text that ends with an "end" line, and the signature of that text.
 * False unless the whole file is there and signed; text then holds the lines. */
static bool language_list(const char *path, char text[LANGUAGE_LIST_BYTES])
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    ssize_t n = fd < 0 ? -1 : read(fd, text, LANGUAGE_LIST_BYTES);
    if (fd >= 0)
        close(fd);
    if (n <= 0 || n == LANGUAGE_LIST_BYTES)
        return false;
    const char *end = memmem(text, (size_t)n, "\nend\t", 5);
    const char *line = end ? memchr(end + 5, '\n', (size_t)(text + n - end - 5)) : NULL;
    if (!line)
        return false;
    size_t bytes = (size_t)(line + 1 - text);
    struct sha s;
    u8 digest[32];
    sha_start(&s);
    sha_add(&s, (const u8 *)text, bytes);
    sha_end(&s, digest);
    for (int i = 0; i < store_key_count; i++)
        if (signed_by(&store_keys[i], digest, (const u8 *)line + 1, (u32)((size_t)n - bytes))) {
            text[bytes] = 0;
            return app_whole(text, "bird-languages\t1\n");
        }
    return false;
}

/* The last good list stays until a new one is good. */
static const char *language_refresh(const char *url)
{
    char text[LANGUAGE_LIST_BYTES];
    if (!store_folders(STORE_CACHE, 0755))
        return SAY_CARD;
    unlink(LANGUAGE_LIST ".get");
    const char *why = store_curl(url, LANGUAGE_LIST ".get", 0, "CHECKING");
    if (!why && !language_list(LANGUAGE_LIST ".get", text))
        why = SAY_UNTRUSTED;
    if (!why && rename(LANGUAGE_LIST ".get", LANGUAGE_LIST))
        why = SAY_CARD;
    unlink(LANGUAGE_LIST ".get");
    return why;
}

/* Line: language CODE BYTES SHA256 URL */
static bool language_offered(const char *list, const char *code, struct store_language *o)
{
    char line[800], *f[APP_FIELDS];
    const char *at = list;
    int n;
    while ((n = app_line(&at, "language", line, sizeof(line), f)))
        if (n == 5 && !strcmp(f[1], code)) {
            memset(o, 0, sizeof(*o));
            o->bytes = strtoull(f[2], NULL, 10);
            snprintf(o->hex, sizeof(o->hex), "%s", f[3]);
            snprintf(o->url, sizeof(o->url), "%s", f[4]);
            return o->bytes && strlen(f[4]) < sizeof(o->url);
        }
    return false;
}

/* The hash of the card's file. False when the card holds none. */
static bool language_content(const char *code, char hex[65])
{
    static u8 data[1 << 19];
    char path[512];
    language_path(path, sizeof(path), "", code);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    ssize_t n = fd < 0 ? -1 : read(fd, data, sizeof(data));
    if (fd >= 0)
        close(fd);
    if (n < 20 || memcmp(data, "BIRDLANG", 8))
        return false;
    struct sha s;
    u8 digest[32];
    sha_start(&s);
    sha_add(&s, data, (u64)n);
    sha_end(&s, digest);
    for (int i = 0; i < 32; i++)
        snprintf(hex + 2 * i, 3, "%02x", digest[i]);
    return true;
}

/* The file takes its name once every byte is what the signed list says. */
static const char *language_download(const char *code, const struct store_language *o)
{
    char partial[512], path[512], start[8];
    if (!language_code_ok(code))
        return SAY_DAMAGED;
    if (!store_folders(LANGUAGE_DIR, 0755))
        return SAY_CARD;
    language_path(partial, sizeof(partial), STORE_PARTIAL, code);
    const char *why = store_fetch(o->url, partial, o->bytes, o->hex);
    if (why)
        return why;
    int fd = open(partial, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return SAY_CARD;
    if (pread(fd, start, 8, 0) != 8 || memcmp(start, "BIRDLANG", 8))
        why = SAY_DAMAGED;
    if (!why && !store_settle(fd))
        why = SAY_CARD;
    close(fd);
    language_path(path, sizeof(path), "", code);
    if (!why && !store_rename(partial, path))
        why = SAY_CARD;
    if (why)
        store_drop(partial);
    return why;
}

/* The choice as the menu reads it; empty when English, which needs no file. */
static void language_chosen(char code[8])
{
    FILE *file = fopen(LANGUAGE_CHOSEN, "re");
    *code = 0;
    if (!file)
        return;
    if (!fgets(code, 8, file))
        *code = 0;
    fclose(file);
    code[strcspn(code, "\r\n ")] = 0;
}

static const char *language_choose(const char *code)
{
    if (!*code)
        return store_drop(LANGUAGE_CHOSEN) ? NULL : SAY_CARD;
    if (!language_code_ok(code) || !store_folders(DATA "/Bird/state", 0755))
        return SAY_CARD;
    int fd = store_create(LANGUAGE_CHOSEN ".tmp");
    bool ok = fd >= 0 && write(fd, code, strlen(code)) == (ssize_t)strlen(code) && store_settle(fd);
    if (fd >= 0)
        close(fd);
    if (!ok || !store_rename(LANGUAGE_CHOSEN ".tmp", LANGUAGE_CHOSEN))
        return SAY_CARD;
    return NULL;
}

/* The language goes, and the choice of it with it, so the menu says English. */
static const char *language_remove(const char *code)
{
    char path[512], chosen[8];
    if (!language_code_ok(code))
        return SAY_DAMAGED;
    language_chosen(chosen);
    if (!strcmp(chosen, code) && language_choose(""))
        return SAY_CARD;
    language_path(path, sizeof(path), STORE_PARTIAL, code);
    store_erase(path, false);
    language_path(path, sizeof(path), "", code);
    bool gone = store_erase(path, false);
    return store_let_go() && gone ? NULL : SAY_CARD;
}
