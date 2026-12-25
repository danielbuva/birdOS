#!/usr/bin/env python3
"""All settings in the in-game menu opens DraStic's own menu (docs/GAME_MENU.md).
Takes the lines of drastic-touch.patch and polls them as DraStic does: every
waiting event first, and only then a look at which buttons are down."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT / "tools/system/drastic-touch.patch").read_text()
added = "\n".join(line[1:] for line in patch.split("\n") if re.match(r"[+ ]", line) and not line.startswith("+++"))
menu = added[added.index("static int menu_button"):added.index("static void find_menu_controls")]
part = added[added.index("static int opens_menu"):added.index("switch (event->type)")]

HOST = r'''
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include "bird-pick.h"
typedef uint8_t Uint8;
typedef int SDL_JoystickID;
enum { SDL_RELEASED, SDL_PRESSED, SDL_KEYDOWN = 0x300, SDL_KEYUP, SDL_JOYBUTTONDOWN = 0x603, SDL_JOYBUTTONUP };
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
int main(void)
{
    menu_pick = bird_pick_open();
    menu_button = 11;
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
    close(creat(BIRD_LOCK, 0600));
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
