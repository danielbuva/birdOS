#!/usr/bin/env python3
"""The birdOS Bluetooth switch: names, addresses, the saved setting and bonds
on the host, and the build recipe it depends on. Pairing and a controller run
in a guest: tools/cloud/bluetooth_guest.py."""
import os
from pathlib import Path
import platform
import re
import struct
import subprocess
from host_wait import process_read, process_wait
import tempfile
import time

REPO = Path(__file__).resolve().parents[3]
SYSTEM = REPO / "tools/system"
HERE = Path(__file__).resolve().parent


def screen_test(tmp, dbus_flags):
    """Tools > Bluetooth with Bluetooth off: the first frame, D-pad and B, on a
    file for a panel and a FIFO for the pad. Linux only: it preloads a shim."""
    if platform.system() != "Linux":
        print("skip - Bluetooth screen: needs LD_PRELOAD on Linux")
        return
    cc = os.environ.get("CC", "clang")
    program, shim = tmp / "bird-bluetooth", tmp / "shim.so"
    subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", *dbus_flags,
                    "-I", REPO / "launcher", "-o", program, SYSTEM / "bird-bluetooth.c", "-ldbus-1"], check=True)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", "-I", REPO / "launcher",
                    "-o", shim, HERE / "bird-bluetooth-screen-shim.c", "-ldl"], check=True)
    fb, pad = tmp / "fb", tmp / "pad"
    fb.write_bytes(bytes(720 * 480 * 4))
    os.mkfifo(pad)
    env = dict(os.environ, LD_PRELOAD=str(shim), FAKE_FB=str(fb), FAKE_PAD=str(pad))
    child = subprocess.Popen([program, "screen"], env=env, cwd=tmp, stderr=subprocess.PIPE)
    writer = os.open(pad, os.O_WRONLY)

    def pixel(x, y):
        data = fb.read_bytes()
        return int.from_bytes(data[(y * 720 + x) * 4:(y * 720 + x) * 4 + 4], "little")

    def settle(want, x, y):
        for _ in range(100):
            if pixel(x, y) == want:
                return True
            time.sleep(0.02)
        return False

    def press(code):
        event = struct.Struct("@llHHi")
        os.write(writer, event.pack(0, 0, 1, code, 1) + event.pack(0, 0, 0, 0, 0))

    paper, panel = 0x00efe2d9, 0x00240a12
    try:
        # The switch row is selected and the Pair row is not; no settings file means off.
        assert settle(paper, 90, 123) and pixel(90, 173) == panel, "first frame"
        press(545)                              # D-pad down
        assert settle(paper, 90, 173) and pixel(90, 123) == panel, "down did not move"
        press(544)                              # D-pad up wraps over two rows
        assert settle(paper, 90, 123), "up did not move"
        press(304)                              # B, the printed B
        assert child.wait(timeout=5) == 0, process_read(child, child.stderr.read, "Bluetooth probe stderr EOF", 5)
    finally:
        os.close(writer)
        if child.poll() is None:
            child.kill()
            process_wait(child, "killed Bluetooth probe exit")


def switch_test(tmp, dbus_flags):
    """The start-up's "start" and a person's "off" at once: off stays off."""
    program, settings, log, bins = tmp / "switch", tmp / "system.cfg", tmp / "log", tmp / "bins"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-O1", *dbus_flags, "-I", REPO / "launcher",
                    f'-DBIRD_SETTINGS="{settings}"', f'-DBIRD_SWITCH_LOCK="{tmp}/lock"', f'-DBIRD_BONDS="{tmp}/bonds"',
                    "-o", program, SYSTEM / "bird-bluetooth.c", "-ldbus-1"], check=True)
    bins.mkdir()
    stubs = {"bash": f'[ "$1" != -c ] || echo "controllers.bluetooth.enabled=$4" >"{settings}"',
             "modprobe": f'echo "$@" >>"{log}"; [ "$1" = -r ] || sleep .3', "systemctl": f'echo "$@" >>"{log}"'}
    for name, text in stubs.items():
        (bins / name).write_text(f"#!/bin/sh\n{text}\n")
        (bins / name).chmod(0o755)
    env = dict(os.environ, PATH=f"{bins}:{os.environ['PATH']}")
    settings.write_text("controllers.bluetooth.enabled=1\n")
    start = subprocess.Popen([program, "start"], env=env)
    end = time.monotonic() + 5
    while not log.exists() and time.monotonic() < end:
        time.sleep(.01)
    subprocess.run([program, "off"], env=env, check=True)
    assert start.wait(timeout=10) == 0
    did = log.read_text().splitlines()
    assert did.index("start bluetooth") < did.index("stop bluetooth"), did
    # And the other way round: what waits looks at the switch only then.
    log.unlink()
    subprocess.run([program, "start"], env=env, check=True)
    assert not log.exists(), log.read_text()


with tempfile.TemporaryDirectory() as tmp:
    probe = Path(tmp) / "probe"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", SYSTEM, "-o", probe,
                    HERE / "bird-bluetooth-host.c"], check=True)
    subprocess.run([probe], cwd=tmp, check=True)

    # The whole program, screen included, where the host has libdbus.
    dbus = subprocess.run(["pkg-config", "--cflags", "dbus-1"], capture_output=True, text=True)
    if dbus.returncode == 0:
        subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-fsyntax-only", *dbus.stdout.split(), "-I", REPO / "launcher",
                        SYSTEM / "bird-bluetooth.c"], check=True)
        screen_test(Path(tmp), dbus.stdout.split())
        switch_test(Path(tmp), dbus.stdout.split())
    else:
        print("skip - bird-bluetooth.c compile and screen: no libdbus headers on this host")

console = (SYSTEM / "console.sh").read_text()
assert "-I/contract -I/kit/launcher \\\n    -o usr/bin/bird-bluetooth /recipe/bird-bluetooth.c -ldbus-1" in console
# Settings > Network > Bluetooth: the launcher's handoff reaches the screen, which is the
# same program, so nothing new is resident or started at boot.
menu = (REPO / "launcher/menu.generated.h").read_text()
assert "#define ACTION_BLUETOOTH 18" in menu and "MENU_KIND_OPEN, ACTION_BLUETOOTH," in menu
supervisor = (REPO / "kernel/rocknix/stock-root/supervisor.sh").read_text()
assert "BLUETOOTH=/usr/bin/bird-bluetooth" in supervisor and '"$BLUETOOTH" screen' in supervisor
source = (SYSTEM / "bird-bluetooth.c").read_text()
assert re.search(r'!strcmp\(command, "screen"\) && !arg\)\s*return screen\(\);', source)
# Idle, the screen sleeps until a press or a BlueZ signal.
assert "poll(p, 2, -1)" in source
# A pairing started from the screen leaves no agent behind.
assert re.search(r"int failed = pair\(NULL, 60\);.*?unregister_agent\(\);", source, re.S)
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
