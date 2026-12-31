/* Looks at pictures (apps/photos/README.md).
 *
 * photos [FILE]    that picture first, for a file browser
 *
 * Reading a file, unpacking it and making it small happens in short-lived processes that
 * write into memory shared with this one. This process only draws what is there, so a
 * button is answered at once, a broken file can't end the viewer, and moving on ends
 * work nobody needs any more. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include "../kit/bird-kit-layout.h"
#include "decode.h"

#define ACROSS 4
#define DOWN (3 + (KIT_H - 480) / (CELL_H + 8))
#define CELL_W ((KIT_W - 100 - (ACROSS - 1) * 12) / ACROSS)
#define CELL_H 108
#define GRID_Y 74
#define JOBS 4                          /* one for each core */
#define THUMBS 96
#define FITS 5                          /* before, this one, two after, and one spare */
#define NOTHING -1
#define ROOM(w, h) (sizeof(struct picture) + (size_t)(w) * (size_t)(h) * 4)

/* ---- The pictures on the card ---- */

struct entry {
    char *name;
    int thumb, fit, turn;               /* places in memory, or NOTHING */
};
struct album {
    char *folder, *title;
    int count;
};
static struct album *albums;
static int album_count;
static size_t album_room;
static struct entry *entry;
static int count, chosen;
static struct album *album;
static bool quit;

static bool picture_name(const char *name)
{
    static const char *const kinds[] = { ".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif", ".bmp" };
    const char *dot = strrchr(name, '.');
    if (*name == '.' || !dot)           /* also what macOS leaves beside a file */
        return false;
    for (size_t i = 0; i < sizeof(kinds) / sizeof(*kinds); i++)
        if (!strcasecmp(dot, kinds[i]))
            return true;
    return false;
}

static int by_title(const void *a, const void *b)
{
    return strverscmp(((const struct album *)a)->title, ((const struct album *)b)->title);
}

static int by_name(const void *a, const void *b)
{
    return strverscmp(((const struct entry *)a)->name, ((const struct entry *)b)->name);
}

static struct dirent *next_file(DIR *dir, int *error)
{
    errno = 0;
    struct dirent *e = readdir(dir);
    if (!e && errno)
        *error = DAMAGED;
    return e;
}

/* Only names are read here, so thousands of pictures cost one directory each. */
static int find_albums(const char *folder, const char *title, int deeper)
{
    DIR *dir = opendir(folder);
    struct dirent *e;
    int pictures = 0, error = 0;
    size_t folder_length = strlen(folder);
    if (!dir)
        return errno == ENOENT ? 0 : DAMAGED;
    while ((e = next_file(dir, &error))) {
        if (*e->d_name == '.')
            continue;
        char path[1024];
        int kind = e->d_type;
        /* A known regular file needs only its name. Retain the existing
         * complete-path bound without constructing a path for every picture. */
        if (kind == DT_REG) {
            if (folder_length + 1 + strlen(e->d_name) < sizeof(path) && picture_name(e->d_name))
                pictures++;
            continue;
        }
        if (kind != DT_UNKNOWN && (kind != DT_DIR || !deeper))
            continue;
        if (snprintf(path, sizeof(path), "%s/%s", folder, e->d_name) >= (int)sizeof(path))
            continue;
        struct stat st;
        if (kind == DT_UNKNOWN) {
            if (stat(path, &st)) {
                if (errno != ENOENT)
                    error = DAMAGED;
                continue;
            }
            kind = S_ISDIR(st.st_mode) ? DT_DIR : S_ISREG(st.st_mode) ? DT_REG : DT_UNKNOWN;
        }
        if (kind == DT_DIR && deeper) {
            int problem = find_albums(path, e->d_name, deeper - 1);
            if (problem)
                error = problem;
        } else if (kind == DT_REG && picture_name(e->d_name))
            pictures++;
    }
    closedir(dir);
    if (!pictures)
        return error;
    if (album_count == INT_MAX)
        return TOO_BIG;
    if ((size_t)album_count == album_room) {
        size_t room = album_room ? album_room * 2 : 1;
        if (room > INT_MAX)
            room = INT_MAX;
        if (room > SIZE_MAX / sizeof(*albums))
            return TOO_BIG;
        struct album *more = realloc(albums, sizeof(*albums) * room);
        if (!more)
            return TOO_BIG;
        albums = more;
        album_room = room;
    }
    struct album a = { strdup(folder), strdup(title), pictures };
    if (!a.folder || !a.title) {
        free(a.folder);
        free(a.title);
        return TOO_BIG;
    }
    albums[album_count++] = a;
    return error;
}

/* ---- Memory shared with the workers ---- */

struct place {
    struct picture *picture;
    int file, entry, turn, box_w, box_h;
    off_t offset;
    size_t size;
    unsigned used;
};
static struct place thumb[THUMBS], fit[FITS], zoom[2];
static unsigned now_used;

