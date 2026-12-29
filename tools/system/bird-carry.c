// SPDX-License-Identifier: GPL-3.0-or-later
/* A game starts with another emulator than last time (docs/SAVE_CARRY.md).
 *
 *   bird-carry FOLDER TITLE ROM NEW OLD
 *
 * bird-scope runs it before the game, and only then. TITLE is the place of the
 * game's saves below Saves/CORE_p2, NEW the core that is about to run and OLD the
 * one that ran it last, or "-" when nothing says so and the usual ones may have
 * a save. The status is 0 to start the game, or GO_BACK.
 *
 * The old emulator's files are only read. Whatever is replaced is first kept
 * beside itself as NAME.bird-N. The note that ends the question is written
 * last, so after a cut the next start looks again and finishes. */
#define _GNU_SOURCE
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "play-files.h"
#ifdef __aarch64__
#include "bird-sha256.h"
#else
#include "bird-seal.h"
static void bird_sha256(char *out, const uint8_t *data, size_t size)
{
    struct sha256 h;
    uint8_t digest[32];
    sha256_start(&h);
    sha256_add(&h, data, size);
    sha256_end(&h, digest);
    for (int j = 0; j < 32; j++)
        snprintf(out + 2 * j, 3, "%02x", digest[j]);
}
#endif
#define BIRD_SAVE_RAW
#include "bird-save.h"
#pragma GCC diagnostic pop
#include <dirent.h>
#include <limits.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>

#ifndef DATA
#define DATA "/storage/bird-data"
#endif
#ifndef BIRD_RUN
#define BIRD_RUN "/run/bird"
#endif
#ifndef CLIENT
#define CLIENT "/usr/bin/bird-scope"
#endif
#define SAVES DATA "/Saves/"
#define STATES DATA "/States/"
/* Another player's Saves and States are two mounts, and a rename can't leave one. */
#define STAGED ".bird-carry"
#define NOTES SAVES ".cores/"
#define LARGEST (1 << 20)          /* a save */
#define LARGEST_STATE (64 << 20)
#define ROOM 4096
enum { GO_BACK = 3 };

/* Which files a pair of cores can share. The generated table of cores says
 * which pairs exist at all. */
enum kind { NONE, GAME_BOY, MEGA_DRIVE, SEGA_8, MEGA_CD, ADVANCE };
static const struct { const char *folder, *endings; enum kind kind; } systems[] = {
    { "GB", "gb|gbc|dmg|sgb", GAME_BOY },     { "GBC", "gb|gbc|dmg|sgb", GAME_BOY },
    { "MD", "md|gen|smd|bin|68k|sgd|mdx", MEGA_DRIVE }, { "SEGACD", "", MEGA_CD },
    { "MS", "sms|bin", SEGA_8 },              { "GG", "gg|bin", SEGA_8 },
    { "GBA", "", ADVANCE },
};
struct file { uint8_t *data; size_t size; struct timespec when; };
struct part { char leaf[NAME_MAX + 1]; struct file file; };
/* What one core has for the game. For a kind nobody can carry, only the date. One whose
 * file nobody can unpack is `broken`. `unsure`: it has several and none is surely the last. */
struct side { const char *core; char dir[ROOM]; bool there, broken, unsure, cart; struct part save, clock; };

/* run-content.sh's cores for each folder, and where each keeps its files. */
static const struct { const char *folder, *platform, *core, *program, *saves, *states; } rows[] = {
#include "content-tuples.h"
#include "content-others.h"
};
#define ROWS (sizeof(rows) / sizeof(*rows))

static const char *folder, *title, *rom;
static char stem[NAME_MAX + 1];     /* every name made from it is checked on its own */
static enum kind kind;
static uint8_t *game;
static size_t game_size;

/* ---- The cartridge ---- */

static uint32_t get16be(const uint8_t *p) { return p[0] << 8 | p[1]; }
static uint32_t get32be(const uint8_t *p) { return get16be(p) << 16 | get16be(p + 2); }

static void read_game(const char *endings)
{
    char member[ROOM];
    struct stat st;
    int fd = open(rom, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    void *all = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size > 22 && st.st_size <= PLAY_FILE_MOST ?
                mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0) : MAP_FAILED;
    if (fd >= 0)
        close(fd);
    if (all == MAP_FAILED)
        return;
    if (!strcasecmp(ending_of(rom), "zip")) {
        game = unzip_game(all, st.st_size, endings, member, sizeof(member), &game_size);
        munmap(all, st.st_size);
    } else if (one_of(ending_of(rom), endings)) {
        game = all;
        game_size = st.st_size;
    }
}

static bool holds(const uint8_t *text, size_t size, const char *word)
{
    return memmem(text, size, word, strlen(word));
}

/* Only what went there and back with the real cores counts. */
static bool game_boy(void)
{
    return game_size >= 0x8000 && memchr("\x03\x06\x0f\x10\x13\x1b\x1e\xff", game[0x147], 8);
}

static bool two_nibbles(void)
{
    return kind == GAME_BOY && game[0x147] == 6;
}

static bool has_clock(void)
{
    return kind == GAME_BOY && (game[0x147] == 0x0f || game[0x147] == 0x10);
}

/* Save chips: both cores have to find the same one, and each knows them by lists. */
static bool mega_drive(void)
{
    static const char *const good[][2] = {
        { "T-50176", "RINGS OF POWER" },       { "T-50396", "NHLPA H" },
        { "MK-1228", "GREATEST HEAVYWEIGHTS" }, { "00001211", "SPORTS TALK BASEBALL" },
        { "G-4060", "" }, { "T-12046", "" },  { "T-081326", "NBA JAM  " },
    };
    static const char *const chips[] = {
        "T-50446", "T-50516", "T-50606", "T-12053", "MK-1215", "G-5538", "PR-1993", "00004076", "G-4524",
        "00054503", "T-81033", "T-081276", "T-81406", "T-081586", "T-81476", "T-81576", "T-120106", "T-120096",
        "T-120146", "T-50176", "T-50396", "MK-1228", "00001211", "G-4060", "T-12046", "T-081326",
    };
    static const char *const chip_names[] = {
        "COLLEGE SLAM", "FRANK THOMAS", "GREATEST HEAVYWEIGHTS", "MICRO MACHINES", "BRIAN LARA", "NBA JAM",
        "NFL QUARTERBACK", "NHLPA H", "RINGS OF POWER", "SPORTS TALK BASEBALL",
    };
    const uint8_t *code = game + 0x182, *call = game + 0x150;
    if (game_size < 0x10000 || (memcmp(game + 0x100, "SEGA", 4) && memcmp(game + 0x100, " SEGA", 5)))
        return false;
    for (size_t i = 0; i < sizeof(good) / sizeof(*good); i++)
        if (holds(code, 12, good[i][0]) && holds(call, 48, good[i][1]))
            return true;
    for (size_t i = 0; i < sizeof(chips) / sizeof(*chips); i++)
        if (holds(code, 12, chips[i]))
            return false;
    for (size_t i = 0; i < sizeof(chip_names) / sizeof(*chip_names); i++)
        if (holds(call, 48, chip_names[i]))
            return false;
    /* Codemasters games without a name, and boards that put the memory elsewhere. */
    if (get32be(game) == 0x444e4c44 || holds(game + 0x180, 2, "SF") || holds(code, 12, "T-26013"))
        return false;
    if (memcmp(game + 0x1b0, "RA", 2))
        return true;
    uint32_t start = get32be(game + 0x1b4), end = get32be(game + 0x1b8);
    return !(game[0x1b3] & 0x40) && game[0x1b2] != 0xe8 && start >= 0x200000 && start < 0x400000 &&
           !(start & 0xfffe) && end > start + 2 && end - start < 0x10000;
}

