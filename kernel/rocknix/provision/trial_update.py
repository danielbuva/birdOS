#!/usr/bin/env python3
"""Apply the A rehearsal on the running disposable trial via bird-card-sync."""
import argparse
import hashlib
from pathlib import Path
import runpy

import offline
from layout import geometry, tables


def check_prefix(prefix, expected):
    offline.require(len(prefix) == 16 << 20 and
                    prefix[:512] == next(tables(geometry("A", 121561088)))[1],
                    "wrong layout A partition map")
    digest = hashlib.sha256(prefix[8192:8192+411977]).hexdigest()
    offline.require(expected in offline.LOADERS and digest == expected,
                    "unsupported loader, check the installed image before choosing an OS bundle")
    return hashlib.sha256(prefix).digest()


def identify(sysroot, data):
    check = offline.require
    check((data/"Bird/layout").read_text().strip() == offline.CONTRACT["layout"], "layout mismatch")
    check((sysroot/"proc/device-tree/compatible").read_bytes().split(b"\0")[0] ==
          offline.CONTRACT["model"].encode(), "wrong unit")
    check((sysroot/"sys/block/mmcblk0/size").read_text().strip() == "121561088", "wrong card")
    check((sysroot/"sys/block/mmcblk0/mmcblk0p2/start").read_text().strip() == "294912", "wrong p2")
    with (sysroot/"dev/mmcblk0").open("rb") as f:
        prefix = f.read(16 << 20)
    return check_prefix(prefix, offline.CONTRACT["bootloader"])


def apply(action, bundle, public, helper):
    data = Path("/storage/bird-data")
    original = identify(Path("/"), data)
    tools = runpy.run_path(str(helper))
    offline.require(not tools["DEVICE_HOST_TEST"] and tools["DEVICE_FLASH"] == "/flash"
                    and tools["DEVICE_RUN"] == "/run/bird-card-sync", "unexpected card paths")
    with tools["DeviceCard"]() as card:
        flash = Path(card.view)
        active = offline.current(flash, data)
        offline.require("bird_release="+active["release"] in Path("/proc/cmdline").read_text().split(),
                        "boot the selected release first")
        offline.require(identify(Path("/"), data) == original, "prefix changed before staging")
        tools["remount_flash"](True)
        try:
            card.make_writable()
            offline.install(flash, data, bundle, public, accept=action=="accept")
        finally:
            offline.require(tools["protect_flash"](), "reboot required for read-only flash")
            offline.require(identify(Path("/"), data) == original, "prefix changed during update")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "accept"])
    parser.add_argument("--loader", choices=offline.LOADERS, default=offline.CONTROL)
    parser.add_argument("--boundary-trial", action="store_true")
    for field in ("bundle", "public", "helper"):
        parser.add_argument(field, type=Path)
    args = vars(parser.parse_args())
    offline.CONTRACT["bootloader"] = args.pop("loader")
    if args.pop("boundary_trial"):
        offline.CONTRACT["boundary_trial"] = True
    apply(**args)
