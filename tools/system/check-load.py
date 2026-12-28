"""Drive real slot, RAM and Undo actions with a partially failing test core."""
from importlib import import_module
from pathlib import Path
import re
import struct
import sys
import tempfile

pairs = import_module("check-pairs")


def rewind(game, old):
    config = game.folder / "rewind.cfg"
    config.write_text('confirm_reset = "false"\nrewind_enable = "true"\nrewind_granularity = "1"\nrewind_buffer_size = "2"\n')
    # The stdin driver also polls after receiving each command.
    held = ";".join(f"{i} REWIND" for i in range(13, 35, 2))
    after = ";".join(f"{i} REWIND" for i in range(18, 34, 2))

    def run(commands, restore=0, write=0, embedded=False, readonly=False):
        game.rom.write_bytes(bytes([2, 0, restore, write, 4 if embedded else 0]))
        game.put({"Pair.srm": struct.pack("<I", 202), "Pair.state1": old})
        if readonly:
            game.srm.chmod(0o444)
        log = game.run(frames=48, commands=commands, auto=False, threaded=False,
                       extra=("--appendconfig", config))
        disk = 203 if write and not readonly else 202
        assert struct.unpack("<I", pairs.plain(game.srm)) == (disk,), log[-2000:]
        return [tuple(map(int, step)) for step in re.findall(r"(?:restore|finish) (\d+) (\d+) (\d+)", log)]

    trace = run(held)
    assert [x[1] for x in trace[:-1]] == list(range(12, 1, -1)), trace
    assert not game.steps.exists(), game.steps.read_text()
    assert run(held, restore=1) == [(2, 12, 202), (2, 13, 202), (2, 48, 202)]
    assert run(held, restore=2)[-2:] == [(2, 13, 202), (2, 47, 202)]
    assert run(held, restore=3)[-1] == (0, 35, 202)
    # A changed cartridge is published once before the rewind diverges.
    # Repeated restores must not replace the newer cartridge at exit.
    trace = run(held, write=1, embedded=True)
    assert trace[-1] == (2, 27, 102), trace
    assert len(re.findall(r"rename .*/Pair\.srm\n", game.steps.read_text())) == 1, game.steps.read_text()
    trace = run(held, write=1, embedded=True, readonly=True)
    assert trace[-1] == (2, 48, 203), trace
    trace = run("12 RESET;" + after)
    assert [x[1] for x in trace[:-1]] == [4, 3, 2, 1, 0, 0, 0, 0], trace
    assert all(machine == 0 and battery == 202 for machine, _, battery in trace), trace
    trace = run("12 LOAD_STATE_SLOT 1;" + after)
    assert [x[1] for x in trace[1:-1]] == [36, 35, 34, 33, 32, 32, 32, 32], trace
    assert all(machine == 1 and battery == 101 for machine, _, battery in trace), trace
    print("PASS rewind after reset and explicit load", flush=True)