/* Sega's own mapper. One golf game has Codemasters' and memory of its own. */
static bool sega_8(void)
{
    if (game_size < 0x8000 || memcmp(game + 0x7ff0, "TMR SEGA", 8))
        return false;
    uint32_t sum = game[0x7fe6] | game[0x7fe7] << 8, rest = game[0x7fe8] | game[0x7fe9] << 8;
    return !sum || sum + rest != 0x10000;
}

static bool readable(void)
{
    static int known = -1;
    if (known >= 0)
        return known;
    for (size_t i = 0; i < sizeof(systems) / sizeof(*systems); i++)
        if (kind == systems[i].kind && kind != MEGA_CD && kind != ADVANCE && !game)
            read_game(systems[i].endings);
    /* mGBA and arqGBA find a cartridge's memory the same way, and their files are the same bytes. */
    if (kind == MEGA_CD || kind == ADVANCE)
        known = 1;
    else
        known = game && (kind == GAME_BOY ? game_boy() : kind == MEGA_DRIVE ? mega_drive() : kind == SEGA_8 && sega_8());
    return known;
}

/* ---- The files ---- */

static bool all_one(const uint8_t *data, size_t size)
{
    return !size || ((!*data || *data == 0xff) && !memcmp(data, data + 1, size - 1));
}

/* A Sega CD's memory is never blank: an empty one holds only the format at its end. */
static bool no_progress(const struct file *f)
{
    return all_one(f->data, f->size) ||
           (kind == MEGA_CD && f->size >= 0x2000 && !*f->data && all_one(f->data, f->size - 0x40));
}

/* 1 when it is there, 0 when not, -1 when the card can't say, BROKEN when it is no save. */
enum { BROKEN = -2 };
static int take_most(const char *dir, const char *leaf, struct part *to, int64_t most)
{
    char path[ROOM + NAME_MAX + 2];
    struct stat st;
    int64_t size = 0;
    snprintf(path, sizeof(path), "%s/%s", dir, leaf);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT || errno == ENOTDIR ? 0 : errno == ELOOP ? BROKEN : -1;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size > most) {
        close(fd);
        return BROKEN;
    }
    free(to->file.data);
    to->file = (struct file){0};
    if (!(to->file.data = read_open_file(fd, &size)))
        return -1;
    snprintf(to->leaf, sizeof(to->leaf), "%s", leaf);
    to->file.size = (size_t)size;
    to->file.when = st.st_mtim;
    return size > 0;
}

/* A save. RetroArch may pack one, and reads both forms. */
static int take(const char *dir, const char *leaf, struct part *to)
{
    int found = take_most(dir, leaf, to, LARGEST);
    int64_t size = (int64_t)to->file.size;
    if (found > 0) {
        if (!(to->file.data = unpack(to->file.data, &size))) {
            to->file.size = 0;
            return BROKEN;
        }
        to->file.size = (size_t)size;
    }
    return found;
}

static bool newer(struct timespec a, struct timespec b)
{
    return a.tv_sec > b.tv_sec || (a.tv_sec == b.tv_sec && a.tv_nsec > b.tv_nsec);
}

/* A sync puts one save in all three places and keeps it staged until the last is done
 * (replace() in sync_engine.py). If it was cut, the old one that is left looks played. */
static bool half_synced(const struct part one[3], const bool full[3])
{
    char path[ROOM] = DATA "/Bird/sync/stage";
    bool half = false, unread = false;
    DIR *players = opendir(DATA "/Bird/players");
    unread = !players && errno != ENOENT;
    for (struct dirent *e = NULL; !half; ) {
        struct part staged = {0};
        if (e)
            snprintf(path, sizeof(path), DATA "/Bird/players/%s/sync/stage", e->d_name);
        int found = take(path, "0", &staged);
        unread |= found == -1;
        if (found > 0) {
            int done = 0;
            for (int i = 0; i < 3; i++)
                done += full[i] && one[i].file.size == staged.file.size &&
                        !memcmp(one[i].file.data, staged.file.data, staged.file.size);
            half = done == 1 || done == 2;
        }
        free(staged.file.data);
        if (!players || !(e = bird_next(players, &unread)))
            break;
    }
    if (players)
        closedir(players);
    return half || unread;
}

/* genesis_plus_gx has a file for each region. bird-carry writes all three alike, because
 * the region is only known once the game runs. So the one that differs is the one
 * played since, whatever the handheld's clock said. Otherwise it is a guess, the newest:
 * two alike beside an empty or missing one say that the one played last is gone. The
 * sync has the same rule (cd_memory in tools/apps/sync/sync_engine.py). */
static bool look_cd(struct side *s)
{
    static const char *const regions[] = { "scd_U.brm", "scd_E.brm", "scd_J.brm" };
    struct part one[3] = {0};
    bool full[3], alike[3], ok = true;
    for (int i = 0; i < 3; i++) {
        int found = take(s->dir, regions[i], &one[i]);
        ok = ok && found != -1;
        s->broken |= found == BROKEN;
        full[i] = found > 0 && !no_progress(&one[i].file);
    }
    for (int i = 0; i < 3; i++) {       /* the two others */
        const struct file *a = &one[(i + 1) % 3].file, *b = &one[(i + 2) % 3].file;
        alike[i] = full[(i + 1) % 3] && full[(i + 2) % 3] && a->size == b->size && !memcmp(a->data, b->data, a->size);
    }
    int best = -1;
    for (int i = 0; i < 3; i++)
        if (full[i] && (best < 0 || newer(one[i].file.when, one[best].file.when)))
            best = i;
    int some = full[0] + full[1] + full[2], pairs = alike[0] + alike[1] + alike[2];
    for (int i = 0; i < 3 && some == 3 && pairs == 1; i++)
        if (alike[i])
            best = i;
    s->unsure = some == 2 || (some == 3 && !pairs) || half_synced(one, full);
    for (int i = 0; i < 3; i++)
        if (i == best)
            s->save = one[i];
        else
            free(one[i].file.data);
    s->there = best >= 0 || s->broken;
    DIR *dir = opendir(s->dir);
    struct dirent *e;
    while (dir && (e = readdir(dir))) {
        struct part cart = {0};
        const char *name = strstr(e->d_name, "_cart.brm");
        if (name && !name[9] && take(s->dir, e->d_name, &cart) > 0 && !no_progress(&cart.file))
            s->cart = true;
        free(cart.file.data);
    }
    if (dir)
        closedir(dir);
    return ok;
}

