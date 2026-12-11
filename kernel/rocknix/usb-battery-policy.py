#!/usr/bin/env python3
"""Own the RG34XX-SP charger and apply settings from Tools > Battery."""

import ctypes
import hashlib
import os
from pathlib import Path
import selectors
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time


STATE = Path("/storage/bird-data/Bird/state/battery-policy")
READY = Path("/run/bird-battery-policy/ready")
SUPPLIES = Path("/sys/class/power_supply")
DEFAULT = (80, False)
UNIT_NAME = "bird-charge-limit.service"
UNIT_PATH = Path("/storage/.config/system.d") / UNIT_NAME
HELPER = Path("/storage/.config/bird-charge-limit/charge-limit.py")
LEGACY_HELPER = "bf36ffadb07afb4b63546834a3e952c93a58284608a3abccdb8da8f5a4934776"
LEGACY_UNIT = "6192c6175ea9b054b2ff3f6e1f6db03089f465316e007a6c8b777020edbf383b"
UNIT = b"""\
[Unit]
Description=birdOS battery charging policy
After=input.service rocknix.target

[Service]
ExecStart=/usr/bin/python3 -I -B /storage/.config/bird-charge-limit/charge-limit.py
Restart=on-failure
RestartSec=3s
Nice=19
RuntimeDirectory=bird-battery-policy
RuntimeDirectoryMode=0700

[Install]
WantedBy=input.service
"""

IN_CHANGED = 0x00000008 | 0x00000080 | 0x00000200  # CLOSE_WRITE, MOVED_TO, DELETE
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000
INOTIFY_EVENT = struct.Struct("=iIII")
POWERED_INTERVAL = 10


def decode_policy(record):
    if (len(record) != 4 or record[:2] != b"B1" or not 50 <= record[2] <= 100
            or record[2] % 5 or record[3] > 1):
        raise ValueError("invalid battery policy record")
    return record[2], bool(record[3])


def read_policy(path, previous):
    try:
        with path.open("rb") as settings:
            return decode_policy(settings.read(5))
    except FileNotFoundError:
        return DEFAULT
    except ValueError as error:
        print(f"battery policy: {error}", file=sys.stderr, flush=True)
        return previous


def update_charger(supplies, policy, previous, was_online):
    online = (supplies / "axp20x-usb/online").read_text().strip()
    if online == "0":
        return previous, False
    if online != "1":
        raise ValueError("unexpected USB power state")

    battery = supplies / "battery"
    charge_limit, passthrough = policy
    capacity = int((battery / "capacity").read_text())
    if not 0 <= capacity <= 100:
        raise ValueError("battery percentage out of range")

    enabled = previous
    if passthrough or (charge_limit < 100 and capacity >= charge_limit):
        enabled = False
    elif charge_limit == 100 or capacity <= charge_limit - 2:
        enabled = True
    status = battery / "status"
    if enabled is not None and (not was_online or enabled != previous
            or (not enabled and status.read_text().strip() == "Charging")):
        mode = "Charging" if enabled else "Not charging"
        status.write_text(mode + "\n")
        print(f"capacity={capacity} threshold={charge_limit} passthrough={int(passthrough)} charger={mode}", flush=True)
    return enabled, True


def open_config_watch(directory):
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "could not initialize battery policy watch")
    if libc.inotify_add_watch(fd, os.fsencode(directory), IN_CHANGED) < 0:
        error = ctypes.get_errno()
        os.close(fd)
        raise OSError(error, "could not watch battery policy directory")
    return fd


def settings_changed(data, name):
    offset = 0
    changed = False
    while offset < len(data):
        _, mask, _, length = INOTIFY_EVENT.unpack_from(data, offset)
        offset += INOTIFY_EVENT.size
        filename = data[offset:offset + length].rstrip(b"\0")
        offset += length
        if mask & IN_IGNORED:
            raise OSError("the battery policy directory watch was removed")
        if mask & IN_Q_OVERFLOW or filename == name:
            changed = True
    return changed


def run():
    watch = open_config_watch(STATE.parent)
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as events, \
                selectors.DefaultSelector() as selector:
            # Both subscriptions precede the first configuration and USB read.
            events.bind((0, 1))
            selector.register(events, selectors.EVENT_READ)
            selector.register(watch, selectors.EVENT_READ)
            policy = read_policy(STATE, DEFAULT)
            enabled, online = update_charger(SUPPLIES, policy, None, False)
            READY.touch()
            deadline = time.monotonic() + POWERED_INTERVAL
            while True:
                timeout = max(0, deadline - time.monotonic()) if online else None
                update = False
                for key, _ in selector.select(timeout):
                    if key.fileobj == watch:
                        if settings_changed(os.read(watch, 8192), os.fsencode(STATE.name)):
                            policy = read_policy(STATE, policy)
                            update = True
                    else:
                        packet, (sender, _) = events.recvfrom(8192)
                        if sender == 0 and b"\x00POWER_SUPPLY_NAME=axp20x-usb\x00" in packet:
                            update = True
                if update or (online and time.monotonic() >= deadline):
                    enabled, online = update_charger(SUPPLIES, policy, enabled, online)
                    deadline = time.monotonic() + POWERED_INTERVAL
    finally:
        READY.unlink(missing_ok=True)
        os.close(watch)


def check_installed(path, proposed, previous_digest):
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return False
    with os.fdopen(descriptor, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError(f"unsafe installed battery policy file {path}")
        current = source.read()
    if current == proposed:
        return True
    if hashlib.sha256(current).hexdigest() != previous_digest:
        raise ValueError(f"refusing to replace an unknown battery policy file at {path}")
    return False


def install():
    if (os.geteuid() != 0 or
            Path("/proc/device-tree/model").read_bytes().removesuffix(b"\0") != b"Anbernic RG34XX-SP"):
        raise ValueError("battery policy installation requires root on the RG34XX-SP")
    upload = Path(__file__).absolute()
    if (upload.name != "policy.py" or upload.parent.parent != Path("/run")
            or not upload.parent.name.startswith("bird-battery-install.")):
        raise ValueError("use bird-usb.sh setup-battery-settings to install")
    files = (
        (UNIT_PATH, UNIT, LEGACY_UNIT),
        (HELPER, upload.read_bytes(), LEGACY_HELPER),
    )
    for path, content, digest in files:
        check_installed(path, content, digest)
    HELPER.parent.mkdir(mode=0o700, exist_ok=True)
    for path, content, digest in files:
        info = path.parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError(f"unsafe battery policy directory {path.parent}")
        if check_installed(path, content, digest):
            continue
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stage:
            staged = Path(stage.name)
            try:
                stage.write(content)
                stage.flush()
                os.fchmod(stage.fileno(), 0o644)
                os.fsync(stage.fileno())
                os.replace(staged, path)
            finally:
                staged.unlink(missing_ok=True)
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "reenable", UNIT_NAME], check=True)
    subprocess.run(["systemctl", "restart", UNIT_NAME], check=True)
    print("Battery settings are available in Bird's Tools menu.")


if __name__ == "__main__":
    if sys.argv[1:] == ["install"]:
        install()
    elif not sys.argv[1:]:
        run()
    else:
        sys.exit("expected no arguments or install")
