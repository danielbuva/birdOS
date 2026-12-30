/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Settings > Network > Bluetooth as a page of the menu (docs/BLUETOOTH.md#the-screen).
 * Part of bird-bluetooth.c: the same rows, presses and steps as its screen, but the
 * menu draws them and says what was pressed (launcher/bird-page.h). */
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/socket.h>
#include <sys/un.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define rectangle(x, y, w, h, color) ((void)(x), (void)(y), (void)(color))
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "bird-label.h"
#include "bird-words.h"
#include "bird-page-out.h"
#pragma GCC diagnostic pop
#undef rectangle

#define PAGE_LOOK_MS 10000      /* how often it looks whether the menu is still there */

static bool paged;
static struct page_out page_now, page_sent;

static socklen_t page_address(struct sockaddr_un *address, const char *name)
{
    memset(address, 0, sizeof(*address));
    address->sun_family = AF_UNIX;
    memcpy(address->sun_path + 1, name, strlen(name));
    return (socklen_t)(offsetof(struct sockaddr_un, sun_path) + 1 + strlen(name));
}

/* False: the menu has gone. NULL only asks. */
static bool page_tell(const char *text)
{
    struct sockaddr_un to;
    socklen_t size = page_address(&to, PAGE_OUT_MENU);
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    bool there = fd < 0 || !connect(fd, (struct sockaddr *)&to, size);
    if (there && text && fd >= 0 && send(fd, text, strlen(text), 0) < 0)
        there = errno == EAGAIN;
    if (fd >= 0)
        close(fd);
    return there;
}

static int page_listen(void)
{
    struct sockaddr_un own;
    socklen_t size = page_address(&own, PAGE_OUT_SOCKET "bluetooth");
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd >= 0 && bind(fd, (struct sockaddr *)&own, size)) {
        close(fd);
        return -1;
    }
    return fd;
}

/* The person's language, as the app kit finds it (docs/LANGUAGES.md). */
static void page_words(void)
{
    char code[8] = "", path[96];
    FILE *f = fopen(PAGE_STATE "language", "re");
    char *file;
    long size;
    if (!f)
        return;
    if (!fgets(code, sizeof(code), f))
        *code = 0;
    fclose(f);
    code[strcspn(code, "\r\n ")] = 0;
    if (!*code || strpbrk(code, "/."))
        return;
    snprintf(path, sizeof(path), PAGE_LANGUAGES "%s.birdlang", code);
    if (!(f = fopen(path, "re")))
        return;
    if (!fseek(f, 0, SEEK_END) && (size = ftell(f)) > 0 && size < 1 << 20 && !fseek(f, 0, SEEK_SET) &&
        (file = malloc((size_t)size + 1))) {
        size = (long)fread(file, 1, (size_t)size, f);
        file[size] = 0;
        words_file(file, size);
    }
    fclose(f);
}

static void page_send(void)
{
    int fd;
    bool ok;
    if (page_left ||           /* the file is the next page's now */
        (page_now.length == page_sent.length && !memcmp(page_now.text, page_sent.text, page_now.length)))
        return;
    fd = open(PAGE_OUT_TEMP, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    ok = write(fd, page_now.text, page_now.length) == (ssize_t)page_now.length;
    if (close(fd) || !ok || rename(PAGE_OUT_TEMP, PAGE_OUT_FILE))
        return;
    page_sent = page_now;
    page_tell("Page");
}

/* Compose the display data independently of its transport. */
static void page_compose(void)
{
    build();
    page_out_start(&page_now, "bluetooth", busy ? "b" : "", status);
    for (int i = 0; i < row_count; i++) {
        const struct bird_row *row = &rows[i];
        const struct bird_device *d = row->kind == BIRD_ROW_DEVICE ? &devices[row->device] : NULL;
        int flags = i == selected ? PAGE_SELECT : 0;
        if (row->kind == BIRD_ROW_SWITCH) {
            page_out_row(&page_now, flags | PAGE_CHANGES, 0, "s", "BLUETOOTH", 1, screen_on ? "ON" : "OFF",
                         busy ? NULL : screen_on ? "TURN OFF" : "TURN ON", NULL, NULL);
        } else if (row->kind == BIRD_ROW_NOTE) {
            page_out_lines(&page_now, "PUT A CONTROLLER IN PAIRING MODE");
        } else if (!d) {
            page_out_row(&page_now, PAGE_HEADING, 0, "",
                         row->kind == BIRD_ROW_KNOWN ? "KNOWN DEVICES" : "OTHER DEVICES", 0,
                         row->kind == BIRD_ROW_OTHER && searching ? "SEARCHING..." : NULL, NULL, NULL, NULL);
        } else {
            bool trying = !strcasecmp(connecting, d->address), sure = !strcasecmp(armed, d->address);
            page_out_row(&page_now, flags | PAGE_SMALL, 0, d->address, d->name[0] ? d->name : d->address, 1,
                         trying ? "CONNECTING..." : d->paired && d->connected ? "CONNECTED" : NULL,
                         busy ? NULL : !d->paired ? "PAIR" : d->connected ? "DISCONNECT" : "CONNECT",
                         busy || !d->paired ? NULL : "FORGET", sure ? "PRESS X AGAIN TO FORGET IT" : NULL);
        }
    }
}

static void page_draw(void)
{
    page_compose();
    page_send();
    changed = false;
}

/* One press as the pad's own code, with the highlight on its row; -1: nothing waits,
 * 0: nothing to do. */
static int page_key(void)
{
    char text[32];
    ssize_t n = recv(screen_input, text, sizeof(text) - 1, 0);
    if (n <= 0)
        return -1;
    text[n] = 0;
    if (text[0] == 'Q' || text[0] == 'B') {
        /* Leaving also ends the step that runs. */
        page_left |= text[0] == 'Q';
        return BTN_SOUTH;
    }
    build();
    for (int i = 0; i < row_count; i++)
        if (rows[i].kind == BIRD_ROW_DEVICE ? !strcasecmp(devices[rows[i].device].address, text + 1)
                                            : rows[i].kind == BIRD_ROW_SWITCH && !strcmp(text + 1, "s")) {
            selected = i;
            hold();
            return text[0] == 'X' ? BTN_NORTH : BTN_EAST;
        }
    return 0;
}
