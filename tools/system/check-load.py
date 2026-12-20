"""Drive real slot, RAM and Undo actions with a partially failing test core."""
from importlib import import_module
from pathlib import Path
import re
import struct
import sys
import tempfile

pairs = import_module("check-pairs")


def check(game):
    game.rom = game.folder / "Pair.tst"
    game.rom.write_bytes(bytes([1, 0, 0, 0, 0]))
    game.srm.write_bytes(struct.pack("<I", 101))
    game.run(threaded=False)
    old = game.auto.read_bytes()
    damaged = bytearray(pairs.plain(game.auto))
    # Corrupt a machine byte. The core itself would accept the result.
    damaged[16] ^= 1
    protect = game.folder / "protect.cfg"
    protect.write_text('block_sram_overwrite = "true"\n')
    save_only = game.folder / "save-only.cfg"
    save_only.write_text('savestate_auto_load = "false"\n')

    def trial(commands, expected, *, capture=0, restore=0, write=0, no_undo=False,
              slot=old, protected=False, readonly=False, disk=202, restores=None,
              preserve_auto=False):
        game.rom.write_bytes(bytes([2, capture, restore, write, no_undo | (protected << 1)]))
        game.put({"Pair.srm": struct.pack("<I", 202), "Pair.state1": slot, "Pair.state2": old})
        if readonly:
            game.srm.chmod(0o444)
        extra = ("--appendconfig", protect) if protected else ()
        if preserve_auto:
            game.auto.write_bytes(old)
            extra = ("--appendconfig", save_only)
        log = game.run(commands=commands, frames=60, auto=preserve_auto, threaded=False, extra=extra)
        trace = [tuple(map(int, step)) for step in re.findall(r"restore (\d+) (\d+) (\d+)", log)]
        actual = re.findall(r"finish (\d+) (\d+) (\d+)", log)
        assert actual and tuple(map(int, actual[-1])) == expected, (commands, expected, trace, log[-2400:])
        if restores is not None:
            assert trace == restores, (commands, restores, trace, log[-1800:])
        assert struct.unpack("<I", pairs.plain(game.srm)) == (disk,), log[-1800:]
        if preserve_auto:
            assert game.auto.read_bytes() == old and "Preserving previous automatic state" in log
        return log

    load = "12 LOAD_STATE_SLOT 1"
    undo = ";24 VRR_RUNLOOP_TOGGLE"
    retry = ";36 VRR_RUNLOOP_TOGGLE"
    live = (2, 60, 202)
    chosen = (1, 80, 101)
    trial(load, chosen)
    trial(load, (1, 80, 202), protected=True)
    trial(load, live, capture=1, restores=[])
    trial(load, live, slot=damaged, restores=[])
    trial(load, live, restore=1, restores=[(1, 32, 101), (2, 12, 202)])
    trial(load, (0, 48, 202), restore=3, preserve_auto=True)
    trial(load, (2, 60, 203), write=4, readonly=True, restores=[])
    trial(load, (1, 80, 102), write=44, disk=102)
    trial(load + undo, (2, 49, 202))
    trial(load + undo, chosen, capture=2)
    trial(load + undo, chosen, restore=2)
    trial(load + undo + retry, (1, 69, 101))
    for failure in (dict(capture=2), dict(restore=2)):
        trial(load + undo + retry, (2, 38, 202), **failure)
        trial(load + ";24 LOAD_STATE_SLOT 2" + retry, (2, 38, 202), **failure)

    # Cores can disable Undo for memory reasons. A refused load still
    # gets the original battery and must not continue the partial machine.
    trial(load + undo, chosen, capture=1, no_undo=True)
    trial(load, (0, 48, 202), restore=1, no_undo=True)

    ram = "12 RECORD_REPLAY;24 PLAY_REPLAY"
    trial(ram, (2, 49, 202))
    trial(ram, live, capture=2, restores=[])
    trial(ram, live, restore=1)
    trial(ram + retry, (2, 49, 202))
    trial("12 RECORD_REPLAY;24 RECORD_REPLAY;36 PLAY_REPLAY", (2, 38, 202),
          capture=2, no_undo=True)
    # Undo Save restores the prior file byte-for-byte, even if compressed.
    trial("12 SAVE_STATE_SLOT 1", live)
    assert (game.save / "Pair.state1").read_bytes() != old
    trial("12 SAVE_STATE_SLOT 1;24 HALT_REPLAY", live)
    assert (game.save / "Pair.state1").read_bytes() == old
    print("PASS manual loads, refused captures, rollback, Undo and RAM saves",
          "RZIP" if game.zipped else "raw", flush=True)


if __name__ == "__main__":
    for zipped in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            check(pairs.Game(Path(tmp), sys.argv[2:], Path(sys.argv[1]), None, False, zipped))
