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
from sync_engine import LARGEST, ONE_FILE, There, digest, md5, split_suffix, write_new, sync_dir
from sync_web import Http, Offline, ServerError

FOLDER = "birdos-saves"
NAME = "birdOS"                 # what a handheld calls itself to the others
RIVAL = re.compile(r"\.sync-conflict-\d{8}-\d{6}-[A-Z0-9]{7}")
IGNORE = ["(?d).bird*"]
UNREAD_THERE = "The copy of it can't be read, so it stays as it is."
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

    def settle(self, files, others=()):
        """Our settings, each start: nothing phones home but finding devices.
        `others`: the ids of the folders of devices with a layout of their own."""
        self.json("PATCH", "/rest/config/options", value={
            "urAccepted": -1, "crashReportingEnabled": False, "autoUpgradeIntervalH": 0, "startBrowser": False,
            "setLowPriority": False, "reconnectionIntervalS": 5, "progressUpdateIntervalS": -1})
        folders = {f["id"]: f for f in self.json("GET", "/rest/config/folders")}
        for other in set(folders) - {FOLDER, *others}:       # its first start makes one of its own
            self.json("DELETE", f"/rest/config/folders/{quote(other, safe='')}")
        if FOLDER not in folders:
            self.json("PUT", f"/rest/config/folders/{FOLDER}", value={
                "id": FOLDER, "label": "birdOS saves", "path": str(files), "type": "sendreceive", "fsWatcherEnabled": False,
                "rescanIntervalS": 0, "ignorePerms": True, "maxConflicts": -1, "minDiskFree": {"value": 0, "unit": ""}})
            self.json("PATCH", f"/rest/config/devices/{self.me()}", value={"name": NAME})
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

    def add(self, device, name="", share=True):
        """`share`: it takes our folder, as another handheld like this does."""
        self.json("PUT", f"/rest/config/devices/{device}", value={"deviceID": device, "name": name, "addresses": ["dynamic"]})
        if not share:
            return
        folder = self.json("GET", f"/rest/config/folders/{FOLDER}")
        if device not in [d["deviceID"] for d in folder["devices"]]:
            folder["devices"].append({"deviceID": device})
            self.json("PUT", f"/rest/config/folders/{FOLDER}", value=folder)

    def remove(self, device):
        self.json("DELETE", f"/rest/config/devices/{device}")

    # -- the folder where another system keeps its saves
    def offered(self):
        """[(folder's id, its name, device)] that accepted devices share and nobody took."""
        known = self.devices()
        return [(folder, by["label"] or folder, device)
                for folder, what in sorted((self.json("GET", "/rest/cluster/pending/folders") or {}).items())
                for device, by in sorted(what["offeredBy"].items())
                if folder != FOLDER and device in known and not by.get("receiveEncrypted") and not by.get("remoteEncrypted")]

    def take(self, folder, name, device, files, ignore):
        """`ignore` is there before Syncthing first looks, so nothing else ever arrives."""
        files.mkdir(parents=True, exist_ok=True)
        write_new(files/".stignore", "".join(line + "\n" for line in ignore).encode())
        self.json("PUT", f"/rest/config/folders/{quote(folder, safe='')}", value={
            "id": folder, "label": name, "path": str(files), "type": "sendreceive", "fsWatcherEnabled": False, "rescanIntervalS": 0,
            "ignorePerms": True, "maxConflicts": -1, "minDiskFree": {"value": 64, "unit": "MB"}, "paused": True,
            "devices": [{"deviceID": self.me()}, {"deviceID": device}]})

    def join(self, folder, device):
        about = self.json("GET", f"/rest/config/folders/{quote(folder, safe='')}")
        about["devices"].append({"deviceID": device})
        self.json("PUT", f"/rest/config/folders/{quote(folder, safe='')}", value=about)

    def drop(self, folder):
        self.json("DELETE", f"/rest/config/folders/{quote(folder, safe='')}")

    def mates(self):
        """{folder: [device]} without this handheld."""
        me = self.me()
        return {f["id"]: [d["deviceID"] for d in f["devices"] if d["deviceID"] != me] for f in self.json("GET", "/rest/config/folders")}

    def tree(self, folder):
        """([folder], [file]) of everything the other device has there, also what isn't copied here."""
        folders, files = [], []

        def down(nodes, top):
            for node in nodes or ():
                if node["type"] == "FILE_INFO_TYPE_DIRECTORY":
                    folders.append(top + node["name"])
                    down(node.get("children"), top + node["name"] + "/")
                else:
                    files.append(top + node["name"])
        down(self.json("GET", "/rest/db/browse", {"folder": folder}), "")
        return folders, files

    # -- a run
    def connected(self):
        return [k for k, v in self.json("GET", "/rest/system/connections")["connections"].items() if v["connected"]]

    def pause(self, paused, folders=(FOLDER,)):
        """While it is paused nothing changes under a comparison."""
        for folder in folders:
            self.json("PATCH", f"/rest/config/folders/{quote(folder, safe='')}", value={"paused": paused})

    def folder(self, folder=FOLDER):
        try:
            return self.json("GET", "/rest/db/status", {"folder": folder})
        except ServerError:
            return {}                       # starting, or just paused

    def shared(self, device, folder=FOLDER):
        """Has this device taken the folder, and how much of it is missing there."""
        try:
            got = self.json("GET", "/rest/db/completion", {"device": device, "folder": folder})
        except ServerError:
            return "unknown", 1
        return got.get("remoteState", "unknown"), got["needItems"] + got["needDeletes"]

    def pairs(self, folders):
        """[(folder, device)] of the devices that are there."""
        there, mates = self.connected(), self.mates()
        return [(f, d) for f in folders for d in mates.get(f, ()) if d in there]

    def bring(self, note, folders=(FOLDER,), patience=25):
        """Until what the other devices have is here. pairs() of those that are there."""
        self.pause(False, folders)
        note("Looking for your devices")
        start = time.monotonic()
        while not (there := self.pairs(folders)):
            if time.monotonic() - start > patience:
                return []
            time.sleep(0.2)
        # A device takes a moment to say what it has, and there is no word for
        # "that was all". So: nothing missing, and nothing new for a moment. What
        # comes later still is met again as a second version (Mirror.attach).
        start = since = time.monotonic()
        before = None
        while time.monotonic() - start < 120:
            each = [self.folder(f) for f in folders if f in {f for f, _ in there}]
            states = [self.shared(d, f)[0] for f, d in there]
            news = ([(n.get("sequence"), n.get("remoteSequence"), n.get("needTotalItems")) for n in each], states)
            if news != before or any(n.get("state") != "idle" or n.get("needTotalItems") for n in each) or \
                    (not {"valid", "notSharing"} & set(states) and time.monotonic() - start < 10):
                before, since = news, time.monotonic()
            if time.monotonic() - since > QUIET:
                break
            note("Getting what is new", *(sum(n.get(what) or 0 for n in each) >> 10 for what in ("inSyncBytes", "globalBytes")))
            time.sleep(0.15)
            there = self.pairs(folders) or there
        return there

    def pass_on(self, note, folders=(FOLDER,), patience=60):
        """Until every device that is there has what we have. False: not yet."""
        self.pause(False, folders)
        start = time.monotonic()
        for folder in folders:
            while time.monotonic() - start < patience:
                try:
                    self.json("POST", "/rest/db/scan", {"folder": folder})
                    break
                except ServerError:         # not awake yet after the pause
                    time.sleep(0.1)
        while time.monotonic() - start < patience:
            left = [n for state, n in (self.shared(d, f) for f, d in self.pairs(folders)) if state == "valid"]
            if all(self.folder(f).get("state") == "idle" for f in folders) and not any(left):
                return True
            note("Sending to your devices")
            time.sleep(0.15)
        return False


