/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Notes pinned to a game (notes.h, README.md). One file for each game, one note
 * on each line, under Bird/notes on the card. */
#define _GNU_SOURCE
#include "notes.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#include "../kit/bird-kit-layout.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "bird-online.h"
#pragma GCC diagnostic pop

enum { NOTES = 64, ROOM = 481, ADD_ROWS = 2 };

static struct {
    char path[512];
    char name[128];             /* the game, without folder and ending */
    int count;
    bool locked;                /* the menu is locked: read, don't change */
    bool whole;                 /* everything in the file is here */
    bool menu_down;
    char text[NOTES][ROOM];
} notes;

static const char *setting(const char *name, const char *otherwise)
{
    const char *value = getenv(name);
    return value ? value : otherwise;
}

/* "<notes>/<folder of ROMS>/<the rest, / as _>.txt". The ending is left out, so
 * a game keeps its notes when its file is packed another way. */
static bool note_path(const char *game, char *path, size_t size, char *name, size_t name_size)
{
    const char *at = game ? strstr(game, "/roms/") : NULL, *slash, *end, *dot, *base;
    char rest[201];
    size_t n;
    if (!at || !(slash = strchr(at + 6, '/')) || slash == at + 6 || !slash[1])
        return false;
    at += 6;
    if (!(end = strchr(slash, '#')))
        end = slash + strlen(slash);
    for (dot = end; dot > slash + 1 && dot[-1] != '.' && dot[-1] != '/'; dot--)
        ;
    if (dot > slash + 2 && dot[-1] == '.')
        end = dot - 1;
    n = (size_t)(end - slash - 1);
    if (n > sizeof(rest) - 1)
        n = sizeof(rest) - 1;
    memcpy(rest, slash + 1, n);
    rest[n] = 0;
    for (char *c = rest; *c; c++)
        if (*c == '/')
            *c = '_';
    if (name) {
        base = end;
        while (base > slash + 1 && base[-1] != '/')
            base--;
        snprintf(name, name_size, "%.*s", (int)(end - base), base);
    }
    return snprintf(path, size, "%s/%.*s/%s.txt", setting("BIRD_NOTES", "/storage/bird-data/Bird/notes"),
                    (int)(slash - at), at, rest) < (int)size;
}

bool notes_has(const char *game)
{
    char path[512];
    return note_path(game, path, sizeof(path), NULL, 0) && !access(path, F_OK);
}

/* A note is one line: control characters become spaces, the ends are trimmed
 * and it is cut between two characters, never inside one. */
static void tidy(char *out, const char *text)
{
    size_t n = 0;
    while (*text && (unsigned char)*text <= ' ')
        text++;
    for (; *text && n < ROOM - 1; text++)
        out[n++] = (unsigned char)*text < ' ' || *text == 127 ? ' ' : *text;
    if (*text && ((unsigned char)*text & 0xc0) == 0x80) {
        while (n && ((unsigned char)out[n - 1] & 0xc0) == 0x80)
            n--;
        if (n)
            n--;
    }
    while (n && out[n - 1] == ' ')
        n--;
    out[n] = 0;
}

/* A note from a computer may be arbitrarily long. Keep the visible part
 * plus one byte so tidy() can still spot a split UTF-8 character. */
static bool read_notes(int fd)
{
    char line[ROOM + 1], block[4096];
    int length = 0, kept = 0;
    for (;;) {
        ssize_t n = read(fd, block, sizeof(block));
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0)
            return false;
        if (!n)
            block[0] = '\n';    /* a last line with no newline */
        for (ssize_t i = 0; i < (n ? n : 1); i++) {
            unsigned char c = (unsigned char)block[i];
            if (!c)
                continue;       /* a block that never reached the card: the text goes on after it */
            if (c == '\n') {
                if (kept) {
                    line[kept] = 0;
                    tidy(notes.text[notes.count], line);
                    if (*notes.text[notes.count])
                        notes.count++;
                }
                length = kept = 0;
                continue;
            }
            if (length < ROOM)
                length++;
            if (c != '\r' && (length == ROOM || notes.count == NOTES)) {
                notes.whole = false;
                if (notes.count == NOTES)
                    return true;
            }
            if (kept < ROOM && (kept || c > ' '))
                line[kept++] = (char)c;
        }
        if (!n)
            return true;
    }
}

static bool load(void)
{
    notes.count = 0;
    notes.whole = true;
    int fd = open(notes.path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) {
        notes.whole = errno == ENOENT;
        return notes.whole;
    }
    struct stat st;
    bool ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && read_notes(fd);
    close(fd);
    if (!ok)
        notes.whole = false;
    return ok;
}

