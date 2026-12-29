/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A look (launcher/NAME) with one of its files damaged, or on a card that
 * fails: the real menu runs its tour or any buttons (tools/look/film.c) and
 * must not crash, hang or write over what it could not read. host.py builds
 * one of these for each look and makes the card. */
#include "../apps/card.h"
#include <sanitizer/asan_interface.h>

int __wrap_fsync(int);
static int look_advise(void *, int);
static _Noreturn void look_leave(int);
#define FILM_FSYNC(fd) __wrap_fsync(fd)
#define FILM_MADVISE(at, length, how) look_advise(at, how)
#define exit(code) look_leave(code)
#define fprintf(file, ...) ((file) == stderr && !getenv("DAMAGED_SHOW") ? 0 : fprintf(file, __VA_ARGS__))      /* its counts */
/* A mapped file is a copy to its last byte, so that reading past it is seen. */
static const char *lost;        /* of this file the last page can't be read once it is mapped */
static void *lost_at;
static void *look_map(size_t size, int fd)
{
    char *at = malloc(size);
    if (!at || __real_pread(fd, at, size, 0) != (ssize_t)size)
        return MAP_FAILED;
    if (lost && !strcmp(card_name(fd), lost)) {
        lost_at = at;
        __asan_poison_memory_region(at + (size - 1) / 4096 * 4096, (size - 1) % 4096 + 1);
    }
    return at;
}
/* To have the pages read now fails for that one. To give pages back changes nothing. */
static int look_advise(void *at, int how)
{
    if (how != 22 || !lost_at || at != lost_at)
        return 0;
    errno = EFAULT;
    return -1;
}
/* How often the damaged file was opened: not again for every picture. */
static const char *watched;
static int openings;
static int look_open(int folder, const char *path, int flags, int mode)
{
    if (watched && !strcmp(strrchr(path, '/') ? strrchr(path, '/') + 1 : path, watched))
        openings++;
    return openat(folder, path, flags, mode);
}
#define OFTEN 40
#define TOO_OFTEN 95
#define openat look_open
#define mmap(at, size, access, flags, fd, from) look_map(size, fd)
#define main film_main
#include "../../look/film.c"
#undef main
#undef exit
#undef fprintf
#undef mmap
#undef openat

/* Under a page, the panel or a dimmed screen a look must not ask to be woken at once. */
static __attribute__((unused)) void look_waits(void)
{
    if (!look_poll_timeout(5000))
        too_long(0);
}

#ifdef PL_START
/* A game's details of which no word has its end. */
static void details(void)
{
    view = VIEW_GAMES, active_system = 0, selection = 0;
    picture_item = item_on_row(0), picture_has_about = 1;
    memset(&picture_about, 'x', sizeof(picture_about));
    for (int what = 0; what < 6; what++)
        (void)ms_detail(what);
}
#endif
#ifdef PP_FRONT
/* Every game picked up in Pipit's room, and its words read. */
static void details(void)
{
    runtime_dir_fd = storage_dir_fd = config_dir_fd = -1;
    close_art();
    for (u32 game = 0; game < catalog.entry_count; game++) {
        pp.held = ITEM_NONE;
        pp_take(game);
        rd_facts(pp_full, &(struct rd_game){ "", "", "", "", "", "", pp_has_about ? pp_about.text : "", "" });
    }
}
#endif

static _Noreturn void look_leave(int code)
{
    if (card.fault == POWER_CUT)
        card_lose();
#ifdef LOOK_LAST
    LOOK_LAST;                  /* what the tour does not reach */
#endif
    _exit(openings > OFTEN ? TOO_OFTEN : code);
}

/* ---- The card and the buttons ---- */

/* Where one of the handheld's files is: the card, the start archive and /sys too. */
static const char *at(const char *path)
{
    static char whole[4][500];
    static int turn;
    turn = (turn + 1) % 4;
    snprintf(whole[turn], sizeof(*whole), "%s%s", card.root, path);
    return whole[turn];
}

static struct kept { char path[300]; char *bytes; size_t size; char target; } files[96];
static int file_count, targets[32], target_count, own[8], own_count, written[8], written_count;
static char tour[400][16];
static int tour_lines;