class Mirror:
    """The copy Syncthing works on, as a store."""

    def __init__(self, files, me):
        self.files, self.identity = Path(files), f"syncthing|{me}"

    def own(self, path):
        """Syncthing copies links as links. What one points to is no save, and nobody's place to write."""
        path = Path(path)
        relative = path.relative_to(self.files)
        ios.check(".." not in relative.parts, "outside the shared folder")
        # Check parents first, before even looking at their children.
        part = self.files
        ios.check(not part.is_symlink(), "a link instead of the shared folder")
        for name in relative.parts:
            part = part/name
            ios.check(not part.is_symlink(), "a link instead of a save")
        return path

    def look(self, path):
        info = self.own(path).stat()
        return digest(path.suffix, path.read_bytes()), info.st_mtime, info.st_size

    def there(self, path, core, rival=False):
        got, when, size = self.look(path)
        clock = path.with_suffix(".rtc")
        return There(str(path), got, when, core=core, size=size, rival=rival, clock=clock if not clock.is_symlink() and clock.is_file() else None)

    def versions(self, folder, stem, suffix):
        """What Syncthing put aside when two devices changed one file, newest last."""
        top = self.files/folder
        try:
            # Syncthing puts its mark before the last dot: Game.mgba.sync-conflict-….srm.
            names = [p for p in self.own(top).iterdir() if p.name.endswith(split_suffix(suffix)[1]) and RIVAL.sub("", p.name) == stem + suffix
                     and p.name != stem + suffix and not p.is_symlink() and p.is_file()]
        except FileNotFoundError:
            return []
        return sorted(names, key=lambda p: p.stat().st_mtime)

    def attach(self, card, items, titles):
        for top in sorted(self.files.iterdir()) if not self.files.is_symlink() and self.files.is_dir() else ():
            if top.is_symlink() or not top.is_dir() or top.name not in card.routes:
                continue
            for path in ios.walk(top):
                try:
                    if path.parent != top or not 0 < path.stat().st_size <= LARGEST:
                        continue
                except OSError:
                    continue
                found = card.save_of(top.name, ios.nfc(RIVAL.sub("", path.name)))
                if found and (titles is None or found[0] in titles) and found not in items:
                    if item := card.seen(*found):
                        items[found] = item
        for key, item in list(items.items()):
            if not card.alone(item):
                item.note = "Two games here have this name."
                continue
            item.remote = str(self.files/item.system/(item.name + item.suffix))
            try:
                self.refresh(item)
            except (OSError, ValueError) as error:
                if isinstance(error, OSError) and error.errno not in ONE_FILE:
                    raise
                # What is there can't be read, so it is neither taken nor written over.
                card.trouble[item.title] = UNREAD_THERE
                del items[key]
        return [item for _, item in sorted(items.items())]

    def refresh(self, item):
        path = self.own(item.remote)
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
        return self.own(there.key).read_bytes()

    def get_clock(self, there):
        if there.clock and self.own(there.clock).is_file():
            return there.clock.read_bytes(), there.clock.stat().st_mtime
        return None

    def write(self, path, data, when):
        self.own(path).parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(".bird-" + md5(path.name.encode())[:12])
        write_new(tmp, data, when)
        os.replace(tmp, path)
        sync_dir(path.parent)

    def have(self, there, digest):
        """The person took the other version: it becomes the one there."""
        if there.rival:
            path = self.own(there.key)
            self.write(path.with_name(RIVAL.sub("", path.name)), path.read_bytes(), path.stat().st_mtime)
            path.unlink()

    def put(self, item, data, when, clock, over):
        path = Path(item.remote)
        if clock:
            self.write(path.with_suffix(".rtc"), clock, when)
        self.write(path, data, when)
        if over and item.there and item.there.rival:
            self.own(item.there.key).unlink(missing_ok=True)    # the engine kept a copy
