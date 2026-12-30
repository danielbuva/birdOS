#!/usr/bin/env python3
"""Run a kit app on a computer: press buttons, take pictures of its screen.

  try_app.py ./demo down down a wait:300 shot:keyboard.png b
  try_app.py --under qemu-aarch64-static ./demo shot:first.png

Words are buttons (up down left right a b x y l1 r1 l2 r2 l3 r3 select start menu,
stick-up ...), hold:BUTTON:MS, wait:MS, shot:FILE.
Exits with the app's status, or 124 when it is still running at the end and was
asked to leave. Colours in the picture are the panel's.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import weakref
import zlib

# KIT_W and KIT_H: another handheld's screen, for an app built with its contract.
W, H = int(os.environ.get("KIT_W", 720)), int(os.environ.get("KIT_H", 480))
KEYS = dict(up=544, down=545, left=546, right=547, a=305, b=304, x=308, y=307, l1=310, r1=311,
            l2=312, r2=313, select=314, start=315, menu=316, l3=317, r3=318)
STICKS = {"stick-left": (0, -1), "stick-right": (0, 1), "stick-up": (1, -1), "stick-down": (1, 1),
          "stick2-left": (3, -1), "stick2-right": (3, 1), "stick2-up": (4, -1), "stick2-down": (4, 1)}


def png(path, pixels):
    rows = bytearray()
    for y in range(H):
        row = pixels[y * W * 4:(y + 1) * W * 4]
        rgb = bytearray(W * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
        rows += b"\0" + rgb
    chunk = lambda kind, data: (struct.pack(">I", len(data)) + kind + data +
                                struct.pack(">I", zlib.crc32(kind + data)))
    pathlib.Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
        chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b""))


# System calls that wait for something, and which argument is the time limit: in
# milliseconds (poll, epoll), or a place in memory that is 0 without one. x86-64, then arm64.
NONE, MS, PLACE = range(3)
WAITS = {
    "x86_64": {0: (NONE,), 7: (MS, 2), 34: (NONE,), 61: (NONE,), 130: (NONE,), 202: (PLACE, 3), 232: (MS, 3),
               247: (NONE,), 270: (PLACE, 4), 271: (PLACE, 2), 281: (MS, 3)},
    "aarch64": {63: (NONE,), 95: (NONE,), 260: (NONE,), 133: (NONE,), 98: (PLACE, 3), 22: (MS, 3),
                72: (PLACE, 4), 73: (PLACE, 2)},
}.get(os.uname().machine, {})
READS = {0, 63}


def waiting(pid, long):
    """How often each thread ran, by process, when every thread of this one and of what
    it started waits, for a button or for more than LONG milliseconds. None if one
    doesn't, or if that can't be said."""
    counts = {str(pid): []}
    proc = f"/proc/{pid}"
    for fd in os.listdir(proc + "/fd"):
        # A timer, an answer over a socket or a program at a pipe's other end comes by
        # itself. The first three are the test's own.
        if int(fd) > 2 and os.readlink(f"{proc}/fd/{fd}").startswith(
                ("socket:", "pipe:", "anon_inode:[timerfd]", "anon_inode:[io_uring]")):
            return None
    for task in os.listdir(proc + "/task"):
        with open(f"{proc}/task/{task}/syscall") as file:
            words = file.read().split()
        if words[0] == "running" or int(words[0]) not in WAITS:
            return None
        number = int(words[0])
        kind, *at = WAITS[number]
        limit = int(words[1 + at[0]], 16) if at else 0
        if kind == MS:
            limit &= 0xffffffff  # an int: the upper half of its register says nothing
            if limit < 1 << 31 and limit <= long:
                return None
        elif limit:
            return None
        if number in READS and os.path.basename(os.readlink(f"{proc}/fd/{int(words[1], 16)}")) != "pad":
            return None
        with open(f"{proc}/task/{task}/status") as file:
            said = file.read().splitlines()
        # One that was just woken still names the call it waited in.
        if "State:\tS (sleeping)" not in said:
            return None
        counts[str(pid)] += [line for line in said if "ctxt_switches" in line]
        with open(f"{proc}/task/{task}/children") as file:
            for child in file.read().split():
                more = waiting(child, long)
                if more is None:
                    return None
                counts.update(more)
    return counts


def let_go(pid, marker, known):
    """A detached child inherits the test folder's descriptor even after setsid.
    Compare file identities only. No other process's environment belongs to us."""
    fd, folder = marker
    if not os.path.samestat(folder, os.stat(f"/proc/{pid}/fd/{fd}")):
        return True  # The app closed the descriptor. Give it the full wait.
    for other in os.listdir("/proc"):
        if other.isdigit() and other not in known and int(other) != os.getpid():
            try:
                if os.path.samestat(folder, os.stat(f"/proc/{other}/fd/{fd}")):
                    return True
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                pass
    return False


