#!/usr/bin/env python3
"""How does a program write a save? Seen from outside, by the folder alone.

    save-watch.py SECONDS FOLDER...

Prints every file made, written, closed, renamed or deleted in the folders, with its size, and
in between what reached the card, from the kernel's own counters. A save that is safe against a
power cut is written under another name, reaches the card, and only then gets its own name:
"card" lines come before the "renamed to" line. Nothing is started, stopped or preloaded.
"""
import ctypes
import os
import select
import struct
import sys
import time

EVENTS = {0x2: "written", 0x8: "closed", 0x40: "renamed from", 0x80: "renamed to", 0x100: "made", 0x200: "deleted"}


def card(folder):
    """Kilobytes written so far to the disk under this folder, None when it isn't on one."""
    try:
        dev = os.stat(folder).st_dev
        with open(f"/sys/dev/block/{os.major(dev)}:{os.minor(dev)}/stat") as stat:
            return int(stat.read().split()[6]) // 2
    except OSError:
        return None


def main():
    seconds, folders = float(sys.argv[1]), sys.argv[2:]
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    names = {libc.inotify_add_watch(fd, os.fsencode(f), sum(EVENTS)): f for f in folders}
    if fd < 0 or -1 in names:
        raise SystemExit("can't watch: " + os.strerror(ctypes.get_errno()))
    start = time.monotonic()
    written, last = card(folders[0]), None

    def say(what):
        print(f"{(time.monotonic() - start) * 1000:9.1f} ms  {what}", flush=True)

    say(f"watching {len(folders)}, card counter {'on' if written is not None else 'missing'}")
    while (left := start + seconds - time.monotonic()) > 0:
        ready = select.select([fd], [], [], min(left, 0.01))[0]
        now = card(folders[0])
        if now is not None and now != written:     # none while a cover is being taken off the folder
            say(f"card    {now - (written or now)} KB")
            written, last = now, None
        if not ready:
            continue
        data = os.read(fd, 65536)
        while data:
            watch, mask, _, length = struct.unpack_from("iIII", data)
            name = data[16:16 + length].rstrip(b"\0").decode(errors="replace")
            data = data[16 + length:]
            what = " and ".join(text for bit, text in EVENTS.items() if mask & bit)
            if not what or (what, name) == last:    # a long write says the same again and again
                continue
            last = what, name
            try:
                size = f"{os.stat(os.path.join(names[watch], name)).st_size} bytes"
            except OSError:
                size = "gone"
            say(f"{what:13} {name}  {size}")


main()
