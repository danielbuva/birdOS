# SPDX-License-Identifier: GPL-2.0-or-later
"""Probe host tools independently of the birdOS sources under test."""
import shutil
import subprocess


def missing_headers(cc, *headers):
    if not shutil.which(cc):
        return f"needs {cc}"
    for header in headers:
        if subprocess.run([cc, "-E", "-"], input=f"#include <{header}>\n".encode(),
                          capture_output=True).returncode:
            return f"{cc} cannot include <{header}>"


def kit_requirement(cc):
    return missing_headers(cc, "linux/input.h", "sys/inotify.h")


def require_kit(cc):
    reason = kit_requirement(cc)
    if reason:
        print(f"SKIP: app kit {reason}")
        raise SystemExit(77)


def bash_has_mapfile():
    # bird-link reads NUL-separated paths and waits for the producer.
    probe = """mapfile -d '' -t names < <(printf 'one\\0two\\0') &&
               wait "$!" && [[ ${names[1]} == two ]]"""
    return subprocess.run(["bash", "-c", probe], capture_output=True).returncode == 0
