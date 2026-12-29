#!/usr/bin/env python3
"""The screens every way to sync shares: Wi-Fi, a run with its progress, two
saves to choose from, and the saves that were replaced. docs/SYNC.md.

The app kit's bird-ask draws. All work that can wait for a network or the card
happens in a child process, so B always answers at once. Ending the child at
any point is safe, because the engine already survives a power cut there.
"""
import fcntl
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import signal
import socket
import ssl
import subprocess
import time
from urllib.parse import urlsplit

# The card itself, not /storage/bird-data: while someone else plays, that shows their
# saves (docs/PLAYERS.md), and the account here is the first person's.
DATA = Path("/run/bird-data")
# A split build has the first, every build the second.
ROUTES = (Path("/flash/bird/core-routes.tsv"), Path("/flash/bird/run-content.sh"))
RUN = Path("/run/bird")
SHARED = Path("/storage/.config/bird-sync")     # one journal for all of these apps
PHONE = "/usr/bin/bird-phone"
PATIENCE = 10                   # seconds a server may take to be reachable after Wi-Fi
SAVING = 30                     # seconds a finished game may still be writing


class Left(Exception):
    """The handheld wants the panel back."""


class Stopped(Exception):
    """B."""


class Trouble(Exception):
    """Something to tell the person, in words."""


def explain(error):
    """What went wrong, for a person. Never an address, a name or a token."""
    from sync_engine import Busy, Moved
    from sync_web import Offline, ServerError
    if isinstance(error, Trouble):
        return str(error)
    if isinstance(error, ssl.SSLCertVerificationError):
        return "The server's certificate isn't trusted. A wrong date on the handheld can cause this too."
    if isinstance(error, (Offline, TimeoutError)):
        return "No answer from the server. What was done so far is kept."
    if isinstance(error, Busy):
        return "A game's save is still being written. Try again in a moment."
    if isinstance(error, Moved):
        return "Another device was quicker. Sync again to see both."
    if isinstance(error, OSError) and error.errno == 28:
        return "The card is full."
    if isinstance(error, OSError) and error.errno in (5, 6, 19, 30):       # EIO, ENXIO, ENODEV, EROFS
        return "The card stopped answering. Check that it is all the way in."
    if isinstance(error, OSError) and error.errno in (20, 21):      # ENOTDIR, EISDIR
        return "The card has a folder where a file belongs, or the other way around. Nothing was changed there."
    if isinstance(error, (ServerError, ValueError)) and str(error):
        text = str(error)
        return text[0].upper() + text[1:] + "."
    return f"Something unexpected happened ({type(error).__name__})."


def day(when):
    """A clock that was never set says 1970, which is worse than nothing."""
    if when < 1.5e9:
        return "NO DATE"
    at = time.localtime(when)
    return time.strftime("%d %b %H:%M" if at.tm_year == time.localtime().tm_year else "%d %b %Y", at).upper()