static void read_card(void)
{
    char line[400];
    FILE *list = fopen(getenv("LOOK_CARD"), "r");
    if (!list)
        abort();
    while (fgets(line, sizeof(line), list) && file_count < 96) {
        struct kept *f = &files[file_count];
        char *path = line + 2, *from = strchr(path, '\t');
        struct stat st;
        from[strcspn(from, "\n")] = 0, *from++ = 0;
        snprintf(f->path, sizeof(f->path), "%s", path);
        f->target = *line;
        int fd = __real_open(from, O_RDONLY);
        if (fd < 0 || fstat(fd, &st))
            abort();
        f->size = (size_t)st.st_size, f->bytes = malloc(f->size + 1);
        if (__real_read(fd, f->bytes, f->size) != (ssize_t)f->size)
            abort();
        __real_close(fd);
        if (getenv("LOOK_ONLY") && !strstr(f->path, getenv("LOOK_ONLY")))
            f->target = '-';            /* to try one file by hand */
        if (f->target != '-')
            targets[target_count++] = file_count;
        if (f->target == 'W' || f->target == 'O')
            own[own_count++] = file_count;
        if (f->target == 'W')
            written[written_count++] = file_count;
        file_count++;
    }
    fclose(list);
    list = fopen(getenv("LOOK_TOUR"), "r");
    while (list && fgets(line, sizeof(line), list) && tour_lines < 400) {
        unsigned long wait;
        char button[16], name[40] = "";
        if (*line == '#' || sscanf(line, "%lu %15s %39s", &wait, button, name) < 2 || strchr("HGWN", *button))
            continue;
        /* Faster than the film: what moves meanwhile is most of the work. */
        snprintf(tour[tour_lines++], 16, "%lu %c %.4s\n", wait < 99999 ? wait / 3 : 33333, *button == 'p' ? '.' : *button,
                 strchr("jVS", *button) ? name : "");
    }
    if (list)
        fclose(list);
}

/* What is pressed: the look's own tour up to somewhere, anything, or both. */
static FILE *presses(bool whole_tour)
{
    static char text[16384];
    size_t n = 0;
    int from_tour = whole_tour ? tour_lines : (int)chance((uint32_t)tour_lines + 1), any = whole_tour ? 0 : (int)chance(40);
    for (int i = 0; i < from_tour; i++)
        n += (size_t)sprintf(text + n, "%s", tour[i]);
    for (int i = 0; i < any; i++)
        n += (size_t)sprintf(text + n, "%u %c\n", chance(8) ? 20 + chance(400) : 3000, "uuudddlrlrlraaabbxytssL"[chance(23)]);
    n += (size_t)sprintf(text + n, "1500 .\n");
    return fmemopen(text, n, "r");
}

static int menu(void *whole_tour)
{
    if (getenv("DAMAGED_SHOW"))
        dprintf(2, "%s\n", card_now->what);
    film_root = card.root;
    film_script = presses(whole_tour != NULL);
    film_due = 1000;
    film_video = __real_fopen("/dev/null", "wb");
    application();
    look_leave(0);
}

static void put_card(int but)
{
    for (int i = 0; i < file_count; i++)
        if (i != but)
            card_put(at(files[i].path), files[i].bytes, files[i].size);
}

/* ---- What a look remembers ---- */

static bool digit_below(char c, int below) { return c >= '0' && c < '0' + below; }

/* The file is as the look itself writes it, to the last byte. */
static bool as_written(const char *path, const char *b, size_t n)
{
    const char *name = strrchr(path, '/') + 1;
    if (memchr(b, 0, n))
        return false;
    if (!strcmp(name, "robin.txt"))
        return n == 3 && digit_below(b[0], 5) && digit_below(b[1], 2) && digit_below(b[2], 4);
    if (!strcmp(name, "magpie.txt"))
        return n == 13 && !memcmp(b, "magpie 1 ", 9) && b[12] == '\n' && strspn(b + 9, "0123456789abcdef") == 3;
    if (!strcmp(name, "lyrebird")) {
        const char *end = memchr(b, '\n', n);
        return n > 16 && !memcmp(b, "lyrebird 1\n", 11) && digit_below(b[11], 3) && digit_below(b[12], 8) &&
               digit_below(b[13], 8) && digit_below(b[14], 2) && b[15] == '\n' && end &&
               memchr(b + 16, '\n', n - 16) == b + n - 1;
    }
    if (!strcmp(name, "swift")) {
        int done = 0, deck, id, x, y, count = 0;
        char again[40];
        if (sscanf(b, "t %d\n%n", &deck, &done) != 1 || deck < 0 || deck > 9)
            return false;
        while ((size_t)done < n) {
            int length = 0;
            if (sscanf(b + done, "s %d %d %d%n", &id, &x, &y, &length) != 3 || id < 0 || id > 11 || x < 0 || x >= 720 ||
                y < 0 || y >= 480 || ++count > 24 || snprintf(again, sizeof(again), "s %d %d %d\n", id, x, y) != length + 1 ||
                memcmp(again, b + done, (size_t)length + 1))
                return false;
            done += length + 1;
        }
        return true;
    }
    abort();
}

/* The finds of the magpie only ever grow. */
static unsigned found(const char *b) { return (unsigned)strtoul(b + 9, NULL, 16); }

/* ---- Cases ---- */

#define A_FOLDER DAMAGES
#define NO_READ (DAMAGES + 1)
#define NO_OPEN (DAMAGES + 2)
#define NO_PAGE (DAMAGES + 3)
#define HUGE (DAMAGES + 4)      /* 5 GB: a wrong length, zeros behind the end */
#define A_PIPE (DAMAGES + 5)
#define HOWS (DAMAGES + 6)

