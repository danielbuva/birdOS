"""Get the newest update over Wi-Fi (docs/ONE_BUILD_UPDATE.md#over-wi-fi).

Only for a person who pressed A in Settings > System > Software update, and only in a
build that names a place to look, update/newest. Nothing here decides what may
be installed: it brings the same signed file that a person could copy to the
card, and handheld.py goes on with that.

The place holds one small file: the signed description of the newest build with
where its update file is and how long. So what the screen says before a
download is already signed, and an unsigned word can only make a download fail.
"""
import contextlib
import fcntl
import hashlib
import io
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import time
import zipfile

import offline as u

NEWEST = "update/newest"  # In a release: the address to look at.
FOLDER = "Bird/update"    # On BIRD-DATA. File sharing empties Bird/incoming.
PHONE, CURL, PROTO = "/usr/bin/bird-phone", "/usr/bin/curl", "=https"
AWAKE = Path("/run/bird/stay-awake")
STEP = 16 << 20           # Bytes on the card before the note says so.
TRIES, WAIT = 6, 3        # In a row without a byte, and seconds between them.
SMALL = 2 << 20
GONE = 404, 410


class Stopped(Exception):
    """The person pressed B."""


class Damaged(ValueError):
    """What came is not what was announced: going on with it is no use."""


def place(card):
    """The address this build looks at, or None: then nothing of this shows."""
    path = card.flash/"bird-releases"/card.running/NEWEST
    return path.read_text().strip() if path.is_file() else None


