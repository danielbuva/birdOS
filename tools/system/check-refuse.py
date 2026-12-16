"""A state the core refuses must not count as resumed.

check-refuse.py CORES FRONTEND... The outer file is valid in every case,
as a state from before the checksum would be."""
from importlib import import_module
from pathlib import Path
import struct
import sys
import tempfile

pairs = import_module("check-pairs")


class Game(pairs.Game):
    def __init__(self, folder, command, core, name, content):
        super().__init__(folder, command, core, None, False, False)
        self.rom = folder / name
        self.rom.write_bytes(content)


def check(game, frames, starts):
    game.run(frames=frames)
    state = pairs.without_pair(pairs.plain(game.auto))
    assert state[8:12] == b"MEM "
    size, = struct.unpack_from("<I", state, 12)
    game.put({game.auto.name: state})
    assert pairs.RESUMED in game.run(frames=60), game.log[-3000:]
    for at in starts:
        at = 16 + int(size * at)
        bad = state[:at] + b"\xff" * (16 + size - at) + state[16 + size:]
        game.put({game.auto.name: bad})
        log = game.run(frames=60)
        assert pairs.RESUMED not in log, (at, log[-3000:])
        kept, = game.slots()
        assert (game.save / kept).read_bytes() == bad
        assert pairs.RESUMED in game.run(frames=60)
    print("PASS", game.core.stem, "refused", len(starts), "damaged states", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    cores, *command = sys.argv[1:]
    # The Amiga gets a blank disk and the built-in AROS ROM. Its reader only
    # recognizes a bad start.
    for core, name, content, frames, starts in (
            ("gambatte", "Pair.gb", pairs.cartridge(), 60, (0, .2, .5, .9)),
            ("puae2021", "Pair.adf", bytes(901120), 400, (0,))):
        with tempfile.TemporaryDirectory(prefix="bird-refuse.") as tmp:
            path = Path(cores) / f"core-{core}/usr/lib/libretro/{core}_libretro.so"
            check(Game(Path(tmp), command, path, name, content), frames, starts)
