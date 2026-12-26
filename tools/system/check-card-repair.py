#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check benign interrupted-write states on disposable FAT32/exFAT files.

No input card, device, mount or caller-specified image path is accepted.
Requires FATtools, mtools, mkfs.fat and the repair programs under test.
The existing check-fsck.py exercises the specific dosfstools patches; this
checks other ordinary interrupted metadata publication states. ExFAT
advisory/unused-allocation observations do not prove leaked space was freed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/migration"))
from exfat_projection import build_exfat, _walk
from FATtools import Volume, disk

SIZE = 64 << 20


def run(*args):
    return subprocess.run(list(map(str, args)), capture_output=True,
                          text=True, timeout=90, stdin=subprocess.DEVNULL)


def require(*args):
    p = run(*args)
    if p.returncode:
        raise RuntimeError(f"{args[0]} exited {p.returncode}: {p.stdout}{p.stderr}")
    return p


def fixture(tree):
    # Empty and multicluster files, nested and long names, unrelated settings.
    data = {
        "SAVES/Long game name.sav": bytes(range(256)) * 257,
        "SAVES/Other save.srm": b"committed\0progress" * 17,
        "ROMS/Original fixture.bin": bytes(range(255, -1, -1)) * 513,
        "Bird/Settings.txt": b"volume=35\n",
        "EMPTY.TXT": b"",
        "ROOT.BIN": b"already published root file" * 11,
    }
    for name, body in data.items():
        path = tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return {name: (len(body), hashlib.sha256(body).hexdigest())
            for name, body in sorted(data.items())}


def read_files(image, kind):
    # Same reader used by simulated desktop card projection, but without the
    # clean-fsck prerequisite: here we also read the interrupted image.
    original = digest(image)
    if kind == "fat":
        with tempfile.TemporaryDirectory(prefix="bird-card-read.") as temp:
            target = Path(temp)
            require("mcopy", "-s", "-i", image, "::/*", target)
            result = {path.relative_to(target).as_posix():
                      (path.stat().st_size, digest(path))
                      for path in target.rglob("*") if path.is_file()}
        if digest(image) != original:
            raise RuntimeError("read-only inventory changed image")
        return result
    drive = disk.disk(str(image), "rb")
    result = {}
    try:
        part = disk.partition(drive, 0, image.stat().st_size)
        part.mbr = None
        volume = Volume.openvolume(part)
        if isinstance(volume, str):
            raise RuntimeError("cannot open generated volume")
        _, files = _walk(volume)
        for name in files:
            handle = volume.open(name)
            if not handle.IsValid:
                raise RuntimeError(f"cannot read {name}")
            h, size = hashlib.sha256(), 0
            try:
                while body := handle.read(1 << 20):
                    h.update(body)
                    size += len(body)
            finally:
                handle.close()
            result[name] = (size, h.hexdigest())
    finally:
        drive.close()
    if digest(image) != original:
        raise RuntimeError("read-only inventory changed image")
    return result


def digest(image):
    with image.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def edit(image, action):
    if not stat.S_ISREG(image.lstat().st_mode) or image.stat().st_size != SIZE:
        raise RuntimeError("expected a private regular fixture")
    with image.open("r+b") as stream:
        boot = stream.read(512)
        action(stream, boot)


def field(stream, offset, fmt, value=None):
    stream.seek(offset)
    if value is None:
        return struct.unpack(fmt, stream.read(struct.calcsize(fmt)))[0]
    stream.write(struct.pack(fmt, value))
    return value


def fat_dirty(stream, boot):
    # The status remains dirty when power is lost after file publication but
    # before clean unmount. No directory or chain is modified.
    sector = struct.unpack_from("<H", boot, 11)[0]
    reserved = struct.unpack_from("<H", boot, 14)[0]
    length = struct.unpack_from("<I", boot, 36)[0]
    for i in range(boot[16]):
        at = (reserved + i * length) * sector + 4
        word = field(stream, at, "<I")
        field(stream, at, "<I", word & ~(1 << 27))


