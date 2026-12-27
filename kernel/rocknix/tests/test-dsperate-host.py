#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""DSperate's side of birdOS (tools/dsperate/bird_host.c): what the button service says,
and the menu above the game. Pretended: the display plane and the menu's program."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
from host_wait import process_read
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which(os.environ.get("CC", "cc")) or shutil.which("clang")
if sys.platform != "linux" or not CC:
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)

PLANE = r'''
#define BIRD_MENU_PLANE_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
static int bird_menu_plane_open(int fd, uint32_t crtc, int w, int h) {
    printf("open %d %u %d %d\n", fd, crtc, w, h);
    return fd < 0 ? -1 : memfd_create("panel", 0);
}
static bool bird_menu_plane_show(int x, int y, int w, int h) { printf("show %d %d %d %d\n", x, y, w, h); return true; }
static void bird_menu_plane_close(void) { puts("closed"); }
'''
MAIN = r'''
#include "bird_host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int looks;
static void slot_path(void *self, int slot, char *path, size_t size) { snprintf(path, size, "%s/G.%d.dss", (char *)self, slot); }
static bool ending(void *self) { (void)self; return getenv("END") && ++looks > 3; }
int main(int argc, char **argv) {
    char text[64], picked[16];
    int percent;
    enum bird_said said;
    if (argc == 2) {
        int s = bird_host_listen();
        printf("listens %d second %d\n", s >= 0, bird_host_listen() >= 0);
        fflush(stdout);
        for (int i = 0; i < atoi(argv[1]);) {
            percent = -7;
            if ((said = bird_host_hear(s, text, sizeof(text), &percent)) == BIRD_NOTHING) { usleep(1000); continue; }
            printf("%d %s %d\n", said, said < BIRD_MENU ? text : "", said == BIRD_LEVEL ? percent : 0);
            fflush(stdout);
            i++;
        }
        return 0;
    }
    struct bird_menu m = { .drm = atoi(argv[1]), .crtc = 31, .width = 720, .height = 480, .game = "/storage/roms/NDS/A Game.nds",
        .guide = atoi(argv[3]), .states = atoi(argv[4]), .slot = 9, .fast = getenv("FAST") ? atoi(getenv("FAST")) : -1,
        .fast_note = "GAME SHORTCUT: MENU + R2", .slot_path = slot_path, .ending = ending, .self = argv[2] };
    bool seen = bird_host_menu(&m, picked);
    printf("seen %d picked %s slot %d locked %d\n", seen, picked, m.slot, bird_host_locked());
}
'''
# Writes down what it is told, and answers as its own list of answers says.
MENU = r'''#!/usr/bin/env python3
import os, socket, sys
s = socket.socket(fileno=4)
assert os.fstat(3).st_mode
log = open(os.environ["LOG"], "a")
answers = os.environ["ANSWERS"].split("|")
while True:
    said = s.recv(1024).decode()
    if not said:
        break
    print(said, file=log, flush=True)
    if said == "go" and answers:
        for answer in answers.pop(0).split("+"):
            if answer == "die":
                sys.exit(0)
            if answer != "wait":
                s.send(answer.encode())
'''

