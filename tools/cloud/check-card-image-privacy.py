#!/usr/bin/env python3
"""Read-only privacy sweep of a finished layout-A image, for the alpha gate.

Needs FATtools, mtools, unsquashfs, debugfs and zstd. Reports categories, never matched
filenames, account names, network names or contents.
"""
import argparse
from collections import Counter
import gzip
import io
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import stat
import struct
import subprocess
import sys
import tempfile

from FATtools import Volume, disk

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
from layout import STORAGE, geometry
from offline import apart

PRIVATE_KEY = re.compile(rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|PuTTY-User-Key-File-")
GAMES = {".gb", ".gbc", ".gba", ".nes", ".sfc", ".smc", ".n64", ".z64", ".nds",
         ".3ds", ".pbp", ".iso", ".chd", ".cue", ".v64", ".rom", ".bios", ".gdi"}
SAVES = {".sav", ".srm", ".dsv", ".mcd", ".vmem", ".vmu", ".state", ".flash", ".eep",
         ".rtc", ".nv", ".nvmem"}
BITES = 128 * 1024
ZSTD = bytes.fromhex("28b52ffd")
# Filesystems of their own, looked into like SYSTEM.
PACKED = {".birdpack", ".birdapp"}
DRASTIC = runpy.run_path(str(ROOT/"tools/system/check-no-drastic.py"))["found"]


class AuditError(Exception):
    pass


def partition_map(image):
    length = image.stat().st_size
    if length % 512:
        raise AuditError("image length is not a whole number of sectors")
    with image.open("rb") as src:
        table = src.read(512)
    if len(table) != 512 or table[510:] != b"\x55\xaa" or any(table[478:510]):
        raise AuditError("expected exactly two layout-A MBR partitions")
    raw = [struct.unpack_from("<B3xB3xII", table, at) for at in (446, 462)]
    boot, data = raw
    parts = geometry("A", length//512, boot_mib=boot[3]//2048)
    if raw != [(128, 12, parts["BIRD"].start, parts["BIRD"].length),
               (0, 7, parts["DATA"].start, parts["DATA"].length)]:
        raise AuditError("partition extents do not match layout A")
    return {"BIRD": boot[2:], "DATA": data[2:]}


def categories(path, read, stock_hostnames):
    parts = tuple(p.lower() for p in path.parts)
    name, suffix = parts[-1], path.suffix.lower()
    if (name in {"authorized_keys", "authorized_keys2", "known_hosts", "id_rsa", "id_ed25519",
                 "id_ecdsa", "id_dsa"} or name.startswith("ssh_host_")):
        yield "SSH or developer key"
    if DRASTIC(path, read):
        yield "DraStic file"
    if name.endswith(".log") or parts[:2] in {("var", "log"), ("bird", "log"), ("bird", "logs")}:
        yield "log"
    if (suffix in GAMES or parts[0] == "roms" or "bios" in parts[:-1] or
            "games" in parts[:-1] or name in {"gamelist.xml", "library.sqlite", "roms.json"}):
        yield "game, BIOS or personal catalog"
    if (suffix in SAVES or name.endswith(".state.auto") or re.search(r"\.state\d+$", name) or
            any(p in {"saves", "savestates", "states"} for p in parts[:-1])):
        yield "save or state"
    if (suffix == ".nmconnection" or "system-connections" in parts[:-1] or
            (any(net in parts for net in ("connman", "iwd", "wpa_supplicant"))
             and (name == "settings" or suffix in {".psk", ".8021x", ".open"}))):
        yield "Wi-Fi profile"
    if name in {"hostname", "machine-id"}:
        value = read(BITES).strip()
        if value and (name == "machine-id" or value not in stock_hostnames):
            yield "machine or host identity"
    if parts == ("etc", "passwd"):
        for line in read(BITES).splitlines():
            fields = line.split(b":")
            if len(fields) != 7 or not fields[2].isdigit():
                raise AuditError("cannot parse candidate account file")
            uid = int(fields[2])
            shell = fields[-1].rsplit(b"/", 1)[-1]
            if fields[0] != b"root" and (uid == 0 or (1000 <= uid < 65534) or shell in
                                         {b"sh", b"bash", b"ash", b"zsh", b"fish", b"ksh"}):
                yield "developer login"
                break
    if parts == ("etc", "shadow"):
        for line in read(BITES).splitlines():
            fields = line.split(b":")
            if len(fields) != 9:
                raise AuditError("cannot parse candidate shadow file")
            password = fields[1]
            if password and password[:1] not in {b"!", b"*"}:
                yield "developer login"
                break
    if (name == "wpa_supplicant.conf" or name.startswith("wpa_supplicant-")
            or suffix in {".netdev", ".network"}):
        if re.search(rb"(?mi)^\s*(?:ssid|psk|network)\s*=", read(BITES)):
            yield "Wi-Fi profile"
    if suffix in {".pem", ".key", ".ppk", ".txt", ".conf"} or not suffix:
        header = read(BITES)
        if b"\0" not in header and PRIVATE_KEY.search(header):
            yield "private key"


def fat_files(volume):
    # Both FATtools walkers root at a Windows-style path.
    for prefix, _, names in volume.walk():
        relative = PurePosixPath(prefix.replace("\\", "/").lstrip("/"))
        for name in names:
            if name in {".", ".."} or "/" in name or "\\" in name:
                raise AuditError("ambiguous FAT filename")
            joined = relative/name
            yield joined, volume, joined.as_posix()


def open_fat(volume, name):
    handle = volume.open(name)
    if not handle.IsValid:
        raise AuditError("could not open an enumerated filesystem entry")
    return handle


def extract_fat(row, output):
    _, volume, name = row
    handle = open_fat(volume, name)
    try:
        with output.open("xb") as out:
            while chunk := handle.read(1 << 20):
                out.write(chunk)
    finally:
        handle.close()


def walk_extracted(root):
    def failed(_):
        raise AuditError("could not fully traverse the extracted filesystem")
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=failed):
        basedir = Path(directory)
        dirs[:] = [name for name in dirs if not (basedir/name).is_symlink()]
        for name in names:
            item = basedir/name
            mode = item.lstat().st_mode
            if stat.S_ISREG(mode):
                def head(n, item=item):
                    with item.open("rb") as stream:
                        return stream.read(n)
                yield PurePosixPath(item.relative_to(root).as_posix()), head


def unpack(tool, input_, output):
    if tool == "unsquashfs":
        args = [tool, "-processors", "1", "-no-progress", "-strict-errors",
                "-d", str(output), str(input_)]
    else:
        output.mkdir()
        args = ["debugfs", "-R", f"rdump / {output}", str(input_)]
    proc = subprocess.run(args, check=False, capture_output=True)
    messages = proc.stderr.splitlines()
    # A rootless rdump may copy every byte but cannot restore the original
    # uid/gid. Ignore just that metadata error within our extraction root.
    own = re.compile(rb"rdump: (?:Invalid argument|Operation not permitted) while changing ownership of "
                     + re.escape(os.fsencode(output)) + rb"/.*")
    errors = messages if tool == "unsquashfs" else [
        line for line in messages if not line.startswith(b"debugfs ") and not own.fullmatch(line)]
    if proc.returncode or errors:
        raise AuditError(f"{tool} could not fully read the candidate filesystem")


def scan_tree(area, root, workspace, stock_hostnames, hits):
    """Everything below root, and everything inside a packed filesystem in it: emulator parts, looks, apps."""
    for path, head in list(walk_extracted(root)):
        suffix = path.suffix.lower()
        if suffix == ".gz" and path.name.lower().endswith(".cpio.gz") and area == "BIRD":
            for member, early in early_files(root/path):
                hits.update(("BIRD early", c) for c in categories(member, early, stock_hostnames))
            continue
        if head(4) == b"hsqs":
            inside = Path(tempfile.mkdtemp(dir=workspace))
            unpack("unsquashfs", root/path, inside/"files")
            scan_tree(area + " packed", inside/"files", workspace, stock_hostnames, hits)
            shutil.rmtree(inside)
        elif suffix in PACKED:
            raise AuditError("uninspected embedded " + suffix[1:])
        hits.update((area, c) for c in categories(path, head, stock_hostnames))


def second_archive(late):
    """The start archive's other half, a zstd frame of its own among the kernel's late code (docs/KERNEL_SPLIT.md).

    The code's frames build on each other, so most don't unpack alone. This one has to."""
    found, at = [], late.find(ZSTD)
    while at >= 0:
        # What follows the frame is no frame, so the exit code says nothing. newc() below wants a whole archive.
        plain = subprocess.run(["zstd", "-q", "-d", "-c"], input=late[at:], capture_output=True).stdout
        if plain[:6] in (b"070701", b"070702"):
            found.append(plain)
        at = late.find(ZSTD, at + 1)
    if len(found) != 1:
        raise AuditError("the start archive's other half can't be read")
    return found[0]


def early_files(archive):
    front, late = apart(archive.read_bytes())
    yield from newc(gzip.open(io.BytesIO(front), "rb"))
    if late is not None:
        yield from newc(io.BytesIO(second_archive(late)))


def newc(archive):
    """Read newc members without creating files or following archive links.

    The release joins a base and an overlay archive, padded with zeros. A later
    one may replace a path, so names are unique within one archive only."""
    seen = set()
    with archive as stream:
        def exact(n):
            data = stream.read(n)
            if len(data) != n:
                raise AuditError("incomplete BIRD early archive")
            return data
        begun = b""
        while True:
            h = begun + exact(110 - len(begun))
            begun = b""
            if h[:6] not in (b"070701", b"070702"):
                raise AuditError("unsupported BIRD early archive format")
            mode = int(h[14:22], 16)
            size = int(h[54:62], 16)
            n = int(h[94:102], 16)
            if not 1 <= n <= 4096 or size > (128 << 20):
                raise AuditError("invalid BIRD early archive member")
            encoded = exact(n)
            exact(-(110+n) % 4)
            if encoded == b"TRAILER!!!\0":
                if size:
                    raise AuditError("invalid BIRD early archive trailer")
                # Headers start on four bytes, and only zeros may come before one.
                while (begun := stream.read(4)) == bytes(4):
                    pass
                if not begun.strip(b"\0"):
                    return
                seen = set()
                continue
            if not encoded.endswith(b"\0") or b"\0" in encoded[:-1]:
                raise AuditError("invalid BIRD early archive filename")
            p = PurePosixPath(os.fsdecode(encoded[:-1]))
            if p.is_absolute() or ".." in p.parts or p in seen:
                raise AuditError("ambiguous BIRD early archive entry")
            seen.add(p)
            head = exact(min(size, BITES))
            for start in range(len(head), size, 1 << 20):
                exact(min(size-start, 1 << 20))
            exact(-size % 4)
            if stat.S_ISREG(mode) and p.parts:
                yield p, lambda n, head=head: head[:n]


def scan_bird(image, offset, workspace, stock_hostnames, hits):
    # mtools retains VFAT long names (e.g. authorized_keys and the early
    # archive name). Compare with a listing that includes hidden entries.
    root = workspace/"BIRD"
    root.mkdir()
    file = f"{image}@@{offset*512}"
    listing = subprocess.run(["mdir", "-a", "-b", "-s", "-i", file, "::"], capture_output=True)
    proc = subprocess.run(["mcopy", "-s", "-i", file, "::*", str(root)], capture_output=True)
    if any(result.returncode or result.stderr for result in (listing, proc)):
        raise AuditError("could not fully copy BIRD with its long names")
    rows = listing.stdout.splitlines()
    if any(not row.startswith(b"::/") for row in rows):
        raise AuditError("ambiguous BIRD directory listing")
    expected = [os.fsdecode(row[3:]) for row in rows if not row.endswith(b"/")]
    paths = list(walk_extracted(root))
    if sorted(expected) != sorted(str(p) for p, _ in paths):
        raise AuditError("BIRD readback file inventory differs")
    scan_tree("BIRD", root, workspace, stock_hostnames, hits)


def audit(image, workspace, stock_hostnames):
    if image.is_symlink() or not image.is_file() or "@@" in os.fspath(image):
        raise AuditError("input must be a regular, unambiguous image file")
    before = image.stat()
    extents = partition_map(image)
    hits = Counter()
    candidates = {"SYSTEM": [], "STORAGE": []}
    drive = disk.disk(str(image), "rb")
    try:
        for name, (start, length) in extents.items():
            part = disk.partition(drive, start*512, length*512)
            part.mbr = None
            volume = Volume.openvolume(part)
            if isinstance(volume, str) or volume.label() != {"BIRD": "BIRD", "DATA": "BIRD-DATA"}[name]:
                raise AuditError(f"cannot verify {name} volume")
            if name == "BIRD":
                scan_bird(image, start, workspace, stock_hostnames, hits)
                continue
            for row in fat_files(volume):
                relative, vol, member = row
                if name == "DATA" and relative.as_posix() == STORAGE:
                    candidates["STORAGE"].append(row)
                    continue
                if (name == "DATA" and relative.parts[:2] == ("Bird", "runtime")
                        and relative.name == "ROCKNIX-SYSTEM" and len(relative.parts) == 4):
                    candidates["SYSTEM"].append(row)
                    continue
                def head(n):
                    handle = open_fat(vol, member)
                    try:
                        return bytes(handle.read(n))
                    finally:
                        handle.close()
                if relative.suffix.lower() in PACKED or head(4) == b"hsqs":
                    folder = Path(tempfile.mkdtemp(dir=workspace))
                    extract_fat(row, folder/("file" + relative.suffix.lower()))
                    scan_tree(name, folder, workspace, stock_hostnames, hits)
                    shutil.rmtree(folder)
                hits.update((name, category) for category in categories(relative, head, stock_hostnames))
        for name, rows in candidates.items():
            if len(rows) != 1:
                raise AuditError(f"expected exactly one active layout-A {name} payload")
            capsule = workspace/(name+".img")
            extract_fat(rows[0], capsule)
            output = workspace/name
            unpack("unsquashfs" if name == "SYSTEM" else "debugfs", capsule, output)
            scan_tree(name, output, workspace, stock_hostnames, hits)
    finally:
        drive.close()
    after = image.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise AuditError("image changed during inspection")
    return hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--stock-hostname", action="append", default=[],
                        help="permit this exact reviewed default hostname, not a user hostname")
    opts = parser.parse_args()
    stock = {v.encode() for v in opts.stock_hostname}
    try:
        with tempfile.TemporaryDirectory(prefix="bird-privacy-") as path:
            hits = audit(opts.image, Path(path), stock)
    except Exception as error:
        print(f"INCOMPLETE: {error if isinstance(error, AuditError) else 'image or tool could not be read'}",
              file=sys.stderr)
        return 2
    for (area, category), count in sorted(hits.items()):
        print(f"FOUND {area}: {category} ({count})")
    if hits:
        return 1
    print("PASS: no configured privacy indicators in BIRD, DATA, SYSTEM, STORAGE or anything packed in them")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
