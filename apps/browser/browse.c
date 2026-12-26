/* SPDX-License-Identifier: GPL-2.0-or-later
 * The birdOS browser: WPE WebKit, unchanged, driven by the buttons.
 *
 * The page is WebKit's own surface. Everything of ours lies above it as separate small surfaces
 * (pointer, ring, loading bar) or one full one (the kit's screens), so moving the pointer never
 * redraws a page and an idle page costs nothing.
 *
 * WebKit gets ordinary mouse, wheel and key events, never tricks, so a site can't tell and needs
 * no special case. page.js only answers one question: what is there to press.
 *
 * Runs inside the jail that starter.c builds. */
#define _GNU_SOURCE
#include "bird-kit.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <gio/gio.h>
#include <glib-unix.h>
#include <linux/input.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <wpe/wayland/wpe-wayland.h>
#include <wpe/webkit.h>

#define W KIT_W
#define H KIT_H
#define SEARCH "https://html.duckduckgo.com/html/?q="   /* works without scripts, so it is quick */
#define WORLD "bird"
#define PART ".birdpart"
#define AGAIN 10            /* starter.c: start again, with other settings */

extern const char page_js[], page_js_end[];
__asm__(".section .rodata\n.global page_js, page_js_end\npage_js: .incbin \"page.js\"\npage_js_end: .byte 0\n.previous");

/* ---- Surfaces ---- */

static WPEDisplay *display;
static WPEToplevel *toplevel;
static struct wl_subcompositor *subcompositor;
static struct wl_surface *below;            /* WebKit's */

struct layer { struct wl_surface *surface; struct wl_subsurface *place; int x, y, w, h; };
static struct layer panel, bar, note, ring, arrow;      /* from the page up, panel last */

struct pixels { struct wl_buffer *buffer; uint32_t *at; size_t size; };

static void released(void *data, struct wl_buffer *buffer)
{
    struct pixels *p = data;
    wl_buffer_destroy(buffer);
    munmap(p->at, p->size);
    g_free(p);
}
static const struct wl_buffer_listener on_release = { released };

static struct pixels *pixels(int w, int h, bool alpha)
{
    struct pixels *p = g_new0(struct pixels, 1);
    p->size = (size_t)w * h * 4;
    int fd = memfd_create("browser", MFD_CLOEXEC);
    if (fd < 0 || ftruncate(fd, (off_t)p->size) ||
        (p->at = mmap(NULL, p->size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0)) == MAP_FAILED)
        g_error("no memory for a picture");
    struct wl_shm_pool *pool = wl_shm_create_pool(wpe_display_wayland_get_wl_shm(WPE_DISPLAY_WAYLAND(display)), fd, (int)p->size);
    p->buffer = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, alpha ? WL_SHM_FORMAT_ARGB8888 : WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
    wl_buffer_add_listener(p->buffer, &on_release, p);
    return p;
}

static void flush(void) { wl_display_flush(wpe_display_wayland_get_wl_display(WPE_DISPLAY_WAYLAND(display))); }

static void layer_open(struct layer *l)
{
    l->surface = wl_compositor_create_surface(wpe_display_wayland_get_wl_compositor(WPE_DISPLAY_WAYLAND(display)));
    l->place = wl_subcompositor_get_subsurface(subcompositor, l->surface, below);
    wl_subsurface_set_desync(l->place);
}

static void layer_put(struct layer *l, int x, int y, int w, int h, struct pixels *p)
{
    wl_surface_attach(l->surface, p->buffer, 0, 0);
    wl_surface_damage(l->surface, 0, 0, w, h);
    wl_surface_commit(l->surface);
    l->w = w, l->h = h;
    if (l->x != x || l->y != y) {
        l->x = x, l->y = y;
        wl_subsurface_set_position(l->place, x, y);
        wl_surface_commit(below);       /* a place only counts with the surface under it */
    }
    flush();
}

static void layer_move(struct layer *l, int x, int y)
{
    if (l->x == x && l->y == y)
        return;
    l->x = x, l->y = y;
    wl_subsurface_set_position(l->place, x, y);
    wl_surface_commit(below);
    flush();
}

static void layer_hide(struct layer *l)
{
    if (!l->w)
        return;
    l->w = l->h = 0;
    wl_surface_attach(l->surface, NULL, 0, 0);
    wl_surface_commit(l->surface);
    flush();
}

/* ---- What the browser knows ---- */

static WebKitWebView *view;
static WPEView *wpe;
static WebKitNetworkSession *session;
static WebKitUserContentManager *content;
static WebKitUserContentFilter *filter;
static GPtrArray *kept;             /* "ADDRESS\tTITLE", the person's own pages */
static double px = W / 2, py = H / 2;
static struct { int x, y, l, t, w, h; } target;     /* w 0: none */
static bool by_stick, in_panel, asked, held_a, quitting, loading;
static double sx, sy, rx, ry;       /* the sticks, -1 to 1 */
static double zoom = 1.5;
static bool block = true, keep, scripts = true;
static guint moving, settling, toasting;
static int64_t pressed_a;
static bool focused;                /* a field of the page got the focus since A */

static enum { NET_WAIT, NET_READY, NET_FAILED } net;
static int net_code;
static char *wanted;                /* to open once Wi-Fi is there */

/* What a page wants from the person. It waits until the buttons are free. */
static struct {
    bool type;
    WebKitOptionMenu *menu;
    WebKitScriptDialog *dialog;
    char *say, *title;
    bool crashed;
} due;

struct load { WebKitDownload *download; char *name, *part; double done; enum { RUNS, SAVES, SAVED, FAILED } state; char *why; };
static GPtrArray *loads;
static int awake = -1;

static const double sizes[] = { .75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3 };

static struct kit_event queue[32];
static unsigned queue_in, queue_out;
static void post(int type, int code)
{
    if (queue_in - queue_out < 32)
        queue[queue_in++ % 32] = (struct kit_event){ type, code };
}

/* ---- Short words over the page ---- */

static void draw_words(struct layer *l, int y, const char *text)
{
    /* The kit's canvas is free while no screen of it is open. */
    int w = MIN(kit_text_width(text, 2) + 24, W), h = 30;
    kit_fill(0, 0, w, h, KIT_BAR);
    kit_text_cut(12, 7, w - 24, 2, KIT_BAR_TEXT, text);
    struct pixels *p = pixels(w, h, false);
    for (int row = 0; row < h; row++)
        memcpy(p->at + row * w, kit_canvas() + row * W, (size_t)w * 4);
    int a, b, c, d;
    kit_damage(&a, &b, &c, &d);
    layer_put(l, (W - w) / 2, y, w, h, p);
}

static gboolean toast_over(gpointer data) { (void)data; toasting = 0; layer_hide(&note); return FALSE; }

static void toast(const char *text)
{
    if (in_panel)
        return;
    if (toasting)
        g_source_remove(toasting);
    draw_words(&note, H - 42, text);
    toasting = g_timeout_add(2500, toast_over, NULL);
}

static void show_progress(void)
{
    double part = loading ? webkit_web_view_get_estimated_load_progress(view) : 1;
    if (!loading || in_panel) {
        layer_hide(&bar);
        return;
    }
    int w = MAX(8, (int)(W * part));
    if (bar.w == w)
        return;
    struct pixels *p = pixels(w, 4, false);
    for (int i = 0; i < w * 4; i++)
        p->at[i] = KIT_ACTIVE;
    layer_put(&bar, 0, 0, w, 4, p);
}

/* ---- Pointer and ring ---- */

static void draw_ring(void)
{
    if (!target.w || in_panel) {
        layer_hide(&ring);
        return;
    }
    int x = MAX(target.l - 4, 0), y = MAX(target.t - 4, 0);
    int w = MIN(target.l + target.w + 4, W) - x, h = MIN(target.t + target.h + 4, H) - y;
    if (w < 8 || h < 8)
        return;
    struct pixels *p = pixels(w, h, true);
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++) {
            int edge = MIN(MIN(i, w - 1 - i), MIN(j, h - 1 - j));
            /* Dark outside, bright inside: visible on any page. */
            p->at[j * w + i] = edge == 0 ? 0xff000000 : edge < 4 ? 0xff000000 | KIT_ACTIVE : edge == 4 ? 0xa0000000 : 0;
            if (edge > 4 && i < w - 6)
                i = w - 6;
        }
    layer_put(&ring, x, y, w, h, p);
}

static void draw_arrow(void)
{
    if (!by_stick || in_panel) {
        layer_hide(&arrow);
        return;
    }
    int x = (int)px, y = (int)py;
    if (arrow.w) {
        layer_move(&arrow, x, y);
        return;
    }
    enum { A = 26 };
    struct pixels *p = pixels(A, A, true);
    for (int j = 0; j < A; j++)
        for (int i = 0; i < A; i++) {
            bool in = i <= j && i + j < 31 && j < 25, edge = in && (i < 2 || j - i < 2 || i + j > 27);
            p->at[j * A + i] = !in ? 0 : edge ? 0xff000000 : 0xff000000 | KIT_ACTIVE;
        }
    layer_put(&arrow, x, y, A, A, p);
}

static guint32 now(void) { return (guint32)(g_get_monotonic_time() / 1000); }

static void send_event(WPEEvent *event)
{
    wpe_view_event(wpe, event);
    wpe_event_unref(event);
}

