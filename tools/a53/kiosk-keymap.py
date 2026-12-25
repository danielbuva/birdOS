#!/usr/bin/env python3
"""Which keymap the kiosk gives a program, and what a keyboard with letters changes.

kiosk-keymap.py [SOCKET], on a unit while something runs in the kiosk. It connects like a
program, then plugs in a pretend keyboard with letters for two seconds. Prints the size of
each keymap: about 1 KB with the handheld's own keys, 65 KB once there are letters.
"""
import array
import fcntl
import glob
import mmap
import os
import select
import socket
import struct
import sys
import time

UI_SET_EVBIT, UI_SET_KEYBIT = 0x40045564, 0x40045565
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502


def text(value):
    raw = value.encode() + b"\0"
    return struct.pack("<I", len(raw)) + raw + bytes(-len(raw) % 4)


class Program:
    def __init__(self, path):
        self.socket = socket.socket(socket.AF_UNIX)
        self.start = time.monotonic()
        self.socket.connect(path)
        self.data, self.files = b"", array.array("i")
        self.seat = False
        self.send(1, 1, struct.pack("<I", 2))                       # get_registry

    def send(self, thing, request, body):
        self.socket.sendall(struct.pack("<IHH", thing, request, 8 + len(body)) + body)

    def watch(self, seconds):
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.socket], [], [], left)[0]:
                return
            data, extra, _, _ = self.socket.recvmsg(65536, socket.CMSG_LEN(28*4))
            if not data:
                sys.exit("the kiosk closed the connection")
            for level, kind, raw in extra:
                if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                    self.files.frombytes(raw[:len(raw)//4*4])
            self.data += data
            while len(self.data) >= 8:
                thing, event, size = struct.unpack_from("<IHH", self.data)
                if len(self.data) < size:
                    break
                body, self.data = self.data[8:size], self.data[size:]
                self.event(thing, event, body)

    def event(self, thing, event, body):
        if (thing, event) == (1, 0):
            sys.exit(f"protocol error: {body!r}")
        if (thing, event) == (2, 0) and not self.seat:              # a global
            name, length = struct.unpack_from("<2I", body)
            if body[8:8 + length - 1] == b"wl_seat":
                self.seat = True
                self.send(2, 0, struct.pack("<I", name) + text("wl_seat") + struct.pack("<2I", 1, 3))
                self.send(3, 1, struct.pack("<I", 4))               # get_keyboard
        if (thing, event) == (4, 0):                                # its keymap
            size, = struct.unpack_from("<I", body, 4)
            file = self.files.pop(0)
            with mmap.mmap(file, size, mmap.MAP_PRIVATE, mmap.PROT_READ) as keymap:
                letters = b"<AC01>" in keymap[:]
            os.close(file)
            print(f"{1000*(time.monotonic() - self.start):7.1f} ms: keymap of {size} bytes,",
                  "with letters" if letters else "without letters", flush=True)


def keyboard():
    file = os.open("/dev/uinput", os.O_WRONLY)
    fcntl.ioctl(file, UI_SET_EVBIT, 1)
    for key in range(1, 89):
        fcntl.ioctl(file, UI_SET_KEYBIT, key)
    fcntl.ioctl(file, UI_DEV_SETUP, struct.pack("<4H80sI", 3, 0xb12d, 1, 1, b"birdOS keymap check", 0))
    fcntl.ioctl(file, UI_DEV_CREATE)
    return file


def main():
    found = sys.argv[1:] or glob.glob("/run/*/wayland-1") + glob.glob("/run/user/*/wayland-1")
    if not found:
        sys.exit("no kiosk runs")
    program = Program(found[0])
    program.watch(1)
    print("keyboard in")
    file = keyboard()
    program.watch(2)
    print("keyboard out")
    fcntl.ioctl(file, UI_DEV_DESTROY)
    os.close(file)
    program.watch(1)


if __name__ == "__main__":
    main()
