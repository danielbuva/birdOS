#!/usr/bin/env python3
"""Settings > Applications > Emulators (docs/CHOICES.md).

emulators.py RELEASE_DIR    the running build's folder on BIRD

Only the things that are parts of the running build are listed: the big
emulators, the ones a person chooses one by one, PortMaster, books. The updater
deletes them and adds them back (handheld.py part). The other emulators are
always on the card and have no row.
The screens are bird-ask's (apps/kit/README.md).
"""
import json
import os
import select
from pathlib import Path
import shutil
import subprocess
import sys

DATA = Path(os.environ.get("BIRD_DATA", "/storage/bird-data"))
# Never covered by another player's folders (docs/PLAYERS.md).
REAL = Path(os.environ.get("BIRD_REAL_DATA", "/run/bird-data"))
CMDLINE = Path(os.environ.get("BIRD_CMDLINE", "/proc/cmdline"))
ASK = os.environ.get("BIRD_ASK", "/usr/bin/bird-ask")

# The cores a card carries only when chosen (CHOSEN in alpha-parts.py).
CHOSEN = ("quasi88", "x1", "np2kai", "opera", "nano_j2me", "vice_xvic", "vice_xplus4", "vice_x128",
          "vice_xpet", "ecwolf", "cannonball", "onscripter", "applewin", "hypseushw")
BIG = ("ppsspp", "ds", "dsperate", "arcade", "scummvm", "scummvm-cjk", "scummvm-ultima",
       "portmaster-runtime", "compat32", "koreader", *("core-" + c.replace("_", "-") for c in CHOSEN))
# What stays when one without save folders of its own goes.
STAYS = {"ppsspp": "Your games and its saves stay.", "ds": "Your games and its saves stay.",
         "dsperate": "Your games and their saves stay.",
         "portmaster-runtime": "32-bit ports go with it. Your ports and saves stay.",
         "compat32": "32-bit ports won't start. Your ports and saves stay.", "koreader": "Your books stay.",
         "scummvm-cjk": "Some ScummVM games then show no text or don't start.",
         "scummvm-ultima": "The Ultima games in ScummVM then don't start."}
WITH = {"scummvm": ("scummvm-cjk", "scummvm-ultima")}  # its data goes with it
CORES = {"arcade": ("fbneo", "mame2003_plus"), "scummvm": ("scummvm",),
         **{"core-" + c.replace("_", "-"): (c,) for c in CHOSEN}}
# handheld.py part's answers (its own head lists them).
WAITING, RETURNED, NO_FILE = 3, 4, 5


