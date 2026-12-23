#!/usr/bin/env python3
"""Syncthing as a store: a folder of plain save files that upstream's daemon
keeps the same on the person's devices, and the few words we speak with it.

Syncthing never sees birdOS's own saves. It would replace them by date, also
beside a game. It works on a copy, saves/GBA/Game.srm, and the rules every way
to sync shares (sync_engine.py) stand between the two. The copy is on ext4,
where a file is replaced in one step.
"""
import json
import os
from pathlib import Path
import re
import socket
import time
from urllib.parse import quote

import import_os_saves as ios
from sync_engine import LARGEST, There, digest, md5, suffix_of, write_new, sync_dir
from sync_web import Http, Offline, ServerError

FOLDER = "birdos-saves"
RIVAL = re.compile(r"\.sync-conflict-\d{8}-\d{6}-[A-Z0-9]{7}")
IGNORE = ["(?d).bird*"]
QUIET = 1.5                     # seconds without news before a comparison


class Api(Http):
    """The daemon's REST interface, on a socket only we can open."""

    def __init__(self, path, key):
        super().__init__("http://syncthing")
        self.path, self.key = str(path), key

    def open(self):
        super().open()
        self.link.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.link.sock.settimeout(self.timeout)
        self.link.sock.connect(self.path)

    def sign(self):
        return {"X-API-Key": self.key}

    def ask(self, method, path, *rest, **more):
        # The daemon hangs up while a person thinks about a question. A new
        # connection costs nothing here, and a change is never sent twice.
        if method != "GET":
            self.close()
        return super().ask(method, path, *rest, **more)

    def alive(self):
        try:
            return self.json("GET", "/rest/system/ping") == {"ping": "pong"}
        except (OSError, ServerError):
            return False

    # -- setting up
    def me(self):
        return self.json("GET", "/rest/system/status")["myID"]

    def settle(self, files):
        """Our settings, each start: nothing phones home but finding devices."""
        self.json("PATCH", "/rest/config/options", value={
            "urAccepted": -1, "crashReportingEnabled": False, "autoUpgradeIntervalH": 0, "startBrowser": False,
            "setLowPriority": False, "reconnectionIntervalS": 5, "progressUpdateIntervalS": -1})
        folders = {f["id"]: f for f in self.json("GET", "/rest/config/folders")}
        for other in set(folders) - {FOLDER}:       # its first start makes one of its own
            self.json("DELETE", f"/rest/config/folders/{quote(other, safe='')}")
        if FOLDER not in folders:
            self.json("PUT", f"/rest/config/folders/{FOLDER}", value={
                "id": FOLDER, "label": "birdOS saves", "path": str(files), "type": "sendreceive", "fsWatcherEnabled": False,
                "rescanIntervalS": 0, "ignorePerms": True, "maxConflicts": -1, "minDiskFree": {"value": 0, "unit": ""}})
            self.json("PATCH", f"/rest/config/devices/{self.me()}", value={"name": "birdOS"})
            self.json("POST", "/rest/db/ignores", {"folder": FOLDER}, {"ignore": IGNORE})

    def devices(self):
        """{id: name} without this handheld."""
        me = self.me()
        return {d["deviceID"]: d["name"] or d["deviceID"][:7] for d in self.json("GET", "/rest/config/devices") if d["deviceID"] != me}

    def asking(self):
        """{id: name} of devices that added this handheld and wait for a yes."""
        return {k: v.get("name") or k[:7] for k, v in (self.json("GET", "/rest/cluster/pending/devices") or {}).items()}

    def nearby(self):
        """Ids of devices on this network that are neither here nor asking."""
        known = {*self.devices(), *self.asking(), self.me()}
        return sorted(set(self.json("GET", "/rest/system/discovery") or {}) - known)

    def add(self, device, name=""):
        self.json("PUT", f"/rest/config/devices/{device}", value={"deviceID": device, "name": name, "addresses": ["dynamic"]})
        folder = self.json("GET", f"/rest/config/folders/{FOLDER}")
        if device not in [d["deviceID"] for d in folder["devices"]]:
            folder["devices"].append({"deviceID": device})
            self.json("PUT", f"/rest/config/folders/{FOLDER}", value=folder)

    def remove(self, device):
        self.json("DELETE", f"/rest/config/devices/{device}")

    # -- a run
    def connected(self):
        return [k for k, v in self.json("GET", "/rest/system/connections")["connections"].items() if v["connected"]]

    def pause(self, paused):
        """While it is paused nothing changes under a comparison."""
        self.json("PATCH", f"/rest/config/folders/{FOLDER}", value={"paused": paused})

    def folder(self):
        try:
            return self.json("GET", "/rest/db/status", {"folder": FOLDER})
        except ServerError:
            return {}                       # starting, or just paused

    def shared(self, device):
        """Has this device taken the folder, and how much of it is missing there."""
        try:
            got = self.json("GET", "/rest/db/completion", {"device": device, "folder": FOLDER})
        except ServerError:
            return "unknown", 1
        return got.get("remoteState", "unknown"), got["needItems"] + got["needDeletes"]

    def bring(self, note, patience=25):
        """Until what the other devices have is here. The devices that are there."""
        self.pause(False)
        note("Looking for your devices")
        start = time.monotonic()
        while not (there := self.connected()):
            if time.monotonic() - start > patience:
                return []
            time.sleep(0.2)
        # A device takes a moment to say what it has, and there is no word for
        # "that was all". So: nothing missing, and nothing new for a moment. What
        # comes later still is met again as a second version (Mirror.attach).
        start = since = time.monotonic()
        before = None
        while time.monotonic() - start < 120:
            now = self.folder()
            states = [self.shared(d)[0] for d in there]
            news = (now.get("sequence"), now.get("remoteSequence"), now.get("needTotalItems"), states)
            if news != before or now.get("state") != "idle" or now.get("needTotalItems") or \
                    ("valid" not in states and "notSharing" not in states and time.monotonic() - start < 10):
                before, since = news, time.monotonic()
            if time.monotonic() - since > QUIET:
                break
            note("Getting what is new", (now.get("inSyncBytes") or 0) >> 10, (now.get("globalBytes") or 0) >> 10)
            time.sleep(0.15)
            there = self.connected() or there
        return there

    def pass_on(self, note, patience=60):
        """Until every device that is there has what we have. False: not yet."""
        self.pause(False)
        start = time.monotonic()
        while time.monotonic() - start < patience:
            try:
                self.json("POST", "/rest/db/scan", {"folder": FOLDER})
                break
            except ServerError:             # not awake yet after the pause
                time.sleep(0.1)
        while time.monotonic() - start < patience:
            left = [n for state, n in map(self.shared, self.connected()) if state == "valid"]
            if self.folder().get("state") == "idle" and not any(left):
                return True
            note("Sending to your devices")
            time.sleep(0.15)
        return False