/* The thumbnails already share one file. Map it once, keeping each worker's
 * page-aligned offset and length. Larger pictures still have a file apiece. */
static bool place_open(struct place *p, int n, int w, int h)
{
    size_t size = (ROOM(w, h) + 4095) & ~(size_t)4095;
    size_t total = size * (size_t)n;
    int fd = memfd_create("photos", MFD_CLOEXEC);
    if (fd < 0)
        return false;
    void *at = ftruncate(fd, (off_t)total) ? MAP_FAILED :
               mmap(NULL, total, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (at == MAP_FAILED) {
        close(fd);
        return false;
    }
    for (int i = 0; i < n; i++) {
        size_t offset = size * (size_t)i;
        p[i] = (struct place){ .picture = (struct picture *)((char *)at + offset), .file = fd,
                               .entry = NOTHING, .box_w = w, .box_h = h, .offset = (off_t)offset, .size = size };
    }
    return true;
}

static void place_close(struct place *p, int n)
{
    if (!p->picture)
        return;
    munmap(p->picture, p->size * (size_t)n);
    close(p->file);
    p->picture = NULL;
}

static bool places_open(void)
{
    bool ok = place_open(thumb, THUMBS, CELL_W, CELL_H);
    /* None of this takes memory before a picture is written into it. */
    for (int i = 0; ok && i < FITS; i++)
        ok = place_open(&fit[i], 1, KIT_W, KIT_H);
    for (int i = 0; ok && i < 2; i++) {
        int w = KIT_W * (2 << i), h = KIT_H * (2 << i);
        ok = place_open(&zoom[i], 1, w, h);
    }
    return ok;
}

/* ---- Workers ---- */

struct worker {
    pid_t pid;
    struct place *place;
};
static struct worker worker[JOBS];
static struct pollfd pipes[JOBS];
static int tell_fd;

static void tell(void)
{
    (void)!write(tell_fd, "p", 1);
}

static void work(struct place *p)
{
    char path[1200];
    prctl(PR_SET_PDEATHSIG, SIGKILL);
    signal(SIGTERM, SIG_DFL);
    /* Even a decoder that never returns gives its slot back. The alarm
     * follows the HEIC helper across exec, and the pipe closes on exit. */
    signal(SIGALRM, SIG_DFL);
    alarm(60);
    if (snprintf(path, sizeof(path), "%s/%s", album->folder, entry[p->entry].name) >= (int)sizeof(path))
        _exit(1);
    int file = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    struct stat st;
    if (file < 0 || fstat(file, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0)
        _exit(1);
    /* Files come from anywhere. This process keeps the one it reads, some memory and no rights. */
    const char *app = getenv("BIRD_APP");
    snprintf(path, sizeof(path), "%s/bin/photos-heic", app ? app : ".");
    int heic = open(path, O_RDONLY | O_CLOEXEC);
#ifndef PHOTOS_NO_LIMIT                 /* the sanitizers of the tests need all addresses */
    struct rlimit most = { 512u << 20, 512u << 20 };
    setrlimit(RLIMIT_AS, &most);
#endif
    if (!geteuid()) {
        if (setgid(65534) || setuid(65534))
            _exit(1);
        prctl(PR_SET_DUMPABLE, 0);
    }
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    const uint8_t *data = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, file, 0);
    if (data == MAP_FAILED)
        _exit(1);
    bool small = p->box_w == CELL_W;
    if (!is_heic(data, (size_t)st.st_size)) {
        struct job job = { p->picture, p->box_w, p->box_h, p->turn, small, tell };
        decode(data, (size_t)st.st_size, &job);
        _exit(0);
    }
    char word[7][24];
    snprintf(word[0], 24, "%d", p->file);
    snprintf(word[1], 24, "%lld", (long long)p->offset);
    snprintf(word[2], 24, "%zu", p->size);
    snprintf(word[3], 24, "%d", p->box_w);
    snprintf(word[4], 24, "%d", p->box_h);
    snprintf(word[5], 24, "%d", p->turn);
    snprintf(word[6], 24, "%d", tell_fd);
    dup2(file, 0);
    fcntl(p->file, F_SETFD, 0);
    fcntl(tell_fd, F_SETFD, 0);
    char *const args[] = { "photos-heic", word[0], word[1], word[2], word[3], word[4], word[5],
                           small ? "1" : "0", word[6], NULL };
    fexecve(heic, args, environ);
    _exit(1);
}

static void stop(int i)
{
    struct place *p = worker[i].place;
    kill(worker[i].pid, SIGKILL);
    while (waitpid(worker[i].pid, NULL, 0) < 0 && errno == EINTR) {}
    close(pipes[i].fd);
    pipes[i].fd = -1;
    worker[i].pid = 0;
    /* A preview without its sharp one is worth keeping only until it is asked for again. */
    if (p->picture->state == WORKING || p->picture->state == PREVIEW)
        p->picture->state = EMPTY;
}

static bool start(int i, struct place *p)
{
    int ends[2];
    if (pipe2(ends, O_CLOEXEC))
        return false;
    p->picture->state = WORKING;
    pid_t pid = fork();
    if (!pid) {
        tell_fd = ends[1];
        work(p);
    }
    close(ends[1]);
    if (pid < 0) {
        close(ends[0]);
        p->picture->state = EMPTY;
        return false;
    }
    worker[i] = (struct worker){ pid, p };
    pipes[i] = (struct pollfd){ ends[0], POLLIN, 0 };
    return true;
}

/* ---- What is wanted, most urgent first ---- */

enum view { GRID, VIEW };
static enum view view;
static int level;                       /* how far zoomed in, 0 to 2 */
static int top;                         /* first row of the grid */
static struct place *wanted[THUMBS];
static int wanted_count;

static struct place *oldest(struct place *all, int number)
{
    struct place *best = &all[0];
    for (int i = 0; i < number; i++) {
        if (all[i].entry == NOTHING)
            return &all[i];
        if (all[i].used < best->used)
            best = &all[i];
    }
    return best;
}

static void stop_place(const struct place *p)
{
    for (int i = 0; i < JOBS; i++)
        if (worker[i].pid && worker[i].place == p)
            stop(i);
}

static void want(int at, bool small)
{
    if (at < 0 || at >= count || wanted_count == THUMBS)
        return;
    struct entry *e = &entry[at];
    int *index = small ? &e->thumb : &e->fit;
    struct place *all = small ? thumb : fit, *p = *index == NOTHING ? NULL : &all[*index];
    if (!p) {
        p = oldest(all, small ? THUMBS : FITS);
        stop_place(p);
        if (p->entry != NOTHING)
            *(small ? &entry[p->entry].thumb : &entry[p->entry].fit) = NOTHING;
        *index = (int)(p - all);
        p->entry = at;
        p->turn = small ? 0 : e->turn;
        p->picture->state = EMPTY;
    } else if (!small && p->turn != e->turn) {
        stop_place(p);
        p->turn = e->turn;
        p->picture->state = EMPTY;
    }
    p->used = ++now_used;
    if (p->picture->state == EMPTY || p->picture->state == WORKING || p->picture->state == PREVIEW)
        wanted[wanted_count++] = p;
}

static void want_zoom(void)
{
    struct place *p = &zoom[level - 1];
    if (p->entry != chosen || p->turn != entry[chosen].turn) {
        stop_place(p);
        p->entry = chosen;
        p->turn = entry[chosen].turn;
        p->picture->state = EMPTY;
    }
    if (p->picture->state >= EMPTY && p->picture->state < DONE)
        wanted[wanted_count++] = p;
}

static void draw_change(const struct place *p);

static void schedule(void)
{
    wanted_count = 0;
    if (view == VIEW) {
        want(chosen, false);
        if (level)
            want_zoom();
        want(chosen + 1, false);
        want(chosen - 1, false);
        want(chosen + 2, false);
    } else {
        int first = top * ACROSS, page = ACROSS * DOWN;
        for (int i = 0; i < page; i++)
            want(first + i, true);
        want(chosen, false);            /* so that A shows it at once */
        for (int i = 0; i < page; i++)
            want(first + page + i, true);
        for (int i = 1; i <= page; i++)
            want(first - i, true);
    }
    /* What nobody wants stops. If the most urgent ones find no worker, the least urgent makes room. */
    bool busy[THUMBS] = { false };
    int idle = 0;
    for (int i = 0; i < JOBS; i++) {
        int k = 0;
        while (worker[i].pid && k < wanted_count && wanted[k] != worker[i].place)
            k++;
        if (worker[i].pid && k == wanted_count)
            stop(i);
        else if (worker[i].pid)
            busy[k] = true;
        idle += !worker[i].pid;
    }
    for (int k = 0; k < wanted_count; k++) {
        if (busy[k])
            continue;
        if (!idle && k < JOBS) {
            int last = -1, which = -1;
            for (int i = 0; i < JOBS; i++)
                for (int at = k + 1; at < wanted_count; at++)
                    if (wanted[at] == worker[i].place && at > last) {
                        last = at;
                        which = i;
                    }
            if (last >= JOBS) {
                stop(which);
                idle++;
            }
        }
        if (!idle)
            break;
        for (int i = 0; i < JOBS; i++)
            if (!worker[i].pid) {
                if (start(i, wanted[k]))
                    idle--;
                else {
                    /* No worker will post a reply. Finish this cell here. */
                    wanted[k]->picture->state = TOO_BIG;
                    draw_change(wanted[k]);
                }
                break;
            }
    }
}

/* ---- Drawing ---- */

/* Part of a picture, stretched to w x h pixels and placed with its corner at x, y. Pixels
 * are repeated or skipped: what stays on the screen is always 1 to 1. */
#if KIT_NARROW
static inline __attribute__((always_inline)) void stretch_mark(const struct picture *from, int x, int y, int w, int h,
                         int left, int up, int right, int down, bool mark)
#else
static void stretch(const struct picture *from, int x, int y, int w, int h, int left, int up, int right, int down)
#endif
{
    left = left < x ? x : left;
    up = up < y ? y : up;
    right = right > x + w ? x + w : right;
    down = down > y + h ? y + h : down;
    if (left >= right || up >= down)
        return;
    uint32_t *canvas = kit_canvas();
    for (int row = up; row < down; row++) {
        const uint32_t *in = from->pixel + (int64_t)(row - y) * from->h / h * from->w;
        uint32_t *out = canvas + row * KIT_W + left;
        if (from->w == w)
            memcpy(out, in + (left - x), (size_t)(right - left) * 4);
        else {
            uint64_t step = (((uint64_t)from->w << 32) + (uint64_t)w - 1) / (uint64_t)w, at = (uint64_t)(left - x) * step;
            for (int i = left; i < right; i++, at += step)
                *out++ = in[at >> 32];
        }
    }
#if KIT_NARROW
    if (mark)
#endif
        kit_changed(left, up, right - left, down - up);
}
#if KIT_NARROW
static void stretch(const struct picture *from, int x, int y, int w, int h,
                    int left, int up, int right, int down)
{
    stretch_mark(from, x, y, w, h, left, up, right, down, true);
}
#endif

static const char *reason(int state)
{
    return state == TOO_BIG ? "TOO BIG TO OPEN" : state == UNKNOWN ? "CAN'T SHOW THIS KIND OF FILE" : "DAMAGED FILE";
}

static void draw_cell(int at)
{
    int row = at / ACROSS - top;
    if (at < 0 || at >= count || row < 0 || row >= DOWN)
        return;
    int x = 50 + at % ACROSS * (CELL_W + 12), y = GRID_Y + row * (CELL_H + 8);
    if (at == chosen)
        kit_fill(x - 4, y - 4, CELL_W + 8, CELL_H + 8, KIT_ACTIVE);
    else
        kit_fill(x - 4, y - 4, CELL_W + 8, CELL_H + 8, KIT_BACK);
    kit_fill(x, y, CELL_W, CELL_H, KIT_PANEL);
    int place = entry[at].thumb;
    const struct picture *p = place == NOTHING ? NULL : thumb[place].picture;
    if (p && p->state >= PREVIEW && p->w > 0 && p->h > 0) {
        /* Pixel art keeps its pixels, a preview from a camera fills the place it has. */
        int w = p->w, h = p->h;
        if (w * 2 <= CELL_W && h * 2 <= CELL_H) {
            int by = CELL_W / w < CELL_H / h ? CELL_W / w : CELL_H / h;
            w *= by;
            h *= by;
        }
        stretch(p, x + (CELL_W - w) / 2, y + (CELL_H - h) / 2, w, h, x, y, x + CELL_W, y + CELL_H);
    } else if (p && p->state < 0)
        kit_text(x + CELL_W / 2 - 8, y + CELL_H / 2 - 14, 3, KIT_QUIET, "?");
}

static void grid_title_text(void)
{
    char text[64];
    snprintf(text, sizeof(text), kit_word("%d OF %d"), chosen + 1, count);
    int w = kit_text_width(text, 3);
    kit_text(KIT_W - 66 - w, 26, 3, KIT_TEXT, text);
    kit_text_cut(66, 26, KIT_W - 150 - w, 3, KIT_TEXT, album->title);
}

static void grid_title(void)
{
    kit_fill(50, 18, KIT_W - 100, 46, KIT_BACK);
    grid_title_text();
}

static void draw_grid(void)
{
    kit_page("");
    /* This standalone page already cleared the heading to KIT_BACK. */
    grid_title_text();
    for (int i = 0; i < ACROSS * DOWN; i++)
        draw_cell(top * ACROSS + i);
    kit_help(album_count > 1 ? "A VIEW   L1 R1 PAGE   START SLIDESHOW   B FOLDERS" :
                               "A VIEW   L1 R1 PAGE   START SLIDESHOW   B BACK");
}

static int middle_x, middle_y;          /* of the zoomed picture, in its own 1/65536 */
static bool info = true;                /* the line below */

/* Where the picture stands at this zoom. False: nothing of it is known yet. */
static bool frame(int *x, int *y, int *w, int *h)
{
    const struct entry *e = &entry[chosen];
    const struct picture *p = e->fit == NOTHING ? NULL : fit[e->fit].picture;
    if (!p || p->state < PREVIEW || fit[e->fit].turn != e->turn) {
        p = e->thumb == NOTHING ? NULL : thumb[e->thumb].picture;
        if (!p || p->state < PREVIEW || e->turn)
            return false;
    }
    int full_w = p->full_w, full_h = p->full_h;
    if (full_w <= 0 || full_h <= 0)
        return false;
    if (full_w * 2 <= KIT_W && full_h * 2 <= KIT_H) {   /* a small screenshot, in whole steps */
        int by = KIT_W / full_w < KIT_H / full_h ? KIT_W / full_w : KIT_H / full_h;
        *w = full_w * by;
        *h = full_h * by;
    } else if (full_w <= KIT_W && full_h <= KIT_H) {
        *w = full_w;
        *h = full_h;
    } else if ((int64_t)full_w * KIT_H >= (int64_t)full_h * KIT_W) {
        *w = KIT_W;
        *h = (int)((int64_t)full_h * KIT_W / full_w);
    } else {
        *h = KIT_H;
        *w = (int)((int64_t)full_w * KIT_H / full_h);
    }
    *w = (*w ? *w : 1) << level;
    *h = (*h ? *h : 1) << level;
    *x = (KIT_W - *w) / 2;
    *y = (KIT_H - *h) / 2;
    /* Zoomed in, the middle can be moved until an edge arrives. */
    if (*w > KIT_W) {
        *x = KIT_W / 2 - (int)((int64_t)middle_x * *w >> 16);
        *x = *x > 0 ? 0 : *x < KIT_W - *w ? KIT_W - *w : *x;
    }
    if (*h > KIT_H) {
        *y = KIT_H / 2 - (int)((int64_t)middle_y * *h >> 16);
        *y = *y > 0 ? 0 : *y < KIT_H - *h ? KIT_H - *h : *y;
    }
    return true;
}

static const char *viewer_help(void)
{
    return level ? "A ZOOM  DPAD PAN  Y ROTATE  X HIDE INFO  B FIT PHOTO" :
                   "A ZOOM  DPADH NEXT  Y ROTATE  X HIDE INFO  B BACK";
}

static void draw_info(void)
{
    if (!info)
        return;
    char text[400];
    int state = entry[chosen].fit == NOTHING ? EMPTY : fit[entry[chosen].fit].picture->state;
    int panel_h = 50;
#if KIT_NARROW
    /* The wide glyphs extend below the Latin baseline. Leave their ink
     * inside the panel and the filename above the single-line help. */
    panel_h = kit_hint_width(viewer_help()) > KIT_W ? 76 : 54;
#endif
    kit_fill(0, KIT_H - panel_h, KIT_W, panel_h, KIT_PANEL);
    snprintf(text, sizeof(text), kit_word("%d OF %d%s"), chosen + 1, count, state == DONE || state < 0 ? "" : "  OPENING");
    int w = kit_text_width(text, 2);
    kit_text(KIT_W - 10 - w, KIT_H - panel_h + 6, 2, KIT_TEXT, text);
    kit_text_cut(10, KIT_H - panel_h + 6, KIT_W - 40 - w, 2, KIT_TEXT, entry[chosen].name);
#if KIT_NARROW
    if (panel_h == 76 && kit_hint_two_lines(0, KIT_W, KIT_H - 49, KIT_QUIET, KIT_PANEL, viewer_help()))
        return;
#endif
#if KIT_NARROW
    kit_hint_center(0, KIT_W, KIT_H - 24, KIT_QUIET, KIT_PANEL, viewer_help());
#else
    kit_hint_center(0, KIT_W, KIT_H - 20, KIT_QUIET, KIT_PANEL, viewer_help());
#endif
}

static void draw_picture(void)
{
    const struct entry *e = &entry[chosen];
    const struct picture *best = NULL;
    int x, y, w, h;
    if (level && zoom[level - 1].entry == chosen && zoom[level - 1].turn == e->turn &&
        zoom[level - 1].picture->state >= PREVIEW)
        best = zoom[level - 1].picture;
    else if (e->fit != NOTHING && fit[e->fit].turn == e->turn && fit[e->fit].picture->state >= PREVIEW)
        best = fit[e->fit].picture;
    else if (e->thumb != NOTHING && !e->turn && thumb[e->thumb].picture->state >= PREVIEW)
        best = thumb[e->thumb].picture;
#if KIT_NARROW
    if (best && frame(&x, &y, &w, &h)) {
        /* frame() centers smaller axes and clamps larger ones to the
         * panel edges. A covering frame overwrites every pixel itself. */
        bool covering = w >= KIT_W && h >= KIT_H;
        if (!covering)
            kit_fill(0, 0, KIT_W, KIT_H, 0);
        /* On a letterboxed picture, the clear already marked the entire
         * panel, so do not mark the image's subrectangle again. */
        stretch_mark(best, x, y, w, h, 0, 0, KIT_W, KIT_H, covering);
        draw_info();
        return;
    }
    kit_fill(0, 0, KIT_W, KIT_H, 0);
    if (e->fit != NOTHING && fit[e->fit].picture->state < 0)
        kit_text_center(200, 3, KIT_QUIET, reason(fit[e->fit].picture->state));
#else
    kit_fill(0, 0, KIT_W, KIT_H, 0);
    if (best && frame(&x, &y, &w, &h))
        stretch(best, x, y, w, h, 0, 0, KIT_W, KIT_H);
    else if (e->fit != NOTHING && fit[e->fit].picture->state < 0)
        kit_text_center(200, 3, KIT_QUIET, reason(fit[e->fit].picture->state));
#endif
    draw_info();
}

/* What is on the screen, without the line below, kept for birdOS to show at
 * start (docs/START_PICTURE.md): 720 x 480 pixels of R, G and B. */
static bool keep_start_picture(void)
{
    const char *path = getenv("BIRD_START_PICTURE");
    char temp[512];
    const uint32_t *pixel = kit_canvas();
    if (!path)
        path = "/storage/bird-data/Bird/state/start-picture-new.rgb";
    snprintf(temp, sizeof(temp), "%s.new", path);
    FILE *f = fopen(temp, "w");
    if (!f)
        return false;
    for (int i = 0; i < KIT_W * KIT_H; i++) {
        unsigned char rgb[3] = {pixel[i] >> 16, pixel[i] >> 8, pixel[i]};
        fwrite(rgb, 1, 3, f);
    }
    bool ok = !ferror(f) && !fflush(f) && !fsync(fileno(f));
    ok = !fclose(f) && ok && !rename(temp, path);
    if (!ok)
        unlink(temp);
    return ok;
}

/* True when the screen shows the whole work, not the small picture inside a file. */
static bool sharp(void)
{
    const struct entry *e = &entry[chosen];
    if (level)
        return zoom[level - 1].entry == chosen && zoom[level - 1].turn == e->turn &&
               zoom[level - 1].picture->state == DONE;
    return e->fit != NOTHING && fit[e->fit].turn == e->turn && fit[e->fit].picture->state == DONE;
}

static void offer_start_picture(void)
{
    if (!sharp() || !kit_confirm("MENU BACKGROUND", "SHOW THIS WHEN THE HANDHELD STARTS?", "YES", "NO"))
        return;
    bool was = info;
    info = false;
    draw_picture();
    bool ok = keep_start_picture();
    info = was;
    kit_message("MENU BACKGROUND", ok ? "NOW CHOOSE IT AT SETTINGS > APPEARANCE > MENU BACKGROUND" : "COULDN'T SAVE IT");
    draw_picture();
}

static void draw_change(const struct place *p)
{
    if (view == GRID && p->box_w == CELL_W)
        draw_cell(p->entry);
    else if (view == VIEW && p->entry == chosen && p->box_w != CELL_W)
        draw_picture();
}

/* Something was written into shared memory, or a worker ended. */
static void ready(void *unused)
{
    bool more = false;
    (void)unused;
    for (int i = 0; i < JOBS; i++) {
        char text[8];
        if (pipes[i].fd < 0 || !pipes[i].revents)
            continue;
        struct place *p = worker[i].place;
        pipes[i].revents = 0;
        ssize_t n = read(pipes[i].fd, text, sizeof(text));
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            while (waitpid(worker[i].pid, NULL, 0) < 0 && errno == EINTR) {}
            close(pipes[i].fd);
            pipes[i].fd = -1;
            worker[i].pid = 0;
            more = true;
            if (p->picture->state == EMPTY || p->picture->state == WORKING || p->picture->state == PREVIEW)
                p->picture->state = DAMAGED;    /* it died over this file */
            else
                continue;                       /* it was drawn when it said so */
        }
        draw_change(p);
    }
    if (more)
        schedule();
}

