#!/usr/bin/env python3
"""Every public build's own updater has to take the next build.

check-update-path.py NEW.birdupdate OLD.birdupdate...

release.sh runs this with the update file of each public build. Nothing on a
card that is out there can be repaired from here: whatever its updater refuses,
it refuses for ever. So this makes a card of OLD in a folder and lets the
updater that OLD itself holds install NEW, go back, install it again and keep
it. Each hands over to the other as on the handheld. OLD is then deleted, and
NEW is all there is. In between it goes back once more and deletes NEW, as the
screen that adds and deletes emulators does.

The card's loader is each one that OLD was signed for. Which bytes a loader has
is not looked at, and neither is FAT: tools/cloud/check-update-guest.py has a
card for that. An OLD below NEW's "follows" is only named, with the number of
the build it needs in between.

The card has an older one of the first look that NEW lists. The new one is not
there, which may stop nothing.

From build 41 on an update is one try first (docs/LOADER_SAFETY.md): the clock chip's
page is the file `clock` here, and restart() does what the loader and the new build's
first menu do with it.

The answers are given here, so no screen is drawn. Exit 0: every OLD took NEW.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve()
RESTART = 10
ARMED, TRIED, WORD = 0x42545231, 0x42545232, 0x11c  # kernel/bird-boot/agreement.h, and where it is.
STORAGE = "Bird/runtime/storage.ext4"


# ---- on the card: this file again, inside one build's updater ----
def act(updater, card, loader, answers, argv):
    """What `handheld.py ARGV` of the build in `updater` does on this card."""
    import contextlib
    sys.path.insert(0, updater)
    import handheld as h
    left = list(answers)

    class Console:
        def show(self, *lines):
            print("SCREEN", " / ".join(x for x in lines if x), flush=True)

        def ask(self, *lines, seconds=120):
            self.show(*lines)
            if not left:
                sys.exit("a question without an answer: " + " / ".join(x for x in lines if x))
            return left.pop(0) == "A"

        def tell(self, *lines):
            self.show(*lines)

        def working(self, count):
            pass

    h.check_loader = lambda disk: loader
    h.card_map.look = lambda device: []
    card = Path(card)
    if hasattr(h.u, "Word"):  # Older builds have none.
        class Word(h.u.Word):
            AT = 0

            def __init__(self):
                super().__init__(str(card/"clock"))

            def stop_watchdog(self):
                print("the watchdog is stopped", flush=True)
        h.u.Word, h.u.BOARD = Word, card/"board"

    def execv(python, args):
        """The installer that the update brings: argv[2] is its handheld.py."""
        os.chdir("/")
        real(python, [python, "-I", "-B", str(HERE), "--act", str(Path(args[2]).parent), str(card), loader,
                      "".join(left) or "-", *args[3:]])
    real, os.execv = os.execv, execv
    here = h.Card(flash=card/"flash", data=card/"data", work=card/"run", disk=card/"disk", volume=None,
                  cmdline=card/"cmdline", power=card/"power",
                  writable=lambda flash, at: contextlib.nullcontext(flash), console=Console())
    here.parts, here.loops, here.settled = card/"parts", card/"loops", card/"run/settled"
    if argv[:1] == ["trial"]:
        return h.settle_trial(here)
    if argv[:1] == ["part"]:
        return h.part(here, *argv[1:])
    return h.run(here, argv)


# ---- on the computer ----
def description(path):
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("build.json"))


def older_look(card, update):
    """A look that NEW has a newer version of. The card keeps it."""
    with zipfile.ZipFile(update) as archive:
        listed = archive.read("boot/update/along.tsv").decode() if "boot/update/along.tsv" in archive.namelist() else ""
    found = re.search(r"^apps/([a-z0-9-]+)-[0-9]+\.birdapp\t", listed, re.M)
    if not found:
        return None
    apps = card/"data/Bird/apps"
    apps.mkdir(parents=True)
    (apps/"installed.tsv").write_text(f"bird-apps 1\napp\t{found[1]}\t1\t1.0\t9\tA LOOK\nend\t1\n")
    (apps/f"{found[1]}-1.birdapp").write_text("an old one")
    return apps/f"{found[1]}-1.birdapp"


def around(card):
    """What the updater looks at besides the two drives."""
    for name, body in (("power/capacity", "80\n"), ("power/status", "Discharging\n"), ("disk", ""),
                       ("board", "anbernic,rg34xx-sp\0allwinner,sun50i-h700\0"), ("clock", "\0"*4096)):
        (card/name).parent.mkdir(parents=True, exist_ok=True)
        (card/name).write_text(body)
    (card/"loops").mkdir()


def make_card(card, update):
    """The card of a person who runs the build of this update file."""
    desc = description(update)
    release, flash, data = desc["release"], card/"flash", card/"data"
    with zipfile.ZipFile(update) as archive:
        for tree, root in (("boot", flash/"bird-releases"/release), ("runtime", data/"Bird/runtime"/release)):
            for name in desc[tree]:
                target = root/name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(f"{tree}/{name}") as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out, 1 << 20)
        for name in ("build.json", "build.sig"):
            (data/f"Bird/runtime/{release}.{name}").write_bytes(archive.read(name))
    (flash/"extlinux").mkdir()
    shutil.copy(flash/"bird-releases"/release/"extlinux/extlinux.conf", flash/"extlinux/extlinux.conf")
    (data/"Bird/layout").write_text("bird-layout-v1-A\n")
    with (data/STORAGE).open("wb") as f:
        f.truncate(256 << 20)
        f.seek(1080)
        f.write(b"\x53\xefuser settings")
    for name, body in (("data/ROMS/GB/Test.sav", "saved"), ("data/Bird/state/favorites.txt", "GB/Test.gb\n")):
        (card/name).parent.mkdir(parents=True, exist_ok=True)
        (card/name).write_text(body)
    around(card)
    return release


def running(card, selector="extlinux"):
    line = (card/f"flash/extlinux/{selector}.conf").read_text()
    return next(w for w in line.split() if w.startswith("bird_release=")).split("=", 1)[1]


def builds(card):
    return sorted(p.name[:-len(".build.json")] for p in (card/"data/Bird/runtime").glob("*.build.json"))


def restart(card, loader):
    """What the loader does with a try, and then the first menu of that build."""
    with (card/"clock").open("r+b") as clock:
        clock.seek(WORD)
        if int.from_bytes(clock.read(4), "little") != ARMED:
            return ""
        clock.seek(WORD)
        clock.write(TRIED.to_bytes(4, "little"))
    code, said = step(card, loader, "", "trial", release=running(card, "trial"))
    with (card/"clock").open("rb") as clock:
        clock.seek(WORD)
        if code or clock.read(4) != bytes(4) or running(card) != running(card, "trial"):
            sys.exit(f"FAILED: the new build's one try did not count: exit {code}\n{said}")
    return said


def step(card, loader, answers, *argv, release=None):
    """The running build's updater with these buttons, and the restart it asks for.
    (status, what the screen said)"""
    release = release or running(card)
    (card/"cmdline").write_text(f"quiet bird_release={release}\n")
    updater = card/"flash/bird-releases"/release/"update"
    shutil.rmtree(card/"run", ignore_errors=True)
    done = subprocess.run([sys.executable, "-I", "-B", HERE, "--act", updater, card, loader, answers or "-", *argv],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return done.returncode, done.stdout + (restart(card, loader) if done.returncode == RESTART else "")


def check(card, new, old, loader, brief=False):
    """One OLD with one loader."""
    before, after = make_card(card, old), description(new)["release"]
    offered, look = card/"data"/new.name, older_look(card, new)

    def expect(what, got, status, active, held):
        code, said = got
        if (code, running(card), builds(card)) != (status, active, sorted(held)):
            sys.exit(f"FAILED: {before}, loader {loader[:8]}: {what}: exit {code}, runs {running(card)}, "
                     f"holds {builds(card)}\n{said}")

    def offer():
        shutil.copyfile(new, offered)
    offer()
    expect("install", step(card, loader, "A"), RESTART, after, [before, after])
    if not brief:
        expect("go back", step(card, loader, "BA"), RESTART, before, [before, after])
        expect("delete the newer one", step(card, loader, "", "part", "forget"), 0, before, [before])
        offer()
        expect("install again", step(card, loader, "A"), RESTART, after, [before, after])
        expect("go back again", step(card, loader, "BA"), RESTART, before, [before, after])
        offer()
        expect("install over the newer one", step(card, loader, "A"), RESTART, after, [before, after])
    # B: a build that knows where its updates lie asks to get the look over Wi-Fi.
    expect("keep", step(card, loader, "AB"), 0, after, [after])
    kept = [(card/"data"/name).read_bytes() for name in ("ROMS/GB/Test.sav", "Bird/state/favorites.txt")]
    if kept != [b"saved", b"GB/Test.gb\n"] or offered.exists():
        sys.exit(f"FAILED: {before}: a save or a list changed, or the update file stayed")
    if look and not look.is_file():
        sys.exit(f"FAILED: {before}: a look is gone and its new version did not come")


def main(argv):
    if argv[:1] == ["--act"]:
        updater, card, loader, answers, *rest = argv[1:]
        return act(updater, card, loader, answers.replace("-", ""), rest)
    if len(argv) < 2 or argv[0].startswith("-"):
        sys.exit(__doc__)
    new, *olds = map(Path, argv)
    target = description(new)
    for old in olds:
        desc = description(old)
        if desc["build"] < target["follows"]:
            print(f"{desc['release']} (build {desc['build']}): needs build {target['follows']} or later first")
            continue
        for n, loader in enumerate(desc["loaders"]):
            with tempfile.TemporaryDirectory(dir=new.parent) as temp:
                check(Path(temp), new, old, loader, brief=n > 0)
        print(f"{desc['release']} (build {desc['build']}): installs {target['release']}, goes back and keeps it, "
              f"{len(desc['loaders'])} loaders")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
