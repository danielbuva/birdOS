#!/usr/bin/env python3
"""One-build bundles (docs/ONE_BUILD_UPDATE.md step 2) on disposable directories."""
import contextlib
import hashlib
import host_files
import importlib
import io
import itertools
import json
import multiprocessing
import os
from pathlib import Path
import random
import runpy
import shutil
import zlib
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import layout
import offline as u

put = importlib.import_module("test-offline").put
from_files = importlib.import_module("test-offline")
fixture = from_files.fixture

# Synthetic stand-in for a configurator export already copied by the owner.
# Its retained formatting and old release are part of the user's file, not
# the signed build's inventory. Do not regenerate it from new components.
IMPORTED_CONFIG = (
    b'{ "schema": 1, "release": "v1",\n'
    b'  "options": ["music"], "packs": ["mpv"], "preset": "ultra-minimal",\n'
    b'  "background": "bird-theme", "backgroundColor": "#123456", "menu": "list" }\n'
)
CONFIG_RECORD = [len(IMPORTED_CONFIG), hashlib.sha256(IMPORTED_CONFIG).hexdigest()]


def death(argv, operation, nth):
    """Run the CLI and exit without cleanup at the nth call of one file operation."""
    owner = {"mkdir": Path, "unlink": Path, "copyfileobj": shutil}.get(operation, os)
    original = getattr(owner, operation)
    calls = 0

    def cut(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == nth:
            if operation == "copyfileobj":
                args[1].write(args[0].read(1))
                args[1].flush()
            else:
                original(*args, **kwargs)
            os._exit(91)
        return original(*args, **kwargs)
    with patch.object(owner, operation, cut):
        u.main(argv)
    os._exit(0)


class BuildFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.key = Path(cls.temp.name)/"private"
        cls.pub = cls.key.with_suffix(".pub")
        cls.other = Path(cls.temp.name)/"other"
        # The release key, the offline spare of another length, and a stranger's.
        cls.spare = Path(cls.temp.name)/"spare"
        for key, bits in ((cls.key, "3072"), (cls.spare, "2048"), (cls.other, "3072")):
            subprocess.run(["openssl", "genrsa", "-out", key, bits], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", key.with_suffix(".pub")], check=True)
        cls.trusted = cls.keys("trusted", cls.key, cls.spare)

    @classmethod
    def keys(cls, name, *private):
        """A trust file: the public keys one after another."""
        path = Path(cls.temp.name)/(name+".pubs")
        path.write_bytes(b"".join(p.with_suffix(".pub").read_bytes() for p in private))
        return path

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.flash, self.data = self.root/"boot", self.root/"data"
        put(self.data, "Bird/layout", b"bird-layout-v1-A\n")
        (self.data/"Bird/runtime").mkdir(parents=True, exist_ok=True)
        (self.flash/"bird-releases").mkdir(parents=True)
        with (self.data/u.STORAGE).open("wb") as f:
            f.truncate(256*1024**2)
            f.seek(1080)
            f.write(b"\x53\xefuser settings")
        put(self.data, "ROMS/GB/Test.sav", b"saved")
        # Build 1, as a reader install leaves it: trees, description, selector.
        self.v1 = self.bundle("v1", 1, 0)
        boot, runtime = u.paths(self.flash, self.data, "v1")
        shutil.copytree(self.v1/"boot", boot)
        shutil.copytree(self.v1/"runtime", runtime)
        for name in u.BUILD_MEMBERS:
            shutil.copyfile(self.v1/name, self.data/"Bird/runtime"/f"v1.{name}")
        put(self.flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())
        put(self.flash, "bird-config.json", IMPORTED_CONFIG)

    def bundle(self, release, number, follows, *, key=None, options=("music",), panel2=False, speeds=False):
        path = self.root/f"bundle-{release}"
        fixture(path/"boot", path/"runtime", release, list(options), panel2=panel2, speeds=speeds)
        u.sign_build(path, key or self.key, number, follows)
        return path

    def with_panel2(self, other=True, speeds=False):
        """The same card as setUp's, of a build for both screens."""
        for path in (self.v1, *u.paths(self.flash, self.data, "v1")):
            shutil.rmtree(path)
        self.v1 = self.bundle("v1", 1, 0, panel2=other, speeds=speeds)
        boot, runtime = u.paths(self.flash, self.data, "v1")
        shutil.copytree(self.v1/"boot", boot)
        shutil.copytree(self.v1/"runtime", runtime)
        for name in u.BUILD_MEMBERS:
            shutil.copyfile(self.v1/name, self.data/"Bird/runtime"/f"v1.{name}")
        if speeds:
            put(self.flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())

    def assert_config_unchanged(self, flash=None):
        path = (self.flash if flash is None else flash)/"bird-config.json"
        self.assertEqual(u.record(path), CONFIG_RECORD)
        self.assertEqual(path.read_bytes(), IMPORTED_CONFIG)

    def tearDown(self):
        self.assert_config_unchanged()
        with (self.data/u.STORAGE).open("rb") as f:
            f.seek(1082)
            self.assertEqual(f.read(13), b"user settings")
        self.assertEqual((self.data/"ROMS/GB/Test.sav").read_bytes(), b"saved")

    def active(self):
        self.assert_config_unchanged()
        return u.installed_build(self.flash, self.data, self.pub)["release"]


NEEDS = {"books": [], "compat32": ["ports"], "ports": []}
# The same emulators in each LAYOUT of tools/system/alpha-parts.py.
LAYOUTS = {
    "parts": {"arcade": ["retroarch"], "core-gb": ["retroarch"], "core-snes": ["retroarch"], "openbor": [], "psp": [],
              "retroarch": []},
    "retroarch-in-system": {"arcade": [], "core-gb": [], "core-snes": [], "openbor": [], "psp": []},
    "in-system": {"arcade": [], "psp": []},
}


class Placing(BuildFixture):
    """The FAT calls run in tools/cloud/check-update-guest.py. This is the choice."""
    def test_the_least_split_place_is_found_whenever_one_exists(self):
        noise = random.Random(3)
        for _ in range(2000):
            runs = [noise.randint(1, 9) for _ in range(noise.randint(0, 12))]
            need = noise.randint(1, 20)
            ways = []
            for start in range(len(runs)):
                pieces = next((n for n in range(1, len(runs)-start+1) if sum(runs[start:start+n]) >= need), None)
                if pieces:
                    ways.append((pieces, sum(runs[:start])))
            self.assertEqual(u.best_start(runs, need), min(ways, default=None), (runs, need))

    def test_the_free_places_of_exfat_come_in_the_order_linux_gives_them(self):
        noise = random.Random(5)
        for _ in range(500):
            count = noise.randint(2, 90)
            used = [noise.random() < .5 for _ in range(count)]
            after = noise.randrange(count)
            used[after] = True
            bitmap = bytearray(-(-count//8))
            for i in range(count):
                bitmap[i >> 3] |= used[i] << (i & 7)
            runs, last = [], None
            for i in (*range(after+1, count), *range(after)):
                if not used[i]:
                    if last is not None and i == last+1:
                        runs[-1] += 1
                    else:
                        runs.append(1)
                    last = i
            self.assertEqual(u.free_runs(bytes(bitmap), count, after), runs)

    def test_what_a_power_cut_left_holding_the_holes_is_removed(self):
        v2 = self.bundle("v2", 2, 1)
        partial = u.staging(self.flash/"bird-releases/v2")
        put(partial, u.GAP, b"")
        u.install_build(self.flash, self.data, v2, self.pub)
        boot = self.flash/"bird-releases/v2"
        self.assertFalse((boot/u.GAP).exists())
        put(boot, u.GAP, b"")
        (boot/"KERNEL").write_bytes(b"rot")
        u.repair_build(self.flash, self.data, v2, self.pub)
        self.assertFalse((boot/u.GAP).exists())


@unittest.skipUnless(sys.platform == "linux", "exchanging two files is Linux's")
class Exchanging(BuildFixture):
    """BIRD is FAT, where a rename over a file is not one step on the card. The
    writes themselves are checked by tools/cloud/check-update-writes.py."""
    def setUp(self):
        super().setUp()
        fake = patch.object(u, "on_fat", lambda path: self.flash in Path(path).parents)
        fake.start()
        self.addCleanup(fake.stop)
        self.leftovers = (u.SCRATCH, u.GAP, "FSCK0000.REC")

    def clean(self):
        self.assertEqual([p for p in self.flash.rglob("*") if p.name in self.leftovers], [])

    def test_nothing_is_ever_renamed_over_a_file_on_bird(self):
        v2, replace = self.bundle("v2", 2, 1), os.replace

        def checked(source, target):
            self.assertFalse(self.flash in Path(target).parents and os.path.lexists(target), target)
            replace(source, target)
        with patch.object(os, "replace", checked):
            u.install_build(self.flash, self.data, v2, self.pub)
            self.assertEqual(self.active(), "v2")
            u.revert_build(self.flash, self.data, self.pub)
            self.assertEqual(self.active(), "v1")
            u.install_build(self.flash, self.data, v2, self.pub)
            u.accept_build(self.flash, self.data, self.pub)
            (self.flash/"bird-releases/v2/KERNEL").write_bytes(b"rot")
            (self.flash/u.SELECTOR).write_bytes(b"")
            u.repair_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.active(), "v2")
        self.clean()

    def test_a_refused_exchange_stops_before_the_first_change(self):
        v2 = self.bundle("v2", 2, 1)

        def refused(*names):
            raise ValueError("this system can not replace a file safely")

        def unchanged(action, *args):
            before = [host_files.inventory(u, root) for root in (self.flash, self.data)]
            with patch.object(u, "exchange", refused), self.assertRaisesRegex(ValueError, "replace a file safely"):
                action(self.flash, self.data, *args)
            self.assertEqual([host_files.inventory(u, root) for root in (self.flash, self.data)], before)
        unchanged(u.install_build, v2, self.pub)
        u.install_build(self.flash, self.data, v2, self.pub)
        unchanged(u.revert_build, self.pub)
        u.accept_build(self.flash, self.data, self.pub)
        (self.flash/"bird-releases/v2/KERNEL").write_bytes(b"rot")
        unchanged(u.repair_build, v2, self.pub)

    def test_what_a_cut_leaves_is_gone_after_the_next_step(self):
        v2 = self.bundle("v2", 2, 1)
        steps = ((u.install_build, v2, self.pub), (u.revert_build, self.pub), (u.install_build, v2, self.pub),
                 (u.accept_build, self.pub), (u.install_build, v2, self.pub), (u.repair_build, v2, self.pub))
        for step, *args in steps:
            for name in ("extlinux/"+u.SCRATCH, "bird-releases/"+u.SCRATCH, "bird-releases/"+u.GAP, "FSCK0000.REC"):
                put(self.flash, name, b"left")
            step(self.flash, self.data, *args)
            self.clean()

    def test_a_folder_with_a_nameless_file_goes_out_of_the_way(self):
        rmdir, home = os.rmdir, self.data/"Bird/incoming"

        def held(path, *args, **kwargs):
            if Path(path).name == "held":
                raise OSError(39, "Directory not empty")
            rmdir(path, *args, **kwargs)
        for number in (1, 2):
            put(home, "update/held/file", b"x")
            with patch.object(os, "rmdir", held):
                u.clear(home/"update")
            self.assertEqual(sorted(p.name for p in home.parent.glob(".lost-*")),
                             [f".lost-{n}" for n in range(1, number+1)])
            self.assertEqual(list(home.iterdir()), [])
        # A file that is listed and stays is another fault.
        put(home, "update/file", b"x")
        with patch.object(os, "unlink", side_effect=PermissionError), self.assertRaises(PermissionError):
            u.clear(home/"update")
        self.assertTrue((home/"update/file").exists())

    def test_the_old_selector_stays_until_the_new_one_is_on_the_card(self):
        old, synced = (self.flash/u.SELECTOR).read_bytes(), u.sync_volume
        scratch, seen = self.flash/"extlinux"/u.SCRATCH, []

        def sync(path):
            synced(path)
            if scratch.exists():
                seen.append((scratch.read_bytes() == old, (self.flash/u.SELECTOR).read_bytes() == old))
        with patch.object(u, "sync_volume", sync):
            u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        self.assertEqual(seen, [(False, True), (True, False)])


class Retiring(BuildFixture):
    def test_a_damaged_old_build_is_still_deleted_but_not_a_changed_length(self):
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        system = u.paths(self.flash, self.data, "v1")[1]/u.SYSTEM
        body = system.read_bytes()
        system.write_bytes(body + b"x")
        with self.assertRaisesRegex(ValueError, "changed retirement candidate"):
            u.accept_build(self.flash, self.data, self.pub)
        system.write_bytes(bytes(len(body)))
        # What the check at start-up makes of a file whose deletion was cut.
        (u.paths(self.flash, self.data, "v1")[0]/"KERNEL").write_bytes(b"")
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(u.stored_builds(self.data), ["v2"])

    def test_a_cut_deletion_that_left_only_short_names(self):
        """FAT keeps the long name in other entries, sometimes in another sector."""
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        boot = u.paths(self.flash, self.data, "v1")[0]
        for name, short in (("dtb.img", "DTB.IMG"), ("bird-initramfs.cpio.gz", "BIRD-I~1.GZ"), (".complete", "COMPLE~1"),
                            ("bird/run-content.sh", "bird/RUN-CO~1.SH"), ("bird", "BIRD")):
            (boot/name).rename(boot/short)
        for name in ("notes.txt", "Notes", "XDTB.IMG", "BIRD/EXTRA/DTB.IMG"):
            put(boot, name, b"")
            with self.assertRaisesRegex(ValueError, "changed retirement|unexpected installed"):
                u.accept_build(self.flash, self.data, self.pub)
            (boot/name).unlink()
        (boot/"BIRD/EXTRA").rmdir()
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual((u.stored_builds(self.data), boot.exists()), (["v2"], False))


class Packs(BuildFixture):
    """A build whose optional parts a card may leave out (docs/CHOICES.md)."""
    def packed(self, release, number, follows, extras=(), *, cli_layout=False, libraries=False):
        path = self.root/f"bundle-{release}"
        # As handheld.parts() puts it into every build whose compat32 holds the libraries.
        fixture(path/"boot", path/"runtime", release, ["music"], more=list(u.MOVED) if libraries else ())
        shutil.rmtree(path/"runtime/packs")
        (path/"runtime/components.json").unlink()
        for name in NEEDS:
            put(path/"runtime", u.pack_file(name), (name+release).encode())
        if cli_layout:
            # The alpha-layout fields consumed by the signing CLI, derived
            # from the same ordinary fixture selection as the inert packs.
            parts = {name: {"packed": True, "requires": wants, "extra": name in extras}
                     for name, wants in NEEDS.items()}
            parts["base"] = {"packed": False, "requires": []}
            layout = self.root/f"{release}-alpha-layout.json"
            layout.write_text(json.dumps({"release": release, "parts": parts}) + "\n")
            u.main(["build-sign", "--build", str(number), "--follows", str(follows),
                    "--packs", str(layout), str(path), str(self.key)])
        else:
            u.sign_build(path, self.key, number, follows, NEEDS, extras)
        return path

    def choose(self, text):
        put(self.data, u.CHOICES, text.encode())

    def choice(self):
        return (self.data/u.CHOICES).read_text().split("\n")[1:-1]

    def held(self, release):
        runtime = u.paths(self.flash, self.data, release)[1]
        return sorted(p.stem for p in (runtime/"packs").glob("*.birdpack"))

    def install(self, bundle):
        return u.install_build(self.flash, self.data, bundle, self.pub)

    def test_a_card_moves_between_the_three_layouts(self):
        """alpha-parts.py LAYOUT. What a card left out stays out or switched off,
        whichever of the emulators are parts of the build before and after."""
        for (a, before), (b, after) in itertools.product(LAYOUTS.items(), repeat=2):
            for out in ((), ("core-gb",), ("core-snes", "psp"), ("arcade", "core-gb", "core-snes", "openbor"), None):
                with self.subTest(before=a, after=b, out=out):
                    self.setUp()
                    self.choose("bird-choices 1\n" + "".join(f"-{n}\n" for n in (("core-gb",) if out is None else out)))
                    self.move("v2", 2, before)
                    if out is None:  # The list is lost: what isn't there may have been deleted.
                        self.choose("junk\n")
                        out = {"core-gb"} & before.keys() & after.keys()  # In SYSTEM it is there, and on.
                    self.move("v3", 3, after)
                    self.assertEqual(self.left() - {"retroarch"}, set(out))
                    # One that was switched off or deleted comes back by its line.
                    self.choose((self.data/u.CHOICES).read_text().replace("-core-gb\n", "        \n"))
                    with patch.dict(NEEDS, after, clear=True):
                        self.install(self.root/"bundle-v3")
                    self.assertEqual("core-gb" in self.held("v3"), "core-gb" in after)

    def move(self, release, number, needs):
        """Install, keep and repair a build of this layout."""
        with patch.dict(NEEDS, needs, clear=True):
            bundle = self.packed(release, number, number-1)
        self.install(bundle)
        u.accept_build(self.flash, self.data, self.pub)
        want = u.closure(needs, needs.keys() - self.left() - u.AUTOMATIC)
        self.assertEqual(self.held(release), sorted(want))
        for name in want:
            (self.data/"Bird/runtime"/release/u.pack_file(name)).write_bytes(b"rot")
        u.repair_build(self.flash, self.data, bundle, self.pub)
        self.assertEqual(self.held(release), sorted(want))
        self.assertEqual(u.installed_build(self.flash, self.data, self.pub)["release"], release)

    def left(self):
        return u.chosen_packs(self.data)[1]

    def test_deleting_an_emulator_in_each_layout(self):
        emulators = ["arcade", "core-gb", "core-snes"]
        for name, needs in LAYOUTS.items():
            with self.subTest(layout=name):
                self.setUp()
                self.move("v2", 2, needs)
                desc = u.verify_build(self.root/"bundle-v2", self.pub)
                delete = lambda n: u.delete_part(self.data, desc, n, lambda names: contextlib.nullcontext())
                self.assertRaisesRegex(ValueError, "not a part", delete, "retroarch")
                for n in emulators:
                    if n not in needs:  # It is in SYSTEM: the card can only switch it off.
                        self.assertRaisesRegex(ValueError, "not a part", delete, n)
                        self.assertNotIn(n, self.left())
                        continue
                    last = name == "parts" and n == emulators[-1]
                    self.assertEqual(delete(n), [n, "retroarch"] if last else [n])
                self.assertEqual(self.held("v2"), sorted(needs.keys() - set(emulators) - {"retroarch"}))

    def test_only_the_chosen_parts_and_what_they_need(self):
        self.choose("bird-choices 1\n-books\ncompat32\ngone-since\n-newer\n" + " "*200 + "\n")
        v2 = self.packed("v2", 2, 1)
        self.install(v2)
        self.assertEqual(self.held("v2"), ["compat32", "ports"])
        # Every part is written down, what a part needs included.
        self.assertEqual(self.choice(), ["-books", "compat32", "gone-since", "-newer", "ports"])
        self.assertEqual(self.active(), "v2")
        self.assertEqual(self.install(v2)["action"], "already-active")
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(u.stored_builds(self.data), ["v2"])
        # A bundle holding only some parts is the same signed build.
        for name in ("books",):
            (v2/"runtime"/u.pack_file(name)).unlink()
        u.verify_build(v2, self.pub)

    def test_left_out_parts_stay_out(self):
        """Also when the list can't be read: what the running build knows and the
        card doesn't hold may have been deleted. A build without parts had all."""
        self.choose("bird-choices 1\n-books\n-compat32\n-ports\n")
        self.install(self.packed("v2", 2, 1))
        self.assertEqual(self.held("v2"), [])
        u.accept_build(self.flash, self.data, self.pub)
        self.install(self.packed("v3", 3, 2))
        self.assertEqual(self.held("v3"), [])
        u.accept_build(self.flash, self.data, self.pub)
        for number, damaged in enumerate(("bird-choices 1\n-books", "junk\n", "bird-choices 1\n-../x\n", None), 4):
            if damaged is None:
                (self.data/u.CHOICES).unlink()
            else:
                self.choose(damaged)
            with self.subTest(damaged=damaged):
                self.install(self.packed(f"v{number}", number, number-1))
                self.assertEqual(self.held(f"v{number}"), [])
                self.assertEqual(self.choice(), ["-books", "-compat32", "-ports"])
                u.accept_build(self.flash, self.data, self.pub)

    def test_an_unreadable_list_leaves_nothing_out_of_a_build_without_parts(self):
        self.choose("junk\n")
        self.install(self.packed("v2", 2, 1))
        self.assertEqual(self.held("v2"), sorted(NEEDS))
        self.assertEqual(self.choice(), sorted(NEEDS))

    def test_a_card_that_had_everything_keeps_everything(self):
        self.install(self.packed("v2", 2, 1))
        self.assertEqual(self.held("v2"), sorted(NEEDS))

    def test_a_card_with_ports_gets_what_left_system(self):
        """The 32-bit libraries were in every SYSTEM and are in compat32 now. A
        card with PortMaster gets them with that update, though it left the part
        out when that cost nothing. After it the card's choice holds again."""
        self.choose("bird-choices 1\nbooks\n-compat32\nports\n")
        self.install(self.packed("v2", 2, 1))
        self.assertEqual(self.held("v2"), ["books", "ports"])
        u.accept_build(self.flash, self.data, self.pub)
        v3 = self.packed("v3", 3, 2, cli_layout=True, libraries=True)
        self.assertIn("update/lib32-in-part", u.verify_build(v3, self.pub)["boot"])
        self.install(v3)
        self.assertEqual(self.held("v3"), ["books", "compat32", "ports"])
        self.assertEqual(self.choice(), ["books", "compat32", "ports"])
        u.accept_build(self.flash, self.data, self.pub)
        self.choose("bird-choices 1\nbooks\n-compat32\nports\n")  # Deleted on the card.
        (u.paths(self.flash, self.data, "v3")[1]/"packs/compat32.birdpack").unlink()
        self.install(self.packed("v4", 4, 3, cli_layout=True, libraries=True))
        self.assertEqual(self.held("v4"), ["books", "ports"])

    def test_what_left_system_comes_only_with_ports(self):
        self.choose("bird-choices 1\nbooks\n-compat32\n-ports\n")
        self.install(self.packed("v2", 2, 1, cli_layout=True, libraries=True))
        self.assertEqual(self.held("v2"), ["books"])

    def test_a_part_the_card_never_heard_of_was_in_its_build(self):
        # books became a part after this card was made.
        self.choose("bird-choices 1\n-compat32\n-ports\n")
        self.install(self.packed("v2", 2, 1))
        self.assertEqual(self.held("v2"), ["books"])
        self.assertEqual(self.choice(), ["books", "-compat32", "-ports"])

    def test_a_brand_new_part_waits_to_be_chosen(self):
        self.choose("bird-choices 1\n-ports\n")
        self.install(self.packed("v2", 2, 1, extras=["books"]))
        self.assertEqual(self.held("v2"), ["compat32", "ports"])  # ports: compat32 needs it
        self.assertEqual(self.choice(), ["-books", "compat32", "ports"])
        u.accept_build(self.flash, self.data, self.pub)
        self.choose("bird-choices 1\nbooks\ncompat32\nports\n")
        v2 = self.packed("v3", 3, 2, extras=["books"])
        self.install(v2)
        self.assertEqual(self.held("v3"), sorted(NEEDS))

    def test_parts_added_later(self):
        # Sign through the public build-sign --packs path, not just its
        # helper. The complete signed description remains the same while
        # the card adds another legitimate part of the running build.
        self.choose("bird-choices 1\nbooks\n-compat32\n-ports\n")
        v2 = self.packed("v2", 2, 1, extras=["books"], cli_layout=True)
        desc = u.verify_build(v2, self.pub)
        self.assertEqual(desc["packs"], NEEDS)
        self.assertEqual(desc["extras"], ["books"])
        for name in NEEDS:
            member = u.pack_file(name)
            self.assertEqual(desc["runtime"][member], u.record(v2/"runtime"/member))
        storage = u.record(self.data/u.STORAGE)
        self.install(v2)
        boot, runtime = u.paths(self.flash, self.data, "v2")
        self.assertEqual(self.held("v2"), ["books"])
        self.assertEqual(u.record(runtime/u.pack_file("books")), desc["runtime"][u.pack_file("books")])
        self.assertEqual(u.installed_build(self.flash, self.data, self.pub), desc)
        signed_boot = u.inventory(boot)
        self.assertEqual(signed_boot, desc["boot"])
        u.accept_build(self.flash, self.data, self.pub)
        self.choose("bird-choices 1\nbooks\nports\n-compat32\n")
        self.assertEqual(self.install(v2)["action"], "already-active")
        self.assertEqual(self.held("v2"), ["books", "ports"])
        self.assertEqual(self.active(), "v2")
        self.assertEqual(u.installed_build(self.flash, self.data, self.pub), desc)
        self.assertEqual(u.inventory(boot), signed_boot)
        for name in self.held("v2"):
            member = u.pack_file(name)
            self.assertEqual(u.record(runtime/member), desc["runtime"][member])
        self.assertEqual(u.record(self.data/u.STORAGE), storage)
        self.assert_config_unchanged()

    def test_a_new_choice_after_going_back(self):
        self.choose("bird-choices 1\nbooks\n-compat32\n-ports\n")
        v2 = self.packed("v2", 2, 1)
        self.install(v2)
        u.revert_build(self.flash, self.data, self.pub)
        self.choose("bird-choices 1\n-books\n-compat32\nports\n")
        self.install(v2)
        self.assertEqual(self.held("v2"), ["books", "ports"])
        self.assertEqual(self.active(), "v2")

    def test_a_part_staged_before_a_cut_and_no_longer_chosen(self):
        self.choose("bird-choices 1\nbooks\n-compat32\n-ports\n")
        v2 = self.packed("v2", 2, 1)

        def cut(step):
            if step == "runtime":
                raise RuntimeError
        runtime = u.paths(self.flash, self.data, "v2")[1]
        put(u.staging(runtime), u.pack_file("ports"), b"portsv2")
        self.install(v2)
        self.assertEqual(self.held("v2"), ["books"])

    def test_missing_extra_and_altered_parts(self):
        self.choose("bird-choices 1\nbooks\n-compat32\n-ports\n")
        v2 = self.packed("v2", 2, 1)
        book = v2/"runtime"/u.pack_file("books")
        original = book.read_bytes()
        book.unlink()
        self.assertRaisesRegex(ValueError, "lacks a chosen part", self.install, v2)
        book.write_bytes(b"other bytes")
        self.assertRaisesRegex(ValueError, "altered bundle", self.install, v2)
        book.write_bytes(original)
        put(v2/"runtime", u.pack_file("extra"), b"not listed")
        self.assertRaisesRegex(ValueError, "altered bundle", self.install, v2)
        (v2/"runtime"/u.pack_file("extra")).unlink()
        self.install(v2)
        runtime = u.paths(self.flash, self.data, "v2")[1]
        put(runtime, u.pack_file("extra"), b"not listed")
        self.assertRaisesRegex(ValueError, "differ from their signed", u.accept_build,
                               self.flash, self.data, self.pub)

    def test_a_long_list_stays_readable(self):
        rows = "".join(f"-menu-manage-row-{n:03}\n" for n in range(189))
        self.choose("bird-choices 1\n-ports\n" + "gone-since\n"*8 + rows)
        self.assertGreater((self.data/u.CHOICES).stat().st_size, u.CHOICES_LIMIT - 32)
        self.install(self.packed("v2", 2, 1, extras=["compat32"]))
        self.assertLessEqual((self.data/u.CHOICES).stat().st_size, u.CHOICES_LIMIT)
        self.assertEqual(u.chosen_packs(self.data)[1] & {*NEEDS}, {"compat32", "ports"})
        self.assertEqual(sum(x.startswith("-menu") for x in self.choice()), 189)

    # ---- one part at a time ----
    EMULATORS = {"core-gb": ["retroarch"], "core-snes": ["retroarch"], "psp": [], "retroarch": []}

    def card(self, choice="core-gb\ncore-snes\npsp\nretroarch\n", release="v2", number=2, extras=()):
        self.choose("bird-choices 1\n" + choice)
        with patch.dict(NEEDS, self.EMULATORS, clear=True):
            self.bundle = self.packed(release, number, number-1, extras)
        self.install(self.bundle)
        u.accept_build(self.flash, self.data, self.pub)
        return u.installed_build(self.flash, self.data, self.pub)

    def delete(self, desc, name, checkpoint=lambda step: None):
        @contextlib.contextmanager
        def detached(names):
            self.away = set(names)
            yield
            self.away = set()
        return u.delete_part(self.data, desc, name, detached, checkpoint=checkpoint)

    def add(self, desc, *names, **kwargs):
        return u.add_parts(self.data, desc, names, lambda name: (self.bundle/"runtime"/name).open("rb"), **kwargs)

    def test_retroarch_goes_with_its_last_emulator_and_comes_back(self):
        desc = self.card()
        self.assertEqual(self.delete(desc, "core-gb"), ["core-gb"])
        self.assertEqual(self.held("v2"), ["core-snes", "psp", "retroarch"])
        self.assertEqual(self.choice(), ["-core-gb", "core-snes", "psp", "retroarch"])
        self.assertEqual(self.delete(desc, "core-snes"), ["core-snes", "retroarch"])
        self.assertEqual(self.choice(), ["-core-gb", "-core-snes", "psp", "-retroarch"])
        self.assertEqual(self.delete(desc, "core-snes"), [])
        self.assertEqual(self.add(desc, "core-gb"), ["retroarch", "core-gb"])
        self.assertEqual(self.choice(), ["core-gb", "-core-snes", "psp", "retroarch"])
        self.assertEqual(self.add(desc, "core-gb"), [])
        self.assertEqual(u.installed_build(self.flash, self.data, self.pub), desc)
        for name in ("retroarch", "none", "../x"):
            self.assertRaisesRegex(ValueError, "not a part", self.delete, desc, name)
        # The next build takes exactly what is there.
        self.card("".join(x+"\n" for x in self.choice()), "v3", 3)
        self.assertEqual(self.held("v3"), ["core-gb", "psp", "retroarch"])

    def test_what_needs_a_deleted_part_goes_first(self):
        with patch.dict(self.EMULATORS, {"compat32": ["ports"], "ports": []}, clear=True):
            desc = self.card("compat32\nports\n")
            self.assertEqual(self.delete(desc, "ports"), ["compat32", "ports"])

    def test_nothing_changes_while_a_part_is_in_use(self):
        desc = self.card()

        @contextlib.contextmanager
        def busy(names):
            raise ValueError("in use")
            yield
        before = (self.data/u.CHOICES).read_bytes()
        self.assertRaisesRegex(ValueError, "in use", u.delete_part, self.data, desc, "psp", busy)
        self.assertEqual((self.held("v2"), (self.data/u.CHOICES).read_bytes()), (sorted(self.EMULATORS), before))

    def test_a_cut_while_a_part_is_deleted_or_added(self):
        desc = self.card("-core-gb\ncore-snes\npsp\n")

        class Cut(Exception):
            pass

        def cut(at):
            def checkpoint(step):
                nonlocal at
                at -= 1
                if not at:
                    raise Cut
            return checkpoint
        for at in (1, 2, 3):
            self.assertRaises(Cut, self.delete, desc, "core-snes", cut(at))
            held = self.held("v2")
            self.assertFalse("core-snes" in held and "retroarch" not in held)
            self.assertEqual(u.chosen_packs(self.data)[1], {"core-gb", "core-snes", "retroarch"})
            self.assertEqual(u.installed_build(self.flash, self.data, self.pub), desc)
            self.delete(desc, "core-snes")  # Once more ends it.
            self.assertEqual(self.held("v2"), ["psp"])
            self.assertRaises(Cut, self.add, desc, "core-snes", checkpoint=cut(at))
            held = self.held("v2")
            self.assertFalse("core-snes" in held and "retroarch" not in held)
            self.assertEqual("core-snes" in u.chosen_packs(self.data)[0], at == 3)
            self.add(desc, "core-snes")
            self.assertEqual(self.held("v2"), ["core-snes", "psp", "retroarch"])

    def test_only_the_signed_bytes_are_added(self):
        desc = self.card("-core-gb\ncore-snes\npsp\n")
        (self.bundle/"runtime"/u.pack_file("core-gb")).write_bytes(b"other bytes")
        self.assertRaisesRegex(ValueError, "readback", self.add, desc, "core-gb")
        self.assertRaisesRegex(ValueError, "capacity", self.add, desc, "core-gb", capacity=lambda path: 1000)
        self.assertEqual(self.held("v2"), ["core-snes", "psp", "retroarch"])
        self.assertEqual(u.chosen_packs(self.data)[1], {"core-gb"})
        self.assertFalse((self.data/"Bird/runtime"/u.SCRATCH).exists())

    def test_one_build_at_a_time(self):
        desc = self.card()
        with patch.dict(NEEDS, self.EMULATORS, clear=True):
            self.bundle = self.packed("v3", 3, 2)
        self.install(self.bundle)
        newer = u.installed_build(self.flash, self.data, self.pub)
        for step in (self.delete, self.add):
            self.assertRaises(u.Waiting, step, newer, "psp")
        u.revert_build(self.flash, self.data, self.pub)
        for step in (self.delete, self.add):
            self.assertRaises(u.Returned, step, desc, "psp")
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(self.delete(desc, "psp"), ["psp"])

    def test_a_new_emulator_is_offered_once(self):
        running = self.card("-core-gb\n-core-snes\npsp\n")
        self.EMULATORS = {**self.EMULATORS, "core-new": ["retroarch"], "core-other": ["retroarch"]}
        with patch.dict(NEEDS, self.EMULATORS, clear=True):
            self.bundle = self.packed("v3", 3, 2, ["core-new", "core-other"])
        desc = u.verify_build(self.bundle, self.pub)
        self.assertEqual(u.new_packs(self.data, desc, running), ["core-new", "core-other"])
        u.install_build(self.flash, self.data, self.bundle, self.pub, add=["core-new"])
        self.assertEqual(self.held("v3"), ["core-new", "psp", "retroarch"])
        self.assertEqual(u.new_packs(self.data, desc, running), [])
        self.choose("junk\n")  # Nobody can tell a no from a loss, so it asks again.
        self.assertEqual(u.new_packs(self.data, desc, desc), ["core-gb", "core-other", "core-snes"])

    def test_repair_restores_the_chosen_parts(self):
        self.choose("bird-choices 1\nbooks\n-compat32\n-ports\n")
        v2 = self.packed("v2", 2, 1)
        self.install(v2)
        u.accept_build(self.flash, self.data, self.pub)
        runtime = u.paths(self.flash, self.data, "v2")[1]
        (runtime/u.pack_file("books")).write_bytes(b"rot")
        self.choose("bird-choices 1\nbooks\ncompat32\n-ports\n")
        u.repair_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.held("v2"), ["books", "compat32", "ports"])
        self.assertEqual((runtime/u.pack_file("books")).read_bytes(), b"booksv2")

    def test_signing_needs_every_part(self):
        v2 = self.packed("v2", 2, 1)
        for name in u.BUILD_MEMBERS:
            (v2/name).unlink()
        (v2/"runtime"/u.pack_file("books")).unlink()
        self.assertRaisesRegex(ValueError, "every pack", u.sign_build, v2, self.key, 2, 1, NEEDS)


def start_file(version=1, spoil=0, more=b""):
    """A START as kernel/bird-boot/build.sh writes one (agreement.h)."""
    body = struct.pack("<IIQI36x", version, 200, 0x4a100040, 0) + more.ljust(200-64, b"\0")
    data = bytearray(struct.pack("<II", 0x54525453, zlib.crc32(body))+body)
    data[-1] ^= spoil
    return bytes(data)


class OneBuild(BuildFixture):
    def test_a_panel_word_must_match_the_tree_on_the_card(self):
        trees = runpy.run_path(str(Path(__file__).resolve().parents[3]/"tools/system/small_tree.py"))

        def board(revised):
            root = trees["Node"](b"")
            model = b"anbernic,rg34xx-sp-" + (b"v2-" if revised else b"") + b"panel"
            root.props = [(b"compatible", model+b"\0panel-mipi-dpi-spi\0")]
            return trees["write"](root, bytes(16), 0)

        word = b"bird.panel=original"
        selector = (self.flash/u.SELECTOR).read_bytes().replace(b"v1", b"v2").rstrip()
        selector += b" bird.unfinished=1 bird.start=1 " + word + b"\n"
        path = self.root/"bundle-panel"

        def make(text=selector, revised=False, start=start_file(more=word+b"\0")):
            shutil.rmtree(path, ignore_errors=True)
            fixture(path/"boot", path/"runtime", "v2", ["music"], start=start,
                    more={u.SELECTOR: text, "dtb.img": board(revised)})
            u.sign_build(path, self.key, 2, 1)

        self.assertRaisesRegex(ValueError, "disagrees", make, revised=True)
        self.assertRaisesRegex(ValueError, "START does not know", make, start=start_file())
        self.assertRaisesRegex(ValueError, "one bird.panel", make, selector.replace(word, word+b" "+word))
        self.assertRaisesRegex(ValueError, "two trees", u.second_panel, selector, "v2")
        make()
        u.install_build(self.flash, self.data, path, self.pub)
        self.assertEqual(self.active(), "v2")
        staged = self.flash/"bird-releases/v2"
        source = staged/u.SELECTOR
        # The checked bytes have arrived. Damage the tree before publication.
        # No selector, including either fallback, may name the wrong panel.
        (staged/"dtb.img").write_bytes(board(True))
        scratch = self.flash/"extlinux"/u.SCRATCH
        for name in (u.SECOND, u.SPARE_SELECTOR, u.SELECTOR):
            target = self.flash/name
            target.write_bytes(b"previous")
            self.assertRaisesRegex(ValueError, "disagrees", u.publish, source, target, u.record(source), scratch)
            self.assertEqual(target.read_bytes(), b"previous")
            self.assertFalse(scratch.exists())
        # The added theme still uses the signed tree.
        import themes
        themed = selector.replace(b"/bird-releases/v2/bird-initramfs.cpio.gz", b"/bird-menu/v2/blue-1.cpio.gz")
        self.assertRaisesRegex(ValueError, "disagrees", themes.name_start, themed, self.flash, self.root)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), b"previous")
        (staged/"dtb.img").write_bytes(board(False))
        themes.name_start(themed, self.flash, self.root)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), themed)
        self.assertEqual((self.flash/u.SECOND).read_bytes(), themed)
        u.keep_spare(self.flash)
        self.assertEqual((self.flash/u.SPARE_SELECTOR).read_bytes(), selector.rstrip()+b" bird.spare=1\n")

    def start_bundle(self, start, *, word=True):
        path = self.root/"bundle-start"
        shutil.rmtree(path, ignore_errors=True)
        fixture(path/"boot", path/"runtime", "v2", ["music"], start=start if word else None)
        if not word:  # A file nobody speaks of, listed like the others.
            put(path/"boot", u.START, start)
            rows = (path/"boot/deploy-manifest.tsv").read_text()
            size, sha = u.record(path/"boot"/u.START)
            put(path/"boot", "deploy-manifest.tsv", (rows+f"file\t{u.START}\t644\t{size}\t{sha}\n").encode())
            put(path/"boot", ".complete", u.record(path/"boot/deploy-manifest.tsv")[1].encode())
        u.sign_build(path, self.key, 2, 1)
        return path

    def test_a_build_with_a_start(self):
        self.start_bundle(start_file())
        for why, data, word in (("needs a newer loader", start_file(version=u.START_VERSION+1), True),
                                ("invalid START", start_file(spoil=1), True),
                                ("invalid START", start_file()[:-1], True),
                                ("has to follow 24", start_file(version=2), True),
                                ("come together", start_file(), False)):
            with self.subTest(why), self.assertRaisesRegex(ValueError, why):
                self.start_bundle(data, word=word)

    def test_a_build_with_two_kernels(self):
        whole = bytes.fromhex("28b52ffd")+b"the whole one"
        both = start_file(more=u.FAST_KNOWN)

        def build(start=both, kernel=whole, fast=b"split", late_of=None, follows=u.FAST_SINCE):
            path = self.root/"bundle-both"
            shutil.rmtree(path, ignore_errors=True)
            part, archive = from_files.with_late(from_files.archive("v2"), fast or b"none")
            _, other = from_files.with_late(from_files.archive("v2"), late_of or b"-")
            fixture(path/"boot", path/"runtime", "v2", ["music"], start=start, kernel=kernel,
                    start_archive=other if late_of else archive if fast else None,
                    more={u.FAST: part} if fast else {})
            u.sign_build(path, self.key, follows+1, follows)
            return u.validate(path/"boot", path/"runtime", pinned=False)

        self.assertIn(u.FAST, build()["boot"])
        for why, how in (("number of kernels", dict(fast=None)), ("number of kernels", dict(start=start_file())),
                         ("U-Boot can't start", dict(kernel=b"in two halves")), ("two parts", dict(late_of=b"another")),
                         ("has to follow 37", dict(follows=36))):
            with self.subTest(why, **{k: str(v)[:9] for k, v in how.items()}), self.assertRaisesRegex(ValueError, why):
                build(**how)

    def test_four_cores_with_a_whole_kernel(self):
        middle = runpy.run_path(str(Path(__file__).resolve().parents[3]/"tools/kernel-split/middle.py"))
        self.assertEqual(middle["pair"]["FRAMED"], u.FRAMED)
        four = start_file(version=2, more=u.FAST_KNOWN + b"bird,middle\0" + u.FRAMED)
        packer = bytes, lambda data, n: data
        front = middle["pair"]["framed"](*packer, bytes(131072))
        plan, pieces = middle["in_frames"](131072, bytes(4096), packer)
        part = middle["wrap"](plan + pieces)
        rest = from_files.archive("v2")
        late = b"later"
        fast = front[:48] + struct.pack("<Q2I", len(late), 0, len(part)) + front[64:]
        tagged = (u.LATE + struct.pack("<Q", len(late)) + hashlib.sha256(fast).digest()
                  + hashlib.sha256(late).digest()[:16] + late)
        path = self.root/"four"
        fixture(path/"boot", path/"runtime", "v2", ["music"], start=four, kernel=bytes.fromhex("28b52ffd")+b"whole",
                start_archive=u.together(part+rest, tagged), more={u.FAST: fast})
        self.assertIn(u.FAST, u.validate(path/"boot", path/"runtime", pinned=False)["boot"])
        with self.assertRaisesRegex(ValueError, "earlier updaters refuse a framed FAST"):
            u.sign_build(path, self.key, u.FAST_SINCE+1, u.FAST_SINCE)
        self.assertFalse(u.belong(fast, hashlib.sha256(fast).hexdigest(), None))
        self.assertFalse(u.belong(fast, hashlib.sha256(front).hexdigest(), tagged))
        for wrong in (part, part+bytes(512)+rest, part.replace(b"BMIDDLE2", b"BMIDDLE1")+rest):
            with self.assertRaisesRegex(ValueError, "middle part"):
                u.check_frames(four, fast, wrong)
        with self.assertRaisesRegex(ValueError, "middle part"):
            u.check_frames(start_file(more=u.FAST_KNOWN), u.HALVES+fast[16:], part+rest)

    def test_a_start_for_later_updaters(self):
        path = self.start_bundle(start_file())
        put(path/"boot", u.START, start_file(version=2))
        for name in u.BUILD_MEMBERS:
            (path/name).unlink()
        rows = (path/"boot/deploy-manifest.tsv").read_text().replace(
            hashlib.sha256(start_file()).hexdigest(), u.record(path/"boot"/u.START)[1])
        put(path/"boot", "deploy-manifest.tsv", rows.encode())
        put(path/"boot", ".complete", u.record(path/"boot/deploy-manifest.tsv")[1].encode())
        u.sign_build(path, self.key, 25, 24)

    def test_only_a_build_that_says_when_it_runs_becomes_the_spare(self):
        spare = self.flash/u.SPARE_SELECTOR
        u.keep_spare(self.flash)  # v1 has no START.
        self.assertFalse(spare.exists())
        text = (self.flash/u.SELECTOR).read_bytes()[:-1]+b" bird.unfinished=1 bird.start=1\n"
        put(self.flash, u.SELECTOR, text)
        u.keep_spare(self.flash)
        marked = text[:-1]+b" bird.spare=1\n"  # So that Linux knows it was started.
        self.assertEqual(spare.read_bytes(), marked)
        put(self.flash, u.SELECTOR, marked)
        u.keep_spare(self.flash)
        self.assertEqual(spare.read_bytes(), marked)
        put(self.flash, u.SELECTOR, text)
        u.drop_spare(self.flash)
        self.assertFalse(spare.exists())

    def test_going_back_leaves_only_a_build_that_ran_as_the_spare(self):
        words = b" bird.unfinished=1 bird.start=1\n"
        spare, second = self.flash/u.SPARE_SELECTOR, self.flash/u.SECOND
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        new, stale = (self.flash/u.SELECTOR).read_bytes()[:-1]+words, b"names v1"
        for running, fallback, left in (("v2", True, new), ("v1", True, None), (None, True, None), ("v2", False, None)):
            with self.subTest(running=running, fallback=fallback):
                put(self.flash, u.SELECTOR, new)
                put(self.flash, u.SPARE_SELECTOR, stale)
                second.unlink(missing_ok=True)
                if fallback:
                    put(self.flash, u.SECOND, new)
                u.spare_for_going_back(self.flash, running)
                self.assertEqual(spare.read_bytes() if spare.exists() else None,
                                 left and left[:-1]+b" bird.spare=1\n")
        put(self.flash, u.SPARE_SELECTOR, stale)
        with patch.object(u, "erase", side_effect=OSError("read error")), contextlib.redirect_stdout(io.StringIO()):
            u.spare_for_going_back(self.flash, "v2")  # Going back goes on.
        self.assertEqual(spare.read_bytes(), stale)

    def test_install_accept(self):
        v2 = self.bundle("v2", 2, 1, options=("portmaster", "sys-gb"))
        result = u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(result["previous"], "v1")
        self.assertEqual(self.active(), "v2")
        self.assertEqual(u.stored_builds(self.data), ["v1", "v2"])
        self.assertEqual(u.install_build(self.flash, self.data, v2, self.pub)["action"], "already-active")
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(u.stored_builds(self.data), ["v2"])
        for root in u.paths(self.flash, self.data, "v1"):
            self.assertFalse(root.exists())
        self.assertEqual(self.active(), "v2")

    def test_the_clock_word_is_only_reached_on_the_handheld(self):
        """A card from a handheld with the fallback has a second selector. With it in
        a reader, repair, going back and keeping switch both and leave memory alone."""
        v2 = self.bundle("v2", 2, 1)
        u.install_build(self.flash, self.data, v2, self.pub)
        card = [str(self.flash), str(self.data)]
        first = (u.paths(self.flash, self.data, "v1")[0]/u.SELECTOR).read_bytes()
        board, opened, real = self.root/"compatible", [], os.open

        def watched(path, *args, **kwargs):
            if str(path).startswith("/dev/mem"):
                opened.append(path)
                raise AssertionError("opened the computer's memory")
            return real(path, *args, **kwargs)

        def run(second, *step):
            put(self.flash, u.SECOND, second)
            with contextlib.redirect_stdout(io.StringIO()):
                u.main([step[0], *card, *step[1:], str(self.pub)])
            self.assertEqual((self.flash/u.SECOND).read_bytes(), (self.flash/u.SELECTOR).read_bytes())

        for name in (None, b"raspberrypi,4-model-b\0brcm,bcm2711\0"):  # A PC, then a board of another kind.
            with self.subTest(computer=name):
                board.write_bytes(name or b"")
                with patch.object(u, "BOARD", board if name else self.root/"none"), patch.object(os, "open", watched):
                    u.install_build(self.flash, self.data, v2, self.pub)
                    run((self.flash/u.SELECTOR).read_bytes(), "build-revert")
                    self.assertEqual(self.active(), "v1")
                    u.install_build(self.flash, self.data, v2, self.pub)
                    (u.paths(self.flash, self.data, "v2")[1]/u.SYSTEM).write_bytes(b"rot")
                    put(self.flash, u.SELECTOR, b"rot")  # Repair writes it again, then the second one.
                    run(first, "build-repair", str(v2))
                    self.assertEqual(self.active(), "v2")
        with patch.object(u, "BOARD", self.root/"none"), patch.object(os, "open", watched):
            run(first, "build-accept")
        self.assertEqual((u.stored_builds(self.data), opened), (["v2"], []))

        # On the handheld it is reached: the check above could have failed.
        board.write_bytes(b"anbernic,rg34xx-sp\0allwinner,sun50i-h700\0")
        put(self.flash, u.SECOND, first)
        with patch.object(u, "BOARD", board), patch.object(os, "open", watched):
            self.assertRaisesRegex(AssertionError, "memory", u.mirror, self.flash)

    def test_switch_back_before_acceptance_only(self):
        v2 = self.bundle("v2", 2, 1)
        u.install_build(self.flash, self.data, v2, self.pub)
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual(self.active(), "v1")
        # The newer build is still there: installing it again only switches.
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.active(), "v2")
        u.accept_build(self.flash, self.data, self.pub)
        self.assertRaisesRegex(ValueError, "no previous build", u.revert_build, self.flash, self.data, self.pub)

    def test_every_switch_looks_for_saves_in_older_folders(self):
        marker = self.data/"Bird/state/saves-p2"
        v2 = self.bundle("v2", 2, 1)
        for switch in (lambda: u.install_build(self.flash, self.data, v2, self.pub),
                       lambda: u.revert_build(self.flash, self.data, self.pub),
                       lambda: u.install_build(self.flash, self.data, v2, self.pub)):
            put(self.data, "Bird/state/saves-p2", b"")
            switch()
            self.assertFalse(marker.exists())

    def test_from_the_old_numbering(self):
        """From v6.23 to 0.1.0-dev.1 and on to alpha.1. Only the signed number orders builds: by name dev is after alpha."""
        old, new, last = "v6.23-iabd7fa4", "v0.1.0-dev.1-i1234567", "v0.1.0-alpha.1-i89abcde"
        u.install_build(self.flash, self.data, self.bundle(old, 2, 1), self.pub)
        u.accept_build(self.flash, self.data, self.pub)
        bundle = self.bundle(new, 3, 2)
        self.assertEqual(u.install_build(self.flash, self.data, bundle, self.pub)["previous"], old)
        self.assertEqual(sorted(u.stored_builds(self.data)), sorted([old, new]))
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual(self.active(), old)
        u.install_build(self.flash, self.data, bundle, self.pub)
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(u.stored_builds(self.data), [new])
        u.install_build(self.flash, self.data, self.bundle(last, 4, 3), self.pub)
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(self.active(), last)

    def test_a_name_a_cut_left_empty_is_written_again(self):
        v2 = self.bundle("v2", 2, 1)
        for tree, name in zip(u.paths(self.flash, self.data, "v2"), (".complete", u.SYSTEM)):
            put(u.staging(tree), name, b"")
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.active(), "v2")

    def test_half_a_description_does_not_stop_the_next_update(self):
        """A cut between build.json and build.sig, or while an older one is deleted."""
        v2, v3 = self.bundle("v2", 2, 1), self.bundle("v3", 3, 1)

        def stop(at):
            count = [0]

            def step(path, synced=u.sync_volume):
                synced(path)
                count[0] += 1
                if count[0] == at:
                    raise InterruptedError
            return patch.object(u, "sync_volume", step)
        for member in u.BUILD_MEMBERS:
            for at in range(1, 40):
                u.install_build(self.flash, self.data, v2, self.pub)
                u.revert_build(self.flash, self.data, self.pub)
                (self.data/f"Bird/runtime/v2.{member}").unlink()
                with self.assertRaisesRegex(ValueError, "previous update first"):
                    u.install_build(self.flash, self.data, v3, self.pub)
                with stop(at), contextlib.suppress(InterruptedError):
                    u.accept_build(self.flash, self.data, self.pub)
                    break  # Not cut any more.
                u.accept_build(self.flash, self.data, self.pub)
            self.assertGreater(at, 5)
            self.assertEqual(u.stored_builds(self.data), ["v1"])
            self.assertEqual([p.name for root in u.paths(self.flash, self.data, "v1")
                              for p in root.parent.iterdir() if p.is_dir()], ["v1", "v1"])
        u.install_build(self.flash, self.data, v3, self.pub)
        self.assertEqual(self.active(), "v3")

    def test_either_trusted_key(self):
        for number, key in ((2, self.spare), (3, self.key)):
            bundle = self.bundle(f"v{number}", number, number-1, key=key)
            u.install_build(self.flash, self.data, bundle, self.trusted)
            u.accept_build(self.flash, self.data, self.trusted)
        bundle = self.bundle("v4", 4, 3, key=self.other)
        self.assertRaisesRegex(ValueError, "signature verification", u.install_build,
                               self.flash, self.data, bundle, self.trusted)

    def test_two_builds_always_fit_on_the_boot_drive(self):
        """BIRD stays at 128 MiB (dani, 2026-12-25). A build is refused when it is
        signed, long before a card would refuse it for lack of room."""
        self.assertEqual(layout.BOOT_MIB, 128)
        # What FAT32 leaves of it, both tables and the reserved sectors taken off
        # generously, then the margin of an install and 4 MiB for everything else.
        self.assertGreaterEqual((layout.BOOT_MIB << 20) - (2 << 20), 2*u.BOOT_ROOM + u.MARGIN + (4 << 20))
        self.assertLess(u.KERNEL_LIMIT*2, u.BOOT_ROOM)
        needs = u.boot_room(u.inventory(self.bundle("v4", 4, 1)/"boot"))
        with patch.object(u, "BOOT_ROOM", needs + 200):  # The digits of a size may differ.
            self.bundle("v2", 2, 1)
        with patch.object(u, "BOOT_ROOM", needs - 200):
            self.assertRaisesRegex(ValueError, "beside the build before", self.bundle, "v3", 3, 1)
        self.assertFalse((self.root/"bundle-v3/build.json").exists())

    def test_trust_files(self):
        one = self.pub.read_bytes()
        third = self.keys("third", self.key, self.spare, self.other).read_bytes()
        more = []
        for n in range(4):  # Two builds' keys, all of them different, and one too many.
            subprocess.run(["openssl", "genrsa", "-out", self.root/f"extra{n}", "2048"], check=True, capture_output=True)
            more.append(subprocess.check_output(["openssl", "pkey", "-in", self.root/f"extra{n}", "-pubout"]))
        (self.root/"six").write_bytes(third + b"".join(more[:3]))
        self.assertEqual(len(u.public_keys(self.root/"six")), 6)
        for text in (b"", one*2, one+b"extra\n", third + b"".join(more), one[:-40]):
            (self.root/"bad").write_bytes(text)
            self.assertRaisesRegex(ValueError, "one to six different", u.public_keys, self.root/"bad")
        self.assertEqual([size for size, _ in u.public_keys(self.trusted)], [384, 256])

    def test_replacing_a_key_over_an_update(self):
        """The spare signs the transition. The old key stays trusted until it
        is accepted, then only the new pair remains."""
        new = self.root/"new-release"
        subprocess.run(["openssl", "genrsa", "-out", new, "3072"], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", new, "-pubout", "-out", new.with_suffix(".pub")], check=True)
        after, during = self.keys("after", new, self.spare), self.keys("during", new, self.spare, self.key)
        v2 = self.bundle("v2", 2, 1, key=self.spare)
        u.install_build(self.flash, self.data, v2, during)
        self.assertRaisesRegex(ValueError, "signature verification", u.accept_build, self.flash, self.data, after)
        u.accept_build(self.flash, self.data, during)
        stale = self.bundle("v3", 3, 2, key=self.key)
        self.assertRaisesRegex(ValueError, "signature verification", u.install_build,
                               self.flash, self.data, stale, after)
        v4 = self.bundle("v4", 4, 2, key=new)
        u.install_build(self.flash, self.data, v4, after)
        self.assertEqual(u.installed_build(self.flash, self.data, after)["release"], "v4")

    def test_signature_matches_openssl(self):
        """Handhelds have no openssl, so the check is our own."""
        root, body = self.root, b"any description"
        def refused(reason, *args):
            self.assertRaisesRegex(ValueError, reason, u.check_signature, *args)
        for bits in ("2048", "3072", "4096"):
            subprocess.run(["openssl", "genrsa", "-out", root/"k", bits], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", root/"k", "-pubout", "-out", root/"p"], check=True)
            sig = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", root/"k"], input=body)
            u.check_signature(body, sig, root/"p")
            refused("verification failed", body+b"x", sig, root/"p")
            refused("verification failed", body, sig[:-1]+bytes([sig[-1] ^ 1]), root/"p")
            refused("verification failed", body, b"\0"+sig, root/"p")
            refused("verification failed", body, b"", root/"p")
            refused("verification failed", body, sig, self.pub)
            sha1 = subprocess.check_output(["openssl", "dgst", "-sha1", "-sign", root/"k"], input=body)
            refused("verification failed", body, sha1, root/"p")
        refused("RSA public keys", body, sig, root/"k")
        for kind in (["-algorithm", "ED25519"], ["-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072",
                                                 "-pkeyopt", "rsa_keygen_pubexp:3"]):
            made = subprocess.run(["openssl", "genpkey", *kind, "-out", root/"e"], capture_output=True)
            if made.returncode == 0:
                subprocess.run(["openssl", "pkey", "-in", root/"e", "-pubout", "-out", root/"p"], check=True)
                refused("RSA public keys", body, sig, root/"p")

    def test_a_build_names_its_loaders(self):
        first, second, *_ = u.LOADERS
        self.assertEqual(first, u.LOADER)
        path = self.bundle("v2", 2, 1)
        for loader in u.LOADERS:
            self.assertEqual(set(u.verify_build(path, self.pub, loader)["loaders"]), set(u.LOADERS))
        for release, only, other in (("v3", first, second), ("v4", second, first)):
            with patch.object(u, "LOADERS", {only: 1}):
                path = self.bundle(release, 3, 1)
            u.verify_build(path, self.pub, only)
            before = host_files.inventory(u, self.root)
            for refused in (other, "0"*64):
                self.assertRaisesRegex(ValueError, "not signed for this card's loader", u.install_build,
                                       self.flash, self.data, path, self.pub, loader=refused)
                self.assertRaisesRegex(ValueError, "not signed for this card's loader", u.repair_build,
                                       self.flash, self.data, path, self.pub, loader=refused)
            self.assertEqual(host_files.inventory(u, self.root), before)

    def test_refusals_leave_the_card_unchanged(self):
        before = host_files.inventory(u, self.root)
        cases = [
            (self.bundle("v0", 0, 0), "older build"),
            (self.bundle("v3", 3, 2), "build skipped"),
            (self.bundle("v1b", 1, 0), "older build"),
            (self.bundle("v4", 4, 1, key=self.other), "signature verification"),
        ]
        for bundle, reason in cases:
            with self.subTest(reason=reason):
                self.assertRaisesRegex(ValueError, reason, u.install_build,
                                       self.flash, self.data, bundle, self.pub)
                self.assertEqual(self.active(), "v1")
        after = host_files.inventory(u, self.root)
        self.assertEqual({k: v for k, v in after.items() if k.startswith(("boot/", "data/"))},
                         {k: v for k, v in before.items() if k.startswith(("boot/", "data/"))})

    def test_over_usb_the_builds_in_between_may_be_left_out(self):
        v4 = self.bundle("v4", 4, 3)
        self.assertRaisesRegex(ValueError, "build skipped", u.install_build, self.flash, self.data, v4, self.pub)
        self.assertEqual(self.active(), "v1")
        u.install_build(self.flash, self.data, v4, self.pub, skip=True)
        self.assertEqual(self.active(), "v4")
        # Nothing else is let through.
        self.assertRaisesRegex(ValueError, "older build", u.install_build,
                               self.flash, self.data, self.bundle("v3", 3, 2), self.pub, skip=True)
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual(self.active(), "v1")

    def test_a_card_keeps_the_start_file_of_its_screen(self):
        self.with_panel2()
        boot = u.paths(self.flash, self.data, "v1")[0]
        put(self.flash, u.SELECTOR, (boot/u.PANEL2).read_bytes())  # as bird-rescue leaves it
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.PANEL2))
        # A build that would leave this handheld dark is refused before any change.
        before = host_files.inventory(u, self.flash), host_files.inventory(u, self.data)
        with self.assertRaisesRegex(ValueError, "does not support this handheld's screen"):
            u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        self.assertEqual((host_files.inventory(u, self.flash), host_files.inventory(u, self.data)), before)
        shutil.rmtree(self.root/"bundle-v2")
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1, panel2=True), self.pub)
        now = (self.flash/u.SELECTOR).read_bytes()
        self.assertEqual(now, (u.paths(self.flash, self.data, "v2")[0]/u.PANEL2).read_bytes())
        self.assertIn(b"/bird-releases/v2/"+u.PANEL2_TREE.encode()+b"\n", now)
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.PANEL2))
        (boot/u.PANEL2_TREE).write_bytes(b"rot")
        u.repair_build(self.flash, self.data, self.v1, self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.PANEL2))

    def test_a_card_keeps_its_speed(self):
        """docs/CARD_1V8.md: whatever writes a start file writes the one of the card's choice."""
        self.keeps_its_speed(False, u.SELECTOR, True)

    def test_a_card_keeps_the_usual_speed(self):
        self.keeps_its_speed(False, u.SELECTOR, False)

    def test_a_revised_screen_keeps_its_speed(self):
        self.keeps_its_speed(True, u.PANEL2, True)

    def test_a_revised_screen_keeps_the_usual_speed(self):
        self.keeps_its_speed(True, u.PANEL2, False)

    def keeps_its_speed(self, screens, usual, fast):
        self.with_panel2(screens, speeds=True)
        boot = u.paths(self.flash, self.data, "v1")[0]
        put(self.flash, u.SELECTOR, (boot/usual).read_bytes())
        self.assertEqual(u.start_file(self.flash), usual)
        start = u.FASTER[usual] if fast else usual
        for _ in range(2):
            u.card_speed(self.flash, self.data, self.pub, fast)
        chosen = (boot/start).read_bytes()
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
        self.assertEqual(chosen.split().count(u.CARD_FAST), fast)
        (boot/"KERNEL").write_bytes(b"rot")
        u.repair_build(self.flash, self.data, self.v1, self.pub)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1, panel2=screens, speeds=True), self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v2", start))
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
        u.accept_build(self.flash, self.data, self.pub)
        # Back to the other speed, and to the first.
        u.card_speed(self.flash, self.data, self.pub, not fast)
        self.assertEqual(u.start_file(self.flash), usual if fast else u.FASTER[usual])
        u.card_speed(self.flash, self.data, self.pub, fast)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
        # A build with one start file: the usual one, and the card is at 3.3 V.
        u.install_build(self.flash, self.data, self.bundle("v3", 3, 1, panel2=screens), self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v3", usual))
        self.assertNotIn(u.CARD_FAST, (self.flash/u.SELECTOR).read_bytes())
        self.assertRaisesRegex(ValueError, "one card speed", u.card_speed, self.flash, self.data, self.pub, True)

    def test_a_card_from_before_the_choice_stays_fast(self):
        self.with_panel2(False, speeds="before")
        old = (self.flash/u.SELECTOR).read_bytes()
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.SELECTOR))
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1, speeds=True), self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v2", u.FASTER[u.SELECTOR]))
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), old)

    def test_an_unreadable_start_file_means_the_usual_speed(self):
        self.with_panel2(False, speeds=True)
        u.card_speed(self.flash, self.data, self.pub, True)
        (self.flash/u.SELECTOR).write_bytes(b"torn")
        u.repair_build(self.flash, self.data, self.v1, self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.SELECTOR))

    def test_only_the_word_may_differ_between_the_card_speeds(self):
        fast = u.FASTER[u.SELECTOR]
        def bad(change):
            path = self.root/"bad"
            shutil.rmtree(path, ignore_errors=True)
            fixture(path/"boot", path/"runtime", "v2", ["music"], speeds=True)
            change(path/"boot")
            manifest = path/"boot/deploy-manifest.tsv"
            rows = [r for r in manifest.read_text().splitlines() if not r.startswith("file\t")]
            rows += [f"file\t{name}\t644\t{size}\t{sha}" for name, (size, sha) in u.inventory(path/"boot").items()
                     if name not in ("deploy-manifest.tsv", ".complete")]
            manifest.write_text("\n".join(rows)+"\n")
            (path/"boot/.complete").write_text(u.record(manifest)[1])
            u.sign_build(path, self.key, 2, 1)
        bad(lambda boot: None)
        for change in (lambda boot: (boot/fast).unlink(), lambda boot: (boot/fast).write_bytes((boot/u.SELECTOR).read_bytes()),
                       lambda boot: (boot/fast).write_bytes((boot/fast).read_bytes().replace(b"APPEND", b"APPEND quiet")),
                       lambda boot: (boot/u.SELECTOR).write_bytes((boot/fast).read_bytes())):
            self.assertRaisesRegex(ValueError, "start file for the fast card", bad, change)
        self.assertRaisesRegex(ValueError, "START does not know the fast card", bad,
                               lambda boot: (boot/u.START).write_bytes(start_file()))

    def test_an_rg_sp_takes_only_its_own_builds(self):
        self.with_panel2(u.RG_SP)
        boot = u.paths(self.flash, self.data, "v1")[0]
        put(self.flash, u.SELECTOR, (boot/u.RG_SP).read_bytes())  # as bird-rescue leaves it
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.RG_SP))
        # The revised RG34XX-SP's tree would light its screen, and have sticks.
        for other in (False, True):
            before = host_files.inventory(u, self.flash), host_files.inventory(u, self.data)
            with self.assertRaisesRegex(ValueError, "does not support this handheld's screen"):
                u.install_build(self.flash, self.data, self.bundle("v2", 2, 1, panel2=other), self.pub)
            self.assertEqual((host_files.inventory(u, self.flash), host_files.inventory(u, self.data)), before)
            shutil.rmtree(self.root/"bundle-v2")
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1, panel2=u.RG_SP), self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v2", u.RG_SP))
        u.revert_build(self.flash, self.data, self.pub)
        self.assertEqual((self.active(), u.start_file(self.flash)), ("v1", u.RG_SP))

    def test_the_known_screen_never_notices(self):
        self.with_panel2()
        for bundle in (self.bundle("v2", 2, 1, panel2=True), self.bundle("v3", 3, 2)):
            u.install_build(self.flash, self.data, bundle, self.pub)
            u.accept_build(self.flash, self.data, self.pub)
            self.assertEqual(u.start_file(self.flash), u.SELECTOR)
            self.assertNotIn(b"panel2", (self.flash/u.SELECTOR).read_bytes())

    def test_only_the_tree_may_differ_between_the_start_files(self):
        def signed(release, change):
            path = self.root/f"bad-{release}"
            fixture(path/"boot", path/"runtime", release, ["music"], panel2=True)
            change(path/"boot")
            manifest = path/"boot/deploy-manifest.tsv"
            rows = [r for r in manifest.read_text().splitlines() if not r.startswith("file\t")]
            rows += [f"file\t{name}\t644\t{size}\t{sha}" for name, (size, sha) in u.inventory(path/"boot").items()
                     if name not in ("deploy-manifest.tsv", ".complete")]
            manifest.write_text("\n".join(rows)+"\n")
            (path/"boot/.complete").write_text(u.record(manifest)[1])
            u.sign_build(path, self.key, 2, 1)
        signed("v2", lambda boot: None)
        swap = lambda boot, a, b: (boot/u.PANEL2).write_bytes((boot/u.PANEL2).read_bytes().replace(a, b))
        for change in (lambda boot: swap(boot, b"APPEND", b"APPEND quiet"), lambda boot: swap(boot, b"panel2.img", b"x.img"),
                       lambda boot: (boot/u.PANEL2).unlink(), lambda boot: (boot/u.PANEL2_TREE).unlink(),
                       lambda boot: (boot/u.SELECTOR).write_bytes((boot/u.PANEL2).read_bytes())):
            shutil.rmtree(self.root/"bad-v2")
            with self.assertRaisesRegex(ValueError, "invalid start file for the revised screen"):
                signed("v2", change)

        def both(boot):
            put(boot, u.RG_SP_TREE, b"tree")
            put(boot, u.RG_SP, u.second_panel((boot/u.SELECTOR).read_bytes(), "v2", u.RG_SP))
        shutil.rmtree(self.root/"bad-v2")
        self.assertRaisesRegex(ValueError, "RG SP at once", signed, "v2", both)

    def test_altered_bundle(self):
        v2 = self.bundle("v2", 2, 1)
        (v2/"runtime"/u.SYSTEM).write_bytes(b"tampered")
        self.assertRaisesRegex(ValueError, "altered bundle", u.install_build,
                               self.flash, self.data, v2, self.pub)

    def test_modified_or_unknown_base_is_never_a_base(self):
        v2 = self.bundle("v2", 2, 1)
        system = u.paths(self.flash, self.data, "v1")[1]/u.SYSTEM
        original = system.read_bytes()
        system.write_bytes(b"swapped in place")
        self.assertRaisesRegex(ValueError, "differ from their signed description",
                               u.install_build, self.flash, self.data, v2, self.pub)
        system.write_bytes(original)
        for path in u.described(self.data, "v1"):
            path.unlink()
        self.assertRaisesRegex(ValueError, "no signed description",
                               u.install_build, self.flash, self.data, v2, self.pub)
        # The same build's bundle repairs it into a valid base.
        u.repair_build(self.flash, self.data, self.v1, self.pub)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.active(), "v2")

    def test_repair_rewrites_only_damage(self):
        system = u.paths(self.flash, self.data, "v1")[1]/u.SYSTEM
        system.write_bytes(b"bit rot")
        kernel = u.paths(self.flash, self.data, "v1")[0]/"KERNEL"
        kernel.unlink()
        launcher = u.paths(self.flash, self.data, "v1")[0]/"bird/bird-launcher"
        stamp = launcher.stat().st_mtime_ns
        u.repair_build(self.flash, self.data, self.v1, self.pub)
        self.assertEqual(self.active(), "v1")
        self.assertEqual(launcher.stat().st_mtime_ns, stamp)

    def test_one_update_at_a_time(self):
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        self.assertRaisesRegex(ValueError, "accept or switch back", u.install_build,
                               self.flash, self.data, self.bundle("v3", 3, 2), self.pub)

    def test_every_interruption_resumes(self):
        steps = []
        v2 = self.bundle("v2", 2, 1)
        probe = self.root/"probe"
        host_files.copytree(self.root/"boot", probe/"boot")
        host_files.copytree(self.root/"data", probe/"data")
        u.install_build(probe/"boot", probe/"data", v2, self.pub, checkpoint=steps.append)
        self.assertIn("activated", steps)
        self.assert_config_unchanged(probe/"boot")
        for stop in range(len(steps)):
            with self.subTest(stop=steps[stop]):
                flash, data = self.root/f"cut{stop}/boot", self.root/f"cut{stop}/data"
                host_files.copytree(self.root/"boot", flash)
                host_files.copytree(self.root/"data", data)
                seen = []

                def cut(step):
                    seen.append(step)
                    if len(seen) == stop + 1:
                        raise InterruptedError(step)
                self.assertRaises(InterruptedError, u.install_build, flash, data, v2, self.pub,
                                  checkpoint=cut)
                self.assert_config_unchanged(flash)
                # Whatever survived, one build is selected and intact.
                self.assertIn(u.installed_build(flash, data, self.pub)["release"], ("v1", "v2"))
                u.install_build(flash, data, v2, self.pub)
                self.assertEqual(u.installed_build(flash, data, self.pub)["release"], "v2")
                self.assert_config_unchanged(flash)
                u.accept_build(flash, data, self.pub)
                self.assertEqual(u.stored_builds(data), ["v2"])
                self.assert_config_unchanged(flash)
                shutil.rmtree(self.root/f"cut{stop}")

    def test_process_death_at_every_write(self):
        v2 = self.bundle("v2", 2, 1)
        spawn = multiprocessing.get_context("spawn")
        snapshot = self.root/"snapshot"
        quiet = contextlib.redirect_stdout(io.StringIO())

        def save():
            shutil.rmtree(snapshot, ignore_errors=True)
            for part in ("boot", "data"):
                host_files.copytree(self.root/part, snapshot/part)

        def restore():
            for part in ("boot", "data"):
                shutil.rmtree(self.root/part)
                host_files.copytree(snapshot/part, self.root/part)

        cuts, died = 0, set()
        for action, end in (("build-install", "v2"), ("build-revert", "v1"),
                            ("build-install", "v2"), ("build-accept", "v2")):
            argv = [action, str(self.flash), str(self.data)] + (
                [str(v2)] if action == "build-install" else []) + [str(self.pub)]
            save()
            for operation in ("mkdir", "copyfileobj", "replace", "rename", "unlink", "rmdir"):
                for nth in range(1, 200):
                    restore()
                    proc = spawn.Process(target=death, args=(argv, operation, nth))
                    proc.start()
                    proc.join(60)
                    code = proc.exitcode
                    proc.close()
                    self.assertIn(code, (0, 91), (action, operation, nth))
                    if code == 0:
                        break
                    cuts += 1
                    died.add((action, operation))
                    # After any death one intact build is selected, and
                    # running the same command again finishes the job.
                    self.assertIn(self.active(), ("v1", "v2"), (action, operation, nth))
                    with quiet:
                        u.main(argv)
                    self.assertEqual(self.active(), end, (action, operation, nth))
            restore()
            with quiet:
                u.main(argv)
            self.assertEqual(self.active(), end)
        self.assertEqual(u.stored_builds(self.data), ["v2"])
        for root in (self.flash, self.data):
            self.assertFalse(list(root.rglob(u.SCRATCH)))
            self.assertFalse(list(root.rglob("*.installing")))
        self.assertGreater(cuts, 20)
        self.assertIn(("build-accept", "rmdir"), died)  # Also where rmtree does it.
        print(f"{cuts} process deaths: install, switch back, install, accept")

    def test_cli(self):
        v2 = self.root/"cli-bundle"
        fixture(v2/"boot", v2/"runtime", "v2", ["music"])
        u.main(["build-sign", "--build", "2", "--follows", "1", str(v2), str(self.key)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            u.main(["build-verify", str(v2), str(self.pub)])
            u.main(["build-install", str(self.flash), str(self.data), str(v2), str(self.pub)])
        self.assertIn('"build":2', out.getvalue())
        self.assertEqual(self.active(), "v2")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            u.main(["build-sign", str(v2), str(self.key)])


if __name__ == "__main__":
    unittest.main()
