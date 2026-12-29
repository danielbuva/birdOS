#!/usr/bin/env python3
"""Games on a card in the second slot (docs/SECOND_CARD.md).

The card is only ever read. Its game folders keep their names and places: each
one appears below the birdOS folder of its system, for example roms/sfc as
/storage/roms/SNES/.sd2/sfc, so a launch needs no second set of rules.

  settle   attach or detach what changed, then renew the menu's list
  attach   attach only (a launch that comes before settle)

The backup app writes the same card through a mount of its own. These stay
read-only meanwhile, so neither has to wait for the other.

Nothing here runs without a card: bird-dev starts it when the kernel reports
one. A pulled card has no blocks left, so detaching never waits for it.
"""
import ctypes
import errno
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import sys

HOST = "4022000.mmc"            # the second slot, always at this address
MS_RDONLY, MS_NOSUID, MS_NODEV, MS_NOEXEC, MS_NOATIME, MS_BIND = 1, 2, 4, 8, 1024, 4096
MS_REMOUNT, MNT_DETACH = 32, 2
FLAGS = MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC | MS_NOATIME
# noload: an ext4 journal is not replayed, which would write the card.
FILESYSTEMS = (("exfat", ""), ("vfat", "utf8=1,tz=UTC"), ("ext4", "noload"))
MARK = ".sd2"


class Kernel:
    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)

    def _done(self, result):
        if result:
            number = ctypes.get_errno()
            raise OSError(number, os.strerror(number))

    def mount(self, source, target, kind=None, flags=FLAGS, options=""):
        self._done(self.libc.mount(os.fsencode(source), os.fsencode(target), (kind or "").encode(),
                                   ctypes.c_ulong(flags), options.encode()))

    def attach(self, source, target, kind, options):
        try:
            self.mount(source, target, kind, FLAGS, options)
        except OSError as error:
            if error.errno != errno.EBUSY:
                raise
            # The backup app is writing it: only this mount is read-only.
            self.mount(source, target, kind, FLAGS & ~MS_RDONLY, options)
            self.mount("none", target, flags=FLAGS | MS_REMOUNT | MS_BIND)

    def show(self, folder, target):
        self.mount(folder, target, flags=MS_BIND)
        self.mount("none", target, flags=FLAGS | MS_REMOUNT | MS_BIND)

    def detach(self, target):
        self._done(self.libc.umount2(os.fsencode(target), MNT_DETACH))

    def mounts(self):
        """Mounted folders in order, with the kernel's \\040 spelling undone."""
        lines = Path("/proc/self/mounts").read_bytes().split(b"\n")
        return [os.fsdecode(line.split()[1].decode("unicode_escape").encode("latin-1")) for line in lines if line]


