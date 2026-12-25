#!/usr/bin/env python3
"""Manage > Software > Emulators (docs/CHOICES.md).

emulators.py RELEASE_DIR    the running build's folder on BIRD

An emulator that is a part of the running build is deleted and added back by the
updater (handheld.py part). One that is inside SYSTEM is switched off and on: a
"-NAME" line in choices.txt, which bird-part.h reads at a game's start.
The screens are bird-ask's (apps/kit/README.md).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

DATA = Path(os.environ.get("BIRD_DATA", "/storage/bird-data"))
# Never covered by another player's folders (docs/PLAYERS.md).
REAL = Path(os.environ.get("BIRD_REAL_DATA", "/run/bird-data"))
SYSTEM = Path(os.environ.get("BIRD_SYSTEM", "/"))
CMDLINE = Path(os.environ.get("BIRD_CMDLINE", "/proc/cmdline"))
ASK = os.environ.get("BIRD_ASK", "/usr/bin/bird-ask")

OTHERS = ("ppsspp", "ds", "openbor", "arcade", "scummvm")  # beside core-*
WITH = {"scummvm": ("scummvm-cjk", "scummvm-ultima")}  # its data goes with it
CORES = {"arcade": ("fbneo", "mame2003_plus"), "scummvm": ("scummvm",)}
# handheld.py part's answers (its own head lists them).
WAITING, RETURNED, NO_FILE = 3, 4, 5


class Screen:
    def __init__(self):
        self.ask = subprocess.Popen([ASK], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def send(self, *fields):
        print("\t".join(str(f).replace("\t", " ").replace("\n", " ") for f in fields),
              file=self.ask.stdin, flush=True)

    def answer(self, *fields):
        self.send(*fields)
        return self.ask.stdout.readline().rstrip("\n") or "back"

    def confirm(self, title, text):
        return self.answer("confirm", title, text, "YES", "NO") == "yes"

    def tell(self, title, text):
        self.answer("message", title, text)

    def close(self):
        self.ask.stdin.close()
        self.ask.wait()


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def release_name():
    for word in read(CMDLINE).split():
        if word.startswith("bird_release="):
            return word.split("=", 1)[1]
    return ""


def cores_of(name):
    if name.startswith("core-"):
        return (name[5:].replace("-", "_"),)
    return CORES.get(name, ())


def switched_off():
    return {line.strip()[1:] for line in read(DATA / "Bird/choices.txt").split("\n") if line.startswith("-")}


def switch(name, on):
    """Blank or add the card's "-NAME" line in place. The file keeps its size, so
    nothing is allocated and a cut leaves the other lines alone."""
    path = DATA / "Bird/choices.txt"
    try:
        data = path.read_bytes()
    except OSError:
        data = b""
    if data and not data.startswith(b"bird-choices 1\n"):
        return False
    line = f"-{name}\n".encode()
    lines = data.split(b"\n")
    if on:
        new = b"\n".join(b" " * len(row) if row.rstrip() == line[:-1] else row for row in lines)
    else:
        if line[:-1] in (row.rstrip() for row in lines):
            return True
        # Into the spaces that fill the file, or after it.
        end = data.rfind(b"\n", 0, len(data.rstrip(b" \n")) + 1) + 1
        end = end or len(data)
        if not data:
            new = b"bird-choices 1\n" + line
        elif data[end:].strip(b" \n") == b"" and len(data) - end >= len(line):
            new = data[:end] + line + data[end + len(line):]
        else:
            new = data.rstrip(b" \n") + b"\n" + line
    fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o644)
    try:
        if os.pwrite(fd, new, 0) != len(new):
            return False
        os.fsync(fd)
    finally:
        os.close(fd)
    return True


def rows(release_dir):
    """(name, title, kind, on) for every emulator this card can change."""
    build = json.loads(read(DATA / f"Bird/runtime/{release_name()}.build.json") or "{}")
    packs = build.get("packs", {})
    off, out = switched_off(), []
    for line in read(release_dir / "update/parts.tsv").splitlines():
        name, _, title = line.partition("\t")
        if not title or not (name.startswith("core-") or name in OTHERS):
            continue
        if name in packs:
            out.append((name, title, "part",
                        (DATA / f"Bird/runtime/{release_name()}/packs/{name}.birdpack").is_file()))
            continue
        program = SYSTEM / ("usr/bin/OpenBOR" if name == "openbor" else
                            f"usr/lib/libretro/{''.join(cores_of(name)[:1])}_libretro.so")
        if (name == "openbor" or name.startswith("core-")) and program.is_file():
            out.append((name, title, "switch", name not in off))
    return sorted(out, key=lambda r: r[1].lower())


def save_folders(name):
    """The folders that only this emulator writes, of every player."""
    real = REAL if REAL.is_dir() else DATA
    homes = [real, *sorted(p for p in (real / "Bird/players").glob("*") if p.is_dir())]
    found = []
    for home in homes:
        for core in cores_of(name):
            found += [home / "Saves" / f"{core}_p2", home / "States" / core,
                      *sorted((home / "States").glob(f"{core}_p2_s*"))]
    return [f for f in found if f.is_dir() and not f.is_symlink()]


def games_with_saves(folders):
    games = set()
    for folder in folders:
        for directory, _, files in os.walk(folder):
            if files:
                # Saves/CORE/SYSTEM/GAME/file: one game, whichever folder holds it.
                games.add((folder.parent.parent, os.path.relpath(directory, folder)))
    return len(games)


def run_part(release_dir, *arguments):
    done = subprocess.run([sys.executable, "-B", str(release_dir / "update/handheld.py"), "part", *arguments],
                          capture_output=True, text=True)
    last = (done.stdout.strip().splitlines() or [""])[-1]
    print(f"bird emulators: {' '.join(arguments)}: {done.returncode} {last}", flush=True)
    return done.returncode, last


def change(screen, release_dir, action, name, title):
    """One delete or add, with what has to come first. True if done."""
    screen.send("progress", title, "DELETING" if action == "delete" else "ADDING", 0, 1)
    status, said = run_part(release_dir, action, name)
    if status == RETURNED:
        if not screen.confirm("DELETE THE OTHER VERSION?",
                              "This card still holds the version you went back from. It has to go first."):
            return False
        status, said = run_part(release_dir, "forget")
        if status == 0:
            screen.send("progress", title, "DELETING" if action == "delete" else "ADDING", 0, 1)
            status, said = run_part(release_dir, action, name)
    if status == 0:
        return True
    if status == WAITING:
        screen.tell("KEEP THE UPDATE FIRST", "Open Manage, Software, Updates and keep it or go back.")
    elif status == NO_FILE:
        screen.tell("NO UPDATE FILE", "Put the update file of this version on the card, then add it again.")
    else:
        screen.tell("NOT CHANGED", said)
    return False


def delete(screen, release_dir, name, title):
    folders = save_folders(name)
    games = games_with_saves(folders)
    after = ("Your games and saves stay." if cores_of(name) else
             "Your games and its saves stay.") + " You can add it again from an update file."
    if not screen.confirm(f"DELETE {title.upper()}?", after):
        return
    erase = False
    if games:
        # No comes first, and B gives the whole delete up.
        answer = screen.answer("list", "DELETE GAME SAVE FILES TOO?", "A CHOOSE   B CANCEL", 0,
                               "NO, KEEP THEM", "", "YES, DELETE THEM", f"{games} GAMES")
        if answer == "back":
            return
        erase = answer == "row 1"
    if not change(screen, release_dir, "delete", name, title):
        return
    for extra in WITH.get(name, ()):
        if (DATA / f"Bird/runtime/{release_name()}/packs/{extra}.birdpack").is_file():
            run_part(release_dir, "delete", extra)
    if erase:
        for folder in folders:
            shutil.rmtree(folder, ignore_errors=True)
        os.sync()
        if any(f.exists() for f in folders):
            screen.tell("SOME SAVE FILES STAYED", "They could not all be deleted.")


def main(release_dir):
    screen = Screen()
    try:
        if read(DATA / "Bird/state/player").strip() == "guest":
            screen.tell("NOT AS A GUEST", "A guest can't change which emulators are on the card.")
            return 0
        selected = 0
        while True:
            found = rows(release_dir)
            if not found:
                screen.tell("EMULATORS", "This build has none that can be changed.")
                return 0
            fields = []
            for _, title, kind, on in found:
                fields += [title, ("ON CARD" if on else "DELETED") if kind == "part" else ("ON" if on else "OFF")]
            answer = screen.answer("list", "EMULATORS", "A CHANGE   B BACK", selected, *fields)
            if not answer.startswith("row "):
                return 0
            selected = int(answer.split()[1])
            name, title, kind, on = found[selected]
            if kind == "switch":
                if not switch(name, not on):
                    screen.tell("NOT CHANGED", "The card's list of choices could not be written.")
            elif on:
                delete(screen, release_dir, name, title)
            elif screen.confirm(f"ADD {title.upper()}?", "It comes from the update file on the card."):
                if change(screen, release_dir, "add", name, title):
                    for extra in WITH.get(name, ()):
                        run_part(release_dir, "add", extra)
    finally:
        screen.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(Path(sys.argv[1])))
