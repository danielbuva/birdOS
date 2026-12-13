#!/usr/bin/env python3
"""Restart the layout A installer after abrupt worker exit on private copies."""
import argparse
import multiprocessing
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import offline as u


def worker(args, contract, stop, action, release):
    u.CONTRACT.update(contract)
    flash, data, edge, _ = args
    replace = os.replace
    unlink = Path.unlink
    copy = shutil.copyfileobj

    def partial(src, dst):
        if ((stop == u.SYSTEM and Path(src.name) == edge/"runtime"/u.SYSTEM) or
                (stop == "KERNEL" and Path(src.name) == edge/"boot"/"KERNEL") or
                (stop == u.SELECTOR and Path(dst.name) == flash/"extlinux"/u.SCRATCH)):
            length = min(1 << 20, os.fstat(src.fileno()).st_size // 2)
            dst.write(src.read(length))
            dst.flush()
            os.fsync(dst.fileno())
            os._exit(91)  # Skip publish's finally block.
        copy(src, dst)

    def activate(src, dst):
        replace(src, dst)
        if ((stop == "rename" and dst == flash/u.SELECTOR) or
                (stop == "SYSTEM rename" and dst.name == u.SYSTEM)):
            os._exit(91)  # Before the directory sync and final validation.

    def remove(path, **kwargs):
        unlink(path, **kwargs)
        if (stop == "boot cleanup" and flash in path.parents or
                stop == "runtime cleanup" and data in path.parents):
            os._exit(91)

    with patch.object(shutil, "copyfileobj", partial), patch.object(os, "replace", activate), \
            patch.object(Path, "unlink", remove):
        if action == "restore":
            u.restore(*args, release)
        elif action == "revert":
            u.revert(*args)
        elif action == "repair":
            u.repair(*args, release)
        else:
            u.install(*args, accept=stop.endswith("cleanup"))


def exercise(root, bundles, public):
    flash, data = root/"flash", root/"data"
    outgoing, returning = bundles/"outbound", bundles/"homeward"
    a, b = (u.verify(edge, public) for edge in (outgoing, returning))
    original, trial = a["base"], a["target"]
    u.require(b["base"] == trial and b["target"] == original, "not a signed round trip")
    boot, runtime = u.paths(flash, data, original["release"])
    for source, dest in (("boot", boot), ("runtime", runtime)):
        shutil.copytree(returning/source, dest)
    (flash/"extlinux").mkdir()
    shutil.copyfile(boot/u.SELECTOR, flash/u.SELECTOR)
    (data/"Bird/layout").write_text(u.CONTRACT["layout"]+"\n")
    with (data/u.STORAGE).open("xb") as state:
        state.truncate(256 << 20)
        state.seek(1080)
        state.write(b"\x53\xefsettings")
    samples = ("Bird/state/favorites.txt", "Bird/state/battery-policy", "Saves/GB/Test.gb/Test.sav")
    for name in samples:
        (data/name).parent.mkdir(parents=True, exist_ok=True)
        (data/name).write_text(name)
    first = u.inventory(flash), u.inventory(data)

    def check(expected):
        u.require(u.current(flash, data) == expected, "unexpected active installation")
        u.require(u.validate(boot, runtime) == original, "original changed")
        u.require(all((data/n).read_text() == n for n in samples), "user data changed")
        with (data/u.STORAGE).open("rb") as state:
            state.seek(1082)
            u.require(state.read(8) == b"settings", "settings changed")

    def stop(edge, point, active, scratch=None, *, action="install"):
        release = active["release"]
        proc = multiprocessing.get_context("spawn").Process(
            target=worker, args=((flash, data, edge, public), u.CONTRACT, point, action, release))
        proc.start()
        proc.join()
        u.require(proc.exitcode == 91, f"missed interruption at {point}")
        if scratch is not None:
            source = boot/u.SELECTOR if action == "revert" else (
                edge/("runtime" if point == u.SYSTEM else "boot")/point)
            with source.open("rb") as src:
                fragment = src.read(min(1 << 20, source.stat().st_size // 2))
            u.require(fragment and scratch.read_bytes() == fragment, "wrong partial file")
        if action == "restore":
            u.require(all((data/n).read_text() == n for n in samples), "user data changed")
            u.require(u.record(data/u.STORAGE) == first[1][u.STORAGE], "STORAGE changed")
            u.require(not os.path.lexists(flash/u.SELECTOR), "published selector too soon")
        elif action == "repair" and point == u.SELECTOR:
            u.require(not os.path.lexists(flash/u.SELECTOR), "published a partial selector")
            u.require(u.validate(*u.paths(flash, data, release)) == active, "repair changed target")
        else:
            check(active)
        print(edge.name, action, point, active["release"], flush=True)

    check(original)
    new_boot, new_runtime = u.paths(flash, data, trial["release"])
    stop(outgoing, u.SYSTEM, original, u.staging(new_runtime)/u.SCRATCH)
    stop(outgoing, "KERNEL", original, u.staging(new_boot)/u.SCRATCH)
    for edge, old, new in ((outgoing, original, trial), (returning, trial, original)):
        stop(edge, u.SELECTOR, old, flash/"extlinux"/u.SCRATCH)
        stop(edge, "rename", new)
        u.install(flash, data, edge, public)
        check(new)
        # Lose the selector on the private copy. Stop repair twice without
        # clearing scratch between attempts, then repeat the signed repair.
        saved = u.inventory(flash), u.inventory(data)
        (flash/u.SELECTOR).unlink()
        stop(edge, u.SELECTOR, new, flash/"extlinux"/u.SCRATCH, action="repair")
        stop(edge, "rename", new, action="repair")
        u.repair(flash, data, edge, public, new["release"])
        check(new)
        u.require(saved == (u.inventory(flash), u.inventory(data)), "repair changed files")
        if edge == outgoing:
            stop(edge, u.SELECTOR, trial, flash/"extlinux"/u.SCRATCH, action="revert")
            stop(edge, "rename", original, action="revert")
            u.revert(flash, data, edge, public)
            check(original)
            u.install(flash, data, edge, public)
            check(trial)
    stop(returning, "boot cleanup", original)
    stop(returning, "runtime cleanup", original)
    u.install(flash, data, returning, public, accept=True)
    check(original)
    u.require(first == (u.inventory(flash), u.inventory(data)), "final files differ")
    # No other OS remains. Recover from the retained signed download alone.
    (runtime/u.SYSTEM).write_bytes(b"broken")
    (boot/"KERNEL").unlink()
    (flash/u.SELECTOR).unlink()
    stop(returning, u.SYSTEM, original, runtime/u.SCRATCH, action="restore")
    u.require((runtime/u.SYSTEM).read_bytes() == b"broken", "torn replacement exposed")
    stop(returning, "SYSTEM rename", original, action="restore")
    u.require(u.record(runtime/u.SYSTEM) == original["runtime"][u.SYSTEM], "wrong replacement")
    stop(returning, "KERNEL", original, boot/u.SCRATCH, action="restore")
    u.require(not os.path.lexists(boot/"KERNEL"), "torn kernel exposed")
    stop(returning, u.SELECTOR, original, flash/"extlinux"/u.SCRATCH, action="restore")
    u.require(u.validate(boot, runtime) == original, "incomplete repair before selector")
    u.restore(flash, data, returning, public, original["release"])
    check(original)
    u.require(first == (u.inventory(flash), u.inventory(data)), "restored files differ")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loader", choices=u.LOADERS, default=u.CONTROL)
    parser.add_argument("--boundary-trial", action="store_true")
    parser.add_argument("bundles", type=Path)
    parser.add_argument("public", type=Path)
    args = parser.parse_args()
    u.CONTRACT["bootloader"] = args.loader
    if args.boundary_trial:
        u.CONTRACT["boundary_trial"] = True
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp), args.bundles, args.public)
    print("ok - restored exact original file inventory after eighteen worker exits")