def stay_awake():
    """A closed lid only darkens the screen, until this process and the
    installer it becomes have ended (docs/APPS.md, "Stay awake")."""
    with contextlib.suppress(OSError):
        fd = os.open(AWAKE, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.set_inheritable(fd, True)


def wait(console, fd, seconds):
    """True once fd has something, False after the time. B leaves."""
    end = time.monotonic() + seconds
    while True:
        left = max(0, end - time.monotonic())
        ready = select.select([x for x in (fd, console.pad) if x is not None], [], [], left)[0]
        if console.pad in ready and console.back():
            raise Stopped
        if fd in ready:
            return True
        if not left:
            return False


@contextlib.contextmanager
def online(console):
    """Wi-Fi for as long as this lasts, through bird-phone as every app does."""
    u.require(os.access(PHONE, os.X_OK) and os.access(CURL, os.X_OK), "this card has no wi-fi")
    phone = subprocess.Popen([PHONE, "online"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        said = b""
        while b"ready " not in said:
            wait(console, phone.stdout.fileno(), 3600)
            part = os.read(phone.stdout.fileno(), 4096)
            if not part:
                raise ValueError({69: "this card has no wi-fi", 78: "join a wi-fi network in manage first"}
                                 .get(phone.wait(), "no wi-fi connection"))
            said += part
        yield
    finally:
        phone.stdin.close()  # Wi-Fi goes off, unless something else holds it.
        phone.stdout.close()
        phone.wait()


def curl(console, url, start, most, take):
    """Hand what comes, from byte start on, to take(). curl's exit status, or
    the server's when that was an error."""
    child = subprocess.Popen(
        [CURL, "-q", "-fsSL", "--proto", PROTO, "--proto-redir", PROTO, "-A", "birdOS", "--connect-timeout", "15",
         "-w", "%{stderr}%{response_code}", "--speed-limit", "1", "--speed-time", "20", "--max-filesize", str(most),
         *(["-C", str(start)] if start else []), "--url", url],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    try:
        with contextlib.suppress(OSError):
            fcntl.fcntl(child.stdout, fcntl.F_SETPIPE_SZ, 1 << 20)
        while True:
            wait(console, child.stdout.fileno(), 3600)
            part = os.read(child.stdout.fileno(), 1 << 20)
            if not part:
                said = child.stderr.read()
                print("bird update: download:", said.decode("ascii", "replace"), flush=True)
                # 22: an error in words of the server, or 000 from something before it.
                return child.wait() == 22 and int(said[-3:]) or child.returncode
            take(part)
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        child.stdout.close()
        child.stderr.close()


def trouble(status):
    return ("it is not there any more" if status in GONE else "the clock may be wrong" if status == 60 else
            "the connection was lost" if status < 100 else "the server has a problem, try later")


def announced(card, url):
    """(description, address, size, archive) of the newest build, or None before there is one."""
    from handheld import ALONG_LIST, read_update, signed_text
    for n in range(TRIES):
        body = bytearray()

        def take(part):
            body.extend(part)
            u.require(len(body) <= SMALL, "damaged answer")
        status = curl(card.console, url, 0, SMALL, take)
        if status in (0, *GONE):
            break
        wait(card.console, None, WAIT)  # Also until the clock is set over Wi-Fi.
    if status in GONE:
        return None
    u.require(status == 0, trouble(status))
    desc, archive = read_update(io.BytesIO(bytes(body)), card.trust())
    lines = archive.read("where").decode("ascii").split("\n") if archive.getinfo("where").file_size < 2048 else []
    u.require(len(lines) >= 3 and re.fullmatch(r"https?://[!-~]+", lines[0]) and re.fullmatch("[1-9][0-9]{0,11}", lines[1]),
              "damaged answer")
    size = int(lines[1])
    listed = [n for n, _ in (*desc["boot"].values(), *desc["runtime"].values())]
    listed += [int(line.split("\t")[1]) for line in signed_text(archive, desc, ALONG_LIST).splitlines()]
    # Not more than the files and their names, so no answer can fill the card. Looks are only listed.
    u.require(size <= sum(listed) + SMALL + 1024*len(listed), "damaged answer")
    return desc, lines[0], size, archive


class Part:
    """The file on its way. All its blocks are marked used before anything
    fills them, and a note beside it says how much is on the card for sure."""
    def __init__(self, folder, build, size):
        self.path, self.note = folder/f"{build}-{size}.part", folder/f"{build}-{size}.note"
        self.size, self.done = size, 0
        if not (self.path.is_file() and self.path.stat().st_size == size and self.read_note()):
            u.clear(folder)  # Another version, or cut before its note.
            folder.mkdir(parents=True)
            with self.path.open("xb") as out:
                out.truncate(size)
            self.note.write_bytes(self.line())
            u.sync_volume(folder)
        self.kept = self.done
        self.out = self.path.open("r+b", buffering=0)
        self.out.seek(self.done)

    def line(self):
        return b"%012d\n" % self.done

    def read_note(self):
        body = self.note.read_bytes() if self.note.is_file() else b""
        good = re.fullmatch(rb"\d{12}\n", body) and int(body) <= self.size
        self.done = int(body) if good else 0
        return good

    def take(self, part):
        if self.done + len(part) > self.size:
            raise Damaged("damaged download, try again")
        view = memoryview(part)
        while view:
            n = self.out.write(view)
            view = view[n:]
            self.done += n
        if self.done - self.kept >= STEP:
            self.keep()

    def keep(self):
        """The bytes first, then the note, in place: neither takes a new block."""
        if self.kept != self.done:
            os.fsync(self.out.fileno())
            with self.note.open("r+b", buffering=0) as out:
                out.write(self.line())
                os.fsync(out.fileno())
            self.kept = self.done

    def again(self):
        self.done = self.kept = 0
        self.note.write_bytes(self.line())
        self.out.seek(0)


def download(card, desc, url, size):
    """The whole update file, under its real name."""
    from handheld import SUFFIX, label
    console, folder = card.console, card.data/FOLDER
    part, shown, tries = Part(folder, desc["build"], size), 0, 0

    def show(*words):
        console.show(*label(desc["release"]), "", *words, f"{part.done >> 20} OF {size >> 20} MB", "", "B  STOP FOR NOW")

    def take(data):
        nonlocal shown
        part.take(data)
        if time.monotonic() - shown >= 1:
            show(f"DOWNLOADING {part.done*100//size}%")
            shown = time.monotonic()
    try:
        show("DOWNLOADING")
        while part.done < size:
            before = part.done
            status = curl(console, url, before, size, take)
            if part.done == size:
                break
            if status in (0, 63, 416):  # It is shorter or longer than announced.
                raise Damaged("damaged download, try again")
            if status == 33:  # This server can't go on in the middle.
                part.again()
            tries = 1 if part.done > before else tries + 1
            u.require(tries < TRIES and status not in GONE, trouble(status))
            show("TRYING AGAIN")
            wait(console, None, WAIT)
    finally:
        with contextlib.suppress(OSError):
            part.keep()
        part.out.close()
    whole = folder/f"{desc['build']}{SUFFIX}"
    os.rename(part.path, whole)
    u.sync_volume(folder)
    u.erase([part.note])
    return whole


def fetch(card, address, files):
    """Signed files that lie beside the update file: only what this card has an
    older one of, under its own name. Returns the names that did not come. None of
    them can fail an update, so the reason is only written down. A lost connection
    or B ends it for all that are left."""
    failed, folder = sorted(files), card.data/FOLDER
    for number, (name, record) in enumerate(sorted(files.items()), 1):
        card.console.show("GETTING THE NEW VERSIONS", f"{number} OF {len(files)}", "", "B  GO ON WITHOUT THEM")
        file, body, status = Path(name).name, bytearray(), 0

        def take(part):
            body.extend(part)
            if len(body) > record[0]:
                raise Damaged("damaged download, try again")
        try:
            status = curl(card.console, address.rpartition("/")[0]+"/"+file, 0, record[0], take)
            u.require(status == 0, trouble(status))
            if [len(body), hashlib.sha256(body).hexdigest()] != record:
                raise Damaged("damaged download, try again")
            folder.mkdir(parents=True, exist_ok=True)
            u.publish(lambda: io.BytesIO(body), folder/file, record, folder/u.SCRATCH)
            failed.remove(name)
        except Stopped:
            break
        except (OSError, ValueError) as error:
            print(f"bird update: {file}: {error}", flush=True)
            if status not in (0, 63, *GONE):
                break
    return failed


def need(card, desc, archive, size, add=()):
    """Bytes that must be free: the file, and what the installer asks for. Not a
    look's: it comes if there is room for it too."""
    from handheld import SPARE, missing_parts, to_copy
    there = card.data/FOLDER/f"{desc['build']}-{size}.part"
    if desc["release"] == card.running:  # Only what is missing is taken from it.
        files = [desc["runtime"][u.pack_file(name)] for name in missing_parts(card, desc)]
    else:
        files = 2*[*desc["boot"].values(), *to_copy(card, desc, add).values()]
    return sum(n for n, _ in files) + SPARE + (0 if there.is_file() else size)


def get(card, url):
    """Look, ask, download. The update file, or None when there is nothing to do."""
    from handheld import (ALONG_LIST, PACKAGE, at_hand, counted, label, missing_parts, offer_new, read_update, renew_looks,
                          signed_text, to_bring)
    console = card.console
    stay_awake()
    try:
        console.show("CONNECTING TO WI-FI", "", "B  STOP")
        with online(console):
            console.show("LOOKING FOR A NEW VERSION", "", "B  STOP")
            found = announced(card, url)
            number = card.number(card.running)
            wanted = to_bring(card, signed_text(found[3], found[0], ALONG_LIST)) if found else {}
            there = at_hand(card, None, wanted)
            wanted = {n: r for n, r in wanted.items() if n not in there}
            here = found is not None and found[0]["release"] == card.running
            if found is None or found[0]["build"] <= number and not (here and (missing_parts(card, found[0]) or wanted)):
                console.tell("THERE IS NO NEWER VERSION", "", *label(card.running))
                return None
            desc, address, size, archive = found
            if here and not missing_parts(card, desc):  # Never the whole file for a look or a language.
                more = sum(n for n, _ in wanted.values())
                if not console.ask(f"GET THE NEW VERSION OF {counted(wanted)}?", f"{max(1, more >> 20)} MB", "",
                                   "A  YES", "B  NO"):
                    return None
                u.require(card.charged(), "charge the battery first")
                u.require(shutil.disk_usage(card.data).free > 2*more + (1 << 20), "the card is full")
                failed = fetch(card, address, wanted)
                if came := at_hand(card, None, wanted):
                    renew_looks(card, came)
                if failed:
                    console.tell(f"{counted(failed)} DID NOT COME", "OPEN UPDATES TO TRY AGAIN")
                return None
            if number < desc["follows"]:
                console.tell("THE NEW VERSION CAN NOT FOLLOW THIS ONE", "SEE THE DOWNLOAD PAGE")
                return None
            missing = need(card, desc, archive, size) - shutil.disk_usage(card.data).free
            u.require(missing <= 0, f"free up {-(-missing >> 20)} mb more on the card")
            if not console.ask("DOWNLOAD AND INSTALL?", *label(desc["release"]), f"{size >> 20} MB", "",
                               "SAVES AND GAMES ARE KEPT", "", "A  YES", "B  NO"):
                return None
            u.require(card.charged(), "charge the battery first")
            new = [] if desc["build"] <= number else offer_new(
                card, desc, archive, lambda add: shutil.disk_usage(card.data).free >= need(card, desc, archive, size, add))
            path = download(card, desc, address, size)
            room = shutil.disk_usage(card.data).free - need(card, desc, archive, 0, new)
            looks = {n: r for n, r in sorted(wanted.items()) if PACKAGE.fullmatch(n)}
            for name, (more, _) in list(looks.items()):  # Fetched, then put in its place.
                if 2*more > room:
                    print(f"bird update: no room for {name}", flush=True)
                    del looks[name]
                else:
                    room -= 2*more
            fetch(card, address, looks)
        try:
            whole = read_update(path, card.trust())[0] == desc
        except (ValueError, KeyError, EOFError, zipfile.BadZipFile):
            whole = False
        if not whole:
            raise Damaged("damaged download, try again")
    except Stopped:
        return None
    except Damaged:
        u.clear(card.data/FOLDER)
        raise
    os.environ["BIRD_UPDATE_AGREED"] = desc["release"]  # Asked once is enough.
    os.environ["BIRD_UPDATE_NEW"] = " ".join(new)
    return path


def tidy(card, number):
    """Files of builds that are not newer than the running one."""
    folder = card.data/FOLDER
    if folder.is_dir() and all(int(re.match(r"\d*", p.name)[0] or 0) <= number for p in folder.iterdir()):
        u.clear(folder)


def announce(update, url, out):
    """The small file for the place to look, from a signed update file (host)."""
    from handheld import ALONG_LIST, TITLES
    with zipfile.ZipFile(update) as source, zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as target:
        for name in u.BUILD_MEMBERS:
            target.writestr(zipfile.ZipInfo(name), source.read(name), zipfile.ZIP_DEFLATED)
        for name in ("boot/"+TITLES, "boot/"+ALONG_LIST):  # build.json vouches for them.
            if name in source.namelist():
                target.writestr(zipfile.ZipInfo(name), source.read(name), zipfile.ZIP_DEFLATED)
        target.writestr(zipfile.ZipInfo("where"), f"{url}\n{update.stat().st_size}\n")
