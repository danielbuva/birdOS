/* SPDX-License-Identifier: GPL-2.0-or-later */
/* See patches.h. A game is known by its content: the CRC32 of the file, of the
 * one file in a zip, or of a disc's first track. Only files whose size is in the
 * list are read. */
#define _GNU_SOURCE
#include "patches.h"

#include <ctype.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

#if defined(__AARCH64EL__) && defined(__ARM_FEATURE_CRC32)
#include <arm_acle.h>
#endif

#include "bird-kit-layout.h"
#include "bird-read.h"
#include "bird-write.h"

enum { KNOWN = 1024, FOUND = 256, PATH = 512, ASKS = 32 };
enum { KIND = 24, ABOUT = 92, PAGE = 92 };

struct known {                  /* one line of the list */
    long long size;
    uint32_t crc;
    int next;                   /* next line for this system, in file order */
    char folder[8];
    const char *kind, *about, *page;
};
/* A search needs the list and one file at a time. The screen keeps copies
 * of the matching rows, so it can give all of this back before the list. */
struct search {
    struct known known[KNOWN];
    char text[KNOWN * (KIND + ABOUT + PAGE)];
    union {
        unsigned char block[1 << 18];
        struct { unsigned char tail[65536 + 22], list[65536]; } zip;
    };
};
struct row {
    char label[64], value[24], title[64], about[200], page[92];
    int ask;                    /* which of p.asks, plus one; 0: nothing to make */
};
struct ask {                    /* a game made only when its owner asks */
    char patch[PATH], game[PATH];
};
static struct {
    struct search *search;
    char *next;
    int count;
    struct row *rows;
    struct ask *asks;
    int shown, asked;
    bool menu_down, stop, to_game, unreadable;
} p;

static const char *setting(const char *name, const char *otherwise)
{
    const char *value = getenv(name);
    return value ? value : otherwise;
}

#define INDEX setting("BIRD_PATCH_INDEX", "/storage/bird-data/Bird/patches/patch-index.tsv")
#define RECORDS setting("BIRD_PATCH_RECORDS", "/storage/bird-data/Bird/library/patches.tsv")
#define ROMS setting("BIRD_ROMS", "/storage/roms")
/* bin/patches-job's list of games to make, and how far it is. */
#define QUEUE setting("BIRD_PATCH_QUEUE", "/storage/.config/bird-apps/patches/queue")

static void capitals(char *text)
{
    for (; *text; text++)
        *text = (char)toupper((unsigned char)*text);
}

/* "/storage/roms/SNES/a/b.sfc" is folder "SNES/a" and name "b.sfc". */
static bool split(const char *game, char *folder, size_t size, const char **name)
{
    size_t n = strlen(ROMS);
    const char *slash = strrchr(game, '/');
    if (strncmp(game, ROMS, n) || game[n] != '/' || !slash || slash <= game + n)
        return false;
    snprintf(folder, size, "%.*s", (int)(slash - game - (long)n - 1), game + n + 1);
    *name = slash + 1;
    return true;
}

static void list_error(void)
{
    kit_page("TRANSLATIONS AND HACKS");
    kit_message("TRANSLATIONS AND HACKS", "Couldn't open it.");
}

/* The records of one folder (NULL: all), one line at a time. */
static bool records(const char *folder, void (*each)(char *const field[5]))
{
    FILE *file = bird_read(RECORDS);
    char line[2048], want[PATH];
    bool any = false;
    if (!file) {
        if (each && errno != ENOENT)    /* patches_has may run without a screen */
            list_error();
        return false;
    }
    snprintf(want, sizeof(want), "ROMS/%s", folder ? folder : "");
    while (fgets(line, sizeof(line), file)) {
        char *rest = line, *field[5];
        line[strcspn(line, "\n")] = 0;
        for (int i = 0; i < 5; i++)
            field[i] = rest ? strsep(&rest, "\t") : "";
        if (folder && strcmp(field[0], want))
            continue;
        any = true;
        if (each)
            each(field);
    }
    if (each && ferror(file))
        list_error();
    fclose(file);
    return any;
}

bool patches_has(const char *game)
{
    char folder[PATH];
    const char *name;
    return !access(INDEX, F_OK) || (game && split(game, folder, sizeof(folder), &name) && records(folder, NULL));
}

