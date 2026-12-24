# SPDX-License-Identifier: GPL-2.0-or-later
"""Deterministic, sparse, read-only sector fixture for the two EL2 readers."""

import re
import struct
import subprocess

from replay import sha

SELECTOR = "extlinux/extlinux.conf"
ARCHIVE = "bird-initramfs.cpio.gz"
TREE = "dtb.img"
KERNEL = "KERNEL"
IMAGES = {
    SELECTOR: "41954e969273bceb302fc5a057ee7fec681afc99f200ca00f666531f031ac5b6",
    KERNEL: "1531e4dc1b731490a397270e971e665ba81c6107f6c61ea93bf417e076719cb0",
    TREE: "b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d",
    ARCHIVE: "6797bab6502f249d0f46a2634e0ee7fbcd787cf2a629c14f76d4a1a1c54edd46",
}
IMAGE = "c090232489633a8620c4f1ac5d91621ea46fe17600c3c1be86d54f189d1ec754"
FIRST = 32768
SECTORS = 204800
RESERVED = 32
FAT = 800
CLUSTER = 2
START = FIRST + RESERVED + 2 * FAT
END = 0x0FFFFFFF


def directory(name, short, at, size=None):
    """Return an optional long name followed by the normal 32-byte entry."""
    alias = short.encode("ascii")
    assert len(alias) == 11
    data = bytearray()
    if name:
        checksum = 0
        for c in alias:
            checksum = (((checksum & 1) << 7) + (checksum >> 1) + c) & 255
        count = (len(name) + 12) // 13
        chars = [ord(c) for c in name] + [0] + [0xFFFF] * 12
        for i in range(count - 1, -1, -1):
            part = bytearray(32)
            part[0] = i + 1 + (0x40 if i + 1 == count else 0)
            part[11] = 15
            part[13] = checksum
            for j, k in enumerate((1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30)):
                struct.pack_into("<H", part, k, chars[i * 13 + j])
            data += part
    data += struct.pack(
        "<11sB8xH4xHI",
        alias,
        0x10 if size is None else 0x20,
        at >> 16,
        at & 65535,
        size or 0,
    )
    return data


def sector(cluster):
    return START + (cluster - 2) * CLUSTER


class Volume:
    def __init__(self, folder):
        self.files = {name: (folder / name).read_bytes() for name in IMAGES}
        self.hashes = {name: sha(v) for name, v in self.files.items()}
        if self.hashes != IMAGES:
            raise ValueError("build 15 boot input digest mismatch: " + str(self.hashes))
        self.image = subprocess.run(
            ["zstd", "-dcq"], input=self.files[KERNEL], check=True, capture_output=True
        ).stdout
        if sha(self.image) != IMAGE:
            raise ValueError("decompressed Image mismatch")
        self.hashes["Image"] = IMAGE
        selector = self.files[SELECTOR].decode()
        self.args = (
            re.search(r"^\s*APPEND (.*)$", selector, re.MULTILINE)[1].encode() + b"\0"
        )
        self.release = re.search(r"LINUX /bird-releases/([^/]+)/KERNEL", selector)[1]
        self.blocks = {}
        self.locations = {}
        self.make()
        self.hashes["sector fixture"] = sha(
            b"".join(struct.pack("<I", k) + v for k, v in sorted(self.blocks.items()))
        )
        for name, (lba, n) in self.locations.items():
            assert self.read(lba, n)[: len(self.files[name])] == self.files[name]

    def place(self, lba, data):
        for i in range(0, len(data), 512):
            k = lba + i // 512
            assert k not in self.blocks
            b = bytes(data[i : i + 512]).ljust(512, b"\0")
            if b.strip(b"\0"):
                self.blocks[k] = b

    def make(self):
        boot = bytearray(512)
        boot[:11] = b"\xeb\x58\x90MSDOS5.0"
        struct.pack_into(
            "<HBHBHHBHHHIIIHHIHH",
            boot,
            11,
            512,
            CLUSTER,
            RESERVED,
            2,
            0,
            0,
            0xF8,
            0,
            63,
            255,
            FIRST,
            SECTORS,
            FAT,
            0,
            0,
            2,
            1,
            6,
        )
        struct.pack_into(
            "<BxBI11s8s", boot, 64, 0x80, 0x29, 0x42495244, b"BIRD       ", b"FAT32   "
        )
        boot[510:] = b"\x55\xaa"
        self.place(FIRST, boot)
        self.place(FIRST + 6, boot)
        info = bytearray(512)
        struct.pack_into("<I", info, 0, 0x41615252)
        struct.pack_into("<III", info, 484, 0x61417272, 0xFFFFFFFF, 0xFFFFFFFF)
        info[510:] = b"\x55\xaa"
        self.place(FIRST + 1, info)
        self.place(FIRST + 7, info)
        mbr = bytearray(512)
        struct.pack_into("<B3xB3xII", mbr, 446, 0x80, 0x0C, FIRST, SECTORS)
        mbr[510:] = b"\x55\xaa"
        self.place(0, mbr)
        fat = bytearray(FAT * 512)
        struct.pack_into("<6I", fat, 0, 0x0FFFFFF8, END, END, END, END, END)

        def dots(at, parent):
            return directory(None, ".          ", at) + directory(
                None, "..         ", parent
            )

        root = bytearray(b"BIRD       \x08" + bytes(20))
        root += directory(None, "EXTLINUX   ", 3)
        root += directory("bird-releases", "BIRD-R~1   ", 4)
        self.place(START, root)
        self.place(sector(4), dots(4, 0) + directory(self.release, "V01000~1   ", 5))
        ext, release = dots(3, 0), dots(5, 4)
        next_cluster = 6
        for name, short, long in (
            (SELECTOR, "EXTLIN~1CON", "extlinux.conf"),
            (TREE, "DTB     IMG", None),
            (KERNEL, "KERNEL     ", None),
            (ARCHIVE, "BIRD-I~1GZ ", ARCHIVE),
        ):
            content = self.files[name]
            count = (len(content) + 511) // 512
            clusters = (count + CLUSTER - 1) // CLUSTER
            start = next_cluster
            next_cluster += clusters
            assert sector(next_cluster) < FIRST + SECTORS
            for j in range(start, next_cluster):
                struct.pack_into(
                    "<I", fat, 4 * j, j + 1 if j + 1 < next_cluster else END
                )
            record = directory(long, short, start, len(content))
            if name == SELECTOR:
                ext += record
            else:
                release += record
            self.place(sector(start), content)
            self.locations[name] = (sector(start), count)
        self.place(sector(3), ext)
        self.place(sector(5), release)
        self.place(FIRST + RESERVED, fat)
        self.place(FIRST + RESERVED + FAT, fat)

    def read(self, lba, count):
        assert lba >= 0 and count >= 1 and lba + count <= (4 << 30) // 512
        return b"".join(self.blocks.get(n, bytes(512)) for n in range(lba, lba + count))

    def describe(self, lba, count):
        for name, (first, length) in self.locations.items():
            if first <= lba < first + length and lba + count <= first + length:
                return name
        if lba == 0:
            return "partition table"
        if lba < FIRST + RESERVED:
            return "partition header"
        if lba < START:
            return "allocation table"
        return "directory cache"
