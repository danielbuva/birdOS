#!/usr/bin/env python3
"""bird-update.py's device half on a mounted, read-only FAT volume in a Linux VM.

The handheld runs from BIRD while the update writes it, so this mounts the
volume read-only with the running release's binds on top, as birdOS does.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
IMAGE = "bird-source:2025.02.21"


def outside():
    if not shutil.which("docker") or subprocess.run(["docker", "run", "--rm", IMAGE, "true"],
                                                     capture_output=True).returncode:
        print("SKIP: needs Docker with the local", IMAGE, "image")
        return 77
    return subprocess.run(["docker", "run", "--rm", "--privileged", "--user", "0", "--network", "none", "-e", "IN_VM=1",
                           "-v", f"{ROOT}:/birdos:ro", IMAGE, "python3", "-B",
                           "/birdos/kernel/rocknix/tests/test-bird-update.py"]).returncode


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def fat16(path, sectors=1 << 16):
    """An empty 32 MiB volume with 1 KiB clusters."""
    fat = 128
    boot = bytearray(512)
    boot[:62] = struct.pack("<3s8sHBHBHHBHHHIIBBBI11s8s", b"\xeb\x3c\x90", b"BIRDTEST", 512, 2, 1, 2, 512, 0,
                            0xf8, fat, 32, 2, 0, sectors, 0x80, 0, 0x29, 1, b"BIRD       ", b"FAT16   ")
    boot[510:] = b"\x55\xaa"
    with path.open("wb") as f:
        f.truncate(sectors*512)
        f.write(boot)
        for i in range(2):
            f.seek((1 + i*fat)*512)
            f.write(b"\xf8\xff\xff\xff")


def inside():
    sys.path[:0] = [str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
    import offline as u
    fixtures = importlib.import_module("test-offline")
    spec = importlib.util.spec_from_file_location("bird_update", ROOT/"bird-update.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    work = Path("/tmp/work")
    work.mkdir()
    key, public = work/"key", work/"key.pub"
    run("openssl", "genrsa", "-out", key, "3072", stderr=subprocess.DEVNULL)
    run("openssl", "pkey", "-in", key, "-pubout", "-out", public)
    # Random bytes stand in for the two supported loaders. The card holds the
    # second, for which the build it runs was not signed.
    disk, loaders = work/"disk", [os.urandom(n) for n in u.LOADERS.values()]
    disk.write_bytes(bytes(8192)+loaders[1])
    clock = work/"clock"
    clock.write_bytes(bytes(4096))
    digests = {hashlib.sha256(x).hexdigest(): len(x) for x in loaders}
    import handheld
    handheld.card_map.look = lambda device: []  # There is no exFAT volume here.
    for number, name in ((1, "v1"), (2, "v2"), (4, "v4")):
        fixtures.fixture(work/name/"boot", work/name/"runtime", name, ["music"], kernel=os.urandom(3 << 20))
        u.LOADERS = digests if number > 1 else dict([next(iter(digests.items()))])
        u.sign_build(work/name, key, number, number-1)

    flash, data = Path("/flash"), Path("/storage/bird-data")
    flash.mkdir()
    fat16(work/"fat")
    loop = run("losetup", "-f", "--show", work/"fat", capture_output=True, text=True).stdout.strip()
    options = "noatime,shortname=mixed,iocharset=iso8859-1,errors=remount-ro"
    run("mount", "-t", "vfat", "-o", options, loop, flash)
    try:
        boot, runtime = u.paths(flash, data, "v1")
        shutil.copytree(work/"v1/boot", boot)
        shutil.copytree(work/"v1/runtime", runtime)
        for name in u.BUILD_MEMBERS:
            shutil.copyfile(work/"v1"/name, data/"Bird/runtime"/f"v1.{name}")
        fixtures.put(flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())
        (flash/"bird").mkdir()
        fixtures.put(data, "Bird/layout", b"bird-layout-v1-A\n")
        fixtures.put(data, u.STORAGE, bytes(1080)+b"\x53\xef")
        os.truncate(data/u.STORAGE, 256 << 20)
        run("umount", flash)
        run("mount", "-t", "vfat", "-o", "ro,"+options, loop, flash)
        run("mount", "--bind", boot/"bird", flash/"bird")

        power = work/"power"
        fixtures.put(power, "capacity", b"70\n")

        def act(action, running, bundle="v2", tries=False):
            (work/"cmdline").write_text(f"quiet bird_release={running} panic=5\n")
            incoming = data/"Bird/incoming/update"
            if action.startswith("install"):
                shutil.rmtree(incoming, ignore_errors=True)
                shutil.copytree(work/bundle, incoming)
            # A child, because the real command also gets its own namespace.
            read, write = os.pipe()
            if not (pid := os.fork()):
                os.dup2(write, 1)
                if tries:  # A loader with the fallback, and a file for the clock chip's words.
                    u.FALLBACK_LOADERS, u.Word.__init__.__defaults__ = digests.keys(), (str(clock),)
                    u.Word.AT = 0
                try:
                    tool.device(action, public, incoming, disk=disk, cmdline=work/"cmdline", power=power)
                    sys.stdout.flush()
                    os._exit(0)
                except (OSError, ValueError) as error:
                    print(error, flush=True)
                    os._exit(1)
            os.close(write)
            out = os.fdopen(read).read()
            code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
            mounts = [line.split() for line in Path("/proc/mounts").read_text().splitlines() if line.startswith(loop)]
            assert len(mounts) == 2 and all(m[3].startswith("ro,") for m in mounts), mounts
            # A clean volume, although birdOS never unmounted it.
            assert Path(loop).open("rb").read(512)[37] & 1 == 0, "volume left dirty"
            try:
                (flash/"probe").write_text("x")
                raise AssertionError("BIRD stayed writable")
            except OSError:
                pass
            return code, json.loads(out) if code == 0 else out

        code, out = act("install", "v1")
        assert code == 0 and out["action"] == "installed" and out["kernel_extents"] == 1, out
        assert u.selected(flash/u.SELECTOR) == "v2" and not (data/"Bird/incoming/update").exists()
        assert (flash/"bird/supervisor.sh").read_text().count("v1"), "the running release changed"
        code, out = act("accept", "v1")
        assert code == 1 and "restart into the new build" in out, out
        code, out = act("revert", "v2")
        assert code == 0 and out["release"] == "v1" and u.selected(flash/u.SELECTOR) == "v1", out
        code, out = act("install", "v1")
        assert code == 0 and u.selected(flash/u.SELECTOR) == "v2", out
        fixtures.put(power, "capacity", b"19\n")
        code, out = act("accept", "v2")
        assert code == 1 and "battery" in out, out
        fixtures.put(power, "capacity", b"20\n")
        # After a restart the binds come from the new release.
        run("umount", flash/"bird")
        run("mount", "--bind", flash/"bird-releases/v2/bird", flash/"bird")
        code, out = act("accept", "v2")
        assert code == 0 and u.stored_builds(data) == ["v2"], out
        assert [p.name for p in (flash/"bird-releases").iterdir()] == ["v2"]
        # Build 4 follows 3. Over USB it may come right after 2, and this loader gives it one try.
        code, out = act("install", "v2", "v4")
        assert code == 1 and "build skipped" in out, out
        code, out = act("install-skipping", "v2", "v4", tries=True)
        assert code == 0 and (out["release"], out["previous"], out["kernel_extents"]) == ("v4", "v2", 1), out
        assert [u.selected(flash/name) for name in (u.SELECTOR, u.SECOND)] == ["v2", "v4"]
        assert struct.unpack_from("<I", clock.read_bytes(), 0x11c) == (u.TRIAL_ARMED,)
        code, out = act("accept", "v2")  # It has not run yet, and accept deletes the build that isn't selected.
        assert code == 1 and "restart into the new build" in out, (out, u.stored_builds(data))
        code, out = act("revert", "v2")
        assert code == 0 and u.selected(flash/u.SELECTOR) == u.selected(flash/u.SECOND) == "v2", out
        # A damaged bundle and an unknown loader change nothing.
        (work/"v2/boot/KERNEL").write_bytes(b"rot")
        code, out = act("install", "v2")
        assert code == 1 and "altered bundle" in out, out
        disk.write_bytes(bytes(8192+475_136))
        code, out = act("revert", "v2")
        assert code == 1 and "does not hold a supported loader" in out, out
        assert u.selected(flash/u.SELECTOR) == "v2"
    finally:
        subprocess.run(["umount", "-R", flash])
        subprocess.run(["losetup", "-d", loop])
    print("ok")


if __name__ == "__main__":
    sys.exit(inside() if os.environ.get("IN_VM") else outside())
