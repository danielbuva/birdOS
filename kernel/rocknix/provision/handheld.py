#!/usr/bin/env python3
"""Install a signed update file on the handheld (docs/ONE_BUILD_UPDATE.md).

handheld.py                    Tools > Update: keep, go back or look for a file
handheld.py apply FILE TRUST   the new build's own copy installs FILE
handheld.py part delete NAME   delete an emulator or another part, and what can't run without it
handheld.py part add NAME      put it back from an update file on the card
handheld.py part forget        delete the version this card went back from
handheld.py pack BUNDLE FILE [ALONG]   make the update file from a signed bundle, and
                               the folder of looks and languages it lists (host)
handheld.py announce FILE URL OUT   what a console finds when it looks for FILE over Wi-Fi (host)

A release carries this and offline.py in update/ with the public keys it
trusts. The running build does only what cannot change after it ships: check
the signature with its own keys, then run the installer that the signed update
itself holds. Everything else can be fixed by the next update.

It never writes saves, settings or STORAGE. Exit 10 asks for a restart.
"part" draws nothing. Its last line says what happened, for the screen that ran
it: 0 done, 1 refused, 3 an update waits for Keep, 4 "forget" has to come first,
5 there is no update file with this part on the card.
"""
import contextlib
import errno
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile
import zlib

import card_map
import offline as u
import themes
import wireless

SUFFIX = ".birdupdate"
TRUST = "update/trust.pubs"
INSTALLER = "update/"
TITLES = "update/parts.tsv"  # id, then what a person reads
# What a card that has an older one gets with the build: looks, which are made for
# one build's menu, and languages. The signed list names them all. The languages are
# in the update file. The looks lie beside it, because nobody downloads a look they
# did not add (dani, 2026-12-25): see at_hand().
ALONG, ALONG_LIST = "along/", "update/along.tsv"  # name under Bird/, size, sha256
PACKAGE = re.compile(r"apps/([a-z0-9]+(?:-[a-z0-9]+)*)-([1-9][0-9]{0,8})\.birdapp")
LANGUAGE = re.compile(r"languages/[a-z]{2,8}\.birdlang")
NOT_ALL = ("SOME LOOKS OR LANGUAGES", "DID NOT COME ALONG")
DAMAGED = "THE UPDATE FILE IS DAMAGED"
RESTART, WAITING, RETURNED, NO_FILE = 10, 3, 4, 5
PARTS = Path("/run/bird/packs")  # bird-part.h mounts them here.
SCOPE = "/usr/bin/bird-scope"
STORE = "/usr/bin/bird-store"
WRITERS = {"retroarch", "ppsspp"}  # The parts whose programs write a waiting save.
SPARE = 64 << 20


def parts():
    """What a release carries in update/, beside its trusted keys (host)."""
    here = Path(__file__).resolve().parent
    names = ("handheld.py", "offline.py", "board_tree.py", "components.py", "layout.py", "pack-mount.sh", "card_map.py",
             "themes.py", "wireless.py", "unlock.py")
    return {**{n: here/n for n in names}, "catalog.json": here.parents[2]/"site/catalog.json",
            "parts.tsv": here.parents[2]/"tools/system/parts.tsv",
            # That it is there says the 32-bit libraries are in compat32 (offline.MOVED).
            "lib32-in-part": here/"lib32-in-part"}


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
BTN_B, BTN_A, BTN_X = 304, 305, 308  # by the printed legends on this handheld
PAIR = {314, 315}  # Select and Start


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
    limit = HEIGHT//44
    # Leave out blank separators before letting a wrapped name hide a button.
    while len(out) > limit and "" in out:
        out.remove("")
    return out[:limit]


def frame(lines):
    """One XRGB frame with the lines centred."""
    lines = wrapped(line.upper() for line in lines)
    out = bytearray(BACKGROUND * (WIDTH*HEIGHT))
    ink, paper = TEXT*SCALE, BACKGROUND*SCALE
    top = (HEIGHT - 44*len(lines))//2
    for n, line in enumerate(lines):
        left = (WIDTH - len(line)*6*SCALE)//2
        at = ((top + 44*n)*WIDTH + left)*4
        # Expand each column once, then repeat each finished scanline.
        columns = bytearray()
        for c in line:
            offset = (ord(c)-32)*5
            columns += FONT[offset:offset+5] if 0 <= offset < len(FONT) else bytes(5)
            columns.append(0)
        for row in range(7):
            bit = 1 << row
            pixels = b"".join(ink if column & bit else paper for column in columns)
            for _ in range(SCALE):
                out[at:at+len(pixels)] = pixels
                at += WIDTH*4
    return bytes(out)


class Console:
    def __init__(self, fb="/dev/fb0", inputs=Path("/sys/class/input")):
        self.fb = fb
        self.pad = None
        self.down, self.left = set(), False     # Select + Start leaves every question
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
            while self.presses():
                pass
        except BlockingIOError:
            pass

    def presses(self):
        """The buttons that went down since the last look. Select and Start together,
        which leave a game, are B here as well."""
        data = os.read(self.pad, 24*64)
        if not data:
            return []
        found = []
        for at in range(0, len(data) - 23, 24):
            _, _, kind, code, value = struct.unpack_from("<qqHHi", data, at)
            if kind == 1 and value == 1:
                self.down.add(code)
                found.append(BTN_B if code in PAIR and self.down >= PAIR else code)
            elif kind == 1 and value == 0:
                self.down.discard(code)
        return found or [None]

    def back(self):
        return BTN_B in self.presses()

    def choose(self, *lines, seconds=120, buttons=(BTN_A, BTN_B)):
        """The first of these buttons that goes down, or None. A button already
        held or pressed before the question never answers it."""
        import select
        if self.left:
            return None
        self.show(*lines)
        if self.pad is None:
            return None
        self.drain()
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.pad], [], [], left)[0]:
                break
            for code in self.presses():
                if code == BTN_B and self.down >= PAIR:
                    self.left = True
                    return None
                if code in buttons:
                    return code
        return None

    def ask(self, *lines, seconds=120):
        """True for A, False for B or no answer."""
        return self.choose(*lines, seconds=seconds) == BTN_A

    def tell(self, *lines):
        self.ask(*lines, "", "PRESS A OR B", seconds=60)


