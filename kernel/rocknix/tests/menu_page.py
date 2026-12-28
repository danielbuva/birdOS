"""The menu's side of a page that a program fills (launcher/bird-page.h), for tests:
starts the program, reads the page it writes and sends presses. Runs on a root of its
own, with everything of this computer in it but /run and /storage."""
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

PAGE = Path("/run/bird/page")
MENU, PROGRAM = "\0bird-menu-level", "\0bird-page-"  # and the page's name
HEADING, MUTED, CHANGES, SMALL, SELECT = 1, 2, 4, 8, 16


def own_root():
    """Starts this script again on such a root, or skips it. Returns inside."""
    if os.environ.get("BIRD_PAGE_ROOT"):
        root = Path(os.environ["BIRD_PAGE_ROOT"])
        for name in sorted(os.listdir("/")):
            at = Path("/", name)
            if name in ("run", "storage") or at.is_symlink() and at.exists() is False:
                continue
            if at.is_symlink():
                os.symlink(os.readlink(at), root/name)
            elif at.is_dir():
                (root/name).mkdir()
                subprocess.run(["mount", "--rbind", at, root/name], check=True)
        for name in ("run/bird", "storage/bird-data/Bird/state", "storage/roms"):
            (root/name).mkdir(parents=True)
        here = os.getcwd()
        os.chroot(root)
        os.chdir(here)
        subprocess.run("ip link set lo up", shell=True, capture_output=True)
        return
    for way in (["unshare", "-mn", "--propagation", "private"], ["unshare", "-rmn", "--propagation", "private"]):
        if shutil.which("unshare") and not subprocess.run([*way, "true"], capture_output=True).returncode:
            break
    else:
        print("SKIP: needs Linux and a mount namespace")
        sys.exit(77)
    # A folder that is gone again with its mount; made outside the ones that are bound.
    os.execvpe(way[0], [*way, "sh", "-c", 'mount -t tmpfs tmpfs /mnt && export BIRD_PAGE_ROOT=/mnt/r && '
                        'mkdir /mnt/r && exec "$@"', "sh", sys.executable, *sys.argv], os.environ)


class Page:
    """One program with its page open."""

    def __init__(self, command, env=None):
        PAGE.unlink(missing_ok=True)
        self.menu = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.menu.bind(MENU)
        self.program = subprocess.Popen([str(c) for c in command], env={**os.environ, **(env or {})})
        self.wait(lambda p: True)
        self.socket = PROGRAM + self.read()["name"]

    def told(self, seconds=0.25):
        """True when the program said "Page" within that time; then it has been read."""
        self.menu.settimeout(seconds or 0.001)
        try:
            while self.menu.recv(64) != b"Page":
                pass
            return True
        except TimeoutError:
            return False

    def wait(self, wanted, seconds=8):
        """Until wanted(page) holds."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if PAGE.exists():
                try:
                    if wanted(self.read()):
                        return self
                except (StopIteration, IndexError):
                    pass
            if self.program.poll() is not None and not PAGE.exists():
                break
            self.told(0.1)
        raise AssertionError(f"not on the page: {self.read() if PAGE.exists() else 'no page'}, "
                             f"program {self.program.poll()}")

    def read(self):
        field = iter(PAGE.read_bytes().split(b"\0"))
        text = lambda: next(field).decode("latin-1")  # noqa: E731
        page = {"name": text(), "flags": text(), "note": text(), "rows": []}
        while True:
            head = text()
            if not head:
                break
            row = {"flags": ord(head[0]) - 64, "bars": ord(head[1]) - 48, "id": head[2:],
                   "text": text(), "label": text(), "a": text(), "x": text(), "note": text()}
            assert row["text"].startswith(row["label"]), row
            row["value"] = row["text"][len(row["label"]):].strip()
            page["rows"].append(row)
        return page

    def labels(self):
        return [r["label"] for r in self.read()["rows"]]

    def row(self, label):
        return next(r for r in self.read()["rows"] if r["label"] == label)

    def press(self, key, label=None, settle=0.25):
        """A, X, B, < or > on that row, as the menu says it."""
        if label:
            self.wait(lambda page: any(r["label"] == label for r in page["rows"]))
        said = key + (self.row(label)["id"] if label else "")
        self.told(0)
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(said.encode(), self.socket)
        self.told(settle)
        return self

    def leave(self, seconds=8):
        """The menu left the page. The program's end."""
        if self.program.poll() is None:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                try:
                    s.sendto(b"Q", self.socket)
                except OSError:
                    pass
        return self.close(seconds)

    def close(self, seconds=8):
        try:
            return self.program.wait(seconds)
        finally:
            if self.program.poll() is None:
                self.program.kill()
                self.program.wait()
            self.menu.close()
