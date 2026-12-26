/* SPDX-License-Identifier: GPL-2.0-or-later */
/* PDF, EPUB and pictures: bird-page (page.c) draws them, this shows them.
 * A part of guide.c. */

struct pages {
    pid_t pid;
    FILE *to, *from;
    int count, page, y, x, zoom;
    int width, height;          /* of the drawn page */
    uint32_t *pixels;
};

static bool pages_ask(struct pages *p, char *reply, size_t size)
{
    if (fflush(p->to) || !fgets(reply, (int)size, p->from))
        return false;
    reply[strcspn(reply, "\n")] = 0;
    return true;
}

static void pages_close(struct pages *p)
{
    if (p->to)
        fclose(p->to);
    if (p->from)
        fclose(p->from);
    if (p->pid > 0) {
        kill(p->pid, SIGKILL);
        waitpid(p->pid, NULL, 0);
    }
    free(p->pixels);
    memset(p, 0, sizeof(*p));
}

static bool pages_open(struct pages *p, const char *path)
{
    static char name[2 * PATH];
    snprintf(name, sizeof(name), "%s/bird-page", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    const char *const argv[] = {env("BIRD_PAGE", name), path, NULL};
    int in, out;
    char reply[64];
    memset(p, 0, sizeof(*p));
    signal(SIGPIPE, SIG_IGN);
    p->pid = online_spawn(argv, &in, &out);
    if (p->pid < 0)
        return false;
    fcntl(out, F_SETFL, 0);     /* a page is waited for */
    p->to = fdopen(in, "w");
    p->from = fdopen(out, "r");
    if (!p->to || !p->from)
        return false;
    fputs("count\n", p->to);
    return pages_ask(p, reply, sizeof(reply)) && sscanf(reply, "count %d", &p->count) == 1 && p->count > 0;
}

static const int zoom_width[] = {KIT_W, 1080, 1440};

static bool pages_show(struct pages *p)
{
    char reply[64];
    fprintf(p->to, "show %d %d\n", p->page, zoom_width[p->zoom]);
    if (!pages_ask(p, reply, sizeof(reply)) || sscanf(reply, "page %d %d", &p->width, &p->height) != 2 ||
        p->width < 1 || p->width > 2048 || p->height < 1 || p->height > 8192)
        return false;
    size_t count = (size_t)p->width * (size_t)p->height;
    free(p->pixels);
    p->pixels = malloc(count * 4);
    return p->pixels && fread(p->pixels, 4, count, p->from) == count;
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

static void pages_draw(struct pages *p, const char *path, const char *note)
{
    char right[96];
    kit_fill(0, 0, KIT_W, KIT_H, PAPER);
    int left = p->width < KIT_W ? (KIT_W - p->width) / 2 : 0;
    int top = p->height < VIEW ? (VIEW - p->height) / 2 : 0;
    int width = p->width < KIT_W ? p->width : KIT_W;
    int height = p->height - p->y < VIEW ? p->height - p->y : VIEW;
    uint32_t *pixels = kit_rows(top, height);
    if (pixels) {
        for (int row = 0; row < height; row++)
            memcpy(pixels + row * KIT_W + left, p->pixels + (size_t)(p->y + row) * (size_t)p->width + p->x,
                   (size_t)width * 4);
        kit_changed(left, top, width, height);
    }
    snprintf(right, sizeof(right), "%s  %d/%d", note, p->page + 1, p->count);
    kit_fill(0, KIT_H - 24, KIT_W, 24, KIT_BAR);
    kit_hint(KIT_W - 8 - kit_text_width(right, 2), KIT_H - 19, KIT_BAR_TEXT, KIT_BAR, right);
    kit_text_cut(8, KIT_H - 19, KIT_W - 32 - kit_text_width(right, 2), 2, KIT_BAR_TEXT, name_of(path));
}

struct outline { int count, page[200]; char name[200][80]; };

static const char *outline_name(void *data, int row) { return ((struct outline *)data)->name[row]; }

/* The document's own list of chapters, or else its pages. */
static void pages_contents(struct pages *p)
{
    static struct outline o;
    char reply[160];
    o.count = 0;
    fputs("outline\n", p->to);
    while (pages_ask(p, reply, sizeof(reply)) && strcmp(reply, "end")) {
        int page, at = 0;
        if (o.count < 200 && sscanf(reply, "entry %d %n", &page, &at) == 1 && at) {
            o.page[o.count] = page;
            snprintf(o.name[o.count++], sizeof(o.name[0]), "%s", reply + at);
        }
    }
    if (!o.count)
        for (int i = 0; i < 10 && i < p->count; i++) {
            o.page[i] = i * p->count / (p->count < 10 ? p->count : 10);
            snprintf(o.name[i], sizeof(o.name[0]), "Page %d", o.page[i] + 1);
            o.count++;
        }
    int row = pick("Contents", o.count, 0, outline_name, &o);
    if (row >= 0 && o.page[row] >= 0 && o.page[row] < p->count) {
        p->page = o.page[row];
        p->y = 0;
    }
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
    int drawn = -1, zoomed = -1, result;
    bool unsaved = false;
    const char *note = "X CONTENTS  Y SEARCH";
#define AT() ((long long)p.page * 100000 + p.y * KIT_W / zoom_width[p.zoom])
    for (;;) {
        if (drawn != p.page || zoomed != p.zoom) {
            if (!pages_show(&p)) {
                kit_message("Guide", "This page can't be shown.");
                result = GUIDE_TO_MENU;
                break;
            }
            drawn = p.page;
            zoomed = p.zoom;
        }
        pages_clamp(&p);
        pages_draw(&p, path, note);
        enum action a = next_action(unsaved);
        int page = p.page, y = p.y, turn = 0;
        note = "X CONTENTS  Y SEARCH";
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
        case CONTENTS: pages_contents(&p); break;
        case SEARCH:
        case NEXT: {
            char reply[64];
            int hit, down;
            if ((a == SEARCH || !*find) && !kit_ask("Search", "Search this guide", find, sizeof(find), 0))
                break;
            if (!*find)
                break;
            /* from the next page on: a page is what is found */
            fprintf(p.to, "find %d %s\n", (p.page + 1) % p.count, find);
            if (pages_ask(&p, reply, sizeof(reply)) && sscanf(reply, "at %d %d", &hit, &down) == 2) {
                p.page = hit;
                p.y = down * zoom_width[p.zoom] / KIT_W - 40;
                note = "SELECT NEXT";
            } else
                note = "NOT FOUND";
            break;
        }
        default: break;
        }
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
    return result;
}
