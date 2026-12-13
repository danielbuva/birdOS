#!/usr/bin/env python3
"""Let the device's Linux kernel write the BIRD card, not macOS.

macOS's FAT writers can give two files on BIRD the same 8.3 short name; the
next boot's fsck then renames an intact file and release verification fails.
This tool keeps the Mac away from BIRD writes entirely:

1. ``pull`` copies the device's BIRD partition (and, for development builds, a
   names-only view of BIRD-DATA's catalog plus Bird/boot-state) over USB SSH
   into a local mirror. Only changed files are transferred.
2. The ordinary deploy tools run against that mirror instead of /Volumes/BIRD.
3. ``push`` compares the mirror with what was pulled and sends only the
   difference. The device stages every new file on BIRD, renames them into
   place in a crash-safe order, syncs, re-reads them from the card, and checks
   the whole partition for duplicate short names.

The same file runs on the device (``device-*`` commands), so the Mac and the
device always agree on the protocol. Standard library only, Python 3.7+.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import fcntl
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import time

PROTOCOL = 1
SELECTOR = "extlinux/extlinux.conf"
BASE_SELECTOR = "bird-dev/base-selector.conf"
STAGING = ".bird-card-incoming"
RELEASE_RE = re.compile(r"/bird-releases/([A-Za-z0-9][A-Za-z0-9._-]{0,63})/")

# Device layout (see DEV_WORKFLOW.md, "Writing the card from the device").
DEVICE_FLASH = os.environ.get("BIRD_CARD_FLASH", "/flash")
DEVICE_PARTITION = os.environ.get("BIRD_CARD_PARTITION", "/dev/mmcblk0p1")
DEVICE_DATA = os.environ.get("BIRD_CARD_DATA", "/run/bird-data")
DEVICE_RUN = os.environ.get("BIRD_CARD_RUN", "/run/bird-card-sync")
DEVICE_SCRIPT = DEVICE_RUN + "/bird-card-sync.py"
# Host tests point these at plain directories and skip mount(2).
DEVICE_HOST_TEST = os.environ.get("BIRD_CARD_HOST_TEST", "0") == "1"

# BIRD-DATA content the development tool may change. Everything else that is
# mirrored from BIRD-DATA is a names-only catalog view and must not change.
DATA_CONTENT_PREFIXES = ("Bird/boot-state/",)
CART_PACK = "Bird/themes/cart.birdtheme"
DATA_NAME_ROOTS = ("ROMS", "MEDIA")

MS_RDONLY = 1
MS_REMOUNT = 32
MS_NOATIME = 1024
MS_BIND = 4096


class Failure(Exception):
    pass


class CallFailure(Failure):
    def __init__(self, number: int, message: str) -> None:
        super().__init__(message)
        self.number = number


def fail(message: str) -> None:
    raise Failure(message)


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_relative(relative: str) -> str:
    if (
        not relative
        or relative.startswith("/")
        or "\\" in relative
        or "\0" in relative
        or any(part in ("", ".", "..") for part in relative.split("/"))
    ):
        fail("unsafe card path: %r" % relative)
    return relative


def is_dot_underscore(relative: str) -> bool:
    return relative.rsplit("/", 1)[-1].startswith("._")


# ---------------------------------------------------------------------------
# Inventories
#
# An inventory maps a card-relative path to ("d",) for a directory or
# ("f", size, sha256) for a regular file. Names-only entries use sha "-".


def walk_tree(root: str, hashes: bool = True, skip_top: tuple = ()) -> dict:
    result = {}
    for current, dirs, files in os.walk(root):
        relative_dir = os.path.relpath(current, root)
        relative_dir = "" if relative_dir == "." else relative_dir.replace(os.sep, "/")
        if not relative_dir:
            dirs[:] = [name for name in dirs if name not in skip_top]
            files = [name for name in files if name not in skip_top]
        dirs.sort()
        for name in list(dirs):
            path = os.path.join(current, name)
            relative = relative_dir + "/" + name if relative_dir else name
            info = os.lstat(path)
            if not stat.S_ISDIR(info.st_mode):
                fail("card contains a link or special node: %s" % relative)
            result[relative] = ("d",)
        for name in sorted(files):
            path = os.path.join(current, name)
            relative = relative_dir + "/" + name if relative_dir else name
            info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode):
                fail("card contains a link or special node: %s" % relative)
            result[relative] = ("f", info.st_size, sha256_file(path) if hashes else "-")
    return result


def data_inventory(root: str, cart_theme: bool = False) -> dict:
    """What a development build reads from BIRD-DATA, and nothing more."""
    result = {}
    for top in ("Bird", "Bird/boot-state"):
        if os.path.isdir(os.path.join(root, top)):
            result[top] = ("d",)
    boot_state = os.path.join(root, "Bird/boot-state")
    if os.path.isdir(boot_state):
        for relative, entry in walk_tree(boot_state).items():
            result["Bird/boot-state/" + relative] = entry
    if cart_theme:
        for relative in ("Bird", "Bird/themes", CART_PACK):
            entry = current_entry(root, relative)
            if entry is None:
                break
            if entry[0] != ("f" if relative == CART_PACK else "d"):
                fail("unsafe cartridge shelf path: %s" % relative)
            result[relative] = entry
    for top in DATA_NAME_ROOTS:
        base = os.path.join(root, top)
        if not os.path.isdir(base):
            continue
        result[top] = ("d",)
        for relative, entry in walk_names(base, top).items():
            result[top + "/" + relative] = entry
    return result


def walk_names(base: str, top: str) -> dict:
    result = {}
    for current, dirs, files in os.walk(base):
        relative_dir = os.path.relpath(current, base)
        relative_dir = "" if relative_dir == "." else relative_dir.replace(os.sep, "/")
        # PortMaster game folders hold thousands of runtime files that the
        # catalog never reads; only ROMS/Ports/* itself matters.
        if top == "ROMS" and relative_dir.split("/")[0].casefold() == "ports" and "/" in relative_dir:
            dirs[:] = []
            continue
        dirs.sort()
        for name in dirs + files:
            path = os.path.join(current, name)
            relative = relative_dir + "/" + name if relative_dir else name
            info = os.lstat(path)
            if stat.S_ISDIR(info.st_mode):
                result[relative] = ("d",)
            elif stat.S_ISREG(info.st_mode):
                result[relative] = ("f", 0, "-")
            # Anything else is reported by the catalog tool itself.
    return result


def encode_inventory(inventory: dict) -> list:
    return [[path] + list(entry) for path, entry in sorted(inventory.items())]


def decode_inventory(rows: list) -> dict:
    result = {}
    for row in rows:
        path = safe_relative(row[0])
        if row[1] == "d":
            result[path] = ("d",)
        elif row[1] == "f":
            result[path] = ("f", int(row[2]), str(row[3]))
        else:
            fail("bad inventory row: %r" % (row,))
    return result


# ---------------------------------------------------------------------------
# Device side


def libc_call(name: str, *args) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    if getattr(libc, name)(*args) != 0:
        number = ctypes.get_errno()
        raise CallFailure(number, "%s failed: %s" % (name, os.strerror(number)))


def remount_flash(writable: bool) -> None:
    if DEVICE_HOST_TEST:
        return
    # BusyBox reports success for remount,rw here but leaves the vfat
    # superblock read-only, so call mount(2) directly like bird-usb-link.sh.
    flags = MS_REMOUNT | MS_NOATIME | (0 if writable else MS_RDONLY)
    libc_call("mount", None, DEVICE_FLASH.encode(), None, flags, None)


def protect_flash() -> bool:
    """Return BIRD to read-only; False if it must wait for the reboot.

    Replacing a program of the running release leaves its old bytes open but
    unlinked, and Linux refuses a read-only remount (EBUSY) until that program
    exits. The update itself is already synced, so that is not a failure.
    """
    os.sync()
    try:
        remount_flash(False)
    except CallFailure as error:
        if error.number != errno.EBUSY:
            raise
        return False
    return True


class DeviceCard:
    """The raw BIRD partition, without the release bind mounts over /flash."""

    def __init__(self) -> None:
        self.view = DEVICE_FLASH if DEVICE_HOST_TEST else DEVICE_RUN + "/p1"
        self.lock_handle = None

    def __enter__(self) -> "DeviceCard":
        os.makedirs(DEVICE_RUN, exist_ok=True)
        self.lock_handle = open(DEVICE_RUN + "/lock", "w")
        try:
            fcntl.flock(self.lock_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fail("another card write is running on the device")
        if not DEVICE_HOST_TEST:
            self.unbind()
            os.makedirs(self.view, exist_ok=True)
            # Non-recursive bind: /flash/bird, /flash/SYSTEM and
            # /flash/mount-storage.sh are bind mounts over the partition.
            libc_call("mount", DEVICE_FLASH.encode(), self.view.encode(), None, MS_BIND, None)
        return self

    def make_writable(self) -> None:
        """Clear the read-only flag the bind copied from /flash."""
        if DEVICE_HOST_TEST:
            return
        libc_call("mount", None, self.view.encode(), None, MS_REMOUNT | MS_BIND | MS_NOATIME, None)

    def unbind(self) -> None:
        if DEVICE_HOST_TEST:
            return
        libc = ctypes.CDLL(None, use_errno=True)
        while os.path.ismount(self.view):
            if libc.umount2(self.view.encode(), 0) != 0:
                fail("could not release %s: %s" % (self.view, os.strerror(ctypes.get_errno())))

    def __exit__(self, *exc) -> None:
        try:
            self.unbind()
        finally:
            if self.lock_handle is not None:
                self.lock_handle.close()


def device_inventory(args: argparse.Namespace) -> int:
    with DeviceCard() as card:
        bird = walk_tree(card.view, skip_top=(STAGING,))
        space = os.statvfs(card.view)
    data = data_inventory(DEVICE_DATA, args.cart_theme) if args.data else {}
    json.dump(
        {
            "protocol": PROTOCOL,
            "bird": encode_inventory(bird),
            "data": encode_inventory(data),
            "bird_free": space.f_bavail * space.f_frsize,
            "bird_cluster": space.f_bsize,
        },
        sys.stdout,
    )
    return 0


def device_tar(args: argparse.Namespace) -> int:
    request = json.load(sys.stdin)
    out = sys.stdout.buffer
    with DeviceCard() as card:
        roots = {"bird": card.view, "data": DEVICE_DATA}
        with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as archive:
            for volume, relative in request["files"]:
                path = os.path.join(roots[volume], safe_relative(relative))
                info = os.lstat(path)
                if not stat.S_ISREG(info.st_mode):
                    fail("not a regular file on the card: %s" % relative)
                member = tarfile.TarInfo(volume + "/" + relative)
                member.size = info.st_size
                member.mode = 0o644
                with open(path, "rb") as handle:
                    archive.addfile(member, handle)
    out.flush()
    return 0


def current_entry(root: str, relative: str):
    path = os.path.join(root, relative)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISDIR(info.st_mode):
        return ("d",)
    if stat.S_ISREG(info.st_mode):
        return ("f", info.st_size, sha256_file(path))
    fail("card contains a link or special node: %s" % relative)


def same_entry(expected, actual) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if expected[0] == "d" or actual[0] == "d":
        return expected[0] == actual[0]
    return tuple(expected) == tuple(actual)


def fsync_path(path: str) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    except OSError as error:
        # Some FAT directory handles reject fsync; the final sync covers them.
        if error.errno not in (errno.EINVAL, errno.EROFS):
            raise
    finally:
        os.close(descriptor)


def drop_caches() -> None:
    if DEVICE_HOST_TEST:
        return
    os.sync()
    with open("/proc/sys/vm/drop_caches", "w") as handle:
        handle.write("3\n")


def write_order(plan: dict) -> list:
    """Payload first, completion markers and dev metadata next, selector last."""

    def rank(item) -> tuple:
        volume, relative = item["volume"], item["path"]
        if volume == "bird" and relative == SELECTOR:
            return (3, relative)
        if relative.rsplit("/", 1)[-1] == ".complete" or relative.startswith("bird-dev/"):
            return (2, relative)
        if volume == "data":
            return (1, relative)
        return (0, relative)

    return sorted(plan["writes"], key=rank)


def device_apply(args: argparse.Namespace) -> int:
    started = time.monotonic()
    archive = tarfile.open(fileobj=sys.stdin.buffer, mode="r|")
    first = archive.next()
    if first is None or first.name != "plan.json":
        fail("card update does not start with its plan")
    plan = json.loads(archive.extractfile(first).read().decode("utf-8"))
    if plan.get("protocol") != PROTOCOL:
        fail("card update protocol mismatch; update birdOS tools on both sides")
    for item in plan["writes"] + plan["deletes"] + plan["mkdirs"]:
        safe_relative(item["path"])
        if item["volume"] == "data" and not item["path"].startswith(DATA_CONTENT_PREFIXES):
            if item["path"] == CART_PACK and item in plan["writes"]:
                for parent in ("Bird", "Bird/themes"):
                    if current_entry(DEVICE_DATA, parent) not in (None, ("d",)):
                        fail("unsafe cartridge shelf directory: %s" % parent)
            elif not (item in plan["mkdirs"] and item["path"] in ("Bird", "Bird/boot-state", "Bird/themes")):
                fail("refusing BIRD-DATA change outside Bird/boot-state: %s" % item["path"])
        if item["path"] == STAGING or item["path"].startswith(STAGING + "/"):
            fail("plan names the staging directory")

    with DeviceCard() as card:
        roots = {"bird": card.view, "data": DEVICE_DATA}
        # Nothing may have changed on the card since the Mac pulled it. Paths
        # the plan does not touch are allowed to differ (logs, card-mode flag).
        for item in plan["writes"] + plan["deletes"] + plan["mkdirs"]:
            expected = None if item.get("before") is None else tuple(item["before"])
            actual = current_entry(roots[item["volume"]], item["path"])
            if not same_entry(expected, actual):
                fail(
                    "card changed since it was pulled: %s/%s; run the deploy again"
                    % (item["volume"], item["path"])
                )
        interim = plan.get("interim_selector")
        if interim is not None:
            selected = current_entry(card.view, SELECTOR)
            if selected is None or selected[0] != "f":
                fail("the card has no boot selector")

        remount_flash(True)
        try:
            card.make_writable()
            stage = {"bird": os.path.join(card.view, STAGING), "data": os.path.join(DEVICE_DATA, "Bird", STAGING)}
            for volume in ("bird", "data"):
                if any(item["volume"] == volume for item in plan["writes"]) or volume == "bird":
                    if os.path.isdir(stage[volume]):
                        shutil.rmtree(stage[volume])
            os.makedirs(stage["bird"])
            if any(item["volume"] == "data" for item in plan["writes"]):
                os.makedirs(stage["data"])

            # 1. Receive every new file under a short private name.
            staged = {}
            expected = {(item["volume"], item["path"]): item for item in plan["writes"]}
            while True:
                member = archive.next()
                if member is None:
                    break
                volume, _, relative = member.name.partition("/")
                key = (volume, relative)
                if key not in expected or key in staged or not member.isfile():
                    fail("unexpected file in card update: %s" % member.name)
                target = os.path.join(stage[volume], "%06d" % len(staged))
                digest = hashlib.sha256()
                source = archive.extractfile(member)
                with open(target, "xb") as handle:
                    for block in iter(lambda: source.read(1 << 20), b""):
                        digest.update(block)
                        handle.write(block)
                    handle.flush()
                    os.fsync(handle.fileno())
                item = expected[key]
                if digest.hexdigest() != item["sha256"] or member.size != item["size"]:
                    fail("card update was damaged in transit: %s" % member.name)
                staged[key] = target
            if len(staged) != len(expected):
                fail("card update is missing files")
            for volume in stage:
                if os.path.isdir(stage[volume]):
                    fsync_path(stage[volume])

            # 2. Never boot a release while its files are being replaced. If
            # the selected release is touched, boot the saved base until done.
            if interim is not None:
                write_bytes_atomically(card.view, SELECTOR, interim.encode("utf-8"), stage["bird"])
                os.sync()

            # 3. Directories, then files in commit order.
            for item in sorted(plan["mkdirs"], key=lambda item: item["path"].count("/")):
                path = os.path.join(roots[item["volume"]], item["path"])
                if not os.path.isdir(path):
                    os.mkdir(path)
                    fsync_path(os.path.dirname(path))
            for item in write_order(plan):
                if item["volume"] == "bird" and item["path"] == SELECTOR:
                    os.sync()
                target = os.path.join(roots[item["volume"]], item["path"])
                os.replace(staged[(item["volume"], item["path"])], target)
                fsync_path(os.path.dirname(target))

            # 4. Only after the new selector is durable may old bytes go.
            os.sync()
            for item in sorted(plan["deletes"], key=lambda item: (-item["path"].count("/"), item["path"])):
                path = os.path.join(roots[item["volume"]], item["path"])
                if item["before"][0] == "d":
                    os.rmdir(path)
                else:
                    os.unlink(path)
            for volume in stage:
                if os.path.isdir(stage[volume]):
                    os.rmdir(stage[volume])
            os.sync()
        finally:
            protected = protect_flash()

        # 5. Re-read everything from the card, not from the page cache.
        drop_caches()
        for item in plan["writes"]:
            actual = current_entry(roots[item["volume"]], item["path"])
            if not same_entry(("f", item["size"], item["sha256"]), actual):
                fail("card readback differs after writing: %s/%s" % (item["volume"], item["path"]))
        for item in plan["deletes"]:
            if current_entry(roots[item["volume"]], item["path"]) is not None:
                fail("card readback still has a removed path: %s" % item["path"])

    duplicates = fat_duplicates(DEVICE_PARTITION) if not args.skip_name_check else []
    report = {
        "written": len(plan["writes"]),
        "removed": len(plan["deletes"]),
        "bytes": sum(item["size"] for item in plan["writes"]),
        "duplicates": duplicates,
        "protected": protected,
        "seconds": round(time.monotonic() - started, 2),
    }
    json.dump(report, sys.stdout)
    sys.stdout.write("\n")
    return 3 if duplicates else 0


def write_bytes_atomically(root: str, relative: str, data: bytes, stage: str) -> None:
    temporary = os.path.join(stage, "interim")
    with open(temporary, "xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, os.path.join(root, relative))
    fsync_path(os.path.dirname(os.path.join(root, relative)))


# ---------------------------------------------------------------------------
# Duplicate 8.3 names (read-only; same rule as firmware/check-fat-names.py and
# launcher/bird-fat-check.c, which card mode runs from the initramfs).


def fat_duplicates(device: str) -> list:
    with open(device, "rb") as handle:
        boot = handle.read(512)
        bps, spc, reserved, fats, root_entries, total16, _media, spf16 = struct.unpack_from("<HBHBHHBH", boot, 11)
        total32, spf32 = struct.unpack_from("<II", boot, 32)
        root_cluster = struct.unpack_from("<I", boot, 44)[0]
        if bps not in (512, 1024, 2048, 4096) or spc == 0 or fats == 0:
            fail("BIRD is not a FAT filesystem")
        fat32 = spf16 == 0
        spf = spf16 or spf32
        root_sector = reserved + fats * spf
        root_sectors = (root_entries * 32 + bps - 1) // bps
        data_sector = root_sector + root_sectors
        handle.seek(reserved * bps)
        fat = handle.read(spf * bps)
        cluster_bytes = spc * bps
        end = 0x0FFFFFF8 if fat32 else 0xFFF8

        def next_cluster(cluster: int) -> int:
            if fat32:
                return struct.unpack_from("<I", fat, 4 * cluster)[0] & 0x0FFFFFFF
            return struct.unpack_from("<H", fat, 2 * cluster)[0]

        def read_chain(cluster: int) -> bytes:
            parts = []
            seen = set()
            while 2 <= cluster < end:
                if cluster in seen:
                    fail("BIRD has a looped cluster chain")
                seen.add(cluster)
                handle.seek((data_sector + (cluster - 2) * spc) * bps)
                parts.append(handle.read(cluster_bytes))
                cluster = next_cluster(cluster)
            return b"".join(parts)

        duplicates = []

        def walk(buffer: bytes, path: str, depth: int) -> None:
            if depth > 32:
                fail("BIRD directories are nested too deeply")
            seen = {}
            long_name = ""
            for offset in range(0, len(buffer), 32):
                entry = buffer[offset:offset + 32]
                if len(entry) < 32 or entry[0] == 0:
                    break
                if entry[0] == 0xE5:
                    long_name = ""
                    continue
                attributes = entry[11]
                if attributes == 0x0F:
                    part = (entry[1:11] + entry[14:26] + entry[28:32]).decode("utf-16le", "replace")
                    long_name = part.split("\0")[0] + long_name
                    continue
                if attributes & 0x08:
                    long_name = ""
                    continue
                short = entry[:11]
                name = long_name or short.decode("latin-1").strip()
                long_name = ""
                if short in (b".          ", b"..         "):
                    continue
                if short in seen:
                    duplicates.append("%s/%s and %s/%s share %s" % (path, seen[short], path, name, short.decode("latin-1")))
                seen[short] = name
                cluster = struct.unpack_from("<H", entry, 26)[0]
                if fat32:
                    cluster |= struct.unpack_from("<H", entry, 20)[0] << 16
                if attributes & 0x10:
                    walk(read_chain(cluster), path + "/" + name, depth + 1)

        if fat32:
            walk(read_chain(root_cluster), "", 0)
        else:
            handle.seek(root_sector * bps)
            walk(handle.read(root_sectors * bps), "", 0)
        return duplicates


def device_check_names(args: argparse.Namespace) -> int:
    drop_caches()
    duplicates = fat_duplicates(args.device or DEVICE_PARTITION)
    for line in duplicates:
        print("DUP " + line)
    print("duplicate short names: %d" % len(duplicates))
    return 1 if duplicates else 0


# ---------------------------------------------------------------------------
# Mac side


class Transport:
    """Runs this file on the device through ``BIRD_CARD_SSH`` (a command that
    behaves like ``ssh root@device``; bird-usb.sh provides ``run``)."""

    def __init__(self, command: str) -> None:
        self.prefix = shlex.split(command)
        if not self.prefix:
            fail("no device command; set BIRD_CARD_SSH")
        self.installed = False

    def run(self, remote: str, **kwargs) -> subprocess.Popen:
        return subprocess.Popen(self.prefix + [remote], **kwargs)

    def install(self) -> None:
        if self.installed:
            return
        script = open(os.path.abspath(__file__), "rb").read()
        remote = "mkdir -p %s && cat > %s.new && mv -f %s.new %s" % (
            shlex.quote(DEVICE_RUN),
            shlex.quote(DEVICE_SCRIPT),
            shlex.quote(DEVICE_SCRIPT),
            shlex.quote(DEVICE_SCRIPT),
        )
        process = self.run(remote, stdin=subprocess.PIPE)
        process.communicate(script)
        if process.returncode != 0:
            fail("could not reach the device over USB SSH (exit %d)" % process.returncode)
        self.installed = True

    def call(self, command: str, data: bytes = b"") -> bytes:
        self.install()
        process = self.run("python3 %s %s" % (shlex.quote(DEVICE_SCRIPT), command), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        output, _ = process.communicate(data)
        if process.returncode != 0:
            fail("device command failed: %s (exit %d)" % (command, process.returncode))
        return output


def mirror_paths(mirror: str) -> dict:
    return {
        "bird": os.path.join(mirror, "bird"),
        "data": os.path.join(mirror, "data"),
        "base": os.path.join(mirror, "base.json"),
        "index": os.path.join(mirror, "index.json"),
    }


def load_index(path: str) -> dict:
    try:
        with open(path) as handle:
            return json.load(handle)
    except (FileNotFoundError, ValueError):
        return {}


def local_digest(path: str, key: str, index: dict, fresh: dict) -> str:
    info = os.lstat(path)
    cached = index.get(key)
    stamp = [info.st_size, info.st_mtime_ns]
    if cached and cached[:2] == stamp:
        digest = cached[2]
    else:
        digest = sha256_file(path)
    fresh[key] = stamp + [digest]
    return digest


def local_inventory(root: str, index: dict, fresh: dict, volume: str, names_only: set = frozenset()) -> dict:
    result = {}
    if not os.path.isdir(root):
        return result
    for current, dirs, files in os.walk(root):
        relative_dir = os.path.relpath(current, root)
        relative_dir = "" if relative_dir == "." else relative_dir.replace(os.sep, "/")
        dirs.sort()
        for name in dirs:
            relative = relative_dir + "/" + name if relative_dir else name
            if os.path.islink(os.path.join(current, name)):
                fail("mirror contains a link: %s" % relative)
            result[relative] = ("d",)
        for name in sorted(files):
            relative = relative_dir + "/" + name if relative_dir else name
            path = os.path.join(current, name)
            info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode):
                fail("mirror contains a link or special node: %s" % relative)
            if relative in names_only:
                result[relative] = ("f", 0, "-")
            else:
                result[relative] = ("f", info.st_size, local_digest(path, volume + "/" + relative, index, fresh))
    return result


def names_only_paths(inventory: dict) -> set:
    return {path for path, entry in inventory.items() if entry[0] == "f" and entry[2] == "-"}


def mac_pull(args: argparse.Namespace) -> int:
    started = time.monotonic()
    paths = mirror_paths(args.mirror)
    transport = Transport(args.ssh)
    command = "device-inventory" + (" --data" if args.data else "")
    if args.cart_theme and not args.data:
        fail("--cart-theme requires --data")
    remote = json.loads(transport.call(command + (" --cart-theme" if args.cart_theme else "")).decode("utf-8"))
    if args.cart_theme:
        remote["cart_theme"] = True
    if remote.get("protocol") != PROTOCOL:
        fail("device protocol mismatch")
    wanted = {"bird": decode_inventory(remote["bird"]), "data": decode_inventory(remote["data"])}
    os.makedirs(args.mirror, exist_ok=True)
    index = load_index(paths["index"])
    fresh = {}
    fetch = []
    for volume in ("bird", "data"):
        root = paths[volume]
        os.makedirs(root, exist_ok=True)
        have = local_inventory(root, index, fresh, volume, names_only_paths(wanted[volume]))
        # Remove what the device no longer has (deepest first), and anything
        # whose kind changed.
        for relative in sorted(have, key=lambda item: -item.count("/")):
            want = wanted[volume].get(relative)
            if want is not None and want[0] == have[relative][0]:
                continue
            path = os.path.join(root, relative)
            if have[relative][0] == "d":
                shutil.rmtree(path, ignore_errors=False)
            else:
                os.unlink(path)
            fresh.pop(volume + "/" + relative, None)
        for relative, entry in sorted(wanted[volume].items()):
            path = os.path.join(root, relative)
            if entry[0] == "d":
                os.makedirs(path, exist_ok=True)
                os.chmod(path, 0o755)
            elif entry[2] == "-":
                if not os.path.isfile(path):
                    open(path, "wb").close()
            elif have.get(relative) != entry:
                fetch.append([volume, relative])
    transferred = 0
    if fetch:
        process = transport.run(
            "python3 %s device-tar" % shlex.quote(DEVICE_SCRIPT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        process.stdin.write(json.dumps({"files": fetch}).encode("utf-8"))
        process.stdin.close()
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            for member in archive:
                volume, _, relative = member.name.partition("/")
                if volume not in ("bird", "data") or not member.isfile():
                    fail("unexpected file from device: %s" % member.name)
                target = os.path.join(paths[volume], safe_relative(relative))
                temporary = target + ".bird-pull"
                source = archive.extractfile(member)
                with open(temporary, "wb") as handle:
                    shutil.copyfileobj(source, handle, 1 << 20)
                os.chmod(temporary, 0o755)
                os.replace(temporary, target)
                transferred += member.size
        if process.wait() != 0:
            fail("could not copy the card from the device")
    # Verify the mirror byte for byte against what the device reported.
    fresh = {}
    for volume in ("bird", "data"):
        have = local_inventory(paths[volume], index, fresh, volume, names_only_paths(wanted[volume]))
        if have != wanted[volume]:
            difference = sorted(set(have.items()) ^ set(wanted[volume].items()))[:5]
            fail("local card mirror does not match the device: %r" % (difference,))
    with open(paths["index"] + ".new", "w") as handle:
        json.dump(fresh, handle)
    os.replace(paths["index"] + ".new", paths["index"])
    with open(paths["base"] + ".new", "w") as handle:
        json.dump(remote, handle)
    os.replace(paths["base"] + ".new", paths["base"])
    mac_snapshot_base_files(args.mirror)
    print(
        "Pulled the card from the device: %d files changed (%.1f MB) in %.1f s."
        % (len(fetch), transferred / 1e6, time.monotonic() - started)
    )
    return 0


def selected_release(selector: bytes):
    match = RELEASE_RE.search(selector.decode("utf-8", "replace"))
    return match.group(1) if match else None


def make_plan(mirror: str, check: bool = True) -> dict:
    paths = mirror_paths(mirror)
    with open(paths["base"]) as handle:
        base_raw = json.load(handle)
    base = {"bird": decode_inventory(base_raw["bird"]), "data": decode_inventory(base_raw["data"])}
    index = load_index(paths["index"])
    plan = {"protocol": PROTOCOL, "writes": [], "deletes": [], "mkdirs": [], "interim_selector": None}
    for volume in ("bird", "data"):
        names_only = names_only_paths(base[volume])
        now = local_inventory(paths[volume], index, {}, volume, names_only)
        for relative in sorted(set(base[volume]) | set(now)):
            before, after = base[volume].get(relative), now.get(relative)
            if before == after:
                continue
            if is_dot_underscore(relative) and after is not None and before is None:
                fail("refusing to copy a macOS AppleDouble file to the card: %s" % relative)
            if volume == "data" and not relative.startswith(DATA_CONTENT_PREFIXES):
                shelf = base_raw.get("cart_theme") and (
                    (relative == "Bird/themes" and after == ("d",))
                    or (relative == CART_PACK and after and after[0] == "f")
                )
                if not shelf and not (relative in ("Bird", "Bird/boot-state") and after == ("d",)):
                    fail("the build changed BIRD-DATA outside Bird/boot-state: %s" % relative)
            if before is not None and after is not None and before[0] != after[0]:
                fail("a card path changed between file and directory: %s" % relative)
            if after is None:
                plan["deletes"].append({"volume": volume, "path": relative, "before": list(before)})
            elif after[0] == "d":
                plan["mkdirs"].append({"volume": volume, "path": relative, "before": None})
            else:
                plan["writes"].append(
                    {
                        "volume": volume,
                        "path": relative,
                        "before": None if before is None else list(before),
                        "size": after[1],
                        "sha256": after[2],
                    }
                )
    # FAT names are case-insensitive. The Mac mirror usually is too, but a
    # case-sensitive mirror must not invent two names the card cannot hold.
    for volume in ("bird", "data"):
        final = {}
        names = set(base[volume]) | {item["path"] for item in plan["writes"] + plan["mkdirs"] if item["volume"] == volume}
        names -= {item["path"] for item in plan["deletes"] if item["volume"] == volume}
        for name in names:
            folded = name.casefold()
            if folded in final and final[folded] != name:
                fail("two card paths differ only by case: %s and %s" % (final[folded], name))
            final[folded] = name

    touched = set()
    for item in plan["writes"] + plan["deletes"] + plan["mkdirs"]:
        if item["volume"] == "bird":
            parts = item["path"].split("/")
            if len(parts) >= 2 and parts[0] == "bird-releases":
                touched.add(parts[1])
    current = None
    for row in base_raw["bird"]:
        if row[0] == SELECTOR:
            current = row
    if current is not None:
        # The base selector's bytes are only known on the device; recover the
        # release it names from the mirror copy if unchanged, else from the
        # saved development base.
        before_bytes = read_base_bytes(mirror, SELECTOR)
        running = selected_release(before_bytes) if before_bytes else None
        if running is not None and running in touched:
            interim = read_base_bytes(mirror, BASE_SELECTOR)
            fallback = selected_release(interim) if interim else None
            if fallback is None or fallback in touched:
                fail(
                    "this update changes the release the card boots (%s) and "
                    "there is no untouched release to boot meanwhile" % running
                )
            plan["interim_selector"] = interim.decode("utf-8")
            if not any(item["volume"] == "bird" and item["path"] == SELECTOR for item in plan["writes"]):
                # The build kept the selector: put it back after the interim.
                final = os.path.join(paths["bird"], SELECTOR)
                plan["writes"].append(
                    {
                        "volume": "bird",
                        "path": SELECTOR,
                        "before": list(base["bird"][SELECTOR]),
                        "size": os.path.getsize(final),
                        "sha256": sha256_file(final),
                    }
                )
    if check:
        check_space(base_raw, plan)
    return plan


# Room for the directory entries and FAT growth that file sizes do not show.
SPACE_MARGIN = 1 << 20


def clusters(size: int, cluster: int) -> int:
    return -(-size // cluster) * cluster


def card_free_after(base_raw: dict, plan: dict, peak: bool) -> int:
    """BIRD free space once the plan is applied, or at its fullest moment.

    The device stages every new file before it removes anything, so the peak
    needs room for all new bytes while every old byte is still there.
    """
    cluster = int(base_raw.get("bird_cluster") or 4096)
    free = int(base_raw["bird_free"])
    for item in plan["writes"]:
        if item["volume"] == "bird":
            free -= clusters(item["size"], cluster)
            if not peak and item["before"] is not None and item["before"][0] == "f":
                free += clusters(item["before"][1], cluster)
    if not peak:
        for item in plan["deletes"]:
            if item["volume"] == "bird" and item["before"][0] == "f":
                free += clusters(item["before"][1], cluster)
    return free


def check_space(base_raw: dict, plan: dict) -> None:
    if "bird_free" not in base_raw:
        return
    peak = card_free_after(base_raw, plan, peak=True)
    if peak < SPACE_MARGIN:
        fail(
            "BIRD is too small to stage this update before removing old files "
            "(%.1f MB short); free space on the card first" % ((SPACE_MARGIN - peak) / 1e6)
        )


def mac_free(args: argparse.Namespace) -> int:
    """What BIRD's free space will be once the mirror is written to it."""
    paths = mirror_paths(args.mirror)
    with open(paths["base"]) as handle:
        base_raw = json.load(handle)
    plan = make_plan(args.mirror, check=False)
    print(max(0, card_free_after(base_raw, plan, peak=False) - SPACE_MARGIN))
    return 0


