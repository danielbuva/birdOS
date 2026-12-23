#!/usr/bin/env python3
"""RomM as a store for the sync engine: sign in, find games, move saves.

Talks RomM's own web API (docs.romm.app, written against 5.5.2). Nothing of
RomM is copied: it is AGPL-3.0. The slot name and the way a handheld signs in
follow Grout (MIT, rommapp/grout), so both see the same saves.
"""
from datetime import datetime, timezone
import hashlib
import http.client
import ipaddress
import json
import os
import shutil
import socket
import ssl
from urllib.parse import quote, urlencode, urlsplit

import import_os_saves as ios
from sync_engine import KEEP, LARGEST, MAIN, Moved, There, md5, read_state, sync_dir, write_new, write_state

SLOT = "autosave"           # what Grout and Argosy use for a game's own save
CLOCK_SLOT = "birdos-clock" # apart, so no other client takes a clock for a save
SCOPES = ["me.read", "platforms.read", "roms.read", "assets.read", "assets.write",
          "devices.read", "devices.write"]
AGENT = "birdOS-sync/1"
PAGE = 250
ROOM = 64 << 20             # left free on the card after a download
CHUNK = 256 << 10
PACKED = (".zip", ".7z", ".rar", ".tar", ".gz", ".bz2")
DISCS = (".cue", ".chd", ".gdi", ".cdi", ".iso", ".pbp", ".cso")
# RomM's and IGDB's names for a system, where bird-library-index has no alias.
FOLDERS = {
    "sfam": "SNES", "atari-2600": "A2600", "dc": "DREAMCAST", "sega32": "32X", "acpc": "CPC",
    "game-gear": "GG", "g-and-w": "GW", "neo-geo-cd": "NEOCD", "neo-geo-pocket": "NGP",
    "neo-geo-pocket-color": "NGP", "neogeoaes": "NEOGEO", "neogeomvs": "NEOGEO", "turbografx-cd": "PCECD",
    "turbografx16--1": "PCE", "wonderswan-color": "WS", "zxs": "ZXS", "pokemon-mini": "POKEMINI",
    "sega-master-system": "MS", "genesis-slash-megadrive": "MD", "sega-cd": "SEGACD",
}
ARCADE = ("FBNEO", "MAME", "CPS1", "CPS2", "CPS3", "NEOGEO")


class ServerError(ValueError):
    """The server answered, but not with what was asked."""

    def __init__(self, status, detail=""):
        super().__init__({401: "sign in again", 403: "the server doesn't allow this",
                          404: "no longer on the server"}.get(status, f"the server said {status}"))
        self.status, self.detail = status, detail


class Offline(OSError):
    """No answer. What was finished before stays finished."""


def file_name(name):
    """A name from the server as the card can hold it."""
    out = "".join("_" if ord(c) < 32 or c in '<>:"/\\|?*' else c for c in ios.nfc(name)).rstrip(" .")
    ios.check(out and not out.startswith(".") and len(out.encode()) <= 240, "unusable file name")
    return out


def stamp(text):
    if not text:
        return 0.0
    when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()