static void send_move(double x, double y)
{
    send_event(wpe_event_pointer_move_new(WPE_EVENT_POINTER_MOVE, wpe, WPE_INPUT_SOURCE_MOUSE, now(),
        held_a ? WPE_MODIFIER_POINTER_BUTTON1 : 0, x, y, x - px, y - py));
    px = x, py = y;
}

static void send_button(bool down)
{
    send_event(wpe_event_pointer_button_new(down ? WPE_EVENT_POINTER_DOWN : WPE_EVENT_POINTER_UP, wpe,
        WPE_INPUT_SOURCE_MOUSE, now(), down ? 0 : WPE_MODIFIER_POINTER_BUTTON1, 1, px, py, down ? 1 : 0));
}

static void send_scroll(double dx, double dy, bool stop)
{
    send_event(wpe_event_scroll_new(wpe, WPE_INPUT_SOURCE_TOUCHPAD, now(), 0, dx, dy, TRUE, stop, px, py));
}

static void send_key(unsigned key, unsigned code)
{
    send_event(wpe_event_keyboard_new(WPE_EVENT_KEYBOARD_KEY_DOWN, wpe, WPE_INPUT_SOURCE_KEYBOARD, now(), 0, code, key));
    send_event(wpe_event_keyboard_new(WPE_EVENT_KEYBOARD_KEY_UP, wpe, WPE_INPUT_SOURCE_KEYBOARD, now(), 0, code, key));
}

/* ---- Asking the page ---- */

static char *answer(GObject *source, GAsyncResult *result)
{
    JSCValue *value = webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(source), result, NULL);
    char *text = value && jsc_value_is_string(value) ? jsc_value_to_string(value) : NULL;
    g_clear_object(&value);
    return text;
}

static void ask(GAsyncReadyCallback then, gpointer data, const char *format, ...) G_GNUC_PRINTF(3, 4);
static void ask(GAsyncReadyCallback then, gpointer data, const char *format, ...)
{
    va_list list;
    va_start(list, format);
    char *script = g_strdup_vprintf(format, list);
    va_end(list);
    webkit_web_view_evaluate_javascript(view, script, -1, WORLD, NULL, NULL, then, data);
    g_free(script);
}

static bool take_target(char *text, bool move)
{
    int x, y, l, t, w, h;
    bool found = text && sscanf(text, "%d %d %d %d %d %d", &x, &y, &l, &t, &w, &h) == 6;
    if (found) {
        target.x = x, target.y = y, target.l = l, target.t = t, target.w = w, target.h = h;
        if (move)
            send_move(x, y);
    } else
        target.w = 0;
    g_free(text);
    draw_ring();
    return found;
}

static void got_near(GObject *source, GAsyncResult *result, gpointer data)
{
    (void)data;
    take_target(answer(source, result), !by_stick);
}

/* When things come to rest: put the ring on what A will press. */
static gboolean settle(gpointer data)
{
    (void)data;
    settling = 0;
    if (!in_panel && !held_a)
        ask(got_near, NULL, "globalThis.bird?bird.near(%d,%d,%d):''", (int)px, (int)py, by_stick ? 26 : 160);
    return FALSE;
}

static void settle_in(int ms)
{
    if (settling)
        g_source_remove(settling);
    settling = g_timeout_add((guint)ms, settle, NULL);
}

static void drop_target(void)
{
    if (target.w) {
        target.w = 0;
        draw_ring();
    }
}

/* ---- Scrolling ---- */

/* A step is spread over a few pictures, so the eye keeps its place. */
static double glide_left;
static guint gliding;
static gboolean glide(gpointer data)
{
    (void)data;
    double step = fabs(glide_left) < 6 ? glide_left : glide_left * .34;
    glide_left -= step;
    send_scroll(0, -step, false);
    if (fabs(glide_left) >= .5)
        return TRUE;
    gliding = 0;
    send_scroll(0, 0, true);
    settle_in(60);
    return FALSE;
}

static void scroll_by(double down)
{
    drop_target();
    glide_left += down;
    if (!gliding) {
        gliding = g_timeout_add(16, glide, NULL);
        glide(NULL);
    }
}

/* ---- Jumping from target to target ---- */

static int jump_way;
static gint64 jump_asked;

static void got_next(GObject *source, GAsyncResult *result, gpointer data)
{
    int way = GPOINTER_TO_INT(data);
    char *text = answer(source, result);
    bool late = jump_way != way;        /* it took so long that we scrolled instead */
    jump_way = 0;
    if (late || in_panel) {
        g_free(text);
        return;
    }
    if (text && *text) {
        by_stick = false;
        draw_arrow();
        take_target(text, true);
        /* Keep some of what comes next in sight. */
        if (way == KIT_DOWN && target.t + target.h > H - 60)
            scroll_by(140);
        else if (way == KIT_UP && target.t < 60)
            scroll_by(-140);
        return;
    }
    g_free(text);
    if (way == KIT_DOWN || way == KIT_UP)
        scroll_by(way == KIT_DOWN ? H * .5 : -H * .5);
}

static void jump(int way)
{
    if (jump_way) {
        /* The page is busy. Scrolling doesn't need it. */
        if (g_get_monotonic_time() - jump_asked > 250000 && (way == KIT_UP || way == KIT_DOWN)) {
            jump_way = -1;
            scroll_by(way == KIT_DOWN ? H * .5 : -H * .5);
            jump_asked = g_get_monotonic_time();
        }
        return;
    }
    jump_way = way;
    jump_asked = g_get_monotonic_time();
    ask(got_next, GINT_TO_POINTER(way), "globalThis.bird?bird.next('%s',%d,%d,%d,%d,%d,%d):''",
        way == KIT_UP ? "up" : way == KIT_DOWN ? "down" : way == KIT_LEFT ? "left" : "right",
        (int)px, (int)py, target.l, target.t, target.w, target.h);
}

/* ---- The sticks: a timer runs only while one is pushed ---- */

static double curve(double v, double other)
{
    double size = hypot(v, other), live = (size - .16) / .84;
    if (live <= 0)
        return 0;
    live = MIN(live, 1);
    return v / size * live * live;      /* fine near the middle, fast at the edge */
}

static gboolean sticks(gpointer data)
{
    (void)data;
    static gint64 before;
    gint64 time_ = g_get_monotonic_time();
    double s = before && time_ - before < 100000 ? (time_ - before) / 1e6 : .016;
    double mx = curve(sx, sy) * 760 * s, my = curve(sy, sx) * 760 * s;
    double dx = curve(rx, ry) * 1500 * s, dy = curve(ry, rx) * 1500 * s;
    before = time_;
    if (in_panel || (!mx && !my && !dx && !dy)) {
        before = 0;
        moving = 0;
        if (!in_panel) {
            send_scroll(0, 0, true);
            settle_in(40);
        }
        return FALSE;
    }
    if (mx || my) {
        by_stick = true;
        drop_target();
        double x = px + mx, y = py + my;
        /* Pushing against an edge scrolls on. */
        double over = y < 0 ? y : y > H - 1 ? y - (H - 1) : 0;
        send_move(CLAMP(x, 0, W - 1), CLAMP(y, 0, H - 1));
        draw_arrow();
        if (over && !held_a)
            dy += over * 1.4;
    }
    if (dx || dy) {
        drop_target();
        send_scroll(-dx, -dy, false);
    }
    return TRUE;
}

/* ---- Keyboard focus in the page ---- */

typedef struct { WebKitInputMethodContext parent; } Typing;
typedef struct { WebKitInputMethodContextClass parent; } TypingClass;
G_DEFINE_TYPE(Typing, typing, WEBKIT_TYPE_INPUT_METHOD_CONTEXT)
static Typing *typing;

static void typing_focus(WebKitInputMethodContext *context)
{
    (void)context;
    /* Many pages put the cursor in a field by themselves. Only a press opens the keyboard. */
    if (g_get_monotonic_time() - pressed_a < 800000)
        focused = due.type = true;
}
static void typing_preedit(WebKitInputMethodContext *c, char **text, GList **lines, guint *at)
{
    (void)c;
    if (text) *text = g_strdup("");
    if (lines) *lines = NULL;
    if (at) *at = 0;
}
static void typing_class_init(TypingClass *class)
{
    WEBKIT_INPUT_METHOD_CONTEXT_CLASS(class)->notify_focus_in = typing_focus;
    WEBKIT_INPUT_METHOD_CONTEXT_CLASS(class)->get_preedit = typing_preedit;
}
static void typing_init(Typing *t) { (void)t; }

/* ---- Files ---- */

static void save(const char *name, const char *text)
{
    char *path = g_build_filename(g_getenv("HOME"), name, NULL);
    GError *error = NULL;
    if (!g_file_set_contents_full(path, text, -1, G_FILE_SET_CONTENTS_CONSISTENT | G_FILE_SET_CONTENTS_DURABLE, 0600, &error))
        g_warning("%s", error->message);
    g_clear_error(&error);
    g_free(path);
}

static char *load(const char *name)
{
    char *path = g_build_filename(g_getenv("HOME"), name, NULL), *text = NULL;
    g_file_get_contents(path, &text, NULL, NULL);
    g_free(path);
    return text;
}

static void save_settings(void)
{
    char *text = g_strdup_printf("size %d\nblock %d\nkeep %d\nscripts %d\n", (int)(zoom * 100), block, keep, scripts);
    save("settings", text);
    g_free(text);
}

