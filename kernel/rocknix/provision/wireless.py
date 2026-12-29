"""Get the newest update over Wi-Fi (docs/ONE_BUILD_UPDATE.md#over-wi-fi).

Only for a person who pressed A in Settings > System > Software update, and only in a
build that names a place to look, update/newest. Nothing here decides what may
be installed: it brings the same signed file that a person could copy to the
card, and handheld.py goes on with that.

The screen asks and leaves a job; bird-scope runs the download behind the menu
(docs/BACKGROUND_JOBS.md, fetch() here). It is killed at any game start and goes
on later from what is on the card.

The place holds one small file: the signed description of the newest build with
where its update file is and how long. So what the screen says before a
download is already signed, and an unsigned word can only make a download fail.

A tester's card names another place, with a key: everything there is encrypted,
and the signature is checked as for any other update.
"""
import base64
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
import textwrap
import time
import zipfile

import card_map
import offline as u

NEWEST = "update/newest"  # In a release: the address to look at.
FOLDER = "Bird/update"    # On BIRD-DATA. File sharing empties Bird/incoming.
CHANNEL = "Bird/state/testers"  # 512 bytes on BIRD-DATA, blank on every other card.
PIECE = 8 << 20           # Of an encrypted file: nothing of it is used before its tag is right.
SEAL = 28                 # Bytes that encrypting adds to each piece.
PHONE, CURL, PROTO = "/usr/bin/bird-phone", "/usr/bin/curl", "=https"
JOBS = Path("/storage/.config/bird-jobs")
STATUS = Path("/run/bird/jobs")          # What the runner last said (bird-jobs.h).
WAITS = Path("/run/bird/update-waits")   # An update is to be finished first.
CHECKED = Path("/run/bird/update-card")  # The card was looked over since this start.
# Bytes on the card before the note says so, and the most that a kill can leave
# unwritten: a game that is starting shares the card with no more than this.
STEP = 4 << 20
TRIES, WAIT = 6, 3        # In a row without a byte, and seconds between them.
SMALL = 2 << 20
GONE = 404, 410
DATE = 1060  # curl's 60, a certificate refused, where its dates are the reason.


class Stopped(Exception):
    """The person pressed B."""


class Later(ValueError):
    """The connection, not the file: the same download works another time."""


class Damaged(ValueError):
    """What came is not what was announced: going on with it is no use."""


def channel(card):
    """(address, key) of a tester's card, or None: "bird-testers 1", the folder, the key."""
    try:
        said = (card.data/CHANNEL).read_bytes()[:512].decode("ascii").split()
    except (OSError, ValueError):
        return None
    if len(said) != 4 or said[:2] != ["bird-testers", "1"] or not re.fullmatch(r"https?://[!-~]+", said[2]) \
            or not re.fullmatch("[A-Za-z0-9_-]{43}", said[3]):
        return None
    return said[2].rstrip("/")+"/newest", base64.urlsafe_b64decode(said[3]+"=")


def opened(key, name, sealed):
    import unlock  # Only a tester's card pays for ctypes and libcrypto.
    return unlock.piece(key, name, sealed)


def key_of(card):
    there = channel(card)
    return there[1] if there else None


def leave(card):
    """Blank the room in place: it keeps its size and its block."""
    with (card.data/CHANNEL).open("r+b", buffering=0) as out:
        size = os.fstat(out.fileno()).st_size
        out.write(b" "*(size-1)+b"\n")
        os.fsync(out.fileno())


def place(card):
    """The address this build looks at, or None: then nothing of this shows."""
    if there := channel(card):
        return there[0]
    path = card.flash/"bird-releases"/card.running/NEWEST
    return path.read_text().strip() if path.is_file() else None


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
                status = phone.wait()
                if status in (69, 78):
                    raise ValueError("this card has no wi-fi" if status == 69 else "join wi-fi in settings > network > wi-fi")
                raise Later("no wi-fi connection")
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
                status = child.wait() == 22 and int(said[-3:]) or child.returncode
                return DATE if status == 60 and re.search(rb"not yet valid|has expired", said) else status
            take(part)
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        child.stdout.close()
        child.stderr.close()


