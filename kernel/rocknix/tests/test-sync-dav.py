#!/usr/bin/env python3
"""Own cloud (apps/cloud, tools/apps/sync/sync_dav.py) against a small WebDAV
server that has the habits found in real ones: Apache redirects a folder named
without its slash, Nextcloud 35 refuses names ending in .part."""
from base64 import b64decode
import hashlib
import http.server
import importlib.util
import json
from pathlib import Path
import sys
import threading
import unittest
from urllib.parse import quote, unquote, urlsplit
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("screen_tests", HERE/"test-sync-screens.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
T, S = P.T, P.S
sys.path.insert(0, str(HERE.parents[2]/"apps/cloud"))
import cloud_app  # noqa: E402
import sync_dav as dav  # noqa: E402
from sync_web import Offline  # noqa: E402

GAME, OTHER, CLOCKED, save, row = T.GAME, T.OTHER, T.CLOCKED, T.save, P.row
ODD = "GBA/Ünder & Über #1 100% [T].gba"


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, status, body=b"", head=()):
        self.send_response(status)
        for name, text in head:
            self.send_header(name, text)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_one(self):
        lab, files = self.server.lab, self.server.lab.files
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = unquote(urlsplit(self.path).path)
        lab.calls.append((self.command, path))
        if lab.before:
            lab.before(self.command, path)
        if lab.drop == self.command:
            self.close_connection = True
            return self.connection.close()
        if path == "/status.php" and lab.nextcloud:
            return self.answer(200, json.dumps({"installed": True, "maintenance": False, "versionstring": "35.0.4",
                                                "productname": "Nextcloud"}).encode())
        if path == "/index.php/login/v2" and lab.nextcloud:
            return self.answer(200, json.dumps({"poll": {"token": "t", "endpoint": "http://elsewhere.example/"},
                                                "login": lab.address + "/login/v2/flow/x"}).encode())
        if path == "/index.php/login/v2/poll":
            if not lab.allowed:
                return self.answer(404, b"[]")
            return self.answer(200, json.dumps({"server": "http://elsewhere.example", "loginName": "me",
                                                "appPassword": "pass word"}).encode())
        if b64decode(self.headers.get("Authorization", "")[6:]) != b"me:pass word":
            return self.answer(401)
        root = "/remote.php/webdav" if lab.nextcloud else "/dav"
        if not path.startswith(root):
            return self.answer(405)
        path = path.removeprefix(root)
        bare = path.rstrip("/")
        if bare in lab.folders and not path.endswith("/"):
            return self.answer(301, head=[("Location", quote(root + path) + "/")])
        if self.command == "PROPFIND":
            if bare in lab.folders:
                show = [bare] + ([p for p in [*lab.folders, *files] if p and p.rpartition("/")[0] == bare]
                                 if self.headers["Depth"] == "1" else [])
            elif path in files:
                show = [path]
            else:
                return self.answer(404)
            text = "".join(
                f"<D:response><D:href>{escape(quote(root + p))}{'/' if p in lab.folders else ''}</D:href><D:propstat><D:prop>"
                + ("<D:resourcetype><D:collection/></D:resourcetype>" if p in lab.folders else
                   f"<D:resourcetype/><D:getcontentlength>{len(files[p])}</D:getcontentlength>"
                   "<D:getlastmodified>Sun, 01 Feb 2026 10:00:00 GMT</D:getlastmodified>"
                   + (f"<D:getetag>{lab.tag(p)}</D:getetag>" if lab.tags else ""))
                + "</D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>" for p in show)
            return self.answer(207, f'<?xml version="1.0"?><D:multistatus xmlns:D="DAV:">{text}</D:multistatus>'.encode())
        if self.command == "GET":
            return self.answer(200, files[path], [("ETag", lab.tag(path))] if lab.tags else ()) if path in files else self.answer(404)
        if self.command == "MKCOL":
            if bare.rpartition("/")[0] not in lab.folders:
                return self.answer(409)
            lab.folders.append(bare)
            return self.answer(201)
        if self.command == "PUT":
            if path.endswith(".part") or path.rpartition("/")[0] not in lab.folders:
                return self.answer(400)
            files[path] = body
            return self.answer(201)
        if self.command == "MOVE":
            target = unquote(urlsplit(self.headers["Destination"]).path).removeprefix(root)
            if target in files and self.headers["Overwrite"] == "F":
                return self.answer(412)
            files[target] = files.pop(path)
            return self.answer(201)
        if self.command == "DELETE":
            files.pop(path, None)
            return self.answer(204)
        self.answer(405)

    do_GET = do_PUT = do_POST = do_DELETE = do_PROPFIND = do_MKCOL = do_MOVE = handle_one


