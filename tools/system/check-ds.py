"""Original DS cartridge. No BIOS, assets or user saves.

check-ds.py CORE FRONTEND... in the armhf build with check-stop.c preloaded.
"""
from importlib import import_module
from pathlib import Path
import struct
import sys
import tempfile

pairs = import_module("check-pairs")


def cartridge():
    arm9 = (
        # Enable the main display and VRAM A in LCDC mode.
        0xe3a00301, 0xe280ac03, 0xe3a04003, 0xe1ca40b4,
        0xe3a04080, 0xe5c04240, 0xe3a04802, 0xe5804000,
        # r1 = $02001000, r2 = frame, r9 = A presses, r10 = $04000100.
        0xe59f10e4, 0xe3a02000, 0xe3a09000, 0xe59f30dc,
        0xe5813000, 0xe280ac01, 0xe3a06a0a, 0xe3865040,
        # On scanline 192, log a frame, KEYINPUT and the A counter in WRAM.
        0xe1d040b6, 0xe35400c0, 0x1afffffc, 0xe2822001,
        0xe5812004, 0xe1da43b0, 0xe5814008, 0xe3140001,
        0x02899001, 0xe581900c,
        # Fill 16 scanlines with a color derived from both counters.
        0xe3a0751a, 0xe3a08b02, 0xe3824902, 0xe0244289,
        0xe1844804, 0xe4874004, 0xe2588001, 0x1afffffc,
        # Do two saves only, on frames 4 and 64.
        0xe3520004, 0x13520040, 0x1a000011,
        # READ byte 33 via AUXSPI. Record the old value in WRAM.
        0xe3a04003, 0xe1a0e00f, 0xea000012, 0xe1ca6ab0,
        0xe3a04000, 0xe5ca40a2, 0xe5dab0a2, 0xe581b010,
        # Send WREN then WRITE with the incremented byte.
        0xe28bb001, 0xe1ca5ab0, 0xe1ca6ab0, 0xe3a04006,
        0xe5ca40a2, 0xe3a04002, 0xe1a0e00f, 0xea000005,
        0xe1ca6ab0, 0xe5cab0a2,
        # Wait until scanline 192 has ended.
        0xe1d040b6, 0xe35400c0, 0x0afffffc, 0xeaffffd4,
        # Send command r4, then the three-byte address with chip select held.
        0xe1ca5ab0, 0xe5ca40a2, 0xe3a04000, 0xe5ca40a2,
        0xe5ca40a2, 0xe3a04021, 0xe5ca40a2, 0xe12fff1e,
        # WRAM pointer, marker.
        0x02001000, 0x42495244,
    )
    arm7 = (
        # Enable sound, set channel 8 timer, start a PSG tone and loop.
        0xe59f0018, 0xe59f1018, 0xe1c018b0, 0xe3a01a0f,
        0xe1c010b8, 0xe59f100c, 0xe5801000, 0xeafffffe,
        0x04000480, 0x0000807f, 0xeb400040,
    )
    rom = bytearray(131072)
    rom[:16] = b"BIRD TEST   ####"
    for n, (src, dest, code) in enumerate(((0x200, 0x02000000, arm9), (0x400, 0x02380000, arm7))):
        struct.pack_into("<4I", rom, 0x20 + 16 * n, src, dest, dest, len(code) * 4)
        struct.pack_into(f"<{len(code)}I", rom, src, *code)
    struct.pack_into("<II", rom, 0x80, len(rom), 0x200)
    return rom


def backup(value):
    size = 256 * 1024
    data = bytearray(b"\xa5" * size)
    data[33] = value
    data += b"|<--Snip above here to create a raw sav by excluding this DeSmuME savedata footer:"
    return data + struct.pack("<6I", size, size, 5, 3, size, 0) + b"|-DESMUME SAVE-|"


def progress(state):
    # DeSmuME SFORMAT record. Read the program's own counters, not host calls.
    tag = b"WRAM" + struct.pack("<II", 1, 0x400000)
    at = state.index(tag) + len(tag) + 0x1000
    marker, frame, keys, presses, before = struct.unpack_from("<5I", state, at)
    assert marker == 0x42495244 and keys & 1 and presses == 0
    return frame, before


class Game(pairs.Game):
    def __init__(self, folder, command, core, zipped):
        super().__init__(folder, command, core, None, False, zipped)
        self.rom = folder / "Pair.nds"
        self.rom.write_bytes(cartridge())
        self.save = folder / "saves" / self.rom.name
        self.save.mkdir(parents=True)
        self.auto = self.save / "Pair.state.auto"
        self.dsv = self.save / "Pair.dsv"


