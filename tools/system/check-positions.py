#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""What one build leaves on a card, opened by the next one and by the one before.

usage: check-positions.py [--writers same|other|both] OLD NEW [CORE...]

OLD and NEW are builds: a folder with `retroarch` and the cores (*_libretro.so) in it or in
`cores`, or an unpacked SYSTEM of this machine's kind. The games are those of
save-count/rom.py, which say from their battery file alone how far they got and whether they
went on or began again. RetroArch runs with its null drivers (snes9x: see check-player.py).

Each check starts with a card the old build wrote. `other` tells RetroArch that the two
builds' emulators differ, as after an update of one; `same` that they don't.
"""
import argparse
import copy
from importlib import import_module
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
player = import_module("check-player")

RESUMED, BATTERY, REFUSED = "Resume applied", "Started from your in-game save", "Resume rejected"
KEPT = "It is kept in state slot"
# These states leave the cartridge's memory out, so only the one an exit writes goes on alone.
APART = "genesis_plus_gx"


class Build:
    def __init__(self, folder, number):
        self.folder = folder = Path(folder).resolve()
        system = folder / "usr/lib/libretro"
        self.retroarch = folder / ("usr/bin/retroarch" if system.exists() else "retroarch")
        self.cores = system if system.exists() else folder / "cores" if (folder / "cores").exists() else folder
        loader = next(iter(sorted((folder / "usr/lib").glob("ld-linux-*"))), None)
        self.run = [str(loader), "--library-path", f"{folder}/usr/lib:{folder}/usr/lib/pulseaudio"] if loader else []
        self.system, self.number = system.exists(), number

    def core(self, name):
        return self.cores / f"{name}_libretro.so"


class Card(player.Card):
    """One card that several builds use by turns."""
    def __init__(self, tmp, core, writers):
        super().__init__(tmp, argparse.Namespace(cores=tmp), core)
        self.writers = writers

    def play(self, build, frames, writer=True, extra=()):
        self.ask = build
        mark = build.number if self.writers == "other" else 0
        self.env.update(BIRD_PROVIDER_DIR=str(build.cores), BIRD_PROVIDER_ID=f"{mark:064x}_" + "0" * 64)
        return self.retroarch(frames, writer, extra)

    def begin(self, build, env, extra=()):
        return subprocess.Popen([*build.run, build.retroarch, "-v", "--config", self.tmp / "ra.cfg", *extra,
                                 "-L", build.core(self.core), self.game], env=env, stdin=subprocess.DEVNULL,
                                stdout=(self.tmp / "log").open("w"), stderr=subprocess.STDOUT)

    def killed(self, build, more):
        """The build dies in play after its battery file got `more` pictures further."""
        env, before = self.start(), self.count()[0]
        self.play_env(build)
        # At the console's own speed: flat out, the thread that saves hardly gets its turn.
        (self.tmp / "paced.cfg").write_text('vrr_runloop_enable = "true"\nautosave_interval = "1"\n')
        p = self.begin(build, env, ("--appendconfig", self.tmp / "paced.cfg"))
        end = time.monotonic() + 120
        while self.srm_count() < before + more:
            assert p.poll() is None and time.monotonic() < end, "the battery file didn't change"
            time.sleep(.05)
        p.kill()
        p.wait()
        shutil.rmtree(Path("/run/bird") / f"unsaved-{env['INVOCATION_ID']}", ignore_errors=True)

    def play_env(self, build):
        self.ask = build
        self.env.update(BIRD_PROVIDER_DIR=str(build.cores))

    def srm_count(self):
        pictures, _, wrong = player.rom.read(self.srm.read_bytes())
        return -1 if wrong else pictures

    def names(self):
        """What lies beside the game's files, without their common name."""
        stem = len(self.game.stem)
        return {p.name[stem:]: p for d in (self.saves, self.states) for p in d.iterdir()}

    def slots(self):
        return sorted(n for n in self.names() if n.startswith(".state") and n[6:].isdigit() or n == ".state")


def said(card, text):
    assert text in card.log, (card.core, text, card.log[-3000:])


def goes_on(card, build, frames=60, writer=True, extra=()):
    """The game goes on from its position: more pictures, no new power-on."""
    n, starts = card.count()
    card.play(build, frames, writer, extra)
    said(card, RESUMED)
    m, again = card.count()
    assert again == starts and n < m <= n + frames + 1, (card.core, n, m, starts, again)


def begins_again(card, build, least, frames=60):
    """The position is refused. The in-game save is whole, and the game counts on from it."""
    _, starts = card.count()
    card.play(build, frames)
    m, again = card.count()
    assert RESUMED not in card.log, card.log[-3000:]
    assert m > least and again > starts, (card.core, least, m, starts, again)


def check_turns(make, old, new):
    for writer in (True, False):
        card = make()
        card.play(old, 300, writer)
        for build in (new, new, old, new, old, old):
            goes_on(card, build, 60, writer)
        assert not writer or card.claim, "nothing was left to the card's writer"
    player.good("update, going back and another update: the game goes on each time")