/* At most KNOWN rows. Even if all columns are full they fit in search.text. */
static const char *keep_column(const char *from, size_t room)
{
    char *to = p.next;
    size_t n = strnlen(from, room - 1);
    memcpy(to, from, n);
    to[n] = 0;
    p.next += n + 1;
    return to;
}

enum { UNGROUPED = -2 };

static void load_row(char *line)
{
    if (p.count >= KNOWN)
        return;
    char *rest = line, *field[8];
    struct known *k = p.search->known + p.count;
    line[strcspn(line, "\n")] = 0;
    for (int i = 0; i < 8; i++)
        field[i] = rest ? strsep(&rest, "\t") : "";
    if (!*field[7])
        return;
    k->crc = (uint32_t)strtoul(field[0], NULL, 16);
    k->size = atoll(field[1]);
    size_t n = strnlen(field[2], sizeof(k->folder) - 1);
    memcpy(k->folder, field[2], n);
    k->folder[n] = 0;
    k->kind = keep_column(field[3], KIND);
    k->about = keep_column(field[4], ABOUT);
    k->page = keep_column(field[5], PAGE);
    k->next = UNGROUPED;
    p.count++;
}

static void installed_list(void)
{
    FILE *file = bird_read(INDEX);
    char line[PATCHES_LINE];
    if (!file) {
        if (errno != ENOENT)
            list_error();
        return;
    }
    while (p.count < KNOWN && fgets(line, sizeof(line), file))
        load_row(line);
    if (ferror(file))
        list_error();
    fclose(file);
}

/* Link a system's lines once, so each file in its folders only has to check
 * those lines. The list of systems and the matches both stay in file order. */
static int group_system(const char *folder)
{
    int first = -1;
    for (int i = p.count; i--;) {
        struct known *k = p.search->known + i;
        if (k->next == UNGROUPED && !strcmp(k->folder, folder)) {
            k->next = first;
            first = i;
        }
    }
    return first;
}

/* B stops a long look; Menu goes to the game. Looks without waiting. */
static void listen_stop(void)
{
    struct kit_event e = kit_wait(0);
    if (e.type == KIT_PRESS && e.code == KIT_B)
        p.stop = true;
    if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_MENU))
        p.stop = p.to_game = true;
}

/* Keep the running ZIP checksum across reads. The last read can end partway
 * through a word, including when a regular file gives us a short read. */
static uint32_t crc_block(uint32_t c, const unsigned char *block, size_t n)
{
#if defined(__AARCH64EL__) && defined(__ARM_FEATURE_CRC32)
    while (n >= 8) {
        uint64_t word;
        memcpy(&word, block, sizeof(word));
        c = __crc32d(c, word);
        block += sizeof(word);
        n -= sizeof(word);
    }
    for (size_t i = 0; i < n; i++)
        c = __crc32b(c, block[i]);
#else
    static uint32_t crc_table[256];
    if (!crc_table[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t v = i;
            for (int bit = 0; bit < 8; bit++)
                v = v & 1 ? 0xedb88320u ^ v >> 1 : v >> 1;
            crc_table[i] = v;
        }
    for (size_t i = 0; i < n; i++)
        c = crc_table[(c ^ block[i]) & 255] ^ c >> 8;
#endif
    return c;
}

static bool crc_file(const char *path, uint32_t *crc)
{
    unsigned char *block = p.search->block;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK), times = 0;
    uint32_t c = 0xffffffffu;
    ssize_t n;
    if (fd < 0)
        return false;
    while ((n = read(fd, block, sizeof(p.search->block))) > 0 && !p.stop) {
        c = crc_block(c, block, (size_t)n);
        if (!(++times % 16))
            listen_stop();
    }
    close(fd);
    *crc = ~c;
    return !n && !p.stop;
}

static uint32_t le(const unsigned char *at, int bytes)
{
    uint32_t v = 0;
    while (bytes--)
        v = v << 8 | at[bytes];
    return v;
}

