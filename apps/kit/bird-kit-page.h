/* The kit on a page of the menu itself (docs/MENU.md, Pages with a program behind
 * them): a screen's text, list and help become rows that the menu draws, and presses
 * on them come back as the kit's events. Part of bird-kit.c, only in a program built
 * with -DKIT_PAGE: nobody else carries it. What is drawn by the pixel does not show. */
#include <sys/socket.h>
#include <sys/un.h>
#include "../../launcher/bird-page-out.h"

#define KIT_PAGE_LOOK_MS 10000  /* how often it looks whether the menu is still there */

static struct {
    const char *name;
    int fd, items, pressed;
    char box;                   /* a question's own letter, 0 for the page */
    bool back;
    struct kit_list *list;
    const char *(*word)(int row, bool x);
    char status[128], help[128];
    struct { int flags; char text[320], value[32]; } item[12];  /* flags -1: text */
} on_page;
static struct page_out page_now, page_sent;
static bool page_gone;          /* the menu left it: the file is the next page's now */

static void page_address(struct sockaddr_un *address, socklen_t *size, const char *name)
{
    memset(address, 0, sizeof(*address));
    address->sun_family = AF_UNIX;
    memcpy(address->sun_path + 1, name, strlen(name));
    *size = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + 1 + strlen(name));
}

/* False: the menu has gone. NULL only asks. */
static bool page_tell(const char *text)
{
    struct sockaddr_un to;
    socklen_t size;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    page_address(&to, &size, PAGE_OUT_MENU);
    bool there = fd < 0 || !connect(fd, (struct sockaddr *)&to, size);
    if (there && text && fd >= 0 && send(fd, text, strlen(text), 0) < 0)
        there = errno == EAGAIN;
    if (fd >= 0)
        close(fd);
    return there;
}

static void page_send(void)
{
    const char *path = getenv("KIT_PAGE_FILE") ? getenv("KIT_PAGE_FILE") : PAGE_OUT_FILE;
    char temp[256];
    if (page_gone || (page_now.length == page_sent.length && !memcmp(page_now.text, page_sent.text, page_now.length)))
        return;
    snprintf(temp, sizeof(temp), "%s.new", path);
    int fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    bool ok = write(fd, page_now.text, page_now.length) == (ssize_t)page_now.length;
    if (close(fd) || !ok || rename(temp, path))
        return;
    page_sent = page_now;
    page_tell("Page");
}

/* "A CHOOSE   X CHANGE   B BACK": what is said of one button. */
static const char *page_word(char button, char *out, size_t size)
{
    const char *at = on_page.help;
    *out = 0;
    while (*at) {
        size_t length = strcspn(at, " ");
        const char *word = at + length + (at[length] == ' '), *end = strstr(word, "  ");
        size_t said = end ? (size_t)(end - word) : strlen(word);
        if (length == 1 && *at == button) {
            snprintf(out, size, "%.*s", (int)said, word);
            break;
        }
        at = word + said;
        while (*at == ' ')
            at++;
    }
    return out;
}

/* The page as it stands. Called before each wait. */
static void page_show(void)
{
    char a[32], x[32], id[16];
    struct kit_list *l = on_page.list;
    page_word('A', a, sizeof(a));
    page_word('X', x, sizeof(x));
    page_out_start(&page_now, on_page.name, on_page.back || on_page.box ? "b" : "", on_page.status);
    for (int i = 0; i < on_page.items; i++) {
        int flags = on_page.item[i].flags;
        snprintf(id, sizeof(id), "c%d", i);
        if (flags < 0)
            page_out_lines(&page_now, on_page.item[i].text);
        else
            page_out_row(&page_now, flags & ~KIT_ROW_SHOWS, 0, id, on_page.item[i].text, 0, on_page.item[i].value,
                         flags & KIT_ROW_SHOWS ? 0 : flags & PAGE_CHANGES ? "CHANGE" : a, 0, 0);
    }
    for (int i = 0; l && i < l->count; i++) {
        const char *value = l->value ? l->value(l->data, i) : NULL;
        char copy[64];              /* label() may reuse value()'s buffer */
        snprintf(copy, sizeof(copy), "%s", value ? value : "");
        /* A question's rows are not the page's: the highlight begins anew on them. */
        snprintf(id, sizeof(id), "%c%d", on_page.box ? on_page.box : 'l', i);
        page_out_row(&page_now, PAGE_SMALL | (i == l->selected ? PAGE_SELECT : 0), 0, id,
                     l->label(l->data, i), 0, copy, on_page.word ? on_page.word(i, false) : a,
                     on_page.word ? on_page.word(i, true) : x, 0);
    }
    page_send();
}

static void page_clear(void)
{
    on_page.items = 0;
    on_page.list = NULL;
    on_page.word = NULL;
    on_page.status[0] = on_page.help[0] = 0;
}

static void page_item_add(int flags, const char *text, const char *value)
{
    if (on_page.items == (int)(sizeof(on_page.item) / sizeof(on_page.item[0])))
        return;
    on_page.item[on_page.items].flags = flags;
    snprintf(on_page.item[on_page.items].text, sizeof(on_page.item[0].text), "%s", text);
    snprintf(on_page.item[on_page.items++].value, sizeof(on_page.item[0].value), "%s", value ? value : "");
}

static void page_text(const char *text)
{
    page_item_add(-1, text, NULL);
}

