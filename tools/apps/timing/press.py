#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""On the handheld, launch one instrumented kit app from its selected row."""
import argparse
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import stat
import struct
import time

LAB = Path("/run/bird-lab")
BIRD = Path("/run/bird")
FRAME = BIRD / "bird-first-frame-ready"
PIPE = LAB / "app-time"
REPORT = struct.Struct("=8q2i")
EVENT = struct.Struct("=qqHHi")
FBIOGET_VSCREENINFO, FBIOGET_FSCREENINFO = 0x4600, 0x4602
# evdev button, kit button. Each moves the cursor or changes page without
# starting a job, changing settings or writing to the library.
BUTTON = {"calculator": (545, 2), "clock": (311, 10), "files": (545, 2),
          "games": (545, 2), "playtime": (545, 2), "battery": (311, 10)}
now = time.monotonic_ns


def require(ok, problem):
    if not ok:
        raise RuntimeError(problem)


def menu_idle():
    # A new session can have no playing file yet. Once a game has closed,
    # the supervisor can leave the file empty instead.
    try:
        marker = (BIRD / "playing").lstat()
    except FileNotFoundError:
        pass
    else:
        if not stat.S_ISREG(marker.st_mode) or marker.st_size:
            return False
    return (FRAME.is_file() and
            not any((BIRD / name).exists() for name in
                    ("app-open", "content-session.pid", "bird-launch-request", "bird-launch-action")) and
            not any(any(BIRD.glob(pattern)) for pattern in
                    ("content-runner-*.state", "unsaved-*", "saving-*")))


def gate():
    shadow = Path("/run/bird-shadow/copies")
    data = Path("/storage/bird-data")
    require(shadow.is_file() and all(p.stat().st_dev == shadow.stat().st_dev
            for p in [data / "Bird/state", data / "Bird/apps", data / "Bird/app-files",
                      data / "Bird/log", Path("/storage/.config"), data / "States", data / "Saves"]),
            "use temporary packages, data and settings with the card covered")
    require(shutil.disk_usage("/run").free > 64 * 1024**2, "little space in /run")
    require(not (data / "ROMS/.games-download").exists() and (data / "Downloads").is_dir(),
            "a download is waiting or the downloads folder is missing")
    require(menu_idle(), "menu not idle")
    supplies = Path("/sys/class/power_supply")
    for name in ("battery", "axp20x-usb"):
        require((supplies / name / "health").read_text().strip() == "Good", f"check {name}")
    require((supplies / "axp20x-usb/online").read_text().strip() == "1" and
            int((supplies / "battery/charge_faults").read_text()) == 0 and
            20 <= int((supplies / "battery/capacity").read_text()) <= 70, "check the battery and USB")
    hot = max(int(p.read_text()) for p in Path("/sys/class/thermal").glob("thermal_zone*/temp"))
    require(hot < 68000, "allow the unit to cool")
    return hot


def picture():
    with open("/dev/fb0", "rb", buffering=0) as fp:
        # Same AArch64 fbdev layout as bird-nav-latency.py. The digest must
        # cover the visible page, including the last rows on a tall screen.
        var = fcntl.ioctl(fp, FBIOGET_VSCREENINFO, bytes(160))
        fix = fcntl.ioctl(fp, FBIOGET_FSCREENINFO, bytes(80))
        w, h, vw, vh, x, y, depth = struct.unpack_from("=7I", var)
        length, pitch = struct.unpack_from("=I20xI", fix, 24)
        require((w, h) in ((640, 480), (720, 480), (720, 720)) and depth == 32,
                "expected a landscape or square 32-bit menu")
        require(x + w <= vw and y + h <= vh and vw * 4 <= pitch and vh * pitch <= length,
                "inconsistent framebuffer geometry")
        start = y * pitch + x * 4
        size = (h - 1) * pitch + w * 4
        if start:
            fp.seek(start)
        body = fp.read(size)
    require(len(body) == size, "incomplete picture")
    if pitch != w * 4:
        body = b"".join(body[i:i + w * 4] for i in range(0, size, pitch))
    return body, w, h


def row(screen):
    # The selected row on the plain menu. Leave the battery and clock out.
    body, w, h = screen
    return hashlib.sha256(body[96*w*4:(h-90)*w*4]).hexdigest()


