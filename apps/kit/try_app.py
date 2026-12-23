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
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

W, H = 720, 480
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


class App:
    """The app with a file for a panel and a pipe for its buttons."""

    def __init__(self, command, env=None, **options):
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix="bird-kit-"))
        self.panel = self.folder / "panel"
        self.panel.write_bytes(bytes(W * H * 4))
        self.run = self.folder / "run"
        self.run.mkdir()
        self.light = self.folder / "light"
        self.light.write_text("900\n")
        os.mkfifo(self.folder / "pad")
        self.pad = os.open(self.folder / "pad", os.O_RDWR)
        self.process = subprocess.Popen(command, env={
            **os.environ, "KIT_FB": str(self.panel), "KIT_PAD": str(self.folder / "pad"),
            "KIT_RUN": str(self.run), "KIT_LIGHT": str(self.light),
            "KIT_DIMMING": str(self.folder / "dimming"), **(env or {})}, **options)

    def send(self, kind, code, value):
        os.write(self.pad, struct.pack("<qqHHi", 0, 0, kind, code, value) +
                 struct.pack("<qqHHi", 0, 0, 0, 0, 0))

    def press(self, name, held=0.0, settle=0.05):
        down, up = ((1, KEYS[name], 1), (1, KEYS[name], 0)) if name in KEYS else \
            ((3, STICKS[name][0], STICKS[name][1] * 32000), (3, STICKS[name][0], 0))
        self.send(*down)
        time.sleep(held)
        self.send(*up)
        time.sleep(settle)

    def pixels(self):
        return self.panel.read_bytes()

    def shot(self, path):
        png(path, self.pixels())

    def end(self, timeout=5):
        """Its exit status; 124 if it had to be asked to leave."""
        try:
            return self.process.wait(timeout)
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
            os.close(self.pad)
            shutil.rmtree(self.folder, ignore_errors=True)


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
