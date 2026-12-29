#!/usr/bin/env python3
"""Syncthing: saves in step between a person's own devices, without a server.

Upstream's daemon runs only for the job. It never sees birdOS's own saves, only
a copy (sync_things.py), so nothing is replaced behind the person's back.

Handhelds like this one share one folder, laid out our way. A device that runs
another system shares its own folder of saves instead, and sync_layouts.py finds
its way in there. That is a "space": a folder, a layout and what was last agreed.
"""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time

from sync_screen import App, Stopped, Trouble, in_background, start  # noqa: F401 (bin/syncthing-* use two)

HERE = Path(os.environ.get("BIRD_APP") or Path(__file__).resolve().parents[1])
SHARED = "birdOS saves"
# What a person is asked when a folder doesn't show it: (the row, who does that, sync_layouts' name).
LAYOUTS = (("BY CONSOLE", "KNULLI, ROCKNIX", "console"), ("BY EMULATOR", "MUOS, RETROARCH", "core"),
           ("ALL IN ONE FOLDER", "", "flat"), ("LIKE MINUI", "", "minui"))
WORDS = {**{kind: row for row, _, kind in LAYOUTS}, "both": "BY CONSOLE, EMULATOR"}
SHARE_THERE = "In Syncthing there, share the folder where its games keep their saves with this handheld."


