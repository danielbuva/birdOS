/* SPDX-License-Identifier: GPL-2.0-or-later */
/* PDF, EPUB and pictures: bird-page (page.c) draws them, this shows them.
 * A part of guide.c. */

#ifndef GUIDE_PAGE_TIMEOUT_MS
#define GUIDE_PAGE_TIMEOUT_MS 60000
#endif

struct pages {
    pid_t pid;
    int to, from;
    int64_t until;
    char reply[160];
    size_t start, end;
    int count, page, y, x, zoom;
    int width, height;          /* of the drawn page */
    uint32_t *pixels;
};

/* One deadline for the whole answer, even if the drawer stops halfway
 * through a line, a list of chapters or a row of pixels. */
static ssize_t pages_read(struct pages *p, void *data, size_t length)
{
    struct pollfd fd = {.fd = p->from, .events = POLLIN};
    for (;;) {
        int64_t left = p->until - kit_now();
        if (left <= 0)
            return -1;
        ssize_t got = read(p->from, data, length);
        if (got >= 0 || (errno != EINTR && errno != EAGAIN))
            return got;
        if (errno == EAGAIN) {
            int ready = poll(&fd, 1, (int)left);
            if (!ready || (ready < 0 && errno != EINTR))
                return -1;
        }
    }
}

/* A null request means another line of the same answer. Keep any pixels
 * that came in the same read as the page size. */
static bool pages_ask(struct pages *p, const char *request)
{
    if (request) {
        size_t length = strlen(request);
        ssize_t sent;
        do
            sent = write(p->to, request, length);
        while (sent < 0 && errno == EINTR);
        if (sent != (ssize_t)length)
            return false;
        p->until = kit_now() + GUIDE_PAGE_TIMEOUT_MS;
        p->start = p->end = 0;
    }
    p->end -= p->start;
    memmove(p->reply, p->reply + p->start, p->end);
    for (;;) {
        char *newline = memchr(p->reply, '\n', p->end);
        if (newline) {
            if (memchr(p->reply, 0, (size_t)(newline - p->reply)))
                return false;
            *newline = 0;
            p->start = (size_t)(newline - p->reply) + 1;
            return true;
        }
        if (p->end == sizeof(p->reply))
            return false;
        ssize_t got = pages_read(p, p->reply + p->end, sizeof(p->reply) - p->end);
        if (got <= 0)
            return false;
        p->end += (size_t)got;
    }
}

static void pages_close(struct pages *p)
{
    if (p->pid > 0) {
        close(p->to);
        close(p->from);
        kill(p->pid, SIGKILL);
        while (waitpid(p->pid, NULL, 0) < 0 && errno == EINTR)
            ;
    }
    free(p->pixels);
    memset(p, 0, sizeof(*p));
}