class Lab:
    def __init__(self):
        self.files, self.folders, self.calls = {}, [""], []
        self.tags, self.nextcloud, self.allowed, self.drop, self.before = True, False, False, None, None
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.lab = self
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def tag(self, path):
        return '"' + hashlib.sha1(self.files[path]).hexdigest() + '"'


class Base(T.Base):
    def setUp(self):
        super().setUp()
        T.os.environ["no_proxy"] = "*"
        self.lab = Lab()
        self.addCleanup(self.lab.server.server_close)
        self.addCleanup(self.lab.server.shutdown)
        games = (GAME, OTHER, CLOCKED, ODD)
        self.one, self.two = self.card("one", games), self.card("two", games)


class Dav(T.Emulators, Base):
    def sync(self, card):
        store = dav.Dav(self.lab.address + "/dav", "me", "pass word", card.home)
        self.addCleanup(store.web.close)
        return T.engine.Sync(card, store, card.home)

    run_ = T.Server.run_

    def test_two_handhelds(self):
        for tags in (True, False):
            with self.subTest(tags=tags):
                self.setUp()
                self.lab.tags = tags
                for title, seed in ((GAME, 1), (ODD, 2)):
                    self.put(self.one, title, save(seed))
                self.put(self.one, CLOCKED, save(3), b"clock")
                self.assertEqual(self.run_(self.one), (3, 0, 0, 0))
                self.assertEqual(self.lab.files["/birdOS/saves/GBA/Ünder & Über #1 100% [T].srm"], save(2))
                self.assertEqual(self.run_(self.one), (0, 0, 0, 3))
                self.assertEqual(self.run_(self.two), (0, 3, 0, 0))
                self.assertEqual(self.path(self.two, ODD).read_bytes(), save(2))
                self.assertEqual(self.path(self.two, CLOCKED).with_suffix(".rtc").read_bytes(), b"clock")
                self.put(self.two, GAME, save(4))
                self.assertEqual(self.run_(self.two, [GAME]), (1, 0, 0, 0))
                self.assertEqual(self.run_(self.one), (0, 1, 0, 2))
                self.assertIn(save(1), self.kept(self.one))
                self.assertFalse([p for p in self.lab.files if "/." in p])

    def test_a_server_put_back_to_an_older_day(self):
        there = "/birdOS/saves/GBA/Test Quest (USA).srm"
        for seed in (1, 2):
            self.put(self.one, GAME, save(seed))
            self.run_(self.one)
        self.lab.files[there] = save(1)
        self.assertEqual(self.run_(self.one), (0, 0, 1, 0))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(2))
        self.lab.files[there] = save(3)             # progress from elsewhere still comes
        self.assertEqual(self.run_(self.one), (0, 1, 0, 0))

    def test_nothing_new_reads_no_save(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.run_(self.one)
        self.lab.calls.clear()
        self.assertEqual(self.run_(self.one), (0, 0, 0, 1))
        self.assertEqual({c for c, _ in self.lab.calls}, {"PROPFIND"})

    def test_both_changed(self):
        self.lab.folders += ["/birdOS", "/birdOS/saves", "/birdOS/saves/GBA"]
        there = "/birdOS/saves/GBA/Test Quest (USA).srm"
        for mine in (True, False):
            with self.subTest(mine=mine):
                self.lab.files[there] = save(10 + mine)
                self.put(self.one, GAME, save(20 + mine))
                sync = self.sync(self.one)
                item, = sync.run().asked
                sync.answer(item, mine)
                self.assertEqual(self.lab.files[there], self.path(self.one, GAME).read_bytes())
                self.assertIn(save(10 + mine if mine else 20 + mine), self.kept(self.one))

    def test_somebody_is_quicker(self):
        """Another device writes between the comparison and the last step."""
        there = "/birdOS/saves/GBA/Test Quest (USA).srm"
        for first in (True, False):
            with self.subTest(first=first):
                if not first:
                    self.lab.files[there] = save(1)
                    self.put(self.one, GAME, save(1))
                    self.run_(self.one)
                else:
                    self.lab.files.pop(there, None)
                self.put(self.one, GAME, save(2))

                def late(command, path):
                    if command == "PUT":
                        self.lab.files[there] = save(3)
                self.lab.before = late
                result = self.sync(self.one).run()
                self.lab.before = None
                self.assertEqual([i.title for i in result.asked], [GAME])
                self.assertEqual(self.lab.files[there], save(3))
                self.assertEqual(self.path(self.one, GAME).read_bytes(), save(2))
                self.assertFalse([p for p in self.lab.files if "/." in p])
                (self.one.home/"agreed.json").unlink(missing_ok=True)

    def test_connection_lost(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.put(self.one, GAME, save(2))
        for command in ("PROPFIND", "PUT", "MOVE"):
            with self.subTest(command):
                self.lab.drop = command
                with self.assertRaises(Offline):
                    self.sync(self.one).run()
                self.assertEqual(self.lab.files["/birdOS/saves/GBA/Test Quest (USA).srm"], save(1))
        self.lab.drop = None
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))

    def test_two_games_with_one_name_stay_here(self):
        twins = ("GBA/a/Twin.gba", "GBA/b/Twin.gba")
        card = self.card("three", twins)
        for n, title in enumerate(twins):
            self.put(card, title, save(n))
        result = self.sync(card).run()
        self.assertEqual([i.title for i in result.left], list(twins))
        self.assertEqual(self.lab.files, {})

    def test_wrong_password(self):
        with self.assertRaisesRegex(ValueError, "password is wrong"):
            dav.check(self.lab.address + "/dav", "me", "no")
        with self.assertRaisesRegex(ValueError, "no WebDAV"):
            dav.check(self.lab.address, "me", "pass word")


