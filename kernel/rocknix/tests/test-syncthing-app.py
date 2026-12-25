#!/usr/bin/env python3
"""The Syncthing app (apps/syncthing, tools/apps/sync/sync_things.py): the rules
on its folder, a file both devices changed, and the screens. The daemon is a
stand-in here; the real 2.2.0 was run between devices by hand (docs/SYNC.md)."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location("screen_tests", HERE/"test-sync-screens.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
T, S = P.T, P.S
sys.path.insert(0, str(ROOT/"apps/syncthing"))
import syncthing_app as A  # noqa: E402
import sync_things as things  # noqa: E402

GAME, OTHER, CLOCKED, save, row = T.GAME, T.OTHER, T.CLOCKED, T.save, P.row
RIVAL = "Test Quest (USA).sync-conflict-20260201-100000-ABCDEFG.srm"


class Rules(T.Emulators, T.Base):
    def setUp(self):
        super().setUp()
        self.files = self.data()/"files"
        self.one, self.two = self.card("one"), self.card("two")

    def data(self):
        return self.card("lab").data

    def sync(self, card, files=None):
        return T.engine.Sync(card, things.Mirror(files or self.files, card.data.name), card.home)

    run_ = T.Server.run_

    def test_two_handhelds(self):
        self.assertEqual(self.run_(self.one), (0, 0, 0, 0))
        self.put(self.one, GAME, save(1))
        self.put(self.one, CLOCKED, save(2), b"clock")
        self.assertEqual(self.run_(self.one), (2, 0, 0, 0))
        self.assertEqual((self.files/"GB/Block Drop.rtc").read_bytes(), b"clock")
        self.assertEqual(self.run_(self.two), (0, 2, 0, 0))
        self.assertEqual(self.path(self.two, CLOCKED).with_suffix(".rtc").read_bytes(), b"clock")
        self.put(self.two, GAME, save(3))
        self.assertEqual(self.run_(self.two, [GAME]), (1, 0, 0, 0))
        self.assertEqual(self.run_(self.one), (0, 1, 0, 1))
        self.put(self.one, GAME, save(4))
        self.run_(self.one)
        self.put(self.two, GAME, save(5))
        item, = self.sync(self.two).run().asked
        self.sync(self.two).answer(item, True)
        self.assertEqual((self.files/"GBA/Test Quest (USA).srm").read_bytes(), save(5))
        self.assertIn(save(4), self.kept(self.two))
        self.assertFalse([p for p in self.files.rglob("*") if p.name.startswith(".")])

    def test_an_older_copy_from_another_device(self):
        for seed in (1, 2):
            self.put(self.one, GAME, save(seed))
            self.run_(self.one)
        (self.files/"GBA/Test Quest (USA).srm").write_bytes(save(1))
        self.assertEqual(self.run_(self.one), (0, 0, 1, 0))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(2))

    def test_the_other_version_is_shown_and_never_lost(self):
        """Syncthing chose by date. The person still gets to see both."""
        for mine in (True, False):
            with self.subTest(mine=mine):
                self.put(self.one, GAME, save(1))
                (self.files/"GBA").mkdir(parents=True, exist_ok=True)
                (self.files/"GBA/Test Quest (USA).srm").write_bytes(save(1))
                (self.files/"GBA"/RIVAL).write_bytes(save(2))
                sync = self.sync(self.one)
                item, = sync.run().asked
                self.assertEqual(sync.store.describe(item), "OTHER VERSION")
                sync.answer(item, mine)
                want = save(1 if mine else 2)
                self.assertEqual(self.path(self.one, GAME).read_bytes(), want)
                self.assertEqual([(p.name, p.read_bytes()) for p in (self.files/"GBA").iterdir()], [("Test Quest (USA).srm", want)])
                self.assertIn(save(2 if mine else 1), self.kept(self.one))
                self.assertEqual(self.run_(self.one), (0, 0, 0, 1))

    def test_the_other_version_of_another_emulator(self):
        """Syncthing puts its mark before the last dot, after our .mgba."""
        self.put(self.one, CLOCKED, save(1), suffix=T.MGBA)
        self.put(self.one, CLOCKED, save(3))
        self.run_(self.one)
        rival = self.files/"GB/Block Drop.mgba.sync-conflict-20260101-000000-ABCDEFG.srm"
        rival.write_bytes(save(2))
        sync = self.sync(self.one)
        item, = sync.run().asked
        self.assertEqual(item.suffix, T.MGBA)
        sync.answer(item, False)
        self.assertEqual(self.path(self.one, CLOCKED, T.MGBA).read_bytes(), save(2))
        self.assertEqual({p.name: p.read_bytes() for p in (self.files/"GB").iterdir()},
                         {"Block Drop.srm": save(3), "Block Drop.mgba.srm": save(2)})

    def test_a_version_we_have_is_no_question(self):
        self.put(self.one, GAME, save(1))
        (self.files/"GBA").mkdir(parents=True)
        (self.files/"GBA/Test Quest (USA).srm").write_bytes(save(1))
        (self.files/"GBA"/RIVAL).write_bytes(save(1))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 1))


class Api:
    """What the app says to the daemon, and what it hears."""
    told, known, waiting, close_by = [], {}, {}, []
    there, state, whole = ["PC00000"], "valid", True

    def __init__(self, path, key):
        self.key = key

    def alive(self):
        return True

    def settle(self, files):
        files.mkdir(exist_ok=True)

    def me(self):
        return "MYSELF0-REST"

    def nearby(self):
        return list(self.close_by)

    def asking(self):
        return dict(self.waiting)

    def add(self, device, name):
        self.known[device] = name

    def devices(self):
        return dict(self.known)

    def connected(self):
        return self.there

    def remove(self, device):
        del self.known[device]

    def bring(self, note):
        return self.there

    def shared(self, device):
        return self.state, 0

    def pause(self, paused):
        self.told.append("pause")

    def pass_on(self, note):
        self.told.append("pass on")
        return self.whole


class Screens(T.Base):
    def setUp(self):
        super().setUp()
        self.one = self.card("one")
        self.home = self.one.home
        (self.one.data/"Bird/state/saves-p2").touch()
        phone = self.one.data.parent/"bird-phone"
        phone.write_text(P.PHONE)
        phone.chmod(0o755)
        old = T.os.environ["HOME"]
        self.addCleanup(lambda: T.os.environ.update(HOME=old))
        T.os.environ["HOME"] = str(self.home)
        S.PHONE, S.DATA, S.RUN = str(phone), self.one.data, self.one.run
        S.ROUTES = (ROOT/"kernel/rocknix/stock-root/run-content.sh",)
        S.SHARED = self.top/"shared"
        real, things.Api = things.Api, Api
        self.addCleanup(setattr, things, "Api", real)
        Api.known, Api.waiting, Api.close_by = {}, {}, []
        Api.there, Api.state, Api.whole = ["PC00000"], "valid", True

    def person(self, *answers):
        who = P.Person(*answers)
        app = A.Syncthing(who, self.home)
        try:
            app.main()
        finally:
            app.offline()
        self.assertEqual(who.answers, [])
        return who

    def signed(self):
        T.engine.write_state(self.home/"sign-in.json", {"token": True, "me": "MYSELF0-REST", "after": True})

    def test_add_and_first_sync(self):
        self.put(self.one, GAME, save(1))
        Api.waiting = {"PC00000-REST": "desk"}
        self.person(("ADD A DEVICE", row(0)), ("SHOW MY CODE", row(0)), ("desk", "yes"), ("message", "ok"),
                    ("AFTER A GAME", "yes"), ("SENT", "back"), ("SYNC NOW", "back"))
        self.assertEqual((self.home/"files/GBA/Test Quest (USA).srm").read_bytes(), save(1))
        self.assertEqual((self.home/"key").stat().st_mode & 0o777, 0o600)
        self.assertTrue((self.home/"auto").exists())

    def test_words(self):
        self.signed()
        for change, words in (({"there": []}, "None of your devices"), ({"state": "notSharing"}, "hasn't taken the folder"),
                              ({"state": "paused"}, "busy")):
            with self.subTest(words):
                Api.known = {"PC00000": "desk"}
                Api.there, Api.state = change.get("there", ["PC00000"]), change.get("state", "valid")
                who = self.person(("SYNC NOW", row(0)), ("message", "ok"), ("SYNC NOW", "back"))
                self.assertIn(words, str(next(p for p in who.pages if p[0] == "message")[2]))
        Api.there, Api.state, Api.whole = ["PC00000"], "valid", False
        self.person(("SYNC NOW", row(0)), ("message", "ok"), ("DONE", "back"), ("SYNC NOW", "back"))

    def test_after_a_game_and_forgetting(self):
        self.signed()
        self.put(self.one, GAME, save(1))
        self.assertEqual(S.in_background(A.Syncthing, "/storage/roms/" + GAME), 0)
        self.assertEqual((self.home/"files/GBA/Test Quest (USA).srm").read_bytes(), save(1))
        self.person(("SYNC NOW", row(4)), ("FORGET ALL DEVICES", "yes"), ("ADD A DEVICE", "back"))
        self.assertFalse((self.home/"files").exists() or (self.home/"auto").exists())
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        self.assertIsNone(json.loads((self.home/"sign-in.json").read_text())["token"])


if __name__ == "__main__":
    unittest.main()
