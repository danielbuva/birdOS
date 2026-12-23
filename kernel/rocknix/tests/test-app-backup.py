#!/usr/bin/env python3
"""The Backup app (apps/backup, tools/apps/sync/sync_spare.py): what goes to the
card in the second slot, what comes back, damage, a full card, and the screens.
A folder stands in for the card; mounting is the kernel's."""
import importlib.util
import json
import os
from pathlib import Path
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
import sync_spare as spare  # noqa: E402

GAME, OTHER, CLOCKED, save, row = T.GAME, T.OTHER, T.CLOCKED, T.save, P.row
FILE = "birdOS/saves/GBA/Test Quest (USA).srm"
STATE = f"States/mgba_p2_s2/{GAME}/Test Quest (USA).state.auto"


class Rules(T.Base):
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
        self.state(self.one, STATE, b"new", 1.7e9 + 60)
        self.assertEqual(spare.back_up_states(self.one.data, self.sd, quiet), (1, 0))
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
        self.slot = self.top/"slot"
        self.mounted, self.locked = [], False
        for name, new in (("alone", lambda: None), ("partitions", lambda: ["sd"] if (self.slot/"0").exists() else []),
                          ("MOUNTS", self.slot), ("mount", lambda device, place: self.mounted.append(place) or True),
                          ("writable", lambda place: not self.locked), ("unmount", lambda place: self.mounted.remove(place))):
            patch = mock.patch.object(spare, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def person(self, *answers):
        who = P.Person(*answers)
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
        self.person(("BACK UP NOW", row(3)), ("SAVE STATES", "yes"), ("SAVE STATES", "ok"), ("BACK UP NOW", row(4)),
                    ("STOP BACKING UP", "yes"))
        self.assertEqual(state.read_bytes(), b"state two")
        self.assertIsNone(json.loads((self.home/"sign-in.json").read_text())["token"])
        self.assertEqual((self.slot/"0"/FILE).read_bytes(), save(2))
        self.assertEqual(self.mounted, [])

    def test_without_the_card_a_game_changes_nothing(self):
        T.engine.write_state(self.home/"sign-in.json", {"token": True, "after": True, "card": "x"})
        self.put(self.one, GAME, save(1))
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/" + GAME), 0)
        (self.slot/"0").mkdir(parents=True)     # somebody's other card is only looked at
        self.assertEqual(S.in_background(A.Backup, "/storage/roms/" + GAME), 0)
        self.assertEqual(list((self.slot/"0").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
