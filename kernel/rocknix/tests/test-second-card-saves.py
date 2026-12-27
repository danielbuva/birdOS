#!/usr/bin/env python3
"""Whose save it is when games come and go with a second card: the real
bird-scope against folders, and stopped before each of its changes."""
import errno
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from systemd_fixture import systemd_flags


def own_mounts():
    """A mount namespace for this test alone, where that is allowed."""
    try:
        os.unshare(os.CLONE_NEWNS)
    except (AttributeError, OSError):
        return False
    return not subprocess.run(["mount", "--make-rprivate", "/"], capture_output=True).returncode


ROOT = Path(__file__).resolve().parents[3]
CC, CFLAGS, LIBS = systemd_flags()
CUT = re.search(r"CUT = r'''\n(.*?)'''", (ROOT/"kernel/rocknix/tests/test-save-adoption.py").read_text(), re.S)[1]

# One failure of the card: OPEN names a file that gives an I/O error, SHORT one that is
# read short, FULL a part of a name nothing can be renamed to, UNREAD a file that opens and gives
# nothing back, NODIR a folder that can't be listed, STUCK a name nothing can be renamed to because the card takes no more writes.
BAD = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int is(const char *which, const char *path)
{
    const char *want = getenv(which);
    return want && strstr(path, want) != 0;
}
int open(const char *path, int flags, ...)
{
    va_list a;
    va_start(a, flags);
    int mode = flags & O_CREAT ? va_arg(a, int) : 0;
    va_end(a);
    if (is("OPEN", path)) return errno = EIO, -1;
    return ((int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open"))(path, flags, mode);
}
DIR *opendir(const char *path)
{
    if (is("NODIR", path)) return errno = EIO, NULL;
    return ((DIR *(*)(const char *))dlsym(RTLD_NEXT, "opendir"))(path);
}
int access(const char *path, int mode)
{
    if (is("OPEN", path)) return errno = EIO, -1;
    return ((int (*)(const char *, int))dlsym(RTLD_NEXT, "access"))(path, mode);
}
ssize_t read(int fd, void *data, size_t n)
{
    char link[64], path[4096] = "";
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    if (getenv("UNREAD") && readlink(link, path, sizeof(path) - 1) > 0 && is("UNREAD", path)) return errno = EIO, -1;
    return ((ssize_t (*)(int, void *, size_t))dlsym(RTLD_NEXT, "read"))(fd, data, n);
}
ssize_t __read_chk(int fd, void *data, size_t n, size_t size)
{
    return n > size ? (abort(), -1) : read(fd, data, n);
}
ssize_t pread(int fd, void *data, size_t n, off_t at)
{
    char link[64], path[4096] = "";
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    if (readlink(link, path, sizeof(path) - 1) > 0 && is("SHORT", path)) n = 1;
    return ((ssize_t (*)(int, void *, size_t, off_t))dlsym(RTLD_NEXT, "pread"))(fd, data, n, at);
}
int rename(const char *from, const char *to)
{
    if (is("FULL", to)) return errno = ENOSPC, -1;
    if (is("STUCK", to)) return errno = EROFS, -1;
    return ((int (*)(const char *, const char *))dlsym(RTLD_NEXT, "rename"))(from, to);
}
'''

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    run, data, roms, client, shim = tmp/"run", tmp/"data", tmp/"data/ROMS", tmp/"bird-scope", tmp/"cut.so"
    table = subprocess.run(["bash", ROOT/"tools/system/content-tuples.sh", ROOT/"kernel/rocknix/stock-root/run-content.sh"],
                           check=True, capture_output=True, text=True).stdout
    (tmp/"content-tuples.h").write_text(table)
    (tmp/"content-others.h").write_text(subprocess.run(
        ["bash", ROOT/"tools/system/content-tuples.sh", ROOT/"kernel/rocknix/stock-root/run-content.sh", "others"],
        check=True, capture_output=True, text=True).stdout)
    said = tmp/"said"
    for name, text in (("screen", f'printf "%s|" "$@" >{said}'), ("ask", f'printf "%s|" "$@" >>{tmp}/asked\nexit $(cat {tmp}/answer)'),
                       ("attach", f"mv {tmp}/late {tmp}/two/snes/Late.sfc")):
        (tmp/name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp/name).chmod(0o755)
    subprocess.run([CC, *CFLAGS, "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f'-DROMS="{roms}/"', f'-DPART_SCREEN="{tmp}/screen"', f'-DASK="{tmp}/ask"',
                    f'-DSECOND_DISK="{tmp}/disk"', f'-DSECOND_ATTACH="{tmp}/attach"', "-DSECOND_SECONDS=1", f"-I{tmp}", "-o", client,
                    f'-DPROVIDERS="{tmp}/cores/"', f'-DDS_PROFILE="{tmp}/drastic"', f'-DDS_PLAYERS="{tmp}/players/"',
                    ROOT/"tools/system/bird-scope.c", *LIBS], check=True)
    (tmp/"cut.c").write_text(CUT)
    subprocess.run([CC, "-shared", "-fPIC", "-o", shim, tmp/"cut.c", "-ldl"], check=True)
    (tmp/"bad.c").write_text(BAD)
    subprocess.run([CC, "-shared", "-fPIC", "-o", tmp/"bad.so", tmp/"bad.c", "-ldl"], check=True)
    plain = tmp/"plain"
    subprocess.run([CC, *CFLAGS, "-O1", "-w", f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f'-DROMS="{roms}/"', f"-I{tmp}",
                    f'-DPART_SCREEN="{tmp}/screen"', f'-DASK="{tmp}/ask"', f'-DPROVIDERS="{tmp}/cores/"', f'-DDS_PROFILE="{tmp}/drastic"',
                    f'-DDS_PLAYERS="{tmp}/players/"', "-o", plain, ROOT/"tools/system/bird-scope.c", *LIBS], check=True)

    def put(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def fresh():
        said.unlink(missing_ok=True)
        (tmp/"answer").write_text("1")
        for path in (run, data, tmp/"two", tmp/"drastic", tmp/"players"):
            shutil.rmtree(path, ignore_errors=True)
        for path in (run, data/"Saves", data/"States", data/"Bird/state", roms/"SNES/.sd2", roms/"NDS/.sd2", roms/"PS/.sd2"):
            path.mkdir(parents=True)
        for system, folder in (("SNES", "sfc"), ("NDS", "nds"), ("PS", "psx")):
            (tmp/"two"/folder).mkdir(parents=True)
            (roms/system/".sd2"/folder).symlink_to(tmp/"two"/folder)

    def start(path, cut=0, ok=True, bad=None, why=None, asked=None, answer=None):
        """What a start would use: (title, file), or None when it was cut. bad: one failure, see BAD.
        why: what the screen says when there is no start. asked: what the person is asked,
        with answer 0 for yes, 1 for no and 3 for a question that can't be shown."""
        said.unlink(missing_ok=True), (tmp/"asked").unlink(missing_ok=True)
        if answer is not None:
            (tmp/"answer").write_text(str(answer))
        env = dict(os.environ, LD_PRELOAD=str(shim), CUT=str(cut)) if cut else None
        if bad:
            env = dict(os.environ, LD_PRELOAD=str(tmp/"bad.so"), **bad)
        r = subprocess.run([plain if cut or bad else client, "owner", roms/path], capture_output=True, text=True, env=env, timeout=30)
        if cut and r.returncode == 99:
            return None
        # The runner's own words about a damaged file or a full card stay away after a 76 (game_notice).
        assert r.returncode == (0 if ok else 76), (r.returncode, r.stdout, r.stderr)
        shown = said.read_text() if said.exists() else ""
        question = (tmp/"asked").read_text() if (tmp/"asked").exists() else ""
        assert ok or shown or question, (r.stdout, r.stderr)
        assert not why or why in shown, (why, shown, question, r.stderr)
        asked = [asked] if isinstance(asked, str) else asked or []
        assert [q.split("|")[0] for q in question.split("confirm|")[1:]] == asked, (asked, question)
        if shown:
            _, title, text = shown.split("|")[:3]
            assert len(title) <= 33 and all(len(line) <= 52 for line in text.split("\n")) and text == text.upper(), shown
        return ok and tuple(r.stdout.splitlines())

    def files():
        return {str(p.relative_to(data)): p.read_text() for p in data.rglob("*")
                if p.is_file() and "ROMS/SNES" not in str(p) and "/." not in str(p.relative_to(data))}

    SFC, ONE = "SNES/.sd2/sfc/Shelf/Zelda.sfc", "SNES/Shelf/Zelda.sfc"
    SAVES, PS = (data/"Saves"/next(row.split('"')[9] for row in table.splitlines() if f'"{x}"' in row) for x in ("SNES", "PS"))

    # A folder of another name is mounted at the start of its
    # game, and saves go by the system's own name.
    if own_mounts():
        fresh()
        put(roms/"megadrive/Sonic.md", "a game")
        assert start("MD/.as/megadrive/Sonic.md") == ("MD/Sonic.md", str(roms/"MD/.as/megadrive/Sonic.md"))
        assert (roms/"MD/.as/megadrive/Sonic.md").read_text() == "a game"
        assert start("MD/.as/megadrive/Sonic.md")[0] == "MD/Sonic.md"      # mounted once, not again
        assert subprocess.run(["grep", "-c", "/MD/.as/megadrive", "/proc/self/mounts"],
                              capture_output=True, text=True).stdout.strip() == "1"
        assert not list(data.rglob(".games"))

        # Read-only for everybody. A computer's game saves onto its own disk, so
        # the process that becomes it, and no other, can write its folder.
        def write(path):
            return subprocess.run([client, "writable", roms/path, "--", "/bin/sh", "-c", 'echo saved >>"$0"', roms/path],
                                  capture_output=True, text=True).returncode
        put(roms/"amiga1200/Game.adf", "disk\n")
        assert start("AMIGA/.as/amiga1200/Game.adf")[0] == "AMIGA/Game.adf"
        assert write("AMIGA/.as/amiga1200/Game.adf") == 0
        assert (roms/"amiga1200/Game.adf").read_text() == "disk\nsaved\n"
        for path in ("AMIGA/.as/amiga1200/Game.adf", "MD/.as/megadrive/Sonic.md"):
            try:
                (roms/path).open("a").close()
                raise AssertionError(f"{path} can be written from outside the game")
            except OSError as error:
                assert error.errno == errno.EROFS, error
        assert write("MD/.as/megadrive/Sonic.md") != 0                     # a console's stays read-only
        subprocess.run(["umount", roms/"MD/.as/megadrive", roms/"AMIGA/.as/amiga1200"], check=True)

    # A card that never met another: nothing is looked at or written.
    fresh()
    put(roms/ONE, "game a")
    assert start(ONE) == (ONE, str(roms/ONE)) and not list(data.rglob(".games"))

    # The same game from the second card goes on with the same save, whichever
    # card it is on, and under another system's folder name.
    put(SAVES/ONE/"Zelda.srm", "forty hours")
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game a")
    assert start(SFC) == (ONE, str(roms/SFC))
    (roms/ONE).unlink()
    assert start(SFC)[0] == ONE
    put(roms/ONE, "game a")
    assert start(ONE)[0] == ONE

    # Another game of that name: its own place, the first one's stays as it is.
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    other = start(SFC)[0]
    assert re.fullmatch(re.escape(ONE) + "@[0-9a-f]{8}", other), other
    assert (SAVES/other/"Zelda.srm").read_text() == "forty hours"      # a newer version goes on
    put(SAVES/other/"Zelda.srm", "b's own")
    put(SAVES/ONE/"Zelda.srm", "forty-one hours")
    assert start(SFC)[0] == other and start(ONE)[0] == ONE
    assert (SAVES/other/"Zelda.srm").read_text() == "b's own"
    assert (SAVES/ONE/"Zelda.srm").read_text() == "forty-one hours"
    # Also with the first game gone from the first card.
    (roms/ONE).unlink()
    assert start(SFC)[0] == other

    # A game of the first card only was never written down. Once it is gone, a
    # second card's game of its name takes its saves, and they are copied aside.
    def kept(note):
        for _ in range(500):
            if note.exists() and int(note.read_text(), 16) == 1:
                return
            time.sleep(0.01)
        raise AssertionError("the old saves were not kept")

    STATES = data/"States"/next(row.split('"')[11] for row in table.splitlines() if '"SNES"' in row)
    fresh()
    put(roms/ONE, "game a")
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door")
    assert start(ONE)[0] == ONE and not list(data.rglob(".games"))
    (roms/ONE).unlink()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    assert start(SFC)[0] == ONE
    kept(data/"Saves/.games"/(ONE + "@was"))
    put(SAVES/ONE/"Zelda.srm", "b's own"), put(STATES/ONE/"Zelda.state.auto", "b's")
    assert start(SFC)[0] == ONE
    was = SAVES/(ONE + "@was")/"Zelda.srm", STATES/(ONE + "@was")/"Zelda.state.auto"
    assert [p.read_text() for p in was] == ["forty hours", "by the door"]
    # A copy that a cut stopped is finished later, and keeps what it had.
    def cut_off(note):
        """As a cut leaves it, also in a build without a note for each emulator."""
        shutil.rmtree(data/"Saves/.games/.emulators", ignore_errors=True)
        put(note, "%016x\n" % 2)
    was[1].unlink()
    cut_off(data/"Saves/.games"/(ONE + "@was"))
    assert start(SFC)[0] == ONE
    kept(data/"Saves/.games"/(ONE + "@was"))
    assert [p.read_text() for p in was] == ["forty hours", "b's"]
    # Someone else plays: their Saves and States are mounts, which no rename leaves (docs/PLAYERS.md).
    if own_mounts():
        shutil.move(STATES/ONE/"Zelda.state.auto", tmp/"kept-state")
        subprocess.run(["mount", "-t", "tmpfs", "tmpfs", data/"States"], check=True)
        put(STATES/ONE/"Zelda.state.auto", "theirs")
        (run/"player").write_text("2\n")
        cut_off(data/"Saves/.games"/(ONE + "@was"))
        assert start(SFC)[0] == ONE
        kept(data/"Saves/.games"/(ONE + "@was"))
        assert was[1].read_text() == "theirs"
        subprocess.run(["umount", data/"States"], check=True)
        (run/"player").unlink()
    # Nothing there, nothing kept.
    fresh()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    assert start(SFC)[0] == ONE and not list(data.rglob("*@was*"))
    # DS saves are single files.
    fresh()
    put(roms/"NDS/Mario.dsv", "stars"), put(tmp/"two/nds/Mario.nds", "game a")
    start("NDS/.sd2/nds/Mario.nds")
    kept(data/"Saves/.games/NDS/Mario.dsv@was")
    assert (roms/"NDS/Mario@was.dsv").read_text() == "stars"

    # other_saves.py asks before it puts an old card's save under a game's name: 0 yes, 3 no, 1 can't be read.
    def claim(path, code):
        said.unlink(missing_ok=True), (tmp/"asked").unlink(missing_ok=True)
        got = subprocess.run([client, "claim", roms/path], capture_output=True, text=True)
        assert got.returncode == code and not said.exists() and not (tmp/"asked").exists(), (path, got)
    DS = "NDS/.sd2/nds/Mario.nds"
    fresh()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game a"), put(tmp/"two/nds/Mario.nds", "game a")
    claim(SFC, 0), claim(SFC, 0), claim(DS, 0), claim(DS, 0)
    assert start(SFC)[0] == ONE and start(DS)[1] == str(roms/DS) and not list(data.rglob("*@*"))
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b"), put(tmp/"two/nds/Mario.nds", "game b")
    claim(SFC, 3), claim(DS, 3), claim("SNES/.sd2/sfc/Gone.sfc", 1), claim("NOWHERE/x.sfc", 1), claim("SNES/../x.sfc", 1)
    fresh()
    put(roms/ONE, "game a"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game a")
    claim(SFC, 0)
    assert not list(data.rglob(".games/SNES"))                          # the first card's game stays unwritten
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    claim(SFC, 3)
    # Saves of a game nobody wrote down: whose they are can't be said, so nothing joins them.
    for save, path in ((SAVES/ONE/"Zelda.srm", SFC), (roms/"NDS/Mario.dsv", DS), (STATES/ONE/"Zelda.state.auto", SFC)):
        fresh()
        put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b"), put(tmp/"two/nds/Mario.nds", "game b"), put(save, "whose?")
        claim(path, 3)
        assert save.read_text() == "whose?" and not list(data.rglob("*@*"))

    # Two games of one name on two cards that take turns.
    fresh()
    for turn in range(2):
        for game in "ab":
            put(tmp/"two/sfc/Shelf/Zelda.sfc", "game " + game)
            title = start(SFC)[0]
            if not turn:
                put(SAVES/title/"Zelda.srm", game)
            assert (SAVES/title/"Zelda.srm").read_text() == game

    # Discs whose list reads the same differ by what it names.
    fresh()
    cue = 'FILE "Track.bin" BINARY\n'
    put(roms/"PS/Game.cue", cue), put(roms/"PS/Track.bin", "disc a")
    put(tmp/"two/psx/Game.cue", cue), put(tmp/"two/psx/Track.bin", "disc b")
    assert "@" in start("PS/.sd2/psx/Game.cue")[0]
    put(tmp/"two/psx/Track.bin", "disc a")
    assert "@" not in start("PS/.sd2/psx/Game.cue")[0]
    put(tmp/"two/psx/List.m3u", "#EXTM3U\r\nGame.cue\r\n")
    assert start("PS/.sd2/psx/List.m3u")[0] == "PS/List.m3u"

    # DS saves lie together and go by the file's name.
    fresh()
    put(roms/"NDS/Mario.dsv", "stars")
    put(tmp/"two/nds/deep/Mario.nds", "game a")
    assert start("NDS/.sd2/nds/deep/Mario.nds")[1] == str(roms/"NDS/.sd2/nds/deep/Mario.nds")
    put(tmp/"two/nds/deep/Mario.nds", "game b")
    for _ in range(2):
        link = Path(start("NDS/.sd2/nds/deep/Mario.nds")[1])
        assert re.fullmatch(r"Mario@[0-9a-f]{8}\.nds", link.name) and link.read_text() == "game b"
        assert (roms/"NDS"/(link.stem + ".dsv")).read_text() == "stars" == (roms/"NDS/Mario.dsv").read_text()

    # Stopped before each change: no save is lost, and the next start is right.
    cut = 1
    while True:
        fresh()
        put(roms/ONE, "game a")
        put(SAVES/ONE/"Zelda.srm", "forty hours")
        put(SAVES/ONE/"Zelda.rtc", "clock")
        put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
        done = start(SFC, cut)
        assert (SAVES/ONE/"Zelda.srm").read_text() == "forty hours"
        title = start(SFC)[0]
        assert "@" in title and (SAVES/title/"Zelda.srm").read_text() == "forty hours"
        assert (SAVES/title/"Zelda.rtc").read_text() == "clock"
        assert not (data/"Saves/.bird-adopt").exists()
        if done:
            break
        cut += 1
    assert cut > 8, cut

    # The same with the first game gone: the copy of its saves is made in the end,
    # and before that nobody but the copy's own start has a claim to them.
    def cut_copy(cut):
        fresh()
        put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door")
        put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
        done = start(SFC, cut)
        assert start(SFC)[0] == ONE
        kept(data/"Saves/.games"/(ONE + "@was"))
        assert [p.read_text() for p in was] == ["forty hours", "by the door"], cut
        return done
    for cut in range(1, 100):
        if cut_copy(cut):
            break
    assert cut > 8, cut

    # The start that takes the name is cut, and the first game comes back and is played before another one.
    for cut in range(1, 100):
        fresh()
        put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door")
        put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
        done = start(SFC, cut)
        if done:
            break
        put(roms/ONE, "game a")
        if start(ONE)[0] == ONE and not (data/"Saves/.games"/ONE).exists():
            put(SAVES/ONE/"Zelda.srm", "fifty hours"), put(STATES/ONE/"Zelda.state.auto", "at the boss")
            (roms/ONE).unlink()
            assert start(SFC)[0] == ONE
            kept(data/"Saves/.games"/(ONE + "@was"))
            put(SAVES/ONE/"Zelda.srm", "b's own"), put(STATES/ONE/"Zelda.state.auto", "b's")
            held = set(files().values())
            assert {"fifty hours", "at the boss"} <= held, (cut, held)

    # A copy that stands still: a start with nothing to copy goes on, one whose old
    # saves are to be copied waits before its game can write over them.
    def waits(change=None):
        with open(run/"save-was.lock", "a") as copying:
            fcntl.flock(copying, fcntl.LOCK_EX)
            assert start("SNES/.sd2/sfc/Shelf/Other.sfc")
            late = subprocess.Popen([client, "owner", roms/SFC], stdout=subprocess.PIPE, text=True)
            try:
                late.communicate(timeout=0.5)
                raise AssertionError("it did not wait")
            except subprocess.TimeoutExpired:
                assert not (SAVES/(ONE + "@was")).exists()
            if change:
                change()
        assert late.communicate(timeout=30)[0].splitlines()[0] == ONE and late.returncode == 0
    fresh()
    note = data/"Saves/.games"/(ONE + "@was")
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    put(tmp/"two/sfc/Shelf/Other.sfc", "game c")
    waits()
    kept(note)
    assert (SAVES/(ONE + "@was")/"Zelda.srm").read_text() == "forty hours"
    # Started again during its first copy: once that is through, nothing is left to do.
    shutil.rmtree(SAVES/(ONE + "@was"))
    emulator = data/"Saves/.games/.emulators"/SAVES.name/(ONE + "@was")
    cut_off(note)
    waits(lambda: put(emulator, f"{1:016x}\n"))
    assert not (SAVES/(ONE + "@was")).exists()

    # A card that fails between two files of a disc: no start, and no name taken
    # with a mark that the whole disc does not have. A track that was never
    # there is the emulator's to report. A folder of the game's name is no game.
    fresh()
    put(tmp/"two/psx/Game.cue", 'FILE "Track.bin" BINARY\n')
    (tmp/"two/psx/Track.bin").symlink_to("Track.bin")       # can't be opened, as after an I/O error
    start("PS/.sd2/psx/Game.cue", ok=False, why="THE GAME CAN'T BE READ")
    assert not list(data.rglob(".games/PS/*"))
    (tmp/"two/psx/Track.bin").unlink()
    (roms/"PS/Game.cue").mkdir()
    assert start("PS/.sd2/psx/Game.cue")[0] == "PS/Game.cue"
    # The first card's game is there and can't be read: nobody takes its saves.
    fresh()
    (roms/ONE).parent.mkdir()
    (roms/ONE).symlink_to("Zelda.sfc")
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    start(SFC, ok=False, asked="WHOSE SAVES ARE THESE?")
    assert not list(data.rglob(".games/SNES/*"))
    # The person can go on with a copy, and the first card's saves are nobody's from now on.
    title = start(SFC, asked="WHOSE SAVES ARE THESE?", answer=0)[0]
    assert "@" in title and (SAVES/title/"Zelda.srm").read_text() == "forty hours" == (SAVES/ONE/"Zelda.srm").read_text()
    assert start(SFC)[0] == title

    # ---- What the review of every way to lose a save found (2026-12-26) ----

    # Two players' DS saves: each one's own is kept and copied, also in an old card's real folder.
    TWO, TAGGED = data/"Bird/players/2/nds", re.compile(r"Pair@[0-9a-f]{8}\.nds")
    def real(folder):
        (tmp/"players/2/drastic").mkdir(parents=True)
        (tmp/"players/2/drastic/backup").symlink_to(folder)
    def old_card(folder):
        folder.mkdir(parents=True)
    for theirs, place in ((TWO, None), (TWO, real), (tmp/"players/2/drastic/backup", old_card)):
        fresh()
        if place:
            place(theirs) if place is old_card else (TWO.mkdir(parents=True), place(TWO))
        put(run/"player", "2\n")
        put(roms/"NDS/Pair.dsv", "one"), put(theirs/"Pair.dsv", "two")
        put(data/"Bird/players/2/savestates/nds/Pair_0.dss", "two's slot"), put(roms/"savestates/nds/Pair_0.dss", "one's slot")
        put(tmp/"two/nds/Pair.nds", "game a")
        assert start("NDS/.sd2/nds/Pair.nds")[1] == str(roms/"NDS/.sd2/nds/Pair.nds")
        kept(data/"Saves/.games/NDS/Pair.dsv@was")
        assert (theirs/"Pair@was.dsv").read_text() == "two"
        assert (data/"Bird/players/2/savestates/nds/Pair@was_0.dss").read_text() == "two's slot"
        put(tmp/"two/nds/Pair.nds", "game b")
        link = Path(start("NDS/.sd2/nds/Pair.nds")[1])
        assert TAGGED.fullmatch(link.name) and (theirs/(link.stem + ".dsv")).read_text() == "two"
        assert [p.name for p in (roms/"NDS").glob("*.dsv")] == ["Pair.dsv"] and (roms/"NDS/Pair.dsv").read_text() == "one"
        assert not list((roms/"savestates/nds").glob("*@*"))
    # Two different saves in the two places, or nobody knows who plays: nothing starts, nothing changes.
    put(TWO/"Pair.dsv", "another")
    put(tmp/"two/nds/Pair.nds", "game c")
    before = files()
    start("NDS/.sd2/nds/Pair.nds", ok=False, why="TWO SAVES OF THIS GAME")
    put(run/"player", "-\n")
    start("NDS/.sd2/nds/Pair.nds", ok=False, why="WHO IS PLAYING?")
    assert files() == before

    # Two DS games of one name on the first card. The index says so before the menu shows both. Whose
    # the old save is can't be told, so each gets a copy of it and nobody writes the old one again.
    def pair():
        fresh()
        put(roms/"NDS/A/Pair.nds", "game a"), put(roms/"NDS/B/Pair.nds", "game b"), put(roms/"NDS/Else.nds", "game")
        put(roms/"NDS/Pair.dsv", "stars"), put(roms/"savestates/nds/Pair_3.dss", "slot"), put(roms/"savestates/nds/Pair of_1.dss", "no")
        put(data/"Bird/library/same-name/NDS/Pair.dsv", "")
    def whole(links):
        assert (roms/"NDS/Pair.dsv").read_text() == "stars" and (roms/"savestates/nds/Pair_3.dss").read_text() == "slot"
        for link in links:
            assert TAGGED.fullmatch(link.name), link
            assert (roms/"NDS"/(link.stem + ".dsv")).read_text() == "stars"
            assert (roms/"savestates/nds"/(link.stem + "_3.dss")).read_text() == "slot"
    pair()
    links = [Path(start(f"NDS/{x}/Pair.nds")[1]) for x in "AB"]
    assert links[0] != links[1] and [p.read_text() for p in links] == ["game a", "game b"]
    whole(links)
    assert start("NDS/Else.nds")[1] == str(roms/"NDS/Else.nds") and len(list((roms/"savestates/nds").glob("Pair of*"))) == 1
    for link, text in zip(links, ("a's", "b's")):
        put(roms/"NDS"/(link.stem + ".dsv"), text)
    shutil.rmtree(data/"Bird/library")          # the list can go, what was decided stays
    assert [Path(start(f"NDS/{x}/Pair.nds")[1]) for x in "AB"] == links
    assert [(roms/"NDS"/(p.stem + ".dsv")).read_text() for p in links] == ["a's", "b's"]
    # Another player's saves were shared as well.
    pair()
    put(run/"player", "2\n")
    put(TWO/"Pair.dsv", "theirs")
    links = [Path(start(f"NDS/{x}/Pair.nds")[1]) for x in "AB"]
    assert links[0] != links[1] and all((TWO/(p.stem + ".dsv")).read_text() == "theirs" for p in links)
    for cut in range(1, 200):
        pair()
        done = start("NDS/A/Pair.nds", cut)
        whole([Path(start(f"NDS/{x}/Pair.nds")[1]) for x in "AB"])
        if done:
            break
    assert cut > 8, cut

    # Each emulator has saves of its own, so each one's old saves are looked after.
    GB, GBS, GBB = "GB/.sd2/gb/Pair.gb", data/"Saves/gambatte_p2/GB/Pair.gb", data/"Saves/mgba_p2/GB/Pair.gb"
    def other_core(path, **how):
        """The start with mGBA chosen for this game."""
        put(tmp/"cores/mgba_libretro.so", "core"), put(tmp/"cores/mgba_libretro.info", "info")
        put(data/"Bird/state/save-profile", "bird-saves-v1\n")
        choice = data/"Bird/state/play-choices"
        put(choice, f"{roms/path}\tmgba\t-\n")
        try:
            return start(path, **how)
        finally:
            choice.unlink()
    def gb():
        fresh()
        (roms/"GB/.sd2").mkdir(parents=True), (tmp/"two/gb").mkdir(), (roms/"GB/.sd2/gb").symlink_to(tmp/"two/gb")
        put(tmp/"two/gb/Pair.gb", "game b"), put(GBS/"Pair.srm", "gambatte"), put(GBB/"Pair.srm", "mgba")
    gb()
    put(roms/"GB/Pair.gb", "game a")
    title = start(GB)[0]
    assert "@" in title and (GBS.parent.parent/title/"Pair.srm").read_text() == "gambatte"
    assert other_core(GB)[0] == title and (GBB.parent.parent/title/"Pair.srm").read_text() == "mgba"
    # A note of a build before 23 names no emulator. One that has a save there is left alone.
    shutil.rmtree(data/"Saves/.games/.emulators")
    put(data/"Saves/.games"/title, "%016x\n" % 1)
    shutil.rmtree(GBB.parent.parent/title)
    put(GBS.parent.parent/title/"Pair.srm", "played on"), put(GBS/"Pair.srm", "a went on"), put(GBS/"Pair.rtc", "a's clock")
    assert start(GB)[0] == title and sorted(p.name for p in (GBS.parent.parent/title).iterdir()) == ["Pair.srm"]
    assert (GBS.parent.parent/title/"Pair.srm").read_text() == "played on"
    assert other_core(GB)[0] == title and (GBB.parent.parent/title/"Pair.srm").read_text() == "mgba"
    # The same for what is kept of a game nobody can name, also if only the other emulator has a save.
    for both in True, False:
        gb()
        if not both:
            shutil.rmtree(GBS)
        assert start(GB)[0] == "GB/Pair.gb"
        if both:
            kept(data/"Saves/.games/GB/Pair.gb@was")
        put(GBS/"Pair.srm", "b's own")
        assert other_core(GB)[0] == "GB/Pair.gb"
        kept(data/"Saves/.games/.emulators/mgba_p2/GB/Pair.gb@was")
        assert (data/"Saves/mgba_p2/GB/Pair.gb@was/Pair.srm").read_text() == "mgba"
        assert start(GB)[0] == "GB/Pair.gb"
        assert not both or (data/"Saves/gambatte_p2/GB/Pair.gb@was/Pair.srm").read_text() == "gambatte"

    # No room for the copy of the old save: no start, and the old save is what a later copy finds.
    fresh()
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door")
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    start(SFC, ok=False, bad={"FULL": "@was/"}, why="NO ROOM FOR A COPY")
    assert not (data/"Saves/.games"/ONE).exists()
    assert start(SFC)[0] == ONE
    kept(data/"Saves/.games"/(ONE + "@was"))
    assert [p.read_text() for p in was] == ["forty hours", "by the door"]
    # The states' copy failed after the game began, and the game wrote its own: that is not the old one.
    fresh()
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door"), put(STATES/ONE/"Zelda.state1", "old slot")
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    assert start(SFC, bad={"FULL": "@was/Zelda.state"})[0] == ONE
    with open(run/"save-was.lock") as copying:
        fcntl.flock(copying, fcntl.LOCK_EX)
    assert int((data/"Saves/.games"/(ONE + "@was")).read_text(), 16) == 2 and was[0].read_text() == "forty hours"
    time.sleep(0.02)
    put(SAVES/ONE/"Zelda.srm", "b's own"), put(STATES/ONE/"Zelda.state.auto", "b's")
    assert start(SFC)[0] == ONE
    kept(data/"Saves/.games"/(ONE + "@was"))
    assert was[0].read_text() == "forty hours" and [p.name for p in was[1].parent.iterdir()] == ["Zelda.state1"]
    assert int((data/"Saves/.games/.emulators"/SAVES.name/(ONE + "@was")).read_text(), 16) == 3
    # The note keeps its time, so another emulator's first start still knows which saves are older.
    assert (data/"Saves/.games"/(ONE + "@was")).stat().st_mtime_ns < (STATES/ONE/"Zelda.state.auto").stat().st_mtime_ns

    # The first card's game comes back after another one took its name: it finds its own saves.
    put(roms/ONE, "game a")
    title = start(ONE)[0]
    assert "@" in title and (SAVES/title/"Zelda.srm").read_text() == "forty hours"

    # A note that can't be read says nothing: no start, and nothing is written.
    fresh()
    put(roms/ONE, "game a"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b"), put(SAVES/ONE/"Zelda.srm", "a's")
    title = start(SFC)[0]
    put(roms/ONE, "game c")
    before = files()
    for path in ONE, SFC:
        start(path, ok=False, bad={"OPEN": ".games/" + ONE}, asked="WHOSE SAVES ARE THESE?")
        start(path, ok=False, bad={"UNREAD": ".games/" + ONE}, asked="WHOSE SAVES ARE THESE?")
        start(path, ok=False, bad={"OPEN": ".games/" + ONE}, asked="WHOSE SAVES ARE THESE?", answer=3, why="WHOSE SAVES ARE THESE?")
    assert files() == before and "@" in start(ONE)[0]
    # A damaged one gives the name to nobody.
    put(data/"Saves/.games"/ONE, "")
    put(roms/ONE, "game a")
    titles = [start(path)[0] for path in (ONE, SFC)]
    assert titles[1] == title and "@" in titles[0] and (SAVES/titles[0]/"Zelda.srm").read_text() == "a's"

    # A short read is no other game.
    fresh()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    assert start(SFC)[0] == ONE
    before = files()
    start(SFC, ok=False, bad={"SHORT": "Zelda.sfc"}, why="THE GAME CAN'T BE READ")
    assert files() == before and not list(data.rglob("*@*"))

    # A track that is gone for now makes no other game of a disc, and gives it no other place.
    fresh()
    put(tmp/"two/psx/Game.cue", cue), put(tmp/"two/psx/Track.bin", "disc a")
    assert start("PS/.sd2/psx/Game.cue")[0] == "PS/Game.cue"
    (tmp/"two/psx/Track.bin").rename(tmp/"two/psx/away")
    start("PS/.sd2/psx/Game.cue", ok=False, why="A FILE OF THIS GAME IS MISSING")
    assert not list(data.rglob("*@*"))
    (tmp/"two/psx/away").rename(tmp/"two/psx/Track.bin")
    assert start("PS/.sd2/psx/Game.cue")[0] == "PS/Game.cue"
    # One that was always gone takes no name, and starts only where no save has it.
    fresh()
    put(tmp/"two/psx/Game.cue", cue)
    assert [start("PS/.sd2/psx/Game.cue")[0] for _ in range(2)] == ["PS/Game.cue"] * 2
    assert not list(data.rglob(".games"))
    put(PS/"PS/Game.cue/Game.srm", "whose")
    start("PS/.sd2/psx/Game.cue", ok=False, why="A FILE OF THIS GAME IS MISSING")
    assert not list(data.rglob(".games"))

    # ---- What the second reading of the repairs asked for (2026-12-26) ----

    # A list's first file is the name after FILE, with TITLE before it, and what an .m3u says before "|".
    DISC, LIST = "PS/.sd2/psx/Game.cue", "PS/.sd2/psx/Set.m3u"
    titled = 'PERFORMER "x"\r\nTITLE "Game"\r\nfile "Track.bin" BINARY\r\n'
    fresh()
    put(roms/"PS/Game.cue", titled), put(roms/"PS/Track.bin", "disc a")
    put(tmp/"two/psx/Game.cue", titled), put(tmp/"two/psx/Track.bin", "disc b")
    assert "@" in start(DISC)[0] and start("PS/Game.cue")[0] == "PS/Game.cue"
    for named, track in ("Track.bin|Disc 1", "Track.bin"), ("\ufeff#EXTM3U\r\nsub\\Track.bin|Disc 1", "sub/Track.bin"), ("Game.bin", "Set.bin"):
        fresh()
        put(tmp/"two/psx/Set.m3u", named + "\r\n"), put(PS/"PS/Set.m3u/Set.srm", "saved")
        put(tmp/"two/psx"/track, "disc a")
        assert start(LIST)[0] == "PS/Set.m3u"
        put(tmp/"two/psx"/track, "disc b")
        assert "@" in start(LIST)[0], named
    # A mark made with the old reading, by a build up to 22, is still this game's.
    def old_mark(cue_text):
        """What build 22 wrote: the list, and a file of the title's name that is not there."""
        mark = 0xcbf29ce484222325
        def mix(data):
            nonlocal mark
            for byte in data:
                mark = (mark ^ byte) * 0x100000001b3 % 2**64
        mix(len(cue_text).to_bytes(8, "little"))
        for _ in range(8):
            mix(cue_text)
        mix(bytes(8))
        return mark
    mark = old_mark(titled.encode())
    fresh()
    (tmp/"two/psx/Game.cue").write_bytes(titled.encode()), put(tmp/"two/psx/Track.bin", "disc a")
    put(data/"Saves/.games/PS/Game.cue", "%016x\n" % mark)
    assert start(DISC)[0] == "PS/Game.cue"
    assert int((data/"Saves/.games/PS/Game.cue").read_text(), 16) != mark       # known better from now on
    tag = "@%08x" % ((mark ^ mark >> 32) & 0xffffffff)
    put(data/"Saves/.games/PS/Game.cue", "%016x\n" % 77)
    put(data/f"Saves/.games/PS/Game.cue{tag}", "%016x\n" % 1), put(PS/f"PS/Game.cue{tag}/Game.srm", "played")
    assert start(DISC)[0] == "PS/Game.cue" + tag and (PS/f"PS/Game.cue{tag}/Game.srm").read_text() == "played"

    # An old save that can't be read: the person may start without it, and it stays on the card.
    for bad in {"OPEN": ONE + "/Zelda.srm"}, {"UNREAD": ONE + "/Zelda.srm"}:
        for owner in True, False:       # another game's place on the first card, or saves nobody can name
            fresh()
            if owner:
                put(roms/ONE, "game a")
            put(SAVES/ONE/"Zelda.srm", "forty hours"), put(SAVES/ONE/"Zelda.rtc", "clock"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
            for answer in 1, 3:
                start(SFC, ok=False, bad=bad, asked="OLD SAVES CAN'T BE READ", answer=answer, why=answer == 3 and "OLD SAVES CAN'T BE READ")
            # A yes to that is no yes to a full card.
            if not owner:
                start(SFC, ok=False, bad={**bad, "FULL": title + "/Zelda.rtc"}, asked="OLD SAVES CAN'T BE READ", answer=0, why="NO ROOM FOR A COPY")
            title = start(SFC, bad=bad, asked="OLD SAVES CAN'T BE READ", answer=0)[0]
            assert "@" in title and "@was" not in title and not (SAVES/title/"Zelda.srm").exists(), title
            assert (SAVES/title/"Zelda.rtc").read_text() == "clock"             # what could be read came along
            assert (SAVES/ONE/"Zelda.srm").read_text() == "forty hours"
            put(SAVES/title/"Zelda.srm", "b's own")
            assert start(SFC, bad=bad)[0] == title == start(SFC)[0] and (SAVES/title/"Zelda.srm").read_text() == "b's own"
    # The name is this game's already, and it is another emulator's old save.
    gb()
    put(data/"States/mgba_p2_s1/GB/Pair.gb/Pair.state", "theirs")
    assert start(GB)[0] == "GB/Pair.gb"
    kept(data/"Saves/.games/GB/Pair.gb@was")
    unread = {"OPEN": "mgba_p2/GB/Pair.gb/Pair.srm"}
    other_core(GB, ok=False, bad=unread, asked="OLD SAVES CAN'T BE READ")
    assert other_core(GB, bad=unread, asked="OLD SAVES CAN'T BE READ", answer=0)[0] == "GB/Pair.gb"
    state = data/"States/mgba_p2_s1/GB/Pair.gb/Pair.state"
    assert (GBB/"Pair.srm.bird-1").read_text() == "mgba" and not (GBB/"Pair.srm").exists()
    # Only that file. What can be read stays, and is copied as ever.
    note = data/"Saves/.games/.emulators/mgba_p2/GB/Pair.gb@was"
    for _ in range(500):
        if note.exists() and int(note.read_text(), 16) == 3:
            break
        time.sleep(0.01)
    assert state.read_text() == "theirs" == (state.parent.parent/"Pair.gb@was/Pair.state").read_text()
    put(GBB/"Pair.srm", "b's own")
    assert other_core(GB)[0] == "GB/Pair.gb" and (GBB/"Pair.srm").read_text() == "b's own"
    # What this game wrote since it has the name is nobody's old save, readable or not, and never moves.
    gb()
    assert start(GB)[0] == "GB/Pair.gb"
    kept(data/"Saves/.games/GB/Pair.gb@was")
    time.sleep(0.02)
    put(GBB/"Pair.rtc", "b's clock")
    assert other_core(GB, bad=unread, asked="OLD SAVES CAN'T BE READ", answer=0)[0] == "GB/Pair.gb"
    assert sorted(p.name for p in GBB.iterdir()) == ["Pair.rtc", "Pair.srm.bird-1"]
    gb()
    assert start(GB)[0] == "GB/Pair.gb"
    kept(data/"Saves/.games/GB/Pair.gb@was")
    time.sleep(0.02)
    put(GBB/"Pair.srm", "b's own")
    assert other_core(GB, bad=unread)[0] == "GB/Pair.gb" and (GBB/"Pair.srm").read_text() == "b's own"

    # A yes to one question is none to the next.
    fresh()
    put(roms/ONE, "game a"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b"), put(SAVES/ONE/"Zelda.srm", "a's")
    start(ONE), put(data/"Saves/.games"/ONE, "%016x\n" % 77)
    both = {"OPEN": ".games/" + ONE, "UNREAD": ONE + "/Zelda.srm"}
    title = start(SFC, bad=both, asked=["WHOSE SAVES ARE THESE?", "OLD SAVES CAN'T BE READ"], answer=0)[0]
    assert "@" in title and not (SAVES/title/"Zelda.srm").exists() and (SAVES/ONE/"Zelda.srm").read_text() == "a's"

    # A card that takes no writes, which is not a full one.
    fresh()
    put(roms/ONE, "game a"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b"), put(SAVES/ONE/"Zelda.srm", "a's")
    start(SFC, ok=False, bad={"STUCK": "Zelda.srm"}, why="THE CARD CAN'T BE WRITTEN")
    start(SFC, ok=False, bad={"FULL": ".games/"}, why="NO ROOM FOR A COPY")
    start(SFC, ok=False, bad={"STUCK": ".games/"}, why="THE CARD CAN'T BE WRITTEN")

    # A card that is really full, or nearly: nothing starts, nothing is half there, and with room it all goes well.
    if own_mounts():
        for free in 0, 4096, 40960:
            for claim in False, True:
                fresh()
                subprocess.run(["mount", "-t", "tmpfs", "-o", "size=1m", "tmpfs", data], check=True)
                try:
                    (roms/"SNES/.sd2").mkdir(parents=True), (roms/"SNES/.sd2/sfc").symlink_to(tmp/"two/sfc")
                    (data/"Bird/state").mkdir(parents=True), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
                    if not claim:
                        put(roms/ONE, "game a")
                    put(SAVES/ONE/"Zelda.srm", "s" * 65536), put(STATES/ONE/"Zelda.state", "t" * 65536)
                    space = os.statvfs(data)
                    with open(data/"fill", "wb") as fill:
                        fill.write(bytes(max(0, space.f_bavail * space.f_frsize - free)))
                    start(SFC, ok=False, why="NO ROOM FOR A COPY")
                    assert (SAVES/ONE/"Zelda.srm").read_text() == "s" * 65536
                    half = [p for p in data.rglob("*") if p.is_file() and ("@" in str(p.parent) or p.name == ".bird-adopt")]
                    assert not half, (free, claim, half)
                    (data/"fill").unlink()
                    subprocess.run(["mount", "-o", "remount,size=4m", data], check=True)
                    title = start(SFC)[0]
                    assert ("@" in title) != claim
                    if claim:
                        kept(data/"Saves/.games"/(ONE + "@was"))
                    assert (SAVES/(ONE + "@was" if claim else title)/"Zelda.srm").read_text() == "s" * 65536
                finally:
                    subprocess.run(["umount", data], check=True)

    # A DS game's file replaced by a newer version of it: its saves are what the new one starts with.
    def ds(folder):
        link = Path(start(f"NDS/{folder}/Pair.nds")[1])
        return roms/"NDS"/(link.stem + ".dsv"), roms/"savestates/nds"/(link.stem + "_3.dss")
    def list_pair(*folders):
        put(data/"Bird/library/same-name/NDS/Pair.dsv", "".join(f"NDS/{x}/Pair.nds\n" for x in folders))
    pair(), list_pair("A", "B")
    (a, slot), (b, _) = ds("A"), ds("B")
    put(a, "a's"), put(slot, "a's slot"), put(b, "b's")
    put(roms/"NDS/A/Pair.nds", "game a, version 2")
    new, new_slot = ds("A")
    assert new not in (a, b) and new.read_text() == "a's" and new_slot.read_text() == "a's slot"
    put(new, "further")
    put(roms/"NDS/A/Pair.nds", "game a, version 3")
    assert ds("A")[0].read_text() == "further" and a.read_text() == "a's" and ds("B")[0] == b
    put(roms/"NDS/A/Pair.nds", "game a")        # the first one again has its own
    assert ds("A")[0] == a and a.read_text() == "a's"
    # Not when the old one only moved, and another game of the name has its folder now.
    pair(), list_pair("A", "B")
    (a, _), (b, _) = ds("A"), ds("B")
    put(a, "a's")
    (roms/"NDS/C").mkdir(), (roms/"NDS/A/Pair.nds").rename(roms/"NDS/C/Pair.nds")
    put(roms/"NDS/A/Pair.nds", "game c"), list_pair("A", "B", "C")
    c = ds("A")[0]
    assert c not in (a, b) and c.read_text() == "stars" and ds("C")[0] == a and a.read_text() == "a's"
    # A folder of another name : the list says where the file really lies.
    if own_mounts():
        pair(), put(roms/"ds/E/Pair.nds", "game e")
        put(data/"Bird/library/same-name/NDS/Pair.dsv", "NDS/A/Pair.nds\nds/E/Pair.nds\n")
        try:
            e = ds(".as/ds/E")[0]
            put(e, "e's")
            assert any("ds/E/Pair.nds" in p.read_text() and ".as" not in p.read_text()
                       for p in (data/"Saves/.games").rglob("Pair.dsv@*"))
            put(roms/"ds/E/Pair.nds", "game e, version 2")
            assert ds(".as/ds/E")[0].read_text() == "e's" and ds("A")[0].read_text() == "stars"
        finally:
            subprocess.run(["umount", roms/"NDS/.as/ds"], check=True)
    # The one that moved is replaced there before it was started there: it still has its path.
    pair(), list_pair("A", "B")
    put(ds("A")[0], "a's")
    (roms/"NDS/C").mkdir(), (roms/"NDS/A/Pair.nds").rename(roms/"NDS/C/Pair.nds")
    put(roms/"NDS/A/Pair.nds", "game c"), list_pair("A", "B", "C")
    assert ds("A")[0].read_text() == "stars"
    put(roms/"NDS/C/Pair.nds", "game a, version 2")
    assert ds("C")[0].read_text() == "a's"
    # The same in folders that keep their own names, of which only the one in play is shown.
    if own_mounts():
        pair()
        shown = ("ds", "nintendo ds")
        def shown_ds(folder):
            link = Path(start(f"NDS/.as/{folder}/Pair.nds")[1])
            return roms/"NDS"/(link.stem + ".dsv")
        def list_shown(*folders):
            put(data/"Bird/library/same-name/NDS/Pair.dsv", "".join(f"{x}/Pair.nds\n" for x in folders))
        put(roms/"ds/Pair.nds", "game a"), list_shown("NDS/B", "ds")
        a = shown_ds("ds")
        b = ds("B")[0]
        assert a != b
        put(a, "a's")
        put(roms/"ds/Pair.nds", "game a, version 2")
        assert shown_ds("ds").read_text() == "a's"
        put(roms/"ds/Pair.nds", "game a")
        assert shown_ds("ds") == a
        (roms/"nintendo ds").mkdir(), (roms/"ds/Pair.nds").rename(roms/"nintendo ds/Pair.nds")
        put(roms/"ds/Pair.nds", "game c"), list_shown("NDS/B", "ds", "nintendo ds")
        c = shown_ds("ds")
        assert c not in (a, b) and c.read_text() == "stars" and shown_ds("nintendo ds") == a
        for folder in shown:
            subprocess.run(["umount", roms/"NDS/.as"/folder], check=True)
            shutil.rmtree(roms/folder)
    # The notes can't be listed: nobody knows, and that is not "none".
    put(roms/"NDS/B/Pair.nds", "game b, version 2")
    start("NDS/B/Pair.nds", ok=False, bad={"NODIR": ".emulators/nds/NDS"}, asked="WHOSE SAVES ARE THESE?", answer=1)
    link = Path(start("NDS/B/Pair.nds", bad={"NODIR": ".emulators/nds/NDS"}, asked="WHOSE SAVES ARE THESE?", answer=0)[1])
    assert (roms/"NDS"/(link.stem + ".dsv")).read_text() == "stars"
    # Nobody can tell while the moved one can't be read: the person says.
    for answer, want in (0, "a's"), (1, "stars"):
        pair(), list_pair("A", "B")
        put(ds("A")[0], "a's")
        (roms/"NDS/C").mkdir(), (roms/"NDS/A/Pair.nds").rename(roms/"NDS/C/Pair.nds")
        put(roms/"NDS/A/Pair.nds", "game c"), list_pair("A", "B", "C")
        link = Path(start("NDS/A/Pair.nds", bad={"SHORT": "NDS/C/Pair.nds"}, asked="A NEW VERSION OF THE GAME?", answer=answer)[1])
        assert (roms/"NDS"/(link.stem + ".dsv")).read_text() == want
    # A cut at any point of it only repeats it.
    for cut in range(1, 200):
        pair(), list_pair("A", "B")
        a = ds("A")[0]
        put(a, "a's")
        put(roms/"NDS/A/Pair.nds", "game a, version 2")
        done = start("NDS/A/Pair.nds", cut)
        assert ds("A")[0].read_text() == "a's" == a.read_text(), cut
        if done:
            break
    assert cut > 8, cut
    # The same for a first card's game whose name another card's game has.
    fresh()
    put(roms/ONE, "game a"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b"), start(SFC)
    (roms/ONE).unlink(), put(roms/ONE, "a, version 2"), put(SAVES/ONE/"Zelda.srm", "one")
    title = start(ONE)[0]
    put(SAVES/title/"Zelda.srm", "two"), put(roms/ONE, "a, version 3")
    title = start(ONE)[0]
    assert (SAVES/title/"Zelda.srm").read_text() == "two" and (SAVES/ONE/"Zelda.srm").read_text() == "one"

    # A save that can't be kept apart is no permission to start.
    fresh()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game a")
    put(data/"Saves/.games", "in the way")
    start(SFC, ok=False, why="THE CARD CAN'T BE WRITTEN")
    fresh()
    start(SFC, ok=False, why="THE GAME CAN'T BE READ")

    # A game chosen before the card is attached, and one whose card is gone.
    def choose(path):
        said.unlink(missing_ok=True)
        request = run/"request"
        request.write_text(f"2\nx\nName\n{roms/path}\n")
        code = subprocess.run([client, "run", request], capture_output=True, timeout=30).returncode
        return code, said.exists() and said.read_text(), request.exists()

    fresh()
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert code == 76 and "SECOND CARD IS NOT IN" in text and not left
    (tmp/"disk").touch()
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert code == 76 and "NOT FOUND ON THE CARD" in text and not left
    (tmp/"two/snes").mkdir()
    (roms/"SNES/.sd2/snes").symlink_to(tmp/"two/snes")
    put(tmp/"late", "game")
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert (roms/"SNES/.sd2/snes/Late.sfc").exists() and not text and left, (code, text)
    # A card that doesn't answer: the menu comes back all the same.
    (roms/"SNES/.sd2/snes/Late.sfc").unlink()
    (tmp/"attach").write_text("#!/bin/sh\nexec sleep 25\n")
    began = time.monotonic()
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert code == 76 and "NO ANSWER FROM CARD 2" in text and not left, (code, text)
    assert 1 <= time.monotonic() - began < 10
print("PASS saves of games on a second card")