/* One file damaged or not to be read. */
static void reading_case(void)
{
    bool of_look = own_count && chance(3);
    int which = of_look ? own[chance((uint32_t)own_count)] : targets[chance((uint32_t)target_count)];
    int how = of_look && !chance(3) ? A_FOLDER + (int)chance(6) : 1 + (int)chance(HOWS - 3);
    struct kept *f = &files[which];
    const char *name = strrchr(f->path, '/') + 1;
    size_t size = f->size, now_size;
    uint8_t *bytes = damaged(f->bytes, f->size, how < DAMAGES ? (enum damage)how : INTACT, &size);
    char beside[320];
    bool unended = strstr(name, ".pix") && chance(3);   /* no text in it has its end */
    for (size_t i = 0; unended && i < size; i++)
        bytes[i] = bytes[i] ? bytes[i] : ' ';
    put_card(which);
    /* These are in memory: a page of them is always there. */
    if (how == NO_PAGE && strstr(f->path, "start.bird"))
        how = NO_READ;
    if (how == A_PIPE && !strstr(f->path, "/.config/"))    /* exFAT has none */
        how = A_FOLDER;
    if (how == A_FOLDER)
        card_put_folder(at(f->path));
    else if (how == A_PIPE) {
        card_folders(at(f->path));
        mkfifo(at(f->path), 0600);
    }
    else
        card_put(at(f->path), bytes, size);
    if (how == NO_PAGE)
        lost = strdup(at(f->path));
    else if (how == HUGE)
        (void)!truncate(at(f->path), 5LL << 30);
    else if (how == NO_READ || how == NO_OPEN) {
        card.fault = how == NO_READ ? READ_FAILS : OPEN_FAILS;
        card.at = 1, card.on = true, card.only = name;
    }
    doing("%s: %s%s", name, unended ? "no text ends, " : "", how < DAMAGES ? damage_names[how] : how == A_FOLDER ? "a folder" : how == NO_READ ? "not read" :
          how == NO_PAGE ? "a page not read" : how == HUGE ? "5 GB long" : how == A_PIPE ? "a pipe" : "not opened");
    watched = f->target == 'O' ? name : NULL;
    if (in_child(menu, chance(3) || how == HUGE || how == A_PIPE ? &card : NULL) == TOO_OFTEN)
        bad("read again and again");
    card.fault = NO_FAULT, card.only = NULL, lost = watched = NULL;
    snprintf(beside, sizeof(beside), "%s.damaged", f->path);
    if (f->target == 'W' && how != A_FOLDER && how != HUGE) {
        char *now = card_get(at(f->path), &now_size);
        bool same = now && now_size == size && !memcmp(now, bytes, size);
        if (how > A_FOLDER && how != NO_PAGE && !same)
            bad("written over");
        if (how < DAMAGES && !same && !as_written(f->path, (char *)bytes, size) && size && !card_is(at(beside), bytes, size))
            bad("no copy of the damaged file");
        if (how < DAMAGES && !same && now && !as_written(f->path, now, now_size))
            bad("not whole: %.60s", now);
        free(now);
    }
    /* The others are as before, or written whole. */
    for (int i = 0; i < written_count; i++) {
        struct kept *w = &files[written[i]];
        char *now = written[i] == which ? NULL : card_get(at(w->path), &now_size);
        if (written[i] != which && (!now || !as_written(w->path, now, now_size)))
            bad("%s is not whole: %.60s", w->path, now ? now : "(gone)");
        free(now);
    }
    free(bytes);
}

/* The card is full, fails or loses power while the look writes. */
static void writing_case(void)
{
    static const enum fault faults[] = { WRITE_FAILS, CARD_FULL, POWER_CUT };
    put_card(-1);
    card.fault = faults[chance(3)];
    card.at = 1 + (int)chance(30), card.on = card.fault != POWER_CUT && chance(2);
    doing("fault %d at call %d%s", card.fault, card.at, card.on ? " and on" : "");
    in_child(menu, chance(4) ? &card : NULL);
    card.fault = NO_FAULT;
    for (int i = 0; i < written_count; i++) {
        struct kept *w = &files[written[i]];
        size_t now_size;
        char *now = card_get(at(w->path), &now_size);
        if (!now || !as_written(w->path, now, now_size))
            bad("%s is not whole: %zu bytes, %.60s", strrchr(w->path, '/') + 1, now ? now_size : 0, now ? now : "(gone)");
        else if (strstr(w->path, "magpie") && (found(now) & found(w->bytes)) != found(w->bytes))
            bad("finds are gone");
        free(now);
    }
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { reading_case, writing_case };
    kinds[kind_of(written_count ? 2 : 1)]();
}

int main(int argc, char **argv)
{
    read_card();
    return run_cases(argc, argv);
}
