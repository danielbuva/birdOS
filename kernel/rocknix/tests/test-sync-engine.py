#!/usr/bin/env python3
"""The sync rules, a cut at every step of a replacement, and the RomM client
against a small stand-in that behaves like RomM 5.5.2 where it matters."""
import contextlib
import fcntl
import hashlib
import http.server
import json
import os
from pathlib import Path
import random
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import unittest.mock
from urllib.parse import parse_qs, urlsplit

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO/"tools/apps/sync"), str(REPO/"kernel/rocknix/provision")]
sys.dont_write_bytecode = True
import import_os_saves as ios  # noqa: E402
import sync_engine as engine  # noqa: E402
import sync_romm as romm  # noqa: E402
import sync_web as web  # noqa: E402

GAME, OTHER, CLOCKED = "GBA/Test Quest (USA).gba", "GBA/shelf/Sky Racer.gba", "GB/Block Drop.gb"
ROUTES = ios.read_routes(REPO/"kernel/rocknix/stock-root/run-content.sh")
MORE = engine.other_cores(REPO/"kernel/rocknix/stock-root/run-content.sh")
INDEX = ios.load_index()
MGBA = ".mgba.srm"
DISC = "SEGACD/Disc Hero (USA).chd"
CD, CART = ".brm", ".4Mbit_cart.brm"


def host_card_io(spare):
    """Read back the fake second card through an uncached descriptor on the Mac."""
    if sys.platform != "darwin":
        return

    class CardOS:
        POSIX_FADV_DONTNEED = object()

        def __getattr__(self, name):
            return getattr(os, name)

        def posix_fadvise(self, fd, offset, size, advice):
            assert offset == size == 0 and advice is self.POSIX_FADV_DONTNEED
            fcntl.fcntl(fd, fcntl.F_NOCACHE, 1)

    spare.os = CardOS()


def cd_memory(data=b"", size=8192):
    """A Sega CD's memory: formatted, with `data` in it."""
    end = b"_"*11 + bytes(4) + b"\x40" + bytes(16) + b"SEGA_CD_ROM\0\1\0\0\0RAM_CARTRIDGE___"
    return bytes(1) + data.ljust(size - 65, b"\0") + end


def engine_person():
    import sync_people
    return sync_people.Person("2", "SARA", "player", "0123456789abcdef")


def save(seed, size=8192):
    return random.Random(seed).randbytes(size)


class Cut(BaseException):
    """The power went."""