def label(release):
    """What a tester reads: the version, then the commit that tells builds apart."""
    named = re.fullmatch(r"v(.+)-i([0-9a-f]+)", release)
    return (f"version {named[1]}", f"build {named[2]}") if named else (release,)


# ---- the loader's one try for a new build (docs/LOADER_SAFETY.md) ----
NOT_STARTED = "Bird/state/update-not-started"
FAILED_TRIES = "Bird/state/update-failed-tries"  # The build whose try failed, and how often.


def failed_tries(card, release):
    try:
        name, count = (card.data/FAILED_TRIES).read_text().split()
        return int(count) if name == release else 0
    except (OSError, ValueError):
        return 0


def arming(card, release):
    """The last step of choosing a build with one try. After a failed one it gets the
    whole kernel, so a fault of the fast one alone doesn't keep the update away."""
    def arm():
        if failed_tries(card, release):
            card.word.try_whole(release)
        card.word.set(u.TRIAL_ARMED)
    return arm


def renew_theme(card, theme):
    """The old selector's choice, for the build that is selected now."""
    if theme:
        try:
            why = card.change(themes.renew, card.running, card.work, theme[0])
        except (OSError, ValueError) as error:
            why = str(error)
        print(f"bird update: theme {theme[0]}: {why or 'kept'}", flush=True)


