#!/usr/bin/env python3
"""The on-console updater (provision/handheld.py) on disposable directories."""
import tempfile
import contextlib
import errno
import importlib
import hashlib
import host_files
import io
import multiprocessing
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import handheld as h
import offline as u

built = importlib.import_module("test-offline-build")
put = built.put
PROVISION = Path(h.__file__).parent


class Answers:
    def __init__(self, *answers):
        self.answers, self.shown = list(answers), []

    def show(self, *lines):
        self.shown.append(" / ".join(x for x in lines if x))

    def ask(self, *lines, seconds=120):
        self.show(*lines)
        return self.answers.pop(0)

    def choose(self, *lines, seconds=120, buttons=()):
        """True is A, False is X (without), None is B or no answer."""
        self.show(*lines)
        return {True: h.BTN_A, False: h.BTN_X, None: None}[self.answers.pop(0)]

    def tell(self, *lines):
        self.show(*lines)

    def working(self, count):
        self.counted = getattr(self, "counted", 0) + count


def add_update(boot, trust, along=None):
    """What card.py and finalize_layout put in a release."""
    rows = (boot/"deploy-manifest.tsv").read_text()
    files = {name: source.read_bytes() for name, source in h.parts().items()}
    if along:
        files["along.tsv"] = h.list_along(along)
    for name, body in {**files, "trust.pubs": trust.read_bytes()}.items():
        put(boot, "update/"+name, body)
        size, sha = u.record(boot/"update"/name)
        rows += f"file\tupdate/{name}\t644\t{size}\t{sha}\n"
    (boot/"deploy-manifest.tsv").write_text(rows)
    (boot/".complete").write_text(u.record(boot/"deploy-manifest.tsv")[1]+"\n")


REAL_WORD = u.Word  # The tests put the next one in its place.


class Word:
    """The RTC word and the watchdog. The loader's steps are bird-boot's trial_step()."""
    def __init__(self):
        self.value, self.stopped, self.form = 0, 0, 0

    def try_whole(self, release):
        """The updater's own code on a word of this test."""
        real = REAL_WORD("/nowhere")

        def access(value=None, offset=real.OFFSET):
            assert offset == real.FORM and self.value != u.TRIAL_ARMED, "after the trial's word"
            self.form = self.form if value is None else value
            return self.form
        real.access = access
        real.try_whole(release)

    def get(self):
        return self.value

    def set(self, value):
        self.value = value

    def stop_watchdog(self):
        self.stopped += 1