/* Emulators with files of their own: is there any, and of when? */
static bool look_any(struct side *s)
{
    DIR *dir = opendir(s->dir);
    struct dirent *e;
    bool failed = !dir && errno != ENOENT;
    while (dir && (e = bird_next(dir, &failed))) {
        struct part one = {0};
        struct stat st;
        if (*e->d_name == '.' || bird_kept(e->d_name))
            continue;
        if (fstatat(dirfd(dir), e->d_name, &st, AT_SYMLINK_NOFOLLOW)) {
            failed |= errno != ENOENT;
            continue;
        }
        int found = S_ISREG(st.st_mode) ? take(s->dir, e->d_name, &one) : 0;
        if ((found > 0 && !no_progress(&one.file)) || found < 0) {
            if (!s->there || newer(st.st_mtim, s->save.file.when))
                s->save.file.when = st.st_mtim;
            s->there = true;
        }
        free(one.file.data);
    }
    if (dir)
        closedir(dir);
    return !failed;
}

static bool look(struct side *s, const char *core)
{
    char leaf[NAME_MAX + 1];
    free(s->save.file.data);
    free(s->clock.file.data);
    *s = (struct side){ .core = core };
    if ((size_t)snprintf(s->dir, sizeof(s->dir), SAVES "%s_p2/%s", core, title) >= sizeof(s->dir))
        return false;
    if (kind == NONE)
        return look_any(s);
    if (kind == MEGA_CD && !strcmp(core, "genesis_plus_gx"))
        return look_cd(s);
    if ((size_t)snprintf(leaf, sizeof(leaf), "%s.srm", stem) >= sizeof(leaf))
        return false;
    int found = take(s->dir, leaf, &s->save);
    s->broken = found == BROKEN;
    s->there = s->broken || (found > 0 && !no_progress(&s->save.file));
    if (found == -1 || kind != GAME_BOY)
        return found != -1;
    strcpy(strrchr(leaf, '.'), ".rtc");
    /* A clock that can't be read is as good as none. */
    return take(s->dir, leaf, &s->clock) != -1;
}

/* ---- What the new emulator needs ---- */

static bool make(struct file *f, size_t size, const struct file *from)
{
    *f = (struct file){ malloc(size + 1), size, from->when };
    if (f->data)
        memset(f->data, 0xff, size);
    return f->data;
}

static bool nibbles(const struct file *from, const char *to, struct file *f)
{
    if (!strcmp(to, "mgba")) {
        if (from->size < 512 || !make(f, 256, from))
            return false;
        for (int i = 0; i < 256; i++)
            f->data[i] = (from->data[2 * i] & 15) | from->data[2 * i + 1] << 4;
    } else {
        if (from->size < 256 || !make(f, 8192, from))
            return false;
        for (int i = 0; i < 256; i++) {
            f->data[2 * i] = 0xf0 | (from->data[i] & 15);
            f->data[2 * i + 1] = 0xf0 | from->data[i] >> 4;
        }
    }
    return true;
}

/* gambatte keeps when the clock stood at zero, mGBA the clock and when it was read.
 * A start that lies ahead of now would stop gambatte for good. */
static bool clock_for(const struct file *from, const char *to, struct file *f)
{
    if (!strcmp(to, "mgba")) {
        if (from->size != 8 || !make(f, 48, from))
            return false;
        memset(f->data, 0, 40);
        memcpy(f->data + 40, from->data, 8);
        return true;
    }
    if (from->size != 48)
        return false;
    int64_t past = get32(from->data + 20) + 60ll * get32(from->data + 24) + 3600ll * get32(from->data + 28) +
                   86400ll * (get32(from->data + 32) + 256ll * (get32(from->data + 36) & 1));
    int64_t start = (int64_t)get64(from->data + 40) - past;
    if (start <= 0 || start > time(NULL) || !make(f, 8, from))
        return false;
    for (int i = 0; i < 8; i++)
        f->data[i] = (uint8_t)((uint64_t)start >> 8 * i);
    return true;
}

static struct part need[4];
static int needs;

static struct part *needed(const char *leaf)
{
    struct part *p = &need[needs++];
    snprintf(p->leaf, sizeof(p->leaf), "%s", leaf);
    return p;
}

/* The battery first. False when the new one can't read it. */
static bool convert(const struct side *old, const struct side *new)
{
    const struct file *from = &old->save.file;
    char leaf[NAME_MAX + 1];
    while (needs)
        free(need[--needs].file.data);
    if (old->broken || old->unsure || !readable() || !from->size)
        return false;
    if ((size_t)snprintf(leaf, sizeof(leaf), "%s.srm", stem) >= sizeof(leaf))
        return false;
    if (two_nibbles()) {
        if (!nibbles(from, new->core, &needed(leaf)->file))
            return false;
    } else if (kind == ADVANCE) {
        /* The sizes a cartridge has: EEPROM, SRAM and Flash. */
        if (from->size != 0x200 && from->size != 0x2000 && from->size != 0x8000 && from->size != 0x10000 &&
            from->size != 0x20000)
            return false;
        struct part *p = needed(leaf);
        if (!make(&p->file, from->size, from))
            return false;
        memcpy(p->file.data, from->data, from->size);
    } else if (kind == MEGA_CD) {
        if (from->size != 0x2000)
            return false;
        bool regions = !strcmp(new->core, "genesis_plus_gx");
        for (const char *r = "UEJ"; *r; r++) {
            char brm[] = "scd_U.brm";
            brm[4] = *r;
            struct part *p = needed(regions ? brm : leaf);
            if (!make(&p->file, from->size, from))
                return false;
            memcpy(p->file.data, from->data, from->size);
            if (!regions)
                break;
        }
    } else {
        /* genesis_plus_gx leaves out FF at the end, where the others begin with 00. */
        size_t whole = kind == MEGA_DRIVE ? 0x10000 : kind == SEGA_8 ? 0x8000 : from->size;
        if (from->size > (kind == GAME_BOY ? 0x20000 : whole))
            return false;
        if (kind == MEGA_DRIVE && strcmp(new->core, "picodrive"))
            whole = from->size;
        struct part *p = needed(leaf);
        if (!make(&p->file, whole, from))
            return false;
        memcpy(p->file.data, from->data, from->size);
    }
    if (has_clock() && old->clock.file.size) {
        strcpy(strrchr(leaf, '.'), ".rtc");
        struct part *p = needed(leaf);
        if (!clock_for(&old->clock.file, new->core, &p->file)) {
            free(p->file.data);
            p->file.data = NULL;
            needs--;
        }
    }
    return true;
}

