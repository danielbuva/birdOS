#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The settings scripts of the handheld with a damaged system.cfg.

  settings.py [COUNT] [--seed N] [--only TEXT]

save: switching off copies the settings (bird-save-config.sh). Damage must not
reach the good copy, which the start puts back when the settings are damaged.
policy: the start puts back fixed settings (bird-storage-policy.sh).
edit: every change of a setting and the sort at a start (retroarch-settings.sh).
Neither may lose a good line, or a damaged one without a copy of the file."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import damage

ROOT = Path(__file__).resolve().parents[2]
STOCK = ROOT/"kernel/rocknix/stock-root"
FIXED = ("system.suspendmode", "system.suspend.enable", "system.suspend.enable_timed_shutdown", "system.suspend.park_cores")
GOOD = "".join(line + "\n" for line in sorted([
    "audio.volume=35", "clouddrive.mounted=0", "controllers.bluetooth.enabled=1", "display.brightness=80",
    "gb.shader=My & filter\tsoft", "nds.vertical=0", "nds[\"Pokémon.nds\"].vertical=1", "psp.aspect=1", "system.cpugovernor=ondemand", "system.hostname=H700",
    "system.language=en_US", "system.loglevel=none", "system.suspend.enable=0", "system.suspend.enable_timed_shutdown=1",
    "system.suspend.park_cores=0", "system.suspendmode=off", "system.timezone=America/Los_Angeles",
    "wifi.enabled=1", "zz.last=1"])).encode()
OLDER = GOOD.replace(b"audio.volume=35", b"audio.volume=20")
# No program for a read error is at hand: this one stops short and says so, as cat, awk and grep do.
SHIM = """#!/bin/bash
name=${0##*/}
[ "$name" != busybox ] || { name=$1; shift; }
real=$(PATH=/usr/bin:/bin command -v "$name")
[ "$name" != grep ] || { real="$real -a"; export LC_ALL=C; }	# BusyBox's reads any bytes
bad=
for word; do [ "$word" != "$BIRD_BAD" ] || bad=1; done
if [ -n "$BIRD_BAD" ] && [ /dev/fd/0 -ef "$BIRD_BAD" ]; then bad=1; fi
if [ -n "$bad" ]; then
	case $name in
		cat) printf 'audio.volume=35\\n'; exit 1 ;;
		grep) printf 'audio.volume=35\\n'; exit %d ;;
		awk) exit %d ;;
		cp|cmp|tr|tail) exit 2 ;;
	esac
fi
[ "$name" != awk ] || { "$real" "$@" | sed 's/\\x00.*//'; exit; }	# one that ends a line at a zero byte
exec $real "$@"
"""


class Settings:
    def __init__(self, top, quiet=0):
        """quiet: grep takes a read error for the end of the file, as BusyBox's does."""
        self.top = top
        self.folder = top/"storage/.config/system/configs"
        self.folder.mkdir(parents=True)
        self.cfg, self.backup = self.folder/"system.cfg", self.folder/"system.cfg.backup"
        self.bin = top/"bin"
        self.bin.mkdir()
        if sys.platform == "darwin":
            # The Mac's sync flushes every disk, even when given a file.
            (self.bin/"sync").write_text(
                f"#!{sys.executable}\nimport os, sys\nos.fsync(os.open(sys.argv[1], os.O_RDONLY))\n")
            (self.bin/"sync").chmod(0o755)
        for name in ("busybox", "cat", "grep", "awk", "cp", "cmp", "tr", "tail"):
            (self.bin/name).write_text(SHIM.replace("%d", "0" if quiet else "2"))
            (self.bin/name).chmod(0o755)
        text = (STOCK/"bird-save-config.sh").read_text().replace("=/storage/", f"={top}/storage/")
        (top/"uptime").write_text("12.50 1.0\n")
        (top/"save.sh").write_text(text.replace("/proc/uptime", str(top/"uptime")))

    def sh(self, *command, bad="", **more):
        """bad: a file that the card can't read."""
        return subprocess.run(command, capture_output=True, timeout=20, env={
            **os.environ, "LC_ALL": "C.UTF-8", "PATH": f"{self.bin}:/usr/bin:/bin", "BIRD_BAD": str(bad), **more})

    def save(self, **more):
        return self.sh("sh", self.top/"save.sh", **more)

    def policy(self, **more):
        return self.sh("sh", STOCK/"bird-storage-policy.sh", BIRD_SUSPEND_POLICY=str(STOCK/"bird-suspend-policy.generated.sh"),
                       BIRD_SUSPEND_CONFIG=str(self.cfg), BIRD_RETROARCH_CONFIG_DIR=str(self.top/"retroarch"),
                       BIRD_RETROARCH_SOURCE_DIR=str(self.top/"source"), BIRD_SUSPEND_BUSYBOX=str(self.bin/"busybox"), **more)

    def edit(self, *words, **more):
        return self.sh("bash", "-c", '. "$0"; "$@"', ROOT/"tools/system/retroarch-settings.sh", *words, J_CONF=str(self.cfg), **more)

    def extras(self):
        return sorted(p.name for p in self.folder.iterdir() if p not in (self.cfg, self.backup))


