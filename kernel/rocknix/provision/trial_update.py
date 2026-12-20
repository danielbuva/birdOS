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

LOADER_BYTES = 411977

# Recognition is diagnostic only, not admission to offline.LOADERS.
# See the private package record in kernel/uboot-fast/jump/README.md.
B_CANDIDATES = (
    (466433, "64155294f73f25b9423a4688f15e2dd5882bd7821483bd7351048954864d804a"),
    (474169, "7b370b2a2bdb219bb90ab6a7870e94a90a6de09a2876b8361fdedc2999557a7a"),
)


def check_prefix(prefix, expected, sectors=121561088, *, boot_mib=BOOT_MIB):
    offline.require(len(prefix) == 16 << 20 and
                    prefix[:512] == next(tables(geometry("A", sectors, boot_mib=boot_mib)))[1],
                    "wrong layout A partition map")
    digest = hashlib.sha256(prefix[8192:8192+LOADER_BYTES]).hexdigest()
    if expected not in offline.LOADERS or digest != expected:
        for size, blocked in B_CANDIDATES:
            offline.require(hashlib.sha256(prefix[8192:8192+size]).hexdigest() != blocked,
                            f"experimental loader {blocked[:8]} has no signed OS update path")
        offline.require(False, "unsupported loader, check the installed image before choosing an OS bundle")
    return hashlib.sha256(prefix).digest()


def spare_prefix(capture, expected):
    """A layout A lab image can reuse just the MBR and the checked loader."""
    offline.require(offline.regular(capture).stat().st_size == 16 << 20, "expected 16 MiB prefix")
    prefix = capture.read_bytes()
    # Layout A fills the remaining card with the second MBR partition.
    sectors = sum(struct.unpack_from("<II", prefix, 446 + 16 + 8))
    check_prefix(prefix, expected, sectors)
    offline.require(not any(prefix[512:8192]) and not any(prefix[8192+LOADER_BYTES:]),
                    "unexpected data outside loader")
    return prefix, prefix[8192:8192+LOADER_BYTES], geometry("A", sectors)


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
    digest = check_prefix(prefix, offline.CONTRACT["bootloader"], sectors, boot_mib=boot_mib)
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
    parser.add_argument("--loader", choices=offline.LOADERS, default=offline.CONTROL)
    parser.add_argument("--boundary-trial", action="store_true")
    parser.add_argument("--identity", type=Path, help="private lab board, card and prefix pins")
    for field in ("bundle", "public", "helper"):
        parser.add_argument(field, type=Path)
    args = vars(parser.parse_args())
    if args["identity"] is not None:
        args["identity"] = json.loads(offline.regular(args["identity"]).read_bytes())
        offline.require(isinstance(args["identity"], dict), "expected private lab pins")
    offline.CONTRACT["bootloader"] = args.pop("loader")
    if args.pop("boundary_trial"):
        offline.CONTRACT["boundary_trial"] = True
    apply(**args)
