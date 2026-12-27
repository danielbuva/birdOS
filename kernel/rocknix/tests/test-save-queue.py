#!/usr/bin/env python3
"""Saves handed over by a closed game: order, retry, failure and waiting."""
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from systemd_fixture import systemd_flags

ROOT = Path(__file__).resolve().parents[3]
CC, SYSTEMD_CFLAGS, SYSTEMD_LIBS = systemd_flags()

WRITER = r'''#!/bin/sh
[ "$1" = --bird-write-save ] || exit 99
if [ "$2" = films ]; then echo films >>@RUN@/order; rm @RUN@/film-*; exit; fi
claim=@RUN@/unsaved-$2
echo "$2" >>@RUN@/calls
case $(cat "$claim/job") in
slow) sleep .4 ;;
crash-once) echo ok >"$claim/job.new"; mv "$claim/job.new" "$claim/job"; kill -9 $$ ;;
crash) kill -9 $$ ;;
hang) sleep 60 ;;
full) mv "$claim/job" "$claim/failed"; exit 74 ;;
no-room) [ ! -e @CARD@/Bird/room-for-saves ] || { mv "$claim/job" "$claim/failed"; exit 74; } ;;
esac
mv "$claim" @RUN@/done-$2 && rm -r @RUN@/done-$2
'''

