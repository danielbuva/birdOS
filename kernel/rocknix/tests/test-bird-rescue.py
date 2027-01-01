#!/usr/bin/env python3
"""launcher/bird-rescue.c against offline.py on the same disposable cards."""
import host_files
import importlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import offline as u
import rescue

fixtures = importlib.import_module("test-offline-build")
put = importlib.import_module("test-offline").put
DONE, REFUSED, BROKEN, NO_FILE, CUT = 0, 1, 2, 3, 91


def build_host(public, work, device=None):
    """The tool's own logic for this host, with the key it would ship."""
    work.mkdir()
    (work/"bird-rescue-trust.h").write_text(rescue.header(public))
    tool = work/"bird-rescue"
    display = [f'-DBIRD_CONTRACT_HEADER="{rescue.ROOT}/devices/{device}/bird-device-contract.h"'] if device else []
    subprocess.run([os.environ.get("CC", "clang"), "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-DBIRD_RESCUE_HOST", *display, "-I", work, rescue.ROOT/"launcher/bird-rescue.c", "-o", tool], check=True)
    return tool


class Rescue(fixtures.BuildFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tool = build_host(cls.trusted, Path(cls.temp.name)/"tool")

    def setUp(self):
        super().setUp()
        self.boot, self.runtime = u.paths(self.flash, self.data, "v1")
        self.incoming = self.data/"Bird/incoming/v1"

    def run_tool(self, *args, **env):
        p = subprocess.run([self.tool, args[0], self.flash, self.data, *args[1:]], capture_output=True,
                           env=dict(os.environ, **env))
        self.log = p.stderr.decode()
        self.said = p.stdout.decode().strip()
        self.assert_config_unchanged()  # after success, refusal, or any cut
        return p.returncode

    def offer_bundle(self, source=None):
        shutil.rmtree(self.incoming, ignore_errors=True)
        shutil.copytree(source or self.v1, self.incoming)

    def card(self):
        return {k: v for k, v in host_files.inventory(u, self.root).items() if k.startswith(("boot/", "data/"))}

    def refused(self, reason, *args, **env):
        before = self.card()
        self.assertEqual(self.run_tool(*(args or ("repair", "v1")), **env), REFUSED, self.log)
        self.assertIn(reason, self.log)
        self.assertEqual(self.card(), before)

    def damage(self):
        """Every class of file: missing, short, same-size wrong, torn metadata."""
        (self.boot/"KERNEL").unlink(missing_ok=True)
        (self.boot/"bird/supervisor.sh").write_bytes(b"")
        (self.runtime/u.SYSTEM).write_bytes(b"xx")
        (self.boot/".complete").write_bytes(b"0"*64)
        shutil.rmtree(self.runtime/"packs", ignore_errors=True)
        (self.data/"Bird/runtime/v1.build.sig").write_bytes(b"torn")
        (self.flash/u.SELECTOR).write_bytes(b"torn")

    def assert_repaired(self):
        self.assertEqual(self.active(), "v1")
        self.assertFalse(self.incoming.exists())
        self.assertEqual([p for p in self.root.glob("[bd]*/**/"+u.SCRATCH) if "bundle" not in str(p)], [])

    def test_repairs_what_the_updater_accepts(self):
        self.damage()
        self.assertRaises((OSError, ValueError, subprocess.CalledProcessError), self.active)
        (self.boot/u.GAP).touch()  # A power cut while KERNEL's place was made.
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assert_repaired()
        self.assertFalse((self.boot/u.GAP).exists())
        # Byte for byte the same card as the host updater's own repair.
        ours = self.card()
        self.damage()
        u.repair_build(self.flash, self.data, self.v1, self.pub)
        self.assertEqual(self.card(), ours)

    def test_nothing_waiting_and_nothing_damaged(self):
        before = self.card()
        self.assertEqual(self.run_tool("repair", "v1"), DONE)
        self.assertEqual(self.log, "")
        self.assertEqual(self.card(), before)
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE)
        self.assertIn("nothing was damaged", self.log)
        self.assertEqual(self.card(), before)
        self.assert_repaired()

    def test_interrupted_at_every_change(self):
        """A lost battery at any change is fixed by running the same repair again."""
        cuts = 0
        for cut in range(1, 400):
            self.damage()
            self.offer_bundle()
            status = self.run_tool("repair", "v1", BIRD_RESCUE_CUT=str(cut))
            if status == DONE:
                break
            self.assertEqual(status, CUT, self.log)
            cuts += 1
            self.assertEqual(self.run_tool("repair", "v1"), DONE, f"cut {cut}: {self.log}")
            if self.incoming.exists():  # cut once build.json was gone: at most its signature stays
                self.assertLessEqual({p.name for p in self.incoming.iterdir()}, {"build.sig"})
                shutil.rmtree(self.incoming)
            self.assert_repaired()
        self.assertEqual(status, DONE)
        self.assertGreater(cuts, 30)

    @unittest.skipUnless(sys.platform == "linux", "exchanging two files is Linux's")
    def test_on_fat_files_are_exchanged_and_a_cut_leaves_nothing(self):
        fat = dict(BIRD_RESCUE_FAT=str(self.flash))
        leftovers = [self.flash/name for name in ("extlinux/"+u.SCRATCH, "bird-releases/"+u.SCRATCH,
                                                  "bird-releases/"+u.GAP, "FSCK0000.REC", "fsck0001.rec")]
        plain = self.flash/"FSCK0000.TXT"
        plain.write_bytes(b"not the check's")
        for cut in range(1, 400):
            self.damage()
            (self.boot/"KERNEL").write_bytes(b"rot")  # There, so it is exchanged.
            self.offer_bundle()
            for path in leftovers:
                path.write_bytes(b"left")
            status = self.run_tool("repair", "v1", BIRD_RESCUE_CUT=str(cut), **fat)
            if status == DONE:
                break
            self.assertEqual(status, CUT, self.log)
            self.assertEqual(self.run_tool("repair", "v1", **fat), DONE, f"cut {cut}: {self.log}")
            if self.incoming.exists():
                shutil.rmtree(self.incoming)
            self.assert_repaired()
        self.assertGreater(cut, 40)
        self.assert_repaired()
        self.assertEqual([p for p in leftovers if p.exists()], [])
        self.assertTrue(plain.exists())
        plain.unlink()
        self.damage()
        self.offer_bundle()
        self.refused("can not replace a file safely", BIRD_RESCUE_REFUSE="1", **fat)

    def test_refusals_change_nothing(self):
        self.damage()
        self.offer_bundle(self.bundle("v2", 2, 1))
        self.refused("another build")
        self.offer_bundle()
        body = bytearray((self.incoming/"build.json").read_bytes())
        body[-30] ^= 1
        (self.incoming/"build.json").write_bytes(body)
        self.refused("wrong signature")
        self.offer_bundle()
        sig = self.incoming/"build.sig"
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.other, "-out", sig,
                        self.incoming/"build.json"], check=True)
        self.refused("wrong signature")
        for bad in (b"", bytes(384), b"\xff"*384, bytes(383), bytes(4000)):
            sig.write_bytes(bad)
            self.refused("signature" if bad else "build.sig")
        self.offer_bundle()
        (self.incoming/"boot/KERNEL").write_bytes(b"tampered")
        self.refused("missing or damaged in the bundle: KERNEL")
        (self.incoming/"boot/KERNEL").unlink()
        self.refused("missing or damaged in the bundle: KERNEL")
        self.offer_bundle()
        self.refused("not enough free space", BIRD_RESCUE_FREE="4300000")
        # Not even the space held back for saves would do: it stays.
        room = self.data/u.ROOM
        put(self.data, u.ROOM, b"")
        os.truncate(room, 1000)
        self.refused("not enough free space", BIRD_RESCUE_FREE="4000000")
        self.refused("unknown running build", "repair", "../v1")

    def test_a_full_card_gives_up_the_space_for_saves(self):
        """And only when it needs it, and never a folder or a link of that name."""
        room = self.data/u.ROOM
        put(self.data, u.ROOM, b"")
        os.truncate(room, 64 << 20)
        full = dict(BIRD_RESCUE_FREE="1000000", BIRD_RESCUE_ROOM=room)
        self.damage()
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assertTrue(room.is_file())
        self.damage()
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1", **full), DONE, self.log)
        self.assertFalse(room.exists())
        self.assert_repaired()
        room.mkdir()
        self.damage()
        self.offer_bundle()
        self.refused("not enough free space", **full)
        room.rmdir()
        room.symlink_to(__file__)
        self.assertEqual(self.run_tool("repair", "v1", **full), REFUSED, self.log)
        self.assertTrue(room.is_symlink())

    def test_the_offline_spare_repairs_too(self):
        for name in u.BUILD_MEMBERS:
            (self.v1/name).unlink()
        u.sign_build(self.v1, self.spare, 1, 0)
        self.damage()
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assertEqual(u.installed_build(self.flash, self.data, self.trusted)["release"], "v1")

    def test_after_a_key_is_replaced(self):
        """What the tool of a transition build, signed by the spare, does."""
        new = self.root/"new-release"
        subprocess.run(["openssl", "genrsa", "-out", new, "3072"], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", new, "-pubout", "-out", new.with_suffix(".pub")], check=True)
        lost = build_host(self.keys("lost", new, self.spare, self.key), self.root/"lost")
        leaked = build_host(self.keys("leaked", new, self.spare), self.root/"leaked")
        v2 = self.bundle("v2", 2, 1, key=self.spare)
        u.install_build(self.flash, self.data, v2, self.trusted)
        # A lost key that stays listed still verifies the previous build.
        self.tool = lost
        self.assertEqual((self.run_tool("offered"), self.said), (0, "v1"))
        # A dropped key cannot, so there is nothing to switch back to.
        self.tool = leaked
        self.assertEqual(self.run_tool("offered"), 1)
        # Its builds are refused. The transition build still repairs.
        self.v1, self.incoming = v2, self.data/"Bird/incoming/v2"
        stolen = self.root/"stolen"
        shutil.copytree(v2, stolen)
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.key, "-out", stolen/"build.sig",
                        stolen/"build.json"], check=True)
        self.offer_bundle(stolen)
        self.refused("wrong signature", "repair", "v2")
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)

    def test_signed_but_unsupported_descriptions(self):
        """Correctly signed text the parser must not guess about."""
        good = json.loads((self.v1/"build.json").read_bytes())
        def signed(body):
            self.offer_bundle()
            (self.incoming/"build.json").write_bytes(body)
            (self.incoming/"build.sig").write_bytes(subprocess.check_output(
                ["openssl", "dgst", "-sha256", "-sign", self.key], input=body))
        size = good["boot"]["KERNEL"]
        for change in (dict(schema="bird-build-v2"), dict(contract={}), dict(extra=1), dict(follows=9),
                       dict(boot={"../KERNEL": size}), dict(boot={"a//b": size}), dict(boot={"KERNEL.": size}),
                       dict(boot={"/KERNEL": size}), dict(boot={".bird-write": size}),
                       dict(boot={"KERNEL": [-1, size[1]]}), dict(boot={"KERNEL": [1, "A"*64]}),
                       dict(runtime={f"f{i}": size for i in range(1025)})):
            with self.subTest(change=list(change)):
                signed(u.encode({**good, **change}))
                self.refused("unsupported build description")
        for body in (json.dumps(good).encode(), u.encode(good)+b"\n", u.encode(good)[:-1]):
            signed(body)
            self.refused("unsupported build description")
        for name in ("model", "layout"):
            signed(u.encode({**good, "contract": {k: v for k, v in good["contract"].items() if k != name}}))
            self.refused("unsupported build description")

    def test_never_turns_one_variant_into_another(self):
        other = self.root/"variant"
        importlib.import_module("test-offline").fixture(other/"boot", other/"runtime", "v1", ["sys-gb"])
        u.sign_build(other, self.key, 1, 0)
        self.offer_bundle(other)
        self.refused("another description")
        (self.data/"Bird/runtime/v1.build.json").unlink()
        self.refused("other options")
        # components.py writes the installed plan with spaces.
        plan = self.runtime/"components.json"
        plan.write_text(json.dumps(json.loads(plan.read_text()), sort_keys=True)+"\n")
        self.refused("other options")

    def test_a_card_without_a_description_gets_one(self):
        for name in u.BUILD_MEMBERS:
            (self.data/"Bird/runtime"/f"v1.{name}").unlink()
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assert_repaired()

    def test_keeps_the_settings_image_layout_and_selection(self):
        self.damage()
        self.offer_bundle()
        layout = self.data/"Bird/layout"
        layout.write_bytes(b"bird-layout-v1-B\n")
        self.refused("another card layout")
        layout.write_bytes(b"bird-layout-v1-A\n")
        with (self.data/u.STORAGE).open("r+b") as f:
            f.seek(1080)
            f.write(b"\0\0")
            f.flush()
            self.refused("settings image damaged")
            f.seek(1080)
            f.write(b"\x53\xef")
        put(self.flash, u.SELECTOR, (self.boot/u.SELECTOR).read_bytes().replace(b"v1", b"v9"))
        self.refused("another build is selected: v9")
        put(self.flash, "bird-releases/bird-dev-1/x", b"")
        self.refused("developer files")

    def test_ambiguous_names_and_foreign_files(self):
        (self.boot/"KERNEL").rename(self.boot/"kernel")
        self.offer_bundle()
        self.refused("ambiguous file name: KERNEL")
        (self.boot/"kernel").rename(self.boot/"KERNEL")
        (self.boot/"KERNEL").write_bytes(b"bad")
        # A bundle folder may hold files the description doesn't name. They stay.
        put(self.incoming, "boot/notes.txt", b"mine")
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assertEqual((self.incoming/"boot/notes.txt").read_bytes(), b"mine")
        self.assertEqual(self.active(), "v1")

    def test_switch_back_only_before_acceptance(self):
        self.assertEqual(self.run_tool("offered"), 1)
        v2 = self.bundle("v2", 2, 1)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual((self.run_tool("offered"), self.said), (0, "v1"))
        for cut in range(1, 40):
            status = self.run_tool("revert", BIRD_RESCUE_CUT=str(cut))
            self.assertIn(self.active_after_cut(), ("v1", "v2"))
            if status == DONE:
                break
            self.assertEqual(status, CUT)
        self.assertGreater(cut, 3)
        self.assertEqual(self.active(), "v1")
        if sys.platform == "linux":  # The same on FAT, where the two selectors are exchanged.
            fat = dict(BIRD_RESCUE_FAT=str(self.flash))
            u.install_build(self.flash, self.data, v2, self.pub)
            self.assertEqual(self.run_tool("revert", BIRD_RESCUE_REFUSE="1", **fat), 2)
            self.assertEqual(self.active(), "v2")
            for cut in range(1, 40):
                status = self.run_tool("revert", BIRD_RESCUE_CUT=str(cut), **fat)
                self.assertIn(self.active_after_cut(), ("v1", "v2"))
                if status == DONE:
                    break
                if status != CUT:  # Selected already, only the old file was left.
                    break
            self.assertEqual(self.active(), "v1")
        # The newer build is not offered as "previous", and stays installable.
        self.assertEqual(self.run_tool("offered"), 1)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.active(), "v2")
        old = u.paths(self.flash, self.data, "v1")[0]/"KERNEL"
        kept = old.read_bytes()
        old.write_bytes(b"rot")
        self.refused("previous build is damaged: KERNEL", "revert")
        old.write_bytes(kept)
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(self.run_tool("offered"), 1)

    def sign_again(self, folder, prefix="", **changes):
        body = folder/(prefix+"build.json")
        body.write_bytes(u.encode({**json.loads(body.read_bytes()), **changes}))
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.key, "-out", folder/(prefix+"build.sig"), body], check=True)

    def test_the_build_before_had_another_kernel(self):
        self.sign_again(self.data/"Bird/runtime", "v1.", contract={**u.build_contract(), "kernel": "6.18.2", "state": 0})
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        self.assertEqual((self.run_tool("offered"), self.said), (0, "v1"))
        self.assertEqual(self.run_tool("revert"), DONE, self.log)
        self.assertEqual(self.active(), "v1")
        # Never a build for another handheld or another kind of card.
        for other in (dict(model="anbernic,rg35xx-sp"), dict(layout="bird-layout-v1-B")):
            u.install_build(self.flash, self.data, self.root/"bundle-v2", self.pub)
            self.sign_again(self.data/"Bird/runtime", "v1.", contract={**u.build_contract(), **other})
            self.assertEqual(self.run_tool("offered"), 1)
            self.assertRaisesRegex(ValueError, "incompatible build description", u.revert_build, self.flash, self.data, self.pub)
            self.sign_again(self.data/"Bird/runtime", "v1.", contract=u.build_contract())
            u.revert_build(self.flash, self.data, self.pub)

    def active_after_cut(self):
        return u.selected(self.flash/u.SELECTOR)

    def packed_card(self, extras=()):
        """An accepted build whose card left some optional parts out."""
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\n-compat32\ngone-since\n-ports\n")
        v2 = fixtures.Packs.packed(self, "v2", 2, 1, extras)
        u.install_build(self.flash, self.data, v2, self.pub)
        u.accept_build(self.flash, self.data, self.pub)
        self.incoming = self.data/"Bird/incoming/v2"
        return v2, u.paths(self.flash, self.data, "v2")[1]/"packs"

    def test_repairs_the_parts_the_updater_would(self):
        v2, packs = self.packed_card()
        intact = self.card()
        self.offer_bundle(v2)
        self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
        self.assertIn("nothing was damaged", self.log)
        self.assertEqual(self.card(), intact)
        # A held part is repaired even when no longer chosen. A chosen one that
        # is missing comes with what it needs. An unreadable choice brings nothing
        # back that may have been deleted.
        every = ["books", "compat32", "ports"]
        head = b"bird-choices 1\n"
        for choice, held in ((head+b"-books\ncompat32\n-ports\n", every),
                             (head+b"-compat32\nports\n", ["books", "ports"]),
                             (head+b"-compat32\n-ports\n", ["books"]), (head, every),
                             (head+b"-compat32\n-ports", ["books"]), (b"other\n-ports\n", ["books"]),
                             (head+b"-compat32\n-../x\n", ["books"]), (None, ["books"])):
            for extra in packs.iterdir():
                if extra.name != "books.birdpack":
                    extra.unlink()
            (packs/"books.birdpack").write_bytes(b"rot")
            if choice is None:
                (self.data/u.CHOICES).unlink()
            else:
                put(self.data, u.CHOICES, choice)
            with self.subTest(choice=choice):
                self.offer_bundle(v2)
                self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
                self.assertEqual(sorted(p.stem for p in packs.iterdir()), held)
                ours = self.card()
                for extra in packs.iterdir():
                    if extra.name != "books.birdpack":
                        extra.unlink()
                (packs/"books.birdpack").write_bytes(b"rot")
                u.repair_build(self.flash, self.data, v2, self.pub)
                self.assertEqual(self.card(), ours)
        # With the list a part is lost too: the log names it, and the next update asks.
        put(self.data, u.CHOICES, b"\0"*40)
        (packs/"books.birdpack").unlink()
        self.offer_bundle(v2)
        self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
        self.assertEqual(list(packs.iterdir()), [])
        self.assertIn("".join(f"unreadable choices, left out: {n}\n" for n in ("books", "compat32", "ports")), self.log)
        desc = json.loads(u.described(self.data, "v2")[0].read_bytes())
        self.assertEqual(u.new_packs(self.data, desc, desc), ["books", "compat32", "ports"])
        put(packs, "books.birdpack", b"rot")
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\n")
        (packs/"books.birdpack").unlink()
        self.offer_bundle(v2)
        (self.incoming/"runtime"/u.pack_file("books")).unlink()
        self.refused("missing or damaged in the bundle", "repair", "v2")

    def test_a_brand_new_part_is_repaired_only_when_chosen_or_held(self):
        v2, packs = self.packed_card(["ports"])
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\n")
        (packs/"books.birdpack").write_bytes(b"rot")
        self.offer_bundle(v2)
        self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
        self.assertEqual(sorted(p.stem for p in packs.iterdir()), ["books", "compat32", "ports"])
        for name in ("compat32", "ports"):
            (packs/f"{name}.birdpack").unlink()
        put(self.data, u.CHOICES, b"bird-choices 1\n-compat32\n")
        (packs/"books.birdpack").write_bytes(b"rot")
        self.offer_bundle(v2)
        self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
        self.assertEqual(sorted(p.stem for p in packs.iterdir()), ["books"])

    def test_more_parts_than_a_word_has_bits(self):
        """Every emulator is a part, and RetroArch comes only with one that needs it."""
        needs = {f"core-{n:03}": ["retroarch"] for n in range(100)} | {"retroarch": [], "zz": []}
        put(self.data, u.CHOICES, "".join(["bird-choices 1\n", *(f"-core-{n:03}\n" for n in range(100))]).encode())
        with patch.object(fixtures, "NEEDS", needs):
            v2 = fixtures.Packs.packed(self, "v2", 2, 1)
        u.install_build(self.flash, self.data, v2, self.pub)
        u.accept_build(self.flash, self.data, self.pub)
        self.incoming = self.data/"Bird/incoming/v2"
        packs = u.paths(self.flash, self.data, "v2")[1]/"packs"
        self.assertEqual([p.stem for p in packs.iterdir()], ["zz"])
        for choice, held in ((b"retroarch\n", ["zz"]), (b"core-099\n", ["core-099", "retroarch", "zz"])):
            put(self.data, u.CHOICES, (self.data/u.CHOICES).read_bytes().replace(b"-"+choice, choice))
            (packs/"zz.birdpack").write_bytes(b"rot")
            self.offer_bundle(v2)
            self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
            self.assertEqual(sorted(p.stem for p in packs.iterdir()), held)
            u.repair_build(self.flash, self.data, v2, self.pub)
            self.assertEqual(sorted(p.stem for p in packs.iterdir()), held)

    def test_repairs_every_layout_of_the_emulators(self):
        """The list names emulators that this build has in SYSTEM: they are no parts of it."""
        for layout, needs in fixtures.LAYOUTS.items():
            for choice in ("-core-gb\n-psp\n-retroarch\n", "-arcade\n-core-gb\n-core-snes\n", None):
                with self.subTest(layout=layout, choice=choice):
                    self.setUp()
                    with patch.dict(fixtures.NEEDS, needs, clear=True):
                        v2 = fixtures.Packs.packed(self, "v2", 2, 1)
                    put(self.data, u.CHOICES, b"bird-choices 1\n-psp\n")
                    u.install_build(self.flash, self.data, v2, self.pub)
                    u.accept_build(self.flash, self.data, self.pub)
                    self.incoming = self.data/"Bird/incoming/v2"
                    packs = u.paths(self.flash, self.data, "v2")[1]/"packs"
                    put(self.data, u.CHOICES, f"bird-choices 1\n{choice}".encode() if choice else b"junk")

                    def damage():
                        shutil.rmtree(packs)
                        put(packs, "arcade.birdpack", b"rot")
                    damage()
                    self.offer_bundle(v2)
                    self.assertEqual(self.run_tool("repair", "v2"), DONE, self.log)
                    ours = self.card()
                    damage()
                    u.repair_build(self.flash, self.data, v2, self.pub)
                    self.assertEqual(self.card(), ours)
                    held = sorted(p.stem for p in packs.iterdir())
                    self.assertEqual("retroarch" in held, layout == "parts" and "-arcade" not in (choice or ""))
                    self.assertEqual("core-snes" in held, choice == "-core-gb\n-psp\n-retroarch\n" and "core-snes" in needs)
                    self.assertNotIn("core-gb", held)

    def test_goes_back_from_a_build_with_parts(self):
        v2, _ = self.packed_card()
        v3 = fixtures.Packs.packed(self, "v3", 3, 2)
        u.install_build(self.flash, self.data, v3, self.pub)
        self.assertEqual((self.run_tool("offered"), self.said), (0, "v2"))
        self.assertEqual(self.run_tool("revert"), DONE, self.log)
        self.assertEqual(self.active(), "v2")

    def test_a_build_with_files_nobody_knows_yet(self):
        """What lies beside the kernel is the signed list's to say: the loader's START, or anything later."""
        def with_more(bundle):
            desc = json.loads((bundle/"build.json").read_bytes())
            for name, body in (("START", b"BIRDSTRT"*600), ("START2.BIN", b"y"), ("later/x", b"x")):
                fixtures.put(bundle/"boot", name, body)
                desc["boot"][name] = list(u.record(bundle/"boot"/name))
            (bundle/"build.json").write_bytes(u.encode(desc))
            (bundle/"build.sig").write_bytes(subprocess.check_output(
                ["openssl", "dgst", "-sha256", "-sign", self.key], input=u.encode(desc)))
            return desc
        def on_card(bundle, name, desc):
            """As its own updater leaves it: another list of names than ours."""
            for tree, there in zip(("boot", "runtime"), u.paths(self.flash, self.data, name)):
                shutil.copytree(bundle/tree, there, dirs_exist_ok=True)
            for member in u.BUILD_MEMBERS:
                shutil.copyfile(bundle/member, self.data/"Bird/runtime"/f"{name}.{member}")
            put_back = (bundle/"boot"/u.SELECTOR).read_bytes()
            (self.flash/u.SELECTOR).write_bytes(put_back)
            self.assertEqual(self.active(), name)
        on_card(self.v1, "v1", with_more(self.v1))
        whole = self.card()
        self.damage()
        (self.boot/"START").write_bytes(b"torn")
        (self.boot/"START2.BIN").unlink()
        shutil.rmtree(self.boot/"later")
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assert_repaired()
        self.assertEqual(self.card(), whole)
        # Going back from such a build, and to one: the tool, and the updater of today.
        v2 = self.bundle("v2", 2, 1)
        on_card(v2, "v2", with_more(v2))
        self.assertEqual((self.run_tool("offered"), self.said), (0, "v1"))
        self.assertEqual(self.run_tool("revert"), DONE, self.log)
        self.assertEqual(self.active(), "v1")
        # Today's updater deletes the newer one, files and all.
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual(u.stored_builds(self.data), ["v1"])
        self.assertFalse((self.flash/"bird-releases/v2").exists())
        self.assertEqual(self.card(), whole)

    def test_the_screen_picks_the_start_file(self):
        """Both ways, at every cut, and never without a clear answer."""
        self.picks_the_start_file(True, b"/update/panel2.img")

    def test_an_rg_sp_gets_its_own_start_file(self):
        self.picks_the_start_file(u.RG_SP, b"/update/rgsp.img")

    def picks_the_start_file(self, kind, tree):
        self.with_panel2(kind)
        plain = (self.flash/u.SELECTOR).read_bytes()
        other = plain.replace(b"/dtb.img", tree)
        before = self.card()
        original, revised = {"BIRD_RESCUE_SCREEN": "0"}, {"BIRD_RESCUE_SCREEN": "1"}
        for env in ({}, original):
            self.assertEqual(self.run_tool("screen", **env), BROKEN if not env else REFUSED, self.log)
            self.assertEqual(self.card(), before)
        for want, env in ((other, revised), (plain, original)):
            old = (self.flash/u.SELECTOR).read_bytes()
            for cut in range(1, 40):
                (self.flash/u.SELECTOR).write_bytes(old)
                status = self.run_tool("screen", BIRD_RESCUE_CUT=str(cut), **env)
                self.assertIn((self.flash/u.SELECTOR).read_bytes(), (plain, other))
                self.assertEqual(self.active(), "v1")
                if status == DONE:
                    break
                self.assertEqual(status, CUT, self.log)
            self.assertGreater(cut, 3)
            self.assertEqual((self.flash/u.SELECTOR).read_bytes(), want)
            self.assertEqual(self.run_tool("screen", **env), REFUSED, self.log)
        # A tree that would not start is never chosen.
        (self.boot/tree[1:].decode()).write_bytes(b"rot")
        self.assertEqual(self.run_tool("screen", **revised), BROKEN)
        self.assertIn("damaged: "+tree[1:].decode(), self.log)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), plain)

    def test_a_build_with_one_tree_has_nothing_to_choose(self):
        self.refused("", "screen", BIRD_RESCUE_SCREEN="1")

    def test_dropping_a_theme_checks_the_tree_with_its_start_file(self):
        selector = self.flash/u.SELECTOR
        plain = selector.read_bytes()
        themed = plain.replace(b"/bird-releases/v1/bird-initramfs.cpio.gz", b"/bird-menu/v1/blue-1.cpio.gz")
        selector.write_bytes(themed)
        board = self.boot/"dtb.img"
        good = board.read_bytes()
        board.write_bytes(bytes(len(good)))
        self.assertEqual(self.run_tool("plain"), BROKEN, self.log)
        self.assertEqual(selector.read_bytes(), themed)
        board.write_bytes(good)
        self.assertEqual(self.run_tool("plain"), DONE, self.log)
        self.assertEqual(selector.read_bytes(), plain)

    def test_repair_and_going_back_keep_the_screen(self):
        self.keeps_the_screen(True, u.PANEL2)

    def test_repair_and_going_back_keep_an_rg_sp(self):
        self.keeps_the_screen(u.RG_SP, u.RG_SP)

    def keeps_the_screen(self, kind, start):
        self.with_panel2(kind)
        self.assertEqual(self.run_tool("screen", BIRD_RESCUE_SCREEN="1"), DONE, self.log)
        chosen = (self.flash/u.SELECTOR).read_bytes()
        (self.boot/"KERNEL").write_bytes(b"rot")
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
        # A torn start file says nothing, so the repair asks the screen.
        for answer, want in (("1", chosen), ("0", (self.boot/u.SELECTOR).read_bytes()),
                             ("-1", (self.boot/u.SELECTOR).read_bytes()), ("1", chosen)):
            (self.flash/u.SELECTOR).write_bytes(b"torn")
            self.offer_bundle()
            self.assertEqual(self.run_tool("repair", "v1", BIRD_RESCUE_SCREEN=answer), DONE, self.log)
            self.assertEqual((self.flash/u.SELECTOR).read_bytes(), want)
        # One damaged further down still names a tree. The screen's answer counts more, and
        # without an answer the tree it names is the best guess there is.
        plain = (self.boot/u.SELECTOR).read_bytes()
        for whole in (plain, chosen):
            for answer, want in (("0", plain), ("1", chosen), ("-1", whole)):
                (self.flash/u.SELECTOR).write_bytes(whole.replace(b"INITRD /", b"INITRD x"))
                self.offer_bundle()
                self.assertEqual(self.run_tool("repair", "v1", BIRD_RESCUE_SCREEN=answer), DONE, self.log)
                self.assertEqual((self.flash/u.SELECTOR).read_bytes(), want, answer)
        # The update keeps it, and so does going back.
        v2 = self.bundle("v2", 2, 1, panel2=kind)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(u.start_file(self.flash), start)
        self.assertEqual(self.run_tool("revert"), DONE, self.log)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)

    def test_repair_and_going_back_keep_the_card_speed(self):
        self.with_panel2(speeds=True)
        for screen, start in (("1", u.PANEL2), ("0", u.SELECTOR)):
            for fast in (True, False):
                u.card_speed(self.flash, self.data, self.pub, fast)
                want = u.FASTER[start] if fast else start
                self.assertIn(self.run_tool("screen", BIRD_RESCUE_SCREEN=screen), (DONE, REFUSED), self.log)
                chosen = (self.boot/want).read_bytes()
                self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
                (self.boot/"KERNEL").write_bytes(b"rot")
                self.offer_bundle()
                self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
                self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
                # Its theme goes, its speed stays.
                (self.flash/u.SELECTOR).write_bytes(chosen.replace(b"/bird-releases/v1/bird-initramfs.cpio.gz", b"/bird-menu/v1/blue-1.cpio.gz"))
                self.assertEqual(self.run_tool("plain"), DONE, self.log)
                self.assertEqual((self.flash/u.SELECTOR).read_bytes(), chosen)
        # Torn, it says nothing: the usual speed.
        u.card_speed(self.flash, self.data, self.pub, True)
        (self.flash/u.SELECTOR).write_bytes(b"torn")
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1", BIRD_RESCUE_SCREEN="0"), DONE, self.log)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), (self.boot/u.SELECTOR).read_bytes())
        u.card_speed(self.flash, self.data, self.pub, True)
        v2 = self.bundle("v2", 2, 1, panel2=True, speeds=True)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(u.start_file(self.flash), u.FASTER[u.SELECTOR])
        self.assertEqual(self.run_tool("revert"), DONE, self.log)
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), (self.boot/u.FASTER[u.SELECTOR]).read_bytes())

    def test_never_back_to_a_build_that_stays_dark(self):
        v2 = self.bundle("v2", 2, 1, panel2=True)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.run_tool("screen", BIRD_RESCUE_SCREEN="1"), DONE, self.log)
        self.refused("does not support this screen", "revert")

    def test_an_rg_sp_never_goes_back_to_a_build_with_sticks(self):
        self.with_panel2()
        v2 = self.bundle("v2", 2, 1, panel2=u.RG_SP)
        u.install_build(self.flash, self.data, v2, self.pub)
        self.assertEqual(self.run_tool("screen", BIRD_RESCUE_SCREEN="1"), DONE, self.log)
        self.assertEqual(u.start_file(self.flash), u.RG_SP)
        self.refused("does not support this screen", "revert")

    def update_file(self, bundle=None, name="birdOS-v1-build1.birdupdate", folder="."):
        """What handheld.pack writes, minus its check for the updater's own files."""
        path = self.data/folder/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        bundle = bundle or self.v1
        with zipfile.ZipFile(path, "x", zipfile.ZIP_STORED) as archive:
            for file in sorted(p for p in bundle.rglob("*") if p.is_file()):
                with archive.open(zipfile.ZipInfo(file.relative_to(bundle).as_posix()), "w", force_zip64=True) as out:
                    out.write(file.read_bytes())
        return path

    def from_file(self, **env):
        return self.run_tool("file", "v1", **env)

    def test_repairs_from_the_update_file(self):
        """The same card as from a bundle, wherever the file lies, and the file stays."""
        self.damage()
        self.offer_bundle()
        self.assertEqual(self.run_tool("repair", "v1"), DONE, self.log)
        want = self.card()
        for name, folder in (("birdOS-v1-build1.birdupdate", "."), ("X.BIRDUPDATE", "."), ("1.birdupdate", "Bird/update")):
            path = self.update_file(name=name, folder=folder)
            packed = path.read_bytes()
            self.damage()
            self.assertEqual((self.from_file(), self.said == "0"), (DONE, False), self.log)
            self.assertEqual(path.read_bytes(), packed)
            self.assertEqual((self.from_file(), self.said), (DONE, "0"), self.log)
            self.assertIn("nothing was damaged", self.log)
            path.unlink()
            self.assertEqual({k: v for k, v in self.card().items() if k != "data/Bird/update"}, want)

    def test_a_repair_from_the_file_interrupted_at_every_change(self):
        self.update_file()
        cuts = 0
        for cut in range(1, 400):
            self.damage()
            status = self.from_file(BIRD_RESCUE_CUT=str(cut))
            if status == DONE:
                break
            self.assertEqual(status, CUT, self.log)
            cuts += 1
            self.assertEqual(self.from_file(), DONE, f"cut {cut}: {self.log}")
            self.assert_repaired()
        self.assertEqual(status, DONE)
        self.assertGreater(cuts, 20)

    def test_an_update_file_that_can_not_repair(self):
        frame = self.root/"frame"
        def no(status, reason):
            before = self.card()
            frame.unlink(missing_ok=True)
            self.assertEqual(self.from_file(BIRD_RESCUE_FRAME=str(frame)), status, self.log)
            self.assertIn(reason, self.log)
            self.assertEqual(self.card(), before)
            self.assertEqual(frame.stat().st_size, 720*480*4)  # It says what to do.
        self.damage()
        no(NO_FILE, "")
        self.update_file(name="._v1.birdupdate")  # macOS's companion
        self.update_file(name="v1.zip")
        no(NO_FILE, "")
        other = self.update_file(self.bundle("v2", 2, 1), "v2.birdupdate")
        no(REFUSED, "another version")
        # Also one of a form that this tool can't read. Copying it again would not help.
        later = shutil.copytree(self.root/"bundle-v2", self.root/"later")
        self.sign_again(later, start=dict(needs=2))
        self.update_file(later, "v2.birdupdate")
        no(REFUSED, "another version")
        # A copy that stopped, or rotted anywhere: never half a repair.
        good = self.update_file()
        body = good.read_bytes()
        other.unlink()
        for part in (body[:0], body[:21], body[:len(body)//2], body[:-1], body+b"x"):
            good.write_bytes(part)
            no(REFUSED, "the update file is damaged")
        directory = struct.unpack("<I", body[-6:-2])[0]
        places = [m.start()+at for m in re.finditer(b"PK\1\2", body[directory:]) for at in (0, 8, 10, 20, 24, 28, 30, 42, 46)]
        for at in [directory+p for p in places] + [len(body)-22, len(body)-10, len(body)-6]:
            rot = bytearray(body)
            rot[at] ^= 0x41
            good.write_bytes(rot)
            self.damage()
            status = self.from_file()
            self.assertIn(status, (DONE, REFUSED), f"byte {at}: {self.log}")
            if status == DONE:
                self.assert_repaired()
        kernel = (self.v1/"boot/KERNEL").read_bytes()
        rot = bytearray(body)
        rot[body.index(kernel)] ^= 1
        good.write_bytes(rot)
        self.damage()
        no(REFUSED, "the update file is damaged")
        # Another build under the same name is not a repair of this one.
        good.write_bytes(body)
        self.assertEqual(self.from_file(), DONE, self.log)

    def test_repairs_from_the_file_after_a_real_pack(self):
        """handheld.pack itself, and a file with more members than the build."""
        import handheld
        with patch.object(handheld, "parts", lambda: ()), patch.object(handheld, "ALONG_LIST", "none"):
            put(self.v1, "boot/update/trust.pubs", b"x")
            try:
                handheld.pack(self.v1, self.data/"real.birdupdate")
            finally:
                (self.v1/"boot/update/trust.pubs").unlink()
                (self.v1/"boot/update").rmdir()
        self.damage()
        self.assertEqual(self.from_file(), DONE, self.log)
        self.assert_repaired()

    def test_buttons(self):
        event = lambda kind, code, value: struct.pack("<qqHHi", 0, 0, kind, code, value)
        for events, answer in ((event(1, 305, 1), "A"), (event(1, 304, 1), "B"),
                               (event(1, 305, 0)+event(3, 305, 1)+event(1, 312, 1), "-"),
                               (event(1, 305, 2)+event(1, 304, 1), "B")):
            self.assertEqual(subprocess.check_output([self.tool, "choice"], input=events).decode().strip(), answer)

    def test_screen_is_exactly_one_frame(self):
        frame = self.root/"frame"
        u.install_build(self.flash, self.data, self.bundle("v2", 2, 1), self.pub)
        # Keep the test card and its trust fixture unchanged, varying only the display.
        for device, w, h in ((None, 720, 480), ("rg35xxsp", 640, 480), ("rgcubexx", 720, 720)):
            tool = build_host(self.trusted, self.root/device, device) if device else self.tool
            with self.subTest(device=device), patch.object(self, "tool", tool):
                self.assertEqual(self.run_tool("offered", BIRD_RESCUE_FRAME=str(frame)), 0, self.log)
                self.assertEqual(frame.stat().st_size, w*h*4)
                pixels = memoryview(frame.read_bytes()).cast("I")
                self.assertEqual(set(pixels), {0x102040, 0xffffff})
                # The last R in COMPUTER is the 37th character of the third line.
                step = w//40
                left = (w-37*step)//2 + 36*step
                start = (110+(h-480)//2+140)*w + left
                self.assertEqual(pixels[start], 0xffffff)

    def test_every_reason_fits_the_screen(self):
        """A longer one loses its end, and a sign the font lacks is a gap."""
        source = (rescue.ROOT/"launcher/bird-rescue.c").read_text()
        calls = re.findall(r"\b(?:refuse|broken)\((?!const)(.*?)\);", source, re.S)
        # The ones that hand on what a function answered.
        calls += re.findall(r"^static const char \*(?:load|other_variant)\(.*?^}", source, re.S | re.M)
        self.assertEqual({re.match(r"\w+|", c)[0] for c in calls}, {"", "why", "update", "static"})
        reasons = {text for call in calls for text in re.findall(r'"([^"]*)"', call) if " " in text}
        self.assertGreater(len(reasons), 30)
        lines = {text for call in re.findall(r"\b(?:screen|ask|switch_to_target|draw)\((.*?)\);", source, re.S)
                 for text in re.findall(r'"([^"]*)"', call)}
        self.assertIn("TO REPAIR THE SYSTEM", lines)
        for text in lines | {r.rstrip(": ") for r in reasons}:
            self.assertLessEqual(len(text), 40, text)
            self.assertRegex(text.upper(), r"^[A-Z0-9 ./?_-]+$")


TOOLS = {name: path for name, tool in (("CLANG", "clang"), ("LLD", "ld.lld"), ("READELF", "llvm-readelf"))
         if (path := shutil.which(tool))}


@unittest.skipIf(sys.platform != "darwin" and len(TOOLS) < 3, "needs clang, lld and llvm-readelf")
@patch.dict(os.environ, {} if sys.platform == "darwin" else TOOLS)
class Package(unittest.TestCase):
    def test_trust_header_and_pinned_install(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, args in (("ok", ["genrsa", "2048"]), ("small", ["genrsa", "1024"]),
                               ("three", ["genrsa", "-3", "2048"]), ("ec", ["genpkey", "-algorithm", "ed25519"])):
                (root/name).write_bytes(subprocess.run(["openssl", *args], check=True, capture_output=True).stdout)
                subprocess.run(["openssl", "pkey", "-in", root/name, "-pubout", "-out", root/(name+".pub")], check=True)
                if name != "ok":
                    self.assertRaises(ValueError, rescue.header, root/(name+".pub"))
            for name in ("spare", "retiring"):  # Three, as the first build with new keys has.
                subprocess.run(["openssl", "genrsa", "-out", root/name, "3072"], check=True, capture_output=True)
                subprocess.run(["openssl", "pkey", "-in", root/name, "-pubout", "-out", root/(name+".pub")], check=True)
                (root/"ok.pub").write_bytes((root/"ok.pub").read_bytes() + (root/(name+".pub")).read_bytes())
            card, overlay, rows = root/"card", root/"overlay", []
            card.mkdir()
            overlay.mkdir()
            shutil.copy(rescue.ROOT/"kernel/rocknix/stock-root/bird-card-mode.sh", overlay)
            rescue.install(root/"ok.pub", root/"work", card, overlay, rows)
            size, sha = u.record(card/"bird-rescue")
            self.assertEqual(rows, [["file", "bird-rescue", "755", str(size), sha]])
            # Only here is a limit, against growing unseen. No ordinary start reads the tool: card
            # mode copies it from BIRD into RAM after L2+R2, and BIRD has megabytes to spare.
            self.assertLessEqual(size, 45056)
            script = (overlay/"bird-card-mode.sh").read_text()
            self.assertIn(f"\nRESCUE_SHA={sha}\n", script)
            subprocess.run(["sh", "-n", overlay/"bird-card-mode.sh"], check=True)
            self.assertRaises(ValueError, rescue.install, root/"ok.pub", root/"work", card, overlay, rows)


if __name__ == "__main__":
    unittest.main()