static void load_settings(void)
{
    char *text = load("settings"), *line;
    int value;
    if (text) {
        if ((line = strstr(text, "size ")) && sscanf(line, "size %d", &value) == 1 && value >= 75 && value <= 300)
            zoom = value / 100.;
        if ((line = strstr(text, "block ")) && sscanf(line, "block %d", &value) == 1)
            block = value;
        if ((line = strstr(text, "keep ")) && sscanf(line, "keep %d", &value) == 1)
            keep = value;
        if ((line = strstr(text, "scripts ")) && sscanf(line, "scripts %d", &value) == 1)
            scripts = value;
    }
    g_free(text);
}

static void save_pages(void)
{
    GString *text = g_string_new("");
    for (guint i = 0; i < kept->len; i++)
        g_string_append_printf(text, "%s\n", (char *)kept->pdata[i]);
    save("pages", text->str);
    g_string_free(text, TRUE);
}

static void load_pages(void)
{
    char *text = load("pages");
    kept = g_ptr_array_new_with_free_func(g_free);
    char **lines = g_strsplit(text ? text : "https://itch.io/games/free\tItch.io, free games\n"
        "https://portmaster.games/games.html\tPortMaster, all ports\n"
        "https://en.wikipedia.org/\tWikipedia\n", "\n", -1);
    for (int i = 0; lines[i]; i++)
        if (strchr(lines[i], '\t'))
            g_ptr_array_add(kept, g_strdup(lines[i]));
    g_strfreev(lines);
    g_free(text);
}

/* ---- Going somewhere ---- */

/* Where A was last pressed on a page, so that B comes back to the same link. Others start at the top. */
static GHashTable *left_at;
static void leave_mark(void)
{
    const char *uri = webkit_web_view_get_uri(view);
    if (!left_at)
        left_at = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
    if (g_hash_table_size(left_at) > 200)
        g_hash_table_remove_all(left_at);
    if (uri)
        g_hash_table_replace(left_at, g_strdup(uri), GINT_TO_POINTER((int)py * W + (int)px + 1));
}
static void find_mark(void)
{
    const char *uri = webkit_web_view_get_uri(view);
    int mark = left_at && uri ? GPOINTER_TO_INT(g_hash_table_lookup(left_at, uri)) - 1 : -1;
    if (by_stick)
        return;
    px = mark < 0 ? W / 2 : mark % W;
    py = mark < 0 ? 60 : mark / W;
}

static char *place(const char *uri)     /* "itch.io", for a title */
{
    GUri *u = uri ? g_uri_parse(uri, G_URI_FLAGS_PARSE_RELAXED, NULL) : NULL;
    char *host = u && g_uri_get_host(u) ? g_strdup(g_uri_get_host(u)) : g_strdup("");
    if (u)
        g_uri_unref(u);
    if (g_str_has_prefix(host, "www."))
        memmove(host, host + 4, strlen(host + 4) + 1);
    return host;
}

static bool on_page(void)
{
    const char *uri = webkit_web_view_get_uri(view);
    return uri && !g_str_has_prefix(uri, "about:");
}

static char *address_of(const char *typed)
{
    char *text = g_strstrip(g_strdup(typed)), *result;
    if (g_str_has_prefix(text, "http://") || g_str_has_prefix(text, "https://"))
        return text;
    const char *dot = strchr(text, '.');
    if (dot && dot[1] && dot != text && !strpbrk(text, " \""))
        result = g_strconcat("https://", text, NULL);
    else {
        char *safe = g_uri_escape_string(text, NULL, FALSE);
        result = g_strconcat(SEARCH, safe, NULL);
        g_free(safe);
    }
    g_free(text);
    return result;
}

static const char *net_words(void)
{
    switch (net_code) {
    case 69: return "This card has no Wi-Fi part. Add it in Settings, Applications.";
    case 78: return "No Wi-Fi network is saved yet. Join one in Settings, Network, Wi-Fi.";
    case 75: return "The saved Wi-Fi network did not answer. Is it near and switched on?";
    }
    return "Wi-Fi stopped working. Leave the browser and open it again.";
}

static void go(const char *uri)
{
    char *to = g_strdup(uri);
    g_free(wanted);
    wanted = NULL;
    if (net == NET_READY)
        webkit_web_view_load_uri(view, to);
    else if (net == NET_WAIT) {
        wanted = g_strdup(to);
        toast("JOINING WI-FI...");
    } else {
        g_free(due.say), g_free(due.title);
        due.title = g_strdup("NO WI-FI");
        due.say = g_strdup(net_words());
    }
    g_free(to);
}

static gboolean net_said(gint fd, GIOCondition condition, gpointer data)
{
    (void)condition, (void)data;
    char line[256];
    ssize_t n = read(fd, line, sizeof line - 1);
    if (n <= 0)
        return n < 0 && errno == EAGAIN;
    line[n] = 0;
    if (g_str_has_prefix(line, "ready")) {
        net = NET_READY;
        if (wanted) {
            char *to = g_steal_pointer(&wanted);
            go(to);
            g_free(to);
        }
    } else if (sscanf(line, "failed %d", &net_code) == 1) {
        net = NET_FAILED;
        if (wanted) {
            char *to = g_steal_pointer(&wanted);
            go(to);
            g_free(to);
        }
    }
    post(KIT_POSTED, 0);
    return TRUE;
}

/* ---- What WebKit tells us ---- */

static void on_load(WebKitWebView *v, WebKitLoadEvent event, gpointer data)
{
    (void)v, (void)data;
    loading = event != WEBKIT_LOAD_FINISHED;
    if (event == WEBKIT_LOAD_COMMITTED) {
        drop_target();
        find_mark();
        char *host = place(webkit_web_view_get_uri(view));
        if (*host)
            toast(host);
        g_free(host);
    }
    if (event == WEBKIT_LOAD_FINISHED && on_page())
        settle_in(50);
    show_progress();
}
static void on_progress(GObject *o, GParamSpec *p, gpointer d) { (void)o, (void)p, (void)d; show_progress(); }

static void explain(const char *title, char *text)
{
    g_free(due.title), g_free(due.say);
    due.title = g_strdup(title), due.say = text;
}

static gboolean on_failed(WebKitWebView *v, WebKitLoadEvent event, const char *uri, GError *error, gpointer data)
{
    (void)v, (void)event, (void)data;
    if (g_error_matches(error, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED) || error->domain == WEBKIT_POLICY_ERROR)
        return TRUE;                    /* B, or it became a download */
    char *host = place(uri);
    const char *why = error->domain == G_RESOLVER_ERROR ? "There is no such address, or Wi-Fi has no internet." :
        g_error_matches(error, G_IO_ERROR, G_IO_ERROR_TIMED_OUT) ? "It took too long to answer." : "It did not answer.";
    explain("CAN'T OPEN THIS PAGE", g_strdup_printf("%s\n\n%s", host, why));
    g_message("load failed: %s %d %s", g_quark_to_string(error->domain), error->code, error->message);
    g_free(host);
    return TRUE;
}

static gboolean on_tls(WebKitWebView *v, const char *uri, GTlsCertificate *c, GTlsCertificateFlags flags, gpointer data)
{
    (void)v, (void)c, (void)data;
    char *host = place(uri), date[40];
    time_t t = time(NULL);
    strftime(date, sizeof date, "%Y-%m-%d", localtime(&t));
    if (flags & (G_TLS_CERTIFICATE_EXPIRED | G_TLS_CERTIFICATE_NOT_ACTIVATED))
        explain("NOT SAFE TO OPEN", g_strdup_printf("%s has a certificate for another time. This handheld thinks today is %s. "
            "If that is wrong, set the clock first.", host, date));
    else
        explain("NOT SAFE TO OPEN", g_strdup_printf("%s can't prove that it is what it says. Someone on this network may be in between.", host));
    g_free(host);
    return TRUE;
}

static gboolean on_policy(WebKitWebView *v, WebKitPolicyDecision *decision, WebKitPolicyDecisionType type, gpointer data)
{
    (void)v, (void)data;
    if (type == WEBKIT_POLICY_DECISION_TYPE_RESPONSE) {
        if (webkit_response_policy_decision_is_mime_type_supported(WEBKIT_RESPONSE_POLICY_DECISION(decision)))
            return FALSE;
        webkit_policy_decision_download(decision);
        return TRUE;
    }
    WebKitNavigationAction *action = webkit_navigation_policy_decision_get_navigation_action(WEBKIT_NAVIGATION_POLICY_DECISION(decision));
    const char *uri = webkit_uri_request_get_uri(webkit_navigation_action_get_request(action));
    const char *ours[] = { "http:", "https:", "about:", "data:", "blob:" };
    for (int i = 0; i < 5; i++)
        if (g_str_has_prefix(uri, ours[i]))
            return FALSE;
    toast("THIS LINK NEEDS ANOTHER PROGRAM");
    webkit_policy_decision_ignore(decision);
    return TRUE;
}

/* A link that wants a new window opens here, and B comes back from it. */
static WebKitWebView *on_window(WebKitWebView *v, WebKitNavigationAction *action, gpointer data)
{
    (void)v, (void)data;
    go(webkit_uri_request_get_uri(webkit_navigation_action_get_request(action)));
    return NULL;
}

static gboolean on_menu(WebKitWebView *v, WebKitOptionMenu *menu, WebKitRectangle *r, gpointer data)
{
    (void)v, (void)r, (void)data;
    g_set_object(&due.menu, menu);
    return TRUE;
}

