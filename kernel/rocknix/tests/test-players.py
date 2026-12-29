#!/usr/bin/env python3
"""Settings > Profiles (tools/system/bird-players.c, docs/PLAYERS.md): the real
program with real mounts, on a small root of its own. Nothing outside it is
touched: it needs a private mount namespace."""
import fcntl
import os
import shutil
import subprocess
from host_wait import process_read
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"apps/kit"))
CC = os.environ.get("CC", "cc")

if "BIRD_PLAYERS_NS" not in os.environ:
    way = ["unshare", "-m", "--propagation", "private"]
    if not shutil.which("unshare") or subprocess.run([*way, "true"], capture_output=True).returncode:
        way = ["unshare", "-rm", "--propagation", "private"]
        if not shutil.which("unshare") or subprocess.run([*way, "true"], capture_output=True).returncode:
            print("SKIP: needs Linux and a mount namespace")
            sys.exit(77)
    os.execvpe(way[0], [*way, sys.executable, __file__], {**os.environ, "BIRD_PLAYERS_NS": "1"})

from try_app import App  # noqa: E402

SCOPE = r"""
#include <stdio.h>
#include <unistd.h>
int main(int argc, char **argv)
{
    FILE *f = fopen("/run/bird/saver", "a");
    fprintf(f, "%s\n", argc > 1 ? argv[1] : "");
    fclose(f);
    if (access("/run/bird/card-full", F_OK)) {
        unlink("/run/bird/unsaved-7/0.path");
        rmdir("/run/bird/unsaved-7");
    }
    return 0;
}
"""


def run(*command):
    subprocess.run([str(c) for c in command], check=True)


SYNC = r"""
#include <errno.h>
#include <sys/stat.h>
#include <unistd.h>
int __real_fsync(int);
int __wrap_fsync(int fd)
{
    struct stat info;
    if (!fstat(fd, &info) && S_ISDIR(info.st_mode) &&
        !access("/run/bird-data/Bird/state/player", F_OK) && !unlink("/run/bird/fail-choice-sync")) {
        errno = EIO;
        return -1;
    }
    return __real_fsync(fd);
}
"""