/* Size and CRC32 of each file a zip lists, from its directory: no unpacking. */
static int zip_facts(const char *path, long long size[8], uint32_t crc[8])
{
    unsigned char *tail = p.search->zip.tail, *list = p.search->zip.list;
    const off_t room = sizeof(p.search->zip.tail);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK), count = 0;
    off_t whole = fd < 0 ? -1 : lseek(fd, 0, SEEK_END);
    ssize_t n = whole < 22 ? 0 : pread(fd, tail, room, whole > room ? whole - room : 0);
    for (ssize_t at = n - 22; at >= 0; at--) {
        if (memcmp(tail + at, "PK\5\6", 4))
            continue;
        ssize_t got = pread(fd, list, sizeof(p.search->zip.list), le(tail + at + 16, 4));
        for (ssize_t i = 0; count < 8 && i + 46 <= got && !memcmp(list + i, "PK\1\2", 4);
             i += 46 + le(list + i + 28, 2) + le(list + i + 30, 2) + le(list + i + 32, 2)) {
            crc[count] = le(list + i + 16, 4);
            size[count++] = le(list + i + 24, 4);
        }
        break;
    }
    if (fd >= 0)
        close(fd);
    return count;
}

/* A .cue stands for its first track. */
static bool track_of(const char *cue, char *out, size_t size)
{
    FILE *file = bird_read(cue);
    char line[512];
    snprintf(out, size, "%s", cue);
    if (!file)
        return false;
    while (fgets(line, sizeof(line), file)) {
        char *from = strstr(line, "FILE \""), *to = from ? strchr(from + 6, '"') : NULL;
        const char *slash = strrchr(cue, '/');
        if (to && slash && !memchr(from + 6, '/', (size_t)(to - from - 6))) {
            snprintf(out, size, "%.*s/%.*s", (int)(slash - cue), cue, (int)(to - from - 6), from + 6);
            break;
        }
    }
    bool ok = !ferror(file);
    fclose(file);
    return ok;
}

static void add(const char *label, const char *value, const char *title, const char *about, const char *page)
{
    if (p.shown == FOUND)
        return;
    struct row *r = p.rows + p.shown++;
    r->ask = 0;
    snprintf(r->label, sizeof(r->label), "%s", label);
    snprintf(r->value, sizeof(r->value), "%s", value);
    snprintf(r->title, sizeof(r->title), "%s", title);
    snprintf(r->about, sizeof(r->about), "%s", about);
    snprintf(r->page, sizeof(r->page), "%s", page);
    capitals(r->label);
}

/* "Tetris (World).gb" is Tetris. */
static void short_name(const char *file, char *out, size_t size)
{
    snprintf(out, size, "%s", file);
    char *dot = strrchr(out, '.');
    if (dot && dot != out)
        *dot = 0;
    size_t n = strcspn(out, "([");
    while (n && out[n - 1] == ' ')
        n--;
    if (n)
        out[n] = 0;
}

/* When walking a folder we already have the size and name the row after the
 * game. For a single game the row names the translation or hack instead. */
static void look_at(const char *path, int first, const struct stat *info)
{
    const char *name = strrchr(path, '/') + 1, *ending = strrchr(name, '.');
    long long size[8];
    uint32_t crc[8];
    char data[PATH];
    int facts = 0;
    bool every = info != NULL;
    struct stat st;
    if (first < 0 || !ending)
        return;
    const struct known *known = p.search->known;
    bool cue = !strcasecmp(ending, ".cue");
    if (!info) {
        if (stat(path, &st))
            return;
        info = &st;
    }
    if (!S_ISREG(info->st_mode)) {
        if (cue)
            p.unreadable = true;
        return;
    }
    if (!strcasecmp(ending, ".zip")) {
        facts = zip_facts(path, size, crc);
    } else {
        if (cue) {
            /* A track that isn't there is an ordinary broken set: say nothing. */
            if (!track_of(path, data, sizeof(data)) || stat(data, &st)) {
                if (errno != ENOENT)
                    p.unreadable = true;
                return;
            }
            if (!S_ISREG(st.st_mode)) {
                p.unreadable = true;
                return;
            }
            info = &st;
            path = data;
        }
        int i = first;
        while (i >= 0 && known[i].size != info->st_size)
            i = known[i].next;
        if (i < 0)
            return;
        if (!crc_file(path, crc)) {
            if (cue && !p.stop)
                p.unreadable = true;
            return;
        }
        size[0] = info->st_size;
        facts = 1;
    }
    for (int f = 0; f < facts; f++)
        for (int i = first; i >= 0; i = known[i].next) {
            const struct known *k = known + i;
            char label[64], game[64];
            if (k->crc != crc[f] || k->size != size[f])
                continue;
            short_name(name, game, sizeof(game));
            snprintf(label, sizeof(label), "%s", every ? game : k->kind);
            add(label, every ? (strstr(k->kind, "HACK") ? "HACK" : "TRANSLATION") : "", k->kind, k->about, k->page);
        }
}