/* One may be longer: a rest that nothing was ever written to is no difference. */
static bool same(const struct file *a, const struct file *b)
{
    const struct file *more = a->size > b->size ? a : b;
    size_t n = a->size < b->size ? a->size : b->size;
    return n && !memcmp(a->data, b->data, n) && all_one(more->data + n, more->size - n);
}

static bool is_clock(const struct part *p)
{
    const char *dot = strrchr(p->leaf, '.');
    return dot && !strcmp(dot, ".rtc");
}

/* ---- The card ---- */

static bool sync_folder(const char *path)
{
    int fd = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    bool ok = fd >= 0 && !fsync(fd);
    if (fd >= 0)
        close(fd);
    return ok;
}

/* Each folder that is new is on the card before anything is put in it. */
static bool folders_of(const char *file)
{
    char path[ROOM + 2 * NAME_MAX];
    struct stat st;
    if ((size_t)snprintf(path, sizeof(path), "%s", file) >= sizeof(path))
        return false;
    for (char *at = path + sizeof(DATA) - 1, *up = NULL; (at = strchr(at + 1, '/')); up = at) {
        *at = 0;
        bool made = !mkdir(path, 0755);
        if (!made && (errno != EEXIST || stat(path, &st) || !S_ISDIR(st.st_mode)))
            return false;
        if (made && up) {
            *up = 0;
            bool ok = sync_folder(path);
            *up = '/';
            if (!ok)
                return false;
        }
        *at = '/';
    }
    return true;
}

/* Whole under another name, on the card, then renamed over whatever is there. */
static bool put(const char *path, const struct file *f)
{
    char dir[ROOM + 2 * NAME_MAX];
    if (!folders_of(path))
        return false;
    snprintf(dir, sizeof(dir), "%s", path);
    *strrchr(dir, '/') = 0;
    const char *staged = strncmp(path, STATES, sizeof(STATES) - 1) ? SAVES STAGED : STATES STAGED;
    int flags = O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW;
    int fd = open(staged, flags, 0644);
    if (fd < 0 && errno == EEXIST) {
        /* Under the save lock, only a plain temporary file can be left from a cut. */
        struct stat st;
        if (!lstat(staged, &st) && S_ISREG(st.st_mode) && st.st_nlink == 1 && !unlink(staged))
            fd = open(staged, flags, 0644);
    }
    bool ok = fd >= 0;
    for (size_t at = 0; ok && at < f->size;) {
        ssize_t n = write(fd, f->data + at, f->size - at);
        ok = n > 0;
        at += ok ? (size_t)n : 0;
    }
    ok = ok && (!f->when.tv_sec || !futimens(fd, (struct timespec[]){ f->when, f->when })) && !fsync(fd);
    if (fd >= 0 && close(fd))
        ok = false;
    ok = ok && !rename(staged, path) && sync_folder(dir);
    if (!ok && fd >= 0)
        unlink(staged);
    return ok;
}

/* The first free NAME.bird-N, unless one of them already holds the same. */
static bool keep(const char *dir, const struct part *p)
{
    char leaf[NAME_MAX + 16], path[ROOM + 2 * NAME_MAX];
    for (int i = 1; i < 1000; i++) {
        struct part there = {0};
        if ((size_t)snprintf(leaf, sizeof(leaf), "%s.bird-%d", p->leaf, i) > NAME_MAX)
            return false;
        int found = take(dir, leaf, &there);
        bool twin = found > 0 && there.file.size == p->file.size && !memcmp(there.file.data, p->file.data, p->file.size);
        bool empty = !found;
        free(there.file.data);
        if (twin)
            return sync_folder(dir);
        if (!empty)
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, leaf);
        return put(path, &p->file);
    }
    return false;
}

/* The folder and name of this core's resume point for the game. 1, 0 or -1 as take().
 * Only the folder this build uses: one for an older form of its states loads nowhere. A core
 * this build doesn't know, or a name too long for a file, has none. */
static int resume_point(const char *core, char dir[ROOM], char leaf[NAME_MAX + 1])
{
    char path[ROOM + NAME_MAX + 2];
    size_t i = 0;
    while (i < ROWS && strcmp(rows[i].core, core))
        i++;
    if (i == ROWS || (size_t)snprintf(leaf, NAME_MAX + 1, "%s.state.auto", stem) > NAME_MAX ||
        (size_t)snprintf(dir, ROOM, STATES "%s/%s", rows[i].states, title) >= ROOM)
        return 0;
    snprintf(path, sizeof(path), "%s/%s", dir, leaf);
    return !access(path, F_OK) ? 1 : errno == ENOENT || errno == ENOTDIR ? 0 : -1;
}

/* A resume point holds a Sega CD's memory, and RetroArch does not know this core's
 * files: it would put the older memory back. It goes to a free slot. A copy first,
 * because a cut in a rename to a new name can lose the file on exFAT. */
static bool resume_aside(const char *core)
{
    char dir[ROOM], leaf[NAME_MAX + 1], slot[NAME_MAX + 32], path[ROOM + 2 * NAME_MAX];
    struct part state = {0}, there = {0}, picture = {0};
    int found = resume_point(core, dir, leaf);
    if (found <= 0)
        return !found;
    if (take_most(dir, leaf, &state, LARGEST_STATE) < 0)
        return false;
    bool ok = false;
    for (int i = 1; !ok && i < 1000; i++) {
        if ((size_t)snprintf(slot, sizeof(slot), "%s.state%d", stem, i) > NAME_MAX)
            break;
        found = take_most(dir, slot, &there, LARGEST_STATE);
        /* A run that was cut made this copy already. */
        ok = found > 0 && there.file.size == state.file.size && !memcmp(there.file.data, state.file.data, state.file.size);
        if (found)
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, slot);
        if (!put(path, &state.file))
            break;
        ok = true;
        strcat(path, ".png");
        strcat(slot, ".png");
        if (strlen(leaf) + 4 <= NAME_MAX && take(dir, strcat(leaf, ".png"), &picture) > 0)
            put(path, &picture.file);       /* losing the picture loses no progress */
    }
    snprintf(path, sizeof(path), "%s/%s.state.auto", dir, stem);
    ok = ok && sync_folder(dir) && !unlink(path) && sync_folder(dir);
    strcat(path, ".png");
    if (ok)
        unlink(path);
    free(state.file.data);
    free(there.file.data);
    free(picture.file.data);
    return ok;
}

