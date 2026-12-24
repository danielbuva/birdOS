#!/usr/bin/env python3
"""Choosing an added menu (provision/themes.py) on disposable cards, with the
updater and the rescue tool that have to live with it."""
import contextlib
import importlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not shutil.which("cpio"):
    print("SKIP: needs cpio")
    sys.exit(77)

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
    for _, body in t.pieces(archive):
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
        archive = (self.flash/path[1:]).read_bytes()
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
        first = t.pieces(signed)[0][0]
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
        for nth in range(1, 200):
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

    def choose(self, *answers, argv=("plain",)):
        card = self.card(*answers)
        with contextlib.redirect_stdout(io.StringIO()):
            status = t.run(card, list(argv))
        self.assertEqual(card.console.answers, [], card.console.shown)
        return status, card.console.shown

    def test_the_page(self):
        self.theme()
        self.assertEqual(self.choose(False)[0], 0)
        self.assertIsNone(self.started())
        status, shown = self.choose(True)
        self.assertEqual((status, shown[0]), (h.RESTART, "USE PLAIN? / THE HANDHELD RESTARTS / A  USE IT / B  CANCEL"))
        self.assertEqual(self.started(), ("plain", "1"))
        self.assertEqual(self.choose(False)[0], 0)
        self.assertEqual(self.started(), ("plain", "1"))
        self.assertEqual(self.choose(True)[0], h.RESTART)
        self.assertIsNone(self.started())
        put(self.root, "power/capacity", b"5\n")
        status, shown = self.choose(True)
        self.assertEqual((status, shown[-1]), (1, "PLAIN CAN NOT BE USED / charge the battery first"))
        put(self.root, "power/capacity", b"80\n")
        self.faults.append(("cross", "a", "b"))
        with patch.object(h.card_map, "say", str), patch.object(h.card_map, "aside", lambda *a: []):
            self.assertEqual(self.choose()[0], 1)
        self.faults.clear()
        # Installed but not started yet: a theme would be made for the wrong build.
        self.copy("v2", 2, 1)
        self.press(True)
        card = self.card(True, running="v1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(t.run(card, ["plain"]), 1)
        self.assertIn("restart first", card.console.shown[-1])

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
                         (text + "on\tafter-game\tbin/menu\n", "nothing else"),
                         (text + "row\ttools\tMORE\tmore\n", "one row"),
                         (text.replace("menu\t1\n", ""), "for themes")):
            with self.assertRaisesRegex(A.Bad, why):
                A.parse(bad)


for name in [n for n in dir(console.Handheld) if n.startswith("test_")]:
    if name not in vars(Themes):
        setattr(Themes, name, None)

if __name__ == "__main__":
    unittest.main()