def fat_stale_summary(stream, boot):
    # A completed allocation but a delayed FSInfo update can leave the free
    # count one cluster too high. FSInfo is advisory; all chains are intact.
    sector = struct.unpack_from("<H", boot, 11)[0]
    info, backup = struct.unpack_from("<HH", boot, 48)
    at = info * sector + 488
    count = field(stream, at, "<I")
    if count == 0xffffffff:
        raise RuntimeError("fixture requires known free-cluster summary")
    for base in (0, backup * sector):
        field(stream, base + at, "<I", count + 1)


def exfat_dirty(stream, boot):
    # Both boot regions retain VolumeDirty after an interrupted clean unmount.
    # VolumeFlags is excluded from the boot checksum by the exFAT format.
    sector = 1 << boot[108]
    for base in (0, 12 * sector):
        at = base + 106
        field(stream, at, "<H", field(stream, at, "<H") | 2)


def exfat_stale_usage(stream, boot):
    # PercentInUse is only a rounded estimate. At an interrupted publication it
    # can contain the old percentage, with bitmap and files already durable.
    sector = 1 << boot[108]
    for base in (0, 12 * sector):
        at = base + 112
        percent = field(stream, at, "<B")
        if percent >= 100:
            raise RuntimeError("fixture requires known percent in use")
        field(stream, at, "<B", percent + 1)


def exfat_bitmap(stream, boot):
    sector = 1 << boot[108]
    cluster = sector << boot[109]
    heap, count, root = struct.unpack_from("<III", boot, 88)
    def at(number):
        return heap * sector + (number - 2) * cluster
    stream.seek(at(root))
    entries = stream.read(cluster)
    bitmaps = [entries[i:i+32] for i in range(0, len(entries), 32)
               if entries[i] == 0x81]
    if len(bitmaps) != 1:
        raise RuntimeError("fixture must contain a single allocation bitmap")
    first, length = struct.unpack_from("<IQ", bitmaps[0], 20)
    if length != (count + 7) // 8:
        raise RuntimeError("fixture requires a complete allocation bitmap")
    return at(first), min(length, cluster), count, entries