/* The new file is on the card before it takes the old one's place. */
static bool save(void)
{
    char folder[512], temporary[520];
    FILE *file;
    bool ok;
    int fd;
    snprintf(folder, sizeof(folder), "%s", notes.path);
    *strrchr(folder, '/') = 0;
    if (notes.count) {
        for (char *at = folder + 1; (at = strchr(at, '/')); at++) {
            *at = 0;
            mkdir(folder, 0755);
            *at = '/';
        }
        mkdir(folder, 0755);
        snprintf(temporary, sizeof(temporary), "%s.new", notes.path);
        if (!(file = fopen(temporary, "we")))
            return false;
        for (int i = 0; i < notes.count; i++)
            fprintf(file, "%s\n", notes.text[i]);
        ok = !fflush(file) && !fsync(fileno(file)) && !ferror(file);
        ok = !fclose(file) && ok;
        if (ok)
            ok = !rename(temporary, notes.path);
        if (!ok) {
            unlink(temporary);
            return false;
        }
    } else if (unlink(notes.path) && errno != ENOENT)
        return false;
    fd = open(folder, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd >= 0) {
        fsync(fd);
        close(fd);
    }
    return true;
}

/* After a change. A card that refused it: show again what it holds. */
static void keep(void)
{
    if (save())
        return;
    kit_message("NOTES", "Couldn't save the note. Is the card full?");
    load();
}

static bool may_change(void)
{
    if (notes.locked)
        return false;
    if (!notes.whole) {
        kit_message("NOTES", "These notes are too long to edit here. You can only read them.");
        return false;
    }
    return true;
}

static bool may_add(void)
{
    if (!may_change())
        return false;
    if (notes.count == NOTES) {
        kit_message("NOTES", "64 notes is the most for one game. Delete one first.");
        return false;
    }
    return true;
}

static int add(const char *text)
{
    char one[ROOM];
    tidy(one, text);
    if (!*one)
        return -1;
    strcpy(notes.text[notes.count++], one);
    keep();
    return notes.count - 1;
}

static void delete(int i)
{
    memmove(notes.text[i], notes.text[i + 1], (size_t)(notes.count - i - 1) * ROOM);
    notes.count--;
    keep();
}

/* Menu alone, or with Y (the chord that leaves the guide), goes to the game. */
static bool to_game(struct kit_event e)
{
    if (e.type == KIT_QUIT)
        return true;
    if (e.type == KIT_PRESS && e.code == KIT_MENU)
        notes.menu_down = true;
    if (e.type == KIT_PRESS && e.code == KIT_Y && kit_held(KIT_MENU))
        return true;
    if (e.type == KIT_RELEASE && e.code == KIT_MENU && notes.menu_down) {
        notes.menu_down = false;
        return true;
    }
    return false;
}

/* The form from a phone. The note's row, or -1 when none came. */
static int from_phone(bool *game)
{
    const char *form = setting("BIRD_NOTES_FORM", "/run/bird/notes-form");
    const char *const argv[] = { setting("BIRD_PHONE", BIRD_PHONE), "form", form, NULL };
    char line[2048], host[48] = "", code[16] = "", kind[8] = "";
    size_t size = 0;
    bool answers = false, there = false, draw = true, left = false;
    int in = -1, out = -1, status = 0, row = -1, came = 0;
    pid_t pid;
    FILE *file = fopen(form, "we");
    if (!file) {
        kit_message("NOTES", "Couldn't make the page for the phone.");
        return -1;
    }
    fprintf(file, "title\tNOTE FOR THE GAME\nnote\t%s\ntext\tnote\tNote\t\nagain\t1\n", notes.name);
    if (fclose(file) || (pid = online_spawn(argv, &in, &out)) < 0) {
        kit_message("NOTES", "Couldn't start the page for the phone.");
        unlink(form);
        return -1;
    }
    for (;;) {
        char c;
        ssize_t n;
        while ((n = read(out, &c, 1)) == 1) {
            if (c != '\n') {
                if (size < sizeof(line) - 1)   /* the front of a long note is still a note */
                    line[size++] = c;
                continue;
            }
            line[size] = 0;
            size = 0;
            if (answers && !strncmp(line, "note\t", 5)) {
                answers = false;
                if (notes.count < NOTES && notes.whole) {   /* not after a card that refused both */
                    int made = add(line + 5);       /* kept at once: more may follow */
                    if (made >= 0) {
                        row = made;
                        came++;
                        draw = true;
                    }
                }
            } else if (!strcmp(line, "answers"))
                answers = true;
            else if (!strcmp(line, "phone"))
                there = draw = true;
            else if (sscanf(line, "page %47s %15s %7s", host, code, kind) == 3) {
                there = false;
                draw = true;
            }
        }
        if (!n)
            break;      /* it ended */
        if (draw) {
            if (!*code) {
                kit_page("NOTE FROM PHONE");
                kit_text(50, 200, 3, KIT_TEXT, "Connecting to Wi-Fi...");
            } else {
                online_draw("NOTE FROM PHONE", host, code, !strcmp(kind, "open"), "Scan this with your phone.");
                char said[64];
                snprintf(said, sizeof(said), came == 1 ? "1 note saved. Send another, or press B."
                                                       : "%d notes saved. Send another, or press B.", came);
                kit_status(notes.count == NOTES ? "64 notes is the most for one game. Press B."
                           : came ? said
                           : there ? "Your phone is connected. Write the note on it."
                                   : "What you type is encrypted with this code.");
            }
            kit_help(came ? "B DONE" : "B BACK");
            draw = false;
        }
        /* A short wait, not a watched file: inside another program's window
         * the kit doesn't watch any. The game is paused all along. */
        struct kit_event e = kit_wait(150);
        if (e.type == KIT_PRESS && e.code == KIT_B)
            left = true;
        if (to_game(e))
            left = *game = true;
        if (left)
            break;
    }
    close(in);      /* this is how it is told to stop */
    close(out);
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
        ;
    unlink(form);
    if (row >= 0)
        return row;
    if (!left && WIFEXITED(status) &&
             (WEXITSTATUS(status) == ONLINE_NO_WIFI || WEXITSTATUS(status) == ONLINE_NOT_CONNECTED ||
              WEXITSTATUS(status) == ONLINE_NO_NETWORK))
        online_trouble("NOTE FROM PHONE", WEXITSTATUS(status));
    else if (!left)
        kit_message("NOTE FROM PHONE", "No note was received.");
    return row;
}