class Slot:
    def __init__(self, kernel=None, run=Path("/run/bird"), data=Path("/storage/bird-data"), app=Path("/storage"),
                 block=Path("/sys/class/block"), index=None):
        self.kernel, self.data, self.app, self.block = kernel or Kernel(), data, app, block
        self.top, self.state = run/"second", run/"second-card.json"
        self.lock = run/"second-card.lock"
        self.said = run/"second-card.txt"
        self._index = index

    @property
    def index(self):
        if self._index is None:
            path = Path(__file__).resolve().parent/"bird-library-index.py"
            spec = importlib.util.spec_from_file_location("bird_library_index", path)
            self._index = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = self._index
            spec.loader.exec_module(self._index)
        return self._index

    def disk(self):
        """(name, which insertion this is) or None. A card that was out and in
        again is a new disk to the kernel, and its old mounts are dead."""
        for path in sorted(self.block.glob("mmcblk*")):
            if HOST in path.resolve().parts and path.name[6:].isdigit():
                try:
                    return path.name, (path/"diskseq").read_text().strip()
                except OSError:
                    return None
        return None

    def partitions(self, name):
        parts = [p for p in self.block.glob(name + "p*") if (p/"partition").exists()]
        return [p.name for p in sorted(parts, key=lambda p: int(p.name[len(name) + 1:]))] or [name]

    def known(self):
        try:
            return json.loads(self.state.read_text())
        except (OSError, ValueError):
            return None

    def write(self, value):
        temporary = self.state.with_suffix(".new")
        temporary.write_text(json.dumps(value))      # a name need not be UTF-8
        os.replace(temporary, self.state)

    def say(self, state):
        """For the row in Settings > System > Storage. The index writes the rest."""
        temporary = self.said.with_suffix(".new")
        temporary.write_text(state + "\n")
        os.replace(temporary, self.said)

    def detach(self):
        for target in reversed(self.kernel.mounts()):
            if target.startswith(f"{self.top}/") or os.path.basename(target) == MARK:
                try:
                    self.kernel.detach(target)
                except OSError as error:
                    print(f"second card: {target}: {error}")
        self.state.unlink(missing_ok=True)

    def attach(self):
        """What the state file will say. Every failure leaves the rest usable."""
        name, seq = self.disk()
        try:
            card = (self.block/name/"device/cid").read_text().strip()
        except OSError:
            card = seq
        libraries, tops, readable, damaged = [], [], 0, False
        parts = self.partitions(name)
        for number, part in enumerate(parts):
            place = self.top/f"card{number}"
            place.mkdir(parents=True, exist_ok=True)
            for kind, options in FILESYSTEMS:
                try:
                    self.kernel.attach(f"/dev/{part}", place, kind, options)
                    break
                except OSError:
                    continue
            else:
                continue
            readable += 1
            try:
                found = self.index.find_libraries(place)
            except OSError as error:
                print(f"second card: {part}: {error}")
                found, damaged = [], True
            if found:
                libraries += found
                tops.append(str(place))
            else:
                self.kernel.detach(place)
        folders = {}
        for item in libraries:
            folders.setdefault((item.root, item.directory), []).append(item)
        roots = []
        for (root, directory), items in sorted(folders.items()):
            view = self.top/"view"/root/directory
            view.mkdir(parents=True, exist_ok=True)
            for old in view.iterdir():
                old.unlink()
            shown = []
            for item in items:
                label, n = item.label, 1
                while os.path.lexists(view/label):
                    n += 1
                    label = f"{item.label}-{n}"
                (view/label).symlink_to(item.path)
                shown.append([root, directory, label, str(item.path), item.extensions and list(item.extensions)])
            try:
                # Kept when the card is out, so putting it back writes nothing.
                (self.data/root/directory/MARK).mkdir(parents=True, exist_ok=True)
                self.kernel.show(view, self.app/("roms" if root == "ROMS" else "media")/directory/MARK)
            except OSError as error:
                print(f"second card: {root}/{directory}: {error}")
                continue
            roots += shown
        self.write({"seq": seq, "parts": parts, "id": card, "readable": bool(readable), "roots": roots,
                    "tops": tops})
        if not roots:
            self.say("damaged" if damaged else "empty" if readable else "format")
        print(f"second card: {name} readable={readable} folders={len(roots)}")

    def settle(self):
        disk, known = self.disk(), self.known()
        # The kernel shows a disk a moment before its partitions. Whoever looks
        # in between finds nothing to read, and then has to look again.
        if not (disk and known and known["seq"] == disk[1] and known["parts"] == self.partitions(disk[0])):
            self.say("reading" if disk else "none")
            self.detach()
            if disk:
                self.attach()


# While a game runs only this shell waits, not Python. The service is idle work.
RENEW = """while set -- /run/bird/content-runner-*.state; [ -e "$1" ]; do sleep 5; done
[ ! -e /storage/bird-data/Bird/dev/no-library-index ] || exit 0
exec python3 -B "$0" --wait --pause-while '/run/bird/content-runner-*.state' /storage/bird-data"""


def main(argv):
    if argv not in (["settle"], ["attach"]):
        print(__doc__)
        return 2
    slot = Slot()
    slot.state.parent.mkdir(exist_ok=True)
    with open(slot.lock, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        slot.settle()
    if argv == ["settle"]:
        sys.stdout.flush()
        os.execvp("busybox", ["busybox", "sh", "-c", RENEW, str(Path(__file__).resolve().parent/"bird-library-index.py")])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
