#!/usr/bin/env python3
"""A folder of saves laid out by another system (tools/apps/sync/sync_layouts.py):
every layout read and written, what isn't certain left alone, and a power cut at
every write. The layouts and where they are written down: docs/SYNC.md."""
import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("engine_tests", HERE/"test-sync-engine.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
import sync_layouts as layouts  # noqa: E402
import sync_things as things  # noqa: E402

save, engine, INDEX = T.save, T.engine, T.INDEX
ADVANCE, BOY, COLOR, SUPER, STATION, DRIVE, MASTER, DS = GAMES = (
    "GBA/Test Quest (USA).gba", "GB/Block Drop.gb", "GBC/Dr. Color.gbc", "SNES/shelf/Star Road.sfc", "PS/Slow Car.chd",
    "MD/Fast Hedge.md", "MS/Small Hedge.sms", "NDS/Two Screens.nds")
MGBA = T.MGBA
# {layout: ({title: its save there}, a file that shows the layout)}
PLACES = {
    "core:": ({ADVANCE: "mGBA/Test Quest (USA).srm", BOY: "Gambatte/Block Drop.srm", SUPER: "Snes9x/Star Road.srm",
               STATION: "PCSX-ReARMed/Slow Car.srm", DRIVE: "Genesis Plus GX/Fast Hedge.srm"}, "Nestopia/Other.srm"),
    "core:file": ({ADVANCE: "file/mGBA/Test Quest (USA).srm", COLOR: "file/Gambatte/Dr. Color.srm"}, "file/Nestopia/Other.srm"),
    "core:CurrentProfile/saves": ({ADVANCE: "CurrentProfile/saves/mGBA/Test Quest (USA).srm"}, "CurrentProfile/saves/gpSP/Other.srm"),
    "console:": ({ADVANCE: "gba/Test Quest (USA).srm", BOY: "gb/Block Drop.srm", COLOR: "gbc/Dr. Color.srm",
                  SUPER: "snes/Star Road.srm", STATION: "psx/Slow Car.srm"}, "nes/Other.srm"),
    "both:": ({ADVANCE: "gba/mGBA/Test Quest (USA).srm", STATION: "psx/PCSX-ReARMed/Slow Car.srm"}, "nes/Nestopia/Other.srm"),
    "minui:": ({ADVANCE: "GBA/Test Quest (USA).gba.sav", BOY: "GB/Block Drop.gb.sav", COLOR: "GBC/Dr. Color.gbc.sav",
                SUPER: "SFC/Star Road.sfc.sav", STATION: "PS/Slow Car.chd.sav"}, "FC/Other.nes.sav"),
    "flat:": ({ADVANCE: "Test Quest (USA).srm", BOY: "Block Drop.srm", SUPER: "Star Road.srm"}, "Other.srm"),
}


def fitting(title, seed):
    """A save that every emulator of the console reads, by its size and start."""
    return b"MC" + save(seed, 131070) if title == STATION else save(seed)


class Theirs(T.Base):
    def setUp(self):
        super().setUp()
        self.one = self.card("one", GAMES)
        self.files, self.home = self.top/"theirs", self.top/"space"
        self.files.mkdir()
        self.home.mkdir()

    def there(self, rel, data=None):
        path = self.files/rel
        if data is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return path.read_bytes() if path.exists() else None

    def sync(self, layout=None, tree=(), games=(), card=None):
        kind, _, top = (layout or self.layout).partition(":")
        store = layouts.Theirs(self.files, "ME", "f", layouts.Layout(kind, top), "Pocket", self.home, tree, games)
        return engine.Sync(card or self.one, store, self.home)

    def run_(self, *args, titles=None, **more):
        result = self.sync(*args, **more).run(titles)
        self.assertEqual(result.failed, [])
        return len(result.sent), len(result.fetched), len(result.asked), result.same

    def left(self, *args, **more):
        return {i.title: i.note for i in self.sync(*args, **more).run().left}


class Layouts(Theirs):
    def test_every_layout_is_recognized(self):
        for layout, (places, other) in PLACES.items():
            with self.subTest(layout):
                files = [*places.values(), other]
                self.assertEqual(str(layouts.recognize(INDEX, files)), layout)
                self.assertEqual(str(layouts.recognize(INDEX, ["stray.srm", *files])), layout)
                self.assertEqual(str(layouts.recognize(INDEX, [other])), layout)

    def test_without_saves(self):
        """Empty folders named after emulators, or games, show it too."""
        self.assertEqual(str(layouts.recognize(INDEX, [], ["file", "file/mGBA", "file/Snes9x"])), "core:file")
        self.assertEqual(str(layouts.recognize(INDEX, [], ["roms"], ["roms/gba/Game.gba", "roms/snes/x/Game.sfc"])), "console:roms")
        self.assertIsNone(layouts.recognize(INDEX, []))
        self.assertIsNone(layouts.recognize(INDEX, [], ["state", "something"]))

    def test_two_ways_at_once_are_a_question(self):
        self.assertIsNone(layouts.recognize(INDEX, ["mGBA/a.srm", "gba/b.srm"]))
        self.assertEqual(str(layouts.recognize(INDEX, [f"mGBA/{n}.srm" for n in range(9)] + ["gba/b.srm"])), "core:")
        self.assertEqual(str(layouts.recognize(INDEX, ["pokemini/a.srm", "gba/b.srm"])), "console:")
        self.assertEqual(str(layouts.recognize(INDEX, ["gba/Dr. Mario.sav"])), "console:")

    def test_what_the_person_says_goes_to_the_place_that_looks_like_it(self):
        self.assertEqual(str(layouts.chosen("core", ["save", "save/file", "state"])), "core:save/file")
        self.assertEqual(str(layouts.chosen("core", [])), "core:")
        self.assertEqual(str(layouts.chosen("console", ["ROMs"])), "console:ROMs")

    def test_both_ways_in_every_layout(self):
        for layout, (places, other) in PLACES.items():
            with self.subTest(layout):
                for path in (self.files, self.home, self.one.data/"Saves"):
                    T.shutil.rmtree(path)
                    path.mkdir()
                self.one = self.card("one", GAMES)
                self.layout = layout
                self.there(other, save(99))
                for title, rel in places.items():
                    self.there(rel, fitting(title, 1))
                count = len(places)
                self.assertEqual(self.run_(), (0, count, 0, 0))
                for title in places:
                    self.assertEqual(self.path(self.one, title).read_bytes(), fitting(title, 1))
                    self.put(self.one, title, fitting(title, 2))
                self.assertEqual(self.run_(), (count, 0, 0, 0))
                for title, rel in places.items():
                    self.assertEqual(self.there(rel), fitting(title, 2))
                    self.there(rel, fitting(title, 3))
                self.assertEqual(self.run_(), (0, count, 0, 0))
                self.assertEqual(self.run_(), (0, 0, 0, count))
                # Both went on: the person's choice. Nothing else was made or lost there.
                self.put(self.one, ADVANCE, save(4))
                self.there(places[ADVANCE], save(5))
                sync = self.sync()
                item, = sync.run().asked
                self.assertTrue(item.there.device.startswith("Pocket"))
                sync.answer(item, True)
                self.assertEqual(self.there(places[ADVANCE]), save(4))
                self.assertIn(save(5), self.kept(self.one))
                self.assertEqual({p.relative_to(self.files).as_posix() for p in self.files.rglob("*") if p.is_file()},
                                 {*places.values(), other})
                self.assertEqual(self.there(other), save(99))

    def test_a_first_save_goes_where_it_is_looked_for(self):
        for layout, (places, other) in PLACES.items():
            with self.subTest(layout):
                for path in (self.files, self.home, self.one.data/"Saves"):
                    T.shutil.rmtree(path)
                    path.mkdir()
                self.one = self.card("one", GAMES)
                self.there(other, save(99))
                for title in places:
                    self.put(self.one, title, fitting(title, 1))
                self.assertEqual(self.run_(layout), (len(places), 0, 0, 0))
                for title, rel in places.items():
                    self.assertEqual(self.there(rel), fitting(title, 1), rel)
                self.assertEqual(self.run_(layout), (0, 0, 0, len(places)))

    def test_folders_keep_the_names_they_have_there(self):
        self.there("Game Boy Advance (GBA)/Other.gba.sav", save(9))
        self.put(self.one, ADVANCE, save(1))
        self.run_("minui:")
        self.assertEqual(self.there("Game Boy Advance (GBA)/Test Quest (USA).gba.sav"), save(1))
        self.there("PSX/Other.srm", b"x")
        self.put(self.one, STATION, fitting(STATION, 1))
        self.run_("console:", ["PSX"])
        self.assertEqual(self.there("PSX/Slow Car.srm"), fitting(STATION, 1))

    def test_beside_the_game(self):
        games = ["roms/gba/best/Test Quest (USA).gba", "roms/snes/Other.sfc", "roms/gb/a/Block Drop.gb", "roms/gb/b/Block Drop.gb"]
        for title in (ADVANCE, SUPER, BOY):
            self.put(self.one, title, save(1))
        left = self.left("console:roms", games=games)
        self.assertEqual(self.there("roms/gba/best/Test Quest (USA).srm"), save(1))
        self.assertIn("no game of this name", left[SUPER])
        self.assertIn("two games of this name", left[BOY])
        self.assertEqual(len(list(self.files.rglob("*.srm"))), 1)

    def test_a_color_game_in_the_other_folder(self):
        self.there("gb/Dr. Color.srm", save(1))
        self.assertEqual(self.run_("console:"), (0, 1, 0, 0))
        self.put(self.one, COLOR, save(2))
        self.assertEqual(self.run_("console:"), (1, 0, 0, 0))
        self.assertEqual(self.there("gb/Dr. Color.srm"), save(2))


class Unsure(Theirs):
    layout = "core:"

    def test_what_our_emulator_may_not_read_stays(self):
        """With a clock at its end, of another length, or of a console where every emulator has its own."""
        bad = {"mGBA/Block Drop.srm": save(1, 8192 + 48), "SwanStation/Slow Car.srm": save(2, 131072),
               "gpSP/Test Quest (USA).srm": save(3, 100000), "Genesis Plus GX/Small Hedge.srm": save(4, 5000),
               "PicoDrive/Fast Hedge.srm": save(5)}
        for rel, data in bad.items():
            self.there(rel, data)
        result = self.sync().run()
        # The emulators that this handheld has too get theirs. For the others the reason is shown.
        self.assertEqual({(i.title, i.suffix) for i in result.fetched},
                         {(BOY, MGBA), (DRIVE, ".picodrive.srm"), (MASTER, ".genesis_plus_gx.srm")})
        self.assertEqual({i.title for i in result.left}, {STATION, ADVANCE})
        self.assertTrue(all("Pocket" in i.note for i in result.left))
        for rel, data in bad.items():
            self.assertEqual(self.there(rel), data)
        # A save here doesn't go over it either.
        self.put(self.one, ADVANCE, save(6))
        self.assertIn(ADVANCE, self.left())
        self.assertEqual(self.there("gpSP/Test Quest (USA).srm"), bad["gpSP/Test Quest (USA).srm"])

    def test_ours_that_the_other_may_not_read_stays(self):
        self.there("gba/Other.srm", save(9))
        self.put(self.one, DRIVE, save(1))
        self.put(self.one, BOY, save(2, 8192 + 16))
        self.put(self.one, BOY, save(3), suffix=MGBA)
        notes = {(i.title, i.suffix): i.note for i in self.sync("console:").run().left}
        self.assertEqual(set(notes), {(DRIVE, ".srm"), (BOY, ".srm"), (BOY, MGBA)})
        self.assertTrue(all(notes.values()))
        self.assertEqual([p.name for p in self.files.rglob("*") if p.is_file()], ["Other.srm"])

    def test_another_emulator_of_the_same_game(self):
        """gpSP there, mGBA here: one save as long as it fits, and a question when a second appears."""
        self.there("gpSP/Test Quest (USA).srm", save(1))
        self.assertEqual(self.run_(), (0, 1, 0, 0))
        self.put(self.one, ADVANCE, save(2))
        self.assertEqual(self.run_(), (1, 0, 0, 0))
        self.assertEqual(self.there("gpSP/Test Quest (USA).srm"), save(2))
        for mine, core in ((True, "VBA-M"), (False, "gpSP"), (True, "mGBA"), (False, "VBA-M")):
            with self.subTest(mine=mine):
                before = self.path(self.one, ADVANCE).read_bytes()
                self.there(f"{core}/Test Quest (USA).srm", save(ord(core[0])))
                sync = self.sync()
                item, = sync.run().asked
                self.assertEqual(item.there.device, f"Pocket, {core}")
                sync.answer(item, mine)
                self.assertEqual(self.path(self.one, ADVANCE).read_bytes(), before if mine else save(ord(core[0])))
                self.assertEqual(self.there(f"{core}/Test Quest (USA).srm"), self.path(self.one, ADVANCE).read_bytes())
                self.assertIn(save(ord(core[0])) if mine else before, self.kept(self.one))
                self.assertEqual(self.run_(), (0, 0, 0, 1))
        # From now on it goes there, and the first one's stays as it was.
        self.put(self.one, ADVANCE, save(7))
        self.assertEqual(self.run_(), (1, 0, 0, 0))
        self.assertEqual((self.there("VBA-M/Test Quest (USA).srm"), self.there("gpSP/Test Quest (USA).srm")), (save(7), save(ord("g"))))

    def test_two_changed_there_are_two_questions(self):
        self.there("gpSP/Test Quest (USA).srm", save(1))
        self.there("VBA-M/Test Quest (USA).srm", save(1))
        self.assertEqual(self.run_(), (0, 1, 0, 0))
        self.there("gpSP/Test Quest (USA).srm", save(2))
        self.there("VBA-M/Test Quest (USA).srm", save(3))
        for _ in range(2):
            sync = self.sync()
            item, = sync.run().asked
            sync.answer(item, False)
        self.assertEqual({save(2), save(3)} - {*self.kept(self.one), self.path(self.one, ADVANCE).read_bytes()}, set())
        self.assertEqual(self.run_(), (0, 0, 0, 1))

    def test_two_different_from_the_start(self):
        self.there("gpSP/Test Quest (USA).srm", save(1))
        self.there("mGBA/Test Quest (USA).srm", save(2))
        sync = self.sync()
        item, = sync.run().asked
        self.assertEqual((item.there.device, item.here), ("Pocket, mGBA", None))
        sync.answer(item, False)
        self.assertEqual(self.path(self.one, ADVANCE).read_bytes(), save(2))
        self.assertEqual(self.there("gpSP/Test Quest (USA).srm"), save(1))
        self.assertEqual(self.run_(), (0, 0, 0, 1))

    def test_the_other_emulator_that_the_person_chose_here(self):
        """mGBA there. Here Gambatte plays it, until somebody has a save of mGBA here too."""
        self.there("mGBA/Block Drop.srm", save(1))
        self.assertEqual(self.run_(), (0, 1, 0, 0))
        self.assertEqual(self.path(self.one, BOY).read_bytes(), save(1))
        self.put(self.one, BOY, save(2), suffix=MGBA)
        self.put(self.one, BOY, save(3))
        sync = self.sync()
        result = sync.run()
        item, = result.asked
        self.assertEqual(item.suffix, MGBA)
        self.assertEqual([i.suffix for i in result.left], [".srm"])
        self.assertEqual(self.there("mGBA/Block Drop.srm"), save(1))
        sync.answer(item, True)
        self.assertEqual(self.there("mGBA/Block Drop.srm"), save(2))
        self.assertEqual(self.path(self.one, BOY).read_bytes(), save(3))

    def test_a_clock_only_goes_to_the_same_emulator(self):
        self.put(self.one, BOY, save(1), b"clock")
        self.there("Gambatte/Other.srm", save(9))
        self.run_()
        self.assertEqual(self.there("Gambatte/Block Drop.rtc"), b"clock")
        self.there("Gambatte/Block Drop.srm", save(2))
        self.there("Gambatte/Block Drop.rtc", b"later")
        self.run_()
        self.assertEqual(self.path(self.one, BOY).with_suffix(".rtc").read_bytes(), b"later")
        self.there("GB/Block Drop.gb.sav", save(3))
        self.there("GB/Block Drop.gb.rtc", b"theirs")
        T.shutil.rmtree(self.home)
        self.home.mkdir()
        sync = self.sync("minui:")
        item, = sync.run().asked
        sync.answer(item, False)
        self.assertEqual(self.path(self.one, BOY).with_suffix(".rtc").read_bytes(), b"later")
        self.put(self.one, BOY, save(4), b"ours")
        self.run_("minui:")
        self.assertEqual(self.there("GB/Block Drop.gb.rtc"), b"theirs")

    def test_a_file_too_large_for_a_save_is_not_written_over(self):
        rel, large = "mGBA/Test Quest (USA).srm", b"x"*(layouts.LIMIT + 1)
        self.there(rel, large)
        self.put(self.one, ADVANCE, save(1))
        self.assertIn(ADVANCE, self.left())
        self.assertEqual(self.there(rel), large)
        self.there(rel, b"")                    # an empty one is nobody's progress
        self.assertEqual(self.run_(), (1, 0, 0, 0))
        self.assertEqual(self.there(rel), save(1))

    def test_two_games_of_one_name(self):
        """Nobody can say whose the one file of an emulator is."""
        card = self.card("two", ["GBA/Same.gba", "GB/Same.gb", "GBA/a/Twice.gba", "GBA/b/Twice.gba"])
        self.put(card, "GBA/Same.gba", save(1))
        self.put(card, "GB/Same.gb", save(2), suffix=MGBA)
        self.put(card, "GBA/a/Twice.gba", save(3))
        self.there("mGBA/Same.srm", save(4))
        self.there("mGBA/Twice.srm", save(5))
        self.assertEqual(self.run_(card=card), (0, 0, 0, 0))
        self.assertEqual((self.there("mGBA/Same.srm"), self.there("mGBA/Twice.srm")), (save(4), save(5)))

    def test_ds(self):
        data = save(1, 65536) + bytes(106) + engine.FOOTER
        self.there("drastic/backup/Two Screens.dsv", data)
        self.there("mGBA/Other.srm", save(9))
        self.assertEqual(self.run_(), (0, 1, 0, 0))
        self.assertEqual((self.one.data/"ROMS/NDS/Two Screens.dsv").read_bytes(), data)
        new = save(2, 65536) + bytes(106) + engine.FOOTER
        (self.one.data/"ROMS/NDS/Two Screens.dsv").write_bytes(new)
        self.assertEqual(self.run_(), (1, 0, 0, 0))
        self.assertEqual(self.there("drastic/backup/Two Screens.dsv"), new)
        self.there("drastic/backup/Two Screens.dsv", save(3))
        self.assertIn("not a save of DraStic", self.left()[DS])

    def test_syncthings_other_version(self):
        self.there("GBA/Test Quest (USA).gba.sav", save(1))
        self.run_("minui:")
        self.there("GBA/Test Quest (USA).gba.sync-conflict-20260201-100000-ABCDEFG.sav", save(2))
        sync = self.sync("minui:")
        item, = sync.run().asked
        sync.answer(item, False)
        self.assertEqual(self.path(self.one, ADVANCE).read_bytes(), save(2))
        self.assertEqual([p.read_bytes() for p in (self.files/"GBA").iterdir()], [save(2)])
        self.assertEqual(self.run_("minui:"), (0, 0, 0, 1))

    def test_deleted_there(self):
        self.put(self.one, ADVANCE, save(1))
        self.there("mGBA/Other.srm", save(9))
        self.run_()
        (self.files/"mGBA/Test Quest (USA).srm").unlink()
        self.assertEqual(self.run_(), (0, 0, 0, 0))
        self.assertEqual(self.path(self.one, ADVANCE).read_bytes(), save(1))
        self.put(self.one, ADVANCE, save(2))
        self.assertEqual(self.run_(), (1, 0, 0, 0))

    def test_another_layout_starts_over(self):
        self.there("mGBA/Test Quest (USA).srm", save(1))
        self.run_()
        self.put(self.one, ADVANCE, save(2))
        self.there("gba/Test Quest (USA).srm", save(3))
        self.assertEqual(self.run_("console:"), (0, 0, 1, 0))

    def test_one_game_after_playing(self):
        for title in (ADVANCE, SUPER, DRIVE):
            self.put(self.one, title, save(1))
        self.there("gpSP/Other.srm", save(9))
        self.assertEqual(self.run_(titles=[ADVANCE]), (1, 0, 0, 0))
        self.assertIsNone(self.there("Snes9x/Star Road.srm"))

    def test_a_cut_at_every_write(self):
        """Both ways, until it gets through. No save is lost or half there."""
        for way in ("send", "fetch"):
            for steps in range(400):
                for path in (self.files, self.home, self.one.data/"Saves"):
                    T.shutil.rmtree(path)
                    path.mkdir()
                self.there("gpSP/Test Quest (USA).srm", save(1))
                self.run_()
                if way == "send":
                    self.put(self.one, ADVANCE, save(2))
                else:
                    self.there("gpSP/Test Quest (USA).srm", save(2))
                left = [steps]

                def cutting(real):
                    def call(*args, **more):
                        left[0] -= 1
                        if left[0] < 0:
                            raise T.Cut
                        return real(*args, **more)
                    return call
                with mock.patch.multiple(os, **{n: cutting(getattr(os, n)) for n in ("write", "replace", "rename", "fsync", "open", "unlink")}):
                    try:
                        self.sync().run()
                        done = True
                    except T.Cut:
                        done = False
                for data in (self.there("gpSP/Test Quest (USA).srm"), self.path(self.one, ADVANCE).read_bytes()):
                    self.assertIn(data, (save(1), save(2)))
                self.assertEqual(self.sync().run().asked, [], (way, steps))
                self.assertEqual(self.there("gpSP/Test Quest (USA).srm"), save(2))
                self.assertEqual(self.path(self.one, ADVANCE).read_bytes(), save(2))
                if done:
                    break
            self.assertTrue(done and steps > 5, (way, steps))


class TwoLikeThis(T.Base):
    """Two handhelds of ours whose folders of games have other names."""

    def test_names_of_folders_do_not_matter(self):
        one, two = self.card("one", ["GBA/Test Quest (USA).gba", "SNES/Star Road.sfc"]), self.card("two", [])
        for folder, name in (("Game Boy Advance", "Test Quest (USA).gba"), ("snesna", "Star Road.sfc"), ("sfc", "Moon Road.sfc")):
            (two.data/"ROMS"/folder).mkdir()
            (two.data/"ROMS"/folder/name).write_bytes(b"game")
        files = self.top/"files"

        def run(card):
            card = engine.Card(card.data, T.ROUTES, INDEX, card.home, card.run, more=T.MORE)
            r = engine.Sync(card, things.Mirror(files, card.data.name), card.home).run()
            return card, (len(r.sent), len(r.fetched), len(r.asked), r.same)
        self.assertEqual(two.find("SNES", "Star Road"), "SNES/Star Road.sfc")
        self.assertEqual(two.find("SNES", "Moon Road"), "SNES/Moon Road.sfc")
        self.put(one, "GBA/Test Quest (USA).gba", save(1))
        self.put(one, "SNES/Star Road.sfc", save(2))
        self.assertEqual(run(one)[1], (2, 0, 0, 0))
        two, got = run(two)
        self.assertEqual(got, (0, 2, 0, 0))
        self.assertEqual(self.path(two, "SNES/Star Road.sfc").read_bytes(), save(2))
        self.put(two, "GBA/Test Quest (USA).gba", save(3))
        self.assertEqual(run(two)[1], (1, 0, 0, 1))
        self.assertEqual(run(one)[1], (0, 1, 0, 1))
        # Not covered: one zipped Color game that lies in GB here and in GBC there. Each keeps its own save.
        for card, title in ((one, "GB/Color.zip"), (two, "GBC/Color.zip")):
            (card.data/"ROMS"/title).parent.mkdir()
            (card.data/"ROMS"/title).write_bytes(b"game")
            self.put(card, title, save(ord(title[2])))
        self.assertEqual((run(one)[1], run(two)[1], run(one)[1]), ((1, 0, 0, 2), (1, 0, 0, 2), (0, 0, 0, 3)))


del Theirs
if __name__ == "__main__":
    unittest.main()
