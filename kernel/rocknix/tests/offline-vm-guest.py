"""Guest half of offline-vm.py. For the disposable initramfs only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

import offline as update


def stop_after_rename(target, stop):
    """However the updater puts a file in its place: an exchange on FAT."""
    def hook(call):
        def renamed(src, dst):
            call(src, dst)
            if dst == target:
                stop()
        return renamed
    os.replace, update.exchange = hook(os.replace), hook(update.exchange)


def run(action):
    flash, data, bundle, public = map(Path, ("/flash", "/data", "/edge", "/public"))
    update.PAIRINGS = {tuple(pair) for pair in json.loads(Path("/pins").read_bytes())}
    def remount(fs, device, directory, mode):
        subprocess.run(["mount", "-t", fs, "-o", "remount," + mode, device, directory], check=True)

    def canaries():
        update.require((data/"Saves/GB/Test.gb/Test.sav").read_bytes() == b"game state", "lost save")
        update.require((data/"Books/my notes.txt").read_bytes() == b"user-owned", "lost unknown file")
        with (data/update.STORAGE).open("rb") as f:
            f.seek(1082)
            update.require(f.read(8) == b"settings", "lost settings")

    def seed():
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
    if action == "seed-build" or "build-" in action:
        run_build(action, flash, data, bundle, public, seed, canaries)
        canaries()
        return

    meta = update.verify(bundle, public)
    args = flash, data, bundle, public
    release = meta["target"]["release"]
    boot, runtime = update.paths(flash, data, release)
    if action != "seed":
        canaries()
    if action == "seed":
        seed()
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
            stop_after_rename(runtime/update.SYSTEM if action == "restore" else flash/update.SELECTOR,
                              lambda: checkpoint(action))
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


def run_build(action, flash, data, bundle, public, seed, canaries):
    target = update.verify_build(bundle, public)
    if action == "seed-build":
        seed()
        update.require(update.installed_build(flash, data, public)["release"] == "v1", "invalid seed")
        return

    canaries()
    cutting = action.startswith("cut-")
    step = action.removeprefix("cut-").removeprefix("recover-").removeprefix("build-")
    operation, label = step.split("-", 1)
    counts = {}

    def checkpoint(boundary):
        counts[boundary] = counts.get(boundary, 0) + 1
        if boundary in ("file", "cleanup", "publish"):
            boundary += f"-{counts[boundary]}"
        if boundary == label:
            print("CUT", action, flush=True)
            time.sleep(90)
            raise RuntimeError("VM was not stopped")

    if cutting and operation != "install":
        update.install_build(flash, data, bundle, public)
    if cutting and operation == "repair":
        # A deliberately broken input cannot become bootable until repair.
        # Keep the other signed tree intact and require stop-and-repair until
        # the original accepted build and selector verify again.
        boot, runtime = update.paths(flash, data, target["release"])
        for path in (runtime/update.SYSTEM, boot/"KERNEL", flash/update.SELECTOR,
                     *update.described(data, target["release"])):
            path.unlink()
        update.sync_volume(flash)
        update.sync_volume(data)
    if not cutting:
        try:
            active = update.installed_build(flash, data, public)
        except (OSError, ValueError):
            update.require(operation == "repair", "healthy cut lost its verified selector")
            update.require(update.installed_build(flash, data, public, "v1")["release"] == "v1",
                           "repair damaged prior build")
            print("ACTIVE stop-and-repair", flush=True)
        else:
            allowed = {"install": ("v1", "v2"), "accept": ("v2",),
                       "revert": ("v1", "v2"), "repair": ("v2",)}[operation]
            update.require(active["release"] in allowed, "unexpected selected build")
            print("ACTIVE", active["release"], flush=True)

    # Use the original command flow, with test-only callbacks around
    # whole-system cuts. The reboot runs the same operation through the CLI.
    args = [f"build-{operation}", str(flash), str(data)]
    if operation in ("install", "repair"):
        args.append(str(bundle))
    args.append(str(public))
    if not cutting:
        update.main(args)
        update.main(args)
        end = "v1" if operation == "revert" else "v2"
        update.require(update.installed_build(flash, data, public)["release"] == end,
                       "retry did not select the complete expected build")
        if operation == "accept":
            update.require(update.stored_builds(data) == ["v2"], "retirement incomplete")
        return
    if operation == "install":
        update.install_build(flash, data, bundle, public, checkpoint=checkpoint)
    elif operation == "accept":
        update.accept_build(flash, data, public, checkpoint=checkpoint)
    elif operation == "revert":
        stop_after_rename(flash/update.SELECTOR, lambda: checkpoint("rename"))
        update.revert_build(flash, data, public)
        checkpoint("complete")
    elif operation == "repair":
        publish = update.publish
        def after_publish(*parts):
            result = publish(*parts)
            checkpoint("publish")
            return result
        update.publish = after_publish
        update.repair_build(flash, data, bundle, public)
    raise RuntimeError("missed interruption")


if __name__ == "__main__":
    cmd = Path("/proc/cmdline").read_text().split()
    run(next(s.removeprefix("bird_test=") for s in cmd if s.startswith("bird_test=")))
