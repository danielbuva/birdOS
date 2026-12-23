#!/usr/bin/env python3
"""Ordinary source SYSTEM overlay fast-case guard; disposable host trees."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "kernel/rocknix/stock-root/bird-overlay-base.sh"
BUILDER = ROOT / "kernel/rocknix/build-stock-root-early-initramfs.sh"
CALL = "/usr/bin/busybox chroot /sysroot /usr/sbin/kernel-overlays-setup"
EXPECTED = "b115765a044add3a0fd707a6e6179bcdac8c963420218accb60367e2712f2d7f"
BASE = "/usr/lib/kernel-overlays/base/lib"

# Record the actual generated dispatch; chroot is observed, never executed.
# The three ordinary applets use real BusyBox when supplied, otherwise fixtures.
SHIM = r'''import hashlib, json, os, pathlib, sys
kind, *args = sys.argv[1:]
with open(os.environ['BIRD_OVERLAY_CALLS'], 'a') as f:
    f.write(json.dumps([kind, *args]) + '\n')
if kind == 'chroot':
    assert args == [os.environ['BIRD_OVERLAY_ROOT'], '/usr/bin/busybox', 'sh', '/usr/sbin/kernel-overlays-setup']
    raise SystemExit(0)
if kind == 'ln' and os.environ.get('BIRD_OVERLAY_LN_FAIL') == '1':
    raise SystemExit(1)
if os.environ.get('BIRD_OVERLAY_BUSYBOX'):
    os.execv(os.environ['BIRD_OVERLAY_BUSYBOX'], [os.environ['BIRD_OVERLAY_BUSYBOX'], kind, *args])
if kind == "sha256sum":
    p = pathlib.Path(args[0])
    print(hashlib.sha256(p.read_bytes()).hexdigest(), " ", p)
elif kind == "ls":
    assert args[0] == "-A"
    os.listdir(args[1])
elif kind == "ln":
    assert args[0] == "-sT"
    os.symlink(args[1], args[2])
else:
    raise SystemExit("unexpected applet")
'''


def generated_branch():
    # Extract exactly the production AWK rule, not a duplicate implementation.
    text = BUILDER.read_text()
    start = text.index(f'\t$0 == "{CALL}" {{')
    end = text.index('\n\t$0 == "exec /usr/bin/busybox switch_root', start)
    return subprocess.run(["awk", "-v", "source_overlay=1", text[start:end]],
                          input=CALL + "\n", text=True, capture_output=True,
                          check=True).stdout


def run(upstream=None, busybox=None):
    content = HELPER.read_text()
    assert content.count(EXPECTED) == 1
    if upstream:
        reviewed = upstream.read_bytes()
        assert hashlib.sha256(reviewed).hexdigest() == EXPECTED
    else:
        reviewed = b"#!/bin/sh\n# ordinary fixture, not installed SYSTEM\n"
        # Change the digest only in a temporary copy of the helper for the
        # synthetic fixture; the production helper has no such override.
        content = content.replace(EXPECTED, hashlib.sha256(reviewed).hexdigest())
    shell = [str(busybox), "sh"] if busybox else ["sh"]
    with tempfile.TemporaryDirectory(prefix="bird-overlay-base-") as t:
        tmp = Path(t)
        shim = tmp / "shim"
        shim.write_text("#!" + sys.executable + "\n" + SHIM)
        shim.chmod(0o755)
        # Substitute scratch paths only in a temporary generated branch/helper.
        helper = tmp / "helper.sh"
        helper.write_text(content.replace("/usr/bin/busybox", str(shim)))
        branch = generated_branch().replace("/usr/bin/busybox chroot", str(shim) + " chroot")
        modes = {
            "absent": True, "empty": True, "other": True, "hidden": True,
            "module": False, "firmware": False, "module-link": False,
            "firmware-link": False, "runtime": False, "runtime-link": False,
            "missing-base": False, "unknown-kernel": False, "changed-script": False,
            "storage-link": False, "config-link": False, "run-link": False,
            "not-dir": False, "missing-script": False,
            "missing-helper": False, "failed-link": False,
        }
        for mode, expected in modes.items():
            root = tmp / mode
            for directory in (BASE.lstrip("/") + "/modules/7.0.11",
                              BASE.lstrip("/") + "/firmware", "usr/sbin",
                              "run", "storage", "proc/sys/kernel"):
                (root / directory).mkdir(parents=True, exist_ok=True)
            script = root / "usr/sbin/kernel-overlays-setup"
            script.write_bytes(reviewed)
            (root / "proc/sys/kernel/osrelease").write_text("7.0.11\n")
            overlay = root / "storage/.cache/kernel-overlays"
            firmware = root / "storage/.config/firmware"
            runtime = root / "run/kernel-overlays"
            if mode not in ("absent", "storage-link"):
                overlay.mkdir(parents=True)
                firmware.mkdir(parents=True)
            if mode == "other":
                (overlay / "README").write_text("not a configured overlay")
            if mode == "hidden":
                (firmware / ".hidden").write_text("ignored as before")
            if mode == "module":
                (overlay / "example.conf").write_text("example")
            if mode == "firmware":
                (firmware / "example.bin").write_bytes(b"firmware fixture")
            if mode == "module-link":
                (overlay / "example.conf").symlink_to("missing")
            if mode == "firmware-link":
                (firmware / "example.bin").symlink_to("missing")
            if mode == "runtime":
                runtime.mkdir()
                (runtime / "old").write_text("preserve")
            if mode == "runtime-link":
                runtime.symlink_to("/not-present")
            if mode == "missing-base":
                (root / BASE.lstrip("/") / "firmware").rmdir()
            if mode == "unknown-kernel":
                (root / "proc/sys/kernel/osrelease").write_text("not-the-reviewed-version\n")
            if mode == "changed-script":
                script.write_bytes(reviewed + b"\n# changed\n")
            if mode == "missing-script":
                script.unlink()
            if mode == "storage-link":
                (root / "storage").rmdir()
                (root / "storage").symlink_to("/not-present")
            if mode == "config-link":
                shutil.rmtree(root / "storage/.config")
                (root / "storage/.config").symlink_to("/not-present")
            if mode == "run-link":
                (root / "run").rmdir()
                (root / "run").symlink_to("/not-present")
            if mode == "not-dir":
                firmware.rmdir()
                firmware.write_text("not a directory")
            calls = root / "calls.jsonl"
            fixture_helper = tmp / "not-present" if mode == "missing-helper" else helper
            code = branch.replace("/bird-overlay-base.sh", str(fixture_helper)).replace("/sysroot", str(root))
            env = dict(os.environ, BIRD_OVERLAY_CALLS=str(calls),
                       BIRD_OVERLAY_ROOT=str(root),
                       BIRD_OVERLAY_BUSYBOX=str(busybox) if busybox else "",
                       BIRD_OVERLAY_LN_FAIL="1" if mode == "failed-link" else "0")
            result = subprocess.run([*shell, "-c", code], capture_output=True, env=env)
            assert result.returncode == 0, (mode, result.stderr)
            actions = [json.loads(line)[0] for line in calls.read_text().splitlines()]
            assert actions.count("chroot") == (0 if expected else 1), (mode, actions)
            if expected:
                assert actions == (["sha256sum", "ln"] if mode == "absent" else
                                   ["sha256sum", "ls", "ls", "ln"]), (mode, actions)
            if expected:
                assert runtime.is_symlink() and os.readlink(runtime) == BASE
            elif mode == "runtime":
                assert (runtime / "old").read_text() == "preserve"
            elif mode == "runtime-link":
                assert os.readlink(runtime) == "/not-present"
            else:
                assert not runtime.exists() and not runtime.is_symlink(), mode
    print(f"PASS: {len(modes)} generated overlay dispatch cases; "
          f"{'reviewed script digest matched' if upstream else 'synthetic digest fixture'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-script", type=Path)
    parser.add_argument("--busybox", type=Path)
    args = parser.parse_args()
    run(args.reviewed_script, args.busybox)
