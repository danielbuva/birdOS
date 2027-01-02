#!/usr/bin/env python3
"""The Backup app (apps/backup, tools/apps/sync/sync_spare.py): what goes to the
card in the second slot, what comes back, damage, a full card, and the screens.
A folder stands in for the card; mounting is the kernel's."""
import errno
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location("screen_tests", HERE/"test-sync-screens.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
T, S = P.T, P.S
sys.path.insert(0, str(ROOT/"apps/backup"))
import backup_app as A  # noqa: E402
import sync_people as people  # noqa: E402
import sync_spare as spare  # noqa: E402

T.host_card_io(spare)

GAME, OTHER, CLOCKED, save, row = T.GAME, T.OTHER, T.CLOCKED, T.save, P.row
FILE = "birdOS/saves/GBA/Test Quest (USA).srm"
STATE = f"States/mgba_p2_s2/{GAME}/Test Quest (USA).state.auto"


class Rules(T.Emulators, T.Base):
    def setUp(self):
        super().setUp()
        self.one, self.two = self.card("one"), self.card("two")
        self.sd = self.top/"sd"
        self.sd.mkdir()

    def sync(self, card):
        store = spare.Spare(self.sd)
        store.begin()
        return spare.Backup(card, store, card.home/"cards"/store.id)

    def run_(self, card, titles=None):
        sync = self.sync(card)
        result = sync.run(titles)
        sync.store.close()
        self.assertEqual(result.failed, [])
        return tuple(len(x) for x in (result.sent, result.fetched, result.asked)) + (result.same,)

    def test_there_and_back(self):
        self.put(self.one, GAME, save(1))
        self.put(self.one, CLOCKED, save(2), b"clock")
        self.assertEqual(self.run_(self.one), (2, 0, 0, 0))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 2))
        self.assertEqual((self.sd/FILE).read_bytes(), save(1))
        # A new card in slot one: everything comes back without a question.
        self.assertEqual(self.run_(self.two), (0, 2, 0, 0))
        self.assertEqual(self.path(self.two, CLOCKED).with_suffix(".rtc").read_bytes(), b"clock")
        self.assertFalse([p for p in self.sd.rglob(".*")])

    def test_places_of_their_own(self):
        """Another game of one name saves under a mark (docs/SECOND_CARD.md): it goes along and
        comes back to the same place. What lay under a name before stays here."""
        a, b, twin = CLOCKED + "@0123abcd", GAME + "@89abcdef", "GBA/Deep/" + GAME.rpartition("/")[2]
        for number, title in enumerate((CLOCKED, a, GAME, b), 1):
            self.put(self.one, title, save(number))
        self.put(self.one, a, save(5), b"clock", T.MGBA)
        self.put(self.one, GAME + "@was", save(6))
        for name, seed in ("Pair@11111111", 7), ("Pair@22222222", 8), ("Pair@was", 9):
            for folder in "AB":
                game = self.one.data/f"ROMS/NDS/{folder}/Pair.nds"
                game.parent.mkdir(parents=True, exist_ok=True)
                game.write_bytes(folder.encode())
            (self.one.data/f"ROMS/NDS/{name}.dsv").write_bytes(save(seed))
        self.assertEqual(self.run_(self.one), (7, 0, 0, 0))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 7))
        there = {p.name: p.read_bytes() for p in (self.sd/"birdOS/saves").rglob("*") if p.is_file()}
        stem = Path(CLOCKED).stem
        self.assertEqual(there, {f"{stem}.srm": save(1), f"{stem}@0123abcd.srm": save(2), "Test Quest (USA).srm": save(3),
                                 "Test Quest (USA)@89abcdef.srm": save(4), f"{stem}@0123abcd.mgba.srm": save(5),
                                 f"{stem}@0123abcd.mgba.rtc": b"clock", "Pair@11111111.dsv": save(7), "Pair@22222222.dsv": save(8)})
        # After a game only its own saves are looked at, wherever it keeps them.
        self.put(self.one, a, save(11)), self.put(self.one, b, save(12))
        self.assertEqual(self.run_(self.one, [CLOCKED]), (1, 0, 0, 2))
        (self.one.data/"ROMS/NDS/Pair@22222222.dsv").write_bytes(save(13))
        self.assertEqual(self.run_(self.one, ["NDS/B/Pair.nds"]), (1, 0, 0, 1))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 6))
        # A new card in slot one.
        shutil.copytree(self.one.data/"ROMS/NDS", self.two.data/"ROMS/NDS", ignore=shutil.ignore_patterns("*.dsv"))
        self.assertEqual(self.run_(self.two), (0, 7, 0, 0))
        for title, seed in (CLOCKED, 1), (a, 11), (GAME, 3), (b, 12):
            self.assertEqual(self.path(self.two, title).read_bytes(), save(seed))
        self.assertEqual(self.path(self.two, a, T.MGBA).with_suffix(".rtc").read_bytes(), b"clock")
        self.assertEqual((self.two.data/"ROMS/NDS/Pair@22222222.dsv").read_bytes(), save(13))
        self.assertEqual(self.run_(self.two), (0, 0, 0, 7))
        # Two games of the name in two folders: the mark still says whose it is, the name alone doesn't.
        three = self.card("three", (GAME, twin))
        self.put(three, twin + "@89abcdef", save(12))
        self.assertEqual(self.run_(three), (0, 0, 0, 1))

    def test_a_backup_from_before(self):
        """Made when only the usual emulator counted: nothing moves, nothing is asked, the rest is added."""
        now, self.one.more = self.one.more, {}
        self.put(self.one, CLOCKED, save(1), b"clock")
        self.run_(self.one)
        old = {p.name: p.read_bytes() for p in self.sd.rglob("*.*") if p.name != "sums.json"}
        self.one.more = now
        self.put(self.one, CLOCKED, save(2), suffix=T.MGBA)
        self.assertEqual(self.run_(self.two), (0, 1, 0, 0))         # it restores as it is
        self.assertEqual(self.run_(self.one), (1, 0, 0, 1))
        new = {p.name: p.read_bytes() for p in self.sd.rglob("*.*") if p.name != "sums.json"}
        self.assertEqual(new, {**old, "Block Drop.mgba.srm": save(2)})

    def test_what_was_on_the_card_is_kept_here(self):
        for n in range(1, 25):
            self.put(self.one, GAME, save(n))
            self.assertEqual(self.run_(self.one, [GAME]), (1, 0, 0, 0))
        kept = self.kept(self.one)
        self.assertEqual(len(kept), T.engine.KEEP)
        self.assertIn(save(23), kept)

    def test_a_lost_file_is_copied_again(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        for damage in (lambda: (self.sd/FILE).unlink(), lambda: (self.sd/FILE).write_bytes(b"")):
            damage()
            self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
            self.assertEqual((self.sd/FILE).read_bytes(), save(1))

    def test_a_damaged_file_never_comes_back_by_itself(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        for card in (self.one, self.two):       # also where there is no save yet
            (self.sd/FILE).write_bytes(save(1)[:-1] + b"!")
            self.assertEqual(self.run_(card), (0, 0, 1, 0))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        self.assertFalse(self.path(self.two, GAME).exists())

    def test_two_cards_in_turn(self):
        first, self.put_ = self.sd, self.put(self.one, GAME, save(1))
        second = self.top/"sd2"
        second.mkdir()
        for n in range(2, 6):
            self.put(self.one, GAME, save(n))
            self.sd = second if n % 2 else first
            self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        self.assertEqual({(d/FILE).read_bytes() for d in (first, second)}, {save(4), save(5)})

    def test_two_handhelds_on_one_card(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.run_(self.two)
        self.put(self.two, GAME, save(2))
        self.run_(self.two)
        self.assertEqual(self.run_(self.one), (0, 1, 0, 0))
        self.put(self.one, GAME, save(3))
        self.put(self.two, GAME, save(4))
        self.run_(self.one)
        self.assertEqual(self.run_(self.two), (0, 0, 1, 0))

    def test_a_damaged_card_record_stays_until_the_copy_is_safe(self):
        root = self.sd/"birdOS"
        root.mkdir()
        for data in (b'{"id": "cut"}', b'{"id": 23}', b'{"id":'):
            with self.subTest(data=data):
                path, aside = root/"backup.json", root/"backup.json.damaged"
                path.write_bytes(data)
                store = spare.Spare(self.sd)
                self.assertIsNone(store.id)
                self.assertFalse(aside.exists())   # still mounted read-only
                with mock.patch.object(spare, "write_on_card", side_effect=OSError), self.assertRaises(OSError):
                    store.begin()
                self.assertIsNone(store.id)
                self.assertEqual(path.read_bytes(), data)
                store.begin()
                self.assertEqual(aside.read_bytes(), data)
                self.assertEqual(spare.Spare(self.sd).id, store.id)
                path.write_bytes(b'{"id": null}')
                spare.Spare(self.sd).begin()
                self.assertEqual(aside.read_bytes(), data)
                aside.unlink()

    def test_a_list_on_the_card_that_makes_no_sense(self):
        """It never ends the app or lets a save in unasked."""
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        sums = self.sd/"birdOS/sums.json"
        for n, wrong in enumerate((5, None, True, [], [5], [None, {}], {"a": 1}, "", "x", [["y"], "z"]), 2):
            with self.subTest(wrong=wrong):
                sums.write_text(json.dumps({"GBA/Test Quest (USA).srm": wrong, "GBA/x.srm": wrong}))
                self.put(self.one, GAME, save(n))
                self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
                sums.write_text(json.dumps({"GBA/Test Quest (USA).srm": wrong}))
                (self.sd/FILE).write_bytes(save(99))
                self.assertEqual(self.run_(self.one), (0, 0, 1, 0))
                self.assertEqual(self.path(self.one, GAME).read_bytes(), save(n))
                (self.sd/FILE).write_bytes(save(n))
        for wrong in ("[]", "5", "{", ""):
            sums.write_text(wrong)
            self.assertEqual(self.run_(self.one), (0, 0, 0, 1))

    def test_an_old_copy_of_the_card_never_wins(self):
        """Put back from a computer, or copied to another card and played on there."""
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.run_(self.two)
        now, old = self.sd, self.top/"old"
        shutil.copytree(now, old)
        self.put(self.one, GAME, save(2))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        self.sd = old
        self.assertEqual(self.run_(self.one), (0, 0, 1, 0))
        # The other handheld went on from the old copy. This one never had that save.
        self.put(self.two, GAME, save(3))
        self.assertEqual(self.run_(self.two), (1, 0, 0, 0))
        item, = self.sync(self.one).run().asked
        self.assertEqual((item.action, item.why), (T.engine.ASK, "older"))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(2))
        self.sync(self.one).answer(item, False)
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(3))
        self.assertIn(save(2), self.kept(self.one))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 1))
        self.sd = now
        self.assertEqual(self.run_(self.one), (0, 0, 1, 0))

    def test_an_answer_settles_an_old_copy(self):
        """Both handhelds then go on from it without another question."""
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.run_(self.two)
        old = self.top/"old"
        shutil.copytree(self.sd, old)
        self.put(self.one, GAME, save(2))
        self.run_(self.one)
        self.sd = old
        sync = self.sync(self.one)
        sync.answer(sync.run().asked[0], True)
        sync.store.close()
        self.assertEqual((self.sd/FILE).read_bytes(), save(2))
        self.assertEqual(self.run_(self.two), (0, 1, 0, 0))

    def test_an_older_save_somebody_chose_reaches_the_other_handheld(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.put(self.one, GAME, save(2))
        self.run_(self.one)
        self.run_(self.two)
        self.one.restore(GAME, next(c[0] for c in self.one.copies(GAME)))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        self.assertEqual(self.run_(self.two), (0, 1, 0, 0))

    def test_sums_from_before_the_history(self):
        """One MD5 for each save. It becomes the first of the list."""
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.run_(self.two)
        sums = self.sd/"birdOS/sums.json"
        sums.write_text(json.dumps({k: v[0] for k, v in json.loads(sums.read_text()).items()}))
        self.put(self.two, GAME, save(2))
        self.assertEqual(self.run_(self.two), (1, 0, 0, 0))
        self.assertEqual(self.run_(self.one), (0, 1, 0, 0))

    def test_a_cut_at_every_step(self):
        """The card's file is the old one, the new one, or gone. The save here is untouched."""
        step = 0
        while True:
            self.sd = self.top/f"sd-{step}"
            self.sd.mkdir()
            card = self.card(f"cut-{step}")
            self.put(card, GAME, save(1))
            self.run_(card)
            self.put(card, GAME, save(2))
            count, real = [0], {n: getattr(os, n) for n in ("write", "fsync", "replace", "rename")}

            def wrap(name):
                def call(*args, **kw):
                    count[0] += 1
                    if count[0] == step + 1:
                        raise T.Cut
                    return real[name](*args, **kw)
                return call
            try:
                with mock.patch.multiple(os, **{n: wrap(n) for n in real}):
                    self.run_(card)
                done = True
            except T.Cut:
                done = False
            self.assertIn((self.sd/FILE).read_bytes(), (save(1), save(2)))
            self.assertEqual(self.path(card, GAME).read_bytes(), save(2))
            self.assertIn(self.run_(card), ((1, 0, 0, 0), (0, 0, 0, 1)), step)
            self.assertEqual((self.sd/FILE).read_bytes(), save(2))
            if done:
                break
            step += 1
        self.assertGreater(step, 15)

    def test_a_card_that_lies_about_writing(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.put(self.one, GAME, save(2))
        with mock.patch.object(spare, "write_new", lambda path, data, when: path.write_bytes(data[:-1] + b"?")):
            with self.assertRaises(OSError) as caught:
                self.run_(self.one)
        self.assertIn("card", S.explain(caught.exception))
        self.assertEqual((self.sd/FILE).read_bytes(), save(1))

    def state(self, card, name, data, when=1.7e9):
        path = card.data/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (when, when))
        return path

    def test_states(self):
        quiet = lambda *a: None  # noqa: E731
        self.state(self.one, STATE, b"one")
        self.state(self.one, f"States/gambatte_p2_s1/{CLOCKED}/Block Drop.state1", b"two")
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet, [GAME]), (1, 0))
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (0, 0))
        self.state(self.one, STATE, b"new", 1.7e9 + 60.5)
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        # Saved again a second later, and equally long.
        self.state(self.one, STATE, b"two", 1.7e9 + 61)
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        self.state(self.one, STATE, b"new", 1.7e9 + 60)
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        # FAT has kept the even second before.
        os.utime(self.sd/"birdOS/states"/STATE.removeprefix("States/"), (1.7e9 + 60, 1.7e9 + 60))
        self.state(self.one, STATE, b"new", 1.7e9 + 61.5)
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (0, 0))
        # On another handheld only what it lacks comes back.
        mine = self.state(self.two, STATE, b"its own")
        names = spare.missing_states(self.two.data, self.sd)
        self.assertEqual(spare.bring_states(self.two.data, self.sd, names, quiet), 1)
        self.assertEqual(mine.read_bytes(), b"its own")
        self.assertEqual(spare.missing_states(self.two.data, self.sd), [])
        full = mock.Mock(free=spare.ROOM)
        with mock.patch.object(spare.shutil, "disk_usage", lambda place: full):
            self.state(self.one, STATE, b"newer", 1.7e9 + 99)
            self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (0, 1))
        self.assertEqual((self.sd/"birdOS/states"/STATE.removeprefix("States/")).read_bytes(), b"new")

    def test_same_date_and_size_are_not_the_same_state(self):
        quiet = lambda *args: None  # noqa: E731
        copy = self.sd/"birdOS/states"/STATE.removeprefix("States/")
        # A clock set back, exFAT's hundredths and FAT's even seconds.
        start, prefix = 1700000000, bytes(65536)
        for delta in (0, .01, 1.5):
            with self.subTest(delta=delta):
                self.state(self.one, STATE, prefix + b"old", start)
                spare.back_up_states(self.one.data, self.sd, quiet)
                self.assertEqual(copy.read_bytes(), prefix + b"old")
                self.state(self.one, STATE, prefix + b"new", start + delta)
                self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
                self.assertEqual(copy.read_bytes(), prefix + b"new")
                self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (0, 0))

    def test_same_date_state_on_full_card_or_failed_comparison(self):
        quiet = lambda *args: None  # noqa: E731
        backup = self.sd/"birdOS/states"/STATE.removeprefix("States/")
        local = self.state(self.one, STATE, b"old")
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        self.state(self.one, STATE, b"new")
        with mock.patch.object(spare.shutil, "disk_usage", return_value=mock.Mock(free=spare.ROOM)):
            self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (0, 1))
        self.assertEqual(backup.read_bytes(), b"old")
        actual = os.open

        def fail(path, flags, *args, **kwargs):
            if Path(path) == unreadable:
                raise OSError(errno.EIO, "cannot compare")
            return actual(path, flags, *args, **kwargs)

        for unreadable in (backup, local):
            bad = []
            with self.subTest(path=unreadable), mock.patch.object(os, "open", side_effect=fail):
                self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet, bad=bad), (0, 0))
                self.assertEqual(bad, [STATE.removeprefix("States/")])
                with self.assertRaises(OSError):
                    spare.back_up_states(self.one.data, self.sd, quiet)
            self.assertEqual(backup.read_bytes(), b"old")
            self.assertEqual(local.read_bytes(), b"new")
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        self.assertEqual(backup.read_bytes(), b"new")

    def test_state_lookup_failure_is_not_an_empty_slot(self):
        quiet = lambda *a: None  # noqa: E731
        name = STATE.removeprefix("States/")
        local = self.state(self.one, STATE, b"original")
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        backup = self.sd/"birdOS/states"/name
        local.write_bytes(b"newer")
        real = Path.lstat

        def fail(path, *args, **kwargs):
            if path == unreadable:
                raise OSError(errno.EIO, "couldn't check the state")
            return real(path, *args, **kwargs)

        for unreadable in (backup, local, backup.parent, local.parent):
            with self.subTest(path=unreadable), mock.patch.object(Path, "lstat", fail):
                with self.assertRaises(OSError):
                    spare.back_up_states(self.one.data, self.sd, quiet)
                with self.assertRaises(OSError):
                    spare.missing_states(self.one.data, self.sd)
            self.assertEqual(backup.read_bytes(), b"original")
            self.assertEqual(local.read_bytes(), b"newer")
        # A file can also appear after the list shown on the screen was made.
        unreadable = local
        with mock.patch.object(Path, "lstat", fail), self.assertRaises(OSError):
            spare.bring_states(self.one.data, self.sd, [name], quiet)
        self.assertEqual(local.read_bytes(), b"newer")
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
        self.assertEqual(backup.read_bytes(), b"newer")

    def test_only_the_second_slot(self):
        block = self.top/"block"
        block.mkdir()
        for disk, host, parts in (("mmcblk0", "4020000.mmc", 7), ("mmcblk1", spare.TF2, 2)):
            for name in [disk, *(f"{disk}p{n}" for n in range(1, parts + 1))]:
                place = self.top/"devices"/host/disk/name
                place.mkdir(parents=True)
                if "p" in name[6:]:
                    (place/"partition").touch()
                (block/name).symlink_to(place)
        self.assertEqual(spare.partitions(block), ["/dev/mmcblk1p1", "/dev/mmcblk1p2"])
        for n in "12":
            (block/f"mmcblk1p{n}").unlink()
        self.assertEqual(spare.partitions(block), ["/dev/mmcblk1"])


