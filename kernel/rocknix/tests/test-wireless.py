#!/usr/bin/env python3
"""Updates over Wi-Fi (provision/wireless.py): a real curl against a pretend
release page that breaks off, lies and disappears, on disposable directories."""
import base64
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
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

if sys.platform != "linux" or not all(map(shutil.which, ("openssl", "curl"))):
    print("SKIP: needs Linux, openssl and curl")
    sys.exit(77)

sys.path.insert(0, str(Path(__file__).resolve().parent))
base = importlib.import_module("test-handheld")
h, u, put, built = base.h, base.u, base.put, base.built
from seal import seal  # noqa: E402 (needs the path that test-handheld.py sets)
w = h.wireless


class Page(http.server.BaseHTTPRequestHandler):
    files, asked, status, breaks, ranges, hang, cut = {}, [], {}, [], True, None, None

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
            if cls.breaks and (self.path.endswith(h.SUFFIX) or self.path == cls.cut):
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
                            ("JOBS", self.root/"jobs"), ("STATUS", self.root/"status"),
                            ("CHECKED", self.root/"checked"),
                            ("WAITS", self.root/"waits"), ("STEP", 64 << 10), ("WAIT", 0.02)):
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

    def job(self):
        """What bird-scope runs behind the menu: the download, with no screen."""
        card = self.card()
        card.console = w.Quiet()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = w.fetch_update(card)
        self.said = output.getvalue()
        return status

    def over_wifi(self, *more):
        """Look, download, let the job run, open Updates and install."""
        status, shown = self.press(True, True)
        self.assertEqual((status, (self.root/"jobs/update").exists()), (0, True), shown)
        self.assertEqual(self.job(), 0, self.said)
        (self.root/"jobs/update").unlink()
        return self.press(*(more or (True,)))  # One question, also about what is new.

    # ---- the whole way ----
    def test_look_download_and_install_later(self):
        path = self.publish()
        status, shown = self.press(True, True)  # Look, and download.
        self.assertEqual((status, self.active(), self.folder()), (0, "v1", []), shown)
        self.assertIn("DOWNLOAD IT?", shown[-2])
        self.assertEqual((self.root/"jobs/update").read_text(), "v2\n")
        self.assertEqual([p for p, _, _ in Page.asked], ["/newest"])  # Nothing is downloaded on the screen.
        self.assertEqual(self.wifi.read_text(), "on\noff\n")
        self.assertEqual(self.job(), 0, self.said)
        self.assertIn(f"progress {len(self.update)} {len(self.update)}", self.said)
        self.assertEqual(self.folder(), ["2"+h.SUFFIX])
        self.assertEqual([p for p, _, _ in Page.asked], ["/newest", "/newest", "/get"+path, path])
        self.assertTrue(all(sent["User-Agent"] == "birdOS" for _, _, sent in Page.asked))
        (self.root/"jobs/update").unlink()  # The runner does, after exit 0.
        status, shown = self.press(True)  # Install.
        self.assertEqual((status, self.active(), self.folder()), (h.RESTART, "v2", []), shown)
        self.assertIn("INSTALL THIS UPDATE?", shown[0])
        self.assertEqual(self.press(True, False)[0], 0)  # Keep it, and don't look again.
        self.assertEqual(u.stored_builds(self.data), ["v2"])

    def test_updates_while_it_downloads(self):
        self.publish()
        self.press(True, True)
        put(self.root, "status", b"update\trunning\t42\n")
        status, shown = self.press(False)
        self.assertEqual((status, shown), (0, ["THE NEW VERSION IS DOWNLOADING / 42% / CANCEL THE DOWNLOAD? / A  YES / B  NO"]))
        put(self.root, "status", b"update\twaiting\t42\n")
        self.assertIn("WAITING FOR WI-FI", self.press(False)[1][0])
        self.assertTrue((self.root/"jobs/update").exists())
        put(self.data/w.FOLDER, "2-9.part", b"")
        self.assertIn("THE DOWNLOAD IS CANCELED", self.press(True)[1][-1])
        self.assertEqual((self.folder(), (self.root/"jobs/update").exists()), ([], False))

    def test_a_download_that_failed_can_be_tried_again(self):
        self.publish()
        self.press(True, True)
        put(self.root, "jobs/update", b"v2\n3 0 0\n")
        status, shown = self.press(False)
        self.assertEqual((status, shown[0].split(" / ")[0]), (0, "THE DOWNLOAD DID NOT WORK"), shown)
        self.assertTrue((self.root/"jobs/update").exists())
        status, shown = self.press(True, True, True)  # Try again, look, download.
        self.assertEqual((self.root/"jobs/update").read_text(), "v2\n", shown)

    def test_nothing_is_downloaded_beside_an_unfinished_install(self):
        self.publish()
        self.assertEqual(self.over_wifi()[0], h.RESTART)  # v2 is in, v1 still beside it.
        path = self.publish("v3", 3, 1)
        Page.asked.clear()
        self.assertEqual(self.job(), 65)
        self.assertTrue((self.root/"waits").exists())
        self.assertEqual((Page.asked, self.folder()), ([], []))

    def test_keep_leaves_a_download_alone(self):
        self.publish()
        self.assertEqual(self.over_wifi()[0], h.RESTART)
        for name in ("9-500.part", "9-500.note", "9"+h.SUFFIX):
            put(self.data/w.FOLDER, name, b"x")
        keys = self.card().both_keys("v1")
        u.accept_build(self.flash, self.data, keys)
        self.assertEqual(self.folder(), ["9-500.note", "9-500.part", "9"+h.SUFFIX])

    def test_nothing_is_asked_of_the_network_before_a(self):
        self.publish()
        before = u.inventory(self.flash), u.inventory(self.data)
        self.assertEqual(self.press(False)[0], 0)
        self.assertEqual((Page.asked, self.wifi.exists()), ([], False))
        self.assertEqual((u.inventory(self.flash), u.inventory(self.data)), before)
        self.assertEqual(self.press(True, False)[0], 0)  # Looked, then no.
        self.assertFalse((self.root/"jobs").exists())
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

    def failed(self, words, status=1):
        before = u.inventory(self.flash)
        self.assertEqual(self.job(), status, self.said)
        self.assertIn(words, self.said)
        self.assertEqual((u.inventory(self.flash), self.active()), (before, "v1"))
        if self.wifi.exists():  # Not turned on at all when the card says no first.
            self.assertEqual(self.wifi.read_text().split()[-1], "off")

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
        self.assertIn("DOWNLOAD IT?", shown[-1])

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
                self.failed("damaged download")
                self.assertEqual(self.folder(), [])
        Page.files[path] = real
        self.assertEqual(self.over_wifi()[0], h.RESTART)

    def test_a_flipped_bit_is_found_at_install(self):
        """Every byte is checked again when it is used: the card may have been in a
        computer since the download. The file must not stay in the way."""
        path = self.publish()
        real = self.update
        self.assertEqual(self.job(), 0, self.said)
        whole = self.data/w.FOLDER/("2"+h.SUFFIX)
        with zipfile.ZipFile(io.BytesIO(real)) as archive:
            at = archive.getinfo("runtime/"+u.SYSTEM).header_offset + 5000
        with whole.open("r+b") as f:
            f.seek(at)
            f.write(bytes([real[at] ^ 1]))
        status, shown = self.press(True)
        self.assertEqual((status, self.active()), (1, "v1"), shown)
        self.assertEqual(self.folder(), [])
        self.assertFalse((self.data/"Bird/incoming/update").exists())
        self.assertEqual(self.over_wifi()[0], h.RESTART)

    def test_a_card_that_needs_checking_gets_nothing(self):
        self.publish()
        self.faults = [("cross", 1, "a", "b")]
        with patch.object(h.card_map, "say", lambda fault: "two files on one block"):
            self.failed("the card needs checking")
        self.assertEqual((Page.asked, self.folder()), ([], []))
        self.faults = []
        self.assertEqual(self.job(), 0, self.said)
        self.faults = [("cross", 1, "a", "b")]  # Looked over once a start.
        self.assertEqual(self.job(), 0, self.said)

    # ---- the network ----
    def test_a_connection_that_breaks_goes_on(self):
        path = self.publish()
        Page.breaks = [100000, 0, 0, 250000, 1]
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(self.ranges(path), [None, "bytes=100000-", "bytes=100000-", "bytes=100000-",
                                             "bytes=350000-", "bytes=350001-"])

    def test_a_server_that_only_starts_from_the_front(self):
        path = self.publish()
        Page.breaks, Page.ranges = [100000], False
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(len(self.ranges(path)), 3)

    def test_a_lost_connection_keeps_what_came(self):
        path = self.publish()
        Page.breaks = [200000] + [0]*(w.TRIES-1)
        self.failed("connection was lost", 75)
        self.assertEqual(len(self.folder()), 2)
        Page.asked.clear()
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(self.ranges(path), ["bytes=200000-"])

    def test_a_busy_or_empty_server(self):
        path = self.publish()
        Page.status = {"/newest": [503, 500], path: [502]}
        self.assertEqual(self.press(True, False)[0], 0)
        Page.status = {"/newest": [503]*w.TRIES}
        self.refused_online("server has a problem")
        Page.status = {"/newest": [503]*w.TRIES}
        self.failed("server has a problem", 75)
        Page.status = {path: [404]}
        self.failed("not there any more")
        Page.status = {}
        self.assertEqual(self.job(), 0, self.said)

    def test_a_certificate_refused_for_its_dates_blames_the_clock(self):
        self.publish()
        fake = self.root/"curl"
        for said, words in (("certificate is not yet valid", "clock is wrong. wait a minute on wi-fi"),
                            ("certificate has expired", "clock is wrong. wait a minute on wi-fi"),
                            ("unable to get local issuer certificate", "the clock may be wrong")):
            put(self.root, "curl", f"#!/bin/sh\necho 'curl: (60) SSL certificate problem: {said}' >&2\n"
                "printf 000 >&2\nexit 60\n".encode())
            fake.chmod(0o755)
            with self.subTest(said), patch.object(w, "CURL", str(fake)):
                self.refused_online(words)
                self.failed(words, 75)

    def test_no_wifi(self):
        self.publish()
        for status, words in ((69, "no wi-fi"), (75, "no wi-fi connection"), (78, "join wi-fi in settings > network > wi-fi")):
            self.phone(status=status)
            shown = self.press(True)[1]
            self.assertIn(words, shown[-1])
            self.assertEqual(self.job(), 75 if status == 75 else 1, self.said)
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
        self.assertEqual((self.folder(), (self.root/"jobs").exists()), ([], False))

    def test_low_battery_and_a_full_card(self):
        path = self.publish()
        full = shutil._ntuple_diskusage(1 << 30, 1 << 30, 1 << 20)
        with patch.object(h.shutil, "disk_usage", lambda path: full):
            self.refused_online("free up")
        with patch.object(w.shutil, "disk_usage", lambda path: full):
            self.failed("the card is full")
        self.assertEqual((self.folder(), self.ranges(path)), ([], []))
        # With the space held back for saves there is enough: it goes with the download, not with the question.
        room = self.data/u.ROOM
        put(self.data, u.ROOM, b"")
        os.truncate(room, 2*h.SPARE)
        usage = shutil.disk_usage(self.data)
        with patch.object(w.shutil, "disk_usage", lambda path: full if room.exists() else usage):
            self.assertIn("IT DOWNLOADS", self.press(True, True)[1][-1])
            self.assertTrue(room.exists())
            self.assertEqual(self.job(), 0, self.said)
        self.assertFalse(room.exists())
        put(self.root, "power/capacity", b"25\n")  # Downloading is the runner's floor. Installing needs more.
        status, shown = self.press(True)
        self.assertEqual((status, self.active()), (1, "v1"), shown)
        self.assertIn("charge the battery", shown[-1])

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

    def test_a_newer_release_replaces_half_of_an_older_one(self):
        self.publish()
        Page.breaks = [200000] + [0]*(w.TRIES-1)
        self.job()
        path = self.publish("v3", 3, 1)
        self.assertEqual(self.over_wifi()[0], h.RESTART)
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

    def test_new_parts_are_offered_at_install(self):
        for release, number, needs, extras, answers, held in (
                ("v2", 2, {"books": []}, (), (), ["books"]),
                ("v3", 3, {"books": [], "ds": []}, ("ds",), (False,), ["books"]),
                ("v4", 4, {"arcade": [], "books": [], "ds": []}, ("arcade", "ds"), (True,), ["arcade", "books"])):
            self.publish(release, number, number-1, needs=needs, extras=extras)
            status, shown = self.over_wifi(*answers)
            self.assertEqual(status, h.RESTART, shown)
            said = [n for n, text in enumerate(shown) if "NEW IN THIS VERSION" in text]
            self.assertEqual(len(said), len(answers), shown)
            if answers:
                self.assertIn({"v3": "Nintendo DS", "v4": "Arcade"}[release], shown[said[0]])
            self.assertEqual(sorted(p.stem for p in (self.data/"Bird/runtime"/release/"packs").iterdir()), held)
            self.press(True, False)  # Keep it.

    def test_chosen_parts_come_over_wifi_too(self):
        needs = {"books": [], "ports": []}
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\n-compat32\n-ports\n")
        self.publish(needs=needs)
        self.assertEqual(self.over_wifi()[0], h.RESTART)
        self.press(True, False)  # Keep it.
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\nports\n-compat32\n")
        status, shown = self.over_wifi()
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
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(self.fetched(), ["/newest", "/get"+path, path, "/get/linnet-2.birdapp"])
        self.assertEqual(self.press(True)[0], h.RESTART)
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
                Page.files["/get/linnet-2.birdapp"] = body
                if body is None:
                    del Page.files["/get/linnet-2.birdapp"]
                Page.status = {"/get/linnet-2.birdapp": status}
                self.assertEqual(self.job(), 0, self.said)
                status, shown = self.press(True)
                self.assertEqual((status, self.active(), self.has_look()), (h.RESTART, "v2", False), shown)
                self.assertEqual(self.folder(), [])
        # Later: only the look, never the file again. It was fetched for this build, which is the newest.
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
                need = w.need(card, desc, archive, size)

                def usage(path):
                    here = any(p.name.endswith(h.SUFFIX) for p in self.folder_paths())
                    return types.SimpleNamespace(free=need - size*here + more)
                with patch.object(shutil, "disk_usage", usage):
                    self.assertEqual(self.job(), 0, self.said)
                    status, shown = self.press(True)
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
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(len([p for p in self.fetched() if p.endswith(".birdapp")]), 1)

    def test_b_while_a_look_comes_goes_on_without_it(self):
        """A card that has the new build already asks for its look on the screen."""
        self.with_looks()
        Page.files["/get/linnet-2.birdapp"], good = b"", Page.files["/get/linnet-2.birdapp"]
        self.assertEqual(self.over_wifi()[0], h.RESTART)
        self.press(True, False)  # Keep it.
        Page.files["/get/linnet-2.birdapp"] = good
        Page.hang = "/get/linnet-2.birdapp"
        self.on_show = lambda text: "GETTING THE NEW" in text and self.screen.press_b()
        status, shown = self.press(True, True)
        self.assertEqual(self.has_look(), False, shown)
        self.assertEqual(self.wifi.read_text().split()[-1], "off")

    # ---- the power ----
    def test_what_the_note_does_not_promise_is_fetched_again(self):
        """After a cut the part can hold rubbish behind the noted byte."""
        path = self.publish()
        Page.breaks = [300000] + [0]*(w.TRIES-1)
        self.job()
        part, = (self.data/w.FOLDER).glob("*.part")
        note, = (self.data/w.FOLDER).glob("*.note")
        self.assertEqual(part.stat().st_size, len(self.update))  # Every block marked used from the start.
        self.assertEqual(note.read_bytes(), b"%012d\n" % 300000)
        note.write_bytes(b"%012d\n" % 131072)
        with part.open("r+b") as f:
            f.seek(131072)
            f.write(os.urandom(168928))
        Page.asked.clear()
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(self.ranges(path), ["bytes=131072-"])
        for torn in (b"", b"0000", b"999999999999\n", b"\0"*13):
            shutil.rmtree(self.data/w.FOLDER, ignore_errors=True)
            put(self.data/w.FOLDER, f"2-{len(self.update)}.part", bytes(len(self.update)))
            put(self.data/w.FOLDER, f"2-{len(self.update)}.note", torn)
            fresh = w.Part(self.data/w.FOLDER, 2, len(self.update))
            fresh.out.close()
            self.assertEqual(fresh.done, 0)

    def test_the_job_ends_at_any_step(self):
        """Killed at each change to the card, as a game start does, and run again."""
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
                (self.root/"checked").unlink(missing_ok=True)
                child = multiprocessing.get_context("fork").Process(target=self.die_at, args=(operation, nth))
                child.start()
                child.join()
                if child.exitcode == 0:
                    break
                self.assertEqual(child.exitcode, 91)
                total += 1
                with self.subTest(operation=operation, nth=nth):
                    self.assertEqual(self.active(), "v1")
                    self.assertEqual(self.job(), 0, self.said)
                    self.assertEqual((self.data/w.FOLDER/("2"+h.SUFFIX)).read_bytes(), self.update)
        self.assertGreater(total, 10)

    def die_at(self, operation, nth):
        owner = Path if operation in ("mkdir", "unlink") else os
        original, calls = getattr(owner, operation), 0

        def die(*args, **kwargs):
            nonlocal calls
            calls += 1
            result = original(*args, **kwargs)
            if calls == nth:
                os._exit(91)
            return result
        with patch.object(owner, operation, die):
            os._exit(0 if self.job() == 0 else 92)


