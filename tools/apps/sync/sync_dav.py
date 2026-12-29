#!/usr/bin/env python3
"""A folder on the person's own cloud or NAS as a store: WebDAV (RFC 4918).

Saves lie there as plain files, birdOS/saves/GBA/Game.srm, so they can be
looked at, copied and put back without birdOS. Nextcloud gives the handheld a
password of its own after a yes on the phone (its Login flow v2).
"""
from base64 import b64encode
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlsplit
import xml.etree.ElementTree as xml

import import_os_saves as ios
from sync_engine import LARGEST, Moved, There, digest, md5, read_cache, texts, write_state
from sync_web import Http, Offline, ServerError, exposed, reach  # noqa: F401 (the app asks exposed)

TOP = "birdOS/saves"
NOT_DAV = (400, 403, 404, 405, 501)
NOWHERE = "there is no WebDAV at this address. Its full address may end in a folder"
PORTS = (5005, 8080)            # Synology's, and what most others use
ASK = b"""<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getetag/>\
<d:getcontentlength/><d:getlastmodified/></d:prop></d:propfind>"""


# ---- finding and signing in ----
def find(typed):
    """(address, "nextcloud" or "dav") without sending a name or a password."""
    def nextcloud(web):
        got = web.json("GET", "/status.php", limit=1 << 16)
        ios.check(got["installed"] and not got["maintenance"], "your cloud is being maintained")
        # ownCloud answers the same page but has no such sign-in.
        ios.check(int(got["versionstring"].split(".")[0]) >= 16 and "owncloud" not in got["productname"].lower(), "")
        return "nextcloud"

    def dav(web):
        try:
            web.ask("PROPFIND", "/", body=ASK, kind="application/xml", head={"Depth": "0"}, limit=1 << 20)
        except ServerError as error:
            if error.status != 401:
                raise
        return "dav"
    try:
        return reach(typed, "/status.php", nextcloud, "", PORTS)
    except (OSError, ValueError):
        pass
    try:
        return reach(typed, "/", dav, NOWHERE, PORTS)
    except ServerError as error:
        if error.status in NOT_DAV:
            raise ValueError(NOWHERE) from None
        raise


class SignIn:
    """Nextcloud: a link for the phone, then a password only for this handheld."""
    wait, ends = 2, 1200

    def __init__(self, origin):
        self.origin, self.web = origin, Http(origin)
        # The name of the app password is what the person later sees in their list.
        start = self.web.json("POST", "/index.php/login/v2", head={"User-Agent": "birdOS handheld"}, limit=1 << 16)
        self.secret, self.link = start["poll"]["token"], start["login"]
        ios.check(urlsplit(self.link).scheme in ("http", "https"), "not a link")

    def poll(self):
        try:
            got = json.loads(self.web.ask("POST", "/index.php/login/v2/poll", body=urlencode({"token": self.secret}).encode(),
                                          kind="application/x-www-form-urlencoded", limit=1 << 16))
        except ServerError as error:
            if error.status == 404:
                return None
            raise
        # /webdav is this person's own folder, whatever their name looks like.
        return {"base": self.origin + "/remote.php/webdav", "user": got["loginName"], "token": got["appPassword"],
                "kind": "nextcloud"}


def check(base, user, password):
    """Is this a folder we may write in?"""
    store = Dav(base, user, password, None)
    try:
        ios.check(store.list("", depth="0") is not None, "there is no such folder on the server")
        store.folders(TOP)
    except ServerError as error:
        if error.status == 401:
            raise ValueError("the name or the password is wrong") from None
        if error.status in NOT_DAV:
            raise ValueError(NOWHERE) from None
        raise
    finally:
        store.web.close()
    return {"base": base, "user": user, "token": password, "kind": "dav"}


