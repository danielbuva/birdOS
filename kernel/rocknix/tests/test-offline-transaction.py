#!/usr/bin/env python3
"""Restart the real CLI after process death, not simulated media power loss."""
import importlib
import multiprocessing
import os
from pathlib import Path
import runpy
import shutil
import unittest
from unittest.mock import patch

fixture = importlib.import_module("test-offline")
import offline as u


def worker(pairs, argv, operation, stop):
    owner = {"mkdir": Path, "unlink": Path, "copyfileobj": shutil}.get(operation, os)
    original = getattr(owner, operation)

    def cut(*args, **kwargs):
        if operation == "copyfileobj":
            src, dst = args[:2]
            if Path(dst.name) == stop:
                dst.write(src.read(1))
                dst.flush()
                os.fsync(dst.fileno())
                os._exit(91)  # No Python cleanup.
            return original(*args, **kwargs)
        result = original(*args, **kwargs)
        path = Path(args[1] if operation in ("rename", "replace") else args[0])
        if path == stop or (operation in ("unlink", "rmdir") and stop in path.parents):
            os._exit(91)
        return result

    # Only the two kernel/DTB/SYSTEM pins are synthetic. The child independently
    # checks the real signature, payload, card state and selector on every run.
    # On Linux rmtree names what it removes relative to an open folder, which the
    # cut can't recognise. Without that it passes whole paths, as on a Mac.
    with patch.object(u, "PAIRINGS", pairs), patch.object(owner, operation, cut), \
            patch.object(u.shutil, "_use_fd_functions", False):
        u.main(argv)