static gboolean on_dialog(WebKitWebView *v, WebKitScriptDialog *dialog, gpointer data)
{
    (void)v, (void)data;
    if (due.dialog)
        return FALSE;
    due.dialog = webkit_script_dialog_ref(dialog);
    return TRUE;
}

static gboolean on_permission(WebKitWebView *v, WebKitPermissionRequest *request, gpointer data)
{
    (void)v, (void)data;                /* place, camera, notes: there is nothing here to give */
    webkit_permission_request_deny(request);
    return TRUE;
}

static gboolean on_chooser(WebKitWebView *v, WebKitFileChooserRequest *request, gpointer data)
{
    (void)v, (void)data;
    webkit_file_chooser_request_cancel(request);
    explain("NOT POSSIBLE HERE", g_strdup("The browser can't see the files on your card, so it can't send one."));
    return TRUE;
}

static gboolean on_context(WebKitWebView *v, WebKitContextMenu *m, WebKitHitTestResult *h, gpointer d)
{
    (void)v, (void)m, (void)h, (void)d;
    return TRUE;
}

static void on_crash(WebKitWebView *v, WebKitWebProcessTerminationReason reason, gpointer data)
{
    (void)v, (void)data;
    g_message("page ended: %d", reason);
    due.crashed = true;
    loading = jump_way = 0;
    show_progress();
}

/* ---- Downloads ---- */

static struct load *load_of(WebKitDownload *download)
{
    for (guint i = 0; i < loads->len; i++)
        if (((struct load *)loads->pdata[i])->download == download)
            return loads->pdata[i];
    return NULL;
}

static int running(void)
{
    int n = 0;
    for (guint i = 0; i < loads->len; i++)
        n += ((struct load *)loads->pdata[i])->state <= SAVES;
    /* A closed lid only darkens the screen while something comes in. */
    if (awake >= 0)
        flock(awake, (n ? LOCK_EX : LOCK_UN) | LOCK_NB);
    return n;
}

static void load_ends(struct load *l, int state, const char *why)
{
    if (l->state > SAVES)
        return;
    l->state = state;
    l->why = g_strdup(why);
    l->download = NULL;
    if (state == FAILED && l->part)
        unlink(l->part);
    running();
    char *text = state == SAVED ? g_strdup_printf("SAVED: %s", l->name) : g_strdup_printf("NOT SAVED: %s", l->name);
    toast(text);
    g_free(text);
    post(KIT_POSTED, 0);
}

/* Names a computer can read back: exFAT refuses some letters, and a site chooses the name. */
static char *safe_name(const char *suggested)
{
    char *name = g_path_get_basename(suggested && *suggested ? suggested : "download");
    if (!g_utf8_validate(name, -1, NULL)) {
        char *valid = g_utf8_make_valid(name, -1);
        g_free(name);
        name = valid;
    }
    for (char *c = name; *c; c++)
        if ((unsigned char)*c < 32 || *c == 127 || strchr("\\/:*?\"<>|", *c))
            *c = '_';
    while (*name == '.' || *name == ' ')
        memmove(name, name + 1, strlen(name));
    size_t n = strlen(name);
    while (n && (name[n - 1] == '.' || name[n - 1] == ' '))
        name[--n] = 0;
    if (n > 180) {      /* keep the ending: it says what the file is */
        char *end = strrchr(name, '.');
        char *tail = end && strlen(end) < 12 ? g_strdup(end) : g_strdup("");
        char *cut = g_utf8_find_prev_char(name, name + 160);
        *cut = 0;
        char *joined = g_strconcat(name, tail, NULL);
        g_free(name), g_free(tail);
        name = joined;
    }
    if (!*name) {
        g_free(name);
        name = g_strdup("download");
    }
    return name;
}

static char *free_name(const char *name)
{
    for (int i = 1; ; i++) {
        const char *end = strrchr(name, '.');
        int stem = end && end != name ? (int)(end - name) : (int)strlen(name);
        char *try = i == 1 ? g_strdup(name) : g_strdup_printf("%.*s (%d)%s", stem, name, i, name + stem);
        char *path = g_build_filename("/downloads", try, NULL);
        bool there = !access(path, F_OK);
        for (guint k = 0; k < loads->len && !there; k++) {
            struct load *l = loads->pdata[k];
            there = l->state <= SAVES && l->name && !g_ascii_strcasecmp(l->name, try);
        }
        g_free(path);
        if (!there)
            return try;
        g_free(try);
    }
}

static gboolean load_place(WebKitDownload *download, const char *suggested, gpointer data)
{
    (void)data;
    struct load *l = load_of(download);
    if (!l)
        return FALSE;
    char *safe = safe_name(suggested), *before = l->name;
    l->name = free_name(safe);
    g_free(safe), g_free(before);
    struct statvfs space;
    guint64 need = webkit_uri_response_get_content_length(webkit_download_get_response(download));
    if (!statvfs("/downloads", &space) && need + (32 << 20) > (guint64)space.f_bavail * space.f_frsize) {
        load_ends(l, FAILED, "There is not enough room on the card.");
        webkit_download_cancel(download);
        return TRUE;
    }
    l->part = g_strdup_printf("/downloads/.%s%s", l->name, PART);
    webkit_download_set_allow_overwrite(download, TRUE);
    webkit_download_set_destination(download, l->part);
    char *text = g_strdup_printf("DOWNLOADING %s", l->name);
    toast(text);
    g_free(text);
    return TRUE;
}