class Testers(Wireless):
    """A tester's card (docs/ONE_BUILD_UPDATE.md, "A testers' channel"): encrypted files, pieces of 64 KB here."""
    KEY = bytes(range(32))
    PIECE = 64 << 10

    def setUp(self):
        super().setUp()
        patcher = patch.object(w, "PIECE", self.PIECE)
        patcher.start()
        self.addCleanup(patcher.stop)

    def room(self):
        return self.data/w.CHANNEL

    def seal(self, name, data):
        return seal(self.KEY, name, data)

    def publish(self, release="v2", number=2, follows=1, **kwargs):
        super().publish(release, number, follows, **kwargs)
        self.room().parent.mkdir(parents=True, exist_ok=True)
        words = f"bird-testers 1 {self.site}/t/ {base64.urlsafe_b64encode(self.KEY).decode().rstrip('=')}"
        self.room().write_bytes(words.encode().ljust(511)+b"\n")
        count = -(-len(self.update)//self.PIECE)
        self.pieces = [self.seal(f"update {number} {n} {count}", self.update[n*self.PIECE:(n+1)*self.PIECE])
                       for n in range(count)]
        newest = self.root/"newest"
        newest.unlink()
        self.assertIsNone(h.main(["announce", str(self.root/f"birdOS-{release}{h.SUFFIX}"),
                                  f"{self.site}/t/update-{number}", str(newest)]))
        with zipfile.ZipFile(newest, "a") as z:
            z.writestr("news", "Sound comes back after sleep")
        Page.files = {"/t/newest": self.seal("newest", newest.read_bytes()),
                      f"/t/update-{number}": b"".join(self.pieces)}
        return f"/t/update-{number}"

    def test_the_card_looks_at_its_own_place_and_installs(self):
        path = self.publish()
        status, shown = self.press(True, True)
        self.assertIn("SOUND COMES BACK AFTER SLEEP", shown[-2])
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual([p for p, _, _ in Page.asked], ["/t/newest", "/t/newest", path])
        self.assertEqual((self.data/w.FOLDER/("2"+h.SUFFIX)).read_bytes(), self.update)
        (self.root/"jobs/update").unlink()
        self.assertEqual(self.press(True)[0], h.RESTART)

    def test_a_download_goes_on_at_a_whole_piece(self):
        path = self.publish()
        self.press(True, True)
        with patch.object(w, "TRIES", 1):
            Page.breaks, Page.cut = [2*(self.PIECE+w.SEAL)+100], path
            self.job()
        self.assertEqual(self.job(), 0, self.said)
        self.assertEqual(self.ranges(path)[-1], f"bytes={2*(self.PIECE+w.SEAL)}-")
        self.assertEqual((self.data/w.FOLDER/("2"+h.SUFFIX)).read_bytes(), self.update)

    def test_a_changed_byte_a_swapped_piece_and_a_cut_piece_are_refused(self):
        path = self.publish()
        whole = Page.files[path]
        self.press(True, True)
        first, second = self.pieces[0], self.pieces[1]
        for name, body in (("changed", whole[:100]+bytes([whole[100] ^ 1])+whole[101:]),
                           ("swapped", second+first+b"".join(self.pieces[2:])),
                           ("cut", whole[:-500])):
            with self.subTest(name):
                Page.files[path] = body
                self.assertEqual(self.job(), 1, self.said)
                self.assertIn("damaged download", self.said)
                self.assertEqual(self.folder(), [])

    def test_a_changed_link_is_said_as_such(self):
        self.publish()
        Page.files["/t/newest"] = seal(bytes(32), "newest", b"sealed for another link")
        self.refused_online("the link has changed, ask for a new one")
        self.failed("the link has changed")

    def test_a_missing_release_is_not_called_up_to_date(self):
        self.publish()
        del Page.files["/t/newest"]
        shown = self.refused_online("the updates page can't be found right now")
        self.assertNotIn("THERE IS NO NEWER VERSION", " ".join(shown))
        self.failed("updates page can't be found", 75)

    def test_leaving_the_channel(self):
        self.publish()
        put(self.root, "jobs/none", b"")
        status, shown = self.press(False, True)  # X, and yes.
        self.assertIn("X  LEAVE TESTERS' UPDATES", shown[0])
        self.assertIn("YOU LEFT", shown[-1])
        self.assertEqual(self.room().read_bytes(), b" "*511+b"\n")
        self.assertEqual((w.channel(self.card()), Page.asked), (None, []))

    def test_a_blank_room_is_no_channel(self):
        self.room().parent.mkdir(parents=True, exist_ok=True)
        for body in (b" "*511+b"\n", b"bird-testers 2 https://x y\n", b"\xff"*512):
            self.room().write_bytes(body)
            self.assertIsNone(w.channel(self.card()))


class Downloads(unittest.TestCase):
    """Manage > Software > Downloads: the list, pause and cancel."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name, value in (("JOBS", self.root/"jobs"), ("STATUS", self.root/"status")):
            patcher = patch.object(w, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        put(self.root, "jobs/update", b"v2\n")
        put(self.root, "jobs/app-clock", b"all\n1 0 0\n")
        put(self.root, "data/Bird/apps/installed.tsv", b"bird-apps 1\napp\tclock\t1\t1.0\t5\tClock\nend\t1\n")
        put(self.root, "data/Bird/update/2-9.part", b"x")
        put(self.root, "status", b"update\trunning\t42\n")

    def use(self, *steps, yes=True, left=False):
        """Open the screen and press; each step is one look at the buttons."""
        steps, shown, ran = [[code] for code in steps]+[[w.B]], [], []
        pipe = os.pipe()
        self.addCleanup(lambda: [os.close(end) for end in pipe])
        os.write(pipe[1], b"x")
        console = SimpleNamespace(pad=pipe[0], drain=lambda: None, show=lambda *lines: shown.append(lines),
                                  presses=lambda: steps.pop(0), ask=lambda *lines: yes, left=left)
        card = SimpleNamespace(console=console, data=self.root/"data")
        with patch.object(w.subprocess, "Popen", lambda args, **kwargs: ran.append(args[2])), \
                patch.object(w.subprocess, "run", lambda args, **kwargs: ran.append(args[2])):
            self.assertEqual(w.downloads(card, "scope", "release"), 0)
        return shown, ran

    def job(self, name):
        path = self.root/"jobs"/name
        return path.read_text() if path.exists() else None

    def test_the_list_pause_go_on_and_cancel(self):
        shown, ran = self.use()
        self.assertEqual(shown[0][2:4], ("> CLOCK  WAITS ITS TURN <", "NEW VERSION  42%"))
        self.assertEqual(ran, ["run"])
        for lines in shown:
            self.assertTrue(all(len(line) <= 40 for line in lines), lines)
        shown, ran = self.use(w.A)
        self.assertEqual((self.job("app-clock"), ran), ("all\n0 0 1\n", ["run", "stop", "run"]))
        self.assertIn("A  GO ON", shown[-1][-1])
        self.use(w.A)
        self.assertEqual(self.job("app-clock"), "all\n0 0 0\n")
        self.use(w.DOWN, w.X, yes=False)
        self.assertEqual(self.job("update"), "v2\n")
        # Select + Start at the question: out of the list, not back to it.
        shown, _ = self.use(w.DOWN, w.X, w.DOWN, yes=False, left=True)
        self.assertEqual((len(shown), self.job("update")), (2, "v2\n"))
        shown, _ = self.use(w.DOWN, w.X)
        self.assertEqual((self.job("update"), (self.root/"data/Bird/update").exists()), (None, False))
        self.use(w.X)  # The last one: the page goes with it.
        self.assertEqual(self.use()[0], [])

    def test_a_failed_one_is_tried_again(self):
        put(self.root, "jobs/app-clock", b"all\n3 0 0\n")
        shown, _ = self.use(w.A)
        self.assertIn("A  TRY AGAIN", shown[0][-1])
        self.assertLessEqual(len(shown[0][-1]), 40)
        self.assertEqual(self.job("app-clock"), "all\n0 0 0\n")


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
    testers = [n for n in vars(Testers) if n.startswith("test_")]
    return unittest.TestSuite([*map(Wireless, names), *map(Testers, testers),
                               *map(loader.loadTestsFromTestCase, (Release, Buttons))])


if __name__ == "__main__":
    unittest.main()