/* ---- Looking at one ---- */

static void go(int to)
{
    if (to < 0 || to >= count || to == chosen)
        return;
    chosen = to;
    level = 0;
    schedule();
    draw_picture();
}

static void move_picture(int dx, int dy)
{
    int x, y, w, h;
    if (!frame(&x, &y, &w, &h))
        return;
    /* From where it stands now, so an edge doesn't have to be walked back from. */
    middle_x = (int)((int64_t)(KIT_W / 2 - x + dx) * 65536 / w);
    middle_y = (int)((int64_t)(KIT_H / 2 - y + dy) * 65536 / h);
    draw_picture();
}

static void look(bool show)
{
    int64_t next = show ? kit_now() + 5000 : 0;
    static bool asked;
    view = VIEW;
    level = 0;
    if (show)
        info = false;
    schedule();
    draw_picture();
    while (!quit) {
        int64_t left = next - kit_now();
        /* The line below goes by itself after a while, X brings it back. */
        /* A show of one picture can only change on a button or a worker reply. */
        int delay = count == 1 ? -1 : left > 0 ? (int)left : 0;
        struct kit_event e = kit_wait_press(show ? delay : info && !asked ? 3000 : -1);
        if (!show && e.type == KIT_TIME && info && !asked) {
            info = false;
            draw_picture();
        }
        if (e.type == KIT_QUIT) {
            quit = true;
            break;
        }
        if (show) {
            if (e.type == KIT_TIME && kit_now() >= next) {
                int at = (chosen + 1) % count, place = entry[at].fit;
                if (place != NOTHING && fit[place].picture->state < DONE && fit[place].picture->state >= 0) {
                    next = kit_now() + 200;     /* not ready: the old one stays a little longer */
                    continue;
                }
                kit_light();
                go(at);
                next = kit_now() + 5000;
            } else if (e.type == KIT_PRESS) {
                show = false;                   /* any button ends it and stays here */
                info = true;
                draw_picture();
            }
            continue;
        }
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        bool press = e.type == KIT_PRESS;
        switch (e.code) {
        case KIT_LEFT: case KIT_STICK_LEFT:
            if (level) move_picture(-120, 0); else go(chosen - 1);
            break;
        case KIT_RIGHT: case KIT_STICK_RIGHT:
            if (level) move_picture(120, 0); else go(chosen + 1);
            break;
        case KIT_UP: case KIT_STICK_UP: if (level) move_picture(0, -120); break;
        case KIT_DOWN: case KIT_STICK_DOWN: if (level) move_picture(0, 120); break;
        case KIT_L1: go(chosen - 1); break;
        case KIT_R1: go(chosen + 1); break;
        case KIT_A:
            if (press) {
                if (!level)
                    middle_x = middle_y = 32768;
                level = (level + 1) % 3;
                schedule();
                draw_picture();
            }
            break;
        case KIT_Y:
            if (press) {
                entry[chosen].turn = (entry[chosen].turn + 1) & 3;
                level = 0;
                schedule();
                draw_picture();
            }
            break;
        case KIT_X:
            if (press) {
                info = asked = !info;
                draw_picture();
            }
            break;
        case KIT_START:
            if (press) {
                show = true;
                info = false;
                level = 0;
                next = kit_now() + 5000;
                draw_picture();
            }
            break;
        case KIT_SELECT:
            if (press)
                offer_start_picture();
            break;
        case KIT_B: case KIT_MENU:
            if (!press)
                break;
            if (level && e.code == KIT_B) {
                level = 0;
                schedule();
                draw_picture();
                break;
            }
            level = 0;
            /* The large ones go back to the system at once. */
            for (int i = 0; i < 2; i++) {
                stop_place(&zoom[i]);
                zoom[i].entry = NOTHING;
                madvise(zoom[i].picture, zoom[i].size, MADV_REMOVE);
            }
            return;
        }
    }
}