class Syncthing(App):
    TITLE = "SYNCTHING"
    SERVER = "YOUR DEVICES"
    ALONE = "NOT IN STEP"
    LEAVE = "FORGET ALL DEVICES"
    daemon = None
    usable = ()                     # the folders of this run

    # -- the daemon
    def api(self):
        import sync_things
        path = self.home/"key"
        if not path.exists():
            from sync_engine import write_new
            write_new(path, secrets.token_hex(24).encode(), mode=0o600)
        return sync_things.Api(self.home/"socket", path.read_text())

    def wake(self):
        api = self.api()
        if api.alive():
            return
        (self.home/"files").mkdir(exist_ok=True)
        (self.home/"socket").unlink(missing_ok=True)
        # Two are enough for a few hundred small files, and memory counts.
        self.daemon = subprocess.Popen(
            [str(HERE/"bin/syncthing"), "serve", f"--home={self.home/'daemon'}", f"--gui-address=unix://{self.home/'socket'}",
             "--no-browser", "--no-restart", "--no-port-probing", "--no-upgrade", "--log-level=ERROR"],
            env={**os.environ, "STGUIAPIKEY": api.key, "GOGC": "50", "GOMEMLIMIT": "64MiB", "GOMAXPROCS": "2",
                 # One process instead of two: the second only starts it again after a crash, and
                 # would leave it running, with its lock, when the first is killed (offline).
                 "STMONITORED": "yes"},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def ready(self, note):
        api = self.api()
        note("Starting Syncthing")
        end = time.monotonic() + 40             # the first start makes its keys
        while not api.alive():
            if time.monotonic() > end:
                raise Trouble("Syncthing didn't start. Try again.")
            time.sleep(0.1)
        api.settle(self.home/"files", [f for f, s in self.spaces().items() if s])
        return api

    def online(self):
        super().online()
        self.wake()

    def offline(self):
        if self.daemon:
            self.daemon.terminate()
            try:
                # Upstream may take 10 s for its good-bye. Its database survives without one.
                self.daemon.wait(3)
            except subprocess.TimeoutExpired:
                self.daemon.kill()
                self.daemon.wait()
            self.daemon = None
        super().offline()

    # -- the folders of devices that run another system
    def spaces(self):
        """{folder's id: {"device": id, "name", "layout": None until it is known, "top"}}, or None for one that isn't wanted."""
        from sync_engine import read_state
        return read_state(self.home/"with/spaces.json", {})

    def note_space(self, folder, about):
        from sync_engine import write_state
        write_state(self.home/"with/spaces.json", {**self.spaces(), folder: about})

    def forget_space(self, folder):
        from sync_engine import write_state
        write_state(self.home/"with/spaces.json", {f: s for f, s in self.spaces().items() if f != folder})
        shutil.rmtree(self.place(folder), ignore_errors=True)

    def place(self, folder):
        from sync_engine import md5
        return self.home/"with"/md5(folder.encode())[:16]

    def known(self):
        """The folders whose layout is known."""
        return [f for f, s in self.spaces().items() if s and s["layout"]]

    def look_around(self):
        """What other devices began to share, and what a layout is still missing for. Asks."""
        def look(note):
            api = self.ready(note)
            end = time.monotonic() + 8
            while True:
                got, mates, names = api.offered(), api.mates(), api.devices()
                waiting = set(names) - {d for ids in mates.values() for d in ids}
                # Only a device that shares nothing yet is worth a moment.
                if got or not waiting or time.monotonic() > end:
                    return got, mates, names
                note("Looking for your devices")
                time.sleep(0.3)
        got, mates, names = self.work(look)
        for folder, label, device in got:
            spaces = self.spaces()
            if folder in spaces and not spaces[folder]:
                continue
            if folder in mates:                 # one more device with a folder we have
                self.work(lambda note: self.api().join(folder, device))
                continue
            if folder not in spaces:
                if not self.screen.confirm(names[device], f"It shares \"{label}\". Do its games keep their saves there? "
                                           "Only save files are copied to this handheld.", "YES", "NO"):
                    self.note_space(folder, None)
                    continue
                self.note_space(folder, {"device": device, "name": names[device], "layout": None, "top": ""})
            self.work(lambda note: self.take(folder, label, device))
        for folder, space in self.spaces().items():
            if space and not space["layout"]:
                self.recognize(folder, space)

    def take(self, folder, label, device):
        from sync_layouts import IGNORE
        self.api().take(folder, label, device, self.place(folder)/"files", IGNORE)

    def recognize(self, folder, space, ask=False):
        """How this device lays out its saves: from what is there, else from the person."""
        from sync_layouts import Layout, chosen, recognize

        def look(note):
            import import_os_saves as ios
            api, files = self.ready(note), self.place(folder)/"files"
            if not api.bring(note, [folder], patience=8):
                return None
            folders, names = api.tree(folder)
            api.pause(True, [folder])
            saves = [p.relative_to(files).as_posix() for p in ios.walk(files)]
            return recognize(ios.load_index(), saves, folders, sorted(set(names) - set(saves))), folders
        got = self.work(look)
        if not got:                             # it isn't there: next time
            if ask:
                self.screen.message(space["name"], "This device can't be reached now.")
            return
        layout, folders = got
        if ask or not layout:
            pick = self.screen.list(f"HOW ARE SAVES KEPT ON {space['name'].upper()}?", [row[:2] for row in LAYOUTS],
                                    next((n for n, row in enumerate(LAYOUTS) if layout and row[2] == layout.kind), 0),
                                    "A SELECT   B LATER")
            if not pick or pick[0] != "row":
                return
            kind = LAYOUTS[pick[1]][2]
            if not layout or layout.kind != kind:
                layout = chosen(kind, folders)
        assert isinstance(layout, Layout)
        self.note_space(folder, {**space, "layout": layout.kind, "top": layout.top})

    # -- a run
    def sync(self, titles=None):
        self.settled()
        self.online()
        self.look_around()
        return super().sync(titles)

    def sync_in(self, folder):
        """This handheld and one folder."""
        import sync_things
        from sync_engine import Sync
        if folder == sync_things.FOLDER:
            return Sync(self.card(), sync_things.Mirror(self.home/"files", self.state["me"]), self.home)
        from sync_layouts import Layout, Theirs
        space, place = self.spaces()[folder], self.place(folder)
        return Sync(self.card(), Theirs(place/"files", self.state["me"], folder, Layout(space["layout"], space["top"]), space["name"],
                                        place, *self.trees[folder]), place)

    def sync_for(self, item):
        return self.sync_in(item.space)

    def compare(self, titles, note=lambda *a: None):
        from sync_engine import Result
        whole, seen = Result(), set()

        def run(folder, titles):
            part = self.one(self.sync_in(folder), titles, note, Result())
            for name in ("sent", "fetched", "asked", "failed", "left"):
                for one in getattr(part, name):
                    item, why = one if name == "failed" else (one, one.note)
                    item.space = folder
                    # A game counts once, however many devices got it. A question is each device's own.
                    key = name, item.title, item.suffix, folder if name == "asked" else why if name in ("failed", "left") else ""
                    if key not in seen:
                        seen.add(key)
                        getattr(whole, name).append(one)
            return part
        for n, folder in enumerate(self.usable):
            part = run(folder, titles)
            whole.same = max(whole.same, part.same)
            # What came from this one goes on to those before it.
            if part.fetched:
                for before in self.usable[:n]:
                    run(before, sorted({i.title for i in part.fetched}))
        return whole

    def worth(self, card, title):
        from sync_engine import agreed, read_state
        records = [self.home] if self.state.get("mirror", True) else []
        records += [self.place(f) for f in self.known()]
        items = [card.look(card.item(t, suffix)) for t in card.entries(title) for suffix in card.slots(t)]
        return any(i.here and i.here != agreed(at, i) and f"{i.title}|{i.suffix}" not in read_state(at/"places.json", {}).get("left", ())
                   for at in records for i in items)

    def before(self, note):
        from sync_things import FOLDER
        self.wake()                             # after a game nobody did yet
        api = self.ready(note)
        names, mates = api.devices(), api.mates()
        folders = [f for f in (FOLDER, *self.known()) if mates.get(f)]
        if not folders:
            raise Trouble(f"{next(iter(names.values()), 'Your device')} shares no folder of saves yet. {SHARE_THERE}")
        there = api.bring(note, folders)
        if not there:
            raise Trouble("None of your devices can be reached. Syncthing has to run there too.")
        states = [api.shared(device, folder)[0] for folder, device in there]
        self.usable = [f for f in folders if any(f == g and state == "valid" for (g, _), state in zip(there, states))]
        if not self.usable:
            folder, device = there[0]
            name = names[device]
            if "notSharing" not in states:
                raise Trouble(f"{name} is busy or has the folder paused. Try again in a moment.")
            if folder != FOLDER:
                raise Trouble(f"{name} no longer shares its folder of saves. {SHARE_THERE}")
            raise Trouble(f"{name} hasn't taken the folder yet. Accept \"{SHARED}\" in Syncthing there, then sync again.")
        self.trees = {f: api.tree(f) for f in self.usable if f != FOLDER}
        api.pause(True, folders)

    def after(self, note):
        if not self.api().pass_on(note, self.usable):
            return "Not everything has arrived on your other devices yet. The next sync goes on with it."
        return None

    # -- devices
    def sign_in(self):
        got = self.screen.list("SYNCTHING", [("ADD A DEVICE", "")])
        if got is None:
            return False
        if not self.add():
            return self.sign_in()
        self.remember(token=True, last=0, waiting=0)
        return True

    def add(self):
        """True once another device is in."""
        self.online()

        def look(note):
            api = self.ready(note)
            return api.me(), api.nearby()
        me, near = self.work(look)
        self.remember(me=me)
        while True:
            got = self.screen.list("ADD A DEVICE", [("SHOW MY CODE", me[:7]), *((f"NEARBY: {d[:7]}", "") for d in near),
                                                    ("LOOK AGAIN", "")], 0, "A SELECT   B BACK")
            if got is None:
                return False
            if got[0] != "row":
                continue
            if got[1] == 0:
                def wait(note):
                    while not (asking := self.api().asking()):
                        time.sleep(0.5)
                    return next(iter(asking.items()))
                device, name = self.work(wait, "qr", "ADD THIS HANDHELD", me, me[:7],
                                         "In Syncthing on the other device, add this one: scan it, or pick birdOS from those nearby. Then say yes here.")
                if not self.screen.confirm(name, f"This device wants in. Its code starts with {device[:7]}. Is it yours?", "YES", "NO"):
                    continue
            elif got[1] <= len(near):
                device, name = near[got[1] - 1], ""
                if not self.screen.confirm(device[:7], "Is this the start of the code on the other device? Then say yes there too.", "YES", "NO"):
                    continue
            else:
                near = self.work(lambda note: self.api().nearby())
                continue
            from sync_things import NAME
            like_this = name == NAME
            if not like_this:
                pick = self.screen.list(name or device[:7], [("IT ONLY KEEPS A COPY", ""), ("GAMES ARE PLAYED ON IT", ""),
                                                             ("IT IS A HANDHELD LIKE THIS", "")], 1, "A SELECT   B BACK")
                if not pick or pick[0] != "row":
                    continue
                if pick[1] == 1:
                    self.work(lambda note: self.api().add(device, name, share=False))
                    if not self.state.get("token"):
                        self.remember(mirror=False)         # nobody shares our own folder yet
                    self.screen.message(name or device[:7], f"Added. {SHARE_THERE}")
                    try:
                        self.work(lambda note: self.wait_for_folder(device), "progress", "SYNCTHING", "Waiting for its folder", 0, 0)
                        self.look_around()
                    except Stopped:
                        pass                    # the next sync looks again
                    return True
                like_this = pick[1] == 2
            self.work(lambda note: self.api().add(device, name))
            self.remember(mirror=True)
            self.screen.message(name or device[:7], "Added. If it doesn't sync by itself, say yes there too." if like_this else
                                f"Added. Now accept the folder \"{SHARED}\" there, and say where it goes.")
            return True

    def wait_for_folder(self, device):
        while device not in [d for _, _, d in self.api().offered()]:
            time.sleep(0.5)

    def devices(self):
        self.online()

        def look(note):
            api = self.ready(note)
            time.sleep(1)
            return api.devices(), api.connected(), api.mates()
        at = 0
        while True:
            known, there, mates = self.work(look)
            shares = {d: [f for f, ids in mates.items() if d in ids] for d in known}
            order = sorted(known, key=lambda d: (d not in there, known[d].casefold()))
            got = self.screen.list("DEVICES", [(known[d], "NO FOLDER YET" if not shares[d] else "HERE" if d in there else "AWAY")
                                               for d in order] + [("ADD A DEVICE", "")],
                                   min(at, len(order)), "A OPEN   B BACK")
            if got is None:
                return
            at = got[1]
            if got[0] != "row":
                continue
            if at == len(order):
                self.add()
            else:
                self.device(order[at], known[order[at]], shares[order[at]])

    def device(self, device, name, shares):
        spaces = self.spaces()
        own = [f for f in shares if spaces.get(f)]
        if own or not shares:
            rows = [("ITS SAVES", WORDS.get(spaces[f]["layout"], "NOT KNOWN YET")) for f in own] or [("ITS FOLDER", "NOT SHARED YET")]
            got = self.screen.list(name, [*rows, ("STOP SYNCING", "")], 0, "A CHANGE   B BACK")
            if not got or got[0] != "row":
                return
            if got[1] < len(rows):
                if own:
                    self.recognize(own[got[1]], spaces[own[got[1]]], ask=True)
                else:
                    self.screen.message(name, SHARE_THERE)
                    self.look_around()
                return
        if self.screen.confirm(name, "Stop syncing with this device? Both keep their saves.", "STOP", "NO"):
            def job(note):
                from sync_things import FOLDER
                api = self.api()
                api.remove(device)
                mates = api.mates()
                gone = [f for f in own if not mates.get(f)]
                for folder in gone:
                    api.drop(folder)
                return gone, bool(mates.get(FOLDER))
            gone, mirror = self.work(job)
            for folder in gone:
                self.forget_space(folder)
            self.remember(mirror=mirror)

    def rows(self):
        rows = super().rows()
        return rows[:1] + [("DEVICES", "", self.devices)] + rows[1:]

    def leave(self):
        if not self.screen.confirm(self.LEAVE, "Your saves stay here and on every device. To sync again, add them again.", "FORGET", "NO"):
            return
        self.remember(token=None)
        self.offline()
        for name in ("daemon", "files", "with"):
            shutil.rmtree(self.home/name, ignore_errors=True)
        (self.home/"agreed.json").unlink(missing_ok=True)
