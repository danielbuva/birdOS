"""An automatic state must not replace newer files a core writes itself.

check-files.py EARLY_CORE LATE_CORE DEEP_CORE CARD_CORE FRONTEND... with check-stop.c preloaded"""
from importlib import import_module
from pathlib import Path
import struct
import sys
import tempfile
import zlib

pairs = import_module("check-pairs")
MIXED, RESUMED = pairs.MIXED, pairs.RESUMED


class Game(pairs.Game):
    def __init__(self, folder, command, core, name, owned):
        super().__init__(folder, command, core, None, False, False)
        self.rom = folder / "Pair.tst"
        self.rom.write_bytes(b"test")
        if owned:
            # The session layout, one folder for each game.
            self.save = folder / "saves" / self.rom.name
            self.save.mkdir(parents=True)
            self.auto = self.save / "Pair.state.auto"
        self.own = self.save / name

    def files(self):
        return {str(p.relative_to(self.save)): p.read_bytes()
                for p in self.save.rglob("*") if p.is_file()}

    def put(self, files):
        for name in files:
            (self.save / name).parent.mkdir(parents=True, exist_ok=True)
        for p in self.save.rglob("*"):
            if p.is_file():
                p.unlink()
        for name, data in files.items():
            (self.save / name).write_bytes(data)

    def saved(self):
        # A core's own write can stop after creating an empty file.
        data = self.own.read_bytes() if self.own.exists() else b""
        return struct.unpack_from("<I", data)[0] if data else 0


class CardGame(Game):
    """Progress is on a card every game shares, outside the save folder."""

    def __init__(self, folder, command, core, rom="Pair.tst"):
        super().__init__(folder, command, core, "unused", True)
        self.rom = folder / rom
        self.rom.write_bytes(b"test")
        self.root = folder
        self.own = folder / "dc/vmu_save_A1.bin"

    def files(self):
        cards = {f"dc/{p.name}": p.read_bytes() for p in self.own.parent.glob("*")}
        return dict(super().files(), **cards)

    def put(self, files):
        self.own.parent.mkdir(exist_ok=True)
        for p in self.own.parent.glob("*"):
            p.unlink()
        super().put({k: v for k, v in files.items() if not k.startswith("dc/")})
        for name, data in files.items():
            if name.startswith("dc/"):
                (self.folder / name).write_bytes(data)


def late_read(game):
    game.put({})
    game.run()
    first = game.files()
    damaged(game, first)
    for threaded in (True, False):
        game.put(first)
        log = game.run(delay=True, threaded=threaded)
        assert "Delaying state read" in log and RESUMED in log, log[-2000:]
        # Two warmup calls, then exactly thirty calls in the resumed game.
        for frames, saved in ((62, 2), (92, 3)):
            if saved == 3:
                assert RESUMED in game.run(threaded=threaded), game.log[-2000:]
            progress = struct.unpack_from("<II", pairs.plain(game.auto), 16)
            assert progress == (frames, saved) and game.saved() == saved, (
                threaded, progress, game.saved(), game.log[-2000:])
            assert not game.slots()
    game.put(first)
    log = game.run(delay=True, threaded=True, commands="4 QUIT")
    assert "Delaying state read" in log and RESUMED not in log, log[-2000:]
    assert first == game.files(), game.log[-2000:]


def damaged(game, first):
    # Correct checksum, unsupported layout or out-of-bounds block on armhf.
    state = first["Pair.state.auto"]
    start = state.index(b"BIRD", 24)
    for offset, word in ((start + 8, 3), (start + 88 + 4, 0xfffffff9),
                         (start + 88 + 12, 0xfffffffc), (12, 0xffffffff)):
        bad = bytearray(state)
        struct.pack_into("<I", bad, offset, word)
        struct.pack_into("<I", bad, len(bad) - 16, zlib.crc32(bad[:-16]))
        game.put({"Pair.state.auto": bad})
        assert pairs.DAMAGED in game.run() and game.saved() == 1, offset
        kept, = game.slots()
        assert (game.save / kept).read_bytes() == bad