def still(pid, marker, long):
    """Whether the program is done with everything it was given: it and what it started
    all wait, and none of them ran between two looks. Nothing on the screen or the card
    changes until the next button, or until one has waited for LONG milliseconds."""
    try:
        first = waiting(pid, long)
        return first is not None and first == waiting(pid, long) and not let_go(pid, marker, first)
    except (OSError, ValueError, IndexError):  # It is ending, or this system doesn't say.
        return False


def _finish(owner, child, resources):
    """An assertion can end a button test before it calls App.end()."""
    if owner != os.getpid():  # A forked worker doesn't own the parent's apps.
        return
    with resources:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(1)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


class App:
    """The app with a file for a panel and a pipe for its buttons."""

    def __init__(self, command, env=None, **options):
        with ExitStack() as resources:
            self._open(resources, command, env, options)
            self._release = weakref.finalize(self, _finish, os.getpid(), self.process, resources.pop_all())

    def _open(self, resources, command, env, options):
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix="bird-kit-"))
        resources.callback(shutil.rmtree, self.folder, ignore_errors=True)
        self.panel = self.folder / "panel"
        self.panel.write_bytes(bytes(W * H * 4))
        self.run = self.folder / "run"
        self.run.mkdir()
        self.light = self.folder / "light"
        self.light.write_text("900\n")
        os.mkfifo(self.folder / "pad")
        self.pad = os.open(self.folder / "pad", os.O_RDWR)
        resources.callback(os.close, self.pad)
        self.started = time.monotonic()
        self.marker = None
        if WAITS and sys.platform == "linux":
            fd = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY)
            self.marker = fd, os.fstat(fd)
            options["pass_fds"] = (*options.get("pass_fds", ()), fd)
        try:
            self.process = subprocess.Popen(command, env={
                **os.environ, "KIT_FB": str(self.panel), "KIT_PAD": str(self.folder / "pad"),
                "KIT_RUN": str(self.run), "KIT_LIGHT": str(self.light),
                "KIT_DIMMING": str(self.folder / "dimming"), **(env or {})}, **options)
        finally:
            if self.marker:
                os.close(fd)

    def send(self, kind, code, value):
        os.write(self.pad, struct.pack("<qqHHi", 0, 0, kind, code, value) +
                 struct.pack("<qqHHi", 0, 0, 0, 0, 0))

    def settle(self, seconds):
        """Give the app this long to act. Go on early only once it is done and nothing it
        waits for can end before then. No wait of its is older than the app itself."""
        if not self.marker:
            try:
                self.process.wait(seconds)
            except subprocess.TimeoutExpired:
                pass
            return
        end = time.monotonic() + seconds
        long = (end - self.started) * 1000
        while (left := end - time.monotonic()) > 0:
            if self.process.poll() is not None or still(self.process.pid, self.marker, long):
                return
            time.sleep(min(0.002, left))

    def press(self, name, held=0.0, settle=0.05):
        down, up = ((1, KEYS[name], 1), (1, KEYS[name], 0)) if name in KEYS else \
            ((3, STICKS[name][0], STICKS[name][1] * 32000), (3, STICKS[name][0], 0))
        self.send(*down)
        time.sleep(held)
        self.send(*up)
        self.settle(settle)

    def pixels(self):
        return self.panel.read_bytes()

    def shot(self, path):
        png(path, self.pixels())

    def end(self, timeout=5):
        """Its exit status; 124 if it had to be asked to leave."""
        self.settle(timeout)  # One that waits for a button doesn't leave by itself.
        try:
            return self.process.wait(0)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                return 137
            return 124
        finally:
            self._release()


def beside(cases, at_once=4):
    """CASES: a name and a function each, which starts programs of its own and mostly waits
    for them. Runs a few beside each other, says in this order how each went and gives the
    number that failed."""
    failed = 0
    with ThreadPoolExecutor(at_once) as pool:
        for name, run in {name: pool.submit(case) for name, case in cases.items()}.items():
            try:
                run.result()
                print(f"ok: {name}", flush=True)
            except AssertionError as error:
                failed += 1
                print(f"FAIL: {name}: {error}", flush=True)
    print(f"{len(cases) - failed} passed, {failed} failed")
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--under", help="run it with this program, such as qemu-aarch64-static")
    parser.add_argument("app")
    parser.add_argument("steps", nargs="*")
    options = parser.parse_args()
    command = ([options.under] if options.under else []) + options.app.split()
    app = App(command)
    time.sleep(0.5)
    for step in options.steps:
        word, _, rest = step.partition(":")
        if word == "wait":
            time.sleep(int(rest) / 1000)
        elif word == "shot":
            app.shot(rest)
        elif word == "hold":
            name, _, ms = rest.partition(":")
            app.press(name, int(ms) / 1000)
        elif word in KEYS or word in STICKS:
            app.press(word)
        else:
            app.end(0)
            sys.exit(f"unknown step {step!r}")
    sys.exit(app.end(0.5))


if __name__ == "__main__":
    main()
