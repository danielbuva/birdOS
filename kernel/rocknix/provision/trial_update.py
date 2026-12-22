#!/usr/bin/env python3
"""Apply the A rehearsal on the running disposable trial via bird-card-sync."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct

import offline
from layout import BOOT_MIB, geometry, tables


def check_prefix(prefix, sectors=121561088, *, boot_mib=BOOT_MIB):
    offline.require(len(prefix) == 16 << 20 and
                    prefix[:512] == next(tables(geometry("A", sectors, boot_mib=boot_mib)))[1],
                    "wrong layout A partition map")
    offline.require(hashlib.sha256(prefix[8192:8192+offline.LOADER_BYTES]).hexdigest() == offline.LOADER,
                    "unsupported loader, check the installed image before choosing an OS bundle")
    return hashlib.sha256(prefix).digest()


def spare_prefix(capture):
    """A layout A lab image can reuse just the MBR and the checked loader."""
    offline.require(offline.regular(capture).stat().st_size == 16 << 20, "expected 16 MiB prefix")
    prefix = capture.read_bytes()
    # Layout A fills the remaining card with the second MBR partition.
    sectors = sum(struct.unpack_from("<II", prefix, 446 + 16 + 8))
    check_prefix(prefix, sectors)
    offline.require(not any(prefix[512:8192]) and not any(prefix[8192+offline.LOADER_BYTES:]),
                    "unexpected data outside loader")
    return prefix, prefix[8192:8192+offline.LOADER_BYTES], geometry("A", sectors)


def identify(sysroot, data, identity=None):
    check = offline.require
    check((data/"Bird/layout").read_text().strip() == offline.CONTRACT["layout"], "layout mismatch")
    check((sysroot/"proc/device-tree/compatible").read_bytes().split(b"\0")[0] ==
          offline.CONTRACT["model"].encode(), "wrong unit")
    disk = sysroot/"sys/block/mmcblk0"
    sectors = int((disk/"size").read_text())
    if identity is None:
        check(sectors == 121561088, "wrong card")
    else:
        # Independently supplied bench pins. Never enroll the connected card
        # or source any identity field from the update itself.
        check(sectors == identity["sectors"], "wrong card capacity")
        cid = bytes.fromhex((disk/"device/cid").read_text())
        sid_file, = (sysroot/"sys/bus/nvmem/devices").glob("*sid*/nvmem")
        with sid_file.open("rb") as source:
            sid = source.read(16)
        for name, value in (("card", cid), ("board", sid)):
            check(len(value) == 16 and len(set(value)) > 1 and
                  hashlib.sha256(value).hexdigest() == identity[name], "wrong " + name)
    boot_mib = BOOT_MIB if identity is None else identity.get("boot_mib", BOOT_MIB)
    start = geometry("A", sectors, boot_mib=boot_mib)["DATA"].start
    check((disk/"mmcblk0p2/start").read_text().strip() == str(start), "wrong p2")
    with (sysroot/"dev/mmcblk0").open("rb") as f:
        prefix = f.read(16 << 20)
    digest = check_prefix(prefix, sectors, boot_mib=boot_mib)
    if identity is not None:
        check(digest.hex() == identity["prefix"], "wrong boot prefix")
    return digest


def apply(action, bundle, public, helper, identity=None):
    data = Path("/storage/bird-data")
    original = identify(Path("/"), data, identity)
    tools = runpy.run_path(str(helper))
    offline.require(not tools["DEVICE_HOST_TEST"] and tools["DEVICE_FLASH"] == "/flash"
                    and tools["DEVICE_RUN"] == "/run/bird-card-sync", "unexpected card paths")
    with tools["DeviceCard"]() as card:
        flash = Path(card.view)
        active = offline.current(flash, data)
        offline.require("bird_release="+active["release"] in Path("/proc/cmdline").read_text().split(),
                        "boot the selected release first")
        offline.require(identify(Path("/"), data, identity) == original, "prefix changed before staging")
        tools["remount_flash"](True)
        try:
            card.make_writable()
            offline.install(flash, data, bundle, public, accept=action=="accept")
        finally:
            offline.require(tools["protect_flash"](), "reboot required for read-only flash")
            offline.require(identify(Path("/"), data, identity) == original, "prefix changed during update")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "accept"])
    parser.add_argument("--identity", type=Path, help="private lab board, card and prefix pins")
    for field in ("bundle", "public", "helper"):
        parser.add_argument(field, type=Path)
    args = vars(parser.parse_args())
    if args["identity"] is not None:
        args["identity"] = json.loads(offline.regular(args["identity"]).read_bytes())
        offline.require(isinstance(args["identity"], dict), "expected private lab pins")
    apply(**args)