def check_slot(make, old, new):
    for one, other in ((old, new), (new, old)):
        card = make()
        card.play(one, 200)
        n = card.count()
        card.auto.replace(card.states / (card.game.stem + ".state3"))
        if card.core == APART:
            continue
        card.srm.unlink()
        card.play(other, 60, extra=("--entryslot", "3"))
        m = card.count()
        assert m[1] == n[1] and m[0] > n[0], (card.core, n, m, card.log[-2000:])
    player.good("a chosen slot opens in the other build, with its in-game save")


def check_newer(make, old, new):
    """A game that was killed after it saved: its in-game save is newer than the position."""
    for one, other in ((old, new), (new, old)):
        card = make()
        card.play(one, 120)
        state = player.blocks(player.unpacked(card.auto))[b"MEM "]
        # Without its position: mGBA shows a game's writes only once the game has rested from them, and this
        # one never does after a state.
        aside = card.auto.rename(card.tmp / "aside")
        card.killed(one, 100)
        aside.rename(card.auto)
        n = card.count()[0]
        card.play(other, 60)
        said(card, BATTERY)
        assert card.count()[0] > n and card.slots(), (n, card.count(), card.slots())
        assert any(player.parts(player.unpacked(card.names()[s]))[b"MEM "] == state for s in card.slots())
    player.good("a newer in-game save wins, and the older position is kept in a slot")


def harms(state):
    """Positions the next build can't use, however they came about: {what: bytes}."""
    memory = player.parts(state)[b"MEM "]
    start = state.index(b"MEM ") + 8
    bird = state.rindex(b"BIRD")
    changed = bytearray(state)
    changed[start + len(memory) // 2] ^= 0x40
    other = state[:start - 4] + struct.pack("<I", 64) + memory[:64] + b"END " + bytes(4)
    return {"cut in half": state[:len(state) // 2], "without its end": state[:bird + 40], "one bit changed": bytes(changed),
            "empty": b"", "from another emulator": other}


def check_refused(make, old, new):
    """The position is damaged or not for this emulator: play goes on from the in-game save."""
    first = make()
    first.play(old, 240)
    state, battery, n = player.unpacked(first.auto), first.srm.read_bytes(), first.count()[0]
    for what, bad in harms(state).items():
        for build in (new, old):
            card = make()
            card.srm.write_bytes(battery)
            card.auto.write_bytes(bad)
            begins_again(card, build, n)
            kept = [p for p in card.names().values() if p != card.auto and p.exists() and p.read_bytes() == bad]
            assert kept or not bad, (card.core, what, sorted(card.names()))
            goes_on(card, build)        # and the new position is a good one
            goes_on(card, old if build is new else new)
        print(f"     {what}", flush=True)
    player.good("a position that can't be used: the in-game save is whole, play goes on from it, the file is kept")


def check_beside(make, old, new):
    """The files a newer build keeps beside a game are nothing to the older one."""
    card = make()
    card.play(old, 120)
    battery = card.srm.read_bytes()
    state = card.auto.read_bytes()
    extra = {".srm.before-1": battery, ".srm.was-1": battery, ".state.unload": state, ".state.left": state}
    for name, data in extra.items():
        (card.saves if name.startswith(".srm") else card.states).joinpath(card.game.stem + name).write_bytes(data)
    for build in (old, new, old):
        goes_on(card, build)
        there = card.names()
        assert all(there[name].read_bytes() == data for name, data in extra.items()), sorted(there)
        # Another emulator's first new position leaves the one before it in a slot.
        assert card.writers == "other" or not card.slots(), card.slots()
    player.good("copies the newer build keeps are left alone by the older one")


CHECKS = check_turns, check_slot, check_newer, check_refused, check_beside


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--writers", choices=("same", "other", "both"), default="both")
    ask.add_argument("old")
    ask.add_argument("new")
    ask.add_argument("core", nargs="*")
    ask = ask.parse_args()
    old, new = Build(ask.old, 1), Build(ask.new, 2)
    Path("/run/bird").mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="check-positions-"))
    subprocess.run([sys.executable, "-B", HERE / "save-count/rom.py", "write", tmp / "games"], check=True)
    try:
        cores = ask.core or [c for c in player.GAMES if old.core(c).exists() and new.core(c).exists()]
        assert cores, "no core that both builds have"
        for core in cores:
            if core == "snes9x" and old.system:
                print("snes9x: NOT TESTED, a build's own null video driver doesn't let it draw", flush=True)
                continue
            alike = old.core(core).read_bytes() == new.core(core).read_bytes()
            for writers in ("same", "other") if ask.writers == "both" else (ask.writers,):
                print(f"{core}: {'the same file in both builds' if alike else 'two files'}, taken for {writers}", flush=True)
                folder = tmp / core

                def make():
                    if (folder / "card").exists():
                        shutil.rmtree(folder / "card")
                    return Card(tmp, core, writers)
                for check in CHECKS:
                    check(make, old, new)
    except AssertionError:
        print(f"what the card held is in {tmp}", file=sys.stderr)
        raise
    shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