/* ---- One folder ---- */

static bool open_album(struct album *a)
{
    DIR *dir = opendir(a->folder);
    struct dirent *e;
    album = a;
    count = chosen = top = 0;
    if (!dir) {
        kit_message("PHOTOS", reason(DAMAGED));
        return false;
    }
    entry = NULL;
    int room = 0, error = 0;
    while ((e = next_file(dir, &error))) {
        if (!picture_name(e->d_name) || e->d_type == DT_DIR)
            continue;
        if (count == room) {
            room = room ? room * 2 : 256;
            struct entry *more = realloc(entry, sizeof(*entry) * (size_t)room);
            if (!more) {
                error = TOO_BIG;
                break;
            }
            entry = more;
        }
        char *name = strdup(e->d_name);
        if (!name) {
            error = TOO_BIG;
            break;
        }
        entry[count++] = (struct entry){ name, NOTHING, NOTHING, 0 };
    }
    closedir(dir);
    if (error || !count || !places_open()) {
        kit_message("PHOTOS", reason(error ? error : count ? TOO_BIG : DAMAGED));
        return false;
    }
    qsort(entry, (size_t)count, sizeof(*entry), by_name);
    kit_watch(pipes, JOBS, ready, NULL);
    return true;
}

static void close_album(void)
{
    for (int i = 0; i < JOBS; i++)
        if (worker[i].pid)
            stop(i);
    kit_watch(NULL, 0, NULL, NULL);
    place_close(thumb, THUMBS);
    for (int i = 0; i < FITS; i++)
        place_close(&fit[i], 1);
    for (int i = 0; i < 2; i++)
        place_close(&zoom[i], 1);
    for (int i = 0; i < count; i++)
        free(entry[i].name);
    free(entry);
    entry = NULL;
    count = 0;
}