class Mirror:
    """The copy Syncthing works on, as a store."""

    def __init__(self, files, me):
        self.files, self.identity = Path(files), f"syncthing|{me}"

    def look(self, path):
        info = path.stat()
        return digest(path.suffix, path.read_bytes()), info.st_mtime, info.st_size

    def there(self, path, core, rival=False):
        got, when, size = self.look(path)
        clock = path.with_suffix(".rtc")
        return There(str(path), got, when, core=core, size=size, rival=rival, clock=clock if clock.is_file() else None)

    def versions(self, folder, stem, suffix):
        """What Syncthing put aside when two devices changed one file, newest last."""
        top = self.files/folder
        try:
            names = [p for p in top.iterdir() if p.name.endswith(suffix) and RIVAL.sub("", p.name) == stem + suffix
                     and p.name != stem + suffix and p.is_file()]
        except FileNotFoundError:
            return []
        return sorted(names, key=lambda p: p.stat().st_mtime)

    def attach(self, card, items, titles):
        for top in sorted(self.files.iterdir()) if self.files.is_dir() else ():
            if not top.is_dir() or top.name not in card.routes:
                continue
            for path in ios.walk(top):
                suffix = suffix_of(top.name, path.name)
                if path.parent != top or not suffix or not 0 < path.stat().st_size <= LARGEST:
                    continue
                stem = RIVAL.sub("", path.name).removesuffix(suffix)
                title = card.entry(top.name, ios.nfc(stem))
                if title and (titles is None or title in titles) and (title, suffix) not in items:
                    items[title, suffix] = card.look(card.item(title, suffix))
        for item in items.values():
            if card.entry(item.system, item.name) != item.title:
                continue
            item.remote = str(self.files/item.system/(item.name + item.suffix))
            self.refresh(item)
        return [item for _, item in sorted(items.items())]

    def refresh(self, item):
        path = Path(item.remote)
        item.there = self.there(path, item.core) if path.is_file() else None
        # The other version of a file both changed. Once the main one is settled
        # the person sees it too, unless it is what this handheld has anyway.
        if item.there is None or item.there.digest == item.here:
            for other in reversed(self.versions(item.system, item.name, item.suffix)):
                if (version := self.there(other, item.core, rival=True)).digest != item.here:
                    item.there = version
                    return

    def describe(self, item):
        return "OTHER VERSION" if item.there.rival else ""

    def get(self, there):
        return Path(there.key).read_bytes()

    def get_clock(self, there):
        if there.clock and there.clock.is_file():
            return there.clock.read_bytes(), there.clock.stat().st_mtime
        return None

    def write(self, path, data, when):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(".bird-" + md5(path.name.encode())[:12])
        write_new(tmp, data, when)
        os.replace(tmp, path)
        sync_dir(path.parent)

    def have(self, there, digest):
        """The person took the other version: it becomes the one there."""
        if there.rival:
            path = Path(there.key)
            self.write(path.with_name(RIVAL.sub("", path.name)), path.read_bytes(), path.stat().st_mtime)
            path.unlink()

    def put(self, item, data, when, clock, over):
        path = Path(item.remote)
        if clock:
            self.write(path.with_suffix(".rtc"), clock, when)
        self.write(path, data, when)
        if over and item.there and item.there.rival:
            Path(item.there.key).unlink(missing_ok=True)    # the engine kept a copy