class Handheld(built.BuildFixture):
    def bundle(self, release, number, follows, *, key=None, options=("music",), trust=None, needs=None,
               extras=(), panel2=False, along=None, sizes={}, speeds=False):
        path = self.root/f"bundle-{release}"
        built.fixture(path/"boot", path/"runtime", release, list(options), panel2=panel2, speeds=speeds)
        add_update(path/"boot", trust or (self.keys("foreign", key) if key == self.other else self.trusted), along)
        if needs is not None:
            shutil.rmtree(path/"runtime/packs")
            (path/"runtime/components.json").unlink()
            for name in needs:
                put(path/"runtime", u.pack_file(name), (name+release).encode().ljust(sizes.get(name, 0)))
        u.sign_build(path, key or self.key, number, follows, needs, extras)
        return path

    def setUp(self):
        super().setUp()
        put(self.root, "power/capacity", b"80\n")
        put(self.root, "power/status", b"Discharging\n")
        self.faults = []
        # Random bytes stand in for the supported loaders. v1 above was signed
        # for others, as build 15 was when A's card got Loader 1. The card is
        # zero behind them, so one that ends in zero can't be seen cut short.
        self.loaders = [os.urandom(n-1) + b"\1" for n in (4000, 5000)]
        self.put_loader(self.loaders[1])
        digests = {hashlib.sha256(x).hexdigest(): len(x) for x in self.loaders}
        for owner, name, stand_in in ((u, "LOADERS", digests),
                                      (h.card_map, "look", lambda device: self.faults)):
            patcher = patch.object(owner, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)

    def put_loader(self, loader):
        put(self.root, "disk", bytes(8192) + loader + bytes(8192))

    def card(self, *answers, running=None, spared=False):
        """The console as it would start now: it runs what the selector names."""
        put(self.root, "cmdline", (f"quiet bird_release={running or u.selected(self.flash/u.SELECTOR)}"
                                   + " bird.spare=1" * spared + "\n").encode())
        return h.Card(flash=self.flash, data=self.data, work=self.root/"run", disk=self.root/"disk", cmdline=self.root/"cmdline",
                      power=self.root/"power", writable=lambda flash, at: contextlib.nullcontext(flash),
                      console=Answers(*answers))

    def copy(self, release, number, follows, **kwargs):
        out = self.data/f"birdos-{release}{h.SUFFIX}"
        h.pack(self.bundle(release, number, follows, **kwargs), out, kwargs.get("along"))
        return out

    def press(self, *answers):
        """Tools > Update. The installer it hands over to runs in this process."""
        card = self.card(*answers)
        handed = []

        def execv(python, argv):
            handed.append(argv)
            raise SystemExit
        with patch.object(os, "execv", execv), contextlib.redirect_stdout(io.StringIO()):
            try:
                status = h.run(card, [])
            except SystemExit:
                argv = handed[0]
                self.assertEqual(Path(argv[2]).read_bytes(), (PROVISION/"handheld.py").read_bytes())
                status = h.run(card, argv[3:])
        self.assertEqual(card.console.answers, [], card.console.shown)
        return status, card.console.shown

    def test_install_then_keep(self):
        update = self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(self.active(), "v2")
        self.assertFalse(update.exists())
        self.assertFalse((self.data/"Bird/incoming/update").exists())
        self.assertEqual(u.stored_builds(self.data), ["v1", "v2"])
        status, shown = self.press(True)
        self.assertEqual(status, 0)
        self.assertIn("THE NEW VERSION IS KEPT", shown[-1])  # not "no update file found"
        self.assertEqual(u.stored_builds(self.data), ["v2"])
        self.assertFalse((self.flash/"bird-releases/v1").exists())

    # ---- a loader that gives a new build one try (docs/LOADER_SAFETY.md) ----
    def fallback(self):
        self.word = Word()
        board = self.root/"compatible"
        board.write_bytes(b"anbernic,rg34xx-sp\0allwinner,sun50i-h700\0")
        named = patch.object(u, "BOARD", board)
        named.start()
        self.addCleanup(named.stop)
        for owner, name, stand_in in ((u, "FALLBACK_LOADERS", {hashlib.sha256(self.loaders[1]).hexdigest()}),
                                      (u, "Word", lambda: self.word)):
            patcher = patch.object(owner, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)

    def selects(self):
        return tuple(u.selected(self.flash/name) for name in (u.SELECTOR, u.SECOND))

    def settle(self, running):
        with contextlib.redirect_stdout(io.StringIO()):
            h.settle_trial(self.card(running=running))

    def tried(self):
        """Install v2 and restart: the loader marks the word tried."""
        self.fallback()
        self.copy("v2", 2, 1)
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.selects(), self.word.value), (("v1", "v2"), u.TRIAL_ARMED))
        self.settle("v1")  # The restart has not happened yet: nothing is taken back.
        self.assertEqual((self.selects(), self.word.value), (("v1", "v2"), u.TRIAL_ARMED))
        self.word.value = u.TRIAL_TRIED

    def test_a_try_that_starts_is_promoted(self):
        self.tried()
        self.settle("v2")
        self.assertEqual((self.selects(), self.word.value, self.word.stopped), (("v2", "v2"), 0, 1))
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), (self.flash/u.SECOND).read_bytes())
        put(self.flash, u.SPARE_SELECTOR, b"a later updater's")
        status, shown = self.press(True)  # Keep.
        self.assertEqual(status, 0, shown)
        self.assertEqual(u.stored_builds(self.data), ["v2"])
        self.assertEqual(self.selects(), ("v2", "v2"))
        self.assertFalse((self.flash/u.SPARE_SELECTOR).exists())

    def test_the_menu_promotes_before_it_keeps(self):
        self.tried()  # The start's own step did not run: Tools > Update does it first.
        card = self.card(True, running="v2")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.run(card, []), 0, card.console.shown)
        self.assertEqual((u.stored_builds(self.data), self.selects()), (["v2"], ("v2", "v2")))

    def test_a_try_that_fails_or_is_lost(self):
        for word in (u.TRIAL_FAILED, u.TRIAL_TRIED, 0):  # Switched off, or the clock lost power.
            with self.subTest(word=word):
                if not hasattr(self, "word"):
                    self.tried()
                else:
                    shutil.rmtree(self.root/"bundle-v2")
                    self.copy("v2", 2, 1)
                    self.assertEqual(self.press(True)[0], h.RESTART)
                self.word.value = word
                stopped = self.word.stopped + (word == u.TRIAL_TRIED)
                self.settle("v1")
                self.assertEqual((self.selects(), self.word.value, self.word.stopped), (("v1", "v1"), 0, stopped))
                card = self.card(*[False] * bool(word), running="v1")  # Stay.
                with contextlib.redirect_stdout(io.StringIO()):
                    h.run(card, [])
                # With the word gone nothing says whether it was ever tried.
                self.assertEqual("THE OTHER VERSION DID NOT START" in card.console.shown[0], bool(word))
                self.assertFalse((self.data/h.NOT_STARTED).exists())

    def test_a_second_try_takes_the_whole_kernel_and_a_third_is_not_offered(self):
        self.tried()
        self.assertEqual(self.word.form, 0)  # The first try writes nothing.
        self.word.value = u.TRIAL_FAILED
        self.settle("v1")
        self.word.form = u.form_name("v1") | 0x31
        card = self.card(True, running="v1")  # Try it again.
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.said_note(card), h.RESTART, card.console.shown)
        self.assertEqual((self.word.value, self.word.form), (u.TRIAL_ARMED, u.form_name("v2") | 0x51))
        self.word.value = u.TRIAL_FAILED
        self.settle("v1")
        self.assertEqual(h.failed_tries(self.card(running="v1"), "v2"), 2)
        card = self.card(running="v1")  # Told, not asked.
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.said_note(card), 0)
        self.assertIn("THE OTHER VERSION DID NOT START", card.console.shown[0])
        self.assertEqual((self.selects(), self.word.value), (("v1", "v1"), 0))
        self.assertFalse((self.data/h.NOT_STARTED).exists())
        # The person installs the same one once more, and it starts: nothing is left of it.
        shutil.rmtree(self.root/"bundle-v2")
        self.copy("v2", 2, 1)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(self.word.form & 0xff, 0x51)
        self.word.value = u.TRIAL_TRIED
        self.settle("v2")
        self.assertFalse((self.data/h.FAILED_TRIES).exists())

    def test_the_word_for_a_second_try(self):
        self.assertEqual(u.form_name("v0.0.0-check") | 0x50, 0x13254a50)  # The example that START's side holds too.
        for state, wanted in {0: 0x50, 1: 0x50, 0x50: 0x50, 0x30: 0x51, 0x31: 0x51, 0x51: 0x51}.items():
            word = Word()
            word.form = u.form_name("v1") | state
            word.try_whole("v2")
            self.assertEqual(word.form, u.form_name("v2") | wanted)
        for state in set(range(256)) - {0, 1, 0x30, 0x31, 0x50, 0x51}:  # On the whole one already, or unknown.
            word = Word()
            word.form = kept = u.form_name("v1") | state
            word.try_whole("v2")
            self.assertEqual(word.form, kept)

    def test_a_try_that_ends_in_the_old_build_stops_the_watchdog(self):
        self.tried()  # U-Boot started the old build with the word still at tried.
        self.settle("v1")
        self.assertEqual((self.selects(), self.word.value, self.word.stopped), (("v1", "v1"), 0, 1))

    def test_a_promotion_that_fails_stops_the_watchdog(self):
        self.tried()
        with patch.object(u, "promote", side_effect=OSError(errno.EROFS, "read-only")):
            with self.assertRaises(OSError):
                self.settle("v2")
        self.assertEqual((self.selects(), self.word.stopped), (("v1", "v2"), 1))

    def test_a_full_card_promotes_without_a_spare(self):
        self.tried()
        publish = u.publish

        def full(source, target, *rest):
            if target.name == "spare.conf":
                raise OSError(errno.ENOSPC, "No space left on device")
            return publish(source, target, *rest)
        with patch.object(u, "publish", full):
            self.settle("v2")
        self.assertEqual((self.selects(), self.word.value), (("v2", "v2"), 0))

    def test_deleting_or_going_back_takes_the_try_back(self):
        for step in (u.accept_build, u.revert_build):
            with self.subTest(step=step.__name__):
                if not hasattr(self, "word"):
                    self.fallback()
                else:
                    shutil.rmtree(self.root/"bundle-v2")
                self.copy("v2", 2, 1)
                self.assertEqual(self.press(True)[0], h.RESTART)
                self.assertEqual(self.word.value, u.TRIAL_ARMED)
                step(self.flash, self.data, self.pub)
                self.assertEqual((self.selects(), self.word.value), (("v1", "v1"), 0))

    def test_a_second_selector_left_behind_changes_nothing(self):
        self.tried()
        self.settle("v2")
        second = (self.flash/u.SECOND).read_bytes()
        # An updater that knows no second selector goes back and writes only the first.
        first = (self.flash/"bird-releases/v1/extlinux/extlinux.conf").read_bytes()
        put(self.flash, u.SELECTOR, first)
        self.settle("v2")  # Not restarted yet: it is not undone.
        self.assertEqual((self.selects(), (self.flash/u.SECOND).read_bytes()), (("v1", "v2"), second))
        self.settle("v1")  # After the restart. v2 had run, so nothing is said.
        self.assertEqual(self.selects(), ("v1", "v1"))
        self.assertFalse((self.data/h.NOT_STARTED).exists())
        # The other way round: the second one is the older build.
        put(self.flash, u.SELECTOR, second)
        self.word.value = u.TRIAL_FAILED
        self.settle("v2")
        self.assertEqual(self.selects(), ("v2", "v2"))
        self.assertFalse((self.data/h.NOT_STARTED).exists())

    def test_going_back_after_a_try_names_the_old_build_twice(self):
        self.tried()
        self.settle("v2")
        status, shown = self.press(False, True)  # Not keep, go back.
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.selects(), self.word.value), (("v1", "v1"), 0))

    # ---- the loader's spare build ----
    def updated(self):
        """v2 has started and been promoted: the spare is v1."""
        def every(flash, running=None):  # The fixture's selectors lack the words a spare needs.
            if running in (None, u.selected(flash/u.SELECTOR)):
                return u.plain_selector(flash/u.SELECTOR)[0]
        patcher = patch.object(u, "spare_text", every)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tried()
        self.settle("v2")
        spare = (self.flash/u.SPARE_SELECTOR).read_bytes()
        self.assertIn(b"bird.spare=1", spare.split())
        self.assertEqual(spare.replace(b" bird.spare=1", b""),
                         (self.flash/"bird-releases/v1/extlinux/extlinux.conf").read_bytes())

    def spare_start(self, running, *answers):
        """A new start by the loader's spare, then supervisor.sh's two steps."""
        (self.root/"bird-spare-settled").unlink(missing_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            h.settle_trial(self.card(running=running, spared=True))
        card = self.card(*answers, running=running, spared=True)
        with contextlib.redirect_stdout(io.StringIO()):
            status = h.said_note(card)
        self.assertEqual(card.console.answers, [], card.console.shown)
        return status, card.console.shown

    def test_the_spare_is_stayed_with_and_said_once(self):
        self.updated()
        status, shown = self.spare_start("v1", False)  # Or no answer: the same.
        self.assertEqual(status, 0, shown)
        self.assertIn("THE OTHER VERSION DID NOT START", shown[0])
        self.assertEqual(self.selects(), ("v1", "v1"))
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(),
                         (self.flash/"bird-releases/v1/extlinux/extlinux.conf").read_bytes())
        self.assertFalse((self.flash/u.SPARE_SELECTOR).exists())
        self.assertFalse((self.data/h.NOT_STARTED).exists())
        self.assertEqual(u.stored_builds(self.data), ["v1", "v2"])  # Nothing deleted.
        card = self.card(running="v1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.said_note(card), 0)
        self.assertEqual(card.console.shown, [])

    def test_the_newer_version_is_tried_again_and_the_older_is_its_spare(self):
        self.updated()
        status, shown = self.spare_start("v1", True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.selects(), self.word.value), (("v1", "v2"), u.TRIAL_ARMED))
        self.settle("v1")  # Not restarted yet.
        self.assertEqual((self.selects(), self.word.value), (("v1", "v2"), u.TRIAL_ARMED))
        self.word.value = u.TRIAL_TRIED
        self.settle("v2")
        self.assertEqual(self.selects(), ("v2", "v2"))
        self.assertEqual(u.selected(self.flash/u.SPARE_SELECTOR), "v1")

    def test_a_newer_spare_is_stayed_with_too(self):
        self.updated()
        status, shown = self.press(False, True)  # Not keep, go back: the spare is v2.
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(u.selected(self.flash/u.SPARE_SELECTOR), "v2")
        status, shown = self.spare_start("v2", True)  # v1 didn't start three times; try it.
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual((self.selects(), u.selected(self.flash/u.SPARE_SELECTOR)), (("v1", "v1"), "v2"))
        # No restart yet, and Updates again: the person's choice is not undone.
        with contextlib.redirect_stdout(io.StringIO()):
            h.settle_trial(self.card(running="v2", spared=True))
        self.assertEqual(self.selects(), ("v1", "v1"))

    def test_a_cut_while_staying_is_finished_at_the_next_start(self):
        self.updated()
        with patch.object(u, "drop_spare", side_effect=OSError("cut")), self.assertRaises(OSError):
            self.settle_spare("v1")
        self.assertEqual(self.selects(), ("v1", "v1"))
        self.assertTrue((self.flash/u.SPARE_SELECTOR).exists())
        card = self.card(False, running="v1")  # A normal start: the note is on the card.
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.said_note(card), 0)
        self.assertFalse((self.flash/u.SPARE_SELECTOR).exists())
        self.assertFalse((self.data/h.NOT_STARTED).exists())

    def test_a_note_about_the_version_that_runs_is_dropped(self):
        self.updated()
        with patch.object(u, "switch", side_effect=OSError("cut")), self.assertRaises(OSError):
            self.settle_spare("v1")
        card = self.card(running="v2")  # The next start is the chosen one, and it starts.
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.said_note(card), 0)
        self.assertEqual((card.console.shown, self.selects()), ([], ("v2", "v2")))
        self.assertFalse((self.data/h.NOT_STARTED).exists())

    def full_data(self):
        """BIRD-DATA takes no note."""
        write = Path.write_text

        def full(path, *a, **k):
            if path.name == Path(h.NOT_STARTED).name:
                raise OSError(errno.ENOSPC, "No space left on device")
            return write(path, *a, **k)
        return patch.object(Path, "write_text", full)

    def test_a_full_card_stays_with_the_spare_all_the_same(self):
        self.updated()
        with self.full_data():
            self.settle_spare("v1")
        self.assertEqual(self.selects(), ("v1", "v1"))
        self.assertFalse((self.flash/u.SPARE_SELECTOR).exists())

    def test_a_full_card_takes_a_failed_try_back_all_the_same(self):
        self.tried()
        self.word.value = u.TRIAL_FAILED
        with self.full_data():
            self.settle("v1")
        self.assertEqual((self.selects(), self.word.value), (("v1", "v1"), 0))

    def test_a_low_battery_keeps_the_note_for_later(self):
        self.updated()
        put(self.root, "power/capacity", b"10\n")
        status, shown = self.spare_start("v1", True)
        self.assertEqual(status, 1, shown)
        self.assertIn("charge the battery first", shown[-1])
        self.assertTrue((self.data/h.NOT_STARTED).exists())
        put(self.root, "power/capacity", b"80\n")
        card = self.card(True, running="v1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(h.said_note(card), h.RESTART, card.console.shown)

    def settle_spare(self, running):
        with contextlib.redirect_stdout(io.StringIO()):
            h.settle_trial(self.card(running=running, spared=True))

    def test_keeping_never_leaves_a_second_selector_to_a_deleted_build(self):
        self.fallback()
        self.copy("v2", 2, 1)
        self.press(True)  # v2 waits for its try, and v1 still runs.
        u.accept_build(self.flash, self.data, self.pub)
        self.assertEqual((u.stored_builds(self.data), self.selects()), (["v1"], ("v1", "v1")))

    def test_another_loader_switches_as_before(self):
        self.fallback()
        self.put_loader(self.loaders[0])
        self.copy("v2", 2, 1)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertFalse((self.flash/u.SECOND).exists())
        self.assertEqual((self.active(), self.word.value), ("v2", 0))

    def along(self, files):
        folder = self.root/"along"
        shutil.rmtree(folder, ignore_errors=True)
        for name, body in files.items():
            put(folder, name, body)
        return folder

    def store(self, *refused, full=0):
        """A bird-store that lists the newest look of each name and deletes the
        others. Those refused it passes over and still says that all is well, unless
        the card is full: then the list counts them and it ends with 1."""
        path = self.root/"bird-store"
        path.write_text(f"""#!{sys.executable}
import os, re
os.chdir({str(self.data/"Bird/apps")!r})
found = sorted((m[1], int(m[2]), n) for n in os.listdir() if (m := re.fullmatch(r"(.+)-([0-9]+)[.]birdapp", n)))
open({str(self.root/"indexed")!r}, "w").write("".join(n+"\\n" for _, _, n in found))
newest = {{i: (k, n) for i, k, n in found if n not in {list(refused)!r}}}
rows = "".join(f"app\\t{{i}}\\t{{k}}\\t1.0\\t3\\tA LOOK\\n" for i, (k, n) in newest.items())
more = "left\\t1\\n" * {full}
open("installed.tsv", "w").write("bird-apps 1\\n"+rows+more+f"end\\t{{len(newest) + {full}}}\\n")
for i, k, n in found:
    if i in newest and k < newest[i][0]:
        os.unlink(n)
raise SystemExit({full})  # as bird-store when not all fit
""")
        path.chmod(0o755)
        return patch.object(h, "STORE", str(path))

    def beside(self, *names):
        """The person copied these looks to the top of the drive."""
        for name in names:
            shutil.copy(self.root/"along/apps"/name, self.data/name)

    def test_looks_and_languages_come_along(self):
        """Only what the card has, and only what is newer."""
        for name, body in {"apps/linnet-1.birdapp": b"old", "apps/tern-9.birdapp": b"newer", "apps/clock-1.birdapp": b"app",
                           "languages/es.birdlang": b"viejo", "languages/xx.birdlang": b"theirs"}.items():
            put(self.data/"Bird", name, body)
        files = {"apps/linnet-2.birdapp": b"new", "apps/tern-2.birdapp": b"x", "apps/jay-2.birdapp": b"x",
                 "languages/es.birdlang": b"nuevo", "languages/pt.birdlang": b"novo"}
        update = self.copy("v2", 2, 1, along=self.along(files))
        with zipfile.ZipFile(update) as archive:  # Nobody downloads a look they didn't add.
            self.assertEqual([n for n in archive.namelist() if n.startswith(h.ALONG)],
                             ["along/languages/es.birdlang", "along/languages/pt.birdlang"])
        self.beside("linnet-2.birdapp", "tern-2.birdapp", "jay-2.birdapp")
        with self.store():
            self.assertEqual(self.press(True)[0], h.RESTART)
        (self.data/"Bird/apps/installed.tsv").unlink()
        # Every file was there when the list of apps was written.
        self.assertIn("linnet-1.birdapp\nlinnet-2.birdapp", (self.root/"indexed").read_text())
        self.assertEqual({p.relative_to(self.data/"Bird").as_posix(): p.read_bytes()
                          for n in ("apps", "languages") for p in (self.data/"Bird"/n).iterdir()},
                         {"apps/linnet-2.birdapp": b"new", "apps/tern-9.birdapp": b"newer", "apps/clock-1.birdapp": b"app",
                          "languages/es.birdlang": b"nuevo", "languages/xx.birdlang": b"theirs"})
        # Ours is in its place, what this card has no use for is the person's.
        self.assertEqual(sorted(p.name for p in self.data.glob("*.birdapp")), ["jay-2.birdapp", "tern-2.birdapp"])
        # A cut before they came: the same file finishes it, without a restart.
        self.press(True)
        self.assertFalse(update.exists())
        h.pack(self.root/"bundle-v2", update, self.root/"along")
        self.assertIn("THIS CARD IS UP TO DATE", self.press()[1][-1])
        put(self.data/"Bird", "languages/es.birdlang", b"viejo")
        status, shown = self.press(True)
        self.assertEqual((status, shown[0].split(" / ")[0], shown[-1]), (0, "FINISH THIS UPDATE?", "THE UPDATE IS FINISHED"))
        self.assertEqual((self.data/"Bird/languages/es.birdlang").read_bytes(), b"nuevo")
        self.assertEqual(self.active(), "v2")
        # A cut before the list of apps named the look: its file alone is not enough.
        listed = "bird-apps 1\napp\tlinnet\t{}\t1.0\t3\tLINNET\nend\t1\n"
        put(self.data/"Bird", "apps/installed.tsv", listed.format(1).encode())
        h.pack(self.root/"bundle-v2", update, self.root/"along")
        self.beside("linnet-2.birdapp")
        (self.root/"indexed").unlink()
        with self.store():
            self.assertEqual(self.press(True)[1][-1], "THE UPDATE IS FINISHED")
        self.assertTrue((self.root/"indexed").exists())
        put(self.data/"Bird", "apps/installed.tsv", listed.format(2).encode())
        h.pack(self.root/"bundle-v2", update, self.root/"along")
        self.assertIn("THIS CARD IS UP TO DATE", self.press()[1][-1])

    def test_a_look_that_is_not_here_holds_nothing_up(self):
        """The update goes on and its file goes. Later the look alone is enough."""
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        update = self.copy("v2", 2, 1, along=self.along({"apps/linnet-2.birdapp": b"new", "apps/jay-2.birdapp": b"x"}))
        put(self.data, "linnet-2.birdapp", b"bad")  # Not the signed one.
        status, shown = self.press(True)
        self.assertEqual((status, self.active(), update.exists()), (h.RESTART, "v2", False), shown)
        self.assertFalse(any("DID NOT COME" in x for x in shown), shown)
        status, shown = self.press(True)  # Keep it.
        self.assertEqual((status, shown[-1]),
                         (0, "1 THEME NEEDS A NEW VERSION / linnet-2.birdapp / COPY TO THE TOP OF BIRD-DATA"))
        self.assertEqual((self.data/"linnet-2.birdapp").read_bytes(), b"bad")
        self.beside("linnet-2.birdapp", "jay-2.birdapp")
        before = host_files.inventory(u, self.data)
        self.assertEqual(self.press(False)[0], 0)
        self.assertEqual(host_files.inventory(u, self.data), before)
        # The list of apps can't be written: the file stays where it is and is offered again.
        with patch.object(h, "STORE", shutil.which("false")):
            self.assertIn("COULD NOT BE WRITTEN", self.press(True)[1][-1])
        self.assertTrue((self.data/"linnet-2.birdapp").exists())
        (self.data/"Bird/apps/linnet-2.birdapp").unlink()
        # A look leaves saves no room of their own: what is held back for them stays (bird-room.h).
        room = self.data/u.ROOM
        put(self.data, u.ROOM, b"")
        os.truncate(room, h.SPARE)
        usage = shutil.disk_usage(self.data)
        with patch.object(h.shutil, "disk_usage", lambda path: usage._replace(free=0 if room.exists() else h.SPARE)):
            self.assertIn("free up 2 mb more", self.press(True)[1][-1])
        self.assertTrue(room.exists())
        with self.store():
            status, shown = self.press(True)
        self.assertEqual((status, shown[0].split(" / ")[0]), (0, "NEW VERSION OF 1 THEME"), shown)
        self.assertIn("THE NEW VERSIONS ARE ADDED", shown[-1])
        self.assertEqual((self.data/"Bird/apps/linnet-2.birdapp").read_bytes(), b"new")
        self.assertEqual([p.name for p in self.data.glob("*.birdapp")], ["jay-2.birdapp"])
        self.assertFalse((self.data/"Bird/apps/jay-2.birdapp").exists())
        self.assertIn("NO UPDATE FILE FOUND", self.press()[1][-1])

    def test_a_look_that_the_list_of_apps_does_not_take(self):
        """The old build's bird-store doesn't know the key of the new looks, and says nothing."""
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        update = self.copy("v2", 2, 1, along=self.along({"apps/linnet-2.birdapp": b"new"}))
        self.beside("linnet-2.birdapp")
        with self.store("linnet-2.birdapp"):
            status, shown = self.press(True)
        self.assertEqual((status, self.active()), (h.RESTART, "v2"), shown)
        self.assertIn("THE NEW VERSION STARTS NOW / FOR THE NEW VERSION OF 1 THEME / OPEN UPDATES AFTER THE RESTART", shown)
        self.assertFalse(any("DID NOT" in x for x in shown), shown)
        self.assertEqual((self.data/"linnet-2.birdapp").read_bytes(), b"new")
        self.assertTrue((self.data/"Bird/apps/linnet-1.birdapp").exists())
        self.assertFalse(update.exists())  # Nothing in it is missing.
        self.press(True, False)  # Keep it. It offers the look at once.
        # The new build's takes it, also without the copy: it is in its place already.
        saved = self.root/"saved"
        host_files.copytree(self.data, saved)
        for copy in (True, False):
            shutil.rmtree(self.data)
            host_files.copytree(saved, self.data)
            if not copy:
                (self.data/"linnet-2.birdapp").unlink()
            with self.store(), patch.object(u, "publish", side_effect=AssertionError("written twice")):
                status, shown = self.press(True)
            self.assertEqual((status, shown[-1].split(" / ")[0]), (0, "THE NEW VERSIONS ARE ADDED"), shown)
            self.assertEqual(sorted(p.name for p in self.data.rglob("*.birdapp")), ["linnet-2.birdapp"])
            self.assertTrue((self.data/"Bird/apps/linnet-2.birdapp").exists())
        # One that is never taken does not stand in the way of the rest of Updates.
        shutil.rmtree(self.data)
        host_files.copytree(saved, self.data)
        self.copy("v3", 3, 1)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(self.active(), "v3")

    def test_an_update_on_a_card_whose_list_is_full(self):
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        update = self.copy("v2", 2, 1, along=self.along({"apps/linnet-2.birdapp": b"new"}))
        self.beside("linnet-2.birdapp")
        with self.store(full=1):  # All that came along is listed, others are left out.
            status, shown = self.press(True)
        self.assertEqual((status, self.active()), (h.RESTART, "v2"), shown)
        self.assertFalse(any("WRITTEN" in x or "DID NOT" in x for x in shown), shown)
        self.assertEqual([p.name for p in self.data.glob("*.birdapp")], [])
        self.press(True)  # Keep it.
        put(self.data/"Bird", "apps/installed.tsv", b"bird-apps 1\napp\tlinnet\t1\t1.0\t3\tLINNET\nend\t1\n")
        h.pack(self.root/"bundle-v2", update, self.root/"along")
        self.beside("linnet-2.birdapp")
        with self.store("linnet-2.birdapp", full=1):  # The one that came along is left out.
            shown = self.press(True)[1]
        self.assertIn(h.NOT_ALL_FIT, shown[-1])
        self.assertFalse(any("WRITTEN" in x for x in shown), shown)
        self.assertEqual((self.data/"linnet-2.birdapp").read_bytes(), b"new")

    def test_a_copy_that_can_not_be_deleted_does_not_fail_the_update(self):
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        self.copy("v2", 2, 1, along=self.along({"apps/linnet-2.birdapp": b"new"}))
        self.beside("linnet-2.birdapp")
        erase = u.erase

        def failing(paths, *rest, **more):
            paths = list(paths)
            if any(Path(p).suffix == ".birdapp" and Path(p).parent == self.data for p in paths):
                raise OSError(errno.EIO, "x")
            return erase(paths, *rest, **more)
        with self.store(), patch.object(u, "erase", failing):
            status, shown = self.press(True)
        self.assertEqual((status, self.active(), shown[-1]), (h.RESTART, "v2", "RESTARTING"), shown)
        self.assertFalse(any("DID NOT" in x for x in shown), shown)

    def test_a_damaged_list_never_keeps_updates_from_opening(self):
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        self.copy("v2", 2, 1, along=self.along({"apps/linnet-2.birdapp": b"new"}))
        self.press(True)
        listed = self.flash/"bird-releases/v2"/h.ALONG_LIST
        listed.write_bytes(b"\xff" + listed.read_bytes()[1:])
        self.assertEqual(h.running_list(self.card()), "")

    def test_says_when_not_everything_came_along(self):
        """A full card: the update is in, its file stays and finishes it later."""
        for name in ("es", "pt"):
            put(self.data/"Bird", f"languages/{name}.birdlang", b"old")
        update = self.copy("v2", 2, 1, along=self.along({f"languages/{n}.birdlang": b"new "+n.encode() for n in ("es", "pt")}))
        publish = u.publish

        def failing(error):
            def one(source, target, *rest):
                if target.name == "es.birdlang":
                    raise error
                return publish(source, target, *rest)
            return patch.object(u, "publish", one)
        full = OSError(errno.ENOSPC, "No space left on device")
        with failing(full):
            status, shown = self.press(True)
        self.assertEqual((status, self.active()), (h.RESTART, "v2"))
        self.assertTrue(any("DID NOT COME ALONG / THE CARD IS FULL" in x for x in shown), shown)
        self.assertTrue(update.exists())
        # One that fails does not keep the others away.
        self.assertEqual((self.data/"Bird/languages/pt.birdlang").read_bytes(), b"new pt")
        kept = [True]  # The first time Keep comes before it, then it goes on.
        for error, why in ((full, "THE CARD IS FULL"), (OSError(errno.EIO, "x"), "THEY COULD NOT BE WRITTEN"),
                           (zipfile.BadZipFile("x"), "THE UPDATE FILE IS DAMAGED")):
            with failing(error):
                status, shown = self.press(*kept, True)
            self.assertEqual(status, 0)
            self.assertTrue(any(x.startswith("FINISH THIS UPDATE?") for x in shown), shown)
            kept = []
            self.assertIn(f"DID NOT COME ALONG / {why}", shown[-1])
            self.assertIn("COPY THE FILE" if "DAMAGED" in why else "OPEN UPDATES", shown[-1])
            self.assertTrue(update.exists())
        self.assertEqual(self.press(True)[1][-1], "THE UPDATE IS FINISHED")
        self.assertFalse(update.exists())
        self.assertEqual((self.data/"Bird/languages/es.birdlang").read_bytes(), b"new es")

    def test_what_comes_along_never_fails_an_update(self):
        put(self.data/"Bird", "apps/linnet-1.birdapp", b"old")
        put(self.data/"Bird", "languages/es.birdlang", b"old")
        update = self.copy("v2", 2, 1, along=self.along({"apps/linnet-2.birdapp": b"new", "languages/es.birdlang": b"a-new-text"}))
        body = update.read_bytes()
        self.assertEqual(body.count(b"a-new-text"), 1)
        update.write_bytes(body.replace(b"a-new-text", b"a-bad-text"))
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(self.active(), "v2")
        self.assertEqual(os.listdir(self.data/"Bird/apps"), ["linnet-1.birdapp"])
        self.assertEqual((self.data/"Bird/languages/es.birdlang").read_bytes(), b"old")

    def test_only_what_was_signed_can_come_along(self):
        folder = self.along({"languages/es.birdlang": b"a"})
        bundle = self.bundle("v2", 2, 1, along=folder)
        put(folder, "languages/es.birdlang", b"b")
        self.assertRaisesRegex(ValueError, "not what was signed", h.pack, bundle, self.root/"x"/h.SUFFIX, folder)
        self.assertRaisesRegex(ValueError, "not what was signed", h.pack, bundle, self.root/"x"/h.SUFFIX)
        self.assertRaisesRegex(ValueError, "odd file", h.list_along, self.along({"state/x": b"a"}))

    def test_go_back_then_a_newer_file(self):
        self.copy("v2", 2, 1)
        self.press(True)
        status, shown = self.press(False, False)
        self.assertEqual((status, self.active()), (0, "v2"), shown)
        self.assertEqual(self.press(False, True)[0], h.RESTART)
        self.assertEqual(self.active(), "v1")
        self.copy("v3", 3, 1)
        status, shown = self.press(True)
        self.assertEqual((status, self.active()), (h.RESTART, "v3"), shown)
        self.assertEqual(u.stored_builds(self.data), ["v1", "v3"])
        self.assertFalse((self.flash/"bird-releases/v2").exists())

    def half_a_description(self, missing):
        self.copy("v2", 2, 1)
        self.press(True)
        self.press(False, True)
        (self.data/f"Bird/runtime/v2.{missing}").unlink()
        self.copy("v3", 3, 1)
        status, shown = self.press(True)
        self.assertEqual((status, self.active()), (h.RESTART, "v3"), shown)
        self.assertEqual(u.stored_builds(self.data), ["v1", "v3"])
        self.assertFalse((self.flash/"bird-releases/v2").exists())

    def test_a_newer_file_after_a_description_without_signature(self):
        self.half_a_description("build.sig")

    def test_a_newer_file_after_only_a_signature(self):
        self.half_a_description("build.json")

    def test_the_same_file_after_a_cut_deletion(self):
        """Gone back, then the power went while the newer build was being deleted."""
        update = self.copy("v2", 2, 1)
        kept = update.read_bytes()
        self.press(True)
        self.press(False, True)
        (self.flash/"bird-releases/v2/KERNEL").unlink()
        update.write_bytes(kept)
        status, shown = self.press(True)
        self.assertEqual((status, self.active()), (h.RESTART, "v2"), shown)
        self.assertEqual(u.stored_builds(self.data), ["v1", "v2"])

    def test_cancel_changes_nothing(self):
        self.copy("v2", 2, 1)
        before = host_files.inventory(u, self.flash), host_files.inventory(u, self.data)
        self.assertEqual(self.press(False)[0], 0)
        self.assertEqual((host_files.inventory(u, self.flash), host_files.inventory(u, self.data)), before)

    def refused(self, words, *answers):
        before = host_files.inventory(u, self.flash)
        status, shown = self.press(*answers)
        self.assertIn(words, shown[-1], shown)
        self.assertEqual(host_files.inventory(u, self.flash), before)
        self.assertEqual(self.active(), "v1")
        self.assertFalse((self.data/"Bird/incoming/update").exists())
        return status

    def test_what_is_not_offered(self):
        self.refused("NO UPDATE FILE FOUND")
        put(self.data, "junk"+h.SUFFIX, b"not a zip")
        self.refused("copy it again")
        (self.data/("junk"+h.SUFFIX)).unlink()
        self.copy("v2", 2, 1, key=self.other)
        self.refused("not an official update")
        self.copy("v0", 0, 0)
        self.refused("THIS CARD IS UP TO DATE")

    def test_a_strange_zip_does_not_hide_a_good_update(self):
        self.copy("v2", 2, 1)
        plain = io.BytesIO()
        with zipfile.ZipFile(plain, "w") as archive:
            for name in ("build.json", "build.sig"):
                archive.writestr(name, b"x"*64)
        central = plain.getvalue().index(b"PK\1\2")
        # Encrypted, unknown, not really packed in three ways, from a later ZIP.
        for i, (field, value) in enumerate(((8, 1), (10, 77), (10, 8), (10, 12), (10, 14), (6, 250))):
            raw = bytearray(plain.getvalue())
            struct.pack_into("<H", raw, central + field, value)
            struct.pack_into("<H", raw, field - 2, value)
            put(self.data, f"a{i}"+h.SUFFIX, bytes(raw))
            with self.assertRaises((ValueError, OSError, EOFError, zipfile.BadZipFile)):
                h.read_update(self.data/f"a{i}{h.SUFFIX}", self.trusted)
        self.assertEqual(h.newest(self.card())[0][0], 2)

    def test_newest_file_wins_and_a_skipped_build_is_refused(self):
        first, second = self.copy("v2", 2, 1), self.copy("v3", 3, 2)
        first.rename(self.root/"v2")
        stray = self.data/"Bird/runtime/half"
        stray.mkdir()
        # Refused without a question, before the clean-up of an install.
        self.assertEqual(self.refused("INSTALL AN EARLIER ONE FIRST"), 0)
        self.assertTrue(stray.is_dir())
        # With the one in between beside it, that one first and then the newest.
        (self.root/"v2").rename(first)
        self.assertEqual((self.press(True)[0], self.active()), (h.RESTART, "v2"))
        self.assertEqual((self.press(True, True)[0], self.active()), (h.RESTART, "v3"))
        self.assertFalse(first.exists() or second.exists())

    def test_a_build_without_this_screen_deletes_nothing(self):
        """Gone back on a revised screen: the newer build is still there after the refusal."""
        self.copy("v2", 2, 1, panel2=True)
        self.press(True)
        self.press(False, True)
        put(self.data, "Bird/runtime/half/file", b"x")
        self.copy("v3", 3, 1)
        before = host_files.inventory(u, self.flash), host_files.inventory(u, self.data)
        with patch.object(u, "start_file", lambda flash: u.PANEL2):
            status, shown = self.press()
        self.assertEqual((status, self.active()), (0, "v1"), shown)
        self.assertIn("SUPPORT THIS SCREEN", shown[-1])
        self.assertEqual((host_files.inventory(u, self.flash), host_files.inventory(u, self.data)), before)
        self.assertEqual(u.stored_builds(self.data), ["v1", "v2"])

    def test_battery_and_space(self):
        self.copy("v2", 2, 1)
        put(self.root, "power/capacity", b"25\n")
        self.refused("charge the battery", True)
        put(self.root, "power/status", b"Charging\n")
        full = shutil._ntuple_diskusage(1 << 30, 1 << 30, 1 << 20)
        with patch.object(h.shutil, "disk_usage", lambda path: full):
            # What is missing, not all of what an update takes.
            self.refused(f"free up {h.SPARE >> 20} mb more", True)
        # The space held back for saves goes when it is all that is missing (offline.give_room).
        room = self.data/u.ROOM
        put(self.data, u.ROOM, b"")
        os.truncate(room, 1000)
        with patch.object(h.shutil, "disk_usage", lambda path: full):
            self.refused("free up", True)
        self.assertTrue(room.exists())
        os.truncate(room, h.SPARE)
        usage = shutil.disk_usage(self.data)
        with patch.object(h.shutil, "disk_usage", lambda path: full if room.exists() else usage):
            self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertFalse(room.exists())

    def test_no_room_for_what_left_system_changes_nothing(self):
        """A card with ports gets compat32 with the update (offline.MOVED). Without
        room for it, that is said before anything on the card is touched."""
        needs = {"compat32": ["portmaster-runtime"], "portmaster-runtime": []}
        put(self.data, u.CHOICES, b"bird-choices 1\n-compat32\nportmaster-runtime\n")
        older = {name: source for name, source in h.parts().items() if name != "lib32-in-part"}
        with patch.object(h, "parts", lambda: older):  # A build from before the move.
            self.copy("v2", 2, 1, needs=needs)
        self.press(True)
        self.press(True)
        big = 8 << 20
        update = self.copy("v3", 3, 2, needs=needs, sizes={"compat32": big})
        with zipfile.ZipFile(update) as archive:
            rest = sum(i.file_size for i in archive.infolist()) - big
        before = host_files.inventory(u, self.flash), host_files.inventory(u, self.data)
        # Room for all of the update but the libraries.
        short = shutil._ntuple_diskusage(1 << 30, 1 << 30, h.SPARE + 2*rest)
        with patch.object(h.shutil, "disk_usage", lambda path: short):
            status, shown = self.press(True)
        self.assertIn("free up ", shown[-1])
        self.assertEqual((self.active(), host_files.inventory(u, self.flash)), ("v2", before[0]), shown)
        self.assertEqual(host_files.inventory(u, self.data), before[1])
        status, shown = self.press(True)  # With room: the part comes along.
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(sorted(p.stem for p in (self.data/"Bird/runtime/v3/packs").iterdir()), sorted(needs))

    def test_damaged_download(self):
        update = self.copy("v2", 2, 1)
        with zipfile.ZipFile(update) as archive:
            info = archive.getinfo("runtime/"+u.SYSTEM)
        raw = bytearray(update.read_bytes())
        name, extra = struct.unpack_from("<HH", raw, info.header_offset+26)
        raw[info.header_offset+30+name+extra] ^= 1
        update.write_bytes(raw)
        self.assertEqual(self.refused("", True), 1)

    def test_a_release_without_the_updater_is_not_packed(self):
        bundle = self.bundle("v2", 2, 1)
        (bundle/"boot/update/trust.pubs").unlink()
        self.assertRaisesRegex(ValueError, "trust.pubs", h.pack, bundle, self.data/("x"+h.SUFFIX))

    def test_only_chosen_parts_are_taken_and_more_can_be_added(self):
        needs = {"books": [], "ports": []}
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\n-compat32\n-ports\n")
        self.copy("v2", 2, 1, needs=needs)
        self.assertEqual(self.press(True)[0], h.RESTART)
        runtime = self.data/"Bird/runtime/v2"
        self.assertEqual(os.listdir(runtime/"packs"), ["books.birdpack"])
        self.assertIn("UP TO DATE", self.press_newer_file_again(needs)[-1])
        put(self.data, u.CHOICES, b"bird-choices 1\nbooks\nports\n-compat32\n")
        status, shown = self.press(True)
        self.assertEqual(status, 0, shown)
        self.assertIn("THE PARTS ARE ADDED", shown[-1])
        self.assertEqual(sorted(os.listdir(runtime/"packs")), ["books.birdpack", "ports.birdpack"])

    def part(self, *args, **patches):
        """(status, last line) of `handheld.py part ...`."""
        card, said = self.card(), io.StringIO()
        card.parts, card.loops = self.root/"run/packs", self.root/"block"
        for name, stand_in in patches.items():
            setattr(card, name, stand_in)
        with contextlib.redirect_stdout(said):
            status = h.part(card, *args)
        self.assertEqual(card.console.shown, [])
        return status, said.getvalue().splitlines()[-1]

    def test_delete_and_add_one_part(self):
        needs = {"core-gb": ["retroarch"], "psp": [], "retroarch": []}
        self.copy("v2", 2, 1, needs=needs)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(self.part("delete", "psp"), (h.WAITING, "keep the update first, or go back"))
        self.assertEqual(self.part("forget")[0], h.WAITING)
        self.press(True)  # Keep it.
        runtime = self.data/"Bird/runtime/v2"
        held = lambda: sorted(p.stem for p in (runtime/"packs").iterdir())
        mount = self.root/"run/packs/core-gb"
        mount.mkdir(parents=True)
        self.assertEqual(self.part("delete", "core-gb"), (0, "deleted: core-gb retroarch"))
        self.assertEqual((held(), mount.exists()), (["psp"], False))
        self.assertEqual(self.part("add", "core-gb"), (h.NO_FILE, "no update file with this part"))
        h.pack(self.root/"bundle-v2", self.data/("birdos-v2"+h.SUFFIX))
        self.assertEqual(self.part("add", "retroarch"), (1, "not a part of this build"))
        self.assertEqual(self.part("add", "core-gb"), (0, "added: retroarch core-gb"))
        self.assertEqual(held(), sorted(needs))
        self.assertIn("UP TO DATE", self.press()[1][-1])
        self.faults = [("shared", "ROMS/a", "Bird/runtime/v2/packs/psp.birdpack")]
        self.assertEqual(self.part("delete", "psp")[0], 1)
        self.faults = []
        # After going back the newer one goes first.
        self.copy("v3", 3, 2, needs=needs)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(self.press(False, True)[0], h.RESTART)
        self.assertEqual(self.part("delete", "psp")[0], h.RETURNED)
        self.assertEqual(self.part("forget"), (0, "deleted: v3"))
        self.assertEqual(self.part("forget"), (0, "there is no other version"))
        self.assertEqual(self.part("delete", "psp"), (0, "deleted: psp"))
        self.assertEqual(held(), ["core-gb", "retroarch"])

    def test_a_part_that_is_held_stays(self):
        self.copy("v2", 2, 1, needs={"books": [], "psp": [], "snes": [], "ppsspp": []})
        self.press(True)
        self.press(True)
        scope, waits = self.root/"bird-scope", self.root/"run/unsaved-1"

        def scope_saves(verb):
            put(self.root/"run", "unsaved-1/job", b"")
            scope.write_text(f"#!/bin/sh\n[ $1 = {verb} ] && rm -r {waits}\nexit 0\n")
            scope.chmod(0o755)
        with patch.object(h, "SCOPE", str(scope)):
            # The card refused a save. Its program stays, another part makes room for it.
            scope_saves("save-again")
            self.assertEqual(self.part("delete", "ppsspp"), (1, "a save is not on the card yet, it may need more room"))
            self.assertTrue(waits.is_dir())
            self.assertEqual(self.part("delete", "psp"), (0, "deleted: psp"))
            self.assertFalse(waits.exists())
            scope_saves("save")
            self.assertEqual(self.part("delete", "ppsspp"), (0, "deleted: ppsspp"))
            # Too slow: the part is gone all the same, and that is what it says.
            put(self.root/"run", "unsaved-1/job", b"")
            with patch.object(h.subprocess, "run", side_effect=subprocess.TimeoutExpired("scope", 100)):
                self.assertEqual(self.part("delete", "books"), (0, "deleted: books"))
            shutil.rmtree(waits)
            scope.unlink()
        h.pack(self.root/"bundle-v2", self.data/("birdos-v2"+h.SUFFIX))
        self.assertEqual(self.part("add", "psp")[0], 0)
        before = (self.data/u.CHOICES).read_bytes()
        put(self.root/"block", "loop7/loop/backing_file", b"/x/Bird/runtime/v2/packs/psp.birdpack\n")
        with patch.object(h.time, "sleep"), patch.object(h.time, "monotonic", iter(range(99)).__next__):
            self.assertEqual(self.part("delete", "psp"), (1, "psp is in use"))
        self.assertEqual((self.data/u.CHOICES).read_bytes(), before)
        self.assertEqual(self.part("delete", "snes")[0], 0)

    OLD = {"psp": []}
    NEW = {"core-gb": ["retroarch"], "ds": [], "psp": [], "retroarch": []}

    def update_with_new_parts(self, *answers):
        """v2, kept, then v3 with two emulators no build had before."""
        self.copy("v2", 2, 1, needs=self.OLD)
        self.press(True)
        self.press(True)
        self.copy("v3", 3, 2, needs=self.NEW, extras=("core-gb", "ds"))
        status, shown = self.press(*answers)
        self.assertEqual(status, h.RESTART, shown)
        return " ".join(shown), sorted(p.stem for p in (self.data/"Bird/runtime/v3/packs").iterdir())

    def test_an_update_offers_what_is_new(self):
        shown, held = self.update_with_new_parts(True)
        self.assertIn("NEW IN THIS VERSION, 1 MB / gb - Nintendo DS / A  INSTALL WITH THEM"
                      " / X  INSTALL WITHOUT THEM / B  CANCEL", shown)
        self.assertEqual(held, sorted(self.NEW))
        self.assertEqual(shown.count("INSTALL THIS UPDATE?"), 1)  # One question, nothing after it.

    def test_a_no_is_not_asked_again(self):
        self.assertEqual(self.update_with_new_parts(False)[1], ["psp"])
        self.press(True)
        self.copy("v4", 4, 3, needs=self.NEW, extras=("core-gb", "ds"))
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(os.listdir(self.data/"Bird/runtime/v4/packs"), ["psp.birdpack"])

    def test_a_part_and_the_list_are_lost_at_once(self):
        """What is missing is asked about, and never written down as a choice unasked."""
        self.copy("v2", 2, 1, needs=self.NEW)
        self.press(True)
        self.press(True)
        packs = self.data/"Bird/runtime/v2/packs"
        for number, answer in (3, False), (4, True):
            (packs/"ds.birdpack").unlink()
            (self.data/u.CHOICES).write_bytes(b"\0"*40)
            release = f"v{number}"
            self.copy(release, number, number-1, needs=self.NEW)
            status, shown = self.press(answer)
            self.assertEqual(status, h.RESTART, shown)
            self.assertIn("NOT ON THIS CARD, 1 MB / Nintendo DS / A  INSTALL WITH IT / X  INSTALL WITHOUT IT", " ".join(shown))
            packs = self.data/f"Bird/runtime/{release}/packs"
            self.assertEqual((packs/"ds.birdpack").exists(), answer)
            self.assertIn(b"\nds\n" if answer else b"\n-ds\n", (self.data/u.CHOICES).read_bytes())
            self.press(True)
            if not answer:  # For the second round.
                put(packs, "ds.birdpack", b"")

    def no_room_to_add(self):
        """Room for the update, none for what is new beside it."""
        real = h.ask_install
        return patch.object(h, "ask_install", lambda card, desc, archive, question, fits:
                            real(card, desc, archive, question, lambda add=(): not add and fits()))

    def test_lost_parts_without_room_are_named(self):
        self.copy("v2", 2, 1, needs=self.NEW)
        self.press(True)
        self.press(True)
        (self.data/"Bird/runtime/v2/packs/ds.birdpack").unlink()
        (self.data/u.CHOICES).unlink()
        self.copy("v3", 3, 2, needs=self.NEW)
        with self.no_room_to_add():
            status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertIn("Nintendo DS / NO ROOM TO ADD IT", " ".join(shown))

    def test_no_room_is_no_answer(self):
        """Nobody was asked, so the next update asks."""
        with self.no_room_to_add():
            self.assertEqual(self.update_with_new_parts(True)[1], ["psp"])
        self.assertEqual((self.data/h.UNASKED).read_text(), "core-gb\nds\n")
        self.press(True)
        self.copy("v4", 4, 3, needs=self.NEW, extras=("core-gb", "ds"))
        status, shown = self.press(True)
        self.assertEqual(status, h.RESTART, shown)
        self.assertIn("gb - Nintendo DS / A  INSTALL WITH THEM", " ".join(shown))
        self.assertEqual(sorted(p.stem for p in (self.data/"Bird/runtime/v4/packs").iterdir()), sorted(self.NEW))
        self.assertFalse((self.data/h.UNASKED).exists())

    def test_no_answer_installs_and_remembers_nothing(self):
        self.copy("v2", 2, 1, needs=self.OLD)
        self.press(True)
        self.press(True)
        self.copy("v3", 3, 2, needs=self.NEW, extras=("core-gb", "ds"))
        before = (self.data/u.CHOICES).read_bytes()
        self.assertEqual(self.press(None)[0], 0)
        self.assertEqual((self.data/u.CHOICES).read_bytes(), before)
        self.assertEqual(u.selected(self.flash/u.SELECTOR), "v2")
        status, shown = self.press(True)  # Asked again, with the same question.
        self.assertEqual(status, h.RESTART, shown)

    def test_left_out_emulators_can_be_added_before_keep(self):
        """Without the update file, which the install deletes, and with the way back kept."""
        self.update_with_new_parts(False)  # v2 is still there: not kept yet.
        kept = self.data/h.KEPT/"packs"
        self.assertEqual(sorted(p.stem for p in kept.iterdir()), ["core-gb", "ds", "retroarch"])
        self.assertEqual(list(self.data.glob("*"+h.SUFFIX)), [])
        packs = self.data/"Bird/runtime/v3/packs"
        self.assertEqual(self.part("add", "ds"), (0, "added: ds"))
        self.assertTrue((packs/"ds.birdpack").is_file())
        self.assertIn(b"\nds\n", (self.data/u.CHOICES).read_bytes())
        self.assertIn("v2", u.stored_builds(self.data))
        # With RetroArch, which neither the card nor the older build had.
        self.assertEqual(self.part("add", "core-gb")[0], 0)
        self.assertTrue((packs/"retroarch.birdpack").is_file())
        self.assertEqual(self.part("delete", "ds")[0], h.WAITING)
        # Back, and forward again with a new file: it is there.
        h.pack(self.root/"bundle-v3", self.data/("birdos-v3"+h.SUFFIX))
        card = self.card()
        card.change(lambda *a: u.revert_build(*a, running="v3"), card.both_keys("v2"))
        self.assertEqual(u.selected(self.flash/u.SELECTOR), "v2")
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertIn("ds.birdpack", os.listdir(self.data/"Bird/runtime/v3/packs"))

    def test_a_part_that_both_builds_have_waits_for_keep(self):
        self.copy("v2", 2, 1, needs=self.OLD)
        self.press(True)
        self.press(True)
        self.assertEqual(self.part("delete", "psp")[0], 0)
        self.copy("v3", 3, 2, needs=self.NEW, extras=("core-gb", "ds"))
        self.assertEqual(self.press(False)[0], h.RESTART)
        self.assertEqual(self.part("add", "psp")[0], h.WAITING)
        self.assertFalse((self.data/"Bird/runtime/v3/packs/psp.birdpack").exists())

    def test_a_damaged_kept_file_is_not_added(self):
        self.update_with_new_parts(False)
        (self.data/h.KEPT/"packs/ds.birdpack").write_bytes(b"x"*(self.data/h.KEPT/"packs/ds.birdpack").stat().st_size)
        self.assertEqual(self.part("add", "ds")[0], h.NO_FILE)
        self.assertFalse((self.data/"Bird/runtime/v3/packs/ds.birdpack").exists())

    def test_an_update_file_helps_past_a_kept_file_of_another_build(self):
        """Going back and forth can leave one of the same size and other contents."""
        self.update_with_new_parts(False)
        kept = self.data/h.KEPT/"packs/ds.birdpack"
        kept.write_bytes(b"x"*kept.stat().st_size)
        h.pack(self.root/"bundle-v3", self.data/("birdos-v3"+h.SUFFIX))
        self.assertEqual(self.part("add", "ds"), (0, "added: ds"))

    def test_power_lost_during_the_install_asks_again(self):
        """The install writes "-name" lines: the names are noted before it."""
        self.copy("v2", 2, 1, needs=self.OLD)
        self.press(True)
        self.press(True)
        self.copy("v3", 3, 2, needs=self.NEW, extras=("core-gb", "ds"))
        real = u.install_build

        def cut(*args, **kwargs):
            real(*args, **kwargs)
            raise OSError("power")

        with patch.object(h.u, "install_build", cut):
            self.press(False)
        self.assertEqual((self.data/h.UNASKED).read_text(), "core-gb\nds\n")

    def test_a_note_that_cannot_be_cleared_still_restarts(self):
        self.copy("v2", 2, 1, needs=self.OLD)
        self.press(True)
        self.press(True)
        self.copy("v3", 3, 2, needs=self.NEW, extras=("core-gb", "ds"))
        real, calls = h.note_unasked, []

        def note(card, names):
            calls.append(names)
            if len(calls) > 1:
                raise OSError("full")
            real(card, names)

        with patch.object(h, "note_unasked", note):
            status, shown = self.press(False)
        self.assertEqual(status, h.RESTART, shown)
        self.assertEqual(list(self.data.glob("*"+h.SUFFIX)), [])

    def test_long_lists_still_fit_the_screen(self):
        needs = {f"core-made-up-system-{n}": [] for n in range(15)}
        self.copy("v2", 2, 1, needs=self.OLD)
        self.press(True)
        self.press(True)
        self.copy("v3", 3, 2, needs={**needs, "psp": []}, extras=tuple(needs))
        lines = []
        with patch.object(Answers, "choose", lambda self, *said, **kwargs: lines.extend(said)):
            self.press()
        fitted = h.wrapped(lines, 10**6)  # not cut off here
        self.assertEqual(h.wrapped(lines)[-1], "B  CANCEL", fitted)
        self.assertLessEqual(len(h.wrapped(lines)), h.HEIGHT//44)
        self.assertIn("MORE", " ".join(lines))

    def press_newer_file_again(self, needs):
        """Keep v2, then offer its own file with nothing missing."""
        (self.data/("birdos-v2"+h.SUFFIX)).unlink(missing_ok=True)
        h.pack(self.root/"bundle-v2", self.data/("birdos-v2"+h.SUFFIX))
        return self.press(True)[1]

    def test_a_card_whose_files_share_a_block(self):
        """Neither keeping, going back nor installing may delete or write then."""
        update = self.copy("v2", 2, 1)
        before = sorted(p for p in self.data.rglob("*"))
        self.faults = [("shared", "/Saves/a.srm", "/ROMS/b.gb")]
        status, shown = self.press()
        self.assertEqual((status, shown), (1, ["THE UPDATE DID NOT HAPPEN / copy saves off, then check on a computer"]))
        self.assertEqual(before, sorted(p for p in self.data.rglob("*")))
        self.assertTrue(update.is_file())

    def test_what_a_cut_left_is_never_deleted_with_a_fault(self):
        """Its blocks were marked free, so a save may have them by now."""
        self.copy("v2", 2, 1)
        left = self.data/"Bird/incoming/update/boot/KERNEL"
        put(left.parent, left.name, b"half")
        mine, other = ("free", "/Bird/incoming/update/boot/KERNEL"), ("shared", "/Saves/a.srm", "/ROMS/b.gb")

        def look(device):
            return ([mine] if left.exists() else []) + self.faults
        with patch.object(h.card_map, "look", look):
            self.faults = [other]
            self.assertIn("copy saves off, then check on a computer", self.press()[1][-1])
            self.assertFalse(left.exists())
            self.assertEqual((self.data/"Bird/.lost-1/update/boot/KERNEL").read_bytes(), b"half")
            put(left.parent, left.name, b"half")
            with patch.object(h.card_map, "aside", side_effect=OSError("no")):
                self.press()
            self.assertTrue(left.exists())
            self.faults = []
            self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual((self.data/"Bird/.lost-2/update/boot/KERNEL").read_bytes(), b"half")

    def test_either_loader_and_no_other(self):
        for loader in self.loaders:
            self.put_loader(loader)
            self.assertEqual(h.check_loader(self.root/"disk"), hashlib.sha256(loader).hexdigest())
            for bad in (loader[:-1] + bytes([loader[-1] ^ 1]), bytes([loader[0] ^ 1]) + loader[1:], loader[:-1], b""):
                self.put_loader(bad)
                self.assertRaisesRegex(ValueError, "supported loader", h.check_loader, self.root/"disk")
        update = self.copy("v2", 2, 1)
        before = u.inventory(self.root/"boot"), sorted(self.data.rglob("*"))
        status, shown = self.press()  # Still damaged. Refused before anything is asked.
        self.assertEqual((status, shown[-1]),
                         (1, "THE UPDATE DID NOT HAPPEN / this card does not hold a supported loader"))
        self.assertEqual(before, (u.inventory(self.root/"boot"), sorted(self.data.rglob("*"))))
        self.assertTrue(update.is_file())
        for loader in self.loaders:  # Install on one, go back and install on the other.
            self.put_loader(loader)
            self.assertEqual(self.press(True)[0], h.RESTART)
            self.assertEqual(self.active(), "v2")
            self.assertEqual(self.press(False, True)[0], h.RESTART)
            self.assertEqual(self.active(), "v1")
            h.pack(self.root/"bundle-v2", update)
        self.press(True)
        # Both started on this card. A loader that this build never heard of
        # must not leave them there for ever, with no room for the next one.
        self.put_loader(bytes(5000))
        self.assertEqual(self.press(True)[0], 0)
        self.assertEqual(u.stored_builds(self.data), ["v2"])

    def test_a_build_signed_for_the_other_loader(self):
        digests = dict(u.LOADERS)
        for n, digest in enumerate(digests):
            with patch.object(u, "LOADERS", {digest: digests[digest]}):
                update = self.copy(f"v{n+2}", n+2, 1)
            self.put_loader(self.loaders[n-1])
            status, shown = self.press()
            self.assertEqual(status, 1)
            self.assertIn("not signed for this card's loader", shown[-1])
            self.assertEqual(self.active(), "v1")
            update.unlink()

    def test_the_new_build_decides_which_loaders_it_supports(self):
        """A loader the running build never heard of must not stop its update."""
        self.copy("v2", 2, 1)
        card = self.card()
        with patch.object(u, "LOADERS", {"0"*64: 1}), patch.object(os, "execv", side_effect=SystemExit) as handed:
            self.assertRaises(SystemExit, h.run, card, [])
        self.assertEqual(handed.call_args.args[1][3], "apply")

    def test_names_that_leave_the_folder(self):
        for name in ("/etc/x", "boot/../../x", "boot//x", "boot/", "boot", "other/x", "runtime/a\\..\\x"):
            self.assertRaisesRegex(ValueError, "unsafe name", h.extract, None, name, self.root/"x", 0, "")

    def test_the_installer_runs_from_the_release_alone(self):
        """On a handheld there is no repository beside it."""
        alone = self.v1/"boot/update"
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import handheld, components;"
                "components.resolve(['music']); assert components.HERE.name == 'update';"
                "assert (components.HERE/'pack-mount.sh').is_file()")
        built.subprocess.run([sys.executable, "-I", "-B", "-c", code, alone], check=True, cwd=self.root)

    def test_a_replaced_key(self):
        new = self.root/"new"
        built.subprocess.run(["openssl", "genrsa", "-out", new, "3072"], check=True, capture_output=True)
        built.subprocess.run(["openssl", "pkey", "-in", new, "-pubout", "-out", new.with_suffix(".pub")],
                             check=True)
        after = self.keys("after", new, self.spare)
        self.copy("v2", 2, 1, key=self.spare, trust=after)
        self.assertEqual(self.press(True)[0], h.RESTART)
        self.assertEqual(self.press(True)[0], 0)  # v1 was signed by the dropped key
        self.assertEqual(u.stored_builds(self.data), ["v2"])
        self.copy("v3", 3, 2, key=self.key)
        self.assertIn("CAN NOT BE USED", self.press()[1][-1])

    def test_the_same_key_written_another_way(self):
        """Two builds' key files may differ in a line break and hold the same keys."""
        other = self.root/"other.pubs"
        text = self.trusted.read_text()
        lines = text.split("\n")
        other.write_text("\n".join([lines[0], "".join(lines[1:3]), *lines[3:]]).rstrip("\n"))
        self.assertEqual(u.public_keys(other), u.public_keys(self.trusted))
        self.copy("v2", 2, 1, trust=other)
        self.assertEqual(self.press(True)[0], h.RESTART)
        both = self.card().both_keys("v1")
        self.assertEqual(u.public_keys(both), u.public_keys(self.trusted))
        self.assertEqual(self.press(True)[0], 0)
        self.assertEqual(u.stored_builds(self.data), ["v2"])

    def test_what_signing_refuses(self):
        """A build that would never take another update, or that L2+R2 can't read."""
        with self.assertRaisesRegex(ValueError, "keep that key as its third"):
            self.bundle("v2", 2, 1, key=self.other, trust=self.trusted)
        for n, more in enumerate((dict(later={"start": 1}), dict(loader="between layout and model")), 3):
            with patch.dict(u.CONTRACT, more), self.assertRaisesRegex(ValueError, "can't read this contract"):
                self.bundle(f"v{n}", n, 1)

    def test_a_power_cut_at_any_step(self):
        """Cut at each write, then use Tools > Update until the new build is kept."""
        self.copy("v2", 2, 1)
        saved = self.root/"saved"
        for tree in (self.flash, self.data):
            host_files.copytree(tree, saved/tree.name)

        def reset():
            for tree in (self.flash, self.data):
                shutil.rmtree(tree)
                host_files.copytree(saved/tree.name, tree)

        total, died = 0, set()
        for operation in ("fsync", "replace", "mkdir", "unlink", "rmdir", "copyfileobj"):
            nth = 0
            while True:
                reset()
                nth += 1
                child = multiprocessing.get_context("fork").Process(target=self.cut, args=(operation, nth))
                child.start()
                child.join()
                if child.exitcode == 0:
                    break
                self.assertEqual(child.exitcode, 91)
                total += 1
                died.add(operation)
                with self.subTest(operation=operation, nth=nth):
                    self.assertIn(self.active_after_cut(), ("v1", "v2"))
                    self.finish()
        self.assertGreater(total, 30)
        self.assertIn("rmdir", died)  # Also where rmtree does it.

    def cut(self, operation, nth):
        """Install and keep, dying at the nth call of one file operation."""
        owner = {"mkdir": Path, "unlink": Path, "copyfileobj": shutil}.get(operation, os)
        original, calls = getattr(owner, operation), 0

        def die(*args, **kwargs):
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
        with patch.object(owner, operation, die):
            status = self.press(True)[0]
            if status == h.RESTART:
                status = self.press(True)[0]
        os._exit(0 if status == 0 else 92)

    def active_after_cut(self):
        return u.installed_build(self.flash, self.data, self.pub,
                                 u.selected(self.flash/u.SELECTOR))["release"]

    def finish(self):
        for _ in range(3):
            if u.stored_builds(self.data) == ["v2"] and self.active_after_cut() == "v2":
                return
            card = self.card(True)
            handed = []

            def execv(python, argv):
                handed.append(argv)
                raise SystemExit
            with patch.object(os, "execv", execv), contextlib.redirect_stdout(io.StringIO()):
                try:
                    h.run(card, [])
                except SystemExit:
                    h.run(card, handed[0][3:])
        self.fail(f"stuck: {u.stored_builds(self.data)} {card.console.shown}")


class Screen(unittest.TestCase):
    def test_version_names(self):
        self.assertEqual(h.label("v0.1.0-alpha.1-iabd7fa4"), ("version 0.1.0-alpha.1", "build abd7fa4"))
        self.assertEqual(h.label("v6.23-i3fca818"), ("version 6.23", "build 3fca818"))
        self.assertEqual(h.label("v2"), ("v2",))

    def test_a_long_check_shows_the_amount_rising(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        screen = root/"fb"
        screen.write_bytes(h.frame([]))
        console = h.Console(screen, root)
        console.working(1)  # Reading may start before any screen.
        console.show("FINISHING THE UPDATE")
        first = screen.read_bytes()
        console.working(h.STEP - 1)
        self.assertEqual(screen.read_bytes(), first)
        console.working(1)
        self.assertEqual(screen.read_bytes(),
                         h.frame(("FINISHING THE UPDATE", "", f"{h.STEP >> 20} MB SO FAR")))

    def test_update_letters(self):
        # Reference each pixel in the 5x7 font. A column separates letters.
        alphabet = "".join(chr(i) for i in range(32, 96))
        prompt = [alphabet[0:32], alphabet[32:], "", "b  cancel", "a  install", "~{}"]
        for width, height in ((640, 480), (720, 480), (720, 720)):
            with patch.object(h, "WIDTH", width), patch.object(h, "HEIGHT", height):
                expected = bytearray(h.BACKGROUND * (width*height))
                for row, line in enumerate(prompt):
                    top = (height-44*len(prompt))//2 + 44*row
                    left = (width-18*len(line))//2
                    for pos, c in enumerate(line.upper()):
                        if not 32 <= ord(c) < 96:
                            continue
                        for x in range(5):
                            bits = h.FONT[5*(ord(c)-32)+x]
                            for y in range(21):
                                if bits & (1 << (y//3)):
                                    at = ((top+y)*width + left + pos*18 + x*3)*4
                                    expected[at:at+12] = h.TEXT*3
                self.assertEqual(h.frame(prompt), bytes(expected))

    def test_frame(self):
        blank = h.frame([])
        self.assertEqual(len(blank), 720*480*4)
        self.assertNotEqual(h.frame(["A"]), blank)
        self.assertEqual(len(h.frame(["x"*200, "~{}"])), len(blank))
        self.assertEqual(h.frame(["ß"*40]), h.frame(["SS"*40]))

    def test_font_is_the_rescue_tools(self):
        self.assertEqual(len(h.FONT), 64*5)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (Handheld, Screen))


if __name__ == "__main__":
    unittest.main()
