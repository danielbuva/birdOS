#!/usr/bin/env python3
"""Compare built-in and on-request kernel config diagnostics in disposable virt guests.

No device, card, network, production recipe, or automatic module load.
Inputs must be a matched control/candidate build and their resolved configs.
"""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
record = runpy.run_path(str(ROOT / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
INIT = r'''#!/bin/busybox sh
set -eu
b=/bin/busybox
fail() { echo "BIRD_IKCONFIG_FAIL $*"; $b poweroff -f; while :; do $b sleep 1; done; }
$b --install -s /bin || fail busybox
export PATH=/bin
mount -t devtmpfs dev /dev || fail dev
mount -t proc proc /proc || fail proc
mount -t sysfs sysfs /sys || fail sys
verify() {
    zcat /proc/config.gz >/actual || fail decompress
    cmp /actual /expected || fail config-bytes
    echo "BIRD_IKCONFIG $1"
}
if [ -e /module-mode ]; then
    [ ! -e /proc/config.gz ] || fail unexpectedly-built-in
    echo BIRD_IKCONFIG absent-before-request
    modprobe configs || fail load
    verify loaded
    modprobe -r configs || fail unload
    [ ! -e /proc/config.gz ] || fail lingering-proc
    echo BIRD_IKCONFIG absent-after-unload
    modprobe configs || fail reload
    verify reloaded
else
    verify built-in
fi
echo BIRD_IKCONFIG_DONE
poweroff -f
'''


def archive(busybox, config, release, module=None):
    data = b"".join(record(p, mode=0o040755) for p in ("bin", "dev", "proc", "sys"))
    data += record("bin/busybox", busybox.read_bytes(), 0o100755)
    data += record("init", INIT.encode(), 0o100755)
    data += record("expected", config.read_bytes())
    if module is not None:
        if not re.fullmatch(r"[A-Za-z0-9._+-]+", release):
            raise ValueError("invalid kernel release")
        base = f"lib/modules/{release}"
        for p in ("lib", "lib/modules", base, base + "/kernel"):
            data += record(p, mode=0o040755)
        data += record(base + "/kernel/configs.ko", module.read_bytes())
        data += record(base + "/modules.dep", b"kernel/configs.ko:\n")
        for name in ("modules.alias", "modules.symbols"):
            data += record(base + "/" + name)
        data += record("module-mode")
    data += record("TRAILER!!!")
    return gzip.compress(data + bytes(-len(data) % 512), mtime=0)


def verify_log(log, module=False):
    rows = log.replace("\r", "").splitlines()
    expected = (["absent-before-request", "loaded", "absent-after-unload", "reloaded"]
                if module else ["built-in"])
    got = [s.removeprefix("BIRD_IKCONFIG ") for s in rows if s.startswith("BIRD_IKCONFIG ")]
    if (got != expected or rows.count("BIRD_IKCONFIG_DONE") != 1
            or any("BIRD_IKCONFIG_FAIL" in x or "Kernel panic" in x for x in rows)):
        raise RuntimeError(f"diagnostic guest failed:\n{log[-5000:]}")
    if rows.index("BIRD_IKCONFIG_DONE") <= rows.index("BIRD_IKCONFIG " + expected[-1]):
        raise RuntimeError("diagnostic completion out of order")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("control_image", "control_config", "module_image", "module_config", "module", "busybox"):
        p.add_argument(name, type=Path)
    p.add_argument("release")
    p.add_argument("--work-parent", type=Path)
    a = p.parse_args()
    paths = [a.control_image, a.control_config, a.module_image, a.module_config, a.module, a.busybox]
    if any(not x.is_file() for x in paths):
        p.error("all inputs must be regular files")
    control = a.control_config.read_text().splitlines()
    candidate = a.module_config.read_text().splitlines()
    # Only the selected config value may change; compare whole resolved
    # configurations, not a list of desired options.
    if (control.count("CONFIG_IKCONFIG=y") != 1
            or candidate.count("CONFIG_IKCONFIG=m") != 1
            or "CONFIG_IKCONFIG_PROC=y" not in control
            or "CONFIG_MODULE_UNLOAD=y" not in control
            or [x if x != "CONFIG_IKCONFIG=y" else "CONFIG_IKCONFIG=m" for x in control] != candidate):
        p.error("expected exact matched config except IKCONFIG=y -> m, with module unload/proc enabled")
    before = [digest(x) for x in paths]
    with tempfile.TemporaryDirectory(prefix="bird-ikconfig-", dir=a.work_parent) as d:
        for label, k, c, mod in (("control", a.control_image, a.control_config, None),
                                  ("on-request", a.module_image, a.module_config, a.module)):
            initrd = Path(d) / (label + ".cpio.gz")
            initrd.write_bytes(archive(a.busybox, c, a.release, mod))
            args = [os.environ.get("QEMU_AARCH64", "qemu-system-aarch64"), "-machine", "virt,gic-version=3",
                    "-accel", "tcg", "-cpu", "cortex-a53", "-smp", "2", "-m", "256", "-nodefaults",
                    "-nographic", "-serial", "stdio", "-nic", "none", "-no-reboot", "-kernel", str(k.resolve()),
                    "-initrd", str(initrd), "-append", "rdinit=/init console=ttyAMA0 quiet panic=0"]
            if os.environ.get("QEMU_DATA"):
                args[1:1] = ["-L", os.environ["QEMU_DATA"]]
            run = subprocess.run(args, capture_output=True, text=True, timeout=60)
            if run.returncode:
                raise RuntimeError(run.stdout[-5000:] + run.stderr[-3000:])
            verify_log(run.stdout, mod is not None)
            print(f"{label}: diagnostic exact {digest(c)} (guest)", flush=True)
    if before != [digest(x) for x in paths]:
        raise RuntimeError("guest input files changed")


if __name__ == "__main__":
    main()