static void page_line(int which, const char *text)
{
    if (paged)
        snprintf(which ? on_page.help : on_page.status, sizeof(on_page.help), "%s", text ? text : "");
}

static void page_list(struct kit_list *list)
{
    on_page.list = list;
}

static struct kit_event page_wait(int limit_ms)
{
    int64_t end = limit_ms < 0 ? INT64_MAX : kit_now() + limit_ms;
    page_show();
    for (;;) {
        struct pollfd files[33] = { { .fd = on_page.fd, .events = POLLIN } };
        int extra = watched_count > 32 ? 32 : watched_count;
        int64_t left = end == INT64_MAX ? KIT_PAGE_LOOK_MS : end - kit_now();
        char text[32];
        if (quit)
            return (struct kit_event){ KIT_QUIT, 0 };
        if (posted) {
            posted = 0;
            return (struct kit_event){ KIT_POSTED, 0 };
        }
        for (int i = 0; i < extra; i++)
            files[1 + i] = watched[i];
        int ready = poll(files, (nfds_t)(1 + extra), left < 0 ? 0 : left > KIT_PAGE_LOOK_MS ? KIT_PAGE_LOOK_MS : (int)left);
        if (ready < 0 && errno != EINTR)
            quit = 1;
        if (!ready && kit_now() >= end)
            return (struct kit_event){ KIT_TIME, 0 };
        if (!ready && !page_tell(NULL))
            quit = 1;
        if (ready <= 0)
            continue;
        for (int i = 0; i < extra; i++)
            watched[i].revents = files[1 + i].revents;
        if (extra && ready > !!files[0].revents) {
            watched_ready(watched_data);
            page_show();
        }
        if (!files[0].revents)
            continue;
        ssize_t n = recv(on_page.fd, text, sizeof(text) - 1, 0);
        if (n <= 0)
            continue;
        text[n] = 0;
        int row = n > 2 ? atoi(text + 2) : 0;
        on_page.pressed = text[1] == 'c' ? row : -1;
        if (text[1] && text[1] != 'c' && on_page.list && row >= 0 && row < on_page.list->count)
            on_page.list->selected = row;
        switch (text[0]) {
        case 'Q': quit = 1, page_gone = true; break;
        case 'A': return (struct kit_event){ KIT_PRESS, KIT_A };
        case 'B': return (struct kit_event){ KIT_PRESS, KIT_B };
        case 'X': return (struct kit_event){ KIT_PRESS, KIT_X };
        case '<': return (struct kit_event){ KIT_PRESS, KIT_LEFT };
        case '>': return (struct kit_event){ KIT_PRESS, KIT_RIGHT };
        }
    }
}

static const char *page_item(void *data, int row)
{
    return ((const char *const *)data)[row];
}

/* A question as rows of its own; the page under it comes back. -1: B. */
static int page_box_rows(const char *title, const char *text, const char *note, struct kit_list *list,
                         const char *help)
{
    static __typeof__(on_page) kept[3];
    static int depth, asked;
    struct kit_event e;
    if (depth == 3)
        return -1;
    kept[depth++] = on_page;
    page_clear();
    on_page.box = (char)('A' + asked++ % 26);
    if (title)
        page_text(title);
    if (text)
        page_text(text);
    if (note)
        page_line(0, note);
    snprintf(on_page.help, sizeof(on_page.help), "%s", help);
    on_page.list = list;
    do
        e = page_wait(-1);
    while (e.type != KIT_QUIT && !(e.type == KIT_PRESS && (e.code == KIT_A || e.code == KIT_B)));
    int fd = on_page.fd;
    on_page = kept[--depth];
    on_page.fd = fd;
    return e.type == KIT_PRESS && e.code == KIT_A ? list->selected : -1;
}

static int page_box(const char *title, const char *text, const char *const *items, int count, int first)
{
    struct kit_list list = { .count = count, .label = page_item, .data = (void *)items, .selected = first };
    return page_box_rows(title, text, NULL, &list, "A CHOOSE");
}

bool kit_open_page(const char *name)
{
    struct sigaction action = { .sa_handler = on_signal };
    struct sockaddr_un own;
    socklen_t size;
    char to[40];
    snprintf(to, sizeof(to), PAGE_OUT_SOCKET "%s", name);
    page_address(&own, &size, to);
    on_page.name = name;
    on_page.fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (on_page.fd < 0 || bind(on_page.fd, (struct sockaddr *)&own, size))
        return false;
    words_start();
    sigaction(SIGTERM, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    return paged = true;
}

bool kit_is_page(void)
{
    return paged;
}

void kit_page_back(bool own)
{
    on_page.back = own;
}

void kit_page_row(int flags, const char *label, const char *value)
{
    if (paged)
        page_item_add(flags, label, value);
}

void kit_page_words(const char *(*word)(int row, bool x))
{
    on_page.word = word;
}

int kit_page_pressed(void)
{
    return on_page.pressed;
}

/* The menu makes way for this program's own screen, or for a game it asked for. */
void kit_page_leave(void)
{
    if (!paged)
        return;
    page_out_start(&page_now, on_page.name, "e", 0);
    page_send();
}

/* Nothing more to show: the menu goes back to where the page was opened. */
void kit_page_done(void)
{
    if (!paged)
        return;
    page_out_start(&page_now, on_page.name, "q", 0);
    page_send();
}