class Base(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp(prefix="bird-sync-"))
        self.addCleanup(shutil.rmtree, self.top)

    def card(self, name, games=(GAME, OTHER, CLOCKED)):
        data = self.top/name
        for folder in ("Saves", "States", "Bird/state", "ROMS", "run", "home"):
            (data/folder).mkdir(parents=True, exist_ok=True)
        (data/"Bird/state/save-profile").write_bytes(b"bird-saves-v1\n")
        for game in games:
            (data/"ROMS"/game).parent.mkdir(parents=True, exist_ok=True)
            (data/"ROMS"/game).write_bytes(b"game")
        return engine.Card(data, ROUTES, INDEX, data/"home", data/"run", more=MORE)

    def put(self, card, title, data, clock=None, suffix=".srm"):
        path = self.path(card, title, suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if clock:
            path.with_suffix(".rtc").write_bytes(clock)

    def path(self, card, title, suffix=".srm"):
        return card.data/card.item(title, suffix).path

    def kept(self, card):
        return {p.read_bytes() for p in card.kept.rglob("*") if p.is_file()}


class Emulators:
    """One game played with two emulators, for every kind of store."""

    def test_every_emulator_has_a_save_of_its_own(self):
        """Carried over by the game's start, both even hold the same bytes, with a clock each."""
        self.put(self.one, CLOCKED, save(1), b"clock")
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        self.put(self.one, CLOCKED, save(1), b"other clock", MGBA)
        self.assertEqual(self.run_(self.one, [CLOCKED]), (1, 0, 0, 1))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 2))
        self.assertEqual(self.run_(self.two), (0, 2, 0, 0))
        for suffix, clock in ((".srm", b"clock"), (MGBA, b"other clock")):
            self.assertEqual(self.path(self.two, CLOCKED, suffix).read_bytes(), save(1))
            self.assertEqual(self.path(self.two, CLOCKED, suffix).with_suffix(".rtc").read_bytes(), clock)
        # One goes on, the other stays, on both handhelds.
        self.put(self.two, CLOCKED, save(2), suffix=MGBA)
        self.assertEqual(self.run_(self.two, [CLOCKED]), (1, 0, 0, 1))
        self.assertEqual(self.run_(self.one), (0, 1, 0, 1))
        self.assertEqual(self.path(self.one, CLOCKED).read_bytes(), save(1))
        self.assertEqual(self.path(self.one, CLOCKED, MGBA).read_bytes(), save(2))
        self.assertIn(save(1), self.kept(self.one))
        # Both changed counts for each alone.
        self.put(self.one, CLOCKED, save(3), suffix=MGBA)
        self.put(self.two, CLOCKED, save(4), suffix=MGBA)
        self.put(self.two, CLOCKED, save(5))
        self.run_(self.one)
        sync = self.sync(self.two)
        result = sync.run()
        self.assertEqual([i.suffix for i in result.sent], [".srm"])
        self.assertEqual([i.said for i in result.asked], ["Block Drop (mGBA)"])
        sync.answer(result.asked[0], False)
        self.assertEqual(self.path(self.two, CLOCKED, MGBA).read_bytes(), save(3))
        self.assertEqual(self.path(self.two, CLOCKED).read_bytes(), save(5))

    def test_an_emulator_this_card_does_not_have(self):
        """Its save comes along if birdOS knows it, and is left alone if not."""
        self.put(self.one, CLOCKED, save(1))
        self.put(self.one, CLOCKED, save(2), suffix=MGBA)
        self.run_(self.one)
        self.two.more = {}                  # a birdOS from before there was a choice
        self.assertEqual(self.run_(self.two), (0, 1, 0, 0))
        self.put(self.two, CLOCKED, save(3))
        self.assertEqual(self.run_(self.two), (1, 0, 0, 0))
        self.assertEqual({p.read_bytes() for p in (self.two.data/"Saves").rglob("*.srm")}, {save(3)})
        self.assertEqual(self.run_(self.one), (0, 1, 0, 1))
        self.assertEqual(self.path(self.one, CLOCKED, MGBA).read_bytes(), save(2))


    def test_sega_cd(self):
        """Genesis GX has a file for each region. The one played last travels, and arrives as all three."""
        for card in (self.one, self.two):
            (card.data/"ROMS/SEGACD").mkdir(parents=True, exist_ok=True)
            (card.data/"ROMS"/DISC).write_bytes(b"game")
        self.know_sega_cd()
        self.put(self.one, DISC, cd_memory(b"one"), suffix=CD)
        self.put(self.one, DISC, cd_memory(b"big", 1 << 19), suffix=CART)
        self.region(self.one, "E").write_bytes(cd_memory())
        self.put(self.one, DISC, cd_memory(b"pico"), suffix=".picodrive.srm")
        self.assertEqual(self.run_(self.one, [DISC]), (3, 0, 0, 0))
        self.assertEqual(self.run_(self.two), (0, 3, 0, 0))
        self.assertEqual([self.region(self.two, r).read_bytes() for r in "UEJ"], [cd_memory(b"one")]*3)
        self.assertEqual(self.path(self.two, DISC, CART).read_bytes(), cd_memory(b"big", 1 << 19))
        self.assertEqual(self.path(self.two, DISC, ".picodrive.srm").read_bytes(), cd_memory(b"pico"))
        # Played on in another region, with a clock set back: still the last one.
        self.region(self.two, "J").write_bytes(cd_memory(b"two"))
        os.utime(self.region(self.two, "J"), (5e8, 5e8))
        self.assertEqual(self.run_(self.two), (1, 0, 0, 2))
        self.put(self.one, DISC, cd_memory(b"three"), suffix=CD)
        self.region(self.one, "J").write_bytes(cd_memory(b"older"))
        os.utime(self.region(self.one, "J"), (1e9, 1e9))
        sync = self.sync(self.one)
        item, = sync.run().asked
        self.assertEqual(item.said, "Disc Hero (USA)")
        sync.answer(item, False)
        self.assertEqual([self.region(self.one, r).read_bytes() for r in "UEJ"], [cd_memory(b"two")]*3)
        self.assertLessEqual({cd_memory(b"three"), cd_memory(b"older")}, self.kept(self.one))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 3))
        # An older save comes back as all three too.
        name = next(n for n, _, _ in self.one.copies(DISC) if (self.one.kept/DISC/n).read_bytes() == cd_memory(b"older"))
        self.one.restore(DISC, name)
        self.assertEqual([self.region(self.one, r).read_bytes() for r in "UEJ"], [cd_memory(b"older")]*3)

    def test_the_sega_cd_file_played_last_is_gone(self):
        """The two others still hold what was there before it. That never goes over it unasked."""
        self.know_sega_cd()
        for card in (self.one, self.two):
            (card.data/"ROMS/SEGACD").mkdir(parents=True, exist_ok=True)
            (card.data/"ROMS"/DISC).write_bytes(b"game")
        self.put(self.one, DISC, cd_memory(b"old"), suffix=CD)
        self.run_(self.one)
        self.run_(self.two)                                         # all three alike
        played = self.region(self.two, "U")
        gone = {"empty": lambda: played.write_bytes(b""), "formatted": lambda: played.write_bytes(cd_memory()),
                "missing": played.unlink, "older by its date": lambda: (
                    self.region(self.two, "J").write_bytes(cd_memory(b"else")), os.utime(played, (5e8, 5e8)),
                    os.utime(self.region(self.two, "J"), (4e8, 4e8)))}
        for n, (how, lose) in enumerate(gone.items()):
            with self.subTest(how):
                played.write_bytes(cd_memory(b"new %d" % n))
                self.assertEqual(self.run_(self.two), (1, 0, 0, 0))
                lose()
                sync = self.sync(self.two)
                item, = sync.run().asked
                self.assertEqual(self.run_(self.two), (0, 0, 1, 0))     # and again, until it is answered
                sync.answer(item, False)
                self.assertEqual(played.read_bytes(), cd_memory(b"new %d" % n))
                self.assertEqual(self.run_(self.two), (0, 0, 0, 1))
                for other in "EJ":                                  # as after the first sync
                    self.region(self.two, other).write_bytes(cd_memory(b"old"))

    def test_two_regions_ask_only_once(self):
        self.know_sega_cd()
        (self.one.data/"ROMS/SEGACD").mkdir(parents=True, exist_ok=True)
        (self.one.data/"ROMS"/DISC).write_bytes(b"game")
        self.put(self.one, DISC, cd_memory(b"a"), suffix=CD)
        self.run_(self.one)
        os.utime(self.region(self.one, "U"), (1e9, 1e9))
        self.region(self.one, "J").write_bytes(cd_memory(b"b"))
        state = self.one.data/"States/genesis_plus_gx_p2_s3"/DISC/"Disc Hero (USA).state.auto"
        state.parent.mkdir(parents=True)
        state.write_bytes(b"goes with b")
        sync = self.sync(self.one)
        item, = sync.run().asked
        sync.answer(item, True)
        self.assertEqual([self.region(self.one, r).read_bytes() for r in "UEJ"], [cd_memory(b"b")]*3)
        self.assertIn(cd_memory(b"a"), self.kept(self.one))
        self.assertEqual([p.name for p in state.parent.iterdir()], [state.name])
        for n, letter in enumerate("JUEU"):                         # any region from now on
            self.region(self.one, letter).write_bytes(cd_memory(b"c%d" % n))
            sync = self.sync(self.one)
            for item in sync.run().asked:
                self.assertGreater(n, 0)
                sync.answer(item, True)
            self.assertEqual(self.run_(self.one), (0, 0, 0, 1))
            self.assertEqual(self.region(self.one, letter).read_bytes(), cd_memory(b"c%d" % n))

    def test_a_first_copy_needs_no_question(self):
        """With nothing in the store, a guess is better than no copy."""
        self.know_sega_cd()
        (self.one.data/"ROMS/SEGACD").mkdir(parents=True, exist_ok=True)
        (self.one.data/"ROMS"/DISC).write_bytes(b"game")
        self.put(self.one, DISC, cd_memory(b"a"), suffix=CD)
        self.region(self.one, "J").write_bytes(cd_memory(b"a"))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))

    def region(self, card, letter):
        return self.path(card, DISC, CD).with_name(f"scd_{letter}.brm")

    def know_sega_cd(self):
        pass

    def test_the_next_start_asks_which_save(self):
        """On a new card the newer save is mGBA's, and nobody chose mGBA there."""
        self.put(self.one, CLOCKED, save(1))
        self.put(self.one, CLOCKED, save(2), suffix=MGBA)
        os.utime(self.path(self.one, CLOCKED), (1e9, 1e9))
        self.run_(self.one)
        self.run_(self.two)
        self.assertEqual((self.two.data/"Saves/.cores"/CLOCKED).read_text(), "?\n")
        self.assertEqual(self.run_(self.two), (0, 0, 0, 2))


