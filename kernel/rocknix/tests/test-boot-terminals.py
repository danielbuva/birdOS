#!/usr/bin/env python3
"""Check the selector's terminal counts with the independent kernel."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
record = runpy.run_path(str(ROOT / "trim/test-lean-initramfs.py"))["record"]
parser = argparse.ArgumentParser()
parser.add_argument("--guest", nargs=2, type=Path, metavar=("BOOT", "FIXTURE"))
opts = parser.parse_args()
card = opts.guest[1] / "card" if opts.guest else ROOT / "stock-root"
selector = (card / ("extlinux/extlinux.conf" if opts.guest else "extlinux.conf")).read_text()
args, = (line.split()[1:] for line in selector.splitlines() if line.strip().startswith("APPEND "))
limits = [arg for arg in args if arg.startswith(("pty.legacy_count=", "8250.nr_uarts="))]
assert sorted(limits) == ["8250.nr_uarts=2", "pty.legacy_count=0"]

if not opts.guest:
    print("ok - selector terminal limits (guest registration runs in boot-test)")
    raise SystemExit(0)

boot, _ = opts.guest
image = boot / "linux/Image"
base = (boot / "early/base.cpio.gz").read_bytes()

# A failed assertion leaves PID 1 stopped. Only a successful guest powers off.
script = b"""#!/usr/bin/sh
set -eu
B=/usr/bin/busybox
"$B" mount -t devtmpfs devtmpfs /dev
"$B" mkdir -p /sys /dev/pts
"$B" mount -t sysfs sysfs /sys
[ -c /dev/tty0 ]
[ -c /dev/tty1 ]
[ -c /dev/tty9 ]
[ -c /dev/ptmx ]
[ ! -e /dev/ptyp0 ]
[ ! -e /dev/ttyp0 ]
[ "$("$B" cat /sys/module/8250/parameters/nr_uarts)" = 2 ]
"$B" mount -t devpts devpts /dev/pts
exec 7<>/dev/ptmx
[ -c /dev/pts/0 ]
exec 7>&-
"$B" umount /dev/pts
exec "$B" poweroff -f
"""
with tempfile.TemporaryDirectory() as tmp:
    archive = Path(tmp) / "terminals.cpio"
    archive.write_bytes(base + bytes(-len(base) % 512) + record("check", script, 0o100755) + record("TRAILER!!!"))
    subprocess.run(["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
                    "-m", "512", "-smp", "2", "-nodefaults", "-nographic", "-nic", "none",
                    "-kernel", str(image), "-initrd", str(archive),
                    "-append", "rdinit=/check panic=0 quiet " + " ".join(limits)],
                   check=True, timeout=15, stdin=subprocess.DEVNULL)
print("ok - independent kernel retains consoles, two UART slots and working Unix98 PTYs without legacy pairs")
