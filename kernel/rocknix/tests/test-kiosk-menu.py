#!/usr/bin/env python3
"""The in-game menu for PSP, DS and ports in bird-kiosk (docs/GAME_MENU.md): the game
stands still, gets its rows, its pick and its signals. Linux only."""
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
HERE = pathlib.Path(__file__).resolve().parent
CC = shutil.which("clang") or shutil.which("gcc")
if platform.system() != "Linux" or not CC:
    print("SKIP: needs Linux and a compiler")
    sys.exit(77)

SANITIZE = "-fsanitize=address,undefined"
with tempfile.TemporaryDirectory() as tmp:
    # A machine set up without libclang-rt-dev still runs the test, only without it.
    if subprocess.run([CC, SANITIZE, "-x", "c", "-", "-o", f"{tmp}/probe"], input=b"int main(void) { return 0; }\n",
                      stderr=subprocess.DEVNULL).returncode:
        print("skip - address checks: this compiler has no sanitizer library")
        SANITIZE = "-O1"

# Says what the file "say" holds, one answer after each "go", and writes down what it hears.
MENU = """#!/usr/bin/env python3
import os, socket, time
s = socket.socket(fileno=4)
answers = open("say").read().split("|")
log = open("heard", "w", buffering=1)
while True:
    text = s.recv(1024).decode()
    if not text:
        break
    print(text, file=log)
    if text == "go":
        if answers == ["wait"]:
            continue
        while answers and answers != ["end"]:
            answer = answers.pop(0)
            s.send(answer.encode())
            if answer[:4] in ("left", "righ"):
                break
        if answers in ([], ["end"]):
            break
time.sleep(0 if answers == ["end"] else .2)
"""
kiosk = (ROOT / "kernel/rocknix/stock-root/bird-kiosk.c").read_text()
part = kiosk[kiosk.index("/* ---- the in-game menu"):kiosk.index("/* ---- OSD")]
assert kiosk.index("wl_display_run(") < kiosk.index('game_menu_close(&kiosk, "")') < kiosk.index(
    "wl_display_destroy_clients("), "a game must go on before its display ends"
run = (ROOT / "tools/system/bird-run.h").read_text()
start = run[run.index("static bool kiosk_start("):run.index("static bool kiosk_wait(")]
assert start.index('unlink(BIRD_RUN "/menu-pick")') < start.index("fork()"), "the last game's picks must be gone"

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    (tmp / "kiosk-menu.h").write_text(part)
    menu = tmp / "menu"
    menu.write_text(MENU)
    menu.chmod(0o755)
    subprocess.run([CC, "-std=gnu11", "-O1", "-g", SANITIZE, "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-function", f'-DMENU_PROGRAM="{menu}"', '-DBIRD_PICK_PAGE="menu-pick"',
                    '-DBIRD_PICK_SWITCH="on"', f"-I{tmp}", f"-I{ROOT / 'apps/game-menu'}", f"-I{ROOT / 'tools/system'}",
                    "-o", tmp / "host", HERE / "kiosk-menu-host.c"], check=True)
    subprocess.run([tmp / "host"], cwd=tmp, check=True, timeout=60,
                   env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0"})