def trouble(status):
    if status == DATE:
        return "the handheld's clock is wrong. wait a minute on wi-fi and try again"
    return ("it is not there any more" if status in GONE else "the clock may be wrong" if status == 60 else
            "the connection was lost" if status < 100 else "the server has a problem, try later")


def answered(status):
    """Raise what is wrong when an address did not give what it was asked for."""
    if status:
        raise (ValueError if status in GONE else Later)(trouble(status))


def announced(card, url):
    """(description, address, size, archive) of the newest build, or None before there is one."""
    from handheld import ALONG_LIST, read_update, signed_text
    key = key_of(card)
    most = SMALL+SEAL if key else SMALL
    for n in range(TRIES):
        body = bytearray()

        def take(part):
            body.extend(part)
            u.require(len(body) <= most, "damaged answer")
        status = curl(card.console, url, 0, most, take)
        if status in (0, *GONE):
            break
        wait(card.console, None, WAIT)  # Also until the clock is set over Wi-Fi.
    if status in GONE:
        if key:  # A tester's place always has one.
            raise Later("the updates page can't be found right now")
        return None
    answered(status)
    body = bytes(body)
    if key:
        try:
            body = opened(key, "newest", body)
        except ValueError:  # It arrived whole, so the key is for another link.
            raise ValueError("the link has changed, ask for a new one") from None
    desc, archive = read_update(io.BytesIO(body), card.trust())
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
            os.posix_fadvise(self.out.fileno(), 0, self.done, os.POSIX_FADV_DONTNEED)
            with self.note.open("r+b", buffering=0) as out:
                out.write(self.line())
                os.fsync(out.fileno())
            self.kept = self.done

    def again(self):
        self.done = self.kept = 0
        self.note.write_bytes(self.line())
        self.out.seek(0)