class Card:
    """A handheld's folders, and its card once more at /run/bird-data."""

    def __init__(self, at):
        self.top = at/"root"
        for name in ("usr/bin", "run/bird", "run/bird-data", "storage/bird-data", "storage/roms",
                     "storage/.config", "storage/openbor/Saves", "proc", "dev"):
            (self.top/name).mkdir(parents=True)
        flags = ["-static", "-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-DKIT_PAGE", "-DWRITER_SECONDS=3"]
        (at/"sync.c").write_text(SYNC)
        run(CC, *flags, at/"sync.c", "-Wl,--wrap=fsync", f"-I{ROOT/'apps/kit'}", f"-I{ROOT/'launcher'}", "-o", self.top/"usr/bin/bird-players",
            ROOT/"tools/system/bird-players.c", ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c")
        (at/"scope.c").write_text(SCOPE)
        run(CC, "-static", "-o", self.top/"usr/bin/bird-scope", at/"scope.c")
        self.card = self.top/"run/bird-data"
        run("mount", "-t", "tmpfs", "tmpfs", self.card)
        (self.card/"ROMS").mkdir()
        run("mount", "--bind", self.card, self.top/"storage/bird-data")
        run("mount", "--bind", self.card/"ROMS", self.top/"storage/roms")
        run("mount", "--rbind", "/proc", self.top/"proc")
        run("mount", "--rbind", "/dev", self.top/"dev")
        # The screen's files stand in a folder that both sides see at one place.
        self.shared = Path(tempfile.gettempdir())
        (self.top/str(self.shared).lstrip("/")).mkdir(parents=True, exist_ok=True)
        run("mount", "--bind", self.shared, self.top/str(self.shared).lstrip("/"))
        self.put("Saves/gambatte_p2/GB/A.srm", "mine")
        self.put("States/gambatte/GB/A.state", "my state")
        self.put("ROMS/savestates/psp/x", "my psp state")
        self.put("ROMS/PSP/PSP/SAVEDATA/G/DATA.BIN", "my psp save")
        self.put("ROMS/bios/dc/dc_boot.bin", "boot rom")
        self.put("ROMS/bios/dc/vmu_save_A1.bin", "my vmu")
        self.put("ROMS/bios/dc/dc_nvmem.bin", "my clock")
        self.put("Bird/state/recent.txt", "\n/storage/roms/GB/A.gb\n")
        (self.top/"storage/openbor/Saves/link").symlink_to("/nowhere")

    def put(self, name, text):
        path = self.card/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def seen(self, name):
        return self.top/"storage"/name

    def enter(self):
        return subprocess.run(["chroot", self.top, "/usr/bin/bird-players", "enter"], capture_output=True,
                              text=True).returncode

    def covered(self):
        text = Path("/proc/self/mountinfo").read_text()
        return [line.split()[4] for line in text.splitlines() if "/players/" in line.split()[3] or
                "/bird-players/" in line.split()[3] or f"{self.top}/storage/roms/bios/dc/" in line.split()[4]]

    def first_files(self):
        """All of the card but the other players' part, with what it says."""
        return {str(p.relative_to(self.card)): p.read_bytes() for p in sorted(self.card.rglob("*"))
                if p.is_file() and "Bird/players" not in str(p) and p.name not in ("player", "lock")}

    def screen(self, *presses, shot=None):
        app = App(["chroot", str(self.top), "/usr/bin/bird-players"], env={"KIT_RUN": str(self.shared)})
        app.settle(0.25)
        for press in presses:
            app.press(press, settle=0.12)
        shots = os.environ.get("PLAYERS_SHOTS")
        if shots and shot:
            app.shot(f"{shots}/{shot}.png")
        return app.end(0.4)

    def who(self):
        path = self.top/"run/bird/player"
        return path.read_text() if path.exists() else None

    def choice(self):
        path = self.card/"Bird/state/player"
        return path.read_text() if path.exists() else None


def check(what, why):
    if not what:
        raise AssertionError(why)


def program(card):
    before = card.first_files()
    check(card.enter() == 0 and card.who() is None and not card.covered(), "the first person got mounts")

    # Someone else: nothing of the first person's shows, and nothing there changes.
    (card.card/"Bird/players/2").mkdir(parents=True)
    card.put("Bird/state/player", "2\n")
    check(card.enter() == 0 and card.who() == "2\n", "the second player is not in place")
    for name in ("bird-data/Saves", "bird-data/States", "openbor/Saves", "roms/PSP/PSP/SAVEDATA"):
        check(not any(card.seen(name).iterdir()), f"{name} shows someone else's files")
    check((card.seen("roms/savestates")/"psp/ppsspp-sa").is_dir(), "PPSSPP's folder is missing")
    dc = card.seen("roms/bios/dc")
    check((dc/"dc_boot.bin").read_text() == "boot rom", "the BIOS is not shared")
    check(not (dc/"vmu_save_A1.bin").exists() and not (dc/"dc_nvmem.bin").exists(), "a memory card is shared")
    (card.seen("bird-data/Saves")/"gambatte_p2/GB").mkdir(parents=True)
    (card.seen("bird-data/Saves")/"gambatte_p2/GB/A.srm").write_text("theirs")
    (dc/"vmu_save_A1.bin").write_text("their vmu")
    (card.seen("openbor/Saves")/"other").symlink_to("/else")
    check((card.card/"Bird/players/2/Saves/gambatte_p2/GB/A.srm").read_text() == "theirs", "a save went elsewhere")
    check(card.first_files() == before, "the first person's files changed")
    check(card.enter() == 0 and len(card.covered()) == 7, f"entered twice: {card.covered()}")

    # A build that knows no players ignores the choice; so does going back here.
    (card.card/"Bird/state/player").unlink()
    check(card.enter() == 0 and card.who() is None and not card.covered(), "the way back left mounts")
    check(card.seen("bird-data/Saves/gambatte_p2/GB/A.srm").read_text() == "mine", "the first save is not back")
    check((card.seen("openbor/Saves")/"link").is_symlink(), "OpenBOR's saves are not back")

    # A start after a power cut: the BIOS set changed, an empty file is left.
    (card.card/"ROMS/bios/dc/dc_boot.bin").rename(card.card/"ROMS/bios/dc/dc_flash.bin")
    card.put("Bird/state/player", "2\n")
    check(card.enter() == 0 and (dc/"dc_flash.bin").read_text() == "boot rom", "the new BIOS does not show")
    check(not (dc/"dc_boot.bin").exists() and (dc/"vmu_save_A1.bin").read_text() == "their vmu", "wrong files")
    (card.card/"ROMS/bios/dc/dc_flash.bin").rename(card.card/"ROMS/bios/dc/dc_boot.bin")

    # It was killed halfway to someone else: the next supervisor finds the note.
    (card.card/"Bird/state/player").unlink()
    check(card.enter() == 0 and not card.covered(), "the way back")
    run("mount", "--bind", card.card/"Bird/players/2/Saves", card.seen("bird-data/Saves"))
    (card.top/"run/bird/player").write_text("-\n")
    check(card.enter() == 0 and card.who() is None and not card.covered(), "half of a change stayed")

    # Whatever is wrong, nobody is in place, never the wrong person.
    for text in ("", "2", "../1\n", "2\n3\n", "A\n", "9\n", "12345678901234567\n"):
        card.put("Bird/state/player", text)
        check(card.enter() == 1 and card.who() == "-\n" and not card.covered(), f"accepted {text!r}")
    card.put("Bird/state/player", "2\n")
    shutil.rmtree(card.card/"Bird/players/2/savestates")
    card.put("Bird/players/2/savestates", "a file in the way")
    check(card.enter() == 1 and not card.covered(), "half of the folders stayed in place")
    (card.card/"Bird/players/2/savestates").unlink()
    check(card.enter() == 0, "it did not recover")

    # One stuck on a dead card holds nobody for good, and keeps its folders.
    with open(card.top/"run/bird/save-writer.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        card.put("Bird/state/player", "damaged")
        began = time.monotonic()
        check(card.enter() == 1 and 1.5 < time.monotonic() - began < 6, "the wait has no end")
        check(card.who() == "-\n" and card.covered(), "folders taken from a stuck writer")
    card.put("Bird/state/player", "2\n")
    check(card.enter() == 0 and card.who() == "2\n", "it did not recover from a stuck writer")

    # A lock that can't be asked says nothing about the writer, so it counts as one that is stuck.
    lock = card.top/"run/bird/save-writer.lock"
    lock.unlink()
    lock.mkdir()
    card.put("Bird/state/player", "damaged")
    check(card.enter() == 1 and card.who() == "-\n" and card.covered(), "changed without knowing the writer")
    lock.rmdir()
    card.put("Bird/state/player", "2\n")
    check(card.enter() == 0 and card.who() == "2\n", "it did not recover from an unknown writer")

    # A save still on its way goes by the usual paths: its folders stay until it is there.
    for name in ("save-queue.lock", "save-writer.lock"):
        card.put("Bird/state/player", "2\n")
        check(card.enter() == 0, "the way back")
        with open(card.top/"run/bird"/name, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            check(card.enter() == 0, "the same person waited")
            card.put("Bird/state/player", "damaged")
            late = subprocess.Popen(["chroot", card.top, "/usr/bin/bird-players", "enter"], stderr=subprocess.DEVNULL)
            time.sleep(.3)
            check(late.poll() is None and card.who() == "2\n" and card.covered(), "changed under a writer")
        check(late.wait(5) == 1 and card.who() == "-\n" and not card.covered(), "it did not go on")
    (card.card/"Bird/state/player").unlink()
    check(card.enter() == 0, "the way back")
    shutil.rmtree(card.card/"Bird/players")
    shutil.rmtree(card.seen(".config/bird-players"))
    check(card.enter() == 0 and card.first_files() == before, "not as at the start")


def screens(card):
    before = card.first_files()
    names = card.card/"Bird/players/names"
    resume = card.top/"run/bird/bird-launcher-ui-resume"
    lock = card.card/"Bird/state/lock"

    check(card.screen("b", shot="none") == 0 and not names.exists(), "looking wrote something")
    # Add: down to the last row, a name of one letter, START to finish.
    card.screen("down", "down", "a", shot="name")
    card.screen("down", "down", "a", "a", "start", "b", shot="added")
    people = [line.split("\t") for line in names.read_text().splitlines()]
    check([p[0] for p in people] == ["1", "2"] and people[1][1] and people[1][2] == "player", people)

    # Choosing: the menu starts anew, and the choice is on the card.
    resume.write_text("x")
    # A lock file the card cannot look up is different from no lock.
    lock.symlink_to(lock.name)
    card.screen("down", "a", "a", "b")
    check(card.choice() is None and not card.covered() and lock.is_symlink() and resume.exists(),
          "a failed lock check changed the player")
    lock.unlink()
    check(card.screen("down", "a") == 0, "the screen stayed")
    check(card.who() == card.choice() == "2\n" and not resume.exists(), "the second player was not chosen")
    card.screen(shot="playing")
    check(card.screen("up", "a") == 0 and card.choice() is None and card.who() is None and not card.covered(),
          "the way back to the first person")

    # A save that only RAM has goes to the card first, or nobody changes.
    claim = card.top/"run/bird/unsaved-7"
    claim.mkdir()
    (claim/"0.path").write_text("x")
    full = card.top/"run/bird/card-full"
    full.write_text("")
    card.screen("down", "a", "a", "b", shot="refused")
    check(claim.exists() and card.choice() is None and not card.covered(), "changed over an unwritten save")
    full.unlink()
    card.screen("down", "a")
    check(not claim.exists() and card.choice() == "2\n", "the writer was not waited for")
    check((card.top/"run/bird/saver").read_text() == "save-again\nsave-again\n", "the writer")
    # Refused once, and a later one is on the card: only for rescue, and it says whose.
    for part in ("0.path", "failed", "superseded"):
        (claim/part).parent.mkdir(exist_ok=True)
        (claim/part).write_text("x")
    card.screen("up", "a")
    check(card.choice() is None and claim.exists() and (claim/"player").read_text() == "2\n", "a rescue copy blocked")
    card.screen("down", "a")
    check(card.choice() == "2\n" and (claim/"player").read_text() == "2\n", "a rescue copy changed its owner")
    # Still on its way: that one counts.
    (claim/"job").write_text("x")
    full.write_text("")
    card.screen("up", "a", "a", "b")
    check(card.choice() == "2\n", "changed over a save on its way")
    full.unlink()
    shutil.rmtree(claim)
    # Empty: a game that crashed before it wrote.
    claim.mkdir()
    card.screen("up", "a")
    check(card.choice() is None, "an empty claim blocked")
    claim.rmdir()

    # The films of Last time go by path: none may land with the next person.
    films = card.top/"run/bird/films.lock"
    (card.top/f"run/bird/film-{1:020d}").write_text("x")
    writer = subprocess.Popen([sys.executable, "-c", """
import fcntl, signal, sys, time
def stop(*_):
    time.sleep(.1)
    open(sys.argv[2], "w").write("gone")
    sys.exit(0)
signal.signal(signal.SIGTERM, stop)
f = open(sys.argv[1], "w"); fcntl.lockf(f, fcntl.LOCK_EX); print("on", flush=True); time.sleep(60)""",
                               films, card.top/"run/bird/gone"], stdout=subprocess.PIPE)
    process_read(writer, writer.stdout.readline, "film writer lock ready")
    card.screen("down", "a")
    check(card.choice() == "2\n" and not list((card.top/"run/bird").glob("film-*")), f"a film waits for the next person: {card.choice()} {os.listdir(card.top/"run/bird")}")
    check((card.top/"run/bird/gone").exists() and writer.wait(2) == 0, "changed while a film was written")
    card.screen("up", "a")
    check(card.choice() is None, "the way back after a film")

    # A kid: marked, then the lock is there before the folders are.
    card.screen("down", "x", "down", "a", shot="kid")
    card.screen("down", "x", "down", "a", "a", "b")
    check(names.read_text().splitlines()[1].endswith("\tkid"), names.read_text())
    card.screen("down", "a")
    check(lock.read_text().strip() == "kids" and card.choice() == "2\n", "a kid without the lock")
    card.screen("up", "a")
    check(lock.exists() and card.choice() is None, "choosing someone unlocked the menu")
    lock.unlink()

    # The choice is already visible when its directory fails to sync.
    fail_sync = card.top/"run/bird/fail-choice-sync"
    fail_sync.touch()
    resume.write_text("old")
    card.screen("down", "a", "a")
    check(not fail_sync.exists() and card.who() == card.choice() == "2\n", "the choice was not recovered")
    check(lock.read_text().strip() == "kids" and not resume.exists(), "the new player lost the kids lock or kept the old menu")
    card.screen("up", "a")
    lock.unlink()

    # The guest, twice: going on keeps the saves, fresh deletes only the guest's.
    card.screen("down", "down", "a")
    check(card.choice() == "guest\n" and card.who() == "guest\n", "no guest")
    (card.seen("bird-data/Saves")/"g.srm").write_text("guest")
    card.put("Bird/players/2/Saves/two.srm", "two")
    card.screen("up", "up", "a")
    card.screen("down", "down", "a", shot="guest")
    card.screen("down", "down", "a", "down", "a")
    check((card.seen("bird-data/Saves")/"g.srm").exists(), "going on lost the guest's saves")
    card.screen("up", "up", "a")
    card.screen("down", "down", "a", "a", shot="fresh")
    card.screen("down", "down", "a", "a", "a")
    check(card.choice() == "guest\n" and not (card.seen("bird-data/Saves")/"g.srm").exists(), "not fresh")
    check((card.card/"Bird/players/2/Saves/two.srm").read_text() == "two", "someone else's saves were deleted")
    card.screen("up", "up", "a")

    # Removing hides the name and keeps the saves; the number never comes back.
    card.screen("down", "x", "down", "down", "a", "down", "a", "b")  # the question starts on KEEP
    check(names.read_text().splitlines()[1].endswith("\tremoved\tkid"), names.read_text())
    check((card.card/"Bird/players/2/Saves/two.srm").exists(), "removing deleted saves")
    card.screen("down", "down", "a", shot="again")
    card.screen("down", "down", "a", "a", "a", "start", "b")
    check(names.read_text().splitlines()[-1].startswith("3\t"), names.read_text())
    card.screen("down", "down", "down", "down", "a", "b")     # "Restore <name>" has its own row
    check("2\t" in names.read_text() and "removed" not in names.read_text(), names.read_text())
    # The list with a removed child is read as whole, and Kid mode comes back with them.
    check(names.read_text().splitlines()[1].endswith("\tkid"), names.read_text())
    check(not list(names.parent.glob(names.name + "*damaged*")), "a list with a removed child was taken for damaged")

    # Without the list of names, or with a choice nobody can read, everyone is still there.
    names.unlink()
    card.screen("down", "a")
    check(card.choice() == "2\n", "a lost list lost the player")
    card.put("Bird/state/player", "??\n")
    check(card.enter() == 1, "entered as nobody")
    card.screen(shot="nobody")
    card.screen("a")
    check(card.choice() is None and card.who() is None, "the first person could not come back")
    check(card.first_files() == before, "the first person's files changed")


def main():
    subprocess.run([sys.executable, "-B", ROOT/"tools/save-model/players.py"], check=True)
    with tempfile.TemporaryDirectory(prefix="bird-players-") as temp:
        card = Card(Path(temp))
        try:
            program(card)
            print("ok - folders in place, back again, damaged and half done")
            screens(card)
            print("ok - adding, choosing, a kid, the guest, removing, an unwritten save")
        finally:
            subprocess.run(["umount", "-R", "-l", card.top/"storage/bird-data"], capture_output=True)
            for line in reversed(Path("/proc/self/mountinfo").read_text().splitlines()):
                if line.split()[4].startswith(str(card.top)):
                    subprocess.run(["umount", "-l", line.split()[4]], capture_output=True)


if __name__ == "__main__":
    main()
