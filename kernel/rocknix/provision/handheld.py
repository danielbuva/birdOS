#!/usr/bin/env python3
"""Install a signed update file on the handheld (docs/ONE_BUILD_UPDATE.md).

handheld.py                    Tools > Update: keep, go back or look for a file
handheld.py apply FILE TRUST   the new build's own copy installs FILE
handheld.py pack BUNDLE FILE   make the update file from a signed bundle (host)
handheld.py announce FILE URL OUT   what a console finds when it looks for FILE over Wi-Fi (host)

A release carries this and offline.py in update/ with the public keys it
trusts. The running build does only what cannot change after it ships: check
the signature with its own keys, then run the installer that the signed update
itself holds. Everything else can be fixed by the next update.

It never writes saves, settings or STORAGE. Exit 10 asks for a restart.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import time
import zipfile

import card_map
import offline as u
import themes
import wireless

SUFFIX = ".birdupdate"
TRUST = "update/trust.pubs"
INSTALLER = "update/"
RESTART = 10
SPARE = 64 << 20


def parts():
    """What a release carries in update/, beside its trusted keys (host)."""
    here = Path(__file__).resolve().parent
    names = ("handheld.py", "offline.py", "components.py", "layout.py", "pack-mount.sh", "card_map.py",
             "themes.py", "wireless.py")
    return {**{n: here/n for n in names}, "catalog.json": here.parents[2]/"site/catalog.json"}


# ---- BIRD ----
def check_loader(disk):
    """The digest of the loader at 8 KiB: a supported one, byte for byte."""
    with open(disk, "rb") as f:
        for digest, size in u.LOADERS.items():
            f.seek(8192)
            if hashlib.sha256(f.read(size)).hexdigest() == digest:
                return digest
    raise ValueError("this card does not hold a supported loader")


def check_files(device, data):
    """Two files on one block, or a used block marked free: deleting or writing
    anything could now damage a game or a save. Only a repair on a computer helps,
    and that may empty one of the two files. So the saves are copied off first.
    A power cut while an update was unpacked leaves this in its own temporary
    files. Those go out of the way instead, and are never deleted."""
    faults = card_map.look(device)
    for name in card_map.aside(faults, data):
        print("bird update: moved out of the way:", name, flush=True)
        faults = card_map.look(device)
    for fault in faults:
        print("bird update:", card_map.say(fault), flush=True)
    if faults:
        raise ValueError("copy saves off, then check on a computer")  # One screen line.


class Writable:
    """BIRD, writable at a private path. /flash and its binds stay read-only."""
    RDONLY, NOATIME, REMOUNT, BIND, REC, PRIVATE = 1, 1024, 32, 4096, 16384, 1 << 18

    def __init__(self, flash, at):
        import ctypes
        self.flash, self.at = flash, at
        self.libc = ctypes.CDLL(None, use_errno=True)

    def call(self, name, *args):
        import ctypes
        if getattr(self.libc, name)(*args) != 0:
            code = ctypes.get_errno()
            raise OSError(code, f"{name}: {os.strerror(code)}")

    def mount(self, source, target, flags):
        self.call("mount", *(os.fsencode(x) if x else None for x in (source, target)), None, flags, None)

    def __enter__(self):
        self.call("unshare", 0x20000)  # CLONE_NEWNS
        self.mount(None, "/", self.REC | self.PRIVATE)
        self.at.mkdir(parents=True, exist_ok=True)
        # Not recursive, so this shows BIRD without the running release's binds.
        self.mount(self.flash, self.at, self.BIND)
        self.mount(None, self.at, self.REMOUNT | self.NOATIME)
        return self.at

    def __exit__(self, *error):
        os.sync()
        self.mount(None, self.at, self.REMOUNT | self.NOATIME | self.RDONLY)
        # Detach: a passing look into the mount must not fail a finished step.
        self.call("umount2", os.fsencode(self.at), 2)


# ---- screen and buttons ----
# 5x7 columns, bit 0 on top, for ' ' to '_'.
FONT = bytes.fromhex(
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000808080808006060000000000000003e5149453e00427f4000426151494621"
    "41454b311814127f1027454545393c4a49493001710905033649494936064949291e0000000000000000000000000000"
    "0000000000000000000000020151090600000000007e1111117e7f494949363e414141227f4141221c7f494949417f09"
    "0909013e4149497a7f0808087f00417f41002040413f017f081422417f404040407f020c027f7f0408107f3e4141413e"
    "7f090909063e4151215e7f09192946464949493101017f01013f4040403f1f2040201f3f4038403f6314081463070870"
    "0807615149454300000000000000000000000000000000000000004040404040")
WIDTH, HEIGHT, SCALE = 720, 480, 3
BACKGROUND, TEXT = struct.pack("<I", 0x102040), struct.pack("<I", 0xffffff)
STEP = 8 << 20  # bytes between screen updates during long work
BTN_B, BTN_A = 304, 305  # by the printed legends on this handheld


def wrapped(lines, width=WIDTH//(6*SCALE)):
    """Lines that fit the screen, broken at spaces. A message is never cut off."""
    out = []
    for line in lines:
        while len(line) > width:
            cut = line.rfind(" ", 0, width + 1)
            cut = cut if cut > 0 else width
            out.append(line[:cut])
            line = line[cut:].lstrip(" ")
        out.append(line)
    return out[:HEIGHT//44]


def frame(lines):
    """One XRGB frame with the lines centred."""
    lines = wrapped(lines)
    out = bytearray(BACKGROUND * (WIDTH*HEIGHT))
    advance = 6*SCALE
    top = (HEIGHT - 44*len(lines))//2
    for n, line in enumerate(lines):
        line = line.upper()
        left = (WIDTH - len(line)*advance)//2
        for row in range(7*SCALE):
            at = ((top + 44*n + row)*WIDTH + left)*4
            pixels = b"".join(
                (TEXT if 0 <= ord(c)-32 < 64 and x < 5*SCALE and FONT[(ord(c)-32)*5 + x//SCALE] >> row//SCALE & 1
                 else BACKGROUND) for c in line for x in range(advance))
            out[at:at+len(pixels)] = pixels
    return bytes(out)


class Console:
    def __init__(self, fb="/dev/fb0", inputs=Path("/sys/class/input")):
        self.fb = fb
        self.pad = None
        self.lines, self.seen = (), 0
        for name in sorted(inputs.glob("event*/device/name")):
            if name.read_text().strip() == "H700 Gamepad":
                self.pad = os.open("/dev/input/"+name.parts[-3], os.O_RDONLY | os.O_NONBLOCK)
                break

    def show(self, *lines):
        self.lines, self.seen = lines, 0
        self.draw(lines)

    def draw(self, lines):
        with open(self.fb, "r+b", buffering=0) as out:
            out.write(frame(lines))

    def working(self, count):
        """Long checks read hundreds of MB. Show the amount rising."""
        before = self.seen
        self.seen += count
        if before // STEP != self.seen // STEP:
            self.draw((*self.lines, "", f"{self.seen >> 20} MB SO FAR"))

    def drain(self):
        try:
            while os.read(self.pad, 24*64):
                pass
        except BlockingIOError:
            pass

    def presses(self):
        """The buttons that went down since the last look."""
        data = os.read(self.pad, 24*64)
        events = (struct.unpack_from("<qqHHi", data, at) for at in range(0, len(data) - 23, 24))
        return [code for _, _, kind, code, value in events if kind == 1 and value == 1]

    def back(self):
        return BTN_B in self.presses()

    def ask(self, *lines, seconds=120):
        """True for A, False for B or no answer. A button already held or
        pressed before the question never answers it."""
        import select
        self.show(*lines)
        if self.pad is None:
            return False
        self.drain()
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.pad], [], [], left)[0]:
                break
            for code in self.presses():
                if code in (BTN_A, BTN_B):
                    return code == BTN_A
        return False

    def tell(self, *lines):
        self.ask(*lines, "", "PRESS A OR B", seconds=60)


def label(release):
    """What a tester reads: the version, then the commit that tells builds apart."""
    named = re.fullmatch(r"v(.+)-i([0-9a-f]+)", release)
    return (f"birdOS {named[1]}", f"build {named[2]}") if named else (release,)


# ---- the card ----
class Damaged(ValueError):
    """Not the signed bytes: this file can never be installed."""


class Card:
    def __init__(self, flash=Path("/flash"), data=Path("/storage/bird-data"), work=Path("/run/bird-update"),
                 disk="/dev/mmcblk0", volume="/dev/mmcblk0p2", cmdline=Path("/proc/cmdline"),
                 power=Path("/sys/class/power_supply/battery"), writable=Writable, console=None):
        self.flash, self.data, self.work, self.disk, self.power = flash, data, work, disk, power
        self.volume = volume
        self.kept = False  # The question of settle() was just answered with yes.
        self.cmdline, self.writable, self.console = cmdline, writable, console or Console()
        self.running, = [w.split("=", 1)[1] for w in cmdline.read_text().split() if w.startswith("bird_release=")]
        self.incoming = data/"Bird/incoming/update"

    def trust(self, release=None):
        return self.flash/"bird-releases"/u.release_id(release or self.running)/TRUST

    def both_keys(self, other):
        """Deleting or returning to another build must read its description,
        which a key being replaced may have signed."""
        blocks = []
        for path in (self.trust(), self.trust(other)):
            if path.is_file():
                blocks += [b for b in re.findall(r"-----BEGIN[^-]+-----[^-]+-----END[^-]+-----\n?",
                                                 path.read_text()) if b not in blocks]
        self.work.mkdir(parents=True, exist_ok=True)
        (self.work/"both.pubs").write_text("".join(blocks))
        return self.work/"both.pubs"

    def number(self, release):
        """For ordering only. Whatever acts on a build verifies it first."""
        return json.loads(u.described(self.data, release)[0].read_bytes())["build"]

    def charged(self):
        level = int((self.power/"capacity").read_text())
        status = self.power/"status"
        return level >= 30 or level >= 20 and status.is_file() and status.read_text().strip() == "Charging"

    def change(self, action, *args):
        """One offline.py step with BIRD writable for just that long."""
        with self.writable(self.flash, self.work/"flash") as bird:
            return action(bird, self.data, *args)


def read_update(path, trust):
    """(description, zip) once a trusted key has signed it."""
    try:
        archive = zipfile.ZipFile(path)
        sizes = {i.filename: i.file_size for i in archive.infolist()}
        u.require(0 < sizes.get("build.json", 0) <= 1 << 20 and 0 < sizes.get("build.sig", 0) <= 8192,
                  "not an update file")
        body, signature = archive.read("build.json"), archive.read("build.sig")
    except (OSError, ValueError, zipfile.BadZipFile):
        raise
    except Exception as error:  # each way of packing has errors of its own
        raise ValueError("damaged update file") from error
    u.check_signature(body, signature, trust)
    desc = json.loads(body)
    u.release_id(desc["release"])
    return desc, archive


def extract(archive, member, target, size, sha):
    """Only a path inside boot/ or runtime/, and only the signed bytes."""
    parts = member.split("/")
    u.require(parts[0] in ("boot", "runtime") and len(parts) > 1 and "\\" not in member
              and not {"", ".", ".."} & set(parts), "unsafe name in update")
    target.parent.mkdir(parents=True, exist_ok=True)
    seen, done = hashlib.sha256(), 0
    with archive.open(member) as source, target.open("wb") as out:
        # Its blocks are marked used on the card before anything fills them.
        out.truncate(size)
        u.sync_volume(target.parent)
        while chunk := source.read(1 << 20):
            done += len(chunk)
            if done > size:
                raise Damaged("damaged update file")
            seen.update(chunk)
            out.write(chunk)
            if u.READ:
                u.READ(len(chunk))
    if done != size or seen.hexdigest() != sha:
        raise Damaged("damaged update file")


def plain(error):
    """What a person can do about a file on the card that is no update."""
    if isinstance(error, zipfile.BadZipFile):  # Half copied, or something else renamed.
        return "it is incomplete or no update. copy it again"
    if "verification failed" in str(error):
        return "it is not an official birdos update"
    return str(error)


def free_up(volume, need):
    """Refuse before anything is written, and say how much is missing."""
    missing = need - shutil.disk_usage(volume).free
    u.require(missing <= 0, f"free up {-(-missing >> 20)} mb more on the card")


def newest(card):
    """(build, path, description) of the newest signed update file, and why the
    others were passed over."""
    found, refused = [], None
    folder = card.data/wireless.FOLDER
    for path in sorted([*card.data.iterdir(), *(folder.iterdir() if folder.is_dir() else ())]):
        if path.name.lower().endswith(SUFFIX) and not path.name.startswith("."):
            try:
                desc, _ = read_update(path, card.trust())
                found.append((desc["build"], path, desc))
            except (OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile) as error:
                refused = plain(error)
    return max(found, default=None, key=lambda x: x[0]), refused


def settle(card):
    """While two builds are on the card: keep the new one or go back.
    None to go on, or the exit status."""
    console = card.console
    others = [n for n in u.stored_builds(card.data) if n != card.running]
    if not others:
        return None
    check_loader(card.disk)
    u.require(len(others) == 1, "more than one other version is on the card")
    other = others[0]
    if not u.described(card.data, other)[0].is_file():
        card.change(u.accept_build, card.both_keys(other))  # A cut left only its signature.
        return None
    try:
        newer = card.number(other) > card.number(card.running)
    except ValueError:
        return None  # A cut left the new description empty: install again.
    if newer:
        return None  # Already gone back. The next install removes the other.
    keys = card.both_keys(other)
    if console.ask("KEEP THIS NEW VERSION?", "", "A  KEEP IT", "B  NOT YET"):
        u.require(card.charged(), "charge the battery first")
        console.show("FINISHING THE UPDATE", "DO NOT TURN OFF")
        card.change(u.accept_build, keys)
        card.kept = True
        return None
    if console.ask("GO BACK TO THE OLD VERSION?", *label(other), "", "A  GO BACK", "B  CANCEL"):
        u.require(card.charged(), "charge the battery first")
        console.show("GOING BACK", "DO NOT TURN OFF")
        card.change(u.revert_build, keys)
        return RESTART
    return 0


def to_copy(card, desc):
    """The runtime files this card takes: everything, less the packs it did
    not choose (docs/CHOICES.md)."""
    if "packs" not in desc:
        return desc["runtime"]
    u.check_needs(desc["packs"])
    return u.with_packs(desc, u.wanted_packs(card.data, desc, card.data/"Bird/runtime"/card.running))


def missing_parts(card, desc):
    """Packs chosen since the running build was installed."""
    runtime = card.data/"Bird/runtime"/card.running
    return desc["release"] == card.running and any(not (runtime/name).is_file() for name in to_copy(card, desc))


def offer(card):
    """The installed half: signature, then the update's own installer. Which
    loaders are supported is the installer's to say: build 15 asked here, and
    could take no update after its card got a newer loader."""
    u.require(u.selected(card.flash/u.SELECTOR) == card.running, "restart first")
    u.clear(card.incoming)  # Left by a power cut.
    status = settle(card)
    if status is not None:
        return status
    found, refused = newest(card)
    number = card.number(card.running)
    if found is None or found[0] <= number and not missing_parts(card, found[2]):
        if found:
            why = ["THIS CARD IS UP TO DATE", *label(card.running)]
        elif card.kept and not refused:
            # Not "no update file found": the update that was kept took its file away.
            why = ["THE NEW VERSION IS KEPT", *label(card.running)]
        else:
            why = ["THIS UPDATE CAN NOT BE USED", refused] if refused else \
                ["NO UPDATE FILE FOUND", "IT GOES AT THE TOP OF BIRD-DATA"]
        url = wireless.place(card)
        if url is None:
            card.console.tell(*why)
            return 0
        wireless.tidy(card, number)
        if not card.console.ask(*why, "", "LOOK FOR A NEW VERSION?", "", "A  LOOK OVER WI-FI", "B  BACK"):
            return 0
        path = wireless.get(card, url)
        if path is None:
            return 0
        desc = read_update(path, card.trust())[0]
    else:
        _, path, desc = found
    into = card.work/"installer"
    u.clear(into)
    archive = zipfile.ZipFile(path)
    for name, (size, sha) in desc["boot"].items():
        if name.startswith(INSTALLER):
            extract(archive, "boot/"+name, into/name[len(INSTALLER):], size, sha)
    u.require((into/"handheld.py").is_file() and (into/"trust.pubs").is_file(),
              "this update could not be updated again")
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, "-B", str(into/"handheld.py"), "apply", str(path),
                              str(card.trust())])


def clear_strays(flash, data, keep):
    """Half of a build that a power cut left undescribed: nothing can start or
    return to it, and on BIRD it could leave no room for the next one."""
    keep = {n.lower() for n in (*keep, *u.stored_builds(data))}
    keep |= {f".{n}.installing" for n in keep}  # offline.py resumes these.
    for root in (flash/"bird-releases", data/"Bird/runtime"):
        for tree in root.iterdir():
            if tree.is_dir() and tree.name.lower() not in keep:
                u.clear(tree)


def half_gone(card, desc):
    """This very build is on the card and the power went while it was being
    deleted. An install takes a whole folder as it is, and refuses any other."""
    if desc["release"] == card.running or desc["release"] not in u.stored_builds(card.data):
        return False
    boot = u.paths(card.flash, card.data, desc["release"])[0]
    return boot.is_dir() and {p.relative_to(boot).as_posix(): p.stat().st_size for p in boot.rglob("*") if p.is_file()} \
        != {name: size for name, (size, _) in desc["boot"].items()}


def apply(card, path, trust):
    """The new build's half. Its offline.py checks and installs everything."""
    console = card.console
    loader = check_loader(card.disk)
    desc, archive = read_update(path, trust)
    u.admit(desc, loader)
    adding = missing_parts(card, desc)
    u.require(adding or desc["build"] > card.number(card.running), "not a newer version")
    # Before anything is asked, unpacked or cleared away.
    if card.number(card.running) < desc["follows"]:
        console.tell("THIS UPDATE IS TOO NEW", "INSTALL AN EARLIER ONE FIRST")
        return 0
    if u.start_file(card.flash) not in desc["boot"]:
        console.tell("THIS UPDATE DOES NOT", "SUPPORT THIS SCREEN")
        return 0
    question = "ADD THE CHOSEN PARTS?" if adding else "INSTALL THIS UPDATE?"
    # Whoever had it downloaded over Wi-Fi said yes to both, and may have walked away.
    agreed = os.environ.get("BIRD_UPDATE_AGREED") == desc["release"]
    if not agreed and not console.ask(question, *label(desc["release"]), "", "SAVES AND GAMES ARE KEPT", "",
                                      "A  INSTALL", "B  CANCEL"):
        return 0
    u.require(card.charged(), "charge the battery first")
    console.show("CHECKING THE UPDATE", "DO NOT TURN OFF")
    files = {f"{tree}/{name}": record
             for tree, listed in (("boot", desc["boot"]), ("runtime", to_copy(card, desc)))
             for name, record in listed.items()}
    total = sum(size for size, _ in files.values())
    u.clear(card.incoming)
    # One copy unpacked and one installed, beside the file itself.
    need = 2*total + SPARE
    free_up(card.data, need)
    others = [n for n in u.stored_builds(card.data) if n not in (card.running, desc["release"])]
    if not others and half_gone(card, desc):
        others = [desc["release"]]
    if others:  # A version the user went back from.
        card.change(u.accept_build, card.both_keys(others[0]))
    card.change(clear_strays, {card.running, desc["release"]})
    for member, (size, sha) in files.items():
        extract(archive, member, card.incoming/member, size, sha)
    for name in u.BUILD_MEMBERS:
        (card.incoming/name).write_bytes(archive.read(name))
    console.show("INSTALLING", *label(desc["release"]), "DO NOT TURN OFF")
    theme = themes.chosen(card.flash)
    done = card.change(lambda *a: u.install_build(*a, loader=loader), card.incoming, trust)
    # The loader reads a kernel in one piece fastest.
    print(f"bird update: kernel pieces: {done.get('kernel_pieces')}", flush=True)
    if theme:  # Installed for the new build too, or its own menu starts.
        try:
            why = card.change(themes.renew, desc["release"], card.work, theme[0])
        except (OSError, ValueError) as error:  # The update itself is done.
            why = str(error)
        print(f"bird update: theme {theme[0]}: {why or 'kept'}", flush=True)
        if why:
            what = "THE START PICTURE" if theme[0] == themes.PICTURE else "THE THEME"
            console.tell(what+" IS OFF FOR NOW", why)
    u.clear(card.incoming)
    u.erase([path])
    os.sync()
    if adding:
        console.tell("THE PARTS ARE ADDED")
        return 0
    console.show("RESTARTING")
    return RESTART