/* ---- A resume point that knows more than the save ---- */

/* RetroArch's state ends in a block of ours (bird-pair.h) with the battery it was made
 * with. When the card took the state but not the battery, `old` names the file that
 * still stands there. */
struct pair_head { char tag[4]; uint32_t length, version, parts; char writer[72]; };
struct pair_part { uint32_t type, size, flags, inside; char old[72]; };
enum { PAIR_HELD = 1, PAIR_TAIL = 16 };

/* 1, 0, or -1 when the card can't say. */
static int resume_knows_more(const struct side *s)
{
    char dir[ROOM], leaf[NAME_MAX + 1], now[72] = "";
    struct part state = {0};
    int64_t size;
    bool more = false;
    int found = resume_point(s->core, dir, leaf);
    if (found > 0)
        found = take_most(dir, leaf, &state, LARGEST_STATE);
    if (found <= 0) {
        free(state.file.data);
        return found == -1 ? -1 : 0;
    }
    size = (int64_t)state.file.size;
    uint8_t *all = unpack(state.file.data, &size), *p = all ? all + 8 : NULL, *end = all ? all + size : NULL;
    while (all && size >= 24 && !memcmp(all, "RASTATE\1", 8) && end - p >= 8 && memcmp(p, "BIRD", 4) && memcmp(p, "END ", 4)) {
        uint64_t n = ((uint64_t)get32(p + 4) + 7) & ~7ull;
        if (n > (uint64_t)(end - p - 8))
            break;
        p += 8 + n;
    }
    if (all && size >= 24 && (size_t)(end - p) > sizeof(struct pair_head) + PAIR_TAIL && !memcmp(p, "BIRD", 4)) {
        struct pair_head head;
        struct pair_part part;
        const size_t prefix = p - all;      /* a part inside lies before the block */
        memcpy(&head, p, sizeof(head));
        p += sizeof(head);
        end -= PAIR_TAIL;
        for (uint32_t i = 0; i < head.parts && (size_t)(end - p) >= sizeof(part); i++) {
            memcpy(&part, p, sizeof(part));
            p += sizeof(part);
            const uint8_t *data = part.inside ? all + part.inside : p;
            const size_t padded = ((size_t)part.size + 7) & ~(size_t)7;
            if (!part.size || (part.inside ? part.inside > prefix || part.size > prefix - part.inside :
                               padded > (size_t)(end - p)))
                break;
            if (!part.inside)
                p += padded;
            if (part.type || (part.flags & PAIR_HELD))      /* 0 is the battery */
                continue;
            struct file battery = { .data = (uint8_t *)data, .size = part.size };
            if (!s->there)
                more = !no_progress(&battery);
            else if (part.size != s->save.file.size || memcmp(data, s->save.file.data, part.size)) {
                bird_sha256(now, s->save.file.data, s->save.file.size);
                more = !memcmp(now, part.old, 65);
            }
        }
    }
    free(all);
    return more;
}

static bool unfinished(const struct side *new)
{
    for (int i = 0; i < needs; i++) {
        struct part there = {0};
        int found = take(new->dir, need[i].leaf, &there);
        bool done = found > 0 && (is_clock(&need[i]) ?
                    there.file.size == need[i].file.size && !memcmp(there.file.data, need[i].file.data, there.file.size) :
                    same(&there.file, &need[i].file));
        free(there.file.data);
        if (!done)
            return true;
    }
    return false;
}

/* What loses is on the card before the first of it is replaced. */
static bool carry(const struct side *new, bool equal)
{
    char path[ROOM + 2 * NAME_MAX];
    bool timed = false;
    for (int i = 0; i < needs; i++) {
        struct part there = {0};
        int found = take(new->dir, need[i].leaf, &there);
        bool other = found > 0 && !no_progress(&there.file) && !same(&there.file, &need[i].file);
        bool ok = (found >= 0 || (found == BROKEN && is_clock(&need[i]))) && (!other || keep(new->dir, &there));
        timed |= is_clock(&need[i]);
        free(there.file.data);
        if (!ok)
            return false;
    }
    /* If both hold the same, its resume point fits. After a cut it is away already. */
    if (kind == MEGA_CD && !equal && !strcmp(new->core, "genesis_plus_gx") && !resume_aside(new->core))
        return false;
    /* No clock to bring: the one of another save must not run on with this one. */
    if (!equal && !timed && new->clock.file.size) {
        snprintf(path, sizeof(path), "%s/%s", new->dir, new->clock.leaf);
        if (!keep(new->dir, &new->clock) || unlink(path) || !sync_folder(new->dir))
            return false;
    }
    for (int i = 0; i < needs; i++) {
        if ((size_t)snprintf(path, sizeof(path), "%s/%s", new->dir, need[i].leaf) >= sizeof(path) ||
            !put(path, &need[i].file))
            return false;
    }
    printf("Bird save carried title=%s to=%s files=%d\n", title, new->core, needs);
    return true;
}

/* A short read could hide the game in a path or the last few copies in a list.
 * Paths fit a fixed buffer. For a list, allocate just the size on the card. */
static ssize_t read_note(int fd, char **text, size_t room)
{
    struct stat st;
    ssize_t n = -1;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size >= 0 && (uint64_t)st.st_size < room) {
        if (!*text)
            *text = malloc((size_t)st.st_size + 1);
        if (*text && read_exactly(fd, *text, (size_t)st.st_size))
            n = st.st_size;
    }
    close(fd);
    return n;
}

/* A save of this game by this core that only RAM has. Another game's is no reason to
 * wait, nor is one whose later one is on the card. A claim that is gone meanwhile has
 * arrived. 1, 0, or -1 when one can't be read. */