class Http:
    """One connection, kept open. Never follows a redirect, so a token can
    only reach the address the person entered."""

    def __init__(self, origin, token=None, timeout=20):
        self.origin, self.token, self.timeout = origin.rstrip("/"), token, timeout
        self.at = urlsplit(self.origin)
        self.link = None

    def open(self):
        kind = http.client.HTTPSConnection if self.at.scheme == "https" else http.client.HTTPConnection
        extra = {"context": ssl.create_default_context()} if self.at.scheme == "https" else {}
        self.link = kind(self.at.hostname, self.at.port, timeout=self.timeout, **extra)

    def close(self):
        if self.link:
            self.link.close()
        self.link = None

    def stream(self, path, start=0):
        """(where it really starts, chunks) of a big file. The rest of one when
        the server can do that, else all of it again."""
        self.close()
        self.open()
        head = {"User-Agent": AGENT, "Authorization": "Bearer " + self.token}
        if start:
            head["Range"] = f"bytes={start}-"
        try:
            self.link.request("GET", self.at.path + path, headers=head)
            answer = self.link.getresponse()
        except ssl.SSLCertVerificationError:
            raise
        except (OSError, http.client.HTTPException) as error:
            raise Offline(type(error).__name__) from None
        if answer.status not in (200, 206):
            self.close()
            raise ServerError(answer.status)
        if answer.status == 206:
            ios.check((answer.getheader("Content-Range") or "").startswith(f"bytes {start}-"), "the server sent another part")
        elif start:
            start = 0

        def chunks():
            try:
                while data := answer.read(CHUNK):
                    yield data
            except (OSError, http.client.HTTPException) as error:
                raise Offline(type(error).__name__) from None
            finally:
                self.close()
        return start, chunks()

    def ask(self, method, path, query=None, body=None, kind="application/json", limit=64 << 20, sign=True):
        target = self.at.path + path + ("?" + urlencode(query, doseq=True) if query else "")
        head = {"User-Agent": AGENT, "Accept": "*/*"}
        if self.token and sign:
            head["Authorization"] = "Bearer " + self.token
        if body is not None:
            head["Content-Type"] = kind
        for again in (True, False):
            fresh = self.link is None
            try:
                if fresh:
                    self.open()
                self.link.request(method, target, body, head)
                answer = self.link.getresponse()
                size = answer.getheader("Content-Length")
                if size and int(size) > limit:
                    self.close()
                    raise ServerError(answer.status, "too big")
                data = answer.read(limit + 1)
                break
            except ssl.SSLCertVerificationError:
                self.close()
                raise
            except (OSError, http.client.HTTPException) as error:
                self.close()
                # A server may close an idle connection. Only a request that
                # changes nothing is safe to send twice.
                if fresh or not again or method != "GET":
                    raise Offline(str(error) or type(error).__name__) from None
        if len(data) > limit:
            self.close()
            raise ServerError(answer.status, "too big")
        if answer.getheader("Connection", "").lower() == "close":
            self.close()
        if not 200 <= answer.status < 300:
            try:
                detail = json.loads(data).get("detail", "")
            except (ValueError, AttributeError):
                detail = ""
            error = ServerError(answer.status, detail)
            error.where = answer.getheader("Location")
            raise error
        return data

    def json(self, method, path, query=None, value=None, **more):
        body = None if value is None else json.dumps(value).encode()
        try:
            return json.loads(self.ask(method, path, query, body, **more) or b"null")
        except UnicodeDecodeError:
            raise ServerError(200, "not JSON") from None


# ---- finding the server and signing in ----
def candidates(typed):
    """What a person types, as addresses to try. The encrypted one first."""
    text = typed.strip().rstrip("/")
    if "://" not in text:
        text = "//" + text
    parts = urlsplit(text)
    ios.check(parts.hostname and not parts.username and parts.scheme in ("", "http", "https"), "not an address")
    rest = parts.netloc + parts.path
    if parts.scheme:
        return [f"{parts.scheme}://{rest}"]
    out = [f"https://{rest}", f"http://{rest}"]
    if parts.port is None and not parts.path:
        out.append(f"http://{rest}:8080")
    return out


def version(text):
    try:
        return tuple(int(n) for n in text.split("-")[0].split(".")[:2])
    except ValueError:
        return (0, 0)