def settle_trial(card):
    """At the start of a build, and before anything here changes the card. The
    two selectors say the same unless an update is on its way, or the loader
    started its spare build."""
    selector, second = card.flash/u.SELECTOR, card.flash/u.SECOND
    if not os.path.lexists(second):
        return

    def release(path):
        try:
            return u.selected(path)
        except (OSError, ValueError):
            return None

    def newer(name):
        try:
            return card.number(name) > card.number(card.running)
        except (OSError, ValueError, KeyError):
            return False

    def promote():
        theme = themes.to_renew(card.flash, card.data) if first else None
        card.change(lambda flash, data: u.promote(flash, data, card.running))
        card.word.set(0)
        if (tries := card.data/FAILED_TRIES).is_file():
            u.erase([tries])
        renew_theme(card, theme)

    def write_note(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            u.erase([path])  # Not written over: that frees its blocks first.
        path.write_text(text)

    def not_started(name, tries=0):  # For tell_note(), on disk before the card says anything else.
        try:
            if tries:
                write_note(card.data/FAILED_TRIES, f"{name} {tries}\n")
            write_note(card.data/NOT_STARTED, f"{name}\n")
            u.sync_volume(card.data/"Bird/state")
        except OSError as error:  # A full card. The repair goes on without it.
            print(f"bird update: no note: {error}", flush=True)

    first, other = release(selector), release(second)
    # Once a start: after it, the selector is the person's again.
    if card.spared and not card.settled.exists():
        stayed = first != card.running
        if stayed:
            theme = themes.to_renew(card.flash, card.data) if first else None
            if (gave_up := first or other) and gave_up != card.running:
                not_started(gave_up)
            card.change(lambda flash, data: u.stay_on(flash, data, card.running))
            card.word.set(0)
            renew_theme(card, theme)
        card.settled.parent.mkdir(parents=True, exist_ok=True)
        card.settled.touch()
        if stayed:
            return
    # Left by a cut while staying: the spare must not name the chosen build.
    if first == other == card.running and release(card.flash/u.SPARE_SELECTOR) == card.running:
        card.change(lambda flash, data: u.drop_spare(flash))
    word = card.word.get()
    try:
        if other == card.running and first != card.running:
            # This start was the new build's one try. Without that word someone has written
            # the selector since this build started, and nobody has restarted yet.
            if word == u.TRIAL_TRIED or first is None:
                promote()
        elif first == card.running and u.record(selector) != u.record(second):
            if word == u.TRIAL_ARMED and other != first:
                return  # Not restarted yet.
            # Only a newer build that had its try. An older updater leaves the second selector behind.
            if word in (u.TRIAL_TRIED, u.TRIAL_FAILED) and newer(other):
                not_started(other, failed_tries(card, other)+1)
            if word:
                card.word.set(0)
            card.change(lambda flash, data: u.mirror(flash))
    finally:
        # The kernel kept the loader's watchdog running for a try. The menu is up: whatever
        # happened here, it must not restart the handheld in the middle of use.
        if word == u.TRIAL_TRIED:
            card.word.stop_watchdog()


def tell_note(card):
    """Another version did not start, and this one runs (docs/LOADER_SAFETY.md).
    Said once: supervisor.sh asks for it as the menu hands the screen over, and
    Updates does too. No answer changes nothing. None to go on, or RESTART."""
    note = card.data/NOT_STARTED
    if not note.is_file():
        return None
    other = note.read_text().strip()
    if other == card.running:  # A cut came before anything changed, and it did start after all.
        u.erase([note])
        return None
    said = ("THE OTHER VERSION DID NOT START", "THIS ONE RUNS INSTEAD")
    if other not in u.stored_builds(card.data) or u.selected(card.flash/u.SELECTOR) != card.running or \
            failed_tries(card, other) > 1:  # Its whole kernel had a try too. Not offered for ever.
        card.console.tell(*said)
        u.erase([note])
        return None
    again = card.console.ask(*said, "", "A  TRY THE OTHER ONE AGAIN", "B  STAY ON THIS ONE")
    if again:  # Refused for the battery, the note stays and asks again.
        u.require(card.charged(), "charge the battery first")
    u.erase([note])
    if not again:
        return None
    card.console.show("CHECKING THE OTHER VERSION", "DO NOT TURN OFF")
    keys = card.both_keys(other)
    if card.number(other) < card.number(card.running):
        card.change(lambda *a: u.revert_build(*a, running=card.running), keys)
    else:  # As an update chooses it: with one try, where the loader has that.
        arm = check_loader(card.disk) in u.FALLBACK_LOADERS

        def choose(flash, data):
            desc = u.installed_build(flash, data, keys, other)
            if arm:
                u.try_build(flash, data, desc, arming(card, other))
            else:
                u.keep_spare(flash, card.running)
                u.select_build(flash, data, desc, keys)
        card.change(choose)
    card.console.show("RESTARTING")
    return RESTART


def said_note(card):
    """supervisor.sh's way to the note."""
    try:
        settle_trial(card)
        return tell_note(card) or 0
    except (OSError, ValueError, KeyError) as error:
        print(f"bird update: {error}", flush=True)
        card.console.tell("THE VERSION WAS NOT CHANGED", str(error))
        return 1


# ---- the card ----
class Damaged(ValueError):
    """Not the signed bytes: this file can never be installed."""


class Card:
    def __init__(self, flash=Path("/flash"), data=Path("/storage/bird-data"), work=Path("/run/bird-update"),
                 disk="/dev/mmcblk0", volume="/dev/mmcblk0p2", cmdline=Path("/proc/cmdline"),
                 power=Path("/sys/class/power_supply/battery"), writable=Writable, console=None, word=None):
        self.flash, self.data, self.work, self.disk, self.power = flash, data, work, disk, power
        self.volume = volume
        self.kept = False  # The question of settle() was just answered with yes.
        self.word = word or u.Word()
        self.cmdline, self.writable, self.console = cmdline, writable, console or Console()
        words = cmdline.read_text().split()
        self.running, = [w.split("=", 1)[1] for w in words if w.startswith("bird_release=")]
        self.spared = u.SPARE_WORD.decode() in words  # The loader started the spare.
        self.settled = work.with_name("bird-spare-settled")  # In /run: gone at the next start.
        self.incoming = data/"Bird/incoming/update"
        self.parts, self.loops = PARTS, Path("/sys/block")

    def trust(self, release=None):
        return self.flash/"bird-releases"/u.release_id(release or self.running)/TRUST

    def both_keys(self, other):
        """Deleting or returning to another build must read its description,
        which a key being replaced may have signed."""
        blocks = {}  # By key: the same one may be written another way.
        for path in (self.trust(), self.trust(other)):
            if path.is_file():
                blocks.update(zip(u.public_keys(path), re.findall(r"-----BEGIN[^-]+-----[^-]+-----END[^-]+-----",
                                                                  path.read_text())))
        self.work.mkdir(parents=True, exist_ok=True)
        (self.work/"both.pubs").write_text("".join(b+"\n" for b in blocks.values()))
        return self.work/"both.pubs"

    def number(self, release):
        """For ordering only. Whatever acts on a build verifies it first."""
        return json.loads(u.described(self.data, release)[0].read_bytes())["build"]

    def charged(self):
        level = int((self.power/"capacity").read_text())
        status = self.power/"status"
        return level >= 30 or level >= 20 and status.is_file() and status.read_text().strip() == "Charging"

    @contextlib.contextmanager
    def detached(self, names):
        """These parts unmounted, and no one can mount them until this ends.
        A deleted file that is still held would keep BIRD-DATA from going
        read-only at power off, and a cut would then lose its space."""
        locks = []
        try:
            # What a game left in memory is written by one of these two programs,
            # so they stay until it is on the card. A core may go: with a full
            # card its room is what the save waits for.
            if names:
                self.save("save")
            u.require(not WRITERS & set(names) or not self.unsaved(), "a save is not on the card yet, it may need more room")
            for name in sorted(names):
                self.parts.mkdir(parents=True, exist_ok=True)
                locks.append(os.open(self.parts/f".{name}.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600))
                fcntl.flock(locks[-1], fcntl.LOCK_EX)
                end = time.monotonic() + 2
                while not self.let_go(name):  # Something may just be reading ahead in it.
                    u.require(time.monotonic() < end, f"{name} is in use")
                    time.sleep(.01)
            yield
        finally:
            for lock in locks:
                os.close(lock)

    def let_go(self, name):
        at = self.parts/name
        try:
            if at.is_mount():
                self.unmount(at)
            if at.is_dir() and not at.is_mount():
                # bird-scope parts leaves empty files here that a mount covers
                # (bird-run.h show_parts). Only those and their folders go,
                # and nothing of anything else mounted deeper in here.
                device = os.lstat(self.parts).st_dev
                for folder, folders, files in os.walk(at, topdown=False):
                    for item in (*files, *folders):
                        leaf = os.path.join(folder, item)
                        info = os.lstat(leaf)
                        if info.st_dev != device:
                            return False
                        if item in folders:
                            os.rmdir(leaf)
                        elif not info.st_size:
                            os.unlink(leaf)
            if at.is_dir():
                at.rmdir()  # Also ends the copies that services with mounts of their own hold.
        except OSError:
            return False
        return not self.attached(name)

    def unsaved(self):
        return any(self.parts.parent.glob("unsaved-*"))

    def save(self, how):
        """Write what games left in memory, "save-again" also what the card refused."""
        if self.unsaved() and os.access(SCOPE, os.X_OK):
            with contextlib.suppress(subprocess.TimeoutExpired):  # What counts is whether one still waits.
                subprocess.run([SCOPE, how], stdout=subprocess.DEVNULL, timeout=100)

    def unmount(self, at):
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.umount2(os.fsencode(at), 0):
            raise OSError(ctypes.get_errno(), "umount")

    def attached(self, name):
        """A loop device still holds the file."""
        tail = f"/{self.running}/{u.pack_file(name)}"
        for path in self.loops.glob("loop*/loop/backing_file"):
            with contextlib.suppress(OSError):  # It just went.
                if path.read_text().strip().endswith(tail):
                    return True
        return False

    def described(self):
        """The running build's signed description."""
        return u.read_description(*u.described(self.data, self.running), self.trust())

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
        return "it is not an official update"
    return str(error)


def free_up(volume, need, *, room=False):
    """Refuse before anything is written, and say how much is missing. `room`: what is
    held back for saves may go, because `need` leaves them as much."""
    missing = need - shutil.disk_usage(volume).free
    if room and u.give_room(volume, missing):
        missing = need - shutil.disk_usage(volume).free
    u.require(missing <= 0, f"free up {-(-missing >> 20)} mb more on the card")


def newest(card):
    """(build, path, description) of the newest signed update file, and why the
    others were passed over."""
    found, refused, running = [], None, card.number(card.running)
    folder = card.data/wireless.FOLDER
    for path in sorted([*card.data.iterdir(), *(folder.iterdir() if folder.is_dir() else ())]):
        if path.name.lower().endswith(SUFFIX) and not path.name.startswith("."):
            try:
                desc, _ = read_update(path, card.trust())
                # One that asks for a build in between does not hide that build.
                found.append((desc["follows"] <= running, desc["build"], path, desc))
            except (OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile) as error:
                refused = plain(error)
    best = max(found, default=None, key=lambda x: x[:2])
    return best and best[1:], refused


def settle(card):
    """While two builds are on the card: keep the new one or go back.
    None to go on, or the exit status."""
    console = card.console
    others = [n for n in u.stored_builds(card.data) if n != card.running]
    if not others:
        return None
    u.require(len(others) == 1, "more than one other version is on the card")
    other = others[0]
    # Keep deletes all but what the selector names, which must be this one.
    u.require(u.selected(card.flash/u.SELECTOR) == card.running, "restart first")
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
    stays = os.path.lexists(card.flash/u.SECOND) and u.spare_text(card.flash, card.running)
    if console.ask("GO BACK TO THE OLD VERSION?", *label(other), "",
                   *(("THIS ONE STARTS ONLY IF", "THE OLD ONE CAN'T", "") if stays else ()), "A  GO BACK", "B  CANCEL"):
        u.require(card.charged(), "charge the battery first")
        console.show("GOING BACK", "DO NOT TURN OFF")
        card.change(lambda *a: u.revert_build(*a, running=card.running), keys)
        return RESTART
    return 0


def running_build(card):
    return json.loads(u.described(card.data, card.running)[0].read_bytes())


def to_copy(card, desc, add=()):
    """The runtime files this card takes: everything, less the packs it did
    not choose (docs/CHOICES.md), and the new ones a person just said yes to."""
    if "packs" not in desc:
        return desc["runtime"]
    u.check_needs(desc["packs"])
    return u.with_packs(desc, u.wanted_packs(card.data, desc, card.data/"Bird/runtime"/card.running,
                                             running_build(card), add))


def signed_text(archive, desc, name):
    """A small text file of the signed build, or nothing where it has none."""
    if name not in desc["boot"]:
        return ""
    size, sha = desc["boot"][name]
    info = archive.getinfo("boot/"+name)
    u.require(info.file_size == size <= 64 << 10, "damaged update file")
    body = archive.read(info)
    u.require(hashlib.sha256(body).hexdigest() == sha, "damaged update file")
    return body.decode()


def to_bring(card, listed):
    """{name under Bird/: [size, sha256]} of what comes along: a newer number of a
    look on the card, and another file for a language on the card. A look whose
    file came just before a power cut is still missing in the list of apps. The
    running build asks this too, before a download: a kind of file that only the
    new one knows is not its business."""
    held, folder = {}, card.data/"Bird/apps"
    for path in folder.iterdir() if folder.is_dir() else ():
        if found := PACKAGE.fullmatch("apps/"+path.name):
            held[found[1]] = max(held.get(found[1], 0), int(found[2]))
    with contextlib.suppress(OSError):
        for name, number in re.findall(rb"(?m)^app\t([a-z0-9-]+)\t([0-9]+)\t", (folder/"installed.tsv").read_bytes()):
            name = name.decode()
            held[name] = min(held.get(name, 0), int(number))
    out = {}
    for line in listed.splitlines():
        name, size, sha, *_ = line.split("\t")
        look, record = PACKAGE.fullmatch(name), [int(size), sha]
        if not look and not LANGUAGE.fullmatch(name):
            continue
        path = card.data/"Bird"/name
        if look:
            if 0 < held.get(look[1], 0) < int(look[2]):
                out[name] = record
        elif path.is_file() and not path.is_symlink() and u.record(path) != record:
            out[name] = record
    return out


def copies(card, name, record):
    """Where this very file is on the card: in its place, where the list of apps may
    not name it yet, fetched over Wi-Fi, or copied to the top of the drive."""
    found = []
    for path in (card.data/"Bird"/name, card.data/wireless.FOLDER/Path(name).name, card.data/Path(name).name):
        with contextlib.suppress(OSError, ValueError):
            if path.lstat().st_size == record[0] and u.record(path) == record:
                found.append(path)
    return found


def at_hand(card, archive, files):
    """Those of to_bring()'s files that can come now. A look that isn't here holds
    nothing up: the old one goes on if it fits the build, or our menu starts."""
    inside = set(archive.namelist()) if archive else set()
    return {name: record for name, record in files.items()
            if ALONG+name in inside or copies(card, name, record)}


def running_list(card):
    """What the running build signed as made for it, or "" without such a list.
    It never keeps Updates from opening."""
    with contextlib.suppress(OSError, ValueError, KeyError):
        path = card.flash/"bird-releases"/card.running/ALONG_LIST
        if path.is_file() and u.record(path) == running_build(card)["boot"][ALONG_LIST]:
            return path.read_text()
    return ""


NOT_LISTED = "THE LIST OF APPS DID NOT TAKE THEM"
NOT_ALL_FIT = "NOT ALL FIT: REMOVE SOME THEMES"


def drop(paths):
    """Delete what is in its place by now. An installed update doesn't fail over it."""
    try:
        u.erase(paths)
    except (OSError, ValueError) as error:
        print(f"bird update: not deleted: {error}", flush=True)


def listed_look(card, name):
    """The list of apps names this look with this number."""
    look = PACKAGE.fullmatch(name)
    with contextlib.suppress(OSError):
        return f"\napp\t{look[1]}\t{look[2]}\t".encode() in (card.data/"Bird/apps/installed.tsv").read_bytes()
    return False


def list_is_full(card):
    """The list of apps counts packages that it has no room for."""
    with contextlib.suppress(OSError):
        return b"\nleft\t" in (card.data/"Bird/apps/installed.tsv").read_bytes()
    return False


def bring(card, archive, files):
    """Why not everything came along, or "". Never a reason to fail an update
    that is installed: a look that did not come gives our own menu, a language
    some English. Opening Updates again goes on."""
    missing, used = [], {}
    for name, record in sorted(files.items()):
        try:
            target, found = card.data/"Bird"/name, copies(card, name, record)
            if target not in found:
                if found:
                    source = found[0]
                else:
                    info = archive.getinfo(ALONG+name)
                    u.require(info.file_size == record[0], "damaged update file")
                    source = functools.partial(archive.open, info)
                u.publish(source, target, record, target.parent/u.SCRATCH)
            used[name] = [path for path in found if path != target]
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error) as error:
            missing.append(error)
    if any(map(PACKAGE.fullmatch, files)):
        try:
            # It names the new ones in the list of apps, then deletes the old.
            subprocess.run([STORE, "index"], check=True, timeout=100)
        except (OSError, subprocess.SubprocessError) as error:
            # It ends with 1 too when not all fit. That is no failed write.
            if not (isinstance(error, subprocess.CalledProcessError) and list_is_full(card)):
                missing.append(error)
    # It passes over a look that it can't use, without a word. During an update it is
    # the old build's, which may not know the key of the new looks. Then the new build
    # lists it later, and the person's copy stays until it has.
    refused = [name for name in used if PACKAGE.fullmatch(name) and not listed_look(card, name)]
    drop([path for name, paths in used.items() if name not in refused for path in paths])
    if not missing and not refused:
        return ""
    print(f"bird update: not all came along: {missing} {refused}", flush=True)
    if any(isinstance(e, OSError) and e.errno == errno.ENOSPC for e in missing):
        return "THE CARD IS FULL"
    if not missing:
        return NOT_ALL_FIT if list_is_full(card) else NOT_LISTED
    whole = all(isinstance(e, (OSError, subprocess.SubprocessError)) for e in missing)
    return "THEY COULD NOT BE WRITTEN" if whole else DAMAGED


def used_up(card, archive, listed):
    """Nothing that is still to come along is inside this update file."""
    inside = set(archive.namelist())
    with contextlib.suppress(OSError):
        return not any(ALONG+name in inside for name in to_bring(card, listed))
    return False


def not_all(card, path, why, *first):
    """Say it. A damaged file that we fetched ourselves is fetched again."""
    last = "OPEN UPDATES TO TRY AGAIN"
    if why == DAMAGED and path.parent == card.data/wireless.FOLDER:
        u.erase([path])
        last = "OPEN UPDATES TO GET IT AGAIN"
    elif why == DAMAGED:
        last = "COPY THE FILE TO THE CARD AGAIN"
    card.console.tell(*NOT_ALL, why, "", *first, last)


def titles(archive, desc):
    """What the signed build calls its parts."""
    try:
        return dict(line.split("\t") for line in signed_text(archive, desc, TITLES).splitlines())
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return {}


# Parts that there was no room to add. The install writes them down as left out,
# so that the menu has no row for them; this says that nobody was asked.
UNASKED = "Bird/state/parts-not-asked"


def unasked(card, desc):
    """Those of this build that the card still lacks."""
    try:
        names = (card.data/UNASKED).read_text().split()
    except (OSError, ValueError):
        return []
    runtime = card.data/"Bird/runtime"/card.running
    return [n for n in names if n in desc.get("packs", {}) and not (runtime/u.pack_file(n)).is_file()]


def note_unasked(card, names):
    path = card.data/UNASKED
    if not names:
        if path.is_file():
            u.erase([path])
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(u.SCRATCH)  # A half-written one is known as ours (card_map.py).
    with temp.open("w") as out:
        out.write("".join(name+"\n" for name in names))
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def ask_install(card, desc, archive, question, fits):
    """One screen: install or not, and with what is new or without it. Nothing
    waits for an answer later. Returns (parts to add, parts nobody was asked
    about, all that is new), or None for B or no answer, which installs and remembers nothing."""
    running = running_build(card)
    new = sorted({*u.new_packs(card.data, desc, running), *unasked(card, desc)})
    lost = "packs" in running and u.chosen_packs(card.data) is None
    head = "NOT ON THIS CARD" if lost else "NEW IN THIS VERSION"
    title = [question, *label(desc["release"]), ""]
    plain = [*title, "SAVES AND GAMES ARE KEPT", "", "A  INSTALL", "B  CANCEL"]
    room = bool(new) and fits(new)
    if not new:
        return ([], new, new) if card.console.ask(*plain) else None
    names = titles(archive, desc)
    said = [names.get(n, n.removeprefix("core-").replace("-", " ")) for n in new]

    def listed(count):
        return " - ".join(said[:count]) + (f" AND {len(said) - count} MORE" if len(said) > count else "")

    count = len(said)  # As many names as fit in two lines.
    while count > 1 and len(wrapped([listed(count)])) > 2:
        count -= 1
    if not room:
        lines = [*title, head, listed(count), "NO ROOM TO ADD " + ("IT" if len(new) == 1 else "THEM"),
                 "", "A  INSTALL", "B  CANCEL"]
        return ([], new, new) if card.console.ask(*lines) else None
    size = sum(n for n, _ in to_copy(card, desc, new).values()) - sum(n for n, _ in to_copy(card, desc).values())
    them = "IT" if len(new) == 1 else "THEM"
    pressed = card.console.choose(*title, f"{head}, {max(1, size >> 20)} MB", listed(count),
                                  "A  INSTALL WITH " + them, "X  INSTALL WITHOUT " + them, "B  CANCEL",
                                  buttons=(BTN_A, BTN_X, BTN_B))
    return None if pressed not in (BTN_A, BTN_X) else (new if pressed == BTN_A else [], [], new)


# The extra emulators that an install left out, so that adding one later needs
# neither the update file nor Wi-Fi. Small ones: 17 MB for build 23's fifteen.
KEPT = "Bird/parts-kept"


def keep_left_out(card, desc, archive):
    """After the install. Never a reason for it to fail."""
    folder = card.data/KEPT
    held = card.data/"Bird/runtime"/desc["release"]
    try:
        u.clear(folder)
        needs = desc.get("packs", {})
        # With what one of them needs and the card lacks, such as RetroArch.
        for name in u.closure(needs, desc.get("extras", ())):
            file = u.pack_file(name)
            if not (held/file).is_file():
                (folder/file).parent.mkdir(parents=True, exist_ok=True)
                u.publish(functools.partial(archive.open, "runtime/"+file), folder/file, desc["runtime"][file],
                          folder/u.SCRATCH)
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile) as error:
        print(f"bird update: parts not kept: {error}", flush=True)


def part_source(card, desc, names):
    """How add_parts opens what these need: the kept file, else one out of an
    update file of this build. None if a part is in neither."""
    needs, runtime = desc.get("packs", {}), card.data/"Bird/runtime"/desc["release"]
    missing = u.closure(needs, names) - u.present_packs(desc, runtime)
    def whole(file):  # Not only its size: another build's file can have the same.
        try:
            return (card.data/KEPT/file).is_file() and u.record(card.data/KEPT/file) == desc["runtime"][file]
        except (OSError, ValueError):
            return False

    kept = {u.pack_file(n) for n in missing if whole(u.pack_file(n))}
    path = None
    if len(kept) < len(missing) and (path := carrier(card, desc)) is None:
        return None
    return lambda file: (card.data/KEPT/file).open("rb") if file in kept else stored(path, desc)(file)


def missing_parts(card, desc):
    """Names of packs chosen since the running build was installed."""
    if desc["release"] != card.running:
        return []
    files, runtime = to_copy(card, desc), card.data/"Bird/runtime"/card.running
    return [n for n in desc.get("packs", {}) if u.pack_file(n) in files and not (runtime/u.pack_file(n)).is_file()]


def unfinished(card, desc, archive):
    """The running build lacks something that this file of it has."""
    return desc["release"] == card.running and (
        missing_parts(card, desc) or at_hand(card, archive, to_bring(card, signed_text(archive, desc, ALONG_LIST))))


def counted(names):
    """What to_bring() names, as a person calls it."""
    looks, count = sum(map(bool, map(PACKAGE.fullmatch, names))), len(names)
    what = "THEME" if looks == count else "THEMES AND LANGUAGE" if looks else "LANGUAGE"
    return f"{count} {what}{'S' * (count > 1)}"


def renew_looks(card, files):
    """New versions of what the card has, for the build that is running."""
    card.console.show("ADDING THE NEW VERSIONS", "DO NOT TURN OFF")
    if why := bring(card, None, files):
        card.console.tell(*NOT_ALL, why, "", "OPEN UPDATES TO TRY AGAIN")
        return
    os.sync()
    card.console.tell("THE NEW VERSIONS ARE ADDED", "", "CHOOSE A THEME UNDER", "SETTINGS > APPEARANCE > THEMES")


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
    if found is None or found[0] <= number and not unfinished(card, found[2], zipfile.ZipFile(found[1])):
        wanted = to_bring(card, running_list(card))
        if here := at_hand(card, None, wanted):
            if card.console.ask(f"NEW VERSION OF {counted(here)}", "", "A  ADD IT" if len(here) == 1 else "A  ADD THEM",
                                "B  NOT NOW"):
                u.require(card.charged(), "charge the battery first")
                free_up(card.data, sum(size for size, _ in here.values()) + (1 << 20))
                renew_looks(card, here)
                return 0
        looks = [name for name in wanted if PACKAGE.fullmatch(name) and name not in here]
        if looks:
            why = [f"{counted(looks)} NEED{'S' * (len(looks) == 1)} A NEW VERSION"]
            if not wireless.place(card):  # The screen holds ten lines.
                why += ["", *(Path(name).name for name in looks[:3]), *([f"AND {len(looks) - 3} MORE"] if len(looks) > 3 else []), "",
                        "COPY TO THE TOP OF BIRD-DATA"]
        elif found:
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
        if not wireless.pending(card):
            return 0
        question = (*why, "", "LOOK FOR A NEW VERSION?", "", "A  LOOK OVER WI-FI", "B  BACK")
        if wireless.channel(card):  # Only a tester's card has the way out.
            button = card.console.choose(*question, "X  LEAVE TESTERS' UPDATES", buttons=(BTN_A, BTN_X, BTN_B))
            if button == BTN_X and card.console.ask("LEAVE TESTERS' UPDATES?", "", "NEW TEST VERSIONS WILL NOT COME",
                                                    "", "A  LEAVE", "B  BACK"):
                wireless.leave(card)
                card.console.tell("YOU LEFT TESTERS' UPDATES")
            if button != BTN_A:
                return 0
        elif not card.console.ask(*question):
            return 0
        wireless.get(card, url)
        return 0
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
    may_come = signed_text(archive, desc, ALONG_LIST)
    wanted = to_bring(card, may_come)
    along = at_hand(card, archive, wanted)
    adding = missing_parts(card, desc)
    more = adding or along and desc["release"] == card.running
    u.require(more or desc["build"] > card.number(card.running), "not a newer version")
    # Before anything is asked, unpacked or cleared away.
    if card.number(card.running) < desc["follows"]:
        console.tell("THIS UPDATE IS TOO NEW", "INSTALL AN EARLIER ONE FIRST")
        return 0
    if not u.start_in(card.flash, desc):
        console.tell("THIS UPDATE DOES NOT", "SUPPORT THIS SCREEN")
        return 0
    question = "ADD THE CHOSEN PARTS?" if adding else "FINISH THIS UPDATE?" if more else "INSTALL THIS UPDATE?"
    others = [n for n in u.stored_builds(card.data) if n not in (card.running, desc["release"])]

    def need(add=()):  # One copy unpacked and one installed, beside the file itself. No update waits for a look's room.
        return 2*sum(size for size, _ in [*desc["boot"].values(), *to_copy(card, desc, add).values()]) + SPARE

    def fits(add=()):
        return shutil.disk_usage(card.data).free >= need(add)

    if more:
        if not console.ask(question, *label(desc["release"]), "", "SAVES AND GAMES ARE KEPT", "",
                                     "A  INSTALL", "B  CANCEL"):
            return 0
        u.require(card.charged(), "charge the battery first")
        console.show("ADDING THE PARTS" if adding else "FINISHING THE UPDATE", "DO NOT TURN OFF")
        if others:  # A version the user went back from.
            card.change(u.accept_build, card.both_keys(others[0]))
        if adding:
            u.add_parts(card.data, desc, adding, stored(path, desc))
        if why := bring(card, archive, along):
            not_all(card, path, why)
            if used_up(card, archive, may_come):
                drop([path])
            return 0
        u.erase([path])
        console.tell("THE PARTS ARE ADDED" if adding else "THE UPDATE IS FINISHED")
        return 0
    if (answer := ask_install(card, desc, archive, question, fits)) is None:
        return 0
    add, not_asked, new = answer
    u.require(card.charged(), "charge the battery first")
    console.show("CHECKING THE UPDATE", "DO NOT TURN OFF")
    files = {f"{tree}/{name}": record
             for tree, listed in (("boot", desc["boot"]), ("runtime", to_copy(card, desc, add)))
             for name, record in listed.items()}
    u.clear(card.incoming)
    free_up(card.data, need(add), room=True)  # SPARE stays free.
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
    theme = themes.to_renew(card.flash, card.data)
    arm = arming(card, desc["release"]) if loader in u.FALLBACK_LOADERS else None
    # The install writes "-name" for all it leaves out. Cut before the answer is
    # in place, these are still asked about again.
    note_unasked(card, sorted({*new, *not_asked}))
    done = card.change(lambda *a: u.install_build(*a, loader=loader, add=add, arm=arm), card.incoming, trust)
    try:
        note_unasked(card, not_asked)
    except OSError as error:  # The new build is chosen: the restart has to follow.
        print(f"bird update: note of parts not written: {error}", flush=True)
    keep_left_out(card, desc, archive)
    # The loader reads a kernel in one piece fastest.
    print(f"bird update: kernel pieces: {done.get('kernel_pieces')}", flush=True)
    print(f"bird update: SYSTEM pieces: {done.get('system_pieces')}", flush=True)
    if (left := bring(card, archive, along)) == NOT_LISTED:  # No fault: the new build's own program takes them.
        console.tell("THE NEW VERSION STARTS NOW", "", f"FOR THE NEW VERSION OF {counted(list(filter(PACKAGE.fullmatch, along)))}",
                     "OPEN UPDATES AFTER THE RESTART")
    elif left:
        not_all(card, path, left, "THE NEW VERSION STARTS NOW")
    if theme and not arm:  # Installed for the new build too, or its own menu starts. A try: settle_trial().
        try:
            why = card.change(themes.renew, desc["release"], card.work, theme[0])
        except (OSError, ValueError) as error:  # The update itself is done.
            why = str(error)
        print(f"bird update: theme {theme[0]}: {why or 'kept'}", flush=True)
        if why and theme[0] != themes.HOME:  # Without its note the menu itself is the same.
            what = "THE START PICTURE" if theme[0] == themes.PICTURE else "THE THEME"
            listed = any((look := PACKAGE.fullmatch(name)) and look[1] == theme[0] for name in wanted)
            console.tell(what+" IS OFF FOR NOW", why, *(
                [] if why != themes.OTHER_VERSION else
                ["AFTER THE RESTART, UPDATES SAYS", "HOW TO GET ITS NEW VERSION"] if listed else
                ["ADD ITS NEW VERSION FROM THE WEB PAGE"]))
    u.clear(card.incoming)
    if not left or used_up(card, archive, may_come):
        drop([path])
    os.sync()
    console.show("RESTARTING")
    return RESTART


def list_along(folder):
    """boot/update/along.tsv for the files of a folder (host): what card-themes.py
    built in apps/ and the released languages in languages/."""
    lines = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        name = path.relative_to(folder).as_posix()
        u.require(PACKAGE.fullmatch(name) or LANGUAGE.fullmatch(name), "odd file to come along: "+name)
        lines.append("\t".join(map(str, (name, *u.record(path))))+"\n")
    return "".join(lines).encode()


def pack(bundle, out, along=None):
    """Stored, not compressed: SYSTEM and packs already are. The looks in ALONG are
    only listed. They are published beside this file, each under its own name."""
    u.require(out.name.endswith(SUFFIX), "name the file "+SUFFIX)
    # A release without these would be the last one its testers could install.
    missing = [n for n in (*parts(), "trust.pubs") if not (bundle/"boot"/INSTALLER/n).is_file()]
    u.require(not missing and all((bundle/n).is_file() for n in u.BUILD_MEMBERS),
              "sign the bundle and include update/: " + " ".join(missing))
    listed = bundle/"boot"/ALONG_LIST
    u.require((listed.read_bytes() if listed.is_file() else b"") == (list_along(along) if along else b""),
              "what comes along is not what was signed")
    with zipfile.ZipFile(out, "x", zipfile.ZIP_STORED) as archive:
        for root, start in ((bundle, ""), *([(along, ALONG)] if along else [])):
            for path in sorted(root.rglob("*")):
                if path.is_file() and not (root == along and PACKAGE.fullmatch(path.relative_to(root).as_posix())):
                    info = zipfile.ZipInfo(start+path.relative_to(root).as_posix())  # no local time
                    with path.open("rb") as source, archive.open(info, "w", force_zip64=True) as target:
                        shutil.copyfileobj(source, target)
    u.require(out.stat().st_size < 1 << 32, "bird-rescue.c reads update files below 4 GiB")


def run(card, argv):
    checked = False
    try:
        check_files(card.volume, card.data)
        checked = True
        u.READ = card.console.working
        settle_trial(card)
        if not argv:
            if (status := tell_note(card)) is not None:
                return status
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


def stored(path, desc):
    """How add_parts opens a part inside an update file."""
    def source(name):
        archive = zipfile.ZipFile(path)
        info = archive.getinfo("runtime/"+name)
        u.require(info.file_size == desc["runtime"][name][0], "damaged update file")
        return archive.open(info)
    return source


def carrier(card, desc):
    """An update file of the running build on the card."""
    folder = card.data/wireless.FOLDER
    for path in sorted([*card.data.iterdir(), *(folder.iterdir() if folder.is_dir() else ())]):
        if path.name.lower().endswith(SUFFIX) and not path.name.startswith("."):
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile):
                if read_update(path, card.trust())[0] == desc:
                    return path
    return None


