#!/usr/bin/env python3
"""Keep the opt-in bird-init trim from changing its kernel contract."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FRAGMENT = ROOT / "tools/system/kernel-bird-init.config"

# cgroup.kill and pidfd are kernel interfaces, not independent switches
# on the pinned kernel. Protect CGROUPS; the guest directly tests cgroup.kill.
MUST_KEEP = set("""
    DEVTMPFS DEVTMPFS_MOUNT CGROUPS NAMESPACES
    FW_LOADER FW_LOADER_USER_HELPER FW_LOADER_USER_HELPER_FALLBACK
    NET UNIX SIGNALFD TIMERFD EPOLL PIDFD OVERLAY_FS TMPFS
    SECCOMP SECCOMP_FILTER
""".split())
TRIM = {"AUTOFS_FS", "FHANDLE", "CGROUP_BPF", "AUDIT", "UEVENT_HELPER"}


def check_fragment(text):
    disabled = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or (line.startswith("#") and not line.startswith("# CONFIG_")):
            continue
        entry = re.fullmatch(r"(?:# )?CONFIG_([A-Z0-9_]+)(=\S+| is not set)", line)
        assert entry, f"invalid kernel fragment line: {line}"
        option, setting = entry.groups()
        assert option not in MUST_KEEP, f"kernel contract option touched: {option}"
        assert line.startswith("# ") and setting == " is not set", f"not a disable: {line}"
        assert option not in disabled, f"duplicate disable: {option}"
        disabled.add(option)
    assert disabled == TRIM, f"unexpected fragment changes: {sorted(disabled ^ TRIM)}"


if __name__ == "__main__":
    check_fragment(FRAGMENT.read_text(encoding="utf-8"))
    print("ok - only the five reviewed bird-init trim options are disabled")