def check(game):
    assert RESUMED not in game.run() and game.saved() == 1
    first = game.files()
    for n in range(2, 5):
        assert RESUMED in game.run() and game.saved() == n, game.log[-3000:]
    game.put(first)
    game.run()
    second = game.files()
    steps = game.steps.read_text().splitlines()
    for start in ({}, first):
        for n in range(1, len(steps) + 1):
            game.put(start)
            try:
                game.run(stop=n)
            except AssertionError:
                if start or "Auto save state" not in game.log:
                    raise
                continue  # the first session takes fewer steps
            before = game.saved()
            log = game.run()
            assert game.saved() == before + 1, (steps[n - 1], before, game.saved(), log[-2000:])
            assert RESUMED in game.run() and game.saved() == before + 2, (
                steps[n - 1], before, game.saved(), game.log[-2000:])
            if game.slots():
                assert first["Pair.state.auto"] in game.files().values()
    own, = [k for k in first if ".state" not in k and k.endswith(game.own.name)]

    # The file is newer, or a state from before this format can't say.
    for state in (first["Pair.state.auto"], pairs.without_pair(second["Pair.state.auto"])):
        game.put({own: second[own], "Pair.state.auto": state})
        assert MIXED in game.run() and game.saved() == 3
        kept, = game.slots()
        assert (game.save / kept).read_bytes() == state
        assert RESUMED in game.run() and game.slots() == [kept]

    # No file holds no progress.
    game.put({"Pair.state.auto": second["Pair.state.auto"]})
    assert RESUMED in game.run() and game.saved() == 3

    # States saved during play name the file as it is then.
    game.put(first)
    game.run(commands="30 SAVE_STATE", frames=60)
    assert game.saved() == 2 and RESUMED in game.run() and game.saved() == 3
    # Closing a game without leaving the frontend takes the other path.
    game.put(first)
    assert "Resume applied" in game.run(commands="30 CLOSE_CONTENT", frames=60)
    assert game.saved() == 2, game.log[-2000:]
    assert RESUMED in game.run() and game.saved() == 3 and not game.slots(), game.log[-2000:]
    return len(steps)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    early, late, deep, card, *command = sys.argv[1:]
    for core, name in ((early, "Pair.dsv"), (late, "fbneo/Pair.fs"), (deep, "mame2003-plus/hi/Pair.hi")):
        for owned in (False, True):
            with tempfile.TemporaryDirectory(prefix="bird-files.") as tmp:
                game = Game(Path(tmp), command, Path(core), name, owned)
                if not owned:
                    # Another game's file in a shared folder says nothing.
                    other = game.save / f"Other{game.own.suffix}"
                    steps = check(game)
                    other.write_bytes(b"one")
                    assert RESUMED in game.run()
                else:
                    steps = check(game)
                    if core in (early, late):
                        late_read(game)
                print("PASS", Path(name).suffix, "own folder" if owned else "shared folder",
                      steps, "stops", flush=True)
    with tempfile.TemporaryDirectory(prefix="bird-files.") as tmp:
        game = CardGame(Path(tmp), command, Path(card))
        steps = check(game)
        # Another game saved to a second card. The state holds an old copy.
        other = game.own.with_name("vmu_save_B1.bin")
        other.write_bytes(b"one")
        assert MIXED in game.run() and other.read_bytes() == b"one"
        assert RESUMED in game.run()
        # The console's clock and settings are not progress.
        game.own.with_name("dc_nvmem.bin").write_bytes(b"clock")
        assert RESUMED in game.run()
    with tempfile.TemporaryDirectory(prefix="bird-files.") as tmp:
        # An arcade set on the same core has no cards.
        game = CardGame(Path(tmp), command, Path(card), "Pair.zip")
        game.run()
        game.own.with_name("vmu_save_B1.bin").write_bytes(b"one")
        assert RESUMED in game.run()
    print("PASS shared cards", steps, "stops", flush=True)