class Transaction(fixture.UpdateFixture):
    def test_vm_fixture_and_user_sentinels(self):
        # Also exercise the optional QEMU helpers on hosts without QEMU.
        # Redirect only the guest's absolute fixture paths. No mount commands.
        here = Path(__file__).resolve().parent
        host = runpy.run_path(str(here/"offline-vm.py"))
        run = runpy.run_path(str(here/"offline-vm-guest.py"))["run"]
        tmp = self.bundle.parent/"vm"
        root = tmp/"guest"
        root.mkdir(parents=True)
        host["fixtures"](root, tmp)
        self.assertFalse((root/"private").exists())
        with patch.dict(run.__globals__, Path=lambda path: root/Path(path).relative_to("/")):
            run("seed")
            run("recover-file")
        self.assertEqual(u.current(root/"flash", root/"data")["release"], "v2")

    def test_one_build_vm_fixture_and_recovery(self):
        here = Path(__file__).resolve().parent
        host = runpy.run_path(str(here/"offline-vm.py"))
        run = runpy.run_path(str(here/"offline-vm-guest.py"))["run"]
        tmp = self.bundle.parent/"one-build-vm"
        root = tmp/"guest"
        root.mkdir(parents=True)
        cases = host["fixtures"](root, tmp, one_build=True)
        self.assertEqual(len(cases), len(set(cases)))
        self.assertFalse((root/"private").exists())
        flash, data, key = root/"flash", root/"data", root/"public"
        with patch.dict(run.__globals__, Path=lambda path: root/Path(path).relative_to("/")):
            run("seed-build")
            self.assertEqual(u.installed_build(flash, data, key)["release"], "v1")
            run("recover-build-install-file-1")
            self.assertEqual(u.installed_build(flash, data, key)["release"], "v2")
            run("recover-build-revert-rename")
            self.assertEqual(u.installed_build(flash, data, key)["release"], "v1")
        self.assertEqual({cut.split("-")[1] for cut in cases},
                         {"install", "accept", "revert", "repair"})

    def test_process_death_and_resume(self):
        old = u.paths(self.flash, self.data, "v1")
        boot, runtime = u.paths(self.flash, self.data, "v2")
        target = u.verify(self.bundle, self.pub)["target"]
        selector = self.flash/u.SELECTOR
        cuts = 0

        def argv(action):
            release = ["--release", "v2"] if action in ("restore", "repair") else []
            return [action, *release, *map(str, self.args)]

        def stop(action, operation, path, active):
            nonlocal cuts
            proc = multiprocessing.get_context("spawn").Process(
                target=worker, args=(u.PAIRINGS, argv(action), operation, path))
            proc.start()
            proc.join(30)
            if proc.is_alive():
                proc.kill()
                proc.join()
            self.assertEqual(proc.exitcode, 91, (action, operation, path))
            proc.close()
            cuts += 1
            if active is None:
                self.assertFalse(os.path.lexists(selector))
            else:
                self.assertEqual(u.current(self.flash, self.data), active)
            if action not in ("accept", "restore"):
                self.assertEqual(u.validate(*old), self.base)
            self.assertEqual((self.data/"ROMS/GB/Test.sav").read_bytes(), b"saved")
            with (self.data/u.STORAGE).open("rb") as f:
                f.seek(1082)
                self.assertEqual(f.read(13), b"user settings")

        for dest, key in ((runtime, "runtime"), (boot, "boot")):
            partial = u.staging(dest)
            stop("install", "mkdir", partial, self.base)
            stop("install", "copyfileobj", partial/u.SCRATCH, self.base)
            self.assertEqual((partial/u.SCRATCH).stat().st_size, 1)
            stop("install", "unlink", partial/u.SCRATCH, self.base)
            stop("install", "copyfileobj", partial/u.SCRATCH, self.base)
            for name in sorted(target[key], key=lambda k: (k == ".complete", k)):
                leaf = partial/name
                if not leaf.parent.exists():
                    stop("install", "mkdir", leaf.parent, self.base)
                stop("install", "replace", leaf, self.base)
                self.assertEqual(u.record(leaf), target[key][name])
            stop("install", "rename", dest, self.base)

        for action, before, after in (("install", self.base, target), ("revert", target, self.base),
                                      ("install", self.base, target), ("repair", None, target)):
            if action == "repair":
                selector.unlink()
            stop(action, "copyfileobj", selector.parent/u.SCRATCH, before)
            stop(action, "replace", selector, after)
            u.main(argv(action))  # Idempotent after the rename, before its directory flush.
            self.assertEqual(u.current(self.flash, self.data), after)

        for root, key in zip(old, ("boot", "runtime")):
            directories = [p for p in root.rglob("*") if p.is_dir()]
            for _ in self.base[key]:
                stop("accept", "unlink", root, target)
            for _ in [root, *directories]:
                stop("accept", "rmdir", root, target)
            self.assertFalse(root.exists())
        u.main(argv("accept"))

        # After retirement no other OS can be selected. Restore only this
        # exact signed variant and prove a partial selector is never exposed.
        selector.unlink()
        (runtime/u.SYSTEM).write_bytes(b"broken")
        (boot/"KERNEL").unlink()
        (boot/".complete").unlink()
        for root, name in ((runtime, u.SYSTEM), (boot, "KERNEL"), (boot, ".complete")):
            stop("restore", "copyfileobj", root/u.SCRATCH, None)
            if root == runtime:
                self.assertEqual((root/name).read_bytes(), b"broken")
            else:
                self.assertFalse((root/name).exists())
            stop("restore", "replace", root/name, None)
        stop("restore", "copyfileobj", selector.parent/u.SCRATCH, None)
        self.assertEqual(u.validate(boot, runtime), target)
        stop("restore", "replace", selector, target)
        u.main(argv("restore"))
        self.assertEqual(u.current(self.flash, self.data), target)
        for root in (self.flash, self.data):
            self.assertFalse(list(root.rglob(u.SCRATCH)))
            self.assertFalse(list(root.rglob("*.installing")))
        print(f"{cuts} interrupted CLI workers: install, revert, repair, accept, restore")


if __name__ == "__main__":
    unittest.main()