def read_base_bytes(mirror: str, relative: str):
    """Bytes of a BIRD file as pulled, kept aside before the build ran."""
    saved = os.path.join(mirror, "base-files", relative)
    if os.path.isfile(saved):
        with open(saved, "rb") as handle:
            return handle.read()
    return None


def mac_snapshot_base_files(mirror: str) -> None:
    paths = mirror_paths(mirror)
    saved_root = os.path.join(mirror, "base-files")
    if os.path.isdir(saved_root):
        shutil.rmtree(saved_root)
    for relative in (SELECTOR, BASE_SELECTOR):
        source = os.path.join(paths["bird"], relative)
        if os.path.isfile(source):
            target = os.path.join(saved_root, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)


def mac_card_mode_ready(args: argparse.Namespace) -> int:
    """Whether the release the card boots has a card mode that applies updates.

    Card mode runs from the selected release's initramfs. An older one would
    ignore a staged update and boot the old release, whose BIRD-DATA runtime a
    release build may already have retired.
    """
    import gzip

    bird = mirror_paths(args.mirror)["bird"]
    selector = read_base_bytes(args.mirror, SELECTOR)
    if selector is None:
        fail("the card has no boot selector")
    match = re.search(r"^\s*INITRD\s+/(\S+)", selector.decode("utf-8", "replace"), re.MULTILINE)
    if match is None:
        fail("the boot selector names no initramfs")
    path = os.path.join(bird, safe_relative(match.group(1)))
    with gzip.open(path, "rb") as handle:
        found = b"bird-card-update.sh" in handle.read()
    if not found:
        fail(
            "the release this card boots has no card-mode updater; deploy one "
            "release without --device first (or use the development path)"
        )
    return 0


