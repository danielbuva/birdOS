#!/usr/bin/env python3
"""All settings in the in-game menu opens DraStic's own menu (docs/GAME_MENU.md), Menu with
R2, R1 or L1 presses its controls, and a request to end reaches DraStic while that menu is open,
and waits for a slot that is still being written.
Takes the lines of drastic-touch.patch and polls them as DraStic does: every
waiting event first, and only then a look at which buttons are down."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT / "tools/system/drastic-touch.patch").read_text()
added = "\n".join(line[1:] for line in patch.split("\n") if re.match(r"[+ ]", line) and not line.startswith("+++"))
menu = added[added.index("static int menu_button"):added.index("static int opens_menu")]
part = added[added.index("static int opens_menu"):added.index("switch (event->type)")]

HOST = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include "bird-pick.h"
typedef uint8_t Uint8;
typedef int SDL_JoystickID;
enum { SDL_RELEASED, SDL_PRESSED, SDL_QUIT = 0x100, SDL_KEYDOWN = 0x300, SDL_KEYUP, SDL_JOYBUTTONDOWN = 0x603, SDL_JOYBUTTONUP };
typedef struct {
    unsigned type;
    struct { SDL_JoystickID which; Uint8 button, state; } jbutton;
    struct { Uint8 state; struct { int scancode, sym; } keysym; } key;
} SDL_Event;
static int SDL_GetScancodeFromKey(int key) { return key; }
#define BIRD_LOCK "lock"
static SDL_Event queue[8];
static int queued;
static int real_SDL_PollEvent(SDL_Event *event)
{
    if (!queued)
        return 0;
    *event = queue[0];
    memmove(queue, queue + 1, --queued * sizeof(*queue));
    return 1;
}
bool drastic_slot_open; /* drastic-slot.h */
@MENU@
@PART@
        return 1;
    }
}

static int held, opened, downs, ups;
/* One picture of DraStic: what is down after the queue is empty opens the menu once. */
static void picture(int ms)
{
    static int before;
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        int down = e.type == SDL_JOYBUTTONDOWN || e.type == SDL_KEYDOWN;
        int ours = down || e.type == SDL_JOYBUTTONUP || e.type == SDL_KEYUP;
        if (ours && (menu_button >= 0 ? e.jbutton.button == menu_button && e.jbutton.which == menu_pad :
                                        e.key.keysym.sym == menu_key))
            held = down, downs += down, ups += !down;
    }
    opened += held && !before;
    before = held;
    nanosleep(&(struct timespec){ 0, ms * 1000000 }, NULL);
}
static void pad(int button, int down)
{
    queue[queued++] = (SDL_Event){ .type = down ? SDL_JOYBUTTONDOWN : SDL_JOYBUTTONUP, .jbutton = { 3, (Uint8)button, (Uint8)down } };
}
/* What DraStic got to see, one letter for each press and a small one for each release. */
static const char *seen(int pictures)
{
    static char text[64];
    int n = 0;
    while (pictures--) {
        SDL_Event e;
        while (SDL_PollEvent(&e))
            text[n++] = (char)((e.type == SDL_JOYBUTTONDOWN || e.type == SDL_KEYDOWN ? 'A' : 'a') +
                               (e.type >= SDL_JOYBUTTONDOWN ? e.jbutton.button : e.key.keysym.sym));
        nanosleep(&(struct timespec){ 0, 16000000 }, NULL);
    }
    text[n] = 0;
    return text;
}
static void sees(int line, const char *want)
{
    const char *text = seen(12);
    if (strcmp(text, want)) {
        printf("line %d: saw \"%s\", not \"%s\"\n", line, text, want);
        _exit(11);
    }
}
static void expect(const char *what, int menus)
{
    for (int i = 0; i < 12; i++)
        picture(16);
    if (opened != menus || downs != menus || ups != menus || held) {
        printf("%s: %d opened, %d down, %d up, held %d\n", what, opened, downs, ups, held);
        _exit(1);
    }
    opened = downs = ups = 0;
}
/* DraStic asked to end: in a game it saves and is gone, in its menu it takes no
 * notice. There its menu button does nothing, and its close control leaves one
 * page (seen on a handheld). Returns the pictures it took, or 0 when it is still there. */
static int asked_to_end(int pages)
{
    int before = 0;
    ending = NOT_ASKED;
    held = downs = ups = 0;
    queue[queued++] = (SDL_Event){ .type = SDL_QUIT };
    for (int n = 1; n < 200; n++) {
        SDL_Event e;
        int quit = 0;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT)
                quit = 1;
            else if (close_button >= 0 ? e.jbutton.button == close_button : e.key.keysym.sym == close_key)
                held = e.type == SDL_JOYBUTTONDOWN || e.type == SDL_KEYDOWN, downs += held, ups += !held;
        }
        if (quit && !pages)
            return n;
        if (held && !before && pages)
            pages--;
        before = held;
        nanosleep(&(struct timespec){ 0, 16000000 }, NULL);
    }
    return 0;
}
/* Asked to end once, with a slot open for so many pictures. Returns the picture that got the request. */
static int ends_after(int slot, const char **buttons)
{
    static char text[16];
    int n = 0;
    ending = NOT_ASKED;
    drastic_slot_open = slot > 0;
    queue[queued++] = (SDL_Event){ .type = SDL_QUIT };
    *buttons = text;
    for (int i = 1; i < 300; i++) {
        SDL_Event e;
        text[n] = 0;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT)
                return i;
            text[n++] = (char)((e.type == SDL_JOYBUTTONDOWN ? 'A' : 'a') + e.jbutton.button);
            text[n] = 0;
        }
        if (i == slot)
            drastic_slot_open = false;
        nanosleep(&(struct timespec){ 0, 16000000 }, NULL);
    }
    return 0;
}
/* What the player's own settings file says about the two controls. */
static void settings(const char *text)
{
    FILE *file = fopen("config/drastic.cfg", "w");
    if (!file || fputs(text, file) < 0 || fclose(file))
        _exit(9);
    find_menu_controls();
}
int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    if (mkdir("config", 0700))
        return 9;
    settings("controls_a[CONTROL_INDEX_MENU] = 109\n");
    if (!menu_ours || menu_button != 11 || menu_key != 109 || close_button || close_key)
        return 6;
    settings("controls_b[CONTROL_INDEX_MENU] = 1036\ncontrols_b[CONTROL_INDEX_UI_EXIT] = 1025\n"
             "controls_a[CONTROL_INDEX_UI_EXIT] = 65535\n");
    if (menu_button != 12 || close_button != 1 || close_key)
        return 7;
    settings("controls_a[CONTROL_INDEX_UI_EXIT] = 27\ncontrols_b[CONTROL_INDEX_UI_EXIT] = 65535\n");
    if (menu_button != 11 || close_button != -1 || close_key != 27)
        return 8;
    expect("nothing picked", 0);
    bird_pick_send(menu_pick, "settings");
    expect("all settings", 1);
    bird_pick_send(menu_pick, "settings");
    picture(150);                       /* a picture that took longer than the tap */
    if (!held || opened != 1)
        return 2;
    expect("all settings after a slow picture", 1);
    bird_pick_send(menu_pick, "reset");
    expect("another pick", 0);
    /* The person's own Menu button never reaches DraStic, everything else does. */
    queue[queued++] = (SDL_Event){ .type = SDL_JOYBUTTONDOWN, .jbutton = { 3, 11, 1 } };
    queue[queued++] = (SDL_Event){ .type = SDL_JOYBUTTONDOWN, .jbutton = { 3, 1, 1 } };
    SDL_Event e;
    if (SDL_PollEvent(&e) != 1 || e.jbutton.button != 1 || SDL_PollEvent(&e))
        return 3;
    bird_pick_send(menu_pick, "settings");
    expect("on the pad that was used", 1);
    menu_button = -1;
    menu_key = 109;
    bird_pick_send(menu_pick, "settings");
    expect("opened by a key", 1);
    /* Both ways to press it. A game ends on the first request, untouched. */
    for (int key = 0; key < 2; key++) {
        close_button = key ? -1 : 0;
        if (asked_to_end(0) != 1 || downs)
            return 4;
        for (int pages = 1; pages < 4; pages++) {
            int n = asked_to_end(pages);
            if (n < 2 || n > 30 * pages || downs != pages || ups != pages) {
                printf("%d pages deep: %d pictures, %d down, %d up\n", pages, n, downs, ups);
                return 5;
            }
        }
    }
    close_key = 0;                      /* a control nobody can press: as before, and nothing else */
    if (asked_to_end(1) || downs)
        return 10;
    ending = NOT_ASKED;
    /* Menu with R2, R1 or L1, on a profile that has nothing on those controls. */
    enum { L1 = 4, R1, L2, R2, MENU = 10 };
    if (menu_pick->fast)
        return 12;
    pad(MENU, 1), pad(R2, 1), pad(R2, 0), pad(MENU, 0);
    sees(__LINE__, "KHhk");
    settings("controls_a[CONTROL_INDEX_FAST_FORWARD] = 65535\ncontrols_b[CONTROL_INDEX_FAST_FORWARD] = 1048\n"
             "controls_b[CONTROL_INDEX_SAVE_STATE] = 1049\ncontrols_a[CONTROL_INDEX_LOAD_STATE] = 26\n"
             "controls_b[CONTROL_INDEX_LOAD_STATE] = 65535\n");
    if (menu_pick->fast != BIRD_FAST_UNSAID)
        return 13;
    pad(R2, 1), pad(R2, 0);                         /* without Menu it is the game's */
    sees(__LINE__, "Hh");
    pad(MENU, 1), pad(R2, 1), pad(R2, 0), pad(MENU, 0);
    sees(__LINE__, "KkYy");
    pad(MENU, 1), pad(R1, 1), pad(MENU, 0), pad(R1, 0);     /* Menu let go first */
    sees(__LINE__, "KkZz");
    pad(MENU, 1), pad(L1, 1), pad(L2, 1), pad(L2, 0), pad(L1, 0), pad(MENU, 0);
    sees(__LINE__, "KG[gk{");                       /* L2 stays the game's. A key here */
    /* Held from before: the game's, also when another button moves meanwhile. */
    pad(R1, 1), pad(MENU, 1), pad(0, 1), pad(0, 0), pad(R1, 0), pad(MENU, 0);
    sees(__LINE__, "FKAafk");
    pad(L1, 1), pad(MENU, 1), pad(0, 1), pad(0, 0), pad(MENU, 0), pad(L1, 0);
    sees(__LINE__, "EKAake");
    pad(R2, 1), pad(MENU, 1), pad(0, 1), pad(0, 0), pad(MENU, 0), pad(R2, 0);
    sees(__LINE__, "HKAakh");
    bird_pick_send(menu_pick, "fast");
    sees(__LINE__, "Yy");
    /* A slot takes a second beside the game, and DraStic ends without it. The request comes once it has its name. */
    const char *buttons;
    save_pressed.tv_sec = 0;
    if (ends_after(0, &buttons) != 1 || ends_after(40, &buttons) != 41 || *buttons)
        return 14;
    /* Saved and left in one picture: DraStic sees the button first, and has time to open the file. */
    pad(MENU, 1), pad(R1, 1), pad(R1, 0), pad(MENU, 0);
    int picture_of_end = ends_after(0, &buttons);
    if (strcmp(buttons, "KkZz") || picture_of_end < 9 || picture_of_end > 13) {
        printf("saved and left: %s, ended at %d\n", buttons, picture_of_end);
        return 15;
    }
    /* A slot that never comes to its end holds it for three seconds. */
    save_pressed.tv_sec = 0;
    picture_of_end = ends_after(1000, &buttons);
    if (picture_of_end < 120 || picture_of_end > 190)
        return 16;
    ending = NOT_ASKED;
    drastic_slot_open = false;
    opened = downs = ups = held = 0;
    close(creat(BIRD_LOCK, 0600));
    bird_pick_send(menu_pick, "fast");              /* a locked handheld keeps it */
    sees(__LINE__, "Yy");
    bird_pick_send(menu_pick, "settings");
    expect("locked", 0);
    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "menu.c"
    source.write_text(HOST.replace("@MENU@", menu).replace("@PART@", part))
    subprocess.run(["cc", "-D_GNU_SOURCE", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    f'-DBIRD_PICK_PAGE="{tmp}/pick"', f"-I{ROOT / 'tools/system'}",
                    "-o", f"{tmp}/menu", source], check=True)
    subprocess.run([f"{tmp}/menu"], check=True, cwd=tmp)
print("DraStic menu tests: PASS")
