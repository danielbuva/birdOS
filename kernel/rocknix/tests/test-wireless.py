#!/usr/bin/env python3
"""Updates over Wi-Fi (provision/wireless.py): a real curl against a pretend
release page that breaks off, lies and disappears, on disposable directories."""
import contextlib
import functools
import http.server
import importlib
import io
import multiprocessing
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch
import zipfile

if sys.platform != "linux" or not all(map(shutil.which, ("openssl", "curl"))):
    print("SKIP: needs Linux, openssl and curl")
    sys.exit(77)

sys.path.insert(0, str(Path(__file__).resolve().parent))
base = importlib.import_module("test-handheld")
h, u, put, built = base.h, base.u, base.put, base.built
w = h.wireless


class Page(http.server.BaseHTTPRequestHandler):
    files, asked, status, breaks, ranges, hang = {}, [], {}, [], True, None

    def log_message(self, *args):
        pass

    def do_GET(self):
        cls = type(self)
        cls.asked.append((self.path, self.headers.get("Range"), dict(self.headers)))
        if (queue := cls.status.get(self.path)):
            return self.send_error(queue.pop(0))
        if self.path not in cls.files:
            return self.send_error(404)
        body = cls.files[self.path]
        if isinstance(body, str):  # Another address, as GitHub answers.
            self.send_response(302)
            self.send_header("Location", body)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        first = int(self.headers["Range"].split("=")[1].split("-")[0]) if self.headers.get("Range") and self.ranges else 0
        if first >= len(body):
            return self.send_error(416)
        self.send_response(206 if first else 200)
        if first:
            self.send_header("Content-Range", f"bytes {first}-{len(body)-1}/{len(body)}")
        self.send_header("Content-Length", str(len(body)-first))
        self.end_headers()
        body = body[first:]
        with contextlib.suppress(OSError):
            if cls.hang and self.path == cls.hang:
                self.wfile.write(body[:len(body)//2])
                self.wfile.flush()
                while cls.hang:
                    time.sleep(0.02)
                return
            if cls.breaks and self.path.endswith(h.SUFFIX):
                body = body[:cls.breaks.pop(0)]
                self.close_connection = True
            self.wfile.write(body)


class Screen(base.Answers):
    """B is a byte in the pipe. on_show(text) may press it."""
    def __init__(self, *answers):
        super().__init__(*answers)
        self.pad, self.button = os.pipe()
        self.on_show = lambda text: None

    def show(self, *lines):
        super().show(*lines)
        self.on_show(self.shown[-1])

    def press_b(self):
        os.write(self.button, b"B")

    def back(self):
        return b"B" in os.read(self.pad, 64)


class Wireless(base.Handheld):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.site = f"http://127.0.0.1:{cls.server.server_port}"
        # Every release here is one for people, which names the place to look.
        place = Path(cls.temp.name)/"place"
        place.write_text(cls.site+"/newest\n")
        parts = {**h.parts(), Path(w.NEWEST).name: place}
        patcher = patch.object(h, "parts", lambda: parts)
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    def setUp(self):
        super().setUp()
        Page.files, Page.asked, Page.status, Page.breaks, Page.ranges, Page.hang = {}, [], {}, [], True, None
        self.wifi = self.root/"wifi"
        self.phone("ready 192.168.0.9 locked")
        self.environment = patch.dict(os.environ)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        for name, value in (("PHONE", str(self.root/"phone")), ("CURL", shutil.which("curl")), ("PROTO", "=http"),
                            ("AWAKE", self.root/"awake"), ("STEP", 64 << 10), ("WAIT", 0.02)):
            patcher = patch.object(w, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def phone(self, said="", status=0):
        """bird-phone online: Wi-Fi is on for as long as its input is open."""
        put(self.root, "phone", f"""#!/bin/sh
[ -z "{said}" ] || {{ echo on >>{self.wifi}; echo "{said}"; cat >/dev/null; echo off >>{self.wifi}; }}
exit {status}
""".encode())
        (self.root/"phone").chmod(0o755)

    def bundle(self, release, number, follows, **kwargs):
        """With a SYSTEM of some length, so that a download has a middle."""
        with patch.object(built, "fixture", functools.partial(built.fixture, system=os.urandom(700 << 10))):
            return super().bundle(release, number, follows, **kwargs)

    def publish(self, release="v2", number=2, follows=1, **kwargs):
        update = self.root/f"birdOS-{release}{h.SUFFIX}"
        h.pack(self.bundle(release, number, follows, **kwargs), update, kwargs.get("along"))
        out = self.root/"newest"
        out.unlink(missing_ok=True)
        self.assertIsNone(h.main(["announce", str(update), f"{self.site}/get/{update.name}", str(out)]))
        Page.files = {"/newest": out.read_bytes(), f"/get/{update.name}": f"{self.site}/{update.name}",
                      f"/{update.name}": update.read_bytes()}
        self.update = Page.files[f"/{update.name}"]
        return "/"+update.name

    def card(self, *answers, running=None):
        card = super().card(*answers, running=running)
        card.console = Screen(*answers)
        self.addCleanup(os.close, card.console.pad)
        self.addCleanup(os.close, card.console.button)
        card.console.on_show = getattr(self, "on_show", lambda text: None)
        self.screen = card.console
        return card

    def folder(self):
        path = self.data/w.FOLDER
        return sorted(p.name for p in path.iterdir()) if path.is_dir() else []

    def ranges(self, path):
        return [r for p, r, _ in Page.asked if p == path]

    # ---- the whole way ----
    def test_look_download_install_with_two_answers(self):
        path = self.publish()
        status, shown = self.press(True, True)  # Look, and download and install. No third question.
        self.assertEqual((status, self.active()), (h.RESTART, "v2"), shown)
        self.assertEqual(self.folder(), [])
        self.assertEqual(self.wifi.read_text(), "on\noff\n")
        self.assertEqual([p for p, _, _ in Page.asked], ["/newest", "/get"+path, path])
        self.assertTrue(all(sent["User-Agent"] == "birdOS" for _, _, sent in Page.asked))
        self.assertIn("LOOK FOR A NEW VERSION?", shown[0])
        self.assertTrue(any("DOWNLOADING" in x for x in shown), shown)
        os.environ.pop("BIRD_UPDATE_AGREED")
        self.assertEqual(self.press(True, False)[0], 0)  # Keep it, and don't look again.
        self.assertEqual(u.stored_builds(self.data), ["v2"])

    def test_nothing_is_asked_of_the_network_before_a(self):
        self.publish()
        before = u.inventory(self.flash), u.inventory(self.data)
        self.assertEqual(self.press(False)[0], 0)
        self.assertEqual((Page.asked, self.wifi.exists()), ([], False))
        self.assertEqual((u.inventory(self.flash), u.inventory(self.data)), before)
        self.assertEqual(self.press(True, False)[0], 0)  # Looked, then no.
        self.assertEqual([p for p, _, _ in Page.asked], ["/newest"])
        self.assertEqual((u.inventory(self.flash), u.inventory(self.data)), before)

    def test_a_build_without_a_place_never_looks(self):
        self.publish()
        with patch.object(w, "NEWEST", "update/none"):
            self.assertEqual(self.press()[1], ["NO UPDATE FILE FOUND / IT GOES AT THE TOP OF BIRD-DATA"])
        self.assertEqual((Page.asked, self.wifi.exists()), ([], False))

    def test_a_copied_file_comes_first(self):
        self.publish("v3", 3, 1)
        self.copy("v2", 2, 1)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual((self.active(), Page.asked), ("v2", []))

    def test_an_answer_for_one_build_agrees_to_no_other(self):
        self.copy("v2", 2, 1)
        os.environ["BIRD_UPDATE_AGREED"] = "v3"
        self.assertEqual(self.press(False)[0], 0)
        self.assertEqual(self.active(), "v1")

    # ---- what the page may say ----
    def test_nothing_newer(self):
        for name in ("none yet", "the same"):
            with self.subTest(name):
                if name == "the same":
                    shutil.rmtree(self.v1)
                    self.publish("v1", 1, 0)
                shown = self.press(True)[1]
                self.assertIn("THERE IS NO NEWER VERSION", shown[-1])
                self.assertEqual(self.folder(), [])

    def refused_online(self, words, *answers):
        before = u.inventory(self.flash)
        status, shown = self.press(True, *answers)
        self.assertIn(words, shown[-1], shown)
        self.assertEqual((u.inventory(self.flash), self.active()), (before, "v1"))
        self.assertEqual(self.wifi.read_text().split()[-1], "off")
        return shown

    def test_a_strangers_build_is_never_fetched(self):
        self.publish(key=self.other)
        self.refused_online("signature verification failed")
        self.assertEqual([p for p, _, _ in Page.asked], ["/newest"])
        self.assertEqual(self.folder(), [])

    def test_answers_that_make_no_sense(self):
        self.publish()
        good = zipfile.ZipFile(io.BytesIO(Page.files["/newest"]))
        size = len(self.update)
        for where in (f"{self.site}/x\n{size*2+(8 << 20)}\n", f"file:///etc/passwd\n{size}\n",
                      f"{self.site}/x --output /etc/x\n{size}\n", f"-o\n{size}\n", f"{self.site}/x\n-1\n", "", "x"*5000, None):
            with self.subTest(where):
                body = io.BytesIO()
                with zipfile.ZipFile(body, "w") as out:
                    for name in u.BUILD_MEMBERS:
                        out.writestr(name, good.read(name))
                    if where is not None:
                        out.writestr("where", where)
                Page.files["/newest"] = body.getvalue()
                self.assertEqual(self.press(True)[0], 1)
                self.assertEqual(self.folder(), [])
        for body in (b"<html>", b"", bytes(w.SMALL+1)):
            Page.files["/newest"] = body
            with self.subTest(len(body)):
                self.assertEqual(self.press(True)[0], 1)
                self.assertEqual(self.folder(), [])

    def test_a_later_answer_may_say_more_and_name_a_smaller_file(self):
        self.publish()
        good = zipfile.ZipFile(io.BytesIO(Page.files["/newest"]))
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w") as out:
            for name in u.BUILD_MEMBERS:
                out.writestr(name, good.read(name))
            out.writestr("where", f"{self.site}/x\n1000\nsomething new\n")
            out.writestr("another file", b"x")
        Page.files["/newest"] = body.getvalue()
        status, shown = self.press(True, False)
        self.assertEqual((status, self.folder()), (0, []))
        self.assertIn("DOWNLOAD AND INSTALL?", shown[-1])

    def test_a_build_that_can_not_follow(self):
        self.publish("v3", 3, 2)
        self.refused_online("CAN NOT FOLLOW")
        self.assertEqual([p for p, _, _ in Page.asked], ["/newest"])

    def test_another_file_than_announced(self):
        path = self.publish()
        real = self.update
        other = self.root/("other"+h.SUFFIX)
        h.pack(self.bundle("v9", 9, 1, key=self.other), other)
        lie = other.read_bytes()
        for body in (lie[:len(real)].ljust(len(real), b"\0"), real[:-9000], real + bytes(9000), os.urandom(len(real))):
            with self.subTest(len(body)):
                Page.files[path] = body
                self.refused_online("damaged download", True)
                self.assertEqual(self.folder(), [])
        Page.files[path] = real
        self.assertEqual(self.press(True, True)[0], h.RESTART)

    def test_a_flipped_bit_is_found_and_fetched_again(self):
        """Only unpacking sees it. The file must not stay in the way."""
        path = self.publish()
        real = self.update
        with zipfile.ZipFile(io.BytesIO(real)) as archive:
            at = archive.getinfo("runtime/"+u.SYSTEM).header_offset + 5000
        Page.files[path] = real[:at] + bytes([real[at] ^ 1]) + real[at+1:]
        status, shown = self.press(True, True)
        self.assertEqual((status, self.active()), (1, "v1"), shown)
        self.assertEqual(self.folder(), [])
        self.assertFalse((self.data/"Bird/incoming/update").exists())
        Page.files[path] = real
        self.assertEqual(self.press(True, True)[0], h.RESTART)

    # ---- the network ----
    def test_a_connection_that_breaks_goes_on(self):
        path = self.publish()
        Page.breaks = [100000, 0, 0, 250000, 1]
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual(self.ranges(path), [None, "bytes=100000-", "bytes=100000-", "bytes=100000-",
                                             "bytes=350000-", "bytes=350001-"])

    def test_a_server_that_only_starts_from_the_front(self):
        path = self.publish()
        Page.breaks, Page.ranges = [100000], False
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual(len(self.ranges(path)), 3)

    def test_a_lost_connection_keeps_what_came(self):
        path = self.publish()
        Page.breaks = [200000] + [0]*(w.TRIES-1)
        self.refused_online("connection was lost", True)
        self.assertEqual(len(self.folder()), 2)
        Page.asked.clear()
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual(self.ranges(path), ["bytes=200000-"])

    def test_a_busy_or_empty_server(self):
        path = self.publish()
        Page.status = {"/newest": [503, 500], path: [502]}
        self.assertEqual(self.press(True, False)[0], 0)
        Page.status = {"/newest": [503]*w.TRIES}
        self.refused_online("server has a problem")
        Page.status = {path: [404]}
        self.refused_online("not there any more", True)
        Page.status = {}
        self.assertEqual(self.press(True, True)[0], h.RESTART)

    def test_no_wifi(self):
        self.publish()
        for status, words in ((69, "no wi-fi"), (75, "no wi-fi connection"), (78, "join a wi-fi network")):
            self.phone(status=status)
            shown = self.press(True)[1]
            self.assertIn(words, shown[-1])
        with patch.object(w, "PHONE", "/nowhere"):
            self.assertIn("this card has no wi-fi", self.press(True)[1][-1])
        self.assertEqual(Page.asked, [])

    # ---- the person ----
    def test_b_leaves_every_wait(self):
        path = self.publish()
        self.phone("connecting")  # It never says ready.
        self.on_show = lambda text: self.screen.press_b() if "CONNECTING" in text else None
        self.assertEqual(self.press(True)[0], 0)
        self.phone("ready 192.168.0.9 open")
        Page.hang = "/newest"
        self.on_show = lambda text: self.screen.press_b() if "LOOKING" in text else None
        self.assertEqual(self.press(True)[0], 0)
        self.assertEqual(self.folder(), [])
        Page.hang = path

        def later(text):
            if "DOWNLOADING" in text and "%" in text:
                self.screen.press_b()
        self.on_show = later
        self.assertEqual(self.press(True, True)[0], 0)
        self.assertEqual(self.active(), "v1")
        self.assertEqual(len(self.folder()), 2)
        self.assertEqual(self.wifi.read_text().split()[-1], "off")
        Page.hang, Page.asked = None, []
        self.on_show = lambda text: None
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        first, = self.ranges(path)
        self.assertGreater(int(first.split("=")[1][:-1]), 0)

    def test_low_battery_and_a_full_card(self):
        path = self.publish()
        put(self.root, "power/capacity", b"25\n")
        self.refused_online("charge the battery", True)
        put(self.root, "power/capacity", b"80\n")
        full = shutil._ntuple_diskusage(1 << 30, 1 << 30, 1 << 20)
        with patch.object(h.shutil, "disk_usage", lambda path: full):
            self.refused_online("free up")
        self.assertEqual((self.folder(), self.ranges(path)), ([], []))

    def test_the_space_asked_for_is_enough(self):
        """What is free when the download starts must also do for the installer."""
        self.publish()
        card = self.card()
        desc, archive = h.read_update(io.BytesIO(self.update), card.trust())
        size = len(self.update)
        unpacked = sum(n for n, _ in [*desc["boot"].values(), *desc["runtime"].values()])
        self.assertEqual(w.need(card, desc, archive, size), size + 2*unpacked + h.SPARE)
        w.Part(self.data/w.FOLDER, 2, size).out.close()
        self.assertEqual(w.need(card, desc, archive, size), 2*unpacked + h.SPARE)

    def test_a_closed_lid_stays_a_dark_screen_until_the_end(self):
        """The lock is there while it downloads and passes to the installer."""
        path = self.publish()
        held = []

        def look(text):
            held.append((text, subprocess.run(["flock", "-n", self.root/"awake", "true"]).returncode))
        self.on_show = look
        inherited = []

        def execv(python, argv):
            inherited.extend(fd for fd in os.listdir("/proc/self/fd")
                             if os.path.realpath(f"/proc/self/fd/{fd}") == str(self.root/"awake")
                             and os.get_inheritable(int(fd)))
            raise SystemExit
        with patch.object(os, "execv", execv), contextlib.redirect_stdout(io.StringIO()):
            self.assertRaises(SystemExit, h.run, self.card(True, True), [])
        self.assertTrue(all(status for text, status in held if "DOWNLOADING" in text), held)
        self.assertEqual(len(inherited), 1)
        os.close(int(inherited[0]))
        self.assertEqual(len(self.ranges(path)), 1)

    def test_a_newer_release_replaces_half_of_an_older_one(self):
        self.publish()
        Page.breaks = [200000] + [0]*(w.TRIES-1)
        self.press(True, True)
        path = self.publish("v3", 3, 1)
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual((self.active(), self.ranges(path), self.folder()), ("v3", [None], []))

    def test_files_of_old_builds_go_and_newer_ones_stay(self):
        folder = self.data/w.FOLDER
        put(folder, "1-500.part", b"")
        put(folder, "2-500.part", b"")
        self.press(False)
        self.assertEqual(self.folder(), ["1-500.part", "2-500.part"])
        (folder/"2-500.part").unlink()
        self.press(False)
        self.assertFalse(folder.exists())

    def test_new_parts_are_offered_before_the_download(self):
        for release, number, needs, extras, answers, held in (
                ("v2", 2, {"books": []}, (), (), ["books"]),
                ("v3", 3, {"books": [], "ds": []}, ("ds",), (False,), ["books"]),
                ("v4", 4, {"arcade": [], "books": [], "ds": []}, ("arcade", "ds"), (True,), ["arcade", "books"])):
            self.publish(release, number, number-1, needs=needs, extras=extras)
            status, shown = self.press(True, True, *answers)
            self.assertEqual(status, h.RESTART, shown)
            said = [n for n, text in enumerate(shown) if text.startswith("NEW IN THIS VERSION")]
            self.assertEqual(len(said), len(answers), shown)
            if answers:
                self.assertIn({"v3": "Nintendo DS", "v4": "Arcade"}[release], shown[said[0]])
                self.assertLess(said[0], next(n for n, text in enumerate(shown) if "DOWNLOADING" in text))
            self.assertEqual(sorted(p.stem for p in (self.data/"Bird/runtime"/release/"packs").iterdir()), held)
            os.environ.pop("BIRD_UPDATE_AGREED")
            os.environ.pop("BIRD_UPDATE_NEW")
            self.press(True, False)  # Keep it.

    def test_chosen_parts_come_over_wifi_too(self):
        needs = {"books": [], "ports": []}
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\n-compat32\n-ports\n")
        self.publish(needs=needs)
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        os.environ.pop("BIRD_UPDATE_AGREED")
        self.press(True, False)  # Keep it.
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\nports\n-compat32\n")
        status, shown = self.press(True, True)
        self.assertEqual((status, shown[-1]), (0, "THE PARTS ARE ADDED"), shown)
        self.assertEqual(self.folder(), [])

    def with_looks(self):
        """v2 is on the page with its looks beside it, and the card has an old linnet."""
        self.look = os.urandom(300 << 10)
        folder = self.along({"apps/linnet-2.birdapp": self.look, "apps/jay-2.birdapp": self.look,
                             "languages/es.birdlang": b"nuevo"})
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        path = self.publish(along=folder)
        Page.files.update({f"/get/{p.name}": p.read_bytes() for p in folder.rglob("*.bird*")})
        # The list of apps is written by the card's own program.
        patcher = self.store()
        patcher.start()
        self.addCleanup(patcher.stop)
        return path

    def has_look(self):
        path = self.data/"Bird/apps/linnet-2.birdapp"
        return path.is_file() and path.read_bytes() == self.look

    def fetched(self):
        return [p for p, _, _ in Page.asked]

    def test_only_the_looks_of_this_card_are_fetched(self):
        path = self.with_looks()
        self.assertNotIn(self.look, self.update)
        card = self.card()
        desc, _, size, archive = w.announced(card, w.place(card))
        with_look = w.need(card, desc, archive, size)  # No update is refused for a look's room.
        (self.data/"Bird/apps/linnet-1.birdapp").rename(self.data/"Bird/apps/other-1.birdapp")
        self.assertEqual(with_look, w.need(card, desc, archive, size))
        (self.data/"Bird/apps/other-1.birdapp").rename(self.data/"Bird/apps/linnet-1.birdapp")
        Page.asked.clear()
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual(self.fetched(), ["/newest", "/get"+path, path, "/get/linnet-2.birdapp"])
        self.assertTrue(self.has_look())
        self.assertFalse((self.data/"Bird/apps/jay-2.birdapp").exists())
        self.assertEqual(self.folder(), [])

    def test_a_look_that_does_not_come_never_stops_the_update(self):
        path = self.with_looks()
        good = Page.files["/get/linnet-2.birdapp"]
        saved = self.root/"saved"
        for tree in (self.flash, self.data):
            shutil.copytree(tree, saved/tree.name)
        for name, body, status in (("gone", None, []), ("short", good[:-1], []), ("long", good+b"x", []),
                                   ("wrong", bytes(len(good)), []), ("busy", good, [503])):
            with self.subTest(name):
                for tree in (self.flash, self.data):
                    shutil.rmtree(tree)
                    shutil.copytree(saved/tree.name, tree)
                os.environ.pop("BIRD_UPDATE_AGREED", None)
                Page.files["/get/linnet-2.birdapp"] = body
                if body is None:
                    del Page.files["/get/linnet-2.birdapp"]
                Page.status = {"/get/linnet-2.birdapp": status}
                status, shown = self.press(True, True)
                self.assertEqual((status, self.active(), self.has_look()), (h.RESTART, "v2", False), shown)
                self.assertEqual(self.folder(), [])
        # Later: only the look, never the file again. It was fetched for this build, which is the newest.
        os.environ.pop("BIRD_UPDATE_AGREED")
        Page.files["/get/linnet-2.birdapp"], Page.status = good, {}
        Page.asked.clear()
        status, shown = self.press(True, True, False)  # Keep it, look, but not now.
        self.assertEqual((status, self.fetched(), self.has_look()), (0, ["/newest"], False), shown)
        self.assertTrue(any("1 THEME NEEDS A NEW VERSION / LOOK FOR A NEW VERSION?" in x for x in shown), shown)
        status, shown = self.press(True, True)
        self.assertEqual((status, shown[-1].split(" / ")[0], self.has_look()), (0, "THE NEW VERSIONS ARE ADDED", True), shown)
        self.assertEqual(self.fetched(), ["/newest", "/newest", "/get/linnet-2.birdapp"])
        self.assertEqual(self.folder(), [])
        self.assertEqual(self.press(True)[1][-1].split(" / ")[0], "THERE IS NO NEWER VERSION")

    def test_a_look_without_room_is_left_for_later(self):
        """The update itself just fits."""
        self.with_looks()
        card = self.card()
        desc, _, size, archive = w.announced(card, w.place(card))
        for more, comes in ((0, False), (2*len(self.look)-1, False), (2*len(self.look), True)):
            with self.subTest(more):
                saved = self.root/f"saved{more}"
                for tree in (self.flash, self.data):
                    shutil.copytree(tree, saved/tree.name)
                Page.asked.clear()
                os.environ.pop("BIRD_UPDATE_AGREED", None)
                need = w.need(card, desc, archive, size)

                def usage(path):
                    here = any(p.name.endswith(h.SUFFIX) for p in self.folder_paths())
                    return types.SimpleNamespace(free=need - size*here + more)
                with patch.object(shutil, "disk_usage", usage):
                    status, shown = self.press(True, True)
                self.assertEqual((status, self.active(), self.has_look()), (h.RESTART, "v2", comes), shown)
                self.assertEqual("/get/linnet-2.birdapp" in self.fetched(), comes)
                for tree in (self.flash, self.data):
                    shutil.rmtree(tree)
                    shutil.copytree(saved/tree.name, tree)

    def folder_paths(self):
        folder = self.data/w.FOLDER
        return list(folder.iterdir()) if folder.is_dir() else []

    def test_a_lost_connection_is_not_waited_for_with_every_look(self):
        self.with_looks()
        for name in ("jay", "linnet"):
            put(self.data/"Bird", f"apps/{name}-1.birdapp", b"old")
        Page.status = {f"/get/{name}-2.birdapp": [503]*99 for name in ("jay", "linnet")}
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual(len([p for p in self.fetched() if p.endswith(".birdapp")]), 1)

    def test_b_while_a_look_comes_goes_on_without_it(self):
        self.with_looks()
        Page.hang = "/get/linnet-2.birdapp"
        self.on_show = lambda text: "GETTING THE NEW" in text and self.screen.press_b()
        status, shown = self.press(True, True)
        self.assertEqual((status, self.active(), self.has_look()), (h.RESTART, "v2", False), shown)
        self.assertEqual(self.wifi.read_text().split()[-1], "off")

    # ---- the power ----
    def test_what_the_note_does_not_promise_is_fetched_again(self):
        """After a cut the part can hold rubbish behind the noted byte."""
        path = self.publish()
        Page.breaks = [300000] + [0]*(w.TRIES-1)
        self.press(True, True)
        part, = (self.data/w.FOLDER).glob("*.part")
        note, = (self.data/w.FOLDER).glob("*.note")
        self.assertEqual(part.stat().st_size, len(self.update))  # Every block marked used from the start.
        self.assertEqual(note.read_bytes(), b"%012d\n" % 300000)
        note.write_bytes(b"%012d\n" % 131072)
        with part.open("r+b") as f:
            f.seek(131072)
            f.write(os.urandom(168928))
        Page.asked.clear()
        self.assertEqual(self.press(True, True)[0], h.RESTART)
        self.assertEqual(self.ranges(path), ["bytes=131072-"])
        for torn in (b"", b"0000", b"999999999999\n", b"\0"*13):
            shutil.rmtree(self.data/w.FOLDER, ignore_errors=True)
            put(self.data/w.FOLDER, f"2-{len(self.update)}.part", bytes(len(self.update)))
            put(self.data/w.FOLDER, f"2-{len(self.update)}.note", torn)
            fresh = w.Part(self.data/w.FOLDER, 2, len(self.update))
            fresh.out.close()
            self.assertEqual(fresh.done, 0)

    def test_the_program_ends_at_any_step(self):
        """Die at each change to the card, then press A again until it is in."""
        self.publish()
        saved = self.root/"saved"
        for tree in (self.flash, self.data):
            shutil.copytree(tree, saved/tree.name)
        total = 0
        for operation in ("fsync", "rename", "mkdir", "unlink"):
            for nth in range(1, 100):
                for tree in (self.flash, self.data):
                    shutil.rmtree(tree)
                    shutil.copytree(saved/tree.name, tree)
                child = multiprocessing.get_context("fork").Process(target=self.die_at, args=(operation, nth))
                child.start()
                child.join()
                if child.exitcode == 0:
                    break
                self.assertEqual(child.exitcode, 91)
                total += 1
                with self.subTest(operation=operation, nth=nth):
                    self.assertEqual(self.active(), "v1")
                    self.assertIsNotNone(self.again())
        self.assertGreater(total, 15)

    def die_at(self, operation, nth):
        """Only the download: from the hand-over on it is test-handheld.py's."""
        owner = Path if operation in ("mkdir", "unlink") else os
        original, calls = getattr(owner, operation), 0

        def die(*args, **kwargs):
            nonlocal calls
            calls += 1
            result = original(*args, **kwargs)
            if calls == nth:
                os._exit(91)
            return result
        with patch.object(owner, operation, die), patch.object(os, "execv", side_effect=lambda *a: os._exit(0)):
            h.run(self.card(True, True), [])
        os._exit(92)

    def again(self):
        handed = []

        def execv(python, argv):
            handed.append(argv)
            raise SystemExit
        console = self.card(True, True)
        with patch.object(os, "execv", execv), contextlib.redirect_stdout(io.StringIO()):
            with contextlib.suppress(SystemExit):
                h.run(console, [])
        self.assertTrue(handed, console.console.shown)
        self.assertEqual(Path(handed[0][4]).read_bytes(), self.update)
        return handed


class Release(unittest.TestCase):
    def test_a_release_build_names_the_page_that_the_workflow_fills(self):
        import payload
        with tempfile.TemporaryDirectory() as folder:
            card, rows = Path(folder), []
            (card/"update").mkdir()
            payload.look_online(card, rows)
            size, sha = u.record(card/w.NEWEST)
            self.assertEqual(rows, [["file", w.NEWEST, "644", str(size), sha]])
            url = (card/w.NEWEST).read_text().strip()
        self.assertTrue(url.startswith("https://"))
        site, path = url.split("/birdOS/")
        workflow = (Path(__file__).resolve().parents[3]/".github/workflows/pages.yml").read_text()
        self.assertIn(f"mkdir site/{path.split('/')[0]}", workflow)
        self.assertIn(f"--pattern {path.split('/')[1]}", workflow)


class Buttons(unittest.TestCase):
    def test_only_b_going_down_counts(self):
        import struct
        console = h.Console("/dev/null", Path("/nowhere"))
        console.pad, button = os.pipe()
        event = lambda code, value: struct.pack("<qqHHi", 0, 0, 1, code, value)
        os.write(button, event(h.BTN_A, 1) + event(h.BTN_B, 0))
        self.assertFalse(w.wait(console, None, 0.05))
        os.write(button, event(h.BTN_B, 1))
        self.assertRaises(w.Stopped, w.wait, console, None, 5)


def load_tests(loader, tests, pattern):
    names = [n for n in vars(Wireless) if n.startswith("test_")]  # Not test-handheld.py's again.
    return unittest.TestSuite([*map(Wireless, names), *map(loader.loadTestsFromTestCase, (Release, Buttons))])


if __name__ == "__main__":
    unittest.main()