with tempfile.TemporaryDirectory() as tmp:
    run = Path(tmp) / "run"
    run.mkdir()
    writer = Path(tmp) / "writer"
    writer.write_text(WRITER.replace("@RUN@", str(run)).replace("@CARD@", f"{tmp}/card"))
    writer.chmod(0o755)
    psp = Path(tmp) / "psp"
    psp.write_text(f'#!/bin/sh\necho 99 >>{run}/calls\nexec {writer} "$@"\n')
    psp.chmod(0o755)
    client = Path(tmp) / "bird-scope"
    # The launch table does not matter here. Build with an empty one.
    (Path(tmp) / "content-tuples.h").write_text('{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n')
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-O1", "-Wall", "-Wextra",
                    "-Werror", "-Wno-format-truncation", f'-DBIRD_RUN="{run}"', f'-DSAVE_PROGRAM="{writer}"',
                    f'-DSAVE_PSP="{psp}"', "-DSAVE_SECONDS=1", f'-DROOM_GIVEN="{tmp}/given"', f'-DSAVE_DATA="{tmp}/card"', "-DROOM_MB=(1ULL<<50)",
                    f"-I{tmp}", "-o", client, ROOT / "tools/system/bird-scope.c", *SYSTEMD_LIBS], check=True)

    def claim(number, job):
        path = run / f"unsaved-{number:032x}"
        path.mkdir()
        (path / "0.path").write_text(f"/a/{path.name}.state")
        (path / "0.data").write_text("state")
        if job:
            (path / "job").write_text(job)
        time.sleep(.02)
        return path

    def calls():
        path = run / "calls"
        got = [int(x, 16) for x in path.read_text().split()] if path.exists() else []
        path.unlink(missing_ok=True)
        return got

    def save(expected=0, how="save"):
        assert subprocess.run([client, how], timeout=20).returncode == expected

    save()
    assert not calls() and not list(run.iterdir())

    # Oldest first, whatever the names. A game still playing is left alone.
    playing = claim(1, None)
    claim(9, "ok"), claim(3, "ok"), claim(5, "crash-once")
    save()
    assert calls() == [9, 3, 5, 5]
    assert [p for p in run.iterdir() if p.is_dir()] == [playing]
    for part in playing.iterdir():  # it holds nothing until the game closes
        part.unlink()

    # PPSSPP writes what PPSSPP left.
    claim(2, "BIRDPSP1" + "\1" * 16), claim(3, "ok")
    save()
    assert calls() == [0x99, 2, 3]

    # A failed save keeps its files, ends the wait and does not stop the next.
    for number, job, tries in ((4, "crash", 2), (6, "hang", 2), (7, "full", 1)):
        path = claim(number, job)
        claim(8, "ok")
        (run / "menu-notice").write_text("warning 8000 save-not-on-card\n")
        save(74)
        assert (run / "menu-notice").exists() and calls() == [number] * tries + [8]
        assert (path / "failed").exists() and (path / "0.data").read_text() == "state"
        assert not (path / "job").exists()
        # The menu's message waits as long as it is true. Another message is not touched.
        claim(8, "ok"), save()
        assert (run / "menu-notice").exists() and calls() == [8]
        # A game's battery save that the card refused has no writer and no mark.
        shutil.rmtree(path)
        path = claim(number, None)
        claim(8, "ok"), save()
        assert (run / "menu-notice").exists() and calls() == [8]
        shutil.rmtree(path)
        claim(8, "ok"), save()
        assert not (run / "menu-notice").exists() and calls() == [8]
        (run / "menu-notice").write_text("notice 3000 update-available\n")
        claim(8, "ok"), save()
        assert (run / "menu-notice").exists() and calls() == [8]
        (run / "menu-notice").unlink()

    # A full card: the room held for saves (bird-room.h) goes to the one that needs it, and a
    # save that went well leaves it alone.
    room = Path(tmp) / "card/Bird/room-for-saves"
    room.parent.mkdir(parents=True)
    room.write_text("held")
    claim(8, "ok"), save()
    assert room.exists() and calls() == [8]
    claim(6, "no-room"), claim(8, "ok"), save()
    assert not room.exists() and calls() == [6, 6, 8] and list(run.glob("unsaved-*")) == [playing]
    # With a later state of the same game behind it, the older one isn't tried again.
    room.write_text("held")
    older, later = claim(6, "no-room"), claim(7, "ok")
    (later / "0.path").write_text((older / "0.path").read_text()), save(74)
    assert not room.exists() and calls() == [6, 7] and (older / "failed").exists()
    shutil.rmtree(older)

    # Asked for again, once there is room: what the card refused, oldest first. One
    # that a later save has replaced stays as it is. An ordinary run tries none.
    refused = [claim(number, "full") for number in (13, 12, 14)]
    save(74)
    assert calls() == [13, 12, 14]
    (refused[1] / "superseded").touch()
    save()
    save(74, "save-again")
    assert calls() == [13, 14]
    for path in refused:
        assert (path / "failed").exists() and not (path / "job").exists()
        (path / "failed").write_text("ok")
        os.utime(path / "0.path", (1000 - int(path.name[-1], 16),) * 2)
    save(0, "save-again")
    assert calls() == [14, 13]
    assert (refused[1] / "0.data").read_text() == "state" and not refused[0].exists() and not refused[2].exists()
    shutil.rmtree(refused[1])

    # Several of one game: only the latest may go back, whatever became of it. A game
    # that was killed can have put its state on the card and left only 0.data here.
    # The other files keep the wall clock's dates, which say nothing: it can be set back.
    def dated(number, part, date, target="/a/Game.state"):
        path = run / f"unsaved-{number:032x}"
        path.mkdir()
        (path / "0.path").write_text(target)
        os.utime(path / "0.path", (date, date))
        for name in {"0.data", part}:
            (path / name).write_text("ok")
            os.utime(path / name, (9000 - date, 9000 - date))
        return path
    old, new = dated(15, "failed", 1000), dated(16, "0.data", 2000)
    dated(17, "failed", 3000, "/a/Game 2.state")
    save(0, "save-again")
    assert calls() == [17] and (old / "failed").exists()
    (new / "superseded").touch()
    save(0, "save-again")
    assert calls() == [15]
    shutil.rmtree(new)
    old, new = dated(18, "failed", 1000), dated(15, "failed", 2000)
    save(0, "save-again")
    assert calls() == [15] and (old / "failed").exists()
    shutil.rmtree(old)

    # Nobody's folders are in place (docs/PLAYERS.md): nothing is written by path.
    path = claim(15, "ok")
    (run / "player").write_text("-\n")
    save(74)
    save(74, "save-again")
    assert not calls() and (path / "job").exists()
    (run / "player").write_text("2\n")
    save()
    assert calls() == [15]
    (run / "player").unlink()

    # A second caller waits for the running writer and does not repeat it.
    claim(10, "slow"), claim(11, "slow")
    first = subprocess.Popen([client, "save"])
    time.sleep(.1)
    save()
    assert not [p for p in run.glob("unsaved-*") if p != playing]
    assert first.wait(5) == 0 and calls() == [10, 11]

    # What a game wrote by itself reaches the card a second after it ended,
    # after the saves, storage before the partition its image lies on.
    order = run / "order"
    probe = Path(tmp) / "sync.c"
    probe.write_text('#define main scope_main\n#include "tools/system/bird-scope.c"\n#undef main\n' + r'''
static void note(const char *what, int fd)
{
    char link[64], at[256] = "";
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    if (fd >= 0 && readlink(link, at, sizeof(at) - 1) < 0)
        _exit(9);
    FILE *f = fopen(BIRD_RUN "/order", "a");
    fprintf(f, "%s %s\n", what, fd < 0 ? "" : basename(at));
    fclose(f);
}
int __wrap_syncfs(int fd) { note("syncfs", fd); return 0; }
int __wrap_fsync(int fd) { note("fsync", fd); return 0; }
unsigned __wrap_sleep(unsigned s)
{
    struct sigaction term;
    sigset_t blocked;
    if (access(BIRD_RUN "/calls", F_OK) || sigaction(SIGTERM, NULL, &term) || term.sa_handler != SIG_DFL ||
        sigprocmask(SIG_BLOCK, NULL, &blocked) || sigismember(&blocked, SIGTERM))
        _exit(9);
    note(s > 1 ? "game" : "menu", -1);
    return 0;
}
int main(int argc, char **argv)
{
    (void)argv;
    native = true;
    int status = 0;
    if (own_signals() < 0)  /* as a game's owner has them */
        return 9;
    start_saves(argc > 1);
    while (wait(&status) > 0)
        ;
    return WEXITSTATUS(status);
}
''')
    for name in ("storage", "data"):
        (Path(tmp) / name).mkdir()
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    f'-DBIRD_RUN="{run}"', f'-DSAVE_PROGRAM="{writer}"', f'-DSAVE_VOLUMES="{tmp}/storage","{tmp}/data"',
                    f'-DCGROUP_SLICE="{tmp}/slice/"', f'-DROOM_GIVEN="{tmp}/given"', f'-DSAVE_DATA="{tmp}/card"', "-DROOM_MB=(1ULL<<50)", f"-I{tmp}", f"-I{ROOT}", "-Wl,--wrap=syncfs,--wrap=fsync,--wrap=sleep", "-o", Path(tmp) / "sync",
                    probe, *SYSTEMD_LIBS], check=True)
    room.write_text("held")
    subprocess.run([Path(tmp) / "sync"], check=True)
    assert not order.exists() and room.exists()
    claim(12, "ok")
    subprocess.run([Path(tmp) / "sync", "played"], check=True)
    # The card is nearly full by now: the next game gets the room, and the menu says so.
    assert not room.exists() and (run / "menu-notice").read_text() == "warning 8000 almost-full\n"
    (run / "menu-notice").unlink()
    synced = ["syncfs storage", "fsync storage", "syncfs data", "fsync data", ""]
    assert order.read_text().split("\n") == ["menu ", *synced]
    # A save the card refused is worse news, and is the one that is said.
    battery = run / f"unsaved-{13:032x}"
    battery.mkdir()
    (battery / "1.data").write_text("progress")
    (run / "menu-notice").write_text("warning 8000 save-not-on-card\n")
    subprocess.run([Path(tmp) / "sync", "played"], check=True)
    assert (run / "menu-notice").read_text() == "warning 8000 save-not-on-card\n"
    shutil.rmtree(battery)
    (run / "menu-notice").unlink()
    order.unlink()
    (run / "osd-target").write_text("retroarch\n")     # the next game is already starting
    subprocess.run([Path(tmp) / "sync", "played"], check=True)
    assert order.read_text().split("\n") == ["menu ", "game ", *synced]
    # Films come last and only without a game. Then the newest two wait.
    films = [run / f"film-{n:020d}" for n in (3, 1, 2)]
    for film in films:
        film.touch()
    order.unlink()
    subprocess.run([Path(tmp) / "sync", "played"], check=True)
    assert order.read_text().split("\n") == ["menu ", "game ", *synced]
    assert [film.exists() for film in films] == [True, False, True]
    (run / "osd-target").unlink()
    order.unlink()
    save()                         # what a power off waits for
    assert not order.exists() and films[0].exists()
    subprocess.run([Path(tmp) / "sync", "played"], check=True)
    assert order.read_text().split("\n") == ["menu ", *synced[:-1], "films", ""] and not films[0].exists()
    assert calls() == [12] and (Path(tmp) / "slice/bird-save.scope").is_dir()

    # Out of memory, the game goes first and the writer behind the menu last.
    # Raising the score needs no privilege, so read that one back.
    source = (ROOT / "tools/system/bird-save-queue.h").read_text()
    helper = source[source.index("#define OOM_GAME"):source.index("static bool claim_part(")]
    probe = Path(tmp) / "oom.c"
    probe.write_text("#include <fcntl.h>\n#include <stdio.h>\n#include <string.h>\n#include <unistd.h>\n"
                     + helper + "int main(void) { oom_score(OOM_GAME);\n"
                     'execl("/bin/cat", "cat", "/proc/self/oom_score_adj", (char *)0); return 1; }\n')
    subprocess.run([CC, "-Wall", "-Werror",
                    "-o", Path(tmp) / "oom", probe], check=True)
    assert subprocess.check_output([Path(tmp) / "oom"], text=True) == "500\n"
    writer_start = source[source.index("static void start_saves(bool played)"):]
    assert writer_start.index("oom_score(OOM_SAVE);") < writer_start.index("drain_saves(false);")
    assert "oom_score(OOM_GAME);" in (ROOT / "tools/system/bird-run.h").read_text()
print("PASS background save queue")