static void walk(const char *folder, int first, int depth)
{
    size_t prefix = strlen(folder) + 1;
    char path[PATH];
    if (prefix >= sizeof(path))
        return;
    DIR *dir = opendir(folder);
    struct dirent *entry;
    if (!dir)
        return;
    memcpy(path, folder, prefix - 1);
    path[prefix - 1] = '/';
    while (!p.stop && (entry = readdir(dir))) {
        const char *name = entry->d_name;
        const char *ending = strrchr(name, '.');
        size_t size = strlen(name) + 1;
        struct stat st;
        if (name[0] == '.' || !strcasecmp(name, "patches") || size > sizeof(path) - prefix ||
            fstatat(dirfd(dir), name, &st, 0))
            continue;
        memcpy(path + prefix, name, size);
        if (S_ISDIR(st.st_mode)) {
            if (depth < 3)
                walk(path, first, depth + 1);
        } else if (!ending || strcasecmp(ending, ".bin")) {      /* a track: the .cue stands for it */
            look_at(path, first, &st);
        }
        listen_stop();
    }
    closedir(dir);
}

static void look_everywhere(void)
{
    const struct known *known = p.search->known;
    for (int i = 0; i < p.count && !p.stop; i++) {
        char folder[PATH];
        if (known[i].next != UNGROUPED)
            continue;
        int first = group_system(known[i].folder);
        snprintf(folder, sizeof(folder), "%s/%s", ROMS, known[i].folder);
        kit_page("TRANSLATIONS AND HACKS");
        kit_text_center(200, 3, KIT_TEXT, known[i].folder);
        kit_text_center(250, 2, KIT_QUIET, "Checking your games");
        kit_help("B STOP");
        kit_show();
        walk(folder, first, 0);
    }
}

/* How far the job is with this patch: -2 not asked for, -1 waiting. */
static bool making(const struct ask *a, int *done)
{
    char line[2 * PATH + 4], want[2 * PATH + 4], progress[PATH];
    const char *queue = QUEUE, *slash = strrchr(queue, '/');
    FILE *file = bird_read(queue);
    *done = -2;
    if (!file)
        return errno == ENOENT;
    snprintf(want, sizeof(want), "%s\t%s\n", a->patch, a->game);
    while (*done == -2 && fgets(line, sizeof(line), file))
        if (!strcmp(line, want))
            *done = -1;
    bool ok = !ferror(file);
    fclose(file);
    if (!ok || *done != -1)
        return ok;
    if (snprintf(progress, sizeof(progress), "%.*s/progress", slash ? (int)(slash - queue) : 0, queue) >= PATH)
        return false;
    file = bird_read(progress);
    if (!file)
        return errno == ENOENT;
    size_t n = strlen(a->patch);
    if (fgets(line, sizeof(line), file) && !strncmp(line, a->patch, n) && line[n] == '\t')
        *done = atoi(line + n + 1);
    ok = !ferror(file);
    fclose(file);
    return ok;
}

static bool state_of(struct row *r)
{
    int done;
    if (!making(p.asks + r->ask - 1, &done)) {
        snprintf(r->value, sizeof(r->value), "Couldn't open it.");
        return false;
    }
    if (done == -2)
        snprintf(r->value, sizeof(r->value), "NOT CREATED");
    else if (done < 0)
        snprintf(r->value, sizeof(r->value), "WAITING");
    else
        snprintf(r->value, sizeof(r->value), "%d%%", done);
    return true;
}