/* ---- The screens ---- */

static int added_rows(void)
{
    return notes.locked ? 0 : ADD_ROWS;
}

static const char *label(void *data, int row)
{
    (void)data;
    if (row < added_rows())
        return row ? "ADD NOTE FROM PHONE" : "NEW NOTE";
    return notes.text[row - added_rows()];
}

static void list_page(struct kit_list *list)
{
    list->count = added_rows() + notes.count;
    if (list->selected >= list->count)
        list->selected = list->count ? list->count - 1 : 0;
    kit_page("NOTES");
    kit_list_draw(list);
    kit_status(notes.locked && !notes.count ? "No notes. The menu is locked." : notes.name);
    kit_help(notes.locked ? "A READ   B BACK" : "A OPEN   Y DELETE   B BACK");
}

static void ask_delete(int i)
{
    if (may_change() && kit_confirm("Delete this note?", notes.text[i], "DELETE", "CANCEL"))
        delete(i);
}

/* One note whole. True: on to the game. */
static bool read_note(int i)
{
    for (;;) {
        char edit[ROOM];
        kit_page("NOTE");
#if KIT_NARROW
        int width = KIT_W - 60, scale = strlen(notes.text[i]) > 240 ? 2 : 3;
        /* Keep the whole note above both rows of controls. */
        while (scale > 1 && kit_text_height(width, scale, notes.text[i]) > KIT_H - 54 - 80)
            scale--;
        kit_text_wrap(30, 80, width, scale, KIT_TEXT, notes.text[i]);
#else
        kit_text_wrap(50, 80, KIT_W - 100, strlen(notes.text[i]) > 240 ? 2 : 3, KIT_TEXT, notes.text[i]);
#endif
        kit_help(notes.locked ? "B BACK" : "A EDIT   Y DELETE   B BACK");
        for (;;) {
            struct kit_event e = kit_wait(-1);
            if (to_game(e))
                return true;
            if (e.type != KIT_PRESS)
                continue;
            if (e.code == KIT_B)
                return false;
            if (e.code == KIT_Y && !notes.locked) {
                int before = notes.count;
                ask_delete(i);
                if (notes.count != before)
                    return false;
                break;
            }
            if (e.code == KIT_A && may_change()) {
                strcpy(edit, notes.text[i]);
                if (kit_ask("EDIT NOTE", notes.name, edit, sizeof(edit), 0)) {
                    char one[ROOM];
                    tidy(one, edit);
                    if (*one) {
                        strcpy(notes.text[i], one);
                        keep();
                    }
                }
                break;
            }
        }
        if (i >= notes.count)
            return false;
    }
}

int notes_open(const char *game)
{
    struct kit_list list = { .label = label, .scale = 3 };
    notes.menu_down = false;
    if (!note_path(game, notes.path, sizeof(notes.path), notes.name, sizeof(notes.name)) || !load()) {
        kit_message("NOTES", "Notes aren't available for this game.");
        return NOTES_TO_MENU;
    }
    notes.locked = !access(setting("BIRD_LOCK", "/storage/bird-data/Bird/state/lock"), F_OK) || errno != ENOENT;
    list_page(&list);
    for (;;) {
        struct kit_event e = kit_wait(-1);
        int row = list.selected;
        if (to_game(e))
            return NOTES_TO_GAME;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_B)
            return NOTES_TO_MENU;
        if (e.code == KIT_Y && row >= added_rows() && row < list.count) {
            ask_delete(row - added_rows());
            list_page(&list);
        }
        if (e.code != KIT_A || row >= list.count)
            continue;
        if (row >= added_rows()) {
            if (read_note(row - added_rows()))
                return NOTES_TO_GAME;
        } else if (may_add()) {
            int made = -1;
            bool game_now = false;
            if (!row) {
                char text[ROOM] = "";
                if (kit_ask("NEW NOTE", notes.name, text, sizeof(text), 0))
                    made = add(text);
            } else
                made = from_phone(&game_now);
            if (game_now)
                return NOTES_TO_GAME;
            if (made >= 0)
                list.selected = added_rows() + made;
        }
        list_page(&list);
    }
}