static int on_its_way(const char *core)
{
    char path[ROOM], text[ROOM], mark[ROOM], game_mark[ROOM];
    struct dirent *e, *in;
    bool waiting = false, failed = false;
    DIR *dir = opendir(BIRD_RUN), *claim;
    failed = !dir && errno != ENOENT;
    snprintf(mark, sizeof(mark), "/%s_p2", core);
    if ((size_t)snprintf(game_mark, sizeof(game_mark), "/%s/", title) >= sizeof(game_mark))
        return true;
    while (dir && !waiting && (e = bird_next(dir, &failed))) {
        if (strncmp(e->d_name, "unsaved-", 8))
            continue;
        snprintf(path, sizeof(path), BIRD_RUN "/%s/superseded", e->d_name);
        if (!access(path, F_OK))
            continue;
        snprintf(path, sizeof(path), BIRD_RUN "/%s", e->d_name);
        claim = opendir(path);
        failed |= !claim && errno != ENOENT && errno != ENOTDIR;
        while (claim && !waiting && (in = bird_next(claim, &failed))) {
            const char *dot = strrchr(in->d_name, '.');
            if (!dot || strcmp(dot, ".path"))
                continue;
            int fd = openat(dirfd(claim), in->d_name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
            char *into = text;
            ssize_t n = fd < 0 ? errno == ENOENT ? 0 : -1 : read_note(fd, &into, sizeof(text));
            failed |= n < 0 || (fd >= 0 && (!n || memchr(text, 0, (size_t)n)));
            text[n > 0 ? n : 0] = 0;
            waiting = strstr(text, mark) && strstr(text, game_mark);
        }
        if (claim)
            closedir(claim);
    }
    if (dir)
        closedir(dir);
    return waiting ? 1 : failed ? -1 : 0;
}

static void save_again(void)
{
    pid_t pid = fork();
    if (!pid) {
        execl(CLIENT, CLIENT, "save-again", (char *)NULL);
        _exit(127);
    }
    while (pid > 0 && waitpid(pid, NULL, 0) < 0 && errno == EINTR)
        ;
}

/* ---- The screen ---- */

enum answer { BACK, START, BRING };
enum question { ONLY_OLD, BOTH, EITHER, CANNOT, UNSURE, FIRST_THERE, POSITIONS };

#ifdef CARRY_TEST
static void card_trouble(void) { puts("SAY not now"); }
static void busy(void) {}
static enum answer ask(enum question q, const struct side *old, const struct side *new)
{
    static int turn;
    const char *all = getenv("ANSWERS"), *hook = getenv("WHILE_ASKED");
    printf("ASK %s old=%s new=%s cart=%d\n", q == ONLY_OLD ? "only-old" : q == BOTH ? "both" : q == EITHER ? "either" : q == CANNOT ? "cannot" : q == UNSURE ? "unsure" : q == POSITIONS ? "positions" : "first-there", old->core, new->core, old->cart);
    if (hook && !turn && system(hook))
        abort();
    char c = all && strlen(all) > (size_t)turn ? all[turn] : 'b';
    turn++;
    return c == 'c' ? BRING : c == 's' ? START : BACK;
}
#else
#include "bird-carry-screen.h"
#endif

/* ---- One start ---- */

static bool alike(const struct part *a, const struct part *b)
{
    return a->file.size == b->file.size && !strcmp(a->leaf, b->leaf) &&
           (!a->file.size || !memcmp(a->file.data, b->file.data, a->file.size));
}

static bool unchanged(const struct side *a, const struct side *b)
{
    return a->there == b->there && alike(&a->save, &b->save) && alike(&a->clock, &b->clock);
}

/* Held from the last look to the last rename: a sync puts saves in place under it. */
static int hold(void)
{
    int fd = open(BIRD_RUN "/save-adopt.lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    while (fd >= 0 && flock(fd, LOCK_EX))
        if (errno != EINTR) {
            close(fd);
            return -1;
        }
    return fd;
}

static int trouble(void)
{
    card_trouble();
    return GO_BACK;
}

/* The game starts, and only once the note is on the card: without it the way back to
 * the other emulator would ask nothing and an older save would run. */
static int settle(const char *core)
{
    char path[ROOM], text[64];
    int n = snprintf(text, sizeof(text), "%s\n", core);
    struct file f = { .data = (uint8_t *)text, .size = (size_t)n };
    int lock = hold();
    bool ok = lock >= 0 && (size_t)snprintf(path, sizeof(path), NOTES "%s", title) < sizeof(path) && put(path, &f);
    if (lock >= 0)
        close(lock);
    return ok ? 0 : trouble();
}

static bool folder_is(const char *name)
{
    return !strcmp(folder, name);
}

/* Progress of this core that its save on the card doesn't show. 1, 0 or -1 as below. */
static int knows_more(const struct side *s)
{
    int found = kind == NONE ? 0 : on_its_way(s->core);
    return found || kind == NONE ? found : resume_knows_more(s);
}

/* Anything to ask about? 1, 0, or -1 when the card can't say. */
static int has_some(struct side *s, const char *core)
{
    return !look(s, core) ? -1 : s->there ? 1 : knows_more(s);
}

/* Nobody knows which core ran the game last: the other one with something for it. If
 * there are two, one with more than the card shows, then the newest. */
static int who_had_it(const char *new, struct side *s, const char **who)
{
    struct timespec best = {0};
    *who = NULL;
    for (size_t i = 0; i < ROWS; i++) {
        if (!folder_is(rows[i].folder) || !strcmp(rows[i].core, new))
            continue;
        int some = has_some(s, rows[i].core);
        if (some < 0)
            return -1;
        if (!some)
            continue;
        int more = knows_more(s);
        if (more < 0)
            return -1;
        if (*who && !more && !newer(s->save.file.when, best))
            continue;
        *who = rows[i].core;
        best = s->save.file.when;
        if (more)
            break;
    }
    return *who != NULL;
}

/* ---- GBA: arqGBA opens mGBA's saved positions (arqgba-states.patch) ---- */

/* A folder's .carried names what was copied into it, "@sha256 size seconds name" a line:
 * such a file, still as it was copied, may be replaced by a newer one, and is no position of
 * the emulator whose folder it is. */
#define CARRIED ".carried"
/* The base slot and 1 through 999, each with a picture. Both versions can be on the list. */
#define POSITION_FILES (2 * 1000)
#define RECORD_ROOM (NAME_MAX + 110)
#define MOST_CARRIED (2 * POSITION_FILES * RECORD_ROOM)

static bool states_of(const char *core, char dir[ROOM])
{
    for (size_t i = 0; i < ROWS; i++)
        if (folder_is(rows[i].folder) && !strcmp(rows[i].core, core))
            return (size_t)snprintf(dir, ROOM, STATES "%s/%s", rows[i].states, title) < ROOM;
    return false;
}

/* False when there is one that the card doesn't give back. Damage costs the lines it hit. */
static bool read_carried(const char *dir, char **out)
{
    char path[ROOM + sizeof(CARRIED) + 1];
    *out = NULL;
    snprintf(path, sizeof(path), "%s/" CARRIED, dir);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return bird_no_such(errno);
    ssize_t n = read_note(fd, out, MOST_CARRIED);
    char *list = *out;
    if (n < 0) {
        free(list);
        *out = NULL;
        return false;
    }
    /* A zero spoils its line. It can't end one record or start another. */
    if (n > 0 && memchr(list, 0, (size_t)n)) {
        char *start = list;
        for (ssize_t i = 0; i < n; i++) {
            if (list[i] == '\n')
                start = list + i + 1;
            else if (!list[i]) {
                list[i] = '?';
                *start = '?';
            }
        }
    }
    list[n] = 0;
    return true;
}

/* Read a position only when its name, size and time match, or we need to copy it.
 * The caller keeps the last source file so a single copy needs just one read. */
static bool position_digest(const char *dir, const char *leaf, struct part *part, char digest[65])
{
    struct part scratch = {0};
    struct part *p = part ? part : &scratch;
    bool ok = take_most(dir, leaf, p, LARGEST_STATE) > 0;
    if (ok)
        bird_sha256(digest, p->file.data, p->file.size);
    free(scratch.file.data);
    return ok;
}

enum origin { OWN, COPIED, OLD_LIST, UNREADABLE, UNCHECKED };

/* Compare exactly what we write. FAT and exFAT can round by up to two seconds. */
static bool same_record(const char *info, const char *end, const char *leaf, size_t length, const struct stat *st)
{
    static const int offsets[] = { 0, -1, 1, -2, 2 };
    if ((size_t)(end - info) <= length || *(end - length - 1) != ' ' || memcmp(end - length, leaf, length))
        return false;
    for (size_t i = 0; i < sizeof(offsets) / sizeof(*offsets); i++) {
        char prefix[48];
        long long seconds;
        if (__builtin_add_overflow(st->st_mtim.tv_sec, offsets[i], &seconds))
            continue;
        int n = snprintf(prefix, sizeof(prefix), "%lld %lld ", (long long)st->st_size, seconds);
        if (n > 0 && (size_t)n == (size_t)(end - info) - length && !memcmp(info, prefix, (size_t)n))
            return true;
    }
    return false;
}

/* When no replacement is due, a single record can stay on the list without reading the
 * file again. Only a check of the bytes can allow a replacement or skip the warning. */
static enum origin origin_of(const char *list, const char *dir, const char *leaf, const struct stat *st,
                             bool check, char digest[65])
{
    if (!list || !S_ISREG(st->st_mode) || st->st_size <= 0)
        return OWN;
    enum origin result = OWN;
    size_t length = strlen(leaf);
    const char *candidate = NULL;
    *digest = 0;
    for (const char *line = list; *line; ) {
        const char *end = strchr(line, '\n');
        if (!end)
            break;
        bool hashed = *line == '@' && end - line > 66 && line[65] == ' ';
        if (same_record(hashed ? line + 66 : line, end, leaf, length, st)) {
            if (!hashed)
                result = OLD_LIST;
            else if (!check && !candidate)
                candidate = line + 1;
            else {
                if (!*digest && !position_digest(dir, leaf, NULL, digest))
                    return UNREADABLE;
                if (!memcmp(line + 1, digest, 64) || (candidate && !memcmp(candidate, digest, 64)))
                    return COPIED;
                candidate = NULL;
                check = true;
            }
        }
        line = end + 1;
    }
    if (candidate) {
        memcpy(digest, candidate, 64);
        digest[64] = 0;
        return UNCHECKED;
    }
    return result;
}

static bool as_copied(const char *list, const char *dir, const char *leaf)
{
    char path[ROOM + NAME_MAX + 2], digest[65];
    struct stat st;
    snprintf(path, sizeof(path), "%s/%s", dir, leaf);
    return list && *list && !lstat(path, &st) && origin_of(list, dir, leaf, &st, true, digest) == COPIED;
}

/* NAME.state, NAME.state1 and so on, with their pictures. Not the one a game resumes from by
 * itself. */
static bool position_file(const char *leaf)
{
    size_t n = strlen(stem);
    if (strncmp(leaf, stem, n) || strncmp(leaf + n, ".state", 6))
        return false;
    const char *rest = leaf + n + 6;
    while (*rest >= '0' && *rest <= '9')
        rest++;
    return !*rest || !strcmp(rest, ".png");
}

/* The two offsets point into the new list. No separate copy of a title or hash per slot. */
struct position_change { unsigned hash, name; };
struct copy_list { char *text; size_t used, room; };

static bool add_carried(struct copy_list *list, const struct stat *st, const char *leaf,
                        const char *digest, struct position_change *change)
{
    if (list->room - list->used < RECORD_ROOM) {
        size_t room = list->room ? 2 * list->room : 1024;
        if (room > MOST_CARRIED)
            room = MOST_CARRIED;
        if (room == list->room)
            return false;
        char *text = realloc(list->text, room);
        if (!text)
            return false;
        list->text = text;
        list->room = room;
    }
    int n = snprintf(list->text + list->used, list->room - list->used, "@%s %lld %lld %s\n", digest,
                     (long long)st->st_size, (long long)st->st_mtim.tv_sec, leaf);
    if (n <= 0 || (size_t)n >= list->room - list->used)
        return false;
    if (change) {
        change->hash = (unsigned)(list->used + 1);
        change->name = (unsigned)(list->used + (size_t)n - 1 - strlen(leaf));
    }
    list->used += (size_t)n;
    return true;
}

/* Copies what arqGBA doesn't have yet, or has only as an older copy. The originals are only
 * read. The list is on the card first and names each file as it is and as it will be: after a
 * cut a copy without its line would pass for arqGBA's own and never be renewed. False when the
 * card can't say or won't take one. */
static bool bring_positions(void)
{
    static char from[ROOM], to[ROOM];
    static struct position_change changes[POSITION_FILES];
    struct copy_list kept = {0};
    char *list;
    if (!states_of("mgba", from) || !states_of("arq_gba", to))
        return false;
    int lock = hold();
    if (lock < 0)
        return false;
    if (!read_carried(to, &list)) {
        close(lock);
        return false;
    }
    size_t count = 0;
    struct part source = {0};
    DIR *dir = opendir(from);
    bool ok = dir || bird_no_such(errno), upgrade = false, unread = false;
    char path[ROOM + NAME_MAX + 2], digest[65];
    for (struct dirent *e; ok && dir && (e = bird_next(dir, &unread)); ) {
        const char *leaf = e->d_name;
        struct stat st, there;
        if (!position_file(leaf))
            continue;
        if (strchr(leaf, '\n') || fstatat(dirfd(dir), leaf, &st, AT_SYMLINK_NOFOLLOW)) {
            ok = false;
            break;
        }
        if (!S_ISREG(st.st_mode) || !st.st_size)
            continue;
        snprintf(path, sizeof(path), "%s/%s", to, leaf);
        if (!lstat(path, &there)) {
            bool replace = newer(st.st_mtim, there.st_mtim);
            enum origin origin = origin_of(list, to, leaf, &there, replace, digest);
            if (origin == UNREADABLE) {
                ok = false;
                break;
            }
            if (origin == OLD_LIST && st.st_size == there.st_size) {
                /* A list without hashes can only be upgraded while the two files still agree. */
                char other[65];
                if (!position_digest(from, leaf, NULL, other) || !position_digest(to, leaf, NULL, digest)) {
                    ok = false;
                    break;
                }
                if (!strcmp(other, digest)) {
                    upgrade = true;
                    ok = add_carried(&kept, &there, leaf, digest, NULL);
                }
                continue;
            }
            if (origin != COPIED && origin != UNCHECKED)
                continue;
            ok = add_carried(&kept, &there, leaf, digest, NULL);
            if (!ok || !replace || origin != COPIED)
                continue;
        } else if (!bird_no_such(errno)) {
            ok = false;
            break;
        }
        ok = count < POSITION_FILES && position_digest(from, leaf, &source, digest) &&
             add_carried(&kept, &st, leaf, digest, &changes[count]);
        if (ok)
            count++;
    }
    if (dir)
        closedir(dir);
    free(list);
    ok &= !unread;
    if (ok && (count || upgrade)) {
        snprintf(path, sizeof(path), "%s/" CARRIED, to);
        struct file f = { .data = (uint8_t *)kept.text, .size = kept.used };
        ok = put(path, &f);
    }
    /* The save lock spans both steps. Start with the file already in memory. Check each
     * earlier one against its record when reading it back for the copy. */
    while (ok && count) {
        struct position_change change = changes[--count];
        char *leaf = kept.text + change.name;
        *strchr(leaf, '\n') = 0;
        if (strcmp(source.leaf, leaf))
            ok = position_digest(from, leaf, &source, digest) && !memcmp(digest, kept.text + change.hash, 64);
        snprintf(path, sizeof(path), "%s/%s", to, leaf);
        if (ok)
            ok = put(path, &source.file);
    }
    free(source.file.data);
    free(kept.text);
    close(lock);
    return ok;
}

/* The core whose saved positions the new one can't read, or NULL. `last` ran it last, if known. */
static const char *positions_of(const char *new, const char *last)
{
    for (size_t i = 0; i < ROWS; i++) {
        char path[ROOM];
        if (!folder_is(rows[i].folder) || !strcmp(rows[i].core, new) || (last && strcmp(rows[i].core, last)) ||
            (size_t)snprintf(path, sizeof(path), STATES "%s/%s", rows[i].states, title) >= sizeof(path))
            continue;
        char *list;
        read_carried(path, &list);
        DIR *dir = opendir(path);
        struct dirent *e = NULL;
        bool unread = !dir && !bird_no_such(errno);
        /* What was copied from the other one is its own position still. */
        while (dir && (e = bird_next(dir, &unread)) && (*e->d_name == '.' || as_copied(list, path, e->d_name)))
            ;
        free(list);
        if (dir)
            closedir(dir);
        if (e || unread)
            return rows[i].core;
    }
    return NULL;
}

/* The start of the game. Saved positions never come along, and a GBA player is told so before the
 * first start with the other emulator, also when there was no save to ask about. */
static int begin(const char *new, const char *last, bool asked)
{
    static struct side old, now;
    /* mGBA's come along to arqGBA. If the card won't take them, the screen says they stay. */
    bool brought = kind == ADVANCE && !strcmp(new, "arq_gba") && bring_positions();
    /* The question about the save says that positions stay, but not on the way to arqGBA. */
    bool told = asked && strcmp(new, "arq_gba");
    const char *from = kind == ADVANCE && !told ? positions_of(new, last) : NULL;
    if (from && !(brought && !strcmp(from, "mgba"))) {
        old.core = from;
        now.core = new;
        if (ask(POSITIONS, &old, &now) != START)
            return GO_BACK;
    }
    return settle(new);
}

int main(int argc, char **argv)
{
    static struct side old, new, now;
    if (argc != 6)
        return 2;
    folder = argv[1];
    title = argv[2];
    rom = argv[3];
    const char *to = argv[4], *from = argv[5];
    for (size_t i = 0; i < sizeof(systems) / sizeof(*systems); i++)
        if (folder_is(systems[i].folder))
            kind = systems[i].kind;
    const char *leaf = strrchr(rom, '/');
    if ((size_t)snprintf(stem, sizeof(stem), "%s", leaf ? leaf + 1 : rom) >= sizeof(stem))
        return trouble();
    char *dot = strrchr(stem, '.');
    if (dot)
        *dot = 0;
    /* "?" is a sync's note: nobody knows, but ask (docs/SAVE_CARRY.md). */
    bool noted = strcmp(from, "-") && strcmp(from, "?"), waits = on_its_way(to) > 0;
    const char *last = noted ? from : NULL;
    bool asked = false;
    for (size_t i = 0; i < ROWS && !waits; i++)
        waits = folder_is(rows[i].folder) && on_its_way(rows[i].core) > 0;
    if (waits) {
        busy();
        save_again();
    }
    /* The card refuses the new one's save, so it would refuse the note too. */
    if (on_its_way(to))
        return trouble();
    if (!look(&new, to))
        return trouble();
    /* Only it can say what is wrong with its file. */
    if (new.broken)
        return begin(to, last, false);
    /* A core that ran without making a save says nothing about the others. */
    int some = noted ? has_some(&old, from) : 0;
    if (!some) {
        noted = false;
        some = who_had_it(to, &old, &from);
    }
    if (some < 0)
        return trouble();
    if (!some)
        return begin(to, last, false);
    for (int tries = 0;; tries++) {
        if (!look(&old, from) || !look(&new, to))
            return trouble();
        int first = knows_more(&old);
        if (first < 0)
            return trouble();
        if (first) {
            if (ask(FIRST_THERE, &old, &new) != START)
                return GO_BACK;
            return settle(to);      /* the screen says what stays behind */
        }
        if (!old.there)
            break;
        bool can = convert(&old, &new);
        bool equal = can && new.there && !new.unsure && same(&new.save.file, &need[0].file);
        asked |= !equal;
        enum answer a = equal ? BRING : ask(old.unsure ? UNSURE : !can ? CANNOT : !new.there ? ONLY_OLD : noted ? BOTH : EITHER, &old, &new);
        if (a == BACK)
            return GO_BACK;
        if (a == START || !can)
            break;
        if (equal && !unfinished(&new))
            break;
        int lock = hold();
        bool still = lock >= 0 && look(&now, from) && unchanged(&old, &now) && look(&now, to) && unchanged(&new, &now);
        bool done = still && carry(&new, equal);
        if (lock >= 0)
            close(lock);
        if (lock < 0 || (still && !done) || (!done && tries == 8))
            return trouble();
        if (done)
            break;
        /* A sync brought another save meanwhile: ask about that one. */
    }
    return begin(to, last, asked);
}
