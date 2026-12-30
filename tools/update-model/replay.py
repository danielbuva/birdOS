#!/usr/bin/env python3
"""Compare the update model with birdOS's own updater.

usage: replay.py [--runs N] [--steps N] [--seed S]

Random orders of installs, Keep, going back and starts, on disposable folders,
with the updater's own code: handheld.py behind the menu, offline.py as
bird-update.py calls it over USB. Half of them lose power before one of their
writes, or find the card full from there on. What is in the folders after each has
to be what the model allows (replay.blood). The same logs then have to refute the model with one of its
rules left out. Blocks, flushes and their order are not in it: a folder has
none (tools/cloud/check-update-writes.py has them). Needs Linux and Blood.
"""
import argparse
import concurrent.futures
import contextlib
import errno
import importlib
import io
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT/"kernel/rocknix/tests"), str(ROOT)]
KEEP, BACK, INSTALL = 0, 1, 2       # the last one plus the build, 1 or 2
FRESH, EVENT = 5, 18                # a new card, and the numbers of an event
USUAL, FAST = 6, 7                  # the memory card's speed


class Cut(BaseException):
    """The power goes. No handler of the updater catches it."""


class Power:
    """Ends everything before the n-th write of an operation."""
    left, root, before, after, full, card = None, "/nowhere", None, None, False, ()

    def __call__(self, event, args):
        if self.left is None:
            return
        if event == "open":
            path, _, flags = args
            if not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
                return
        elif event in ("os.rename", "os.remove", "os.mkdir", "os.rmdir"):
            path = args[0]
        else:
            return
        if isinstance(path, int) or not os.fsdecode(path).startswith(self.root):
            return
        if self.full and not os.fsdecode(path).startswith(self.card):
            return
        self.left -= 1
        if self.after and event == "os.rename" and str(args[1]).endswith(self.after):
            self.left = 1           # the next write
            return
        if self.left <= 0 or self.before and event == "os.rename" and str(args[1]).endswith(self.before):
            if not self.full:
                raise Cut
            if event in ("open", "os.mkdir"):       # names can still change and go
                raise OSError(errno.ENOSPC, "No space left on device")


def history(t, u, power, dice, steps, log):
    """One card until only its newest build is left. Returns the steps that are left."""
    card = t.Handheld("test_install_then_keep")
    card.setUp()
    names = ("v1", "v2", "v3")
    exchange = u.exchange
    # Half the handhelds have the revised screen, and half of those are an RG SP with files of its own.
    # The build they start with knows it, a newer one may not, or knows only the other of the two.
    revised, fits = dice.random() < .5, [dice.random() < .7 for _ in names]
    fits[0] |= revised
    kinds = [u.PANEL2, u.RG_SP]
    dice.shuffle(kinds)
    mine, other = kinds
    pairs = [mine if fit else dice.choice((False, other)) for fit in fits]
    # Each build has both speeds of the memory card, only the fast one as 38 and 44, or no fast one.
    speeds = [dice.choice((True, True, True, "before", False)) for _ in names]
    if pairs[0] or speeds[0]:
        card.with_panel2(pairs[0], speeds=speeds[0])
    if revised:
        t.put(card.flash, u.SELECTOR, (card.flash/"bird-releases/v1"/mine).read_bytes())
    log += [FRESH, revised, *(sum(1 << b for b in range(3) if which[b]) for which in
                                (fits, [s is True for s in speeds], [s == "before" for s in speeds]))] + [0]*(EVENT - 5)

    def swap(one, other):       # not a call that the audit hook sees
        power("os.rename", (str(one),))
        return exchange(one, other)

    with patch.object(u, "exchange", swap):
        bundles = [None, card.bundle("v2", 2, 1, panel2=pairs[1], speeds=speeds[1]),
                   card.bundle("v3", 3, 1, panel2=pairs[2], speeds=speeds[2])]
        files = {n: sum(1 for p in root.rglob("*") if p.is_file()) for n, root in
                 (("v1", card.flash/"bird-releases/v1"), ("v2", bundles[1]/"boot"), ("v3", bundles[2]/"boot"))}
        power.root, power.card = str(card.root), (str(card.flash), str(card.data))
        while steps > 0:
            steps -= 1
            what, usb = dice.choice((KEEP, BACK, BACK, INSTALL + 1, INSTALL + 2)), dice.random() < .3
            if dice.random() < .15:
                what, usb = dice.choice((USUAL, FAST)), True
            for old in card.data.glob("*.birdupdate"):
                old.unlink()
            if what in (INSTALL + 1, INSTALL + 2) and not usb:
                shutil.copy(card.root/f"pack-{what}", card.data/"new.birdupdate") if (card.root/f"pack-{what}").exists() \
                    else pack(t.h, bundles[what - INSTALL], card.root/f"pack-{what}", card.data/"new.birdupdate")
            power.left = int(2 ** dice.uniform(0, 8)) if dice.random() < .5 else None
            # Half a description takes a cut between two late writes, which chance finds too seldom.
            power.before, power.after, power.full = None, None, dice.random() < .3
            if dice.random() < .08:
                power.left, power.before, power.full = 1 << 30, ".sig", False
            elif what == KEEP and dice.random() < .2:       # and so does half a deletion
                power.left, power.after, power.full = 1 << 30, ".deleting", False
            cut = False
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    (over_usb if usb else at_menu)(t, card, u, what, bundles)
            except Cut:
                cut = True
            if power.full and power.left is not None and power.left <= 0:
                cut = 2                 # it stopped by itself, and could tidy up
            power.left = None
            log += [what, usb, cut, *look(card, u, names, files)]
            if log[-EVENT + 3] == 2 and not any(log[-13:-5]):
                break
    card.doCleanups()
    return steps