class Screen:
    """bird-ask, one line out and one line back."""

    def __init__(self, program):
        self.ask_program = str(program)
        self.open()

    def open(self):
        self.process = subprocess.Popen([self.ask_program], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.waiting = b""

    def stop(self):
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass            # bird-ask already left

    def close(self):
        self.stop()
        self.process.stdout.close()
        self.process.wait()

    def show(self, *fields):
        text = "\t".join(str(f).replace("\t", " ").replace("\n", " ").replace("\r", " ") for f in fields)
        try:
            self.process.stdin.write(text.encode() + b"\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            raise Left from None

    def read(self):
        while b"\n" not in self.waiting:
            more = os.read(self.process.stdout.fileno(), 4096)
            if not more:
                raise Left
            self.waiting += more
        line, _, self.waiting = self.waiting.partition(b"\n")
        return line.decode()

    def back(self, seconds=0):
        """True when B was pressed on a progress bar or a QR code."""
        if b"\n" in self.waiting or select.select([self.process.stdout], [], [], seconds)[0]:
            return self.read() == "back"
        return False

    def ask(self, *fields):
        self.back()             # a late B belongs to the screen before
        self.show(*fields)
        return self.read()

    # -- the ones apps use
    def list(self, title, rows, selected=0, help=""):
        """('row', n), ('x', n), ('y', n) or None for back."""
        cells = [c for label, value in rows for c in (label, value)]
        word, _, n = self.ask("list", title, help, selected, *cells).partition("\t")
        return (word, int(n)) if n else None

    def choose(self, title, *items):
        word, _, n = self.ask("choose", title, *items).partition("\t")
        return int(n) if n else None

    def confirm(self, title, text, yes="YES", no="NO"):
        return self.ask("confirm", title, text, yes, no) == "yes"

    def message(self, title, text):
        self.ask("message", title, text)

    def text(self, title, hint="", start="", secret=False):
        word, tab, text = self.ask("ask", title, hint, start, *(["secret"] if secret else [])).partition("\t")
        return text if tab else None


class App:
    """One way to sync. A subclass brings its name, its sign-in and its store."""
    TITLE = "SYNC"
    SERVER = "SERVER"
    ALONE = "GAME NOT ON SERVER"    # why some saves have no place there
    HINT = ""
    LEAVES = ()                     # systems this way has no place for
    LEAVE = "SIGN OUT"
    NOW, AFTER = "SYNC NOW", "SYNC AFTER A GAME"
    AFTER_ASK = "Sync its save when you leave a game? Wi-Fi comes on for a few seconds, in the background."
    SENT, GOT = "SENT", "RECEIVED"
    WORDS = {"send": "Sending", "fetch": "Getting"}

    def __init__(self, screen, home):
        self.screen, self.home = screen, home
        self.path = home/"sign-in.json"
        from sync_engine import read_state
        self.unread = False
        try:
            self.state = read_state(self.path, {}, good=lambda state: all(
                isinstance(state.get(name) or kind(), (kind, int)) for name, kind in
                (("last", float), ("waiting", int), ("origin", str))))
        except OSError:
            self.state, self.unread = {}, True      # it may be a good one, so nothing goes over it
        self.wifi = None
        self.joined = 0
        self.own = ()
        self.titles = None              # the games of this run, None for all

    def remember(self, **more):
        from sync_engine import write_state
        if self.unread:
            raise Trouble("Your sign-in is saved, but it can't be read. Nothing was changed. Turn the handheld off and on, then try again.")
        self.state.update(more)
        write_state(self.path, self.state)
        # birdOS starts the hooks only while their file exists.
        if self.state.get("token") and self.state.get("after"):
            (self.home/"auto").touch()
        else:
            (self.home/"auto").unlink(missing_ok=True)

    # -- waiting for something, with a way out
    def work(self, job, *first, title=None):
        """job(note) in a child. Shows `first`, or a progress bar, and what
        note(text, done, all) says. Its result, or Stopped or Trouble."""
        from multiprocessing import Pipe
        from multiprocessing.connection import wait
        title = title or self.TITLE
        self.screen.back()
        page = first or ("progress", title, "One moment", 0, 0)
        # Most work on the card is done before a page for it could be read.
        shown, quiet = False, time.monotonic() + (0 if first else 0.15)
        ours, theirs = Pipe(False)
        pid = os.fork()
        if not pid:
            code = 1
            try:
                ours.close()
                said = [0.0]

                def note(text, done=0, all=0):
                    now = time.monotonic()
                    if now - said[0] > 0.08 or done == all:
                        said[0] = now
                        theirs.send(("note", text, done, all))
                try:
                    answer = ("done", job(note))
                except Exception as error:
                    if explain(error).startswith("Something unexpected"):
                        at = error.__traceback__
                        while at.tb_next:
                            at = at.tb_next
                        print(f"{type(error).__name__} in {Path(at.tb_frame.f_code.co_filename).name}:{at.tb_lineno}",
                              flush=True)
                    answer = ("trouble", explain(error), getattr(error, "status", 0))
                theirs.send(answer)
                code = 0
            finally:
                os._exit(code)
        theirs.close()
        answer = None
        try:
            while answer is None:
                if not shown and time.monotonic() >= quiet:
                    self.screen.show(*page)
                    shown = True
                ready = wait([ours, self.screen.process.stdout.fileno()],
                             None if shown else max(0, quiet - time.monotonic()))
                if ours in ready:
                    said = ours.recv()
                    if said[0] != "note":
                        answer = said
                    elif shown:
                        self.screen.show("progress", title, *said[1:])
                    else:
                        page = ("progress", title, *said[1:])
                elif not ready:
                    continue
                elif self.screen.back():
                    raise Stopped
        except EOFError:
            raise Trouble("Something unexpected happened.") from None
        finally:
            ours.close()
            if answer is None:
                os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        if answer[0] == "trouble":
            if answer[2] == 401:
                self.remember(token=None)
            raise Trouble(answer[1])
        return answer[1]

    def online(self):
        """Wi-Fi, held by bird-phone until this app ends."""
        if self.wifi:
            if self.wifi.poll() is None:
                return
            self.release_wifi()
        program = shutil.which(PHONE)
        if not program:
            raise Trouble("This birdOS can't join Wi-Fi for an app yet. Update birdOS first.")
        self.screen.show("progress", self.TITLE, "Joining Wi-Fi", 0, 0)
        self.wifi = subprocess.Popen([program, "online"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        while True:
            ready = select.select([self.wifi.stdout, self.screen.process.stdout], [], [])[0]
            if self.wifi.stdout in ready:
                line = self.wifi.stdout.readline()
                if line.startswith(b"ready"):
                    self.joined = time.monotonic()
                    if server := self.server():
                        self.work(lambda note: self.knock(server))
                    return
                if not line:
                    raise Trouble({69: "This system has no Wi-Fi",
                                   75: "No Wi-Fi. Set it up in Settings > Network > Wi-Fi first.",
                                   77: "No Wi-Fi. Set it up in Settings > Network > Wi-Fi first.",
                                   78: "No Wi-Fi network is saved yet. Connect in Settings > Network > Wi-Fi."}
                                  .get(self.wifi.wait(), "Couldn't join the Wi-Fi network."))
            elif self.screen.back():
                self.offline()
                raise Stopped

    def join(self):
        """The same without a screen, for the hooks. False: not now."""
        self.wifi = subprocess.Popen([shutil.which(PHONE) or PHONE, "online"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if not self.wifi.stdout.readline().startswith(b"ready"):
            return False
        self.joined = time.monotonic()
        if self.server():
            self.knock(self.server())
        return True

    def server(self):
        """The address everything will go to, once it is known."""

    def knock(self, server):
        """Names, or a private network such as Tailscale, can be a few seconds
        behind Wi-Fi. Wait for them here, once, and not in every request."""
        at = urlsplit(server)
        while True:
            try:
                socket.create_connection((at.hostname, at.port or (443 if at.scheme == "https" else 80)), 2).close()
                return
            except OSError:
                if time.monotonic() - self.joined > PATIENCE:
                    return              # the request itself will say what is wrong
                time.sleep(0.3)

    def release_wifi(self):
        if self.wifi:
            # Closing the pipes releases this app's hold. Wait for this helper
            # only. The keeper handles the network in the background.
            with self.wifi as phone:
                self.wifi = None
                # Before joining it may still be waiting for a lock. B must not
                # wait for the previous connection before returning to the list.
                if not self.joined:
                    phone.terminate()
                self.joined = 0

    def offline(self):
        self.release_wifi()

    def on_phone(self, title, *fields):
        """Typing on a phone instead, with bird-phone's form lines
        (kind, name, label, text so far): {name: text}, or None. It draws
        its own screen, so ours steps aside for it."""
        program = shutil.which(PHONE)
        if not program:
            raise Trouble("This birdOS can't show a page on your phone yet. Update birdOS first.")
        self.screen.close()
        try:
            form = self.home/"form"
            form.write_text(f"title\t{title}\n" + "".join("\t".join(f) + "\n" for f in fields))
            got = subprocess.run([program, "ask", str(form)], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        finally:
            form.unlink(missing_ok=True)
            self.screen.open()
        if got.returncode:
            return None
        return dict(line.split("\t", 1) for line in got.stdout.splitlines() if "\t" in line)

    # -- the card
    def people(self):
        """Whose saves this way takes along. [None]: the first person's, where
        they always were."""
        return [None]

    def cards(self):
        return [self.card(person) for person in self.people()]

    def finish(self, note=None):
        """End what a stop or a power cut left half done."""
        for card in self.cards():
            card.finish()

    def unfinished(self):
        """Say once what a run, maybe one after a game or another app's, moved aside."""
        for path in [SHARED/"unfinished.json", *SHARED.glob("players/*/unfinished.json")]:
            if not path.exists():
                continue
            from sync_engine import read_cache, texts
            if places := read_cache(path, [], texts):
                self.screen.message("A SAVE WAS NOT FINISHED", "The power went out while it was replaced, and a game may miss its "
                                    f"save now. What was there is on the card, in {Path(places[-1]).parent}.")
                path.unlink()

    def card(self, person=None):
        import import_os_saves as ios
        from sync_engine import Card, other_cores
        if not (DATA/"Bird/state/saves-p2").exists():
            raise Trouble("birdOS is still bringing over saves from an older version. Try again in a minute.")
        routes = ios.read_routes(next(p for p in ROUTES if p.exists()))
        return Card(DATA, routes, ios.load_index(), self.home, RUN, self.own, person=person, more=other_cores(ROUTES[-1]),
                    shared=SHARED)

    def store(self):
        raise NotImplementedError

    def before(self, note):
        """In the working process, before anything is compared."""

    def after(self, note):
        """And once all is done. What it returns is said to the person."""

    def sync_of(self, card):
        from sync_engine import Sync
        return Sync(card, self.store(), self.records())

    def compare(self, titles, note=lambda *a: None):
        """Everybody's saves with everything they are kept in step with."""
        from sync_engine import Result
        result = Result()
        for card in self.cards():
            self.one(self.sync_of(card), titles, note, result)
        return result

    @staticmethod
    def one(sync, titles, note, result):
        part = sync.run(titles, note)
        for item in part.asked[:20]:    # one short question each
            try:
                sync.store.describe(item)
            except (OSError, ValueError):
                pass
        result.add(part)
        return part

    def sync_for(self, item):
        """The one that asked about this save."""
        return self.sync_of(self.card(item.person))

    def records(self):
        """Where the last common save of each game is written down."""
        return self.home

    def settled(self):
        """The game before this may still be on its way to the card."""
        from sync_engine import playing
        if playing(RUN, self.own):
            def job(note):
                end = time.monotonic() + SAVING
                while playing(RUN, self.own):
                    if time.monotonic() > end:
                        raise Trouble("A game's save is still being written. Try again in a moment.")
                    time.sleep(0.2)
            self.work(job, "progress", self.TITLE, "Waiting for the last save", 0, 0)

    # -- one run
    def sync(self, titles=None):
        self.titles = titles
        self.settled()
        self.online()

        def job(note):
            def told(action, n=0, all=0, name=""):
                note(f"{self.WORDS[action]} {name}" if n else "Comparing", max(0, n - 1), all)
            self.before(note)
            result = self.compare(titles, told)
            result.note = self.after(note) or ""
            return result
        try:
            result = self.work(job)
        except Stopped:
            # Ending it is safe at any point. Tidy up now, so a game started
            # next finds one save and not half a change.
            self.work(self.finish)
            raise
        self.remember(last=int(time.time()), waiting=len(result.asked))
        if result.asked:
            self.conflicts(result)
        if result.note:
            self.screen.message(self.TITLE, result.note)
        self.report(result)
        return result

    def report(self, result):
        """What happened. A shows the games behind a number."""
        gone = [i for i in result.left if i.why == "removed there"]
        only = [i for i in result.left if i.why != "removed there"]
        groups = [(self.SENT, [(i.said, "") for i in result.sent]),
                  (self.GOT, [(i.said, "") for i in result.fetched]),
                  ("ALREADY THE SAME", result.same),
                  ("YOU CHOOSE LATER", [(i.said, "") for i in result.asked]),
                  ("DIDN'T WORK", [(i.said, why) for i, why in result.failed]),
                  (self.ALONE, [(i.said, i.note) for i in only]),
                  ("DELETED ON " + self.SERVER, [(i.said, "") for i in gone])]
        groups = [g for g in groups if g[1]] or [("NO SAVES YET", 0)]
        at = 0
        while True:
            rows = [(label, "" if not what else what if isinstance(what, int) else len(what)) for label, what in groups]
            got = self.screen.list("DONE", rows, at, "A WHICH   B BACK")
            if got is None:
                return
            at = got[1]
            label, what = groups[at]
            if got[0] == "row" and isinstance(what, list):
                row = 0
                while (got := self.screen.list(label, [(name, "") for name, _ in what], row,
                                               "A WHY   B BACK" if any(why for _, why in what) else "B BACK")):
                    row = got[1]
                    if what[row][1]:
                        self.screen.message(what[row][0], what[row][1])

    # -- two saves, one place
    def conflicts(self, result):
        def key(item):
            return item.person, item.space, item.title, item.suffix
        waiting, at = result.asked, 0
        while waiting:
            rows = [(i.said, i.system) for i in waiting]
            got = self.screen.list("WHICH SAVE IS RIGHT?", rows, min(at, len(rows) - 1),
                                   "A LOOK   X SAME FOR ALL   B LATER")
            if got is None:
                return
            at = got[1]
            if got[0] == "row":
                chosen, mine = [waiting[at]], self.choose_save(waiting[at])
            elif got[0] == "x":
                pick = self.screen.choose(f"ALL {len(waiting)} GAMES", "KEEP THIS HANDHELD'S", f"TAKE {self.SERVER}'S", "LATER")
                chosen, mine = list(waiting), {0: True, 1: False}.get(pick)
            else:
                continue
            if mine is None:
                continue

            def job(note):
                self.before(note)
                syncs, done = {}, []
                for n, item in enumerate(chosen, 1):
                    note(item.said, n, len(chosen))
                    try:
                        if mine and not item.here:
                            continue            # nothing here to keep
                        whose = item.person, item.space
                        if whose not in syncs:
                            syncs[whose] = self.sync_for(item)
                        syncs[whose].answer(item, mine)
                        done.append((key(item), ""))
                    except Exception as error:
                        done.append((key(item), explain(error)))
                        if isinstance(error, OSError):
                            break
                self.after(note)
                return done
            self.settled()
            self.online()
            try:
                done = dict(self.work(job))
            except Stopped:
                self.work(self.finish)
                return
            for item in chosen:
                if done.get(key(item)) == "":
                    (result.sent if mine else result.fetched).append(item)
            waiting[:] = [i for i in waiting if done.get(key(i)) != ""]
            self.remember(waiting=len(waiting))
            trouble = [text for text in done.values() if text]
            if trouble:
                self.screen.message("NOT DONE", trouble[0])

    def choose_save(self, item):
        """True for the one here, False for the other, None for later."""
        if item.why == "other core":
            if not self.screen.confirm(
                    item.said, f"The save on {self.SERVER} comes from another emulator "
                    f"({item.there.core or 'unknown'}). It may not load here. Yours is kept if you try it.", "GO ON", "LATER"):
                return None
        if item.why == "older":
            self.screen.message(item.said, f"The save on {self.SERVER} doesn't go on from the one here. It is probably an older one.")
        rows = [("THIS HANDHELD", day(item.when), True)] if item.here else []
        rows += [((item.there.device or self.SERVER).upper(), day(item.there.when), False), ("DECIDE LATER", "", None)]
        got = self.screen.list(item.said, [r[:2] for r in rows], 0, "A USE THIS ONE   B BACK")
        return rows[got[1]][2] if got and got[0] == "row" else None

    # -- what was replaced
    def older(self):
        """Every save a sync replaced can come back."""
        people, at = self.work(lambda note: self.people()), 0
        while (person := self.whose(people, at)) is not None:
            self.older_of(*person)
            if len(people) == 1:
                return
            at = people.index(*person)

    def whose(self, people, at=0):
        """(the person picked,), or None for back. No question for one."""
        if len(people) == 1:
            return (people[0],)
        got = self.screen.list("WHOSE SAVES?", [(p.name, "") for p in people], at, "A OPEN   B BACK")
        return (people[got[1]],) if got and got[0] == "row" else None

    def older_of(self, person):
        from sync_engine import Card, which
        at = 0
        while True:
            names = self.work(lambda note: {t: card.called(t) for card in [self.card(person)] for t in card.kept_titles()})
            titles = list(names)
            if not titles:
                self.screen.message("OLDER SAVES", "Nothing was replaced yet. When a sync replaces a save, the old one waits here.")
                return
            got = self.screen.list("OLDER SAVES", [(names[t], t.split("/")[0]) for t in titles],
                                   min(at, len(titles) - 1), "A OPEN   B BACK")
            if got is None:
                return
            at, title = got[1], titles[got[1]]
            copies = self.work(lambda note: self.card(person).copies(title))
            # Each goes back to the emulator that wrote it. The usual one isn't named.
            wrote = [which(Card.kept_suffix(name)) for name, _, _ in copies]
            got = self.screen.list(names[title], [(day(when), ("FROM HERE" if who == "here" else "FROM " + self.SERVER)
                                                   + (f", {core.upper()}" if core else ""))
                                                  for (_, when, who), core in zip(copies, wrote)], 0, "A USE THIS ONE   B BACK")
            if got is None or got[0] != "row":
                continue
            name, core = copies[got[1]][0], wrote[got[1]]
            if self.screen.confirm(names[title], f"Go back to the save of {day(copies[got[1]][1])}{core and f' ({core})'}? "
                                   "The one you have now is kept here too.", "GO BACK TO IT", "NO"):
                self.settled()
                self.work(lambda note: self.card(person).restore(title, name))
                self.screen.message(names[title], "Done. The next sync sends it on.")

    def worth(self, card, title):
        """Did the game that just ended change its save?"""
        from sync_engine import agreed
        if title.split("/")[0] in self.LEAVES:
            return False
        items = [card.look(card.item(t, suffix)) for t in card.entries(title) for suffix in card.slots(t)]
        return any(i.here and i.here != agreed(self.records(), i) for i in items)

    # -- the app
    def rows(self):
        """[(label, value, what to do)]"""
        after = self.state.get("after")
        return [(self.NOW, f"{self.state['waiting']} TO CHOOSE" if self.state.get("waiting")
                 else day(self.state["last"]) if self.state.get("last") else "", self.sync),
                (self.AFTER, "ON" if after else "OFF", lambda: self.remember(after=not after)),
                ("OLDER SAVES", "", self.older),
                (self.LEAVE, "", self.leave)]

    def typed(self, title, *fields):
        """Text for each (name, label, so far, "text" or "secret"), typed here
        or on the phone, whichever the person picked. None: back."""
        if self.state.get("phone"):
            return self.on_phone(self.TITLE, *((kind, name, label, *([old] if old else []))
                                               for name, label, old, kind in fields))
        got = {}
        for name, label, old, kind in fields:
            got[name] = self.screen.text(title or label.upper(), self.HINT if name == "address" else "", old, kind == "secret")
            if got[name] is None:
                return None
        return got

    def address(self):
        while True:
            pick = self.screen.list("CONNECT TO " + self.SERVER, [("TYPE THE ADDRESS HERE", ""), ("TYPE IT ON YOUR PHONE", "")],
                                    1 if self.state.get("phone") else 0)
            if pick is None:
                return None
            if pick[0] == "row":
                self.state["phone"] = pick[1] == 1
                got = self.typed(None, ("address", "Address of " + self.SERVER, self.state.get("origin", ""), "text"))
                if got and got["address"].strip():
                    return got["address"]

    def safe_enough(self, exposed):
        return not exposed or self.screen.confirm(
            "NOT ENCRYPTED", "This address is on the internet and has no https. Others on the way could read your sign-in.",
            "CONNECT ANYWAY", "BACK")

    def by_phone(self, begin, link, code, text):
        """Show a QR code until the phone said yes. begin() gives an object with
        wait and ends in seconds, and poll()."""
        def start(note):
            note("Asking for a code")
            sign = begin()
            sign.web.close()
            return sign
        sign = self.work(start)

        def until(note):
            from sync_web import Offline, ServerError
            end = time.monotonic() + sign.ends
            while time.monotonic() < end:
                time.sleep(sign.wait)
                try:
                    if got := sign.poll():
                        return got
                except Offline:
                    pass                # a phone and a server may both nap
                except ServerError as error:
                    if error.status >= 500:
                        continue
                    raise Trouble(f"{self.SERVER} said no to this handheld." if error.detail == "access_denied" else
                                  "That code is no longer valid. Try again.") from None
            raise Trouble("Nobody said yes in time. Try again.")
        return self.work(until, "qr", "SAY YES ON YOUR PHONE", link(sign), code(sign), text)

    def sign_in(self):
        """True once self.state holds a sign-in."""
        raise NotImplementedError

    def leave(self):
        raise NotImplementedError

    def main(self):
        at = 0
        while True:
            try:
                self.unfinished()
                if not self.state.get("token"):
                    if not self.sign_in():
                        return
                    self.remember(after=self.screen.confirm(
                        "AFTER A GAME", self.AFTER_ASK, "YES", "NO"))
                    at = 0
                    self.sync()
                    continue
                rows = self.rows()
                got = self.screen.list(self.TITLE, [r[:2] for r in rows], at)
                if got is None:
                    return
                if got[0] == "row":
                    at = got[1]
                    rows[at][2]()
            except Stopped:
                pass
            except Trouble as trouble:
                self.screen.message(self.TITLE, trouble)
            except OSError as error:        # this handheld's own card
                self.screen.message(self.TITLE, explain(error))
                return


def leases():
    """Every app has its lease before it starts, and no game can start beside it."""
    try:
        return {n for n in os.listdir(RUN) if n.startswith("content-runner-")}
    except FileNotFoundError:
        return set()


def handheld(home):
    """A name for this handheld that says nothing about it or its owner."""
    from sync_engine import put_aside, sync_dir, write_new
    path = home/"handheld"
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        data = b""
    if re.fullmatch(rb"birdos-[0-9a-f]{16}", data):
        return data.decode()
    put_aside(path, data)
    name = "birdos-" + secrets.token_hex(8)
    tmp = path.with_name(".handheld.new")
    write_new(tmp, name.encode())
    os.replace(tmp, path)
    sync_dir(home)
    return name


def start(app, program):
    """The menu's row. One of these at a time, also with the one after a game."""
    home = Path(os.environ["HOME"])
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    screen = Screen(program)
    try:
        with open(home/"lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            running = app(screen, home)
            running.own = leases()
            try:
                running.main()
            finally:
                screen.stop()       # let bird-ask leave while Wi-Fi is released
                running.offline()
    except Left:
        pass
    finally:
        screen.close()
    return 0


def in_background(app, title=None):
    """The hooks: one save after its game, or all of them when Wi-Fi is on for
    something else anyway. No screen, and nothing to answer."""
    home = Path(os.environ["HOME"])
    prefix = "/storage/roms/"
    running = app(None, home)
    if not (running.state.get("token") and running.state.get("after") and (title is None or title.startswith(prefix))):
        return 0
    from import_os_saves import plain_title
    from sync_engine import playing
    with open(home/"lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        end = time.monotonic() + SAVING
        while playing(RUN):
            if time.monotonic() > end:
                return 0
            time.sleep(0.5)
        try:
            card = running.card()
            card.finish()
            if title:
                title = plain_title(title.removeprefix(prefix))
                if title.split("/")[0] not in card.routes or not running.worth(card, title):
                    return 0        # Wi-Fi stays off when nothing changed
            running.titles = [title] if title else None
            try:
                if running.join():
                    running.before(lambda *a: None)
                    # Somebody else may be playing by now, so it is looked for with everyone.
                    result = running.compare(running.titles)
                    running.after(lambda *a: None)
                    if title is None:
                        running.remember(last=int(time.time()), waiting=len(result.asked))
                    elif result.asked:
                        running.remember(waiting=max(1, running.state.get("waiting") or 0))
                    print(f"sent {len(result.sent)}, received {len(result.fetched)}, to choose {len(result.asked)}, "
                          f"failed {len(result.failed)}")
            finally:
                running.offline()
        except Exception as error:
            print(explain(error))
    return 0