class Cloud(Base):
    def setUp(self):
        super().setUp()
        self.home = self.one.home
        (self.one.data/"Bird/state/saves-p2").touch()
        phone = self.one.data.parent/"bird-phone"
        phone.write_text(P.PHONE.replace("sleep", ":"))
        phone.chmod(0o755)
        T.os.environ["HOME"] = str(self.home)
        S.PHONE, S.DATA, S.RUN = str(phone), self.one.data, self.one.run
        S.ROUTES = (HERE.parents[2]/"kernel/rocknix/stock-root/run-content.sh",)
        S.SHARED = self.top/"shared"

    def person(self, *answers):
        who = P.Person(self, *answers)
        app = cloud_app.Cloud(who, self.home)
        try:
            app.main()
        finally:
            app.offline()
        self.assertEqual(who.answers, [])
        self.assertNotIn("pass word", str(who.pages))
        return json.loads((self.home/"sign-in.json").read_text())

    def test_nextcloud_by_phone(self):
        self.lab.nextcloud = True
        self.put(self.one, GAME, save(1))
        dav.SignIn.wait = 0.05

        def allow():
            self.lab.allowed = True
        state = self.person(("CONNECT TO YOUR CLOUD", row(0)), ("ADDRESS OF YOUR CLOUD", "text\t" + self.lab.address),
                            (self.lab.address + "/login/v2/flow/x", allow), ("AFTER A GAME", "no"), ("DONE", "back"),
                            ("SYNC NOW", "back"))
        self.assertEqual(state["base"], self.lab.address + "/remote.php/webdav")
        self.assertEqual(list(self.lab.files.values()), [save(1)])
        self.person(("SYNC NOW", row(3)), ("SIGN OUT", "yes"), ("SIGNED OUT", "ok"), ("CONNECT TO YOUR CLOUD", "back"))

    def test_name_and_password(self):
        self.person(("CONNECT TO YOUR CLOUD", row(0)), ("ADDRESS OF YOUR CLOUD", "text\t" + self.lab.address + "/dav/"),
                    ("NAME", "text\tme"), ("PASSWORD", "text\tpass word"), ("AFTER A GAME", "yes"), ("DONE", "back"),
                    ("SYNC NOW", "back"))
        self.assertIn("/birdOS/saves", self.lab.folders)


if __name__ == "__main__":
    unittest.main()
