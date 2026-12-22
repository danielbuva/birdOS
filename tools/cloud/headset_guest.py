#!/usr/bin/env python3
"""Play sound to a Bluetooth headset in an AArch64 guest, without root.

  headset_guest.py [TREE]   TREE is a PipeWire from pipewire_build.sh
                            instead of Ubuntu's 1.2.7

The guest has two adapters from BlueZ's emulator. birdOS's sound process and
its Bluetooth instance play a tone on one, and the same programs receive it on
the other (tools/system/check-headset.sh). SBC only. It says nothing about the
RTL8821CS radio, range, delay or a real headset. It writes to
kernel/work/headset-guest (about 2 GB); delete that when done.
"""
import shutil
import sys

import audio_guest as guest

PACKAGES, MODULES, INIT = guest.PACKAGES, guest.MODULES, guest.INIT
import bluetooth_guest as bluetooth  # noqa: E402  (it sets the three above for itself)

SYSTEM, LIB = guest.SYSTEM, guest.LIB
WORK = guest.WORK = bluetooth.WORK = guest.REPO / "kernel/work/headset-guest"
guest.PACKAGES = sorted({*PACKAGES, *guest.PACKAGES, "libspa-0.2-bluetooth"})
guest.MODULES = [m for m in (*MODULES, *guest.MODULES) if m != "snd-aloop"]
guest.INIT = INIT.replace("check-audio.sh", "check-headset.sh")


def main():
    if len(sys.argv) > 2 or sys.argv[1:2] in (["-h"], ["--help"]):
        raise SystemExit(__doc__)
    root = guest.fetch()
    (root / "usr/lib/modules/order").write_text(
        " ".join(m for m in guest.MODULES if (root / f"usr/lib/modules/{m}.ko").exists()))
    (root / "var/lib/bluetooth").mkdir(parents=True, exist_ok=True)
    (root / "etc/passwd").write_text("root:x:0:0::/storage:/bin/bash\n")
    (root / "etc/dbus-check.conf").write_text(bluetooth.DBUS)
    image, check = guest.compose(root, *sys.argv[1:])
    source = bluetooth.bluez()
    bluetooth.emulator(source, check / "check-headset-radio", SYSTEM / "check-headset-radio.c")
    libs = WORK / "libs"
    shutil.copy((root / LIB / "libpulse-simple.so.0").resolve(), libs / "libpulse-simple.so")
    guest.cc("-isystem", libs, "-o", check / "check-tone", SYSTEM / "check-tone.c",
             "-L", libs, "-Wl,--allow-shlib-undefined", "-lpulse-simple", "-lpulse")
    shutil.copy(SYSTEM / "check-headset.sh", check)
    out = guest.boot(image, check, counted=True)
    print(out)
    raise SystemExit("PASS headset" not in out)


if __name__ == "__main__":
    main()