/* Adds or removes this patch's line. The file goes with its last line. */
static bool ask_for(const struct ask *a, bool wanted)
{
    static char kept[ASKS * (2 * PATH + 4)];
    char line[2 * PATH + 4], want[2 * PATH + 4], temporary[PATH], folder[PATH];
    size_t n = 0;
    FILE *file = bird_read(QUEUE);
    struct bird_lines in = { file, 1 << 20, false };
    if (!file && errno != ENOENT)
        return false;
    snprintf(want, sizeof(want), "%s\t%s", a->patch, a->game);
    while (file && bird_line(&in, line, sizeof(line))) {
        if (!strcmp(line, want))
            continue;
        if (n + strlen(line) + 1 < sizeof(kept))
            n += (size_t)snprintf(kept + n, sizeof(kept) - n, "%s\n", line);
        else {
            fclose(file);
            return false;
        }
    }
    if (file) {
        bool bad = ferror(file);
        if (fclose(file) || bad || (in.damaged && !bird_keep_damaged(QUEUE)))
            return false;
    }
    if (wanted) {
        if (n + strlen(want) + 1 >= sizeof(kept))
            return false;
        n += (size_t)snprintf(kept + n, sizeof(kept) - n, "%s\n", want);
    }
    if (!n)
        return !unlink(QUEUE) || errno == ENOENT;
    snprintf(folder, sizeof(folder), "%s", QUEUE);
    char *slash = strrchr(folder, '/');
    if (slash) {
        *slash = 0;
        mkdir(folder, 0755);
    }
    if (snprintf(temporary, sizeof(temporary), "%s.new", QUEUE) >= (int)sizeof(temporary) ||
        !(file = bird_create(temporary)))
        return false;
    int bad = fwrite(kept, 1, n, file) != n || fflush(file) || fsync(fileno(file));
    if (fclose(file) || bad || rename(temporary, QUEUE)) {
        unlink(temporary);
        return false;
    }
    return true;
}

/* Removes a folder of the job's, with what is one level down. */
static void remove_work(const char *folder, int depth)
{
    DIR *dir = opendir(folder);
    struct dirent *entry;
    while (dir && (entry = readdir(dir))) {
        char path[PATH];
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..") ||
            snprintf(path, sizeof(path), "%s/%s", folder, entry->d_name) >= PATH)
            continue;
        if (unlink(path) && depth)
            remove_work(path, depth - 1);
    }
    if (dir)
        closedir(dir);
    rmdir(folder);
}

static void stop_making(const struct ask *a)
{
    char work[2 * PATH + 16], stem[PATH];
    const char *slash = strrchr(a->game, '/');
    if (!ask_for(a, false)) {
        kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
        return;
    }
    snprintf(stem, sizeof(stem), "%s", strrchr(a->patch, '/') + 1);
    char *dot = strrchr(stem, '.');
    if (dot)
        *dot = 0;
    /* A name that is only dots is a folder of the games, not of the job. */
    if (!slash || !stem[strspn(stem, ".")])
        return;
    snprintf(work, sizeof(work), "%.*s/.patching/%s", (int)(slash - a->game), a->game, stem);
    remove_work(work, 1);
    *strrchr(work, '/') = 0;
    rmdir(work);
}