# ---- the store ----
class Dav:
    def __init__(self, base, user, password, home):
        self.web = Http(base, basic=b64encode(f"{user}:{password}".encode()).decode())
        self.identity = f"{base}|{user}"
        self.path = home and home/"tags.json"
        self.made = set()
        known = read_cache(self.path, {}, lambda value: isinstance(value.get("tags", {}), dict) and all(
            texts(tag) and len(tag) == 2 for tag in value.get("tags", {}).values())) if home else {}
        # {path: [ETag, MD5]}. A server that gives no ETag is simply read again.
        self.tags = known.get("tags", {}) if known.get("server") == self.identity else {}

    def ask(self, method, path, body=None, head=None, limit=LARGEST, kind="application/octet-stream"):
        try:
            return self.web.ask(method, "/" + quote(path), body=body, head=head, limit=limit, kind=kind)
        except ServerError as error:
            if error.status == 507:
                raise ValueError("your cloud is full") from None
            if error.status == 423:
                raise ValueError("the file is locked on the server") from None
            raise

    def list(self, path, depth="1"):
        """{name: (ETag, size, date, is a folder)} without the folder itself,
        with depth 0 only itself. None when it isn't there. A folder's path
        ends in a slash, or Apache answers with a redirect."""
        try:
            data = self.ask("PROPFIND", path, ASK, {"Depth": depth}, 16 << 20, "application/xml")
        except ServerError as error:
            if error.status == 404:
                return None
            raise
        try:
            tree = xml.fromstring(data)
        except xml.ParseError:
            raise ValueError("the server sent something odd") from None
        out, own = {}, unquote(urlsplit(self.web.origin + "/" + quote(path)).path).strip("/")
        for entry in tree.iterfind("{DAV:}response"):
            at = unquote(urlsplit(entry.findtext("{DAV:}href", "")).path).strip("/")
            if depth == "1" and at == own:
                continue
            got = {}
            for part in entry.iterfind("{DAV:}propstat"):
                if " 200" in part.findtext("{DAV:}status", " 200"):
                    got.update((p.tag, p) for p in part.iterfind("{DAV:}prop/*"))
            text = lambda name: (got["{DAV:}" + name].text or "").strip() if "{DAV:}" + name in got else ""
            try:
                when = parsedate_to_datetime(text("getlastmodified")).timestamp()
            except (TypeError, ValueError):
                when = 0.0
            kind = got.get("{DAV:}resourcetype")
            size = text("getcontentlength")
            out[ios.nfc(at.rpartition("/")[2])] = (text("getetag"), int(size) if size.isdigit() else -1, when,
                                                  kind is not None and kind.find("{DAV:}collection") is not None)
        return out

    def digest(self, path, tag):
        """The MD5 of a file there. Read only when its ETag is a new one."""
        known = self.tags.get(path)
        if tag and known and known[0] == tag:
            return known[1]
        got = digest("." + path.rpartition(".")[2], self.ask("GET", path))
        # The tag that came with these bytes, not the listed one: somebody may
        # have written in between.
        if came := self.web.head.get("ETag"):
            self.tags[path] = [came, got]
        return got

    def there(self, path, facts, names, core):
        tag, size, when, _ = facts
        clock = path.rpartition(".")[0] + ".rtc"
        return There(path, self.digest(path, tag), when, core=core, size=size,
                     clock=clock if clock.rpartition("/")[2] in names else None)

    def attach(self, card, items, titles):
        if titles is None:
            folders = [n for n, f in (self.list(TOP + "/") or {}).items() if f[3] and n in card.routes]
        else:
            folders = {t.split("/")[0] for t in titles} & set(card.routes)
        for folder in sorted(folders):
            names = self.list(f"{TOP}/{folder}/") or {}
            for name, facts in sorted(names.items()):
                if facts[3] or name.startswith(".") or not 0 < facts[1] <= LARGEST:
                    continue
                found = card.save_of(folder, name)
                if not found or (titles is not None and found[0] not in titles):
                    continue
                if found not in items:
                    if not (item := card.seen(*found)):
                        continue
                    items[found] = item
                item = items[found]
                item.there = self.there(f"{TOP}/{folder}/{name}", facts, names, item.core)
        if self.path:
            write_state(self.path, {"server": self.identity, "tags": self.tags})
        for item in items.values():
            # Files there have no subfolders. Two games with one name have to
            # stay here, or one would get the save of the other.
            if card.alone(item):
                item.remote = item.there.key if item.there else f"{TOP}/{item.system}/{item.name}{item.suffix}"
        return [item for _, item in sorted(items.items())]

    def refresh(self, item):
        got = self.list(item.remote, "0")
        if got is None:
            item.there = None
            return
        (facts,) = got.values()
        names = [item.there.clock.rpartition("/")[2]] if item.there and item.there.clock else []
        item.there = self.there(item.remote, facts, names, item.core)

    def describe(self, item):
        return ""               # a file doesn't say who wrote it

    def have(self, there, digest):
        pass

    def get(self, there):
        return self.ask("GET", there.key)

    def get_clock(self, there):
        if not there.clock:
            return None
        try:
            return self.ask("GET", there.clock), there.when
        except ServerError as error:
            if error.status == 404:
                return None
            raise

    def folders(self, path):
        at = ""
        for part in path.split("/"):
            at = f"{at}/{part}".lstrip("/")
            if at in self.made:
                continue
            if self.list(at + "/", "0") is None:
                try:
                    self.ask("MKCOL", at + "/")
                except ServerError as error:
                    if error.status != 405:     # somebody else just made it
                        raise
            self.made.add(at)

    def write(self, path, data, when, before=lambda: None, new=False):
        """Whole or not at all: another name first, then a move. A server may
        keep the first half of an upload that was cut."""
        folder, _, name = path.rpartition("/")
        part = f"{folder}/.{name}.{md5(data)[:8]}.bird"  # Nextcloud refuses ".part"
        self.ask("PUT", part, data, {"X-OC-Mtime": str(int(when))} if when else None)
        try:
            before()
            self.ask("MOVE", part, head={"Destination": f"{self.web.origin}/{quote(path)}", "Overwrite": "F" if new else "T"})
        except (ServerError, Moved) as error:
            try:
                self.ask("DELETE", part)
            except (ServerError, Offline):
                pass
            if getattr(error, "status", 0) == 412:
                raise Moved from None
            raise

    def put(self, item, data, when, clock, over):
        seen = item.there and item.there.digest

        def unmoved():
            self.refresh(item)
            if seen != (item.there and item.there.digest):
                raise Moved
        self.folders(item.remote.rpartition("/")[0])
        if clock:
            self.write(item.remote.removesuffix(item.suffix) + item.clock, clock, when, unmoved)
        self.write(item.remote, data, when, unmoved, new=not item.there)

    def sign_out(self):
        """Nextcloud can end this handheld's password. Others have nothing to end."""
        if not self.web.origin.endswith("/remote.php/webdav"):
            return True
        web = Http(self.web.origin.removesuffix("/remote.php/webdav"), basic=self.web.basic)
        try:
            web.ask("DELETE", "/ocs/v2.php/core/apppassword", head={"OCS-APIRequest": "true"})
        except (ServerError, Offline):
            return False
        finally:
            web.close()
        return True
