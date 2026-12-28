#!/usr/bin/env python3
"""Saves stay in place through updates, going back, cuts and old folders."""
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from systemd_fixture import systemd_flags

ROOT = Path(__file__).resolve().parents[3]
CC, SYSTEMD_CFLAGS, SYSTEMD_LIBS = systemd_flags()
# Stop the process just before its Nth change to the card.
CUT = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static void step(void)
{
    static int left = -1;
    if (left < 0) left = atoi(getenv("CUT"));
    if (left && !--left) _exit(99);
}
#define NEXT(name) __typeof__(&name) next = (__typeof__(&name))dlsym(RTLD_NEXT, #name)
int rename(const char *a, const char *b)
{
    NEXT(rename);
    if (getenv("STUCK") && strstr(b, ".srm") == b + strlen(b) - 4) { errno = EIO; return -1; }
    step();
    return next(a, b);
}
/* The Nth name read from any folder of the card is an error instead. */
static DIR *run;
DIR *opendir(const char *path)
{
    NEXT(opendir);
    DIR *dir = next(path);
    if (!strcmp(strrchr(path, '/'), "/run")) run = dir;
    else if (dir == run) run = 0;
    return dir;
}
struct dirent *readdir(DIR *dir)
{
    static int left = -1;
    NEXT(readdir);
    if (left < 0) left = getenv("UNREAD") ? atoi(getenv("UNREAD")) : 0;
    if (left && dir != run && !--left) { close(creat(getenv("HIT"), 0600)); errno = EIO; return 0; }
    return next(dir);
}
int unlink(const char *a) { NEXT(unlink); step(); return next(a); }
int mkdir(const char *a, mode_t m) { NEXT(mkdir); step(); return next(a, m); }
int fsync(int fd) { NEXT(fsync); step(); return next(fd); }
int syncfs(int fd) { NEXT(syncfs); step(); return next(fd); }
ssize_t write(int fd, const void *p, size_t n) { NEXT(write); if (fd > 2) step(); return next(fd, p, n); }
int open(const char *path, int flags, ...)
{
    NEXT(open);
    va_list args;
    va_start(args, flags);
    int mode = flags & O_CREAT ? va_arg(args, int) : 0;
    va_end(args);
    if (flags & O_CREAT) step();
    return next(path, flags, mode);
}
'''


def build(core, n):
    return f"{core}_p1_{n:064x}_{n + 1000:064x}"


OLD, MID = 1, 2
QUIET = r'''
#define main scope_main
#include "bird-scope.c"
#undef main
int main(void) { saves_quiet(); return 0; }
'''
CHOOSE = r'''
#define main scope_main
#include "bird-scope.c"
#undef main
int main(int argc, char **argv)
{
    static struct game g;
    (void)argc;
    strcpy(g.path, argv[1]);
    for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
        if (!strcmp(tuples[i].folder, "GB"))
            g.tuple = &tuples[i];
    g.app = RETROARCH;
    apply_choice(&g);
    printf("%s %s %s%s\n", g.tuple->core, g.tuple->saves, perf_override ? perf_override : "-",
           all_extras ? " extras" : "");
    return 0;
}
'''
NOW = int(time.time()) - 100000

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    run, data, client, shim = tmp / "run", tmp / "data", tmp / "bird-scope", tmp / "cut.so"
    marker = data / "Bird/state/saves-p2"
    table = subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh",
                            ROOT / "kernel/rocknix/stock-root/run-content.sh"],
                           check=True, capture_output=True, text=True).stdout
    (tmp / "content-tuples.h").write_text(table)
    # Every RetroArch core has one save folder. No name holds a digest.
    rows = [re.findall(r'"([^"]*)"', line) for line in table.splitlines()]
    formats = {}
    for line in (ROOT / "tools/system/state-formats.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            core, number, _, _ = line.split("\t")
            formats[core] = number
    for _, _, core, program, saves, states in rows:
        if program.startswith("retroarch"):
            assert (saves, states) == (f"{core}_p2", f"{core}_p2_s{formats[core]}"), core
        else:
            assert saves == states == ""
    (tmp / "answer").write_text("1")
    (tmp / "ask").write_text(f'#!/bin/sh\necho "$@" >>{tmp}/asked\nexit $(cat {tmp}/answer)\n')
    (tmp / "ask").chmod(0o755)
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f"-I{tmp}", "-o", client,
                    f'-DASK="{tmp}/ask"', f'-DPART_SCREEN="{tmp}/ask"',
                    ROOT / "tools/system/bird-scope.c", *SYSTEMD_LIBS], check=True)
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-fsyntax-only", "-DBIRD_SPLIT", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    f"-I{tmp}", ROOT / "tools/system/bird-scope.c"], check=True)
    # A core or a power mode chosen for one game (bird-choice.h) changes the
    # row the launch uses, and with it the save folder. The split build takes a
    # core without looking for its file.
    others = subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh",
                             ROOT / "kernel/rocknix/stock-root/run-content.sh", "others"],
                            check=True, capture_output=True, text=True).stdout
    assert '{ "GB", "gb", "mgba", "retroarch", "mgba_p2", "mgba_p2_s' in others
    (tmp / "content-others.h").write_text(others)
    (tmp / "choose.c").write_text(CHOOSE)
    chooser, pet = tmp / "chooser", f"{data}/ROMS/GB/Pet & Go.gb"
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-O1", "-w", "-DBIRD_SPLIT", f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"',
                    f"-I{tmp}", f'-I{ROOT / "tools/system"}', "-o", chooser, tmp / "choose.c",
                    *SYSTEMD_LIBS], check=True)
    for profile, line, expected in (
            (True, "", "gambatte gambatte_p2 -"),
            (True, "system:GB\tmgba\t-\n", "mgba mgba_p2 -"),
            (False, "system:GB\tmgba\tsaver\n", "gambatte gambatte_p2 saver"),
            (True, "system:GB\tsnes9x\t-\n", "gambatte gambatte_p2 -"),
            (True, f"system:GB\tmgba\tsaver\n{pet}\tgambatte\t-\n", "gambatte gambatte_p2 saver"),
            (True, f"{pet}\tmgba\tperformance", "mgba mgba_p2 performance"),
            # How it opens: the game's own word, then its system's.
            (True, "system:GB\tmgba\tsaver\textras\n", "mgba mgba_p2 saver extras"),
            (True, "system:GBC\t-\t-\textras\n", "gambatte gambatte_p2 -"),
            (True, "system:GB\t-\t-\textras\ttitle\n", "gambatte gambatte_p2 - extras"),
            (True, f"{pet}\t-\tsaver\t-\ttitle\nsystem:GB\t-\t-\textras\n", "gambatte gambatte_p2 saver extras"),
            (True, f"{pet}\t-\t-\tfastest\nsystem:GB\t-\tsaver\textras\n", "gambatte gambatte_p2 saver"),
            (True, f"system:GB\t-\t-\n{pet}\t-\tperformance\textras", "gambatte gambatte_p2 performance extras")):
        (data / "Bird/state").mkdir(parents=True, exist_ok=True)
        (data / "Bird/state/play-choices").write_text(line)
        (data / "Bird/state/save-profile").write_text("bird-saves-v1\n" if profile else "no\n")
        said = subprocess.run([chooser, pet], check=True, timeout=30, capture_output=True, text=True).stdout
        assert said == expected + "\n", (line, said)

    (tmp / "cut.c").write_text(CUT)
    subprocess.run([CC, "-shared", "-fPIC", "-o", shim, tmp / "cut.c", "-ldl"], check=True)

    def fresh():
        for path in (run, data):
            shutil.rmtree(path, ignore_errors=True)
        for path in ("Saves", "States", "Bird/state", "ROMS/GB/Shelf", "ROMS/A2600", "ROMS/MAME"):
            (data / path).mkdir(parents=True)
        run.mkdir()
        (data / "Bird/state/save-profile").write_text("bird-saves-v1\n")
        for rom in ("GB/Pet & Go.gb", "GB/Shelf/Two.gb", "A2600/Dig.a26", "MAME/Pong.zip"):
            (data / "ROMS" / rom).write_text("game")

    def put(path, text, when):
        path = data / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        os.utime(path, (NOW + when, NOW + when))
        return path

    def adopt(*args, expected=0, cut=0, **more):
        env = dict(os.environ, LD_PRELOAD=str(shim), CUT=str(cut), **more) if cut or more else None
        result = subprocess.run([client, "adopt", *args], timeout=30, env=env, capture_output=True, text=True)
        if cut and result.returncode == 99:
            return False
        assert result.returncode == expected, (result.returncode, result.stdout, result.stderr)
        return True

    def everything():
        return {str(p.relative_to(data)): p.read_bytes() for p in data.rglob("*") if p.is_file()}

    def originals(before):
        now = everything()
        assert all(now.get(name) == value for name, value in before.items() if "_p1_" in name)

    def read(path):
        return (data / path).read_text()

    PET, TWO, DIG, PONG = "GB/Pet & Go.gb", "GB/Shelf/Two.gb", "A2600/Dig.a26", "MAME/Pong.zip"
    SAVE, STATE = "Saves/gambatte_p2/" + PET, "States/gambatte_p2_s1/" + PET

    def old_card():
        """Two builds. The newer one was only opened without its save."""
        fresh()
        a, b = build("gambatte", OLD), build("gambatte", MID)
        put(f"Saves/{a}/{PET}/Pet & Go.srm", "forty hours", 10)
        put(f"Saves/{a}/{PET}/Pet & Go.rtc", "clock", 10)
        put(f"States/{a}/{PET}/Pet & Go.state.auto", "resume forty", 10)
        put(f"States/{a}/{PET}/Pet & Go.state.auto.png", "picture", 10)
        put(f"States/{a}/{PET}/Pet & Go.state1", "slot one", 5)
        put(f"Saves/{b}/{PET}/Pet & Go.srm", b"\xff" * 40000, 20)
        put(f"Saves/{b}/{PET}/Pet & Go.rtc", "later clock", 20)
        put(f"States/{b}/{PET}/Pet & Go.state.auto", "title screen", 20)
        put(f"States/{b}/{PET}/Pet & Go.state2", "slot two", 20)
        # Both builds were really played. The later progress wins.
        put(f"Saves/{a}/{TWO}/Two.srm", "early", 10)
        put(f"Saves/{b}/{TWO}/Two.srm", "late", 30)
        put(f"States/{a}/{TWO}/Two.state.auto", "resume early", 10)
        put(f"States/{b}/{TWO}/Two.state.auto", "resume late", 30)
        # This console has no battery. Its states are the only progress.
        put(f"States/{build('stella', OLD)}/{DIG}/Dig.state.auto", "level 3", 10)
        put(f"States/{build('stella', MID)}/{DIG}/Dig.state.auto", "level 9", 20)
        put(f"Saves/{build('mame2003_plus', OLD)}/{PONG}/mame2003-plus/hi/Pong.hi", "9999", 10)
        # Not ours to move: another core, and the layout from before builds had folders.
        put("Saves/GB/Pet & Go.gb/Pet & Go.srm", "legacy", 90)
        put(f"Saves/{build('unknown', OLD)}/{PET}/Pet & Go.srm", "other core", 90)

    def adopted_card():
        assert read(SAVE + "/Pet & Go.srm") == "forty hours" and read(SAVE + "/Pet & Go.rtc") == "clock"
        assert read(STATE + "/Pet & Go.state.auto") == "resume forty"
        assert read(STATE + "/Pet & Go.state.auto.png") == "picture"
        assert read(STATE + "/Pet & Go.state1") == "slot one" and read(STATE + "/Pet & Go.state2") == "slot two"
        assert read(f"Saves/gambatte_p2/{TWO}/Two.srm") == "late"
        assert read(f"States/gambatte_p2_s1/{TWO}/Two.state.auto") == "resume late"
        assert read(f"States/stella_p2_s1/{DIG}/Dig.state.auto") == "level 9"
        assert read(f"Saves/mame2003_plus_p2/{PONG}/mame2003-plus/hi/Pong.hi") == "9999"
        assert not (data / "Saves/unknown_p2").exists() and not (data / "Saves/.bird-adopt").exists()
        assert not [p for p in data.rglob("*.bird-*")]

    # A card with old folders. Every original stays, and repeating is a no-op.
    old_card()
    before = everything()
    adopt()
    adopted_card()
    originals(before)
    assert marker.exists()
    after = everything()
    adopt()
    marker.unlink()
    adopt()
    assert everything() == after

    # Stop before every change, then finish.
    cut = 1
    while True:
        old_card()
        before = everything()
        if adopt(cut=cut):
            break
        originals(before)
        assert not marker.exists() or cut > 40
        # No half-written file has a save's name.
        for name in everything():
            if "_p2" in name:
                assert everything()[name] in before.values(), name
        adopt()
        adopted_card()
        originals(before)
        cut += 1
    assert cut > 40, cut

    # A game chosen before the card is done brings over itself alone, even
    # after a cut, and with a file the cut left without its bytes.
    for cut in (0, 3, 5, 8):
        old_card()
        if cut:
            assert not adopt("gambatte", PET, cut=cut)
        put(SAVE + "/Pet & Go.srm", "", 0)
        adopt("gambatte", PET)
        assert read(SAVE + "/Pet & Go.srm") == "forty hours"
        assert not marker.exists() and not (data / "Saves/gambatte_p2" / TWO).exists()
    adopt("gambatte", "GB/New.gb")

    # Progress made before the idle pass is newer than any old folder.
    put(SAVE + "/Pet & Go.srm", "forty-one hours", 50)
    put(STATE + "/Pet & Go.state.auto", "resume forty-one", 50)
    adopt()
    assert read(SAVE + "/Pet & Go.srm") == "forty-one hours"
    assert read(STATE + "/Pet & Go.state.auto") == "resume forty-one"
    assert not [p for p in data.rglob("*.bird-*")]

    # Update again: the folder has no binary in its name, so nothing moves.
    adopt("gambatte", PET)
    assert read(SAVE + "/Pet & Go.srm") == "forty-one hours"

    # Go back to a build with its own folder, play there, update again. Both
    # versions stay and the latest play is in place. Stop at every change too.
    old = build("gambatte", OLD)
    snapshot = tmp / "played"
    marker.unlink()  # offline.py, at each switch
    put(f"Saves/{old}/{PET}/Pet & Go.srm", "fifty hours", 60)
    put(f"States/{old}/{PET}/Pet & Go.state.auto", "resume fifty", 60)
    shutil.copytree(data, snapshot)
    cut = 1
    while True:
        done = adopt(cut=cut)
        now = everything()
        assert "forty-one hours" in (v.decode(errors="replace") for v in now.values())
        assert now[f"Saves/{old}/{PET}/Pet & Go.srm"] == b"fifty hours"
        if not done:
            # Play does not wait for the idle pass.
            adopt("gambatte", PET)
            assert read(SAVE + "/Pet & Go.srm") == "fifty hours"
            adopt()
        assert read(SAVE + "/Pet & Go.srm") == "fifty hours"
        assert read(SAVE + "/Pet & Go.srm.bird-1") == "forty-one hours"
        assert not (data / SAVE / "Pet & Go.srm.bird-2").exists()
        assert read(STATE + "/Pet & Go.state.auto") == "resume fifty"
        assert read(STATE + "/Pet & Go.state.auto.bird-1") == "resume forty-one"
        if done:
            break
        shutil.rmtree(data)
        shutil.copytree(snapshot, data)
        cut += 1

    # The new save can't get its name: the one that was there still has it.
    shutil.rmtree(data)
    shutil.copytree(snapshot, data)
    adopt("gambatte", PET, expected=76, STUCK="1")
    assert read(SAVE + "/Pet & Go.srm") == "forty-one hours"
    adopt("gambatte", PET)
    assert read(SAVE + "/Pet & Go.srm") == "fifty hours" and read(SAVE + "/Pet & Go.srm.bird-1") == "forty-one hours"

    # An old copy can start with every byte of the current save and still be
    # a different file. In particular, 16 KiB is a whole comparison block.
    fresh()
    prefix = b"v1" * 8192
    put(f"Saves/{old}/{PET}/Pet & Go.srm", "newer", 60)
    live = put(SAVE + "/Pet & Go.srm", prefix, 20)
    longer = put(SAVE + "/Pet & Go.srm.bird-1", prefix + b"extra", 10)
    adopt("gambatte", PET)
    assert live.read_bytes() == b"newer" and longer.read_bytes() == prefix + b"extra"
    assert (live.parent / "Pet & Go.srm.bird-2").read_bytes() == prefix

    # A folder that can't be read to its end hides saves. Then nothing counts as done.
    for args in ((), ("gambatte", PET)):
        for at in range(1, 1000):
            old_card()
            hit = tmp / "hit"
            hit.unlink(missing_ok=True)
            env = dict(os.environ, LD_PRELOAD=str(shim), CUT="0", UNREAD=str(at), HIT=str(hit))
            code = subprocess.run([client, "adopt", *args], timeout=30, env=env, capture_output=True).returncode
            if not hit.exists():
                break
            assert code and not marker.exists(), at
            adopt()
            adopted_card()
        assert at > 15, at
        adopt()
        adopted_card()

    # A game's name may hold what marks a kept save. Only the end of the name counts.
    fresh()
    odd = "GB/Pet.bird-edition.gb"
    (data / "ROMS" / odd).write_text("game")
    put(f"Saves/{build('gambatte', OLD)}/{odd}/Pet.bird-edition.srm", "ten hours", 10)
    put(f"Saves/{build('gambatte', OLD)}/{odd}/Pet.bird-edition.srm.bird-1", "nine hours", 20)
    adopt()
    assert read(f"Saves/gambatte_p2/{odd}/Pet.bird-edition.srm") == "ten hours"
    assert len(list((data / "Saves/gambatte_p2" / odd).iterdir())) == 1

    # A clock that ran ahead and was then put right dates new play before the
    # old folders. Only a change in those may bring them over again.
    old_card()
    adopt("gambatte", PET)
    put(SAVE + "/Pet & Go.srm", "sixty hours", -5000)
    put(STATE + "/Pet & Go.state.auto", "resume sixty", -5000)
    for _ in range(2):
        adopt()
        assert read(SAVE + "/Pet & Go.srm") == "sixty hours"
        assert read(STATE + "/Pet & Go.state.auto") == "resume sixty"
        marker.unlink()  # an update, later
    # A record cut short only costs another look.
    record = data / "Bird/state/saves-brought"
    record.write_bytes(record.read_bytes()[:-5])
    adopt()
    assert record.stat().st_size % 16 == 0

    # Games that left the library, with or without their folders, keep all
    # their progress for when they come back.
    for gone in ("ROMS/GB/Shelf", "ROMS/GB", "ROMS/A2600", "ROMS/MAME"):
        old_card()
        shutil.rmtree(data / gone)
        adopt()
        adopted_card()

    # One game that can't be copied does not hold up its neighbours.
    old_card()
    put("Saves/gambatte_p2/" + TWO, "not a folder", 0)
    adopt(expected=1)
    assert read(SAVE + "/Pet & Go.srm") == "forty hours" and not marker.exists()

    # A failed copy is no permission to start without the save.
    old_card()
    broken = dict(UNREAD="3", HIT=str(tmp / "hit"))
    adopt("gambatte", PET, expected=76, **broken)
    assert "OLDER SAVES CAN'T BE READ" in (tmp / "asked").read_text()
    # Unless the person says so. Those saves stay as they are.
    (tmp / "answer").write_text("0")
    adopt("gambatte", PET, **broken)
    adopt("gambatte", PET)
    assert read(SAVE + "/Pet & Go.srm") == "forty hours"

    # Where the card takes no save, the game could not write one either. That is no question.
    old_card()
    (tmp / "asked").unlink()
    (data / "Saves/gambatte_p2").write_text("not a folder")
    adopt("gambatte", PET, expected=76)
    assert "THE SD CARD DID NOT TAKE THE COPY" in (tmp / "asked").read_text()
    adopt(expected=1)
    assert not marker.exists()
    assert read(f"States/stella_p2_s1/{DIG}/Dig.state.auto") == "level 9"

    # The idle pass waits for a game and for a save still in RAM.
    for busy in ("content-runner-x.state", "unsaved-" + "0" * 32 + "/job"):
        old_card()
        (run / busy).parent.mkdir(exist_ok=True)
        (run / busy).write_text("")
        waiting = subprocess.Popen([client, "adopt"], stdout=subprocess.DEVNULL)
        time.sleep(.3)
        assert waiting.poll() is None and not (data / "Saves/gambatte_p2").exists()
        adopt("gambatte", PET)
        (run / busy).unlink()
        assert waiting.wait(10) == 0
        adopted_card()

    # The supervisor starts it once, in the background, until the marker exists.
    script = (ROOT / "kernel/rocknix/stock-root/supervisor.sh").read_text()
    hook = re.search(r"^start_save_adoption\(\) \{\n.*?^\}", script, re.M | re.S)[0]
    assert script.index("\nstart_save_adoption\n") > script.index("\nwait_content_cleanup\n")
    hook = hook.replace("/storage/bird-data", str(data))
    for delay in ("0.5", "0"):
        old_card()
        begin = time.monotonic()
        subprocess.run(["bash", "-uc", hook + "\nstart_save_adoption"], check=True,
                       env=dict(os.environ, PLAYER="", PLAYER_LOST="", LIBRARY_INDEX_DELAY=delay, LOG_DIR=str(run), CONTENT_CLIENT=str(client)))
        assert delay == "0" or time.monotonic() - begin < .4
        while not marker.exists():
            assert time.monotonic() - begin < 20
            time.sleep(.02)
        adopted_card()
    (run / "save-adoption.log").unlink()
    subprocess.run(["bash", "-uc", hook + "\nstart_save_adoption; wait"], check=True,
                   env=dict(os.environ, PLAYER="", PLAYER_LOST="", LIBRARY_INDEX_DELAY="0", LOG_DIR=str(run), CONTENT_CLIENT=str(client)))
    assert not (run / "save-adoption.log").exists()
    # Nor for someone else, whose folders show at the same paths (docs/PLAYERS.md).
    marker.unlink()
    for who in ({"PLAYER": "2", "PLAYER_LOST": ""}, {"PLAYER": "", "PLAYER_LOST": "1"}):
        subprocess.run(["bash", "-uc", hook + "\nstart_save_adoption; wait"], check=True,
                       env=dict(os.environ, **who, LIBRARY_INDEX_DELAY="0", LOG_DIR=str(run), CONTENT_CLIENT=str(client)))
    (run / "player").write_text("2\n")
    subprocess.run([client, "adopt"], check=True)
    assert not marker.exists() and not (run / "save-adoption.log").exists()
    (run / "player").unlink()

    # A sync that is putting a save in place (tools/apps/sync) is waited for, once the game has its lease.
    (tmp / "quiet.c").write_text(QUIET)
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-O1", "-w", f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f"-I{tmp}",
                    f'-I{ROOT / "tools/system"}', "-o", tmp / "quiet", tmp / "quiet.c", *SYSTEMD_LIBS], check=True)
    (run / "save-adopt.lock").unlink(missing_ok=True)
    subprocess.run([tmp / "quiet"], check=True, timeout=5)
    assert not (run / "save-adopt.lock").exists()
    with open(run / "save-adopt.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        start = subprocess.Popen([tmp / "quiet"])
        time.sleep(.3)
        assert start.poll() is None
        fcntl.flock(lock, fcntl.LOCK_UN)
        assert start.wait(5) == 0
    text = (ROOT / "tools/system/bird-run.h").read_text()
    assert text.index("    saves_quiet();") < text.index("? play(g, s) : 1;")

    # An unknown save profile is left alone. A new card only gets the marker.
    old_card()
    (data / "Bird/state/save-profile").write_text("future\n")
    adopt()
    assert not marker.exists() and not (data / "Saves/gambatte_p2").exists()
    fresh()
    adopt()
    assert marker.exists() and not any((data / "Saves").iterdir())
print("PASS save folders through updates, going back, cuts and older layouts")
