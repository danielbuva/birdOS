#!/usr/bin/env python3
"""Import battery saves from muOS, Knulli and ROCKNIX cards without replacing any."""
import contextlib
import fcntl
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROVISION = Path(__file__).resolve().parents[1]/"provision"
sys.path.insert(0, str(PROVISION))
import import_os_saves as ios

A, B, C, D = ("a"*64, "b"*64), ("c"*64, "d"*64), ("e"*64, "f"*64), ("1"*64, "2"*64)
GAMBATTE = "gambatte_p2"
MGBA = "mgba_p2"
SNES9X = "snes9x_p2"


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class Import(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        top = Path(temp.name)
        self.data, self.muos, self.knulli, self.rocknix = (top/n for n in ("data", "muos", "knulli", "rocknix"))
        put(self.data/"Bird/state/save-profile", b"bird-saves-v1\n")
        (self.data/"Saves").mkdir()
        (self.data/"States").mkdir()
        for rom in ("GBC/Pokemon Crystal.gbc", "GB/Tetris.gb", "GBC/Tetris.gbc", "GBA/Advance Wars.gba",
                    "GBA/RPG/Golden Sun.gba", "SNES/Chrono.sfc", "NDS/Mario.nds"):
            put(self.data/"ROMS"/rom, b"rom")
        put(self.data/"ROMS/GBA/Advance Wars.png", b"art")
        self.routes = top/"core-routes.tsv"
        self.routes.write_text("bird-core-routes\t1\tv0.1.0-alpha.1-iabd7fa4\n"
                               f"GB\tgambatte\tcore-gambatte\t{'9'*64}\t{A[0]}\t{A[1]}\n"
                               f"GBA\tmgba\tcore-mgba\t{'8'*64}\t{B[0]}\t{B[1]}\n"
                               f"GBC\tgambatte\tcore-gambatte\t{'9'*64}\t{A[0]}\t{A[1]}\n"
                               f"SNES\tsnes9x\tcore-snes9x\t{'7'*64}\t{C[0]}\t{C[1]}\n")
        m = self.muos/"MUOS/save"
        put(m/"file/Gambatte/Pokemon Crystal.srm", b"crystal")
        put(m/"file/Gambatte/Pokemon Crystal.rtc", b"clock")
        put(m/"file/Gambatte/Tetris.srm", b"tetris")
        put(m/"file/Gambatte/Missing.srm", b"gone")
        put(m/"file/gpSP/Advance Wars.srm", b"gpsp")
        put(m/"file/mGBA/Golden Sun.srm", b"sun")
        put(m/"file/mGBA/Empty.srm", b"")
        put(m/"state/mGBA/Golden Sun.state.auto", b"state")
        put(m/"state/mGBA/Golden Sun.state.auto.png", b"thumb")
        put(self.knulli/"system/batocera.conf", b"gba.core=mgba\n#snes.core=snes9x\n")
        put(self.knulli/"saves/gba/Advance Wars.srm", b"wars")
        put(self.knulli/"saves/gba/Advance Wars.state1", b"state")
        put(self.knulli/"saves/snes/Chrono.srm", b"chrono")
        put(self.knulli/"saves/psp/SAVEDATA/x.bin", b"psp")
        put(self.knulli/"saves/nds/Mario.srm", b"mario")
        put(self.knulli/"roms/gba/Advance Wars.gba", b"rom")
        put(self.rocknix/"roms/snes/Chrono.sfc", b"rom")
        put(self.rocknix/"roms/snes/Chrono.srm", b"chrono")
        put(self.rocknix/"roms/savestates/snes/Chrono.state", b"state")
        self.dest = lambda owner, title, name: self.data/"Saves"/owner/title/name

    def run_plan(self, *sources, **kw):
        routes = ios.read_routes(self.routes)
        pairs = [(s, ios.detect(s)) for s in sources]
        return ios.plan(self.data, pairs, routes, **kw)

    def statuses(self, report):
        return {(s, Path(i["source"]).name) for s, items in report.items.items() for i in items}

    def test_detects_each_system(self):
        self.assertEqual([ios.detect(p) for p in (self.muos, self.knulli, self.rocknix)],
                         ["muos", "knulli", "rocknix"])
        (self.rocknix/"saves").mkdir()
        (self.rocknix/"system").mkdir()
        self.assertRaises(ValueError, ios.detect, self.rocknix/"roms")

    def test_muos_preview_then_apply_then_rerun(self):
        before = tree(self.muos)
        report, imports = self.run_plan(self.muos)
        got = self.statuses(report)
        for row in (("import", "Pokemon Crystal.srm"), ("import", "Pokemon Crystal.rtc"),
                    ("import", "Golden Sun.srm"), ("ambiguous", "Tetris.srm"),
                    ("no-game", "Missing.srm"), ("review", "Advance Wars.srm"),
                    ("skipped", "Empty.srm")):
            self.assertIn(row, got)
        self.assertEqual(report.states, 1)
        self.assertFalse(any((self.data/"Saves").iterdir()), "preview wrote")
        done = ios.apply(self.data, imports, report)
        self.assertEqual(len(done), 3)
        self.assertEqual(self.dest(GAMBATTE, "GBC/Pokemon Crystal.gbc", "Pokemon Crystal.srm").read_bytes(),
                         b"crystal")
        self.assertEqual(self.dest(GAMBATTE, "GBC/Pokemon Crystal.gbc", "Pokemon Crystal.rtc").read_bytes(),
                         b"clock")
        self.assertEqual(self.dest(MGBA, "GBA/RPG/Golden Sun.gba", "Golden Sun.srm").read_bytes(), b"sun")
        self.assertEqual(tree(self.muos), before, "the old card changed")
        report, imports = self.run_plan(self.muos)
        self.assertEqual(imports, [])
        self.assertEqual(len(report.items["done"]), 3)

    def test_knulli_needs_the_core_it_used(self):
        report, imports = self.run_plan(self.knulli)
        got = self.statuses(report)
        self.assertIn(("import", "Advance Wars.srm"), got)
        self.assertIn(("review", "Chrono.srm"), got)
        self.assertIn(("skipped", "Mario.srm"), got)      # DraStic on birdOS
        self.assertEqual(report.states, 1)
        self.assertIn("x.bin", " ".join(report.other))
        report, imports = self.run_plan(self.knulli, source_cores={"snes": "snes9x"})
        self.assertIn(("import", "Chrono.srm"), self.statuses(report))
        report, _ = self.run_plan(self.knulli, source_cores={"snes": "bsnes"})
        self.assertIn("written by bsnes", report.items["review"][0]["reason"])

    def test_a_file_that_proves_itself(self):
        """The size of a cartridge's memory is read by every emulator. Anything else needs its name."""
        put(self.muos/"MUOS/save/file/gpSP/Advance Wars.srm", b"g" * 131072)
        report, imports = self.run_plan(self.muos)
        self.assertIn(("import", "Advance Wars.srm"), self.statuses(report))
        put(self.muos/"MUOS/save/file/mGBA/Advance Wars.srm", b"m" * 131072)
        report, imports = self.run_plan(self.muos)         # our own emulator's, and the other is named
        self.assertIn(self.muos/"MUOS/save/file/mGBA/Advance Wars.srm", [source for source, _, _ in imports])
        self.assertEqual([i["source"].split("/")[-2] for i in report.items["conflict"]], ["gpSP"])
        for size, want in ((8192, "import"), (8193, "review"), (8240, "review")):
            put(self.knulli/"saves/snes/Chrono.srm", b"s" * size)
            for config in (b"", b"snes.core=snes9x2010\n"):
                put(self.knulli/"system/batocera.conf", config)
                self.assertIn((want, "Chrono.srm"), self.statuses(self.run_plan(self.knulli)[0]))

        game, save = self.data/"game.md", self.data/"game.srm"
        head = b"\0" * 0x100 + b"SEGA".ljust(0xB0)
        for text, size, want in ((head + b"RA\xf8" + b"\0" * 99, 8192, True), (head + b"RA\xe8" + b"\0" * 99, 8192, False),
                                 (head + b"  \xf8" + b"\0" * 99, 8192, False), (head + b"RA", 8192, False),
                                 (b"", 8192, False), (head + b"RA\xf8" + b"\0" * 99, 65537, False)):
            put(game, text), put(save, b"m" * size)
            self.assertIs(ios.readable("MD", ".srm", save, game), want)
        put(save, b"MC" + b"\0" * 131070)
        self.assertTrue(ios.readable("PS", ".srm", save, game))
        put(save, b"\1C" + b"\0" * 131070)
        self.assertFalse(ios.readable("PS", ".srm", save, game) or ios.readable("GB", ".rtc", save, game)
                         or ios.readable("DC", ".srm", save, game))

    def test_per_game_core_wins(self):
        put(self.knulli/"system/batocera.conf", b'gba.core=mgba\ngba["Advance Wars.gba"].core=gpsp\n')
        report, imports = self.run_plan(self.knulli)
        self.assertEqual(imports, [])
        self.assertIn("written by gpsp", report.items["review"][0]["reason"])

    def test_rocknix_saves_beside_games(self):
        config = self.rocknix/"system.cfg"
        report, imports = self.run_plan(self.rocknix)
        self.assertIn(("review", "Chrono.srm"), self.statuses(report))
        config.write_text("snes.core=snes9x\n")
        report, imports = self.run_plan(self.rocknix, config=config)
        self.assertEqual([d for _, _, d in imports], [f"Saves/{SNES9X}/SNES/Chrono.sfc/Chrono.srm"])
        self.assertEqual(report.states, 1)
        self.assertEqual(report.other, [])

    def test_never_replaces_a_save(self):
        mine = self.dest(GAMBATTE, "GBC/Pokemon Crystal.gbc", "Pokemon Crystal.srm")
        put(mine, b"played on birdOS")
        older = self.dest(f"mgba_p1_{D[0]}_{D[1]}", "GBA/RPG/Golden Sun.gba", "Golden Sun.srm")
        put(older, b"older birdOS mgba")
        report, imports = self.run_plan(self.muos)
        got = self.statuses(report)
        self.assertIn(("conflict", "Pokemon Crystal.srm"), got)
        self.assertIn(("conflict", "Golden Sun.srm"), got)
        self.assertEqual([Path(d).name for _, _, d in imports], ["Pokemon Crystal.rtc"])
        ios.apply(self.data, imports, report)
        self.assertEqual(mine.read_bytes(), b"played on birdOS")
        self.assertEqual(older.read_bytes(), b"older birdOS mgba")
        legacy = self.data/"Saves/GBC/Pokemon Crystal.gbc/Pokemon Crystal.rtc"
        self.dest(GAMBATTE, "GBC/Pokemon Crystal.gbc", "Pokemon Crystal.rtc").unlink()
        put(legacy, b"legacy clock")
        report, imports = self.run_plan(self.muos)
        self.assertIn(("conflict", "Pokemon Crystal.rtc"), self.statuses(report))

    def test_a_save_made_here_with_another_emulator_counts(self):
        """Else the imported one would be in the way when its emulator takes the newer one over."""
        put(self.dest("gpsp_p2", "GBA/RPG/Golden Sun.gba", "Golden Sun.srm"), b"played with gpSP")
        report, imports = self.run_plan(self.muos)
        self.assertIn(("conflict", "Golden Sun.srm"), self.statuses(report))
        self.assertNotIn("Golden Sun.srm", [Path(d).name for _, _, d in imports])

    def test_a_game_only_looked_at_takes_the_save(self):
        """Opening a game once leaves a battery file of all 00 or FF."""
        mine = self.dest(GAMBATTE, "GBC/Pokemon Crystal.gbc", "Pokemon Crystal.srm")
        old = (self.muos/"MUOS/save/file/Gambatte/Pokemon Crystal.srm").read_bytes()
        for fill in (b"\xff"*32768, b"\0"*32768, b""):
            put(mine, fill)
            report, imports = self.run_plan(self.muos)
            self.assertIn("Pokemon Crystal.srm", [Path(d).name for _, _, d in imports])
            ios.apply(self.data, imports, report)
            self.assertEqual(mine.read_bytes(), old)
        put(mine, b"\xff"*32767 + b"1")
        report, _ = self.run_plan(self.muos)
        self.assertIn(("conflict", "Pokemon Crystal.srm"), self.statuses(report))

    def test_two_old_cards_disagree(self):
        put(self.muos/"MUOS/save/file/mGBA/Advance Wars.srm", b"other")
        report, imports = self.run_plan(self.muos, self.knulli)
        wars = [s for s, items in report.items.items() for i in items
                if Path(i["source"]).name == "Advance Wars.srm"]
        self.assertEqual(wars.count("conflict"), 2)
        self.assertNotIn("import", wars)
        put(self.muos/"MUOS/save/file/mGBA/Advance Wars.srm", b"wars")
        report, imports = self.run_plan(self.muos, self.knulli)
        self.assertEqual(sum(d.endswith("Advance Wars.srm") for _, _, d in imports), 1)

    def test_resumes_after_a_cut(self):
        report, imports = self.run_plan(self.muos)
        title = self.dest(GAMBATTE, "GBC/Pokemon Crystal.gbc", "x").parent
        def cut():
            raise InterruptedError
        self.assertRaises(InterruptedError, ios.apply, self.data, imports, report, cut)
        self.assertEqual(list(title.iterdir()), [], "a partial copy is visible as a save")
        # Power lost mid-copy leaves a scratch file beside the title, never in it.
        put(title.parent/".bird-import-lost", b"crys")
        report, imports = self.run_plan(self.muos)
        self.assertEqual(len(imports), 3)
        ios.apply(self.data, imports, report)
        self.assertEqual((title/"Pokemon Crystal.srm").read_bytes(), b"crystal")
        self.assertTrue((title.parent/".bird-import-lost").exists(), "scratch removed by prefix")

    def test_source_changes_mid_copy(self):
        report, imports = self.run_plan(self.muos)
        src = imports[0][0]
        done = ios.apply(self.data, imports, report, lambda: src.write_bytes(b"changed"))
        self.assertFalse(Path(self.data, imports[0][2]).exists())
        # Only that one is left, and the report says why.
        self.assertEqual(done, [dest for _, _, dest in imports[1:]])
        self.assertIn("changed during the import", report.items["conflict"][-1]["reason"])

    def test_save_appears_after_preview(self):
        report, imports = self.run_plan(self.muos)
        put(Path(self.data, imports[0][2]), b"new progress")
        done = ios.apply(self.data, imports, report)
        self.assertEqual(Path(self.data, imports[0][2]).read_bytes(), b"new progress")
        self.assertNotIn(imports[0][2], done)
        self.assertEqual(report.items["conflict"][-1]["dest"], imports[0][2])

    def test_other_writers_of_saves_wait(self):
        """On a handheld: a sync behind the menu waits, and we wait for the last game."""
        run = self.data.parent/"run"
        put(run/"unsaved-1/job", b"")
        report, imports = self.run_plan(self.muos)
        with patch.object(ios.time, "sleep"), patch.object(ios.time, "monotonic", side_effect=[0, 1, 40]):
            self.assertRaisesRegex(ValueError, "still saving", ios.apply, self.data, imports, report, run=run)
        self.assertFalse(Path(self.data, imports[0][2]).exists())
        (run/"unsaved-1/job").unlink()

        def held():
            with open(run/"save-adopt.lock") as lock:
                self.assertRaises(BlockingIOError, fcntl.flock, lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        self.assertEqual(len(ios.apply(self.data, imports, report, held, run)), len(imports))

    def test_refuses_without_space(self):
        report, imports = self.run_plan(self.muos)
        with patch.object(ios.shutil, "disk_usage", return_value=type("Usage", (), {"free": 10})()):
            self.assertRaises(ValueError, ios.apply, self.data, imports, report)
        self.assertFalse(any((self.data/"Saves").iterdir()))

    def test_accented_names_from_another_computer(self):
        put(self.data/"ROMS/GBC/Pok\u00e9mon Gold.gbc", b"rom")
        put(self.muos/"MUOS/save/file/Gambatte/Poke\u0301mon Gold.srm", b"gold")
        report, imports = self.run_plan(self.muos)
        ios.apply(self.data, imports, report)
        self.assertEqual(self.dest(GAMBATTE, "GBC/Pok\u00e9mon Gold.gbc", "Pok\u00e9mon Gold.srm").read_bytes(),
                         b"gold")

    def test_games_in_folders_of_other_names(self):
        put(self.data/"ROMS/snesna/Shelf/Zelda.sfc", b"rom")
        index = ios.load_index()
        self.assertEqual(ios.Library(self.data, index).games("SNES")["Zelda"], ["SNES/Shelf/Zelda.sfc"])
        self.assertEqual(ios.plain_title("SNES/.as/snesna/Shelf/Zelda.sfc"), "SNES/Shelf/Zelda.sfc")

    def test_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = ios.main([str(self.data), str(self.routes), str(self.muos), "--json"])
        self.assertEqual(status, 3)    # Tetris is ambiguous, gpSP needs a review
        result = json.loads(out.getvalue())
        self.assertEqual(len(result["items"]["import"]), 3)
        self.assertFalse(any((self.data/"Saves").iterdir()))
        with contextlib.redirect_stdout(io.StringIO()):
            ios.main([str(self.data), str(self.routes), str(self.muos), "--apply"])
        self.assertTrue(self.dest(MGBA, "GBA/RPG/Golden Sun.gba", "Golden Sun.srm").is_file())
        put(self.data/"Bird/state/save-profile", b"other\n")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ios.main([str(self.data), str(self.routes), str(self.muos)])


if __name__ == "__main__":
    unittest.main()
