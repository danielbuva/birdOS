#!/usr/bin/env python3
"""Tests for the on-device library indexer and the runtime catalogue file."""

from __future__ import annotations

import errno
import importlib.util
import io
import json
import os
import random
import pathlib
import shutil
import subprocess
import re
import struct
import sys
import tempfile
import time
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[3]


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


INDEX = load("bird_library_index", ROOT / "bird-library-index.py")
CATALOG = INDEX.CATALOG

OLD = time.time() - 3600


def touch(path: pathlib.Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")


def age_tree(root: pathlib.Path) -> None:
    """Make every folder's mtime old enough for the indexer to trust."""

    for directory, _subdirectories, _files in os.walk(root):
        os.utime(directory, (OLD, OLD))


def run_index(*args: str) -> str:
    output = io.StringIO()
    with redirect_stdout(output):
        assert INDEX.main(list(args)) == 0
    return output.getvalue()


class IndexerTests(unittest.TestCase):
    def setUp(self) -> None:
        # A mounted disposable FAT/exFAT volume can run these same fixtures.
        # Never use the card root itself: only create/remove our unique temp dir.
        self.temporary = tempfile.TemporaryDirectory(dir=os.environ.get("BIRD_LIBRARY_TEST_PARENT"))
        self.card = pathlib.Path(self.temporary.name) / "card"
        self.catalog = self.card / "Bird" / "state" / "library.catalog"

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def summary(self, output: str) -> dict[str, str]:
        line = output.strip().splitlines()[-1]
        return dict(part.split("=", 1) for part in line.split() if "=" in part)

    def test_keep_what_was_read(self) -> None:
        self.card.mkdir()
        note = self.card / "marks"
        kept = self.card / "marks.damaged"
        before = b'{"line": [1],\r\n"torn":\xff'
        note.write_bytes(before)
        with patch.object(pathlib.Path, "read_bytes", side_effect=AssertionError("read a second time")):
            value, damaged = INDEX.read_record(note, bool)
        self.assertIsNone(value)
        self.assertEqual(INDEX.whole_rows(damaged), {"line": [1]})
        self.assertEqual(kept.read_bytes(), before)
        with patch.object(pathlib.Path, "lstat", side_effect=OSError(errno.EIO, "card")), self.assertRaises(OSError):
            INDEX.keep_damaged(note, b"other")
        self.assertEqual(kept.read_bytes(), before)
        with patch.object(os, "fsync", side_effect=OSError(errno.EIO, "card")), self.assertRaises(OSError):
            INDEX.keep_damaged(note, b"other")
        kept.unlink()
        kept.mkdir()
        with self.assertRaises(OSError):
            INDEX.keep_damaged(note, before)
        self.assertEqual(note.read_bytes(), before)

    def test_record_limit(self) -> None:
        self.card.mkdir()
        note = self.card / "marks"
        with note.open("wb") as stream:
            stream.truncate(INDEX.RECORD_LIMIT + 1)
        with self.assertRaises(OSError) as why:
            INDEX.read_record(note, bool)
        self.assertEqual(why.exception.errno, errno.EFBIG)
        self.assertFalse((self.card / "marks.damaged").exists())

    def export_catalog(self, name: str, paths) -> None:
        # The guest runner gets real catalogue bytes, not a regenerated host
        # model. The independent expected paths come from the fixture.
        if exported := os.environ.get("BIRD_LIBRARY_TEST_EXPORT"):
            folder = pathlib.Path(exported)
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.catalog, folder / f"{name}.catalog")
            (folder / f"{name}.paths").write_text(
                "".join(f"/storage/roms/{path.removeprefix('ROMS/')}\n" for path in sorted(paths)),
                encoding="utf-8")

    def measured_index(self, label: str) -> str:
        if not os.environ.get("BIRD_LIBRARY_TEST_EXPORT") or not sys.platform.startswith("linux"):
            return run_index(str(self.card))
        # Isolate each invocation so peak RSS is per scan, not the test
        # process's accumulated high-water mark. Linux VmHWM reports KiB
        # for the current executable, unlike getrusage's possible carryover
        # from the parent before exec. Timing excludes Python imports.
        proc = subprocess.run([sys.executable, "-B", "-c",
            "import runpy, sys, time; "
            "index = runpy.run_path(sys.argv[1]); start = time.monotonic_ns(); "
            "assert index['main']([sys.argv[2]]) == 0; "
            "elapsed = (time.monotonic_ns()-start)/1e6; "
            "peak = next(line.split()[1] for line in open('/proc/self/status') "
            "if line.startswith('VmHWM:')); "
            "print(f'INDEX_METRIC elapsed_ms={elapsed:.3f} peak_rss_kib={peak}')",
            str(ROOT / "bird-library-index.py"), str(self.card)],
            check=True, text=True, capture_output=True)
        output, metric = proc.stdout.rstrip().rsplit("\n", 1)
        self.assertTrue(metric.startswith("INDEX_METRIC "), metric)
        with (pathlib.Path(os.environ["BIRD_LIBRARY_TEST_EXPORT"]) /
              "bulk.measurements.txt").open("w" if label == "fresh" else "a", encoding="utf-8") as out:
            print(f"{label} {metric}", file=out)
        return output

    def test_matches_full_generator_scan(self) -> None:
        for name in (
            "ROMS/SNES/Zelda (USA).sfc",
            "ROMS/SNES/sub/Deep.smc",
            "ROMS/SNES/imgs/Zelda.png",
            "ROMS/SNES/.hidden.sfc",
            "ROMS/GBA/Pokémon.gba",
            "ROMS/Ports/Game.sh",
            "ROMS/Ports/Game/helper.sh",
            "MEDIA/LISTEN/Album/Song.mp3",
            "MEDIA/LISTEN/Loose.flac",
            "MEDIA/READ/Book.epub",
        ):
            touch(self.card / name)
        run_index("--no-normalize", str(self.card))
        systems = CATALOG.discover(self.card / "ROMS", None)
        media = CATALOG.discover_media(self.card / "MEDIA")
        self.assertEqual(self.catalog.read_bytes(), CATALOG.render_binary(systems, media))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertEqual(inventory, CATALOG.render_inventory(systems, media))
        self.assertNotIn("helper.sh", inventory)
        self.assertNotIn("Zelda.png", inventory)

    def second_card(self, top: pathlib.Path) -> str:
        """What bird-second-card.py writes once it has attached a card."""
        facts = self.card.parent / "second-card.json"
        facts.write_text(json.dumps({"id": "one", "roots": [
            [f.root, f.directory, f.label, str(f.path), f.extensions]
            for f in INDEX.find_libraries(top)]}))
        return f"--second={facts}"

    def said(self) -> str:
        return (self.card.parent / "second-card.txt").read_text().strip()

    def test_folder_names_of_other_systems(self) -> None:
        for name, directory in {
            "sfc": "SNES", "SNES": "SNES", "gb": "GB", "Game Boy (GB)": "GB", "Game Boy Color (GBC)": "GBC",
            "Super Nintendo Entertainment System (SFC)": "SNES", "Sega Genesis (MD)": "MD",
            "Nintendo - Game Boy Advance": "GBA", "Nintendo 64": "N64", "psx": "PS", "PlayStation": "PS",
            "tg16": "PCE", "MDCD": "SEGACD", "megadrive": "MD", "pok\u00e9mon mini": "POKEMINI",
            "poke\u0301mon mini": "POKEMINI", "arcade": None, "saves": None, "Photos": None, "3do": "3DO",
            "jaguar": None,
        }.items():
            self.assertEqual(INDEX.system_for(name), directory, name)

    def test_second_card_as_another_system_left_it(self) -> None:
        other = self.card.parent / "other"
        for name in ("Roms/SFC/Zelda.sfc", "Roms/SFC/hacks/Zelda.sfc", "Roms/ports/Run me.sh", "Roms/arcade/pacman.zip",
                     "Roms/gb/._Tetris.gb", "Loose.gba", "music/Album/song.mp3", "DCIM/holiday.jpg",
                     "BIOS/gba_bios.bin", "Roms/SFC/media/cover.png"):
            touch(other / name)
        before = sorted(other.rglob("*"))
        found = {(f.directory, f.label) for f in INDEX.find_libraries(other)}
        self.assertLessEqual({("SNES", "sfc"), ("GB", "gb"), ("FBNEO", "arcade"), ("GBA", "files"),
                              ("LISTEN", "music")}, found)
        self.assertNotIn("Ports", {directory for directory, _ in found})
        touch(self.card / "ROMS/SNES/A.sfc")
        second = self.second_card(other)
        run_index(second, str(self.card))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        for path in ("SNES/.sd2/sfc/Zelda.sfc", "SNES/.sd2/sfc/hacks/Zelda.sfc", "SNES/A.sfc", "FBNEO/.sd2/arcade/pacman.zip",
                     "GBA/.sd2/files/Loose.gba", "LISTEN/.sd2/music/Album/song.mp3"):
            self.assertIn(path, inventory)
        for path in ("Run me", "Tetris", "cover", "bios"):
            self.assertNotIn(path, inventory)
        self.assertEqual(sorted(other.rglob("*")), before)
        self.assertEqual(self.said(), "files 5")

        # Nothing new: nothing is written.
        age_tree(self.card)
        run_index(second, str(self.card))
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt model")):
            (self.card.parent / "second-card.txt").unlink()     # the next start, the same card
            run_index(second, str(self.card))
            self.assertEqual(self.said(), "files 5")
        # A new file is found although its folder's time didn't move.
        when = (other / "Roms/SFC").stat()
        touch(other / "Roms/SFC/New.sfc")
        os.utime(other / "Roms/SFC", ns=(when.st_atime_ns, when.st_mtime_ns))
        run_index(second, str(self.card))
        self.assertIn(b"New.sfc", self.catalog.read_bytes())
        # A card nothing can be read from says so, with and without old rows.
        facts = self.card.parent / "junk.json"
        facts.write_text('{"id": "two", "readable": false, "roots": []}')
        for _ in range(2):
            run_index(f"--second={facts}", str(self.card))
            self.assertIn("only exFAT", (self.card / "Bird/library/report.txt").read_text())
        # Without the card its rows are gone, the favourite stays.
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.write_text("/storage/roms/SNES/.sd2/sfc/Zelda.sfc\n")
        run_index("--second=/nowhere", str(self.card))
        self.assertNotIn(b".sd2", self.catalog.read_bytes())
        self.assertIn(b"A.sfc", self.catalog.read_bytes())
        self.assertEqual(favorites.read_text(), "/storage/roms/SNES/.sd2/sfc/Zelda.sfc\n")

    def test_save_names_on_an_incomplete_first_scan(self) -> None:
        for sub, text in (("A", b"one"), ("B", b"two")):
            game = self.card / "ROMS/NDS" / sub / "Pair.nds"
            touch(game)
            game.write_bytes(text)
        missing = self.card / "ROMS/GBA"
        missing.mkdir()
        notes = self.card / "Bird/library/same-name/NDS"
        touch(notes / "Earlier.dsv")
        listing = INDEX.list_dir

        def except_one(directory):
            if directory == missing:
                raise OSError(errno.EIO, "card")
            return listing(directory)

        with patch.object(INDEX, "list_dir", except_one):
            self.assertIn("can't read ROMS/GBA", run_index(str(self.card)))
        self.assertTrue((notes / "Earlier.dsv").exists())
        self.assertEqual(self.catalog.read_bytes().count(b"/Pair.nds"), 2)
        marker = notes / "Pair.dsv"
        places = "NDS/A/Pair.nds\nNDS/B/Pair.nds\n"
        self.assertEqual(marker.read_text(), places)
        marker.write_text("NDS/C/Pair.nds\n")
        with patch.object(INDEX, "list_dir", except_one):
            run_index("--force", str(self.card))
        self.assertEqual(marker.read_text(), places + "NDS/C/Pair.nds\n")
        marker.unlink()
        with patch.object(INDEX, "fingerprint", side_effect=OSError(errno.EIO, "card")):
            run_index(str(self.card))
        self.assertEqual(marker.read_text(), places)
        run_index(str(self.card))
        self.assertFalse((notes / "Earlier.dsv").exists())

    def test_ds_games_of_one_name(self) -> None:
        """Their saves would be one file, so the start is told (bird-owner.h)."""
        names = self.card / "Bird/library/same-name/NDS"
        def listed():
            return sorted(p.name for p in names.iterdir()) if names.is_dir() else []
        for name, content in (("A/Pair.nds", b"one"), ("Alone.nds", b"x"), ("Twice.nds", b"same"), ("B/Twice.nds", b"same")):
            touch(self.card / "ROMS/NDS" / name)
            (self.card / "ROMS/NDS" / name).write_bytes(content)
        run_index(str(self.card))
        self.assertEqual(listed(), [])
        touch(self.card / "ROMS/NDS/B/pair.nds")
        (self.card / "ROMS/NDS/B/pair.nds").write_bytes(b"two")
        # Some cards and hosts have one directory entry for both spellings.
        folded = (self.card / "ROMS/NDS/A/pair.nds").exists()
        def check_both():
            self.assertEqual(listed(), ["Pair.dsv"] if folded else ["Pair.dsv", "pair.dsv"])
            self.assertEqual((names / "Pair.dsv").read_bytes(), (names / "pair.dsv").read_bytes())
        run_index(str(self.card))
        check_both()
        # Where they lie tells a new version of one from another game.
        self.assertEqual((names / "Pair.dsv").read_text(), "NDS/A/Pair.nds\nNDS/B/pair.nds\n")
        (self.card / "ROMS/NDS/A").rename(self.card / "ROMS/NDS/C")
        run_index(str(self.card))
        self.assertEqual((names / "Pair.dsv").read_text(), "NDS/B/pair.nds\nNDS/C/Pair.nds\n")
        # Two copies may share only after both were read. Try again
        # even with no names changed once the card can read them.
        with patch.object(INDEX, "fingerprint", side_effect=OSError(5, "I/O")):
            touch(self.card / "ROMS/NDS/More.nds")
            run_index(str(self.card))
        self.assertIn("Twice.dsv", listed())
        run_index(str(self.card))
        check_both()
        # An index from before it knew this looks once more, with no folder changed.
        state = self.card / "Bird/library/index-state.json"
        if not state.exists():
            state = next(p for p in (self.card / "Bird/library").glob("*.json") if "same_names" in p.read_text())
        for name in listed():
            (names / name).unlink()
        run_index(str(self.card))
        self.assertEqual(listed(), [])
        facts = json.loads(state.read_text())
        del facts["same_names"]
        state.write_text(json.dumps(facts))
        run_index(str(self.card))
        check_both()
        (self.card / "ROMS/NDS/B/pair.nds").unlink()
        run_index(str(self.card))
        self.assertEqual(listed(), [])
        # In a folder that keeps its own name, too. One left out of the menu is no other game.
        for name, content in (("ds/D/Pair.nds", b"three"), ("ds/Alone.nds", b"not x")):
            touch(self.card / "ROMS" / name)
            (self.card / "ROMS" / name).write_bytes(content)
        run_index(str(self.card))
        self.assertEqual(listed(), ["Pair.dsv"])
        self.assertEqual((names / "Pair.dsv").read_text(), "NDS/C/Pair.nds\nds/D/Pair.nds\n")

    def test_first_file_of_a_disc_list(self) -> None:
        """As the emulators and bird-owner.h read it."""
        folder = self.card / "discs"
        for name in ("One.bin", "Two Three.bin", "sub/x.adf", "List.img"):
            touch(folder / name)
        for name, text, want in (
            ("a.cue", b'TITLE "One.bin"\r\nFILE "Two Three.bin" BINARY\r\n', "Two Three.bin"),
            ("a.cue", b"\xef\xbb\xbffile One.bin BINARY", "One.bin"),
            ("a.m3u", b"\xef\xbb\xbf#EXTM3U\r\n\r\nsub\\x.adf|Disk 1\r\nOne.bin\r\n", "sub/x.adf"),
            ("List.cue", b'FILE "gone.bin" BINARY', "List.img"),
            ("a.cue", b'TITLE "One.bin"', None), ("a.sfc", b'FILE "One.bin"', None),
        ):
            found = INDEX.named_file(folder / name, text)
            self.assertEqual(found and str(found.relative_to(folder)), want, (name, text))

    def test_card_samples_read_each_offset_once(self) -> None:
        """Keep all eight pieces, even when several start at the same byte."""
        folder = self.card / "discs"
        folder.mkdir(parents=True)
        game = folder / "Part.bin"
        reads = []

        def counted(path, *args, **kwargs):
            file = open(path, *args, **kwargs)
            read = file.read

            def sample(length):
                reads.append((path, file.tell()))
                return read(length)

            file.read = sample
            return file

        def reference(data):
            span = max(0, len(data) - 4096)
            offsets = [span * i // 7 for i in range(8)]
            return struct.pack("<Q", len(data)) + b"".join(data[i:i + 4096] for i in offsets)

        with patch.object(INDEX, "open", counted, create=True):
            for size in (0, 1, 4095, 4096, 4097, 4102, 4103, 9000, 72119):
                data = (bytes(range(251)) * (size // 251 + 1))[:size]
                game.write_bytes(data)
                reads.clear()
                self.assertEqual(INDEX.fingerprint(game), reference(data))
                self.assertEqual(len(reads), min(8, max(1, size - 4095)))
                self.assertEqual(len(reads), len(set(reads)))

            files = [(folder / "Set.m3u", b"Disc.cue\n"),
                     (folder / "Disc.cue", b'FILE "Part.bin" BINARY\n'), (game, b"part")]
            for path, data in files:
                path.write_bytes(data)
            reads.clear()
            tracks = []
            self.assertEqual(INDEX.fingerprint(files[0][0], tracks=tracks),
                             b"".join(reference(data) for _, data in files))
            self.assertEqual(reads, [(path, 0) for path, _ in files])
            self.assertEqual([path for path, _ in tracks], [path for path, _ in files[1:]])

    def test_game_on_both_cards(self) -> None:
        other = self.card.parent / "other"
        def game(path: pathlib.Path, content: bytes) -> None:
            touch(path)
            path.write_bytes(content)
        game(self.card / "ROMS/SNES/Same.sfc", b"s" * 9000)
        game(other / "roms/snes/same.sfc", b"s" * 9000)
        game(self.card / "ROMS/SNES/Hack.sfc", b"1" * 9000)
        game(other / "roms/snes/Hack.sfc", b"2" * 9000)
        game(self.card / "ROMS/NDS/Mario.nds", b"1" * 9000)
        game(other / "roms/nds/deep/Mario.nds", b"2" * 9000)
        for top, disc in (self.card / "ROMS/PS", b"1"), (other / "roms/psx", b"2"):
            game(top / "Disc.cue", b'FILE "Track.bin" BINARY\n')
            game(top / "Track.bin", disc)
        game(other / "roms/snes/x/Twice.sfc", b"1")
        game(other / "roms/sfc/x/Twice.sfc", b"2")
        second = self.second_card(other)
        run_index(second, str(self.card))
        catalog = self.catalog.read_bytes()
        self.assertIn(b"SNES/Same.sfc", catalog)
        self.assertNotIn(b"same.sfc", catalog)
        self.assertIn(b"HACK (CARD 2)", catalog)
        self.assertIn(b"DISC (CARD 2)", catalog)
        self.assertNotIn(b"NDS/.sd2", catalog)
        self.assertEqual(catalog.count(b"Twice.sfc"), 1)
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("another game on the first card has its name", report)
        self.assertIn("this card has it twice", report)
        self.assertEqual(self.said(), f"some {catalog.count(b'.sd2/')}")
        # Which one is the same game is not worked out again.
        touch(other / "roms/snes/More.sfc")
        with patch.object(INDEX, "fingerprint", side_effect=AssertionError("compared again")):
            run_index(second, str(self.card))
        self.assertIn(b"More.sfc", self.catalog.read_bytes())
        shutil.rmtree(other)
        game(other / "roms/snes/same.sfc", b"s" * 9000)
        run_index(self.second_card(other), str(self.card))
        self.assertEqual(self.said(), "same")

    def test_second_card_can_match_any_first_card_copy_by_name(self) -> None:
        other = self.card.parent / "other"
        games = [self.card / f"ROMS/OPENBOR/Set{i:02}/Signal.pak" for i in range(12)]
        copy = other / "OPENBOR/Extra/Signal.pak"
        for i, game in enumerate(games):
            touch(game)
            game.write_bytes(bytes([i]))
        touch(copy)
        copy.write_bytes(games[6].read_bytes())
        age_tree(self.card)
        args = self.second_card(other), str(self.card)
        run_index(*args)
        self.assertEqual(self.said(), "same")
        catalog = self.catalog.read_bytes()
        self.assertEqual(catalog.count(b"/Signal.pak"), len(games))
        self.assertNotIn(b".sd2/", catalog)
        stat = os.stat
        checked = []

        def unreadable(path, *args, **kwargs):
            if path in (games[0], games[-1]):
                raise OSError(errno.EIO, "read")
            if str(path).endswith(".pak"):
                checked.append(path)
            return stat(path, *args, **kwargs)

        # A positive match is enough even if another copy cannot be read.
        with patch.object(os, "stat", unreadable):
            run_index("--force", *args)
        self.assertEqual(self.said(), "same")
        checked.clear()
        with patch.object(os, "stat", unreadable), \
             patch.object(INDEX, "fingerprint", side_effect=AssertionError("sampled again")):
            run_index(*args)
        self.assertCountEqual(checked, [games[6], copy])
        games[6].write_bytes(b"x")
        os.utime(games[6], (OLD, OLD))
        with patch.object(os, "stat", unreadable):
            run_index(*args)
        self.assertIn("can't be read", (self.card / "Bird/library/report.txt").read_text())
        run_index(*args)
        self.assertEqual(self.said(), "some 0")
        self.assertIn("another game on the first card", (self.card / "Bird/library/report.txt").read_text())
        self.assertEqual(self.catalog.read_bytes(), catalog)
        # A newly added folder can supply the matching copy too.
        new = games[0].parent.parent / "More/Signal.pak"
        touch(new)
        new.write_bytes(copy.read_bytes())
        run_index(*args)
        self.assertEqual(self.said(), "same")
        # Several copies on each card should not compare every possible pair.
        for i in range(12):
            extra = other / f"OPENBOR/More{i}/Signal.pak"
            touch(extra)
            extra.write_bytes(b"y")
        with patch.object(INDEX, "fingerprint", wraps=INDEX.fingerprint) as read:
            run_index("--force", *args)
        self.assertGreater(read.call_count, 0)
        self.assertLessEqual(read.call_count, len(games) + 2)
        self.assertIn("this card has it twice", (self.card / "Bird/library/report.txt").read_text())

    def test_card_overlap_rechecks_a_cached_single_copy(self) -> None:
        other = self.card.parent / "other"
        for path, data in ((self.card / "ROMS/OPENBOR/A/Signal.pak", b"a"),
                           (self.card / "ROMS/OPENBOR/B/Signal.pak", b"b"),
                           (other / "OpenBOR/Signal.pak", b"b")):
            touch(path)
            path.write_bytes(data)
            os.utime(path, (OLD, OLD))
        age_tree(self.card)
        args = self.second_card(other), str(self.card)
        run_index(*args)
        cache = self.card / "Bird/library/index-state.json"
        state = json.loads(cache.read_text())
        before = state["second"]
        key, = before["compared"]
        # An older scan checked A alone and missed the match in B.
        pair = before["compared"][key]
        pair[0][0][0] = "OPENBOR/A/Signal.pak"
        pair[2] = False
        state["second"] = dict(id=before["id"], dirs=before["dirs"], said="some 0",
                               unlisted=["Signal.pak"], compared={key: pair}, track_marks=True)
        cache.write_text(json.dumps(state))
        run_index(*args)
        self.assertEqual(self.said(), "same")
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt twice")):
            run_index(*args)

    def test_card_overlap_tracks_changed_files_without_folder_changes(self) -> None:
        other = self.card.parent / "other"
        first = self.card / "ROMS"
        pairs = []
        for system in ("SNES", "GBA"):
            left = first / system / "Set/Twin.zip"
            right = other / system / "Set/twin.zip"
            for game in (left, right):
                touch(game)
                game.write_bytes(b"left")
                os.utime(game, (OLD, OLD))
            pairs.append((left, right))
        for i in range(120):
            touch(first / f"GBA/Set/Only {i}.gba")
        age_tree(first)
        age_tree(other)
        second = self.second_card(other)
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "same")
        original = self.catalog.read_bytes()

        # Rechecking the same card reads no game and checks only the pairs.
        checked = []
        stat = os.stat

        def counted(path, *args, **kwargs):
            if str(path).endswith((".zip", ".gba")):
                checked.append(pathlib.Path(path))
            return stat(path, *args, **kwargs)

        with patch.object(os, "stat", counted), \
             patch.object(INDEX, "fingerprint", side_effect=AssertionError("repeated sample")), \
             patch.object(CATALOG, "write_atomic", side_effect=AssertionError("repeated write")):
            run_index(second, str(self.card))
        self.assertCountEqual(checked, [file for pair in pairs for file in pair])

        # GBA comes first in the catalog. Discovering a change in SNES
        # should not check both GBA games a second time on the rebuild.
        checked.clear()
        left, right = pairs[0]
        right.write_bytes(b"next")
        os.utime(right, (OLD + 20,) * 2)
        self.assertEqual(right.parent.stat().st_mtime_ns, left.parent.stat().st_mtime_ns)
        with patch.object(os, "stat", counted), \
             patch.object(INDEX, "fingerprint", wraps=INDEX.fingerprint) as read:
            run_index(second, str(self.card))
        self.assertEqual(self.said(), "files 1")
        self.assertCountEqual([path for path in checked if path not in (left, right)], pairs[1])
        self.assertLessEqual(len(checked), 6)
        self.assertCountEqual([call.args[0] for call in read.call_args_list], [left, right])
        self.assertIn(b"SNES/.sd2/", self.catalog.read_bytes())
        self.assertNotIn(b"GBA/.sd2/", self.catalog.read_bytes())

        left.write_bytes(b"next")
        os.utime(left, (OLD + 40,) * 2)
        run_index(second, str(self.card))
        self.assertEqual(self.catalog.read_bytes(), original)
        self.assertEqual(self.said(), "same")

    def test_card_overlap_replaces_old_or_invalid_comparisons(self) -> None:
        other = self.card.parent / "other"
        game = other / "GBA/Item.gba"
        touch(game)
        touch(self.card / "ROMS/GBA/Item.gba")
        age_tree(self.card)
        second = self.second_card(other)
        run_index(second, str(self.card))
        cache = self.card / "Bird/library/index-state.json"
        original = json.loads(cache.read_text())
        pairs = original["second"]["compared"]
        key, = pairs
        self.assertNotIn(str(self.card.parent), json.dumps(pairs))
        outside = self.card / "outside"
        stat = os.stat

        def guarded(path, *args, **kwargs):
            if str(path).endswith("outside"):
                self.fail("used an untrusted path from the cache")
            return stat(path, *args, **kwargs)

        for bad in ({"ROMS/GBA/item.gba": [0, 0, 0, 0, True]},
                    {key: [[[str(outside), 0, 0]], pairs[key][1], True]},
                    {key: [[["../outside", 0, 0]], pairs[key][1], True]}):
            edited = json.loads(cache.read_text())
            edited["second"]["compared"] = bad
            cache.write_text(json.dumps(edited))
            with patch.object(os, "stat", guarded):
                run_index(second, str(self.card))
            self.assertEqual(json.loads(cache.read_text()), original)
        game.rename(game.with_name("Only.gba"))
        run_index(second, str(self.card))
        self.assertEqual(json.loads(cache.read_text())["second"]["compared"], {})
        with patch.object(CATALOG, "write_atomic", side_effect=AssertionError("repeated write")):
            run_index(second, str(self.card))

    def test_old_cache_with_no_completed_comparison_gets_one_retry(self) -> None:
        other = self.card.parent / "other"
        game = other / "GBA/Item.gba"
        touch(game)
        touch(self.card / "ROMS/GBA/Item.gba")
        age_tree(self.card)
        second = self.second_card(other)
        run_index(second, str(self.card))
        cache = self.card / "Bird/library/index-state.json"
        state = json.loads(cache.read_text())
        # An older run could omit a pair that failed to read altogether.
        pair = state["second"]
        state["second"] = dict(id=pair["id"], dirs=pair["dirs"], said="some 0",
                               unlisted=["gba/'Item.gba' (can't be read)"], compared={})
        cache.write_text(json.dumps(state))
        game.write_bytes(b"different")
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "files 1")
        self.assertIn(b"GBA/.sd2/", self.catalog.read_bytes())
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt twice")):
            run_index(second, str(self.card))

    def test_card_overlap_tracks_a_changed_disc_behind_a_list(self) -> None:
        other = self.card.parent / "other"
        for root in (self.card / "ROMS/PS", other / "PS"):
            root.mkdir(parents=True)
            (root / "Set.m3u").write_bytes(b"Disc.cue\n")
            (root / "Disc.cue").write_bytes(b'FILE "Part.bin" BINARY\n')
            (root / "Part.bin").write_bytes(b"old")
        age_tree(self.card)
        age_tree(other)
        second = self.second_card(other)
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "same")
        with patch.object(INDEX, "fingerprint", side_effect=AssertionError("repeated sample")), \
             patch.object(INDEX, "named_file", side_effect=AssertionError("reread list")):
            run_index(second, str(self.card))
        track = other / "PS/Part.bin"
        track.write_bytes(b"new")
        os.utime(track, (OLD + 60,) * 2)
        run_index(second, str(self.card))
        catalog = self.catalog.read_bytes()
        self.assertIn(b"SET (CARD 2)", catalog)
        self.assertIn(b"DISC (CARD 2)", catalog)

    def test_card_overlap_checks_original_folders_and_retries_read_errors(self) -> None:
        other = self.card.parent / "other"
        pairs = ((self.card / "ROMS/megadrive/Item.md", other / "MD/Item.md"),
                 (self.card / "MEDIA/Music/Sound.mp3", other / "music/Sound.mp3"))
        for left, right in pairs:
            for path in (left, right):
                touch(path)
                path.write_bytes(b"same")
        age_tree(self.card)
        age_tree(other)
        args = self.second_card(other), str(self.card)
        run_index(*args)
        self.assertEqual(self.said(), "same")
        self.assertIn(b"MD/.as/megadrive/Item.md", self.catalog.read_bytes())
        self.assertIn(b"LISTEN/.as/Music/Sound.mp3", self.catalog.read_bytes())

        for i, (left, right) in enumerate(pairs):
            left.write_bytes(b"edit")
            os.utime(left, (OLD + 60,) * 2)
            with patch.object(INDEX, "fingerprint", wraps=INDEX.fingerprint) as read:
                run_index(*args)
            self.assertCountEqual([call.args[0] for call in read.call_args_list], [left, right])
            self.assertEqual(self.said(), f"files {i + 1}")
            warm = self.catalog.read_bytes()
            run_index("--force", *args)
            self.assertEqual(self.catalog.read_bytes(), warm)

        # A failed sample is not a lasting decision about the two copies.
        left, right = pairs[0]
        right.write_bytes(b"more")
        os.utime(right, (OLD + 120,) * 2)
        with patch.object(INDEX, "fingerprint", side_effect=OSError(errno.EIO, "read")):
            run_index(*args)
        self.assertEqual(self.said(), "some 1")
        run_index(*args)
        self.assertEqual(self.said(), "files 2")
        self.assertEqual(self.catalog.read_bytes(), warm)

    def test_card_overlap_notices_when_a_missing_track_arrives(self) -> None:
        for fallback in (False, True):
            with self.subTest(fallback=fallback):
                card = self.card / str(fallback)
                other = self.card.parent / f"slot-{fallback}"
                first, second = card / "ROMS/PS", other / "PS"
                for folder in (first, second):
                    folder.mkdir(parents=True)
                    (folder / "Sheet.cue").write_bytes(b'FILE "Part.bin" BINARY\n')
                    if fallback:
                        (folder / "Sheet.bin").write_bytes(b"fallback")
                age_tree(card)
                age_tree(other)
                args = self.second_card(other), str(card)
                run_index(*args)
                self.assertEqual(self.said(), "same")
                for folder, status in ((second, "files 1"), (first, "same")):
                    (folder / "Part.bin").write_bytes(b"new")
                    os.utime(folder, (OLD, OLD))
                    run_index(*args)
                    self.assertEqual(self.said(), status)

                # With both parts in place the fallback needs no more checks.
                stat = os.stat
                checked = []

                def counted(path, *args, **kwargs):
                    if str(path).endswith((".bin", ".img", ".iso")):
                        checked.append(path)
                    return stat(path, *args, **kwargs)

                with patch.object(os, "stat", counted), \
                     patch.object(INDEX, "fingerprint", side_effect=AssertionError("read again")):
                    run_index(*args)
                self.assertCountEqual(checked, [first / "Part.bin", second / "Part.bin"])

    def test_card_overlap_keeps_the_path_a_cue_actually_follows(self) -> None:
        other = self.card.parent / "other"
        for folder in (self.card / "ROMS/PS", other / "PS"):
            (folder / "Disc").mkdir(parents=True)
            (folder / "List.cue").write_bytes(b'FILE "Disc/../Part.bin" BINARY\n')
            (folder / "Part.bin").write_bytes(b"track")
        age_tree(self.card)
        args = self.second_card(other), str(self.card)
        run_index(*args)
        self.assertEqual(self.said(), "same")
        # The final file still exists, but this cue can no longer reach it.
        (other / "PS/Disc").rename(other / "PS/Else")
        run_index(*args)
        warm = self.catalog.read_bytes()
        run_index("--force", *args)
        self.assertIn(b"LIST (CARD 2)", self.catalog.read_bytes())
        self.assertEqual(warm, self.catalog.read_bytes())

    def test_empty_second_card_and_all_duplicates_are_different(self) -> None:
        touch(self.card / "ROMS/GBA/nested/Match.gba")
        other = self.card.parent / "other"
        touch(other / "gba/nested/notes.txt")
        second = self.second_card(other)
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "empty")
        # An older index could have cached "same" for that empty folder.
        cache = self.card / "Bird/library/index-state.json"
        data = json.loads(cache.read_bytes())
        data["second"]["said"] = "same"
        cache.write_text(json.dumps(data))
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "empty")
        touch(other / "gba/nested/Match.gba")
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "same")
        (other / "gba/nested/Match.gba").rename(other / "gba/nested/Match.hidden")
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "empty")

    def test_second_card_rechecks_which_folder_supplies_a_copy(self) -> None:
        other = self.card.parent / "other"
        touch(other / "ROMS/md/Item.md")
        touch(other / "megadrive/Item.md")
        run_index(self.second_card(other), str(self.card))
        self.assertIn(b"MD/.sd2/md/Item.md", self.catalog.read_bytes())
        # Both labels and both lists of names stay the same. The folder
        # checked first changes when the two folders trade places.
        (other / "ROMS/md").rename(other / "md")
        (other / "megadrive").rename(other / "ROMS/megadrive")
        args = self.second_card(other), str(self.card)
        run_index(*args)
        warm = self.catalog.read_bytes()
        self.assertIn(b"MD/.sd2/megadrive/Item.md", warm)
        self.assertNotIn(b"MD/.sd2/md/Item.md", warm)
        with patch.object(INDEX, "build_model", side_effect=AssertionError("built twice")):
            run_index(*args)
        run_index("--force", *args)
        self.assertEqual(self.catalog.read_bytes(), warm)

    def test_second_card_writes_the_status_only_when_needed(self) -> None:
        touch(self.card / "ROMS/GBA/First.gba")
        other = self.card.parent / "other"
        touch(other / "gba/Second.gba")
        second = self.second_card(other)
        row = self.card.parent / "second-card.txt"
        age_tree(self.card)
        run_index(second, str(self.card))
        self.assertEqual(row.read_bytes(), b"files 1\n")
        with patch.object(CATALOG, "write_atomic", wraps=CATALOG.write_atomic) as write:
            run_index(second, str(self.card))
            write.assert_not_called()
            row.rename(row.with_suffix(".old"))
            for previous in (None, b"reading\n", b"files 1\n" + b"x" * 100000):
                if previous is not None:
                    row.write_bytes(previous)
                run_index(second, str(self.card))
                write.assert_called_once_with(row, b"files 1\n")
                write.reset_mock()
        touch(other / "gba/Another.gba")
        run_index(second, str(self.card))
        self.assertEqual(row.read_bytes(), b"files 2\n")

    def test_one_long_address_does_not_hide_the_second_card(self) -> None:
        # A short limit lets the real files fit on hosts with shorter paths.
        limit = 70
        touch(self.card / "ROMS/GBA/First.gba")
        roots, included, skipped = [], [], []
        for root, folder, suffix in (("ROMS", "GBA", ".gba"), ("MEDIA", "LISTEN", ".mp3")):
            top = self.card.parent / "other" / root / folder
            roots.append([root, folder, "slot", str(top), []])
            prefix = f"/storage/{root.lower()}/{folder}/.sd2/slot/"
            edge = "日" + "a" * (limit - len((prefix + "日" + suffix).encode())) + suffix
            for name in ("Short" + suffix, edge, "x" + edge):
                touch(top / name)
                address = (prefix + name).encode()
                (included if len(address) <= limit else skipped).append(address)
        facts = self.card.parent / "second-card.json"
        facts.write_text(json.dumps({"id": "other", "roots": roots}))
        with patch.object(CATALOG, "CATALOG_PATH_MAX_BYTES", limit):
            run_index("--second", str(facts), str(self.card))
        catalog = self.catalog.read_bytes()
        self.assertIn(b"/storage/roms/GBA/First.gba", catalog)
        for address in included:
            self.assertIn(address, catalog)
        for address in skipped:
            self.assertNotIn(address, catalog)
        self.assertEqual(self.said(), "some 4")

    def test_two_cards_too_large_together(self) -> None:
        other = self.card.parent / "other"
        touch(self.card / "ROMS/SNES/A.sfc")
        for n in range(5):
            touch(other / f"snes/{n}.sfc")
        render = CATALOG.render_binary
        def small(systems, categories):
            if sum(len(entries) for _, entries in systems) > 3:
                raise SystemExit("too many games")
            return render(systems, categories)
        with patch.object(CATALOG, "render_binary", small):
            run_index(self.second_card(other), str(self.card))
        self.assertIn(b"A.sfc", self.catalog.read_bytes())
        self.assertNotIn(b".sd2", self.catalog.read_bytes())

    def test_simple_scan_does_not_load_unused_modules(self) -> None:
        touch(self.card / "ROMS/GBA/Sample.gba")
        age_tree(self.card)
        imported = set()
        original = __import__

        def record(name, scope=None, *args, **kwargs):
            if scope and scope.get("__name__") == "plain_index":
                imported.add(name)
            return original(name, scope, *args, **kwargs)

        # Count only the indexer's own imports. Python's other modules
        # can have different dependencies on different hosts.
        with patch("builtins.__import__", record), redirect_stdout(io.StringIO()):
            plain = load("plain_index", ROOT / "bird-library-index.py")
            self.assertEqual(plain.main([str(self.card)]), 0)
            self.assertEqual(plain.main([str(self.card)]), 0)
        self.assertIn(b"Sample.gba", self.catalog.read_bytes())
        self.assertIn("json", imported)
        self.assertFalse(imported.intersection(("html", "zipfile", "socket")))

    def test_unchanged_library_reuses_every_folder(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        touch(self.card / "ROMS/SNES/deep/B.sfc")
        touch(self.card / "MEDIA/LISTEN/Album/Song.mp3")
        age_tree(self.card)
        first = self.summary(run_index(str(self.card)))
        before = self.catalog.stat().st_mtime_ns
        age_tree(self.card)
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt model")), \
             patch.object(CATALOG, "render_binary", side_effect=AssertionError("rebuilt binary")), \
             patch.object(CATALOG, "write_atomic", side_effect=AssertionError("wrote cache")):
            second = self.summary(run_index(str(self.card)))
        for field in ("games", "systems", "media", "id"):
            self.assertEqual(second[field], first[field])
        self.assertEqual(second["catalog"], "unchanged")
        self.assertEqual(second["folders_listed"], "0")
        self.assertEqual(self.catalog.stat().st_mtime_ns, before)

    def test_touched_folders_keep_the_catalog_until_the_names_change(self) -> None:
        rng = random.Random(321)
        folders = [(self.card / "ROMS/GBA/deep/a", ".gba"), (self.card / "ROMS/GB", ".gb"),
                   (self.card / "MEDIA/LISTEN/Album", ".mp3")]
        for folder, suffix in folders:
            for n in range(12):
                touch(folder / f"Day{n}{suffix}")
        age_tree(self.card)
        run_index("--no-normalize", str(self.card))
        for turn in range(18):
            folder, suffix = rng.choice(folders)
            path = folder / f"Night{turn}{suffix}"
            if turn % 3 == 0:
                # A new file with the same number of rows still needs a rebuild.
                rng.choice(sorted(folder.glob("*" + suffix))).rename(path)
            elif turn % 3 == 1:
                touch(folder / "unlisted.log")
            else:
                touch(path)
            os.utime(folder, (OLD + 60 + turn * 10,) * 2)
            with patch.object(INDEX, "build_model", wraps=INDEX.build_model) as build:
                result = self.summary(run_index("--no-normalize", str(self.card)))
                self.assertEqual(result["folders_listed"], "1")
                self.assertEqual(build.call_count, int(turn % 3 != 1))
                again = self.summary(run_index("--no-normalize", str(self.card)))
                self.assertEqual(again["folders_listed"], "0")
            plain = CATALOG.discover(self.card / "ROMS", None), CATALOG.discover_media(self.card / "MEDIA")
            self.assertEqual(self.catalog.read_bytes(), CATALOG.render_binary(*plain))
            inventory = self.card / "Bird/library/inventory.tsv"
            self.assertEqual(inventory.read_text(), CATALOG.render_inventory(*plain))

    def test_folder_time_change_can_resolve_an_ambiguous_rename(self) -> None:
        games = self.card / "ROMS/GBA"
        touch(games / "Old.gba")
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True)
        favorites.write_bytes(b"/storage/roms/GBA/Old.gba\n")
        age_tree(self.card)
        run_index(str(self.card))
        (games / "Old.gba").rename(games / "First.gba")
        touch(games / "Second.gba")
        os.utime(games, (OLD + 60,) * 2)
        run_index(str(self.card))
        self.assertEqual(favorites.read_bytes(), b"/storage/roms/GBA/Old.gba\n")
        (games / "Second.gba").write_bytes(b"different")
        os.utime(games, (OLD + 120,) * 2)
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt catalog")):
            # Check the folder again as its time becomes trustworthy.
            with patch.object(time, "time_ns", return_value=games.stat().st_mtime_ns):
                run_index(str(self.card))
            self.assertEqual(favorites.read_bytes(), b"/storage/roms/GBA/First.gba\n")
            self.assertEqual(self.summary(run_index(str(self.card)))["folders_listed"], "1")
            self.assertEqual(self.summary(run_index(str(self.card)))["folders_listed"], "0")

    def test_folder_time_change_resolves_every_ambiguous_rename(self) -> None:
        games = self.card / "ROMS/GBA"
        for name, content in (("One", b"one"), ("Two", b"two!")):
            (games / name).with_suffix(".gba").parent.mkdir(parents=True, exist_ok=True)
            (games / f"{name}.gba").write_bytes(content)
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True)
        favorites.write_bytes(b"/storage/roms/GBA/One.gba\n/storage/roms/GBA/Two.gba\n")
        age_tree(self.card)
        run_index(str(self.card))
        for name in ("One", "Two"):
            (games / f"{name}.gba").rename(games / f"{name} first.gba")
            (games / f"{name} second.gba").write_bytes((games / f"{name} first.gba").read_bytes())
        os.utime(games, (OLD + 60,) * 2)
        run_index(str(self.card))
        # The copies are told apart later, with the list reused.
        for name in ("One", "Two"):
            (games / f"{name} second.gba").write_bytes(b"different")
        os.utime(games, (OLD + 120,) * 2)
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt catalog")):
            with patch.object(time, "time_ns", return_value=games.stat().st_mtime_ns):
                run_index(str(self.card))
        self.assertEqual(favorites.read_bytes(),
                         b"/storage/roms/GBA/One first.gba\n/storage/roms/GBA/Two first.gba\n")

    def test_two_cards_keep_their_comparisons_after_a_folder_time_change(self) -> None:
        games = self.card / "ROMS/GBA"
        other = self.card.parent / "other"
        touch(games / "Both.gba")
        touch(other / "GBA/Both.gba")
        touch(other / "GBA/Extra.gba")
        args = self.second_card(other), str(self.card)
        age_tree(self.card)
        run_index(*args)
        before = self.catalog.read_bytes()
        cache = self.card / "Bird/library/index-state.json"
        pairs = json.loads(cache.read_bytes())["second"]["compared"]
        self.assertEqual(len(pairs), 1)
        touch(games / "Info.txt")
        os.utime(games, (OLD + 30,) * 2)
        with patch.object(INDEX, "build_model", side_effect=AssertionError("rebuilt catalog")), \
             patch.object(INDEX, "fingerprint", side_effect=AssertionError("repeated sample")):
            run_index(*args)
            with patch.object(CATALOG, "write_atomic", side_effect=AssertionError("repeated write")):
                run_index(*args)
        self.assertEqual(self.catalog.read_bytes(), before)
        self.assertEqual(json.loads(cache.read_bytes())["second"]["compared"], pairs)
        # An edit after that short scan still has to change the menu.
        (games / "Both.gba").write_bytes(b"different")
        run_index(*args)
        self.assertEqual(self.said(), "files 2")
        self.assertIn(b"BOTH (CARD 2)", self.catalog.read_bytes())

    def test_two_cards_still_check_a_changed_cartridge_header(self) -> None:
        other = self.card.parent / "other"
        touch(other / "GBA/Extra.gba")
        games = self.card / "ROMS/GBA"
        touch(games / "Local.gba")
        touch(other / "GBA/Local.gba")
        cart = self.card / "ROMS/GB/Set/Sample.gb"
        touch(cart)
        touch(self.card / "ROMS/GB/Both.gb")
        touch(other / "GB/Both.gb")
        touch(other / "GB/Second.gb")
        link = self.card / "ROMS/GB/.sd2/gb"
        link.parent.mkdir(parents=True)
        link.symlink_to(other / "GB", target_is_directory=True)
        age_tree(self.card)
        args = self.second_card(other), str(self.card)
        run_index(*args)
        cache = self.card / "Bird/library/index-state.json"
        before = json.loads(cache.read_bytes())["second"]
        self.assertEqual(len(before["compared"]), 2)
        cart.write_bytes(bytes(0x147) + b"\x22")
        (other / "GB/Second.gb").write_bytes(bytes(0x147) + b"\x22")
        # An in-place edit leaves this folder time alone. The next
        # change elsewhere on the card still prompts a cartridge check.
        os.utime(games, (OLD + 30,) * 2)
        with patch.object(INDEX, "tilt_cartridge", wraps=INDEX.tilt_cartridge) as read, \
             patch.object(CATALOG, "render_binary", side_effect=AssertionError("rebuilt catalog")):
            run_index(*args)
        self.assertCountEqual([call.args[0] for call in read.call_args_list], [cart, link / "Second.gb"])
        self.assertEqual(json.loads(cache.read_bytes())["second"], before)
        choices = self.card / "Bird/state/play-choices"
        self.assertEqual(choices.read_bytes(), b"/storage/roms/GB/Set/Sample.gb\tmgba\t-\n"
                                             b"/storage/roms/GB/.sd2/gb/Second.gb\tmgba\t-\n")

    def test_folder_time_change_can_mean_different_games_on_two_cards(self) -> None:
        games = self.card / "ROMS/GBA"
        other = self.card.parent / "other"
        touch(games / "Both.gba")
        touch(other / "gba/Both.gba")
        second = self.second_card(other)
        age_tree(self.card)
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "same")
        (games / "Both.gba").write_bytes(b"different")
        os.utime(games, (OLD + 60,) * 2)
        run_index(second, str(self.card))
        self.assertEqual(self.said(), "files 1")
        self.assertIn(b"BOTH (CARD 2)", self.catalog.read_bytes())

    def test_deleted_root_invalidates_reuse_without_a_relist(self) -> None:
        game = self.card / "ROMS/GBA/A.gba"
        touch(game)
        touch(self.card / "ROMS/SNES/B.sfc")
        age_tree(self.card)
        run_index(str(self.card))
        game.unlink()
        game.parent.rmdir()
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["folders_listed"], "0")
        self.assertEqual(result["games"], "1")
        self.assertEqual(result["catalog"], "written")

    def test_old_state_mismatched_catalogue_and_truncation(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        age_tree(self.card)
        run_index(str(self.card))
        expected = self.catalog.read_bytes()
        state_path = self.card / "Bird/library/index-state.json"
        state = json.loads(state_path.read_bytes())
        del state["catalog_id"]
        state_path.write_text(json.dumps(state))
        inventory = self.card / "Bird/library/inventory.tsv"
        inventory.write_text("stale inventory")
        run_index(str(self.card))
        self.assertIn("ROMS/SNES/A.sfc", inventory.read_text())
        self.assertEqual(json.loads(state_path.read_bytes())["catalog_id"],
                         CATALOG.catalog_binary_id(expected).hex())
        for invalid in (CATALOG.render_binary([], []), expected[:128]):
            self.catalog.write_bytes(invalid)
            self.assertEqual(self.summary(run_index(str(self.card)))["catalog"], "written")
            self.assertEqual(self.catalog.read_bytes(), expected)
        inventory.unlink()
        run_index(str(self.card))
        self.assertIn("ROMS/SNES/A.sfc", inventory.read_text())
        self.catalog.write_bytes(expected[:-1] + bytes([expected[-1] ^ 1]))
        self.assertEqual(self.summary(run_index("--force", str(self.card)))["catalog"], "written")
        self.assertEqual(self.catalog.read_bytes(), expected)

    def test_full_card_leaves_no_partial_index_files(self) -> None:
        # Fail partway through writing a replacement, then at the rename.
        # The previous file must still be usable and the space reclaimable.
        for name in ("Bird/state/library.catalog", "Bird/library/inventory.tsv",
                     "Bird/library/index-state.json"):
            for failure in ("write", "replace"):
                with self.subTest(file=name, failure=failure):
                    if self.card.exists():
                        shutil.rmtree(self.card)
                    touch(self.card / "ROMS/GBA/First.gba")
                    age_tree(self.card)
                    run_index(str(self.card))
                    target = self.card / name
                    before = target.read_bytes()
                    temp = target.with_name(f".{target.name}.tmp")
                    touch(self.card / "ROMS/GBA/Second.gba")

                    def limited_open(path, mode):
                        handle = open(path, mode)
                        if path == temp and failure == "write":
                            write = handle.write

                            def partial(data):
                                write(data[:73])
                                raise OSError(errno.ENOSPC, "full")

                            handle.write = partial
                        return handle

                    replace = os.replace

                    def limited_replace(source, destination):
                        if source == temp and failure == "replace":
                            raise OSError(errno.ENOSPC, "full")
                        replace(source, destination)

                    with patch.object(CATALOG, "open", limited_open, create=True), \
                         patch.object(os, "replace", limited_replace), \
                         self.assertRaises(OSError) as error:
                        run_index(str(self.card))
                    self.assertEqual(error.exception.errno, errno.ENOSPC)
                    self.assertEqual(target.read_bytes(), before)
                    self.assertFalse(temp.exists())
                    self.assertEqual(self.summary(run_index(str(self.card)))["games"], "2")
                    self.assertNotEqual(target.read_bytes(), before)
                    self.assertIn(b"Second.gba", self.catalog.read_bytes())

    def test_publication_interruption_recovers_catalog_and_cache(self) -> None:
        # Process-death boundaries between the real atomic publishers. This
        # checks the three-file recovery protocol, not power loss inside a
        # filesystem syscall (the mounted guest tests own that boundary).
        names = ("Bird/state/library.catalog", "Bird/library/inventory.tsv",
                 "Bird/library/index-state.json")
        for selected in names:
            for after in (False, True):
                with self.subTest(file=selected, after=after):
                    if self.card.exists():
                        shutil.rmtree(self.card)
                    user = self.card / "ROMS/GBA/A.gba"
                    user.parent.mkdir(parents=True)
                    user.write_bytes(b"original content")
                    age_tree(self.card)
                    run_index("--no-normalize", str(self.card))
                    old = {name: (self.card / name).read_bytes() for name in names}
                    new_user = user.with_name("B.gba")
                    new_user.write_bytes(b"new content")
                    # Ensure directory mtimes differ even on a coarse clock;
                    # no sleep and no reliance on an untrusted racy mtime.
                    os.utime(user.parent, (OLD + 60, OLD + 60))
                    run_index("--no-normalize", str(self.card))
                    new = {name: (self.card / name).read_bytes() for name in names}
                    self.assertNotEqual(old[names[0]], new[names[0]])
                    for name in names:
                        (self.card / name).write_bytes(old[name])

                    code = """
import os, pathlib, runpy, sys
index = runpy.run_path(sys.argv[1])
card = pathlib.Path(sys.argv[2])
target = card / sys.argv[3]
after = sys.argv[4] == "after"
real = index["CATALOG"].write_atomic
def publish(path, data):
    if path == target and not after:
        os._exit(99)
    real(path, data)
    if path == target and after:
        os._exit(99)
index["CATALOG"].write_atomic = publish
index["main"](["--no-normalize", str(card)])
"""
                    interrupted = subprocess.run([sys.executable, "-B", "-c", code,
                        str(ROOT / "bird-library-index.py"), str(self.card),
                        selected, "after" if after else "before"],
                        capture_output=True, text=True)
                    self.assertEqual(interrupted.returncode, 99, interrupted.stderr)
                    for name in names:
                        self.assertIn((self.card / name).read_bytes(),
                                      (old[name], new[name]), name)
                    run_index("--no-normalize", str(self.card))
                    for name in names:
                        self.assertEqual((self.card / name).read_bytes(), new[name], name)
                    self.assertEqual(user.read_bytes(), b"original content")
                    self.assertEqual(new_user.read_bytes(), b"new content")

    def test_lists_follow_renamed_files(self) -> None:
        state = self.card / "Bird" / "state"
        snes = self.card / "ROMS" / "SNES"
        songs = self.card / "MEDIA" / "LISTEN"
        for folder in (state / "collections", snes, songs):
            folder.mkdir(parents=True, exist_ok=True)
        big = b"a" * 200000
        (snes / "Old.sfc").write_bytes(big)
        (snes / "Twin.sfc").write_bytes(b"twin")
        (songs / "song.mp3").write_bytes(b"song")
        favorites = state / "favorites.txt"
        favorites.write_text("system:SNES\n/storage/roms/SNES/Old.sfc\n")
        rpg = state / "collections" / "rpg.txt"
        rpg.write_text("/storage/roms/SNES/Twin.sfc\n/storage/roms/SNES/Old.sfc\n"
                       "/storage/media/LISTEN/song.mp3\n/storage/roms/SNES/never-there.sfc\n")
        friend = self.card / "Bird" / "players" / "2" / "collections"
        friend.mkdir(parents=True)
        (friend / "mine.txt").write_text("/storage/roms/SNES/Old.sfc\n")
        run_index(str(self.card))

        # A rename, a move into a folder, and a game copied twice before the
        # first copy went: that one is a guess, so its line stays.
        (snes / "RPG").mkdir()
        (snes / "Old.sfc").rename(snes / "RPG" / "New name.sfc")
        (snes / "Other.sfc").write_bytes(b"a" * 100000 + b"b" + b"a" * 99999)
        (snes / "Copy 1.sfc").write_bytes(b"twin")
        (snes / "Copy 2.sfc").write_bytes(b"twin")
        (snes / "Twin.sfc").unlink()
        (songs / "song.mp3").rename(songs / "Song.mp3.mp3")
        output = run_index(str(self.card))

        self.assertIn("followed 2 renamed files", output)
        new = "/storage/roms/SNES/RPG/New name.sfc"
        self.assertEqual(favorites.read_text(), f"system:SNES\n{new}\n")
        self.assertEqual(rpg.read_text(),
                         f"/storage/roms/SNES/Twin.sfc\n{new}\n"
                         "/storage/media/LISTEN/Song.mp3.mp3\n/storage/roms/SNES/never-there.sfc\n")
        self.assertEqual((friend / "mine.txt").read_text(), f"{new}\n")
        moves = (self.card / "Bird" / "library" / "moves.tsv").read_text()
        self.assertIn(f"/storage/roms/SNES/Old.sfc\t{new}\n", moves)
        # One copy goes, and what is left is no guess any more.
        (snes / "Copy 2.sfc").unlink()
        run_index(str(self.card))
        self.assertTrue(rpg.read_text().startswith("/storage/roms/SNES/Copy 1.sfc\n"))

    def test_build_each_path_once_without_overlap_maps(self) -> None:
        rng = random.Random(721)
        paths = INDEX.Paths(self.card, None)
        games = {s.directory: [] for s in CATALOG.SYSTEMS}
        media = {k.directory: [] for k in CATALOG.MEDIA_KINDS}
        files = []
        for i in range(128):
            folder, suffix = rng.choice([("GBA", "gba"), ("GB", "gb"), ("Ports", "sh"),
                                         ("LISTEN", "mp3"), ("READ", "epub")])
            root, output = (paths.roms, games) if folder in games else (paths.media, media)
            top = root / folder
            if folder != "Ports":
                for n in range(rng.randrange(5)):
                    top /= f"level{n}"
            path = top / f"Cafe\u0301 日 {i:03}.{suffix}"
            touch(path)
            output[folder].append(path)
            files.append(path)

        plain = CATALOG.discover(paths.roms, None), CATALOG.discover_media(paths.media)
        second = INDEX.SecondCard(None, {}, INDEX.ContentGate(None), time.time_ns())
        relative = pathlib.Path.relative_to
        calls = []

        def counted(path, *args, **kwargs):
            calls.append(path)
            return relative(path, *args, **kwargs)

        with patch.object(pathlib.Path, "relative_to", counted), \
             patch.object(second, "files", wraps=second.files) as merge:
            model = INDEX.build_model(paths, games, media, second)
        self.assertCountEqual(calls, files)
        merge.assert_not_called()
        self.assertEqual(CATALOG.render_binary(*model), CATALOG.render_binary(*plain))
        self.assertEqual(CATALOG.render_inventory(*model), CATALOG.render_inventory(*plain))

    def test_catalog_reuses_folder_names_without_remembering_every_path(self) -> None:
        paths = INDEX.Paths(self.card, None)
        gate = INDEX.ContentGate(None)
        sources = (("ROMS/GBA", "gba"), ("ROMS/GBA/A/B", "gba"),
                   ("ROMS/GB/夕空", "gb"), ("MEDIA/LISTEN/Day/Two", "flac"))
        for directory, suffix in sources:
            for i in range(50):
                touch(self.card / directory / f"Sample {i}.{suffix}")
        scan = INDEX.Scanner({}, gate, time.time_ns())
        games, media = INDEX.scan_folders(paths, scan)
        second = INDEX.SecondCard(None, {}, gate, time.time_ns())
        plain = CATALOG.discover(paths.roms, None), CATALOG.discover_media(paths.media)
        relative, calls = pathlib.Path.relative_to, []

        def counted(path, *args, **kwargs):
            calls.append(path)
            return relative(path, *args, **kwargs)

        with patch.object(pathlib.Path, "relative_to", counted):
            model = INDEX.build_model(paths, games, media, second)
        self.assertLessEqual(len(calls), len(sources))
        self.assertEqual(CATALOG.render_binary(*model), CATALOG.render_binary(*plain))
        # The same walk has to work for a second attempt and a rename search.
        with patch.object(INDEX, "list_dir", side_effect=AssertionError("read card twice")):
            self.assertEqual(INDEX.build_model(paths, games, media, second), model)
            first, again = list(games["GBA"]), list(games["GBA"])
        self.assertEqual(len(first), 100)
        self.assertEqual(first, again)
        self.assertIsNot(first[0], again[0])

    def test_sparse_second_card_keeps_only_possible_matches(self) -> None:
        paths = INDEX.Paths(self.card, None)
        other = self.card.parent / "other"
        for prefix, suffix in (("ROMS/GBA", "gba"), ("MEDIA/LISTEN", "mp3")):
            for i in range(200):
                touch(self.card / prefix / f"Set/Item {i}.{suffix}")
            folder = other / ("GBA" if suffix == "gba" else "Music")
            touch(folder / f"Set/item 192.{suffix}")
            touch(folder / f"Extra.{suffix}")
        gate = INDEX.ContentGate(None)
        scan = INDEX.Scanner({}, gate, time.time_ns())
        card = pathlib.Path(self.second_card(other).split("=", 1)[1])
        second = INDEX.SecondCard(card, {}, gate, time.time_ns())
        with patch.object(second, "files", wraps=second.files) as merge:
            model = INDEX.build_model(paths, *INDEX.scan_folders(paths, scan), second)
        self.assertEqual(second.listed, 2)
        self.assertEqual([len(call.args[3]) for call in merge.call_args_list], [1, 1])
        catalog = CATALOG.render_binary(*model)
        self.assertIn(b".sd2/gba/Extra.gba", catalog)
        self.assertIn(b".sd2/music/Extra.mp3", catalog)
        self.assertNotIn(b"item 192.", catalog)

    def test_build_overlap_with_both_sources(self) -> None:
        paths = INDEX.Paths(self.card, None)
        games = {s.directory: [] for s in CATALOG.SYSTEMS}
        media = {k.directory: [] for k in CATALOG.MEDIA_KINDS}
        alias = paths.roms / "alternate"
        songs = paths.media / "Music"
        other = self.card.parent / "other"
        for path in (paths.roms / "GBA/First.gba", alias / "First.gba", alias / "Also.gba",
                     other / "First.gba", other / "Also.gba", other / "Extra.gba",
                     paths.media / "LISTEN/Track.mp3", other / "Track.mp3",
                     songs / "track.mp3", songs / "Sound.mp3", other / "Sound.mp3"):
            touch(path)
        (other / "First.gba").write_bytes(b"other")
        (other / "Track.mp3").write_bytes(b"other")
        games["GBA"].append(paths.roms / "GBA/First.gba")
        media["LISTEN"].append(paths.media / "LISTEN/Track.mp3")
        second = INDEX.SecondCard(None, {}, INDEX.ContentGate(None), time.time_ns())
        second.found = [("ROMS", "GBA", "slot", other, other.glob("*.gba")),
                        ("MEDIA", "LISTEN", "songs", other, other.glob("*.mp3"))]
        ignored = {}
        model = INDEX.build_model(paths, games, media, second,
                                  {("ROMS", "GBA", "alternate"): list(alias.glob("*.gba")),
                                   ("MEDIA", "LISTEN", "Music"): list(songs.glob("*.mp3"))}, ignored)
        self.assertEqual(list(ignored.values()), ["ROMS/alternate/First.gba (also in ROMS/GBA)",
                                                  "MEDIA/Music/track.mp3 (also in MEDIA/LISTEN)"])
        self.assertEqual(second.listed, 3)
        plain = [(next(s for s in CATALOG.SYSTEMS if s.directory == "GBA"), [
            (name, "/storage/roms/GBA/" + rest, "GBA/" + rest) for name, rest in (
                ("ALSO", ".as/alternate/Also.gba"), ("EXTRA", ".sd2/slot/Extra.gba"),
                ("FIRST", "First.gba"), ("FIRST (CARD 2)", ".sd2/slot/First.gba"))])]
        tracks = tuple(CATALOG.MediaEntry(name, "/storage/media/LISTEN/" + rest, "LISTEN/" + rest)
                       for name, rest in (("SOUND", ".as/Music/Sound.mp3"), ("TRACK", "Track.mp3"),
                                          ("TRACK (CARD 2)", ".sd2/songs/Track.mp3")))
        listen = next(k for k in CATALOG.MEDIA_KINDS if k.directory == "LISTEN")
        categories = [CATALOG.MediaCategory(listen, "ALL", tracks)]
        self.assertEqual(CATALOG.render_binary(*model), CATALOG.render_binary(plain, categories))
        self.assertEqual(CATALOG.render_inventory(*model), CATALOG.render_inventory(plain, categories))

    def test_composed_names_use_the_same_first_copy_on_both_cards(self) -> None:
        paths = INDEX.Paths(self.card, None)
        games = {s.directory: [] for s in CATALOG.SYSTEMS}
        media = {k.directory: [] for k in CATALOG.MEDIA_KINDS}
        second = INDEX.SecondCard(None, {}, INDEX.ContentGate(None), time.time_ns())
        aliases, ignored = {}, {}
        # Pass the spellings directly. A host file system may otherwise
        # give both directories the same spelling when it lists them.
        for root, folder, alias, suffix, files in (("ROMS", "MD", "megadrive", "md", games),
                                                   ("MEDIA", "LISTEN", "Music", "mp3", media)):
            first = self.card / root / folder / f"Cafe\u0301.{suffix}"
            copy = self.card / root / alias / f"Caf\u00e9.{suffix}"
            other = self.card.parent / "slot" / folder / copy.name
            for path in first, copy, other:
                touch(path)
            copy.write_bytes(b"different")
            files[folder].append(first)
            aliases[root, folder, alias] = [copy]
            second.found.append((root, folder, "slot", other.parent, [other]))
        model = INDEX.build_model(paths, games, media, second, aliases, ignored)
        self.assertEqual(len(ignored), 2)
        self.assertEqual(second.listed, 0)
        plain = CATALOG.discover(paths.roms, None), CATALOG.discover_media(paths.media)
        self.assertEqual(CATALOG.render_binary(*model), CATALOG.render_binary(*plain))

        age_tree(self.card)
        run_index(str(self.card))
        state = json.loads(paths.state.read_bytes())
        del state["folder_conflicts"]
        paths.state.write_text(json.dumps(state))
        with patch.object(INDEX, "build_model", wraps=INDEX.build_model) as build:
            run_index(str(self.card))
            run_index(str(self.card))
        build.assert_called_once()

    def test_renames_scan_each_candidate_once(self) -> None:
        # The same bytes can belong to both a song and a game. Look for
        # each one separately to check the single pass through each root.
        rng = random.Random(801)
        roots = (("ROMS", "MD", "megadrive", "md"), ("MEDIA", "LISTEN", "Music", "mp3"))
        old, candidates, reads = {}, {}, set()
        favorites = self.card / "Bird/state/favorites.txt"
        collection = favorites.parent / "collections/recent.txt"
        recent = favorites.parent / "recent.txt"
        collection.parent.mkdir(parents=True)

        def contents(i):
            return i.to_bytes(2, "little") + b"!" * (i % 3)

        for root, folder, alias, suffix in roots:
            top = self.card / root / folder / "old"
            top.mkdir(parents=True)
            for i in range(48):
                path = top / f"item{i}.{suffix}"
                path.write_bytes(contents(i))
                old[f"/storage/{root.lower()}/{folder}/old/{path.name}"] = contents(i)
        lines = "".join(f"{address}\r\n" for address in old).encode()
        favorites.write_bytes(lines)
        collection.write_bytes(lines * 2)
        recent.write_bytes(lines * 2)
        age_tree(self.card)
        run_index("--no-normalize", str(self.card))
        for root, folder, alias, suffix in roots:
            top = self.card / root / folder
            (top / "old").rename(self.card / f"outside-{folder}")
            # Ensure a unique match in both folders, a pair, a triple and
            # at least one missing file of each size. Randomize the rest.
            numbers = [rng.randrange(4, 45) for _ in range(69)]
            rng.shuffle(numbers)
            for i, number in enumerate([0, 1, 2, 2, 3, 3, 3, *numbers, None]):
                base = self.card / root / alias if i % 2 else top
                path = base / f"group{rng.randrange(6)}" / f"new{i}.{suffix}"
                path.parent.mkdir(parents=True, exist_ok=True)
                data = contents(number) if number is not None else b"irrelevant size"
                path.write_bytes(data)
                if number is not None:
                    reads.add(path)
                shown = f"{folder}/.as/{alias}" if i % 2 else folder
                address = f"/storage/{root.lower()}/{shown}/{path.parent.name}/{path.name}"
                candidates[path] = (address, data)

        expected = []
        for address, data in old.items():
            matches = [other for other, content in candidates.values()
                       if content == data and other.split("/")[2] == address.split("/")[2]]
            expected.append(matches[0] if len(matches) == 1 else address)
        updated = "".join(f"{address}\r\n" for address in expected).encode()
        stats = []
        stat = pathlib.Path.stat

        def counted(path, *args, **kwargs):
            if path in candidates:
                stats.append(path)
            return stat(path, *args, **kwargs)

        with patch.object(pathlib.Path, "stat", counted), \
             patch.object(INDEX, "file_digest", wraps=INDEX.file_digest) as digest:
            run_index("--no-normalize", str(self.card))
        self.assertEqual(favorites.read_bytes(), updated)
        self.assertEqual(collection.read_bytes(), updated)
        self.assertEqual(recent.read_bytes(), updated * 2)
        self.assertEqual(len(stats), len(candidates))
        self.assertCountEqual(stats, candidates.keys())
        self.assertCountEqual([call.args[0] for call in digest.call_args_list], reads)

    def test_duplicate_report_survives_a_cached_scan(self) -> None:
        for options in ([], ["--no-normalize"]):
            with self.subTest(options=options):
                card = self.card / str(len(options))
                report = card / "Bird/library/report.txt"
                extra = card / "ROMS/megadrive/Copy.md"
                touch(card / "ROMS/MD/Copy.md")
                age_tree(card)
                run_index(*options, str(card))
                touch(extra)
                age_tree(card)
                self.assertIn("catalog=unchanged", run_index(*options, str(card)))
                first = report.read_bytes()
                self.assertIn(b"ROMS/megadrive/Copy.md (also in ROMS/MD)", first)
                with patch.object(CATALOG, "write_atomic", side_effect=AssertionError("rewrote report")):
                    run_index(*options, str(card))
                self.assertEqual(report.read_bytes(), first)
                report.rename(report.with_suffix(".old"))
                run_index(*options, str(card))
                self.assertEqual(report.read_bytes().splitlines()[1:], first.splitlines()[1:])
                extra.rename(extra.with_suffix(".ignored"))
                os.utime(extra.parent, (OLD + 60,) * 2)
                self.assertIn("catalog=unchanged", run_index(*options, str(card)))
                self.assertNotIn(b"Copy.md", report.read_bytes())

    def test_lists_do_not_follow_a_file_hidden_by_another_folder(self) -> None:
        favorites = self.card / "Bird/state/favorites.txt"
        touch(favorites)
        old = b"/storage/roms/MD/Old.md\n/storage/media/LISTEN/Old.mp3\n"
        favorites.write_bytes(old)
        paths = []
        for root, folder, alias, suffix in (("ROMS", "MD", "megadrive", "md"),
                                            ("MEDIA", "LISTEN", "Music", "mp3")):
            original = self.card / root / folder / f"Old.{suffix}"
            other = original.with_name(f"Match.{suffix}")
            renamed = self.card / root / alias / other.name
            touch(original)
            other.write_bytes(b"unrelated")
            renamed.parent.mkdir()
            paths.append((original, other, renamed))
        run_index(str(self.card))
        for original, other, renamed in paths:
            original.rename(renamed)
        run_index(str(self.card))
        self.assertNotIn(b"/.as/", self.catalog.read_bytes())
        self.assertEqual(favorites.read_bytes(), old)
        for original, other, renamed in paths:
            other.rename(other.with_name("Other" + other.suffix))
        run_index(str(self.card))
        self.assertEqual(favorites.read_bytes(), b"/storage/roms/MD/.as/megadrive/Match.md\n"
                         b"/storage/media/LISTEN/.as/Music/Match.mp3\n")

    def test_unreadable_copy_cannot_make_a_rename_unique(self) -> None:
        old = b"/storage/roms/GBA/Before.gba\n"
        for fault in ("old address", "stat", "read", "short"):
            with self.subTest(fault=fault):
                card = self.card / fault
                folder = card / "ROMS/GBA"
                a, b = folder / "First.gba", folder / "Second.gba"
                favorites = card / "Bird/state/favorites.txt"
                touch(favorites)
                favorites.write_bytes(old)
                folder.mkdir(parents=True)
                (folder / "Before.gba").write_bytes(b"copy")
                age_tree(card)
                run_index(str(card))
                (folder / "Before.gba").rename(a)
                b.write_bytes(b"copy")
                os.utime(folder, (OLD + 60,) * 2)
                stat, digest = pathlib.Path.stat, INDEX.file_digest

                def measure(path, *args, **kwargs):
                    if path == folder / "Before.gba" and fault == "old address":
                        raise OSError(errno.EIO, "old address")
                    if path == b and fault == "stat":
                        raise OSError(errno.EIO, "stat")
                    return stat(path, *args, **kwargs)

                def sample(path, size, gate):
                    if path == b:
                        if fault == "read":
                            raise OSError(errno.EIO, "read")
                        if fault == "short":
                            return digest(path, size + 1, gate)
                    return digest(path, size, gate)

                with patch.object(pathlib.Path, "stat", measure), patch.object(INDEX, "file_digest", sample):
                    run_index(str(card))
                self.assertEqual(favorites.read_bytes(), old)
                # No folder timestamp changes before the retry.
                b.write_bytes(b"else")
                run_index(str(card))
                self.assertEqual(favorites.read_bytes(), b"/storage/roms/GBA/First.gba\n")

    def test_tilt_cartridge_gets_mgba_once(self) -> None:
        def cartridge(kind: int) -> bytes:
            rom = bytearray(0x8000)
            rom[0x147] = kind
            return bytes(rom)

        folder = self.card / "ROMS" / "GBC"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "Tilt.gbc").write_bytes(cartridge(0x22))
        (folder / "Plain.gbc").write_bytes(cartridge(0x1B))
        (folder / "Mine.gbc").write_bytes(cartridge(0x22))
        (folder / "Broken.zip").write_bytes(b"not an archive")
        with zipfile.ZipFile(folder / "Packed.zip", "w", zipfile.ZIP_DEFLATED) as packed:
            packed.writestr("Packed.gbc", cartridge(0x22))
        choices = self.card / "Bird" / "state" / "play-choices"
        choices.parent.mkdir(parents=True, exist_ok=True)
        choices.write_bytes(b"/storage/roms/GBC/Mine.gbc\tgambatte\t-\n")
        run_index(str(self.card))
        lines = choices.read_bytes().split(b"\n")
        self.assertEqual(sorted(lines), [
            b"", b"/storage/roms/GBC/Mine.gbc\tgambatte\t-",
            b"/storage/roms/GBC/Packed.zip\tmgba\t-", b"/storage/roms/GBC/Tilt.gbc\tmgba\t-"])
        # The person takes the choice back: it stays taken back, also when the library changes.
        choices.write_bytes(b"")
        (folder / "New.gbc").write_bytes(cartridge(0x1B))
        run_index(str(self.card))
        self.assertEqual(choices.read_bytes(), b"")

    def test_a_list_the_menu_changes_meanwhile_is_not_written_over(self) -> None:
        state, snes = self.card / "Bird" / "state", self.card / "ROMS" / "SNES"
        for folder in (state, snes):
            folder.mkdir(parents=True, exist_ok=True)
        (snes / "Old.sfc").write_bytes(b"game")
        favorites = state / "favorites.txt"
        favorites.write_text("/storage/roms/SNES/Old.sfc\n")
        age_tree(self.card)
        run_index(str(self.card))
        (snes / "Old.sfc").rename(snes / "New.sfc")
        os.utime(snes, (OLD + 60,) * 2)
        flush, presses = os.fsync, []
        temporary = state / ".favorites.txt.tmp"

        def press(fd) -> None:
            flush(fd)
            if (len(presses) < many and temporary.exists()
                    and os.path.samestat(os.fstat(fd), temporary.stat())):
                presses.append(f"system:S{len(presses)}\n")
                favorites.write_text("/storage/roms/SNES/Old.sfc\n" + "".join(presses))

        many = 9
        with patch.object(os, "fsync", press):
            run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "/storage/roms/SNES/Old.sfc\nsystem:S0\nsystem:S1\nsystem:S2\n")
        self.assertEqual([p.name for p in state.glob(".favorites*")], [])
        # Retry even if no folder changed. The fourth press gets through too.
        many = 4
        with patch.object(os, "fsync", press):
            run_index(str(self.card))
        self.assertEqual(favorites.read_text(),
                         "/storage/roms/SNES/New.sfc\nsystem:S0\nsystem:S1\nsystem:S2\nsystem:S3\n")

    def test_all_lists_are_ready_when_the_catalog_changes(self) -> None:
        old = b"/storage/roms/MD/.as/megadrive/Before.md\r\n"
        new = b"/storage/roms/MD/.as/megadrive/After.md\r\n"
        extra = b"/storage/roms/MD/.as/megadrive/Other.md\n"
        # Behind a running menu, which reads the lists again with a new catalog.
        behind = ("--pause-while", str(self.card / "no-game-*"))
        for fault in ("none", "list read", "marks read", "list write", "one launch", "busy"):
            with self.subTest(fault=fault):
                card = self.card / fault
                games, state = card / "ROMS/megadrive", card / "Bird/state"
                touch(games / "Before.md")
                (games / "Other.md").write_bytes(b"different")
                favorites, recent = state / "favorites.txt", state / "recent.txt"
                group = card / "Bird/players/2/collections/Group.txt"
                group.parent.mkdir(parents=True)
                state.mkdir(parents=True)
                favorites.write_bytes(old)
                recent.write_bytes(old * 2)
                group.write_bytes(old)
                age_tree(card)
                run_index(str(card))
                catalog = state / "library.catalog"
                cache = card / "Bird/library/index-state.json"
                marks = card / "Bird/library/address-marks.json"
                before = catalog.read_bytes(), cache.read_bytes(), marks.read_bytes()
                (games / "Before.md").rename(games / "After.md")
                os.utime(games, (OLD + 60,) * 2)
                write, read, whole = CATALOG.write_atomic, pathlib.Path.read_bytes, INDEX.whole_list
                seen, launches = [], []

                def read_list(path):
                    if (fault == "list read" and path == recent) or (fault == "marks read" and path == marks):
                        raise OSError(errno.EIO, "read")
                    return whole(path)

                def observe(path, data, expected=None):
                    if path == recent:
                        self.assertEqual(expected, read(path))
                        if fault == "list write":
                            raise OSError(errno.ENOSPC, "write")
                        if fault == "busy" or (fault == "one launch" and not launches):
                            launches.append(extra)
                            recent.write_bytes(expected + extra)
                    result = write(path, data, expected)
                    if path == catalog:
                        seen.append((read(favorites), read(recent), read(group)))
                    return result

                with patch.object(INDEX, "whole_list", read_list), \
                     patch.object(CATALOG, "write_atomic", observe):
                    run_index(*behind, str(card))
                    failed = fault not in ("none", "one launch")
                    if failed:
                        # New games don't wait for a list: the catalog is out,
                        # and the next scan looks again.
                        self.assertIn(new.rstrip(), catalog.read_bytes())
                        self.assertTrue(json.loads(read(cache))["lists_pending"])
                        self.assertEqual(read(marks), before[2])
                        self.assertEqual(read(recent), old * 2 + b"".join(launches))
                        if fault == "busy":
                            self.assertEqual(len(launches), 3)
                        fault = "none"
                        run_index(*behind, str(card))
                    run_index(*behind, str(card))
                self.assertEqual((read(favorites), read(recent), read(group)),
                                 (new, new * 2 + b"".join(launches), new))
                self.assertNotIn("lists_pending", json.loads(read(cache)))
                if not failed:
                    self.assertEqual(seen, [(new, new * 2 + b"".join(launches), new)])
                self.assertIn(new.rstrip(), catalog.read_bytes())

    def test_a_run_the_menu_waits_for_publishes_before_the_search(self) -> None:
        """It has a time limit: a search cut off must not cost the new list."""
        games = self.card / "ROMS/GBA"
        touch(self.card / "Bird/state/favorites.txt")
        (self.card / "Bird/state/favorites.txt").write_bytes(b"/storage/roms/GBA/Before.gba\n")
        games.mkdir(parents=True)
        (games / "Before.gba").write_bytes(b"game")
        age_tree(self.card)
        run_index(str(self.card))
        (games / "Before.gba").rename(games / "After.gba")
        os.utime(games, (OLD + 60,) * 2)

        class Cut(BaseException):
            pass

        with patch.object(INDEX, "renamed_files", side_effect=Cut), self.assertRaises(Cut):
            run_index(str(self.card))
        self.assertIn(b"After.gba", (self.card / "Bird/state/library.catalog").read_bytes())
        run_index(str(self.card))
        self.assertEqual((self.card / "Bird/state/favorites.txt").read_bytes(), b"/storage/roms/GBA/After.gba\n")

    def test_a_match_by_name_gives_the_list_takeover_one_address(self) -> None:
        """other_lists.py takes one file of the first card for each game, also
        where several games there share a name."""
        first = self.card / "first/NDS"
        first.mkdir(parents=True)
        (first / "Game.nds").write_bytes(b"one")
        (first / "Game.zip").write_bytes(b"two")
        other = self.card / "other/NDS"
        other.mkdir(parents=True)
        (other / "Game.nds").write_bytes(b"two")
        facts = self.card.parent / "second-card.json"
        facts.write_text(json.dumps({"id": "name", "roots": [
            ["ROMS", "NDS", "x", str(other), [".nds", ".zip"]]]}))
        second = INDEX.SecondCard(facts, {}, INDEX.ContentGate(None), time.time_ns())
        mine = {"game": [first / "Game.nds", first / "Game.zip"]}
        self.assertEqual(list(second.files("ROMS", "NDS", self.card / "first", mine, True)), [])
        self.assertEqual([entry[2] for entry in second.addressed], [first / "Game.zip"])

    def test_added_and_removed_files_are_picked_up(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        touch(self.card / "ROMS/GBA/C.gba")
        age_tree(self.card)
        run_index(str(self.card))
        touch(self.card / "ROMS/SNES/B.sfc")
        (self.card / "ROMS/GBA/C.gba").unlink()
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["catalog"], "written")
        self.assertEqual(result["games"], "2")
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertIn("ROMS/SNES/B.sfc", inventory)
        self.assertNotIn("C.gba", inventory)

    def test_racy_folder_is_listed_again(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        run_index(str(self.card))  # folders were just modified: not trusted
        result = self.summary(run_index(str(self.card)))
        self.assertNotEqual(result["folders_listed"], "0")

    def test_no_folder_is_renamed(self) -> None:
        for name in ("ROMS/sfc/Mario.smc", "ROMS/megadrive/Sonic.md", "ROMS/SNES/Zelda.sfc",
                     "ROMS/Nintendo - Game Boy/Tetris.gb", "ROMS/loose.gba", "ROMS/mystery.zip",
                     "MEDIA/Music/Album/Song.mp3", "MEDIA/LISTEN/Own.mp3", "MEDIA/clip.mkv"):
            touch(self.card / name)
        run_index(str(self.card))
        for name in ("ROMS/sfc/Mario.smc", "ROMS/megadrive/Sonic.md", "ROMS/Nintendo - Game Boy/Tetris.gb",
                     "MEDIA/Music/Album/Song.mp3", "ROMS/mystery.zip"):
            self.assertTrue((self.card / name).exists(), name)
        # Loose files are no folder of anybody's: they still move.
        self.assertTrue((self.card / "ROMS/GBA/loose.gba").exists())
        self.assertTrue((self.card / "MEDIA/WATCH/clip.mkv").exists())
        self.assertFalse((self.card / "ROMS/MD").exists())
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        for path in ("SNES/.as/sfc/Mario.smc", "MD/.as/megadrive/Sonic.md",
                     "GB/.as/Nintendo - Game Boy/Tetris.gb", "LISTEN/.as/Music/Album/Song.mp3",
                     "LISTEN/Own.mp3"):
            self.assertIn(path, inventory)
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("ROMS/mystery.zip", report)
        self.assertNotIn("ROMS/megadrive", report)
        data = self.catalog.read_bytes()
        self.assertIn(b"/storage/media/LISTEN/.as/Music/Album/Song.mp3", data)
        self.assertEqual(run_index(str(self.card)).count("catalog=unchanged"), 1)

    def test_one_name_in_two_folders_is_listed_once(self) -> None:
        touch(self.card / "ROMS/SNES/Same.sfc")
        (self.card / "ROMS/sfc").mkdir(parents=True)
        (self.card / "ROMS/sfc/Same.sfc").write_bytes(b"other")
        self.assertEqual(self.summary(run_index(str(self.card)))["games"], "1")
        self.assertEqual((self.card / "ROMS/SNES/Same.sfc").read_bytes(), b"")
        self.assertEqual((self.card / "ROMS/sfc/Same.sfc").read_bytes(), b"other")
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("ROMS/sfc/Same.sfc (also in ROMS/SNES)", report)

    def test_tester_card_metadata_and_unplaced_files(self) -> None:
        long_name = "A" * 240 + ".gba"
        visible = (
            "ROMS/GBA/Pokémon.gba", "ROMS/GBA/日本語.gba",
            f"ROMS/GBA/{long_name}", "ROMS/GBA/Archive.zip",
            "ROMS/PS/Collection/Disc 1.chd", "ROMS/PS/Collection/Disc 2.chd",
            "ROMS/PS/Collection/Play.m3u",
        )
        excluded = (
            "ROMS/GBA/._Pokémon.gba", "ROMS/GBA/.DS_Store",
            "ROMS/GBA/.Spotlight-V100/fake.gba",
            "ROMS/GBA/System Volume Information/Fake.gba",
            "ROMS/GBA/$RECYCLE.BIN/Fake.gba",
            "ROMS/Mystery/Unplaced.zip", "ROMS/loose.zip",
        )
        for name in visible + excluded:
            touch(self.card / name)
        (self.card / "ROMS/SNES").mkdir()
        (self.card / "ROMS/PS/Collection/Play.m3u").write_text("Disc 1.chd\nDisc 2.chd\n")
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["games"], str(len(visible)))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertEqual({row.split("\t")[3] for row in inventory.splitlines()[1:]},
                         set(visible))
        for name in excluded:
            self.assertNotIn(name, inventory)
            self.assertTrue((self.card / name).exists())
        data = self.catalog.read_bytes()
        self.assertIn("日本語.gba".encode(), data)
        self.assertNotIn(b"Fake.gba", data)
        self.export_catalog("metadata", visible)
        report = self.card / "Bird/library/report.txt"
        self.assertIn("ROMS/Mystery/", report.read_text())
        self.assertIn("ROMS/loose.zip", report.read_text())
        # Unplaced content can change while the catalogue identity stays put.
        touch(self.card / "ROMS/Unknown/Another.zip")
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["catalog"], "unchanged")
        self.assertIn("ROMS/Unknown/", report.read_text())
        self.assertEqual(self.catalog.read_bytes(), data)
        before = report.stat().st_mtime_ns
        run_index(str(self.card))
        self.assertEqual(report.stat().st_mtime_ns, before)

    def test_case_distinct_provider_paths_are_not_silently_discarded(self) -> None:
        upper = self.card / "ROMS/GBA/Case.gba"
        lower = self.card / "ROMS/GBA/case.gba"
        touch(upper)
        if lower.exists():
            self.skipTest("case-insensitive filesystem cannot create distinct names")
        touch(lower)
        touch(self.card / "ROMS/gba/Unplaced.gba")
        result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["games"], "2")
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertIn("ROMS/GBA/Case.gba", inventory)
        self.assertIn("ROMS/GBA/case.gba", inventory)
        self.assertTrue((self.card / "ROMS/gba/Unplaced.gba").exists())
        self.assertIn("ROMS/gba -> ROMS/GBA (target exists)",
                      (self.card / "Bird/library/report.txt").read_text())

    def test_case_insensitive_duplicate_refuses_overwrite(self) -> None:
        upper = self.card / "ROMS/GBA/Case.gba"
        upper.parent.mkdir(parents=True)
        upper.write_bytes(b"original")
        lower = upper.with_name("case.gba")
        try:
            with lower.open("xb") as other:
                other.write(b"distinct")
        except FileExistsError:
            pass
        else:
            self.skipTest("case-sensitive filesystem supports distinct filenames")
        self.assertEqual(upper.read_bytes(), b"original")
        self.assertEqual(lower.read_bytes(), b"original")
        self.assertEqual(self.summary(run_index(str(self.card)))["games"], "1")
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertIn("ROMS/GBA/Case.gba", inventory)
        self.assertNotIn("ROMS/GBA/case.gba", inventory)
        self.assertEqual(upper.read_bytes(), b"original")

    def test_case_normalization_beside_another_name(self) -> None:
        touch(self.card / "ROMS/gba/B.gba")
        touch(self.card / "ROMS/gameboy advance/C.gba")
        touch(self.card / "ROMS/A.gba")
        original = INDEX.list_dir
        def ordered(path):
            entries = original(path)
            return sorted(entries, key=lambda entry: {"gba": 0, "gameboy advance": 1}.get(entry.name, 2))
        with patch.object(INDEX, "list_dir", side_effect=ordered):
            result = self.summary(run_index(str(self.card)))
        self.assertEqual(result["games"], "3")
        for name in ("GBA/A.gba", "GBA/B.gba", "gameboy advance/C.gba"):
            self.assertTrue((self.card / "ROMS" / name).exists())

    def test_ten_thousand_games_and_unchanged_reuse(self) -> None:
        for i in range(10000):
            touch(self.card / f"ROMS/GBA/{i // 1000}/Title {i:05}.gba")
        age_tree(self.card)
        result = self.summary(self.measured_index("fresh"))
        self.assertEqual(result["games"], "10000")
        data = self.catalog.read_bytes()
        self.assertEqual(struct.unpack_from("<I", data, 24)[0], 10000)
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertEqual({row.split("\t")[3] for row in inventory.splitlines()[1:]},
                         {f"ROMS/GBA/{i // 1000}/Title {i:05}.gba" for i in range(10000)})
        second = self.summary(self.measured_index("unchanged"))
        self.assertEqual(second["catalog"], "unchanged")
        self.assertEqual(second["folders_listed"], "0")
        self.assertEqual(second["games"], "10000")
        self.assertEqual(self.catalog.read_bytes(), data)
        self.export_catalog("bulk", (f"ROMS/GBA/{i // 1000}/Title {i:05}.gba" for i in range(10000)))

    def test_dry_run_moves_nothing(self) -> None:
        touch(self.card / "ROMS/loose.gba")
        run_index("--dry-run", str(self.card))
        self.assertTrue((self.card / "ROMS/loose.gba").exists())
        self.assertFalse(self.catalog.exists())

    def test_other_folder_names_are_listed_where_they_lie(self) -> None:
        for name in ("MD/Sonic.md", "megadrive/Sonic.md", "megadrive/Shelf/Streets.md", "genesis/Ristar.md",
                     "genesis/Shelf/Streets.md", "SNES/Zelda.sfc", "arcade/pacman.zip", "weird/a.md"):
            touch(self.card / "ROMS" / name)
        run_index(str(self.card))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        for path in ("MD/Sonic.md",
                     "MD/.as/genesis/Ristar.md", "SNES/Zelda.sfc", "FBNEO/.as/arcade/pacman.zip"):
            self.assertIn(path, inventory)
        # The same name again is left out and said, never listed twice over one save.
        self.assertNotIn(".as/megadrive/Sonic.md", inventory)
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("ROMS/megadrive/Sonic.md (also in ROMS/MD)", report)
        self.assertIn("ROMS/megadrive/Shelf/Streets.md (also in ROMS/genesis)", report)
        self.assertTrue((self.card / "ROMS/megadrive/Sonic.md").exists())
        self.assertFalse((self.card / "ROMS/MD/.as").exists())   # mounts are made on the handheld only
        # Unchanged folders are not listed again, and a removed one leaves the list.
        self.assertIn("catalog=unchanged", run_index(str(self.card)))
        shutil.rmtree(self.card / "ROMS/genesis")
        run_index(str(self.card))
        self.assertNotIn("Ristar", (self.card / "Bird/library/inventory.tsv").read_text())

    def test_a_favorite_in_another_folder_name_follows_its_rename(self) -> None:
        (self.card / "ROMS/megadrive").mkdir(parents=True)
        (self.card / "ROMS/megadrive/Sonic.md").write_bytes(b"a game")
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True, exist_ok=True)
        favorites.write_bytes(b"/storage/roms/MD/.as/megadrive/Sonic.md\n")
        run_index(str(self.card))
        (self.card / "ROMS/megadrive/Sonic.md").rename(self.card / "ROMS/megadrive/Sonic (USA).md")
        run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "/storage/roms/MD/.as/megadrive/Sonic (USA).md\n")

    def test_a_favorite_song_in_another_folder_name_follows_its_rename(self) -> None:
        (self.card / "MEDIA/Music").mkdir(parents=True)
        (self.card / "MEDIA/Music/Song.mp3").write_bytes(b"a song")
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True, exist_ok=True)
        favorites.write_bytes(b"/storage/media/LISTEN/.as/Music/Song.mp3\n")
        run_index(str(self.card))
        (self.card / "MEDIA/Music/Song.mp3").rename(self.card / "MEDIA/Music/The Song.mp3")
        run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "/storage/media/LISTEN/.as/Music/The Song.mp3\n")

    def test_a_folder_whose_name_says_nothing_goes_by_its_files(self) -> None:
        for name in ("Favs/Sonic.md", "Favs/Shelf/Streets.md", "Favs/Packed.zip",
                     "atari/Combat.a26", "atari/Centipede.a52", "atari/Unsure.bin",
                     "mystery/game.zip", "screenshots/x.md", "bios/y.gba"):
            touch(self.card / "ROMS" / name)
        run_index(str(self.card))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        for path in ("MD/.as/Favs/Sonic.md", "MD/.as/Favs/Shelf/Streets.md", "MD/.as/Favs/Packed.zip",
                     "A2600/.as/atari/Combat.a26", "A5200/.as/atari/Centipede.a52"):
            self.assertIn(path, inventory)
        for gone in ("Unsure.bin", "mystery", "screenshots", "bios"):
            self.assertNotIn(gone, inventory)
        report = (self.card / "Bird/library/report.txt").read_text()
        self.assertIn("ROMS/mystery/", report)
        self.assertNotIn("ROMS/Favs/", report)
        self.assertEqual(self.summary(run_index(str(self.card)))["catalog"], "unchanged")
        # A favorite there follows its file's new name.
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True, exist_ok=True)
        (self.card / "ROMS/Favs/Sonic.md").write_bytes(b"a game")
        favorites.write_bytes(b"/storage/roms/MD/.as/Favs/Sonic.md\n")
        run_index("--force", str(self.card))
        (self.card / "ROMS/Favs/Sonic.md").rename(self.card / "ROMS/Favs/Sonic 1.md")
        run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "/storage/roms/MD/.as/Favs/Sonic 1.md\n")

    def test_rename_preserves_every_recent_launch(self) -> None:
        games = self.card / "ROMS/GBA"
        touch(games / "Old.gba")
        (games / "Other.gba").write_bytes(b"other")
        old = b"/storage/roms/GBA/Old.gba"
        new = b"/storage/roms/GBA/New.gba"
        other = b"/storage/roms/GBA/Other.gba"
        prefix = new + b"\napp:example\n" + old + b" \r\n"
        logs = {
            "state": (b"\n" + old + b"\r\n\n" + other + b"\n" + old + b"\n",
                      b"\n" + new + b"\r\n\n" + other + b"\n" + new + b"\n"),
            "players/2": (prefix + old, prefix + new),
        }
        for folder, (log, _) in logs.items():
            top = self.card / "Bird" / folder
            (top / "collections").mkdir(parents=True)
            (top / "recent.txt").write_bytes(log)
            # A collection can have the same name as the log.
            (top / "collections/recent.txt").write_bytes(old + b"\r\n" + new + b"\n")
        age_tree(self.card)
        run_index("--no-normalize", str(self.card))
        (games / "Old.gba").rename(games / "New.gba")
        os.utime(games, (OLD + 60, OLD + 60))
        run_index("--no-normalize", str(self.card))
        for folder, (_, expected) in logs.items():
            top = self.card / "Bird" / folder
            self.assertEqual((top / "recent.txt").read_bytes(), expected)
            self.assertEqual((top / "collections/recent.txt").read_bytes(), new + b"\r\n")
        with patch.object(CATALOG, "write_atomic", side_effect=AssertionError("rewrote an unchanged file")):
            run_index("--no-normalize", str(self.card))

    def test_es_de_retries_a_list_the_card_could_not_read(self) -> None:
        touch(self.card / "ROMS/MD/One.md")
        source = self.card / "ES-DE/gamelists/megadrive/gamelist.xml"
        source.parent.mkdir(parents=True)
        source.write_text("<game><path>./One.md</path><favorite>true</favorite></game>")
        read = pathlib.Path.read_text

        def fail(path, *args, **kwargs):
            if path == source:
                raise OSError(errno.EIO, "card")
            return read(path, *args, **kwargs)

        favorites = self.card / "Bird/state/favorites.txt"
        with patch.object(pathlib.Path, "read_text", fail):
            run_index(str(self.card))
        self.assertFalse(favorites.exists())
        run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "/storage/roms/MD/One.md\n")

    def test_es_de_favorites_use_the_names_visible_in_the_menu(self) -> None:
        for name in ("MD/One.md", "megadrive/One.md", "megadrive/Cafe\u0301.md",
                     "megadrive/Local/Three.md", "megadrive/images/Hidden.md"):
            touch(self.card / "ROMS" / name)
        source = self.card / "ES-DE/gamelists/megadrive/gamelist.xml"
        source.parent.mkdir(parents=True)
        source.write_text("".join(f"<game><path>./{name}</path><favorite>true</favorite></game>"
                                  for name in ("One.md", "Cafe\u0301.md", "images/Hidden.md",
                                               "local/THREE.md", "One.md")))
        run_index(str(self.card))
        favorites = self.card / "Bird/state/favorites.txt"
        expected = ["/storage/roms/MD/One.md", "/storage/roms/MD/.as/megadrive/Café.md",
                    "/storage/roms/MD/.as/megadrive/Local/Three.md"]
        self.assertEqual(favorites.read_text().splitlines(), expected)
        for name in expected:
            self.assertIn(name.encode(), self.catalog.read_bytes())
        # The game is still off the list when a copy in MD takes over.
        favorites.write_text("")
        touch(self.card / "ROMS/MD/Local/Three.md")
        run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "")

    def test_es_de_finds_a_few_favorites_in_a_large_folder(self) -> None:
        for i in range(80):
            touch(self.card / f"ROMS/MD/Games/One{i:02}.md")
        source = self.card / "gamelists/megadrive/gamelist.xml"
        source.parent.mkdir(parents=True)
        favorites = self.card / "Bird/state/favorites.txt"
        for names in [("One07.md",), ("One79.md", "ONE00.MD", "Gone.md")]:
            source.write_text("".join(f"<game><path>Games/{name}</path><favorite>true</favorite></game>"
                                      for name in names))
            run_index(str(self.card))
        self.assertEqual(favorites.read_text().splitlines(),
                         [f"/storage/roms/MD/Games/One{i:02}.md" for i in (7, 79, 0)])
        with patch.object(INDEX, "es_addresses", side_effect=AssertionError("read an unchanged list")):
            run_index(str(self.card))

    def test_es_de_favorites_and_media_are_taken_over(self) -> None:
        for name in ("megadrive/Sonic.md", "megadrive/Hacks/Streets & Rage.md", "megadrive/Plain.md",
                     "SNES/Super.sfc"):
            touch(self.card / "ROMS" / name)
        lists = self.card / "ES-DE/gamelists"
        for system, games in (("megadrive", [("./Sonic.md", "true"), ("./Hacks/Streets &amp; Rage.md", "true"),
                                             ("./Plain.md", "false"), ("./Gone.md", "true"),
                                             ("./../../x.md", "true")]),
                              ("snes", [("./Super.sfc", "true")])):
            (lists / system).mkdir(parents=True)
            (lists / system / "gamelist.xml").write_text(
                '<?xml version="1.0"?>\n<alternativeEmulator><label>x</label></alternativeEmulator>\n<gameList>\n'
                + "".join(f"<game>\n<path>{path}</path>\n<favorite>{is_it}</favorite>\n</game>\n"
                          for path, is_it in games) + "</gameList>\n")
        (self.card / "ES-DE/downloaded_media/megadrive/covers").mkdir(parents=True)
        favorites = self.card / "Bird/state/favorites.txt"
        favorites.parent.mkdir(parents=True)
        favorites.write_text("/storage/roms/SNES/Mine.sfc")
        run_index(str(self.card))
        self.assertEqual(favorites.read_text().split(),
                         ["/storage/roms/SNES/Mine.sfc", "/storage/roms/MD/.as/megadrive/Sonic.md",
                          "/storage/roms/MD/.as/megadrive/Hacks/Streets", "&", "Rage.md",
                          "/storage/roms/SNES/Super.sfc"])
        self.assertEqual((self.card / "Bird/library/es-media").read_text(),
                         f"MD\t{self.card}/ES-DE/downloaded_media/megadrive\n")
        # One taken off here stays off, also after a change.
        favorites.write_text("")
        touch(self.card / "ROMS/megadrive/New.md")
        run_index(str(self.card))
        self.assertEqual(favorites.read_text(), "")

    def test_a_sorted_folder_keeps_its_console_for_shared_endings(self) -> None:
        folder = self.card / "ROMS/handheld"
        for name in ("One.gba", "Two.zip"):
            touch(folder / name)
        noted = self.card / "Bird/state/folder-systems"

        def listed(*args: str) -> list[str]:
            run_index(*args, str(self.card))
            inventory = (self.card / "Bird/library/inventory.tsv").read_text()
            return sorted(set(re.findall(r"[A-Z0-9]+/\.as/handheld/[\w.]+", inventory)))

        self.assertEqual(listed(), ["GBA/.as/handheld/One.gba", "GBA/.as/handheld/Two.zip"])
        self.assertEqual(noted.read_text(), "handheld\tGBA\n")
        touch(folder / "Three.sfc")
        both = ["GBA/.as/handheld/One.gba", "GBA/.as/handheld/Two.zip", "SNES/.as/handheld/Three.sfc"]
        self.assertEqual(listed(), both)
        self.assertEqual(listed("--force"), both)
        (folder / "One.gba").unlink()
        self.assertEqual(listed(), both[1:])
        # The player's choice wins, and stays.
        choices = self.card / "Bird/state/folder-consoles"
        choices.write_text("handheld\tSNES\n")
        self.assertEqual(listed(), ["SNES/.as/handheld/Three.sfc", "SNES/.as/handheld/Two.zip"])
        choices.unlink()
        self.assertEqual(listed(), both[1:])
        # Without the note an unchanged folder reads as before.
        (folder / "Three.sfc").unlink()
        touch(folder / "One.gba")
        before = listed()
        noted.unlink()
        self.assertEqual(listed("--force"), before)
        self.assertEqual(noted.read_text(), "handheld\tGBA\n")

    def test_unreadable_choices_and_a_damaged_old_folder_name(self) -> None:
        touch(self.card / "ROMS/handheld/One.gba")
        touch(self.card / "ROMS/More/Two.zip")
        choices = self.card / "Bird/state/folder-consoles"
        choices.parent.mkdir(parents=True)
        choices.write_text("More\tSNES\n")
        run_index(str(self.card))
        state_path = self.card / "Bird/library/index-state.json"
        state = json.loads(state_path.read_bytes())
        del state["sum"]  # older cards
        original = state["dirs"].copy()
        choices.unlink()
        choices.mkdir()
        for key in ("ROMS", "ROMS/LOST/.as/handheld"):
            with self.subTest(key=key):
                state["dirs"] = original.copy()
                if key == "ROMS":
                    state["dirs"][key] = [None, [], []]
                else:
                    state["dirs"][key] = state["dirs"].pop("ROMS/GBA/.as/handheld")
                state_path.write_text(json.dumps(state))
                (self.card / "Bird/library/inventory.tsv").unlink(missing_ok=True)
                run_index(str(self.card))
                inventory = (self.card / "Bird/library/inventory.tsv").read_text()
                self.assertIn("GBA/.as/handheld/One.gba", inventory)
                self.assertIn("SNES/.as/More/Two.zip", inventory)
                self.assertTrue(choices.is_dir())

    def test_only_the_player_can_name_a_folder(self) -> None:
        for name in ("Favs/Packed.zip", "Sonic/Sonic.md", "mystery/game.zip", "Docs/notes.doc"):
            touch(self.card / "ROMS" / name)
        run_index(str(self.card))
        listed = self.card / "Bird/library/unknown-folders"
        # Favs holds only a .zip: asked. A folder with no game in it is not.
        self.assertEqual([line.split("\t")[:2] for line in listed.read_text().splitlines()],
                         [["Favs", ""], ["mystery", ""]])
        self.assertIn("SNES=SNES;", listed.read_text())
        choices = self.card / "Bird/state/folder-consoles"
        choices.parent.mkdir(parents=True, exist_ok=True)
        choices.write_text("Favs\tMD\nmystery\t-\nSonic\tNOPE\n")
        run_index(str(self.card))
        inventory = (self.card / "Bird/library/inventory.tsv").read_text()
        self.assertIn("MD/.as/Favs/Packed.zip", inventory)
        self.assertNotIn("mystery", inventory)
        self.assertIn("MD/.as/Sonic/Sonic.md", inventory)   # a choice of no system counts for nothing
        self.assertEqual([line.split("\t")[:2] for line in listed.read_text().splitlines()],
                         [["Favs", "MD"], ["mystery", "-"]])

    def test_the_menu_is_told_of_each_folder_once(self) -> None:
        for name in ("Pok\u00e9 [hacks]/a.zip", "other/b.zip"):
            touch(self.card / "ROMS" / name)
        paths = INDEX.Paths(self.card, self.catalog)
        unknown: list = []
        INDEX.as_folders(paths, unknown=unknown)
        paths.library.mkdir(parents=True)
        notice = self.card / "menu-notice"
        said = []
        for _ in range(3):
            INDEX.tell_unknown(paths, unknown, notice)
            said.append(notice.read_text() if notice.exists() else None)
            notice.unlink(missing_ok=True)
        self.assertEqual(said, ["notice 6000 unknown-folder POKE ?HACKS?\n",
                                "notice 6000 unknown-folder OTHER\n", None])
        notice.write_text("warning 3000 x\n")
        (self.card / "Bird/state/folders-told").unlink()
        INDEX.tell_unknown(paths, unknown, notice)
        self.assertEqual(notice.read_text(), "warning 3000 x\n")
        INDEX.tell_unknown(paths, [], None)
        self.assertFalse((self.card / "Bird/library/unknown-folders").exists())

    def test_empty_card_gets_folders_and_empty_catalogue(self) -> None:
        self.card.mkdir()
        run_index(str(self.card))
        self.assertTrue((self.card / "ROMS").is_dir())
        self.assertTrue((self.card / "MEDIA").is_dir())
        data = self.catalog.read_bytes()
        counts = struct.unpack_from("<IIII", data, 20)
        self.assertEqual(counts, (0, 0, 0, 0))

    def test_scummvm_folder_without_a_hook_still_shows(self) -> None:
        games = self.card / "ROMS/SCUMMVM"
        touch(games / "Beneath a Steel Sky/sky.dsk")
        touch(games / "Flight of the Amazon Queen/queen/queen.1")     # unpacked twice deep
        (games / "Own").mkdir(parents=True)
        (games / "Own/mine.scummvm").write_text("monkey")
        touch(games / "Own/monkey.000")
        (games / "Still copying").mkdir()
        run_index(str(self.card))
        hooks = sorted(p.relative_to(games).as_posix() for p in games.rglob("*.scummvm"))
        self.assertEqual(hooks, ["Beneath a Steel Sky/Beneath a Steel Sky.scummvm",
                                 "Flight of the Amazon Queen/queen/Flight of the Amazon Queen.scummvm",
                                 "Own/mine.scummvm"])
        self.assertEqual((games / "Own/mine.scummvm").read_text(), "monkey")
        data = self.catalog.read_bytes()
        self.assertEqual(struct.unpack_from("<IIII", data, 20)[1], 3)
        age_tree(self.card)
        run_index(str(self.card))
        self.assertEqual(sorted(p.relative_to(games).as_posix() for p in games.rglob("*.scummvm")), hooks)

    def test_wolfenstein_and_out_run_folders_get_their_file(self) -> None:
        roms = self.card / "ROMS"
        touch(roms / "WOLF/Wolfenstein 3D/VSWAP.WL6")
        touch(roms / "WOLF/Spear/sod/vswap.sod")                  # unpacked twice deep
        touch(roms / "WOLF/Not one/readme.txt")
        touch(roms / "OUTRUN/epr-10380b.133")                     # loose in the folder itself
        touch(roms / "OUTRUN/Japan/other.133")
        touch(roms / "ONSCRIPTER/Novel/nscript.dat")
        run_index(str(self.card))
        made = sorted(p.relative_to(roms).as_posix() for p in roms.rglob("*") if p.suffix in (".ecwolf", ".game", ".ons"))
        self.assertEqual(made, ["ONSCRIPTER/Novel/Novel.ons", "OUTRUN/Out Run.game", "WOLF/Spear/sod/Spear.ecwolf",
                                "WOLF/Wolfenstein 3D/Wolfenstein 3D.ecwolf"])
        self.assertEqual(struct.unpack_from("<IIII", self.catalog.read_bytes(), 20)[1], 4)
        age_tree(self.card)
        run_index(str(self.card))
        self.assertEqual(len(list(roms.rglob("*.game"))), 1)

    def test_a_folder_of_another_name_gets_its_hook(self) -> None:
        touch(self.card / "ROMS/scumm/Game/data")
        run_index(str(self.card))
        self.assertTrue((self.card / "ROMS/scumm/Game/Game.scummvm").exists())
        self.assertIn("SCUMMVM/.as/scumm/Game/Game.scummvm",
                      (self.card / "Bird/library/inventory.tsv").read_text())

    def test_header_output_compiles_the_same_identity(self) -> None:
        touch(self.card / "ROMS/SNES/A.sfc")
        age_tree(self.card)
        run_index(str(self.card))
        header = pathlib.Path(self.temporary.name) / "catalog.h"
        run_index("--header-output", str(header), str(self.card))
        content_id = CATALOG.catalog_binary_id(self.catalog.read_bytes())
        text = header.read_text()
        self.assertIn(
            f"CATALOG_CONTENT_ID_A 0x{int.from_bytes(content_id[:8], 'little'):016x}UL",
            text,
        )


class BinaryFormatTests(unittest.TestCase):
    def test_header_layout(self) -> None:
        system = CATALOG.SYSTEMS[0]
        data = CATALOG.render_binary(
            [(system, [("A", f"/storage/roms/{system.directory}/a.a26", "a")])], []
        )
        self.assertEqual(data[:8], b"BIRDCAT\0")
        version, header_bytes, file_bytes = struct.unpack_from("<III", data, 8)
        self.assertEqual((version, header_bytes, file_bytes), (1, 128, len(data)))
        # Identity is SHA-256 of the file with the identity field zeroed.
        zeroed = bytearray(data)
        zeroed[64:80] = bytes(16)
        import hashlib

        self.assertEqual(hashlib.sha256(bytes(zeroed)).digest()[:16], data[64:80])

    def test_empty_catalogue_header_compiles_shape(self) -> None:
        rendered = CATALOG.render([], [])
        self.assertIn("catalog_entry_name_offsets[1] = { 0U };", rendered)
        self.assertIn("#define CATALOG_ENTRY_COUNT 0U", rendered)


if __name__ == "__main__":
    unittest.main()
