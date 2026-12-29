#!/usr/bin/env python3
"""Choosing an added menu (provision/themes.py) on disposable cards, with the
updater and the rescue tool that have to live with it."""
import contextlib
import errno
import importlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

if not shutil.which("cpio"):
    print("SKIP: needs cpio")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import offline as u
import themes as t
import handheld as h

console = importlib.import_module("test-handheld")
rescue = importlib.import_module("test-bird-rescue")
put = console.put
spec = importlib.util.spec_from_file_location("app", Path(__file__).resolve().parents[3]/"tools/apps/app.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

APP = ("birdapp\t1\nid\t{0}\nnumber\t{1}\nversion\t1\nname\tPlain\nabout\tA test menu\nlicense\tGPL-2.0-or-later\n"
       "source\thttps://example.org/plain\nstart\tscreen\tbin/menu\nrow\tmanage.appearance.themes\tPLAIN\nmenu\t{2}\n")
CUT = 91


def program(text):
    """The head of a static AArch64 ELF file: nothing here runs it."""
    return b"\x7fELF\2\1".ljust(16, b"\0") + struct.pack("<HHIQQQIHHHHHH", 2, 183, 1, 0, 64, 0, 0, 64, 56, 0, 0, 0, 0) + text


def unpacked(archive, into):
    """As Linux sees it: every part over the one before."""
    into.mkdir()
    for _, body in t.pieces(u.apart(archive)[0]):
        subprocess.run(["cpio", "-idmu", "--quiet"], cwd=into, input=body, check=True, stderr=subprocess.DEVNULL)
    return {p.relative_to(into).as_posix(): (p.read_bytes(), p.stat().st_mode & 0o777)
            for p in into.rglob("*") if p.is_file()}


class Themes(console.Handheld):
    # Its own cases are run by test-handheld.py.
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.apps = cls.other  # The apps key: never one of the build's.
        cls.tool = rescue.build_host(cls.trusted, Path(cls.temp.name)/"tool")

    def setUp(self):
        super().setUp()
        for name in ("home", "copies"):
            (self.root/name).mkdir()
        boot = self.flash/"bird-releases/v1"
        self.plain = (boot/u.SELECTOR).read_bytes()
        self.folders = {}
        patcher = patch.object(t, "mounted", lambda theme: self.folders[theme])
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("use", "renew"):
            f = getattr(t, name)
            kwargs = dict(f.__kwdefaults__, folder=lambda theme: self.folders[theme])
            patcher = patch.object(f, "__kwdefaults__", kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)

    def theme(self, name="plain", number=1, *, contract="1", key=None, files=None):
        """Install one, as app.py packs it and the store lists it."""
        source = self.root/f"home/{name}-{number}"
        put(source, "app.tsv", APP.format(name, number, "1").encode())
        put(source, "bin/menu", program(b"later"))
        os.chmod(source/"bin/menu", 0o755)
        put(source, "LICENSES/GPL", b"text")
        put(source, "early/menu", program(f"{name} {number}".encode()))
        put(source, "early/first.xrgb", bytes([number])*5000)
        for path, body in (files or {}).items():
            put(source, path, body)
        app = A.load(source) if not files else A.parse((source/"app.tsv").read_text())
        early = {p.name: p.read_bytes() for p in (source/"early").iterdir()}
        folder = self.root/f"copies/{name}-{number}"
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(source, folder)
        text = t.listing(name, number, early, t.contract(contract))
        (folder/"early.tsv").write_bytes(text)
        (folder/"early.sig").write_bytes(A.signature(text, key or self.key))
        self.folders[name] = folder
        self.apps_list = getattr(self, "apps_list", {})
        self.apps_list[name] = A.installed(app, 1000)
        self.write_list()
        return folder

    def write_list(self):
        lines = [line for app in self.apps_list.values() for line in app]
        put(self.data, "Bird/apps/installed.tsv",
            ("bird-apps 1\n" + "".join(x+"\n" for x in lines) + f"end\t{len(lines)}\n").encode())

    def use(self, theme="plain", release="v1"):
        t.use(self.flash, self.data, release, theme, self.root/"run")

    def started(self, release="v1"):
        """The theme the card starts with, after checking what the loader would read."""
        self.assertEqual(u.installed_build(self.flash, self.data, self.trusted)["release"], release)
        text = (self.flash/u.SELECTOR).read_text()
        path, = [line.split()[1] for line in text.splitlines() if line.split()[0] == "INITRD"]
        archive, late = u.apart((self.flash/path[1:]).read_bytes())
        # Linux finds its late part from the end of this file, whatever the start holds.
        self.assertEqual(late, u.apart((self.flash/f"bird-releases/{release}"/t.ARCHIVE).read_bytes())[1])
        self.assertEqual(late is not None, release == "v1")
        whole = {name: body for part in t.pieces(archive) for name, body in t.entries(part[1])}
        self.assertIn("init", whole)
        self.assertIn(t.MENU, whole)
        chosen = t.chosen(self.flash)
        if chosen is None:
            self.assertEqual(path, f"/bird-releases/{release}/{t.ARCHIVE}")
        return chosen

    def refused(self, why, *args, **kwargs):
        before = u.inventory(self.flash)
        with self.assertRaisesRegex(ValueError, why):
            self.use(*args, **kwargs)
        self.assertEqual(u.inventory(self.flash), before)

    def test_only_the_menu_changes_in_the_start(self):
        boot = self.flash/"bird-releases/v1"
        signed = (boot/t.ARCHIVE).read_bytes()
        self.theme()
        self.use()
        self.assertEqual(self.started(), ("plain", "1"))
        ours = unpacked(signed, self.root/"a")
        now = unpacked((self.flash/"bird-menu/v1/plain-1.cpio.gz").read_bytes(), self.root/"b")
        self.assertEqual(now.pop("opt/bird/bird-launcher"), (program(b"plain 1"), 0o755))
        self.assertEqual(now.pop("opt/bird/theme/first.xrgb"), (b"\1"*5000, 0o644))
        for name in t.OURS:
            ours.pop(name)
        self.assertEqual(now, ours)
        # The tools' part is the build's, byte for byte.
        first = t.pieces(u.apart(signed)[0])[0][0]
        self.assertTrue((self.flash/"bird-menu/v1/plain-1.cpio.gz").read_bytes().startswith(first))
        self.assertEqual((boot/t.ARCHIVE).read_bytes(), signed)
        text = (self.flash/u.SELECTOR).read_bytes()
        self.assertEqual(text.replace(b"/bird-menu/v1/plain-1.cpio.gz", b"/bird-releases/v1/bird-initramfs.cpio.gz"),
                         self.plain)

    def test_a_theme_leaves_the_screen_alone(self):
        self.with_panel2()
        self.plain = (self.flash/"bird-releases/v1"/u.PANEL2).read_bytes()
        put(self.flash, u.SELECTOR, self.plain)
        self.theme()
        self.use()
        self.assertEqual((self.started(), u.start_file(self.flash)), (("plain", "1"), u.PANEL2))
        self.copy("v2", 2, 1, panel2=True)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.started("v2"), u.start_file(self.flash)), (("plain", "1"), u.PANEL2))
        t.leave(self.flash, self.data, "v2", self.root/"run")
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), (self.flash/"bird-releases/v2"/u.PANEL2).read_bytes())

    def test_a_theme_and_the_card_speed_leave_each_other_alone(self):
        self.with_panel2(False, speeds=True)
        self.theme()
        fast = u.FASTER[u.SELECTOR]
        u.card_speed(self.flash, self.data, self.pub, True)
        self.use()
        self.assertEqual((self.started(), u.start_file(self.flash)), (("plain", "1"), fast))
        for want in (False, True):
            u.card_speed(self.flash, self.data, self.pub, want)
            self.assertEqual((self.started(), u.start_file(self.flash)), (("plain", "1"), fast if want else u.SELECTOR))
        self.copy("v2", 2, 1, speeds=True)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.started("v2"), u.start_file(self.flash)), (("plain", "1"), fast))
        t.leave(self.flash, self.data, "v2", self.root/"run")
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), (self.flash/"bird-releases/v2"/fast).read_bytes())

    def test_both_selectors_say_the_same_and_a_waiting_update_refuses(self):
        self.theme()
        second = self.flash/u.SECOND
        second.write_bytes((self.flash/u.SELECTOR).read_bytes())
        self.use()
        self.assertEqual(second.read_bytes(), (self.flash/u.SELECTOR).read_bytes())
        second.write_bytes((self.flash/u.SELECTOR).read_bytes().replace(b"v1", b"v2"))  # An update waits.
        with self.assertRaisesRegex(ValueError, "restart first"):
            self.use()

    def test_back_to_ours_leaves_nothing(self):
        before = u.inventory(self.flash)
        self.theme()
        self.use()
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.assertEqual(u.inventory(self.flash), before)
        self.assertFalse((self.flash/u.THEMES).exists())

    def test_a_looks_own_sounds(self):
        def wav(values, rate=48000):
            data = struct.pack(f"<{len(values)}h", *values)
            form = struct.pack("<HHIIHH", 1, 1, rate, rate*2, 2, 16)
            return (b"RIFF" + struct.pack("<I", 36+len(data)) + b"WAVEfmt " + struct.pack("<I", 16) + form
                    + b"data" + struct.pack("<I", len(data)) + data)

        kept = self.data/t.STATE/t.SOUND_FILE
        (self.data/t.STATE).mkdir(parents=True, exist_ok=True)
        self.theme(files={"sounds/move.wav": wav([100, -32768]), "sounds/extra2.wav": wav([7]*3)})
        self.use()
        content = kept.read_bytes()
        # A menu chosen since that never drew: the supervisor asks for this one again.
        kept.write_bytes(b"the other menu's")
        self.assertEqual(self.write_behind("plain"), 0)
        self.assertEqual(kept.read_bytes(), content)
        magic, name, *counts = struct.unpack("<8s24s9I", content[:68])
        self.assertEqual((magic, name.rstrip(b"\0"), counts), (b"BSOUNDS1", b"plain", [2, 0, 0, 0, 0, 0, 3, 0, 0]))
        self.assertEqual(struct.unpack("<5h", content[68:]), (25, -8192, 7, 7, 7))  # capped, all by the same amount
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.assertFalse(kept.exists())
        # Sounds that don't fit the rules never stop a look: ours play.
        for bad in ({"sounds/move.wav": wav([1]*7201)}, {"sounds/open.wav": wav([1], 44100)},
                    {"sounds/open.wav": b"RIFF"}, {"sounds/boom.wav": wav([1])}):
            folder = self.theme("other", 7, files=bad)
            with self.assertRaises(ValueError):
                t.sound_bank(folder, "other")
            self.use("other")
            self.assertEqual(self.started(), ("other", "7"))
            self.assertFalse(kept.exists())
            shutil.rmtree(self.root/"home/other-7")
        with self.assertRaisesRegex(A.Bad, "too long"):
            A.look_early(self.theme("third", 1, files={"sounds/back.wav": wav([1]*19201)}), {"id": "third"})

    def test_from_one_theme_to_another(self):
        self.theme()
        self.theme("other", 7)
        self.use()
        self.use("other")
        self.assertEqual(self.started(), ("other", "7"))
        self.assertEqual([p.name for p in (self.flash/"bird-menu/v1").iterdir()], ["other-7.cpio.gz"])

    def test_no_theme_gets_past_the_builds_own_key(self):
        self.theme(key=self.apps)
        self.refused("signature")
        folder = self.theme()
        (folder/"early/menu").write_bytes(program(b"plain 2"))
        self.refused("damaged")
        folder = self.theme()
        (folder/"early/first.xrgb").unlink()
        self.refused("regular file")
        self.theme(contract="2")
        self.refused("another version")
        # A signed list of another package or number.
        self.theme("other", 1)
        self.theme()
        self.folders["plain"] = self.folders["other"]
        self.refused("damaged")
        self.theme("plain", 2)
        self.folders["plain"] = self.root/"copies/plain-1"
        self.refused("damaged")
        self.refused("not installed", "nowhere")

    def test_a_signed_list_can_not_name_another_place(self):
        for name in ("../init", "a/b", ".hidden", "opt/bird/bird-release-verify", ""):
            folder = self.theme()
            text = t.listing("plain", 1, {"menu": (folder/"early/menu").read_bytes(), name: b"x"})
            (folder/"early.tsv").write_bytes(text)
            (folder/"early.sig").write_bytes(A.signature(text, self.key))
            self.refused("damaged")

    def test_size_and_room(self):
        self.theme(files={"early/noise": os.urandom(t.GROWTH_LIMIT + 4096)})
        self.refused("too big")
        shutil.rmtree(self.root/"home/plain-1")
        self.theme()
        usage = shutil.disk_usage(self.flash)
        with patch.object(shutil, "disk_usage", lambda path: usage._replace(free=u.MARGIN)):
            self.refused("no room")
        self.use()

    def test_a_selector_that_says_anything_else_is_damaged(self):
        self.theme()
        self.use()
        good = (self.flash/u.SELECTOR).read_text()
        for bad in (good.replace("quiet", "quiet init=/bin/sh") if "quiet" in good else good + "  # more\n",
                    good.replace("plain-1", "../plain-1"), good.replace("/bird-menu/v1/", "/bird-menu/v2/"),
                    good.replace("plain-1.cpio.gz", "plain-1.cpio.gz x"), good.replace("plain-1", "plain"),
                    good.replace("plain-1", "plain-2"),
                    good.replace("INITRD /bird-menu", "INITRD /bird-menu/v1/plain-1.cpio.gz\n  INITRD /bird-menu")):
            self.assertNotEqual(bad, good)
            (self.flash/u.SELECTOR).write_text(bad)
            with self.assertRaises(ValueError):
                u.installed_build(self.flash, self.data, self.trusted)
        (self.flash/u.SELECTOR).write_text(good)
        self.assertEqual(self.started(), ("plain", "1"))
        # An unreadable selector may still name an archive: nothing is deleted.
        (self.flash/u.SELECTOR).write_text("")
        u.tidy(self.flash)
        self.assertTrue((self.flash/"bird-menu/v1/plain-1.cpio.gz").exists())
        (self.flash/u.SELECTOR).write_text(good)

    def cuts(self, act, allowed):
        """Stop at every change of act. Each card starts whole, and act then works."""
        count = 0
        saved = self.root/"saved"
        shutil.copytree(self.flash, saved)
        asked = self.data/t.CHOSEN_LOOK
        look = asked.read_bytes() if asked.exists() else None
        for nth in range(1, 200):
            if look:
                asked.write_bytes(look)
            shutil.rmtree(self.flash)
            shutil.copytree(saved, self.flash)
            sys.stdout.flush()
            pid = os.fork()
            if not pid:
                left = [nth]

                def cut(f):
                    def call(*args, **kwargs):
                        left[0] -= 1
                        if not left[0]:
                            os._exit(CUT)
                        return f(*args, **kwargs)
                    return call
                os.replace, os.fsync = cut(os.replace), cut(os.fsync)
                Path.unlink, Path.rmdir, Path.mkdir = cut(Path.unlink), cut(Path.rmdir), cut(Path.mkdir)
                try:
                    act()
                except BaseException as error:
                    print(error, flush=True)
                    os._exit(1)
                os._exit(0)
            status = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
            if t.welcoming(self.flash):
                self.assertTrue(asked.exists(), "the first program must know the theme")
                self.assertIn("welcome", allowed)
            else:
                self.assertIn(self.started(), allowed)
            if not status:
                break
            self.assertEqual(status, CUT)
            count += 1
            act()
            self.assertEqual(self.started(), allowed[-1])
            self.assertFalse(list(self.flash.rglob(u.SCRATCH)) + list(self.flash.rglob(u.GAP)))
            self.assertLessEqual(len(list(self.flash.rglob("bird-menu/*/*"))), 1)
        self.assertGreater(count, 8)

    def test_power_cuts(self):
        self.theme()
        self.theme("other", 7)
        self.cuts(self.use, [None, ("plain", "1")])
        shutil.rmtree(self.root/"saved")
        self.cuts(lambda: self.use("other"), [("plain", "1"), ("other", "7")])
        shutil.rmtree(self.root/"saved")
        self.cuts(lambda: t.leave(self.flash, self.data, "v1", self.root/"run"), [("other", "7"), None])

    def first_program(self, look=b"plain"):
        """A new card as the page writes it: the program that flies the welcome's quail in is
        what starts, and CHOSEN_LOOK names the theme."""
        self.use()
        path = self.flash/u.THEMES/"v1"
        (path/"plain-1.cpio.gz").rename(path/"welcome-1.cpio.gz")
        selector = self.flash/u.SELECTOR
        selector.write_bytes(selector.read_bytes().replace(b"/plain-1.", b"/welcome-1."))
        put(self.data, t.CHOSEN_LOOK, look.ljust(31) + b"\n")
        self.assertTrue(t.welcoming(self.flash))
        self.assertIsNone(t.chosen(self.flash))

    def test_the_theme_takes_the_first_programs_place(self):
        self.theme()
        pending = self.data/t.CHOSEN_LOOK
        self.use()
        archive = self.flash/u.THEMES/"v1/plain-1.cpio.gz"
        chosen_here = archive.read_bytes()
        t.leave(self.flash, self.data, "v1", self.root/"run")

        def run(*words):
            card = self.card(True)
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(t.run(card, list(words)), 0, (said.getvalue(), card.console.shown))
        # At the first power off or restart. A low battery only puts it off.
        self.first_program()
        put(self.root, "power/capacity", b"5\n")
        run("start")
        self.assertTrue(t.welcoming(self.flash) and pending.exists())
        put(self.root, "power/capacity", b"80\n")
        run("start")
        self.assertEqual(self.started(), ("plain", "1"))
        self.assertFalse(pending.exists())
        self.assertEqual(archive.read_bytes(), chosen_here, "the archive is what choosing the theme gives")
        # Or beside the first menu that stays up (`home`), with the same result.
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.first_program()
        t.update_home(self.card(True))
        self.assertEqual((self.started(), pending.exists()), (("plain", "1"), False))
        self.assertEqual(archive.read_bytes(), chosen_here)
        # No theme chosen, or one that isn't there: the signed start.
        for look in (b"", b"gone"):
            t.leave(self.flash, self.data, "v1", self.root/"run")
            self.first_program(look)
            t.update_home(self.card(True))
            self.assertIsNone(self.started(), look)
            self.assertFalse(t.welcoming(self.flash))
        # A new build's renewal does the same.
        self.first_program()
        self.assertIsNone(t.renew(self.flash, self.data, "v1", self.root/"run"))
        self.assertEqual(self.started(), ("plain", "1"))

    def test_a_theme_that_keeps_failing_is_given_up(self):
        self.theme()
        self.first_program()
        finish = lambda: t.finish_welcome(self.flash, self.data, "v1", self.root/"run")
        with patch.object(t, "use", side_effect=ValueError("no room")):
            for tried in (1, 2, 3):
                with self.assertRaisesRegex(ValueError, "no room"):
                    finish()
                self.assertEqual(t.asked_look(self.data), ("plain", tried))
                self.assertTrue(t.welcoming(self.flash) and (self.data/t.CHOSEN_LOOK).exists())
            finish()  # Our menu, and nothing left to try.
        self.assertIsNone(self.started())
        self.assertFalse((self.data/t.CHOSEN_LOOK).exists())
        t.use(self.flash, self.data, "v1", "plain", self.root/"run")  # The theme can still be chosen.

        # Our menu cannot be written either: the start is left as it is, and says so.
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.first_program()
        with patch.object(t, "use", side_effect=ValueError("no room")), \
                patch.object(t, "leave", side_effect=ValueError("damaged selector")) as left:
            for _ in range(4):
                with self.assertRaises(ValueError):
                    finish()
            with contextlib.redirect_stdout(io.StringIO()) as said:
                finish()
                finish()
        self.assertEqual(left.call_count, 1)
        self.assertIn("stays in the start", said.getvalue())
        self.assertTrue(t.welcoming(self.flash))

    def test_power_cuts_while_the_first_program_is_replaced(self):
        self.theme()
        self.first_program()
        self.cuts(lambda: t.finish_welcome(self.flash, self.data, "v1", self.root/"run"),
                  ["welcome", ("plain", "1")])
        shutil.rmtree(self.root/"saved")
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.first_program(b"")
        self.cuts(lambda: t.finish_welcome(self.flash, self.data, "v1", self.root/"run"), ["welcome", None])

    def test_updated_and_removed_themes(self):
        self.theme()
        self.assertIsNone(t.renew(self.flash, self.data, "v1", self.root/"run"))
        self.assertIsNone(self.started())
        self.use()
        self.theme("plain", 2)
        self.assertIsNone(t.renew(self.flash, self.data, "v1", self.root/"run"))
        self.assertEqual(self.started(), ("plain", "2"))
        self.apps_list.clear()
        self.write_list()
        self.assertIn("not installed", t.renew(self.flash, self.data, "v1", self.root/"run"))
        self.assertIsNone(self.started())

    def test_a_new_build_keeps_the_theme(self):
        self.theme()
        self.use()
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(self.started("v2"), ("plain", "1"))
        self.assertEqual([p.name for p in (self.flash/"bird-menu").iterdir()], ["v2"])
        self.assertIn(b"BIRD_LOADER_RELEASE=v2", b"".join(
            body for _, body in t.pieces((self.flash/"bird-menu/v2/plain-1.cpio.gz").read_bytes())))
        self.assertEqual(self.press(True)[0], 0)  # Keep it. The old build goes.
        self.assertEqual(self.started("v2"), ("plain", "1"))
        self.assertEqual(u.stored_builds(self.data), ["v2"])

    def test_the_look_of_the_new_build_comes_along(self):
        """The new build has another list of menu rows, so the old look can't start it."""
        self.theme()
        self.use()
        put(self.data, "Bird/apps/plain-1.birdapp", b"old")
        folder = self.along({"apps/plain-2.birdapp": b"new"})
        self.copy("v2", 2, 1, along=folder)
        put(self.data, "plain-2.birdapp", b"new")
        run, listed = subprocess.run, []

        def index(argv, **kwargs):
            if argv[0] != h.STORE:
                return run(argv, **kwargs)
            listed.append(sorted(os.listdir(self.data/"Bird/apps")))
            with patch.object(t, "contract", lambda menu: "1.newtree"):
                self.theme(number=2)
        with patch.object(subprocess, "run", index), patch.object(t, "CONTRACTS", ("1.newtree",)):
            status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(listed, [["installed.tsv", "plain-1.birdapp", "plain-2.birdapp"]])
        self.assertEqual(self.started("v2"), ("plain", "2"))
        self.assertFalse(any("OFF FOR NOW" in x for x in shown), shown)

    def test_the_chosen_look_is_the_one_missing(self):
        """Our menu starts, the screen says why and Updates how to get it."""
        self.theme()
        self.use()
        put(self.data, "Bird/apps/plain-1.birdapp", b"old")
        self.copy("v2", 2, 1, along=self.along({"apps/plain-2.birdapp": b"new"}))
        with patch.object(t, "CONTRACTS", ("1.newtree",)):
            status, shown = self.press(True)
        self.assertEqual((status, self.active(), self.started("v2")), (h.RESTART, "v2", None), shown)
        self.assertTrue(any("THE THEME IS OFF FOR NOW" in x and "UPDATES SAYS / HOW TO GET" in x for x in shown), shown)
        self.assertIn("plain-2.birdapp", self.press(True)[1][-1])

    def test_going_back_starts_our_menu(self):
        self.theme()
        self.use()
        self.copy("v2", 2, 1)
        self.press(True)
        self.assertEqual(self.press(False, True)[0], h.RESTART)
        self.assertIsNone(self.started("v1"))
        self.assertFalse((self.flash/"bird-menu").exists())

    def test_the_rescue_buttons_leave_a_file_only_until_the_next_install(self):
        """They only write the start file. The next build finds the room again."""
        self.theme()
        self.use()
        self.copy("v2", 2, 1)
        self.press(True)
        put(self.flash, u.SELECTOR, (self.flash/"bird-releases/v1"/u.SELECTOR).read_bytes())
        self.assertTrue((self.flash/"bird-menu/v2/plain-1.cpio.gz").exists())
        self.copy("v3", 3, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertIsNone(self.started("v3"))
        self.assertFalse((self.flash/"bird-menu").exists())

    def test_a_new_build_the_theme_does_not_fit(self):
        self.theme()
        self.use()
        self.copy("v2", 2, 1)
        with patch.object(t, "CONTRACTS", ("9",)):
            status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertIsNone(self.started("v2"))
        self.assertTrue(any(x.startswith("THE THEME IS OFF FOR NOW") for x in shown), shown)
        self.assertEqual(list(self.flash.rglob("bird-menu/v2/*")), [])

    def noted(self):
        """What the last yes left for the supervisor: menu, pick, the one before."""
        note = self.root/"bird/theme-switch"
        text = note.read_text().split() if note.exists() else None
        note.unlink(missing_ok=True)
        return text

    def write_behind(self, pick, **kwargs):
        """`themes.py write`, as the supervisor runs it once the new menu is up."""
        card = self.card(True, **kwargs)
        with patch.object(h, "check_loader"), contextlib.redirect_stdout(io.StringIO()):
            status = t.run(card, ["write", pick])
        self.assertEqual(card.console.shown, [])  # The menu has the screen.
        return status

    def why(self):
        return (self.root/"bird/theme-why").read_text().strip()

    def choose(self, *answers, argv=("plain",)):
        """The row, and then what the supervisor does with a yes."""
        card = self.card(*answers)
        self.noted()
        with contextlib.redirect_stdout(io.StringIO()):
            status = t.run(card, list(argv))
        self.assertEqual(card.console.answers, [], card.console.shown)
        if status == t.SWITCH:
            self.switched = self.noted()
            self.assertEqual(self.write_behind(self.switched[1]), 0)
        return status, card.console.shown

    def test_the_page(self):
        self.theme()
        self.assertEqual(self.choose(False)[0], 0)
        self.assertIsNone(self.started())
        status, shown = self.choose(True)
        self.assertEqual((status, shown), (t.SWITCH, ["USE PLAIN? / A  USE IT / B  CANCEL"]))  # Nothing after it.
        self.assertEqual(self.switched, ["plain", "plain", "-", "-", "-"])
        self.assertEqual(self.started(), ("plain", "1"))
        self.assertEqual(self.choose(False)[0], 0)
        self.assertEqual(self.started(), ("plain", "1"))
        self.assertEqual(self.choose(True)[0], t.SWITCH)
        self.assertEqual(self.switched, ["-", "-", "plain", "-", "-"])
        self.assertIsNone(self.started())
        put(self.root, "power/capacity", b"5\n")
        status, shown = self.choose(True)
        self.assertEqual((status, shown[-1]), (1, "PLAIN CAN NOT BE USED / charge the battery first"))
        put(self.root, "power/capacity", b"80\n")
        self.faults.append(("cross", "a", "b"))
        # The card is looked at behind the new menu, not while the person waits.
        card = self.card(True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["plain"]), t.SWITCH)
        self.assertEqual(self.write_behind(self.noted()[1]), 1)
        self.assertEqual(self.why(), "COPY SAVES OFF, THEN CHECK ON A COMPUTER")
        self.assertIsNone(self.started())
        # A download being written is no fault of the start's.
        self.faults[:] = [("broken", "/Bird/update/new.partial")]
        self.assertEqual(self.write_behind("plain"), 0)
        self.assertEqual(self.started(), ("plain", "1"))
        self.faults.clear()
        t.leave(self.flash, self.data, "v1", self.root/"run")
        # Installed but not started yet: a theme would be made for the wrong build.
        self.copy("v2", 2, 1)
        self.press(True)
        card = self.card(True, running="v1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["plain"]), 1)
        self.assertIn("restart first", card.console.shown[-1])

    def test_a_picture_kept_while_the_clock_was_ahead(self):
        """The one chosen now is still the newest, so the start gets it."""
        self.assertEqual(self.choose(True, argv=("picture",))[0], t.SWITCH)  # Dark blue.
        ahead = t.time.time() + 365*86400
        blue = t.pictures(self.data)[0]
        os.utime(blue, (ahead, ahead))
        card = self.card(True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["picture"]), t.SWITCH)  # Black.
        black = self.noted()[3]
        self.assertEqual(t.number_of(t.pictures(self.data)[0].read_bytes()), black)
        self.assertEqual(self.write_behind("start-picture"), 0)
        self.assertEqual(self.started(), ("start-picture", black))

    def test_a_game_writing_beside_the_card_check(self):
        """A file a game keeps rewriting can look like damage: nothing is written or said."""
        self.theme()
        self.faults.append(("cross", "a", "b"))
        card = self.card(True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["plain"]), t.SWITCH)
        self.noted()
        put(self.root, "bird/theme-played", b"")
        self.assertEqual(self.write_behind("plain"), t.LATER)
        self.assertIsNone(self.started())
        self.assertFalse((self.root/"bird/theme-why").exists())
        self.faults.clear()  # A clean look is written, game or not.
        self.assertEqual(self.write_behind("plain"), 0)
        self.assertEqual(self.started(), ("plain", "1"))
        # With no game since the write began, the same fault counts.
        (self.root/"bird/theme-played").unlink()
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.faults.append(("cross", "a", "b"))
        self.assertEqual(self.write_behind("plain"), 1)

    def test_the_menus_background(self):
        """Settings > Appearance > Menu background: up at once, the start written behind."""
        kept = lambda: [t.number_of(p.read_bytes()) for p in t.pictures(self.data)]
        status, shown = self.choose(True, argv=("picture",))  # Dark blue.
        self.assertEqual((status, shown), (t.SWITCH, ["USE DARK BLUE BEHIND THE MENU? / FOR YOUR OWN: OPEN IT IN PHOTOS, "
                                                      "PRESS SELECT / A  USE IT / B  SHOW ANOTHER"]))
        blue = self.started()[1]
        self.assertEqual((self.switched, kept()), (["-", "start-picture", "-", blue, "-"], [blue]))
        # Black: the one before is named, and kept until the start has the new one.
        card = self.card(True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["picture"]), t.SWITCH)
        note = self.noted()
        black = note[3]
        self.assertEqual((note, sorted(kept())), (["-", "start-picture", "start-picture", black, blue], sorted([blue, black])))
        # A start that can't be written keeps the old one, and its file only.
        self.faults.append(("cross", "a", "b"))
        self.assertEqual(self.write_behind("start-picture"), 1)
        self.assertEqual((self.started(), kept()), (("start-picture", blue), [blue]))
        self.faults.clear()
        self.assertEqual(self.choose(True, argv=("picture",))[0], t.SWITCH)
        self.assertEqual((self.started(), kept()), (("start-picture", black), [black]))
        # A theme from a picture: a failed one gets the picture back.
        self.theme()
        self.assertEqual(self.choose(True)[0], t.SWITCH)
        self.assertEqual(self.switched, ["plain", "plain", "start-picture", "-", black])
        self.assertEqual(self.choose(True)[0], t.SWITCH)  # Back to the built-in menu.
        self.assertEqual((self.started(), kept()), (None, [black]))
        # The built-in picture.
        self.assertEqual(self.choose(True, argv=("picture",))[0], t.SWITCH)  # Dark blue again.
        status, shown = self.choose(False, True, argv=("picture",))  # Not black: ours.
        self.assertEqual(status, t.SWITCH, shown)
        self.assertEqual(self.switched, ["-", "-", "start-picture", "-", blue])
        self.assertEqual((self.started(), kept()), (None, []))

    def test_a_menu_that_stopped_before_anything_was_written(self):
        """The supervisor then asks for the one before again: nothing to do."""
        self.theme()
        self.theme("other", 7)
        for before in ("-", "plain"):
            if before == "plain":
                self.assertEqual(self.choose(True)[0], t.SWITCH)
            with patch.object(t, "leave", self.fail), patch.object(t, "use", self.fail), \
                    patch.object(h.card_map, "look", self.fail):
                self.assertEqual(self.write_behind(before), 0)
        # Written already: then it is written back.
        self.assertEqual(self.choose(True, argv=("other",))[0], t.SWITCH)
        self.assertEqual((self.switched, self.started()), (["other", "other", "plain", "-", "-"], ("other", "7")))
        self.assertEqual(self.write_behind("plain"), 0)
        self.assertEqual(self.started(), ("plain", "1"))
        self.assertFalse((self.root/t.HOME_WORK).exists(), "bird-update.py would wait for ever")

    def test_every_way_the_supervisor_calls_it_is_taken(self):
        """A refused call prints the help and does nothing: `write` and `home again` have two words."""
        for words in (["write", "plain"], ["write", "-"], ["home"], ["home", "again"], ["plain"], ["renew"]):
            done = subprocess.run([sys.executable, "-B", Path(t.__file__), *words], capture_output=True, text=True)
            self.assertNotIn("Settings > Appearance > Themes", done.stderr, words)

    def test_a_start_that_can_not_take_the_theme(self):
        """Only its size and the room are found out behind the menu."""
        self.theme(files={"early/big": os.urandom(3 << 20)})
        self.assertEqual(self.choose(False)[0], 0)
        card = self.card(True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["plain"]), t.SWITCH)
        self.assertEqual(self.write_behind(self.noted()[1]), 1)
        self.assertEqual(self.why(), "THE THEME IS TOO BIG")
        self.assertIsNone(self.started())

    def test_the_look_chosen_with_the_card(self):
        """Applied at the first power off, once, and never over a choice made here."""
        self.theme()
        pending = self.data/t.CHOSEN_LOOK

        def start(text=b"plain"):
            put(self.data, t.CHOSEN_LOOK, text.ljust(31) + b"\n")
            card = self.card(True)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(t.run(card, ["start"]), 0)
            self.assertEqual(card.console.shown, [])
        for nothing in (b"", b"gone", b"../x", b"\xff"):
            start(nothing)
            self.assertFalse(pending.exists(), nothing)
            self.assertIsNone(self.started())
        put(self.root, "power/capacity", b"5\n")
        start()
        self.assertTrue(pending.exists(), "kept for a charged battery")
        self.assertIsNone(self.started())
        put(self.root, "power/capacity", b"80\n")
        start()
        self.assertFalse(pending.exists())
        self.assertEqual(self.started(), ("plain", "1"))
        self.theme("other", 7)
        start(b"other")
        self.assertEqual(self.started(), ("plain", "1"), "what was chosen here stays")
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.copy("v2", 2, 1)  # An update waits for its restart.
        put(self.data, t.CHOSEN_LOOK, b"plain\n")
        self.press(True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(self.card(True, running="v1"), ["start"]), 0)
        self.assertTrue(pending.exists())
        self.assertIsNone(t.chosen(self.flash))
        # Choosing on the handheld drops what the card asked for.
        put(self.data, t.CHOSEN_LOOK, b"other\n")
        self.choose(False)
        self.assertFalse(pending.exists())

    def own(self, body=b"T"*3000, code="exit 0", number=1):
        """The package that draws converted themes, and one the person converted."""
        folder = self.theme(t.OWN_APP, number)
        (folder/"bin/menu").write_text(f'#!/bin/sh\necho "$@" "$(id -u)" >>{self.root}/tried\ncat "$2" >{self.root}/seen\n{code}\n')
        put(self.data, t.OWN_FILE, body)
        return folder

    def in_the_start(self, release="v1"):
        name = "-".join(self.started(release))
        body = t.pieces(t.start_archive(self.flash/f"bird-menu/{release}/{name}.cpio.gz"))[-1][1]
        with tempfile.TemporaryDirectory() as folder:
            files = unpacked(t.gzip.compress(body), Path(folder)/"x")
        return {k.rsplit("/", 1)[1]: v[0] for k, v in files.items()}

    def test_a_theme_the_person_converted(self):
        folder, body = self.own(), os.urandom(3000)
        put(self.data, t.OWN_FILE, body)
        status, shown = self.choose(True, argv=(t.OWN_APP,))
        self.assertEqual(status, t.SWITCH, shown)
        theme, number = self.started()
        self.assertEqual((theme, number), (t.OWN, t.installed(self.data, t.OWN)))
        self.assertEqual(self.in_the_start()["start.bird"], body)
        self.assertEqual((self.root/"seen").read_bytes(), body)
        self.assertTrue((self.root/"tried").read_text().startswith("--try "))
        self.assertFalse((self.root/"run/own-theme").exists())
        # Another file on the card: offered first, without a restart. Then the way back.
        put(self.data, t.OWN_FILE, body[::-1])
        self.assertEqual(self.choose(False, False, argv=(t.OWN_APP,))[0], 0)
        self.assertEqual(self.started(), (theme, number))
        status, shown = self.choose(True, argv=(t.OWN_APP,))
        self.assertEqual((status, shown[-1]), (0, "THE NEXT START SHOWS IT"))
        self.assertEqual(self.in_the_start()["start.bird"], body[::-1])
        self.assertEqual([p.name for p in (self.flash/"bird-menu/v1").iterdir()], ["-".join(self.started())+".cpio.gz"])
        # Another program: drawn once more by that one.
        before, tries = self.started(), (self.root/"tried").read_text().count("\n")
        self.own(body[::-1], number=2)
        self.assertIsNone(t.renew(self.flash, self.data, "v1", self.root/"run"))
        self.assertNotEqual(self.started(), before)
        self.assertEqual((self.root/"tried").read_text().count("\n"), tries+1)
        status, shown = self.choose(True, argv=(t.OWN_APP,))
        self.assertEqual((status, shown[0].split(" / ")[0]), (t.SWITCH, "GO BACK TO THE BUILT-IN MENU?"))
        self.assertIsNone(self.started())
        # Without the file its row is the signed package's again.
        (self.data/t.OWN_FILE).unlink()
        self.assertEqual(self.choose(True, argv=(t.OWN_APP,))[0], t.SWITCH)
        self.assertEqual(self.started(), (t.OWN_APP, "2"))

    def test_a_theme_made_with_the_theme_maker(self):
        """Its program is another package's, so its file and its name are its own."""
        converted, made = os.urandom(3000), os.urandom(3000)
        self.own(converted)
        folder = self.theme(t.MADE_APP, 1)
        (folder/"bin/menu").write_text("#!/bin/sh\nexit 0\n")
        put(self.data, t.MADE_FILE, made)
        status, shown = self.choose(True, argv=(t.MADE_APP,))
        self.assertEqual(status, t.SWITCH, shown)
        self.assertEqual(self.switched, [t.MADE_APP, t.MADE, "-", "-", "-"])
        # The menu that starts now finds its program where the tried bytes wait.
        waiting = self.root/f"bird/theme-start-{t.MADE_APP}.bird"
        self.assertEqual(waiting.read_bytes(), made)
        self.assertIn('"/run/bird/theme-start-" PL_APP ".bird"',
                      (Path(__file__).resolve().parents[3]/"launcher/plumage/plumage.h").read_text())
        theme, number = self.started()
        self.assertEqual((theme, number), (t.MADE, t.installed(self.data, t.MADE)))
        self.assertEqual(self.in_the_start()["start.bird"], made)
        self.assertNotEqual(number, t.installed(self.data, t.OWN))
        # Its sounds lie beside its files, and are kept under the name its menu says.
        wav = b"RIFF" + (36+960).to_bytes(4, "little") + b"WAVEfmt " + t.struct.pack("<IHHIIHH", 16, 1, 1, 48000, 96000, 2, 16) + b"data" + (960).to_bytes(4, "little") + b"\x10\x00"*480
        put(self.data, f"Bird/app-files/{t.MADE_APP}/sounds/move.wav", wav)
        put(self.data, t.MADE_FILE, made[::-1])
        self.assertEqual(self.choose(True, argv=(t.MADE_APP,))[0], 0)
        kept = self.data/t.STATE/t.SOUND_FILE
        sounds = kept.read_bytes()
        self.assertEqual(sounds[:16], b"BSOUNDS1plumage\0")
        # Another menu chosen and never drawn: asked for this one again, its sounds come back.
        kept.write_bytes(b"the other menu's")
        self.assertEqual(self.write_behind(t.MADE), 0)
        self.assertEqual(kept.read_bytes(), sounds)
        # A crash of it gives the start our menu back, like a converted one.
        self.assertEqual(self.choose(argv=("failed",))[0], 0)
        self.assertIsNone(self.started())
        self.assertFalse(kept.exists())
        # A made theme that never drew leaves no sounds behind with ours.
        self.assertEqual(self.choose(True, argv=(t.MADE_APP,))[0], t.SWITCH)
        t.leave(self.flash, self.data, "v1", self.root/"run")
        kept.write_bytes(sounds)
        self.assertEqual(self.write_behind("-"), 0)
        self.assertFalse(kept.exists())
        # Switching away keeps the tried bytes. The same row picked again once
        # the made theme is deleted does not show it.
        self.assertTrue(waiting.exists())
        (self.data/t.MADE_FILE).unlink()
        self.assertEqual(self.choose(True, argv=(t.MADE_APP,))[0], t.SWITCH)
        self.assertEqual(self.switched, [t.MADE_APP, t.MADE_APP, "-", "-", "-"])
        self.assertFalse(waiting.exists())

    def test_a_converted_theme_that_is_refused(self):
        self.own()
        body = (self.data/t.OWN_FILE).read_bytes()
        put(self.data, t.OWN_FILE, os.urandom(2*u.LATE_PAGE))
        with patch.object(t, "PICTURE_ROOM", 0):
            self.refused("too big", t.OWN)  # It may take what a start picture may, no more.
        put(self.data, t.OWN_FILE, body)
        with patch.object(t, "TRY_SECONDS", 1):
            for code, why in (("exit 1", "not a converted"), ("exit 2", "draws too much"), ("exit 3", "can not be tried"),
                              ("kill -SEGV $$", "would stop the menu"), ("exec sleep 30", "would stop the menu")):
                self.own(code=code)
                self.refused(why, t.OWN)
            for body in (b"", b"x"*63, b"x"*(t.OWN_LIMIT+1)):
                self.own(body)
                self.refused("not a converted", t.OWN)
                self.assertIsNone(t.installed(self.data, t.OWN))
            self.assertEqual(list((self.root/"run").glob("own-theme")), [])
            # The program itself still has to be the signed one.
            folder = self.own()
            (folder/"early/menu").write_bytes(program(b"another"))
            self.refused("damaged", t.OWN)
            self.own()
            self.apps_list.clear()
            self.write_list()
            self.refused("not installed", t.OWN)

    def test_a_new_build_tries_a_converted_theme_again(self):
        self.own()
        self.use(t.OWN)
        now = self.started()
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(self.started("v2"), now)
        self.press(True)
        self.own(code="exit 2")
        self.copy("v3", 3, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertTrue(any(x.startswith("THE THEME IS OFF FOR NOW") and "too much" in x for x in shown), shown)
        self.assertIsNone(self.started("v3"))

    def test_a_converted_theme_that_failed_in_a_start(self):
        self.theme()
        for before in (None, "plain"):
            if before:
                self.use(before)
            self.assertEqual(self.choose(argv=("failed",)), (1, []))
        self.assertEqual(self.started(), ("plain", "1"))  # Signed: one crash is only for this start.
        self.own()
        self.use(t.OWN)
        self.assertEqual(self.choose(argv=("failed",)), (0, []))
        self.assertIsNone(self.started())
        self.assertFalse((self.flash/u.THEMES).exists())
        self.assertTrue((self.data/t.OWN_FILE).exists())

    def test_the_digits_of_a_look(self):
        self.theme()
        self.theme("other", 7, files={"early/choice": b"0000\n"})
        digits = self.data/"Bird/state/theme-choice-plain"
        for bad in (None, b"", b"12", b"123456789\n", b"1\n2\n", b"a\n", b"1\n\n"):
            if bad is not None:
                put(self.data, "Bird/state/theme-choice-plain", bad)
            self.use()
            self.assertNotIn("choice", self.in_the_start())
            self.assertEqual(self.choose(False)[1][0].split(" / ")[0], "GO BACK TO THE BUILT-IN MENU?")
        digits.write_bytes(b"2071\n")
        before = (self.flash/u.SELECTOR).read_bytes()
        self.assertEqual(self.choose(False, False)[0], 0)
        self.assertNotIn("choice", self.in_the_start())
        status, shown = self.choose(True)
        self.assertEqual((status, shown[0], shown[-1]), (0, "START WITH YOUR CHOICES IN PLAIN? / THE NEXT START SHOWS IT"
                                                         " / A  USE IT / B  NEXT", "THE NEXT START SHOWS IT"))
        self.assertEqual(self.in_the_start()["choice"], b"2071\n")
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), before)
        self.assertEqual(self.choose(False)[0], 0)  # It has them: only the way back is offered.
        # Each look has its own. One without any keeps what its package brings.
        self.use("other")
        self.assertEqual(self.in_the_start()["choice"], b"0000\n")
        # A new build takes the digits as they are then.
        self.use()
        digits.write_bytes(b"3\n")
        self.copy("v2", 2, 1)
        self.press(True)
        self.assertEqual(self.in_the_start("v2")["choice"], b"3\n")

    def test_homes_style_in_the_start(self):
        """Games or Systems first, or tiles of one's own: the start archive carries a note."""
        before, signed = u.inventory(self.flash), t.start_archive(self.flash/"bird-releases/v1"/t.ARCHIVE)
        setting = self.data/t.HOME_SETTING
        follow = lambda release="v1": t.follow_home(self.flash, self.data, release, self.root/"run")
        self.assertFalse(follow())  # No file: nothing is written.
        put(self.data, t.HOME_SETTING, b"games")
        self.assertTrue(follow())
        self.assertEqual((self.started()[0], t.built_home(self.flash)), (t.HOME, b"games\n"))
        archive = t.start_archive(next((self.flash/"bird-menu/v1").iterdir()))
        self.assertTrue(archive.startswith(signed))  # Our menu, byte for byte.
        self.assertLess(len(archive) - len(signed), 1024 + u.LATE_PAGE)
        self.assertFalse(follow())
        setting.write_bytes(b"systems\n")
        self.assertTrue(follow())
        self.assertEqual((self.started(), t.built_home(self.flash)), (("home-style", t.number_of(b"systems\n")), b"systems\n"))
        self.assertEqual([p.name for p in (self.flash/"bird-menu/v1").iterdir()],
                         [f"home-style-{t.number_of(b'systems\n')}.cpio.gz"])
        # A theme takes the word along, and keeps it through a change and back.
        self.theme()
        self.use()
        self.assertEqual((self.started(), t.built_home(self.flash)), (("plain", "1"), b"systems\n"))
        setting.write_bytes(b"games\n")
        self.assertTrue(follow())
        self.assertEqual((self.started(), t.built_home(self.flash)), (("plain", "1"), b"games\n"))
        t.leave(self.flash, self.data, "v1", self.root/"run")
        self.assertEqual((self.started()[0], t.built_home(self.flash)), (t.HOME, b"games\n"))
        # A new build gets it too.
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.started("v2")[0], t.built_home(self.flash)), (t.HOME, b"games\n"))
        self.assertFalse(any("OFF FOR NOW" in x for x in shown), shown)
        self.assertEqual(self.press(True)[0], 0)
        # Tiles of one's own, as the menu wrote them. A style hides them.
        tiles = b"play manage quit\nsystem:GBA\tGAME BOY ADVANCE\n"
        put(self.data, t.HOME_TILES, tiles)
        self.assertFalse(follow("v2"))
        setting.unlink()
        self.assertTrue(follow("v2"))
        self.assertEqual((self.started("v2")[0], t.built_home(self.flash)), (t.HOME, tiles))
        put(self.data, t.HOME_TILES, b"x"*(t.HOME_LIMIT+1))  # Too long: left out.
        self.assertTrue(follow("v2"))
        self.assertIsNone(self.started("v2"))
        put(self.data, t.HOME_TILES, tiles)
        self.assertTrue(follow("v2"))
        (self.data/t.HOME_TILES).unlink()  # Everything again: the build as signed, and nothing left.
        self.assertTrue(follow("v2"))
        self.assertIsNone(self.started("v2"))
        self.assertFalse((self.flash/u.THEMES).exists())

    def test_an_update_brings_a_home_that_this_start_never_had(self):
        """A note can be missing though the person has a Home of their own: seen on C, 2026-12-28."""
        tiles = b"play manage quit\n"
        put(self.data, t.HOME_TILES, tiles)
        self.assertIsNone(self.started())
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.started("v2")[0], t.built_home(self.flash)), (t.HOME, tiles))
        self.assertFalse(any("OFF FOR NOW" in x for x in shown), shown)

    def test_the_first_picture_knows_which_roots_lead_nowhere(self):
        """The start's menu leaves a line when its note was wrong: once the card has it, the note says so."""
        card, seen = self.home_card(), self.root/"seen"
        def again():
            card.work = self.root/"run"
            with patch.object(t, "HOME_SEEN", seen), patch.object(h.card_map, "look", return_value=[]), \
                    patch.object(h, "check_loader"), contextlib.redirect_stdout(io.StringIO()):
                t.update_home(card, True)
        put(self.data, t.HOME_TILES, b"create watch play listen read tools recent manage quit\n")
        own = (self.data/t.HOME_TILES).read_bytes()
        seen.write_bytes(b"recent\n")
        again()
        self.assertEqual(t.built_home(self.flash), own+b"-recent\n")
        self.assertEqual((self.data/t.HOME_QUIET).read_bytes(), b"recent\n")
        self.assertFalse((self.data/t.HOME_RETRY).exists())
        self.assertFalse(t.take_quiet(self.data, seen))  # The card knows it: nothing is asked again.
        # Cut off once the card has the line: the next start still writes the note.
        seen.write_bytes(b"read recent\n")
        self.assertTrue(t.take_quiet(self.data, seen))
        self.assertTrue((self.data/t.HOME_RETRY).is_file())
        again()
        self.assertEqual(t.built_home(self.flash), own+b"-read recent\n")
        self.assertFalse((self.data/t.HOME_RETRY).exists())
        # All of them lead somewhere, and Home as it came: the note is that line alone.
        (self.data/t.HOME_TILES).unlink()
        seen.write_bytes(b"\n")
        again()
        self.assertEqual(t.built_home(self.flash), b"-\n")
        # A change of Home keeps what is known. A damaged line changes nothing.
        put(self.data, t.HOME_SETTING, b"games")
        self.assertTrue(t.follow_home(self.flash, self.data, "v1", self.root/"run"))
        self.assertEqual(t.built_home(self.flash), b"games\n-\n")
        for bad in (b"", b"recent", b"Recent\n", b"a\nb\n", b" \n", b"x"*5000):
            seen.write_bytes(bad)
            self.assertFalse(t.take_quiet(self.data, seen), bad)
            put(self.data, t.HOME_QUIET, bad)
            self.assertEqual(t.home_note(self.data), b"games\n", bad)

    def home_card(self, charged=lambda: True):
        return SimpleNamespace(flash=self.flash, data=self.data, running="v1", work=self.root/"run",
                               volume=None, disk=None, charged=charged,
                               change=lambda act, *args: act(self.flash, self.data, *args))

    def test_a_menu_that_stops_loses_the_note(self):
        put(self.data, t.HOME_SETTING, b"games")
        card = self.home_card()
        self.assertTrue(t.follow_home(self.flash, self.data, "v1", card.work))
        self.assertTrue(t.note_failed(self.flash, self.data, "v1", card.work))
        self.assertIsNone(self.started())  # The signed file, and it is not written again.
        self.assertFalse(t.follow_home(self.flash, self.data, "v1", card.work))
        self.assertFalse(t.note_failed(self.flash, self.data, "v1", card.work))
        put(self.data, t.HOME_SETTING, b"systems")  # Another note is tried.
        self.assertTrue(t.follow_home(self.flash, self.data, "v1", card.work))
        self.assertEqual(t.built_home(self.flash), b"systems\n")
        # With a theme, the theme stays and only the note goes.
        self.theme()
        self.use()
        self.assertTrue(t.note_failed(self.flash, self.data, "v1", card.work))
        self.assertEqual((self.started(), t.built_home(self.flash)), (("plain", "1"), None))

    def test_a_note_that_cannot_be_written_waits(self):
        put(self.data, t.HOME_SETTING, b"games")
        card = self.home_card(lambda: False)
        retry = self.data/t.HOME_RETRY
        def again():
            card.work = self.root/"run"
            with contextlib.redirect_stdout(io.StringIO()):
                t.update_home(card, True)
        with contextlib.redirect_stdout(io.StringIO()):
            t.update_home(card)  # Nothing on any screen: this card has none to show on.
        self.assertIsNone(self.started())
        self.assertEqual(retry.read_bytes(), b"0\n")
        again()
        again()
        self.assertEqual(retry.read_bytes(), b"2\n")
        again()  # The third retry is the last.
        self.assertFalse(retry.exists())
        card.charged = lambda: True
        card.work = self.root/"run"
        with patch.object(h.card_map, "look", return_value=[]), patch.object(h, "check_loader"):
            t.update_home(card)  # A change asks again.
        self.assertEqual(t.built_home(self.flash), b"games\n")
        self.assertFalse(retry.exists())
        self.assertFalse((self.root/t.HOME_WORK).exists())
        put(self.data, t.HOME_SETTING, b"systems")
        put(self.data, t.HOME_RETRY, b"\0\0x")  # Damaged: the last try.
        card.charged = lambda: False
        again()
        self.assertFalse(retry.exists())

    def test_a_rewrite_that_is_killed_is_tried_again(self):
        put(self.data, t.HOME_SETTING, b"games")
        card = self.home_card()
        retry = self.data/t.HOME_RETRY

        class Killed(BaseException):
            pass

        def run(again, killed):
            card.work = self.root/"run"
            with patch.object(h.card_map, "look", return_value=[]), patch.object(h, "check_loader"), \
                    contextlib.redirect_stdout(io.StringIO()):
                if not killed:
                    return t.update_home(card, again)
                with patch.object(card, "change", side_effect=Killed), self.assertRaises(Killed):
                    t.update_home(card, again)
        run(False, True)
        self.assertEqual(retry.read_bytes(), b"0\n")
        run(True, True)
        self.assertEqual(retry.read_bytes(), b"1\n")
        run(True, False)
        self.assertEqual(t.built_home(self.flash), b"games\n")
        self.assertFalse(retry.exists())

    def test_the_start_rewrite_only_looks_at_the_card(self):
        put(self.data, t.HOME_SETTING, b"games")
        card = self.home_card()
        fault = [("broken", "Bird/updates/new.partial")]  # A download being written looks like this.
        with patch.object(h.card_map, "look", return_value=fault), patch.object(h.card_map, "aside") as aside, \
                patch.object(h, "check_loader"), contextlib.redirect_stdout(io.StringIO()):
            t.update_home(card)
        aside.assert_not_called()
        self.assertIsNone(self.started())
        self.assertEqual((self.data/t.HOME_RETRY).read_bytes(), b"0\n")  # A later try.

    def test_a_refused_note_and_a_new_build(self):
        # As the installer writes it: 16 bytes, padded with spaces; blank is no file.
        put(self.data, t.HOME_SETTING, b"games\n".ljust(16))
        self.assertEqual(t.home_note(self.data), b"games\n")
        put(self.data, t.HOME_SETTING, b" "*16)
        self.assertIsNone(t.home_note(self.data))
        put(self.data, t.HOME_SETTING, b"games")
        put(self.data, t.HOME_REFUSED, b"v1\ngames\n")
        self.assertIsNone(t.home_note(self.data, "v1"))
        self.assertEqual(t.home_note(self.data, "v2"), b"games\n")
        card = self.home_card(lambda: False)
        with contextlib.redirect_stdout(io.StringIO()):
            t.update_home(card)  # The person changed Home: forgotten.
        self.assertFalse((self.data/t.HOME_REFUSED).exists())

    def test_a_new_card_without_tiles_of_its_own_has_no_note(self):
        catalog = json.loads((ROOT/"site/catalog.json").read_text())
        self.assertEqual([t.encode() for t in catalog["menu"]["tiles"]], t.HOME_USUAL)
        for content in (b" "*127+b"\n", b"\n", (b" ".join(t.HOME_USUAL)+b"\n").ljust(128)):
            put(self.data, t.HOME_TILES, content)
            self.assertIsNone(t.home_note(self.data), content)
            self.assertFalse(t.follow_home(self.flash, self.data, "v1", self.root/"run"))
        # The same tiles in another order are the person's own, without the padding.
        put(self.data, t.HOME_TILES, b"listen play read watch create tools recent manage quit\n".ljust(128))
        self.assertEqual(t.home_note(self.data), b"listen play read watch create tools recent manage quit\n")

    def test_a_usb_install_waits_for_the_start_being_written(self):
        spec = importlib.util.spec_from_file_location("bird_update", ROOT/"bird-update.py")
        update = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(update)
        home = self.root/t.HOME_WORK
        home.mkdir()
        for action in ("install", "receive", "revert", "accept"):
            with self.assertRaisesRegex(ValueError, "writing its start"):
                update.device(action, None, None, disk=self.root/"no-disk", home=home)  # Nothing is read.

    def test_another_theme_of_a_layout_goes_into_the_start(self):
        """Settings > Appearance > Theme: the menu shows it at once and asks
        `themes.py home`, so that a cold start draws it from its first frame."""
        put(self.data, "Bird/state/theme-choice-plain", b"0\n")
        self.theme()
        self.use()
        put(self.data, "Bird/state/theme-choice-plain", b"2\n")
        with patch("card_map.look", return_value=[]), patch("handheld.check_loader"), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            t.update_home(self.home_card())
        self.assertEqual(self.in_the_start()["choice"], b"2\n", said.getvalue())

    def test_a_damaged_start_still_leads_back(self):
        put(self.data, "Bird/state/theme-choice-plain", b"5\n")
        self.theme()
        self.use()
        held = self.flash/"bird-menu/v1/plain-1.cpio.gz"
        body = bytearray(held.read_bytes())
        body[-900] ^= 255
        held.write_bytes(body)
        self.assertEqual(self.choose(True)[0], t.SWITCH)
        self.assertIsNone(self.started())

    def test_power_cuts_with_what_the_person_adds(self):
        self.own()
        own = t.OWN, t.installed(self.data, t.OWN)
        self.cuts(lambda: self.use(t.OWN), [None, own])
        shutil.rmtree(self.root/"saved")
        self.cuts(lambda: t.leave(self.flash, self.data, "v1", self.root/"run"), [own, None])
        shutil.rmtree(self.root/"saved")
        self.theme()
        self.use()
        put(self.data, "Bird/state/theme-choice-plain", b"5\n")
        self.cuts(self.use, [("plain", "1")])  # Over the archive the start names.
        self.assertEqual(self.in_the_start()["choice"], b"5\n")

    def full(self, act, allowed):
        """The card takes nothing more from the n-th new file, folder or flush on."""
        saved, room, left = self.root/"saved", [True], [0]
        shutil.rmtree(saved, ignore_errors=True)
        shutil.copytree(self.flash, saved)

        def limited(f, writes=lambda *args: True):
            def call(*args, **kwargs):
                if not room[0] and writes(*args):
                    left[0] -= 1
                    if left[0] <= 0:
                        raise OSError(errno.ENOSPC, "No space left on device")
                return f(*args, **kwargs)
            return call
        with patch.object(os, "open", limited(os.open, lambda path, flags, *_: flags & os.O_CREAT)), \
                patch.object(io, "open", limited(io.open, lambda path, mode="r", *_: set(mode) & set("wxa"))), \
                patch.object(os, "fsync", limited(os.fsync)), patch.object(Path, "mkdir", limited(Path.mkdir)):
            for nth in range(1, 200):
                shutil.rmtree(self.flash)
                shutil.copytree(saved, self.flash)
                room[0], left[0] = False, nth
                with contextlib.suppress(OSError, ValueError), contextlib.redirect_stdout(io.StringIO()):
                    act()
                room[0] = True
                self.assertIn(self.started(), allowed)
                if left[0] > 0:
                    break
                act()       # With room again it works, and nothing is left behind.
                self.assertEqual(self.started(), allowed[-1])
                self.assertFalse(list(self.flash.rglob(u.SCRATCH)) + list(self.flash.rglob(u.GAP)))
                self.assertLessEqual(len(list(self.flash.rglob("bird-menu/*/*"))), 1)
        self.assertGreater(nth, 6)

    def test_a_card_that_runs_full(self):
        self.theme()
        self.theme("other", 7)
        self.full(self.use, [None, ("plain", "1")])
        self.full(lambda: self.use("other"), [("plain", "1"), ("other", "7")])
        self.theme("other", 8)
        # What can't be made anew gives our menu, or stays as it was.
        self.full(lambda: t.renew(self.flash, self.data, "v1", self.root/"run", "other"),
                  [("other", "7"), None, ("other", "8")])
        self.full(lambda: t.leave(self.flash, self.data, "v1", self.root/"run"), [("other", "8"), None])

    def rescued(self, *args):
        p = subprocess.run([self.tool, args[0], self.flash, self.data, *args[1:]], capture_output=True, text=True)
        return p.returncode, p.stderr

    def test_the_rescue_tool(self):
        self.assertEqual(self.rescued("plain")[0], 1)  # Nothing to leave.
        self.theme()
        self.use()
        # The theme's start does not need our archive, but our menu does.
        ours = self.flash/"bird-releases/v1"/t.ARCHIVE
        body = ours.read_bytes()
        ours.write_bytes(body[:-1] + b"x")
        status, why = self.rescued("plain")
        self.assertEqual(status, 1)
        self.assertIn("damaged: "+t.ARCHIVE, why)
        self.assertEqual(t.chosen(self.flash), ("plain", "1"))
        ours.write_bytes(body)
        self.assertEqual(self.rescued("plain"), (0, ""))
        self.assertIsNone(self.started())
        self.use()
        shutil.copytree(self.v1, self.data/"Bird/incoming/v1")
        self.assertEqual(self.rescued("repair", "v1")[0], 0)
        self.assertIsNone(self.started())
        # With an older build still there, it can also go back to that one.
        self.use()
        self.copy("v2", 2, 1)
        self.press(True)
        self.assertEqual(self.started("v2"), ("plain", "1"))
        self.assertEqual(self.rescued("offered")[0], 0)
        self.assertEqual(self.rescued("revert")[0], 0)
        self.assertIsNone(self.started("v1"))

    def test_the_package(self):
        if not shutil.which("mksquashfs") or not shutil.which("unsquashfs"):
            self.skipTest("mksquashfs is missing")
        self.theme()
        source, out = self.root/"home/plain-1", self.root/"plain-1.birdapp"
        with self.assertRaisesRegex(A.Bad, "key of the build"):
            A.pack(source, self.apps, out)
        A.pack(source, self.apps, out, self.key)
        self.assertEqual(A.read(out, self.apps.with_suffix(".pub"))["menu"], "1")
        folder = self.root/"unpacked"
        subprocess.run(["unsquashfs", "-d", folder, out], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.folders["plain"] = folder
        self.use()
        self.assertEqual(self.started(), ("plain", "1"))
        text = (source/"app.tsv").read_text()
        for bad, why in ((text.replace("menu\t1", "menu\t2"), "contract"),
                         (text.replace("appearance.themes", "software"), "one row"),
                         (text + "on\tafter-game\tauto\tbin/menu\n", "nothing else"),
                         (text + "row\ttools\tMORE\tmore\n", "one row"),
                         (text.replace("menu\t1\n", ""), "for themes")):
            with self.assertRaisesRegex(A.Bad, why):
                A.parse(bad)


for name in [n for n in dir(console.Handheld) if n.startswith("test_")]:
    if name not in vars(Themes):
        setattr(Themes, name, None)

if __name__ == "__main__":
    unittest.main()