class Screen:
    def __init__(self):
        # Unbuffered, so select() in stopped() sees every answer that waits.
        self.ask = subprocess.Popen([ASK], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.back = False

    def send(self, *fields):
        line = "\t".join(str(f).replace("\t", " ").replace("\n", " ") for f in fields) + "\n"
        self.ask.stdin.write(line.encode())

    def answer(self, *fields):
        self.send(*fields)
        return self.ask.stdout.readline().decode().rstrip("\n") or "back"

    def working(self, title, text):
        """A page that offers no button."""
        self.send("progress", title, text, 0, 1, "")

    def stopped(self):
        """Was B pressed on a working page? Takes those answers out, so that
        none of them answers the next question."""
        while select.select([self.ask.stdout], [], [], 0.2)[0]:
            if not self.ask.stdout.readline():
                break
            self.back = True
        return self.back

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


def rows(release_dir):
    """(name, title, on card) for everything this card can delete or add."""
    try:
        packs = json.loads(read(DATA / f"Bird/runtime/{release_name()}.build.json"))["packs"]
    except (ValueError, KeyError, TypeError, RecursionError):
        packs = {}
    out = []
    for line in read(release_dir / "update/parts.tsv").splitlines():
        name, _, title = line.partition("\t")
        if title and name in BIG and isinstance(packs, dict) and name in packs:
            out.append((name, title, (DATA / f"Bird/runtime/{release_name()}/packs/{name}.birdpack").is_file()))
    return sorted(out, key=lambda r: r[1].lower())


def save_folders(name):
    """The folders that only this emulator writes, of every player."""
    real = REAL if REAL.is_dir() else DATA
    homes = [real, *sorted(p for p in (real / "Bird/players").glob("*") if p.is_dir())]
    found = []
    for home in homes:
        for core in CORES.get(name, ()):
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
    screen.working(title, "DELETING" if action == "delete" else "ADDING")
    status, said = run_part(release_dir, action, name)
    screen.stopped()
    if status == RETURNED:
        if not screen.confirm("DELETE THE OTHER VERSION?",
                              "This card still holds the version you went back from. It has to go first."):
            return False
        screen.working(title, "DELETING THE OTHER VERSION")
        status, said = run_part(release_dir, "forget")
        if status == 0:
            screen.working(title, "DELETING" if action == "delete" else "ADDING")
            status, said = run_part(release_dir, action, name)
        screen.stopped()
    if status == 0:
        return True
    if status == WAITING:
        screen.tell("KEEP THE UPDATE FIRST", "Open Settings, System, Software update and keep it or go back.")
    elif status == NO_FILE:
        screen.tell("NO UPDATE FILE", "Put the update file of this version on the card, then add it again.")
    else:
        screen.tell("NOT CHANGED", said)
    return False


def delete(screen, release_dir, name, title):
    folders = save_folders(name)
    games = games_with_saves(folders)
    after = STAYS.get(name, "Your games and saves stay.") + " You can add it again from an update file."
    if not screen.confirm(f"DELETE {title.upper()}?", after):
        return
    erase = False
    if games:
        # No comes first, and B gives the whole delete up.
        answer = screen.answer("list", "DELETE GAME SAVE FILES TOO?", "A SELECT   B CANCEL", 0,
                               "NO, KEEP THEM", "", "YES, DELETE", f"{games} GAMES, ALL PLAYERS")
        if answer not in ("row\t0", "row\t1"):    # X, Y, B or an error: nothing changes
            return
        erase = answer == "row\t1"
    screen.back = False
    # Its data first: after a power cut the row still says ON CARD, and deleting
    # it again finishes the job.
    extras = [e for e in WITH.get(name, ())
              if (DATA / f"Bird/runtime/{release_name()}/packs/{e}.birdpack").is_file()]
    for index, part in enumerate([*extras, name]):
        if not change(screen, release_dir, "delete", part, title):
            if index:
                screen.tell("PART OF IT IS DELETED", "Delete it again to finish.")
            return
    # The last look before the only step that can't be undone.
    if screen.stopped() and erase:
        screen.tell("SAVE FILES KEPT", f"You pressed B. {title} is deleted, its save files stayed.")
    elif erase:
        for folder in folders:
            shutil.rmtree(folder, ignore_errors=True)
        os.sync()
        if any(f.exists() for f in folders):
            screen.tell("SOME SAVE FILES STAYED", "They could not all be deleted.")


def add(screen, release_dir, marked, here):
    """Several in one go, one after the other. The first that can't ends it."""
    what = marked[0][1].upper() if len(marked) == 1 else f"{len(marked)} EMULATORS"
    if not screen.confirm(f"ADD {what}?", ", ".join(title for _, title, _ in marked) + "." +
                          (" PortMaster comes with it." if any(n == "compat32" for n, _, _ in marked) else "")):
        return
    failed = []
    for name, title, _ in marked:
        if not change(screen, release_dir, "add", name, title):
            return
        if any(run_part(release_dir, "add", e)[0] for e in WITH.get(name, ()) if e in here):    # not every build has both
            failed.append(title)
    if failed:
        screen.tell("PART OF IT IS MISSING",
                    f"{', '.join(failed)} is added, but not all of its data. Add what shows NOT INSTALLED.")


def main(release_dir):
    screen = Screen()
    try:
        if read(DATA / "Bird/state/player").strip() == "guest":
            screen.tell("NOT AS A GUEST", "A guest can't change what is on the card.")
            return 0
        selected, chosen = 0, set()
        while True:
            found = rows(release_dir)
            if not found:
                screen.tell("ADD OR DELETE EMULATORS", "This build has nothing that can be deleted.")
                return 0
            fields = []
            for name, title, on in found:
                fields += [title, "ON CARD" if on else "SELECTED" if name in chosen else "NOT INSTALLED"]
            marked = [row for row in found if row[0] in chosen and not row[2]]
            foot = f"A SELECT   X ADD {len(marked)}   B BACK" if marked else "A SELECT   B BACK"
            answer = screen.answer("list", "ADD OR DELETE EMULATORS", foot, selected, *fields)
            if answer.startswith("x\t"):
                if marked:
                    add(screen, release_dir, marked, {row[0] for row in found})
                    chosen.clear()
                continue
            if answer.startswith("y\t"):
                continue
            if not answer.startswith("row\t"):
                return 0
            selected = int(answer.split("\t")[1])
            name, title, on = found[selected]
            if on:
                delete(screen, release_dir, name, title)
            else:
                chosen ^= {name}
    finally:
        screen.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(Path(sys.argv[1])))
