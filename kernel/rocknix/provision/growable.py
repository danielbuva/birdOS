"""Shrink a fresh exFAT volume so one image fits every card.

Format the volume for the largest card worth filling, copy the files in, then
cut() it to a small one. Its allocation table keeps the full size, so
launcher/bird-grow.c can extend it on the first start without moving a file.
Regular files only, never a device."""
import math
import os
import stat
import struct

SECTOR = 512
CLUSTER = 128 << 10
# The table for 1 TB costs 32 MiB in the image, all zeros. A larger card
# still works, with DATA ending at the table's limit.
LARGEST = 10**12 // SECTOR


def checksum(region):
    total = 0
    for i, byte in enumerate(region[:11*SECTOR]):
        if i not in (106, 107, 112):
            total = ((total >> 1) + ((total & 1) << 31) + byte) & 0xffffffff
    return total


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cut(path, sectors):
    """Reduce a clean FATtools volume to at most this many sectors."""
    require(stat.S_ISREG(os.lstat(path).st_mode), "expected a regular volume file")
    with open(path, "r+b") as f:
        region = bytearray(f.read(12*SECTOR))
        require(region[3:11] == b"EXFAT   " and region[108] == 9 and region[110] == 1,
                "expected an exFAT volume")
        require(region[11*SECTOR:] == struct.pack("<I", checksum(region))*128, "bad boot checksum")
        fat, _, heap, count, root = struct.unpack_from("<5I", region, 80)
        size = SECTOR << region[109]

        def at(cluster):
            require(2 <= cluster < count+2, "bad cluster")
            return heap*SECTOR + (cluster-2)*size

        f.seek(at(root))
        directory = f.read(size)
        offset = next((i for i in range(0, size, 32) if directory[i] in (0, 0x81)), None)
        require(offset is not None and directory[offset] == 0x81, "no bitmap entry")
        first, length = struct.unpack_from("<IQ", directory, offset+20)
        require(length == (count+7)//8, "unexpected bitmap size")
        held = math.ceil(length/size)
        f.seek(fat*SECTOR + first*4)
        chain = struct.unpack(f"<{held}I", f.read(4*held))
        require(chain[:-1] == tuple(range(first+1, first+held)), "bitmap is not contiguous")
        f.seek(at(first))
        bitmap = bytearray(f.read(length))

        new = (sectors-heap)//(size//SECTOR)
        require(0 < new <= count, "volume cannot shrink to this size")
        require(not any(bitmap[(new+7)//8:]) and
                (not new % 8 or not bitmap[new//8] >> new % 8), "files do not fit")
        keep = math.ceil(((new+7)//8)/size)
        for cluster in range(first+keep, first+held):
            bitmap[(cluster-2)//8] &= ~(1 << (cluster-2) % 8)
        f.seek(at(first))
        f.write(bitmap[:(new+7)//8].ljust(keep*size, b"\0"))
        f.write(bytes((held-keep)*size))
        f.seek(fat*SECTOR + (first+keep-1)*4)
        f.write(b"\xff"*4 + bytes(4*(held-keep)))
        f.seek(at(root)+offset+24)
        f.write(struct.pack("<Q", (new+7)//8))

        volume = heap + new*(size//SECTOR)
        struct.pack_into("<Q", region, 72, volume)
        struct.pack_into("<I", region, 92, new)
        region[112] = 0xff
        region[11*SECTOR:] = struct.pack("<I", checksum(region))*128
        f.seek(0)
        f.write(region*2)
        f.truncate(volume*SECTOR)
    return volume
