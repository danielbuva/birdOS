#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A song in Listen starts the game it names (docs/KEEP_SONG.md): requested()
and song_game() in bird-run.h, with files in place of the card."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HEAD = r'''
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
static const struct tuple { const char *folder, *platform, *core, *program, *saves, *states; } tuples[] = {
    { "SNES", "snes", "snes9x", "retroarch", "snes9x", "snes9x" },
    { "PSP", "psp", "ppsspp-sa", "ppsspp", "", "" },
}, other_tuples[] = {
    { "SNES", "snes", "bsnes", "retroarch", "bsnes", "bsnes" },
};
struct game {
    const struct tuple *tuple;
    char name[512], path[4096], song[4096];
    int kind;
    enum { RETROARCH, PSP, DS, PORT, PLAYER_APP, READER, PACKAGE } app;
};
static void apply_choice(struct game *g) { (void)g; }
static void alias_view(const char *path) { (void)path; } /* bird-owner.h: test-second-card-saves.py */
static bool package_opens(const char *title) { return !strncmp(title, "LISTEN/Radio/", 13); }
'''
MAIN = r'''
int main(int argc, char **argv)
{
    static struct game g;
    (void)argc;
    bool ok = requested(&g, argv[1]);
    printf("%d|%d|%s|%s|%s\n", ok, g.app, g.tuple ? g.tuple->core : "", g.path, g.song);
}
'''
cc = shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
source = (ROOT/"tools/system/bird-run.h").read_text()
body = "".join(re.search(rf"^static [^\n]*\b{name}\(.*?^}}\n", source, re.M | re.S)[0]
               for name in ("load", "plain_path", "folder_tuple", "song_game", "book_file", "requested"))
# Whatever stops a song, no other runner may get it: the script would play the
# file as music, or the game with its saves.
run = re.search(r"^static int run_game\(.*?^}\n", source, re.M | re.S)[0]
assert all("*g.song ? song_refused(request) : DECLINED" in run.split(at, 1)[1][:200]
           for at in ("!provider(&g)", "unlink(g.log);\n        unlink(g.lease);"))
assert run.index("*g.song && !(wanted") < run.index("request_parts")

with tempfile.TemporaryDirectory(prefix="bird-song.") as tmp:
    tmp = Path(tmp)
    media, roms = tmp/"media", tmp/"roms"
    (media/"LISTEN/Radio").mkdir(parents=True)
    for split in (False, True):
        program = tmp/f"request{split}"
        (tmp/"request.c").write_text(HEAD + f'#define MEDIA "{media}/"\n#define ROMS "{roms}/"\n#define PORTS ROMS "Ports/"\n'
                                     + ("#define BIRD_SPLIT\n" if split else "") + body + MAIN)
        subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                        "-Wno-format-truncation", "-Wno-unknown-warning-option", "-o", program, tmp/"request.c"], check=True)

        def ask(title, data=None, kind=6):
            path = media/"LISTEN"/title
            if data is not None:
                path.write_bytes(data)
            (tmp/"ask").write_text(f"{kind}\nx\nNAME\n{path}\n")
            ok, app, core, game, song = subprocess.run([program, tmp/"ask"], capture_output=True, text=True,
                                                       check=True).stdout.rstrip("\n").split("|")
            return ok == "1", int(app), core, game, song, str(path)

        good = b"BIRDSONG1\nSNES/Sets/A (USA).zip\nsnes9x\n0\n9 9 9\n\0\xffdata\n\n"
        ok, app, core, game, song, path = ask("A 1.song", good)
        assert (ok, app, core, game, song) == (True, 0, "snes9x", f"{roms}/SNES/Sets/A (USA).zip", path)
        assert ask("A 1.song", good + b"x" * 9000)[0]
        # The core the person had chosen for that game, whatever is chosen now.
        assert ask("A 1.song", good.replace(b"\nsnes9x\n", b"\nbsnes\n"))[:3] == (True, 0, "bsnes")
        for bad in (b"", b"BIRDSONG1\n", b"BIRDSONG2" + good[9:], good.replace(b"SNES/", b"SNES/../"),
                    good.replace(b"SNES/", b"/SNES/"), good.replace(b"SNES/", b"N64/"), good.replace(b"SNES/Sets/A (USA).zip", b"SNES"),
                    good.replace(b"\nsnes9x\n", b"\nsnes9x2010\n"), good.replace(b"\nsnes9x\n", b"\n\n"),
                    good.replace(b"SNES/", b"PSP/").replace(b"\nsnes9x\n", b"\nppsspp-sa\n"),
                    good.replace(b"Sets", b"S\x01"), good.replace(b"Sets", b"S" * 5000)):
            ok, *_, song, path = ask("A 1.song", bad)
            assert not ok and song == path, bad[:60]
        assert ask("gone.song")[4]
        # Music and stations stay where they were.
        assert ask("a.mp3", b"x")[:2] == (not split, 0 if split else 4)
        assert ask("Radio/a.m3u", b"x")[:2] == (True, 6) and not ask("a.mp3")[4]
print("ok - a song starts the game it names, or nothing")