def rotation(game, old):
    """A failed command must not advance, retire a slot or erase a neighbour."""
    def run(commands, fail=0, blocked=False, long_name=False, explicit=False):
        stem = "Pair" + ("x" * 140 if long_name else "")
        game.rom = game.folder / (stem + ".tst")
        game.rom.write_bytes(bytes([2, fail, 0, 0, 0]))
        base = stem + ".state"
        before = {base + i: old for i in ("", "1", "2")}
        before[base + ".png"] = b"original"
        other = {base + i: b"other game" for i in ("-copy.state", "-copy.state1",
                                                      "-copy.state.png", "0", "02", "999", ".auto")}
        before.update(other)
        game.put(before)
        if blocked:
            (game.save / (base + "3")).mkdir()
        log = game.run(commands=commands, auto=False, threaded=False, keep=3, frames=64)
        after = game.files()
        assert all(after.get(k) == v for k, v in other.items()), (commands, after.keys())
        if blocked or (fail and ";" not in commands):
            assert all(after.get(k) == v for k, v in before.items()), (commands, after.keys())
            assert base + "3" not in after
        else:
            if explicit:
                assert after[base] == old and after[base + ".png"] == b"original"
            else:
                assert base not in after and base + ".png" not in after, (commands, after.keys(), log[-1200:])
            assert after[base + "1"] == after[base + "2"] == old
            data = pairs.plain(game.save / (base + "3"))
            assert data.startswith(b"RASTATE\1MEM ") and struct.unpack_from("<I", data, 16) == (2,)
            return struct.unpack_from("<I", data, 20)[0]

    run("12 SAVE_STATE", fail=1)
    run("12 SAVE_STATE", blocked=True)
    run("12 RECORD_REPLAY", fail=1)
    run("12 RECORD_REPLAY", blocked=True)
    run("12 SAVE_STATE", long_name=True)
    assert run("12 SAVE_STATE;24 SAVE_STATE", fail=1) > 20
    assert run("12 RECORD_REPLAY;24 SAVE_STATE_SLOT 3", explicit=True) > 20
    assert run("12 RECORD_REPLAY;24 SAVE_STATE") > 20

    game.rom = game.folder / "Pair.tst"
    game.rom.write_bytes(bytes([2, 0, 0, 0, 0]))
    mixed = {"Pair.srm": struct.pack("<I", 202), "Pair.state.auto": old,
             "Pair.state1": old, "Pair.state999.png": b"other picture"}
    game.put(mixed)
    game.run(threaded=False, keep=3)
    assert (game.save / "Pair.state998").read_bytes() == old
    assert (game.save / "Pair.state999.png").read_bytes() == b"other picture"
    for keep in (998, 999):
        game.put(mixed)
        game.run(threaded=False, keep=keep, commands="12 LOAD_STATE_SLOT 1")
        assert game.auto.read_bytes() == old and game.slots() == ["Pair.state1"]
        assert struct.unpack("<I", pairs.plain(game.srm)) == (202,)
    print("PASS limited slots, failures, long names, neighbouring games and full recovery range", flush=True)


def boxes(game):
    """A box on screen must hear that its task finished. Without that it stays
    until the game is closed."""
    def run(commands="", auto=False):
        log = game.run(commands=commands, frames=60, auto=auto, threaded=False)
        last = {}
        for task, finished, text in re.findall(r"^box (\d+) (\d) (.*)$", log, re.M):
            last[task] = finished, text
        stuck = [text for finished, text in last.values() if finished == "0"]
        assert not stuck, f"left on screen: {stuck}"
        return [text for _, text in last.values()], log

    game.rom = game.folder / "Pair.tst"
    game.rom.write_bytes(bytes([1, 0, 0, 0, 16]))
    game.put({"Pair.srm": struct.pack("<I", 101)})
    run(auto=True)
    # A resume reports itself once it is applied. It needs no progress.
    shown, log = run(auto=True)
    assert "Resume applied" in log and not shown, (shown, log[-1800:])
    shown, _ = run("12 SAVE_STATE_SLOT 1;36 LOAD_STATE_SLOT 1")
    assert any("Loading" in text for text in shown), shown
    # A resume that cannot be read still says so.
    if game.zipped:
        game.auto.write_bytes(game.auto.read_bytes()[:-64])
        shown, _ = run(auto=True)
        assert any("failed" in text for text in shown), shown
    print("PASS no load leaves its box on screen", flush=True)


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
    # Closing may take Undo storage but has to serialize the current
    # machine, including when its size changed after the slot load.
    for flags, size in ((0, 8), (8, 4104)):
        game.rom.write_bytes(bytes([2, 0, 0, 0, flags]))
        game.put({"Pair.srm": struct.pack("<I", 202), "Pair.state1": old})
        game.run(commands=load, frames=60, threaded=False)
        assert struct.unpack_from("<III", pairs.plain(game.auto), 12) == (size, 1, 80)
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
    boxes(game)
    rotation(game, old)
    rewind(game, old)


if __name__ == "__main__":
    for zipped in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            check(pairs.Game(Path(tmp), sys.argv[2:], Path(sys.argv[1]), None, False, zipped))
