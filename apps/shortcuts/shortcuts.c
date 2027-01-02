/* SPDX-License-Identifier: GPL-2.0-or-later
 * Which buttons do what beside a game (README.md). One screen and one small file,
 * read by tools/system/bird-session.h when a game starts. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "../kit/bird-kit.h"
#include "../kit/bird-read.h"
#include "../kit/bird-write.h"

#define WAIT_MS 5000

static const struct { const char *word, *label; int usual; } action[] = {
    {"hold", "HOTKEY BUTTON", KIT_SELECT},
    {"save", "SAVE STATE", KIT_R1},
    {"load", "LOAD STATE", KIT_L1},
    {"menu", "GAME MENU", KIT_X},
    {"fps", "SHOW FPS", KIT_Y},
    {"fast", "TOGGLE FAST FORWARD", KIT_R2},
    {"fast-held", "HOLD TO FAST FORWARD", 0},
    {"rewind", "REWIND", KIT_L2},
    {"picture", "SCREENSHOT", 0},
    {"next-slot", "NEXT SAVE SLOT", 0},
    {"last-slot", "PREVIOUS SAVE SLOT", 0},
};
#define ACTIONS (int)(sizeof(action) / sizeof(*action))
/* START always ends a game, and Menu belongs to brightness. */
#define SHORTCUT_BUTTONS(X) \
    X("select", "SELECT", KIT_SELECT) X("l1", "L1", KIT_L1) X("r1", "R1", KIT_R1) \
    X("l2", "L2", KIT_L2) X("r2", "R2", KIT_R2) X("l3", "L3", KIT_L3) X("r3", "R3", KIT_R3) \
    X("a", "A", KIT_A) X("b", "B", KIT_B) X("x", "X", KIT_X) X("y", "Y", KIT_Y) \
    X("up", "UP", KIT_UP) X("down", "DOWN", KIT_DOWN) X("left", "LEFT", KIT_LEFT) X("right", "RIGHT", KIT_RIGHT)
#define SHORTCUT_BUTTON(word, label, code) {word, label, code},
static const struct { const char *word, *label; int code; } button[] = {
    SHORTCUT_BUTTONS(SHORTCUT_BUTTON)
};
#undef SHORTCUT_BUTTON
/* Rendering has only codes from the accepted button table. Index those
 * directly; the persisted list and its ordering remain unchanged. */
#define SHORTCUT_BUTTON(word, label, code) PAD_##code,
enum { SHORTCUT_BUTTONS(SHORTCUT_BUTTON) };
#undef SHORTCUT_BUTTON
#define SHORTCUT_BUTTON(word, label, code) [code] = PAD_##code,
static const unsigned char label_pad[KIT_BUTTONS] = {
    SHORTCUT_BUTTONS(SHORTCUT_BUTTON)
};
#undef SHORTCUT_BUTTON
#undef SHORTCUT_BUTTONS
#define PADS (int)(sizeof(button) / sizeof(*button))

static int chosen[ACTIONS]; /* a kit_button, 0: none */
static char path[512];
static bool odd;            /* the file is there, and not all of it was understood */
#define SHORTCUT_SCALE (KIT_W < 720 ? 2 : 0)
static struct kit_list list;

static int pad_of(int code)
{
    int i = 0;
    while (i < PADS && button[i].code != code)
        i++;
    return i;
}

static void usual(void)
{
    for (int i = 0; i < ACTIONS; i++)
        chosen[i] = action[i].usual;
}

static bool is_usual(void)
{
    for (int i = 0; i < ACTIONS; i++)
        if (chosen[i] != action[i].usual)
            return false;
    return true;
}

/* The same rules as the reader: anything odd means the usual buttons. */
static void load(void)
{
    char line[32], what[16], pad[8], more;
    int set[ACTIONS] = {0};
    bool fine = false;
    usual();
    FILE *file = bird_read(path);
    if (!file && errno != ENOENT)
        exit(1);                /* Keep an unreadable choice intact. */
    if (!file)
        return;
    while (fgets(line, sizeof(line), file)) {
        int a = 0, b = 0;
        odd |= !strchr(line, '\n');
        if (sscanf(line, "%15s %7s %c", what, pad, &more) != 2)
            goto out;
        while (a < ACTIONS && strcmp(what, action[a].word))
            a++;
        while (b < PADS && strcmp(pad, button[b].word))
            b++;
        if (a == ACTIONS || b == PADS || set[a])
            goto out;
        for (int i = 0; i < ACTIONS; i++)
            if (set[i] == button[b].code)
                goto out;
        set[a] = button[b].code;
    }
    if (set[0])
        memcpy(chosen, set, sizeof(set));
    fine = set[0];
out:
    if (ferror(file))
        exit(1);
    fclose(file);
    odd |= !fine;
}