static void grid_to(int to)
{
    int old = chosen, was = top;
    chosen = to < 0 ? 0 : to >= count ? count - 1 : to;
    int row = chosen / ACROSS;
    top = row < top ? row : row >= top + DOWN ? row - DOWN + 1 : top;
    if (old == chosen)
        return;
    schedule();
    if (top != was)
        draw_grid();
    else {
        draw_cell(old);
        draw_cell(chosen);
        grid_title();
    }
}

static void look_and_return(bool show)
{
    look(show);
    view = GRID;
    top = chosen / ACROSS - 1 < 0 ? 0 : chosen / ACROSS - 1;
    schedule();
    draw_grid();
}

static void grid(void)
{
    view = GRID;
    schedule();
    draw_grid();
    while (!quit) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            quit = true;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        switch (e.code) {
        case KIT_LEFT: case KIT_STICK_LEFT: grid_to(chosen - 1); break;
        case KIT_RIGHT: case KIT_STICK_RIGHT: grid_to(chosen + 1); break;
        case KIT_UP: case KIT_STICK_UP: if (chosen >= ACROSS) grid_to(chosen - ACROSS); break;
        case KIT_DOWN: case KIT_STICK_DOWN: if (chosen / ACROSS < (count - 1) / ACROSS) grid_to(chosen + ACROSS); break;
        case KIT_L1: grid_to(chosen - ACROSS * DOWN); break;
        case KIT_R1: grid_to(chosen + ACROSS * DOWN); break;
        case KIT_A: if (e.type == KIT_PRESS) look_and_return(false); break;
        case KIT_START: if (e.type == KIT_PRESS) look_and_return(true); break;
        case KIT_B: if (e.type == KIT_PRESS) return; break;
        case KIT_MENU: quit = true; break;
        }
    }
}

