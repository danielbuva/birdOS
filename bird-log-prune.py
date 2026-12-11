#!/usr/bin/env python3
"""One idle pass over archived Bird logs, after library indexing."""

import os
import re
import stat
from contextlib import ExitStack

# supervisor.sh rotates the first three. capture-boot-state.sh writes the fourth.
BOOT_LOG = re.compile(
    r"(stock-root-supervisor|early-initramfs|shutdown|stock-root-boot-state)"
    r"-([0-9a-f]{8})\.log"
)
# run-content.sh uses uptime ticks and a numeric kind or PortMaster.
CONTENT_LOG = re.compile(
    r"(stock-root-content)-([0-9a-f]{8})-[0-9]+-(?:kind[1-7]|portmaster)\.log"
)
MAX_DELETIONS = 500


def idle(run):
    # The lock file outlives the session. Use supervisor.sh's runner marker.
    names = os.listdir(run)
    return "application-contract-ready" in names and not any(
        name.startswith("content-runner-") and name.endswith(".state")
        for name in names
    )


def prune(current, run="/run/bird", root="/"):
    if not re.fullmatch(r"[0-9a-f]{8}", current) or not idle(run):
        return
    # Pin every directory component. Never resolve a card-provided symlink.
    with ExitStack() as stack:
        fd = None
        for part in (root, "storage", "bird-data", "Bird", "log"):
            fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            stack.callback(os.close, fd)

        families = {}
        with os.scandir(fd) as entries:
            for i, entry in enumerate(entries):
                if i % 32 == 0 and not idle(run):
                    return
                match = BOOT_LOG.fullmatch(entry.name) or CONTENT_LOG.fullmatch(entry.name)
                if not match:
                    continue
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISREG(info.st_mode):
                    families.setdefault(match[1], []).append(
                        (info.st_mtime_ns, entry.name, match[2], info.st_ino)
                    )

        expired = []
        for family, logs in families.items():
            keep = 100 if family == "stock-root-content" else 30
            expired.extend(row for row in sorted(logs)[:-keep] if row[2] != current)

        for mtime, name, _, inode in sorted(expired)[:MAX_DELETIONS]:
            if not idle(run):
                return
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if (stat.S_ISREG(info.st_mode) and info.st_ino == inode
                    and info.st_mtime_ns == mtime):
                os.unlink(name, dir_fd=fd)


if __name__ == "__main__":
    try:
        os.sched_setscheduler(0, os.SCHED_IDLE, os.sched_param(0))
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as boot:
            prune(boot.read(8))
    except OSError as error:
        print("Log pruning stopped:", error)
