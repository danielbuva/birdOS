#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selecting Video window in the game menu and opening it in the player."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
cc = os.environ.get("CC") or shutil.which("cc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-pip-recent-") as folder:
    top = Path(folder)
    (top / "state").mkdir()
    log, setting = top / "state/recent.txt", top / "setting"
    current = top / "player"
    program, source = top / "check", top / "check.c"
    source.write_text(r'''
#include <stdlib.h>
#include <unistd.h>
ssize_t read_log(int fd, void *buf, size_t len, off_t off)
{
    return pread(fd, buf, getenv("SHORT_LOG") && len ? len - 1 : len, off);
}
#define pread read_log
#include "bird-pip.h"
int main(int argc, char **argv)
{
    char path[2048];
    if (argc > 1)
        puts(bird_pip_offered() ? "yes" : "no");
    else if (bird_pip_last(path, sizeof(path)))
        puts(path);
    (void)argv;
    return 0;
}
''')
    subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    f'-DPLAYER_ROOT="{top}/"', f'-DPLAYER_NOW="{current}"', f'-DBIRD_PIP_SETTING="{setting}"',
                    '-DBIRD_PIP_PROGRAM="/bin/sh"', '-DBIRD_PIP_PLAYER="/bin/sh"',
                    f"-I{ROOT}/tools/system", source, "-o", program], check=True)

    def check(expected=None, short=False):
        env = {**os.environ, "SHORT_LOG": "1"} if short else os.environ
        for args, want in (([], f"{expected}\n" if expected else ""),
                           (["menu"], "yes\n" if expected and not off else "no\n")):
            got = subprocess.check_output([program, *args], env=env, text=True, timeout=3)
            assert got == want, (args, got, want)

    off = False
    first, second = top / "film one.mp4", top / "two.MKV"
    first.touch()
    second.touch()
    a, b = bytes(first), bytes(second)
    check()
    log.write_bytes(a + b"\n" + b)
    check(second)
    (top / "players/2").mkdir(parents=True)
    (top / "players/2/recent.txt").write_bytes(a + b"\n")
    current.write_text("2\n")
    check(first)
    current.write_text("guest\n")
    check()
    current.unlink()
    check(second)
    setting.write_bytes(b"off\n")
    off = True
    check(second)
    setting.unlink()
    off = False
    log.write_bytes(a + b"\n" + b + b"\r\napp:clock\n/gone.mp4\n\n")
    check(second)
    log.write_bytes(a + b"\0old\n" + b + b"\n")
    check(second)
    log.write_bytes(a + b"\n" + b + b"\0junk\n")
    check(first)
    tail = (a + b"\n").ljust(8192, b"x")
    log.write_bytes(tail)
    check(first)
    log.write_bytes(b"/cut" + tail)
    check()
    log.write_bytes(b"/cut" + tail + b"\n" + b)
    check(second)
    log.write_bytes(a + b"\n")
    check(short=True)
    for name in ("folder.mp4", "pipe.mov", "bad\tname.mkv"):
        entry = top / name
        if name.startswith("folder"):
            entry.mkdir()
        elif name.startswith("pipe"):
            os.mkfifo(entry)
        else:
            entry.touch()
        log.write_bytes(a + b"\n" + bytes(entry) + b"\n")
        check(first)
    os.mkfifo(setting)
    check(first)
    log.unlink()
    os.mkfifo(log)
    check()
print("ok")
