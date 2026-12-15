"""Guest half of offline-vm.py. For the disposable initramfs only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

import offline as update


def run(action):
    flash, data, bundle, public = map(Path, ("/flash", "/data", "/edge", "/public"))
    update.PAIRINGS = {tuple(pair) for pair in json.loads(Path("/pins").read_bytes())}
    meta = update.verify(bundle, public)
    args = flash, data, bundle, public
    release = meta["target"]["release"]
    boot, runtime = update.paths(flash, data, release)

    def remount(fs, device, directory, mode):
        subprocess.run(["mount", "-t", fs, "-o", "remount," + mode, device, directory], check=True)

    def canaries():
        update.require((data/"Saves/GB/Test.gb/Test.sav").read_bytes() == b"game state", "lost save")
        update.require((data/"Books/my notes.txt").read_bytes() == b"user-owned", "lost unknown file")
        with (data/update.STORAGE).open("rb") as f:
            f.seek(1082)
            update.require(f.read(8) == b"settings", "lost settings")

    if action != "seed":
        canaries()
    if action == "seed":
        for name, dest in (("flash", flash), ("data", data)):
            for entry in (Path("/base")/name).rglob("*"):
                if entry.is_file():
                    path = dest/entry.relative_to(Path("/base")/name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(entry, path)
        with (data/update.STORAGE).open("xb") as f:
            f.truncate(256 << 20)
            f.seek(1080)
            f.write(b"\x53\xefsettings")
        update.require(update.current(flash, data) == meta["base"], "unexpected seed")
    elif action == "readonly":
        for fs, device, directory in (("vfat", "/dev/vda", flash), ("exfat", "/dev/vdb", data)):
            remount(fs, device, directory, "ro")
            try:
                update.preflight(*args)
            except ValueError as error:
                update.require("read-only" in str(error), str(error))
            else:
                raise RuntimeError("read-only media passed preflight")
            remount(fs, device, directory, "rw")
        update.require(update.current(flash, data) == meta["base"], "changed read-only fixture")
    elif action.startswith("recover-"):
        cut = action.removeprefix("recover-")
        if cut not in ("cleanup", "restore"):
            prior = update.paths(flash, data, meta["base"]["release"])
            update.require(update.validate(*prior) == meta["base"], "changed previous release")
        if cut == "repair":
            update.repair(*args, release)
        if cut == "restore":
            update.restore(*args, release)
        active = update.current(flash, data)
        expected = (meta["base"], meta["target"]) if cut in ("rename", "revert") else (
            meta["target"] if cut in ("activated", "cleanup", "repair", "restore") else meta["base"],)
        update.require(active in expected, "unexpected active release")
        print("ACTIVE", active["release"], flush=True)
        if cut == "activated":
            remount("exfat", "/dev/vdb", data, "ro")
            try:
                update.install(*args, accept=True)
            except ValueError as error:
                update.require("read-only" in str(error), str(error))
            else:
                raise RuntimeError("accepted with read-only DATA")
            remount("exfat", "/dev/vdb", data, "rw")
            update.require(update.validate(*prior) == meta["base"], "lost rollback after failed acceptance")
        update.install(*args)
        update.install(*args)
        update.install(*args, accept=True)
        update.install(*args, accept=True)
        update.require(update.current(flash, data) == meta["target"], "activation failed")
        update.require(not any(p.exists() for p in update.paths(flash, data, meta["base"]["release"])),
                       "incomplete retirement")
    else:
        def checkpoint(step):
            if step == action:
                # The host kills the whole emulator, not just the updater.
                print("CUT", step, flush=True)
                time.sleep(90)
                raise RuntimeError("VM was not stopped")

        if action in ("cleanup", "revert", "repair", "restore"):
            update.install(*args)
        if action in ("rename", "revert", "repair", "restore"):
            replace = os.replace

            def stop_after_rename(src, dst):
                replace(src, dst)
                if dst == (runtime/update.SYSTEM if action == "restore" else flash/update.SELECTOR):
                    checkpoint(action)
            os.replace = stop_after_rename
        if action == "revert":
            update.revert(*args)
        elif action == "repair":
            (flash/update.SELECTOR).unlink()
            update.sync_volume(flash)
            update.repair(*args, release)
        elif action == "restore":
            update.install(*args, accept=True)
            (runtime/update.SYSTEM).write_bytes(b"damaged")
            update.sync_volume(data)
            update.restore(*args, release)
        else:
            update.install(*args, accept=action == "cleanup", checkpoint=checkpoint)
        raise RuntimeError("missed interruption")

    canaries()


if __name__ == "__main__":
    cmd = Path("/proc/cmdline").read_text().split()
    run(next(s.removeprefix("bird_test=") for s in cmd if s.startswith("bird_test=")))