def find_server(typed, timeout=6):
    """(address, version) of the RomM there. Raises Offline or ServerError."""
    trouble = None
    tries = candidates(typed)
    for origin in tries:
        web = Http(origin, timeout=timeout)
        try:
            beat = web.json("GET", "/api/heartbeat", limit=1 << 20)
            return origin, version(beat["SYSTEM"]["VERSION"])
        except ServerError as error:
            # The usual one: http that sends everybody to https.
            where = getattr(error, "where", None) or ""
            if error.status in (301, 302, 307, 308) and where.endswith("/api/heartbeat") \
                    and urlsplit(where).hostname == web.at.hostname and len(tries) < 8:
                tries.append(where.removesuffix("/api/heartbeat"))
            trouble = trouble or error
        except (OSError, ValueError, KeyError, TypeError) as error:
            trouble = trouble if isinstance(trouble, ssl.SSLError) else error
        finally:
            web.close()
    if isinstance(trouble, (OSError, ServerError)):
        raise trouble
    raise ServerError(200, "not RomM")


def exposed(origin):
    """True when saves and the sign-in would cross the internet unencrypted."""
    at = urlsplit(origin)
    if at.scheme == "https":
        return False
    for *_, address in socket.getaddrinfo(at.hostname, None):
        ip = ipaddress.ip_address(address[0].split("%")[0])
        # 100.64/10 is what Tailscale hands out, and that is encrypted.
        if ip.is_global or not (ip.is_private or ip.is_loopback or ip.is_link_local
                                or ip in ipaddress.ip_network("100.64.0.0/10")):
            return True
    return False


class SignIn:
    """A code on our screen, a yes on the person's phone (RomM 5)."""

    def __init__(self, origin, handheld):
        self.web = Http(origin)
        start = self.web.json("POST", "/api/auth/device/init", value={
            "client_device_identifier": handheld, "name": "birdOS handheld", "client": "birdos",
            "platform": "RG34XX-SP", "requested_scopes": SCOPES}, limit=1 << 16)
        self.secret, self.wait, self.ends = start["device_code"], start["interval"], start["expires_in"]
        code = start["user_code"]
        self.code = f"{code[:4]}-{code[4:]}"
        self.link = origin + start["verification_path_complete"]

    def poll(self):
        """None while waiting, a dict once allowed. ServerError when refused."""
        try:
            got = self.web.json("POST", "/api/auth/device/token", value={"device_code": self.secret}, limit=1 << 16)
        except ServerError as error:
            if error.detail in ("authorization_pending", "slow_down"):
                return None
            raise
        ios.check({"assets.read", "assets.write", "roms.read", "platforms.read"} <= set(got["scopes"]),
                  "saves were not allowed")
        return {"token": got["access_token"], "device": got["device_id"]}


def pair(origin, code, handheld):
    """The older way: a code made on the server's website, typed here."""
    web = Http(origin)
    got = web.json("POST", "/api/client-tokens/exchange",
                   value={"code": code.replace("-", "").replace(" ", "").upper()}, limit=1 << 16)
    web.token = got["raw_token"]
    device = web.json("POST", "/api/devices", limit=1 << 16, value={
        "name": "birdOS handheld", "platform": "RG34XX-SP", "client": "birdos", "hostname": handheld})
    return {"token": web.token, "device": device["device_id"]}