/* Written out and only then given its name, so a power cut leaves no half file that looks whole. */
static void finish_file(GTask *task, gpointer source, gpointer data, GCancellable *cancel)
{
    (void)source, (void)cancel;
    struct load *l = data;
    char *to = g_build_filename("/downloads", l->name, NULL);
    int fd = open(l->part, O_RDONLY | O_CLOEXEC), folder = open("/downloads", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    bool ok = fd >= 0 && !fsync(fd) && !renameat2(AT_FDCWD, l->part, AT_FDCWD, to, RENAME_NOREPLACE) && !fsync(folder);
    if (!ok)
        g_warning("finishing a download: %s", g_strerror(errno));
    if (fd >= 0) close(fd);
    if (folder >= 0) close(folder);
    g_free(to);
    g_task_return_boolean(task, ok);
}

static void file_finished(GObject *source, GAsyncResult *result, gpointer data)
{
    (void)source;
    bool ok = g_task_propagate_boolean(G_TASK(result), NULL);
    load_ends(data, ok ? SAVED : FAILED, ok ? NULL : "The card could not store it.");
}

static void load_done(WebKitDownload *download, gpointer data)
{
    (void)data;
    struct load *l = load_of(download);
    if (!l || l->state != RUNS)
        return;
    l->state = SAVES;
    GTask *task = g_task_new(NULL, NULL, file_finished, l);
    g_task_set_task_data(task, l, NULL);
    g_task_run_in_thread(task, finish_file);
    g_object_unref(task);
}

static void load_failed(WebKitDownload *download, GError *error, gpointer data)
{
    (void)data;
    struct load *l = load_of(download);
    if (l)
        load_ends(l, FAILED, g_error_matches(error, WEBKIT_DOWNLOAD_ERROR, WEBKIT_DOWNLOAD_ERROR_CANCELLED_BY_USER) ?
            "You stopped it." : "The connection broke off.");
}

static void load_grows(GObject *o, GParamSpec *p, gpointer data)
{
    (void)p, (void)data;
    struct load *l = load_of(WEBKIT_DOWNLOAD(o));
    if (!l)
        return;
    double done = webkit_download_get_estimated_progress(l->download);
    if (done - l->done >= .01) {
        l->done = done;
        post(KIT_POSTED, 0);
    }
}

static void on_download(WebKitNetworkSession *s, WebKitDownload *download, gpointer data)
{
    (void)s, (void)data;
    struct load *l = g_new0(struct load, 1);
    l->download = download;
    l->name = g_strdup("download");
    g_object_ref(download);
    g_ptr_array_insert(loads, 0, l);
    g_signal_connect(download, "decide-destination", G_CALLBACK(load_place), NULL);
    g_signal_connect(download, "notify::estimated-progress", G_CALLBACK(load_grows), NULL);
    g_signal_connect(download, "failed", G_CALLBACK(load_failed), NULL);
    g_signal_connect(download, "finished", G_CALLBACK(load_done), NULL);
    running();
}

static void sweep(void)     /* our own unfinished files, also those a power cut left */
{
    DIR *dir = opendir("/downloads");
    struct dirent *e;
    while (dir && (e = readdir(dir)))
        if (*e->d_name == '.' && strstr(e->d_name, PART) && unlinkat(dirfd(dir), e->d_name, 0))
            g_warning("old download: %s", g_strerror(errno));
    if (dir)
        closedir(dir);
}

/* ---- Ads and trackers ---- */

static void apply_filter(void)
{
    webkit_user_content_manager_remove_all_filters(content);
    if (block && filter)
        webkit_user_content_manager_add_filter(content, filter);
}

static void filter_ready(GObject *store, GAsyncResult *result, gpointer data)
{
    GError *error = NULL;
    if (data)
        filter = webkit_user_content_filter_store_save_from_file_finish(WEBKIT_USER_CONTENT_FILTER_STORE(store), result, &error);
    else
        filter = webkit_user_content_filter_store_load_finish(WEBKIT_USER_CONTENT_FILTER_STORE(store), result, NULL);
    if (filter)
        apply_filter();
    else if (!data) {                   /* the first start with this version: make it, once */
        GFile *file = g_file_new_for_path("/app/share/block.json");
        webkit_user_content_filter_store_save_from_file(WEBKIT_USER_CONTENT_FILTER_STORE(store),
            BLOCK_VERSION, file, NULL, filter_ready, GINT_TO_POINTER(1));
        g_object_unref(file);
    } else
        g_warning("block list: %s", error->message);
    g_clear_error(&error);
}

/* ---- The kit's screens ---- */

static void put_panel(void)
{
    int x, y, w, h;
    if (!kit_damage(&x, &y, &w, &h) && panel.w)
        return;
    struct pixels *p = pixels(W, H, false);
    memcpy(p->at, kit_canvas(), p->size);
    wl_surface_attach(panel.surface, p->buffer, 0, 0);
    wl_surface_damage(panel.surface, x, y, w, h);
    wl_surface_commit(panel.surface);
    if (!panel.w)
        wl_surface_commit(below);
    panel.w = W, panel.h = H;
    flush();
}

static gboolean limit_over(gpointer data) { *(bool *)data = true; return FALSE; }

static struct kit_event kit_waits(int limit_ms, void *data)
{
    (void)data;
    bool over = false;
    put_panel();
    guint timer = limit_ms >= 0 ? g_timeout_add((guint)limit_ms, limit_over, &over) : 0;
    while (queue_in == queue_out && !over)
        g_main_context_iteration(NULL, TRUE);
    if (timer && !over)
        g_source_remove(timer);
    return queue_in != queue_out ? queue[queue_out++ % 32] : (struct kit_event){ KIT_TIME, 0 };
}

static void panel_in(void)
{
    in_panel = true;
    if (held_a) {
        held_a = false;
        send_button(false);
    }
    if (toasting) {
        g_source_remove(toasting);
        toast_over(NULL);
    }
    draw_ring(), draw_arrow(), show_progress();
}

static void panel_out(void)
{
    in_panel = false;
    queue_out = queue_in;
    layer_hide(&panel);
    draw_arrow(), show_progress();
    if (on_page())
        settle_in(30);
}

struct rows { char *label[64], *value[64]; int count; };
static const char *row_label(void *data, int row) { return ((struct rows *)data)->label[row]; }
static const char *row_value(void *data, int row) { return ((struct rows *)data)->value[row]; }
static int row_add(struct rows *r, char *label, char *value)
{
    if (r->count == 64) {
        g_free(label), g_free(value);
        return -1;
    }
    r->label[r->count] = label, r->value[r->count] = value;
    return r->count++;
}
static void rows_free(struct rows *r)
{
    for (int i = 0; i < r->count; i++)
        g_free(r->label[i]), g_free(r->value[i]);
    r->count = 0;
}

static bool ask_address(void)
{
    char text[2048] = "";
    const char *uri = on_page() ? webkit_web_view_get_uri(view) : "";
    char *hint = g_strdup_printf("%s%s", *uri ? "NOW: " : "FOR EXAMPLE  ITCH.IO  OR  SNAKE GAME", uri);
    bool ok = kit_ask("ADDRESS OR SEARCH", hint, text, sizeof text, 0) && *g_strstrip(text);
    g_free(hint);
    if (ok) {
        char *to = address_of(text);
        go(to);
        g_free(to);
    }
    return ok;
}

static void show_downloads(void)
{
    struct kit_list list = { .label = row_label, .value = row_value };
    struct rows rows = {0};
    list.data = &rows;
    list.scale = 2;
    for (;;) {
        rows_free(&rows);
        for (guint i = 0; i < loads->len; i++) {
            struct load *l = loads->pdata[i];
            row_add(&rows, g_strdup(l->name), l->state == RUNS ? g_strdup_printf("%d%%", (int)(l->done * 100)) :
                g_strdup(l->state == SAVES ? "SAVING" : l->state == SAVED ? "DONE" : "FAILED"));
        }
        list.count = rows.count;
        list.selected = CLAMP(list.selected, 0, MAX(rows.count - 1, 0));
        kit_page("DOWNLOADS");
        if (rows.count)
            kit_list_draw(&list);
        else
            kit_text_center(220, 3, KIT_QUIET, "NOTHING DOWNLOADED YET");
        kit_status("KEPT IN THE FOLDER DOWNLOADS ON YOUR CARD");
        kit_help(rows.count ? "A ABOUT IT   B BACK" : "B BACK");
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_PRESS && e.code == KIT_B)
            break;
        if (kit_list_event(&list, e))
            continue;
        if (e.type != KIT_PRESS || e.code != KIT_A || !rows.count)
            continue;
        struct load *l = loads->pdata[list.selected];
        if (l->state == RUNS) {
            if (kit_confirm("STOP THIS DOWNLOAD?", l->name, "STOP", "GO ON") && l->state == RUNS)
                webkit_download_cancel(l->download);
        } else if (l->state == SAVED)
            kit_message(l->name, "It is in the folder Downloads. For a game or a port: open Tools, Files, press A on it and choose Put in its place.");
        else if (l->state == FAILED)
            kit_message(l->name, l->why);
    }
    rows_free(&rows);
}

static void show_buttons(void)
{
    static const char *const lines[][2] = { { "D-PAD", "Jump to the next link or field" }, { "LEFT STICK", "Move the pointer" },
        { "RIGHT STICK", "Scroll" }, { "A", "Press what has the ring" }, { "B", "Back, or stop loading" },
        { "X", "Type an address or search" }, { "Y", "Your pages" }, { "L1  R1", "Text smaller, bigger" },
        { "L2  R2", "A page up, down" }, { "START", "Menu" } };
    kit_page("BUTTONS");
    for (int i = 0; i < 10; i++) {
        kit_text(50, 84 + i * 32, 2, KIT_ACTIVE, lines[i][0]);
        kit_text(230, 84 + i * 32, 2, KIT_TEXT, lines[i][1]);
    }
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_A || e.code == KIT_SELECT))
            return;
    }
}

static void start_again(bool same_page)
{
    const char *uri = same_page && on_page() ? webkit_web_view_get_uri(view) : "";
    int fd = atoi(g_getenv("BROWSER_NEXT") ? g_getenv("BROWSER_NEXT") : "-1");
    if (*uri && fd >= 0 && write(fd, uri, strlen(uri)) < 0)
        g_warning("passing on the page: %s", g_strerror(errno));
    _exit(AGAIN);
}

static bool may_leave(void)
{
    return !running() || kit_confirm("STOP THE DOWNLOAD?", "A download is still running. Leaving ends it.", "LEAVE", "STAY");
}

static int page_kept(const char *uri)
{
    for (guint i = 0; i < kept->len; i++) {
        const char *line = kept->pdata[i], *tab = strchr(line, '\t');
        if (tab && !strncmp(line, uri, (size_t)(tab - line)) && !uri[tab - line])
            return (int)i;
    }
    return -1;
}

static void keep_page(void)
{
    char *title = g_strdup(webkit_web_view_get_title(view));
    if (!title || !*title) {
        g_free(title);
        title = place(webkit_web_view_get_uri(view));
    }
    for (char *c = title; *c; c++)
        if ((unsigned char)*c < 32)
            *c = ' ';
    g_ptr_array_add(kept, g_strdup_printf("%s\t%s", webkit_web_view_get_uri(view), title));
    save_pages();
    g_free(title);
}

