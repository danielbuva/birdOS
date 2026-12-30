#!/usr/bin/env python3
"""Press buttons on a development unit and read its screen, over bird-usb.sh.

unit-ui.py press KEYS [GAP]   U D L R, A and B by the printed legends
unit-ui.py shot FILE.png      the panel framebuffer

Select the unit as for bird-usb.sh (BIRD_USB_SLOT, BIRD_USB_HOME). Presses go
into the gamepad's own event node, so whatever reads the pad sees them. They do
not test the switches, and a shot does not show panel rotation or colour.
"""
from pathlib import Path
import gzip
import os
import struct
import subprocess
import sys
import zlib

USB = Path(__file__).resolve().parents[2]/"bird-usb.sh"
WIDTH, HEIGHT = (640 if os.environ.get("BIRD_DEVICE") in ("rg35xxsp", "rg35xxh", "rg28xx") else 720,
                 720 if os.environ.get("BIRD_DEVICE") == "rgcubexx" else 480)
PRESS = r'''
import struct, sys, time
from pathlib import Path
codes = dict(U=544, D=545, L=546, R=547, A=305, B=304)
name, = [p.parts[-3] for p in Path("/sys/class/input").glob("event*/device/name")
         if p.read_text().strip() == "H700 Gamepad"]
with open("/dev/input/"+name, "wb", buffering=0) as pad:
    for key in sys.argv[1]:
        for value in (1, 0):
            pad.write(struct.pack("<qqHHi", 0, 0, 1, codes[key], value) + bytes(24))
            time.sleep(.05)
        time.sleep(float(sys.argv[2]))
'''


def ssh(command, data=None):
    return subprocess.run([str(USB), "ssh", command], input=data, stdout=subprocess.PIPE, check=True).stdout


def png(raw):
    """XRGB8888 rows as an RGB PNG."""
    if len(raw) != WIDTH*HEIGHT*4:
        raise ValueError("unexpected framebuffer size")
    rgb = bytearray(WIDTH*HEIGHT*3)
    rgb[0::3], rgb[1::3], rgb[2::3] = raw[2::4], raw[1::4], raw[0::4]
    rows = b"".join(b"\0" + rgb[y*WIDTH*3:(y+1)*WIDTH*3] for y in range(HEIGHT))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def main(argv):
    if argv[:1] == ["press"] and len(argv) in (2, 3) and argv[1] and not set(argv[1]) - set("UDLRAB"):
        ssh(f"python3 -B - {argv[1]} {float(argv[2]) if len(argv) == 3 else .25}", PRESS.encode())
    elif argv[:1] == ["shot"] and len(argv) == 2:
        Path(argv[1]).write_bytes(png(gzip.decompress(ssh(f"head -c {WIDTH*HEIGHT*4} /dev/fb0 | gzip -1"))))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