/* Bytes of the game once it is unpacked: a CHD says so in its header. */
static long long unpacked_size(const char *game)
{
    unsigned char head[64];
    const char *ending = strrchr(game, '.');
    struct stat st;
    if (!ending || strcasecmp(ending, ".chd"))
        return stat(game, &st) ? 0 : st.st_size;
    int fd = open(game, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    ssize_t n = fd < 0 ? 0 : read(fd, head, sizeof(head));
    if (fd >= 0)
        close(fd);
    if (n != sizeof(head) || memcmp(head, "MComprHD", 8) || head[15] != 5)
        return 0;
    uint64_t logical = 0, unit = 0;
    for (int i = 0; i < 8; i++)
        logical = logical << 8 | head[32 + i];
    for (int i = 0; i < 4; i++)
        unit = unit << 8 | head[60 + i];
    if (logical >> 40)          /* damaged: no disc has a terabyte */
        return 0;
    return (long long)(unit == 2448 ? logical / 2448 * 2352 : logical);
}

/* Said before anything is made: the time, the space, and for a PSP game what
 * the copy does to saves. True: on to the game. */
static bool offer(struct row *r)
{
    const struct ask *a = p.asks + r->ask - 1;
    char text[520], folder[PATH];
    const char *name;
    int done;
    if (!making(a, &done)) {
        list_error();
        return false;
    }
    if (done != -2) {
        if (kit_confirm(r->label, "Creating. This pauses while a game is running or this screen is open.",
                        "STOP IT", "BACK"))
            stop_making(a);
    } else {
        long long size = unpacked_size(a->game), mb = (size >> 20) + 1;
        const char *ending = strrchr(a->game, '.');
        bool packed = ending && !strcasecmp(ending, ".chd");
        /* 15 MB a second, not yet measured on the handheld. */
        long long minutes = size * (packed ? 3 : 2) / (15 << 20) / 60 + 1;
        bool psp = split(a->game, folder, sizeof(folder), &name) && !strncmp(folder, "PSP", 3);
        int n = snprintf(text, sizeof(text),
                         "About %lld min, in the background. It starts when you leave this screen and waits "
                         "while you play. Needs %lld MB free, keeps %lld MB.",
                         minutes, mb * (packed ? 2 : 1) + 64, mb);
        if (psp)
            snprintf(text + n, sizeof(text) - (size_t)n,
                     " The copy uses the same saves as the original. A hack that changes how saves work "
                     "can break them.");
        if (kit_confirm(r->label, text, "CREATE", "BACK") && !ask_for(a, true))
            kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
    }
    if (!state_of(r))
        list_error();
    return false;
}

/* What became of a patch file. */
static void one_record(char *const field[5])
{
    bool refused = !strncmp(field[2], "refused", 7);
    char label[64], about[200];
    if (!strcmp(field[2], "asks")) {
        struct ask *a = p.asks + p.asked;
        if (p.asked == ASKS || p.shown == FOUND || strlen(field[0]) < 6 ||
            snprintf(a->patch, PATH, "%s/%s/%s", ROMS, field[0] + 5, field[1]) >= PATH ||
            snprintf(a->game, PATH, "%s/%s/%s", ROMS, field[0] + 5, field[3]) >= PATH ||
            access(a->patch, F_OK) || access(a->game, F_OK))
            return;
        short_name(field[1], label, sizeof(label));
        add(label, "", "", "", "");
        p.rows[p.shown - 1].ask = ++p.asked;
        if (!state_of(p.rows + p.shown - 1))
            p.unreadable = true;
        return;
    }
    if (!refused) {             /* a game that was deleted since is not told of */
        char path[PATH];
        if (strlen(field[0]) < 6)
            return;
        snprintf(path, sizeof(path), "%s/%s/%s", ROMS, field[0] + 5, field[3]);
        if (access(path, F_OK))
            return;
    }
    short_name(refused ? field[1] : field[3], label, sizeof(label));
    snprintf(about, sizeof(about), "%s. %s", field[1], field[4]);
    add(label, refused ? "NOT CREATED" : "CREATED", refused ? "NOT CREATED" : "CREATED FROM A PATCH", about, "");
}

static const char *label_of(void *data, int row)
{
    (void)data;
    return p.rows[row].label;
}

static const char *value_of(void *data, int row)
{
    (void)data;
    return p.rows[row].value;
}

static bool leaving(struct kit_event e)
{
    if (e.type == KIT_QUIT)
        return true;
    if (e.type == KIT_PRESS && e.code == KIT_MENU)
        p.menu_down = true;
    if (e.type == KIT_RELEASE && e.code == KIT_MENU && p.menu_down) {
        p.menu_down = false;
        return true;
    }
    return false;
}

static void details_draw(const struct row *r)
{
    char address[120];
    int wide = *r->page ? KIT_W - 300 : KIT_W - 100, y;
    kit_page(r->title);
    if (KIT_W < 720 && *r->page) {
        /* A smaller square still has a clear margin. The text below it
         * can use the whole panel rather than a very narrow column. */
        int qr = KIT_W - 180;
        y = kit_text_wrap(24, 80, qr - 44, 2, KIT_TEXT, r->about) + 8;
        if (y < 248) y = 248;
        snprintf(address, sizeof(address), "https://%s", r->page);
        kit_qr(qr, 80, 160, address);
        y = kit_text_wrap(24, y, KIT_W - 48, 2, KIT_QUIET, r->page) + 8;
        kit_text_wrap(24, y, KIT_W - 48, 2, KIT_QUIET,
                      "Download the patch there. Put it next to the game with the same file name, and it's added automatically.");
        kit_help("B BACK");
        return;
    }
    y = kit_text_wrap(40, 80, wide, 2, KIT_TEXT, r->about) + 20;
    if (*r->page) {
        y = kit_text_wrap(40, y, wide, 2, KIT_QUIET, r->page) + 20;
        kit_text_wrap(40, y, wide, 2, KIT_QUIET,
                      "Download the patch there. Put it next to the game with the same file name, and it's added automatically.");
        snprintf(address, sizeof(address), "https://%s", r->page);
        kit_qr(KIT_W - 240, 90, 200, address);
    }
    kit_help("B BACK");
}
/* One row whole, with the page as a code for a phone. True: on to the game. */
static bool details(const struct row *r)
{
    details_draw(r);
    for (;;) {
        struct kit_event e = kit_wait(-1);
        if (leaving(e))
            return true;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return false;
    }
}

int patches_open(const char *game)
{
    return patches_open_from(game, NULL);
}

/* The ordinary results and empty states, without a scan or a file operation. */
static inline void results_picture(struct kit_list *list, const char *game)
{
    kit_page("TRANSLATIONS AND HACKS");
    if (p.shown)
        kit_list_draw(list);
    else
        kit_text_wrap(50, 180, KIT_W - 100, 2, KIT_TEXT,
                      !p.count ? "No patch list on this card yet. Open Patches from the menu once." :
                      game ? "No patches found for this version of the game." : "No patches found for your games.");
#if KIT_NARROW
    kit_status_margin("Searched on this handheld. No data is sent.", 12);
#else
    kit_status("Searched on this handheld. No data is sent.");
#endif
    kit_help(p.shown ? "A OPEN   B BACK" : "B BACK");
}

int patches_open_from(const char *game, bool (*read_list)(patches_row))
{
    static struct row rows[FOUND];
    static struct ask asks[ASKS];
    struct kit_list list = { .label = label_of, .value = value_of, .scale = 3 };
    char folder[PATH], system[8];
    const char *name;
    int to = PATCHES_TO_MENU;
    memset(&p, 0, sizeof(p));
    p.search = malloc(sizeof(*p.search));
    if (!p.search) {
        list_error();
        return PATCHES_TO_MENU;
    }
    p.next = p.search->text;
    p.rows = rows;
    p.asks = asks;
    if (!read_list)
        installed_list();
    else if (!read_list(load_row)) {
        free(p.search);
        list_error();
        return PATCHES_TO_MENU;
    }
    if (game) {
        if (split(game, folder, sizeof(folder), &name)) {
            snprintf(system, sizeof(system), "%.*s", (int)strcspn(folder, "/"), folder);
            records(folder, one_record);
            kit_page("TRANSLATIONS AND HACKS");
            kit_text_center(220, 2, KIT_QUIET, "Checking your game");
            kit_show();
            look_at(game, group_system(system), NULL);
        }
    } else {
        records(NULL, one_record);
        look_everywhere();
    }
    free(p.search);
    p.search = NULL;
    p.next = NULL;
    if (p.to_game)
        return PATCHES_TO_GAME;
    if (p.unreadable)
        list_error();
    list.count = p.shown;
    for (;;) {
        results_picture(&list, game);
        for (;;) {
            struct kit_event e = kit_wait(-1);
            if (leaving(e)) {
                to = PATCHES_TO_GAME;
                goto out;
            }
            if (p.shown && kit_list_event(&list, e))
                continue;
            if (e.type != KIT_PRESS)
                continue;
            if (e.code == KIT_B)
                goto out;
            if (e.code == KIT_A && p.shown) {
                struct row *chosen = p.rows + list.selected;
                if (chosen->ask ? offer(chosen) : details(chosen)) {
                    to = PATCHES_TO_GAME;
                    goto out;
                }
                break;
            }
        }
    }
out:
    return to;
}