def exfat_unpublished_reservation(stream, boot):
    # An allocation can reach the bitmap before its directory entry reaches
    # disk. Reserve one free cluster in the valid generated bitmap. No
    # existing file owns that bit.
    offset, length, count, _ = exfat_bitmap(stream, boot)
    stream.seek(offset)
    bitmap = stream.read(length)
    # Only the first bitmap cluster is used; no contiguity assumption.
    for bit in range(min(count, len(bitmap) * 8)):
        if not (bitmap[bit // 8] & (1 << (bit % 8))):
            field(stream, offset + bit // 8, "<B",
                  bitmap[bit // 8] | (1 << (bit % 8)))
            return
    raise RuntimeError("fixture requires a free cluster")


def exfat_bitmap_lag(stream, boot):
    # The new file's directory record and data can be durable while the
    # bitmap still has the preceding value. Only use our known root fixture.
    offset, length, count, entries = exfat_bitmap(stream, boot)
    matches = []
    for i in range(0, len(entries) - 96, 32):
        primary, ext, name = entries[i:i+32], entries[i+32:i+64], entries[i+64:i+96]
        if (primary[:2] == b"\x85\x02" and ext[0] == 0xc0 and name[0] == 0xc1
                and name[2:18].decode("utf-16-le") == "ROOT.BIN"):
            matches.append(struct.unpack_from("<I", ext, 20)[0])
    if len(matches) != 1:
        raise RuntimeError("fixture root file not found exactly once")
    bit = matches[0] - 2
    if bit < 0 or bit >= min(count, length * 8):
        raise RuntimeError("fixture root file must lie within first bitmap cluster")
    at = offset + bit // 8
    byte = field(stream, at, "<B")
    if not byte & (1 << (bit % 8)):
        raise RuntimeError("fixture root file not allocated")
    field(stream, at, "<B", byte & ~(1 << (bit % 8)))


def both(first, second):
    def modify(stream, boot):
        first(stream, boot)
        second(stream, boot)
    return modify


def clean_case(stream, boot):
    pass


CASES = {
    "fat": (("clean", clean_case), ("dirty-unmount", fat_dirty),
            ("stale-free-count", fat_stale_summary),
            ("dirty-and-stale", both(fat_dirty, fat_stale_summary))),
    "exfat": (("clean", clean_case), ("dirty-unmount", exfat_dirty),
              ("stale-percent", exfat_stale_usage),
              ("dirty-and-stale", both(exfat_dirty, exfat_stale_usage)),
              ("unpublished-reservation", exfat_unpublished_reservation),
              ("dirty-and-reservation", both(exfat_dirty, exfat_unpublished_reservation)),
              ("published-file-bitmap-lag", exfat_bitmap_lag)),
}


def build_fat(tree, image):
    with image.open("xb") as stream:
        stream.truncate(SIZE)
    require("mkfs.fat", "-F", "32", "-s", "1", image)
    require("mcopy", "-s", "-i", image, *sorted(tree.iterdir()), "::/")


def check(program, baseline, folder, cases, expected, kind):
    rows = []
    # Every case is independent, including the clean control. Do not publish
    # broken images or intermediate bytes. Complete inventory, not just a
    # sampled payload or a file that happened to survive.
    for name, change in cases:
        image = folder / f"{name}.img"
        shutil.copyfile(baseline, image)
        try:
            edit(image, change)
            before = read_files(image, kind)
            if (len(before) != len(expected) or
                    {n.casefold(): v for n, v in before.items()} != expected):
                raise RuntimeError("fixture inventory mismatch before repair")
            interrupted = digest(image)
            initial = run(program, "-n", image)
            if digest(image) != interrupted:
                raise RuntimeError("read-only checker modified interrupted image")
            first = run(program, "-a", image)
            after = read_files(image, kind)
            stable = digest(image)
            clean = run(program, "-n", image)
            if digest(image) != stable:
                raise RuntimeError("read-only checker modified repaired image")
            again = run(program, "-a", image)
            twice = digest(image) == stable
            changed = stable != interrupted
            # For a true inconsistency, merely ignoring it twice is not a
            # repair. The stale percentage and reservation cases report
            # observations, not reclamation: fsck.exfat may accept them.
            repair_required = (kind == "fat" and name != "clean"
                               or name == "published-file-bitmap-lag")
            ok = (first.returncode in (0, 1) and clean.returncode == 0
                  and again.returncode == 0 and twice and after == before
                  and (not repair_required or initial.returncode != 0 and changed)
                  and (name != "clean" or initial.returncode == 0 and not changed))
            rows.append({"case": name, "initial_status": initial.returncode,
                         "repair_status": first.returncode,
                         "second_check_status": clean.returncode,
                         "repeat_repair_status": again.returncode,
                         "byte_stable_repeat": twice,
                         "image_changed_by_repair": changed,
                         "repair_required": repair_required,
                         "files_before": before, "files_after": after,
                         "pass": ok})
        finally:
            image.unlink()
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fat", action="append", default=[],
                   metavar="FSCK.FAT", help="repeat to compare builds")
    p.add_argument("--exfat", action="append", default=[],
                   metavar="FSCK.EXFAT", help="repeat to compare builds")
    args = p.parse_args()
    if not args.fat and not args.exfat:
        p.error("select --fat and/or --exfat tool(s)")
    result = {"evidence": "host, regular-file images only", "tools": []}
    with tempfile.TemporaryDirectory(prefix="bird-card-repair.") as temp:
        folder = Path(temp)
        tree = folder / "tree"
        tree.mkdir()
        expected = {name.casefold(): value for name, value in fixture(tree).items()}
        for kind, programs in (("fat", args.fat), ("exfat", args.exfat)):
            if not programs:
                continue
            baseline = folder / f"{kind}.img"
            if kind == "fat":
                build_fat(tree, baseline)
            else:
                build_exfat(tree, baseline, SIZE)
            for program in programs:
                baseline_check = require(program, "-n", baseline)
                rows = check(program, baseline, folder, CASES[kind], expected, kind)
                result["tools"].append({
                    "filesystem": kind, "program": program,
                    "version": baseline_check.stdout.splitlines()[0],
                    "cases": rows,
                })
            baseline.unlink()
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(not all(row["pass"] for tool in result["tools"] for row in tool["cases"]))


if __name__ == "__main__":
    sys.exit(main())