class Choices(Base):
    def test_the_note_for_the_next_start(self):
        card = self.card("a")
        note = card.data/"Saves/.cores"/CLOCKED

        def there(usual, other, age=0):
            shutil.rmtree(card.data/"Saves")
            for data, suffix, when in ((usual, ".srm", 1e9 + age), (other, MGBA, 1e9)):
                if data:
                    self.put(card, CLOCKED, data, suffix=suffix)
                    os.utime(self.path(card, CLOCKED, suffix), (when, when))
            card.note_newer(CLOCKED)
            return note.read_text() if note.exists() else None
        self.assertEqual(there(save(1), save(2)), "?\n")
        self.assertEqual(there(None, save(2)), "?\n")
        self.assertEqual(there(bytes(8192), save(2)), "?\n")
        self.assertEqual(there(save(1), save(2), 60), "?\n")      # sent one after the other
        self.assertIsNone(there(save(1), save(2), 7200))            # the usual one was played since
        self.assertIsNone(there(save(1), save(1)))
        self.assertIsNone(there(save(1), None))
        self.assertIsNone(there(save(1), bytes(8192)))
        there(save(1), save(2))
        note.write_text("gambatte\n")                               # bird-carry knows better
        card.note_newer(CLOCKED)
        self.assertEqual(note.read_text(), "gambatte\n")
        # But not if its emulator has no save here: the usual one ran and saved nothing.
        self.path(card, CLOCKED).unlink()
        card.note_newer(CLOCKED)
        self.assertEqual(note.read_text(), "?\n")
        note.write_bytes(b"\xff\xfe")                                # damaged
        card.note_newer(CLOCKED)
        self.assertEqual(note.read_text(), "?\n")
        note.write_text("mgba\n")
        card.note_newer(CLOCKED)
        self.assertEqual(note.read_text(), "mgba\n")
        note.unlink()
        (card.run/"content-runner-1.state").touch()
        card.note_newer(CLOCKED)
        self.assertFalse(note.exists())

    def test_the_list(self):
        self.assertEqual(MORE["GB"], ("mgba",))
        self.assertEqual(MORE["MS"], ("genesis_plus_gx", "picodrive"))
        for folder, cores in MORE.items():
            self.assertIn(folder, ROUTES)
            self.assertNotIn(ROUTES[folder][0], cores)
            for core in cores:
                self.assertIn(core, engine.EMULATORS)
        script = self.top/"run-content.sh"
        script.write_text("nothing\n")
        self.assertEqual(engine.other_cores(script), {})
        script.write_text("\nother_cores() {\n\tcase $1 in\n\t\tGB) printf mgba ;;\n\tesac\n}\n")
        with self.assertRaises(ValueError):
            engine.other_cores(script)      # never silently without them

    def test_the_usual_one_stays_the_usual_one(self):
        """In a store Game.srm is the usual emulator's. If a build makes another one the
        usual, stores and agreed.json need a step that renames first (docs/SYNC.md)."""
        self.assertEqual({folder: ROUTES[folder][0] for folder in MORE}, {
            "GB": "gambatte", "GBA": "mgba", "GBC": "gambatte", "MD": "genesis_plus_gx", "SEGACD": "genesis_plus_gx",
            "MS": "gearsystem", "GG": "gearsystem", "MAME": "mame2003_plus", "FBNEO": "fbneo", "CPS1": "fbneo",
            "CPS2": "fbneo", "NEOGEO": "fbneo"})

    def test_only_emulators_count(self):
        """The note who ran last, copies beside a save and strange folders are no saves."""
        card = self.card("a")
        self.put(card, CLOCKED, save(1), suffix=MGBA)
        path = self.path(card, CLOCKED, MGBA)
        path.with_name("Block Drop.srm.bird-1").write_bytes(save(2))
        path.with_name("Block Drop.bird-1.srm").write_bytes(save(2))
        for place in (".cores", "tgbdual_p2", "mgba"):
            note = card.data/"Saves"/place/CLOCKED
            note.mkdir(parents=True)
            (note/"Block Drop.srm").write_bytes(save(3))
        (card.data/"Saves/.cores/GB/Other.gb").write_text("mgba\n")
        note = card.data/"Saves/.cores/GB/Other.gb"
        self.assertEqual(note.read_text(), "mgba\n")
        self.assertEqual([(i.title, i.suffix, i.core, i.here) for i in card.saved()],
                         [(CLOCKED, MGBA, "mgba", engine.md5(save(1)))])

    def test_a_game_with_such_a_name(self):
        """Game.mgba.gb owns Game.mgba.srm. mGBA's save of Game.gb stays here then."""
        odd = "GB/Block Drop.mgba.gb"
        card = self.card("a", (CLOCKED, odd))
        self.assertEqual(card.save_of("GB", "Block Drop.mgba.srm"), (odd, ".srm"))
        self.assertTrue(card.alone(card.item(odd, ".srm")))
        self.assertTrue(card.alone(card.item(CLOCKED, ".srm")))
        self.assertFalse(card.alone(card.item(CLOCKED, MGBA)))
        card = self.card("b", (CLOCKED,))
        self.assertEqual(card.save_of("GB", "Block Drop.mgba.srm"), (CLOCKED, MGBA))
        self.assertIsNone(card.save_of("GB", "Block Drop.picodrive.srm"))
        self.assertIsNone(card.save_of("GB", "Block Drop.mgba.rtc"[:-4]))

    def test_older_saves_go_back_to_their_emulator(self):
        card = self.card("a")
        for suffix, first in ((".srm", 100), (MGBA, 200)):
            for n in range(engine.KEEP + 3):
                self.put(card, CLOCKED, save(first + n), suffix=suffix)
                card.replace(card.look(card.item(CLOCKED, suffix)), save(first + 50), 1e9)
        # Each emulator has 20 of its own.
        names = [name for name, _, _ in card.copies(CLOCKED)]
        self.assertEqual({s: sum(card.kept_suffix(n) == s for n in names) for s in (".srm", MGBA)},
                         {".srm": engine.KEEP, MGBA: engine.KEEP})
        name = next(n for n in names if (card.kept/CLOCKED/n).read_bytes() == save(210))
        card.restore(CLOCKED, name)
        self.assertEqual(self.path(card, CLOCKED, MGBA).read_bytes(), save(210))
        self.assertEqual(self.path(card, CLOCKED).read_bytes(), save(150))
        card.more = {}
        with self.assertRaisesRegex(ValueError, "no mGBA"):
            card.restore(CLOCKED, name)
        self.assertEqual(self.path(card, CLOCKED).read_bytes(), save(150))


class Cut_Answer(unittest.TestCase):
    """A line that drops after the headers must not pass for a short answer."""

    def test_a_part_is_never_the_whole(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "8192")
                self.end_headers()
                self.wfile.write(b"x" * 100)
                self.close_connection = True

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        link = web.Http(f"http://127.0.0.1:{server.server_port}")
        self.addCleanup(link.close)
        with self.assertRaises(web.Offline):
            link.ask("GET", "/save")


class Rules(unittest.TestCase):
    def test_state_must_be_writable_as_utf8(self):
        with tempfile.TemporaryDirectory() as top:
            path = Path(top, "agreed.json")
            pair = br'{"saves":{"\ud83d\udc26":"old"}}'
            path.write_bytes(pair)
            self.assertEqual(engine.read_state(path, {}), {"saves": {"\U0001f426": "old"}})
            self.assertFalse(path.with_suffix(".json.damaged").exists())
            broken = br'{"saves":{"game":"\uD800"}}'
            path.write_bytes(broken)
            self.assertEqual(engine.read_state(path, {}), {})
            self.assertEqual(path.with_suffix(".json.damaged").read_bytes(), broken)
            self.assertEqual(path.read_bytes(), broken)

    def test_cut_while_preserving_a_damaged_record(self):
        with tempfile.TemporaryDirectory() as top:
            path = Path(top, "agreed.json")
            aside = Path(top, "agreed.json.damaged")
            original = b'{"saves":{"game":"old"},'
            path.write_bytes(original)

            def cut(target, data, **kwargs):
                target.write_bytes(data[:3])
                raise Cut

            with mock.patch.object(engine, "write_new", cut), self.assertRaises(Cut):
                engine.read_state(path, {})
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse(aside.exists())
            self.assertEqual(engine.read_state(path, {}), {})
            self.assertEqual(aside.read_bytes(), original)
            path.write_bytes(b'{"second')
            self.assertEqual(engine.read_state(path, {}), {})
            self.assertEqual(aside.read_bytes(), original)
            self.assertCountEqual(Path(top).iterdir(), (path, aside))

    def test_every_case(self):
        a, b, c = "a", "b", "c"
        S, F, A, E, R = engine.SEND, engine.FETCH, engine.ASK, engine.SAME, engine.REST
        for here, there, base, want in (
                (None, None, None, R), (a, None, None, S), (None, a, None, F), (a, a, None, E),
                (a, b, None, A),            # first meeting, two saves
                (b, a, a, S), (a, b, a, F), (b, c, a, A), (b, b, a, E),
                (a, None, a, R),            # removed there: keep ours, don't bring it back
                (b, None, a, S), (None, a, a, F), (None, b, a, F), (None, None, a, R)):
            self.assertEqual(engine.decide(here, there, base)[0], want, (here, there, base))
        # Another emulator's save never replaces ours, or fills a gap, unasked.
        for here, base in ((a, a), (None, None), (a, None)):
            self.assertEqual(engine.decide(here, b, base, True)[0], A)
        self.assertEqual(engine.decide(b, a, a, True)[0], S)

    def test_an_older_save_is_asked_about(self):
        a, b, c = "a", "b", "c"
        for here, there, base, want in ((a, b, a, engine.ASK), (None, b, a, engine.FETCH), (None, b, None, engine.FETCH),
                                        (b, b, a, engine.SAME), (c, a, a, engine.SEND), (c, b, a, engine.ASK)):
            self.assertEqual(engine.decide(here, there, base, older=True)[0], want, (here, there, base))
        long = [str(n).zfill(32)[::-1] for n in range(150)]
        past = []
        for old, new in zip(long, long[1:]):
            past = engine.earlier(new, old, past)
        self.assertEqual(past, [d[:12] for d in reversed(long[49:149])])
        self.assertNotIn(long[100][:12], engine.earlier(long[100], long[149], past))

    def test_never_replaces_an_unseen_change(self):
        """Over all states: a side is only overwritten when it is what both agreed on, or empty."""
        for here in (None, "a", "b", "c"):
            for there in (None, "a", "b", "c"):
                for base in (None, "a", "b", "c"):
                    action, _ = engine.decide(here, there, base)
                    if action == engine.FETCH:
                        self.assertIn(here, (None, base))
                    if action == engine.SEND:
                        self.assertIn(there, (None, base))

    def test_blank(self):
        for data, want in ((cd_memory(), True), (cd_memory(b"x"), False), (cd_memory(size=1 << 19), True), (b"", True), (bytes(99), True), (b"\xff"*99, True), (b"\1"*99, False),
                           (bytes(98)+b"\1", False), (b"\xff"*98+b"\0", False)):
            self.assertEqual(engine.blank(data), want)


