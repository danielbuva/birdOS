#!/usr/bin/env python3
"""Update a running handheld over the developer link with a signed one-build bundle.

bird-update.py install BUNDLE PUBLIC_KEY   send, verify and select a build
bird-update.py revert PUBLIC_KEY           before accept: select the old build
bird-update.py accept PUBLIC_KEY           running the new build: delete the old

Set BIRD_USB_SLOT for the unit. Restart after install or revert. All decisions
and writes are offline.py's (docs/ONE_BUILD_UPDATE.md). This adds only the
transport and a short writable window on BIRD, which is read-only while birdOS
runs.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PARTS = ("offline.py", "components.py", "layout.py")
SMALL = 411_977  # Every loader before the safe-mode one.


def loader_of(disk, loaders, safe):
    """The admitted loader whose exact bytes sit at 8 KiB."""
    with open(disk, "rb") as f:
        f.seek(8192)
        raw = f.read(474_169)
    for digest in (hashlib.sha256(raw).hexdigest(), hashlib.sha256(raw[:SMALL]).hexdigest()):
        if digest in loaders:
            return digest
    raise ValueError("this card's loader is not admitted for updates")


def extents(path):
    """FAT runs of a file. The loader reads one run fastest."""
    import array
    import fcntl
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        word = array.array("i", [0])
        fcntl.ioctl(f, 2, word)  # FIGETBSZ
        block, last, runs = word[0], None, 0
        for i in range((size + block - 1)//block):
            word[0] = i
            fcntl.ioctl(f, 1, word)  # FIBMAP
            runs += last is None or word[0] != last + 1
            last = word[0]
    return runs


class Writable:
    """BIRD, writable at a private path. /flash and its binds stay read-only."""
    RDONLY, NOATIME, REMOUNT, BIND, REC, PRIVATE = 1, 1024, 32, 4096, 16384, 1 << 18

    def __init__(self, flash, at):
        import ctypes
        self.flash, self.at = flash, at
        self.libc = ctypes.CDLL(None, use_errno=True)

    def call(self, name, *args):
        import ctypes
        if getattr(self.libc, name)(*args) != 0:
            code = ctypes.get_errno()
            raise OSError(code, f"{name}: {os.strerror(code)}")

    def mount(self, source, target, flags):
        self.call("mount", *(os.fsencode(x) if x else None for x in (source, target)), None, flags, None)

    def __enter__(self):
        self.call("unshare", 0x20000)  # CLONE_NEWNS
        self.mount(None, "/", self.REC | self.PRIVATE)
        self.at.mkdir(parents=True, exist_ok=True)
        # Not recursive, so this shows BIRD without the running release's binds.
        self.mount(self.flash, self.at, self.BIND)
        self.mount(None, self.at, self.REMOUNT | self.NOATIME)
        return self.at

    def __exit__(self, *error):
        os.sync()
        self.mount(None, self.at, self.REMOUNT | self.NOATIME | self.RDONLY)
        self.call("umount2", os.fsencode(self.at), 0)


def device(action, public, incoming, flash=Path("/flash"), data=Path("/storage/bird-data"),
           disk="/dev/mmcblk0", cmdline=Path("/proc/cmdline"), power=Path("/sys/class/power_supply/battery")):
    import offline as u
    u.CONTRACT["bootloader"] = loader_of(disk, u.BUILD_LOADERS, u.SAFE_LOADER)
    u.require(int((power/"capacity").read_text()) >= 20, "battery below 20%")
    running, = [w.split("=", 1)[1] for w in cmdline.read_text().split() if w.startswith("bird_release=")]
    if action == "accept":
        # The selector may already name a build that never ran.
        u.require(u.selected(flash/u.SELECTOR) == running, "restart into the new build before accepting it")
    with Writable(flash, Path("/run/bird-update/flash")) as bird:
        if action == "install":
            result = u.install_build(bird, data, incoming, public)
        else:
            result = {"accept": u.accept_build, "revert": u.revert_build}[action](bird, data, public)
        kernel = u.paths(bird, data, result["release"])[0]/"KERNEL"
        result["kernel_extents"] = extents(kernel)
    result["running"] = running
    if action == "install":
        shutil.rmtree(incoming)
    print(u.encode(result).decode())


def host(action, *args):
    usb = str(ROOT/"bird-usb.sh")
    public = Path(args[-1])
    work, incoming = "/run/bird-update", "/storage/bird-data/Bird/incoming/update"

    def ssh(command, **kwargs):
        subprocess.run([usb, "ssh", command], check=True, **kwargs)

    def send(folder, names, into):
        tar = subprocess.Popen(["tar", "--format", "ustar", "-cf", "-", "-C", folder, *names], stdout=subprocess.PIPE,
                               env=dict(os.environ, COPYFILE_DISABLE="1"))
        ssh(f"rm -rf {into} && mkdir -p {into} && tar -xf - -C {into}", stdin=tar.stdout)
        if tar.wait():
            raise SystemExit("could not read the files to send")

    send(ROOT/"kernel/rocknix/provision", PARTS, work+"/tool")
    ssh(f"cat >{work}/tool/bird-update.py", stdin=Path(__file__).open("rb"))
    ssh(f"cat >{work}/tool/key.pub", stdin=public.open("rb"))
    if action == "install":
        send(args[0], sorted(p.name for p in Path(args[0]).iterdir()), incoming)
    ssh(f"python3 -B {work}/tool/bird-update.py --device {action} {work}/tool/key.pub {incoming}; "
        f"code=$?; rm -rf {work}/tool; exit $code", stdin=subprocess.DEVNULL)


def main(argv):
    if argv[:1] == ["--device"] and len(argv) == 4:
        try:
            device(argv[1], Path(argv[2]), Path(argv[3]))
        except (OSError, ValueError, KeyError, EOFError) as error:
            sys.exit(f"bird-update: {argv[1]} stopped: {error}")
    elif len(argv) == {"install": 3, "revert": 2, "accept": 2}.get(argv[0] if argv else ""):
        try:
            host(*argv)
        except subprocess.CalledProcessError as error:
            sys.exit(error.returncode)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