/* ---- Folders ---- */

static const char *album_label(void *unused, int row)
{
    (void)unused;
    return albums[row].title;
}

static const char *album_value(void *unused, int row)
{
    static char text[16];
    (void)unused;
    snprintf(text, sizeof(text), "%d", albums[row].count);
    return text;
}

static void folders(void)
{
    struct kit_list list = { .count = album_count, .label = album_label, .value = album_value };
    while (!quit) {
        kit_page("PHOTOS");
        kit_list_draw(&list);
        kit_help("A OPEN   B BACK");
        for (;;) {
            struct kit_event e = kit_wait_press(-1);
            if (kit_list_event(&list, e))
                continue;
            if (e.type == KIT_QUIT || (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_MENU)))
                return;
            if (e.type == KIT_PRESS && e.code == KIT_A)
                break;
        }
        if (open_album(&albums[list.selected]))
            grid();
        close_album();
    }
}

static void nothing(void)
{
    kit_page("PHOTOS");
    kit_text_wrap(66, 120, KIT_W - 130, 3, KIT_TEXT, "No pictures yet.");
    kit_text_wrap(66, 170, KIT_W - 130, 2, KIT_QUIET,
                  "Add pictures to MEDIA/Photos on the card. Folders appear as albums. Supported formats: JPEG, PNG, WebP, GIF, BMP and HEIC.");
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_MENU)))
            return;
    }
}

