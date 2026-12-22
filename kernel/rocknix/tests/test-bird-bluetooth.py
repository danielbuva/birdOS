#!/usr/bin/env python3
"""The birdOS Bluetooth switch: names, addresses, the saved setting and bonds
on the host, and the build recipe it depends on. Pairing and a controller run
in a guest: tools/cloud/bluetooth_guest.py."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[3]
SYSTEM = REPO / "tools/system"
HERE = Path(__file__).resolve().parent

with tempfile.TemporaryDirectory() as tmp:
    probe = Path(tmp) / "probe"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", SYSTEM, "-o", probe,
                    HERE / "bird-bluetooth-host.c"], check=True)
    subprocess.run([probe], cwd=tmp, check=True)

console = (SYSTEM / "console.sh").read_text()
assert "-o usr/bin/bird-bluetooth /recipe/bird-bluetooth.c -ldbus-1" in console
# Classic controllers stay on the kernel's HIDP. Low Energy ones need uhid.
assert "grep -qx UserspaceHID=false etc/bluetooth/input.conf" in console
trim = (REPO / "kernel/rocknix/trim/expected/tier1-none.config").read_text()
assert re.search(r"^CONFIG_BT_HIDP=m$", trim, re.M)
# The radio's driver must not load at boot, so the switch has to load it.
assert "'blacklist hci_uart' >usr/lib/modprobe.d/bird-bluetooth.conf" in console
assert "scripts/config --module UHID" in (SYSTEM / "kernel.sh").read_text()
assert re.search(r'"modprobe", "uhid".*?"modprobe", "hci_uart".*?unit\("start", "bluetooth"\)',
                 (SYSTEM / "bird-bluetooth.c").read_text(), re.S)
# The one resident helper is gone, so nothing may ask for it.
for name in ("console.sh", "wrapper.py", "check-system.py", "sources"):
    text = (SYSTEM / name).read_text()
    assert not re.search(r"rocknix-bluetooth|bluetooth-agent|dbussy", text), name
# The audio service it starts is the one bird-init knows.
# Off takes the radio down, and never unloads a driver that has no adapter.
assert re.search(r'if \(!access\(UART_ADAPTER, F_OK\)\)\s*failed \|= run\([^;]*"modprobe", "-r", "hci_uart"',
                 (SYSTEM / "bird-bluetooth.c").read_text())
# Left off, start only holds the chip's enable low.
assert re.search(r'return start\(\);\s*hold_radio_off\(\);', (SYSTEM / "bird-bluetooth.c").read_text())
service = re.search(r'unit\("start", "(wireplumber[^"]*)"', (SYSTEM / "bird-bluetooth.c").read_text())[1]
assert f'.name = "{service}"' in (SYSTEM / "bird-init.h").read_text()
print("PASS bird-bluetooth")
