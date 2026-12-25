#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Put bird-boot into a loader file, with that file's own U-Boot behind it.

    package.py split LOADER UBOOT_BIN
    package.py join LOADER BIRD_BOOT_DIRECTORY OUTPUT
    package.py copy LOADER OUTPUT

LOADER is a loader.bin of uboot-fast/jump/build.sh made with fit-direct. split
writes its U-Boot proper with its device tree, as build.sh wants it. join keeps
LOADER's first stage and BL31 to the byte, puts bird-boot and its small tree in
the places of U-Boot proper and its tree, and U-Boot at UBOOT_SECTOR of the card.
A first stage with spl:fixed-places reads BL31 and bird-boot with its tree in two
pieces. join writes into it where they lie.
copy is the last step, after rom-length.py. It puts the first stage, BL31 and
bird-boot into the file a second time, at sector 512 of the card. The boot ROM
goes there by itself when sector 16 holds no first stage, and spl:second-copy when
an image can't be read. bird-uboot-flash.sh uses it so that a power cut while it
writes always leaves one of the two whole. Nothing is written to a card.
"""
from pathlib import Path
import re
import runpy
import struct
import sys
import zlib

HERE = Path(__file__).resolve().parent
nodes = runpy.run_path(str(HERE.parent / "uboot-fast/jump/fit-payload.py"))["fdt_nodes"]
LENGTH = runpy.run_path(str(HERE.parent / "uboot-fast/check/rom-length.py"))
CARD = 16               # the file's first sector on the card
SPL = 40960
UBOOT_SECTOR = 1024     # 512 KiB in: today's BL31 and two-core bird-boot end at 417 (README.md)
COPY_SECTOR = 512       # the boot ROM's second place
FIRST_PARTITION = 32768
ORDER = "uboot", "atf", "fdt-1"
PLACES = struct.pack("<8I", 0x434c5042, *[0] * 7)       # fixed-places.patch: struct bird_places


def images(loader):
    fit = loader[SPL:]
    found, base = nodes(fit)
    got = {}
    for name in ORDER:
        offset, size = (struct.unpack(">I", found["/images/" + name][key])[0] for key in ("data-offset", "data-size"))
        got[name] = fit[base + offset:base + offset + size]
        assert len(got[name]) == size
    return got, fit[:base], base


def uboot(loader):
    got, *_ = images(loader)
    assert len(got["uboot"]) % 8 == 0, "U-Boot looks for its tree at its end"
    return got["uboot"] + got["fdt-1"]


def fixed(spl, base, program, tree, bl31):
    """The first stage with the places of BL31 and of the program with its tree behind it, and its checksum."""
    at, spl = spl.index(PLACES), bytearray(spl)
    assert at % 8 == 0 and spl.count(PLACES[:4]) == 1
    images = (-(-len(program + tree) // 512), bl31), (0, program + tree)
    numbers = [PLACES[:4], struct.pack("<I", len(program))]
    numbers += [struct.pack("<3I", base // 512 + sector, len(data), zlib.crc32(data)) for sector, data in images]
    spl[at:at + len(PLACES)] = b"".join(numbers)
    struct.pack_into("<I", spl, 12, 0x5f0a6c39)
    struct.pack_into("<I", spl, 12, sum(struct.unpack(f"<{len(spl) // 4}I", spl)) & 0xffffffff)
    return bytes(spl)


def join(loader, program, tree, proper):
    got, head, base = images(loader)
    assert proper == uboot(loader), "bird-boot was built for another U-Boot"
    # The first stage ignores a failed read of the tree. The zeros after the
    # program must then lie where the tree's first word belongs, and the tree
    # must be read to another place first (link.ld).
    assert len(program) % 64 == 8 and len(program) % 512 < 505
    spl = loader[:SPL]
    places = PLACES[:4] in spl
    if places:
        assert base % 512 == 0
        spl = fixed(spl, base, program, tree, got["atf"])
    # With fixed places the tree arrives with the program. The image format keeps its own for other readers.
    new = {"uboot": program + tree if places else program, "atf": got["atf"], "fdt-1": tree}
    head, body = bytearray(head), bytearray()
    for name in ORDER:
        for key, value in (("data-offset", len(body)), ("data-size", len(new[name]))):
            struct.pack_into(">I", head, place(head, name, key), value)
        body += new[name].ljust(-(-len(new[name]) // 512) * 512, b"\0")
    out = spl + bytes(head) + bytes(body)
    room = (UBOOT_SECTOR - CARD) * 512
    assert len(out) <= room, "bird-boot runs into U-Boot"
    out = out.ljust(room, b"\0") + proper.ljust(-(-len(proper) // 512) * 512, b"\0")
    assert CARD + len(out) // 512 <= FIRST_PARTITION
    check, *_ = images(out)
    assert check == new
    return out


def copy(loader):
    """The same file with what lies before COPY_SECTOR a second time there."""
    length, = struct.unpack_from("<I", loader, 16)
    assert loader[4:12] == b"eGON.BT0" and PLACES[:4] in loader[:length], "the copy needs spl:fixed-places"
    package = max(length, LENGTH["SMALLEST"])
    end = package + LENGTH["package_end"](loader[package:])
    at, room = (COPY_SECTOR - CARD) * 512, (UBOOT_SECTOR - CARD) * 512
    assert end <= at and at + end <= room, "no room for a second copy"
    assert not any(loader[end:room]), "something lies behind bird-boot already"
    return loader[:at] + loader[:end] + loader[at + end:]


def place(fit, image, key):
    """Where the number of one property of /images/IMAGE is."""
    _, _, struct_at, strings_at = struct.unpack_from(">4I", fit)
    at, path = struct_at, []
    while True:
        tag, = struct.unpack_from(">I", fit, at)
        at += 4
        if tag == 1:
            end = fit.index(b"\0", at)
            path.append(bytes(fit[at:end]).decode())
            at = end + 4 & ~3
        elif tag == 2:
            path.pop()
        elif tag == 3:
            size, name = struct.unpack_from(">2I", fit, at)
            name = strings_at + name
            if path == ["", "images", image] and fit[name:fit.index(b"\0", name)] == key.encode():
                assert size == 4
                return at + 8
            at += 8 + size + 3 & ~3
        elif tag != 4:
            raise ValueError(f"no {key} in {image}")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "split":
        Path(sys.argv[3]).write_bytes(uboot(Path(sys.argv[2]).read_bytes()))
    elif len(sys.argv) == 5 and sys.argv[1] == "join":
        folder = Path(sys.argv[3])
        out = join(Path(sys.argv[2]).read_bytes(), (folder / "bird-boot.bin").read_bytes(),
                   (folder / "bird-boot.dtb").read_bytes(), (folder / "uboot.bin").read_bytes())
        # In two parts its name is in START, which goes beside a build's kernel and not in here.
        start = folder / "START"
        parts = [out, start.read_bytes()] if start.exists() else [out]
        assert [b"bird-boot 1\0" in part for part in parts] == [False] * (len(parts) - 1) + [True], "bird-boot and START do not belong together"
        Path(sys.argv[4]).write_bytes(out)
        print(f"{len(out)} bytes, U-Boot at sector {UBOOT_SECTOR}")
    elif len(sys.argv) == 4 and sys.argv[1] == "copy":
        out = copy(Path(sys.argv[2]).read_bytes())
        Path(sys.argv[3]).write_bytes(out)
        print(f"{len(out)} bytes, second copy at sector {COPY_SECTOR}")
    else:
        sys.exit(__doc__)