def mac_plan(args: argparse.Namespace) -> int:
    plan = make_plan(args.mirror, check=not args.require_unchanged)
    summarize(plan)
    if args.require_unchanged and (plan["writes"] or plan["deletes"] or plan["mkdirs"]):
        fail("the local BIRD mirror was changed since it was copied from the device")
    if args.out:
        with open(args.out, "w") as handle:
            json.dump(plan, handle, indent=1)
    return 0


def summarize(plan: dict) -> None:
    size = sum(item["size"] for item in plan["writes"])
    print(
        "Card update: %d files to write (%.1f MB), %d to remove, %d new folders%s."
        % (
            len(plan["writes"]),
            size / 1e6,
            len(plan["deletes"]),
            len(plan["mkdirs"]),
            ", boots the saved base while writing" if plan["interim_selector"] else "",
        )
    )


def mac_push(args: argparse.Namespace) -> int:
    started = time.monotonic()
    plan = make_plan(args.mirror)
    summarize(plan)
    if not (plan["writes"] or plan["deletes"] or plan["mkdirs"]):
        print("The card already matches; nothing was sent.")
        return 0
    if args.dry_run:
        return 0
    paths = mirror_paths(args.mirror)
    transport = Transport(args.ssh)
    transport.install()
    process = transport.run(
        "python3 %s device-apply%s" % (shlex.quote(DEVICE_SCRIPT), " --skip-name-check" if args.skip_name_check else ""),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        with tarfile.open(fileobj=process.stdin, mode="w|", format=tarfile.PAX_FORMAT) as archive:
            encoded = json.dumps(plan).encode("utf-8")
            member = tarfile.TarInfo("plan.json")
            member.size = len(encoded)
            archive.addfile(member, io.BytesIO(encoded))
            for item in plan["writes"]:
                path = os.path.join(paths[item["volume"]], item["path"])
                member = tarfile.TarInfo(item["volume"] + "/" + item["path"])
                member.size = item["size"]
                member.mode = 0o644
                with open(path, "rb") as handle:
                    archive.addfile(member, handle)
        process.stdin.close()
    except BrokenPipeError:
        pass
    output = process.stdout.read()
    code = process.wait()
    if code not in (0, 3):
        fail("the device refused or failed the card update (exit %d); the card still boots" % code)
    report = json.loads(output.decode("utf-8").strip().splitlines()[-1])
    print(
        "Device wrote %d files and removed %d in %.1f s (%.1f s total)."
        % (report["written"], report["removed"], report["seconds"], time.monotonic() - started)
    )
    if not report.get("protected", True):
        print("BIRD stays writable until the reboot: the running release was replaced.")
    if report["duplicates"]:
        for line in report["duplicates"]:
            print("DUP " + line, file=sys.stderr)
        fail("BIRD has duplicate short names; do not boot this card")
    if args.skip_name_check:
        print("Re-read from the card. The duplicate short-name check was skipped.")
    else:
        print("Re-read from the card and checked for duplicate short names: clean.")
    # The mirror now matches the card: make it the base for the next pull.
    os.unlink(paths["base"])
    return 0


def mac_stage(args: argparse.Namespace) -> int:
    """Write the update to a folder (on BIRD-DATA) for card mode to apply.

    The device applies it with stock-root/bird-card-apply.sh from the
    initramfs after the computer ejects, before anything boots from BIRD.
    """
    plan = make_plan(args.mirror)
    summarize(plan)
    for item in plan["writes"] + plan["deletes"] + plan["mkdirs"]:
        if item["volume"] != "bird":
            fail("a card-mode update carries BIRD changes only: %s" % item["path"])
        if any(character in item["path"] for character in "\t\n\r"):
            fail("card path has a control character: %r" % item["path"])
    out = args.out
    if os.path.lexists(out):
        if not os.path.isdir(out) or os.path.islink(out):
            fail("update folder is not a plain folder: %s" % out)
        shutil.rmtree(out)
    files = os.path.join(out, "files")
    os.makedirs(files)
    paths = mirror_paths(args.mirror)
    lines = ["bird-card-update\t1"]
    for item in plan["mkdirs"] + plan["writes"] + plan["deletes"]:
        before = item["before"]
        if before is None:
            lines.append("check\t%s\t-\t\t" % item["path"])
        elif before[0] == "d":
            lines.append("check\t%s\td\t\t" % item["path"])
        else:
            lines.append("check\t%s\tf\t%d\t%s" % (item["path"], before[1], before[2]))
    if plan["interim_selector"] is not None:
        with open(os.path.join(files, "interim"), "wb") as handle:
            handle.write(plan["interim_selector"].encode("utf-8"))
        lines.append("interim\tinterim")
    for item in sorted(plan["mkdirs"], key=lambda item: (item["path"].count("/"), item["path"])):
        lines.append("mkdir\t%s" % item["path"])
    for number, item in enumerate(write_order(plan)):
        name = "%06d" % number
        shutil.copyfile(os.path.join(paths["bird"], item["path"]), os.path.join(files, name))
        if sha256_file(os.path.join(files, name)) != item["sha256"]:
            fail("mirror changed while staging: %s" % item["path"])
        lines.append("write\t%s\t%d\t%s\t%s" % (item["path"], item["size"], item["sha256"], name))
    for item in sorted(plan["deletes"], key=lambda item: (-item["path"].count("/"), item["path"])):
        lines.append("delete\t%s\t%s" % (item["path"], item["before"][0]))
    lines.append("end\t%d" % len(lines))
    # plan.tsv last: card mode ignores a folder without it.
    temporary = os.path.join(out, ".plan.tsv.new")
    with open(temporary, "w", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, os.path.join(out, "plan.tsv"))
    print("Staged the update in %s for the device to apply after eject." % out)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    pull = commands.add_parser("pull", help="copy the device's card into a local mirror")
    pull.add_argument("--mirror", required=True)
    pull.add_argument("--data", action="store_true", help="also mirror what dev builds read from BIRD-DATA")
    pull.add_argument("--cart-theme", action="store_true", help="include the cartridge shelf pack only")
    pull.add_argument("--ssh", default=os.environ.get("BIRD_CARD_SSH", ""))

    plan = commands.add_parser("plan", help="show what push would change")
    plan.add_argument("--mirror", required=True)
    plan.add_argument("--out")
    plan.add_argument("--require-unchanged", action="store_true")

    push = commands.add_parser("push", help="have the device write the mirror's changes")
    push.add_argument("--mirror", required=True)
    push.add_argument("--ssh", default=os.environ.get("BIRD_CARD_SSH", ""))
    push.add_argument("--dry-run", action="store_true")
    push.add_argument("--skip-name-check", action="store_true")

    ready = commands.add_parser("card-mode-ready", help="check the booted release can apply staged updates")
    ready.add_argument("--mirror", required=True)

    free = commands.add_parser("free", help="BIRD free bytes once the mirror is written")
    free.add_argument("--mirror", required=True)

    stage = commands.add_parser("stage", help="leave the update on BIRD-DATA for card mode to apply")
    stage.add_argument("--mirror", required=True)
    stage.add_argument("--out", required=True)

    inventory = commands.add_parser("device-inventory")
    inventory.add_argument("--data", action="store_true")
    inventory.add_argument("--cart-theme", action="store_true")
    commands.add_parser("device-tar")
    apply = commands.add_parser("device-apply")
    apply.add_argument("--skip-name-check", action="store_true")
    names = commands.add_parser("device-check-names")
    names.add_argument("device", nargs="?")

    args = parser.parse_args()
    handlers = {
        "pull": mac_pull,
        "plan": mac_plan,
        "push": mac_push,
        "stage": mac_stage,
        "free": mac_free,
        "card-mode-ready": mac_card_mode_ready,
        "device-inventory": device_inventory,
        "device-tar": device_tar,
        "device-apply": device_apply,
        "device-check-names": device_check_names,
    }
    try:
        return handlers[args.command](args)
    except Failure as error:
        print("error: %s" % error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