static bool pages_open(struct pages *p, const char *path)
{
    static char name[2 * PATH];
    snprintf(name, sizeof(name), "%s/bird-page", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    const char *const argv[] = {env("BIRD_PAGE", name), path, NULL};
    memset(p, 0, sizeof(*p));
    signal(SIGPIPE, SIG_IGN);
    p->pid = online_spawn(argv, &p->to, &p->from);
    if (p->pid < 0 || fcntl(p->to, F_SETFL, O_NONBLOCK) || fcntl(p->from, F_SETFL, O_NONBLOCK))
        return false;
    int at;
    return pages_ask(p, "count\n") && sscanf(p->reply, "count %d%n", &p->count, &at) == 1 &&
           !p->reply[at] && p->count > 0;
}

static const int zoom_width[] = {KIT_W, KIT_W * 3 / 2, KIT_W * 2};

/* bird-page reports hits at a fixed reference width (page.c). Limit
 * the reply before multiplying, allowing a full 8192 rows at fit width. */
static inline int search_row(int down, int zoom)
{
    return down > 8192 * 720 / KIT_W ? 8192 : down * zoom_width[zoom] / 720 - 40;
}

static bool pages_show(struct pages *p)
{
    /* The screen has its own copy. Let go before the drawer makes the next one. */
    free(p->pixels);
    p->pixels = NULL;
    char request[64];
    int width, height, at;
    snprintf(request, sizeof(request), "show %d %d\n", p->page, zoom_width[p->zoom]);
    if (!pages_ask(p, request) || sscanf(p->reply, "page %d %d%n", &width, &height, &at) != 2 ||
        p->reply[at] || width < 1 || width > 2048 || height < 1 || height > 8192)
        return false;
    p->width = width;
    p->height = height;
    size_t bytes = (size_t)p->width * (size_t)p->height * 4, used = p->end - p->start;
    if (used > bytes || !(p->pixels = malloc(bytes)))
        return false;
    memcpy(p->pixels, p->reply + p->start, used);
    while (used < bytes) {
        ssize_t got = pages_read(p, (char *)p->pixels + used, bytes - used);
        if (got <= 0)
            return false;
        used += (size_t)got;
    }
    return true;
}

#define VIEW (KIT_H - 24)

static void pages_clamp(struct pages *p)
{
    if (p->y > p->height - VIEW)
        p->y = p->height - VIEW;
    if (p->y < 0)
        p->y = 0;
    if (p->x > p->width - KIT_W)
        p->x = p->width - KIT_W;
    if (p->x < 0)
        p->x = 0;
}

static void pages_footer(const struct pages *p, const char *path, const char *note)
{
    char right[96];
    snprintf(right, sizeof(right), "%s  %d/%d", note, p->page + 1, p->count);
    kit_fill(0, KIT_H - 24, KIT_W, 24, KIT_BAR);
    int hint_room = kit_hint_width(right) + 16;
    if (hint_room < KIT_W / 2) hint_room = KIT_W / 2;
    if (hint_room > KIT_W - 16) hint_room = KIT_W - 16;
    kit_hint_center(KIT_W - hint_room, hint_room, KIT_H - 19, KIT_BAR_TEXT, KIT_BAR, right);
    kit_text_cut(8, KIT_H - 19, KIT_W - hint_room - 16, 2, KIT_BAR_TEXT, name_of(path));
}

#ifdef KIT_FIRST_PICTURE_PIXELS
/* Separate from shared kit paint/materialization: actual direct page copies. */
static uint64_t guide_first_picture_direct_pixels;
#endif
static void pages_draw(struct pages *p, const char *path, const char *note)
{
    int left = p->width < KIT_W ? (KIT_W - p->width) / 2 : 0;
    int top = p->height < VIEW ? (VIEW - p->height) / 2 : 0;
    int width = p->width < KIT_W ? p->width : KIT_W;
    int height = p->height - p->y < VIEW ? p->height - p->y : VIEW;
    /* A full-width image replaces its rows outright. For a narrower image
     * a single contiguous clear is faster than two strided side strips. */
    uint32_t *pixels;
    if (width == KIT_W) {
        int bottom = top + height;
        if (top)
            kit_fill(0, 0, KIT_W, top, PAPER);
        if (bottom < VIEW)
            kit_fill(0, bottom, KIT_W, VIEW - bottom, PAPER);
        pixels = kit_replace_rows(top, height);
    } else {
        kit_fill(0, 0, KIT_W, VIEW, PAPER);
        pixels = kit_rows(top, height);
    }
    if (pixels) {
        for (int row = 0; row < height; row++)
            memcpy(pixels + row * KIT_W + left, p->pixels + (size_t)(p->y + row) * (size_t)p->width + p->x,
                   (size_t)width * 4);
#ifdef KIT_FIRST_PICTURE_PIXELS
        guide_first_picture_direct_pixels += (uint64_t)width * height;
#endif
        kit_changed(left, top, width, height);
    }
    pages_footer(p, path, note);
}

struct outline { int count, page[200]; char name[200][80]; };

static const char *outline_name(void *data, int row) { return ((struct outline *)data)->name[row]; }

/* The document's own list of chapters, or else its pages. */
static bool pages_contents(struct pages *p)
{
    static struct outline o;
    o.count = 0;
    for (const char *request = "outline\n"; ; request = NULL) {
        if (!pages_ask(p, request))
            return false;
        if (!strcmp(p->reply, "end"))
            break;
        int page, at = 0;
        if (sscanf(p->reply, "entry %d %n", &page, &at) != 1 || !at)
            return false;
        if (o.count < 200) {
            o.page[o.count] = page;
            snprintf(o.name[o.count++], sizeof(o.name[0]), "%.79s", p->reply + at);
        }
    }
    if (!o.count)
        for (int i = 0; i < 10 && i < p->count; i++) {
            o.page[i] = (int)((long long)i * p->count / (p->count < 10 ? p->count : 10));
            snprintf(o.name[i], sizeof(o.name[0]), "Page %d", o.page[i] + 1);
            o.count++;
        }
    int row = pick("Contents", o.count, 0, outline_name, &o);
    if (row >= 0 && o.page[row] >= 0 && o.page[row] < p->count) {
        p->page = o.page[row];
        p->y = 0;
    }
    return true;
}

/* The place is page * 100000 + how far down it, in widths of zoom 0. */
static int read_pages(const char *path)
{
    static char find[64];
    struct pages p;
    if (!pages_open(&p, path)) {
        pages_close(&p);
        kit_message("Guide", "This file can't be shown.");
        return GUIDE_TO_MENU;
    }
    struct place was = place_of(path);
    p.zoom = was.size >= 0 && was.size < 3 ? was.size : 0;
    p.page = (int)(was.at / 100000);
    if (p.page >= p.count)
        p.page = 0;
    p.y = (int)(was.at % 100000) * zoom_width[p.zoom] / KIT_W;
    int drawn = -1, zoomed = -1, result = GUIDE_TO_MENU;
    bool unsaved = false, failed = false, redraw = true;
    const char *note = reader_help;
#define AT() ((long long)p.page * 100000 + p.y * KIT_W / zoom_width[p.zoom])
    for (;;) {
        if (drawn != p.page || zoomed != p.zoom) {
            if (!pages_show(&p)) {
                failed = true;
                break;
            }
            drawn = p.page;
            zoomed = p.zoom;
        }
        pages_clamp(&p);
        if (redraw)
            pages_draw(&p, path, note);
        enum action a = next_action(unsaved);
        int page = p.page, y = p.y, turn = 0;
        redraw = note != reader_help || (a != NOTHING && a != SAVE);
        note = reader_help;
        if (a == LEAVE_MENU || a == LEAVE_GAME || a == OTHER) {
            result = a == OTHER ? -1 : a == LEAVE_GAME ? GUIDE_TO_GAME : GUIDE_TO_MENU;
            break;
        }
        switch (a) {
        case SAVE:
            keep_place(path, AT(), p.zoom);
            unsaved = false;
            continue;
        case UP:
            if (p.y > 0)
                p.y -= 80;
            else if (p.page > 0) {
                p.page--;
                p.y = 1 << 20;  /* its foot, once drawn */
            }
            break;
        case DOWN:
            if (p.y < p.height - VIEW)
                p.y += 80;
            else
                turn = 1;
            break;
        case LEFT:
        case RIGHT:
            if (p.width > KIT_W)
                p.x += a == RIGHT ? 240 : -240;
            else
                turn = a == RIGHT ? 1 : -1;
            break;
        case BACKWARD: turn = -1; break;
        case FORWARD: turn = 1; break;
        case SMALLER:
        case BIGGER: {
            int zoom = p.zoom + (a == BIGGER ? 1 : -1);
            if (zoom < 0 || zoom > 2)
                break;
            p.y = p.y * zoom_width[zoom] / zoom_width[p.zoom];
            p.zoom = zoom;
            p.x = 0;                /* reading starts at the left */
            unsaved = true;
            break;
        }
        case CONTENTS: failed = !pages_contents(&p); break;
        case SEARCH:
        case NEXT: {
            char request[96];
            int hit, down, at;
            if ((a == SEARCH || !*find) && !kit_ask("Search", "Search this guide", find, sizeof(find), 0))
                break;
            if (!*find)
                break;
            /* from the next page on: a page is what is found */
            snprintf(request, sizeof(request), "find %d %s\n", (p.page + 1) % p.count, find);
            if (!pages_ask(&p, request))
                failed = true;
            else if (!strcmp(p.reply, "none"))
                note = "NOT FOUND";
            else if (sscanf(p.reply, "at %d %d%n", &hit, &down, &at) == 2 && !p.reply[at] &&
                     hit >= 0 && hit < p.count && down >= 0) {
                p.page = hit;
#if KIT_NARROW
                p.y = search_row(down, p.zoom);
#else
                /* The 720 build's program stays byte for byte. */
                p.y = down > 8192 ? 8192 : down * zoom_width[p.zoom] / KIT_W - 40;
#endif
                note = "SELECT NEXT";
            } else
                failed = true;
            break;
        }
        default: break;
        }
        if (failed)
            break;
        if (turn && p.page + turn >= 0 && p.page + turn < p.count) {
            p.page += turn;
            p.y = 0;
        }
        unsaved |= p.page != page || p.y != y;
    }
    if (p.height)
        pages_clamp(&p);
    keep_place(path, AT(), p.zoom);
#undef AT
    pages_close(&p);
    if (failed)
        kit_message("Guide", "This page can't be shown.");
    return result;
}