def stamp(fd, code, value):
    before = now()
    require(os.write(fd, EVENT.pack(0, 0, 1, code, value) + bytes(EVENT.size)) == 2 * EVENT.size,
            "incomplete press")
    while True:
        require(select.select([fd], [], [], .25)[0], "the pad did not echo the press")
        for sec, usec, kind, key, down in EVENT.iter_unpack(os.read(fd, 64 * EVENT.size)):
            if (kind, key, down) == (1, code, value):
                t = (sec * 1000000 + usec) * 1000
                require(before - 1000 <= t <= now(), "unexpected pad clock")
                return t


def tap(fd, code):
    try:
        t = stamp(fd, code, 1)
        time.sleep(.006)
        return t
    finally:
        stamp(fd, code, 0)


def receive(pipe, app):
    require(select.select([pipe], [], [], 6)[0], f"no picture from {app}")
    values = REPORT.unpack(os.read(pipe, REPORT.size))
    require((BIRD / "app-open").read_text().strip() == app, "another app is open")
    return values


def elapsed(earlier, later):
    return round((later - earlier) / 1000000, 3)


def timings(start, ready, press, answer, leave, menu):
    require(answer[:6] == ready[:6] and answer[8] == ready[8], "markers from two launches")
    points = [start, *ready[:6], press, *answer[6:8], leave, menu]
    require(points == sorted(points) and not any(ready[6:8]), "markers out of order")
    return dict(zip(("constructor", "open", "opened", "first", "shown", "ready", "press", "read", "answer"),
                    [elapsed(start, p) for p in points[1:10]]),
                response=elapsed(press, answer[7]), menu=elapsed(leave, menu))


def run(pad, pipe, app, expected, shots):
    heat = gate()
    require(row(picture()) == expected, "check the selected menu row")
    was = FRAME.stat().st_mtime_ns
    require(not select.select([pipe], [], [], 0)[0], "old marker in the pipe")
    start = tap(pad, 305)
    ready = receive(pipe, app)
    if shots:
        initial = picture()[0]
    code, button = BUTTON[app]
    press = tap(pad, code)
    answer = receive(pipe, app)
    require(answer[9] == button, "the app received another button")
    pid = answer[8]
    stats = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
    pss, = [int(line.split()[1]) for line in stats if line.startswith("Pss:")]
    time.sleep(.05)
    screen, width, height = picture()
    if shots:
        shots.mkdir(exist_ok=True)
        (shots / f"{app}-open.raw.gz").write_bytes(gzip.compress(initial, compresslevel=1))
        (shots / f"{app}.raw.gz").write_bytes(gzip.compress(screen, compresslevel=1))
    offset = time.time_ns() - now()
    leave = tap(pad, 304)
    while True:
        try:
            end = FRAME.stat().st_mtime_ns
            if end != was:
                break
        except FileNotFoundError:
            pass
        require(now() - leave < 6000000000, "no return to the menu")
        time.sleep(.002)
    require(abs(time.time_ns() - now() - offset) < 1000000, "wall clock changed during return")
    time.sleep(.15)
    require(row(picture()) == expected, "different menu after leaving")
    return dict(app=app, heat=heat, pss=pss, width=width, height=height,
                frame=hashlib.sha256(screen).hexdigest(),
                **timings(start, ready, press, answer, leave, end - offset))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", choices=BUTTON)
    parser.add_argument("--row", help="digest of the checked row, otherwise just show that digest")
    parser.add_argument("-n", type=int, default=1)
    parser.add_argument("--shots", type=Path, help="save both screens on a separate, untimed visit")
    args = parser.parse_args()
    if not args.row:
        print(row(picture()))
        return
    require(1 <= args.n <= 100, "expected 1 to 100 visits")
    require(not args.shots or args.n == 1, "take pictures separately from timing a series")
    require(stat.S_ISFIFO(PIPE.lstat().st_mode), "make the marker pipe first")
    name, = [p.parent.parent.name for p in Path("/sys/class/input").glob("event*/device/name")
             if p.read_text().strip() == "H700 Gamepad"]
    pipe = os.open(PIPE, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
    pad = os.open("/dev/input/" + name, os.O_RDWR | os.O_NONBLOCK)
    try:
        fcntl.ioctl(pad, 0x400445a0, struct.pack("i", time.CLOCK_MONOTONIC))  # EVIOCSCLOCKID
        for _ in range(args.n):
            print(json.dumps(run(pad, pipe, args.app, args.row, args.shots)), flush=True)
    finally:
        os.close(pad)
        os.close(pipe)


if __name__ == "__main__":
    main()