def check(game):
    game.dsv.write_bytes(backup(165))
    game.run(frames=12)
    first = game.auto.read_bytes()
    assert game.dsv.read_bytes() == backup(166)
    assert progress(pairs.plain(game.auto)) == (12, 165)
    assert pairs.RESUMED in game.run(frames=12)
    assert progress(pairs.plain(game.auto)) == (22, 165)
    assert game.dsv.read_bytes() == backup(166)
    game.auto.unlink()
    game.run(frames=12)
    assert game.dsv.read_bytes() == backup(167)
    game.auto.write_bytes(first)
    assert pairs.MIXED in game.run(frames=12)
    assert game.dsv.read_bytes() == backup(168)
    slot = game.save / "Pair.state1"
    assert slot.read_bytes() == first

    # No cartridge writes between the first and second save in the program.
    game.auto.unlink()
    assert pairs.RESUMED in game.run(frames=12, extra=("-e", "1"))
    assert progress(pairs.plain(game.auto)) == (22, 165)
    assert game.dsv.read_bytes() == backup(168)
    assert pairs.RESUMED in game.run(frames=12)
    assert progress(pairs.plain(game.auto)) == (32, 165)
    assert game.dsv.read_bytes() == backup(168)
    # A real write on the new branch must work and start from the slot's 166.
    assert pairs.RESUMED in game.run(frames=38)
    assert progress(pairs.plain(game.auto)) == (68, 166)
    assert game.dsv.read_bytes() == backup(167)
    assert slot.read_bytes() == first

    # A missing file may be recovered only from a fully accepted resume.
    game.dsv.unlink()
    assert pairs.RESUMED in game.run(frames=12)
    assert game.dsv.read_bytes() == backup(167)

    # A legacy slot with a bad chunk *after* the backup. Even if the core
    # changes the machine before refusing, it must never write that backup.
    old = pairs.plain(slot)
    length, = struct.unpack_from("<I", old, 12)
    bad = bytearray(old[:16 + ((length + 7) & ~7)] + b"END \0\0\0\0")
    at = 16 + 32
    assert old[16:31] == b"DeSmuME SState\0"
    while True:
        kind, size = struct.unpack_from("<II", old, at)
        at += 8 + size
        assert at < 16 + length
        if kind == 61:
            break
    struct.pack_into("<I", bad, at, 0x12345678)
    broken = game.save / "Pair.state2"
    broken.write_bytes(bad)
    assert "Failed to load state" in game.run(commands="8 LOAD_STATE_SLOT 2", frames=24)
    assert game.dsv.read_bytes() == backup(167) and broken.read_bytes() == bad
    assert not any(line.endswith(" rename " + str(game.dsv))
                   for line in game.steps.read_text().splitlines())
    assert progress(pairs.plain(game.auto)) == (100, 166)
    print("PASS DS bus writes, mixed generations, slot, resume and recovery", game.zipped, flush=True)


def edges(game):
    # Import an existing raw cartridge without changing its source.
    raw = game.save / "Pair.sav"
    original = backup(19)[:256 * 1024]
    raw.write_bytes(original)
    game.run(frames=12)
    assert raw.read_bytes() == original and game.dsv.read_bytes() == backup(20)
    for partial in (b"broken", bytes(1024)):
        game.put({"Pair.dsv": partial})
        game.run(frames=12)
        assert game.dsv.read_bytes() == partial
    # An empty backup before the first transaction must round-trip, too.
    game.put({})
    game.run(frames=2)
    assert pairs.RESUMED in game.run(frames=12)
    assert game.dsv.read_bytes()[33] == 0
    print("PASS DS raw import, unreadable and empty backups", flush=True)


def interrupted(game):
    prior = backup(17)
    game.put({"Pair.dsv": prior})
    game.run(frames=12)
    steps = game.steps.read_text().splitlines()
    last = next(i for i, line in enumerate(steps, 1) if line.endswith(" rename " + str(game.dsv)))
    assert [line.split()[1] for line in steps[:last]] == ["create", "write", "fsync", "rename"]
    for n in range(1, last + 1):
        game.put({"Pair.dsv": prior})
        game.run(frames=12, stop=n)
        assert game.dsv.read_bytes() == prior
        game.run(frames=12)
        assert game.dsv.read_bytes() == backup(18)
    game.put({"Pair.dsv": prior})
    # The kernel accepts a prefix and then refuses the rest.
    game.run(frames=12, limit=4096)
    assert game.dsv.read_bytes() == prior
    assert not list(game.save.glob(".bird-save-*"))
    steps = [line.split()[1] for line in game.steps.read_text().splitlines()]
    assert steps[:4] == ["create", "write", "write", "unlink"], steps
    print("PASS DS four publication stops and a short write", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    core, *frontend = sys.argv[1:]
    for zipped in (False, True):
        with tempfile.TemporaryDirectory(prefix="bird-ds.") as tmp:
            game = Game(Path(tmp), frontend, Path(core), zipped)
            check(game)
            if not zipped:
                game.put({})
                edges(game)
                interrupted(game)
