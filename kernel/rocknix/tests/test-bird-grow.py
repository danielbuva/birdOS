#!/usr/bin/env python3
"""Fill cards of many sizes from one small image, and stop at every write.

Uses exfatprogs as the independent formatter and checker. Regular files only."""
import hashlib
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
from growable import CLUSTER, LARGEST, SECTOR, checksum, cut
from layout import geometry, tables, MIB

os.environ["PATH"] += ":/sbin:/usr/sbin:/usr/local/sbin"
CLANG = os.environ.get("CLANG") or shutil.which("clang")
for tool in ("mkfs.exfat", "fsck.exfat"):
    if not shutil.which(tool):
        print(f"SKIP: {tool} is not installed")
        sys.exit(77)
if not CLANG:
    print("SKIP: clang is not installed")
    sys.exit(77)

START = geometry("A", 64 << 21)["DATA"].start
SMALL = 2048*MIB


class Volume:
    """Just enough of exFAT to add one file and read it back."""
    def __init__(self, f, base=0):
        self.f, self.base = f, base
        self.boot = self.read(0, 12*SECTOR)
        self.length = struct.unpack_from("<Q", self.boot, 72)[0]
        self.fat, _, self.heap, self.count, self.root = struct.unpack_from("<5I", self.boot, 80)
        self.size = SECTOR << self.boot[109]
        self.entries = self.read(self.at(self.root), self.size)

    def read(self, at, size):
        self.f.seek(self.base+at)
        return self.f.read(size)

    def write(self, at, data):
        self.f.seek(self.base+at)
        self.f.write(data)

    def at(self, cluster):
        return self.heap*SECTOR + (cluster-2)*self.size

    def entry(self, kind):
        return next(i for i in range(0, self.size, 32) if self.entries[i] == kind)

    def bitmap(self):
        first, length = struct.unpack_from("<IQ", self.entries, self.entry(0x81)+20)
        data = b""
        while len(data) < length:
            data += self.read(self.at(first), self.size)
            first, = struct.unpack("<I", self.read(self.fat*SECTOR+first*4, 4))
        return data[:length]

    def add(self, name, data, cluster):
        """One contiguous file in the root directory. ASCII capitals only."""
        clusters = math.ceil(len(data)/self.size)
        self.write(self.at(cluster), data)
        first, length = struct.unpack_from("<IQ", self.entries, self.entry(0x81)+20)
        bitmap = bytearray(self.bitmap())
        for i in range(cluster-2, cluster-2+clusters):
            assert not bitmap[i//8] >> i % 8 & 1
            bitmap[i//8] |= 1 << i % 8
        self.write(self.at(first), bitmap)
        text = name.encode("utf-16-le")
        name_hash = 0
        for byte in text:
            name_hash = ((name_hash >> 1) + ((name_hash & 1) << 15) + byte) & 0xffff
        record = bytearray(struct.pack("<BBHH2xIII12x", 0x85, 2, 0, 0x20, *[0x5b950000]*3))
        record += struct.pack("<BBBBHHQ4xIQ", 0xc0, 3, 0, len(name), name_hash, 0, len(data), cluster, len(data))
        record += struct.pack("<BB30s", 0xc1, 0, text)
        total = 0
        for i, byte in enumerate(record):
            if i not in (2, 3):
                total = ((total >> 1) + ((total & 1) << 15) + byte) & 0xffff
        struct.pack_into("<H", record, 2, total)
        self.write(self.at(self.root)+self.entry(0), record)
        self.entries = self.read(self.at(self.root), self.size)

    def file(self):
        cluster, length = struct.unpack_from("<IQ", self.entries, self.entry(0xc0)+20)
        return self.read(self.at(cluster), length)


def used(bitmap):
    return sum(byte.bit_count() for byte in bitmap)


def sparse_copy(source, target, shift, end):
    """Copy only allocated ranges, moved by shift bytes. Holes stay holes."""
    with source.open("rb") as src, target.open("r+b" if target.exists() else "wb") as dst:
        dst.truncate(end)
        at = max(0, -shift)
        while True:
            try:
                at = os.lseek(src.fileno(), at, os.SEEK_DATA)
            except OSError:  # no data left
                return
            stop = os.lseek(src.fileno(), at, os.SEEK_HOLE)
            while at < stop:
                chunk = os.pread(src.fileno(), min(1 << 20, stop-at), at)
                os.pwrite(dst.fileno(), chunk, at+shift)
                at += len(chunk)


def check(path):
    """fsck on a sparse copy of DATA alone."""
    volume = path.with_suffix(".data")
    sparse_copy(path, volume, -START*SECTOR, path.stat().st_size-START*SECTOR)
    result = subprocess.run(["fsck.exfat", "-n", volume], text=True, capture_output=True)
    volume.unlink()
    assert not result.returncode and "clean" in result.stdout, result.stdout+result.stderr


def state(path):
    with path.open("rb") as f:
        f.seek(446+16)
        kind, start, length = struct.unpack("<4xB3xII", f.read(16))
        volume = Volume(f, START*SECTOR)
        assert kind == 7 and start == START
        assert volume.boot == volume.read(12*SECTOR, 12*SECTOR)
        assert volume.boot[11*SECTOR:] == struct.pack("<I", checksum(volume.boot))*128
        bitmap = volume.bitmap()
        assert len(bitmap) == (volume.count+7)//8
        assert volume.file() == CONTENT
        return length, volume.length, volume.count, used(bitmap)


def clone(source, target, sectors):
    target.unlink(missing_ok=True)
    sparse_copy(source, target, 0, sectors*SECTOR)


def grow(path, stop=None):
    env = sanitizer_env.copy()
    if stop is not None:
        env["BIRD_GROW_STOP"] = str(stop)
    return subprocess.run([tool, path, "-"], env=env).returncode


CONTENT = hashlib.shake_128(b"a game copied before the first start").digest(3*CLUSTER+777)

with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    tool = work/"grow"
    flags = ["-O1", "-Wall", "-Wextra", "-Werror", "-DBIRD_GROW_HOST", ROOT/"launcher/bird-grow.c", "-o", tool]
    sanitizer_flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    sanitizer_env = dict(os.environ)
    leak_unavailable = False
    # Probe a clean program, not the grow binary: only a facility failure
    # on the control can downgrade leak checking. Keep ASan/UBSan active.
    control = work/"sanitizer-control"
    build_control = subprocess.run([CLANG, *sanitizer_flags, "-x", "c", "-", "-o", control],
                                   input="int main(void) { return 0; }\n", text=True,
                                   capture_output=True)
    if build_control.returncode:
        print("skip - sanitizers are not installed")
        subprocess.run([CLANG, *flags], check=True)
    else:
        subprocess.run([CLANG, *sanitizer_flags, *flags], check=True)
        probe = subprocess.run([control], env=sanitizer_env, capture_output=True, text=True)
        if probe.returncode:
            if (probe.returncode == 1
                    and "LeakSanitizer has encountered a fatal error" in probe.stderr
                    and "LeakSanitizer does not work under ptrace" in probe.stderr
                    and "ERROR: AddressSanitizer" not in probe.stderr
                    and "runtime error:" not in probe.stderr):
                leak_unavailable = True
                sanitizer_env["ASAN_OPTIONS"] = (
                    sanitizer_env.get("ASAN_OPTIONS", "") + ":detect_leaks=0").lstrip(":")
            else:
                sys.stderr.write(probe.stderr)
                probe.check_returncode()

    data = work/"data"
    with data.open("wb") as f:
        f.truncate(LARGEST*SECTOR)
    subprocess.run(["mkfs.exfat", "-q", "-c", str(CLUSTER), "-L", "BIRD-DATA", data],
                   check=True, stdout=subprocess.DEVNULL)
    with data.open("r+b") as f:
        # mkfs saw a file. Give both boot regions the partition offset.
        region = bytearray(f.read(12*SECTOR))
        struct.pack_into("<Q", region, 64, START)
        region[11*SECTOR:] = struct.pack("<I", checksum(region))*128
        f.seek(0)
        f.write(region*2)
        volume = Volume(f)
        volume.add("GAME", CONTENT, volume.root+1)
        before = used(volume.bitmap())
    length = cut(data, SMALL)
    assert data.stat().st_blocks*512 < 64 << 20 and length <= SMALL
    result = subprocess.run(["fsck.exfat", "-n", data], text=True, capture_output=True)
    assert not result.returncode and "clean" in result.stdout, result.stdout+result.stderr

    image = work/"image"
    parts = geometry("A", START+SMALL)
    with image.open("wb") as f:
        f.truncate((START+length)*SECTOR)
        for sector, block in tables(parts):
            block = bytearray(block)
            struct.pack_into("<I", block, 446+16+12, length)
            f.seek(sector*SECTOR)
            f.write(block)
    sparse_copy(data, image, START*SECTOR, (START+length)*SECTOR)
    data.unlink()

    # Nominal sizes, with sector counts as cards really report them: some a
    # little under the decimal size, some not a whole number of MiB.
    card = work/"card"
    cards = {4: 7626752, 8: 15523840, 16: 31116288, 32: 62333952, 64: 123473920, 128: 249737216,
             256: 500170752, 512: 1000144896, 1000: 10**12//512-12345, 2000: 2**32-1}
    cards.update({"64 odd": 121561089, "128 odd": 247533569, "image itself": START+length})
    for name, sectors in cards.items():
        clone(image, card, sectors)
        assert grow(card) == 0, name
        partition, volume_length, count, bits = state(card)
        assert partition == volume_length or partition-volume_length < CLUSTER//SECTOR
        if name == 2000:
            assert count*CLUSTER > 999*10**9  # the table's limit
        else:
            assert START+partition == sectors
            assert partition-volume_length < CLUSTER//SECTOR
        assert bits >= 4 and bits <= before
        check(card)
        was = hashlib.sha256(card.open("rb").read(192 << 20)).digest()
        assert grow(card) == 0 and hashlib.sha256(card.open("rb").read(192 << 20)).digest() == was

    # A power cut before, or halfway through, every write. Each is finished by
    # the next start, with the same result. Also when one boot region was bad.
    def damaged(name, region):
        clone(image, card, cards[name])
        if region is not None:
            with card.open("r+b") as f:
                f.seek((START+12*region+11)*SECTOR)
                f.write(b"\xff"*4)

    # The bitmap grows in place on 64, and moves on 512.
    for name, region in ((64, None), (512, None), (64, 0), (64, 1), (512, 0)):
        damaged(name, region)
        assert grow(card) == 0
        expected = state(card)
        stops = 0
        while True:
            damaged(name, region)
            status = grow(card, stops)
            if status == 0:
                break
            assert status == 99
            again = grow(card, 1) if stops % 2 else 99  # cut the second try too
            assert again in (0, 99)
            assert grow(card) == 0, (name, region, stops)
            assert state(card) == expected, (name, region, stops)
            check(card)
            stops += 1
        assert stops >= 5, stops

    def refuse(change, sectors=cards[32]):
        clone(image, card, sectors)
        with card.open("r+b") as f:
            change(f)
        head = card.open("rb").read(192 << 20)
        assert grow(card) == 1
        assert card.open("rb").read(192 << 20) == head

    def patch(at, value):
        def change(f):
            f.seek(at)
            f.write(value)
        return change

    refuse(patch(446+32+4, b"\x83"))              # a third partition
    refuse(patch(446+16+4, b"\x83"))              # DATA is something else
    refuse(patch(510, b"\0\0"))
    refuse(patch(0, b""), START+length-2048)      # card smaller than the image
    refuse(lambda f: (patch(START*SECTOR+3, b"NTFS    ")(f), patch(START*SECTOR+12*SECTOR+3, b"NTFS    ")(f)))
    clone(image, card, cards[32])                 # one damaged boot region is repaired
    with card.open("r+b") as f:
        patch(START*SECTOR+72, b"\xff"*8)(f)
    assert grow(card) == 0
    check(card)
print("PASS one image fills every card size, and every power cut can be finished")
if leak_unavailable:
    print("SKIP: LeakSanitizer control cannot inspect processes on this host")
    sys.exit(77)
