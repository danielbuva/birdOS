#!/usr/bin/env python3
"""Check the selector's terminal counts with the actual Tier 1 kernel."""
import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
record = runpy.run_path(str(ROOT / "trim/test-lean-initramfs.py"))["record"]
selector = (ROOT / "stock-root/extlinux.conf").read_text()
args, = (line.split()[1:] for line in selector.splitlines() if line.strip().startswith("APPEND "))
limits = [arg for arg in args if arg.startswith(("pty.legacy_count=", "8250.nr_uarts="))]
assert sorted(limits) == ["8250.nr_uarts=2", "pty.legacy_count=0"]

authority = dict(line.split("\t", 1) for line in (ROOT / "source-kernel-trim1-lz4.tsv").read_text().splitlines())
image = next((path for path in (ROOT.parent / "work").glob("rocknix-source-trim1-*-a/build/Image")
              if path.stat().st_size == int(authority["raw-kernel-bytes"])
              and hashlib.sha256(path.read_bytes()).hexdigest() == authority["raw-kernel-sha256"]), None)
if image is None or not shutil.which("qemu-system-aarch64"):
    print("SKIP: terminal registration needs the pinned Tier 1 Image and qemu-system-aarch64")
    raise SystemExit(77)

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
    archive.write_bytes(record("check", script, 0o100755) + record("TRAILER!!!"))
    subprocess.run(["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
                    "-m", "512", "-smp", "2", "-nodefaults", "-nographic", "-nic", "none",
                    "-kernel", str(image), "-initrd", str(archive),
                    "-append", "rdinit=/check panic=0 quiet " + " ".join(limits)],
                   check=True, timeout=15, stdin=subprocess.DEVNULL)
print("ok - Tier 1 retains consoles, two UART slots and working Unix98 PTYs without legacy pairs")