def download(card, desc, url, size):
    """The whole update file, under its real name. Says how far it is."""
    from handheld import SUFFIX
    console, folder, key = card.console, card.data/FOLDER, key_of(card)
    part, shown, tries = Part(folder, desc["build"], size), 0, 0
    count, sealed = -(-size//PIECE), bytearray()
    if key and part.done < size:  # Only whole pieces are on the card for sure.
        part.done = part.kept = part.done - part.done % PIECE
        part.out.seek(part.done)
    there = size + SEAL*count if key else size  # Bytes at the other end.

    def say():
        print(f"progress {part.done} {size}", flush=True)

    def take(data):
        nonlocal shown
        if not key:
            part.take(data)
        else:
            sealed.extend(data)
            while part.done < size and len(sealed) >= (whole := min(PIECE, size-part.done)+SEAL):
                number = part.done//PIECE
                try:
                    plain = opened(key, f"update {desc['build']} {number} {count}", bytes(sealed[:whole]))
                except ValueError as error:
                    raise Damaged(str(error)) from None
                for at in range(0, len(plain), STEP):  # A game that starts waits for no more than a step.
                    part.take(plain[at:at+STEP])
                del sealed[:whole]
        if time.monotonic() - shown >= 1:
            say()
            shown = time.monotonic()
    try:
        say()
        while part.done < size:
            before = part.done
            sealed.clear()
            status = curl(console, url, before//PIECE*(PIECE+SEAL) if key else before, there, take)
            if part.done == size:
                break
            if status in (0, 63, 416):  # It is shorter or longer than announced.
                raise Damaged("damaged download, try again")
            if status == 33:  # This server can't go on in the middle.
                part.again()
            tries = 1 if part.done > before else tries + 1
            if tries >= TRIES or status in GONE:
                answered(status or 1)
            say()
            wait(console, None, WAIT)
    finally:
        with contextlib.suppress(OSError):
            part.keep()
        part.out.close()
    say()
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
    failed, folder, key = sorted(files), card.data/FOLDER, key_of(card)
    for number, (name, record) in enumerate(sorted(files.items()), 1):
        card.console.show("GETTING THE NEW VERSIONS", f"{number} OF {len(files)}", "", "B  GO ON WITHOUT THEM")
        file, body, status = Path(name).name, bytearray(), 0

        most = record[0] + (SEAL if key else 0)
        # A testers' place keeps one file for each theme, whatever its number.
        asked = "along-"+re.sub(r"-\d+(?=\.birdapp$)", "", file) if key else file

        def take(part):
            body.extend(part)
            if len(body) > most:
                raise Damaged("damaged download, try again")
        try:
            status = curl(card.console, address.rpartition("/")[0]+"/"+asked, 0, most, take)
            u.require(status == 0, trouble(status))
            if key:
                body = bytearray(opened(key, file, bytes(body)))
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
    """Look and ask. A yes leaves a job that downloads behind the menu, and
    Updates installs the file once it is there."""
    from handheld import (ALONG_LIST, at_hand, counted, label, missing_parts, read_update, renew_looks,
                          signed_text, to_bring)
    console = card.console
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
                return
            desc, address, size, archive = found
            if here and not missing_parts(card, desc):  # Never the whole file for a look or a language.
                more = sum(n for n, _ in wanted.values())
                if not console.ask(f"GET THE NEW VERSION OF {counted(wanted)}?", f"{max(1, more >> 20)} MB", "",
                                   "A  YES", "B  NO"):
                    return
                u.require(card.charged(), "charge the battery first")
                u.require(shutil.disk_usage(card.data).free > 2*more + (1 << 20), "the card is full")
                failed = fetch(card, address, wanted)
                if came := at_hand(card, None, wanted):
                    renew_looks(card, came)
                if failed:
                    console.tell(f"{counted(failed)} DID NOT COME", "OPEN UPDATES TO TRY AGAIN")
                return
            if number < desc["follows"]:
                console.tell("THE NEW VERSION CAN NOT FOLLOW THIS ONE", "SEE THE DOWNLOAD PAGE")
                return
            missing = need(card, desc, archive, size) - shutil.disk_usage(card.data).free - u.held_room(card.data)
            u.require(missing <= 0, f"free up {-(-missing >> 20)} mb more on the card")
            if not console.ask("DOWNLOAD IT?", *label(desc["release"]), f"{size >> 20} MB", *(news(archive) or [""]),
                               "SAVES AND GAMES ARE KEPT", "", "A  DOWNLOAD", "B  NOT NOW"):
                return
            leave_job(desc["release"])
            console.tell("IT DOWNLOADS WHILE YOU DO OTHER THINGS", "", "OPEN UPDATES TO INSTALL IT")
    except Stopped:
        return


def news(archive):
    """What a testers' build changed, in two lines of the screen at most."""
    with contextlib.suppress(KeyError, ValueError):
        if archive.getinfo("news").file_size <= 80:
            return textwrap.wrap(archive.read("news").decode("ascii").upper(), 30)[:2]
    return []


def leave_job(release):
    """The runner takes it up once the menu is back. A name with a dot until whole."""
    JOBS.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = JOBS/"update.new"
    with temp.open("w") as out:
        out.write(release+"\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, JOBS/"update")


def pending(card):
    """Updates was opened while a download is under way. True to go on and look
    for a new version, False to leave. The supervisor holds the job meanwhile."""
    job, console = JOBS/"update", card.console
    if not job.is_file():
        return True
    lines = job.read_text().split("\n")
    failed = len(lines) > 1 and lines[1][:1].isdigit() and int(lines[1].split()[0]) >= 3
    state, percent = "failed" if failed else "queued", 0
    with contextlib.suppress(OSError, ValueError):
        for line in STATUS.read_text().splitlines():
            name, said, number = line.split("\t")
            if name == "update":
                state, percent = "failed" if failed else said, int(number)
    if state in ("failed", "stuck"):
        if not console.ask("THE DOWNLOAD DID NOT WORK", "", "TRY AGAIN?", "", "A  YES", "B  NO"):
            return False
        u.erase([job])
        return True
    head = {"waiting": "WAITING FOR WI-FI", "battery": "CHARGE TO GO ON DOWNLOADING"}.get(state,
                                                                                         "THE NEW VERSION IS DOWNLOADING")
    if console.ask(head, f"{percent}%", "", "CANCEL THE DOWNLOAD?", "", "A  YES", "B  NO"):
        u.erase([job])
        STATUS.unlink(missing_ok=True)
        u.clear(card.data/FOLDER)
        console.tell("THE DOWNLOAD IS CANCELED")
    return False


# ---- Manage > Software > Downloads ----
B, A, X, UP, DOWN = 304, 305, 308, 544, 545  # By the printed letters, then the D-pad.
ROWS = 6
SAID = {"waiting": "WAITING FOR WI-FI", "battery": "CHARGE FIRST", "failed": "DID NOT WORK", "stuck": "DID NOT WORK",
        "queued": "WAITS ITS TURN", "paused": "PAUSED"}


def apps(data):
    """The names of the card's apps, as its store lists them."""
    with contextlib.suppress(OSError, ValueError):
        for line in (data/"Bird/apps/installed.tsv").read_text().splitlines():
            row = line.split("\t")
            if row[0] == "app" and len(row) > 5:
                yield row[1], row[5]


def waiting_jobs(data):
    """(job file, name on screen, state, percent, its argument), as the runner last said it."""
    said = {}
    with contextlib.suppress(OSError, ValueError):
        for line in STATUS.read_text().splitlines():
            name, state, percent = line.split("\t")
            said[name] = state, int(percent)
    names, found = dict(apps(data)), []
    for path in sorted(JOBS.iterdir()) if JOBS.is_dir() else ():
        if path.name != "update" and not (path.name.startswith("app-") and "." not in path.name):
            continue
        try:
            argument, _, counts = path.read_text().partition("\n")
            fails, stalls, paused = [*map(int, counts.split()), 0, 0, 0][:3]
        except (OSError, ValueError):
            continue
        state, percent = said.get(path.name, ("queued", 0))
        state = "paused" if paused else "failed" if fails >= 3 else "stuck" if stalls >= 10 else \
            "queued" if state == "paused" else state
        title = "NEW VERSION" if path.name == "update" else names.get(path.name[4:], path.name[4:])
        found.append((path, title.upper(), state, percent, argument))
    return found


def page(jobs, at):
    first = min(max(at - ROWS//2, 0), max(len(jobs) - ROWS, 0))
    rows = [f"{title[:16]}  {SAID.get(state, f'{percent}%')}" for _, title, state, percent, _ in jobs[first:first+ROWS]]
    rows[at - first] = f"> {rows[at - first]} <"
    state = jobs[at][2]
    act = "A  GO ON" if state == "paused" else "A  TRY AGAIN" if state in ("failed", "stuck") else "A  PAUSE IT"
    return ("DOWNLOADS", "", *rows, "", f"{act}  X  CANCEL IT  B  GO BACK")


def downloads(card, client, release, seconds=300):
    """The list, with pause and cancel. The runner goes on meanwhile, and is
    stopped only while this changes one of its files. There is no empty page:
    it closes when the last job is gone, and its menu row shows only while
    there is one."""
    console, at, shown = card.console, 0, None
    run = [client, "jobs", "run", str(release)]
    start = lambda: subprocess.Popen(run, stdin=subprocess.DEVNULL, start_new_session=True)
    if console.pad is None:
        return 0
    start()
    console.drain()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        jobs = waiting_jobs(card.data)
        if not jobs:
            break
        at = min(at, len(jobs) - 1)
        if page(jobs, at) != shown:
            shown = page(jobs, at)
            console.show(*shown)
        if not select.select([console.pad], [], [], 1)[0]:
            continue
        end = time.monotonic() + seconds
        for code in console.presses():
            if code == B:
                return 0
            if code in (UP, DOWN) and jobs:
                at = (at + (1 if code == DOWN else -1)) % len(jobs)
            elif code in (A, X) and jobs:
                path, title, state, _, argument = jobs[at]
                if code == X and not console.ask(f"CANCEL {title}?", "", "A  YES", "B  NO"):
                    if getattr(console, "left", False):
                        return 0  # Select + Start: out, not back to the list.
                    shown = None
                    break
                subprocess.run([client, "jobs", "stop"], check=False)
                if code == X:
                    u.erase([path])
                    if path.name == "update":
                        u.clear(card.data/FOLDER)
                elif path.is_file():  # Not one that ended a moment ago.
                    paused = 0 if state in ("paused", "failed", "stuck") else 1
                    temp = path.with_name(path.name+".new")
                    temp.write_text(f"{argument}\n0 0 {paused}\n")
                    os.replace(temp, path)
                    STATUS.unlink(missing_ok=True)  # What it said about this one is old.
                start()
                shown = None
                break
    return 0


class Quiet:
    """The screen and buttons of a job: none."""
    pad = None

    def show(self, *lines):
        pass

    tell = working = show

    def ask(self, *lines, **kwargs):
        return False


def unsettled(card):
    """An install or a Keep that isn't done: nothing is downloaded beside it."""
    second = card.flash/u.SECOND
    return (any(n != card.running for n in u.stored_builds(card.data))
            or u.selected(card.flash/u.SELECTOR) != card.running
            or os.path.lexists(second) and u.selected(second) != card.running)


def fetch_update(card):
    """The job. 0: done, or nothing to do. 65: not before the person has
    finished the last update, which counts as no failed try. 75: try later.
    1: it can not be done."""
    from handheld import (ALONG_LIST, PACKAGE, SUFFIX, at_hand, missing_parts, read_update, signed_text, to_bring)
    try:
        url = place(card)
        u.require(url is not None, "this version does not look for updates")
        if unsettled(card):
            WAITS.touch()
            print("bird update: download: finish the last update first")
            return 65
        if not CHECKED.exists():
            # Once a start, before the first byte: a damaged card is for Updates to
            # repair. Only looked at here, as the menu may be writing.
            u.sync_volume(card.data)
            u.require(not card_map.look(card.volume), "the card needs checking")
            CHECKED.touch()
        with online(card.console):
            found = announced(card, url)
            number = card.number(card.running)
            if found is None:
                return 0
            desc, address, size, archive = found
            wanted = to_bring(card, signed_text(archive, desc, ALONG_LIST))
            there = at_hand(card, None, wanted)
            wanted = {n: r for n, r in wanted.items() if n not in there}
            here = desc["release"] == card.running
            if number < desc["follows"] or desc["build"] <= number and not (here and missing_parts(card, desc)):
                return 0
            whole = card.data/FOLDER/f"{desc['build']}{SUFFIX}"
            if not whole.is_file():
                missing = need(card, desc, archive, size) - shutil.disk_usage(card.data).free
                u.require(missing <= 0 or u.give_room(card.data, missing), "the card is full")
                whole = download(card, desc, address, size)
            room = shutil.disk_usage(card.data).free - need(card, desc, archive, 0)
            looks = {n: r for n, r in sorted(wanted.items()) if PACKAGE.fullmatch(n)}
            for name, (more, _) in list(looks.items()):  # Fetched, then put in its place.
                if 2*more > room:
                    print(f"bird update: no room for {name}", flush=True)
                    del looks[name]
                else:
                    room -= 2*more
            fetch(card, address, looks)
        try:
            good = read_update(whole, card.trust())[0] == desc
        except (ValueError, KeyError, EOFError, zipfile.BadZipFile):
            good = False
        if not good:
            raise Damaged("damaged download, try again")
        return 0
    except Later as error:
        print(f"bird update: {error}", flush=True)
        return 75
    except Damaged as error:
        print(f"bird update: {error}", flush=True)
        u.clear(card.data/FOLDER)
        return 1
    except (OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile) as error:
        print(f"bird update: {error}", flush=True)
        return 1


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