class SecondCard(Base):
    """Games on a card in the second slot go by the title their saves have."""
    def test_titles(self):
        card = self.card("one", (GAME,))
        listed = [GAME, GAME.replace("/", "/.sd2/gba/", 1), "GBA/.sd2/gba/Shelf/Away.gba"]
        path = card.data/"Bird/library/inventory.tsv"
        path.parent.mkdir(parents=True)
        path.write_text("section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore\n" +
                        "".join(f"a\tb\tc\tROMS/{name}\te\tf\n" for name in listed))
        self.assertEqual(card.find("GBA", Path(GAME).stem), GAME)       # once, though both cards have it
        self.assertEqual(card.find("GBA", "Away"), "GBA/Shelf/Away.gba")
        self.assertTrue(card.item("GBA/Shelf/Away.gba", ".srm").path.endswith("_p2/GBA/Shelf/Away.gba/Away.srm"))

    def test_a_lost_header_end_does_not_hide_the_first_game(self):
        card = self.card("one", (GAME, OTHER))
        path = card.data/"Bird/library/inventory.tsv"
        path.parent.mkdir(parents=True)
        path.write_text("section\tcategory\tdisplay_name\trelative_path\tlauncher\tcoreX" +
                        "".join(f"a\tb\tc\tROMS/{name}\te\tf\n" for name in (GAME, OTHER)))
        self.assertEqual(card.find("GBA", Path(GAME).stem), GAME)

    def test_save_import_finds_them(self):
        card = self.card("one", (GAME,))
        games = self.top/"sd/Roms/gba"
        (games/"Shelf").mkdir(parents=True)
        for name in ("Shelf/Away.gba", "Shelf/._Away.gba", "note.txt"):
            (games/name).write_bytes(b"game")
        facts = self.top/"second.json"
        facts.write_text(json.dumps({"roots": [["ROMS", "GBA", "gba", str(games), None]]}))
        library = engine.ios.Library(card.data, INDEX)
        library.second = facts
        self.assertEqual(library.games("GBA"), {Path(GAME).stem: [GAME], "Away": ["GBA/Shelf/Away.gba"]})