def whole(line):
    """A line that is a setting."""
    return b"=" in line and line[:1].islower() and not any(c < 32 and c != 9 or c == 127 for c in line)


def damaged(data):
    """Would the start put the copy back, or have to drop something?"""
    return (any(c < 32 and c not in (9, 10) or c == 127 for c in data) or not data.endswith(b"\n")
            or not any(line.startswith(b"system.hostname") for line in data.split(b"\n")))


def kept(before, after, copy, but=()):
    """Every good line is there, and a file that lost one of the others has its copy."""
    lines, now = before.split(b"\n"), after.split(b"\n")
    for line in lines:
        if whole(line) and line.split(b"=")[0].decode("latin-1") not in but and line not in now:
            return f"lost {line!r}"
    if not all(whole(line) or not line.strip() for line in lines) and copy != before:
        if any(line.strip() and not whole(line) and line not in now and
               line.split(b"=")[0].decode("latin-1") not in but for line in lines):
            return "a damaged line went, and no copy of the file is kept"
    return None


def work(rng, count, only="", most=None):
    with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as tmp:
        tests = Settings(Path(tmp)/"a")
        (tests.top/"retroarch").mkdir()
        for name in ("retroarch.cfg", "retroarch-core-options.cfg"):
            (tests.top/"retroarch"/name).write_text("mine\n")
        aside = tests.folder/"system.cfg.damaged"

        def fresh(data):
            for path in tests.folder.iterdir():
                path.unlink()
            tests.cfg.write_bytes(data)
            tests.backup.write_bytes(OLDER)

        for name, data in damage.spoil(GOOD, rng, count, most):
            if only not in name:
                continue
            fresh(data)
            tests.save()
            now, wrong = tests.backup.read_bytes(), None
            if now not in (data, OLDER) or data != now and not damaged(data):
                wrong = "neither the settings nor the older copy"
            elif damaged(data) and now != OLDER:
                wrong = "a damaged file took the place of the good copy"
            yield f"save {name}", wrong or (f"left behind {tests.extras()}" if tests.extras() else None)
            for step, call, but in (("policy", tests.policy, FIXED), ("sort", lambda: tests.edit("sort_settings"), ()),
                                    ("set", lambda: tests.edit("set_setting", "audio.volume", "40"), ("audio.volume",))):
                if not data:
                    continue
                fresh(data)
                call()
                copy = aside.read_bytes() if aside.exists() else None
                yield f"{step} {name}", kept(data, tests.cfg.read_bytes(), copy, but)
        for quiet in (0, 1):
            tests = Settings(Path(tmp)/f"b{quiet}", quiet)
            for name in ("source", "retroarch"):
                (tests.top/name).mkdir()
                for file in ("retroarch.cfg", "retroarch-core-options.cfg"):
                    (tests.top/name/file).write_text("mine\n")
            for step, call in (("save", tests.save), ("policy", tests.policy), ("sort", lambda **k: tests.edit("sort_settings", **k)),
                               ("set", lambda **k: tests.edit("set_setting", "audio.volume", "40", **k)),
                               ("delete", lambda **k: tests.edit("del_setting", "zz.last", **k))):
                if only not in "can't be read":
                    continue
                tests.cfg.write_bytes(GOOD)
                tests.backup.write_bytes(OLDER)
                call(bad=tests.cfg)
                wrong = "a file that can't be read was written over" if tests.cfg.read_bytes() != GOOD else \
                    "the good copy went" if tests.backup.read_bytes() != OLDER else None
                yield f"{step} can't be read, quiet {quiet}", wrong
        if only in "a folder":
            tests.cfg.unlink()
            tests.cfg.mkdir()
            tests.edit("set_setting", "audio.volume", "40")
            yield "set a folder in its place", "something was put into it" if any(tests.cfg.iterdir()) else None


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