def pack(bundle, out):
    """Stored, not compressed: SYSTEM and packs already are."""
    u.require(out.name.endswith(SUFFIX), "name the file "+SUFFIX)
    # A release without these would be the last one its testers could install.
    missing = [n for n in (*parts(), "trust.pubs") if not (bundle/"boot"/INSTALLER/n).is_file()]
    u.require(not missing and all((bundle/n).is_file() for n in u.BUILD_MEMBERS),
              "sign the bundle and include update/: " + " ".join(missing))
    with zipfile.ZipFile(out, "x", zipfile.ZIP_STORED) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                info = zipfile.ZipInfo(path.relative_to(bundle).as_posix())  # no local time
                with path.open("rb") as source, archive.open(info, "w", force_zip64=True) as target:
                    shutil.copyfileobj(source, target)


def run(card, argv):
    checked = False
    try:
        check_files(card.volume, card.data)
        checked = True
        u.READ = card.console.working
        if not argv:
            return offer(card)
        return apply(card, Path(argv[1]), Path(argv[2]))
    except (OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile) as error:
        print(f"bird update: {error}", flush=True)
        if checked:  # Otherwise a save may have its blocks by now.
            with contextlib.suppress(OSError):
                u.clear(card.incoming)
                if argv and isinstance(error, (Damaged, zipfile.BadZipFile)):
                    # What we fetched ourselves is fetched again next time.
                    u.erase([p for p in [Path(argv[1])] if p.parent == card.data/wireless.FOLDER])
        card.console.tell("THE UPDATE DID NOT HAPPEN", str(error))
        return 1


def main(argv):
    if argv[:1] == ["pack"] and len(argv) == 3:
        return pack(Path(argv[1]), Path(argv[2]))
    if argv[:1] == ["announce"] and len(argv) == 4:
        return wireless.announce(Path(argv[1]), argv[2], Path(argv[3]))
    if argv and not (argv[0] == "apply" and len(argv) == 3):
        sys.exit(__doc__)
    return run(Card(), argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