# ---- the store ----
class Romm:
    def __init__(self, origin, token, device, home):
        self.web = Http(origin, token)
        self.device, self.home = device, home
        self.identity = f"{origin}|{device}"
        self.path = home/"games.json"
        self.known = read_state(self.path, {})
        if self.known.get("server") != self.identity:
            self.known = {"server": self.identity, "platforms": {}, "read": [], "since": "", "games": {}}

    # -- which game is which
    def folders(self, library, platform):
        """birdOS folders for one RomM platform, most likely first."""
        out = []
        for name in (platform["fs_slug"], platform["slug"]):
            name = (name or "").lower()
            if name == "arcade":
                out += ARCADE
            else:
                folder = FOLDERS.get(name) or library.folder_for(name)
                if folder:
                    out.append(folder)
        # Many people keep both kinds of Game Boy games in one folder.
        for one, two in (("GB", "GBC"), ("GBC", "GB")):
            if out and out[0] == one:
                out.append(two)
        return list(dict.fromkeys(out))

    def add_games(self, query):
        """Page through games and remember id, platform and file name."""
        offset = 0
        while True:
            page = self.web.json("GET", "/api/roms", {
                "limit": PAGE, "offset": offset, "order_by": "id", "with_char_index": "false",
                "with_rom_id_index": "false", "with_provider_metadata": "false", "with_files": "false", **query})
            for rom in page["items"]:
                self.known["games"][str(rom["id"])] = [rom["platform_id"], rom["fs_name_no_ext"], rom["fs_name"],
                                                       rom.get("fs_size_bytes") or 0]
                # The server's own clock. The handheld's can be wrong.
                if stamp(rom["updated_at"]) > stamp(self.known["since"]):
                    self.known["since"] = rom["updated_at"]
            offset += len(page["items"])
            if len(page["items"]) < PAGE:
                return

    def learn(self, card):
        """Bring the list of games up to date. After the first time one small request."""
        listed = self.web.json("GET", "/api/platforms")
        self.known["platforms"] = {str(p["id"]): self.folders(card.library, p) for p in listed}
        self.read_games([p for p, folders in self.known["platforms"].items()
                         if any(f in card.routes and card.titles(f) for f in folders)])
        return listed

    def read_games(self, wanted):
        if self.known["since"]:
            self.add_games({"updated_after": self.known["since"]})
        for platform in wanted:
            if platform not in self.known["read"]:
                self.add_games({"platform_ids": platform})
                self.known["read"].append(platform)
        write_state(self.path, self.known)

    def match(self, card):
        """{title: id} for games on both. The newest id wins after a rescan."""
        out = {}
        for number, (platform, stem, *_) in sorted(self.known["games"].items(), key=lambda g: int(g[0])):
            for folder in self.known["platforms"].get(str(platform), ()):
                title = folder in card.routes and self.on_card(card, folder, stem)
                if title:
                    out[title] = int(number)
                    break
        return out

    def on_card(self, card, folder, stem):
        try:
            return card.find(folder, stem) or card.find(folder, file_name(stem))
        except ValueError:
            return None

    # -- the library
    def shelves(self, card):
        """[(platform, name, folder, games)] for the systems birdOS plays."""
        listed = self.web.json("GET", "/api/platforms")
        self.known["platforms"] = {str(p["id"]): self.folders(card.library, p) for p in listed}
        write_state(self.path, self.known)
        return sorted(((str(p["id"]), p.get("display_name") or p["slug"], self.known["platforms"][str(p["id"])][0],
                        p["rom_count"]) for p in listed if p["rom_count"] and self.known["platforms"][str(p["id"])]),
                      key=lambda s: s[1].casefold())

    def games(self, card, platform):
        """[(id, name, size, title on this card or None)] of one system."""
        self.read_games([platform])
        folders = self.known["platforms"][platform]
        return sorted(((int(n), stem, size, next((t for f in folders if (t := self.on_card(card, f, stem))), None))
                       for n, (p, stem, _, size) in self.known["games"].items() if str(p) == platform),
                      key=lambda g: g[1].casefold())

    def download(self, card, number, folder, note=lambda *a: None):
        """One game, all its files. Returns its title. A download that was
        stopped goes on where it was, unless the file there has changed."""
        rom = self.web.json("GET", f"/api/roms/{number}")
        files = [f for f in rom["files"] if (f.get("category") or "game") == "game" and not f.get("missing_from_fs")]
        ios.check(files, "no longer on the server")
        plays = tuple(e.lower() for e in card.library.extensions.get(folder, ()))
        kinds = {os.path.splitext(f["file_name"])[1].lower() for f in files}
        ios.check(kinds & set(plays), f"birdOS can't play {' or '.join(sorted(k[1:] for k in kinds if k)) or 'these'} files here")
        top = f"ROMS/{folder}"
        if len(files) > 1:
            top += "/" + file_name(rom["fs_name"])
        where = card.data
        for part in top.split("/"):
            where = ios.safe(where, part)
            where.mkdir(exist_ok=True)
        parts, total, had = [], 0, 0
        for f in files:
            name, size = file_name(f["file_name"]), f["file_size_bytes"]
            total += size
            if (where/name).exists():
                had += size
                continue
            mark = md5(f"{f['id']} {size} {f.get('last_modified') or f['updated_at']}".encode())[:12]
            parts.append((f, name, size, where/f".bird-get-{mark}"))
        started = sum(t.stat().st_size for *_, t in parts if t.is_file())
        ios.check(shutil.disk_usage(card.data).free > total - had - started + ROOM, "not enough room on the card")
        for f, name, size, tmp in parts:
            start = tmp.stat().st_size if tmp.is_file() else 0
            if start > size:
                start = 0
            if start < size or not size:
                start, chunks = self.web.stream(f"/api/roms/{f['id']}/files/content/{quote(f['file_name'], safe='')}", start)
                with open(tmp, "r+b" if start else "wb") as out:
                    out.seek(start)
                    for data in chunks:
                        start += len(data)
                        ios.check(start <= size, "the game arrived damaged")
                        out.write(data)
                        note(rom["fs_name_no_ext"], (had + start) >> 10, total >> 10)
                    out.truncate()
                    out.flush()
                    os.fsync(out.fileno())
            if tmp.stat().st_size != size:
                raise Offline("cut short")
            # For a packed game RomM keeps the hash of what is inside.
            if f.get("md5_hash") and not name.lower().endswith(PACKED):
                note("Checking", 1, 1)
                with open(tmp, "rb") as done:
                    same = hashlib.file_digest(done, lambda: hashlib.md5(usedforsecurity=False)).hexdigest() == f["md5_hash"]
                if not same:
                    tmp.unlink()
                    raise ValueError("the game arrived damaged")
            had += size
            os.rename(tmp, where/name)
            sync_dir(where)
        discs = sorted(n for n in os.listdir(where) if n.lower().endswith(DISCS)) if len(files) > 1 else []
        name = file_name(files[0]["file_name"])
        if len(discs) > 1 and ".m3u" in plays and ".m3u" not in kinds:
            # One entry that changes discs, and one save for all of them.
            name = where.name + ".m3u"
            if not (where/name).exists():
                write_new(where/name, "".join(d + "\n" for d in discs).encode())
        elif len(files) > 1:
            best = [n for e in (".m3u", ".cue", ".gdi", *plays) for n in sorted(os.listdir(where)) if n.lower().endswith(e)]
            name = best[0] if best else name
        sync_dir(where)
        title = f"{top}/{name}".removeprefix("ROMS/")
        known = card.titles(folder).setdefault(ios.nfc(os.path.splitext(name)[0]), [])
        if title not in known:
            known.append(title)
        return title

    # -- saves
    def newest(self, saves):
        """{suffix: There} of one game."""
        out, clocks = {}, []
        for save in sorted(saves, key=lambda s: (stamp(s["updated_at"]), s["id"])):
            suffix = "." + (save["file_extension"] or "").lower()
            if save.get("missing_from_fs"):
                continue
            if suffix == ".rtc":
                clocks.append(save)
            elif suffix in MAIN and (save.get("slot") or SLOT) == SLOT:
                out[suffix] = There(str(save["id"]), save.get("content_hash"), stamp(save["updated_at"]),
                                    core=save.get("emulator") or "", size=save["file_size_bytes"])
        for there in out.values():
            if there.digest is None:
                there.digest = md5(self.get(there))
            there.clock = next((c for c in reversed(clocks) if there.digest[:12] in c["file_name"]), None)
        return out

    def attach(self, card, items, titles):
        ids = self.match(card) if titles else {}
        if titles is None or any(t not in ids for t in titles):
            self.learn(card)
            ids = self.match(card)
        found = {}
        if titles is None:
            saves = self.web.json("GET", "/api/saves")
        else:
            saves = [s for t in titles if t in ids for s in self.web.json("GET", "/api/saves", {"rom_id": ids[t]})]
        for save in saves:
            found.setdefault(save["rom_id"], []).append(save)
        for title, number in ids.items():
            if titles is not None and title not in titles:
                continue
            for suffix, there in self.newest(found.get(number, ())).items():
                if (title, suffix) not in items:
                    items[title, suffix] = card.look(card.item(title, suffix))
                items[title, suffix].there = there
        for (title, _), item in sorted(items.items()):
            item.remote = ids.get(title)
        return [item for _, item in sorted(items.items())]

    def refresh(self, item):
        saves = self.web.json("GET", "/api/saves", {"rom_id": item.remote})
        item.there = self.newest(saves).get(item.suffix)

    def describe(self, item):
        """Who sent the save there. Asked only for a save the person looks at."""
        save = self.web.json("GET", f"/api/saves/{item.there.key}", {"device_id": self.device})
        origin = save.get("origin_device_id")
        for sync in save.get("device_syncs", ()):
            if sync["device_id"] == origin and origin != self.device:
                item.there.device = sync.get("device_name") or ""
        return item.there.device

    def get(self, there):
        return self.web.ask("GET", f"/api/saves/{there.key}/content",
                            {"device_id": self.device, "optimistic": "false"}, limit=LARGEST)

    def get_clock(self, there):
        if not there.clock:
            return None
        clock = There(str(there.clock["id"]), None)
        return self.get(clock), stamp(there.clock["updated_at"])

    def have(self, there, digest):
        """Tell the server which version this handheld holds. Only its own
        pages use that, so a failure costs nothing."""
        try:
            self.web.json("POST", f"/api/saves/{there.key}/downloaded",
                          value={"device_id": self.device, "content_hash": digest})
        except (ServerError, Offline):
            pass

    def upload(self, item, name, data, slot, over, keep):
        edge = "bird" + os.urandom(12).hex()
        name = name.replace("\\", "_").replace('"', "%22").replace("\r", "_").replace("\n", "_")
        body = (f'--{edge}\r\nContent-Disposition: form-data; name="saveFile"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{edge}--\r\n".encode()
        query = {"rom_id": item.remote, "emulator": item.core, "core": item.core, "slot": slot,
                 "device_id": self.device, "content_hash": md5(data), "overwrite": str(over).lower(),
                 "autocleanup": "true", "autocleanup_limit": keep}
        return json.loads(self.web.ask("POST", "/api/saves", query, body, f"multipart/form-data; boundary={edge}"))

    def put(self, item, data, when, clock, over):
        seen = item.there and (item.there.key, item.there.digest)

        def unmoved():
            self.refresh(item)
            if seen != (item.there and (item.there.key, item.there.digest)):
                raise Moved
        if over:
            unmoved()
        name = item.name + item.suffix
        try:
            got = self.upload(item, name, data, SLOT, over, KEEP)
        except ServerError as error:
            if error.status != 409:
                raise
            # Either somebody was quicker, or the server lost track of what
            # this handheld already has. Only the second may go on.
            unmoved()
            got = self.upload(item, name, data, SLOT, True, KEEP)
        ios.check(got.get("content_hash") in (None, md5(data)), "the save arrived damaged")
        if clock:
            try:
                self.upload(item, f"{item.name}.{md5(data)[:12]}.rtc", clock, CLOCK_SLOT, True, 5)
            except (ServerError, Offline):
                pass

    def sign_out(self):
        """End this handheld's access on the server too, when it can be reached."""
        try:
            self.web.json("DELETE", f"/api/devices/{quote(self.device)}")
        except (ServerError, Offline):
            return False
        return True