int main(int argc, char **argv)
{
    char path[1024];
    const char *media = getenv("BIRD_MEDIA"), *roms = getenv("BIRD_ROMS");
    for (int i = 0; i < JOBS; i++)
        pipes[i].fd = -1;
    if (!kit_open(0)) {
        fputs("photos: no panel, no buttons or no memory\n", stderr);
        return 1;
    }
    char *slash = argc > 1 ? strrchr(argv[1], '/') : NULL;
    if (slash) {                        /* one picture, and its neighbours */
        static struct album one;
        *slash = 0;
        char *name = strrchr(argv[1], '/');
        one = (struct album){ *argv[1] ? argv[1] : "/", name ? name + 1 : argv[1], 0 };
        if (open_album(&one)) {
            while (chosen < count && strcmp(entry[chosen].name, slash + 1))
                chosen++;
            if (chosen < count)
                look(false);
            else
                kit_message("PHOTOS", reason(DAMAGED));
        }
        close_album();
    } else {
        snprintf(path, sizeof(path), "%s/Photos", media ? media : ".");
        int error = find_albums(path, "Photos", 3);
        if (album_count)
            qsort(albums, (size_t)album_count, sizeof(*albums), by_title);
        if (roms) {
            snprintf(path, sizeof(path), "%s/screenshots", roms);
            int problem = find_albums(path, "Screenshots", 1);
            if (problem)
                error = problem;
        }
        if (error)
            kit_message("PHOTOS", reason(error));
        if (!album_count) {
            if (!error)
                nothing();
        } else if (album_count > 1)
            folders();
        else {
            if (open_album(&albums[0]))
                grid();
            close_album();
        }
    }
    kit_close();
    return 0;
}