/* The menu over a page. */
static void show_menu(void)
{
    struct kit_list list = { .label = row_label, .value = row_value };
    struct rows rows = {0};
    list.data = &rows;
    for (;;) {
        const char *uri = webkit_web_view_get_uri(view);
        int mine = page_kept(uri ? uri : "");
        rows_free(&rows);
        int home = row_add(&rows, g_strdup("YOUR PAGES"), NULL);
        int star = row_add(&rows, g_strdup(mine >= 0 ? "REMOVE FROM YOUR PAGES" : "ADD TO YOUR PAGES"), NULL);
        int again = row_add(&rows, g_strdup("LOAD AGAIN"), NULL);
        int forward = webkit_web_view_can_go_forward(view) ? row_add(&rows, g_strdup("FORWARD"), NULL) : -1;
        int size = row_add(&rows, g_strdup("TEXT SIZE"), g_strdup_printf("%d%%", (int)(zoom * 100)));
        int down = row_add(&rows, g_strdup("DOWNLOADS"), running() ? g_strdup_printf("%d RUNNING", running()) : NULL);
        int ads = row_add(&rows, g_strdup("BLOCK ADS"), g_strdup(block ? "ON" : "OFF"));
        int run = row_add(&rows, g_strdup("SCRIPTS"), g_strdup(scripts ? "ON" : "OFF"));
        int stay = row_add(&rows, g_strdup("STAY SIGNED IN"), g_strdup(keep ? "ON" : "OFF"));
        int help = row_add(&rows, g_strdup("BUTTONS"), NULL);
        int leave = row_add(&rows, g_strdup("LEAVE THE BROWSER"), NULL);
        list.count = rows.count;
        char *host = place(uri);
        kit_page(host);
        g_free(host);
        kit_list_draw(&list);
        kit_status(list.selected == stay ? "OFF: EVERYTHING IS FORGOTTEN WHEN YOU LEAVE" : list.selected == ads ? "FASTER PAGES, FEWER TRACKERS" :
            list.selected == run ? "OFF: LIGHTER, BUT MANY SITES NEED THEM" : "");
        kit_help("A OPEN   B BACK TO THE PAGE");
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_START))
            break;
        if (list.selected == size && (e.code == KIT_LEFT || e.code == KIT_RIGHT || (e.code == KIT_A && e.type == KIT_PRESS))) {
            unsigned i = 0;
            while (i < G_N_ELEMENTS(sizes) - 1 && sizes[i] < zoom - .01)
                i++;
            i = e.code == KIT_LEFT ? (i ? i - 1 : 0) : e.code == KIT_RIGHT ? MIN(i + 1, G_N_ELEMENTS(sizes) - 1) : (i + 1) % G_N_ELEMENTS(sizes);
            zoom = sizes[i];
            webkit_web_view_set_zoom_level(view, zoom);
            save_settings();
            continue;
        }
        if (kit_list_event(&list, e) || e.type != KIT_PRESS || e.code != KIT_A)
            continue;
        int at = list.selected;
        if (at == home) {
            asked = true;               /* the start screen comes next */
            break;
        } else if (at == star) {
            if (mine >= 0) {
                g_ptr_array_remove_index(kept, (guint)mine);
                save_pages();
            } else
                keep_page();
        } else if (at == again) {
            webkit_web_view_reload(view);
            break;
        } else if (at == forward) {
            webkit_web_view_go_forward(view);
            break;
        } else if (at == down)
            show_downloads();
        else if (at == ads) {
            block = !block;
            apply_filter();
            save_settings();
        } else if (at == run) {
            scripts = !scripts;
            g_object_set(webkit_web_view_get_settings(view), "enable-javascript-markup", scripts, NULL);
            save_settings();
            webkit_web_view_reload(view);
        } else if (at == stay) {
            /* Which store a page writes to is fixed when it opens, so this takes a fresh start. */
            if (keep ? kit_confirm("SIGN OUT EVERYWHERE?", "The browser forgets all sign-ins and starts again.", "FORGET", "KEEP THEM")
                     : kit_confirm("STAY SIGNED IN?", "Sites can then recognise you, and whoever has this handheld is signed in too. The browser starts again.", "YES", "NO"))
                if (may_leave()) {
                    keep = !keep;
                    save_settings();
                    start_again(true);
                }
        } else if (at == help)
            show_buttons();
        else if (at == leave && may_leave()) {
            quitting = true;
            break;
        }
    }
    rows_free(&rows);
}

/* The start screen: the person's pages. Nothing of the web is needed to draw it. */
static void show_home(void)
{
    struct kit_list list = { .label = row_label, .value = row_value };
    struct rows rows = {0};
    list.data = &rows;
    for (;;) {
        rows_free(&rows);
        row_add(&rows, g_strdup("ADDRESS OR SEARCH"), NULL);
        int back = -1;
        if (on_page()) {
            const char *title = webkit_web_view_get_title(view);
            back = row_add(&rows, g_strdup_printf("BACK TO %s", title && *title ? title : "THE PAGE"), NULL);
        }
        int first = rows.count;
        for (guint i = 0; i < kept->len && rows.count < 60; i++)
            row_add(&rows, g_strdup(strchr(kept->pdata[i], '\t') + 1), NULL);
        int down = loads->len ? row_add(&rows, g_strdup("DOWNLOADS"), running() ? g_strdup("RUNNING") : NULL) : -1;
        int help = row_add(&rows, g_strdup("BUTTONS"), NULL);
        list.count = rows.count;
        list.selected = MIN(list.selected, list.count - 1);
        kit_page("BROWSER");
        kit_list_draw(&list);
        bool page = list.selected >= first && list.selected < first + (int)kept->len;
        kit_status(net == NET_READY ? "" : net == NET_WAIT ? "JOINING WI-FI..." : "NO WI-FI");
        kit_help(page ? "A OPEN   X TYPE   Y REMOVE   B LEAVE" : "A OPEN   X TYPE   B LEAVE");
        struct kit_event e = kit_wait_press(-1);
        if (kit_list_event(&list, e) || e.type != KIT_PRESS)
            continue;
        int at = list.selected;
        if (e.code == KIT_B) {
            if (may_leave()) {
                quitting = true;
                break;
            }
        } else if (e.code == KIT_X || (e.code == KIT_A && at == 0)) {
            if (ask_address())
                break;
        } else if (e.code == KIT_Y && page) {
            if (kit_confirm("REMOVE THIS PAGE?", strchr(kept->pdata[at - first], '\t') + 1, "REMOVE", "KEEP")) {
                g_ptr_array_remove_index(kept, (guint)(at - first));
                save_pages();
            }
        } else if (e.code == KIT_A && at == back)
            break;
        else if (e.code == KIT_A && page) {
            char *line = g_strdup(kept->pdata[at - first]);
            *strchr(line, '\t') = 0;
            go(line);
            g_free(line);
            break;
        } else if (e.code == KIT_A && at == down)
            show_downloads();
        else if (e.code == KIT_A && at == help)
            show_buttons();
    }
    rows_free(&rows);
}

/* ---- A field of the page ---- */

static void got_field(GObject *source, GAsyncResult *result, gpointer data)
{
    char *text = answer(source, result);
    *(char **)data = text ? text : g_strdup("");
}

static void type_into_page(void)
{
    char *about = NULL, text[4096] = "";
    ask(got_field, &about, "globalThis.bird?bird.field():''");
    while (!about)
        g_main_context_iteration(NULL, TRUE);
    queue_out = queue_in;
    char **part = g_strsplit(about, "\n", 4);
    bool known = g_strv_length(part) == 4;
    bool enter = known && !strcmp(part[0], "go");
    size_t most = known && atoi(part[1]) > 0 ? MIN((size_t)atoi(part[1]) + 1, sizeof text) : sizeof text;
    bool secret = webkit_input_method_context_get_input_purpose(WEBKIT_INPUT_METHOD_CONTEXT(typing)) == WEBKIT_INPUT_PURPOSE_PASSWORD;
    char *host = place(webkit_web_view_get_uri(view));
    /* A password screen always says who asks. */
    char *title = secret ? g_strdup_printf("PASSWORD FOR %s", host) : g_strdup(host);
    char *old = NULL;
    if (known) {
        old = g_strdup(part[3]);
        g_strlcpy(text, part[3], most);
        g_strdelimit(text, "\r\n", ' ');
    }
    panel_in();
    bool ok = kit_ask(title, known ? part[2] : "", text, most, secret ? KIT_SECRET : 0);
    panel_out();
    if (ok) {
        if (*text)
            g_signal_emit_by_name(typing, "committed", text);
        else if (old && *old)
            send_key(0xff08, 22);       /* nothing left: delete what field() selected */
        if (enter)
            send_key(0xff0d, 36);
    }
    explicit_bzero(text, sizeof text);
    g_free(title), g_free(host), g_free(about), g_free(old);
    g_strfreev(part);
}

/* ---- What a page asked for, one after the other ---- */

