#!/usr/bin/env python3
"""Guard the reviewed bird-init trims in the single kernel recipe."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RECIPE = ROOT / "tools/system/kernel.sh"

# cgroup.kill and pidfd are interfaces, not independent Kconfig switches.
# Keep service filters, hotplug and direct firmware loading available.
MUST_KEEP = set("""
    DEVTMPFS DEVTMPFS_MOUNT CGROUPS NAMESPACES FHANDLE
    FW_LOADER FW_LOADER_USER_HELPER FW_LOADER_USER_HELPER_FALLBACK
    NET UNIX SIGNALFD TIMERFD EPOLL PIDFD OVERLAY_FS TMPFS
    SECCOMP SECCOMP_FILTER
""".split())
TRIM = {"AUTOFS_FS", "CGROUP_BPF"}


def check_recipe(text):
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    lists = re.findall(r"^absent\+?='([^']*)'$", code, re.M)
    assert lists, "missing recipe disable lists"
    direct = set(re.findall(r"--(?:disable|undefine)\s+([A-Z][A-Z0-9_]+)\b", code))
    absent = set(" ".join(lists).split())
    assert TRIM <= absent, f"reviewed trim missing: {sorted(TRIM - absent)}"
    affected = (direct | absent) & MUST_KEEP
    assert not affected, f"kernel contract disabled: {sorted(affected)}"
    apply = 'for option in $absent; do scripts/config --disable "$option"; done'
    verify = "for option in KEYBOARD_ADC INPUT_POLLDEV $absent; do"
    check = '! grep -q "^CONFIG_$option=" .config'
    assert code.index(apply) < code.index("make olddefconfig") < code.index(verify)
    assert check in code[code.index(verify):].split("\ndone", 1)[0]


if __name__ == "__main__":
    text = RECIPE.read_text(encoding="utf-8")
    check_recipe(text)
    # Keep the guard sensitive to a future accidental disable, not just green
    # for today's recipe.
    for broken in (text.replace("AUTOFS_FS CGROUP_BPF", "AUTOFS_FS"),
                   text.replace("AUTOFS_FS CGROUP_BPF", "AUTOFS_FS CGROUP_BPF FHANDLE"),
                   text.replace("make olddefconfig", "scripts/config --disable SECCOMP\nmake olddefconfig")):
        try:
            check_recipe(broken)
        except AssertionError:
            pass
        else:
            raise AssertionError("recipe regression accepted")
    assert not RECIPE.with_name("kernel-bird-init.config").exists(), "obsolete variant remains"
    print("ok - single kernel recipe disables reviewed trims and preserves the kernel contract")
