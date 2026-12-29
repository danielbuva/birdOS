/* SPDX-License-Identifier: GPL-2.0-or-later
 * Screen colours: the rows a person changes (README.md). Each change shows at once. */
#include "../kit/bird-kit.h"
#include "colour.h"

static struct screen screen;
static struct kit_list list;
static volatile uint32_t *regs;
static bool refused, unread;

static const char *label(void *data, int row)
{
    (void)data;
    return setting_title[row];
}

static const char *value(void *data, int row)
{
    (void)data;
    return setting_label[row][screen.value[row]];
}

static void show(void)
{
    int m[9];
    if (!regs) {
        refused = true;
        return;
    }
    /* A fixed color needs no clock or time zone file. */
    bool scheduled = screen.value[NIGHT] && screen.value[WHEN];
    screen_matrix(&screen, scheduled && screen_evening(), m);
    refused = !screen_write(regs, m);
}

/* The settings, and the file that has birdOS set them again after a start. */
static bool save(void)
{
    char path[512], temp[520];
    if (unread)
        return false;
    screen_path(path, sizeof(path), "screen");
    snprintf(temp, sizeof(temp), "%s.new", path);
    FILE *f = fopen(temp, "w");
    if (!f)
        return false;
    for (int i = 0; i < SETTINGS; i++)
        fprintf(f, "%s=%d\n", setting_key[i], screen.value[i]);
    bool ok = !fflush(f) && !fsync(fileno(f));
    ok = !fclose(f) && ok && !rename(temp, path);
    screen_path(path, sizeof(path), "on");
    if (screen_plain(&screen))
        unlink(path);
    else if (ok) {
        int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        ok = fd >= 0;
        if (ok)
            close(fd);
    }
    return ok;
}

static void draw(const char *status)
{
    kit_page("SCREEN COLORS");
    kit_list_draw(&list);
    if (refused || status)
        kit_status(refused ? "THIS SCREEN CAN'T CHANGE ITS COLORS" : status);
    kit_help("A CHANGE   Y RESET   B BACK");
}

int main(void)
{
    if (!kit_open(0))
        return 1;
    unread = !screen_load(&screen);
    regs = screen_open();
    show();
    list = (struct kit_list){.count = SETTINGS, .label = label, .value = value};
    draw(NULL);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        const char *status = NULL;
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        int row = list.selected, step = 0;
        if (e.type == KIT_PRESS && (e.code == KIT_A || e.code == KIT_RIGHT))
            step = 1;
        else if (e.type == KIT_PRESS && e.code == KIT_LEFT)
            step = setting_count[row] - 1;
        else if (e.type == KIT_PRESS && e.code == KIT_Y)
            memset(&screen, 0, sizeof(screen));
        else {
            kit_list_event(&list, e);
            continue;
        }
        screen.value[row] = (screen.value[row] + step) % setting_count[row];
        show();
        if (!save())
            status = "SETTING NOT SAVED";
        draw(status);
    }
    kit_close();
    return 0;
}