def record(job):
    seed, steps = job
    dice = random.Random(seed)
    t = importlib.import_module("test-handheld")
    import offline as u
    power = Power()
    sys.addaudithook(power)
    t.Handheld.setUpClass()
    log = []
    while steps > 0:
        steps = history(t, u, power, dice, steps, log)
    t.Handheld.doClassCleanups()
    return "".join(chr(97 + int(x)) for x in log)


def pack(h, bundle, kept, out):
    h.pack(bundle, out)
    shutil.copy(out, kept)


def at_menu(t, card, u, what, bundles):
    class Person(t.Answers):
        def ask(self, *lines):
            text = " ".join(lines)
            return ("KEEP THIS" in text and what == KEEP or "GO BACK TO" in text and what == BACK
                    or "INSTALL THIS" in text and what > INSTALL)
    machine = card.card()
    machine.console = Person()
    handed = []

    def execv(python, argv):
        handed.append(argv)
        raise SystemExit
    with patch.object(os, "execv", execv):
        try:
            t.h.run(machine, [])
        except SystemExit:
            t.h.run(machine, handed[0][3:])


def over_usb(t, card, u, what, bundles):
    """bird-update.py's device(), whose mounts need a handheld."""
    incoming = card.data/"Bird/incoming/update"
    running = u.selected(card.flash/u.SELECTOR)
    try:
        if what in (USUAL, FAST):
            u.card_speed(card.flash, card.data, card.trusted, what == FAST)
        elif what > INSTALL:
            u.clear(incoming)
            shutil.copytree(bundles[what - INSTALL], incoming)
            u.install_build(card.flash, card.data, incoming, card.trusted, loader=t.h.check_loader(card.root/"disk"))
            u.clear(incoming)
        else:
            assert u.selected(card.flash/u.SELECTOR) == running
            (u.accept_build if what == KEEP else u.revert_build)(card.flash, card.data, card.trusted)
    except (OSError, ValueError, KeyError, EOFError):
        pass


def look(card, u, names, files):
    out = [names.index(u.selected(card.flash/u.SELECTOR)), (card.data/"Bird/incoming/update").exists()]
    for name in names:
        boot, runtime = u.paths(card.flash, card.data, name)
        count = sum(1 for p in boot.rglob("*") if p.is_file()) if boot.is_dir() else None
        out += [2 if count == files[name] else 3 if count is not None else int(u.staging(boot).exists()),
                2 if runtime.is_dir() else 3 if runtime.with_name(f".{name}.deleting").exists()
                else int(u.staging(runtime).exists()),
                *(p.exists() for p in u.described(card.data, name))]
    # The start file is one of the build's own: which screen, and twice as much for the card's fast mode.
    start, boot = (card.flash/u.SELECTOR).read_bytes(), card.flash/"bird-releases"/names[out[0]]
    kind = [name != u.SELECTOR for name in (u.SELECTOR, u.PANEL2, u.RG_SP) for path in (name, u.FASTER[name])
            if (boot/path).exists() and (boot/path).read_bytes() == start]
    return out + [kind[0] + 2*(u.CARD_FAST in start.split()) if len(kind) == 1 else 9]


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--runs", type=int, default=200)
    ask.add_argument("--steps", type=int, default=25)
    ask.add_argument("--seed", type=int, default=1)
    ask = ask.parse_args()
    with concurrent.futures.ProcessPoolExecutor(max_tasks_per_child=1) as pool:
        logs = list(pool.map(record, [(ask.seed + n, ask.steps) for n in range(ask.runs)]))
    tmp = Path(tempfile.mkdtemp(prefix="replay-"))
    try:
        out = ["namespace up", "pub fn recorded(n: u32) -> str {"]
        out += [f'    if n == {n}u32 {{ return "{log}" }}' for n, log in enumerate(logs)]
        out += ['    ""', "}",
                f'test "replay: the model allows what the code did" {{ assert refused({len(logs)}u32, 0u8, true) == 0u32 }}',
                'test "replay: a rule less is noticed" {',
                f"    for how: u8 in 1u8..7u8 {{ assert refused({len(logs)}u32, how, false) != 0u32 }}", "}"]
        shutil.copytree(HERE, tmp/"model", ignore=shutil.ignore_patterns("*_tests.blood", "__pycache__"))
        (tmp/"model/logs.blood").write_text("\n".join(out) + "\n")
        print(f"{len(logs)} runs, {len(logs)*ask.steps} operations")
        subprocess.run(["blood", "pkg", "lock"], cwd=tmp/"model", check=True, capture_output=True)
        found = subprocess.run(["blood", "test", "-k", "replay", "--show-output", "--timeout=600"], cwd=tmp/"model",
                               capture_output=True, text=True)
        print("\n".join(dict.fromkeys((found.stdout + found.stderr).splitlines())))
        return found.returncode
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