static void answer_page(void)
{
    if (due.type) {
        due.type = false;
        type_into_page();
    }
    if (due.menu) {
        WebKitOptionMenu *menu = g_steal_pointer(&due.menu);
        struct rows rows = {0};
        int item[64], n = (int)webkit_option_menu_get_n_items(menu);
        struct kit_list list = { .label = row_label, .value = row_value, .data = &rows };
        /* Long lists, such as countries, are read in pieces around the current one. */
        int now_ = 0;
        for (int i = 0; i < n; i++)
            if (webkit_option_menu_item_is_selected(webkit_option_menu_get_item(menu, (guint)i)))
                now_ = i;
        int from = n > 60 ? CLAMP(now_ - 30, 0, n - 60) : 0;
        bool done = false;
        panel_in();
        while (!done) {
            rows_free(&rows);
            if (from > 0)
                item[row_add(&rows, g_strdup("..."), NULL)] = -1;
            for (int i = from; i < n && i < from + 60; i++) {
                WebKitOptionMenuItem *it = webkit_option_menu_get_item(menu, (guint)i);
                bool group = webkit_option_menu_item_is_group_label(it);
                int at = row_add(&rows, g_strdup(webkit_option_menu_item_get_label(it)), g_strdup(group ? "-" : i == now_ ? "NOW" : ""));
                item[at] = group || !webkit_option_menu_item_is_enabled(it) ? -3 : i;
                if (i == now_)
                    list.selected = at;
            }
            if (from + 60 < n)
                item[row_add(&rows, g_strdup("..."), NULL)] = -2;
            list.count = rows.count;
            for (;;) {
                kit_page("CHOOSE ONE");
                if (rows.count)
                    kit_list_draw(&list);
                kit_help("A CHOOSE   B BACK");
                struct kit_event e = kit_wait_press(-1);
                if (e.type == KIT_PRESS && e.code == KIT_B) {
                    done = true;
                    break;
                }
                if (kit_list_event(&list, e) || e.type != KIT_PRESS || e.code != KIT_A || !rows.count)
                    continue;
                int at = item[list.selected];
                if (at >= 0) {
                    webkit_option_menu_activate_item(menu, (guint)at);
                    done = true;
                    break;
                }
                if (at > -3) {
                    from = CLAMP(from + (at == -1 ? -60 : 60), 0, MAX(n - 60, 0));
                    list.selected = list.top = 0;
                    break;
                }
            }
        }
        webkit_option_menu_close(menu);
        g_object_unref(menu);
        rows_free(&rows);
        panel_out();
    }
    if (due.dialog) {
        WebKitScriptDialog *dialog = g_steal_pointer(&due.dialog);
        const char *text = webkit_script_dialog_get_message(dialog);
        char *host = place(webkit_web_view_get_uri(view)), *title = g_strdup_printf("%s SAYS", host), reply[2048];
        panel_in();
        kit_page(title);
        switch (webkit_script_dialog_get_dialog_type(dialog)) {
        case WEBKIT_SCRIPT_DIALOG_ALERT:
            kit_message(title, text);
            break;
        case WEBKIT_SCRIPT_DIALOG_CONFIRM:
            webkit_script_dialog_confirm_set_confirmed(dialog, kit_confirm(title, text, "OK", "CANCEL"));
            break;
        case WEBKIT_SCRIPT_DIALOG_BEFORE_UNLOAD_CONFIRM:
            webkit_script_dialog_confirm_set_confirmed(dialog, kit_confirm("LEAVE THIS PAGE?", "What you typed there may be lost.", "LEAVE", "STAY"));
            break;
        case WEBKIT_SCRIPT_DIALOG_PROMPT:
            g_strlcpy(reply, webkit_script_dialog_prompt_get_default_text(dialog), sizeof reply);
            if (kit_ask(title, text, reply, sizeof reply, 0))
                webkit_script_dialog_prompt_set_text(dialog, reply);
            break;
        }
        webkit_script_dialog_close(dialog);
        webkit_script_dialog_unref(dialog);
        g_free(host), g_free(title);
        panel_out();
    }
    if (due.say) {
        char *title = g_steal_pointer(&due.title), *text = g_steal_pointer(&due.say);
        panel_in();
        kit_page("BROWSER");
        kit_message(title, text);
        g_free(title), g_free(text);
        panel_out();
    }
    if (due.crashed) {
        due.crashed = false;
        panel_in();
        kit_page("BROWSER");
        bool again = kit_confirm("THIS PAGE STOPPED", "It needed more memory than there is, or made a mistake. Everything else is fine.", "LOAD AGAIN", "YOUR PAGES");
        panel_out();
        if (again)
            webkit_web_view_reload(view);
        else
            asked = true;
    }
}

/* ---- Buttons while a page is up ---- */

static void change_size(int step)
{
    unsigned i = 0;
    while (i < G_N_ELEMENTS(sizes) - 1 && sizes[i] < zoom - .01)
        i++;
    if ((step < 0 && !i) || (step > 0 && i == G_N_ELEMENTS(sizes) - 1))
        return;
    zoom = sizes[i + (step > 0 ? 1 : -1)];
    drop_target();
    ask(NULL, NULL, "globalThis.bird&&bird.hold(%d,%d)", (int)px, (int)py);
    webkit_web_view_set_zoom_level(view, zoom);
    save_settings();
    char text[32];
    g_snprintf(text, sizeof text, kit_word("TEXT %d%%"), (int)(zoom * 100));
    toast(text);
    settle_in(200);
}

static void got_editing(GObject *source, GAsyncResult *result, gpointer data)
{
    (void)data;
    char *text = answer(source, result);
    if (text && *text && !focused && !in_panel)
        focused = due.type = true;
    g_free(text);
}

/* A press on a field that has the focus already: no focus event tells us. */
static gboolean field_again(gpointer data)
{
    (void)data;
    if (!focused && !in_panel)
        ask(got_editing, NULL, "globalThis.bird?bird.editing(%d,%d):''", (int)px, (int)py);
    return FALSE;
}

static void page_button(struct kit_event e)
{
    if (e.type == KIT_RELEASE) {
        if (e.code == KIT_A && held_a) {
            held_a = false;
            send_button(false);
            settle_in(180);
            g_timeout_add(120, field_again, NULL);
        }
        return;
    }
    if (e.code >= KIT_UP && e.code <= KIT_RIGHT) {
        jump(e.code);
        return;
    }
    if (e.code == KIT_L2 || e.code == KIT_R2) {
        scroll_by(e.code == KIT_R2 ? H * .85 : -H * .85);
        return;
    }
    if (e.type != KIT_PRESS)
        return;
    switch (e.code) {
    case KIT_A:
        focused = false;
        pressed_a = g_get_monotonic_time();
        if (target.w)
            send_move(target.x, target.y);
        leave_mark();
        held_a = true;
        send_button(true);
        break;
    case KIT_B:
        if (wanted) {
            g_free(wanted);
            wanted = NULL;
            asked = true;
        } else if (loading && webkit_web_view_is_loading(view) && webkit_web_view_get_estimated_load_progress(view) < .9) {
            webkit_web_view_stop_loading(view);
            toast("STOPPED");
        } else if (webkit_web_view_can_go_back(view))
            webkit_web_view_go_back(view);
        else
            asked = true;
        break;
    case KIT_X:
        panel_in();
        ask_address();
        panel_out();
        break;
    case KIT_Y:
        asked = true;
        break;
    case KIT_L1:
        change_size(-1);
        break;
    case KIT_R1:
        change_size(1);
        break;
    case KIT_START:
        panel_in();
        show_menu();
        panel_out();
        break;
    case KIT_SELECT:
        panel_in();
        show_buttons();
        panel_out();
        break;
    }
}

/* ---- The pad ---- */

static struct { int low, high; } range[ABS_CNT];
static int held;
static guint repeating;

static gboolean repeat(gpointer data)
{
    post(KIT_REPEAT, held);
    if (GPOINTER_TO_INT(data)) {
        repeating = g_timeout_add(80, repeat, NULL);
        return FALSE;
    }
    return TRUE;
}

static void press(int code, bool down)
{
    if (repeating && (!down || code != held)) {
        g_source_remove(repeating);
        repeating = 0;
    }
    post(down ? KIT_PRESS : KIT_RELEASE, code);
    if (down && (code <= KIT_B || code == KIT_L1 || code == KIT_R1 || code == KIT_L2 || code == KIT_R2 || code >= KIT_STICK_UP)) {
        held = code;
        repeating = g_timeout_add(300, repeat, GINT_TO_POINTER(1));
    }
}

/* In our own screens the left stick is a d-pad. */
static void stick_as_buttons(void)
{
    static int now_;
    int way = !in_panel ? 0 : sy < -.6 ? KIT_UP : sy > .6 ? KIT_DOWN : sx < -.6 ? KIT_LEFT : sx > .6 ? KIT_RIGHT : 0;
    if (way == now_ || (way == 0 && fabs(sx) > .4 && in_panel) || (way == 0 && fabs(sy) > .4 && in_panel))
        return;
    if (now_)
        press(now_, false);
    if (way)
        press(way, true);
    now_ = way;
}

static gboolean pad_ready(gint fd, GIOCondition condition, gpointer data)
{
    (void)condition, (void)data;
    struct input_event e[32];
    ssize_t n = read(fd, e, sizeof e);
    if (n <= 0)
        return n < 0 && errno == EAGAIN;
    for (int i = 0; i < n / (ssize_t)sizeof *e; i++) {
        if (e[i].type == EV_KEY && e[i].value != 2) {
            int code = kit_button_of(e[i].code);
            if (code && code != KIT_MENU)
                press(code, e[i].value);
        } else if (e[i].type == EV_ABS && e[i].code <= ABS_RZ && range[e[i].code].high > range[e[i].code].low) {
            int c = e[i].code;
            double v = 2. * (e[i].value - range[c].low) / (range[c].high - range[c].low) - 1;
            *(c == ABS_X ? &sx : c == ABS_Y ? &sy : c == ABS_RX ? &rx : c == ABS_RY ? &ry : &(double){0}) = v;
        }
    }
    stick_as_buttons();
    if (!in_panel && !moving && (hypot(sx, sy) > .16 || hypot(rx, ry) > .16)) {
        moving = g_timeout_add(16, sticks, NULL);
        sticks(NULL);
    }
    return TRUE;
}

static void open_pad(void)
{
    int fd = atoi(g_getenv("BROWSER_PAD") ? g_getenv("BROWSER_PAD") : "-1");
    if (fd < 0)
        return;
    int codes[] = { ABS_X, ABS_Y, ABS_RX, ABS_RY };
    for (int i = 0; i < 4; i++) {
        struct input_absinfo info;
        if (ioctl(fd, EVIOCGABS(codes[i]), &info) >= 0)
            range[codes[i]].low = info.minimum, range[codes[i]].high = info.maximum;
        else
            range[codes[i]].low = -32768, range[codes[i]].high = 32767;
    }
    g_unix_fd_add_full(G_PRIORITY_HIGH, fd, G_IO_IN, pad_ready, NULL, NULL);
}

/* ---- Start ---- */

static void global(void *data, struct wl_registry *registry, uint32_t name, const char *interface, uint32_t version)
{
    (void)data, (void)version;
    if (!strcmp(interface, wl_subcompositor_interface.name))
        subcompositor = wl_registry_bind(registry, name, &wl_subcompositor_interface, 1);
}
static void global_gone(void *data, struct wl_registry *registry, uint32_t name) { (void)data, (void)registry, (void)name; }
static const struct wl_registry_listener on_registry = { global, global_gone };