class Screens(T.Base):
    def setUp(self):
        super().setUp()
        self.one = self.card("one")
        self.home = self.one.home
        (self.one.data/"Bird/state/saves-p2").touch()
        old = os.environ["HOME"]
        self.addCleanup(lambda: os.environ.update(HOME=old))
        os.environ["HOME"] = str(self.home)
        S.PHONE, S.DATA, S.RUN = "/nowhere/bird-phone", self.one.data, self.one.run
        S.ROUTES = (ROOT/"kernel/rocknix/stock-root/run-content.sh",)
        S.SHARED = self.top/"shared"
        self.slot = self.top/"slot"
        self.mounted, self.locked = [], False
        for name, new in (("alone", lambda: None), ("partitions", lambda: ["sd"] if (self.slot/"0").exists() else []),
                          ("MOUNTS", self.slot), ("mount", lambda device, place: self.mounted.append(place) or True),
                          ("writable", lambda place: not self.locked), ("unmount", lambda place: self.mounted.remove(place))):
            patch = mock.patch.object(spare, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def person(self, *answers):
        who = P.Person(self, *answers)
        app = A.Backup(who, self.home)
        try:
            app.main()
        finally:
            app.offline()
        self.assertEqual(who.answers, [])
        self.assertEqual(self.mounted, [])
        return who

    def said(self, who):
        return [str(p[2]) for p in who.pages if p[0] == "message"]

    def test_from_the_first_time_on(self):
        self.put(self.one, GAME, save(1))
        state = self.one.data/STATE
        state.parent.mkdir(parents=True)
        state.write_bytes(b"state")
        self.assertIn("No card", self.said(self.person(("message", "ok")))[0])
        (self.slot/"0").mkdir(parents=True)
        self.person(("USE THIS CARD?", "no"))
        self.assertFalse((self.slot/"0/birdOS").exists())
        self.locked = True
        self.assertIn("lock switch", self.said(self.person(("USE THIS CARD?", "yes"), ("message", "ok")))[0])
        self.locked = False

        def free():
            self.assertEqual(self.mounted, [])          # out of the slot while it is read
            return "back"
        self.person(("USE THIS CARD?", "yes"), ("AFTER A GAME", "yes"), ("COPIED TO THE CARD", free), ("BACK UP NOW", "back"))
        self.assertEqual((self.slot/"0"/FILE).read_bytes(), save(1))
        self.assertTrue((self.slot/"0/birdOS/states"/STATE.removeprefix("States/")).exists())
        # After a game, by itself.
        self.put(self.one, GAME, save(2))
        state.write_bytes(b"state two")
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/" + GAME), 0)
        self.assertEqual((self.slot/"0"/FILE).read_bytes(), save(2))
        self.assertEqual((self.slot/"0/birdOS/states"/STATE.removeprefix("States/")).read_bytes(), b"state two")
        # A state comes back, and stopping leaves the card alone.
        state.unlink()
        self.person(("BACK UP NOW", row(3)), ("RESTORE SAVE STATES?", "yes"), ("SAVE STATES", "ok"), ("BACK UP NOW", row(5)),
                    ("STOP BACKING UP", "yes"))
        self.assertEqual(state.read_bytes(), b"state two")
        self.assertIsNone(json.loads((self.home/"sign-in.json").read_text())["token"])
        self.assertEqual((self.slot/"0"/FILE).read_bytes(), save(2))
        self.assertEqual(self.mounted, [])

    # -- several people (docs/PLAYERS.md)
    def players(self, card, *lines):
        top = card.data/"Bird/players"
        for ident, name, kind in lines:
            (top/ident).mkdir(parents=True, exist_ok=True)
        (top/"names").write_text("1\tDANI\tplayer\n" + "".join("\t".join(p) + "\n" for p in lines))

    def theirs(self, card, ident, data=None, title=GAME):
        path = card.data/"Bird/players"/ident/card.item(title, ".srm").path
        if data is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return path

    def folder(self, ident, card=None):
        key = ((card or self.one).data/"Bird/players"/ident/"key").read_text().strip()
        return self.slot/"0/birdOS/players"/key

    def ready(self, **more):
        (self.slot/"0").mkdir(parents=True, exist_ok=True)
        store = spare.Spare(self.slot/"0")
        store.begin()
        T.engine.write_state(self.home/"sign-in.json", {"token": True, "after": True, "card": store.id, "last": 1, **more})

    def back_up(self, *more):
        return self.person(("BACK UP NOW", row(0)), *more, ("DONE", "back"), ("BACK UP NOW", "back"))

    def move_to(self, name):
        """The same card in the slot of another handheld."""
        card = self.card(name)
        (card.data/"Bird/state/saves-p2").touch()
        S.DATA, S.RUN, self.home = card.data, card.run, card.home
        os.environ["HOME"] = str(card.home)
        self.ready(last=0)
        return card

    def test_everyone_has_a_folder_of_their_own(self):
        self.players(self.one, ("2", "SARA", "player"), ("3", "MIA", "kid"), ("4", "OLD", "removed"), ("guest", "GUEST", "guest"))
        self.put(self.one, GAME, save(1))
        for n, ident in enumerate(("2", "3", "4", "guest"), 2):
            self.theirs(self.one, ident, save(n))
        data = self.one.data/"Bird/players/2"
        (self.one.data/"ROMS/NDS").mkdir()
        (self.one.data/"ROMS/NDS/Game.nds").write_bytes(b"game")
        for name, content in (("nds/Game.dsv", b"\1ds"), ("States/mgba_p2_s2/x/a.state", b"state")):
            (data/name).parent.mkdir(parents=True, exist_ok=True)
            (data/name).write_bytes(content)
        (data/"dc").mkdir()
        vmu = T.engine.cards.vmu_blank()
        (data/"dc/vmu_save_A1.bin").write_bytes(vmu)
        self.ready()
        self.back_up()
        name = FILE.removeprefix("birdOS/")
        self.assertEqual((self.slot/"0"/FILE).read_bytes(), save(1))
        for n, ident in enumerate(("2", "3", "4", "guest"), 2):
            self.assertEqual((self.folder(ident)/name).read_bytes(), save(n))
        self.assertEqual((self.folder("2")/"saves/NDS/Game.dsv").read_bytes(), b"\1ds")
        self.assertEqual((self.folder("2")/"states/mgba_p2_s2/x/a.state").read_bytes(), b"state")
        self.assertFalse((self.slot/"0/birdOS/saves/NDS").exists())
        self.assertFalse((self.slot/"0/birdOS/states").exists())
        self.assertEqual(json.loads((self.folder("2")/"player.json").read_text()), {"name": "SARA", "kind": "player"})
        # One that got lost here comes back to its owner and to nobody else.
        self.theirs(self.one, "3").unlink()
        self.back_up()
        self.assertEqual(self.theirs(self.one, "3").read_bytes(), save(3))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        # After a game, whoever plays by now.
        self.theirs(self.one, "2", save(9))
        (self.one.run/"player").write_text("3\n")
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/" + GAME), 0)
        self.assertEqual((self.folder("2")/name).read_bytes(), save(9))
        self.assertEqual((self.slot/"0"/FILE).read_bytes(), save(1))

    def test_every_player_and_every_emulator(self):
        """Someone else's mGBA save, of a game on a second card, found after the game."""
        self.players(self.one, ("2", "SARA", "player"))
        away = "GB/Away.gb"
        listed = self.one.data/"Bird/library/inventory.tsv"
        listed.parent.mkdir(parents=True, exist_ok=True)
        listed.write_text("section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore\n"
                          "a\tb\tc\tROMS/GB/.sd2/gb/Away.gb\te\tf\n")
        path = self.one.data/"Bird/players/2"/self.one.item(away, T.MGBA).path
        path.parent.mkdir(parents=True)
        path.write_bytes(save(1))
        self.ready()
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/GB/.sd2/gb/Away.gb"), 0)
        self.assertEqual([p.name for p in (self.folder("2")/"saves").rglob("*.srm")], ["Away.mgba.srm"])
        self.assertFalse(list((self.slot/"0/birdOS").glob("saves/**/*.srm")))
        # And back from the second card, as Older saves shows it.
        path.write_bytes(save(2))
        S.in_background(A.Backup, "/storage/roms/GB/.sd2/gb/Away.gb")
        who = self.person(("BACK UP NOW", row(2)), ("WHOSE SAVES?", row(1)), ("OLDER SAVES", row(0)),
                          ("Away", row(0)), ("Away", "yes"), ("Away", "ok"), ("OLDER SAVES", "back"),
                          ("WHOSE SAVES?", "back"), ("BACK UP NOW", "back"))
        self.assertTrue(any("FROM THE CARD, MGBA" in map(str, p) for p in who.pages))
        self.assertEqual(path.read_bytes(), save(1))

    def test_a_new_guest_does_not_get_the_last_ones_saves(self):
        self.players(self.one, ("guest", "GUEST", "guest"))
        self.theirs(self.one, "guest", save(1))
        self.ready()
        self.back_up()
        old = self.folder("guest")
        shutil.rmtree(self.one.data/"Bird/players/guest")       # START FRESH
        (self.one.data/"Bird/players/guest").mkdir()
        self.back_up()
        self.assertFalse(self.theirs(self.one, "guest").exists())
        self.assertNotEqual(self.folder("guest"), old)
        self.assertEqual((old/FILE.removeprefix("birdOS/")).read_bytes(), save(1))

    def test_player_two_of_another_handheld_is_someone_else(self):
        self.players(self.one, ("2", "SARA", "player"))
        self.theirs(self.one, "2", save(1))
        state = self.one.data/"Bird/players/2"/STATE
        state.parent.mkdir(parents=True)
        state.write_bytes(b"state")
        self.ready()
        self.back_up()
        mine = self.folder("2")
        two = self.move_to("two")
        self.players(two, ("2", "TOM", "player"))
        self.theirs(two, "2", save(2))
        self.person(("BACK UP NOW", row(0)), ("message", "ok"), ("DONE", "back"), ("BACK UP NOW", "back"))
        self.assertEqual(self.theirs(two, "2").read_bytes(), save(2))
        self.assertEqual((mine/FILE.removeprefix("birdOS/")).read_bytes(), save(1))
        # Sara comes over, under a number of her own.
        self.person(("BACK UP NOW", row(4)), ("SELECT PROFILE TO RESTORE", row(0)), ("SARA", "yes"), ("SARA", "ok"), ("BACK UP NOW", "back"))
        self.assertEqual((two.data/"Bird/players/names").read_text(), "1\tDANI\tplayer\n2\tTOM\tplayer\n3\tSARA\tplayer\n")
        self.assertEqual(self.theirs(two, "3").read_bytes(), save(1))
        self.assertEqual((two.data/"Bird/players/3"/STATE).read_bytes(), b"state")
        self.assertEqual(self.theirs(two, "2").read_bytes(), save(2))
        self.assertEqual(self.folder("3", two), mine)
        self.person(("BACK UP NOW", row(4)), ("PROFILES", "ok"), ("BACK UP NOW", "back"))

    def test_a_fresh_card_gets_a_player_back(self):
        self.players(self.one, ("2", "SARA", "kid"), ("guest", "GUEST", "guest"))
        self.theirs(self.one, "2", save(1))
        self.theirs(self.one, "guest", save(2))
        self.ready()
        self.back_up()
        two = self.move_to("two")
        got = people.strangers(self.slot/"0/birdOS/players", [None])
        self.assertEqual(sorted(p.name for p, _ in got), ["GUEST", "SARA"])
        for name in ("SARA", "GUEST"):
            who = next(p for p, _ in got if p.name == name)
            self.assertIsNone(people.room_for(two.data, who))
            people.bring(two.data, who, spare.write_on_card)
        self.assertIn("START FRESH", people.room_for(two.data, who))
        self.assertEqual((two.data/"Bird/players/names").read_text(),
                         "1\tPLAYER 1\tplayer\n2\tSARA\tkid\nguest\tGUEST\tguest\n")
        self.back_up()                                      # a cut before the saves: this brings them
        self.assertEqual(self.theirs(two, "2").read_bytes(), save(1))
        self.assertEqual(self.theirs(two, "guest").read_bytes(), save(2))
        self.players(two, *((str(n), f"P{n}", "player") for n in range(2, 8)))
        self.assertIn("Seven", people.room_for(two.data, people.Person("", "X")))

    def test_a_question_says_whose_save_and_changes_only_theirs(self):
        self.players(self.one, ("2", "SARA", "player"))
        self.put(self.one, GAME, save(1))
        self.theirs(self.one, "2", save(2))
        self.ready()
        self.back_up()
        name = FILE.removeprefix("birdOS/")
        self.theirs(self.one, "2", save(3))
        (self.folder("2")/name).write_bytes(save(4))
        self.back_up(("WHICH SAVE IS RIGHT?", row(0)), ("SARA: Test Quest (USA)", row(1)))
        self.assertEqual(self.theirs(self.one, "2").read_bytes(), save(4))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        # What it replaced is Sara's too.
        self.person(("BACK UP NOW", row(2)), ("WHOSE SAVES?", row(0)), ("OLDER SAVES", "ok"), ("WHOSE SAVES?", row(1)),
                    ("OLDER SAVES", "back"), ("WHOSE SAVES?", "back"), ("BACK UP NOW", "back"))
        self.assertTrue(any((self.one.data/"Bird/players/2/sync/kept").rglob("*.srm")))
        self.assertFalse((self.one.data/"Bird/sync/kept").exists())

    def test_one_person_alone_leaves_no_trace_of_players(self):
        self.put(self.one, GAME, save(1))
        self.ready()
        self.back_up()
        self.assertFalse((self.one.data/"Bird/players").exists())
        self.assertFalse((self.slot/"0/birdOS/players").exists())

    def test_names_from_a_card_are_only_names(self):
        self.assertEqual(people.clean("A\tB\n../" + "x" * 40), "AB../" + "x" * 11)
        key = "0" * 16
        place = self.top/"names"/key
        place.mkdir(parents=True)
        (self.top/"names/..evil").mkdir()
        (place/"player.json").write_text('{"name": "\\n", "kind": "root"}')
        (person, _), = people.strangers(self.top/"names", [None])
        self.assertEqual((person.name, person.kind, person.key), ("PLAYER", "player", key))

    def test_without_the_card_a_game_changes_nothing(self):
        T.engine.write_state(self.home/"sign-in.json", {"token": True, "after": True, "card": "x"})
        self.put(self.one, GAME, save(1))
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/" + GAME), 0)
        (self.slot/"0").mkdir(parents=True)     # somebody's other card is only looked at
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/" + GAME), 0)
        self.assertEqual(list((self.slot/"0").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