def part(card, action, name=None):
    """Delete or add one part (docs/CHOICES.md). An exit status."""
    try:
        check_files(card.volume, card.data)
        settle_trial(card)
        u.require(u.selected(card.flash/u.SELECTOR) == card.running, "restart first")
        desc = card.described()
        if action == "forget":
            with contextlib.suppress(u.Returned):
                u.only_build(card.data, desc)
                print("there is no other version")
                return 0
            other = next(n for n in u.stored_builds(card.data) if n != card.running)
            card.change(u.accept_build, card.both_keys(other))
            print("deleted:", other)
        elif action == "delete":
            print("deleted:", *u.delete_part(card.data, desc, name, card.detached))
            card.save("save-again")
        else:
            u.require(name not in u.AUTOMATIC and name in desc.get("packs", {}), "not a part of this build")
            u.may_add(card.data, desc, [name])
            source = part_source(card, desc, [name])
            if source is None:
                print("no update file with this part")
                return NO_FILE
            print("added:", *u.add_parts(card.data, desc, [name], source))
            if os.access(SCOPE, os.X_OK):   # The menu offers it from now on.
                with contextlib.suppress(OSError, subprocess.SubprocessError):
                    subprocess.run([SCOPE, "parts"], stdout=subprocess.DEVNULL, timeout=60)
        return 0
    except (OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        print(error)
        return WAITING if isinstance(error, u.Waiting) else RETURNED if isinstance(error, u.Returned) else 1


def main(argv):
    if argv == ["note"]:  # supervisor.sh, when there is one to say.
        return said_note(Card())
    if argv == ["trial"]:  # supervisor.sh, when the selectors differ or don't name the build that runs.
        settle_trial(Card())
        return 0
    if argv[:1] == ["pack"] and len(argv) in (3, 4):
        return pack(*map(Path, argv[1:]))
    if argv[:1] == ["announce"] and len(argv) == 4:
        return wireless.announce(Path(argv[1]), argv[2], Path(argv[3]))
    if argv[:2] == ["part", "forget"] and len(argv) == 2 or \
            argv[:1] == ["part"] and len(argv) == 3 and argv[1] in ("delete", "add"):
        return part(Card(), *argv[1:])
    if argv[:1] == ["downloads"] and len(argv) == 2:  # The list of jobs; the argument is bird-scope.
        return wireless.downloads(Card(), argv[1], Path(__file__).resolve().parent.parent)
    if argv[:1] == ["fetch"] and len(argv) == 2:  # The job (bird-jobs.h); the argument says for which release.
        return wireless.fetch_update(Card(console=wireless.Quiet()))
    if argv and not (argv[0] == "apply" and len(argv) == 3):
        sys.exit(__doc__)
    wireless.WAITS.unlink(missing_ok=True)  # Keep or restart is this screen's to do.
    return run(Card(), argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