class Replace(Base):
    def cuts(self, exfat, title=GAME, suffix=".srm"):
        """Run a replacement, cut before and after every change to the disk."""
        old, new, step = save(1), save(2), 0
        while True:
            card = self.card(f"cut-{exfat}-{step}")
            self.put(card, title, old, b"old clock", suffix)
            state = None
            if suffix == CD:
                for n, other in enumerate("EJ"):
                    path = self.path(card, title, CD).with_name(f"scd_{other}.brm")
                    path.write_bytes(save(70 + n))
                    os.utime(path, (1e8, 1e8))
                states = card.data/"States/genesis_plus_gx_p2_s3"/title
                states.mkdir(parents=True)
                state = states/"Disc Hero (USA).state.auto"
                state.write_bytes(b"holds the old memory")
                Path(f"{state}.png").write_bytes(b"its picture")
                (states/"Disc Hero (USA).state1").write_bytes(b"a slot of the person's")
            if suffix != ".srm":
                self.put(card, title, save(3), b"usual clock")
            item = card.look(card.item(title, suffix))
            count = [0]
            real = {n: getattr(os, n) for n in ("write", "fsync", "replace", "rename", "unlink", "utime")}

            def wrap(name):
                def call(*args, **kw):
                    count[0] += 1
                    if count[0] == 2*step + 1:
                        raise Cut
                    if name == "replace" and exfat and "Saves" in str(args[1]) and count[0] == 2*step + 2:
                        # The old name is gone, the new one never arrived.
                        with contextlib.suppress(FileNotFoundError):
                            real["unlink"](args[1])
                            real["unlink"](args[0])
                        raise Cut
                    out = real[name](*args, **kw)
                    count[0] += 1
                    if count[0] == 2*step + 2:
                        raise Cut
                    return out
                return call
            try:
                for name in real:
                    setattr(os, name, wrap(name))
                card.replace(item, new, 1e9, None if state else (b"new clock", 1e9))
                done = True
            except Cut:
                done = False
            finally:
                for name in real:
                    setattr(os, name, real[name])
            path = self.path(card, title, suffix)
            # At any moment: the old or new save is whole, or finish() has all it needs.
            after = engine.Card(card.data, ROUTES, INDEX, card.home, card.run, more=MORE)
            if state and path.exists() and path.read_bytes() == new:
                self.assertFalse(state.exists(), f"step {step}: the old memory would come back")
            after.finish()
            data = path.read_bytes()
            if state:
                found = {p.name: p.read_bytes() for p in states.glob("*[!w]")}
                self.assertEqual(found.pop("Disc Hero (USA).state1"), b"a slot of the person's")
                self.assertIn(b"holds the old memory", found.values())
                self.assertEqual({p.read_bytes() for p in path.parent.glob("scd_?.brm")}, {data} if data == new else
                                 {old, save(70), save(71)}, f"step {step}: a mixed set")
                if data == new:
                    self.assertLessEqual({save(70), save(71)}, self.kept(card))
                    self.assertEqual(found, {"Disc Hero (USA).state2": b"holds the old memory",
                                             "Disc Hero (USA).state2.png": b"its picture"})
            self.assertIn(data, (old, new), f"step {step}")
            if data == new:
                self.assertIn(old, self.kept(card), f"step {step}: old save not kept")
                if not state:
                    self.assertEqual(path.with_suffix(".rtc").read_bytes(), b"new clock")
            self.assertFalse((card.home/"replacing.json").exists())
            again = after.look(after.item(title, suffix))
            after.replace(again, new, 1e9)
            self.assertEqual(path.read_bytes(), new)
            if suffix != ".srm":            # the usual emulator's was never touched
                usual = self.path(card, title)
                self.assertEqual((usual.read_bytes(), usual.with_suffix(".rtc").read_bytes()), (save(3), b"usual clock"))
            if done:
                return step
            step += 1

    def test_a_cut_at_every_step(self):
        self.assertGreater(self.cuts(False), 20)

    def test_a_cut_while_exfat_swaps(self):
        self.assertGreater(self.cuts(True), 20)

    def test_a_cut_with_another_emulator(self):
        self.assertGreater(self.cuts(False, CLOCKED, MGBA), 20)
        self.assertGreater(self.cuts(True, CLOCKED, MGBA), 20)

    def test_another_app_ends_what_one_began(self):
        """Backup, RomM and the others share the stage and the journal, not their records."""
        first = self.card("a")
        apps = [engine.Card(first.data, ROUTES, INDEX, self.top/name, first.run, more=MORE, shared=self.top/"shared")
                for name in ("backup", "romm")]
        self.put(first, GAME, save(1))
        self.put(first, OTHER, save(5))
        item = apps[0].look(apps[0].item(GAME, ".srm"))
        with unittest.mock.patch.object(os, "replace", lambda a, b, real=os.replace: real(a, b) if "Saves" not in str(b)
                                        else (_ for _ in ()).throw(Cut())):
            with self.assertRaises(Cut):
                apps[0].replace(item, save(2), 1e9)
        self.assertEqual(self.path(first, GAME).read_bytes(), save(1))
        other = apps[1].look(apps[1].item(OTHER, ".srm"))
        apps[1].replace(other, save(6), 1e9)                # even without its finish() first
        self.assertEqual(self.path(first, GAME).read_bytes(), save(2))
        self.assertEqual(self.path(first, OTHER).read_bytes(), save(6))
        self.assertEqual(list(first.stage.iterdir()), [])
        # A copy left after the last step goes when the next run starts, but not beside a game.
        (first.stage/"0").write_bytes(save(6))
        game = first.run/"content-runner-1.state"
        game.touch()
        with self.assertRaises(engine.Busy):
            apps[0].finish()
        self.assertTrue((first.stage/"0").exists())
        game.unlink()
        apps[0].finish()
        self.assertEqual(list(first.stage.iterdir()), [])

    def test_a_cut_while_the_regions_become_alike(self):
        """Three files that differ, or two, one kept by the person, a cut before every change to the card."""
        for keep, gone in ((0, None), (1, None), (2, None), (1, 0), (2, 0)):
            step, done = 0, False
            while not done:
                step += 1
                card = self.card(f"alike-{keep}-{gone}-{step}")
                paths = [self.path(card, DISC, CD).with_name(name) for name in engine.REGIONS]
                paths[0].parent.mkdir(parents=True)
                for n, path in enumerate(paths):
                    path.write_bytes(cd_memory(b"%d" % n))
                    os.utime(path, (1e9 + (n == keep), 1e9 + (n == keep)))
                    if n == gone:
                        path.unlink()
                state = card.data/"States/genesis_plus_gx_p2_s3"/DISC/"Disc Hero (USA).state.auto"
                state.parent.mkdir(parents=True)
                state.write_bytes(b"goes with it")
                item = card.look(card.item(DISC, CD))
                self.assertTrue(item.unsure)
                left, real = [step], {n: getattr(os, n) for n in ("write", "fsync", "replace", "rename", "unlink")}

                def wrap(name):
                    def call(*args, **kw):
                        left[0] -= 1
                        if not left[0]:
                            raise Cut
                        return real[name](*args, **kw)
                    return call
                try:
                    with unittest.mock.patch.multiple(os, **{n: wrap(n) for n in real}):
                        card.alike(item)
                    done = True
                except Cut:
                    pass
                want = cd_memory(b"%d" % keep)
                files = [p.read_bytes() for p in paths if p.exists()]
                if 0 < files.count(want) - 1 < 2:       # bird-carry sees that nothing is settled yet
                    self.assertEqual((card.stage/"0").read_bytes(), want)
                card.finish()
                card.look(item)
                self.assertEqual(item.here, engine.md5(want), (keep, step))
                self.assertIn([p.read_bytes() for p in paths if p.exists()].count(want), (1, 3), (keep, step))
                self.assertEqual([p.name for p in state.parent.iterdir()], [state.name])
            self.assertGreater(step, 15)

    def test_a_resume_point_in_a_folder_called_saves(self):
        card = self.card("a")
        for person in (None, engine_person()):
            card = engine.Card(card.data, ROUTES, INDEX, card.home, card.run, more=MORE, person=person)
            title = "SEGACD/My Saves/Saves/Disc.chd"
            state = card.data/card.at("States")/"genesis_plus_gx_p2_s3"/title/"Disc.state.auto"
            state.parent.mkdir(parents=True)
            state.write_bytes(b"old memory")
            self.put(card, title, cd_memory(b"old"), suffix=CD)
            card.replace(card.look(card.item(title, CD)), cd_memory(b"new"), 1e9)
            self.assertEqual([p.name for p in state.parent.iterdir()], ["Disc.state1"])

    def test_a_cut_with_a_sega_cd(self):
        self.assertGreater(self.cuts(False, DISC, CD), 30)
        self.assertGreater(self.cuts(True, DISC, CD), 30)

    def test_progress_after_a_cut_stays(self):
        card = self.card("a")
        self.put(card, GAME, save(3))
        card.stage.mkdir(parents=True)
        (card.stage/"0").write_bytes(save(2))
        engine.write_state(card.journal, [["0", card.item(GAME, ".srm").path, engine.md5(save(2)), engine.md5(save(1))]])
        card.finish()
        self.assertEqual(self.path(card, GAME).read_bytes(), save(3))

    def test_not_beside_a_game(self):
        card = self.card("a")
        self.put(card, GAME, save(1))
        item = card.look(card.item(GAME, ".srm"))
        for name in ("content-runner-1.state", "unsaved-1/job"):
            busy = card.run/name
            busy.parent.mkdir(exist_ok=True)
            busy.touch()
            with self.assertRaises(engine.Busy):
                card.replace(item, save(2), 1)
            busy.unlink()
        with open(card.run/"save-was.lock", "a") as lock:   # a start copies old saves aside
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaises(engine.Busy):
                card.replace(item, save(2), 1)
            card.journal.write_text('[["0", "x", "y", null]]')
            with self.assertRaises(engine.Busy):
                card.finish()
            card.journal.unlink()
        self.assertEqual(self.path(card, GAME).read_bytes(), save(1))
        self.put(card, GAME, save(3))       # changed since it was compared
        with self.assertRaises(engine.Busy):
            card.replace(item, save(2), 1)
        self.assertEqual(self.path(card, GAME).read_bytes(), save(3))

    def test_kept_copies_are_bounded(self):
        card = self.card("a")
        for n in range(engine.KEEP + 5):
            self.put(card, GAME, save(n))
            os.utime(self.path(card, GAME), (1e9 + n, 1e9 + n))
            card.replace(card.look(card.item(GAME, ".srm")), save(1000 + n), 1e9 + n)
        kept = self.kept(card)
        self.assertEqual(len(kept), engine.KEEP)
        self.assertIn(save(engine.KEEP + 4), kept)
        # The oldest save of all, replaced last, with the clock set back: it stays.
        self.put(card, GAME, save(7777))
        os.utime(self.path(card, GAME), (5e8, 5e8))
        with unittest.mock.patch("time.time", return_value=6e8):
            card.replace(card.look(card.item(GAME, ".srm")), save(7778), 2e9)
        self.assertIn(save(7777), self.kept(card))
        # Replaced once more: the same copy, now the newest of them, and only one.
        first = min((p for p in card.kept.rglob("*") if p.is_file()), key=card.replaced)
        data = first.read_bytes()
        self.put(card, GAME, data)
        card.replace(card.look(card.item(GAME, ".srm")), save(7779), 2e9)
        kept = sorted((p for p in card.kept.rglob("*") if p.is_file()), key=card.replaced)
        self.assertEqual(kept[-1].read_bytes(), data)
        self.assertEqual(len(kept), engine.KEEP)

    def test_kept_copies_with_older_names(self):
        card = self.card("a")
        folder = card.kept/GAME
        folder.mkdir(parents=True)
        for n in range(engine.KEEP):        # as builds before 2026-12-24 named them
            path = folder/f"20260101-0000{n:02}-here-{engine.md5(save(n))[:8]}.srm"
            path.write_bytes(save(n))
            os.utime(path, (1e9 + n, 1e9 + n))
        time.sleep(0.02)                    # games with such names only: by date, as before
        (card.kept/OTHER).mkdir(parents=True)
        (card.kept/OTHER/f"20260101-000000-here-{engine.md5(save(1))[:8]}.srm").write_bytes(save(1))
        self.assertEqual(card.kept_titles(), [OTHER, GAME])
        shutil.rmtree(card.kept/OTHER)
        self.put(card, GAME, save(50))
        os.utime(self.path(card, GAME), (5e8, 5e8))
        card.replace(card.look(card.item(GAME, ".srm")), save(51), 2e9)
        self.assertEqual(self.kept(card), {save(n) for n in range(1, engine.KEEP)} | {save(50)})
        self.assertEqual({who for _, _, who in card.copies(GAME)}, {"here"})


