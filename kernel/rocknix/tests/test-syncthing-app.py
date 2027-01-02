#!/usr/bin/env python3
"""The Syncthing app (apps/syncthing, tools/apps/sync/sync_things.py): the rules
on its folder, a file both devices changed, and the screens. The daemon is a
stand-in here; the real 2.2.0 was run between devices by hand (docs/SYNC.md)."""
import importlib.util
import json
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

    def test_each_game_has_its_own_destination(self):
        self.put(self.one, GAME, save(1))
        self.put(self.one, CLOCKED, save(2), b"clock")
        outside = self.data()/"elsewhere"
        outside.mkdir()
        self.files.mkdir()
        (self.files/"GBA").symlink_to(outside, target_is_directory=True)
        result = self.sync(self.one).run()
        self.assertEqual([(i.title, why) for i, why in result.failed], [(GAME, things.UNREAD_THERE)])
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual((self.files/"GB/Block Drop.rtc").read_bytes(), b"clock")
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))

    def test_only_a_regular_copy_can_be_chosen(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        other = self.data()/"elsewhere.srm"
        other.write_bytes(save(3))
        path = self.files/"GBA/Test Quest (USA).srm"
        path.unlink()
        path.symlink_to(other)
        result = self.sync(self.one).run()
        self.assertEqual([(i.title, why) for i, why in result.failed], [(GAME, things.UNREAD_THERE)])
        self.assertFalse(result.asked or result.sent or result.fetched)
        self.assertTrue(path.is_symlink())
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        self.assertEqual(other.read_bytes(), save(3))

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
    offers, folders, shown = [], {}, {}

    def __init__(self, path, key):
        self.key = key

    def alive(self):
        return True

    def settle(self, files, others=()):
        files.mkdir(exist_ok=True)
        assert set(self.folders) - {things.FOLDER} == set(others)

    def me(self):
        return "MYSELF0-REST"

    def nearby(self):
        return list(self.close_by)

    def asking(self):
        return dict(self.waiting)

    def add(self, device, name, share=True):
        self.known[device] = name
        if share:
            self.folders.setdefault(things.FOLDER, []).append(device)

    def offered(self):
        return [o for o in self.offers if o[2] in self.known and o[2] not in self.folders.get(o[0], ())]

    def take(self, folder, name, device, files, ignore):
        files.mkdir(parents=True, exist_ok=True)
        self.folders[folder] = [device]
        for rel, data in self.shown.get(folder, {}).items():
            if data is not None:
                (files/rel).parent.mkdir(parents=True, exist_ok=True)
                (files/rel).write_bytes(data)

    def join(self, folder, device):
        self.folders[folder].append(device)

    def drop(self, folder):
        del self.folders[folder]

    def mates(self):
        return {f: list(d) for f, d in self.folders.items()}

    def tree(self, folder):
        names = list(self.shown.get(folder, {}))
        return sorted({p.as_posix() for n in names for p in Path(n).parents if p.name}), names

    def devices(self):
        return dict(self.known)

    def connected(self):
        return self.there

    def remove(self, device):
        del self.known[device]
        for devices in self.folders.values():
            if device in devices:
                devices.remove(device)

    def bring(self, note, folders=(things.FOLDER,), patience=0):
        return [(f, d) for f in folders for d in self.folders.get(f, ()) if d in self.there]

    def shared(self, device, folder=things.FOLDER):
        return self.state, 0

    def pause(self, paused, folders=(things.FOLDER,)):
        self.told.append("pause")

    def pass_on(self, note, folders=(things.FOLDER,)):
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
        Api.offers, Api.folders, Api.shown = [], {}, {}
        # Work runs in a child, where a stand-in would forget what it was told.
        work = mock.patch.object(A.Syncthing, "work", lambda app, job, *first, title=None: job(lambda *a: None))
        work.start()
        self.addCleanup(work.stop)
        Api.there, Api.state, Api.whole = ["PC00000"], "valid", True

    def person(self, *answers):
        who = P.Person(self, *answers)
        app = A.Syncthing(who, self.home)
        try:
            app.main()
        finally:
            app.offline()
        self.assertEqual(who.answers, [])
        return who

    def signed(self):
        T.engine.write_state(self.home/"sign-in.json", {"token": True, "me": "MYSELF0-REST", "after": True})
        Api.known, Api.folders = {"PC00000": "desk"}, {things.FOLDER: ["PC00000"]}

    def test_add_and_first_sync(self):
        self.put(self.one, GAME, save(1))
        Api.waiting, Api.there = {"PC00000-REST": "desk"}, ["PC00000-REST"]
        self.person(("ADD A DEVICE", row(0)), ("SHOW MY CODE", row(0)), ("desk", "yes"), ("desk", row(0)), ("message", "ok"),
                    ("AFTER A GAME", "yes"), ("SENT", "back"), ("SYNC NOW", "back"))
        self.assertEqual((self.home/"files/GBA/Test Quest (USA).srm").read_bytes(), save(1))
        self.assertEqual((self.home/"key").stat().st_mode & 0o777, 0o600)
        self.assertTrue((self.home/"auto").exists())

    def test_words(self):
        self.signed()
        for change, words in (({"there": []}, "None of your devices"), ({"state": "notSharing"}, "hasn't taken the folder"),
                              ({"state": "paused"}, "busy")):
            with self.subTest(words):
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

    def pocket(self, **shown):
        """A handheld with muOS wants in."""
        Api.waiting, Api.there = {"POCKET0-REST": "Pocket"}, ["POCKET0-REST"]
        Api.offers = [("abcd-1234", "Saves", "POCKET0-REST")]
        Api.shown = {"abcd-1234": shown.get("files", {"file/mGBA/Test Quest (USA).srm": save(1), "file/Snes9x": None})}

    ADDING = (("ADD A DEVICE", row(0)), ("SHOW MY CODE", row(0)), ("Pocket", "yes"), ("GAMES ARE PLAYED ON IT", row(1)), ("message", "ok"),
              ("It shares \"Saves\". Do its games keep their saves there? Only save files are copied to this handheld.", "yes"))
    THEIRS = "with/" + T.engine.md5(b"abcd-1234")[:16]

    def test_a_device_with_another_system(self):
        self.pocket()
        self.person(*self.ADDING, ("AFTER A GAME", "yes"), ("RECEIVED", "back"), ("SYNC NOW", "back"))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        self.assertEqual(json.loads((self.home/"with/spaces.json").read_text()),
                         {"abcd-1234": {"device": "POCKET0-REST", "name": "Pocket", "layout": "core", "top": "file"}})
        self.assertFalse(list((self.home/"files").iterdir()))
        # After a game, and what can't go there is no reason to look again.
        self.put(self.one, GAME, save(2))
        self.assertEqual(S.in_background(A.Syncthing, "/storage/roms/" + GAME), 0)
        self.assertEqual((self.home/self.THEIRS/"files/file/mGBA/Test Quest (USA).srm").read_bytes(), save(2))
        app = A.Syncthing(None, self.home)
        self.assertFalse(app.worth(app.card(), GAME))
        self.put(self.one, CLOCKED, save(3, 5000), suffix=T.MGBA)
        self.put(self.one, GAME, save(4))
        self.assertTrue(app.worth(app.card(), GAME))
        # Its page, another layout, and good-bye.
        self.person(("SYNC NOW", row(1)), ("Pocket", row(0)), ("ITS SAVES", row(0)), ("HOW ARE SAVES KEPT ON POCKET?", "back"),
                    ("Pocket", row(0)), ("ITS SAVES", row(1)), ("Pocket", "yes"), ("ADD A DEVICE", "back"), ("SYNC NOW", "back"))
        self.assertFalse((self.home/self.THEIRS).exists())
        self.assertEqual((Api.known, Api.folders), ({}, {}))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(4))

    def test_a_layout_nobody_can_see_is_asked_once(self):
        self.pocket(files={"save/file": None, "save/state": None})
        Api.shown["abcd-1234"] = {"save/file/x.txt": None, "save/state/y.txt": None}
        self.put(self.one, GAME, save(1))
        self.person(*self.ADDING, ("HOW ARE SAVES KEPT ON POCKET?", row(1)), ("AFTER A GAME", "no"), ("SENT", "back"), ("SYNC NOW", "back"))
        self.assertEqual((self.home/self.THEIRS/"files/save/file/mGBA/Test Quest (USA).srm").read_bytes(), save(1))
        self.person(("SYNC NOW", row(0)), ("ALREADY THE SAME", "back"), ("SYNC NOW", "back"))

    def test_no_to_a_folder_is_kept(self):
        self.signed()
        Api.offers = [("abcd-1234", "Music", "PC00000")]
        page = "It shares \"Music\". Do its games keep their saves there? Only save files are copied to this handheld."
        self.person(("SYNC NOW", row(0)), (page, "no"), ("DONE", "back"), ("SYNC NOW", row(0)), ("DONE", "back"), ("SYNC NOW", "back"))
        self.assertNotIn("abcd-1234", Api.folders)

    def test_what_comes_from_one_goes_on_to_the_other(self):
        self.signed()
        self.pocket()
        Api.known["POCKET0-REST"], Api.there = "Pocket", ["PC00000", "POCKET0-REST"]
        self.person(("SYNC NOW", row(0)), (self.ADDING[-1][0], "yes"), ("RECEIVED", "back"), ("SYNC NOW", "back"))
        self.assertEqual((self.home/"files/GBA/Test Quest (USA).srm").read_bytes(), save(1))
        # A question belongs to the device that differs.
        self.put(self.one, GAME, save(2))
        (self.home/self.THEIRS/"files/file/mGBA/Test Quest (USA).srm").write_bytes(save(3))
        who = self.person(("SYNC NOW", row(0)), ("WHICH SAVE IS RIGHT?", row(0)), ("Test Quest (USA)", row(1)),
                          ("RECEIVED", "back"), ("SYNC NOW", "back"))
        self.assertTrue(any("POCKET, MGBA" in map(str, p) for p in who.pages))
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(3))
        self.assertIn(save(2), self.kept(self.one))


if __name__ == "__main__":
    unittest.main()