/* Whole file, then rename, as the menu saves its settings. */
static bool save(void)
{
    char *slash = strrchr(path, '/');
    int folder;
    bool ok = true;
    if (odd && !bird_keep_damaged(path))
        return false;
    odd = false;
    if (is_usual()) {
        ok = !unlink(path) || errno == ENOENT;
    } else {
        char temp[sizeof(path) + 4];
        snprintf(temp, sizeof(temp), "%s.tmp", path);
        int fd = bird_output(temp, O_TRUNC, 0644);
        if (fd < 0)
            return false;
        for (int i = 0; i < ACTIONS; i++)
            if (chosen[i])
                ok &= dprintf(fd, "%s %s\n", action[i].word, button[pad_of(chosen[i])].word) > 0;
        ok &= !fsync(fd);
        ok &= !close(fd);
        if (!ok || rename(temp, path)) {
            unlink(temp);
            return false;
        }
    }
    *slash = 0;
    folder = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    *slash = '/';
    if (folder >= 0) {
        fsync(folder);
        close(folder);
    }
    return ok;
}

static const char *label(void *data, int row)
{
    (void)data;
    return action[row].label;
}

static const char *value(void *data, int row)
{
    static char text[24];
    (void)data;
    if (!chosen[row])
        return "NONE";
    if (!row)
        return button[label_pad[chosen[0]]].label;
    const char *hold = button[label_pad[chosen[0]]].label;
    const char *pad = button[label_pad[chosen[row]]].label;
    size_t left = strlen(hold), right = strlen(pad);
    /* Fixed button labels fit comfortably. Keep the prior truncation
     * if a future label does not, without formatting every usual row. */
    if (left + right + 4U > sizeof(text))
        snprintf(text, sizeof(text), "%s + %s", hold, pad);
    else {
        memcpy(text, hold, left);
        memcpy(text + left, " + ", 3U);
        memcpy(text + left + 3U, pad, right + 1U);
    }
    return text;
}

static void draw(const char *status)
{
    kit_page("SHORTCUTS IN GAMES");
    kit_list_draw(&list);
    if (*status)
        kit_status(status);
    kit_help("A CHANGE  X CLEAR  Y RESET DEFAULTS  B BACK");
}

static bool can_hold(int code)
{
    return code == KIT_SELECT || code == KIT_L3 || code == KIT_R3;
}

/* Two actions never share a button: the other one gets the old button. */
static const char *change(int row, int code)
{
    static char said[128];
    int other;
    if (code == KIT_START)
        return "START IS ALWAYS USED TO QUIT THE GAME";
    if (pad_of(code) == PADS)
        return "THIS BUTTON CAN'T BE USED";
    if (chosen[row] == code)
        return "";
    if (!row && !can_hold(code))
        return "HOLD CAN BE SELECT, L3 OR R3";
    for (other = 0; other < ACTIONS && chosen[other] != code; other++) {}
    if (!other)
        return "THAT'S ALREADY THE HOLD BUTTON";
    if (other == ACTIONS) {
        chosen[row] = code;
        return "";
    }
    chosen[other] = chosen[row];
    chosen[row] = code;
    if (chosen[other])
        snprintf(said, sizeof(said), kit_word("%s IS NOW SET TO %s"), action[other].label,
                 button[pad_of(chosen[other])].label);
    else
        snprintf(said, sizeof(said), kit_word("%s IS NO LONGER ASSIGNED"), action[other].label);
    return said;
}

int main(void)
{
    const char *folder = getenv("BIRD_STATE"), *status = "";
    int before[ACTIONS];
    if (snprintf(path, sizeof(path), "%s/shortcuts",
                 folder ? folder : "/storage/bird-data/Bird/state") >= (int)sizeof(path) ||
        !kit_open(0))
        return 1;
    load();
    list = (struct kit_list){ .scale = SHORTCUT_SCALE, .count = ACTIONS, .label = label, .value = value };
    draw(status);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            break;
        if (kit_list_event(&list, e)) {
            if (*status) {
                kit_status("");
                status = "";
            }
            continue;
        }
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_B)
            break;
        if (e.code != KIT_A && e.code != KIT_X && e.code != KIT_Y)
            continue;
        memcpy(before, chosen, sizeof(before));
        status = "";
        if (e.code == KIT_A) {
            kit_status(list.selected ? "PRESS THE NEW BUTTON" : "PRESS SELECT, L3 OR R3");
            kit_help("OR WAIT 5 SECONDS");
            do
                e = kit_wait(WAIT_MS);
            while (e.type == KIT_RELEASE || e.type == KIT_REPEAT);
            if (e.type == KIT_QUIT)
                break;
            if (e.type == KIT_PRESS)
                status = change(list.selected, e.code);
        } else if (e.code == KIT_X) {
            if (list.selected)
                chosen[list.selected] = 0;
            else
                status = "A HOLD BUTTON IS REQUIRED";
        } else {
            usual();
            status = "DEFAULT BUTTONS RESTORED";
        }
        if (memcmp(before, chosen, sizeof(before)) && !save()) {
            memcpy(chosen, before, sizeof(before));
            status = "COULDN'T WRITE TO THE CARD";
        }
        draw(status);
    }
    kit_close();
    return 0;
}
