#!/usr/bin/env python3
"""Syncthing: saves in step between a person's own devices, without a server.

Upstream's daemon runs only for the job. It never sees birdOS's own saves, only
a copy (sync_things.py), so nothing is replaced behind the person's back.
"""
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time

from sync_screen import App, Trouble, in_background, start  # noqa: F401 (bin/syncthing-* use two)

HERE = Path(os.environ.get("BIRD_APP") or Path(__file__).resolve().parents[1])
SHARED = "birdOS saves"


class Syncthing(App):
    TITLE = "SYNCTHING"
    SERVER = "YOUR DEVICES"
    ALONE = "TWO GAMES, ONE NAME"
    LEAVE = "FORGET ALL DEVICES"
    daemon = None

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
            env={**os.environ, "STGUIAPIKEY": api.key, "GOGC": "50", "GOMEMLIMIT": "64MiB", "GOMAXPROCS": "2"},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def ready(self, note):
        api = self.api()
        note("Starting Syncthing")
        end = time.monotonic() + 40             # the first start makes its keys
        while not api.alive():
            if time.monotonic() > end:
                raise Trouble("Syncthing didn't start. Try again.")
            time.sleep(0.1)
        api.settle(self.home/"files")
        return api

    def online(self):
        super().online()
        self.wake()

    def offline(self):
        if self.daemon:
            self.daemon.terminate()
            try:
                self.daemon.wait(10)
            except subprocess.TimeoutExpired:
                self.daemon.kill()
                self.daemon.wait()
            self.daemon = None
        super().offline()

    # -- a run
    def store(self):
        import sync_things
        return sync_things.Mirror(self.home/"files", self.state["me"])

    def before(self, note):
        self.wake()                             # after a game nobody did yet
        api = self.ready(note)
        there = api.bring(note)
        if not there:
            raise Trouble("None of your devices can be reached. Syncthing has to run there too.")
        states = [api.shared(d)[0] for d in there]
        if "valid" not in states:
            name = api.devices()[there[0]]
            if "notSharing" not in states:
                raise Trouble(f"{name} is busy or has the folder paused. Try again in a moment.")
            raise Trouble(f"{name} hasn't taken the folder yet. Accept \"{SHARED}\" in Syncthing there, then sync again.")
        api.pause(True)

    def after(self, note):
        if not self.api().pass_on(note):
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
                                                    ("LOOK AGAIN", "")], 0, "A CHOOSE   B BACK")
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
            self.work(lambda note: self.api().add(device, name))
            self.screen.message(name or device[:7], f"Added. Now accept the folder \"{SHARED}\" there, and say where it goes. "
                                "A second handheld like this does that by itself.")
            return True

    def devices(self):
        self.online()

        def look(note):
            api = self.ready(note)
            time.sleep(1)
            return api.devices(), api.connected()
        at = 0
        while True:
            known, there = self.work(look)
            order = sorted(known, key=lambda d: (d not in there, known[d].casefold()))
            got = self.screen.list("DEVICES", [(known[d], "HERE" if d in there else "AWAY") for d in order] + [("ADD A DEVICE", "")],
                                   min(at, len(order)), "A OPEN   B BACK")
            if got is None:
                return
            at = got[1]
            if got[0] != "row":
                continue
            if at == len(order):
                self.add()
            elif self.screen.confirm(known[order[at]], "Stop syncing with this device? Both keep their saves.", "STOP", "NO"):
                self.work(lambda note: self.api().remove(order[at]))

    def rows(self):
        rows = super().rows()
        return rows[:1] + [("DEVICES", "", self.devices)] + rows[1:]

    def leave(self):
        if not self.screen.confirm(self.LEAVE, "Your saves stay here and on every device. To sync again, add them again.", "FORGET", "NO"):
            return
        self.remember(token=None)
        self.offline()
        for name in ("daemon", "files"):
            shutil.rmtree(self.home/name, ignore_errors=True)
        (self.home/"agreed.json").unlink(missing_ok=True)
