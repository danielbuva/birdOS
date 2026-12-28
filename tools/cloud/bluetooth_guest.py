#!/usr/bin/env python3
"""Pair a gamepad with birdOS's Bluetooth in an AArch64 guest, without root.

  bluetooth_guest.py check   exercise a classic HID controller
  bluetooth_guest.py le [0|4000|silent]  run all or one HID report map case
  bluetooth_guest.py link    two adapters: Play > Multiplayer's Bluetooth link

The guest is Ubuntu 25.04 with BlueZ 5.79, the version SYSTEM builds, and the
adapter and pad come from BlueZ's own emulator (check-bluetooth-pad.c). It says
nothing about the RTL8821CS radio, its firmware or range. It shares its
downloader and needs with audio_guest.py and writes to
kernel/work/bluetooth-guest (about 1.5 GB); delete that when done.
"""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

import audio_guest as guest

SYSTEM, LIB = guest.SYSTEM, guest.LIB
WORK = guest.WORK = guest.REPO / "kernel/work/bluetooth-guest"
guest.PACKAGES = """bash coreutils grep sed gawk busybox-static udev util-linux bluez dbus-daemon
    libdbus-1-dev""".split()
guest.MODULES = "af_alg algif_hash algif_skcipher ecb cmac bluetooth hci_vhci hid hid-generic hidp uhid".split()
guest.INIT = guest.INIT.replace("check-audio.sh", "check-bluetooth.sh").replace("audio.log", "bluetoothd.log")
SOURCE = ("https://archive.ubuntu.com/ubuntu/pool/main/b/bluez/bluez_5.79.orig.tar.gz",
          "e03e7bf3df2da7b0ba8d164051d34395bcd9b1e119f72e9b51a0deed77fd05ff")
DBUS = (
    '<busconfig><type>system</type><listen>unix:path=/run/dbus/system_bus_socket</listen><auth>EXTERNAL</auth>'
    '<policy context="default"><allow user="*"/><allow own="*"/><allow send_type="method_call"/>'
    '<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/></policy></busconfig>\n')


def bluez():
    tree = WORK / "bluez"
    if not tree.exists():
        archive = WORK / "bluez.tar.gz"
        with urllib.request.urlopen(SOURCE[0], timeout=120) as r:
            archive.write_bytes(r.read())
        if sha256(archive.read_bytes()).hexdigest() != SOURCE[1]:
            raise SystemExit("unexpected BlueZ source")
        with tarfile.open(archive) as tar:
            tar.extractall(WORK / "unpack", filter="data")
        next((WORK / "unpack").iterdir()).rename(tree)
        archive.unlink()
    return tree


def emulator(source, output, program):
    """Build a program on BlueZ's emulated adapters."""
    subprocess.run(
        ["aarch64-linux-gnu-gcc", "-w", "-static", "-O1", "-ffunction-sections", "-Wl,--gc-sections", "-D_GNU_SOURCE", '-DVERSION="5.79"',
         "-I", source, "-I", source / "lib", "-o", output, program,
         *(source / "emulator" / f"{n}.c" for n in ("btdev", "smp", "vhci")),
         *(source / "src/shared" / f"{n}.c" for n in (
             "mainloop", "mainloop-notify", "io-mainloop", "timeout-mainloop", "util", "queue", "crypto",
             "ecc")),
         *(source / "lib" / f"{n}.c" for n in ("bluetooth", "hci", "uuid"))], check=True)


def compose(root):
    image, tree = WORK / "root.img", WORK / "tree"
    shutil.rmtree(tree, ignore_errors=True)
    guest.run("cp", "-a", root, tree)
    for d in ("dev", "proc", "sys", "run", "tmp", "storage", "var/lib/bluetooth"):
        (tree / d).mkdir(parents=True, exist_ok=True)
    for name in ("pidof", "chmod", "dmesg", "setsid", "tail"):
        if not (tree / "usr/bin" / name).exists():
            (tree / "usr/local/bin" / name).symlink_to("/usr/bin/busybox")
    # The configuration edits SYSTEM makes, from its own recipe.
    for line in (SYSTEM / "console.sh").read_text().splitlines():
        if line.startswith("sed -i") and "etc/bluetooth/" in line:
            subprocess.run(["sh", "-ec", line], cwd=tree, check=True)
    config = tree / "usr/config/system/configs"
    config.mkdir(parents=True)
    (config / "system.cfg").write_text("audio.volume=70\n")
    (tree / "etc/profile").write_text(
        "J_CONF=/storage/.config/system/configs/system.cfg\n" + (SYSTEM / "retroarch-settings.sh").read_text())
    (tree / "etc/passwd").write_text("root:x:0:0::/storage:/bin/bash\n")
    (tree / "etc/dbus-check.conf").write_text(DBUS)
    (tree / "init").write_text(guest.INIT)
    (tree / "init").chmod(0o755)
    check = WORK / "check"
    shutil.rmtree(check, ignore_errors=True)
    check.mkdir()
    libs = WORK / "libs"
    shutil.rmtree(libs, ignore_errors=True)
    libs.mkdir()
    shutil.copy((tree / LIB / "libdbus-1.so.3").resolve(), libs / "libdbus-1.so")
    guest.cc("-I", tree / "usr/include/dbus-1.0", "-I", tree / LIB / "dbus-1.0/include",
             "-I", guest.REPO / "launcher",
             "-o", check / "bird-bluetooth", SYSTEM / "bird-bluetooth.c",
             "-L", libs, "-Wl,--allow-shlib-undefined", "-ldbus-1")
    emulator(bluez(), check / "check-bluetooth-pad", SYSTEM / "check-bluetooth-pad.c")
    emulator(bluez(), check / "check-bluetooth-air", SYSTEM / "check-bluetooth-air.c")
    for name in ("bird-linkd", "bird-linkprobe"):
        guest.cc("-static", "-o", check / name, SYSTEM / f"{name}.c")
    shutil.copy(SYSTEM / "check-bluetooth.sh", check)
    image.unlink(missing_ok=True)
    guest.run("mke2fs", "-q", "-t", "ext4", "-d", tree, "-E", "root_owner=0:0", image, "700M",
              stdout=subprocess.DEVNULL)
    shutil.rmtree(tree)
    return image, check


def main():
    argv = sys.argv[1:]
    responses = ("0", "4000", "silent")
    if argv not in (["check"], ["link"], ["le"], *(["le", r] for r in responses)):
        raise SystemExit(__doc__)
    image, check = compose(guest.fetch())
    if argv[0] in ("check", "link"):
        out = guest.boot(image, check, argv[0])
        print(out)
        raise SystemExit("PASS bluetooth" not in out)
    results = []
    for response in argv[1:] or responses:
        print(f"--- LE report map response: {response} ---", flush=True)
        out = guest.boot(image, check, "le", response)
        print(out, flush=True)
        results.append("PASS bluetooth LE" in out)
        # A failed control makes the fault cases uninterpretable.
        if response == "0" and not results[-1]:
            break
    raise SystemExit(not all(results))


if __name__ == "__main__":
    main()