with tempfile.TemporaryDirectory(prefix="bird-dsperate.") as tmp:
    top = Path(tmp)
    (top / "bird-menu-plane.h").write_text(PLANE)
    (top / "main.c").write_text(MAIN)
    menu = top / "menu"
    menu.write_text(MENU)
    menu.chmod(0o755)
    host = (ROOT / "tools/dsperate/bird_host.c").read_text()
    name = f"bird-kiosk-osd.{os.getpid()}"      # not the one of a machine that runs a kiosk
    host = host.replace('"bird-kiosk-osd"', f'"{name}"').replace('"/storage/bird-data', f'"{tmp}')
    assert host.count(name) == 1
    (top / "bird_host.c").write_text(host)
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-g", "-fsanitize=address,undefined",
                    f'-DMENU_PROGRAM="{menu}"', f"-I{top}", f"-I{ROOT}/tools/dsperate", f"-I{ROOT}/apps/game-menu",
                    "-o", top / "host", top / "bird_host.c", top / "main.c"], check=True)

    said = (b"Volume 40\n", b"garbage\n", b"Brightness 250\n", b"Volume -3\n", b"Gamma 4\n", b"NEXT TETRIS DS\n", b"x" * 63,
            b"MENU\n", b"GUIDE\n")
    child = subprocess.Popen([top / "host", "6"], stdout=subprocess.PIPE, text=True)
    assert process_read(child, child.stdout.readline, "DSperate service listening line") == "listens 1 second 0\n"
    service = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    for word in said:
        service.sendto(word, "\0" + name)       # exactly the service's address, with nothing after the name
    out, _ = child.communicate(timeout=20)
    assert out.splitlines() == ["1 Volume 40", "1 Brightness 100", "1 Volume 0", "2 NEXT TETRIS DS 0", "3  0", "4  0"], out
    print("ok - volume, brightness, another game's name, and the menu's button")

    log = top / "log"
    now = int(time.time())

    def visit(answers, drm=5, guide=0, states=1, **more):
        log.unlink(missing_ok=True)
        run = subprocess.run([top / "host", str(drm), tmp, str(guide), str(states)], text=True, timeout=20, stdout=subprocess.PIPE,
                             env={**os.environ, "LOG": str(log), "ANSWERS": answers, **more}, check=True)
        return run.stdout.splitlines(), log.read_text().splitlines() if log.exists() else []

    show = "show\t10\t20\t300\t200"
    state = top / "G.0.dss"
    state.write_text("x")
    os.utime(state, (now - 130, now - 130))
    out, told = visit(f"{show}+right\tsave|pick\tload")
    assert out == ["open 5 31 720 480", "show 10 20 300 200", "closed", "seen 1 picked load slot 0 locked 0"], out
    assert told[0] == "game\t/storage/roms/NDS/A Game.nds" and told.count("go") == 2 and "guide" not in told
    first, second = told[1:told.index("go")], told[told.index("go") + 1:-1]
    assert first == ["row\tsave\tSAVE STATE\t9\tk<\tTHIS SLOT IS EMPTY", "row\tload\tLOAD STATE\t9\tk<x\tNOTHING SAVED HERE",
                     "row\treset\tRESTART GAME\t\t!\tUNSAVED PROGRESS WILL BE LOST",
                     "row\tsettings\tALL SETTINGS\t\t\tPICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS"], first
    assert second[:2] == ["row\tsave\tSAVE STATE\t0\tk<\tREPLACES THE SAVE FROM 2 MIN AGO",
                          "row\tload\tLOAD STATE\t0\tk<\tSAVED 2 MIN AGO"], second
    print("ok - the menu's rows, another place, and what was picked")

    out, told = visit(f"{show}+die", guide=1, states=0)
    assert told[1:] == ["guide", "row\tsettings\tALL SETTINGS\t\t\tPICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS", "go"], told
    assert out[-2:] == ["closed", "seen 1 picked  slot 9 locked 0"], out
    print("ok - closed without a choice, the guide, and no states where none can be made")

    out, told = visit(f"{show}+pick\tfast", FAST="1")
    row = "row\tfast\tFAST FORWARD\tON\tk\tGAME SHORTCUT: MENU + R2"
    assert out[-1] == "seen 1 picked fast slot 9 locked 0" and told[3] == row and told[4].startswith("row\treset\t"), told
    out, told = visit(f"{show}+die", states=0, FAST="0")
    assert told[1:] == [row.replace("\tON\t", "\tOFF\t"), "row\tsettings\tALL SETTINGS\t\t\tPICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS",
                        "go"], told
    print("ok - fast forward says whether it is on")

    out, _ = visit(f"{show}+quit")
    assert out[-2:] == ["closed", "seen 1 picked quit slot 9 locked 0"], out
    print("ok - leaving the game from the menu")

    begin = time.monotonic()
    out, _ = visit("wait", END="1")
    assert out[-2:] == ["closed", "seen 0 picked  slot 9 locked 0"] and time.monotonic() - begin < 3, out
    out, _ = visit("show\t700\t0\t100\t10")
    assert out[-1] == "seen 0 picked  slot 9 locked 0", out
    (top / "Bird/state").mkdir(parents=True)
    (top / "Bird/state/lock").touch()
    out, told = visit("", drm=-1)
    assert out == ["open -1 31 720 480", "seen 0 picked  slot 9 locked 1"] and not told, out
    menu.unlink()
    out, _ = visit("")
    assert out[-1] == "seen 0 picked  slot 9 locked 1", out
    print("ok - a power off, a picture off the screen, no plane and no menu program all give the game back")