class Romm(http.server.BaseHTTPRequestHandler):
    """Only what the client relies on, checked against 5.5.2 with live runs."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, value, status=200, head=()):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        for name, text in head:
            self.send_header(name, text)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_one(self):
        lab = self.server.lab
        at = urlsplit(self.path)
        query = {k: v[-1] for k, v in parse_qs(at.query).items()}
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        lab.calls.append((self.command, at.path, dict(query)))
        if lab.drop and re.search(lab.drop, at.path):
            self.close_connection = True
            self.connection.close()
            return
        if at.path == "/api/heartbeat":
            return self.answer({"SYSTEM": {"VERSION": "5.5.2"}})
        if at.path == "/moved/api/heartbeat":
            return self.answer(b"", 302, [("Location", "http://elsewhere.example/api/heartbeat")])
        if at.path == "/api/auth/device/init":
            return self.answer({"device_code": "d", "user_code": "ABCD2345", "interval": 0.05, "expires_in": 5,
                                "verification_path_complete": "/pair/device?user_code=ABCD2345"})
        if at.path == "/api/auth/device/token":
            if not lab.allowed:
                return self.answer({"detail": "authorization_pending"}, 400)
            return self.answer({"access_token": "secret", "device_id": "one", "scopes": romm.SCOPES})
        if self.headers.get("Authorization") != "Bearer secret":
            return self.answer({"detail": "Forbidden"}, 403)
        if at.path == "/api/platforms":
            return self.answer([{"id": 1, "slug": "gba", "fs_slug": "gba", "rom_count": 2, "display_name": "Game Boy Advance"},
                                {"id": 2, "slug": "gb", "fs_slug": "gb", "rom_count": 1, "display_name": "Game Boy"},
                                {"id": 3, "slug": "switch", "fs_slug": "switch", "rom_count": 9, "display_name": "Switch"},
                                {"id": 4, "slug": "psx", "fs_slug": "psx", "rom_count": 1, "display_name": "PlayStation"},
                                {"id": 5, "slug": "psp", "fs_slug": "psp", "rom_count": 0, "display_name": "PSP"},
                                {"id": 6, "slug": "dc", "fs_slug": "dc", "rom_count": 0, "display_name": "Dreamcast"}] + [
                                {"id": 7, "slug": "segacd", "fs_slug": "segacd", "rom_count": 1, "display_name": "Sega CD"}
                                for r in lab.roms if r["platform_id"] == 7])
        if at.path == "/api/roms":
            rows = [r for r in lab.roms if "platform_ids" not in query or r["platform_id"] == int(query["platform_ids"])]
            if "updated_after" in query:
                rows = [r for r in rows if r["updated_at"] > query["updated_after"]]
            start = int(query["offset"])
            return self.answer({"items": [{k: v for k, v in r.items() if k != "files"}
                                          for r in rows[start:start + int(query["limit"])]]})
        if at.path == "/api/saves" and self.command == "GET":
            return self.answer([s for s in lab.saves if str(s["rom_id"]) == query.get("rom_id", str(s["rom_id"]))])
        if at.path == "/api/saves":
            return self.answer(*lab.upload(query, body))
        if found := re.fullmatch(r"/api/saves/(\d+)(/content|/downloaded)?", at.path):
            entry = next((s for s in lab.saves if s["id"] == int(found[1])), None)
            if not entry:
                return self.answer({"detail": "gone"}, 404)
            if found[2] == "/content":
                return self.answer(lab.bytes[entry["id"]])
            if found[2]:
                lab.seen[json.loads(body)["device_id"]].add(entry["id"])
            return self.answer(entry)
        if found := re.fullmatch(r"/api/roms/(\d+)", at.path):
            rom = next(r for r in lab.roms if r["id"] == int(found[1]))
            return self.answer({**rom, "files": [{k: v for k, v in f.items() if k != "data"} for f in rom["files"]]})
        if found := re.fullmatch(r"/api/roms/(\d+)/files/content/.+", at.path):
            data = next(f["data"] for r in lab.roms for f in r.get("files", ()) if f["id"] == int(found[1]))
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            if lab.cut:                     # the line drops after this many bytes
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data[:lab.cut])
                self.close_connection = True
                return
            if start:
                return self.answer(data[start:], 206, [("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")])
            return self.answer(data)
        self.answer({"detail": "?"}, 404)

    do_GET = do_POST = do_DELETE = handle_one


class Lab:
    def __init__(self, games):
        self.roms = [{"id": n, "platform_id": 1 if g.startswith("GBA") else 2, "fs_name": Path(g).name,
                      "fs_name_no_ext": Path(g).stem, "updated_at": f"2026-01-01T00:00:{n:02}+00:00"}
                     for n, g in enumerate(games, 1)]
        self.saves, self.bytes, self.calls, self.drop = [], {}, [], None
        self.allowed, self.cut = False, 0
        self.seen = {"one": set(), "two": set(), "phone": set()}
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Romm)
        self.server.lab = self
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def add_game(self, platform, name, files, md5=True):
        number = len(self.roms) + 1
        self.roms.append({
            "id": number, "platform_id": platform, "fs_name": name, "fs_name_no_ext": Path(name).stem if "." in name else name,
            "updated_at": f"2026-01-01T00:01:{number:02}+00:00", "fs_size_bytes": sum(map(len, files.values())),
            "files": [{"id": number * 100 + n, "file_name": f, "file_size_bytes": len(data), "category": None, "data": data,
                       "missing_from_fs": False, "updated_at": "2026-01-01T00:00:00Z", "last_modified": None,
                       "md5_hash": hashlib.md5(data).hexdigest() if md5 else ""} for n, (f, data) in enumerate(files.items())]})
        return number

    def add(self, rom, data, device, slot="autosave", core="mgba", suffix=".srm", name=None, digest=True):
        number = len(self.saves) + 1
        name = name or f"x{suffix}"
        self.saves.append({"id": number, "rom_id": rom, "slot": slot, "emulator": core, "file_name": name,
                           # Its own pattern, backend/models/base.py: "mgba.srm" of Game.mgba.srm.
                           "file_extension": re.search(r"\.(([a-z]+\.)*\w+)$", name)[1], "file_size_bytes": len(data), "missing_from_fs": False,
                           "content_hash": engine.digest(suffix, data) if digest else None,
                           "updated_at": f"2026-02-01T00:{number // 60:02}:{number % 60:02}Z"})
        self.bytes[number] = data
        self.seen[device].add(number)
        return self.saves[-1]

    def upload(self, query, body):
        head, _, rest = body.partition(b"\r\n\r\n")
        edge = body.split(b"\r\n", 1)[0]
        data = rest[:rest.rindex(b"\r\n" + edge)]
        name = re.search(rb'filename="([^"]*)"', head)[1].decode()
        slot = [s for s in self.saves if s["rom_id"] == int(query["rom_id"]) and s["slot"] == query["slot"]]
        if slot and query["overwrite"] == "false" and slot[-1]["id"] not in self.seen[query["device_id"]]:
            return {"detail": "Slot has a newer save since your last sync"}, 409
        stem, dot, suffix = name.rpartition(".")
        return (self.add(int(query["rom_id"]), data, query["device_id"], query["slot"], query["emulator"], dot + suffix,
                         f"{stem} [2026-02-01_00-00-00]{dot}{suffix}"),)


class Server(Emulators, Base):
    def setUp(self):
        super().setUp()
        os.environ["no_proxy"] = "*"
        self.lab = Lab([GAME, OTHER, CLOCKED])
        self.addCleanup(self.lab.server.server_close)
        self.addCleanup(self.lab.server.shutdown)
        self.one, self.two = self.card("one"), self.card("two")

    def sync(self, card, token="secret"):
        store = romm.Romm(self.lab.address, token, card.data.name, card.home)
        self.addCleanup(store.web.close)
        return engine.Sync(card, store, card.home)

    def test_connection_lifetime(self):
        client = web.Http(self.lab.address)
        client.ask("GET", "/api/heartbeat")
        connection = client.link
        self.addCleanup(connection.close)
        sock = connection.sock
        self.assertGreaterEqual(sock.fileno(), 0)
        client.ask("GET", "/api/heartbeat")
        self.assertIs(client.link.sock, sock)
        del client
        self.assertEqual(sock.fileno(), -1)

    def run_(self, card, titles=None):
        result = self.sync(card).run(titles)
        self.assertEqual(result.failed, [])
        return tuple(len(x) for x in (result.sent, result.fetched, result.asked)) + (result.same,)

    def know_sega_cd(self):
        self.lab.roms.append({"id": 4, "platform_id": 7, "fs_name": Path(DISC).name, "fs_name_no_ext": Path(DISC).stem,
                              "updated_at": "2026-01-01T00:00:04+00:00"})

    def test_two_handhelds(self):
        self.put(self.one, GAME, save(1))
        self.put(self.one, CLOCKED, save(2), b"clock")
        self.assertEqual(self.run_(self.one), (2, 0, 0, 0))
        self.assertEqual(self.run_(self.one), (0, 0, 0, 2))
        self.assertEqual(self.run_(self.two), (0, 2, 0, 0))
        self.assertEqual(self.path(self.two, GAME).read_bytes(), save(1))
        self.assertEqual(self.path(self.two, CLOCKED).with_suffix(".rtc").read_bytes(), b"clock")
        # The clock must never look like a save to another client.
        self.assertEqual({s["slot"] for s in self.lab.saves if s["file_name"].endswith(".rtc")}, {"birdos-clock"})
        self.put(self.two, GAME, save(3))
        self.assertEqual(self.run_(self.two, [GAME]), (1, 0, 0, 0))
        self.assertEqual(self.run_(self.one), (0, 1, 0, 1))
        self.assertIn(save(1), self.kept(self.one))

    def test_a_place_of_its_own_stays_here(self):
        """The server has one game of the name, and its save is that game's (docs/SECOND_CARD.md)."""
        own = CLOCKED + "@0123abcd"
        self.put(self.one, CLOCKED, save(1))
        self.put(self.one, own, save(2))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        with mock.patch.object(romm.Romm, "learn", side_effect=AssertionError("the whole library again")):
            self.assertEqual(self.run_(self.one, [CLOCKED]), (0, 0, 0, 1))
        self.assertEqual({s["file_name"].partition(" [")[0] for s in self.lab.saves}, {Path(CLOCKED).stem})
        self.assertEqual(self.path(self.one, own).read_bytes(), save(2))

    def test_a_server_put_back_to_an_older_day(self):
        """Its save is one that this handheld had and went on from."""
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        before = [dict(s) for s in self.lab.saves]
        for seed in (2, 3):
            self.put(self.one, GAME, save(seed))
            self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        self.lab.saves[:] = before
        sync = self.sync(self.one)
        item, = sync.run().asked
        self.assertEqual(item.why, "older")
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(3))
        sync.answer(item, True)
        self.assertEqual(self.run_(self.one), (0, 0, 0, 1))

    def test_other_clients_still_find_the_usual_save(self):
        """They take the newest of the slot "autosave", whichever emulator is named."""
        self.put(self.one, CLOCKED, save(1), b"clock")
        self.run_(self.one)
        self.put(self.one, CLOCKED, save(2), b"clock", MGBA)
        self.run_(self.one)
        self.assertEqual([(s["slot"], s["emulator"]) for s in self.lab.saves], [
            ("autosave", "gambatte"), ("birdos-clock", "gambatte"),
            ("birdos-save-mgba", "mgba"), ("birdos-clock-mgba", "mgba")])
        # A yes to another emulator's save was for the usual one's place only.
        self.lab.add(3, save(3), "phone", core="sameboy")
        sync = self.sync(self.one)
        sync.answer(sync.run().asked[0], False)
        self.lab.add(3, save(4), "phone", core="sameboy", slot="birdos-save-mgba")
        self.assertEqual([i.why for i in self.sync(self.one).run().asked], ["other core"])

    def test_a_name_with_two_dots(self):
        """RomM 5.5.2 puts its date before .srm. A server that leaves the name whole
        calls all of "mgba.srm" the extension."""
        save_ = self.lab.add(3, save(1), "phone", slot="birdos-save-mgba", name="Block Drop.mgba.srm")
        self.assertEqual(save_["file_extension"], "mgba.srm")
        self.assertEqual(self.run_(self.one), (0, 1, 0, 0))
        self.assertEqual(self.path(self.one, CLOCKED, MGBA).read_bytes(), save(1))

    def test_both_changed(self):
        for mine in (True, False):
            with self.subTest(mine=mine):
                self.put(self.one, GAME, save(10))
                self.sync(self.one).run()
                self.sync(self.two).run()
                self.put(self.one, GAME, save(11 + mine))
                self.put(self.two, GAME, save(21 + mine))
                self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
                sync = self.sync(self.two)
                asked = sync.run().asked
                self.assertEqual([i.title for i in asked], [GAME])
                self.assertEqual(self.path(self.two, GAME).read_bytes(), save(21 + mine))
                sync.answer(asked[0], mine)
                self.assertEqual(self.path(self.two, GAME).read_bytes(), save((21 if mine else 11) + mine))
                self.assertIn(save((11 if mine else 21) + mine), self.kept(self.two))
                self.assertEqual(self.run_(self.two), (0, 0, 0, 1))
                self.assertEqual(self.run_(self.one), (0, int(mine), 0, int(not mine)))

    def test_somebody_is_quicker(self):
        self.put(self.one, GAME, save(1))
        self.sync(self.one).run()
        self.put(self.one, GAME, save(2))
        sync = self.sync(self.one)
        upload = sync.store.upload

        def late(*args):
            self.lab.add(1, save(3), "phone")
            sync.store.upload = upload
            return upload(*args)
        sync.store.upload = late
        result = sync.run()
        self.assertEqual((len(result.asked), len(result.sent)), (1, 0))
        self.assertEqual(self.lab.bytes[len(self.lab.saves)], save(3))

    def test_the_server_forgot_what_we_hold(self):
        """A run cut between saving and reporting must not block this game for good."""
        self.put(self.one, GAME, save(1))
        self.sync(self.one).run()
        self.lab.seen["one"].clear()
        self.put(self.one, GAME, save(2))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))

    def test_another_emulator(self):
        self.put(self.one, GAME, save(1))
        self.sync(self.one).run()
        self.lab.add(1, save(2), "phone", core="gpsp")
        sync = self.sync(self.one)
        asked = sync.run().asked
        self.assertEqual(asked[0].why, "other core")
        sync.answer(asked[0], False)
        self.lab.add(1, save(3), "phone", core="gpsp")
        self.assertEqual(self.run_(self.one), (0, 1, 0, 0))     # the person said yes to this one
        self.lab.add(1, save(4, 512), "phone", core="gpsp")
        self.assertEqual(self.run_(self.one), (0, 0, 1, 0))     # but not to another size

    def test_other_slots_and_kinds_are_left_alone(self):
        self.lab.add(1, save(1), "phone", slot="my backup")
        self.lab.add(1, save(2), "phone", suffix=".zip")
        self.assertEqual(self.run_(self.one), (0, 0, 0, 0))
        self.lab.add(1, save(3), "phone", slot=None, digest=False)
        self.assertEqual(self.run_(self.one), (0, 1, 0, 0))

    def test_damaged_or_blank_from_the_server(self):
        self.put(self.one, GAME, save(1))
        self.sync(self.one).run()
        for data in (save(2), bytes(8192)):
            entry = self.lab.add(1, data, "phone")
            if data == save(2):
                self.lab.bytes[entry["id"]] = save(9)
            result = self.sync(self.one).run()
            self.assertEqual((len(result.failed), len(result.fetched)), (1, 0))
            self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))

    def test_connection_lost(self):
        self.put(self.one, GAME, save(1))
        for drop in ("platforms", "saves"):
            self.lab.drop = drop
            with self.assertRaises(romm.Offline):
                self.sync(self.one).run()
            self.lab.drop = None
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        self.lab.drop = "content"
        with self.assertRaises(romm.Offline):
            self.sync(self.two).run()
        self.assertFalse(self.path(self.two, GAME).exists())
        self.lab.drop = None
        self.assertEqual(self.run_(self.two), (0, 1, 0, 0))

    def test_little_talk(self):
        self.put(self.one, GAME, save(1))
        self.sync(self.one).run()
        self.lab.calls.clear()
        self.sync(self.one).run([GAME])
        self.assertEqual([c[:2] for c in self.lab.calls], [("GET", "/api/saves")])
        self.lab.calls.clear()
        self.sync(self.one).run()
        self.assertEqual(len(self.lab.calls), 3)

    def test_another_server_starts_over(self):
        self.put(self.one, GAME, save(1))
        self.sync(self.one).run()
        store = romm.Romm(self.lab.address, "secret", "phone", self.one.home)
        self.assertEqual(engine.Sync(self.one, store, self.one.home).base, {})

    def test_signed_out(self):
        self.put(self.one, GAME, save(1))
        with self.assertRaises(romm.ServerError):
            self.sync(self.one, "old").run()

    def test_download(self):
        store, card = self.sync(self.one).store, self.one
        self.assertEqual([s[1:] for s in store.shelves(card)],
                         [("Game Boy", "GB", 1), ("Game Boy Advance", "GBA", 2), ("PlayStation", "PS", 1)])
        number = self.lab.add_game(1, "New: One.gba", {"New: One.gba": save(5, 700000)})
        self.lab.add(number, save(6), "phone")
        games = {g[1]: g for g in store.games(card, "1")}
        self.assertEqual(games[Path(GAME).stem][3], GAME)
        self.assertEqual(games["New: One"], (number, "New: One", 700000, None))
        # Cut in the middle, then the rest and no more.
        self.lab.cut = 300000
        with self.assertRaises(romm.Offline):
            store.download(card, number, "GBA")
        self.assertFalse(any(p.name.startswith("New") for p in (card.data/"ROMS/GBA").iterdir()))
        self.lab.cut, seen = 0, []
        title = store.download(card, number, "GBA", lambda *a: seen.append(a))
        self.assertEqual(title, "GBA/New_ One.gba")
        self.assertGreater(seen[0][1], 290)
        self.assertEqual((card.data/"ROMS"/title).read_bytes(), save(5, 700000))
        self.assertFalse(list((card.data/"ROMS").rglob(".bird*")))
        # Its save comes too, although the card can't spell the name the same way.
        self.assertEqual(self.run_(card, [title]), (0, 1, 0, 0))
        self.assertEqual(self.path(card, title).read_bytes(), save(6))

    def test_download_discs(self):
        store, card = self.sync(self.one).store, self.one
        store.shelves(card)
        discs = {f"Epic (Disc {n}).chd": save(n, 5000) for n in (1, 2)}
        number = self.lab.add_game(4, "Epic", discs)
        for _ in range(2):          # twice is once
            self.assertEqual(store.download(card, number, "PS"), "PS/Epic/Epic.m3u")
        self.assertEqual((card.data/"ROMS/PS/Epic/Epic.m3u").read_text(), "Epic (Disc 1).chd\nEpic (Disc 2).chd\n")

    def test_download_refusals(self):
        store, card = self.sync(self.one).store, self.one
        store.shelves(card)
        with self.assertRaisesRegex(ValueError, "can't play 7z"):
            store.download(card, self.lab.add_game(1, "A.7z", {"A.7z": b"x"}), "GBA")
        for name in ("../../Saves/x.gba", ".hidden.gba"):
            number = self.lab.add_game(1, "B.gba", {name: b"xx"})
            try:
                store.download(card, number, "GBA")
            except ValueError:
                pass
        self.assertEqual([p for p in card.data.rglob("*x.gba") if p.parent.name != "GBA"], [])
        number = self.lab.add_game(1, "C.gba", {"C.gba": save(1)})
        self.lab.roms[-1]["files"][0]["md5_hash"] = "0" * 32
        with self.assertRaisesRegex(ValueError, "damaged"):
            store.download(card, number, "GBA")
        self.assertFalse((card.data/"ROMS/GBA/C.gba").exists())
        self.lab.roms[-1]["files"][0]["file_size_bytes"] = 1 << 60
        with self.assertRaisesRegex(ValueError, "room"):
            store.download(card, number, "GBA")

    def test_an_older_save_comes_back(self):
        self.put(self.one, GAME, save(1))
        self.run_(self.one)
        self.run_(self.two)
        self.put(self.two, GAME, save(2))
        self.run_(self.two)
        self.run_(self.one)
        self.assertEqual(self.one.kept_titles(), [GAME])
        (name, _, who), = self.one.copies(GAME)
        self.assertEqual(who, "here")
        self.one.restore(GAME, name)
        self.assertEqual(self.path(self.one, GAME).read_bytes(), save(1))
        self.assertIn(save(2), self.kept(self.one))
        self.assertEqual(self.run_(self.one), (1, 0, 0, 0))
        # A server put back to an older day looks the same, so the other handheld asks.
        item, = self.sync(self.two).run().asked
        self.assertEqual(item.why, "older")
        self.sync(self.two).answer(item, False)
        self.assertEqual(self.path(self.two, GAME).read_bytes(), save(1))
        self.assertEqual(self.run_(self.two), (0, 0, 0, 1))

    def test_addresses(self):
        self.assertEqual(web.candidates(" romm.home/ "),
                         ["https://romm.home", "http://romm.home", "http://romm.home:8080"])
        self.assertEqual(web.candidates("http://10.0.0.2:3000"), ["http://10.0.0.2:3000"])
        for bad in ("", "ftp://x", "https://me:pw@x"):
            with self.assertRaises(ValueError):
                web.candidates(bad)
        self.assertEqual(romm.find_server(self.lab.address), (self.lab.address, (5, 5)))
        self.lab.calls.clear()
        with self.assertRaises(romm.ServerError):       # never follow to another host
            romm.find_server(self.lab.address + "/moved")
        self.assertFalse(romm.exposed("http://192.168.1.4"))
        self.assertFalse(romm.exposed("http://100.101.102.103"))
        self.assertTrue(romm.exposed("http://8.8.8.8"))
        self.assertFalse(romm.exposed("https://8.8.8.8"))
        # A name of the internet stays one, whatever this network says it is.
        with unittest.mock.patch.object(web.socket, "getaddrinfo", lambda *_: [(0, 0, 0, "", ("192.168.1.9", 0))]):
            self.assertTrue(web.exposed("http://romm.example.com"))
            for home in ("romm", "romm.home", "nas.local", "romm.lan", "x.home.arpa", "10.0.0.2"):
                self.assertFalse(web.exposed(f"http://{home}"), home)


if __name__ == "__main__":
    unittest.main()