static void open_screen(void)
{
    GError *error = NULL;
    display = wpe_display_wayland_new();
    if (!wpe_display_connect(display, &error))
        g_error("no screen: %s", error->message);
    wpe_display_set_primary(display);
    wpe_settings_set_boolean(wpe_display_get_settings(display), WPE_SETTING_CREATE_VIEWS_WITH_A_TOPLEVEL, FALSE,
        WPE_SETTINGS_SOURCE_APPLICATION, NULL);
    struct wl_display *wl = wpe_display_wayland_get_wl_display(WPE_DISPLAY_WAYLAND(display));
    wl_registry_add_listener(wl_display_get_registry(wl), &on_registry, NULL);
    toplevel = wpe_display_create_toplevel(display, 1);
    wpe_toplevel_fullscreen(toplevel);
    below = wpe_toplevel_wayland_get_wl_surface(WPE_TOPLEVEL_WAYLAND(toplevel));
    wl_display_roundtrip(wl), wl_display_roundtrip(wl);
    if (!subcompositor)
        g_error("no layers");
    /* Something must lie under our own layers until the first page is drawn. */
    struct pixels *p = pixels(W, H, false);
    for (int i = 0; i < W * H; i++)
        p->at[i] = KIT_BACK;
    wl_surface_attach(below, p->buffer, 0, 0);
    wl_surface_damage(below, 0, 0, W, H);
    wl_surface_commit(below);
    layer_open(&bar), layer_open(&note), layer_open(&ring), layer_open(&arrow), layer_open(&panel);
}

static void remove_tree(const char *path)
{
    GFile *folder = g_file_new_for_path(path);
    GFileEnumerator *list = g_file_enumerate_children(folder, "standard::name,standard::type", G_FILE_QUERY_INFO_NOFOLLOW_SYMLINKS, NULL, NULL);
    GFileInfo *info;
    while (list && (info = g_file_enumerator_next_file(list, NULL, NULL))) {
        char *child = g_build_filename(path, g_file_info_get_name(info), NULL);
        if (g_file_info_get_file_type(info) == G_FILE_TYPE_DIRECTORY)
            remove_tree(child);
        else
            unlink(child);
        g_free(child);
        g_object_unref(info);
    }
    g_clear_object(&list);
    g_object_unref(folder);
    rmdir(path);
}

static WebKitMemoryPressureSettings *memory(guint mb)
{
    WebKitMemoryPressureSettings *m = webkit_memory_pressure_settings_new();
    webkit_memory_pressure_settings_set_memory_limit(m, mb);
    webkit_memory_pressure_settings_set_conservative_threshold(m, .45);
    webkit_memory_pressure_settings_set_strict_threshold(m, .65);
    webkit_memory_pressure_settings_set_kill_threshold(m, 1.);
    webkit_memory_pressure_settings_set_poll_interval(m, 5);
    return m;
}

static void open_web(void)
{
    char *data = g_build_filename(g_getenv("HOME"), "signed-in", NULL), *cache = g_build_filename(g_getenv("HOME"), "cache", NULL);
    /* Together with this process and WebKit's network one the browser stays inside 1 GB. */
    WebKitMemoryPressureSettings *small = memory(200), *big = memory(700);
    webkit_network_session_set_memory_pressure_settings(small);
    WebKitWebContext *context = g_object_new(WEBKIT_TYPE_WEB_CONTEXT, "memory-pressure-settings", big, NULL);
    webkit_memory_pressure_settings_free(small), webkit_memory_pressure_settings_free(big);
    webkit_web_context_set_cache_model(context, WEBKIT_CACHE_MODEL_DOCUMENT_BROWSER);

    if (keep) {
        session = webkit_network_session_new(data, cache);
        WebKitCookieManager *cookies = webkit_network_session_get_cookie_manager(session);
        char *file = g_build_filename(data, "cookies", NULL);
        g_mkdir_with_parents(data, 0700);
        webkit_cookie_manager_set_persistent_storage(cookies, file, WEBKIT_COOKIE_PERSISTENT_STORAGE_SQLITE);
        g_free(file);
    } else {
        remove_tree(data), remove_tree(cache);
        session = webkit_network_session_new_ephemeral();
    }
    webkit_cookie_manager_set_accept_policy(webkit_network_session_get_cookie_manager(session), WEBKIT_COOKIE_POLICY_ACCEPT_NO_THIRD_PARTY);
    webkit_network_session_set_itp_enabled(session, TRUE);
#ifdef BROWSER_TEST
    if (g_getenv("BROWSER_TEST") && *g_getenv("BROWSER_TEST")) {
        const char *not[] = { "127.0.0.1", "localhost", NULL };
        WebKitNetworkProxySettings *proxy = webkit_network_proxy_settings_new(g_getenv("BROWSER_TEST"), not);
        webkit_network_session_set_proxy_settings(session, WEBKIT_NETWORK_PROXY_MODE_CUSTOM, proxy);
    }
#endif
    g_signal_connect(session, "download-started", G_CALLBACK(on_download), NULL);

    WebKitSettings *settings = webkit_settings_new();
    g_object_set(settings, "enable-webgl", FALSE, "enable-webaudio", FALSE, "enable-media", FALSE, "enable-media-stream", FALSE,
        "enable-smooth-scrolling", FALSE, "enable-page-cache", TRUE,
        "javascript-can-open-windows-automatically", FALSE,
        "javascript-can-access-clipboard", FALSE, "enable-javascript-markup", scripts, NULL);

    content = webkit_user_content_manager_new();
    WebKitUserScript *script = webkit_user_script_new_for_world(page_js, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
        WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, WORLD, NULL, NULL);
    webkit_user_content_manager_add_script(content, script);
    webkit_user_script_unref(script);

    view = g_object_ref_sink(g_object_new(WEBKIT_TYPE_WEB_VIEW, "web-context", context, "network-session", session, "settings", settings,
        "user-content-manager", content, "display", display, "zoom-level", zoom, NULL));
    wpe = webkit_web_view_get_wpe_view(view);
    wpe_view_set_toplevel(wpe, toplevel);
    typing = g_object_new(typing_get_type(), NULL);
    webkit_web_view_set_input_method_context(view, WEBKIT_INPUT_METHOD_CONTEXT(typing));
    webkit_web_view_set_zoom_level(view, zoom);

    g_signal_connect(view, "load-changed", G_CALLBACK(on_load), NULL);
    g_signal_connect(view, "notify::estimated-load-progress", G_CALLBACK(on_progress), NULL);
    g_signal_connect(view, "load-failed", G_CALLBACK(on_failed), NULL);
    g_signal_connect(view, "load-failed-with-tls-errors", G_CALLBACK(on_tls), NULL);
    g_signal_connect(view, "decide-policy", G_CALLBACK(on_policy), NULL);
    g_signal_connect(view, "create", G_CALLBACK(on_window), NULL);
    g_signal_connect(view, "show-option-menu", G_CALLBACK(on_menu), NULL);
    g_signal_connect(view, "script-dialog", G_CALLBACK(on_dialog), NULL);
    g_signal_connect(view, "permission-request", G_CALLBACK(on_permission), NULL);
    g_signal_connect(view, "run-file-chooser", G_CALLBACK(on_chooser), NULL);
    g_signal_connect(view, "context-menu", G_CALLBACK(on_context), NULL);
    g_signal_connect(view, "web-process-terminated", G_CALLBACK(on_crash), NULL);

    char *store = g_build_filename(g_getenv("HOME"), "block", NULL);
    WebKitUserContentFilterStore *filters = webkit_user_content_filter_store_new(store);
    webkit_user_content_filter_store_load(filters, BLOCK_VERSION, NULL, filter_ready, NULL);
    g_free(store), g_free(data), g_free(cache);
}

static gboolean web_first(gpointer data)
{
    open_web();
    wpe_view_focus_in(wpe);
    if (*(char *)data)
        go(data);
    else        /* so the first real page finds its process running */
        webkit_web_view_load_uri(view, "about:blank");
    post(KIT_POSTED, 0);
    return FALSE;
}

int main(int argc, char **argv)
{
    const char *first = argc > 1 ? argv[1] : "";
    umask(077);
    load_settings();
    load_pages();
    loads = g_ptr_array_new();
    open_screen();
    open_pad();
    kit_open_inside(kit_waits, NULL);
    int fd = atoi(g_getenv("BROWSER_NET") ? g_getenv("BROWSER_NET") : "-1");
    awake = atoi(g_getenv("BROWSER_AWAKE") ? g_getenv("BROWSER_AWAKE") : "-1");
    if (fd >= 0)
        g_unix_fd_add(fd, G_IO_IN, net_said, NULL);
    else
        net = NET_READY;

    /* The first picture before the engine: the start screen is readable while WebKit loads. */
    in_panel = true;
    kit_page("BROWSER");
    kit_status("STARTING...");
    put_panel();
    web_first((gpointer)first);
    sweep();
    asked = !*first;
    if (!asked)
        panel_out();

    while (!quitting) {
        if (asked) {
            asked = false;
            panel_in();
            show_home();
            panel_out();
            continue;
        }
        answer_page();
        if (asked || quitting)
            continue;
        if (queue_in != queue_out)
            page_button(queue[queue_out++ % 32]);
        else
            g_main_context_iteration(NULL, TRUE);
    }
    /* Everything worth keeping was written when it changed. The jail's end takes the rest along. */
    if (running())
        sweep();
    _exit(0);
}
